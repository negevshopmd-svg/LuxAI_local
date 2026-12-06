"""A small, quick label above a button while the mouse is on it (0.4.5e) — «Add» over the chat's «+», like chat
assistants do — instead of the system tooltip that comes late and looks like a different program.

The label is a child of the window (drawn inside it), never takes the mouse or the keyboard, and goes away when
the mouse leaves, the button is pressed or the window changes.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

DELAY_MS = 350


class HoverHint(QObject):
    def __init__(self, button: QWidget, text_of, parent_window: QWidget | None = None):
        super().__init__(button)
        self.button = button
        self.text_of = text_of  # called each time: the label follows the interface language
        self.window = parent_window
        self.label = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(DELAY_MS)
        self.timer.timeout.connect(self.show_hint)
        button.installEventFilter(self)

    def _host(self) -> QWidget:
        return self.window or self.button.window()

    def show_hint(self):
        text = str(self.text_of() or "")
        if not text or not self.button.isVisible() or not self.button.underMouse():
            return
        host = self._host()
        if self.label is None or self.label.parentWidget() is not host:
            self.label = QLabel(host)
            self.label.setObjectName("HoverHint")
            self.label.setTextFormat(Qt.TextFormat.PlainText)
            self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.label.setText(text)
        self.label.adjustSize()
        top_left = self.button.mapTo(host, QPoint(0, 0))
        x = top_left.x() + (self.button.width() - self.label.width()) // 2
        x = max(4, min(x, host.width() - self.label.width() - 4))
        y = top_left.y() - self.label.height() - 6
        if y < 4:  # no room above: below the button
            y = top_left.y() + self.button.height() + 6
        self.label.move(x, y)
        self.label.show()
        self.label.raise_()

    def hide_hint(self):
        self.timer.stop()
        if self.label is not None:
            self.label.hide()

    def eventFilter(self, watched, event):
        if watched is self.button:
            kind = event.type()
            if kind == QEvent.Type.Enter:
                self.timer.start()
            elif kind in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide,
                          QEvent.Type.EnabledChange, QEvent.Type.WindowDeactivate):
                self.hide_hint()
            elif kind == QEvent.Type.ToolTip:
                return True  # this label replaces the system tooltip
        return False
