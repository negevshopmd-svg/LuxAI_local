"""Regressions for the six audit items and shared settings popups."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

import numpy as np
from openpyxl import Workbook, load_workbook
from pptx import Presentation
from PySide6.QtCore import Qt, QPointF, QPoint
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from luxai import attachment_chat, attachment_documents, chat_attachments, command_registry
from luxai import file_content, file_context, file_edits, office_files
from luxai.agent import LocalAgent
from luxai.file_requests import FileRequest
from luxai.live_captions import CaptionBar, CaptionEngine, SAMPLE_RATE
from luxai.offline_translate import source_language
from luxai.ui_i18n import tr
from tests.test_attachment_documents import docx, paragraph


class AuditTests(unittest.TestCase):
    def test_short_language_samples(self):
        for phrase, language in (("La revedere!", "ro"), ("Merci beaucoup", "fr"),
                                 ("Здравейте", "bg"), ("N-am inteles", "ro"),
                                 ("N-am înțeles!", "ro"), ("Merci beaucoup !", "fr")):
            with self.subTest(phrase=phrase):
                self.assertEqual(source_language(phrase), language)

    def test_caption_engine_absorbs_a_spike_then_reports_overflow_once(self):
        notices = []
        engine = CaptionEngine(None, None, Mock(), Mock(), on_gap=notices.append)
        engine._transcribe = Mock(return_value="")
        engine.feed(np.full(SAMPLE_RATE * 12, 0.07, dtype=np.float32))
        self.assertAlmostEqual(engine.segmenter.seconds, 12.0)
        self.assertFalse(engine.segmenter.dropped_seconds)
        engine.feed(np.full(SAMPLE_RATE * 4, 0.07, dtype=np.float32))
        engine.step(None)
        engine.step(None)
        self.assertEqual(len(notices), 1)
        self.assertAlmostEqual(notices[0], 3.0, places=1)

    def test_same_command_checked_once_per_revision(self):
        with TemporaryDirectory() as temp:
            registry = command_registry.CommandRegistry(Path(temp) / "commands.json")
            phrase = "открой хром"
            with patch.object(command_registry, "checked_command", wraps=command_registry.checked_command) as check:
                result = registry.match(phrase)
                count = check.call_count
                self.assertGreater(count, 0)
                registry.chain_blocked(phrase)
                registry.match_chain(phrase)
                registry.disabled_match(phrase)
                entry = registry.match(phrase)
                self.assertEqual(check.call_count, count)
            self.assertIsNotNone(result)
            identifier = entry["id"]
            entry["enabled"] = False
            self.assertTrue(registry.match(phrase)["enabled"])
            registry.set_enabled(identifier, False)
            self.assertIsNone(registry.match(phrase))
            self.assertIsNotNone(registry.disabled_match(phrase))
            registry.set_enabled(identifier, True)
            self.assertEqual(registry.match(phrase)["id"], identifier)

    def test_runtime_messages(self):
        for msg in ("Файлы и копии", "Команда распознана — выполняю…", "Анализ окна Discord отменён.",
                    "Готово:", "сохранённая команда", "Диктовка: текст не введён: {0}"):
            self.assertEqual(tr(msg, "ru"), msg)
            for language in ("ro", "en"):
                self.assertNotRegex(tr(msg, language), r"[А-Яа-яёЁ]")
                self.assertEqual(msg.count("{0}"), tr(msg, language).count("{0}"))


class LocalFiles(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "Project" / "draft.md"
        self.path.parent.mkdir()
        self.path.write_text("First draft", encoding="utf-8")
        self.memory = self.root / "state.json"
        self.enterContext(patch.object(chat_attachments, "BACKUP_ROOT", self.root / "backup"))

    def test_explicit_file_permission_persists_until_changed_or_forgotten(self):
        agent = LocalAgent({})
        agent.use_file_memory(self.memory)
        agent.last_file = file_context.selected_file(self.path)
        self.assertNotIn("First draft", self.memory.read_text(encoding="utf-8"))
        restarted = LocalAgent({})
        restarted.use_file_memory(self.memory)
        self.assertEqual(agent.last_file, restarted.last_file)
        request = FileRequest("append", "@last", '"Next line"')
        edit = file_edits.prepare(request, restarted.last_file, "en", restarted)
        self.assertIsInstance(edit, file_edits.PreparedEdit)
        self.assertEqual(self.path, edit.proposal.attachment.path)
        self.assertFalse(file_edits.commit(edit).ok)
        self.assertTrue(file_edits.commit(edit, confirmed=True).ok)
        self.assertIn("Next line", self.path.read_text(encoding="utf-8"))
        self.assertIsNone(file_context.load_context(self.memory))
        restarted.last_file = agent.last_file
        self.assertEqual(file_context.load_context(self.memory), agent.last_file)
        restarted.last_file = None
        self.assertFalse(self.memory.exists())
        _, name, backup = file_context.backups()[0]
        self.assertEqual(name, self.path.name)
        with self.assertRaises(ValueError):
            file_context.restore_copy(backup, self.path)
        with self.assertRaises(ValueError):
            file_context.restore_copy(backup, self.root / "out.cmd")
        restored = file_context.restore_copy(backup, self.root / "review.md")
        self.assertEqual(restored.path.read_bytes(), b"First draft")

    def test_no_permission_for_neighbors_or_arbitrary_absolute_targets(self):
        last = file_context.selected_file(self.path)
        request = FileRequest("append", "other.md", '"Added"', location=str(self.path.parent))
        self.assertEqual(file_edits.prepare(request, last, "en", None).key, "unsafe")
        self.assertEqual(file_edits._destination(FileRequest("append", "other.md", "x"), last),
                         ("other.md", "desktop"))
        with self.assertRaises(ValueError):
            file_context.selected_file(self.path.with_name("secrets.json"))

    def test_general_large_html_edits_keep_surrounding_bytes_and_fail_atomically(self):
        original = "<html><body>" + "<p>Repeated</p>" * 1200 + "<h3>Orion</h3></body></html>"

        def revise(*changes):
            data = json.dumps({"changes": [{"old": a, "new": b} for a, b in changes]})
            with patch.object(file_content, "_generate", return_value=data) as gen:
                result = file_content._revise(None, "Describe Orion", "en", original, True)
                self.assertLessEqual(len(gen.call_args.kwargs["original"].encode()), 6000)
                self.assertTrue(gen.call_args.kwargs["patch"])
                return result

        self.assertEqual(revise(("Orion", "Orion Nebula")), original.replace("Orion", "Orion Nebula"))
        for other in (("Repeated", "x"), ("Orion", "z"), ("</body>", ""),
                      ("</html>", "<script>1</script></html>"), ("unknown", "z"),
                      ("<h3>", '<h3 onclick="alert(1)">')):
            with self.assertRaises(file_content.FileProblem):
                revise(("Orion", "Nebula"), other)


class OfficeTests(unittest.TestCase):
    def test_complex_word_paragraph_is_kept_beside_editable_text(self):
        link = '<w:p><w:hyperlink w:anchor="ref"><w:r><w:t>Link</w:t></w:r></w:hyperlink></w:p>'
        original = docx(link + paragraph("Old"))
        edited = attachment_documents.rewrite_docx(original, "Link\nNew")
        self.assertEqual(attachment_documents.extract_docx(edited)[0], "Link\nNew")
        with self.assertRaises(ValueError):
            attachment_documents.rewrite_docx(original, "Changed\nNew")

    def test_scoped_workbook_edit_is_enforced_on_model_output(self):
        with TemporaryDirectory() as temp:
            book = Workbook()
            sheet = book.active
            sheet.title = "Data"
            sheet["B1100"] = 70
            sheet["C1100"] = "untouched"
            path = Path(temp) / "stats.xlsx"
            book.save(path)
            book.close()
            item = chat_attachments.load_attachment(path)
            self.assertTrue(item.truncated)
            _, allowed, _ = attachment_chat.attachment_messages(
                "Change B1100", [item], {}, "local", local=True, allow_edits=True)
            self.assertEqual(allowed.cells[item.id], {("Data", 1100, 2)})

            def decode(cell):
                operation = {"sheet": "Data", "cell": cell, "value": 90}
                reply = {"reply": "Review", "edits": [{"attachment_id": item.id, "operations": [operation]}]}
                return attachment_chat._decode_reply(json.dumps(reply), [item], allowed, "local")

            with self.assertRaises(ValueError):
                decode("C1100")
            proposal = decode("B1100").edits[0]
            copy = load_workbook(BytesIO(proposal.new_content))
            self.assertEqual(copy.active["B1100"].value, 90)
            self.assertEqual(copy.active["C1100"].value, "untouched")
            copy.close()
            self.assertIsNone(office_files.requested_cells(item.content, "A1:B1000"))

    def test_local_formulas_and_slide_tables(self):
        formula = '=COUNTIFS(Data!A1:A5,">0",Data!B1:B5,"yes")'
        self.assertEqual(office_files._formula(formula, ["Data"]), formula)
        with self.assertRaises(ValueError):
            office_files._formula(formula, ["Other"])
        with self.assertRaises(ValueError):
            office_files._formula("=SUM([Other.xlsx]Data!A1:A4)", ["Data"])
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        table = slide.shapes.add_table(2, 2, 0, 0, 2000000, 2000000).table
        table.cell(0, 0).text = "Keep"
        table.cell(1, 1).text = "Day 1"
        table.cell(1, 1).text_frame.paragraphs[0].runs[0].font.bold = True
        source = BytesIO()
        deck.save(source)
        data, _ = office_files.revise_office(source.getvalue(), "pptx", [
            dict(slide=1, shape=1, row=2, column=2, paragraph=1, text="Day 2")])
        result = Presentation(BytesIO(data)).slides[0].shapes[0].table
        self.assertEqual(result.cell(0, 0).text, "Keep")
        self.assertEqual(result.cell(1, 1).text, "Day 2")
        self.assertTrue(result.cell(1, 1).text_frame.paragraphs[0].runs[0].font.bold)


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_island_menus_choose_cancel_and_scroll(self):
        from luxai.extensions_catalog import PLUGIN_BY_ID
        from luxai.ui_extension_settings import PluginSettingsView
        from luxai.ui_choices import ChoiceBox
        from luxai.styles import build_styles
        old = self.app.styleSheet()
        self.addCleanup(self.app.setStyleSheet, old)
        args = ("dark", "#f97316", "#000000")
        self.app.setStyleSheet(build_styles(*args))
        settings = PluginSettingsView(PLUGIN_BY_ID["status_island"], {}, "ru", theme_args=args)
        self.addCleanup(settings.close)
        settings.resize(920, 580)
        settings.show()
        self.app.processEvents()
        for key in ("style", "idle", "app_4"):
            box = settings.fields[key]
            self.assertIsInstance(box, ChoiceBox)
            settings.scroll.ensureWidgetVisible(box)
            box.setCurrentIndex(0)
            box.showPopup()
            self.app.processEvents()
            view = box.view()
            self.assertEqual(view.objectName(), "JarvisChoices")
            self.assertTrue(view.window().testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
            self.assertTrue(view.isVisible())
            if key == "app_4":
                self.assertTrue(view.with_icons)
            QTest.keyClick(view, Qt.Key.Key_Down)
            QTest.keyClick(view, Qt.Key.Key_Escape)
            self.assertEqual(box.currentIndex(), 0)
            box.showPopup()
            self.app.processEvents()
            pos = view.visualRect(box.model().index(1, 0)).center()
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            self.assertEqual(box.currentIndex(), 1)
            event = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(), QPoint(0, 120),
                                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                Qt.ScrollPhase.ScrollUpdate, False)
            QApplication.sendEvent(box, event)
            self.assertEqual(box.currentIndex(), 1)

    def test_completions_have_a_surface_and_keyboard_selection(self):
        from PySide6.QtWidgets import QLineEdit
        from luxai.ui_choices import ChoiceCompleter
        from luxai.styles import build_styles
        self.addCleanup(self.app.setStyleSheet, self.app.styleSheet())
        for theme in ("light", "dark"):
            self.app.setStyleSheet(build_styles(theme, "#f97316", "#000000" if theme == "dark" else "#ffffff"))
            field = QLineEdit()
            self.addCleanup(field.close)
            field.resize(255, 36)
            choices = ChoiceCompleter(["Steam", "Spotify", "Settings"], field)
            field.setCompleter(choices)
            field.show()
            field.setFocus()
            self.app.processEvents()
            field.setText("S")
            choices.setCompletionPrefix("S")
            choices.complete()
            self.app.processEvents()
            view = choices.popup()
            self.assertGreater(view.grab().toImage().pixelColor(100, 25).alpha(), 200)
            QTest.keyClick(view, Qt.Key.Key_Down)
            QTest.keyClick(view, Qt.Key.Key_Return)
            self.assertEqual(field.text(), "Steam")
            self.assertFalse(view.isVisible())
            field.close()

    def test_caption_warning_survives_refresh_and_expires(self):
        bar = CaptionBar()
        self.addCleanup(bar.close)
        bar.show_gap("Loss <3 s")
        bar.show_text()
        self.assertIn("Loss &lt;3 s", bar.text.text())
        self.assertTrue(bar._gap_timer.isActive())
        bar._gap_timer.timeout.emit()
        self.assertNotIn("Loss", bar.text.text())

    def test_restore_dialog_uses_selected_backup_without_overwriting(self):
        from luxai.ui_file_center import FileCenter
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(chat_attachments, "BACKUP_ROOT", root):
                backup = root / ("a"*32 + "-note.txt.bak")
                backup.write_bytes(b"Before")
                destination = root / "recovered.txt"
                dialog = FileCenter(LocalAgent({}))
                self.addCleanup(dialog.close)
                self.assertFalse(dialog.restore.isEnabled())
                dialog.list.setCurrentRow(0)
                self.assertTrue(dialog.restore.isEnabled())
                with patch("luxai.ui_file_center.QFileDialog.getSaveFileName", return_value=(str(destination), "")):
                    dialog.restore.click()
                    self.assertEqual(destination.read_bytes(), b"Before")
                    destination.write_bytes(b"Existing")
                    dialog.restore.click()
                    self.assertEqual(destination.read_bytes(), b"Existing")
