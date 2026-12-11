"""Telegram Desktop presets and verified window dispatch."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from luxai import telegram_shortcuts, windows_shortcuts
from luxai.action_catalog import validate_step
from luxai.command_registry import CommandRegistry
from luxai.default_app_commands import APP_COMMANDS
from luxai.default_telegram_commands import TELEGRAM_PRESET_GROUPS, TELEGRAM_SHORTCUTS
from luxai.desktop_actions import execute_desktop_step
from luxai.keys import vk_code
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_i18n import get_ui_language, set_ui_language
from main import MainWindow


def step(target):
    return {"action": "telegram_shortcut", "target": target}


class TelegramLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.registry = CommandRegistry(Path(root) / "commands.json")

    def test_groups_and_launcher_id(self):
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ro")
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        defaults = page.tree.topLevelItem(0)
        telegram = next(defaults.child(i) for i in range(defaults.childCount())
                        if defaults.child(i).text(0) == "Control Telegram")
        self.assertEqual([telegram.child(i).childCount() for i in range(telegram.childCount())],
                         [10, 3, 11, 5])
        self.assertEqual(set(telegram.data(0, GROUP_ROLE)["ids"]), set(TELEGRAM_PRESET_GROUPS))
        launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "telegram")
        self.assertEqual(telegram.child(0).child(0).data(0, Qt.ItemDataRole.UserRole), launcher["id"])

    def test_voice_and_chat_phrases_dispatch_saved_steps(self):
        cases = [
            ("Deschide mesajele salvate în Telegram", "saved_messages"),
            ("телеграм открой архив", "archive"),
            ("search this chat in Telegram", "find_in_chat"),
            ("subliniază textul în Telegram", "underline"),
        ]
        window = SimpleNamespace(cfg={}, command_registry=self.registry, _command_queue=[{}],
                                 _execute_registered=Mock())
        for phrase, target in cases:
            with self.subTest(phrase=phrase):
                window._execute_registered.reset_mock()
                self.assertTrue(MainWindow._route_prepare(window, {}, phrase, {}))
                saved = window._execute_registered.call_args.args[1]
                self.assertEqual(saved["steps"], [validate_step(step(target))])

    def test_shortcuts_have_known_virtual_keys_and_no_send_or_delete_binding(self):
        for target, chord in TELEGRAM_SHORTCUTS.items():
            self.assertEqual(validate_step(step(target))["target"], target)
            self.assertTrue(all(vk_code(key) for key in chord))
            self.assertTrue({"enter", "delete"}.isdisjoint(chord))
        with self.assertRaises(ValueError):
            validate_step(step("ctrl+enter"))


class TelegramInputTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(telegram_shortcuts, "external_target", return_value=(20, 200)))
        self.process = self.enterContext(patch.object(telegram_shortcuts.psutil, "Process"))
        self.process.return_value.name.return_value = "Telegram.exe"
        self.foreground = self.enterContext(patch.object(windows_shortcuts, "_foreground_hwnd", return_value=20))
        self.enterContext(patch.object(windows_shortcuts, "_valid_external_window", return_value=(200, "")))
        self.keys = self.enterContext(patch.object(windows_shortcuts, "keys"))

    def test_saved_messages_sends_the_documented_chord(self):
        execute_desktop_step(step("saved_messages"))
        self.keys.press.assert_called_once_with("ctrl", "0")

    def test_wrong_app_or_changed_focus_never_gets_the_chord(self):
        self.process.return_value.name.return_value = "chrome.exe"
        with self.assertRaises(OSError):
            execute_desktop_step(step("underline"))
        self.keys.release_modifiers.assert_not_called()

        self.process.return_value.name.return_value = "Telegram.exe"
        self.foreground.side_effect = [20, 21]
        with self.assertRaises(OSError):
            execute_desktop_step(step("underline"))
        self.keys.press.assert_not_called()

    def test_can_refocus_the_verified_window(self):
        self.foreground.side_effect = [10, 20]
        with patch.object(windows_shortcuts, "bring_to_front", return_value=True) as bring_to_front:
            execute_desktop_step(step("find_in_chat"), preferred_hwnd=20)
        bring_to_front.assert_called_once_with(20)
        self.keys.press.assert_called_once_with("ctrl", "f")


if __name__ == "__main__":
    unittest.main()
