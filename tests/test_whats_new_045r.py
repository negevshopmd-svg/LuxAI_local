"""0.4.5r: «Что нового» opens inside Jarvis (Настройки → Что нового), like a game's news in Steam.

Reported: the button opened the changelog on GitHub; it should be a page in the app, in all three languages,
looking roughly like Steam's news — without likes, dislikes, comments or sharing. The notes are the ones the
installation has (README_RU/EN/RO.txt); when each version came out and whether it was a big update come from
the git history at release time (luxai/assets/release_dates.json)."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from luxai import whats_new
from luxai.ui_i18n import get_ui_language, set_ui_language

class RelabelTests(unittest.TestCase):
    def test_screenshot_release_does_not_preempt_telegram_confirmation_release(self):
        history = (b"123|2026-12-21|fix: 0.4.7a allow Telegram confirmation\n"
                   b"12aa2fe|2026-12-21|fix: 0.4.7 correct the label\n"
                   b"17b07ec5e3140bbe75eccaa53692fc802066ec63|2026-12-20|feat: 0.4.7a send screenshots\n")
        with mock.patch.object(whats_new.subprocess, "check_output", return_value=history):
            result = whats_new.dates_from_git()
        self.assertEqual(result["0.4.7"], {"date": "2026-12-20", "kind": "feat"})
        self.assertEqual(result["0.4.7a"], {"date": "2026-12-21", "kind": "fix"})


README_RU = """LUXAI LOCAL (JARVIS) 0.4.5r — ОБНОВЛЕНИЕ 2026-12-10

0.4.5r: «Что нового» теперь внутри Jarvis: карточки по версиям,
как новости в Steam.

0.4.5q: Остров снова показывает видео на паузе: другое название давал сам YouTube.

Не номер версии: этот абзац — часть руководства.
0.4.5p: Остров больше не показывает старое видео на паузе из другой вкладки браузера вместо того, что вы смотрите (и ▶ не запустит его по ошибке).
"""


def app():
    return QApplication.instance() or QApplication([])


class NotesTests(unittest.TestCase):
    def root(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "README_RU.txt").write_text(README_RU, encoding="utf-8")
        return folder

    def test_each_version_is_one_note_and_a_blank_line_ends_it(self):
        notes = whats_new.read_notes("ru", self.root())
        self.assertEqual([version for version, _ in notes], ["0.4.5r", "0.4.5q", "0.4.5p"])
        self.assertEqual(notes[0][1], "«Что нового» теперь внутри Jarvis: карточки по версиям, как новости в Steam.")
        self.assertEqual(whats_new.read_notes("en", self.root()), [])  # no README_EN.txt there

    def test_a_short_first_clause_is_the_title(self):
        self.assertEqual(whats_new.split_title("0.4.5q", "Остров снова показывает видео на паузе: другое название."),
                         ("Остров снова показывает видео на паузе", "Другое название."))
        long = "Остров больше не показывает старое видео на паузе из другой вкладки браузера вместо того, что вы смотрите."
        self.assertEqual(whats_new.split_title("0.4.5p", long), ("Jarvis 0.4.5p", long))
        # a version number inside a clause is not a stop: «Jarvis 1.13.»
        self.assertEqual(whats_new.split_title("0.4.5i", "Расширение 1.13 обновлено: перезапустите браузер.")[0],
                         "Расширение 1.13 обновлено")

    def test_dates_and_kind(self):
        dates = {"0.4.5r": {"date": "2026-12-10", "kind": "feat"}, "0.4.5q": {"date": "2026-12-08", "kind": "fix"}}
        items = whats_new.releases("ru", self.root(), dates)
        self.assertEqual([(item.version, item.published, item.major) for item in items[:2]],
                         [("0.4.5r", date(2026, 12, 10), True), ("0.4.5q", date(2026, 12, 8), False)])
        self.assertIsNone(items[2].published)  # unknown: no date shown

    def test_dates_from_the_changelog_for_older_versions(self):
        text = "## 0.4.2n — Update.bat works again (2026-11-19)\n\n## 0.4.2m — no date here\n"
        self.assertEqual(whats_new.dates_from_changelog(text), {"0.4.2n": {"date": "2026-11-19"}})

    def test_days_in_three_languages(self):
        day = date(2026, 12, 10)
        today = date(2026, 12, 11)
        self.assertEqual(whats_new.format_day(day, "ru", today), "чт, 10 декабря")
        self.assertEqual(whats_new.format_day(day, "en", today), "Thu, December 10")
        self.assertEqual(whats_new.format_day(day, "ro", today), "joi, 10 decembrie")
        self.assertEqual(whats_new.format_day(date(2025, 1, 2), "ru", today), "чт, 2 января 2025")
        self.assertEqual(whats_new.format_day(None, "ru"), "")

    def test_the_shipped_files_agree(self):
        dates = json.loads(whats_new.DATES_FILE.read_text(encoding="utf-8"))
        latest = whats_new.read_notes("ru")[0][0]
        self.assertIn(latest, dates)
        for language in ("en", "ro"):
            with self.subTest(language=language):
                self.assertEqual(whats_new.read_notes(language)[0][0], latest)


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app()

    def setUp(self):
        self.addCleanup(set_ui_language, get_ui_language())

    def test_cards_like_steam_news_without_likes_or_comments(self):
        from luxai.ui_whats_new import PAGE_SIZE, WhatsNewView
        set_ui_language("en")
        view = WhatsNewView()
        self.addCleanup(view.deleteLater)
        view.load("en")
        cards = [view.cards.itemAt(i).widget() for i in range(view.cards.count())]
        self.assertEqual(len(cards), min(PAGE_SIZE, len(whats_new.read_notes("en"))))
        texts = [label.text() for label in cards[0].findChildren(QLabel)]
        self.assertTrue(any(text in ("MAJOR UPDATE", "FIXES AND IMPROVEMENTS") for text in texts))
        self.assertIn("PUBLISHED", texts)
        self.assertEqual(cards[0].findChildren(QPushButton), [])  # nothing to like, comment or share
        if not view.more.isHidden():
            view.more.click()
            self.assertGreater(view.cards.count(), len(cards))

    def test_the_settings_button_opens_the_page_inside_jarvis(self):
        from luxai.settings_panel import SettingsPanel
        set_ui_language("ru")
        with mock.patch("sounddevice.query_hostapis", return_value=[{"name": "WASAPI"}]), \
                mock.patch("sounddevice.query_devices", return_value=[]):
            panel = SettingsPanel({}, lambda: None, lambda: None, lambda: None)
        self.addCleanup(panel.close)
        titles = []
        panel.title_changed.connect(titles.append)
        with mock.patch("webbrowser.open") as browser:
            panel.updates.whats_new.click()
        browser.assert_not_called()
        self.assertIs(panel.views.currentWidget(), panel.whats_new_view)
        self.assertEqual(titles, ["Что нового"])
        panel.go_back()
        self.assertIs(panel.views.currentWidget(), panel.main_view)
        self.assertEqual(titles[-1], "")


if __name__ == "__main__":
    unittest.main()
