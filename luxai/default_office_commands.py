"""Microsoft Office library presets and their fixed Windows shortcuts."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_preset import built_in

OFFICE_GROUP = "Управление Microsoft Office"
OFFICE_APPS = {"word": "Microsoft Word", "excel": "Microsoft Excel", "powerpoint": "Microsoft PowerPoint"}
FORMATS = {"word": "docx", "excel": "xlsx", "powerpoint": "pptx"}

# Target suffix, chord, Russian title and app-scoped phrases in RU, EN and RO.
_OFFICE_KEYS = {
    "word": (
        ("new", "ctrl n", "Создать пустой документ",
         ("word новый пустой документ", "word new blank document", "document gol nou în word")),
        ("open", "ctrl o", "Открыть документ",
         ("word открой документ", "word open document", "deschide un document în word")),
        ("save", "ctrl s", "Сохранить документ",
         ("word сохрани документ", "word save document", "salvează documentul în word")),
        ("save_as", "f12", "Сохранить документ как",
         ("word сохрани как", "word save as", "salvează documentul ca în word")),
        ("print", "ctrl p", "Открыть параметры печати",
         ("word открой печать", "word open print settings", "deschide opțiunile de imprimare în word")),
        ("close", "ctrl w", "Закрыть документ",
         ("word закрой документ", "word close document", "închide documentul în word")),
        ("page_break", "ctrl enter", "Вставить разрыв страницы",
         ("word вставь разрыв страницы", "word insert page break", "inserează un sfârșit de pagină în word")),
        ("undo", "ctrl z", "Отменить правку",
         ("word отмени правку", "word undo edit", "anulează editarea în word")),
        ("redo", "ctrl y", "Повторить правку",
         ("word повтори правку", "word redo edit", "refă editarea în word")),
        ("copy", "ctrl c", "Копировать",
         ("word скопируй выделенное", "word copy selection", "copiază selecția în word")),
        ("paste", "ctrl v", "Вставить",
         ("word вставь из буфера", "word paste clipboard", "lipește din clipboard în word")),
        ("cut", "ctrl x", "Вырезать",
         ("word вырежи выделенное", "word cut selection", "decupează selecția în word")),
        ("select_all", "ctrl a", "Выделить всё",
         ("word выдели всё", "word select all", "selectează tot în word")),
        ("find", "ctrl f", "Найти в документе",
         ("word открой поиск", "word open find", "deschide căutarea în word")),
        ("replace", "ctrl h", "Открыть поиск и замену",
         ("word открой замену", "word open find and replace", "deschide căutarea și înlocuirea în word")),
        ("link", "ctrl k", "Вставить гиперссылку",
         ("word открой вставку ссылки", "word insert hyperlink", "inserează un hyperlink în word")),
        ("comment", "ctrl alt m", "Добавить комментарий",
         ("word добавь комментарий", "word add a comment", "adaugă un comentariu în word")),
        ("bold", "ctrl b", "Полужирный шрифт",
         ("word сделай жирным", "word toggle bold", "scrie aldin în word")),
        ("italic", "ctrl i", "Курсив",
         ("word сделай курсивом", "word toggle italic", "scrie cursiv în word")),
        ("underline", "ctrl u", "Подчёркивание",
         ("word подчеркни текст", "word underline text", "subliniază textul în word")),
        ("center", "ctrl e", "Выровнять по центру",
         ("word выровняй по центру", "word align center", "centrează textul în word")),
        ("left", "ctrl l", "Выровнять по левому краю",
         ("word выровняй влево", "word align left", "aliniază la stânga în word")),
        ("right", "ctrl r", "Выровнять по правому краю",
         ("word выровняй вправо", "word align right", "aliniază la dreapta în word")),
        ("justify", "ctrl j", "Выровнять по ширине",
         ("word выровняй по ширине", "word justify text", "justifică textul în word")),
        ("grow", "ctrl oem_close_bracket", "Увеличить шрифт",
         ("word увеличь шрифт", "word increase font size", "mărește fontul în word")),
        ("shrink", "ctrl oem_open_bracket", "Уменьшить шрифт",
         ("word уменьши шрифт", "word decrease font size", "micșorează fontul în word")),
        ("clear_format", "ctrl space", "Очистить формат символов",
         ("word убери формат символов", "word clear character formatting", "șterge formatarea caracterelor în word")),
        ("heading1", "ctrl alt 1", "Применить заголовок первого уровня",
         ("word примени заголовок первого уровня", "word apply heading one", "aplică titlul unu în word")),
        ("heading2", "ctrl alt 2", "Применить заголовок второго уровня",
         ("word примени заголовок второго уровня", "word apply heading two", "aplică titlul doi în word")),
        ("bullets", "ctrl shift l", "Включить маркированный список",
         ("word примени маркированный список", "word apply bullets", "adaugă listă cu marcatori în word")),
        ("track", "ctrl shift e", "Переключить запись исправлений",
         ("word переключи исправления", "word toggle track changes", "comută urmărirea modificărilor în word")),
    ),
    "excel": (
        ("new", "ctrl n", "Создать пустую книгу",
         ("excel создай пустую книгу", "excel new blank workbook", "registru gol nou în excel")),
        ("open", "ctrl o", "Открыть книгу Excel",
         ("excel открой книгу", "excel open workbook", "deschide un registru în excel")),
        ("save", "ctrl s", "Сохранить книгу",
         ("excel сохрани книгу", "excel save workbook", "salvează registrul în excel")),
        ("save_as", "f12", "Сохранить книгу как",
         ("excel сохрани книгу как", "excel save workbook as", "salvează registrul ca în excel")),
        ("sheet", "shift f11", "Добавить лист Excel",
         ("excel добавь лист", "excel add worksheet", "adaugă o foaie în excel")),
        ("next_sheet", "ctrl pagedown", "Следующий лист Excel",
         ("excel перейди на следующий лист", "excel next worksheet", "treci la foaia următoare în excel")),
        ("previous_sheet", "ctrl pageup", "Предыдущий лист Excel",
         ("excel перейди на предыдущий лист", "excel previous worksheet", "treci la foaia anterioară în excel")),
        ("table", "ctrl t", "Создать таблицу Excel",
         ("excel создай таблицу из выделения", "excel create table from selection", "transformă selecția în tabel în excel")),
        ("filter", "ctrl shift l", "Переключить фильтр Excel",
         ("excel переключи фильтр", "excel toggle filters", "comută filtrele în excel")),
        ("format", "ctrl 1", "Открыть формат ячеек",
         ("excel открой формат ячеек", "excel format cells", "formatează celulele în excel")),
        ("sum", "alt oem_plus", "Вставить автосумму",
         ("excel добавь автосумму", "excel insert autosum", "inserează autosum în excel")),
        ("find", "ctrl f", "Найти в книге Excel",
         ("excel открой поиск", "excel open find", "deschide căutarea în excel")),
        ("go_to", "f5", "Перейти к ячейке",
         ("excel открой переход к ячейке", "excel open go to cell", "deschide saltul la celulă în excel")),
        ("undo", "ctrl z", "Отменить правку Excel",
         ("excel отмени правку", "excel undo edit", "anulează editarea în excel")),
    ),
    "powerpoint": (
        ("new", "ctrl n", "Создать пустую презентацию",
         ("powerpoint создай пустую презентацию", "powerpoint new blank presentation", "prezentare goală nouă în powerpoint")),
        ("open", "ctrl o", "Открыть презентацию",
         ("powerpoint открой презентацию", "powerpoint open presentation", "deschide o prezentare în powerpoint")),
        ("save", "ctrl s", "Сохранить презентацию",
         ("powerpoint сохрани презентацию", "powerpoint save presentation", "salvează prezentarea în powerpoint")),
        ("save_as", "f12", "Сохранить презентацию как",
         ("powerpoint сохрани презентацию как", "powerpoint save presentation as", "salvează prezentarea ca în powerpoint")),
        ("slide", "ctrl m", "Добавить слайд",
         ("powerpoint добавь слайд", "powerpoint add slide", "adaugă un diapozitiv în powerpoint")),
        ("duplicate_slide", "ctrl shift d", "Дублировать слайд",
         ("powerpoint дублируй слайд", "powerpoint duplicate slide", "duplică diapozitivul în powerpoint")),
        ("next_slide", "pagedown", "Следующий слайд",
         ("powerpoint перейди на следующий слайд", "powerpoint next slide", "treci la diapozitivul următor în powerpoint")),
        ("previous_slide", "pageup", "Предыдущий слайд",
         ("powerpoint перейди на предыдущий слайд", "powerpoint previous slide", "treci la diapozitivul anterior în powerpoint")),
        ("present", "f5", "Начать показ с начала",
         ("powerpoint запусти показ сначала", "powerpoint start slideshow from beginning", "prezintă de la început în powerpoint")),
        ("present_here", "shift f5", "Начать показ с текущего слайда",
         ("powerpoint запусти показ с текущего слайда", "powerpoint present from current slide", "prezintă de la diapozitivul curent în powerpoint")),
        ("stop_present", "esc", "Завершить показ слайдов",
         ("powerpoint заверши показ", "powerpoint end slideshow", "oprește prezentarea în powerpoint")),
        ("find", "ctrl f", "Найти в презентации",
         ("powerpoint открой поиск", "powerpoint open find", "deschide căutarea în powerpoint")),
        ("undo", "ctrl z", "Отменить правку PowerPoint",
         ("powerpoint отмени правку", "powerpoint undo edit", "anulează editarea în powerpoint")),
    ),
}

_AI_COMMANDS = {
    "word": (
        ("create", ("Создать документ Word с AI", "Draft a Word document with AI", "Redactează un document Word cu AI")),
        ("edit", ("Изменить прикреплённый документ Word", "Edit an attached Word document", "Editează un document Word atașat")),
    ),
    "excel": (
        ("create", ("Создать книгу Excel с AI", "Draft an Excel workbook with AI", "Creează un registru Excel cu AI")),
        ("edit", ("Изменить прикреплённую книгу Excel", "Edit an attached Excel workbook", "Editează un registru Excel atașat")),
    ),
    "powerpoint": (
        ("create", ("Создать презентацию PowerPoint с AI", "Draft a PowerPoint presentation with AI", "Creează o prezentare PowerPoint cu AI")),
        ("edit", ("Изменить прикреплённую презентацию PowerPoint", "Edit an attached PowerPoint presentation", "Editează o prezentare PowerPoint atașată")),
    ),
}

OFFICE_SHORTCUTS = {
    f"{app}:{key}": tuple(chord.split())
    for app, entries in _OFFICE_KEYS.items() for key, chord, _, _ in entries
}
OFFICE_SHORTCUT_LABELS = {
    f"{app}:{key}": f"{OFFICE_APPS[app]} · {title}"
    for app, entries in _OFFICE_KEYS.items() for key, _, title, _ in entries
}
OFFICE_ASSIST_LABELS = {
    f"{app}:{mode}": phrases[0]
    for app, entries in _AI_COMMANDS.items() for mode, phrases in entries
}


def _defaults():
    word_launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "word")
    commands = []
    folders = {word_launcher["id"]: OFFICE_APPS["word"]}
    for app, entries in _OFFICE_KEYS.items():
        if app != "word":
            launch = built_in("Microsoft Office", OFFICE_APPS[app], "open_app", app,
                              (f"открой {app}", f"open {app}", f"deschide {app}"))
            commands.append(launch)
            folders[launch["id"]] = OFFICE_APPS[app]
        for key, _, title, phrases in entries:
            entry = _office_preset(app, "office_shortcut", key, title, phrases)
            commands.append(entry)
            folders[entry["id"]] = OFFICE_APPS[app]
        for mode, phrases in _AI_COMMANDS[app]:
            entry = _office_preset(app, "office_assist", mode, phrases[0], phrases)
            commands.append(entry)
            folders[entry["id"]] = OFFICE_APPS[app]
    return commands, folders


def _office_preset(app, action, key, title, phrases):
    target = f"{app}:{key}"
    entry = built_in("Microsoft Office", title, action, target, phrases)
    entry["steps"] = [{"action": action, "target": target}]
    return entry


OFFICE_COMMANDS, OFFICE_PRESET_GROUPS = _defaults()


OFFICE_APP_KEYS = {label: app for app, label in OFFICE_APPS.items()}
OFFICE_SECTION_ORDER = (
    "Файлы Office", "Редактирование Office", "Форматирование Word", "Листы и данные",
    "Слайды и показ", "Документы с AI",
)
_FILE_ACTIONS = {"new", "open", "save", "save_as", "print", "close", "page_break"}
_EDIT_ACTIONS = {"undo", "redo", "copy", "paste", "cut", "select_all", "find", "replace", "link", "comment"}
_SECTION_BY_APP = {"word": "Форматирование Word", "excel": "Листы и данные", "powerpoint": "Слайды и показ"}


def office_section(entry):
    action = entry["action"]
    app, _, key = entry["target"].partition(":")
    if action == "office_assist":
        return "Документы с AI"
    if action == "open_app" or key in _FILE_ACTIONS:
        return "Файлы Office"
    if key in _EDIT_ACTIONS:
        return "Редактирование Office"
    return _SECTION_BY_APP.get(app, "Редактирование Office")
