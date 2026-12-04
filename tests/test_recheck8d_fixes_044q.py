"""0.4.4q: the fourth re-check of the eighth audit (2026-12-04). Each test names the finding it covers."""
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


def temp_dir(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name)


class MeetingTests(unittest.TestCase):
    def track(self, folder: Path, seconds: float = 30.0):
        from luxai import meeting_notes as mn
        writer = mn.TrackWriter(folder / "mic.wav", 0.0, clock=lambda: 0.0)
        writer.write(np.full(int(seconds * mn.RATE), 0.1, dtype=np.float32))
        writer.close()

    def test_09a_a_read_error_is_a_failed_piece_not_silence(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        self.track(folder, 10.0)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        with mock.patch.object(mn, "read_samples", return_value=np.empty(0, dtype=np.float32)), \
                mock.patch.object(mn.Transcriber, "_transcribe", side_effect=AssertionError("nothing to read")):
            self.assertTrue(transcriber.finish())
        self.assertEqual(transcriber.failed, [("mic", 0.0, "unreadable")])
        self.assertEqual(transcriber.lines, [])
        # kept on disk until the notes exist: a cut-off finish brings it back at the next start
        rows = json.loads((folder / mn.DEFERRED_FILE).read_text(encoding="utf-8"))
        self.assertEqual(rows, [["mic", 0, int(10.0 * mn.RATE)]])

    def test_09a_the_notes_keep_the_audio_when_nothing_could_be_read(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import MeetingMixin
        folder = temp_dir(self) / "20261204-090000"
        folder.mkdir()
        self.track(folder, 10.0)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        session = {"folder": folder, "sources": ["mic"], "transcriber": transcriber,
                   "started": __import__("datetime").datetime(2026, 12, 4, 9, 0)}
        mixin = SimpleNamespace(_cleanup_meeting_folder=mock.Mock(), _meeting_issue=None)
        with mock.patch.object(mn, "read_samples", return_value=np.empty(0, dtype=np.float32)):
            result = MeetingMixin._write_meeting_notes(mixin, session, 10.0, {}, "ro", None, None)
        self.assertEqual(result, ("", "not_heard"))  # not «empty»: the audio is kept for the next start
        mixin._cleanup_meeting_folder.assert_not_called()
        self.assertTrue((folder / "mic.wav").exists())

    def test_09b_a_retried_piece_that_fails_again_stays_in_the_list(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self) / "20261204-091000"
        folder.mkdir()
        self.track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        transcriber.deferred = [("mic", 0, int(30.0 * mn.RATE))]
        transcriber.done["mic"] = int(30.0 * mn.RATE)
        with mock.patch.object(mn.Transcriber, "_transcribe", return_value="RuntimeError"):
            self.assertTrue(transcriber.step(final=True))
        self.assertEqual(transcriber.failed, [("mic", 0.0, "RuntimeError")])
        # a second crash now (before the notes were saved): the piece comes back at the next start
        (folder / "transcript.jsonl").write_text(json.dumps(
            {"start": 45.0, "end": 60.0, "source": "mic", "text": "later"}) + "\n", encoding="utf-8")
        session = recovered_session(folder, lambda: None, "ro")
        self.assertEqual(session["transcriber"].deferred, [("mic", 0, int(30.0 * mn.RATE))])


class _Stream:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.closed = self.aborted = False
        self.on_start = None

    def start(self):
        if self.on_start is not None:
            self.on_start(self)

    def stop(self):
        pass

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


class VoiceTests(unittest.TestCase):
    def test_13_the_driver_gets_silence_until_the_start_is_confirmed(self):
        from luxai import voices
        gate = threading.Event()
        self.addCleanup(gate.set)
        given = []
        made = []

        def on_start(stream):
            out = np.ones((4, 1), dtype=np.float32)
            stream.kwargs["callback"](out, 4, None, None)  # the driver asks for the first samples at once
            given.append(out.copy())
            gate.wait(30)
            out = np.ones((4, 1), dtype=np.float32)
            try:
                stream.kwargs["callback"](out, 4, None, None)  # …and again after the Stop
            except Exception:
                pass
            given.append(out.copy())

        def make(**kwargs):
            stream = _Stream(**kwargs)
            stream.on_start = on_start
            made.append(stream)
            return stream
        with mock.patch("sounddevice.OutputStream", make), mock.patch("sounddevice.stop"), \
                mock.patch.object(voices._ArrayPlayer, "OPEN_SECONDS", 0.3), \
                mock.patch.object(voices.VoiceManager, "_log"):
            player = voices._ArrayPlayer(np.full(100, 0.7, dtype=np.float32), 16000, voices._cancel_token())
            self.assertFalse(player.start())
            voices.stop_speaking()
            gate.set()
            end = time.monotonic() + 3
            while time.monotonic() < end and not made[0].closed:
                time.sleep(0.02)
        self.assertEqual(len(given), 2)
        for block in given:
            self.assertFalse(block.any())  # not one sample of the cancelled reply
        self.assertEqual(player.position, 0)
        self.assertTrue(made[0].closed)

    def test_13_a_driver_that_never_asks_for_sound_is_a_failure(self):
        from luxai import voices
        with mock.patch("sounddevice.OutputStream", lambda **kw: _Stream(**kw)), \
                mock.patch.object(voices._ArrayPlayer, "WAIT_MARGIN_SECONDS", 0.2), \
                mock.patch.object(voices.VoiceManager, "_log") as log:
            began = time.monotonic()
            self.assertFalse(voices._play_array(np.zeros(160, dtype=np.float32), 16000, voices._cancel_token()))
        self.assertLess(time.monotonic() - began, 2.0)
        self.assertTrue(log.called)
        self.assertIsNone(voices._active_stream)


class ClipboardTests(unittest.TestCase):
    def test_19_a_missing_items_key_or_another_version_is_damaged(self):
        from luxai.clipboard_store import ClipboardHistory, DamagedHistory
        for payload in ({"version": 1, "records": [{"key": "t:1", "kind": "text", "text": "a"}]},
                        {"items": []}, {"version": 2, "items": []}, {"version": "1", "items": []}):
            with self.assertRaises(DamagedHistory, msg=payload):
                ClipboardHistory().load_bytes(json.dumps(payload).encode("utf-8"))
        empty = ClipboardHistory()
        empty.load_bytes(ClipboardHistory().to_bytes())  # what Jarvis writes for an empty history still loads
        self.assertEqual(empty.items, [])

    @unittest.skipUnless(sys.platform == "win32", "the history file is DPAPI-encrypted")
    def test_19_an_unknown_structure_is_copied_before_saving(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from luxai import extensions_catalog as catalog
        from luxai import extensions_runtime as runtime
        from luxai.clipboard_store import FILE_MAGIC
        from luxai.secure_keys import _win_crypt
        folder = temp_dir(self)
        path = folder / "clipboard_history.bin"
        path.write_bytes(FILE_MAGIC + _win_crypt(json.dumps(
            {"version": 1, "records": [{"key": "t:1", "kind": "text", "text": "old"}]}).encode("utf-8"), True))
        original = path.read_bytes()
        host = SimpleNamespace(cfg={"ui_language": "ro"}, tray_icon=None, online_planner=None,
                               _queue_speech=lambda *a: None, stop_speaking=lambda: None,
                               save_extensions_meta=lambda: True)
        engine = runtime.ExtensionsRuntime(host)
        self.addCleanup(engine.stop)
        with mock.patch("luxai.clipboard_store.history_file", return_value=path):
            engine.apply(catalog.normalize_state({"clipboard_history": {"enabled": True,
                                                                        "settings": {"persist": True}}}))
            end = time.monotonic() + 5
            while time.monotonic() < end and engine._clip_loading is not None:
                app.processEvents()
                time.sleep(0.02)
            self.assertTrue(engine._clip_damaged)
            engine.clip_history.add_text("fresh")
            engine._save_clip_history()
            self.assertTrue(engine._clip_saver.wait(5))
        copies = list(folder.glob("clipboard_history.bin.damaged-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
