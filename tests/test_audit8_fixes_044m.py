"""0.4.4m: the eighth audit (2026-12-02, 25 findings). Each test names the finding it covers."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def temp_dir(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name)


class MeetingTests(unittest.TestCase):
    def test_01_audio_that_cannot_be_moved_stays_with_a_mark(self):
        from luxai.runtime_meeting import DONE_MARK, MeetingMixin
        base = temp_dir(self)
        folder = base / "20261202-100000"
        folder.mkdir()
        (folder / "mic.wav").write_bytes(b"RIFF")
        notes = base / "notes" / "Meeting.md"
        notes.parent.mkdir()
        session = {"folder": folder, "sources": ["mic"]}
        with mock.patch("luxai.runtime_meeting.shutil.move", side_effect=PermissionError("denied")):
            left = MeetingMixin._cleanup_meeting_folder(None, session, {}, keep=True, target=notes)
        self.assertEqual(left[0], str(folder))
        self.assertTrue((folder / "mic.wav").exists())  # the recording is NOT deleted
        self.assertTrue((folder / DONE_MARK).exists())  # and not made into notes again at the next start
        self.assertIsNone(MeetingMixin._cleanup_meeting_folder(None, session, {}, keep=False))
        self.assertFalse(folder.exists())

    def _transcriber(self, model):
        from luxai import meeting_notes as mn
        transcriber = mn.Transcriber(temp_dir(self), ["mic"], lambda: model, "ru")
        audio = np.ones(int(mn.RATE * 5), dtype=np.float32)
        patches = (mock.patch.object(mn, "track_samples", side_effect=lambda path: len(audio)),
                   mock.patch.object(mn, "read_samples", side_effect=lambda path, start, count: audio[start:start + count]),
                   mock.patch.object(mn, "voiced", return_value=True),
                   mock.patch.object(mn, "cut_point", side_effect=lambda piece, final: len(piece)))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return transcriber

    def test_09_a_piece_that_fails_is_retried_then_recorded_as_missing(self):
        model = mock.Mock()
        model.transcribe.side_effect = RuntimeError("model not loaded")
        transcriber = self._transcriber(model)
        self.assertFalse(transcriber.step(final=False))  # the position did not move
        self.assertEqual(transcriber.done["mic"], 0)
        self.assertTrue(transcriber.step(final=True))     # at the end: recorded as missing, then moved on
        self.assertEqual([item[0] for item in transcriber.failed], ["mic"])
        self.assertGreater(transcriber.done["mic"], 0)

    def test_09_a_recording_that_could_not_be_read_is_kept(self):
        from luxai.runtime_meeting import MeetingMixin
        folder = temp_dir(self)
        transcriber = mock.Mock(lines=[], failed=[("mic", 0.0, "RuntimeError")])
        engine = mock.Mock(spec=["_cleanup_meeting_folder"])
        session = {"folder": folder, "sources": ["mic"], "transcriber": transcriber, "started": dt.datetime.now()}
        result = MeetingMixin._write_meeting_notes(engine, session, 5.0, {}, "ru", None, None)
        self.assertEqual(result, ("", "not_heard"))
        engine._cleanup_meeting_folder.assert_not_called()
        self.assertEqual(engine._meeting_issue[0], "not_heard")

    def test_10_the_saved_transcript_and_memory_are_merged(self):
        from luxai import meeting_notes as mn
        first, second = mn.Line(0.0, 1.0, "mic", "Привет"), mn.Line(2.0, 3.0, "mic", "Как дела")
        self.assertEqual(mn.merge_lines([first], [first, second]), [first, second])


class DataFileTests(unittest.TestCase):
    def test_18_a_damaged_commands_file_is_copied_before_it_is_replaced(self):
        from luxai.command_registry import CommandRegistry
        folder = temp_dir(self)
        path = folder / "commands.json"
        path.write_text('{"version": 1, "commands": [{"id": "u1"', encoding="utf-8")
        registry = CommandRegistry(path)
        self.assertIsNotNone(registry.damaged_copy)
        self.assertEqual(registry.damaged_copy.read_text(encoding="utf-8"), '{"version": 1, "commands": [{"id": "u1"')
        registry._persist()  # allowed now: the original is safe
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["commands"], [])

    def test_18_a_file_that_cannot_be_read_is_never_overwritten(self):
        from luxai.command_registry import CommandRegistry
        folder = temp_dir(self)
        path = folder / "commands.json"
        path.write_text('{"commands": []}', encoding="utf-8")
        with mock.patch("luxai.atomic_io.Path.read_text", side_effect=PermissionError("locked")), \
                mock.patch("luxai.atomic_io.keep_damaged_copy", return_value=None):
            registry = CommandRegistry(path)
        with self.assertRaises(OSError):
            registry._persist()

    def test_18_damaged_timers(self):
        from luxai.timers import TimerStore
        folder = temp_dir(self)
        path = folder / "timers.json"
        path.write_text("[{", encoding="utf-8")
        store = TimerStore(path)
        self.assertIsNotNone(store.damaged_copy)
        self.assertEqual(store.items, [])
        missing = TimerStore(folder / "none.json")
        self.assertIsNone(missing.damaged_copy)


class ClipboardTests(unittest.TestCase):
    def test_19_a_save_during_the_load_keeps_the_old_history(self):
        from luxai.clipboard_store import ClipboardHistory
        from luxai.extensions_runtime import _merge_saved_history
        old = ClipboardHistory()
        old.items = [{"id": 1, "key": "old", "kind": "text", "text": "old", "pinned": True}]
        snapshot = ClipboardHistory()
        snapshot.items = [{"id": 2, "key": "new", "kind": "text", "text": "new", "pinned": False}]

        def load(self_, path):
            self_.items = [dict(item) for item in old.items]
            return True
        with mock.patch.object(ClipboardHistory, "load_checked", load):
            _merge_saved_history(snapshot, Path("history.bin"), 100, "all")
        self.assertEqual([item["key"] for item in snapshot.items], ["new", "old"])

        from luxai.clipboard_store import DamagedHistory

        def broken(self_, path):
            raise DamagedHistory("cannot decrypt")
        with mock.patch.object(ClipboardHistory, "load_checked", broken), self.assertRaises(DamagedHistory):
            _merge_saved_history(snapshot, Path("history.bin"), 100, "all")


class UpdaterTests(unittest.TestCase):
    def test_02_removed_files_are_in_the_journal_and_resume_removes_them(self):
        import Update
        root = temp_dir(self)
        (root / "old.py").write_bytes(b"old")
        (root / "new.py").write_bytes(b"new")
        staging_root = root / "staging"
        with mock.patch.object(Update, "ROOT", root), mock.patch.object(Update, "_staging_root", return_value=staging_root), \
                mock.patch.object(Update, "_journal_file", return_value=root / ".luxai_update_journal.json"), \
                mock.patch.object(Update, "_report_console"):
            source = root / "src_new.py"
            source.write_bytes(b"newer")
            Update._stage_files([(source, Path("new.py"))], [Path("old.py")])
            journal = json.loads((root / ".luxai_update_journal.json").read_text(encoding="utf-8"))
            self.assertEqual(journal["remove"], ["old.py"])
            self.assertGreaterEqual(Update.resume_interrupted_update(), 2)  # moved + removed
            self.assertFalse((root / "old.py").exists())
            self.assertEqual((root / "new.py").read_bytes(), b"newer")

    def test_03_the_cleanup_step_reports_a_failed_fish_removal(self):
        import Update
        with mock.patch.object(Update, "cleanup_development_files"), mock.patch.object(Update, "cleanup_legacy_backups"), \
                mock.patch.object(Update, "cleanup_retired_fish_local", return_value=False):
            self.assertFalse(Update.cleanup_after_update())

    def test_04_every_requirement_must_be_installed(self):
        import subprocess
        import sys
        import Update
        folder = temp_dir(self)
        requirements = folder / "requirements.txt"
        requirements.write_text("numpy>=1\nwinrt-runtime>=1; sys_platform == 'darwin'\n", encoding="utf-8")
        self.assertEqual(subprocess.run([sys.executable, "-c", Update.REQUIREMENTS_CHECK, str(requirements)],
                                        capture_output=True).returncode, 0)
        requirements.write_text("numpy>=1\nsurely-not-installed-xyz>=1\n", encoding="utf-8")
        self.assertEqual(subprocess.run([sys.executable, "-c", Update.REQUIREMENTS_CHECK, str(requirements)],
                                        capture_output=True).returncode, 1)

    def test_20_a_damaged_translator_file_is_found(self):
        from luxai import offline_translate as ot
        folder = temp_dir(self)
        for name in ot.SHA256:
            (folder / name).write_bytes(b"x")
        self.assertTrue(ot.installed(folder))
        self.assertEqual(sorted(ot.damaged_files(folder)), sorted(ot.SHA256))
        self.assertFalse(ot.verified(folder))


class VoiceAndConfigTests(unittest.TestCase):
    def test_12_the_voice_engine_reads_checked_settings(self):
        from luxai import voices
        folder = temp_dir(self)
        config = folder / "config.json"
        with mock.patch.object(voices, "CONFIG_PATH", config):
            config.write_text("[1, 2]", encoding="utf-8")
            self.assertEqual(voices.VoiceManager._load_config(), {})
            config.write_text(json.dumps({"language": ["ru"], "voice_volume": "loud", "voice_speed": 1.2}), encoding="utf-8")
            self.assertEqual(voices.VoiceManager._load_config(), {"voice_speed": 1.2})

    def test_16_every_conversion_is_reported(self):
        from luxai.config_schema import validate_config
        data = {"voice_volume": 48.6, "microphone_device": 1.0, "voice_speed": 1}
        self.assertEqual(set(validate_config(data)), {"voice_volume", "microphone_device"})
        self.assertEqual(data, {"voice_volume": 48, "microphone_device": 1, "voice_speed": 1})
        self.assertIs(type(data["microphone_device"]), int)

    def test_13_a_stuck_audio_device_does_not_block_the_speech_worker(self):
        from luxai import voices
        player = voices._PCMStreamPlayer(24000, 1.0, voices._cancel_generation, lambda message: None)
        release = threading.Event()
        stream = mock.Mock()
        stream.write.side_effect = lambda data: release.wait(5)
        player._stream = stream
        player.STUCK_MARGIN_SECONDS = 0.2
        player._thread = threading.Thread(target=player._play, daemon=True)
        player._thread.start()
        player._queue.put(b"\x00\x00" * 240)  # 10 ms of audio that the «driver» never takes
        started = time.monotonic()
        self.assertFalse(player.finish())
        self.assertLess(time.monotonic() - started, 3.0)
        release.set()

    def test_21_the_voice_downloads_are_pinned(self):
        from luxai.voice_presets import PIPER_REPOSITORY, PIPER_REVISION, VOICE_PRESETS
        self.assertIn(PIPER_REVISION, PIPER_REPOSITORY)
        self.assertNotIn("/main/", PIPER_REPOSITORY)
        for preset in VOICE_PRESETS.values():
            self.assertRegex(preset["sha256"], r"^[0-9a-f]{64}$")


class ScheduleTests(unittest.TestCase):
    def test_11_schedules_missed_while_jarvis_was_closed_are_reported(self):
        from luxai.command_triggers import LAST_CHECK_KEY, CommandTriggerEngine
        folder = temp_dir(self)
        state = folder / "trigger_state.json"
        tz = dt.timezone.utc
        entry = {"id": "c1", "title": "Выключить ПК", "enabled": True, "schedule": {"mode": "daily", "time": "23:00"}}
        registry = mock.Mock()
        registry.fingerprint.return_value = 1
        registry.entries.return_value = [entry]
        ran = []
        first = CommandTriggerEngine(registry, ran.append, state_path=state)
        with mock.patch.object(first, "_entries", return_value=[entry]):
            first.poll(dt.datetime(2026, 12, 2, 22, 0, tzinfo=tz))
        self.assertIn(LAST_CHECK_KEY, json.loads(state.read_text(encoding="utf-8")))
        missed = []
        second = CommandTriggerEngine(registry, ran.append, state_path=state, on_missed=missed.extend)
        with mock.patch.object(second, "_entries", return_value=[entry]):
            second.poll(dt.datetime(2026, 12, 3, 9, 0, tzinfo=tz))  # Jarvis was closed over 23:00
        self.assertEqual([title for title, _due in missed], ["Выключить ПК"])
        self.assertEqual(ran, [])  # reported, never run late


class ShortcutTests(unittest.TestCase):
    def test_14_a_saved_command_keeps_its_shortcut_and_the_plugin_says_whose_it_is(self):
        from luxai import command_triggers as ct
        commands = ct.WindowsHotkeyListener(lambda _id: None, owner="commands")
        plugins = ct.WindowsHotkeyListener(lambda _id: None, owner="extensions")
        self.addCleanup(lambda: (ct._WANTED.pop("commands", None), ct._WANTED.pop("extensions", None)))
        with mock.patch.object(ct.sys, "platform", "linux"):
            commands.sync([{"id": "u1", "title": "Скриншот", "enabled": True, "hotkey": "ctrl+alt+j"}])
            plugins.sync([{"id": "status_island.hotkey", "title": "Островок", "enabled": True, "hotkey": "ctrl+alt+j"}])
        self.assertEqual(ct.shortcut_owner("extensions", "ctrl+alt+j"), "Скриншот")
        self.assertIsNone(ct.shortcut_owner("commands", "ctrl+alt+j"))


class SmallTests(unittest.TestCase):
    def test_05_the_extension_keeps_its_deadline_while_reading(self):
        background = (ROOT / "browser_extension" / "background.js").read_text(encoding="utf-8")
        read = background.index("await answer.json()")
        self.assertGreater(background.index("clearTimeout(timer);", read), read)

    def test_07_24_no_shadowed_render_and_no_unused_shutil(self):
        from luxai.live_captions import CaptionBar
        from luxai.ui_extensions import ConnectionCard, PluginCard
        from PySide6.QtWidgets import QWidget
        for widget in (CaptionBar, PluginCard, ConnectionCard):
            self.assertIs(widget.render, QWidget.render, widget.__name__)
        for module in ("extensions_runtime", "runtime_helpers"):
            self.assertNotIn("\nimport shutil\n", (ROOT / "luxai" / f"{module}.py").read_text(encoding="utf-8"))

    def test_22_admin_start_uses_the_decoding_check(self):
        bat = (ROOT / "run_windows.bat").read_text(encoding="ascii")
        self.assertIn("task_belongs_here", bat)
        self.assertNotIn("findstr", bat)


if __name__ == "__main__":
    unittest.main()
