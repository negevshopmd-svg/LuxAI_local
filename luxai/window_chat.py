"""Conversation view, input, attachments, slash commands and AI subpages."""

import html
import threading

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QTextEdit, QVBoxLayout, QWidget,
)

from luxai.agent import LocalAgent
from luxai.icons import set_button_icon
from luxai.online_agent import OnlinePlanner
from luxai.response_language import reply_language
from luxai.styles import theme_colors
from luxai.ui_i18n import chat_author, get_ui_language, is_user_author, normalize_language, tr
from luxai.window_common import card


CHAT_HISTORY_LIMIT = 400  # messages kept on screen (audit 2 #28)


class ChatMixin:
    def _chat_init(self):
        self.attachment_reply_ready.connect(self._on_attachment_reply)
        self._attachment_token = 0
        self._attachment_active = None
        self.history = []

    def build_chat(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Jarvis")
        title.setObjectName("PageTitle")
        heading = QHBoxLayout()
        heading.addWidget(title, 1)
        self.memory_center = QPushButton("Память AI")
        set_button_icon(self.memory_center, "brain-circuit")
        self.memory_center.clicked.connect(lambda _checked=False: self._show_memory())
        heading.addWidget(self.memory_center)
        self.file_center = QPushButton("Файлы и копии")
        set_button_icon(self.file_center, "folder-open")
        self.file_center.clicked.connect(lambda _checked=False: self._show_file_center())
        heading.addWidget(self.file_center)
        layout.addLayout(heading)
        subtitle = QLabel("Общение с локальным помощником. Ваши модели и настройки остаются на компьютере.")
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)
        frame, box = card()
        frame.setObjectName("ChatHistoryFrame")
        self.log = QTextEdit()
        self.log.setObjectName("ChatTranscript")
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Jarvis появится здесь после первого сообщения.")
        box.addWidget(self.log, 1)
        self.chat_activity = QLabel()
        self.chat_activity.setObjectName("TaskActivity")
        self.chat_activity.setTextFormat(Qt.TextFormat.PlainText)
        self.chat_activity.setWordWrap(True)
        self.chat_activity.hide()
        box.addWidget(self.chat_activity)
        self.attachment_edits = QScrollArea()
        self.attachment_edits.setObjectName("AttachmentEdits")
        self.attachment_edits.setWidgetResizable(True)
        self.attachment_edits.setFrameShape(QFrame.Shape.NoFrame)
        self.attachment_edits.setMaximumHeight(144)
        edit_panel = QWidget()
        self.attachment_edit_layout = QVBoxLayout(edit_panel)
        self.attachment_edit_layout.setContentsMargins(0, 0, 0, 0)
        self.attachment_edits.setWidget(edit_panel)
        self.attachment_edits.hide()
        box.addWidget(self.attachment_edits)
        from luxai.ui_attachments import AttachmentTray
        self.attachment_tray = AttachmentTray(self)
        self.attachment_tray.add_requested.connect(self._pick_chat_attachments)
        self.attachment_tray.error.connect(
            lambda message: self.append_message("Jarvis", message, "#a5b9dc"))
        self.attachment_tray.loading_changed.connect(self._attachment_loading_changed)
        self.attachment_tray.changed.connect(self._refresh_attachment_route)
        self._attachment_dialogs = []
        # Compact ChatGPT-style composer with a growing multiline prompt and
        # bottom toolbar. Keep the existing file routing and send handlers.
        from luxai.ui_chat_composer import ChatPromptEdit
        composer = QFrame()
        composer.setObjectName("ChatComposer")
        self.chat_composer = composer
        composer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(13, 9, 12, 8)
        composer_layout.setSpacing(1)
        # Attachment cards appear ABOVE the prompt text (ChatGPT layout),
        # while the +/send actions stay BELOW it in AttachmentTray.
        self.attachment_tray.layout().removeWidget(self.attachment_tray.files)
        self.attachment_tray.files.setParent(composer)
        composer_layout.addWidget(self.attachment_tray.files)
        self.command = ChatPromptEdit()
        self.command.returnPressed.connect(self.submit_command)
        self._pasted_attachment_batch = ()
        self.command.paths_pasted.connect(self._paste_chat_attachments)
        self.command.attachment_error.connect(self.attachment_tray.error.emit)
        self.attachment_tray.loading_changed.connect(self._finish_pasted_attachment_load)
        composer_layout.addWidget(self.command)
        composer_layout.addWidget(self.attachment_tray)
        # 0.4.4v: how actions are confirmed (ask / confirm for me / full access), right after «+»
        from luxai.ui_permissions import PermissionButton, permission_mode
        self.permission_button = PermissionButton(permission_mode(self.cfg))
        self.permission_button.mode_changed.connect(self._set_permission_mode)
        self.attachment_tray.controls.insertWidget(1, self.permission_button)
        # 0.4.5c: «/» in the message field opens Jarvis' slash commands (luxai/ui_slash.py)
        from luxai.ui_slash import SlashController
        self.slash = SlashController(self.command, composer, self, lambda: self.cfg.get("ui_language"))
        self.slash.chosen.connect(self._run_slash)
        # 0.4.5b: Ctrl+U in the chat = «Add files or photos» (as shown in the + menu)
        from PySide6.QtGui import QKeySequence, QShortcut
        from luxai.ui_attach_menu import FILES_SHORTCUT
        attach_shortcut = QShortcut(QKeySequence(FILES_SHORTCUT), composer)
        attach_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        attach_shortcut.activated.connect(self._pick_chat_files)
        self._attach_shortcut = attach_shortcut
        self.cancel_attachment = QPushButton(tr("Отменить чтение"))
        set_button_icon(self.cancel_attachment, "x")
        self.cancel_attachment.clicked.connect(lambda: self.run_command("cancel task"))
        self.cancel_attachment.hide()
        self.attachment_tray.controls.addWidget(self.cancel_attachment)
        self.send = QPushButton("↑")
        self.send.setObjectName("ChatSendButton")
        self.send.setToolTip(tr("Отправить"))
        self.send.setFixedSize(36, 36)
        self.send.clicked.connect(self.submit_command)
        self.attachment_tray.controls.addWidget(self.send)
        # 0.4.5e: a quick label above the chat bar's buttons while the mouse is on them («Add» over «+»)
        from luxai.ui_hover_hint import HoverHint

        def word(ru, en, ro):
            return lambda: {"ru": ru, "en": en, "ro": ro}[normalize_language(get_ui_language())]
        self._hover_hints = [
            HoverHint(self.attachment_tray.add_button, word("Добавить", "Add", "Adaugă")),
            HoverHint(self.send, word("Отправить", "Send", "Trimite")),
            HoverHint(self.permission_button, word("Изменить разрешения", "Change permissions",
                                                   "Schimbă permisiunile")),
        ]
        layout.addWidget(frame, 1)
        # The composer is a separate surface beneath the chat history, not a
        # second nested card inside the history container.
        layout.addWidget(composer, 0)
        # Keep the transcript, draft and attachments alive beneath the AI tools.
        self.chat_pages = QStackedWidget()
        self.chat_pages.setObjectName("AIViews")
        self.chat_main = page
        self.chat_pages.addWidget(page)
        self.pages.addWidget(self.chat_pages)
        self._refresh_attachment_route()

    def _paste_chat_attachments(self, paths):
        """Read pasted files through the same bounded snapshot loader as +."""
        paths = tuple(str(path) for path in paths)
        try:
            accepted = self.attachment_tray.add_paths(paths)
        except Exception as exc:
            self.command.release_pasted_files(paths)
            self.attachment_tray.error.emit(str(exc))
            return
        if accepted:
            self._pasted_attachment_batch = paths
        else:
            # An occupied loader may still own a different pasted-image batch.
            self.command.release_pasted_files(paths)

    def _finish_pasted_attachment_load(self, loading):
        if not loading and self._pasted_attachment_batch:
            paths, self._pasted_attachment_batch = self._pasted_attachment_batch, ()
            self.command.release_pasted_files(paths)

    def _pick_chat_attachments(self):
        """«+» offers files or a whole folder — a rounded card above the button (0.4.5b, luxai/ui_attach_menu.py)."""
        from luxai.ui_attach_menu import AttachMenu
        menu = AttachMenu(None, self)
        # the file dialog opens once the card is gone (never from inside the closing popup)
        menu.chosen.connect(lambda key: QTimer.singleShot(0, lambda: self._attach_menu_chosen(key)))
        self._attach_menu = menu
        menu.show_above(self.attachment_tray.add_button)

    def _open_chat_view(self, view, title):
        from PySide6.QtGui import QKeySequence, QShortcut
        self._return_to_chat()
        self.chat_pages.addWidget(view)
        self.chat_pages.setCurrentWidget(view)
        self.header_title.setText("Jarvis   |   " + tr("Jarvis AI") + "   |   " + tr(title))
        self.window_header.set_back_visible(True)
        back = QShortcut(QKeySequence(Qt.Key.Key_Escape), view)
        back.activated.connect(self._header_back)

    def _return_to_chat(self):
        view = self.chat_pages.currentWidget()
        if view is self.chat_main:
            return
        self.chat_pages.setCurrentWidget(self.chat_main)
        self.chat_pages.removeWidget(view)
        view.deleteLater()
        self.header_title.setText("Jarvis   |   " + tr("Jarvis AI"))
        self.window_header.set_back_visible(False)
        self.command.setFocus()

    def _show_memory(self):
        from luxai.ui_memory import MemoryCenter
        view = MemoryCenter(self.notebook, self._task_memory(), self)
        view.resumed.connect(self._return_to_chat)
        self._open_chat_view(view, "Память")

    def _show_file_center(self):
        from luxai.ui_file_center import FileCenter
        self._open_chat_view(FileCenter(self.agent, self), "Файлы и копии")

    def _attach_menu_chosen(self, key):
        if key == "folder":
            folder = QFileDialog.getExistingDirectory(self, tr("Добавить папку"), "")
            if folder:
                self.attachment_tray.add_paths([folder])
        elif key == "files":
            self._pick_chat_files()
        elif key == "slash" and getattr(self, "slash", None) is not None:
            self.slash.start()

    def _slash_handlers(self):
        """0.4.5c: what each «/command» does — only things Jarvis already does (luxai/ui_slash.py)."""
        def runtime(method):
            def call():
                engine = getattr(self, "extensions_runtime", None)
                answer = getattr(engine, method)() if engine is not None else None
                if isinstance(answer, str) and answer.strip():
                    self.append_message("Jarvis", answer, "#a5b9dc")
            return call

        def toggle(widget):
            return lambda: widget.setChecked(not widget.isChecked())

        def permission(mode):
            return lambda: self.permission_button._choose(mode)

        from luxai.ui_slash import help_text
        return {
            "help": lambda: self.append_message("Jarvis", help_text(), "#a5b9dc"),
            "clear": self.log.clear,
            "cancel": lambda: self.run_command("cancel task"),
            "mic": lambda: self.toggle_microphone_from_header(not self.settings_panel.mic.isChecked()),
            "quiet": toggle(self.home_quiet),
            "screenshot": self.screen_action,
            "ocr": self.ocr_action,
            "captions": runtime("toggle_captions"),
            "notes": runtime("toggle_meeting"),
            "home": lambda: self.show_page(0),
            "commands": lambda: self.show_page(1),
            "extensions": lambda: self.show_page(5),
            "settings": lambda: self.show_page(4),
            "ask": permission("ask"),
            "auto": permission("auto"),
            "full": permission("full"),
            "restart-mic": self.restart_microphone,
            "diagnostics": self.export_diagnostics,
            "quit": self.quit_from_tray,
        }

    def _run_slash(self, name):
        handler = self._slash_handlers().get(name)
        if handler is not None:
            handler()

    def _pick_chat_files(self):
        chosen, _ = QFileDialog.getOpenFileNames(
            self, tr("Добавить фотографии и файлы"), "",
            tr("Фотографии и документы") + " (*.png *.jpg *.jpeg *.webp *.txt *.md *.csv *.json *.py *.js *.html *.css *.xml *.yaml *.yml *.log *.pdf *.docx *.xlsx *.pptx);;"
            + tr("Все файлы") + " (*)")
        if chosen:
            self.attachment_tray.add_paths(chosen)

    def _attachment_loading_changed(self, loading):
        self.send.setEnabled(not loading)

    def _refresh_attachment_route(self):
        if hasattr(self, "attachment_tray"):
            self.attachment_tray.set_delivery_mode(self.online_planner.enabled())

    def _start_attachment_chat(self, text, attachments, *, config=None, allow_cloud=None, office_kind=None):
        from luxai.attachment_chat import respond_to_attachments
        self._attachment_token += 1
        token = self._attachment_token
        self._attachment_active = (token, text)
        self.cancel_attachment.show()
        config = dict(self.cfg) if config is None else dict(config)
        if allow_cloud is None:
            allow_cloud = self.online_planner.enabled()
        self.mic_status.setText(tr("Готовлю черновик Office…" if office_kind else "Читаю прикреплённые файлы…"))
        options = {"office_kind": office_kind} if office_kind else {}

        def work():
            try:
                result = respond_to_attachments(OnlinePlanner(config), LocalAgent(config),
                                                text, tuple(attachments), allow_cloud=allow_cloud, **options)
                error = ""
            except Exception as exc:
                result, error = None, self._error_message(exc)
            if not self._closed:
                self.attachment_reply_ready.emit(token, result, error)
        threading.Thread(target=work, daemon=True, name="JarvisAttachmentChat").start()

    def _on_attachment_reply(self, token, result, error):
        if self._closed or not self._attachment_active or token != self._attachment_active[0]:
            return
        _, text = self._attachment_active
        self._attachment_active = None
        self.cancel_attachment.hide()
        while self.attachment_edit_layout.count():
            item = self.attachment_edit_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if result is not None:
            self._current_route = "cloud: файлы" if result.source == "cloud" else "локальные файлы"
            for proposal in result.edits:
                name = proposal.attachment.name
                self._add_attachment_review(tr("Просмотреть изменения:") + " " + name, name,
                                            lambda edit=proposal: self._preview_attachment_edit(edit))
            draft = getattr(result, "draft", None)
            if draft is not None:
                self._add_attachment_review(tr("Просмотреть черновик:") + " " + draft.title, draft.title,
                                            lambda: self._preview_office_draft(draft))
            self.attachment_edits.setVisible(bool(result.edits or draft is not None))
            answer = result.text
            if result.warnings:
                answer += "\n\n" + "\n".join(result.warnings)
        else:
            self._current_route = "файлы"
            self.attachment_edits.hide()
            answer = error or tr("Не удалось прочитать прикреплённые файлы.")
        self._resolved_command(text, answer)

    def _add_attachment_review(self, label, title, callback):
        button = QPushButton()
        button.setText(button.fontMetrics().elidedText(
            label, Qt.TextElideMode.ElideMiddle, max(280, self.attachment_edits.viewport().width() - 48)))
        button.setAccessibleName(label)
        button.setStyleSheet("text-align: left;")
        button.setProperty("i18n_skip", True)
        button.setToolTip(title)
        button.setMinimumWidth(0)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        set_button_icon(button, "file-text", role="accent")
        button.clicked.connect(lambda _checked=False: callback())
        self.attachment_edit_layout.addWidget(button)

    def _preview_office_draft(self, draft):
        from luxai.ui_attachments import OfficeDraftDialog
        dialog = OfficeDraftDialog(draft, self)
        self._attachment_dialogs.append(dialog)
        dialog.saved.connect(lambda path: self.append_message(
            "Jarvis", tr("Документ сохранён:") + " " + path, "#a5b9dc"))
        dialog.finished.connect(lambda _code: self._attachment_dialogs.remove(dialog)
                                if dialog in self._attachment_dialogs else None)
        dialog.open()

    def _preview_attachment_edit(self, proposal):
        from luxai.ui_attachments import AttachmentEditDialog
        dialog = AttachmentEditDialog(proposal, self)
        self._attachment_dialogs.append(dialog)
        dialog.applied.connect(self.attachment_tray.replace_attachment)
        dialog.applied.connect(lambda _item: self.append_message(
            "Jarvis", tr("Изменения сохранены. Исходная копия сохранена в резервной папке."), "#a5b9dc"))
        dialog.saved_copy.connect(lambda path: self.append_message(
            "Jarvis", tr("Копия сохранена:") + " " + path, "#a5b9dc"))
        dialog.finished.connect(lambda _code: self._attachment_dialogs.remove(dialog)
                                if dialog in self._attachment_dialogs else None)
        dialog.open()

    def submit_command(self):
        text = self.command.text().strip()
        from luxai.task_intents import is_task_cancel
        if self._attachment_active and (is_task_cancel(text) or text.casefold() in (
                "cancel", "abort", "отмена", "anulează", "anuleaza")):
            self.command.clear()
            self.run_command("cancel task")
            return
        if hasattr(self, "attachment_tray") and self.attachment_tray.loading:
            self.mic_status.setText(tr("Дождитесь загрузки файлов."))
            return
        attachments = self.attachment_tray.attachments() if hasattr(self, "attachment_tray") else ()
        if attachments:
            if self.apply_settings() is False:
                return
            if len(self._command_queue) >= 8:
                self.mic_status.setText(tr("Очередь заполнена. Подождите завершения команды."))
                return
            text = text or tr("Опиши прикреплённые файлы.")
            self.command.clear()
            self.append_message("Tu", text + "\n" + ", ".join(item.name for item in attachments), "#79a6ff")
            self._command_queue.append({"parts": [text], "attachments": tuple(attachments),
                                        "answers": [], "routes": [], "original_text": text,
                                        "attachment_config": dict(self.cfg),
                                        "attachments_allow_cloud": self.online_planner.enabled()})
            self._dispatch_command()
            return
        if not text:
            return
        self.command.clear()
        self.append_message("Tu", text, "#79a6ff")
        self.run_command(text)

    def _report_damaged_data(self):
        """audit 8 #18: a damaged commands / timers file was copied aside (or could not be read at all)."""
        registry = getattr(self, "command_registry", None)
        copy = getattr(registry, "damaged_copy", None)
        if copy is not None:
            self.append_message("Jarvis", tr("Файл команд был повреждён. Его копия сохранена:") + f" {copy}", "#a5b9dc")
        elif registry is not None and not getattr(registry, "_writable", True):
            self.append_message("Jarvis", tr("Файл команд не удалось прочитать — новые команды не сохранятся, "
                                             "пока он занят. Перезапустите Jarvis."), "#a5b9dc")

    def append_message(self, who, text, color):
        palette = theme_colors(self.cfg.get("ui_theme", "dark"), self.cfg.get("ui_accent", "#3978f6"), self.cfg.get("ui_background", ""))
        user = is_user_author(who)
        display_author = chat_author(who)
        if user:
            color = palette["accent"]
        elif color.lower() in {"#a5b9dc", "#79a6ff", "#4388f9"}:
            color = palette["muted"]
        safe = html.escape(str(text)).replace("\n", "<br>")
        entry = f'<p style="margin:8px 0"><b style="color:{color}">{html.escape(display_author)}:</b><br>{safe}</p>'
        self.log.append(entry)
        color_line = palette["accent"] if user else palette["muted"]
        self.home_history.append(
            f'<p style="margin:5px 0; padding-left:10px; border-left:2px solid {color_line};">'
            f'<span style="color:{color_line};font-weight:600;">{html.escape(display_author)}</span>  {safe}</p>'
        )
        self.history.append((who, str(text)))
        collected = getattr(self, "_remote_text_replies", None)
        if collected is not None and not user:
            collected.append(str(text))  # an immediate answer to a Telegram message goes back to Telegram
        # Audit 2 #28: a long session keeps the last CHAT_HISTORY_LIMIT messages in all three places
        # (the list and both views), so memory and a theme/language change stay bounded.
        if len(self.history) > CHAT_HISTORY_LIMIT:
            del self.history[:len(self.history) - CHAT_HISTORY_LIMIT]
        for view in (self.log, self.home_history):
            document = view.document()
            if document.maximumBlockCount() != CHAT_HISTORY_LIMIT:
                document.setMaximumBlockCount(CHAT_HISTORY_LIMIT)

    def _refresh_history_colors(self):
        palette = theme_colors(self.cfg.get("ui_theme", "dark"), self.cfg.get("ui_accent", "#3978f6"), self.cfg.get("ui_background", ""))
        signature = (palette["accent"], palette["muted"], get_ui_language())
        if getattr(self, "_history_palette", None) == signature:
            return
        self._history_palette = signature
        for widget, compact in ((self.log, False), (self.home_history, True)):
            scroll = widget.verticalScrollBar().value()
            cursor = widget.textCursor()
            position, anchor = cursor.position(), cursor.anchor()
            entries = []
            for who, text in self.history:
                color = palette["accent"] if is_user_author(who) else palette["muted"]
                display_author = chat_author(who)
                safe = html.escape(text).replace("\n", "<br>")
                separator = "  " if compact else ":</b><br>"
                if compact:
                    entries.append(f'<p style="margin:5px 0"><span style="color:{color};font-weight:600">{html.escape(display_author)}</span>{separator}{safe}</p>')
                else:
                    entries.append(f'<p style="margin:8px 0"><b style="color:{color}">{html.escape(display_author)}{separator}{safe}</p>')
            widget.setHtml("".join(entries))
            limit = max(0, widget.document().characterCount() - 1)
            cursor.setPosition(min(anchor, limit))
            cursor.setPosition(min(position, limit), cursor.MoveMode.KeepAnchor)
            widget.setTextCursor(cursor)
            widget.verticalScrollBar().setValue(scroll)

    def _on_activity_status(self, message):
        active = bool(self._processing or self.dictation_active
                      or self.command_wizard.active or self._api_test_running)
        value = tr(str(message or "")) if active else ""
        labels = [getattr(self, "chat_activity", None)]
        if hasattr(self, "home_page"):
            labels.append(getattr(self.home_page, "history_activity", None))
        for label in labels:
            if label is not None:
                label.setText(value)
                label.setVisible(bool(value))

    def _on_extension_chat_reply(self, reply, language):
        """An extension's answer that was computed in the background (chat translation)."""
        if self._closed:
            return
        self.append_message("Jarvis", reply, "#a5b9dc")
        self.mic_status.setText(reply.split("\n")[0][:120])
        if self.cfg.get("tts_enabled", True):
            self._queue_speech(reply, language or reply_language(self.cfg, reply))

    def _on_document_search_reply(self, display, speech, language):
        if self._closed:
            return
        self.append_message("Jarvis", display, "#a5b9dc")
        self.mic_status.setText(display.split("\n", 1)[0][:120])
        if speech and self.cfg.get("tts_enabled", True):
            self._queue_speech(speech, language)
