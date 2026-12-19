"""Explicit file selection and non-destructive recovery in the Jarvis chat."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from luxai import file_context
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
        layout.addWidget(self.restore)
        for button in (choose, self.forget, self.restore):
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
