import re
import sys, json, html
import queue
import shutil
import threading
import hashlib
from pathlib import Path
from luxai.ui_choices import PopupMenu
from PySide6.QtCore import QEvent, QPoint, Qt, QThread, Signal, QTimer, Slot
from PySide6.QtGui import QFont, QAction
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTextEdit, QFileDialog, QMessageBox,
    QStackedWidget, QFrame, QSizePolicy, QSystemTrayIcon, QScrollArea
)
from luxai.ui_dialogs import MessageBox as QMessageBox  # noqa: E402,F811  0.4.5n: Jarvis cards, not Windows dialogs

from luxai.agent import LocalAgent
from luxai.voice import VoiceListener, speak
from luxai.voices import (
    stop_speaking as stop_voice_output, warm_up_voice,
    barge_in_ready as voice_output_playing,
)
from luxai.voice_rules import is_stop_speech_command, is_hallucinated_outro
from luxai.listening_controls import capture_allowed, mode_control
from luxai.dictation import DICTATION_ACTIVE
from luxai.screen import capture_screen, read_screen_text
from luxai.settings_panel import SettingsPanel
from luxai.ui_home import HomePage
from luxai.ui_sidebar import NavigationSidebar
from luxai.ui_window_chrome import WindowHeader, WindowChrome
from luxai.styles import build_styles, theme_colors
from luxai.ui_fonts import font_families, normalize_font_family, register_project_fonts
from luxai.icons import icon, refresh_icons, set_button_icon, set_label_icon
from luxai.ui_i18n import get_ui_language, set_ui_language, translate_widgets, tr, normalize_language, chat_author, is_user_author
from luxai.response_language import reply_language
from luxai.online_agent import OnlinePlanner
from luxai.secure_keys import store_api_key, get_api_key, key_storage_status
from luxai.api_verification import check_api_key_detailed
from luxai.cloud_status import cloud_status_text
from luxai.api_providers import PROVIDERS
from luxai.command_registry import CommandRegistry, checked_command
from luxai.ui_commands import CommandsPage
from luxai.command_wizard import CommandWizard, is_create_command_request
from luxai.discord_research import (
    detect_research_dm_request, prepare_discord_draft, submit_discord_draft,
)
from luxai.discord_screen_review import (
    detect_discord_screen_review, looks_like_discord_screen_review,
    run_discord_screen_review,
)
from luxai.macro_planner import needs_live_macro_planning
from luxai.action_catalog import describe_step
from luxai.visual_click import (
    capture_window, find_visual_target, click_visual_target, parse_click_target,
)
from luxai.intent_routing import is_operational_request, routine_reply, suspicious_completion_reply
from luxai.ocr_setup import ensure_tesseract
from luxai.websites import website_plan
from luxai.voice_files import parse_open_user_file
from luxai.voice_shortcuts import keyboard_action_plan, command_capabilities_reply
from luxai.voice_actions import parse_action_sequence
from luxai.selection import (
    selected_text_intent, copy_selected_text, finish_selected_copy,
    extractive_fallback,
)
from luxai.screen_interact import (
    _foreground_hwnd, _valid_external_window,
    is_screen_inspection_request, button_choice,
    inspect_screen_buttons, click_inspected_button,
)
from luxai.ui_screen_assist import ScreenAssistDialog
from luxai.weather_service import is_weather_question, get_weather_report
from luxai.voice_desktop import (
    is_dictation_start, is_dictation_stop, dictation_text,
    wants_screen_read, wants_discord_mic_mute, wants_discord_mic_visual_click,
    read_screen_locally,
)
from luxai.desktop_actions import _type_unicode_windows
from luxai.win32 import get_user32

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "config.json"


def _command_match_options(config):
    """Forward nondefault recognition preferences without redundant arguments."""
    sensitivity = config.get("recognition_sensitivity", 100)
    paraphrases = config.get("understand_paraphrases", False)
    return ({"sensitivity": sensitivity, "paraphrases": paraphrases}
            if sensitivity != 100 or paraphrases else {})


CONFIG_PROBLEM = ""  # set when config.json had to be put aside (shown once in the chat)
CHAT_HISTORY_LIMIT = 400  # messages kept on screen (audit 2 #28)

from luxai.config_schema import (  # noqa: E402,F401 — the rules live there (audit 8 #12)
    _BOOL_FIELDS, _CHOICE_FIELDS, _DICT_FIELDS, _NUMBER_FIELDS, _PHRASE_LIST_FIELDS, _TEXT_FIELDS, validate_config,
)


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


def _api_connection_signature(settings, key):
    """Identify the exact credentials and generation destination being tested."""
    provider = settings.get("online_provider", "openai")
    values = [provider, str(settings.get("online_model", "")).strip(),
              str(settings.get("online_custom_url", "")).strip() if provider == "custom" else "",
              key]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode("utf-8")).hexdigest()

def card():
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(13)
    return frame, layout


class ActivityStatus(QLabel):
    """Retain status diagnostics while presenting active work inside chat."""
    changed = Signal(str)

    def setText(self, text):
        value = str(text or "")
        super().setText(value)
        self.changed.emit(value)

class VoiceWorker(QThread):
    transcript = Signal(str)
    status = Signal(str)
    state = Signal(str, object)
    level = Signal(float)
    def __init__(self, cfg, registry=None):
        super().__init__()
        self.cfg = cfg
        self.registry = registry  # 0.4.4c: a whole known command is run at the first short pause
        self.listener = None

    def _early_accept(self, text):
        if not self.cfg.get("early_commands", True):
            return False
        from luxai.early_command import complete
        return complete(text, self.registry, self.cfg.get("wake_prefix", "Jarvis"), _command_match_options(self.cfg),
                        prefix_required=bool(self.cfg.get("prefix_enabled", False)))

    def stop_capture(self):
        if self.listener is not None:
            self.listener.stop()

    def run(self):
        failed = False
        try:
            from luxai.voice import ModelLoadError
            if self.isInterruptionRequested():
                return
            model_choice = self.cfg.get("whisper_model_path") or self.cfg.get("whisper_model") or "small"
            params = {
                "prefix_enabled": self.cfg.get("prefix_enabled", False),
                "prefix": self.cfg.get("wake_prefix", "Jarvis"),
                "language": self.cfg.get("language", "auto"),
                "microphone_device": self.cfg.get("microphone_device", -1),
                "beam_size": self.cfg.get("whisper_beam_size", 1),
                "microphone_name": self.cfg.get("microphone_name", ""),
                "microphone_hostapi": self.cfg.get("microphone_hostapi", ""),
                "sensitivity": self.cfg.get("microphone_sensitivity", 1.0),
                "speech_pause": self.cfg.get("speech_pause_seconds", 2.3),
                "status_callback": lambda event, details: self.state.emit(event, details),
                "level_callback": self.level.emit,
                # Smart dictation closes this gate: dictated words are not commands.
                "capture_allowed": lambda: capture_allowed(self.cfg) and not DICTATION_ACTIVE.is_set(),
                "preserve_interrupt_text": True,
                "early_accept": self._early_accept,
                "interrupt_predicate": lambda text: (
                    is_stop_speech_command(text) or mode_control(text, self.cfg) == "stop"
                ),
            }
            try:
                self.listener = VoiceListener(model_path=model_choice, **params)
            except ModelLoadError as exc:
                if str(model_choice) == "small" or self.isInterruptionRequested():
                    raise
                self.status.emit(
                    f"Whisper {model_choice} unavailable ({type(exc).__name__}); trying small..."
                )
                self.listener = VoiceListener(model_path="small", **params)
            if self.isInterruptionRequested():
                self.listener.stop()
                return
            for text in self.listener.listen():
                if self.isInterruptionRequested():
                    break
                if text:
                    self.transcript.emit(text)
        except Exception as e:
            failed = True
            self.status.emit(f"Microfon/Whisper: {e}")
            self.state.emit("error", {"message": str(e)})
        finally:
            if self.listener:
                self.listener.stop()
            if not failed:
                self.state.emit("stopped", {})


class AudioDiagnosticsWorker(QThread):
    completed = Signal(dict)
    level = Signal(float)

    def __init__(self, config, probe=False):
        super().__init__()
        self.config = dict(config)
        self.probe = probe
        self.stop_event = threading.Event()

    def stop_capture(self):
        self.stop_event.set()

    def run(self):
        try:
            from luxai.diagnostics import collect_diagnostics, microphone_probe
            report = collect_diagnostics(self.config)
            if self.probe and not self.stop_event.is_set():
                report["microphone_probe"] = microphone_probe(
                    device=self.config.get("microphone_device", -1),
                    microphone_name=self.config.get("microphone_name", ""),
                    microphone_hostapi=self.config.get("microphone_hostapi", ""),
                    duration=4.0, level_callback=self.level.emit, stop_event=self.stop_event,
                )
            self.completed.emit(report)
        except Exception as exc:
            self.completed.emit({"error": type(exc).__name__})

