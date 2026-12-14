"""Spoken OBS commands and short user-facing results. Twitch text never enters this parser."""
from __future__ import annotations

import re

from luxai.fast_intents import strip_wake_name

_OBS = r"(?:obs|обс|о[ -]?б[эе]?[ -]?[эе]?с|о би эс|o[ -]b[ -]s)(?: studio| студио)?"
_PREFIX = re.compile(rf"^{_OBS}\b[,: —-]*", re.I)
_SUFFIX = re.compile(rf"\s+(?:(?:в|внутри|în|in|din|on)\s+)?{_OBS}$", re.I)
_SCENE = re.compile(
    r"^(?:(?:переключи(?:сь)?|смени|поставь|выбери|включи|покажи|перейди)(?: на)? )?сцен[ау](?: на)? "
    r"|^(?:(?:switch|change|set|show|select|go)(?: to)? (?:the )?)?scene(?: to)? "
    r"|^(?:(?:schimb[ăa]|alege|pune|treci|arat[ăa]) (?:la )?)?scen[ăa](?: (?:pe|în|in|la))? ", re.I)
_COMMANDS = {
    "status": r"статус|состояние|проверь(?: подключение)?|что в эфире|status|check(?: connection)?|stare|verific[ăa](?: conexiunea)?",
    "scenes": r"(?:покажи |назови )?(?:список )?сцен[ыа]?|какие (?:есть )?сцены|(?:list |show )?(?:the )?scenes|(?:arat[ăa] |listeaz[ăa] )?(?:lista de )?scene(?:le)?",
    "next_scene": r"следующая сцена|следующую сцену|next scene|urm[ăa]toarea scen[ăa]|scena urm[ăa]toare",
    "prev_scene": r"предыдущая сцена|предыдущую сцену|previous scene|scena (?:precedent[ăa]|anterioar[ăa])",
    "start_stream": r"(?:запусти|начни|включи) (?:стрим|трансляцию|эфир)|выйди в эфир|go live|start (?:the )?stream(?:ing)?|(?:porne[șs]te|[îi]ncepe) (?:live-?ul|stream-?ul|transmisia)",
    "stop_stream": r"(?:останови|заверши|выключи|закончи) (?:стрим|трансляцию|эфир)|(?:end|stop) (?:the )?stream(?:ing)?|(?:opre[șs]te|[îi]ncheie) (?:live-?ul|stream-?ul|transmisia)",
    "start_record": r"(?:начни|включи|запусти) запись|start (?:the )?recording|(?:porne[șs]te|[îi]ncepe) [îi]nregistrarea",
    "stop_record": r"(?:останови|выключи|заверши|закончи) запись|stop (?:the )?recording|opre[șs]te [îi]nregistrarea",
    "pause_record": r"пауза(?: записи)?|приостанови запись|поставь (?:запись на паузу|на паузу запись)|pause(?: (?:the )?recording)?|pauz[ăa](?: la [îi]nregistrare)?|pune [îi]nregistrarea pe pauz[ăa]",
    "resume_record": r"(?:продолжи|возобнови) запись|сними запись с паузы|resume(?: (?:the )?recording)?|(?:reia|continu[ăa]) [îi]nregistrarea",
    "mute": r"(?:выключи|отключи|заглуши|замью[тд]ь?) (?:микрофон|микро)|mute (?:the |my )?mic(?:rophone)?|(?:opre[șs]te|dezactiveaz[ăa]) microfonul",
    "unmute": r"(?:включи|размью[тд]ь?) (?:микрофон|микро)|unmute (?:the |my )?mic(?:rophone)?|(?:porne[șs]te|activeaz[ăa]) microfonul",
    "save_clip": r"(?:сохрани|сделай|создай) (?:клип|повтор)|клип|save (?:a |the )?(?:replay|clip)|clip|salveaz[ăa] (?:clipul|un clip|reluarea)",
    "start_replay": r"(?:включи|запусти) буфер повторов|start (?:the )?replay buffer|porne[șs]te (?:relu[ăa]rile|bufferul de relu[ăa]ri)",
    "stop_replay": r"(?:выключи|останови) буфер повторов|stop (?:the )?replay buffer|opre[șs]te (?:relu[ăa]rile|bufferul de relu[ăa]ri)",
}
_PATTERNS = {key: re.compile(pattern, re.I) for key, pattern in _COMMANDS.items()}


