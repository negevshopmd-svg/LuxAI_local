"""Real navigation for the two Jarvis AI tools, using isolated notes, tasks and backups."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import main
from luxai import chat_attachments as files, command_registry
from luxai.task_memory import TaskMemory
from luxai.ui_file_center import FileCenter
from luxai.ui_i18n import get_ui_language, set_ui_language
from luxai.ui_memory import MemoryCenter


class EmbeddedAITests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        config = self.root / "config.json"
        config.write_text(json.dumps({
            "microphone_enabled": False, "tts_enabled": False, "online_agent_enabled": False,
            "ui_animations": False, "minimize_to_tray": False, "ui_language": "ru",
            "local_llm_fallback_enabled": False, "ui_sidebar_collapsed": True,
            "ui_theme": "dark", "ui_background": "#000000", "ui_accent": "#f97316",
        }), encoding="utf-8")
        self.addCleanup(set_ui_language, get_ui_language())
        self.addCleanup(self.app.setStyleSheet, self.app.styleSheet())
        self.enterContext(patch.object(main, "CONFIG", config))
        self.enterContext(patch.object(command_registry, "REGISTRY_FILE", self.root / "commands.json"))
        self.enterContext(patch.object(files, "BACKUP_ROOT", self.root / "backups"))
        self.enterContext(patch("sounddevice.query_devices", return_value=[]))
        for name in ("_ocr_setup_worker", "_startup_ai_checks", "_setup_tray", "_refresh_autostart_entry",
                     "_install_foreground_hook", "_remember_external_window", "_setup_command_triggers"):
            self.enterContext(patch.object(main.MainWindow, name))
        self.window = w = main.MainWindow()
        self.addCleanup(self.dispose)
        w._agent_memory = TaskMemory(self.root / "tasks.json")
        w.resize(1050, 660)
        w.show()
        w.show_page(3)
        w.command.setText("ciornă")
        w.append_message("Tu", "mesaj", "#79a6ff")
        self.app.processEvents()

    def dispose(self):
        self.window._quitting = True
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def open_view(self, button, kind, title):
        w = self.window
        before = {v for v in self.app.topLevelWidgets() if v.isVisible()}
        button.click()
        self.app.processEvents()
        self.assertEqual(before, {v for v in self.app.topLevelWidgets() if v.isVisible()})
        self.assertEqual(w.pages.count(), 6)
        self.assertTrue(w.nav_buttons[3].property("active"))
        view = w.chat_pages.currentWidget()
        self.assertIsInstance(view, kind)
        self.assertTrue(view.isVisible())
        self.assertIs(view.window(), w)
        self.assertFalse(w.log.isVisible())
        self.assertTrue(w.window_header.back_button.isVisible())
        self.assertEqual(w.header_title.text(), "Jarvis   |   Jarvis AI   |   " + title)
        return view

    def check_chat(self):
        w = self.window
        self.app.processEvents()
        self.assertEqual(w.header_title.text(), "Jarvis   |   Jarvis AI")
        self.assertFalse(w.window_header.back_button.isVisible())
        self.assertEqual(w.chat_pages.count(), 1)
        self.assertTrue(w.log.isVisible())
        self.assertIn("mesaj", w.log.toPlainText())
        self.assertEqual(w.command.text(), "ciornă")

    def test_navigation_and_language(self):
        w = self.window
        for language, memory, backups in (("ru", "Память", "Файлы и копии"),
                                          ("ro", "Memorie", "Fișiere și copii"),
                                          ("en", "Memory", "Files and backups")):
            w.cfg["ui_language"] = language
            w.apply_ui_language()
            self.open_view(w.memory_center, MemoryCenter, memory)
            w.window_header.back_button.click()
            self.check_chat()
            view = self.open_view(w.file_center, FileCenter, backups)
            QTest.keyClick(view.list, Qt.Key.Key_Escape)
            self.check_chat()
            self.open_view(w.file_center, FileCenter, backups)
            w.show_page(0)
            self.assertFalse(w.window_header.back_button.isVisible())
            w.show_page(3)
            self.check_chat()

    def test_memory_actions_still_use_the_window_after_reparenting(self):
        w = self.window
        tasks = w._task_memory()
        key = tasks.create_task("Test task")
        tasks.save_checkpoint(key, steps=[], user_answers=[], pending_question="What?", status="waiting")
        tasks.set_state(key, "waiting")
        view = self.open_view(w.memory_center, MemoryCenter, "Память")
        w.agent.history.append("old")
        w.online_planner._cache["old"] = "result"
        view.body.setPlainText("Short answers")
        view.save.click()
        self.assertFalse(w.agent.history)
        self.assertFalse(w.online_planner._cache)
        view.remove.click()
        self.assertTrue(view.confirm_delete.isVisible())
        w.window_header.back_button.click()
        self.assertTrue(view.isVisible())
        self.assertEqual(len(w.notebook.entries()["notes"]), 1)
        view.tabs.setCurrentIndex(1)
        with patch.object(w, "resume_saved_task", return_value=True) as resume:
            view.resume.click()
            resume.assert_called_once_with(key)
        self.check_chat()

    def test_undo_back_and_stale_file_are_safe(self):
        w = self.window
        path = self.root / "test.md"
        path.write_bytes(b"Original")
        item = files.load_attachment(path)
        files.apply_text_edit(files.propose_text_edit([item], item.id, "Updated"), confirmed=True)
        view = self.open_view(w.file_center, FileCenter, "Файлы и копии")
        with patch("luxai.ui_file_center.QFileDialog.getOpenFileName", return_value=(str(path), "")):
            view.choose()
        self.assertEqual(view.current.text(), str(path))
        view.forget.click()
        self.assertIsNone(w.agent.last_file)
        self.assertTrue(path.is_file())
        view.list.setCurrentRow(0)
        view.undo.click()
        self.assertIs(view.preview.window(), w)
        w.window_header.back_button.click()
        self.assertIsNone(view.preview)
        self.assertTrue(view.list.isVisible())
        self.assertEqual(path.read_bytes(), b"Updated")
        view.undo.click()
        path.write_bytes(b"External change")
        view.preview.apply.click()
        self.assertEqual(path.read_bytes(), b"External change")
        self.assertTrue(view.status.text())
        w.window_header.back_button.click()
        self.check_chat()
