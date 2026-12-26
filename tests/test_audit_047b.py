"""Regression cases for the 17 findings in the December 26 audit."""
from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
from unittest import TestCase, mock

from openpyxl import Workbook, load_workbook
from PySide6.QtWidgets import QApplication

from luxai import (attachment_chat, chat_attachments as files, documents_search, file_actions, file_history,
                   meeting_notes as mn, office_files, runtime_meeting as meeting, task_memory)
from tests import test_recheck8h_fixes_044u as audio, test_pc_control_041b as pc


class Scratch(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))


class RecoveryTests(Scratch):
    def setUp(self):
        super().setUp()
        self.folder = self.root / "sessions" / "20261226-110000"
        self.folder.mkdir(parents=True)
        self.log = self.folder / "transcript.jsonl"
        self.notes = self.root / "notes"
        self.config = {"folder": str(self.notes), "ai_source": "none", "keep_audio": True, "open_after": False}
        self.model = audio._Model((0, 1, "First line."), (1, 2, "Recovered line."), (2, 3, "Third line."))

    def line(self, start, text):
        return (json.dumps(dict(start=start, end=start+1, source="mic", text=text)) + "\n").encode()

    def restart(self):
        engine = meeting.MeetingMixin()
        engine.host = SimpleNamespace()
        engine._meeting = None
        engine._meeting_busy = False
        engine.meetings_dir = self.folder.parent
        engine.language = "en"
        engine.settings = lambda _: self.config
        engine._meeting_model = lambda _: lambda: self.model
        engine._meeting_recovery_done = mock.Mock()
        with mock.patch("luxai.runtime_meeting.threading.Thread", side_effect=lambda **kw: SimpleNamespace(start=kw["target"])), \
                mock.patch.object(mn, "voiced", return_value=True), \
                mock.patch("luxai.live_captions.trustworthy", return_value=True):
            engine._recover_meetings()
        call = engine._meeting_recovery_done.emit.call_args
        return call.args[0] if call else ()

    def test_01_text_without_audio_and_unknown_folder_survive_two_starts(self):
        self.log.write_bytes(self.line(0, "Survives."))
        other = self.folder.parent / "unknown"
        other.mkdir()
        foreign = other / "private.txt"
        foreign.write_bytes(b"original")
        results = self.restart()
        self.assertEqual(results[0][2][0], "missing_audio")
        self.restart()
        self.assertEqual(foreign.read_bytes(), b"original")
        self.assertTrue(self.log.is_file())
        notes, = self.notes.glob("*.md")
        self.assertIn("Survives.", notes.read_text("utf8"))

    def replay(self, data):
        audio.make_track(self.folder, 4)
        wav = self.folder / "mic.wav"
        before = wav.read_bytes()
        self.log.write_bytes(data)
        (self.folder / mn.POSITION_FILE).write_text('{"mic":64000}', "utf8")
        result, = self.restart()
        self.assertEqual(result[2][0], "damaged_log")
        self.assertEqual(self.restart(), ())
        self.assertEqual(wav.read_bytes(), before)
        self.assertEqual(self.log.read_bytes(), data)
        notes = Path(result[0]).read_text("utf8")
        for text in ("First line.", "Recovered line.", "Third line."):
            self.assertEqual(notes.count(text), 1, notes)

    def test_02_truncated_only_record_with_position_at_end(self):
        self.replay(b'{"start": 2, "tex')

    def test_02_bad_middle_record_no_duplicates(self):
        self.config["keep_audio"] = False
        self.replay(self.line(0, "First line.") + b'{"bad"\n' + self.line(2, "Third line."))

    def test_05_invalid_utf8_tail_keeps_valid_prefix(self):
        self.replay(self.line(0, "First line.") + b'{"text":"\xd0')
        self.assertEqual(mn.load_lines(self.folder)[0].text, "First line.")

    def test_immediate_restart_waits_for_active_checkpoint(self):
        audio.make_track(self.folder, 4)
        transcriber = mn.Transcriber(self.folder, ["mic"], None, "en")
        started = threading.Event()
        original = os.replace

        def delay(source, target):
            started.set()
            if not transcriber._stop.wait(2):
                raise TimeoutError
            # The writer is still holding the temporary file at cancellation.
            threading.Event().wait(0.05)
            return original(source, target)

        with mock.patch("luxai.atomic_io.os.replace", side_effect=delay):
            transcriber.start()
            try:
                self.assertTrue(started.wait(2))
            finally:
                transcriber.cancel()
        self.assertFalse(transcriber._thread.is_alive())
        self.assertTrue((self.folder / mn.POSITION_FILE).exists())
        self.assertFalse(meeting.recovered_session(self.folder, None, "en")["review"])

    def test_finish_during_nonfinal_step_still_flushes_the_tail(self):
        transcriber = mn.Transcriber(self.folder, ["mic"], None, "en")
        calls = []
        started = threading.Event()

        def read(final=False):
            calls.append(final)
            started.set()
            transcriber._final.wait(2)
            return False

        transcriber.step = read
        transcriber.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertTrue(transcriber.finish(timeout=2))
        finally:
            transcriber.cancel()
        self.assertEqual(calls, [False, True])

    def test_02_inconclusive_replay_does_not_mark_silence(self):
        self.model = audio._Model()
        audio.make_track(self.folder, 4)
        self.log.write_bytes(b"{")
        result, = self.restart()
        self.assertEqual(result[1], "not_heard")
        self.assertTrue((self.folder / "mic.wav").exists())
        self.assertFalse((self.folder / meeting.DONE_MARK).exists())


