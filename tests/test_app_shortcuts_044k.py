"""0.4.4k: «Виндовс спящий режим» from Telegram opened «settings», and «settings» started Cheat Engine's
«Reset settings» shortcut, which wiped Cheat Engine's settings.

Two causes: the phrase without a verb was not a local sleep command (it went to the AI, which chose «open
Windows Settings»), and a Start-menu shortcut matched when the app name was ANY word of its name.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from luxai import windows_apps
from luxai.task_intents import system_request


class ShortcutMatchTests(unittest.TestCase):
    def test_shortcuts_that_change_or_remove_a_program_never_match(self):
        for query, name in (("settings", "Reset settings"), ("steam", "Uninstall Steam"), ("discord", "Update Discord"),
                            ("blender", "Blender Repair"), ("chrome", "Удалить Chrome"), ("telegram", "Telegram Setup"),
                            ("game", "Reset Game Settings")):
            self.assertFalse(windows_apps._match_name(query, name), name)

    def test_the_name_must_start_or_end_the_shortcut(self):
        for query, name in (("telegram", "Telegram Desktop"), ("teams", "Microsoft Teams"), ("firefox", "Mozilla Firefox"),
                            ("cheat engine", "Cheat Engine (32-bit)"), ("notepad", "Notepad")):
            self.assertTrue(windows_apps._match_name(query, name), name)
        for query, name in (("settings", "Game settings tool"), ("steam", "My Steam Library Helper")):
            self.assertFalse(windows_apps._match_name(query, name), name)

    def test_windows_settings_never_searches_the_start_menu(self):
        with tempfile.TemporaryDirectory() as folder:
            menu = Path(folder) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Cheat Engine"
            menu.mkdir(parents=True)
            (menu / "Reset settings.lnk").write_bytes(b"x")
            (menu / "Settings.lnk").write_bytes(b"x")
            with mock.patch.dict("os.environ", {"APPDATA": folder, "PROGRAMDATA": folder}), \
                    mock.patch.object(windows_apps.sys, "platform", "win32"), \
                    mock.patch.object(windows_apps.shutil, "which", return_value=None):
                self.assertEqual([p for p in windows_apps.app_path_candidates("settings") if p.suffix == ".lnk"], [])
                self.assertEqual([p.name for p in windows_apps.app_path_candidates("cheat engine") if p.suffix == ".lnk"], [])

    def test_the_patterns_hold_no_control_characters(self):
        # audit #10 again: a shell heredoc once turned «\b» into a backspace character in this very regex
        source = Path(windows_apps.__file__).read_bytes()
        self.assertNotIn(b"\x08", source)
        self.assertTrue(windows_apps.RISKY_SHORTCUT.search("reset settings"))
        self.assertFalse(windows_apps.RISKY_SHORTCUT.search("preset studio"))


class SleepWordsTests(unittest.TestCase):
    def test_just_the_words_mean_sleep(self):
        for phrase in ("Виндовс спящий режим", "спящий режим", "компьютер в спящий режим", "спящий режим пк",
                       "sleep mode", "windows sleep", "calculatorul în repaus", "Поставь виндовс в спящий режим"):
            self.assertEqual(system_request(phrase), {"action": "sleep"}, phrase)

    def test_questions_and_settings_are_not_sleep(self):
        for phrase in ("что такое спящий режим виндовс", "настрой спящий режим", "открой настройки спящего режима",
                       "как работает sleep mode", "repaus"):
            self.assertIsNone(system_request(phrase), phrase)


if __name__ == "__main__":
    unittest.main()
