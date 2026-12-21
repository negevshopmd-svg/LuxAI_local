"""One pending, owner-bound Telegram decision for a saved command or an open PC dialog."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re

from PySide6.QtCore import QTimer, Qt

from luxai import telegram_control as tg


def owner_message(update, owner):
    """Only a direct, non-forwarded private conversation can start or answer a prompt."""
    query = update.get("callback_query") or {}
    message = (query.get("message") if query else update.get("message")) or {}
    sender = (query or message).get("from") or {}
    chat = message.get("chat") or {}
    return (tg.valid_owner(owner) and chat.get("type") == "private"
            and type(chat.get("id")) is int and type(sender.get("id")) is int
            and str(chat["id"]) == owner and sender["id"] == chat["id"] and not sender.get("is_bot")
            and not any(k in message for k in ("forward_origin", "forward_date", "via_bot", "sender_chat",
                                                "is_automatic_forward", "business_connection_id")))


def decision(text):
    word = str(text or "").casefold().strip().rstrip(".!").strip()
    if word in ("да", "подтверждаю", "da", "confirm", "yes", "/yes"):
        return True
    if word in ("нет", "отмена", "отмени", "nu", "anulează", "anuleaza", "no", "cancel", "/no", "/cancel"):
        return False
    return None


def phone_question(description, language):
    """Keep private previews, shell commands and permission grants on the desktop."""
    from luxai.action_catalog import CATALOG, confirmation_text
    text = str(description).strip()
    for action in ("sleep_pc", "lock_screen", "monitor_off"):
        if text == "⚠ Подтвердите действие: " + CATALOG[action]["title"]:
            return tg.t(action, language)
    for action in ("shutdown_pc", "restart_pc"):
        if text == confirmation_text({"action": action}):
            return tg.t(action, language)
    timer = re.fullmatch(r"⚠ Запустить таймер сна\? Через (\d+) мин Jarvis (выключит компьютер|переведёт компьютер в сон)\.", text)
    if timer:
        key = "timer_off" if timer[2].startswith("выключит") else "timer_sleep"
        return tg.t(key, language, minutes=timer[1])
    if "⚠" not in text and len(text) <= 300 and len(text.splitlines()) == 1:
        return text
    return ""


@dataclass
class Pending:
    prompt: tg.ConfirmationPrompt
    generation: int
    group: dict | None = None
    dialog: object = None
    entry: dict | None = None


class TelegramConfirmationMixin:
    def _init_pc_questions(self):
        self._pc_pending = None
        self._pc_questions_started = 0
        self._pc_question_timer = QTimer(self)
        self._pc_question_timer.setSingleShot(True)
        self._pc_question_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._pc_question_timer.timeout.connect(lambda: self._cancel_pc_question("expired"))

    def _same_pc_owner(self, chat, generation):
        return (self.enabled("pc_control") and self._bot is not None and self._bot.running
                and self._bot_generation == generation and type(chat) is int
                and str(chat) == self.settings("pc_control").get("owner_id"))

    def _start_pc_question(self, chat, question, seconds, **context):
        if self._pc_pending is not None:
            return None
        prompt = tg.ConfirmationPrompt(chat, question, seconds, self.language)
        pending = Pending(prompt, self._bot_generation, **context)
        self._pc_pending = pending
        self._pc_questions_started += 1
        if self._bot.send("sendMessage", prompt) is False:
            self._pc_pending = None
            return None
        if pending.entry is not None:
            self._pc_question_timer.start(seconds * 1000)
        return pending

    def ask_pc_action(self, group, dialog, description, seconds):
        origin = group.get("origin") or {}
        chat = origin.get("telegram_chat")
        if not self._same_pc_owner(chat, origin.get("telegram_generation")):
            return None
        question = phone_question(description, self.language)
        if not question or not self.settings("pc_control").get("phone_confirmations", True):
            self._bot_send("sendMessage", {"chat_id": chat, "text": tg.t("pc_only", self.language)})
            return None
        if self._pc_pending is not None and self._pc_pending.entry is not None:
            # A previous command reached its next step during a new preflight.
            # Never let a future launch hide the question that's blocking the PC.
            self._cancel_pc_question()
        return self._start_pc_question(chat, question, seconds, group=group, dialog=dialog)

    def _ask_pc_entry(self, chat, entry):
        title = tg.t("confirm", self.language, title=entry["title"])
        self._start_pc_question(chat, title, 30, entry=deepcopy(entry))

    def _pc_question_sent(self, prompt, message_id):
        # A local click may win while sendMessage is still returning.
        if prompt.message_id is not None:
            return  # a button tap already provided the ID and closed the question
        prompt.message_id = message_id
        if prompt.closed and str(prompt["chat_id"]) == self.settings("pc_control").get("owner_id"):
            self._edit_pc_question(prompt)

    def _edit_pc_question(self, prompt):
        if prompt.message_id:
            self._bot_send("editMessageText", {
                "chat_id": prompt["chat_id"], "message_id": prompt.message_id,
                "text": prompt.question + "\n\n" + tg.t(prompt.closed, self.language),
                "reply_markup": {"inline_keyboard": []},
            })

    def finish_pc_question(self, pending, accepted):
        if self._pc_pending is pending:
            status = "approved" if accepted else "expired" if pending.prompt.expired() else "cancelled"
            self._close_pc_question(pending, status)

    def _close_pc_question(self, pending, status):
        self._pc_pending = None
        self._pc_question_timer.stop()
        pending.prompt.closed = status
        if self._same_pc_owner(pending.prompt["chat_id"], pending.generation):
            self._edit_pc_question(pending.prompt)

    def _cancel_pc_question(self, reason="cancelled"):
        current = self._pc_pending
        if current is not None:
            self._close_pc_question(current, reason)
            if current.dialog is not None and getattr(self.host, "pending_confirmation_dialog", None) is current.dialog:
                self.host.pending_confirmation_result = False
                current.dialog.done(0)

    def _handle_pc_answer(self, chat, message, query):
        """Consume decisions before command matching, including when free text is off."""
        current = self._pc_pending
        data = str(query.get("data") or "")
        action_button = data.startswith("approval:")
        answer = decision(message.get("text")) if not query else None
        if current is None and not action_button and answer is None:
            return False

        def tell(key):
            self._bot_send("sendMessage", {"chat_id": chat, "text": tg.t(key, self.language)})
            return True

        if current is None:
            return tell("no_question")
        prompt = current.prompt
        if not self._same_pc_owner(chat, current.generation) or chat != prompt["chat_id"]:
            return True
        if prompt.expired():
            self._cancel_pc_question("expired")
            return True
        if action_button:
            # Only the unpredictable token on this question can answer it.
            if data not in prompt.choices:
                return tell("wrong_question")
            message_id = (query.get("message") or {}).get("message_id")
            if type(message_id) is not int or message_id <= 0 or (prompt.message_id and message_id != prompt.message_id):
                return tell("wrong_question")
            prompt.message_id = message_id
            answer = prompt.choices[data]
        elif answer is not None:
            # A plain "yes" has to have been sent AFTER the bot's question.
            # Reject replies to older messages even if a new question is open.
            reply = message.get("reply_to_message")
            message_id = message.get("message_id")
            if (not prompt.message_id or type(message_id) is not int or message_id <= prompt.message_id
                    or (reply is not None and reply.get("message_id") != prompt.message_id)
                    or "external_reply" in message):
                return tell("wrong_question")
        else:
            return tell("answer_first")

        if current.dialog is not None:
            host = self.host
            queue = getattr(host, "_command_queue", None)
            if (not queue or queue[0] is not current.group or not host._processing or host._closed
                    or host.pending_confirmation_dialog is not current.dialog
                    or host.pending_confirmation_result is not None or not current.dialog.isVisible()):
                return tell("no_question")
            self.finish_pc_question(current, answer)
            host.pending_confirmation_result = answer
            current.dialog.done(int(answer))
        else:
            entry = current.entry
            if answer and self._find_entry(entry["id"]) != entry:
                self._close_pc_question(current, "gone")
                return True
            self.finish_pc_question(current, answer)
            if answer:
                self._run_remote(chat, entry["id"], confirmed=True)
        return True
