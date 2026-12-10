"""Default Discord presets and their library folders."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_preset import built_in

DISCORD_COMMANDS = [
    built_in("Discord", 'Выключить микрофон', "discord_key", 'mic_off', ('выключи микрофон в дискорде', 'mute my discord microphone', 'oprește microfonul în discord')),
    built_in("Discord", 'Включить микрофон', "discord_key", 'mic_on', ('включи микрофон в дискорде', 'unmute my discord microphone', 'pornește microfonul în discord')),
    built_in("Discord", 'Выключить звук (наушники)', "discord_key", 'sound_off', ('выключи наушники в дискорде', 'deafen me in discord', 'oprește căștile în discord')),
    built_in("Discord", 'Включить звук (наушники)', "discord_key", 'sound_on', ('включи наушники в дискорде', 'undeafen me in discord', 'pornește căștile în discord')),
    built_in("Discord", 'Принять звонок', "discord_key", 'answer_call', ('прими звонок в дискорде', 'answer the discord call', 'răspunde la apel în discord')),
    built_in("Discord", 'Отклонить звонок', "discord_key", 'decline_call', ('отклони звонок в дискорде', 'decline the discord call', 'respinge apelul în discord')),
    built_in("Discord", 'Перейти к текущему звонку', "discord_key", 'jump_call', ('вернись в звонок в дискорде', 'back to the call in discord', 'înapoi la apel în discord')),
    built_in("Discord", 'Следующий непрочитанный канал', "discord_key", 'next_unread', ('следующий непрочитанный в дискорде', 'next unread in discord', 'următorul necitit în discord')),
    built_in("Discord", 'Предыдущий непрочитанный канал', "discord_key", 'prev_unread', ('предыдущий непрочитанный в дискорде', 'previous unread in discord', 'necititul anterior în discord')),
    built_in("Discord", 'Следующий сервер', "discord_key", 'next_server', ('следующий сервер в дискорде', 'next server in discord', 'serverul următor în discord')),
    built_in("Discord", 'Предыдущий сервер', "discord_key", 'prev_server', ('предыдущий сервер в дискорде', 'previous server in discord', 'serverul anterior în discord')),
    built_in("Discord", 'Следующий канал', "discord_key", 'next_channel', ('следующий канал в дискорде', 'next channel in discord', 'canalul următor în discord')),
    built_in("Discord", 'Предыдущий канал', "discord_key", 'prev_channel', ('предыдущий канал в дискорде', 'previous channel in discord', 'canalul anterior în discord')),
    built_in("Discord", 'Отметить канал прочитанным', "discord_key", 'mark_read', ('отметь канал прочитанным в дискорде', 'mark the channel read in discord', 'marchează canalul citit în discord')),
    built_in("Discord", 'Отметить сервер прочитанным', "discord_key", 'mark_server_read', ('отметь сервер прочитанным в дискорде', 'mark the server read in discord', 'marchează serverul citit în discord')),
    built_in("Discord", 'Личные сообщения', "discord_key", 'toggle_dms', ('открой личные сообщения в дискорде', 'open direct messages in discord', 'deschide mesajele directe în discord')),
    built_in("Discord", 'Назад', "discord_key", 'back', ('назад в дискорде', 'go back in discord', 'înapoi în discord')),
    built_in("Discord", 'Вперёд', "discord_key", 'forward', ('вперёд в дискорде', 'go forward in discord', 'înainte în discord')),
    built_in("Discord", 'Быстрый переход', "discord_key", 'quick_switcher', ('быстрый переход в дискорде', 'quick switcher in discord', 'comutare rapidă în discord')),
    built_in("Discord", 'Поиск по сообщениям', "discord_key", 'search', ('открой поиск в дискорде', 'open search in discord', 'deschide căutarea în discord')),
    built_in("Discord", 'Закреплённые сообщения', "discord_key", 'pins', ('закреплённые в дискорде', 'pinned messages in discord', 'mesajele fixate în discord')),
    built_in("Discord", 'Входящие и упоминания', "discord_key", 'inbox', ('входящие в дискорде', 'inbox in discord', 'mențiunile în discord')),
    built_in("Discord", 'Список участников', "discord_key", 'members', ('участники в дискорде', 'member list in discord', 'lista de membri în discord')),
    built_in("Discord", 'Эмодзи', "discord_key", 'emoji', ('эмодзи в дискорде', 'emoji in discord', 'emoji în discord')),
    built_in("Discord", 'GIF', "discord_key", 'gif', ('гиф в дискорде', 'gif in discord', 'gif în discord')),
    built_in("Discord", 'Стикеры', "discord_key", 'stickers', ('стикеры в дискорде', 'stickers in discord', 'stickere în discord')),
    built_in("Discord", 'Загрузить файл', "discord_key", 'upload', ('загрузи файл в дискорд', 'upload a file in discord', 'încarcă un fișier în discord')),
    built_in("Discord", 'Звуковая панель', "discord_key", 'soundboard', ('звуковая панель в дискорде', 'soundboard in discord', 'soundboard în discord')),
    built_in("Discord", 'Скопировать ссылку на канал', "discord_key", 'copy_link', ('скопируй ссылку в дискорде', 'copy the link in discord', 'copiază linkul în discord')),
    built_in("Discord", 'Создать группу', "discord_key", 'create_group', ('создай группу в дискорде', 'create a group in discord', 'creează un grup în discord')),
    built_in("Discord", 'Пролистать чат вверх', "discord_key", 'scroll_up', ('пролистай вверх в дискорде', 'scroll up in discord', 'derulează în sus în discord')),
    built_in("Discord", 'Пролистать чат вниз', "discord_key", 'scroll_down', ('пролистай вниз в дискорде', 'scroll down in discord', 'derulează în jos în discord')),
    built_in("Discord", 'Настройки Discord', "discord_key", 'settings', ('открой настройки дискорда', 'open discord settings', 'deschide setările discord')),
    built_in("Discord", 'Горячие клавиши Discord', "discord_key", 'help', ('горячие клавиши дискорда', 'discord shortcuts', 'scurtăturile discord')),
]


DISCORD_GROUP = "Управление Discord"
DISCORD_FOLDERS = {
    "Голос и звонки": (
        "mic_off", "mic_on", "sound_off", "sound_on", "answer_call", "decline_call", "jump_call", "soundboard",
    ),
    "Серверы и каналы": (
        "next_unread", "prev_unread", "next_server", "prev_server", "next_channel", "prev_channel",
        "mark_read", "mark_server_read", "members", "copy_link",
    ),
    "Сообщения и чат": (
        "toggle_dms", "search", "pins", "inbox", "emoji", "gif", "stickers", "upload",
        "create_group", "scroll_up", "scroll_down",
    ),
    "Приложение и навигация": ("discord", "back", "forward", "quick_switcher", "settings", "help"),
}

_DISCORD_FOLDER_BY_TARGET = {
    target: folder for folder, targets in DISCORD_FOLDERS.items() for target in targets
}
_DISCORD_LAUNCH = next(entry for entry in APP_COMMANDS if entry["target"] == "discord")
DISCORD_PRESET_GROUPS = {
    entry["id"]: _DISCORD_FOLDER_BY_TARGET[entry["target"]]
    for entry in [*DISCORD_COMMANDS, _DISCORD_LAUNCH]
}
