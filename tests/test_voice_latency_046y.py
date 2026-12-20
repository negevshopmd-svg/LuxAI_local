"""Local recognition latency guards. No network, microphone or playback hardware."""
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock, patch

import numpy as np

from luxai import early_command, speech_inference as speech, voice, voices
from luxai.fast_intents import quick_reply
from luxai.voice_rules import fix_command_words, recognition_options


class _Backend:
    def __init__(self):
        self.encodes = []
        self.outputs = [("Salut Jarvis", -.1)]
        self.nonzero_tail = False
        self.change_block = False
        self.reject_short = False
        self.detected = 1.0
        self.calls = 0

    def encode(self, features):
        length = features.shape[-1]
        self.encodes.append(length)
        if self.reject_short and length < 3000:
            raise ValueError("unsupported shape")
        return object()

    def transcribe(self, audio, **options):
        self.calls += 1
        features = np.zeros((80, 3000), dtype=np.float32)
        features[:, :95] = 1
        if self.nonzero_tail:
            features[-1, -1] = .1
        if not options["language"]:
            self.encode(features)
        info = SimpleNamespace(language="ro", language_probability=self.detected)

        def generate():
            second = features.copy()
            if self.change_block:
                second[0, 0] = 2
            self.encode(second)
            text, score = self.outputs.pop(0)
            yield SimpleNamespace(text=text, avg_logprob=score)

        return generate(), info


class InferenceTests(unittest.TestCase):
    def setUp(self):
        self.model = speech._command_class(_Backend)()
        self.audio = np.zeros(16000, dtype=np.float32)

    def run_model(self, language="ru", **kw):
        return speech.recognize(self.model, self.audio, recognition_options(language, 1), fast=True, **kw)

    def test_key_vocabulary_is_temporary_and_cannot_replace_an_unrelated_request(self):
        item = voice.VoiceListener.__new__(voice.VoiceListener)
        item.model, item.language, item.beam_size = self.model, "ru", 1
        item.prefix, item.early_accept = "Jarvis", lambda text: False
        item.key_reply_until = float("inf")
        original = recognition_options("ru", 1)["initial_prompt"]
        with patch.object(speech, "recognize", return_value="Энтер.") as decode:
            self.assertEqual(item._recognize(self.audio), "Энтер.")
            self.assertIn("Энтер", decode.call_args.args[2]["initial_prompt"])
            self.assertTrue(item._accepts_early("Энтер."))
        with patch.object(speech, "recognize", side_effect=["Открыть это", "Открой YouTube"]) as decode:
            self.assertEqual(item._recognize(self.audio), "Открой YouTube")
            self.assertEqual(decode.call_args.args[2]["initial_prompt"], original)
        item.key_reply_until = 0
        with patch.object(speech, "recognize", return_value="Привет") as decode:
            self.assertEqual(item._recognize(self.audio), "Привет")
            self.assertEqual(decode.call_args.args[2]["initial_prompt"], original)
            self.assertFalse(item._accepts_early("Энтер."))

    def test_short_extension_commands_end_without_interrupting_longer_requests(self):
        for text in ("Покажи субтитры.", "Arată subtitrările", "Hide live captions",
                     "Начни конспект", "Pornește rezumatul", "Stop meeting notes",
                     "Выключи микрофон в Discord.", "Mute my Discord mic", "Oprește microfonul pe Discord"):
            self.assertTrue(early_command.complete(text), text)
        for text in ("Не показывай субтитры.", "Покажи субтитры потом", "Не начинай конспект",
                     "Как выключить микрофон в Discord?", "Start meeting notes and then",
                     "Arată subtitrările și apoi"):
            self.assertFalse(early_command.complete(text), text)

    def test_similar_verbs_with_opposite_meanings_never_count_as_a_typo(self):
        from luxai.command_registry import _recognition_score
        for requested, saved in (("верни все окна", "сверни все окна"), ("сверни окно", "верни окно"),
                                 ("вернуть все окна", "свернуть все окна")):
            for paraphrases in (True, False):
                score = _recognition_score({"phrases": [saved]}, requested, "Jarvis", 100, paraphrases)
                self.assertEqual(score, 0, (requested, saved))

    def test_recheck_clipped_search_before_correcting_the_verb(self):
        self.model.outputs = [("Надей в интернете неясное слово.", -.2), ("Надей в интернете текст.", -.2)]
        self.assertEqual(fix_command_words(self.run_model()), "Найди в интернете текст.")
        self.assertEqual(self.model.encodes, [800, 3000])
        self.assertEqual(fix_command_words("Надей шапку."), "Надей шапку.")
        self.assertEqual(fix_command_words("Который сейчас-час?"), "Который сейчас час?")
        self.assertEqual(fix_command_words("Напиши который сейчас-час."), "Напиши который сейчас-час.")

    def test_only_padding_trimmed_context_cleared_after_lazy_segments(self):
        self.assertEqual(self.run_model(None), "Salut Jarvis")
        self.assertEqual(self.model.encodes, [800])
        self.assertIsNone(speech._window.get())
        self.model.encode(np.zeros((80, 3000)))
        self.assertEqual(self.model.encodes[-1], 3000)

    def test_different_blocks_are_not_reused_in_auto_mode(self):
        self.model.change_block = True
        self.run_model(None)
        self.assertEqual(self.model.encodes, [800, 800])

    def test_second_pass_on_uncertainty_never_dispatches_first_guess(self):
        self.model.outputs = [("Pornește sunetul", -.5), ("Pornește Steam", -.24)]
        self.assertEqual(self.run_model("ro"), "Pornește Steam")
        self.assertEqual(self.model.encodes, [800, 3000])

    def test_low_language_confidence_rechecks_even_with_good_segment(self):
        self.model.outputs = [("Old", -.1), ("New", -.1)]
        self.model.detected = .50
        self.assertEqual(self.run_model(None), "New")
        self.assertEqual(self.model.encodes, [800, 3000])
        self.assertEqual(self.model.calls, 2)

    def test_no_cropping_of_real_frames_long_audio_or_disabled_mode(self):
        self.model.outputs *= 3
        self.model.nonzero_tail = True
        self.run_model()
        self.model.nonzero_tail = False
        speech.recognize(self.model, self.audio, recognition_options("en", 1), fast=False)
        self.audio = np.zeros(17 * 16000, dtype=np.float32)
        self.run_model()
        self.assertEqual(self.model.encodes, [3000] * 3)

    def test_backend_rejecting_short_shape_falls_back(self):
        self.model.reject_short = True
        self.assertEqual(self.run_model(), "Salut Jarvis")
        self.assertEqual(self.model.encodes, [800, 3000])
        self.assertIsNone(speech._window.get())

    def test_discarded_or_stopped_speculation_does_not_retry(self):
        self.model.outputs = [("Should be discarded", -1.)]
        self.assertEqual(self.run_model(cancelled=lambda: self.model.calls > 0), "")
        self.assertEqual(self.model.encodes, [800])
        self.assertEqual(self.run_model(cancelled=lambda: True), "")
        self.assertEqual(self.model.calls, 1)

    def test_simultaneous_caption_encode_sees_the_full_block(self):
        context = speech._window.set(speech._Window(len(self.audio)))
        try:
            thread = threading.Thread(target=self.model.encode, args=(np.zeros((80, 3000)),))
            thread.start()
            thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(self.model.encodes, [3000])
        finally:
            speech._window.reset(context)


