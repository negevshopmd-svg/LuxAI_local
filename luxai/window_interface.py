"""Page navigation, translation, appearance and system tray controls."""

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from luxai.icons import icon, refresh_icons, set_button_icon
from luxai.settings_panel import SettingsPanel
from luxai.styles import build_styles, theme_colors
from luxai.ui_choices import PopupMenu
from luxai.ui_fonts import font_families, normalize_font_family, register_project_fonts
from luxai.ui_home import HomePage
from luxai.ui_i18n import normalize_language, set_ui_language, tr, translate_widgets
from luxai.ui_sidebar import NavigationSidebar
from luxai.ui_window_chrome import WindowChrome, WindowHeader


class ActivityStatus(QLabel):
    """Retain status diagnostics while presenting active work inside chat."""
    changed = Signal(str)

    def setText(self, text):
        value = str(text or "")
        super().setText(value)
        self.changed.emit(value)


class InterfaceMixin:
    def _build_window(self, playback_probe):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.sidebar = NavigationSidebar()
        self.sidebar.set_collapsed(self.cfg.get("ui_sidebar_collapsed", False))
        self.sidebar.collapsed_changed.connect(self._save_sidebar_state)
        self.sidebar.page_selected.connect(self.show_page)
        self.nav_buttons = self.sidebar.nav_buttons
        outer.addWidget(self.sidebar)

        content = QWidget()
        self.content_frame = content
        content.setObjectName("MainContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.header_title = QLabel("Jarvis   |   Главная")
        self.header_title.setObjectName("HeaderTitle")
        self.header_title.setStyleSheet("font-size:17px;font-weight:650;")
        self.mic_status = ActivityStatus("", self)
        self.mic_status.hide()
        self.mic_status.changed.connect(self._on_activity_status)
        self.header_mic_button = QPushButton()
        set_button_icon(self.header_mic_button, "mic" if self.cfg.get("microphone_enabled", True) else "mic-off", size=21)
        self.header_mic_button.setAccessibleName("Включить или выключить микрофон")
        self.header_mic_button.setObjectName("HeaderMic")
        self.header_mic_button.setFixedSize(42, 40)
        self.header_mic_button.setToolTip("Включить или выключить микрофон")
        self.header_mic_button.setCheckable(True)
        self.header_mic_button.setChecked(self.cfg.get("microphone_enabled", True))
        self.header_mic_button.clicked.connect(self.toggle_microphone_from_header)
        self.window_header = WindowHeader(self, self.header_title, self.header_mic_button, content)
        content_layout.addWidget(self.window_header)
        from luxai.ui_delayed_key import DelayedKeyBar
        self.delayed_key = DelayedKeyBar(self, content)
        content_layout.addWidget(self.delayed_key)

        page_area = QWidget()
        page_area.setObjectName("PageArea")
        page_area.setStyleSheet("QWidget#PageArea {background:transparent;}")
        page_layout = QVBoxLayout(page_area)
        page_layout.setContentsMargins(24, 12, 24, 18)
        self.pages = QStackedWidget()
        self.pages.setObjectName("MainPages")
        page_layout.addWidget(self.pages)
        content_layout.addWidget(page_area, 1)
        outer.addWidget(content, 1)

        self.build_home()
        self.build_commands()
        self.build_addons()
        self.build_chat()
        self.build_settings()
        self.build_extensions()
        self.home_page.detach_avatar(content)
        # Sample actual playback on the avatar's UI timer. Synthesis/downloads
        # and silent startup preparation must not look like audible speech.
        self.avatar.set_playback_probe(playback_probe)
        self._window_chrome = WindowChrome(self, self.window_header)
        content.installEventFilter(self)
        self.home_page.installEventFilter(self)
        self.home_page.hero_space.installEventFilter(self)
        self.home_page.controls_scroll.installEventFilter(self)
        self.home_page.controls_scroll.widget().installEventFilter(self)

    def _remember_window_state(self):
        """A move or resize: saved a second after the last one (a drag does not write on every pixel)."""
        timer = getattr(self, "_window_state_timer", None)
        if timer is not None and self.isVisible() and not self.isMinimized():
            timer.start()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._remember_window_state()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._remember_window_state()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._remember_window_state()
            if not self.isMinimized() and hasattr(self, "_mic_retry"):
                self._check_microphone(restored=True)

    def _save_window_state(self, *, now: bool = False):
        if self.isVisible() and not self.isMinimized():
            from luxai import window_state
            state = window_state.snapshot(self)  # read on the Qt thread; written on the worker
            self._window_state_writer.submit(lambda: window_state.write(state))
        if now:
            self._window_state_writer.wait(1.0)  # the writer can finish after the GUI closes

    def eventFilter(self, watched, event):
        if (event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest)
                and hasattr(self, "home_page")):
            self._update_home_backdrop()
        return super().eventFilter(watched, event)

    def _update_home_backdrop(self):
        if not hasattr(self, "home_page") or not hasattr(self, "window_header"):
            return
        content, home = self.content_frame, self.home_page
        # Keep the microphone above the cards, as in the reference. Other
        # pages use the same stable header alignment.
        width = min(490, max(350, (content.width() - 74) // 2))
        active = self.pages.currentWidget() is home
        if active and home.controls_scroll.widget().isVisible():
            width = home.controls_scroll.widget().width()
        elif not active:
            # Nested titles («Расширения | Plugin») need more room than Home.
            width = max(width, min(760, content.width() - 180))
        self.window_header.set_leading_width(width)
        if active:
            left = max(0, home.hero_space.mapTo(content, QPoint(0, 0)).x())
            home.avatar.setGeometry(left, 0, max(1, content.width() - left), content.height())
            home.avatar.lower()
        home.avatar.setVisible(active)

    def build_home(self):
        """Create the separate Luxify-inspired home widget."""
        self.home_page = HomePage(self.cfg)
        self.home_history = self.home_page.home_history
        self.home_prefix = self.home_page.home_prefix
        self.home_quiet = self.home_page.home_quiet
        self.home_avatar = self.home_page.home_avatar
        self.home_top = self.home_page.home_top
        self.volume = self.home_page.volume
        self.volume_label = self.home_page.volume_label
        self.avatar = self.home_page.avatar

        self.home_prefix.toggled.connect(self.sync_prefix)
        self.home_quiet.toggled.connect(self.sync_quiet)
        self.home_avatar.toggled.connect(self.sync_animation)
        self.home_top.toggled.connect(self.set_always_on_top)
        self.volume.valueChanged.connect(self.sync_volume)
        self.pages.addWidget(self.home_page)

    def _header_back(self):
        current = self.pages.currentWidget()
        if current is self.commands_page:
            self.commands_page.editor_back()
        elif current is self.chat_pages:
            view = self.chat_pages.currentWidget()
            if view is not self.chat_main and not view.go_back():
                self._return_to_chat()
        elif current is getattr(self, "extensions_page", None):
            self.extensions_page.go_back()
        elif current is getattr(self, "settings_panel", None):
            self.settings_panel.go_back()

    def _update_commands_header(self):
        """«‹ Jarvis | Команды | Новая команда» while a command is being edited."""
        if not hasattr(self, "commands_page") or self.pages.currentWidget() is not self.commands_page:
            return
        title = self.commands_page.editor_title()
        self.header_title.setText("Jarvis   |   " + tr("Команды") + (f"   |   {title}" if title else ""))
        if hasattr(self.window_header, "set_back_visible"):
            self.window_header.set_back_visible(bool(title))

    def _update_settings_header(self):
        """«‹ Jarvis | Настройки | Что нового» while that page is open (0.4.5r)."""
        if not hasattr(self, "settings_panel") or self.pages.currentWidget() is not self.settings_panel:
            return
        title = self.settings_panel.current_title()
        self.header_title.setText("Jarvis   |   " + tr("Настройки") + (f"   |   {title}" if title else ""))
        if hasattr(self, "window_header") and hasattr(self.window_header, "set_back_visible"):
            self.window_header.set_back_visible(bool(title))

    def _update_extensions_header(self):
        """«‹ Jarvis | Расширения | Plugin» while a plugin's settings are open."""
        if not hasattr(self, "extensions_page") or self.pages.currentWidget() is not self.extensions_page:
            return
        title = self.extensions_page.current_title()
        self.header_title.setText("Jarvis   |   " + tr("Расширения") + (f"   |   {title}" if title else ""))
        if hasattr(self, "window_header") and hasattr(self.window_header, "set_back_visible"):
            self.window_header.set_back_visible(bool(title))

    def build_settings(self):
        self.settings_panel = SettingsPanel(
            self.cfg,
            on_save=self.apply_settings,
            on_pick_model=self.pick_model,
            on_test_voice=self.preview_voice,
            on_test_online=self.test_online_api,
            on_install_local_ai=self.install_local_ai,
        )
        self.mic = self.settings_panel.mic
        self.prefix = self.settings_panel.prefix
        self.tts = self.settings_panel.tts
        self.prefix_text = self.settings_panel.prefix_text
        self.language = self.settings_panel.language
        self.model_label = self.settings_panel.model_label
        self.pages.addWidget(self.settings_panel)
        self.settings_panel.test_microphone.clicked.connect(self.test_microphone)
        self.settings_panel.restart_microphone.clicked.connect(self.restart_microphone)
        self.settings_panel.export_diagnostics.clicked.connect(self.export_diagnostics)
        self.settings_panel.updates.quit_requested.connect(self.quit_from_tray)
        self.settings_panel.title_changed.connect(lambda _title: self._update_settings_header())

    def apply_ui_language(self):
        """Change UI language in-place without touching the voice/Whisper language."""
        language = normalize_language(self.cfg.get("ui_language", "ru"))
        set_ui_language(language)
        self.sidebar.set_language(language)
        if getattr(self, "_tray_show_action", None) is not None:
            self._tray_show_action.setText(tr("Открыть Jarvis", language))
            self._tray_quit_action.setText(tr("Выход", language))
        self.commands_page.interface_language = language
        self.commands_page.refresh()
        translate_widgets(self, language)
        if hasattr(self, "attachment_tray"):
            self.attachment_tray.set_language(language)
        if hasattr(self, "permission_button"):
            self.permission_button.set_language(language)
        self.settings_panel.retranslate(language)
        if hasattr(self, "extensions_page"):
            self.extensions_page.set_language(language)
        self._refresh_history_colors()
        self._update_cloud_indicator()
        self._render_local_ai_status()
        self._render_voice_check()
        self.show_page(self.pages.currentIndex())
        if hasattr(self, "_audio_event"):
            self._on_audio_state(self._audio_event, self._audio_details)

    def show_page(self, index):
        # Do not drop pending edits when leaving Settings before debounce.
        if (index != 4 and hasattr(self, "settings_panel")
                and self.pages.currentWidget() is self.settings_panel):
            self.settings_panel.flush_auto_save()
        if self.pages.currentWidget() is getattr(self, "chat_pages", None):
            self._return_to_chat()
        self.pages.setCurrentIndex(index)
        # The header microphone switch belongs to Home only. Its checked
        # state and the background listener are not changed by navigation.
        self.window_header.set_microphone_visible(
            self.pages.currentWidget() is self.home_page
        )
        titles = ["Главная", "Команды", "Дополнения", "Jarvis AI", "Настройки", "Расширения"]
        self.header_title.setText("Jarvis   |   " + tr(titles[index]))
        if index == 5:
            self._update_extensions_header()
        elif index == 4 and hasattr(self, "settings_panel"):
            self._update_settings_header()
        elif index == 1 and hasattr(self, "_update_commands_header"):
            self._update_commands_header()
        elif hasattr(self.window_header, "set_back_visible"):
            self.window_header.set_back_visible(False)
        self.sidebar.set_active(index)
        self._update_home_backdrop()
        if hasattr(self, "window_header"):
            self.window_header.refresh_labels()
        if index == 2 and hasattr(self, "cloud_indicator"):
            self._update_cloud_indicator()
            self._refresh_local_ai_status()
            if not self._cloud_first_check_done:
                self._cloud_first_check_done = True
                self._start_cloud_check()

    def toggle_microphone_from_header(self, enabled):
        self.settings_panel.mic.setChecked(bool(enabled))
        self.apply_settings()

    def apply_appearance(self):
        """Apply the shared look to every page, including the separate home."""
        theme = self.cfg.get("ui_theme", "dark")
        background = self.cfg.get("ui_background")
        accent = theme_colors(theme, self.cfg.get("ui_accent", "#3978f6"), background)["accent"]
        app = QApplication.instance()
        # Audit 2 #49: «always on top», animations or transparency alone do not rebuild the style sheet
        # and walk every icon again; the full pass runs only when the look itself changed.
        look = (theme, accent, str(background or ""), str(self.cfg.get("ui_font_family", "Onest")))
        if look == getattr(self, "_applied_look", None):
            self._apply_window_options()
            return
        self._applied_look = look
        if app is not None:
            register_project_fonts()
            preference = normalize_font_family(self.cfg.get("ui_font_family", "Onest"))
            families = font_families(preference)
            if list(app.font().families()) != families:
                font = QFont(families[0], 10)
                font.setFamilies(families)
                app.setFont(font)
            styles = build_styles(theme, accent, background, font_family=preference)
            if app.styleSheet() != styles:
                app.setStyleSheet(styles)
        refresh_icons(self, theme, accent)
        if app is not None:
            for window in app.topLevelWidgets():
                if window is not self and window.isVisible():
                    refresh_icons(window, theme, accent)

        # SettingsPanel has a local frame style; keep it synchronized too.
        if hasattr(self, "settings_panel"):
            for section in self.settings_panel.sections:
                section.setStyleSheet("")
            self.settings_panel.set_theme(theme, accent, background)

        self.home_page.set_theme(theme, accent, background)
        if hasattr(self, "extensions_page"):
            self.extensions_page.set_theme(theme, accent, background)
        self.setWindowIcon(icon("jarvis", color=accent))
        if self.tray_icon:
            self.tray_icon.setIcon(icon("jarvis", color=accent))
        self._refresh_history_colors()
        self._apply_window_options()
        self._update_home_backdrop()

    def _apply_window_options(self):
        """Transparency, animations and «always on top» (cheap; no style rebuild)."""
        self.setWindowOpacity(max(0.65, 1.0 - float(self.cfg.get("ui_transparency", 0)) / 100))
        self.avatar.set_animated(bool(self.cfg.get("ui_animations", True)))
        on_top = bool(self.cfg.get("always_on_top", False))
        if bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) != on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
            if self.isVisible():
                self.show()

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(icon("jarvis"), self)
        self.tray_icon.setToolTip("Jarvis")
        menu = PopupMenu(self)
        show_action = QAction("Открыть Jarvis", self)
        show_action.setProperty("jarvisIcon", "app-window")
        show_action.setIcon(icon("app-window"))
        show_action.triggered.connect(self.show_from_tray)
        menu.addAction(show_action)
        quit_action = QAction("Выход", self)
        quit_action.setProperty("jarvisIcon", "log-out")
        quit_action.setIcon(icon("log-out"))
        quit_action.triggered.connect(self.quit_from_tray)
        menu.addAction(quit_action)
        self._tray_show_action = show_action
        self._tray_quit_action = quit_action
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(
            lambda reason: self.show_from_tray()
            if reason == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        if self.cfg.get("minimize_to_tray", False):
            self.tray_icon.show()

    def show_from_tray(self):
        if self._closed:
            return
        self._check_microphone(restored=True)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_from_tray(self):
        self._quitting = True
        self.close()

    def _quit_for_update(self):
        """The updater asked (0.4.4x): close like «Quit» in the tray — extensions stopped, settings flushed —
        instead of being terminated by «schtasks /End» about 0.35 s after WM_CLOSE. An open dialog (a
        confirmation, a message) is closed first: its own event loop would otherwise keep Jarvis running."""
        from luxai import quit_signal
        quit_signal.note("closing: the updater asked")
        if self.pending_confirmation_dialog is not None:
            self.pending_confirmation_result = False
        for _ in range(8):
            modal = QApplication.activeModalWidget()
            if modal is None:
                break
            if hasattr(modal, "reject"):
                modal.reject()
            else:
                modal.close()
        self.quit_from_tray()

    def sync_prefix(self, enabled):
        # Keep both controls synchronized without restarting/blocking the audio thread.
        if hasattr(self, "prefix") and self.prefix.isChecked() != enabled:
            self.prefix.blockSignals(True)
            self.prefix.setChecked(enabled)
            self.prefix.blockSignals(False)
        if hasattr(self, "home_prefix") and self.home_prefix.isChecked() != enabled:
            self.home_prefix.blockSignals(True)
            self.home_prefix.setChecked(enabled)
            self.home_prefix.blockSignals(False)
        if hasattr(self, "mic"):
            self.save_settings()
        if self.worker and self.worker.listener:
            self.worker.listener.prefix_enabled = bool(enabled)
            self.worker.listener.prefix = (self.cfg.get("wake_prefix", "Jarvis") or "Jarvis").strip().lower()

    def sync_volume(self, value):
        if hasattr(self, "volume_label"):
            self.volume_label.setText(f"{value}%")
        if hasattr(self, "settings_panel"):
            self.settings_panel.voice_volume.setValue(value)
            self.save_settings()

    def sync_animation(self, enabled):
        self.avatar.set_animated(enabled)
        if hasattr(self, "settings_panel"):
            self.settings_panel.animations.setChecked(enabled)
            self.save_settings()

    def sync_quiet(self, enabled):
        if hasattr(self, "tts"):
            self.tts.setChecked(not enabled)
        if hasattr(self, "mic"):
            self.save_settings()

    def set_always_on_top(self, enabled):
        self.settings_panel.on_top.setChecked(enabled)
        self.save_settings()
        self.apply_appearance()
