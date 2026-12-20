"""One explicit, local key press at a relative time. No cloud plans or persisted input."""
from __future__ import annotations

from dataclasses import dataclass
import re

from luxai.fast_intents import command_text, strip_wake_name
from luxai.timers import exact_duration
from luxai.voice_actions import PRESS_VERB, parse_action

_WHEN = re.compile(r"(?<!\w)(?:через|спустя|peste|dup[ăa]|în|in|after)\s+", re.I)
_PRESS = re.compile(r"(?<!\w)(?:" + PRESS_VERB + r"|нажм[её]те|наж[дн]и)\b", re.I)
_MISSING_KEY = re.compile(
    r"(?:" + PRESS_VERB + r"|нажм[её]те|наж[дн]и)(?: (?:на )?(?:[а-яё]+|the key|key|tasta))?",
    re.I,
)
_CANCEL = re.compile(
    r"(?:отмени(?:ть)? (?:отложенное )?нажати(?:ем|е)?(?: клавиши)?|"
    r"anuleaz[ăa] ap[ăa]sarea?(?: (?:tastei|programat[ăa]))?|cancel (?:the )?(?:scheduled )?key ?press)"
    r"(?: (?P<key>[\w]+))?", re.I)
_STATUS = re.compile(
    r"(?:сколько (?:времени )?осталось до нажатия|когда (?:ты )?нажм[её]шь|"
    r"c[âa]t (?:mai )?(?:este |e )?p[âa]n[ăa] la ap[ăa]sare|when (?:will you|do you) press|"
    r"how long until (?:the )?key ?press)(?: (?:клавиши |клавишу |tasta )?(?P<key>\w+))?", re.I)


@dataclass(frozen=True)
class KeyRequest:
    kind: str
    key: str = ""
    seconds: int = 0
    target: Target | None = None  # set only by a local clarification


def _single_key(phrase):
    step = parse_action(phrase)
    if step:
        if step["action"] == "press_enter":
            return "enter"
        if step["action"] == "press_key":
            return step["target"]
    return ""


def parse_request(text, prefix="Jarvis"):
    """Handle both orders without treating a reminder or dictated text as a command."""
    value = command_text(strip_wake_name(text, prefix)).strip(" .!?")
    for kind, pattern in (("cancel", _CANCEL), ("status", _STATUS)):
        match = pattern.fullmatch(value)
        if match:
            name = match["key"]
            key = _single_key("press " + name) if name else ""
            return KeyRequest(kind, key) if not name or key else KeyRequest("invalid")
    when = _WHEN.search(value)
    press = _PRESS.search(value)
    if not when or not press:
        return None
    if when.start() == 0:
        duration = value[when.end():press.start()].rstrip(" ,:;")
        phrase = value[press.start():]
    elif press.start() == 0:
        duration = value[when.end():]
        phrase = value[:when.start()].rstrip(" ,:;")
    else:
        return None
    seconds = exact_duration(duration)
    if not seconds and when.group(0).strip().casefold() in {"in", "în"}:
        # A program context such as “press Q in Chrome” isn't a delay.
        if not re.search(r"\d|\b(?:sec\w*|min\w*|hour\w*|hrs?|oră|ore|ora)\b", duration, re.I):
            return None
    key = _single_key(phrase)
    if seconds and not key and _MISSING_KEY.fullmatch(phrase):
        # Whisper sometimes fuses «нажми энтер» into «нажмите». Never
        # infer Enter, or schedule any key until it is explicitly named.
        return KeyRequest("ask", seconds=seconds)
    if not seconds or not key:
        return KeyRequest("invalid")
    return KeyRequest("press", key, seconds)


def answer(text, prefix, seconds):
    """Only a whole key name can fill the missing part of a recent request."""
    value = command_text(strip_wake_name(text, prefix)).strip(" .!?")
    if value.casefold() in {"отмена", "отмени", "не надо", "не нажимай", "нет", "cancel", "no",
                             "anulează", "anuleaza", "renunță", "renunta", "nu"}:
        return KeyRequest("cancel")
    if not value or len(value) > 50:
        return None
    value = re.sub(r"^(?:клавиша|кнопка|tasta|key)\s+", "", value, flags=re.I)
    if not _PRESS.match(value) and not re.fullmatch(r"[\w-]+", value):
        return None
    key = _single_key(value) if _PRESS.match(value) else _single_key("press " + value)
    # Don't turn one-letter words into a key on the Russian keyboard layout.
    if key and (len(key) > 1 or _PRESS.match(value) or re.fullmatch(r"[A-Za-z0-9]", value)):
        return KeyRequest("press", key, seconds)
    return None


@dataclass(frozen=True)
class Target:
    hwnd: int
    pid: int
    title: str

    @classmethod
    def read(cls, hwnd):
        from luxai.screen_interact import _valid_external_window
        pid, title = _valid_external_window(hwnd)
        return cls(hwnd, pid, title)


def target_for_request(host):
    from luxai.screen_interact import _foreground_hwnd
    hwnd = getattr(host, "_last_external_hwnd", 0) if host.isActiveWindow() else _foreground_hwnd()
    return Target.read(hwnd)


def send_once(target, key):
    """Never activate or switch windows. Revalidate at dispatch, fail closed on changes."""
    from luxai.action_catalog import SINGLE_KEYS, validate_step
    from luxai.desktop_actions import execute_desktop_step
    from luxai.dictation import DICTATION_ACTIVE, modifiers_held
    from luxai.screen_interact import _foreground_hwnd
    if key not in SINGLE_KEYS:
        return False
    step = validate_step({"action": "press_enter"} if key == "enter" else {"action": "press_key", "target": key})
    if _foreground_hwnd() != target.hwnd or Target.read(target.hwnd) != target:
        return False
    if DICTATION_ACTIVE.is_set() or modifiers_held() or _foreground_hwnd() != target.hwnd:
        return False
    execute_desktop_step(step)
    return True
