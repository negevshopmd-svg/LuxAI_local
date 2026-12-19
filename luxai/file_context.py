"""Local file selection and recovery. Never infer a writable directory from model output."""
from __future__ import annotations

import json
from pathlib import Path
import re

from luxai import chat_attachments as attachments
from luxai import file_actions as files


def selected_file(path):
    path = Path(path)
    if (not path.is_absolute() or ".." in path.parts or str(path).startswith(("\\\\", "//")) or
            path.suffix.lower() not in files.ALLOWED_EXTENSIONS or files.safe_name(path.name) != path.name
            or attachments._is_secret_name(path.name)):
        raise ValueError("Unsupported selection")
    attachments._check_path(path)
    if path.stat().st_nlink != 1:
        raise ValueError("Linked file")
    return {"location": str(path.parent), "name": path.name}


def context_path(entry):
    name, location = entry["name"], entry["location"]
    if not isinstance(location, str) or not isinstance(name, str) or Path(name).name != name:
        raise ValueError("Invalid file reference")
    folder = files.user_folder(location) if location in files.ALLOWED_LOCATIONS else Path(location)
    path = folder / name
    selected_file(path)
    return path


def save_context(path, entry):
    from luxai.atomic_io import atomic_write_text
    # No file contents, prompts or credentials. A stale reference must not survive a failed update.
    try:
        if not entry:
            path.unlink(missing_ok=True)
            return
        current = context_path(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"name": entry["name"], "location": entry["location"],
                   "signature": attachments._signature(current.stat())}
        atomic_write_text(path, json.dumps(payload, ensure_ascii=False))
    except (OSError, TypeError, ValueError, KeyError):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def load_context(path):
    try:
        if not path.is_file() or path.stat().st_size > 8192:
            return None
        attachments._check_path(path)
        entry = json.loads(path.read_text(encoding="utf-8"))
        current = context_path(entry)
        if list(attachments._signature(current.stat())) == entry["signature"]:
            return {"name": current.name, "location": entry["location"]}
    except (OSError, TypeError, ValueError, KeyError):
        pass
    return None


def backup_name(path):
    match = re.fullmatch(r"[a-f0-9]{32}-(.+)\.bak", path.name)
    if not match or path.parent != attachments.BACKUP_ROOT:
        raise ValueError("Invalid backup")
    name = match[1]
    if (Path(name).suffix.lower() not in attachments.TEXT_SUFFIXES | {".docx", ".pptx", ".xlsx"}
            or attachments._is_secret_name(name) or Path(name).name != name):
        raise ValueError("Unsupported backup")
    attachments._check_path(path)
    if path.stat().st_nlink != 1:
        raise ValueError("Linked backup")
    return name


def backups():
    root = attachments.BACKUP_ROOT
    if not root.is_dir():
        return []
    attachments._check_path(root, file_required=False)
    found = []
    for path in root.glob("*.bak"):
        try:
            name = backup_name(path)
            found.append((path.stat().st_mtime, name, path))
        except (ValueError, OSError):
            continue
    return sorted(found, reverse=True)


def restore_copy(backup, destination):
    """Legacy backups contain a basename, never a trustworthy original destination."""
    name = backup_name(backup)
    if destination.suffix.lower() != Path(name).suffix.lower() or not destination.is_absolute():
        raise ValueError("Choose a new file with the original extension")
    data, _ = attachments._read_file(backup)
    result = attachments._write_new_copy(data, destination)
    if attachments._read_file(destination)[0] != data:
        raise ValueError("Recovery verification failed")
    return result
