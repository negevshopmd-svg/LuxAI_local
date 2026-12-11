"""Send a fixed Chrome shortcut to a verified Chrome window."""

import psutil

from luxai import keys
from luxai.default_chrome_commands import CHROME_SHORTCUTS
from luxai.screen_interact import _foreground_hwnd, _valid_external_window
from luxai.window_tools import bring_to_front
from luxai.windows_shortcuts import external_target


def chrome_target(preferred_hwnd=0):
    hwnd, pid = external_target(preferred_hwnd)
    try:
        executable = psutil.Process(pid).name().casefold()
    except (psutil.Error, OSError):
        executable = ""
    if executable != "chrome.exe":
        raise OSError("Выберите окно Google Chrome.")
    return hwnd, pid


def perform_chrome_shortcut(target, preferred_hwnd=0, *, approved_window=None):
    chords = CHROME_SHORTCUTS.get(target)
    if chords is None:
        raise ValueError("Неизвестная команда Google Chrome.")
    hwnd, pid = chrome_target(preferred_hwnd)
    if target == "close_window" and approved_window != (hwnd, pid):
        raise OSError("Закрытие этого окна Chrome не подтверждено.")
    if _foreground_hwnd() != hwnd and not bring_to_front(hwnd):
        raise OSError("Не удалось активировать целевое окно.")
    keys.release_modifiers(include_ctrl=True)
    for chord in chords:
        if _valid_external_window(hwnd)[0] != pid or _foreground_hwnd() != hwnd:
            raise OSError("Активное окно изменилось.")
        keys.press(*chord)
    return "Команда передана Google Chrome."
