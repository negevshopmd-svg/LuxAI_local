"""What the desktop pet can see and hear (0.4.4j), read in one background thread.

* the visible top-level windows in z-order (their top edges are ledges the pet can sit on; a window that
  covers part of an edge cuts that part off);
* the Recycle Bin icon on the desktop (UI Automation, once in a while) and whether a window covers it;
* music: a Windows media session that is playing, plus the loudness of the speakers (one peak value read
  from Core Audio — nothing is recorded) to find the beat.

Everything here is in physical pixels; ``to_logical`` turns a rectangle into Qt's coordinates on the GUI
thread. The thread only reads, sleeps between passes and never touches Qt.
"""
from __future__ import annotations

import sys
import threading
import time

RECYCLE_BIN_CLSID = "::{645FF040-5081-101B-9F08-00AA002F954E}"
RECYCLE_BIN_NAMES = {"корзина", "recycle bin", "coș de reciclare", "coşul de reciclare", "coș", "coşul de gunoi"}
SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
                "Windows.UI.Core.CoreWindow", "ApplicationManager_DesktopShellWindow"}


def ledges_from(windows: list, min_width: int = 80) -> list:
    """Visible parts of the windows' top edges: ``[(x1, x2, y, hwnd)]``.

    ``windows`` is ``[(hwnd, (left, top, right, bottom), can_sit)]`` from the top of the z-order down;
    a window higher up that covers the edge line hides that part of it.
    """
    result = []
    for index, (hwnd, rect, can_sit) in enumerate(windows):
        if not can_sit:
            continue
        left, top, right, _bottom = rect
        parts = [(left + 6, right - 6)]
        for _other, (o_left, o_top, o_right, o_bottom), _sit in windows[:index]:
            if o_top <= top <= o_bottom:
                cut = []
                for x1, x2 in parts:
                    if o_right <= x1 or o_left >= x2:
                        cut.append((x1, x2))
                        continue
                    if o_left > x1:
                        cut.append((x1, o_left))
                    if o_right < x2:
                        cut.append((o_right, x2))
                parts = cut
            if not parts:
                break
        result.extend((x1, x2, top, hwnd) for x1, x2 in parts if x2 - x1 >= min_width)
    return result


def covered(point: tuple, windows: list) -> bool:
    x, y = point
    return any(left <= x <= right and top <= y <= bottom for _hwnd, (left, top, right, bottom), _sit in windows)


class BeatFinder:
    """A beat is a peak clearly above the recent average, not closer than 0.28 s to the last one."""

    def __init__(self):
        self.average = 0.0
        self.last_beat = -1.0
        self.beats = 0
        self.last_loud = 0.0

    def push(self, peak: float, now: float) -> bool:
        peak = max(0.0, min(1.0, float(peak)))
        if peak > 0.02:
            self.last_loud = now
        beat = peak > max(0.06, self.average * 1.4) and now - self.last_beat > 0.28
        self.average = self.average * 0.9 + peak * 0.1
        if beat:
            self.last_beat = now
            self.beats += 1
        return beat


# -- Win32 (only on Windows) ---------------------------------------------------------------------------
def idle_seconds() -> float:
    """Seconds since the last mouse or keyboard input anywhere (0 when unknown)."""
    if sys.platform != "win32":
        return 0.0
    import ctypes
    from ctypes import wintypes

    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    info = LastInput()
    info.cbSize = ctypes.sizeof(LastInput)
    try:
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return max(0.0, ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0)
    except (OSError, AttributeError):
        return 0.0


