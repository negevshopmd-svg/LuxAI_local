"""Persistent, allowlisted voice-command library with editable personal shortcuts.

Built-in commands run instantly without AI. User commands are stored in
.luxai_data/commands.json, which the updater preserves. New online-resolved
commands can be learned only AFTER safe local execution succeeds.
No shortcut can contain shell code, arbitrary executable names or URLs.
"""
from __future__ import annotations

import json
import re
import unicodedata
import uuid
from functools import lru_cache
from copy import deepcopy
from pathlib import Path

from luxai.fast_intents import strip_wake_name
from luxai.file_actions import safe_name, ALLOWED_LOCATIONS
from luxai.steam_games import GAMES
from luxai.action_catalog import CATALOG, validate_step

BASE = Path(__file__).resolve().parents[1]
DATA_DIR = BASE / ".luxai_data"
REGISTRY_FILE = DATA_DIR / "commands.json"
MAX_USER_COMMANDS = 300
APP_TARGETS = (
    "telegram", "discord", "steam", "chrome", "firefox", "edge",
    "spotify", "notepad", "calculator", "explorer", "word", "excel", "powerpoint",
)
GAME_TARGETS = tuple(GAMES)
ACTIONS = {
    "open_app", "launch_game", "steam_verified", "create_file",
    "create_folder", "list_files", "time", "minimize_windows", "discord_key",
} | {name for name, item in CATALOG.items() if item["available"]}


def discord_targets() -> frozenset:
    """Only Discord's own buttons and shortcuts — never arbitrary keys."""
    from luxai.discord_audio import TARGETS
    from luxai.discord_shortcuts import BY_ID
    return frozenset(TARGETS) | frozenset(BY_ID)


from luxai.default_commands import BUILTINS


_RO_LETTERS = str.maketrans("ăâîșşțţ", "aaisstt")


def _spelling(text):
    return re.sub(r"[\s.!?,;:—–\-]+", " ", str(text or "").casefold()).strip()


def _trigger_key(spelling):
    return unicodedata.normalize("NFC", spelling).translate(_RO_LETTERS)


@lru_cache(maxsize=4096)
def _saved_alias(value):
    # Only cache registry spellings, never the user's full spoken request.
    spelling = _spelling(value)
    return spelling, _trigger_key(spelling)


def normalize_phrase(text):
    """Compare Romanian keyboard variants without changing saved triggers or action payloads."""
    return _trigger_key(_spelling(text))


def is_agent_command(entry):
    """Recognize explicit agent commands and older verified learned shortcuts."""
    return bool(entry.get("agent", False) or entry.get("learned", False))


def _phrase_candidates(phrase, optional_words, normalize=normalize_phrase):
    """Remove only declared optional edge words, with bounded exploration."""
    words = sorted({normalize(value) for value in optional_words
                    if isinstance(value, str) and value.strip()}, key=len, reverse=True)
    pending, seen = [phrase], set()
    while pending and len(seen) < 200:
        candidate = pending.pop()
        if candidate in seen:
            continue
        seen.add(candidate)
        yield candidate
        for word in words[:20]:
            if candidate.startswith(word + " "):
                pending.append(candidate[len(word) + 1:])
            if candidate.endswith(" " + word):
                pending.append(candidate[:-len(word) - 1])


