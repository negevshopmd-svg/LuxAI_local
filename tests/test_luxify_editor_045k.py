"""0.4.5k: the «New command» page works like Luxify's.

Reported: make the editor as comfortable as Luxify's (looked at live): actions added at once and
edited right in their row (a point picked on the screen, «change action», drag to reorder), the
«Запуск» pills open cards (hotkey capture, schedule with tabs and the next run, events with a
program list and «не чаще, чем раз в N сек»), the phrase pill turns into the field, the «Дополнительно»
options explained, and leaving with unsaved changes asks first. The events themselves are new too.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta
from unittest import mock

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFocusEvent, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit

from luxai import command_events
from luxai.command_events import happened, needed_probes, validate_event


def app():
    return QApplication.instance() or QApplication([])


class EventRulesTests(unittest.TestCase):
    def test_saved_events_are_checked(self):
        self.assertEqual(validate_event({"type": "app_started", "app": "ChatGPT.exe"}),
                         {"type": "app_started", "app": "chatgpt"})
        self.assertEqual(validate_event({"type": "app_started", "app": "discord"}),
                         {"type": "app_started", "app": "discord"})  # older saves: no cooldown added
        self.assertEqual(validate_event({"type": "user_idle", "minutes": 10, "cooldown": 0}),
                         {"type": "user_idle", "minutes": 10, "cooldown": 0})
        self.assertEqual(validate_event({"type": "battery_low", "cooldown": 20})["percent"], 20)
        for bad in ({"type": "run_script"}, {"type": "app_closed", "app": ""}, {"type": "app_started", "app": "a/b"},
                    {"type": "user_idle", "minutes": 0}, {"type": "battery_low", "percent": 100},
                    {"type": "pc_locked", "cooldown": -1}, {"type": "pc_locked", "cooldown": "20"}):
            with self.subTest(event=bad), self.assertRaises(ValueError):
                validate_event(bad)

    def test_what_each_event_needs_to_read(self):
        self.assertEqual(needed_probes([{"type": "app_closed", "app": "x"}, {"type": "wifi_connected"},
                                        {"type": "jarvis_started"}]), {"processes", "wifi"})

    def test_changes_between_two_looks(self):
        cases = [
            ({"type": "app_started", "app": "chatgpt"}, {"processes": {"a"}}, {"processes": {"a", "chatgpt"}}, True),
            ({"type": "app_started", "app": "chatgpt"}, {"processes": {"chatgpt"}}, {"processes": {"chatgpt"}}, False),
            ({"type": "app_closed", "app": "telegram"}, {"processes": {"telegram"}}, {"processes": set()}, True),
            ({"type": "audio_connected"}, {"audio": (frozenset({"A"}), "A")}, {"audio": (frozenset({"A", "B"}), "A")}, True),
            ({"type": "audio_disconnected"}, {"audio": (frozenset({"A", "B"}), "A")}, {"audio": (frozenset({"A"}), "A")}, True),
            ({"type": "audio_changed"}, {"audio": (frozenset({"A", "B"}), "A")}, {"audio": (frozenset({"A", "B"}), "B")}, True),
            ({"type": "power_connected"}, {"power": (False, 50)}, {"power": (True, 50)}, True),
            ({"type": "power_disconnected"}, {"power": (False, 50)}, {"power": (True, 50)}, False),
            ({"type": "battery_low", "percent": 20}, {"power": (False, 21)}, {"power": (False, 19)}, True),
            ({"type": "battery_low", "percent": 20}, {"power": (False, 19)}, {"power": (False, 18)}, False),
            ({"type": "user_idle", "minutes": 5}, {"idle": 290.0}, {"idle": 301.0}, True),
            ({"type": "user_returned", "minutes": 5}, {"idle": 400.0}, {"idle": 0.5}, True),
            ({"type": "user_returned", "minutes": 5}, {"idle": 30.0}, {"idle": 0.5}, False),
            ({"type": "pc_locked"}, {"lock": False}, {"lock": True}, True),
            ({"type": "pc_unlocked"}, {"lock": True}, {"lock": False}, True),
            ({"type": "internet_lost"}, {"online": True}, {"online": False}, True),
            ({"type": "internet_back"}, {"online": True}, {"online": True}, False),
            ({"type": "wifi_connected"}, {"wifi": False}, {"wifi": True}, True),
            ({"type": "wifi_disconnected"}, {"wifi": None}, {"wifi": False}, False),  # unknown before: nothing
        ]
        for event, before, now, expected in cases:
            with self.subTest(event=event, before=before, now=now):
                self.assertIs(happened(event, before, now), expected)


class EngineTests(unittest.TestCase):
    def engine(self, entries):
        from luxai.command_triggers import CommandTriggerEngine
        registry = mock.Mock()
        registry.entries.return_value = entries
        callback = mock.Mock()
        return CommandTriggerEngine(registry, callback, state_path=None), callback

    @staticmethod
    def command(**fields):
        base = {"id": "user_e", "title": "E", "action": "noop", "target": "", "phrases": [], "voice_enabled": False,
                "steps": [{"action": "noop", "target": "", "location": "desktop"}]}
        base.update(fields)
        return base

    def test_an_event_runs_on_the_change_and_respects_the_pause(self):
        engine, callback = self.engine([self.command(event={"type": "pc_locked", "cooldown": 60})])
        start = datetime(2026, 12, 7, 12, 0, 0)
        moments = iter(range(0, 1000, 10))
        with mock.patch("luxai.command_triggers.time.monotonic", side_effect=lambda: next(moments)):
            engine.poll(start, state={"lock": False})
            engine.poll(start + timedelta(seconds=1), state={"lock": True})
            engine.poll(start + timedelta(seconds=2), state={"lock": False})
            engine.poll(start + timedelta(seconds=3), state={"lock": True})  # 10 s later: inside the 60 s pause
        self.assertEqual(callback.call_count, 1)

    def test_jarvis_started_runs_once(self):
        engine, callback = self.engine([self.command(event={"type": "jarvis_started"})])
        start = datetime(2026, 12, 7, 12, 0, 0)
        for second in range(3):
            engine.poll(start + timedelta(seconds=second), state={})
        self.assertEqual(callback.call_count, 1)

    def test_every_n_minutes(self):
        engine, callback = self.engine([self.command(schedule={"mode": "interval", "minutes": 15})])
        start = datetime(2026, 12, 7, 11, 59, 30)
        for second in range(0, 120, 30):
            engine.poll(start + timedelta(seconds=second))
        self.assertEqual(callback.call_count, 1)  # 12:00 only (12:01 is not a multiple of 15)

    def test_interval_schedule_is_checked(self):
        from luxai.command_triggers import validate_schedule
        self.assertEqual(validate_schedule({"mode": "interval", "minutes": 5}), {"mode": "interval", "minutes": 5})
        for minutes in (0, 1441, "5", True):
            with self.subTest(minutes=minutes), self.assertRaises(ValueError):
                validate_schedule({"mode": "interval", "minutes": minutes})


class CardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app()

    def test_hotkey_card_takes_the_pressed_shortcut(self):
        from luxai.ui_trigger_dialogs import HotkeyDialog, pretty_hotkey
        dialog = HotkeyDialog()
        self.addCleanup(dialog.deleteLater)
        QTest.keyClick(dialog, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        self.assertEqual(dialog.value, "ctrl+alt+a")
        self.assertEqual(dialog.box.text(), "Ctrl + Alt + A")
        self.assertTrue(dialog.done_button.isEnabled())
        QTest.keyClick(dialog, Qt.Key.Key_A)  # a bare letter is refused
        self.assertFalse(dialog.done_button.isEnabled())
        self.assertFalse(dialog.error.isHidden())
        self.assertEqual(pretty_hotkey("win+shift+f5"), "Win + Shift + F5")

    def test_schedule_card_tabs_and_next_run(self):
        from luxai.ui_trigger_dialogs import ScheduleDialog, describe_schedule, next_run
        dialog = ScheduleDialog({"mode": "weekly", "time": "08:30", "weekdays": [0, 1, 2, 3, 4]})
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.tab(), "workdays")
        self.assertEqual(dialog.value(), {"mode": "weekly", "time": "08:30", "weekdays": [0, 1, 2, 3, 4]})
        dialog.tab_buttons["interval"].setChecked(True)
        dialog.minutes.setValue(20)
        self.assertEqual(dialog.value(), {"mode": "interval", "minutes": 20})
        dialog.tab_buttons["weekly"].setChecked(True)
        for button in dialog.day_buttons:
            button.setChecked(False)
        self.assertFalse(dialog.done_button.isEnabled())
        monday = datetime(2026, 12, 7, 10, 0)
        self.assertEqual(next_run({"mode": "daily", "time": "09:00"}, monday), datetime(2026, 12, 8, 9, 0))
        self.assertEqual(next_run({"mode": "weekly", "time": "09:00", "weekdays": [4]}, monday), datetime(2026, 12, 11, 9))
        self.assertEqual(next_run({"mode": "interval", "minutes": 15}, monday), datetime(2026, 12, 7, 10, 15))
        self.assertIsNone(next_run({"mode": "once", "time": "09:00", "date": "2026-12-01"}, monday))
        self.assertEqual(describe_schedule({"mode": "daily", "time": "09:00"}), "каждый день в 09:00")
        self.assertEqual(describe_schedule({"mode": "interval", "minutes": 5}), "каждые 5 мин")

    def test_event_card_gives_a_checked_event(self):
        from luxai.ui_trigger_dialogs import EventDialog
        with mock.patch("luxai.ui_trigger_dialogs.program_windows_list", return_value=[("chatgpt", "ChatGPT")]), \
                mock.patch("luxai.command_events.has_battery", return_value=False):
            dialog = EventDialog()
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.kind(), "app_started")
        self.assertFalse(dialog.done_button.isEnabled())  # no program yet
        dialog.programs.itemClicked.emit(dialog.programs.item(0))
        self.assertEqual(dialog.value(), {"type": "app_started", "app": "chatgpt", "cooldown": 20})
        battery = [dialog.events.item(row) for row in range(dialog.events.count())
                   if dialog.events.item(row).data(0x0100 + 7) == "battery_low"][0]
        self.assertFalse(battery.flags() & Qt.ItemFlag.ItemIsEnabled)  # a desktop PC
        idle = [row for row in range(dialog.events.count()) if dialog.events.item(row).data(0x0100 + 7) == "user_idle"][0]
        dialog.events.setCurrentRow(idle)
        dialog.options.widget(1).spin.setValue(15)
        dialog.cooldown.setValue(0)
        self.assertEqual(dialog.value(), {"type": "user_idle", "minutes": 15, "cooldown": 0})


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app()

    def editor(self, command=None):
        from luxai.ui_command_editor import CommandEditor
        editor = CommandEditor(command)
        self.addCleanup(editor.close)
        return editor

    def test_the_picker_adds_at_once_and_the_row_holds_the_settings(self):
        from luxai.ui_action_picker import ActionPicker
        picker = ActionPicker()
        self.addCleanup(picker.close)
        picker._choose_action("sleep_timer")
        picker._add_selected()
        self.assertEqual(picker.step, {"action": "sleep_timer", "target": "30||pause", "location": "desktop"})
        editor = self.editor()
        editor.title_field.setText("T")
        with mock.patch("luxai.ui_command_editor.ActionPicker") as picker_class:
            picker_class.return_value.exec.return_value = QDialog.DialogCode.Accepted
            picker_class.return_value.step = {"action": "close_program", "target": "", "location": "desktop"}
            editor.add_action()
        self.assertEqual(editor.steps, [{"action": "close_program", "target": "", "location": "desktop"}])
        row = editor._rows[0]
        self.assertTrue(row.property("invalid"))
        self.assertTrue(editor.readiness.text().startswith("Шаг 1:"))
        row.findChild(QLineEdit).setText("Telegram")
        self.assertEqual(editor.steps[0]["target"], "Telegram")
        self.assertFalse(row.property("invalid"))

    def test_rows_change_action_remove_and_reorder(self):
        editor = self.editor()
        editor.steps = [{"action": "press_enter", "target": "", "location": "desktop"},
                        {"action": "wait_ms", "target": "100", "location": "desktop"}]
        editor._refresh_steps()
        with mock.patch("luxai.ui_command_editor.ActionPicker") as picker_class:
            picker_class.return_value.exec.return_value = QDialog.DialogCode.Accepted
            picker_class.return_value.step = {"action": "set_volume", "target": "50", "location": "desktop"}
            editor._rows[0].replace_requested.emit(0)
        self.assertEqual(editor.steps[0]["action"], "set_volume")
        item = editor.actions_list.takeItem(1)
        editor.actions_list.insertItem(0, item)
        editor._rows_moved()
        QApplication.processEvents()
        self.assertEqual([step["action"] for step in editor.steps], ["wait_ms", "set_volume"])
        editor._rows[0].remove_requested.emit(0)
        self.assertEqual([step["action"] for step in editor.steps], ["set_volume"])

    def test_a_point_picked_on_the_screen_fills_the_row(self):
        editor = self.editor()
        editor.steps = [{"action": "mouse_move", "target": "", "location": "desktop"}]
        editor._refresh_steps()
        field = editor._rows[0].findChild(QLineEdit)
        with mock.patch("luxai.ui_trigger_dialogs.pick_point", side_effect=lambda callback, **_: callback(640, 360) or []), \
                mock.patch("luxai.ui_command_editor.QTimer.singleShot", side_effect=lambda _ms, call: call()):
            editor._pick_point(0, field)
        self.assertEqual(editor.steps[0]["target"], "640,360")

    def test_launch_pills_open_cards_and_clear_with_the_cross(self):
        editor = self.editor()
        with mock.patch("luxai.ui_trigger_dialogs.ScheduleDialog") as card:
            card.return_value.exec.return_value = QDialog.DialogCode.Accepted
            card.return_value.value.return_value = {"mode": "interval", "minutes": 30}
            editor.schedule_toggle.click()
        self.assertEqual(editor.get_data()["schedule"], {"mode": "interval", "minutes": 30})
        self.assertEqual(editor.schedule_toggle.text(), "каждые 30 мин   ×")
        with mock.patch("luxai.ui_trigger_dialogs.EventDialog") as card:
            card.return_value.exec.return_value = QDialog.DialogCode.Accepted
            card.return_value.value.return_value = {"type": "app_closed", "app": "chatgpt", "cooldown": 5}
            editor.event_toggle.click()
        self.assertEqual(editor.get_data()["event"], {"type": "app_closed", "app": "chatgpt", "cooldown": 5})
        self.assertEqual(editor.event_toggle.text(), "Закрыта: chatgpt   ×")
        with mock.patch("luxai.ui_trigger_dialogs.HotkeyDialog") as card:
            card.return_value.exec.return_value = QDialog.DialogCode.Rejected
            editor.hotkey_toggle.click()
        self.assertFalse(editor.hotkey_toggle.isChecked())  # cancelled: nothing set
        editor.event_toggle.clear_requested.emit()
        self.assertEqual(editor.get_data()["event"], {})
        self.assertEqual(editor.event_toggle.text(), "+ по событию")

    def test_older_events_reopen_unchanged(self):
        command = {"id": "user_x", "title": "X", "action": "noop", "target": "", "phrases": ["x"],
                   "steps": [{"action": "noop", "target": "", "location": "desktop"}],
                   "event": {"type": "app_started", "app": "discord"}}
        editor = self.editor(command)
        self.assertEqual(editor.get_data()["event"], {"type": "app_started", "app": "discord"})

    def test_leaving_with_changes_asks_first(self):
        from luxai.ui_command_editor import SaveChangesCard
        editor = self.editor()
        with mock.patch("luxai.ui_command_editor.ask_save_changes") as ask:
            editor.request_close()
        ask.assert_not_called()
        self.assertEqual(editor.result(), QDialog.DialogCode.Rejected)
        editor = self.editor()
        editor.title_field.setText("Новая")
        with mock.patch("luxai.ui_command_editor.ask_save_changes", return_value=QDialog.DialogCode.Rejected):
            editor.setResult(-1)
            editor.request_close()
        self.assertEqual(editor.result(), -1)  # «Отмена»: still editing
        with mock.patch("luxai.ui_command_editor.ask_save_changes", return_value=SaveChangesCard.DISCARD):
            editor.request_close()
        self.assertEqual(editor.result(), QDialog.DialogCode.Rejected)

    def test_the_phrase_pill_turns_into_the_field(self):
        editor = self.editor()
        chips = editor.phrase_chips
        self.assertTrue(chips.input.isHidden())
        self.assertFalse(chips.add_button.isHidden())
        chips.add_button.click()
        self.assertFalse(chips.input.isHidden())
        self.assertTrue(chips.add_button.isHidden())
        chips.eventFilter(chips.input, QFocusEvent(QEvent.Type.FocusOut))
        self.assertTrue(chips.input.isHidden())  # empty: back to the pill
        self.assertFalse(chips.add_button.isHidden())

    def test_advanced_options_are_explained_and_open_on_click(self):
        editor = self.editor()
        self.assertFalse(editor.advanced_toggle.isChecked())  # 0.4.5o: closed until the user opens it
        self.assertTrue(editor.advanced_panel.isHidden())
        editor.advanced_toggle.click()
        self.assertFalse(editor.advanced_panel.isHidden())
        texts = [label.text() for label in editor.advanced_panel.findChildren(type(editor.readiness))]
        self.assertIn("Для опасных команд: выключение, удаление", texts)


if __name__ == "__main__":
    unittest.main()
