"""Default Windows presets and their library folders."""

from luxai.default_preset import built_in

WINDOWS_GROUP = "Управление Windows"
WINDOWS_EXTRA_GROUP = "Инструменты Jarvis"
WINDOWS_LEGACY_GROUPS = {
    "built_minimize_windows_windows": "Окна и рабочий стол",
    "built_open_app_explorer_windows": "Запуск и поиск",
}

# Stable target IDs, display names and voice phrases (RU, EN, RO).
WINDOWS_PRESETS = (
    ("Окна и рабочий стол", (
        ("switch_window", "Переключить окно",
         ("переключись на другое окно", "switch to another window", "treci la altă fereastră")),
        ("task_view", "Представление задач",
         ("покажи все окна", "представление задач", "open task view", "arată toate ferestrele")),
        ("snap_left", "Прикрепить окно слева",
         ("окно влево", "snap window left", "mută fereastra în stânga")),
        ("snap_right", "Прикрепить окно справа",
         ("окно вправо", "snap window right", "mută fereastra în dreapta")),
        ("maximize", "Развернуть окно",
         ("разверни окно", "maximize the window", "maximizează fereastra")),
        ("minimize", "Свернуть окно",
         ("сверни окно", "minimize the window", "minimizează fereastra")),
        ("close", "Закрыть окно",
         ("закрой текущее окно", "close the current window", "închide fereastra activă")),
        ("desktop_new", "Создать рабочий стол",
         ("создай виртуальный рабочий стол", "новый рабочий стол", "create a virtual desktop", "creează un desktop virtual")),
        ("desktop_next", "Следующий рабочий стол",
         ("перейди на следующий рабочий стол", "switch to the next desktop", "treci la desktopul următor")),
        ("desktop_previous", "Предыдущий рабочий стол",
         ("вернись на предыдущий рабочий стол", "switch to the previous desktop", "treci la desktopul anterior")),
    )),
    ("Запуск и поиск", (
        ("search", "Поиск Windows",
         ("открой поиск системы", "open Windows Search", "deschide căutarea Windows")),
        ("run_dialog", "Окно «Выполнить»",
         ("открой окно выполнить", "open the Run dialog", "deschide fereastra Executare")),
        ("settings", "Параметры Windows",
         ("открой параметры Windows", "open Windows Settings", "deschide setările Windows")),
        ("task_manager", "Диспетчер задач",
         ("открой диспетчер задач", "open Task Manager", "deschide Managerul de activități")),
        ("start", "Меню «Пуск»",
         ("открой меню пуск", "open the Start menu", "deschide meniul Start")),
        ("quick_link", "Системное меню «Пуск»",
         ("покажи системное меню", "open the Quick Link menu", "deschide meniul de sistem Start")),
        ("notifications", "Центр уведомлений Windows",
         ("открой центр уведомлений", "open Windows notifications", "deschide centrul de notificări")),
        ("quick_settings", "Быстрые настройки Windows",
         ("открой быстрые настройки", "open Quick Settings", "deschide setările rapide")),
        ("widgets", "Виджеты Windows",
         ("открой виджеты", "show Windows Widgets", "deschide widgeturile Windows")),
    )),
    ("Клавиатура и ввод", (
        ("input_language", "Смена раскладки",
         ("смени раскладку клавиатуры", "switch keyboard layout", "schimbă limba tastaturii")),
        ("voice_typing", "Голосовой ввод Windows",
         ("открой голосовой ввод Windows", "open Windows voice typing", "pornește tastarea vocală Windows")),
        ("magnifier_on", "Включить экранную лупу",
         ("включи лупу", "open Windows Magnifier", "deschide Lupa Windows")),
        ("magnifier_off", "Выключить экранную лупу",
         ("закрой экранную лупу", "close Windows Magnifier", "închide Lupa Windows")),
        ("narrator", "Экранный диктор Windows",
         ("переключи экранный диктор", "toggle Windows Narrator", "comută Naratorul Windows")),
    )),
    ("Снимки экрана и буфер обмена", (
        ("snip", "Снимок области экрана",
         ("сними область экрана", "snip a screen region", "fă o captură a unei zone de ecran")),
        ("screenshot", "Снимок всего экрана",
         ("сними весь экран", "capture the full screen", "capturează tot ecranul")),
        ("clipboard", "История буфера Windows",
         ("открой буфер обмена Windows", "покажи буфер обмена Windows", "open Windows clipboard history", "deschide istoricul clipboard Windows")),
        ("emoji", "Панель эмодзи Windows",
         ("открой панель эмодзи", "open the emoji picker", "deschide panoul emoji")),
        ("copy", "Копировать",
         ("виндовс скопируй", "копировать виндовс", "copy in Windows", "copiază în Windows")),
        ("paste", "Вставить",
         ("виндовс вставь", "вставить виндовс", "paste in Windows", "lipește în Windows")),
        ("cut", "Вырезать",
         ("виндовс вырежи", "вырезать виндовс", "cut in Windows", "decupează în Windows")),
        ("undo", "Отменить правку",
         ("виндовс отмени правку", "виндовс отменить", "undo in Windows", "anulează editarea în Windows")),
        ("redo", "Повторить правку",
         ("виндовс верни правку", "виндовс повторить", "redo in Windows", "refă editarea în Windows")),
        ("select_all", "Выделить всё",
         ("виндовс выдели всё", "выделить всё виндовс", "select all in Windows", "selectează tot în Windows")),
    )),
    ("Звук и экран", (
        ("volume_up:10", "Сделать громче",
         ("прибавь громкость Windows", "виндовс громче", "turn Windows volume up", "mărește volumul Windows")),
        ("volume_down:10", "Сделать тише",
         ("убавь громкость Windows", "виндовс тише", "turn Windows volume down", "redu volumul Windows")),
        ("set_volume:50", "Громкость 50%",
         ("звук на половину", "set volume to half", "pune volumul la jumătate")),
        ("mute", "Выключить звук",
         ("отключи звук Windows", "mute Windows sound", "oprește sunetul Windows")),
        ("project", "Проекция экрана",
         ("открой параметры проекции", "open display projection", "deschide proiecția ecranului")),
        ("monitor_off:", "Выключить монитор",
         ("погаси монитор", "turn off the monitor", "oprește monitorul")),
        ("monitor_on:", "Включить монитор",
         ("разбуди монитор", "turn on the monitor", "pornește monitorul")),
    )),
    ("Питание компьютера", (
        ("lock_screen:", "Заблокировать компьютер",
         ("заблокируй компьютер", "lock the computer", "blochează calculatorul")),
        ("sleep_pc:", "Спящий режим",
         ("переведи компьютер в спящий режим", "виндовс спящий режим", "put the computer to sleep", "pune calculatorul în repaus")),
        ("restart_pc:", "Перезагрузить компьютер",
         ("перезагрузи компьютер", "restart the computer", "repornește calculatorul")),
        ("shutdown_pc:", "Выключить компьютер",
         ("выключи компьютер", "shut down the computer", "oprește calculatorul")),
    )),
)

