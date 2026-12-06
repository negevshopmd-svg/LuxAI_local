"""Where the Jarvis window was and how big (0.4.5a): put it on the left half, close Jarvis, start it again — it
comes back there.

The state lives in ``.luxai_data/window_state.json`` (not config.json: moving the window must not rewrite the
settings): the window's rectangle (its normal one when maximized) and whether it was maximized. Qt's own
``saveGeometry()`` is NOT used: for a frameless window like Jarvis' it put the window back 32 px lower and
shorter (it allows for a title bar that is not there — found with two real windows). On start it is used only when the rectangle still shows enough of the
window on a screen that exists now: a monitor that was unplugged, a lower resolution or a damaged file give
the default size in the middle of the main screen instead of a window nobody can reach.
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt

VERSION = 1
MAX_BYTES = 4096        # the file is ~80 bytes; anything far bigger is not ours
VISIBLE_W, VISIBLE_H = 160, 80  # at least this much of the window must be on a screen


def state_file() -> Path:
    from luxai.command_registry import DATA_DIR
    return DATA_DIR / "window_state.json"


def snapshot(widget) -> dict:
    """What to keep, read on the Qt thread (cheap): writing happens elsewhere."""
    geometry = widget.normalGeometry() if widget.isMaximized() else widget.geometry()
    return {
        "version": VERSION,
        "rect": [geometry.x(), geometry.y(), geometry.width(), geometry.height()],
        "maximized": bool(widget.isMaximized()),
    }


def write(state: dict, path: Path | None = None) -> bool:
    """Atomic (an interrupted write keeps the previous file). False when the disk refused it."""
    from luxai.atomic_io import atomic_write_text
    try:
        atomic_write_text(path or state_file(), json.dumps(state))
    except OSError:
        return False
    return True


def read(path: Path | None = None) -> dict | None:
    """The saved state when it is well-formed, else None (missing, damaged, too big, wrong types)."""
    target = path or state_file()
    try:
        if target.stat().st_size > MAX_BYTES:
            return None
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return None
    rect, maximized = data.get("rect"), data.get("maximized", False)
    if not (isinstance(rect, list) and len(rect) == 4
            and all(isinstance(value, int) and not isinstance(value, bool) for value in rect)):
        return None
    if not isinstance(maximized, bool):
        return None
    if not (-100_000 < rect[0] < 100_000 and -100_000 < rect[1] < 100_000 and 0 < rect[2] < 20_000
            and 0 < rect[3] < 20_000):
        return None
    return {"rect": rect, "maximized": maximized}


def on_some_screen(rect, screens) -> bool:
    """Enough of ``rect`` (x, y, w, h) lies on one of ``screens`` (their available QRect) to grab it again."""
    x, y, width, height = rect
    for area in screens:
        left, top = max(x, area.x()), max(y, area.y())
        right = min(x + width, area.x() + area.width())
        bottom = min(y + height, area.y() + area.height())
        if right - left >= min(VISIBLE_W, width) and bottom - top >= min(VISIBLE_H, height):
            return True
    return False


def restore(widget, path: Path | None = None) -> bool:
    """Put ``widget`` where it was (before it is shown). False: the default placement stays."""
    state = read(path)
    if state is None:
        return False
    from PySide6.QtGui import QGuiApplication
    screens = [screen.availableGeometry() for screen in QGuiApplication.screens()]
    if not screens or not on_some_screen(state["rect"], screens):
        return False
    widget.setGeometry(*state["rect"])  # the minimum size still applies
    if state["maximized"]:
        widget.setWindowState(widget.windowState() | Qt.WindowState.WindowMaximized)
    return True
