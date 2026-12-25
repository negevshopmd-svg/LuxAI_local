"""Document search, translation, selection tools and read-aloud actions."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from luxai.runtime_common import AsyncReply, _tr3


class TextToolsMixin:
    def _text_init(self):
        self._document_job = None
        self._documents_ready.connect(self._deliver_documents_reply)
        self._text_helper_ready.connect(self._on_text_helper_ready)
        self._text_popup = None
        self._text_request = 0
        self._reading = False
        self._reading_generation = 0
        self._read_chunk.connect(self._on_read_chunk)
        self._read_notice.connect(self._notify)

    def open_document_composer(self):
        """Use the normal chat composer for an explicit local search request."""
        if not self.enabled("ask_documents"):
            self.notice.emit(_tr3("Включите «Спросить документы» в расширениях.",
                                  "Enable Ask your documents in Extensions.",
                                  "Activează Întreabă documentele în Extensii.", self.language))
            return
        self.host.show_page(3)
        composer = self.host.command
        if not composer.toPlainText().strip():
            prefix = _tr3("Найди в документах", "Search my documents for", "Caută în documente", self.language)
            composer.setPlainText(prefix + " ")
            cursor = composer.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            composer.setTextCursor(cursor)
        composer.setFocus()

    def cancel_document_search(self):
        job = getattr(self, "_document_job", None)
        if job is None or job.is_set():
            return False
        job.set()
        return True

    def handle_documents_request(self, spoken):
        from luxai.documents_search import MAX_QUERY_CHARS, document_query, query_terms
        from luxai.response_language import reply_language

        if not self.enabled("ask_documents") or getattr(self, "_stopping", False):
            return None
        query = document_query(spoken)
        if query is None:
            return None
        config = dict(getattr(self.host, "cfg", {}) or {})
        language = reply_language(config, spoken)
        if len(query) > MAX_QUERY_CHARS:
            return _tr3("Сократите вопрос до 380 символов.", "Shorten the question to 380 characters.",
                        "Scurtează întrebarea la 380 de caractere.", language)
        if not query_terms(query):
            return _tr3("Что найти? Например: «Найди в документах договор аренды».",
                        "What should I find? For example: “Search my documents for the lease”.",
                        "Ce să caut? De exemplu: „Caută în documente contractul de chirie”.", language)
        if getattr(self, "_document_job", None) is not None:
            return _tr3("Предыдущий поиск ещё идёт.", "The previous search is still running.",
                        "Căutarea precedentă încă rulează.", language)
        settings = dict(self.settings("ask_documents"))
        roots = tuple(line for line in settings.get("folders", "").splitlines() if line.strip())
        if not roots:
            from PySide6.QtCore import QStandardPaths
            roots = tuple(filter(None, (QStandardPaths.writableLocation(location) for location in (
                QStandardPaths.StandardLocation.DocumentsLocation, QStandardPaths.StandardLocation.DesktopLocation,
            ))))
        job = threading.Event()
        self._document_job = job
        threading.Thread(target=self._search_documents_worker,
                         args=(job, query, roots, settings, config, language),
                         daemon=True, name="JarvisDocumentSearch").start()
        return AsyncReply(_tr3("Ищу в документах…", "Searching documents…", "Caut în documente…", language))

    def _search_documents_worker(self, job, query, roots, settings, config, language):
        from luxai.documents_search import answer_from_evidence, format_search_result, search_documents
        display = speech = ""
        try:
            result = search_documents(query, roots, settings, cancelled=job.is_set)
            if not job.is_set():
                answer = ""
                if result.hits and settings.get("ai_answer", True):
                    try:
                        answer = answer_from_evidence(query, result.hits, dict(config, response_language=language),
                                                      cloud=bool(settings.get("cloud")))
                    except (OSError, ValueError, RuntimeError, ImportError):
                        pass  # Search excerpts remain available if the model fails.
                display, speech = format_search_result(result, settings, language, answer)
        except (OSError, ValueError, RuntimeError, ImportError):
            display = _tr3("Не удалось выполнить поиск по документам.",
                           "The document search could not be completed.",
                           "Căutarea în documente nu a putut fi finalizată.", language)
        finally:
            try:
                self._documents_ready.emit(job, display, speech, language)
            except RuntimeError:
                pass  # Qt may have disposed of the runtime during shutdown.

    def _deliver_documents_reply(self, job, display, speech, language):
        if getattr(self, "_document_job", None) is not job:
            return
        self._document_job = None
        if not job.is_set() and not self._stopping and self.enabled("ask_documents") and display:
            self.document_reply.emit(display, speech, language)


    def handle_translate_request(self, text: str) -> str | None:
        """«Переведи …» / «Tradu …» / «Translate …» in the chat: the offline translator answers (≈0.5 s).

        Without a named language the text must be in another language than the
        request word — «переведи компьютер в спящий режим» stays a PC command.
        """
        from luxai import chat_translate, offline_translate
        from luxai.response_language import reply_language
        from luxai.translation import translate_offline
        parsed = chat_translate.parse_request(text)
        if parsed is None:
            return None
        value, named, verb_language = parsed
        source = offline_translate.source_language(value) if value else ""
        if not named and (not value or not source or source == verb_language):
            return None
        if not value:
            return _tr3("Что перевести? Например: «переведи на английский: доброе утро».",
                        "What should I translate? For example: “translate to Romanian: good morning”.",
                        "Ce să traduc? De exemplu: „tradu în engleză: bună dimineața”.", self.language)
        jarvis = reply_language(getattr(self.host, "cfg", {}) or {})
        target = chat_translate.choose_target(value, named, jarvis)
        if source == target:
            return value
        if not offline_translate.installed():
            offline_translate.download_in_background()
            return _tr3("Переводчик ещё скачивается (≈640 МБ, один раз) — попробуйте через пару минут.",
                        "The translator is still downloading (≈640 MB, once) — try again in a few minutes.",
                        "Traducătorul încă se descarcă (≈640 MB, o singură dată) — încearcă peste câteva minute.",
                        self.language)
        language = self.language

        def work():
            # Loading the model (~1 s) and translating must never freeze the window (audit 2026-11-19, #26).
            try:
                result = translate_offline(value, target, source)
            except Exception:
                result = None
            if result:
                self._worker_result("chat_reply", result, target if target in ("ru", "en", "ro") else "")
            else:
                self._worker_result("chat_reply", _tr3("Не получилось перевести этот текст.", "Could not translate this text.",
                                          "Textul nu a putut fi tradus.", language), "")

        if not self._translations.submit(work):
            return _tr3("Переводчик занят — попробуйте через минуту.", "The translator is busy — try again in a minute.",
                        "Traducătorul e ocupat — încearcă peste un minut.", self.language)
        return AsyncReply("…")

    def take_reply_language(self) -> str | None:
        """The language of the last reply when it differs from Jarvis' (a translation), once."""
        language, self._reply_language = getattr(self, "_reply_language", None), None
        return language

    # -- text helper --
    def open_text_helper(self):
        """The hotkey: read the selection of the window in front, then show the actions at the cursor."""
        from luxai.screen_interact import _foreground_hwnd
        if self._text_popup is not None:
            try:
                self._text_popup.close()
            except RuntimeError:
                pass
        hwnd = _foreground_hwnd()
        self._capture_selection(hwnd, lambda selected: self._show_text_helper(selected, hwnd))

    def _text_words(self, key: str) -> str:
        words = {
            "empty": ("Сначала выделите текст, потом нажмите клавишу помощника.",
                      "Select some text first, then press the helper's key.",
                      "Selectează întâi un text, apoi apasă tasta asistentului."),
            "no_ai": ("Для этого нужен ИИ: подключите облачный ключ или выберите локальную модель в настройках Jarvis.",
                      "This needs an AI: add a cloud key or choose a local model in Jarvis settings.",
                      "E nevoie de un AI: adaugă o cheie cloud sau alege un model local în setările Jarvis."),
            "no_answer": ("ИИ не ответил. Попробуйте ещё раз или другое действие.",
                          "The AI did not answer. Try again or another action.",
                          "AI nu a răspuns. Încearcă din nou sau altă acțiune."),
            "busy": ("Локальная модель занята другим запросом — попробуйте через несколько секунд.",
                     "The local model is busy with another request — try again in a few seconds.",
                     "Modelul local e ocupat cu altă cerere — încearcă peste câteva secunde."),
            "no_text": ("В выделении нет текста.", "The selection has no text.", "Selecția nu conține text."),
            "copied": ("Готово — результат в буфере обмена. Ctrl+V вставит его.",
                       "Done — the result is on the clipboard. Ctrl+V pastes it.",
                       "Gata — rezultatul e în clipboard. Ctrl+V îl lipește."),
            "doubtful": ("ИИ вернул совсем другой текст вместо исправления (возможно, выполнил команду из самого "
                         "текста) — ничего не предлагаю. Попробуйте «Улучшить стиль».",
                         "The AI returned a quite different text instead of a correction (perhaps it obeyed an "
                         "instruction inside the text) — nothing is offered. Try «Improve style».",
                         "AI a întors un text cu totul diferit în loc de corectură (poate a ascultat o comandă din "
                         "text) — nu propun nimic. Încearcă „Îmbunătățește stilul”."),
            "cut": ("Выделение длинное: обработаны первые {n} символов.",
                    "Long selection: the first {n} characters were used.",
                    "Selecție lungă: am folosit primele {n} caractere."),
        }[key]
        return _tr3(*words, self.language)

    def _show_text_helper(self, selected: str, hwnd: int):
        from luxai.text_helper import MAX_CHARS
        from luxai.ui_text_helper import TextHelperPopup
        selected = selected.split("\n[Выделение сокращено", 1)[0]
        if not selected.strip():
            self._notify(self._text_words("empty"))
            return
        if len(selected) > MAX_CHARS:
            self._notify(self._text_words("cut").format(n=MAX_CHARS))
            selected = selected[:MAX_CHARS]
        settings = self.settings("text_helper")
        popup = TextHelperPopup(selected, self.language, settings.get("default_action", "fix"))
        popup.action_chosen.connect(lambda action, request: self._run_text_action(popup, selected, action, request))
        popup.replace_requested.connect(lambda value: self._insert_text(value, hwnd, paste=True, restore=True))
        popup.copy_requested.connect(self._copy_text_result)
        popup.destroyed.connect(lambda *_: self._forget_text_popup(popup))
        self._text_popup = popup
        popup.show_at_cursor()
        if not settings.get("show_menu", True):
            self._run_text_action(popup, selected, popup.default_action, "")

    def _forget_text_popup(self, popup):
        if self._text_popup is popup:
            self._text_popup = None
            self._text_request += 1  # an answer still on its way is dropped

    def _copy_text_result(self, value: str):
        self._insert_text(value, 0, paste=False, restore=False)
        self._notify(self._text_words("copied"))

    def _run_text_action(self, popup, selected: str, action: str, request: str):
        """The work runs on a worker; the answer comes back through ``_text_helper_ready`` with its number."""
        from luxai import offline_translate, text_helper
        from luxai.response_language import reply_language
        settings = self.settings("text_helper")
        cfg = getattr(self.host, "cfg", {}) or {}
        target = text_helper.translation_target(selected, settings.get("translate_to", "auto"), reply_language(cfg))
        translate = None
        if action == "translate":
            if offline_translate.installed():
                from luxai.translation import translate_offline
                translate = translate_offline
            else:
                offline_translate.download_in_background()  # the AI translates meanwhile
        planner = getattr(self.host, "online_planner", None)
        agent = getattr(self.host, "agent", None)
        source = settings.get("ai_source", "auto")
        self._text_request += 1
        number = self._text_request
        popup.show_busy(action)

        def work():
            try:
                result, who = text_helper.run_action(selected, action, planner=planner, agent=agent, source=source,
                                                     target=target, instruction=request, translate=translate)
                self._worker_result("_text_helper_ready", number, result, who, "")
            except text_helper.TextHelperError as error:
                self._worker_result("_text_helper_ready", number, "", "", error.code)
            except Exception:
                self._worker_result("_text_helper_ready", number, "", "", "no_answer")

        threading.Thread(target=work, daemon=True, name="JarvisTextHelper").start()

    def _on_text_helper_ready(self, number: int, result: str, who: str, code: str):
        popup = self._text_popup
        if number != self._text_request or popup is None or getattr(self, "_stopping", False):
            return  # the window was closed or another action was chosen meanwhile
        try:
            if result:
                popup.show_result(result, who)
            else:
                popup.show_error(self._text_words(
                    code if code in ("no_ai", "busy", "no_text", "doubtful") else "no_answer"))
        except RuntimeError:
            self._text_popup = None

    # -- read aloud --
    def reading_language(self) -> str:
        from luxai.response_language import reply_language
        choice = self.settings("read_aloud").get("translate_to", "auto")
        if choice in ("ru", "ro", "en"):
            return choice
        return reply_language(getattr(self.host, "cfg", {}) or {})

    def read_text(self, text: str, *, wait: bool = False):
        """Read ``text`` aloud in pieces, translating each piece first when needed."""
        from luxai import translation
        settings = self.settings("read_aloud")
        target = self.reading_language()
        chunks = translation.split_chunks(text)
        if not chunks:
            return
        translate = bool(settings.get("translate", True)) and translation.needs_translation(text, target)
        self._reading_generation += 1
        generation = self._reading_generation
        self._reading = True
        def translate_piece(piece):
            try:
                return translation.translate_offline(piece, target)
            except Exception:
                return None

        def work():
            failed = False
            for chunk in chunks:
                piece = chunk
                if generation != self._reading_generation:
                    return  # stopped by a second press or a new reading
                language = target
                if not translate:
                    # Read it in its own language (an English text with an English voice).
                    own = translation.text_language(piece)
                    language = own if own in ("ru", "ro", "en") else target
                if translate:
                    translated = translate_piece(piece)
                    if translated:
                        piece = translated
                    else:
                        failed = True
                        from luxai.response_language import detect_language
                        language = translation.text_language(piece) if translation.text_language(piece) in ("ru", "ro", "en") \
                            else detect_language(piece, target)
                # Do not overrun the speech queue (8 items) with a long text.
                queue = getattr(self.host, "_speech_queue", None)
                while queue is not None and queue.qsize() >= 5 and generation == self._reading_generation:
                    time.sleep(0.2)
                if generation != self._reading_generation:
                    return
                self._worker_result("_read_chunk", piece, language, generation)
            if failed:
                self._worker_result("_read_notice", _tr3("Перевод недоступен — читаю оригинал.",
                                            "Translation unavailable — reading the original.",
                                            "Traducerea nu e disponibilă — citesc originalul.", self.language))

        if wait:
            work()
        else:
            threading.Thread(target=work, daemon=True, name="JarvisReadAloud").start()
        QTimer.singleShot(max(4000, len(text) * 70), lambda g=generation: g == self._reading_generation
                          and setattr(self, "_reading", False))

    def _on_read_chunk(self, text, language, generation):
        if generation == self._reading_generation and hasattr(self.host, "_queue_speech"):
            self.host._queue_speech(text, language)

    def read_selection(self):
        settings = self.settings("read_aloud")
        if self._reading and settings.get("second_press_stops", True):
            self._reading = False
            self._reading_generation += 1  # stop translating/queueing the rest
            if hasattr(self.host, "stop_speaking"):
                self.host.stop_speaking()
            return
        from luxai.screen_interact import _foreground_hwnd

        def read(selected):
            limit = int(settings.get("max_chars", 4000))
            selected = selected.split("\n[Выделение сокращено", 1)[0][:limit]
            self.read_text(selected)

        self._capture_selection(_foreground_hwnd(), read)

    def _capture_selection(self, hwnd, deliver):
        """Copy the selection of window ``hwnd`` and call ``deliver(text)`` on the Qt thread (the clipboard is
        put back). Shared by «read aloud» and the Text helper. Electron apps that ignore a synthetic Ctrl+C are
        read through Windows UI Automation; a window run as administrator is explained."""
        from luxai.selection import copy_selected_text, finish_selected_copy
        clipboard = QApplication.clipboard()
        try:
            _, before, saved = copy_selected_text(clipboard, hwnd)
        except Exception as error:
            self._notify(str(error))
            return

        from luxai.selection import clipboard_sequence, selected_text_by_automation

        def give_up():
            # No copy at all (some Electron apps ignore a synthetic Ctrl+C):
            # read the selection through Windows UI Automation instead.
            if saved is not None and clipboard_sequence() == before:
                pass  # nothing changed, nothing to restore
            text_found = selected_text_by_automation(hwnd)
            if text_found:
                deliver(text_found)
                return
            from luxai.selection import admin_window_message, window_runs_as_admin
            if window_runs_as_admin(hwnd):
                self._notify(admin_window_message(hwnd))  # Windows blocks Jarvis there
                return
            try:
                finish_selected_copy(clipboard, hwnd, before, saved)
            except Exception as error:
                self._notify(str(error))

        def finish(attempt=0):
            # Check at once and then often; Electron apps (Discord) may need ~1-2 s.
            if clipboard_sequence() == before:
                if attempt == 12:
                    from luxai import keys
                    keys.press("ctrl", "insert", interval=0.05)  # the other copy shortcut
                if attempt < 45:
                    QTimer.singleShot(40, lambda: finish(attempt + 1))
                    return
                give_up()
                return
            try:
                selected = finish_selected_copy(clipboard, hwnd, before, saved)
            except Exception as error:
                self._notify(str(error))
                return
            deliver(selected)

        QTimer.singleShot(20, finish)
