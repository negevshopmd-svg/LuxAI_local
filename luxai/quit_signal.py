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
from pathlib import Path

EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0
# SYSTEM and Administrators: all; interactive users: wait + set; Medium label, no write-up from below Medium.
EVENT_SDDL = "D:(A;;GA;;;SY)(A;;GA;;;BA)(A;;0x100002;;;IU)S:(ML;;NW;;;ME)"

_marker = None  # launch_windows' session log writer («=== Jarvis … closing: … ===»)


def event_name(root) -> str:
    """The same folder hash as the single-instance mutex in launch_windows.py."""
    digest = hashlib.sha1(str(Path(root)).casefold().encode("utf-8")).hexdigest()[:16]
    return "Local\\LuxAI-Jarvis-quit-" + digest


def set_session_marker(marker) -> None:
    global _marker
    _marker = marker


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


def create(root):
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
                                     event_name(root))
    finally:
        if descriptor.value:
            kernel.LocalFree(descriptor)
    return handle or None


def request(root) -> bool:
    """Ask the Jarvis of ``root`` to close. False when none listens (not running, or a version before 0.4.4x)."""
    if os.name != "nt":
        return False
    kernel = _kernel()
    handle = kernel.OpenEventW(EVENT_MODIFY_STATE | SYNCHRONIZE, 0, event_name(root))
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
