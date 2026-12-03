"""0.4.4o: the second re-check of the eighth audit (2026-12-03). Each test names the finding it covers."""
from __future__ import annotations

import io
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
        self.cfg = {"ui_language": "ro", "language": "ro", "tts_enabled": True}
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


def encrypted_history(path: Path, payload) -> None:
    from luxai.clipboard_store import FILE_MAGIC
    from luxai.secure_keys import _win_crypt
    path.write_bytes(FILE_MAGIC + _win_crypt(json.dumps(payload).encode("utf-8"), True))


GOOD_ROW = {"key": "t:1", "kind": "text", "text": "kept", "pinned": True}


class ClipboardTests(RuntimeCase):
    """#19: a history that decrypts but has the wrong structure is never replaced without a copy."""

    def test_19_items_that_are_not_a_list_are_damaged(self):
        from luxai.clipboard_store import ClipboardHistory, DamagedHistory
        for payload in ({"version": 1, "items": {"a": 1}}, [1, 2], {"version": 1, "items": "x"}):
            with self.assertRaises(DamagedHistory):
                ClipboardHistory().load_bytes(json.dumps(payload).encode("utf-8"))

    def test_19_invalid_rows_are_counted(self):
        from luxai.clipboard_store import ClipboardHistory
        history = ClipboardHistory()
        rows = [GOOD_ROW, {"kind": "text", "text": "no key"}, {"key": "i:1", "kind": "image", "png": "%%%"},
                "row", {"key": "t:2", "kind": "text", "text": ""}]
        history.load_bytes(json.dumps({"version": 1, "items": rows}).encode("utf-8"))
        self.assertEqual([item["text"] for item in history.items], ["kept"])
        self.assertEqual(history.dropped, 4)

    def test_19_a_saved_history_round_trips_without_drops(self):
        from luxai.clipboard_store import ClipboardHistory
        history = ClipboardHistory()
        history.add_text("hello")
        history.add_image(b"\x89PNG data", thumb=b"thumb", size=(2, 2))
        again = ClipboardHistory()
        again.load_bytes(history.to_bytes())
        self.assertEqual(again.dropped, 0)
        self.assertEqual(len(again.items), 2)

    @unittest.skipUnless(sys.platform == "win32", "the history file is DPAPI-encrypted")
    def test_19_a_decrypted_object_in_place_of_items_is_copied_before_saving(self):
        folder = temp_dir(self)
        path = folder / "clipboard_history.bin"
        encrypted_history(path, {"version": 1, "items": {"0": GOOD_ROW}})
        original = path.read_bytes()
        with mock.patch("luxai.clipboard_store.history_file", return_value=path):
            engine = self.make(clipboard_history={"enabled": True, "settings": {"persist": True}})
            self.assertTrue(wait_for(lambda: engine._clip_loading is None))
            self.assertTrue(engine._clip_damaged)
            engine.clip_history.add_text("fresh")
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        copies = list(folder.glob("clipboard_history.bin.damaged-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), original)

    @unittest.skipUnless(sys.platform == "win32", "the history file is DPAPI-encrypted")
    def test_19_skipped_rows_keep_the_good_ones_and_a_copy(self):
        folder = temp_dir(self)
        path = folder / "clipboard_history.bin"
        encrypted_history(path, {"version": 1, "items": [GOOD_ROW, {"kind": "text"}]})
        with mock.patch("luxai.clipboard_store.history_file", return_value=path):
            engine = self.make(clipboard_history={"enabled": True, "settings": {"persist": True}})
            self.assertTrue(wait_for(lambda: engine._clip_loading is None))
            self.assertEqual([item["text"] for item in engine.clip_history.items], ["kept"])
            engine.clip_history.add_text("fresh")
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        self.assertEqual(len(list(folder.glob("clipboard_history.bin.damaged-*"))), 1)
        from luxai.clipboard_store import ClipboardHistory
        saved = ClipboardHistory()
        self.assertTrue(saved.load_checked(path))
        self.assertEqual(sorted(item["text"] for item in saved.items), ["fresh", "kept"])

    @unittest.skipUnless(sys.platform == "win32", "the history file is DPAPI-encrypted")
    def test_19_a_save_during_the_load_copies_a_file_with_skipped_rows(self):
        folder = temp_dir(self)
        path = folder / "clipboard_history.bin"
        with mock.patch("luxai.clipboard_store.history_file", return_value=path):
            engine = self.make(clipboard_history={"enabled": True, "settings": {"persist": False}})
            self.assertTrue(engine._clip_saver.wait(5))
            encrypted_history(path, {"version": 1, "items": [GOOD_ROW, {"kind": "image"}]})
            engine.state["clipboard_history"]["settings"]["persist"] = True
            engine._clip_load_generation += 1
            engine._clip_loading = engine._clip_load_generation
            engine._clip_load_keep = "all"
            engine.clip_history.add_text("fresh")
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        self.assertEqual(len(list(folder.glob("clipboard_history.bin.damaged-*"))), 1)
        from luxai.clipboard_store import ClipboardHistory
        saved = ClipboardHistory()
        saved.load_checked(path)
        self.assertEqual(sorted(item["text"] for item in saved.items), ["fresh", "kept"])


class MeetingTests(RuntimeCase):
    def track(self, folder: Path, seconds: float = 30.0):
        from luxai import meeting_notes as mn
        writer = mn.TrackWriter(folder / "mic.wav", 0.0, clock=lambda: 0.0)
        writer.write(np.full(int(seconds * mn.RATE), 0.1, dtype=np.float32))
        writer.close()

    def test_09_deferred_pieces_survive_a_crash(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self) / "20261203-100000"
        folder.mkdir()
        self.track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        with mock.patch.object(mn.Transcriber, "_transcribe", return_value="RuntimeError"), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)):
            for _ in range(3):
                transcriber.step()
        self.assertTrue((folder / mn.DEFERRED_FILE).exists())
        # a later line was saved (the crash came after it): recovery starts behind it, the piece still comes back
        (folder / "transcript.jsonl").write_text(json.dumps(
            {"start": 30.0, "end": 45.0, "source": "mic", "text": "later"}) + "\n", encoding="utf-8")
        session = recovered_session(folder, lambda: None, "ro")
        self.assertEqual(session["transcriber"].deferred, [("mic", 0, int(30.0 * mn.RATE))])
        calls = []
        with mock.patch.object(mn.Transcriber, "_transcribe", lambda self_, audio, offset, source: calls.append(offset)):
            self.assertTrue(session["transcriber"].finish())
        self.assertEqual(calls, [0.0])
        self.assertFalse((folder / mn.DEFERRED_FILE).exists())

    def test_09_a_piece_that_cannot_be_read_again_is_failed(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        self.track(folder, 5.0)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        transcriber.deferred = [("mic", 0, int(30.0 * mn.RATE))]  # longer than what is on disk
        transcriber.done["mic"] = int(5.0 * mn.RATE)
        self.assertTrue(transcriber.step(final=True))
        self.assertEqual(transcriber.deferred, [])
        self.assertEqual(transcriber.failed, [("mic", 0.0, "unreadable")])

    def test_23_a_disk_error_is_a_failed_track(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        writer = mn.TrackWriter(folder / "mic.wav", time.monotonic())
        writer._file.close()  # the file is gone: every write fails
        with mock.patch.object(writer, "_file", mock.Mock(closed=False, write=mock.Mock(side_effect=OSError(28, "No space")))):
            writer.write(np.zeros(1600, dtype=np.float32))
        self.assertFalse(writer.ever_written)
        self.assertEqual(writer.last_write, 0.0)
        self.assertIn("OSError", writer.write_error)
        engine = self.make()
        session = {"sources": ["mic"], "writers": {"mic": writer}, "paused": False}
        self.assertEqual(engine._meeting_tracks(session), [("mic", "fail")])
        self.assertEqual(engine._meeting_unheard(session), "microfonul")
        self.assertIn("microfonul", engine._meeting_write_errors(session))

    def test_23_pill_labels_for_pause_and_no_sound(self):
        from luxai.ui_meeting import MeetingPill
        pill = MeetingPill("ro")
        self.addCleanup(pill.deleteLater)
        pill.set_state("00:00:01", True, 0.0, [("mic", "wait")])
        self.assertEqual(pill.status, "paused")
        pill.grab()
        pill.set_state("00:00:02", False, 0.0, [("system", "fail")])
        self.assertEqual(pill.status, "failed")
        pill.grab()
        pill.set_state("00:00:03", False, 0.0, [("system", "fail"), ("mic", "wait")])
        self.assertEqual(pill.status, "connecting")
        pill.set_state("00:00:04", False, 0.0, [("system", "fail"), ("mic", "on")])
        self.assertEqual(pill.status, "recording")


class DataFileTests(unittest.TestCase):
    """#18: every category that is filtered on load counts."""

    def test_18_folders_of_the_wrong_type_are_copied_first(self):
        from luxai.command_registry import CommandRegistry
        path = temp_dir(self) / "commands.json"
        original = json.dumps({"version": 1, "commands": [], "folders": {"Work": 1}})
        path.write_text(original, encoding="utf-8")
        CommandRegistry(path)._persist()
        copies = list(path.parent.glob("commands.json.damaged-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(encoding="utf-8"), original)

    def test_18_a_bad_override_and_a_bad_name_count(self):
        from luxai.command_registry import CommandRegistry
        for data in ({"builtin_overrides": {"no_such_builtin": {"id": "no_such_builtin"}}},
                     {"collections": ["ok", "x" * 200]},
                     {"agent_groups": []},
                     {"disabled_builtins": ["no_such_builtin"]}):
            path = temp_dir(self) / "commands.json"
            path.write_text(json.dumps(dict({"version": 1, "commands": []}, **data)), encoding="utf-8")
            self.assertTrue(CommandRegistry(path)._copy_first, data)

    def test_18_what_jarvis_saved_loads_back_without_a_copy(self):
        from luxai.command_registry import CommandRegistry
        path = temp_dir(self) / "commands.json"
        registry = CommandRegistry(path)
        registry.groups["folders"] = ["Work"]
        registry.agent_groups["collections"] = ["Daily"]
        registry._persist()
        self.assertFalse(CommandRegistry(path)._copy_first)


class VoiceTests(unittest.TestCase):
    """#13: a driver stuck while starting does not hold the cancel lock."""

    def test_13_stuck_stream_start(self):
        from luxai import voices
        release = threading.Event()
        self.addCleanup(release.set)

        class Stream:
            def __init__(self, **kwargs):
                pass

            def start(self):
                release.wait(30)

            def abort(self):
                pass

            def close(self):
                pass
        logs = []
        player = voices._PCMStreamPlayer(16000, 1.0, voices._cancel_token(), logs.append)
        player.OPEN_SECONDS = 0.5
        stopped = []
        with mock.patch("sounddevice.RawOutputStream", Stream):
            worker = threading.Thread(target=player._start)
            worker.start()
            time.sleep(0.1)
            began = time.monotonic()
            with mock.patch("sounddevice.stop"):
                voices.stop_speaking()  # must not wait for the stuck start
            stopped.append(time.monotonic() - began)
            worker.join(3)
        self.assertLess(stopped[0], 0.4)
        self.assertFalse(worker.is_alive())
        self.assertTrue(player._aborted.is_set())
        self.assertIsNone(player._stream)
        self.assertTrue(logs)

    def test_13_stuck_sd_play(self):
        from luxai import voices
        release = threading.Event()
        self.addCleanup(release.set)
        with mock.patch("sounddevice.play", side_effect=lambda *a, **k: release.wait(30)), \
                mock.patch.object(voices, "PLAY_START_SECONDS", 0.3), \
                mock.patch.object(voices.VoiceManager, "_log"):
            began = time.monotonic()
            self.assertFalse(voices._start_play(np.zeros(10, dtype=np.float32), 16000, voices._cancel_token()))
        self.assertLess(time.monotonic() - began, 2.0)

    def test_13_a_stop_during_the_start_stops_the_sound(self):
        from luxai import voices
        token = voices._cancel_token()

        def play(*args, **kwargs):
            voices.stop_speaking()  # «stop» arrives while the device is starting
        with mock.patch("sounddevice.play", side_effect=play), mock.patch("sounddevice.stop") as stop:
            self.assertFalse(voices._start_play(np.zeros(10, dtype=np.float32), 16000, token))
        self.assertGreaterEqual(stop.call_count, 1)


class NativeLogTests(unittest.TestCase):
    def test_17_sessions_are_framed(self):
        import launch_windows
        buffer = io.StringIO()
        with mock.patch.object(launch_windows, "_native_log_handle", buffer):
            launch_windows._mark_native_log("started")
            launch_windows._mark_native_log("closed normally")
        text = buffer.getvalue()
        self.assertIn(f"pid {os.getpid()} started", text)
        self.assertIn("closed normally", text)
        self.assertIn("0x800706ba", text)


if __name__ == "__main__":
    unittest.main()
