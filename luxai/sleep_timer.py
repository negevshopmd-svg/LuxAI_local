"""«Sleep timer» (0.4.5j): after N minutes pause the media, mute, lock, sleep or shut the PC down.

One timer at a time for the whole Jarvis process; a new one replaces the old one and «Cancel sleep
timer» stops it. Shutting down goes through Windows' own ``shutdown /s /t 60`` so there is still a
minute (and ``shutdown /a``) to stop it. The timer lives while Jarvis runs.
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import threading
import time

MODE_LABELS = {
    "pause": "поставить на паузу",
    "mute": "выключить звук",
    "lock": "заблокировать экран",
    "sleep": "перевести ПК в сон",
    "shutdown": "выключить компьютер",
}
_lock = threading.Lock()
_timer: threading.Timer | None = None
_state = {"mode": "", "due": 0.0, "shutdown_sent": False}


def _no_window():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _fire(mode: str) -> None:
    global _timer
    with _lock:
        _timer = None
    if sys.platform != "win32":
        return
    try:
        if mode == "pause":
            import pyautogui
            pyautogui.press("playpause")
        elif mode == "mute":
            from luxai.windows_volume import windows_volume
            windows_volume(0)
        elif mode == "lock":
            ctypes.windll.user32.LockWorkStation()
        elif mode == "sleep":
            ctypes.windll.powrprof.SetSuspendState(False, False, False)
        elif mode == "shutdown":
            subprocess.run(["shutdown.exe", "/s", "/t", "60"], creationflags=_no_window(),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=15, check=False)
            with _lock:
                _state["shutdown_sent"] = True
    except Exception:  # the timer thread must never take Jarvis down
        pass


def start(target: str) -> str:
    """``target`` = "minutes||mode" (validated by the action catalog)."""
    global _timer
    minutes_text, _, mode = target.partition("||")
    minutes = int(minutes_text)
    if mode not in MODE_LABELS:
        raise ValueError("Неизвестное действие таймера сна")
    timer = threading.Timer(minutes * 60, _fire, args=(mode,))
    timer.daemon = True
    with _lock:
        if _timer is not None:
            _timer.cancel()
        _timer = timer
        _state.update(mode=mode, due=time.monotonic() + minutes * 60)
    timer.start()
    return f"Таймер сна: через {minutes} мин — {MODE_LABELS[mode]}."


def cancel() -> str:
    global _timer
    with _lock:
        timer, _timer = _timer, None
        shutdown_sent, _state["shutdown_sent"] = _state["shutdown_sent"], False
    if timer is not None:
        timer.cancel()
    if shutdown_sent and sys.platform == "win32":
        subprocess.run(["shutdown.exe", "/a"], creationflags=_no_window(), stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
        return "Выключение компьютера отменено."
    return "Таймер сна отменён." if timer is not None else "Таймер сна не был запущен."


def remaining_seconds() -> int:
    with _lock:
        if _timer is None:
            return 0
        return max(0, int(_state["due"] - time.monotonic()))
