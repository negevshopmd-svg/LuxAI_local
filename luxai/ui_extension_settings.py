"""In-page plugin settings (Luxify-style), shown inside the Extensions page.

Layout: section cards on the left (basic on/off first, then the plugin's
sections, then actions or a live "Проверка" area), and a right panel with
"How it works", section navigation, "Reset all" and "Save". Edits stay a
draft until Save; the page emits ``saved`` with (enabled, settings).
"""
from __future__ import annotations

from luxai.ui_choices import ChoiceBox
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QLayout, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)
from luxai.ui_dialogs import MessageBox as QMessageBox  # noqa: E402,F811  0.4.5n: Jarvis cards, not Windows dialogs

from luxai.extensions_catalog import (
    BASIC_ACTION_ROWS, BASIC_ACTIONS, BASIC_KEYS, NAV_TITLES, ROW_GROUPS, SECTION_NOTES, BASIC_LAST, BASIC_NOTE, BASIC_TEXT, HIDDEN_SETTINGS, VOICE_HELP, ENABLED_IF, SEGMENTED, L, Plugin, how_it_works, sections_for, text, ui, validate_value,
)
from luxai.icons import set_button_icon, set_label_icon
from luxai.ui_home import ToggleSwitch

W = {
    "basic": L("Основные", "Basic", "De bază"),
    "basic_sub": L("Включение и как это работает.", "Turning it on and how it works.", "Pornire și cum funcționează."),
    "how": L("Как это работает", "How it works", "Cum funcționează"),
    "reset_all": L("Сбросить всё", "Reset all", "Resetează tot"),
    "assign": L("Назначить", "Assign", "Atribuie"),
    "press_keys": L("Нажмите сочетание клавиш…  Esc — отмена, Backspace — очистить.",
                    "Press a key combination…  Esc — cancel, Backspace — clear.",
                    "Apasă combinația…  Esc — anulare, Backspace — golește."),
    "actions": L("Действия", "Actions", "Acțiuni"),
    "actions_sub": L("Запустить модуль вручную.", "Run the module manually.", "Rulează modulul manual."),
    "check": L("Проверка", "Check", "Verificare"),
    "check_sub": L("Попробуйте диктовку здесь, не выходя из настроек.", "Try dictation here without leaving settings.",
                   "Încearcă dictarea aici, fără să ieși din setări."),
    "check_row": L("Проверить диктовку", "Test dictation", "Testează dictarea"),
    "check_off": L("Диктовка выключена. Включите её и нажмите «Сохранить» — тогда проверка заработает.",
                   "Dictation is off. Turn it on and press Save — then the test works.",
                   "Dictarea e oprită. Pornește-o și apasă Salvează — apoi testul funcționează."),
    "check_on": L("Щёлкните в поле, нажмите клавишу диктовки и скажите фразу.",
                  "Click the field, press the dictation key and say a phrase.",
                  "Fă clic în câmp, apasă tasta de dictare și spune o frază."),
    "check_placeholder": L("Щёлкните сюда, нажмите клавишу диктовки и скажите фразу",
                           "Click here, press the dictation key and say a phrase",
                           "Fă clic aici, apasă tasta de dictare și spune o frază"),
    "clear": L("Очистить", "Clear", "Golește"),
    "last": L("Последняя диктовка", "Last dictation", "Ultima dictare"),
    "last_hint": L("Хранится только пока программа запущена, на диск не пишется.",
                   "Kept only while the app runs; never written to disk.",
                   "Se păstrează doar cât rulează aplicația; nu se scrie pe disc."),
    "copy": L("Копировать", "Copy", "Copiază"),
    "nothing": L("Пока ничего не продиктовано.", "Nothing dictated yet.", "Nimic dictat încă."),
    "enabled": L("Включена.", "On.", "Activată."),
    "disabled": L("Выключена.", "Off.", "Dezactivată."),
    "soon": L("В разработке.", "In development.", "În dezvoltare."),
    "secret_saved": L("•••••••• сохранён — введите новый, чтобы заменить", "•••••••• saved — type a new one to replace",
                       "•••••••• salvat — scrie unul nou ca să-l înlocuiești"),
    "secret_empty": L("Вставьте токен", "Paste the token", "Lipește tokenul"),
    "pc_connected": L("Подключено", "Connected", "Conectat"),
    "pc_checked": L("Токен рабочий", "Token works", "Tokenul funcționează"),
    "pc_connecting": L("Подключаюсь…", "Connecting…", "Mă conectez…"),
    "pc_checking": L("Проверяю…", "Checking…", "Verific…"),
    "pc_retrying": L("Нет связи, повторяю…", "No connection, retrying…", "Fără conexiune, reîncerc…"),
    "pc_error": L("Ошибка", "Error", "Eroare"),
    "pc_stopped": L("Остановлен", "Stopped", "Oprit"),
    "pc_bot": L("Бот: {name} (@{username})", "Bot: {name} (@{username})", "Bot: {name} (@{username})"),
    "pc_main_menu": L("Главное меню", "Main menu", "Meniul principal"),
    "pc_refresh": L("Обновить", "Refresh", "Reîmprospătează"),
    "active": L("Активные", "Active", "Active"),
    "active_sub": L("Таймеры и будильники, которые сейчас идут.", "Timers and alarms that are running now.",
                    "Cronometrele și alarmele care rulează acum."),
    "no_timers": L("Сейчас ничего не запущено.", "Nothing is running right now.", "Nimic nu rulează acum."),
    "add_timer": L("Таймер", "Timer", "Cronometru"),
    "add_timer_hint": L("Запустить на столько минут.", "Start for this many minutes.", "Pornește pentru atâtea minute."),
    "start": L("Запустить", "Start", "Pornește"),
    "add_alarm": L("Будильник", "Alarm", "Alarmă"),
    "add_alarm_hint": L("Ближайшее такое время: сегодня или завтра.", "The next such time: today or tomorrow.",
                        "Următoarea astfel de oră: azi sau mâine."),
    "set": L("Поставить", "Set", "Setează"),
    "timers_off": L("Включите модуль и сохраните — тогда таймеры заработают.",
                    "Turn the module on and save — then timers work.",
                    "Pornește modulul și salvează — apoi cronometrele funcționează."),
    "video_card": L("Компонент для видео", "Video component", "Componenta video"),
    "video_sub": L("FFmpeg: звук, видео, GIF и WebP.", "FFmpeg: audio, video, GIF and WebP.", "FFmpeg: sunet, video, GIF și WebP."),
    "video_ready": L("Встроен ({version}) — ничего скачивать не нужно.", "Built in ({version}) — nothing to download.",
                     "Inclus ({version}) — nu trebuie descărcat nimic."),
    "video_missing": L("Не найден. Запустите Update.bat — он восстановит компонент.", "Not found. Run Update.bat to restore it.",
                       "Nu a fost găsit. Rulează Update.bat ca să-l restaurezi."),
    "apps": L("Программы", "Apps", "Aplicații"),
    "apps_sub": L("Чьи уведомления читать. Список пополняется сам, когда программа присылает уведомление.",
                  "Whose notifications to read. The list grows by itself when an app sends a notification.",
                  "Ale cui notificări le citesc. Lista se completează singură când o aplicație trimite o notificare."),
    "apps_empty": L("Пока ни одна программа не присылала уведомлений. Включите плагин — список пополнится сам. "
                    "По умолчанию читаются все программы, кроме системных — лишние можно выключить.",
                    "No app has sent a notification yet. Turn the plugin on — the list fills by itself. "
                    "Every app except system ones is read by default — switch off what you don't need.",
                    "Nicio aplicație n-a trimis încă notificări. Pornește pluginul — lista se completează singură. "
                    "Implicit se citesc toate aplicațiile, în afară de cele de sistem — oprește ce nu-ți trebuie."),
    "apps_refresh": L("Обновить список", "Refresh the list", "Reîmprospătează lista"),
    "example": L("Пример", "Example", "Exemplu"),
    "today": L("Сегодня", "Today", "Azi"),
    "pick_color": L("Выбрать цвет", "Pick a colour", "Alege culoarea"),
    "avatar_idle": L("Ждёт", "Waiting", "Așteaptă"),
    "avatar_listening": L("Слушает", "Listening", "Ascultă"),
    "avatar_speak": L("Говорит", "Speaking", "Vorbește"),
    "avatar_exec": L("Выполняет команду", "Running a command", "Execută o comandă"),
    "avatar_position": L("Положение на экране", "Position on screen", "Poziția pe ecran"),
    "avatar_preset": L("Щёлкните точку — аватар встанет туда.", "Click a dot — the avatar moves there.",
                       "Apasă un punct — avatarul se mută acolo."),
    "avatar_custom": L("Своё место — перетащено мышью.", "Own place — dragged with the mouse.", "Loc propriu — tras cu mouse-ul."),
    "avatar_monitor_title": L("Монитор", "Monitor", "Monitor"),
    "avatar_monitor": L("Монитор {n} — {w}×{h}", "Monitor {n} — {w}×{h}", "Monitor {n} — {w}×{h}"),
    "avatar_primary": L("(основной)", "(primary)", "(principal)"),
    "captions_show": L("Показать субтитры", "Show captions", "Arată subtitrările"),
    "browser_extension": L("Установить…", "Install…", "Instalează…"),
    "browser_extension_title": L("Расширение для Chrome", "Chrome extension", "Extensia pentru Chrome"),
    "browser_extension_hint": L("Один раз: откроется папка и страница расширений Chrome.",
                                "Once: opens the folder and Chrome's extensions page.",
                                "O singură dată: se deschid dosarul și pagina de extensii Chrome."),
    "captions_hide": L("Скрыть субтитры", "Hide captions", "Ascunde subtitrările"),
    "captions_live": L("Субтитры на экране.", "Captions are on screen.", "Subtitrările sunt pe ecran."),
    "captions_off": L("Плагин выключен. «Показать субтитры» включит его.", "The plugin is off. “Show captions” turns it on.",
                      "Pluginul e oprit. „Arată subtitrările” îl pornește."),
    "source_hint": L("Весь звук компьютера (кроме голоса самого Jarvis) или звук одной программы — например, только браузера.",
                     "All PC sound (except Jarvis's own voice) or the sound of one program — e.g. only the browser.",
                     "Tot sunetul PC-ului (fără vocea lui Jarvis) sau sunetul unui singur program — de ex. doar browserul."),
    "source_all": L("Весь звук компьютера", "All PC sound", "Tot sunetul PC-ului"),
    "source_app": L("Только программа: {app}", "Only the program: {app}", "Doar programul: {app}"),
    "source_refresh": L("Обновить список программ со звуком", "Refresh the list of programs with sound",
                        "Reîmprospătează lista programelor cu sunet"),
    "tr_off": L("Перевод выключен: субтитры на языке оригинала.", "Translation is off: captions in the original language.",
                "Traducerea e oprită: subtitrări în limba originală."),
    "tr_on": L("Переводит офлайн-переводчик на этом ПК — ≈0,5 с на фразу, без интернета.",
               "The offline translator on this PC — ≈0.5 s a phrase, no internet.",
               "Traduce traducătorul offline de pe acest PC — ≈0,5 s pe frază, fără internet."),
    "tr_missing": L("Переводчик скачивается (≈640 МБ, один раз). Пока он не готов, показывается оригинал.",
                    "The translator is downloading (≈640 MB, once). Until it is ready, the original is shown.",
                    "Traducătorul se descarcă (≈640 MB, o singură dată). Până e gata, se arată originalul."),
    "position": L("Положение", "Position", "Poziție"),
    "position_hint": L("Плашку можно перетащить за ручку слева — место запомнится.",
                       "Drag the bar by the handle on the left — the place is remembered.",
                       "Trage banda de mânerul din stânga — locul se ține minte."),
    "position_reset": L("Вернуть вниз по центру", "Back to bottom centre", "Înapoi jos la centru"),
    "tags_placeholder": L("Программа, например KeePassXC", "Program, e.g. KeePassXC", "Program, de ex. KeePassXC"),
    "tags_add": L("Добавить", "Add", "Adaugă"),
    "clip_now": L("Сейчас в истории", "In the history now", "Acum în istoric"),
    "clip_empty": L("История пуста.", "The history is empty.", "Istoricul e gol."),
    "clip_count": L("Записей: {total}, закреплено: {pinned}.", "Items: {total}, pinned: {pinned}.",
                    "Elemente: {total}, fixate: {pinned}."),
    "clip_clear": L("Очистить историю", "Clear history", "Golește istoricul"),
    "clip_wipe": L("Удалить всё", "Delete all", "Șterge tot"),
    "clip_wipe_ask": L("Удалить всю историю, вместе с закреплёнными записями? Это нельзя отменить.",
                       "Delete the whole history, pinned items included? This cannot be undone.",
                       "Ștergi tot istoricul, inclusiv elementele fixate? Nu se poate anula."),
    "ai_ready": L("«Перевести» работает на этом ПК, без интернета. «Исправить ошибки» и «Кратко» — через облачный ИИ Jarvis "
                  "({provider}); текст уходит туда только когда вы выбрали действие.",
                  "“Translate” runs on this PC, offline. “Fix mistakes” and “Shorten” use Jarvis's cloud AI ({provider}); "
                  "text goes there only when you pick the action.",
                  "„Tradu” merge pe acest PC, fără internet. „Corectează” și „Pe scurt” folosesc AI-ul cloud al lui Jarvis "
                  "({provider}); textul ajunge acolo doar când alegi acțiunea."),
    "ai_missing": L("«Перевести» работает на этом ПК, без интернета. Для «Исправить ошибки» и «Кратко» добавьте API-ключ "
                    "в настройках Jarvis.",
                    "“Translate” runs on this PC, offline. For “Fix mistakes” and “Shorten”, add an API key in Jarvis settings.",
                    "„Tradu” merge pe acest PC, fără internet. Pentru „Corectează” și „Pe scurt”, adaugă o cheie API în setările Jarvis."),
    "today_sub": L("Только за сегодня — истории на месяцы нет.", "Today only — no history kept for months.",
                   "Doar pentru azi — nu se păstrează istoric pe luni."),
    "today_stats": L("Перерывов сделано: {done} · пропущено: {skipped}", "Breaks done: {done} · skipped: {skipped}",
                     "Pauze făcute: {done} · sărite: {skipped}"),
    "today_hint": L("Время считается, пока плагин включён.", "Time is counted while the plugin is on.",
                    "Timpul se numără cât timp pluginul e pornit."),
    "saving": L("Сохраняю…", "Saving…", "Salvez…"),
    "saved_auto": L("✓ Сохраняется автоматически", "✓ Saved automatically", "✓ Se salvează automat"),
    "not_saved": L("Не сохранено — исправьте значение выше.", "Not saved — fix the value above.",
                   "Nesalvat — corectează valoarea de mai sus."),
    "unsaved": L("Есть несохранённые изменения.", "There are unsaved changes.", "Există modificări nesalvate."),
    "write_failed": L("Не сохранено — не удалось записать config.json. Прежние значения возвращены.",
                      "Not saved — config.json could not be written. The previous values are back.",
                      "Nesalvat — config.json nu a putut fi scris. Valorile anterioare au revenit."),
    "timer_save_failed": L("Не удалось сохранить таймеры на диск.", "Could not save the timers to disk.",
                           "Cronometrele nu au putut fi salvate pe disc."),
    "pet_preview": L("Предпросмотр", "Preview", "Previzualizare"),
    "pet_show": L("Показать", "Show", "Arată"),
    "pet_on_screen": L("На экране: проиграть у настоящего питомца", "On screen: play it on the real pet",
                       "Pe ecran: joac-o la animăluțul adevărat"),
    "pet_on_screen_off": L("Включите питомца — тогда анимацию можно показать на экране.",
                           "Turn the pet on — then the animation can be played on the screen.",
                           "Pornește animăluțul — apoi animația se poate juca pe ecran."),
    "pet_color": L("Основной цвет", "Main colour", "Culoarea principală"),
}


