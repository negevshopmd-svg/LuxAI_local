"""Action palette definitions and validated parameters for user-created macros.

Only these concrete actions may be executed. 0.4.5j: the palette has every action of the
Luxify-style picker (screen text, mouse drags and moves, sleep timer, window layouts, ...).
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

CATEGORIES = [
    ("Все действия", "layers-3"),
    ("Запуск", "rocket"),
    ("Клавиши", "keyboard"),
    ("Мышь", "mouse-pointer-2"),
    ("Экран", "scan"),
    ("Программа", "clock"),
    ("Озвучка", "mic"),
    ("Звук", "volume-2"),
    ("Система", "monitor"),
    ("Браузер", "globe"),
    ("Файлы", "folder"),
]

# id, category, title, short description, available. Order inside a category = order in the picker.
_ACTIONS = [
    # Запуск
    ("close_program", "Запуск", "Закрыть программу", "Закрывает все окна выбранной программы", True),
    ("run_file", "Запуск", "Запустить файл или программу", "Открывает выбранный на компьютере файл или приложение", True),
    ("open_program", "Запуск", "Открыть программу", "Ищет программу по названию и запускает, путь знать не нужно", True),
    ("open_app", "Запуск", "Открыть приложение из списка", "Telegram, Discord, Steam, браузеры, Блокнот и другие", True),
    ("launch_game", "Запуск", "Запустить игру Steam", "Dota 2, Counter-Strike 2, War Thunder", True),
    ("open_website", "Запуск", "Открыть сайт", "Открывает адрес сайта в браузере", True),
    ("run_cmd", "Запуск", "Выполнить команду CMD", "Запускает вашу команду в командной строке", True),
    ("run_powershell", "Запуск", "Выполнить команду PowerShell", "Запускает вашу команду или скрипт PowerShell", True),
    # Клавиши
    ("type_text", "Клавиши", "Ввести текст", "Печатает текст в активном окне", True),
    ("steam_page", "Программа", "Раздел Steam", "Открывает выбранный раздел в клиенте Steam", True),
    ("youtube_control", "Программа", "Команда YouTube", "Управляет проигрывателем YouTube и открывает разделы сайта", True),
    ("spotify_control", "Программа", "Команда Spotify", "Управляет воспроизведением, громкостью и разделами Spotify Desktop", True),
    ("telegram_shortcut", "Клавиши", "Команда Telegram Desktop", "Отправляет выбранное сочетание в окно Telegram Desktop", True),
    ("chrome_shortcut", "Клавиши", "Команда Google Chrome", "Отправляет выбранное сочетание в окно Google Chrome", True),
    ("office_shortcut", "Клавиши", "Команда Microsoft Office", "Отправляет выбранное сочетание в окно Word, Excel или PowerPoint", True),
    ("office_assist", "Программа", "Файл Office с AI", "Готовит создание или правку файла Office в чате", True),
    ("windows_shortcut", "Система", "Команда Windows", "Выполняет выбранную встроенную команду Windows", True),
    ("hotkey", "Клавиши", "Нажать клавишу или сочетание", "Например Ctrl+C, Alt+Tab или Ctrl+Shift+Esc", True),
    ("press_enter", "Клавиши", "Нажать Enter", "Подтверждает ввод в активном окне", True),
    ("save_document", "Клавиши", "Сохранить (Ctrl+S)", "Сохраняет документ в активном окне", True),
    ("press_key", "Клавиши", "Нажать одну клавишу", "Буквы, цифры, F1–F12 и стандартные клавиши", True),
    ("key_sequence", "Клавиши", "Последовательность клавиш", "По очереди нажимает 2–24 буквы или цифры, например Q,W,E,R,D", True),
    # Мышь
    ("mouse_double_click", "Мышь", "Двойной клик", "Двойной щелчок левой кнопкой там, где курсор", True),
    ("mouse_hold", "Мышь", "Зажать левую кнопку", "Держит левую кнопку нужное число секунд", True),
    ("mouse_right_hold", "Мышь", "Зажать правую кнопку", "Держит правую кнопку нужное число секунд", True),
    ("mouse_middle_click", "Мышь", "Клик колесом", "Нажимает на колесо мыши", True),
    ("mouse_click", "Мышь", "Левый клик", "Щелчок левой кнопкой там, где курсор", True),
    ("mouse_move", "Мышь", "Переместить курсор в координаты", "Ставит курсор в точку X,Y на экране", True),
    ("mouse_drag", "Мышь", "Перетащить из точки в точку", "Зажимает кнопку в одной точке и отпускает в другой", True),
    ("mouse_drag_by", "Мышь", "Перетащить от текущей точки", "Тянет от места курсора на заданное смещение", True),
    ("mouse_right_click", "Мышь", "Правый клик", "Щелчок правой кнопкой, обычно открывает меню", True),
    ("mouse_right_click_times", "Мышь", "Правый клик несколько раз", "Повторяет правый щелчок 2–20 раз", True),
    ("mouse_scroll_up", "Мышь", "Прокрутить вверх", "Крутит колесо вверх на нужное число щелчков", True),
    ("mouse_scroll_down", "Мышь", "Прокрутить вниз", "Крутит колесо вниз на нужное число щелчков", True),
    ("mouse_scroll", "Мышь", "Прокрутить колесо", "Плюс — вверх, минус — вниз", True),
    ("mouse_move_by", "Мышь", "Сдвинуть курсор", "Сдвигает курсор на X,Y от его места", True),
    ("mouse_move_up", "Мышь", "Сдвинуть курсор вверх", "Поднимает курсор на заданное число пикселей", True),
    ("mouse_move_left", "Мышь", "Сдвинуть курсор влево", "Сдвигает курсор влево на заданное число пикселей", True),
    ("mouse_move_down", "Мышь", "Сдвинуть курсор вниз", "Опускает курсор на заданное число пикселей", True),
    ("mouse_move_right", "Мышь", "Сдвинуть курсор вправо", "Сдвигает курсор вправо на заданное число пикселей", True),
    # Экран (Windows UI Automation: the names the programs give their buttons and fields, all on this PC)
    ("ui_click_text", "Экран", "Нажать по тексту", "Находит кнопку или пункт с этой надписью и нажимает", True),
    ("ui_type_field", "Экран", "Ввести в поле", "Находит поле по его подписи и печатает в него текст", True),
    ("ui_double_click_text", "Экран", "Двойное нажатие по тексту", "Дважды щёлкает по элементу с этой надписью", True),
    ("ui_right_click_text", "Экран", "Правый клик по тексту", "Открывает меню элемента с этой надписью", True),
    ("ui_hover_text", "Экран", "Навести курсор на текст", "Ставит курсор на элемент — для подсказок и меню", True),
    ("ui_wait_text", "Экран", "Ждать появления текста", "Ждёт, пока на экране появится элемент с этой надписью", True),
    ("ui_wait_gone", "Экран", "Ждать исчезновения текста", "Ждёт, пока пропадёт надпись, например «Загрузка…»", True),
    ("switch_window", "Экран", "Переключиться на окно", "Выводит окно с этим названием на передний план", True),
    ("visual_click", "Экран", "Найти объект на снимке и нажать", "Снимок окна, облачное зрение и 1–10 кликов после подтверждения", True),
    # Программа
    ("run_command", "Программа", "Запустить команду", "Выполняет другую вашу команду как шаг этой", True),
    ("wait_ms", "Программа", "Пауза в миллисекундах", "Короткая задержка между шагами", True),
    ("wait_minutes", "Программа", "Пауза в минутах", "Ждёт 1–10 минут, окно Jarvis не зависает", True),
    ("wait_seconds", "Программа", "Пауза в секундах", "Ждёт 1–30 секунд до следующего действия", True),
    ("tray_minimize", "Программа", "Свернуть Jarvis в трей", "Прячет окно Jarvis в область уведомлений", True),
    ("close_window", "Программа", "Закрыть активное окно", "Закрывает только окно другой программы после подтверждения", True),
    ("noop", "Программа", "Пустое действие", "Не выполняет никаких действий — разделитель шагов", True),
    ("discord_research_dm", "Программа", "Найти факты и написать в Discord", "Wikipedia → поиск @пользователя в Discord → черновик → подтверждение отправки", True),
    ("discord_screen_review", "Программа", "Найти человека в Discord и пересказать снимок", "Открыть Discord → два локальных снимка → подтверждённый пользователь → резюме", True),
    ("discord_open_dm", "Программа", "Открыть контакт Discord", "Найти контакт по снимку, открыть и проверить заголовок чата", True),
    ("discord_send_text", "Программа", "Подготовить Discord DM", "Проверить адресата и черновик, затем спросить разрешение на отправку", True),
    ("research_notepad_facts", "Программа", "Три факта в Блокнот", "Wikipedia → три подтверждённых предложения → Блокнот → копировать", True),
    # Озвучка
    ("speak_text", "Озвучка", "Произнести текст", "Произносит указанный текст голосом Jarvis", True),
    ("speak_ready", "Озвучка", "Вас понял, сэр", "Готовая фраза подтверждения", True),
    ("speak_done", "Озвучка", "Всё готово, сэр", "Готовая фраза завершения", True),
    # Звук
    ("play_mp3", "Звук", "Воспроизвести MP3", "Проигрывает выбранный файл MP3", True),
    ("play_wav", "Звук", "Воспроизвести WAV", "Проигрывает выбранный файл WAV", True),
    ("app_volume", "Звук", "Громкость приложения", "Меняет громкость одной программы, а не всей системы", True),
    ("voice_female", "Звук", "Произнести женским голосом", "Читает текст женским голосом Windows", True),
    ("voice_male", "Звук", "Произнести мужским голосом", "Читает текст голосом Jarvis", True),
    ("time", "Звук", "Сказать время", "Jarvis называет текущее время", True),
    # Система
    ("monitor_on", "Система", "Включить монитор", "Будит погасший экран", True),
    ("monitor_off", "Система", "Выключить монитор", "Гасит экран, компьютер продолжает работать", True),
    ("lock_screen", "Система", "Заблокировать экран", "Блокирует Windows, вход снова по паролю", True),
    ("sleep_timer_cancel", "Система", "Отменить таймер сна", "Снимает таймер сна, если он запущен", True),
    ("arrange_windows", "Система", "Расставить окна", "Ставит окна по запомненной раскладке и открывает недостающие программы", True),
    ("sleep_pc", "Система", "Спящий режим", "Усыпляет компьютер, открытые программы сохраняются", True),
    ("sleep_timer", "Система", "Таймер сна", "Через заданное время ставит паузу, выключает звук, блокирует, усыпляет или выключает ПК", True),
    ("volume_up", "Система", "Увеличить громкость", "Делает звук Windows громче на заданный процент", True),
    ("volume_down", "Система", "Уменьшить громкость", "Делает звук Windows тише на заданный процент", True),
    ("set_volume", "Система", "Установить громкость", "Ставит громкость Windows на точное значение", True),
    ("minimize_windows", "Система", "Свернуть все окна", "Сворачивает открытые окна Windows", True),
    ("display_info", "Система", "Размеры экранов", "Реальные координаты и размеры виртуального рабочего стола", True),
    ("shutdown_pc", "Система", "Выключить компьютер", "Завершает работу Windows после подтверждения", True),
    ("restart_pc", "Система", "Перезагрузить компьютер", "Перезапускает Windows после подтверждения", True),
    # Браузер
    ("search_web", "Браузер", "Найти в интернете", "Открывает результаты поиска по запросу", True),
    ("open_first_result", "Браузер", "Открыть первый результат поиска", "Открывает первый найденный результат через поисковик", True),
    # Файлы
    ("open_user_file", "Файлы", "Открыть файл по имени", "Ищет на рабочем столе, в Документах или Загрузках и открывает через Windows", True),
    ("create_file", "Файлы", "Создать файл", "Создаёт новый файл без перезаписи существующего", True),
    ("create_folder", "Файлы", "Создать папку", "Создаёт новую папку в выбранном месте", True),
    ("list_files", "Файлы", "Показать файлы", "Показывает имена файлов в выбранной папке", True),
    ("open_recycle_bin", "Файлы", "Открыть корзину Windows", "Открывает системную корзину через Проводник", True),
    ("empty_recycle_bin", "Файлы", "Очистить корзину Windows", "Безвозвратно удалить файлы из корзины только после явного подтверждения", True),
]

# Presentation metadata stays separate from the execution and parameter schema.
ACTION_ICONS = {
    "youtube_control": "play",
    "spotify_control": "file-music",
    "open_app": "app-window", "steam_page": "app-window", "launch_game": "gamepad-2", "run_file": "file",
    "close_program": "circle-x", "open_program": "app-window",
    "discord_research_dm": "file-search", "discord_screen_review": "monitor-check",
    "discord_open_dm": "user-round", "discord_send_text": "message-square",
    "research_notepad_facts": "notebook-pen", "open_user_file": "file-text",
    "open_website": "globe", "run_cmd": "terminal", "run_powershell": "terminal",
    "type_text": "text-cursor-input", "press_enter": "corner-down-left", "save_document": "save",
    "hotkey": "keyboard", "press_key": "keyboard", "key_sequence": "keyboard",
    "mouse_double_click": "mouse-pointer-click", "mouse_right_click": "mouse",
    "mouse_click": "mouse", "visual_click": "scan-eye", "close_window": "x",
    "display_info": "monitor", "open_recycle_bin": "trash-2", "empty_recycle_bin": "trash-2",
    "mouse_scroll": "mouse", "mouse_scroll_up": "mouse", "mouse_scroll_down": "mouse",
    "mouse_move": "move", "mouse_hold": "mouse-pointer-click", "mouse_right_hold": "mouse-pointer-click",
    "mouse_drag": "mouse-pointer-2", "mouse_drag_by": "mouse-pointer-2",
    "mouse_right_click_times": "mouse-pointer-click", "mouse_move_by": "mouse-pointer-2",
    "mouse_move_up": "arrow-up", "mouse_move_left": "arrow-left",
    "mouse_move_down": "arrow-down", "mouse_move_right": "arrow-right",
    "ui_click_text": "scan-text", "ui_type_field": "text-cursor", "ui_double_click_text": "scan-text",
    "ui_right_click_text": "scan-text", "ui_hover_text": "mouse-pointer-2",
    "ui_wait_text": "hourglass", "ui_wait_gone": "eye-off", "switch_window": "app-window",
    "run_command": "list-video", "wait_ms": "clock", "noop": "minus", "wait_seconds": "clock-3",
    "wait_minutes": "clock", "tray_minimize": "panel-bottom-close",
    "speak_text": "mic", "speak_ready": "circle-check", "speak_done": "check-check",
    "play_mp3": "music-2", "play_wav": "audio-lines", "volume_up": "volume-2",
    "volume_down": "volume-1", "set_volume": "sliders-horizontal", "app_volume": "sliders-horizontal",
    "voice_female": "mic", "voice_male": "mic", "time": "clock-3",
    "monitor_on": "monitor", "monitor_off": "monitor-off", "lock_screen": "lock-keyhole",
    "sleep_pc": "moon", "sleep_timer": "timer", "sleep_timer_cancel": "timer-off",
    "arrange_windows": "layout-dashboard", "minimize_windows": "panels-top-left",
    "shutdown_pc": "power", "restart_pc": "rotate-cw",
    "search_web": "search", "open_first_result": "external-link", "create_file": "file-plus-2",
    "create_folder": "folder-plus", "list_files": "folder-open",
}
# «Changes the system» badge in the picker (orange, like Luxify's warning chip).
SYSTEM_CHANGING = frozenset({"run_cmd", "run_powershell", "shutdown_pc", "restart_pc"})
# Steps that may take a while (waiting for a caption, a program starting, a drag): run off the Qt thread.
WORKER_ACTIONS = frozenset({
    "display_info", "mouse_move", "mouse_right_click", "mouse_click",
    "mouse_drag", "mouse_drag_by", "mouse_move_by", "mouse_move_up", "mouse_move_down", "mouse_move_left",
    "mouse_move_right", "mouse_right_click_times", "mouse_scroll_up", "mouse_scroll_down",
    "ui_click_text", "ui_double_click_text", "ui_right_click_text", "ui_hover_text", "ui_type_field",
    "ui_wait_text", "ui_wait_gone", "switch_window", "arrange_windows", "sleep_timer_cancel",
})
# Steps that ask «are you sure?» every time they run (the text says what will happen).
CONFIRMED_ACTIONS = {
    "shutdown_pc": "⚠ Выключить компьютер через 5 секунд? Несохранённые данные будут потеряны.",
    "restart_pc": "⚠ Перезагрузить компьютер через 5 секунд? Несохранённые данные будут потеряны.",
}


def confirmation_text(step: dict) -> str:
    """The question to ask before this step runs, or "" when it runs without one."""
    action = step.get("action")
    if action == "sleep_timer" and str(step.get("target", "")).endswith(("||sleep", "||shutdown")):
        minutes, _, mode = str(step["target"]).partition("||")
        what = "выключит компьютер" if mode == "shutdown" else "переведёт компьютер в сон"
        return f"⚠ Запустить таймер сна? Через {minutes} мин Jarvis {what}."
    return CONFIRMED_ACTIONS.get(action, "")
_CATEGORY_ICONS = dict(CATEGORIES)

CATALOG = {
    action: {
        "id": action, "category": category, "title": title,
        "description": description, "available": available,
        "icon": ACTION_ICONS.get(action, _CATEGORY_ICONS[category]),
        "system": action in SYSTEM_CHANGING,
    }
    for action, category, title, description, available in _ACTIONS
}

# Only common combinations; the user cannot inject shell or arbitrary key names.
HOTKEYS = {
    "ctrl+c": ("ctrl", "c"),
    "ctrl+v": ("ctrl", "v"),
    "ctrl+x": ("ctrl", "x"),
    "ctrl+a": ("ctrl", "a"),
    "ctrl+s": ("ctrl", "s"),
    "ctrl+z": ("ctrl", "z"),
    "ctrl+f": ("ctrl", "f"),
    "alt+tab": ("alt", "tab"),
    "ctrl+shift+esc": ("ctrl", "shift", "esc"),
    "win+d": ("win", "d"),
}

SINGLE_KEYS = set("abcdefghijklmnopqrstuvwxyz0123456789") | {"enter", "space", "tab", "esc", "backspace", "delete", "insert", "home", "end", "up", "down", "left", "right", "pageup", "pagedown"} | {f"f{i}" for i in range(1, 13)}
HOTKEYS.update({f"ctrl+{key}": ("ctrl", key) for key in "abcdefghijklmnopqrstuvwxyz"})

NO_TARGET = {
    "time", "minimize_windows", "press_enter", "save_document",
    "mouse_click", "mouse_right_click", "mouse_double_click", "volume_up", "volume_down",
    "lock_screen", "list_files", "speak_ready", "speak_done", "noop",
    "mouse_middle_click", "monitor_on", "monitor_off", "sleep_pc", "tray_minimize",
    "display_info", "empty_recycle_bin", "open_recycle_bin", "close_window",
    "sleep_timer_cancel", "shutdown_pc", "restart_pc",
}


def validate_website(value: str) -> str:
    """Validate user-supplied HTTPS web page before opening it in a browser."""
    if not isinstance(value, str) or not 1 <= len(value) <= 400:
        raise ValueError("Введите HTTPS-адрес сайта")
    try:
        parts = urlsplit(value.strip())
        hostname = parts.hostname or ""
    except ValueError:
        raise ValueError("Некорректный адрес сайта") from None
    if (
        parts.scheme != "https" or not hostname or parts.username or parts.password
        or parts.port not in (None, 443) or parts.fragment
    ):
        raise ValueError("Разрешены только обычные HTTPS-адреса")
    if hostname.casefold() in {"localhost", "localhost.localdomain"} or hostname.lower().endswith((".local", ".internal")):
        raise ValueError("Локальные адреса не разрешены")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        if "." not in hostname or not re.fullmatch(r"[A-Za-z0-9.-]+", hostname):
            raise ValueError("Некорректное доменное имя") from None
    else:
        raise ValueError("Используйте доменное имя, а не IP-адрес")
    return value.strip()


# ---- step validation (0.4.2u, audit #44: one small checker per action instead of a 61-branch function) ----
# Every checker gets (target, raw step) and returns (canonical target, location or None).

def _plain_text(target, limit, message, *, forbid=lambda ch: ord(ch) < 32):
    if not isinstance(target, str) or not target.strip() or len(target) > limit or any(forbid(ch) for ch in target):
        raise ValueError(message)
    return target.strip()


def _int_in(target, low, high, type_message, range_message, *, allow_zero=True):
    try:
        value = int(target)
    except (TypeError, ValueError):
        raise ValueError(type_message) from None
    if not low <= value <= high or (not allow_zero and value == 0):
        raise ValueError(range_message)
    return str(value)


def _v_discord_send_text(target, raw):
    from luxai.discord_research import validate_discord_text_target
    person, body = validate_discord_text_target(target)
    return person + "||" + body, None


def _v_research_notepad(target, raw):
    from luxai.research_notepad import validate_research_topic
    return validate_research_topic(target), None


def _v_discord_review_user(target, raw):
    from luxai.discord_screen_review import validate_discord_review_user
    return validate_discord_review_user(target), None


def _v_open_app(target, raw):
    from luxai.command_registry import APP_TARGETS  # lazy, avoids import loop
    if target not in APP_TARGETS:
        raise ValueError("Выберите приложение из списка")
    return target, None


def _v_launch_game(target, raw):
    from luxai.steam_games import GAMES
    if target not in GAMES:
        raise ValueError("Выберите игру Steam из списка")
    return target, None


def _v_create(target, raw):
    from luxai.file_actions import safe_name
    return safe_name(str(target or ""), is_folder=raw.get("action") == "create_folder"), raw.get("location", "desktop")


def _v_open_user_file(target, raw):
    # Explicit basename only. The actual file must be resolved only
    # when the command runs, so user-created shortcuts survive renames.
    value = str(target or "").strip().strip("'\"«»“”")
    if (not 1 <= len(value) <= 180 or value in (".", "..") or ".." in value
            or any(ord(c) < 32 or c in '\\/:*?"<>|' for c in value)):
        raise ValueError("Укажите только имя файла без пути, например Отчёт.docx")
    return value, raw.get("location", "desktop")


def _v_list_files(target, raw):
    return "", raw.get("location", "desktop")


def _v_search_web(target, raw):
    return _plain_text(target, 150, "Введите поисковый запрос (до 150 символов)"), None


def _v_text(target, raw):
    return _plain_text(target, 350, "Введите текст длиной до 350 символов", forbid=lambda ch: ord(ch) in (0, 127)), None


def _v_shell(target, raw):
    # Only a user-created macro may carry these steps; cloud schemas reject
    # them. Execution also shows the FULL command for approval every time.
    if not isinstance(target, str) or not 1 <= len(target.strip()) <= 500:
        raise ValueError("Введите команду длиной до 500 символов")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in target):
        raise ValueError("Только одна строка команды без управляющих символов")
    return target.strip(), None


def _v_local_file(target, raw):
    from pathlib import Path
    action = raw.get("action")
    if not isinstance(target, str) or len(target) > 350 or not Path(target).is_absolute():
        raise ValueError("Выберите локальный аудиофайл через «Обзор»")
    if action != "run_file" and Path(target).suffix.casefold() != (".mp3" if action == "play_mp3" else ".wav"):
        raise ValueError("Неверный формат звукового файла")
    if not Path(target).is_file():
        raise ValueError("Звуковой файл не найден")
    return str(Path(target).resolve()), None


def _v_voice(target, raw):
    if not isinstance(target, str) or not 1 <= len(target.strip()) <= 350:
        raise ValueError("Введите текст озвучки (до 350 символов)")
    return target.strip(), None


def _v_app_volume(target, raw):
    from luxai.command_registry import APP_TARGETS
    match = re.fullmatch(r"([a-z]+):(100|[0-9]{1,2})", str(target))
    if not match or match.group(1) not in APP_TARGETS:
        raise ValueError("Выберите приложение и громкость от 0 до 100%")
    return f"{match.group(1)}:{int(match.group(2))}", None


def _v_hold(target, raw):
    return _int_in(target, 1, 5, "Длительность удержания должна быть от 1 до 5 секунд",
                   "Удержание ограничено 5 секундами"), None


def _v_wait_minutes(target, raw):
    return _int_in(target, 1, 10, "Пауза должна быть от 1 до 10 минут", "Пауза должна быть от 1 до 10 минут"), None


def _v_wait_seconds(target, raw):
    return _int_in(target, 1, 30, "Пауза должна быть числом от 1 до 30", "Пауза должна быть от 1 до 30 секунд"), None


def _v_scroll(target, raw):
    return _int_in(target, -10, 10, "Введите величину прокрутки от -10 до 10",
                   "Прокрутка должна быть от -10 до 10 (не 0)", allow_zero=False), None


def _v_first_result(target, raw):
    if not isinstance(target, str) or not 1 <= len(target.strip()) <= 150:
        raise ValueError("Введите поисковую фразу")
    if any(ord(ch) < 32 for ch in target):
        raise ValueError("Неверный поисковый запрос")
    return target.strip(), None


def _v_key_sequence(target, raw):
    if not isinstance(target, str):
        raise ValueError("Укажите последовательность из 2–24 английских букв или цифр")
    value = target.strip().casefold()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("Управляющие символы запрещены")
    keys = list(value) if re.fullmatch(r"[a-z0-9]{2,24}", value) else \
        [item.strip() for item in re.split(r"[,\s]+", value) if item.strip()]
    if not 2 <= len(keys) <= 24 or any(not re.fullmatch(r"[a-z0-9]", key) for key in keys):
        raise ValueError("Допустимы только 2–24 последовательных букв или цифр")
    return ",".join(keys), None


def _v_press_key(target, raw):
    if target not in SINGLE_KEYS:
        raise ValueError("Неизвестная клавиша")
    return target, None


def _v_hotkey(target, raw):
    if target not in HOTKEYS:
        raise ValueError("Выберите разрешённое сочетание клавиш")
    return target, None


def _v_windows_shortcut(target, raw):
    from luxai.default_windows_commands import WINDOWS_SHORTCUT_LABELS
    if not isinstance(target, str) or target not in WINDOWS_SHORTCUT_LABELS:
        raise ValueError("Неизвестная команда Windows.")
    return target, None


def _v_chrome(target, raw):
    from luxai.default_chrome_commands import CHROME_SHORTCUTS
    if not isinstance(target, str) or target not in CHROME_SHORTCUTS:
        raise ValueError("Неизвестная команда Google Chrome.")
    return target, None


def _v_steam_page(target, raw):
    from luxai.default_steam_commands import STEAM_PAGE_URLS
    if not isinstance(target, str) or target not in STEAM_PAGE_URLS:
        raise ValueError("Неизвестный раздел Steam.")
    return target, None


def _v_youtube(target, raw):
    from luxai.default_youtube_commands import YOUTUBE_LABELS
    if not isinstance(target, str) or target not in YOUTUBE_LABELS:
        raise ValueError("Неизвестная команда YouTube.")
    return target, None


def _v_spotify(target, raw):
    from luxai.default_spotify_commands import SPOTIFY_LABELS
    if not isinstance(target, str) or target not in SPOTIFY_LABELS:
        raise ValueError("Неизвестная команда Spotify.")
    return target, None


def _v_telegram(target, raw):
    from luxai.default_telegram_commands import TELEGRAM_SHORTCUTS
    if not isinstance(target, str) or target not in TELEGRAM_SHORTCUTS:
        raise ValueError("Неизвестная команда Telegram.")
    return target, None


def _v_office(target, raw):
    from luxai.default_office_commands import OFFICE_ASSIST_LABELS, OFFICE_SHORTCUT_LABELS
    choices = OFFICE_SHORTCUT_LABELS if raw.get("action") == "office_shortcut" else OFFICE_ASSIST_LABELS
    if not isinstance(target, str) or target not in choices:
        raise ValueError("Неизвестная команда Microsoft Office.")
    return target, None


def _v_research_dm(target, raw):
    from luxai.discord_research import validate_research_dm_target
    topic, username = validate_research_dm_target(target)
    return topic + "||" + username, None


def _v_visual_click(target, raw):
    from luxai.visual_click import parse_click_target
    label, count = parse_click_target(target)
    return label + "||" + str(count), None


def _v_mouse_move(target, raw):
    if not isinstance(target, str) or not re.fullmatch(r"\d{1,5},\s*\d{1,5}", target):
        raise ValueError("Координаты должны быть в формате X,Y")
    x, y = (int(part.strip()) for part in target.split(","))
    if x > 16000 or y > 16000:
        raise ValueError("Координаты выходят за допустимые пределы")
    return f"{x},{y}", None


def _v_program_name(target, raw):
    from luxai.windows_apps import normalized_name
    value = " ".join(str(target or "").split())
    normalized_name(value)  # same rules as voice: a name, never a path or a shell
    return value, None


def _v_drag(target, raw):
    match = re.fullmatch(r"\s*(\d{1,5})\s*,\s*(\d{1,5})\s*>\s*(\d{1,5})\s*,\s*(\d{1,5})\s*", str(target or ""))
    if not match:
        raise ValueError("Укажите две точки в формате X1,Y1>X2,Y2")
    values = [int(part) for part in match.groups()]
    if max(values) > 16000:
        raise ValueError("Координаты выходят за допустимые пределы")
    return "{},{}>{},{}".format(*values), None


def _v_offset(target, raw):
    match = re.fullmatch(r"\s*([-−]?\d{1,5})\s*,\s*([-−]?\d{1,5})\s*", str(target or ""))
    if not match:
        raise ValueError("Укажите смещение в формате X,Y, например 200,-50")
    x, y = (int(part.replace("−", "-")) for part in match.groups())
    if abs(x) > 16000 or abs(y) > 16000 or (x == 0 and y == 0):
        raise ValueError("Смещение должно быть от -16000 до 16000 и не 0,0")
    return f"{x},{y}", None


def _v_pixels(target, raw):
    return _int_in(target, 1, 5000, "Укажите расстояние в пикселях", "Расстояние должно быть от 1 до 5000 пикселей"), None


def _v_scroll_steps(target, raw):
    return _int_in(target, 1, 50, "Укажите число щелчков колеса", "Прокрутка должна быть от 1 до 50 щелчков"), None


def _v_click_times(target, raw):
    return _int_in(target, 2, 20, "Укажите число кликов", "Кликов может быть от 2 до 20"), None


def _v_wait_ms(target, raw):
    return _int_in(target, 10, 60000, "Пауза должна быть числом миллисекунд",
                   "Пауза должна быть от 10 до 60000 мс"), None


def _v_percent(target, raw):
    return _int_in(target, 0, 100, "Громкость должна быть числом", "Громкость должна быть от 0 до 100%"), None


def _v_volume_step(target, raw):
    if target in ("", None):  # older saved steps: two presses of the volume key
        return "", None
    return _int_in(target, 1, 100, "Шаг громкости должен быть числом", "Шаг громкости должен быть от 1 до 100%"), None


def _screen_label(value, what="надпись"):
    value = " ".join(str(value or "").split())
    if not 1 <= len(value) <= 120 or "||" in value or any(ord(ch) < 32 for ch in value):
        raise ValueError(f"Введите {what} длиной до 120 символов")
    return value


def _v_screen_text(target, raw):
    return _screen_label(target), None


def _v_window_title(target, raw):
    return _screen_label(target, "часть названия окна"), None


def _v_type_field(target, raw):
    label, separator, text = str(target or "").partition("||")
    if not separator:
        raise ValueError("Укажите подпись поля и текст")
    text = text.strip()
    if not 1 <= len(text) <= 350 or any(ord(ch) in (0, 127) for ch in text):
        raise ValueError("Введите текст длиной до 350 символов")
    return _screen_label(label, "подпись поля") + "||" + text, None


def _v_wait_text(target, raw):
    label, _, seconds = str(target or "").partition("||")
    seconds = _int_in(seconds or "30", 1, 300, "Время ожидания должно быть числом",
                      "Ждать можно от 1 до 300 секунд")
    return _screen_label(label) + "||" + seconds, None


def _v_run_command(target, raw):
    value = str(target or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
        raise ValueError("Выберите команду из списка")
    return value, None


SLEEP_TIMER_MODES = ("pause", "mute", "lock", "sleep", "shutdown")


def _v_sleep_timer(target, raw):
    minutes, _, mode = str(target or "").partition("||")
    minutes = _int_in(minutes, 1, 720, "Укажите время в минутах", "Таймер сна — от 1 до 720 минут")
    if mode not in SLEEP_TIMER_MODES:
        raise ValueError("Выберите, что сделать по таймеру")
    return minutes + "||" + mode, None


def _v_arrange_windows(target, raw):
    from luxai.window_layout import canonical_layout
    return canonical_layout(target), None


_VALIDATORS = {
    "close_program": _v_program_name, "open_program": _v_program_name,
    "mouse_drag": _v_drag, "mouse_drag_by": _v_offset, "mouse_move_by": _v_offset,
    "mouse_move_up": _v_pixels, "mouse_move_down": _v_pixels, "mouse_move_left": _v_pixels,
    "mouse_move_right": _v_pixels, "mouse_scroll_up": _v_scroll_steps, "mouse_scroll_down": _v_scroll_steps,
    "mouse_right_click_times": _v_click_times, "wait_ms": _v_wait_ms, "set_volume": _v_percent,
    "volume_up": _v_volume_step, "volume_down": _v_volume_step,
    "ui_click_text": _v_screen_text, "ui_double_click_text": _v_screen_text, "ui_right_click_text": _v_screen_text,
    "ui_hover_text": _v_screen_text, "ui_type_field": _v_type_field, "ui_wait_text": _v_wait_text,
    "ui_wait_gone": _v_wait_text, "switch_window": _v_window_title, "run_command": _v_run_command,
    "sleep_timer": _v_sleep_timer, "arrange_windows": _v_arrange_windows,
    "discord_send_text": _v_discord_send_text, "research_notepad_facts": _v_research_notepad,
    "discord_screen_review": _v_discord_review_user, "discord_open_dm": _v_discord_review_user,
    "open_app": _v_open_app, "launch_game": _v_launch_game,
    "create_file": _v_create, "create_folder": _v_create, "open_user_file": _v_open_user_file,
    "list_files": _v_list_files, "open_website": lambda target, raw: (validate_website(target), None),
    "search_web": _v_search_web, "type_text": _v_text, "speak_text": _v_text,
    "run_cmd": _v_shell, "run_powershell": _v_shell,
    "play_mp3": _v_local_file, "play_wav": _v_local_file, "run_file": _v_local_file,
    "voice_female": _v_voice, "voice_male": _v_voice, "app_volume": _v_app_volume,
    "mouse_hold": _v_hold, "mouse_right_hold": _v_hold, "wait_minutes": _v_wait_minutes,
    "wait_seconds": _v_wait_seconds, "mouse_scroll": _v_scroll, "open_first_result": _v_first_result,
    "key_sequence": _v_key_sequence, "press_key": _v_press_key, "hotkey": _v_hotkey,
    "youtube_control": _v_youtube,
    "spotify_control": _v_spotify,
    "chrome_shortcut": _v_chrome, "telegram_shortcut": _v_telegram, "steam_page": _v_steam_page,
    "windows_shortcut": _v_windows_shortcut, "office_shortcut": _v_office, "office_assist": _v_office,
    "discord_research_dm": _v_research_dm, "visual_click": _v_visual_click, "mouse_move": _v_mouse_move,
}


def validate_step(raw):
    """Validate and canonicalize one user-selected action, with no side effects."""
    if not isinstance(raw, dict):
        raise ValueError("Некорректное действие")
    action = raw.get("action")
    if action not in CATALOG or not CATALOG[action]["available"]:
        raise ValueError("Это действие недоступно")
    from luxai.file_actions import ALLOWED_LOCATIONS
    result = {"action": action, "target": "", "location": "desktop"}
    checker = _VALIDATORS.get(action)
    if checker is not None:
        target, location = checker(raw.get("target", ""), raw)
        result["target"] = target
        if location is not None:
            result["location"] = location
    elif action not in NO_TARGET:
        raise ValueError("Действие не реализовано")
    if result["location"] not in ALLOWED_LOCATIONS:
        raise ValueError("Выберите Desktop, Documents или Downloads")
    return result


def describe_step(step: dict) -> str:
    title = CATALOG[step["action"]]["title"]
    if step["action"] == "steam_page":
        from luxai.default_steam_commands import STEAM_PAGE_LABELS
        return STEAM_PAGE_LABELS[step["target"]]
    if step["action"] == "youtube_control":
        from luxai.default_youtube_commands import YOUTUBE_LABELS
        return YOUTUBE_LABELS[step["target"]]
    if step["action"] == "spotify_control":
        from luxai.default_spotify_commands import SPOTIFY_LABELS
        return SPOTIFY_LABELS[step["target"]]
    if step["action"] == "telegram_shortcut":
        from luxai.default_telegram_commands import TELEGRAM_SHORTCUT_LABELS
        return TELEGRAM_SHORTCUT_LABELS[step["target"]]
    if step["action"] == "chrome_shortcut":
        from luxai.default_chrome_commands import CHROME_SHORTCUT_LABELS
        return CHROME_SHORTCUT_LABELS[step["target"]]
    if step["action"] == "windows_shortcut":
        from luxai.default_windows_commands import WINDOWS_SHORTCUT_LABELS
        return WINDOWS_SHORTCUT_LABELS[step["target"]]
    if step["action"] in {"office_shortcut", "office_assist"}:
        from luxai.default_office_commands import OFFICE_ASSIST_LABELS, OFFICE_SHORTCUT_LABELS
        choices = OFFICE_SHORTCUT_LABELS if step["action"] == "office_shortcut" else OFFICE_ASSIST_LABELS
        return choices[step["target"]]
    if step["action"] == "key_sequence":
        return title + ": " + " → ".join(step["target"].upper().split(","))
    if step.get("target"):
        short = step["target"]
        if len(short) > 48:
            short = short[:45] + "..."
        return f"{title}: {short}"
    return title
