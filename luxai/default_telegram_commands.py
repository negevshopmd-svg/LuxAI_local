"""Default Telegram Desktop commands and their Windows keyboard shortcuts."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_preset import built_in

TELEGRAM_GROUP = "Управление Telegram"

# Shortcut ID, chord, title, and speech action in Russian, English and Romanian.
_ACTIONS = {
    "Чаты Telegram": (
        ("saved_messages", "ctrl 0", "Открыть избранное Telegram",
         ("открой избранное", "open saved messages", "deschide mesajele salvate")),
        ("find_in_chat", "ctrl f", "Поиск в чате Telegram",
         ("найди в чате", "search this chat", "caută în conversație")),
        ("next_chat", "ctrl pagedown", "Следующий чат Telegram",
         ("перейди в следующий чат", "next chat", "mergi la conversația următoare")),
        ("previous_chat", "ctrl pageup", "Предыдущий чат Telegram",
         ("перейди в предыдущий чат", "previous chat", "mergi la conversația precedentă")),
        ("first_chat", "ctrl alt home", "Первый чат Telegram",
         ("перейди в первый чат", "first chat", "mergi la prima conversație")),
        ("last_chat", "ctrl alt end", "Последний чат Telegram",
         ("перейди в последний чат", "last chat", "mergi la ultima conversație")),
        ("contacts", "ctrl j", "Контакты Telegram",
         ("открой контакты", "open contacts", "deschide contactele")),
        ("chat_menu", "ctrl oem_backslash", "Меню текущего чата Telegram",
         ("открой меню чата", "open the chat menu", "deschide meniul conversației")),
        ("chat_preview", "ctrl oem_close_bracket", "Предпросмотр чата Telegram",
         ("покажи предпросмотр чата", "preview the chat", "previzualizează conversația")),
    ),
    "Папки Telegram": (
        ("archive", "ctrl 9", "Открыть архив Telegram",
         ("открой архив", "open archive", "deschide arhiva")),
        ("next_folder", "ctrl shift down", "Следующая папка Telegram",
         ("перейди в следующую папку", "next chat folder", "mergi la dosarul următor")),
        ("previous_folder", "ctrl shift up", "Предыдущая папка Telegram",
         ("перейди в предыдущую папку", "previous chat folder", "mergi la dosarul precedent")),
    ),
    "Черновики Telegram": (
        ("reply_previous", "ctrl up", "Выбрать сообщение для ответа в Telegram",
         ("ответь на предыдущее сообщение", "reply to the previous message", "răspunde la mesajul precedent")),
        ("edit_last", "up", "Редактировать последнее отправленное сообщение Telegram",
         ("редактируй последнее сообщение", "edit my last message", "editează ultimul mesaj")),
        ("attach_file", "ctrl o", "Выбрать вложение Telegram",
         ("прикрепи файл", "choose a file to attach", "alege un fișier de atașat")),
        ("paste_plain", "ctrl shift v", "Вставить текст без оформления в Telegram",
         ("вставь без форматирования", "paste as plain text", "lipește fără formatare")),
        ("bold", "ctrl b", "Полужирный текст в Telegram",
         ("сделай текст жирным", "make text bold", "scrie cu aldine")),
        ("italic", "ctrl i", "Курсив в Telegram",
         ("сделай текст курсивом", "make text italic", "scrie cursiv")),
        ("underline", "ctrl u", "Подчеркнуть текст в Telegram",
         ("подчеркни текст", "underline text", "subliniază textul")),
        ("strike", "ctrl shift x", "Зачеркнуть текст в Telegram",
         ("зачеркни текст", "strike through text", "taie textul")),
        ("monospace", "ctrl shift m", "Моноширинный текст в Telegram",
         ("сделай текст моноширинным", "format as monospace", "formatează monospațiat")),
        ("spoiler", "ctrl shift p", "Скрыть текст спойлером в Telegram",
         ("сделай текст спойлером", "mark text as spoiler", "marchează textul ca spoiler")),
        ("link", "ctrl k", "Добавить ссылку в черновик Telegram",
         ("добавь ссылку в текст", "add a link to the draft", "adaugă un link în ciornă")),
    ),
    "Окно Telegram": (
        ("back", "esc", "Назад или отмена в Telegram",
         ("вернись назад", "go back", "mergi înapoi")),
        ("minimize", "ctrl m", "Свернуть Telegram",
         ("сверни окно", "minimize the window", "minimizează fereastra")),
        ("hide_window", "ctrl w", "Закрыть окно Telegram",
         ("закрой окно", "close the window", "închide fereastra")),
        ("lock", "ctrl l", "Заблокировать Telegram",
         ("заблокируй приложение", "lock the app", "blochează aplicația")),
        ("reopen_window", "ctrl shift t", "Вернуть закрытое окно Telegram",
         ("верни закрытое окно", "reopen the closed window", "redeschide fereastra închisă")),
    ),
}

TELEGRAM_FOLDERS = tuple(_ACTIONS)
TELEGRAM_SHORTCUTS = {}
TELEGRAM_SHORTCUT_LABELS = {}
TELEGRAM_COMMANDS = []
_launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "telegram")
TELEGRAM_PRESET_GROUPS = {_launcher["id"]: TELEGRAM_FOLDERS[0]}

for folder, actions in _ACTIONS.items():
    for target, chord, title, (ru, en, ro) in actions:
        TELEGRAM_SHORTCUTS[target] = tuple(chord.split())
        TELEGRAM_SHORTCUT_LABELS[target] = title
        phrases = (f"телеграм {ru}", f"{ru} в телеграме", f"{ru} телеграм",
                   f"telegram {en}", f"{en} in telegram", f"{ro} în telegram", f"telegram {ro}")
        entry = built_in(TELEGRAM_GROUP, title, "telegram_shortcut", target, phrases)
        entry["steps"] = [{"action": "telegram_shortcut", "target": target}]
        TELEGRAM_COMMANDS.append(entry)
        TELEGRAM_PRESET_GROUPS[entry["id"]] = folder
