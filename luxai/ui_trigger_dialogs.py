"""«Запуск» cards of the command editor (0.4.5k), drawn over the window like the action picker.

Горячая клавиша — press the shortcut; По расписанию — once / every day / weekdays / chosen days /
every N minutes with the next run shown; По событию — every event of luxai.command_events with its
settings and «не чаще, чем раз в N сек». Also the «pick a point on the screen» overlay used by mouse
actions. Each card only edits a dict; the editor decides what to keep.
"""
from __future__ import annotations

import ctypes
import sys
from datetime import datetime, timedelta

from PySide6.QtCore import QDate, QMargins, QPoint, Qt, QTime, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QButtonGroup, QDateEdit, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QSpinBox, QStackedWidget, QTimeEdit, QVBoxLayout, QWidget,
)

from luxai.ui_action_picker import ScrimDialog, _close_button, _icon_box
from luxai.ui_i18n import get_ui_language, tr, translate_widgets

WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
WORKDAYS = [0, 1, 2, 3, 4]


def style_calendar(date_edit):
    """The month popup: Monday first, no week numbers or grid, weekends not red, past days not chosen."""
    from PySide6.QtGui import QTextCharFormat
    calendar = date_edit.calendarWidget()
    calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
    calendar.setGridVisible(False)
    calendar.setVerticalHeaderFormat(calendar.VerticalHeaderFormat.NoVerticalHeader)
    plain = QTextCharFormat()
    for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
        calendar.setWeekdayTextFormat(day, plain)
    header = QTextCharFormat()
    header.setForeground(QColor("#8a92a0"))
    calendar.setHeaderTextFormat(header)
    date_edit.setMinimumDate(QDate.currentDate())
    calendar.setMinimumWidth(300)


def _text(text, name="PickerSubtitle", wrap=True):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


