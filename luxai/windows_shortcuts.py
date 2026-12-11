"""Execute the fixed shortcuts used by the local Windows command presets."""
from __future__ import annotations

import sys

from luxai import keys
from luxai.action_circle import is_own_window
from luxai.screen_interact import _foreground_hwnd, _valid_external_window
from luxai.win32 import get_user32
from luxai.window_tools import bring_to_front

WINDOWS_11_BUILD = 22000
SHELL_SHORTCUTS = {
    "switch_window": ("alt", "tab"),
    "task_view": ("win", "tab"),
    "desktop_new": ("win", "ctrl", "d"),
    "desktop_next": ("win", "ctrl", "right"),
    "desktop_previous": ("win", "ctrl", "left"),
    "search": ("win", "s"),
    "run_dialog": ("win", "r"),
    "settings": ("win", "i"),
    "task_manager": ("ctrl", "shift", "esc"),
    "start": ("win",),
    "quick_link": ("win", "x"),
    "notifications": ("win", "n"),
    "quick_settings": ("win", "a"),
    "widgets": ("win", "w"),
    "input_language": ("win", "space"),
    "magnifier_on": ("win", "numpad_add"),
    "magnifier_off": ("win", "esc"),
    "narrator": ("win", "ctrl", "enter"),
    "snip": ("win", "shift", "s"),
    "screenshot": ("win", "print_screen"),
    "project": ("win", "p"),
}
WINDOW_SHORTCUTS = {
    "clipboard": ("win", "v"),
    "snap_left": ("win", "left"),
    "snap_right": ("win", "right"),
    "voice_typing": ("win", "h"),
    "emoji": ("win", "period"),
    "copy": ("ctrl", "c"),
    "paste": ("ctrl", "v"),
    "cut": ("ctrl", "x"),
    "undo": ("ctrl", "z"),
    "redo": ("ctrl", "y"),
    "select_all": ("ctrl", "a"),
}
WINDOW_MODES = {"maximize": 3, "minimize": 6}  # SW_MAXIMIZE, SW_MINIMIZE
SUPPORTED = frozenset(SHELL_SHORTCUTS | WINDOW_SHORTCUTS | WINDOW_MODES) | {"close", "mute"}


def external_target(preferred_hwnd=0):
    """Use the foreground application, or the last one when Jarvis owns focus."""
    current = _foreground_hwnd()
    hwnd = preferred_hwnd if is_own_window(current) else current
    try:
        pid, _ = _valid_external_window(hwnd)
    except (OSError, ValueError) as error:
        raise OSError("Сначала выберите окно другой программы.") from error
    return hwnd, pid


def press_in_window(chord, hwnd, pid):
    """Focus the selected window and send a chord only while it still owns focus."""
    if _foreground_hwnd() != hwnd and not bring_to_front(hwnd):
        raise OSError("Не удалось активировать целевое окно.")
    keys.release_modifiers(include_ctrl=True)
    if _valid_external_window(hwnd)[0] != pid or _foreground_hwnd() != hwnd:
        raise OSError("Активное окно изменилось.")
    keys.press(*chord)


def perform(target, preferred_hwnd=0, *, approved_window=None):
    """Dispatch a local preset. A close requires the window approved by the user."""
    if sys.platform != "win32":
        raise OSError("Это действие поддерживается только на Windows")
    if target in WINDOW_SHORTCUTS:
        press_in_window(WINDOW_SHORTCUTS[target], *external_target(preferred_hwnd))
    elif target in WINDOW_MODES:
        hwnd, _ = external_target(preferred_hwnd)
        if not get_user32().ShowWindowAsync(hwnd, WINDOW_MODES[target]):
            raise OSError("Windows не приняла команду.")
    elif target == "close":
        if approved_window is None or external_target(preferred_hwnd) != approved_window:
            raise OSError("Активное окно изменилось.")
        if not get_user32().PostMessageW(approved_window[0], 0x0010, 0, 0):  # WM_CLOSE
            raise OSError("Windows не приняла команду.")
    elif target == "mute":
        _mute()
        return "Звук выключен."
    else:
        _shell_input(target)
    return "Команда передана Windows."


def _mute():
    import comtypes
    from luxai.windows_volume import _endpoint_volume

    comtypes.CoInitialize()
    try:
        endpoint = _endpoint_volume()
        if endpoint is None:
            raise OSError("Windows не нашёл активное устройство вывода звука.")
        endpoint.SetMute(1, None)
        if not endpoint.GetMute():
            raise OSError("Windows не приняла команду.")
    finally:
        comtypes.CoUninitialize()


def _shell_input(target):
    chord = SHELL_SHORTCUTS[target]
    if target in {"notifications", "widgets"} and sys.getwindowsversion().build < WINDOWS_11_BUILD:
        if target == "widgets":
            raise OSError("Панель виджетов доступна в Windows 11.")
        chord = ("win", "a")  # The Windows 10 Action Center includes both areas.
    keys.release_modifiers(include_ctrl=True)
    keys.press(*chord)
