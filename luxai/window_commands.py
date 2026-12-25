"""Command authoring, global hotkeys, scheduled and remote triggers."""

import threading

from PySide6.QtCore import QTimer

from luxai.command_registry import checked_command
from luxai.online_agent import OnlinePlanner
from luxai.response_language import reply_language
from luxai.ui_commands import CommandsPage
from luxai.ui_i18n import tr


class CommandEditorMixin:
    def _commands_init(self):
        self.wizard_plan_ready.connect(self._on_wizard_plan)
        self.command_editor_plan_ready.connect(self._on_editor_plan_ready)

    def build_commands(self):
        """Show editable built-in and learned commands instead of only history."""
        self.commands_page = CommandsPage(self.command_registry)
        self.commands_page.run_requested.connect(self.run_saved_command)
        self.commands_page.run_entry_requested.connect(
            lambda entry: self.run_command_entry({**entry, "enabled": True}))
        self.commands_page.ai_requested.connect(self._generate_editor_actions)
        self.commands_page.set_context(self.online_planner, self.cfg)
        self.commands_page.voice_create_requested.connect(self.start_voice_command_wizard)
        self.commands_page.chat_requested.connect(lambda: self.show_page(3))
        self.pages.addWidget(self.commands_page)

    def _wizard_response(self, message):
        if not message:
            return
        self.append_message("Jarvis", message, "#a5b9dc")
        self.mic_status.setText(tr("Создание голосовой команды"))
        if self.cfg.get("tts_enabled", True):
            self._queue_speech(message, self.cfg.get("language", "ru"))

    def start_voice_command_wizard(self):
        if self.command_wizard.active:
            self._wizard_response("Команда уже создаётся. Продолжите или скажите «отмена».")
            return
        self.command_wizard.wake_prefix = self.cfg.get("wake_prefix", "Jarvis")
        self._wizard_response(self.command_wizard.start())

    def _wizard_handle_answer(self, text):
        response, online_description, saved = self.command_wizard.feed(text)
        self._wizard_response(response)
        if saved:
            self.commands_page.refresh()
        if online_description:
            if self.online_planner.enabled():
                history = tuple()
                threading.Thread(
                    target=self._wizard_online_thread,
                    args=(online_description, history),
                    daemon=True, name="JarvisVoiceCommandPlanner",
                ).start()
            else:
                response, _ = self.command_wizard.accept_online_plan(None)
                self._wizard_response(response)

    def _wizard_online_thread(self, description, history):
        try:
            proposal = self.online_planner.plan_macro(description)
        except Exception:
            proposal = None
        if not self._closed:
            try:
                self.wizard_plan_ready.emit(description, proposal)
            except RuntimeError:
                pass

    def _on_wizard_plan(self, description, plan):
        if self._closed or not self.command_wizard.active:
            return
        if self.command_wizard.stage != "online" or self.command_wizard.description != description:
            return
        response, _ = self.command_wizard.accept_online_plan(
            plan, error=self.online_planner.last_error if plan is None else ""
        )
        self._wizard_response(response)

    def run_saved_command(self, entry):
        self.run_command_entry(entry)

    def _report_missed_schedules(self, missed):
        """Scheduled commands that came due while the PC slept or Jarvis was closed: said, never run late."""
        if self._closed or not missed:
            return
        lines = ", ".join(f"«{title}» ({due:%d.%m %H:%M})" for title, due in missed[:8])
        if len(missed) > 8:
            lines += f" +{len(missed) - 8}"
        text = {
            "ru": "Пока компьютер спал или Jarvis был закрыт, пропущены команды по расписанию (не запущены позже): ",
            "en": "While the PC slept or Jarvis was closed, these scheduled commands were missed (not run late): ",
            "ro": "Cât timp PC-ul a dormit sau Jarvis a fost închis, aceste comenzi programate au fost ratate "
                  "(nu au rulat mai târziu): ",
        }[reply_language(self.cfg)]
        self.append_message("Jarvis", text + lines, "#a5b9dc")

    def run_command_entry(self, entry, *, triggered=False, origin=None):
        """Manual/global triggers execute the validated entry, independent of voice.

        ``origin`` marks a remote start (PC Control / Telegram): the page is
        not switched, the result is reported back and an "ask before run"
        confirmation already given in Telegram is honoured.
        """
        if self._closed or not isinstance(entry, dict) or entry.get("enabled") is False:
            return False
        try:
            verified = checked_command(entry, builtin=bool(entry.get("builtin")))
        except (ValueError, TypeError) as exc:
            self.append_message("Jarvis", tr("Недопустимая команда:") + " " + str(exc), "#a5b9dc")
            return False
        if len(self._command_queue) >= 8:
            self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
            return False
        if origin is None:
            self.show_page(3)
        text = (verified.get("phrases") or [verified["title"]])[0]
        self.append_message("Telegram" if origin else "Tu", verified["title"], "#79a6ff")
        group = {"parts": [text], "saved_entry": verified,
                 "triggered_id": verified["id"] if (triggered or origin) else "",
                 "answers": [], "routes": [], "original_text": text}
        if origin is not None:
            group["origin"] = dict(origin)
            group["remote_confirmed"] = bool(origin.get("confirmed"))
        self._command_queue.append(group)
        self._dispatch_command()
        return True

    def run_remote_text(self, text, *, origin):
        """0.4.4g PC Control: the owner's Telegram text, run as if typed in Jarvis's chat; the answer goes back.

        Every command group this text queues carries ``origin`` (its result is reported to Telegram when it ends).
        A reply given at once (timers, small talk, a question Jarvis asks) is collected and sent back right away.
        ``remote_confirmed`` is never set here. A command cannot approve its own steps.
        """
        text = str(text or "").strip()
        if self._closed or not text:
            return False
        if len(self._command_queue) >= 8:
            return False
        before = list(self._command_queue)
        replies = []
        self.append_message("Telegram", text, "#79a6ff")  # the user's own message: not an answer to send back
        self._remote_text_replies = replies
        try:
            self.run_command(text)
        finally:
            self._remote_text_replies = None
        queued = [group for group in self._command_queue if not any(group is old for old in before)]
        for group in queued:
            group["origin"] = dict(origin)
        if queued:
            # Dispatch only after the remote permission boundary and reply address are attached.
            self._dispatch_command()
        elif getattr(self, "extensions_runtime", None) is not None:
            self.extensions_runtime.remote_command_finished(dict(origin), "\n".join(replies).strip(), ok=True)
        return True

    def _setup_command_triggers(self):
        from luxai.command_triggers import CommandTriggerEngine, WindowsHotkeyListener
        self._trigger_engine = CommandTriggerEngine(
            self.command_registry, lambda entry: self.run_command_entry(entry, triggered=True),
            on_missed=self._report_missed_schedules)
        self._hotkey_listener = WindowsHotkeyListener(self.command_hotkey.emit)
        self.command_hotkey.connect(self._on_command_hotkey)
        self._trigger_timer = QTimer(self)
        self._trigger_timer.setInterval(1000)
        self._trigger_timer.timeout.connect(self._poll_command_triggers)
        self._last_trigger_errors = ()
        self.commands_page.changed.connect(self._configure_command_triggers)
        self._configure_command_triggers(startup=True)

    def _configure_command_triggers(self, *, startup=False):
        entries = self.command_registry.entries()
        self._hotkey_listener.sync(entries)
        active = any(item.get("enabled") and any(item.get(key) for key in ("hotkey", "schedule", "event"))
                     for item in entries)
        # Hotkeys arrive through their own listener: the 1 s polling runs only for schedules and
        # events (audit 2 #26). One check still runs now to report hotkeys that could not be registered.
        polled = any(item.get("enabled") and any(item.get(key) for key in ("schedule", "event")) for item in entries)
        self._trigger_timer.start() if polled else self._trigger_timer.stop()
        if active or startup:
            self._poll_command_triggers()
        runtime = getattr(self, "extensions_runtime", None)
        if runtime is not None:
            # audit 8 #14: a command can take a plugin's shortcut (or free it): its card shows that
            QTimer.singleShot(600, lambda: (runtime._collect_hotkey_errors(), self._refresh_extension_errors()))

    def _poll_command_triggers(self):
        if self._closed:
            return
        try:
            self._trigger_engine.poll()
            self.commands_page.setToolTip(str(getattr(self._trigger_engine, "last_error", "") or ""))
            errors = tuple(sorted(getattr(self._hotkey_listener, "errors", {}).items()))
            if errors and errors != self._last_trigger_errors:
                self.append_message("Jarvis", tr("Не удалось включить горячую клавишу:")
                                    + "\n" + "\n".join(tr(value) for _, value in errors), "#a5b9dc")
            self._last_trigger_errors = errors
        except (OSError, RuntimeError, ValueError) as exc:
            self.commands_page.setToolTip(tr("Ошибка проверки запуска команд:") + " " + str(exc))

    def _generate_editor_actions(self, description, editor):
        config = dict(self.cfg)
        def work():
            planner = OnlinePlanner(config)
            try:
                plan = planner.plan_macro(description) if planner.enabled() else None
                error = planner.last_error or tr("Настройте облачный AI в настройках.") if plan is None else ""
            except Exception as exc:
                plan, error = None, self._error_message(exc)
            if not self._closed:
                self.command_editor_plan_ready.emit(editor, plan, error)
        threading.Thread(target=work, daemon=True, name="JarvisCommandEditorAI").start()

    def _on_editor_plan_ready(self, editor, plan, error):
        from shiboken6 import isValid
        if not self._closed and isValid(editor) and editor.isVisible():
            editor.apply_ai_result(plan, error)