class _Card(ScrimDialog):
    """Header (icon, title, subtitle, ×) + body + «Готово»."""

    CARD_WIDTH = 540
    CARD_HEIGHT = None

    def __init__(self, mark, title, subtitle, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.root = QVBoxLayout(self.card)
        self.root.setContentsMargins(24, 20, 24, 20)
        self.root.setSpacing(16)
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(_icon_box(mark, box=44, size=22, object_name="PickerMark"), 0, Qt.AlignmentFlag.AlignTop)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.setAlignment(Qt.AlignmentFlag.AlignTop)
        heading.addWidget(_text(title, "PickerTitle"), 0, Qt.AlignmentFlag.AlignTop)
        heading.addWidget(_text(subtitle), 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(heading, 1)
        header.addWidget(_close_button(self.reject), 0, Qt.AlignmentFlag.AlignTop)
        self.root.addLayout(header)
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        self.root.addLayout(self.body)
        self.root.addStretch(1)  # never between the title and its explanation
        footer = QHBoxLayout()
        footer.addStretch()
        self.done_button = QPushButton("Готово")
        self.done_button.setObjectName("Primary")
        self.done_button.setMinimumWidth(150)
        self.done_button.setAutoDefault(False)
        self.done_button.clicked.connect(self._finish)
        footer.addWidget(self.done_button)
        self.root.addLayout(footer)

    def _finish(self):
        self.accept()

    def showEvent(self, event):
        translate_widgets(self, get_ui_language())
        super().showEvent(event)


# ---------------------------------------------------------------- hotkey

class HotkeyDialog(_Card):
    """Press the shortcut; it is checked with the same rules as the saved command."""

    def __init__(self, current="", parent=None):
        super().__init__("keyboard", "Горячая клавиша",
                         "Нажмите нужное сочетание — оно запустит команду из любой программы.", parent)
        self.value = current
        self.box = QLabel(pretty_hotkey(current) if current else tr("Нажмите сочетание клавиш…"))
        self.box.setObjectName("HotkeyBox")
        self.box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.box.setMinimumHeight(86)
        self.box.setProperty("i18n_skip", True)
        self.body.addWidget(self.box)
        self.error = _text("", "ActionWarning")
        self.error.hide()
        self.body.addWidget(self.error)
        self.done_button.setEnabled(bool(current))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and not event.modifiers():
            self.reject()
            return
        if event.key() in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
            self.box.setText(pretty_hotkey(_modifier_text(event.modifiers())) + " + …")
            return
        from luxai.command_triggers import normalize_hotkey
        sequence = QKeySequence(event.keyCombination()).toString(QKeySequence.SequenceFormat.PortableText)
        try:
            self.value = normalize_hotkey(sequence)
        except ValueError as exc:
            self.error.setText(tr(str(exc)))
            self.error.show()
            self.box.setText(pretty_hotkey(sequence.casefold()))
            self.done_button.setEnabled(False)
            return
        self.error.hide()
        self.box.setText(pretty_hotkey(self.value))
        self.done_button.setEnabled(True)


def _modifier_text(modifiers) -> str:
    names = [name for flag, name in ((Qt.KeyboardModifier.ControlModifier, "ctrl"), (Qt.KeyboardModifier.AltModifier, "alt"),
                                     (Qt.KeyboardModifier.ShiftModifier, "shift"), (Qt.KeyboardModifier.MetaModifier, "win"))
             if modifiers & flag]
    return "+".join(names)


def pretty_hotkey(value: str) -> str:
    """ctrl+alt+a → «Ctrl + Alt + A»."""
    names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win", "meta": "Win"}
    return " + ".join(names.get(part, part.upper()) for part in str(value).split("+") if part)


# ---------------------------------------------------------------- schedule

SCHEDULE_TABS = (("once", "Один раз"), ("daily", "Каждый день"), ("workdays", "По будням"),
                 ("weekly", "По дням"), ("interval", "Каждые N минут"))


def schedule_tab(schedule: dict) -> str:
    if schedule.get("mode") == "weekly" and sorted(schedule.get("weekdays", [])) == WORKDAYS:
        return "workdays"
    return schedule.get("mode", "daily")


def next_run(schedule: dict, now: datetime | None = None) -> datetime | None:
    """The next moment the schedule fires after ``now`` (None for a date in the past)."""
    now = now or datetime.now()
    mode = schedule.get("mode")
    if mode == "interval":
        step = int(schedule["minutes"])
        moment = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        for _ in range(1441):
            if (moment.hour * 60 + moment.minute) % step == 0:
                return moment
            moment += timedelta(minutes=1)
        return None
    hours, minutes = map(int, schedule["time"].split(":"))
    for offset in range(0, 8 if mode != "once" else 1):
        day = (now + timedelta(days=offset)).date() if mode != "once" else datetime.fromisoformat(schedule["date"]).date()
        moment = datetime(day.year, day.month, day.day, hours, minutes)
        if moment <= now:
            continue
        if mode == "weekly" and day.weekday() not in schedule.get("weekdays", []):
            continue
        return moment
    return None


def describe_next(moment: datetime | None, now: datetime | None = None) -> str:
    if moment is None:
        return tr("Это время уже прошло")
    now = now or datetime.now()
    days = (moment.date() - now.date()).days
    clock = moment.strftime("%H:%M")
    if days == 0:
        return tr("Ближайший запуск: сегодня в {time}").format(time=clock)
    if days == 1:
        return tr("Ближайший запуск: завтра в {time}").format(time=clock)
    return tr("Ближайший запуск: {date} в {time}").format(date=moment.strftime("%d.%m"), time=clock)


def describe_schedule(schedule: dict) -> str:
    """Text of the «Запуск» pill, e.g. «каждый день в 09:00»."""
    tab = schedule_tab(schedule)
    if tab == "interval":
        return tr("каждые {minutes} мин").format(minutes=schedule["minutes"])
    clock = schedule.get("time", "")
    if tab == "once":
        day = schedule.get("date", "")
        return tr("{date} в {time}").format(date=day[8:10] + "." + day[5:7], time=clock)
    if tab == "daily":
        return tr("каждый день в {time}").format(time=clock)
    if tab == "workdays":
        return tr("по будням в {time}").format(time=clock)
    days = ", ".join(tr(WEEKDAYS[day]).casefold() for day in schedule.get("weekdays", []))
    return f"{days} {tr('в')} {clock}"


class ScheduleDialog(_Card):
    CARD_WIDTH = 640

    def __init__(self, schedule=None, parent=None):
        super().__init__("clock", "Запуск по расписанию",
                         "Команда запустится сама в нужное время, пока Jarvis работает.", parent)
        schedule = dict(schedule or {"mode": "daily", "time": "09:00"})
        tabs = QFrame()
        tabs.setObjectName("SegmentBar")
        row = QHBoxLayout(tabs)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(4)
        self.tabs = QButtonGroup(self)
        self.tab_buttons = {}
        for key, title in SCHEDULE_TABS:
            button = QPushButton(title)
            button.setObjectName("SegmentButton")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            bold = button.font()
            bold.setBold(True)
            from PySide6.QtGui import QFontMetrics
            button.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(tr(title)) + 26)
            self.tabs.addButton(button)
            self.tab_buttons[key] = button
            row.addWidget(button)
        self.body.addWidget(tabs)

        self.fields = QWidget()
        self.fields.setObjectName("PickerBody")
        fields = QVBoxLayout(self.fields)
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setSpacing(8)
        self.date_label = _text("Дата", "FieldLabel")
        saved = QDate.fromString(str(schedule.get("date", "")), Qt.DateFormat.ISODate)
        if not saved.isValid():  # today, or tomorrow when the chosen time has already passed today
            hours, _, minutes = str(schedule.get("time", "09:00")).partition(":")
            passed = (datetime.now().hour, datetime.now().minute) >= (int(hours or 9), int(minutes or 0))
            saved = QDate.currentDate().addDays(1 if passed else 0)
        self.date = QDateEdit(saved)
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd.MM.yyyy")
        style_calendar(self.date)
        self.days_label = _text("Дни", "FieldLabel")
        self.days_box = QWidget()
        self.days_box.setObjectName("PickerBody")
        days = QHBoxLayout(self.days_box)
        days.setContentsMargins(0, 0, 0, 0)
        days.setSpacing(6)
        chosen = schedule.get("weekdays", WORKDAYS)
        self.day_buttons = []
        for index, name in enumerate(WEEKDAYS):
            button = QPushButton(name)
            button.setObjectName("DayButton")
            button.setCheckable(True)
            button.setChecked(index in chosen)
            button.setAutoDefault(False)
            button.setFixedWidth(46)
            button.toggled.connect(self._update)
            self.day_buttons.append(button)
            days.addWidget(button)
        days.addStretch()
        self.time_label = _text("Время", "FieldLabel")
        self.time = QTimeEdit(QTime.fromString(schedule.get("time", "09:00"), "HH:mm"))
        self.time.setDisplayFormat("HH:mm")
        self.time.setFixedWidth(120)
        self.minutes_label = _text("Каждые", "FieldLabel")
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 1440)
        self.minutes.setValue(int(schedule.get("minutes", 15)))
        self.minutes.setSuffix(" мин")
        self.minutes.setFixedWidth(140)
        for widget in (self.date_label, self.date, self.days_label, self.days_box, self.time_label, self.time,
                       self.minutes_label, self.minutes):
            fields.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft)
        self.date.setFixedWidth(160)
        self.body.addWidget(self.fields)

        info = QFrame()
        info.setObjectName("InfoBox")
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(14, 12, 14, 12)
        info_layout.setSpacing(4)
        self.next_label = _text("", "InfoTitle")
        self.next_label.setProperty("i18n_skip", True)
        info_layout.addWidget(self.next_label)
        info_layout.addWidget(_text("Если в это время Jarvis выключен, пропущенный запуск не выполняется — "
                                    "Jarvis только скажет о нём при следующем запуске."))
        self.body.addWidget(info)

        self.tab_buttons[schedule_tab(schedule)].setChecked(True)
        self.tabs.buttonToggled.connect(self._update)
        for widget in (self.date, self.time, self.minutes):
            signal = getattr(widget, "dateChanged", None) or getattr(widget, "timeChanged", None) \
                or widget.valueChanged
            signal.connect(self._update)
        self._update()

    def tab(self) -> str:
        return next(key for key, button in self.tab_buttons.items() if button.isChecked())

    def value(self) -> dict:
        tab = self.tab()
        if tab == "interval":
            return {"mode": "interval", "minutes": self.minutes.value()}
        result = {"mode": {"workdays": "weekly"}.get(tab, tab), "time": self.time.time().toString("HH:mm")}
        if tab == "once":
            result["date"] = self.date.date().toString(Qt.DateFormat.ISODate)
        elif tab == "workdays":
            result["weekdays"] = list(WORKDAYS)
        elif tab == "weekly":
            result["weekdays"] = [index for index, button in enumerate(self.day_buttons) if button.isChecked()]
        return result

    def _update(self, *_):
        tab = self.tab()
        for widgets, visible in (((self.date_label, self.date), tab == "once"),
                                 ((self.days_label, self.days_box), tab == "weekly"),
                                 ((self.time_label, self.time), tab != "interval"),
                                 ((self.minutes_label, self.minutes), tab == "interval")):
            for widget in widgets:
                widget.setVisible(visible)
        value = self.value()
        valid = tab != "weekly" or bool(value["weekdays"])
        upcoming = next_run(value) if valid else None
        self.done_button.setEnabled(valid and upcoming is not None)  # a «once» in the past would never run
        self.next_label.setText(describe_next(upcoming) if valid else tr("Выберите хотя бы один день недели."))
        if self.isVisible():
            self._fit()


