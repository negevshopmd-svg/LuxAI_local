"""The Windows library needed all 47 reference presets, in six functional groups."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from luxai import windows_shortcuts as shortcuts
from luxai.action_catalog import validate_step
from luxai.command_registry import CommandRegistry, checked_command
from luxai.default_commands import WINDOWS_PRESET_GROUPS
from luxai.default_windows_commands import WINDOWS_PRESETS, WINDOWS_SHORTCUT_LABELS
from luxai.ui_i18n import get_ui_language, set_ui_language, tr


class WindowsCatalogTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.registry = CommandRegistry(Path(directory) / "commands.json")

    def test_every_reference_preset_is_present_localized_and_matches(self):
        ids = [entry["id"] for entry in self.registry.entries()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(WINDOWS_PRESET_GROUPS), 47)
        self.assertEqual(set(WINDOWS_SHORTCUT_LABELS), shortcuts.SUPPORTED)
        for entry in self.registry.entries():
            if entry["id"] not in WINDOWS_PRESET_GROUPS:
                continue
            with self.subTest(title=entry["title"]):
                self.assertNotEqual(tr(entry["title"], "en"), entry["title"])
                self.assertNotEqual(tr(entry["title"], "ro"), entry["title"])
                for phrase in entry["phrases"]:
                    self.assertEqual(self.registry.match(phrase)["id"], entry["id"])

    def test_existing_explorer_id_and_disabled_preferences_keep_working(self):
        identifier = "built_open_app_explorer_windows"
        self.registry.set_enabled(identifier, False)
        self.registry.reload()
        explorer = next(entry for entry in self.registry.entries() if entry["id"] == identifier)
        self.assertFalse(explorer["enabled"])
        self.assertIsNone(self.registry.match("deschide Explorer"))

    def test_invalid_targets_are_rejected_in_steps_and_top_level_import(self):
        for target in ("ctrl+alt+del", "powershell", [], "unknown"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                validate_step({"action": "windows_shortcut", "target": target})
        record = {"id": "bad", "title": "Invalid", "phrases": ["bad"],
                  "action": "windows_shortcut", "target": "arbitrary keys"}
        with self.assertRaises(ValueError):
            checked_command(record)
        approved = checked_command(dict(record, target="paste"))
        self.assertEqual(approved["steps"], [{"action": "windows_shortcut", "target": "paste", "location": "desktop"}])

    def test_exact_preset_uses_registry_before_generic_planning(self):
        from main import MainWindow
        window = SimpleNamespace(cfg={}, command_registry=self.registry, _command_queue=[{}],
                                 _execute_registered=Mock())
        self.assertTrue(MainWindow._route_prepare(window, {}, "mută fereastra în stânga", {}))
        self.assertEqual(window._execute_registered.call_args.args[1]["steps"][0]["target"], "snap_left")
        self.assertFalse(MainWindow._route_prepare(window, {}, "nu muta fereastra în stânga", {}))

    def test_windows_library_has_six_folders_and_keeps_existing_tools(self):
        from PySide6.QtWidgets import QApplication
        from luxai.ui_commands import CommandsPage, GROUP_ROLE
        app = QApplication.instance() or QApplication([])
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ro")
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        windows = page.tree.topLevelItem(0).child(0)
        self.assertEqual(windows.text(0), "Control Windows")
        folders = [windows.child(index) for index in range(windows.childCount())]
        self.assertEqual([folder.childCount() for folder in folders], [11, 10, 5, 10, 7, 4, 6])
        self.assertEqual([folder.text(0) for folder in folders[:6]],
                         [tr(group, "ro") for group, _ in WINDOWS_PRESETS])
        self.assertEqual(len(windows.data(0, GROUP_ROLE)["ids"]), 53)
        page.search.setText("clipboard Windows")
        self.assertTrue(folders[3].isExpanded())
        self.assertFalse(folders[3].isHidden())
        app.processEvents()


class WindowsExecutionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(shortcuts.sys, "platform", "win32"))
        self.press = self.enterContext(patch.object(shortcuts.keys, "press"))
        self.enterContext(patch.object(shortcuts.keys, "release_modifiers"))
        self.validate = self.enterContext(patch.object(shortcuts, "_valid_external_window",
                                                      return_value=(41, "Editor")))

    def test_paste_refocuses_a_verified_external_window_from_jarvis(self):
        with patch.object(shortcuts, "_foreground_hwnd", side_effect=(1, 1, 2)), \
                patch.object(shortcuts, "is_own_window", return_value=True), \
                patch.object(shortcuts, "bring_to_front", return_value=True) as focus:
            shortcuts.perform("paste", preferred_hwnd=2)
        focus.assert_called_once_with(2)
        self.press.assert_called_once_with("ctrl", "v")

    def test_paste_is_refused_if_the_foreground_changes_before_input(self):
        with patch.object(shortcuts, "_foreground_hwnd", side_effect=(2, 2, 3)), \
                patch.object(shortcuts, "is_own_window", return_value=False), \
                self.assertRaises(OSError):
            shortcuts.perform("paste", preferred_hwnd=2)
        self.press.assert_not_called()

    def test_close_only_posts_to_the_confirmed_window(self):
        with patch.object(shortcuts, "external_target", return_value=(8, 41)), \
                patch.object(shortcuts, "get_user32") as native:
            with self.assertRaises(OSError):
                shortcuts.perform("close", approved_window=(8, 42))
            native.assert_not_called()
            shortcuts.perform("close", approved_window=(8, 41))
            native.return_value.PostMessageW.assert_called_once_with(8, 0x0010, 0, 0)
        self.press.assert_not_called()

    def test_close_declined_in_jarvis_never_starts_a_worker(self):
        from main import MainWindow
        window = SimpleNamespace(_last_external_hwnd=8, confirm_action=Mock(return_value=False),
                                 _finish_visual_macro=Mock())
        context = {"index": 1, "messages": []}
        with patch.object(shortcuts, "external_target", return_value=(8, 41)), \
                patch("main.threading.Thread") as worker:
            MainWindow._run_windows_shortcut(window, {"target": "close"}, context)
        self.assertIn("⚠", window.confirm_action.call_args.args[0])
        window._finish_visual_macro.assert_called_once()
        worker.assert_not_called()

    def test_windows_10_notifications_and_widgets_use_platform_capabilities(self):
        with patch.object(shortcuts.sys, "getwindowsversion", create=True,
                          return_value=SimpleNamespace(build=19045)):
            shortcuts.perform("notifications")
            self.press.assert_called_once_with("win", "a")
            with self.assertRaisesRegex(OSError, "Windows 11"):
                shortcuts.perform("widgets")
        self.press.reset_mock()
        with patch.object(shortcuts.sys, "getwindowsversion", create=True,
                          return_value=SimpleNamespace(build=22631)):
            shortcuts.perform("notifications")
            shortcuts.perform("widgets")
        self.assertEqual([call.args for call in self.press.call_args_list],
                         [("win", "n"), ("win", "w")])

    def test_mute_sets_the_requested_state(self):
        start, finish = Mock(), Mock()
        com = SimpleNamespace(CoInitialize=start, CoUninitialize=finish)
        with patch("luxai.windows_volume._endpoint_volume") as endpoint, \
                patch.dict("sys.modules", {"comtypes": com}):
            endpoint.return_value.GetMute.return_value = True
            shortcuts.perform("mute")
            start.assert_called_once()
            endpoint.return_value.SetMute.assert_called_once_with(1, None)
            finish.assert_called_once()
        self.press.assert_not_called()


if __name__ == "__main__":
    unittest.main()