class MainWindow(QMainWindow):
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
        self.online_plan_ready.connect(self._on_online_plan)
        self.direct_task_ready.connect(self._on_direct_task_ready)
        self.file_edit_ready.connect(self._on_file_edit_ready)
        self.steam_game_ready.connect(self._on_steam_game_ready)
        self.screen_inspection_ready.connect(self._on_screen_inspection_ready)
        self.ocr_setup_ready.connect(self._on_ocr_setup_ready)
        self.selected_summary_ready.connect(self._on_selected_summary_ready)
        self.macro_step_ready.connect(self._on_macro_step_ready)
        self.visual_step_ready.connect(self._on_visual_step_ready)
        self.discord_draft_ready.connect(self._on_discord_draft_ready)
        self.discord_contact_prompt.connect(self._on_discord_contact_prompt)
        self.discord_open_ready.connect(self._on_discord_open_ready)
        self.research_notepad_ready.connect(self._on_research_notepad_ready)
        self.discord_send_ready.connect(self._on_discord_send_ready)
        self.discord_review_ready.connect(self._on_discord_review_ready)
        self.discord_mic_visual_ready.connect(self._on_discord_mic_visual_ready)
        self.discord_audio_offline_ready.connect(self._on_discord_audio_offline_ready)
        self.ocr_text_ready.connect(self._on_ocr_text_ready)
        self.admin_mode_done.connect(self._on_admin_mode_done)
        self.discord_headphones_ready.connect(self._on_discord_headphones_ready)
        self.discord_call_ready.connect(self._on_discord_call_ready)
        self.discord_quick_ready.connect(self._on_discord_quick_ready)
        self.steam_profile_ready.connect(self._on_steam_profile_ready)
        self.visual_reasoner_ready.connect(self._on_visual_reasoner_ready)
        self.adaptive_task_ready.connect(self._on_adaptive_task_ready)
        self.adaptive_task_progress.connect(self._on_adaptive_progress)
        self.direct_macro_ready.connect(self._on_direct_macro_ready)
        self.wizard_plan_ready.connect(self._on_wizard_plan)
        self.local_reply_ready.connect(self._on_local_reply)
        self.api_test_result.connect(self._on_api_test_result)
        self.cloud_check_result.connect(self._on_cloud_check_result)
        self.tts_played.connect(self._on_tts_played)
        self.voice_check_played.connect(self._on_voice_check_played)
        self._voice_check_token = None
        self._voice_check_state = "idle"
        self.command_editor_plan_ready.connect(self._on_editor_plan_ready)
        self.attachment_reply_ready.connect(self._on_attachment_reply)
        self._attachment_token = 0
        self._attachment_active = None
        self._command_generation = 0
        self._command_queue = []
        self._active_text = None
        self._processing = False
        self.dictation_active = False
        self._screen_snapshot = None
        self._pending_screen_click = None
        self._screen_dialog = None
        self._last_external_hwnd = 0
        self._last_visual_goal = None
        self._last_visual_goal_at = 0.0
        self._adaptive_token = None
        self._adaptive_runtime = None
        self._pending_agent_task = None
        self._pending_discord_message = None
        self._current_route = ""
        self._closed = False
        self._api_test_running = False
        self._api_test_requested_model = None
        self._api_test_requested_key = None
        self._api_test_requested_signature = None
        self._cloud_probe_signature = None
        self._cloud_verified_signature = None
        self._cloud_probe_failed = False
        self._cloud_probe_message = ""
        self._cloud_probe_running = False
        self._local_ai_probe_running = False
        self._cloud_first_check_done = False
        self._cloud_applied_signature = self._cloud_signature()
        self._speech_queue = queue.Queue(maxsize=8)
        self._speech_generation = 0
        self._speech_thread = threading.Thread(target=self._speech_loop, daemon=True, name="JarvisSpeech")
        self._speech_thread.start()
        self.worker = None
        self.audio_diagnostics_worker = None
        self._pending_microphone_test = None
        self._probe_resume_listener = False
        self._audio_event = "stopped"
        self._audio_details = {}
        self._last_microphone_probe = None
        self.history = []
        self.nav_buttons = []
        self.pending_confirmation_dialog = None
        self.pending_confirmation_result = None
        self._quitting = False
        self.tray_icon = None

        from luxai.keys import patch_pyautogui
        patch_pyautogui()  # Ctrl+C / Ctrl+V / letter keys work with any keyboard layout
        from luxai.scroll_assist import ScrollAssist
        ScrollAssist.install()  # middle-click autoscroll, drag-to-scroll, PageUp/PageDown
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
        self.avatar.set_playback_probe(voice_output_playing.is_set)
        self._window_chrome = WindowChrome(self, self.window_header)
        content.installEventFilter(self)
        self.home_page.installEventFilter(self)
        self.home_page.hero_space.installEventFilter(self)
        self.home_page.controls_scroll.installEventFilter(self)
        self.home_page.controls_scroll.widget().installEventFilter(self)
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

    def _ocr_setup_worker(self):
        try:
            binary, languages = ensure_tesseract(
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

    def build_commands(self):
        """Show editable built-in and learned commands instead of only history."""
        self.commands_page = CommandsPage(self.command_registry)
        self.commands_page.run_requested.connect(self.run_saved_command)
        self.commands_page.run_entry_requested.connect(
            lambda entry: self.run_command_entry({**entry, "enabled": True}))
        self.commands_page.ai_requested.connect(self._generate_editor_actions)
        self.commands_page.set_context(self.online_planner, self.cfg)
        self.commands_page.voice_create_requested.connect(self.start_voice_command_wizard)
        self.commands_page.chat_requested.connect(lambda: self.show_page(3))
        self.pages.addWidget(self.commands_page)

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

    def _wizard_response(self, message):
        if not message:
            return
        self.append_message("Jarvis", message, "#a5b9dc")
        self.mic_status.setText(tr("Создание голосовой команды"))
        if self.cfg.get("tts_enabled", True):
            self._queue_speech(message, self.cfg.get("language", "ru"))

    def start_voice_command_wizard(self):
        if self.command_wizard.active:
            self._wizard_response("Команда уже создаётся. Продолжите или скажите «отмена».")
            return
        self.command_wizard.wake_prefix = self.cfg.get("wake_prefix", "Jarvis")
        self._wizard_response(self.command_wizard.start())

    def _wizard_handle_answer(self, text):
        response, online_description, saved = self.command_wizard.feed(text)
        self._wizard_response(response)
        if saved:
            self.commands_page.refresh()
        if online_description:
            if self.online_planner.enabled():
                history = tuple()
                threading.Thread(
                    target=self._wizard_online_thread,
                    args=(online_description, history),
                    daemon=True, name="JarvisVoiceCommandPlanner",
                ).start()
            else:
                response, _ = self.command_wizard.accept_online_plan(None)
                self._wizard_response(response)

    def _wizard_online_thread(self, description, history):
        try:
            proposal = self.online_planner.plan_macro(description)
        except Exception:
            proposal = None
        if not self._closed:
            try:
                self.wizard_plan_ready.emit(description, proposal)
            except RuntimeError:
                pass

    def _on_wizard_plan(self, description, plan):
        if self._closed or not self.command_wizard.active:
            return
        if self.command_wizard.stage != "online" or self.command_wizard.description != description:
            return
        response, _ = self.command_wizard.accept_online_plan(
            plan, error=self.online_planner.last_error if plan is None else ""
        )
        self._wizard_response(response)

    def run_saved_command(self, entry):
        self.run_command_entry(entry)

    def _report_missed_schedules(self, missed):
        """Scheduled commands that came due while the PC slept or Jarvis was closed: said, never run late."""
        if self._closed or not missed:
            return
        lines = ", ".join(f"«{title}» ({due:%d.%m %H:%M})" for title, due in missed[:8])
        if len(missed) > 8:
            lines += f" +{len(missed) - 8}"
        text = {
            "ru": "Пока компьютер спал или Jarvis был закрыт, пропущены команды по расписанию (не запущены позже): ",
            "en": "While the PC slept or Jarvis was closed, these scheduled commands were missed (not run late): ",
            "ro": "Cât timp PC-ul a dormit sau Jarvis a fost închis, aceste comenzi programate au fost ratate "
                  "(nu au rulat mai târziu): ",
        }[reply_language(self.cfg)]
        self.append_message("Jarvis", text + lines, "#a5b9dc")

    def run_command_entry(self, entry, *, triggered=False, origin=None):
        """Manual/global triggers execute the validated entry, independent of voice.

        ``origin`` marks a remote start (PC Control / Telegram): the page is
        not switched, the result is reported back and an "ask before run"
        confirmation already given in Telegram is honoured.
        """
        if self._closed or not isinstance(entry, dict) or entry.get("enabled") is False:
            return False
        try:
            verified = checked_command(entry, builtin=bool(entry.get("builtin")))
        except (ValueError, TypeError) as exc:
            self.append_message("Jarvis", tr("Недопустимая команда:") + " " + str(exc), "#a5b9dc")
            return False
        if len(self._command_queue) >= 8:
            self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
            return False
        if origin is None:
            self.show_page(3)
        text = (verified.get("phrases") or [verified["title"]])[0]
        self.append_message("Telegram" if origin else "Tu", verified["title"], "#79a6ff")
        group = {"parts": [text], "saved_entry": verified,
                 "triggered_id": verified["id"] if (triggered or origin) else "",
                 "answers": [], "routes": [], "original_text": text}
        if origin is not None:
            group["origin"] = dict(origin)
            group["remote_confirmed"] = bool(origin.get("confirmed"))
        self._command_queue.append(group)
        self._dispatch_command()
        return True

    def run_remote_text(self, text, *, origin):
        """0.4.4g PC Control: the owner's Telegram text, run as if typed in Jarvis's chat; the answer goes back.

        Every command group this text queues carries ``origin`` (its result is reported to Telegram when it ends).
        A reply given at once (timers, small talk, a question Jarvis asks) is collected and sent back right away.
        ``remote_confirmed`` is never set here: ⚠ steps still ask on the PC.
        """
        text = str(text or "").strip()
        if self._closed or not text:
            return False
        if len(self._command_queue) >= 8:
            return False
        before = list(self._command_queue)
        replies = []
        self.append_message("Telegram", text, "#79a6ff")  # the user's own message: not an answer to send back
        self._remote_text_replies = replies
        try:
            self.run_command(text)
        finally:
            self._remote_text_replies = None
        queued = [group for group in self._command_queue if not any(group is old for old in before)]
        for group in queued:
            group["origin"] = dict(origin)
        if queued:
            # Dispatch only after the remote permission boundary and reply address are attached.
            self._dispatch_command()
        elif getattr(self, "extensions_runtime", None) is not None:
            self.extensions_runtime.remote_command_finished(dict(origin), "\n".join(replies).strip(), ok=True)
        return True

    def _setup_command_triggers(self):
        from luxai.command_triggers import CommandTriggerEngine, WindowsHotkeyListener
        self._trigger_engine = CommandTriggerEngine(
            self.command_registry, lambda entry: self.run_command_entry(entry, triggered=True),
            on_missed=self._report_missed_schedules)
        self._hotkey_listener = WindowsHotkeyListener(self.command_hotkey.emit)
        self.command_hotkey.connect(self._on_command_hotkey)
        self._trigger_timer = QTimer(self)
        self._trigger_timer.setInterval(1000)
        self._trigger_timer.timeout.connect(self._poll_command_triggers)
        self._last_trigger_errors = ()
        self.commands_page.changed.connect(self._configure_command_triggers)
        self._configure_command_triggers()

    @Slot(str)
    def _on_command_hotkey(self, identifier):
        if not self._closed:
            self._trigger_engine.handle_hotkey(identifier)

    def _configure_command_triggers(self):
        entries = self.command_registry.entries()
        self._hotkey_listener.sync(entries)
        active = any(item.get("enabled") and any(item.get(key) for key in ("hotkey", "schedule", "event"))
                     for item in entries)
        # Hotkeys arrive through their own listener: the 1 s polling runs only for schedules and
        # events (audit 2 #26). One check still runs now to report hotkeys that could not be registered.
        polled = any(item.get("enabled") and any(item.get(key) for key in ("schedule", "event")) for item in entries)
        self._trigger_timer.start() if polled else self._trigger_timer.stop()
        if active:
            self._poll_command_triggers()
        runtime = getattr(self, "extensions_runtime", None)
        if runtime is not None:
            # audit 8 #14: a command can take a plugin's shortcut (or free it): its card shows that
            QTimer.singleShot(600, lambda: (runtime._collect_hotkey_errors(), self._refresh_extension_errors()))

    def _poll_command_triggers(self):
        if self._closed:
            return
        try:
            self._trigger_engine.poll()
            self.commands_page.setToolTip(str(getattr(self._trigger_engine, "last_error", "") or ""))
            errors = tuple(sorted(getattr(self._hotkey_listener, "errors", {}).items()))
            if errors and errors != self._last_trigger_errors:
                self.append_message("Jarvis", tr("Не удалось включить горячую клавишу:")
                                    + "\n" + "\n".join(tr(value) for _, value in errors), "#a5b9dc")
            self._last_trigger_errors = errors
        except (OSError, RuntimeError, ValueError) as exc:
            self.commands_page.setToolTip(tr("Ошибка проверки запуска команд:") + " " + str(exc))

    def _generate_editor_actions(self, description, editor):
        config = dict(self.cfg)
        def work():
            planner = OnlinePlanner(config)
            try:
                plan = planner.plan_macro(description) if planner.enabled() else None
                error = planner.last_error or tr("Настройте облачный AI в настройках.") if plan is None else ""
            except Exception as exc:
                plan, error = None, self._error_message(exc)
            if not self._closed:
                self.command_editor_plan_ready.emit(editor, plan, error)
        threading.Thread(target=work, daemon=True, name="JarvisCommandEditorAI").start()

    def _on_editor_plan_ready(self, editor, plan, error):
        from shiboken6 import isValid
        if not self._closed and isValid(editor) and editor.isVisible():
            editor.apply_ai_result(plan, error)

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

    def build_addons(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Дополнения")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        desc = QLabel("Инструменты, доступные локально на этом компьютере.")
        desc.setObjectName("Muted")
        layout.addWidget(desc)
        def add_ai_header(box, indicator, action_name, callback):
            row = QHBoxLayout()
            row.setSpacing(12)
            indicator.setWordWrap(True)
            row.addWidget(indicator, 1)
            button = QPushButton("Перепроверить")
            button.setToolTip(action_name)
            button.setAccessibleName(action_name)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_icon(button, "refresh-cw", size=15)
            button.clicked.connect(callback)
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            box.addLayout(row)
            return button

        cloud_frame, cloud_box = card()
        self.cloud_indicator = QLabel("●  Облачный AI: не проверен")
        self.cloud_indicator.setObjectName("CloudAIStatus")
        self.cloud_indicator.setStyleSheet("color:#c6a35f;font-size:15px;font-weight:650;")
        self.cloud_check_button = add_ai_header(
            cloud_box, self.cloud_indicator, "Перепроверить облачный AI",
            lambda: self._start_cloud_check(force=True),
        )
        self.cloud_details = QLabel("Ключ и связь с API будут проверены через выбранный провайдер.")
        self.cloud_details.setWordWrap(True)
        self.cloud_details.setObjectName("Muted")
        cloud_box.addWidget(self.cloud_details)
        layout.addWidget(cloud_frame)
        self._update_cloud_indicator()
        local_frame, local_box = card()
        self.local_ai_indicator = QLabel()
        self.local_ai_indicator.setObjectName("LocalAIStatus")
        self.local_ai_check_button = add_ai_header(
            local_box, self.local_ai_indicator, "Перепроверить локальный AI",
            lambda: self._start_local_ai_check(force=True),
        )
        self.local_ai_details = QLabel()
        self.local_ai_details.setObjectName("Muted")
        self.local_ai_details.setWordWrap(True)
        local_box.addWidget(self.local_ai_details)
        layout.addWidget(local_frame)
        from luxai.local_ai_status import LocalAIStatusMonitor
        self._local_ai_monitor = LocalAIStatusMonitor(lambda: dict(self.cfg), parent=page)
        self._local_ai_monitor.changed.connect(self._render_local_ai_status)
        self._local_ai_monitor.watch(local_frame)
        self._render_local_ai_status()
        voice_frame, voice_box = card()
        self.voice_check_title = QLabel()
        self.voice_check_title.setWordWrap(True)
        self.voice_check_title.setProperty("i18n_skip", True)
        voice_box.addWidget(self.voice_check_title)
        self.voice_check_details = QLabel()
        self.voice_check_details.setObjectName("Muted")
        self.voice_check_details.setWordWrap(True)
        self.voice_check_details.setProperty("i18n_skip", True)
        voice_box.addWidget(self.voice_check_details)
        self.voice_check_button = QPushButton("Проверить голос")
        self.voice_check_button.setObjectName("Primary")
        set_button_icon(self.voice_check_button, "volume-2", role="white")
        self.voice_check_button.clicked.connect(self._start_voice_check)
        voice_box.addWidget(self.voice_check_button)
        layout.addWidget(voice_frame)
        self._render_voice_check()
        layout.addStretch()
        self.pages.addWidget(page)

    def _startup_ai_checks(self):
        if self._closed:
            return
        self._report_damaged_data()
        if not self._cloud_first_check_done:
            self._cloud_first_check_done = True
            self._start_cloud_check()
        self._start_local_ai_check()

    _LOCAL_AI_RECHECK_STATES = {"available", "success", "error"}

    def _start_local_ai_check(self, force=False):
        if self._closed or self._local_ai_probe_running:
            return
        config = dict(self.cfg)
        self._local_ai_probe_running = True
        self._render_local_ai_status()

        def local_check():
            """One tiny real reply from the selected GGUF model (isolated process)."""
            try:
                from luxai.local_ai_status import inspect_local_ai
                from luxai.local_models import resolve_model_path
                eligible = MainWindow._LOCAL_AI_RECHECK_STATES if force else {"available"}
                if inspect_local_ai(config).state not in eligible:
                    return
                model = resolve_model_path(config.get("llm_model_path", ""))
                if model is None:
                    return
                from luxai.gguf_backend import IsolatedGGUF
                worker = IsolatedGGUF(str(model))
                self.local_ai_checked.emit()  # show «working» while it loads
                worker.create_chat_completion(
                    messages=[{"role": "user", "content": "Ответь одним словом: да"}],
                    max_tokens=4, temperature=0.0)
            except Exception:
                pass  # the status shows the failure; Jarvis keeps running
            finally:
                self._local_ai_probe_running = False
                if not self._closed:
                    try:
                        self.local_ai_checked.emit()
                    except RuntimeError:
                        pass

        threading.Thread(target=local_check, daemon=True, name="JarvisLocalAICheck").start()

    def _refresh_local_ai_status(self):
        monitor = getattr(self, "_local_ai_monitor", None)
        if monitor is not None:
            monitor.refresh()

    def _render_local_ai_status(self, state=None):
        from luxai.local_ai_status import LocalAIStatus, status_text
        monitor = getattr(self, "_local_ai_monitor", None)
        if monitor is None:
            return
        state = state or monitor.current
        can_recheck = state.state in self._LOCAL_AI_RECHECK_STATES
        self.local_ai_check_button.setEnabled(can_recheck and not self._local_ai_probe_running)
        if can_recheck and self._local_ai_probe_running:
            state = LocalAIStatus("working", state.signature)
        title, detail = status_text(state)
        self.local_ai_indicator.setText(tr(title))
        self.local_ai_details.setText(tr(detail))
        color = {"success": "#32b87a", "error": "#d86b68", "invalid_model": "#d86b68",
                 "disabled": "#98a3b4", "working": "#6f9df5"}.get(state.state, "#c6a35f")
        self.local_ai_indicator.setStyleSheet(f"color:{color};font-size:15px;font-weight:650;")

    def build_chat(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Jarvis")
        title.setObjectName("PageTitle")
        heading = QHBoxLayout()
        heading.addWidget(title, 1)
        self.memory_center = QPushButton("Память AI")
        set_button_icon(self.memory_center, "brain-circuit")
        self.memory_center.clicked.connect(lambda: self._show_memory())
        heading.addWidget(self.memory_center)
        self.file_center = QPushButton("Файлы и копии")
        set_button_icon(self.file_center, "folder-open")
        self.file_center.clicked.connect(lambda: self._show_file_center())
        heading.addWidget(self.file_center)
        layout.addLayout(heading)
        subtitle = QLabel("Общение с локальным помощником. Ваши модели и настройки остаются на компьютере.")
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)
        frame, box = card()
        frame.setObjectName("ChatHistoryFrame")
        self.log = QTextEdit()
        self.log.setObjectName("ChatTranscript")
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Jarvis появится здесь после первого сообщения.")
        box.addWidget(self.log, 1)
        self.chat_activity = QLabel()
        self.chat_activity.setObjectName("TaskActivity")
        self.chat_activity.setTextFormat(Qt.TextFormat.PlainText)
        self.chat_activity.setWordWrap(True)
        self.chat_activity.hide()
        box.addWidget(self.chat_activity)
        self.attachment_edits = QScrollArea()
        self.attachment_edits.setObjectName("AttachmentEdits")
        self.attachment_edits.setWidgetResizable(True)
        self.attachment_edits.setFrameShape(QFrame.Shape.NoFrame)
        self.attachment_edits.setMaximumHeight(144)
        edit_panel = QWidget()
        self.attachment_edit_layout = QVBoxLayout(edit_panel)
        self.attachment_edit_layout.setContentsMargins(0, 0, 0, 0)
        self.attachment_edits.setWidget(edit_panel)
        self.attachment_edits.hide()
        box.addWidget(self.attachment_edits)
        from luxai.ui_attachments import AttachmentTray
        self.attachment_tray = AttachmentTray(self)
        self.attachment_tray.add_requested.connect(self._pick_chat_attachments)
        self.attachment_tray.error.connect(
            lambda message: self.append_message("Jarvis", message, "#a5b9dc"))
        self.attachment_tray.loading_changed.connect(self._attachment_loading_changed)
        self.attachment_tray.changed.connect(self._refresh_attachment_route)
        self._attachment_dialogs = []
        # Compact ChatGPT-style composer with a growing multiline prompt and
        # bottom toolbar. Keep the existing file routing and send handlers.
        from luxai.ui_chat_composer import ChatPromptEdit
        composer = QFrame()
        composer.setObjectName("ChatComposer")
        self.chat_composer = composer
        composer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(13, 9, 12, 8)
        composer_layout.setSpacing(1)
        # Attachment cards appear ABOVE the prompt text (ChatGPT layout),
        # while the +/send actions stay BELOW it in AttachmentTray.
        self.attachment_tray.layout().removeWidget(self.attachment_tray.files)
        self.attachment_tray.files.setParent(composer)
        composer_layout.addWidget(self.attachment_tray.files)
        self.command = ChatPromptEdit()
        self.command.returnPressed.connect(self.submit_command)
        self._pasted_attachment_batch = ()
        self.command.paths_pasted.connect(self._paste_chat_attachments)
        self.command.attachment_error.connect(self.attachment_tray.error.emit)
        self.attachment_tray.loading_changed.connect(self._finish_pasted_attachment_load)
        composer_layout.addWidget(self.command)
        composer_layout.addWidget(self.attachment_tray)
        # 0.4.4v: how actions are confirmed (ask / confirm for me / full access), right after «+»
        from luxai.ui_permissions import PermissionButton, permission_mode
        self.permission_button = PermissionButton(permission_mode(self.cfg))
        self.permission_button.mode_changed.connect(self._set_permission_mode)
        self.attachment_tray.controls.insertWidget(1, self.permission_button)
        # 0.4.5c: «/» in the message field opens Jarvis' slash commands (luxai/ui_slash.py)
        from luxai.ui_slash import SlashController
        self.slash = SlashController(self.command, composer, self, lambda: self.cfg.get("ui_language"))
        self.slash.chosen.connect(self._run_slash)
        # 0.4.5b: Ctrl+U in the chat = «Add files or photos» (as shown in the + menu)
        from PySide6.QtGui import QKeySequence, QShortcut
        from luxai.ui_attach_menu import FILES_SHORTCUT
        attach_shortcut = QShortcut(QKeySequence(FILES_SHORTCUT), composer)
        attach_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        attach_shortcut.activated.connect(self._pick_chat_files)
        self._attach_shortcut = attach_shortcut
        self.cancel_attachment = QPushButton(tr("Отменить чтение"))
        set_button_icon(self.cancel_attachment, "x")
        self.cancel_attachment.clicked.connect(lambda: self.run_command("cancel task"))
        self.cancel_attachment.hide()
        self.attachment_tray.controls.addWidget(self.cancel_attachment)
        self.send = QPushButton("↑")
        self.send.setObjectName("ChatSendButton")
        self.send.setToolTip(tr("Отправить"))
        self.send.setFixedSize(36, 36)
        self.send.clicked.connect(self.submit_command)
        self.attachment_tray.controls.addWidget(self.send)
        # 0.4.5e: a quick label above the chat bar's buttons while the mouse is on them («Add» over «+»)
        from luxai.ui_hover_hint import HoverHint

        def word(ru, en, ro):
            return lambda: {"ru": ru, "en": en, "ro": ro}[normalize_language(get_ui_language())]
        self._hover_hints = [
            HoverHint(self.attachment_tray.add_button, word("Добавить", "Add", "Adaugă")),
            HoverHint(self.send, word("Отправить", "Send", "Trimite")),
            HoverHint(self.permission_button, word("Изменить разрешения", "Change permissions",
                                                   "Schimbă permisiunile")),
        ]
        layout.addWidget(frame, 1)
        # The composer is a separate surface beneath the chat history, not a
        # second nested card inside the history container.
        layout.addWidget(composer, 0)
        # Keep the transcript, draft and attachments alive beneath the AI tools.
        self.chat_pages = QStackedWidget()
        self.chat_pages.setObjectName("AIViews")
        self.chat_main = page
        self.chat_pages.addWidget(page)
        self.pages.addWidget(self.chat_pages)
        self._refresh_attachment_route()

    def _paste_chat_attachments(self, paths):
        """Read pasted files through the same bounded snapshot loader as +."""
        paths = tuple(str(path) for path in paths)
        try:
            accepted = self.attachment_tray.add_paths(paths)
        except Exception as exc:
            self.command.release_pasted_files(paths)
            self.attachment_tray.error.emit(str(exc))
            return
        if accepted:
            self._pasted_attachment_batch = paths
        else:
            # An occupied loader may still own a different pasted-image batch.
            self.command.release_pasted_files(paths)

    def _finish_pasted_attachment_load(self, loading):
        if not loading and self._pasted_attachment_batch:
            paths, self._pasted_attachment_batch = self._pasted_attachment_batch, ()
            self.command.release_pasted_files(paths)

    def _pick_chat_attachments(self):
        """«+» offers files or a whole folder — a rounded card above the button (0.4.5b, luxai/ui_attach_menu.py)."""
        from luxai.ui_attach_menu import AttachMenu
        menu = AttachMenu(None, self)
        # the file dialog opens once the card is gone (never from inside the closing popup)
        menu.chosen.connect(lambda key: QTimer.singleShot(0, lambda: self._attach_menu_chosen(key)))
        self._attach_menu = menu
        menu.show_above(self.attachment_tray.add_button)

    def _open_chat_view(self, view, title):
        from PySide6.QtGui import QKeySequence, QShortcut
        self._return_to_chat()
        self.chat_pages.addWidget(view)
        self.chat_pages.setCurrentWidget(view)
        self.header_title.setText("Jarvis   |   " + tr("Jarvis AI") + "   |   " + tr(title))
        self.window_header.set_back_visible(True)
        back = QShortcut(QKeySequence(Qt.Key.Key_Escape), view)
        back.activated.connect(self._header_back)

    def _return_to_chat(self):
        view = self.chat_pages.currentWidget()
        if view is self.chat_main:
            return
        self.chat_pages.setCurrentWidget(self.chat_main)
        self.chat_pages.removeWidget(view)
        view.deleteLater()
        self.header_title.setText("Jarvis   |   " + tr("Jarvis AI"))
        self.window_header.set_back_visible(False)
        self.command.setFocus()

    def _show_memory(self):
        from luxai.ui_memory import MemoryCenter
        view = MemoryCenter(self.notebook, self._task_memory(), self)
        view.resumed.connect(self._return_to_chat)
        self._open_chat_view(view, "Память")

    def resume_saved_task(self, task_id):
        from luxai.desktop_agent import DesktopRuntime
        if self._closed or self._processing or getattr(self, "_pending_discord_message", None):
            return False
        pending = getattr(self, "_pending_agent_task", None)
        if pending and pending["task_id"] != task_id:
            return False
        memory = self._task_memory()
        task = memory.get_task(task_id)
        if not task:
            raise ValueError("Unknown task")
        runtime = DesktopRuntime(task["goal"], self.online_planner, self.cfg,
                                 preferred_hwnd=getattr(self, "_last_external_hwnd", 0))
        if task["state"] == "waiting":
            question = task.get("checkpoint", {}).get("pending_question")
            if not question:
                raise ValueError("Missing question")
            if not pending:
                runtime.restore_checkpoint(task["checkpoint"])
                self._pending_agent_task = {"task_id": task_id, "runtime": runtime}
                self._adaptive_runtime = runtime
            self.append_message("Jarvis", question, "#a5b9dc")
            self.mic_status.setText(question)
            return True
        if pending or self._command_queue:
            return False
        memory.reopen(task_id)
        self._command_queue.append({
            "parts": [task["goal"]], "answers": [], "routes": [], "original_text": task["goal"],
            "adaptive_resume": {"runtime": runtime, "task_id": task_id, "clarification": None},
        })
        self._dispatch_command()
        return True

    def _show_file_center(self):
        from luxai.ui_file_center import FileCenter
        self._open_chat_view(FileCenter(self.agent, self), "Файлы и копии")

    def _attach_menu_chosen(self, key):
        if key == "folder":
            folder = QFileDialog.getExistingDirectory(self, tr("Добавить папку"), "")
            if folder:
                self.attachment_tray.add_paths([folder])
        elif key == "files":
            self._pick_chat_files()
        elif key == "slash" and getattr(self, "slash", None) is not None:
            self.slash.start()

    def _slash_handlers(self):
        """0.4.5c: what each «/command» does — only things Jarvis already does (luxai/ui_slash.py)."""
        def runtime(method):
            def call():
                engine = getattr(self, "extensions_runtime", None)
                answer = getattr(engine, method)() if engine is not None else None
                if isinstance(answer, str) and answer.strip():
                    self.append_message("Jarvis", answer, "#a5b9dc")
            return call

        def toggle(widget):
            return lambda: widget.setChecked(not widget.isChecked())

        def permission(mode):
            return lambda: self.permission_button._choose(mode)

        from luxai.ui_slash import help_text
        return {
            "help": lambda: self.append_message("Jarvis", help_text(), "#a5b9dc"),
            "clear": self.log.clear,
            "cancel": lambda: self.run_command("cancel task"),
            "mic": lambda: self.toggle_microphone_from_header(not self.settings_panel.mic.isChecked()),
            "quiet": toggle(self.home_quiet),
            "screenshot": self.screen_action,
            "ocr": self.ocr_action,
            "captions": runtime("toggle_captions"),
            "notes": runtime("toggle_meeting"),
            "home": lambda: self.show_page(0),
            "commands": lambda: self.show_page(1),
            "extensions": lambda: self.show_page(5),
            "settings": lambda: self.show_page(4),
            "ask": permission("ask"),
            "auto": permission("auto"),
            "full": permission("full"),
            "restart-mic": self.restart_microphone,
            "diagnostics": self.export_diagnostics,
            "quit": self.quit_from_tray,
        }

    def _run_slash(self, name):
        handler = self._slash_handlers().get(name)
        if handler is not None:
            handler()

    def _pick_chat_files(self):
        chosen, _ = QFileDialog.getOpenFileNames(
            self, tr("Добавить фотографии и файлы"), "",
            tr("Фотографии и документы") + " (*.png *.jpg *.jpeg *.webp *.txt *.md *.csv *.json *.py *.js *.html *.css *.xml *.yaml *.yml *.log *.pdf *.docx *.xlsx *.pptx);;"
            + tr("Все файлы") + " (*)")
        if chosen:
            self.attachment_tray.add_paths(chosen)

    def _attachment_loading_changed(self, loading):
        self.send.setEnabled(not loading)

    def _refresh_attachment_route(self):
        if hasattr(self, "attachment_tray"):
            self.attachment_tray.set_delivery_mode(self.online_planner.enabled())

    def _start_attachment_chat(self, text, attachments, *, config=None, allow_cloud=None, office_kind=None):
        from luxai.attachment_chat import respond_to_attachments
        self._attachment_token += 1
        token = self._attachment_token
        self._attachment_active = (token, text)
        self.cancel_attachment.show()
        config = dict(self.cfg) if config is None else dict(config)
        if allow_cloud is None:
            allow_cloud = self.online_planner.enabled()
        self.mic_status.setText(tr("Готовлю черновик Office…" if office_kind else "Читаю прикреплённые файлы…"))
        options = {"office_kind": office_kind} if office_kind else {}

        def work():
            try:
                result = respond_to_attachments(OnlinePlanner(config), LocalAgent(config),
                                                text, tuple(attachments), allow_cloud=allow_cloud, **options)
                error = ""
            except Exception as exc:
                result, error = None, self._error_message(exc)
            if not self._closed:
                self.attachment_reply_ready.emit(token, result, error)
        threading.Thread(target=work, daemon=True, name="JarvisAttachmentChat").start()

    def _on_attachment_reply(self, token, result, error):
        if self._closed or not self._attachment_active or token != self._attachment_active[0]:
            return
        _, text = self._attachment_active
        self._attachment_active = None
        self.cancel_attachment.hide()
        while self.attachment_edit_layout.count():
            item = self.attachment_edit_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if result is not None:
            self._current_route = "cloud: файлы" if result.source == "cloud" else "локальные файлы"
            for proposal in result.edits:
                name = proposal.attachment.name
                self._add_attachment_review(tr("Просмотреть изменения:") + " " + name, name,
                                            lambda edit=proposal: self._preview_attachment_edit(edit))
            draft = getattr(result, "draft", None)
            if draft is not None:
                self._add_attachment_review(tr("Просмотреть черновик:") + " " + draft.title, draft.title,
                                            lambda: self._preview_office_draft(draft))
            self.attachment_edits.setVisible(bool(result.edits or draft is not None))
            answer = result.text
            if result.warnings:
                answer += "\n\n" + "\n".join(result.warnings)
        else:
            self._current_route = "файлы"
            self.attachment_edits.hide()
            answer = error or tr("Не удалось прочитать прикреплённые файлы.")
        self._resolved_command(text, answer)

    def _add_attachment_review(self, label, title, callback):
        button = QPushButton()
        button.setText(button.fontMetrics().elidedText(
            label, Qt.TextElideMode.ElideMiddle, max(280, self.attachment_edits.viewport().width() - 48)))
        button.setAccessibleName(label)
        button.setStyleSheet("text-align: left;")
        button.setProperty("i18n_skip", True)
        button.setToolTip(title)
        button.setMinimumWidth(0)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        set_button_icon(button, "file-text", role="accent")
        button.clicked.connect(lambda _checked=False: callback())
        self.attachment_edit_layout.addWidget(button)

    def _preview_office_draft(self, draft):
        from luxai.ui_attachments import OfficeDraftDialog
        dialog = OfficeDraftDialog(draft, self)
        self._attachment_dialogs.append(dialog)
        dialog.saved.connect(lambda path: self.append_message(
            "Jarvis", tr("Документ сохранён:") + " " + path, "#a5b9dc"))
        dialog.finished.connect(lambda _code: self._attachment_dialogs.remove(dialog)
                                if dialog in self._attachment_dialogs else None)
        dialog.open()

    def _preview_attachment_edit(self, proposal):
        from luxai.ui_attachments import AttachmentEditDialog
        dialog = AttachmentEditDialog(proposal, self)
        self._attachment_dialogs.append(dialog)
        dialog.applied.connect(self.attachment_tray.replace_attachment)
        dialog.applied.connect(lambda _item: self.append_message(
            "Jarvis", tr("Изменения сохранены. Исходная копия сохранена в резервной папке."), "#a5b9dc"))
        dialog.saved_copy.connect(lambda path: self.append_message(
            "Jarvis", tr("Копия сохранена:") + " " + path, "#a5b9dc"))
        dialog.finished.connect(lambda _code: self._attachment_dialogs.remove(dialog)
                                if dialog in self._attachment_dialogs else None)
        dialog.open()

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

    def _cloud_signature(self):
        """Bind a status to exactly the stored key, provider, model and endpoint."""
        cfg = self.cfg
        provider = cfg.get("online_provider", "openai")
        if provider not in PROVIDERS:
            return None
        key = get_api_key(provider)
        if not key:
            return None
        canonical = "|".join((
            provider, str(cfg.get("online_model", "")),
            str(cfg.get("online_custom_url", "")),
            key, str(bool(cfg.get("online_agent_enabled", False))),
        ))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _update_cloud_indicator(self):
        if not hasattr(self, "cloud_indicator"):
            return
        provider = self.cfg.get("online_provider", "openai")
        name = PROVIDERS.get(provider, {}).get("label", provider)
        signature = self._cloud_signature()
        storage = key_storage_status(provider) if provider in PROVIDERS else "missing"
        if not self.cfg.get("online_agent_enabled", False):
            state = "disabled"
        elif not signature:
            state = "missing"
        elif self._cloud_probe_running and signature == self._cloud_probe_signature:
            state = "checking"
        elif self._cloud_verified_signature == signature:
            state = "online"
        elif self._cloud_probe_failed and signature == self._cloud_probe_signature:
            state = "offline"
        else:
            state = "unchecked"
        detail = ""
        if state == "missing" and storage == "unreadable":
            detail = {
                "ru": "Сохранённый ключ не читается в текущей учётной записи Windows.",
                "en": "The saved key cannot be decrypted by this Windows user.",
                "ro": "Cheia salvată nu poate fi decriptată de acest utilizator Windows.",
            }.get(get_ui_language(), "Saved key unreadable.")
        if state == "offline":
            detail = self._cloud_probe_message
        title, body, color = cloud_status_text(state, name, get_ui_language(), detail)
        self.cloud_indicator.setText(title)
        self.cloud_indicator.setStyleSheet(f"color:{color};font-size:15px;font-weight:650;")
        self.cloud_details.setText(body)
        self.cloud_check_button.setEnabled(state not in ("disabled", "missing") and not self._cloud_probe_running)

    def _start_cloud_check(self, force=False):
        if self._closed or self._cloud_probe_running:
            return
        signature = self._cloud_signature()
        if not self.cfg.get("online_agent_enabled", False) or not signature:
            self._update_cloud_indicator()
            return
        if not force and self._cloud_verified_signature == signature:
            return
        provider = self.cfg.get("online_provider", "openai")
        key = get_api_key(provider)
        settings = dict(self.cfg)
        self._cloud_probe_signature = signature
        self._cloud_probe_failed = False
        self._cloud_probe_running = True
        self._update_cloud_indicator()
        threading.Thread(
            target=self._cloud_check_worker,
            args=(provider, signature, settings, key),
            name="JarvisCloudHealth", daemon=True,
        ).start()

    def _cloud_check_worker(self, provider, signature, settings, key):
        try:
            valid, message, model = check_api_key_detailed(settings, key)
        except Exception:
            valid, message, model = False, "Ошибка подключения к облачному API.", None
        if not self._closed:
            try:
                self.cloud_check_result.emit(provider, signature, valid, message, model)
            except RuntimeError:
                pass

    def _on_cloud_check_result(self, provider, signature, valid, message, model=None):
        self._cloud_probe_running = False
        if self._closed or signature != self._cloud_signature() or (
            provider != self.cfg.get("online_provider")
        ):
            self._update_cloud_indicator()
            return
        if valid and model and model != self.cfg.get("online_model"):
            # The verifier may select another accessible Gemini model. Persist
            # that exact model before claiming the configured connection works.
            # Never replace a newer Settings draft with an older worker result.
            panel = self.settings_panel
            stored_key = get_api_key(provider)
            draft_key = panel.api_key_entry.text().strip() or stored_key
            if (_api_connection_signature(panel.collect(), draft_key)
                    != _api_connection_signature(self.cfg, stored_key)):
                self._update_cloud_indicator()
                return
            panel.online_model.setText(model)
            if self.apply_settings() is False:
                self._update_cloud_indicator()
                return
            signature = self._cloud_signature()
            self._cloud_probe_signature = signature
        if valid:
            self.online_planner.reset_connection_state()
            self._cloud_verified_signature = signature
            self._cloud_probe_failed = False
        else:
            self._cloud_verified_signature = None
            self._cloud_probe_failed = True
            self._cloud_probe_message = message
        self._update_cloud_indicator()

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
        changed_audio = any(
            old.get(k) != self.cfg.get(k)
            for k in ("language", "microphone_device", "microphone_name", "microphone_hostapi",
                      "microphone_sensitivity", "speech_pause_seconds",
                      "whisper_beam_size", "whisper_model", "whisper_model_path")
        )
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
                ("wake_prefix", "Jarvis"),
            )})
        self.mic_status.setText(tr("Настройки сохранены.") + " " + self._provider_status_text())
        self._on_audio_state(self._audio_event, self._audio_details)
        return True

    def test_online_api(self):
        """Verify the API; save provider, model and key only after test success."""
        if self._api_test_running or self._closed:
            return
        settings = self.settings_panel.collect()
        provider = settings.get("online_provider", "openai")
        if provider not in PROVIDERS:
            self.settings_panel.show_test_result("Выберите поставщика API.", False)
            return
        # Do not persist a failed/unverified key. A successful test may
        # save it automatically for use in the next app session.
        key = self.settings_panel.api_key_entry.text().strip() or get_api_key(provider)
        if not key:
            message = "Введите новый API-ключ или сохраните его перед проверкой."
            self.settings_panel.show_test_result(message, False)
            self.mic_status.setText(message)
            return
        self._api_test_running = True
        self._api_test_requested_model = settings.get("online_model")
        self._api_test_requested_key = key
        self._api_test_requested_signature = _api_connection_signature(settings, key)
        self.settings_panel.set_test_busy(True)
        self.mic_status.setText(tr("Проверяю подключение к API…"))
        threading.Thread(
            target=self._test_online_thread,
            args=(provider, settings, key),
            name="JarvisApiTest",
            daemon=True,
        ).start()

    def _test_online_thread(self, provider, settings, key):
        try:
            valid, message, suggested_model = check_api_key_detailed(settings, key)
        except Exception:
            valid, message, suggested_model = (
                False, "Ошибка проверки API. Проверьте настройки и подключение.", None,
            )
        if not self._closed:
            try:
                self.api_test_result.emit(provider, valid, message, suggested_model)
            except RuntimeError:
                pass

    def _on_api_test_result(self, provider, valid, message, suggested_model):
        self._api_test_running = False
        self._on_activity_status("")
        requested_signature = self._api_test_requested_signature
        self._api_test_requested_signature = None
        self._api_test_requested_key = None
        self._api_test_requested_model = None
        if self._closed or not hasattr(self, "settings_panel"):
            return
        panel = self.settings_panel
        panel.set_test_busy(False)
        current_key = panel.api_key_entry.text().strip() or get_api_key(provider)
        # Bind both success and failure to the complete request. In particular,
        # a successful old endpoint/key cannot certify a newly edited model.
        if (panel.online_provider.currentData() != provider or
                requested_signature != _api_connection_signature(panel.collect(), current_key)):
            panel.show_test_result(
                "Настройки API изменились во время проверки. Проверьте подключение повторно.", False
            )
            return
        if valid and suggested_model and suggested_model != panel.online_model.text().strip():
            panel.online_model.setText(suggested_model)
        if valid:
            if self.apply_settings(allow_api_key=True) is False:
                panel.show_test_result(
                    "Проверка прошла, но ключ НЕ удалось сохранить. Повторите сохранение.",
                    False,
                )
                return
            self._cloud_verified_signature = self._cloud_signature()
            self.online_planner.reset_connection_state()
            self._cloud_probe_failed = False
            self._cloud_first_check_done = True
            self._update_cloud_indicator()
            message += {
                "ru": " Ключ и настройки сохранены.",
                "en": " Key and settings saved.",
                "ro": " Cheia și setările au fost salvate.",
            }.get(get_ui_language(), " Key and settings saved.")
        elif (_api_connection_signature(self.cfg, get_api_key(provider))
              == requested_signature):
            # A failed draft does not invalidate a different stored key, but a
            # failed recheck of the stored connection must clear its old green.
            self._cloud_verified_signature = None
            self._cloud_probe_signature = self._cloud_signature()
            self._cloud_probe_failed = True
            self._cloud_probe_message = message
            self._update_cloud_indicator()
        panel.show_test_result(message, valid)
        self.mic_status.setText(message)

    def preview_voice(self):
        panel = self.settings_panel
        fish = panel.voice_engine.currentData() == "fish"
        if fish and not panel.prepare_fish_preview():
            self.mic_status.setText(tr("Введите ссылку на голос Fish Audio или его ID из 32 символов."))
            return
        if self.save_settings() is False:
            return
        if fish and not get_api_key("fish"):
            message = tr("Добавьте API-ключ Fish Audio в настройках синтеза речи.")
            panel.fish_key_status.setText(message)
            self.mic_status.setText(message)
            return
        example, language = self._voice_example(fish)
        status = {
            "ru": "Загружаю голос при необходимости и воспроизвожу пример…",
            "en": "Downloading the voice if needed and playing a sample…",
            "ro": "Descarc vocea dacă este necesar și redau un exemplu…",
        }
        self.mic_status.setText(tr("Создаю пример голоса через Fish Audio…") if fish else status[language])
        self._queue_speech(example, language)

    def _voice_example(self, fish):
        from luxai.voice_presets import VOICE_PRESETS
        language = self.cfg.get("language", "ru")
        chosen_voice = self.cfg.get("voice_id", "") if not fish else ""
        for voice_language, preset in VOICE_PRESETS.items():
            if preset["id"] == chosen_voice:
                language = voice_language
                break
        if language not in ("ru", "ro", "en"):
            language = "ru"
        if fish:
            language = reply_language(self.cfg)
        example = {
            "ru": "Здравствуйте. Я Джарвис, ваш голосовой помощник.",
            "en": "Hello. I am Jarvis, your voice assistant.",
            "ro": "Salut. Sunt Jarvis, asistentul tău vocal.",
        }[language]
        return example, language

    _VOICE_CHECK_STATES = {
        "idle": ("Голос не проверен", "Воспроизведите короткий пример выбранным голосом.", "#c6a35f"),
        "checking": ("Проверка голоса…", "Готовлю и воспроизвожу пример.", "#6f9df5"),
        "success": ("Пример воспроизведён", "Если звука не слышно, проверьте устройство вывода Windows.", "#32b87a"),
        "failed": ("Не удалось воспроизвести голос", "Проверьте голос в настройках синтеза речи и устройство вывода.", "#d86b68"),
        "missing_key": ("Нет ключа Fish Audio", "Добавьте ключ в настройках синтеза речи.", "#c6a35f"),
        "muted": ("Громкость голоса 0%", "Увеличьте громкость голоса в Jarvis и повторите проверку.", "#c6a35f"),
        "busy": ("Очередь озвучивания заполнена", "Повторите проверку после текущих ответов.", "#c6a35f"),
        "cancelled": ("Проверка голоса отменена", "Проверку можно запустить снова.", "#98a3b4"),
    }

    def _render_voice_check(self):
        if not hasattr(self, "voice_check_title"):
            return
        title, detail, color = self._VOICE_CHECK_STATES[self._voice_check_state]
        self.voice_check_title.setText(tr(title))
        self.voice_check_title.setStyleSheet(f"color:{color};font-size:15px;font-weight:650;")
        self.voice_check_details.setText(tr(detail))
        self.voice_check_button.setEnabled(self._voice_check_state != "checking")

    def _start_voice_check(self):
        if self._closed or self._voice_check_token is not None:
            return
        fish = self.cfg.get("voice_engine") == "fish"
        if self.cfg.get("voice_volume", 80) == 0:
            self._voice_check_state = "muted"
        elif fish and not get_api_key("fish"):
            self._voice_check_state = "missing_key"
        else:
            example, language = self._voice_example(fish)
            token = object()
            self._voice_check_token = token
            try:
                self._speech_queue.put_nowait((example, language, self._speech_generation, token))
            except queue.Full:
                self._voice_check_token = None
                self._voice_check_state = "busy"
            else:
                self._voice_check_state = "checking"
        self._render_voice_check()

    def _on_voice_check_played(self, token, played):
        if self._closed or token is not self._voice_check_token:
            return
        self._voice_check_token = None
        self._voice_check_state = {True: "success", False: "failed", None: "cancelled"}[played]
        self._render_voice_check()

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

    def _on_audio_level(self, rms):
        import math
        if self._closed:
            return
        if self._audio_event in ("stopped", "error", "input_stalled"):
            rms = 0.0
        value = 0 if rms <= 0 else int(max(0, min(100, (20 * math.log10(max(rms, 1e-8)) + 70) / 0.7)))
        self.home_page.microphone_level.setValue(value)
        self.settings_panel.audio_level.setValue(value)
        self.avatar.set_audio_level(value / 100.0)

    def _on_audio_state(self, event, details):
        """Show capture readiness separately from the requested on/off switch."""
        if self._closed:
            return
        self._audio_event, self._audio_details = event, dict(details or {})
        self.avatar.set_listening(event in (
            "listening", "speech_started", "no_speech", "transcription_error",
            "input_warning", "input_silent", "testing",
        ))
        messages = {
            "stopped": "Микрофон выключен",
            "loading_model": "Загрузка модели распознавания… Первый запуск может занять несколько минут.",
            "model_ready": "Модель готова. Открытие микрофона…",
            "listening": "Микрофон принимает звук",
            "speech_started": "Речь обнаружена…",
            "transcribing": "Распознавание речи…",
            "no_speech": "Речь не распознана. Проверьте язык и уровень сигнала.",
            "transcription_error": "Ошибка распознавания",
            "input_warning": "Проблема аудиопотока",
            "input_stalled": "Нет аудиоданных. Переподключите гарнитуру и перезапустите микрофон.",
            "input_silent": "Звука нет. Проверьте вход Headset / Hands-Free, кнопку Mute и разрешения Windows.",
            "error": "Микрофон не запущен",
            "testing": "Проверка микрофона: говорите в течение четырёх секунд…",
            "waiting_for_capture": "Ожидание завершения текущей загрузки или распознавания. Проверка начнётся после остановки микрофона.",
            "probe_ok": "Микрофон слышит звук. Если команд нет, проверьте язык и модель Whisper.",
            "probe_silent": "Звука нет. Проверьте вход Headset / Hands-Free, кнопку Mute и разрешения Windows.",
            "probe_clipped": "Сигнал перегружен. Уменьшите усиление микрофона в Windows.",
        }
        message = tr(messages.get(event, "Проблема аудиопотока"))
        detail = self._audio_details.get("message", "") if event in ("error", "transcription_error", "input_warning") else ""
        if detail:
            message += ": " + str(detail)[:400]
        if event == "listening" and self._audio_details.get("device"):
            message += ": " + str(self._audio_details["device"])
        self.home_page.microphone_state.setText(message)
        self.settings_panel.audio_status.setText(message)
        if event in ("no_speech", "transcription_error", "error", "input_warning", "input_stalled", "input_silent", "probe_ok", "probe_silent", "probe_clipped"):
            self.settings_panel.audio_feedback.setText(message)
        elif event in ("speech_started", "testing"):
            self.settings_panel.audio_feedback.clear()
        live = event in ("listening", "speech_started", "transcribing", "no_speech", "transcription_error", "input_warning")
        error = event in ("error", "input_stalled", "input_silent", "probe_silent", "probe_clipped")
        waiting = event in ("loading_model", "model_ready", "testing", "waiting_for_capture")
        glyph = "circle-alert" if error else "audio-lines" if event in ("speech_started", "transcribing") else "mic" if live else "loader-circle" if waiting else "mic-off"
        role = "danger" if error else "success" if live else "warning" if waiting else "muted"
        set_button_icon(self.header_mic_button, glyph, size=21, role=role)
        if hasattr(self.settings_panel, "audio_status_icon"):
            set_label_icon(self.settings_panel.audio_status_icon, glyph, size=18, role=role)
        self.header_mic_button.setToolTip(message)
        self.header_mic_button.setAccessibleName(message)
        if event in ("stopped", "error", "input_stalled"):
            self._on_audio_level(0)

    def restart_microphone(self):
        if self._pending_microphone_test is not None:
            self._set_diagnostic_controls(True)
        self._pending_microphone_test = None
        self.settings_panel.mic.setChecked(True)
        self.header_mic_button.setChecked(True)
        if self.save_settings() is False:
            return
        diagnostic = self.audio_diagnostics_worker
        if diagnostic and diagnostic.isRunning():
            self._probe_resume_listener = True
            diagnostic.stop_capture()
            return
        self._listener_restart_pending = True
        self.stop_listener()
        if not self.worker or not self.worker.isRunning():
            self.start_listener()

    def test_microphone(self):
        """Test the selected input without downloading or initializing Whisper."""
        if self._closed or self._pending_microphone_test is not None or (self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning()):
            return
        self._pending_microphone_test = self.settings_panel.collect()
        self._probe_resume_listener = bool(self.worker and self.worker.isRunning())
        self._listener_restart_pending = False
        self._set_diagnostic_controls(False)
        if self.worker and self.worker.isRunning():
            self.stop_listener()
            self._on_audio_state("waiting_for_capture", {})
        else:
            self._begin_microphone_test()

    def _begin_microphone_test(self):
        config = self._pending_microphone_test
        self._pending_microphone_test = None
        if config is None or self._closed:
            return
        self._on_audio_state("testing", {})
        self._start_audio_diagnostics(config, probe=True)

    def export_diagnostics(self):
        if self._closed or self._pending_microphone_test is not None or (self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning()):
            return
        self._start_audio_diagnostics(self.settings_panel.collect(), probe=False)

    def _start_audio_diagnostics(self, config, probe):
        if self._closed or (self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning()):
            return False
        worker = AudioDiagnosticsWorker(config, probe=probe)
        self.audio_diagnostics_worker = worker
        worker.level.connect(self._on_diagnostic_level)
        worker.completed.connect(self._on_audio_diagnostics)
        worker.finished.connect(self._on_audio_diagnostics_finished)
        self._set_diagnostic_controls(False)
        worker.start()
        return True

    def _set_diagnostic_controls(self, enabled):
        self.settings_panel.test_microphone.setEnabled(enabled)
        self.settings_panel.export_diagnostics.setEnabled(enabled)

    def _on_diagnostic_level(self, rms):
        if self.sender() is self.audio_diagnostics_worker:
            self._on_audio_level(rms)

    def _on_audio_diagnostics(self, report):
        if self._closed:
            return
        worker = self.sender()
        if worker is not self.audio_diagnostics_worker:
            return
        if worker.probe:
            result = report.get("microphone_probe", {})
            if result.get("cancelled"):
                self._on_audio_state("stopped", {})
                return
            self._last_microphone_probe = dict(result)
            self._last_microphone_probe["requested_endpoint"] = {
                "index": worker.config.get("microphone_device", -1),
                "name": worker.config.get("microphone_name", ""),
                "hostapi": worker.config.get("microphone_hostapi", ""),
            }
            if not result.get("ok"):
                self._on_audio_state("error", {"message": result.get("error") or report.get("error", "Audio input unavailable")})
            elif result.get("silent"):
                self._on_audio_state("probe_silent", {})
            elif result.get("clipped"):
                self._on_audio_state("probe_clipped", {})
            else:
                self._on_audio_state("probe_ok", {})
        else:
            if self._last_microphone_probe is not None:
                report["last_microphone_probe"] = self._last_microphone_probe
            path, _ = QFileDialog.getSaveFileName(self, tr("Сохранить диагностику"), "luxai-diagnostics.json", "JSON (*.json)")
            if path:
                try:
                    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                except OSError:
                    QMessageBox.warning(self, tr("Ошибка"), tr("Не удалось сохранить диагностику."))

    def _on_audio_diagnostics_finished(self):
        worker = self.sender()
        if worker is not self.audio_diagnostics_worker:
            return
        self.audio_diagnostics_worker = None
        worker.deleteLater()
        self._set_diagnostic_controls(True)
        if getattr(self, "_pending_close", False):
            self._pending_close = False
            QTimer.singleShot(0, self.close)
        elif self._probe_resume_listener and not self._closed:
            self._probe_resume_listener = False
            if self.cfg.get("microphone_enabled", True):
                QTimer.singleShot(0, self.start_listener)

    def toggle_mic(self, enabled):
        self.save_settings()
        if enabled:
            self.start_listener()
        else:
            if self._pending_microphone_test is not None:
                self._set_diagnostic_controls(True)
            self._pending_microphone_test = None
            self._probe_resume_listener = False
            self._listener_restart_pending = False
            self.stop_listener()
            self.mic_status.setText(tr("●  Микрофон выключен"))

    def start_listener(self):
        if self._closed:
            return
        if self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning():
            self._probe_resume_listener = True
            return
        if self.worker and self.worker.isRunning():
            self._listener_restart_pending = True
            return
        if self.save_settings() is False:
            return
        # Always pass the latest saved prefix settings to a newly started listener.
        if not self.cfg.get("microphone_enabled", True):
            self._listener_restart_pending = False
            self._probe_resume_listener = False
            self._on_audio_state("stopped", {})
            return
        self._listener_restart_pending = False
        self.worker = VoiceWorker(dict(self.cfg), getattr(self, "command_registry", None))
        self.worker.finished.connect(self._on_listener_finished)
        self.worker.transcript.connect(self._on_voice_transcript)
        self.worker.status.connect(self._on_voice_status)
        self.worker.state.connect(self._on_voice_state)
        self.worker.level.connect(self._on_voice_level)
        self._on_audio_state("loading_model", {})
        self.worker.start()

    def _on_voice_transcript(self, text):
        worker = self.sender()
        if (not self._closed and worker is not None and worker is self.worker and not worker.isInterruptionRequested()
                and self.cfg.get("microphone_enabled", True)):
            self.handle_voice(text)

    def _on_voice_status(self, message):
        worker = self.sender()
        if not self._closed and worker is not None and worker is self.worker and not worker.isInterruptionRequested():
            self.mic_status.setText(message)

    def _on_voice_state(self, event, details):
        worker = self.sender()
        if worker is not None and worker is self.worker and not worker.isInterruptionRequested():
            self._on_audio_state(event, details)

    def _on_voice_level(self, rms):
        worker = self.sender()
        if worker is not None and worker is self.worker and not worker.isInterruptionRequested():
            self._on_audio_level(rms)

    def stop_listener(self):
        """Request safe stop; never terminate a thread inside PortAudio / CTranslate2."""
        diagnostic = self.audio_diagnostics_worker
        if diagnostic and diagnostic.isRunning():
            diagnostic.stop_capture()
        worker = self.worker
        if worker and worker.isRunning():
            worker.requestInterruption()
            worker.stop_capture()
            # Keep the QThread alive until it actually finishes.
            # Qt terminate() can crash native microphone/Whisper runtimes.
            if not worker.wait(250):
                self.mic_status.setText(tr("Микрофон завершает текущую обработку…"))
        self._on_audio_state("stopped", {})

    def _on_listener_finished(self):
        worker = self.sender()
        if worker is not self.worker:
            return
        self.worker = None
        worker.deleteLater()
        if getattr(self, "_pending_close", False):
            self._pending_close = False
            QTimer.singleShot(0, self.close)
            return
        if self._pending_microphone_test is not None and not self._closed:
            self._begin_microphone_test()
            return
        if getattr(self, "_listener_restart_pending", False) and not self._closed:
            self._listener_restart_pending = False
            QTimer.singleShot(0, self.start_listener)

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

    def handle_voice(self, text):
        # A single clear stop word interrupts TTS even in the middle of
        # speaking. Dictation retains its own existing stop behavior.
        if is_hallucinated_outro(text):
            return
        if not self.dictation_active and self._handle_mode_control(text):
            self.append_message("Tu (voce)", text.strip(), "#79a6ff")
            return
        if not self.dictation_active and is_stop_speech_command(text):
            self.append_message("Tu (voce)", text.strip(), "#79a6ff")
            self.stop_speaking()
            return
        # Voice answers can approve/deny an action while its confirmation dialog is open.
        if self.pending_confirmation_dialog is not None:
            answer = self._parse_confirmation(text)
            if answer is not None:
                self.pending_confirmation_result = answer
                self.pending_confirmation_dialog.done(1 if answer else 0)
                return

        spoken = text.strip()
        if not spoken:
            return
        # Always record what was recognized, including speech without the wake prefix.
        self.append_message("Tu (voce)", spoken, "#79a6ff")

        # Dictation explicitly bypasses AI and wake-word filtering. Only an
        # exact stop phrase ends it; other speech is typed into the other app.
        if self.dictation_active:
            self._type_voice_chunk(spoken)
            return

        # Smart dictation by voice: «Джарвис, напиши …» (extension setting).
        runtime = getattr(self, "extensions_runtime", None)
        if runtime is not None and runtime.handle_voice_request(spoken, getattr(self, "_last_external_hwnd", 0)):
            return

        # Wizard replies do not need the wake word: the assistant explicitly
        # asked the user to dictate a phrase or action in the next utterance.
        if self.command_wizard.active:
            self._wizard_handle_answer(spoken)
            return

        if self.cfg.get("prefix_enabled", False):
            configured = str(self.cfg.get("wake_prefix", "Jarvis") or "Jarvis")
            # Accept multiple names separated by commas, plus common Whisper variants.
            aliases = [name.strip() for name in configured.split(",") if name.strip()]
            aliases += ["Jarvis", "Джарвис", "Жарвис", "Джервис", "Жервис", "Жарис", "Джарис"]
            prefix = aliases[0]
            variants = "|".join(
                re.escape(name) for name in sorted(set(aliases), key=len, reverse=True)
            )
            match = re.match(
                r"^\s*(?:" + variants + r")(?=$|[\s,.:;!?—–-])",
                spoken,
                flags=re.IGNORECASE,
            )
            if not match:
                reminder = (f"Для активации скажите «{prefix}» перед командой." if self.cfg.get("language") == "ru" else f"Pentru activare, începe comanda cu «{prefix}».")
                self.mic_status.setText(reminder)
                self.append_message("Jarvis", reminder, "#a5b9dc")
                return
            spoken = spoken[match.end():].lstrip(" ,.!?:;-")
            if not spoken:
                reminder = ("Слушаю. Произнесите команду после имени." if self.cfg.get("language") == "ru" else "Te ascult. Spune comanda după prefix.")
                self.mic_status.setText(reminder)
                self.append_message("Jarvis", reminder, "#a5b9dc")
                return
        self.mic_status.setText(tr("Команда распознана — выполняю…"))
        self.run_command(spoken)

    def _handle_mode_control(self, text):
        """Recognize whole configured phrases before wake-word filtering."""
        control = mode_control(text, self.cfg)
        if control is None:
            return False
        if control == "stop":
            self.stop_command_chain()
        elif control == "prefix":
            self.sync_prefix(True)
            self.mic_status.setText(tr("Режим префикса включён."))
        elif control == "quiet":
            self.sync_quiet(True)
            self.stop_speaking()
            if hasattr(self, "home_quiet"):
                self.home_quiet.blockSignals(True)
                self.home_quiet.setChecked(True)
                self.home_quiet.blockSignals(False)
            self.mic_status.setText(tr("Тихий режим включён."))
        elif control == "microphone_off":
            self.mic.blockSignals(True)
            self.mic.setChecked(False)
            self.mic.blockSignals(False)
            self.toggle_mic(False)
        return True

    def stop_command_chain(self):
        """Discard remaining steps and cooperatively cancel active workers."""
        had_commands = bool(self._command_queue or self._processing
                            or self.pending_confirmation_dialog
                            or getattr(self, "_attachment_active", None)
                            or self.command_wizard.active)
        extensions = getattr(self, "extensions_runtime", None)
        cancel_search = getattr(extensions, "cancel_document_search", None)
        if callable(cancel_search):
            had_commands = cancel_search() or had_commands
        pending = getattr(self, "_pending_agent_task", None)
        runtime = getattr(self, "_adaptive_runtime", None) or (pending or {}).get("runtime")
        if runtime:
            runtime.cancel_event.set()
        self._adaptive_token = None
        self._adaptive_runtime = None
        self._pending_agent_task = None
        self._pending_discord_message = None
        self._macro_context = None
        self._pending_screen_click = None
        self._attachment_token += 1
        self._attachment_active = None
        if hasattr(self, "cancel_attachment"):
            self.cancel_attachment.hide()
        self._command_generation = getattr(self, "_command_generation", 0) + 1
        self._command_queue.clear()
        self._processing = False
        self._active_text = None
        self._current_route = ""
        dialog = self.pending_confirmation_dialog
        if dialog is not None:
            self.pending_confirmation_result = False
            dialog.done(0)
        if self.command_wizard.active:
            self.command_wizard.cancel()
        self.stop_speaking()
        if had_commands:
            self.mic_status.setText(tr("Цепочка команд остановлена."))

    def _parse_confirmation(self, text):
        t = text.lower().strip()
        t = html.unescape(t)
        yes = ["yes", "yeah", "yep", "да", "ага", "конечно", "подтверждаю",
               "давай", "так", "так, да", "так пожалуйста", "da", "да", "sigur", "confirm", "confirmă", "permite", "desigur", "ok", "okay"]
        no = ["no", "nope", "нет", "не надо", "отмена", "отмени", "не разрешаю",
              "nu", "nu permite", "anulează", "anuleaza", "refuz", "stop"]
        yes.extend(word.strip().lower() for word in str(self.cfg.get("confirm_yes_words") or "").split(",") if word.strip())
        no.extend(word.strip().lower() for word in str(self.cfg.get("confirm_no_words") or "").split(",") if word.strip())
        normalized = re.sub(r"[.!?,;:]+", "", t).strip()
        if normalized in yes:
            return True
        if normalized in no:
            return False
        return None

    def submit_command(self):
        text = self.command.text().strip()
        from luxai.task_intents import is_task_cancel
        if self._attachment_active and (is_task_cancel(text) or text.casefold() in (
                "cancel", "abort", "отмена", "anulează", "anuleaza")):
            self.command.clear()
            self.run_command("cancel task")
            return
        if hasattr(self, "attachment_tray") and self.attachment_tray.loading:
            self.mic_status.setText(tr("Дождитесь загрузки файлов."))
            return
        attachments = self.attachment_tray.attachments() if hasattr(self, "attachment_tray") else ()
        if attachments:
            if self.apply_settings() is False:
                return
            if len(self._command_queue) >= 8:
                self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
                return
            text = text or tr("Опиши прикреплённые файлы.")
            self.command.clear()
            self.append_message("Tu", text + "\n" + ", ".join(item.name for item in attachments), "#79a6ff")
            self._command_queue.append({"parts": [text], "attachments": tuple(attachments),
                                        "answers": [], "routes": [], "original_text": text,
                                        "attachment_config": dict(self.cfg),
                                        "attachments_allow_cloud": self.online_planner.enabled()})
            self._dispatch_command()
            return
        if not text:
            return
        self.command.clear()
        self.append_message("Tu", text, "#79a6ff")
        self.run_command(text)

    def _report_damaged_data(self):
        """audit 8 #18: a damaged commands / timers file was copied aside (or could not be read at all)."""
        registry = getattr(self, "command_registry", None)
        copy = getattr(registry, "damaged_copy", None)
        if copy is not None:
            self.append_message("Jarvis", tr("Файл команд был повреждён. Его копия сохранена:") + f" {copy}", "#a5b9dc")
        elif registry is not None and not getattr(registry, "_writable", True):
            self.append_message("Jarvis", tr("Файл команд не удалось прочитать — новые команды не сохранятся, "
                                             "пока он занят. Перезапустите Jarvis."), "#a5b9dc")

    def append_message(self, who, text, color):
        palette = theme_colors(self.cfg.get("ui_theme", "dark"), self.cfg.get("ui_accent", "#3978f6"), self.cfg.get("ui_background", ""))
        user = is_user_author(who)
        display_author = chat_author(who)
        if user:
            color = palette["accent"]
        elif color.lower() in {"#a5b9dc", "#79a6ff", "#4388f9"}:
            color = palette["muted"]
        safe = html.escape(str(text)).replace("\n", "<br>")
        entry = f'<p style="margin:8px 0"><b style="color:{color}">{html.escape(display_author)}:</b><br>{safe}</p>'
        self.log.append(entry)
        color_line = palette["accent"] if user else palette["muted"]
        self.home_history.append(
            f'<p style="margin:5px 0; padding-left:10px; border-left:2px solid {color_line};">'
            f'<span style="color:{color_line};font-weight:600;">{html.escape(display_author)}</span>  {safe}</p>'
        )
        self.history.append((who, str(text)))
        collected = getattr(self, "_remote_text_replies", None)
        if collected is not None and not user:
            collected.append(str(text))  # an immediate answer to a Telegram message goes back to Telegram
        # Audit 2 #28: a long session keeps the last CHAT_HISTORY_LIMIT messages in all three places
        # (the list and both views), so memory and a theme/language change stay bounded.
        if len(self.history) > CHAT_HISTORY_LIMIT:
            del self.history[:len(self.history) - CHAT_HISTORY_LIMIT]
        for view in (self.log, self.home_history):
            document = view.document()
            if document.maximumBlockCount() != CHAT_HISTORY_LIMIT:
                document.setMaximumBlockCount(CHAT_HISTORY_LIMIT)

    def _refresh_history_colors(self):
        palette = theme_colors(self.cfg.get("ui_theme", "dark"), self.cfg.get("ui_accent", "#3978f6"), self.cfg.get("ui_background", ""))
        signature = (palette["accent"], palette["muted"], get_ui_language())
        if getattr(self, "_history_palette", None) == signature:
            return
        self._history_palette = signature
        for widget, compact in ((self.log, False), (self.home_history, True)):
            scroll = widget.verticalScrollBar().value()
            cursor = widget.textCursor()
            position, anchor = cursor.position(), cursor.anchor()
            entries = []
            for who, text in self.history:
                color = palette["accent"] if is_user_author(who) else palette["muted"]
                display_author = chat_author(who)
                safe = html.escape(text).replace("\n", "<br>")
                separator = "  " if compact else ":</b><br>"
                if compact:
                    entries.append(f'<p style="margin:5px 0"><span style="color:{color};font-weight:600">{html.escape(display_author)}</span>{separator}{safe}</p>')
                else:
                    entries.append(f'<p style="margin:8px 0"><b style="color:{color}">{html.escape(display_author)}{separator}{safe}</p>')
            widget.setHtml("".join(entries))
            limit = max(0, widget.document().characterCount() - 1)
            cursor.setPosition(min(anchor, limit))
            cursor.setPosition(min(position, limit), cursor.MoveMode.KeepAnchor)
            widget.setTextCursor(cursor)
            widget.verticalScrollBar().setValue(scroll)

    def _on_activity_status(self, message):
        active = bool(self._processing or self.dictation_active
                      or self.command_wizard.active or self._api_test_running)
        value = tr(str(message or "")) if active else ""
        labels = [getattr(self, "chat_activity", None)]
        if hasattr(self, "home_page"):
            labels.append(getattr(self.home_page, "history_activity", None))
        for label in labels:
            if label is not None:
                label.setText(value)
                label.setVisible(bool(value))

    def _queue_file_request(self, text):
        """Keep literal data together, including aliases, app names and command-chain words."""
        from luxai.file_requests import file_command, is_chat_draft
        prefix = getattr(self, "cfg", {}).get("wake_prefix", "Jarvis")
        request = file_command(text, prefix)
        if request is None and not is_chat_draft(text, prefix):
            return False
        if self.apply_settings() is False:
            return True
        if len(self._command_queue) >= 8:
            self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
            return True
        self._command_queue.append({
            "parts": [text], "answers": [], "routes": [], "original_text": text, "file_request": request,
        })
        self._dispatch_command()
        return True

    def _consume_command_mode(self, text):
        """Resolve a pending turn or capture a complete writing request before normalizing words."""
        if not self.dictation_active and mode_control(text, getattr(self, "cfg", {})) == "stop":
            self.stop_command_chain()
            return True
        from luxai.task_intents import is_task_cancel
        cancel = is_task_cancel(text)
        if cancel and getattr(self, "_command_queue", None) and self._command_queue[0].get("editing_file"):
            self.stop_command_chain()
            return True
        if cancel and getattr(self, "_attachment_active", None):
            self._attachment_token += 1
            self._attachment_active = None
            self.cancel_attachment.hide()
            self._resolved_command(self._active_text or text, tr("Обработка файлов отменена."))
            return True
        if getattr(self, "_pending_discord_message", None) is not None:
            self._continue_discord_message(text)
            return True
        if cancel and (getattr(self, "_adaptive_runtime", None) or getattr(self, "_pending_agent_task", None)):
            self._cancel_adaptive_task()
            return True
        if (not self.dictation_active and not self.command_wizard.active
                and not getattr(self, "_pending_agent_task", None)
                and not isinstance(getattr(self, "_remote_text_replies", None), list)
                and getattr(self, "notebook", None) is not None):
            from luxai.personal_memory import parse_note
            from luxai.command_registry import strip_wake_name
            note = parse_note(strip_wake_name(text, self.cfg.get("wake_prefix", "Jarvis")))
            if note:
                try:
                    self.notebook.save(*note)
                    self.online_planner._cache.clear()
                    answer = tr("Сохранено в «Память AI».")
                except (ValueError, OSError):
                    answer = tr("Не удалось сохранить запись. Проверьте длину и удалите секретные данные.")
                self.mic_status.setText(answer)
                self.append_message("Jarvis", answer, "#a5b9dc")
                return True
        if (not self.dictation_active and not self.command_wizard.active
                and getattr(self, "_pending_agent_task", None) is None
                and MainWindow._queue_file_request(self, text)):
            return True
        if self.dictation_active:
            self._type_voice_chunk(text)
            return True
        if is_dictation_start(text):
            self.dictation_active = True
            prompt = (
                "Режим диктовки включён. Переключитесь в редактор текста. "
                "Я буду печатать услышанное в активном окне; "
                "скажите «стоп», чтобы закончить."
            )
            self.append_message("Jarvis", prompt, "#a5b9dc")
            self.mic_status.setText(tr("Диктовка включена — скажите «стоп» для завершения"))
            return True
        if self.command_wizard.active:
            self._wizard_handle_answer(text)
            return True
        if is_create_command_request(text):
            self.start_voice_command_wizard()
            return True
        pending = getattr(self, "_pending_agent_task", None)
        if pending is not None:
            self._pending_agent_task = None
            runtime = pending["runtime"]
            runtime.apply_answer(text)
            if self._command_queue and not self._command_queue[0]["parts"]:
                self._finish_command_group()
            self._command_queue.insert(0, {
                "parts": [runtime.goal], "answers": [], "routes": [], "original_text": text,
                "adaptive_resume": {**pending, "clarification": text},
            })
            self._dispatch_command()
            return True
        return False

    def _dispatch_text_extension(self, text):
        """Give enabled extensions the first turn for their own commands."""
        # Timers and alarms (extension). Saved commands with the same phrase win.
        runtime = getattr(self, "extensions_runtime", None)
        if runtime is not None and not self._saved_command_matches(text):
            try:
                reply = runtime.handle_text_request(text)
            except Exception as exc:  # one broken extension must not stop the command queue (audit #33)
                reply = tr("Расширение не смогло выполнить запрос: ") + f"{type(exc).__name__}"
            from luxai.extensions_runtime import AsyncReply
            if isinstance(reply, AsyncReply):
                self.mic_status.setText(tr("Перевожу…") if reply == "…" else str(reply))
                return True
            if reply:
                # A translation is spoken in its own language (an English one with the English voice).
                taken = getattr(runtime, "take_reply_language", None)
                taken = taken() if callable(taken) else None
                spoken_language = taken if isinstance(taken, str) and taken else reply_language(self.cfg, text)
                self.append_message("Jarvis", reply, "#a5b9dc")
                self.mic_status.setText(reply.split("\n")[0])
                if self.cfg.get("tts_enabled", True):
                    self._queue_speech(reply, spoken_language)
                return True
        return False

    def run_command(self, text):
        """Queue multi-part commands, routing unfamiliar ones off the UI thread."""
        text = str(text or "").strip()
        if not text:
            return
        if MainWindow._consume_command_mode(self, text):
            return
        # 0.4.4i: «микро в дс» = «микрофон в дискорде». Only here, after dictation, a Discord message being
        # composed and answers to Jarvis's questions, so text that is sent or typed as it is stays untouched.
        from luxai.short_names import expand_short_names
        from luxai.streamer import obs_request
        # A scene name such as "DS" or "Mic" is literal, not an app/device abbreviation.
        obs = obs_request(text, self.cfg.get("wake_prefix", "Jarvis"))
        if not obs or obs[0] != "scene":
            text = expand_short_names(text)
        if MainWindow._dispatch_text_extension(self, text):
            return
        self.apply_settings()
        # "You missed, try again" is meaningful feedback about the LAST
        # desktop goal, not a new small-talk request. Retry from a NEW image
        # rather than replaying yesterday's click coordinates or old macro.
        from luxai.visual_reasoner import is_visual_feedback
        import time
        retry_feedback = ""
        window_recovery_app = ""
        old = getattr(self, "_last_visual_goal", None)
        age = time.monotonic() - getattr(self, "_last_visual_goal_at", 0.0)
        if old and 0 <= age <= 600:
            from luxai.discord_window_state import is_background_window_correction
            if (is_background_window_correction(text)
                    and re.search(r"(?:discord|дискорд\w*)", old, re.I)):
                # User corrected PROCESS existence versus visible WINDOW.
                # Recover the app window only; never auto-send a message
                # that happened to be included in the earlier request.
                window_recovery_app = "discord"
            elif is_visual_feedback(text):
                retry_feedback, text = text, old
        if len(self._command_queue) >= 8:
            self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
            return
        pieces = [text]
        connectors = [
            word.strip() for word in self.cfg.get("command_chain_words", "и затем, потом").split(",")
            if word.strip()
        ]
        from luxai.office_shortcuts import office_draft_kind
        if office_draft_kind(text, self.cfg.get("wake_prefix", "Jarvis")):
            connectors = []
        elif isinstance(self.command_registry, CommandRegistry):
            chain_words = list(dict.fromkeys(connectors + [
                "и затем", "потом", "и", "and then", "then", "and", "și apoi", "si apoi", "apoi", "și", "si",
            ]))
            prefix = self.cfg.get("wake_prefix", "Jarvis")
            matching = _command_match_options(self.cfg)
            if self.command_registry.chain_blocked(text, prefix, chain_words, **matching):
                self.append_message("Jarvis", tr("Для этой команды отключена связка с другими командами."), "#a5b9dc")
                return
            saved_chain = self.command_registry.match_chain(text, prefix, chain_words, **matching)
            if len(saved_chain) == 1:
                # Preserve a complete saved phrase containing conjunctions,
                # while retaining dedicated native/verified routing priority.
                connectors = []
            elif len(saved_chain) > 1:
                self._command_queue.append({
                    "parts": [(item.get("phrases") or [item["title"]])[0] for item in saved_chain],
                    "saved_entries": list(saved_chain), "answers": [], "routes": [], "original_text": text,
                })
                self._dispatch_command()
                return
        from luxai.task_intents import steam_self_nickname_request
        from luxai.discord_headphones_visual import discord_headphones_mode
        from luxai.discord_call_visual import detect_discord_call_request
        if (steam_self_nickname_request(text) or discord_headphones_mode(text)
                or detect_discord_call_request(text)):
            # The app-open + observation part is ONE indivisible goal.
            connectors = []
        if needs_live_macro_planning(text):
            # Preserve multi-step intent even when cloud AI is disabled:
            # never execute the first standalone screenshot and lose the rest.
            # previously discarded interdependent screen actions.
            connectors = []
        for connector in connectors:
            next_parts = []
            for part in pieces:
                next_parts.extend(
                    re.split(r"\s+" + re.escape(connector) + r"\s+", part, flags=re.IGNORECASE)
                )
            pieces = next_parts
        pieces = [part.strip() for part in pieces if part.strip()]
        if not pieces or len(pieces) > 4:
            pieces = [text]
        self._command_queue.append({
            "parts": pieces, "answers": [], "routes": [],
            "original_text": text, "visual_feedback": retry_feedback,
            "window_recovery_app": window_recovery_app,
        })
        self._dispatch_command()

    def _ask_discord_message_details(self, text, details):
        """Keep a high-level send task while asking only for missing data."""
        self._pending_discord_message = {
            "source": text, "recipient": details.get("recipient", ""),
            "message": details.get("message", ""), "missing": list(details["missing"]),
        }
        field = details["missing"][0]
        language = reply_language(self.cfg, text)
        if field == "recipient":
            question = {"ru": "Кому написать в Discord? Назовите пользователя или его отображаемое имя.",
                        "en": "Who should receive the Discord message? Say their username or display name.",
                        "ro": "Cui să-i scriu în Discord? Spune numele utilizatorului sau numele afișat."}[language]
        else:
            question = {"ru": "Какой точный текст отправить пользователю {name}?",
                        "en": "What exact message should I send to {name}?",
                        "ro": "Ce mesaj exact să-i trimit lui {name}?"}[language].format(name=details["recipient"])
        if self._command_queue:
            current = self._command_queue[0]
            if current["parts"]:
                self._command_queue.insert(1, {"parts": list(current["parts"]), "answers": [], "routes": [],
                                               "original_text": current.get("original_text", text)})
                current["parts"].clear()
            current["outcome_status"] = "waiting"
        self._current_route = "Discord: уточнение сообщения"
        self._resolved_command(text, question)

    def _continue_discord_message(self, answer):
        from luxai.macro_planner import discord_message_details
        from luxai.discord_screen_review import validate_discord_review_user
        from luxai.discord_research import validate_discord_plain_message
        from luxai.task_intents import is_task_cancel
        pending = self._pending_discord_message
        if is_task_cancel(answer):
            self._pending_discord_message = None
            self.append_message("Jarvis", {"ru": "Сообщение не отправлено. Задача отменена.",
                                           "en": "Message not sent. Task cancelled.",
                                           "ro": "Mesajul nu a fost trimis. Sarcina a fost anulată."}[reply_language(self.cfg, pending["source"])], "#a5b9dc")
            self._dispatch_command()
            return
        details = {"recipient": pending["recipient"], "message": pending["message"]}
        corrected = discord_message_details(answer)
        if corrected and not corrected["cancelled"]:
            for key in details:
                if corrected.get(key):
                    details[key] = corrected[key]
        else:
            field = pending["missing"][0]
            try:
                details[field] = validate_discord_review_user(answer) if field == "recipient" else validate_discord_plain_message(answer)
            except ValueError:
                pass
        details["missing"] = [key for key in ("recipient", "message") if not details[key]]
        details["cancelled"] = bool(corrected and corrected["cancelled"])
        source = pending["source"] + "\nUser clarification: " + answer
        self._pending_discord_message = None
        if self._command_queue and not self._command_queue[0]["parts"]:
            self._finish_command_group()
        self._command_queue.insert(0, {"parts": [source], "answers": [], "routes": [],
                                       "original_text": pending["source"], "discord_message_details": details})
        self._dispatch_command()

    def _type_voice_chunk(self, spoken):
        if is_dictation_stop(spoken):
            self.dictation_active = False
            answer = "Диктовка остановлена. Ничего больше не печатаю."
            self.append_message("Jarvis", answer, "#a5b9dc")
            self.mic_status.setText(answer)
            return
        from PySide6.QtWidgets import QApplication
        if self.isActiveWindow() or QApplication.activeWindow() is self:
            self.mic_status.setText(
                tr("Откройте и активируйте окно редактора. "
                "В окне Jarvis диктовка не печатает.")
            )
            return
        part = dictation_text(spoken)
        if not part:
            return
        try:
            # Windows Unicode SendInput inserts the transcribed content as text,
            # without clipboard copies or LLM-generated arbitrary hotkeys.
            _type_unicode_windows(part[:350])
            self.mic_status.setText(tr("Диктовка: текст отправлен в активное окно"))
        except (OSError, ValueError) as error:
            self.mic_status.setText(tr("Диктовка: текст не введён: {0}").format(error))
            self.append_message("Jarvis", tr("Не удалось ввести текст: {0}").format(error), "#a5b9dc")

    def _direct_task_worker(self, text, mode):
        try:
            if mode == "weather":
                answer = get_weather_report(
                    text, default_city=self.cfg.get("weather_city", "Кишинёв")
                )
                if not answer:
                    answer = "Не удалось распознать запрос о погоде."
            elif mode == "screen":
                answer = read_screen_locally(self.cfg.get("tesseract_path", ""))
            else:
                answer = "Неизвестное локальное действие."
        except Exception as exc:
            if mode == "weather":
                answer = (
                    "Не удалось получить актуальный прогноз от Open-Meteo: "
                    f"{type(exc).__name__}: {str(exc)[:180]}. "
                    "Для прогноза нужен интернет, но API-ключ Gemini не требуется."
                )
            else:
                answer = f"Не удалось прочитать экран: {type(exc).__name__}: {str(exc)[:180]}"
        if not self._closed:
            try:
                self.direct_task_ready.emit(text, mode, answer)
            except RuntimeError:
                pass

    def _on_direct_task_ready(self, text, mode, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = ("Windows: локальная команда" if mode == "native"
                               else "Open-Meteo" if mode == "weather" else "локальный OCR")
        self._resolved_command(text, answer)

    def _start_draft_reply(self, text):
        """Write an answer in chat without planning desktop actions or typing into another app."""
        from luxai.response_language import language_instruction
        language = reply_language(self.cfg, text)
        generation = self._command_generation
        fallback = bool(self.cfg.get("local_llm_fallback_enabled", True))
        task = ("Compose the text or example code requested by the user. Do not run commands or claim to have "
                "changed files. " + language_instruction(language))

        def run():
            try:
                answer = self.online_planner.rewrite_text(text, task)
                if not answer and not self._closed and generation == self._command_generation:
                    answer = self.agent.handle_chat(text, draft=True) if fallback else {
                        "ru": "Не удалось подготовить текст. Проверьте подключение к облачному AI.",
                        "en": "I could not draft the text. Check the cloud AI connection.",
                        "ro": "Nu am putut redacta textul. Verifică legătura cu AI-ul cloud.",
                    }[language]
            except Exception as exc:
                answer = self._error_message(exc)
            if not self._closed and generation == self._command_generation:
                try:
                    self.local_reply_ready.emit(text, answer, generation)
                except RuntimeError:
                    pass

        self._current_route = {"ru": "ответ в чате", "en": "chat reply", "ro": "răspuns în chat"}[language]
        threading.Thread(target=run, daemon=True, name="JarvisChatDraft").start()

    def _start_file_edit(self, text, request):
        from luxai.file_edits import message
        language = reply_language(self.cfg, text)
        self._command_queue[0]["editing_file"] = True
        self.agent.last_execution_success = False
        self.mic_status.setText(message("checking", language))
        self._file_edit_worker(self._command_generation, text, language, request)

    def _file_edit_worker(self, generation, text, language, work):
        from luxai.file_edits import FileResult, PreparedEdit, commit, prepare
        agent = self.agent
        last = dict(agent.last_file or {})

        def cancelled():
            return self._closed or self._command_generation != generation

        def run():
            if cancelled():
                return
            try:
                if isinstance(work, PreparedEdit):
                    result = commit(work, confirmed=True, cancelled=cancelled)
                else:
                    result = prepare(work, last, language, agent, cancelled)
            except Exception:
                result = FileResult("write" if isinstance(work, PreparedEdit) else "read", work.name
                                    if isinstance(work, PreparedEdit) else work.target)
            if not cancelled():
                try:
                    self.file_edit_ready.emit(generation, text, language, result)
                except RuntimeError:
                    pass

        threading.Thread(target=run, daemon=True, name="JarvisFileEdit").start()

    def _on_file_edit_ready(self, generation, text, language, result):
        from luxai.file_edits import FileResult, PreparedEdit
        if (self._closed or generation != self._command_generation or not self._processing
                or self._active_text != text or not self._command_queue):
            return
        if isinstance(result, PreparedEdit):
            # GUI file edits have their own before/after review, including in full-access mode.
            if isinstance(self, QMainWindow):
                from luxai.ui_file_center import review_edit
                approved = review_edit(self, result)
            else:
                approved = self.confirm_action(result.question)
            # The dialog runs a nested event loop. A stop or new request invalidates this approval.
            if self._closed or generation != self._command_generation:
                return
            if approved:
                self._file_edit_worker(generation, text, language, result)
                return
            result = FileResult("cancelled")
        self._command_queue[0].pop("editing_file", None)
        if not result.ok:
            self._command_queue[0]["outcome_status"] = "failed"
        self._current_route = {"ru": "локальные файлы", "en": "local files", "ro": "fișiere locale"}[language]
        self._resolved_command(text, self.agent.finish_file_edit(text, result, language))

    def _start_native_plan(self, text, plan):
        """Approve one explicit local request on Qt, then verify it off-thread."""
        from luxai.steam_games import GAMES
        language = reply_language(self.cfg, text)
        title = GAMES.get(plan["target"], (None, plan["target"]))[1]
        if plan["action"] in ("create_file", "create_folder"):
            title = f'{plan["target"]} ({plan["location"]})'
        verbs = {
            "create_file": {"ru": "Создать файл", "ro": "Creează fișierul", "en": "Create file"},
            "create_folder": {"ru": "Создать папку", "ro": "Creează dosarul", "en": "Create folder"},
            "launch_game": {"ru": "Запустить", "ro": "Pornește", "en": "Launch"},
            "steam_verified": {"ru": "Запустить", "ro": "Pornește", "en": "Launch"},
            "close_app": {"ru": "Закрыть", "ro": "Închide", "en": "Close"},
            "set_system_volume": {"ru": "Громкость Windows", "ro": "Volumul Windows", "en": "Windows volume"},
            "get_system_volume": {"ru": "Прочитать громкость Windows", "ro": "Citește volumul Windows", "en": "Read Windows volume"},
        }
        if plan["action"] not in verbs:
            raise ValueError("Unsupported direct native plan")
        question = f'{verbs[plan["action"]][language]} {title}'.strip()
        if not self.confirm_action(question):
            self._resolved_command(text, {"ru": "Действие отменено.", "ro": "Acțiune anulată.", "en": "Action cancelled."}[language])
            return
        self.mic_status.setText({"ru": "Выполняю и проверяю локальную команду…", "ro": "Execut și verific comanda locală…", "en": "Executing and verifying the local command…"}[language])
        threading.Thread(target=self._native_plan_worker, args=(text, dict(plan)),
                         daemon=True, name="JarvisNativeCommand").start()

    def _native_plan_worker(self, text, plan):
        try:
            # Only the exact typed plan approved above reaches this worker.
            # Native verification may wait; no Qt dialog runs on this thread.
            answer = self.agent.execute_plan(
                text, plan, confirm_callback=lambda _: not self._closed,
            )
            if answer is None:
                raise ValueError("Native request could not be executed")
        except Exception as exc:
            answer = self._error_message(exc)
        if not self._closed:
            try:
                self.direct_task_ready.emit(text, "native", str(answer))
            except RuntimeError:
                pass

    def _start_selection_request(self, spoken, mode):
        """Copy a deliberate browser/editor selection, preserving clipboard.

        The clipboard and GUI focus are touched only on the Qt main thread.
        Selected text is sent to the configured cloud AI only when the user
        has explicitly requested a summary and cloud AI is enabled.
        """
        if sys.platform != "win32":
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(
                spoken, tr("Чтение выделенного текста доступно только в Windows.")
            )
            return
        from ctypes import wintypes
        target = _foreground_hwnd()
        try:
            _valid_external_window(target)
        except (OSError, ValueError):
            target = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(target)
        except (OSError, ValueError):
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(
                spoken,
                tr("Не вижу внешнее окно с выделением. "
                "Выделите текст в браузере или редакторе, переключитесь "
                "в него и повторите команду."),
            )
            return
        self._last_external_hwnd = target
        try:
            get_user32().SetForegroundWindow(wintypes.HWND(target))
        except (AttributeError, OSError):
            pass
        self.mic_status.setText(tr("Читаю выделенный текст из активного окна…"))
        QTimer.singleShot(
            150,
            lambda: self._copy_selection_start(spoken, mode, target),
        )

    def _copy_selection_start(self, spoken, mode, hwnd):
        if self._closed or not self._processing or spoken != self._active_text:
            return
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        try:
            _, before, saved = copy_selected_text(clipboard, hwnd)
        except Exception as exc:
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(spoken, str(exc))
            return
        QTimer.singleShot(
            300,
            lambda: self._copy_selection_finish(
                spoken, mode, hwnd, before, saved,
            ),
        )

    def _copy_selection_finish(self, spoken, mode, hwnd, before, saved):
        if self._closed or not self._processing or spoken != self._active_text:
            return
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        try:
            selected = finish_selected_copy(
                clipboard, hwnd, before, saved,
            )
        except Exception as exc:
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(spoken, str(exc))
            return
        if mode == "read":
            answer = "Выделено: " + selected[:1500]
            if len(selected) > 1500:
                answer += "… (показано только начало)"
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(spoken, answer)
            return
        self.mic_status.setText(tr("Составляю краткий пересказ выделения…"))
        threading.Thread(
            target=self._selected_summary_worker,
            args=(spoken, selected),
            daemon=True, name="JarvisSelectedTextSummary",
        ).start()

    def _selected_summary_worker(self, spoken, selected):
        """Cloud first when connected, then offline GGUF, then extractive."""
        answer = None
        route = "выделение: исходный текст"
        try:
            if self.online_planner.enabled():
                answer = self.online_planner.summarize_selection(selected)
                if answer:
                    route = "выделение → облачный AI"
            if not answer and self.cfg.get("local_llm_fallback_enabled", True):
                answer = self.agent.summarize_selection(selected)
                if answer:
                    route = "выделение → локальный GGUF"
        except Exception:
            # Neither the selected text nor credentials enter error messages.
            answer = None
        if not answer:
            answer = extractive_fallback(selected)
        if not self._closed:
            try:
                self.selected_summary_ready.emit(spoken, route, answer)
            except RuntimeError:
                pass

    def _on_selected_summary_ready(self, spoken, route, answer):
        if self._closed or not self._processing or spoken != self._active_text:
            return
        self._current_route = route
        self._resolved_command(spoken, answer)

    def _install_foreground_hook(self) -> bool:
        """EVENT_SYSTEM_FOREGROUND, delivered on this (Qt) thread's message loop; False when unavailable."""
        self._foreground_hook = None
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            from ctypes import wintypes
            procedure = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG,
                                           wintypes.LONG, wintypes.DWORD, wintypes.DWORD)

            def changed(_hook, _event, _hwnd, _object, _child, _thread, _time):
                try:
                    self._remember_external_window()
                except Exception:
                    pass

            self._foreground_callback = procedure(changed)  # kept alive as long as the hook
            user32 = ctypes.WinDLL("user32")
            user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, procedure,
                                               wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
            user32.SetWinEventHook.restype = wintypes.HANDLE
            # 3 = EVENT_SYSTEM_FOREGROUND; 0 = WINEVENT_OUTOFCONTEXT, 2 = WINEVENT_SKIPOWNPROCESS
            hook = user32.SetWinEventHook(3, 3, None, self._foreground_callback, 0, 0, 0x0002)
        except (AttributeError, OSError, TypeError):
            return False
        self._foreground_hook = hook or None
        return bool(hook)

    def _remove_foreground_hook(self):
        hook = getattr(self, "_foreground_hook", None)
        if hook and sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.WinDLL("user32")
                user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
                user32.UnhookWinEvent(hook)
            except (AttributeError, OSError):
                pass
        self._foreground_hook = None

    def _remember_external_window(self):
        if sys.platform != "win32" or self._closed:
            return
        try:
            hwnd = _foreground_hwnd()
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            return
        self._last_external_hwnd = hwnd

    def request_screen_inspection(self, checked=False):
        """Home panel button: inspect the most recently focused other app."""
        self._start_screen_inspection("__GUI_SCREEN__")

    def _start_screen_inspection(self, original_text):
        if sys.platform != "win32":
            if original_text != "__GUI_SCREEN__":
                self._current_route = "Windows UI Automation"
                self._resolved_command(original_text, tr("Просмотр кнопок доступен только в Windows."))
            else:
                self.mic_status.setText(tr("Просмотр кнопок доступен только в Windows."))
            return
        hwnd = _foreground_hwnd()
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            hwnd = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            message = (
                "Не нашёл другое активное окно. Откройте нужную программу, "
                "переключитесь в неё и скажите «Жарвис, покажи кнопки на экране»."
            )
            if original_text == "__GUI_SCREEN__":
                self.mic_status.setText(message)
            else:
                self._current_route = "Windows UI Automation"
                self._resolved_command(original_text, message)
            return

        self._last_external_hwnd = hwnd
        self.mic_status.setText(tr("Сканирую видимые кнопки Windows UI Automation…"))
        try:
            from ctypes import wintypes
            get_user32().SetForegroundWindow(wintypes.HWND(hwnd))
        except (AttributeError, OSError):
            pass

        def begin():
            if self._closed:
                return
            threading.Thread(
                target=self._screen_inspection_worker,
                args=(original_text, hwnd),
                daemon=True,
                name="JarvisScreenInspector",
            ).start()
        QTimer.singleShot(240, begin)

    def _screen_inspection_worker(self, text, hwnd):
        try:
            inspected = inspect_screen_buttons(hwnd)
            error = ""
        except Exception as exc:
            inspected = None
            error = f"{type(exc).__name__}: {str(exc)[:230]}"
        if not self._closed:
            try:
                self.screen_inspection_ready.emit(text, inspected, error)
            except RuntimeError:
                pass

    def _on_screen_inspection_ready(self, text, snapshot, error):
        if self._closed:
            return
        gui_request = text == "__GUI_SCREEN__"
        if not gui_request and (
            not self._processing or text != self._active_text
        ):
            return
        if error or snapshot is None:
            self._pending_screen_click = None
            answer = (
                "Не удалось проверить кнопки: " + (error or "нет доступного окна")
            )
            if gui_request:
                self.mic_status.setText(answer)
            else:
                self._current_route = "Windows UI Automation"
                self._resolved_command(text, answer)
            return

        self._screen_snapshot = snapshot
        if self._screen_dialog is None:
            panel = ScreenAssistDialog(snapshot, self)
            panel.click_requested.connect(
                lambda kind: self.run_command(
                    "Нажми да" if kind == "yes" else "Нажми нет"
                )
            )
            panel.refresh_requested.connect(self.request_screen_inspection)
            self._screen_dialog = panel
        else:
            self._screen_dialog.set_snapshot(snapshot)
        self._screen_dialog.show()
        self._screen_dialog.raise_()
        self._screen_dialog.activateWindow()
        count = len(snapshot.buttons)
        message = (
            f"Снимок экрана готов: {snapshot.title}. "
            f"Распознано доступных кнопок Да/Нет: {count}. "
            "Скажите «нажми да» или «нажми нет»."
        )
        self.mic_status.setText(message)
        auto_click = getattr(self, "_pending_screen_click", None)
        self._pending_screen_click = None
        if not gui_request and auto_click:
            # A direct «нажми да» triggers inspection automatically; the
            # subsequent modal confirmation still requires an explicit yes.
            self._current_route = "Windows UI Automation"
            self._resolved_command(
                text, self._click_screen_choice(auto_click),
            )
        elif not gui_request:
            self._current_route = "Windows UI Automation"
            self._resolved_command(text, message)

    def _click_screen_choice(self, choice):
        snapshot = getattr(self, "_screen_snapshot", None)
        if snapshot is None:
            return (
                "Сначала скажите «Покажи кнопки на экране», "
                "чтобы выбрать окно и кнопку."
            )
        panel = getattr(self, "_screen_dialog", None)
        if panel is not None:
            panel.hide()
        result = click_inspected_button(
            snapshot, choice, confirm=self.confirm_action,
        )
        if result.startswith("Нажал"):
            self._screen_snapshot = None
            if panel is not None:
                panel.close()
        elif panel is not None:
            panel.show()
        return result

    def _dispatch_command(self):
        if isinstance(getattr(self, "_remote_text_replies", None), list):
            return  # run_remote_text labels all newly queued groups before executing any step.
        if self._processing or self._closed or not self._command_queue:
            return
        current = self._command_queue[0]
        if not current["parts"]:
            self._finish_command_group()
            return
        if (getattr(self, "_pending_agent_task", None) or getattr(self, "_pending_discord_message", None)) and not current.get("adaptive_resume"):
            # Preserve the waiting task and its runtime until its question has
            # been answered; queued tasks must not replace that state.
            return
        text = current["parts"].pop(0)
        self._active_text = text
        self._command_generation = getattr(self, "_command_generation", 0) + 1
        self._processing = True
        self.mic_status.setText({"ru": "Обрабатываю запрос…", "ro": "Procesez cererea…", "en": "Processing the request…"}[reply_language(self.cfg, text)])
        try:
            # 0.4.2u (audit #44): the same rules in the same order, as five named stages. They are called
            # through the class so lightweight window stand-ins (tests, remote callers) keep working.
            route = MainWindow
            if route._route_queued_item(self, current, text):
                return
            ctx = {}
            if route._route_prepare(self, current, text, ctx):
                return
            for stage in (route._route_discord_and_native, route._route_local_and_saved,
                          route._route_services_and_cloud):
                if stage(self, text, ctx):
                    return
        except Exception as exc:
            self._resolved_command(text, self._error_message(exc))

    def _route_queued_item(self, current, text):
        """Stage 1: an item that already knows what to run (saved entry, attachments, resumed task, Discord details)."""
        direct_entry = current.pop("saved_entry", None)
        if direct_entry is None and current.get("saved_entries"):
            direct_entry = current["saved_entries"].pop(0)
        if direct_entry is not None:
            triggered_id = current.pop("triggered_id", "")
            if triggered_id:
                latest = next((item for item in self.command_registry.entries()
                               if item["id"] == triggered_id), None)
                if (not latest or not latest.get("enabled")
                        or checked_command(latest, builtin=bool(latest.get("builtin"))) != direct_entry):
                    self._resolved_command(text, tr("Команда изменилась или отключена до запуска."))
                    return True
            if current.get("remote_confirmed"):
                # Already confirmed with buttons in Telegram (PC Control).
                self._execute_registered(text, direct_entry, confirmed=True)
            else:
                self._execute_registered(text, direct_entry)
            return True
        attachments = current.pop("attachments", None)
        if attachments is not None:
            self._start_attachment_chat(text, attachments,
                config=current.pop("attachment_config", None),
                allow_cloud=current.pop("attachments_allow_cloud", None))
            return True
        resume = current.pop("adaptive_resume", None)
        if resume:
            self._start_adaptive_task(text, runtime=resume["runtime"], task_id=resume["task_id"], clarification=resume["clarification"])
            return True
        clarified_message = current.pop("discord_message_details", None)
        if clarified_message:
            if clarified_message.get("cancelled"):
                self._resolved_command(text, {"ru": "Сообщение не отправлено.", "en": "Message not sent.", "ro": "Mesajul nu a fost trimis."}[reply_language(self.cfg, text)])
            elif clarified_message["missing"]:
                self._ask_discord_message_details(text, clarified_message)
            else:
                from luxai.macro_planner import validate_generated_macro
                plan = validate_generated_macro({"steps": [{"action": "discord_send_text", "target": clarified_message["recipient"] + "||" + clarified_message["message"]}]}, text)
                if plan is None:
                    raise ValueError("Discord message details could not be validated")
                self._run_saved_steps(text, plan["steps"])
            return True
        return False

    def _route_prepare(self, current, text, ctx):
        """Stage 2: disabled / customized saved commands, visual feedback, Discord window recovery."""
        prefix = self.cfg.get("wake_prefix", "Jarvis")
        if self.command_registry.disabled_match(text, prefix, **_command_match_options(self.cfg)):
            self._current_route = "выключенная команда"
            self._resolved_command(text, tr("Эта команда отключена в библиотеке команд."))
            return True

        saved = self.command_registry.match(text, prefix, **_command_match_options(self.cfg))
        from luxai.command_registry import phrase_matches
        from luxai.file_requests import FileRequest, file_command, is_chat_draft
        request = current.pop("file_request") if "file_request" in current else file_command(text, prefix)
        exact_saved = saved is not None and phrase_matches(saved, text, prefix)
        if request is not None:
            if exact_saved and not saved.get("learned"):
                self._execute_registered(text, saved)
            elif isinstance(request, FileRequest):
                self._start_file_edit(text, request)
            else:
                self._start_native_plan(text, request)
            return True
        from luxai.macro_planner import is_discord_message_request
        from luxai.visual_reasoner import is_visual_goal
        feedback = self._command_queue[0].get("visual_feedback", "")
        if is_visual_goal(text):
            import time
            self._last_visual_goal = text
            self._last_visual_goal_at = time.monotonic()
        recovery_app = self._command_queue[0].get("window_recovery_app", "")
        if recovery_app == "discord":
            # This is a request to reveal the GUI, not to replay the
            # previous Discord message or unsafe keyboard actions.
            from luxai.windows_apps import launch_installed_app
            ok, result = launch_installed_app("discord")
            self._current_route = "Discord: проверка видимого окна"
            self._resolved_command(text, result)
            return True
        # An explicitly edited preset is the user's saved command. Its
        # reviewed actions must take effect even when the old preset also
        # matches a native app/game shortcut. Untouched presets retain
        # the existing dedicated observation and input routes.
        if saved is not None and saved.get("customized"):
            self._execute_registered(text, saved)
            return True
        protected_workflow = bool(is_discord_message_request(text) or detect_research_dm_request(text)
                                  or detect_discord_screen_review(text) or looks_like_discord_screen_review(text))
        if exact_saved and saved.get("builtin") and not protected_workflow:
            from luxai.default_chrome_commands import CHROME_PRESET_GROUPS
            from luxai.default_commands import WINDOWS_PRESET_GROUPS
            from luxai.default_office_commands import OFFICE_PRESET_GROUPS
            from luxai.default_youtube_commands import YOUTUBE_PRESET_GROUPS
            from luxai.default_spotify_commands import SPOTIFY_PRESET_GROUPS
            from luxai.default_steam_commands import STEAM_PRESET_GROUPS
            from luxai.default_telegram_commands import TELEGRAM_PRESET_GROUPS
            preset_groups = (WINDOWS_PRESET_GROUPS, OFFICE_PRESET_GROUPS, CHROME_PRESET_GROUPS,
                             YOUTUBE_PRESET_GROUPS, TELEGRAM_PRESET_GROUPS, SPOTIFY_PRESET_GROUPS, STEAM_PRESET_GROUPS)
            preset_id = saved.get("id")
            if saved.get("steps") and any(preset_id in group for group in preset_groups):
                self._execute_registered(text, saved)
                return True
        if not protected_workflow and (not exact_saved or saved.get("learned")):
            from luxai.office_shortcuts import office_draft_kind
            kind = office_draft_kind(text, prefix)
            if kind:
                if current.get("origin"):
                    self._resolved_command(text, tr("Откройте чат Jarvis на компьютере для работы с Office."))
                else:
                    self._start_attachment_chat(text, (), office_kind=kind)
                return True
            if is_chat_draft(text, prefix):
                self._start_draft_reply(text)
                return True
        ctx.update(saved=saved, feedback=feedback, protected_workflow=protected_workflow,
                   manual_saved=saved is not None and not saved.get("builtin", False)
                   and not saved.get("learned", False))
        return False

    def _route_discord_and_native(self, text, ctx):
        """Stage 3: Discord shortcuts, calls, Steam nickname, headphones, messages, games and volume, retries."""
        from luxai.macro_planner import is_discord_message_request, discord_message_details  # noqa: F401
        from luxai.visual_reasoner import is_visual_goal  # noqa: F401
        saved, feedback = ctx["saved"], ctx["feedback"]
        protected_workflow, manual_saved = ctx["protected_workflow"], ctx["manual_saved"]
        # Fast Discord: one-look status check and Discord's own shortcuts.
        # A user's own saved command with the same words still wins.
        if not protected_workflow and (saved is None or saved.get("builtin", False) or saved.get("learned", False)):
            from luxai.discord_shortcuts import detect_discord_shortcut, detect_discord_status_request
            if detect_discord_status_request(text):
                self._start_discord_quick(text, "status")
                return True
            shortcut = detect_discord_shortcut(text)
            if shortcut is not None:
                self._start_discord_quick(text, shortcut)
                return True
        # The current account-bar audio state and the own Steam
        # nickname have dedicated observe/verify tools. Keep the ENTIRE
        # compound request before cloud and saved short-action routing.
        from luxai.task_intents import steam_self_nickname_request
        from luxai.discord_headphones_visual import discord_headphones_mode
        from luxai.discord_call_visual import detect_discord_call_request
        # Calling an explicitly named user is a single compound goal:
        # verified DM -> phone in header -> exactly one click -> call UI.
        if not protected_workflow:
            call_target = detect_discord_call_request(text)
            if call_target is not None:
                self._start_discord_call_visual(text, call_target)
                return True
        if not protected_workflow and steam_self_nickname_request(text):
            self._start_steam_profile_lookup(text)
            return True
        if not protected_workflow and discord_headphones_mode(text):
            self._start_discord_headphones_visual(text)
            return True
        message = discord_message_details(text)
        manual_saved = saved is not None and not saved.get("builtin", False) and not saved.get("learned", False)
        if message and not manual_saved and not (detect_research_dm_request(text) or detect_discord_screen_review(text) or looks_like_discord_screen_review(text)):
            if message["cancelled"]:
                self._resolved_command(text, {"ru": "Сообщение не отправлено.", "en": "Message not sent.", "ro": "Mesajul nu a fost trimis."}[reply_language(self.cfg, text)])
                return True
            if message["missing"]:
                self._ask_discord_message_details(text, message)
                return True
        if not manual_saved and not protected_workflow and MainWindow._route_quick_action(self, text):
            return True
        if not manual_saved and not protected_workflow:
            from luxai.steam_games import local_game_request
            from luxai.task_intents import system_volume_request
            native_plan = local_game_request(text) or system_volume_request(text)
            if native_plan is not None:
                self._start_native_plan(text, native_plan)
                return True
        if feedback and not protected_workflow:
            from luxai.task_intents import steam_self_nickname_request
            if steam_self_nickname_request(text):
                self._start_steam_profile_lookup(text)
                return True
            # A correction like "you missed the mic, further right" must
            # keep the dedicated Discord microphone workflow. The generic
            # visual planner cannot verify microphone toggle state, and
            # never receives this authority merely from a retry phrase.
            # Re-inspect a FRESH account-bar crop; never shift a stale x/y.
            if wants_discord_mic_visual_click(text):
                self._start_discord_mic_visual(text)
            else:
                self._start_visual_reasoner(text, feedback=feedback)
            return True
        return False

    def _route_quick_action(self, text):
        """0.4.4c: volume, media keys and the window in front — one local step, done at once (no AI, no internet).
        The answer is shown in the chat but not spoken: a voice over the music after «next track» helps nobody."""
        from luxai.quick_actions import parse, run
        command = parse(text)
        if command is None:
            return False
        self._current_route = "быстрое действие"
        if self._command_queue:
            self._command_queue[0]["quiet"] = True
        hwnd = int(getattr(self, "_last_external_hwnd", 0) or 0)
        self._resolved_command(text, run(command, reply_language(self.cfg, text), hwnd))
        return True

    def _route_local_and_saved(self, text, ctx):
        """Stage 4: selection, Discord mic, direct input, websites/files, saved commands, visual and live planning."""
        from luxai.macro_planner import is_discord_message_request, discord_message_details  # noqa: F401
        from luxai.visual_reasoner import is_visual_goal  # noqa: F401
        saved = ctx["saved"]
        protected_workflow = ctx["protected_workflow"]
        manual_saved = ctx["manual_saved"]
        # Real text highlighting lives in the active application's
        # selection, not in a screenshot. Copy it before model routing.
        selected_mode = None if is_discord_message_request(text) else selected_text_intent(text)
        if selected_mode is not None:
            self._start_selection_request(text, selected_mode)
            return True

        # Previously, local screen inspection matched "найди ... экран"
        # inside compound tasks before opening Discord or another app.
        # Saved exact commands take priority, then the ENTIRE chained
        # request goes to the validated macro planner.
        # Native Discord intents take priority over older saved macros.
        # Preserve longstanding local Discord microphone controls.
        # Generic macros also match words like "нажми на кнопку" and
        # must not preempt a known, deterministic local operation.
        if not protected_workflow and wants_discord_mic_visual_click(text):
            self._start_discord_mic_visual(text)
            return True
        if not protected_workflow and wants_discord_mic_mute(text):
            # Reads the real button first (0.4.2o): no blind toggle, no question.
            self._start_discord_audio_offline(text, "mic")
            return True
        # Native keyboard and mouse commands always use local Windows
        # tools, never the cloud task planner. No approval prompt for
        # explicitly spoken, allowlisted input; still require a separate
        # external window to be active.
        local_steps = parse_action_sequence(text)
        local_keyboard = keyboard_action_plan(text)
        if not protected_workflow and (local_steps is not None or local_keyboard is not None):
            self._run_direct_input(text, local_steps if local_steps is not None else [local_keyboard])
            return True
        from luxai.task_intents import (
            direct_app_request, screenshot_request, system_request,
            direct_action_request, steam_self_nickname_request,
        )
        # The goal explicitly requests the signed-in Steam nickname.
        # A screenshot is an implicit observation step, not a separate
        # command the user must dictate. Never degrade to plain open_app.
        if not protected_workflow and steam_self_nickname_request(text):
            self._start_steam_profile_lookup(text)
            return True
        saved_priority = saved is not None and not saved.get("learned", False)
        # Named local files and websites are deterministic actions too.
        # Keep them ahead of the generic "open app" and visual heuristics.
        local_plan = None if saved_priority or protected_workflow else (website_plan(text) or parse_open_user_file(text))
        if local_plan is not None:
            answer = self.agent.execute_plan(text, local_plan, confirm_callback=self.confirm_action)
            self._current_route = "браузер HTTPS" if local_plan["action"] == "open_site" else "локальные файлы Windows"
            self._resolved_command(text, answer or tr("Не удалось выполнить локальное открытие."))
            return True
        if not saved_priority and not protected_workflow and (direct_app_request(text) or screenshot_request(text) or system_request(text) or direct_action_request(text)):
            self._start_adaptive_task(text)
            return True
        # Auto-learned one-shot "open app" shortcuts must not shadow a
        # richer visual user goal that also requested actual UI work.
        # Manually created custom commands continue to take precedence.
        if saved is not None and not (
            ((is_visual_goal(text) or is_discord_message_request(text)) and saved.get("learned", False))
            or (protected_workflow and not manual_saved)
        ):
            self._execute_registered(text, saved)
            return True
        # A spoken request to click a named Discord user uses the
        # existing exact-contact/header-verified workflow, never a
        # generic mouse guess or an unrelated planner response.
        from luxai.discord_navigation import detect_discord_open_dm
        known_contact = detect_discord_open_dm(text)
        if known_contact and not protected_workflow:
            if not self.online_planner.enabled():
                self._resolved_command(text, tr("Для поиска пользователя Discord нужен AI с изображениями."))
                return True
            self.mic_status.setText(tr("Проверяю пользователя Discord…"))
            threading.Thread(
                target=self._direct_macro_worker, args=(text,),
                kwargs={"generation": self._command_generation},
                daemon=True, name="JarvisDiscordVerifiedContact",
            ).start()
            return True
        # Novel visual goals are solved by repeated real observations,
        # not by a one-shot macro which cannot see whether a click worked.
        # Dedicated Discord message/contact and sourced-research tools
        # retain their stronger safeguards, including send confirmation.
        # DMs and other external-effect instructions must use the
        # atomic/confirmed tools, not general screenshot mouse clicks.
        discord_message = is_discord_message_request(text)
        if is_visual_goal(text) and not (
            discord_message
            or detect_research_dm_request(text)
            or detect_discord_screen_review(text)
            or looks_like_discord_screen_review(text)
        ):
            from luxai.discord_navigation import detect_discord_open_dm
            from luxai.research_notepad import detect_research_notepad
            if not detect_discord_open_dm(text) and not detect_research_notepad(text):
                self._start_visual_reasoner(text)
                return True
        if needs_live_macro_planning(text):
            from luxai.research_notepad import detect_research_notepad
            if not protected_workflow and not detect_research_notepad(text):
                self._start_adaptive_task(text)
                return True
            if not self.online_planner.enabled():
                self._current_route = "сложные голосовые команды"
                self._resolved_command(
                    text,
                    tr("Команда из нескольких шагов не выполнена. "
                    "Для анализа снимков и поиска элементов включите "
                    "онлайн AI с поддержкой изображений и проверьте API-ключ.")
                )
                return True
            self.mic_status.setText(tr("AI планирует всю последовательность действий…"))
            threading.Thread(
                target=self._direct_macro_worker, args=(text,),
                kwargs={"generation": self._command_generation},
                daemon=True, name="JarvisLiveMacroPlanner",
            ).start()
            return True
        from luxai.steam_games import steam_launch_title
        if not protected_workflow and steam_launch_title(text):
            self._start_adaptive_task(text)
            return True
        return False

    def _route_services_and_cloud(self, text, ctx):
        """Stage 5: display, weather, screen reading, buttons, capabilities, quick replies, adaptive and cloud."""
        from luxai.macro_planner import is_discord_message_request, discord_message_details  # noqa: F401
        from luxai.visual_reasoner import is_visual_goal  # noqa: F401
        saved = ctx["saved"]
        # Live weather and local screen OCR use dedicated, verifiable
        # services. They work even if Gemini is quota-blocked (HTTP 429).
        if re.search(
            r"(?i)(?:размер|разрешени|resolution|rezoluți|rezoluti)"
            r".{0,22}(?:экран|диспле|screen|monitor|ecran)",
            text,
        ):
            from luxai.desktop_actions import execute_desktop_step
            try:
                info = execute_desktop_step({"action": "display_info"})
            except (OSError, RuntimeError, ValueError) as exc:
                info = "Не удалось определить экран: " + str(exc)[:140]
            self._current_route = "локальная конфигурация дисплея"
            self._resolved_command(text, info)
            return True
        if is_weather_question(text):
            self.mic_status.setText(tr("Получаю актуальный прогноз Open-Meteo…"))
            threading.Thread(
                target=self._direct_task_worker, args=(text, "weather"),
                daemon=True, name="JarvisWeather",
            ).start()
            return True
        if wants_screen_read(text):
            self.mic_status.setText(tr("Читаю снимок экрана локально…"))
            threading.Thread(
                target=self._direct_task_worker, args=(text, "screen"),
                daemon=True, name="JarvisScreenOCR",
            ).start()
            return True
        choice = button_choice(text)
        if choice:
            import time
            snapshot = getattr(self, "_screen_snapshot", None)
            if snapshot is None or time.monotonic() - snapshot.captured > 90:
                self._pending_screen_click = choice
                self._start_screen_inspection(text)
            else:
                self._current_route = "Windows UI Automation"
                self._resolved_command(text, self._click_screen_choice(choice))
            return True
        if is_screen_inspection_request(text):
            self._start_screen_inspection(text)
            return True
        # Native input was routed before adaptive/cloud planning above.
        capabilities = command_capabilities_reply(text)
        if capabilities is not None:
            self._current_route = "каталог действий"
            self._resolved_command(text, capabilities)
            return True

        quick = routine_reply(text, reply_language(self.cfg, text))
        if quick is not None:
            self.agent.remember(text, quick)
            self._current_route = "быстрый ответ"
            self._resolved_command(text, quick)
            return True

        from luxai.task_intents import needs_adaptive_task
        if needs_adaptive_task(text):
            self._start_adaptive_task(text)
            return True

        if self.online_planner.enabled():
            provider = self.cfg.get("online_provider", "gemini")
            label = PROVIDERS.get(provider, {}).get("label", provider)
            self.mic_status.setText(
                tr("Шаг 1/2: онлайн-планировщик {0} анализирует запрос…").format(label)
            )
            history = tuple(dict(msg) for msg in self.agent.history[-4:])
            threading.Thread(
                target=self._online_thread, args=(text, history),
                kwargs={"generation": self._command_generation},
                daemon=True, name="JarvisCloudFirst",
            ).start()
            return True

        # No API key / offline: only safe deterministic actions are allowed
        # to report execution. Local GGUF never acts as a CMD terminal.
        self._safe_local_fallback(
            text, "Gemini не подключён или отсутствует API-ключ",
            saved=saved,
        )
        return False

    def _on_extension_chat_reply(self, reply, language):
        """An extension's answer that was computed in the background (chat translation)."""
        if self._closed:
            return
        self.append_message("Jarvis", reply, "#a5b9dc")
        self.mic_status.setText(reply.split("\n")[0][:120])
        if self.cfg.get("tts_enabled", True):
            self._queue_speech(reply, language or reply_language(self.cfg, reply))

    def _on_document_search_reply(self, display, speech, language):
        if self._closed:
            return
        self.append_message("Jarvis", display, "#a5b9dc")
        self.mic_status.setText(display.split("\n", 1)[0][:120])
        if speech and self.cfg.get("tts_enabled", True):
            self._queue_speech(speech, language)

    def _mark_command_failed(self):
        """Carry explicit action failures past localized messages and earlier successful steps."""
        queue = getattr(self, "_command_queue", None)
        if queue:
            queue[0]["outcome_status"] = "failed"
            queue[0].get("parts", []).clear()

    def _execute_registered(self, text, saved, *, confirmed=False):
        if saved.get("ask_before_run") and not confirmed and not self.confirm_action(
                tr("Запустить команду:") + " " + saved["title"], force=True):
            self._resolved_command(text, tr("Команда отменена."))
            return
        if saved.get("steps"):
            self._run_saved_steps(text, saved["steps"])
            return
        plan = {
            "action": saved["action"],
            "target": saved.get("target", ""),
            "location": saved.get("location", "desktop"),
            "appid": saved.get("appid"),
        }
        answer = self.agent.execute_plan(
            text, plan, confirm_callback=self.confirm_action,
        )
        self._current_route = "сохранённая команда"
        if not answer or getattr(self.agent, "last_execution_success", None) is False:
            MainWindow._mark_command_failed(self)
        self._resolved_command(text, answer or tr("Команда не выполнена."))

    def _safe_local_fallback(self, text, reason="", saved=None):
        """Safe non-AI execution fallback; never synthesize fake file actions."""
        try:
            if self.command_registry.disabled_match(text, self.cfg.get("wake_prefix", "Jarvis"), **_command_match_options(self.cfg)):
                self._current_route = "выключенная команда"
                self._resolved_command(text, tr("Эта команда отключена в библиотеке команд."))
                return
            if saved is None:
                saved = self.command_registry.match(
                    text, self.cfg.get("wake_prefix", "Jarvis"),
                    **_command_match_options(self.cfg),
                )
            if saved:
                self._execute_registered(text, saved)
                return
            answer = self.agent.handle_fast(
                text, confirm_callback=self.confirm_action,
            )
        except Exception as exc:
            answer = f"Локальная команда завершилась ошибкой: {exc}"
        if answer is not None:
            self._current_route = "локальный исполнитель (без Gemini)"
            self._resolved_command(text, answer)
            return
        if is_operational_request(text):
            self._current_route = "операция не выполнена"
            diagnostic = (": " + reason) if reason else ""
            self._resolved_command(
                text,
                tr("Системное действие НЕ выполнено{0}. Проверьте Gemini/API или создайте пользовательскую команду.").format(diagnostic),
            )
            return
        self._start_local_chat(text, reason=reason)

    def _run_saved_steps(self, text, steps):
        """Run a verified command's actions in order, with async QTimer pauses."""
        from luxai.action_catalog import validate_step
        try:
            verified = [validate_step(item) for item in steps]
            if not verified:
                raise ValueError("Недопустимое количество действий")
        except (TypeError, ValueError) as exc:
            self._current_route = "ошибка команды"
            MainWindow._mark_command_failed(self)
            self._resolved_command(text, tr("Недопустимая команда: {0}").format(exc))
            return
        self._macro_context = {
            "text": text,
            "steps": verified,
            "index": 0,
            "messages": [],
        }
        self._current_route = "готовая команда"
        self._next_macro_step()

    def _schedule_macro_step(self, milliseconds, context):
        # Timers from a stopped macro must not advance a later macro that
        # happens to start before the old delay expires.
        QTimer.singleShot(milliseconds, lambda: self._next_macro_step()
                          if getattr(self, "_macro_context", None) is context else None)

    def _macro_cloud_ready(self, ctx, no_ai_message, refused_message):
        """A visual macro step needs an image-capable AI and the screenshot consent (audit #44: shared check)."""
        if not self.online_planner.enabled():
            ctx["messages"].append(no_ai_message)
            self._finish_visual_macro()
            return False
        if not self._allow_cloud_screenshots():  # the consent question for cloud screenshots
            ctx["messages"].append(refused_message)
            self._finish_visual_macro()
            return False
        return True

    def _next_macro_step(self):
        if self._closed or not self._processing:
            return
        ctx = getattr(self, "_macro_context", None)
        if not ctx:
            return
        if ctx["index"] >= len(ctx["steps"]):
            output = " ".join(ctx["messages"]) or "Команда выполнена."
            self._macro_context = None
            self._resolved_command(ctx["text"], output)
            return
        step = ctx["steps"][ctx["index"]]
        ctx["index"] += 1
        if MainWindow._macro_flow_step(self, step, ctx):
            return
        if MainWindow._start_research_or_discord_step(self, step, ctx):
            return
        if step["action"] == "visual_click":
            MainWindow._start_visual_click(self, step, ctx)
            return
        if step["action"] == "close_window":
            MainWindow._start_close_window(self, step, ctx)
            return
        if step["action"] == "empty_recycle_bin":
            if not self.confirm_action(
                "⚠ БЕЗВОЗВРАТНО удалить ВСЕ файлы из корзины Windows? "
                "Отменить удаление после этого будет невозможно."
            ):
                ctx["messages"].append("Очистка корзины отменена.")
                self._finish_visual_macro()
                return
            threading.Thread(
                target=self._macro_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisRecycleBin",
            ).start()
            return
        if step["action"] == "tray_minimize":
            if not self.tray_icon or not QSystemTrayIcon.isSystemTrayAvailable():
                ctx["messages"].append("Системный трей недоступен.")
                MainWindow._finish_visual_macro(self)
                return
            self.tray_icon.show()
            self.hide()
            ctx["messages"].append("Jarvis свёрнут в системный трей.")
            self._schedule_macro_step(0, ctx)
            return
        from luxai.action_catalog import WORKER_ACTIONS, confirmation_text
        if step["action"] in WORKER_ACTIONS:
            threading.Thread(
                target=self._macro_worker, args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisLocalMouseStep",
            ).start()
            return
        if step["action"] in {
            "run_cmd", "run_powershell", "app_volume", "voice_female",
            "sleep_pc", "sleep_timer", "shutdown_pc", "restart_pc",
        }:
            from luxai.action_catalog import CATALOG
            title = CATALOG[step["action"]]["title"]
            detail = step["target"]
            question = confirmation_text(step) or (
                "⚠ Подтвердите действие: " + title +
                (("\n\n" + detail) if detail else "") +
                ("\n\nЭто ваша вручную сохранённая команда. "
                 "Она может изменить систему или файлы."
                 if step["action"] in ("run_cmd", "run_powershell") else ""))
            if (step["action"] in ("run_cmd", "run_powershell", "sleep_pc") or confirmation_text(step)) \
                    and not self.confirm_action(question):
                ctx["messages"].append("Действие отменено.")
                MainWindow._finish_visual_macro(self)
                return
            self.mic_status.setText(tr("Выполняется шаг {0}: {1}").format(ctx['index'], title))
            threading.Thread(
                target=self._macro_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True,
                name="JarvisManualAction",
            ).start()
            return
        try:
            # A browser search steals the foreground. An "open Notepad,
            # then type" macro must explicitly verify and focus Notepad.
            if step["action"] == "type_text" and ctx.get("last_opened_app") == "notepad":
                from luxai.research_notepad import _focus_notepad_window
                _focus_notepad_window()
            self.agent.last_execution_success = False
            answer = self.agent.execute_plan(
                ctx["text"], step, confirm_callback=self.confirm_action,
            )
            if answer:
                ctx["messages"].append(str(answer))
            if self.agent.last_execution_success and step["action"] == "open_app":
                ctx["last_opened_app"] = step["target"]
            if not self.agent.last_execution_success:
                ctx["messages"].append(
                    f"Последующие действия не выполнены (шаг {ctx['index']})."
                )
                MainWindow._finish_visual_macro(self)
                return
        except Exception as exc:
            ctx["messages"].append(f"Шаг {ctx['index']}: {exc}")
            MainWindow._finish_visual_macro(self)
            return
        # Schedule instead of recursion so UI remains responsive.
        self._schedule_macro_step(0, ctx)

    def _start_visual_click(self, step, ctx):
        label, clicks = parse_click_target(step["target"])
        if not self.online_planner.enabled():
            ctx["messages"].append("Для визуального клика включите AI с поддержкой изображений.")
            self._finish_visual_macro()
            return
        hwnd = _foreground_hwnd()
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            hwnd = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            ctx["messages"].append(
                "Откройте целевую программу, активируйте её окно и повторите команду."
            )
            self._finish_visual_macro()
            return
        # A screenshot is not sent to the cloud without user consent,
        # even when the voice shortcut was previously saved.
        if not self._allow_cloud_screenshots():
            ctx["messages"].append(tr("Отправка снимка отменена пользователем."))
            self._finish_visual_macro()
            return
        self._last_external_hwnd = hwnd
        self.mic_status.setText(tr("AI анализирует окно для «{0}»…").format(label))
        try:
            get_user32().SetForegroundWindow(hwnd)
        except (AttributeError, OSError):
            pass
        # Let the confirmation dialog disappear before capturing pixels.
        QTimer.singleShot(
            350, lambda: threading.Thread(
                target=self._visual_worker,
                args=(dict(step), ctx["index"], hwnd), kwargs={"context": ctx},
                daemon=True, name="JarvisVisualLocator",
            ).start()
        )

    def _start_close_window(self, step, ctx):
        hwnd = _foreground_hwnd()
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            hwnd = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            ctx["messages"].append("Не найдено активное внешнее окно для закрытия.")
            self._finish_visual_macro()
            return
        if not self.confirm_action(
            "⚠ Закрыть активное окно другой программы? "
            "Несохранённые изменения могут быть потеряны."
        ):
            ctx["messages"].append("Закрытие окна отменено.")
            self._finish_visual_macro()
            return
        try:
            get_user32().SetForegroundWindow(hwnd)
        except (AttributeError, OSError):
            pass
        QTimer.singleShot(
            300, lambda: threading.Thread(
                target=self._macro_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisCloseWindow",
            ).start()
        )

    def _start_research_or_discord_step(self, step, ctx):
        if step["action"] == "research_notepad_facts":
            self.mic_status.setText(tr("Получаю три факта из Википедии и проверяю Блокнот…"))
            threading.Thread(
                target=self._research_notepad_worker,
                args=(step["target"], ctx["index"], ctx),
                daemon=True, name="JarvisResearchNotepad",
            ).start()
            return True
        if step["action"] == "discord_open_dm":
            username = step["target"]
            if not MainWindow._macro_cloud_ready(self, ctx, "Для поиска контакта Discord нужен AI с поддержкой изображений.",
                                                "Передача снимков для поиска Discord отменена."):
                return True
            self.mic_status.setText(tr("Проверяю Discord и открываю чат {0}…").format(username))
            threading.Thread(
                target=self._discord_open_worker,
                args=(username, ctx["index"], ctx),
                daemon=True, name="JarvisDiscordOpenDM",
            ).start()
            return True
        if step["action"] == "discord_screen_review":
            username = step["target"]
            if not MainWindow._macro_cloud_ready(self, ctx, "Нужен AI с поддержкой изображений для поиска в Discord.",
                                                "Отправка снимков в AI отменена."):
                return True
            self.mic_status.setText(tr("Открываю Discord и ищу @{0}…").format(username))
            threading.Thread(
                target=self._discord_review_worker,
                args=(username, ctx["index"], ctx),
                daemon=True, name="JarvisDiscordVisualReview",
            ).start()
            return True
        if step["action"] == "discord_send_text":
            if not MainWindow._macro_cloud_ready(self, ctx, "Для поиска и проверки Discord нужен AI с поддержкой изображений.",
                                                "Передача снимков отменена."):
                return True
            self.mic_status.setText(tr("Discord: проверяю пользователя и готовлю черновик…"))
            threading.Thread(
                target=self._discord_draft_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisDiscordUserTextDraft",
            ).start()
            return True
        if step["action"] == "discord_research_dm":
            _, username = step["target"].rsplit("||", 1)
            if not MainWindow._macro_cloud_ready(self, ctx, "Включите AI с поддержкой анализа изображений для поиска Discord.",
                                                "Согласие на отправку скриншотов не получено."):
                return True
            self.mic_status.setText(tr("Ищу информацию и чат Discord @{0}…").format(username))
            threading.Thread(
                target=self._discord_draft_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisDiscordResearch",
            ).start()
            return True
        return False

    def _run_windows_shortcut(self, step, ctx):
        from luxai.windows_shortcuts import external_target
        preferred = int(getattr(self, "_last_external_hwnd", 0) or 0)
        approved = None
        close_chrome = step.get("action") == "chrome_shortcut" and step["target"] == "close_window"
        if step["target"] == "close" or close_chrome:
            find_target = external_target
            if close_chrome:
                from luxai.chrome_shortcuts import chrome_target
                find_target = chrome_target
            try:
                approved = find_target(preferred)
            except OSError as exc:
                ctx["messages"].append(tr(str(exc)))
                self._finish_visual_macro()
                return
            question = "Закрыть это окно Google Chrome?" if close_chrome else "Закрыть окно другой программы?"
            if not self.confirm_action("⚠ " + tr(question)):
                ctx["messages"].append(tr("Команда отменена."))
                self._finish_visual_macro()
                return
        threading.Thread(
            target=self._macro_worker, args=(step, ctx["index"]),
            kwargs={"context": ctx, "windows_target": (preferred, approved)},
            daemon=True, name="JarvisWindowsShortcut",
        ).start()

    _PAUSES = {"wait_minutes": (60000, "мин"), "wait_seconds": (1000, "сек"), "wait_ms": (1, "мс")}

    def _macro_flow_step(self, step, ctx):
        """Handle steps before the standard macro executor. True when dispatched."""
        if step["action"] in {"windows_shortcut", "office_shortcut", "chrome_shortcut", "telegram_shortcut",
                              "spotify_control", "youtube_control"}:
            MainWindow._run_windows_shortcut(self, step, ctx)
            return True
        if step["action"] == "office_assist":
            MainWindow._prepare_office_composer(self, step["target"], ctx)
            return True
        if step["action"] in MainWindow._PAUSES:
            count = int(step["target"])
            factor, unit = MainWindow._PAUSES[step["action"]]
            self.mic_status.setText(tr("Пауза {0} {1} (шаг {2})").format(count, tr(unit), ctx['index']))
            self._schedule_macro_step(count * factor, ctx)
            return True
        if step["action"] == "run_command":
            MainWindow._insert_command_steps(self, step, ctx)
            return True
        return False

    def _prepare_office_composer(self, target, ctx):
        from luxai.default_office_commands import FORMATS, OFFICE_APPS
        app, _, mode = target.partition(":")
        if self._command_queue and self._command_queue[0].get("origin"):
            ctx["messages"].append(tr("Откройте чат Jarvis на компьютере для работы с Office."))
        else:
            self.show_page(3)
            commands = {
                "word": "Создай документ Word на тему ",
                "excel": "Создай таблицу Excel на тему ",
                "powerpoint": "Создай презентацию PowerPoint на тему ",
            }
            prompt = tr(commands[app]).rstrip() + " "
            if mode == "edit":
                chosen, _ = QFileDialog.getOpenFileName(self, tr("Выберите файл Office"), "",
                                                        f"{OFFICE_APPS[app]} (*.{FORMATS[app]})")
                if not chosen:
                    ctx["messages"].append(tr("Команда отменена."))
                    self._finish_visual_macro()
                    return
                self.attachment_tray.add_paths([chosen])
                prompt = tr("Измени прикреплённый файл:") + " "
            if not self.command.toPlainText().strip():
                self.command.setPlainText(prompt)
                cursor = self.command.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                self.command.setTextCursor(cursor)
            self.command.setFocus()
            ctx["messages"].append(tr("Дополните запрос в чате и отправьте его."))
        self._schedule_macro_step(0, ctx)

    MAX_COMMAND_EXPANSIONS = 20

    def _insert_command_steps(self, step, ctx):
        """«Run command» (0.4.5j): the other command's actions run here, as the next steps of this one.

        At most 20 such insertions per run, so a command that calls itself (directly or through
        another) stops with a message instead of running forever."""
        from luxai.action_catalog import CATALOG, validate_step
        ctx["expansions"] = ctx.get("expansions", 0) + 1
        entry = next((item for item in self.command_registry.entries() if item["id"] == step["target"]), None)
        problem = ""
        if ctx["expansions"] > MainWindow.MAX_COMMAND_EXPANSIONS:
            problem = "Команды вызывают друг друга по кругу — остановлено."
        elif entry is None:
            problem = "Команда для шага «Запустить команду» не найдена (удалена?)."
        elif not entry.get("enabled", True):
            problem = f"Команда «{entry['title']}» выключена."
        if problem:
            ctx["messages"].append(f"Шаг {ctx['index']}: {problem}")
            self._finish_visual_macro()
            return
        inner = entry.get("steps") or [{"action": entry["action"], "target": entry.get("target", ""),
                                        "location": entry.get("location", "desktop"), "appid": entry.get("appid")}]
        inner = [validate_step(item) if item.get("action") in CATALOG else dict(item) for item in inner]
        ctx["steps"][ctx["index"]:ctx["index"]] = inner
        self.mic_status.setText(tr("Выполняю команду «{0}»…").format(entry['title']))
        self._schedule_macro_step(0, ctx)

    def _finish_visual_macro(self):
        ctx = getattr(self, "_macro_context", None)
        if ctx is None:
            return
        MainWindow._mark_command_failed(self)
        output = " ".join(ctx["messages"]) or "Действие не выполнено."
        self._macro_context = None
        self._resolved_command(ctx["text"], output)

    def _research_notepad_worker(self, topic, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            from luxai.research_notepad import write_researched_facts_to_notepad
            result = write_researched_facts_to_notepad(
                topic, cancelled=lambda: self._closed or self._macro_context is not context
            )
            error = ""
        except (ValueError, RuntimeError, OSError) as exc:
            result, error = None, f"{type(exc).__name__}: {str(exc)[:170]}"
        except Exception:
            result, error = None, "Не получилось подтвердить факты или окно Блокнота."
        if not self._closed and self._macro_context is context:
            try:
                self.research_notepad_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_research_notepad_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if (self._closed or ctx is None or not self._processing
                or ctx["index"] != index):
            return
        if error or result is None:
            ctx["messages"].append(
                "Запись фактов в Блокнот не выполнена: " + (error or "")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _discord_open_worker(self, username, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            from luxai.discord_navigation import open_discord_contact
            result = open_discord_contact(
                self.online_planner, username,
                confirm_candidate=lambda spoken, displayed:
                    self._confirm_discord_contact_in_ui(spoken, displayed, context),
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (ValueError, OSError, RuntimeError) as exc:
            result, error = None, f"{type(exc).__name__}: {str(exc)[:180]}"
        except Exception:
            result, error = None, "Не получилось подтвердить открытие чата Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_open_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_discord_open_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if (self._closed or ctx is None or not self._processing
                or ctx["index"] != index):
            return
        if error or result is None:
            ctx["messages"].append(
                "Discord: чат не открыт или не подтверждён. " + (error or "")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _discord_review_worker(self, username, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            result = run_discord_screen_review(
                self.online_planner, username,
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            result = None
            if isinstance(exc, ValueError) and "Control not found" in str(exc):
                error = (
                    "Discord не подтвердил точного пользователя или заголовок чата. "
                    "Снимки могут остаться локально; сообщений не отправлено."
                )
            else:
                error = f"{type(exc).__name__}: {str(exc)[:170]}"
        except Exception:
            result, error = None, "Не удалось безопасно исследовать окно Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_review_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_discord_review_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or ctx is None or not self._processing or ctx["index"] != index:
            return
        if result is None or error:
            ctx["messages"].append(
                "Discord: последовательность остановлена. " +
                (error or "результат не получен.")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _confirm_discord_contact_in_ui(self, spoken, displayed, context):
        """Ask the GUI thread before clicking a visually similar contact.

        A background worker must never show Qt dialogs directly. This
        bounded handoff prevents waiting forever when the window is closed
        or another command supersedes the current one.
        """
        response = {
            "spoken": spoken, "displayed": displayed,
            "context": context, "event": threading.Event(),
            "approved": False,
        }
        if self._closed or context is None or self._macro_context is not context:
            return False
        self.discord_contact_prompt.emit(response)
        for _ in range(360):  # at most 90 s for an interactive decision
            if response["event"].wait(0.25):
                return bool(response["approved"])
            if self._closed or self._macro_context is not context:
                return False
        return False

    def _on_discord_contact_prompt(self, response):
        ctx = getattr(self, "_macro_context", None)
        try:
            if (self._closed or not self._processing or
                    ctx is None or ctx is not response["context"]):
                return
            response["approved"] = bool(self.confirm_action(
                "⚠ Discord: имя, которое вы произнесли: "
                f"«{response['spoken']}».\n"
                "На снимке найден отдельный пользователь: "
                f"«{response['displayed']}».\n\n"
                "Это ТОТ ЖЕ САМЫЙ человек? Нажмите Да только "
                "после личной проверки имени. При Нет Jarvis "
                "не откроет беседу и ничего не отправит."
            ))
        finally:
            response["event"].set()

    def _discord_draft_worker(self, step, index, context=None):
        context = context or getattr(self, "_macro_context", None)
        if self._closed or context is None or self._macro_context is not context:
            return
        try:
            if step["action"] == "discord_send_text":
                from luxai.discord_research import validate_discord_text_target
                person, message = validate_discord_text_target(step["target"])
                target = "Direct user message||" + person
            else:
                target, message = step["target"], None
            draft = prepare_discord_draft(
                self.online_planner, target, message_override=message,
                confirm_candidate=lambda spoken, displayed: (
                    self._confirm_discord_contact_in_ui(
                        spoken, displayed, context
                    )
                ),
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (OSError, RuntimeError, ValueError) as exc:
            draft = None
            # Do not expose chat screenshots, provider bodies or credentials.
            if isinstance(exc, ValueError) and (
                "Control not found" in str(exc)
                or "unambiguously" in str(exc)
            ):
                error = (
                    "Discord не показал однозначного пользователя или поле сообщения. "
                    "Проверьте написание ника в Discord и повторите команду; "
                    "ничего не было отправлено."
                )
            else:
                error = str(exc)[:220]
        except Exception:
            draft, error = None, "Не удалось подготовить сообщение в Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_draft_ready.emit(index, draft, error, context)
            except RuntimeError:
                pass

    def _on_discord_draft_ready(self, index, draft, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or ctx is None or not self._processing or ctx["index"] != index:
            return
        if draft is None:
            ctx["messages"].append(
                "Discord: сообщение не отправлено. " +
                (error or "Не удалось уверенно найти нужного пользователя.")
            )
            self._finish_visual_macro()
            return
        preview = (
            "⚠ "
            f"Получатель Discord: @{draft.username}\n"
            f"Подготовленный текст:\n\n{draft.message}\n\n"
            "Перед отправкой Jarvis проверит имя адресата и поле сообщения "
            "по НОВОМУ снимку Discord. После этого он заменит содержимое "
            "этого поля ТОЧНЫМ текстом, который показан выше, и нажмёт Enter. "
            "Если диалог, поле ввода или окно не распознаны однозначно, "
            "отправка отменяется. Разрешить такую проверку, замену черновика "
            "и отправку?"
        )
        if not self.confirm_action(preview):
            ctx["messages"].append(
                "Отправка отменена. Черновик остался в Discord, Enter не нажимался."
            )
            self._finish_visual_macro()
            return
        self.mic_status.setText(
            tr("Проверяю чат @{0} и подготавливаю одобренный текст…").format(draft.username)
        )
        threading.Thread(
            target=self._discord_send_worker,
            args=(draft, ctx["index"], ctx),
            daemon=True, name="JarvisDiscordVerifiedSend",
        ).start()

    def _discord_send_worker(self, draft, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            result = submit_discord_draft(
                draft, self.online_planner,
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (OSError, RuntimeError, ValueError) as exc:
            result = None
            if isinstance(exc, ValueError) and (
                "Control not found" in str(exc) or "unambiguously" in str(exc)
            ):
                error = (
                    "Не смог однозначно подтвердить имя получателя или найти "
                    "поле ввода в Discord на новом снимке. Ничего не отправлено."
                )
            else:
                error = f"{type(exc).__name__}: {str(exc)[:160]}"
        except Exception:
            result, error = None, "Не удалось безопасно проверить отправку Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_send_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_discord_send_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or ctx is None or not self._processing or ctx["index"] != index:
            return
        if result is None or error:
            ctx["messages"].append(
                "Discord: сообщение не отправлено. " + (error or "проверка не пройдена.")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _visual_worker(self, step, index, hwnd, context=None):
        context = context or getattr(self, "_macro_context", None)
        if self._closed or context is None or self._macro_context is not context:
            return
        try:
            label, count = parse_click_target(step["target"])
            screenshot = capture_window(hwnd)
            point = find_visual_target(self.online_planner, label, screenshot, precise=True)
            result = {"capture": screenshot, "point": point, "count": count, "label": label,
                      "macro_context": context}
            error = ""
        except Exception as exc:
            result = None
            # Never show cloud response bodies or image bytes to the UI.
            import urllib.error
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 404, 415, 422):
                error = (
                    "Выбранная модель не смогла обработать изображение. "
                    "Выберите Gemini или OpenAI с поддержкой зрения."
                )
            elif isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                error = "Лимит запросов облачного AI достигнут (HTTP 429)."
            elif isinstance(exc, ValueError) and "Control not found" in str(exc):
                error = (
                    "Элемент не найден на выбранном экране. "
                    "Убедитесь, что открыта НУЖНАЯ программа, "
                    "а кнопка или пользователь действительно виден в ней."
                )
            else:
                error = f"{type(exc).__name__}: {str(exc)[:180]}"
        if not self._closed and self._macro_context is context:
            try:
                self.visual_step_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_visual_step_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if result and result.get("macro_context", ctx) is not ctx:
            return
        if self._closed or not ctx or not self._processing or ctx["index"] != index:
            return
        if result is None or error:
            ctx["messages"].append(
                "Визуальное действие не выполнено: " + (error or "объект не найден")
            )
            self._finish_visual_macro()
            return
        try:
            click_visual_target(result["capture"], result["point"], result["count"])
            ctx["messages"].append(
                f"Нажал {result['count']} раз(а) на «{result['label']}» "
                f"в точке {result['point']}."
            )
        except Exception as exc:
            ctx["messages"].append(
                "Окно изменилось или клик не выполнен: " + str(exc)[:180]
            )
            self._finish_visual_macro()
            return
        self._schedule_macro_step(0, ctx)

    def _macro_worker(self, step, index, context=None, *, windows_target=None):
        context = context or getattr(self, "_macro_context", None)
        if self._closed or context is None or self._macro_context is not context:
            return
        from luxai.desktop_actions import execute_desktop_step
        try:
            if step["action"] in ("ui_wait_text", "ui_wait_gone"):
                output = execute_desktop_step(
                    step, cancelled=lambda: self._closed or self._macro_context is not context,
                )
            elif windows_target is None:
                output = execute_desktop_step(step)
            else:
                preferred, approved = windows_target
                output = execute_desktop_step(step, preferred_hwnd=preferred, approved_window=approved)
            ok = True
        except Exception as exc:
            output = str(exc)
            ok = False
        if windows_target is not None or step["action"] == "steam_page":
            output = tr(output, reply_language(self.cfg, context["text"]))
        if not self._closed and self._macro_context is context:
            try:
                self.macro_step_ready.emit(index, ok, output, context)
            except RuntimeError:
                pass

    def _on_macro_step_ready(self, index, ok, message, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or not ctx or not self._processing or ctx["index"] != index:
            return
        if message:
            ctx["messages"].append(message if ok else f"Шаг {index}: {message}")
        if not ok:
            ctx["messages"].append("Оставшиеся действия не выполнены.")
            MainWindow._finish_visual_macro(self)
        else:
            self._schedule_macro_step(0, ctx)

    def _allow_cloud_screenshots(self):
        """Request permission once per run, not for every screenshot."""
        if getattr(self, "_visual_upload_consent_session", False):
            return True
        approved = self.confirm_action(
            "⚠ Разрешить отправку снимков окон выбранному облачному AI "
            "для визуальных команд до закрытия Jarvis? Изображения могут "
            "содержать личные сообщения и другие данные. Локальные снимки "
            "не отправляются. Отправка сообщений по-прежнему требует "
            "отдельного подтверждения."
        )
        if approved:
            self._visual_upload_consent_session = True
        return bool(approved)

    def _start_visual_reasoner(self, text, feedback=""):
        self._start_adaptive_task(text, feedback=feedback)

    def _task_memory(self):
        from luxai.task_memory import TaskMemory
        if getattr(self, "_agent_memory", None) is None:
            self._agent_memory = TaskMemory()
        return self._agent_memory

    def _restore_pending_adaptive_task(self):
        """Offer the saved question after restart without replaying actions."""
        if self._closed or getattr(self, "_pending_agent_task", None) or self._processing:
            return
        try:
            saved = self._task_memory().latest_waiting_task()
            if not saved:
                return
            checkpoint = saved.get("checkpoint", {})
            question = checkpoint.get("pending_question", "")
            if not question:
                return
            from luxai.desktop_agent import DesktopRuntime
            runtime = DesktopRuntime(saved["goal"], self.online_planner, self.cfg)
            runtime.restore_checkpoint(checkpoint)
            self._pending_agent_task = {"task_id": saved["id"], "runtime": runtime}
            self._adaptive_runtime = runtime
            notice = {"ru": "Продолжение сохранённой задачи: ", "en": "Continue the saved task: ",
                      "ro": "Continuarea sarcinii salvate: "}[reply_language(self.cfg, saved["goal"])]
            self.append_message("Jarvis", notice + saved["goal"] + "\n" + question, "#a5b9dc")
            self.mic_status.setText(question)
        except (ValueError, OSError):
            # Preserve unreadable memory and keep ordinary commands available.
            self.mic_status.setText({"ru": "Не удалось прочитать память задач.", "en": "Task memory could not be read.",
                                     "ro": "Memoria sarcinilor nu a putut fi citită."}[reply_language(self.cfg)])

    def _start_adaptive_task(self, text, *, runtime=None, task_id=None, clarification=None, feedback=""):
        from luxai.desktop_agent import DesktopRuntime
        import uuid
        token = uuid.uuid4().hex
        self._adaptive_token = token
        if runtime is None:
            runtime = DesktopRuntime(text, self.online_planner, self.cfg,
                                     preferred_hwnd=getattr(self, "_last_external_hwnd", 0),
                                     screenshots_allowed=getattr(self, "_visual_upload_consent_session", False))
        self._adaptive_runtime = runtime
        runtime.feedback = feedback
        self._current_route = "AI → инструмент → наблюдение → проверка"
        self.mic_status.setText({"ru": "Планирую следующий проверяемый шаг…", "en": "Planning the next verifiable step…", "ro": "Planific următorul pas verificabil…"}[reply_language(self.cfg, text)])
        threading.Thread(target=self._adaptive_task_worker,
                         args=(token, text, runtime, task_id, clarification, feedback),
                         daemon=True, name="JarvisAdaptiveTask").start()

    def _on_steam_game_ready(self, token, text, plan):
        if self._closed or self._adaptive_token != token or not self._processing or self._active_text != text:
            return
        self._adaptive_token = None
        self._adaptive_runtime = None
        self._start_native_plan(text, plan)

    def _adaptive_task_worker(self, token, text, runtime, task_id, clarification, feedback):
        from luxai.desktop_agent import CloudTaskDecider
        from luxai.task_agent import run_task, TaskResult
        try:
            if not (task_id or clarification or feedback or runtime.cancel_event.is_set()):
                from luxai.command_registry import APP_TARGETS
                from luxai.steam_games import installed_steam_game, steam_launch_title
                title = steam_launch_title(text)
                match = (installed_steam_game(title) if title and
                         getattr(runtime, "direct_app", None) not in APP_TARGETS else None)
                if match is not None:
                    if not self._closed and self._adaptive_token == token and not runtime.cancel_event.is_set():
                        appid, name = match
                        self.steam_game_ready.emit(token, text, {
                            "action": "steam_verified", "target": name, "appid": appid,
                        })
                    return
            memory = self._task_memory()
            from luxai.ui_memory import progress_label

            def progress(event):
                stage = progress_label(event)
                if stage:
                    self.adaptive_task_progress.emit(token, stage)

            result = run_task(text, CloudTaskDecider(runtime), runtime, memory=memory,
                              task_id=task_id, clarification=clarification,
                              cancelled=lambda: self._closed or self._adaptive_token != token or runtime.cancel_event.is_set(),
                              progress=progress)
            if feedback and result.task_id:
                memory.record_feedback(result.task_id, feedback)
            if result.verified and runtime.executed_steps:
                try:
                    memory.save_procedure(result.task_id, runtime.executed_steps,
                                          {"kind": "verified_goal", "summary": result.summary}, approved=True)
                except (ValueError, OSError):
                    # A verified current result is not undone by an optional
                    # learning failure. Tool authority is never learned here.
                    pass
        except Exception as exc:
            result = TaskResult(task_id or "", "failed", f"{type(exc).__name__}: {str(exc)[:300]}")
        if not self._closed:
            try:
                self.adaptive_task_ready.emit(token, text, result)
            except RuntimeError:
                pass

    def _on_adaptive_progress(self, token, stage):
        if token == self._adaptive_token and self._processing and not self._closed:
            self.mic_status.setText("Jarvis: " + stage)

    def _on_adaptive_task_ready(self, token, text, result):
        if self._closed or token != self._adaptive_token or not self._processing or self._active_text != text:
            return
        runtime = self._adaptive_runtime
        self._adaptive_token = None
        if runtime and runtime.screenshots_allowed:
            self._visual_upload_consent_session = True
        if result.status == "waiting":
            self._pending_agent_task = {"task_id": result.task_id, "runtime": runtime}
            if self._command_queue and self._command_queue[0]["parts"]:
                current = self._command_queue[0]
                self._command_queue.insert(1, {
                    "parts": list(current["parts"]), "answers": [], "routes": [],
                    "original_text": current.get("original_text", ""),
                })
                current["parts"].clear()
            answer = result.question
        else:
            self._pending_agent_task = None
            answer = result.summary
            if result.status != "completed":
                observed = next((step.get("summary", "") for step in reversed(result.steps) if step.get("summary")), "")
                prefix = {
                    "ru": "Результат пока не подтверждён.", "en": "The result is not yet verified.", "ro": "Rezultatul nu este încă verificat.",
                }[reply_language(self.cfg, text)]
                answer = prefix + " " + (observed or answer)
            self._adaptive_runtime = None
        if self._command_queue:
            self._command_queue[0]["outcome_status"] = result.status
        self._resolved_command(text, answer)

    def _cancel_adaptive_task(self):
        pending = getattr(self, "_pending_agent_task", None)
        runtime = getattr(self, "_adaptive_runtime", None) or (pending or {}).get("runtime")
        if runtime:
            runtime.cancel_event.set()
        if pending:
            try:
                self._task_memory().set_state(pending["task_id"], "cancelled", summary="Cancelled by user")
            except (ValueError, OSError):
                pass
        self._pending_agent_task = None
        self._adaptive_runtime = None
        self._adaptive_token = None
        answer = {"ru": "Задача отменена.", "en": "Task cancelled.", "ro": "Sarcina a fost anulată."}[reply_language(self.cfg)]
        if self._processing and self._active_text:
            self._resolved_command(self._active_text, answer)
        else:
            self.append_message("Jarvis", answer, "#a5b9dc")
            self.mic_status.setText(answer)
            self._dispatch_command()

    def _visual_reasoner_worker(self, text, feedback):
        try:
            from luxai.visual_reasoner import run_visual_reasoner
            answer = run_visual_reasoner(
                self.online_planner, text, feedback=feedback,
                preferred_hwnd=getattr(self, "_last_external_hwnd", 0),
                cancelled=lambda: (
                    self._closed or not self._processing
                    or self._active_text != text
                ),
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = (
                "Визуальная задача остановлена: " +
                f"{type(exc).__name__}: {str(exc)[:180]}"
            )
        except Exception:
            answer = "Визуальный агент остановился без подтверждённого результата."
        if not self._closed:
            try:
                self.visual_reasoner_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_visual_reasoner_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "AI: наблюдение → действие → проверка"
        self._resolved_command(text, answer)

    def _start_discord_call_visual(self, text, username):
        """Initiate one explicit voice call via the verified individual DM."""
        self._current_route = "Discord: голосовой звонок"
        if not self.online_planner.enabled():
            self._resolved_command(text, tr("Для звонка через интерфейс Discord нужен AI с поддержкой изображений."))
            return
        if not self._allow_cloud_screenshots():
            self._resolved_command(text, tr("Звонок Discord отменён: анализ снимков не разрешён."))
            return
        self.mic_status.setText(tr("Ищу пользователя Discord и кнопку голосового вызова…"))
        threading.Thread(
            target=self._discord_call_visual_worker, args=(text, username),
            daemon=True, name="JarvisDiscordVoiceCall",
        ).start()

    def _discord_call_visual_worker(self, text, username):
        try:
            from luxai.discord_call_visual import call_discord_user
            answer = call_discord_user(
                self.online_planner, username,
                cancelled=lambda: self._closed or not self._processing
                or self._active_text != text,
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = "Не удалось безопасно начать звонок Discord: " + str(exc)[:180]
        except Exception:
            answer = "Не удалось безопасно проверить звонок Discord."
        if not self._closed:
            try:
                self.discord_call_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_discord_call_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Discord: проверка голосового вызова"
        self._resolved_command(text, answer)

    def _start_discord_quick(self, text, action):
        """Discord shortcut (instant) or one-screenshot status check."""
        language = reply_language(self.cfg, text)
        if action == "status":
            if not self.online_planner.enabled():
                self._resolved_command(text, tr("Для проверки Discord нужен AI с изображениями."))
                return
            if not self._allow_cloud_screenshots():
                self._resolved_command(text, tr("Анализ окна Discord отменён."))
                return
            self._current_route = "Discord: быстрая проверка"
            self.mic_status.setText(tr("Смотрю на Discord…"))
        else:
            self._current_route = tr("Discord: горячая клавиша") + " " + action
        threading.Thread(target=self._discord_quick_worker, args=(text, action, language),
                         daemon=True, name="JarvisDiscordQuick").start()

    def _discord_quick_worker(self, text, action, language):
        from luxai import discord_shortcuts
        try:
            if action == "status":
                answer = discord_shortcuts.discord_quick_status(
                    self.online_planner, language,
                    cancelled=lambda: self._closed or not self._processing or self._active_text != text)
            else:
                answer = discord_shortcuts.run_discord_shortcut(action, language)
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = "Discord: " + str(exc)[:180]
        except Exception:
            answer = "Не удалось выполнить действие в Discord."
        if not self._closed:
            try:
                self.discord_quick_ready.emit(text, action, answer)
            except RuntimeError:
                pass

    def _on_discord_quick_ready(self, text, action, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._resolved_command(text, answer)

    # -- Discord mic / headphones without the cloud (0.4.2o) ------------------------------
    def _start_discord_audio_offline(self, text, kind):
        """Read and press Discord's real buttons through UI Automation; the screenshot way only if unreadable."""
        if kind == "mic":
            from luxai.voice_desktop import discord_mic_visual_mode
            mode = {"mute": "off", "unmute": "on"}.get(discord_mic_visual_mode(text) or "", "toggle")
        else:
            from luxai.discord_headphones_visual import discord_headphones_mode
            mode = discord_headphones_mode(text) or "toggle"
        self._current_route = "Discord: кнопки без облака"
        self.mic_status.setText("Discord…")
        language = reply_language(self.cfg, text)

        def worker():
            try:
                from luxai.discord_audio import set_discord_audio
                answer = set_discord_audio(kind, mode, language) or ""
            except Exception:
                answer = ""
            if not self._closed:
                try:
                    self.discord_audio_offline_ready.emit(text, kind, answer)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True, name="JarvisDiscordAudio").start()

    def _on_discord_audio_offline_ready(self, text, kind, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        if answer:
            self._resolved_command(text, answer)
            return
        # The buttons could not be read: the screenshot way if a cloud AI is on, else Discord's own toggle.
        if self.online_planner.enabled():
            (self._start_discord_mic_screenshot if kind == "mic" else self._start_discord_headphones_screenshot)(text)
            return
        try:
            from luxai.discord_audio import force_toggle
            answer = force_toggle(kind, reply_language(self.cfg, text))
        except Exception as exc:
            answer = "Discord: " + str(exc)[:160]
        self._resolved_command(text, answer)

    def _start_discord_headphones_visual(self, text):
        self._start_discord_audio_offline(text, "deaf")

    def _start_discord_headphones_screenshot(self, text):
        if not self.online_planner.enabled():
            self._resolved_command(text, tr("Для проверки наушников Discord нужен AI с изображениями."))
            return
        if not self._allow_cloud_screenshots():
            self._resolved_command(text, tr("Анализ окна Discord отменён."))
            return
        self._current_route = "Discord: проверка состояния наушников"
        self.mic_status.setText(tr("Проверяю наушники Discord…"))
        threading.Thread(
            target=self._discord_headphones_worker,
            args=(text,), daemon=True, name="JarvisDiscordHeadphones",
        ).start()

    def _discord_headphones_worker(self, text):
        try:
            from luxai.discord_headphones_visual import discord_headphones_mode, set_discord_headphones
            answer = set_discord_headphones(
                self.online_planner, mode=discord_headphones_mode(text) or "off",
                cancelled=lambda: self._closed or not self._processing or self._active_text != text,
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = "Не удалось проверить наушники Discord: " + str(exc)[:180]
        except Exception:
            answer = "Не удалось безопасно проверить наушники Discord."
        if not self._closed:
            try:
                self.discord_headphones_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_discord_headphones_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Discord: состояние наушников проверено"
        self._resolved_command(text, answer)

    def _start_steam_profile_lookup(self, text):
        """Native Steam activation followed by consented visual account read."""
        self._current_route = "Steam: проверка своего аккаунта"
        if not self.online_planner.enabled():
            self._resolved_command(
                text, tr("Для чтения имени в Steam требуется онлайн AI с анализом изображений.")
            )
            return
        if not self._allow_cloud_screenshots():
            self._resolved_command(text, tr("Анализ окна Steam отменён."))
            return
        self.mic_status.setText(tr("Открываю Steam и проверяю имя аккаунта…"))
        threading.Thread(
            target=self._steam_profile_worker,
            args=(text,), daemon=True, name="JarvisSteamOwnProfile",
        ).start()

    def _steam_profile_worker(self, text):
        try:
            from luxai.steam_profile_visual import read_own_steam_nickname
            result = read_own_steam_nickname(
                self.online_planner,
                cancelled=lambda: self._closed or not self._processing
                or self._active_text != text,
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            result = "Не удалось подтвердить ник в Steam: " + str(exc)[:180]
        except Exception:
            result = "Не удалось безопасно проверить ник в окне Steam."
        if not self._closed:
            try:
                self.steam_profile_ready.emit(text, result)
            except RuntimeError:
                pass

    def _on_steam_profile_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Steam: прочитано из окна аккаунта"
        self._resolved_command(text, answer)

    def _run_direct_input(self, text, steps):
        """Act on explicitly spoken keyboard/mouse input without prompts.

        This only accepts local validated keyboard/mouse operations and a
        currently focused external application. It cannot authorize a cloud
        screenshot, a Discord message, scripts, deletion or shutdown.
        """
        from luxai.action_catalog import validate_step
        from luxai.screen_interact import _valid_external_window, _foreground_hwnd
        allowed = {
            "press_key", "key_sequence", "hotkey", "press_enter",
            "save_document", "type_text", "mouse_click", "mouse_right_click",
            "mouse_double_click", "mouse_middle_click", "mouse_move",
            "mouse_scroll", "wait_seconds",
        }
        try:
            if not 1 <= len(steps) <= 8:
                raise ValueError("Invalid input sequence")
            safe = [validate_step(step) for step in steps]
            if any(step["action"] not in allowed for step in safe):
                raise PermissionError("This action needs its dedicated tool")
            hwnd = _foreground_hwnd()
            _valid_external_window(hwnd)
            if self.isActiveWindow():
                raise RuntimeError("Сначала выберите окно другой программы.")
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            self._current_route = "Windows: локальные клавиши и мышь"
            self._resolved_command(text, tr("Не удалось отправить ввод:") + " " + str(exc)[:145])
            return
        self._current_route = "Windows: локальные клавиши и мышь"
        if len(safe) > 1:
            self._run_saved_steps(text, safe)
            return
        self.agent.last_execution_success = False
        # These actions have no mandatory approval in the execution allowlist.
        # Never use a universal 'approve anything' callback.
        result = self.agent.execute_plan(
            text, safe[0], confirm_callback=lambda _: False,
        ) or "Не удалось выполнить ввод."
        self._resolved_command(text, result)

    def _start_discord_mic_visual(self, text):
        self._start_discord_audio_offline(text, "mic")

    def _start_discord_mic_screenshot(self, text):
        """Restore a specific local visual command without cloud macro planning."""
        if not self.online_planner.enabled():
            self._current_route = "Discord: визуальное управление"
            self._resolved_command(
                text, tr("Для визуального поиска кнопки микрофона в Discord "
                "нужен включённый AI с поддержкой изображений и API-ключ.")
            )
            return
        approved = self._allow_cloud_screenshots()
        if not approved:
            self._current_route = "Discord: визуальное управление"
            self._resolved_command(text, tr("Визуальное управление микрофоном отменено."))
            return
        self.mic_status.setText(tr("Проверяю окно Discord и кнопку микрофона…"))
        threading.Thread(
            target=self._discord_mic_visual_worker,
            args=(text,), daemon=True, name="JarvisDiscordMicVisual",
        ).start()

    def _discord_mic_visual_worker(self, text):
        try:
            from luxai.discord_mic_visual import click_discord_microphone_by_screenshot
            from luxai.voice_desktop import discord_mic_visual_mode
            answer = click_discord_microphone_by_screenshot(
                self.online_planner,
                mode=discord_mic_visual_mode(text) or "toggle",
                cancelled=lambda: (
                    self._closed or not self._processing or self._active_text != text
                ),
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            if isinstance(exc, ValueError) and (
                "Control not found" in str(exc) or "unambiguously" in str(exc)
            ):
                answer = (
                    "Не нашёл однозначно кнопку микрофона в окне Discord. "
                    "Клик не выполнен."
                )
            else:
                answer = (
                    "Не удалось безопасно нажать кнопку Discord: "
                    f"{type(exc).__name__}: {str(exc)[:170]}"
                )
        except Exception:
            answer = "Не удалось безопасно выполнить визуальную команду Discord."
        if not self._closed:
            try:
                self.discord_mic_visual_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_discord_mic_visual_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Discord: визуальное управление"
        self._resolved_command(text, answer)

    def _direct_macro_worker(self, text, generation=None):
        try:
            from luxai.macro_planner import (
                validate_generated_macro, plan_known_visual_sequence, detect_discord_text_request,
            )
            review_user = detect_discord_screen_review(text)
            from luxai.discord_navigation import detect_discord_open_dm
            from luxai.research_notepad import detect_research_notepad
            open_user = detect_discord_open_dm(text)
            facts_topic = detect_research_notepad(text)
            parsed = detect_research_dm_request(text)
            requested_text = detect_discord_text_request(text)
            known = None
            if not review_user and not parsed and not open_user and not facts_topic:
                known = plan_known_visual_sequence(text)
            if requested_text:
                person, content = requested_text
                proposal = validate_generated_macro({"steps": [{"action": "discord_send_text", "target": person + "||" + content}]}, text)
                error = "" if proposal else "Не удалось подтвердить пользователя или точный текст сообщения."
            elif facts_topic:
                proposal = validate_generated_macro(
                    {"steps": [{"action": "research_notepad_facts", "target": facts_topic}]},
                    text,
                )
                error = "" if proposal else "Не удалось определить тему исследования."
            elif open_user:
                proposal = validate_generated_macro(
                    {"steps": [{"action": "discord_open_dm", "target": open_user}]},
                    text,
                )
                error = "" if proposal else "Не удалось определить контакт Discord."
            elif review_user:
                proposal = validate_generated_macro(
                    {"steps": [{"action": "discord_screen_review",
                                 "target": review_user}]}, text,
                )
                error = "" if proposal else "Не удалось определить пользователя Discord."
            elif looks_like_discord_screen_review(text):
                proposal = None
                error = (
                    "Я понял, что это команда для поиска пользователя в переписке, "
                    "но не могу уверенно определить название приложения или имя. "
                    "Повторите запрос, чётко произнеся Discord и имя пользователя."
                )
            elif parsed:
                topic, username = parsed
                proposal = validate_generated_macro(
                    {"steps": [{"action": "discord_research_dm",
                                 "target": topic + "||" + username}]},
                    text,
                )
                error = "" if proposal else "Не удалось определить тему или получателя."
            elif known:
                proposal, error = known, ""
            else:
                proposal = self.online_planner.plan_macro(text)
                error = self.online_planner.last_error if proposal is None else ""
        except Exception:
            proposal, error = None, "Не удалось обработать команду."
        if (not self._closed and (generation is None
                or generation == getattr(self, "_command_generation", 0))):
            try:
                if generation is None:
                    self.direct_macro_ready.emit(text, proposal, error)
                else:
                    self.direct_macro_ready.emit(text, proposal, error, generation)
            except RuntimeError:
                pass

    def _on_direct_macro_ready(self, text, proposal, error, generation=None):
        if generation is not None and generation != getattr(self, "_command_generation", 0):
            return
        if self._closed or not self._processing or self._active_text != text:
            return
        if proposal is None:
            self._current_route = "AI визуальных действий"
            self._resolved_command(
                text, tr("Команда не выполнена:") + " " + (error or tr("нет подходящего плана"))
            )
            return
        steps = proposal.get("steps", [])
        if not steps:
            self._resolved_command(text, tr("AI не нашёл допустимых действий."))
            return
        from luxai.macro_planner import detect_discord_text_request, validate_generated_macro
        requested_message = detect_discord_text_request(text)
        if (requested_message and len(steps) == 1 and steps[0].get("action") == "discord_send_text"
                and steps[0].get("target") == "||".join(requested_message)
                and validate_generated_macro(proposal, text) is not None):
            # The user already requested this exact recipient and message.
            # The dedicated executor still verifies the contact and requests
            # final send approval after showing the actual prepared draft.
            self._run_saved_steps(text, steps)
            return
        summary = "\n".join(
            f"{i}. {describe_step(step)}" for i, step in enumerate(steps, 1)
        )
        if not self.confirm_action(
            "⚠ AI предлагает выполнить следующую последовательность:\n" +
            summary[:1600] + "\n\nПродолжить?"
        ):
            self._resolved_command(text, tr("Команда отменена пользователем."))
            return
        self._run_saved_steps(text, steps)

    def _online_thread(self, text, history, generation=None):
        try:
            proposal = self.online_planner.plan(text, history=history)
        except Exception:
            proposal = None
        if (not self._closed and (generation is None
                or generation == getattr(self, "_command_generation", 0))):
            try:
                self.online_plan_ready.emit(text, proposal, getattr(self, "_command_generation", 0) if generation is None else generation)
            except RuntimeError:
                pass

    def _on_online_plan(self, text, proposal, generation=None):
        if generation is not None and generation != getattr(self, "_command_generation", 0):
            return
        if self._closed or not self._processing or text != self._active_text:
            return
        provider = self.cfg.get("online_provider", "openai")
        label = PROVIDERS.get(provider, {}).get("label", provider)
        if not proposal:
            error = self.online_planner.last_error or "не удалось получить план"
            self.mic_status.setText(tr("Ошибка онлайн-планировщика:") + " " + error)
            self._safe_local_fallback(text, f"{label}: {error}")
            return

        if (
            proposal.get("action") == "reply"
            and is_operational_request(text)
            and suspicious_completion_reply(proposal.get("reply", ""))
        ):
            # An LLM claiming an action succeeded is NOT an execution trace.
            self._safe_local_fallback(
                text,
                f"{label} прислал текст вместо исполняемого плана",
            )
            return

        self.mic_status.setText(
            tr("Шаг 2/2: локальный исполнитель выполняет план {0}…").format(label)
        )
        try:
            answer = self.agent.execute_plan(
                text, proposal, confirm_callback=self.confirm_action,
            )
        except Exception as exc:
            answer = f"Локальный исполнитель завершился ошибкой: {exc}"
        if answer is not None:
            if getattr(self.agent, "last_execution_success", False):
                learned = self.command_registry.learn(
                    text, proposal, success=True,
                )
                if learned:
                    self.commands_page.refresh()
            self._current_route = "Gemini → Windows" if provider == "gemini" else (label + " → Windows")
            self._resolved_command(text, answer)
        else:
            self._safe_local_fallback(
                text, f"план {label} не поддержан локальным исполнителем",
            )

    def _start_local_chat(self, text, reason=""):
        if not self.cfg.get("local_llm_fallback_enabled", True):
            self._current_route = "без тяжёлой модели"
            answer = {
                "ru": "Облачный ИИ недоступен. Проверьте API-ключ и соединение. Простые команды работают без ИИ.",
                "en": "Cloud AI is unavailable. Check your API key and connection. Simple commands work without AI.",
                "ro": "AI-ul cloud nu este disponibil. Verifică cheia API și conexiunea. Comenzile simple funcționează fără AI.",
            }[reply_language(self.cfg, text)]
            self._resolved_command(text, answer)
            return
        self._current_route = "локальный GGUF"
        suffix = f" ({reason})" if reason else ""
        self.mic_status.setText(tr("Локальный ИИ готовит ответ…") + suffix)
        threading.Thread(
            target=self._local_thread, args=(text,),
            kwargs={"generation": getattr(self, "_command_generation", 0)},
            daemon=True, name="JarvisLocalChat",
        ).start()

    def _local_thread(self, text, generation=None):
        try:
            answer = self.agent.handle_chat(text)
        except Exception as exc:
            answer = self._error_message(exc)
        if (not self._closed and (generation is None
                or generation == getattr(self, "_command_generation", 0))):
            try:
                self.local_reply_ready.emit(text, answer, getattr(self, "_command_generation", 0) if generation is None else generation)
            except RuntimeError:
                pass

    def _on_local_reply(self, text, answer, generation=None):
        if generation is not None and generation != getattr(self, "_command_generation", 0):
            return
        if not self._closed and self._processing and text == self._active_text:
            self._resolved_command(text, answer)

    def _error_message(self, exc):
        language = reply_language(self.cfg, getattr(self, "_active_text", "") or "")
        prefix = {"ru": "Ошибка", "en": "Error", "ro": "Eroare"}[language]
        if isinstance(exc, ModuleNotFoundError) and exc.name == "llama_cpp":
            return {
                "ru": "Локальный движок ещё не готов. Он подготавливается автоматически при запуске и обновлении. Простые команды работают.",
                "en": "The local engine is not ready yet. It is prepared automatically at startup and during updates. Simple commands still work.",
                "ro": "Motorul local nu este încă pregătit. Se pregătește automat la pornire și actualizare. Comenzile simple funcționează.",
            }[language]
        if isinstance(exc, ModuleNotFoundError):
            package = str(exc.name or "unknown")[:80]
            message = {
                "ru": f"Отсутствует модуль {package}. Запустите install_windows.bat для восстановления зависимостей.",
                "en": f"Missing module {package}. Run install_windows.bat to repair dependencies.",
                "ro": f"Lipsește modulul {package}. Rulează install_windows.bat pentru repararea dependențelor.",
            }
            return message[language]
        return f"{prefix}: {exc}"

    def _resolved_command(self, text, answer):
        # A cancelled request can still finish its native/network call. Its
        # late result must not complete or advance a newly queued request.
        if (not self._command_queue or not self._processing
                or text != self._active_text):
            return
        group = self._command_queue[0]
        group["answers"].append(str(answer or ""))
        try:
            from luxai.avatar import looks_failed
            failed = group.get("outcome_status") == "failed" or looks_failed(answer)
            if failed and hasattr(self, "extensions_runtime"):
                self.extensions_runtime.avatar_event("error")
            if hasattr(self, "extensions_runtime") and str(answer or "").strip():
                self.extensions_runtime.pet_event("error" if failed else "done")
        except Exception:
            pass
        group["routes"].append(self._current_route or tr("локально"))
        self._current_route = ""
        self._processing = False
        self._active_text = None
        from luxai.command_outcome import is_cancelled
        if is_cancelled(answer):  # audit 7 #4: Jarvis' own cancel reply, not any «cancelled» word
            group["parts"].clear()
        QTimer.singleShot(0, self._dispatch_command)

    def _finish_command_group(self):
        if not self._command_queue:
            return
        group = self._command_queue.pop(0)
        result = "\n".join(answer for answer in group["answers"] if answer).strip()
        routes = list(dict.fromkeys(route for route in group["routes"] if route))
        from luxai.command_outcome import is_failed
        status = group.get("outcome_status")
        failed = status == "failed" or any(is_failed(answer) for answer in group["answers"] if answer)
        if result:
            self.append_message("Jarvis", result, "#a5b9dc")
            if getattr(self, "extensions_runtime", None) is not None:
                self.extensions_runtime.island_reply(result)
            if failed and status != "waiting":
                self.mic_status.setText({"ru": "Команда не выполнена.", "en": "Command failed.",
                                         "ro": "Comanda a eșuat."}[reply_language(self.cfg)])
            elif status and status != "completed":
                self.mic_status.setText({"ru": "Ожидаю ответ." if status == "waiting" else "Выполнение не подтверждено.",
                                        "en": "Waiting for your answer." if status == "waiting" else "Completion is unverified.",
                                        "ro": "Aștept răspunsul tău." if status == "waiting" else "Finalizarea nu este verificată."}[reply_language(self.cfg)])
            else:
                self.mic_status.setText(tr("Готово:") + " " + (", ".join(tr(route) for route in routes) or tr("локально")))
            origin = group.get("origin") or {}
            if self.cfg.get("tts_enabled", True) and origin.get("speak", True) and not group.get("quiet"):
                self._queue_speech(result, reply_language(self.cfg, group.get("original_text", "")))
        else:
            self.mic_status.setText("")
        if group.get("origin") and getattr(self, "extensions_runtime", None) is not None:
            self.extensions_runtime.remote_command_finished(
                group["origin"], result, ok=not failed and status in (None, "completed"))
        QTimer.singleShot(0, self._dispatch_command)

    def stop_speaking(self):
        """Stop current voice and discard queued replies without killing threads."""
        self._speech_generation += 1
        if getattr(self, "_voice_check_token", None) is not None:
            self._on_voice_check_played(self._voice_check_token, None)
        while True:
            try:
                item = self._speech_queue.get_nowait()
                if item is None:
                    self._speech_queue.put_nowait(None)
                    break
            except queue.Empty:
                break
        stop_voice_output()
        if not self._closed:
            self.mic_status.setText(tr("Jarvis: воспроизведение остановлено."))

    def _queue_speech(self, text, language):
        if self._closed:
            return
        from luxai.translation import split_chunks
        pieces = split_chunks(str(text or ""), limit=600, first_limit=240)
        if len(pieces) > 1:
            # The voice engine reads at most 700 characters per call: the rest of a long answer was
            # silently dropped (audit #31). Audit 2 #7: the whole answer is ONE queue item (its
            # pieces are fed to the voice one by one), so a long answer can never push its own
            # beginning out of the queue, and only the next piece is prepared ahead.
            self._queue_speech_piece(tuple(pieces), language)
            return
        self._queue_speech_piece(text, language)

    def _queue_speech_piece(self, text, language):
        item = (text, language, self._speech_generation)
        if self._speech_queue.qsize() or voice_output_playing.is_set():
            # Something is already speaking: prepare the start of this reply meanwhile.
            from luxai.voices import prefetch
            prefetch(text[0] if isinstance(text, tuple) else text, language)
        try:
            self._speech_queue.put_nowait(item)
        except queue.Full:
            try:
                removed = self._speech_queue.get_nowait()
                self._speech_queue.put_nowait(item)
                if removed is not None and len(removed) == 4:
                    self._on_voice_check_played(removed[3], None)
            except queue.Empty:
                pass

    def _speech_loop(self):
        # Prepare the same voice instance used for replies on this worker,
        # without delaying construction of the interface or playing a greeting.
        if self.cfg.get("tts_enabled", True):
            try:
                warm_up_voice(dict(self.cfg))
            except Exception:
                # Normal playback retains its own error/fallback reporting.
                pass
        while True:
            task = self._speech_queue.get()
            if task is None:
                return
            text, language, generation = task[:3]
            if generation != self._speech_generation:
                continue
            if len(task) == 4:
                token = task[3]
                if token is not self._voice_check_token:
                    continue
                try:
                    played = speak(text, language=language, allow_fallback=False)
                except Exception:
                    played = False
                if not self._closed:
                    try:
                        self.voice_check_played.emit(token, played)
                    except RuntimeError:
                        pass
                continue
            pieces = list(text) if isinstance(text, (tuple, list)) else [text]
            played = True
            for index, piece in enumerate(pieces):
                if generation != self._speech_generation:
                    break  # «stop» discards the rest of this answer
                if index + 1 < len(pieces):
                    try:
                        from luxai.voices import prefetch
                        prefetch(pieces[index + 1], language)  # one piece ahead, never the whole answer
                    except Exception:
                        pass
                try:
                    played = speak(piece, enabled=True, language=language)
                except Exception:
                    played = False
                if not played:
                    break
            if generation != self._speech_generation:
                continue
            if not self._closed:
                try:
                    self.tts_played.emit(played, generation)
                except RuntimeError:
                    pass

    def _on_tts_played(self, played, generation):
        # A deliberate spoken stop is not a missing voice or synthesis error.
        if generation != self._speech_generation:
            return
        if hasattr(self, "settings_panel"):
            self.settings_panel.refresh_voice_status()
        self._show_voice_notice()
        if not played:
            language = reply_language(self.cfg)
            message = {
                "ru": "Голос недоступен. Проверьте voice_error.log.",
                "en": "Voice unavailable. Check voice_error.log.",
                "ro": "Vocea nu este disponibilă. Verifică voice_error.log.",
            }[language]
            self.mic_status.setText(message)
            # Report in text only: a failed voice must not enqueue itself again.
            self.append_message("Jarvis", message, "#a5b9dc")

    VOICE_NOTICES = {
        "fish_auth": ("Fish Audio отклонил ключ API (неверный или истёк). Говорю локальным голосом; новый ключ — "
                      "в Настройки → Синтез речи.",
                      "Fish Audio rejected the API key (wrong or expired). Speaking with the local voice; a new key "
                      "goes in Settings → Speech synthesis.",
                      "Fish Audio a refuzat cheia API (greșită sau expirată). Vorbesc cu vocea locală; o cheie nouă "
                      "se pune în Setări → Sinteza vorbirii."),
        "fish_payment": ("Fish Audio: на счёте закончился кредит. Говорю локальным голосом.",
                         "Fish Audio: the account is out of credit. Speaking with the local voice.",
                         "Fish Audio: s-a terminat creditul contului. Vorbesc cu vocea locală."),
        "fish_missing": ("Ключ Fish Audio не задан. Говорю локальным голосом; ключ — в Настройки → Синтез речи.",
                         "No Fish Audio key is set. Speaking with the local voice; add it in Settings → Speech synthesis.",
                         "Nu e setată cheia Fish Audio. Vorbesc cu vocea locală; cheia se pune în Setări → Sinteza vorbirii."),
        "fish_unavailable": ("Fish Audio сейчас не отвечает. Пока говорю локальным голосом.",
                             "Fish Audio is not answering right now. Speaking with the local voice meanwhile.",
                             "Fish Audio nu răspunde acum. Între timp vorbesc cu vocea locală."),
    }

    def _show_voice_notice(self):
        """Why the voice changed, once (never spoken: the text goes to the chat only)."""
        try:
            from luxai.voices import take_voice_notice
            code = take_voice_notice()
        except Exception:
            return
        texts = self.VOICE_NOTICES.get(code)
        if not texts:
            return
        ru, en, ro = texts
        message = {"ru": ru, "en": en, "ro": ro}[reply_language(self.cfg)]
        self.append_message("Jarvis", message, "#a5b9dc")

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
        QTimer.singleShot(
            max(5, min(180, int(self.cfg.get("confirmation_timeout", 30)))) * 1000,
            lambda: dialog.reject() if dialog.isVisible() else None,
        )
        try:
            clicked = dialog.exec()
            if self.pending_confirmation_result is not None:
                return self.pending_confirmation_result
            return clicked == QMessageBox.StandardButton.Yes
        finally:
            self.pending_confirmation_dialog = None
            self.pending_confirmation_result = None

    def screen_action(self):
        try:
            path = capture_screen()
            QMessageBox.information(self, tr("Снимок экрана"), tr("Снимок сохранён на этом компьютере:") + "\n" + str(path))
        except Exception as e:
            QMessageBox.warning(self, tr("Снимок экрана"), str(e))

    def ocr_action(self):
        """Screen OCR on a worker thread: capture and Tesseract (up to 45 s, or an install) never
        freeze the window (audit #41); the result is shown when ready."""
        tesseract = self.cfg.get("tesseract_path", "")

        def work():
            try:
                text = read_screen_text(capture_screen(), tesseract)
                error = ""
            except Exception as exc:
                text, error = "", str(exc) or type(exc).__name__
            if not self._closed:
                self.ocr_text_ready.emit(text, error)

        threading.Thread(target=work, daemon=True, name="JarvisOCRAction").start()

    def _on_ocr_text_ready(self, text, error):
        if error:
            QMessageBox.warning(self, "OCR", tr("Распознавание текста недоступно или завершилось ошибкой:") + "\n" + error)
            return
        try:
            dialog = QMessageBox(self)
            dialog.setWindowTitle(tr("Текст на экране"))
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(text[:4000] or tr("(Текст не обнаружен.)"))
            dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
            dialog.exec()
            if text:
                self.append_message("OCR", text[:10000], "#a5b9dc")
        except Exception as e:
            QMessageBox.warning(self, "OCR", str(e))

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

    def _save_window_state(self, *, now: bool = False):
        if self.isVisible() and not self.isMinimized():
            from luxai import window_state
            state = window_state.snapshot(self)  # read on the Qt thread; written on the worker
            self._window_state_writer.submit(lambda: window_state.write(state))
        if now:
            self._window_state_writer.wait(1.0)  # the writer can finish after the GUI closes

    def closeEvent(self, event):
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
        diagnostic_busy = self.audio_diagnostics_worker is not None and self.audio_diagnostics_worker.isRunning()
        if (self.worker is not None and self.worker.isRunning()) or diagnostic_busy:
            # Do not destroy a running Qt thread when closing the window.
            self._pending_close = True
            self.hide()
            event.ignore()
            return
        self._window_state_writer.close()
        event.accept()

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
