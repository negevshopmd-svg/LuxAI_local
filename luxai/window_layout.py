"""«Arrange windows» (0.4.5j): remember where the programs' windows are, put them back later.

The layout is stored in the command step itself (a small JSON list): the program's full path,
its normal rectangle (Windows' own placement coordinates) and whether it was maximized.
Running the step moves every matching window back and starts the programs that are not open.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path, PureWindowsPath

MAX_WINDOWS = 16
LAUNCH_WAIT = 15.0
# Windows' own hosts: their windows can be moved, but starting the exe does not bring them back.
NOT_LAUNCHED = frozenset({"explorer.exe", "applicationframehost.exe", "systemsettings.exe",
                          "shellexperiencehost.exe", "searchhost.exe", "textinputhost.exe"})


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = (("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                ("rcNormalPosition", wintypes.RECT))


def _placement_api():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowPlacement.argtypes = (wintypes.HWND, ctypes.POINTER(WINDOWPLACEMENT))
    user32.SetWindowPlacement.argtypes = (wintypes.HWND, ctypes.POINTER(WINDOWPLACEMENT))
    return user32


def _clean_entry(item) -> dict:
    if not isinstance(item, dict):
        raise ValueError("Повреждённая раскладка окон")
    exe = item.get("exe")
    if (not isinstance(exe, str) or not 4 <= len(exe) <= 260 or any(ord(ch) < 32 for ch in exe)
            or not PureWindowsPath(exe).is_absolute() or PureWindowsPath(exe).suffix.casefold() != ".exe"):
        raise ValueError("В раскладке окон неверный путь программы")
    rect = item.get("rect")
    if (not isinstance(rect, list) or len(rect) != 4
            or any(type(value) is not int or abs(value) > 32000 for value in rect)
            or not 40 <= rect[2] <= 32000 or not 40 <= rect[3] <= 32000):
        raise ValueError("В раскладке окон неверный размер окна")
    state = item.get("state", "normal")
    if state not in ("normal", "max"):
        raise ValueError("В раскладке окон неверное состояние окна")
    title = item.get("title", "")
    title = " ".join(title.split())[:80] if isinstance(title, str) else ""
    title = "".join(ch for ch in title if ord(ch) >= 32)
    return {"exe": exe, "rect": list(rect), "state": state, "title": title}


def canonical_layout(value) -> str:
    """Validated, compact JSON of a saved layout (raises ValueError with a readable reason)."""
    try:
        data = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        raise ValueError("Запомните раскладку кнопкой «Запомнить окна»") from None
    if not isinstance(data, list) or not 1 <= len(data) <= MAX_WINDOWS:
        raise ValueError("Запомните раскладку кнопкой «Запомнить окна» (от 1 до 16 окон)")
    text = json.dumps([_clean_entry(item) for item in data], ensure_ascii=False, separators=(",", ":"))
    if len(text) > 9000:
        raise ValueError("Раскладка окон слишком большая")
    return text


def layout_entries(value) -> list[dict]:
    return json.loads(canonical_layout(value))


def _placement(hwnd: int) -> WINDOWPLACEMENT | None:
    placement = WINDOWPLACEMENT()
    placement.length = ctypes.sizeof(WINDOWPLACEMENT)
    if not _placement_api().GetWindowPlacement(hwnd, ctypes.byref(placement)):
        return None
    return placement


def capture_layout() -> str:
    """The open program windows right now, as a layout string (no minimized windows)."""
    if sys.platform != "win32":
        raise OSError("Раскладка окон работает только на Windows")
    from luxai.window_tools import process_path, program_windows, window_pid, window_title
    entries = []
    for hwnd in program_windows(include_minimized=False):
        exe = process_path(window_pid(hwnd))
        placement = _placement(hwnd)
        if not exe or placement is None:
            continue
        box = placement.rcNormalPosition
        width, height = box.right - box.left, box.bottom - box.top
        if width < 40 or height < 40:
            continue
        entries.append({"exe": exe, "rect": [box.left, box.top, width, height],
                        "state": "max" if placement.showCmd == 3 else "normal",
                        "title": window_title(hwnd)})
        if len(entries) >= MAX_WINDOWS:
            break
    if not entries:
        raise ValueError("Нет открытых окон программ, которые можно запомнить")
    entries.reverse()  # back to front: the front window is placed last and stays on top
    return canonical_layout(entries)


def _windows_by_program() -> dict[str, list[int]]:
    from luxai.window_tools import process_path, program_windows, window_pid
    result: dict[str, list[int]] = {}
    for hwnd in program_windows():
        exe = process_path(window_pid(hwnd)).casefold()
        if exe:
            result.setdefault(exe, []).append(hwnd)
    return result


def _launch(exe: str) -> bool:
    path = Path(exe)
    if path.name.casefold() in NOT_LAUNCHED or not path.is_file():
        return False
    try:
        subprocess.Popen([str(path)], cwd=str(path.parent), close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def _match(entries, windows) -> list[tuple[dict, int]]:
    """Each saved entry takes the next free window of its program (a window whose title matches first)."""
    taken: set[int] = set()
    pairs = []
    for entry in entries:
        candidates = [hwnd for hwnd in windows.get(entry["exe"].casefold(), []) if hwnd not in taken]
        if not candidates:
            pairs.append((entry, 0))
            continue
        from luxai.window_tools import window_title
        chosen = next((hwnd for hwnd in candidates if entry["title"] and window_title(hwnd) == entry["title"]),
                      candidates[0])
        taken.add(chosen)
        pairs.append((entry, chosen))
    return pairs


def _place(hwnd: int, entry: dict) -> bool:
    placement = _placement(hwnd)
    if placement is None:
        return False
    left, top, width, height = entry["rect"]
    placement.flags = 0
    placement.showCmd = 3 if entry["state"] == "max" else 1  # SW_SHOWMAXIMIZED / SW_SHOWNORMAL
    placement.rcNormalPosition = wintypes.RECT(left, top, left + width, top + height)
    return bool(_placement_api().SetWindowPlacement(hwnd, ctypes.byref(placement)))


def apply_layout(value, *, wait: float = LAUNCH_WAIT, cancelled=lambda: False) -> str:
    """Put the windows back; start missing programs once and wait up to ``wait`` s for their windows."""
    if sys.platform != "win32":
        raise OSError("Раскладка окон работает только на Windows")
    entries = layout_entries(value)
    pairs = _match(entries, _windows_by_program())
    missing = {entry["exe"] for entry, hwnd in pairs if not hwnd}
    started = {exe for exe in missing if _launch(exe)}
    deadline = time.monotonic() + (wait if started else 0)
    while started and time.monotonic() < deadline and not cancelled():
        time.sleep(0.5)
        pairs = _match(entries, _windows_by_program())
        if all(hwnd for entry, hwnd in pairs if entry["exe"] in started):
            time.sleep(0.8)  # a fresh window often resizes itself once more right after it appears
            pairs = _match(entries, _windows_by_program())
            break
    failed = [entry for entry, hwnd in pairs if hwnd and not _place(hwnd, entry)]
    refused = sorted({os.path.basename(entry["exe"]) for entry in failed})
    placed = sum(1 for _entry, hwnd in pairs if hwnd) - len(failed)
    not_found = sorted({os.path.basename(entry["exe"]) for entry, hwnd in pairs if not hwnd})
    message = f"Расставлено окон: {placed} из {len(entries)}."
    if not_found:
        message += " Не открылись: " + ", ".join(not_found) + "."
    if refused:  # e.g. a program running as administrator while Jarvis is not
        message += " Windows не дал сдвинуть: " + ", ".join(refused) + "."
    return message
