"""«Add action» picker and the action settings card, drawn over the Jarvis window (0.4.5j).

Like «Full access» and Luxify's picker: the window behind is dimmed and a card sits in the middle.
It cannot be dragged around; a click beside the card, Esc or «Cancel» closes it. Each action is a
separate row (icon, title, description, an optional «changes the system» chip), never a multi-line
QPushButton. Colours come from the application stylesheet (luxai/styles.py), geometry is local.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from luxai.ui_i18n import tr, get_ui_language, translate_widgets
from luxai.icons import icon, set_button_icon, set_label_icon
from luxai.action_catalog import CATALOG, CATEGORIES, HOTKEYS, SINGLE_KEYS, validate_step
from luxai.command_registry import APP_TARGETS
from luxai.file_actions import ALLOWED_LOCATIONS
from luxai.steam_games import GAMES

APP_LABELS = {
    "telegram": "Telegram", "discord": "Discord", "steam": "Steam",
    "chrome": "Google Chrome", "firefox": "Mozilla Firefox",
    "edge": "Microsoft Edge", "spotify": "Spotify",
    "notepad": "Блокнот", "calculator": "Калькулятор",
    "word": "Microsoft Word",
    "explorer": "Проводник Windows",
}
LOCATION_LABELS = {
    "desktop": "Рабочий стол", "documents": "Документы",
    "downloads": "Загрузки",
}
CATEGORY_ICONS = dict(CATEGORIES)
# (shown text, saved value) — the order _combo() expects
SLEEP_MODES = (("Поставить на паузу", "pause"), ("Выключить звук", "mute"), ("Заблокировать экран", "lock"),
               ("Перевести в сон", "sleep"), ("Выключить компьютер", "shutdown"))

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


class ActionTile(QFrame):
    """One selectable row: icon box, title over description, an optional «changes the system» chip."""
    clicked = Signal(str)
    activated = Signal(str)

    def __init__(self, details, parent=None):
        super().__init__(parent)
        self.action_id = details["id"]
        self.setObjectName("ActionTile")
        self.setProperty("chosen", False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setMinimumHeight(58)
        self.setToolTip(details["description"])
        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 8, 12, 8)
        outer.setSpacing(12)
        outer.addWidget(_icon_box(details.get("icon", CATEGORY_ICONS.get(details["category"], "layers-3"))),
                        0, Qt.AlignmentFlag.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = QLabel(details["title"])
        title.setObjectName("TileTitle")
        title.setWordWrap(True)
        title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        text.addWidget(title)
        subtitle = QLabel(details["description"])
        subtitle.setObjectName("TileDescription")
        subtitle.setWordWrap(True)
        subtitle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        text.addWidget(subtitle)
        outer.addLayout(text, 1)
        if details.get("system"):
            badge = QLabel("меняет систему")
            badge.setObjectName("SystemBadge")
            outer.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setEnabled(details["available"])
        self.setAccessibleName(details["title"])

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.clicked.emit(self.action_id)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.activated.emit(self.action_id)
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit(self.action_id)
            event.accept()
            return
        super().keyPressEvent(event)


TEXT_PROMPTS = {
    "open_website": "https://example.com",
    "search_web": "Что найти в интернете",
    "open_first_result": "Что искать и открыть",
    "type_text": "Текст для активного окна",
    "key_sequence": "Q,W,E,R,D — от 2 до 24 клавиш",
    "visual_click": "Название кнопки или объекта||1 (1–10 кликов)",
    "discord_research_dm": "Тема статьи||пользователь Discord",
    "discord_screen_review": "Точное имя пользователя Discord",
    "discord_open_dm": "Точное имя пользователя Discord",
    "discord_send_text": "пользователь Discord||текст сообщения",
    "research_notepad_facts": "Тема для трёх фактов",
    "speak_text": "Текст для Jarvis",
    "voice_female": "Текст женским голосом",
    "voice_male": "Текст мужским голосом",
    "run_cmd": "Команда CMD — вводить только вручную",
    "run_powershell": "PowerShell — вводить только вручную",
    "ui_click_text": "Надпись на кнопке, например «Сохранить»",
    "ui_double_click_text": "Надпись элемента",
    "ui_right_click_text": "Надпись элемента",
    "ui_hover_text": "Надпись элемента",
    "switch_window": "Часть названия окна, например «Telegram»",
    "mouse_move": "Например: 600,350",
    "mouse_drag_by": "Смещение X,Y, например 200,-50",
    "mouse_move_by": "Смещение X,Y, например 200,-50",
}
# action: (minimum, maximum, default, suffix)
SPIN_FIELDS = {
    "wait_seconds": (1, 30, 2, " сек"), "wait_minutes": (1, 10, 1, " мин"), "wait_ms": (10, 60000, 500, " мс"),
    "mouse_scroll": (-10, 10, 3, " шага"), "mouse_scroll_up": (1, 50, 3, " шага"),
    "mouse_scroll_down": (1, 50, 3, " шага"), "mouse_hold": (1, 5, 2, " сек"), "mouse_right_hold": (1, 5, 2, " сек"),
    "mouse_right_click_times": (2, 20, 2, " раз"), "mouse_move_up": (1, 5000, 100, " px"),
    "mouse_move_down": (1, 5000, 100, " px"), "mouse_move_left": (1, 5000, 100, " px"),
    "mouse_move_right": (1, 5000, 100, " px"), "set_volume": (0, 100, 50, " %"),
    "volume_up": (1, 100, 10, " %"), "volume_down": (1, 100, 10, " %"),
}
WARNINGS = {
    "run_cmd": "Внимание! Это действие может изменить работу Windows. Jarvis покажет содержимое и всегда "
               "спросит разрешение перед выполнением. ИИ не сможет вставлять команды CMD сюда.",
    "shutdown_pc": "Jarvis спросит подтверждение при каждом запуске. Несохранённые данные будут потеряны.",
    "ui_click_text": "Работает на этом компьютере: Jarvis ищет надпись среди кнопок и полей открытых программ "
                     "(сначала в окне впереди). Снимки никуда не отправляются.",
}
WARNINGS.update({key: WARNINGS["run_cmd"] for key in ("run_powershell", "sleep_pc", "monitor_off")})
WARNINGS["restart_pc"] = WARNINGS["shutdown_pc"]
WARNINGS.update({key: WARNINGS["ui_click_text"] for key in (
    "ui_double_click_text", "ui_right_click_text", "ui_hover_text", "ui_type_field", "ui_wait_text", "ui_wait_gone")})


class ActionOptionsDialog(ScrimDialog):
    """The settings card of one action (opened after choosing it, or with ✎ on a saved step)."""

    CARD_WIDTH = 560
    CARD_HEIGHT = None
    DIM = QColor(0, 0, 0, 90)

    def __init__(self, action, step=None, parent=None):
        super().__init__(parent)
        self.action = action
        self.current_step = dict(step or {})
        self.data = None
        details = CATALOG[action]
        self.setWindowTitle("Настроить действие")
        self.setObjectName("ActionOptionsDialog")
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(_icon_box(details["icon"], box=44, size=22, object_name="PickerMark"))
        heading = QVBoxLayout()
        heading.setSpacing(2)
        title = QLabel(details["title"])
        title.setObjectName("PickerTitle")
        title.setWordWrap(True)
        heading.addWidget(title)
        subtitle = QLabel(details["description"])
        subtitle.setObjectName("PickerSubtitle")
        subtitle.setWordWrap(True)
        heading.addWidget(subtitle)
        header.addLayout(heading, 1)
        header.addWidget(_close_button(self.reject), 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.form = QFormLayout()
        self.form.setVerticalSpacing(12)
        self.form.setHorizontalSpacing(14)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.target = None
        self.location = None
        self.app_choice = None
        self.percent = None
        self.browse = None
        self.extra = None
        self._layout = ""
        self._read = self._build_fields(action)
        layout.addLayout(self.form)
        if action in WARNINGS:
            warning = QLabel(WARNINGS[action])
            warning.setObjectName("ActionHint" if action.startswith("ui_") else "ActionWarning")
            warning.setWordWrap(True)
            layout.addWidget(warning)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Отмена")
        cancel.setObjectName("PickerCancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Добавить" if not step else "Применить")
        save.setObjectName("Primary")
        save.setMinimumWidth(130)
        save.clicked.connect(self._accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        translate_widgets(self, get_ui_language())

    # ---- fields (one small builder per kind of parameter; each returns a reader of the target) ----

    def _build_fields(self, action):
        builders = (
            (("open_app",), self._app_list),
            (("launch_game",), self._game_list),
            (("press_key", "hotkey"), self._key_list),
            (("app_volume",), self._app_volume),
            (("create_file", "create_folder", "list_files", "open_user_file"), self._file_fields),
            (("close_program", "open_program"), self._program_name),
            (("play_mp3", "play_wav", "run_file"), self._file_choice),
            (tuple(SPIN_FIELDS), self._spin),
            (("mouse_drag",), self._drag_points),
            (("ui_type_field",), self._type_field),
            (("ui_wait_text", "ui_wait_gone"), self._wait_text),
            (("run_command",), self._command_list),
            (("sleep_timer",), self._sleep_timer),
            (("arrange_windows",), self._arrange),
            (tuple(TEXT_PROMPTS), self._text),
        )
        for actions, builder in builders:
            if action in actions:
                return builder(action)
        self.form.addRow("", QLabel("Действие не требует параметров."))
        return lambda: ""

    def _combo(self, items, value, label):
        combo = QComboBox()
        for text, data in items:
            combo.addItem(text, data)
        self._choose(combo, value)
        self.form.addRow(label, combo)
        return combo

    def _app_list(self, action):
        self.target = self._combo(((APP_LABELS.get(app, app), app) for app in APP_TARGETS),
                                  self.current_step.get("target"), "Приложение")
        return self.target.currentData

    def _game_list(self, action):
        self.target = self._combo(((title, key) for key, (_, title) in GAMES.items()),
                                  self.current_step.get("target"), "Игра Steam")
        return self.target.currentData

    def _key_list(self, action):
        keys = sorted(SINGLE_KEYS) if action == "press_key" else list(HOTKEYS)
        self.target = self._combo(((key.upper(), key) for key in keys), self.current_step.get("target"),
                                  "Клавиша" if action == "press_key" else "Сочетание")
        return self.target.currentData

    def _app_volume(self, action):
        app, _, percent = str(self.current_step.get("target", "")).partition(":")
        self.app_choice = self._combo(((APP_LABELS.get(item, item), item) for item in APP_TARGETS), app,
                                      "Приложение")
        self.percent = QSpinBox()
        self.percent.setRange(0, 100)
        self.percent.setSuffix(" %")
        self.percent.setValue(int(percent) if percent.isdigit() else 80)
        self.form.addRow("Громкость", self.percent)
        return lambda: f"{self.app_choice.currentData()}:{self.percent.value()}"

    def _file_fields(self, action):
        if action != "list_files":
            self.target = QLineEdit(str(self.current_step.get("target", "")))
            self.target.setPlaceholderText({"open_user_file": "Отчёт.docx", "create_file": "Новый файл.txt"}.get(
                action, "Новая папка"))
            self.form.addRow("Название", self.target)
        self.location = self._combo(((LOCATION_LABELS[key], key) for key in ALLOWED_LOCATIONS),
                                    self.current_step.get("location"), "Папка")
        return lambda: self.target.text().strip() if self.target is not None else ""

    def _program_name(self, action):
        self.target = QLineEdit(str(self.current_step.get("target", "")))
        self.target.setPlaceholderText("Например: Telegram, Discord, Блокнот")
        self.target.setMaxLength(90)
        completer = QCompleter(sorted(set(APP_LABELS.values())), self.target)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.target.setCompleter(completer)
        self.form.addRow("Программа", self.target)
        return lambda: self.target.text().strip()

    def _file_choice(self, action):
        self.target = QLineEdit(str(self.current_step.get("target", "")))
        self.target.setReadOnly(True)
        self.target.setPlaceholderText("Выберите файл или программу…")
        row = QHBoxLayout()
        row.addWidget(self.target, 1)
        self.browse = QPushButton("Обзор…")
        set_button_icon(self.browse, "folder-open")
        self.browse.clicked.connect(self._browse_audio)
        row.addWidget(self.browse)
        self.form.addRow("Файл" if action == "run_file" else "Аудиофайл", row)
        return lambda: self.target.text().strip()

    def _spin(self, action):
        low, high, default, suffix = SPIN_FIELDS[action]
        self.target = QSpinBox()
        self.target.setRange(low, high)
        try:
            value = int(self.current_step.get("target") or default)
        except (TypeError, ValueError):
            value = default
        self.target.setValue(value)
        self.target.setSuffix(suffix)
        self.form.addRow("Значение", self.target)
        return lambda: str(self.target.value())

    def _drag_points(self, action):
        start, _, end = str(self.current_step.get("target", "")).partition(">")
        self.target = QLineEdit(start)
        self.target.setPlaceholderText("X1,Y1, например 400,300")
        self.extra = QLineEdit(end)
        self.extra.setPlaceholderText("X2,Y2, например 900,300")
        self.form.addRow("Откуда", self.target)
        self.form.addRow("Куда", self.extra)
        return lambda: self.target.text().strip() + ">" + self.extra.text().strip()

    def _type_field(self, action):
        label, _, text = str(self.current_step.get("target", "")).partition("||")
        self.target = QLineEdit(label)
        self.target.setPlaceholderText("Подпись поля, например «Поиск»")
        self.extra = QLineEdit(text)
        self.extra.setPlaceholderText("Что ввести")
        self.extra.setMaxLength(350)
        self.form.addRow("Поле", self.target)
        self.form.addRow("Текст", self.extra)
        return lambda: self.target.text().strip() + "||" + self.extra.text().strip()

    def _wait_text(self, action):
        label, _, seconds = str(self.current_step.get("target", "")).partition("||")
        self.target = QLineEdit(label)
        self.target.setPlaceholderText("Надпись, например «Загрузка»")
        self.extra = QSpinBox()
        self.extra.setRange(1, 300)
        self.extra.setValue(int(seconds) if seconds.isdigit() else 30)
        self.extra.setSuffix(" сек")
        self.form.addRow("Надпись", self.target)
        self.form.addRow("Ждать не дольше", self.extra)
        return lambda: self.target.text().strip() + "||" + str(self.extra.value())

    def _command_list(self, action):
        try:
            from luxai.command_registry import CommandRegistry
            entries = sorted(CommandRegistry().entries(), key=lambda item: item["title"].casefold())
        except (OSError, ValueError):
            entries = []
        self.target = self._combo(((item["title"], item["id"]) for item in entries if item.get("enabled", True)),
                                  self.current_step.get("target"), "Команда")
        if not self.target.count():
            self.form.addRow("", QLabel("Сначала сохраните хотя бы одну другую команду."))
        return lambda: self.target.currentData() or ""

    def _sleep_timer(self, action):
        minutes, _, mode = str(self.current_step.get("target", "")).partition("||")
        self.target = QSpinBox()
        self.target.setRange(1, 720)
        self.target.setValue(int(minutes) if minutes.isdigit() else 30)
        self.target.setSuffix(" мин")
        self.form.addRow("Через", self.target)
        self.extra = self._combo(SLEEP_MODES, mode or "pause", "Что сделать")
        return lambda: f"{self.target.value()}||{self.extra.currentData()}"

    def _arrange(self, action):
        self._layout = str(self.current_step.get("target", ""))
        self.layout_summary = QLabel()
        self.layout_summary.setWordWrap(True)
        self.layout_summary.setProperty("i18n_skip", True)
        remember = QPushButton("Запомнить окна сейчас")
        set_button_icon(remember, "layout-dashboard")
        remember.clicked.connect(self._remember_windows)
        self.form.addRow("Раскладка", self.layout_summary)
        self.form.addRow("", remember)
        self.form.addRow("", QLabel("Расставьте окна как нужно, затем нажмите «Запомнить окна сейчас»."))
        self._show_layout()
        return lambda: self._layout

    def _show_layout(self):
        from luxai.window_layout import layout_entries
        try:
            entries = layout_entries(self._layout)
        except (TypeError, ValueError):
            self.layout_summary.setText(tr("Окна ещё не запомнены."))
            return
        names = ", ".join(dict.fromkeys(item["title"] or item["exe"].rsplit("\\", 1)[-1] for item in entries))
        self.layout_summary.setText(tr("Запомнено окон: {count}").format(count=len(entries)) + " — " + names[:300])

    def _remember_windows(self):
        from luxai.window_layout import capture_layout
        try:
            self._layout = capture_layout()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Расставить окна"), tr(str(exc)))
            return
        self._show_layout()

    def _text(self, action):
        self.target = QLineEdit(str(self.current_step.get("target", "")))
        self.target.setPlaceholderText(TEXT_PROMPTS[action])
        self.target.setMaxLength(500)
        self.form.addRow("Значение", self.target)
        return lambda: self.target.text().strip()

    def _browse_audio(self):
        patterns = {"play_mp3": "MP3 (*.mp3)", "play_wav": "WAV (*.wav)"}
        path, _ = QFileDialog.getOpenFileName(self, tr("Выберите файл"), "", patterns.get(self.action, ""))
        if path:
            self.target.setText(path)

    @staticmethod
    def _choose(combo, value):
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _accept(self):
        try:
            self.data = validate_step({
                "action": self.action, "target": self._read(),
                "location": self.location.currentData() if self.location else "desktop",
            })
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, tr("Некорректное действие"), tr(str(exc)))
            return
        self.accept()


class ActionPicker(ScrimDialog):
    """Categories on the left, searchable action rows on the right, «Add» below."""

    CARD_WIDTH = 780
    CARD_HEIGHT = 580

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ActionPickerDialog")
        self.setWindowTitle("Добавить действие")
        self.step = None
        self.action = None
        self._selected = None
        self._buttons = {}

        root = QVBoxLayout(self.card)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(_icon_box("plus", box=44, size=22, object_name="PickerMark"))
        heading = QVBoxLayout()
        heading.setSpacing(2)
        title = QLabel("Добавить действие")
        title.setObjectName("PickerTitle")
        heading.addWidget(title)
        sub = QLabel("Что сделает команда. Двойной щелчок — добавить сразу.")
        sub.setObjectName("PickerSubtitle")
        sub.setWordWrap(True)
        heading.addWidget(sub)
        header.addLayout(heading, 1)
        header.addWidget(_close_button(self.reject), 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        self.search = QLineEdit()
        self.search.setObjectName("ActionSearch")
        self.search.setPlaceholderText("Поиск: «открыть», «клавиши», «громкость»…")
        search_icon = self.search.addAction(icon("search", size=17), QLineEdit.ActionPosition.LeadingPosition)
        search_icon.setProperty("jarvisIcon", "search")
        search_icon.setProperty("jarvisIconRole", "muted")
        self.search.textChanged.connect(self._refresh_items)
        root.addWidget(self.search)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.category_list = QListWidget()
        self.category_list.setObjectName("ActionCategories")
        self.category_list.setFixedWidth(176)
        self.category_list.setIconSize(QSize(18, 18))
        self.category_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.category_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for name, icon_name in CATEGORIES:
            entry = QListWidgetItem(tr(name))
            entry.setIcon(icon(icon_name, size=18))
            entry.setData(Qt.ItemDataRole.UserRole + 60, icon_name)
            entry.setData(Qt.ItemDataRole.UserRole + 61, "default")
            entry.setData(Qt.ItemDataRole.UserRole, name)
            entry.setSizeHint(QSize(160, 40))
            self.category_list.addItem(entry)
        self.category_list.currentRowChanged.connect(self._refresh_items)
        body.addWidget(self.category_list)
        divider = QFrame()
        divider.setObjectName("PickerDivider")
        divider.setFrameShape(QFrame.Shape.VLine)
        body.addWidget(divider)

        self.action_scroll = QScrollArea()
        self.action_scroll.setObjectName("ActionScroll")
        self.action_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.action_scroll.setWidgetResizable(True)
        self.action_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.action_area = QWidget()
        self.action_area.setObjectName("PickerActionArea")
        self.action_layout = QVBoxLayout(self.action_area)
        self.action_layout.setContentsMargins(0, 0, 8, 4)
        self.action_layout.setSpacing(2)
        self.action_scroll.setWidget(self.action_area)
        body.addWidget(self.action_scroll, 1)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        empty = QPushButton("Пустое действие")
        empty.setObjectName("PickerEmpty")
        set_button_icon(empty, "plus", size=16)
        empty.clicked.connect(self._add_empty)
        footer.addWidget(empty)
        footer.addStretch()
        cancel = QPushButton("Отмена")
        cancel.setObjectName("PickerCancel")
        cancel.setMinimumWidth(130)
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.add_button = QPushButton("Добавить")
        self.add_button.setObjectName("Primary")
        self.add_button.setMinimumWidth(130)
        self.add_button.setEnabled(False)
        self.add_button.clicked.connect(self._add_selected)
        footer.addWidget(self.add_button)
        root.addLayout(footer)
        for button in self.card.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.category_list.setCurrentRow(0)
        translate_widgets(self, get_ui_language())
        self.search.setFocus()

    def _refresh_items(self, *_):
        while self.action_layout.count():
            item = self.action_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._buttons.clear()
        self._selected = None
        self.add_button.setEnabled(False)
        current = self.category_list.currentItem()
        chosen = current.data(Qt.ItemDataRole.UserRole) if current is not None else "Все действия"
        query = self.search.text().strip().casefold()
        matches = {}
        for details in CATALOG.values():
            if chosen != "Все действия" and not query and details["category"] != chosen:
                continue
            searchable = (details["title"] + " " + details["description"] + " " + details["category"] + " "
                          + tr(details["title"]) + " " + tr(details["description"])).casefold()
            if query and query not in searchable:
                continue
            matches.setdefault(details["category"], []).append(details)

        order = [name for name, _icon in CATEGORIES]
        for group in sorted(matches, key=order.index):
            heading = QLabel(group)
            heading.setObjectName("PickerGroup")
            heading.setContentsMargins(4, 6, 0, 4)
            self.action_layout.addWidget(heading)
            for details in matches[group]:
                tile = ActionTile(details, self.action_area)
                tile.clicked.connect(self._choose_action)
                tile.activated.connect(self._activate_action)
                self.action_layout.addWidget(tile)
                self._buttons[details["id"]] = tile

        if not matches:
            note = QLabel("Действия не найдены. Попробуйте другой запрос.")
            note.setObjectName("PickerSubtitle")
            note.setWordWrap(True)
            self.action_layout.addWidget(note)
        self.action_layout.addStretch(1)
        translate_widgets(self.action_area, get_ui_language())
        self.action_scroll.verticalScrollBar().setValue(0)

    def _activate_action(self, action):
        self._choose_action(action)
        self._add_selected()

    def _choose_action(self, action):
        if action not in self._buttons or not CATALOG[action]["available"]:
            return
        self._selected = action
        for key, tile in self._buttons.items():
            tile.setProperty("chosen", key == action)
            tile.style().unpolish(tile)
            tile.style().polish(tile)
        self.add_button.setEnabled(True)

    def _add_empty(self):
        self.step = validate_step({"action": "noop"})
        self.accept()

    def _add_selected(self):
        """0.4.5k (Luxify): the action is added at once with a starting value; its settings are filled in
        the command's row. ActionOptionsDialog stays for callers that want a settings card first."""
        if not self._selected:
            return
        from luxai.ui_action_rows import default_target
        self.step = {"action": self._selected, "target": default_target(self._selected), "location": "desktop"}
        self.accept()
