"""End-to-end command regressions, with no live input, file destinations or outbound messages."""
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unicodedata
import unittest
from unittest.mock import Mock, patch

from luxai.command_registry import CommandRegistry, checked_command, phrase_matches
from luxai.file_actions import parse_create_request


class KeyboardTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.registry = CommandRegistry(Path(folder) / "commands.json")

    def test_all_romanian_aliases_resolve_without_diacritics(self):
        entries = self.registry.entries()
        count = 0
        with patch.object(self.registry, "entries", return_value=entries):
            for item in entries:
                for phrase in item["phrases"]:
                    if not re.search("[ăâîșşțţ]", phrase, re.I):
                        continue
                    count += 1
                    plain = "".join(c for c in unicodedata.normalize("NFD", phrase)
                                    if unicodedata.category(c) != "Mn")
                    with self.subTest(phrase=phrase):
                        found = self.registry.match(plain, sensitivity=0)
                        self.assertEqual((found or {}).get("id"), item["id"])
        self.assertGreater(count, 300)

    def test_folding_never_changes_a_saved_phrase_or_chooses_an_ambiguous_action(self):
        base = {"id": "user_keyboard", "title": "Test", "action": "open_app",
                "target": "notepad", "phrases": ["arată fața", "arata fata"]}
        self.assertEqual(checked_command(base)["phrases"], base["phrases"])
        one = dict(base, builtin=False, phrases=["arată fața"], optional_words=["te rog"])
        two = dict(one, id="user_other", phrases=["arată fata"])
        self.assertTrue(phrase_matches(one, "te rog arata faţa"))
        self.assertFalse(phrase_matches(one, "nu arata fata"))
        with patch.object(self.registry, "entries", return_value=[one, two]):
            self.assertEqual(self.registry.match("arată fata")["id"], two["id"])
            self.assertIsNone(self.registry.match("arata fata"))
            self.assertTrue(self.registry.disabled_match("arata fata"))
        with patch.object(self.registry, "entries", return_value=[dict(one, enabled=False)]):
            self.assertIsNone(self.registry.match("arata fata"))
            self.assertTrue(self.registry.disabled_match("arata fata"))


class LiteralTests(unittest.TestCase):
    def test_placement_is_not_taken_from_the_contents(self):
        for head, content, place in (
            ("creează un fișier memo.txt cu textul ", "Caută în Documente", "desktop"),
            ("create file memo.txt with text ", "Look in Downloads", "desktop"),
            ("создай файл memo.txt с текстом ", "Смотри в документах", "desktop"),
            ("create file memo.txt in Downloads with text ", "Read  this on desktop", "downloads"),
            ("creează fișier memo.txt în Documente cu textul ", "Ține minte pe desktop!", "documents"),
            ("create file memo.txt with text ", 'Say "hello"', "desktop"),
        ):
            with self.subTest(head=head):
                plan = parse_create_request(head + content)
                self.assertEqual((plan["target"], plan["location"], plan["content"]), ("memo.txt", place, content))

    def test_paired_quotes_and_unambiguous_trailing_location(self):
        for literal, expected in (("„Salut!”", "Salut!"), ('"hello in Downloads"', "hello in Downloads"),
                                  ("«ABC»", "ABC"), ('"unclosed', '"unclosed')):
            self.assertEqual(parse_create_request("create file a.txt with text " + literal)["content"], expected)
        plan = parse_create_request('create file a.txt with text "Look in Documents" in Downloads')
        self.assertEqual((plan["content"], plan["location"]), ("Look in Documents", "downloads"))


class OutcomeTests(unittest.TestCase):
    def setUp(self):
        from main import MainWindow
        self.window = MainWindow
        self.enterContext(patch("luxai.window_requests.QTimer"))
        self.group = dict(origin={"telegram_chat": 0, "title": "Spotify"}, parts=["next"], answers=[], routes=[])
        self.ctx = dict(text="spotify", messages=["Step one completed."], index=2, steps=[{}, {}])
        self.host = h = SimpleNamespace(
            _command_queue=[self.group], _processing=True, _active_text="spotify", _current_route="test",
            _closed=False, _macro_context=self.ctx, _dispatch_command=Mock(), mic_status=Mock(),
            append_message=Mock(), extensions_runtime=Mock(), cfg={"tts_enabled": False, "language": "ro"},
            confirm_action=Mock(), agent=Mock(last_execution_success=False))
        h._resolved_command = lambda *args: MainWindow._resolved_command(h, *args)

    def assert_failed(self):
        self.assertEqual(self.group["parts"], [])
        self.window._finish_command_group(self.host)
        self.assertFalse(self.host.extensions_runtime.remote_command_finished.call_args.kwargs["ok"])
        self.host.extensions_runtime.pet_event.assert_called_once_with("error")
        self.host.mic_status.setText.assert_called_once_with("Comanda a eșuat.")

    def test_failed_worker_overrides_earlier_success_and_preserves_reason(self):
        self.window._on_macro_step_ready(self.host, 2, False, "Spotify Desktop is closed.", self.ctx)
        self.assertIn("Spotify Desktop is closed.", self.group["answers"][0])
        self.assert_failed()

    def test_failed_direct_command_uses_action_result(self):
        self.host.agent.execute_plan.return_value = "Open Spotify Desktop first."
        self.window._execute_registered(self.host, "spotify", {"action": "open_app", "target": "spotify"})
        self.assert_failed()

    def test_stale_failure_cannot_change_a_later_success(self):
        self.window._on_macro_step_ready(self.host, 2, False, "late", dict(self.ctx))
        self.window._next_macro_step(self.host)
        self.window._finish_command_group(self.host)
        self.assertTrue(self.host.extensions_runtime.remote_command_finished.call_args.kwargs["ok"])
        self.host.extensions_runtime.pet_event.assert_called_once_with("done")
