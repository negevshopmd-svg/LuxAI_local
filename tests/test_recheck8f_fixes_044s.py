"""0.4.4s: the sixth re-check of the eighth audit (2026-12-04). Each test names the finding it covers."""
from __future__ import annotations

import builtins
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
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


def two_lines_first_lost(self, audio, offset, source):
    """Two lines in one piece: the first cannot be written to transcript.jsonl, the second is written."""
    from luxai import meeting_notes as mn
    real_open, calls = builtins.open, []

    def flaky_open(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise OSError(28, "No space")
        return real_open(*args, **kwargs)
    with mock.patch("builtins.open", flaky_open):
        for start, end, text in ((offset, offset + 3.0, "first"), (offset + 3.0, offset + 6.0, "second")):
            line = mn.Line(start, end, source, text)
            with self._lock:
                self.lines.append(line)
            self.context[source] += " " + text
            self._save_line(line)
    return None


class PositionTests(unittest.TestCase):
    """#09: a recovery goes on from the audio position confirmed on disk, not from the last saved line."""

    def patches(self, *extra):
        from luxai import meeting_notes as mn
        return [mock.patch.object(mn.Transcriber, "_transcribe", two_lines_first_lost),
                mock.patch.object(mn, "voiced", return_value=True),
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)), *extra]

    def run_patched(self, patches, call):
        for patch in patches:
            patch.start()
        try:
            return call()
        finally:
            for patch in reversed(patches):
                patch.stop()

    def test_09_a_half_saved_piece_is_read_again_after_a_crash(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self) / "20261204-110000"
        folder.mkdir()
        make_track(folder)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        self.assertTrue(transcriber._save_position())  # what the recording thread does first
        failing = mock.patch("luxai.atomic_io.atomic_write_text", side_effect=OSError(28, "No space"))
        self.assertFalse(self.run_patched(self.patches(failing), transcriber.step))
        self.assertEqual(transcriber.done["mic"], 0)
        saved = mn.load_lines(folder)
        self.assertEqual([line.text for line in saved], ["second"])  # the second line IS on disk (ends at 6 s)
        # the crash: the recovery starts at 0, not at 6 s, so the first line is not lost
        session = recovered_session(folder, lambda: None, "ro")
        self.assertEqual(session["transcriber"].done["mic"], 0)

    def test_09_a_confirmed_piece_moves_the_position_on_disk(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self) / "20261204-111000"
        folder.mkdir()
        make_track(folder, 60.0)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        transcriber._save_position()
        self.assertTrue(self.run_patched(self.patches(), transcriber.step))
        piece = int(30.0 * mn.RATE)
        self.assertEqual(json.loads((folder / mn.POSITION_FILE).read_text(encoding="utf-8")), {"mic": piece})
        # the first line is listed in deferred.json (kept), so the piece is confirmed and the position moved
        self.assertEqual(json.loads((folder / mn.DEFERRED_FILE).read_text(encoding="utf-8")), [["mic", 0, piece]])
        session = recovered_session(folder, lambda: None, "ro")
        self.assertEqual(session["transcriber"].done["mic"], piece)
        self.assertEqual(session["transcriber"].deferred, [("mic", 0, piece)])

    def test_09_an_unconfirmed_piece_at_the_end_holds_the_position(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        make_track(folder, 40.0)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro")
        failing = mock.patch("luxai.atomic_io.atomic_write_text", side_effect=OSError(28, "No space"))
        self.run_patched(self.patches(failing), lambda: transcriber.finish())
        self.assertEqual(transcriber.done["mic"], int(40.0 * mn.RATE))  # the notes use the lines in memory
        self.assertEqual(transcriber.position["mic"], 0)                # but nothing past the gap is confirmed
        self.assertEqual(len(transcriber.lines), 4)

    def test_09_the_recording_thread_writes_the_position_first(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        transcriber = mn.Transcriber(folder, ["mic"], lambda: None, "ro").start()
        self.addCleanup(transcriber.cancel)
        end = time.monotonic() + 3
        while time.monotonic() < end and not (folder / mn.POSITION_FILE).exists():
            time.sleep(0.02)
        self.assertEqual(json.loads((folder / mn.POSITION_FILE).read_text(encoding="utf-8")), {"mic": 0})

    def test_09_odd_position_values_start_from_the_beginning(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        transcriber = mn.Transcriber(folder, ["mic", "system"], lambda: None, "ro")
        self.assertFalse(transcriber.load_position())  # no file: a recording from before 0.4.4s
        for text in ('{"mic": -5, "system": true}', '{"mic": "x", "system": 1e30}', "[1, 2]", "{broken"):
            (folder / mn.POSITION_FILE).write_text(text, encoding="utf-8")
            self.assertTrue(transcriber.load_position(), text)
            self.assertEqual(transcriber.done, {"mic": 0, "system": 0}, text)
        (folder / mn.POSITION_FILE).write_text('{"mic": 16000, "system": 32000.0}', encoding="utf-8")
        self.assertTrue(transcriber.load_position())
        self.assertEqual(transcriber.done, {"mic": 16000, "system": 32000})
        self.assertEqual(transcriber.position, transcriber.done)


class _Stream:
    def __init__(self):
        self.started = self.closed = False

    def start(self):
        self.started = True

    def close(self):
        self.closed = True


class OpenRaceTests(unittest.TestCase):
    """#13: the caller reads the stream under the same lock that decides who releases it."""

    def test_13_a_stream_started_just_as_the_caller_gives_up_is_released(self):
        from luxai import voices
        stream, released, pending = _Stream(), [], {}
        real_lock = threading.Lock
        main = threading.current_thread()

        class RacingLock:
            """The first time the CALLER takes the lock, the helper opens and starts the stream completely."""

            def __init__(self):
                self.inner = real_lock()

            def __enter__(self):
                work = pending.pop("work", None)
                if work is not None and threading.current_thread() is main:
                    helper = threading.Thread(target=work)
                    helper.start()
                    helper.join(5)
                self.inner.acquire()
                return self

            def __exit__(self, *exc):
                self.inner.release()

            def __getattr__(self, name):  # threading's own use of a Lock (acquire, release, locked…)
                return getattr(self.inner, name)

        def bounded(work, seconds, name):  # the wait runs out before the helper even began
            pending["work"] = work
            return False, None
        with mock.patch.object(voices, "_run_bounded", bounded), \
                mock.patch.object(voices.threading, "Lock", RacingLock):
            result = voices._open_and_start(lambda: stream, 0.1, "test", released.append)
        self.assertEqual(result, (None, None, False))
        self.assertTrue(stream.started)
        self.assertEqual(released, [stream])  # exactly once — by the caller, who saw it settled


if __name__ == "__main__":
    unittest.main()
