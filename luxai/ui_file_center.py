"""Explicit file selection and non-destructive recovery in the Jarvis chat."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QSyntaxHighlighter
from PySide6.QtWidgets import QDialog, QPlainTextEdit, QTabWidget, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from luxai import file_context, file_history
from luxai.icons import set_button_icon
from luxai.ui_i18n import get_ui_language, tr


class FileCenter(QDialog):
    def __init__(self, agent, parent=None):
        super().__init__(parent)
        self.agent = agent
        self.setProperty("i18n_skip", True)
        self.setWindowTitle(tr("Файлы и копии"))
        self.resize(600, 460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        def label(value, style="Muted"):
            widget = QLabel(value)
            widget.setObjectName(style)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            widget.setWordWrap(True)
            layout.addWidget(widget)
            return widget

        t = self._t
        label(t("Файл для команд", "File for commands", "Fișier pentru comenzi"), "ExtTitle")
        self.current = label("")
        row = QHBoxLayout()
        layout.addLayout(row)
        choose = QPushButton(t("Выбрать файл", "Choose file", "Alege fișierul"))
        set_button_icon(choose, "folder-open")
        choose.clicked.connect(self.choose)
        row.addWidget(choose)
        self.forget = QPushButton(t("Забыть файл", "Forget file", "Uită fișierul"))
        self.forget.clicked.connect(lambda: self.select(None))
        row.addWidget(self.forget)
        label(t("В команде можно сказать «в нём». Jarvis запомнит файл после перезапуска.",
                "Say “in it” in your next command. Jarvis remembers the file after restarting.",
                "Poți spune „în el” în următoarea comandă. Jarvis reține fișierul după repornire."))
        label(t("Резервные копии", "Backups", "Copii de siguranță"), "ExtTitle")
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        self.status = label("")
        self.restore = QPushButton(t("Восстановить в новый файл", "Restore to a new file", "Restaurează într-un fișier nou"))
        self.restore.clicked.connect(self.recover)
        self.restore.setEnabled(False)
        self.list.currentRowChanged.connect(lambda i: self.restore.setEnabled(i >= 0))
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
        path, _ = QFileDialog.getOpenFileName(self, self.windowTitle(), "", "Text (*.txt *.md *.csv *.json *.html *.htm *.log)")
        if path:
            self.select(path)

    def _selection_changed(self, row):
        item = self.list.item(row) if row >= 0 else None
        has_history = item is not None and file_history.metadata(Path(item.data(Qt.ItemDataRole.UserRole))).is_file()
        self.undo.setEnabled(has_history)
        self.status.clear()
        if item and not has_history:
            self.status.setText(self._t("Старая копия. Восстановите в новый файл.",
                                        "Older backup. Restore it to a new file.",
                                        "Copie veche. Restaureaz-o într-un fișier nou."))

    def review_undo(self):
        from luxai import chat_attachments
        item = self.list.currentItem()
        if not item:
            return
        try:
            proposal = file_history.prepare_undo(Path(item.data(Qt.ItemDataRole.UserRole)))
            label = self._t("Отменить изменение", "Undo edit", "Anulează modificarea")
            path = proposal.attachment.path
            dialog = ChangePreview(label, str(path), proposal.attachment.text, proposal.new_text, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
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


class ChangePreview(QDialog):
    """Only display plain data. HTML and links in the proposed edit never execute."""
    def __init__(self, action, description, before, after, parent=None):
        super().__init__(parent)
        from luxai.file_history import change_summary
        t = FileCenter._t
        self.setWindowTitle(t("Проверка изменений", "Review changes", "Verifică modificările"))
        self.setProperty("i18n_skip", True)
        self.resize(800, 560)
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
        cancel = QPushButton(t("Отмена", "Cancel", "Renunță"))
        cancel.clicked.connect(self.reject)
        self.apply = QPushButton(action)
        self.apply.setObjectName("Primary")
        self.apply.clicked.connect(self.accept)
        for button in (cancel, self.apply):
            button.setAutoDefault(False)
            footer.addWidget(button)
        layout.addLayout(footer)
        cancel.setFocus()


def review_edit(parent, edit):
    original = edit.proposal.attachment.text if edit.proposal else None
    dialog = ChangePreview(FileCenter._t("Сохранить", "Save", "Salvează"), edit.question, original, edit.text, parent)
    return dialog.exec() == QDialog.DialogCode.Accepted
