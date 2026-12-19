"""Windows activity, foreground, clipboard and capture primitives."""
from __future__ import annotations

import ctypes
import os
import sys
import time
from pathlib import Path


# --- Windows helpers -------------------------------------------------------

def idle_seconds() -> float:
    if sys.platform != "win32":
        return 0.0

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0)


def _foreground_rect():
    if sys.platform != "win32":
        return None
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    rect = wintypes.RECT()
    try:
        # DWM bounds exclude the invisible resize border of Windows 10/11.
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
            raise OSError
    except OSError:
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    return (rect.left, rect.top, width, height) if width > 0 and height > 0 else None


def foreground_is_fullscreen() -> bool:
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd or hwnd in (user32.GetDesktopWindow(), user32.GetShellWindow()):
        return False
    rect = _foreground_rect()
    if rect is None:
        return False
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    monitor = user32.MonitorFromWindow(hwnd, 2)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return False
    m = info.rcMonitor
    left, top, width, height = rect
    return left <= m.left and top <= m.top and left + width >= m.right and top + height >= m.bottom


def press_virtual_key(code: int) -> None:
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.keybd_event(code, 0, 0x0001, 0)        # KEYEVENTF_EXTENDEDKEY
    user32.keybd_event(code, 0, 0x0001 | 0x0002, 0)  # + KEYEVENTF_KEYUP


def _set_foreground(hwnd: int) -> bool:
    """Bring ``hwnd`` forward; True only when it exists and really is the foreground window now."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        if not user32.IsWindow(hwnd):
            return False
        user32.SetForegroundWindow(hwnd)
        for _ in range(10):
            if int(user32.GetForegroundWindow() or 0) == int(hwnd):
                return True
            time.sleep(0.03)
    except OSError:
        return False
    return False


def _send_paste() -> None:
    from luxai.keys import press, release_modifiers
    release_modifiers()
    press("ctrl", "v", interval=0.05)


def screenshots_folder(configured: str) -> Path:
    if configured:
        return Path(os.path.expandvars(os.path.expanduser(configured)))
    return Path.home() / "Pictures" / "Jarvis Screenshots"


def capture_raw(region=None) -> tuple[bytes, int, int]:
    """(BGRA pixels, width, height) of the whole virtual screen or a (left, top, w, h) region."""
    import mss
    with mss.mss() as grabber:
        monitor = grabber.monitors[0] if region is None else {
            "left": region[0], "top": region[1], "width": region[2], "height": region[3]}
        shot = grabber.grab(monitor)
        return bytes(shot.bgra), shot.width, shot.height


def capture_png(region=None) -> bytes:
    """PNG bytes of the whole virtual screen or a (left, top, w, h) region."""
    import mss
    import mss.tools
    with mss.mss() as grabber:
        monitor = grabber.monitors[0] if region is None else {
            "left": region[0], "top": region[1], "width": region[2], "height": region[3]}
        shot = grabber.grab(monitor)
        return mss.tools.to_png(shot.rgb, shot.size)

def _beep(frequency: int):
    """Short cue; played before the microphone opens so it is not recorded."""
    if sys.platform != "win32":
        return
    import winsound
    try:
        winsound.Beep(frequency, 60)
    except RuntimeError:
        pass

def _mute_clipboard_history() -> None:
    """Jarvis's own temporary clipboard writes never enter the history."""
    from luxai.clipboard_store import suppress
    suppress(1.5)


def _foreground_window() -> int:
    if sys.platform != "win32":
        return 0
    hwnd = int(ctypes.windll.user32.GetForegroundWindow() or 0)
    try:
        from ctypes import wintypes
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return 0  # never paste into Jarvis' own window
    except OSError:
        pass
    return hwnd