class MemoryAndFileTests(Scratch):
    def damaged_history(self):
        path = self.root / "tasks.json"
        memory = task_memory.TaskMemory(path)
        key = memory.create_task("Important")
        memory.set_state(key, "running", summary="Started")
        memory.set_state(key, "failed", summary="Try again")
        data = json.loads(path.read_bytes())
        events = data["tasks"][0]["events"]
        events[0]["sequence"] = "bad"
        events.insert(1, {"kind": "state", "state": []})
        path.write_text(json.dumps(data), "utf8")
        return memory, key, path.read_bytes()

    def test_03_preserve_valid_history_and_original(self):
        memory, key, original = self.damaged_history()
        self.assertEqual(len(memory.get_task(key)["events"]), 2)
        memory.create_task("Another")
        backup, = self.root.glob("tasks.json.damaged-*")
        self.assertEqual(backup.read_bytes(), original)
        recovered = task_memory.TaskMemory(memory.path).get_task(key)
        self.assertEqual(recovered["summary"], "Try again")
        self.assertEqual([e["sequence"] for e in recovered["events"]], [1, 2])

    def test_03_block_write_if_backup_fails(self):
        memory, _, original = self.damaged_history()
        with mock.patch("luxai.atomic_io.keep_damaged_copy", return_value=None), self.assertRaises(OSError):
            memory.create_task("Another")
        self.assertEqual(memory.path.read_bytes(), original)

    def create(self, name="draft.txt"):
        return file_actions.create_user_item("create_file", name, content="Cuvinte", home=self.root)

    def test_06_disk_full_before_publication(self):
        with mock.patch("luxai.atomic_io.os.fsync", side_effect=OSError("full")), self.assertRaises(OSError):
            self.create()
        self.assertEqual(list((self.root / "Desktop").iterdir()), [])
        self.assertEqual(self.create().name, "draft.txt")

    def test_06_concurrent_creator_wins_without_overwrite(self):
        dest = self.root / "Desktop" / "draft.txt"
        def race():
            dest.write_bytes(b"original")
            return False
        with self.assertRaises(FileExistsError):
            file_actions.create_user_item("create_file", dest.name, home=self.root, cancelled=race)
        self.assertEqual(dest.read_bytes(), b"original")
        self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_15_duplicates_stay_reusable(self):
        name = "x" * 96 + ".txt"
        for index in range(1, 12):
            path = self.create(name)
            self.assertEqual(file_actions.safe_name(path.name), path.name)
            if index > 1:
                self.assertTrue(path.name.endswith(f" ({index}).txt"))

    def edit(self, cancelled=None):
        self.enterContext(mock.patch.object(files, "BACKUP_ROOT", self.root / "backups"))
        path = self.root / "sample.txt"
        path.write_bytes("Привет".encode("cp1251"))
        item = files.load_attachment(path)
        proposal = files.propose_text_edit([item], item.id, "Hello World")
        return files.apply_text_edit(proposal, confirmed=True, cancelled=cancelled)

    def test_07_undo_uses_backup_encoding_including_old_sidecars(self):
        backup = self.edit().backup_path
        sidecar = file_history.metadata(backup)
        info = json.loads(sidecar.read_bytes())
        self.assertEqual(info["encoding"], "cp1251")
        self.assertEqual(file_history.prepare_undo(backup).new_text, "Привет")
        for key in ("status", "bom", "encoding"):
            del info[key]
        sidecar.write_text(json.dumps(info), "utf8")
        result = files.apply_text_edit(file_history.prepare_undo(backup), confirmed=True)
        self.assertEqual(result.path.read_bytes(), "Привет".encode("cp1251"))

    def test_16_cancelled_backup_is_restore_only(self):
        with self.assertRaises(InterruptedError):
            self.edit(mock.Mock(side_effect=[False, True]))
        backup, = files.BACKUP_ROOT.glob("*.bak")
        self.assertEqual(backup.read_bytes(), (self.root / "sample.txt").read_bytes())
        self.assertFalse(file_history.can_undo(backup))
        with self.assertRaises(ValueError):
            file_history.prepare_undo(backup)


