"""0.4.7a: Telegram sleep stopped at a PC-only dialog. No power or network calls."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import threading
import time
from unittest import TestCase, mock

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

import main
from luxai import telegram_control as tg
from luxai.command_registry import CommandRegistry
from luxai.telegram_confirmations import decision, phone_question
from luxai.window_macros import MacroMixin
from luxai.window_routing import RoutingMixin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pc_control_041b as base  # noqa: E402


def text(value, number, **attrs):
    update = base.message(value)
    update["message"].update(message_id=number, **attrs)
    return update


def button(prompt, answer=True):
    return base.callback(next(key for key, value in prompt.choices.items() if value is answer))


class Window(MacroMixin, RoutingMixin, QWidget):
    """Use the real queue, command lookup, modal and step logic, stopping at the OS boundary."""
    run_command_entry = main.MainWindow.run_command_entry
    confirm_action = main.MainWindow.confirm_action

    def __init__(self, registry):
        super().__init__()
        self.cfg = {"permission_mode": "full", "ui_language": "ru", "confirmation_timeout": 5}
        self.command_registry = registry
        self._command_queue = []
        self._processing = self._closed = False
        self.pending_confirmation_dialog = self.pending_confirmation_result = None
        self.append_message = mock.Mock()
        self._resolved_command = mock.Mock()
        self.mic_status = mock.Mock()
        self.actions = []
        self.performed = threading.Event()

    def _error_message(self, exc):
        raise exc

    def _macro_worker(self, step, index, context):
        self.actions.append(step["action"])
        self.performed.set()


class PhoneTests(TestCase):
    make = base.RuntimeTests.make

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.registry = CommandRegistry(Path(__file__).with_name("unused-registry-047a.json"))

    def setup_window(self, **kwargs):
        engine, _, bot = self.make(owner_id="111", **kwargs)
        host = Window(self.registry)
        self.addCleanup(host.deleteLater)
        engine.host = host
        host.extensions_runtime = engine
        return engine, host, bot

    def sleep(self, engine, respond):
        # Run inside the modal's event loop. Propagate errors after closing the dialog.
        errors, seen = [], []
        host = engine.host

        def reply():
            try:
                seen.append(host.pending_confirmation_dialog.isVisible())
                respond(engine._pc_pending)
            except Exception as exc:
                errors.append(exc)
            finally:
                if host.pending_confirmation_dialog and host.pending_confirmation_dialog.isVisible():
                    host.pending_confirmation_dialog.reject()

        QTimer.singleShot(0, reply)
        engine._on_pc_update(text("Спящий режим", 7))
        if errors:
            raise errors[0]
        self.assertEqual(seen, [True])
        self.assertIsNone(host.pending_confirmation_dialog)
        self.assertIsNone(engine._pc_pending)

    def test_real_sleep_dialog_typed_yes_with_ai_and_notifications_off(self):
        engine, host, bot = self.setup_window(free_text=False, notify=False, ignore_unknown=True)

        def approve(current):
            prompt = current.prompt
            self.assertEqual(bot.sent[-1], ("sendMessage", prompt))
            self.assertEqual(prompt["chat_id"], 111)
            self.assertIn("спящий режим", prompt["text"])
            self.assertIn("«да»", prompt["text"])
            self.assertEqual(len(prompt["reply_markup"]["inline_keyboard"][0]), 2)
            engine._on_pc_status("question_sent", {"prompt": prompt, "message_id": 9})
            engine._on_pc_update(text("Да!", 10))
            engine._on_pc_update(button(prompt))

        self.sleep(engine, approve)
        self.assertTrue(host.performed.wait(2))
        self.assertEqual(host.actions, ["sleep_pc"])
        edits = [p for m, p in bot.sent if m == "editMessageText"]
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]["reply_markup"]["inline_keyboard"], [])

    def test_button_and_typed_decline(self):
        for typed in (True, False):
            engine, host, _ = self.setup_window()
            def decline(current):
                current.prompt.message_id = 9
                engine._on_pc_update(text("nu", 10) if typed else button(current.prompt, False))
            self.sleep(engine, decline)
            self.assertFalse(host.actions)
            host._resolved_command.assert_called_once()
            self.assertIn("отменено", host._resolved_command.call_args.args[1])

    def test_replay_forward_group_stranger_and_wrong_message_leave_question_open(self):
        engine, host, _ = self.setup_window()
        def respond(current):
            prompt = current.prompt
            engine._on_pc_update(text("yes", 8))  # bot has not sent the prompt yet
            prompt.message_id = 9
            bad_button = button(prompt)
            bad_button["callback_query"]["message"]["message_id"] = 7
            for wrong in (base.message("да", sender=222), text("da", 10, forward_origin={}),
                          text("yes", 10, via_bot={"id": 1}), text("да", 10, chat={"id": -11, "type": "group"}),
                          text("да", 8), text("нет", 10, reply_to_message={"message_id": 4}),
                          text("да и выключи компьютер", 10), base.callback("approval:old:yes"),
                          dict(text("yes", 10), _bot_gen=-5), bad_button):
                engine._on_pc_update(wrong)
                self.assertIs(engine._pc_pending, current)
                self.assertIsNone(host.pending_confirmation_result)
            engine._on_pc_update(button(prompt))
        self.sleep(engine, respond)
        self.assertTrue(host.performed.wait(2))
        self.assertEqual(host.actions, ["sleep_pc"])

    def test_timeout_cancellation_and_local_click_win(self):
        for mode in ("timeout", "local", "stop", "revoked"):
            engine, host, _ = self.setup_window()
            def respond(current):
                prompt = current.prompt
                if mode == "timeout":
                    prompt.deadline -= 60
                if mode == "local":
                    current.dialog.button(main.QMessageBox.StandardButton.No).click()
                if mode == "stop":
                    engine._stop_bot()
                if mode == "revoked":
                    engine.state["pc_control"]["settings"]["phone_confirmations"] = False
                    with mock.patch.object(engine, "_token", return_value=""):
                        engine._apply_pc_control()
                engine._on_pc_update(button(prompt))
            self.sleep(engine, respond)
            self.assertEqual(host.actions, [])

    def test_local_only_and_opt_out(self):
        engine, host, bot = self.setup_window(phone_confirmations=False)
        self.sleep(engine, lambda current: self.assertIsNone(current))
        self.assertFalse(host.actions)
        self.assertTrue(any(item.get("text") == tg.t("pc_only", "ru") for _, item in bot.sent))
        engine.state["pc_control"]["settings"]["phone_confirmations"] = True
        host.cfg["permission_mode"] = "ask"
        host._command_queue = [{"parts": []}]
        bot.sent.clear()
        QTimer.singleShot(0, lambda: host.pending_confirmation_dialog.reject())
        self.assertFalse(host.confirm_action("⚠ Подтвердите действие: Спящий режим"))
        self.assertFalse(bot.sent)
        for description in ("⚠ Run script", "⚠ Разрешить отправку снимков окон?", "Private\nfile preview"):
            self.assertFalse(phone_question(description, "ru"))

    def test_preflight_yes_is_one_use_and_requires_the_unchanged_entry(self):
        for changed in (True, False):
            engine, host, bot = self.make(owner_id="111")
            engine._on_pc_update(text("запусти доту", 7))
            prompt = engine._pc_pending.prompt
            prompt.message_id = 9
            entry = engine._find_entry("u1")
            if changed:
                entry["title"] = "Changed"
            with mock.patch.object(engine, "_find_entry", return_value=entry):
                engine._on_pc_update(text("da", 10, reply_to_message={"message_id": 9}))
                engine._on_pc_update(button(prompt))
            self.assertEqual(len(host.runs), 0 if changed else 1)
            self.assertIsNone(engine._pc_pending)

    def test_local_accepts_before_telegram_ack_and_no_late_replay(self):
        engine, host, bot = self.setup_window()
        prompts = []

        def local(pending):
            prompts.append(pending.prompt)
            pending.dialog.button(main.QMessageBox.StandardButton.Yes).click()

        self.sleep(engine, local)
        self.assertTrue(host.performed.wait(2))
        engine._on_pc_status("question_sent", {"prompt": prompts[0], "message_id": 9})
        engine._on_pc_update(button(prompts[0]))
        edits = [params for method, params in bot.sent if method == "editMessageText"]
        self.assertEqual(len(edits), 1)
        self.assertIn(tg.t("approved", "ru"), edits[0]["text"])
        self.assertEqual(host.actions, ["sleep_pc"])

    def test_preflight_expired_before_network_send(self):
        engine, host, bot = self.make(owner_id="111")
        engine._on_pc_update(text("запусти доту", 7))
        prompt = engine._pc_pending.prompt
        prompt.due -= 60
        sender = tg.TelegramBot(base.TOKEN, None, mock.Mock(), caller=mock.Mock())
        sender.send("sendMessage", prompt)
        sender.outbox.put(None)
        sender._send_loop()
        sender.call.assert_not_called()
        engine._on_pc_update(button(prompt))
        self.assertEqual(prompt.closed, "expired")
        self.assertFalse(host.runs)

    def test_stale_origin_cannot_request_phone_consent(self):
        engine, host, bot = self.setup_window()
        old = {"origin": {"telegram_chat": 111, "telegram_generation": engine._bot_generation - 1}}
        self.assertIsNone(engine.ask_pc_action(old, mock.Mock(), "Open?", 30))
        host._command_queue = [old]
        engine.remote_command_finished(old["origin"], "private result", ok=True)
        self.assertFalse(bot.sent)

    def test_three_languages_and_exact_decisions(self):
        for language in ("ru", "ro", "en"):
            for action in ("shutdown_pc", "restart_pc"):
                from luxai.action_catalog import confirmation_text
                self.assertEqual(phone_question(confirmation_text({"action": action}), language), tg.t(action, language))
            prompt = tg.ConfirmationPrompt(111, "Sleep?", 30, language)
            self.assertTrue(all(len(k.encode()) <= 64 for k in prompt.choices))
            self.assertEqual(set(json.loads(json.dumps(prompt))), {"chat_id", "text", "reply_markup"})
        for word in ("Да", "da", "yes"):
            self.assertIs(decision(word), True)
        for word in ("нет", "nu", "no"):
            self.assertIs(decision(word), False)
        for word in ("da nu", "yes?", "не да", "yes please do something else", "not sure"):
            self.assertIsNone(decision(word))

    def test_threads_poll_question_and_read_reply_while_qt_modal_is_open(self):
        engine, host, _ = self.setup_window(notify=False)
        ready, finished = threading.Event(), threading.Event()
        sent = []
        def caller(token, method, params=None, **kw):
            if method == "deleteWebhook":
                return True
            if method == "getMe":
                return {"username": "test", "id": 555}
            if method == "getUpdates":
                if params["offset"] == -1:
                    return []
                if params["offset"] == 0:
                    return [dict(text("Спящий режим", 7), update_id=10)]
                if params["offset"] == 11 and ready.wait(.01):
                    return [dict(text("да", 10), update_id=12)]
                finished.wait(.01)
                return []
            sent.append((method, params))
            return {"message_id": 9}

        def status(state, data):
            engine._worker_result("_pc_status", state, data)

        def poll_update(update):
            engine._worker_result("_pc_update", update)

        def after_receipt():
            if engine._pc_pending and engine._pc_pending.prompt.message_id:
                ready.set()

        timer = QTimer(host)
        timer.timeout.connect(after_receipt)
        timer.start(5)
        bot = tg.TelegramBot(base.TOKEN, poll_update, status, caller=caller)
        engine._bot = bot
        try:
            bot.start()
            end = time.monotonic() + 8
            while not host.performed.is_set() and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.005)
            self.assertTrue(ready.is_set())
            self.assertEqual(host.actions, ["sleep_pc"])
            self.assertEqual(sent[0][0], "sendMessage")
            self.assertIsNone(engine._pc_pending)
        finally:
            timer.stop()
            finished.set()
            bot.stop(wait=.5)
            self.assertFalse(any(t.is_alive() for t in bot._threads))
