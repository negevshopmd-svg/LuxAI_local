"""Small, safe filesystem toolkit for voice commands.

No arbitrary shell, no delete/overwrite, no absolute user/model supplied paths.
Writes are restricted to top-level Desktop/Documents/Downloads (or the user's
OneDrive Desktop if Windows redirected it). Every write requires approval in
LocalAgent; filename validation is rechecked at the filesystem boundary.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ALLOWED_LOCATIONS = ("desktop", "documents", "downloads")
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".log", ".html", ".htm"}
DEFAULT_FILE = "Новый файл.txt"
DEFAULT_FOLDER = "Новая папка"

# Placement is a clause, not any mention of "documents" in a filename. Keep
# this shared by open and rename so a requested folder never becomes part of
# the basename or silently redirects an operation to Desktop.
_FILE_LOCATION = (
    r"(?:"
    r"(?P<desktop>на\s+рабоч(?:ем|ий)\s+стол(?:е|а)|"
    r"с\s+рабоч(?:его|ем)\s+стол(?:а|е)|"
    r"на\s+(?:десктопе|desktop)|с\s+(?:десктопа|desktop)|"
    r"(?:on|from)\s+(?:the\s+)?desktop|(?:de\s+pe|pe|din)\s+(?:desktop|birou))|"
    r"(?P<documents>в\s+(?:папке\s+)?(?:документах|документы)|"
    r"из\s+(?:папки\s+)?документов|"
    r"(?:in|from)\s+(?:the\s+)?documents(?:\s+folder)?|"
    r"(?:din|în|in)\s+(?:(?:folderul|dosarul)\s+)?documente)|"
    r"(?P<downloads>в\s+(?:папке\s+)?(?:загрузках|загрузки)|"
    r"из\s+(?:папки\s+)?загрузок|"
    r"(?:in|from)\s+(?:the\s+)?downloads(?:\s+folder)?|"
    r"(?:din|în|in)\s+(?:(?:folderul|dosarul)\s+)?(?:descărcări|descarcari))"
    r")"
)
_FILE_LOCATION_SUFFIX = re.compile(r"\s+" + _FILE_LOCATION + r"\s*[.!?]*$", re.I)
_FILE_LOCATION_PREFIX = re.compile(_FILE_LOCATION + r"(?=$|[\s,:])", re.I)


def take_file_location(text: str) -> tuple[str, str]:
    """Take a location immediately beside an edit target, never from its literal payload."""
    match = _FILE_LOCATION_PREFIX.match(text)
    if match is None:
        return text, ""
    return text[match.end():].lstrip(" \t\r\n,:"), match.lastgroup


def split_file_location(text: str) -> tuple[str, str]:
    """Separate a supported trailing placement clause from a spoken name."""
    match = _FILE_LOCATION_SUFFIX.search(text)
    if match is None:
        return text, "desktop"
    return text[:match.start()].rstrip(), match.lastgroup


def _windows_folder(location: str) -> Path | None:
    """Follow the Windows shell's Desktop, Documents and Downloads redirects."""
    import ctypes
    import uuid

    ids = {"desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
           "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
           "downloads": "374DE290-123F-4565-9164-39C4925E467B"}
    folder = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(ids[location]).bytes_le)
    pointer = ctypes.c_wchar_p()
    try:
        code = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder), 0, None, ctypes.byref(pointer))
        if code == 0 and pointer.value:
            return Path(pointer.value)
    except (OSError, AttributeError):
        pass
    finally:
        if pointer:
            ctypes.windll.ole32.CoTaskMemFree(pointer)
    return None


def user_folder(location="desktop", home: Path | None = None) -> Path:
    location = str(location or "").lower()
    if location not in ALLOWED_LOCATIONS:
        raise ValueError("Unsupported folder")
    if home is None and os.name == "nt":
        known = _windows_folder(location)
        if known is not None:
            return known
    home = Path(home) if home is not None else Path.home()
    local_name = {"desktop": "Desktop", "documents": "Documents", "downloads": "Downloads"}[location]
    primary = home / local_name
    if primary.is_dir() or location == "downloads":
        return primary
    if home == Path.home():
        for env in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            root = os.getenv(env)
            if root and (Path(root) / local_name).is_dir():
                return Path(root) / local_name
    return primary


