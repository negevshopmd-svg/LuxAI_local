"""A complete command draft: phrases, triggers, ordered actions and a live check."""
from __future__ import annotations

import time

from PySide6.QtCore import QDate, QPoint, QSize, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QComboBox, QDateEdit, QDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QKeySequenceEdit, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QScrollArea, QSizeGrip, QSizePolicy, QTimeEdit, QToolButton,
    QSpinBox, QToolTip, QVBoxLayout, QWidget,
)
from luxai.ui_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog  # noqa: E402,F811  0.4.5n: Jarvis cards, not Windows dialogs

from luxai.action_catalog import CATALOG, validate_step
from luxai.command_registry import APP_TARGETS, checked_command
from luxai.ui_i18n import get_ui_language, translate_widgets, tr
from luxai.ui_action_picker import ActionPicker, ActionOptionsDialog, APP_LABELS
from luxai.ui_command_fields import FlowLayout, PhraseChips
from luxai.ui_home import ToggleSwitch
from luxai.icons import icon, refresh_icons, set_button_icon, set_label_icon
from luxai.styles import theme_colors


def _new_step(step: dict) -> dict:
    """A step from the picker: its action, the target it starts with, the default place."""
    return {"action": step["action"], "target": str(step.get("target", "")),
            "location": step.get("location", "desktop") or "desktop"}


def _label(text, name=None):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    if name:
        label.setObjectName(name)
    return label


