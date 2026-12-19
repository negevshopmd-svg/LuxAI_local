"""Explicit file selection and non-destructive recovery in the Jarvis chat."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QStackedLayout,
                               QTabWidget, QVBoxLayout, QWidget)

from luxai import file_context, file_history
from luxai.icons import set_button_icon
from luxai.ui_i18n import get_ui_language, tr


class FileCenter(QWidget):
    def __init__(self, agent, parent=None):
        super().__init__(parent)
        self.agent = agent
        self.setProperty("i18n_skip", True)
        self.setObjectName("AIPane")
        self.views = QStackedLayout(self)
        self.overview = QWidget()
        self.overview.setObjectName("AIPane")
        self.views.addWidget(self.overview)
        self.preview = None
        self._proposal = None
        outer = QVBoxLayout(self.overview)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)

        def card(stretch=0):
            frame = QFrame()
            frame.setObjectName("Card")
            outer.addWidget(frame, stretch)
            box = QVBoxLayout(frame)
            box.setContentsMargins(20, 18, 20, 18)
            box.setSpacing(12)
            return box

        def label(layout, value, style="Muted"):
            widget = QLabel(value)
            widget.setObjectName(style)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            widget.setWordWrap(True)
            layout.addWidget(widget)
            return widget

        t = self._t
        layout = card()
        label(layout, t("Файл для команд", "File for commands", "Fișier pentru comenzi"), "ExtTitle")
        self.current = label(layout, "")
        row = QHBoxLayout()
        layout.addLayout(row)
        choose = QPushButton(t("Выбрать файл", "Choose file", "Alege fișierul"))
        set_button_icon(choose, "folder-open")
        choose.clicked.connect(self.choose)
        row.addWidget(choose)
        self.forget = QPushButton(t("Забыть файл", "Forget file", "Uită fișierul"))
        self.forget.clicked.connect(lambda: self.select(None))
        row.addWidget(self.forget)
        label(layout, t("В команде можно сказать «в нём». Jarvis запомнит файл после перезапуска.",
                        "Say “in it” in your next command. Jarvis remembers the file after restarting.",
                        "Poți spune „în el” în următoarea comandă. Jarvis reține fișierul după repornire."))
        layout = card(1)
        label(layout, t("Резервные копии", "Backups", "Copii de siguranță"), "ExtTitle")
        self.list = QListWidget()
        self.list.setObjectName("WorkspaceList")
        layout.addWidget(self.list, 1)
        self.status = label(layout, "")
        self.restore = QPushButton(t("Восстановить в новый файл", "Restore to a new file", "Restaurează într-un fișier nou"))
        self.restore.clicked.connect(self.recover)
        self.restore.setEnabled(False)
        buttons = QHBoxLayout()
        self.undo = QPushButton(t("Проверить и отменить", "Review and undo", "Verifică și anulează"))
        self.undo.setEnabled(False)
        self.undo.clicked.connect(self.review_undo)
        self.list.currentRowChanged.connect(self._selection_changed)
        buttons.addWidget(self.restore)
        buttons.addWidget(self.undo)
        layout.addLayout(buttons)
        for button in (choose, self.forget, self.restore, self.undo):
            button.setAutoDefault(False)
        self.refresh()

    @staticmethod
    def _t(ru, en, ro):
        return {"en": en, "ro": ro}.get(get_ui_language(), ru)

    def refresh(self):
        self.list.clear()
        self.status.clear()
        t = self._t
        self.forget.setEnabled(bool(self.agent.last_file))
        self.current.setText(t("Файл не выбран", "No file selected", "Niciun fișier selectat"))
        try:
            if self.agent.last_file:
                self.current.setText(str(file_context.context_path(self.agent.last_file)))
        except (OSError, ValueError, KeyError):
            self.current.setText(t("Файл недоступен", "File unavailable", "Fișier indisponibil"))
        try:
            for timestamp, name, path in file_context.backups():
                item = QListWidgetItem(f"{datetime.fromtimestamp(timestamp):%d.%m.%Y  %H:%M:%S}     {name}", self.list)
                item.setData(Qt.ItemDataRole.UserRole, str(path))
            if not self.list.count():
                self.status.setText(t("Копий пока нет.", "No backups yet.", "Încă nu există copii."))
        except (OSError, ValueError):
            self.status.setText(t("Копии недоступны.", "Backups unavailable.", "Copiile sunt indisponibile."))

    def select(self, path):
        try:
            self.agent.last_file = file_context.selected_file(path) if path else None
            self.refresh()
        except (OSError, ValueError):
            self.status.setText(self._t("Выберите обычный текстовый файл без ссылок.", "Select an original text file.",
                                       "Alege fișierul text original."))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Файлы и копии"), "", "Text (*.txt *.md *.csv *.json *.html *.htm *.log)")
        if path:
            self.select(path)

    def _selection_changed(self, row):
        item = self.list.item(row) if row >= 0 else None
        has_history = item is not None and file_history.metadata(Path(item.data(Qt.ItemDataRole.UserRole))).is_file()
        self.restore.setEnabled(item is not None)
        self.undo.setEnabled(has_history)
        self.status.clear()
        if item and not has_history:
            self.status.setText(self._t("Старая копия. Восстановите в новый файл.",
                                        "Older backup. Restore it to a new file.",
                                        "Copie veche. Restaureaz-o într-un fișier nou."))

    def review_undo(self):
        item = self.list.currentItem()
        if not item or self.preview is not None:
            return
        try:
            proposal = file_history.prepare_undo(Path(item.data(Qt.ItemDataRole.UserRole)))
            label = self._t("Отменить изменение", "Undo edit", "Anulează modificarea")
            self.preview = ChangePreview(label, str(proposal.attachment.path), proposal.attachment.text,
                                         proposal.new_text, self)
        except (ValueError, OSError, RecursionError):
            self._undo_error()
            return
        self._proposal = proposal
        self.preview.cancel.clicked.connect(self.go_back)
        self.preview.apply.clicked.connect(self._apply_undo)
        self.views.addWidget(self.preview)
        self.views.setCurrentWidget(self.preview)
        self.preview.cancel.setFocus()

    def go_back(self):
        if self.preview is None:
            return False
        self.views.setCurrentWidget(self.overview)
        self.views.removeWidget(self.preview)
        self.preview.deleteLater()
        self.preview = self._proposal = None
        self.undo.setFocus()
        return True

    def _apply_undo(self):
        from luxai import chat_attachments
        proposal = self._proposal
        if not self.go_back():
            return
        path = proposal.attachment.path
        try:
            chat_attachments.apply_text_edit(proposal, confirmed=True)
            last = self.agent.last_file
            if last and last.get("name") == path.name:
                try:
                    if file_context.context_path(last) == path:
                        self.agent.last_file = last
                except (OSError, ValueError, KeyError):
                    pass
            self.refresh()
            self.status.setText(self._t("Изменение отменено. Новая копия сохранена.",
                                        "Edit undone. A new backup was saved.",
                                        "Modificare anulată. Am păstrat o copie nouă."))
        except (ValueError, OSError, RecursionError):
            self._undo_error()

    def _undo_error(self):
        self.status.setText(self._t("Файл изменён или недоступен. Восстановите копию под другим именем.",
                                   "File changed or unavailable. Restore the copy under a new name.",
                                   "Fișier modificat sau indisponibil. Restaurează copia sub alt nume."))

    def recover(self):
        item = self.list.currentItem()
        if item is None:
            return
        try:
            source = Path(item.data(Qt.ItemDataRole.UserRole))
            name = Path(file_context.backup_name(source))
            destination, _ = QFileDialog.getSaveFileName(
                self, self.restore.text(), f"{name.stem} (1){name.suffix}", f"{name.suffix[1:].upper()} (*{name.suffix})",
                options=QFileDialog.Option.DontConfirmOverwrite)
            if not destination:
                return
            result = file_context.restore_copy(source, Path(destination))
            self.status.setText(self._t("Восстановлено", "Restored", "Restaurat") + " · " + str(result.path))
        except (OSError, ValueError):
            self.status.setText(self._t("Не удалось восстановить копию. Выберите новое имя с тем же расширением.",
                                       "Could not restore. Choose an unused name with the same extension.",
                                       "Restaurarea a eșuat. Alege un nume liber cu aceeași extensie."))


class _DiffHighlight(QSyntaxHighlighter):
    def highlightBlock(self, text):
        if text.startswith(("+", "-", "−")):
            shade = QColor("#16a34a" if text.startswith("+") else "#ef4444")
            shade.setAlpha(42)
            from PySide6.QtGui import QTextCharFormat
            fmt = QTextCharFormat()
            fmt.setBackground(shade)
            self.setFormat(0, len(text), fmt)


class ChangePreview(QFrame):
    """Only display plain data. HTML and links in the proposed edit never execute."""
    def __init__(self, action, description, before, after, parent=None):
        super().__init__(parent)
        from luxai.file_history import change_summary
        t = FileCenter._t
        self.setObjectName("Card")
        self.setProperty("i18n_skip", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        heading = QLabel(description)
        heading.setWordWrap(True)
        heading.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(heading)
        tabs = QTabWidget()
        tabs.setObjectName("WorkspaceTabs")
        layout.addWidget(tabs, 1)

        def tab(title, body):
            view = QPlainTextEdit()
            view.setReadOnly(True)
            view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            view.setPlainText(body)
            tabs.addTab(view, title)
            return view

        if before is not None:
            large = max(len(before), len(after)) > 24000 or before.count("\n") + after.count("\n") >= 2500
            title = (t("Первое изменение", "First change", "Prima modificare") if large else
                     t("Разница", "Changes", "Diferențe"))
            delta = tab(title, change_summary(before, after))
            self.highlight = _DiffHighlight(delta.document())
            tab(t("До", "Before", "Înainte"), before)
        tab(t("После", "After", "După"), after)
        footer = QHBoxLayout()
        footer.addWidget(QLabel(f"{len(before or ''):,}  →  {len(after):,}  " +
                                t("симв.", "characters", "caractere")))
        footer.addStretch()
        self.cancel = QPushButton(t("Отмена", "Cancel", "Renunță"))
        self.apply = QPushButton(action)
        self.apply.setObjectName("Primary")
        for button in (self.cancel, self.apply):
            button.setAutoDefault(False)
            footer.addWidget(button)
        layout.addLayout(footer)


def review_edit(parent, edit):
    original = edit.proposal.attachment.text if edit.proposal else None
    # A request from the active agent still needs an explicit decision, even outside chat.
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(FileCenter._t("Проверка изменений", "Review changes", "Verifică modificările"))
    dialog.resize(800, 560)
    preview = ChangePreview(FileCenter._t("Сохранить", "Save", "Salvează"), edit.question, original, edit.text, dialog)
    QVBoxLayout(dialog).addWidget(preview)
    preview.apply.clicked.connect(dialog.accept)
    preview.cancel.clicked.connect(dialog.reject)
    preview.cancel.setFocus()
    return dialog.exec() == QDialog.DialogCode.Accepted