def safe_name(name: str, is_folder=False) -> str:
    value = str(name or "").strip().strip("'\"«»“”")
    # Whisper can transcribe the spoken TXT extension in Cyrillic.
    # These are explicit transcription variants, not arbitrary extensions.
    if not is_folder:
        value = re.sub(r"(?i)\.(?:хтмл|хтмель|аштимел|эйчтиэмэл)$", ".html", value)
        value = re.sub(r"(?i)\.(?:текст|тексте|тхт|тиэксти)$", ".txt", value)
    if not value:
        value = DEFAULT_FOLDER if is_folder else DEFAULT_FILE
    if not is_folder and "." not in value:
        value += ".txt"
    if (
        len(value) > 100 or value in (".", "..")
        or any(ord(c) < 32 or c in '/\\<>:"|?*' for c in value)
        or value.endswith((" ", "."))
        or value.casefold().split(".")[0] in {
            "con", "prn", "aux", "nul",
            *(f"com{i}" for i in range(1, 10)),
            *(f"lpt{i}" for i in range(1, 10)),
        }
    ):
        raise ValueError("Unsafe filename")
    if not is_folder and Path(value).suffix.casefold() not in ALLOWED_EXTENSIONS:
        raise ValueError("Only .txt, .md, .csv, .json, .log, .html and .htm files are supported")
    return value


def _unique_name(directory: Path, name: str, *, is_folder=False) -> Path:
    target = directory / name
    if not target.exists():
        return target
    # Never replace an existing file or folder.
    root, suffix = (target.stem, target.suffix) if target.suffix else (target.name, "")
    for n in range(2, 1000):
        tail = f" ({n}){suffix}"
        if len(tail) >= 100 and is_folder:
            tail = f" ({n})"
            root = target.name
        stem = root[:100 - len(tail)].rstrip(" .")
        candidate = directory / safe_name(stem + tail, is_folder=is_folder)
        if not candidate.exists():
            return candidate
    raise FileExistsError("Too many similarly named files")


def creation_limit(name: str, *, local_page=False) -> int:
    # Generated styles and markup count too. Match the readable edit limit for web pages.
    if Path(name).suffix.lower() in (".htm", ".html"):
        from luxai.chat_attachments import MAX_EXTRACTED_CHARS, MAX_LOCAL_PAGE_CHARS
        return MAX_LOCAL_PAGE_CHARS if local_page else MAX_EXTRACTED_CHARS
    return 4096


def create_user_item(action: str, name: str = "", location="desktop", content="", home=None, *, local_page=False, cancelled=None) -> Path:
    if action not in {"create_file", "create_folder"}:
        raise ValueError("Unsupported file operation")
    directory = user_folder(location, home=home)
    # Create destination folder as needed; cannot escape the chosen root.
    directory.mkdir(parents=True, exist_ok=True)
    valid_name = safe_name(name, is_folder=action == "create_folder")
    if directory.is_symlink():
        raise ValueError("Destination is a symlink")
    target = _unique_name(directory, valid_name, is_folder=action == "create_folder")
    if target.is_symlink():
        raise ValueError("Target is a symlink")
    if action == "create_folder":
        target.mkdir(exist_ok=False)
    else:
        content = str(content or "")
        if len(content) > creation_limit(valid_name, local_page=local_page):
            raise ValueError("Text is too long")
        from luxai.atomic_io import create_verified
        create_verified(target, content.encode("utf-8"), cancelled=cancelled)
    return target


def list_user_items(location="desktop", home=None) -> list[str]:
    directory = user_folder(location, home=home)
    if not directory.is_dir():
        return []
    entries = sorted(directory.iterdir(), key=lambda p: p.name.casefold())
    return [entry.name + ("/" if entry.is_dir() else "") for entry in entries[:25]]


_FORMAT = (r"html|htm|хтмл|хтмель|аштимел|эйчтиэмэл|эйч ти эм эл|h t m l|"
           r"txt|тхт|текстовый|text|md|markdown|json|csv|log")
_CREATE = re.compile(
    r"(?:(?:пожалуйста|please|te rog|poți să|poti sa|can you|можешь)[, ]+)*"
    r"(?:создай|создать|сделай|создайте|создавай|create|make|creeaz[ăa]|creezi|f[ăa])\s+"
    r"(?:(?:мне|новый|новую|новое|an?|new|un|o|nou|nouă|noua)\s+)*"
    rf"(?:(?P<format>{_FORMAT})[\s-]+)?"
    r"(?P<item>файл(?:ик)?|file|fi[șs]ier|папк[уа]|директорию|folder|dosar)\b"
    r"(?:\s+(?P<tail>.+))?", re.I)
_NAME_LEAD = re.compile(r"^(?:с именем|под именем|с названием|по имени|назови его|named|called|"
                        r"cu numele|numit|denumit)\s+", re.I)
_LITERAL = re.compile(r"\s+(?:с текстом|с содержимым|cu textul|with (?:the )?text|containing)\s*:?\s+", re.I)


