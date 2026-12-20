"""Spoken delayed key requests, with a virtual clock and no keyboard input."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QWidget

from luxai import delayed_keys as keys, ui_delayed_key as ui
from luxai.early_command import complete
from luxai.timers import parse_request as timer_request
from luxai.voice_actions import parse_action
from luxai.window_requests import RequestMixin


class ParseTests(unittest.TestCase):
    def test_example_both_orders_and_languages(self):
        for phrase in (
            "Через 20 минут нажми Enter.", "Нажми на клавишу энтер через двадцать минут!",
            "Через 20 минут нажми на кнопку Enter.",
            "Джарвис, через 20 минут, нажми ввод", "Альфа, через 20 мин. нажми кнопку ентер.",
            "In twenty minutes, press the Enter key.", "Press Enter after 20 minutes",
            "Apasă Enter peste 20 de minute.", "După douăzeci de minute apasă tasta Enter",
            "In 20 de minute apasa tasta enter", "În 20 de minute, apasă Enter.",
        ):
            self.assertEqual(keys.parse_request(phrase, "Alfa, Альфа"), keys.KeyRequest("press", "enter", 1200), phrase)
        self.assertTrue(complete("Через 20 минут нажми Enter."))
        self.assertFalse(complete("Через 20 минут нажми"))
        self.assertFalse(complete("Press in 20 minutes"))

    def test_other_single_keys_compound_times_and_cancellation(self):
        for phrase, key, seconds in (
            ("Через минуту нажми пробел", "space", 60), ("Через полчаса нажми F5", "f5", 1800),
            ("Press Escape in 1 minute and 20 seconds", "esc", 80), ("Через 1,5 минуты нажми Q", "q", 90),
            ("Apasă retur peste 10 secunde", "enter", 10), ("Press tab after half an hour", "tab", 1800),
        ):
            self.assertEqual(keys.parse_request(phrase), keys.KeyRequest("press", key, seconds), phrase)
        for phrase in ("Отмени нажатие", "Anulează apăsarea", "Cancel key press"):
            self.assertEqual(keys.parse_request(phrase), keys.KeyRequest("cancel"))
        self.assertEqual(keys.parse_request("Когда нажмёшь Enter?"), keys.KeyRequest("status", "enter"))
        self.assertEqual(keys.parse_request("Отмени нажатие энтер"), keys.KeyRequest("cancel", "enter"))

    def test_no_lost_negatives_invalid_times_or_chains(self):
        for phrase in (
            "Через 0 минут нажми Enter", "Через 0 минуту нажми Enter", "Через -1 минуту нажми Enter",
            "Через 3 минуты не нажми Enter", "Через 10000 часов нажми Enter",
            "Через 1 минуту нажми Enter, потом нажми Tab", "Через 20 минут нажми ctrl+v",
            "In 10 seconds press XYZ", "Press Enter in 20", "Press enter after two minutes and run a script",
            "Через 20 минут нажми enter два раза", "Press Enter in 1 hour -5 minutes",
        ):
            self.assertEqual(keys.parse_request(phrase), keys.KeyRequest("invalid"), phrase)

    def test_reminders_messages_and_immediate_keys_keep_their_routes(self):
        for phrase in ("Нажми Enter", "Нажми Q", "Remind me in 20 minutes to press Enter",
                       "Напомни через 20 минут нажми Enter", "Напиши через 20 минут нажми Enter",
                       "Open Chrome", "Press Q in Chrome", "In Excel press enter", "Включи таймер на 20 минут", "Как нажать Enter через 20 минут?"):
            self.assertIsNone(keys.parse_request(phrase), phrase)
        self.assertEqual(timer_request("Напомни через 20 минут нажми Enter").seconds, 1200)
        self.assertEqual(parse_action("press Escape")["target"], "esc")
        self.assertEqual(parse_action("press QWER")["action"], "key_sequence")


class DispatchTests(unittest.TestCase):
    def test_focus_and_modifier_guard_before_the_existing_keyboard_executor(self):
        target = keys.Target(51, 3, "Document")
        with patch("luxai.screen_interact._foreground_hwnd", return_value=51) as foreground, \
                patch("luxai.screen_interact._valid_external_window", return_value=(3, "Document")) as valid, \
                patch("luxai.dictation.modifiers_held", return_value=False) as held, \
                patch("luxai.desktop_actions.execute_desktop_step") as send:
            self.assertTrue(keys.send_once(target, "enter"))
            send.assert_called_once()
            self.assertEqual(send.call_args.args[0]["action"], "press_enter")
            send.reset_mock()
            for other in ((4, "Document"), (3, "Other tab")):
                valid.return_value = other
                self.assertFalse(keys.send_once(target, "enter"))
            valid.return_value = (3, "Document")
            held.return_value = True
            self.assertFalse(keys.send_once(target, "enter"))
            held.return_value = False
            self.assertFalse(keys.send_once(target, "ctrl+v"))
            foreground.side_effect = [51, 52]
            self.assertFalse(keys.send_once(target, "enter"))
            send.assert_not_called()

    def test_chat_uses_the_last_external_window_only_when_jarvis_is_active(self):
        host = SimpleNamespace(isActiveWindow=Mock(return_value=True), _last_external_hwnd=44)
        with patch("luxai.screen_interact._foreground_hwnd", return_value=55), \
                patch("luxai.screen_interact._valid_external_window", return_value=(3, "Editor")):
            self.assertEqual(keys.target_for_request(host).hwnd, 44)
            host.isActiveWindow.return_value = False
            self.assertEqual(keys.target_for_request(host).hwnd, 55)


class CountdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.host = SimpleNamespace(isActiveWindow=Mock(return_value=False), _closed=False, dictation_active=False,
                                    pending_confirmation_dialog=None, append_message=Mock(), mic_status=Mock(),
                                    confirm_action=Mock(return_value=True),
                                    command_registry=SimpleNamespace(disabled_match=Mock(return_value=False),
                                                                   match=Mock(return_value=None)),
                                    cfg={"language": "ru", "tts_enabled": False})
        self.parent = QWidget()
        self.addCleanup(self.parent.deleteLater)
        self.bar = self.host.delayed_key = ui.DelayedKeyBar(self.host, self.parent)
        self.addCleanup(self.bar.clear)
        self.target = keys.Target(44, 15, "Editor")
        self.enterContext(patch.object(keys, "target_for_request", return_value=self.target))
        self.send = self.enterContext(patch.object(keys, "send_once", return_value=True))
        self.now = 0.
        self.enterContext(patch.object(ui, "time", SimpleNamespace(
            monotonic=lambda: self.now, time=lambda: 10000 + self.now)))
        self.request = keys.parse_request("Через 20 минут нажми Enter.")

    def test_full_example_no_early_or_double_dispatch(self):
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Через 20 минут нажми Enter."))
        self.assertEqual(self.bar.remaining.text(), "20:00")
        self.assertIn("20 минут", self.host.append_message.call_args.args[1])
        self.assertFalse(self.bar.isHidden())
        self.now = 1199.99
        self.bar._tick()
        self.send.assert_not_called()
        self.assertEqual(self.bar.remaining.text(), "00:01")
        self.now = 1200.
        self.bar._tick()
        self.bar._tick()
        self.send.assert_called_once_with(self.target, "enter")
        self.assertTrue(self.bar.isHidden())
        self.assertFalse(self.bar._timer.isActive())

    def test_cancellation_status_conflicting_request_and_button(self):
        self.assertIn("20 de minute", self.bar.handle(self.request, "ro"))
        self.now = 20
        self.assertIn("19:40", self.bar.handle(keys.KeyRequest("status"), "ro"))
        self.bar.handle(keys.KeyRequest("press", "space", 5), "ro")
        self.assertEqual(self.bar.key, "enter")
        self.bar.handle(keys.KeyRequest("cancel", "space"), "en")
        self.assertIsNotNone(self.bar.target)
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Отмени нажатие"))
        self.assertIsNone(self.bar.target)
        self.bar.handle(self.request, "en")
        self.bar.cancel_button.click()
        self.now = 1300
        self.bar._tick()
        self.send.assert_not_called()

    def test_fused_or_missing_key_needs_one_explicit_answer(self):
        for text in ("Через 20 минут нажмите.", "Нажми это через двадцать минут", "Press in 20 minutes"):
            self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, text))
            self.assertIsNone(self.bar.target)
            self.assertFalse(self.bar._timer.isActive())
            self.assertIn("Какую клавишу", self.host.append_message.call_args.args[1])
            self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Энтер."))
            self.assertEqual(self.bar.key, "enter")
            self.assertEqual(self.bar.remaining.text(), "20:00")
            self.bar.clear()
        self.send.assert_not_called()

    def test_clarification_does_not_capture_an_unrelated_or_late_reply(self):
        ask = keys.parse_request("Через 20 минут нажмите")
        self.bar.handle(ask, "ru")
        self.assertFalse(RequestMixin._dispatch_delayed_key(self.host, "Как дела?"))
        self.assertIsNone(self.bar.question)
        self.assertFalse(RequestMixin._dispatch_delayed_key(self.host, "Enter"))
        self.bar.handle(ask, "ru")
        self.host._remote_text_replies = []
        self.assertFalse(RequestMixin._dispatch_delayed_key(self.host, "Enter"))
        self.host._remote_text_replies = None
        self.now = 40.
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Enter"))
        self.assertIn("истекло", self.host.append_message.call_args.args[1])
        self.bar.handle(ask, "ru")
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Отмена"))
        self.assertIsNone(self.bar.question)
        self.assertIsNone(self.bar.target)
        self.send.assert_not_called()

    def test_choices_and_voice_reply_keep_the_original_destination(self):
        listener = SimpleNamespace(key_reply_until=0.)
        self.host.worker = SimpleNamespace(listener=listener)
        for key in ("enter", "space", "esc", "tab"):
            self.bar.handle(keys.parse_request("Через 20 минут нажмите"), "ru")
            self.assertFalse(self.bar.isHidden())
            self.assertTrue(self.bar._expiry.isActive())
            self.assertEqual(listener.key_reply_until, 30.)
            with patch.object(keys, "target_for_request", side_effect=AssertionError("retargeted")):
                if key == "tab":
                    RequestMixin._dispatch_delayed_key(self.host, "Клавиша Таб")
                else:
                    self.bar.choices[key].click()
            self.assertEqual((self.bar.key, self.bar.target), (key, self.target))
            self.assertTrue(all(b.isHidden() for b in self.bar.choices.values()))
            self.assertFalse(self.bar._expiry.isActive())
            self.assertEqual(listener.key_reply_until, 0.)
            self.bar.clear()
        self.send.assert_not_called()

    def test_clarification_cancellation_and_timeout_clear_voice_context(self):
        listener = SimpleNamespace(key_reply_until=0.)
        self.host.worker = SimpleNamespace(listener=listener)
        for decline in ("Нет", "Nu", "No", None, "button"):
            self.bar.handle(keys.parse_request("Через 20 минут нажмите"), "ru")
            if decline == "button":
                self.bar.cancel_button.click()
            elif decline:
                self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, decline))
            else:
                self.bar._expire_question()
            self.assertEqual(listener.key_reply_until, 0.)
            self.assertIsNone(self.bar.question)
            self.assertTrue(self.bar.isHidden())
            self.assertFalse(self.bar._expiry.isActive())
            self.bar._choose("enter")
            self.assertIsNone(self.bar.target)
        self.send.assert_not_called()

    def test_telegram_and_disabled_commands_cannot_schedule_input(self):
        self.host._remote_text_replies = []
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Press Enter in 20 minutes"))
        self.assertIsNone(self.bar.target)
        self.host._remote_text_replies = None
        self.host.command_registry.disabled_match.return_value = True
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Press Enter in 20 minutes"))
        self.assertIsNone(self.bar.target)

    def test_confirmation_precedes_countdown_and_uses_the_selected_window(self):
        self.host.cfg["permission_mode"] = "ask"
        self.host.confirm_action.return_value = False
        self.assertTrue(RequestMixin._dispatch_delayed_key(self.host, "Через 20 минут нажми Enter."))
        question = self.host.confirm_action.call_args.args[0]
        for part in ("Enter", "20 минут", "Editor"):
            self.assertIn(part, question)
        self.assertIsNone(self.bar.target)
        self.assertFalse(self.bar._timer.isActive())
        self.host.pending_confirmation_dialog = object()
        self.bar.handle(self.request, "ru")
        self.host.confirm_action.assert_called_once()
        self.host.pending_confirmation_dialog = None

        def accept(description):
            self.assertIsNone(self.bar.target)
            self.now += 10
            return True

        self.host.confirm_action.side_effect = accept
        self.bar.handle(self.request, "ru")
        self.now = 1200
        self.bar._tick()
        self.send.assert_not_called()
        self.now = 1210
        self.bar._tick()
        self.send.assert_called_once_with(self.target, "enter")

    def test_stricter_permission_during_countdown_prevents_input(self):
        self.bar.handle(self.request, "en")
        self.host.cfg["permission_mode"] = "ask"
        self.now = 1200
        self.bar._tick()
        self.send.assert_not_called()
        self.assertIsNone(self.bar.target)
        self.assertIn("Confirmation", self.host.append_message.call_args.args[1])

    def test_sleep_close_pending_confirmation_and_own_window_never_send(self):
        for reason in ("late", "close", "confirmation", "own", "dictation"):
            self.host._closed = False
            self.host.pending_confirmation_dialog = None
            self.host.isActiveWindow.return_value = False
            self.now = 0
            self.bar.handle(self.request, "ru")
            self.now = 1220 if reason == "late" else 1200
            self.host._closed = reason == "close"
            self.host.isActiveWindow.return_value = reason == "own"
            self.host.pending_confirmation_dialog = object() if reason == "confirmation" else None
            self.host.dictation_active = reason == "dictation"
            self.bar._tick()
            self.assertFalse(self.bar._timer.isActive())
            self.assertIsNone(self.bar.target)
        self.send.assert_not_called()
