"""Extension coordinator. Owns shared Qt signals, workers, hotkeys, startup and shutdown."""
from __future__ import annotations

import sys
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from luxai.background import SerialQueue
from luxai.extensions_catalog import PLUGIN_BY_ID, text

# Re-export the existing helper API for UI clients and external scripts.
from luxai.runtime_avatar import AvatarMixin
from luxai.runtime_captions import CaptionsMixin
from luxai.runtime_clipboard import (
    ClipboardMixin, SkippedRows as SkippedRows, _merge_saved_history as _merge_saved_history,
)
from luxai.runtime_common import AsyncReply as AsyncReply, _tr3
from luxai.runtime_conversion import ConversionMixin
from luxai.runtime_desktop import (
    _set_foreground, capture_png as capture_png,
    capture_raw as capture_raw, foreground_is_fullscreen as foreground_is_fullscreen,
    idle_seconds as idle_seconds, press_virtual_key, screenshots_folder as screenshots_folder,
)
from luxai.runtime_dictation import DictationMixin
from luxai.runtime_files import FileToolsMixin
from luxai.runtime_film import FilmMixin
from luxai.runtime_helpers import (
    BREAK_ACTIVE_IDLE as BREAK_ACTIVE_IDLE, BREAK_IDLE_RESET as BREAK_IDLE_RESET, BREAK_KINDS,
    BREAK_RESUME_DELAY as BREAK_RESUME_DELAY, BREAK_SNOOZE as BREAK_SNOOZE,
    CLEANUP_GROUPS as CLEANUP_GROUPS, CleanupStep as CleanupStep, IMAGE_SUFFIXES as IMAGE_SUFFIXES,
    break_message as break_message, break_title as break_title, convert_image as convert_image,
    downloads_folder as downloads_folder, expand_snippet as expand_snippet,
    looks_secret as looks_secret, plan_cleanup as plan_cleanup, run_cleanup as run_cleanup,
    unique_path as unique_path,
)
from luxai.runtime_home import HomeMixin
from luxai.runtime_island import IslandMixin
from luxai.runtime_meeting import MeetingMixin
from luxai.runtime_notifications import NotificationMixin
from luxai.runtime_pc_control import PCControlMixin
from luxai.runtime_pet import PetMixin
from luxai.runtime_reminders import ReminderMixin
from luxai.runtime_secrets import SecretMixin
from luxai.runtime_streamer import StreamerMixin
from luxai.runtime_text import TextToolsMixin
from luxai.runtime_widgets import (
    BreakCard as BreakCard, DictationOverlay as DictationOverlay, PickerPopup as PickerPopup,
    RingDialog as RingDialog,
)


