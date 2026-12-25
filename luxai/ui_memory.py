"""Manage explicit memories and review the agent's verified task history."""
from datetime import datetime
from html import escape
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)
from luxai.ui_choices import ChoiceBox
from luxai.ui_i18n import get_ui_language


def t(ru, en, ro):
    return {"ro": ro, "en": en}.get(get_ui_language(), ru)


def _state(name):
    return {
        "planned": t("План", "Planned", "Planificată"),
        "running": t("В работе", "In progress", "În lucru"),
        "waiting": t("Нужен ответ", "Waiting", "Așteaptă răspuns"),
        "succeeded": t("Проверено", "Verified", "Verificată"),
        "unverified": t("Не проверено", "Unverified", "Neverificată"),
        "cancelled": t("Отменено", "Cancelled", "Anulată"),
        "failed": t("Ошибка", "Failed", "Eșuată"),
    }.get(name, name)


def _tool(name):
    return {
        "open_app": t("Открытие приложения", "Open application", "Deschidere aplicație"),
        "screenshot": t("Снимок", "Screenshot", "Captură"),
        "desktop_input": t("Ввод", "Input", "Introducere"),
        "desktop_action": t("Действие Windows", "Windows action", "Acțiune Windows"),
        "visual_task": t("Анализ экрана", "Screen task", "Acțiune pe ecran"),
        "research": t("Поиск", "Research", "Căutare"),
        "shell": t("Локальная команда", "Local command", "Comandă locală"),
    }.get(name, name)


def progress_label(event):
    kind = event.get("event")
    if kind == "plan":
        return t("План", "Plan", "Plan") + " · " + " → ".join(event["plan"])[:140]
    if kind == "replanning":
        return t("Повторяю планирование…", "Retrying planning…", "Reîncerc planificarea…")
    if kind == "tool_started":
        return t("Шаг", "Step", "Pas") + f" {event['step']} · " + _tool(event["tool"])
    if kind == "tool_result":
        return (_state("succeeded") if event["result"].get("verified") else
                t("Проверяю следующий шаг…", "Checking next step…", "Verific pasul următor…"))
    return ""


def task_report(task):
    from luxai.task_agent import goal_parts
    checkpoint = task.get("checkpoint", {})
    try:
        when = datetime.fromisoformat(task["updated_at"]).astimezone().strftime("%d.%m.%Y %H:%M")
    except (OSError, ValueError, OverflowError):
        when = ""
    lines = [_state(task["state"]) + "   ·   " + when, task["goal"]]
    plan = checkpoint.get("plan") or goal_parts(task["goal"])
    if plan:
        lines += ["", t("План", "Plan", "Plan")]
        lines += [f"{i}. {label}" for i, label in enumerate(plan, 1)]
    if checkpoint.get("steps"):
        lines += ["", t("Выполнение и проверка", "Execution and checks", "Execuție și verificare")]
        for step in checkpoint["steps"]:
            verified = step.get("verified") and step.get("ok") and step.get("evidence")
            mark = "✓" if verified else ("?" if step["ok"] else "×")
            lines.append(f"{mark}  {step['step']}. {_tool(step['tool'])} · {step['summary']}")
    result = checkpoint.get("pending_question") or task["summary"]
    if result:
        lines.extend(["", result])
    return "\n".join(lines)


def button(text, handler, *, primary=False):
    control = QPushButton(text)
    control.setAutoDefault(False)
    if primary:
        control.setObjectName("Primary")
    control.clicked.connect(handler)
    return control


