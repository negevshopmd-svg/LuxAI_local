"""Office shortcuts operate only in the verified desktop Office window."""
from __future__ import annotations

import re
import unicodedata

import psutil

from luxai import keys
from luxai.default_office_commands import OFFICE_SHORTCUTS
from luxai.screen_interact import _foreground_hwnd, _valid_external_window
from luxai.window_tools import bring_to_front
from luxai.windows_shortcuts import external_target

_EXECUTABLE = {"word": "winword.exe", "excel": "excel.exe", "powerpoint": "powerpnt.exe"}

_DRAFT_VERB = re.compile(r"^(?:(?:please|te rog|пожалуйста)\s+)?"
                        r"(?:create|draft|write|make|prepare|generate|creeaza|redacteaza|scrie|fa|"
                        r"pregateste|genereaza|создай|напиши|сделай|подготовь|сгенерируй)\b")
_FORMAT_WORDS = {
    "docx": re.compile(r"\b(?:word|ворд\w*|docx)\b"),
    "xlsx": re.compile(r"\b(?:excel|эксел\w*|xlsx)\b"),
    "pptx": re.compile(r"\b(?:power\s*point|пауэр\s*поинт|pptx)\b"),
}
_FILE_WORDS = re.compile(r"\b(?:document\w*|workbook|spreadsheet|presentation|slides|file|"
                         r"letter|report|essay|scrisoar\w*|eseu|raport\w*|registr\w*|foaie|tabel\w*|prezentar\w*|diapoziti\w*|"
                         r"fisier\w*|письмо|документ\w*|таблиц\w*|книг\w*|презентац\w*|файл\w*)\b")


def office_draft_kind(text, prefix="Jarvis"):
    """Recognize only requests to create a file with an explicit Office format."""
    accents = str.maketrans("ăâîșşțţ", "aaisstt")
    phrase = unicodedata.normalize("NFKC", text).casefold().translate(accents)
    prefix = unicodedata.normalize("NFKC", prefix).casefold().translate(accents).strip()
    names = "|".join(re.escape(name) for name in (prefix, "jarvis", "джарвис", "жарвис") if name)
    phrase = re.sub(rf"^(?:{names})[,:\s]+", "", phrase.strip())
    if not _DRAFT_VERB.match(phrase):
        return None
    head = re.split(r"\b(?:despre|about|про|на тему)\b|[:\n]", phrase, maxsplit=1)[0][:150]
    if re.search(r"\b(?:attached|atasat\w*|прикрепл\w*)\b", head):
        return None
    hits = [kind for kind, pattern in _FORMAT_WORDS.items() if pattern.search(head)]
    if len(hits) == 1 and (_FILE_WORDS.search(head) or re.search(r"\b(?:docx|xlsx|pptx)\b", head)):
        return hits[0]
    return None


def perform_office_shortcut(target, preferred_hwnd=0):
    if target not in OFFICE_SHORTCUTS:
        raise ValueError("Неизвестная команда Microsoft Office.")
    app = target.partition(":")[0]
    hwnd, pid = external_target(preferred_hwnd)
    try:
        matches = psutil.Process(pid).name().casefold() == _EXECUTABLE[app]
    except (psutil.Error, OSError):
        matches = False
    if not matches:
        raise OSError("Выберите окно нужного приложения Microsoft Office.")
    if _foreground_hwnd() != hwnd and not bring_to_front(hwnd):
        raise OSError("Не удалось активировать целевое окно.")
    keys.release_modifiers(include_ctrl=True)
    if _valid_external_window(hwnd)[0] != pid or _foreground_hwnd() != hwnd:
        raise OSError("Активное окно изменилось.")
    keys.press(*OFFICE_SHORTCUTS[target])
    return "Команда передана Microsoft Office."