def w(key, language):
    return text(W[key], language)


class KeyCaptureDialog(QDialog):
    """Read one shortcut from a key press (Qt events, no global hooks)."""

    def __init__(self, language, parent=None):
        super().__init__(parent)
        self.result_value = None
        self.setWindowTitle(w("assign", language))
        self.setProperty("i18n_skip", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        label = QLabel(w("press_keys", language))
        label.setWordWrap(True)
        layout.addWidget(label)
        self.preview = QLabel("…")
        self.preview.setObjectName("ExtKeyChip")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.preview)
        self.resize(360, 130)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.reject()
            return
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.result_value = ""
            self.accept()
            return
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
            return
        modifiers = event.modifiers()
        parts = []
        for flag, name in ((Qt.KeyboardModifier.ControlModifier, "ctrl"), (Qt.KeyboardModifier.AltModifier, "alt"),
                           (Qt.KeyboardModifier.ShiftModifier, "shift"), (Qt.KeyboardModifier.MetaModifier, "win")):
            if modifiers & flag:
                parts.append(name)
        name = QKeySequence(key).toString().casefold()
        if not name:
            return
        parts.append(name)
        self.result_value = "+".join(parts)
        self.preview.setText("+".join(part.capitalize() for part in parts))
        QTimer.singleShot(150, self.accept)


class Segmented(QFrame):
    changed = Signal()

    def __init__(self, options, language, parent=None):
        super().__init__(parent)
        self.setObjectName("PreferenceSegments")
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self.group = QButtonGroup(self)
        self.values = []
        for index, (value, label) in enumerate(options):
            button = QPushButton(text(label, language))
            button.setObjectName("PreferenceSegment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(30)
            button.setProperty("i18n_skip", True)
            self.group.addButton(button, index)
            row.addWidget(button)
            self.values.append(value)
        self.group.idClicked.connect(lambda _: (self._sync(), self.changed.emit()))

    def value(self):
        index = self.group.checkedId()
        return self.values[index] if index >= 0 else self.values[0]

    def set_value(self, value):
        index = self.values.index(value) if value in self.values else 0
        self.group.button(index).setChecked(True)
        self._sync()

    def _sync(self):
        for index, button in enumerate(self.group.buttons()):
            selected = button.isChecked()
            if button.property("selected") != selected:
                button.setProperty("selected", selected)
                button.style().unpolish(button)
                button.style().polish(button)


class SliderField(QWidget):
    changed = Signal()

    def __init__(self, setting, language, parent=None):
        super().__init__(parent)
        self.suffix = text(setting.suffix, language) if setting.suffix else ""
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(setting.minimum, setting.maximum)
        self.slider.setMinimumWidth(170)
        self.pill = QLabel()
        self.pill.setObjectName("SettingsSliderValue")
        self.pill.setMinimumWidth(52)
        self.pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.slider, 1)
        row.addWidget(self.pill)
        self.slider.valueChanged.connect(self._update)

    def _update(self, value):
        self.pill.setText(f"{value}{self.suffix}")
        self.changed.emit()

    def value(self):
        return self.slider.value()

    def set_value(self, value):
        self.slider.setValue(int(value))
        self.pill.setText(f"{int(value)}{self.suffix}")


class HotkeyField(QWidget):
    changed = Signal()

    def __init__(self, language, parent=None):
        super().__init__(parent)
        self.language = language
        self._value = ""
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.chip = QLabel()
        self.chip.setObjectName("ExtKeyChip")
        self.assign = QPushButton(w("assign", language))
        self.assign.setObjectName("ExtConfigure")
        self.assign.setCursor(Qt.CursorShape.PointingHandCursor)
        self.assign.clicked.connect(self._capture)
        row.addStretch()
        row.addWidget(self.chip)
        row.addWidget(self.assign)

    def _capture(self):
        dialog = KeyCaptureDialog(self.language, self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result_value is not None:
            self.set_value(dialog.result_value)
            self.changed.emit()

    def value(self):
        return self._value

    def set_value(self, value):
        self._value = str(value or "")
        self.chip.setText("+".join(part.capitalize() for part in self._value.split("+")) if self._value else "—")


class SecretField(QWidget):
    """Password-style field with an eye toggle. Empty = keep the saved secret."""
    changed = Signal()

    def __init__(self, setting, language, saved: bool, parent=None):
        super().__init__(parent)
        self.secret_key = setting.key
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.line = QLineEdit()
        self.line.setEchoMode(QLineEdit.EchoMode.Password)
        self.line.setMaxLength(setting.max_length)
        self.line.setMinimumWidth(280)
        self.line.textChanged.connect(lambda _text: self.changed.emit())
        from luxai.icons import icon
        self.eye = self.line.addAction(icon("eye", color="#94a3b8"), QLineEdit.ActionPosition.TrailingPosition)
        self.eye.triggered.connect(self._toggle)
        row.addWidget(self.line)
        self.set_saved(saved, language)

    def _toggle(self):
        hidden = self.line.echoMode() == QLineEdit.EchoMode.Password
        self.line.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)

    def set_saved(self, saved: bool, language: str):
        self.saved = saved
        if self.secret_key == "ha_token":
            self.line.setPlaceholderText(text(L("Токен сохранён", "Token saved", "Token salvat"), language)
                                         if saved else w("secret_empty", language))
            self.line.setEchoMode(QLineEdit.EchoMode.Password)
            if hasattr(self, "forget_action"):
                self.forget_action.setVisible(saved)
            return
        if self.secret_key == "obs_password":
            self.line.setPlaceholderText(text(L("Пароль сохранён", "Password saved", "Parolă salvată") if saved else
                                              L("Пароль из OBS", "Password from OBS", "Parola din OBS"), language))
            self.line.setEchoMode(QLineEdit.EchoMode.Password)
            if hasattr(self, "forget_action"):
                self.forget_action.setVisible(saved)
            return
        self.line.setPlaceholderText(w("secret_saved" if saved else "secret_empty", language))

    def value(self):
        return self.line.text().strip()

    def set_value(self, value):
        self.line.setText(str(value or ""))


