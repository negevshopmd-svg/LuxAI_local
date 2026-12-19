"""Qt-free cleanup planning, file operations, snippets and break messages."""
from __future__ import annotations

import ctypes
import datetime as _dt
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path


# --- pure helpers ----------------------------------------------------------

CLEANUP_GROUPS = {
    "images": ({".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg", ".tif", ".tiff", ".ico"},
               {"ru": "Картинки", "en": "Images", "ro": "Imagini"}),
    "video": ({".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v"},
              {"ru": "Видео", "en": "Video", "ro": "Video"}),
    "music": ({".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus"},
              {"ru": "Музыка", "en": "Music", "ro": "Muzică"}),
    "documents": ({".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf", ".odt",
                   ".ods", ".csv", ".epub", ".djvu", ".fb2"},
                  {"ru": "Документы", "en": "Documents", "ro": "Documente"}),
    "archives": ({".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"},
                 {"ru": "Архивы", "en": "Archives", "ro": "Arhive"}),
    "installers": ({".exe", ".msi", ".msix", ".appx", ".msixbundle"},
                   {"ru": "Установщики", "en": "Installers", "ro": "Instalatoare"}),
}
_PARTIAL = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}
_SKIP_NAMES = {"desktop.ini", "thumbs.db"}


@dataclass(frozen=True)
class CleanupStep:
    source: Path
    target: Path | None  # None means "send to Recycle Bin"
    group: str
    identity: tuple = ()  # (device, inode, size, mtime) seen when planned — audit 7 #19


def _identity_now(path: Path) -> tuple:
    info = os.lstat(path)
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _bound_rename(step: CleanupStep, destination: Path) -> None:
    """Rename the source (one atomic step, same volume) and confirm that what moved IS the planned file;
    otherwise put it back. Recheck 0.4.3r #3: the move itself is bound to the confirmed identity, so a
    file swapped in after the last check is never moved or trashed."""
    os.rename(step.source, destination)
    if step.identity and _identity_now(destination) != step.identity:
        if not step.source.exists():
            os.rename(destination, step.source)
        raise OSError("changed after confirmation — skipped")


def _still_planned_file(step: CleanupStep) -> bool:
    """Right before moving / trashing: the SAME regular file, not a link or junction put there since the
    plan was confirmed (audit 7 #19, TOCTOU)."""
    import stat as _stat
    try:
        info = os.lstat(step.source)
    except OSError:
        return False
    if not _stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:  # reparse point
        return False
    if step.identity and (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != step.identity:
        return False
    try:
        return step.source.parent.resolve(strict=True) == Path(os.path.realpath(step.source)).parent
    except OSError:
        return False


def downloads_folder() -> Path:
    """The user's real Downloads known folder (it can be relocated)."""
    if sys.platform == "win32":
        try:
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

            folder = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            pointer = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder), 0, None, ctypes.byref(pointer)) == 0:
                try:
                    return Path(pointer.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(pointer)
        except (OSError, AttributeError, ValueError):
            pass
    return Path.home() / "Downloads"


def plan_cleanup(folder: Path, *, min_age_days: int, installer_trash_days: int,
                 language: str = "ru", now: float | None = None) -> list[CleanupStep]:
    """Plan moving top-level files of ``folder`` into typed subfolders.

    Only regular top-level files are considered: folders, hidden files,
    partial downloads and files younger than ``min_age_days`` are left alone.
    """
    now = time.time() if now is None else now
    folder = Path(folder)
    steps = []
    try:
        entries = sorted(folder.iterdir(), key=lambda item: item.name.casefold())
    except OSError:
        return []
    for entry in entries:
        name = entry.name
        suffix = entry.suffix.casefold()
        if name.startswith(".") or name.casefold() in _SKIP_NAMES or suffix in _PARTIAL:
            continue
        try:
            # Recheck 0.4.3r #3: ONE lstat gives the type, the age AND the identity. Two separate reads let a
            # file swapped in between be planned with the old file's age and its own identity, so the check
            # right before the move passed for a new file.
            info = os.lstat(entry)
        except OSError:
            continue
        import stat as _stat
        if not _stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            continue  # not a regular file: a folder, a link or a junction
        age_days = (now - info.st_mtime) / 86400
        identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        if age_days < min_age_days:
            continue
        group = next((key for key, (suffixes, _) in CLEANUP_GROUPS.items() if suffix in suffixes), "")
        if not group:
            continue
        if group == "installers" and installer_trash_days > 0 and age_days >= installer_trash_days:
            steps.append(CleanupStep(entry, None, group, identity))
            continue
        label = CLEANUP_GROUPS[group][1].get(language) or CLEANUP_GROUPS[group][1]["ru"]
        steps.append(CleanupStep(entry, folder / label / name, group, identity))
    return steps


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(1, 1000):
        candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
        if not candidate.exists():
            return candidate
    raise OSError("Слишком много файлов с одинаковым именем.")


def run_cleanup(steps: list[CleanupStep], *, trash=None) -> tuple[int, int, list[str]]:
    """Execute a plan. Returns (moved, trashed, errors)."""
    if trash is None:
        from send2trash import send2trash as trash
    moved = trashed = 0
    errors = []
    for step in steps:
        try:
            if not step.source.is_file():
                continue
            if not _still_planned_file(step):
                errors.append(f"{step.source.name}: changed after confirmation — skipped")
                continue
            if step.target is None:
                # Into a private folder beside it first (the Recycle Bin keeps the original name).
                holding = step.source.parent / f".jarvis-cleanup-{uuid.uuid4().hex[:8]}"
                holding.mkdir()
                staged = holding / step.source.name
                try:
                    _bound_rename(step, staged)
                    try:
                        trash(str(staged))
                    except Exception:
                        if staged.exists() and not step.source.exists():
                            os.rename(staged, step.source)  # the Recycle Bin refused: back where it was
                        raise
                    trashed += 1
                finally:
                    try:
                        holding.rmdir()  # only when empty
                    except OSError:
                        pass
            else:
                step.target.parent.mkdir(parents=True, exist_ok=True)
                _bound_rename(step, unique_path(step.target))
                moved += 1
        except Exception as error:  # one locked file must not stop the rest
            errors.append(f"{step.source.name}: {error}")
    return moved, trashed, errors


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".ico"}


