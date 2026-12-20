"""«Please close» from the updater to a running Jarvis (0.4.4x).

The updater used to end an elevated Jarvis with ``schtasks /End``: Windows sends WM_CLOSE to its windows and
TERMINATES the process about 0.35 s later (measured). A clean exit takes ~0.2 s, so when anything was still
finishing the process was killed — its last saves were cut and the session had no «closed normally» line,
which looked like a crash. Now Jarvis owns a named event; the updater sets it and gives Jarvis time to close
itself like «Quit» in the tray (extensions stopped, settings flushed). Only a Jarvis that does not close in
time is stopped by force, and the log says which one it was.

The event lives in the session namespace («Local\\»), is named after the installation folder (like the
single-instance mutex) and carries a Medium integrity label: an ELEVATED Jarvis (admin mode) creates it, the
updater runs without elevation and must still be able to set it. Only SYNCHRONIZE | EVENT_MODIFY_STATE is
granted to interactive users — setting it can only ask this Jarvis to close.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import threading
import time
from pathlib import Path

EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0
# SYSTEM and Administrators: all; interactive users: wait + set; Medium label, no write-up from below Medium.
EVENT_SDDL = "D:(A;;GA;;;SY)(A;;GA;;;BA)(A;;0x100002;;;IU)S:(ML;;NW;;;ME)"

_marker = None  # launch_windows' session log writer («=== Jarvis … closing: … ===»)
_log_file = None  # the same open logs/fatal_error.log (for the exit watchdog's thread dump)
EXIT_WATCHDOG_SECONDS = 20.0
_closing_handle = None


KINDS = ("quit", "show")  # 0.4.4z «show»: run_windows.bat opens the window of a Jarvis that already runs


def event_name(root, kind: str = "quit") -> str:
    """The same folder hash as the single-instance mutex in launch_windows.py."""
    if kind not in (*KINDS, "closing"):
        raise ValueError(kind)
    digest = hashlib.sha1(str(Path(root)).casefold().encode("utf-8")).hexdigest()[:16]
    return f"Local\\LuxAI-Jarvis-{kind}-" + digest


def set_session_marker(marker, log_file=None) -> None:
    global _marker, _log_file
    _marker = marker
    _log_file = log_file


def exit_watchdog(seconds: float = EXIT_WATCHDOG_SECONDS) -> None:
    """After the window closed (0.4.4z). The process must not outlive its window: one was found a day later
    still running with no window at all — Python was waiting for a background thread that never ended, so the
    admin task stayed «Running» and run_windows.bat silently started nothing. When the process has not ended
    within ``seconds``, the stack of EVERY thread goes into logs/fatal_error.log (so the one that held it is
    named) and the process ends. A normal exit cancels nothing: the process is simply gone before the timer."""
    note("window closed - exiting")
    _arm_watchdog(seconds)


def begin_shutdown(root) -> None:
    """Only for a real desktop quit. Cover native cleanup before app.exec() returns too."""
    global _closing_handle
    try:
        # This marker exists until the OS releases the process's handles.
        # A second launch can then distinguish closing from hiding to the tray.
        _closing_handle = create(root, "closing")
    except (AttributeError, OSError, ValueError):
        _closing_handle = None
    note("closing: waiting for audio and background workers")
    _arm_watchdog(EXIT_WATCHDOG_SECONDS)


def _arm_watchdog(seconds: float) -> None:
    log = _log_file
    if log is not None:
        try:
            import faulthandler
            faulthandler.dump_traceback_later(seconds, exit=True, file=log)
            return
        except (OSError, RuntimeError, ValueError):
            pass

    def stop_anyway():  # no log file (main.py started without the launcher): end without the dump
        time.sleep(seconds)
        os._exit(1)

    threading.Thread(target=stop_anyway, daemon=True, name="JarvisExitWatchdog").start()


def note(event: str) -> None:
    """A line in logs/fatal_error.log, when the launcher set it up (never raises)."""
    marker = _marker
    if marker is not None:
        try:
            marker(event)
        except Exception:
            pass


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [("nLength", ctypes.c_uint32), ("lpSecurityDescriptor", ctypes.c_void_p),
                ("bInheritHandle", ctypes.c_int)]


def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.restype = ctypes.c_void_p
    kernel.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
    kernel.OpenEventW.restype = ctypes.c_void_p
    kernel.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    kernel.SetEvent.argtypes = [ctypes.c_void_p]
    kernel.WaitForSingleObject.restype = ctypes.c_uint32
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    return kernel


def create(root, kind: str = "quit"):
    """The event this Jarvis listens on (auto-reset, not set), or None when it cannot be made (not Windows, or
    the name is taken by something else). Falls back to the default security when the label cannot be set."""
    if os.name != "nt":
        return None
    kernel = _kernel()
    descriptor = ctypes.c_void_p()
    attributes = None
    try:
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
        if convert(EVENT_SDDL, 1, ctypes.byref(descriptor), None):
            attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor.value, 0)
    except (AttributeError, OSError):
        attributes = None
    try:
        handle = kernel.CreateEventW(ctypes.byref(attributes) if attributes is not None else None, 0, 0,
                                     event_name(root, kind))
    finally:
        if descriptor.value:
            kernel.LocalFree(descriptor)
    return handle or None


def _wait_for_previous_exit(kernel, root):
    """Do not send a show request to a window which has already stopped listening."""
    name = event_name(root, "closing")
    end = time.monotonic() + EXIT_WATCHDOG_SECONDS + 3
    waited = False
    while time.monotonic() < end:
        marker = kernel.OpenEventW(SYNCHRONIZE, 0, name)
        if not marker:
            if waited:
                # Let Task Scheduler observe the exit before run_windows.bat restarts it.
                time.sleep(.3)
            return True
        # Never hold the marker open across a wait: its lifetime signals exit.
        kernel.CloseHandle(marker)
        waited = True
        time.sleep(.1)
    return False


def request(root, kind: str = "quit") -> bool:
    """Ask the Jarvis of ``root`` to close («quit») or to show its window («show»). False when none listens (not
    running, or a version before 0.4.4x / 0.4.4z)."""
    if os.name != "nt":
        return False
    if kind not in KINDS:
        raise ValueError(kind)
    kernel = _kernel()
    if kind == "show" and not _wait_for_previous_exit(kernel, root):
        return False
    handle = kernel.OpenEventW(EVENT_MODIFY_STATE | SYNCHRONIZE, 0, event_name(root, kind))
    if handle and kind == "show":
        try:  # the user clicked run_windows.bat: that click lets Jarvis come to the front
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except (AttributeError, OSError):
            pass
    if not handle:
        return False
    try:
        return bool(kernel.SetEvent(handle))
    finally:
        kernel.CloseHandle(handle)


def watch(handle, on_quit, stop: threading.Event | None = None) -> threading.Thread:
    """Call ``on_quit()`` (from a daemon thread) each time the event is set, until ``stop`` is set."""
    stop = stop or threading.Event()
    kernel = _kernel()

    def run():
        while not stop.is_set():
            if kernel.WaitForSingleObject(handle, 500) == WAIT_OBJECT_0 and not stop.is_set():
                on_quit()

    thread = threading.Thread(target=run, daemon=True, name="JarvisQuitSignal")
    thread.start()
    return thread


if __name__ == "__main__":
    # run_windows.bat: «python -m luxai.quit_signal show» — exit code 0 when a running Jarvis was asked to show its
    # window (then nothing else is started), 1 when none listens.
    import sys
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    folder = Path(__file__).resolve().parents[1]
    sys.exit(0 if wanted in KINDS and request(folder, wanted) else 1)
