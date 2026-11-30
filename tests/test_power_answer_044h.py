"""0.4.4h: «Поставь виндовс в спящий режим» → «Do you want Windows to sleep?» → «Да» asked the same question forever.

Two causes: the phrase (verb «поставь», word «виндовс») was not a direct system command, and a «yes» to the power
question did not authorize that action — the policy re-read the original wording and asked again. Windows is
fully mocked here: nothing really sleeps.
"""
from __future__ import annotations

import contextlib
import unittest
from unittest import mock

from luxai import local_shell
from luxai.desktop_agent import DesktopRuntime
from luxai.task_intents import system_request


def runtime_for(goal, language="ru"):
    planner = mock.Mock()
    planner.enabled.return_value = False
    return DesktopRuntime(goal, planner, {"response_language": language})


@contextlib.contextmanager
def fake_windows():
    fake_ctypes = mock.Mock()
    fake_ctypes.windll.powrprof.SetSuspendState.return_value = 1
    with mock.patch.object(local_shell, "ctypes", fake_ctypes), \
            mock.patch.object(local_shell, "_shutdown_privilege", contextlib.nullcontext), \
            mock.patch.object(local_shell.sys, "platform", "win32"):
        yield fake_ctypes.windll.powrprof.SetSuspendState


class PhraseTests(unittest.TestCase):
    def test_windows_words_are_the_computer(self):
        for phrase in ("Поставь виндовс в спящий режим", "переведи винду в спящий режим", "put Windows to sleep",
                       "переведи компьютер в спящий режим"):
            self.assertEqual(system_request(phrase), {"action": "sleep"}, phrase)
        for phrase in ("поставь будильник", "что такое спящий режим виндовс"):
            self.assertIsNone(system_request(phrase), phrase)

    def test_policy_reads_windows_as_the_computer(self):
        self.assertTrue(local_shell._power_intent("Поставь виндовс в спящий режим", "sleep"))
        self.assertTrue(local_shell._power_intent("put Windows to sleep", "sleep"))
        self.assertFalse(local_shell._power_intent("не переводи виндовс в спящий режим", "sleep"))
        self.assertFalse(local_shell._power_intent("что такое спящий режим виндовс", "sleep"))


class AnswerTests(unittest.TestCase):
    def test_yes_runs_the_asked_power_action_once(self):
        runtime = runtime_for("Пусть всё уснёт")  # not clear enough: Jarvis must ask
        with fake_windows() as suspend:
            asked = runtime("desktop_action", {"action": "sleep"}, {})
            self.assertEqual(asked.question, "Точно перевести компьютер в спящий режим? Ответьте «да».")
            suspend.assert_not_called()
            runtime.apply_answer("Да")
            self.assertEqual(runtime.resume_tool["arguments"], {"action": "sleep"})
            done = runtime("desktop_action", {"action": "sleep"}, {})
        self.assertFalse(done.question)
        suspend.assert_called_once()

    def test_no_or_other_words_do_not_authorize(self):
        for answer in ("нет", "подожди", "yes please shut down"):
            runtime = runtime_for("Пусть всё уснёт")
            with fake_windows() as suspend:
                runtime("desktop_action", {"action": "sleep"}, {})
                runtime.apply_answer(answer)
                again = runtime("desktop_action", {"action": "sleep"}, {})
            self.assertTrue(again.question, answer)
            suspend.assert_not_called()

    def test_yes_authorizes_only_the_action_asked_about(self):
        runtime = runtime_for("Пусть всё уснёт")
        with fake_windows():
            runtime("desktop_action", {"action": "sleep"}, {})
            runtime.apply_answer("да")
            with mock.patch.object(local_shell, "_request_shutdown", return_value=(True, 0)) as shutdown:
                other = runtime("desktop_action", {"action": "shutdown"}, {})
        self.assertTrue(other.question)
        shutdown.assert_not_called()

    def test_question_is_in_the_user_language(self):
        for language, text in (("en", "Should I put the computer to sleep? Answer “yes”."),
                               ("ro", "Sigur pun calculatorul în repaus? Răspunde „da”.")):
            runtime = runtime_for("zzz", language)
            with fake_windows():
                self.assertEqual(runtime("desktop_action", {"action": "sleep"}, {}).question, text)


if __name__ == "__main__":
    unittest.main()
