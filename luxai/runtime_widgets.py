"""Transient extension views for pickers, dictation, breaks and alarms."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)


class PickerPopup(QDialog):
    """Small searchable list shown at the cursor (clipboard / snippets)."""
    picked = Signal(object)
    pin_toggled = Signal(object)

    def __init__(self, title: str, items: list[tuple[str, object, bool]], *, placeholder: str,
                 empty: str, pin_label: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("ExtensionPicker")
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setProperty("i18n_skip", True)
        self.resize(380, 420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        heading = QLabel(title)
        heading.setStyleSheet("font-size:15px;font-weight:700;")
        layout.addWidget(heading)
        self.search = QLineEdit()
        self.search.setPlaceholderText(placeholder)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setProperty("i18n_skip", True)
        self.list.itemActivated.connect(self._activate)
        self.list.itemDoubleClicked.connect(self._activate)
        layout.addWidget(self.list, 1)
        self.empty = QLabel(empty)
        self.empty.setObjectName("Muted")
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        if pin_label:
            row = QHBoxLayout()
            self.pin_button = QPushButton(pin_label)
            self.pin_button.clicked.connect(self._pin)
            row.addWidget(self.pin_button)
            row.addStretch()
            layout.addLayout(row)
        for label, payload, pinned in items:
            item = QListWidgetItem(("📌 " if pinned else "") + label)
            item.setData(Qt.ItemDataRole.UserRole, payload)
            item.setToolTip(label[:500])
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.empty.setVisible(self.list.count() == 0)
        self.search.setFocus()

    def _filter(self, value):
        words = value.casefold().split()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(not all(word in item.text().casefold() for word in words))
        visible = [row for row in range(self.list.count()) if not self.list.item(row).isHidden()]
        if visible:
            self.list.setCurrentRow(visible[0])

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            item = self.list.currentItem()
            if item is not None and not item.isHidden():
                self._activate(item)
            return
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.search.hasFocus():
            self.list.setFocus()
            self.list.keyPressEvent(event)
            return
        super().keyPressEvent(event)

    def _activate(self, item):
        payload = item.data(Qt.ItemDataRole.UserRole)
        self.close()
        self.picked.emit(payload)

    def _pin(self):
        item = self.list.currentItem()
        if item is not None:
            self.pin_toggled.emit(item.data(Qt.ItemDataRole.UserRole))
            self.close()

    def show_at_cursor(self):
        position = QCursor.pos()
        screen = QGuiApplication.screenAt(position) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(area.left(), position.x() - 20), area.right() - self.width())
        y = min(max(area.top(), position.y() - 20), area.bottom() - self.height())
        self.move(QPoint(x, y))
        self.show()
        self.raise_()
        self.activateWindow()


class DictationOverlay(QDialog):
    """Small always-on-top status pill that never takes keyboard focus."""

    def __init__(self):
        super().__init__(None)
        self.setObjectName("DictationOverlay")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setProperty("i18n_skip", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        self.label = QLabel()
        self.label.setStyleSheet("font-size:14px;font-weight:600;")
        layout.addWidget(self.label)
        self.setStyleSheet("QDialog#DictationOverlay{border:1px solid #7b5cf0;border-radius:14px;}")

    def show_text(self, message: str):
        self.label.setText(message)
        self.adjustSize()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.bottom() - self.height() - 48)
        self.show()
        self.raise_()


class BreakCard(QDialog):
    """Reminder card in the bottom-right corner: Done / Later / Skip.

    It never takes the keyboard focus, so typing and games are not
    interrupted; an unanswered card counts as skipped after 3 minutes.
    """
    answered = Signal(str)  # done | later | skip

    def __init__(self, title: str, body: str, labels):
        super().__init__(None)
        self.setObjectName("BreakCard")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setProperty("i18n_skip", True)
        self.setStyleSheet("QDialog#BreakCard{border:1px solid #3aa05a;border-radius:14px;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setStyleSheet("font-size:15px;font-weight:700;")
        layout.addWidget(heading)
        text_label = QLabel(body)
        text_label.setWordWrap(True)
        layout.addWidget(text_label)
        row = QHBoxLayout()
        for answer, label in zip(("done", "later", "skip"), labels):
            button = QPushButton(label)
            if answer == "done":
                button.setObjectName("Primary")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda checked=False, a=answer: self.answered.emit(a))
            row.addWidget(button)
        layout.addLayout(row)
        self.setFixedWidth(340)
        self._expire = QTimer(self)
        self._expire.setSingleShot(True)
        self._expire.timeout.connect(lambda: self.answered.emit("skip"))
        self._expire.start(3 * 60 * 1000)

    def show_in_corner(self):
        self.adjustSize()
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 18, area.bottom() - self.height() - 18)
        self.show()
        self.raise_()


class RingDialog(QDialog):
    """Always-on-top alarm window with Snooze and Stop."""
    snoozed = Signal()
    stopped = Signal()

    def __init__(self, title: str, body: str, snooze_label: str, stop_label: str):
        super().__init__(None)
        self.setObjectName("RingDialog")
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setProperty("i18n_skip", True)
        self.setStyleSheet("QDialog#RingDialog{border:2px solid #7c3aed;border-radius:16px;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(10)
        heading = QLabel(title)
        heading.setStyleSheet("font-size:22px;font-weight:800;")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(heading)
        if body:
            text_label = QLabel(body)
            text_label.setWordWrap(True)
            text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text_label.setStyleSheet("font-size:15px;")
            layout.addWidget(text_label)
        row = QHBoxLayout()
        snooze = QPushButton(snooze_label)
        snooze.setMinimumHeight(40)
        snooze.clicked.connect(self.snoozed.emit)  # closed by the runtime once the snooze is saved
        stop = QPushButton(stop_label)
        stop.setObjectName("Primary")
        stop.setMinimumHeight(40)
        stop.setDefault(True)
        stop.clicked.connect(lambda: (self.stopped.emit(), self.close()))
        row.addWidget(snooze)
        row.addWidget(stop)
        layout.addLayout(row)
        self.resize(380, 180)

    def show_centered(self):
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()
