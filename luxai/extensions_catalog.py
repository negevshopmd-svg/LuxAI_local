"""Extensions (plugins) catalog for the 0.4.0 Extensions page.

Pure data and validation: no Qt imports, so it is importable from tests and
from the runtime. Every plugin has a stable id, a category, an icon, a tile
color, localized texts and a declarative settings schema. Persistent state
lives in ``config.json`` under ``extensions`` as
``{plugin_id: {"enabled": bool, "settings": {...}}}``; unknown ids and
invalid values are dropped on load, so a damaged config can never crash the
page. Secrets (bot tokens and similar) are NEVER part of this state.

``ready`` plugins have a working runtime in ``extensions_runtime.py``. The
others are visible with their settings but their switch is locked and marked
"Скоро" until a runtime exists: the page must never pretend a module works.
"""
from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field

LANGS = ("ru", "en", "ro")


def L(ru: str, en: str, ro: str) -> dict:
    return {"ru": ru, "en": en, "ro": ro}


def text(value, language: str) -> str:
    if isinstance(value, dict):
        return value.get(language) or value.get("ru") or ""
    return str(value or "")


CATEGORIES = (
    ("voice", L("Голос и звук", "Voice and sound", "Voce și sunet")),
    ("text", L("Текст и буфер обмена", "Text and clipboard", "Text și clipboard")),
    ("desktop", L("Рабочий стол", "Desktop", "Desktop")),
    ("control", L("Управление ПК и дом", "PC and home control", "Control PC și casă")),
    ("files", L("Файлы, экран и стримы", "Files, screen and streams", "Fișiere, ecran și stream-uri")),
)
CATEGORY_IDS = tuple(identifier for identifier, _ in CATEGORIES)


@dataclass(frozen=True)
class Setting:
    key: str
    kind: str  # bool | choice | int | hotkey | text | multiline | folder | folder_list | secret | tags
    label: dict
    default: object
    hint: dict | None = None
    options: tuple = ()  # (value, label dict) for "choice"
    minimum: int = 0
    maximum: int = 0
    suffix: dict | None = None
    max_length: int = 200
    pattern: str = ""  # optional full-match regex for text values


@dataclass(frozen=True)
class Plugin:
    id: str
    category: str
    icon: str
    color: str
    title: dict
    description: dict
    ready: bool
    settings: tuple = field(default_factory=tuple)
    actions: tuple = ()  # (action_id, label dict) buttons in the settings dialog


def _hotkey(default, label=None):
    return Setting("hotkey", "hotkey", label or L("Клавиша", "Shortcut", "Combinație de taste"), default,
                   hint=L("Например Ctrl+Alt+V или F8. Пусто — без клавиши.",
                          "For example Ctrl+Alt+V or F8. Empty — no shortcut.",
                          "De exemplu Ctrl+Alt+V sau F8. Gol — fără combinație."))


ISLAND_DEFAULT_APPS = ("explorer", "chrome", "spotify", "telegram", "discord", "steam")
ISLAND_APPS = {
    "explorer": L("Проводник", "File Explorer", "Explorator"),
    **{key: L(name, name, name) for key, name in (
        ("chrome", "Chrome"), ("spotify", "Spotify"), ("telegram", "Telegram"), ("discord", "Discord"),
        ("steam", "Steam"), ("edge", "Edge"), ("firefox", "Firefox"), ("vscode", "VS Code"),
        ("word", "Word"), ("excel", "Excel"), ("powerpoint", "PowerPoint"))},
    "calculator": L("Калькулятор", "Calculator", "Calculator"),
    "notepad": L("Блокнот", "Notepad", "Notepad"),
}
_ISLAND_SLOTS = tuple(
    Setting(f"app_{i}", "choice", L(f"Место {i}", f"Slot {i}", f"Poziția {i}"), key,
            options=(("none", L("Пусто", "Empty", "Liber")), *ISLAND_APPS.items()))
    for i, key in enumerate(ISLAND_DEFAULT_APPS, 1)
)


def island_apps(settings: dict) -> tuple[str, ...]:
    """Only built-in application ids can become launch targets, once each, in slot order."""
    keys = (settings.get(slot.key, slot.default) for slot in _ISLAND_SLOTS)
    return tuple(dict.fromkeys(key for key in keys if isinstance(key, str) and key in ISLAND_APPS))


_SPEECH_LANG = Setting(
    "language", "choice", L("Язык", "Language", "Limba"), "auto",
    options=(("auto", L("Как у ассистента", "Same as assistant", "Ca la asistent")),
             ("ru", L("Русский", "Russian", "Rusă")),
             ("ro", L("Румынский", "Romanian", "Română")),
             ("en", L("Английский", "English", "Engleză"))))

_MINUTES = L(" мин", " min", " min")
_PERMANENT = L("Постоянный режим", "Permanent mode", "Mod permanent")
_ITEMS = L(" шт.", " items", " elem.")
_DAYS = L(" дн.", " days", " zile")
_MB = L(" МБ", " MB", " MB")

# Password managers: copies from these programs never enter the history.
CLIPBOARD_EXCLUDE_DEFAULT = ("KeePass", "KeePassXC", "KeeWeb", "1Password", "Bitwarden", "LastPass", "Dashlane", "Enpass",
                             "RoboForm", "Keeper", "NordPass", "Proton Pass", "pwsafe", "Buttercup", "Passwarden")

