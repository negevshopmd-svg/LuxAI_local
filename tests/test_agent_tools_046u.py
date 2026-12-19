"""Real files and Qt views. Browser inputs, launches and inference are isolated."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QTabWidget

from luxai import chat_attachments as files, file_context, file_history
from luxai import youtube_controls as youtube
from luxai.action_catalog import validate_step
from luxai.agent import LocalAgent
from luxai.command_registry import CommandRegistry
from luxai.default_youtube_commands import (YOUTUBE_COMMANDS, YOUTUBE_FOLDERS, YOUTUBE_GROUP,
                                             YOUTUBE_PRESET_GROUPS, YOUTUBE_SHORTCUTS, YOUTUBE_URLS)
from luxai.desktop_actions import execute_desktop_step
from luxai.desktop_agent import CloudTaskDecider, DesktopRuntime
from luxai.keys import vk_code
from luxai.personal_memory import PersonalMemory
from luxai.task_agent import run_task, ToolResult
from luxai.task_memory import TaskMemory
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_file_center import ChangePreview, FileCenter
from luxai.ui_i18n import get_ui_language, set_ui_language, tr
from luxai.ui_memory import MemoryCenter, task_report


class AgentTools(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(files, "BACKUP_ROOT", self.root / "backups"))
        self.notes = PersonalMemory(self.root / "notes.json")
        self.tasks = TaskMemory(self.root / "tasks.json")
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ru")

    def test_youtube_tree_and_all_phrases(self):
        registry = CommandRegistry(self.root / "commands.json")
        page = CommandsPage(registry)
        self.addCleanup(page.close)
        root = page.tree.topLevelItem(0)
        group = next(root.child(i) for i in range(root.childCount()) if root.child(i).text(0) == YOUTUBE_GROUP)
        self.assertEqual([group.child(i).text(0) for i in range(group.childCount())], list(YOUTUBE_FOLDERS))
        self.assertEqual(set(group.data(0, GROUP_ROLE)["ids"]), set(YOUTUBE_PRESET_GROUPS))
        self.assertEqual(len(YOUTUBE_COMMANDS), 39)
        for entry in YOUTUBE_COMMANDS:
            for text in entry["phrases"]:
                self.assertEqual(registry.match(text)["id"], entry["id"], text)
            for language in ("en", "ro"):
                self.assertNotRegex(tr(entry["title"], language), "[а-яА-Я]")
        for chord in YOUTUBE_SHORTCUTS.values():
            self.assertTrue(all(vk_code(k) for k in chord))
        registry.set_enabled(registry.match("ютуб пауза")["id"], False)
        self.assertTrue(registry.disabled_match("youtube pause"))
        self.assertIsNone(registry.match("youtube pause"))

    def test_sections_only_allow_fixed_destinations(self):
        with patch.object(youtube.webbrowser, "open", return_value=True) as launch:
            for name, url in YOUTUBE_URLS.items():
                execute_desktop_step({"action": "youtube_control", "target": name})
                launch.assert_called_with(url, new=2)
            with self.assertRaises(ValueError):
                validate_step({"action": "youtube_control", "target": "https://example.net/"})
            self.assertEqual(launch.call_count, len(YOUTUBE_URLS))

    def test_player_requires_browser_tab_stable_focus_and_no_input(self):
        snapshot = (2, "Sample - YouTube - Google Chrome")
        self.enterContext(patch.object(youtube, "external_target", return_value=(1, 2)))
        process = self.enterContext(patch.object(youtube.psutil, "Process"))
        process.return_value.name.return_value = "chrome.exe"
        self.enterContext(patch.object(youtube, "_foreground_hwnd", return_value=1))
        window = self.enterContext(patch.object(youtube, "_valid_external_window", return_value=snapshot))
        typing = self.enterContext(patch.object(youtube, "_input_focused", return_value=False))
        self.enterContext(patch.object(youtube.keys, "release_modifiers"))
        press = self.enterContext(patch.object(youtube.keys, "press"))
        for name, keys in YOUTUBE_SHORTCUTS.items():
            execute_desktop_step({"action": "youtube_control", "target": name})
            press.assert_called_with(*keys)
        press.reset_mock()
        typing.return_value = True
        with self.assertRaises(OSError):
            youtube.perform_youtube_control("toggle")
        typing.return_value = False
        window.side_effect = [snapshot, snapshot, (2, "Mail - Google Chrome")]
        with self.assertRaises(OSError):
            youtube.perform_youtube_control("full")
        window.side_effect = None
        process.return_value.name.return_value = "notepad.exe"
        with self.assertRaises(OSError):
            youtube.perform_youtube_control("next")
        press.assert_not_called()

    def test_memory_scope_and_persistence(self):
        note = self.notes.save("preference", "Reply briefly")
        self.notes.save("project", "Orion uses olive green")
        self.notes.save("project", "Atlas uses red")
        reopened = PersonalMemory(self.notes.path)
        self.assertFalse(reopened.context("Orion", cloud=True))
        self.assertIn("olive green", reopened.context("Orion"))
        self.assertNotIn("Atlas", reopened.context("Orion"))
        reopened.set_cloud(True)
        self.assertIn("Reply briefly", self.notes.context("Orion", cloud=True))
        self.notes.save("preference", "Write in Spanish", note)
        self.assertNotIn("briefly", reopened.context("Orion"))
        with self.assertRaises(ValueError):
            self.notes.save("project", "password: hello-world")
        self.notes.forget(note)
        self.assertFalse(reopened.context("a question"))
        self.notes.forget()
        self.assertEqual(reopened.entries(), {"notes": [], "cloud": False})

    def test_personalization_reaches_local_chat(self):
        agent = LocalAgent({})
        agent.notebook = self.notes
        self.notes.save("project", "Orion uses olive green")
        llm = Mock()
        llm.create_chat_completion.return_value = {"choices": [{"message": {"content": "Olive green."}}]}
        with patch.object(agent, "_load_llm", return_value=llm):
            agent.handle_chat("Which color did I select for Orion?")
        messages = llm.create_chat_completion.call_args.kwargs["messages"]
        self.assertIn("olive green", messages[1]["content"])
        self.assertNotIn("olive green", messages[0]["content"])

    def test_notes_editor_and_forget_task_with_related_hints(self):
        key = self.tasks.create_task("Open calculator")
        self.tasks.record_tool_result(key, "open_app", True, "Visible", {"kind": "window"}, True)
        self.tasks.set_state(key, "succeeded", verified=True)
        self.tasks.save_procedure(key, [{"tool": "open_app", "arguments": {"target": "calculator"}}],
                                  {"kind": "window"}, approved=True)
        dialog = MemoryCenter(self.notes, self.tasks)
        self.addCleanup(dialog.close)
        dialog.body.setPlainText("Use short replies")
        dialog.save.click()
        self.assertEqual(dialog.notes.count(), 1)
        dialog.body.setPlainText("Use examples")
        dialog.save.click()
        self.assertEqual(len(self.notes.entries()["notes"]), 1)
        dialog.remove.click()
        dialog.cancel_delete.click()
        self.assertEqual(len(self.notes.entries()["notes"]), 1)
        dialog.remove.click()
        dialog.confirm_delete.click()
        dialog.tabs.setCurrentIndex(1)
        dialog.forget.click()
        self.assertTrue(self.tasks.list_tasks())
        dialog.confirm_delete.click()
        self.assertFalse(self.notes.entries()["notes"])
        self.assertFalse(self.tasks.list_tasks())
        self.assertEqual(self.tasks.lookup("Open calculator")["status"], "none")

    def test_retry_only_the_planner_and_record_plan(self):
        tool = {"action": "tool", "tool": "desktop_input", "arguments": {"key": "a"},
                "plan": ["Select field", "Verify result"]}
        decide = Mock(side_effect=[TimeoutError(), tool, {"action": "finish", "summary": "Confirmed"}])
        execute = Mock(return_value=ToolResult(True, True, "Seen", {"kind": "window"}))
        result = run_task("Select field then verify", decide, execute, memory=self.tasks)
        self.assertEqual(result.status, "completed")
        execute.assert_called_once()
        self.assertIn("planner_retry", decide.call_args_list[1].args[0])
        saved = self.tasks.get_task(result.task_id)
        self.assertEqual(saved["checkpoint"]["plan"], tool["plan"])
        self.assertIn("Verify result", task_report(saved))
        self.assertTrue(saved["checkpoint"]["steps"][0]["verified"])
        with self.assertRaises(ValueError):
            self.tasks.reopen(result.task_id)

    def test_resume_never_trusts_saved_evidence_or_repeats_uncertain_writes(self):
        decide = Mock(side_effect=[{"action": "tool", "tool": "desktop_input", "arguments": {"key": "x"}},
                                   RuntimeError("lost connection")])
        execute = Mock(return_value=ToolResult(True, True, "Observed", {"kind": "ui"}))
        result = run_task("Type a letter", decide, execute, memory=self.tasks)
        self.assertEqual(result.status, "unverified")
        self.tasks.reopen(result.task_id)
        finish = {"action": "finish", "summary": "done"}
        resumed = run_task("Type a letter", lambda _: finish, execute, memory=self.tasks, task_id=result.task_id)
        self.assertFalse(resumed.verified)
        self.tasks.reopen(result.task_id)
        retry = lambda _: {"action": "tool", "tool": "desktop_input", "arguments": {"key": "x"}}
        self.assertFalse(run_task("Type a letter", retry, execute, memory=self.tasks, task_id=result.task_id).ok)
        execute.assert_called_once()

    def test_recover_open_app_by_observation_only(self):
        goal = "open notepad"
        execute = Mock(return_value=ToolResult(True, False, "Started"))
        decide = Mock(side_effect=[{"action": "tool", "tool": "open_app", "arguments": {"target": "notepad"}},
                                   RuntimeError("interrupted")])
        result = run_task(goal, decide, execute, memory=self.tasks)
        self.tasks.reopen(result.task_id)
        planner = Mock()
        planner.enabled.return_value = False
        runtime = DesktopRuntime(goal, planner, {})
        with patch("luxai.windows_apps.find_app_window", return_value=101), patch("luxai.windows_apps.launch_installed_app") as launch:
            result = run_task(goal, CloudTaskDecider(runtime), runtime, task_id=result.task_id, memory=self.tasks)
            self.assertTrue(result.verified, result)
            launch.assert_not_called()

    def edit(self):
        path = self.root / "sample.md"
        path.write_bytes(b"Old\r\ntext")
        item = files.load_attachment(path)
        proposal = files.propose_text_edit([item], item.id, "New\ntext")
        return files.apply_text_edit(proposal, confirmed=True)

    def test_history_undo_redo_and_stale_original(self):
        result = self.edit()
        self.assertEqual(result.path.read_bytes(), b"New\r\ntext")
        undo = file_history.prepare_undo(result.backup_path)
        undone = files.apply_text_edit(undo, confirmed=True)
        self.assertEqual(result.path.read_bytes(), b"Old\r\ntext")
        redo = file_history.prepare_undo(undone.backup_path)
        files.apply_text_edit(redo, confirmed=True)
        self.assertEqual(result.path.read_bytes(), b"New\r\ntext")
        original = file_history.prepare_undo(result.backup_path)
        result.path.write_bytes(b"User changed this")
        with self.assertRaises(ValueError):
            files.apply_text_edit(original, confirmed=True)
        with self.assertRaises(ValueError):
            file_history.prepare_undo(result.backup_path)
        self.assertEqual(result.path.read_bytes(), b"User changed this")

    def test_preview_and_history_buttons(self):
        result = self.edit()
        dialog = FileCenter(LocalAgent({}))
        self.addCleanup(dialog.close)
        dialog.list.setCurrentRow(0)
        self.assertTrue(dialog.undo.isEnabled())
        dialog.undo.click()
        self.assertFalse(dialog.preview.isWindow())
        self.assertIs(dialog.views.currentWidget(), dialog.preview)
        dialog.preview.cancel.click()
        self.assertIs(dialog.views.currentWidget(), dialog.overview)
        self.assertEqual(result.path.read_bytes(), b"New\r\ntext")
        dialog.undo.click()
        dialog.preview.apply.click()
        self.assertEqual(result.path.read_bytes(), b"Old\r\ntext")
        self.assertEqual(len(file_context.backups()), 2)
        preview = ChangePreview("Save", "Test", "Old", "<b>New</b>")
        self.addCleanup(preview.close)
        tabs = preview.findChild(QTabWidget)
        self.assertEqual(tabs.count(), 3)
        self.assertIn("+<b>New</b>", tabs.widget(0).toPlainText())
        self.assertTrue(tabs.widget(2).isReadOnly())

    def test_tampered_copy_cannot_replace_the_file(self):
        result = self.edit()
        result.backup_path.write_bytes(b"Other")
        with self.assertRaises(ValueError):
            file_history.prepare_undo(result.backup_path)
        self.assertEqual(result.path.read_bytes(), b"New\r\ntext")

    def test_explicit_memory_commands_only(self):
        from luxai.personal_memory import parse_note
        self.assertEqual(parse_note("Ține minte preferința: Vreau răspunsuri scurte"),
                         ("preference", "Vreau răspunsuri scurte"))
        self.assertEqual(parse_note("Запомни проект: LuxAI"), ("project", "LuxAI"))
        self.assertEqual(parse_note("Remember project Orion"), ("project", "Orion"))
        self.assertIsNone(parse_note("Save project files"))
        self.assertIsNone(parse_note("Explain how to remember project notes"))

    def test_interrupted_write_is_not_automatically_retried(self):
        execute = Mock(side_effect=TimeoutError("unknown effect"))
        decision = {"action": "tool", "tool": "desktop_input", "arguments": {"key": "x"}}
        failed = run_task("Type x", lambda _: decision, execute, memory=self.tasks)
        self.assertFalse(failed.verified)
        execute.assert_called_once()
        self.tasks.forget()
        self.assertEqual(self.tasks.list_tasks(), [])

    def test_cloud_opt_in_changes_planner_cache_scope(self):
        from luxai.online_agent import OnlinePlanner
        planner = OnlinePlanner({"language": "en"})
        planner.notebook = self.notes
        self.notes.save("preference", "Prefer olive green")
        with patch.object(planner, "enabled", return_value=True), patch.object(planner, "_provider", return_value="openai"), \
                patch("luxai.online_agent.get_api_key", return_value="test"), \
                patch.object(planner, "_request", return_value={}) as call, \
                patch.object(planner, "_extract_text", return_value='{"action":"chat","reply":"Hi"}'):
            for cloud in (False, True):
                self.notes.set_cloud(cloud)
                planner.plan("Which colour?")
                self.assertEqual("Prefer olive green" in str(call.call_args), cloud)