class TurnTests(unittest.TestCase):
    def test_wake_names_and_checks_in_three_languages(self):
        for name in ("Джервис", "Жарис", "Эхо", "Альфа"):
            self.assertTrue(early_command.complete(name + ", сделай громче", prefix="Эхо, Альфа",
                                                   prefix_required=True))
        self.assertFalse(early_command.complete("Сделай громче, Jarvis", prefix_required=True))
        for text, lang in [("Mă auzi?", "ro"), ("Salut, ce mai faci?", "ro"),
                           ("Привет, как ты?", "ru"), ("Ты меня слышишь?", "ru"),
                           ("Hello, are you listening?", "en")]:
            self.assertTrue(quick_reply(text, lang), text)
            self.assertTrue(early_command.complete(text), text)

    def test_short_questions_do_not_include_open_ended_or_compound_speech(self):
        for text in ("Jarvis, что такое фотосинтез?", "What is gravity?", "Cât e ceasul?"):
            self.assertTrue(early_command.short_question(text), text)
        for text in ("Напиши ей, как дела?", "Как дела и", "Cum fac să?", "Can you send a message?",
                     "Turn it up and then", "Как называется", "Расскажи как это работает?"):
            self.assertFalse(early_command.short_question(text), text)
            self.assertFalse(early_command.complete(text), text)

    def test_repairs_only_whole_unambiguous_utterances(self):
        self.assertEqual(fix_command_words("Открой калкулятор."), "Открой калькулятор.")
        self.assertEqual(fix_command_words("Как дело?"), "Как дела?")
        self.assertEqual(fix_command_words("Închide fereasta."), "Închide fereastra.")
        for text in ("Свернись окно.", "Открой калкулятор и напиши", "Скажи как дело?", "Напиши калкулятор"):
            self.assertEqual(fix_command_words(text), text)

    def test_cold_start_keeps_first_phrase_and_waits_for_audio_before_ready(self):
        model = Mock()
        model.transcribe.return_value = ([SimpleNamespace(text="Привет")], None)
        events = []

        class Stream:
            def __init__(self, **options):
                self.feed = options["callback"]

            def __enter__(self):
                events.append("open")
                return self

            def __exit__(self, *_):
                events.append("close")

        stream = Stream(callback=None)

        def factory(**opts):
            stream.feed = opts["callback"]
            return stream

        def load(*_):
            self.assertIn("open", events)
            self.assertNotIn("listening", events)
            for volume in [0.] * 6 + [.04] * 23 + [0.] * 90:
                stream.feed(np.full(480, volume, dtype=np.float32), 480, None, None)
            return model

        with patch.object(voice, "resolve_microphone_device", return_value=(1, {"default_samplerate": 16000})), \
                patch.object(voice.sd, "check_input_settings"), patch.object(voice.sd, "InputStream", factory), \
                patch.object(speech, "load_recognizer", load), \
                patch.object(voice.VoiceListener, "_frame_detected", lambda self, _c, rms, *_: rms > .02):
            listener = voice.VoiceListener(defer_load=True, status_callback=lambda e, _: events.append(e))
            self.assertIsNone(listener.model)
            generator = listener.listen()
            try:
                self.assertEqual(next(generator), "Привет")
            finally:
                generator.close()
        self.assertLess(events.index("open"), events.index("model_ready"))
        self.assertLess(events.index("model_ready"), events.index("listening"))
        self.assertEqual(events[-1], "close")
        self.assertEqual(model.transcribe.call_count, 1)

    def test_mute_during_a_slow_load_releases_the_stream_before_model_completion(self):
        loading = threading.Event()
        release = threading.Event()
        closed = threading.Event()
        errors = []

        def load(*_):
            loading.set()
            release.wait(5)
            return Mock()

        class Stream:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                closed.set()

        def run():
            try:
                list(item.listen())
            except BaseException as exc:
                errors.append(exc)

        with patch.object(voice, "resolve_microphone_device", return_value=(1, {"default_samplerate": 16000})), \
                patch.object(voice.sd, "check_input_settings"), patch.object(voice.sd, "InputStream", return_value=Stream()), \
                patch.object(speech, "load_recognizer", load):
            item = voice.VoiceListener(defer_load=True)
            thread = threading.Thread(target=run)
            thread.start()
            try:
                self.assertTrue(loading.wait(3))
                item.stop()
                self.assertTrue(closed.wait(1))
                self.assertTrue(thread.is_alive())
            finally:
                item.stop()
                release.set()
                thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])

    def test_steady_background_and_quiet_voice_crossing_the_level_gate(self):
        from collections import deque
        room = voice._RoomLevel()
        floor = deque(maxlen=80)
        listener = voice.VoiceListener.__new__(voice.VoiceListener)
        listener.sensitivity = 1.
        vad = SimpleNamespace(is_speech=lambda *_: True)
        chunk = np.zeros(480, dtype=np.float32)
        for level in (0, 0, .012, .012, .012):
            room.update(level, floor)
            self.assertFalse(listener._frame_detected(chunk, level, floor, vad, 16000))
        self.assertTrue(listener._frame_detected(chunk, .03, floor, vad, 16000))
        # A sustained change of the room floor must not keep the listener
        # stuck in speech forever or prevent quiet speech after the fan stops.
        for level in (.025, .00015):
            for _ in range(21):
                room.update(level, floor)
            self.assertFalse(listener._frame_detected(chunk, level, floor, vad, 16000))
        self.assertTrue(listener._frame_detected(chunk, .00055, floor, vad, 16000))

    def test_dictation_does_not_submit_a_partial_command(self):
        model = Mock()
        suspended = threading.Event()
        events = []
        class Stream:
            active = True

            def __init__(self, **options):
                self.feed = options["callback"]

            def __enter__(self):
                for _ in range(24):
                    self.feed(np.full(480, .02, dtype=np.float32), 480, None, None)
                suspended.set()
                self.feed(np.full(480, .3, dtype=np.float32), 480, None, None)
                suspended.clear()
                for _ in range(85):
                    self.feed(np.zeros(480, dtype=np.float32), 480, None, None)
                return self

            def __exit__(self, *_):
                events.append("closed")

        with patch.object(voice, "resolve_microphone_device", return_value=(1, {"default_samplerate": 16000})), \
                patch.object(voice.sd, "check_input_settings"), patch.object(voice.sd, "InputStream", Stream):
            item = voice.VoiceListener(loaded_model=model, suspend_capture=suspended.is_set)
            item.status_callback = lambda e, _: events.append(e)
            # Avoid depending on real-time hardware for an end-of-stream marker.
            def detected(chunk, *args):
                if not np.any(chunk):
                    item.stop()
                return bool(np.any(chunk))
            item._frame_detected = detected
            self.assertEqual(list(item.listen()), [])
        model.transcribe.assert_not_called()
        self.assertIn("closed", events)

    def test_synthesis_does_not_block_microphone(self):
        with patch.object(voices, "playback_active", threading.Event()), \
                patch.object(voices, "barge_in_ready", threading.Event()):
            def preparing(*_, **kwargs):
                self.assertFalse(voices.playback_active.is_set())
                self.assertFalse(voices.barge_in_ready.is_set())
                return True

            with patch.object(voices._manager, "speak", side_effect=preparing):
                self.assertTrue(voices.speak("Test"))
            voices.playback_active.set()
            with patch.object(voices, "_active_stream", object()):
                voices._output_finished()
                self.assertTrue(voices.playback_active.is_set())
            voices._output_finished()
            self.assertFalse(voices.playback_active.is_set())
