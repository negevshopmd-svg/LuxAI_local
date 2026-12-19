"""Trusted actions selected in Jarvis's graphical command editor.

Only manually saved terminal commands can be executed, after displaying the
full command and explicit approval. Online AI never supplies executable shell
scripts. Keyboard/mouse operations are prevalidated GUI-created macro steps.
"""
from __future__ import annotations

import base64
import ctypes
import os
import subprocess
import sys
import threading
import time
import uuid
import urllib.parse
import webbrowser
from pathlib import Path

from luxai.action_catalog import HOTKEYS, validate_step


def _type_unicode_windows(text: str):
    """Type Cyrillic/Unicode using Windows SendInput (without clipboard edits)."""
    if sys.platform != "win32":
        raise OSError("Ввод текста доступен только на Windows")
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = (
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        )

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = (
            ("dx", wintypes.LONG), ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR),
        )

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = (("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD))

    class INPUT_UNION(ctypes.Union):
        _fields_ = (("ki", KEYBDINPUT), ("mi", MOUSEINPUT),
                    ("hi", HARDWAREINPUT))

    class INPUT(ctypes.Structure):
        _fields_ = (("type", wintypes.DWORD), ("u", INPUT_UNION))

    user32 = ctypes.windll.user32
    send = user32.SendInput
    send.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    send.restype = wintypes.UINT
    # UTF-16 code units (including both halves of surrogate pairs).
    encoded = text.encode("utf-16-le")
    if len(encoded) // 2 > 350:
        raise ValueError("Слишком длинный текст")
    events = []
    for position in range(0, len(encoded), 2):
        code_unit = int.from_bytes(encoded[position:position + 2], "little")
        for flags in (0x0004, 0x0004 | 0x0002):  # UNICODE, KEYUP
            event = INPUT()
            event.type = 1
            event.u.ki = KEYBDINPUT(0, code_unit, flags, 0, 0)
            events.append(event)
    if events:
        array = (INPUT * len(events))(*events)
        count = send(len(array), array, ctypes.sizeof(INPUT))
        if count != len(array):
            raise OSError("Windows rejected keyboard input")


_mouse_hold_lock = threading.Lock()


def _launch_user_script(action: str, command: str) -> str:
    """Launch an explicitly configured script with user privileges only.

    Cloud plans and voice-wizard plans never carry these actions. Caller
    revalidates the manually saved step and requires explicit confirmation
    of the complete command on every launch.
    """
    if sys.platform != "win32":
        raise OSError("CMD и PowerShell доступны только на Windows")
    args = (
        ["cmd.exe", "/D", "/C", command]
        if action == "run_cmd"
        else ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command]
    )
    completed = subprocess.run(
        args,
        cwd=str(Path.home()),
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=25,
        check=False,
    )
    if completed.returncode != 0:
        raise OSError(f"Команда завершилась с ошибкой (код {completed.returncode}).")
    return "Команда выполнена в Windows."



def _mouse_hold(button: str, seconds: int):
    """Always release mouse even if application closes during a hold."""
    if not _mouse_hold_lock.acquire(blocking=False):
        raise RuntimeError("Другое удержание мыши ещё выполняется")

    import pyautogui as gui

    def release():
        try:
            gui.mouseDown(button=button)
            try:
                time.sleep(seconds)
            finally:
                gui.mouseUp(button=button)
        finally:
            _mouse_hold_lock.release()

    threading.Thread(target=release, daemon=True, name="JarvisMouseRelease").start()


def _play_mci_mp3(path: str):
    """Play user-selected MP3 via native Windows MCI asynchronously."""
    winmm = ctypes.windll.winmm
    alias = "jarvis_" + uuid.uuid4().hex[:15]
    command = f'open "{path}" type mpegvideo alias {alias}'
    if winmm.mciSendStringW(command, None, 0, None):
        raise OSError("Не удалось открыть MP3 через Windows MCI")
    if winmm.mciSendStringW(f"play {alias}", None, 0, None):
        winmm.mciSendStringW(f"close {alias}", None, 0, None)
        raise OSError("Не удалось воспроизвести MP3")

    def close_after_playback():
        buffer = ctypes.create_unicode_buffer(128)
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                time.sleep(0.5)
                if winmm.mciSendStringW(
                    f"status {alias} mode", buffer, len(buffer), None
                ):
                    break
                if buffer.value.lower() not in {"playing", "seeking"}:
                    break
        finally:
            winmm.mciSendStringW(f"close {alias}", None, 0, None)

    threading.Thread(
        target=close_after_playback, daemon=True, name="JarvisMP3",
    ).start()


def _app_volume(target: str):
    """Set current audio session volume for a known selected application."""
    app, value = target.split(":", 1)
    processes = {
        "telegram": ("telegram.exe",), "discord": ("discord.exe",),
        "steam": ("steam.exe", "steamwebhelper.exe"),
        "chrome": ("chrome.exe",), "firefox": ("firefox.exe",),
        "edge": ("msedge.exe",), "spotify": ("spotify.exe",),
    }
    if app not in processes:
        raise OSError("Для этого приложения нет звуковой сессии")
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities
    except ImportError as exc:
        raise OSError("Установите зависимости pycaw и comtypes через Update.bat") from exc

    comtypes.CoInitialize()
    try:
        sessions = AudioUtilities.GetAllSessions()
        matched = 0
        for session in sessions:
            try:
                if session.Process and session.Process.name().casefold() in processes[app]:
                    session.SimpleAudioVolume.SetMasterVolume(int(value) / 100, None)
                    matched += 1
            except Exception:  # COMError / psutil errors of one session (audit 7 #23)
                continue
        if matched == 0:
            raise OSError("Приложение не запущено или нет активного аудиопотока")
    finally:
        comtypes.CoUninitialize()


def _monitor_power(on: bool):
    if sys.platform != "win32":
        raise OSError("Управление экраном доступно только на Windows")
    SMTO_ABORTIFHUNG = 0x0002
    result = ctypes.c_size_t()
    ctypes.windll.user32.SendMessageTimeoutW(
        0xFFFF, 0x0112, 0xF170, -1 if on else 2,
        SMTO_ABORTIFHUNG, 1500, ctypes.byref(result),
    )
    # Windows may prevent the monitor from turning on/off depending on
    # hardware and power policy; SendMessage is a best-effort request.


def _female_sapi(text: str):
    if sys.platform != "win32":
        raise OSError("Системная озвучка доступна только на Windows")
    encoded_text = base64.b64encode(text.encode("utf-8")).decode("ascii")
    # User text is passed as a base64 literal, not executable PowerShell code.
    code = (
        "Add-Type -AssemblyName System.Speech;"
        "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$voice.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female);"
        "$voice.Speak([Text.Encoding]::UTF8.GetString("
        f"[Convert]::FromBase64String('{encoded_text}')));"
        "$voice.Dispose();"
    )
    subprocess.Popen(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
         "-EncodedCommand", base64.b64encode(code.encode("utf-16-le")).decode("ascii")],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


# ---- executing one saved action (0.4.2u, audit #44: a table of small handlers, not a 52-branch function) ----

def _windows_only(message: str) -> None:
    if sys.platform != "win32":
        raise OSError(message)


def _do_close_window(action, target):
    _windows_only("Closing Windows app windows is Windows-only")
    from luxai.screen_interact import _valid_external_window, _foreground_hwnd
    hwnd = _foreground_hwnd()
    _valid_external_window(hwnd)
    import pyautogui
    pyautogui.hotkey("alt", "f4")
    return "Запрошено закрытие активного окна."


def _do_display_info(action, target):
    from luxai.visual_click import desktop_geometry
    info = desktop_geometry()
    return f"Экран: {info['width']}×{info['height']}, виртуальное начало ({info['left']},{info['top']})."


def _do_open_recycle_bin(action, target):
    _windows_only("Windows Recycle Bin required")
    subprocess.Popen(["explorer.exe", "shell:RecycleBinFolder"], shell=False, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return "Открыл корзину Windows."


def _do_empty_recycle_bin(action, target):
    _windows_only("Windows Recycle Bin required")
    # Native Windows confirmation is still displayed (flags=0).
    # The caller must also ask the user explicitly before execution.
    result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0)
    if result != 0:
        raise OSError(f"Windows cancelled or refused emptying Recycle Bin ({result}).")
    return "Корзина Windows очищена после подтверждения."


def _do_visual_click(action, target):
    raise RuntimeError("Visual click requires live screenshot analysis and permission in Jarvis UI")


def _do_open_website(action, target):
    if not webbrowser.open(target, new=2):
        raise OSError("Не удалось открыть сайт")
    return "Открыл сайт."


def _do_search(action, target):
    params = {"q": target}
    if action == "open_first_result":
        params["btnI"] = "I"
    if not webbrowser.open("https://www.google.com/search?" + urllib.parse.urlencode(params), new=2):
        raise OSError("Не удалось открыть поисковик")
    return "Открываю первый результат через поиск Google." if action == "open_first_result" else "Открыл результаты поиска."


def _do_run_file(action, target):
    _windows_only("Открытие пользовательских файлов доступно только на Windows")
    os.startfile(target)
    return "Запускаю выбранный файл."


def _do_speak(action, target):
    return {"speak_text": target, "speak_ready": "Вас понял, сэр.", "speak_done": "Всё готово, сэр."}[action]


def _do_voice_female(action, target):
    _female_sapi(target)
    return "Запущена женская системная озвучка."


def _do_play(action, target):
    _windows_only("Воспроизведение файлов доступно только на Windows")
    if not Path(target).is_file():
        raise FileNotFoundError("Аудиофайл отсутствует")
    if action == "play_wav":
        import winsound
        winsound.PlaySound(target, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    else:
        _play_mci_mp3(target)
    return "Воспроизвожу аудиофайл."


def _do_monitor(action, target):
    _monitor_power(on=action == "monitor_on")
    return "Команда управления монитором отправлена Windows."


def _do_sleep(action, target):
    _windows_only("Спящий режим поддерживается только на Windows")
    if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
        raise OSError("Windows не разрешила спящий режим")
    return "Компьютер переведён в спящий режим."


def _do_lock(action, target):
    _windows_only("Блокировка экрана доступна только на Windows")
    if not ctypes.windll.user32.LockWorkStation():
        raise OSError("Не удалось заблокировать экран")
    return "Экран заблокирован."


def _do_app_volume(action, target):
    _windows_only("Громкость приложения поддерживается только на Windows")
    _app_volume(target)
    return "Громкость приложения изменена."


def _do_screen_text(action, target, *, cancelled=None):
    from luxai import screen_text
    if action == "ui_type_field":
        return screen_text.type_into_field(target)
    if action == "ui_hover_text":
        return screen_text.hover_text(target)
    if action in ("ui_wait_text", "ui_wait_gone"):
        return screen_text.wait_for_text(target, present=action == "ui_wait_text", cancelled=cancelled)
    button = "right" if action == "ui_right_click_text" else "left"
    return screen_text.click_text(target, button=button, clicks=2 if action == "ui_double_click_text" else 1)


def _do_switch_window(action, target):
    _windows_only("Переключение окон доступно только на Windows")
    from luxai.window_tools import switch_to_window
    return switch_to_window(target)


def _do_arrange_windows(action, target):
    from luxai.window_layout import apply_layout
    return apply_layout(target)


def _do_sleep_timer(action, target):
    from luxai import sleep_timer
    return sleep_timer.start(target) if action == "sleep_timer" else sleep_timer.cancel()


def _do_volume(action, target):
    """Set the Windows volume, or move it by a percentage; the answer is what Windows reports now."""
    _windows_only("Громкость Windows доступна только на Windows")
    from luxai.windows_volume import windows_volume
    if action == "set_volume":
        return f"Громкость Windows: {windows_volume(int(target))}%."
    if not target:  # older saved steps: two presses of the volume key
        import pyautogui
        pyautogui.press("volumeup" if action == "volume_up" else "volumedown", presses=2, interval=0.05)
        return "Громкость увеличена." if action == "volume_up" else "Громкость уменьшена."
    step = int(target) if action == "volume_up" else -int(target)
    return f"Громкость Windows: {windows_volume(max(0, min(100, windows_volume() + step)))}%."


def _do_power(action, target):
    """Shut down / restart through Windows' own command with a short delay (``shutdown /a`` stops it)."""
    _windows_only("Выключение доступно только на Windows")
    flag = "/r" if action == "restart_pc" else "/s"
    completed = subprocess.run(["shutdown.exe", flag, "/t", "5"], shell=False, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if completed.returncode != 0:
        raise OSError(f"Windows отказал (код {completed.returncode}).")
    return "Компьютер перезагрузится через 5 секунд." if action == "restart_pc" else "Компьютер выключится через 5 секунд."


_GENERAL_ACTIONS = {
    "ui_click_text": _do_screen_text, "ui_double_click_text": _do_screen_text,
    "ui_right_click_text": _do_screen_text, "ui_hover_text": _do_screen_text, "ui_type_field": _do_screen_text,
    "ui_wait_text": _do_screen_text, "ui_wait_gone": _do_screen_text, "switch_window": _do_switch_window,
    "arrange_windows": _do_arrange_windows, "sleep_timer": _do_sleep_timer, "sleep_timer_cancel": _do_sleep_timer,
    "set_volume": _do_volume, "volume_up": _do_volume, "volume_down": _do_volume,
    "shutdown_pc": _do_power, "restart_pc": _do_power,
    "close_window": _do_close_window, "display_info": _do_display_info,
    "open_recycle_bin": _do_open_recycle_bin, "empty_recycle_bin": _do_empty_recycle_bin,
    "visual_click": _do_visual_click, "noop": lambda action, target: "",
    "open_website": _do_open_website, "search_web": _do_search, "open_first_result": _do_search,
    "run_cmd": lambda action, target: _launch_user_script(action, target),
    "run_powershell": lambda action, target: _launch_user_script(action, target),
    "run_file": _do_run_file, "speak_text": _do_speak, "speak_ready": _do_speak, "speak_done": _do_speak,
    "voice_male": lambda action, target: target,  # Jarvis's normal response TTS reads this at macro completion.
    "voice_female": _do_voice_female, "play_mp3": _do_play, "play_wav": _do_play,
    "monitor_on": _do_monitor, "monitor_off": _do_monitor, "sleep_pc": _do_sleep, "lock_screen": _do_lock,
    "app_volume": _do_app_volume,
}


def _gui_mouse_move(gui, target):
    x, y = (int(part) for part in target.split(","))
    if not gui.onScreen(x, y):
        raise ValueError("Координаты за пределами экрана")
    gui.moveTo(x, y, duration=0.15)
    return "Курсор перемещён."


def _gui_hold(gui, target, button):
    _mouse_hold(button, int(target))
    return "Кнопка мыши временно удерживается."


WHEEL_NOTCH = 120  # pyautogui.scroll() on Windows sends raw wheel units: one notch of the wheel is 120


def _gui_scroll(gui, notches):
    gui.scroll(int(notches) * WHEEL_NOTCH)
    return "Прокрутка выполнена."


def _gui_drag(gui, target):
    start, end = target.split(">")
    x1, y1 = (int(part) for part in start.split(","))
    x2, y2 = (int(part) for part in end.split(","))
    if not gui.onScreen(x1, y1) or not gui.onScreen(x2, y2):
        raise ValueError("Координаты за пределами экрана")
    gui.moveTo(x1, y1, duration=0.12)
    gui.dragTo(x2, y2, duration=0.45, button="left")
    return "Перетаскивание выполнено."


def _gui_offset(gui, target, *, drag):
    dx, dy = (int(part) for part in target.split(","))
    x, y = gui.position()
    if not gui.onScreen(x + dx, y + dy):
        raise ValueError("Курсор вышел бы за пределы экрана")
    if drag:
        gui.dragRel(dx, dy, duration=0.45, button="left")
        return "Перетаскивание выполнено."
    gui.moveRel(dx, dy, duration=0.12)
    return "Курсор сдвинут."


_DIRECTIONS = {"mouse_move_up": (0, -1), "mouse_move_down": (0, 1),
               "mouse_move_left": (-1, 0), "mouse_move_right": (1, 0)}


def _gui_direction(action):
    def move(gui, target):
        sx, sy = _DIRECTIONS[action]
        return _gui_offset(gui, f"{sx * int(target)},{sy * int(target)}", drag=False)
    return move


_KEYBOARD_MOUSE_ACTIONS = {
    "hotkey": lambda gui, target: (gui.hotkey(*HOTKEYS[target], interval=0.07), f"Нажато: {target.upper()}.")[1],
    # Validated characters only; no shell, scripts or arbitrary shortcuts.
    "key_sequence": lambda gui, target: (gui.press(target.split(","), interval=0.08), "Клавиши нажаты по очереди.")[1],
    "press_key": lambda gui, target: (gui.press(target), f"Нажата клавиша {target.upper()}.")[1],
    "press_enter": lambda gui, target: (gui.press("enter"), "Нажат Enter.")[1],
    "save_document": lambda gui, target: (gui.hotkey("ctrl", "s", interval=0.08), "Нажато Ctrl+S.")[1],
    "mouse_right_click": lambda gui, target: (gui.click(button="right"), "Правый клик выполнен.")[1],
    "mouse_click": lambda gui, target: (gui.click(), "Левый клик выполнен.")[1],
    "mouse_double_click": lambda gui, target: (gui.doubleClick(interval=0.14), "Двойной клик выполнен.")[1],
    "mouse_middle_click": lambda gui, target: (gui.click(button="middle"), "Клик колёсиком выполнен.")[1],
    "mouse_scroll": lambda gui, target: _gui_scroll(gui, int(target)),
    "mouse_scroll_up": lambda gui, target: _gui_scroll(gui, int(target)),
    "mouse_scroll_down": lambda gui, target: _gui_scroll(gui, -int(target)),
    "mouse_move": _gui_mouse_move,
    "mouse_drag": _gui_drag,
    "mouse_drag_by": lambda gui, target: _gui_offset(gui, target, drag=True),
    "mouse_move_by": lambda gui, target: _gui_offset(gui, target, drag=False),
    **{action: _gui_direction(action) for action in _DIRECTIONS},
    "mouse_right_click_times": lambda gui, target: (gui.click(button="right", clicks=int(target), interval=0.15),
                                                    "Правые клики выполнены.")[1],
    "mouse_hold": lambda gui, target: _gui_hold(gui, target, "left"),
    "mouse_right_hold": lambda gui, target: _gui_hold(gui, target, "right"),
}


def execute_desktop_step(raw: dict, *, preferred_hwnd=0, approved_window=None, cancelled=None) -> str:
    """Execute one saved, validated local action after confirmation.

    CMD, PowerShell and file launching are not available to cloud plan schemas.
    Long playback and mouse-hold actions are queued, avoiding UI blocking.
    """
    step = validate_step(raw)
    action, target = step["action"], step["target"]
    if action == "steam_page":
        from luxai.steam_games import open_steam_page
        return open_steam_page(target)
    if action == "youtube_control":
        from luxai.youtube_controls import perform_youtube_control
        return perform_youtube_control(target, preferred_hwnd)
    if action == "spotify_control":
        from luxai.spotify_controls import perform_spotify_control
        return perform_spotify_control(target, preferred_hwnd)
    if action == "telegram_shortcut":
        from luxai.telegram_shortcuts import perform_telegram_shortcut
        return perform_telegram_shortcut(target, preferred_hwnd)
    if action == "chrome_shortcut":
        from luxai.chrome_shortcuts import perform_chrome_shortcut
        return perform_chrome_shortcut(target, preferred_hwnd, approved_window=approved_window)
    if action == "office_shortcut":
        from luxai.office_shortcuts import perform_office_shortcut
        return perform_office_shortcut(target, preferred_hwnd)
    if action == "windows_shortcut":
        from luxai.windows_shortcuts import perform
        return perform(target, preferred_hwnd, approved_window=approved_window)
    if action in ("ui_wait_text", "ui_wait_gone"):
        return _do_screen_text(action, target, cancelled=cancelled)
    handler = _GENERAL_ACTIONS.get(action)
    if handler is not None:
        return handler(action, target)
    if sys.platform != "win32":
        raise OSError("Это действие поддерживается только на Windows")
    if action == "type_text":
        _type_unicode_windows(target)
        return "Текст введён."
    gui_handler = _KEYBOARD_MOUSE_ACTIONS.get(action)
    if gui_handler is None:
        raise ValueError("Действие не поддерживается исполнителем")
    import pyautogui as gui
    gui.FAILSAFE = True
    gui.PAUSE = 0.06
    return gui_handler(gui, target)
