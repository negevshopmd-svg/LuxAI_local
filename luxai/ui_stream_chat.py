"""Click-through Twitch feed; paint plain text only and retain only the visible messages."""
from __future__ import annotations

import time

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget


def _wrap(text, metrics, width):
    """Two lines, also for a single long word, without treating message text as markup."""
    if metrics.horizontalAdvance(text) <= width:
        return [text]
    lo, hi = 1, len(text)
    while lo + 1 < hi:
        cut = (lo + hi) // 2
        if metrics.horizontalAdvance(text[:cut]) > width:
            hi = cut
        else:
            lo = cut
    space = text.rfind(" ", 0, lo + 1)
    cut = space if space > lo // 2 else lo
    return [text[:cut], metrics.elidedText(text[cut:].lstrip(), Qt.TextElideMode.ElideRight, width)]


class ChatOverlay(QWidget):
    def __init__(self):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.items = []
        self._rows = []
        self.expire = QTimer(self, singleShot=True)
        self.expire.timeout.connect(self._layout)
        self._settings = {}

    def push(self, message, settings):
        self._settings = settings
        self.items.append((time.monotonic() + settings.get("lifetime", 8), message))
        self.items = self.items[-settings.get("lines", 4):]
        self._layout()

    def remove(self, login="", msg_id=""):
        self.items = [(until, item) for until, item in self.items if
                      (login and item.login != login) or (msg_id and item.id != msg_id)]
        self._layout()

    def _layout(self):
        self.expire.stop()
        now = time.monotonic()
        self.items = [(until, item) for until, item in self.items if until > now]
        self._rows = []
        screen = QGuiApplication.primaryScreen()
        if not self.items or not screen:
            self.hide()
            return
        cfg = self._settings
        area = screen.availableGeometry()
        size = cfg.get("font_size", 16)
        self.body = QFont("Onest")
        self.body.setPixelSize(size)
        self.author = QFont(self.body)
        self.author.setPixelSize(max(12, size - 2))
        self.author.setWeight(QFont.Weight.DemiBold)
        bold, normal = QFontMetrics(self.author), QFontMetrics(self.body)
        width = max(120, min(area.width() - 48, 24 * size))
        self._background = QColor(16, 17, 23, round(2.55 * cfg.get("opacity", 84)))
        total = 0
        for _, item in reversed(self.items):
            sender = bold.elidedText(item.author, Qt.TextElideMode.ElideRight, width - 32)
            lines = _wrap(item.body, normal, width - 32)
            height = 21 + bold.height() + normal.height() * len(lines)
            if total and total + 6 + height > area.height() - 48:
                break
            total += height + (6 if total else 0)
            self._rows.insert(0, (sender, lines, height))
        self.items = self.items[-len(self._rows):]
        pos = cfg.get("corner", "bottom_right")
        x = area.x() + (area.width() - width - 24 if pos.endswith("right") else 24)
        y = area.y() + (area.height() - total - 24 if pos.startswith("bottom") else 24)
        self.setGeometry(x, y, width, total)
        self.show()
        self.update()
        self.expire.start(max(1, int(1000 * (min(t for t, _ in self.items) - now)) + 1))

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            top = 0
            for sender, lines, height in self._rows:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self._background)
                painter.drawRoundedRect(QRectF(0, top, self.width(), height), 12, 12)
                y = top + 9
                for index, line in enumerate([sender, *lines]):
                    painter.setFont(self.author if index == 0 else self.body)
                    h = painter.fontMetrics().height()
                    rect = QRect(16, y, self.width() - 32, h)
                    flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                    painter.setPen(QColor(0, 0, 0, 195))
                    painter.drawText(rect.translated(0, 1), flags, line)
                    painter.setPen(QColor("#dbc2ff" if index == 0 else "#ffffff"))
                    painter.drawText(rect, flags, line)
                    y += h + (3 if not index else 0)
                top += height + 6
