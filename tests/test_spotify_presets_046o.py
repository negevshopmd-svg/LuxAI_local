"""Spotify library, routing and per-app controls without changing the user's playback."""
import os
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QComboBox

from luxai import app_icons, spotify_controls as controls, windows_shortcuts
from luxai.action_catalog import describe_step, validate_step
from luxai.command_registry import CommandRegistry, checked_command, normalize_phrase
from luxai.default_spotify_commands import (
    SPOTIFY_COMMANDS, SPOTIFY_FOLDERS, SPOTIFY_LABELS, SPOTIFY_PRESET_GROUPS, SPOTIFY_SHORTCUTS,
)
from luxai.desktop_actions import execute_desktop_step
from luxai.keys import vk_code
from luxai.ui_action_picker import ActionOptionsDialog
from luxai.ui_action_rows import StepRow, default_target
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_i18n import get_ui_language, set_ui_language, tr
from main import MainWindow


def step(target):
    return {"action": "spotify_control", "target": target}


class SpotifyLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.registry = CommandRegistry(root / "commands.json")
        self.addCleanup(set_ui_language, get_ui_language())

    @unittest.skipUnless(sys.platform == "win32", "Windows application discovery")
    def test_standalone_client_in_roaming_appdata(self):
        from luxai.windows_apps import app_path_candidates

        directory = self.registry.path.parent
        with patch.dict(os.environ, APPDATA=str(directory)):
            self.assertIn(directory / "Spotify" / "Spotify.exe", app_path_candidates("спотифи"))

    def test_reference_folders_launcher_and_extra_controls(self):
        set_ui_language("ru")
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        defaults = page.tree.topLevelItem(0)
        group = next(defaults.child(i) for i in range(defaults.childCount())
                     if defaults.child(i).text(0) == "Управление Spotify")
        self.assertEqual(set(group.data(0, GROUP_ROLE)["ids"]), set(SPOTIFY_PRESET_GROUPS))
        self.assertEqual([group.child(i).childCount() for i in range(group.childCount())], [11, 9, 12])
        names = [[group.child(i).child(j).text(0) for j in range(group.child(i).childCount())]
                 for i in range(2)]
        self.assertEqual(names[0], ["Открыть Spotify", "Пауза", "Продолжи", "Следующий трек",
                                    "Предыдущий трек", "Громче", "Тише", "Без звука",
                                    "Перемешать", "Повтор", "Лайк"])
        self.assertEqual(names[1], ["Поиск", "Главная", "Моя медиатека", "Любимые треки", "Очередь",
                                    "Сейчас играет", "Подборки для меня", "Новинки", "Настройки"])

    def test_bundled_mark_stays_green_on_selection_without_an_installation(self):
        with patch.object(app_icons, "_program_pixmap", side_effect=AssertionError), patch.object(app_icons, "_icons", {}):
            icon = app_icons.tile_icon("spotify")
        normal = icon.pixmap(26, 26).toImage()
        self.assertEqual(normal, icon.pixmap(26, 26, QIcon.Mode.Selected).toImage())
        self.assertGreater(normal.pixelColor(13, 7).green(), 145)
        self.assertLess(normal.pixelColor(13, 1).green(), 145)

    def test_all_actions_round_trip_in_both_editors_and_registry(self):
        set_ui_language("ro")
        self.assertEqual(default_target("spotify_control"), "pause")
        row = StepRow(0, step("queue"))
        dialog = ActionOptionsDialog("spotify_control", step("queue"))
        self.addCleanup(row.close)
        self.addCleanup(dialog.close)
        for combo in (row.findChild(QComboBox), dialog.target):
            self.assertEqual(combo.currentData(), "queue")
            self.assertEqual(combo.currentText(), "Coada de redare")
            self.assertEqual({combo.itemData(i) for i in range(combo.count())}, set(SPOTIFY_LABELS))
        for item in SPOTIFY_COMMANDS:
            target = item["target"]
            saved = checked_command(dict(item, steps=[]), builtin=True)
            self.assertEqual(saved["steps"], [validate_step(step(target))])
            self.assertEqual(describe_step(step(target)), item["title"])
        for language in ("en", "ro"):
            for text in (*SPOTIFY_FOLDERS, *SPOTIFY_LABELS.values(), "Открыть Spotify", "Команда Spotify"):
                self.assertNotEqual(tr(text, language), text)
        for target in ("", "alt+f4", "close", [], None):
            with self.assertRaises(ValueError):
                validate_step(step(target))

    def test_aliases_are_unambiguous_and_respect_disabled_entries(self):
        ownership = defaultdict(set)
        for entry in self.registry.entries():
            for phrase in entry["phrases"]:
                ownership[normalize_phrase(phrase)].add(entry["id"])
        for phrase, ids in ownership.items():
            if ids.intersection(SPOTIFY_PRESET_GROUPS):
                self.assertEqual(len(ids), 1, phrase)
        for phrase in ("спотифай", "спотифи", "открой spotify", "open spotify", "deschide spotify"):
            self.assertEqual(self.registry.match(phrase)["id"], "built_open_app_spotify")
        self.registry.set_enabled("built_open_app_spotify", False)
        self.assertTrue(self.registry.disabled_match("открой спотифай"))
        self.assertIsNotNone(self.registry.match("спотифай поиск"))
        self.registry.set_group_enabled(list(SPOTIFY_PRESET_GROUPS), False)
        self.assertTrue(self.registry.disabled_match("лайк спотифай"))
        self.assertIsNone(self.registry.match("Spotify queue"))

    def test_voice_or_chat_reaches_spotify_before_global_media_shortcuts(self):
        window = SimpleNamespace(cfg={}, command_registry=self.registry, _command_queue=[{}],
                                 _execute_registered=Mock())
        for phrase, target in (("спотифай поставь на паузу", "pause"), ("спотифи продолжи", "play"),
                               ("тише спотифай", "quieter"), ("спотифай выключи звук", "mute"),
                               ("Spotify volume up", "louder"), ("поставь лайк", "like"),
                               ("включи повтор", "repeat"), ("покажи что играет", "now_playing"),
                               ("Spotify mai încet", "quieter"), ("piesa următoare în Spotify", "next"),
                               ("спотифай начни трек сначала", "restart"), ("Spotify playlists", "playlists")):
            with self.subTest(phrase=phrase):
                window._execute_registered.reset_mock()
                self.assertTrue(MainWindow._route_prepare(window, {}, phrase, {}))
                saved = window._execute_registered.call_args.args[1]
                self.assertEqual(saved["steps"], [validate_step(step(target))])


