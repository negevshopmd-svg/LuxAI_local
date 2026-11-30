"""0.4.4g PC Control: the owner can write to the bot in their own words («звук 10%», «создай файл…»).

Before, text that was not a saved command got «Command not found». Now it goes to Jarvis as if typed in its
chat; the answer comes back to Telegram. Strangers still get nothing, ⚠ steps still ask on the PC.
"""
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from luxai import extensions_catalog as catalog
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pc_control_041b as base  # noqa: E402  (a module, so its test classes are not run twice)


class _TextHost(base._Host):
    def __init__(self):
        super().__init__()
        self.texts = []

    def run_remote_text(self, text, origin=None):
        self.texts.append((text, origin))
        return True


class BotFreeTextTests(unittest.TestCase):
    setUpClass = base.RuntimeTests.setUpClass
    make = base.RuntimeTests.make
    texts = base.RuntimeTests.texts

    def make_text(self, **settings):
        engine, host, bot = self.make(**settings)
        text_host = _TextHost()
        engine.host = text_host
        return engine, text_host, bot

    def test_free_text_goes_to_jarvis_and_says_so(self):
        engine, host, bot = self.make_text(owner_id="111")
        engine._on_pc_update(base.message("звук 10%"))
        self.assertEqual(host.texts[0][0], "звук 10%")
        origin = host.texts[0][1]
        self.assertEqual((origin["telegram_chat"], origin["confirmed"], origin["title"]), (111, False, "звук 10%"))
        self.assertIn("звук 10%", self.texts(bot)[-1])
        self.assertNotIn("не найдена", " ".join(self.texts(bot)))
        self.assertEqual(host.runs, [])

    def test_saved_commands_still_win(self):
        engine, host, bot = self.make_text(owner_id="111")
        engine._on_pc_update(base.message("выключи звук"))
        self.assertEqual(host.runs[-1][0], "u2")
        self.assertEqual(host.texts, [])

    def test_strangers_cannot_talk_to_jarvis(self):
        engine, host, bot = self.make_text(owner_id="111")
        engine._on_pc_update(base.message("создай файл test.txt", sender=999))
        self.assertEqual((host.texts, self.texts(bot)), ([], []))
        engine, host, bot = self.make_text()  # no owner yet: only the ID is told
        engine._on_pc_update(base.message("создай файл test.txt", sender=999))
        self.assertEqual(host.texts, [])

    def test_the_setting_turns_it_off(self):
        engine, host, bot = self.make_text(owner_id="111", free_text=False)
        engine._on_pc_update(base.message("звук 10%"))
        self.assertEqual(host.texts, [])
        self.assertIn("не найдена", self.texts(bot)[-1])

    def test_long_text_is_cut_and_the_title_is_short(self):
        engine, host, bot = self.make_text(owner_id="111")
        engine._on_pc_update(base.message("а" * 3000))
        self.assertEqual(len(host.texts[0][0]), 1000)
        self.assertLessEqual(len(host.texts[0][1]["title"]), 60)

    def test_setting_is_in_the_catalog_and_on_by_default(self):
        state = catalog.normalize_state({"pc_control": {"enabled": True, "settings": {}}})
        self.assertTrue(state["pc_control"]["settings"]["free_text"])


class MainWindowFreeTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def fake(self):
        fake = mock.Mock()
        fake._closed = False
        fake._command_queue = []
        fake._remote_text_replies = None
        fake.extensions_runtime = mock.Mock()
        return fake

    def test_queued_groups_carry_the_origin(self):
        import main
        fake = self.fake()
        old = {"parts": ["старое"], "answers": [], "routes": []}
        fake._command_queue.append(old)
        fake.run_command.side_effect = lambda text: fake._command_queue.append(
            {"parts": [text], "answers": [], "routes": [], "original_text": text})
        origin = {"telegram_chat": 1, "title": "создай файл", "confirmed": False}
        self.assertTrue(main.MainWindow.run_remote_text(fake, "создай файл", origin=origin))
        self.assertNotIn("origin", old)
        self.assertEqual(fake._command_queue[1]["origin"], origin)
        self.assertNotIn("remote_confirmed", fake._command_queue[1])  # ⚠ steps still ask on the PC
        fake.extensions_runtime.remote_command_finished.assert_not_called()  # reported when the group ends

    def test_an_immediate_answer_goes_back(self):
        import main
        fake = self.fake()

        def answer(text):
            fake._remote_text_replies.append("Таймер на 5 минут.")
        fake.run_command.side_effect = answer
        main.MainWindow.run_remote_text(fake, "таймер на 5 минут", origin={"telegram_chat": 1, "title": "t"})
        args, kwargs = fake.extensions_runtime.remote_command_finished.call_args
        self.assertEqual(args[1], "Таймер на 5 минут.")
        self.assertTrue(kwargs["ok"])
        self.assertIsNone(fake._remote_text_replies)

    def test_full_queue_or_empty_text_is_refused(self):
        import main
        fake = self.fake()
        self.assertFalse(main.MainWindow.run_remote_text(fake, "  ", origin={}))
        fake._command_queue = [{}] * 8
        self.assertFalse(main.MainWindow.run_remote_text(fake, "звук 10%", origin={}))
        fake.run_command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