class ExtensionsRuntime(
    CaptionsMixin, FilmMixin, AvatarMixin, DictationMixin,
    PCControlMixin, NotificationMixin, TextToolsMixin, ConversionMixin,
    ReminderMixin, ClipboardMixin, FileToolsMixin, IslandMixin,
    MeetingMixin, PetMixin, StreamerMixin, HomeMixin, SecretMixin, QObject,
):
    """Starts/stops ready plugins. ``host`` is the MainWindow-like object.

    The host may provide: ``cfg`` (dict), ``tray_icon``, ``_queue_speech(text, lang)``,
    ``stop_speaking()``. Missing members are tolerated (tests use a stub).
    """
    hotkey = Signal(str)
    notice = Signal(str)
    chat_reply = Signal(str, str)  # reply, voice language ("" = Jarvis' own) — answers that come later
    document_reply = Signal(str, str, str)
    _documents_ready = Signal(object, str, str, str)
    dictation_result = Signal(str, str, bool)  # text, error, test
    dictation_done = Signal(str)  # last dictated text, for the settings page
    _read_chunk = Signal(str, str, int)  # text, language, reading generation
    _read_notice = Signal(str)
    _notif_ready = Signal(str, int)  # a (translated) notification sentence + its reader session
    pc_status_changed = Signal(str, dict)  # state, details (bot name, error)
    streamer_changed = Signal()
    home_changed = Signal()
    _home_done = Signal(object)
    timers_changed = Signal()
    notification_apps_changed = Signal()
    convert_progress = Signal(float)
    convert_done = Signal(list, list)  # results, errors
    _pc_update = Signal(dict)
    _pc_status = Signal(str, dict)

    breaks_changed = Signal()
    clipboard_changed = Signal()
    captions_changed = Signal(bool)
    _cap_partial = Signal(str)
    _cap_final = Signal(str)
    _cap_translated = Signal(str, str)
    _cap_partial_translated = Signal(str, str, int)  # draft text, its translation, phrase number
    _cap_corrected = Signal(str, str)  # hybrid: draft line, precise text
    # Audit 7 #37: what the recognition thread reports carries its engine number; a result of an engine
    # that was stopped (source changed, captions off) is dropped instead of landing on the new captions.
    _cap_gap = Signal(float, int)
    _cap_engine_partial = Signal(str, int)
    _cap_engine_final = Signal(str, int)
    _cap_engine_corrected = Signal(str, str, int)
    _cap_engine_corrected_many = Signal(object, object, int)  # draft lines, corrected lines, engine number
    _film_report = Signal(object)  # a player report from the Chrome extension (film captions in advance)
    _film_error = Signal(str)
    _cap_notice = Signal(str)  # «system» (fell back to all PC sound) / «recovered»
    _extension_hello = Signal(object)  # the browser extension says it is installed
    _cap_error = Signal(str)
    _clip_ai_ready = Signal(str, str)  # mode, result ("" = failed)
    _text_helper_ready = Signal(int, str, str, str)  # request number, result, who, error code
    _clip_image_ready = Signal(bytes, bytes, int, int, str, int)  # png, thumb, width, height, app, clear gen
    _clip_native_ready = Signal(object)  # what the worker read from the clipboard (audit 2 #14)
    _auto_cleanup_done = Signal(object, str)  # (moved, trashed, errors), day (audit 2 #19)
    _screenshot_done = Signal(str, bool, str)  # saved path ("" = not saved), copied, error
    _notif_items = Signal(object, object)  # new notifications, the watcher that read them (audit 2 #27)
    _clip_history_loaded = Signal(object, int)  # loaded ClipboardHistory, load generation (audit 2 #17)
    _island_probe_report = Signal(object)  # media / volume / battery snapshot from the island probe thread
    _island_toasts = Signal(object)  # new Windows notifications for the island
    _meeting_recovery_done = Signal(object)
    _meeting_done = Signal(str, str)  # notes file ("" = none), status ok | plain | partial | empty | not_heard | error:…
    _meeting_problem = Signal(str)    # a recording source failed (from the capture thread)
    _island_app_done = Signal(str, bool)
    _island_discord_done = Signal(str)  # what Discord's mic / headphones button did (from a worker thread)

    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.state: dict = {}
        self.errors: dict[str, str] = {}
        self._stopping = False
        self._listener = None
        self.hotkey.connect(self._on_hotkey)

        # Audit 2 #23: chat and notification translations share ONE worker with an explicit queue (the
        # offline model translates one text at a time anyway), so bursts never pile up threads and the
        # answers come back in the order they were asked.
        self._translations = SerialQueue("JarvisTranslate", limit=32)

        self._clipboard_init()
        self._files_init()
        self._text_init()
        self._captions_init()
        self._film_init()
        self._avatar_init()
        self._reminders_init()
        self._dictation_init()
        self._pc_control_init()
        self._notifications_init()
        self._conversion_init()
        self._island_init()
        self._meeting_init()
        self._pet_init()
        self._streamer_init()
        self._home_init()

    # -- helpers --
    def _worker_result(self, signal_name, *values):
        """Deliver late results only while the runtime still owns a live Qt object."""
        if getattr(self, "_stopping", False):
            return
        try:
            getattr(self, signal_name).emit(*values)
        except RuntimeError as error:
            # Qt may destroy the C++ owner between checking _stopping and emitting.
            # Surface unrelated errors, including bad signal signatures.
            if "deleted" not in str(error).lower():
                raise

    def _worker_callback(self, signal_name):
        return lambda *args: self._worker_result(signal_name, *args)

    @property
    def language(self) -> str:
        cfg = getattr(self.host, "cfg", {}) or {}
        language = cfg.get("ui_language", "ru")
        return language if language in ("ru", "en", "ro") else "ru"

    def enabled(self, plugin_id: str) -> bool:
        return bool(self.state.get(plugin_id, {}).get("enabled"))

    def settings(self, plugin_id: str) -> dict:
        return self.state.get(plugin_id, {}).get("settings", {})

    def _notify(self, message: str, *, speak: bool = False):
        tray = getattr(self.host, "tray_icon", None)
        try:
            from PySide6.QtWidgets import QSystemTrayIcon
            if tray is not None and tray.isVisible() and QSystemTrayIcon.supportsMessages():
                tray.showMessage("Jarvis", message, QSystemTrayIcon.MessageIcon.Information, 8000)
            else:
                self.notice.emit(message)
        except Exception:
            self.notice.emit(message)
        if speak and hasattr(self.host, "_queue_speech"):
            self.host._queue_speech(message, self.language)

    # -- lifecycle --
    def apply(self, state: dict):
        if self.state.get("ask_documents") != state.get("ask_documents"):
            self.cancel_document_search()
        self.state = state
        if self.enabled("breaks"):
            if not self._break_timer.isActive():
                self.break_active = {kind: 0.0 for kind in BREAK_KINDS}
                self._last_tick = time.monotonic()
                self._break_timer.start()
        else:
            self._break_timer.stop()
            self._close_break_card()
        clipboard = QApplication.clipboard() if QApplication.instance() else None
        if clipboard is not None:
            if self.enabled("clipboard_history") and not self._clipboard_connected:
                clipboard.dataChanged.connect(self._on_clipboard)
                self._clipboard_connected = True
            elif not self.enabled("clipboard_history") and self._clipboard_connected:
                try:
                    clipboard.dataChanged.disconnect(self._on_clipboard)
                except (RuntimeError, TypeError):
                    pass
                self._clipboard_connected = False
        if self.enabled("clipboard_history"):
            persist = bool(self.settings("clipboard_history").get("persist", True))
            if not self._clip_loaded:
                self._clip_loaded = True
                if persist:
                    self._load_clip_history_async()
            if not persist and self._clip_persist_seen is not False:
                # audit 7 #17: «keep after restart» off removes the saved (encrypted) file now, not later
                self._clip_load_generation += 1
                self._save_clip_history()
            self._clip_persist_seen = persist
            self._trim_clipboard()
        if self.enabled("smart_dictation") and self.settings("smart_dictation").get("trigger") == "right_ctrl_double" \
                and sys.platform == "win32":
            if not self._tap_timer.isActive():
                self._tap_timer.start()
        else:
            self._tap_timer.stop()
        if not self.enabled("smart_dictation") and (self.dictating or getattr(self, "_dictation_busy", False)):
            # Also while the recording is being TRANSCRIBED (audit 2 #22): the result is invalidated.
            self.cancel_dictation()
        self._apply_pc_control()
        self._apply_captions()
        self._apply_avatar()
        self._apply_timers()
        self._apply_notifications()
        self._apply_island()
        self._apply_streamer()
        self._apply_home()
        self._apply_pet()
        if self.enabled("meeting_notes"):
            QTimer.singleShot(8000, self._recover_meetings)
        elif self.meeting_recording:
            self.stop_meeting()  # turning the plugin off ends the recording and still writes the notes
        if self.enabled("downloads_cleanup") and self.settings("downloads_cleanup").get("auto"):
            if not self._cleanup_timer.isActive():
                self._cleanup_timer.start()
                QTimer.singleShot(15_000, self._auto_cleanup)
        else:
            self._cleanup_timer.stop()
        self._sync_hotkeys()

    def hotkey_entries(self) -> list[dict]:
        from luxai.extensions_catalog import active_hotkeys
        return [{"id": f"{plugin_id}.{key}", "enabled": True, "hotkey": value}
                for plugin_id, key, value in active_hotkeys(self.state)]

    def _sync_hotkeys(self):
        # the plugin's name goes with each shortcut: a saved command that wants the same keys says whose they are
        entries = [dict(entry, title=text(PLUGIN_BY_ID[entry["id"].partition(".")[0]].title, self.language))
                   for entry in self.hotkey_entries()]
        if self._listener is None:
            if not entries:
                return
            from luxai.command_triggers import WindowsHotkeyListener
            self._listener = WindowsHotkeyListener(self._worker_callback("hotkey"), owner="extensions")
        try:
            self._listener.sync(entries)
        except ValueError as error:
            self.errors = {"hotkeys": str(error)}
            return
        QTimer.singleShot(400, self._collect_hotkey_errors)

    def _collect_hotkey_errors(self):
        if self._listener is not None:
            self.errors = dict(self._listener.errors)

    def stop(self):
        self._stopping = True  # late clipboard / dictation / translation callbacks do nothing now
        self.cancel_document_search()
        if getattr(self, "_cap_translate_queue", None) is not None:
            self._cap_translate_queue.put(None)
        if getattr(self, "_cap_draft_worker", None) is not None:
            self._cap_draft_worker.close()
        self._stop_film()  # the browser bridge too (the port is free for the next start)
        clipboard = QApplication.clipboard() if QApplication.instance() else None
        if clipboard is not None and self._clipboard_connected:
            try:
                clipboard.dataChanged.disconnect(self._on_clipboard)
            except (RuntimeError, TypeError):
                pass
            self._clipboard_connected = False
        self._clip_read_timer.stop()
        # audit 8 re-check #19a: the generation is NOT moved on close — the last save must still merge a history
        # that is loading (``_stopping`` already keeps the late load out of memory).
        if self._clip_save_timer.isActive():
            self._clip_save_timer.stop()
            self._save_clip_history(wait=True)  # the last copies are not lost on close (audit #14)
        else:
            self._finish_clip_saves_at_exit(None)  # a save that already started finishes first (audit 2 #15)
        self._stop_streamer()
        self.reset_home()
        self._close_avatar()
        self._close_island()
        self._close_pet()
        self._meeting_on_exit()
        self.hide_captions()
        self._notif_timer.stop()
        self._timer_tick.stop()
        self._ring_beeper.stop()
        self._stop_bot()
        self.cancel_dictation()
        self._tap_timer.stop()
        self._break_timer.stop()
        self._cleanup_timer.stop()
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    # -- hotkeys --
    def _on_hotkey(self, identifier: str):
        plugin_id, _, key = identifier.partition(".")
        if not self.enabled(plugin_id):
            return
        if plugin_id == "smart_dictation":
            self.toggle_dictation()
        elif plugin_id == "clipboard_history":
            self.open_clipboard_history()
        elif plugin_id == "live_captions":
            self.toggle_captions()
        elif plugin_id == "ask_documents":
            self.open_document_composer()
        elif plugin_id == "quick_inserts":
            self.open_snippets()
        elif plugin_id == "read_aloud":
            self.read_selection()
        elif plugin_id == "text_helper":
            self.open_text_helper()
        elif plugin_id == "quick_circle":
            self.open_action_circle()
        elif plugin_id == "status_island":
            self.toggle_island()
        elif plugin_id == "meeting_notes":
            self._notify(self.toggle_meeting())
        elif plugin_id == "screenshots":
            self.take_screenshot(window=(key == "window_hotkey"))
        elif plugin_id == "streamer_helper":
            self._streamer_shortcut(key)
        elif plugin_id == "notification_reader":
            self.repeat_last_notification()
        elif plugin_id == "converter":
            if key == "region_hotkey":
                self.start_region_convert()
            else:
                self.start_convert_circle()

    # -- dialog actions --
    def run_action(self, plugin_id: str, action: str, parent=None, settings: dict | None = None):
        if (plugin_id, action) == ("ask_documents", "search"):
            self.open_document_composer()
            return
        if settings is not None:
            self.state.setdefault(plugin_id, {"enabled": False, "settings": {}})["settings"] = dict(settings)
        handlers = {
            ("read_aloud", "test"): lambda: self._speak(_tr3(
                "Так звучит чтение вслух. Выделите текст и нажмите клавишу.",
                "This is how read aloud sounds. Select text and press the shortcut.",
                "Așa sună citirea cu voce. Selectează text și apasă combinația.", self.language)),
            ("clipboard_history", "open"): self.open_clipboard_history,
            ("clipboard_history", "clear"): self.clear_clipboard,
            ("clipboard_history", "clear_all"): self.clear_clipboard_all,
            ("live_captions", "toggle"): self.toggle_captions,
            ("visual_avatar", "reset_position"): self.reset_avatar_position,
            ("live_captions", "reset_position"): self.reset_captions_position,
            ("live_captions", "browser_extension"): self.open_browser_extension,
            ("quick_inserts", "open"): lambda: self.open_snippets(paste=False),
            ("breaks", "test"): lambda: self.remind_break(force=True),
            ("status_island", "demo"): self.show_island_demo,
            ("meeting_notes", "toggle"): lambda: self._notify(self.toggle_meeting()),
            ("meeting_notes", "open_folder"): self.open_meeting_folder,
            ("breaks", "try_eyes"): lambda: self.show_break_card("eyes", test=True),
            ("breaks", "try_stretch"): lambda: self.show_break_card("stretch", test=True),
            ("breaks", "try_water"): lambda: self.show_break_card("water", test=True),
            ("smart_dictation", "test"): lambda: self.start_dictation(test=True),
            ("smart_dictation", "copy_last"): self.copy_last_dictation,
            ("pc_control", "check"): self.check_pc_connection,
            ("pc_control", "open"): self.open_bot,
            ("converter", "convert"): lambda: self.choose_files_to_convert(parent),
            ("notification_reader", "test"): lambda: self._speak(self.NOTIFICATION_SAMPLE.get(self.language, self.NOTIFICATION_SAMPLE["ru"])),
            ("screenshots", "capture"): lambda: QTimer.singleShot(350, self.take_screenshot),
            ("screenshots", "open_folder"): self.open_screenshots_folder,
            ("downloads_cleanup", "preview"): lambda: self.cleanup_dialog(parent, execute=False),
            ("downloads_cleanup", "run"): lambda: self.cleanup_dialog(parent, execute=True),
        }
        handler = handlers.get((plugin_id, action))
        if handler is not None:
            handler()

    def _speak(self, message: str):
        if hasattr(self.host, "_queue_speech"):
            self.host._queue_speech(message, self.language)

    def handle_text_request(self, text: str) -> str | None:
        """Typed or spoken requests handled by extensions (notifications, timers)."""
        return (self.handle_home_request(text) or self.handle_streamer_request(text)
                or self.handle_notification_request(text) or self.handle_timer_request(text)
                or self.handle_clipboard_request(text) or self.handle_captions_request(text)
                or self.handle_avatar_request(text) or self.handle_documents_request(text)
                or self.handle_translate_request(text)
                or self.handle_meeting_request(text) or self.handle_pet_request(text))

    # -- action circle --
    def open_action_circle(self):
        """The hotkey: remember the window in front, then show the circle at the cursor."""
        from luxai import action_circle as ac
        from luxai.ui_convert_circle import RadialMenu
        from luxai.screen_interact import _foreground_hwnd
        hwnd = int(_foreground_hwnd() or 0)
        items = ac.slots(self.settings("quick_circle"), self._registry_entries(), self.language)
        if not items:
            self._notify(ac.word("empty", self.language))
            return None
        cfg = getattr(self.host, "cfg", {}) or {}
        theme = "light" if cfg.get("ui_theme") == "light" else "dark"  # the app's theme (not the converter's)
        menu = RadialMenu(items, ac.word("title", self.language), theme=theme, accent=cfg.get("ui_accent", "#3978f6"),
                          tint=ac.tint)
        menu.picked.connect(lambda slot: self._circle_pick(slot, hwnd))
        menu.show_at()
        self._action_circle = menu
        return menu

    def _circle_pick(self, slot: str, hwnd: int):
        """Run the picked slot for the window that was in front when the circle opened."""
        from luxai import action_circle as ac
        if slot.startswith("cmd:"):
            self._circle_command(slot[4:], hwnd)
        elif slot in ac.MEDIA_CODES:
            press_virtual_key(ac.MEDIA_CODES[slot])
        elif slot in ac.WINDOW_ACTIONS:
            message = ac.window_action(slot, hwnd)
            if message:
                self._notify(ac.word(message, self.language))
        elif slot == "search_selection":
            self._circle_search(hwnd)

    def _circle_command(self, identifier: str, hwnd: int):
        from luxai import action_circle as ac
        entry = next((item for item in self._registry_entries() if item.get("id") == identifier), None)
        runner = getattr(self.host, "run_command_entry", None)
        if entry is None or not entry.get("enabled", True) or not callable(runner):
            self._notify(ac.word("no_command", self.language).format(name=identifier))
            return
        if hwnd and ac.window_alive(hwnd) and not ac.is_own_window(hwnd):
            _set_foreground(hwnd)  # a command that types or presses keys acts on the window it was meant for
        runner(entry, triggered=True)

    def _circle_search(self, hwnd: int):
        from luxai import action_circle as ac
        if not hwnd or not ac.window_alive(hwnd) or ac.is_own_window(hwnd) or not _set_foreground(hwnd):
            self._notify(ac.word("no_selection", self.language))
            return
        engine = self.settings("quick_circle").get("search_engine", "google")

        def search(selected: str):
            text = selected.split("\n[Выделение сокращено", 1)[0].strip()
            if not text:
                self._notify(ac.word("no_selection", self.language))
                return
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(ac.search_url(text, engine)))

        QTimer.singleShot(150, lambda: self._capture_selection(hwnd, search))


__all__ = [
    "CleanupStep", "ExtensionsRuntime", "PickerPopup", "plan_cleanup", "run_cleanup", "convert_image",
    "looks_secret", "expand_snippet", "break_message", "downloads_folder", "unique_path", "text",
]
