"""Short names people type or say for apps and devices (0.4.4i): «дс» = Discord, «тг» = Telegram, «микро» = microphone.

``expand_short_names`` rewrites only whole words, before Jarvis looks for a command: «Включи микро в дс» →
«Включи микрофон в дискорде», which is the built-in Discord command. Words inside other words («дсп», «тгк»…)
are never touched. Text that Jarvis must send or type as it is (a Discord message being composed, dictation) is
not passed through here — the caller applies it only to commands.
"""
from __future__ import annotations

import re

# (pattern, replacement); patterns are whole words, case-insensitive. Russian «в X» gets the form the
# built-in commands use («в дискорде», «в телеграме»).
_RULES = (
    (r"(?<=\bв )(?:дс|дис|ds|dc)", "дискорде"),
    (r"(?<=\bв )(?:тг|тгм|tg)", "телеграме"),
    (r"(?<=\bна )(?:ют|ютубе?|yt)", "ютубе"),
    (r"(?<=\b[îi]n )(?:ds|dc)", "discord"),
    (r"(?<=\b[îi]n )tg", "telegram"),
    (r"(?:дс|дис)", "дискорд"),
    (r"(?:тг|тгм)", "телеграм"),
    (r"(?:ют)", "ютуб"),
    (r"ds|dc", "discord"),
    (r"tg", "telegram"),
    (r"yt", "youtube"),
    (r"микро|микру|мик|микрофн", "микрофон"),
    (r"mic", "microphone"),
)
_COMPILED = tuple((re.compile(r"(?<![\w-])(?:" + pattern + r")(?![\w-])", re.IGNORECASE), value) for pattern, value in _RULES)


def expand_short_names(text: str) -> str:
    """«Включи микро в дс» → «Включи микрофон в дискорде». Anything else is returned unchanged."""
    value = str(text or "")
    if not value or len(value) > 2000:
        return value
    for pattern, replacement in _COMPILED:
        value = pattern.sub(replacement, value)
    return value
