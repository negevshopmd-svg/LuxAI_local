"""How Jarvis confirms actions (0.4.4v): a picker next to «+» in the chat bar, like the one in coding assistants.

Three modes, kept in config.json as ``permission_mode``:

- ``ask``  — ask before EVERY action (the old «confirm also ordinary actions» setting);
- ``auto`` — the default: ordinary actions run at once, only risky ones (⚠: closing another program, emptying
  the Recycle Bin, scripts, sleep / shutdown, sending in Discord, cloud screenshots…) ask;
- ``full`` — full access: nothing asks. Each action that would have asked is written into the chat instead.
  Commands that come from Telegram (PC Control) keep asking on the PC for ⚠ steps, as that extension promises.

Turning on full access needs a confirmation in a card drawn over the window that lists what it allows.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from luxai.icons import set_button_icon, set_label_icon
from luxai.ui_i18n import get_ui_language, normalize_language

MODES = ("ask", "auto", "full")
DEFAULT_MODE = "auto"
MODE_ICONS = {"ask": "lock-keyhole", "auto": "shield-check", "full": "circle-alert"}

_TEXTS = {
    "ask": (("Запрашивать разрешение", "Ask permission", "Cere permisiunea"),
            ("Всегда спрашивать перед любым действием на компьютере",
             "Always ask before any action on this PC",
             "Întreabă mereu înainte de orice acțiune pe calculator")),
    "auto": (("Подтверждать за меня", "Confirm for me", "Confirmă în locul meu"),
             ("Спрашивать только перед потенциально опасными действиями",
              "Ask only before potentially unsafe actions",
              "Întreabă doar înainte de acțiunile potențial periculoase")),
    "full": (("Полный доступ", "Full access", "Acces complet"),
             ("Без вопросов: Jarvis выполняет любые действия с файлами, программами и интернетом",
              "No questions: Jarvis carries out any action with files, programs and the internet",
              "Fără întrebări: Jarvis face orice acțiune cu fișiere, programe și internet")),
}
_MENU_TITLE = ("Как подтверждать действия Jarvis?", "How should Jarvis confirm actions?",
               "Cum confirmă Jarvis acțiunile?")
_BUTTON_TIP = ("Изменить разрешения", "Change permissions", "Schimbă permisiunile")
_DIALOG = {
    "title": ("Включить полный доступ?", "Turn on full access?", "Activezi accesul complet?"),
    "intro": ("Jarvis сможет выполнять команды, открывать сайты, а также создавать, изменять и удалять файлы на "
              "этом компьютере без вашего разрешения. Это включает, помимо прочего:",
              "Jarvis will be able to run commands, open sites, and create, change and delete files on this PC "
              "without your permission. This includes, among other things:",
              "Jarvis va putea rula comenzi, deschide site-uri și crea, modifica sau șterge fișiere pe acest "
              "calculator fără permisiunea ta. Asta include, printre altele:"),
    "items": (
        ("folder", ("Файлы и папки", "Files and folders", "Fișiere și foldere"),
         ("Создавать, изменять, перемещать и удалять файлы, очищать корзину",
          "Create, change, move and delete files, empty the Recycle Bin",
          "Creează, modifică, mută și șterge fișiere, golește Coșul de reciclare")),
        ("terminal", ("Программы и команды", "Programs and commands", "Programe și comenzi"),
         ("Запускать скрипты и программы, закрывать окна, сон и выключение ПК",
          "Run scripts and programs, close windows, put the PC to sleep or shut it down",
          "Rulează scripturi și programe, închide ferestre, pune PC-ul în repaus sau îl oprește")),
        ("globe", ("Интернет и сообщения", "Internet and messages", "Internet și mesaje"),
         ("Открывать сайты, отправлять сообщения в Discord, передавать снимки окон облачному ИИ",
          "Open sites, send messages in Discord, give window screenshots to the cloud AI",
          "Deschide site-uri, trimite mesaje în Discord, trimite capturi de ecran AI-ului cloud")),
    ),
    "risk": ("Это связано с рисками: ошибка распознавания или план облачного ИИ выполнятся сразу, без проверки. "
             "Каждое такое действие записывается в чат. Команды из Telegram по-прежнему спрашивают на ПК. "
             "Полный доступ можно выключить здесь же.",
             "This carries risks: a misheard command or a cloud AI plan runs at once, unchecked. Each such action is "
             "written into the chat. Commands from Telegram still ask on the PC. Full access can be turned off "
             "right here.",
             "Asta are riscuri: o comandă înțeleasă greșit sau un plan al AI-ului cloud rulează imediat, fără "
             "verificare. Fiecare astfel de acțiune e scrisă în chat. Comenzile din Telegram tot întreabă pe PC. "
             "Accesul complet se poate opri tot de aici."),
    "cancel": ("Отменить", "Cancel", "Anulează"),
    "confirm": ("Подтвердить", "Confirm", "Confirmă"),
}
_RAN = ("Полный доступ — выполнено без вопроса:", "Full access — done without asking:",
        "Acces complet — făcut fără întrebare:")


def _pick(texts, language=None) -> str:
    return texts[{"ru": 0, "en": 1, "ro": 2}[normalize_language(language or get_ui_language())]]


def permission_mode(cfg) -> str:
    """The mode in force; an old config without it keeps its meaning (confirm_all_actions → ask)."""
    mode = cfg.get("permission_mode") if isinstance(cfg, dict) else None
    if mode in MODES:
        return mode
    return "ask" if isinstance(cfg, dict) and cfg.get("confirm_all_actions") is True else DEFAULT_MODE


def needs_confirmation(mode: str, *, risky: bool, force: bool, remote: bool) -> bool:
    """Whether an action asks first. Full access never asks for what was started on this PC; a remote (Telegram)
    command is treated as in the default mode, so its ⚠ steps still ask on the PC."""
    if mode == "full" and not remote:
        return False
    if mode == "ask":
        return True
    return bool(risky or force)


def mode_after_settings(previous: str, ask_everything: bool) -> str:
    """The settings page has only «confirm also ordinary actions»: ticked → ask; unticked leaves auto / full as they
    were and turns ask back into the default."""
    if ask_everything:
        return "ask"
    return DEFAULT_MODE if previous == "ask" else previous


def ran_without_asking(description: str, language=None) -> str:
    text = str(description).strip()
    if text.startswith("⚠"):
        text = text[1:].strip()
    return _pick(_RAN, language) + " " + " ".join(text.split())[:300]


class PermissionButton(QPushButton):
    """«✋ Ask permission» / «🛡 Confirm for me» / «⚠ Full access» next to + in the chat bar."""
    mode_changed = Signal(str)

    def __init__(self, mode=DEFAULT_MODE, parent=None):
        super().__init__(parent)
        self.setObjectName("PermissionModeButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(30)
        self._mode = mode if mode in MODES else DEFAULT_MODE
        self._language = normalize_language(get_ui_language())
        self._menu = None
        self._overlay = None
        self.clicked.connect(self.open_menu)
        self._refresh()

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str):
        """Show ``mode`` (no signal: used when the setting changed elsewhere)."""
        if mode in MODES and mode != self._mode:
            self._mode = mode
            self._refresh()

    def set_language(self, language):
        self._language = normalize_language(language)
        self._refresh()

    def _refresh(self):
        self.setText(_pick(_TEXTS[self._mode][0], self._language))
        self.setToolTip(_pick(_BUTTON_TIP, self._language))
        self.setAccessibleName(_pick(_BUTTON_TIP, self._language) + ": " + self.text())
        self.setProperty("full", self._mode == "full")
        set_button_icon(self, MODE_ICONS[self._mode], size=15, role="permission" if self._mode == "full" else "muted")
        self.style().unpolish(self)
        self.style().polish(self)

    def open_menu(self):
        self._menu = PermissionMenu(self._mode, self._language, self.window())
        self._menu.chosen.connect(self._choose)
        self._menu.show_above(self)

    def _choose(self, mode: str):
        if mode == self._mode:
            return
        if mode == "full":  # only after «Confirm» in the card drawn over the window
            self._overlay = FullAccessOverlay(self._language, self.window())
            self._overlay.finished.connect(lambda accepted: accepted and self._apply("full"))
            self._overlay.open()
            return
        self._apply(mode)

    def _apply(self, mode: str):
        self._overlay = None
        if mode == self._mode:
            return
        self._mode = mode
        self._refresh()
        self.mode_changed.emit(mode)


class _OptionRow(QPushButton):
    """One mode in the menu: icon, title, description and a check mark on the current one."""

    def __init__(self, mode: str, current: bool, language: str, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.setObjectName("PermissionOption")
        self.setProperty("full", mode == "full")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        title_text, detail_text = (_pick(texts, language) for texts in _TEXTS[mode])
        self.setAccessibleName(title_text)
        self.setAccessibleDescription(detail_text)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(11)
        glyph = QLabel()
        glyph.setObjectName("PermissionOptionIcon")
        set_label_icon(glyph, MODE_ICONS[mode], size=17, role="permission" if mode == "full" else "default")
        row.addWidget(glyph, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        title = QLabel(title_text)
        title.setObjectName("PermissionOptionTitle")
        title.setProperty("full", mode == "full")
        detail = QLabel(detail_text)
        detail.setObjectName("PermissionOptionDetail")
        detail.setProperty("full", mode == "full")
        detail.setWordWrap(True)
        for label in (title, detail):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            texts.addWidget(label)
        row.addLayout(texts, 1)
        check = QLabel()
        check.setObjectName("PermissionOptionCheck")
        if current:
            set_label_icon(check, "check", size=16, role="permission" if mode == "full" else "accent")
        else:
            check.setFixedSize(16, 16)
        row.addWidget(check, 0, Qt.AlignmentFlag.AlignVCenter)
        for widget in (glyph, check):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()


class PermissionMenu(QWidget):
    """The popup above the button: the question and the three modes. A see-through window holding a rounded card
    (``PermissionMenu`` in the style sheet), so the corners stay round."""
    chosen = Signal(str)

    WIDTH = 440

    def __init__(self, current: str, language: str, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.current = current
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(self.WIDTH)
        window = QVBoxLayout(self)
        window.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame(self)
        self.card.setObjectName("PermissionMenu")
        window.addWidget(self.card)
        outer = QVBoxLayout(self.card)
        outer.setContentsMargins(6, 8, 6, 6)
        outer.setSpacing(2)
        title = QLabel(_pick(_MENU_TITLE, language))
        title.setObjectName("PermissionMenuTitle")
        title.setTextFormat(Qt.TextFormat.PlainText)
        outer.addWidget(title)
        self.rows = []
        for mode in MODES:
            row = _OptionRow(mode, mode == current, language, self.card)
            row.clicked.connect(lambda _checked=False, chosen=mode: self._pick(chosen))
            outer.addWidget(row)
            self.rows.append(row)
        self.adjustSize()

    def _pick(self, mode: str):
        self.close()
        self.chosen.emit(mode)

    def show_above(self, anchor: QWidget):
        """Open just above ``anchor`` (below it when there is no room), kept on the anchor's screen."""
        self.adjustSize()
        size = self.sizeHint().expandedTo(QSize(self.WIDTH, 0))
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        x, y = top_left.x() - 6, top_left.y() - size.height() - 6
        screen = anchor.screen() or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            if y < area.top():
                y = top_left.y() + anchor.height() + 6
            x = max(area.left() + 4, min(x, area.right() - size.width() - 4))
            y = max(area.top() + 4, min(y, area.bottom() - size.height() - 4))
        self.move(x, y)
        self.show()
        for row in self.rows:  # the keyboard starts on the mode in force
            if row.mode == self.current:
                row.setFocus()


