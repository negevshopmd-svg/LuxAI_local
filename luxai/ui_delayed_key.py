"""A visible, session-only countdown. No waiting on the command queue or the GUI."""
from __future__ import annotations

from dataclasses import replace
import math
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from luxai import delayed_keys
from luxai.icons import set_button_icon, set_label_icon
from luxai.timers import format_countdown, format_duration
from luxai.ui_i18n import tr
from luxai.ui_permissions import permission_mode


class DelayedKeyBar(QWidget):
    def __init__(self, host, parent):
        super().__init__(parent)
        self.host = host
        self.target = None
        self.question = None
        self._expiry = QTimer(self)
        self._expiry.setSingleShot(True)
        self._expiry.setTimerType(Qt.TimerType.PreciseTimer)
        self._expiry.timeout.connect(self._expire_question)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 0, 24, 0)
        box = QFrame(self)
        box.setObjectName("InfoBox")
        outer.addWidget(box)
        layout = QHBoxLayout(box)
        layout.setContentsMargins(14, 6, 7, 6)
        layout.setSpacing(10)
        glyph = QLabel()
        set_label_icon(glyph, "timer", size=19, role="accent")
        layout.addWidget(glyph)
        self.key_name = QLabel()
        self.key_name.setObjectName("InfoTitle")
        layout.addWidget(self.key_name)
        self.destination = QLabel()
        self.destination.setTextFormat(Qt.TextFormat.PlainText)
        self.destination.setObjectName("Muted")
        self.destination.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.destination, 1)
        self.remaining = QLabel()
        self.remaining.setObjectName("InfoTitle")
        self.remaining.setMinimumWidth(66)
        self.remaining.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.remaining)
        self.choices = {}
        for key, label in (("enter", "Enter"), ("space", tr("Пробел")), ("esc", "Esc")):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, k=key: self._choose(k))
            layout.addWidget(button)
            self.choices[key] = button
            button.hide()
        self.cancel_button = QPushButton(tr("Отмена"))
        self.cancel_button.setAutoDefault(False)
        set_button_icon(self.cancel_button, "x")
        self.cancel_button.clicked.connect(self._cancel_clicked)
        layout.addWidget(self.cancel_button)
        self.hide()

    def clear(self):
        active = self.target is not None or self.question is not None
        if self.question is not None:
            self._set_key_context(0.)
        self.question = None
        self._expiry.stop()
        for button in self.choices.values():
            button.hide()
        self._timer.stop()
        self.target = None
        self.destination.clear()
        self.hide()
        return active

    def _set_key_context(self, until):
        listener = getattr(getattr(self.host, "worker", None), "listener", None)
        if listener is not None:
            listener.key_reply_until = until

    def _expire_question(self):
        if self.question is not None:
            self.clear()
            self._announce(tr("Время ответа истекло. Повторите команду целиком.", self.language))

    def _choose(self, key):
        # The choice is a direct local answer, never a new keyboard command.
        request = self.take_answer(key, "")
        if request is not None:
            self._announce(self.handle(request, self.language))

    def _cancel_clicked(self):
        if self.clear():
            self._announce(tr("Отложенное нажатие отменено.", self.language))

    def _announce(self, text):
        self.host.append_message("Jarvis", text, "#a5b9dc")
        self.host.mic_status.setText(text)
        runtime = getattr(self.host, "extensions_runtime", None)
        if runtime is not None:
            runtime.island_reply(text)

    def take_answer(self, text, prefix):
        if self.question is None:
            return None
        seconds, until, target = self.question
        # Keep the original destination even after switching to Jarvis to
        # click a choice. An unrelated command consumes the clarification.
        reply = delayed_keys.answer(text, prefix, seconds)
        if reply is not None and time.monotonic() >= until:
            self.clear()
            return delayed_keys.KeyRequest("expired")
        if reply is not None and reply.kind == "cancel":
            return reply
        self.clear()
        return replace(reply, target=target) if reply is not None else None

    def handle(self, request, language):
        if self.question is not None and request.kind != "cancel":
            self.clear()
        if request.kind == "expired":
            return tr("Время ответа истекло. Повторите команду целиком.", language)
        if request.kind == "invalid":
            return tr("Укажите один интервал и одну клавишу. Например, «Через 20 минут нажми Enter».", language)
        if request.kind in ("cancel", "status"):
            if self.question is not None and request.kind == "cancel":
                self.clear()
                return tr("Отложенное нажатие отменено.", language)
            if self.target is None or (request.key and request.key != self.key):
                return tr("Такого отложенного нажатия нет.", language)
            if request.kind == "cancel":
                self.clear()
                return tr("Отложенное нажатие отменено.", language)
            return tr("До нажатия {key} осталось {time}.", language).format(
                key=self.key_name.text(), time=format_countdown(math.ceil(self.deadline - time.monotonic())))
        if self.target is not None:
            return tr("Уже ожидается нажатие {key}. Для замены сначала отмените его.", language).format(
                key=self.key_name.text())
        if self.host.pending_confirmation_dialog is not None:
            return tr("Сначала завершите текущее подтверждение.", language)
        try:
            target = request.target or delayed_keys.target_for_request(self.host)
        except (OSError, RuntimeError, ValueError):
            return tr("Выберите окно нужной программы и повторите команду.", language)
        if request.kind == "ask":
            until = time.monotonic() + 30
            self.question = (request.seconds, until, target)
            self.language = language
            self._set_key_context(until)
            self.key_name.setText(tr("Выберите клавишу"))
            self.destination.setText(" ".join(target.title.split()))
            self.remaining.setText(format_countdown(request.seconds))
            self.choices["space"].setText(tr("Пробел"))
            for button in self.choices.values():
                button.show()
            self.show()
            self._expiry.start(30000)
            return tr("Какую клавишу нажать через {time}? Скажите название клавиши.", language).format(
                time=format_duration(request.seconds, language))
        # Capture the destination before any modal confirmation takes focus.
        # Start the countdown only after the user has agreed in "ask" mode.
        name = request.key.upper() if len(request.key) <= 2 else request.key.title()
        duration = format_duration(request.seconds, language)
        title = " ".join(target.title.split())
        question = tr("Нажать {key} через {time} в окне «{window}»?", language).format(
            key=name, time=duration, window=title[:160])
        asked = permission_mode(self.host.cfg) == "ask"
        if not self.host.confirm_action(question) or self.host._closed:
            return tr("Отложенное нажатие отменено.", language)
        self.confirmed = asked
        self.target = target
        self.key = request.key
        self.language = language
        self.deadline = time.monotonic() + request.seconds
        self.due = time.time() + request.seconds
        self.key_name.setText(name)
        self.destination.setText(title)
        self.show()
        self._tick()
        return tr("Нажму {key} через {time}, если то же окно активно. Для отмены скажите «Отмени нажатие».",
                  language).format(key=name, time=duration)

    def _tick(self):
        if self.target is None:
            return
        if self.host._closed:
            self.clear()
            return
        left = self.deadline - time.monotonic()
        # Do not send a late keystroke on resume, even if the platform's
        # monotonic clock was paused during sleep.
        late = left < -3 or time.time() > self.due + 3
        if left > 0 and not late:
            self.remaining.setText(format_countdown(math.ceil(left)))
            self._timer.start(max(1, min(1000, math.ceil(left * 1000))))
            return
        target = self.target
        self.clear()  # consume once, including failures, before the external action
        key = self.key_name.text()
        if late:
            message = tr("Срок прошёл. Нажатие {key} пропущено.", self.language)
        elif not self.confirmed and permission_mode(self.host.cfg) == "ask":
            message = tr("Нажатие {key} пропущено. Теперь требуется подтверждение.", self.language)
        else:
            try:
                sent = (not self.host.isActiveWindow() and not self.host.dictation_active
                        and self.host.pending_confirmation_dialog is None
                        and delayed_keys.send_once(target, self.key))
                message = tr("Клавиша {key} нажата." if sent else
                             "Нажатие {key} пропущено. Проверьте активное окно и зажатые клавиши.", self.language)
            except Exception:  # Includes driver and PyAutoGUI fail-safe errors. Never retry a key.
                message = tr("Не удалось нажать {key}. Повторной попытки не будет.", self.language)
        self._announce(message.format(key=key))
