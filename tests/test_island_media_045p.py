"""0.4.5p: the island no longer shows (and controls) an old video of another browser tab.

Reported (screenshot): watching «Я загрузил ИИ в Скайрим…» on YouTube, the island showed «Мафия в Реальной
Жизни!…», paused at 0:52. Read live on this PC: Chrome gives Windows ONE media session — the tab that last
held the media keys — and kept the paused «Мафия» one after the user went on; the Chrome window's title (its
front tab) was the Skyrim video. A paused browser session whose title is in none of that browser's window
titles is now an old one: the island does not show it, so its ▶ cannot start that video by mistake."""
from __future__ import annotations

import asyncio
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from luxai import status_island as si

CHROME = [("chrome.exe", "(7) Я загрузил ИИ в Скайрим... и вот чот вышло 🤣 - YouTube - Google Chrome"),
          ("Discord.exe", "GhostOX - Discord")]


class StaleSessionTests(unittest.TestCase):
    def test_a_title_in_no_browser_window_is_old(self):
        self.assertTrue(si.stale_browser_session("chrome.exe", "Мафия в Реальной Жизни! Найди Предателя", CHROME))
        self.assertFalse(si.stale_browser_session("chrome.exe", "Я загрузил ИИ в Скайрим... и вот чот вышло", CHROME))

    def test_only_browsers_are_judged(self):
        self.assertFalse(si.stale_browser_session("Spotify.exe", "Some song", CHROME))
        self.assertFalse(si.stale_browser_session("308046B0AF4A39CB", "A Firefox video", CHROME))
        # no window of that browser could be read: nothing is hidden
        self.assertFalse(si.stale_browser_session("MSEdge", "Video", CHROME))
        self.assertFalse(si.stale_browser_session("chrome.exe", "ab", CHROME))  # too short to compare

    def test_punctuation_and_case_do_not_matter(self):
        windows = [("chrome.exe", "LOFI — beats to relax/study to | YouTube - Google Chrome")]
        self.assertFalse(si.stale_browser_session("chrome.exe", "lofi beats to relax study to", windows))


class ReaderTests(unittest.TestCase):
    def reader(self, status, title):
        reader = si.MediaReader(asyncio.new_event_loop())
        self.addCleanup(reader.loop.close)
        props = SimpleNamespace(title=title, artist="ExileShow", album_artist="", thumbnail=None)
        timeline = SimpleNamespace(start_time=timedelta(0), end_time=timedelta(minutes=22),
                                   position=timedelta(seconds=52), last_updated_time=None)
        controls = SimpleNamespace(is_next_enabled=False, is_previous_enabled=False, is_play_pause_toggle_enabled=True)
        session = SimpleNamespace(source_app_user_model_id="chrome.exe",
                                  try_get_media_properties_async=lambda: None,
                                  get_playback_info=lambda: SimpleNamespace(playback_status=status, controls=controls),
                                  get_timeline_properties=lambda: timeline)
        reader.manager = SimpleNamespace(get_current_session=lambda: session)
        reader.available = True
        reader._wait = lambda operation, timeout=2.0: props
        return reader

    def test_a_paused_old_tab_is_not_shown(self):
        with mock.patch.object(si, "_program_window_titles", return_value=CHROME):
            self.assertIsNone(self.reader(5, "Мафия в Реальной Жизни! Найди Предателя").read())

    def test_a_playing_tab_is_shown_even_in_the_background(self):
        with mock.patch.object(si, "_program_window_titles", return_value=CHROME):
            media = self.reader(4, "Мафия в Реальной Жизни! Найди Предателя").read()
        self.assertTrue(media["playing"])

    def test_the_video_on_screen_is_shown_paused_too(self):
        with mock.patch.object(si, "_program_window_titles", return_value=CHROME):
            media = self.reader(5, "Я загрузил ИИ в Скайрим... и вот чот вышло").read()
        self.assertFalse(media["playing"])
        self.assertEqual(media["artist"], "ExileShow")


if __name__ == "__main__":
    unittest.main()
