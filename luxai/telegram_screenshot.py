"""Explicit, one-shot PC Control requests. Only the primary monitor, entirely in RAM."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import sys
import threading
import time

MAX_PHOTO = 9_500_000

# A message must stand on its own. No substring matching, AI routing, quoted
# commands, other recipients, local save commands or active-window fallbacks.
_REQUEST = re.compile(
    r"(?:(?:сделай|сделать|пришли|прислать|отправь|отправить|скинь|скинуть|покажи|сними) (?:мне )?)?"
    r"(?:скрин(?:шот)?(?: экрана)?|снимок (?:всего )?экрана)"
    r"(?: и (?:пришли|отправь|скинь)(?: (?:его )?мне)?)?(?: в телеграм)?|"
    r"(?:(?:fa|faci|trimite|trimiti|arata|transmite|transmiti)(?:-mi| mi|mi)? (?:o |un )?)?"
    r"(?:captura (?:de ecran|a ecranului)|scrin(?:s|sh)ot|screenshot|printscreen|poza la ecran)"
    r"(?: si (?:sa )?(?:mi-l |mi-o |imi )?(?:trimite|transmite|trimiti|transmiti)(?:-mi| mi|mi| la mine)?(?:-o| o| l|-l)?)?"
    r"(?: (?:pe|in) telegram)?|"
    r"(?:(?:take|make|send|show) (?:me )?(?:a |the )?)?"
    r"(?:screen ?shot|screen capture)(?: of (?:my |the )?(?:screen|desktop))?"
    r"(?: and send (?:it )?to me)?"
)


def requested(text, username=""):
    value = str(text).strip().casefold()
    if value.startswith("/"):
        command, at, name = value.partition("@")
        return command in ("/screenshot", "/screen") and (not at or bool(name and name == str(username).casefold()))
    value = value.translate(str.maketrans("ăâîșțşţ", "aaistst"))
    value = " ".join(value.replace(",", " ").split()).strip(".!? ")
    value = re.sub(r"^(?:jarvis|джарвис) +", "", value)
    value = re.sub(r"^(?:te rog|пожалуйста|please) +", "", value)
    value = re.sub(r" +(?:te rog|пожалуйста|please)$", "", value)
    value = re.sub(r"^(?:poti sa (?:imi )?|poti sa-mi |можешь |can you |could you )", "", value)
    return bool(_REQUEST.fullmatch(value))


@dataclass
class Request:
    owner: int
    created: float = field(default_factory=time.monotonic)
    cancelled: threading.Event = field(default_factory=threading.Event)

    def fresh(self):
        return not self.cancelled.is_set() and time.monotonic() - self.created < 15


def unlocked():
    """Check the current input desktop without opening or switching to a secure desktop."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes as w
    user = ctypes.WinDLL("user32")
    user.OpenInputDesktop.argtypes = (w.DWORD, w.BOOL, w.DWORD)
    user.OpenInputDesktop.restype = w.HANDLE
    user.GetUserObjectInformationW.argtypes = (w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD))
    user.CloseDesktop.argtypes = (w.HANDLE,)
    desktop = user.OpenInputDesktop(0, False, 1)  # DESKTOP_READOBJECTS
    if not desktop:
        return False
    try:
        name = ctypes.create_unicode_buffer(128)
        size = w.DWORD()
        return bool(user.GetUserObjectInformationW(desktop, 2, name, ctypes.sizeof(name), ctypes.byref(size))
                    and name.value.casefold() == "default")
    finally:
        user.CloseDesktop(desktop)


def capture_primary():
    import mss
    from PySide6.QtGui import QImage
    factory = getattr(mss, "MSS", None) or mss.mss  # mss 9 still uses the factory function
    with factory() as grabber:
        # monitors[0] spans ALL displays. Never substitute it for the primary.
        primary = next(m for m in grabber.monitors[1:] if m["left"] == m["top"] == 0)
        shot = grabber.grab(primary)
        pixels = shot.bgra
        image = QImage(pixels, shot.width, shot.height, shot.width * 4, QImage.Format.Format_RGB32)
        return encode_photo(image)


def encode_photo(image):
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    if image.isNull() or max(image.width(), image.height()) > 20 * min(image.width(), image.height()):
        raise ValueError("Invalid display")
    if max(image.width(), image.height()) > 3840:
        image = image.scaled(3840, 3840, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    for quality in (93, 78, 60):
        buffer = QBuffer()
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "JPEG", quality):
            raise ValueError("JPEG encoding failed")
        if 0 < buffer.size() <= MAX_PHOTO:
            return bytes(buffer.data())
    raise ValueError("Image too large")
