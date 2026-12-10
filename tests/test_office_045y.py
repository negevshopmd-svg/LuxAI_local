"""Microsoft Office presets, native files, and the chat review path."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from PySide6.QtWidgets import QApplication

from luxai.attachment_chat import attachment_messages, respond_to_attachments
from luxai.chat_attachments import (AttachmentError, load_attachment, save_office_draft,
                                    save_text_copy)
from luxai.command_registry import CommandRegistry
from luxai.default_office_commands import OFFICE_SHORTCUTS
from luxai.office_files import prepare_draft
from luxai.office_shortcuts import office_draft_kind, perform_office_shortcut
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_i18n import get_ui_language, set_ui_language
from main import MainWindow


def model_answer(data):
    llm = Mock()
    llm.create_chat_completion.return_value = {"choices": [{"message": {
        "content": json.dumps(data),
    }}]}
    return SimpleNamespace(config={}, _load_llm=lambda: llm)


class OfficeFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_word_draft_through_model_and_file_review(self):
        request = "Creează un document Word despre plante"
        agent = model_answer({"reply": "Am pregătit un document.", "draft": {
            "title": "Plante", "sections": [{"heading": "Rădăcini", "paragraphs": ["Absorb apă."]}],
        }})
        answer = respond_to_attachments(None, agent, request, (), office_kind=office_draft_kind(request))
        self.assertEqual(list(self.folder.iterdir()), [])
        with self.assertRaises(AttachmentError):
            save_office_draft(answer.draft, self.folder / "plant.xlsx")
        output = self.folder / "plant.docx"
        save_office_draft(answer.draft, output)
        document = Document(output)
        self.assertEqual([(p.style.name, p.text) for p in document.paragraphs],
                         [("Title", "Plante"), ("Heading 1", "Rădăcini"), ("Normal", "Absorb apă.")])
        with self.assertRaises(AttachmentError):
            save_office_draft(answer.draft, output)

    def test_excel_edit_changes_only_requested_cells_and_keeps_original(self):
        draft = prepare_draft("xlsx", {"title": "Buget", "sheets": [
            {"name": "Lunar", "rows": [["Apă", 13], ["Curent", 5]]},
            {"name": "Note", "rows": [["Păstrează asta"]]},
        ]})
        original = self.folder / "original.xlsx"
        save_office_draft(draft, original)
        attached = load_attachment(original)
        self.assertIn("B2:5", attached.text.replace(" ", ""))
        request = "Adaugă totalul în tabel"
        edits = [{"sheet": "Lunar", "cell": "B3", "value": {"formula": "=SUM(B1:B2)"}},
                 {"sheet": "Lunar", "cell": "A3", "value": "=WEBSERVICE()"}]
        agent = model_answer({"reply": "Propun totalul.", "edits": [
            {"attachment_id": attached.id, "operations": edits},
        ]})
        proposal, = respond_to_attachments(None, agent, request, (attached,)).edits
        target = self.folder / "copy.xlsx"
        self.assertFalse(target.exists())
        save_text_copy(proposal, target)
        workbook = load_workbook(BytesIO(target.read_bytes()))
        self.addCleanup(workbook.close)
        self.assertEqual(workbook["Lunar"]["B3"].value, "=SUM(B1:B2)")
        self.assertEqual(workbook["Lunar"]["A3"].data_type, "s")
        self.assertEqual(workbook["Note"]["A1"].value, "Păstrează asta")
        self.assertEqual(original.read_bytes(), draft.content)
        original.write_bytes(b"another revision")
        with self.assertRaises(AttachmentError):
            save_text_copy(proposal, self.folder / "new.xlsx")

    def test_office_attachment_obeys_original_user_request(self):
        draft = prepare_draft("xlsx", {"title": "Table", "sheets": [{"name": "Sheet", "rows": [[1]]}]})
        original = self.folder / "original.xlsx"
        save_office_draft(draft, original)
        attached = load_attachment(original)
        _, allowed, _ = attachment_messages("How many rows?", (attached,), {}, "local")
        self.assertEqual(allowed, set())
        for formula in ('=WEBSERVICE("https://example.invalid")', "=OtherSheet!A1"):
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                prepare_draft("xlsx", {"title": "Table", "sheets": [
                    {"name": "Sheet", "rows": [[{"formula": formula}]]},
                ]})

    def test_powerpoint_edit_replaces_selected_paragraph_and_adds_a_slide(self):
        draft = prepare_draft("pptx", {"title": "Plante", "slides": [
            {"title": "Primul titlu", "bullets": ["Primul punct", "Păstrează punctul doi"]},
        ]})
        original = self.folder / "original.pptx"
        save_office_draft(draft, original)
        attachment = load_attachment(original)
        edits = [{"slide": 1, "shape": 1, "paragraph": 1, "text": "Titlu revizuit"},
                 {"append": {"title": "Concluzie", "bullets": ["Rezumat"]}}]
        agent = model_answer({"reply": "Două modificări.", "edits": [
            {"attachment_id": attachment.id, "operations": edits},
        ]})
        proposal, = respond_to_attachments(None, agent, "Modifică prezentarea", (attachment,)).edits
        destination = self.folder / "revised.pptx"
        save_text_copy(proposal, destination)
        edited = Presentation(destination)
        self.assertEqual(len(edited.slides), 2)
        self.assertEqual(edited.slides[0].shapes[0].text, "Titlu revizuit")
        self.assertIn("Păstrează punctul doi", edited.slides[0].shapes[1].text)
        self.assertEqual(edited.slides[1].shapes[0].text, "Concluzie")
        self.assertEqual(original.read_bytes(), draft.content)


class OfficeCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.registry = CommandRegistry(folder / "commands.json")

    def test_library_keeps_the_existing_word_launcher_and_adds_three_office_folders(self):
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ro")
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        group = page.tree.topLevelItem(0).child(2)
        word, excel, powerpoint = (group.child(i) for i in range(3))
        self.assertEqual([item.text(0) for item in (word, excel, powerpoint)],
                         ["Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint"])
        self.assertEqual([word.child(i).childCount() for i in range(word.childCount())], [8, 10, 14, 2])
        launcher = self.registry.match("word")
        self.assertEqual(launcher["action"], "open_app")
        self.assertIn(launcher["id"], word.data(0, GROUP_ROLE)["ids"])
        self.assertEqual(len(group.data(0, GROUP_ROLE)["ids"]), 67)

    def test_recognizes_creation_but_not_shortcuts_or_an_attached_file(self):
        for request, kind in (
            ("Scrie în Word o scrisoare despre proiect", "docx"),
            ("Lux: draft an Excel workbook about weather and then add totals", "xlsx"),
            ("Создай презентацию PowerPoint про спорт", "pptx"),
            ("Excel добавь лист", None),
            ("Redactează fișierul Word atașat", None),
        ):
            with self.subTest(request=request):
                self.assertEqual(office_draft_kind(request, "Lux"), kind)
        window = SimpleNamespace(cfg={}, command_registry=self.registry, _command_queue=[{}],
                                 _execute_registered=Mock(), _start_attachment_chat=Mock())
        request = "Creează un registru Excel despre buget"
        self.assertTrue(MainWindow._route_prepare(window, {}, request, {}))
        window._start_attachment_chat.assert_called_once_with(request, (), office_kind="xlsx")
        window._execute_registered.assert_not_called()

    def test_shortcut_requires_the_selected_office_app_and_focus(self):
        for executable, foreground, succeeds in (
            ("winword.exe", 10, True), ("excel.exe", 10, False), ("winword.exe", 11, False),
        ):
            with (self.subTest(executable=executable, foreground=foreground),
                    patch("luxai.office_shortcuts.external_target", return_value=(10, 100)),
                    patch("luxai.office_shortcuts.psutil.Process") as process,
                    patch("luxai.office_shortcuts._valid_external_window", return_value=(100, None)),
                    patch("luxai.office_shortcuts._foreground_hwnd", side_effect=[10, foreground]),
                    patch("luxai.office_shortcuts.keys") as keys):
                process.return_value.name.return_value = executable
                if succeeds:
                    perform_office_shortcut("word:bold")
                    keys.press.assert_called_once_with(*OFFICE_SHORTCUTS["word:bold"])
                else:
                    with self.assertRaises(OSError):
                        perform_office_shortcut("word:bold")
                    keys.press.assert_not_called()


if __name__ == "__main__":
    unittest.main()
