"""Safe file replacement shared by every settings / data writer (0.4.2u, audit #12).

A fixed «file.tmp» name let two writers (two Jarvis copies, a save racing a
backup) overwrite each other's half-written file. Here every write gets its
own temporary name in the SAME folder (so the final rename is atomic), is
flushed to disk, then replaces the target; a briefly locked target (antivirus,
a reader) is retried for a few seconds.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path


def create_verified(path: Path, data: bytes, *, cancelled=None) -> None:
    """Publish a complete sibling only if the destination still does not exist."""
    handle, name = tempfile.mkstemp(prefix=".luxai-new-", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            if stream.write(data) != len(data):
                raise OSError("Incomplete file write")
            stream.flush()
            os.fsync(stream.fileno())
        if temp.is_symlink() or temp.read_bytes() != data:
            raise OSError("File verification failed")
        if cancelled and cancelled():
            raise InterruptedError("File creation cancelled")
        if os.name == "nt":
            os.rename(temp, path)  # On Windows rename never replaces an existing file.
        else:
            os.link(temp, path)  # POSIX rename would overwrite a concurrent creator.
    finally:
        temp.unlink(missing_ok=True)


def atomic_write_bytes(path, data: bytes, attempts: int = 10) -> None:
    attempts = max(1, int(attempts))  # at least one real try: never «saved» without writing (audit 6 #13)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(attempts):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if attempt == attempts - 1:
                    raise
                time.sleep(0.3)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_write_text(path, text: str, encoding: str = "utf-8") -> None:
    atomic_write_bytes(path, text.encode(encoding))


def keep_damaged_copy(path) -> Path | None:
    """A data file that exists but cannot be understood is copied aside BEFORE anything replaces it (audit 8 #18:
    a half-written commands.json / timers.json was read as «empty» and overwritten by the first new entry).
    Returns the copy («commands.json.damaged-20261203-101500»), or None when there was nothing to keep or the
    copy failed (then the caller must not overwrite the original)."""
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return None
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = path.with_name(f"{path.name}.damaged-{stamp}")
        number = 2
        while target.exists():
            target = path.with_name(f"{path.name}.damaged-{stamp}-{number}")
            number += 1
        import shutil
        shutil.copy2(path, target)
        return target
    except OSError:
        return None


def copy_before_replacing(path) -> Path | None:
    """For a file that was read but whose records were partly dropped as invalid (audit 8 re-check #18): copy it
    aside before the first save replaces it. Raises OSError when a non-empty file is there and cannot be copied —
    the caller then does not overwrite it."""
    copy = keep_damaged_copy(path)
    if copy is None:
        path = Path(path)
        try:
            present = path.is_file() and path.stat().st_size > 0
        except OSError:
            present = True
        if present:
            raise OSError(f"{path.name} has entries that could not be read, and it could not be copied aside "
                          "— it is not overwritten")
    return copy


def read_data_file(path):
    """(text or None, damaged copy or None, safe_to_overwrite) for a JSON data file.

    Missing file → (None, None, True). Unreadable (locked, no access) → (None, None, False): what could not be
    read is never overwritten. Readable text is returned as it is; the caller copies it aside with
    ``keep_damaged_copy`` when it turns out not to be valid."""
    path = Path(path)
    try:
        return path.read_text(encoding="utf-8"), None, True
    except FileNotFoundError:
        return None, None, True
    except (OSError, UnicodeDecodeError):
        copy = keep_damaged_copy(path)
        return None, copy, copy is not None