def obs_request(text: str, prefix="Jarvis", *, implicit_stream=False):
    """Require OBS for ambiguous verbs such as recording or muting. Never match a substring."""
    if not isinstance(text, str) or len(text) > 450 or any(c in text for c in "\r\n"):
        return None
    body = strip_wake_name(" ".join(text.split()), prefix, strip_trailing=False).strip(" .?!")
    body = re.sub(r"^(?:пожалуйста|please|te rog)[, ]+", "", body, flags=re.I)
    part, count = _PREFIX.subn("", body, count=1)
    if not count:
        part, count = _SUFFIX.subn("", body, count=1)
    if not count:
        if not implicit_stream:
            return None
        for key in ("start_stream", "stop_stream"):
            if _PATTERNS[key].fullmatch(part):
                return key, ""
        return None
    for key, pattern in _PATTERNS.items():
        if pattern.fullmatch(part):
            return key, ""
    scene = _SCENE.match(part)
    if scene:
        target = part[scene.end():].strip(' "«»“”„')
        if target and len(target) <= 256 and target.isprintable():
            return "scene", target
    return None


_WORDS = {
    "disabled": ("Включите «Помощник стримера» в плагинах.", "Enable Streamer helper in Plugins.", "Activează Asistent pentru streameri în Pluginuri."),
    "checking": ("Проверяю OBS…", "Checking OBS…", "Verific OBS…"),
    "busy": ("Дождитесь ответа OBS.", "Wait for OBS to respond.", "Așteaptă răspunsul OBS."),
    "cancelled": ("Действие отменено.", "Action cancelled.", "Acțiune anulată."),
    "changed": ("Настройки OBS изменились. Проверьте состояние.", "OBS settings changed. Check the status.", "Setările OBS s-au schimbat. Verifică starea."),
    "bad_host": ("Укажите локальный адрес, например 127.0.0.1:4455.", "Use a local address such as 127.0.0.1:4455.", "Folosește o adresă locală precum 127.0.0.1:4455."),
    "offline": ("Нет связи с OBS. Запустите OBS, включите сервер WebSocket и проверьте порт.", "Cannot reach OBS. Start OBS, enable its WebSocket server and check the port.", "Nu pot contacta OBS. Pornește OBS, activează serverul WebSocket și verifică portul."),
    "protocol": ("Нужен OBS WebSocket 5. Проверьте адрес.", "OBS WebSocket 5 is required. Check the address.", "Ai nevoie de OBS WebSocket 5. Verifică adresa."),
    "bad_password": ("OBS отклонил пароль. Проверьте пароль WebSocket.", "OBS rejected the WebSocket password. Check it in OBS.", "OBS a respins parola WebSocket. Verific-o în OBS."),
    "need_password": ("Введите пароль WebSocket из OBS.", "Enter the WebSocket password from OBS.", "Introdu parola WebSocket din OBS."),
    "secret_error": ("Не удалось сохранить пароль в Windows.", "Could not save the password in Windows.", "Nu am putut salva parola în Windows."),
    "rejected": ("OBS отклонил команду. Проверьте состояние OBS.", "OBS rejected the command. Check its status.", "OBS a respins comanda. Verifică starea OBS."),
    "unsupported": ("Эта команда OBS недоступна.", "This OBS command is unavailable.", "Această comandă OBS nu este disponibilă."),
    "stream_failed": ("OBS не начал эфир. Проверьте настройки трансляции.", "OBS could not go live. Check the stream settings.", "OBS nu a pornit transmisia. Verifică setările de streaming."),
    "unverified": ("OBS не подтвердил результат. Проверьте состояние перед повтором.", "OBS did not confirm the result. Check the status before retrying.", "OBS nu a confirmat rezultatul. Verifică starea înainte să repeți comanda."),
    "replay_unavailable": ("Включите буфер повторов в настройках вывода OBS.", "Enable Replay Buffer in OBS Output settings.", "Activează bufferul de reluări în setările de ieșire OBS."),
    "replay_off": ("Сначала запустите буфер повторов в OBS.", "Start the OBS replay buffer first.", "Pornește mai întâi bufferul de reluări în OBS."),
    "no_record": ("Запись в OBS не идёт.", "OBS is not recording.", "OBS nu înregistrează."),
    "no_mic": ("Проверьте имя источника микрофона в OBS.", "Check the microphone source name in OBS.", "Verifică numele sursei de microfon în OBS."),
    "no_scene": ("Такой сцены нет. Скажите «OBS, покажи сцены».", "Scene not found. Say “OBS, list scenes”.", "Scena nu a fost găsită. Spune „OBS, arată scenele”."),
    "scene": ("Активная сцена — {scene}.", "Program scene is {scene}.", "Scena activă este {scene}."),
    "scenes": ("Сцены OBS — {scenes}.", "OBS scenes — {scenes}.", "Scene OBS — {scenes}."),
    "start_stream": ("Эфир идёт.", "Stream is live.", "Transmisia este în direct."),
    "stop_stream": ("Эфир выключен.", "Stream is offline.", "Transmisia este oprită."),
    "start_record": ("Запись включена.", "Recording is on.", "Înregistrarea este pornită."),
    "stop_record": ("Запись выключена.", "Recording is off.", "Înregistrarea este oprită."),
    "pause_record": ("Запись на паузе.", "Recording is paused.", "Înregistrarea este în pauză."),
    "resume_record": ("Запись идёт.", "Recording is running.", "Înregistrarea este în curs."),
    "mute": ("Микрофон OBS выключен.", "OBS microphone is muted.", "Microfonul OBS este oprit."),
    "unmute": ("Микрофон OBS включён.", "OBS microphone is on.", "Microfonul OBS este pornit."),
    "start_replay": ("Буфер повторов включён.", "Replay buffer is running.", "Bufferul de reluări este pornit."),
    "stop_replay": ("Буфер повторов выключен.", "Replay buffer is off.", "Bufferul de reluări este oprit."),
    "save_clip": ("Клип сохранён в OBS.", "OBS saved the clip.", "OBS a salvat clipul."),
    "confirm_start_stream": ("Начать прямой эфир? Зрители увидят активную сцену OBS и услышат включённые источники звука.",
                             "Go live? Viewers will see the program scene and hear the active audio sources.",
                             "Pornești transmisia? Spectatorii vor vedea scena activă din OBS și vor auzi sursele audio pornite."),
    "confirm_stop_stream": ("Завершить прямой эфир в OBS?", "End the live stream in OBS?", "Închei transmisia live în OBS?"),
    "idle": ("Укажите канал Twitch.", "Enter a Twitch channel.", "Introdu un canal Twitch."),
    "outputs_off": ("Выберите, где показывать или читать чат.", "Choose where to show or read chat.", "Alege unde să afișezi sau să citești chatul."),
    "joining": ("Подключение к Twitch…", "Connecting to Twitch…", "Conectare la Twitch…"),
    "joined": ("Чат #{channel} подключён.", "Connected to #{channel}.", "Chat conectat la #{channel}."),
    "retry": ("Нет связи с Twitch. Повторяю подключение…", "Twitch unavailable. Reconnecting…", "Twitch nu răspunde. Reconectare…"),
    "denied": ("Публичный чат недоступен. Проверьте канал.", "Public chat unavailable. Check the channel.", "Chatul public nu este disponibil. Verifică numele canalului."),
    "bad_channel": ("Введите имя канала без пробелов или ссылку Twitch.", "Enter a channel name without spaces or a Twitch link.", "Introdu numele canalului fără spații sau un link Twitch."),
    "preview": ("Пример чата", "Chat preview", "Previzualizare chat"),
    "sample1": ("Отличный момент!", "What a great play!", "Ce fază bună!"),
    "sample2": ("Когда следующий стрим?", "When is the next stream?", "Când e următoarea transmisie?"),
    "island_off": ("Для показа на островке включите его в плагинах.", "Enable the status island in Plugins to show chat there.", "Activează insula de stare din Pluginuri pentru a vedea chatul acolo."),
    "island_hidden": ("В приоритетах островка выключен чат Twitch.", "Twitch chat is off in island priorities.",
                      "Chatul Twitch este dezactivat în prioritățile insulei."),
    "silent": ("Включите голос Jarvis, чтобы слышать чат.", "Enable Jarvis voice to hear chat.", "Activează vocea lui Jarvis pentru a auzi chatul."),
}


def words(key, language, **kwargs):
    return _WORDS[key][{"ru": 0, "en": 1, "ro": 2}.get(language, 0)].format(**kwargs)


def describe(code, state, language):
    if code == "scenes":
        return words(code, language, scenes=", ".join(state.scenes)[:500] or "—")
    if code == "scene":
        return words(code, language, scene=state.scene)
    if code == "start_record" and state.paused:
        return words("pause_record", language)
    if code != "status":
        return words(code, language)
    parts = []
    for flag, yes, no in ((state.stream, "start_stream", "stop_stream"),
                          (state.record, "pause_record" if state.paused else "start_record", "stop_record"),
                          (state.muted, "mute", "unmute"), (state.replay, "start_replay", "stop_replay")):
        if flag is not None:
            parts.append(words(yes if flag else no, language))
    parts.append(words("scene", language, scene=state.scene or "—"))
    return " ".join(parts)
