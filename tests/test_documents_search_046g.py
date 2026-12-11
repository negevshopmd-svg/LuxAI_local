"""Document search, evidence boundaries, extension settings and asynchronous results."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import json
import unittest
from unittest.mock import Mock, patch

from docx import Document
from openpyxl import Workbook
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit

from luxai import documents_search as search
from luxai.attachment_chat import AttachmentReply, attachment_messages
from luxai.extensions_catalog import PLUGIN_BY_ID, normalize_state, sections_for
from luxai.extensions_runtime import AsyncReply, ExtensionsRuntime
from luxai.ui_extension_settings import PluginSettingsView


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.settings = {"max_files": 30, "results": 4}

    def test_command_parser_matches_document_requests_only(self):
        for phrase, expected in (
            ("Jarvis, caută în documente contractul de chirie", "contractul de chirie"),
            ("În ce fișier e rețeta de plăcintă?", "e rețeta de plăcintă"),
            ("Find my invoice for July", "my invoice for July"),
            ("Search my documents for the rent amount", "for the rent amount"),
            ("Найди договор аренды и скажи сумму", "договор аренды и скажи сумму"),
            ("Caută în documente", ""),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(search.document_query(phrase), expected)
        for phrase in ("deschide Word", "ce vreme e", "nu căuta în documente", "explain how to search documents"):
            self.assertIsNone(search.document_query(phrase))

    def test_reads_installed_word_and_excel_formats_without_editing(self):
        nested = self.root / "Contracts"
        nested.mkdir()
        agreement = nested / "Acord.docx"
        document = Document()
        document.add_paragraph("Contract de chirie pentru apartament. Suma lunară este 2800 lei.")
        document.save(agreement)
        prices = self.root / "Plăți.xlsx"
        book = Workbook()
        try:
            book.active.title = "Chirie"
            book.active.append(["Chirie", "Sumă"])
            book.active.append(["Apartament", 2800])
            buffer = BytesIO()
            book.save(buffer)
        finally:
            book.close()
        prices.write_bytes(buffer.getvalue())
        original = agreement.read_bytes()
        result = search.search_documents("contractul de chirie și suma", [self.root],
                                        dict(self.settings, subfolders=True))
        self.assertEqual(result.hits[0].path, agreement)
        self.assertIn("2800 lei", result.hits[0].excerpt)
        self.assertIn(prices, [hit.path for hit in result.hits])
        self.assertEqual(agreement.read_bytes(), original)
        flat = search.search_documents("chirie", [self.root],
                                      dict(self.settings, formats="documents"))
        self.assertFalse(flat.hits)
        spreadsheets = search.search_documents("chirie", [self.root],
                                               dict(self.settings, formats="spreadsheets"))
        self.assertEqual([hit.path for hit in spreadsheets.hits], [prices])

    def test_reports_search_limits_and_excludes_unselected_and_hidden_files(self):
        kept = self.root / "reteta.txt"
        kept.write_text("Rețeta de plăcintă conține mere.", encoding="utf-8")
        (self.root / "reteta-mare.txt").write_bytes(b"reteta " * 180_000)
        (self.root / ".reteta.txt").write_text("reteta hidden", encoding="utf-8")
        excluded = self.root / "unselected"
        result = search.search_documents("reteta placinta", [self.root, excluded],
                                        dict(self.settings, max_size=1))
        self.assertEqual([hit.path for hit in result.hits], [kept])
        self.assertEqual((result.missing_roots, result.skipped_large), (1, 1))
        self.assertEqual(result.scanned, 1)
        (self.root / "altceva.txt").write_text("mere", encoding="utf-8")
        capped = search.search_documents("reteta", [self.root], dict(self.settings, max_files=1, max_size=1))
        self.assertTrue(capped.capped)
        self.assertEqual(capped.scanned, 1)
        with patch.object(search, "load_attachment") as reader:
            search.search_documents("reteta", [self.root], self.settings, cancelled=lambda: True)
        reader.assert_not_called()

    def test_ai_gets_only_snippets_and_never_enables_edits(self):
        path = self.root / "lease.txt"
        hits = (search.DocumentHit(path, "Rent is 2800 lei.", 10),)
        messages, allowed, _ = attachment_messages("How much is the rent?", search.evidence_attachments(hits),
                                                   {}, "openai", allow_edits=False)
        self.assertFalse(allowed)
        payload = json.loads(messages[-1]["content"])
        self.assertEqual(payload["attachments"][0]["name"], "[1]")
        self.assertNotIn(str(self.root), messages[-1]["content"])
        self.assertEqual(payload["attachments"][0]["content"], "Rent is 2800 lei.")
        with (patch("luxai.local_models.resolve_model_path", return_value=Path("test.gguf")),
              patch("luxai.attachment_chat.respond_to_attachments", return_value=AttachmentReply("2800 lei [1]", generated=True)) as respond,
              patch("luxai.online_agent.OnlinePlanner") as planner):
            self.assertEqual(search.answer_from_evidence("How much?", hits, {}, cloud=False), "2800 lei [1]")
            respond.assert_called_once()
            self.assertFalse(respond.call_args.kwargs["allow_edits"])
            self.assertFalse(respond.call_args.kwargs["allow_cloud"])
            planner.assert_not_called()
            respond.return_value = AttachmentReply("Wrong source [3]", generated=True)
            self.assertEqual(search.answer_from_evidence("How much?", hits, {}, cloud=False), "")
        with (patch("luxai.local_models.resolve_model_path", return_value=Path("test.gguf")),
              patch("luxai.agent.LocalAgent._load_llm", return_value=None) as load_model):
            self.assertEqual(search.answer_from_evidence("How much?", hits, {}, cloud=False), "")
            model = Mock()
            model.create_chat_completion.return_value = {
                "choices": [{"message": {"content": json.dumps({"reply": "2800 lei [1]", "edits": []})}}],
            }
            load_model.return_value = model
            self.assertEqual(search.answer_from_evidence("How much?", hits, {}, cloud=False), "2800 lei [1]")

    def test_status_speech_keeps_names_and_snippets_out_of_tts(self):
        hit = search.DocumentHit(self.root / "private.txt", "Some private content.", 10)
        result = search.SearchResult((hit,), 1, 0, 0, 0, False)
        display, speech = search.format_search_result(result, {"speak": True, "show_paths": False}, "ro")
        self.assertIn("private.txt", display)
        self.assertNotIn(str(self.root), display)
        self.assertEqual(speech, "Documente găsite: 1.")


class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_folder_picker_and_search_sections(self):
        plugin = PLUGIN_BY_ID["ask_documents"]
        settings = normalize_state({})[plugin.id]
        self.assertTrue(plugin.ready)
        self.assertFalse(settings["settings"]["cloud"])
        self.assertEqual([section.id for section in sections_for(plugin)],
                         ["sources", "search_limits", "document_answer"])
        view = PluginSettingsView(plugin, settings, "ro")
        self.addCleanup(lambda: (view.deleteLater(), QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)))
        folders = view.fields["folders"]
        folders.set_value(r"C:\Documents")
        with patch("luxai.ui_extension_settings.QFileDialog.getExistingDirectory", return_value=r"D:\Archive"):
            folders._choose("Adaugă dosar")
        self.assertEqual(view.collect()["folders"].splitlines(), [r"C:\Documents", r"D:\Archive"])

    def test_background_search_and_cancelled_result(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "docs.txt").write_text("Contract chirie 2800 lei", encoding="utf-8")
        composer = QPlainTextEdit()
        self.addCleanup(composer.deleteLater)
        host = SimpleNamespace(cfg={"response_language": "ro", "ui_language": "ro"}, command=composer, show_page=Mock())
        runtime = ExtensionsRuntime(host)
        self.addCleanup(runtime.deleteLater)
        self.addCleanup(runtime.stop)
        runtime.state = normalize_state({"ask_documents": {"enabled": True, "settings": {
            "folders": str(folder), "ai_answer": False,
        }}})
        runtime.open_document_composer()
        host.show_page.assert_called_once_with(3)
        self.assertEqual(composer.toPlainText(), "Caută în documente ")
        replies = QSignalSpy(runtime.document_reply)
        self.assertIsInstance(runtime.handle_text_request("Caută în documente chirie"), AsyncReply)
        for _ in range(80):
            if replies.count():
                break
            QTest.qWait(50)
        self.assertEqual(replies.count(), 1)
        self.assertIn("2800 lei", replies.at(0)[0])
        self.assertEqual(replies.at(0)[1], "")
        job = Event()
        runtime._document_job = job
        self.assertTrue(runtime.cancel_document_search())
        runtime._deliver_documents_reply(job, "stale", "", "ro")
        self.assertEqual(replies.count(), 1)
        self.assertIsNone(runtime._document_job)


if __name__ == "__main__":
    unittest.main()
