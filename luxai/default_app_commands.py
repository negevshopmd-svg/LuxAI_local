"""Default presets for opening applications."""

from luxai.default_preset import built_in

APP_COMMANDS = [
    built_in("Приложения", "Telegram", "open_app", "telegram", (
        "открой телеграм", "открой телеграмм", "открыть телеграм",
        "запусти телеграм", "открой telegram", "open telegram", "deschide telegram", "telegram", "телеграм",
    )),
    built_in("Приложения", "Discord", "open_app", "discord", (
        "открой дискорд", "запусти дискорд", "открой discord", "open discord",
    )),
    built_in("Приложения", "Steam", "open_app", "steam", (
        "открой стим", "открой steam", "запусти стим", "open steam", "deschide steam",
    )),
    built_in("Приложения", "Google Chrome", "open_app", "chrome", (
        "открой хром", "открой google chrome", "open chrome", "запусти хром",
        "хром", "гугл хром", "chrome", "deschide chrome",
    )),
    built_in("Приложения", "Mozilla Firefox", "open_app", "firefox", (
        "открой firefox", "открой файрфокс", "open firefox",
    )),
    built_in("Приложения", "Microsoft Edge", "open_app", "edge", (
        "открой edge", "открой эдж", "open edge",
    )),
    built_in("Приложения", "Открыть Spotify", "open_app", "spotify", (
        "спотифай", "спотифи", "spotify", "открой spotify", "открой спотифай", "open spotify",
        "deschide spotify", "запусти спотифай", "открой спотифи",
    )),
    built_in("Приложения", "Microsoft Word", "open_app", "word", (
        "открой word", "открой ворд", "открой microsoft word",
        "запусти word", "запусти ворд", "open word", "deschide word", "word", "ворд",
    )),
]
