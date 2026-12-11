"""Send one known shortcut to a verified Telegram Desktop window."""

import psutil

from luxai.default_telegram_commands import TELEGRAM_SHORTCUTS
from luxai.windows_shortcuts import external_target, press_in_window


def perform_telegram_shortcut(target, preferred_hwnd=0):
    chord = TELEGRAM_SHORTCUTS.get(target)
    if chord is None:
        raise ValueError("Неизвестная команда Telegram.")
    hwnd, pid = external_target(preferred_hwnd)
    try:
        executable = psutil.Process(pid).name().casefold()
    except (psutil.Error, OSError):
        executable = ""
    if executable != "telegram.exe":
        raise OSError("Выберите окно Telegram Desktop.")
    press_in_window(chord, hwnd, pid)
    return "Команда передана Telegram Desktop."
