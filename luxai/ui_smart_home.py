"""Home Assistant setup and manual controls embedded in the extensions page."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from luxai.extensions_catalog import L, text
from luxai.icons import icon, set_button_icon
from luxai.smart_home import describe, words
from luxai.ui_choices import ChoiceBox
from luxai.ui_dialogs import MessageBox as QMessageBox


def _button(caption, symbol):
    button = QPushButton(caption)
    button.setObjectName("ExtConfigure")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAutoDefault(False)
    set_button_icon(button, symbol, size=16)
    return button


def _label():
    label = QLabel()
    label.setObjectName("ExtRowHint")
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class HomePanel(QFrame):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.runtime = view.runtime
        self.lang = view.language
        self.setObjectName("ExtSettingRow")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(9)
        self.feedback = _label()
        layout.addWidget(self.feedback)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(text(L("Поиск по имени или ID", "Search by name or ID", "Caută după nume sau ID"), self.lang))
        self.filter.textChanged.connect(self.populate)
        layout.addWidget(self.filter)
        self.choice = ChoiceBox()
        self.choice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.choice.currentIndexChanged.connect(self.select)
        layout.addWidget(self.choice)
        self.detail = _label()
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.detail)
        row = QHBoxLayout()
        self.buttons = {}
        for action, symbol in (("on", "power"), ("off", "power"), ("scene", "play")):
            button = _button(words(action, self.lang), symbol)
            button.clicked.connect(lambda _checked=False, key=action: self.run(key))
            row.addWidget(button, 1)
            self.buttons[action] = button
        layout.addLayout(row)
        self.dimmer = QWidget()
        self.dimmer.setObjectName("ExtContent")
        dim = QHBoxLayout(self.dimmer)
        dim.setContentsMargins(0, 0, 0, 0)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, 100)
        self.slider.setAccessibleName(words("dim", self.lang))
        self.level = QLabel()
        self.level.setObjectName("ExtRowTitle")
        self.level.setMinimumWidth(46)
        self.slider.valueChanged.connect(lambda value: self.level.setText(f"{value}%"))
        self.apply = _button(text(L("Применить", "Apply", "Aplică"), self.lang), "circle-check")
        self.apply.clicked.connect(lambda: self.run("dim"))
        title = QLabel(words("dim", self.lang))
        title.setObjectName("ExtRowTitle")
        dim.addWidget(title)
        dim.addWidget(self.slider, 1)
        dim.addWidget(self.level)
        dim.addWidget(self.apply)
        layout.addWidget(self.dimmer)
        if hasattr(self.runtime, "home_changed"):
            self.runtime.home_changed.connect(self.render)
        self.render()

    def run(self, action):
        target = self.choice.currentData()
        level = self.slider.value() if action == "dim" else None
        if not self.view.flush() or self.view.dirty:
            return
        if action != "list" and (not target or target not in self.runtime.home_devices):
            return  # A pending address or credential change invalidated this selection.
        error = self.runtime.run_home(action, target or "", level)
        if error:
            self.view.home_status.setText(words(error, self.lang))

    def render(self):
        runtime, view = self.runtime, self.view
        busy = getattr(runtime, "home_result", "") == "busy"
        online = getattr(runtime, "home_connected", False)
        view.home_check.setText(text(L("Обновить", "Refresh", "Actualizează") if online else
                                     L("Проверить", "Check connection", "Verifică"), self.lang))
        view.home_check.setEnabled(hasattr(runtime, "run_home") and not busy)
        detail = runtime.home_description(self.lang) if hasattr(runtime, "home_description") else words("idle", self.lang)
        view.home_status.setText(detail)
        self.feedback.setText(detail)
        self.feedback.setVisible(bool(getattr(runtime, "home_devices", {})) and runtime.home_result not in ("ok", "verified"))
        view.home_dot.set_color("#7c8696" if busy or not online else "#32b87a")
        self.setEnabled(not busy)
        self.populate()

    def populate(self):
        devices = getattr(self.runtime, "home_devices", {})
        previous = self.choice.currentData()
        self.choice.blockSignals(True)
        self.choice.clear()
        self.filter.setVisible(len(devices) > 6)
        search = self.filter.text().strip().casefold() if len(devices) > 6 else ""
        for device in sorted(devices.values(), key=lambda d: (d.domain != "light", d.name.casefold())):
            caption = f"{device.name}   ·   {device.entity_id}"
            if search in caption.casefold():
                self.choice.addItem(caption, device.entity_id)
        self.choice.setCurrentIndex(max(0, self.choice.findData(previous)) if self.choice.count() else -1)
        self.choice.blockSignals(False)
        self.select()

    def select(self):
        devices = getattr(self.runtime, "home_devices", {})
        key = self.choice.currentData()
        device = devices.get(key)
        self.choice.setVisible(bool(device))
        if device:
            self.detail.setText(describe(device, self.lang))
        elif devices:
            self.detail.setText(words("missing", self.lang))
        else:
            self.detail.setText(self.view.home_status.text())
        scene = bool(device and device.domain == "scene")
        ready = bool(device and device.available and self.runtime.enabled("smart_home"))
        for action, button in self.buttons.items():
            button.setVisible(bool(device) and (action == "scene") == scene)
            button.setEnabled(ready)
        self.dimmer.setVisible(bool(device and device.dimmable))
        self.dimmer.setEnabled(ready)
        if device and device.dimmable:
            value = device.brightness or 100
            self.slider.setValue(value)
            self.level.setText(f"{value}%")


def add_home_row(view, card, key):
    from luxai.ui_extensions import StatusDot
    if key == "@home_devices":
        view.home_panel = HomePanel(view)
        card.add_row(view.home_panel)
        return
    field = view.fields["ha_token"]
    forget = text(L("Удалить сохранённый токен?", "Remove the saved token?", "Ștergi tokenul salvat?"), view.language)
    field.forget_action = field.line.addAction(icon("trash", color="#94a3b8"), QLineEdit.ActionPosition.LeadingPosition)
    field.forget_action.setToolTip(forget)
    field.set_saved(field.saved, view.language)

    def remove():
        if QMessageBox.question(view.window(), "Home Assistant", forget, QMessageBox.StandardButton.Yes |
                                QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        from luxai.secure_keys import clear_api_key
        try:
            clear_api_key("home_assistant")
        except OSError:
            view.home_status.setText(words("storage", view.language))
            return
        field.set_value("")
        field.set_saved(False, view.language)
        view.runtime.reset_home()

    field.forget_action.triggered.connect(remove)
    holder = QFrame()
    holder.setObjectName("ExtSettingRow")
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 12, 0, 12)
    view.home_dot = StatusDot()
    view.home_status = _label()
    view.home_check = _button("", "refresh-cw")
    view.home_check.clicked.connect(lambda: view.home_panel.run("list"))
    row.addWidget(view.home_dot)
    row.addWidget(view.home_status, 1)
    row.addWidget(view.home_check)
    card.add_row(holder)
