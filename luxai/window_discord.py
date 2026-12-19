"""Discord contact, draft, review, send and audio control workflows."""

import threading

from luxai.discord_research import prepare_discord_draft, submit_discord_draft
from luxai.discord_screen_review import run_discord_screen_review
from luxai.response_language import reply_language
from luxai.ui_i18n import tr


class DiscordMixin:
    def _discord_init(self):
        self.discord_draft_ready.connect(self._on_discord_draft_ready)
        self.discord_contact_prompt.connect(self._on_discord_contact_prompt)
        self.discord_open_ready.connect(self._on_discord_open_ready)
        self.discord_send_ready.connect(self._on_discord_send_ready)
        self.discord_review_ready.connect(self._on_discord_review_ready)
        self.discord_mic_visual_ready.connect(self._on_discord_mic_visual_ready)
        self.discord_audio_offline_ready.connect(self._on_discord_audio_offline_ready)
        self.discord_headphones_ready.connect(self._on_discord_headphones_ready)
        self.discord_call_ready.connect(self._on_discord_call_ready)
        self.discord_quick_ready.connect(self._on_discord_quick_ready)
        self._pending_discord_message = None

    def _discord_open_worker(self, username, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            from luxai.discord_navigation import open_discord_contact
            result = open_discord_contact(
                self.online_planner, username,
                confirm_candidate=lambda spoken, displayed:
                    self._confirm_discord_contact_in_ui(spoken, displayed, context),
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (ValueError, OSError, RuntimeError) as exc:
            result, error = None, f"{type(exc).__name__}: {str(exc)[:180]}"
        except Exception:
            result, error = None, "Не получилось подтвердить открытие чата Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_open_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_discord_open_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if (self._closed or ctx is None or not self._processing
                or ctx["index"] != index):
            return
        if error or result is None:
            ctx["messages"].append(
                "Discord: чат не открыт или не подтверждён. " + (error or "")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _discord_review_worker(self, username, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            result = run_discord_screen_review(
                self.online_planner, username,
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            result = None
            if isinstance(exc, ValueError) and "Control not found" in str(exc):
                error = (
                    "Discord не подтвердил точного пользователя или заголовок чата. "
                    "Снимки могут остаться локально; сообщений не отправлено."
                )
            else:
                error = f"{type(exc).__name__}: {str(exc)[:170]}"
        except Exception:
            result, error = None, "Не удалось безопасно исследовать окно Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_review_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_discord_review_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or ctx is None or not self._processing or ctx["index"] != index:
            return
        if result is None or error:
            ctx["messages"].append(
                "Discord: последовательность остановлена. " +
                (error or "результат не получен.")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _confirm_discord_contact_in_ui(self, spoken, displayed, context):
        """Ask the GUI thread before clicking a visually similar contact.

        A background worker must never show Qt dialogs directly. This
        bounded handoff prevents waiting forever when the window is closed
        or another command supersedes the current one.
        """
        response = {
            "spoken": spoken, "displayed": displayed,
            "context": context, "event": threading.Event(),
            "approved": False,
        }
        if self._closed or context is None or self._macro_context is not context:
            return False
        self.discord_contact_prompt.emit(response)
        for _ in range(360):  # at most 90 s for an interactive decision
            if response["event"].wait(0.25):
                return bool(response["approved"])
            if self._closed or self._macro_context is not context:
                return False
        return False

    def _on_discord_contact_prompt(self, response):
        ctx = getattr(self, "_macro_context", None)
        try:
            if (self._closed or not self._processing or
                    ctx is None or ctx is not response["context"]):
                return
            response["approved"] = bool(self.confirm_action(
                "⚠ Discord: имя, которое вы произнесли: "
                f"«{response['spoken']}».\n"
                "На снимке найден отдельный пользователь: "
                f"«{response['displayed']}».\n\n"
                "Это ТОТ ЖЕ САМЫЙ человек? Нажмите Да только "
                "после личной проверки имени. При Нет Jarvis "
                "не откроет беседу и ничего не отправит."
            ))
        finally:
            response["event"].set()

    def _discord_draft_worker(self, step, index, context=None):
        context = context or getattr(self, "_macro_context", None)
        if self._closed or context is None or self._macro_context is not context:
            return
        try:
            if step["action"] == "discord_send_text":
                from luxai.discord_research import validate_discord_text_target
                person, message = validate_discord_text_target(step["target"])
                target = "Direct user message||" + person
            else:
                target, message = step["target"], None
            draft = prepare_discord_draft(
                self.online_planner, target, message_override=message,
                confirm_candidate=lambda spoken, displayed: (
                    self._confirm_discord_contact_in_ui(
                        spoken, displayed, context
                    )
                ),
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (OSError, RuntimeError, ValueError) as exc:
            draft = None
            # Do not expose chat screenshots, provider bodies or credentials.
            if isinstance(exc, ValueError) and (
                "Control not found" in str(exc)
                or "unambiguously" in str(exc)
            ):
                error = (
                    "Discord не показал однозначного пользователя или поле сообщения. "
                    "Проверьте написание ника в Discord и повторите команду; "
                    "ничего не было отправлено."
                )
            else:
                error = str(exc)[:220]
        except Exception:
            draft, error = None, "Не удалось подготовить сообщение в Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_draft_ready.emit(index, draft, error, context)
            except RuntimeError:
                pass

    def _on_discord_draft_ready(self, index, draft, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or ctx is None or not self._processing or ctx["index"] != index:
            return
        if draft is None:
            ctx["messages"].append(
                "Discord: сообщение не отправлено. " +
                (error or "Не удалось уверенно найти нужного пользователя.")
            )
            self._finish_visual_macro()
            return
        preview = (
            "⚠ "
            f"Получатель Discord: @{draft.username}\n"
            f"Подготовленный текст:\n\n{draft.message}\n\n"
            "Перед отправкой Jarvis проверит имя адресата и поле сообщения "
            "по НОВОМУ снимку Discord. После этого он заменит содержимое "
            "этого поля ТОЧНЫМ текстом, который показан выше, и нажмёт Enter. "
            "Если диалог, поле ввода или окно не распознаны однозначно, "
            "отправка отменяется. Разрешить такую проверку, замену черновика "
            "и отправку?"
        )
        if not self.confirm_action(preview):
            ctx["messages"].append(
                "Отправка отменена. Черновик остался в Discord, Enter не нажимался."
            )
            self._finish_visual_macro()
            return
        self.mic_status.setText(
            tr("Проверяю чат @{0} и подготавливаю одобренный текст…").format(draft.username)
        )
        threading.Thread(
            target=self._discord_send_worker,
            args=(draft, ctx["index"], ctx),
            daemon=True, name="JarvisDiscordVerifiedSend",
        ).start()

    def _discord_send_worker(self, draft, index, context):
        if self._closed or self._macro_context is not context:
            return
        try:
            result = submit_discord_draft(
                draft, self.online_planner,
                cancelled=lambda: self._closed or self._macro_context is not context,
            )
            error = ""
        except (OSError, RuntimeError, ValueError) as exc:
            result = None
            if isinstance(exc, ValueError) and (
                "Control not found" in str(exc) or "unambiguously" in str(exc)
            ):
                error = (
                    "Не смог однозначно подтвердить имя получателя или найти "
                    "поле ввода в Discord на новом снимке. Ничего не отправлено."
                )
            else:
                error = f"{type(exc).__name__}: {str(exc)[:160]}"
        except Exception:
            result, error = None, "Не удалось безопасно проверить отправку Discord."
        if not self._closed and self._macro_context is context:
            try:
                self.discord_send_ready.emit(index, result, error, context)
            except RuntimeError:
                pass

    def _on_discord_send_ready(self, index, result, error, context=None):
        ctx = getattr(self, "_macro_context", None)
        if context is not None and context is not ctx:
            return
        if self._closed or ctx is None or not self._processing or ctx["index"] != index:
            return
        if result is None or error:
            ctx["messages"].append(
                "Discord: сообщение не отправлено. " + (error or "проверка не пройдена.")
            )
            self._finish_visual_macro()
            return
        ctx["messages"].append(result)
        self._schedule_macro_step(0, ctx)

    def _start_discord_call_visual(self, text, username):
        """Initiate one explicit voice call via the verified individual DM."""
        self._current_route = "Discord: голосовой звонок"
        if not self.online_planner.enabled():
            self._resolved_command(text, tr("Для звонка через интерфейс Discord нужен AI с поддержкой изображений."))
            return
        if not self._allow_cloud_screenshots():
            self._resolved_command(text, tr("Звонок Discord отменён: анализ снимков не разрешён."))
            return
        self.mic_status.setText(tr("Ищу пользователя Discord и кнопку голосового вызова…"))
        threading.Thread(
            target=self._discord_call_visual_worker, args=(text, username),
            daemon=True, name="JarvisDiscordVoiceCall",
        ).start()

    def _discord_call_visual_worker(self, text, username):
        try:
            from luxai.discord_call_visual import call_discord_user
            answer = call_discord_user(
                self.online_planner, username,
                cancelled=lambda: self._closed or not self._processing
                or self._active_text != text,
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = "Не удалось безопасно начать звонок Discord: " + str(exc)[:180]
        except Exception:
            answer = "Не удалось безопасно проверить звонок Discord."
        if not self._closed:
            try:
                self.discord_call_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_discord_call_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Discord: проверка голосового вызова"
        self._resolved_command(text, answer)

    def _start_discord_quick(self, text, action):
        """Discord shortcut (instant) or one-screenshot status check."""
        language = reply_language(self.cfg, text)
        if action == "status":
            if not self.online_planner.enabled():
                self._resolved_command(text, tr("Для проверки Discord нужен AI с изображениями."))
                return
            if not self._allow_cloud_screenshots():
                self._resolved_command(text, tr("Анализ окна Discord отменён."))
                return
            self._current_route = "Discord: быстрая проверка"
            self.mic_status.setText(tr("Смотрю на Discord…"))
        else:
            self._current_route = tr("Discord: горячая клавиша") + " " + action
        threading.Thread(target=self._discord_quick_worker, args=(text, action, language),
                         daemon=True, name="JarvisDiscordQuick").start()

    def _discord_quick_worker(self, text, action, language):
        from luxai import discord_shortcuts
        try:
            if action == "status":
                answer = discord_shortcuts.discord_quick_status(
                    self.online_planner, language,
                    cancelled=lambda: self._closed or not self._processing or self._active_text != text)
            else:
                answer = discord_shortcuts.run_discord_shortcut(action, language)
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = "Discord: " + str(exc)[:180]
        except Exception:
            answer = "Не удалось выполнить действие в Discord."
        if not self._closed:
            try:
                self.discord_quick_ready.emit(text, action, answer)
            except RuntimeError:
                pass

    def _on_discord_quick_ready(self, text, action, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._resolved_command(text, answer)

    # -- Discord mic / headphones without the cloud (0.4.2o) ------------------------------
    def _start_discord_audio_offline(self, text, kind):
        """Read and press Discord's real buttons through UI Automation; the screenshot way only if unreadable."""
        if kind == "mic":
            from luxai.voice_desktop import discord_mic_visual_mode
            mode = {"mute": "off", "unmute": "on"}.get(discord_mic_visual_mode(text) or "", "toggle")
        else:
            from luxai.discord_headphones_visual import discord_headphones_mode
            mode = discord_headphones_mode(text) or "toggle"
        self._current_route = "Discord: кнопки без облака"
        self.mic_status.setText("Discord…")
        language = reply_language(self.cfg, text)

        def worker():
            try:
                from luxai.discord_audio import set_discord_audio
                answer = set_discord_audio(kind, mode, language) or ""
            except Exception:
                answer = ""
            if not self._closed:
                try:
                    self.discord_audio_offline_ready.emit(text, kind, answer)
                except RuntimeError:
                    pass

        threading.Thread(target=worker, daemon=True, name="JarvisDiscordAudio").start()

    def _on_discord_audio_offline_ready(self, text, kind, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        if answer:
            self._resolved_command(text, answer)
            return
        # The buttons could not be read: the screenshot way if a cloud AI is on, else Discord's own toggle.
        if self.online_planner.enabled():
            (self._start_discord_mic_screenshot if kind == "mic" else self._start_discord_headphones_screenshot)(text)
            return
        try:
            from luxai.discord_audio import force_toggle
            answer = force_toggle(kind, reply_language(self.cfg, text))
        except Exception as exc:
            answer = "Discord: " + str(exc)[:160]
        self._resolved_command(text, answer)

    def _start_discord_headphones_visual(self, text):
        self._start_discord_audio_offline(text, "deaf")

    def _start_discord_headphones_screenshot(self, text):
        if not self.online_planner.enabled():
            self._resolved_command(text, tr("Для проверки наушников Discord нужен AI с изображениями."))
            return
        if not self._allow_cloud_screenshots():
            self._resolved_command(text, tr("Анализ окна Discord отменён."))
            return
        self._current_route = "Discord: проверка состояния наушников"
        self.mic_status.setText(tr("Проверяю наушники Discord…"))
        threading.Thread(
            target=self._discord_headphones_worker,
            args=(text,), daemon=True, name="JarvisDiscordHeadphones",
        ).start()

    def _discord_headphones_worker(self, text):
        try:
            from luxai.discord_headphones_visual import discord_headphones_mode, set_discord_headphones
            answer = set_discord_headphones(
                self.online_planner, mode=discord_headphones_mode(text) or "off",
                cancelled=lambda: self._closed or not self._processing or self._active_text != text,
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            answer = "Не удалось проверить наушники Discord: " + str(exc)[:180]
        except Exception:
            answer = "Не удалось безопасно проверить наушники Discord."
        if not self._closed:
            try:
                self.discord_headphones_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_discord_headphones_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Discord: состояние наушников проверено"
        self._resolved_command(text, answer)

    def _start_discord_mic_visual(self, text):
        self._start_discord_audio_offline(text, "mic")

    def _start_discord_mic_screenshot(self, text):
        """Restore a specific local visual command without cloud macro planning."""
        if not self.online_planner.enabled():
            self._current_route = "Discord: визуальное управление"
            self._resolved_command(
                text, tr("Для визуального поиска кнопки микрофона в Discord "
                "нужен включённый AI с поддержкой изображений и API-ключ.")
            )
            return
        approved = self._allow_cloud_screenshots()
        if not approved:
            self._current_route = "Discord: визуальное управление"
            self._resolved_command(text, tr("Визуальное управление микрофоном отменено."))
            return
        self.mic_status.setText(tr("Проверяю окно Discord и кнопку микрофона…"))
        threading.Thread(
            target=self._discord_mic_visual_worker,
            args=(text,), daemon=True, name="JarvisDiscordMicVisual",
        ).start()

    def _discord_mic_visual_worker(self, text):
        try:
            from luxai.discord_mic_visual import click_discord_microphone_by_screenshot
            from luxai.voice_desktop import discord_mic_visual_mode
            answer = click_discord_microphone_by_screenshot(
                self.online_planner,
                mode=discord_mic_visual_mode(text) or "toggle",
                cancelled=lambda: (
                    self._closed or not self._processing or self._active_text != text
                ),
            )
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            if isinstance(exc, ValueError) and (
                "Control not found" in str(exc) or "unambiguously" in str(exc)
            ):
                answer = (
                    "Не нашёл однозначно кнопку микрофона в окне Discord. "
                    "Клик не выполнен."
                )
            else:
                answer = (
                    "Не удалось безопасно нажать кнопку Discord: "
                    f"{type(exc).__name__}: {str(exc)[:170]}"
                )
        except Exception:
            answer = "Не удалось безопасно выполнить визуальную команду Discord."
        if not self._closed:
            try:
                self.discord_mic_visual_ready.emit(text, answer)
            except RuntimeError:
                pass

    def _on_discord_mic_visual_ready(self, text, answer):
        if self._closed or not self._processing or self._active_text != text:
            return
        self._current_route = "Discord: визуальное управление"
        self._resolved_command(text, answer)