def _card(parent=None):
    frame = QFrame(parent)
    frame.setObjectName("CommandCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 17, 18, 17)
    layout.setSpacing(12)
    return frame, layout


class InfoButton(QToolButton):
    """Show explanation immediately on hover and on click on Windows."""

    def _explain(self):
        if self.toolTip():
            QToolTip.showText(self.mapToGlobal(QPoint(self.width() // 2, self.height() + 8)),
                              self.toolTip(), self)

    def enterEvent(self, event):
        super().enterEvent(event)
        self._explain()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._explain()


def _heading(text, tooltip="", name="EditorSectionTitle"):
    row = QHBoxLayout()
    row.setSpacing(7)
    row.addWidget(_label(text, name))
    if tooltip:
        info = InfoButton()
        info.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_icon(info, "info", size=15, role="muted")
        info.setObjectName("EditorIconButton")
        info.setToolTip(tooltip)
        info.setAccessibleName(text)
        row.addWidget(info)
    row.addStretch()
    return row


class RecordingOverlay(QDialog):
    """A small always-on-top Stop/Cancel control; never captures typed content."""

    stop_requested = Signal()
    cancel_requested = Signal()

    def __init__(self):
        # The editor is application-modal. A plain top-level QFrame cannot
        # receive clicks over it on Windows; a modal QDialog can.
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setModal(True)
        self.setObjectName("RecordingOverlay")
        self.setFixedWidth(350)
        self.setStyleSheet("""
            QDialog#RecordingOverlay {background: #171c25; border: 1px solid #384458; border-radius: 14px;}
            QLabel {color: #f4f6fa; border: none;}
            QPushButton {background: #303846; border: 1px solid #475263; border-radius: 8px;
                         color: white; padding: 9px;}
            QPushButton#StopRecording {background: #387cf7; border-color: #387cf7;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(9)
        header = QHBoxLayout()
        label = _label("●  " + tr("Идёт запись"))
        header.addWidget(label, 1)
        self.elapsed = _label("00:00")
        header.addWidget(self.elapsed)
        layout.addLayout(header)
        self.steps_label = _label(tr("Поймано") + ": 0")
        layout.addWidget(self.steps_label)
        self.recent = QListWidget()
        self.recent.setFixedHeight(88)
        self.recent.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.recent.setStyleSheet("QListWidget {background:#141920; border:0; color:#c7d0de; padding:5px;}")
        layout.addWidget(self.recent)
        hint = _label(tr("Нажмите Esc или Стоп, чтобы завершить запись."))
        layout.addWidget(hint)
        controls = QHBoxLayout()
        cancel = QPushButton(tr("Отмена"))
        cancel.clicked.connect(self.cancel_requested.emit)
        controls.addWidget(cancel)
        stop = QPushButton(tr("Стоп и добавить"))
        stop.setObjectName("StopRecording")
        stop.clicked.connect(self.stop_requested.emit)
        controls.addWidget(stop)
        layout.addLayout(controls)
        self._started_at = time.monotonic()

    def reject(self):
        # Escape must release the recorder rather than merely closing its
        # only visible control while the modal editor remains minimized.
        self.cancel_requested.emit()

    def update_status(self, count, actions=()):
        seconds = int(time.monotonic() - self._started_at)
        self.elapsed.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")
        self.steps_label.setText(tr("Поймано") + f": {count}")
        descriptions = []
        for step in actions[-3:]:
            action = str(step.get("action", ""))
            target = str(step.get("target", ""))[:54]
            descriptions.append((action + (": " + target if target else ""))[:75])
        if descriptions != [self.recent.item(i).text() for i in range(self.recent.count())]:
            self.recent.clear()
            self.recent.addItems(descriptions)


class TriggerPill(QPushButton):
    """A «Запуск» pill. When set it shows its value and a × at the right end that clears it."""
    clear_requested = Signal()

    def mouseReleaseEvent(self, event):
        if (self.isChecked() and self.property("clearable") and event.button() == Qt.MouseButton.LeftButton
                and event.position().x() >= self.width() - 24):
            event.accept()
            self.setDown(False)
            self.clear_requested.emit()
            return
        super().mouseReleaseEvent(event)


class SaveChangesCard:
    """Answers of ask_save_changes() besides QDialog.Rejected («Отмена»: stay in the editor)."""
    SAVE, DISCARD = 10, 11


def ask_save_changes(parent, new_command: bool) -> int:
    """QDialog.Rejected (stay), SaveChangesCard.DISCARD or SaveChangesCard.SAVE."""
    from luxai.ui_action_picker import ScrimDialog, _icon_box

    class Card(ScrimDialog):
        CARD_WIDTH = 440
        CARD_HEIGHT = None

    card = Card(parent)
    card.setWindowTitle(tr("Сохранить изменения?"))
    layout = QVBoxLayout(card.card)
    layout.setContentsMargins(22, 20, 22, 18)
    layout.setSpacing(12)
    layout.addWidget(_icon_box("circle-alert", box=36, size=18, object_name="PickerMark"))
    title = QLabel(tr("Сохранить новую команду?") if new_command else tr("Сохранить изменения?"))
    title.setObjectName("PickerTitle")
    layout.addWidget(title)
    note = QLabel(tr("Без сохранения правки в карточке пропадут."))
    note.setObjectName("PickerSubtitle")
    note.setWordWrap(True)
    layout.addWidget(note)
    buttons = QHBoxLayout()
    for label, name, code in (("Отмена", "PickerCancel", QDialog.DialogCode.Rejected),
                              ("Не сохранять", "PickerCancel", SaveChangesCard.DISCARD),
                              ("Сохранить", "Primary", SaveChangesCard.SAVE)):
        button = QPushButton(tr(label))
        button.setObjectName(name)
        button.setAutoDefault(False)
        button.clicked.connect(lambda _checked=False, value=code: card.done(int(value)))
        buttons.addWidget(button, 1)
    layout.addLayout(buttons)
    return card.exec()


class CommandEditor(QDialog):
    MAX_ACTIONS = None
    run_requested = Signal(object)
    ai_requested = Signal(str, object)

    def __init__(self, command=None, parent=None):
        super().__init__(parent)
        self.original = dict(command or {})
        self.steps = []
        self._legacy = False
        self._recorder = None
        self._record_overlay = None
        self._record_restore_parent = None
        self._record_was_visible = False
        self._ai_pending = False
        self._context_config = {}
        self._ai_prompt = ""
        self._drag_offset = None
        self.setWindowTitle("Новая команда" if command is None else "Изменить команду")
        self.setWindowIcon(icon("jarvis"))
        self.setObjectName("CommandEditorDialog")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.resize(990, 670)
        self.setMinimumSize(760, 550)
        previous = self.original.get("steps")
        if previous:
            self.steps = [validate_step(step) for step in previous]
        elif command:
            try:
                self.steps = [validate_step({
                    "action": self.original.get("action"), "target": self.original.get("target", ""),
                    "location": self.original.get("location", "desktop"),
                })]
            except (ValueError, TypeError):
                self._legacy = True

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(15)
        header = QHBoxLayout()
        back = QPushButton()
        set_button_icon(back, "chevron-left")
        back.setFixedSize(32, 32)
        back.setToolTip("Назад")
        back.clicked.connect(self.request_close)
        header.addWidget(back)
        breadcrumb = _label("Jarvis  /  " + tr("Команды") + "  /  " + tr(self.windowTitle()), "Muted")
        header.addWidget(breadcrumb, 1)
        close = QPushButton()
        close.setObjectName("EditorIconButton")
        set_button_icon(close, "x")
        close.setFixedSize(32, 32)
        close.setToolTip("Закрыть")
        close.setAccessibleName("Закрыть")
        close.clicked.connect(self.reject)
        header.addWidget(close)
        root.addLayout(header)
        self._header_widgets = (back, breadcrumb, close)
        self._embedded = False

        body = QHBoxLayout()
        body.setSpacing(16)
        self.editor_nav = QFrame()
        self.editor_nav.setObjectName("EditorNav")
        self.editor_nav.setFixedWidth(0)
        self.editor_nav.hide()
        body.addWidget(self.editor_nav)
        self.main_scroll = QScrollArea()
        self.main_scroll.setObjectName("CommandEditorScroll")
        self.main_scroll.setWidgetResizable(True)
        self.main_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.main_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("CommandEditorBody")
        main = QVBoxLayout(content)
        main.setContentsMargins(0, 0, 4, 0)
        main.setSpacing(14)
        self.main_scroll.setWidget(content)
        body.addWidget(self.main_scroll, 1)

        # -- card 1: where the command lives, its name, phrases and launch triggers (Luxify layout) --
        details, form = _card()
        form.setSpacing(14)
        self.path_label = _label("", "EditorPath")
        self.path_label.setProperty("i18n_skip", True)
        form.addWidget(self.path_label)
        self.title_field = QLineEdit(self.original.get("title", ""))
        self.title_field.setObjectName("CommandTitleField")
        self.title_field.setMaxLength(100)
        self.title_field.setPlaceholderText("Введите название команды")
        form.addWidget(self.title_field)
        self.phrases_toggle = self._section_header("Фразы", "message-square", form, True)
        self.phrases_panel = QWidget()
        self._phrase_rows = []
        self.phrases_panel.setObjectName("EditorPlain")
        phrases = QVBoxLayout(self.phrases_panel)
        phrases.setContentsMargins(0, 0, 0, 0)
        phrases.setSpacing(10)
        self.phrase_chips = PhraseChips(self.original.get("phrases", []), "Введите фразу…", "+ Добавить фразу",
                                        collapsed=True)
        self.phrase_field = self.phrase_chips.input
        phrases.addLayout(self._phrase_row("Что сказать", "Любая из этих фраз запускает команду. Можно добавить несколько вариантов.", self.phrase_chips))
        self.optional_chips = PhraseChips(self.original.get("optional_words", []), "Например: пожалуйста",
                                          "+ Добавить слово", collapsed=True)
        self.optional_words = self.optional_chips.input
        phrases.addLayout(self._phrase_row("Можно добавить", "Необязательные слова в начале или конце фразы, например «пожалуйста».", self.optional_chips))
        self.phrases_toggle.toggled.connect(self.phrases_panel.setVisible)

        # «Запуск»: one row of pills — by voice, + key, + schedule, + event.
        self.voice_enabled = self._trigger_button("голосом", "mic", self.original.get("voice_enabled", True))
        self.voice_enabled.setAccessibleName("Голосом")
        self.hotkey_toggle = self._trigger_button("+ клавиша", "keyboard", bool(self.original.get("hotkey")), pill=True)
        self.schedule_toggle = self._trigger_button("+ по расписанию", "clock", bool(self.original.get("schedule")),
                                                    pill=True)
        self.event_toggle = self._trigger_button("+ по событию", "zap", bool(self.original.get("event")), pill=True)
        triggers_box = QWidget()
        triggers_box.setObjectName("EditorPlain")
        triggers = FlowLayout(triggers_box, spacing=7)  # the pills wrap in a narrow window
        self._trigger_row = triggers
        for button in (self.voice_enabled, self.hotkey_toggle, self.schedule_toggle, self.event_toggle):
            triggers.addWidget(button)
        phrases.addLayout(self._phrase_row("Запуск", "Голос, горячие клавиши, расписание и события работают, пока Jarvis запущен.",
                                           triggers_box))
        form.addWidget(self.phrases_panel)
        self.hotkey_panel = QWidget()
        self.hotkey_panel.setObjectName("EditorPlain")
        keys = QHBoxLayout(self.hotkey_panel)
        self._hotkey_row = keys
        keys.setContentsMargins(0, 0, 0, 0)
        keys.addWidget(_label("Сочетание клавиш"))
        self.hotkey = QKeySequenceEdit(QKeySequence(self.original.get("hotkey", "")))
        self.hotkey.setMaximumSequenceLength(1)
        keys.addWidget(self.hotkey, 1)
        # 0.4.5k: the values live in these (hidden) fields; the pills open Luxify-style cards to set them.
        for panel in (self.hotkey_panel, ):
            form.addWidget(panel)
            panel.hide()
        self.schedule_panel = self._build_schedule()
        self.event_panel = self._build_event()
        for panel in (self.schedule_panel, self.event_panel):
            form.addWidget(panel)
            panel.hide()
        self.hotkey_toggle.clicked.connect(self._edit_hotkey)
        self.schedule_toggle.clicked.connect(self._edit_schedule)
        self.event_toggle.clicked.connect(self._edit_event)
        for pill in (self.hotkey_toggle, self.schedule_toggle, self.event_toggle):
            pill.clear_requested.connect(lambda button=pill: button.setChecked(False))
            pill.toggled.connect(self._refresh_trigger_pills)
        main.addWidget(details)

        # -- card 2: actions — title left, «+ Действие / Запись / С AI» right, an empty-state box --
        action_card, actions = _card()
        # «Действия» left, the three buttons right; in a narrow window the buttons go below the title.
        action_header = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        action_header.setSpacing(8)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(_label("Действия", "EditorCardTitle"))
        self.counter = _label("", "Muted")
        title_row.addWidget(self.counter)
        title_row.addStretch()
        action_header.addLayout(title_row, 1)
        toolbar = QWidget()
        toolbar.setObjectName("EditorPlain")
        toolbar.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(8)
        action_header.addWidget(toolbar, 0, Qt.AlignmentFlag.AlignLeft)
        self._action_toolbar = action_header
        self.add_button = QPushButton("+ Действие")
        self.add_button.setObjectName("EditorToolButton")
        self.add_button.clicked.connect(self.add_action)
        self.record_button = QPushButton("Запись")
        self.record_button.setObjectName("EditorToolButton")
        set_button_icon(self.record_button, "circle-dot", size=16, role="danger")
        self.record_button.clicked.connect(self.toggle_recording)
        self.ai_button = QPushButton("С AI")
        self.ai_button.setObjectName("EditorToolButton")
        set_button_icon(self.ai_button, "sparkles", size=16, role="accent")
        self.ai_button.clicked.connect(self.request_ai)
        for button in (self.add_button, self.record_button, self.ai_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            tools.addWidget(button)
        actions.addLayout(action_header)
        self.legacy_panel = QFrame()
        self.legacy_panel.setObjectName("EditorPlain")
        legacy_layout = QVBoxLayout(self.legacy_panel)
        legacy_layout.setContentsMargins(0, 5, 0, 5)
        legacy_layout.setSpacing(8)
        legacy_layout.addWidget(_label("Сохранённое действие", "EditorSectionTitle"))
        self.legacy_summary = _label(
            str(self.original.get("target") or self.original.get("title", "")), "Muted")
        self.legacy_summary.setProperty("i18n_skip", True)
        self.legacy_summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        legacy_layout.addWidget(self.legacy_summary)
        legacy_layout.addWidget(_label(
            "Исходное действие сохранится, пока вы явно не замените его.", "Muted"))
        self.replace_action_button = QPushButton("Заменить действие")
        self.replace_action_button.setObjectName("LegacyReplaceAction")
        set_button_icon(self.replace_action_button, "pencil")
        self.replace_action_button.clicked.connect(self.replace_legacy_action)
        legacy_layout.addWidget(self.replace_action_button, 0, Qt.AlignmentFlag.AlignLeft)
        actions.addWidget(self.legacy_panel)
        self.actions_list = QListWidget()
        self.actions_list.setObjectName("CommandActionsList")
        self.actions_list.setSpacing(3)
        self.actions_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.actions_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # shown whole; the page scrolls
        self.actions_list.currentRowChanged.connect(self._update_buttons)
        self.actions_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)  # ⠿ drag a row to reorder
        self.actions_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.actions_list.model().rowsMoved.connect(self._rows_moved)
        actions.addWidget(self.actions_list)
        self.empty_hint = QFrame()
        self.empty_hint.setObjectName("EmptyActions")
        empty_layout = QVBoxLayout(self.empty_hint)
        empty_layout.setContentsMargins(16, 20, 16, 20)
        empty_layout.setSpacing(5)
        for text, name in (("Пока нет ни одного действия", "EmptyActionsTitle"),
                           ("Добавьте действие, запишите шаги или опишите задачу ИИ.", "Muted")):
            line = _label(text, name)
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(line)
        actions.addWidget(self.empty_hint)
        self.action_feedback = _label("", "Muted")
        self.action_feedback.hide()
        actions.addWidget(self.action_feedback)
        main.addWidget(action_card)

        # -- card 3: «Дополнительно ⌄ … включено: связка» --
        advanced_card, advanced = _card()
        advanced.setContentsMargins(18, 12, 18, 12)
        advanced_header = QHBoxLayout()
        self.advanced_toggle = self._expander("Дополнительно", False)
        advanced_header.addWidget(self.advanced_toggle)
        advanced_header.addStretch()
        self.advanced_summary = _label("", "Muted")
        advanced_header.addWidget(self.advanced_summary)
        advanced.addLayout(advanced_header)
        self.advanced_panel = QWidget()
        self.advanced_panel.setObjectName("EditorPlain")
        advanced_options = QVBoxLayout(self.advanced_panel)
        advanced_options.setContentsMargins(0, 6, 0, 0)
        advanced_options.setSpacing(10)
        self.ask_before_run = ToggleSwitch(self.original.get("ask_before_run", False))
        self.ask_before_run.setAccessibleName("Спрашивать перед выполнением")
        self.ask_before_run.setToolTip("Дополнительное подтверждение всей команды. Подтверждения опасных действий сохраняются.")
        self.allow_chaining = ToggleSwitch(self.original.get("allow_chaining", True))
        self.allow_chaining.setAccessibleName("Связка с другими командами")
        self.allow_chaining.setToolTip("Разрешить выполнять эту команду в цепочке с другими командами.")
        for text, note, switch in (
                ("Спрашивать перед выполнением", "Для опасных команд: выключение, удаление", self.ask_before_run),
                ("Связка с другими командами", "«Открой Telegram и сверни окна» — одной фразой", self.allow_chaining)):
            line = QFrame()
            line.setObjectName("AdvancedLine")
            line.setFixedHeight(1)
            advanced_options.addWidget(line)
            row = QHBoxLayout()
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(_label(text, "EditorRowTitle"))
            words.addWidget(_label(note, "Muted"))
            row.addLayout(words, 1)
            row.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
            advanced_options.addLayout(row)
        self.record_game_keys = QCheckBox()
        self.record_game_keys.setAccessibleName(tr("Записывать игровые клавиши (буквы и цифры)"))
        self.record_game_keys.setChecked(False)
        self.record_game_keys.setToolTip("Записывает буквы и цифры только в Dota 2, Counter-Strike 2, War Thunder и Undertale.")
        line = QFrame()
        line.setObjectName("AdvancedLine")
        line.setFixedHeight(1)
        advanced_options.addWidget(line)
        game_keys_row = QHBoxLayout()
        game_keys_label = _label("Записывать игровые клавиши (буквы и цифры)", "EditorRowTitle")
        game_keys_label.setBuddy(self.record_game_keys)
        game_keys_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        game_keys_row.addWidget(game_keys_label, 1)
        game_keys_row.addWidget(self.record_game_keys, 0, Qt.AlignmentFlag.AlignVCenter)
        advanced_options.addLayout(game_keys_row)
        # 0.4.5o: closed when the page opens (the user asked); the arrow opens it
        self.advanced_toggle.setChecked(False)
        self.advanced_panel.hide()
        self.advanced_toggle.toggled.connect(self.advanced_panel.setVisible)
        advanced.addWidget(self.advanced_panel)
        main.addWidget(advanced_card)
        main.addStretch()

        # -- right panel: «Какая команда сработает», what the command has, run / cancel / save --
        self.sidebar, side = _card()
        self.sidebar.setFixedWidth(250)
        side.setSpacing(10)
        side.addLayout(_heading("Какая команда сработает", "Напишите фразу так, как скажете её вслух: Jarvis покажет, откликнется ли эта команда. Проверка ничего не выполняет."))
        self.test_phrase = QLineEdit()
        self.test_phrase.setPlaceholderText("Например: открой телеграм")
        side.addWidget(self.test_phrase)
        self.match_feedback = _label("Напишите фразу вслух — покажем, откликнется ли эта команда.", "Muted")
        side.addLayout(self._side_row("info", self.match_feedback))
        side.addSpacing(6)
        side.addWidget(_label("Команда", "Muted"))
        self.action_count = _label("", "SideStatus")
        self.phrase_count = _label("", "SideStatus")
        side.addLayout(self._side_row("zap", self.action_count))
        side.addLayout(self._side_row("message-square", self.phrase_count))
        self.readiness = _label("", "Muted")
        side.addWidget(self.readiness)
        self.trigger_summary = _label("", "Muted")
        self.trigger_summary.hide()
        side.addWidget(self.trigger_summary)
        self.run_button = QPushButton("Выполнить сейчас")
        self.run_button.setObjectName("EditorToolButton")
        set_button_icon(self.run_button, "play", size=15)
        self.run_button.clicked.connect(self.run_draft)
        side.addSpacing(4)
        side.addWidget(self.run_button)
        side.addStretch()
        body.addWidget(self.sidebar)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        self.footer_status = _label("", "Muted")
        self.footer_status.hide()
        footer.addWidget(self.footer_status, 1)
        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.setObjectName("EditorCancel")
        self.cancel_button.clicked.connect(self.request_close)
        side.addWidget(self.cancel_button)
        self.save_button = QPushButton("Сохранить")
        self.save_button.setObjectName("Primary")
        self.save_button.setMinimumHeight(42)
        self.save_button.clicked.connect(self._validate_accept)
        side.addWidget(self.save_button)
        self._size_grip = QSizeGrip(self)
        footer.addStretch()
        footer.addWidget(self._size_grip, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(footer)

        # Retain the old public controls for integrations; action rows now own
        # visible edit/move/remove buttons instead of a separate vertical rail.
        self.edit_button, self.up_button, self.down_button, self.delete_button = (QPushButton(self) for _ in range(4))
        for button in (self.edit_button, self.up_button, self.down_button, self.delete_button):
            button.hide()
        self.edit_button.clicked.connect(self.edit_action)
        self.up_button.clicked.connect(lambda: self.move_action(-1))
        self.down_button.clicked.connect(lambda: self.move_action(1))
        self.delete_button.clicked.connect(self.remove_action)
        self.record_timer = QTimer(self)
        self.record_timer.setInterval(100)
        self.record_timer.timeout.connect(self._check_recording)
        for field in (self.title_field, self.test_phrase):
            field.textChanged.connect(self._update_readiness)
        for chips in (self.phrase_chips, self.optional_chips):
            chips.changed.connect(self._update_readiness)
        for button in (self.voice_enabled, self.hotkey_toggle, self.schedule_toggle, self.event_toggle,
                       self.ask_before_run, self.allow_chaining, *self.weekday_buttons):
            button.toggled.connect(self._update_readiness)
        self.hotkey.keySequenceChanged.connect(self._update_readiness)
        self.schedule_mode.currentIndexChanged.connect(self._update_schedule_visibility)
        self.schedule_time.timeChanged.connect(self._update_readiness)
        self.schedule_date.dateChanged.connect(self._update_readiness)
        self.event_type.currentIndexChanged.connect(self._update_event_visibility)
        self.event_app.currentIndexChanged.connect(self._update_readiness)
        self._refresh_steps()
        self._update_schedule_visibility()
        self._update_event_visibility()
        self._refresh_trigger_pills()
        ancestor = parent
        while ancestor is not None:
            config = getattr(ancestor, "cfg", None)
            if isinstance(config, dict):
                self._context_config = config
                break
            ancestor = ancestor.parentWidget()
        self.set_context(config=self._context_config)
        translate_widgets(self, get_ui_language())
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self._sync_responsive_layout()
        self._saved_snapshot = self._snapshot()

    def _snapshot(self):
        import json
        return json.dumps(self.get_data(), sort_keys=True, ensure_ascii=False, default=str)

    def has_changes(self) -> bool:
        return self._snapshot() != getattr(self, "_saved_snapshot", None)

    def request_close(self):
        """«Отмена» / back: with unsaved changes ask «Сохранить новую команду?» like Luxify."""
        if not self.has_changes():
            self.reject()
            return
        answer = ask_save_changes(self, new_command=not self.original)
        if answer == SaveChangesCard.SAVE:
            self._validate_accept()
        elif answer == SaveChangesCard.DISCARD:
            self.reject()

    def _phrase_row(self, text, tooltip, chips):
        row = QHBoxLayout()
        row.setSpacing(10)
        heading = QWidget()
        heading.setObjectName("EditorPlain")
        heading.setFixedWidth(150)
        layout = _heading(text, tooltip, "EditorRowLabel")
        layout.setContentsMargins(0, 7, 0, 0)
        heading.setLayout(layout)
        row.addWidget(heading, 0, Qt.AlignmentFlag.AlignTop)
        if isinstance(chips, QWidget):
            row.addWidget(chips, 1)
        else:
            row.addLayout(chips, 1)
        self._phrase_rows.append(row)
        return row

    def _section_header(self, text, mark, layout, checked):
        """«💬 Фразы ………… ⌃»: the whole row opens and closes the section below it."""
        row = QHBoxLayout()
        row.setSpacing(8)
        glyph = QLabel()
        set_label_icon(glyph, mark, size=16, role="muted")
        row.addWidget(glyph)
        button = self._expander(text, checked, chevron=False)
        row.addWidget(button)
        row.addStretch()
        chevron = QToolButton()
        chevron.setObjectName("EditorIconButton")
        chevron.setCursor(Qt.CursorShape.PointingHandCursor)
        chevron.setAccessibleName(text)
        set_button_icon(chevron, "chevron-up" if checked else "chevron-down", size=16, role="muted")
        chevron.clicked.connect(button.toggle)
        button.toggled.connect(lambda state: set_button_icon(
            chevron, "chevron-up" if state else "chevron-down", size=16, role="muted"))
        row.addWidget(chevron)
        layout.addLayout(row)
        return button

    @staticmethod
    def _side_row(mark, label):
        row = QHBoxLayout()
        row.setSpacing(8)
        glyph = QLabel()
        set_label_icon(glyph, mark, size=15, role="muted")
        row.addWidget(glyph, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(label, 1)
        return row

    def _sync_responsive_layout(self):
        if not hasattr(self, "sidebar"):
            return
        # Two-column Luxify layout: editor + right review panel.
        self.editor_nav.setVisible(False)
        compact = self.width() <= 900
        if getattr(self, "_responsive_compact", None) == compact:
            return
        self._responsive_compact = compact
        direction = (QBoxLayout.Direction.TopToBottom if compact
                     else QBoxLayout.Direction.LeftToRight)
        for layout in (*self._phrase_rows, self._hotkey_row, self._action_toolbar):
            layout.setDirection(direction)
        self.sidebar.setFixedWidth(210 if compact else 250)
        self.main_scroll.widget().layout().invalidate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_responsive_layout()

    @staticmethod
    def _expander(text, checked, *, chevron=True):
        """A text toggle; with ``chevron`` a ⌄/⌃ after the text («Дополнительно ⌄»)."""
        button = QToolButton()
        button.setText(text)
        button.setObjectName("EditorExpander")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setCheckable(True)
        button.setChecked(checked)
        if chevron:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            set_button_icon(button, "chevron-up" if checked else "chevron-down", size=15, role="muted")
            button.toggled.connect(lambda state: set_button_icon(
                button, "chevron-up" if state else "chevron-down", size=15, role="muted"))
        else:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        return button

    @staticmethod
    def _trigger_button(text, mark, checked, pill=False):
        button = TriggerPill(text) if pill else QPushButton(text)
        button.setProperty("emptyText", text)
        button.setObjectName("TriggerButton")
        button.setCheckable(True)
        button.setChecked(checked)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_icon(button, mark, size=15, role="muted")
        return button

    def _build_schedule(self):
        settings = self.original.get("schedule") or {}
        panel = QWidget()
        panel.setObjectName("EditorPlain")
        form = QFormLayout(panel)
        form.setContentsMargins(0, 3, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.schedule_mode = QComboBox()
        for label, mode in (("Ежедневно", "daily"), ("Один раз", "once"), ("По дням недели", "weekly"),
                            ("Каждые N минут", "interval")):
            self.schedule_mode.addItem(label, mode)
        self.schedule_minutes = QSpinBox()
        self.schedule_minutes.setRange(1, 1440)
        self.schedule_minutes.setValue(int(settings.get("minutes", 15)))
        self.schedule_mode.setCurrentIndex(max(0, self.schedule_mode.findData(settings.get("mode", "daily"))))
        form.addRow("Повтор", self.schedule_mode)
        self.schedule_time = QTimeEdit(QTime.fromString(settings.get("time", "09:00"), "HH:mm"))
        self.schedule_time.setDisplayFormat("HH:mm")
        form.addRow("Время", self.schedule_time)
        self.schedule_date = QDateEdit(QDate.fromString(settings.get("date", ""), Qt.DateFormat.ISODate))
        if not self.schedule_date.date().isValid() or not settings.get("date"):
            self.schedule_date.setDate(QDate.currentDate())
        self.schedule_date.setCalendarPopup(True)
        self.schedule_date.setDisplayFormat("yyyy-MM-dd")
        form.addRow("Дата", self.schedule_date)
        self.weekdays = QWidget()
        self.weekdays.setObjectName("EditorPlain")
        # Seven checkboxes in one horizontal row impose a too-large minimum
        # width on Windows/Qt. Keep every weekday visible in a compact grid.
        days = QGridLayout(self.weekdays)
        days.setContentsMargins(0, 0, 0, 0)
        days.setHorizontalSpacing(7)
        days.setVerticalSpacing(5)
        self.weekday_buttons = []
        for day, label in enumerate(("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")):
            check = QCheckBox(label)
            check.setChecked(day in settings.get("weekdays", [0, 1, 2, 3, 4]))
            days.addWidget(check, day // 4, day % 4)
            self.weekday_buttons.append(check)
        form.addRow("Дни", self.weekdays)
        return panel

    def _build_event(self):
        settings = self.original.get("event") or {}
        panel = QWidget()
        panel.setObjectName("EditorPlain")
        row = QVBoxLayout(panel)
        row.setContentsMargins(0, 3, 0, 0)
        self.event_type = QComboBox()
        self.event_type.addItem("При запуске приложения", "app_started")
        self.event_type.addItem("При подключении наушников", "headphones_connected")
        from luxai.command_events import EVENTS
        for kind, (_group, title, _need) in EVENTS.items():
            if self.event_type.findData(kind) < 0:
                self.event_type.addItem(title, kind)
        self.event_type.setCurrentIndex(max(0, self.event_type.findData(settings.get("type"))))
        # a program outside the known list, and the card's own settings (kept only when set)
        self._event_program = settings.get("app") if settings.get("app") not in APP_TARGETS else None
        self._event_extra = {key: settings[key] for key in ("cooldown", "minutes", "percent") if key in settings}
        row.addWidget(self.event_type)
        self.event_app = QComboBox()
        for app in sorted(APP_TARGETS):
            self.event_app.addItem(APP_LABELS.get(app, app.title()), app)
        self.event_app.setCurrentIndex(max(0, self.event_app.findData(settings.get("app", "telegram"))))
        row.addWidget(self.event_app)
        return panel

    def _update_schedule_visibility(self, *_):
        form = self.schedule_panel.layout()
        once = self.schedule_mode.currentData() == "once"
        weekly = self.schedule_mode.currentData() == "weekly"
        self.schedule_date.setVisible(once)
        form.labelForField(self.schedule_date).setVisible(once)
        self.weekdays.setVisible(weekly)
        form.labelForField(self.weekdays).setVisible(weekly)
        self._update_readiness()

    def _update_event_visibility(self, *_):
        self.event_app.setVisible(self.event_type.currentData() == "app_started")
        self._update_readiness()

    def set_context(self, planner=None, config=None):
        if config is not None:
            self._context_config = config
        self._planner = planner
        cfg = self._context_config
        self.set_theme(cfg.get("ui_theme", "dark"), cfg.get("ui_accent", "#3978f6"), cfg.get("ui_background"))

    def set_theme(self, theme="dark", accent="#3978f6", background=None):
        p = theme_colors(theme, accent, background)
        self.setStyleSheet(f"""
QDialog#CommandEditorDialog {{ background: {p['bg']}; border: 1px solid {p['border']}; border-radius: 14px; }}
QDialog#CommandEditorDialog[embedded="true"] {{ background: transparent; border: none; border-radius: 0; }}
QScrollArea#CommandEditorScroll > QWidget#qt_scrollarea_viewport {{ background: transparent; border: none; }}
QToolTip {{ background-color: #202939; color: #f8fafc; border: 1px solid #67758d;
            padding: 9px 12px; font-size: 12px; }}
QWidget#EditorPlain, QWidget#CommandEditorBody, QScrollArea#CommandEditorScroll {{ background: transparent; border: none; }}
QFrame#CommandCard {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px; }}
QLabel#EditorPath {{ color: {p['muted']}; font-size: 12px; }}
QLineEdit#CommandTitleField {{ font-size: 15px; padding: 10px 14px; border-radius: 10px; min-height: 22px; }}
QLabel#EditorSectionTitle {{ color: {p['text']}; font-size: 13px; font-weight: 600; }}
QLabel#EditorRowLabel {{ color: {p['text']}; font-size: 13px; }}
QLabel#EditorCardTitle {{ color: {p['text']}; font-size: 18px; font-weight: 700; }}
QLabel#EmptyActionsTitle {{ color: {p['text']}; font-size: 14px; font-weight: 600; }}
QLabel#SideStatus {{ color: {p['text']}; font-size: 12px; }}
QLabel#Muted {{ color: {p['muted']}; font-size: 12px; }}
QFrame#EmptyActions {{ background: transparent; border: 1px solid {p['border']}; border-radius: 12px; }}
QToolButton#EditorExpander {{ border: none; background: transparent; padding: 2px 0; font-size: 14px;
                              font-weight: 600; color: {p['text']}; }}
QPushButton#EditorIconButton, QToolButton#EditorIconButton {{ border: none; background: transparent; padding: 4px; }}
QPushButton#PhraseChip {{ background: {p['selection']}; color: {p['text']}; border: 1px solid {p['border']};
                          padding: 6px 11px; border-radius: 9px; font-size: 12px; text-align: left; }}