def convert_image(source: Path, fmt: str, *, quality: int = 85, max_side: int = 0) -> Path:
    """Write a converted copy next to ``source``; never overwrite anything."""
    from PIL import Image

    fmt = fmt.lower()
    if fmt not in {"png", "jpg", "webp", "ico", "pdf"}:
        raise ValueError("Неподдерживаемый формат.")
    source = Path(source)
    with Image.open(source) as opened:
        image = opened.copy()
    if max_side and max(image.size) > max_side:
        image.thumbnail((max_side, max_side))
    target = unique_path(source.with_name(f"{source.stem}{'_' + fmt if source.suffix.lower().lstrip('.') == fmt else ''}.{fmt}"))
    if fmt in {"jpg", "pdf"} and image.mode not in ("RGB", "L"):
        background = Image.new("RGB", image.size, "white")
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    if fmt == "jpg":
        image.save(target, "JPEG", quality=int(quality), optimize=True)
    elif fmt == "webp":
        image.save(target, "WEBP", quality=int(quality))
    elif fmt == "ico":
        sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= max(image.size)] or [(16, 16)]
        image.save(target, "ICO", sizes=sizes)
    elif fmt == "pdf":
        image.save(target, "PDF", resolution=150.0)
    else:
        image.save(target, "PNG", optimize=True)
    return target


_SECRET_TOKEN = re.compile(r"^[A-Za-z0-9_\-+/=.:]{16,200}$")


def looks_secret(value: str) -> bool:
    """Heuristic: one-time codes, tokens and password-like single words."""
    value = str(value or "").strip()
    if not value or "\n" in value or " " in value:
        return False
    if re.fullmatch(r"\d{5,8}", value):
        return True
    if value.lower().startswith(("sk-", "ghp_", "github_pat_", "xox", "aiza")):
        return True
    if _SECRET_TOKEN.fullmatch(value) and not value.lower().startswith(("http://", "https://", "www.")):
        classes = sum(bool(re.search(pattern, value)) for pattern in (r"[a-z]", r"[A-Z]", r"\d", r"[_\-+/=.:]"))
        return classes >= 3
    if 8 <= len(value) <= 40 and re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) \
            and re.search(r"\d", value) and re.search(r"[^A-Za-z0-9]", value):
        return True
    return False


def expand_snippet(body: str, now: _dt.datetime | None = None) -> str:
    now = now or _dt.datetime.now()
    replacements = {
        "{дата}": now.strftime("%d.%m.%Y"), "{date}": now.strftime("%d.%m.%Y"), "{data}": now.strftime("%d.%m.%Y"),
        "{время}": now.strftime("%H:%M"), "{time}": now.strftime("%H:%M"), "{ora}": now.strftime("%H:%M"),
    }
    for key, value in replacements.items():
        body = body.replace(key, value)
    return body


BREAK_KINDS = ("eyes", "stretch", "water")
BREAK_IDLE_RESET = 5 * 60   # away this long = a break, counting starts over
BREAK_ACTIVE_IDLE = 60      # no input for a minute: time stops counting
BREAK_SNOOZE = 10 * 60
BREAK_RESUME_DELAY = 30     # a delayed reminder comes 30 s after a game/call ends


def break_title(kind: str, language: str) -> str:
    titles = {"eyes": ("Глаза — правило 20-20-20", "Eyes — the 20-20-20 rule", "Ochi — regula 20-20-20"),
              "stretch": ("Разминка", "Stretch", "Întinderi"), "water": ("Вода", "Water", "Apă")}[kind]
    return dict(zip(("ru", "en", "ro"), titles)).get(language, titles[0])


def break_message(kind: str, language: str) -> str:
    messages = {
        "eyes": {"ru": "Пора дать глазам отдых: 20 секунд смотрите на что-нибудь вдали.",
                 "en": "Time to rest your eyes: look at something far away for 20 seconds.",
                 "ro": "E timpul să-ți odihnești ochii: privește ceva departe timp de 20 de secunde."},
        "water": {"ru": "Выпейте немного воды.", "en": "Have a little water.", "ro": "Bea puțină apă."},
        "stretch": {"ru": "Встаньте и разомнитесь пару минут.", "en": "Stand up and stretch for a couple of minutes.",
                    "ro": "Ridică-te și întinde-te câteva minute."},
    }
    return messages[kind].get(language) or messages[kind]["ru"]