def hint(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName("Muted")
    return label


def _columns(tabs, name):
    page = QFrame()
    page.setObjectName("Card")
    tabs.addTab(page, name)
    box = QHBoxLayout(page)
    box.setSpacing(14)
    box.setContentsMargins(18, 18, 18, 18)
    items = QListWidget()
    items.setObjectName("WorkspaceList")
    items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    items.setMinimumWidth(235)
    items.setTextElideMode(Qt.TextElideMode.ElideRight)
    box.addWidget(items, 4)
    controls = QVBoxLayout()
    controls.setSpacing(10)
    box.addLayout(controls, 6)
    return items, controls


class MemoryCenter(QWidget):
    resumed = Signal()

    def __init__(self, notebook, tasks, parent=None):
        super().__init__(parent)
        self.setProperty("i18n_skip", True)
        self.setObjectName("AIPane")
        # Adding this view to the chat stack changes its Qt parent.
        self.owner = parent
        self._pending_delete = None
        self.notebook, self.tasks = notebook, tasks
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("WorkspaceTabs")
        outer.addWidget(self.tabs, 1)
        self.notes, form = _columns(self.tabs, t("Проекты и предпочтения", "Projects and preferences", "Proiecte și preferințe"))
        self.kind = ChoiceBox()
        self.kind.addItem(t("Предпочтение", "Preference", "Preferință"), "preference")
        self.kind.addItem(t("Проект", "Project", "Proiect"), "project")
        form.addWidget(self.kind)
        self.body = QPlainTextEdit()
        self.body.setPlaceholderText(t("Например, отвечай кратко. Или укажи название и детали проекта.",
                                       "For example, keep replies brief. Or enter a project name and details.",
                                       "De exemplu, răspunde pe scurt. Sau scrie numele și detaliile proiectului."))
        form.addWidget(self.body, 1)
        form.addWidget(hint(t("До 600 символов. Не сохраняйте пароли и ключи. Проекты учитываются при упоминании.",
                              "Up to 600 characters. Avoid passwords and keys. Mention a project to use it.",
                              "Maximum 600 de caractere. Evită parolele și cheile. Menționează proiectul ca să îl folosești.")))
        row = QHBoxLayout()
        form.addLayout(row)
        self.add = button(t("Новая", "New", "Adaugă"), self.new)
        self.remove = button(t("Удалить", "Delete", "Șterge"), self.delete_note)
        self.save = button(t("Сохранить", "Save", "Salvează"), self.save_note, primary=True)
        for control in (self.add, self.remove, self.save):
            row.addWidget(control)
        self.cloud = QCheckBox(t("Использовать записи в облачном AI", "Use notes with cloud AI", "Folosește notițele cu AI-ul cloud"))
        form.addWidget(self.cloud)
        form.addWidget(hint(t("По умолчанию записи доступны только локальному чату. При включении подходящие записи передаются провайдеру AI.",
                              "Local chat only by default. When enabled, relevant notes are sent to the AI provider.",
                              "Implicit, doar chatul local le folosește. Dacă activezi opțiunea, notițele relevante ajung la furnizorul AI.")))
        self.cloud.clicked.connect(self.set_cloud)
        self.notes.currentRowChanged.connect(self.show_note)
        self.rows, history = _columns(self.tabs, t("Задачи агента", "Agent tasks", "Sarcinile agentului"))
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setPlaceholderText(t("Сохранённых задач пока нет.", "No tasks saved yet.", "Încă nu sunt sarcini salvate."))
        history.addWidget(self.report)
        history.addWidget(hint(t("До 50 задач. При возобновлении Jarvis заново проверит результат.",
                                 "Up to 50 tasks. Jarvis needs fresh evidence when resuming.",
                                 "Până la 50 de sarcini. La reluare, Jarvis verifică din nou rezultatul.")))
        row = QHBoxLayout()
        history.addLayout(row)
        self.forget = button(t("Удалить", "Delete", "Șterge"), lambda: self.delete_task(False))
        self.clear = button(t("Очистить историю", "Clear history", "Șterge istoricul"), lambda: self.delete_task(True))
        self.resume = button(t("Продолжить", "Resume", "Reia"), self.resume_task, primary=True)
        for control in (self.forget, self.clear, self.resume):
            row.addWidget(control)
        self.rows.currentRowChanged.connect(self.show_task)
        self.status = hint("")
        footer = QHBoxLayout()
        outer.addLayout(footer)
        footer.addWidget(self.status, 1)
        self.cancel_delete = button(t("Отмена", "Cancel", "Renunță"), self.go_back)
        self.confirm_delete = button(t("Удалить", "Delete", "Șterge"), self._apply_delete)
        for control in (self.cancel_delete, self.confirm_delete):
            footer.addWidget(control)
            control.hide()
        self.refresh_notes()
        self.refresh_tasks()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_tasks)
        if self.busy():
            self.timer.start(1800)

    def busy(self):
        return bool(getattr(self.owner, "_processing", False))

    def error(self):
        self.status.setText(t("Не удалось обновить память. Проверьте данные и доступ к файлу.",
                              "Could not update memory. Check your entry and file access.",
                              "Nu am putut actualiza memoria. Verifică datele și accesul la fișier."))

    def invalidate(self):
        owner = self.owner
        if owner is not None:
            owner.agent.history.clear()
            owner.online_planner._cache.clear()

    def refresh_notes(self, selected=None):
        self.notes.clear()
        self.entries = []
        try:
            data = self.notebook.entries()
            self.entries = data["notes"]
            self.cloud.setChecked(data["cloud"])
            index = -1
            for i, note in enumerate(self.entries):
                kind = self.kind.itemText(self.kind.findData(note["kind"]))
                self.notes.addItem(kind + " · " + " ".join(note["text"].split()))
                self.notes.item(i).setToolTip(escape(note["text"]))
                if note["id"] == selected:
                    index = i
            self.notes.setCurrentRow(index)
            self.show_note(index)
        except (OSError, ValueError):
            self.error()

    def show_note(self, row):
        note = self.entries[row] if row >= 0 else None
        self.body.setPlainText(note["text"] if note else "")
        if note:
            self.kind.setCurrentIndex(self.kind.findData(note["kind"]))
        self.remove.setEnabled(bool(note))

    def new(self):
        self.notes.setCurrentRow(-1)
        self.show_note(-1)
        self.body.setFocus()

    def save_note(self):
        row = self.notes.currentRow()
        key = self.entries[row]["id"] if row >= 0 else None
        try:
            key = self.notebook.save(self.kind.currentData(), self.body.toPlainText(), key)
            self.invalidate()
            self.refresh_notes(key)
            self.status.setText(t("Сохранено на этом компьютере.", "Saved on this computer.", "Salvat pe acest calculator."))
        except (OSError, ValueError):
            self.error()

    def set_cloud(self, enabled):
        try:
            self.notebook.set_cloud(enabled)
            self.invalidate()
        except (OSError, ValueError):
            self.cloud.setChecked(not enabled)
            self.error()

    def _ask_delete(self, message, action):
        self._pending_delete = action
        self.tabs.setEnabled(False)
        self.status.setText(message)
        self.confirm_delete.show()
        self.cancel_delete.show()
        self.cancel_delete.setFocus()

    def go_back(self):
        """Cancel the pending deletion before navigating away."""
        if self._pending_delete is None:
            return False
        self._pending_delete = None
        self.confirm_delete.hide()
        self.cancel_delete.hide()
        self.status.clear()
        self.tabs.setEnabled(True)
        return True

    def _apply_delete(self):
        action = self._pending_delete
        if action is not None:
            self.go_back()
            action()

    def delete_note(self):
        row = self.notes.currentRow()
        if row < 0:
            return
        key = self.entries[row]["id"]
        self._ask_delete(t("Удалить эту запись?", "Delete this note?", "Ștergi această notiță?"),
                         lambda: self._forget_note(key))

    def _forget_note(self, key):
        try:
            self.notebook.forget(key)
            self.invalidate()
            self.status.clear()
            self.refresh_notes()
        except (OSError, ValueError):
            self.error()

    def refresh_tasks(self):
        previous = self.rows.currentRow()
        selected = self.history[previous]["id"] if previous >= 0 else ""
        try:
            records = self.tasks.list_tasks(limit=50)
            recovery = getattr(self.tasks, "last_recovery", None)
            issues = getattr(self.tasks, "read_issues", 0)
            if issues or recovery:
                self.status.setText(t("Повреждённые записи в истории: ", "Damaged history entries: ",
                                      "Înregistrări deteriorate în istoric: ") + str(issues or recovery[0])
                                    + ("" if issues else " · " + recovery[1]))
        except (ValueError, OSError):
            self.error()
            records = []
        self.rows.clear()
        self.history = records
        index = 0 if records else -1
        for row, task in enumerate(records):
            self.rows.addItem(_state(task["state"]) + " · " + " ".join(task["goal"].split()))
            self.rows.item(row).setToolTip(escape(task["goal"]))
            if task["id"] == selected:
                index = row
        self.rows.setCurrentRow(index)
        self.show_task(index)
        if not self.busy() and hasattr(self, "timer"):
            self.timer.stop()

    def show_task(self, index):
        task = self.history[index] if index >= 0 else None
        self.report.setPlainText(task_report(task) if task else "")
        self.forget.setEnabled(bool(task) and not self.busy())
        self.clear.setEnabled(bool(self.history) and not self.busy())
        can_resume = (task and task.get("checkpoint") and task["state"] in
                      {"waiting", "running", "failed", "unverified"})
        self.resume.setEnabled(bool(can_resume) and not self.busy())

    def delete_task(self, all_tasks=False):
        index = self.rows.currentRow()
        if (index < 0 and not all_tasks) or self.busy():
            return
        key = None if all_tasks else self.history[index]["id"]
        message = (t("Удалить все задачи и связанные подсказки?", "Delete all tasks and their saved hints?",
                     "Ștergi toate sarcinile și sugestiile asociate?") if all_tasks else
                   t("Удалить задачу и её подсказки?", "Delete this task and its hints?", "Ștergi sarcina și sugestiile ei?"))
        self._ask_delete(message, lambda: self._forget_task(key))

    def _forget_task(self, key):
        if self.busy():
            self.refresh_tasks()
            self.timer.start(1800)
            return
        try:
            self.tasks.forget(key)
            owner = self.owner
            pending = getattr(owner, "_pending_agent_task", None)
            if pending and (not key or key == pending["task_id"]):
                owner._pending_agent_task = owner._adaptive_runtime = None
                owner.mic_status.clear()
                owner._dispatch_command()
            self.invalidate()
            self.refresh_tasks()
        except (ValueError, OSError, KeyError):
            self.error()

    def resume_task(self):
        index = self.rows.currentRow()
        owner = self.owner
        if self.busy() or index < 0 or owner is None:
            return
        try:
            if owner.resume_saved_task(self.history[index]["id"]):
                self.resumed.emit()
            else:
                self.status.setText(t("Сначала завершите текущую задачу.", "Complete the current task first.",
                                      "Încheie mai întâi sarcina curentă."))
        except (OSError, ValueError, KeyError):
            self.status.setText(t("Задачу нельзя безопасно продолжить. Отправьте запрос заново.",
                                  "This task cannot safely resume. Send a new request.",
                                  "Sarcina nu poate fi reluată în siguranță. Trimite o cerere nouă."))
