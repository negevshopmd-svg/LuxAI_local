"""Local-only Home Assistant tests. No live credentials, devices or fixed ports."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from luxai import home_assistant as ha
from luxai.extensions_catalog import PLUGIN_BY_ID, normalize_state
from luxai.extensions_runtime import ExtensionsRuntime
from luxai.runtime_common import AsyncReply
from luxai.runtime_home import QMessageBox
from luxai.smart_home import aliases, home_request, resolve
from luxai.ui_extension_settings import PluginSettingsView

DUMMY = "test-only-credential"
YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


def entity(key, name, state="off", **attrs):
    return {"entity_id": key, "state": state, "attributes": {"friendly_name": name, **attrs}}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if status == 302:
            self.send_header("Location", "/api/redirected")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        server = self.server
        server.reads.append(self.path)
        if self.headers.get("Authorization") != "Bearer " + DUMMY:
            self.send_json({}, 401)
        elif self.path == "/api/states":
            server.entered.set()
            server.gate.wait(3)
            self.send_json(list(server.items.values()), server.status)
        else:
            self.send_json(server.items.get(self.path.removeprefix("/api/states/")))

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.posts.append((self.path, data))
        if self.headers.get("Authorization") != "Bearer " + DUMMY:
            self.send_json({}, 403)
            return
        if not self.server.ignore:
            item = self.server.items[data["entity_id"]]
            item["state"] = "on" if self.path.endswith("turn_on") else "off"
            if "brightness_pct" in data:
                item["attributes"]["brightness"] = round(data["brightness_pct"] * 2.55)
        self.send_json([])


class HomeTests(unittest.TestCase):
    def test_address_boundary(self):
        self.assertEqual(ha.origin("HTTPS://Server.LAN/"), "https://server.lan:443")
        self.assertEqual(ha.origin("http://[fd42::1]:8123"), "http://[fd42::1]:8123")
        for bad in ("https://example.org", "https://login:secret@server", "file:///foo", "http://127.0.0.1/api",
                    "http://192.168.1.1?token=x", "http://server#foo", "http://server:99999", "http://8.8.8.8",
                    "http://169.254.169.254", "http://[::]", "http://bad host", "http://a\\@b"):
            with self.subTest(bad=bad), self.assertRaises(ha.HomeError):
                ha.origin(bad)
        with patch.object(ha.socket, "getaddrinfo", return_value=[(None, None, None, "", ("8.8.8.8", 80))]), \
                patch.object(ha.socket, "create_connection") as connect:
            with self.assertRaisesRegex(ha.HomeError, "address"):
                ha.HomeClient("http://server.local", DUMMY, threading.Event()).discover()
            connect.assert_not_called()

    def test_no_credential_in_config_and_no_reuse_for_another_server(self):
        with patch("luxai.secure_keys.store_api_key") as store:
            ha.save_token("https://ha.local", DUMMY)
            self.assertEqual(store.call_args.args[1], "home_assistant")
            with patch("luxai.secure_keys.saved_api_key", return_value=store.call_args.args[0]):
                self.assertEqual(ha.load_token("https://ha.local:443/"), DUMMY)
                for url in ("http://ha.local", "https://ha.local:8123", "https://other.local"):
                    with self.assertRaisesRegex(ha.HomeError, "changed"):
                        ha.load_token(url)
            with self.assertRaises(ha.HomeError):
                ha.save_token("https://ha.local", "bad input")
        state = normalize_state({"smart_home": {"settings": {"ha_token": DUMMY}}})
        self.assertNotIn(DUMMY, json.dumps(state))
        self.assertFalse(state["smart_home"]["enabled"])

    def test_commands(self):
        for text, expected in (
            ("Джарвис, умный дом, яркость стол 40 процентов", ("dim", "стол", 40)),
            ("Acasă, setează birou la 35%", ("dim", "birou", 35)),
            ("Casa inteligenta, porneste Lumina", ("on", "lumina", None)),
            ("Smart home, activate scene Evening", ("scene", "evening", None)),
            ("Умный дом, выключи лампу", ("off", "лампу", None)),
            ("Smart home status of light.desk", ("status", "light.desk", None)),
            ("Aprinde birou", None), ("включи свет", None), ("tell me about smart home", None)
        ):
            self.assertEqual(home_request(text), expected, text)

    def test_exact_names_and_duplicate_handling(self):
        devices = {key: ha.Device(key, "Birou", "on") for key in ("light.desk", "switch.desk")}
        with self.assertRaisesRegex(ha.HomeError, "ambiguous"):
            resolve(devices, "birou", {})
        with self.assertRaisesRegex(ha.HomeError, "missing"):
            resolve(devices, "bir", {})
        self.assertEqual(resolve(devices, "lampa", aliases("Lampă = light.desk")), devices["light.desk"])
        for bad in ("desk = lock.front", "lamp = light.all", "desk", "a = light.x\na = switch.y"):
            with self.assertRaises(ha.HomeError):
                aliases(bad)


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        server = self.server = HTTPServer(("127.0.0.1", 0), _Handler)
        self.url = "http://127.0.0.1:%s" % server.server_port
        server.items = {item["entity_id"]: item for item in (
            entity("light.desk", "Lampă", supported_color_modes=["brightness"]),
            entity("light.hall", "Hall", supported_color_modes=["onoff"]),
            entity("switch.plug", "Plug"), entity("scene.evening", "Evening", "unknown"),
            entity("lock.front", "Door"), entity("switch.all", "All"), entity("camera.other", "Camera"),
            entity("light.bed", "Bed", "unavailable"),
        )}
        server.posts, server.reads, server.ignore, server.status = [], [], False, 200
        server.entered, server.gate = threading.Event(), threading.Event()
        server.gate.set()
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.gate.set)
        self.host = SimpleNamespace(cfg={"ui_language": "ro", "response_language": "ro"})
        self.engine = ExtensionsRuntime(self.host)
        self.addCleanup(self.engine.deleteLater)
        self.addCleanup(self.engine.stop)
        self.state = normalize_state({"smart_home": {"enabled": True, "settings": {
            "url": self.url, "aliases": "birou = light.desk\nстол = light.desk"}}})
        self.engine.state = self.state
        self.engine._apply_home()
        self.replies = []
        self.engine.chat_reply.connect(lambda s, lang: self.replies.append(s))
        token = patch("luxai.secure_keys.saved_api_key", return_value=ha._binding(self.url) + DUMMY)
        self.token = token.start()
        self.addCleanup(token.stop)
        confirm = patch("luxai.runtime_home.QMessageBox.question", return_value=NO)
        self.confirm = confirm.start()
        self.addCleanup(confirm.stop)

    def wait(self):
        end = time.monotonic() + 5
        while self.engine._home_op and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertIsNone(self.engine._home_op)

    def command(self, text):
        self.assertIsInstance(self.engine.handle_text_request(text), AsyncReply)
        self.wait()
        return self.replies[-1]

    def test_fresh_discovery_and_verified_dimming(self):
        self.assertFalse(self.server.reads)
        self.assertIn("40%", self.command("Acasă, setează birou la 40%"))
        self.assertEqual(self.server.posts, [("/api/services/light/turn_on", {"entity_id": "light.desk", "brightness_pct": 40})])
        self.assertEqual(self.server.reads, ["/api/states", "/api/states/light.desk"])
        self.assertEqual(len(self.engine.home_devices), 5)
        self.assertIn("pornit", self.command("Умный дом, статус стол"))
        self.assertIn("oprit", self.command("Smart home, turn off light.desk"))
        self.assertEqual(len(self.server.posts), 2)
        self.confirm.assert_not_called()

    def test_switch_and_scene_ask_before_acting(self):
        self.assertIn("anulată", self.command("Smart home turn on Plug"))
        self.assertFalse(self.server.posts)
        self.confirm.return_value = YES
        self.command("Smart home turn on Plug")
        self.assertIn("acceptat", self.command("Умный дом сцена evening"))
        self.assertEqual(self.confirm.call_count, 3)
        self.assertEqual(self.server.posts, [("/api/services/switch/turn_on", {"entity_id": "switch.plug"}),
                                           ("/api/services/scene/turn_on", {"entity_id": "scene.evening"})])

    def test_unverified_never_replays_service(self):
        self.server.ignore = True
        self.assertIn("neconfirmat", self.command("Acasă aprinde birou"))
        self.assertEqual(len(self.server.posts), 1)
        self.assertNotIn("light.desk", self.engine.home_devices)

    def test_no_effect_when_unsupported_or_disabled(self):
        for text in ("turn on Door", "turn on Bed", "set Hall to 20%", "turn on Evening", "scene Plug"):
            self.command("Smart home " + text)
        self.assertEqual(self.engine.run_home("dim", "light.desk", 0), "range")
        self.host._remote_text_replies = []
        self.assertNotIsInstance(self.engine.handle_text_request("Acasă aprinde birou"), AsyncReply)
        self.host._remote_text_replies = None
        self.engine.settings("smart_home")["voice"] = False
        self.assertNotIsInstance(self.engine.handle_text_request("Acasă aprinde birou"), AsyncReply)
        self.state["smart_home"]["enabled"] = False
        self.engine._apply_home()
        self.assertEqual(self.engine.run_home("on", "light.desk"), "disabled")
        self.assertFalse(self.server.posts)
        self.confirm.assert_not_called()

    def test_credential_failure_and_redirect(self):
        for status, code in ((401, "auth"), (403, "auth"), (302, "rejected")):
            self.server.status = status
            self.assertNotIn(DUMMY, self.command("Acasă aprinde birou"))
            self.assertFalse(self.engine.home_connected)
            self.assertEqual(self.engine.home_result, code)
        self.assertNotIn("/api/redirected", self.server.reads)
        self.token.return_value = ""
        self.command("Acasă aprinde birou")
        self.assertEqual(self.engine.home_result, "token")
        self.assertFalse(self.server.posts)

    def test_changed_settings_during_confirmation_never_send(self):
        def change(*args):
            self.engine.settings("smart_home")["url"] = "http://other.local"
            self.engine._apply_home()
            return YES

        self.engine.settings("smart_home")["confirm_lights"] = True
        self.confirm.side_effect = change
        self.command("Acasă aprinde birou")
        self.confirm.assert_called_once()
        self.assertFalse(self.server.posts)
        self.assertFalse(self.engine.home_devices)

    def test_check_when_disabled_cannot_control_until_enabled(self):
        self.state["smart_home"]["enabled"] = False
        self.engine._apply_home()
        self.engine.run_home()
        self.wait()
        self.assertTrue(self.engine.home_connected)
        self.assertEqual(self.engine.run_home("on", "light.desk"), "disabled")
        self.state["smart_home"]["enabled"] = True
        self.engine._apply_home()
        self.assertIn("light.desk", self.engine.home_devices)
        self.assertFalse(self.server.posts)

    def test_disable_during_discovery_discards_result(self):
        self.server.gate.clear()
        self.engine.run_home("on", "light.desk")
        self.assertTrue(self.server.entered.wait(2))
        self.assertEqual(self.engine.run_home("off", "light.desk"), "busy")
        self.state["smart_home"]["enabled"] = False
        self.engine._apply_home()
        self.server.gate.set()
        for worker in threading.enumerate():
            if worker.name == "HomeAssistant":
                worker.join(2)
        self.app.processEvents()
        self.assertFalse(self.engine.home_devices)
        self.assertFalse(self.server.posts)

    def test_search_in_large_device_list_and_languages(self):
        for i in range(10):
            key = f"switch.test_{i}"
            self.server.items[key] = entity(key, f"Extra {i}")
        self.engine.run_home()
        self.wait()
        for language in ("en", "ro", "ru"):
            view = PluginSettingsView(PLUGIN_BY_ID["smart_home"], self.state["smart_home"], language, self.engine)
            panel = view.home_panel
            self.assertFalse(panel.filter.isHidden())
            panel.filter.setText("test_9")
            self.assertEqual(panel.choice.count(), 1)
            self.assertEqual(panel.choice.currentData(), "switch.test_9")
            panel.filter.setText("missing")
            self.assertTrue(panel.buttons["on"].isHidden())
            self.assertTrue(panel.dimmer.isHidden())
            self.assertFalse(view.dirty)
            view.detach()
            view.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_settings_buttons_and_token(self):
        view = PluginSettingsView(PLUGIN_BY_ID["smart_home"], self.state["smart_home"], "ro", self.engine)
        self.addCleanup(QCoreApplication.sendPostedEvents, None, QEvent.Type.DeferredDelete)
        self.addCleanup(view.deleteLater)
        self.addCleanup(view.detach)
        view.home_check.click()
        self.wait()
        panel = view.home_panel
        self.assertEqual(panel.choice.count(), 5)
        panel.choice.setCurrentIndex(panel.choice.findData("light.desk"))
        self.assertFalse(panel.dimmer.isHidden())
        panel.slider.setValue(66)
        panel.apply.click()
        self.wait()
        self.assertEqual(self.server.posts[0][1]["brightness_pct"], 66)
        panel.choice.setCurrentIndex(panel.choice.findData("scene.evening"))
        self.assertTrue(panel.dimmer.isHidden())
        self.assertTrue(panel.buttons["on"].isHidden())
        self.assertFalse(panel.buttons["scene"].isHidden())
        panel.choice.setCurrentIndex(panel.choice.findData("light.bed"))
        self.assertFalse(panel.buttons["on"].isEnabled())
        view.fields["url"].setText("http://other.local:8123")
        view.fields["ha_token"].line.setText(DUMMY)
        with patch("luxai.secure_keys.store_api_key") as store:
            self.assertTrue(view.flush())
            store.assert_called_once_with(ha._binding("http://other.local:8123") + DUMMY, ha.PROVIDER)
        self.assertFalse(view.fields["ha_token"].line.text())
        self.assertNotIn(DUMMY, json.dumps(view.draft()))
        self.confirm.return_value = YES
        with patch("luxai.secure_keys.clear_api_key") as clear:
            view.fields["ha_token"].forget_action.trigger()
            clear.assert_called_once_with(ha.PROVIDER)
        view.fields["url"].setText("https://user:bad@server.local/")
        self.assertFalse(view.flush())
