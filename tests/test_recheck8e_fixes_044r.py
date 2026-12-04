"""0.4.4r: the fifth re-check of the eighth audit (2026-12-04). Each test names the finding it covers."""
from __future__ import annotations

import datetime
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


def make_track(folder: Path, seconds: float = 30.0):
    from luxai import meeting_notes as mn
    writer = mn.TrackWriter(folder / "mic.wav", 0.0, clock=lambda: 0.0)
    writer.write(np.full(int(seconds * mn.RATE), 0.1, dtype=np.float32))
    writer.close()


def unsaved_transcribe(self, audio, offset, source):
    """Reads the piece, but its line cannot be written to transcript.jsonl (disk full)."""
    from luxai import meeting_notes as mn
    line = mn.Line(offset, offset + 5.0, source, f"said at {offset:.0f}")
    with self._lock:
        self.lines.append(line)
    self.context[source] += " " + line.text
    with mock.patch("builtins.open", side_effect=OSError(28, "No space")):
        self._save_line(line)
    return None


class SizeTests(unittest.TestCase):
    """#09a: a size that cannot be read is not an empty track."""

    def test_09a_missing_track_is_empty_but_an_unreadable_size_is_unknown(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        self.assertEqual(mn.track_samples(folder / "none.wav"), 0)
        make_track(folder, 1.0)
        self.assertEqual(mn.track_samples(folder / "mic.wav"), mn.RATE)
        with mock.patch.object(Path, "stat", side_effect=PermissionError(13, "locked")):
            self.assertIsNone(mn.track_samples(folder / "mic.wav"))
            self.assertEqual(mn.available_samples(folder / "mic.wav"), 0)

    def test_09a_while_recording_the_track_is_tried_again_later(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        make_track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        with mock.patch.object(mn, "track_samples", return_value=None):
            self.assertFalse(transcriber.step())
        self.assertEqual(transcriber.failed, [])
        self.assertEqual(transcriber.done["mic"], 0)

    def test_09a_the_notes_keep_the_audio_when_the_size_cannot_be_read(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import MeetingMixin
        folder = temp_dir(self) / "20261204-100000"
        folder.mkdir()
        make_track(folder, 10.0)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        session = {"folder": folder, "sources": ["mic"], "transcriber": transcriber,
                   "started": datetime.datetime(2026, 12, 4, 10, 0)}
        mixin = SimpleNamespace(_cleanup_meeting_folder=mock.Mock(), _meeting_issue=None)
        with mock.patch.object(mn, "track_samples", return_value=None):
            result = MeetingMixin._write_meeting_notes(mixin, session, 10.0, {}, "ro", None, None)
        self.assertEqual(result, ("", "not_heard"))  # not «empty»: nothing is cleaned up
        mixin._cleanup_meeting_folder.assert_not_called()
        self.assertEqual(transcriber.failed, [("mic", 0.0, "unreadable size")])  # once, not once per pass
        self.assertTrue((folder / "mic.wav").exists())


class UnsavedLineTests(unittest.TestCase):
    """#09b: a piece whose text exists only in memory stays in deferred.json until the notes are saved."""

    def test_09b_a_retried_piece_whose_line_was_not_written_stays_listed(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self) / "20261204-101000"
        folder.mkdir()
        make_track(folder)
        piece = ("mic", 0, int(30.0 * mn.RATE))
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        transcriber.deferred = [piece]
        transcriber.done["mic"] = piece[2]
        with mock.patch.object(mn.Transcriber, "_transcribe", unsaved_transcribe):
            self.assertTrue(transcriber.step(final=True))
        self.assertEqual(transcriber.failed, [])  # read fine — a normal finish uses the line in memory
        self.assertEqual(len(transcriber.lines), 1)
        rows = json.loads((folder / mn.DEFERRED_FILE).read_text(encoding="utf-8"))
        self.assertEqual(rows, [list(piece)])
        # a crash before the notes: the later saved line does not hide the piece
        (folder / "transcript.jsonl").write_text(json.dumps(
            {"start": 45.0, "end": 60.0, "source": "mic", "text": "later"}) + "\n", encoding="utf-8")
        session = recovered_session(folder, lambda: None, "ro")
        self.assertEqual(session["transcriber"].deferred, [piece])

    def test_09b_a_normal_piece_whose_line_was_not_written_is_listed_too(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        make_track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        with mock.patch.object(mn.Transcriber, "_transcribe", unsaved_transcribe), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)):
            self.assertTrue(transcriber.step())
        self.assertEqual(transcriber.done["mic"], int(30.0 * mn.RATE))
        rows = json.loads((folder / mn.DEFERRED_FILE).read_text(encoding="utf-8"))
        self.assertEqual(rows, [["mic", 0, int(30.0 * mn.RATE)]])

    def test_09b_when_nothing_can_be_written_the_position_stays(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        make_track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        with mock.patch.object(mn.Transcriber, "_transcribe", unsaved_transcribe), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)), \
                mock.patch("luxai.atomic_io.atomic_write_text", side_effect=OSError(28, "No space")):
            for _ in range(4):
                self.assertFalse(transcriber.step())
        self.assertEqual(transcriber.done["mic"], 0)  # a crash now loses nothing: the piece is read again
        self.assertEqual(transcriber.lines, [])        # taken back, so it is not doubled later
        self.assertEqual(transcriber.context["mic"], "")
        self.assertEqual((transcriber.kept, transcriber.deferred), ([], []))


class _Stream:
    """A fake output stream whose start() waits for ``gate`` and then raises (a driver error after the timeout)."""

    def __init__(self, gate, **kwargs):
        self.gate = gate
        self.kwargs = kwargs
        self.closed = self.aborted = False

    def start(self):
        self.gate.wait(30)
        raise OSError("device error")

    def stop(self):
        pass

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


def wait_closed(stream, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not stream.closed:
        time.sleep(0.02)
    return stream.closed


class LateStartErrorTests(unittest.TestCase):
    """#13: a start() that fails after the caller stopped waiting still closes its stream."""

    def test_13_piper_wav_stream_is_closed_after_a_late_start_error(self):
        from luxai import voices
        gate, made = threading.Event(), []
        self.addCleanup(gate.set)

        def make(**kwargs):
            made.append(_Stream(gate, **kwargs))
            return made[-1]
        with mock.patch("sounddevice.OutputStream", make), \
                mock.patch.object(voices._ArrayPlayer, "OPEN_SECONDS", 0.3), \
                mock.patch.object(voices.VoiceManager, "_log"):
            player = voices._ArrayPlayer(np.zeros(160, dtype=np.float32), 16000, voices._cancel_token())
            self.assertFalse(player.start())
            gate.set()
            self.assertTrue(wait_closed(made[0]))
        self.assertTrue(made[0].aborted)

    def test_13_fish_stream_is_closed_after_a_late_start_error(self):
        from luxai import voices
        gate, made = threading.Event(), []
        self.addCleanup(gate.set)

        def make(**kwargs):
            made.append(_Stream(gate, **kwargs))
            return made[-1]
        with mock.patch("sounddevice.RawOutputStream", make), \
                mock.patch.object(voices._PCMStreamPlayer, "OPEN_SECONDS", 0.3):
            player = voices._PCMStreamPlayer(16000, 1.0, voices._cancel_token(), lambda *a: None)
            player._start()
            self.assertTrue(player._aborted.is_set())
            gate.set()
            self.assertTrue(wait_closed(made[0]))

    def test_13_a_start_that_failed_just_as_the_wait_ran_out_is_closed_by_the_caller(self):
        from luxai import voices
        stream = _Stream(threading.Event())
        stream.gate.set()
        released = []

        def bounded(work, seconds, name):  # the helper settled (failed) right after the caller's wait ended
            try:
                work()
            except OSError as error:
                return False, error
            return False, None
        with mock.patch.object(voices, "_run_bounded", bounded):
            result = voices._open_and_start(lambda: stream, 0.1, "test", released.append)
        self.assertEqual(result, (None, None, False))
        self.assertEqual(released, [stream])  # exactly once

    def test_13_an_early_start_error_is_raised_and_the_stream_released_once(self):
        from luxai import voices
        stream = _Stream(threading.Event())
        stream.gate.set()
        released = []
        result = voices._open_and_start(lambda: stream, 2.0, "test", released.append)
        self.assertIsInstance(result[1], OSError)
        self.assertEqual((result[0], result[2]), (None, True))
        self.assertEqual(released, [stream])


if __name__ == "__main__":
    unittest.main()