class SpotifyControlTests(unittest.TestCase):
    def setUp(self):
        self.keys = self.enterContext(patch.object(windows_shortcuts, "keys"))

    def test_shortcuts_refocus_only_spotify(self):
        with patch.object(controls, "program_windows", return_value=[1, 2]), \
                patch.object(controls, "window_pid", side_effect=lambda hwnd: hwnd * 10), \
                patch.object(controls, "process_path", side_effect=lambda pid: {10: "chrome.exe", 20: r"C:\Spotify.exe"}[pid]), \
                patch.object(controls, "_valid_external_window", return_value=(20, "Artist")), \
                patch.object(windows_shortcuts, "_valid_external_window", return_value=(20, "Artist")), \
                patch.object(windows_shortcuts, "_foreground_hwnd", side_effect=[1, 2, 2, 1]), \
                patch.object(windows_shortcuts, "bring_to_front", return_value=True) as focus:
            execute_desktop_step(step("queue"), preferred_hwnd=1)
            focus.assert_called_once_with(2)
            self.keys.press.assert_called_once_with("alt", "shift", "q")
            with self.assertRaises(OSError):
                execute_desktop_step(step("like"))
            self.assertEqual(self.keys.press.call_count, 1)
        for chord in SPOTIFY_SHORTCUTS.values():
            self.assertTrue(all(vk_code(key) for key in chord))

    def test_worker_translates_failure_without_sending_input(self):
        ctx = {"text": "Spotify queue"}
        window = SimpleNamespace(cfg={"language": "en"}, _closed=False, _macro_context=ctx, macro_step_ready=Mock())
        with patch.object(controls, "program_windows", return_value=[]):
            MainWindow._macro_worker(window, step("queue"), 1, context=ctx, windows_target=(0, None))
        index, ok, output, returned = window.macro_step_ready.emit.call_args.args
        self.assertFalse(ok)
        self.assertEqual(index, 1)
        self.assertIs(returned, ctx)
        self.assertEqual(output, "Open the Spotify Desktop window and try again.")
        self.keys.press.assert_not_called()

    def test_browser_or_no_window_does_not_get_shortcuts(self):
        with patch.object(controls, "program_windows", return_value=[1]), \
                patch.object(controls, "window_pid", return_value=10), \
                patch.object(controls, "process_path", return_value=r"C:\OtherSpotify.exe"):
            with self.assertRaises(OSError):
                execute_desktop_step(step("shuffle"))
        self.keys.release_modifiers.assert_not_called()
        self.keys.press.assert_not_called()

    def test_app_volume_is_relative_clamped_and_mute_is_not_a_toggle(self):
        browser, spotify = Mock(), Mock()
        browser.Process.name.return_value = "chrome.exe"
        spotify.Process.name.return_value = "SPOTIFY.EXE"
        volume = spotify.SimpleAudioVolume
        volume.GetMasterVolume.side_effect = [0.98, 0.03, 0.4]
        for target, level in (("louder", 1), ("quieter", 0), ("louder", 0.5)):
            controls._set_volume([browser, spotify], target)
            volume.SetMasterVolume.assert_called_with(level, None)
        for target, state in (("mute", 1), ("mute", 1), ("unmute", 0)):
            controls._set_volume([browser, spotify], target)
            volume.SetMute.assert_called_with(state, None)
        with self.assertRaises(OSError):
            controls._set_volume([browser], "quieter")
        self.assertEqual(browser.SimpleAudioVolume.mock_calls, [])

    @unittest.skipUnless(sys.platform == "win32", "Windows media sessions")
    def test_transport_uses_only_spotify_even_when_another_player_is_current(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

        browser = Mock(source_app_user_model_id="Chrome.Spotify")
        spotify = Mock(source_app_user_model_id="SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")
        manager = Mock()
        manager.get_sessions.return_value = [browser, spotify]
        for command in ("pause", "play", "skip_next", "skip_previous", "change_playback_position"):
            setattr(spotify, "try_" + command + "_async", AsyncMock(return_value=True))
        with patch("winrt.windows.media.control.GlobalSystemMediaTransportControlsSessionManager",
                   request_async=AsyncMock(return_value=manager), spec=Manager):
            spotify.get_playback_info.return_value.playback_status = 4
            execute_desktop_step(step("play"))
            spotify.try_play_async.assert_not_awaited()
            execute_desktop_step(step("pause"))
            spotify.get_playback_info.return_value.playback_status = 5
            execute_desktop_step(step("pause"))
            spotify.try_pause_async.assert_awaited_once()
            execute_desktop_step(step("play"))
            spotify.try_play_async.assert_awaited_once()
            for target in ("next", "previous", "restart"):
                execute_desktop_step(step(target))
            spotify.try_skip_next_async.assert_awaited_once()
            spotify.try_skip_previous_async.assert_awaited_once()
            spotify.try_change_playback_position_async.assert_awaited_once_with(0)
            spotify.try_skip_next_async.return_value = False
            with self.assertRaises(OSError):
                execute_desktop_step(step("next"))
            manager.get_sessions.return_value = [browser]
            with self.assertRaises(OSError):
                execute_desktop_step(step("play"))
        manager.get_current_session.assert_not_called()
        self.assertEqual(browser.mock_calls, [])
        self.keys.press.assert_not_called()


if __name__ == "__main__":
    unittest.main()
