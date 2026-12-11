"""Chrome command folders, exact routing, and verified keyboard input."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from luxai import chrome_shortcuts
from luxai.action_catalog import validate_step
from luxai.command_registry import CommandRegistry
from luxai.default_app_commands import APP_COMMANDS
from luxai.default_chrome_commands import CHROME_COMMANDS, CHROME_PRESET_GROUPS, CHROME_SHORTCUTS
from luxai.desktop_actions import execute_desktop_step
from luxai.keys import vk_code
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_i18n import get_ui_language, set_ui_language
from main import MainWindow


def step(target):
    return {"action": "chrome_shortcut", "target": target}


class ChromeLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.registry = CommandRegistry(Path(root) / "commands.json")

    def test_library_tracks_the_existing_launcher_and_all_four_folders(self):
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ro")
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        group = page.tree.topLevelItem(0).child(3)
        self.assertEqual(group.text(0), "Control Google Chrome")
        self.assertEqual(group.childCount(), 4)
        self.assertEqual([group.child(i).childCount() for i in range(4)], [11, 9, 17, 15])
        self.assertEqual(set(group.data(0, GROUP_ROLE)["ids"]), set(CHROME_PRESET_GROUPS))
        launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "chrome")
        self.assertEqual(group.child(0).child(0).data(0, Qt.ItemDataRole.UserRole), launcher["id"])
        self.assertEqual(self.registry.match("хром")["id"], launcher["id"])
        page.search.setText("căutare")
        self.assertTrue(group.isExpanded())

    def test_presets_validate_their_fixed_keys_and_reject_custom_chords(self):
        targets = {entry["target"] for entry in CHROME_COMMANDS}
        self.assertEqual(targets, set(CHROME_SHORTCUTS))
        self.assertEqual(len(targets), 51)
        for target, chords in CHROME_SHORTCUTS.items():
            self.assertEqual(validate_step(step(target))["target"], target)
            for chord in chords:
                self.assertTrue(all(vk_code(key) for key in chord))
        with self.assertRaises(ValueError):
            validate_step(step("ctrl+shift+w"))

    def test_languages_route_through_the_saved_command_before_generic_actions(self):
        cases = [
            ("хром новая вкладка", "new_tab"),
            ("гугл хром верни вкладку", "restore_tab"),
            ("Chrome new tab", "new_tab"),
            ("find an open tab in Chrome", "search_tabs"),
            ("copiază linkul paginii în Chrome", "copy_address"),
            ("deschide istoricul în Chrome", "history"),
        ]
        window = SimpleNamespace(cfg={}, command_registry=self.registry, _command_queue=[{}],
                                 _execute_registered=Mock())
        for phrase, target in cases:
            with self.subTest(phrase=phrase):
                window._execute_registered.reset_mock()
                self.assertTrue(MainWindow._route_prepare(window, {}, phrase, {}))
                self.assertEqual(window._execute_registered.call_args.args[1]["steps"], [validate_step(step(target))])

    def test_disabling_one_chrome_command_does_not_disable_the_folder(self):
        entry = self.registry.match("chrome new tab")
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        group = page.tree.topLevelItem(0).child(3)
        page._item_clicked(group.child(0).child(1), 4)
        self.assertTrue(self.registry.disabled_match("chrome new tab"))
        self.assertFalse(self.registry.disabled_match("chrome close the tab"))
        group = page.tree.topLevelItem(0).child(3)
        self.assertIn(entry["id"], group.data(0, GROUP_ROLE)["ids"])
        self.assertEqual(page.tree.itemWidget(group, 4).property("jarvisIconRole"), "warning")


class ChromeInputTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(chrome_shortcuts, "external_target", return_value=(10, 100)))
        process = self.enterContext(patch.object(chrome_shortcuts.psutil, "Process"))
        process.return_value.name.return_value = "chrome.exe"
        self.process = process
        self.foreground = self.enterContext(patch.object(chrome_shortcuts, "_foreground_hwnd", return_value=10))
        self.enterContext(patch.object(chrome_shortcuts, "_valid_external_window", return_value=(100, "")))
        self.keys = self.enterContext(patch.object(chrome_shortcuts, "keys"))

    def test_executor_targets_chrome_and_only_opens_the_clear_data_dialog(self):
        execute_desktop_step(step("clear_dialog"))
        self.keys.press.assert_called_once_with("ctrl", "shift", "delete")

    def test_rejects_other_browsers_before_touching_the_keyboard(self):
        self.process.return_value.name.return_value = "msedge.exe"
        with self.assertRaises(OSError):
            execute_desktop_step(step("new_tab"))
        self.keys.release_modifiers.assert_not_called()
        self.keys.press.assert_not_called()

    def test_copy_address_rechecks_the_window_before_every_chord(self):
        self.foreground.side_effect = [10, 10, 20]
        with self.assertRaises(OSError):
            execute_desktop_step(step("copy_address"))
        self.keys.press.assert_called_once_with("ctrl", "l")

        self.keys.press.reset_mock()
        self.foreground.side_effect = None
        execute_desktop_step(step("copy_address"))
        self.assertEqual(self.keys.press.call_args_list, [call("ctrl", "l"), call("ctrl", "c"), call("esc")])

    def test_close_window_requires_approval_for_that_window(self):
        for permission in (None, (11, 100), (10, 101)):
            with self.subTest(permission=permission), self.assertRaises(OSError):
                execute_desktop_step(step("close_window"), approved_window=permission)
        self.keys.press.assert_not_called()
        execute_desktop_step(step("close_window"), approved_window=(10, 100))
        self.keys.press.assert_called_once_with("ctrl", "shift", "w")

    def test_declining_chrome_close_stops_before_dispatch(self):
        window = SimpleNamespace(_last_external_hwnd=10, confirm_action=Mock(return_value=False),
                                 _finish_visual_macro=Mock())
        with patch("main.threading.Thread") as worker:
            MainWindow._run_windows_shortcut(window, step("close_window"), {"index": 0, "messages": []})
        window.confirm_action.assert_called_once()
        window._finish_visual_macro.assert_called_once()
        worker.assert_not_called()


if __name__ == "__main__":
    unittest.main()
