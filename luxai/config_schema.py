"""The known config.json fields and how they are checked (moved out of main.py in 0.4.4m, audit 8 #12).

The main window AND the voice engine (which re-reads config.json before every answer) use the same rules,
so a list as the language, a text volume or a JSON list as the root can no longer stop the voice.
"""
from __future__ import annotations

# Audit 2 #21: the root being an object is not enough — one wrong value (a text volume, a list as the
# language) stopped settings, the launcher message or the confirmation dialog. Known fields are checked
# on load: numbers are clamped into their range, values of the wrong type are dropped (the default
# applies), and the original file is copied aside once, with the corrected keys named.
_BOOL_FIELDS = (
    "check_updates_automatically",
    "tts_enabled", "microphone_enabled", "fast_voice", "prefix_enabled", "online_agent_enabled", "run_as_admin",
    "minimize_to_tray", "autostart_windows", "ui_animations", "always_on_top", "confirm_all_actions",
    "understand_paraphrases", "local_llm_fallback_enabled", "ui_sidebar_collapsed",
)
_TEXT_FIELDS = (
    "wake_prefix", "ui_accent", "online_provider", "language", "ui_theme", "ui_background", "whisper_model",
    "tesseract_path", "llm_model_path", "whisper_model_path", "online_model", "microphone_name",
    "weather_city", "voice_id", "ui_font_family", "online_custom_url", "voice_engine", "response_language",
    "listen_mode", "listen_hotkey", "fish_voice_id",
    # every phrase list and device field the settings window puts into a text box (audit 3 #6)
    "command_chain_words", "command_stop_phrases", "confirm_no_words", "confirm_yes_words",
    "microphone_off_phrases", "prefix_mode_phrases", "quiet_mode_phrases", "microphone_hostapi",
)
_PHRASE_LIST_FIELDS = frozenset((
    "command_chain_words", "command_stop_phrases", "confirm_no_words", "confirm_yes_words",
    "microphone_off_phrases", "prefix_mode_phrases", "quiet_mode_phrases",
))
_NUMBER_FIELDS = {  # name: (kind, lowest, highest)
    "voice_volume": (int, 0, 100), "voice_speed": (float, 0.7, 1.4), "confirmation_timeout": (int, 5, 180),
    "whisper_beam_size": (int, 1, 10), "recognition_sensitivity": (int, 0, 100),
    "microphone_sensitivity": (float, 0.5, 3.0), "speech_pause_seconds": (float, 1.2, 4.0),
    "online_timeout": (int, 35, 120), "ui_transparency": (int, 0, 35), "microphone_device": (int, -1, 1000),
}
_DICT_FIELDS = ("extensions", "extensions_meta")
_CHOICE_FIELDS = {"ui_language": ("ru", "ro", "en"), "permission_mode": ("ask", "auto", "full")}


def validate_config(data: dict) -> list[str]:
    """Fix wrong field values IN PLACE; returns the names of the keys that were corrected."""
    fixed = []
    for name in _BOOL_FIELDS:
        if name in data and not isinstance(data[name], bool):
            data.pop(name)
            fixed.append(name)
    for name in _TEXT_FIELDS:
        # audit 7 #12: a phrase list set to null passed and later crashed on .split(); its default applies
        null_list = data.get(name, "") is None and name in _PHRASE_LIST_FIELDS
        if name in data and (null_list or (data[name] is not None and not isinstance(data[name], str))):
            data.pop(name)
            fixed.append(name)
    for name, (kind, lowest, highest) in _NUMBER_FIELDS.items():
        if name not in data:
            continue
        value = data[name]
        try:
            if isinstance(value, bool):
                raise ValueError
            number = kind(float(value))
            if number != number or number in (float("inf"), float("-inf")):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            data.pop(name)
            fixed.append(name)
            continue
        clamped = min(highest, max(lowest, number))
        # audit 8 #16: every change is reported — 48.6 → 48 in a whole-number field, and 1.0 → 1 (a float left
        # in an int field compared equal and stayed a float). A whole number in a float field is fine as it is.
        wrong_type = kind is int and type(value) is not int
        if clamped != value or wrong_type:
            data[name] = clamped
            fixed.append(name)
    for name in _DICT_FIELDS:
        if name in data and not isinstance(data[name], dict):
            data.pop(name)
            fixed.append(name)
    for name, choices in _CHOICE_FIELDS.items():
        if name in data and data[name] not in choices:
            data.pop(name)
            fixed.append(name)
    meta = data.get("extensions_meta")
    if isinstance(meta, dict) and "notification_apps" in meta and not isinstance(meta["notification_apps"], list):
        meta.pop("notification_apps")  # audit 7 #11: nested lists are checked too
        fixed.append("extensions_meta.notification_apps")
    return fixed