# These are intentionally lexical equivalents, not an open-ended intent model.
# Everything after the leading verb (the app, file, person, number, etc.) must
# still match. Cross-language names and targets are never guessed.
_VERB_GROUPS = {
    "open": ("open", "launch", "start", "открой", "открыть", "открывай", "запусти",
             "запустить", "запускай", "deschide", "pornește", "porneste", "lansează", "lanseaza"),
    "close": ("close", "shut", "закрой", "закрыть", "închide", "inchide"),
    "create": ("create", "make", "создай", "создать", "creează", "creeaza", "crează", "creaza"),
    "show": ("show", "display", "list", "покажи", "показать", "arată", "arata", "afișează", "afiseaza"),
    "minimize": ("minimize", "сверни", "свернуть", "minimizează", "minimizeaza"),
    "delete": ("delete", "remove", "erase", "удали", "удалить", "șterge", "sterge"),
    # Keep other real action verbs distinct even when they are one letter
    # from an alias above (for example clone/close or send/tend).
    **{verb: (verb,) for verb in (
        "clone", "copy", "move", "rename", "send", "save", "stop", "pause", "play",
        "копируй", "перемести", "переименуй", "отправь", "сохрани", "останови",
        "верни", "вернуть", "разверни", "развернуть", "включи", "выключи",
        "copiază", "copiaza", "mută", "muta", "trimite", "salvează", "salveaza", "oprește", "opreste",
    )},
}
_VERB_CANONICAL = {word: verb for verb, words in _VERB_GROUPS.items() for word in words}
_POLITE_PREFIXES = (
    "could you please", "would you please", "can you please", "could you", "would you", "can you", "please",
    "пожалуйста", "можешь пожалуйста", "можешь ли ты", "можешь", "прошу",
    "ai putea să", "ai putea sa", "poți să", "poti sa", "te rog să", "te rog sa", "te rog",
)
_POLITE_SUFFIXES = ("please", "пожалуйста", "te rog")
_NEGATIONS = {"not", "no", "never", "don't", "dont", "cannot", "can't", "не", "нет", "нельзя", "nu", "nici"}


def _canonical_trigger(phrase):
    for prefix in _POLITE_PREFIXES:
        if phrase.startswith(prefix + " "):
            phrase = phrase[len(prefix) + 1:]
            break
    for suffix in _POLITE_SUFFIXES:
        if phrase.endswith(" " + suffix):
            phrase = phrase[:-len(suffix) - 1]
            break
    words = phrase.split()
    if words:
        words[0] = _VERB_CANONICAL.get(words[0], words[0])
    return words


def _one_typo(first, second):
    """Allow one substitution/insertion/deletion or adjacent transposition."""
    if abs(len(first) - len(second)) > 1:
        return False
    if len(first) == len(second):
        different = [index for index, pair in enumerate(zip(first, second)) if pair[0] != pair[1]]
        if len(different) == 1:
            return True
        return (len(different) == 2 and different[1] == different[0] + 1
                and first[different[0]] == second[different[1]]
                and first[different[1]] == second[different[0]])
    shorter, longer = sorted((first, second), key=len)
    return any(longer[:index] + longer[index + 1:] == shorter for index in range(len(longer)))


def _recognition_score(item, spoken, prefix, sensitivity, paraphrases, *, source="voice"):
    """Conservative optional matching; exact matching always runs first."""
    if not item.get("enabled", True) or (source == "voice" and not item.get("voice_enabled", True)):
        return 0.0
    phrase = normalize_phrase(strip_wake_name(spoken, prefix))
    if not phrase or len(phrase) > 1000 or _NEGATIONS.intersection(phrase.split()):
        return 0.0
    try:
        sensitivity = max(0, min(100, int(sensitivity)))
    except (TypeError, ValueError, OverflowError):
        sensitivity = 0
    best = 0.0
    for candidate in _phrase_candidates(phrase, item.get("optional_words", [])):
        actual = _canonical_trigger(candidate) if paraphrases else candidate.split()
        for phrase_text in item.get("phrases", []):
            required = normalize_phrase(phrase_text)
            if _NEGATIONS.intersection(required.split()):
                continue
            expected = _canonical_trigger(required) if paraphrases else required.split()
            if paraphrases and actual == expected and len(actual) >= 2:
                return 1.0
            # A short or single-word trigger is too easy to confuse. Never
            # change a target word, digit, word order, or a known opposing verb.
            if (not sensitivity or len(actual) < 2 or len(actual) != len(expected)
                    or actual[1:] != expected[1:]):
                continue
            first, second = actual[0], expected[0]
            if (min(len(first), len(second)) < 4 or not first.isalpha() or not second.isalpha()
                    or first == second or not _one_typo(first, second)):
                continue
            known_first, known_second = _VERB_CANONICAL.get(first), _VERB_CANONICAL.get(second)
            if known_first and known_second and known_first != known_second:
                continue
            score = 1.0 - 1.0 / max(len(first), len(second))
            if score >= 1.0 - sensitivity * 0.003:
                best = max(best, score)
    return best