QPushButton#AddChip, QPushButton#TriggerButton {{ background: {p['control']}; color: {p['text']};
    border: 1px solid {p['border']}; padding: 7px 12px; border-radius: 9px; font-size: 12px; }}
QPushButton#AddChip:hover, QPushButton#TriggerButton:hover {{ background: {p['hover']}; }}
QPushButton#TriggerButton:checked {{ background: {p['selection']}; border-color: {p['accent']}; }}
QPushButton#EditorToolButton, QPushButton#EditorCancel {{ background: {p['control']}; color: {p['text']};
    border: 1px solid {p['border']}; padding: 8px 14px; border-radius: 9px; font-weight: 600; }}
QPushButton#EditorToolButton:hover, QPushButton#EditorCancel:hover {{ background: {p['hover']}; }}
QPushButton#EditorToolButton:disabled {{ color: {p['muted']}; }}
QPushButton#EditorCancel {{ padding: 10px 14px; }}
QLineEdit {{ border-radius: 9px; }}
QPushButton#Primary {{ background: {p['accent']}; color: white; border: 0; border-radius: 10px;
                       padding: 10px 14px; font-weight: 600; }}
QPushButton#Primary:disabled {{ background: {p["control"]}; color: {p["muted"]}; border: 1px solid {p["border"]}; }}
QListWidget#CommandActionsList {{ background: transparent; border: none; padding: 0; }}
QListWidget#CommandActionsList::item {{ padding: 0; margin: 0; border: none; background: transparent; }}
QFrame#CommandActionRow {{ border: 1px solid {p['border']}; border-radius: 10px; background: {p['field']}; }}
QPushButton#ActionRowButton {{ padding: 3px; border: none; background: transparent; }}
QLabel#ActionNumber {{ color: {p['muted']}; font-size: 12px; }}
QLabel#ActionIcon {{ background: {p['control']}; border: 1px solid {p['border']}; border-radius: 8px; }}
QFrame#CommandActionRow[invalid="true"] {{ border-color: #c2584e; }}
QFrame#CommandActionRow[selected="true"] {{ border-color: {p['accent']}; }}
QLabel#ActionGrip {{ color: {p['muted']}; font-size: 14px; }}
QLabel#ActionRowTitle {{ color: {p['text']}; font-size: 13px; font-weight: 600; }}
QLabel#EditorRowTitle {{ color: {p['text']}; font-size: 13px; font-weight: 600; }}
QFrame#AdvancedLine {{ background: {p['border']}; border: none; }}
QFrame#CommandActionRow QLineEdit, QFrame#CommandActionRow QComboBox, QFrame#CommandActionRow QSpinBox {{
    padding: 5px 9px; border-radius: 8px; }}
