"""End-to-end regression for the 3000-line planet presentation and bounded HTML edits."""
from __future__ import annotations

from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from luxai import chat_attachments as attachments, file_actions, file_edits, planet_guide, web_decks
from luxai.agent import LocalAgent
from luxai.file_requests import parse_file_edit
from luxai.gguf_backend import GGUFWorkerError
from tests.test_file_edits_046l import QueueHost


REQUEST = ("измени index.html чтобы в нем было про все планеты, сделай по больше слайдов, "
           "и еще продолжай делать пока в файле не будет 3000 строк кода")
SOLAR = "Измени index.html сделай 24 слайда про все планеты и 3000 строк кода"
EXAMPLE = "<!doctype html>\n<html><head><title>Тема</title></head><body><p>Старый текст.</p></body></html>\n"


def completion(body, finish="stop"):
    return {"choices": [{"message": {"content": body}, "finish_reason": finish}]}


class DeckTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desktop = self.home / "Desktop"
        self.desktop.mkdir()
        self.page = self.desktop / "index.html"
        self.page.write_bytes(EXAMPLE.encode("utf-8"))
        self.backups = self.home / "backups"
        self.enterContext(mock.patch.object(file_actions, "user_folder", return_value=self.desktop))
        self.enterContext(mock.patch.object(attachments, "BACKUP_ROOT", self.backups))
        self.agent = LocalAgent({"language": "ru"})
        self.model = mock.Mock()
        self.agent._load_llm = mock.Mock(return_value=self.model)
        self.generate = self.model.create_chat_completion
        self.allow = mock.Mock(return_value=True)

    def send(self, command):
        return self.agent.handle_fast(command, self.allow)

    def html(self):
        return self.page.read_text(encoding="utf-8")

    def verify_deck(self, lang="ru", amount=24, goal=3000):
        data = self.html()
        self.assertTrue(data.startswith("<!doctype html>"))
        self.assertTrue(data.endswith("</html>\n"))
        self.assertEqual(data.count('<section class="slide" '), amount)
        self.assertEqual(data.count('<button type="button" class="chapter" '), 8)
        self.assertEqual(data.count('<g id="art-'), 8)
        self.assertEqual(len(data.splitlines()), goal)
        self.assertEqual(sum(1 for line in data.splitlines() if line.strip()), goal)
        self.assertIn(f'<html lang="{lang}">', data)
        self.assertNotIn("<!--", data)
        self.assertNotIn("<script src", data)
        self.assertNotIn("fetch(", data)
        for name, *_ in planet_guide.GUIDE[lang]:
            self.assertIn(">" + name + "</h2>", data)

    def test_screenshot_through_qt_and_no_inference_or_global_input(self):
        app = QApplication.instance() or QApplication([])
        host = QueueHost(self.home)
        self.addCleanup(host.deleteLater)
        host.agent._load_llm = self.agent._load_llm
        host.send(REQUEST)
        until = time.monotonic() + 10
        while (host._command_queue or host._processing) and time.monotonic() < until:
            app.processEvents()
            time.sleep(.004)
        self.assertFalse(host._command_queue)
        self.assertTrue(host.agent.last_execution_success)
        host._run_direct_input.assert_not_called()
        host._start_adaptive_task.assert_not_called()
        host.agent._load_llm.assert_not_called()
        self.verify_deck()
        self.assertEqual(next(self.backups.iterdir()).read_bytes(), EXAMPLE.encode())
        self.assertIn("3000", host.append_message.call_args.args[1])
        self.assertIn("24", host.append_message.call_args.args[1])

    def test_repeated_request_is_idempotent(self):
        self.send(REQUEST)
        wanted = self.page.read_bytes()
        self.send(REQUEST)
        self.assertEqual(self.page.read_bytes(), wanted)
        self.assertEqual(len(list(self.backups.iterdir())), 1)
        self.allow.assert_called_once()
        self.assertTrue(self.agent.last_execution_success)

    def test_exact_line_and_slide_counts_are_parameters_in_all_languages(self):
        for language, phrase, amount, lines in (
            ("ru", "Напиши в index.html презентацию про все планеты на 16 слайдов и 2 500 строк кода", 16, 2500),
            ("ro", "Scrie în index.html o prezentare despre toate planetele cu mai multe slide-uri și 3000 de rânduri de cod", 24, 3000),
            ("en", "Change index.html to show all the planets with 32 slides and 3,500 lines of code", 32, 3500),
        ):
            with self.subTest(language=language):
                self.agent.update_config({"language": language})
                answer = self.send(phrase)
                self.assertTrue(self.agent.last_execution_success, answer)
                self.verify_deck(language, amount, lines)

    def test_combined_creation_preserves_existing_file(self):
        answer = self.send("Создай HTML файл на рабочем столе и напиши в нем про все планеты, сделай больше слайдов и 3000 строк кода")
        self.assertTrue(self.agent.last_execution_success, answer)
        self.assertEqual(self.html(), EXAMPLE)
        copy = self.desktop / "index (2).html"
        self.assertEqual(len(copy.read_bytes().splitlines()), 3000)
        self.assertEqual(self.agent.last_file["name"], copy.name)

    def test_chat_and_non_html_size_limits_are_unchanged(self):
        self.send(SOLAR)
        chat = attachments.load_attachment(self.page)
        self.assertTrue(chat.truncated)
        self.assertFalse(chat.editable)
        self.assertEqual(len(chat.text), 24000)
        local = attachments.load_attachment(self.page, local_page=True)
        self.assertFalse(local.truncated)
        self.assertTrue(local.editable)
        note = self.desktop / "notes.txt"
        note.write_bytes(b"a" * 24001)
        self.assertTrue(attachments.load_attachment(note, local_page=True).truncated)
        with self.assertRaises(attachments.AttachmentError):
            attachments.propose_text_edit([local], local.id, local.text)
        with self.assertRaises(attachments.AttachmentError):
            attachments.propose_text_edit([local], local.id, "a"*1_000_001, local_page=True)

    def test_large_page_reopens_and_only_one_heading_changes_with_windows_encoding(self):
        self.page.write_bytes(b"\xef\xbb\xbf" + EXAMPLE.replace("\n", "\r\n").encode())
        self.send(REQUEST)
        before = self.page.read_bytes()
        self.assertEqual(before.count(b"\r\n"), 3000)
        self.assertTrue(before.startswith(b"\xef\xbb\xbf"))
        reply = self.send("Измени в нём заголовок слайда 1 на «Новое & <слово>»")
        self.assertTrue(self.agent.last_execution_success, reply)
        self.assertEqual(self.page.read_bytes(), before.replace(">Меркурий</h2>".encode(),
                         ">Новое &amp; &lt;слово&gt;</h2>".encode(), 1))
        self.send("Измени заголовок в index.html на «Моя галактика»")
        self.assertIn("<h1>Моя галактика</h1>", self.html())
        self.send("Добавь в index.html ещё 8 слайдов")
        self.assertEqual(self.html().count('<section class="slide" '), 32)
        self.assertIn("<h1>Моя галактика</h1>", self.html())
        self.assertIn(">Новое &amp; &lt;слово&gt;</h2>", self.html())

    def test_repeating_subject_appends_after_existing_slides_in_all_languages(self):
        for request in ("Adaugă în index.html 8 slide-uri despre planete",
                        "Добавь в index.html 8 слайдов про планеты", "Add to index.html 8 slides about planets"):
            with self.subTest(request=request):
                self.page.write_text(EXAMPLE, encoding="utf-8")
                self.send("Измени index.html сделай 16 слайдов про все планеты")
                reply = self.send("Измени в нём заголовок слайда 1 на «Тест»")
                self.assertTrue(self.agent.last_execution_success, reply)
                before = self.html()
                self.assertIn(">Тест</h2>", before)
                headings = re.findall(r'<h2 [^>]*>.*?</h2>', before)
                self.assertEqual(len(headings), 16)
                for total in (24, 32):
                    answer = self.send(request)
                    self.assertTrue(self.agent.last_execution_success, answer)
                    page = self.html()
                    self.assertEqual(re.findall(r'<h2 [^>]*>.*?</h2>', page)[:16], headings)
                    slides = re.findall(r'<section class="slide".*?</section>', page, re.S)
                    self.assertEqual(len(slides), total)
                    for i, slide in enumerate(slides):
                        self.assertIn(f'data-go="{i}" aria-current="step"', slide)
                        self.assertTrue(all(int(t) < total for t in re.findall(r'data-go="(\d+)"', slide)))
                full = self.page.read_bytes()
                self.send(request)
                self.assertFalse(self.agent.last_execution_success)
                self.assertEqual(self.page.read_bytes(), full)
        self.generate.assert_not_called()

    def test_append_with_explicit_topic_keeps_text_slides_and_custom_styles(self):
        rows = [f"Section {i} | Original information in section number {i}." for i in range(6)]
        self.generate.side_effect = [completion("\n".join(rows[:4])), completion("\n".join(rows[4:]))]
        self.send("Измени index.html сделай 4 слайда про живопись")
        before = self.html().replace("</style>", "body{color:tomato}</style>")
        self.page.write_text(before, encoding="utf-8")
        answer = self.send("Добавь в index.html 2 слайда про живопись")
        self.assertTrue(self.agent.last_execution_success, answer)
        page = self.html()
        self.assertIn("body{color:tomato}", page)
        self.assertEqual(page.count('<section class="slide" '), 6)
        self.assertEqual(page.count('class="chapter" '), 6)
        self.assertEqual(page.count('<g id="art-'), 6)
        for slide in re.findall(r'<section class="slide".*?</section>', before, re.S):
            self.assertIn(slide, page)

    def test_approval_denied_or_file_changed_while_pending(self):
        self.allow.return_value = False
        self.send(REQUEST)
        self.assertFalse(self.agent.last_execution_success)
        self.assertEqual(self.html(), EXAMPLE)
        self.assertFalse(self.backups.exists())
        plan = file_edits.prepare(parse_file_edit(REQUEST), {}, "ru", self.agent)
        self.assertTrue(plan.question.startswith("⚠"))
        self.page.write_bytes(b"external changes")
        result = file_edits.commit(plan, confirmed=True)
        self.assertFalse(result.ok)
        self.assertEqual(self.page.read_bytes(), b"external changes")

    def test_invalid_targets_do_not_replace_existing_page(self):
        for request in [SOLAR.replace("3000", "1000000"), SOLAR.replace("24 ", "3 "),
                        SOLAR.replace("3000", "10"), SOLAR.replace("24 ", "700 ")]:
            reply = self.send(request)
            self.assertFalse(self.agent.last_execution_success, reply)
            self.assertEqual(self.html(), EXAMPLE)
        self.allow.assert_not_called()

    def test_literal_slides_are_not_commands(self):
        self.send('Напиши в index.html «Презентация про все планеты на 3000 строк кода»')
        self.assertIn("Презентация про все планеты", self.html())
        self.assertNotIn('id="deck"', self.html())
        self.agent._load_llm.assert_not_called()

    def test_different_topic_batches_visible_text_only(self):
        lines = [f"Тема {i} | Информация о разделе {i} <img src=x> & текст." for i in range(6)]
        self.generate.side_effect = [completion("\n".join(lines[:4])), completion("\n".join(lines[4:]))]
        answer = self.send("Измени index.html сделай 6 слайдов про живопись и 3000 строк кода")
        self.assertTrue(self.agent.last_execution_success, answer)
        data = self.html()
        self.assertIn('data-kind="text"', data)
        self.assertEqual(len(data.splitlines()), 3000)
        self.assertEqual(data.count('<section class="slide" '), 6)
        self.assertEqual(self.generate.call_count, 2)
        self.assertNotIn("<img src=x>", data)
        self.assertIn("&lt;img src=x&gt;", data)
        self.assertNotIn("Старый текст", str(self.generate.call_args_list))
        self.assertNotIn("index.html", str(self.generate.call_args_list))

    def test_unstructured_model_replies_become_individual_slides(self):
        self.generate.side_effect = [completion("1. Растения\n2. Деревья"),
                                     completion("Листья помогают растениям использовать свет."),
                                     completion("Деревья образуют леса и дают тень.")]
        self.assertIn("Проверено", self.send("Измени index.html сделай 2 слайда про лес"))
        self.assertIn("Листья помогают", self.html())
        self.assertIn("Деревья образуют", self.html())

    def test_partial_failure_or_cancellation_does_not_leave_half_a_deck(self):
        part = completion("Начало | Это достаточно длинный текст для первого слайда.")
        self.generate.side_effect = [part, GGUFWorkerError("private", code="timeout")]
        answer = self.send("Измени index.html сделай 8 слайдов про океаны")
        self.assertIn("Время ожидания", answer)
        self.assertNotIn("private", answer)
        self.assertEqual(self.html(), EXAMPLE)
        self.generate.reset_mock()
        self.generate.side_effect = [part]
        request = parse_file_edit("Измени index.html сделай 8 слайдов про океаны")
        result = file_edits.prepare(request, {}, "ru", self.agent, lambda: self.generate.called)
        self.assertEqual(result.key, "cancelled")
        self.generate.assert_called_once()
        self.assertEqual(self.html(), EXAMPLE)
        self.allow.assert_not_called()

    def test_deck_from_existing_article_keeps_its_text(self):
        body = ("<html><head><title>Мой текст</title></head><body><h1>Начало</h1><p>Первый пример.</p>"
                "<h2>Конец</h2><p>Второй пример.</p></body></html>")
        self.page.write_bytes(body.encode())
        self.send("Измени index.html сделай 2 слайда")
        self.assertTrue(self.agent.last_execution_success)
        self.assertIn("Первый пример.", self.html())
        self.assertIn("Второй пример.", self.html())
        self.agent._load_llm.assert_not_called()


if __name__ == "__main__":
    unittest.main()
