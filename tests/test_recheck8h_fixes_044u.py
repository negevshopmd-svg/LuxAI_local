"""0.4.4u: the eighth re-check of the eighth audit (2026-12-04). Each test names the finding it covers."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np


def temp_dir(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    path = Path(folder.name) / "20261204-130000"
    path.mkdir()
    return path


def make_track(folder: Path, seconds: float = 30.0):
    from luxai import meeting_notes as mn
    writer = mn.TrackWriter(folder / "mic.wav", 0.0, clock=lambda: 0.0)
    writer.write(np.full(int(seconds * mn.RATE), 0.1, dtype=np.float32))
    writer.close()


class _Segment:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text
        self.avg_logprob, self.no_speech_prob, self.compression_ratio = -0.2, 0.05, 1.2


class _Model:
    def __init__(self, *segments):
        self.segments = segments

    def transcribe(self, audio, **kwargs):
        return [_Segment(*segment) for segment in self.segments], None


def recover(case, folder, model):
    from luxai import meeting_notes as mn
    from luxai.runtime_meeting import recovered_session
    session = recovered_session(folder, lambda: model, "ro")
    with mock.patch("luxai.live_captions.trustworthy", return_value=True), \
            mock.patch.object(mn, "voiced", return_value=True):
        case.assertTrue(session["transcriber"].finish())
    return [line.text for line in mn.merge_lines(mn.load_lines(folder), session["transcriber"].lines)]


class SameReadingTests(unittest.TestCase):
    """#09: a line read again is the same only when the times overlap and the words are the same."""

    def line(self, start, end, text, source="mic"):
        from luxai import meeting_notes as mn
        return mn.Line(start, end, source, text)

    def test_09_another_number_is_another_line(self):
        from luxai.meeting_notes import same_reading
        twelve, twenty = self.line(0.0, 2.0, "Trebuie livrate 12 cutii."), self.line(2.5, 4.5, "Trebuie livrate 20 cutii.")
        self.assertFalse(same_reading(twelve, twenty))  # 96 % alike, but another quantity and no overlap
        self.assertFalse(same_reading(twelve, self.line(0.0, 2.0, "Trebuie livrate 20 cutii.")))  # even at one time
        self.assertFalse(same_reading(self.line(0.0, 2.0, "Semnăm contractul."),
                                      self.line(0.0, 2.0, "Nu semnăm contractul.")))

    def test_09_the_same_words_at_the_same_time_are_one_line(self):
        from luxai.meeting_notes import same_reading
        saved = self.line(3.0, 6.0, "Începem ședința de astăzi acum.")
        self.assertTrue(same_reading(saved, self.line(3.2, 6.1, "începem ședința de astăzi, acum")))
        self.assertFalse(same_reading(saved, self.line(7.0, 9.0, "Începem ședința de astăzi acum.")))  # later: said again
        self.assertTrue(same_reading(saved, self.line(4.0, 4.0, "Începem ședința de astăzi acum.")))   # a point inside

    def test_09_a_recovery_keeps_both_quantities(self):
        folder = temp_dir(self)
        make_track(folder)
        (folder / "transcript.jsonl").write_text(json.dumps(
            {"start": 2.5, "end": 4.5, "source": "mic", "text": "Trebuie livrate 20 cutii."}) + "\n", encoding="utf-8")
        model = _Model((0.0, 2.0, "Trebuie livrate 12 cutii."), (2.5, 4.5, "Trebuie livrate 20 cutii."))
        self.assertEqual(recover(self, folder, model), ["Trebuie livrate 12 cutii.", "Trebuie livrate 20 cutii."])


class FiniteTimeTests(unittest.TestCase):
    """#09: times that are not finite numbers in transcript.jsonl are left out instead of stopping the recovery."""

    def test_09_odd_times_are_left_out(self):
        from luxai import meeting_notes as mn
        folder = temp_dir(self)
        rows = ['{"start": 1e400, "end": 2, "source": "mic", "text": "inf"}',
                '{"start": NaN, "end": 2, "source": "mic", "text": "nan"}',
                '{"start": ' + "9" * 400 + ', "end": 2, "source": "mic", "text": "huge int"}',
                '{"start": -4, "end": 2, "source": "mic", "text": "negative"}',
                '{"start": 5, "end": Infinity, "source": "mic", "text": "open end"}',
                '{"start": 7, "end": 3, "source": "mic", "text": "end before start"}',
                '{"start": 1, "end": 2, "source": "mic", "text": "fine"}']
        (folder / "transcript.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
        lines = mn.load_lines(folder)
        self.assertEqual([line.text for line in lines], ["end before start", "fine"])
        self.assertEqual((lines[0].start, lines[0].end), (7.0, 7.0))

    def test_09_a_damaged_transcript_does_not_stop_the_recovery(self):
        folder = temp_dir(self)
        make_track(folder)
        (folder / "transcript.jsonl").write_text(
            '{"start": 1e400, "end": 1e400, "source": "mic", "text": "broken"}\n'
            '{"start": 0.0, "end": 2.0, "source": "mic", "text": "Bună ziua."}\n', encoding="utf-8")
        texts = recover(self, folder, _Model((0.0, 2.0, "Bună ziua."), (3.0, 5.0, "Începem.")))
        self.assertEqual(texts, ["Bună ziua.", "Începem."])

    def test_09_remember_saved_skips_lines_built_in_memory_with_odd_times(self):
        from luxai import meeting_notes as mn
        transcriber = mn.Transcriber(temp_dir(self), ["mic"], lambda: None, "ro")
        transcriber.remember_saved([mn.Line(float("inf"), float("inf"), "mic", "x"), mn.Line(1.0, 2.0, "mic", "y")])
        self.assertTrue(transcriber._already_saved(mn.Line(1.0, 2.0, "mic", "y")))
        self.assertFalse(transcriber._already_saved(mn.Line(float("nan"), 1.0, "mic", "y")))


if __name__ == "__main__":
    unittest.main()
