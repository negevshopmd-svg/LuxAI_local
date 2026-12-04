"""0.4.4p: the third re-check of the eighth audit (2026-12-03). Each test names the finding it covers."""
from __future__ import annotations

import json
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

    def test_09_no_step_past_a_failed_piece_whose_retry_list_was_not_saved(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        self.track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        with mock.patch.object(mn.Transcriber, "_transcribe", return_value="RuntimeError"), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)), \
                mock.patch("luxai.atomic_io.atomic_write_text", side_effect=OSError(28, "No space")):
            for _ in range(5):
                self.assertFalse(transcriber.step())
        self.assertEqual(transcriber.done["mic"], 0)  # still at the failed piece: a crash now loses nothing
        self.assertEqual(transcriber.deferred, [])
        self.assertGreaterEqual(transcriber.write_errors, 1)
        # once the disk answers again the piece is deferred and the position moves on
        with mock.patch.object(mn.Transcriber, "_transcribe", return_value="RuntimeError"), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)):
            self.assertTrue(transcriber.step())
        self.assertEqual(len(transcriber.deferred), 1)
        self.assertTrue((folder / mn.DEFERRED_FILE).exists())

    def test_23_a_header_that_cannot_be_written_does_not_stop_close(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        writer = mn.TrackWriter(folder / "mic.wav", time.monotonic())
        writer.write(np.full(1600, 0.1, dtype=np.float32))
        real = writer._file
        failing = mock.Mock(wraps=real)
        failing.closed = False
        failing.seek.side_effect = OSError(28, "No space")
        failing.close.side_effect = lambda: real.close()
        writer._file = failing
        writer.close()  # does not raise
        self.assertTrue(real.closed)
        self.assertIn("OSError", writer.write_error)

    def test_23_stop_goes_on_when_a_track_fails_to_close(self):
        from luxai.runtime_meeting import _close_writers
        closed = []

        class Broken:
            write_error = ""

            def close(self):
                raise OSError(28, "No space")

        class Fine:
            def close(self):
                closed.append(True)
        session = {"writers": {"system": Broken(), "mic": Fine()}}
        _close_writers(session)
        self.assertEqual(closed, [True])
        self.assertIn("OSError", session["writers"]["system"].write_error)


class ClipboardTests(unittest.TestCase):
    """#19: metadata of the wrong type is repaired on load (and counted, so the file is copied first)."""

    def load(self, rows):
        from luxai.clipboard_store import ClipboardHistory
        history = ClipboardHistory()
        history.load_bytes(json.dumps({"version": 1, "items": rows}).encode("utf-8"))
        return history

    def test_19_odd_metadata_is_repaired_and_counted(self):
        rows = [{"key": "t:1", "kind": "text", "text": "a", "thumb": 5, "time": "yesterday", "pinned": "yes"},
                {"key": "i:1", "kind": "image", "png": "iVBORw==", "size": ["w", 3], "time": -5},
                {"key": "t:2", "kind": "text", "text": "b", "html": 7, "app": None, "time": 1.5}]
        history = self.load(rows)
        self.assertEqual(len(history.items), 3)
        self.assertEqual(history.dropped, 3)
        first, picture, third = history.items
        self.assertEqual(first["thumb"], b"")
        self.assertIsInstance(first["time"], float)
        self.assertFalse(first["pinned"])  # «yes» is not a yes
        self.assertEqual(picture["size"], [0, 0])
        self.assertGreater(picture["time"], 0)
        self.assertEqual((third["html"], third["app"]), ("", ""))
        # the operations that used to raise TypeError now work
        history.trim(1)
        history.prune(1)
        history.to_bytes()

    def test_19_a_clean_history_is_not_counted(self):
        from luxai.clipboard_store import ClipboardHistory
        history = ClipboardHistory()
        history.add_text("hello", html="<b>hello</b>", app="notepad.exe")
        history.add_image(b"\x89PNG", thumb=b"t", size=(4, 3), app="mspaint.exe")
        history.items[0]["pinned"] = True
        again = ClipboardHistory()
        again.load_bytes(history.to_bytes())
        self.assertEqual(again.dropped, 0)

    def test_19_a_save_with_odd_data_reports_instead_of_breaking_the_worker(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from luxai import extensions_catalog as catalog
        from luxai import extensions_runtime as runtime
        host = SimpleNamespace(cfg={"ui_language": "ro"}, tray_icon=None, online_planner=None,
                               _queue_speech=lambda *a: None, stop_speaking=lambda: None,
                               save_extensions_meta=lambda: True)
        engine = runtime.ExtensionsRuntime(host)
        self.addCleanup(engine.stop)
        path = temp_dir(self) / "clipboard_history.bin"
        with mock.patch("luxai.clipboard_store.history_file", return_value=path):
            engine.apply(catalog.normalize_state({"clipboard_history": {"enabled": True, "settings": {"persist": False}}}))
            self.assertTrue(engine._clip_saver.wait(5))
            engine.state["clipboard_history"]["settings"]["persist"] = True
            errors = []
            engine._clip_error = errors.append
            engine.clip_history.items = [{"id": 1, "key": "k", "kind": "text", "text": "x", "thumb": 5}]
            with mock.patch("luxai.clipboard_store.ClipboardHistory.save", side_effect=TypeError("odd")):
                engine._save_clip_history()
                self.assertTrue(engine._clip_saver.wait(5))
        self.assertTrue(errors)
        self.assertFalse(path.exists())


class _Stream:
    """A fake output stream; ``start_gate`` keeps start() waiting until it is set."""
    made = []

    def __init__(self, start_gate=None, **kwargs):
        self.kwargs = kwargs
        self.start_gate = start_gate
        self.started = False
        self.closed = False
        self.aborted = False
        _Stream.made.append(self)

    def start(self):
        if self.start_gate is not None:
            self.start_gate.wait(30)
        self.started = True

    def stop(self):
        pass

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


class VoiceTests(unittest.TestCase):
    """#13: each Piper / WAV reply has its own stream; a late start never plays a cancelled reply."""

    def setUp(self):
        _Stream.made = []

    def test_13_a_start_that_ends_after_the_timeout_closes_its_own_stream(self):
        from luxai import voices
        gate = threading.Event()
        self.addCleanup(gate.set)
        with mock.patch("sounddevice.OutputStream", lambda **kw: _Stream(gate, **kw)), \
                mock.patch.object(voices._ArrayPlayer, "OPEN_SECONDS", 0.3), \
                mock.patch.object(voices.VoiceManager, "_log"):
            began = time.monotonic()
            player = voices._ArrayPlayer(np.zeros(160, dtype=np.float32), 16000, voices._cancel_token())
            self.assertFalse(player.start())
            self.assertLess(time.monotonic() - began, 2.0)
            with mock.patch("sounddevice.stop"):
                voices.stop_speaking()  # the user stops; then the driver finally starts the stream
            gate.set()
            stream = _Stream.made[0]
            end = time.monotonic() + 3
            while time.monotonic() < end and not stream.closed:
                time.sleep(0.02)
        self.assertTrue(stream.started)
        self.assertTrue(stream.closed)  # closed by the late helper itself: the cancelled reply is never heard
        self.assertTrue(stream.aborted)
        self.assertIsNot(voices._active_stream, player)

    def test_13_a_stop_during_the_start_is_seen_right_after(self):
        from luxai import voices
        token = voices._cancel_token()

        def make(**kwargs):
            stream = _Stream(**kwargs)
            stream.start = lambda: (voices.stop_speaking(), setattr(stream, "started", True))
            return stream
        with mock.patch("sounddevice.OutputStream", make), mock.patch("sounddevice.stop"), \
                mock.patch.object(voices.VoiceManager, "_log"):
            self.assertFalse(voices._play_array(np.zeros(160, dtype=np.float32), 16000, token))
        self.assertTrue(_Stream.made[0].aborted)
        self.assertTrue(_Stream.made[0].closed)

    def test_13_a_normal_reply_plays_to_the_end_on_its_own_stream(self):
        from luxai import voices

        def make(**kwargs):
            stream = _Stream(**kwargs)

            def run():
                out = np.empty((100, 1), dtype=np.float32)
                try:
                    while True:
                        kwargs["callback"](out, 100, None, None)
                except Exception:
                    kwargs["finished_callback"]()

            def start():  # the driver asks for sound on its own thread, after start() returned
                stream.started = True
                threading.Thread(target=run, daemon=True).start()
            stream.start = start
            return stream
        with mock.patch("sounddevice.OutputStream", make), mock.patch("sounddevice.play") as play:
            self.assertTrue(voices._play_array(np.ones(250, dtype=np.float32), 16000, voices._cancel_token()))
        play.assert_not_called()
        self.assertTrue(_Stream.made[0].closed)
        self.assertIsNone(voices._active_stream)


if __name__ == "__main__":
    unittest.main()