class OfficeTests(Scratch):
    def setUp(self):
        super().setUp()
        workbook = Workbook()
        workbook.active.title = "Data"
        workbook.active["A1"] = 41
        workbook.active["B1100"] = "row"
        path = self.root / "sheet.xlsx"
        workbook.save(path)
        workbook.close()
        self.item = files.load_attachment(path)

    def test_08_identifier_survives_save_as_text(self):
        value = 1234567890123456789
        edits = [{"sheet": "Data", "cell": "B3", "value": value}]
        proposal = files.propose_office_edit(self.item, edits, cells={("Data", 3, 2)})
        book = load_workbook(BytesIO(proposal.new_content))
        self.addCleanup(book.close)
        self.assertEqual(book.active["B3"].value, str(value))
        self.assertIn(f'"{value}"', proposal.new_text)

    def test_09_validate_structure_and_arity(self):
        for bad in ("=SUM(A1:A2", "=1)", "=1+", "=SUM(,1)", "=SUM(1,)", "=IF(1)", "=1 2",
                    "=1,2", "=()", "=A1**B2", "=COUNTIFS(A1:A2)", "=TODAY(-)", "=SUM(1;2)"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                office_files._formula(bad)
        for formula in ('=IF(A1>0, SUM(A1:A2)*2, -3)', '=TODAY()', '=(A1+B1)/2', '=10%'):
            self.assertEqual(office_files._formula(formula), formula)

    def test_10_quoted_literals_never_expand_scope(self):
        for literal in ('"Q1"', "'Q1'", '„Q1”', '«Q1»', '“Q1”'):
            request = f"Set A1 to the text {literal}"
            _, allowed, _ = attachment_chat.attachment_messages(request, [self.item], {}, "local",
                                                               local=True, allow_edits=True)
            self.assertEqual(allowed.cells[self.item.id], {("Data", 1, 1)})
            with self.assertRaises(ValueError):
                files.propose_office_edit(self.item, [{"sheet": "Data", "cell": "Q1", "value": 99}],
                                          cells=allowed.cells[self.item.id])


class SearchTests(Scratch):
    def test_13_exact_number_wins(self):
        for name, number in (("a", "123456"), ("b", "12345")):
            (self.root / (name + ".txt")).write_text("Invoice " + number, "utf8")
        result = documents_search.search_documents("12345", [self.root], {"results": 1})
        self.assertEqual(result.hits[0].path.name, "b.txt")

    def test_17_overlapping_roots(self):
        child = self.root / "child"
        child.mkdir()
        for index in range(6):
            (child / f"{index}.txt").write_text("Invoice 12345", "utf8")
        for roots in ([self.root, child], [child, self.root]):
            result = documents_search.search_documents("12345", roots, {"max_files": 10, "subfolders": True})
            self.assertEqual(result.scanned, 6)
            self.assertFalse(result.capped)


class CommandsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def engine(self, entries, mode):
        runtime, host, bot = pc.RuntimeTests.make(self, owner_id="111", ui_mode=mode)
        host.command_registry.entries = lambda: entries
        return runtime, host, bot

    def test_04_duplicates_within_and_between_folders(self):
        entries = [dict(id=f"u{i}", title="Same", category=folder, enabled=True)
                   for i, folder in enumerate(("First", "Second", "Second"))]
        engine, host, bot = self.engine(entries, "keyboard")
        engine._on_pc_update(pc.message("Same"))
        self.assertFalse(host.runs)
        engine._on_pc_update(pc.message("Second"))
        buttons = bot.sent[-1][1]["reply_markup"]["keyboard"]
        for row in buttons[:2]:
            engine._on_pc_update(pc.message(row[0]["text"]))
        self.assertEqual([run[0] for run in host.runs], ["u1", "u2"])

    def test_14_all_pages_both_modes(self):
        for count in (60, 61, 323):
            for mode in ("keyboard", "inline"):
                entries = [dict(id=f"cmd{i}", title=str(i), category="List", enabled=True) for i in range(count)]
                engine, host, bot = self.engine(entries, mode)
                engine._on_pc_update(pc.message("List"))
                def press(button):
                    return pc.message(button["text"]) if "callback_data" not in button else pc.callback(button["callback_data"])
                seen = []
                for page in range((count + 59) // 60):
                    markup = bot.sent[-1][1]["reply_markup"]
                    buttons = markup.get("keyboard", markup.get("inline_keyboard"))
                    labels = [row[0] for row in buttons if row[0]["text"].split()[-1].isdigit()]
                    seen.extend(int(button["text"].split()[-1]) for button in labels)
                    next_page = next((b for row in buttons for b in row if "▶" in b["text"]), None)
                    engine._on_pc_update(press(next_page or labels[-1]))
                self.assertEqual(seen, list(range(count)))
                self.assertEqual(host.runs[-1][0], f"cmd{count - 1}")

    def trigger(self, entries):
        from luxai.command_triggers import CommandTriggerEngine
        registry = SimpleNamespace(entries=lambda: entries)
        run = mock.Mock()
        return CommandTriggerEngine(registry, run, state_path=None), run

    def command(self, event):
        return dict(id="user_rule", title="Rule", action="noop", target="", phrases=["rule"], event=event,
                    steps=[dict(action="noop", target="", location="desktop")])

    def test_11_headphones_before_and_after_editor(self):
        from luxai.ui_trigger_dialogs import EventDialog
        old = {"type": "headphones_connected"}
        with mock.patch("luxai.ui_trigger_dialogs.program_windows_list", return_value=[]), \
                mock.patch("luxai.command_events.has_battery", return_value=False):
            dialog = EventDialog(old)
        self.addCleanup(dialog.deleteLater)
        updated = dialog.value()
        self.assertEqual(updated["cooldown"], 20)
        for event in (old, updated):
            engine, run = self.trigger([self.command(event)])
            for plugged in (False, True, False, True):
                engine.poll(headphones=plugged)
            self.assertEqual(run.call_count, 1 if event is updated else 2)

    def test_12_rule_added_after_first_poll_waits_for_next_start(self):
        entries = []
        engine, run = self.trigger(entries)
        engine.poll()
        entries.append(self.command({"type": "jarvis_started"}))
        engine.poll()
        run.assert_not_called()
        restarted, run = self.trigger(entries)
        restarted.poll()
        restarted.poll()
        run.assert_called_once()