def phrase_matches(item, spoken, prefix="Jarvis", *, source="voice"):
    """Match complete phrases, allowing only explicitly optional edge words.

    Optional words never turn a substring into a command or discard an
    unrecognised negation. The same pure matcher is used by the editor tester.
    """
    return bool(_phrase_quality(item, _spelling(strip_wake_name(spoken, prefix)), source))


def _phrase_quality(item, spelling, source):
    if not isinstance(item, dict) or not item.get("enabled", True):
        return 0
    if source == "voice" and not item.get("voice_enabled", True):
        return 0
    if not spelling or len(spelling) > 1000:
        return 0
    phrase = _trigger_key(spelling)
    optional = item.get("optional_words", [])
    candidates = set(_phrase_candidates(phrase, optional)) if optional else {phrase}
    matched = False
    for value in item.get("phrases", []):
        if not isinstance(value, str):
            continue
        required, key = _saved_alias(value)
        if required and key in candidates:
            if required == spelling or (optional and required in _phrase_candidates(spelling, optional, _spelling)):
                return 2
            matched = True
    return int(matched)


def checked_command(raw, builtin=False):
    """Validate loaded commands again: local JSON is not executable code."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid command entry")
    action = raw.get("action")
    target = raw.get("target", "")
    location = raw.get("location", "desktop")
    raw_steps = raw.get("steps")
    if not raw_steps and action in {
        "windows_shortcut", "office_shortcut", "office_assist", "chrome_shortcut", "telegram_shortcut", "spotify_control", "youtube_control", "steam_page",
    }:
        raw_steps = [{"action": action, "target": target}]
    validated_steps = []
    if raw_steps:
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("A command must contain at least one action")
        validated_steps = [validate_step(step) for step in raw_steps]
        first = validated_steps[0]
        action = first["action"]
        target = first["target"]
        location = first["location"]
    title = str(raw.get("title", "")).strip()
    phrases = raw.get("phrases", [])
    if action not in ACTIONS or not isinstance(target, str) or not isinstance(title, str):
        raise ValueError("Unsupported command")
    if len(title) not in range(1, 101) or not isinstance(phrases, list) or len(phrases) not in range(0, 13):
        raise ValueError("Invalid command title or phrases")
    good_phrases = []
    seen_phrases = set()
    for phrase in phrases:
        if not isinstance(phrase, str) or not (1 <= len(phrase.strip()) <= 120):
            raise ValueError("Invalid phrase")
        normalized = _spelling(phrase)
        # Audit 2 #49: the normalized forms are kept in a set instead of normalizing every phrase again.
        if normalized and normalized not in seen_phrases:
            seen_phrases.add(normalized)
            good_phrases.append(phrase.strip())
    for flag in ("voice_enabled", "ask_before_run", "allow_chaining", "agent"):
        if flag in raw and not isinstance(raw[flag], bool):
            raise ValueError("Некорректный параметр команды.")
    voice_enabled = raw.get("voice_enabled", True)
    if not good_phrases and voice_enabled:
        raise ValueError("At least one phrase is required")
    optional_words = raw.get("optional_words", [])
    if not isinstance(optional_words, list) or len(optional_words) > 20:
        raise ValueError("Некорректный список необязательных слов.")
    checked_optional = []
    seen_optional = set()
    for value in optional_words:
        if (not isinstance(value, str) or not 1 <= len(value.strip()) <= 40
                or any(ord(char) < 32 for char in value) or not normalize_phrase(value)):
            raise ValueError("Некорректное необязательное слово.")
        trimmed = value.strip()
        normalized = _spelling(trimmed)
        if normalized not in seen_optional:
            seen_optional.add(normalized)
            checked_optional.append(trimmed)
    from luxai.command_triggers import normalize_hotkey, validate_schedule, validate_event
    hotkey = normalize_hotkey(raw.get("hotkey", ""))
    schedule = validate_schedule(raw.get("schedule", {}))
    event = validate_event(raw.get("event", {}))
    if action == "open_app" and target not in APP_TARGETS:
        raise ValueError("Unknown application")
    if action == "launch_game" and target not in GAMES:
        raise ValueError("Unknown preset game")
    if action == "discord_key" and target not in discord_targets():
        raise ValueError("Unknown Discord command")
    if action == "steam_verified":
        appid = raw.get("appid")
        if not isinstance(appid, int) or isinstance(appid, bool) or not (1 <= appid <= 100_000_000):
            raise ValueError("Invalid Steam app ID")
        if not target or len(target) > 100:
            raise ValueError("Invalid Steam game title")
    if action in ("create_file", "create_folder"):
        target = safe_name(target, is_folder=action == "create_folder")
    if action not in ("create_file", "create_folder", "open_app", "launch_game",
                      "steam_verified", "discord_key", "windows_shortcut", "office_shortcut", "office_assist",
                      "chrome_shortcut", "telegram_shortcut", "spotify_control", "youtube_control", "steam_page"):
        target = ""
    if location not in ALLOWED_LOCATIONS:
        raise ValueError("Invalid destination")
    identifier = raw.get("id")
    if not isinstance(identifier, str) or len(identifier) > 100 or not re.fullmatch(r"[a-zA-Z0-9_-]+", identifier):
        raise ValueError("Invalid command ID")
    return {
        "id": identifier,
        "title": title,
        "category": str(raw.get("category", "Мои команды"))[:60],
        "action": action,
        "target": target,
        "appid": raw.get("appid") if action == "steam_verified" else None,
        "location": location,
        "phrases": good_phrases,
        "enabled": bool(raw.get("enabled", True)),
        "builtin": bool(builtin),
        "learned": bool(raw.get("learned", False)) if not builtin else False,
        "agent": raw.get("agent", False) if not builtin else False,
        "steps": validated_steps,
        "optional_words": checked_optional,
        "voice_enabled": voice_enabled,
        "hotkey": hotkey,
        "schedule": schedule,
        "event": event,
        "ask_before_run": raw.get("ask_before_run", False),
        "allow_chaining": raw.get("allow_chaining", True),
    }


class CommandRegistry:
    def __init__(self, path=None):
        self.path = Path(path) if path else REGISTRY_FILE
        self.custom = []
        self.disabled_builtins = set()
        self.builtin_overrides = {}
        self.deleted_builtins = set()
        self.groups = {"folders": [], "collections": []}
        self.agent_groups = {"folders": [], "collections": []}
        self.reload()

    def fingerprint(self):
        """Changes whenever the library changes (audit 2 #26): callers cache validated entries by it."""
        return (getattr(self, "_revision", 0), id(self.custom), len(self.custom), len(self.builtin_overrides),
                frozenset(self.disabled_builtins), frozenset(self.deleted_builtins))

    def reload(self):
        self._validated = None
        self._revision = getattr(self, "_revision", 0) + 1
        self.custom = []
        self.disabled_builtins = set()
        self.builtin_overrides = {}
        self.deleted_builtins = set()
        self.groups = {"folders": [], "collections": []}
        self.agent_groups = {"folders": [], "collections": []}
        self._copy_first = False
        data = self._read_data()
        if data is None:
            return
        # audit 8 re-check #18: anything of a readable file that is not taken over as it is (a field of the wrong
        # type, a command or a name that fails the checks, more than the limit, a duplicate) would be gone after
        # the next save — the file is copied aside first (``_persist``). Every category counts.
        try:
            dropped = self._load_builtin_state(data) + self._load_groups(data) + self._load_commands(data)
        except (OSError, ValueError, TypeError, AttributeError):
            dropped = 1
        self._copy_first = dropped > 0

    def _load_builtin_state(self, data: dict) -> int:
        dropped = 0
        builtin_ids = {item["id"] for item in BUILTINS}
        for field in ("disabled_builtins", "deleted_builtins"):
            values = data.get(field, [])
            if not isinstance(values, list):
                dropped += 1
                continue
            kept = {x for x in values if isinstance(x, str) and x in builtin_ids}
            dropped += len(values) - len(kept)
            setattr(self, field, kept)
        overrides = data.get("builtin_overrides", {})
        if not isinstance(overrides, dict):
            return dropped + 1
        for identifier, raw in overrides.items():
            if identifier not in builtin_ids or not isinstance(raw, dict) or raw.get("id") != identifier:
                dropped += 1
                continue
            try:
                self.builtin_overrides[identifier] = checked_command(raw, builtin=True)
            except (ValueError, TypeError):
                dropped += 1
        return dropped

    @staticmethod
    def _clean_names(names) -> tuple[list, int]:
        """(valid group names, how many were dropped)."""
        if not isinstance(names, list):
            return [], 1
        kept = [name for name in names[:100] if isinstance(name, str) and name.strip()
                and len(name) <= 60 and not any(ord(c) < 32 for c in name)]
        return kept, len(names) - len(kept)

    def _load_groups(self, data: dict) -> int:
        dropped = 0
        agent_data = data.get("agent_groups", {})
        if not isinstance(agent_data, dict):
            dropped += 1
            agent_data = {}
        for kind in ("folders", "collections"):
            self.groups[kind], lost = self._clean_names(data.get(kind, []))
            dropped += lost
            self.agent_groups[kind], lost = self._clean_names(agent_data.get(kind, []))
            dropped += lost
        return dropped

    def _load_commands(self, data: dict) -> int:
        records = data.get("commands", [])
        if not isinstance(records, list):
            return 1
        dropped = max(0, len(records) - MAX_USER_COMMANDS)
        seen = set()
        for item in records[:MAX_USER_COMMANDS]:
            try:
                validated = checked_command(item)
            except (ValueError, TypeError):
                dropped += 1
                continue
            if validated["id"].startswith("built_") or validated["id"] in seen:
                dropped += 1
                continue
            self.custom.append(validated)
            seen.add(validated["id"])
        return dropped

    def _read_data(self) -> dict | None:
        """The stored library, or None. A file that exists but is damaged is copied aside first; one that could
        not even be read (or copied) blocks saving, so the user's commands are never replaced by an empty list."""
        from luxai.atomic_io import keep_damaged_copy, read_data_file
        self.damaged_copy = None
        text, copy, self._writable = read_data_file(self.path)
        if text is None:
            self.damaged_copy = copy
            return None
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            return data
        if text.strip():
            self.damaged_copy = keep_damaged_copy(self.path)
            self._writable = self.damaged_copy is not None
        return None

    def _persist(self):
        if not getattr(self, "_writable", True):
            raise OSError(f"{self.path.name} could not be read or copied aside — it is not overwritten")
        if getattr(self, "_copy_first", False):
            from luxai.atomic_io import copy_before_replacing
            self.damaged_copy = copy_before_replacing(self.path) or self.damaged_copy
            self._copy_first = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": 1,
            "disabled_builtins": sorted(self.disabled_builtins),
            "builtin_overrides": self.builtin_overrides,
            "deleted_builtins": sorted(self.deleted_builtins),
            "commands": self.custom,
            "folders": self.groups.get("folders", []),
            "collections": self.groups.get("collections", []),
            "agent_groups": self.agent_groups,
        }
        from luxai.atomic_io import atomic_write_text
        atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2))  # audit #12

    def _change(self, update):
        """Commit related library changes together; failed saves keep the UI honest."""
        if getattr(self, "_batching", False):
            return update()
        fields = ("custom", "disabled_builtins", "builtin_overrides", "deleted_builtins", "groups", "agent_groups")
        previous = {name: deepcopy(getattr(self, name)) for name in fields}
        try:
            self._batching = True
            result = update()
            self._persist()
            return result
        except Exception:
            for name, value in previous.items():
                setattr(self, name, value)
            raise
        finally:
            self._batching = False
            self._revision = getattr(self, "_revision", 0) + 1

    def groups_for(self, agent=False):
        return self.agent_groups if agent else self.groups

    def add_group(self, name, kind="folders", *, agent=False):
        if kind not in ("folders", "collections"):
            raise ValueError("Unsupported group type")
        name = str(name).strip()
        if not 1 <= len(name) <= 60 or any(ord(char) < 32 for char in name):
            raise ValueError("Invalid group name")
        groups = self.groups_for(agent)
        if name in groups[kind]:
            return False
        if any(existing.casefold() == name.casefold()
               for names in groups.values() for existing in names):
            raise ValueError("Group already exists")
        if len(groups[kind]) >= 100:
            raise ValueError("Too many groups")
        self._change(lambda: groups[kind].append(name))
        return True

    def rename_group(self, name, new_name, kind="folders", *, agent=False):
        groups = self.groups_for(agent)
        if kind not in ("folders", "collections") or name not in groups[kind]:
            raise ValueError("Unknown group")
        new_name = str(new_name).strip()
        if not 1 <= len(new_name) <= 60 or any(ord(char) < 32 for char in new_name):
            raise ValueError("Invalid group name")
        if name == new_name:
            return False
        original_index = groups[kind].index(name)
        if any(existing.casefold() == new_name.casefold()
               for group_kind, names in groups.items()
               for index, existing in enumerate(names)
               if (group_kind, index) != (kind, original_index)):
            raise ValueError("Group already exists")
        def update():
            groups[kind][groups[kind].index(name)] = new_name
            for record in self.custom + list(self.builtin_overrides.values()):
                if record["category"] == name and is_agent_command(record) == agent:
                    record["category"] = new_name
        self._change(update)
        return True

    def remove_group(self, name, kind="folders", *, agent=False):
        """Remove a personal folder while keeping every command it contained."""
        groups = self.groups_for(agent)
        if kind not in ("folders", "collections") or name not in groups[kind]:
            raise ValueError("Unknown group")
        def update():
            groups[kind].remove(name)
            if not any(name in names for names in groups.values()):
                for record in self.custom + list(self.builtin_overrides.values()):
                    if record["category"] == name and is_agent_command(record) == agent:
                        record["category"] = "Команды агента" if agent else "Мои команды"
        self._change(update)

    def entries(self, *, _for_match=False):
        # The editor and execution queue own their copies. Matching only reads the snapshot.
        snapshot = self._validated_entries()
        return snapshot if _for_match else deepcopy(snapshot)

    def _validated_entries(self):
        revision = self.fingerprint()
        cached = getattr(self, "_validated", None)
        batching = getattr(self, "_batching", False)
        if not batching and cached and cached[0] == revision:
            return cached[1]
        result = []
        for original in BUILTINS:
            identifier = original["id"]
            if identifier in self.deleted_builtins:
                continue
            item = checked_command(self.builtin_overrides.get(identifier, original), builtin=True)
            item["customized"] = identifier in self.builtin_overrides
            item["enabled"] = identifier not in self.disabled_builtins and item["enabled"]
            result.append(item)
        result.extend(deepcopy(self.custom))
        if not batching and self.fingerprint() == revision:
            self._validated = (revision, result)
        return result

    def _blocked_entries(self, entries):
        """Include historical presets so fuzzy matching cannot restore them."""
        blocked = [dict(item, enabled=True, voice_enabled=True) for item in entries
                   if not item.get("enabled", True) or not item.get("voice_enabled", True)]
        blocked.extend(dict(original, enabled=True, voice_enabled=True) for original in BUILTINS
                       if original["id"] in self.deleted_builtins or original["id"] in self.builtin_overrides)
        return blocked

    def _match_trigger(self, entries, spelling, source):
        """Return an exact command or a unique keyboard variant, plus any fallback blockers."""
        variants = {}
        for item in sorted(entries, key=lambda entry: entry["builtin"]):
            quality = _phrase_quality(item, spelling, source)
            if quality == 2:
                return dict(item), False, []
            if quality:
                variants[item["id"]] = item
        blocked = self._blocked_entries(entries) if source == "voice" else []
        if len(variants) > 1 or any(item["id"] not in variants and _phrase_quality(item, spelling, source)
                                    for item in blocked):
            return None, True, blocked
        if variants:
            return dict(next(iter(variants.values()))), False, blocked
        return None, False, blocked

    def match(self, spoken, prefix="Jarvis", *, source="voice", sensitivity=100, paraphrases=False):
        spelling = _spelling(strip_wake_name(spoken, prefix))
        if not spelling or len(spelling) > 1000:
            return None
        entries = self.entries(_for_match=True)
        exact, blocked_match, blocked = self._match_trigger(entries, spelling, source)
        if exact or blocked_match:
            return deepcopy(exact)
        ranked = []
        for item, disabled in [(entry, False) for entry in entries] + [(entry, True) for entry in blocked]:
            score = _recognition_score(item, spoken, prefix, sensitivity, paraphrases, source=source)
            if score:
                ranked.append((score, item, disabled))
        ranked.sort(key=lambda result: result[0], reverse=True)
        if ranked:
            score, best, disabled = ranked[0]
            # Approximate ties never inherit custom/default ordering. Require
            # a clear winner, including disabled commands in the comparison.
            if not disabled and not any(other["id"] != best["id"] or is_disabled
                                        for other_score, other, is_disabled in ranked[1:]
                                        if score - other_score < 0.06):
                return deepcopy(best)
        return None

    def phrase_conflicts(self, identifier):
        """Other enabled commands that answer one of this command's exact phrases (audit 7 #3).

        ``match`` takes the first exact match, so a second command with the same phrase can
        never run. The editor shows these titles right after a save.
        """
        entries = self.entries()
        own = next((item for item in entries if item["id"] == identifier), None)
        if own is None or not own.get("enabled", True):
            return []
        phrases = {normalize_phrase(value) for value in own.get("phrases", []) if isinstance(value, str)} - {""}
        conflicts = []
        for item in entries:
            if item["id"] == identifier or not item.get("enabled", True):
                continue
            other = {normalize_phrase(value) for value in item.get("phrases", []) if isinstance(value, str)}
            if phrases & other:
                conflicts.append(str(item.get("title") or item["id"]))
        return conflicts

    def match_chain(self, spoken, prefix="Jarvis", connectors=("и затем", "потом", "and then", "apoi"),
                    *, sensitivity=100, paraphrases=False):
        """Resolve an entire saved-command chain before running any member."""
        whole = self.match(spoken, prefix, sensitivity=sensitivity, paraphrases=paraphrases)
        if whole is not None:
            return [whole]
        text = strip_wake_name(spoken, prefix)
        separators = [re.escape(str(value).strip()) for value in connectors if str(value).strip()]
        if not separators:
            return []
        parts = [part.strip() for part in re.split(r"\s+(?:" + "|".join(separators) + r")\s+", text, flags=re.I)]
        if not 2 <= len(parts) <= 8 or not all(parts):
            return []
        matched = [self.match(part, "", sensitivity=sensitivity, paraphrases=paraphrases) for part in parts]
        if any(item is None or not item.get("allow_chaining", True) for item in matched):
            return []
        return matched

    def chain_blocked(self, spoken, prefix="Jarvis", connectors=("и затем", "потом"),
                      *, sensitivity=100, paraphrases=False):
        """Reject compounds containing a saved command that forbids chaining."""
        if self.match(spoken, prefix, sensitivity=sensitivity, paraphrases=paraphrases) is not None:
            return False
        separators = [re.escape(str(value).strip()) for value in connectors if str(value).strip()]
        if not separators:
            return False
        parts = [value.strip() for value in re.split(
            r"\s+(?:" + "|".join(separators) + r")\s+",
            strip_wake_name(spoken, prefix), flags=re.I,
        )]
        if len(parts) < 2:
            return False
        return any((entry := self.match(part, "", sensitivity=sensitivity, paraphrases=paraphrases)) is not None
                   and not entry.get("allow_chaining", True) for part in parts)

    def disabled_match(self, spoken, prefix="Jarvis", *, sensitivity=100, paraphrases=False):
        """Do not resurrect disabled, deleted or replaced phrases via native/AI routing."""
        # Both matchers reject a phrase over 1000 characters. Avoid rebuilding
        # the entire library twice for the same long file payload on the UI thread.
        spelling = _spelling(strip_wake_name(spoken, prefix))
        if not spelling or len(spelling) > 1000:
            return False
        exact, blocked_match, blocked = self._match_trigger(self.entries(_for_match=True), spelling, "voice")
        if exact or blocked_match:
            return blocked_match
        return any(_recognition_score(item, spoken, prefix, sensitivity, paraphrases) for item in blocked)

    def save_command(self, raw):
        data = dict(raw)
        if not data.get("id"):
            data["id"] = "user_" + uuid.uuid4().hex[:16]
        identifier = data["id"]
        builtin = isinstance(identifier, str) and identifier in {item["id"] for item in BUILTINS}
        if isinstance(identifier, str) and identifier.startswith("built_") and not builtin:
            raise ValueError("Unknown built-in command")
        data["builtin"] = False
        validated = checked_command(data, builtin=builtin)
        if builtin:
            if identifier in self.deleted_builtins:
                raise ValueError("Command was deleted")
            def update_builtin():
                self.builtin_overrides[identifier] = validated
                if validated["enabled"]:
                    self.disabled_builtins.discard(identifier)
                else:
                    self.disabled_builtins.add(identifier)
            self._change(update_builtin)
            return dict(deepcopy(validated), customized=True)
        existing = next((i for i, x in enumerate(self.custom) if x["id"] == validated["id"]), None)
        if existing is None:
            if len(self.custom) >= MAX_USER_COMMANDS:
                raise ValueError("Too many custom commands")
            self._change(lambda: self.custom.append(validated))
        else:
            self._change(lambda: self.custom.__setitem__(existing, validated))
        return deepcopy(validated)

    # Retain old integrations while allowing the same editor to save presets.
    save_custom = save_command
    upsert = save_command

    def save_commands(self, records):
        """Validate/save a folder edit or clone as a single recoverable change."""
        if not isinstance(records, (list, tuple)) or len(records) > len(BUILTINS) + MAX_USER_COMMANDS:
            raise ValueError("Invalid command list")
        return self._change(lambda: [self.save_command(record) for record in records])

    def set_enabled(self, identifier, enabled):
        self.set_group_enabled([identifier], enabled)

    def set_group_enabled(self, identifiers, enabled):
        identifiers = set(identifiers)
        entries = {item["id"]: item for item in self.entries()}
        if not identifiers.issubset(entries):
            raise ValueError("Unknown command")
        def update():
            for identifier in identifiers:
                if entries[identifier]["builtin"]:
                    if enabled:
                        self.disabled_builtins.discard(identifier)
                    else:
                        self.disabled_builtins.add(identifier)
                    if identifier in self.builtin_overrides:
                        self.builtin_overrides[identifier]["enabled"] = bool(enabled)
                else:
                    next(item for item in self.custom if item["id"] == identifier)["enabled"] = bool(enabled)
        self._change(update)

    def remove_command(self, identifier):
        if identifier not in {item["id"] for item in self.entries()}:
            raise ValueError("Command not found")
        def update():
            if identifier in {item["id"] for item in BUILTINS}:
                self.deleted_builtins.add(identifier)
                self.builtin_overrides.pop(identifier, None)
                self.disabled_builtins.discard(identifier)
            else:
                self.custom = [item for item in self.custom if item["id"] != identifier]
        self._change(update)

    remove_custom = remove_command
    delete = remove_command

    def remove_commands(self, identifiers):
        identifiers = tuple(dict.fromkeys(identifiers))
        if not set(identifiers).issubset({item["id"] for item in self.entries()}):
            raise ValueError("Command not found")
        self._change(lambda: [self.remove_command(identifier) for identifier in identifiers])

    def learn(self, phrase, plan, *, success: bool):
        """Record successful, verified commands; never store arbitrary AI scripts."""
        if not success or not isinstance(plan, dict):
            return None
        action = plan.get("action")
        if action not in {"open_app", "launch_game", "steam_verified"}:
            return None
        phrase = str(phrase or "").strip()
        if not phrase or len(phrase) > 120 or self.match(phrase):
            return None
        target = str(plan.get("target", ""))
        title = target if action != "launch_game" else GAMES.get(target, ("", target))[1]
        raw = {
            "id": "learned_" + uuid.uuid4().hex[:16],
            "category": "Выученные команды",
            "title": title,
            "action": action,
            "target": target,
            "appid": plan.get("appid") if action == "steam_verified" else None,
            "phrases": [strip_wake_name(phrase)],
            "enabled": True,
            "learned": True,
        }
        try:
            return self.save_custom(raw)
        except (ValueError, OSError):
            return None
