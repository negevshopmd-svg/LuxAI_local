"""Top-level windows of other programs: list them, read their program, bring one forward (0.4.5j).

Used by the «Screen» actions (switch to a window, find a caption in the front windows) and by
«Arrange windows». Jarvis's own windows, the desktop and the taskbar are never returned.
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

SHELL_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"})
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
DWMWA_CLOAKED = 14
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _user32():
    library = ctypes.WinDLL("user32", use_last_error=True)
    library.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    library.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    library.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    library.IsWindowVisible.argtypes = (wintypes.HWND,)
    library.IsIconic.argtypes = (wintypes.HWND,)
    library.IsWindow.argtypes = (wintypes.HWND,)
    library.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
    library.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    library.SetForegroundWindow.argtypes = (wintypes.HWND,)
    library.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
    library.GetForegroundWindow.restype = wintypes.HWND
    library.GetWindow.argtypes = (wintypes.HWND, ctypes.c_uint)
    library.GetWindow.restype = wintypes.HWND
    return library


def window_title(hwnd: int) -> str:
    user32 = _user32()
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(min(length, 1024) + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    return buffer.value


def window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def process_path(pid: int) -> str:
    """The full path of the program running as ``pid`` ("" when Windows does not tell)."""
    if sys.platform != "win32" or not pid:
        return ""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value
    finally:
        kernel32.CloseHandle(handle)


def _cloaked(hwnd: int) -> bool:
    try:
        value = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(value),
                                                   ctypes.sizeof(value))
        return bool(value.value)
    except (AttributeError, OSError):
        return False


def _class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(128)
    _user32().GetClassNameW(hwnd, buffer, len(buffer))
    return buffer.value


def program_windows(*, include_minimized: bool = True) -> list[int]:
    """Visible top-level windows of other programs, front to back (the Z order Windows reports)."""
    if sys.platform != "win32":
        return []
    user32 = _user32()
    own = os.getpid()
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _lparam):
        handle = int(hwnd or 0)
        try:
            if (handle and user32.IsWindowVisible(handle) and not _cloaked(handle)
                    and not user32.GetWindowLongW(handle, GWL_EXSTYLE) & WS_EX_TOOLWINDOW
                    and int(user32.GetWindow(handle, 4) or 0) == 0  # GW_OWNER: owned popups are not programs
                    and (include_minimized or not user32.IsIconic(handle))
                    and window_pid(handle) != own and _class_name(handle) not in SHELL_CLASSES
                    and window_title(handle).strip()):
                found.append(handle)
        except OSError:
            pass
        return True

    user32.EnumWindows(callback_type(visit), 0)
    return found


def bring_to_front(hwnd: int) -> bool:
    """Restore a minimized window and make it the foreground one; True when Windows agreed."""
    if sys.platform != "win32" or not hwnd:
        return False
    user32 = _user32()
    if not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    for attempt in range(2):
        if attempt:
            # Windows lets the process that sent the last input change the foreground: a tap of Alt.
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 0x0002, 0)
        user32.SetForegroundWindow(hwnd)
        for _ in range(10):
            if int(user32.GetForegroundWindow() or 0) == int(hwnd):
                return True
            time.sleep(0.03)
    return False


def find_window(title_part: str) -> int:
    """The front-most program window whose title contains ``title_part`` (case ignored), or 0."""
    wanted = " ".join(str(title_part).split()).casefold()
    if not wanted:
        return 0
    windows = program_windows()
    for hwnd in windows:
        if window_title(hwnd).casefold() == wanted:
            return hwnd
    for hwnd in windows:
        if wanted in window_title(hwnd).casefold():
            return hwnd
    return 0


def switch_to_window(title_part: str) -> str:
    hwnd = find_window(title_part)
    if not hwnd:
        raise LookupError(f"Окно «{title_part}» не найдено.")
    if not bring_to_front(hwnd):
        raise OSError(f"Windows не дал вывести окно «{window_title(hwnd)}» вперёд.")
    return f"Переключился на окно «{window_title(hwnd)}»."
