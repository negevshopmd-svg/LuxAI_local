"""Streamer helper: exercise real local WebSocket frames, OBS actions and read-only Twitch chat."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, QEventLoop, QTimer, Qt
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebSockets import QWebSocketServer
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from luxai import extensions_catalog as catalog, obs_control as obs, secure_keys, status_island
from luxai.extensions_runtime import AsyncReply, ExtensionsRuntime
from luxai.streamer import obs_request
from luxai.twitch_chat import ChatLine, accepts, channel_name
from luxai.ui_extension_settings import PluginSettingsView
from luxai.ui_status_island import compact_text

PLUGIN = "streamer_helper"


def wait_until(check, ms=3000):
    end = time.monotonic() + ms / 1000
    while not check() and time.monotonic() < end:
        loop = QEventLoop()
        QTimer.singleShot(5, loop.quit)
        loop.exec()
    return bool(check())


class CatalogTests(unittest.TestCase):
    def test_release_notes_do_not_disappear_with_the_dash_used_by_the_readmes(self):
        from luxai.whats_new import read_notes
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "README_EN.txt").write_text(
                "0.4.6l — Streamer helper. OBS and Twitch.\nFile editing.\n\n0.4.6k: Captions\n", encoding="utf-8")
            self.assertEqual(read_notes("en", root),
                             [("0.4.6l", "Streamer helper. OBS and Twitch. File editing."), ("0.4.6k", "Captions")])

    def test_plugin_available_and_secrets_never_in_state(self):
        plugin = catalog.PLUGIN_BY_ID[PLUGIN]
        self.assertTrue(plugin.ready)
        keys = [key for section in catalog.sections_for(plugin) for key in section.keys if not key.startswith("@")]
        self.assertCountEqual(keys, [s.key for s in plugin.settings])
        state = catalog.normalize_state({PLUGIN: {"enabled": True, "settings": {
            "obs_password": "private", "read_chat": True, "lines": -9, "opacity": float("inf"),
            "speech_gap": 0, "corner": [], "chat_island": False, "clip_hotkey": "ctrl+alt+f7"}}})
        settings = state[PLUGIN]["settings"]
        self.assertTrue(state[PLUGIN]["enabled"])
        self.assertNotIn("private", json.dumps(state))
        self.assertNotIn("obs_password", settings)
        self.assertTrue(settings["read_chat"])
        self.assertFalse(settings["chat_island"])
        for key in ("lines", "opacity", "speech_gap", "corner"):
            self.assertEqual(settings[key], catalog.default_settings(plugin)[key])
        self.assertIn((PLUGIN, "clip_hotkey", "ctrl+alt+f7"), catalog.active_hotkeys(state))
        self.assertFalse(catalog.normalize_state({})[PLUGIN]["enabled"])

    def test_strict_local_address(self):
        self.assertEqual(obs.obs_url("ws://localhost:4455/"), "ws://127.0.0.1:4455")
        self.assertEqual(obs.obs_url("[::1]"), "ws://[::1]:4455")
        for address in ["", "127.0.0.1:65536", "localhost:0", "evil.example", "localhost/path",
                        "127.0.0.1@evil.example", "ws://localhost:4455?token=1", "localhost:−42"]:
            with self.assertRaises(obs.ObsError, msg=address):
                obs.obs_url(address)

    def test_three_languages_and_no_unrelated_requests(self):
        samples = {
            "Джарвис, ОБС, выключи микрофон!": ("mute", ""),
            "Джарвис, OBS, сцена Игра": ("scene", "Игра"),
            "Jarvis, OBS, schimbă scena în „Meci cu prietenii”": ("scene", "Meci cu prietenii"),
            "OBS, arată scenele": ("scenes", ""),
            "pornește înregistrarea în OBS": ("start_record", ""),
            "OBS, opreste inregistrarea": ("stop_record", ""),
            "OBS, salvează clipul": ("save_clip", ""),
            "переключи сцену на Камера в обс": ("scene", "Камера"),
            "OBS, pause recording": ("pause_record", ""),
            "OBS, resume recording": ("resume_record", ""),
            "включи буфер повторов в ОБС": ("start_replay", ""),
            "OBS, stop replay buffer": ("stop_replay", ""),
            "start streaming in OBS": ("start_stream", ""),
            "О Б С останови стрим": ("stop_stream", ""),
            "OBS Studio, next scene": ("next_scene", ""),
            "OBS, предыдущая сцена": ("prev_scene", ""),
        }
        for utterance, expected in samples.items():
            self.assertEqual(obs_request(utterance), expected, utterance)
        for text in ["выключи микрофон", "mute mic in Discord", "stop recording", "deschide OBS",
                     "do not start streaming in OBS", "OBS stop recording and go live", "OBS, stop\nstreaming",
                     "read OBS go live", "как включить эфир в OBS", "salvează clipul", "go live"]:
            self.assertIsNone(obs_request(text), text)
        self.assertEqual(obs_request("Начни стрим", implicit_stream=True), ("start_stream", ""))

    def test_canonical_channels_and_filters(self):
        for value in ["Test_1", "#test_1", "@test_1", "https://www.twitch.tv/Test_1/"]:
            self.assertEqual(channel_name(value), "test_1")
        for bad in ["twitch.tv/a/video", "https://twitch.tv.bad/test", "a\r\nPRIVMSG #test", "a b", "юзер", "a"*26, []]:
            self.assertFalse(channel_name(bad))
        self.assertFalse(accepts(ChatLine("test", "Test", "!help"), {}))
        self.assertFalse(accepts(ChatLine("test", "Test", "go to https://example.test"), {}))
        self.assertFalse(accepts(ChatLine("test", "Someone", "Hello"), {"ignored_users": "one\n@Test"}))
        self.assertTrue(accepts(ChatLine("test", "Test", "!hello"), {"skip_commands": False}))

    def test_optional_password_and_invalid_hello(self):
        self.assertNotIn("authentication", obs.identify({"rpcVersion": 1}, "unused")["d"])
        for hello in [{}, {"rpcVersion": True}, {"rpcVersion": 1, "authentication": {"salt": "x"}}]:
            with self.assertRaises(obs.ObsError):
                obs.identify(hello, "unused")


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.host = NS(cfg={"ui_language": "en", "language": "en"}, _queue_speech=Mock())
        self.engine = ExtensionsRuntime(self.host)
        self.addCleanup(self.engine.deleteLater)
        self.addCleanup(self.engine.stop)
        self.engine.state = catalog.normalize_state({PLUGIN: {"enabled": True}})
        self.cfg = self.engine.settings(PLUGIN)
        self.engine._apply_streamer()

    def tearDown(self):
        self.doCleanups()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def server(self):
        server = QWebSocketServer("Jarvis test", QWebSocketServer.SslMode.NonSecureMode)
        self.assertTrue(server.listen(QHostAddress.SpecialAddress.LocalHost, 0))
        self.addCleanup(server.close)
        self._server = server
        return "127.0.0.1:" + str(server.serverPort())

    def page(self, language="en"):
        with patch.object(self.engine, "has_secret", return_value=False):
            view = PluginSettingsView(catalog.PLUGIN_BY_ID[PLUGIN], self.engine.state[PLUGIN], language, self.engine)
        self.addCleanup(view.deleteLater)
        self.addCleanup(view.detach)
        return view


class WorkerShutdown(QtCase):
    """A late clipboard read used to raise RuntimeError after the Qt owner was deleted."""

    def test_worker_delivery_after_shutdown_is_ignored(self):
        signal = Mock()
        self.engine.test_delivery = signal
        self.engine._worker_result("test_delivery", 1)
        signal.emit.assert_called_once_with(1)
        self.engine.stop()
        self.engine._worker_result("test_delivery", 2)
        signal.emit.assert_called_once_with(1)

    def test_worker_delivery_after_qt_deletion_does_not_escape(self):
        from shiboken6 import delete, isValid
        runtime = ExtensionsRuntime(self.host)
        callback = runtime._worker_callback("_clip_history_loaded")
        delete(runtime)
        self.assertFalse(isValid(runtime))
        callback(None, 1)

    def test_does_not_silence_unrelated_failures(self):
        self.engine.test_delivery = Mock()
        self.engine.test_delivery.emit.side_effect = RuntimeError("unexpected")
        with self.assertRaisesRegex(RuntimeError, "unexpected"):
            self.engine._worker_result("test_delivery", 5)


class ObsIntegration(QtCase):
    """A loopback-only OBS 5 peer. It does not have any streaming or recording capability."""
    def setUp(self):
        super().setUp()
        self.cfg["obs_host"] = self.server()
        self._server.newConnection.connect(self._connect)
        self.engine._apply_streamer()
        self.sessions, self.requests, self.replies = [], [], []
        self.outputs = {"stream": False, "record": False, "paused": False, "replay": False, "muted": False}
        self.scene, self.mic = "Camera", "Mic/Aux"
        self.mode = "normal"
        self.auth = False
        self.engine.chat_reply.connect(lambda text, lang: self.replies.append((text, lang)))
        auth = patch("luxai.obs_socket._password", return_value="test only")
        self.addCleanup(auth.stop)
        self.password = auth.start()

    def _connect(self):
        peer = self._server.nextPendingConnection()
        self.sessions.append(peer)
        self.addCleanup(peer.abort)
        peer.textMessageReceived.connect(lambda text: self._receive(peer, json.loads(text)))
        data = {"rpcVersion": 1}
        if self.auth:
            data["authentication"] = {"salt": "s", "challenge": "c"}
        peer.sendTextMessage(json.dumps({"op": 0, "d": data}))

    def _receive(self, peer, packet):
        data = packet["d"]
        if packet["op"] == 1:
            self.auth_sent = data.get("authentication")
            peer.sendTextMessage('{"op":2,"d":{"negotiatedRpcVersion":1}}')
            return
        key = data["requestType"]
        body = data.get("requestData", {})
        self.requests.append((key, body))
        if self.mode == "silent":
            return
        response = self._answer(key, body, peer)
        ok = self.mode != "refuse"
        result = {"requestType": key, "requestId": "wrong" if self.mode == "mismatch" else data["requestId"],
                  "requestStatus": {"result": ok, "code": 100 if ok else 500, "comment": "server-only"},
                  "responseData": response}
        peer.sendTextMessage(json.dumps({"op": 7, "d": result}))

    def _answer(self, key, body, peer):
        for field, query in (("stream", "Stream"), ("record", "Record"), ("replay", "ReplayBuffer")):
            if key == "Get" + query + "Status":
                return {"outputActive": self.outputs[field], "outputPaused": self.outputs["paused"]}
            if key in ("Start" + query, "Stop" + query):
                self.outputs[field] = key.startswith("Start")
                return {}
        if key in ("PauseRecord", "ResumeRecord"):
            self.outputs["paused"] = key == "PauseRecord"
        if key == "GetSceneList":
            return {"currentProgramSceneName": self.scene,
                    "scenes": [{"sceneName": name} for name in ("Camera", "Joc", "DS")]}
        if key == "GetCurrentProgramScene":
            return {"sceneName": self.scene}
        if key == "SetCurrentProgramScene":
            self.scene = body["sceneName"]
        if key == "GetInputList":
            return {"inputs": [{"inputName": "Silent test"}, {"inputName": "Mic/Aux"}]}
        if key == "GetSpecialInputs":
            return {"mic1": self.mic}
        if key == "GetInputMute":
            return {"inputMuted": self.outputs["muted"]}
        if key == "SetInputMute" and self.mode != "ignored":
            self.outputs["muted"] = body["inputMuted"]
        if key == "GetLastReplayBufferReplay":
            return {"savedReplayPath": "previous"}
        if key == "SaveReplayBuffer":
            peer.sendTextMessage('{"op":5,"d":{"eventType":"ReplayBufferSaved","eventData":{"savedReplayPath":"new"}}}')
        return {}

    def operate(self, action, expected=None, target=""):
        self.assertIsNone(self.engine.run_obs(action, target))
        self.assertTrue(wait_until(lambda: self.engine._obs_job is None))
        self.assertEqual(self.engine.obs_result, expected or action)

    def test_connections_list_requires_an_actual_reply_not_the_default_address(self):
        from luxai.ui_extensions import ExtensionsPage
        page = ExtensionsPage(self.engine.state, self.engine)
        self.addCleanup(page.deleteLater)
        page.language = "en"
        page._update_connections()
        cards = {card.connection[0]: card for card in page.connection_cards}
        self.assertEqual(cards["obs"].status.text(), "Not checked yet")
        self.engine.obs_result = "offline"
        self.engine.streamer_changed.emit()
        self.assertEqual(cards["obs"].status.text(), "OBS error")
        self.engine.obs_state = obs.ObsState()
        self.engine.obs_result = "status"
        self.engine._chat_status("joined")
        self.assertEqual(cards["obs"].status.text(), "OBS responded")
        self.assertEqual(cards["twitch"].status.text(), "Connected")
        self.engine._chat_status("retry")
        self.assertEqual(cards["twitch"].status.text(), "Reconnecting…")

    def test_password_and_read_only_status(self):
        self.auth = True
        self.operate("status")
        digest = lambda x: base64.b64encode(hashlib.sha256(x).digest())
        self.assertEqual(self.auth_sent, digest(digest(b"test onlys") + b"c").decode())
        self.assertTrue(all(key.startswith("Get") for key, _ in self.requests))
        self.assertEqual(self.engine.obs_state.scenes, ("Camera", "Joc", "DS"))
        self.assertFalse(self.engine.obs_state.muted)
        self.password.return_value = ""
        self.operate("status", "need_password")

    def test_stream_needs_local_confirmation_and_never_toggles_on_a_repeat(self):
        from luxai.runtime_streamer import QMessageBox
        with patch("luxai.runtime_streamer.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
            self.assertEqual(self.engine.run_obs("start_stream"), "cancelled")
            self.assertEqual(self.sessions, [])
        with patch("luxai.runtime_streamer.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes) as confirm:
            self.operate("start_stream")
            self.assertTrue(self.engine.obs_state.stream)
            self.operate("start_stream")
            self.operate("stop_stream")
            self.assertFalse(self.engine.obs_state.stream)
            self.assertEqual(confirm.call_count, 3)
        self.assertEqual([k for k, _ in self.requests if not k.startswith("Get")], ["StartStream", "StopStream"])

    def test_record_pause_resume_stop_and_clip(self):
        self.operate("pause_record", "no_record")
        for action in ("start_record", "pause_record", "resume_record", "stop_record"):
            self.operate(action)
        self.operate("save_clip", "replay_off")
        self.operate("start_replay")
        self.operate("save_clip")
        self.operate("stop_replay")
        self.assertFalse(any(self.outputs.values()))
        self.assertEqual(self.requests.count(("SaveReplayBuffer", {})), 1)

    def test_only_exact_scene_and_confirmed_microphone_state(self):
        self.operate("scene", "no_scene", "Jo")
        self.assertEqual(self.scene, "Camera")
        self.operate("scene", target="joc")
        self.assertEqual(self.scene, "Joc")
        self.operate("next_scene", "scene")
        self.assertEqual(self.scene, "DS")
        self.operate("prev_scene", "scene")
        self.cfg["mic_input"] = "silent test"
        self.operate("mute")
        self.assertIn(("SetInputMute", {"inputMuted": True, "inputName": "Silent test"}), self.requests)
        self.mode = "ignored"
        self.operate("unmute", "unverified")
        self.assertIsNone(self.engine.obs_state)
        self.cfg["mic_input"] = "nonexistent"
        self.operate("mute", "no_mic")

    def test_mismatched_responses_fail_closed_and_do_not_echo_server_messages(self):
        self.mode = "mismatch"
        self.operate("start_record", "protocol")
        self.assertFalse(self.outputs["record"])
        self.mode = "refuse"
        self.assertIsInstance(self.engine.handle_text_request("OBS, mute mic"), AsyncReply)
        self.assertTrue(wait_until(lambda: self.replies))
        self.assertNotIn("server-only", self.replies[-1][0])
        self.assertFalse(self.outputs["muted"])

    def test_busy_cancellation_on_disable_and_no_late_answer(self):
        self.mode = "silent"
        self.assertIsInstance(self.engine.handle_text_request("OBS, start recording"), AsyncReply)
        self.assertTrue(wait_until(lambda: self.requests))
        self.assertEqual(self.engine.run_obs("save_clip"), "busy")
        self.engine.state[PLUGIN]["enabled"] = False
        self.engine._apply_streamer()
        self.assertIsNone(self.engine._obs_job)
        self.assertEqual(self.engine.run_obs("start_record"), "disabled")
        self.assertEqual(len(self.replies), 1)
        self.assertFalse(self.outputs["record"])
        self.mode = "normal"
        self.operate("status")
        self.assertEqual(len(self.replies), 1)

    def test_duplicate_mic_hotkey_and_disabled_hotkey(self):
        self.engine._notify = Mock()
        self.engine._on_hotkey(PLUGIN + ".mic_hotkey")
        self.engine._on_hotkey(PLUGIN + ".mic_hotkey")
        self.assertTrue(wait_until(lambda: self.engine._obs_job is None))
        self.assertEqual(sum(k == "SetInputMute" for k, _ in self.requests), 1)
        self.engine.state[PLUGIN]["enabled"] = False
        self.engine._on_hotkey(PLUGIN + ".mic_hotkey")
        self.assertIsNone(self.engine._obs_job)

    def test_main_route_and_literal_scene_name(self):
        from main import MainWindow
        from luxai.command_registry import CommandRegistry
        with tempfile.TemporaryDirectory() as tmp:
            self.host.command_registry = CommandRegistry(path=Path(tmp) / "commands.json")
            self.host.mic_status = QLabel()
            self.host._saved_command_matches = lambda text: MainWindow._saved_command_matches(self.host, text)
            self.host.dictation_active = False
            self.host.command_wizard = NS(active=False)
            self.host.extensions_runtime = self.engine
            MainWindow.run_command(self.host, "Джарвис, OBS, сцена DS")
            self.assertTrue(wait_until(lambda: self.replies))
            self.assertEqual(self.scene, "DS")
            self.assertIn("DS", self.replies[0][0])

    def test_panel_check_refresh_scene_and_buttons(self):
        view = self.page()
        panel = view.obs_panel
        self.assertTrue(panel.controls.isHidden())
        panel.button.click()
        self.assertTrue(wait_until(lambda: not panel.controls.isHidden()))
        panel.scenes.setCurrentText("Joc")
        self.engine.streamer_changed.emit()
        self.assertEqual(panel.scenes.currentText(), "Joc")
        panel.switch.click()
        self.assertTrue(wait_until(lambda: self.engine.obs_result == "scene"))
        self.assertEqual(self.scene, "Joc")
        panel.buttons["record"].click()
        self.assertTrue(wait_until(lambda: panel.buttons["pause"].isEnabled()))
        self.assertEqual(panel.buttons["record"].property("obsAction"), "stop_record")
        self.assertFalse(panel.buttons["clip"].isEnabled())
        self.assertFalse(any(b.autoDefault() for b in panel.findChildren(QPushButton)))


class TwitchIntegration(QtCase):
    def setUp(self):
        super().setUp()
        endpoint = "ws://" + self.server()
        patched = patch("luxai.twitch_chat._ENDPOINT", endpoint)
        patched.start()
        self.addCleanup(patched.stop)
        self.lines = []
        island_patch = patch.object(self.engine, "island_flash")
        self.island = island_patch.start()
        self.addCleanup(island_patch.stop)
        self._server.newConnection.connect(self._guest)

    def _guest(self):
        self.peer = self._server.nextPendingConnection()
        self.addCleanup(self.peer.abort)
        self.peer.textMessageReceived.connect(self.lines.append)

    def join(self):
        self.cfg.update(twitch_channel="#Test", chat_island=True, chat_overlay=True, read_chat=True)
        self.engine._apply_streamer()
        self.assertTrue(wait_until(lambda: len(self.lines) == 2))
        self.assertTrue(self.lines[0].startswith("CAP REQ"))
        self.assertTrue(self.lines[1].startswith("NICK justinfan"))
        self.peer.sendTextMessage(":server 001 guest :Hello\r\n:server 376 guest :End\r\n")
        self.assertTrue(wait_until(lambda: "JOIN #test\r\n" in self.lines))
        self.peer.sendTextMessage("@room-id=1 :tmi.twitch.tv ROOMSTATE #test\r\nPING :tmi.twitch.tv\r\n")
        self.assertTrue(wait_until(lambda: self.engine.twitch_status == "joined" and len(self.lines) >= 4))
        self.assertEqual(self.lines[-1], "PONG :tmi.twitch.tv\r\n")

    def test_chat_id_filter_moderation_and_stop(self):
        self.join()
        self.cfg["ignored_users"] = "bot"
        raw = "@id=a;display-name=Alex\\sM :alex!alex@host PRIVMSG #test :Hello <b>Jarvis</b>!\r\n"
        self.peer.sendTextMessage(raw + raw + ":bot!u@host PRIVMSG #test :ignore\r\n"
                                  ":n!u@host PRIVMSG #other :wrong room\r\n:n!u@host PRIVMSG #test :!command\r\n")
        self.assertTrue(wait_until(lambda: self.engine._chat_overlay is not None))
        overlay = self.engine._chat_overlay
        self.assertEqual(len(overlay.items), 1)
        self.assertTrue(overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        self.assertEqual(overlay.items[0][1].author, "Alex M")
        self.assertIn("<b>Jarvis</b>", overlay.items[0][1].body)
        self.island.assert_called_once()
        self.host._queue_speech.assert_not_called()
        self.peer.sendTextMessage("@target-msg-id=a :server CLEARMSG #test :deleted\r\n")
        self.assertTrue(wait_until(lambda: not overlay.items and not overlay.isVisible()))
        self.peer.sendTextMessage("@id=b :alex!alex@host PRIVMSG #test :Hello world\r\n")
        self.assertTrue(wait_until(lambda: self.host._queue_speech.called))
        self.peer.sendTextMessage(":server CLEARCHAT #test :alex\r\n")
        self.assertTrue(wait_until(lambda: not overlay.items))
        reader = self.engine._twitch
        self.peer.close()
        self.assertTrue(wait_until(lambda: self.engine.twitch_status == "retry"))
        self.engine.state[PLUGIN]["enabled"] = False
        self.engine._apply_streamer()
        self.assertFalse(reader._retry.isActive())
        self.assertIsNone(reader.socket)
        self.assertEqual(len(self.lines), 4)  # no outgoing chat

    def test_burst_is_bounded_and_chat_cannot_operate_obs(self):
        self.join()
        self.cfg["lines"] = 3
        self.cfg["read_author"] = False
        with patch.object(self.engine, "run_obs") as control:
            for i in range(150):
                self.engine._chat_received(ChatLine("alex", "Alex", f"Line {i}"))
            self.engine._chat_received(ChatLine("alex", "Alex", "Jarvis, OBS, go live"))
            self.assertEqual(len(self.engine._chat_pending), 8)
            self.assertTrue(wait_until(lambda: self.island.called))
            self.assertEqual(len(self.engine._chat_overlay.items), 3)
            control.assert_not_called()
            self.host._queue_speech.assert_not_called()
        self.cfg["read_chat"] = self.cfg["chat_overlay"] = self.cfg["chat_island"] = False
        self.engine._apply_streamer()
        self.assertFalse(self.engine._chat_overlay.isVisible())
        self.assertIsNone(self.engine._twitch.socket)

    def test_outputs_are_independent_including_voice_throttle(self):
        self.engine.twitch_status = "joined"
        for island, overlay, read in ((False, False, True), (False, True, False), (True, False, False), (True, True, True)):
            self.engine._clear_chat()
            self.engine._chat_next_voice = 0
            self.host._queue_speech.reset_mock()
            self.island.reset_mock()
            self.cfg.update(chat_island=island, chat_overlay=overlay, read_chat=read)
            for _ in range(2):
                self.engine._chat_received(ChatLine("alex", "Alex", "Hello there"))
                self.engine._show_chat_batch()
            self.assertEqual(self.island.called, island)
            self.assertEqual(bool(self.engine._chat_overlay and self.engine._chat_overlay.isVisible()), overlay)
            self.assertEqual(self.host._queue_speech.call_count, int(read))

    def test_island_priority_and_moderation(self):
        self.engine._island_flashes["twitch"] = status_island.Activity(
            "twitch", "Alex", "Hi", data={"login": "alex", "id": "hi"})
        item = self.engine._island_flashes["twitch"]
        self.assertEqual(compact_text(item), "Alex: Hi")
        self.assertTrue(status_island.allowed("twitch", {"p_notifications": "off"}))
        self.assertFalse(status_island.allowed("twitch", {"p_twitch": "off"}))
        self.engine._clear_chat("", "other")
        self.assertIn("twitch", self.engine._island_flashes)
        self.engine._clear_chat("alex", "")
        self.assertNotIn("twitch", self.engine._island_flashes)

    def test_settings_disabled_and_preview_do_not_connect(self):
        self.engine.state[PLUGIN]["enabled"] = False
        self.cfg["twitch_channel"] = "test"
        self.engine._apply_streamer()
        for language in ("ru", "en", "ro"):
            view = self.page(language)
            self.assertTrue(view.enable_switch.isEnabled())
            self.assertFalse(view.dirty)
            self.assertEqual(view.collect(), self.cfg)
            self.assertEqual(len(view.cards), 6)
            self.assertIn("Twitch", view.twitch_row.title.text() + view.fields["twitch_channel"].placeholderText() +
                          view.rows["twitch_channel"].title_label.text())
            view.fields["twitch_channel"].setText("bad room")
            with self.assertRaises(ValueError):
                view.collect()
            view.fields["twitch_channel"].setText("test")
            view.fields["obs_host"].setText("external.invalid:4455")
            with self.assertRaises(ValueError):
                view.collect()
            view._autosave_timer.stop()
        self.engine.preview_stream_chat(self.cfg, overlay_only=True)
        self.assertTrue(self.engine._chat_overlay.isVisible())
        self.assertIsNone(self.engine._twitch)
        self.assertFalse(self._server.hasPendingConnections())

    @unittest.skipUnless(sys.platform == "win32", "Windows encrypted storage")
    def test_password_saved_only_in_protected_store(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(secure_keys, "SECRET_DIR", Path(tmp) / "protected"), \
                patch.object(secure_keys, "LEGACY_SECRET_DIR", Path(tmp) / "old"):
            view = self.page()
            saved = Mock()
            view.saved.connect(saved)
            password = "local test password"
            view.fields["obs_password"].line.setText(password)
            self.assertTrue(view.save())
            self.assertEqual(secure_keys.saved_api_key("obs"), password)
            self.assertNotIn(password.encode(), secure_keys._secret_file("obs").read_bytes())
            self.assertEqual(view.fields["obs_password"].value(), "")
            self.assertNotIn(password, repr(saved.call_args))
            self.assertTrue(view.fields["obs_password"].forget_action.isVisible())
            from luxai.ui_streamer import QMessageBox
            with patch("luxai.ui_streamer.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                view.fields["obs_password"].forget_action.trigger()
            self.assertFalse(secure_keys.saved_api_key("obs"))
