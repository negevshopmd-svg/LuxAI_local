"""Exercise desktop file requests and translucent island frame reuse without using the real desktop."""
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest import mock

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from luxai import file_actions as files
from luxai.agent import LocalAgent
from luxai.command_registry import CommandRegistry
from luxai.status_island import Activity
from luxai.ui_status_island import IslandWindow


class FileRequests(unittest.TestCase):
    def test_exact_chat_route_creates_and_verifies_the_actual_file(self):
        from main import MainWindow
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            commands = CommandRegistry(path=base / "commands.json")
            host = NS(cfg={"language": "ru"}, agent=LocalAgent({"language": "ru"}),
                      command_registry=commands, _command_queue=[{}], _closed=False, direct_task_ready=mock.Mock())
            host._start_native_plan = lambda text, plan: MainWindow._native_plan_worker(host, text, plan)
            text = "создай хтмл файл на рабочем столе"
            with mock.patch.object(files, "user_folder", return_value=base / "Desktop"), \
                    mock.patch("luxai.local_shell.execute_shell_plan") as shell:
                for name in ("index.html", "index (2).html"):
                    self.assertTrue(MainWindow._route_prepare(host, {}, text, {}))
                    self.assertIn(name, host.direct_task_ready.emit.call_args.args[-1])
                    self.assertTrue(host.agent.last_execution_success)
                    self.assertTrue((base / "Desktop" / name).read_text(encoding="utf-8").startswith("<!doctype html>"))
                    self.assertEqual(host.agent.last_file["name"], name)
                shell.assert_not_called()

    def test_supported_names_and_formats(self):
        for text, expected in [
            ("Jarvis, creează un fișier HTML numit Salut pe desktop", ("Salut.html", "desktop")),
            ("Create an HTML file named Example in Documents", ("Example.html", "documents")),
            ("Создай на рабочем столе html-файл", ("index.html", "desktop")),
            ("Создай файл Новости.хтмл в загрузках", ("Новости.html", "downloads")),
            ("Create a CSV file named list on the desktop", ("list.csv", "desktop")),
            ("Создай папку Мои проекты на рабочем столе", ("Мои проекты", "desktop")),
            ("Creează un fișier HTML pe desktop", ("index.html", "desktop")),
            ("Creează un dosar numit Cursuri în documente", ("Cursuri", "documents")),
        ]:
            with self.subTest(text=text):
                result = files.parse_file_intent(text)
                self.assertEqual((result["target"], result["location"]), expected)

    def test_compound_or_unrequested_work_is_not_shortened(self):
        for text in ("Don't create an HTML file", "create a file named ../escape.html", "create a file app.exe",
                     "create an HTML file and open it", "создай файл и запусти браузер", "how to create a file"):
            self.assertIsNone(files.parse_create_request(text), text)
            self.assertIsNone(files.parse_file_intent(text), text)

    def test_text_is_literal_and_denial_makes_no_file(self):
        plan = files.parse_create_request("create an html file on desktop with text <b>hello</b>")
        self.assertIn("&lt;b&gt;hello&lt;/b&gt;", plan["content"])
        with mock.patch("luxai.agent.create_user_item") as create:
            LocalAgent({"language": "en"}).execute_plan("create file", plan, confirm_callback=lambda _: False)
            create.assert_not_called()

    def test_invalid_verification_never_claims_an_action_was_executed(self):
        from luxai.desktop_agent import DesktopRuntime
        runtime = DesktopRuntime("создай хтмл файл на рабочем столе", None, {"language": "ru"})
        args = {"shell": "powershell", "command": "Get-Date", "purpose": "example",
                "verification": {"command": "not-a-verification", "expect": "True"}}
        with mock.patch("luxai.local_shell._run") as run:
            result = runtime("shell", args, {})
            run.assert_not_called()
        self.assertFalse(result.ok)
        self.assertFalse(result.data["executed"])
        self.assertIn("не запускалась", result.summary)


class IslandFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_collapse_clears_last_frame_and_keeps_bubble_compact(self):
        window = IslandWindow()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window.apply({"animation": "off"}, "ru", "#f97316")
        window.set_content(Activity("media", "Музыка", progress=0.5), Activity("timer", "1:00"), {})
        frame = QImage(window.size(), QImage.Format.Format_ARGB32_Premultiplied)
        frame.fill(Qt.GlobalColor.transparent)

        def paint():
            with QPainter(frame) as painter:
                window._paint_frame(painter)

        window.expanded = True
        window._rect = window._to = window._pill_rect(*window._target_size())
        paint()
        self.assertGreater(frame.pixelColor(frame.width() // 2, 100).alpha(), 0)
        window.expanded = False
        self.assertLessEqual(window._second_rect().height(), 36)
        with mock.patch.object(window, "_paint_icon", wraps=window._paint_icon) as icon:
            paint()
            self.assertLessEqual(icon.call_args.args[1].height(), 46)
        window._rect = window._to = window._pill_rect(*window._target_size())
        paint()
        self.assertEqual(frame.pixelColor(frame.width() // 2, 100).alpha(), 0)
        self.assertGreater(frame.pixelColor(frame.width() // 2, 28).alpha(), 0)
        window._rect = QRectF()
        paint()
        self.assertEqual(frame.pixelColor(frame.width() // 2, 28).alpha(), 0)
        self.assertEqual(window._buttons, [])