WINDOWS_SHORTCUT_LABELS = {
    key: title
    for _, presets in WINDOWS_PRESETS
    for key, title, _ in presets
    if ":" not in key
}


WINDOWS_LEGACY_COMMANDS = [
    built_in("Windows", "Блокнот", "open_app", "notepad", (
        "открой блокнот", "запусти блокнот", "open notepad",
    )),
    built_in("Windows", "Калькулятор", "open_app", "calculator", (
        "открой калькулятор", "запусти калькулятор", "open calculator",
    )),
    built_in("Windows", "Проводник", "open_app", "explorer", (
        "открой проводник", "запусти проводник", "open file explorer",
        "виндовс проводник", "deschide Explorer",
    )),
    built_in("Windows", "Свернуть окна", "minimize_windows", phrases=(
        "сверни все окна", "свернуть все окна", "minimize all windows",
        "arată desktopul", "minimizează toate ferestrele",
    )),
    built_in("Windows", "Время", "time", phrases=(
        "сколько время", "сколько времени", "который час", "который сейчас час",
        "what time is it", "cât e ceasul",
    )),
]

WINDOWS_FILE_COMMANDS = [
    built_in("Файлы", "Создать файл на рабочем столе", "create_file", "Новый файл.txt", (
        "создай файл на рабочем столе", "создай файл",
        "создать файл на рабочем столе", "create a file on desktop",
    )),
    built_in("Файлы", "Создать папку на рабочем столе", "create_folder", "Новая папка", (
        "создай папку на рабочем столе", "создай папку",
        "создать папку на рабочем столе", "create folder on desktop",
    )),
    built_in("Файлы", "Показать файлы на рабочем столе", "list_files", phrases=(
        "покажи файлы на рабочем столе", "какие файлы на рабочем столе",
        "list desktop files",
    )),
]


def _windows_defaults():
    commands = []
    groups = dict(WINDOWS_LEGACY_GROUPS)
    for group, presets in WINDOWS_PRESETS:
        for key, title, phrases in presets:
            action, separator, target = key.partition(":")
            if not separator:
                action, target = "windows_shortcut", key
            entry = built_in("Windows", title, action, target, phrases)
            entry["steps"] = [{"action": action, "target": target}]
            entry["optional_words"] = ["Windows", "виндовс", "винда"]
            groups[entry["id"]] = group
            commands.append(entry)
    return commands, groups


WINDOWS_COMMANDS, WINDOWS_PRESET_GROUPS = _windows_defaults()