# ---------------------------------------------------------------- events

EVENT_HELP = {
    "app_started": "Команда выполнится, когда выбранная программа откроется. Программы, которые уже работали, не считаются.",
    "app_closed": "Команда выполнится, когда выбранная программа закроется.",
    "audio_connected": "Например, вы подключили наушники или колонки.",
    "audio_disconnected": "Например, вы отключили наушники или колонки.",
    "audio_changed": "Windows переключил звук на другое устройство.",
    "headphones_connected": "Подключены наушники или гарнитура (по названию устройства).",
    "power_connected": "Ноутбук подключили к зарядке.",
    "power_disconnected": "Ноутбук отключили от зарядки.",
    "battery_low": "Заряд батареи опустился ниже порога.",
    "user_idle": "Клавиатурой и мышью никто не пользуется заданное время.",
    "user_returned": "Кто-то снова взялся за клавиатуру или мышь после перерыва.",
    "pc_locked": "Экран Windows заблокирован (Win+L или сам).",
    "pc_unlocked": "Вы снова вошли в Windows после блокировки.",
    "internet_lost": "Windows сообщает, что подключения к интернету нет.",
    "internet_back": "Подключение к интернету снова появилось.",
    "wifi_connected": "Компьютер подключился к сети Wi-Fi.",
    "wifi_disconnected": "Компьютер отключился от сети Wi-Fi.",
    "jarvis_started": "Один раз при каждом запуске Jarvis.",
}
EVENT_ICONS = {
    "app_started": "play", "app_closed": "square-stop", "audio_connected": "headphones",
    "audio_disconnected": "volume-x", "audio_changed": "audio-lines", "headphones_connected": "headphones",
    "power_connected": "zap", "power_disconnected": "power", "battery_low": "circle-alert",
    "user_idle": "hourglass", "user_returned": "user-round", "pc_locked": "lock-keyhole",
    "pc_unlocked": "lock-keyhole", "internet_lost": "cloud-off", "internet_back": "globe",
    "wifi_connected": "wifi", "wifi_disconnected": "wifi", "jarvis_started": "sparkles",
}
EVENT_ROLE = 0x0100 + 7


