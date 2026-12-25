"""Review and undo only an exact, locally recorded change. No guessed target paths."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from luxai import chat_attachments as files
from luxai.atomic_io import atomic_write_text
from luxai.file_context import backup_name


def metadata(backup):
    root = backup.parent
    return root.with_name(root.name + "_history") / (backup.stem + ".json")


def record(backup, proposal, *, status="prepared"):
    """Pair a backup with the file and the two versions before committing the change."""
    item = proposal.attachment
    payload = {"status": status, "encoding": item.encoding, "bom": item.bom.hex(),
               "path": str(item.path.absolute()), "before": item.sha256,
               "after": hashlib.sha256(proposal.new_content).hexdigest()}
    destination = metadata(backup)
    destination.parent.mkdir(parents=True, exist_ok=True)
    files._check_path(destination.parent, file_required=False)
    atomic_write_text(destination, json.dumps(payload, ensure_ascii=False))


def _history(backup):
    sidecar = metadata(backup)
    files._check_path(sidecar)
    if sidecar.stat().st_size > 16384:
        raise ValueError("Invalid history")
    data = json.loads(sidecar.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("status", "applied") != "applied":
        raise ValueError("Edit was not applied")
    return data


def can_undo(backup):
    try:
        return bool(_history(backup).get("path"))
    except (ValueError, OSError, RecursionError):
        return False


def prepare_undo(backup):
    """Check both versions for preview. apply_text_edit checks the current file again on commit."""
    name = backup_name(backup)
    data = _history(backup)
    if not isinstance(data, dict) or not isinstance(data.get("path"), str):
        raise ValueError("No original path")
    path = Path(data["path"])
    short_name = path.stem[:max(1, 100 - len(path.suffix))] + path.suffix
    if (not path.is_absolute() or ".." in path.parts or str(path).startswith(("\\\\", "//"))
            or short_name != name or files._is_secret_name(path.name)
            or path.suffix.lower() not in files.TEXT_SUFFIXES | {".docx"}):
        raise ValueError("Invalid target")
    files._check_path(path)
    if path.stat().st_nlink != 1:
        raise ValueError("Linked file")
    current = files.load_attachment(path, allow_folder=False, local_page=True)
    if current.sha256 != data.get("after"):
        raise ValueError("File changed since this edit")
    content, _ = files._read_file(backup)
    if hashlib.sha256(content).hexdigest() != data.get("before"):
        raise ValueError("Backup changed")
    if current.kind == "docx":
        from luxai.attachment_documents import extract_docx
        original = extract_docx(content)[0]
    elif current.kind == "text":
        original, encoding, _, bom, _, _ = files._text_content(content)
        if data.get("encoding", encoding) != encoding or data.get("bom", bom.hex()) != bom.hex():
            raise ValueError("Backup encoding mismatch")
    else:
        raise ValueError("Unsupported file")
    return files.EditProposal(current, original, content, "")


def change_summary(before, after):
    """Bound even a single huge minified line and avoid quadratic diffs for large pages."""
    import difflib
    if max(len(before), len(after)) <= 24000 and before.count("\n") + after.count("\n") < 2500:
        changes = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                       n=2, lineterm="")
        return "\n".join(line.rstrip("\r\n") for i, line in enumerate(changes) if i >= 2)
    common = 0
    for a, b in zip(before, after):
        if a != b:
            break
        common += 1
    start = max(0, common - 120)
    end = common + 1400
    return f"… {common + 1}\n\n− {before[start:end]}\n\n+ {after[start:end]}\n…"
