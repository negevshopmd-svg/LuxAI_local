"""0.4.4n: the re-check of the eighth audit (2026-12-03). Each test names the finding it covers."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from luxai import extensions_catalog as catalog  # noqa: E402
from luxai import extensions_runtime as runtime  # noqa: E402


def temp_dir(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name)


def wait_for(condition, seconds: float = 5.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return condition()


class _Host:
    def __init__(self):
        self.cfg = {"ui_language": "ru", "language": "ru", "tts_enabled": True}
        self.tray_icon = None
        self.online_planner = None

    def _queue_speech(self, text, language):
        pass

    def stop_speaking(self):
        pass

    def save_extensions_meta(self):
        return True


class RuntimeCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, **extensions):
        engine = runtime.ExtensionsRuntime(_Host())
        engine.apply(catalog.normalize_state(extensions))

        def dispose():
            engine.stop()
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        self.addCleanup(dispose)
        return engine


OLD = {"id": 1, "key": "old", "kind": "text", "text": "old pinned", "pinned": True}
NEW = {"id": 2, "key": "new", "kind": "text", "text": "new", "pinned": False}


class ClipboardTests(RuntimeCase):
    """#19: the old history is never replaced by this session's copies alone, nor overwritten when unreadable."""

    def engine_loading(self, path: Path):
        """An engine whose start-up load has read the file but has not reached the UI thread yet."""
        engine = self.make(clipboard_history={"enabled": True, "settings": {"persist": False}})
        engine.state["clipboard_history"]["settings"]["persist"] = True
        engine._clip_load_generation += 1
        engine._clip_loading = engine._clip_load_generation
        engine._clip_load_keep = "all"
        engine.clip_history.items = [dict(NEW)]
        return engine

    def patched(self, path: Path, saved: list):
        from luxai.clipboard_store import ClipboardHistory

        def load_checked(self_, _path):
            self_.items = [dict(OLD)]
            return True

        def save(self_, _path):
            saved.append([item["key"] for item in self_.items])
            return True
        return (mock.patch("luxai.clipboard_store.history_file", return_value=path),
                mock.patch.object(ClipboardHistory, "load_checked", load_checked),
                mock.patch.object(ClipboardHistory, "save", save))

    def test_19a_closing_during_the_load_keeps_the_old_history(self):
        path = temp_dir(self) / "clipboard_history.bin"
        saved = []
        first, second, third = self.patched(path, saved)
        with first, second, third:
            engine = self.engine_loading(path)
            engine._clip_save_timer.start()
            engine.stop()  # the last save runs on the exit guard thread
            self.assertTrue(wait_for(lambda: saved, 8))
        self.assertEqual(saved[-1], ["new", "old"])

    def test_19b_a_save_before_the_ui_merged_the_load_keeps_the_old_history(self):
        path = temp_dir(self) / "clipboard_history.bin"
        saved = []
        first, second, third = self.patched(path, saved)
        with first, second, third:
            engine = self.engine_loading(path)
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        self.assertEqual(saved[-1], ["new", "old"])
        from luxai.clipboard_store import ClipboardHistory
        loaded = ClipboardHistory()
        loaded.items = [dict(OLD)]
        engine._on_clip_history_loaded(loaded, engine._clip_loading)
        self.assertIsNone(engine._clip_loading)  # «loading» ends only once the result is in memory
        self.assertEqual(sorted(item["key"] for item in engine.clip_history.items), ["new", "old"])

    def test_19_a_clear_during_the_load_brings_back_only_pinned_items(self):
        path = temp_dir(self) / "clipboard_history.bin"
        saved = []
        first, second, third = self.patched(path, saved)
        with first, second, third:
            engine = self.engine_loading(path)
            engine.clip_history.items[0]["pinned"] = False
            engine.clear_clipboard()
            from luxai.clipboard_store import ClipboardHistory
            loaded = ClipboardHistory()
            loaded.items = [dict(OLD), {"id": 3, "key": "gone", "kind": "text", "text": "x", "pinned": False}]
            engine._on_clip_history_loaded(loaded, engine._clip_loading)
        self.assertEqual([item["key"] for item in engine.clip_history.items], ["old"])

    @unittest.skipUnless(sys.platform == "win32", "the history file is DPAPI-encrypted")
    def test_19c_an_unreadable_file_is_copied_aside_before_it_is_replaced(self):
        from luxai.clipboard_store import ClipboardHistory, DamagedHistory
        folder = temp_dir(self)
        path = folder / "clipboard_history.bin"
        path.write_bytes(b"not a history at all")
        with self.assertRaises(DamagedHistory):
            ClipboardHistory().load_checked(path)
        self.assertFalse(ClipboardHistory().load(path))
        self.assertFalse(ClipboardHistory().load_checked(folder / "missing.bin"))
        with mock.patch("luxai.clipboard_store.history_file", return_value=path):
            engine = self.make(clipboard_history={"enabled": True, "settings": {"persist": True}})
            self.assertTrue(wait_for(lambda: engine._clip_loading is None))
            self.assertTrue(engine._clip_damaged)
            engine.clip_history.add_text("fresh")
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        copies = list(folder.glob("clipboard_history.bin.damaged-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), b"not a history at all")
        again = ClipboardHistory()
        self.assertTrue(again.load_checked(path))
        self.assertEqual([item["text"] for item in again.items], ["fresh"])

    def test_19_a_history_locked_at_the_start_is_merged_by_every_save(self):
        path = temp_dir(self) / "clipboard_history.bin"
        saved = []
        first, second, third = self.patched(path, saved)
        with first, second, third:
            engine = self.engine_loading(path)
            generation = engine._clip_loading
            engine._on_clip_history_loaded(False, generation)  # the load could not open the file
            self.assertEqual(engine._clip_loading, generation)
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        self.assertEqual(saved[-1], ["new", "old"])

    def test_19c_without_a_copy_the_unreadable_file_is_not_replaced(self):
        folder = temp_dir(self)
        path = folder / "clipboard_history.bin"
        errors = []
        with mock.patch("luxai.clipboard_store.history_file", return_value=path), \
                mock.patch("luxai.atomic_io.keep_damaged_copy", return_value=None):
            engine = self.make(clipboard_history={"enabled": True, "settings": {"persist": False}})
            self.assertTrue(engine._clip_saver.wait(5))  # «keep after restart» off: the first apply removes the file
            path.write_bytes(b"garbage")
            engine.state["clipboard_history"]["settings"]["persist"] = True
            engine._clip_error = errors.append
            engine._clip_damaged = True
            engine.clip_history.add_text("fresh")
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        self.assertEqual(path.read_bytes(), b"garbage")
        self.assertTrue(errors)


class DataFileTests(unittest.TestCase):
    """#18: records that are dropped as invalid are copied aside before the first save replaces the file."""

    def test_18_commands_with_a_wrong_type_are_copied_first(self):
        from luxai.command_registry import CommandRegistry
        path = temp_dir(self) / "commands.json"
        original = json.dumps({"version": 1, "commands": {"not": "a list"}})
        path.write_text(original, encoding="utf-8")
        registry = CommandRegistry(path)
        self.assertIsNone(registry.damaged_copy)  # nothing is copied while nothing is replaced
        registry._persist()
        copies = list(path.parent.glob("commands.json.damaged-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(encoding="utf-8"), original)
        registry._persist()  # the second save has nothing more to keep
        self.assertEqual(len(list(path.parent.glob("commands.json.damaged-*"))), 1)

    def test_18_a_valid_library_is_not_copied(self):
        from luxai.command_registry import CommandRegistry
        path = temp_dir(self) / "commands.json"
        path.write_text(json.dumps({"version": 1, "commands": []}), encoding="utf-8")
        CommandRegistry(path)._persist()
        self.assertEqual(list(path.parent.glob("commands.json.damaged-*")), [])

    def test_18_timers_with_a_bad_due_are_copied_first(self):
        from luxai.timers import TimerStore
        path = temp_dir(self) / "timers.json"
        good = {"id": "a", "kind": "timer", "due": time.time() + 600, "label": "", "duration": 600,
                "created": time.time()}
        original = json.dumps([good, {"id": "b", "kind": "timer", "due": "tomorrow"}])
        path.write_text(original, encoding="utf-8")
        store = TimerStore(path)
        self.assertEqual([item.id for item in store.items], ["a"])
        store.save()
        copies = list(path.parent.glob("timers.json.damaged-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(encoding="utf-8"), original)
        self.assertEqual(store.damaged_copy, copies[0])

    def test_18_no_copy_no_overwrite(self):
        from luxai.timers import TimerStore
        path = temp_dir(self) / "timers.json"
        original = json.dumps([{"id": "b", "kind": "alarm", "due": float("nan")}])
        path.write_text(original, encoding="utf-8")
        store = TimerStore(path)
        with mock.patch("luxai.atomic_io.keep_damaged_copy", return_value=None), self.assertRaises(OSError):
            store.save()
        self.assertEqual(path.read_text(encoding="utf-8"), original)


class MeetingTests(RuntimeCase):
    def test_09_pieces_skipped_while_recording_are_tried_again_at_the_end(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        writer = mn.TrackWriter(folder / "mic.wav", 0.0, clock=lambda: 0.0)
        writer.write(np.full(int(mn.WINDOW_SECONDS * mn.RATE), 0.1, dtype=np.float32))
        writer.close()
        calls = []

        def transcribe(self_, audio, offset, source):
            calls.append(offset)
            return "RuntimeError" if len(calls) <= 3 else None  # the model is ready from the 4th try on
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ru")
        with mock.patch.object(mn.Transcriber, "_transcribe", transcribe), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)):
            self.assertFalse(transcriber.step())
            self.assertFalse(transcriber.step())
            self.assertTrue(transcriber.step())  # third failure: the recording goes on, the piece is kept
            self.assertEqual(len(transcriber.deferred), 1)
            self.assertTrue(transcriber.finish())
        self.assertEqual(transcriber.deferred, [])
        self.assertEqual(transcriber.failed, [])  # read at the end instead of being lost
        self.assertEqual(calls[-1], 0.0)

    def test_23_the_pill_says_connecting_until_a_track_records(self):
        from luxai.ui_meeting import MeetingPill
        pill = MeetingPill("ro")
        self.addCleanup(pill.deleteLater)
        pill.set_state("00:00:01", False, 0.0, [("system", "wait"), ("mic", "wait")])
        self.assertTrue(pill.connecting)
        pill.grab()  # paints without errors
        pill.set_state("00:00:02", False, 0.0, [("system", "fail"), ("mic", "on")])
        self.assertFalse(pill.connecting)
        self.assertIn("nu se înregistrează", pill.toolTip())
        pill.grab()

    def test_23_track_states_and_the_warning_at_a_quick_stop(self):
        engine = self.make()
        now = time.monotonic()
        writers = {"system": SimpleNamespace(last_write=0.0), "mic": SimpleNamespace(last_write=now)}
        session = {"sources": ["system", "mic"], "writers": writers, "paused": False}
        self.assertEqual(engine._meeting_tracks(session), [("system", "wait"), ("mic", "on")])
        self.assertEqual(engine._meeting_unheard(session), "звук компьютера")
        session["pc_sound_reported"] = True
        self.assertEqual(engine._meeting_tracks(session), [("system", "fail"), ("mic", "on")])
        self.assertEqual(engine._meeting_unheard(session), "")  # already told once


class VoiceTests(unittest.TestCase):
    def test_13_a_driver_that_never_lets_go_does_not_hold_the_voice(self):
        from luxai import voices
        release = threading.Event()
        self.addCleanup(release.set)

        class Stuck:
            def abort(self):
                release.wait(30)

            def stop(self):
                release.wait(30)

            def close(self):
                pass
        logs = []
        player = voices._PCMStreamPlayer(16000, 1.0, 0, logs.append)
        player.RELEASE_SECONDS = 0.3
        player._stream = Stuck()
        started = time.monotonic()
        player.abort()
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertIsNone(player._stream)
        self.assertTrue(logs)


class HotkeyTests(unittest.TestCase):
    def test_15_migration_uses_only_shortcuts_that_are_registered(self):
        state = catalog.normalize_state({
            "status_island": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "smart_dictation": {"enabled": True, "settings": {"trigger": "right_ctrl_double", "hotkey": "ctrl+alt+i"}},
        })
        self.assertEqual(state["status_island"]["settings"]["hotkey"], "ctrl+alt+i")
        self.assertNotIn(("smart_dictation", "hotkey", "ctrl+alt+i"), catalog.active_hotkeys(state))
        state = catalog.normalize_state({
            "status_island": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "smart_dictation": {"enabled": True, "settings": {"trigger": "hotkey", "hotkey": "ctrl+alt+i"}},
        })
        self.assertEqual(state["status_island"]["settings"]["hotkey"], "ctrl+alt+j")

    @unittest.skipUnless(sys.platform == "win32", "global shortcuts are a Windows feature")
    def test_14_a_saved_command_gets_the_shortcut_a_plugin_gives_up(self):
        from luxai.command_triggers import WindowsHotkeyListener
        shortcut = "ctrl+alt+shift+f11"
        plugin = WindowsHotkeyListener(lambda _id: None, owner="extensions")
        command = WindowsHotkeyListener(lambda _id: None, owner="commands")
        self.addCleanup(plugin.stop)
        self.addCleanup(command.stop)
        plugin.sync([{"id": "screenshots.hotkey", "enabled": True, "hotkey": shortcut, "title": "Screenshots"}])
        command.sync([{"id": "c0", "enabled": True, "hotkey": "ctrl+alt+shift+f10", "title": "Other"}])
        if not wait_for(lambda: plugin._thread_id is not None and command._thread_id is not None
                        and not plugin.errors and not command.errors, 3):
            self.skipTest("the shortcuts are taken by another program on this PC")
        import ctypes
        user32 = ctypes.windll.user32
        original = user32.UnregisterHotKey

        def slow_for_the_plugin(*args):  # the plugin's pump gives the keys back late (the race of the re-check)
            if threading.get_ident() == plugin._thread.ident:
                time.sleep(0.5)
            return original(*args)
        user32.UnregisterHotKey = slow_for_the_plugin
        self.addCleanup(setattr, user32, "UnregisterHotKey", original)
        # the saved command asks for the keys while the plugin still holds them with Windows
        command.sync([{"id": "c1", "enabled": True, "hotkey": shortcut, "title": "Mine"}])
        self.assertTrue(wait_for(lambda: not command.errors and "c1" not in command.errors
                                 and "screenshots.hotkey" in plugin.errors, 5),
                        (command.errors, plugin.errors))
        time.sleep(0.5)  # a late retry has had its chance to report a failure
        self.assertEqual(command.errors, {})
        # the keys are really held now (by the saved command): a third registration is refused by Windows
        if user32.RegisterHotKey(None, 0xBEEF, 0x4000 | 1 | 2 | 4, 0x7A):
            user32.UnregisterHotKey(None, 0xBEEF)
            self.fail("nobody holds the shortcut")


class FontTests(unittest.TestCase):
    def test_25_offscreen_uses_the_windows_fonts(self):
        import main
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}, clear=False):
            os.environ.pop("QT_QPA_FONTDIR", None)
            main._offscreen_font_dir()
            if sys.platform == "win32":
                self.assertTrue(os.environ.get("QT_QPA_FONTDIR", "").lower().endswith("fonts"))
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "windows"}, clear=False):
            os.environ.pop("QT_QPA_FONTDIR", None)
            main._offscreen_font_dir()
            self.assertNotIn("QT_QPA_FONTDIR", os.environ)


if __name__ == "__main__":
    unittest.main()