def html_scaffold(name, content=""):
    """An empty user file can be filled later without overwriting prior work."""
    import html
    return ('<!doctype html>\n<html>\n<head>\n  <meta charset="utf-8">\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'  <title>{html.escape(Path(name).stem)}</title>\n</head>\n'
            f'<body>\n  {html.escape(content)}\n</body>\n</html>\n')


def _named_file(command: str) -> str:
    """Allow 'create index.html' without treating a description as a filename."""
    match = re.fullmatch(r"(?:создай|создать|создайте|create|creeaz[ăa])\s+"
                         r"([^\s]+|\"[^\"\n]+\"|«[^»\n]+»|“[^”\n]+”|„[^”\n]+”)", command, re.I)
    if not match:
        return ""
    name = match[1].strip('„”"«»“')
    if "." not in name:
        return ""
    try:
        return safe_name(name)
    except ValueError:
        return ""


def parse_create_request(text: str, prefix="Jarvis") -> dict | None:
    """Match one complete local request. Leave compound tasks and descriptions to the planner."""
    from luxai.fast_intents import strip_wake_name
    command = strip_wake_name(text, prefix, strip_trailing=False)
    command = re.sub(r"(?i)^(создай|создать|сделай|создайте|создавай|create|make|creeaz[ăa])\s+"
                     r"(на рабочем столе|на десктопе|on (?:the )?desktop|pe desktop)\s+",
                     r"\1 ", command)
    # A location in dictated text belongs to the file, not to the command.
    parts = _LITERAL.split(command, maxsplit=1)
    request, place = split_file_location(parts[0])
    content = ""
    if len(parts) == 2:
        content = parts[1].strip()
        quotes = {'"': '"', "«": "»", "“": "”", "„": "”", "'": "'"}
        closing = quotes.get(content[:1])
        if closing:
            quoted, suffix = split_file_location(content)
            if len(quoted) > 1 and quoted.endswith(closing):
                if quoted != content:
                    if request != parts[0] and suffix != place:
                        return None
                    place = suffix
                content = quoted[1:-1]
    request = request.strip(" .!?")
    match = _CREATE.fullmatch(request)
    if not match:
        direct = _named_file(request)
        if not direct:
            return None
        match = _CREATE.fullmatch(f'create file "{direct}"')
    folder = match["item"].casefold() in ("папку", "папка", "директорию", "folder", "dosar")
    tail = (match["tail"] or "").strip()
    fmt = match["format"] or ""
    if not fmt and not folder:
        after = re.fullmatch(rf"(?P<format>{_FORMAT})(?:\s+(?P<name>.+))?", tail, re.I)
        if after:
            fmt, tail = after["format"], after["name"] or ""
    if folder and (fmt or len(parts) > 1):
        return None
    named = bool(_NAME_LEAD.match(tail))
    tail = _NAME_LEAD.sub("", tail)
    quoted = len(tail) > 1 and (tail[0], tail[-1]) in (('"', '"'), ("«", "»"), ("“", "”"), ("'", "'"))
    if not quoted and tail and (re.search(r"\b(?:и|затем|потом|для|чтобы|and|then|for|with|și|si|apoi|pentru|cu|"
                                          r"на|в|on|in|pe|în|с|из|from|de)\b|[;\r\n]", tail, re.I)
                                 or (len(tail.split()) > 1 and "." not in tail and not named and (fmt or len(tail.split()) > 4))):
        return None
    name = tail.strip(" '\"«»“”")
    ext = ""
    if not folder:
        fmt = fmt.casefold()
        ext = {"markdown": "md", "text": "txt", "текстовый": "txt", "тхт": "txt"}.get(fmt, fmt)
        if ext and ext not in ("md", "txt", "log", "csv", "json", "htm"):
            ext = "html"
        if not name:
            name = "index" if ext in ("htm", "html") else Path(DEFAULT_FILE).stem
        if ext and "." not in name:
            name += "." + ext
    try:
        name = safe_name(name, is_folder=folder)
    except ValueError:
        return None
    if not folder and ext and Path(name).suffix.casefold() != "." + ext:
        return None
    if not folder and Path(name).suffix.casefold() in (".html", ".htm"):
        content = html_scaffold(name, content)
    return {"action": "create_folder" if folder else "create_file", "target": name,
            "location": place, "content": content}


