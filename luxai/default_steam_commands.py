"""Steam client navigation and compatibility records for former game presets."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_preset import built_in

LEGACY_STEAM_GAME_COMMANDS = [
    built_in("Игры Steam", "Dota 2", "launch_game", "dota2", (
        "открой доту", "запусти доту", "открой дота 2", "запусти dota 2",
        "открой dota", "launch dota 2",
    )),
    built_in("Игры Steam", "Counter-Strike 2", "launch_game", "cs2", (
        "открой кс", "открой кс 2", "запусти кс", "открой cs",
        "запусти counter strike", "launch cs2",
    )),
    built_in("Игры Steam", "War Thunder", "launch_game", "warthunder", (
        "открой вар тандер", "открой вар тандер", "запусти вар тандер",
        "открой war thunder", "запусти war thunder", "открой вартандер",
        "запусти вартандер", "launch war thunder",
    )),
    built_in("Игры Steam", "Undertale", "launch_game", "undertale", (
        "открой undertale", "запусти undertale", "открой андертейл",
        "запусти андертейл", "открой андертэйл",
        "запусти андертэйл", "открой андертале",
        "запусти андертале", "launch undertale",
    )),
]

STEAM_GROUP = "Управление Steam"
_NAVIGATION = {
    "Библиотека и загрузки Steam": (
        ("library", "steam://open/games", "Открыть библиотеку Steam",
         ("открой библиотеку стим", "open steam library", "deschide biblioteca steam")),
        ("downloads", "steam://open/downloads", "Открыть загрузки Steam",
         ("покажи загрузки стим", "open steam downloads", "deschide descărcările steam")),
        ("screenshots", "steam://open/screenshots", "Открыть скриншоты Steam",
         ("покажи скриншоты стим", "open steam screenshots", "deschide capturile steam")),
    ),
    "Магазин и друзья Steam": (
        ("store", "steam://store", "Открыть магазин Steam",
         ("открой магазин стим", "open steam store", "deschide magazinul steam")),
        ("friends", "steam://open/friends", "Открыть список друзей Steam",
         ("покажи друзей стим", "open steam friends list", "deschide prietenii steam")),
        ("news", "steam://open/news", "Открыть новости Steam",
         ("открой новости стим", "open steam news", "deschide știrile steam")),
    ),
    "Клиент Steam": (
        ("settings", "steam://open/settings", "Открыть настройки Steam",
         ("открой настройки стим", "open steam settings", "deschide setările steam")),
        ("servers", "steam://open/servers", "Открыть игровые серверы Steam",
         ("открой серверы стим", "open steam game servers", "deschide serverele steam")),
        ("big_picture", "steam://open/bigpicture", "Открыть Steam Big Picture",
         ("открой биг пикчер стим", "open steam big picture", "deschide steam big picture")),
    ),
}
STEAM_FOLDERS = tuple(_NAVIGATION)
STEAM_PAGE_URLS = {}
STEAM_PAGE_LABELS = {}
STEAM_COMMANDS = []
_launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "steam")
STEAM_PRESET_GROUPS = {_launcher["id"]: STEAM_FOLDERS[-1]}
for folder, pages in _NAVIGATION.items():
    for target, url, title, phrases in pages:
        STEAM_PAGE_URLS[target] = url
        STEAM_PAGE_LABELS[target] = title
        entry = built_in(STEAM_GROUP, title, "steam_page", target, phrases)
        entry["steps"] = [{"action": "steam_page", "target": target}]
        STEAM_COMMANDS.append(entry)
        STEAM_PRESET_GROUPS[entry["id"]] = folder
