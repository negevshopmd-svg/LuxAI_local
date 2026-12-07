"""0.4.5m: the «Запуск по расписанию» card — date, calendar, tabs, header.

Reported (crops): «Один раз» showed 01.01.2000 («Это время уже прошло»), the date field was a black box with
the system's green frame, the month popup had a green header and red weekends, «Каждые N минут» and
«Каждый день» were cut, and the title stood apart from its explanation."""
from __future__ import annotations

import unittest
from datetime import datetime
from unittest import mock

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtWidgets import QApplication, QLineEdit


class ScheduleCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def card(self, schedule, now=datetime(2026, 12, 7, 22, 30)):
        from luxai import ui_trigger_dialogs
        with mock.patch.object(ui_trigger_dialogs, "datetime", wraps=datetime) as clock:
            clock.now.return_value = now
            dialog = ui_trigger_dialogs.ScheduleDialog(schedule)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_without_a_saved_date_it_is_today_or_tomorrow(self):
        late = self.card({"mode": "daily", "time": "09:00"}, now=datetime(2026, 12, 7, 22, 30))
        self.assertEqual(late.date.date(), QDate.currentDate().addDays(1))  # 09:00 has passed at 22:30
        early = self.card({"mode": "daily", "time": "09:00"}, now=datetime(2026, 12, 7, 8, 0))
        self.assertEqual(early.date.date(), QDate.currentDate())
        saved = self.card({"mode": "once", "time": "10:00", "date": "2027-01-15"})
        self.assertEqual(saved.date.date(), QDate(2027, 1, 15))

    def test_a_once_in_the_past_cannot_be_saved(self):
        dialog = self.card({"mode": "once", "time": "09:00", "date": "2027-01-15"})
        self.assertTrue(dialog.done_button.isEnabled())
        dialog.date.setMinimumDate(QDate(2000, 1, 1))
        dialog.date.setDate(QDate(2020, 1, 1))
        self.assertFalse(dialog.done_button.isEnabled())
        self.assertIn("прошло", dialog.next_label.text())

    def test_the_month_popup(self):
        dialog = self.card({"mode": "daily", "time": "09:00"})
        calendar = dialog.date.calendarWidget()
        self.assertEqual(calendar.firstDayOfWeek(), Qt.DayOfWeek.Monday)
        self.assertEqual(calendar.verticalHeaderFormat(), calendar.VerticalHeaderFormat.NoVerticalHeader)
        weekend = calendar.weekdayTextFormat(Qt.DayOfWeek.Sunday).foreground().color()
        self.assertNotEqual(weekend, QColor(Qt.GlobalColor.red))
        self.assertEqual(dialog.date.minimumDate(), QDate.currentDate())

    def test_tabs_are_never_narrower_than_their_text(self):
        dialog = self.card({"mode": "daily", "time": "09:00"})
        for button in dialog.tab_buttons.values():
            bold = button.font()
            bold.setBold(True)
            with self.subTest(tab=button.text()):
                self.assertGreater(button.minimumWidth(), QFontMetrics(bold).horizontalAdvance(button.text()))

    def test_number_and_time_fields_keep_their_text_off_the_edge(self):
        dialog = self.card({"mode": "daily", "time": "09:00"})
        dialog.show()
        self.app.processEvents()
        for field in (dialog.time, dialog.minutes, dialog.date):
            with self.subTest(field=type(field).__name__):
                self.assertGreaterEqual(field.findChild(QLineEdit).textMargins().left(), 6)
        dialog.close()

    def test_the_title_and_its_explanation_stay_together(self):
        dialog = self.card({"mode": "daily", "time": "09:00"})
        dialog.show()
        self.app.processEvents()
        from PySide6.QtWidgets import QLabel
        title = dialog.card.findChild(QLabel, "PickerTitle")
        subtitle = next(label for label in dialog.card.findChildren(QLabel, "PickerSubtitle")
                        if label.text().startswith("Команда запустится"))
        self.assertLessEqual(subtitle.geometry().top() - title.geometry().bottom(), 8)
        dialog.close()


if __name__ == "__main__":
    unittest.main()
