"""Default presets for installed Steam games."""

from luxai.default_preset import built_in

STEAM_COMMANDS = [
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
