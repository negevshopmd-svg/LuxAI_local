"""0.4.5q: the island shows the video's own session even when YouTube gives it another title on the page.

0.4.5p hid a PAUSED browser session whose title was in no browser window title, taking it for an old tab.
Reported back (screenshot): it was the SAME video — 0:51 / 22:42 on the page, 0:52 / 22:42 on the island,
the same channel — YouTube gave its player (what Windows sees) the title «Мафия в Реальной Жизни!…» and the
page «Я загрузил ИИ в Скайрим…» (a title test / translation). Titles cannot tell tabs apart, so the island
again shows the session Windows reports, paused or not."""
from __future__ import annotations

import asyncio
import unittest
from datetime import timedelta
from types import SimpleNamespace

from luxai import status_island as si


class SameVideoTwoTitlesTests(unittest.TestCase):
    def reader(self, status, title):
        reader = si.MediaReader(asyncio.new_event_loop())
        self.addCleanup(reader.loop.close)
        props = SimpleNamespace(title=title, artist="ExileShow", album_artist="", thumbnail=None)
        timeline = SimpleNamespace(start_time=timedelta(0), end_time=timedelta(minutes=22, seconds=42),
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

    def test_a_paused_video_with_its_player_title_is_still_shown(self):
        media = self.reader(5, "Мафия в Реальной Жизни! Найди Предателя").read()
        self.assertIsNotNone(media)
        self.assertFalse(media["playing"])
        self.assertEqual(round(media["duration"]), 22 * 60 + 42)

    def test_no_window_title_check_is_left(self):
        self.assertFalse(hasattr(si, "stale_browser_session"))


if __name__ == "__main__":
    unittest.main()
