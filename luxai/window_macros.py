"""Saved action sequencing, visual steps and direct macros."""

from typing import ClassVar
import threading

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QSystemTrayIcon

from luxai.action_catalog import describe_step
from luxai.discord_research import detect_research_dm_request
from luxai.discord_screen_review import detect_discord_screen_review, looks_like_discord_screen_review
from luxai.response_language import reply_language
from luxai.screen_interact import _foreground_hwnd, _valid_external_window
from luxai.ui_i18n import tr
from luxai.visual_click import capture_window, click_visual_target, find_visual_target, parse_click_target
from luxai.win32 import get_user32
from luxai.window_requests import RequestMixin


class MacroMixin:
    def _macros_init(self):
        self.macro_step_ready.connect(self._on_macro_step_ready)
        self.visual_step_ready.connect(self._on_visual_step_ready)
        self.research_notepad_ready.connect(self._on_research_notepad_ready)
        self.direct_macro_ready.connect(self._on_direct_macro_ready)

    def _run_saved_steps(self, text, steps):
        """Run a verified command's actions in order, with async QTimer pauses."""
        from luxai.action_catalog import validate_step
        try:
            verified = [validate_step(item) for item in steps]
            if not verified:
                raise ValueError("Недопустимое количество действий")
        except (TypeError, ValueError) as exc:
            self._current_route = "ошибка команды"
            RequestMixin._mark_command_failed(self)
            self._resolved_command(text, tr("Недопустимая команда: {0}").format(exc))
            return
        self._macro_context = {
            "text": text,
            "steps": verified,
            "index": 0,
            "messages": [],
        }
        self._current_route = "готовая команда"
        self._next_macro_step()

    def _schedule_macro_step(self, milliseconds, context):
        # Timers from a stopped macro must not advance a later macro that
        # happens to start before the old delay expires.
        QTimer.singleShot(milliseconds, lambda: self._next_macro_step()
                          if getattr(self, "_macro_context", None) is context else None)

    def _macro_cloud_ready(self, ctx, no_ai_message, refused_message):
        """A visual macro step needs an image-capable AI and the screenshot consent (audit #44: shared check)."""
        if not self.online_planner.enabled():
            ctx["messages"].append(no_ai_message)
            self._finish_visual_macro()
            return False
        if not self._allow_cloud_screenshots():  # the consent question for cloud screenshots
            ctx["messages"].append(refused_message)
            self._finish_visual_macro()
            return False
        return True

    def _next_macro_step(self):
        if self._closed or not self._processing:
            return
        ctx = getattr(self, "_macro_context", None)
        if not ctx:
            return
        if ctx["index"] >= len(ctx["steps"]):
            output = " ".join(ctx["messages"]) or "Команда выполнена."
            self._macro_context = None
            self._resolved_command(ctx["text"], output)
            return
        step = ctx["steps"][ctx["index"]]
        ctx["index"] += 1
        if MacroMixin._macro_flow_step(self, step, ctx):
            return
        if MacroMixin._start_research_or_discord_step(self, step, ctx):
            return
        if step["action"] == "visual_click":
            MacroMixin._start_visual_click(self, step, ctx)
            return
        if step["action"] == "close_window":
            MacroMixin._start_close_window(self, step, ctx)
            return
        if step["action"] == "empty_recycle_bin":
            if not self.confirm_action(
                "⚠ БЕЗВОЗВРАТНО удалить ВСЕ файлы из корзины Windows? "
                "Отменить удаление после этого будет невозможно."
            ):
                ctx["messages"].append("Очистка корзины отменена.")
                self._finish_visual_macro()
                return
            threading.Thread(
                target=self._macro_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisRecycleBin",
            ).start()
            return
        if step["action"] == "tray_minimize":
            if not self.tray_icon or not QSystemTrayIcon.isSystemTrayAvailable():
                ctx["messages"].append("Системный трей недоступен.")
                MacroMixin._finish_visual_macro(self)
                return
            self.tray_icon.show()
            self.hide()
            ctx["messages"].append("Jarvis свёрнут в системный трей.")
            self._schedule_macro_step(0, ctx)
            return
        from luxai.action_catalog import WORKER_ACTIONS, confirmation_text
        if step["action"] in WORKER_ACTIONS:
            threading.Thread(
                target=self._macro_worker, args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisLocalMouseStep",
            ).start()
            return
        if step["action"] in {
            "run_cmd", "run_powershell", "app_volume", "voice_female",
            "sleep_pc", "sleep_timer", "shutdown_pc", "restart_pc",
        }:
            from luxai.action_catalog import CATALOG
            title = CATALOG[step["action"]]["title"]
            detail = step["target"]
            question = confirmation_text(step) or (
                "⚠ Подтвердите действие: " + title +
                (("\n\n" + detail) if detail else "") +
                ("\n\nЭто ваша вручную сохранённая команда. "
                 "Она может изменить систему или файлы."
                 if step["action"] in ("run_cmd", "run_powershell") else ""))
            if (step["action"] in ("run_cmd", "run_powershell", "sleep_pc") or confirmation_text(step)) \
                    and not self.confirm_action(question):
                ctx["messages"].append("Действие отменено.")
                MacroMixin._finish_visual_macro(self)
                return
            self.mic_status.setText(tr("Выполняется шаг {0}: {1}").format(ctx['index'], title))
            threading.Thread(
                target=self._macro_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True,
                name="JarvisManualAction",
            ).start()
            return
        try:
            # A browser search steals the foreground. An "open Notepad,
            # then type" macro must explicitly verify and focus Notepad.
            if step["action"] == "type_text" and ctx.get("last_opened_app") == "notepad":
                from luxai.research_notepad import _focus_notepad_window
                _focus_notepad_window()
            self.agent.last_execution_success = False
            answer = self.agent.execute_plan(
                ctx["text"], step, confirm_callback=self.confirm_action,
            )
            if answer:
                ctx["messages"].append(str(answer))
            if self.agent.last_execution_success and step["action"] == "open_app":
                ctx["last_opened_app"] = step["target"]
            if not self.agent.last_execution_success:
                ctx["messages"].append(
                    f"Последующие действия не выполнены (шаг {ctx['index']})."
                )
                MacroMixin._finish_visual_macro(self)
                return
        except Exception as exc:
            ctx["messages"].append(f"Шаг {ctx['index']}: {exc}")
            MacroMixin._finish_visual_macro(self)
            return
        # Schedule instead of recursion so UI remains responsive.
        self._schedule_macro_step(0, ctx)

    def _start_visual_click(self, step, ctx):
        label, _clicks = parse_click_target(step["target"])
        if not self.online_planner.enabled():
            ctx["messages"].append("Для визуального клика включите AI с поддержкой изображений.")
            self._finish_visual_macro()
            return
        hwnd = _foreground_hwnd()
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            hwnd = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            ctx["messages"].append(
                "Откройте целевую программу, активируйте её окно и повторите команду."
            )
            self._finish_visual_macro()
            return
        # A screenshot is not sent to the cloud without user consent,
        # even when the voice shortcut was previously saved.
        if not self._allow_cloud_screenshots():
            ctx["messages"].append(tr("Отправка снимка отменена пользователем."))
            self._finish_visual_macro()
            return
        self._last_external_hwnd = hwnd
        self.mic_status.setText(tr("AI анализирует окно для «{0}»…").format(label))
        try:
            get_user32().SetForegroundWindow(hwnd)
        except (AttributeError, OSError):
            pass
        # Let the confirmation dialog disappear before capturing pixels.
        QTimer.singleShot(
            350, lambda: threading.Thread(
                target=self._visual_worker,
                args=(dict(step), ctx["index"], hwnd), kwargs={"context": ctx},
                daemon=True, name="JarvisVisualLocator",
            ).start()
        )

    def _start_close_window(self, step, ctx):
        hwnd = _foreground_hwnd()
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            hwnd = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            ctx["messages"].append("Не найдено активное внешнее окно для закрытия.")
            self._finish_visual_macro()
            return
        if not self.confirm_action(
            "⚠ Закрыть активное окно другой программы? "
            "Несохранённые изменения могут быть потеряны."
        ):
            ctx["messages"].append("Закрытие окна отменено.")
            self._finish_visual_macro()
            return
        try:
            get_user32().SetForegroundWindow(hwnd)
        except (AttributeError, OSError):
            pass
        QTimer.singleShot(
            300, lambda: threading.Thread(
                target=self._macro_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisCloseWindow",
            ).start()
        )

    def _start_research_or_discord_step(self, step, ctx):
        if step["action"] == "research_notepad_facts":
            self.mic_status.setText(tr("Получаю три факта из Википедии и проверяю Блокнот…"))
            threading.Thread(
                target=self._research_notepad_worker,
                args=(step["target"], ctx["index"], ctx),
                daemon=True, name="JarvisResearchNotepad",
            ).start()
            return True
        if step["action"] == "discord_open_dm":
            username = step["target"]
            if not MacroMixin._macro_cloud_ready(self, ctx, "Для поиска контакта Discord нужен AI с поддержкой изображений.",
                                                "Передача снимков для поиска Discord отменена."):
                return True
            self.mic_status.setText(tr("Проверяю Discord и открываю чат {0}…").format(username))
            threading.Thread(
                target=self._discord_open_worker,
                args=(username, ctx["index"], ctx),
                daemon=True, name="JarvisDiscordOpenDM",
            ).start()
            return True
        if step["action"] == "discord_screen_review":
            username = step["target"]
            if not MacroMixin._macro_cloud_ready(self, ctx, "Нужен AI с поддержкой изображений для поиска в Discord.",
                                                "Отправка снимков в AI отменена."):
                return True
            self.mic_status.setText(tr("Открываю Discord и ищу @{0}…").format(username))
            threading.Thread(
                target=self._discord_review_worker,
                args=(username, ctx["index"], ctx),
                daemon=True, name="JarvisDiscordVisualReview",
            ).start()
            return True
        if step["action"] == "discord_send_text":
            if not MacroMixin._macro_cloud_ready(self, ctx, "Для поиска и проверки Discord нужен AI с поддержкой изображений.",
                                                "Передача снимков отменена."):
                return True
            self.mic_status.setText(tr("Discord: проверяю пользователя и готовлю черновик…"))
            threading.Thread(
                target=self._discord_draft_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisDiscordUserTextDraft",
            ).start()
            return True
        if step["action"] == "discord_research_dm":
            _, username = step["target"].rsplit("||", 1)
            if not MacroMixin._macro_cloud_ready(self, ctx, "Включите AI с поддержкой анализа изображений для поиска Discord.",
                                                "Согласие на отправку скриншотов не получено."):
                return True
            self.mic_status.setText(tr("Ищу информацию и чат Discord @{0}…").format(username))
            threading.Thread(
                target=self._discord_draft_worker,
                args=(dict(step), ctx["index"]), kwargs={"context": ctx},
                daemon=True, name="JarvisDiscordResearch",
            ).start()
            return True
        return False

    def _run_windows_shortcut(self, step, ctx):
        from luxai.windows_shortcuts import external_target
        preferred = int(getattr(self, "_last_external_hwnd", 0) or 0)
        approved = None
        close_chrome = step.get("action") == "chrome_shortcut" and step["target"] == "close_window"
        if step["target"] == "close" or close_chrome:
            find_target = external_target
            if close_chrome:
                from luxai.chrome_shortcuts import chrome_target
                find_target = chrome_target
            try:
                approved = find_target(preferred)
            except OSError as exc:
                ctx["messages"].append(tr(str(exc)))
                self._finish_visual_macro()
                return
            question = "Закрыть это окно Google Chrome?" if close_chrome else "Закрыть окно другой программы?"
            if not self.confirm_action("⚠ " + tr(question)):
                ctx["messages"].append(tr("Команда отменена."))
                self._finish_visual_macro()
                return
        threading.Thread(
            target=self._macro_worker, args=(step, ctx["index"]),
            kwargs={"context": ctx, "windows_target": (preferred, approved)},
            daemon=True, name="JarvisWindowsShortcut",
        ).start()

    _PAUSES: ClassVar[dict] = {"wait_minutes": (60000, "мин"), "wait_seconds": (1000, "сек"), "wait_ms": (1, "мс")}

    def _macro_flow_step(self, step, ctx):
        """Handle steps before the standard macro executor. True when dispatched."""
        if step["action"] in {"windows_shortcut", "office_shortcut", "chrome_shortcut", "telegram_shortcut",
                              "spotify_control", "youtube_control"}:
            MacroMixin._run_windows_shortcut(self, step, ctx)
            return True
        if step["action"] == "office_assist":
            MacroMixin._prepare_office_composer(self, step["target"], ctx)
            return True
        if step["action"] in MacroMixin._PAUSES:
            count = int(step["target"])
            factor, unit = MacroMixin._PAUSES[step["action"]]
            self.mic_status.setText(tr("Пауза {0} {1} (шаг {2})").format(count, tr(unit), ctx['index']))
            self._schedule_macro_step(count * factor, ctx)
            return True
        if step["action"] == "run_command":
            MacroMixin._insert_command_steps(self, step, ctx)
            return True
        return False

    def _prepare_office_composer(self, target, ctx):
        from luxai.default_office_commands import FORMATS, OFFICE_APPS
        app, _, mode = target.partition(":")
        if self._command_queue and self._command_queue[0].get("origin"):
            ctx["messages"].append(tr("Откройте чат Jarvis на компьютере для работы с Office."))
        else:
            self.show_page(3)
            commands = {
                "word": "Создай документ Word на тему ",
                "excel": "Создай таблицу Excel на тему ",
                "powerpoint": "Создай презентацию PowerPoint на тему ",
            }
            prompt = tr(commands[app]).rstrip() + " "
            if mode == "edit":
                chosen, _ = QFileDialog.getOpenFileName(self, tr("Выберите файл Office"), "",
                                                        f"{OFFICE_APPS[app]} (*.{FORMATS[app]})")
                if not chosen:
                    ctx["messages"].append(tr("Команда отменена."))
                    self._finish_visual_macro()
                    return
                self.attachment_tray.add_paths([chosen])
                prompt = tr("Измени прикреплённый файл:") + " "
            if not self.command.toPlainText().strip():
                self.command.setPlainText(prompt)
                cursor = self.command.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                self.command.setTextCursor(cursor)
            self.command.setFocus()
            ctx["messages"].append(tr("Дополните запрос в чате и отправьте его."))
        self._schedule_macro_step(0, ctx)

    MAX_COMMAND_EXPANSIONS = 20

    def _insert_command_steps(self, step, ctx):
        """«Run command» (0.4.5j): the other command's actions run here, as the next steps of this one.

        At most 20 such insertions per run, so a command that calls itself (directly or through
        another) stops with a message instead of running forever."""
        from luxai.action_catalog import CATALOG, validate_step
        ctx["expansions"] = ctx.get("expansions", 0) + 1
        entry = next((item for item in self.command_registry.entries() if item["id"] == step["target"]), None)
        problem = ""
        if ctx["expansions"] > MacroMixin.MAX_COMMAND_EXPANSIONS:
            problem = "Команды вызывают друг друга по кругу — остановлено."
        elif entry is None:
            problem = "Команда для шага «Запустить команду» не найдена (удалена?)."
        elif not entry.get("enabled", True):
            problem = f"Команда «{entry['title']}» выключена."
        if problem:
            ctx["messages"].append(f"Шаг {ctx['index']}: {problem}")
            self._finish_visual_macro()
            return
        inner = entry.get("steps") or [{"action": entry["action"], "target": entry.get("target", ""),
                                        "location": entry.get("location", "desktop"), "appid": entry.get("appid")}]
        inner = [validate_step(item) if item.get("action") in CATALOG else dict(item) for item in inner]
        ctx["steps"][ctx["index"]:ctx["index"]] = inner
        self.mic_status.setText(tr("Выполняю команду «{0}»…").format(entry['title']))
        self._schedule_macro_step(0, ctx)

    def _finish_visual_macro(self):
        ctx = getattr(self, "_macro_context", None)
        if ctx is None:
            return
        RequestMixin._mark_command_failed(self)
        output = " ".join(ctx["messages"]) or "Действие не выполнено."
        self._macro_context = None
        self._resolved_command(ctx["text"], output)

    def _research_notepad_worker(self, topic, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            from luxai.research_notepad import write_researched_facts_to_notepad
            result = write_researched_facts_to_notepad(
                topic, cancelled=lambda: self._closed or self._macro_context is not context
            )
            error = ""
        except (ValueError, RuntimeError, OSError) as exc:
            result, error = None, f"{type(exc).__name__}: {str(exc)[:170]}"
        except Exception:
            result, error = None, "Не получилось подтвердить факты или окно Блокнота."
        if not self._closed and self._macro_context is context:
            try:
                self.research_notepad_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_research_notepad_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if (self._closed or ctx is None or not self._processing
                or ctx["index"] != index):
            return
        if error or result is None:
            ctx["messages"].append(
                "Запись фактов в Блокнот не выполнена: " + (error or "")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _visual_worker(self, step, index, hwnd, context=None):
        context = context or getattr(self, "_macro_context", None)
        if self._closed or context is None or self._macro_context is not context:
            return
        try:
            label, count = parse_click_target(step["target"])
            screenshot = capture_window(hwnd)
            point = find_visual_target(self.online_planner, label, screenshot, precise=True)
            result = {"capture": screenshot, "point": point, "count": count, "label": label,
                      "macro_context": context}
            error = ""
        except Exception as exc:
            result = None
            # Never show cloud response bodies or image bytes to the UI.
            import urllib.error
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 404, 415, 422):
                error = (
                    "Выбранная модель не смогла обработать изображение. "
                    "Выберите Gemini или OpenAI с поддержкой зрения."
                )
            elif isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                error = "Лимит запросов облачного AI достигнут (HTTP 429)."
            elif isinstance(exc, ValueError) and "Control not found" in str(exc):
                error = (
                    "Элемент не найден на выбранном экране. "
                    "Убедитесь, что открыта НУЖНАЯ программа, "
                    "а кнопка или пользователь действительно виден в ней."
                )
            else:
                error = f"{type(exc).__name__}: {str(exc)[:180]}"
        if not self._closed and self._macro_context is context:
            try:
                self.visual_step_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_visual_step_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if result and result.get("macro_context", ctx) is not ctx:
            return
        if self._closed or not ctx or not self._processing or ctx["index"] != index:
            return
        if result is None or error:
            ctx["messages"].append(
                "Визуальное действие не выполнено: " + (error or "объект не найден")
            )
            self._finish_visual_macro()
            return
        try:
            click_visual_target(result["capture"], result["point"], result["count"])
            ctx["messages"].append(
                f"Нажал {result['count']} раз(а) на «{result['label']}» "
                f"в точке {result['point']}."
            )
        except Exception as exc:
            ctx["messages"].append(
                "Окно изменилось или клик не выполнен: " + str(exc)[:180]
            )
            self._finish_visual_macro()
            return
        self._schedule_macro_step(0, ctx)

    def _macro_worker(self, step, index, context=None, *, windows_target=None):
        context = context or getattr(self, "_macro_context", None)
        if self._closed or context is None or self._macro_context is not context:
            return
        from luxai.desktop_actions import execute_desktop_step
        try:
            if step["action"] in ("ui_wait_text", "ui_wait_gone"):
                output = execute_desktop_step(
                    step, cancelled=lambda: self._closed or self._macro_context is not context,
                )
            elif windows_target is None:
                output = execute_desktop_step(step)
            else:
                preferred, approved = windows_target
                output = execute_desktop_step(step, preferred_hwnd=preferred, approved_window=approved)
            ok = True
        except Exception as exc:
            output = str(exc)
            ok = False
        if windows_target is not None or step["action"] == "steam_page":
            output = tr(output, reply_language(self.cfg, context["text"]))
        if not self._closed and self._macro_context is context:
            try:
                self.macro_step_ready.emit(index, ok, output, context)
            except RuntimeError:
                pass

    def _on_macro_step_ready(self, index, ok, message, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or not ctx or not self._processing or ctx["index"] != index:
            return
        if message:
            ctx["messages"].append(message if ok else f"Шаг {index}: {message}")
        if not ok:
            ctx["messages"].append("Оставшиеся действия не выполнены.")
            MacroMixin._finish_visual_macro(self)
        else:
            self._schedule_macro_step(0, ctx)

    def _direct_macro_worker(self, text, generation=None):
        try:
            from luxai.macro_planner import (
                validate_generated_macro, plan_known_visual_sequence, detect_discord_text_request,
            )
            review_user = detect_discord_screen_review(text)
            from luxai.discord_navigation import detect_discord_open_dm
            from luxai.research_notepad import detect_research_notepad
            open_user = detect_discord_open_dm(text)
            facts_topic = detect_research_notepad(text)
            parsed = detect_research_dm_request(text)
            requested_text = detect_discord_text_request(text)
            known = None
            if not review_user and not parsed and not open_user and not facts_topic:
                known = plan_known_visual_sequence(text)
            if requested_text:
                person, content = requested_text
                proposal = validate_generated_macro({"steps": [{"action": "discord_send_text", "target": person + "||" + content}]}, text)
                error = "" if proposal else "Не удалось подтвердить пользователя или точный текст сообщения."
            elif facts_topic:
                proposal = validate_generated_macro(
                    {"steps": [{"action": "research_notepad_facts", "target": facts_topic}]},
                    text,
                )
                error = "" if proposal else "Не удалось определить тему исследования."
            elif open_user:
                proposal = validate_generated_macro(
                    {"steps": [{"action": "discord_open_dm", "target": open_user}]},
                    text,
                )
                error = "" if proposal else "Не удалось определить контакт Discord."
            elif review_user:
                proposal = validate_generated_macro(
                    {"steps": [{"action": "discord_screen_review",
                                 "target": review_user}]}, text,
                )
                error = "" if proposal else "Не удалось определить пользователя Discord."
            elif looks_like_discord_screen_review(text):
                proposal = None
                error = (
                    "Я понял, что это команда для поиска пользователя в переписке, "
                    "но не могу уверенно определить название приложения или имя. "
                    "Повторите запрос, чётко произнеся Discord и имя пользователя."
                )
            elif parsed:
                topic, username = parsed
                proposal = validate_generated_macro(
                    {"steps": [{"action": "discord_research_dm",
                                 "target": topic + "||" + username}]},
                    text,
                )
                error = "" if proposal else "Не удалось определить тему или получателя."
            elif known:
                proposal, error = known, ""
            else:
                proposal = self.online_planner.plan_macro(text)
                error = self.online_planner.last_error if proposal is None else ""
        except Exception:
            proposal, error = None, "Не удалось обработать команду."
        if (not self._closed and (generation is None
                or generation == getattr(self, "_command_generation", 0))):
            try:
                if generation is None:
                    self.direct_macro_ready.emit(text, proposal, error)
                else:
                    self.direct_macro_ready.emit(text, proposal, error, generation)
            except RuntimeError:
                pass

    def _on_direct_macro_ready(self, text, proposal, error, generation=None):
        if generation is not None and generation != getattr(self, "_command_generation", 0):
            return
        if self._closed or not self._processing or self._active_text != text:
            return
        if proposal is None:
            self._current_route = "AI визуальных действий"
            self._resolved_command(
                text, tr("Команда не выполнена:") + " " + (error or tr("нет подходящего плана"))
            )
            return
        steps = proposal.get("steps", [])
        if not steps:
            self._resolved_command(text, tr("AI не нашёл допустимых действий."))
            return
        from luxai.macro_planner import detect_discord_text_request, validate_generated_macro
        requested_message = detect_discord_text_request(text)
        if (requested_message and len(steps) == 1 and steps[0].get("action") == "discord_send_text"
                and steps[0].get("target") == "||".join(requested_message)
                and validate_generated_macro(proposal, text) is not None):
            # The user already requested this exact recipient and message.
            # The dedicated executor still verifies the contact and requests
            # final send approval after showing the actual prepared draft.
            self._run_saved_steps(text, steps)
            return
        summary = "\n".join(
            f"{i}. {describe_step(step)}" for i, step in enumerate(steps, 1)
        )
        if not self.confirm_action(
            "⚠ AI предлагает выполнить следующую последовательность:\n" +
            summary[:1600] + "\n\nПродолжить?"
        ):
            self._resolved_command(text, tr("Команда отменена пользователем."))
            return
        self._run_saved_steps(text, steps)
