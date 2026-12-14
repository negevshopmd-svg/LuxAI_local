"""Regression: 'Напиши в нем ...' and 'Напиши в index.html ...' typed into Jarvis after a Desktop create.

Exercise the actual command queue, owner-message entry point, voice and local agent against
isolated known folders. No real Desktop, network, clipboard, live Telegram, or global keystrokes.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import threading
import time
import unittest
from unittest import mock

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from luxai import chat_attachments, file_actions, file_edits
from luxai.agent import LocalAgent
from luxai.command_registry import CommandRegistry
from luxai.dictation import voice_dictation_request
from luxai.file_requests import parse_file_edit
from luxai.voice_actions import parse_action_sequence
from main import MainWindow

CREATE = "создай хтмл файл на рабочем столе"
REQUEST = "Напиши в нем простой код для обычного сайта где будет про тебя"
NAMED = REQUEST.replace("в нем", "в index.html")
ORIGIN = {"telegram_chat": 1, "speak": False, "confirmed": False}


class ParserTests(unittest.TestCase):
    def test_real_phrases_and_spoken_equivalents(self):
        cases = (
            (REQUEST, "@last"), (NAMED, "index.html"),
            ("Джарвис, напиши в нём простой код", "@last"),
            ("Запиши в него текст: Привет", "@last"),
            ("Напиши в файл индекс точка хтмл сайт", "index.html"),
            ("Напиши в файл index.хтмл простой код", "index.html"),
            ("Дополни", None),
            ("Добавь в этот файл «первая строка»", "@last"),
            ("Допиши в index (2).html последнюю строку", "index (2).html"),
            ("Вставь «привет» в файл «Второй пример.txt»", "Второй пример.txt"),
            ("Please write a simple page about you in index.html", "index.html"),
            ("Write in it a short story", "@last"), ("Append to that file hello", "@last"),
            ("Scrie în el o pagină despre tine", "@last"),
            ("Scrie in acest fisier un site despre tine", "@last"),
            ("Poți să scrii în fișierul „Bună ziua.txt” ceva", "Bună ziua.txt"),
            ("Scrie în file.txt salut", "file.txt"),
            ("Scrie în index punct html un site despre tine", "index.html"),
        )
        for phrase, target in cases:
            with self.subTest(phrase=phrase):
                parsed = parse_file_edit(phrase)
                self.assertEqual(parsed.target if parsed else None, target)
                self.assertIsNone(parse_action_sequence(phrase))

    def test_format_destination_and_word_order(self):
        for text, name in (("Напиши код в index.html для сайта про тебя", "index.html"),
                           ("Напиши мне код в файле index.html про тебя", "index.html"),
                           ("Напиши в файл Мои заметки.txt «Добрый день»", "Мои заметки.txt"),
                           ("Напиши в файл под названием story.txt «Сказка»", "story.txt"),
                           ("Scrie cod în index.html pentru un site despre tine", "index.html"),
                           ("Write a website about you in index.html", "index.html")):
            self.assertEqual(parse_file_edit(text).target, name)
        self.assertEqual(file_actions.parse_create_request("создай index.html")["target"], "index.html")
        for text in ("Напиши в этом хтмл файле сайт про тебя", "Scrie în fișierul HTML un site despre tine",
                     "Write in this HTML file a site about you"):
            self.assertEqual(parse_file_edit(text).file_type, ".html")

    def test_unrelated_requests_are_never_file_edits(self):
        for phrase in (
            "не напиши в нем код", "Как написать в index.html код?", "Don't write to index.html",
            "Nu scrie în el un site", "Напиши мне письмо", "Напиши в Telegram Привет",
            "напиши в блокноте привет", "scrie salut apoi apasă Enter", "Включи микрофон в OBS",
            "Напиши Ханзо в Дискорде привет", "write to Alice", 'write "visit example.com"',
            "Save document", "how do I write to file.txt", "create a file and open it",
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(parse_file_edit(phrase))
        self.assertEqual(parse_action_sequence("Напиши Привет")[0]["target"], "Привет")
        self.assertEqual(len(parse_action_sequence("scrie salut apoi apasă Enter")), 2)

    def test_smart_dictation_cannot_capture_a_file_destination(self):
        for phrase in (REQUEST, NAMED, "Jarvis, scrie în el un site", "write hello to notes.md"):
            self.assertIsNone(voice_dictation_request(phrase, "напиши, scrie, write"), phrase)
        self.assertEqual(voice_dictation_request("Джарвис, напиши привет", "напиши"), "привет")

    def test_location_and_literal_data_are_separate(self):
        for phrase, location in (
            ("Напиши в x.txt в документах «слова на рабочем столе»", "documents"),
            ("Scrie în x.txt din descărcări „note pe desktop”", "downloads"),
            ("Write to x.txt on the desktop “a file in documents”", "desktop"),
            ("Write Hello to x.txt in Downloads", "downloads"),
        ):
            self.assertEqual(parse_file_edit(phrase).location, location)
        self.assertEqual(parse_file_edit("Напиши в ds.txt «mic и затем DS»").payload, "«mic и затем DS»")

    def test_never_delete_last_item_for_other_or_incomplete_requests(self):
        for phrase in ("Не удали файл a.txt", "Как удалить файл x.txt?", "delete history", "удали папку",
                       "удали файл", "удали ../x.txt", "delete file C:\\foo.txt", "Don't delete it",
                       "напиши в notes.txt «удали файл x.txt»", "do not rename it to notes.txt"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(file_actions.parse_file_intent(phrase))
        for phrase in ("Удали example.txt", "delete file example.txt", "Șterge fișierul example.txt"):
            self.assertEqual(file_actions.parse_file_intent(phrase)["source"], "example.txt")
        self.assertEqual(file_actions.parse_file_intent("удали его")["source"], "@last")


class IsolatedFiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.backups = self.home / "backups"
        original = file_actions.user_folder
        self.enterContext(mock.patch.object(file_actions, "user_folder",
                                           side_effect=lambda location, home=None: original(location, self.home)))
        self.enterContext(mock.patch.object(chat_attachments, "BACKUP_ROOT", self.backups))
        self.desktop = self.home / "Desktop"
        self.desktop.mkdir()
        self.agent = LocalAgent({"language": "ru"})
        self.approve = mock.Mock(return_value=True)
        self.model = self.enterContext(mock.patch.object(self.agent, "_load_llm", return_value=None))

    def run_agent(self, text):
        return self.agent.handle_fast(text, self.approve)

    def test_fills_the_newest_duplicate_without_touching_the_previous_file(self):
        first = self.desktop / "index.html"
        first.write_text("keep this", encoding="utf-8")
        self.run_agent(CREATE)
        second = self.desktop / "index (2).html"
        before = second.read_bytes()
        reply = self.run_agent(REQUEST)
        self.assertTrue(self.agent.last_execution_success, reply)
        self.assertIn("index (2).html", reply)
        self.assertEqual(first.read_bytes(), b"keep this")
        content = second.read_text(encoding="utf-8")
        self.assertIn('lang="ru"', content)
        self.assertIn("Jarvis", content)
        self.assertIn("голосовой помощник", content)
        self.assertIn("viewport", content)
        self.assertNotIn("<script", content)
        self.assertEqual(next(self.backups.iterdir()).read_bytes(), before)
        self.model.assert_not_called()

    def test_create_and_write_is_one_exclusive_verified_write(self):
        for language, text, suffix in (
            ("ru", CREATE + " и напиши в нём простой код для сайта про тебя", ""),
            ("en", "Create an HTML file on desktop and write in it a website about you", " (2)"),
            ("ro", "Creează un fișier HTML pe desktop și scrie în el un site despre tine", " (3)"),
        ):
            self.agent.update_config({"language": language})
            self.approve.reset_mock()
            reply = self.run_agent(text)
            self.assertTrue(self.agent.last_execution_success, reply)
            self.approve.assert_called_once()
            self.assertIn(f'lang="{language}"', (self.desktop / f"index{suffix}.html").read_text(encoding="utf-8"))
        self.assertFalse(self.backups.exists())

    def test_missing_context_or_name_never_mutates_another_file(self):
        path = self.desktop / "index.html"
        path.write_bytes(b"original")
        for phrase in (REQUEST, "Напиши в other.txt привет", "Напиши в index.html", "Write to file a note",
                       "Напиши в C:\\x.txt текст", "Write to ../test.txt hello", "Write in file go.exe now",
                       "Напиши в файл CON.txt test", "Write to .env.txt secret"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(parse_file_edit(phrase))
                self.run_agent(phrase)
                self.assertFalse(self.agent.last_execution_success)
                self.assertEqual(path.read_bytes(), b"original")
        self.approve.assert_not_called()
        self.assertIsNone(self.agent.last_file)
        self.assertFalse(self.backups.exists())

    def test_typed_pronoun_never_edits_a_different_type(self):
        self.run_agent("create file notes.txt")
        self.run_agent("Напиши в HTML файле сайт про тебя")
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual((self.desktop / "notes.txt").read_bytes(), b"")
        self.assertFalse(self.backups.exists())

    def test_no_duplicate_write_when_asked_twice(self):
        self.run_agent(CREATE)
        self.run_agent(REQUEST)
        file = self.desktop / "index.html"
        before = file.stat().st_mtime_ns
        self.assertIn("уже", self.run_agent(NAMED))
        self.assertEqual(before, file.stat().st_mtime_ns)
        self.assertEqual(len(list(self.backups.iterdir())), 1)

    def test_pronoun_preserves_folder_and_does_not_override_an_explicit_name(self):
        first = self.desktop / "notes.txt"
        first.write_bytes(b"desktop")
        self.run_agent("Create a file named notes.txt in Documents")
        self.run_agent("Write in it “documents”")
        self.run_agent("append to notes.txt “also here”")
        self.assertEqual(first.read_bytes(), b"desktop")
        self.assertEqual((self.home / "Documents" / "notes.txt").read_bytes(), b"documents\nalso here")
        self.run_agent("append to notes.txt on desktop “here”")
        self.assertEqual(first.read_bytes(), b"desktop\nhere")
        self.assertEqual(self.agent.last_file, {"name": "notes.txt", "location": "desktop"})

    def test_encoding_and_windows_line_breaks_survive_append_and_exact_replace(self):
        path = self.desktop / "notes.txt"
        path.write_bytes(b"\xef\xbb\xbf" + "Linie\r\nȘcoală".encode())
        self.run_agent('Adaugă în notes.txt „Ceas”')
        self.run_agent('Înlocuiește în el „Ceas” cu „Ceas nou”')
        self.assertEqual(path.read_bytes(), b"\xef\xbb\xbf" + "Linie\r\nȘcoală\r\nCeas nou".encode())
        self.assertIn("⚠", self.approve.call_args.args[0])

    def test_html_literal_is_safe_and_added_before_body_end(self):
        self.run_agent(CREATE)
        self.run_agent("Напиши в нем «<script>alert(1)</script>»")
        self.run_agent("Добавь в него «Мир & свет»")
        content = (self.desktop / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", content)
        self.assertIn("&lt;script&gt;", content)
        self.assertIn("Мир &amp; свет", content)
        self.assertLess(content.index("Мир"), content.index("</body>"))

    def test_unchanged_when_rejected_stale_or_cancelled(self):
        path = self.desktop / "notes.txt"
        path.write_bytes(b"old")
        request = parse_file_edit("Rewrite notes.txt “new”")
        prepared = file_edits.prepare(request, {}, "en", self.agent)
        self.assertIn("⚠", prepared.question)
        self.assertFalse(file_edits.commit(prepared).ok)
        self.assertFalse(file_edits.commit(prepared, confirmed=True, cancelled=lambda: True).ok)
        self.assertFalse(self.backups.exists())
        path.write_bytes(b"edited elsewhere")
        self.assertFalse(file_edits.commit(prepared, confirmed=True).ok)
        self.assertEqual(path.read_bytes(), b"edited elsewhere")
        self.assertFalse(self.backups.exists())

    def test_cancel_after_staging_prevents_replacement_and_cleans_temporary_file(self):
        path = self.desktop / "notes.txt"
        path.write_bytes(b"old")
        edit = file_edits.prepare(parse_file_edit("write to notes.txt hi"), {}, "en", self.agent)
        cancelled = mock.Mock(side_effect=[False, False, True])
        self.assertEqual(file_edits.commit(edit, confirmed=True, cancelled=cancelled).key, "cancelled")
        self.assertEqual(path.read_bytes(), b"old")
        self.assertEqual(list(self.desktop.iterdir()), [path])

    def test_locked_replace_does_not_claim_success(self):
        path = self.desktop / "notes.txt"
        path.write_bytes(b"old")
        with mock.patch("luxai.chat_attachments.os.replace", side_effect=PermissionError("locked")):
            self.assertIn("Не удалось", self.run_agent("Допиши в notes.txt «привет»"))
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual(path.read_bytes(), b"old")
        self.assertEqual(next(self.backups.iterdir()).read_bytes(), b"old")
        self.assertEqual(list(self.desktop.iterdir()), [path])

    def test_uneditable_files_and_invalid_structured_text_stay_intact(self):
        for name, content in (
            ("mixed.txt", b"a\r\nb\n"), ("data.json", b'{"x":1}'), ("binary.txt", b"ab\x00cd"),
            ("big.txt", b"x" * 24001), ("legacy.txt", "старая".encode("cp1251")),
        ):
            with self.subTest(name=name):
                path = self.desktop / name
                path.write_bytes(content)
                self.run_agent(f'Append to {name} "Școală"')
                self.assertFalse(self.agent.last_execution_success)
                self.assertEqual(path.read_bytes(), content)
        self.approve.assert_not_called()

    def test_local_model_output_is_data_and_truncated_or_missing_drafts_are_not_written(self):
        path = self.desktop / "notes.md"
        path.touch()
        request = "Напиши в notes.md короткий рассказ про кота"
        self.run_agent(request)
        self.assertFalse(self.agent.last_execution_success)
        self.assertFalse(self.backups.exists())
        llm = self.model.return_value = mock.Mock()
        choice = {"finish_reason": "length", "message": {"content": "cut off"}}
        llm.create_chat_completion.return_value = {"choices": [choice]}
        self.run_agent(request)
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual(path.read_bytes(), b"")
        choice.update(finish_reason="stop", message={"content": "Жил-был кот. Он любил спать."})
        self.run_agent(request)
        self.assertTrue(self.agent.last_execution_success)
        self.assertEqual(path.read_text(encoding="utf-8"), choice["message"]["content"])
        self.assertNotIn(self.home.name, str(llm.create_chat_completion.call_args))

    def test_changes_heading_and_colors_offline_without_replacing_the_page(self):
        self.run_agent(CREATE)
        self.run_agent(REQUEST)
        path = self.desktop / "index.html"
        cases = (
            ("Измени заголовок в index.html на «Мой помощник»", "<h1>Мой помощник</h1>"),
            ("Измени в index.html цвет текста на зелёный", "body, p { color: #4ade80 }"),
            ("Change the text color in index.html to #f97316", "body, p { color: #f97316 }"),
            ("Modifică în index.html titlul în „Note & idei”", "<title>Note &amp; idei</title>"),
            ("Change the background in index.html to black", "body { background: #000000 }"),
        )
        for instruction, expected in cases:
            with self.subTest(instruction=instruction):
                reply = self.run_agent(instruction)
                self.assertTrue(self.agent.last_execution_success, reply)
                content = path.read_text(encoding="utf-8")
                self.assertIn(expected, content)
                self.assertIn("голосовой помощник", content)
                self.assertIn("</html>", content)
        self.assertEqual(content.count('id="jarvis-color"'), 1)
        self.model.assert_not_called()

    def test_fragment_or_unedited_model_echo_cannot_replace_a_webpage(self):
        self.run_agent(CREATE)
        self.run_agent(REQUEST)
        path = self.desktop / "index.html"
        original = path.read_bytes()
        llm = self.model.return_value = mock.Mock()
        for result in ("<h1>Incomplete answer</h1>", original.decode(), "<<<\n" + original.decode()):
            llm.create_chat_completion.return_value = {"choices": [{"message": {"content": result}}]}
            self.run_agent("Edit index.html to use a different layout")
            self.assertFalse(self.agent.last_execution_success)
            self.assertEqual(path.read_bytes(), original)

    def test_local_topic_site_escapes_generated_content(self):
        llm = self.model.return_value = mock.Mock()
        answer = "## **Cats & dogs**\nHello <script>test()</script>\nGoodbye!"
        llm.create_chat_completion.return_value = {"choices": [{"message": {"content": answer}}]}
        self.run_agent(CREATE)
        self.run_agent("write in it a website about cats")
        content = (self.desktop / "index.html").read_text(encoding="utf-8")
        self.assertIn("<h1>Cats &amp; dogs</h1>", content)
        self.assertIn("&lt;script&gt;", content)
        self.assertNotIn("<script>", content)


class QueueHost(QObject):
    """Use the real MainWindow dispatcher, worker signals and owner reply path, with no external UI."""
    direct_task_ready = Signal(str, str, str)
    file_edit_ready = Signal(int, str, str, object)
    local_reply_ready = Signal(str, str, int)
    _start_draft_reply = MainWindow._start_draft_reply
    _on_local_reply = MainWindow._on_local_reply
    run_command = MainWindow.run_command
    run_remote_text = MainWindow.run_remote_text
    submit_command = MainWindow.submit_command
    handle_voice = MainWindow.handle_voice
    _dispatch_command = MainWindow._dispatch_command
    _resolved_command = MainWindow._resolved_command
    _finish_command_group = MainWindow._finish_command_group
    _start_native_plan = MainWindow._start_native_plan
    _native_plan_worker = MainWindow._native_plan_worker
    _on_direct_task_ready = MainWindow._on_direct_task_ready
    _start_file_edit = MainWindow._start_file_edit
    _file_edit_worker = MainWindow._file_edit_worker
    _on_file_edit_ready = MainWindow._on_file_edit_ready
    _error_message = MainWindow._error_message
    stop_command_chain = MainWindow.stop_command_chain

    def __init__(self, home):
        super().__init__()
        self.cfg = {"language": "ru", "command_chain_words": "и, затем, и затем, and, then, și, apoi",
                    "tts_enabled": False, "permission_mode": "full"}
        self.agent = LocalAgent(self.cfg)
        self.command_registry = CommandRegistry(path=home / "commands.json")
        self._processing = self._closed = self.dictation_active = False
        self._command_generation = self._attachment_token = 0
        self._command_queue = []
        self._current_route = ""
        self._attachment_active = self._active_text = self.pending_confirmation_dialog = None
        self._remote_text_replies = None
        self.command_wizard = NS(active=False)
        self.mic_status = mock.Mock()
        self.command = mock.Mock()
        self.apply_settings = mock.Mock(return_value=True)
        self.append_message = mock.Mock()
        self.stop_speaking = mock.Mock()
        self._handle_mode_control = mock.Mock(return_value=False)
        self.confirm_action = mock.Mock(return_value=True)
        self.extensions_runtime = mock.Mock()
        self.extensions_runtime.handle_text_request.return_value = None
        self.extensions_runtime.handle_voice_request.return_value = False
        self._run_direct_input = mock.Mock()
        self._start_adaptive_task = mock.Mock()
        self.direct_task_ready.connect(self._on_direct_task_ready)
        self.file_edit_ready.connect(self._on_file_edit_ready)
        self.local_reply_ready.connect(self._on_local_reply)
        self.online_planner = mock.Mock()

    def send(self, text):
        self.command.text.return_value = text
        self.submit_command()


class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.desktop = self.home / "Desktop"
        self.desktop.mkdir()
        self.enterContext(mock.patch.object(file_actions, "user_folder", return_value=self.desktop))
        self.enterContext(mock.patch.object(chat_attachments, "BACKUP_ROOT", self.home / "backups"))
        self.host = QueueHost(self.home)
        self.addCleanup(self.host.deleteLater)

    def wait_for(self, check):
        end = time.monotonic() + 6
        while not check() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.003)
        self.assertTrue(check(), [self.host._active_text, self.host.append_message.call_args])
        self.app.processEvents()

    def finish(self):
        self.wait_for(lambda: not self.host._command_queue and not self.host._processing)
        self.host._run_direct_input.assert_not_called()
        self.host._start_adaptive_task.assert_not_called()
        self.host.extensions_runtime.handle_text_request.assert_not_called()

    def test_chat_then_owner_request_resolves_after_create_even_when_queued(self):
        host = self.host
        with mock.patch("luxai.local_shell.execute_shell_plan") as shell:
            host.send(CREATE)
            self.assertTrue(host.run_remote_text(REQUEST, origin=ORIGIN))
            self.finish()
            host.send(NAMED)
            self.finish()
        shell.assert_not_called()
        self.assertIn("Jarvis", (self.desktop / "index.html").read_text(encoding="utf-8"))
        report = host.extensions_runtime.remote_command_finished
        report.assert_called_once()
        self.assertEqual(report.call_args.args[0], ORIGIN)
        self.assertTrue(report.call_args.kwargs["ok"])
        self.assertIn("index.html", report.call_args.args[1])
        self.assertNotIn("<html", report.call_args.args[1])
        self.assertNotIn("не сканируется", str(host.append_message.call_args_list))

    def test_fresh_session_named_file_from_desktop_without_any_history(self):
        path = self.desktop / "index.html"
        path.write_bytes(file_actions.html_scaffold(path.name).encode())
        self.host.send(NAMED)
        self.finish()
        self.assertIn("голосовой помощник", path.read_text(encoding="utf-8"))
        self.assertEqual(self.host.agent.last_file["name"], path.name)

    def test_remote_origin_exists_before_first_step_and_denial_is_reported(self):
        path = self.desktop / "notes.txt"
        path.write_bytes(b"old")
        seen = []

        def deny(question):
            seen.append((self.host._command_queue[0].get("origin"), question))
            return False

        self.host.confirm_action.side_effect = deny
        self.host.run_remote_text("Rewrite notes.txt “new”", origin=ORIGIN)
        self.finish()
        self.assertEqual(seen[0][0], ORIGIN)
        self.assertIn("⚠", seen[0][1])
        self.assertFalse(self.host.extensions_runtime.remote_command_finished.call_args.kwargs["ok"])
        self.assertEqual(path.read_bytes(), b"old")
        self.assertIsNone(self.host._remote_text_replies)

    def test_long_owner_file_payload_is_not_truncated_or_reinterpreted(self):
        from luxai.extensions_runtime import ExtensionsRuntime
        path = self.desktop / "notes.txt"
        path.touch()
        request = "ABC уж и затем DS " * 90
        runtime = NS(host=self.host, settings=lambda _: {"notify": False}, _bot_send=mock.Mock())
        self.assertTrue(ExtensionsRuntime._ask_jarvis(runtime, 1, f'Write to notes.txt “{request}”'))
        self.finish()
        self.assertEqual(path.read_text(encoding="utf-8"), request)
        runtime._bot_send.assert_not_called()

    def test_first_remote_group_is_tagged_even_for_synchronous_approval(self):
        captured = []
        self.host.confirm_action.side_effect = lambda _: captured.append(self.host._command_queue[0].get("origin"))
        self.host.run_remote_text(CREATE, origin=ORIGIN)
        self.finish()
        self.assertEqual(captured, [ORIGIN])
        self.assertFalse((self.desktop / "index.html").exists())

    def test_literal_content_never_runs_as_alias_chain_or_program_command(self):
        path = self.desktop / "DS.txt"
        path.touch()
        payload = "mic и затем DS и открой Discord и удали файл notes.txt"
        self.host.send(f"Напиши в DS.txt «{payload}»")
        self.finish()
        self.assertEqual(path.read_text(encoding="utf-8"), payload)
        self.assertEqual(self.host._command_generation, 1)

    def test_draft_with_no_destination_is_a_reply_and_does_not_edit_the_previous_file(self):
        file = self.desktop / "index.html"
        file.write_bytes(b"keep")
        self.host.agent.last_file = {"name": "index.html", "location": "desktop"}
        self.host.online_planner.rewrite_text.return_value = "A draft"
        phrases = ("Напиши мне простой код для сайта", "Scrie o poveste despre pisici", "Write a short poem")
        for phrase in phrases:
            self.assertIsNone(parse_action_sequence(phrase))
            self.assertIsNone(voice_dictation_request(phrase, "напиши,scrie,write"))
            self.host.send(phrase)
            self.finish()
            self.assertEqual(self.host.append_message.call_args.args[1], "A draft")
            self.assertEqual(file.read_bytes(), b"keep")
        self.assertEqual(self.host.online_planner.rewrite_text.call_count, len(phrases))
        self.host.confirm_action.assert_not_called()

    def test_voice_respects_wake_and_same_file_path(self):
        path = self.desktop / "index.html"
        path.touch()
        self.host.cfg.update(prefix_enabled=True, wake_prefix="Пятница")
        self.host.handle_voice(NAMED)
        self.assertEqual(path.read_bytes(), b"")
        self.assertFalse(self.host._command_queue)
        self.host.handle_voice("Пятница, " + NAMED)
        self.finish()
        self.assertIn("Jarvis", path.read_text(encoding="utf-8"))

    def test_missing_last_reference_never_becomes_keyboard_input_or_success(self):
        self.host.run_remote_text(REQUEST, origin=ORIGIN)
        self.finish()
        report = self.host.extensions_runtime.remote_command_finished
        self.assertFalse(report.call_args.kwargs["ok"])
        self.assertIn("имя файла", report.call_args.args[1])
        self.host.confirm_action.assert_not_called()
        self.assertEqual(list(self.desktop.iterdir()), [])

    def test_user_saved_and_disabled_exact_phrases_still_win(self):
        self.host.command_registry.save_command({"title": "Custom", "phrases": [NAMED],
                                                 "action": "open_app", "target": "chrome"})
        self.host._execute_registered = mock.Mock(side_effect=lambda text, saved: self.host._resolved_command(text, "OK"))
        self.host.send(NAMED)
        self.finish()
        self.host._execute_registered.assert_called_once()
        with mock.patch.object(self.host.command_registry, "disabled_match", return_value=True):
            self.host.send(NAMED)
            self.finish()
        self.host._execute_registered.assert_called_once()
        self.assertIn("отключена", self.host.append_message.call_args.args[1])
        self.host.confirm_action.assert_not_called()

    def test_cancelled_generation_never_writes_after_a_new_request(self):
        path = self.desktop / "notes.txt"
        path.touch()
        started, release, done = threading.Event(), threading.Event(), threading.Event()
        actual = file_edits.prepare

        def delay(*args):
            result = actual(*args)
            started.set()
            release.wait(5)
            done.set()
            return result

        with mock.patch.object(file_edits, "prepare", side_effect=delay):
            self.host.send('Write to notes.txt "obsolete"')
            self.wait_for(started.is_set)
            self.host.run_command("cancel task")
            release.set()
            self.wait_for(done.is_set)
        self.host.send('Write to notes.txt "current"')
        self.finish()
        self.assertEqual(path.read_bytes(), b"current")
        self.host.confirm_action.assert_called_once()


if __name__ == "__main__":
    unittest.main()