PLUGINS: tuple[Plugin, ...] = (
    # --- Voice and sound -------------------------------------------------
    Plugin(
        "smart_dictation", "voice", "mic-vocal", "#7b5cf0",
        L("Умная диктовка", "Smart dictation", "Dictare inteligentă"),
        L("Нажмите клавишу и говорите: распознанный текст печатается в любом поле, где стоит курсор. "
          "Знаки препинания голосом и правка нейросетью.",
          "Press a key and speak: the recognized text is typed into whatever field has the cursor. "
          "Spoken punctuation and AI cleanup.",
          "Apasă o tastă și vorbește: textul recunoscut se scrie în câmpul unde este cursorul. "
          "Punctuație vocală și corectare AI."),
        True,
        (Setting("trigger", "choice", L("Чем начинать", "Start with", "Pornește cu"), "right_ctrl_double",
                 options=(("right_ctrl_double", L("Правый Ctrl ×2", "Right Ctrl ×2", "Ctrl dreapta ×2")),
                          ("hotkey", L("Своё сочетание клавиш", "Custom shortcut", "Combinație proprie"))),
                 hint=L("Правый Ctrl ×2 — быстро нажмите правый Ctrl два раза. Отдельно от клавиши голосовых команд.",
                        "Right Ctrl ×2 — tap the right Ctrl key twice quickly. Separate from the voice command key.",
                        "Ctrl dreapta ×2 — apasă rapid de două ori Ctrl din dreapta. Separat de tasta comenzilor vocale.")),
         _hotkey("ctrl+alt+d", L("Своё сочетание", "Custom shortcut", "Combinație proprie")),
         Setting("mode", "choice", L("Как пользоваться", "How to use", "Cum se folosește"), "hold",
                 options=(("hold", L("Удерживать", "Hold", "Ține apăsat")),
                          ("toggle", L("Нажал — говоришь — нажал", "Press — speak — press", "Apeși — vorbești — apeși")))),
         Setting("silence_pause", "int", L("Пауза, после которой запись кончается сама", "Silence that ends the recording",
                                            "Pauza după care înregistrarea se oprește"), 2, minimum=1, maximum=10,
                 suffix=L(" с", " s", " s"),
                 hint=L("Только для режима «нажал — говоришь — нажал».", "Only for the press — speak — press mode.",
                        "Doar pentru modul „apeși — vorbești — apeși”.")),
         Setting("voice_trigger", "bool", L("Включать голосом", "Start by voice", "Pornește prin voce"), False,
                 hint=L("«Джарвис, напиши» — запишу до паузы; «Джарвис, напиши привет» — вставлю сразу.",
                        "“Jarvis, write” — I record until a pause; “Jarvis, write hello” — I type it at once.",
                        "„Jarvis, scrie” — înregistrez până la pauză; „Jarvis, scrie salut” — scriu imediat.")),
         Setting("voice_phrases", "text", L("Фраза запуска", "Start phrase", "Fraza de pornire"), "напиши, write, scrie",
                 hint=L("Несколько через запятую — например, по одной на каждом языке.",
                        "Several, comma separated — for example one per language.",
                        "Mai multe, separate prin virgulă — de exemplu câte una pe limbă."), max_length=200),
         _SPEECH_LANG,
         Setting("punctuation", "bool", L("Знаки препинания голосом", "Spoken punctuation", "Punctuație vocală"), True,
                 hint=L("«точка», «запятая», «вопросительный знак», «новая строка», «кавычки» и «удали последнее слово».",
                        "“period”, “comma”, “question mark”, “new line”, “quotes” and “delete last word”.",
                        "„punct”, „virgulă”, „semnul întrebării”, „rând nou”, „ghilimele” și „șterge ultimul cuvânt”.")),
         Setting("sound", "bool", L("Звуковой сигнал начала и конца записи", "Start and stop sound", "Semnal sonor la început și sfârșit"), True),
         Setting("ai_cleanup", "bool", L("Улучшать текст нейросетью", "Polish text with AI", "Îmbunătățește textul cu AI"), False,
                 hint=L("Расставит знаки и исправит ошибки распознавания. Отправляется только текст (не звук) в облачный AI из настроек Jarvis; без ключа печатается как есть.",
                        "Fixes punctuation and recognition mistakes. Only the text (not audio) goes to the cloud AI from Jarvis settings; without a key it is typed as is.",
                        "Corectează punctuația și greșelile. Doar textul (nu sunetul) merge la AI-ul cloud din setările Jarvis; fără cheie se scrie așa cum e."))),
        (("test", L("Проверить диктовку (5 секунд)", "Test dictation (5 seconds)", "Testează dictarea (5 secunde)")),
         ("copy_last", L("Копировать последнюю диктовку", "Copy the last dictation", "Copiază ultima dictare"))),
    ),
    Plugin(
        "notification_reader", "voice", "bell-ring", "#f08a1c",
        L("Озвучка уведомлений", "Notification reader", "Citire notificări"),
        L("Читает вслух новые уведомления Windows: от кого и что пришло. Пропускает коды и ссылки, "
          "молчит в играх, во время звонков и в тихие часы.",
          "Reads new Windows notifications aloud: who sent what. Skips codes and links, "
          "stays silent in games, during calls and in quiet hours.",
          "Citește cu voce notificările Windows noi: cine și ce a trimis. Sare peste coduri și linkuri, "
          "tace în jocuri, în apeluri și în orele de liniște."),
        True,
        (Setting("read_now", "bool", L("Читать новые уведомления сразу", "Read new notifications right away",
                                       "Citește imediat notificările noi"), True,
                 hint=L("Выключено — только по просьбе: «что пришло».", "Off — only on request: “what came in”.",
                        "Oprit — doar la cerere: „ce a venit”.")),
         Setting("app_rules", "multiline", L("Программы", "Apps", "Aplicații"), "", max_length=4000),
         Setting("read_mode", "choice", L("Читать", "Read", "Citește"), "text",
                 hint=L("Отправитель — только кто написал; полностью — все строки уведомления.",
                        "Sender — only who wrote; full — every line of the notification.",
                        "Expeditor — doar cine a scris; complet — toate rândurile notificării."),
                 options=(("sender", L("Отправитель", "Sender", "Expeditor")), ("text", L("С текстом", "With text", "Cu text")),
                          ("full", L("Полностью", "Full", "Complet")))),
         Setting("max_length", "int", L("Длина текста", "Text length", "Lungimea textului"), 140, minimum=40, maximum=400,
                 suffix=L(" зн.", " ch.", " car."),
                 hint=L("Длиннее — обрезается по слову.", "Longer text is cut at a word.", "Textul mai lung se taie la un cuvânt.")),
         Setting("say_app", "bool", L("Называть программу", "Say the app name", "Spune numele aplicației"), True,
                 hint=L("«Telegram: …» в начале фразы.", "“Telegram: …” at the start.", "„Telegram: …” la început.")),
         Setting("skip_links", "bool", L("Не читать ссылки", "Don't read links", "Nu citi linkurile"), True,
                 hint=L("Вместо адреса — слово «ссылка».", "The word “link” instead of the address.", "Cuvântul „link” în loc de adresă.")),
         Setting("skip_codes", "bool", L("Не читать коды", "Don't read codes", "Nu citi codurile"), True,
                 hint=L("4–8 цифр подряд — «пришёл код», сам код не звучит: это может быть код входа.",
                        "4–8 digits in a row — “a code arrived”; the code itself is not spoken: it may be a login code.",
                        "4–8 cifre la rând — „a venit un cod”; codul nu se rostește: poate fi un cod de autentificare.")),
         Setting("group", "bool", L("Несколько сразу — одной фразой", "Several at once — one sentence", "Mai multe deodată — o frază"), True,
                 hint=L("«Telegram: 3 новых сообщения — Мама, Папа».", "“Telegram: 3 new messages — Mom, Dad”.",
                        "„Telegram: 3 mesaje noi — Mama, Tata”.")),
         Setting("translate", "bool", L("Переводить на язык Jarvis", "Translate into Jarvis' language", "Tradu în limba lui Jarvis"), True,
                 hint=L("Уведомление на другом языке сначала переводится, название программы остаётся как есть. "
                        "Переводит офлайн-переводчик на этом ПК — текст никуда не уходит.",
                        "A notification in another language is translated first; the app name stays as is. "
                        "The offline translator on this PC does it — the text goes nowhere.",
                        "O notificare în altă limbă e tradusă întâi; numele aplicației rămâne. "
                        "Traduce traducătorul offline de pe acest PC — textul nu pleacă nicăieri.")),
         Setting("quiet_enabled", "bool", L("Тихие часы", "Quiet hours", "Ore de liniște"), False,
                 hint=L("В это время не читать. Пропущенное — по «что пришло».", "Don't read during these hours. Missed ones — via “what came in”.",
                        "Nu citi în aceste ore. Cele ratate — prin „ce a venit”.")),
         Setting("quiet_from", "int", L("С", "From", "De la"), 23, minimum=0, maximum=23, suffix=L(":00", ":00", ":00")),
         Setting("quiet_to", "int", L("До", "Until", "Până la"), 8, minimum=0, maximum=23, suffix=L(":00", ":00", ":00")),
         Setting("silent_fullscreen", "bool", L("Молчать в игре и видео на весь экран", "Silent in fullscreen games and video",
                                                "Tăcere în jocuri și video pe tot ecranul"), True,
                 hint=L("И в режиме презентации.", "And in presentation mode.", "Și în modul prezentare.")),
         Setting("silent_calls", "bool", L("Молчать во время звонка", "Silent during calls", "Tăcere în timpul apelurilor"), True,
                 hint=L("Когда микрофоном или камерой пользуется другая программа.", "When another app uses the microphone or camera.",
                        "Când altă aplicație folosește microfonul sau camera.")),
         Setting("silent_quiet_mode", "bool", L("Молчать в тихом режиме Jarvis", "Silent in Jarvis quiet mode", "Tăcere în modul silențios Jarvis"), True,
                 hint=L("«Перейди в тихий режим» — уведомления тоже молчат.", "“Switch to quiet mode” — notifications stay silent too.",
                        "„Treci în modul silențios” — și notificările tac.")),
         Setting("repeat_hotkey", "hotkey", L("Повторить последнее", "Repeat the last one", "Repetă ultima"), "",
                 hint=L("По желанию: сочетание, которое повторяет последнее уведомление.", "Optional: a shortcut that repeats the last notification.",
                        "Opțional: o combinație care repetă ultima notificare."))),
        (("test", L("Прослушать пример", "Play a sample", "Ascultă un exemplu")),),
    ),
    Plugin(
        "read_aloud", "voice", "book-audio", "#e2457f",
        L("Чтение вслух", "Read aloud", "Citire cu voce"),
        L("Выделите текст в браузере, документе или книге и нажмите клавишу — ассистент прочитает его своим голосом.",
          "Select text in a browser, document or book and press the key — the assistant reads it in its own voice.",
          "Selectează text într-un browser, document sau carte și apasă tasta — asistentul îl citește cu vocea lui."),
        True,
        (_hotkey("ctrl+alt+r"),
         Setting("max_chars", "int", L("Максимум символов", "Maximum characters", "Caractere maxime"), 4000,
                 minimum=200, maximum=6500, suffix=L(" симв.", " chars", " car.")),
         Setting("second_press_stops", "bool", L("Повторное нажатие останавливает чтение", "Second press stops reading", "A doua apăsare oprește citirea"), True),
         Setting("translate", "bool", L("Переводить на язык Jarvis", "Translate into Jarvis' language", "Tradu în limba lui Jarvis"), True,
                 hint=L("Текст на другом языке сначала переводится, и Jarvis сразу читает перевод — по частям, без ожидания всего текста. "
                        "Переводит офлайн-переводчик на этом ПК — быстро и без интернета.",
                        "Text in another language is translated first and Jarvis reads the translation right away — piece by piece. "
                        "The offline translator on this PC does it — fast and without internet.",
                        "Textul în altă limbă e tradus întâi și Jarvis citește imediat traducerea — pe bucăți. "
                        "Traduce traducătorul offline de pe acest PC — rapid și fără internet.")),
         Setting("translate_to", "choice", L("Язык чтения", "Reading language", "Limba citirii"), "auto",
                 options=(("auto", L("Как у Jarvis", "Same as Jarvis", "Ca la Jarvis")),
                          ("ru", L("Русский", "Russian", "Rusă")), ("ro", L("Румынский", "Romanian", "Română")),
                          ("en", L("Английский", "English", "Engleză"))))),
        (("test", L("Прочитать пример", "Read a sample", "Citește un exemplu")),),
    ),
    Plugin(
        "live_captions", "voice", "captions", "#1f9fd6",
        L("Живые субтитры", "Live captions", "Subtitrări live"),
        L("Показывает поверх всех окон текст того, что звучит на компьютере: видео, созвон, стрим. "
          "При желании — с переводом.",
          "Shows an always-on-top strip with the text of whatever plays on the PC: video, call, stream. "
          "Optionally translated.",
          "Afișează deasupra ferestrelor textul a ceea ce se aude pe PC: video, apel, stream. "
          "Opțional cu traducere."),
        True,
        (Setting("show_on_start", "bool", L("Показывать при запуске программы", "Show when the program starts",
                                            "Afișează la pornirea programului"), False,
                 hint=L("Субтитры появятся сами, как только запустится Jarvis.",
                        "Captions appear by themselves as soon as Jarvis starts.",
                        "Subtitrările apar singure de îndată ce pornește Jarvis.")),
         Setting("language", "choice", L("Язык речи", "Speech language", "Limba vorbirii"), "auto",
                 hint=L("На каком языке говорят в видео или звонке.", "The language spoken in the video or call.",
                        "Limba în care se vorbește în video sau apel."),
                 options=(("auto", L("Определять самому (рекомендуется)", "Detect automatically (recommended)",
                                     "Detectează singur (recomandat)")),
                          ("ru", L("Русский", "Russian", "Rusă")), ("en", L("Английский", "English", "Engleză")),
                          ("ro", L("Румынский", "Romanian", "Română")))),
         Setting("quality", "choice", L("Скорость распознавания", "Recognition speed", "Viteza recunoașterii"), "hybrid",
                 hint=L("Гибрид: черновик с переводом появляется почти сразу, затем точная модель исправляет фразу.",
                        "Hybrid: a draft with its translation appears almost at once, then a precise model corrects the phrase.",
                        "Hibrid: o ciornă cu traducerea apare aproape imediat, apoi un model precis corectează fraza."),
                 options=(("hybrid", L("Гибрид: сразу + точно (рекомендуется)", "Hybrid: instant + accurate (recommended)",
                                       "Hibrid: instant + precis (recomandat)")),
                          ("fast", L("Мгновенно (менее точно)", "Instant (less accurate)", "Instant (mai puțin precis)")),
                          ("balanced", L("Быстро и точно", "Fast and accurate", "Rapid și precis")),
                          ("precise", L("Как у голосовых команд (медленнее)", "Same as voice commands (slower)",
                                        "Ca la comenzile vocale (mai lent)")))),
         Setting("source", "text", L("Что слушать", "What to listen to", "Ce ascult"), "", max_length=120),
         Setting("browser_films", "bool", L("Фильмы в браузере: субтитры заранее", "Browser films: captions in advance",
                                            "Filme în browser: subtitrări din timp"), True,
                 hint=L("С расширением Jarvis для Chrome: уже загруженная часть фильма распознаётся и переводится "
                        "заранее, строки появляются точно вовремя. Не работает с защищённым видео (Netflix и т. п.). "
                        "При выключенных субтитрах расширение ничего не записывает и не отправляет; раз в минуту "
                        "сообщает только, что оно установлено.",
                        "With the Jarvis extension for Chrome: the part of the film already loaded is recognised and "
                        "translated in advance, lines appear exactly on time. Does not work with protected video (Netflix etc.). "
                        "With captions off the extension records and sends nothing; once a minute it only says it is installed.",
                        "Cu extensia Jarvis pentru Chrome: partea de film deja încărcată e recunoscută și tradusă din timp, "
                        "rândurile apar exact la timp. Nu merge cu video protejat (Netflix etc.). Cu subtitrările oprite "
                        "extensia nu înregistrează și nu trimite nimic; doar o dată pe minut spune că e instalată.")),
         Setting("film_model", "choice", L("Модель для фильмов", "Model for films", "Model pentru filme"), "precise",
                 hint=L("«Точная» использует более мощную модель, когда до реплики достаточно времени. "
                        "«Быстрая» меньше нагружает ПК.",
                        "Precise uses a stronger model when enough time remains before the line. "
                        "Fast uses less CPU.",
                        "„Precis” folosește un model mai puternic când rămâne suficient timp până la replică. "
                        "„Rapid” folosește mai puțin procesorul."),
                 options=(("precise", L("Точная (large-v3-turbo)", "Precise (large-v3-turbo)", "Precis (large-v3-turbo)")),
                          ("fast", L("Быстрая (small)", "Fast (small)", "Rapid (small)")))),
         Setting("film_ahead", "choice", L("Готовить вперёд", "Prepare ahead", "Pregătește înainte"), "180",
                 hint=L("На YouTube и на сайтах с фильмами (kinogo и др.) готовится звук, который плеер уже загрузил, — "
                        "обычно до минуты вперёд; сколько загрузить, решает сайт. Если плеер отдаёт видео одним файлом, "
                        "Jarvis загружает звук отдельно на выбранное время (больше трафика); на паузе — до минуты. "
                        "После обновления Jarvis перезапустите браузер, чтобы расширение обновилось.",
                        "On YouTube and on film sites (kinogo etc.) Jarvis prepares the audio the player has already "
                        "loaded — usually up to a minute ahead; the site decides how much it loads. When the player plays "
                        "one video file, Jarvis loads the audio separately for the chosen time (more traffic); on pause up "
                        "to a minute. After a Jarvis update, restart the browser so the extension updates too.",
                        "Pe YouTube și pe site-urile cu filme (kinogo etc.) Jarvis pregătește sunetul pe care playerul "
                        "l-a încărcat deja — de obicei până la un minut înainte; cât încarcă decide site-ul. Când playerul "
                        "redă un singur fișier video, Jarvis încarcă sunetul separat pe timpul ales (mai mult trafic); pe "
                        "pauză până la un minut. După o actualizare Jarvis repornește browserul, ca să se actualizeze și "
                        "extensia."),
                 options=(("600", L("10 минут", "10 minutes", "10 minute")),
                          ("180", L("3 минуты", "3 minutes", "3 minute")),
                          ("60", L("1 минута", "1 minute", "1 minut")))),
         Setting("film_wait", "choice", L("Ждать субтитры", "Wait for captions", "Așteaptă subtitrările"), "start",
                 hint=L("В начале видео ждёт до 10 с, после перемотки — до 8 с. «Также во время фильма» "
                        "пополняет запас субтитров при необходимости. При переводе с точной моделью в этом "
                        "режиме на подготовку первых фраз даётся до 22 с. Скажите «Переводи видео на русский».",
                        "Playback can wait up to 10 s at the start and 8 s after a seek. Also during the film "
                        "allows short pauses to catch up. In that mode, precise translation can take up to 22 s "
                        "to prepare the first lines. Say “Translate the video to English”.",
                        "Videoul poate aștepta până la 10 s la început și 8 s după derulare. „Și în timpul filmului” "
                        "permite pauze scurte pentru sincronizare. În acest mod, traducerea cu modelul precis poate "
                        "dura până la 22 s la pornire. Spune „Tradu videoul în română”."),
                 options=(("start", L("В начале и после перемотки", "At the start and after a seek",
                                      "La început și după derulare")),
                          ("off", L("Никогда не останавливать", "Never pause the video", "Nu opri niciodată video")),
                          ("always", L("Также во время фильма", "Also during the film", "Și în timpul filmului")))),
         Setting("translate", "bool", L("Переводить", "Translate", "Tradu"), False,
                 hint=L("Под субтитрами — перевод законченных фраз.", "Under the captions — the translation of finished phrases.",
                        "Sub subtitrări — traducerea frazelor terminate.")),
         Setting("translate_to", "choice", L("Язык перевода", "Translation language", "Limba traducerii"), "app",
                 hint=L("По умолчанию — язык программы.", "By default — the program's language.", "Implicit — limba programului."),
                 options=(("app", L("Как язык программы", "Same as the program", "Ca limba programului")),
                          ("ru", L("Русский", "Russian", "Rusă")), ("en", L("Английский", "English", "Engleză")),
                          ("ro", L("Румынский", "Romanian", "Română")))),
         Setting("show_original", "bool", L("Показывать оригинал", "Show the original", "Arată originalul"), False,
                 hint=L("Выключено — на плашке только перевод.", "Off — only the translation on the bar.",
                        "Oprit — pe bandă doar traducerea.")),
         Setting("font_size", "int", L("Размер текста", "Text size", "Mărimea textului"), 26, minimum=14, maximum=48,
                 hint=L("Перевод — чуть мельче оригинала.", "The translation is a little smaller than the original.",
                        "Traducerea e puțin mai mică decât originalul.")),
         Setting("opacity", "int", L("Непрозрачность фона", "Background opacity", "Opacitatea fundalului"), 72,
                 minimum=20, maximum=100, suffix=L(" %", " %", " %"),
                 hint=L("Меньше — сквозь плашку виднее видео.", "Less — the video shows through the bar.",
                        "Mai puțin — video se vede prin bandă.")),
         Setting("lines", "choice", L("Строк текста", "Lines of text", "Rânduri de text"), "2",
                 hint=L("Старое уезжает вверх само.", "Old text scrolls up by itself.", "Textul vechi urcă singur."),
                 options=(("1", L("1", "1", "1")), ("2", L("2", "2", "2")), ("3", L("3", "3", "3")))),
         Setting("hotkey", "hotkey", L("Показать / скрыть", "Show / hide", "Arată / ascunde"), "",
                 hint=L("По желанию: сочетание, которое показывает и прячет субтитры.",
                        "Optional: a shortcut that shows and hides the captions.",
                        "Opțional: o combinație care arată și ascunde subtitrările."))),
        (("toggle", L("Показать субтитры", "Show captions", "Arată subtitrările")),
         ("reset_position", L("Вернуть вниз по центру", "Back to bottom centre", "Înapoi jos la centru")),
         ("browser_extension", L("Расширение для Chrome…", "Chrome extension…", "Extensia pentru Chrome…"))),
    ),
    Plugin(
        "meeting_notes", "voice", "clipboard-list", "#e5484d",
        L("Конспект видео и созвонов", "Video and call notes", "Rezumat video și apeluri"),
        L("Записывает звук компьютера и микрофон, ведёт расшифровку, а после записи составляет конспект: "
          "темы, решения, задачи и открытые вопросы.",
          "Records PC audio and the microphone, transcribes, then writes notes: "
          "topics, decisions, tasks and open questions.",
          "Înregistrează sunetul PC-ului și microfonul, transcrie, apoi face un rezumat: "
          "teme, decizii, sarcini și întrebări deschise."),
        True,
        (_hotkey("ctrl+alt+n", L("Начать / остановить", "Start / stop", "Pornește / oprește")),
         Setting("sources", "choice", L("Источники звука", "Audio sources", "Surse audio"), "both",
                 options=(("both", L("Компьютер и микрофон", "PC and microphone", "PC și microfon")),
                          ("system", L("Только звук компьютера", "PC audio only", "Doar sunetul PC")),
                          ("mic", L("Только микрофон", "Microphone only", "Doar microfonul"))),
                 hint=L("Компьютер — собеседники и видео, микрофон — вы. В расшифровке они подписаны «Собеседники» и «Я».",
                        "PC — the others and videos, microphone — you. The transcript marks them “Others” and “Me”.",
                        "PC — ceilalți și video, microfon — tu. Transcrierea îi marchează „Ceilalți” și „Eu”.")),
         Setting("language", "choice", L("Язык речи", "Speech language", "Limba vorbirii"), "auto",
                 options=(("auto", L("Определять сам", "Detect it", "Detectează singur")), ("ru", L("Русский", "Russian", "Rusă")),
                          ("ro", L("Румынский", "Romanian", "Română")), ("en", L("Английский", "English", "Engleză")))),
         Setting("quality", "choice", L("Расшифровка", "Transcription", "Transcriere"), "accurate",
                 options=(("accurate", L("Точная", "Accurate", "Precisă")), ("fast", L("Быстрая", "Fast", "Rapidă"))),
                 hint=L("Точная — модель large-v3-turbo (лучше для русского и румынского), быстрая — small. Обе работают "
                        "на этом ПК.",
                        "Accurate — the large-v3-turbo model (better for Russian and Romanian), fast — small. Both run "
                        "on this PC.",
                        "Precisă — modelul large-v3-turbo (mai bun pentru rusă și română), rapidă — small. Ambele merg "
                        "pe acest PC.")),
         Setting("ai_source", "choice", L("Кто пишет конспект", "Who writes the notes", "Cine scrie rezumatul"), "auto",
                 options=(("auto", L("Облачный ИИ, иначе локальный", "Cloud AI, else local", "AI cloud, altfel local")),
                          ("cloud", L("Только облачный ИИ", "Cloud AI only", "Doar AI cloud")),
                          ("local", L("Только локальная модель", "Local model only", "Doar modelul local")),
                          ("none", L("Без ИИ — только расшифровка", "No AI — transcript only", "Fără AI — doar transcriere"))),
                 hint=L("С облачным ИИ расшифровка уходит к вашему провайдеру. Локальная модель — всё остаётся на ПК.",
                        "With the cloud AI the transcript goes to your provider. The local model — everything stays on the PC.",
                        "Cu AI cloud transcrierea ajunge la furnizorul tău. Modelul local — totul rămâne pe PC.")),
         Setting("notes_language", "choice", L("Язык конспекта", "Notes language", "Limba rezumatului"), "auto",
                 options=(("auto", L("Как интерфейс Jarvis", "Jarvis' interface language", "Ca interfața Jarvis")),
                          ("ru", L("Русский", "Russian", "Rusă")), ("ro", L("Румынский", "Romanian", "Română")),
                          ("en", L("Английский", "English", "Engleză")))),
         Setting("folder", "folder", L("Папка для конспектов", "Notes folder", "Dosar pentru rezumate"), "",
                 hint=L("Пусто — «Документы\\Jarvis\\Конспекты».", "Empty — “Documents\\Jarvis\\Notes”.",
                        "Gol — „Documente\\Jarvis\\Rezumate”.")),
         Setting("transcript", "bool", L("Добавить полную расшифровку", "Add the full transcript", "Adaugă transcrierea completă"),
                 True),
         Setting("open_after", "bool", L("Открыть конспект, когда готов", "Open the notes when ready",
                                         "Deschide rezumatul când e gata"), True),
         Setting("keep_audio", "bool", L("Сохранять аудиозапись", "Keep the audio recording", "Păstrează înregistrarea audio"),
                 False, hint=L("WAV рядом с конспектом (≈115 МБ в час на источник). Выключено — запись удаляется.",
                               "A WAV next to the notes (≈115 MB per hour per source). Off — the recording is deleted.",
                               "Un WAV lângă rezumat (≈115 MB pe oră pe sursă). Oprit — înregistrarea se șterge."))),
        (("toggle", L("Начать / остановить запись", "Start / stop recording", "Pornește / oprește înregistrarea")),
         ("open_folder", L("Открыть папку конспектов", "Open the notes folder", "Deschide dosarul cu rezumate"))),
    ),
    # --- Text and clipboard ----------------------------------------------
    Plugin(
        "text_helper", "text", "file-pen-line", "#12a3b4",
        L("Помощник текста", "Text helper", "Asistent de text"),
        L("Выделите текст в любой программе и нажмите клавишу: исправить ошибки, улучшить, сократить, "
          "перевести или ответить — и заменить одним нажатием.",
          "Select text in any app and press the key: fix mistakes, improve, shorten, "
          "translate or reply — and replace it in one click.",
          "Selectează text în orice program și apasă tasta: corectează, îmbunătățește, scurtează, "
          "traduce sau răspunde — și înlocuiește cu un clic."),
        True,
        (_hotkey("ctrl+alt+t"),
         Setting("default_action", "choice", L("Действие по умолчанию", "Default action", "Acțiune implicită"), "fix",
                 hint=L("Срабатывает по Enter в окне помощника.", "Runs on Enter in the helper window.",
                        "Rulează la Enter în fereastra asistentului."),
                 options=(("fix", L("Исправить ошибки", "Fix mistakes", "Corectează greșelile")),
                          ("improve", L("Улучшить стиль", "Improve style", "Îmbunătățește stilul")),
                          ("shorten", L("Сократить", "Shorten", "Scurtează")),
                          ("translate", L("Перевести", "Translate", "Tradu")),
                          ("reply", L("Ответить на сообщение", "Reply to the message", "Răspunde la mesaj")))),
         Setting("show_menu", "bool", L("Сначала показать меню действий", "Show the action menu first",
                                        "Arată întâi meniul de acțiuni"), True,
                 hint=L("Выключено — клавиша сразу выполняет действие по умолчанию и показывает результат.",
                        "Off — the key runs the default action at once and shows the result.",
                        "Oprit — tasta rulează direct acțiunea implicită și arată rezultatul.")),
         Setting("translate_to", "choice", L("Переводить на", "Translate to", "Tradu în"), "auto",
                 hint=L("«Авто» — на язык Jarvis; текст на этом языке — на английский.",
                        "«Auto» — into Jarvis' language; text already in it — into English.",
                        "„Auto” — în limba lui Jarvis; textul deja în ea — în engleză."),
                 options=(("auto", L("Авто", "Auto", "Auto")),
                          ("ru", L("Русский", "Russian", "Rusă")), ("ro", L("Румынский", "Romanian", "Română")),
                          ("en", L("Английский", "English", "Engleză")))),
         Setting("ai_source", "choice", L("Какой ИИ работает", "Which AI does the work", "Ce AI lucrează"), "auto",
                 hint=L("Перевод идёт офлайн-переводчиком на этом ПК. Локальная модель работает без интернета, "
                        "но медленнее.",
                        "Translation uses the offline translator on this PC. The local model works without "
                        "internet, but slower.",
                        "Traducerea folosește traducătorul offline de pe acest PC. Modelul local merge fără "
                        "internet, dar mai încet."),
                 options=(("auto", L("Облачный, если подключён, иначе локальный",
                                     "Cloud when connected, otherwise local", "Cloud dacă e conectat, altfel local")),
                          ("cloud", L("Только облачный", "Cloud only", "Doar cloud")),
                          ("local", L("Только локальная модель", "Local model only", "Doar modelul local"))))),
    ),
    Plugin(
        "clipboard_history", "text", "clipboard-paste", "#c47a2c",
        L("История буфера обмена", "Clipboard history", "Istoric clipboard"),
        L("Запоминает, что вы копируете — текст и картинки, — и открывает историю у курсора по клавише.",
          "Remembers what you copy — text and pictures — and opens the history at the cursor with a key.",
          "Ține minte ce copiezi — text și imagini — și deschide istoricul lângă cursor cu o tastă."),
        True,
        (Setting("hotkey", "hotkey", L("Открыть историю", "Open history", "Deschide istoricul"), "alt+win+v",
                 hint=L("Клавиша заработает, когда плагин включён.", "The key works while the plugin is on.",
                        "Tasta funcționează cât pluginul e pornit.")),
         Setting("keep", "choice", L("Сколько помнить", "How many to keep", "Câte păstrez"), "100",
                 hint=L("Обычных записей; старые уходят, когда приходят новые.",
                        "Ordinary items; old ones go when new ones arrive.",
                        "Elemente obișnuite; cele vechi pleacă când vin altele noi."),
                 options=tuple((n, L(f"{n} записей", f"{n} items", f"{n} elemente")) for n in ("25", "50", "100", "200", "500"))),
         Setting("max_age", "choice", L("Хранить не дольше", "Keep no longer than", "Păstrez cel mult"), "0",
                 hint=L("Старше — удаляется само.", "Older items are deleted by themselves.", "Cele mai vechi se șterg singure."),
                 options=(("0", L("Без ограничения", "No limit", "Fără limită")),
                          ("1", L("1 день", "1 day", "1 zi")), ("7", L("7 дней", "7 days", "7 zile")),
                          ("30", L("30 дней", "30 days", "30 de zile")))),
         Setting("persist", "bool", L("Помнить после перезапуска", "Remember after restart", "Păstrez după repornire"), True,
                 hint=L("На диске — только в зашифрованном виде. Выключено — история живёт, пока работает программа.",
                        "On disk only encrypted. Off — the history lives while the program runs.",
                        "Pe disc doar criptat. Oprit — istoricul trăiește cât rulează programul.")),
         Setting("images", "bool", L("Запоминать картинки", "Remember pictures", "Rețin imaginile"), True,
                 hint=L("Скриншоты и скопированные изображения — с миниатюрой в списке.",
                        "Screenshots and copied images — with a thumbnail in the list.",
                        "Capturi și imagini copiate — cu miniatură în listă.")),
         Setting("exclude_apps", "tags", L("Программы", "Programs", "Programe"), "\n".join(CLIPBOARD_EXCLUDE_DEFAULT),
                 max_length=3000),
         Setting("ignore_secrets", "bool", L("Не запоминать похожее на пароли и коды", "Skip things that look like passwords or codes",
                                             "Nu reține ce seamănă cu parole sau coduri"), True,
                 hint=L("Одно «слово» с буквами, цифрами и знаками, коды из SMS, ключи API.",
                        "A single “word” of letters, digits and symbols, SMS codes, API keys.",
                        "Un singur „cuvânt” cu litere, cifre și simboluri, coduri SMS, chei API."))),
        (("open", L("Открыть историю", "Open history", "Deschide istoricul")),
         ("clear", L("Очистить историю", "Clear history", "Golește istoricul")),
         ("clear_all", L("Удалить всё", "Delete all", "Șterge tot"))),
    ),
    Plugin(
        "quick_inserts", "text", "zap", "#9b3fb5",
        L("Быстрые вставки", "Quick inserts", "Inserții rapide"),
        L("Готовые фрагменты текста — адрес, подпись, реквизиты, ответы-заготовки. По клавише выберите "
          "фрагмент, и он вставится там, где стоит курсор. Поддерживает {дата} и {время}.",
          "Ready text snippets — address, signature, details, canned replies. Press the key, pick a snippet "
          "and it is pasted at the cursor. Supports {date} and {time}.",
          "Fragmente de text gata — adresă, semnătură, date, răspunsuri. Apasă tasta, alege fragmentul "
          "și se lipește unde e cursorul. Suportă {data} și {ora}."),
        True,
        (_hotkey("ctrl+alt+i"),
         Setting("snippets", "multiline", L("Фрагменты", "Snippets", "Fragmente"),
                 "почта = example@mail.com\nподпись = С уважением,\\nВаше имя\nдата = Сегодня {дата}",
                 hint=L("По одному на строку: «название = текст». \\n — перенос строки.",
                        "One per line: “name = text”. \\n — line break.",
                        "Câte unul pe rând: „nume = text”. \\n — rând nou."), max_length=6000)),
        (("open", L("Открыть список", "Open the list", "Deschide lista")),),
    ),
    Plugin(
        "ask_documents", "text", "file-search-2", "#c06a3a",
        L("Спросить документы", "Ask your documents", "Întreabă documentele"),
        L("Находит файл по содержимому и отвечает по нему: «найди договор аренды и скажи сумму», "
          "«в каком файле рецепт пирога».",
          "Finds a file by its content and answers from it: “find the lease and tell me the amount”, "
          "“which file has the pie recipe”.",
          "Găsește un fișier după conținut și răspunde din el: „găsește contractul de chirie și spune suma”, "
          "„în ce fișier e rețeta de plăcintă”."),
        True,
        (Setting("folders", "folder_list", L("Папки для поиска", "Folders to search", "Dosare de căutare"), "",
                 hint=L("До восьми папок, по одной на строку. Если список пуст: Документы и Рабочий стол.",
                        "Up to eight folders, one per line. An empty list uses Documents and Desktop.",
                        "Până la opt dosare, câte unul pe rând. Lista goală folosește Documente și Desktop."), max_length=2000),
         Setting("subfolders", "bool", L("Искать во вложенных папках", "Include subfolders", "Caută și în subdosare"), False),
         Setting("formats", "choice", L("Форматы", "File formats", "Formate"), "all",
                 options=(("all", L("Все поддерживаемые", "All supported", "Toate formatele acceptate")),
                          ("documents", L("PDF и Word", "PDF and Word", "PDF și Word")),
                          ("spreadsheets", L("Excel и таблицы CSV/TSV", "Excel and CSV/TSV tables", "Excel și tabele CSV/TSV")),
                          ("presentations", L("PowerPoint", "PowerPoint", "PowerPoint")),
                          ("text", L("TXT и Markdown", "TXT and Markdown", "TXT și Markdown")))),
         Setting("max_size", "int", L("Размер файла до", "Maximum file size", "Dimensiune maximă per fișier"), 10,
                 minimum=1, maximum=10, suffix=_MB),
         Setting("max_files", "int", L("Файлов за один поиск", "Files per search", "Fișiere per căutare"), 160,
                 minimum=10, maximum=400),
         Setting("results", "int", L("Количество результатов", "Number of results", "Număr de rezultate"), 4,
                 minimum=1, maximum=8),
         Setting("show_paths", "bool", L("Показывать полные пути", "Show full paths", "Arată căile complete"), True),
         Setting("ai_answer", "bool", L("Готовить ответ с AI", "Answer with AI", "Formulează răspunsul cu AI"), True,
                 hint=L("По умолчанию используется локальная модель, если она доступна. Иначе видны выдержки.",
                        "Uses the local model when available. Otherwise, shows excerpts.",
                        "Folosește modelul local dacă este disponibil. Altfel afișează fragmente.")),
         Setting("cloud", "bool", L("Разрешить облачный AI", "Allow cloud AI", "Permite AI cloud"), False,
                 hint=L("Провайдер получает вопрос и короткие пронумерованные выдержки из найденных файлов.",
                        "The provider receives the question and short numbered excerpts from matching files.",
                        "Furnizorul primește întrebarea și fragmente scurte numerotate din fișierele găsite.")),
         Setting("speak", "bool", L("Озвучить итог поиска", "Announce the search result", "Anunță rezultatul cu voce"), False,
                 hint=L("Читает число найденных документов.", "Reads the number of matching documents.",
                        "Anunță numărul documentelor găsite.")),
         _hotkey("", L("Перейти к поиску", "Open the search composer", "Deschide câmpul de căutare"))),
        (("search", L("Спросить в чате", "Ask in chat", "Întreabă în chat")),),
    ),
    # --- Desktop -----------------------------------------------------------
    Plugin(
        "visual_avatar", "desktop", "avatar-orb", "#3b78f0",
        L("Визуальный аватар", "Visual avatar", "Avatar vizual"),
        L("Анимированный шар поверх экрана, который реагирует на голос ассистента, микрофон или системные звуки.",
          "An animated orb on top of the screen that reacts to the assistant's voice, the microphone or system sounds.",
          "O sferă animată deasupra ecranului care reacționează la vocea asistentului, microfon sau sunetele sistemului."),
        True,
        (Setting("size", "int", L("Размер", "Size", "Mărime"), 100, minimum=50, maximum=200, suffix=L(" %", " %", " %")),
         Setting("opacity", "int", L("Непрозрачность", "Opacity", "Opacitate"), 70, minimum=20, maximum=100, suffix=L(" %", " %", " %")),
         Setting("glow", "int", L("Свечение", "Glow", "Strălucire"), 80, minimum=0, maximum=100, suffix=L(" %", " %", " %")),
         Setting("color_mode", "choice", L("Цвет аватара", "Avatar colour", "Culoarea avatarului"), "custom",
                 options=(("theme", L("Цвет темы", "Theme colour", "Culoarea temei")), ("custom", L("Свой", "Own", "Proprie")))),
         Setting("color", "color", L("Цвет аватара", "Avatar colour", "Culoarea avatarului"), "#1f8fe0",
                 hint=L("Цвет темы меняется вместе с темой Jarvis; состояния временно его перекрывают.",
                        "The theme colour follows the Jarvis theme; states cover it for a moment.",
                        "Culoarea temei urmează tema Jarvis; stările o acoperă pentru o clipă.")),
         Setting("speed", "int", L("Скорость", "Speed", "Viteză"), 50, minimum=0, maximum=100, suffix=L(" %", " %", " %"), hint=L("Спокойно ← → живо.", "Calm ← → lively.", "Calm ← → viu.")),
         Setting("intensity", "int", L("Интенсивность", "Intensity", "Intensitate"), 30, minimum=0, maximum=100, suffix=L(" %", " %", " %")),
         Setting("amplitude", "int", L("Амплитуда", "Amplitude", "Amplitudine"), 50, minimum=0, maximum=100, suffix=L(" %", " %", " %")),
         Setting("smoothness", "int", L("Плавность", "Smoothness", "Netezime"), 100, minimum=0, maximum=100, suffix=L(" %", " %", " %")),
         Setting("react", "bool", L("Реакция на звук", "React to sound", "Reacție la sunet"), True,
                 hint=L("Выключено — аватар только «дышит».", "Off — the avatar only “breathes”.", "Oprit — avatarul doar „respiră”.")),
         Setting("sensitivity", "int", L("Чувствительность", "Sensitivity", "Sensibilitate"), 50, minimum=0, maximum=100, suffix=L(" %", " %", " %"), hint=L("Насколько тихий звук аватар замечает.", "How quiet a sound the avatar notices.", "Cât de încet sunet observă avatarul.")),
         Setting("reaction", "int", L("Интенсивность реакции", "Reaction strength", "Intensitatea reacției"), 45, minimum=0, maximum=100, suffix=L(" %", " %", " %"), hint=L("Насколько сильно аватар отвечает на замеченный звук.", "How strongly the avatar answers a sound.", "Cât de tare răspunde avatarul la sunet.")),
         Setting("state_colors", "bool", L("Смена цвета по состоянию", "Colour by state", "Culoare după stare"), True,
                 hint=L("Выключено — аватар всегда одного цвета.", "Off — the avatar always has one colour.", "Oprit — avatarul are mereu o culoare.")),
         Setting("s_exec", "bool", L("Выполняет команду", "Running a command", "Execută o comandă"), True),
         Setting("c_exec", "color", L("Выполняет команду", "Running a command", "Execută o comandă"), "#2ecf8f"),
         Setting("s_speak", "bool", L("Отвечает голосом", "Answering by voice", "Răspunde cu vocea"), True),
         Setting("c_speak", "color", L("Отвечает голосом", "Answering by voice", "Răspunde cu vocea"), "#f5b942"),
         Setting("s_error", "bool", L("Ошибка", "Error", "Eroare"), True),
         Setting("c_error", "color", L("Ошибка", "Error", "Eroare"), "#ef5350"),
         Setting("s_mic_off", "bool", L("Микрофон выключен", "Microphone off", "Microfon oprit"), True, hint=_PERMANENT),
         Setting("c_mic_off", "color", L("Микрофон выключен", "Microphone off", "Microfon oprit"), "#7c8696"),
         Setting("s_quiet", "bool", L("Тихий режим", "Quiet mode", "Mod silențios"), True, hint=_PERMANENT),
         Setting("c_quiet", "color", L("Тихий режим", "Quiet mode", "Mod silențios"), "#8f98a8"),
         Setting("s_prefix", "bool", L("Режим префикса", "Prefix mode", "Mod prefix"), True, hint=_PERMANENT),
         Setting("c_prefix", "color", L("Режим префикса", "Prefix mode", "Mod prefix"), "#40d3b5"),
         Setting("source", "choice", L("Источник", "Source", "Sursă"), "voice",
                 hint=L("На какой звук реагирует аватар.", "Which sound the avatar reacts to.", "La ce sunet reacționează avatarul."),
                 options=(("voice", L("Голос ассистента — только фразы и ответы Jarvis", "Assistant voice — only Jarvis's phrases",
                                      "Vocea asistentului — doar frazele lui Jarvis")),
                          ("system", L("Все звуки компьютера — музыка, видео, игры", "All PC sounds — music, video, games",
                                       "Toate sunetele PC-ului — muzică, video, jocuri")),
                          ("mic", L("Микрофон — ваш голос и звуки рядом", "Microphone — your voice and sounds nearby",
                                    "Microfon — vocea ta și sunetele din jur")),
                          ("apps", L("Звуки выбранных приложений", "Sounds of chosen programs", "Sunetele programelor alese")),
                          ("all", L("Все источники — и компьютер, и микрофон", "All sources — PC and microphone",
                                    "Toate sursele — PC și microfon")))),
         Setting("apps", "tags", L("Программы", "Programs", "Programe"), "",
                 hint=L("Программа, например Discord.exe", "Program, e.g. Discord.exe", "Program, de ex. Discord.exe"), max_length=600),
         Setting("position", "text", L("Положение на экране", "Position on screen", "Poziția pe ecran"), "br", max_length=24),
         Setting("monitor", "text", L("Монитор", "Monitor", "Monitor"), "0", max_length=3),
         Setting("lock", "bool", L("Закрепить положение", "Lock position", "Fixează poziția"), False,
                 hint=L("Не перетаскивается и пропускает щелчки.", "Cannot be dragged and lets clicks through.",
                        "Nu se trage și lasă clicurile să treacă.")),
         Setting("drag", "bool", L("Перетаскивание мышью", "Drag with the mouse", "Tragere cu mouse-ul"), True),
         Setting("snap", "bool", L("Прилипание к краям", "Stick to edges", "Lipire de margini"), True,
                 hint=L("Отпустили рядом с краем экрана — аватар прилипнет к нему.", "Released near a screen edge, it sticks to it.",
                        "Lăsat lângă marginea ecranului, se lipește de ea.")),
         Setting("mini", "bool", L("Мини-режим у края", "Mini mode at the edge", "Mod mini la margine"), True,
                 hint=L("У края аватар наполовину прячется за него.", "At the edge the avatar half hides behind it.",
                        "La margine avatarul se ascunde pe jumătate.")),
         Setting("on_top", "bool", L("Показывать поверх окон", "Show above windows", "Deasupra ferestrelor"), True),
         Setting("hide_fullscreen", "bool", L("Автоматически скрывать в полноэкранных приложениях",
                                              "Hide automatically in full-screen apps", "Ascunde automat în aplicații pe tot ecranul"), True),
         Setting("autostart", "bool", L("Запускать вместе с программой", "Start with the program", "Pornește odată cu programul"), True),
         Setting("fps", "choice", L("Частота кадров", "Frame rate", "Cadre pe secundă"), "60",
                 hint=L("30 — меньше нагрузка на компьютер.", "30 — less load on the PC.", "30 — mai puțină încărcare."),
                 options=(("30", L("30 к/с", "30 fps", "30 fps")), ("60", L("60 к/с", "60 fps", "60 fps"))))),
        (("reset_position", L("Вернуть на место", "Back to its place", "Înapoi la loc")),),
    ),
    Plugin(
        "desktop_pet", "desktop", "ghost", "#a24ee8",
        L("Питомец", "Desktop pet", "Animăluț"),
        L("Маленький пиксельный друг на рабочем столе: медуза Глоу, девочка Ника, кот Мурчик, робот Болт или "
          "привидение Пуф. Гуляет или парит, садится на окна и панель задач, танцует под музыку и отвечает на голос Jarvis.",
          "A small pixel friend on the desktop: Glow the jellyfish, Nika, Purr the cat, Bolt the robot or Puff the "
          "ghost. Walks or floats, sits on windows and the taskbar, dances to music and answers Jarvis's voice.",
          "Un mic prieten pixelat pe desktop: meduza Glow, Nika, motanul Mițu, robotul Bolț sau fantoma Puf. "
          "Se plimbă sau plutește, stă pe ferestre și pe bară, dansează pe muzică și răspunde vocii lui Jarvis."),
        True,
        (Setting("character", "choice", L("Кто это", "Character", "Personaj"), "jelly",
                 options=(("jelly", L("Медуза", "Jellyfish", "Meduză")), ("girl", L("Девочка", "Girl", "Fată")),
                          ("cat", L("Кот", "Cat", "Pisică")), ("robot", L("Робот", "Robot", "Robot")),
                          ("ghost", L("Привидение", "Ghost", "Fantomă")))),
         Setting("color", "color", L("Основной цвет", "Main colour", "Culoarea principală"), "#6366f1"),
         Setting("size", "choice", L("Размер", "Size", "Mărime"), "s",
                 hint=L("Во сколько раз увеличен пиксельный рисунок: от маленького (XS) до крупного (L).",
                        "How many times the pixel art is enlarged: from small (XS) to large (L).",
                        "De câte ori e mărit desenul pixelat: de la mic (XS) la mare (L)."),
                 options=(("xs", L("XS", "XS", "XS")), ("s", L("S", "S", "S")), ("m", L("M", "M", "M")), ("l", L("L", "L", "L")))),
         Setting("layer", "choice", L("Где показывать", "Where to show", "Unde apare"), "top",
                 hint=L("«Только на рабочем столе» — окна закрывают питомца и на окна он не садится; панель задач и "
                        "Корзина остаются его.",
                        "“Desktop only” — windows cover the pet and it does not sit on them; the taskbar and the "
                        "Recycle Bin stay its own.",
                        "„Doar pe desktop” — ferestrele îl acoperă și nu se așază pe ele; bara și Coșul rămân ale lui."),
                 options=(("top", L("Поверх окон", "Above windows", "Peste ferestre")),
                          ("desktop", L("Только на рабочем столе", "Desktop only", "Doar pe desktop")))),
         Setting("activity", "choice", L("Активность", "Activity", "Activitate"), "normal",
                 hint=L("Как часто он двигается, садится и шалит.", "How often it moves, sits down and plays tricks.",
                        "Cât de des se mișcă, se așază și face șotii."),
                 options=(("calm", L("Спокойная", "Calm", "Calmă")), ("normal", L("Обычная", "Normal", "Normală")),
                          ("playful", L("Игривая", "Playful", "Jucăușă")))),
         Setting("anim_speed", "int", L("Скорость анимации", "Animation speed", "Viteza animației"), 100, minimum=50,
                 maximum=200, suffix=L(" %", " %", " %"),
                 hint=L("Кадры меняются быстрее или медленнее, и питомец ходит быстрее или медленнее.",
                        "Frames change faster or slower, and the pet moves faster or slower.",
                        "Cadrele se schimbă mai repede sau mai încet, iar animăluțul se mișcă la fel.")),
         Setting("smooth", "choice", L("Плавность движения", "Smooth movement", "Mișcare lină"), "normal",
                 hint=L("Больше кадров — плавнее движение, но чуть больше нагрузка на компьютер.",
                        "More frames — smoother movement, but a little more load on the PC.",
                        "Mai multe cadre — mișcare mai lină, dar puțin mai multă încărcare."),
                 options=(("eco", L("Экономная", "Economy", "Economică")), ("normal", L("Обычная", "Normal", "Normală")),
                          ("smooth", L("Плавная", "Smooth", "Lină")))),
         Setting("wander", "bool", L("Бродить по экрану", "Roam the screen", "Se plimbă pe ecran"), True,
                 hint=L("Выключите — питомец не гуляет, а только перебирается между местами, где можно сесть.",
                        "Off — the pet does not stroll, it only moves between places where it can sit.",
                        "Oprit — nu se plimbă, doar trece dintr-un loc de stat în altul.")),
         Setting("leave", "bool", L("Сам уходит с места, куда его посадили", "Leaves the place you put it", "Pleacă singur de unde l-ai pus"),
                 True, hint=L("Выключите — перетащенный питомец остаётся там, где его отпустили: живёт, реагирует и спит, "
                              "но сам не уходит. Окно, на котором он сидит, увозит его с собой.",
                              "Off — a pet you dragged stays where you dropped it: it lives, reacts and sleeps but does "
                              "not wander off. The window it sits on carries it along.",
                              "Oprit — rămâne unde l-ai lăsat: trăiește, reacționează și doarme, dar nu pleacă. "
                              "Fereastra pe care stă îl duce cu ea.")),
         Setting("sit_windows", "bool", L("Садиться на окна и панель задач", "Sit on windows and the taskbar",
                                          "Stă pe ferestre și pe bară"), True,
                 hint=L("Сидит на верхнем краю окон; окно сдвинули — едет вместе с ним, закрыли — спрыгивает.",
                        "Sits on the top edge of windows; move the window and it rides along, close it and it jumps off.",
                        "Stă pe marginea de sus a ferestrelor; muți fereastra — merge cu ea, o închizi — sare jos.")),
         Setting("pranks", "bool", L("Шалости", "Tricks", "Șotii"), True,
                 hint=L("Пузыри, жвачка, сальто, перекус из Корзины, взгляд из-за окна — у каждого свои.",
                        "Bubbles, bubble gum, a snack from the Recycle Bin, peeking over a window — each has its own.",
                        "Bule, gumă, o gustare din Coș, privit peste fereastră — fiecare are ale lui.")),
         Setting("react", "bool", L("Отвечать на голос Jarvis", "Answer Jarvis's voice", "Răspunde vocii lui Jarvis"), True,
                 hint=L("Слушает, думает, говорит, удивляется ошибке, радуется выполненной команде и надевает каску, "
                        "пока работает агент.",
                        "Listens, thinks, talks, is surprised by an error, cheers a finished command and puts on a hard "
                        "hat while the agent works.",
                        "Ascultă, se gândește, vorbește, se miră de o eroare, se bucură de o comandă reușită și pune "
                        "casca cât lucrează agentul.")),
         Setting("dance", "bool", L("Танцевать под музыку", "Dance to music", "Dansează pe muzică"), True,
                 hint=L("Танцует в такт, пока на компьютере играет музыка. Звук не записывается — "
                        "считывается только громкость.",
                        "Dances to the beat while music plays on the PC. Nothing is recorded — only the loudness is read.",
                        "Dansează în ritm cât cântă muzica pe PC. Nu se înregistrează nimic — se citește doar volumul.")),
         Setting("seasonal", "bool", L("Сезонные аксессуары", "Seasonal accessories", "Accesorii de sezon"), True,
                 hint=L("Шарф зимой, колпак в декабре.", "A scarf in winter, a Santa hat in December.",
                        "Fular iarna, căciulă de Moș Crăciun în decembrie.")),
         Setting("hide_fullscreen", "bool", L("Прятать в играх и полноэкранных окнах", "Hide in games and full screen",
                                              "Ascunde în jocuri și pe tot ecranul"), True),
         Setting("sleep_after", "choice", L("Засыпать после бездействия", "Fall asleep when idle", "Adoarme când nu faci nimic"),
                 "10", hint=L("Если вы не трогаете мышь и клавиатуру, питомец засыпает и просыпается при первом движении.",
                              "If you do not touch the mouse and keyboard, the pet falls asleep and wakes at the first move.",
                              "Dacă nu atingi mouse-ul și tastatura, adoarme și se trezește la prima mișcare."),
                 options=(("5", L("5 мин", "5 min", "5 min")), ("10", L("10 мин", "10 min", "10 min")),
                          ("15", L("15 мин", "15 min", "15 min")), ("30", L("30 мин", "30 min", "30 min")),
                          ("never", L("Не засыпать", "Never", "Niciodată")))),
         Setting("off_anims", "text", L("Выключенные анимации", "Animations turned off", "Animații oprite"), "",
                 max_length=600, pattern=r"[a-z_]+(?:,[a-z_]+)*"),
         Setting("spot", "text", L("Место", "Place", "Loc"), "", max_length=24, pattern=r"-?\d{1,6},-?\d{1,6}")),
    ),
    Plugin(
        "status_island", "desktop", "panels-top-left", "#2a3f9e",
        L("Островок", "Status island", "Insula de stare"),
        L("Плашка у края экрана, как Dynamic Island: что происходит сейчас — голос, команды, агент, "
          "таймер, музыка — и быстрые действия.",
          "A pill at the screen edge, like Dynamic Island: what is happening now — voice, commands, agent, "
          "timer, music — and quick actions.",
          "O bandă la marginea ecranului, ca Dynamic Island: ce se întâmplă acum — voce, comenzi, agent, "
          "cronometru, muzică — și acțiuni rapide."),
        True,
        (Setting("style", "choice", L("Форма", "Shape", "Formă"), "island",
                 options=(("island", L("Островок — парит у края", "Island — floats at the edge", "Insulă — plutește la margine")),
                          ("notch", L("Вырез — прилип к верху экрана", "Notch — glued to the top", "Decupaj — lipit de sus"))),
                 hint=L("«Вырез» работает только сверху.", "“Notch” works only at the top.", "„Decupaj” merge doar sus.")),
         Setting("edge", "choice", L("Край экрана", "Screen edge", "Marginea ecranului"), "top",
                 options=(("top", L("Сверху", "Top", "Sus")), ("bottom", L("Снизу", "Bottom", "Jos")))),
         Setting("monitor", "choice", L("Монитор", "Monitor", "Monitor"), "primary",
                 options=(("primary", L("Основной", "Main", "Principal")),
                          ("cursor", L("Где мышь", "Where the mouse is", "Unde e mouse-ul")),
                          ("1", L("Второй", "Second", "Al doilea")), ("2", L("Третий", "Third", "Al treilea")))),
         Setting("offset", "int", L("Отступ от края", "Distance from the edge", "Distanța de la margine"), 8,
                 minimum=0, maximum=80, suffix=L(" пикс.", " px", " px")),
         Setting("size", "choice", L("Размер", "Size", "Mărime"), "100",
                 options=(("85", L("Маленький", "Small", "Mic")), ("100", L("Обычный", "Normal", "Normal")),
                          ("115", L("Крупный", "Large", "Mare")), ("130", L("Очень крупный", "Extra large", "Foarte mare")))),
         Setting("background", "choice", L("Фон", "Background", "Fundal"), "black",
                 options=(("black", L("Чёрный, как на телефоне", "Black, as on a phone", "Negru, ca pe telefon")),
                          ("graphite", L("Графит", "Graphite", "Grafit")), ("midnight", L("Тёмно-синий", "Midnight blue", "Albastru închis")),
                          ("glass", L("Стекло", "Glass", "Sticlă")), ("theme", L("Цвет темы Jarvis", "Jarvis theme colour", "Culoarea temei Jarvis")))),
         Setting("opacity", "int", L("Непрозрачность", "Opacity", "Opacitate"), 100, minimum=40, maximum=100,
                 suffix=L(" %", " %", " %")),
         Setting("accent", "choice", L("Цвета событий", "Event colours", "Culorile evenimentelor"), "activity",
                 options=(("activity", L("Свой цвет у каждого события", "Each event its own colour", "Fiecare eveniment cu culoarea lui")),
                          ("theme", L("Один — цвет темы", "One — the theme colour", "Una — culoarea temei")))),
         Setting("glow", "bool", L("Свечение вокруг", "Glow around it", "Strălucire în jur"), True),
         Setting("idle", "choice", L("Когда ничего не происходит", "When nothing happens", "Când nu se întâmplă nimic"), "dot",
                 options=(("dot", L("Маленькая плашка", "A small pill", "O bandă mică")), ("clock", L("Часы", "Clock", "Ceas")),
                          ("clock_date", L("Часы и дата", "Clock and date", "Ceas și dată")),
                          ("hide", L("Спрятать", "Hide", "Ascunde")))),
         Setting("expand", "choice", L("Открывать карточку", "Open the card", "Deschide cardul"), "hover",
                 options=(("hover", L("Наведением мыши", "On hover", "La trecerea mouse-ului")),
                          ("click", L("Щелчком", "On click", "La clic")))),
         Setting("hover_delay", "int", L("Задержка наведения", "Hover delay", "Întârzierea la trecere"), 300,
                 minimum=0, maximum=1500, suffix=L(" мс", " ms", " ms")),
         Setting("animation", "choice", L("Анимация", "Animation", "Animație"), "smooth",
                 options=(("smooth", L("Плавная, с пружинкой", "Smooth, springy", "Lină, cu arc")),
                          ("fast", L("Быстрая", "Fast", "Rapidă")), ("off", L("Без анимации", "None", "Fără animație")))),
         Setting("fps", "choice", L("Плавность", "Frame rate", "Fluiditate"), "60",
                 options=(("30", L("30 к/с", "30 fps", "30 fps")), ("60", L("60 к/с", "60 fps", "60 fps"))),
                 hint=L("Кадры рисуются только пока что-то движется.", "Frames are drawn only while something moves.",
                        "Cadrele se desenează doar cât ceva se mișcă.")),
         Setting("hide_fullscreen", "bool", L("Прятать в видео на весь экран", "Hide in full-screen video",
                                              "Ascunde în video pe tot ecranul"), True,
                 hint=L("В играх островок остаётся, если включено «Игры».", "In games the island stays when “Games” is on.",
                        "În jocuri insula rămâne dacă „Jocuri” e pornit.")),
         Setting("second", "bool", L("Второй пузырёк", "A second bubble", "A doua bulă"), True,
                 hint=L("Когда идут два дела сразу (например, музыка и таймер), второе — кружком рядом.",
                        "When two things run at once (say music and a timer), the second is a circle beside it.",
                        "Când merg două lucruri deodată (de exemplu muzică și cronometru), al doilea e un cerc alături.")),
         _hotkey("ctrl+alt+j", L("Открыть / закрепить", "Open / pin", "Deschide / fixează")),
         Setting("p_jarvis", "choice", L("Jarvis: выполняет, говорит, отвечает", "Jarvis: working, speaking, answering", "Jarvis: lucrează, vorbește, răspunde"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_discord", "choice", L("Discord: звонок", "Discord: call", "Discord: apel"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_games", "choice", L("Игры", "Games", "Jocuri"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_steam", "choice", L("Steam: загрузки", "Steam: downloads", "Steam: descărcări"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_media", "choice", L("Музыка и видео", "Music and video", "Muzică și video"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_timers", "choice", L("Таймеры и будильники", "Timers and alarms", "Cronometre și alarme"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_notifications", "choice", L("Уведомления Windows", "Windows notifications", "Notificări Windows"), "off",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_volume", "choice", L("Громкость", "Volume", "Volum"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_twitch", "choice", L("Чат Twitch", "Twitch chat", "Chat Twitch"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_tools", "choice", L("Диктовка, субтитры, конвертер", "Dictation, captions, converter", "Dictare, subtitrări, convertor"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_breaks", "choice", L("Перерывы", "Breaks", "Pauze"), "normal",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("p_battery", "choice", L("Батарея ноутбука", "Laptop battery", "Bateria laptopului"), "low",
                 options=(("off", L("Выключено", "Off", "Oprit")), ("low", L("Низкий", "Low", "Scăzut")),
                          ("normal", L("Обычный", "Normal", "Normal")), ("high", L("Высокий", "High", "Ridicat")),
                          ("top", L("Всегда первым", "Always first", "Mereu primul")))),
         Setting("show_hearing", "bool", L("Слышит речь", "Hears speech", "Aude vorbire"), False),
         Setting("show_reply", "bool", L("Ответы Jarvis", "Jarvis' answers", "Răspunsurile lui Jarvis"), True),
         Setting("media_clock", "bool", L("Часы вместо названия в мини-плеере", "Clock instead of title in mini player",
                                           "Ceas în locul titlului în miniplayer"), False),
         Setting("panel_stats", "bool", L("Загрузка процессора и памяти", "CPU and memory use", "Utilizare CPU și RAM"), True),
         *_ISLAND_SLOTS,
         Setting("paused_media", "bool", L("Музыка на паузе", "Paused music", "Muzica pe pauză"), True),
         Setting("game_peek", "bool", L("Открывать карточку при запуске игры", "Open the card when a game starts",
                                        "Deschide cardul când pornește un joc"), True,
                 hint=L("На 4 секунды: обложка, название, время.", "For 4 seconds: banner, name, time.",
                        "Pentru 4 secunde: banner, nume, timp.")),
         Setting("game_summary", "bool", L("Сказать, сколько я играл", "Tell me how long I played", "Spune-mi cât am jucat"), True,
                 hint=L("Когда игра закрыта: «Вы играли 1 ч 05 мин» и сколько всего сегодня.",
                        "When the game closes: “You played 1 h 05 min” and the total for today.",
                        "Când jocul se închide: „Ai jucat 1 h 05 min” și totalul de azi.")),
         Setting("game_fullscreen", "bool", L("Любая 3D-программа на весь экран — игра", "Any full-screen 3D program is a game",
                                              "Orice program 3D pe tot ecranul e joc"), True,
                 hint=L("Игры Steam, Epic, GOG, Riot, Ubisoft, EA, Battle.net и Xbox узнаются и без этого.",
                        "Steam, Epic, GOG, Riot, Ubisoft, EA, Battle.net and Xbox games are recognised without it.",
                        "Jocurile Steam, Epic, GOG, Riot, Ubisoft, EA, Battle.net și Xbox sunt recunoscute și fără asta.")),
         Setting("my_games", "tags", L("Мои игры", "My games", "Jocurile mele"), "",
                 hint=L("Имена .exe, которые тоже считать играми, например minecraft.exe.",
                        "Names of .exe files to count as games too, e.g. minecraft.exe.",
                        "Nume de fișiere .exe considerate tot jocuri, de exemplu minecraft.exe.")),
         Setting("not_games", "tags", L("Не игры", "Not games", "Nu sunt jocuri"), "",
                 hint=L("Программы, которые островок ошибочно принял за игру.", "Programs the island took for a game by mistake.",
                        "Programe pe care insula le-a luat greșit drept joc.")),
         Setting("notification_text", "bool", L("Показывать текст уведомления", "Show the notification text",
                                                "Arată textul notificării"), True,
                 hint=L("Выключено — только имя программы: удобно, когда экран видят другие.",
                        "Off — only the app name: handy when others see your screen.",
                        "Oprit — doar numele programului: util când alții îți văd ecranul.")),
         Setting("notification_seconds", "int", L("Уведомление видно", "A notification stays", "Notificarea rămâne"), 5,
                 minimum=2, maximum=15, suffix=L(" с", " s", " s")),
         Setting("flash_seconds", "int", L("Громкость видна", "Volume stays", "Volumul rămâne"), 3,
                 minimum=1, maximum=10, suffix=L(" с", " s", " s")),
         Setting("qa_mic", "bool", L("Микрофон", "Microphone", "Microfon"), True),
         Setting("qa_quiet", "bool", L("Тихий режим", "Quiet mode", "Mod silențios"), True),
         Setting("qa_captions", "bool", L("Субтитры", "Captions", "Subtitrări"), True),
         Setting("qa_screenshot", "bool", L("Снимок экрана", "Screenshot", "Captură de ecran"), True),
         Setting("qa_timer", "bool", L("Таймер на 5 минут", "5-minute timer", "Cronometru de 5 minute"), False),
         Setting("qa_clipboard", "bool", L("История буфера", "Clipboard history", "Istoric clipboard"), False),
         Setting("qa_jarvis", "bool", L("Открыть Jarvis", "Open Jarvis", "Deschide Jarvis"), True)),
        (("demo", L("Показать пример", "Show an example", "Arată un exemplu")),),
    ),
    Plugin(
        "breaks", "desktop", "coffee", "#3aa05a",
        L("Перерывы", "Breaks", "Pauze"),
        L("Напоминает дать глазам отдых, размяться и выпить воды — считает только реальное время за "
          "компьютером и не мешает играм и звонкам.",
          "Reminds you to rest your eyes, stretch and drink water — counts only real time at the "
          "computer and does not interrupt games or calls.",
          "Îți amintește să-ți odihnești ochii, să te întinzi și să bei apă — numără doar timpul real la "
          "calculator și nu deranjează jocurile sau apelurile."),
        True,
        (Setting("eyes_on", "bool", L("Глаза — правило 20-20-20", "Eyes — the 20-20-20 rule", "Ochi — regula 20-20-20"), True,
                 hint=L("Посмотреть вдаль 20 секунд.", "Look into the distance for 20 seconds.", "Privește în depărtare 20 de secunde.")),
         Setting("eyes_every", "choice", L("Глаза", "Eyes", "Ochi"), "20", options=(("10", L("каждые 10 мин", "every 10 min", "la fiecare 10 min")), ("15", L("каждые 15 мин", "every 15 min", "la fiecare 15 min")), ("20", L("каждые 20 мин", "every 20 min", "la fiecare 20 min")), ("25", L("каждые 25 мин", "every 25 min", "la fiecare 25 min")), ("30", L("каждые 30 мин", "every 30 min", "la fiecare 30 min")), ("40", L("каждые 40 мин", "every 40 min", "la fiecare 40 min")), ("45", L("каждые 45 мин", "every 45 min", "la fiecare 45 min")), ("60", L("каждые 60 мин", "every 60 min", "la fiecare 60 min")),)),
         Setting("stretch_on", "bool", L("Разминка", "Stretch", "Întinderi"), True,
                 hint=L("Встать, потянуться, пройтись пару минут.", "Stand up, stretch, walk for a couple of minutes.",
                        "Ridică-te, întinde-te, plimbă-te câteva minute.")),
         Setting("stretch_every", "choice", L("Разминка", "Stretch", "Întinderi"), "55", options=(("30", L("каждые 30 мин", "every 30 min", "la fiecare 30 min")), ("40", L("каждые 40 мин", "every 40 min", "la fiecare 40 min")), ("45", L("каждые 45 мин", "every 45 min", "la fiecare 45 min")), ("50", L("каждые 50 мин", "every 50 min", "la fiecare 50 min")), ("55", L("каждые 55 мин", "every 55 min", "la fiecare 55 min")), ("60", L("каждые 60 мин", "every 60 min", "la fiecare 60 min")), ("75", L("каждые 75 мин", "every 75 min", "la fiecare 75 min")), ("90", L("каждые 90 мин", "every 90 min", "la fiecare 90 min")), ("120", L("каждые 120 мин", "every 120 min", "la fiecare 120 min")),)),
         Setting("water_on", "bool", L("Вода", "Water", "Apă"), True,
                 hint=L("Стакан воды.", "A glass of water.", "Un pahar cu apă.")),
         Setting("water_every", "choice", L("Вода", "Water", "Apă"), "90", options=(("45", L("каждые 45 мин", "every 45 min", "la fiecare 45 min")), ("60", L("каждые 60 мин", "every 60 min", "la fiecare 60 min")), ("75", L("каждые 75 мин", "every 75 min", "la fiecare 75 min")), ("90", L("каждые 90 мин", "every 90 min", "la fiecare 90 min")), ("120", L("каждые 120 мин", "every 120 min", "la fiecare 120 min")), ("150", L("каждые 150 мин", "every 150 min", "la fiecare 150 min")), ("180", L("каждые 180 мин", "every 180 min", "la fiecare 180 min")),)),
         Setting("voice", "bool", L("Голосом", "By voice", "Prin voce"), False,
                 hint=L("Ассистент скажет напоминание вслух текущим голосом.", "The assistant says the reminder aloud in its current voice.",
                        "Asistentul rostește mementoul cu vocea curentă.")),
         Setting("pet", "bool", L("С питомцем", "With the pet", "Cu animăluțul"), True,
                 hint=L("Сработает, когда включён плагин «Питомец».", "Works when the “Desktop pet” plugin is on.",
                        "Funcționează când pluginul „Animăluț” e pornit.")),
         Setting("quiet_enabled", "bool", L("Тихие часы", "Quiet hours", "Ore de liniște"), False,
                 hint=L("В это время напоминаний нет.", "No reminders during these hours.", "Fără mementouri în aceste ore.")),
         Setting("quiet_from", "choice", L("С", "From", "De la"), "22", options=(("0", L("00:00", "00:00", "00:00")), ("1", L("01:00", "01:00", "01:00")), ("2", L("02:00", "02:00", "02:00")), ("3", L("03:00", "03:00", "03:00")), ("4", L("04:00", "04:00", "04:00")), ("5", L("05:00", "05:00", "05:00")), ("6", L("06:00", "06:00", "06:00")), ("7", L("07:00", "07:00", "07:00")), ("8", L("08:00", "08:00", "08:00")), ("9", L("09:00", "09:00", "09:00")), ("10", L("10:00", "10:00", "10:00")), ("11", L("11:00", "11:00", "11:00")), ("12", L("12:00", "12:00", "12:00")), ("13", L("13:00", "13:00", "13:00")), ("14", L("14:00", "14:00", "14:00")), ("15", L("15:00", "15:00", "15:00")), ("16", L("16:00", "16:00", "16:00")), ("17", L("17:00", "17:00", "17:00")), ("18", L("18:00", "18:00", "18:00")), ("19", L("19:00", "19:00", "19:00")), ("20", L("20:00", "20:00", "20:00")), ("21", L("21:00", "21:00", "21:00")), ("22", L("22:00", "22:00", "22:00")), ("23", L("23:00", "23:00", "23:00")),)),
         Setting("quiet_to", "choice", L("До", "Until", "Până la"), "8", options=(("0", L("00:00", "00:00", "00:00")), ("1", L("01:00", "01:00", "01:00")), ("2", L("02:00", "02:00", "02:00")), ("3", L("03:00", "03:00", "03:00")), ("4", L("04:00", "04:00", "04:00")), ("5", L("05:00", "05:00", "05:00")), ("6", L("06:00", "06:00", "06:00")), ("7", L("07:00", "07:00", "07:00")), ("8", L("08:00", "08:00", "08:00")), ("9", L("09:00", "09:00", "09:00")), ("10", L("10:00", "10:00", "10:00")), ("11", L("11:00", "11:00", "11:00")), ("12", L("12:00", "12:00", "12:00")), ("13", L("13:00", "13:00", "13:00")), ("14", L("14:00", "14:00", "14:00")), ("15", L("15:00", "15:00", "15:00")), ("16", L("16:00", "16:00", "16:00")), ("17", L("17:00", "17:00", "17:00")), ("18", L("18:00", "18:00", "18:00")), ("19", L("19:00", "19:00", "19:00")), ("20", L("20:00", "20:00", "20:00")), ("21", L("21:00", "21:00", "21:00")), ("22", L("22:00", "22:00", "22:00")), ("23", L("23:00", "23:00", "23:00")),)),
         Setting("silent_fullscreen", "bool", L("Игры и окна во весь экран", "Games and full-screen windows", "Jocuri și ferestre pe tot ecranul"), True,
                 hint=L("И презентации: напоминание подождёт, пока они не закончатся.",
                        "And presentations: the reminder waits until they end.", "Și prezentări: mementoul așteaptă să se termine.")),
         Setting("silent_calls", "bool", L("Звонки", "Calls", "Apeluri"), True,
                 hint=L("Пока микрофоном или камерой пользуется другая программа.", "While another app uses the microphone or camera.",
                        "Cât timp altă aplicație folosește microfonul sau camera.")),
         Setting("silent_quiet_mode", "bool", L("Тихий режим Jarvis", "Jarvis quiet mode", "Modul silențios Jarvis"), True,
                 hint=L("Пока включён тихий режим, напоминаний нет.", "No reminders while quiet mode is on.",
                        "Fără mementouri cât modul silențios e pornit.")),
         Setting("silent_windows_dnd", "bool", L("«Не беспокоить» Windows", "Windows “Do not disturb”", "„Nu deranja” din Windows"), True,
                 hint=L("Если Windows сообщает, что «Не беспокоить» включено, напоминание ждёт.",
                        "If Windows reports “Do not disturb”, the reminder waits.",
                        "Dacă Windows raportează „Nu deranja”, mementoul așteaptă."))),
        (("try_eyes", L("Глаза", "Eyes", "Ochi")), ("try_stretch", L("Разминка", "Stretch", "Întinderi")),
         ("try_water", L("Вода", "Water", "Apă"))),
    ),
    # --- PC and home control ---------------------------------------------
    Plugin(
        "quick_circle", "control", "circle-dot-dashed", "#475569",
        L("Круг действий", "Action circle", "Cerc de acțiuni"),
        L("Круговое меню у курсора: ваши команды в один щелчок, действия для активного окна, медиа и поиск.",
          "A radial menu at the cursor: your commands in one click, actions for the active window, media and search.",
          "Un meniu circular lângă cursor: comenzile tale dintr-un clic, acțiuni pentru fereastra activă, media și căutare."),
        True,
        (_hotkey("ctrl+alt+c"),
         Setting("items", "int", L("Пунктов в круге", "Items in the circle", "Elemente în cerc"), 10, minimum=4, maximum=12,
                 suffix=_ITEMS,
                 hint=L("Сначала ваши команды, потом поиск, окно и медиа; что не помещается — не показывается.",
                        "Your commands first, then search, window and media; what does not fit is left out.",
                        "Întâi comenzile tale, apoi căutarea, fereastra și media; ce nu încape nu apare.")),
         Setting("commands", "tags", L("Команды в круге", "Commands in the circle", "Comenzi în cerc"), "",
                 hint=L("Названия команд из библиотеки команд. Пусто — ваши первые 4 команды.",
                        "Command names from the command library. Empty — your first 4 commands.",
                        "Numele comenzilor din biblioteca de comenzi. Gol — primele tale 4 comenzi.")),
         Setting("show_search", "bool", L("Поиск выделенного текста", "Search the selected text", "Caută textul selectat"), True),
         Setting("search_engine", "choice", L("Поисковик", "Search engine", "Motor de căutare"), "google",
                 options=(("google", L("Google", "Google", "Google")), ("duckduckgo", L("DuckDuckGo", "DuckDuckGo", "DuckDuckGo")),
                          ("bing", L("Bing", "Bing", "Bing")))),
         Setting("show_window", "bool", L("Действия для окна", "Window actions", "Acțiuni pentru fereastră"), True,
                 hint=L("Свернуть, развернуть, поверх всех, закрыть — для окна, которое было активным.",
                        "Minimize, maximize, always on top, close — for the window that was active.",
                        "Minimizează, maximizează, deasupra tuturor, închide — pentru fereastra activă.")),
         Setting("show_media", "bool", L("Медиа", "Media", "Media"), True,
                 hint=L("Пауза / играть, следующий трек, без звука.", "Play / pause, next track, mute.",
                        "Pauză / redă, piesa următoare, fără sunet."))),
    ),
    Plugin(
        "pc_control", "control", "send", "#21a366",
        L("PC Control", "PC Control", "PC Control"),
        L("Запуск ваших команд из своего Telegram-бота: папки и команды кнопками и текстом. "
          "Источник — редактор команд.",
          "Run your commands from your own Telegram bot: folders and commands as buttons and text. "
          "Source — the command editor.",
          "Rulează comenzile tale din propriul bot Telegram: dosare și comenzi ca butoane și text. "
          "Sursa — editorul de comenzi."),
        True,
        (Setting("token", "secret", L("Токен бота (BotFather)", "Bot token (BotFather)", "Tokenul botului (BotFather)"), "",
                 hint=L("Из @BotFather → /newbot. Хранится в защищённом хранилище Windows, не в config.json.",
                        "From @BotFather → /newbot. Kept in Windows protected storage, not in config.json.",
                        "De la @BotFather → /newbot. Se păstrează în stocarea protejată Windows, nu în config.json."),
                 max_length=100),
         Setting("owner_id", "text", L("Telegram ID владельца", "Owner Telegram ID", "ID Telegram proprietar"), "",
                 hint=L("Бот выполняет команды только от вас. Не знаете ID — напишите боту /start, он подскажет.",
                        "The bot runs commands only for you. Don't know your ID — send /start to the bot.",
                        "Botul rulează comenzi doar pentru tine. Nu știi ID-ul — trimite /start botului."),
                 max_length=15, pattern=r"\d{3,15}"),
         Setting("ui_mode", "choice", L("Тип интерфейса бота", "Bot interface", "Interfața botului"), "inline",
                 hint=L("Кнопки под сообщением бота или клавиатура внизу чата.", "Buttons under the bot message or a keyboard at the bottom.",
                        "Butoane sub mesajul botului sau tastatură jos în chat."),
                 options=(("inline", L("Под сообщением", "Under message", "Sub mesaj")),
                          ("keyboard", L("Клавиатура", "Keyboard", "Tastatură")))),
         Setting("screenshots", "bool", L("Снимки экрана", "Screenshots", "Capturi de ecran"), False,
                 hint=L("По команде /screenshot бот отправит снимок основного экрана только в ваш личный чат. "
                        "На снимке будет виден и личный текст. На заблокированном ПК функция недоступна.",
                        "With /screenshot the bot sends the primary screen only to your private chat. "
                        "Private text on screen will be visible. Unavailable when the PC is locked.",
                        "Cu /screenshot botul trimite ecranul principal doar în chatul tău privat. "
                        "Textul personal de pe ecran va fi vizibil. Funcția este oprită cât timp PC-ul e blocat.")),
         Setting("free_text", "bool", L("Писать Jarvis своими словами", "Talk to Jarvis in your own words",
                                        "Scrie-i lui Jarvis cu cuvintele tale"), True,
                 hint=L("Сообщение, которого нет в меню, Jarvis выполнит как команду в своём чате: «звук 10%», "
                        "«создай файл…», вопрос к ИИ. Некоторые действия потребуют подтверждения.",
                        "A message that is not in the menu is run by Jarvis like a command typed in its chat: "
                        "“volume 10%”, “create a file…”, a question to the AI. Some actions require confirmation.",
                        "Un mesaj care nu e în meniu e rulat de Jarvis ca o comandă scrisă în chatul lui: „volum 10%”, "
                        "„creează un fișier…”, o întrebare pentru AI. Unele acțiuni cer confirmare.")),
         Setting("ignore_unknown", "bool", L("Игнорировать сообщения без команд", "Ignore messages without commands",
                                             "Ignoră mesajele fără comenzi"), False,
                 hint=L("Когда «своими словами» выключено: обычные сообщения не считаются командами.",
                        "When “own words” is off: ordinary messages are not treated as commands.",
                        "Când „cuvintele tale” e oprit: mesajele obișnuite nu sunt considerate comenzi.")),
         Setting("phone_confirmations", "bool",
                 L("Подтверждать действия в Telegram", "Confirm actions in Telegram", "Confirmă acțiuni în Telegram"), True,
                 hint=L("Для команд из личного чата, например «Спящий режим», вопрос появится и на ПК, и в Telegram. "
                        "Нажмите кнопку или напишите «да» или «нет». Для скриптов нужен ПК.",
                        "For private chat commands such as sleep, the question appears on the PC and in Telegram. "
                        "Tap a button or type yes or no. Scripts require the PC.",
                        "Pentru comenzi din chatul privat, precum repausul, întrebarea apare pe PC și în Telegram. "
                        "Apasă un buton sau scrie „da” sau „nu”. Scripturile se confirmă pe PC.")),
         Setting("confirm_sensitive", "bool", L("Подтверждать команды «спросить перед запуском»", "Confirm “ask before run” commands",
                                                "Confirmă comenzile „întreabă înainte”"), True,
                 hint=L("Перед запуском сохранённой команды ответьте «да» или «нет» в чате.", "Reply yes or no in chat before running the saved command.",
                        "Răspunde cu „da” sau „nu” în chat înainte de pornirea comenzii salvate.")),
         Setting("notify", "bool", L("Уведомления о выполнении команд", "Command result notifications", "Notificări despre comenzi"), True,
                 hint=L("Отправлять в Telegram текст об успехе, ошибке или недоступности команды. Независимо от голосовых ответов на ПК.",
                        "Send success, error or unavailability text to Telegram. Independent of spoken replies on the PC.",
                        "Trimite în Telegram rezultatul, eroarea sau indisponibilitatea. Independent de răspunsurile vocale pe PC.")),
         Setting("voice_replies", "bool", L("Голосовые ответы программы", "Spoken replies on the PC", "Răspunsuri vocale pe PC"), True,
                 hint=L("Озвучивать на компьютере ответы команд, запущенных из Telegram. Глобальный тихий режим имеет приоритет.",
                        "Speak replies of Telegram-started commands on the PC. Global quiet mode wins.",
                        "Rostește pe PC răspunsurile comenzilor din Telegram. Modul silențios global are prioritate.")),
         Setting("autostart", "bool", L("Запускать вместе с программой", "Start with the app", "Pornește odată cu aplicația"), True)),
        (("check", L("Проверить подключение", "Check connection", "Verifică conexiunea")),
         ("open", L("Открыть бота", "Open the bot", "Deschide botul"))),
    ),
    Plugin(
        "smart_home", "control", "house", "#0e7490",
        L("Умный дом", "Smart home", "Casă inteligentă"),
        L("Голосом и кнопками управляет светом, розетками и сценами через Home Assistant в вашей сети.",
          "Controls lights, plugs and scenes by voice and buttons through Home Assistant on your network.",
          "Controlează lumini, prize și scene prin voce și butoane prin Home Assistant din rețeaua ta."),
        True,
        (Setting("url", "text", L("Адрес сервера", "Server address", "Adresa serverului"), "http://homeassistant.local:8123", max_length=200,
                 hint=L("HTTP не шифрует токен. Используйте HTTPS или доверенную сеть.",
                        "HTTP does not encrypt tokens. Use HTTPS or a trusted network.",
                        "HTTP nu criptează tokenul. Folosește HTTPS sau o rețea de încredere.")),
         Setting("ha_token", "secret", L("Токен доступа", "Access token", "Token de acces"), "", max_length=1900,
                 hint=L("Хранится в защищённом хранилище Windows для этого адреса.",
                        "Windows protects the saved token for this address.",
                        "Windows protejează tokenul salvat pentru această adresă.")),
         Setting("voice", "bool", L("Команды голосом и в чате", "Voice and chat commands", "Comenzi vocale și prin chat"), True),
         Setting("confirm_lights", "bool", L("Подтверждать и для света", "Ask before controlling lights too",
                                           "Confirmă și luminile"), False),
         Setting("aliases", "multiline", L("Короткие имена", "Short names", "Nume scurte"), "", max_length=4000,
                 hint=L("По одному на строку. Пример: стол = light.desk",
                        "One per line. Example: desk = light.desk",
                        "Unul pe rând. Exemplu: birou = light.desk"))),
    ),
    Plugin(
        "timers", "control", "hourglass", "#7c3aed",
        L("Таймеры и будильники", "Timers and alarms", "Cronometre și alarme"),
        L("«Поставь таймер на 10 минут», «разбуди в 7:30»: несколько таймеров сразу, напоминание голосом и "
          "уведомлением, даже если окно свёрнуто.",
          "“Set a timer for 10 minutes”, “wake me at 7:30”: several timers at once, voice and notification "
          "reminders even when the window is minimized.",
          "„Pune un cronometru de 10 minute”, „trezește-mă la 7:30”: mai multe cronometre, memento vocal și "
          "notificare chiar dacă fereastra e minimizată."),
        True,
        (Setting("sound", "bool", L("Звуковой сигнал", "Sound signal", "Semnal sonor"), True,
                 hint=L("Повторяющийся сигнал, пока вы не нажмёте «Стоп» или «Отложить».",
                        "A repeating signal until you press Stop or Snooze.",
                        "Un semnal repetat până apeși Stop sau Amână.")),
         Setting("ring_seconds", "int", L("Звонить не дольше", "Ring for at most", "Sună cel mult"), 60, minimum=10, maximum=300,
                 suffix=L(" с", " s", " s")),
         Setting("speak", "bool", L("Сказать вслух", "Say it aloud", "Spune cu voce"), True,
                 hint=L("«Время вышло: таймер на 10 минут», «Будильник: 07:30». Тихий режим имеет приоритет.",
                        "“Time is up: 10 minute timer”, “Alarm: 07:30”. Quiet mode wins.",
                        "„Timpul a expirat: cronometru de 10 minute”, „Alarmă: 07:30”. Modul silențios are prioritate.")),
         Setting("popup", "bool", L("Окно поверх всех окон", "Window on top of everything", "Fereastră deasupra tuturor"), True,
                 hint=L("С кнопками «Отложить» и «Стоп». Работает, даже если Jarvis свёрнут.",
                        "With Snooze and Stop buttons. Works even when Jarvis is minimized.",
                        "Cu butoanele Amână și Stop. Funcționează chiar dacă Jarvis e minimizat.")),
         Setting("snooze", "int", L("Отложить на", "Snooze for", "Amână cu"), 5, minimum=1, maximum=30, suffix=_MINUTES)),
    ),
    # --- Files, screen and streams ---------------------------------------
    Plugin(
        "converter", "files", "images", "#4e9a2f",
        L("Конвертер", "Converter", "Convertor"),
        L("Круг у курсора для выделенных файлов: картинки в PNG, JPG, WebP, ICO и PDF, сжать и уменьшить, "
          "звук и видео в нужный формат. Оригиналы не трогает.",
          "A circle at the cursor for selected files: images to PNG, JPG, WebP, ICO and PDF, compress and downsize, "
          "audio and video to the format you need. Originals stay untouched.",
          "Un cerc lângă cursor pentru fișierele selectate: imagini în PNG, JPG, WebP, ICO și PDF, comprimare, "
          "sunet și video în formatul dorit. Originalele rămân neatinse."),
        True,
        (Setting("hotkey", "hotkey", L("Круг для выделенного", "Circle for the selection", "Cerc pentru selecție"), "ctrl+alt+x",
                 hint=L("Клавиша заработает, когда плагин включён.", "The key works when the plugin is on.",
                        "Tasta funcționează când pluginul e activ.")),
         Setting("region_hotkey", "hotkey", L("Снимок области", "Screen area", "Zonă de ecran"), "",
                 hint=L("По желанию: обведите область экрана — и сразу круг действий над снимком.",
                        "Optional: draw a screen area — and get the action circle for that snapshot.",
                        "Opțional: încadrează o zonă a ecranului — și apare cercul de acțiuni pentru captură.")),
         Setting("destination", "choice", L("Куда класть", "Where to save", "Unde salvez"), "next",
                 hint=L("Готовый файл получает новое имя — исходник не меняется и не перезаписывается.",
                        "The result gets a new name — the original is never changed or overwritten.",
                        "Rezultatul primește un nume nou — originalul nu se schimbă."),
                 options=(("next", L("Рядом с файлом", "Next to the file", "Lângă fișier")),
                          ("folder", L("В папку", "To a folder", "Într-un dosar")))),
         Setting("folder", "folder", L("Папка для результатов", "Results folder", "Dosarul pentru rezultate"), "",
                 hint=L("Пусто — «Загрузки\\Jarvis Converted». Сюда же попадают снимки и картинки из буфера.",
                        "Empty — “Downloads\\Jarvis Converted”. Snapshots and clipboard pictures go here too.",
                        "Gol — „Descărcări\\Jarvis Converted”. Aici ajung și capturile și imaginile din clipboard.")),
         Setting("quality", "int", L("Качество JPG", "JPG quality", "Calitate JPG"), 85, minimum=30, maximum=100,
                 hint=L("Для «в JPG» и WebP; 85 — незаметно глазу и заметно легче.", "For JPG and WebP; 85 looks the same and is much lighter.",
                        "Pentru JPG și WebP; 85 arată la fel și e mult mai ușor.")),
         Setting("s_format", "bool", L("Формат", "Format", "Format"), True),
         Setting("s_compress", "bool", L("Сжать", "Compress", "Comprimă"), True),
         Setting("s_resize", "bool", L("Уменьшить", "Downsize", "Micșorează"), True),
         Setting("s_rotate", "bool", L("Повернуть", "Rotate", "Rotește"), True),
         Setting("s_crop", "bool", L("Обрезать", "Crop", "Decupează"), True),
         Setting("s_nometa", "bool", L("Без метаданных", "No metadata", "Fără metadate"), True),
         Setting("s_pdf", "bool", L("В PDF", "To PDF", "În PDF"), True),
         Setting("s_clipboard", "bool", L("В буфер", "To clipboard", "În clipboard"), True),
         Setting("s_mp3", "bool", L("MP3", "MP3", "MP3"), True),
         Setting("s_m4a", "bool", L("M4A", "M4A", "M4A"), True),
         Setting("s_wav", "bool", L("WAV", "WAV", "WAV"), True),
         Setting("s_flac", "bool", L("FLAC", "FLAC", "FLAC"), True),
         Setting("s_ogg", "bool", L("OGG", "OGG", "OGG"), True),
         Setting("s_opus", "bool", L("OPUS", "OPUS", "OPUS"), True),
         Setting("s_mp4", "bool", L("В MP4", "To MP4", "În MP4"), True),
         Setting("s_vcompress", "bool", L("Сжать видео", "Compress video", "Comprimă video"), True),
         Setting("s_gif", "bool", L("В GIF", "To GIF", "În GIF"), True),
         Setting("s_tomp3", "bool", L("Звук в MP3", "Audio to MP3", "Sunet în MP3"), True),
         Setting("s_mute", "bool", L("Без звука", "No sound", "Fără sunet"), True),
         Setting("circle_theme", "choice", L("Оформление круга", "Circle style", "Aspectul cercului"), "app",
                 hint=L("«Как в программе» берёт светлое или тёмное оформление Jarvis.",
                        "“Like the app” follows the Jarvis light or dark theme.",
                        "„Ca în aplicație” urmează tema Jarvis, deschisă sau închisă."),
                 options=(("app", L("Как в программе", "Like the app", "Ca în aplicație")),
                          ("dark", L("Тёмное", "Dark", "Închis")), ("light", L("Светлое", "Light", "Deschis"))))),
        (("convert", L("Выбрать файлы…", "Choose files…", "Alege fișiere…")),),
    ),
    Plugin(
        "screenshots", "files", "scan", "#127a8f",
        L("Скриншоты", "Screenshots", "Capturi de ecran"),
        L("Снимок экрана или активного окна по клавише — сразу в буфер обмена и в файл.",
          "A screenshot of the screen or the active window on a key press — straight to the clipboard and a file.",
          "Captură a ecranului sau a ferestrei active la o tastă — direct în clipboard și într-un fișier."),
        True,
        (Setting("hotkey", "hotkey", L("Весь экран", "Whole screen", "Tot ecranul"), "ctrl+alt+s"),
         Setting("window_hotkey", "hotkey", L("Активное окно", "Active window", "Fereastra activă"), "ctrl+alt+w"),
         Setting("to_clipboard", "bool", L("Копировать в буфер обмена", "Copy to the clipboard", "Copiază în clipboard"), True),
         Setting("to_file", "bool", L("Сохранять в файл", "Save to a file", "Salvează într-un fișier"), True),
         Setting("folder", "folder", L("Папка", "Folder", "Dosar"), "",
                 hint=L("Пусто — «Изображения\\Jarvis Screenshots».", "Empty — “Pictures\\Jarvis Screenshots”.", "Gol — „Imagini\\Jarvis Screenshots”."))),
        (("capture", L("Сделать снимок экрана", "Take a screenshot", "Fă o captură")),
         ("open_folder", L("Открыть папку", "Open the folder", "Deschide dosarul"))),
    ),
    Plugin(
        "downloads_cleanup", "files", "brush", "#c99a17",
        L("Уборка загрузок", "Downloads cleanup", "Curățenie în Descărcări"),
        L("Раскладывает «Загрузки» по папкам: картинки, видео, музыка, документы, архивы, установщики. "
          "Старые установщики можно отправлять в Корзину.",
          "Sorts Downloads into folders: images, video, music, documents, archives, installers. "
          "Old installers can go to the Recycle Bin.",
          "Sortează Descărcările în dosare: imagini, video, muzică, documente, arhive, instalatoare. "
          "Instalatoarele vechi pot merge în Coșul de reciclare."),
        True,
        (Setting("folder", "folder", L("Папка загрузок", "Downloads folder", "Dosarul Descărcări"), "",
                 hint=L("Пусто — стандартная папка «Загрузки».", "Empty — the standard Downloads folder.", "Gol — dosarul standard Descărcări.")),
         Setting("min_age", "int", L("Не трогать файлы моложе", "Leave files newer than", "Nu atinge fișierele mai noi de"), 1, minimum=0, maximum=60, suffix=_DAYS),
         Setting("old_installers", "int", L("Установщики старше — в Корзину", "Installers older than — to Recycle Bin", "Instalatoare mai vechi — în Coș"), 0, minimum=0, maximum=365,
                 suffix=_DAYS, hint=L("0 — не удалять.", "0 — never delete.", "0 — nu șterge.")),
         Setting("auto", "bool", L("Убирать автоматически раз в день", "Clean automatically once a day", "Curăță automat o dată pe zi"), False)),
        (("preview", L("Показать, что будет перемещено", "Preview the changes", "Previzualizează")),
         ("run", L("Убрать сейчас", "Clean up now", "Curăță acum"))),
    ),
    Plugin(
        "streamer_helper", "files", "radio", "#d6304a",
        L("Помощник стримера", "Streamer helper", "Asistent pentru streameri"),
        L("Управление OBS голосом и командами: эфир, запись, сцены, микрофон, клипы. "
          "Чат Twitch — на островке, лентой поверх окон и вслух.",
          "Control OBS by voice and commands: live, recording, scenes, microphone, clips. "
          "Twitch chat — on the island, as an overlay and aloud.",
          "Controlează OBS prin voce și comenzi: live, înregistrare, scene, microfon, clipuri. "
          "Chatul Twitch — pe insulă, peste ferestre și cu voce."),
        True,
        (Setting("obs_host", "text", L("Адрес WebSocket", "WebSocket address", "Adresa WebSocket"),
                 "127.0.0.1:4455", max_length=100,
                 hint=L("На этом компьютере. Стандартный порт 4455.", "On this PC. The default port is 4455.",
                        "Pe acest PC. Portul implicit este 4455.")),
         Setting("obs_password", "secret", L("Пароль WebSocket", "WebSocket password", "Parola WebSocket"), "",
                 max_length=256, hint=L("Хранится в защищённом хранилище Windows.",
                                       "Saved in protected Windows storage.", "Salvată în stocarea protejată Windows.")),
         Setting("mic_input", "text", L("Микрофон в OBS", "OBS microphone", "Microfon în OBS"), "", max_length=256,
                 hint=L("Пустое поле — первый вход Mic/Aux.",
                        "Source name. Leave blank for the first Mic/Aux.",
                        "Numele sursei. Lasă gol pentru primul Mic/Aux.")),
         Setting("twitch_channel", "text", L("Канал Twitch", "Twitch channel", "Canal Twitch"), "", max_length=100,
                 hint=L("Имя или ссылка на публичный канал.", "Public channel name or link.", "Numele sau linkul canalului public.")),
         Setting("chat_island", "bool", L("На островке", "On the status island", "Pe insula de stare"), True,
                 hint=L("Включите «Островок» и задайте приоритет чата.", "Enable the status island and set the chat priority there.", "Activează insula de stare și alege acolo prioritatea chatului.")),
         Setting("chat_overlay", "bool", L("Поверх окон", "Over other windows", "Peste ferestre"), True,
                 hint=L("Лента пропускает нажатия мыши.", "Clicks pass through the chat.", "Clicurile trec prin chat.")),
         Setting("read_chat", "bool", L("Читать чат вслух", "Read chat aloud", "Citește chatul cu voce"), False,
                 hint=L("Текст передаётся выбранному голосу Jarvis. Звук может попасть в эфир.",
                        "Uses the selected Jarvis voice. The stream may pick up the sound.",
                        "Folosește vocea aleasă în Jarvis. Sunetul se poate auzi în transmisie.")),
         Setting("corner", "choice", L("Угол экрана", "Screen corner", "Colțul ecranului"), "bottom_right",
                 options=(("top_left", L("Сверху слева", "Top left", "Stânga sus")),
                          ("top_right", L("Сверху справа", "Top right", "Dreapta sus")),
                          ("bottom_left", L("Снизу слева", "Bottom left", "Stânga jos")),
                          ("bottom_right", L("Снизу справа", "Bottom right", "Dreapta jos")))),
         Setting("lines", "int", L("Сообщений на экране", "Messages on screen", "Mesaje pe ecran"), 4, minimum=1, maximum=8),
         Setting("lifetime", "int", L("Время показа", "Show each message for", "Durata afișării"), 8, minimum=3, maximum=30,
                 suffix=L(" с", " s", " s")),
         Setting("font_size", "int", L("Размер текста", "Text size", "Mărimea textului"), 16, minimum=12, maximum=26),
         Setting("opacity", "int", L("Плотность фона", "Background opacity", "Opacitatea fundalului"), 84,
                 minimum=25, maximum=100, suffix=L("%", "%", "%")),
         Setting("skip_commands", "bool", L("Скрывать команды ботов", "Hide bot commands", "Ascunde comenzile boților"), True,
                 hint=L("Строки, начинающиеся с ! или /.", "Lines starting with ! or /.", "Mesajele care încep cu ! sau /.")),
         Setting("skip_links", "bool", L("Пропускать сообщения со ссылками", "Skip messages with links", "Omite mesajele cu linkuri"), True),
         Setting("ignored_users", "tags", L("Скрытые пользователи", "Hidden users", "Utilizatori ascunși"), "",
                 hint=L("Имя пользователя Twitch", "Twitch username", "Nume de utilizator Twitch"), max_length=1500),
         Setting("read_author", "bool", L("Произносить имя автора", "Read the sender’s name", "Citește numele autorului"), True),
         Setting("speech_gap", "int", L("Интервал чтения", "Minimum time between readings", "Interval minim între citiri"), 6,
                 minimum=2, maximum=30, suffix=L(" с", " s", " s"),
                 hint=L("Если чат активен, лишние сообщения не накапливаются.",
                        "Busy chats do not build up a queue of old messages.", "Mesajele vechi nu se acumulează în coadă.")),
         Setting("clip_hotkey", "hotkey", L("Сохранить клип", "Save a clip", "Salvează un clip"), ""),
         Setting("mic_hotkey", "hotkey", L("Микрофон OBS вкл. / выкл.", "Toggle OBS microphone", "Comută microfonul OBS"), "")),
    ),
)

PLUGIN_BY_ID = {plugin.id: plugin for plugin in PLUGINS}


@dataclass(frozen=True)
class Section:
    id: str
    icon: str
    title: dict
    subtitle: dict
    keys: tuple
    groups: tuple = ()  # ((title dict, keys), ...) shown as a 2-column switch grid


CONVERTER_IMAGE_SECTORS = ("s_format", "s_compress", "s_resize", "s_rotate", "s_crop", "s_nometa", "s_pdf", "s_clipboard")
CONVERTER_AUDIO_SECTORS = ("s_mp3", "s_m4a", "s_wav", "s_flac", "s_ogg", "s_opus")
CONVERTER_VIDEO_SECTORS = ("s_mp4", "s_vcompress", "s_gif", "s_tomp3", "s_mute")

# Settings pages are grouped into cards. Plugins not listed get one generic
# "Settings" card. The "basic" (on/off) card and the actions/test card are
# always added by the page itself.
SECTIONS = {
    "smart_home": (
        Section("server", "house", L("Home Assistant", "Home Assistant", "Home Assistant"),
                L("В профиле Home Assistant откройте «Безопасность» и создайте долгосрочный токен.",
                  "Create a long-lived access token under Profile → Security in Home Assistant.",
                  "În Home Assistant, mergi la Profil → Securitate și creează un token de lungă durată."),
                ("url", "ha_token", "@home_connection")),
        Section("devices", "power", L("Устройства и сцены", "Devices and scenes", "Dispozitive și scene"),
                L("Выберите устройство или сцену. Для розеток и сцен нужно подтверждение на ПК.",
                  "Choose a device or scene. Switches and scenes require confirmation on this PC.",
                  "Alege un dispozitiv sau o scenă. Prizele și scenele cer confirmare pe acest PC."),
                ("@home_devices",)),
        Section("commands", "mic", L("Команды", "Commands", "Comenzi"),
                L("Скажите «Умный дом» и команду. Используйте имя, короткое имя или ID.",
                  "Say “Smart home” and a command. Use a name, short name or ID.",
                  "Spune „Acasă” și o comandă. Folosește numele, numele scurt sau ID-ul."),
                ("voice", "confirm_lights", "aliases"))),
    "streamer_helper": (
        Section("obs", "radio", L("OBS Studio", "OBS Studio", "OBS Studio"),
                L("В OBS откройте «Сервис» → «Настройки сервера WebSocket» и включите сервер.",
                  "In OBS open Tools → WebSocket Server Settings and enable the server.",
                  "În OBS deschide Instrumente → Setări server WebSocket și activează serverul."),
                ("obs_host", "obs_password", "mic_input", "@obs_panel")),
        Section("twitch", "message-square", L("Чат Twitch", "Twitch chat", "Chat Twitch"),
                L("Только чтение. Выберите один или несколько способов показа.",
                  "Read only. Choose any combination of outputs.",
                  "Doar citire. Poți combina opțiunile de mai jos."),
                ("twitch_channel", "@twitch_status", "chat_island", "chat_overlay", "read_chat", "@chat_preview")),
        Section("overlay", "monitor", L("Вид чата", "Chat appearance", "Aspectul chatului"),
                L("Настройте ленту для основного экрана.", "Adjust the feed on your main screen.",
                  "Reglează afișarea pe ecranul principal."),
                ("corner", "lines", "lifetime", "font_size", "opacity", "@overlay_preview")),
        Section("filters", "sliders-horizontal", L("Фильтры и голос", "Filters and voice", "Filtre și voce"),
                L("Фильтры действуют и на озвучку.", "Filters also apply to speech.", "Filtrele se aplică și citirii cu voce."),
                ("skip_commands", "skip_links", "@ignored_note", "ignored_users", "read_author", "speech_gap")),
        Section("keys", "keyboard", L("Горячие клавиши", "Shortcuts", "Taste rapide"),
                L("Для клипов запустите буфер повторов в OBS.", "Start the OBS replay buffer before saving clips.",
                  "Pornește bufferul de reluări în OBS înainte să salvezi clipuri."),
                ("clip_hotkey", "mic_hotkey")),
    ),
    "ask_documents": (
        Section("sources", "folder", L("Источники", "Sources", "Surse"),
                L("Где искать и какие файлы читать.", "Where to search and which files to read.",
                  "Unde se caută și ce fișiere se citesc."),
                ("folders", "subfolders", "formats")),
        Section("search_limits", "file-search-2", L("Поиск", "Search", "Căutare"),
                L("Ограничения одного запроса.", "Limits for a single query.", "Limitele unei căutări."),
                ("max_size", "max_files", "results", "hotkey")),
        Section("document_answer", "message-square", L("Ответ", "Answer", "Răspuns"),
                L("Выдержки из файлов и ответ по найденным источникам.", "File excerpts and an answer from the matching sources.",
                  "Fragmente din fișiere și răspuns pe baza surselor găsite."),
                ("ai_answer", "cloud", "show_paths", "speak")),
    ),
    "visual_avatar": (
        Section("look", "palette", L("Внешний вид", "Look", "Aspect"),
                L("Размер, прозрачность, свечение и цвет аватара.", "Size, transparency, glow and colour of the avatar.",
                  "Mărimea, transparența, strălucirea și culoarea avatarului."),
                ("size", "opacity", "glow", "color")),
        Section("motion", "audio-lines", L("Анимация", "Animation", "Animație"),
                L("Как аватар «дышит» сам по себе, даже в тишине.", "How the avatar “breathes” by itself, even in silence.",
                  "Cum „respiră” avatarul singur, chiar și în liniște."),
                ("speed", "intensity", "amplitude", "smoothness")),
        Section("reaction", "volume-2", L("Реакция", "Reaction", "Reacție"),
                L("Как аватар отвечает на звук выбранного источника.", "How the avatar answers the sound of the chosen source.",
                  "Cum răspunde avatarul la sunetul sursei alese."),
                ("react", "sensitivity", "reaction")),
        Section("states", "layers", L("Цвет состояний", "State colours", "Culorile stărilor"),
                L("Когда аватар временно меняет цвет на время события.", "When the avatar changes colour for an event.",
                  "Când avatarul își schimbă culoarea pe durata unui eveniment."),
                ("state_colors", "s_exec", "s_speak", "s_error", "s_mic_off", "s_quiet", "s_prefix")),
        Section("source", "mic", L("Источник анимации", "Animation source", "Sursa animației"),
                L("На какой звук реагирует аватар.", "Which sound the avatar reacts to.", "La ce sunet reacționează avatarul."),
                ("source", "apps")),
        Section("behaviour", "app-window", L("Поведение", "Behaviour", "Comportament"),
                L("Где стоит аватар и как ведёт себя у края экрана.", "Where the avatar stands and how it behaves at the screen edge.",
                  "Unde stă avatarul și cum se poartă la marginea ecranului."),
                ("@position_grid", "@monitor", "lock", "drag", "snap", "mini", "on_top", "hide_fullscreen")),
    ),
    "live_captions": (
        Section("sound", "headphones", L("Звук и язык", "Sound and language", "Sunet și limbă"),
                L("На каком языке говорят и что слушать.", "Which language is spoken and what to listen to.",
                  "Ce limbă se vorbește și ce ascult."),
                ("language", "quality", "@source", "browser_films", "film_model", "film_ahead", "film_wait", "@browser_extension")),
        Section("translate", "globe", L("Перевод", "Translation", "Traducere"),
                L("Законченные фразы переводятся на ваш язык прямо на этом ПК.",
                  "Finished phrases are translated into your language right on this PC.",
                  "Frazele terminate sunt traduse în limba ta chiar pe acest PC."),
                ("translate", "translate_to", "show_original", "@tr_status")),
        Section("look", "sliders-horizontal", L("Вид", "Look", "Aspect"),
                L("Размер текста, прозрачность плашки, сколько строк видно.", "Text size, bar transparency, how many lines show.",
                  "Mărimea textului, transparența benzii, câte rânduri se văd."),
                ("font_size", "opacity", "lines", "@position")),
        Section("key", "keyboard", L("Клавиша", "Key", "Tastă"),
                L("Показать и скрыть субтитры одним сочетанием.", "Show and hide the captions with one shortcut.",
                  "Arată și ascunde subtitrările cu o combinație."),
                ("hotkey",)),
    ),
    "clipboard_history": (
        Section("key", "keyboard", L("Клавиша", "Key", "Tastă"),
                L("По ней у курсора открывается окно истории.", "It opens the history window at the cursor.",
                  "Deschide fereastra istoricului lângă cursor."),
                ("hotkey",)),
        Section("storage", "history", L("Что и как долго помнить", "What and how long to remember", "Ce și cât timp rețin"),
                L("Закреплённые записи не стареют и не вытесняются новыми.", "Pinned items never age and are never pushed out.",
                  "Elementele fixate nu îmbătrânesc și nu sunt înlocuite."),
                ("keep", "max_age", "persist", "images", "@clip_now")),
        Section("exclude", "shield-check", L("Не запоминать", "Do not remember", "Nu reține"),
                L("Программы, копирования из которых не попадают в историю.", "Programs whose copies never enter the history.",
                  "Programe ale căror copieri nu intră în istoric."),
                ("@note", "exclude_apps", "ignore_secrets")),
        Section("ai", "sparkles", L("Нейросеть", "AI", "AI"),
                L("«Перевести», «Исправить ошибки» и «Кратко» у текстовой записи — правой кнопкой или кнопкой со звёздочкой.",
                  "“Translate”, “Fix mistakes” and “Shorten” for a text item — right click or the sparkle button.",
                  "„Tradu”, „Corectează” și „Pe scurt” pentru un text — clic dreapta sau butonul cu steluță."),
                ("@ai_status",)),
    ),
    "pc_control": (
        Section("connection", "link", L("Подключение", "Connection", "Conexiune"),
                L("Ваш личный бот в Telegram. Он отвечает только вам.", "Your personal Telegram bot. It answers only you.",
                  "Botul tău personal din Telegram. Răspunde doar ție."),
                ("token", "@status", "owner_id")),
        Section("menu", "layout-grid", L("Меню в Telegram", "Telegram menu", "Meniul în Telegram"),
                L("Ваши папки команд становятся кнопками.", "Your command folders become buttons.",
                  "Dosarele tale de comenzi devin butoane."),
                ("ui_mode", "screenshots", "phone_confirmations", "free_text", "ignore_unknown", "confirm_sensitive")),
        Section("replies", "message-square", L("Ответы", "Replies", "Răspunsuri"),
                L("Что бот пишет и что звучит на компьютере.", "What the bot writes and what plays on the PC.",
                  "Ce scrie botul și ce se aude pe PC."),
                ("notify", "voice_replies")),
    ),
    "notification_reader": (
        Section("what", "message-square", L("Что читать", "What to read", "Ce citesc"),
                L("Сколько говорить и что пропускать.", "How much to say and what to skip.", "Cât spun și ce sar."),
                ("read_mode", "max_length", "say_app", "skip_links", "skip_codes", "group", "translate")),
        Section("quiet", "moon", L("Когда молчать", "When to stay silent", "Când tac"),
                L("Тихие часы и случаи, когда читать вслух неуместно.", "Quiet hours and moments when reading aloud is out of place.",
                  "Ore de liniște și momente când citirea nu e potrivită."),
                ("quiet_enabled", "quiet_from", "quiet_to", "silent_fullscreen", "silent_calls", "silent_quiet_mode")),
        Section("voice", "mic", L("Голос и клавиша", "Voice and key", "Voce și tastă"),
                L("Как спросить и как остановить.", "How to ask and how to stop.", "Cum întrebi și cum oprești."),
                ("repeat_hotkey",)),
    ),
    "converter": (
        Section("keys", "keyboard", L("Клавиши", "Keys", "Taste"),
                L("Круг для выделенных файлов и снимок области экрана.", "The circle for selected files and a screen-area snapshot.",
                  "Cercul pentru fișiere selectate și captura unei zone."),
                ("hotkey", "region_hotkey")),
        Section("result", "folder", L("Результат", "Result", "Rezultat"),
                L("Куда класть готовые файлы и качество JPG.", "Where results go and JPG quality.", "Unde ajung rezultatele și calitatea JPG."),
                ("destination", "folder", "quality")),
        Section("sectors", "layers", L("Сектора круга", "Circle sectors", "Sectoarele cercului"),
                L("Что показывать в круге — лишнее можно убрать.", "What the circle shows — hide what you don't need.",
                  "Ce arată cercul — ascunde ce nu-ți trebuie."),
                CONVERTER_IMAGE_SECTORS + CONVERTER_AUDIO_SECTORS + CONVERTER_VIDEO_SECTORS,
                groups=((L("Картинки", "Images", "Imagini"), CONVERTER_IMAGE_SECTORS),
                        (L("Звук", "Audio", "Sunet"), CONVERTER_AUDIO_SECTORS),
                        (L("Видео", "Video", "Video"), CONVERTER_VIDEO_SECTORS))),
        Section("appearance", "palette", L("Оформление", "Appearance", "Aspect"),
                L("Как выглядит круг.", "How the circle looks.", "Cum arată cercul."), ("circle_theme",)),
    ),
    "status_island": (
        Section("look", "palette", L("Внешний вид", "Look", "Aspect"),
                L("Форма, место, размер и цвета островка.", "Shape, place, size and colours of the island.",
                  "Forma, locul, mărimea și culorile insulei."),
                ("style", "edge", "monitor", "offset", "size", "background", "opacity", "accent", "glow")),
        Section("behaviour", "mouse-pointer-click", L("Поведение", "Behaviour", "Comportament"),
                L("Что видно в покое, как открывается карточка и как он двигается.",
                  "What shows when idle, how the card opens and how it moves.",
                  "Ce se vede în repaus, cum se deschide cardul și cum se mișcă."),
                ("idle", "expand", "hover_delay", "animation", "fps", "hide_fullscreen", "second", "hotkey")),
        Section("priority", "layers", L("Что показывать и что важнее", "What to show and what matters more",
                                         "Ce să arate și ce e mai important"),
                L("Выключите лишнее — например, оставьте только Discord. При равном уровне будильник, потом Jarvis, "
                  "потом остальное.",
                  "Turn off what you do not need — e.g. keep only Discord. At the same level: an alarm, then Jarvis, "
                  "then the rest.",
                  "Oprește ce nu-ți trebuie — de exemplu lasă doar Discord. La același nivel: alarma, apoi Jarvis, "
                  "apoi restul."),
                ("p_jarvis", "p_discord", "p_games", "p_steam", "p_media", "p_timers", "p_notifications", "p_twitch", "p_volume", "p_tools", "p_breaks", "p_battery", "show_hearing", "show_reply", "paused_media", "media_clock")),
        Section("games", "gamepad-2", L("Игры", "Games", "Jocuri"),
                L("Иконка и название игры, сколько вы в ней — даже поверх игры в окне без рамки.",
                  "The game's icon and name, how long you have played — even over a borderless game.",
                  "Iconița și numele jocului, cât timp joci — chiar peste un joc în fereastră fără margini."),
                ("game_peek", "game_summary", "game_fullscreen", "my_games", "not_games")),
        Section("flash", "bell", L("Всплывающие события", "Pop-up events", "Evenimente scurte"),
                L("Уведомления и громкость появляются на несколько секунд.",
                  "Notifications and volume appear for a few seconds.",
                  "Notificările și volumul apar pentru câteva secunde."),
                ("notification_text", "notification_seconds", "flash_seconds")),
        Section("panel", "layout-grid", L("Панель управления", "Control centre", "Panou de control"),
                L("Откройте панель кнопкой с квадратами. Выберите до шести приложений. Повторы скрыты.",
                  "Use the grid button to open the panel. Choose up to six apps. Duplicates are hidden.",
                  "Deschide panoul cu butonul cu pătrățele. Alege până la șase aplicații. Dublurile sunt ascunse."),
                ("panel_stats", *(slot.key for slot in _ISLAND_SLOTS))),
        Section("quick", "zap", L("Быстрые действия", "Quick actions", "Acțiuni rapide"),
                L("Круглые кнопки внизу открытой карточки.", "Round buttons at the bottom of the open card.",
                  "Butoane rotunde jos în cardul deschis."),
                ("qa_mic", "qa_quiet", "qa_captions", "qa_screenshot", "qa_timer", "qa_clipboard", "qa_jarvis"),
                groups=((L("Кнопки", "Buttons", "Butoane"),
                         ("qa_mic", "qa_quiet", "qa_captions", "qa_screenshot", "qa_timer", "qa_clipboard", "qa_jarvis")),)),
    ),
    "breaks": (
        Section("reminders", "bell", L("Напоминания", "Reminders", "Mementouri"),
                L("Включите нужные и выберите, как часто.", "Turn on the ones you need and choose how often.",
                  "Pornește-le pe cele de care ai nevoie și alege cât de des."),
                ("eyes_on", "eyes_every", "stretch_on", "stretch_every", "water_on", "water_every")),
        Section("how", "volume-2", L("Как напоминать", "How to remind", "Cum amintesc"),
                L("Плашка в углу экрана — всегда; голос и питомец — по желанию.",
                  "A card in the screen corner — always; voice and pet — optional.",
                  "Un card în colțul ecranului — mereu; vocea și animăluțul — opțional."),
                ("voice", "pet")),
        Section("quiet", "moon", L("Не мешать", "Do not disturb", "Nu deranja"),
                L("Когда напоминание подождёт.", "When a reminder waits.", "Când mementoul așteaptă."),
                ("quiet_enabled", "quiet_from", "quiet_to", "silent_fullscreen", "silent_calls", "silent_quiet_mode",
                 "silent_windows_dnd")),
    ),
    "timers": (
        Section("signal", "bell-ring", L("Сигнал", "Signal", "Semnal"),
                L("Как сообщить, что время вышло.", "How to tell you that time is up.", "Cum îți spun că a expirat timpul."),
                ("sound", "ring_seconds", "speak", "popup", "snooze")),
    ),
    "smart_dictation": (
        Section("keys", "keyboard", L("Клавиша и режим", "Key and mode", "Tastă și mod"),
                L("Чем начинать диктовку и как её заканчивать.", "How to start and finish dictation.",
                  "Cum pornești și cum oprești dictarea."),
                ("trigger", "hotkey", "mode", "silence_pause")),
        Section("voice", "audio-lines", L("Голосом", "By voice", "Prin voce"),
                L("Начать диктовку фразой, без клавиши.", "Start dictation with a phrase, no key.",
                  "Pornește dictarea cu o frază, fără tastă."),
                ("voice_trigger", "voice_phrases")),
        Section("text", "type", L("Язык и текст", "Language and text", "Limbă și text"),
                L("На каком языке говорить и что делать со знаками.", "Which language you speak and what to do with marks.",
                  "În ce limbă vorbești și ce se face cu semnele."),
                ("language", "punctuation", "sound")),
        Section("ai", "sparkles", L("Нейросеть", "AI", "AI"),
                L("Исправит знаки и ошибки распознавания, не меняя смысл.", "Fixes marks and recognition mistakes without changing meaning.",
                  "Corectează semnele și greșelile fără să schimbe sensul."),
                ("ai_cleanup",)),
    ),
}

_ON_LEVELS = ("low", "normal", "high", "top")
# A setting is editable only while another setting has one of these values.
ENABLED_IF = {
    "streamer_helper": {
        **{key: ("chat_overlay", (True,)) for key in ("corner", "lines", "font_size", "opacity")},
        "read_author": ("read_chat", (True,)), "speech_gap": ("read_chat", (True,)),
    },
    "ask_documents": {"cloud": ("ai_answer", (True,))},
    "quick_circle": {"search_engine": ("show_search", (True,))},
    "meeting_notes": {"notes_language": ("ai_source", ("auto", "cloud", "local"))},
    "status_island": {"notification_text": ("p_notifications", _ON_LEVELS),
                      "notification_seconds": ("p_notifications", _ON_LEVELS),
                      "flash_seconds": ("p_volume", _ON_LEVELS), "paused_media": ("p_media", _ON_LEVELS),
                      "media_clock": ("p_media", _ON_LEVELS),
                      "hover_delay": ("expand", ("hover",)),
                      **{key: ("p_games", _ON_LEVELS) for key in ("game_peek", "game_summary", "game_fullscreen",
                                                                   "my_games", "not_games")}},
    "read_aloud": {"translate_to": ("translate", (True,))},
    "notification_reader": {"quiet_from": ("quiet_enabled", (True,)), "quiet_to": ("quiet_enabled", (True,))},
    "converter": {"folder": ("destination", ("folder",))},
    "live_captions": {"translate_to": ("translate", (True,)), "show_original": ("translate", (True,))},
    "visual_avatar": dict({"sensitivity": ("react", (True,)), "reaction": ("react", (True,)),
                           "apps": ("source", ("apps",)), "drag": ("lock", (False,))},
                          **{f"s_{state}": ("state_colors", (True,)) for state in ("exec", "speak", "error", "mic_off", "quiet", "prefix")}),
    "timers": {"ring_seconds": ("sound", (True,))},
    "desktop_pet": {"sit_windows": ("layer", ("top",))},
    "smart_dictation": {
        "hotkey": ("trigger", ("hotkey",)),
        "silence_pause": ("mode", ("toggle",)),
        "voice_phrases": ("voice_trigger", (True,)),
    },
}

# The on/off card goes last for these plugins (as in Luxify) and can hold
# extra settings.
SECTIONS["desktop_pet"] = (
    Section("pet", "user-round", L("Питомец", "Pet", "Animăluț"),
            L("Кто живёт на экране: у каждого свой характер, наряды и анимации.",
              "Who lives on the screen: each one has its own character, outfits and animations.",
              "Cine trăiește pe ecran: fiecare are caracterul, hainele și animațiile lui."),
            ("@characters", "@colors", "character", "color")),
    Section("place", "maximize-2", L("Размер и место", "Size and place", "Mărime și loc"),
            L("Насколько крупно рисовать питомца и где его показывать.", "How big to draw the pet and where to show it.",
              "Cât de mare e desenat animăluțul și unde apare."),
            ("size", "layer")),
    Section("behaviour", "sliders-horizontal", L("Поведение", "Behaviour", "Comportament"),
            L("Как питомец ведёт себя, пока вы работаете.", "How the pet behaves while you work.",
              "Cum se poartă animăluțul cât lucrezi."),
            ("activity", "anim_speed", "smooth", "wander", "leave", "sit_windows", "pranks", "react", "dance", "seasonal",
             "hide_fullscreen", "sleep_after")),
    Section("anims", "play", L("Анимации", "Animations", "Animații"),
            L("У каждого свой набор. Любую можно выключить; «Показать» проигрывает её справа, а кнопка с экраном — "
              "у настоящего питомца.",
              "Each one has its own set. Any can be turned off; “Show” plays it on the right, the screen button — on "
              "the real pet.",
              "Fiecare are setul lui. Oricare se poate opri; „Arată” o joacă în dreapta, butonul cu ecran — la "
              "animăluțul adevărat."),
            ("@anims", "off_anims")),
)

BASIC_LAST = {"pc_control", "visual_avatar"}
BASIC_KEYS = {"pc_control": ("autostart",), "live_captions": ("show_on_start",), "visual_avatar": ("autostart", "fps")}

# Information shown in the basic card.
BASIC_NOTE = {
    "clipboard_history": L("Пароли из менеджеров паролей (KeePass, Bitwarden, 1Password и другие) и всё, что программы помечают "
                           "«не для истории», не запоминается. Временные вставки самого Jarvis — тоже. История хранится только "
                           "на этом компьютере, зашифрованной.",
                           "Passwords from password managers (KeePass, Bitwarden, 1Password and others) and anything programs "
                           "mark “not for history” are never remembered. Jarvis's own temporary pastes neither. The history "
                           "stays only on this PC, encrypted.",
                           "Parolele din managerele de parole (KeePass, Bitwarden, 1Password și altele) și tot ce programele "
                           "marchează „nu pentru istoric” nu se rețin. Nici lipirile temporare ale lui Jarvis. Istoricul rămâne "
                           "doar pe acest PC, criptat."),
    "notification_reader": L("Уведомления — ваша переписка. Jarvis держит в памяти только последние 20, ничего не пишет на диск "
                             "и в журналы. Перевод делается на этом ПК — текст уведомлений никуда не уходит. Пока компьютер "
                             "заблокирован, ничего не читается.",
                             "Notifications are your messages. Jarvis keeps only the last 20 in memory and writes nothing to disk "
                             "or logs. Translation happens on this PC — notification text goes nowhere. Nothing is read while "
                             "the PC is locked.",
                             "Notificările sunt mesajele tale. Jarvis păstrează doar ultimele 20 în memorie și nu scrie nimic pe "
                             "disc sau în jurnale. Traducerea se face pe acest PC — textul notificărilor nu pleacă nicăieri. Cât "
                             "PC-ul e blocat, nu se citește nimic."),
    "status_island": L("Наведите мышь на островок — откроется карточка с кнопками. Щелчок по плашке — главное действие "
                       "(пауза музыки, «Сделал» для перерыва, стоп будильника), правый щелчок — закрыть, двойной — открыть "
                       "Jarvis. Ctrl+Alt+J — открыть и закрепить. Названия песен и уведомления не сохраняются никуда.",
                       "Hover the island — a card with buttons opens. A click on the pill does the main thing (pause the "
                       "music, “Done” for a break, stop an alarm), a right click closes, a double click opens Jarvis. "
                       "Ctrl+Alt+J opens and pins it. Song titles and notifications are never saved anywhere.",
                       "Treci cu mouse-ul peste insulă — se deschide un card cu butoane. Un clic pe bandă face acțiunea "
                       "principală (pauză la muzică, „Gata” pentru pauză, oprește alarma), clic dreapta închide, dublu clic "
                       "deschide Jarvis. Ctrl+Alt+J o deschide și o fixează. Titlurile pieselor și notificările nu se salvează "
                       "nicăieri."),
    "meeting_notes": L("Нажмите Ctrl+Alt+N или скажите «начни конспект» — появится плашка «● REC» с паузой и стопом. "
                       "Расшифровка идёт во время записи, после «Стоп» конспект сохраняется в Markdown и открывается. "
                       "Звук не покидает этот ПК; запись удаляется, если не включено «Сохранять аудиозапись». "
                       "Записывайте других людей только с их согласия.",
                       "Press Ctrl+Alt+N or say “start notes” — a «● REC» pill appears with pause and stop. "
                       "Transcription runs while recording; after Stop the notes are saved as Markdown and opened. "
                       "The sound never leaves this PC; the recording is deleted unless “Keep the audio” is on. "
                       "Record other people only with their consent.",
                       "Apasă Ctrl+Alt+N sau spune „începe rezumatul” — apare banda „● REC” cu pauză și stop. "
                       "Transcrierea merge în timpul înregistrării; după Stop rezumatul se salvează în Markdown și se "
                       "deschide. Sunetul nu pleacă de pe acest PC; înregistrarea se șterge dacă nu e pornit „Păstrează "
                       "înregistrarea audio”. Înregistrează alți oameni doar cu acordul lor."),
    "quick_circle": L("Нажмите клавишу — у курсора откроется круг. Выбор: мышью, стрелками и Enter или цифрами 1–9; "
                      "Esc или щелчок в центре закрывает. Действия окна относятся к окну, которое было активным; "
                      "«Закрыть окно» работает как крестик — программа может спросить о сохранении.",
                      "Press the key — the circle opens at the cursor. Choose with the mouse, the arrows and Enter, or "
                      "the digits 1–9; Esc or a click in the centre closes it. Window actions apply to the window that "
                      "was active; «Close window» works like its ✕ — the program may ask to save.",
                      "Apasă tasta — cercul se deschide lângă cursor. Alegi cu mouse-ul, cu săgețile și Enter sau cu "
                      "cifrele 1–9; Esc sau un clic în centru îl închide. Acțiunile pentru fereastră se aplică "
                      "ferestrei care era activă; „Închide fereastra” e ca ✕ — programul poate întreba de salvare."),
    "text_helper": L("Выделите текст в любой программе и нажмите клавишу: у курсора появятся действия (1–5) и поле для "
                     "своей команды. Ctrl+Enter заменяет выделенное результатом; перед вставкой Jarvis проверяет, что "
                     "окно то же. Перевод делается на этом ПК. Остальные действия — облачным ИИ (текст уходит только "
                     "вашему провайдеру) или локальной моделью (никуда не уходит).",
                     "Select text in any program and press the key: the actions (1–5) and a field for your own request "
                     "appear at the cursor. Ctrl+Enter replaces the selection with the result; Jarvis checks first that "
                     "it is still the same window. Translation happens on this PC. The other actions use the cloud AI "
                     "(the text goes only to your provider) or the local model (it goes nowhere).",
                     "Selectează text în orice program și apasă tasta: lângă cursor apar acțiunile (1–5) și un câmp "
                     "pentru cererea ta. Ctrl+Enter înlocuiește selecția cu rezultatul; Jarvis verifică întâi că e "
                     "aceeași fereastră. Traducerea se face pe acest PC. Celelalte acțiuni folosesc AI-ul din cloud "
                     "(textul merge doar la furnizorul tău) sau modelul local (nu pleacă nicăieri)."),
    "converter": L("Картинки — силами Pillow, звук и видео — встроенным FFmpeg (PyAV). Ничего докачивать не нужно; "
                   "OGG сохраняется с кодеком Opus.",
                   "Images via Pillow, audio and video via the built-in FFmpeg (PyAV). Nothing to download; "
                   "OGG is saved with the Opus codec.",
                   "Imaginile prin Pillow, sunetul și video prin FFmpeg inclus (PyAV). Nu trebuie descărcat nimic; "
                   "OGG se salvează cu codecul Opus."),
}

BASIC_NOTE["desktop_pet"] = L(
    "Перетащите питомца мышью, щёлкните — сделает сальто, потрясите — закружится голова; правая кнопка — спрятать. "
    "Он видит только где окна и значок Корзины, а музыку «слышит» по громкости — ничего не записывается и не "
    "отправляется.",
    "Drag the pet with the mouse, click it for a somersault, shake it and it gets dizzy; the right button hides it. "
    "It only sees where the windows and the Recycle Bin icon are, and “hears” music by its loudness — nothing is "
    "recorded or sent.",
    "Trage animăluțul cu mouse-ul, un clic — face o tumbă, îl scuturi — amețește; clic dreapta — îl ascunzi. "
    "Vede doar unde sunt ferestrele și iconița Coșului, iar muzica o „aude” după volum — nu se înregistrează și nu "
    "se trimite nimic.")

BASIC_ACTIONS = {"notification_reader": ("test",)}
# Short names in the right-hand navigation (the card keeps its full title).
NAV_TITLES = {
    ("status_island", "priority"): L("Приоритеты", "Priorities", "Priorități"),
    ("status_island", "flash"): L("События", "Pop-up events", "Evenimente"),
    ("clipboard_history", "storage"): L("Хранение", "Storage", "Stocare"),
    ("clipboard_history", "exclude"): L("Исключения", "Exclusions", "Excepții"),
}
# Several actions in ONE basic-card row: plugin -> (title, hint, action ids).
BASIC_ACTION_ROWS = {
    "breaks": (L("Попробовать сейчас", "Try it now", "Încearcă acum"),
               L("Покажу напоминание — на счёт и статистику это не влияет.",
                 "Shows a reminder — it does not affect the count or the statistics.",
                 "Arăt un memento — nu afectează numărătoarea sau statistica."),
               ("try_eyes", "try_stretch", "try_water")),
}
# Several settings in ONE row: lead key -> other keys shown before its control.
ROW_GROUPS = {
    "visual_avatar": dict({"color": ("color_mode",)},
                          **{f"s_{state}": (f"c_{state}",) for state in ("exec", "speak", "error", "mic_off", "quiet", "prefix")}),
    "breaks": {"eyes_on": ("eyes_every",), "stretch_on": ("stretch_every",), "water_on": ("water_every",),
               "quiet_enabled": ("quiet_from", "quiet_to")},
}
# Info boxes at the end of a section card.
SECTION_NOTES = {
    ("live_captions", "sound"): L("Звук распознаётся на этом компьютере и никуда не отправляется и не сохраняется. Голос самого "
                                  "Jarvis в субтитры не попадает.",
                                  "Sound is recognised on this PC and is never sent or saved. Jarvis's own voice never "
                                  "gets into the captions.",
                                  "Sunetul e recunoscut pe acest PC și nu e trimis sau salvat nicăieri. Vocea lui Jarvis "
                                  "nu ajunge în subtitrări."),
    ("live_captions", "translate"): L("И распознавание, и перевод работают на этом ПК, без интернета — ни звук, ни текст "
                                      "никуда не уходят.",
                                      "Both recognition and translation run on this PC, offline — neither sound nor text goes "
                                      "anywhere.",
                                      "Și recunoașterea, și traducerea merg pe acest PC, fără internet — nici sunetul, nici "
                                      "textul nu pleacă nicăieri."),
    ("clipboard_history", "exclude"): L("Менеджеры паролей обычно сами помечают пароль «не для истории» — такие копирования не "
                                        "запоминаются ни из какой программы. Список ниже — на всякий случай.",
                                        "Password managers usually mark a password “not for history” themselves — such copies are "
                                        "never remembered from any program. The list below is just in case.",
                                        "Managerele de parole marchează de obicei parola „nu pentru istoric” — asemenea copieri nu "
                                        "se rețin din niciun program. Lista de mai jos e pentru siguranță."),
    ("breaks", "reminders"): L("Отошли дольше чем на 5 минут, заблокировали или усыпили компьютер — это тоже перерыв: счёт начнётся заново.",
                               "Away for more than 5 minutes, locked or put the PC to sleep — that is a break too: counting starts over.",
                               "Ai lipsit peste 5 minute, ai blocat sau ai adormit PC-ul — e tot o pauză: numărătoarea începe din nou."),
    ("breaks", "how"): L("Если включён «Островок», напоминание появится и на нём. Щелчок по строке на островке — «Сделал».",
                         "If “Status island” is on, the reminder also appears there. Clicking its line means “Done”.",
                         "Dacă „Insula de stare” e pornită, mementoul apare și acolo. Un clic pe rând înseamnă „Gata”."),
    ("breaks", "quiet"): L("Отложенное напоминание придёт одно — через полминуты после того, как закончится игра, звонок или презентация.",
                           "A delayed reminder comes once — half a minute after the game, call or presentation ends.",
                           "Mementoul amânat vine o singură dată — la jumătate de minut după ce se termină jocul, apelul sau prezentarea."),
}
BASIC_KEYS["notification_reader"] = ("read_now",)
# Settings edited by a custom card instead of a form row.
HIDDEN_SETTINGS = {"notification_reader": ("app_rules",), "live_captions": ("source",), "visual_avatar": ("position", "monitor"),
                   "desktop_pet": ("character", "color", "off_anims", "spot")}
# Choices drawn as segmented buttons even with more than three options.
SEGMENTED = {("desktop_pet", "size"), ("desktop_pet", "sleep_after"), ("desktop_pet", "layer")}
VOICE_HELP = {
    "notification_reader": L("Скажите: «что пришло» — пропущенные уведомления; «прочитай последнее сообщение»; "
                             "«не читай уведомления» / «читай уведомления»; «не беспокой» — помолчать час. "
                             "Пока уведомление звучит, его остановит слово «стоп».",
                             "Say: “what came in” — missed notifications; “read the last message”; "
                             "“don't read notifications” / “read notifications”; “do not disturb” — silence for an hour. "
                             "While a notification plays, “stop” ends it.",
                             "Spune: „ce a venit” — notificările ratate; „citește ultimul mesaj”; "
                             "„nu citi notificările” / „citește notificările”; „nu deranja” — liniște o oră. "
                             "Cât timp se citește, „stop” o oprește."),
}

BASIC_TEXT = {
    "smart_home": (
        L("Умный дом", "Smart home", "Casă inteligentă"),
        L("Управляйте светом, розетками и сценами в локальной сети.",
          "Control lights, plugs and scenes on your local network.",
          "Controlează luminile, prizele și scenele din rețeaua locală.")),
    "streamer_helper": (
        L("Помощник стримера", "Streamer helper", "Asistent pentru streameri"),
        L("Управляйте OBS и читайте чат Twitch вместе или по отдельности.",
          "Use OBS controls and Twitch chat together or separately.",
          "Poți folosi OBS și chatul Twitch împreună sau separat.")),
    "visual_avatar": (L("Включить аватар", "Turn the avatar on", "Pornește avatarul"),
                      L("Шар поверх всех окон. Голосом: «покажи аватар» / «скрой аватар».",
                        "An orb above all windows. By voice: “show the avatar” / “hide the avatar”.",
                        "O sferă deasupra ferestrelor. Cu vocea: „arată avatarul” / „ascunde avatarul”.")),
    "desktop_pet": (L("Питомец", "Pet", "Animăluț"),
                    L("Живёт в прозрачном окне над рабочим столом: щелчок рядом с ним попадает в окно под ним. "
                      "Голосом: «покажи питомца» / «спрячь питомца».",
                      "Lives in a see-through window above the desktop: a click next to it reaches the window below. "
                      "By voice: “show the pet” / “hide the pet”.",
                      "Trăiește într-o fereastră transparentă peste desktop: un clic lângă el ajunge la fereastra de "
                      "dedesubt. Cu vocea: „arată animăluțul” / „ascunde animăluțul”.")),
    "live_captions": (L("Субтитры", "Captions", "Subtitrări"),
                      L("Показать или скрыть плашку с текстом поверх всех окон.", "Show or hide the text bar above all windows.",
                        "Arată sau ascunde banda cu text deasupra ferestrelor.")),
    "clipboard_history": (L("История буфера обмена", "Clipboard history", "Istoric clipboard"),
                          L("Запоминает, что вы копируете, и открывает историю у курсора по клавише.",
                            "Remembers what you copy and opens the history at the cursor with a key.",
                            "Ține minte ce copiezi și deschide istoricul lângă cursor cu o tastă.")),
    "breaks": (L("Перерывы", "Breaks", "Pauze"),
               L("Напоминает дать глазам отдых, размяться и выпить воды.", "Reminds you to rest your eyes, stretch and drink water.",
                 "Îți amintește să-ți odihnești ochii, să te întinzi și să bei apă.")),
    "notification_reader": (L("Плагин", "Plugin", "Plugin"),
                            L("Новые уведомления Windows читаются вслух.", "New Windows notifications are read aloud.",
                              "Notificările Windows noi sunt citite cu voce.")),
    "converter": (L("Конвертер", "Converter", "Convertor"),
                  L("Выделите файлы в Проводнике или на рабочем столе (или скопируйте картинку) и нажмите клавишу.",
                    "Select files in Explorer or on the desktop (or copy a picture) and press the key.",
                    "Selectează fișiere în Explorer sau pe desktop (sau copiază o imagine) și apasă tasta.")),
    "timers": (L("Таймеры и будильники голосом", "Voice timers and alarms", "Cronometre și alarme vocale"),
               L("Скажите «Джарвис, поставь таймер на 10 минут», «напомни через 20 минут выключить плиту» или «разбуди в 7:30».",
                 "Say “Jarvis, set a timer for 10 minutes”, “remind me in 20 minutes to call mom” or “wake me up at 7:30”.",
                 "Spune „Jarvis, pune un cronometru de 10 minute”, „amintește-mi în 20 de minute” sau „trezește-mă la 7:30”.")),
    "pc_control": (L("Включить PC Control", "Enable PC Control", "Activează PC Control"),
                   L("Бот принимает команды, пока Jarvis запущен.", "The bot accepts commands while Jarvis runs.",
                     "Botul primește comenzi cât timp Jarvis rulează.")),
    "smart_dictation": (L("Диктовка в любое поле", "Dictation into any field", "Dictare în orice câmp"),
                        L("Нажмите клавишу, говорите — текст появится там, где стоит курсор.",
                          "Press the key, speak — the text appears where the cursor is.",
                          "Apasă tasta, vorbește — textul apare unde este cursorul.")),
}


def sections_for(plugin: Plugin) -> tuple:
    if plugin.id in SECTIONS:
        return SECTIONS[plugin.id]
    if not plugin.settings:
        return ()
    return (Section("settings", "sliders-horizontal", L("Настройки", "Settings", "Setări"),
                    L("Параметры модуля.", "Module options.", "Opțiunile modulului."),
                    tuple(setting.key for setting in plugin.settings)),)


def how_it_works(plugin: Plugin, settings: dict, language: str) -> tuple[str, str]:
    """(key chip or "", explanation) for the right-hand "How it works" box."""
    if plugin.id == "smart_home":
        from luxai.smart_home import words
        return "", words("help", language)
    if plugin.id == "streamer_helper":
        return "", text(L("«OBS, покажи сцены», «OBS, сцена Игра», «OBS, начни запись», «OBS, выключи микрофон» или "
                          "«OBS, сохрани клип». Начало и завершение эфира требуют подтверждения.",
                          "Say “OBS, list scenes”, “OBS, scene Game”, “OBS, start recording”, “OBS, mute mic” or "
                          "“OBS, save clip”. Jarvis asks before starting or ending a stream.",
                          "Spune „OBS, arată scenele”, „OBS, scena Joc”, „OBS, pornește înregistrarea”, "
                          "„OBS, oprește microfonul” sau „OBS, salvează clipul”. Jarvis cere confirmare pentru pornirea și oprirea transmisiei."), language)
    if plugin.id == "ask_documents":
        chip = "+".join(part.capitalize() for part in str(settings.get("hotkey") or "").split("+"))
        body = L("Скажите «Найди в документах договор аренды» или введите вопрос в чате.",
                 'Say “Search my documents for the lease” or type the question in chat.',
                 "Spune „Caută în documente contractul de chirie” sau scrie întrebarea în chat.")
        return chip, text(body, language)
    if plugin.id == "smart_dictation":
        if settings.get("trigger") == "hotkey":
            chip = "+".join(part.capitalize() for part in str(settings.get("hotkey") or "").split("+")) or "—"
        else:
            chip = text(L("Правый Ctrl ×2", "Right Ctrl ×2", "Ctrl dreapta ×2"), language)
        if settings.get("mode", "hold") == "hold":
            body = L("Удерживайте клавишу и говорите — отпустили, и текст вставится там, где стоит курсор.",
                     "Hold the key and speak — release it and the text is inserted where the cursor is.",
                     "Ține tasta și vorbește — dai drumul și textul apare unde e cursorul.")
        else:
            seconds = settings.get("silence_pause", 2)
            body = L(f"Нажмите, говорите и нажмите ещё раз — или помолчите {seconds} с. Текст вставится там, где стоит курсор.",
                     f"Press, speak and press again — or stay silent for {seconds} s. The text is inserted at the cursor.",
                     f"Apasă, vorbește și apasă din nou — sau taci {seconds} s. Textul apare unde e cursorul.")
        return chip, text(body, language)
    if plugin.id == "pc_control":
        return "", text(plugin.description, language)
    if plugin.id == "live_captions":
        chip = "+".join(part.capitalize() for part in str(settings.get("hotkey") or "").split("+") if part)
        return chip, text(L("Субтитры — текст того, что звучит на компьютере. Покажите их кнопкой, клавишей или фразой "
                            "«покажи субтитры» («включи субтитры»); спрячьте «×» на плашке или фразой «скрой субтитры». "
                            "Ручка слева — перетащить.",
                            "Captions are the text of what plays on the PC. Show them with the button, the key or by saying "
                            "“show captions”; hide them with “×” on the bar or “hide captions”. Drag the handle on the left.",
                            "Subtitrările sunt textul a ce se aude pe PC. Arată-le cu butonul, tasta sau spunând „arată "
                            "subtitrările”; ascunde-le cu „×” pe bandă sau „ascunde subtitrările”. Trage de mânerul din stânga."),
                          language)
    if plugin.id == "clipboard_history":
        chip = "+".join(part.capitalize() for part in str(settings.get("hotkey") or "").split("+") if part)
        key = chip or text(L("клавиша", "the key", "tasta"), language)
        return chip, text(L(f"Копируйте как обычно. {key} — у курсора история: Enter вставит выбранное, Shift+Enter — "
                            "без форматирования. Голосом: «вставь предыдущее».",
                            f"Copy as usual. {key} — the history at the cursor: Enter pastes the chosen item, Shift+Enter — "
                            "without formatting. By voice: “paste the previous one”.",
                            f"Copiază ca de obicei. {key} — istoricul lângă cursor: Enter lipește elementul ales, "
                            "Shift+Enter — fără formatare. Cu vocea: „lipește precedentul”."), language)
    if plugin.id == "breaks":
        return "", text(L("Считается только настоящая работа: пока вы что-то нажимаете и двигаете мышью. Пора — в углу экрана "
                          "появится плашка: «Сделал», «Отложить» или «Пропустить». В играх и звонках напоминания ждут.",
                          "Only real work counts: while you type and move the mouse. When it is time, a card appears in the "
                          "screen corner: “Done”, “Later” or “Skip”. During games and calls reminders wait.",
                          "Se numără doar lucrul real: cât apeși taste și miști mouse-ul. Când e timpul, apare un card în colț: "
                          "„Gata”, „Mai târziu” sau „Sar”. În jocuri și apeluri mementourile așteaptă."), language)
    if plugin.id == "notification_reader":
        return "", text(L("Новые уведомления Windows Jarvis читает вслух. Текст хранится только в памяти и никуда не уходит. "
                          "Спросите «что пришло» — прочитает пропущенное.",
                          "Jarvis reads new Windows notifications aloud. The text stays only in memory and goes nowhere. "
                          "Ask “what came in” to hear missed ones.",
                          "Jarvis citește cu voce notificările Windows noi. Textul rămâne doar în memorie. "
                          "Întreabă „ce a venit” ca să auzi ce ai ratat."), language)
    if plugin.id == "converter":
        chip = "+".join(part.capitalize() for part in str(settings.get("hotkey") or "").split("+"))
        return chip, text(L("Выделите файлы в Проводнике или на рабочем столе (или скопируйте картинку) и нажмите клавишу — "
                            "у курсора появится круг. Выберите действие мышью, стрелками или цифрой. Результат ляжет рядом "
                            "с файлом, исходник не меняется.",
                            "Select files in Explorer or on the desktop (or copy a picture) and press the key — a circle "
                            "appears at the cursor. Pick an action with the mouse, arrows or a digit. The result is saved "
                            "next to the file; the original is untouched.",
                            "Selectează fișiere în Explorer sau pe desktop (sau copiază o imagine) și apasă tasta — lângă "
                            "cursor apare un cerc. Alege acțiunea cu mouse-ul, săgețile sau o cifră. Rezultatul apare lângă "
                            "fișier, originalul rămâne neschimbat."), language)
    keys = [setting for setting in plugin.settings if setting.kind == "hotkey" and settings.get(setting.key)]
    chip = "+".join(part.capitalize() for part in settings[keys[0].key].split("+")) if keys else ""
    return chip, text(plugin.description, language)
assert len(PLUGIN_BY_ID) == len(PLUGINS) == 21
assert all(plugin.category in CATEGORY_IDS for plugin in PLUGINS)

UI = {
    "page_title": L("Расширения", "Extensions", "Extensii"),
    "plugins": L("Плагины", "Plugins", "Pluginuri"),
    "connections": L("Подключения", "Connections", "Conexiuni"),
    "tiles": L("Плитки", "Tiles", "Plăci"),
    "list": L("Список", "List", "Listă"),
    "search": L("Поиск расширений…", "Search extensions…", "Caută extensii…"),
    "topics": L("Темы", "Topics", "Teme"),
    "only_enabled": L("Только включённые", "Only enabled", "Doar activate"),
    "enabled_count": L("Включено: {n} из {total}", "Enabled: {n} of {total}", "Activate: {n} din {total}"),
    "configure": L("Настроить", "Configure", "Configurează"),
    "on": L("Включён", "On", "Activat"),
    "off": L("Выключен", "Off", "Dezactivat"),
    "soon": L("Скоро", "Soon", "În curând"),
    "soon_status": L("В разработке", "In development", "În dezvoltare"),
    "soon_hint": L("Этот модуль ещё в разработке. Настройки уже сохраняются и применятся, когда он выйдет.",
                   "This module is still in development. Settings are saved and will apply once it ships.",
                   "Acest modul este încă în dezvoltare. Setările se salvează și se vor aplica la lansare."),
    "nothing": L("Ничего не найдено.", "Nothing found.", "Nu s-a găsit nimic."),
    "save": L("Сохранить", "Save", "Salvează"),
    "cancel": L("Отмена", "Cancel", "Anulează"),
    "reset": L("По умолчанию", "Defaults", "Implicite"),
    "browse": L("Обзор…", "Browse…", "Răsfoiește…"),
    "settings_of": L("Настройки: {name}", "Settings: {name}", "Setări: {name}"),
    "hotkey_error": L("Ошибка клавиши", "Shortcut error", "Eroare de combinație"),
    "connections_intro": L("Внешние сервисы, которые используют расширения. Секреты хранятся в защищённом хранилище Windows.",
                           "External services used by extensions. Secrets are kept in Windows protected storage.",
                           "Servicii externe folosite de extensii. Secretele se păstrează în stocarea protejată Windows."),
    "used_by": L("Используется: {names}", "Used by: {names}", "Folosit de: {names}"),
    "connected": L("Настроено", "Configured", "Configurat"),
    "not_connected": L("Не настроено", "Not configured", "Neconfigurat"),
}

CONNECTIONS = (
    ("telegram", "send", L("Telegram-бот", "Telegram bot", "Bot Telegram"), ("pc_control",), "owner_id"),
    ("home_assistant", "house", L("Home Assistant", "Home Assistant", "Home Assistant"), ("smart_home",), "url"),
    ("obs", "radio", L("OBS WebSocket", "OBS WebSocket", "OBS WebSocket"), ("streamer_helper",), "obs_host"),
    ("twitch", "message-square", L("Twitch", "Twitch", "Twitch"), ("streamer_helper",), "twitch_channel"),
)


def ui(key: str, language: str, **values) -> str:
    template = text(UI[key], language)
    return template.format(**values) if values else template


# --- state -----------------------------------------------------------------

def stored_settings(plugin: Plugin):
    """Settings kept in config.json; "secret" ones live in DPAPI storage."""
    return [setting for setting in plugin.settings if setting.kind != "secret"]


def default_settings(plugin: Plugin) -> dict:
    return {setting.key: copy.deepcopy(setting.default) for setting in stored_settings(plugin)}


def _validate_tags(setting: Setting, value):
    if not isinstance(value, str):
        raise ValueError("text expected")
    names = []
    for name in value.replace(",", "\n").splitlines():
        name = " ".join(name.split())[:60]
        if name and "\x00" not in name and name.casefold() not in {item.casefold() for item in names}:
            names.append(name)
    value = "\n".join(names)
    if len(value) > setting.max_length:
        raise ValueError("too long")
    return value


def validate_value(setting: Setting, value):
    """Return a safe value for ``setting`` or raise ValueError."""
    kind = setting.kind
    if kind == "bool":
        if isinstance(value, bool):
            return value
        raise ValueError("bool expected")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("number expected")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("finite number expected")  # «Infinity» in config.json crashed the page (0.4.3x)
        number = int(value)
        if not setting.minimum <= number <= setting.maximum:
            raise ValueError("out of range")
        return number
    if kind == "choice":
        allowed = {option for option, _ in setting.options}
        if not isinstance(value, str) or value not in allowed:  # a list here crashed the page (0.4.3x)
            raise ValueError("unknown option")
        return value
    if kind == "hotkey":
        from luxai.command_triggers import normalize_hotkey
        return normalize_hotkey(value) if value else ""
    if kind == "secret":
        value = str(value or "").strip()
        minimum = 32 if setting.key == "obs_password" else 33
        if len(value) > setting.max_length or any(ord(char) < minimum for char in value):
            raise ValueError("invalid secret")
        return value
    if kind == "color":
        value = str(value or "").strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("colour expected")
        return value.lower()
    if kind == "tags":
        return _validate_tags(setting, value)
    if kind in ("text", "multiline", "folder", "folder_list"):
        if not isinstance(value, str):
            raise ValueError("text expected")
        value = value.replace("\r\n", "\n")
        if kind not in {"multiline", "folder_list"}:
            value = value.replace("\n", " ").strip()
        elif kind == "folder_list":
            folders = tuple(dict.fromkeys(line.strip() for line in value.splitlines() if line.strip()))
            if len(folders) > 8:
                raise ValueError("Choose up to eight search folders.")
            value = "\n".join(folders)
        if len(value) > setting.max_length:
            raise ValueError("too long")
        if "\x00" in value:
            raise ValueError("invalid character")
        if setting.pattern and value and not re.fullmatch(setting.pattern, value):
            raise ValueError({"ru": "неверный формат", "en": "invalid format", "ro": "format invalid"}["ru"])
        return value
    raise ValueError("unknown kind")


def normalize_state(raw) -> dict:
    """Merge a stored ``extensions`` value with defaults, dropping bad data."""
    raw = raw if isinstance(raw, dict) else {}
    state = {}
    for plugin in PLUGINS:
        entry = raw.get(plugin.id)
        entry = entry if isinstance(entry, dict) else {}
        settings = default_settings(plugin)
        stored = entry.get("settings")
        if isinstance(stored, dict):
            for setting in stored_settings(plugin):
                if setting.key in stored:
                    try:
                        settings[setting.key] = validate_value(setting, stored[setting.key])
                    except ValueError:
                        pass
        enabled = entry.get("enabled") is True and plugin.ready
        state[plugin.id] = {"enabled": enabled, "settings": settings}
    _move_clashing_defaults(state)
    return state


# The island and quick inserts both used Ctrl+Alt+I before 0.4.4l.
# Move the old island binding only when the new shortcut is available.
MOVED_DEFAULTS = (("status_island", "hotkey", "ctrl+alt+i", "ctrl+alt+j"),)


def active_hotkeys(state: dict) -> list[tuple[str, str, str]]:
    """(plugin id, setting key, shortcut) of every shortcut Jarvis really registers: the plugin is ready and on,
    and the setting is in use — dictation's shortcut only when it is started by a shortcut (``ENABLED_IF``).
    One list for the runtime, the conflict check and the migration (audit 8 re-check #15)."""
    found = []
    for plugin in PLUGINS:
        entry = state.get(plugin.id, {})
        if not plugin.ready or not entry.get("enabled"):
            continue
        settings = entry.get("settings", {})
        conditions = ENABLED_IF.get(plugin.id, {})
        for setting in plugin.settings:
            value = settings.get(setting.key)
            if setting.kind != "hotkey" or not isinstance(value, str) or not value:
                continue
            condition = conditions.get(setting.key)
            if condition is not None and settings.get(condition[0]) not in condition[1]:
                continue
            found.append((plugin.id, setting.key, value))
    return found


def _move_clashing_defaults(state: dict):
    for plugin_id, key, old, new in MOVED_DEFAULTS:
        settings = state.get(plugin_id, {}).get("settings", {})
        if settings.get(key) != old:
            continue
        # audit 8 #15: only shortcuts that are really registered (the same list as the runtime uses)
        used = {value for other_id, other_key, value in active_hotkeys(state) if (other_id, other_key) != (plugin_id, key)}
        if old in used and new not in used:
            settings[key] = new


def enabled_count(state: dict) -> int:
    return sum(1 for plugin in PLUGINS if state.get(plugin.id, {}).get("enabled"))


def matches(plugin: Plugin, query: str, language: str) -> bool:
    query = " ".join(str(query or "").casefold().split())
    if not query:
        return True
    haystack = " ".join(
        [text(plugin.title, code) for code in LANGS]
        + [text(plugin.description, language)]
        + [text(label, language) for identifier, label in CATEGORIES if identifier == plugin.category]
    ).casefold()
    return all(word in haystack for word in query.split())


def hotkey_conflicts(state: dict) -> dict[str, str]:
    """Map 'plugin.key' to the first other enabled owner of the same shortcut."""
    owners: dict[str, str] = {}
    conflicts: dict[str, str] = {}
    for plugin_id, key, value in active_hotkeys(state):
        name = f"{plugin_id}.{key}"
        if value in owners:
            conflicts[name] = owners[value]
        else:
            owners[value] = name
    return conflicts


_SNIPPET_LINE = re.compile(r"^\s*([^=\n]{1,60}?)\s*=\s*(.+?)\s*$")


def parse_snippets(value: str) -> list[tuple[str, str]]:
    """Parse ``name = text`` lines; ``\\n`` becomes a real line break."""
    result = []
    for line in str(value or "").splitlines():
        match = _SNIPPET_LINE.match(line)
        if match:
            result.append((match.group(1), match.group(2).replace("\\n", "\n")))
    return result[:100]
