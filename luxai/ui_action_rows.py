"""One row per command step with its settings right in the row (0.4.5k, like Luxify).

⠿ 1 [icon] Title ……… [the step's own fields] [◎ pick a point] [⟳ change action] [×]

The fields write the step's target as you type; a row whose value is not valid yet gets a red
frame (the command cannot be saved until it is fixed). Rows are reordered by dragging.
"""
from __future__ import annotations

from luxai.ui_choices import ChoiceBox, ChoiceCompleter
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
    QSpinBox,
)

from luxai.action_catalog import CATALOG, HOTKEYS, SINGLE_KEYS, validate_step
from luxai.command_registry import APP_TARGETS
from luxai.default_chrome_commands import CHROME_SHORTCUT_LABELS
from luxai.default_steam_commands import STEAM_PAGE_LABELS
from luxai.default_youtube_commands import YOUTUBE_LABELS
from luxai.default_spotify_commands import SPOTIFY_LABELS
from luxai.default_telegram_commands import TELEGRAM_SHORTCUT_LABELS
from luxai.default_windows_commands import WINDOWS_SHORTCUT_LABELS
from luxai.default_office_commands import OFFICE_ASSIST_LABELS, OFFICE_SHORTCUT_LABELS
from luxai.file_actions import ALLOWED_LOCATIONS
from luxai.icons import set_button_icon, set_label_icon
from luxai.steam_games import GAMES
from luxai.ui_action_picker import APP_LABELS, LOCATION_LABELS, SLEEP_MODES, SPIN_FIELDS, TEXT_PROMPTS
from luxai.ui_i18n import tr

POINT_ACTIONS = {"mouse_move"}
FILE_FILTERS = {"play_mp3": "MP3 (*.mp3)", "play_wav": "WAV (*.wav)", "run_file": ""}
ROW_PROMPTS = dict(TEXT_PROMPTS, **{
    "close_program": "название программы (например: Telegram)",
    "open_program": "название программы (например: Telegram)",
    "switch_window": "часть названия окна",
    "mouse_move": "X Y, например 100 200",
})


def default_target(action: str) -> str:
    """What a freshly added step starts with (Luxify adds the action at once, the row is filled in place)."""
    if action in SPIN_FIELDS:
        return str(SPIN_FIELDS[action][2])
    defaults = {
        "open_app": APP_TARGETS[0], "launch_game": next(iter(GAMES), ""), "press_key": "enter",
        "windows_shortcut": "switch_window", "hotkey": "ctrl+c", "app_volume": f"{APP_TARGETS[0]}:80", "sleep_timer": "30||pause",
        "ui_wait_text": "||30", "ui_wait_gone": "||30", "office_shortcut": "word:save", "office_assist": "word:create",
        "chrome_shortcut": "new_tab", "telegram_shortcut": "saved_messages", "steam_page": "library",
        "youtube_control": "toggle",
        "spotify_control": "pause",
    }
    return defaults.get(action, "")


def is_valid(step: dict) -> bool:
    try:
        validate_step(step)
        return True
    except (TypeError, ValueError):
        return False


def step_problem(step: dict) -> str:
    try:
        validate_step(step)
        return ""
    except (TypeError, ValueError) as exc:
        return str(exc)


