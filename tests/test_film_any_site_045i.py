"""0.4.5i: film captions in advance on every site, not only YouTube.

Reported: «Prepare ahead» worked only for YouTube. Found live (Edge + the extension on kinogo, whose player runs
in a cinemar.cc iframe): the hook that reads the player's already-loaded audio was registered outside YouTube
only after Jarvis said «captions on», for pages opened from then on — a page opened before (or a fresh browser)
never had it, so the film could only be fetched separately (slow: 13–35 s per 30 s, video included). Extension
1.13 has the hook on every http(s) page and frame from its start; it still sends nothing until Jarvis asks."""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "browser_extension"


class HookEverywhereTests(unittest.TestCase):
    def test_the_hook_is_in_every_page_and_frame_from_its_start(self):
        manifest = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(map(int, manifest["version"].split("."))), (1, 13, 0))
        hook = next(item for item in manifest["content_scripts"] if item["js"] == ["youtube_audio.js"])
        self.assertEqual(hook["matches"], ["http://*/*", "https://*/*"])
        self.assertEqual((hook["all_frames"], hook["run_at"], hook["world"]), (True, "document_start", "MAIN"))

    def test_the_worker_no_longer_registers_it_and_removes_the_old_copy(self):
        background = (EXTENSION / "background.js").read_text(encoding="utf-8")
        self.assertNotIn("registerContentScripts([", background)
        self.assertNotIn("setPlayerHook", background)
        self.assertIn('const OLD_HOOK_ID = "jarvis-buffer-audio"', background)
        self.assertIn("unregisterContentScripts({ ids: [OLD_HOOK_ID] })", background)

    def test_nothing_leaves_the_page_before_jarvis_asks(self):
        hook = (EXTENSION / "youtube_audio.js").read_text(encoding="utf-8")
        self.assertIn("let active = false;", hook)
        self.assertIn("if (!active) return; // kept, not sent", hook)
        self.assertIn("if (!active || !item", hook)  # publish() too

    @unittest.skipIf(shutil.which("node") is None, "Node.js is not installed")
    def test_two_copies_in_one_page_wrap_the_player_once(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "js" / "double_hook_harness.js")],
                                capture_output=True, text=True, timeout=30, check=True)
        state = json.loads(result.stdout)
        self.assertTrue(state["wrapped"])
        self.assertTrue(state["once"])
        self.assertEqual(state["listeners"], 1)
        self.assertFalse(state["visible"])  # not enumerable on the page's window

    def test_the_setting_no_longer_says_youtube_only(self):
        from luxai.extensions_catalog import PLUGINS
        setting = next(item for plugin in PLUGINS if plugin.id == "live_captions"
                       for item in plugin.settings if item.key == "film_ahead")
        texts = [setting.hint[language] for language in ("ru", "en", "ro")]
        for text in texts:
            self.assertIn("kinogo", text)
        self.assertNotIn("Для YouTube готовится", texts[0])


if __name__ == "__main__":
    unittest.main()
