"""Jarvis application entry point, configuration, window wiring and lifecycle."""

import json
import queue
import shutil
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QSystemTrayIcon

from luxai.agent import LocalAgent
from luxai.api_providers import PROVIDERS
from luxai.command_registry import CommandRegistry
from luxai.command_wizard import CommandWizard
from luxai.config_schema import (
    _BOOL_FIELDS as _BOOL_FIELDS, _CHOICE_FIELDS as _CHOICE_FIELDS, _DICT_FIELDS as _DICT_FIELDS,
    _NUMBER_FIELDS as _NUMBER_FIELDS, _PHRASE_LIST_FIELDS as _PHRASE_LIST_FIELDS,
    _TEXT_FIELDS as _TEXT_FIELDS, validate_config,
)
from luxai.icons import icon, set_button_icon
from luxai.ocr_setup import ensure_tesseract
from luxai.online_agent import OnlinePlanner
from luxai.response_language import reply_language
from luxai.secure_keys import get_api_key, store_api_key
from luxai.styles import build_styles, theme_colors
from luxai.ui_dialogs import MessageBox as QMessageBox
from luxai.ui_fonts import register_project_fonts
from luxai.ui_i18n import get_ui_language, set_ui_language, tr
from luxai.voices import barge_in_ready as voice_output_playing
from luxai.window_agent import AgentMixin
from luxai.window_audio import (
    AudioDiagnosticsWorker as AudioDiagnosticsWorker, AudioMixin, VoiceWorker as VoiceWorker,
)
from luxai.window_chat import CHAT_HISTORY_LIMIT as CHAT_HISTORY_LIMIT, ChatMixin
from luxai.window_checks import ServiceChecksMixin, _api_connection_signature as _api_connection_signature
from luxai.window_commands import CommandEditorMixin
from luxai.window_common import _command_match_options as _command_match_options, card as card
from luxai.window_desktop import DesktopMixin
from luxai.window_discord import DiscordMixin
from luxai.window_interface import ActivityStatus as ActivityStatus, InterfaceMixin
from luxai.window_macros import MacroMixin
from luxai.window_requests import RequestMixin
from luxai.window_routing import RoutingMixin


BASE = Path(__file__).resolve().parent
CONFIG = BASE / "config.json"
CONFIG_PROBLEM = ""  # set when config.json had to be put aside (shown once in the chat)


def load_config():
    """Settings as a dict. A broken file or a non-object root (a list, null, a number) made the window
    crash on cfg.get or silently fall back to defaults and later overwrite a recoverable file
    (audit #11): it is copied aside first and the user is told where."""
    global CONFIG_PROBLEM
    if not CONFIG.exists():
        return {}
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            fixed = validate_config(data)
            if fixed:
                import datetime as _datetime
                backup = CONFIG.with_name(f"config.before-fix-{_datetime.datetime.now():%Y%m%d-%H%M%S}.json")
                try:
                    shutil.copy2(CONFIG, backup)
                    CONFIG_PROBLEM = f"corrected: {', '.join(fixed)}; original: {backup.name}"
                except OSError:
                    CONFIG_PROBLEM = f"corrected: {', '.join(fixed)}"
            return data
        reason = f"type {type(data).__name__}"
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        reason = type(exc).__name__
    import datetime as _datetime
    backup = CONFIG.with_name(f"config.broken-{_datetime.datetime.now():%Y%m%d-%H%M%S}.json")
    try:
        shutil.copy2(CONFIG, backup)
        CONFIG_PROBLEM = f"{reason}; copy: {backup.name}"
    except OSError:
        CONFIG_PROBLEM = reason
    return {}


def save_config(cfg):
    """Write preferences atomically, so an interrupted shutdown won't erase them."""
    from luxai.atomic_io import atomic_write_text
    atomic_write_text(CONFIG, json.dumps(cfg, ensure_ascii=False, indent=2))  # unique temp name (audit #12)