class StepRow(QFrame):
    changed = Signal(int, str, str)       # index, target, location
    replace_requested = Signal(int)
    remove_requested = Signal(int)
    pick_requested = Signal(int, object)  # index, the QLineEdit to fill with «x y»

    def __init__(self, index: int, step: dict, parent=None):
        super().__init__(parent)
        self.index = index
        self.step = dict(step)
        self.action = step["action"]
        self.setObjectName("CommandActionRow")
        self.setProperty("invalid", False)
        details = CATALOG[self.action]
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)
        self.layout_ = layout
        grip = QLabel("⠿")
        grip.setObjectName("ActionGrip")
        grip.setToolTip(tr("Перетащите, чтобы поменять порядок"))
        number = QLabel(str(index + 1))
        number.setObjectName("ActionNumber")
        number.setFixedWidth(16)
        mark = QLabel()
        set_label_icon(mark, details["icon"], size=17, role="default")
        title = QLabel(tr(details["title"]))
        title.setObjectName("ActionRowTitle")
        title.setToolTip(tr(details["description"]))
        title.setMinimumWidth(110)
        title.setMaximumWidth(220)
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.title = title
        for widget in (grip, number, mark):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)  # the row can be dragged
            layout.addWidget(widget)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(title, 1)
        self.fields = QHBoxLayout()
        self.fields.setSpacing(6)
        self._read = self._build(self.action)
        layout.addLayout(self.fields, 3)
        for name, tip, signal in (("refresh-cw", "Сменить действие", self.replace_requested),
                                  ("x", "Удалить", self.remove_requested)):
            button = QPushButton()
            button.setObjectName("ActionRowButton")
            button.setFixedSize(28, 28)
            button.setToolTip(tr(tip))
            button.setAccessibleName(tr(tip))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_icon(button, name, size=15, role="muted")
            button.clicked.connect(lambda _checked=False, emit=signal: emit.emit(self.index))
            layout.addWidget(button)
        for button in self.findChildren(QPushButton):
            # inside the editor (a QDialog) Enter would «press» a focused button: never these
            button.setAutoDefault(False)
            button.setDefault(False)
        self._mark_validity()
        self._elide_title()
        from luxai.ui_dialogs import pad_number_fields
        pad_number_fields(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide_title()

    def _elide_title(self):
        text = tr(CATALOG[self.action]["title"])
        metrics = self.title.fontMetrics()
        self.title.setText(metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(60, self.title.width())))

    # ---- the fields of each kind of step ----

    def _build(self, action):
        target = str(self.step.get("target", ""))
        builders = (
            (("open_app", "launch_game", "press_key", "hotkey", "windows_shortcut", "run_command",
              "office_shortcut", "office_assist", "chrome_shortcut", "telegram_shortcut", "spotify_control", "youtube_control", "steam_page"), self._combo_field),
            (("app_volume",), self._app_volume),
            (("sleep_timer",), self._sleep_timer),
            (("create_file", "create_folder", "open_user_file", "list_files"), self._file_name),
            (tuple(FILE_FILTERS), self._file_choice),
            (("mouse_drag",), self._drag),
            (("ui_type_field",), self._two_texts),
            (("ui_wait_text", "ui_wait_gone"), self._wait_text),
            (("arrange_windows",), self._arrange),
            (tuple(SPIN_FIELDS), self._spin),
            (tuple(ROW_PROMPTS), self._line),
        )
        for actions, builder in builders:
            if action in actions:
                return builder(action, target)
        hint = QLabel(tr(CATALOG[action]["description"]))
        hint.setObjectName("Muted")
        hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.fields.addWidget(hint, 1)
        return lambda: ""

    def _emit(self, *_):
        self.step["target"] = self._read()
        location = getattr(self, "location", None)
        if location is not None:
            self.step["location"] = location.currentData()
        self._mark_validity()
        self.changed.emit(self.index, self.step["target"], self.step.get("location", "desktop"))

    def _mark_validity(self):
        problem = step_problem(self.step)
        self.setProperty("invalid", bool(problem))
        self.setToolTip(tr(problem) if problem else "")
        self.style().unpolish(self)
        self.style().polish(self)

    def _line_edit(self, text, prompt, length=500):
        field = QLineEdit(text)
        field.setPlaceholderText(tr(prompt))
        field.setMaxLength(length)
        field.textChanged.connect(self._emit)
        field.setProperty("i18n_skip", True)
        return field

    def _line(self, action, target):
        text = target.replace(",", " ") if action in POINT_ACTIONS else target
        field = self._line_edit(text, ROW_PROMPTS[action])
        if action in ("close_program", "open_program"):
            completer = ChoiceCompleter(sorted(set(APP_LABELS.values())), field)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            field.setCompleter(completer)
        self.fields.addWidget(field, 1)
        if action in POINT_ACTIONS:
            self.fields.addWidget(self._pick_button(field))
            return lambda: _point_text(field.text())
        return lambda: field.text().strip()

    def _pick_button(self, field):
        button = QPushButton()
        button.setObjectName("ActionRowButton")
        button.setFixedSize(28, 28)
        button.setToolTip(tr("Куда переместить курсор"))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_icon(button, "crosshair", size=16, role="muted")
        button.clicked.connect(lambda: self.pick_requested.emit(self.index, field))
        return button

    def _combo(self, items, value, width=None):
        combo = ChoiceBox()
        for text, data in items:
            combo.addItem(tr(text), data)
        index = combo.findData(value)
        combo.setCurrentIndex(max(0, index))
        combo.currentIndexChanged.connect(self._emit)
        if width:
            combo.setFixedWidth(width)
        return combo

    def _combo_field(self, action, target):
        if action == "open_app":
            items = [(APP_LABELS.get(app, app), app) for app in APP_TARGETS]
        elif action == "launch_game":
            items = [(title, key) for key, (_, title) in GAMES.items()]
        elif action == "press_key":
            items = [(key.upper(), key) for key in sorted(SINGLE_KEYS)]
        elif action == "hotkey":
            items = [(key.upper(), key) for key in HOTKEYS]
        elif action == "windows_shortcut":
            items = [(title, key) for key, title in WINDOWS_SHORTCUT_LABELS.items()]
        elif action == "youtube_control":
            items = [(tr(title), key) for key, title in YOUTUBE_LABELS.items()]
        elif action == "spotify_control":
            items = [(title, key) for key, title in SPOTIFY_LABELS.items()]
        elif action == "steam_page":
            items = [(title, key) for key, title in STEAM_PAGE_LABELS.items()]
        elif action in {"chrome_shortcut", "telegram_shortcut"}:
            labels = CHROME_SHORTCUT_LABELS if action == "chrome_shortcut" else TELEGRAM_SHORTCUT_LABELS
            items = [(title, key) for key, title in labels.items()]
        elif action in {"office_shortcut", "office_assist"}:
            actions = OFFICE_SHORTCUT_LABELS if action == "office_shortcut" else OFFICE_ASSIST_LABELS
            items = [(title, key) for key, title in actions.items()]
        else:  # run_command: the other saved commands
            try:
                from luxai.command_registry import CommandRegistry
                entries = sorted(CommandRegistry().entries(), key=lambda item: item["title"].casefold())
            except (OSError, ValueError):
                entries = []
            items = [(item["title"], item["id"]) for item in entries if item.get("enabled", True)]
        combo = self._combo(items, target)
        combo.setProperty("i18n_skip", action == "run_command")
        self.fields.addWidget(combo, 1)
        return lambda: combo.currentData() or ""

    def _spin(self, action, target):
        low, high, default, suffix = SPIN_FIELDS[action]
        spin = QSpinBox()
        spin.setRange(low, high)
        try:
            spin.setValue(int(target or default))
        except ValueError:
            spin.setValue(default)
        spin.setSuffix(suffix)
        spin.setFixedWidth(110)
        spin.valueChanged.connect(self._emit)
        self.fields.addStretch(1)
        self.fields.addWidget(spin)
        return lambda: str(spin.value())

    def _app_volume(self, action, target):
        app, _, percent = target.partition(":")
        combo = self._combo([(APP_LABELS.get(item, item), item) for item in APP_TARGETS], app)
        spin = QSpinBox()
        spin.setRange(0, 100)
        spin.setSuffix(" %")
        spin.setValue(int(percent) if percent.isdigit() else 80)
        spin.setFixedWidth(90)
        spin.valueChanged.connect(self._emit)
        self.fields.addWidget(combo, 1)
        self.fields.addWidget(spin)
        return lambda: f"{combo.currentData()}:{spin.value()}"

    def _sleep_timer(self, action, target):
        minutes, _, mode = target.partition("||")
        spin = QSpinBox()
        spin.setRange(1, 720)
        spin.setValue(int(minutes) if minutes.isdigit() else 30)
        spin.setSuffix(" мин")
        spin.setFixedWidth(100)
        spin.valueChanged.connect(self._emit)
        combo = self._combo(SLEEP_MODES, mode or "pause")
        self.fields.addWidget(spin)
        self.fields.addWidget(combo, 1)
        return lambda: f"{spin.value()}||{combo.currentData()}"

    def _file_name(self, action, target):
        field = None
        if action != "list_files":
            field = self._line_edit(target, {"open_user_file": "Отчёт.docx", "create_file": "Новый файл.txt"}.get(
                action, "Новая папка"), 180)
            self.fields.addWidget(field, 1)
        self.location = self._combo([(LOCATION_LABELS[key], key) for key in ALLOWED_LOCATIONS],
                                    self.step.get("location", "desktop"), 140)
        self.fields.addWidget(self.location)
        return lambda: field.text().strip() if field is not None else ""

    def _file_choice(self, action, target):
        field = self._line_edit(target, "Выберите файл…")
        field.setReadOnly(True)
        browse = QPushButton(tr("Обзор…"))
        browse.setObjectName("EditorToolButton")

        def choose():
            path, _ = QFileDialog.getOpenFileName(self, tr("Выберите файл"), "", FILE_FILTERS[action])
            if path:
                field.setText(path)

        browse.clicked.connect(choose)
        self.fields.addWidget(field, 1)
        self.fields.addWidget(browse)
        return lambda: field.text().strip()

    def _drag(self, action, target):
        start, _, end = target.partition(">")
        first = self._line_edit(start.replace(",", " "), "откуда X Y")
        second = self._line_edit(end.replace(",", " "), "куда X Y")
        for field in (first, second):
            self.fields.addWidget(field, 1)
            self.fields.addWidget(self._pick_button(field))
        return lambda: _point_text(first.text()) + ">" + _point_text(second.text())

    def _two_texts(self, action, target):
        label, _, text = target.partition("||")
        first = self._line_edit(label, "подпись поля")
        second = self._line_edit(text, "что ввести", 350)
        self.fields.addWidget(first, 1)
        self.fields.addWidget(second, 1)
        return lambda: first.text().strip() + "||" + second.text().strip()

    def _wait_text(self, action, target):
        label, _, seconds = target.partition("||")
        field = self._line_edit(label, "надпись, например «Загрузка»")
        spin = QSpinBox()
        spin.setRange(1, 300)
        spin.setValue(int(seconds) if seconds.isdigit() else 30)
        spin.setSuffix(" сек")
        spin.setFixedWidth(95)
        spin.setToolTip(tr("Ждать не дольше"))
        spin.valueChanged.connect(self._emit)
        self.fields.addWidget(field, 1)
        self.fields.addWidget(spin)
        return lambda: field.text().strip() + "||" + str(spin.value())

    def _arrange(self, action, target):
        self._layout = target
        summary = QLabel()
        summary.setObjectName("Muted")
        summary.setProperty("i18n_skip", True)
        remember = QPushButton(tr("Запомнить окна"))
        remember.setObjectName("EditorToolButton")
        set_button_icon(remember, "layout-dashboard", size=15)

        def show():
            from luxai.window_layout import layout_entries
            try:
                summary.setText(tr("Запомнено окон: {count}").format(count=len(layout_entries(self._layout))))
            except (TypeError, ValueError):
                summary.setText(tr("Окна ещё не запомнены."))

        def capture():
            from luxai.window_layout import capture_layout
            try:
                self._layout = capture_layout()
            except (OSError, ValueError) as exc:
                summary.setText(tr(str(exc)))
                return
            show()
            self._emit()

        remember.clicked.connect(capture)
        show()
        self.fields.addWidget(summary, 1)
        self.fields.addWidget(remember)
        return lambda: self._layout


def _point_text(text: str) -> str:
    """«100 200», «100,200» or «100; 200» → «100,200» (left as typed when it is not two numbers)."""
    import re
    parts = [part for part in re.split(r"[\s,;]+", text.strip()) if part]
    return ",".join(parts) if len(parts) == 2 else text.strip()
