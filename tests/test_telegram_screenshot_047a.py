"""0.4.7a: PC Control should return a photo on request, privately and without saving it."""
from email.parser import BytesParser
from email.policy import default
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from luxai import extensions_catalog as catalog
from luxai import telegram_control as tg
from luxai import telegram_screenshot as screen
from luxai.ui_extension_settings import PluginSettingsView

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pc_control_041b as base  # noqa: E402


def message(text="/screenshot", sender=111, **values):
    update = base.message(text, sender)
    update["message"]["chat"]["type"] = "private"
    update["message"].update(date=int(time.time()))
    update["message"].update(values)
    return update


def callback(key):
    update = base.callback(key)
    update["callback_query"]["message"].update(chat={"id": 111, "type": "private"}, date=1)
    return update


class PhotoTests(unittest.TestCase):
    def test_only_direct_requests(self):
        for phrase in ("/screenshot", "/screen", "/screenshot@JARVIS_BOT", "Сделай скриншот",
                       "Джарвис, пришли мне скрин экрана!", "сделай скрин и отправь мне",
                       "отправь снимок экрана", "Fă un scrinșot și trimite-mi", "fa scrinsot",
                       "Trimite-mi o captură de ecran, te rog!", "Please send me a screenshot",
                       "poți să îmi faci un screenshot și să mi-l trimiți?", "можешь прислать мне скриншот",
                       "take a screenshot and send it to me"):
            with self.subTest(phrase=phrase):
                self.assertTrue(screen.requested(phrase, "jarvis_bot"))
        for phrase in ("", "don't take a screenshot", "what is a screenshot?", "open screenshot.jpg",
                       "salvează o captură de ecran", "сделай скриншот окна", "не делай скриншот",
                       "send a screenshot to Bob", "сделай скрин и отправь в группу",
                       "/screenshot 333", "/screenshot@other_bot", "/screenshot@"):
            with self.subTest(phrase=phrase):
                self.assertFalse(screen.requested(phrase, "jarvis_bot"))

    def test_primary_display_only_no_disk_or_clipboard(self):
        primary = dict(left=0, top=0, width=64, height=32)
        grabber = mock.MagicMock()
        grabber.monitors = [dict(left=-32, top=0, width=96, height=32),
                            dict(left=-32, top=0, width=32, height=32), primary]
        grabber.grab.return_value = mock.Mock(width=64, height=32, bgra=b"\x33\x66\x99\xff" * 2048)
        mss = mock.MagicMock()
        mss.MSS.return_value.__enter__.return_value = grabber
        with mock.patch.dict(sys.modules, mss=mss):
            photo = screen.capture_primary()
            grabber.grab.assert_called_once_with(primary)
            image = QImage.fromData(photo, "JPEG")
            self.assertEqual((image.width(), image.height()), (64, 32))
            self.assertGreater(image.pixelColor(0, 0).red(), image.pixelColor(0, 0).blue())
            grabber.monitors = grabber.monitors[:2]
            with self.assertRaises(StopIteration):
                screen.capture_primary()
            grabber.grab.assert_called_once()

    def test_photo_size_and_invalid_image(self):
        with self.assertRaises(ValueError):
            screen.encode_photo(QImage())
        image = QImage(4000, 800, QImage.Format.Format_RGB32)
        image.fill(0xFF5678AB)
        scaled = QImage.fromData(screen.encode_photo(image))
        self.assertEqual((scaled.width(), scaled.height()), (3840, 768))

    def test_multipart_upload_in_memory_only(self):
        opener = mock.MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = b'{"ok":true,"result":{"message_id":2}}'
        photo = b"\xff\xd8\x00\r\n\xff\xd9"
        tg.call(base.TOKEN, "sendPhoto", {"chat_id": 111, "photo": photo}, opener=opener)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, tg.API.format(token=base.TOKEN, method="sendPhoto"))
        body = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + request.get_header("Content-type").encode() + b"\r\n\r\n" + request.data)
        parts = {part.get_param("name", header="content-disposition"): part for part in body.iter_parts()}
        self.assertEqual(set(parts), {"photo", "chat_id", "protect_content"})
        self.assertEqual(parts["photo"].get_payload(decode=True), photo)
        self.assertEqual(parts["photo"].get_filename(), "screen.jpg")
        self.assertEqual(parts["photo"].get_content_type(), "image/jpeg")
        self.assertEqual(parts["chat_id"].get_payload(), "111")
        self.assertEqual(parts["protect_content"].get_payload(), "true")
        self.assertNotIn(base.TOKEN.encode(), request.data)
        for chat, raw in ((-111, photo), ("111", photo), (111, b""), (111, "file.png")):
            with self.assertRaises(tg.TelegramError):
                tg.call(base.TOKEN, "sendPhoto", {"chat_id": chat, "photo": raw}, opener=opener)
        opener.open.assert_called_once()
        opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(
            {"ok": False, "description": base.TOKEN}).encode()
        with self.assertRaises(tg.TelegramError) as error:
            tg.call(base.TOKEN, "sendPhoto", {"chat_id": 111, "photo": photo}, opener=opener)
        self.assertNotIn(base.TOKEN, str(error.exception))

    def test_locked_stale_revoked_and_send_failure(self):
        for reason in ("locked", "lock_during_capture", "cancel", "stale", "failed", "unknown", "stop"):
            with self.subTest(reason=reason):
                request = screen.Request(111)
                status, caller = mock.Mock(), mock.Mock(side_effect=tg.TelegramNotSent("private detail"))
                bot = tg.TelegramBot(base.TOKEN, None, status, caller=caller)

                def capture():
                    if reason == "stop":
                        bot.stop()
                    if reason == "cancel":
                        request.cancelled.set()
                    if reason == "failed":
                        raise ValueError("private detail")
                    return b"jpeg"

                if reason == "stale":
                    request.created -= 20
                with mock.patch.object(screen, "unlocked", side_effect=[reason != "locked", reason != "lock_during_capture"]), \
                        mock.patch.object(screen, "capture_primary", side_effect=capture) as grab:
                    bot._send_screenshot(request)
                self.assertEqual(grab.call_count, int(reason not in ("locked", "stale")))
                self.assertEqual(caller.call_count, int(reason == "unknown"))
                results = [item.args[1]["result"] for item in status.call_args_list]
                expected = {"cancel": [], "stop": [], "unknown": ["screen_sending", "screen_unknown"],
                            "locked": ["screen_locked"], "lock_during_capture": ["screen_locked"]}
                self.assertEqual(results, expected.get(reason, ["screen_" + reason]))


