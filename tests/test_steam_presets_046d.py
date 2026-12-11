"""Steam navigation presets, migrated library rows and local game lookup."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from luxai.action_catalog import validate_step
from luxai.command_registry import CommandRegistry
from luxai.default_app_commands import APP_COMMANDS
from luxai.default_steam_commands import STEAM_PRESET_GROUPS
from luxai.desktop_actions import execute_desktop_step
from luxai.game_detect import SteamIndex
from luxai.steam_games import installed_steam_game, local_game_request, steam_launch_title
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_i18n import get_ui_language, set_ui_language
from main import MainWindow


class SteamLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.registry = CommandRegistry(Path(folder) / "commands.json")
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ru")

    def test_steam_group_replaces_the_two_old_default_folders(self):
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        root = page.tree.topLevelItem(0)
        groups = {root.child(i).text(0): root.child(i) for i in range(root.childCount())}
        self.assertNotIn("Игры Steam", groups)
        self.assertNotIn("Другие приложения", groups)
        steam = groups["Управление Steam"]
        self.assertEqual([steam.child(i).childCount() for i in range(steam.childCount())], [3, 3, 4])
        self.assertEqual(set(steam.data(0, GROUP_ROLE)["ids"]), set(STEAM_PRESET_GROUPS))
        launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "steam")
        self.assertEqual(steam.child(2).child(0).data(0, Qt.ItemDataRole.UserRole), launcher["id"])
        self.assertEqual(self.registry.match("open firefox")["target"], "firefox")
        self.assertEqual(self.registry.match("open edge")["target"], "edge")

    def test_user_edit_to_an_old_game_preset_stays_visible(self):
        previous = self.registry.match("открой доту")
        self.registry.save_command(dict(previous, title="My custom Dota launcher"))
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        self.assertEqual(page.tree.topLevelItem(1).child(0).text(0), "My custom Dota launcher")
        self.assertEqual(self.registry.match("открой доту")["id"], previous["id"])

    def test_steam_navigation_routes_before_generic_open_app(self):
        request = "deschide descărcările steam"
        window = SimpleNamespace(cfg={}, command_registry=self.registry, _command_queue=[{}],
                                 _execute_registered=Mock())
        self.assertTrue(MainWindow._route_prepare(window, {}, request, {}))
        self.assertEqual(window._execute_registered.call_args.args[1]["steps"],
                         [validate_step({"action": "steam_page", "target": "downloads"})])
        with patch("luxai.steam_games._open_steam_uri", return_value=True) as launch:
            execute_desktop_step({"action": "steam_page", "target": "downloads"})
            launch.assert_called_once_with("steam://open/downloads")
            with self.assertRaises(ValueError):
                execute_desktop_step({"action": "steam_page", "target": "steam://rungameid/99"})
            self.assertEqual(launch.call_count, 1)


class SteamTitleTests(unittest.TestCase):
    def test_exact_launch_title_in_each_language_without_game_presets(self):
        for request in ('Deschide "Portal: Reloaded"', "Open Portal: Reloaded", "Открой Portal: Reloaded в Steam"):
            self.assertEqual(steam_launch_title(request), "portal: reloaded")
        self.assertEqual(steam_launch_title("Open The Long Dark"), "the long dark")
        self.assertEqual(steam_launch_title("Open Game Dev Tycoon"), "game dev tycoon")
        for request in ("cum să deschid Portal", "nu deschide Portal", "deschide Portal și apoi închide Steam"):
            self.assertIsNone(steam_launch_title(request))
        self.assertEqual(local_game_request("deschide Dota 2"), {"action": "launch_game", "target": "dota2"})

    def test_exact_match_in_a_secondary_library_and_duplicate_names(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        main, secondary = root / "Main", root / "Games"
        for folder in (main, secondary):
            (folder / "steamapps").mkdir(parents=True)
        path = str(secondary).replace("\\", "\\\\")
        (main / "steamapps" / "libraryfolders.vdf").write_text(f'"path" "{path}"', encoding="utf-8")
        (secondary / "steamapps" / "appmanifest_1234.acf").write_text(
            '"appid" "1234" "name" "Portal: Reloaded" "installdir" "PortalReloaded"', encoding="utf-8")
        (secondary / "steamapps" / "appmanifest_bad.acf").write_text(
            '"appid" "bad" "name" "Portal: Reloaded" "installdir" "Broken"', encoding="utf-8")
        index = SteamIndex(str(main))
        self.assertEqual(installed_steam_game("Portal: Reloaded", index=index), (1234, "Portal: Reloaded"))
        self.assertIsNone(installed_steam_game("Portal", index=index))
        self.assertIsNone(installed_steam_game("steam://rungameid/1234", index=index))
        (main / "steamapps" / "appmanifest_1235.acf").write_text(
            '"appid" "1235" "name" "Portal Reloaded" "installdir" "Portal Reloaded"', encoding="utf-8")
        self.assertIsNone(installed_steam_game("Portal: Reloaded", index=SteamIndex(str(main))))

    def test_worker_returns_verified_id_before_cloud_planning_and_ignores_stale_reply(self):
        request = 'Deschide "Portal: Reloaded"'
        token = "task"
        runtime = SimpleNamespace(direct_app=None, cancel_event=Event())
        window = SimpleNamespace(_closed=False, _processing=True, _active_text=request, _adaptive_token=token,
                                 _adaptive_runtime=runtime, steam_game_ready=Mock(), _task_memory=Mock(),
                                 _start_native_plan=Mock())
        plan = {"action": "steam_verified", "target": "Portal: Reloaded", "appid": 1234}
        with patch("luxai.steam_games.installed_steam_game", return_value=(1234, "Portal: Reloaded")):
            MainWindow._adaptive_task_worker(window, token, request, runtime, None, None, "")
        window._task_memory.assert_not_called()
        window.steam_game_ready.emit.assert_called_once_with(token, request, plan)
        MainWindow._on_steam_game_ready(window, "old-token", request, plan)
        window._start_native_plan.assert_not_called()
        MainWindow._on_steam_game_ready(window, token, request, plan)
        window._start_native_plan.assert_called_once_with(request, plan)


if __name__ == "__main__":
    unittest.main()
