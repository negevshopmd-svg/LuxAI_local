"""«Sleep timer» (0.4.5j): after N minutes pause the media, mute, lock, sleep or shut the PC down.

One timer at a time for the whole Jarvis process; a new one replaces the old one and «Cancel sleep
timer» stops it. Shutting down goes through Windows' own ``shutdown /s /t 60`` so there is still a
minute (and ``shutdown /a``) to stop it. The timer lives while Jarvis runs.
"""
from __future__ import annotations

import ctypes
import logging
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
_state = {"due": 0.0, "shutdown_sent": False}


def _windows_shutdown(*arguments: str) -> int:
    return subprocess.run(["shutdown.exe", *arguments],
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=15, check=False).returncode


def _abort_shutdown() -> bool:
    """Call under _lock so abort cannot race the scheduling request."""
    if not _state["shutdown_sent"] or sys.platform != "win32":
        return False
    try:
        status = _windows_shutdown("/a")
    except (OSError, subprocess.SubprocessError) as exc:
        raise OSError("Windows не удалось отменить выключение компьютера.") from exc
    if status not in (0, 1116):  # ERROR_NO_SHUTDOWN_IN_PROGRESS
        raise OSError(f"Windows не удалось отменить выключение компьютера (код {status}).")
    _state["shutdown_sent"] = False
    return status == 0


def _fire(timer, mode: str) -> None:
    global _timer
    with _lock:
        if _timer is not timer:
            return
        _timer = None
        if mode == "shutdown" and sys.platform == "win32":
            try:
                _state["shutdown_sent"] = _windows_shutdown("/s", "/t", "60") == 0
            except subprocess.TimeoutExpired:
                _state["shutdown_sent"] = True  # Windows may already have accepted the request
                logging.getLogger(__name__).warning("Sleep timer shutdown request timed out")
            except OSError:
                logging.getLogger(__name__).exception("Could not schedule the sleep timer shutdown")
            return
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
    except Exception:  # the timer thread must never take Jarvis down
        pass


def start(target: str) -> str:
    """``target`` = "minutes||mode" (validated by the action catalog)."""
    global _timer
    minutes_text, _, mode = target.partition("||")
    minutes = int(minutes_text)
    if mode not in MODE_LABELS:
        raise ValueError("Неизвестное действие таймера сна")
    timer = threading.Timer(minutes * 60, lambda: _fire(timer, mode))
    timer.daemon = True
    with _lock:
        _abort_shutdown()
        if _timer is not None:
            _timer.cancel()
        _timer = timer
        _state["due"] = time.monotonic() + minutes * 60
        timer.start()
    return f"Таймер сна: через {minutes} мин — {MODE_LABELS[mode]}."


def cancel() -> str:
    global _timer
    with _lock:
        timer, _timer = _timer, None
        if timer is not None:
            timer.cancel()
        if _abort_shutdown():
            return "Выключение компьютера отменено."
    return "Таймер сна отменён." if timer is not None else "Таймер сна не был запущен."


def remaining_seconds() -> int:
    with _lock:
        if _timer is None:
            return 0
        return max(0, int(_state["due"] - time.monotonic()))
