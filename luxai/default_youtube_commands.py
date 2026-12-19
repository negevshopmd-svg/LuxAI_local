"""Fixed YouTube desktop player shortcuts and site sections."""
from luxai.default_preset import built_in

YOUTUBE_GROUP = "Управление YouTube"
YOUTUBE_URLS = {}
YOUTUBE_SHORTCUTS = {}
YOUTUBE_LABELS = {}
YOUTUBE_COMMANDS = []
YOUTUBE_PRESET_GROUPS = {}
YOUTUBE_FOLDERS = ("Воспроизведение", "Перемотка и главы", "Экран и субтитры", "Разделы YouTube")


def _add(folder, target, command, title, english, romanian, *aliases):
    if command.startswith("https://"):
        YOUTUBE_URLS[target] = command
    else:
        YOUTUBE_SHORTCUTS[target] = tuple(command.split())
    label = title.lower()
    variants = [f"ютуб {label}", f"youtube {english}", f"youtube {romanian}", f"{label} ютуб",
                f"{english} youtube", f"{romanian} pe youtube", f"ютюб {label}", f"youtube {label}"]
    # The registry permits twelve phrases. Keep explicit voice variants ahead of generated aliases.
    words = list(dict.fromkeys([*aliases, *variants]))[:12]
    entry = built_in(YOUTUBE_GROUP, title, "youtube_control", target, words)
    entry["steps"] = [{"action": "youtube_control", "target": target}]
    YOUTUBE_LABELS[target] = title
    YOUTUBE_COMMANDS.append(entry)
    YOUTUBE_PRESET_GROUPS[entry["id"]] = YOUTUBE_FOLDERS[folder]


# https://support.google.com/youtube/answer/7631406
_add(0, "open", "https://www.youtube.com/", "Открыть YouTube", "home", "acasă",
     "ютуб", "ютюб", "youtube", "открой ютуб", "открой ютюб", "открой youtube", "открыть ютуб",
     "запусти ютуб", "ютуб главная", "open youtube", "deschide youtube")
_add(0, "toggle", "k", "Пауза / продолжить", "play pause", "pauză sau redare",
     "ютуб пауза", "ютуб продолжи", "пауза ютуб", "ютуб поставь на паузу",
     "youtube pause", "youtube play", "pause youtube", "play youtube",
     "youtube pauză", "youtube continuă", "pauză pe youtube", "continuă pe youtube")
_add(0, "next", "shift n", "Следующее видео", "next video", "următorul videoclip",
     "ютуб дальше", "ютуб следующий ролик", "ютуб включи следующее видео")
_add(0, "previous", "shift p", "Предыдущее видео", "previous video", "videoclipul anterior",
     "ютуб предыдущий ролик", "ютуб включи предыдущее видео")
_add(0, "mute", "m", "Включить или выключить звук", "mute", "fără sunet", "ютуб без звука",
     "ютуб выключи звук", "ютуб включи звук", "youtube unmute", "youtube pornește sunetul")
_add(0, "louder", "up", "Громче", "volume up", "mai tare", "ютуб сделай громче", "youtube louder")
_add(0, "quieter", "down", "Тише", "volume down", "mai încet", "ютуб сделай тише", "youtube quieter")
_add(0, "faster", "shift period", "Ускорить видео", "speed up", "mai repede", "ютуб быстрее", "ютуб ускорь видео")
_add(0, "slower", "shift oem_comma", "Замедлить видео", "slow down", "mai lent", "ютуб медленнее", "ютуб замедли видео")
_add(1, "start", "0", "С начала", "restart video", "de la început", "ютуб сначала", "ютуб начни сначала")
_add(1, "forward", "l", "Вперёд на 10 секунд", "forward ten seconds", "înainte zece secunde",
     "ютуб вперед", "ютуб перемотай вперед", "ютуб вперёд на десять секунд", "youtube forward", "youtube înainte")
_add(1, "back", "j", "Назад на 10 секунд", "back ten seconds", "înapoi zece secunde",
     "ютуб назад", "ютуб перемотай назад", "ютуб назад на десять секунд", "youtube back", "youtube înapoi")
_add(1, "chapter_next", "ctrl right", "Следующая глава", "next chapter", "capitolul următor")
_add(1, "chapter_previous", "ctrl left", "Предыдущая глава", "previous chapter", "capitolul anterior")
_add(1, "frame_next", "period", "Следующий кадр", "next frame", "cadrul următor")
_add(1, "frame_previous", "oem_comma", "Предыдущий кадр", "previous frame", "cadrul anterior")
for value, number in enumerate(("десять", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят",
                                "семьдесят", "восемьдесят", "девяносто"), 1):
    percent = value * 10
    _add(1, f"seek_{percent}", str(value), f"Перейти к {percent} %", f"seek to {percent} percent",
         f"mergi la {percent} la sută", f"ютуб на {percent} процентов", f"ютуб на {number} процентов",
         f"youtube {percent} percent", f"youtube {percent} la sută",
         *(("ютуб середина", "ютуб на середину", "youtube halfway", "youtube la mijloc") if value == 5 else ()))
_add(2, "full", "f", "Полный экран", "full screen", "ecran complet", "ютуб на весь экран", "youtube fullscreen")
_add(2, "mini", "i", "Мини-плеер", "mini player", "miniplayer", "ютуб мини плеер")
_add(2, "captions", "c", "Субтитры", "captions", "subtitrări", "ютуб включи субтитры",
     "ютуб выключи субтитры", "youtube subtitles", "youtube arată subtitrările")
_add(2, "search", "oem_slash", "Поиск", "search", "căutare", "ютуб открой поиск")
_add(2, "help", "shift oem_slash", "Сочетания клавиш", "shortcuts", "scurtături")
for target, path, title, en, ro in (
    ("subscriptions", "feed/subscriptions", "Подписки", "subscriptions", "abonamente"),
    ("history", "feed/history", "История просмотров", "history", "istoric"),
    ("later", "playlist?list=WL", "Смотреть позже", "watch later", "vezi mai târziu"),
    ("liked", "playlist?list=LL", "Понравившиеся", "liked videos", "videoclipuri apreciate"),
    ("playlists", "feed/playlists", "Плейлисты", "playlists", "liste de redare"),
    ("library", "feed/you", "Библиотека", "library", "bibliotecă"),
    ("shorts", "shorts/", "Короткие видео", "shorts", "clipuri scurte"),
    ("live", "live", "Прямые эфиры", "live", "transmisiuni live"),
    ("settings", "account", "Настройки YouTube", "settings", "setări"),
):
    _add(3, target, "https://www.youtube.com/" + path, title, en, ro, "ютуб открой " + title.lower(),
         "открой " + title.lower() + " на ютубе")
