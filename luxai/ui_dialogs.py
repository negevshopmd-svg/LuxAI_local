"""Cards drawn over the Jarvis window instead of separate Windows dialogs.

ScrimDialog (0.4.5j): the window behind is dimmed and a card sits in the middle; it cannot be dragged
and a click beside it or Esc closes it. MessageBox / InputDialog (0.4.5n): QMessageBox / QInputDialog
with the same calls, drawn as such cards — no Windows title bar, Jarvis buttons in the interface language.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QVBoxLayout,
)

from luxai.icons import set_button_icon, set_label_icon
from luxai.ui_i18n import get_ui_language, tr, translate_widgets

# Geometry only; colours live in the application stylesheet so both themes match the main window.
PICKER_CSS = """
QDialog#ActionPickerDialog, QDialog#ActionOptionsDialog { background: transparent; }
QFrame#PickerCard { border-radius: 16px; }
QWidget#PickerActionArea, QScrollArea#ActionScroll, QWidget#PickerBody { background: transparent; border: none; }
QLabel#PickerTitle { font-size: 20px; font-weight: 700; }
QLabel#PickerSubtitle { font-size: 13px; }
QLabel#PickerGroup { font-size: 12px; font-weight: 600; }
QLabel#TileTitle { font-size: 14px; font-weight: 600; }
QLabel#TileDescription { font-size: 12px; }
QLabel#TileIcon { border-radius: 9px; }
QLabel#PickerMark { border-radius: 12px; }
QLabel#SystemBadge { border-radius: 6px; padding: 2px 7px; font-size: 11px; }
QFrame#ActionTile { border-radius: 10px; }
QFrame#PickerDivider { max-width: 1px; min-width: 1px; }
QListWidget#ActionCategories { border: none; outline: none; font-size: 14px; }
QListWidget#ActionCategories::item { border-radius: 10px; padding: 8px 8px; margin: 1px 0; }
QLineEdit#ActionSearch { border-radius: 10px; padding: 9px 10px; font-size: 13px; }
QPushButton#PickerClose { border: none; padding: 5px; background: transparent; }
QPushButton#Primary, QPushButton#PickerCancel, QPushButton#PickerEmpty { border-radius: 10px; padding: 10px 22px; }
"""


class ScrimDialog(QDialog):
    """A modal card in the middle of the Jarvis window, the window behind dimmed.

    Not movable; a click outside the card (or Esc) rejects. Without a visible host window (tests,
    a dialog opened before the main window) it is just the card."""

    CARD_WIDTH = 760
    CARD_HEIGHT: int | None = 560  # None: as tall as its content
    DIM = QColor(0, 0, 0, 150)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame(self)
        self.card.setObjectName("PickerCard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        grid.addWidget(self.card, 0, 0, Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(PICKER_CSS)

    def _host(self):
        parent = self.parentWidget()
        host = parent.window() if parent is not None else None
        return host if host is not None and host is not self and host.isVisible() else None

    def _fit(self):
        host = self._host()
        space = host.geometry() if host is not None else None
        width = self.CARD_WIDTH if space is None else min(self.CARD_WIDTH, max(360, space.width() - 32))
        self.card.setFixedWidth(width)
        layout = self.card.layout()
        if self.CARD_HEIGHT is not None:
            height = self.CARD_HEIGHT
        elif layout is not None and layout.hasHeightForWidth():
            height = layout.totalHeightForWidth(width)
        else:
            height = self.card.sizeHint().height()
        if space is not None:
            height = min(height, max(260, space.height() - 32))
        self.card.setFixedHeight(height)
        if space is not None:
            self.setGeometry(space)
        else:
            self.resize(width, height)

    def showEvent(self, event):
        pad_number_fields(self)
        self._fit()
        host = self._host()
        if host is not None:
            host.installEventFilter(self)
        super().showEvent(event)

    def hideEvent(self, event):
        host = self._host()
        if host is not None:
            host.removeEventFilter(self)
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move) and watched is self._host():
            self._fit()
        return False

    def paintEvent(self, event):
        if self._host() is not None:
            QPainter(self).fillRect(self.rect(), self.DIM)

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.reject()  # a click beside the card closes it, like a menu
            event.accept()
            return
        super().mousePressEvent(event)


def pad_number_fields(root):
    """Number, time and date fields draw their text in an inner line edit that the stylesheet padding
    does not reach on Windows: «09:00» touched the left edge. Give that inner field a margin."""
    from PySide6.QtWidgets import QAbstractSpinBox
    for field in root.findChildren(QAbstractSpinBox):
        inner = field.findChild(QLineEdit)
        if inner is not None and inner.textMargins().left() < 6:
            inner.setTextMargins(6, 0, 0, 0)


def _close_button(callback):
    close = QPushButton()
    close.setObjectName("PickerClose")
    set_button_icon(close, "x", size=18, role="muted")
    close.setToolTip(tr("Закрыть"))
    close.setAccessibleName(tr("Закрыть"))
    close.setCursor(Qt.CursorShape.PointingHandCursor)
    close.setFixedSize(32, 32)
    close.clicked.connect(callback)
    return close


def _icon_box(name, *, box=36, size=19, object_name="TileIcon"):
    mark = QLabel()
    mark.setObjectName(object_name)
    mark.setProperty("jarvisIconBoxSize", box)
    mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
    set_label_icon(mark, name, size=size, role="default")
    mark.setFixedSize(box, box)
    return mark


# ---------------------------------------------------------------- message and text cards (0.4.5n)
#
# Drop-in replacements for QMessageBox / QInputDialog: the same calls (static question/warning/
# information/critical, getText/getMultiLineText, and the instance API Jarvis uses), but drawn as a
# Jarvis card over the window instead of a Windows dialog with its own title bar and English
# «Yes / No / OK / Cancel» buttons. Modules import them under the Qt names.

_STANDARD = QMessageBox.StandardButton
# (button, label, accepts) in the order they are shown: the ones that go back first, «yes» last
_STANDARD_BUTTONS = (
    (_STANDARD.Cancel, "Отмена", False), (_STANDARD.Close, "Закрыть", False), (_STANDARD.No, "Нет", False),
    (_STANDARD.Abort, "Прервать", False), (_STANDARD.Ignore, "Пропустить", False),
    (_STANDARD.Discard, "Не сохранять", False), (_STANDARD.Open, "Открыть", True),
    (_STANDARD.Retry, "Повторить", True), (_STANDARD.Apply, "Применить", True),
    (_STANDARD.Save, "Сохранить", True), (_STANDARD.Ok, "OK", True), (_STANDARD.Yes, "Да", True),
)
_ACCEPT_ROLES = (QMessageBox.ButtonRole.AcceptRole, QMessageBox.ButtonRole.YesRole,
                 QMessageBox.ButtonRole.ApplyRole)
_ICONS = {QMessageBox.Icon.Question: ("circle-question-mark", "accent"),
          QMessageBox.Icon.Warning: ("circle-alert", "warning"),
          QMessageBox.Icon.Critical: ("circle-x", "danger"),
          QMessageBox.Icon.Information: ("info", "accent")}


def _active_window():
    from PySide6.QtWidgets import QApplication
    window = QApplication.activeWindow()
    if window is None:
        window = next((widget for widget in QApplication.topLevelWidgets()
                       if widget.isVisible() and widget.inherits("QMainWindow")), None)
    return window


class MessageBox(ScrimDialog):
    """A Jarvis card with a title, a message, an optional note and buttons (QMessageBox-compatible)."""

    StandardButton = QMessageBox.StandardButton
    ButtonRole = QMessageBox.ButtonRole
    Icon = QMessageBox.Icon
    CARD_WIDTH = 470
    CARD_HEIGHT = None

    def __init__(self, parent=None):
        super().__init__(parent if parent is not None else _active_window())
        self.setObjectName("MessageCard")
        self.setWindowTitle("Jarvis")
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(12)
        header.setSpacing(9)
        self.mark = QLabel()
        self.mark.setObjectName("MessageMark")
        self.mark.setFixedSize(22, 22)
        self.mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mark.hide()
        header.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignVCenter)
        self.title = QLabel()
        self.title.setObjectName("FullAccessTitle")
        self.title.setWordWrap(True)
        self.title.setProperty("i18n_skip", True)
        header.addWidget(self.title, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)
        self.message = QLabel()
        self.message.setObjectName("FullAccessText")
        self.message.setWordWrap(True)
        self.message.setProperty("i18n_skip", True)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.message)
        self.note = QLabel()
        self.note.setObjectName("PickerSubtitle")
        self.note.setWordWrap(True)
        self.note.setProperty("i18n_skip", True)
        self.note.hide()
        layout.addWidget(self.note)
        self.extra = QVBoxLayout()  # input fields of InputDialog
        layout.addLayout(self.extra)
        layout.addSpacing(4)
        self.buttons_row = QHBoxLayout()
        self.buttons_row.setSpacing(8)
        self.buttons_row.addStretch(1)
        layout.addLayout(self.buttons_row)
        self._buttons = []          # [(QPushButton, standard button or None, role)]
        self._clicked = None
        self._default = None
        self._escape = None

    # ---- QMessageBox-like API ----

    def setWindowTitle(self, text):
        super().setWindowTitle(text)
        if hasattr(self, "title"):
            self.title.setText(text)

    def setText(self, text):
        self.message.setText(text)

    def text(self):
        return self.message.text()

    def setInformativeText(self, text):
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def setTextFormat(self, text_format):
        self.message.setTextFormat(text_format)
        self.note.setTextFormat(text_format)

    def setIcon(self, kind):
        name, role = _ICONS.get(kind, (None, None))
        if name is None:
            self.mark.hide()
            return
        self.mark.setProperty("jarvisIconBoxSize", 22)
        set_label_icon(self.mark, name, size=20, role=role)
        self.mark.show()

    def setIconPixmap(self, pixmap):
        self.mark.setPixmap(pixmap.scaled(22, 22, Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))
        self.mark.show()

    def setStandardButtons(self, buttons):
        for button, _standard, _role in list(self._buttons):
            button.deleteLater()
        self._buttons.clear()
        for standard, label, _accepts in _STANDARD_BUTTONS:
            if buttons & standard:
                self.addButton(standard)

    def addButton(self, button, role=None):
        """addButton(StandardButton) or addButton(text, ButtonRole) — returns the QPushButton."""
        standard = None
        if isinstance(button, QMessageBox.StandardButton):
            standard = button
            label, accepts = next(((text, yes) for value, text, yes in _STANDARD_BUTTONS if value == button),
                                  ("OK", True))
            role = QMessageBox.ButtonRole.AcceptRole if accepts else QMessageBox.ButtonRole.RejectRole
            text = tr(label)
        else:
            text = str(button)
            role = role if role is not None else QMessageBox.ButtonRole.AcceptRole
        widget = QPushButton(text)
        primary = role in _ACCEPT_ROLES
        widget.setObjectName("MessageConfirm" if primary else "FullAccessCancel")
        widget.setAutoDefault(False)
        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        widget.setMinimumWidth(96)
        widget.setMinimumHeight(36)
        widget.clicked.connect(lambda _checked=False, chosen=widget: self._choose(chosen))
        self._buttons.append((widget, standard, role))
        # «yes»-type buttons stay at the right end, as in the other Jarvis cards
        position = self.buttons_row.count() if primary else self.buttons_row.count() - sum(
            1 for _b, _s, other in self._buttons[:-1] if other in _ACCEPT_ROLES)
        self.buttons_row.insertWidget(position, widget)
        return widget

    def button(self, standard):
        return next((widget for widget, value, _role in self._buttons if value == standard), None)

    def setDefaultButton(self, button):
        widget = self.button(button) if isinstance(button, QMessageBox.StandardButton) else button
        self._default = widget
        for other, _standard, _role in self._buttons:
            other.setDefault(other is widget)

    def setEscapeButton(self, button):
        self._escape = self.button(button) if isinstance(button, QMessageBox.StandardButton) else button

    def clickedButton(self):
        return self._clicked

    def buttons(self):
        return [button for button, _standard, _role in self._buttons]

    def buttonRole(self, widget):
        return next((role for button, _standard, role in self._buttons if button is widget),
                    QMessageBox.ButtonRole.InvalidRole)

    def standardButton(self, widget):
        value = next((value for button, value, _role in self._buttons if button is widget), None)
        return value if value is not None else _STANDARD.NoButton  # a button with its own text

    def _escape_button(self):
        if self._escape is not None:
            return self._escape
        for wanted in (_STANDARD.Cancel, _STANDARD.No, _STANDARD.Close):
            if self.button(wanted) is not None:
                return self.button(wanted)
        rejecting = [button for button, _standard, role in self._buttons if role not in _ACCEPT_ROLES]
        return rejecting[0] if rejecting else (self._buttons[0][0] if len(self._buttons) == 1 else None)

    def _code(self, widget):
        standard = self.standardButton(widget)
        if standard != _STANDARD.NoButton:
            return int(standard.value)
        return next((index for index, (button, _s, _r) in enumerate(self._buttons) if button is widget), 0)

    def _choose(self, widget):
        self._clicked = widget
        self.done(self._code(widget))

    def reject(self):
        if self._clicked is None:
            self._clicked = self._escape_button()
        if self._clicked is not None:
            self.done(self._code(self._clicked))
        else:
            super().reject()

    def exec(self):
        if not self._buttons:
            self.addButton(_STANDARD.Ok)
        if self._default is None:
            accepting = [button for button, _standard, role in self._buttons if role in _ACCEPT_ROLES]
            if accepting:
                self.setDefaultButton(accepting[-1])
        if self._destructive():  # deleting / irreversible: the red button of «Full access»
            for button, _standard, role in self._buttons:
                if role in _ACCEPT_ROLES:
                    button.setObjectName("FullAccessConfirm")
        translate_widgets(self.card, get_ui_language())
        result = super().exec()
        standard = self.standardButton(self._clicked) if self._clicked is not None else _STANDARD.NoButton
        return standard if standard != _STANDARD.NoButton else result

    DESTRUCTIVE_WORDS = ("удал", "безвозвратно", "очист", "delete", "remove", "erase", "șterge", "sterge",
                         "golește", "elimin")

    def _destructive(self) -> bool:
        words = (self.title.text() + " " + self.message.text()).casefold()
        return self.message.text().lstrip().startswith("⚠") or any(word in words for word in self.DESTRUCTIVE_WORDS)

    # ---- the static calls ----

    @classmethod
    def _show(cls, kind, parent, title, text, buttons, default):
        box = cls(parent)
        box.setIcon(kind)
        box.setWindowTitle(title)
        box.setText(text)
        box.setStandardButtons(buttons)
        if default not in (None, _STANDARD.NoButton) and box.button(default) is not None:
            box.setDefaultButton(default)
        answer = box.exec()
        return answer if isinstance(answer, QMessageBox.StandardButton) else _STANDARD.NoButton

    @classmethod
    def question(cls, parent, title, text, buttons=_STANDARD.Yes | _STANDARD.No, defaultButton=_STANDARD.NoButton):
        return cls._show(QMessageBox.Icon.Question, parent, title, text, buttons, defaultButton)

    @classmethod
    def information(cls, parent, title, text, buttons=_STANDARD.Ok, defaultButton=_STANDARD.NoButton):
        return cls._show(QMessageBox.Icon.Information, parent, title, text, buttons, defaultButton)

    @classmethod
    def warning(cls, parent, title, text, buttons=_STANDARD.Ok, defaultButton=_STANDARD.NoButton):
        return cls._show(QMessageBox.Icon.Warning, parent, title, text, buttons, defaultButton)

    @classmethod
    def critical(cls, parent, title, text, buttons=_STANDARD.Ok, defaultButton=_STANDARD.NoButton):
        return cls._show(QMessageBox.Icon.Critical, parent, title, text, buttons, defaultButton)


class InputDialog:
    """getText / getMultiLineText as Jarvis cards; the same return value as QInputDialog: (text, accepted)."""

    @staticmethod
    def _ask(parent, title, label, text, multiline):
        box = MessageBox(parent)
        box.setWindowTitle(title)
        box.setText(label)
        field = QPlainTextEdit(text) if multiline else QLineEdit(text)
        field.setObjectName("CardInput")
        if multiline:
            field.setMinimumHeight(140)
        box.extra.addWidget(field)
        box.addButton(_STANDARD.Cancel)
        done = box.addButton(tr("Готово"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(done)
        if not multiline:
            field.returnPressed.connect(done.click)
        QTimer.singleShot(0, field.setFocus)
        box.exec()
        value = field.toPlainText() if multiline else field.text()
        return value, box.clickedButton() is done

    @staticmethod
    def getText(parent, title, label, echo=QLineEdit.EchoMode.Normal, text="", *args, **kwargs):
        return InputDialog._ask(parent, title, label, text, False)

    @staticmethod
    def getMultiLineText(parent, title, label, text="", *args, **kwargs):
        return InputDialog._ask(parent, title, label, text, True)
