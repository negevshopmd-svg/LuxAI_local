"""OBS controls and Twitch feedback inside the existing plugin settings page."""
from __future__ import annotations

from luxai.ui_choices import ChoiceBox, ChoiceCompleter
from PySide6.QtCore import Qt, QStringListModel
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from luxai.extensions_catalog import L, text
from luxai.icons import icon, set_button_icon
from luxai.streamer import describe, words
from luxai.ui_dialogs import MessageBox as QMessageBox

_LABELS = {
    "check": L("Проверить OBS", "Check OBS", "Verifică OBS"),
    "refresh": L("Обновить", "Refresh", "Actualizează"),
    "ready": L("OBS ответил", "OBS responded", "OBS a răspuns"),
    "untested": L("Связь не проверена", "Not checked yet", "Conexiune neverificată"),
    "check_failed": L("Ошибка OBS", "OBS error", "Eroare OBS"),
    "hint": L("Проверьте связь, чтобы выбрать сцену и управлять OBS.",
              "Check the connection to select a scene and control OBS.",
              "Verifică legătura pentru a alege scena și a controla OBS."),
    "scene": L("Сменить сцену", "Switch scene", "Schimbă scena"),
    "start_stream": L("Начать эфир", "Go live", "Pornește transmisia"),
    "stop_stream": L("Завершить эфир", "End stream", "Încheie transmisia"),
    "start_record": L("Начать запись", "Start recording", "Pornește înregistrarea"),
    "stop_record": L("Остановить запись", "Stop recording", "Oprește înregistrarea"),
    "pause_record": L("Пауза записи", "Pause recording", "Pauză înregistrare"),
    "resume_record": L("Продолжить запись", "Resume recording", "Reia înregistrarea"),
    "mute": L("Выключить микрофон", "Mute microphone", "Oprește microfonul"),
    "unmute": L("Включить микрофон", "Unmute microphone", "Pornește microfonul"),
    "start_replay": L("Запустить буфер", "Start replay buffer", "Pornește bufferul"),
    "stop_replay": L("Остановить буфер", "Stop replay buffer", "Oprește bufferul"),
    "save_clip": L("Сохранить клип", "Save clip", "Salvează clipul"),
    "mic": L("Автоматически · Mic/Aux", "Automatic · Mic/Aux", "Automat · Mic/Aux"),
    "forget": L("Удалить сохранённый пароль OBS?", "Remove the saved OBS password?", "Ștergi parola OBS salvată?"),
    "forget_error": L("Не удалось удалить пароль OBS.", "Could not delete the OBS password.", "Nu am putut șterge parola OBS."),
    "retry": L("Повторить", "Retry", "Reîncearcă"),
    "preview_hint": L("Два примера с выбранными настройками. Если включён голос, прозвучит фраза.",
                      "Try sample messages with your settings. If speech is on, one will be read aloud.",
                      "Testează câteva mesaje. Dacă ai activat vocea, vei auzi o replică."),
    "test_overlay": L("Показать ленту", "Preview feed", "Arată mesajele"),
    "test_now": L("Проверить", "Preview", "Testează"),
    "ignored": L("Скрытые пользователи", "Hidden users", "Utilizatori ascunși"),
    "channel": L("Например twitchdev", "For example twitchdev", "De exemplu twitchdev"),
}


def connection_status(identifier, runtime, language, configured):
    """A default OBS address is not proof of a successful connection."""
    from luxai.extensions_catalog import ui
    neutral, ok, busy, error = "#7c8696", "#32b87a", "#6f9df5", "#e26675"
    if identifier == "obs":
        code = getattr(runtime, "obs_result", "")
        if code == "checking":
            return words("checking", language), busy
        if getattr(runtime, "obs_state", None) is not None:
            return text(_LABELS["ready"], language), ok
        if code:
            return text(_LABELS["check_failed"], language), error
        return text(_LABELS["untested"], language), neutral
    status = getattr(runtime, "twitch_status", "idle")
    labels = {
        "joined": (L("Подключено", "Connected", "Conectat"), ok),
        "joining": (L("Подключение…", "Connecting…", "Conectare…"), busy),
        "retry": (L("Повторная попытка…", "Reconnecting…", "Reconectare…"), "#e5a54b"),
        "denied": (L("Нет доступа", "Access denied", "Acces refuzat"), error),
        "bad_channel": (L("Проверьте канал", "Check channel", "Verifică numele"), error),
    }
    if status in labels:
        label, color = labels[status]
        return text(label, language), color
    return ui("connected" if configured else "not_connected", language), neutral


