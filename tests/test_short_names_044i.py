"""0.4.4i: «Включи микро в дс» → «Не нашёл программу «микро в дс»». Short names now mean the app / device."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from luxai.short_names import expand_short_names


class ExpandTests(unittest.TestCase):
    def test_reported_phrase_and_friends(self):
        cases = {
            "Включи микро в дс": "Включи микрофон в дискорде",
            "выключи мик в ДС": "выключи микрофон в дискорде",
            "открой тг": "открой телеграм",
            "напиши в тг маме": "напиши в телеграме маме",
            "открой дс": "открой дискорд",
            "включи музыку на ют": "включи музыку на ютубе",
            "open ds": "open discord",
            "mute my mic in ds": "mute my microphone in discord",
            "deschide tg": "deschide telegram",
            "pornește microfonul în ds": "pornește microfonul în discord",
        }
        for given, expected in cases.items():
            self.assertEqual(expand_short_names(given), expected, given)

    def test_parts_of_other_words_and_normal_text_stay(self):
        for text in ("купи дсп", "тгк канал", "микроволновка", "открой диск D", "dsl modem", "закрой стим", "",
                     "Привет, как дела?"):
            self.assertEqual(expand_short_names(text), text, text)

    def test_huge_or_odd_input(self):
        self.assertEqual(expand_short_names(None), "")
        big = "дс " * 1000
        self.assertEqual(expand_short_names(big), big)  # not rewritten above 2000 characters


class CommandMatchTests(unittest.TestCase):
    def test_expanded_text_finds_the_built_in_discord_command(self):
        from luxai.command_registry import CommandRegistry
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        registry = CommandRegistry(Path(folder.name) / "commands.json")
        found = registry.match(expand_short_names("Включи микро в дс"), source="text")
        self.assertIsNotNone(found)
        self.assertEqual(found["target"], "mic_on")
        found = registry.match(expand_short_names("выключи микро в дс"), source="text")
        self.assertEqual(found["target"], "mic_off")


class TelegramTests(unittest.TestCase):
    def test_bot_runs_the_saved_command_for_the_short_form(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import test_pc_control_041b as base
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])

        class Case(unittest.TestCase):
            make = base.RuntimeTests.make

            def runTest(self):
                pass
        case = Case()
        engine, host, bot = case.make(owner_id="111")
        with mock.patch.object(base._Registry, "match",
                               lambda self, text, source="voice": dict(base.ENTRIES[2]) if text == "выключи звук в дискорде" else None):
            engine._on_pc_update(base.message("выключи звук в дс"))
        self.assertEqual(host.runs[-1][0], "u2")
        case.doCleanups()


if __name__ == "__main__":
    unittest.main()
