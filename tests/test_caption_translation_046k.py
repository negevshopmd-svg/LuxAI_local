"""Regression coverage for multilingual offline translation and browser playback."""
from collections import OrderedDict
import json
from pathlib import Path
import shutil
import subprocess
import threading
from types import SimpleNamespace as NS
import unittest
from unittest import mock

import numpy as np
from PySide6.QtWidgets import QApplication

from luxai import chat_translate, early_command, film_captions as fc, offline_translate as ot
from luxai import live_captions as lc
from luxai.extensions_runtime import ExtensionsRuntime
from luxai.translation import CaptionTranslator


class LanguageTests(unittest.TestCase):
    def test_languages_and_scripts(self):
        for source, text in {
            "uk": "Що ти робиш сьогодні ввечері?", "ja": "明日の朝、電車が出発します。",
            "zh": "火车明天早上出发。", "ko": "기차는 내일 아침에 출발합니다.",
            "ro": "Nu am timp", "fr": "Le train partira demain matin.",
            "ar": "يغادر القطار صباح الغد.", "hi": "ट्रेन कल सुबह रवाना होगी।",
            "tr": "Tren yarın sabah kalkacak.", "nl": "De trein vertrekt morgenochtend.",
        }.items():
            with self.subTest(source=source):
                self.assertEqual(ot.source_language(text), source)
                self.assertTrue(ot.supports(source, "en"))
        self.assertFalse(ot.supports("eng_Latn", "en"))
        self.assertFalse(ot.supports("ru-RU", "ru"))
        self.assertTrue(ot.supports("zh-Hant", "ro"))
        self.assertEqual(ot.CODES[ot.source_code("zh-TW")], "zho_Hant")
        self.assertEqual(ot.CODES[ot.source_code("pt-BR")], "por_Latn")
        self.assertEqual(ot._pieces("今日です。明日は？"), ["今日です。", "明日は？"])

    @unittest.skipUnless(ot.installed(), "translator not installed")
    def test_all_source_tags_are_real_model_tokens(self):
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(ot.model_dir() / "tokenizer.json"))
        tags = {tag for tag in tokenizer.get_added_tokens_decoder().values() if "_" in tag.content}
        self.assertEqual(set(ot.CODES.values()), {tag.content for tag in tags})

    def test_short_ambiguous_phrases(self):
        self.assertEqual(ot._short_answer("Так!", "ro", "uk"), "Da!")
        self.assertIsNone(ot._short_answer("Так!", "ro", "ru"))
        self.assertIsNone(ot._short_answer("Da.", "en", "de"))

    def test_cache_groups_duplicates_and_separates_languages(self):
        model = ot.OfflineTranslator.__new__(ot.OfflineTranslator)
        model._run, model._cache = threading.Lock(), OrderedDict()
        model.tokenizer = mock.Mock()
        model.tokenizer.encode.return_value.tokens = ["▁Hallo"]
        model.tokenizer.decode.side_effect = ["Salut", "Altă limbă", "Hi"]
        model.translator = mock.Mock()
        model.translator.translate_batch.return_value = [NS(hypotheses=[["ron_Latn", "▁Salut"]])]
        self.assertEqual(model.translate_many(["Hallo Welt", "Hallo Welt", "Ja!"], "de", "ro"),
                         ["Salut", "Salut", "Da!"])
        self.assertEqual(model.translate("Hallo Welt", "de", "ro"), "Salut")
        self.assertEqual(model.translate("Hallo Welt", "nl", "ro"), "Altă limbă")
        self.assertEqual(model.translate("Hallo Welt", "de", "en"), "Hi")
        self.assertEqual(model.translator.translate_batch.call_count, 3)
        self.assertEqual(len(model.translator.translate_batch.call_args_list[0].args[0]), 1)

    def test_first_line_uses_spoken_language_not_a_cyrillic_guess(self):
        with mock.patch("luxai.translation.translate_offline", return_value="Да") as translate:
            self.assertEqual(CaptionTranslator("ru")("Так.", "uk"), "Да")
            self.assertEqual(CaptionTranslator("ru")("Да.", "ru"), "")
            translate.assert_called_once_with("Так.", "ru", "uk")

    def test_video_translation_command_is_unambiguous(self):
        for text, target in [("Jarvis, tradu videoul în română", "ro"), ("переводи видео на русский", "ru"),
                             ("translate the video to English", "en"), ("poti sa traduci clipul in rusa", "ru")]:
            self.assertEqual(chat_translate.caption_request(text), target)
            self.assertTrue(early_command.complete(text))
        for text in ('translate "video" to English', "tradu în română un film", "переведи видео на русский и потом"):
            self.assertFalse(chat_translate.caption_request(text))


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.clock = fc.PlayerClock()
        self.clock.update(0, True, preroll=True)
        self.timeline = fc.CueTimeline()

    def test_split_and_rejoin_only_at_word_times(self):
        words = [NS(word=" " + item, start=i, end=i + .8) for i, item in enumerate("First sentence. The next one.".split())]
        pieces = [NS(text="First sentence. The", words=words[:3]), NS(text="next one.", words=words[3:])]
        results = list(fc._word_phrases(pieces))
        self.assertEqual([(text, start, end) for text, _, start, end in results],
                         [("First sentence.", 0, 1.8), ("The next one.", 2, 4.8)])

    def test_new_language_after_a_seek_and_no_old_prompt(self):
        model = mock.Mock()
        line = NS(text="Un exemplu.", start=0, end=1, words=[])
        model.transcribe.side_effect = [([line], NS(language=lang, language_probability=.98)) for lang in ("ro", "de")]
        translated = []
        worker = fc.FilmTranscriber([], "", self.clock, self.timeline, lambda: model,
                                    translate=lambda t, lang: translated.append(lang) or t)
        audio = np.zeros(48000, dtype=np.float32)
        worker._prepare_audio(model, audio, 0, 0, 3, True)
        self.clock.update(125, True)
        worker._prepare_audio(model, audio, 125, 125, 128, True)
        self.assertEqual(translated, ["ro", "de"])
        self.assertIsNone(model.transcribe.call_args.kwargs["initial_prompt"])

    def test_longer_first_window_and_fast_fallback(self):
        fast, precise = object(), object()
        worker = fc.BufferedFilmTranscriber([], "", self.clock, self.timeline, lambda: precise,
                                            translate=CaptionTranslator("ro"), fast_model_provider=lambda: fast)
        worker.precise_opening = True
        self.assertGreater(worker._opening_window(8), fc.OPENING_RESERVE_SECONDS)
        self.assertIs(worker._select_model({}, True, 0, 0), precise)
        worker.precise_opening = True
        worker.model_provider = mock.Mock(side_effect=OSError)
        self.assertIs(worker._select_model({}, True, 0, 0), fast)
        self.clock.update(60, True, preroll=True)
        self.assertIs(worker._select_model({}, True, 60, 60), fast)

    def test_track_uses_subtitle_times_and_skips_repeated_packets(self):
        call = mock.Mock(side_effect=lambda text, source: "RO " + text)
        call.many = None
        worker = fc.TrackTranscriber([], "", self.clock, self.timeline, None, translate=call)
        lines = [(1, 4, "First"), (5, 8, "Second")]
        worker._prepare_track("en", lines)
        worker._prepare_track("en", lines)
        self.assertEqual(call.call_count, 2)
        self.assertEqual(self.timeline.lines_at(0), [])
        self.assertEqual(self.timeline.lines_at(5)[-1].translation, "RO Second")
        self.assertFalse(self.timeline.is_covered(8.2))

    def test_rejects_untrusted_tracks(self):
        def report(cues, **kw):
            data = dict(page="https://example.org", time=2, duration=80, active=True,
                        track=dict(language="en-US", cues=cues))
            return fc.parse_report(json.dumps(dict(data, **kw)).encode())
        lines = [[2, 4, "Hello"]]
        self.assertEqual(report(lines)["track"], ("en", [(2, 4, "Hello")]))
        for opts in ({"active": False}, {"visible": False}, {"duration": 0}):
            self.assertNotIn("track", report(lines, **opts))
        for cues in (lines * 41, [[2, float("nan"), "bad"]], [[0, 5, "x" * 401]], [[0, 70, "x"]], [[2, 3, []]]):
            self.assertNotIn("track", report(cues))

    def test_periodic_live_check_does_not_repeat_the_encoder(self):
        engine = lc.CaptionEngine(None, None, None, None)
        engine._confident, engine.detected = True, "it"
        engine._speech_since_detect = lc.REDETECT_SECONDS + 1
        model = mock.Mock()
        model.transcribe.return_value = ([], NS(language="it", language_probability=1.0))
        with mock.patch("luxai.dictation.voiced_seconds", return_value=1.8):
            engine._transcribe(model, np.ones(32000, dtype=np.float32))
        model.detect_language.assert_not_called()
        self.assertIsNone(model.transcribe.call_args.kwargs["language"])


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.runtime = ExtensionsRuntime(NS(cfg={"language": "ro"}, online_planner=None, tray_icon=None))
        self.addCleanup(self.runtime.deleteLater)
        self.report = dict(tab=2, frame=0, doc="x", session=1, page="https://example.org/video",
                           active=True, visible=True, time=0, duration=120, rate=2, paused=False)

    def test_uses_real_time_at_double_speed(self):
        tl = fc.CueTimeline()
        worker = NS(stopped=False, ahead_seconds=60, audio_range=(0, 55), video_duration=120)
        self.runtime._film = (self.runtime._film_key(self.report), fc.PlayerClock(), tl, worker)
        tl.add([fc.Cue(1, 2, "First")], 0, 3)
        self.assertTrue(self.runtime._browser_underrun(self.report))
        tl.add([], 3, 14)
        self.assertFalse(self.runtime._browser_opening_ready(self.report))
        tl.add([], 14, 25)
        self.assertTrue(self.runtime._browser_opening_ready(self.report))

    def test_browser_audio_survives_a_failed_http_open(self):
        self.runtime.captions_visible = True
        self.runtime._film_bridge = object()
        self.runtime._film_failed(self.runtime._film_key(self.report))
        with mock.patch.object(fc.BufferedFilmTranscriber, "start"):
            self.runtime._on_film_report(dict(self.report, buffer=("webm", 1, 0, b"test")))
            self.assertIsInstance(self.runtime._film[3], fc.BufferedFilmTranscriber)
            self.runtime._drop_film()

    def test_session_translation_does_not_require_online_planner(self):
        with mock.patch.object(self.runtime, "show_captions", return_value="on"), \
                mock.patch.object(ot, "installed", return_value=True):
            self.assertEqual(self.runtime.handle_text_request("tradu videoul in romana"), "on")
            self.assertTrue(self.runtime._captions_translate_only())
            self.assertEqual(self.runtime._caption_target(), "ro")
            self.runtime.hide_captions()
            self.assertIsNone(self.runtime._caption_session_target)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_extension_recovery_and_native_tracks(self):
        subprocess.run(["node", str(Path(__file__).parent / "js" / "film_recovery.js")], check=True, timeout=15)
