"""Voice and text intake, active modes, clarification and queue management."""

import html
import re

from PySide6.QtCore import QTimer

from luxai.command_registry import CommandRegistry
from luxai.command_wizard import is_create_command_request
from luxai.listening_controls import mode_control
from luxai.macro_planner import needs_live_macro_planning
from luxai.response_language import reply_language
from luxai.ui_i18n import tr
from luxai.voice_desktop import is_dictation_start
from luxai.voice_rules import is_hallucinated_outro, is_stop_speech_command
from luxai.window_common import _command_match_options


class RequestMixin:
    def _requests_init(self):
        self._command_generation = 0
        self._command_queue = []
        self._active_text = None
        self._processing = False
        self.dictation_active = False
        self._current_route = ""

    def handle_voice(self, text):
        # A single clear stop word interrupts TTS even in the middle of
        # speaking. Dictation retains its own existing stop behavior.
        if is_hallucinated_outro(text):
            return
        if not self.dictation_active and self._handle_mode_control(text):
            self.append_message("Tu (voce)", text.strip(), "#79a6ff")
            return
        if not self.dictation_active and is_stop_speech_command(text):
            self.append_message("Tu (voce)", text.strip(), "#79a6ff")
            self.stop_speaking()
            return
        # Voice answers can approve/deny an action while its confirmation dialog is open.
        if self.pending_confirmation_dialog is not None:
            answer = self._parse_confirmation(text)
            if answer is not None:
                self.pending_confirmation_result = answer
                self.pending_confirmation_dialog.done(1 if answer else 0)
                return

        spoken = text.strip()
        if not spoken:
            return
        # Always record what was recognized, including speech without the wake prefix.
        self.append_message("Tu (voce)", spoken, "#79a6ff")

        # Dictation explicitly bypasses AI and wake-word filtering. Only an
        # exact stop phrase ends it; other speech is typed into the other app.
        if self.dictation_active:
            self._type_voice_chunk(spoken)
            return

        # Smart dictation by voice: «Джарвис, напиши …» (extension setting).
        runtime = getattr(self, "extensions_runtime", None)
        if runtime is not None and runtime.handle_voice_request(spoken, getattr(self, "_last_external_hwnd", 0)):
            return

        # Wizard replies do not need the wake word: the assistant explicitly
        # asked the user to dictate a phrase or action in the next utterance.
        if self.command_wizard.active:
            self._wizard_handle_answer(spoken)
            return

        if self.cfg.get("prefix_enabled", False):
            configured = str(self.cfg.get("wake_prefix", "Jarvis") or "Jarvis")
            # Accept multiple names separated by commas, plus common Whisper variants.
            aliases = [name.strip() for name in configured.split(",") if name.strip()]
            aliases += ["Jarvis", "Джарвис", "Жарвис", "Джервис", "Жервис", "Жарис", "Джарис"]
            prefix = aliases[0]
            variants = "|".join(
                re.escape(name) for name in sorted(set(aliases), key=len, reverse=True)
            )
            match = re.match(
                r"^\s*(?:" + variants + r")(?=$|[\s,.:;!?—–-])",
                spoken,
                flags=re.IGNORECASE,
            )
            if not match:
                reminder = (f"Для активации скажите «{prefix}» перед командой." if self.cfg.get("language") == "ru" else f"Pentru activare, începe comanda cu «{prefix}».")
                self.mic_status.setText(reminder)
                self.append_message("Jarvis", reminder, "#a5b9dc")
                return
            spoken = spoken[match.end():].lstrip(" ,.!?:;-")
            if not spoken:
                reminder = ("Слушаю. Произнесите команду после имени." if self.cfg.get("language") == "ru" else "Te ascult. Spune comanda după prefix.")
                self.mic_status.setText(reminder)
                self.append_message("Jarvis", reminder, "#a5b9dc")
                return
        self.mic_status.setText(tr("Команда распознана — выполняю…"))
        self.run_command(spoken)

    def _handle_mode_control(self, text):
        """Recognize whole configured phrases before wake-word filtering."""
        control = mode_control(text, self.cfg)
        if control is None:
            return False
        if control == "stop":
            self.stop_command_chain()
        elif control == "prefix":
            self.sync_prefix(True)
            self.mic_status.setText(tr("Режим префикса включён."))
        elif control == "quiet":
            self.sync_quiet(True)
            self.stop_speaking()
            if hasattr(self, "home_quiet"):
                self.home_quiet.blockSignals(True)
                self.home_quiet.setChecked(True)
                self.home_quiet.blockSignals(False)
            self.mic_status.setText(tr("Тихий режим включён."))
        elif control == "microphone_off":
            self.mic.blockSignals(True)
            self.mic.setChecked(False)
            self.mic.blockSignals(False)
            self.toggle_mic(False)
        return True

    def stop_command_chain(self):
        """Discard remaining steps and cooperatively cancel active workers."""
        had_commands = bool(self._command_queue or self._processing
                            or self.pending_confirmation_dialog
                            or getattr(self, "_attachment_active", None)
                            or self.command_wizard.active)
        delayed = getattr(self, "delayed_key", None)
        if delayed is not None:
            had_commands = delayed.clear() or had_commands
        extensions = getattr(self, "extensions_runtime", None)
        cancel_search = getattr(extensions, "cancel_document_search", None)
        if callable(cancel_search):
            had_commands = cancel_search() or had_commands
        pending = getattr(self, "_pending_agent_task", None)
        runtime = getattr(self, "_adaptive_runtime", None) or (pending or {}).get("runtime")
        if runtime:
            runtime.cancel_event.set()
        self._adaptive_token = None
        self._adaptive_runtime = None
        self._pending_agent_task = None
        self._pending_discord_message = None
        self._macro_context = None
        self._pending_screen_click = None
        self._attachment_token += 1
        self._attachment_active = None
        if hasattr(self, "cancel_attachment"):
            self.cancel_attachment.hide()
        self._command_generation = getattr(self, "_command_generation", 0) + 1
        self._command_queue.clear()
        self._processing = False
        self._active_text = None
        self._current_route = ""
        dialog = self.pending_confirmation_dialog
        if dialog is not None:
            self.pending_confirmation_result = False
            dialog.done(0)
        if self.command_wizard.active:
            self.command_wizard.cancel()
        self.stop_speaking()
        if had_commands:
            self.mic_status.setText(tr("Цепочка команд остановлена."))

    def _parse_confirmation(self, text):
        t = text.lower().strip()
        t = html.unescape(t)
        yes = ["yes", "yeah", "yep", "да", "ага", "конечно", "подтверждаю",
               "давай", "так", "так, да", "так пожалуйста", "da", "да", "sigur", "confirm", "confirmă", "permite", "desigur", "ok", "okay"]
        no = ["no", "nope", "нет", "не надо", "отмена", "отмени", "не разрешаю",
              "nu", "nu permite", "anulează", "anuleaza", "refuz", "stop"]
        yes.extend(word.strip().lower() for word in str(self.cfg.get("confirm_yes_words") or "").split(",") if word.strip())
        no.extend(word.strip().lower() for word in str(self.cfg.get("confirm_no_words") or "").split(",") if word.strip())
        normalized = re.sub(r"[.!?,;:]+", "", t).strip()
        if normalized in yes:
            return True
        if normalized in no:
            return False
        return None

    def _queue_file_request(self, text):
        """Keep literal data together, including aliases, app names and command-chain words."""
        from luxai.file_requests import file_command, is_chat_draft
        prefix = getattr(self, "cfg", {}).get("wake_prefix", "Jarvis")
        request = file_command(text, prefix)
        if request is None and not is_chat_draft(text, prefix):
            return False
        if self.apply_settings() is False:
            return True
        if len(self._command_queue) >= 8:
            self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
            return True
        self._command_queue.append({
            "parts": [text], "answers": [], "routes": [], "original_text": text, "file_request": request,
        })
        self._dispatch_command()
        return True

    def _consume_command_mode(self, text):
        """Resolve a pending turn or capture a complete writing request before normalizing words."""
        if not self.dictation_active and mode_control(text, getattr(self, "cfg", {})) == "stop":
            self.stop_command_chain()
            return True
        from luxai.task_intents import is_task_cancel
        cancel = is_task_cancel(text)
        if cancel and getattr(self, "_command_queue", None) and self._command_queue[0].get("editing_file"):
            self.stop_command_chain()
            return True
        if cancel and getattr(self, "_attachment_active", None):
            self._attachment_token += 1
            self._attachment_active = None
            self.cancel_attachment.hide()
            self._resolved_command(self._active_text or text, tr("Обработка файлов отменена."))
            return True
        if getattr(self, "_pending_discord_message", None) is not None:
            self._continue_discord_message(text)
            return True
        if cancel and (getattr(self, "_adaptive_runtime", None) or getattr(self, "_pending_agent_task", None)):
            self._cancel_adaptive_task()
            return True
        if (not self.dictation_active and not self.command_wizard.active
                and not getattr(self, "_pending_agent_task", None)
                and not isinstance(getattr(self, "_remote_text_replies", None), list)
                and getattr(self, "notebook", None) is not None):
            from luxai.personal_memory import parse_note
            from luxai.command_registry import strip_wake_name
            note = parse_note(strip_wake_name(text, self.cfg.get("wake_prefix", "Jarvis")))
            if note:
                try:
                    self.notebook.save(*note)
                    self.online_planner._cache.clear()
                    answer = tr("Сохранено в «Память AI».")
                except (ValueError, OSError):
                    answer = tr("Не удалось сохранить запись. Проверьте длину и удалите секретные данные.")
                self.mic_status.setText(answer)
                self.append_message("Jarvis", answer, "#a5b9dc")
                return True
        if (not self.dictation_active and not self.command_wizard.active
                and getattr(self, "_pending_agent_task", None) is None
                and RequestMixin._queue_file_request(self, text)):
            return True
        if self.dictation_active:
            self._type_voice_chunk(text)
            return True
        if is_dictation_start(text):
            self.dictation_active = True
            prompt = (
                "Режим диктовки включён. Переключитесь в редактор текста. "
                "Я буду печатать услышанное в активном окне; "
                "скажите «стоп», чтобы закончить."
            )
            self.append_message("Jarvis", prompt, "#a5b9dc")
            self.mic_status.setText(tr("Диктовка включена — скажите «стоп» для завершения"))
            return True
        if self.command_wizard.active:
            self._wizard_handle_answer(text)
            return True
        if is_create_command_request(text):
            self.start_voice_command_wizard()
            return True
        pending = getattr(self, "_pending_agent_task", None)
        if pending is not None:
            self._pending_agent_task = None
            runtime = pending["runtime"]
            runtime.apply_answer(text)
            if self._command_queue and not self._command_queue[0]["parts"]:
                self._finish_command_group()
            self._command_queue.insert(0, {
                "parts": [runtime.goal], "answers": [], "routes": [], "original_text": text,
                "adaptive_resume": {**pending, "clarification": text},
            })
            self._dispatch_command()
            return True
        return False

    def _dispatch_delayed_key(self, text):
        """A complete timed key command stays local and never holds up another task."""
        from luxai.delayed_keys import parse_request
        prefix = self.cfg.get("wake_prefix", "Jarvis")
        request = parse_request(text, prefix)
        remote = isinstance(getattr(self, "_remote_text_replies", None), list)
        bar = getattr(self, "delayed_key", None)
        if request is None and bar is not None and not remote:
            request = bar.take_answer(text, prefix)
        if request is None:
            return False
        language = reply_language(self.cfg, text)
        if remote:
            self.append_message("Jarvis", tr("Управляйте отложенным нажатием с этого компьютера.", language),
                                "#a5b9dc")
            return True
        from luxai.command_registry import phrase_matches
        options = _command_match_options(self.cfg)
        if self.command_registry.disabled_match(text, prefix, **options):
            answer = tr("Эта команда отключена в библиотеке команд.", language)
        else:
            saved = self.command_registry.match(text, prefix, **options)
            if saved and not saved.get("learned") and phrase_matches(saved, text, prefix):
                return False
            answer = self.delayed_key.handle(request, language)
        self.append_message("Jarvis", answer, "#a5b9dc")
        self.mic_status.setText(answer)
        if self.cfg.get("tts_enabled", True):
            self._queue_speech(answer, language)
        return True

    def _dispatch_text_extension(self, text):
        """Give enabled extensions the first turn for their own commands."""
        # Timers and alarms (extension). Saved commands with the same phrase win.
        runtime = getattr(self, "extensions_runtime", None)
        if runtime is not None and not self._saved_command_matches(text):
            try:
                reply = runtime.handle_text_request(text)
            except Exception as exc:  # one broken extension must not stop the command queue (audit #33)
                reply = tr("Расширение не смогло выполнить запрос: ") + f"{type(exc).__name__}"
            from luxai.runtime_common import AsyncReply
            if isinstance(reply, AsyncReply):
                self.mic_status.setText(tr("Перевожу…") if reply == "…" else str(reply))
                return True
            if reply:
                # A translation is spoken in its own language (an English one with the English voice).
                taken = getattr(runtime, "take_reply_language", None)
                taken = taken() if callable(taken) else None
                spoken_language = taken if isinstance(taken, str) and taken else reply_language(self.cfg, text)
                self.append_message("Jarvis", reply, "#a5b9dc")
                self.mic_status.setText(reply.split("\n")[0])
                if self.cfg.get("tts_enabled", True):
                    self._queue_speech(reply, spoken_language)
                return True
        return False

    def run_command(self, text):
        """Queue multi-part commands, routing unfamiliar ones off the UI thread."""
        text = str(text or "").strip()
        if not text:
            return
        if RequestMixin._consume_command_mode(self, text):
            return
        if RequestMixin._dispatch_delayed_key(self, text):
            return
        # 0.4.4i: «микро в дс» = «микрофон в дискорде». Only here, after dictation, a Discord message being
        # composed and answers to Jarvis's questions, so text that is sent or typed as it is stays untouched.
        from luxai.short_names import expand_short_names
        from luxai.streamer import obs_request
        # A scene name such as "DS" or "Mic" is literal, not an app/device abbreviation.
        obs = obs_request(text, self.cfg.get("wake_prefix", "Jarvis"))
        from luxai.smart_home import home_request
        if (not obs or obs[0] != "scene") and not home_request(text, self.cfg.get("wake_prefix", "Jarvis")):
            text = expand_short_names(text)
        if RequestMixin._dispatch_text_extension(self, text):
            return
        self.apply_settings()
        # "You missed, try again" is meaningful feedback about the LAST
        # desktop goal, not a new small-talk request. Retry from a NEW image
        # rather than replaying yesterday's click coordinates or old macro.
        from luxai.visual_reasoner import is_visual_feedback
        import time
        retry_feedback = ""
        window_recovery_app = ""
        old = getattr(self, "_last_visual_goal", None)
        age = time.monotonic() - getattr(self, "_last_visual_goal_at", 0.0)
        if old and 0 <= age <= 600:
            from luxai.discord_window_state import is_background_window_correction
            if (is_background_window_correction(text)
                    and re.search(r"(?:discord|дискорд\w*)", old, re.I)):
                # User corrected PROCESS existence versus visible WINDOW.
                # Recover the app window only; never auto-send a message
                # that happened to be included in the earlier request.
                window_recovery_app = "discord"
            elif is_visual_feedback(text):
                retry_feedback, text = text, old
        if len(self._command_queue) >= 8:
            self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
            return
        pieces = [text]
        connectors = [
            word.strip() for word in self.cfg.get("command_chain_words", "и затем, потом").split(",")
            if word.strip()
        ]
        from luxai.office_shortcuts import office_draft_kind
        if office_draft_kind(text, self.cfg.get("wake_prefix", "Jarvis")):
            connectors = []
        elif isinstance(self.command_registry, CommandRegistry):
            chain_words = list(dict.fromkeys(connectors + [
                "и затем", "потом", "и", "and then", "then", "and", "și apoi", "si apoi", "apoi", "și", "si",
            ]))
            prefix = self.cfg.get("wake_prefix", "Jarvis")
            matching = _command_match_options(self.cfg)
            if self.command_registry.chain_blocked(text, prefix, chain_words, **matching):
                self.append_message("Jarvis", tr("Для этой команды отключена связка с другими командами."), "#a5b9dc")
                return
            saved_chain = self.command_registry.match_chain(text, prefix, chain_words, **matching)
            if len(saved_chain) == 1:
                # Preserve a complete saved phrase containing conjunctions,
                # while retaining dedicated native/verified routing priority.
                connectors = []
            elif len(saved_chain) > 1:
                self._command_queue.append({
                    "parts": [(item.get("phrases") or [item["title"]])[0] for item in saved_chain],
                    "saved_entries": list(saved_chain), "answers": [], "routes": [], "original_text": text,
                })
                self._dispatch_command()
                return
        from luxai.task_intents import steam_self_nickname_request
        from luxai.discord_headphones_visual import discord_headphones_mode
        from luxai.discord_call_visual import detect_discord_call_request
        if (steam_self_nickname_request(text) or discord_headphones_mode(text)
                or detect_discord_call_request(text)):
            # The app-open + observation part is ONE indivisible goal.
            connectors = []
        if needs_live_macro_planning(text):
            # Preserve multi-step intent even when cloud AI is disabled:
            # never execute the first standalone screenshot and lose the rest.
            # previously discarded interdependent screen actions.
            connectors = []
        for connector in connectors:
            next_parts = []
            for part in pieces:
                next_parts.extend(
                    re.split(r"\s+" + re.escape(connector) + r"\s+", part, flags=re.IGNORECASE)
                )
            pieces = next_parts
        pieces = [part.strip() for part in pieces if part.strip()]
        if not pieces or len(pieces) > 4:
            pieces = [text]
        self._command_queue.append({
            "parts": pieces, "answers": [], "routes": [],
            "original_text": text, "visual_feedback": retry_feedback,
            "window_recovery_app": window_recovery_app,
        })
        self._dispatch_command()

    def _ask_discord_message_details(self, text, details):
        """Keep a high-level send task while asking only for missing data."""
        self._pending_discord_message = {
            "source": text, "recipient": details.get("recipient", ""),
            "message": details.get("message", ""), "missing": list(details["missing"]),
        }
        field = details["missing"][0]
        language = reply_language(self.cfg, text)
        if field == "recipient":
            question = {"ru": "Кому написать в Discord? Назовите пользователя или его отображаемое имя.",
                        "en": "Who should receive the Discord message? Say their username or display name.",
                        "ro": "Cui să-i scriu în Discord? Spune numele utilizatorului sau numele afișat."}[language]
        else:
            question = {"ru": "Какой точный текст отправить пользователю {name}?",
                        "en": "What exact message should I send to {name}?",
                        "ro": "Ce mesaj exact să-i trimit lui {name}?"}[language].format(name=details["recipient"])
        if self._command_queue:
            current = self._command_queue[0]
            if current["parts"]:
                self._command_queue.insert(1, {"parts": list(current["parts"]), "answers": [], "routes": [],
                                               "original_text": current.get("original_text", text)})
                current["parts"].clear()
            current["outcome_status"] = "waiting"
        self._current_route = "Discord: уточнение сообщения"
        self._resolved_command(text, question)

    def _continue_discord_message(self, answer):
        from luxai.macro_planner import discord_message_details
        from luxai.discord_screen_review import validate_discord_review_user
        from luxai.discord_research import validate_discord_plain_message
        from luxai.task_intents import is_task_cancel
        pending = self._pending_discord_message
        if is_task_cancel(answer):
            self._pending_discord_message = None
            self.append_message("Jarvis", {"ru": "Сообщение не отправлено. Задача отменена.",
                                           "en": "Message not sent. Task cancelled.",
                                           "ro": "Mesajul nu a fost trimis. Sarcina a fost anulată."}[reply_language(self.cfg, pending["source"])], "#a5b9dc")
            self._dispatch_command()
            return
        details = {"recipient": pending["recipient"], "message": pending["message"]}
        corrected = discord_message_details(answer)
        if corrected and not corrected["cancelled"]:
            for key in details:
                if corrected.get(key):
                    details[key] = corrected[key]
        else:
            field = pending["missing"][0]
            try:
                details[field] = validate_discord_review_user(answer) if field == "recipient" else validate_discord_plain_message(answer)
            except ValueError:
                pass
        details["missing"] = [key for key in ("recipient", "message") if not details[key]]
        details["cancelled"] = bool(corrected and corrected["cancelled"])
        source = pending["source"] + "\nUser clarification: " + answer
        self._pending_discord_message = None
        if self._command_queue and not self._command_queue[0]["parts"]:
            self._finish_command_group()
        self._command_queue.insert(0, {"parts": [source], "answers": [], "routes": [],
                                       "original_text": pending["source"], "discord_message_details": details})
        self._dispatch_command()

    def _resolved_command(self, text, answer):
        # A cancelled request can still finish its native/network call. Its
        # late result must not complete or advance a newly queued request.
        if (not self._command_queue or not self._processing
                or text != self._active_text):
            return
        group = self._command_queue[0]
        group["answers"].append(str(answer or ""))
        try:
            from luxai.avatar import looks_failed
            failed = group.get("outcome_status") == "failed" or looks_failed(answer)
            if failed and hasattr(self, "extensions_runtime"):
                self.extensions_runtime.avatar_event("error")
            if hasattr(self, "extensions_runtime") and str(answer or "").strip():
                self.extensions_runtime.pet_event("error" if failed else "done")
        except Exception:
            pass
        group["routes"].append(self._current_route or tr("локально"))
        self._current_route = ""
        self._processing = False
        self._active_text = None
        from luxai.command_outcome import is_cancelled
        if is_cancelled(answer):  # audit 7 #4: Jarvis' own cancel reply, not any «cancelled» word
            group["parts"].clear()
        QTimer.singleShot(0, self._dispatch_command)

    def _finish_command_group(self):
        if not self._command_queue:
            return
        group = self._command_queue.pop(0)
        result = "\n".join(answer for answer in group["answers"] if answer).strip()
        routes = list(dict.fromkeys(route for route in group["routes"] if route))
        from luxai.command_outcome import is_failed
        status = group.get("outcome_status")
        failed = status == "failed" or any(is_failed(answer) for answer in group["answers"] if answer)
        if result:
            self.append_message("Jarvis", result, "#a5b9dc")
            if getattr(self, "extensions_runtime", None) is not None:
                self.extensions_runtime.island_reply(result)
            if failed and status != "waiting":
                self.mic_status.setText({"ru": "Команда не выполнена.", "en": "Command failed.",
                                         "ro": "Comanda a eșuat."}[reply_language(self.cfg)])
            elif status and status != "completed":
                self.mic_status.setText({"ru": "Ожидаю ответ." if status == "waiting" else "Выполнение не подтверждено.",
                                        "en": "Waiting for your answer." if status == "waiting" else "Completion is unverified.",
                                        "ro": "Aștept răspunsul tău." if status == "waiting" else "Finalizarea nu este verificată."}[reply_language(self.cfg)])
            else:
                self.mic_status.setText(tr("Готово:") + " " + (", ".join(tr(route) for route in routes) or tr("локально")))
            origin = group.get("origin") or {}
            if self.cfg.get("tts_enabled", True) and origin.get("speak", True) and not group.get("quiet"):
                self._queue_speech(result, reply_language(self.cfg, group.get("original_text", "")))
        else:
            self.mic_status.setText("")
        if group.get("origin") and getattr(self, "extensions_runtime", None) is not None:
            self.extensions_runtime.remote_command_finished(
                group["origin"], result, ok=not failed and status in (None, "completed"))
        QTimer.singleShot(0, self._dispatch_command)

    def _mark_command_failed(self):
        """Carry explicit action failures past localized messages and earlier successful steps."""
        queue = getattr(self, "_command_queue", None)
        if queue:
            queue[0]["outcome_status"] = "failed"
            queue[0].get("parts", []).clear()