class FullAccessOverlay(QWidget):
    """«Turn on full access?» drawn INSIDE the Jarvis window (like ChatGPT): the window is dimmed and a card sits
    in the middle. It is part of the app — no separate window to drag around. A click beside the card, Esc or
    «Cancel» closes it without changing anything; «Confirm» turns full access on. ``finished(bool)`` reports it."""
    finished = Signal(bool)

    CARD_WIDTH = 540
    DIM = QColor(0, 0, 0, 150)

    def __init__(self, language=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("FullAccessOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._done = False
        language = normalize_language(language or get_ui_language())
        self.card = QFrame(self)
        self.card.setObjectName("FullAccessCard")
        self.card.setFixedWidth(self.CARD_WIDTH)
        self.card.setAccessibleName(_pick(_DIALOG["title"], language))
        outer = QVBoxLayout(self.card)
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(9)
        warning = QLabel()
        set_label_icon(warning, "circle-alert", size=20, role="permission")
        head.addWidget(warning)
        self.title = self._text(_pick(_DIALOG["title"], language), "FullAccessTitle")
        head.addWidget(self.title, 1)
        outer.addLayout(head)
        outer.addWidget(self._text(_pick(_DIALOG["intro"], language), "FullAccessText"))
        box = QFrame()
        box.setObjectName("FullAccessItems")
        items = QVBoxLayout(box)
        items.setContentsMargins(14, 12, 14, 12)
        items.setSpacing(12)
        for name, head_text, detail_text in _DIALOG["items"]:
            row = QHBoxLayout()
            row.setSpacing(12)
            glyph = QLabel()
            set_label_icon(glyph, name, size=18, role="accent")
            row.addWidget(glyph, 0, Qt.AlignmentFlag.AlignTop)
            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(self._text(_pick(head_text, language), "FullAccessItemTitle"))
            texts.addWidget(self._text(_pick(detail_text, language), "FullAccessItemText"))
            row.addLayout(texts, 1)
            items.addLayout(row)
        outer.addWidget(box)
        outer.addWidget(self._text(_pick(_DIALOG["risk"], language), "FullAccessText"))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QPushButton(_pick(_DIALOG["cancel"], language))
        self.cancel_button.setObjectName("FullAccessCancel")
        self.cancel_button.clicked.connect(lambda: self.finish(False))
        self.confirm_button = QPushButton(_pick(_DIALOG["confirm"], language))
        self.confirm_button.setObjectName("FullAccessConfirm")
        set_button_icon(self.confirm_button, "circle-alert", size=15, role="danger")
        self.confirm_button.clicked.connect(lambda: self.finish(True))
        for button in (self.cancel_button, self.confirm_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(36)
            button.setAutoDefault(False)
            buttons.addWidget(button)
        outer.addLayout(buttons)
        if parent is not None:
            parent.installEventFilter(self)

    @staticmethod
    def _text(text: str, name: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(name)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        return label

    def open(self):
        """Cover the whole window, put the card in the middle and give it the keyboard (Cancel first)."""
        self._fit()
        self.show()
        self.raise_()
        self.cancel_button.setFocus()

    def _fit(self):
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        width = min(self.CARD_WIDTH, max(320, self.width() - 32))
        self.card.setFixedWidth(width)
        height = self.card.layout().totalHeightForWidth(width) if self.card.layout().hasHeightForWidth() \
            else self.card.sizeHint().height()
        height = min(height, max(200, self.height() - 32))
        self.card.setFixedHeight(height)
        self.card.move(max(0, (self.width() - width) // 2), max(0, (self.height() - height) // 2))

    def eventFilter(self, watched, event):
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self._fit()
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.DIM)

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.finish(False)  # a click beside the card closes it, like a menu
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.finish(False)
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            focused = self.focusWidget()
            if focused in (self.cancel_button, self.confirm_button):
                focused.click()
            return
        event.accept()  # nothing typed here reaches the chat behind

    def focusNextPrevChild(self, next_child):
        """Tab stays on the two buttons; the chat behind cannot be reached while this is open."""
        target = self.confirm_button if self.focusWidget() is self.cancel_button else self.cancel_button
        target.setFocus(Qt.FocusReason.TabFocusReason)
        return True

    def finish(self, accepted: bool):
        if self._done:
            return
        self._done = True
        parent = self.parentWidget()
        if parent is not None:
            parent.removeEventFilter(self)
        self.hide()
        self.finished.emit(bool(accepted))
        self.close()
