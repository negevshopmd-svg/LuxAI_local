"""Regression tests for the confirmed 0.4.6g audit findings."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
from unittest import TestCase, mock
import json
import subprocess
import sys
import time

from pptx import Presentation
from pptx.util import Inches

from luxai import attachment_documents, command_events, documents_search, office_files, screen_text, sleep_timer
from luxai.background import LatestWorker
from luxai import meeting_notes as mn
from luxai.runtime_meeting import MeetingMixin, recovered_session
from tests.test_attachment_documents import pdf


class TimerAuditTests(TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(sleep_timer, "_state", {"due": 0, "shutdown_sent": False}))
        self.enterContext(mock.patch.object(sleep_timer, "_timer", None))
        timer = self.enterContext(mock.patch.object(sleep_timer.threading, "Timer"))
        timer.side_effect = lambda seconds, function: SimpleNamespace(
            callback=function, start=mock.Mock(), cancel=mock.Mock(),
        )
        self.enterContext(mock.patch.object(sleep_timer.sys, "platform", "win32"))

    def test_old_expiry_cannot_clear_the_new_timer(self):
        with mock.patch.object(sleep_timer, "_windows_shutdown") as shutdown:
            sleep_timer.start("1||shutdown")
            previous = sleep_timer._timer
            sleep_timer.start("2||mute")
            previous.callback()
            self.assertGreater(sleep_timer.remaining_seconds(), 0)
            self.assertEqual(sleep_timer.cancel(), "Таймер сна отменён.")
            shutdown.assert_not_called()

    def test_cancel_waits_for_scheduling_and_checks_abort_result(self):
        scheduling, release, completed = Event(), Event(), Event()
        responses = []

        def run(*args):
            if args[0] == "/s":
                scheduling.set()
                if not release.wait(5):
                    raise AssertionError("Expected the scheduling request to be released")
            return 0

        with mock.patch.object(sleep_timer, "_windows_shutdown", side_effect=run) as shutdown:
            sleep_timer.start("1||shutdown")
            firing = Thread(target=sleep_timer._timer.callback)
            firing.start()

            def cancel():
                responses.append(sleep_timer.cancel())
                completed.set()

            cancelling = Thread(target=cancel)
            try:
                self.assertTrue(scheduling.wait(3))
                cancelling.start()
                self.assertFalse(completed.wait(0.1))
            finally:
                release.set()
                firing.join(5)
                if cancelling.ident is not None:
                    cancelling.join(5)
            self.assertEqual(responses, ["Выключение компьютера отменено."])
            self.assertEqual(shutdown.call_args_list, [mock.call("/s", "/t", "60"), mock.call("/a")])

        sleep_timer._state["shutdown_sent"] = True
        with mock.patch.object(sleep_timer, "_windows_shutdown", side_effect=[5, 0]):
            with self.assertRaises(OSError):
                sleep_timer.cancel()
            self.assertTrue(sleep_timer._state["shutdown_sent"])
            self.assertIn("отменено", sleep_timer.cancel())


class RecoveryAuditTests(TestCase):
    def test_invalid_deferred_entries_rewind_audio_without_retrying_ranges_twice(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "mic.wav").touch()
        (folder / mn.POSITION_FILE).write_text('{"mic": 96000}', encoding="utf-8")
        (folder / mn.DEFERRED_FILE).write_text(
            '[{"source": "mic"}, ["mic", Infinity, 1234], ["mic", 0, 8000], ["mic", 0, 8000]]',
            encoding="utf-8",
        )
        transcriber = recovered_session(folder, None, "ru")["transcriber"]
        self.assertEqual(transcriber.deferred, [])
        self.assertEqual(transcriber.done, {"mic": 0})
        self.assertEqual(json.loads((folder / mn.POSITION_FILE).read_text(encoding="utf-8")), {"mic": 0})
        self.assertTrue(transcriber.failed)
        (folder / mn.POSITION_FILE).write_text('{"mic": 96000}', encoding="utf-8")
        (folder / mn.DEFERRED_FILE).write_text('[["mic", 0, 8000]]', encoding="utf-8")
        valid = recovered_session(folder, None, "ru")["transcriber"]
        self.assertEqual(valid.deferred, [("mic", 0, 8000)])
        self.assertEqual(valid.done, {"mic": 96000})

    def test_batch_recovery_reports_failure_and_success_individually(self):
        class Fake(MeetingMixin):
            def __init__(self):
                self._meeting_busy = True
                self._report_meeting_result = mock.Mock()

        runtime = Fake()
        runtime._on_meeting_recovery_done((
            ("", "earlier-recording: OSError", None),
            ("recovered.md", "plain", ("audio_left", "OSError", "later-recording")),
        ))
        self.assertFalse(runtime._meeting_busy)
        self.assertEqual(runtime._report_meeting_result.call_args_list, [
            mock.call("", "earlier-recording: OSError", None, open_notes=False),
            mock.call("recovered.md", "plain", ("audio_left", "OSError", "later-recording"), open_notes=True),
        ])

    def test_final_geometry_remains_latest_if_previous_save_is_blocked(self):
        from main import MainWindow

        entered, release = Event(), Event()
        writer = LatestWorker("GeometryAudit")
        recorded = []

        def write(state):
            if state["x"] == 10:
                entered.set()
                release.wait(5)
            recorded.append(state["x"])

        window = SimpleNamespace(_window_state_writer=writer, isVisible=lambda: True, isMinimized=lambda: False)
        with (mock.patch("luxai.window_state.snapshot", side_effect=[{"x": 10}, {"x": 200}]),
              mock.patch("luxai.window_state.write", side_effect=write)):
            try:
                MainWindow._save_window_state(window)
                self.assertTrue(entered.wait(3))
                MainWindow._save_window_state(window, now=True)
                self.assertEqual(recorded, [])
            finally:
                release.set()
                drained = writer.wait(5)
                writer.close()
        self.assertTrue(drained)
        self.assertEqual(recorded, [10, 200])


class DocumentAuditTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_single_digits_and_uppercase_labels_retain_their_meaning(self):
        for n in (7, 8):
            (self.root / f"Factura {n}.txt").write_text(f"Factura {n}, secțiunea A", encoding="utf-8")
        self.assertEqual(documents_search.query_terms("secțiunea A"), ("sectiunea", "a"))
        hits = documents_search.search_documents("factura 7", [self.root], {}).hits
        self.assertEqual(hits[0].path.name, "Factura 7.txt")
        self.assertGreater(hits[0].score, hits[1].score)
        hits = documents_search.search_documents("7", [self.root], {}).hits
        self.assertEqual([hit.path.name for hit in hits], ["Factura 7.txt"])

    def test_deep_documents_are_read_and_final_slow_read_is_reported(self):
        deep = self.root.joinpath(*("section" for _ in range(8)))
        deep.mkdir(parents=True)
        target = deep / "minutes.txt"
        target.write_text("Agenda de ședință", encoding="utf-8")
        args = ("agenda", [self.root], {"subfolders": True})
        result = documents_search.search_documents(*args)
        self.assertEqual([hit.path for hit in result.hits], [target])
        clock = mock.Mock(return_value=5)

        def slow_read(*args, **kwargs):
            self.assertEqual(kwargs["deadline"], 17)
            clock.return_value = 18
            return SimpleNamespace(text="agenda", truncated=False)

        with (mock.patch.object(documents_search.time, "monotonic", clock),
              mock.patch.object(documents_search, "load_attachment", side_effect=slow_read)):
            result = documents_search.search_documents(*args)
        self.assertTrue(result.capped)
        self.assertEqual(result.scanned, 1)

    def test_pdf_search_enforces_its_deadline_and_cancellation(self):
        target = self.root / "contract.pdf"
        target.write_bytes(pdf("Contract signed"))
        result = documents_search.search_documents("contract", [self.root], {})
        self.assertIn("Contract signed", result.hits[0].excerpt)

        # The child never reads stdin. Cancellation and the deadline must both stop it.
        command = [sys.executable, "-I", "-c", "import time; time.sleep(60)"]
        with self.assertRaises(TimeoutError):
            attachment_documents._read_pdf_process(command, b"x" * 100_000, time.monotonic() + 0.25, None)
        running_since = time.monotonic()
        with self.assertRaises(InterruptedError):
            attachment_documents._read_pdf_process(command, b"", running_since + 5,
                                                   lambda: time.monotonic() - running_since > 0.15)

    def test_table_search_and_editing_keep_powerpoint_values_and_formatting(self):
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1))
        paragraph = box.text_frame.paragraphs[0]
        paragraph.add_run().text = "Price "
        bold = paragraph.add_run()
        bold.text = "12 USD"
        bold.font.bold = True
        table = slide.shapes.add_table(1, 2, Inches(1), Inches(3), Inches(3), Inches(1)).table
        table.cell(0, 0).text = "Pierderi"
        table.cell(0, 1).text = "123"
        buffer = BytesIO()
        presentation.save(buffer)
        data = buffer.getvalue()
        path = self.root / "finance.pptx"
        path.write_bytes(data)
        result = documents_search.search_documents("pierderi 123", [self.root], {})
        self.assertIn("123", result.hits[0].excerpt)
        self.assertFalse(result.capped)
        revised, _ = office_files.revise_office(data, "pptx", [
            {"slide": 1, "shape": 1, "paragraph": 1, "text": "Price 139 USD"},
        ])
        saved = Presentation(BytesIO(revised)).slides[0].shapes[0].text_frame.paragraphs[0]
        self.assertEqual(saved.text, "Price 139 USD")
        self.assertEqual(saved.runs[0].text, "Price ")
        self.assertEqual(saved.runs[1].text, "139 USD")
        self.assertTrue(saved.runs[1].font.bold)


class DesktopAuditTests(TestCase):
    def test_exact_screen_caption_wins_across_windows(self):
        automation = mock.Mock()
        automation.ElementFromHandle.side_effect = lambda hwnd: hwnd.value
        box = (1, 1, 10, 10)

        def candidates(_automation, root, _label, flags):
            if root == 10 and flags == screen_text.IGNORE_CASE | screen_text.SUBSTRING:
                return [("Total before tax", box)]
            return [("Total", box)] if root == 20 else []

        with (mock.patch.object(screen_text.sys, "platform", "win32"),
              mock.patch.object(screen_text, "_search_windows", return_value=[10, 20]),
              mock.patch.object(screen_text, "_automation", return_value=(automation, None)),
              mock.patch.object(screen_text, "_candidates", side_effect=candidates)):
            self.assertEqual(screen_text.find_element("Total"), (20, "Total", box))

    def test_macro_passes_cancellation_and_wait_checks_it_before_searching(self):
        from main import MainWindow
        ctx = {"text": "wait"}
        host = SimpleNamespace(_closed=False, _macro_context=ctx, macro_step_ready=mock.Mock())

        def check(_target, *, present, cancelled):
            self.assertTrue(present)
            self.assertFalse(cancelled())
            host._macro_context = None
            self.assertTrue(cancelled())
            raise InterruptedError

        with mock.patch.object(screen_text, "wait_for_text", side_effect=check) as wait:
            MainWindow._macro_worker(host, {"action": "ui_wait_text", "target": "Total||60"}, 1, ctx)
            wait.assert_called_once()
        host.macro_step_ready.emit.assert_not_called()
        with mock.patch.object(screen_text, "find_element") as find:
            with self.assertRaises(InterruptedError):
                screen_text.wait_for_text("Total||60", present=False, cancelled=lambda: True)
            find.assert_not_called()

    def test_nonzero_netsh_exit_is_unknown_and_cannot_fire_wifi_event(self):
        result = subprocess.CompletedProcess([], 1, stdout=b"Error: command refused")
        with mock.patch.object(command_events.subprocess, "run", return_value=result):
            wifi = command_events.wifi_connected()
        self.assertIsNone(wifi)
        self.assertFalse(command_events.happened({"type": "wifi_disconnected"}, {"wifi": True}, {"wifi": wifi}))
