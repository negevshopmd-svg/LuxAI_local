"""Streamer helper lifecycle. Only explicit local commands can operate OBS."""
from __future__ import annotations

from collections import deque
import re
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget

from luxai.obs_control import ACTIONS, ObsState
from luxai.streamer import describe, obs_request, words
from luxai.ui_dialogs import MessageBox as QMessageBox

PLUGIN = "streamer_helper"


class StreamerMixin:
    def _streamer_init(self):
        self.obs_result = ""
        self.obs_state = None
        self._obs_job = None
        self._obs_confirming = False
        self._obs_config = None
        self._obs_origin = ""
        self._obs_language = ""
        self._chat_config = None
        self._twitch = None
        self.twitch_status = "idle"
        self._chat_overlay = None
        self._chat_pending = deque(maxlen=8)
        self._chat_next_voice = 0.0
        self._chat_timer = QTimer(self, singleShot=True, interval=120)
        self._chat_timer.timeout.connect(self._show_chat_batch)

    def _apply_streamer(self):
        cfg = self.settings(PLUGIN)
        enabled = self.enabled(PLUGIN) and not self._stopping
        signature = (enabled, cfg.get("obs_host"), cfg.get("mic_input"))
        if self._obs_config != signature:
            self._obs_config = signature
            self.reset_obs()
        chat = {k: v for k, v in cfg.items() if k not in ("obs_host", "mic_input", "clip_hotkey", "mic_hotkey")}
        if self._chat_config == (enabled, chat):
            return
        self._chat_config = (enabled, chat)
        self._clear_chat()
        channel = cfg.get("twitch_channel", "").strip()
        outputs = cfg.get("chat_island", True) or cfg.get("chat_overlay", True) or cfg.get("read_chat")
        if not enabled or not outputs or not channel:
            if self._twitch is not None:
                self._twitch.stop()
            self._chat_status("disabled" if not enabled else "outputs_off" if not outputs else "idle")
            return
        from luxai.twitch_chat import TwitchReader, channel_name
        if self._twitch is None:
            self._twitch = TwitchReader(self)
            self._twitch.status.connect(self._chat_status)
            self._twitch.message.connect(self._chat_received)
            self._twitch.cleared.connect(self._clear_chat)
        if not channel_name(channel) or self._twitch.channel != channel_name(channel):
            self._twitch.start(channel)

    def _stop_streamer(self):
        self.reset_obs()
        if self._twitch is not None:
            self._twitch.stop()
        self._clear_chat()
        if self._chat_overlay is not None:
            self._chat_overlay.close()
            self._chat_overlay.deleteLater()
            self._chat_overlay = None

    def reset_obs(self):
        job, self._obs_job = self._obs_job, None
        if job is not None:
            job.cancel()
            job.deleteLater()
            if not self._stopping and self._obs_origin == "chat":
                self.chat_reply.emit(words("changed", self._obs_language), self._obs_language)
        self.obs_result = ""
        self.obs_state = None
        if not self._stopping:
            self.streamer_changed.emit()

    def _confirm_broadcast(self, action):
        self._obs_confirming = True
        try:
            return QMessageBox.question(
                self.host if isinstance(self.host, QWidget) else None, "OBS Studio",
                words("confirm_" + action, self.language),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            ) == QMessageBox.StandardButton.Yes
        finally:
            self._obs_confirming = False

    def run_obs(self, action, target="", *, origin="panel", language=""):
        """Return an immediate result key, or None while a verified action runs."""
        if self._stopping or (not self.enabled(PLUGIN) and not (action == "status" and origin == "panel")):
            return "disabled"
        if action not in ACTIONS:
            return "unsupported"
        if self._obs_job is not None or self._obs_confirming:
            return "busy"
        signature = self._obs_config
        if action in ("start_stream", "stop_stream"):
            if not self._confirm_broadcast(action):
                return "cancelled"
            if self._stopping or not self.enabled(PLUGIN) or self._obs_config != signature:
                return "changed"
        from luxai.obs_socket import ObsJob
        self._obs_origin = origin
        self._obs_language = language or self.language
        job = self._obs_job = ObsJob(self.settings(PLUGIN), action, target, self)
        job.finished.connect(self._obs_done)
        self.obs_result = "checking"
        self.streamer_changed.emit()
        # Defer even an immediate error until main has shown the pending reply.
        QTimer.singleShot(0, job.start)
        return None

    def _obs_done(self, code, state):
        if self._stopping or self._obs_job is None or self.sender() is not self._obs_job:
            return
        job, self._obs_job = self._obs_job, None
        job.deleteLater()
        if state is None or code == "status":
            self.obs_state = state
        else:
            snapshot = self.obs_state or ObsState()
            for key, value in vars(state).items():
                if value is not None and value not in ("", ()):
                    setattr(snapshot, key, value)
            self.obs_state = snapshot
        self.obs_result = code
        reply = describe(code, state, self._obs_language)
        if self._obs_origin == "chat":
            self.chat_reply.emit(reply, self._obs_language)
        elif self._obs_origin == "hotkey":
            self._notify(reply)
        self.streamer_changed.emit()

    def handle_streamer_request(self, text):
        if self._stopping:
            return None
        cfg = getattr(self.host, "cfg", {}) or {}
        command = obs_request(text, cfg.get("wake_prefix", "Jarvis"), implicit_stream=self.enabled(PLUGIN))
        if not command:
            return None
        from luxai.extensions_runtime import AsyncReply
        from luxai.response_language import reply_language
        language = reply_language(cfg, text)
        result = self.run_obs(*command, origin="chat", language=language)
        if result:
            return words(result, language)
        return AsyncReply(words("checking", language))

    def _streamer_shortcut(self, key):
        action = {"mic_hotkey": "toggle_mic", "clip_hotkey": "save_clip"}.get(key)
        if action:
            result = self.run_obs(action, origin="hotkey")
            if result:
                self._notify(words(result, self.language))

    def _chat_status(self, value):
        if not self._stopping:
            self.twitch_status = value
            self.streamer_changed.emit()

    def retry_twitch(self):
        if self._twitch is not None and self.enabled(PLUGIN) and self.twitch_status in ("retry", "denied"):
            self._twitch.start(self.settings(PLUGIN)["twitch_channel"])

    def _chat_received(self, line):
        from luxai.twitch_chat import accepts
        if self._stopping or not self.enabled(PLUGIN) or self.twitch_status != "joined":
            return
        if accepts(line, self.settings(PLUGIN)):
            self._chat_pending.append(line)
            if not self._chat_timer.isActive():
                self._chat_timer.start()

    def _clear_chat(self, login="", msg_id=""):
        def keep(item):
            return (login and item.login != login) or (msg_id and item.id != msg_id)

        self._chat_pending = deque((item for item in self._chat_pending if keep(item)), maxlen=8)
        if not self._chat_pending:
            self._chat_timer.stop()
        if self._chat_overlay is not None:
            self._chat_overlay.remove(login, msg_id)
        flash = self._island_flashes.get("twitch")
        if flash and (not login or flash.data.get("login") == login) and (not msg_id or flash.data.get("id") == msg_id):
            self._island_flashes.pop("twitch", None)
            if not self._stopping:
                self._tick_island()

    def _show_chat_batch(self):
        if not self._chat_pending or self._stopping or not self.enabled(PLUGIN):
            return
        items = list(self._chat_pending)
        self._chat_pending.clear()
        self._display_chat(items, self.settings(PLUGIN))

    def _display_chat(self, items, cfg, *, demo=False):
        if cfg.get("chat_overlay", True):
            if self._chat_overlay is None:
                from luxai.ui_stream_chat import ChatOverlay
                self._chat_overlay = ChatOverlay()
            for item in items[-cfg.get("lines", 4):]:
                self._chat_overlay.push(item, cfg)
        latest = items[-1]
        if cfg.get("chat_island", True):
            self.island_flash("twitch", latest.author, latest.body, seconds=cfg.get("lifetime", 8),
                              login=latest.login, id=latest.id)
        if cfg.get("read_chat", False):
            self._read_chat(latest, cfg, demo=demo)

    def _read_chat(self, line, cfg, *, demo=False):
        # Speech is opt-in. Drop excess lines rather than evicting a queued assistant answer.
        host_cfg = getattr(self.host, "cfg", {}) or {}
        if not host_cfg.get("tts_enabled", True) or not hasattr(self.host, "_queue_speech"):
            return
        now = time.monotonic()
        if not demo:
            from luxai.voices import barge_in_ready
            queue = getattr(self.host, "_speech_queue", None)
            if now < self._chat_next_voice or barge_in_ready.is_set() or (queue is not None and queue.qsize()):
                return
            from luxai.fast_intents import WAKE_ALIASES
            names = list(WAKE_ALIASES) + str(host_cfg.get("wake_prefix", "")).split(",")
            speech = (line.author + " " + line.body).casefold()
            if any(name.strip().casefold() in speech for name in names if name.strip()):
                return
            if re.search(r"https?://|www\.", speech):
                return
        self._chat_next_voice = now + cfg.get("speech_gap", 6)
        from luxai.translation import text_language
        language = text_language(line.body)
        value = (line.author + ". " if cfg.get("read_author", True) else "") + line.body[:160]
        self.host._queue_speech(value, language if language in ("ru", "ro", "en") else self.language)

    def preview_stream_chat(self, cfg, *, overlay_only=False):
        if self._stopping:
            return
        from luxai.twitch_chat import ChatLine
        samples = [ChatLine("demo", name, words(key, self.language)) for name, key in
                   (("Alex", "sample1"), ("Mira", "sample2"))]
        settings = dict(cfg, lifetime=min(8, cfg.get("lifetime", 8)))
        if overlay_only:
            settings.update(chat_island=False, chat_overlay=True, read_chat=False)
        self._display_chat(samples, settings, demo=True)
