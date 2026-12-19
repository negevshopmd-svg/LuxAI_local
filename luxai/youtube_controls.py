"""Fixed YouTube shortcuts. Never send input to an arbitrary foreground app."""
import re
import webbrowser

import psutil

from luxai import keys
from luxai.default_youtube_commands import YOUTUBE_SHORTCUTS, YOUTUBE_URLS
from luxai.screen_interact import _foreground_hwnd, _valid_external_window
from luxai.window_tools import bring_to_front
from luxai.windows_shortcuts import external_target


def _player_title(title):
    return bool(re.search(r"(?: - |^)(?:\(\d+\) )?YouTube(?:\s+[-—–|]\s+[^:]+)?$", title.strip(), re.I))


def _input_focused():
    """Refuse to type into address bars, comments, search or password controls."""
    import comtypes
    import comtypes.client
    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as uia
    automation = comtypes.client.CreateObject(
        "{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=uia.IUIAutomation)
    field = automation.GetFocusedElement()
    return not field or field.CurrentIsPassword or field.CurrentControlType in (50004, 50003)


def perform_youtube_control(target, preferred_hwnd=0):
    if target in YOUTUBE_URLS:
        if not webbrowser.open(YOUTUBE_URLS[target], new=2):
            raise OSError("Не удалось открыть YouTube.")
        return "Запрошено открытие раздела YouTube."
    if target not in YOUTUBE_SHORTCUTS:
        raise ValueError("Неизвестная команда YouTube.")
    hwnd, pid = external_target(preferred_hwnd)
    try:
        name = psutil.Process(pid).name().casefold()
    except (psutil.Error, OSError):
        name = ""
    snapshot = _valid_external_window(hwnd)
    if (name not in {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
            or snapshot[0] != pid or not _player_title(snapshot[1])):
        raise OSError("Выберите вкладку YouTube и нажмите на проигрыватель.")
    if _foreground_hwnd() != hwnd and not bring_to_front(hwnd):
        raise OSError("Не удалось активировать целевое окно.")
    try:
        editing = _input_focused()
    except Exception:
        editing = True
    if editing:
        raise OSError("Выберите вкладку YouTube и нажмите на проигрыватель.")
    if _foreground_hwnd() != hwnd or _valid_external_window(hwnd) != snapshot:
        raise OSError("Активное окно изменилось.")
    keys.release_modifiers(include_ctrl=True)
    if _valid_external_window(hwnd) != snapshot or _foreground_hwnd() != hwnd:
        raise OSError("Активное окно изменилось.")
    keys.press(*YOUTUBE_SHORTCUTS[target])
    return "Команда передана проигрывателю YouTube."
