"""«Screen» actions (0.4.5j): find a button, menu item or field by its caption and act on it.

Uses Windows UI Automation — the names programs give their own controls — entirely on this PC:
no screenshot leaves the computer and nothing is sent to an AI. The front program window is
searched first, then the other open windows (front to back). Jarvis's own windows are skipped.
"""
from __future__ import annotations

import sys
import time

UIA_NAME = 30005
UIA_CONTROL_TYPE = 30003
TREE_DESCENDANTS = 4
IGNORE_CASE, SUBSTRING = 1, 2
EDITABLE = {50004, 50030, 50003}  # Edit, Document, ComboBox
MAX_WINDOWS = 8
MAX_CANDIDATES = 60


def _automation():
    import comtypes
    import comtypes.client
    try:
        comtypes.CoInitialize()
    except OSError:
        pass  # already initialised on this thread; never uninitialised while UIA objects live
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as uia
    automation = comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}",
                                              interface=uia.IUIAutomation)
    return automation, uia


def _search_windows() -> list[int]:
    from luxai.window_tools import _user32, program_windows
    windows = program_windows(include_minimized=False)
    front = int(_user32().GetForegroundWindow() or 0)
    if front in windows:
        windows.remove(front)
        windows.insert(0, front)
    return windows[:MAX_WINDOWS]


def _visible_box(element):
    try:
        if element.CurrentIsOffscreen:
            return None
        box = element.CurrentBoundingRectangle
    except Exception:  # a stale element (the window changed while we looked)
        return None
    if box.right - box.left < 2 or box.bottom - box.top < 2:
        return None
    return box.left, box.top, box.right, box.bottom


def _candidates(automation, root, label, flags):
    condition = automation.CreatePropertyConditionEx(UIA_NAME, label, flags)
    try:
        found = root.FindAll(TREE_DESCENDANTS, condition)
    except Exception:
        return []
    result = []
    for index in range(min(found.Length, MAX_CANDIDATES)):
        element = found.GetElement(index)
        box = _visible_box(element)
        if box:
            result.append((element, box))
    return result


def _control_type(element) -> int:
    try:
        return int(element.CurrentControlType)
    except Exception:
        return 0


def find_element(label: str, *, editable: bool = False, cancelled=None):
    """(window, element, box) of the best visible match for ``label``, or None.

    An exact caption (case ignored) wins over one that only contains the text. With ``editable``
    a text field wins; a caption next to a field leads to that field."""
    if sys.platform != "win32":
        raise OSError("Действия «Экран» работают только на Windows")
    import ctypes
    automation, _ = _automation()
    roots = {}
    windows = _search_windows()
    for flags in (IGNORE_CASE, IGNORE_CASE | SUBSTRING):
        for hwnd in windows:
            if cancelled is not None and cancelled():
                return None
            if flags == IGNORE_CASE:
                try:
                    roots[hwnd] = automation.ElementFromHandle(ctypes.c_void_p(hwnd))
                except Exception:
                    continue
            root = roots.get(hwnd)
            if root is None:
                continue
            matches = _candidates(automation, root, label, flags)
            if not matches:
                continue
            if editable:
                field = _editable_match(automation, matches)
                if field:
                    return (hwnd, *field)
                continue
            return (hwnd, *matches[0])
    return None


def _editable_match(automation, matches):
    for element, box in matches:
        if _control_type(element) in EDITABLE:
            return element, box
    walker = automation.ControlViewWalker
    for element, _box in matches:  # a caption («Email») right before its field
        sibling = element
        for _ in range(4):
            try:
                sibling = walker.GetNextSiblingElement(sibling)
            except Exception:
                sibling = None
            if not sibling:
                break
            box = _visible_box(sibling)
            if box and _control_type(sibling) in EDITABLE:
                return sibling, box
    return None


def _center(box):
    left, top, right, bottom = box
    return (left + right) // 2, (top + bottom) // 2


def _point_at(label: str, *, editable: bool = False):
    found = find_element(label, editable=editable)
    if not found:
        what = "Поле" if editable else "Надпись"
        raise LookupError(f"{what} «{label}» не найдена на экране.")
    hwnd, element, box = found
    from luxai.window_tools import bring_to_front
    bring_to_front(hwnd)
    return element, _center(box)


def _gui():
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.05
    return pyautogui


def click_text(label: str, *, button: str = "left", clicks: int = 1) -> str:
    _element, (x, y) = _point_at(label)
    _gui().click(x, y, clicks=clicks, interval=0.12, button=button)
    return f"Нажал «{label}»."


def hover_text(label: str) -> str:
    _element, (x, y) = _point_at(label)
    _gui().moveTo(x, y, duration=0.15)
    return f"Курсор на «{label}»."


def type_into_field(target: str) -> str:
    label, _, text = target.partition("||")
    element, (x, y) = _point_at(label, editable=True)
    _gui().click(x, y)
    try:
        element.SetFocus()
    except Exception:
        pass
    time.sleep(0.1)
    from luxai.desktop_actions import _type_unicode_windows
    _type_unicode_windows(text)
    return f"Ввёл текст в поле «{label}»."


def wait_for_text(target: str, *, present: bool, cancelled=None, poll: float = 0.5) -> str:
    """Wait until the caption appears (``present``) or disappears; TimeoutError after the saved limit."""
    label, _, seconds = target.partition("||")
    limit = int(seconds or "30")
    deadline = time.monotonic() + limit
    while True:
        if cancelled is not None and cancelled():
            raise InterruptedError("Ожидание надписи отменено.")
        found = find_element(label) if cancelled is None else find_element(label, cancelled=cancelled)
        if cancelled is not None and cancelled():
            raise InterruptedError("Ожидание надписи отменено.")
        if (found is not None) == present:
            return f"Надпись «{label}» {'появилась' if present else 'исчезла'}."
        left = deadline - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(poll, left))
    raise TimeoutError(f"Надпись «{label}» {'не появилась' if present else 'не исчезла'} за {limit} с.")