class FlowLayout(QLayout):
    """Wraps its items onto new lines like words in a paragraph."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect, apply):
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line:
                x, y, line = rect.x(), y + line + self._spacing, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()


class TagsField(QWidget):
    """Removable name chips plus an input with an «Добавить» button."""
    changed = Signal()

    def __init__(self, setting, language, parent=None):
        super().__init__(parent)
        self.language = language
        self.names: list[str] = []
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 8, 0, 8)
        column.setSpacing(12)
        self.chips = QWidget()
        self.chips.setObjectName("ExtContent")
        self.flow = FlowLayout(self.chips)
        column.addWidget(self.chips)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText(text(setting.hint, language) if setting.hint else w("tags_placeholder", language))
        self.input.setMaxLength(60)
        self.input.returnPressed.connect(self._add)
        row.addWidget(self.input, 1)
        add = QPushButton(w("tags_add", language))
        set_button_icon(add, "plus", size=15)
        add.clicked.connect(self._add)
        row.addWidget(add)
        column.addLayout(row)

    def _add(self):
        name = " ".join(self.input.text().split())
        if name and name.casefold() not in {item.casefold() for item in self.names}:
            self.names.append(name)
            self._render()
            self.changed.emit()
        self.input.clear()

    def _remove(self, name):
        self.names = [item for item in self.names if item != name]
        self._render()
        self.changed.emit()

    def _render(self):
        while self.flow.count():
            item = self.flow.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for name in self.names:
            chip = QFrame()
            chip.setObjectName("ExtTag")
            line = QHBoxLayout(chip)
            line.setContentsMargins(10, 4, 4, 4)
            line.setSpacing(4)
            label = QLabel(name)
            line.addWidget(label)
            close = QToolButton()
            close.setText("×")
            close.setAutoRaise(True)
            close.setCursor(Qt.CursorShape.PointingHandCursor)
            close.clicked.connect(lambda checked=False, n=name: self._remove(n))
            line.addWidget(close)
            self.flow.addWidget(chip)
        self.chips.updateGeometry()

    def value(self):
        return "\n".join(self.names)

    def set_value(self, value):
        self.names = [line.strip() for line in str(value or "").splitlines() if line.strip()]
        self._render()


class ColorField(QWidget):
    """A round colour swatch; a click opens the colour picker."""
    changed = Signal()

    def __init__(self, setting, language, parent=None):
        super().__init__(parent)
        self.language = language
        self._value = str(setting.default)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = QToolButton()
        self.button.setFixedSize(26, 26)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setToolTip(w("pick_color", language))
        self.button.clicked.connect(self._pick)
        row.addWidget(self.button)
        self._paint()

    def _paint(self):
        self.button.setStyleSheet(f"QToolButton{{background:{self._value}; border:2px solid rgba(255,255,255,0.25);"
                                  f" border-radius:13px;}} QToolButton:hover{{border-color:white;}}")

    def _pick(self):
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QColorDialog
        chosen = QColorDialog.getColor(QColor(self._value), self, w("pick_color", self.language))
        if chosen.isValid():
            self.set_value(chosen.name())
            self.changed.emit()

    def value(self):
        return self._value

    def set_value(self, value):
        self._value = str(value or "#1f8fe0")
        self._paint()


class PositionGrid(QWidget):
    """3×3 screen picker. A dragged-to place shows as «своё место»."""
    changed = Signal(str)
    KEYS = ("tl", "tc", "tr", "ml", "mc", "mr", "bl", "bc", "br")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(112, 76)
        self.value = "br"
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_value(self, value):
        self.value = str(value or "br")
        self.update()

    def _cells(self):
        for index, key in enumerate(self.KEYS):
            column, row = index % 3, index // 3
            yield key, QPoint(18 + column * 38, 14 + row * 22)

    def paintEvent(self, event):
        from PySide6.QtGui import QColor, QPainter, QPen
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 60), 1.5))
        painter.setBrush(QColor(255, 255, 255, 10))
        painter.drawRoundedRect(QRect(2, 2, 108, 64), 8, 8)
        painter.drawRoundedRect(QRect(44, 70, 24, 4), 2, 2)
        for key, point in self._cells():
            chosen = key == self.value
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#3b82f6") if chosen else QColor(255, 255, 255, 90))
            radius = 6 if chosen else 2.5
            painter.drawEllipse(point, radius, radius)

    def mousePressEvent(self, event):
        position = event.position().toPoint()
        key = min(self._cells(), key=lambda cell: (cell[1] - position).manhattanLength())[0]
        self.set_value(key)
        self.changed.emit(key)


class FolderField(QWidget):
    changed = Signal()

    def __init__(self, setting, language, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.line = QLineEdit()
        self.line.textChanged.connect(lambda _text: self.changed.emit())
        browse = QPushButton(ui("browse", language))
        browse.clicked.connect(lambda: self._choose(text(setting.label, language)))
        row.addWidget(self.line, 1)
        row.addWidget(browse)

    def _choose(self, title):
        chosen = QFileDialog.getExistingDirectory(self, title, self.line.text())
        if chosen:
            self.line.setText(chosen)

    def value(self):
        return self.line.text()

    def set_value(self, value):
        self.line.setText(str(value))


class FolderListField(QWidget):
    changed = Signal()

    def __init__(self, setting, language, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.paths = QPlainTextEdit()
        self.paths.setMinimumHeight(110)
        self.paths.textChanged.connect(self.changed.emit)
        layout.addWidget(self.paths)
        add = QPushButton(text(L("Добавить папку", "Add folder", "Adaugă dosar"), language))
        add.clicked.connect(lambda: self._choose(text(setting.label, language)))
        layout.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)

    def _choose(self, title):
        values = self.value().splitlines()
        chosen = QFileDialog.getExistingDirectory(self, title, values[-1] if values else "")
        if chosen and chosen not in values:
            self.paths.appendPlainText(chosen)

    def value(self):
        return self.paths.toPlainText()

    def set_value(self, value):
        self.paths.setPlainText(str(value))


def _row(title, hint, control, *, wide=False):
    """A label/hint column with the control on the right (or below)."""
    row = QFrame()
    row.setObjectName("ExtSettingRow")
    layout = QVBoxLayout(row) if wide else QHBoxLayout(row)
    layout.setContentsMargins(0, 12, 0, 12)
    layout.setSpacing(14 if not wide else 8)
    texts = QVBoxLayout()
    texts.setSpacing(3)
    label = QLabel(title)
    label.setObjectName("ExtRowTitle")
    label.setWordWrap(True)
    texts.addWidget(label)
    hint_label = None
    if hint:
        hint_label = QLabel(hint)
        hint_label.setObjectName("ExtRowHint")
        hint_label.setWordWrap(True)
        texts.addWidget(hint_label)
    if wide:
        layout.addLayout(texts)
        layout.addWidget(control)
    else:
        layout.addLayout(texts, 1)
        layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    row.title_label = label
    row.hint_label = hint_label
    return row


class SectionCard(QFrame):
    reset_requested = Signal(str)

    def __init__(self, section_id, icon_name, title, subtitle, *, resettable=True, parent=None):
        super().__init__(parent)
        self.section_id = section_id
        self.setObjectName("ExtCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 8)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(14)
        mark = QLabel()
        mark.setObjectName("ExtSectionIcon")
        mark.setFixedSize(38, 38)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setProperty("jarvisIconBoxSize", 38)
        set_label_icon(mark, icon_name, size=19)
        head.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(2)
        heading = QLabel(title)
        heading.setObjectName("ExtTitle")
        column.addWidget(heading)
        sub = QLabel(subtitle)
        sub.setObjectName("ExtRowHint")
        sub.setWordWrap(True)
        column.addWidget(sub)
        head.addLayout(column, 1)
        if resettable:
            reset = QPushButton()
            reset.setObjectName("ExtIconButton")
            reset.setFixedSize(32, 32)
            reset.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_icon(reset, "rotate-ccw", size=17, role="muted")
            reset.clicked.connect(lambda: self.reset_requested.emit(section_id))
            head.addWidget(reset, 0, Qt.AlignmentFlag.AlignTop)
            self.reset_button = reset
        layout.addLayout(head)
        layout.addSpacing(8)
        self.rows = layout

    def add_row(self, row):
        self.rows.addWidget(row)


class PluginSettingsView(QWidget):
    saved = Signal(str, bool, dict)
    closed = Signal()

    def __init__(self, plugin: Plugin, entry: dict, language: str, runtime=None, theme_args=None, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.language = language
        self.runtime = runtime
        self.theme_args = theme_args or ("dark", "#3978f6", None)
        self.saved_enabled = bool(entry.get("enabled"))
        self.saved_settings = dict(entry.get("settings", {}))
        self.fields: dict[str, QWidget] = {}
        self.rows: dict[str, QFrame] = {}
        self.cards: dict[str, SectionCard] = {}
        self.setObjectName("ExtSettingsView")
        self.setProperty("i18n_skip", True)

        body = QHBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(16)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("ExtScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("ExtContent")
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(0, 0, 10, 10)
        self.column.setSpacing(14)
        self.scroll.setWidget(content)
        self.scroll.verticalScrollBar().valueChanged.connect(self._sync_nav)
        body.addWidget(self.scroll, 1)

        if plugin.id not in BASIC_LAST:
            self._build_basic()
        has_status_row = False
        if plugin.id == "timers":
            self._build_timers_card()
        if plugin.id == "breaks":
            self._build_today_card()
        if plugin.id == "notification_reader":
            self._build_apps_card()
        for key in HIDDEN_SETTINGS.get(plugin.id, ()):
            field = QPlainTextEdit()
            field.hide()
            field.textChanged.connect(self._refresh)
            self.fields[key] = field
        custom_rows = {  # «@name» in a section: a row drawn by the page itself
            "@clip_now": self._add_clip_now_row, "@source": self._add_source_row,
            "@tr_status": self._add_translate_status_row, "@position": self._add_position_row,
            "@browser_extension": self._add_browser_extension_row, "@position_grid": self._add_avatar_position_row,
            "@monitor": self._add_monitor_row, "@ai_status": self._add_ai_status_row,
            "@characters": self._add_pet_characters, "@colors": self._add_pet_colors, "@anims": self._add_pet_anims,
        }
        for section in sections_for(plugin):
            has_status_row = self._build_section(section, custom_rows) or has_status_row
        if plugin.id == "smart_dictation":
            self._build_dictation_check()
        elif (plugin.actions and plugin.ready and runtime is not None and not has_status_row
              and plugin.id not in BASIC_ACTIONS and plugin.id not in BASIC_ACTION_ROWS
              and plugin.id not in ("clipboard_history", "live_captions", "visual_avatar")):
            self._build_actions()
        if plugin.id in BASIC_LAST:
            self._build_basic()
        self.column.addStretch()

        self._build_side(body)

        for key, value in self.saved_settings.items():
            if key in self.fields:
                self._set_value(key, value)
        self.enable_switch.setChecked(self.saved_enabled)
        if hasattr(self, "apps_holder"):
            self._render_apps()
        self._active_nav = ""
        self._set_active_nav(next(iter(self.cards)))
        self._refresh()
        self._loading = False
        for widget in self.findChildren(QWidget):
            widget.setProperty("i18n_skip", True)

    def _build_section(self, section, custom_rows) -> bool:
        """One settings card; True when it holds the connection status row."""
        plugin, language = self.plugin, self.language
        status_row = False
        card = SectionCard(section.id, section.icon, text(section.title, language), text(section.subtitle, language),
                           resettable=not (plugin.id == "smart_home" and section.id == "devices"))
        card.reset_requested.connect(self.reset_section)
        if section.groups:
            self._add_switch_grid(card, section)
        if self.plugin.id in VOICE_HELP and section.id == "voice":
            help_note = QLabel(text(VOICE_HELP[self.plugin.id], language))
            help_note.setObjectName("ExtNote")
            help_note.setWordWrap(True)
            card.add_row(help_note)
        groups = ROW_GROUPS.get(plugin.id, {})
        grouped = {other for others in groups.values() for other in others}
        noted = False
        for key in (() if section.groups else section.keys):
            if key in grouped or key in HIDDEN_SETTINGS.get(plugin.id, ()):
                continue  # drawn in the row of its lead setting / kept in a hidden field
            if key in groups:
                setting = next(item for item in plugin.settings if item.key == key)
                extra = [next(item for item in plugin.settings if item.key == other) for other in groups[key]]
                self._add_setting(card, setting, extra)
                continue
            if plugin.id == "smart_home" and key.startswith("@"):
                from luxai.ui_smart_home import add_home_row
                add_home_row(self, card, key)
                continue
            if plugin.id == "streamer_helper" and key.startswith("@"):
                from luxai.ui_streamer import add_streamer_row
                add_streamer_row(self, card, key)
                continue
            if key == "@status":
                self._add_status_row(card)
                status_row = True
                continue
            if key == "@note":
                note = QLabel(text(SECTION_NOTES[(plugin.id, section.id)], language))
                note.setObjectName("ExtNote")
                note.setWordWrap(True)
                card.add_row(note)
                noted = True
                continue
            if key in custom_rows:
                custom_rows[key](card)
                continue
            setting = next(item for item in plugin.settings if item.key == key)
            if setting.kind == "tags":
                field, _ = self._build_field(setting)
                card.add_row(field)
                self.fields[setting.key] = field
                self.rows[setting.key] = field
                continue
            setting = next(item for item in plugin.settings if item.key == key)
            self._add_setting(card, setting)
        if (plugin.id, section.id) in SECTION_NOTES and not noted:
            note = QLabel(text(SECTION_NOTES[(plugin.id, section.id)], language))
            note.setObjectName("ExtNote")
            note.setWordWrap(True)
            card.add_row(note)
        self.cards[section.id] = card
        self.column.addWidget(card)
        if plugin.id == "converter" and section.id == "sectors":
            self._build_video_card()
        return status_row

    def _build_side(self, body):
        """The right panel: «How it works» (or a preview), section navigation, reset, save state."""
        plugin, language = self.plugin, self.language
        side = QFrame()
        side.setObjectName("ExtSide")
        side.setFixedWidth(240)
        panel = QVBoxLayout(side)
        panel.setContentsMargins(12, 12, 12, 12)
        panel.setSpacing(4)
        how = QFrame()
        how.setObjectName("ExtHowBox")
        how_layout = QVBoxLayout(how)
        how_layout.setContentsMargins(12, 10, 12, 12)
        how_layout.setSpacing(8)
        caption = QLabel(w("how", language))
        caption.setObjectName("ExtRowHint")
        how_layout.addWidget(caption)
        self.how_chip = QLabel()
        self.how_chip.setObjectName("ExtKeyChip")
        chip_row = QHBoxLayout()
        chip_row.addWidget(self.how_chip)
        chip_row.addStretch()
        how_layout.addLayout(chip_row)
        self.how_text = QLabel()
        self.how_text.setWordWrap(True)
        self.how_text.setObjectName("ExtHowText")
        how_layout.addWidget(self.how_text)
        if plugin.id == "visual_avatar":
            self._build_avatar_preview(how, how_layout)
        if plugin.id == "desktop_pet":
            self._build_pet_preview(how, how_layout)
        if plugin.id == "pc_control":
            caption.hide()
            self.how_chip.hide()
            self.how_text.hide()
            self._build_bot_preview(how_layout)
        how.setSizePolicy(how.sizePolicy().horizontalPolicy(), how.sizePolicy().Policy.Minimum)
        panel.addWidget(how)
        panel.addSpacing(8)
        nav_area = QScrollArea()
        nav_area.setObjectName("ExtScroll")
        nav_area.setWidgetResizable(True)
        nav_area.setFrameShape(QFrame.Shape.NoFrame)
        nav_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_holder = QWidget()
        nav_holder.setObjectName("ExtContent")
        nav_layout = QVBoxLayout(nav_holder)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(4)
        nav_area.setWidget(nav_holder)
        self.nav: dict[str, QPushButton] = {}
        for card_id, card in self.cards.items():
            short = NAV_TITLES.get((plugin.id, card_id))
            title = card.findChild(QLabel, "ExtTitle").text()
            button = QPushButton(text(short, language) if short else title)
            if short:
                button.setToolTip(title)
                button.setAccessibleName(title)
            button.setObjectName("ExtNav")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            icon_name = {"basic": "bell" if plugin.id == "notification_reader" else "power", "check": "mic", "today": "clock",
                         "actions": "play", "active": "hourglass", "video": "download", "apps": "list-checks"}.get(card_id) or next(
                (s.icon for s in sections_for(plugin) if s.id == card_id), "sliders-horizontal")
            set_button_icon(button, icon_name, size=17)
            button.clicked.connect(lambda checked=False, c=card_id: self.scroll_to(c))
            nav_layout.addWidget(button)
            self.nav[card_id] = button
        nav_layout.addStretch()
        panel.addWidget(nav_area, 1)
        self.message = QLabel()
        self.message.setObjectName("ExtRowHint")
        self.message.setWordWrap(True)
        panel.addWidget(self.message)
        self.reset_all_button = QPushButton(w("reset_all", language))
        set_button_icon(self.reset_all_button, "rotate-ccw", size=16)
        self.reset_all_button.clicked.connect(self.reset_all)
        panel.addWidget(self.reset_all_button)
        self.save_button = QPushButton(ui("save", language))
        self.save_button.setObjectName("Primary")
        self.save_button.setMinimumHeight(40)
        self.save_button.clicked.connect(self.save)
        self.save_button.hide()
        panel.addWidget(self.save_button)
        self.save_state = QLabel()
        self.save_state.setObjectName("ExtRowHint")
        self.save_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.save_state.setMinimumHeight(28)
        panel.addWidget(self.save_state)
        # Every change is saved by itself half a second later (no «Сохранить»).
        self._loading = True
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(500)
        self._autosave_timer.timeout.connect(self._autosave)
        for setting in self._secret_settings():
            field = self.fields.get(setting.key)
            if field is not None and hasattr(field, "line"):
                # A key/token is saved when you finish typing it, never half-typed.
                field.line.editingFinished.connect(self._save_secrets_now)
        body.addWidget(side)

    # -- building --
    def _build_basic(self):
        language = self.language
        card = SectionCard("basic", "bell" if self.plugin.id == "notification_reader" else "power",
                           w("basic", language), w("basic_sub", language), resettable=False)
        title, hint = BASIC_TEXT.get(self.plugin.id, (self.plugin.title, self.plugin.description))
        self.enable_switch = ToggleSwitch(False)
        self.enable_switch.set_theme(*self.theme_args)
        self.enable_switch.setEnabled(self.plugin.ready)
        self.enable_switch.toggled.connect(self._refresh)
        card.add_row(_row(text(title, language), text(hint, language), self.enable_switch))
        status = QWidget()
        status.setObjectName("ExtContent")
        status_row = QHBoxLayout(status)
        status_row.setContentsMargins(0, 10, 0, 10)
        from luxai.ui_extensions import StatusDot
        self.status_dot = StatusDot()
        self.status_label = QLabel()
        self.status_label.setObjectName("ExtStatus")
        status_row.addWidget(self.status_dot)
        status_row.addWidget(self.status_label, 1)
        separator = QFrame()
        separator.setObjectName("ExtSettingRow")
        separator_layout = QVBoxLayout(separator)
        separator_layout.setContentsMargins(0, 0, 0, 0)
        separator_layout.addWidget(status)
        card.add_row(separator)
        if self.plugin.id == "live_captions":
            self.captions_button = QPushButton()
            self.captions_button.setObjectName("Primary")
            self.captions_button.setEnabled(self.runtime is not None)
            self.captions_button.clicked.connect(self._toggle_captions)
            visible = bool(self.runtime is not None and self.runtime.captions_visible)
            self.captions_button.setText(w("captions_hide" if visible else "captions_show", language))
            set_button_icon(self.captions_button, "eye-off" if visible else "play", size=16, role="white")
            status_row.addWidget(self.captions_button)
            if self.runtime is not None:
                self.runtime.captions_changed.connect(self._render_captions_button)
        if self.plugin.id in BASIC_NOTE:
            note = QLabel(text(BASIC_NOTE[self.plugin.id], language))
            note.setObjectName("ExtNote")
            note.setWordWrap(True)
            card.add_row(note)
        for key in BASIC_KEYS.get(self.plugin.id, ()):
            setting = next(item for item in self.plugin.settings if item.key == key)
            self._add_setting(card, setting)
        if self.plugin.id in BASIC_ACTION_ROWS:
            row_title, row_hint, action_ids = BASIC_ACTION_ROWS[self.plugin.id]
            buttons = QWidget()
            buttons.setObjectName("ExtContent")
            line = QHBoxLayout(buttons)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            icons = {"try_eyes": "monitor", "try_stretch": "user-round", "try_water": "droplet"}
            for action_id in action_ids:
                label = next(text(item[1], language) for item in self.plugin.actions if item[0] == action_id)
                button = QPushButton(label)
                button.setObjectName("ExtConfigure")
                set_button_icon(button, icons.get(action_id, "play"), size=16)
                button.setEnabled(self.runtime is not None and self.plugin.ready)
                button.clicked.connect(lambda checked=False, a=action_id: self._run_action(a))
                line.addWidget(button)
            card.add_row(_row(text(row_title, language), text(row_hint, language), buttons))
        for action_id in BASIC_ACTIONS.get(self.plugin.id, ()):
            label = next(text(item[1], language) for item in self.plugin.actions if item[0] == action_id)
            button = QPushButton(label)
            button.setObjectName("Primary")
            set_button_icon(button, "play", size=16, role="white")
            button.setEnabled(self.runtime is not None)
            button.clicked.connect(lambda checked=False, a=action_id: self._run_action(a))
            sample = ""
            if self.plugin.id == "notification_reader" and self.runtime is not None:
                sample = "«" + self.runtime.NOTIFICATION_SAMPLE.get(language, "") + "»"
            card.add_row(_row(w("example", language), sample, button))
        if not self.plugin.ready:
            note = QLabel(ui("soon_hint", language))
            note.setObjectName("ExtNote")
            note.setWordWrap(True)
            card.add_row(note)
        self.cards["basic"] = card
        self.column.addWidget(card)

    def _add_setting(self, card, setting, extra=()):
        """One row; ``extra`` settings are shown before this one's control."""
        field, wide = self._build_field(setting)
        language = self.language
        control = field
        if extra:
            control = QWidget()
            control.setObjectName("ExtContent")
            line = QHBoxLayout(control)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            for index, other in enumerate(extra):
                other_field, _ = self._build_field(other)
                if isinstance(other_field, QComboBox):
                    other_field.setFixedWidth(120 if len(extra) > 1 else 170)  # aligned across rows
                if index:
                    dash = QLabel("–")
                    dash.setObjectName("ExtRowHint")
                    line.addWidget(dash)
                line.addWidget(other_field)
                self.fields[other.key] = other_field
            line.addSpacing(10)
            line.addWidget(field)
        hint = text(setting.hint, language) if setting.hint else ""
        row = _row(text(setting.label, language), hint, control, wide=wide)
        card.add_row(row)
        self.fields[setting.key] = field
        self.rows[setting.key] = row
        for other in extra:
            self.rows[other.key] = row

    def _build_field(self, setting):
        language = self.language
        kind = setting.kind
        wide = False
        if kind == "bool":
            field = ToggleSwitch(False)
            field.set_theme(*self.theme_args)
            field.toggled.connect(self._refresh)
        elif kind == "choice":
            short = (len(setting.options) <= 3 and sum(len(text(label, language)) for _, label in setting.options) <= 48) \
                or (self.plugin.id, setting.key) in SEGMENTED
            if short:
                field = Segmented(setting.options, language)
                field.changed.connect(self._refresh)
            else:
                field = ChoiceBox()
                field.setMinimumWidth(260)
                for value, label in setting.options:
                    if self.plugin.id == "status_island" and setting.key.startswith("app_") and value != "none":
                        from luxai.app_icons import tile_icon
                        field.addItem(tile_icon(value, theme=self.theme_args[0], size=24), text(label, language), value)
                    else:
                        field.addItem(text(label, language), value)
                field.currentIndexChanged.connect(self._refresh)
        elif kind == "int":
            if setting.maximum - setting.minimum <= 120 or (setting.suffix and "%" in str(setting.suffix.get("ru", ""))):
                field = SliderField(setting, language)
                field.changed.connect(self._refresh)
            else:
                field = QSpinBox()
                field.setRange(setting.minimum, setting.maximum)
                if setting.suffix:
                    field.setSuffix(text(setting.suffix, language))
                field.setMinimumWidth(140)
                field.valueChanged.connect(self._refresh)
        elif kind == "hotkey":
            field = HotkeyField(language)
            field.changed.connect(self._refresh)
        elif kind == "secret":
            saved = bool(self.runtime is not None and self.runtime.has_secret(self.plugin.id, setting.key))
            field = SecretField(setting, language, saved)
            field.changed.connect(self._refresh)
        elif kind in {"folder", "folder_list"}:
            factory = FolderListField if kind == "folder_list" else FolderField
            field = factory(setting, language)
            field.changed.connect(self._refresh)
            wide = True
        elif kind == "color":
            field = ColorField(setting, language)
            field.changed.connect(self._refresh)
        elif kind == "tags":
            field = TagsField(setting, language)
            field.changed.connect(self._refresh)
            wide = True
        elif kind == "multiline":
            field = QPlainTextEdit()
            field.setMinimumHeight(110)
            field.textChanged.connect(self._refresh)
            wide = True
        else:
            field = QLineEdit()
            field.setMaxLength(setting.max_length)
            field.setMinimumWidth(260)
            field.textChanged.connect(self._refresh)
        return field, wide

    def _add_status_row(self, card):
        """Connection state with the plugin's action buttons (PC Control)."""
        from luxai.ui_extensions import StatusDot
        holder = QFrame()
        holder.setObjectName("ExtSettingRow")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 12, 0, 12)
        row.setSpacing(10)
        column = QVBoxLayout()
        column.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(7)
        self.pc_dot = StatusDot()
        self.pc_label = QLabel()
        self.pc_label.setObjectName("ExtRowTitle")
        top.addWidget(self.pc_dot)
        top.addWidget(self.pc_label, 1)
        column.addLayout(top)
        self.pc_detail = QLabel()
        self.pc_detail.setObjectName("ExtRowHint")
        self.pc_detail.setWordWrap(True)
        column.addWidget(self.pc_detail)
        row.addLayout(column, 1)
        for action_id, label in self.plugin.actions:
            button = QPushButton(text(label, self.language))
            button.setObjectName("ExtConfigure")
            set_button_icon(button, "refresh-cw" if action_id == "check" else "external-link", size=16)
            button.setEnabled(self.runtime is not None)
            button.clicked.connect(lambda checked=False, a=action_id: self._run_action(a))
            row.addWidget(button)
        card.add_row(holder)
        if self.runtime is not None:
            self.runtime.pc_status_changed.connect(self._show_pc_status)
            self._show_pc_status(*self.runtime.pc_state)
        else:
            self._show_pc_status("stopped", {})

    def _show_pc_status(self, state, details):
        try:
            language = self.language
            colors = {"connected": "#32b87a", "checked": "#32b87a", "error": "#e26675",
                      "retrying": "#e5a54b", "connecting": "#6f9df5", "checking": "#6f9df5"}
            self.pc_dot.set_color(colors.get(state, "#7c8696"))
            self.pc_label.setText(w("pc_" + state, language) if ("pc_" + state) in W else state)
            if details.get("username"):
                detail = w("pc_bot", language).format(name=details.get("name", ""), username=details["username"])
            else:
                detail = str(details.get("message", ""))
            self.pc_detail.setText(detail)
            self.pc_detail.setVisible(bool(detail))
            self._refresh_bot_preview()
        except RuntimeError:
            pass

    def _build_bot_preview(self, layout):
        head = QHBoxLayout()
        head.setSpacing(8)
        avatar = QLabel()
        avatar.setFixedSize(26, 26)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setStyleSheet("background:#21a366;border-radius:13px;")
        from luxai.icons import icon
        avatar.setPixmap(icon("send", color="#ffffff", size=14).pixmap(14, 14))
        head.addWidget(avatar)
        self.preview_name = QLabel()
        self.preview_name.setObjectName("ExtRowTitle")
        head.addWidget(self.preview_name, 1)
        layout.addLayout(head)
        self.preview_menu = QVBoxLayout()
        self.preview_menu.setSpacing(5)
        layout.addLayout(self.preview_menu)
        self._refresh_bot_preview()

    def _refresh_bot_preview(self):
        if not hasattr(self, "preview_menu"):
            return
        name, folders = self.runtime.pc_menu_preview() if self.runtime is not None else ("Jarvis", [])
        self.preview_name.setText(name)
        while self.preview_menu.count():
            item = self.preview_menu.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        chips = [("ExtKeyChip", w("pc_main_menu", self.language), "")]
        if "screenshots" in self.fields and self._raw("screenshots"):
            from luxai.telegram_control import t
            chips.append(("ExtPreviewButton", t("screen", self.language).removeprefix("📸 "), "camera"))
        chips += [("ExtPreviewButton", folder, "") for folder in folders[:6]]
        chips.append(("ExtPreviewButton", w("pc_refresh", self.language), "refresh-cw"))
        for name_, label_text, glyph in chips:
            label = QLabel(label_text)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setObjectName(name_)
            if glyph:
                row = QHBoxLayout(label)
                row.setContentsMargins(0, 0, 0, 0)
                mark = QLabel()
                set_label_icon(mark, glyph, size=14)
                row.addWidget(mark)
                row.addStretch()
            label.setAlignment(Qt.AlignmentFlag.AlignCenter if name_ != "ExtKeyChip" else Qt.AlignmentFlag.AlignLeft)
            label.setProperty("i18n_skip", True)
            if name_ == "ExtKeyChip":
                self.preview_menu.addWidget(label, 0, Qt.AlignmentFlag.AlignLeft)
            else:
                self.preview_menu.addWidget(label)

    def _build_timers_card(self):
        from PySide6.QtCore import QTime
        from PySide6.QtWidgets import QTimeEdit
        language = self.language
        card = SectionCard("active", "hourglass", w("active", language), w("active_sub", language), resettable=False)
        self.timer_rows = QVBoxLayout()
        self.timer_rows.setContentsMargins(0, 0, 0, 0)
        self.timer_rows.setSpacing(0)
        holder = QWidget()
        holder.setObjectName("ExtContent")
        holder.setLayout(self.timer_rows)
        card.add_row(holder)
        self.timer_minutes = QSpinBox()
        self.timer_minutes.setRange(1, 1440)
        self.timer_minutes.setValue(10)
        self.timer_minutes.setSuffix(text(L(" мин", " min", " min"), language))
        start = QPushButton(w("start", language))
        start.setObjectName("ExtConfigure")
        start.clicked.connect(self._quick_timer)
        quick = QWidget()
        quick.setObjectName("ExtContent")
        quick_row = QHBoxLayout(quick)
        quick_row.setContentsMargins(0, 0, 0, 0)
        quick_row.addWidget(self.timer_minutes)
        quick_row.addWidget(start)
        self.timer_add_row = _row(w("add_timer", language), w("add_timer_hint", language), quick)
        card.add_row(self.timer_add_row)
        self.alarm_time = QTimeEdit(QTime(7, 0))
        self.alarm_time.setDisplayFormat("HH:mm")
        set_alarm = QPushButton(w("set", language))
        set_alarm.setObjectName("ExtConfigure")
        set_alarm.clicked.connect(self._quick_alarm)
        alarm = QWidget()
        alarm.setObjectName("ExtContent")
        alarm_row = QHBoxLayout(alarm)
        alarm_row.setContentsMargins(0, 0, 0, 0)
        alarm_row.addWidget(self.alarm_time)
        alarm_row.addWidget(set_alarm)
        self.alarm_add_row = _row(w("add_alarm", language), w("add_alarm_hint", language), alarm)
        card.add_row(self.alarm_add_row)
        self.cards["active"] = card
        self.column.addWidget(card)
        self._countdowns = []
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._tick_countdowns)
        self._countdown_timer.start()
        if self.runtime is not None:
            self.runtime.timers_changed.connect(self._render_timers)
        self._render_timers()

    def _render_timers(self):
        try:
            rows = self.timer_rows
        except RuntimeError:
            return
        while rows.count():
            item = rows.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._countdowns = []
        timers = self.runtime.active_timers() if self.runtime is not None else []
        if not timers:
            empty = QLabel(w("no_timers", self.language))
            empty.setObjectName("ExtRowHint")
            empty.setContentsMargins(0, 10, 0, 10)
            rows.addWidget(empty)
            return
        import datetime as _dt
        for timer in timers:
            countdown = QLabel()
            countdown.setObjectName("ExtKeyChip")
            cancel = QPushButton()
            cancel.setObjectName("ExtIconButton")
            cancel.setFixedSize(30, 30)
            set_button_icon(cancel, "x", size=16, role="muted")
            cancel.clicked.connect(lambda checked=False, i=timer.id: self.runtime.cancel_timer(i))
            control = QWidget()
            control.setObjectName("ExtContent")
            control_row = QHBoxLayout(control)
            control_row.setContentsMargins(0, 0, 0, 0)
            control_row.addWidget(countdown)
            control_row.addWidget(cancel)
            hint = "" if timer.kind == "timer" else _dt.datetime.fromtimestamp(timer.due).strftime("%d.%m %H:%M")
            row = _row(self.runtime._describe(timer), hint, control)
            rows.addWidget(row)
            self._countdowns.append((timer, countdown))
        self._tick_countdowns()

    def _tick_countdowns(self):
        from luxai.timers import format_countdown
        try:
            for timer, label in self._countdowns:
                label.setText(format_countdown(timer.remaining()))
        except RuntimeError:
            pass

    def _quick_timer(self):
        if self.runtime is None or not self.saved_enabled:
            self.message.setText(w("timers_off", self.language))
            return
        self.message.setText(self.runtime.add_timer("timer", seconds=self.timer_minutes.value() * 60))

    def _quick_alarm(self):
        import datetime as _dt
        if self.runtime is None or not self.saved_enabled:
            self.message.setText(w("timers_off", self.language))
            return
        now = _dt.datetime.now()
        value = self.alarm_time.time()
        at = now.replace(hour=value.hour(), minute=value.minute(), second=0, microsecond=0)
        if at <= now:
            at += _dt.timedelta(days=1)
        self.message.setText(self.runtime.add_timer("alarm", at=at))

    def _add_switch_grid(self, card, section):
        """Group titles with a two-column grid of compact switches (Luxify sectors)."""
        from PySide6.QtWidgets import QGridLayout
        holder = QWidget()
        holder.setObjectName("ExtContent")
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 6, 0, 10)
        column.setSpacing(4)
        for title, keys in section.groups:
            heading = QLabel(text(title, self.language))
            heading.setObjectName("ExtGroupLabel")
            column.addWidget(heading)
            grid = QGridLayout()
            grid.setHorizontalSpacing(28)
            grid.setVerticalSpacing(2)
            for index, key in enumerate(keys):
                setting = next(item for item in self.plugin.settings if item.key == key)
                cell = QWidget()
                cell.setObjectName("ExtContent")
                row = QHBoxLayout(cell)
                row.setContentsMargins(0, 0, 0, 0)
                label = QLabel(text(setting.label, self.language))
                label.setObjectName("ExtGridLabel")
                switch = ToggleSwitch(False)
                switch.set_theme(*self.theme_args)
                switch.toggled.connect(self._refresh)
                row.addWidget(label, 1)
                row.addWidget(switch)
                grid.addWidget(cell, index // 2, index % 2)
                self.fields[key] = switch
                self.rows[key] = cell
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            column.addLayout(grid)
            column.addSpacing(6)
        card.add_row(holder)

    def _build_video_card(self):
        from luxai.converter import ffmpeg_version
        language = self.language
        card = SectionCard("video", "download", w("video_card", language), w("video_sub", language), resettable=False)
        version = ffmpeg_version()
        from luxai.ui_extensions import StatusDot
        holder = QFrame()
        holder.setObjectName("ExtSettingRow")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 12, 0, 12)
        dot = StatusDot()
        dot.set_color("#32b87a" if version else "#e26675")
        label = QLabel(w("video_ready", language).format(version=version) if version else w("video_missing", language))
        label.setObjectName("ExtRowHint")
        label.setWordWrap(True)
        row.addWidget(dot)
        row.addWidget(label, 1)
        card.add_row(holder)
        self.cards["video"] = card
        self.column.addWidget(card)

    def _build_apps_card(self):
        language = self.language
        card = SectionCard("apps", "list-checks", w("apps", language), w("apps_sub", language))
        card.reset_requested.connect(lambda _id: self._set_rules({}))
        self.apps_holder = QVBoxLayout()
        self.apps_holder.setContentsMargins(0, 0, 0, 0)
        self.apps_holder.setSpacing(0)
        holder = QWidget()
        holder.setObjectName("ExtContent")
        holder.setLayout(self.apps_holder)
        card.add_row(holder)
        refresh = QPushButton(w("apps_refresh", language))
        set_button_icon(refresh, "refresh-cw", size=16)
        refresh.clicked.connect(self._render_apps)
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 10)
        row.addWidget(refresh)
        row.addStretch()
        wrapper = QWidget()
        wrapper.setObjectName("ExtContent")
        wrapper.setLayout(row)
        card.add_row(wrapper)
        self.cards["apps"] = card
        self.column.addWidget(card)
        if self.runtime is not None:
            self.runtime.notification_apps_changed.connect(self._render_apps)

    def _rules(self):
        from luxai.notifications import parse_rules
        return parse_rules(self._raw("app_rules")) if "app_rules" in self.fields else {}

    def _set_rules(self, rules):
        from luxai.notifications import format_rules
        self._set_value("app_rules", format_rules(rules))
        self._render_apps()
        self._refresh()

    def _render_apps(self):
        from luxai.notifications import app_allowed
        try:
            layout = self.apps_holder
        except RuntimeError:
            return
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        rules = self._rules()
        apps = sorted(set(rules) | set(getattr(self.runtime, "seen_notification_apps", set()) or set()), key=str.casefold)
        if not apps:
            note = QLabel(w("apps_empty", self.language))
            note.setObjectName("ExtNote")
            note.setWordWrap(True)
            layout.addWidget(note)
            return
        for app in apps:
            switch = ToggleSwitch(app_allowed(app, rules))
            switch.set_theme(*self.theme_args)

            def toggled(checked, app=app):
                current = self._rules()
                current[app] = bool(checked)
                from luxai.notifications import format_rules
                self._set_value("app_rules", format_rules(current))
                self._refresh()

            switch.toggled.connect(toggled)
            layout.addWidget(_row(app, "", switch))

    # -- clipboard history rows --
    def _add_clip_now_row(self, card):
        language = self.language
        buttons = QWidget()
        buttons.setObjectName("ExtContent")
        line = QHBoxLayout(buttons)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        clear = QPushButton(w("clip_clear", language))
        clear.setObjectName("ExtConfigure")
        set_button_icon(clear, "trash", size=15)
        if self.runtime is not None:
            clear.clicked.connect(self.runtime.clear_clipboard)
        wipe = QPushButton(w("clip_wipe", language))
        wipe.setObjectName("ExtConfigure")
        wipe.clicked.connect(self._wipe_clipboard)
        for button in (clear, wipe):
            button.setEnabled(self.runtime is not None)
            line.addWidget(button)
        self.clip_row = _row(w("clip_now", language), " ", buttons)
        card.add_row(self.clip_row)
        if self.runtime is not None:
            self.runtime.clipboard_changed.connect(self._render_clip_now)
        self._render_clip_now()

    def _render_clip_now(self):
        try:
            total, pinned = self.runtime.clipboard_counts() if self.runtime is not None else (0, 0)
            hint = w("clip_empty", self.language) if not total else \
                w("clip_count", self.language).format(total=total, pinned=pinned)
            self.clip_row.hint_label.setText(hint)
        except RuntimeError:
            pass

    def _wipe_clipboard(self):
        answer = QMessageBox.question(self, w("clip_wipe", self.language), w("clip_wipe_ask", self.language))
        if answer == QMessageBox.StandardButton.Yes and self.runtime is not None:
            self.runtime.clear_clipboard_all()

    def _add_ai_status_row(self, card):
        from luxai.ui_extensions import StatusDot
        holder = QWidget()
        holder.setObjectName("ExtContent")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 12, 0, 12)
        dot = StatusDot()
        label = QLabel()
        label.setObjectName("ExtStatus")
        label.setWordWrap(True)
        planner = getattr(getattr(self.runtime, "host", None), "online_planner", None)
        ready = bool(planner is not None and planner.enabled())
        if ready:
            provider = ""
            try:
                provider = str(planner._provider() or "").capitalize()
            except Exception:
                pass
            label.setText(w("ai_ready", self.language).format(provider=provider or "AI"))
            dot.set_color("#32b87a")
        else:
            label.setText(w("ai_missing", self.language))
            dot.set_color("#7c8696")
        line.addWidget(dot)
        line.addWidget(label, 1)
        card.add_row(holder)

    # -- live captions rows --
    def _toggle_captions(self):
        if self.runtime is None:
            return
        if not self.runtime.captions_visible and not self.saved_enabled:
            self.enable_switch.setChecked(True)  # «Показать субтитры» turns the plugin on
        self.runtime.toggle_captions()
        self._render_captions_button()

    def _render_captions_button(self, *_):
        try:
            visible = bool(self.runtime is not None and self.runtime.captions_visible)
            self.captions_button.setText(w("captions_hide" if visible else "captions_show", self.language))
            set_button_icon(self.captions_button, "eye-off" if visible else "play", size=16, role="white")
            self._refresh()
        except RuntimeError:
            pass

    def _add_source_row(self, card):
        language = self.language
        holder = QWidget()
        holder.setObjectName("ExtContent")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        self.source_combo = ChoiceBox()
        self.source_combo.setMinimumWidth(290)
        self.source_combo.currentIndexChanged.connect(self._source_chosen)
        # The same look as the section reset button: a bare QToolButton was drawn black by Windows.
        refresh = QPushButton()
        refresh.setObjectName("ExtIconButton")
        refresh.setFixedSize(32, 32)
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.setToolTip(w("source_refresh", language))
        set_button_icon(refresh, "refresh-cw", size=17, role="muted")
        refresh.clicked.connect(self._fill_sources)
        line.addWidget(self.source_combo)
        line.addWidget(refresh)
        card.add_row(_row(text(L("Что слушать", "What to listen to", "Ce ascult"), language), w("source_hint", language), holder))
        self._fill_sources()

    def _fill_sources(self):
        from luxai.loopback_audio import audio_apps
        current = self._raw("source") if "source" in self.fields else ""
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        self.source_combo.addItem(w("source_all", self.language), "")
        names = [name for name, _pid in audio_apps()]
        if current and current not in names:
            names.append(current)
        for name in names:
            self.source_combo.addItem(w("source_app", self.language).format(app=name.removesuffix(".exe")), name)
        self.source_combo.setCurrentIndex(max(0, self.source_combo.findData(current)))
        self.source_combo.blockSignals(False)

    def _source_chosen(self, *_):
        if "source" in self.fields:
            self.fields["source"].setPlainText(self.source_combo.currentData() or "")

    def _add_translate_status_row(self, card):
        from luxai.ui_extensions import StatusDot
        holder = QWidget()
        holder.setObjectName("ExtContent")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 12, 0, 12)
        self.tr_dot = StatusDot()
        self.tr_label = QLabel()
        self.tr_label.setObjectName("ExtStatus")
        self.tr_label.setWordWrap(True)
        line.addWidget(self.tr_dot)
        line.addWidget(self.tr_label, 1)
        card.add_row(holder)

    def _render_translate_status(self, draft):
        if not hasattr(self, "tr_label"):
            return
        from luxai import offline_translate
        if not draft.get("translate"):
            self.tr_label.setText(w("tr_off", self.language))
            self.tr_dot.set_color("#7c8696")
        elif offline_translate.installed():
            self.tr_label.setText(w("tr_on", self.language))
            self.tr_dot.set_color("#32b87a")
        else:
            self.tr_label.setText(w("tr_missing", self.language))
            self.tr_dot.set_color("#e0a43a")

    def _add_browser_extension_row(self, card):
        button = QPushButton(w("browser_extension", self.language))
        button.setObjectName("ExtConfigure")
        set_button_icon(button, "folder-open", size=15)
        button.setEnabled(self.runtime is not None)
        if self.runtime is not None:
            button.clicked.connect(self.runtime.open_browser_extension)
        card.add_row(_row(w("browser_extension_title", self.language), w("browser_extension_hint", self.language), button))

    def _add_position_row(self, card):
        button = QPushButton(w("position_reset", self.language))
        button.setObjectName("ExtConfigure")
        set_button_icon(button, "rotate-ccw", size=15)
        button.setEnabled(self.runtime is not None)
        if self.runtime is not None:
            button.clicked.connect(self.runtime.reset_captions_position)
        card.add_row(_row(w("position", self.language), w("position_hint", self.language), button))

    # -- visual avatar --
    def _build_avatar_preview(self, frame, layout):
        from luxai.avatar import AvatarView
        caption = frame.findChildren(QLabel)[0]
        self.how_chip.hide()
        self.how_text.hide()
        self.avatar_state_label = caption
        self.avatar_preview = AvatarView()
        self.avatar_preview.setMinimumHeight(120)
        layout.addWidget(self.avatar_preview, 1)
        self._preview_states = ["idle", "listening", "speak", "exec"]
        self._preview_index = 0
        self._preview_timer = QTimer(self)
        self._preview_timer.timeout.connect(self._next_preview_state)
        self._preview_timer.start(2600)

    def _preview_color(self, draft, state):
        from luxai.avatar import DEFAULT_STATE_COLORS
        base = draft.get("color") or "#1f8fe0"
        if draft.get("color_mode") == "theme":
            host = getattr(self.runtime, "host", None)
            base = (getattr(host, "cfg", {}) or {}).get("ui_accent", base)
        if state in DEFAULT_STATE_COLORS and draft.get("state_colors", True) and draft.get(f"s_{state}", True):
            return draft.get(f"c_{state}") or DEFAULT_STATE_COLORS[state]
        return base

    def _next_preview_state(self):
        try:
            self._preview_index = (self._preview_index + 1) % len(self._preview_states)
            self._render_avatar_preview(self.draft())
        except RuntimeError:
            pass

    def _render_avatar_preview(self, draft):
        import math
        if not hasattr(self, "avatar_preview"):
            return
        state = self._preview_states[self._preview_index]
        self.avatar_state_label.setText(w("avatar_" + state, self.language))
        self.avatar_preview.configure(draft, self._preview_color(draft, state))
        self.avatar_preview.mode = state
        speaking = state == "speak"
        self.avatar_preview.demo_level = (lambda phase: 0.55 + 0.4 * math.sin(phase * 7.3) * math.sin(phase * 2.1)) \
            if speaking else (lambda phase: 0.0)

    def _add_avatar_position_row(self, card):
        self.position_grid = PositionGrid()
        self.position_grid.set_value(self._raw("position") if "position" in self.fields else "br")
        self.position_grid.changed.connect(self._position_chosen)
        self.position_row = _row(w("avatar_position", self.language), " ", self.position_grid)
        card.add_row(self.position_row)
        self._render_position_hint()

    def _position_chosen(self, key):
        if "position" in self.fields:
            self.fields["position"].setPlainText(key)
        self._render_position_hint()

    def _render_position_hint(self):
        value = self._raw("position") if "position" in self.fields else "br"
        self.position_grid.set_value(value)
        custom = value not in PositionGrid.KEYS
        self.position_row.hint_label.setText(w("avatar_custom" if custom else "avatar_preset", self.language))

    def _add_monitor_row(self, card):
        from PySide6.QtGui import QGuiApplication
        combo = ChoiceBox()
        combo.setMinimumWidth(260)
        primary = QGuiApplication.primaryScreen()
        for index, screen in enumerate(QGuiApplication.screens()):
            size = screen.geometry()
            label = w("avatar_monitor", self.language).format(n=index + 1, w=size.width(), h=size.height())
            if screen is primary:
                label = label.replace(" —", " " + w("avatar_primary", self.language) + " —", 1)
            combo.addItem(label, str(index))
        current = self._raw("monitor") if "monitor" in self.fields else "0"
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.currentIndexChanged.connect(lambda *_: self.fields["monitor"].setPlainText(combo.currentData() or "0"))
        self.monitor_combo = combo
        card.add_row(_row(w("avatar_monitor_title", self.language), "", combo))

    def _build_today_card(self):
        language = self.language
        card = SectionCard("today", "clock", w("today", language), w("today_sub", language), resettable=False)
        self.today_label = QLabel()
        self.today_label.setObjectName("ExtRowTitle")
        self.today_label.setContentsMargins(0, 10, 0, 0)
        card.add_row(self.today_label)
        hint = QLabel(w("today_hint", language))
        hint.setObjectName("ExtRowHint")
        hint.setContentsMargins(0, 2, 0, 10)
        card.add_row(hint)
        self.cards["today"] = card
        self.column.addWidget(card)
        if self.runtime is not None:
            self.runtime.breaks_changed.connect(self._render_today)
        self._render_today()

    def _render_today(self):
        try:
            done, skipped = self.runtime.break_stats() if self.runtime is not None else (0, 0)
            self.today_label.setText(w("today_stats", self.language).format(done=done, skipped=skipped))
        except RuntimeError:
            pass

    def _build_actions(self):
        language = self.language
        card = SectionCard("actions", "play", w("actions", language), w("actions_sub", language), resettable=False)
        holder = QWidget()
        holder.setObjectName("ExtContent")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 12, 0, 12)
        row.setSpacing(8)
        for action_id, label in self.plugin.actions:
            button = QPushButton(text(label, language))
            button.clicked.connect(lambda checked=False, a=action_id: self._run_action(a))
            row.addWidget(button)
        row.addStretch()
        card.add_row(holder)
        self.cards["actions"] = card
        self.column.addWidget(card)

    def _build_dictation_check(self):
        language = self.language
        card = SectionCard("check", "mic", w("check", language), w("check_sub", language), resettable=False)
        clear = QPushButton(w("clear", language))
        clear.setObjectName("ExtConfigure")
        self.check_row = _row(w("check_row", language), w("check_off", language), clear)
        card.add_row(self.check_row)
        self.test_box = QPlainTextEdit()
        self.test_box.setObjectName("ExtTestBox")
        self.test_box.setPlaceholderText(w("check_placeholder", language))
        self.test_box.setFixedHeight(96)
        clear.clicked.connect(self.test_box.clear)
        card.add_row(self.test_box)
        copy_button = QPushButton(w("copy", language))
        copy_button.setObjectName("ExtConfigure")
        set_button_icon(copy_button, "copy", size=16)
        copy_button.clicked.connect(self._copy_last)
        last_row = _row(w("last", language), w("last_hint", language), copy_button)
        card.add_row(last_row)
        self.last_label = QLabel()
        self.last_label.setObjectName("ExtRowHint")
        self.last_label.setWordWrap(True)
        self.last_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card.add_row(self.last_label)
        self.cards["check"] = card
        self.column.addWidget(card)
        if self.runtime is not None:
            self.runtime.test_sink = self._test_sink
            if hasattr(self.runtime, "dictation_done"):
                self.runtime.dictation_done.connect(self._show_last)
        self._show_last(getattr(self.runtime, "last_dictation", "") if self.runtime is not None else "")

    def _test_sink(self, value):
        """Dictation lands in the test box when it has focus inside Jarvis."""
        try:
            if self.isVisible() and self.test_box.hasFocus():
                self.test_box.insertPlainText(value)
                return True
        except RuntimeError:
            pass
        return False

    def _show_last(self, value):
        try:
            self.last_label.setText(value or w("nothing", self.language))
        except RuntimeError:
            pass

    def _copy_last(self):
        if self.runtime is not None:
            self.runtime.copy_last_dictation()

    # -- values --
    # -- desktop pet --
    def _pet_value(self, key, default):
        return (self._raw(key) if key in self.fields else "") or default

    def _pet_set(self, key, value):
        self.fields[key].setPlainText(value)  # a hidden field: textChanged → _refresh → autosave
        self._render_pet_page()

    def _add_pet_characters(self, card):
        from luxai.pet import PetView
        from luxai.pet_sprites import CHARACTER_INFO, CHARACTERS
        holder = QWidget()
        holder.setObjectName("ExtContent")
        flow = FlowLayout(holder, spacing=10)
        self.pet_cards = {}
        for character in CHARACTERS:
            name, about = CHARACTER_INFO[character]
            box = QPushButton()
            box.setObjectName("ExtHowBox")
            box.setCursor(Qt.CursorShape.PointingHandCursor)
            box.setFixedSize(136, 200)
            column = QVBoxLayout(box)
            column.setContentsMargins(8, 8, 8, 8)
            column.setSpacing(2)
            view = PetView(character, scale=3)
            view.setFixedSize(120, 120)
            view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            column.addWidget(view, 0, Qt.AlignmentFlag.AlignHCenter)
            title = QLabel(text(name, self.language))
            title.setObjectName("ExtRowTitle")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            column.addWidget(title)
            hint = QLabel(text(about, self.language))
            hint.setObjectName("ExtRowHint")
            hint.setWordWrap(True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            column.addWidget(hint, 1)
            box.clicked.connect(lambda checked=False, c=character: self._pet_set("character", c))
            flow.addWidget(box)
            self.pet_cards[character] = (box, view)
        card.add_row(holder)

    def _add_pet_colors(self, card):
        from luxai.pet import COLORS
        holder = QWidget()
        holder.setObjectName("ExtContent")
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.pet_swatches = {}
        index = {"ru": 1, "en": 2, "ro": 3}.get(self.language, 1)
        for entry in COLORS:
            button = QPushButton()
            button.setFixedSize(30, 30)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(entry[index])
            button.clicked.connect(lambda checked=False, value=entry[0]: self._pet_set("color", value))
            line.addWidget(button)
            self.pet_swatches[entry[0]] = (button, entry[index])
        self.pet_color_row = _row(w("pet_color", self.language), " ", holder)
        card.add_row(self.pet_color_row)

    def _add_pet_anims(self, card):
        self.pet_anim_holder = QWidget()
        self.pet_anim_holder.setObjectName("ExtContent")
        self.pet_anim_list = QVBoxLayout(self.pet_anim_holder)
        self.pet_anim_list.setContentsMargins(0, 0, 0, 0)
        self.pet_anim_list.setSpacing(0)
        self.pet_anim_switches = {}
        self.pet_anim_character = None
        card.add_row(self.pet_anim_holder)

    def _fill_pet_anims(self, character):
        from luxai.pet_sprites import animation_label, animations_for
        while self.pet_anim_list.count():
            item = self.pet_anim_list.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.pet_anim_switches = {}
        live = bool(self.runtime is not None and getattr(self.runtime, "pet_visible", False))
        for anim in animations_for(character):
            title, hint = animation_label(character, anim, self.language)
            switch = ToggleSwitch(False)
            switch.set_theme(*self.theme_args)
            switch.toggled.connect(lambda checked, a=anim: self._pet_toggle_anim(a, checked))
            show = QPushButton(w("pet_show", self.language))
            show.setObjectName("ExtConfigure")
            show.clicked.connect(lambda checked=False, a=anim: self.pet_preview.play(a))
            screen = QPushButton()
            screen.setObjectName("ExtIconButton")
            screen.setFixedSize(32, 32)
            screen.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_icon(screen, "monitor", size=16, role="muted")
            screen.setToolTip(w("pet_on_screen" if live else "pet_on_screen_off", self.language))
            screen.setEnabled(live)
            screen.clicked.connect(lambda checked=False, a=anim: self.runtime.pet_play(a))
            controls = QWidget()
            controls.setObjectName("ExtContent")
            line = QHBoxLayout(controls)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            line.addWidget(show)
            line.addWidget(screen)
            row = _row(title, hint, controls)
            row.layout().insertWidget(0, switch, 0, Qt.AlignmentFlag.AlignVCenter)
            self.pet_anim_list.addWidget(row)
            self.pet_anim_switches[anim] = switch
        self.pet_anim_character = character

    def _pet_toggle_anim(self, anim, checked):
        off = [name for name in self._pet_value("off_anims", "").split(",") if name and name != anim]
        if not checked:
            off.append(anim)
        self.fields["off_anims"].setPlainText(",".join(sorted(set(off))))

    def _render_pet_page(self):
        if not hasattr(self, "pet_cards"):
            return
        character = self._pet_value("character", "jelly")
        color = self._pet_value("color", "#6366f1").lower()
        accent = self.theme_args[1] if len(self.theme_args) > 1 else "#3978f6"
        for name, (box, view) in self.pet_cards.items():
            view.set_look(name, color)
            box.setStyleSheet(f"QPushButton#ExtHowBox {{ border: 2px solid {accent}; border-radius: 14px; }}"
                              if name == character else "")
        for value, (button, label) in getattr(self, "pet_swatches", {}).items():
            ring = "#ffffff" if value == color else "transparent"
            button.setStyleSheet(f"QPushButton {{ background: {value}; border-radius: 15px; border: 3px solid {ring}; }}")
        if hasattr(self, "pet_color_row") and self.pet_color_row.hint_label is not None:
            name = next((label for value, (_b, label) in getattr(self, "pet_swatches", {}).items() if value == color), color)
            self.pet_color_row.hint_label.setText(name)
        if hasattr(self, "pet_anim_list"):
            if self.pet_anim_character != character:
                self._fill_pet_anims(character)
            off = set(self._pet_value("off_anims", "").split(","))
            for anim, switch in self.pet_anim_switches.items():
                switch.blockSignals(True)
                switch.setChecked(anim not in off)
                switch.blockSignals(False)

    def _build_pet_preview(self, frame, layout):
        from luxai.pet import PetView
        caption = frame.findChildren(QLabel)[0]
        caption.setText(w("pet_preview", self.language))
        self.how_chip.hide()
        self.how_text.hide()
        self.pet_preview = PetView(scale=4)
        self.pet_preview.setMinimumHeight(164)
        layout.addWidget(self.pet_preview, 1)
        self.pet_preview_label = QLabel()
        self.pet_preview_label.setObjectName("ExtRowTitle")
        self.pet_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.pet_preview_label)
        self._pet_label_timer = QTimer(self)
        self._pet_label_timer.timeout.connect(self._render_pet_label)
        self._pet_label_timer.start(250)

    def _render_pet_label(self):
        from luxai.pet_sprites import animation_label
        try:
            self.pet_preview_label.setText(animation_label(self.pet_preview.character, self.pet_preview.current(),
                                                           self.language)[0])
        except RuntimeError:
            pass

    def _render_pet_preview(self, draft):
        if not hasattr(self, "pet_preview"):
            return
        from luxai.pet import season_now
        speed = max(0.5, min(2.0, float(draft.get("anim_speed") or 100) / 100))
        self.pet_preview.set_look(draft.get("character") or "jelly", draft.get("color") or "#6366f1", speed,
                                  season_now(draft))
        self._render_pet_page()

    def _raw(self, key):
        field = self.fields[key]
        if isinstance(field, (ToggleSwitch,)):
            return field.isChecked()
        if isinstance(field, (Segmented, SliderField, HotkeyField, FolderField, FolderListField, SecretField, TagsField, ColorField)):
            return field.value()
        if isinstance(field, QComboBox):
            return field.currentData()
        if isinstance(field, QSpinBox):
            return field.value()
        if isinstance(field, QPlainTextEdit):
            return field.toPlainText()
        return field.text()

    def _set_value(self, key, value):
        field = self.fields[key]
        setting = next(item for item in self.plugin.settings if item.key == key)
        field.blockSignals(True)
        try:
            if isinstance(field, ToggleSwitch):
                field.setChecked(bool(value))
            elif isinstance(field, (Segmented, SliderField, HotkeyField, FolderField, FolderListField, SecretField, TagsField, ColorField)):
                field.set_value(value)
            elif isinstance(field, QComboBox):
                field.setCurrentIndex(max(0, field.findData(value)))
            elif isinstance(field, QSpinBox):
                field.setValue(int(value))
            elif isinstance(field, QPlainTextEdit):
                field.setPlainText(str(value))
            else:
                field.setText(str(value))
        finally:
            field.blockSignals(False)
        if setting.kind == "hotkey" and isinstance(field, HotkeyField):
            field.set_value(value)
        self._sync_custom_rows(key)

    def _sync_custom_rows(self, key):
        """Custom rows that show a hidden setting follow its loaded/reset value."""
        if key == "source" and hasattr(self, "source_combo"):
            self._fill_sources()
        elif key == "position" and hasattr(self, "position_grid"):
            self._render_position_hint()
        elif key in ("character", "color", "off_anims") and hasattr(self, "pet_cards"):
            self._render_pet_page()
        elif key == "monitor" and hasattr(self, "monitor_combo"):
            self.monitor_combo.blockSignals(True)
            self.monitor_combo.setCurrentIndex(max(0, self.monitor_combo.findData(self._raw("monitor"))))
            self.monitor_combo.blockSignals(False)

    def _plain_settings(self):
        return [setting for setting in self.plugin.settings if setting.kind != "secret"]

    def _secret_settings(self):
        return [setting for setting in self.plugin.settings if setting.kind == "secret"]

    def draft(self) -> dict:
        return {setting.key: self._raw(setting.key) for setting in self._plain_settings()}

    def collect(self) -> dict:
        values, problems = {}, []
        for setting in self._plain_settings():
            try:
                values[setting.key] = validate_value(setting, self._raw(setting.key))
            except ValueError as error:
                problems.append(f"{text(setting.label, self.language)}: {error}")
        if self.plugin.id == "smart_home":
            from luxai.home_assistant import HomeError, origin
            from luxai.smart_home import aliases, words
            try:
                origin(values.get("url", ""))
                aliases(values.get("aliases", ""))
            except HomeError as error:
                problems.append(words(str(error), self.language))
        if self.plugin.id == "streamer_helper":
            from luxai.obs_control import ObsError, obs_url
            from luxai.streamer import words
            from luxai.twitch_chat import channel_name
            try:
                obs_url(values.get("obs_host", ""))
            except ObsError:
                problems.append(words("bad_host", self.language))
            if values.get("twitch_channel") and not channel_name(values["twitch_channel"]):
                problems.append(words("bad_channel", self.language))
        hotkeys = [values[s.key] for s in self.plugin.settings if s.kind == "hotkey" and values.get(s.key)]
        if len(hotkeys) != len(set(hotkeys)):
            problems.append(ui("hotkey_error", self.language))
        if problems:
            raise ValueError("\n".join(problems))
        return values

    @property
    def plain_dirty(self) -> bool:
        """Changed switches/values (secrets are saved separately)."""
        if self.enable_switch.isChecked() != self.saved_enabled:
            return True
        return self.draft() != {key: self.saved_settings.get(key) for key in self.draft()}

    def _autosave(self):
        if self.plain_dirty:
            self.save(include_secrets=False, quiet=True)

    def _save_secrets_now(self):
        if any(self._raw(setting.key) for setting in self._secret_settings()):
            self._autosave_timer.stop()
            self.save(quiet=True)

    def flush(self) -> bool:
        """Save a pending change now (leaving the page). False = a value is invalid."""
        self._autosave_timer.stop()
        if not self.dirty:
            return True
        return self.save(quiet=True)

    @property
    def dirty(self) -> bool:
        if self.enable_switch.isChecked() != self.saved_enabled:
            return True
        if any(self._raw(setting.key) for setting in self._secret_settings()):
            return True
        return self.draft() != {key: self.saved_settings.get(key) for key in self.draft()}

    def _refresh(self, *_):
        draft = self.draft()
        for key, (other, allowed) in ENABLED_IF.get(self.plugin.id, {}).items():
            active = draft.get(other) in allowed
            row = self.rows.get(key)
            if row is not None:
                row.setEnabled(active)
        enabled = self.enable_switch.isChecked()
        if not self.plugin.ready:
            label, color = w("soon", self.language), "#7c8696"
        elif enabled:
            label, color = w("enabled", self.language), "#32b87a"
        else:
            label, color = w("disabled", self.language), "#7c8696"
        self.status_label.setText(label)
        self.status_dot.set_color(color)
        if self.plugin.id == "pc_control" and getattr(self, "_preview_screenshots", None) != draft.get("screenshots"):
            self._preview_screenshots = draft.get("screenshots")
            self._refresh_bot_preview()
        self._render_translate_status(draft)
        self._render_avatar_preview(draft)
        self._render_pet_preview(draft)
        if hasattr(self, "captions_button") and self.plugin.ready:
            visible = bool(self.runtime is not None and self.runtime.captions_visible)
            if visible:
                label, color = w("captions_live", self.language), "#32b87a"
            elif not enabled:
                label = w("captions_off", self.language)
            self.status_label.setText(label)
            self.status_dot.set_color(color)
        chip, body = how_it_works(self.plugin, draft, self.language)
        self.how_chip.setText(chip)
        self.how_chip.setVisible(bool(chip))
        self.how_text.setText(body)
        if hasattr(self, "check_row") and self.check_row.hint_label is not None:
            live = self.saved_enabled and self.plugin.ready
            self.check_row.hint_label.setText(w("check_on" if live else "check_off", self.language))
            self.test_box.setEnabled(live)
        dirty = self.dirty
        self.save_button.setEnabled(dirty)
        self.message.setText("")
        self.message.setStyleSheet("")
        if hasattr(self, "save_state"):
            if self.plain_dirty and not getattr(self, "_loading", True):
                self.save_state.setText(w("saving", self.language))
                self._autosave_timer.start()
            elif not dirty:
                self.save_state.setText(w("saved_auto", self.language))

    # -- actions --
    def reset_section(self, section_id):
        section = next((s for s in sections_for(self.plugin) if s.id == section_id), None)
        if section is None:
            return
        for key in section.keys:
            setting = next((item for item in self.plugin.settings if item.key == key), None)
            if setting is not None and setting.kind != "secret":
                self._set_value(key, setting.default)
        self._refresh()

    def reset_all(self):
        for setting in self._plain_settings():
            self._set_value(setting.key, setting.default)
        self._refresh()

    def save(self, include_secrets: bool = True, quiet: bool = False):
        try:
            values = self.collect()
        except ValueError as error:
            self.message.setText(str(error))
            self.message.setStyleSheet("color:#e26675;")
            if hasattr(self, "save_state"):
                self.save_state.setText(w("not_saved", self.language))
            return False
        for setting in (self._secret_settings() if include_secrets else ()):
            secret = self._raw(setting.key)
            if not secret:
                continue
            try:
                self.runtime.store_secret(self.plugin.id, setting.key, secret, settings=values)
            except Exception as error:
                self.message.setText(f"{text(setting.label, self.language)}: {error}")
                self.message.setStyleSheet("color:#e26675;")
                return False
            self.fields[setting.key].set_value("")
            self.fields[setting.key].set_saved(True, self.language)
        self.saved_enabled = self.enable_switch.isChecked() and self.plugin.ready
        self.saved_settings = dict(values)
        self.saved.emit(self.plugin.id, self.saved_enabled, values)
        self._refresh()
        if hasattr(self, "save_state"):
            self.save_state.setText(w("saved_auto", self.language))
        return True

    def save_failed(self, enabled, settings):
        """Audit 7 #14: config.json could not be written — show the restored values, not «saved»."""
        self._autosave_timer.stop()
        self.saved_enabled = bool(enabled)
        self.saved_settings = dict(settings or {})
        self.enable_switch.blockSignals(True)
        self.enable_switch.setChecked(self.saved_enabled)
        self.enable_switch.blockSignals(False)
        for key, value in self.saved_settings.items():
            if key in self.fields:
                self._set_value(key, value)
        self.message.setText(w("write_failed", self.language))
        self.message.setStyleSheet("color:#e26675;")
        if hasattr(self, "save_state"):
            self.save_state.setText(w("write_failed", self.language))

    def external_update(self, key, value):
        """A value changed outside the page (e.g. the avatar was dragged): keep it, do not overwrite it."""
        if key in self.fields:
            self.saved_settings[key] = value
            self._set_value(key, value)
            self._refresh()

    def _run_action(self, action_id):
        if self.plugin.id == "ask_documents" and not self.flush():
            return
        try:
            values = self.collect()
        except ValueError as error:
            self.message.setText(str(error))
            return
        if (self.plugin.id, action_id) == ("pc_control", "check"):
            self.runtime.check_pc_connection(self._raw("token"))
            return
        self.runtime.run_action(self.plugin.id, action_id, parent=self.window(), settings=values)

    def scroll_to(self, card_id):
        card = self.cards.get(card_id)
        if card is not None:
            self.scroll.verticalScrollBar().setValue(card.y())
            self._set_active_nav(card_id)

    def _sync_nav(self, value):
        current = None
        for card_id, card in self.cards.items():
            if card.y() <= value + 40:
                current = card_id
        bar = self.scroll.verticalScrollBar()
        if value >= bar.maximum() and self.cards:
            current = list(self.cards)[-1]
        if current:
            self._set_active_nav(current)

    def _set_active_nav(self, card_id):
        self._active_nav = card_id
        for key, button in self.nav.items():
            active = key == card_id
            if button.property("active") != active:
                button.setProperty("active", active)
                button.style().unpolish(button)
                button.style().polish(button)

    def detach(self):
        if hasattr(self.runtime, "home_changed") and hasattr(self, "home_panel"):
            try:
                self.runtime.home_changed.disconnect(self.home_panel.render)
            except (RuntimeError, TypeError):
                pass
        if hasattr(self.runtime, "streamer_changed") and hasattr(self, "obs_panel"):
            for panel in (self.obs_panel, self.twitch_row):
                try:
                    self.runtime.streamer_changed.disconnect(panel.render)
                except (RuntimeError, TypeError):
                    pass
        if self.runtime is not None and hasattr(self, "captions_button"):
            try:
                self.runtime.captions_changed.disconnect(self._render_captions_button)
            except (RuntimeError, TypeError):
                pass
        if self.runtime is not None and hasattr(self, "clip_row"):
            try:
                self.runtime.clipboard_changed.disconnect(self._render_clip_now)
            except (RuntimeError, TypeError):
                pass
        if self.runtime is not None and hasattr(self, "today_label"):
            try:
                self.runtime.breaks_changed.disconnect(self._render_today)
            except (RuntimeError, TypeError):
                pass
        if self.runtime is not None and hasattr(self, "apps_holder"):
            try:
                self.runtime.notification_apps_changed.disconnect(self._render_apps)
            except (RuntimeError, TypeError):
                pass
        if hasattr(self, "_countdown_timer"):
            self._countdown_timer.stop()
            if self.runtime is not None:
                try:
                    self.runtime.timers_changed.disconnect(self._render_timers)
                except (RuntimeError, TypeError):
                    pass
        if self.runtime is not None and hasattr(self, "pc_label"):
            try:
                self.runtime.pc_status_changed.disconnect(self._show_pc_status)
            except (RuntimeError, TypeError):
                pass
        if self.runtime is not None and getattr(self.runtime, "test_sink", None) == self._test_sink:
            self.runtime.test_sink = None
        if self.runtime is not None and hasattr(self.runtime, "dictation_done") and hasattr(self, "last_label"):
            try:
                self.runtime.dictation_done.disconnect(self._show_last)
            except (RuntimeError, TypeError):
                pass