def _button(label, symbol):
    button = QPushButton(label)
    button.setObjectName("ExtConfigure")
    button.setAutoDefault(False)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    set_button_icon(button, symbol, size=16)
    return button


def _label(title=False):
    label = QLabel()
    label.setObjectName("ExtRowTitle" if title else "ExtRowHint")
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class ConnectionRow(QFrame):
    def __init__(self, view):
        super().__init__()
        from luxai.ui_extensions import StatusDot
        self.view = view
        self.runtime = view.runtime
        self.language = view.language
        self.setObjectName("ExtSettingRow")
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 12, 0, 12)
        self.column.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.dot = StatusDot()
        self.title = _label(True)
        row.addWidget(self.dot)
        row.addWidget(self.title, 1)
        self.button = _button("", "refresh-cw")
        row.addWidget(self.button)
        self.column.addLayout(row)
        self.detail = _label()
        self.column.addWidget(self.detail)
        if hasattr(self.runtime, "streamer_changed"):
            self.runtime.streamer_changed.connect(self.render)

    def tr_label(self, key):
        return text(_LABELS[key], self.language)

    def report(self, detail):
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))


class ObsPanel(ConnectionRow):
    def __init__(self, view):
        super().__init__(view)
        self.button.clicked.connect(lambda: self.run("status"))
        self.controls = QWidget()
        self.controls.setObjectName("ExtContent")
        box = QVBoxLayout(self.controls)
        box.setContentsMargins(0, 4, 0, 0)
        box.setSpacing(8)
        row = QHBoxLayout()
        self._last_scene = None
        self.scenes = ChoiceBox()
        self.scenes.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scenes.setMinimumContentsLength(6)
        self.scenes.setAccessibleName(self.tr_label("scene"))
        row.addWidget(self.scenes, 1)
        self.switch = _button(self.tr_label("scene"), "layers")
        self.switch.clicked.connect(lambda: self.run("scene", self.scenes.currentText()))
        row.addWidget(self.switch)
        box.addLayout(row)
        self.buttons = {}
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (slot, symbol) in enumerate((("stream", "radio"), ("record", "circle-dot"), ("mic", "mic"),
                                             ("pause", "circle-pause"), ("replay", "refresh-cw"), ("clip", "save"))):
            button = _button("", symbol)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda checked=False, b=button: self.run(b.property("obsAction")))
            grid.addWidget(button, i // 2, i % 2)
            self.buttons[slot] = button
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        box.addLayout(grid)
        self.column.addWidget(self.controls)
        mic = view.fields["mic_input"]
        mic.setPlaceholderText(self.tr_label("mic"))
        self.inputs = QStringListModel(self)
        completer = ChoiceCompleter(self.inputs, mic)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        mic.setCompleter(completer)
        self.render()

    def run(self, action, target=""):
        if self.runtime is not None and self.view.flush():
            if self.view.dirty:
                return
            code = self.runtime.run_obs(action, target)
            if code:
                self.report(words(code, self.language))

    def render(self):
        state = getattr(self.runtime, "obs_state", None)
        code = getattr(self.runtime, "obs_result", "")
        busy = code == "checking"
        self.button.setEnabled(not busy and self.runtime is not None)
        self.button.setText(self.tr_label("refresh" if state else "check"))
        self.controls.setVisible(bool(state and state.scenes))
        self.controls.setEnabled(bool(state and not busy and self.runtime.enabled("streamer_helper")))
        if busy:
            self.dot.set_color("#6f9df5")
            self.title.setText(words(code, self.language))
            self.report("")
            return
        if state is None:
            self.dot.set_color("#e26675" if code else "#7c8696")
            self.title.setText(self.tr_label("check_failed" if code else "untested"))
            self.report(words(code, self.language) if code else self.tr_label("hint"))
            return
        self.dot.set_color("#32b87a")
        self.title.setText(self.tr_label("ready"))
        detail = describe(code, state, self.language)
        if not self.runtime.enabled("streamer_helper"):
            detail += " " + words("disabled", self.language)
        elif code == "status" and state.muted is None:
            detail += " " + words("no_mic", self.language)
        self.report(detail)
        if tuple(self.scenes.itemText(i) for i in range(self.scenes.count())) != state.scenes:
            self.scenes.clear()
            self.scenes.addItems(list(state.scenes))
        if self._last_scene != state.scene and state.scene:
            self.scenes.setCurrentText(state.scene)
            self._last_scene = state.scene
        if self.inputs.stringList() != list(state.inputs):
            self.inputs.setStringList(list(state.inputs))
        for slot, action, enabled in (
            ("stream", "stop_stream" if state.stream else "start_stream", state.stream is not None),
            ("record", "stop_record" if state.record else "start_record", state.record is not None),
            ("pause", "resume_record" if state.paused else "pause_record", bool(state.record)),
            ("mic", "unmute" if state.muted else "mute", state.muted is not None),
            ("replay", "stop_replay" if state.replay else "start_replay", True),
            ("clip", "save_clip", bool(state.replay)),
        ):
            button = self.buttons[slot]
            button.setText(self.tr_label(action))
            button.setProperty("obsAction", action)
            button.setEnabled(enabled)


class ChatStatus(ConnectionRow):
    def __init__(self, view):
        super().__init__(view)
        self.button.setText(self.tr_label("retry"))
        self.button.clicked.connect(self.retry)
        view.fields["twitch_channel"].setPlaceholderText(self.tr_label("channel"))
        self.render()

    def retry(self):
        if self.view.flush() and self.runtime is not None:
            self.runtime.retry_twitch()

    def render(self):
        from luxai.twitch_chat import channel_name
        code = getattr(self.runtime, "twitch_status", "idle")
        self.dot.set_color({"joined": "#32b87a", "joining": "#6f9df5", "denied": "#e26675",
                            "bad_channel": "#e26675", "retry": "#e5a54b"}.get(code, "#7c8696"))
        self.button.setVisible(code in ("retry", "denied"))
        channel = self.runtime.settings("streamer_helper").get("twitch_channel", "") if self.runtime else ""
        self.title.setText(words(code, self.language, channel=channel_name(channel)))
        self.report("")


def _preview(view, overlay_only):
    button = _button(text(_LABELS["test_overlay" if overlay_only else "test_now"], view.language), "eye")
    button.setEnabled(view.runtime is not None)

    def clicked():
        if not view.flush():
            return
        cfg = view.collect()
        if not overlay_only and not any(cfg[k] for k in ("chat_overlay", "chat_island", "read_chat")):
            view.message.setText(words("outputs_off", view.language))
            return
        view.runtime.preview_stream_chat(cfg, overlay_only=overlay_only)
        if not overlay_only:
            hints = []
            if cfg["chat_island"] and not view.runtime.enabled("status_island"):
                hints.append(words("island_off", view.language))
            elif cfg["chat_island"] and view.runtime.settings("status_island").get("p_twitch") == "off":
                hints.append(words("island_hidden", view.language))
            if cfg["read_chat"] and not view.runtime.host.cfg.get("tts_enabled", True):
                hints.append(words("silent", view.language))
            view.message.setText(" ".join(hints))

    button.clicked.connect(clicked)
    return button


def _password(view):
    field = view.fields["obs_password"]
    action = field.line.addAction(icon("trash", color="#94a3b8"), QLineEdit.ActionPosition.LeadingPosition)
    action.setToolTip(text(_LABELS["forget"], view.language))

    def forget():
        if QMessageBox.question(view.window(), "OBS Studio", text(_LABELS["forget"], view.language),
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        from luxai.secure_keys import clear_api_key
        try:
            clear_api_key("obs")
        except OSError:
            view.message.setText(text(_LABELS["forget_error"], view.language))
            return
        field.set_value("")
        field.set_saved(False, view.language)
        view.runtime.reset_obs()

    field.forget_action = action
    action.triggered.connect(forget)
    field.set_saved(field.saved, view.language)


def add_streamer_row(view, card, key):
    from luxai.ui_extension_settings import _row
    if key == "@obs_panel":
        _password(view)
        view.obs_panel = ObsPanel(view)
        card.add_row(view.obs_panel)
    elif key == "@twitch_status":
        view.twitch_row = ChatStatus(view)
        card.add_row(view.twitch_row)
    elif key == "@ignored_note":
        title = _label(True)
        title.setText(text(_LABELS["ignored"], view.language))
        title.setContentsMargins(0, 12, 0, 0)
        card.add_row(title)
    elif key == "@overlay_preview":
        card.add_row(_preview(view, True))
    elif key == "@chat_preview":
        card.add_row(_row(words("preview", view.language), text(_LABELS["preview_hint"], view.language),
                          _preview(view, False)))