class MainWindow(
    AudioMixin, InterfaceMixin, CommandEditorMixin, ServiceChecksMixin,
    ChatMixin, RequestMixin, RoutingMixin, DesktopMixin,
    AgentMixin, MacroMixin, DiscordMixin, QMainWindow,
):
    """Connect the window features to one Qt owner and one command queue."""

    command_hotkey = Signal(str)
    quit_requested = Signal()  # 0.4.4x: the updater asks this Jarvis to close (luxai/quit_signal.py)
    show_requested = Signal()  # 0.4.4z: run_windows.bat clicked while this Jarvis already runs (e.g. in the tray)
    local_ai_checked = Signal()
    command_editor_plan_ready = Signal(object, object, str)
    attachment_reply_ready = Signal(int, object, str)
    online_plan_ready = Signal(str, object, int)
    local_reply_ready = Signal(str, str, int)
    api_test_result = Signal(str, bool, str, object)
    cloud_check_result = Signal(str, str, bool, str, object)
    tts_played = Signal(bool, int)
    voice_check_played = Signal(object, bool)
    wizard_plan_ready = Signal(str, object)
    macro_step_ready = Signal(int, bool, str, object)
    visual_step_ready = Signal(int, object, str, object)
    discord_draft_ready = Signal(int, object, str, object)
    discord_contact_prompt = Signal(object)
    discord_open_ready = Signal(int, object, str, object)
    research_notepad_ready = Signal(int, object, str, object)
    discord_send_ready = Signal(int, object, str, object)
    discord_review_ready = Signal(int, object, str, object)
    discord_mic_visual_ready = Signal(str, str)
    discord_headphones_ready = Signal(str, str)
    discord_audio_offline_ready = Signal(str, str, str)  # text, kind, answer ("" = state not readable)
    ocr_text_ready = Signal(str, str)  # recognised text, error
    admin_mode_done = Signal(bool, bool)  # requested state, Windows accepted it
    discord_call_ready = Signal(str, str)
    discord_quick_ready = Signal(str, str, str)
    steam_profile_ready = Signal(str, str)
    steam_game_ready = Signal(str, str, object)
    visual_reasoner_ready = Signal(str, str)
    adaptive_task_ready = Signal(str, str, object)
    adaptive_task_progress = Signal(str, str)
    direct_macro_ready = Signal(str, object, str, int)
    direct_task_ready = Signal(str, str, str)
    file_edit_ready = Signal(int, str, str, object)
    screen_inspection_ready = Signal(str, object, str)
    ocr_setup_ready = Signal(bool, str)
    selected_summary_ready = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint)
        self.setWindowTitle("Jarvis")
        self.setWindowIcon(icon("jarvis"))
        self.resize(1120, 720)
        self.setMinimumSize(900, 600)
        # 0.4.5a: where the window was and how big is kept (luxai/window_state.py); written a second after the
        # last move/resize on a worker, and once more on close.
        from luxai.background import LatestWorker
        self._window_state_writer = LatestWorker("JarvisWindowState", daemon=False)
        self._window_state_timer = QTimer(self)
        self._window_state_timer.setSingleShot(True)
        self._window_state_timer.setInterval(1000)
        self._window_state_timer.timeout.connect(self._save_window_state)
        self.cfg = load_config()
        set_ui_language(self.cfg.get("ui_language", "ru"))
        self.agent = LocalAgent(self.cfg)
        self.agent.use_file_memory(CONFIG.parent / ".luxai_data" / "last_file.json")
        self.command_registry = CommandRegistry()
        self.command_wizard = CommandWizard(
            self.command_registry, self.cfg.get("wake_prefix", "Jarvis"),
        )
        self.online_planner = OnlinePlanner(self.cfg)
        from luxai.personal_memory import PersonalMemory
        self.notebook = PersonalMemory(CONFIG.parent / ".luxai_data" / "personal_memory.json")
        self.agent.notebook = self.online_planner.notebook = self.notebook
        self._closed = False
        self.ocr_setup_ready.connect(self._on_ocr_setup_ready)
        self.admin_mode_done.connect(self._on_admin_mode_done)
        self._agent_init()
        self._desktop_init()
        self._macros_init()
        self._discord_init()
        self._commands_init()
        self._chat_init()
        self._requests_init()
        self._checks_init()
        self._audio_init()
        self.nav_buttons = []
        self.pending_confirmation_dialog = None
        self.pending_confirmation_result = None
        self._quitting = False
        self.tray_icon = None

        from luxai.keys import patch_pyautogui
        patch_pyautogui()  # Ctrl+C / Ctrl+V / letter keys work with any keyboard layout
        from luxai.scroll_assist import ScrollAssist
        ScrollAssist.install()  # middle-click autoscroll, drag-to-scroll, PageUp/PageDown
        self._build_window(voice_output_playing.is_set)
        self._setup_tray()
        self.apply_appearance()
        self.apply_ui_language()
        self.show_page(0)
        self.local_ai_checked.connect(self._refresh_local_ai_status)
        # Check cloud and local AI right after start, so «Дополнения» is green
        # without waiting for the first question.
        QTimer.singleShot(3000, self._startup_ai_checks)
        QTimer.singleShot(6000, self._refresh_autostart_entry)
        self.mic_status.setText(self._provider_status_text())
        self._on_audio_state("stopped", {})
        # Remember the last other foreground window while Jarvis is out of
        # focus; the screen panel itself must not become the click target.
        self._foreground_observer = QTimer(self)
        self._foreground_observer.setInterval(450)
        self._foreground_observer.timeout.connect(self._remember_external_window)
        # Audit 2 #42: Windows tells us when the active window changes (a WinEvent hook) instead of a
        # check twice a second for the whole session; the timer stays only as the fallback.
        if not self._install_foreground_hook():
            self._foreground_observer.start()
        self._remember_external_window()
        self._setup_command_triggers()

        if self.cfg.get("microphone_enabled", True):
            self.start_listener()
        # OCR is part of Jarvis. If Update.bat couldn't finish installing it
        # (offline Windows or locked directory), retry without freezing GUI.
        if sys.platform == "win32":
            threading.Thread(
                target=self._ocr_setup_worker, daemon=True,
                name="JarvisBundledOCR",
            ).start()
        QTimer.singleShot(0, self._restore_pending_adaptive_task)

    def _ocr_setup_worker(self):
        try:
            binary, _languages = ensure_tesseract(
                self.cfg.get("tesseract_path", "")
            )
            success, message = True, (
                f"Встроенный Tesseract OCR готов: rus + eng. "
                f"Файлы: {binary.parent}"
            )
        except Exception as exc:
            success, message = False, (
                "Встроенный OCR пока недоступен: " + str(exc)[:250]
            )
        if not self._closed:
            try:
                self.ocr_setup_ready.emit(success, message)
            except RuntimeError:
                pass

    def _on_ocr_setup_ready(self, success, message):
        if self._closed:
            return
        self._ocr_ready = bool(success)
        # Do not overwrite microphone/online command state mid-conversation.
        if not success and not self._processing:
            self.mic_status.setToolTip(message)

    def _save_sidebar_state(self, collapsed):
        """Persist navigation without committing unfinished settings/API drafts."""
        previous = self.cfg.get("ui_sidebar_collapsed", False)
        self.cfg["ui_sidebar_collapsed"] = bool(collapsed)
        try:
            save_config(self.cfg)
        except OSError:
            self.cfg["ui_sidebar_collapsed"] = previous
            self.sidebar.set_collapsed(previous)
            self.append_message("Jarvis", tr("Ошибка сохранения config.json."), "#a5b9dc")

    @Slot(str)
    def _on_command_hotkey(self, identifier):
        if not self._closed:
            self._trigger_engine.handle_hotkey(identifier)

    def build_extensions(self):
        """0.4.0 Extensions page (stack index 5) and its plugin runtime."""
        from luxai.extensions_catalog import normalize_state
        from luxai.extensions_runtime import ExtensionsRuntime
        from luxai.ui_extensions import ExtensionsPage
        state = normalize_state(self.cfg.get("extensions"))
        self.extensions_runtime = ExtensionsRuntime(self, self)
        self.extensions_runtime.notice.connect(
            lambda message: self.append_message("Jarvis", message, "#a5b9dc"))
        self.extensions_runtime.chat_reply.connect(self._on_extension_chat_reply)
        self.extensions_runtime.document_reply.connect(self._on_document_search_reply)
        self.extensions_page = ExtensionsPage(state, self.extensions_runtime)
        self.extensions_page.state_changed.connect(self._save_extensions)
        self.extensions_page.title_changed.connect(lambda _title: self._update_extensions_header())
        self.window_header.back_requested.connect(self._header_back)
        self.commands_page.editor_title_changed.connect(lambda _title: self._update_commands_header())
        self.pages.addWidget(self.extensions_page)
        self.extensions_runtime.apply(state)
        QTimer.singleShot(800, self._refresh_extension_errors)
        if CONFIG_PROBLEM:
            # audit #11: say that the settings file was unreadable and where its copy is.
            if CONFIG_PROBLEM.startswith("corrected:"):
                text = tr("В config.json были неверные значения — они заменены значениями по умолчанию: ")
            else:
                text = tr("config.json был повреждён — настройки сброшены, копия сохранена: ")
            QTimer.singleShot(1200, lambda: self.append_message("Jarvis", text + CONFIG_PROBLEM, "#a5b9dc"))

    def _save_extensions(self, state):
        """Persist only the extensions key; unrelated settings drafts stay untouched."""
        previous = self.cfg.get("extensions")
        self.cfg["extensions"] = state
        try:
            save_config(self.cfg)
        except OSError:
            if previous is None:
                self.cfg.pop("extensions", None)
            else:
                self.cfg["extensions"] = previous
            self.append_message("Jarvis", tr("Ошибка сохранения config.json."), "#a5b9dc")
            # audit 7 #14: the page must not keep showing «saved» values that were rolled back
            page = getattr(self, "extensions_page", None)
            if page is not None and hasattr(page, "report_save_failed"):
                page.report_save_failed(previous)
            return False
        self.extensions_runtime.apply(state)
        QTimer.singleShot(800, self._refresh_extension_errors)
        return True

    def _saved_command_matches(self, text):
        try:
            return bool(self.command_registry.match(text, self.cfg.get("wake_prefix", "Jarvis")))
        except Exception:
            return False

    def dictation_model(self):
        """Reuse the command listener's loaded Whisper model when available."""
        worker = getattr(self, "worker", None)
        listener = getattr(worker, "listener", None) if worker is not None and worker.isRunning() else None
        return getattr(listener, "model", None)

    def set_extension_enabled(self, plugin_id, enabled):
        """Turn a plugin on/off from code (e.g. «Показать субтитры»), saved like a click."""
        page = getattr(self, "extensions_page", None)
        if page is None or plugin_id not in page.state:
            return
        page.state[plugin_id]["enabled"] = bool(enabled)
        page._commit()

    def update_extension_setting(self, plugin_id, key, value):
        """Change one extension setting (e.g. by voice) through the page, so it is saved."""
        page = getattr(self, "extensions_page", None)
        if page is None or plugin_id not in page.state:
            return
        page.state[plugin_id]["settings"][key] = value
        view = getattr(page, "settings_view", None)
        if view is not None and view.plugin.id == plugin_id:
            view.external_update(key, value)
        page._commit()

    def save_extensions_meta(self) -> bool:
        """True when written; False lets the caller keep its «not saved yet» state (audit 5 #15)."""
        try:
            save_config(self.cfg)
        except OSError:
            return False
        return True

    def _refresh_extension_errors(self):
        if not self._closed and hasattr(self, "extensions_page"):
            self.extensions_page.set_hotkey_errors(self.extensions_runtime.errors)

    def save_settings(self, *_, allow_api_key=False):
        if not hasattr(self, "settings_panel"):
            return
        old_signature = self._cloud_applied_signature
        old_configuration = dict(self.cfg)
        self.cfg.update(self.settings_panel.collect())
        from luxai.ui_permissions import mode_after_settings, permission_mode
        self.cfg["permission_mode"] = mode_after_settings(permission_mode(old_configuration),
                                                          self.cfg.get("confirm_all_actions") is True)
        key_field = self.settings_panel.api_key_entry
        new_key = (key_field.text().strip() if allow_api_key
                   else self.settings_panel.api_key_ready_for_save())
        # 0.4.2r (audit #32): keys and config.json are saved together. A key that cannot be stored stops
        # everything (no settings written, fields kept); if config.json then fails, the keys go back to
        # their previous values, so a new key is never left paired with the old choices.
        stored = []  # (provider, previous SAVED key or "")
        from luxai.secure_keys import saved_api_key

        def undo_keys():
            """Put the saved keys back; an environment key is never written to disk (audit 2 #39)."""
            complete = True
            for provider_name, previous in reversed(stored):
                try:
                    if previous:
                        store_api_key(previous, provider_name)
                    else:
                        from luxai.secure_keys import clear_api_key
                        clear_api_key(provider_name)
                except Exception:
                    complete = False
            if not complete:
                self.append_message("Jarvis", tr("Не удалось вернуть прежний ключ API — проверьте ключи в настройках."),
                                    "#e5bd69")

        if new_key:
            try:
                provider = self.settings_panel.online_provider.currentData()
                # Recorded BEFORE writing: a failure after the file was replaced is undone too.
                stored.append((provider, saved_api_key(provider)))
                store_api_key(new_key, provider)
                if get_api_key(provider) != new_key:
                    raise OSError("API key could not be read back")
            except (ValueError, OSError, RuntimeError):
                undo_keys()
                # Never clear the text: the user must be able to retry.
                self.mic_status.setText(tr("Ошибка сохранения ключа API. Проверьте права Windows."))
                self.settings_panel.key_status.setText(
                    "Не удалось сохранить API-ключ. Поле не очищено; повторите сохранение."
                )
                self._cloud_verified_signature = None
                self.cfg = old_configuration
                self._update_cloud_indicator()
                return False
        fish_key = self.settings_panel.fish_key_ready_for_save()
        if fish_key:
            try:
                stored.append(("fish", saved_api_key("fish")))
                store_api_key(fish_key, "fish")
                if get_api_key("fish") != fish_key:
                    raise OSError("Fish Audio key could not be read back")
            except (ValueError, OSError, RuntimeError):
                undo_keys()
                self.cfg = old_configuration
                self.settings_panel.fish_key_save_failed()
                self.mic_status.setText(tr("Не удалось сохранить ключ Fish Audio. Поле не очищено; повторите сохранение."))
                self._update_cloud_indicator()
                return False
        try:
            # Audit 2 #8: ordinary commands call this with nothing changed — then nothing is written
            # (no fsync/retry on the UI thread). Changed settings and new keys are saved as before.
            if self.cfg != old_configuration or new_key or fish_key or not CONFIG.exists():
                save_config(self.cfg)
        except OSError:
            undo_keys()
            self.cfg = old_configuration
            message = tr("Ошибка сохранения config.json.")  # the keys were put back by undo_keys()
            self.mic_status.setText(message)
            self.append_message("Jarvis", message, "#a5b9dc")
            self._update_cloud_indicator()
            return False
        if new_key:
            key_field.clear()
            self.settings_panel.refresh_key_status()
        if fish_key:
            self.settings_panel.fish_api_key.clear()
            self.settings_panel.refresh_fish_key_status()
        # Audit 2 #46: one key read (DPAPI) for the whole save instead of three.
        new_signature = self._cloud_signature()
        if new_signature != old_signature:
            self._cloud_verified_signature = None
            self._cloud_probe_failed = False
            self._cloud_first_check_done = False
        self._update_cloud_indicator()
        if self.agent:
            self.agent.update_config(self.cfg)
        self.online_planner.update_config(self.cfg)
        if hasattr(self, "commands_page"):
            self.commands_page.set_context(self.online_planner, self.cfg)
        monitor = getattr(self, "_local_ai_monitor", None)
        if monitor is not None:
            from luxai.local_ai_status import configuration_signature
            if configuration_signature(self.cfg) != monitor.current.signature:
                self._refresh_local_ai_status()
        self._refresh_attachment_route()
        if new_signature != old_signature:
            self.online_planner.reset_connection_state()
        self._cloud_applied_signature = new_signature
        voice_fields = ("voice_engine", "voice_id", "voice_model_path", "fish_voice_id",
                        "voice_volume", "voice_speed", "language", "response_language")
        if fish_key or any(self.cfg.get(key) != old_configuration.get(key) for key in voice_fields):
            self._voice_check_token = None
            self._voice_check_state = "idle"
            self._render_voice_check()
        if hasattr(self, "command_wizard"):
            self.command_wizard.wake_prefix = self.cfg.get("wake_prefix", "Jarvis")
        if hasattr(self, "settings_panel"):
            self.settings_panel.mark_auto_saved()
        if hasattr(self, "permission_button"):
            self.permission_button.set_mode(self.cfg["permission_mode"])
        return True

    def _set_permission_mode(self, mode):
        """The chat picker changed how actions are confirmed: saved at once; the settings toggle follows."""
        from luxai.ui_permissions import permission_mode
        previous = {key: self.cfg[key] for key in ("permission_mode", "confirm_all_actions") if key in self.cfg}
        self.cfg["permission_mode"] = mode
        self.cfg["confirm_all_actions"] = mode == "ask"
        try:
            save_config(self.cfg)
        except OSError:
            for key in ("permission_mode", "confirm_all_actions"):
                self.cfg.pop(key, None)
            self.cfg.update(previous)
            self.permission_button.set_mode(permission_mode(self.cfg))
            self.append_message("Jarvis", tr("Ошибка сохранения config.json."), "#a5b9dc")
            return
        toggle = getattr(getattr(self, "settings_panel", None), "confirm", None)
        if toggle is not None:
            blocked = toggle.blockSignals(True)
            toggle.setChecked(mode == "ask")
            toggle.blockSignals(blocked)

    def _provider_status_text(self):
        """Show configuration state, not an unverified claim of API connectivity."""
        if self.online_planner.enabled():
            provider = self.cfg.get("online_provider", "openai")
            name = PROVIDERS.get(provider, {}).get("label", provider)
            lang = get_ui_language()
            return (f"Online AI configured: {name} → Windows (test key)" if lang == "en"
                    else f"AI online configurat: {name} → Windows (verifică cheia)" if lang == "ro"
                    else f"Онлайн-ИИ настроен: {name} → Windows (проверить ключ)")
        if self.cfg.get("online_agent_enabled", False):
            return tr("Онлайн-ИИ включён, но ключ выбранного провайдера не сохранён")
        return tr("Облачный ИИ выключен — локальный режим")

    def apply_settings(self, *_, allow_api_key=False):
        """Save settings and apply them to running services where supported."""
        old = dict(self.cfg)
        if self.save_settings(allow_api_key=allow_api_key) is False:
            return False
        appearance_defaults = {
            "ui_theme": "dark", "ui_accent": "#3978f6", "ui_transparency": 0,
            "ui_background": "",
            "ui_font_family": "Onest",
            "ui_animations": True, "always_on_top": False,
        }
        if any(old.get(name, default) != self.cfg.get(name, default)
               for name, default in appearance_defaults.items()):
            self.apply_appearance()
        if old.get("ui_language", "ru") != self.cfg.get("ui_language", "ru"):
            self.apply_ui_language()
        if old.get("run_as_admin", False) != self.cfg.get("run_as_admin", False):
            QTimer.singleShot(0, lambda: self._apply_admin_mode(self.cfg.get("run_as_admin", False)))
        if old.get("autostart_windows", False) != self.cfg.get("autostart_windows", False):
            self._set_autostart(self.cfg.get("autostart_windows", False))
        if hasattr(self, "home_prefix"):
            self.home_prefix.blockSignals(True)
            self.home_prefix.setChecked(self.cfg.get("prefix_enabled", False))
            self.home_prefix.blockSignals(False)
        if hasattr(self, "home_quiet"):
            self.home_quiet.blockSignals(True)
            self.home_quiet.setChecked(not self.cfg.get("tts_enabled", True))
            self.home_quiet.blockSignals(False)
        if hasattr(self, "home_top"):
            self.home_top.blockSignals(True)
            self.home_top.setChecked(self.cfg.get("always_on_top", False))
            self.home_top.blockSignals(False)
        if hasattr(self, "home_avatar"):
            self.home_avatar.blockSignals(True)
            self.home_avatar.setChecked(self.cfg.get("ui_animations", True))
            self.home_avatar.blockSignals(False)
        if hasattr(self, "volume"):
            self.volume.blockSignals(True)
            self.volume.setValue(int(self.cfg.get("voice_volume", 80)))
            self.volume.blockSignals(False)
            self.volume_label.setText(f"{self.volume.value()}%")
        if hasattr(self, "header_mic_button"):
            mic_enabled = self.cfg.get("microphone_enabled", True)
            self.header_mic_button.blockSignals(True)
            self.header_mic_button.setChecked(mic_enabled)
            set_button_icon(self.header_mic_button, "mic" if mic_enabled else "mic-off", size=21)
            self.header_mic_button.blockSignals(False)
        if self.tray_icon:
            if self.cfg.get("minimize_to_tray", False) and QSystemTrayIcon.isSystemTrayAvailable():
                self.tray_icon.show()
            else:
                self.tray_icon.hide()
        # Older configurations omit defaults. Saving an unrelated switch must
        # not reload Whisper or interrupt the first command after an upgrade.
        audio_defaults = {
            "language": "ru", "microphone_device": -1, "microphone_name": "", "microphone_hostapi": "",
            "microphone_sensitivity": 1.0, "speech_pause_seconds": 2.3, "fast_voice": True,
            "whisper_beam_size": 1, "whisper_model": "small", "whisper_model_path": "",
        }
        changed_audio = any(old.get(k, default) != self.cfg.get(k, default)
                            for k, default in audio_defaults.items())
        enabled = self.cfg.get("microphone_enabled", True)
        if changed_audio or old.get("microphone_enabled", True) != enabled:
            if not enabled:
                if self._pending_microphone_test is not None:
                    self._set_diagnostic_controls(True)
                self._pending_microphone_test = None
                self._probe_resume_listener = False
            self._listener_restart_pending = bool(enabled)
            self.stop_listener()
            if enabled:
                self.start_listener()
        elif self.worker and self.worker.listener:
            self.worker.listener.prefix_enabled = self.cfg.get("prefix_enabled", False)
            self.worker.listener.prefix = self.cfg.get("wake_prefix", "Jarvis")
        if self.worker and isinstance(getattr(self.worker, "cfg", None), dict):
            # These controls are read per audio callback and do not require
            # restarting the model or interrupting an utterance.
            self.worker.cfg.update({name: self.cfg.get(name, default) for name, default in (
                ("listen_mode", "always"), ("listen_hotkey", "ctrl+space"),
                ("command_stop_phrases", "стоп, stop, oprește"),
                ("wake_prefix", "Jarvis"), ("prefix_enabled", False),
            )})
        self.mic_status.setText(tr("Настройки сохранены.") + " " + self._provider_status_text())
        self._on_audio_state(self._audio_event, self._audio_details)
        return True

    def _apply_admin_mode(self, enabled):
        """Create/delete the «run as administrator» task; restart Jarvis with the rights.

        The Windows prompt can stay open for a long time: the wait runs on a worker thread and the
        switch is updated from the result (audit 2 #20), so the window keeps responding.
        """
        from luxai import admin_mode
        if sys.platform != "win32":
            return
        if getattr(self, "_admin_mode_busy", False):
            return
        self._admin_mode_busy = True

        def work():
            try:
                ok = admin_mode.enable(BASE) if enabled else admin_mode.disable(BASE)
            except Exception:
                ok = False
            self.admin_mode_done.emit(bool(enabled), bool(ok))

        threading.Thread(target=work, name="luxai-admin-mode", daemon=True).start()

    def _on_admin_mode_done(self, enabled, ok):
        from luxai import admin_mode
        self._admin_mode_busy = False
        if self._closed:
            return
        if not ok:
            # The Windows prompt was declined: show the switch as it really is
            # (switch first, then save directly — never ask again in a loop).
            actual = admin_mode.task_exists(BASE)
            if hasattr(self, "settings_panel"):
                self.settings_panel.run_as_admin.blockSignals(True)
                self.settings_panel.run_as_admin.setChecked(actual)
                self.settings_panel.run_as_admin.blockSignals(False)
            self.cfg["run_as_admin"] = actual
            try:
                save_config(self.cfg)
            except OSError:
                pass
            QMessageBox.warning(self, "Jarvis", tr("Windows не разрешил изменить запуск от имени администратора."))
            return
        if self.cfg.get("autostart_windows", False):
            self._set_autostart(True)  # the autostart now starts Jarvis the same way
        if enabled and not admin_mode.is_admin():
            answer = QMessageBox.question(
                self, "Jarvis", tr("Готово. Перезапустить Jarvis с правами администратора сейчас?"))
            if answer == QMessageBox.StandardButton.Yes and admin_mode.run_task(BASE):
                self._quitting = True
                QTimer.singleShot(300, QApplication.instance().quit)

    def _refresh_autostart_entry(self):
        """An existing Windows autostart entry starts Jarvis the current way (Jarvis.exe).

        Audit 2 #5: the entry is per installation («LuxAI_Jarvis_<id>»); the old shared «LuxAI_Jarvis»
        entry is migrated only when it starts THIS folder, never when it belongs to another copy.
        """
        if sys.platform != "win32" or self._closed:
            return
        from luxai.admin_mode import LEGACY_RUN_VALUE, autostart_command, autostart_value_is_ours, run_value_name
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
                try:
                    current, _kind = winreg.QueryValueEx(key, run_value_name(BASE))
                except OSError:
                    current, _kind = winreg.QueryValueEx(key, LEGACY_RUN_VALUE)
                    if not autostart_value_is_ours(str(current), BASE):
                        return  # another installation's autostart
                    current = None  # ours under the old name: rewrite under the new one
        except OSError:
            return  # autostart is off
        if current is None or str(current) != autostart_command(BASE):
            self._set_autostart(True)

    def _set_autostart(self, enabled):
        if sys.platform != "win32":
            return
        from luxai.admin_mode import LEGACY_RUN_VALUE, autostart_command, autostart_value_is_ours, run_value_name
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                try:
                    legacy, _kind = winreg.QueryValueEx(key, LEGACY_RUN_VALUE)
                    if autostart_value_is_ours(str(legacy), BASE):
                        winreg.DeleteValue(key, LEGACY_RUN_VALUE)  # this folder's old shared entry
                except OSError:
                    pass
                if enabled:
                    # Jarvis.exe (name and icon in Task Manager), or this folder's
                    # «administrator» task when that mode is on.
                    winreg.SetValueEx(key, run_value_name(BASE), 0, winreg.REG_SZ, autostart_command(BASE))
                else:
                    try:
                        winreg.DeleteValue(key, run_value_name(BASE))
                    except FileNotFoundError:
                        pass
        except Exception as exc:
            QMessageBox.warning(self, tr("Автозапуск"), tr("Не удалось изменить автозапуск: {0}").format(exc))

    def install_local_ai(self):
        """Explicit opt-in: install official prebuilt CPU backend in this .venv."""
        def feedback(message):
            self.mic_status.setText(message)
            self.append_message("Jarvis", message, "#a5b9dc")

        if sys.platform != "win32":
            feedback("This installer is supported only on Windows.")
            return
        import subprocess
        script = BASE / "install_local_ai.bat"
        if not script.is_file():
            feedback("install_local_ai.bat missing. Run Update.bat.")
            return
        try:
            subprocess.Popen(
                ["cmd.exe", "/c", str(script)], cwd=str(BASE),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            feedback(
                "Installing GGUF support in a separate console. Refresh models after completion."
            )
        except OSError as error:
            feedback(
                f"Could not launch local AI installer: {type(error).__name__}"
            )

    def pick_model(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Выберите модель GGUF"), "", tr("Модели GGUF (*.gguf)"))
        if path:
            self.cfg["llm_model_path"] = str(Path(path).resolve())
            panel = self.settings_panel
            index = panel.model_select.findData(self.cfg["llm_model_path"])
            if index < 0:
                panel.model_select.addItem(Path(path).name + " (" + tr("внешняя модель") + ")", self.cfg["llm_model_path"])
                index = panel.model_select.count() - 1
            panel.model_select.setCurrentIndex(index)
            self.save_settings()
            self.mic_status.setText(tr("Модель выбрана. Локальный движок подготавливается автоматически."))

    def confirm_action(self, description, *, force=False):
        # Ordinary app launches, documents, sites, text and hotkeys execute
        # immediately. Previous config.json files used
        # confirm_desktop_actions=True by default; ignore that legacy option
        # so users don't inherit endless prompts after the upgrade.
        # Explicit risky operations still present a dialog even when the
        # general confirmation toggle is disabled.
        risk = "⚠" in str(description)
        # 0.4.4v: the chat picker's mode. Full access asks nothing for what was started on this PC (each such
        # action is written into the chat); a Telegram command still asks on the PC for its ⚠ steps.
        from luxai.ui_permissions import needs_confirmation, permission_mode, ran_without_asking
        mode = permission_mode(self.cfg)
        queue = getattr(self, "_command_queue", None) or ()
        remote = isinstance(queue[0] if queue else None, dict) and bool(queue[0].get("origin"))
        if not needs_confirmation(mode, risky=risk, force=force, remote=remote):
            if mode == "full" and (risk or force):
                self.append_message("Jarvis", ran_without_asking(description, reply_language(self.cfg)), "#e5a46b")
            return True
        if getattr(self, "pending_confirmation_dialog", None) is not None:
            return False  # do not replace a live decision inside its modal event loop
        dialog = QMessageBox(self)
        accent = theme_colors(self.cfg.get("ui_theme", "dark"), self.cfg.get("ui_accent", "#3978f6"))["accent"]
        dialog.setIconPixmap(icon("circle-alert" if risk else "circle-help", color="#e5bd69" if risk else accent).pixmap(40, 40))
        display_description = str(description)
        if display_description.startswith("⚠"):
            display_description = display_description[1:].lstrip()
        dialog.setWindowTitle(tr("Подтвердите действие"))
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(tr("Джарвис хочет выполнить действие:") + "\n\n" + display_description
                       + "\n\n" + tr("Скажите «да» или «нет», либо нажмите кнопку."))
        dialog.setInformativeText(tr("Голосовое подтверждение доступно, пока микрофон включён."))
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.button(QMessageBox.StandardButton.Yes).setText(tr("Да"))
        dialog.button(QMessageBox.StandardButton.No).setText(tr("Нет"))
        set_button_icon(dialog.button(QMessageBox.StandardButton.Yes), "check", role="success")
        set_button_icon(dialog.button(QMessageBox.StandardButton.No), "x", role="muted")
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        self.pending_confirmation_dialog = dialog
        self.pending_confirmation_result = None
        seconds = max(5, min(180, int(self.cfg.get("confirmation_timeout", 30))))
        QTimer.singleShot(seconds * 1000, lambda: dialog.reject()
                          if self.pending_confirmation_dialog is dialog and dialog.isVisible() else None)
        runtime = getattr(self, "extensions_runtime", None)
        question = None
        approved = False
        try:
            if remote and runtime is not None and getattr(self, "_processing", False):
                question = runtime.ask_pc_action(queue[0], dialog, description, seconds)
            clicked = dialog.exec()
            approved = (self.pending_confirmation_result if self.pending_confirmation_result is not None
                        else clicked == QMessageBox.StandardButton.Yes)
            return approved
        finally:
            self.pending_confirmation_dialog = None
            self.pending_confirmation_result = None
            if question is not None:
                runtime.finish_pc_question(question, approved)

    def closeEvent(self, event):
        if self._closed:
            # A slow audio worker signals finished and asks us to close again.
            # Settings, extensions and queued speech must only be stopped once.
            self._finish_close(event)
            return
        # Auto-save has a short debounce while typing. Flush before both a
        # real close and minimize-to-tray so the final change survives.
        if hasattr(self, "settings_panel"):
            self.settings_panel.flush_auto_save()
        if getattr(self, "_window_state_timer", None) is not None:
            self._window_state_timer.stop()
            self._save_window_state(now=True)  # 0.4.5a: where it was, for the next start
        if (
            not self._quitting
            and self.cfg.get("minimize_to_tray", False)
            and self.tray_icon
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            self.hide()
            event.ignore()
            return
        if self.tray_icon:
            self.tray_icon.hide()
        self._closed = True
        if getattr(self, "_owns_event_loop", False):
            from luxai import quit_signal
            quit_signal.begin_shutdown(BASE)
        self.delayed_key.clear()
        self._remove_foreground_hook()
        if getattr(self, "_local_ai_monitor", None) is not None:
            self._local_ai_monitor.close()
        self._attachment_token += 1
        if hasattr(self, "_trigger_timer"):
            self._trigger_timer.stop()
            self._hotkey_listener.stop()
        if getattr(self, "extensions_runtime", None) is not None:
            self.extensions_runtime.stop()
        if getattr(self, "_adaptive_runtime", None):
            self._adaptive_runtime.cancel_event.set()
        self.stop_speaking()
        try:
            self._speech_queue.put_nowait(None)
        except queue.Full:
            pass
        self._listener_restart_pending = False
        self.stop_listener()
        self._finish_close(event)

    def _finish_close(self, event):
        diagnostic_busy = self.audio_diagnostics_worker is not None and self.audio_diagnostics_worker.isRunning()
        if (self.worker is not None and self.worker.isRunning()) or diagnostic_busy:
            # Do not destroy a running Qt thread when closing the window.
            self._pending_close = True
            self.hide()
            event.ignore()
            return
        self._pending_close = False
        self._window_state_writer.close()
        event.accept()
        # Qt does not emit lastWindowClosed for an already hidden window.
        # Exit explicitly for a tray quit or a deferred microphone shutdown,
        # only when this window owns the desktop application's event loop.
        if getattr(self, "_owns_event_loop", False):
            QApplication.exit(0)

def load_project_font():
    """Register the bundled assets/fonts faces before building the UI."""
    return register_project_fonts()

def _offscreen_font_dir():
    """Audit 8 #25: the «offscreen» platform (tests, screenshots) looks for fonts in PySide6's own folder, which
    the wheel does not ship, and warns «Cannot find font directory». It is pointed at the Windows fonts. The
    normal Windows platform reads the system fonts itself and is not touched."""
    import os
    if os.environ.get("QT_QPA_PLATFORM", "").startswith("offscreen") and not os.environ.get("QT_QPA_FONTDIR"):
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        if fonts.is_dir():
            os.environ["QT_QPA_FONTDIR"] = str(fonts)


def main():
    # Older Windows autostart entries can still invoke main.py directly.
    # The helper schedules once per process, including the normal launcher.
    from luxai.local_ai_setup import start_background_setup
    start_background_setup()
    if sys.platform == "win32":
        # Give the taskbar its own identity instead of grouping with Python.
        try:
            import ctypes
            identify = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
            identify.argtypes = [ctypes.c_wchar_p]
            identify.restype = ctypes.c_long
            identify("LuxAI.Jarvis.Desktop")
        except (AttributeError, OSError):
            pass
    _offscreen_font_dir()
    app = QApplication(sys.argv)
    load_project_font()
    app.setWindowIcon(icon("jarvis"))
    app.setStyle("Fusion")
    app.setFont(QFont("Onest", 10))
    app.setStyleSheet(build_styles())
    window = MainWindow()
    window._owns_event_loop = True
    from luxai import window_state
    window_state.restore(window)  # 0.4.5a: where it was (only when that place is still on a screen)
    window.show()
    _listen_for_quit_requests(window)
    result = app.exec()
    # 0.4.4z: the window is gone; the process may not linger without it (luxai/quit_signal.exit_watchdog)
    from luxai import quit_signal
    quit_signal.exit_watchdog()
    return result


def _listen_for_quit_requests(window):
    """0.4.4x: the updater sets this folder's quit event instead of terminating Jarvis (luxai/quit_signal.py)."""
    from luxai import quit_signal
    handle = quit_signal.create(BASE)
    if not handle:
        return
    window._quit_event = handle  # kept for the life of the process: closing it would remove the name
    window.quit_requested.connect(window._quit_for_update)
    quit_signal.watch(handle, window.quit_requested.emit)
    shown = quit_signal.create(BASE, "show")
    if shown:
        window._show_event = shown
        window.show_requested.connect(window.show_from_tray)
        quit_signal.watch(shown, window.show_requested.emit)


if __name__ == "__main__":
    # A direct «python main.py» (old autostart entries) goes through the same checks as
    # run_windows.bat: one instance per folder, no start during an update (audit 2 #25).
    import launch_windows
    sys.exit(launch_windows.main())
