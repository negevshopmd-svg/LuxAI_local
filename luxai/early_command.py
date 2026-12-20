"""Is this phrase already a complete command? (0.4.4c, «early answer»)

The listener waits for a pause after speech (2.3 s by default) so a long sentence is never cut in the middle.
For a short, complete command that wait is pure delay: the listener now recognises the phrase at the first
short pause and asks ``complete(text)``. Yes → Jarvis acts at once; no → it waits the whole pause as before.

Only text checks that are instant and touch nothing are used here (this runs on the microphone thread): a
saved command of the library, and the deterministic local intents (volume, a named game, a website, an app,
a timer / alarm / reminder, Discord microphone). Short questions have a separate, longer guard.
Dictated messages and chains always wait for the whole pause.
"""
from __future__ import annotations

import re

# Words that mean the sentence goes on (a chain, a message, a question for the AI): never cut early.
_CONTINUES = re.compile(r"(?:\b(?:и затем|потом|после этого|а также|and then|then|apoi|după aceea|напиши|"
                        r"напечатай|отправь|сообщение|write|send|message|scrie|trimite|mesaj|почему|объясни|"
                        r"расскажи|why|explain|tell me|de ce|explică)\b|[,;:]\s*$)", re.I)
MAX_WORDS = 9  # longer phrases are sentences, not quick commands


_UNFINISHED = re.compile(
    r"\b(?:и|или|но|а|что|когда|если|на|для|с|в|к|из|чтобы|to|and|or|but|with|if|for|of|the|a|"
    r"și|si|sau|dar|dacă|daca|pentru|la|cu|de|să|sa)\s*[?.,!]*$", re.I,
)


def short_question(text: str, prefix: str = "Jarvis") -> bool:
    """Conversational turns with a definite ending, never a message or unfinished chain."""
    from luxai.fast_intents import quick_reply, strip_wake_name
    value = strip_wake_name(str(text or ""), prefix).strip()
    if not value or len(value.split()) > 12 or _CONTINUES.search(value):
        return False
    if _UNFINISHED.search(value):
        return False
    if quick_reply(value):
        return True
    return bool(re.match(r"^(?:как|како[йе]|какая|какие|сколько|кто|где|когда|что|"
                         r"what|who|how|where|when|can you|are you|"
                         r"cum|care|cine|unde|ce|c[âa]t[ăaei]?|c[âa]nd|m[ăa] auzi)\b", value, re.I)
                and value.endswith("?") and len(value.split()) >= 2)


def detectors():
    from luxai.chat_translate import caption_request
    from luxai.fast_intents import quick_reply
    from luxai.quick_actions import parse as quick_action
    from luxai.steam_games import local_game_request
    from luxai.task_intents import direct_app_request, system_volume_request
    from luxai.timers import parse_request
    from luxai.voice_desktop import wants_discord_mic_mute
    from luxai.voice_rules import caption_toggle, meeting_toggle
    from luxai.websites import website_plan
    from luxai.task_intents import screenshot_request
    from luxai.weather_service import is_weather_question
    return (quick_reply, caption_request, quick_action, system_volume_request, local_game_request, website_plan, direct_app_request, parse_request,
            wants_discord_mic_mute, screenshot_request, is_weather_question, caption_toggle, meeting_toggle)


def complete(text: str, registry=None, prefix: str = "Jarvis", match_options: dict | None = None,
             prefix_required: bool = False) -> bool:
    """True when ``text`` is a whole, known command that can run without waiting for more speech."""
    value = " ".join(str(text or "").split())
    if not value:
        return False
    from luxai.fast_intents import strip_wake_name
    if prefix_required and strip_wake_name(value, prefix, strip_trailing=False) == value:
        return False
    command = strip_wake_name(value, prefix).strip(" .!?")
    if not command or len(command.split()) > MAX_WORDS or _CONTINUES.search(command) or _UNFINISHED.search(command):
        return False
    from luxai.delayed_keys import parse_request as delayed_key
    timed = delayed_key(command, prefix)
    if timed is not None:
        # An omitted key is often only a thinking pause. Give the speaker
        # the full configured interval before asking for clarification.
        return timed.kind in ("press", "cancel", "status")
    from luxai.voice_rules import is_stop_speech_command
    if is_stop_speech_command(command):
        return True
    if re.fullmatch(r"(?:выключи|включи|отключи|заглуши) микрофон в (?:дискорде?|discord)"
                    r"|(?:mute|unmute) (?:the |my )?(?:discord (?:mic|microphone)|(?:mic|microphone) in discord)"
                    r"|(?:opre[șs]te|porne[șs]te) microfonul (?:pe|[îi]n) discord", command, re.I):
        from luxai.voice_desktop import wants_discord_mic_visual_click
        return wants_discord_mic_visual_click(command)
    if registry is not None:
        try:
            if registry.match(value, prefix, **(match_options or {})) is not None:
                return True
        except Exception:
            pass
    for detect in detectors():
        try:
            if detect(command):
                return True
        except Exception:
            continue
    return False
