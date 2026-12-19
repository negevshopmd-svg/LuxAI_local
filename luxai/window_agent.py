"""AI task execution, checkpoint recovery, file editing and model replies."""

import threading

from PySide6.QtWidgets import QMainWindow

from luxai.api_providers import PROVIDERS
from luxai.intent_routing import is_operational_request, suspicious_completion_reply
from luxai.response_language import reply_language
from luxai.ui_i18n import tr
from luxai.voice_desktop import read_screen_locally
from luxai.weather_service import get_weather_report


class AgentMixin:
    def _agent_init(self):
        self.online_plan_ready.connect(self._on_online_plan)
        self.direct_task_ready.connect(self._on_direct_task_ready)
        self.file_edit_ready.connect(self._on_file_edit_ready)
        self.steam_game_ready.connect(self._on_steam_game_ready)
        self.steam_profile_ready.connect(self._on_steam_profile_ready)
        self.visual_reasoner_ready.connect(self._on_visual_reasoner_ready)
        self.adaptive_task_ready.connect(self._on_adaptive_task_ready)
        self.adaptive_task_progress.connect(self._on_adaptive_progress)
        self.local_reply_ready.connect(self._on_local_reply)
        self._last_visual_goal = None
        self._last_visual_goal_at = 0.0
        self._adaptive_token = None
        self._adaptive_runtime = None
        self._pending_agent_task = None

    def resume_saved_task(self, task_id):
        from luxai.desktop_agent import DesktopRuntime
        if self._closed or self._processing or getattr(self, "_pending_discord_message", None):
            return False
        pending = getattr(self, "_pending_agent_task", None)
        if pending and pending["task_id"] != task_id:
            return False
        memory = self._task_memory()
        task = memory.get_task(task_id)
        if not task:
            raise ValueError("Unknown task")
        runtime = DesktopRuntime(task["goal"], self.online_planner, self.cfg,
                                 preferred_hwnd=getattr(self, "_last_external_hwnd", 0))
        if task["state"] == "waiting":
            question = task.get("checkpoint", {}).get("pending_question")
            if not question:
                raise ValueError("Missing question")
            if not pending:
                runtime.restore_checkpoint(task["checkpoint"])
                self._pending_agent_task = {"task_id": task_id, "runtime": runtime}
                self._adaptive_runtime = runtime
            self.append_message("Jarvis", question, "#a5b9dc")
            self.mic_status.setText(question)
            return True
        if pending or self._command_queue:
            return False
        memory.reopen(task_id)
        self._command_queue.append({
            "parts": [task["goal"]], "answers": [], "routes": [], "original_text": task["goal"],
            "adaptive_resume": {"runtime": runtime, "task_id": task_id, "clarification": None},
        })
        self._dispatch_command()
        return True

    def _direct_task_worker(self, text, mode):
        try:
            if mode == "weather":
                answer = get_weather_report(
                    text, default_city=self.cfg.get("weather_city", "Кишинёв")
                )
                if not answer:
                    answer = "Не удалось распознать запрос о погоде."
            elif mode == "screen":
                answer = read_screen_locally(self.cfg.get("tesseract_path", ""))
            else:
                answer = "Неизвестное локальное действие."
        except Exception as exc:
            if mode == "weather":
                answer = (
                    "Не удалось получить актуальный прогноз от Open-Meteo: "
                    f"{type(exc).__name__}: {str(exc)[:180]}. "
                    "Для прогноза нужен интернет, но API-ключ Gemini не требуется."
                )
            else:
                answer = f"Не удалось прочитать экран: {type(exc).__name__}: {str(exc)[:180]}"
        if not self._closed:
            try:
                self.direct_task_ready.emit(text, mode, answer)
            except RuntimeError:
                pass

    def _on_direct_task_ready(self, text, mode, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = ("Windows: локальная команда" if mode == "native"
                               else "Open-Meteo" if mode == "weather" else "локальный OCR")
        self._resolved_command(text, answer)

    def _start_draft_reply(self, text):
        """Write an answer in chat without planning desktop actions or typing into another app."""
        from luxai.response_language import language_instruction
        language = reply_language(self.cfg, text)
        generation = self._command_generation
        fallback = bool(self.cfg.get("local_llm_fallback_enabled", True))
        task = ("Compose the text or example code requested by the user. Do not run commands or claim to have "
                "changed files. " + language_instruction(language))

        def run():
            try:
                answer = self.online_planner.rewrite_text(text, task)
                if not answer and not self._closed and generation == self._command_generation:
                    answer = self.agent.handle_chat(text, draft=True) if fallback else {
                        "ru": "Не удалось подготовить текст. Проверьте подключение к облачному AI.",
                        "en": "I could not draft the text. Check the cloud AI connection.",
                        "ro": "Nu am putut redacta textul. Verifică legătura cu AI-ul cloud.",
                    }[language]
            except Exception as exc:
                answer = self._error_message(exc)
            if not self._closed and generation == self._command_generation:
                try:
                    self.local_reply_ready.emit(text, answer, generation)
                except RuntimeError:
                    pass

        self._current_route = {"ru": "ответ в чате", "en": "chat reply", "ro": "răspuns în chat"}[language]
        threading.Thread(target=run, daemon=True, name="JarvisChatDraft").start()

    def _start_file_edit(self, text, request):
        from luxai.file_edits import message
        language = reply_language(self.cfg, text)
        self._command_queue[0]["editing_file"] = True
        self.agent.last_execution_success = False
        self.mic_status.setText(message("checking", language))
        self._file_edit_worker(self._command_generation, text, language, request)

    def _file_edit_worker(self, generation, text, language, work):
        from luxai.file_edits import FileResult, PreparedEdit, commit, prepare
        agent = self.agent
        last = dict(agent.last_file or {})

        def cancelled():
            return self._closed or self._command_generation != generation

        def run():
            if cancelled():
                return
            try:
                if isinstance(work, PreparedEdit):
                    result = commit(work, confirmed=True, cancelled=cancelled)
                else:
                    result = prepare(work, last, language, agent, cancelled)
            except Exception:
                result = FileResult("write" if isinstance(work, PreparedEdit) else "read", work.name
                                    if isinstance(work, PreparedEdit) else work.target)
            if not cancelled():
                try:
                    self.file_edit_ready.emit(generation, text, language, result)
                except RuntimeError:
                    pass

        threading.Thread(target=run, daemon=True, name="JarvisFileEdit").start()

    def _on_file_edit_ready(self, generation, text, language, result):
        from luxai.file_edits import FileResult, PreparedEdit
        if (self._closed or generation != self._command_generation or not self._processing
                or self._active_text != text or not self._command_queue):
            return
        if isinstance(result, PreparedEdit):
            # GUI file edits have their own before/after review, including in full-access mode.
            if isinstance(self, QMainWindow):
                from luxai.ui_file_center import review_edit
                approved = review_edit(self, result)
            else:
                approved = self.confirm_action(result.question)
            # The dialog runs a nested event loop. A stop or new request invalidates this approval.
            if self._closed or generation != self._command_generation:
                return
            if approved:
                self._file_edit_worker(generation, text, language, result)
                return
            result = FileResult("cancelled")
        self._command_queue[0].pop("editing_file", None)
        if not result.ok:
            self._command_queue[0]["outcome_status"] = "failed"
        self._current_route = {"ru": "локальные файлы", "en": "local files", "ro": "fișiere locale"}[language]
        self._resolved_command(text, self.agent.finish_file_edit(text, result, language))

    def _start_native_plan(self, text, plan):
        """Approve one explicit local request on Qt, then verify it off-thread."""
        from luxai.steam_games import GAMES
        language = reply_language(self.cfg, text)
        title = GAMES.get(plan["target"], (None, plan["target"]))[1]
        if plan["action"] in ("create_file", "create_folder"):
            title = f'{plan["target"]} ({plan["location"]})'
        verbs = {
            "create_file": {"ru": "Создать файл", "ro": "Creează fișierul", "en": "Create file"},
            "create_folder": {"ru": "Создать папку", "ro": "Creează dosarul", "en": "Create folder"},
            "launch_game": {"ru": "Запустить", "ro": "Pornește", "en": "Launch"},
            "steam_verified": {"ru": "Запустить", "ro": "Pornește", "en": "Launch"},
            "close_app": {"ru": "Закрыть", "ro": "Închide", "en": "Close"},
            "set_system_volume": {"ru": "Громкость Windows", "ro": "Volumul Windows", "en": "Windows volume"},
            "get_system_volume": {"ru": "Прочитать громкость Windows", "ro": "Citește volumul Windows", "en": "Read Windows volume"},
        }
        if plan["action"] not in verbs:
            raise ValueError("Unsupported direct native plan")
        question = f'{verbs[plan["action"]][language]} {title}'.strip()
        if not self.confirm_action(question):
            self._resolved_command(text, {"ru": "Действие отменено.", "ro": "Acțiune anulată.", "en": "Action cancelled."}[language])
            return
        self.mic_status.setText({"ru": "Выполняю и проверяю локальную команду…", "ro": "Execut și verific comanda locală…", "en": "Executing and verifying the local command…"}[language])
        threading.Thread(target=self._native_plan_worker, args=(text, dict(plan)),
                         daemon=True, name="JarvisNativeCommand").start()

    def _native_plan_worker(self, text, plan):
        try:
            # Only the exact typed plan approved above reaches this worker.
            # Native verification may wait; no Qt dialog runs on this thread.
            answer = self.agent.execute_plan(
                text, plan, confirm_callback=lambda _: not self._closed,
            )
            if answer is None:
                raise ValueError("Native request could not be executed")
        except Exception as exc:
            answer = self._error_message(exc)
        if not self._closed:
            try:
                self.direct_task_ready.emit(text, "native", str(answer))
            except RuntimeError:
                pass

    def _allow_cloud_screenshots(self):
        """Request permission once per run, not for every screenshot."""
        if getattr(self, "_visual_upload_consent_session", False):
            return True
        approved = self.confirm_action(
            "⚠ Разрешить отправку снимков окон выбранному облачному AI "
            "для визуальных команд до закрытия Jarvis? Изображения могут "
            "содержать личные сообщения и другие данные. Локальные снимки "
            "не отправляются. Отправка сообщений по-прежнему требует "
            "отдельного подтверждения."
        )
        if approved:
            self._visual_upload_consent_session = True
        return bool(approved)

    def _start_visual_reasoner(self, text, feedback=""):
        self._start_adaptive_task(text, feedback=feedback)

    def _task_memory(self):
        from luxai.task_memory import TaskMemory
        if getattr(self, "_agent_memory", None) is None:
            self._agent_memory = TaskMemory()
        return self._agent_memory

    def _restore_pending_adaptive_task(self):
        """Offer the saved question after restart without replaying actions."""
        if self._closed or getattr(self, "_pending_agent_task", None) or self._processing:
            return
        try:
            saved = self._task_memory().latest_waiting_task()
            if not saved:
                return
            checkpoint = saved.get("checkpoint", {})
            question = checkpoint.get("pending_question", "")
            if not question:
                return
            from luxai.desktop_agent import DesktopRuntime
            runtime = DesktopRuntime(saved["goal"], self.online_planner, self.cfg)
            runtime.restore_checkpoint(checkpoint)
            self._pending_agent_task = {"task_id": saved["id"], "runtime": runtime}
            self._adaptive_runtime = runtime
            notice = {"ru": "Продолжение сохранённой задачи: ", "en": "Continue the saved task: ",
                      "ro": "Continuarea sarcinii salvate: "}[reply_language(self.cfg, saved["goal"])]
            self.append_message("Jarvis", notice + saved["goal"] + "\n" + question, "#a5b9dc")
            self.mic_status.setText(question)
        except (ValueError, OSError):
            # Preserve unreadable memory and keep ordinary commands available.
            self.mic_status.setText({"ru": "Не удалось прочитать память задач.", "en": "Task memory could not be read.",
                                     "ro": "Memoria sarcinilor nu a putut fi citită."}[reply_language(self.cfg)])

    def _start_adaptive_task(self, text, *, runtime=None, task_id=None, clarification=None, feedback=""):
        from luxai.desktop_agent import DesktopRuntime
        import uuid
        token = uuid.uuid4().hex
        self._adaptive_token = token
        if runtime is None:
            runtime = DesktopRuntime(text, self.online_planner, self.cfg,
                                     preferred_hwnd=getattr(self, "_last_external_hwnd", 0),
                                     screenshots_allowed=getattr(self, "_visual_upload_consent_session", False))
        self._adaptive_runtime = runtime
        runtime.feedback = feedback
        self._current_route = "AI → инструмент → наблюдение → проверка"
        self.mic_status.setText({"ru": "Планирую следующий проверяемый шаг…", "en": "Planning the next verifiable step…", "ro": "Planific următorul pas verificabil…"}[reply_language(self.cfg, text)])
        threading.Thread(target=self._adaptive_task_worker,
                         args=(token, text, runtime, task_id, clarification, feedback),
                         daemon=True, name="JarvisAdaptiveTask").start()

    def _on_steam_game_ready(self, token, text, plan):
        if self._closed or self._adaptive_token != token or not self._processing or self._active_text != text:
            return
        self._adaptive_token = None
        self._adaptive_runtime = None
        self._start_native_plan(text, plan)

    def _adaptive_task_worker(self, token, text, runtime, task_id, clarification, feedback):
        from luxai.desktop_agent import CloudTaskDecider
        from luxai.task_agent import run_task, TaskResult
        try:
            if not (task_id or clarification or feedback or runtime.cancel_event.is_set()):
                from luxai.command_registry import APP_TARGETS
                from luxai.steam_games import installed_steam_game, steam_launch_title
                title = steam_launch_title(text)
                match = (installed_steam_game(title) if title and
                         getattr(runtime, "direct_app", None) not in APP_TARGETS else None)
                if match is not None:
                    if not self._closed and self._adaptive_token == token and not runtime.cancel_event.is_set():
                        appid, name = match
                        self.steam_game_ready.emit(token, text, {
                            "action": "steam_verified", "target": name, "appid": appid,
                        })
                    return
            memory = self._task_memory()
            from luxai.ui_memory import progress_label

            def progress(event):
                stage = progress_label(event)
                if stage:
                    self.adaptive_task_progress.emit(token, stage)

            result = run_task(text, CloudTaskDecider(runtime), runtime, memory=memory,
                              task_id=task_id, clarification=clarification,
                              cancelled=lambda: self._closed or self._adaptive_token != token or runtime.cancel_event.is_set(),
                              progress=progress)
            if feedback and result.task_id:
                memory.record_feedback(result.task_id, feedback)
            if result.verified and runtime.executed_steps:
                try:
                    memory.save_procedure(result.task_id, runtime.executed_steps,
                                          {"kind": "verified_goal", "summary": result.summary}, approved=True)
                except (ValueError, OSError):
                    # A verified current result is not undone by an optional
                    # learning failure. Tool authority is never learned here.
                    pass
        except Exception as exc:
            result = TaskResult(task_id or "", "failed", f"{type(exc).__name__}: {str(exc)[:300]}")
        if not self._closed:
            try:
                self.adaptive_task_ready.emit(token, text, result)
            except RuntimeError:
                pass

    def _on_adaptive_progress(self, token, stage):
        if token == self._adaptive_token and self._processing and not self._closed:
            self.mic_status.setText("Jarvis: " + stage)

    def _on_adaptive_task_ready(self, token, text, result):
        if self._closed or token != self._adaptive_token or not self._processing or self._active_text != text:
            return
        runtime = self._adaptive_runtime
        self._adaptive_token = None
        if runtime and runtime.screenshots_allowed:
            self._visual_upload_consent_session = True
        if result.status == "waiting":
            self._pending_agent_task = {"task_id": result.task_id, "runtime": runtime}
            if self._command_queue and self._command_queue[0]["parts"]:
                current = self._command_queue[0]
                self._command_queue.insert(1, {
                    "parts": list(current["parts"]), "answers": [], "routes": [],
                    "original_text": current.get("original_text", ""),
                })
                current["parts"].clear()
            answer = result.question
        else:
            self._pending_agent_task = None
            answer = result.summary
            if result.status != "completed":
                observed = next((step.get("summary", "") for step in reversed(result.steps) if step.get("summary")), "")
                prefix = {
                    "ru": "Результат пока не подтверждён.", "en": "The result is not yet verified.", "ro": "Rezultatul nu este încă verificat.",
                }[reply_language(self.cfg, text)]
                answer = prefix + " " + (observed or answer)
            self._adaptive_runtime = None
        if self._command_queue:
            self._command_queue[0]["outcome_status"] = result.status
        self._resolved_command(text, answer)

    def _cancel_adaptive_task(self):
        pending = getattr(self, "_pending_agent_task", None)
        runtime = getattr(self, "_adaptive_runtime", None) or (pending or {}).get("runtime")
        if runtime:
            runtime.cancel_event.set()
        if pending:
            try:
                self._task_memory().set_state(pending["task_id"], "cancelled", summary="Cancelled by user")
            except (ValueError, OSError):
                pass
        self._pending_agent_task = None
        self._adaptive_runtime = None
        self._adaptive_token = None
        answer = {"ru": "Задача отменена.", "en": "Task cancelled.", "ro": "Sarcina a fost anulată."}[reply_language(self.cfg)]
        if self._processing and self._active_text:
            self._resolved_command(self._active_text, answer)
        else:
            self.append_message("Jarvis", answer, "#a5b9dc")
            self.mic_status.setText(answer)
            self._dispatch_command()

    def _visual_reasoner_worker(self, text, feedback):
        try:
            from luxai.visual_reasoner import run_visual_reasoner
            answer = run_visual_reasoner(
                self.online_planner, text, feedback=feedback,
                preferred_hwnd=getattr(self, "_last_external_hwnd", 0),
                cancelled=lambda: (
                    self._closed or not self._processing
                    or self._active_text != text
                ),
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = (
                "Визуальная задача остановлена: " +
                f"{type(exc).__name__}: {str(exc)[:180]}"
            )
        except Exception:
            answer = "Визуальный агент остановился без подтверждённого результата."
        if not self._closed:
            try:
                self.visual_reasoner_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_visual_reasoner_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "AI: наблюдение → действие → проверка"
        self._resolved_command(text, answer)

    def _start_steam_profile_lookup(self, text):
        """Native Steam activation followed by consented visual account read."""
        self._current_route = "Steam: проверка своего аккаунта"
        if not self.online_planner.enabled():
            self._resolved_command(
                text, tr("Для чтения имени в Steam требуется онлайн AI с анализом изображений.")
            )
            return
        if not self._allow_cloud_screenshots():
            self._resolved_command(text, tr("Анализ окна Steam отменён."))
            return
        self.mic_status.setText(tr("Открываю Steam и проверяю имя аккаунта…"))
        threading.Thread(
            target=self._steam_profile_worker,
            args=(text,), daemon=True, name="JarvisSteamOwnProfile",
        ).start()

    def _steam_profile_worker(self, text):
        try:
            from luxai.steam_profile_visual import read_own_steam_nickname
            result = read_own_steam_nickname(
                self.online_planner,
                cancelled=lambda: self._closed or not self._processing
                or self._active_text != text,
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            result = "Не удалось подтвердить ник в Steam: " + str(exc)[:180]
        except Exception:
            result = "Не удалось безопасно проверить ник в окне Steam."
        if not self._closed:
            try:
                self.steam_profile_ready.emit(text, result)
            except RuntimeError:
                pass

    def _on_steam_profile_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Steam: прочитано из окна аккаунта"
        self._resolved_command(text, answer)

    def _online_thread(self, text, history, generation=None):
        try:
            proposal = self.online_planner.plan(text, history=history)
        except Exception:
            proposal = None
        if (not self._closed and (generation is None
                or generation == getattr(self, "_command_generation", 0))):
            try:
                self.online_plan_ready.emit(text, proposal, getattr(self, "_command_generation", 0) if generation is None else generation)
            except RuntimeError:
                pass

    def _on_online_plan(self, text, proposal, generation=None):
        if generation is not None and generation != getattr(self, "_command_generation", 0):
            return
        if self._closed or not self._processing or text != self._active_text:
            return
        provider = self.cfg.get("online_provider", "openai")
        label = PROVIDERS.get(provider, {}).get("label", provider)
        if not proposal:
            error = self.online_planner.last_error or "не удалось получить план"
            self.mic_status.setText(tr("Ошибка онлайн-планировщика:") + " " + error)
            self._safe_local_fallback(text, f"{label}: {error}")
            return

        if (
            proposal.get("action") == "reply"
            and is_operational_request(text)
            and suspicious_completion_reply(proposal.get("reply", ""))
        ):
            # An LLM claiming an action succeeded is NOT an execution trace.
            self._safe_local_fallback(
                text,
                f"{label} прислал текст вместо исполняемого плана",
            )
            return

        self.mic_status.setText(
            tr("Шаг 2/2: локальный исполнитель выполняет план {0}…").format(label)
        )
        try:
            answer = self.agent.execute_plan(
                text, proposal, confirm_callback=self.confirm_action,
            )
        except Exception as exc:
            answer = f"Локальный исполнитель завершился ошибкой: {exc}"
        if answer is not None:
            if getattr(self.agent, "last_execution_success", False):
                learned = self.command_registry.learn(
                    text, proposal, success=True,
                )
                if learned:
                    self.commands_page.refresh()
            self._current_route = "Gemini → Windows" if provider == "gemini" else (label + " → Windows")
            self._resolved_command(text, answer)
        else:
            self._safe_local_fallback(
                text, f"план {label} не поддержан локальным исполнителем",
            )

    def _start_local_chat(self, text, reason=""):
        if not self.cfg.get("local_llm_fallback_enabled", True):
            self._current_route = "без тяжёлой модели"
            answer = {
                "ru": "Облачный ИИ недоступен. Проверьте API-ключ и соединение. Простые команды работают без ИИ.",
                "en": "Cloud AI is unavailable. Check your API key and connection. Simple commands work without AI.",
                "ro": "AI-ul cloud nu este disponibil. Verifică cheia API și conexiunea. Comenzile simple funcționează fără AI.",
            }[reply_language(self.cfg, text)]
            self._resolved_command(text, answer)
            return
        self._current_route = "локальный GGUF"
        suffix = f" ({reason})" if reason else ""
        self.mic_status.setText(tr("Локальный ИИ готовит ответ…") + suffix)
        threading.Thread(
            target=self._local_thread, args=(text,),
            kwargs={"generation": getattr(self, "_command_generation", 0)},
            daemon=True, name="JarvisLocalChat",
        ).start()

    def _local_thread(self, text, generation=None):
        try:
            answer = self.agent.handle_chat(text)
        except Exception as exc:
            answer = self._error_message(exc)
        if (not self._closed and (generation is None
                or generation == getattr(self, "_command_generation", 0))):
            try:
                self.local_reply_ready.emit(text, answer, getattr(self, "_command_generation", 0) if generation is None else generation)
            except RuntimeError:
                pass

    def _on_local_reply(self, text, answer, generation=None):
        if generation is not None and generation != getattr(self, "_command_generation", 0):
            return
        if not self._closed and self._processing and text == self._active_text:
            self._resolved_command(text, answer)

    def _error_message(self, exc):
        language = reply_language(self.cfg, getattr(self, "_active_text", "") or "")
        prefix = {"ru": "Ошибка", "en": "Error", "ro": "Eroare"}[language]
        if isinstance(exc, ModuleNotFoundError) and exc.name == "llama_cpp":
            return {
                "ru": "Локальный движок ещё не готов. Он подготавливается автоматически при запуске и обновлении. Простые команды работают.",
                "en": "The local engine is not ready yet. It is prepared automatically at startup and during updates. Simple commands still work.",
                "ro": "Motorul local nu este încă pregătit. Se pregătește automat la pornire și actualizare. Comenzile simple funcționează.",
            }[language]
        if isinstance(exc, ModuleNotFoundError):
            package = str(exc.name or "unknown")[:80]
            message = {
                "ru": f"Отсутствует модуль {package}. Запустите install_windows.bat для восстановления зависимостей.",
                "en": f"Missing module {package}. Run install_windows.bat to repair dependencies.",
                "ro": f"Lipsește modulul {package}. Rulează install_windows.bat pentru repararea dependențelor.",
            }
            return message[language]
        return f"{prefix}: {exc}"
