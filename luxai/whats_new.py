"""«Что нового» inside Jarvis (0.4.5r): the release notes of every version, in the interface language.

The notes are the ones the user's installation already has: README_RU.txt / README_EN.txt / README_RO.txt,
one «0.4.5q: …» paragraph per version. When each version came out and whether it was a big update or a
set of fixes comes from ``luxai/assets/release_dates.json``, written at release time from the git history
(``write_dates`` is called by tests/build_runtime_manifest.py). Nothing is downloaded.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATES_FILE = Path(__file__).resolve().parent / "assets" / "release_dates.json"
README = {"ru": "README_RU.txt", "en": "README_EN.txt", "ro": "README_RO.txt"}
VERSION = re.compile(r"^(\d+\.\d+\.\d+[a-z]?)(?::|\s+[—–])\s+(.*)$")
VERSION_IN_TEXT = re.compile(r"\b(\d+\.\d+\.\d+[a-z]?)\b")


@dataclass(frozen=True)
class Release:
    version: str
    title: str
    body: str
    published: date | None
    major: bool


def read_notes(language: str, root: Path = ROOT) -> list[tuple[str, str]]:
    """[(version, text)] from the README of ``language``, newest first; a note ends at an empty line."""
    path = root / README.get(language, README["ru"])
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    notes: list[list] = []
    current = None
    for line in lines:
        stripped = line.strip()
        match = VERSION.match(stripped)
        if match:
            current = [match.group(1), [match.group(2).strip()]]
            notes.append(current)
        elif current is not None and stripped:
            current[1].append(stripped)
        else:
            current = None  # an empty line (or text before the first note) ends a note
    result, seen = [], set()
    for version, parts in notes:
        text = " ".join(parts).strip()
        if text and version not in seen:
            seen.add(version)
            result.append((version, text))
    return result


def split_title(version: str, text: str) -> tuple[str, str]:
    """«Остров снова показывает видео на паузе: другое…» → (title, the rest).

    The first clause becomes the title when it is short and whole (brackets and quotes closed); otherwise
    the card is titled «Jarvis 0.4.5q» and the whole note is its text."""
    for match in re.finditer(r"(?<!\d)[:.](?=\s)", text):
        head = text[:match.start()].strip()
        if not 10 <= len(head) <= 90:
            break
        if head.count("(") == head.count(")") and head.count("«") == head.count("»"):
            rest = text[match.end():].strip()
            if rest:
                return head, rest[:1].upper() + rest[1:]
            break
    return f"Jarvis {version}", text


def load_dates(path: Path = DATES_FILE) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def releases(language: str, root: Path = ROOT, dates: dict | None = None) -> list[Release]:
    dates = load_dates() if dates is None else dates
    items = []
    for version, text in read_notes(language, root):
        info = dates.get(version) if isinstance(dates.get(version), dict) else {}
        try:
            published = date.fromisoformat(str(info.get("date", "")))
        except ValueError:
            published = None
        title, body = split_title(version, text)
        kind = info.get("kind")
        major = kind == "feat" if kind else len(text) > 260  # not committed yet: a long note is a big one
        items.append(Release(version, title, body, published, major))
    return items


# ---- release time: when each version came out (git), kept in a small file that ships with Jarvis ----

def dates_from_git(root: Path = ROOT) -> dict:
    """{version: {"date": "YYYY-MM-DD", "kind": "feat"|"fix"}} from the commit subjects («feat: 0.4.5n …»)."""
    output = subprocess.check_output(["git", "log", "--format=%H|%cs|%s"], cwd=root).decode("utf-8", "replace")
    result: dict = {}
    for line in output.splitlines():
        commit, _, rest = line.partition("|")
        day, _, subject = rest.partition("|")
        match = VERSION_IN_TEXT.search(subject)
        if not match:
            continue
        kind = "feat" if subject.startswith("feat") else "fix"
        # The screenshot build was relabelled as 0.4.7. Do not give the new
        # 0.4.7a release its predecessor's date and feature classification.
        version = "0.4.7" if commit == "17b07ec5e3140bbe75eccaa53692fc802066ec63" else match.group(1)
        result[version] = {"date": day, "kind": kind}  # oldest commit wins
    return result


def dates_from_changelog(text: str) -> dict:
    """Older versions released before the commit subjects named them: «## 0.4.2n — … (2026-11-19)»."""
    result = {}
    for match in re.finditer(r"^## (\d+\.\d+\.\d+[a-z]?)\b.*?\((\d{4}-\d{2}-\d{2})\)\s*$", text, flags=re.MULTILINE):
        result.setdefault(match.group(1), {"date": match.group(2)})  # the kind only git knows
    return result


def write_dates(root: Path = ROOT, path: Path = DATES_FILE) -> int:
    data = dates_from_changelog((root / "CHANGELOG.md").read_text(encoding="utf-8")) \
        if (root / "CHANGELOG.md").is_file() else {}
    for version, info in dates_from_git(root).items():
        data[version] = info
    try:  # the version being released now has no commit yet: today
        current = (root / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        current = ""
    if current and current not in data:
        data[current] = {"date": date.today().isoformat()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(data)


# ---- how a date is written ----

MONTHS = {
    "ru": ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
           "ноября", "декабря"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
    "ro": ("ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
           "octombrie", "noiembrie", "decembrie"),
}
WEEKDAYS = {"ru": ("пн", "вт", "ср", "чт", "пт", "сб", "вс"),
            "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
            "ro": ("lun.", "mar.", "mie.", "joi", "vin.", "sâm.", "dum.")}


def format_day(day: date | None, language: str, today: date | None = None) -> str:
    if day is None:
        return ""
    language = language if language in MONTHS else "ru"
    today = today or date.today()
    month = MONTHS[language][day.month - 1]
    weekday = WEEKDAYS[language][day.weekday()]
    text = f"{weekday}, {month} {day.day}" if language == "en" else f"{weekday}, {day.day} {month}"
    return text + (f" {day.year}" if day.year != today.year else "")
