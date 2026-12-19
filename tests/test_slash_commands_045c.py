"""0.4.5c: Jarvis' own slash commands in the chat («/» opens the list; the + menu has «Slash commands»)."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class RuleTests(unittest.TestCase):
    def test_what_opens_the_list(self):
        from luxai.ui_slash import wanted
        self.assertEqual(wanted("/"), "")
        self.assertEqual(wanted("/cap"), "cap")
        self.assertIsNone(wanted("hello /cap"))
        self.assertIsNone(wanted("/timer 5"))  # a space: the user is writing a message
        self.assertIsNone(wanted(""))

    def test_matches_start_first_then_contain(self):
        from luxai.ui_slash import NAMES, matches
        self.assertEqual(matches(""), list(NAMES))
        found = matches("c")
        self.assertEqual(found[:4], ["clear", "cancel", "captions", "commands"])
        self.assertIn("mic", found)  # contains «c»
        self.assertEqual(matches("CAP"), ["captions"])
        self.assertEqual(matches("zzz"), [])

    def test_every_command_explained_in_three_languages(self):
        from luxai.ui_slash import COMMANDS, explanation, help_text
        for name, texts in COMMANDS:
            self.assertEqual(len(texts), 3, name)
            self.assertTrue(all(texts), name)
        self.assertEqual(explanation("mic", "ro"), "Pornește sau oprește microfonul")
        self.assertIn("/quit — Close Jarvis", help_text("en"))
        self.assertEqual(explanation("nothing", "en"), "")


class ControllerTests(unittest.TestCase):
    def setUp(self):
        qt_app()
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        from luxai.ui_chat_composer import ChatPromptEdit
        from luxai.ui_slash import SlashController
        self.window = QWidget()
        self.window.resize(900, 600)
        layout = QVBoxLayout(self.window)
        layout.addStretch(1)
        self.field = ChatPromptEdit()
        layout.addWidget(self.field)
        self.window.show()
        self.addCleanup(self.window.close)
        self.submitted = []
        self.field.returnPressed.connect(lambda: self.submitted.append(self.field.text()))
        self.controller = SlashController(self.field, self.field, self.window, lambda: "en")
        self.chosen = []
        self.controller.chosen.connect(self.chosen.append)

    def key(self, key):
        from PySide6.QtTest import QTest
        QTest.keyClick(self.field, key)

    def test_typing_opens_and_narrows(self):
        self.field.setText("/")
        self.assertTrue(self.controller.open)
        self.field.setText("/scr")
        self.assertEqual(self.controller.panel.current(), "screenshot")
        self.assertTrue(self.controller.panel.hint.isVisible())
        self.assertEqual(self.controller.panel.hint.text(), "Take a screenshot")
        self.field.setText("/scr now")
        self.assertFalse(self.controller.open)
        self.assertFalse(self.controller.panel.hint.isVisible())

    def test_arrows_and_enter_run_the_command_instead_of_sending(self):
        from PySide6.QtCore import Qt
        self.field.setFocus()
        self.field.setText("/")
        self.key(Qt.Key.Key_Down)
        self.key(Qt.Key.Key_Down)
        self.assertEqual(self.controller.panel.current(), "cancel")
        self.key(Qt.Key.Key_Up)
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.chosen, ["clear"])
        self.assertEqual(self.submitted, [])  # not sent to Jarvis as a message
        self.assertEqual(self.field.text(), "")
        self.assertFalse(self.controller.open)

    def test_tab_runs_and_esc_closes(self):
        from PySide6.QtCore import Qt
        self.field.setFocus()
        self.field.setText("/hel")
        self.key(Qt.Key.Key_Tab)
        self.assertEqual(self.chosen, ["help"])
        self.field.setText("/q")
        self.key(Qt.Key.Key_Escape)
        self.assertFalse(self.controller.open)
        self.assertEqual(self.field.text(), "/q")  # Esc only closes the list
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.submitted, ["/q"])  # list closed: Enter sends as usual

    def test_a_click_runs_and_the_plus_menu_opens_the_full_list(self):
        self.controller.start()
        self.assertEqual(self.field.text(), "/")
        self.assertTrue(self.controller.open)
        item = self.controller.panel.list.item(2)
        self.controller.panel.list.itemClicked.emit(item)
        self.assertEqual(self.chosen, ["cancel"])


class MainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_app()
        import main
        cls.folder = tempfile.TemporaryDirectory()
        config = Path(cls.folder.name) / "config.json"
        config.write_text(json.dumps({"microphone_enabled": False, "tts_enabled": False, "minimize_to_tray": False,
                                      "ui_language": "en"}), encoding="utf-8")
        with (mock.patch.object(main, "CONFIG", config),
              mock.patch("luxai.window_audio.voice_output_playing", threading.Event()),
              mock.patch("sounddevice.query_devices", return_value=[]),
              mock.patch.object(main.MainWindow, "_ocr_setup_worker")):
            cls.window = main.MainWindow()

    @classmethod
    def tearDownClass(cls):
        cls.window._quitting = True
        cls.window.close()
        cls.folder.cleanup()

    def test_every_listed_command_does_something(self):
        from luxai.ui_slash import NAMES
        handlers = self.window._slash_handlers()
        self.assertEqual(set(handlers), set(NAMES))
        self.assertTrue(all(callable(handler) for handler in handlers.values()))

    def test_some_commands_run(self):
        window = self.window
        with mock.patch.object(window, "append_message") as said:
            window._run_slash("help")
        self.assertIn("/screenshot", said.call_args[0][1])
        window._run_slash("settings")
        self.assertIs(window.pages.currentWidget(), window.settings_panel)
        window._run_slash("home")
        self.assertIs(window.pages.currentWidget(), window.home_page)
        with mock.patch.object(window.permission_button, "_choose") as choose:
            window._run_slash("full")
        choose.assert_called_once_with("full")  # full access still needs its confirmation card
        with mock.patch.object(window, "run_command") as run:
            window._run_slash("cancel")
        run.assert_called_once_with("cancel task")
        before = window.home_quiet.isChecked()
        with mock.patch.object(window, "save_settings"):
            window._run_slash("quiet")
            self.assertNotEqual(window.home_quiet.isChecked(), before)
            window._run_slash("quiet")
        window._run_slash("unknown")  # nothing happens

    def test_the_plus_menu_has_slash_commands(self):
        from luxai.ui_attach_menu import ITEMS
        self.assertIn("slash", [key for key, *_rest in ITEMS])
        with mock.patch.object(self.window.slash, "start") as start:
            self.window._attach_menu_chosen("slash")
        start.assert_called_once()


class OneLitRowTests(unittest.TestCase):
    """0.4.5g: only one row is lit — the mouse moves the selection instead of lighting a second row."""

    def setUp(self):
        qt_app()

    def test_the_mouse_moves_the_selection_and_the_explanation(self):
        from PySide6.QtWidgets import QWidget
        from luxai.ui_slash import SlashList
        window = QWidget()
        window.resize(700, 500)
        window.show()
        self.addCleanup(window.close)
        panel = SlashList(window)
        panel.fill(["help", "clear", "mic"], "en")
        panel.show_above(window)
        self.assertEqual(panel.current(), "help")  # Enter right after «/» runs the first one, as before
        panel.list.itemEntered.emit(panel.list.item(2))  # the mouse comes onto «/mic»
        self.assertEqual(panel.current(), "mic")
        self.assertEqual(len(panel.list.selectedItems()), 1)
        self.assertEqual(panel.hint.text(), "Turn the microphone on or off")
        self.assertTrue(panel.list.hasMouseTracking())

    def test_the_style_has_no_separate_hover_light(self):
        from luxai.styles import build_styles
        css = build_styles("dark", "#f97316")
        self.assertNotIn("SlashList::item:hover", css)
        self.assertIn("QListWidget#SlashList::item:selected", css)


if __name__ == "__main__":
    unittest.main()
