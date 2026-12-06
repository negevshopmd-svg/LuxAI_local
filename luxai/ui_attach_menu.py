"""The «+» menu of the chat (0.4.5b): a rounded card above the button, like the one in chat assistants —
an icon, a name and the shortcut on the right — instead of the plain system menu («Файлы…», «Папку…»).

Two choices: files or photos (also Ctrl+U in the chat) and a whole folder. A click beside it, Esc or a choice
closes it. Same look as the permission menu next to it (``ui_permissions.PermissionMenu``).
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from luxai.icons import set_label_icon
from luxai.ui_i18n import get_ui_language, normalize_language

FILES_SHORTCUT = "Ctrl+U"
ITEMS = (
    ("files", "file-plus-corner", ("Добавить файлы или фото", "Add files or photos", "Adaugă fișiere sau fotografii"),
     FILES_SHORTCUT),
    ("folder", "folder-plus", ("Добавить папку", "Add folder", "Adaugă un folder"), ""),
    ("slash", "terminal", ("Команды со слешем", "Slash commands", "Comenzi cu slash"), "/"),  # 0.4.5c
)


def close_on_outside_press(popup: QWidget, event) -> bool:
    """A press outside a popup menu closes it (True: handled). When the press is on the button that opened it
    (0.4.5d), the press is NOT replayed to that button — otherwise the same click opened the menu again at once,
    instead of closing it."""
    if popup.rect().contains(event.position().toPoint()):
        return False
    anchor = getattr(popup, "anchor", None)
    if anchor is not None and anchor.isVisible():
        local = anchor.mapFromGlobal(event.globalPosition().toPoint())
        if anchor.rect().contains(local):
            popup.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, True)
    popup.close()
    return True


def place_above(popup: QWidget, anchor: QWidget, *, dx: int, gap: int, width: int) -> None:
    """Show ``popup`` just above ``anchor`` (below when there is no room), kept on the anchor's screen. Placed
    again once shown (0.4.5d): before that its height is only a guess — the permission menu came out ~28 px
    lower than planned and covered its own button."""
    popup.anchor = anchor

    def spot(size):
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        x, y = top_left.x() + dx, top_left.y() - size.height() - gap
        screen = anchor.screen() or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            if y < area.top():
                y = top_left.y() + anchor.height() + gap
            x = max(area.left() + 4, min(x, area.right() - size.width() - 4))
            y = max(area.top() + 4, min(y, area.bottom() - size.height() - 4))
        return QPoint(x, y)

    popup.adjustSize()
    popup.move(spot(popup.sizeHint().expandedTo(QSize(width, 0))))
    popup.show()
    popup.move(spot(popup.size()))


class RowKeys(QObject):
    """Keyboard and mouse choice in a popup menu (0.4.5f). Nothing looks chosen when the menu opens: the first row
    used to get the keyboard focus, which the style drew like the mouse — it looked picked and stayed lit while the
    mouse was on another row. Now only the row under the mouse is lit; ↑/↓ light a row («current»), Enter / Space
    run it, Esc closes; moving the mouse onto a row clears the keyboard's."""

    def __init__(self, popup: QWidget, rows):
        super().__init__(popup)
        self.popup = popup
        self.rows = list(rows)
        self.index = -1
        for row in self.rows:
            row.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the popup itself takes the keys
            row.installEventFilter(self)

    def mark(self, index: int):
        self.index = index
        for position, row in enumerate(self.rows):
            row.setProperty("current", position == index)
            row.style().unpolish(row)
            row.style().polish(row)

    def key(self, event) -> bool:
        key = event.key()
        count = len(self.rows)
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up) and count:
            step = 1 if key == Qt.Key.Key_Down else -1
            self.mark((self.index + step) % count if self.index >= 0 else (0 if step > 0 else count - 1))
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.index >= 0:
            self.rows[self.index].click()
            return True
        if key == Qt.Key.Key_Escape:
            self.popup.close()
            return True
        return False

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Enter and self.index >= 0:
            self.mark(-1)
        return False


def _pick(texts, language) -> str:
    return texts[{"ru": 0, "en": 1, "ro": 2}[normalize_language(language or get_ui_language())]]


class _Item(QPushButton):
    def __init__(self, key: str, glyph: str, title: str, shortcut: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.setObjectName("AttachMenuItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(38)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(11)
        icon_label = QLabel()
        set_label_icon(icon_label, glyph, size=17, role="default")
        row.addWidget(icon_label)
        name = QLabel(title)
        name.setObjectName("AttachMenuTitle")
        name.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(name, 1)
        hint = QLabel(shortcut)
        hint.setObjectName("AttachMenuShortcut")
        hint.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(hint)
        for label in (icon_label, name, hint):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


class AttachMenu(QWidget):
    """See-through popup window holding the rounded card (the corners stay round)."""
    chosen = Signal(str)  # «files» | «folder» | «slash»

    WIDTH = 300

    def __init__(self, language=None, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(self.WIDTH)
        window = QVBoxLayout(self)
        window.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame(self)
        self.card.setObjectName("AttachMenu")
        window.addWidget(self.card)
        outer = QVBoxLayout(self.card)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(2)
        self.items = []
        for key, glyph, titles, shortcut in ITEMS:
            item = _Item(key, glyph, _pick(titles, language), shortcut, self.card)
            item.clicked.connect(lambda _checked=False, chosen=key: self._choose(chosen))
            outer.addWidget(item)
            self.items.append(item)
        self.keys = RowKeys(self, self.items)
        self.adjustSize()

    def _choose(self, key: str):
        self.close()
        self.chosen.emit(key)

    def mousePressEvent(self, event):
        if not close_on_outside_press(self, event):
            super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self.keys.key(event):
            super().keyPressEvent(event)

    def show_above(self, anchor: QWidget):
        """Left-aligned with ``anchor``, just above it (below when there is no room), kept on its screen. Nothing is
        chosen yet (0.4.5f)."""
        place_above(self, anchor, dx=-4, gap=8, width=self.WIDTH)
        self.setFocus()