def parse_file_intent(text: str) -> dict | None:
    """Recognize short filesystem requests without loading a model."""
    create = parse_create_request(text)
    if create:
        return create
    from luxai.fast_intents import command_text
    text, place = split_file_location(command_text(text, trim_trailing_politeness=False, normalize_unicode=False))
    lowered = text.casefold()

    # Allow bounded offline rename/Recycle Bin workflows, with a real
    # last-created file context. If the command is incomplete, ask for a
    # filename rather than claiming a write happened.
    rename = re.fullmatch(
        r"(?:переименуй|переименовать|переименуйте|rename|redenumește|redenumeste)\b\s+(.+)",
        text, flags=re.IGNORECASE,
    )
    if rename:
        body = re.sub(
            r"^(?:файл|файлик|file|fișierul|fisierul|fișier|fisier)\s+",
            "", rename.group(1), flags=re.IGNORECASE,
        )
        match = re.fullmatch(
            r'''("[^"]+"|'[^']+'|«[^»]+»|“[^”]+”|.+?)\s+(?:в|на|как|to|în|in)\s+(.+?)\s*[.!?]*''',
            body, flags=re.IGNORECASE,
        )
        if not match:
            return None
        original, destination = match.groups()
        original = original.strip(" '\"«»“”")
        # Only a genuine pronoun can refer to the last created item. An
        # explicitly named source must never be replaced by that context.
        pronouns = {
            "его", "её", "ее", "это", "этот", "этот файл", "созданный файл",
            "последний файл", "it", "this file", "that file", "acesta", "acest fișier",
        }
        try:
            if not original:
                return None
            source = "@last" if original.casefold() in pronouns else safe_name(original, is_folder=True)
            target = safe_name(destination.strip(" .,!?:"))
        except ValueError:
            return None
        return {
            "action": "rename_file", "source": source, "target": target,
            "location": place, "content": "",
        }

    # Only an actual pronoun can target the last item. A phrase about
    # deletion, a partial path, or a filename without "file" never implies it.
    trash = re.fullmatch(r"(?:удали|удалить|сотри|удалите|delete|[șs]terge)\s+(.+?)\s*[.!?]*", text, re.I)
    if trash:
        body = trash[1]
        if body.casefold() in {"его", "этот файл", "последний файл", "it", "this file", "that file",
                               "acest fișier", "acest fisier", "fișierul acesta", "fisierul acesta"}:
            source = "@last"
        else:
            candidate = re.sub(r"^(?:файл|(?:the )?file|fi[șs]ierul)\s+", "", body, flags=re.I)
            candidate = candidate.strip(" '\"«»“”")
            if "." not in candidate or re.search(r"\s+(?:и|потом|and|then|[șs]i|apoi)\s+", candidate, re.I):
                return None
            try:
                source = safe_name(candidate)
            except ValueError:
                return None
        return {"action": "trash_file", "source": source, "target": "", "location": place, "content": ""}

    if re.search(r"(?:что|какие)\s+(?:есть\s+)?(?:файлы|файлов|папки)\b|(?:покажи|список)\s+(?:мне\s+)?(?:файлы|файлов|папки)", lowered):
        return {"action": "list_files", "target": "", "location": place, "content": ""}
    # Do not reinterpret an unmatched question, negation or multi-step task as a filename.
    return None


def resolve_user_item(name: str, location="desktop", home=None) -> Path:
    """Resolve an existing top-level file using a basename, never a path."""
    directory = user_folder(location, home=home)
    if not directory.is_dir():
        raise FileNotFoundError(f"Папка {location} отсутствует")
    # safe_name() may add .txt to an extensionless file; this is appropriate
    # for new files, not existing folders. Check both exact names safely.
    checked = safe_name(name, is_folder=True)
    path = directory / checked
    if not path.exists():
        raise FileNotFoundError(f"Не найдено: {checked}")
    if path.is_symlink():
        raise ValueError("Ссылки и ярлыки файлов не изменяются")
    return path


def rename_user_item(source: str, destination: str, location="desktop", home=None) -> Path:
    """Rename only within the same allowed user directory; never overwrite."""
    original = resolve_user_item(source, location, home)
    new_name = safe_name(destination, is_folder=original.is_dir())
    target = original.parent / new_name
    if target == original:
        raise ValueError("Новое имя совпадает с текущим")
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Файл «{target.name}» уже существует")
    original.rename(target)
    if not target.exists() or original.exists():
        raise OSError("Переименование не подтверждено")
    return target


def trash_user_item(name: str, location="desktop", home=None) -> str:
    """Move one user-visible file to Recycle Bin, never permanently delete."""
    original = resolve_user_item(name, location, home)
    if original.is_dir():
        raise ValueError("Удаление папок голосом отключено")
    from send2trash import send2trash
    saved_name = original.name
    send2trash(str(original))
    if original.exists():
        raise OSError("Windows не подтвердил перемещение в корзину")
    return saved_name