def top_windows(ignore: set) -> list:
    """``[(hwnd, rect, can_sit)]`` of the visible windows, topmost first (physical pixels)."""
    import ctypes
    from ctypes import wintypes
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    found = []

    def visit(hwnd, _param):
        try:
            if hwnd in ignore or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            ex_style = user32.GetWindowLongW(hwnd, -20)
            if ex_style & 0x80 or ex_style & 0x20:  # WS_EX_TOOLWINDOW, WS_EX_TRANSPARENT
                return True
            cloaked = wintypes.DWORD(0)
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
            if cloaked.value:
                return True
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            if name.value in SKIP_CLASSES or user32.GetWindowTextLengthW(hwnd) == 0:
                return True
            rect = wintypes.RECT()
            if dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
            if rect.right - rect.left < 120 or rect.bottom - rect.top < 60:
                return True
            can_sit = not user32.IsZoomed(hwnd)
            found.append((int(hwnd), (rect.left, rect.top, rect.right, rect.bottom), bool(can_sit)))
        except Exception:
            pass
        return True

    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit)
    user32.EnumWindows(callback, 0)
    return found


def _desktop_list_view():
    import ctypes
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.FindWindowExW.restype = ctypes.c_void_p
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    progman = user32.FindWindowW("Progman", None)
    view = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None) if progman else None
    worker = None
    while not view:
        worker = user32.FindWindowExW(None, worker, "WorkerW", None)
        if not worker:
            return None
        view = user32.FindWindowExW(worker, None, "SHELLDLL_DefView", None)
    return user32.FindWindowExW(view, None, "SysListView32", None)


def recycle_bin_name() -> str:
    """The Recycle Bin's name in this Windows language («Корзина», «Recycle Bin», «Coș de reciclare»)."""
    import ctypes
    from ctypes import wintypes
    shell = ctypes.windll.shell32
    pidl = ctypes.c_void_p()
    try:
        if shell.SHParseDisplayName(RECYCLE_BIN_CLSID, None, ctypes.byref(pidl), 0, None) != 0:
            return ""
        text = wintypes.LPWSTR()
        try:
            if shell.SHGetNameFromIDList(pidl, 0, ctypes.byref(text)) != 0:
                return ""
            value = text.value or ""
            ctypes.windll.ole32.CoTaskMemFree(text)
            return value
        finally:
            ctypes.windll.ole32.CoTaskMemFree(pidl)
    except (OSError, AttributeError):
        return ""


def find_recycle_bin(automation, name: str):
    """(left, top, right, bottom) of the Recycle Bin icon on the desktop, or None."""
    import ctypes
    list_view = _desktop_list_view()
    if not list_view or not ctypes.windll.user32.IsWindowVisible(list_view):
        return None
    import comtypes.client  # noqa: F401
    from comtypes.gen import UIAutomationClient as uia
    root = automation.ElementFromHandle(ctypes.c_void_p(list_view))
    items = root.FindAll(uia.TreeScope_Children, automation.CreateTrueCondition())
    wanted = {name.casefold()} if name else set()
    wanted |= RECYCLE_BIN_NAMES
    for index in range(min(items.Length, 400)):
        element = items.GetElement(index)
        if str(element.CurrentName or "").casefold() in wanted:
            rect = element.CurrentBoundingRectangle
            if rect.right - rect.left > 8:
                return rect.left, rect.top, rect.right, rect.bottom
    return None


