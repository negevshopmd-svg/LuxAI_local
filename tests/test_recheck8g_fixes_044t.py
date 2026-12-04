"""0.4.4t: the seventh re-check of the eighth audit (2026-12-04). Each test names the finding it covers."""
from __future__ import annotations

import builtins
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np


def temp_dir(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name) / "20261204-120000"


def make_track(folder: Path, seconds: float = 30.0):
    from luxai import meeting_notes as mn
    folder.mkdir(parents=True, exist_ok=True)
    writer = mn.TrackWriter(folder / "mic.wav", 0.0, clock=lambda: 0.0)
    writer.write(np.full(int(seconds * mn.RATE), 0.1, dtype=np.float32))
    writer.close()


class _Segment:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text
        self.avg_logprob, self.no_speech_prob, self.compression_ratio = -0.2, 0.05, 1.2


class _Model:
    """Two sentences in the piece; ``words`` lets a second reading word them a little differently."""

    def __init__(self, first="Bună ziua tuturor celor prezenți.", second="Începem ședința de astăzi acum."):
        self.first, self.second = first, second

    def transcribe(self, audio, **kwargs):
        return [_Segment(0.0, 3.0, self.first), _Segment(3.0, 6.0, self.second)], None


def first_line_lost(transcriber):
    """transcript.jsonl refuses the first line only."""
    real_open, calls = builtins.open, []

    def flaky_open(*args, **kwargs):
        if str(args[0]).endswith("transcript.jsonl"):
            calls.append(args)
            if len(calls) == 1:
                raise OSError(28, "No space")
        return real_open(*args, **kwargs)
    return mock.patch("builtins.open", flaky_open)


class NoPositionTests(unittest.TestCase):
    """#09: without a confirmed position the recovery reads the tracks again from the beginning."""

    def run_recording_with_refused_files(self, folder):
        """position.json is refused from the start, deferred.json too; the first line is lost, the second saved."""
        from luxai import meeting_notes as mn
        transcriber = mn.Transcriber(folder, ["mic"], lambda: _Model(), "ro")
        with mock.patch("luxai.atomic_io.atomic_write_text", side_effect=OSError(28, "No space")), \
                mock.patch("luxai.live_captions.trustworthy", return_value=True), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch.object(mn, "cut_point", side_effect=lambda audio, final: len(audio)), \
                first_line_lost(transcriber):
            self.assertFalse(transcriber._save_position())  # the first position.json is refused
            self.assertFalse(transcriber.step())            # taken back: deferred.json refused too
        self.assertFalse((folder / mn.POSITION_FILE).exists())
        return transcriber

    def test_09_a_missing_position_starts_again_from_the_beginning(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self)
        make_track(folder)
        self.run_recording_with_refused_files(folder)
        self.assertEqual([line.text for line in mn.load_lines(folder)], ["Începem ședința de astăzi acum."])
        session = recovered_session(folder, lambda: _Model(), "ro")
        self.assertEqual(session["transcriber"].done["mic"], 0)  # not 6 s: the first line is read again
        with mock.patch("luxai.live_captions.trustworthy", return_value=True), \
                mock.patch.object(mn, "voiced", return_value=True):
            self.assertTrue(session["transcriber"].finish())
        lines = mn.merge_lines(mn.load_lines(folder), session["transcriber"].lines)
        self.assertEqual([line.text for line in lines],
                         ["Bună ziua tuturor celor prezenți.", "Începem ședința de astăzi acum."])
        self.assertEqual(session["transcriber"].failed, [])

    def test_09_a_saved_line_read_again_in_other_words_is_not_written_twice(self):
        from luxai import meeting_notes as mn
        from luxai.runtime_meeting import recovered_session
        folder = temp_dir(self)
        make_track(folder)
        (folder / "transcript.jsonl").write_text(json.dumps(
            {"start": 3.0, "end": 6.0, "source": "mic", "text": "Începem ședința de astăzi acum."}) + "\n",
            encoding="utf-8")
        reworded = _Model(second="Începem ședința de astăzi, acum.")  # the second reading has another comma
        session = recovered_session(folder, lambda: reworded, "ro")
        with mock.patch("luxai.live_captions.trustworthy", return_value=True), \
                mock.patch.object(mn, "voiced", return_value=True):
            self.assertTrue(session["transcriber"].finish())
        saved = [line.text for line in mn.load_lines(folder)]
        self.assertEqual(saved, ["Începem ședința de astăzi acum.", "Bună ziua tuturor celor prezenți."])
        lines = mn.merge_lines(mn.load_lines(folder), session["transcriber"].lines)
        self.assertEqual(len(lines), 2)

    def test_09_a_repeated_short_answer_in_a_normal_recording_is_kept(self):
        from luxai import meeting_notes as mn
        transcriber = mn.Transcriber(temp_dir(self), ["mic"], lambda: None, "ro")
        first, again = mn.Line(1.0, 1.5, "mic", "Da."), mn.Line(2.0, 2.5, "mic", "Da.")
        self.assertFalse(transcriber._already_saved(first))  # nothing remembered outside a recovery
        transcriber.remember_saved([first])
        self.assertTrue(transcriber._already_saved(mn.Line(1.2, 1.6, "mic", "da.")))
        self.assertFalse(transcriber._already_saved(mn.Line(1.2, 1.6, "system", "Da.")))  # the other speaker
        self.assertFalse(transcriber._already_saved(mn.Line(9.0, 9.5, "mic", "Da.")))     # much later
        self.assertEqual(len(mn.merge_lines([first, again])), 2)  # the file's own lines are never merged away


if __name__ == "__main__":
    unittest.main()