def program_windows_list() -> list[tuple[str, str]]:
    """(program, window title) of the open program windows, front first, one row per program."""
    if sys.platform != "win32":
        return []
    from luxai.command_events import program_key
    from luxai.window_tools import process_path, program_windows, window_pid, window_title
    seen, rows = set(), []
    for hwnd in program_windows():
        path = process_path(window_pid(hwnd))
        name = program_key(path.rsplit("\\", 1)[-1]) if path else ""
        if name and name not in seen:
            seen.add(name)
            rows.append((name, window_title(hwnd)))
    return rows


class EventDialog(_Card):
    CARD_WIDTH = 720

    def __init__(self, event=None, parent=None):
        super().__init__("zap", "Запуск по событию",
                         "Команда выполнится сама, когда это случится на компьютере. Работает, пока запущен Jarvis.",
                         parent)
        from luxai.command_events import EVENTS, has_battery
        event = dict(event or {"type": "app_started"})
        columns = QHBoxLayout()
        columns.setSpacing(16)
        self.events = QListWidget()
        self.events.setObjectName("EventList")
        self.events.setFixedWidth(270)
        self.events.setMinimumHeight(330)
        self.events.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.events.setWordWrap(True)
        battery = has_battery()
        group = None
        for kind, (section, title, _need) in EVENTS.items():
            if kind == "headphones_connected" and event.get("type") != kind:
                continue  # the older one; «Подключили устройство звука» covers it
            if section != group:
                group = section
                header = QListWidgetItem(tr(section).upper())
                header.setFlags(Qt.ItemFlag.NoItemFlags)
                header.setData(EVENT_ROLE, "")
                self.events.addItem(header)
            item = QListWidgetItem(tr(title))
            item.setData(EVENT_ROLE, kind)
            item.setData(0x0100 + 60, EVENT_ICONS.get(kind, "zap"))
            item.setData(0x0100 + 61, "default")
            from luxai.icons import icon
            item.setIcon(icon(EVENT_ICONS.get(kind, "zap"), size=16))
            if section == "Питание" and not battery:  # a desktop PC: shown, but cannot be chosen
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                item.setText(tr(title) + "\n" + tr("На этом компьютере нет батареи"))
            self.events.addItem(item)
        columns.addWidget(self.events)

        right = QVBoxLayout()
        right.setSpacing(8)
        self.event_title = _text("", "InfoTitle")
        self.event_title.setProperty("i18n_skip", True)
        self.event_help = _text("")
        self.event_help.setProperty("i18n_skip", True)
        right.addWidget(self.event_title)
        right.addWidget(self.event_help)
        self.options = QStackedWidget()
        self.options.setObjectName("PickerBody")
        self.options.addWidget(self._program_page(event))
        self.options.addWidget(self._number_page("Без ввода не меньше", 1, 720, event.get("minutes", 5), " мин"))
        self.options.addWidget(self._number_page("Порог заряда", 1, 99, event.get("percent", 20), " %"))
        empty = QWidget()
        empty.setObjectName("PickerBody")
        self.options.addWidget(empty)
        right.addWidget(self.options, 1)
        cooldown = QHBoxLayout()
        cooldown.addWidget(_text("Не чаще, чем раз в", "FieldLabel", wrap=False))
        self.cooldown = QSpinBox()
        self.cooldown.setRange(0, 86400)
        self.cooldown.setValue(int(event.get("cooldown", 20)))
        self.cooldown.setFixedWidth(90)
        self.cooldown.setToolTip(tr("Если событие повторится раньше, команда не запустится ещё раз."))
        cooldown.addWidget(self.cooldown)
        cooldown.addWidget(_text("сек.", "FieldLabel", wrap=False))
        cooldown.addStretch()
        right.addLayout(cooldown)
        columns.addLayout(right, 1)
        self.body.addLayout(columns)

        for row in range(self.events.count()):
            item = self.events.item(row)
            if item.data(EVENT_ROLE) == event.get("type") and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                self.events.setCurrentRow(row)
                break
        self.events.currentRowChanged.connect(self._update)
        if self.events.currentRow() < 0:
            self.events.setCurrentRow(1)
        self._update()

    def _program_page(self, event):
        page = QWidget()
        page.setObjectName("PickerBody")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(_text("Программа", "FieldLabel"))
        self.program = QLineEdit(str(event.get("app", "")))
        self.program.setPlaceholderText("Название программы или процесса, например chrome")
        self.program.textChanged.connect(self._filter_programs)
        layout.addWidget(self.program)
        self.programs = QListWidget()
        self.programs.setObjectName("ProgramList")
        self.programs.setMinimumHeight(170)
        self.programs.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for name, title in program_windows_list():
            item = QListWidgetItem()
            item.setData(EVENT_ROLE, name)
            item.setData(EVENT_ROLE + 1, f"{name} {title}".casefold())
            row = QWidget()
            row.setObjectName("PickerBody")
            line = QHBoxLayout(row)
            line.setContentsMargins(8, 4, 8, 4)
            words = QVBoxLayout()
            words.setSpacing(0)
            program = QLabel(name)
            program.setObjectName("ProgramName")
            caption = QLabel(caption_text := title[:120])
            caption.setObjectName("PickerSubtitle")
            caption.setToolTip(caption_text)
            caption.setText(caption.fontMetrics().elidedText(caption_text, Qt.TextElideMode.ElideRight, 250))
            for label in (program, caption):
                label.setProperty("i18n_skip", True)
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                words.addWidget(label)
            line.addLayout(words, 1)
            state = QLabel(tr("запущена"))
            state.setObjectName("PickerSubtitle")
            state.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            line.addWidget(state)
            item.setSizeHint(row.sizeHint().grownBy(QMargins(0, 2, 0, 2)))
            self.programs.addItem(item)
            self.programs.setItemWidget(item, row)
        self.programs.itemClicked.connect(lambda item: self.program.setText(item.data(EVENT_ROLE)))
        layout.addWidget(self.programs, 1)
        return page

    def _number_page(self, label, low, high, value, suffix):
        page = QWidget()
        page.setObjectName("PickerBody")
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.addWidget(_text(label, "FieldLabel", wrap=False))
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(int(value))
        spin.setSuffix(suffix)
        spin.setFixedWidth(110)
        layout.addWidget(spin)
        layout.addStretch()
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        page.spin = spin
        return page

    def _filter_programs(self, text):
        wanted = text.strip().casefold()
        for row in range(self.programs.count()):
            item = self.programs.item(row)
            item.setHidden(bool(wanted) and wanted not in str(item.data(EVENT_ROLE + 1) or ""))
        self._update_done()

    def kind(self) -> str:
        item = self.events.currentItem()
        return item.data(EVENT_ROLE) if item is not None else ""

    def _update(self, *_):
        from luxai.command_events import EVENTS
        kind = self.kind()
        if kind not in EVENTS:
            return
        self.event_title.setText(tr(EVENTS[kind][1]))
        self.event_help.setText(tr(EVENT_HELP.get(kind, "")))
        page = {"app_started": 0, "app_closed": 0, "user_idle": 1, "user_returned": 1, "battery_low": 2}.get(kind, 3)
        self.options.setCurrentIndex(page)
        self._update_done()

    def _update_done(self):
        needs_program = self.kind() in ("app_started", "app_closed")
        self.done_button.setEnabled(bool(self.kind()) and (not needs_program or bool(self.program.text().strip())))

    def value(self) -> dict:
        from luxai.command_events import program_key, validate_event
        kind = self.kind()
        result = {"type": kind, "cooldown": self.cooldown.value()}
        if kind in ("app_started", "app_closed"):
            result["app"] = program_key(self.program.text())
        elif kind in ("user_idle", "user_returned"):
            result["minutes"] = self.options.widget(1).spin.value()
        elif kind == "battery_low":
            result["percent"] = self.options.widget(2).spin.value()
        return validate_event(result)

    def _finish(self):
        try:
            self.value()
        except ValueError as exc:
            self.event_help.setText(tr(str(exc)))
            return
        self.accept()