class PetSenses:
    """The background reader. ``snapshot()`` returns the latest dict; it never blocks the GUI."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._snapshot = {"windows": [], "bin": None, "bin_visible": False, "music": False, "beats": 0}
        self.ignore: set = set()
        self.want = {"windows": True, "bin": True, "music": True}
        self._playing = False

    def configure(self, *, windows: bool, bin: bool, music: bool):
        self.want = {"windows": windows, "bin": bin, "music": music}

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._snapshot)

    def start(self):
        if sys.platform != "win32" or (self._thread is not None and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="JarvisPetSenses", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _publish(self, **values):
        with self._lock:
            self._snapshot.update(values)

    def _run(self):
        from luxai.status_island import enter_multithreaded_apartment
        enter_multithreaded_apartment()
        beat = BeatFinder()
        meter = media = automation = loop = None
        bin_name = None
        bin_rect = None
        ticks = 0
        while not self._stop.wait(0.1):
            now = time.monotonic()
            want = dict(self.want)
            if ticks % 4 == 0 and want["windows"]:
                windows = self._safe(lambda: top_windows(set(self.ignore)), [])
                visible = bool(bin_rect) and not covered(((bin_rect[0] + bin_rect[2]) // 2, (bin_rect[1] + bin_rect[3]) // 2),
                                                         windows)
                self._publish(windows=windows, bin=bin_rect, bin_visible=visible)
            if ticks % 50 == 5 and want["bin"]:
                if automation is None:
                    automation = self._safe(self._automation, None)
                if bin_name is None:
                    bin_name = self._safe(recycle_bin_name, "")
                bin_rect = self._safe(lambda ui=automation, name=bin_name: find_recycle_bin(ui, name), None) if automation else None
            if want["music"]:
                if ticks % 10 == 0:
                    if loop is None:
                        loop = self._safe(self._new_loop, None)
                    media, self._playing = self._media_playing(media, loop)
                if self._playing:
                    if meter is None or ticks % 300 == 0:
                        meter = self._safe(self._meter, None)
                    peak = self._safe(lambda current=meter: float(current.GetPeakValue()), 0.0) if meter is not None else 0.0
                    if beat.push(peak, now):
                        self._publish(beats=beat.beats)
                music = self._playing and now - beat.last_loud < 2.5
                self._publish(music=music)
            elif ticks % 10 == 0:
                self._publish(music=False)
            ticks += 1

    @staticmethod
    def _safe(function, default):
        try:
            return function()
        except Exception:
            return default

    @staticmethod
    def _automation():
        import comtypes.client
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as uia
        return comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=uia.IUIAutomation)

    @staticmethod
    def _meter():
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        speakers = AudioUtilities.GetSpeakers()
        device = getattr(speakers, "_dev", speakers)
        return cast(device.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None), POINTER(IAudioMeterInformation))

    @staticmethod
    def _new_loop():
        import asyncio
        return asyncio.new_event_loop()

    def _media_playing(self, manager, loop):
        """(manager, True when any Windows media session is playing)."""
        if loop is None:
            return manager, False
        try:
            import asyncio
            if manager is None:
                from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

                async def request():
                    return await Manager.request_async()
                manager = loop.run_until_complete(asyncio.wait_for(request(), 5.0))
            sessions = manager.get_sessions()
            playing = any(int(session.get_playback_info().playback_status) == 4 for session in sessions)
            return manager, playing
        except Exception:
            return None, False


def monitors() -> list:
    """``[(device name, (left, top, right, bottom))]`` in physical pixels."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]
    found = []

    def visit(handle, _dc, _rect, _param):
        info = MonitorInfo()
        info.cbSize = ctypes.sizeof(MonitorInfo)
        if ctypes.windll.user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            r = info.rcMonitor
            found.append((info.szDevice, (r.left, r.top, r.right, r.bottom)))
        return True
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                  wintypes.LPARAM)(visit)
    try:
        ctypes.windll.user32.EnumDisplayMonitors(None, None, callback, 0)
    except (OSError, AttributeError):
        return []
    return found


def make_mapper(screens: list, physical: list):
    """A function physical (x, y) → logical (x, y).

    ``screens`` is ``[(name, logical rect (x, y, w, h), device pixel ratio)]`` from Qt, ``physical`` is
    ``monitors()``. Screens are matched by device name; with one screen at 100 % it is the identity.
    """
    pairs = []
    by_name = {name: (left, top, right, bottom) for name, (left, top, right, bottom) in physical}
    for name, (x, y, _w, _h), ratio in screens:
        native = by_name.get(name)
        if native is not None:
            pairs.append((native, (x, y), max(0.5, float(ratio or 1.0))))

    def mapper(px: float, py: float) -> tuple[float, float]:
        for (left, top, right, bottom), (x, y), ratio in pairs:
            if left <= px < right and top <= py < bottom:
                return x + (px - left) / ratio, y + (py - top) / ratio
        if pairs:
            (left, top, _r, _b), (x, y), ratio = pairs[0]
            return x + (px - left) / ratio, y + (py - top) / ratio
        return float(px), float(py)
    return mapper
