"""Spotify Desktop presets. Keep the original open_app ID and its saved overrides."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_preset import built_in

SPOTIFY_GROUP = "Управление Spotify"

# Target, Windows shortcut (None for media/audio sessions), label, spoken RU/EN/RO, short aliases.
# https://support.spotify.com/tt/article/keyboard-shortcuts/
_ACTIONS = {
    "Воспроизведение": (
        ("pause", None, "Пауза", "поставь на паузу", "pause", "pauză"),
        ("play", None, "Продолжи", "включи музыку", "play", "continuă",
         "возобнови спотифай", "resume spotify"),
        ("next", None, "Следующий трек", "включи следующий трек", "next track", "piesa următoare",
         "следующая песня в спотифай", "spotify next"),
        ("previous", None, "Предыдущий трек", "включи предыдущий трек", "previous track", "piesa anterioară",
         "предыдущая песня в спотифай", "spotify previous"),
        ("louder", None, "Громче", "сделай громче", "volume up", "mai tare"),
        ("quieter", None, "Тише", "сделай тише", "volume down", "mai încet"),
        ("mute", None, "Без звука", "выключи звук", "mute", "fără sunet"),
        ("shuffle", "ctrl s", "Перемешать", "включи перемешивание", "shuffle", "redare aleatorie",
         "перемешать", "включи перемешивание"),
        ("repeat", "ctrl r", "Повтор", "включи повтор", "repeat", "repetă",
         "повтор", "включи повтор"),
        ("like", "alt shift b", "Лайк", "поставь лайк", "like this song", "adaugă la favorite",
         "поставь лайк", "добавь в любимые"),
    ),
    "Разделы": (
        ("search", "ctrl l", "Поиск", "найди трек", "search", "caută",
         "найди песню", "спотифай найди песню"),
        ("home", "alt shift h", "Главная", "открой главную", "home", "acasă",
         "главная", "открой главную"),
        ("library", "alt shift 0", "Моя медиатека", "открой медиатеку", "library", "biblioteca mea",
         "моя медиатека", "открой медиатеку"),
        ("liked", "alt shift s", "Любимые треки", "открой любимые треки", "liked songs", "piese apreciate",
         "любимые треки", "открой любимые треки"),
        ("queue", "alt shift q", "Очередь", "покажи очередь", "queue", "coada de redare",
         "очередь", "покажи очередь"),
        ("now_playing", "alt shift j", "Сейчас играет", "покажи что играет", "now playing", "ce se redă",
         "сейчас играет", "покажи что играет"),
        ("discover", "alt shift m", "Подборки для меня", "открой подборки", "made for you", "recomandări",
         "подборки для меня", "открой подборки"),
        ("releases", "alt shift n", "Новинки", "покажи новинки", "new releases", "noutăți"),
        ("settings", "ctrl oem_comma", "Настройки", "открой настройки", "settings", "setări"),
    ),
    "Дополнительно": (
        ("unmute", None, "Включить звук", "верни звук", "unmute", "pornește sunetul",
         "спотифай включи звук", "включи звук в спотифай"),
        ("restart", None, "Трек с начала", "начни трек сначала", "restart track", "reia piesa de la început",
         "спотифай сначала", "спотифай начни песню сначала"),
        ("quick_search", "ctrl k", "Быстрый поиск", "открой быстрый поиск", "quick search", "căutare rapidă"),
        ("filter", "ctrl f", "Фильтр в плейлисте", "найди в плейлисте", "filter playlist", "filtrează playlistul"),
        ("playlists", "alt shift 1", "Плейлисты", "открой плейлисты", "playlists", "playlisturi"),
        ("podcasts", "alt shift 2", "Подкасты", "открой подкасты", "podcasts", "podcasturi"),
        ("artists", "alt shift 3", "Исполнители", "открой исполнителей", "artists", "artiști"),
        ("albums", "alt shift 4", "Альбомы", "открой альбомы", "albums", "albume"),
        ("audiobooks", "alt shift 5", "Аудиокниги", "открой аудиокниги", "audiobooks", "cărți audio"),
        ("charts", "alt shift c", "Чарты", "открой чарты", "charts", "clasamente"),
        ("track_panel", "alt shift r", "Панель трека", "переключи панель трека", "track sidebar", "panoul piesei"),
        ("library_panel", "alt shift l", "Панель медиатеки", "переключи панель медиатеки",
         "library sidebar", "panoul bibliotecii"),
    ),
}

SPOTIFY_FOLDERS = tuple(_ACTIONS)
SPOTIFY_SHORTCUTS = {}
SPOTIFY_LABELS = {}
SPOTIFY_COMMANDS = []
_launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "spotify")
SPOTIFY_PRESET_GROUPS = {_launcher["id"]: SPOTIFY_FOLDERS[0]}

for folder, actions in _ACTIONS.items():
    for target, chord, title, ru, en, ro, *aliases in actions:
        short = title.lower()
        phrases = (f"спотифай {short}", f"{short} спотифай", f"спотифай {ru}", f"спотифи {short}",
                   *aliases, f"spotify {short}", f"spotify {ru}", f"spotify {en}", f"{en} spotify",
                   f"spotify {ro}", f"{ro} în spotify")
        if chord:
            SPOTIFY_SHORTCUTS[target] = tuple(chord.split())
        SPOTIFY_LABELS[target] = title
        entry = built_in(SPOTIFY_GROUP, title, "spotify_control", target, phrases)
        entry["steps"] = [{"action": "spotify_control", "target": target}]
        SPOTIFY_COMMANDS.append(entry)
        SPOTIFY_PRESET_GROUPS[entry["id"]] = folder