# ---------------------------------------------------------------- pick a point on the screen

class PointPicker(QWidget):
    """A dim layer over one screen: the next click anywhere gives its point; Esc cancels.

    The point is read from Windows (GetCursorPos), in the same physical pixels the mouse actions use."""
    picked = Signal(int, int)
    cancelled = Signal()
    DIM = QColor(0, 0, 0, 70)

    def __init__(self, screen, hint):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())
        self.hint = hint

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.DIM)
        painter.setPen(QColor("#ffffff"))
        font = painter.font()
        font.setPointSize(13)
        painter.setFont(font)
        painter.drawText(self.rect().adjusted(0, 40, 0, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                         self.hint)

    def mousePressEvent(self, event):
        x, y = cursor_position(event.globalPosition().toPoint())
        self.picked.emit(x, y)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()


def cursor_position(fallback: QPoint) -> tuple[int, int]:
    if sys.platform == "win32":
        from ctypes import wintypes
        point = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
            return int(point.x), int(point.y)
    return fallback.x(), fallback.y()


def pick_point(callback, hint=None, on_cancel=None):
    """Cover every screen; ``callback(x, y)`` gets the clicked point; Esc calls ``on_cancel()``."""
    hint = hint or tr("Щёлкните в нужном месте экрана · Esc — отмена")
    layers = []

    def close_all():
        for layer in layers:
            layer.close()
        layers.clear()

    def chosen(x, y):
        close_all()
        callback(x, y)

    for screen in QGuiApplication.screens():
        layer = PointPicker(screen, hint)
        layer.picked.connect(chosen)
        layer.cancelled.connect(lambda: (close_all(), on_cancel() if on_cancel else None))
        layers.append(layer)
        layer.show()
        layer.raise_()
        layer.activateWindow()
    return layers
