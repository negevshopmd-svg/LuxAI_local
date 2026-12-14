"""Offline end-to-end regression for a web page about a user-provided topic."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from luxai import chat_attachments, file_actions, file_edits
from luxai.agent import LocalAgent
from luxai.file_requests import parse_file_edit
from luxai.gguf_backend import GGUFWorkerError
from tests.test_file_edits_046l import QueueHost, ORIGIN

CREATE = "Создай HTML файл на рабочем столе"
VIBE = "Напиши в нем простой код для обычного сайта про вайбкодинг"
SPACE = VIBE.replace("вайбкодинг", "космос")
PARAGRAPH = ("Вайбкодинг начинается с описания задачи для ИИ. Например, попросите его нарисовать "
             "циферблат с часовой и минутной стрелками. Затем проверьте, показывают ли часы правильное время.")


def response(text, reason="stop"):
    return {"choices": [{"finish_reason": reason, "message": {"content": text}}]}


class WebsiteTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desktop = self.home / "Desktop"
        self.desktop.mkdir()
        self.page = self.desktop / "index.html"
        self.backups = self.home / "copies"
        self.enterContext(mock.patch.object(file_actions, "user_folder", return_value=self.desktop))
        self.enterContext(mock.patch.object(chat_attachments, "BACKUP_ROOT", self.backups))
        self.agent = LocalAgent({"language": "ru"})
        self.approve = mock.Mock(return_value=True)
        self.model = mock.Mock()
        self.agent._load_llm = mock.Mock(return_value=self.model)
        self.generate = self.model.create_chat_completion

    def send(self, text):
        return self.agent.handle_fast(text, self.approve)

    def html(self):
        return self.page.read_text(encoding="utf-8")

    def test_screenshot_single_complete_line_is_kept_in_full(self):
        self.send(CREATE)
        blank = self.page.read_bytes()
        self.generate.return_value = response(PARAGRAPH)
        answer = self.send(VIBE)
        self.assertTrue(self.agent.last_execution_success, answer)
        self.assertIn("Проверено", answer)
        self.assertIn("<h1>Вайбкодинг</h1>", self.html())
        self.assertIn("<title>Вайбкодинг</title>", self.html())
        self.assertIn(PARAGRAPH, self.html().replace("</p>\n  <p>", " "))
        self.assertTrue(self.html().rstrip().endswith("</html>"))
        self.assertEqual(next(self.backups.iterdir()).read_bytes(), blank)
        self.generate.assert_called_once()
        messages = str(self.generate.call_args.kwargs["messages"])
        self.assertNotIn("обычного сайта", messages)
        self.assertNotIn("index.html", messages)

    def test_other_topics_and_languages_keep_all_complete_sentences(self):
        for language, phrase, title, body in (
            ("ru", SPACE, "Космос", "Звёзды и галактики находятся в космосе. Ближайшая к Земле звезда — Солнце."),
            ("ro", "Scrie în el un site despre pisici", "Pisici", "Pisicile folosesc mustățile când explorează spații înguste."),
            ("en", "Write a simple website about Mars in it", "Mars", "Mars is home to the volcano Olympus Mons.")):
            with self.subTest(language=language):
                self.agent.update_config({"language": language})
                self.generate.return_value = response(body)
                self.send(CREATE)
                answer = self.send(phrase)
                self.assertTrue(self.agent.last_execution_success, answer)
                page = (self.desktop / self.agent.last_file["name"]).read_text(encoding="utf-8")
                self.assertIn(f'lang="{language}"', page)
                self.assertIn(f"<title>{title}</title>", page)
                self.assertIn(body, page)

    def test_no_heading_in_two_paragraphs_does_not_swallow_first_paragraph(self):
        self.send(CREATE)
        self.generate.return_value = response("Космос окружает Землю.\n\nВ нём есть планеты и звёзды.")
        self.send(SPACE)
        self.assertIn("<h1>Космос</h1>", self.html())
        self.assertIn("<p>Космос окружает Землю.</p>", self.html())

    def test_real_heading_and_structured_copy_are_recognized(self):
        self.send(CREATE)
        self.generate.return_value = response("## **Далёкие миры**\nАбзац 1: Наш дом называется Земля.")
        self.send(SPACE)
        self.assertIn("<h1>Далёкие миры</h1>", self.html())
        self.assertIn("<p>Наш дом называется Земля.</p>", self.html())

    def test_title_only_or_aborted_generation_retries_with_a_different_prompt_once(self):
        for fragment in (response("Космос"), response("Космос\nОБРЫВ", "length"),
                         response("<think>ОБРЫВ"), response(""), {"choices": []}):
            with self.subTest(fragment=fragment):
                self.generate.reset_mock()
                self.generate.side_effect = [fragment, response("Планеты вращаются вокруг звёзд.")]
                self.send(CREATE)
                answer = self.send(SPACE)
                self.assertTrue(self.agent.last_execution_success, answer)
                page = (self.desktop / self.agent.last_file["name"]).read_text(encoding="utf-8")
                self.assertNotIn("ОБРЫВ", page)
                self.assertIn("Планеты вращаются", page)
                self.assertEqual(self.generate.call_count, 2)
                first, second = self.generate.call_args_list
                self.assertNotEqual(first.kwargs["messages"], second.kwargs["messages"])

    def test_html_reply_keeps_visible_copy_without_loading_scripts_or_css(self):
        self.send(CREATE)
        self.generate.return_value = response(
            '<html><head><title>Мир &amp; космос</title><style>unsafe</style></head>'
            '<body><h1 onclick="bad()">Мир &amp; космос</h1><p>Земля вращается вокруг Солнца.</p>'
            '<script>unsafe()</script><img src="https://invalid.example" onerror="bad()"></body></html>')
        self.send(SPACE)
        self.assertIn("<h1>Мир &amp; космос</h1>", self.html())
        self.assertIn("вокруг Солнца", self.html())
        for marker in ("unsafe", "bad()", "invalid.example", "<script", "onclick"):
            self.assertNotIn(marker, self.html())

    def test_untrusted_title_and_body_are_text_only(self):
        self.send(CREATE)
        self.generate.return_value = response("Новое созвездие включает звёзды <img onerror=bad()> & планеты.")
        self.send("Напиши в нём простой сайт про <svg onload=bad()>")
        self.assertIn("&lt;svg onload=bad()&gt;", self.html())
        self.assertIn("&lt;img onerror=bad()&gt; &amp;", self.html())
        self.assertNotIn("<svg", self.html())

    def test_specific_example_without_model_or_worker(self):
        for failure in (None, GGUFWorkerError("busy", code="busy"), RuntimeError("worker failed")):
            with self.subTest(failure=failure):
                self.agent._load_llm.return_value = None if failure is None else self.model
                self.generate.side_effect = failure
                self.send(CREATE)
                answer = self.send(VIBE)
                self.assertTrue(self.agent.last_execution_success, answer)
                page = (self.desktop / self.agent.last_file["name"]).read_text(encoding="utf-8")
                for text in ("Вайбкодинг", "ИИ", "таймер", "Проверка", "25:00"):
                    self.assertIn(text, page)

    def test_misinterpreted_subject_uses_the_local_worked_example(self):
        self.send(CREATE)
        self.generate.return_value = response("Вайбкодинг — это метод обучения через увлекательные проекты.")
        self.send(VIBE.replace("вайбкодинг", "вайб-кодинг"))
        self.assertNotIn("через увлекательные", self.html())
        self.assertIn("ИИ предлагает код", self.html())

    def test_a_stopped_generation_does_not_launch_a_second_worker(self):
        self.send(CREATE)
        before = self.page.read_bytes()
        self.generate.return_value = response("Космос")
        result = file_edits.prepare(parse_file_edit(SPACE), self.agent.last_file, "ru", self.agent,
                                    lambda: self.generate.called)
        self.assertEqual(result.key, "cancelled")
        self.generate.assert_called_once()
        self.assertEqual(self.page.read_bytes(), before)

    def test_engine_failures_keep_the_file_and_explain_the_problem(self):
        self.send(CREATE)
        before = self.page.read_bytes()
        for code, expected in (("busy", "занята"), ("", "запустить")):
            self.generate.reset_mock()
            self.generate.side_effect = GGUFWorkerError("private worker details", code=code)
            reply = self.send(SPACE)
            self.assertIn(expected, reply)
            self.assertNotIn("private", reply)
            self.assertFalse(self.agent.last_execution_success)
            self.generate.assert_called_once()
            self.assertEqual(self.page.read_bytes(), before)

    def test_no_partial_draft_or_generic_template_over_existing_work(self):
        before = b"<html><body>Keep this</body></html>"
        self.page.write_bytes(before)
        self.generate.return_value = response("Космос\nНедописанный текст", "length")
        answer = self.send(SPACE.replace("в нем", "в index.html"))
        self.assertIn("не изменён", answer)
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual(self.page.read_bytes(), before)
        self.approve.assert_not_called()

    def test_starter_on_a_blank_page_is_explicit_and_can_be_filled_later(self):
        self.send(CREATE)
        self.generate.return_value = response("Космос")
        answer = self.send(SPACE)
        self.assertIn("шаблон", answer)
        self.assertIn("шаблон", self.approve.call_args.args[0])
        self.assertFalse(self.agent.last_execution_success)
        self.assertIn("<h1>Космос</h1>", self.html())
        self.generate.return_value = response("В космосе есть множество звёзд.")
        self.send(SPACE)
        self.assertTrue(self.agent.last_execution_success)
        self.assertIn("множество звёзд", self.html())

    def test_actual_title_only_without_punctuation_cannot_pass_as_an_article(self):
        self.send(CREATE)
        self.generate.side_effect = [response("Космос и его тайны"), response("Планеты вращаются вокруг звёзд.")]
        self.send(SPACE)
        self.assertEqual(self.generate.call_count, 2)
        self.assertIn("Планеты вращаются", self.html())

    def test_ordinary_append_stays_in_the_generated_main_and_keeps_the_page(self):
        self.send(CREATE)
        self.generate.return_value = response("Космос окружает нашу планету.")
        self.send(SPACE)
        self.send("Добавь в него «Продолжение»")
        self.assertIn("Космос окружает нашу планету.", self.html())
        self.assertLess(self.html().index("Продолжение"), self.html().index("</main>"))
        self.generate.assert_called_once()

    def test_one_request_can_create_a_web_page_above_the_plain_file_limit(self):
        self.generate.return_value = response("Космос хранит много загадок. " * 120)
        reply = self.send(CREATE + " и напиши простой сайт про космос")
        self.assertTrue(self.agent.last_execution_success, reply)
        self.assertGreater(len(self.html()), 4096)
        self.assertEqual(len(list(self.desktop.iterdir())), 1)
        self.assertIn("<h1>Космос</h1>", self.html())
        with self.assertRaises(ValueError):
            file_actions.create_user_item("create_file", "x.txt", content="x" * 4097)
        with self.assertRaises(ValueError):
            file_actions.create_user_item("create_file", "x.html", content="x" * 24001)

    def test_cannot_change_wrong_file_type_with_implicit_reference(self):
        self.send("Создай файл notes.txt")
        self.send("Напиши туда простой сайт о музыке")
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual((self.desktop / "notes.txt").read_bytes(), b"")
        cmd = parse_file_edit("Создай текстовый файл и напиши в этот HTML файл сайт про лето")
        self.assertEqual(cmd.problem, "target")
        self.assertIsNone(parse_file_edit("Напиши там привет"))
        self.generate.assert_not_called()

    def test_cancelling_a_retry_never_writes_a_draft(self):
        self.send(CREATE)
        before = self.page.read_bytes()
        self.approve.return_value = False
        self.generate.side_effect = [response("Космос"), response("Космос окружает нашу планету.")]
        self.send(SPACE)
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual(self.page.read_bytes(), before)
        self.assertFalse(self.backups.exists())

    def test_single_line_from_telegram_and_chat_reaches_the_right_duplicate(self):
        app = QApplication.instance() or QApplication([])
        host = QueueHost(self.home)
        self.addCleanup(host.deleteLater)
        host.agent._load_llm = self.agent._load_llm
        self.generate.return_value = response(PARAGRAPH)
        self.page.write_bytes(b"keep")
        host.send(CREATE)
        self.assertTrue(host.run_remote_text(VIBE, origin=ORIGIN))
        until = time.monotonic() + 7
        while (host._command_queue or host._processing) and time.monotonic() < until:
            app.processEvents()
            time.sleep(.004)
        self.assertFalse(host._command_queue)
        host._run_direct_input.assert_not_called()
        host.online_planner.rewrite_text.assert_not_called()
        self.assertEqual(self.page.read_bytes(), b"keep")
        self.assertIn("Вайбкодинг", (self.desktop / "index (2).html").read_text(encoding="utf-8"))
        report = host.extensions_runtime.remote_command_finished
        report.assert_called_once()
        self.assertTrue(report.call_args.kwargs["ok"])
        self.assertIn("index (2).html", report.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
