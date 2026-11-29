"""0.4.4e: Romanian and English commands measured on 110 new phrases each (tests/command_bench).

Romanian: the old prompt was copied into unclear audio («Vă mulțumesc», «Pornește programul») and favoured
«Pornește» over «Oprește»; the new one gives both verbs of each pair. A result that loops is tried once more
without the prompt.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from luxai import voice_rules  # noqa: E402


class PromptTests(unittest.TestCase):
    def test_romanian_prompt_has_both_verbs_and_no_polite_phrase(self):
        prompt = voice_rules.ROMANIAN_PROMPT
        for word in ("Deschide", "Închide", "Pornește", "Oprește", "mai tare", "mai încet"):
            self.assertIn(word, prompt)
        for copied in ("Mulțumesc", "Salut", "Pornește programul"):
            self.assertNotIn(copied, prompt)
        self.assertEqual(voice_rules.recognition_options("ro", 1)["initial_prompt"], prompt)
        self.assertEqual(voice_rules.recognition_options("ro", 1)["beam_size"], 3)  # beam 1 was worse (measured)

    def test_english_gets_a_short_prompt(self):
        options = voice_rules.recognition_options("en", 1)
        self.assertEqual(options["initial_prompt"], voice_rules.ENGLISH_PROMPT)
        self.assertLess(len(voice_rules.ENGLISH_PROMPT), 120)
        self.assertEqual(options["beam_size"], 1)  # beam 3 was not better and is slower (measured)
        self.assertIsNone(voice_rules.recognition_options("de", 1)["initial_prompt"])

    def test_auto_mode_keeps_its_measured_prompt(self):
        self.assertTrue(voice_rules.AUTO_PROMPT.startswith(voice_rules._ROMANIAN_PROMPT_043))
        self.assertEqual(voice_rules.recognition_options(None, 1)["initial_prompt"], voice_rules.AUTO_PROMPT)


class LoopRetryTests(unittest.TestCase):
    def listener(self, texts, language="ro"):
        from luxai import voice
        item = voice.VoiceListener.__new__(voice.VoiceListener)
        item.language, item.beam_size = language, 1
        calls = []

        def transcribe(audio, **options):
            calls.append(options.get("initial_prompt"))
            return [SimpleNamespace(text=texts[len(calls) - 1])], None
        item.model = SimpleNamespace(transcribe=transcribe)
        return item, calls

    def test_a_loop_is_tried_again_without_the_prompt(self):
        item, calls = self.listener(["Same nd the " * 20, "Salvează fișierul."])
        self.assertEqual(item._recognize(np.zeros(1600, dtype=np.float32)), "Salvează fișierul.")
        self.assertEqual(calls, [voice_rules.ROMANIAN_PROMPT, None])

    def test_a_normal_result_costs_one_pass(self):
        item, calls = self.listener(["Închide fereastra."])
        self.assertEqual(item._recognize(np.zeros(1600, dtype=np.float32)), "Închide fereastra.")
        self.assertEqual(len(calls), 1)

    def test_two_loops_give_nothing(self):
        item, calls = self.listener(["ha " * 20, "ha " * 20])
        self.assertEqual(item._recognize(np.zeros(1600, dtype=np.float32)), "")
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