class PrivateBotTests(unittest.TestCase):
    make = base.RuntimeTests.make

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_opt_in_and_preview_in_all_languages(self):
        for lang in ("ru", "ro", "en"):
            state = catalog.normalize_state({"pc_control": {"settings": {"screenshots": "true"}}})
            entry = state["pc_control"]
            self.assertFalse(entry["settings"]["screenshots"])
            view = PluginSettingsView(catalog.PLUGIN_BY_ID["pc_control"], entry, lang)
            try:
                count = view.preview_menu.count()
                view.fields["screenshots"].setChecked(True)
                self.assertTrue(view.collect()["screenshots"])
                self.assertEqual(view.preview_menu.count(), count + 1)
                self.assertEqual(view.preview_menu.itemAt(1).widget().text(), tg.t("screen", lang).removeprefix("📸 "))
            finally:
                view.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_off_by_default_no_ai_fallback(self):
        engine, host, bot = self.make(owner_id="111")
        host.run_remote_text = mock.Mock()
        engine._on_pc_update(message("сделай скриншот"))
        self.assertEqual(bot.sent, [("sendMessage", {"chat_id": 111, "text": tg.t("screen_off", "ru")})])
        host.run_remote_text.assert_not_called()
        self.assertFalse(host.runs)

    def test_no_screenshot_for_strangers_groups_forwards_or_stale_messages(self):
        for update in (message(sender=222), message(chat={"id": -111, "type": "group"}),
                       message(chat={"id": 222, "type": "private"}), message(chat={"id": 111}),
                       message(forward_origin={}), message(via_bot={}), message(date=1),
                       dict(message(), _bot_gen=-1)):
            with self.subTest(update=update):
                engine, host, bot = self.make(owner_id="111", screenshots=True)
                host.run_remote_text = mock.Mock()
                engine._on_pc_update(update)
                host.run_remote_text.assert_not_called()
                self.assertFalse(host.runs)
                self.assertNotIn("sendPhoto", [m for m, _ in bot.sent])

    def test_inline_keyboard_and_typed_request_without_free_text(self):
        for mode in ("inline", "keyboard", "text"):
            engine, _, bot = self.make(owner_id="111", screenshots=True, free_text=False,
                                       ignore_unknown=True, ui_mode=mode, notify=False)
            engine._on_pc_update(message("/menu"))
            menu = bot.sent[-1][1]["reply_markup"]
            if mode == "inline":
                key = menu["inline_keyboard"][0][0]["callback_data"]
                group = callback(key)
                group["callback_query"]["message"]["chat"] = {"type": "supergroup", "id": -1}
                engine._on_pc_update(group)
                self.assertIsNone(engine._pc_screenshot)
                update = callback(key)
            elif mode == "keyboard":
                update = message(menu["keyboard"][0][0]["text"])
            else:
                update = message("trimite-mi o captură de ecran")
            engine._on_pc_update(update)
            engine._on_pc_update(update)
            engine._on_pc_update(dict(message(), update_id=10))
            jobs = [job for method, job in bot.sent if method == "sendPhoto"]
            self.assertEqual([job.owner for job in jobs], [111])
            self.assertEqual(bot.sent[-1][1]["text"], tg.t("busy", "ru"))
            engine.state["pc_control"]["settings"]["owner_id"] = "222"
            with mock.patch.object(engine, "_token", return_value=""):
                engine._apply_pc_control()
            self.assertTrue(jobs[0].cancelled.is_set())

    def test_real_sender_thread_and_qt_results_without_network(self):
        engine, _, _ = self.make(owner_id="111", screenshots=True)
        caller = mock.Mock(return_value={"message_id": 22})
        engine._notify = mock.Mock()
        bot = tg.TelegramBot(base.TOKEN, None, lambda state, result: engine._worker_result(
            "_pc_status", state, dict(result, _bot_gen=engine._bot_generation)), caller=caller)
        engine._bot = bot
        sender = threading.Thread(target=bot._send_loop, daemon=True)
        with mock.patch.object(screen, "unlocked", return_value=True), \
                mock.patch.object(screen, "capture_primary", return_value=b"JPEG"):
            sender.start()
            try:
                engine._on_pc_update(message())
                end = time.monotonic() + 3
                while engine._pc_screenshot and time.monotonic() < end:
                    self.app.processEvents()
                    time.sleep(.005)
                self.assertIsNone(engine._pc_screenshot)
                engine._notify.assert_called_once_with(tg.t("screen_sending", "ru"))
                caller.assert_called_once_with(base.TOKEN, "sendPhoto", {"chat_id": 111, "photo": b"JPEG"}, timeout=25)
            finally:
                bot.stop()
                sender.join(2)
                self.assertFalse(sender.is_alive())
