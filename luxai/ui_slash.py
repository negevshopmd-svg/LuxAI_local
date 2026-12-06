"""Slash commands in the chat (0.4.5c): type «/» and a list of Jarvis' own commands opens above the message
field — it narrows while typing, ↑/↓ move, Enter or Tab run, Esc closes, and the highlighted command's
explanation stands to its right. The «+» menu has «Slash commands» too.

The list is drawn INSIDE the window (a child widget, not a popup), so the message field keeps the keyboard.
Each command calls something Jarvis already does (``MainWindow._slash_handlers``); nothing new is executed.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from luxai.ui_i18n import get_ui_language, normalize_language

# name, (ru, en, ro) explanation
COMMANDS = (
    ("help", ("Список команд со слешем", "List the slash commands", "Lista comenzilor cu slash")),
    ("clear", ("Очистить окно чата", "Clear the chat window", "Golește fereastra de chat")),
    ("cancel", ("Остановить текущую задачу", "Stop the task in progress", "Oprește sarcina în curs")),
    ("mic", ("Включить или выключить микрофон", "Turn the microphone on or off", "Pornește sau oprește microfonul")),
    ("quiet", ("Тихий режим: Jarvis отвечает только текстом", "Quiet mode: Jarvis answers in text only",
               "Mod silențios: Jarvis răspunde doar în scris")),
    ("screenshot", ("Сделать снимок экрана", "Take a screenshot", "Fă o captură de ecran")),
    ("ocr", ("Прочитать текст с экрана", "Read the text on the screen", "Citește textul de pe ecran")),
    ("captions", ("Показать или скрыть живые субтитры", "Show or hide live captions",
                  "Arată sau ascunde subtitrările live")),
    ("notes", ("Начать или закончить запись встречи", "Start or stop meeting notes",
               "Pornește sau oprește notițele de ședință")),
    ("home", ("Открыть главную страницу", "Open the home page", "Deschide pagina principală")),
    ("commands", ("Открыть мои команды", "Open my commands", "Deschide comenzile mele")),
    ("extensions", ("Открыть расширения", "Open extensions", "Deschide extensiile")),
    ("settings", ("Открыть настройки", "Open settings", "Deschide setările")),
    ("ask", ("Спрашивать перед каждым действием", "Ask before every action", "Întreabă înainte de orice acțiune")),
    ("auto", ("Спрашивать только перед опасными действиями", "Ask only before risky actions",
              "Întreabă doar înainte de acțiunile riscante")),
    ("full", ("Полный доступ без вопросов (с подтверждением)", "Full access, no questions (asks to confirm)",
              "Acces complet, fără întrebări (cere confirmare)")),
    ("restart-mic", ("Перезапустить микрофон", "Restart the microphone", "Repornește microfonul")),
    ("diagnostics", ("Сохранить отчёт диагностики", "Save a diagnostics report", "Salvează un raport de diagnostic")),
    ("quit", ("Закрыть Jarvis", "Close Jarvis", "Închide Jarvis")),
)
NAMES = tuple(name for name, _texts in COMMANDS)
ROW_HEIGHT = 30
MAX_ROWS = 10


def explanation(name: str, language=None) -> str:
    texts = dict(COMMANDS).get(name)
    if texts is None:
        return ""
    return texts[{"ru": 0, "en": 1, "ro": 2}[normalize_language(language or get_ui_language())]]


def matches(typed: str) -> list[str]:
    """Commands for what is typed after «/»: those starting with it first, then those containing it."""
    word = typed.casefold()
    first = [name for name in NAMES if name.startswith(word)]
    return first + [name for name in NAMES if word in name and name not in first]


def wanted(text: str) -> str | None:
    """The word after «/» while the list should be open, else None («/tim» → «tim»; «/timer 5» → None)."""
    if not text.startswith("/") or any(char.isspace() for char in text):
        return None
    return text[1:]


def help_text(language=None) -> str:
    return "\n".join(f"/{name} — {explanation(name, language)}" for name in NAMES)


class SlashList(QFrame):
    """The card with the commands, inside the window; the explanation bubble sits to its right."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("SlashMenu")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.list = QListWidget(self)
        self.list.setObjectName("SlashList")
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the message field keeps the keyboard
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # 0.4.5g: ONE lit row. The mouse moves the selection (as in chat assistants): the first row used to stay lit
        # while another one was lit under the mouse. Enter / Tab run the lit one; the explanation follows it.
        self.list.setMouseTracking(True)
        self.list.itemEntered.connect(self.list.setCurrentItem)
        layout.addWidget(self.list)
        self.hint = QLabel(parent)
        self.hint.setObjectName("SlashHint")
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(False)  # one line, like a tooltip (the explanations are short)
        self.hint.setMaximumWidth(380)
        self.hint.hide()
        self.list.currentRowChanged.connect(lambda _row: self._place_hint())
        self.hide()

    def fill(self, names: list[str], language: str):
        self._language = language
        self.list.clear()
        for name in names:
            item = QListWidgetItem("/" + name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setSizeHint(QSize(0, ROW_HEIGHT))
            self.list.addItem(item)
        if names:
            self.list.setCurrentRow(0)

    def current(self) -> str | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def move_selection(self, step: int):
        count = self.list.count()
        if count:
            self.list.setCurrentRow((self.list.currentRow() + step) % count)

    def show_above(self, anchor: QWidget, width: int = 240):
        parent = self.parentWidget()
        rows = min(MAX_ROWS, self.list.count())
        height = rows * ROW_HEIGHT + 12 + 4
        top_left = anchor.mapTo(parent, QPoint(0, 0))
        x = top_left.x() + 8
        y = max(8, top_left.y() - height - 6)
        self.setGeometry(x, y, width, min(height, max(80, top_left.y() - 14)))
        self.show()
        self.raise_()
        self._place_hint()

    def _place_hint(self):
        name = self.current()
        if not self.isVisible() or name is None:
            self.hint.hide()
            return
        self.hint.setText(explanation(name, getattr(self, "_language", None)))
        self.hint.adjustSize()
        rect = self.list.visualItemRect(self.list.currentItem())
        row_top = self.list.viewport().mapTo(self.parentWidget(), rect.topLeft()).y()
        parent = self.parentWidget()
        x = self.geometry().right() + 8
        if x + self.hint.width() > parent.width() - 8:  # no room on the right: below the list's right edge
            x = max(8, parent.width() - self.hint.width() - 8)
        self.hint.move(x, max(8, row_top + (rect.height() - self.hint.height()) // 2))
        self.hint.show()
        self.hint.raise_()

    def close_list(self):
        self.hide()
        self.hint.hide()


class SlashController(QObject):
    """Opens/narrows the list while «/word» is typed and handles ↑ ↓ Enter Tab Esc in the message field."""
    chosen = Signal(str)

    def __init__(self, field, anchor: QWidget, window: QWidget, language_of=None):
        super().__init__(field)
        self.field = field
        self.anchor = anchor
        self.window = window
        self.language_of = language_of or (lambda: None)
        self.panel = SlashList(window)
        self.panel.list.itemClicked.connect(lambda item: self._run(item.data(Qt.ItemDataRole.UserRole)))
        field.textChanged.connect(self.refresh)
        field.installEventFilter(self)

    @property
    def open(self) -> bool:
        return self.panel.isVisible()

    def refresh(self):
        typed = wanted(self.field.text())
        names = matches(typed) if typed is not None else []
        if not names:
            self.panel.close_list()
            return
        self.panel.fill(names, normalize_language(self.language_of() or get_ui_language()))
        self.panel.show_above(self.anchor)

    def start(self):
        """«Slash commands» in the + menu: put «/» in the field and open the full list."""
        self.field.setFocus()
        self.field.setText("/")
        self.refresh()

    def _run(self, name: str | None):
        if not name:
            return
        self.panel.close_list()
        self.field.setText("")
        self.chosen.emit(name)

    def eventFilter(self, watched, event):
        if watched is self.field and event.type() == QEvent.Type.KeyPress and self.open:
            key = event.key()
            if key == Qt.Key.Key_Down:
                self.panel.move_selection(1)
                return True
            if key == Qt.Key.Key_Up:
                self.panel.move_selection(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
                self._run(self.panel.current())
                return True
            if key == Qt.Key.Key_Escape:
                self.panel.close_list()
                return True
        if watched is self.field and event.type() == QEvent.Type.FocusOut and self.open:
            self.panel.close_list()
        return False