""")
        refresh_icons(self, theme, p["accent"])
        for switch in (self.ask_before_run, self.allow_chaining):
            switch.set_theme(theme, p["accent"], background)

    def _refresh_steps(self, selected=None):
        from luxai.ui_action_rows import StepRow
        self.actions_list.clear()
        self._rows = []
        for index, step in enumerate(self.steps):
            row = StepRow(index, step)
            row.changed.connect(self._step_changed)
            row.replace_requested.connect(self._replace_step)
            row.remove_requested.connect(self._remove_step)
            row.pick_requested.connect(self._pick_point)
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setSizeHint(QSize(0, max(50, row.sizeHint().height())))
            self.actions_list.addItem(item)
            self.actions_list.setItemWidget(item, row)
            self._rows.append(row)
        translate_widgets(self.actions_list, get_ui_language())
        count = len(self.steps)
        heights = [self.actions_list.item(row).sizeHint().height() for row in range(count)]
        # the whole list is shown (the page scrolls), not a small box with its own scroll bar
        self.actions_list.setFixedHeight(max(56, sum(heights) + 2 * self.actions_list.spacing() * count + 6))
        if selected is not None and 0 <= selected < count:
            self.actions_list.setCurrentRow(selected)
        elif count:
            self.actions_list.setCurrentRow(count - 1)
        self.empty_hint.setVisible(not count and not self._legacy)
        self.actions_list.setVisible(bool(count))
        self.legacy_panel.setVisible(self._legacy)
        self.counter.setText(str(count or int(self._legacy)) if count or self._legacy else "")
        self.add_button.setEnabled(not self._legacy)
        self.record_button.setEnabled(not self._legacy)
        self.ai_button.setEnabled(not self._legacy and not self._ai_pending)
        self.record_game_keys.setEnabled(not self._legacy)
        self._update_buttons()
        self._update_readiness()

    def _step_changed(self, index, target, location):
        if 0 <= index < len(self.steps):
            self.steps[index] = {"action": self.steps[index]["action"], "target": target, "location": location}
            self._update_readiness()

    def _replace_step(self, index):
        """⟳ «Сменить действие»: the picker again; the new action takes this place."""
        picker = ActionPicker(self)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.step and picker.step.get("action") in CATALOG:
            self.steps[index] = _new_step(picker.step)
            self._refresh_steps(index)

    def _remove_step(self, index):
        if 0 <= index < len(self.steps):
            self.steps.pop(index)
            self._refresh_steps(min(index, len(self.steps) - 1))

    def _rows_moved(self, *_):
        order = [self.actions_list.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self.actions_list.count())]
        if sorted(order) == list(range(len(self.steps))) and order != list(range(len(self.steps))):
            moved = self.actions_list.currentRow()
            self.steps = [self.steps[index] for index in order]
            QTimer.singleShot(0, lambda: self._refresh_steps(moved))

    def _pick_point(self, index, field):
        """◎ «Куда переместить курсор»: Jarvis steps aside, the next click on the screen gives the point."""
        from luxai.ui_trigger_dialogs import pick_point
        top = self.window()
        maximized = top.isMaximized()

        def chosen(x, y):
            field.setText(f"{x} {y}")
            restore()

        def restore():
            top.showMaximized() if maximized else top.showNormal()
            top.raise_()
            top.activateWindow()

        top.showMinimized()
        self._pick_layers = []
        QTimer.singleShot(300, lambda: self._pick_layers.extend(pick_point(chosen, on_cancel=restore)))

    def _row_action(self, index, callback):
        self.actions_list.setCurrentRow(index)
        callback()

    def _update_buttons(self, *_):
        index = self.actions_list.currentRow()
        selected = 0 <= index < len(self.steps)
        for number, row in enumerate(getattr(self, "_rows", [])):
            if row.property("selected") != (number == index):
                row.setProperty("selected", number == index)
                row.style().unpolish(row)
                row.style().polish(row)
        if not hasattr(self, "edit_button"):
            return
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)
        self.up_button.setEnabled(selected and index > 0)
        self.down_button.setEnabled(selected and index < len(self.steps) - 1)

    def add_action(self):
        if self._legacy:
            return
        picker = ActionPicker(self)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.step and picker.step.get("action") in CATALOG:
            # 0.4.5k (Luxify): added at once; its settings are filled in the row (checked on save)
            self.steps.append(_new_step(picker.step))
            self._refresh_steps(len(self.steps) - 1)

    def replace_legacy_action(self):
        """Keep opaque legacy presets intact until a replacement is accepted."""
        if not self._legacy:
            return
        picker = ActionPicker(self)
        if picker.exec() != QDialog.DialogCode.Accepted or not picker.step:
            return
        try:
            replacement = validate_step(picker.step)
        except (TypeError, ValueError) as exc:
            self._feedback(str(exc))
            return
        self.steps = [replacement]
        self._legacy = False
        self._feedback("")
        self._refresh_steps(0)

    def edit_action(self):
        index = self.actions_list.currentRow()
        if not 0 <= index < len(self.steps):
            return
        step = self.steps[index]
        dialog = ActionOptionsDialog(step["action"], step, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.data:
            self.steps[index] = validate_step(dialog.data)
            self._refresh_steps(index)

    def move_action(self, offset):
        index = self.actions_list.currentRow()
        dest = index + offset
        if 0 <= index < len(self.steps) and 0 <= dest < len(self.steps):
            self.steps[index], self.steps[dest] = self.steps[dest], self.steps[index]
            self._refresh_steps(dest)

    def remove_action(self):
        index = self.actions_list.currentRow()
        if 0 <= index < len(self.steps):
            self.steps.pop(index)
            self._refresh_steps(min(index, len(self.steps) - 1))

    def toggle_recording(self):
        if self._recorder is not None:
            self._finish_recording()
            return
        try:
            from luxai.command_recording import ActionRecorder
            recorder = ActionRecorder(max_actions=None,
                                      record_game_keys=self.record_game_keys.isChecked())
            started = recorder.start()
            if started is False or recorder.error:
                raise RuntimeError(recorder.error)
            self._recorder = recorder
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            self._feedback(str(exc))
            return
        self.record_button.setText(tr("Остановить запись"))
        set_button_icon(self.record_button, "square-stop", role="danger")
        self._feedback(tr("Запись: выполните действия в другом приложении. Esc или кнопка записи остановит запись."))
        self.record_timer.start()
        self.record_game_keys.setEnabled(False)
        if self.isVisible():
            self._start_record_overlay()
        self._update_readiness()

    def _start_record_overlay(self):
        self._record_was_visible = self.isVisible()
        parent = self.parentWidget()
        top = parent.window() if parent is not None else None
        self._record_restore_parent = top if top is not self and top is not None and top.isVisible() else None
        self._record_restore_maximized = bool(self._record_restore_parent is not None
                                              and self._record_restore_parent.isMaximized())
        if self._record_restore_parent is not None:
            self._record_restore_parent.showMinimized()
        self.showMinimized()
        self._record_overlay = RecordingOverlay()
        self._record_overlay.stop_requested.connect(lambda: self._finish_recording(append=True))
        self._record_overlay.cancel_requested.connect(lambda: self._finish_recording(append=False))
        self._record_overlay.show()
        screen = self._record_overlay.screen()
        if screen is not None:
            area = screen.availableGeometry()
            self._record_overlay.move(area.center().x() - self._record_overlay.width() // 2,
                                      area.top() + 16)
        self._record_overlay.raise_()
        self._record_overlay.activateWindow()

    def _restore_after_recording(self):
        overlay, self._record_overlay = self._record_overlay, None
        if overlay is not None:
            overlay.setModal(False)
            overlay.close()
            overlay.deleteLater()
        parent, self._record_restore_parent = self._record_restore_parent, None
        if parent is not None:
            if getattr(self, "_record_restore_maximized", False):
                parent.showMaximized()
            else:
                parent.showNormal()
        if self._record_was_visible:
            self.showNormal()
            self.raise_()
            self.activateWindow()
        self._record_was_visible = False

    def _check_recording(self):
        if self._recorder is not None and not self._recorder.active:
            self._finish_recording()
        elif self._recorder is not None and self._record_overlay is not None:
            self._record_overlay.update_status(self._recorder.count, self._recorder.preview)

    def _finish_recording(self, append=True):
        recorder, self._recorder = self._recorder, None
        self.record_timer.stop()
        if recorder is None:
            self._restore_after_recording()
            return
        try:
            steps = [validate_step(step) for step in recorder.stop()]
            if append:
                self.steps.extend(steps)
                self._refresh_steps()
                self._feedback(recorder.error or tr("Запись завершена. Проверьте действия перед сохранением."))
        except (ValueError, TypeError, RuntimeError, OSError) as exc:
            self._feedback(str(exc))
        self.record_button.setText(tr("Запись"))
        self.record_game_keys.setEnabled(True)
        set_button_icon(self.record_button, "circle-dot", size=16, role="danger")
        self._restore_after_recording()
        self._update_readiness()

    def request_ai(self):
        if self._legacy or self._ai_pending:
            return
        prompt, accepted = QInputDialog.getMultiLineText(self, tr("Действия с ИИ"), tr("Опишите, что должна сделать команда:"))
        if not accepted or not prompt.strip():
            return
        self._ai_prompt = prompt.strip()
        self._ai_pending = True
        self.ai_button.setEnabled(False)
        self._feedback(tr("ИИ подбирает действия…"))
        self.ai_requested.emit(self._ai_prompt, self)

    def apply_ai_result(self, plan=None, error=""):
        self._ai_pending = False
        if error:
            self._feedback(str(error))
            self._refresh_steps()
            return
        try:
            from luxai.macro_planner import validate_generated_macro
            validated = validate_generated_macro(plan, self._ai_prompt)
            if not validated:
                raise ValueError(tr("ИИ не предложил допустимых действий. Уточните задачу."))
            steps = [validate_step(step) for step in validated.get("steps", [])]
            if not steps:
                raise ValueError(tr("ИИ не предложил допустимых действий. Уточните задачу."))
            self.steps.extend(steps)
            self._feedback(tr("Действия добавлены. Проверьте их перед сохранением."))
        except (ValueError, TypeError, KeyError) as exc:
            self._feedback(str(exc))
        self._refresh_steps()

    def _feedback(self, message):
        self.action_feedback.setText(tr(message))
        self.action_feedback.setVisible(bool(message))

    def get_data(self):
        data = dict(self.original)
        if not (self._legacy and not self.steps):
            first = self.steps[0] if self.steps else {"action": "", "target": "", "location": "desktop"}
            data.update({"action": first["action"], "target": first["target"], "location": first["location"],
                         "appid": None, "steps": [dict(step) for step in self.steps]})
        data.update({
            "id": self.original.get("id"), "category": self.original.get("category", "Мои команды"),
            "title": self.title_field.text().strip(), "phrases": self.phrase_chips.get_values(),
            "optional_words": self.optional_chips.get_values(), "voice_enabled": self.voice_enabled.isChecked(),
            "hotkey": self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText) if self.hotkey_toggle.isChecked() else "",
            "schedule": {}, "event": {}, "ask_before_run": self.ask_before_run.isChecked(),
            "allow_chaining": self.allow_chaining.isChecked(), "enabled": self.original.get("enabled", True),
            "learned": self.original.get("learned", False),
        })
        if self.schedule_toggle.isChecked() and self.schedule_mode.currentData() == "interval":
            data["schedule"] = {"mode": "interval", "minutes": self.schedule_minutes.value()}
        elif self.schedule_toggle.isChecked():
            mode = self.schedule_mode.currentData()
            data["schedule"] = {"mode": mode, "time": self.schedule_time.time().toString("HH:mm")}
            if mode == "once":
                data["schedule"]["date"] = self.schedule_date.date().toString(Qt.DateFormat.ISODate)
            elif mode == "weekly":
                data["schedule"]["weekdays"] = [index for index, button in enumerate(self.weekday_buttons) if button.isChecked()]
        if self.event_toggle.isChecked():
            kind = self.event_type.currentData()
            data["event"] = {"type": kind}
            if kind in ("app_started", "app_closed"):
                data["event"]["app"] = self._event_program or self.event_app.currentData()
            wanted = {"cooldown"} | ({"minutes"} if kind in ("user_idle", "user_returned") else set()) \
                | ({"percent"} if kind == "battery_low" else set())
            data["event"].update({key: value for key, value in self._event_extra.items() if key in wanted})
        return data

    # ---- the «Запуск» cards (0.4.5k) ----

    def _hotkey_value(self) -> str:
        from luxai.command_triggers import normalize_hotkey
        try:
            return normalize_hotkey(self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText))
        except ValueError:
            return ""

    def _edit_hotkey(self, checked=False):
        from luxai.ui_trigger_dialogs import HotkeyDialog
        self.hotkey_toggle.setChecked(not checked)  # the click toggled it; the card decides
        dialog = HotkeyDialog(self._hotkey_value() if self.hotkey_toggle.isChecked() else "", self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.value:
            names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Meta"}
            portable = "+".join(names.get(part, part.upper()) for part in dialog.value.split("+"))
            self.hotkey.setKeySequence(QKeySequence(portable))
            self.hotkey_toggle.setChecked(True)
        self._refresh_trigger_pills()

    def _current_schedule(self) -> dict:
        toggled = self.schedule_toggle.isChecked()
        self.schedule_toggle.setChecked(True)
        value = self.get_data()["schedule"]
        self.schedule_toggle.setChecked(toggled)
        return value

    def _edit_schedule(self, checked=False):
        from luxai.ui_trigger_dialogs import ScheduleDialog
        self.schedule_toggle.setChecked(not checked)
        dialog = ScheduleDialog(self._current_schedule() if self.schedule_toggle.isChecked() else None, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._apply_schedule(dialog.value())
            self.schedule_toggle.setChecked(True)
        self._refresh_trigger_pills()

    def _apply_schedule(self, value):
        self.schedule_mode.setCurrentIndex(self.schedule_mode.findData(value["mode"]))
        if value["mode"] == "interval":
            self.schedule_minutes.setValue(value["minutes"])
            return
        self.schedule_time.setTime(QTime.fromString(value["time"], "HH:mm"))
        if value["mode"] == "once":
            self.schedule_date.setDate(QDate.fromString(value["date"], Qt.DateFormat.ISODate))
        for index, button in enumerate(self.weekday_buttons):
            button.setChecked(index in value.get("weekdays", []))

    def _edit_event(self, checked=False):
        from luxai.ui_trigger_dialogs import EventDialog
        self.event_toggle.setChecked(not checked)
        current = self.get_data()["event"] if self.event_toggle.isChecked() else None
        dialog = EventDialog(current, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            value = dialog.value()
            self.event_type.setCurrentIndex(self.event_type.findData(value["type"]))
            app = value.get("app")
            self._event_program = app if app and app not in APP_TARGETS else None
            if app in APP_TARGETS:
                self.event_app.setCurrentIndex(self.event_app.findData(app))
            self._event_extra = {key: value[key] for key in ("cooldown", "minutes", "percent") if key in value}
            self.event_toggle.setChecked(True)
        self._refresh_trigger_pills()
        self._update_readiness()

    def _refresh_trigger_pills(self, *_):
        if not hasattr(self, "event_extra_ready") and not hasattr(self, "_event_extra"):
            return
        from luxai.command_events import describe
        from luxai.ui_trigger_dialogs import describe_schedule, pretty_hotkey
        data = self.get_data()
        values = ((self.hotkey_toggle, pretty_hotkey(data["hotkey"].casefold().replace("meta", "win"))
                   if data["hotkey"] else ""),
                  (self.schedule_toggle, describe_schedule(data["schedule"]) if data["schedule"] else ""),
                  (self.event_toggle, tr(describe(data["event"])) if data["event"] else ""))
        for pill, value in values:
            active = pill.isChecked() and bool(value)
            pill.setProperty("clearable", active)
            pill.setText(value + "   ×" if active else tr(pill.property("emptyText")))
            pill.setProperty("i18n_skip", active)

    def _validated_data(self):
        payload = self.get_data()
        payload["id"] = payload.get("id") or "user_preview"
        return checked_command(payload)

    def _update_readiness(self, *_):
        if not hasattr(self, "save_button"):
            return
        data = self.get_data()
        action_count = len(self.steps) or int(self._legacy)
        self.action_count.setText(tr("Действия: {count}").format(count=action_count) if action_count
                                  else tr("Нет действий"))
        if data["phrases"]:
            self.phrase_count.setText(tr("Фразы: {count}").format(count=len(data["phrases"])))
        else:
            self.phrase_count.setText(tr("Нет фраз — команду не сказать") if data["voice_enabled"]
                                      else tr("Без фраз: запуск клавишей, по расписанию или событию"))
        self.path_label.setText(tr(str(data.get("category") or "Мои команды")) + "  →  "
                                + (data["title"] or tr("новая команда")))
        enabled = [tr(name) for flag, name in ((data["ask_before_run"], "спрашивать"),
                                               (data["allow_chaining"], "связка")) if flag]
        self.advanced_summary.setText(tr("включено: {items}").format(items=", ".join(enabled)) if enabled else "")
        ready = False
        try:
            self._validated_data()
            ready = True
        except (ValueError, TypeError):
            pass
        message = "Готово к запуску" if ready else "Добавьте название" if not data["title"] else "Добавьте действие" if not action_count else "Добавьте фразу" if data["voice_enabled"] and not data["phrases"] else "Проверьте настройки запуска"
        message = tr(message)
        if not ready and data["title"] and action_count:
            from luxai.ui_action_rows import step_problem
            problems = [(index, step_problem(step)) for index, step in enumerate(self.steps)]
            index, problem = next(((index, problem) for index, problem in problems if problem), (None, ""))
            if problem:
                message = tr("Шаг {number}: {problem}").format(number=index + 1, problem=tr(problem))
        self.readiness.setText(message)
        self.readiness.setVisible(not ready)
        self.footer_status.setText(tr("Изменения ещё не сохранены."))
        self.save_button.setEnabled(ready and self._recorder is None)
        self.run_button.setEnabled(ready and self._recorder is None)
        triggers = []
        for enabled, name in ((data["voice_enabled"], "Голосом"), (data["hotkey"], "Сочетание клавиш"),
                              (data["schedule"], "По расписанию"), (data["event"], "По событию")):
            if enabled:
                triggers.append(tr(name))
        self.trigger_summary.setText(" · ".join(triggers))
        text = self.test_phrase.text().strip()
        if not text:
            self.match_feedback.setText(tr("Напишите фразу вслух — покажем, откликнется ли эта команда."))
        elif not data["voice_enabled"]:
            self.match_feedback.setText(tr("Голосовой запуск выключен."))
        else:
            from luxai.command_registry import phrase_matches
            matched = phrase_matches(data, text, prefix=self._context_config.get("wake_prefix", "Jarvis"))
            self.match_feedback.setText(tr("Фраза подходит") if matched else tr("Фраза не подходит"))

    def run_draft(self):
        try:
            payload = self._validated_data()
        except (ValueError, TypeError) as exc:
            self._feedback(str(exc))
            return
        self.run_requested.emit(payload)

    def _validate_accept(self):
        try:
            self._validated_data()
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, tr("Ошибка команды"), tr(str(exc)))
            return
        self._finish_recording()
        self.accept()

    def done(self, result):
        self._finish_recording(append=False)
        super().done(result)

    def set_embedded(self, embedded: bool = True):
        """Show inside the Commands page instead of a separate window.

        The main window header then shows «‹ Jarvis | Команды | …» and its
        back arrow; Save/Cancel keep using accept()/reject() and finished().
        """
        self._embedded = bool(embedded)
        if self._embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
            self.setMinimumSize(0, 0)
            for widget in (*self._header_widgets, self._size_grip):
                widget.hide()
            self.layout().setContentsMargins(0, 0, 0, 0)
        # 0.4.5l: inside the page it paints nothing of its own — the window's black panel, 1 px frame and
        # rounded corners showed as a dark line along the sides and dark strips between the cards
        self.setProperty("embedded", self._embedded)
        self.setAutoFillBackground(False)
        self.main_scroll.viewport().setAutoFillBackground(False)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        if (not getattr(self, "_embedded", False) and event.button() == Qt.MouseButton.LeftButton
                and event.position().y() < 100):
            handle = self.windowHandle()
            if handle is None or not handle.startSystemMove():
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event):
        self._finish_recording(append=False)
        super().closeEvent(event)
