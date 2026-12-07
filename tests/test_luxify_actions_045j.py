"""0.4.5j: the «Add action» picker like Luxify's — every action it has, drawn over the window.

Reported: the action menu of a new command should look and behave like Luxify's (a card over the
window, not movable, a click beside it closes it), have all of Luxify's actions, and the «New
command» page should look like Luxify's. These tests pin the catalog, the parameter checks, what
the new actions really do (with the mouse / Windows calls mocked), the picker's behaviour and the
«Run command» step of a running macro."""
from __future__ import annotations

import json
import types
import unittest
from unittest import mock

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from luxai.action_catalog import CATALOG, CATEGORIES, NO_TARGET, confirmation_text, validate_step

# Every action of Luxify's picker (by category), named the way Jarvis names it.
LUXIFY = {
    "Запуск": ["Закрыть программу", "Запустить файл или программу", "Открыть программу", "Открыть сайт",
               "Выполнить команду CMD", "Выполнить команду PowerShell"],
    "Клавиши": ["Ввести текст", "Нажать клавишу или сочетание", "Нажать Enter", "Сохранить (Ctrl+S)"],
    "Мышь": ["Двойной клик", "Зажать левую кнопку", "Зажать правую кнопку", "Клик колесом", "Левый клик",
             "Переместить курсор в координаты", "Перетащить из точки в точку", "Перетащить от текущей точки",
             "Правый клик", "Правый клик несколько раз", "Прокрутить вверх", "Прокрутить вниз",
             "Прокрутить колесо", "Сдвинуть курсор", "Сдвинуть курсор вверх", "Сдвинуть курсор влево",
             "Сдвинуть курсор вниз", "Сдвинуть курсор вправо"],
    "Экран": ["Нажать по тексту", "Ввести в поле", "Двойное нажатие по тексту", "Правый клик по тексту",
              "Навести курсор на текст", "Ждать появления текста", "Ждать исчезновения текста",
              "Переключиться на окно"],
    "Программа": ["Запустить команду", "Пауза в миллисекундах", "Пауза в минутах", "Пауза в секундах",
                  "Свернуть Jarvis в трей"],
    "Звук": ["Воспроизвести MP3", "Воспроизвести WAV", "Громкость приложения", "Произнести женским голосом",
             "Произнести мужским голосом", "Сказать время"],
    "Система": ["Включить монитор", "Выключить монитор", "Заблокировать экран", "Отменить таймер сна",
                "Расставить окна", "Спящий режим", "Таймер сна", "Увеличить громкость", "Уменьшить громкость",
                "Установить громкость", "Выключить компьютер", "Перезагрузить компьютер"],
}


def app():
    return QApplication.instance() or QApplication([])


class CatalogTests(unittest.TestCase):
    def test_every_luxify_action_is_in_its_category(self):
        by_title = {item["title"]: item for item in CATALOG.values()}
        for category, titles in LUXIFY.items():
            for title in titles:
                with self.subTest(title=title):
                    self.assertIn(title, by_title)
                    self.assertEqual(by_title[title]["category"], category)
                    self.assertTrue(by_title[title]["available"])
        self.assertEqual([name for name, _ in CATEGORIES][:9], ["Все действия", "Запуск", "Клавиши", "Мышь", "Экран",
                                                                 "Программа", "Озвучка", "Звук", "Система"])

    def test_every_icon_exists_and_only_system_changers_have_the_badge(self):
        from luxai.icons import _svg
        for item in CATALOG.values():
            with self.subTest(action=item["id"]):
                self.assertTrue(_svg(item["icon"]))
        self.assertEqual({key for key, item in CATALOG.items() if item["system"]},
                         {"run_cmd", "run_powershell", "shutdown_pc", "restart_pc"})

    def test_every_action_has_a_validator_or_needs_no_target(self):
        from luxai.action_catalog import _VALIDATORS
        for action in CATALOG:
            with self.subTest(action=action):
                self.assertTrue(action in _VALIDATORS or action in NO_TARGET)

    def test_parameters_are_checked(self):
        good = {
            "mouse_drag": (" 400, 300 > 900,300", "400,300>900,300"),
            "mouse_drag_by": ("200,−50", "200,-50"),
            "mouse_move_by": ("-5,0", "-5,0"),
            "mouse_move_left": ("120", "120"),
            "mouse_scroll_down": ("4", "4"),
            "mouse_right_click_times": ("3", "3"),
            "wait_ms": ("250", "250"),
            "set_volume": ("0", "0"),
            "volume_up": ("", ""),
            "volume_down": ("15", "15"),
            "ui_click_text": ("  Сохранить  ", "Сохранить"),
            "ui_type_field": ("Поиск|| котики ", "Поиск||котики"),
            "ui_wait_text": ("Загрузка", "Загрузка||30"),
            "ui_wait_gone": ("Загрузка||5", "Загрузка||5"),
            "switch_window": ("Telegram", "Telegram"),
            "run_command": ("user_abc123", "user_abc123"),
            "sleep_timer": ("45||shutdown", "45||shutdown"),
            "open_program": ("Telegram", "Telegram"),
            "close_program": ("discord", "discord"),
        }
        for action, (raw, expected) in good.items():
            with self.subTest(action=action):
                self.assertEqual(validate_step({"action": action, "target": raw})["target"], expected)
        bad = {
            "mouse_drag": ["400,300", "1,2>3", "99999,1>2,3"], "mouse_drag_by": ["0,0", "a,b"],
            "mouse_move_up": ["0", "6000", "-3"], "mouse_scroll_up": ["0", "51"], "wait_ms": ["5", "60001"],
            "mouse_right_click_times": ["1", "21"], "set_volume": ["101", "-1"], "volume_up": ["0"],
            "ui_click_text": ["", "a||b", "x" * 121, "\x07"], "ui_type_field": ["Поиск", "Поиск||"],
            "ui_wait_text": ["Загрузка||0", "Загрузка||301"], "run_command": ["", "../x", "a b"],
            "sleep_timer": ["0||pause", "30||explode", "721||mute"],
            "open_program": ["C:\\Windows\\cmd.exe", "powershell", "x.bat"], "close_program": [""],
            "arrange_windows": ["", "[]", "not json", json.dumps([{"exe": "notepad", "rect": [0, 0, 100, 100]}])],
        }
        for action, values in bad.items():
            for value in values:
                with self.subTest(action=action, value=value):
                    with self.assertRaises(ValueError):
                        validate_step({"action": action, "target": value})

    def test_shutdown_restart_and_long_sleep_timers_ask_first(self):
        self.assertIn("Выключить", confirmation_text({"action": "shutdown_pc"}))
        self.assertIn("Перезагрузить", confirmation_text({"action": "restart_pc"}))
        self.assertIn("выключит", confirmation_text({"action": "sleep_timer", "target": "30||shutdown"}))
        self.assertIn("сон", confirmation_text({"action": "sleep_timer", "target": "30||sleep"}))
        self.assertEqual(confirmation_text({"action": "sleep_timer", "target": "30||pause"}), "")
        self.assertEqual(confirmation_text({"action": "mouse_click"}), "")


class LayoutTests(unittest.TestCase):
    ENTRY = {"exe": "C:\\Program Files\\App\\app.exe", "rect": [10, 20, 800, 600], "state": "max", "title": "App"}

    def test_a_layout_is_stored_compact_and_checked(self):
        from luxai.window_layout import canonical_layout
        text = validate_step({"action": "arrange_windows", "target": json.dumps([self.ENTRY])})["target"]
        self.assertEqual(json.loads(text), [self.ENTRY])
        self.assertEqual(text, canonical_layout(text))
        for broken in ({**self.ENTRY, "rect": [0, 0, 10, 10]}, {**self.ENTRY, "state": "fullscreen"},
                       {**self.ENTRY, "exe": "relative\\app.exe"}, {**self.ENTRY, "exe": "C:\\x\\app.dll"}):
            with self.subTest(entry=broken), self.assertRaises(ValueError):
                canonical_layout([broken])
        with self.assertRaises(ValueError):
            canonical_layout([self.ENTRY] * 17)

    def test_two_windows_of_one_program_take_two_windows_title_first(self):
        from luxai import window_layout
        first = {**self.ENTRY, "title": "Second"}
        second = {**self.ENTRY, "title": "First"}
        titles = {101: "First", 102: "Second"}
        with mock.patch("luxai.window_tools.window_title", side_effect=lambda hwnd: titles[hwnd]):
            pairs = window_layout._match([first, second], {self.ENTRY["exe"].casefold(): [101, 102]})
        self.assertEqual([hwnd for _entry, hwnd in pairs], [102, 101])
        pairs = window_layout._match([first, second, self.ENTRY], {self.ENTRY["exe"].casefold(): [101]})
        self.assertEqual(sum(1 for _entry, hwnd in pairs if hwnd), 1)

    def test_missing_programs_are_started_once_and_windows_placed(self):
        from luxai import window_layout
        layout = json.dumps([self.ENTRY, {**self.ENTRY, "exe": "C:\\Other\\other.exe", "title": "Other"}])
        found = [{}, {self.ENTRY["exe"].casefold(): [7]}]
        with mock.patch.object(window_layout, "_windows_by_program", side_effect=lambda: found[-1]), \
                mock.patch.object(window_layout, "_launch", return_value=True) as launch, \
                mock.patch.object(window_layout, "_place", return_value=True) as place, \
                mock.patch.object(window_layout.time, "sleep"), \
                mock.patch.object(window_layout.sys, "platform", "win32"), \
                mock.patch("luxai.window_tools.window_title", return_value="App"):
            message = window_layout.apply_layout(layout, wait=0)
        launch.assert_called_once_with("C:\\Other\\other.exe")
        place.assert_called_once()
        self.assertIn("1 из 2", message)
        self.assertIn("other.exe", message)


class ExecutorTests(unittest.TestCase):
    def run_step(self, step, gui):
        from luxai import desktop_actions
        with mock.patch.object(desktop_actions.sys, "platform", "win32"), \
                mock.patch.dict("sys.modules", {"pyautogui": gui}):
            return desktop_actions.execute_desktop_step(step)

    def gui(self):
        gui = mock.Mock()
        gui.onScreen.return_value = True
        gui.position.return_value = (500, 400)
        return gui

    def test_the_wheel_turns_whole_notches(self):
        # pyautogui.scroll() sends raw wheel units on Windows: 3 used to be 3/120 of a notch (no scroll).
        for action, target, expected in (("mouse_scroll", "3", 360), ("mouse_scroll", "-2", -240),
                                         ("mouse_scroll_up", "4", 480), ("mouse_scroll_down", "4", -480)):
            gui = self.gui()
            self.run_step({"action": action, "target": target}, gui)
            gui.scroll.assert_called_once_with(expected)

    def test_drags_and_moves(self):
        gui = self.gui()
        self.run_step({"action": "mouse_drag", "target": "10,20>300,40"}, gui)
        gui.moveTo.assert_called_once_with(10, 20, duration=0.12)
        gui.dragTo.assert_called_once_with(300, 40, duration=0.45, button="left")
        gui = self.gui()
        self.run_step({"action": "mouse_drag_by", "target": "-50,25"}, gui)
        gui.dragRel.assert_called_once_with(-50, 25, duration=0.45, button="left")
        for action, expected in (("mouse_move_up", (0, -80)), ("mouse_move_down", (0, 80)),
                                 ("mouse_move_left", (-80, 0)), ("mouse_move_right", (80, 0))):
            gui = self.gui()
            self.run_step({"action": action, "target": "80"}, gui)
            gui.moveRel.assert_called_once_with(*expected, duration=0.12)
        gui = self.gui()
        gui.onScreen.return_value = False
        with self.assertRaises(ValueError):
            self.run_step({"action": "mouse_move_by", "target": "9000,0"}, gui)
        gui.moveRel.assert_not_called()

    def test_right_click_several_times(self):
        gui = self.gui()
        self.run_step({"action": "mouse_right_click_times", "target": "3"}, gui)
        gui.click.assert_called_once_with(button="right", clicks=3, interval=0.15)

    def test_volume_by_percent_reads_and_sets_windows_volume(self):
        from luxai import desktop_actions
        levels = []

        def volume(value=None):
            if value is not None:
                levels.append(value)
                return value
            return 95

        with mock.patch("luxai.windows_volume.windows_volume", side_effect=volume):
            self.assertIn("100%", self.run_step({"action": "volume_up", "target": "10"}, self.gui()))
            self.assertIn("85%", self.run_step({"action": "volume_down", "target": "10"}, self.gui()))
            self.assertIn("30%", self.run_step({"action": "set_volume", "target": "30"}, self.gui()))
        self.assertEqual(levels, [100, 85, 30])
        gui = self.gui()
        self.run_step({"action": "volume_up", "target": ""}, gui)  # an older saved step: two key presses
        gui.press.assert_called_once_with("volumeup", presses=2, interval=0.05)
        del desktop_actions

    def test_shutdown_goes_through_windows_shutdown_with_a_delay(self):
        from luxai import desktop_actions
        with mock.patch.object(desktop_actions.subprocess, "run",
                               return_value=types.SimpleNamespace(returncode=0)) as run:
            self.run_step({"action": "restart_pc"}, self.gui())
        self.assertEqual(run.call_args.args[0], ["shutdown.exe", "/r", "/t", "5"])

    def test_screen_actions_use_the_found_caption(self):
        from luxai import screen_text
        gui = self.gui()
        element = mock.Mock()
        with mock.patch.object(screen_text, "find_element", return_value=(5, element, (100, 200, 140, 220))), \
                mock.patch("luxai.window_tools.bring_to_front", return_value=True), \
                mock.patch.object(screen_text, "_gui", return_value=gui):
            self.run_step({"action": "ui_right_click_text", "target": "Файл"}, gui)
            gui.click.assert_called_once_with(120, 210, clicks=1, interval=0.12, button="right")
            gui.reset_mock()
            self.run_step({"action": "ui_double_click_text", "target": "Файл"}, gui)
            gui.click.assert_called_once_with(120, 210, clicks=2, interval=0.12, button="left")
        with mock.patch.object(screen_text, "find_element", return_value=None):
            with self.assertRaises(LookupError):
                self.run_step({"action": "ui_click_text", "target": "Нет такой"}, gui)

    def test_waiting_for_a_caption_polls_until_it_changes_or_times_out(self):
        from luxai import screen_text
        seen = iter([None, None, (1, object(), (0, 0, 9, 9))])
        with mock.patch.object(screen_text, "find_element", side_effect=lambda label: next(seen)), \
                mock.patch.object(screen_text.time, "sleep"):
            self.assertIn("появилась", screen_text.wait_for_text("Готово||5", present=True))
        clock = iter(range(0, 100, 3))
        with mock.patch.object(screen_text, "find_element", return_value=(1, object(), (0, 0, 9, 9))), \
                mock.patch.object(screen_text.time, "sleep"), \
                mock.patch.object(screen_text.time, "monotonic", side_effect=lambda: next(clock)):
            with self.assertRaises(TimeoutError):
                screen_text.wait_for_text("Загрузка||5", present=False)


class SleepTimerTests(unittest.TestCase):
    def test_one_timer_at_a_time_and_cancel(self):
        from luxai import sleep_timer
        created = []

        class FakeTimer:
            def __init__(self, seconds, function, args=()):
                self.seconds, self.function, self.args, self.cancelled = seconds, function, args, False
                self.daemon = False
                created.append(self)

            def start(self):
                pass

            def cancel(self):
                self.cancelled = True

        with mock.patch.object(sleep_timer.threading, "Timer", FakeTimer):
            self.assertIn("10 мин", sleep_timer.start("10||mute"))
            sleep_timer.start("20||lock")
            self.assertTrue(created[0].cancelled)
            self.assertEqual((created[1].seconds, created[1].args), (1200, ("lock",)))
            self.assertGreater(sleep_timer.remaining_seconds(), 0)
            self.assertEqual(sleep_timer.cancel(), "Таймер сна отменён.")
            self.assertTrue(created[1].cancelled)
            self.assertEqual(sleep_timer.cancel(), "Таймер сна не был запущен.")


class PickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app()

    def host(self):
        host = QWidget()
        host.resize(1100, 720)
        host.show()
        self.addCleanup(host.close)
        return host

    @staticmethod
    def press(widget, point):
        event = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(point), QPointF(widget.mapToGlobal(point)),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        widget.mousePressEvent(event)

    def test_the_picker_covers_the_window_and_a_click_beside_the_card_closes_it(self):
        from luxai.ui_action_picker import ActionPicker
        host = self.host()
        picker = ActionPicker(host)
        picker.show()
        QApplication.processEvents()
        self.assertEqual(picker.geometry(), host.geometry())
        self.assertTrue(picker.card.geometry().center().x() - host.width() // 2 in range(-2, 3))
        before = picker.pos()
        self.press(picker, picker.card.geometry().topLeft() + QPoint(30, 20))  # the header: no dragging
        QApplication.processEvents()
        self.assertEqual(picker.pos(), before)
        self.assertTrue(picker.isVisible())
        self.press(picker, QPoint(5, 5))
        self.assertEqual(picker.result(), QDialog.DialogCode.Rejected)
        self.assertFalse(picker.isVisible())

    def test_search_looks_in_every_category(self):
        from luxai.ui_action_picker import ActionPicker
        picker = ActionPicker()
        self.addCleanup(picker.close)
        picker.category_list.setCurrentRow(2)  # Клавиши
        picker.search.setText("таймер")
        self.assertEqual(set(picker._buttons), {"sleep_timer", "sleep_timer_cancel"})

    def test_every_action_has_a_settings_card_that_reads_back(self):
        from luxai.ui_action_picker import ActionOptionsDialog
        for action in CATALOG:
            with self.subTest(action=action):
                dialog = ActionOptionsDialog(action)
                self.assertEqual(dialog.windowTitle(), "Настроить действие")
                self.assertIsInstance(dialog._read(), str)
                dialog.close()

    def test_settings_cards_build_the_saved_target(self):
        from luxai.ui_action_picker import ActionOptionsDialog
        cases = (
            ("mouse_drag", lambda d: (d.target.setText("1,2"), d.extra.setText("30,40")), "1,2>30,40"),
            ("ui_type_field", lambda d: (d.target.setText("Поиск"), d.extra.setText("кот")), "Поиск||кот"),
            ("ui_wait_gone", lambda d: (d.target.setText("Загрузка"), d.extra.setValue(12)), "Загрузка||12"),
            ("sleep_timer", lambda d: (d.target.setValue(90), d.extra.setCurrentIndex(4)), "90||shutdown"),
            ("wait_ms", lambda d: d.target.setValue(750), "750"),
            ("open_program", lambda d: d.target.setText("Telegram"), "Telegram"),
        )
        for action, fill, expected in cases:
            with self.subTest(action=action):
                dialog = ActionOptionsDialog(action)
                fill(dialog)
                dialog._accept()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
                self.assertEqual(dialog.data["target"], expected)

    def test_editing_a_saved_step_shows_its_values(self):
        from luxai.ui_action_picker import ActionOptionsDialog
        dialog = ActionOptionsDialog("sleep_timer", {"action": "sleep_timer", "target": "15||lock"})
        self.assertEqual((dialog.target.value(), dialog.extra.currentData()), (15, "lock"))
        dialog = ActionOptionsDialog("mouse_drag", {"action": "mouse_drag", "target": "1,2>3,4"})
        self.assertEqual((dialog.target.text(), dialog.extra.text()), ("1,2", "3,4"))


class EditorLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app()

    def test_luxify_layout_pieces(self):
        from luxai.ui_command_editor import CommandEditor
        editor = CommandEditor()
        self.addCleanup(editor.close)
        self.assertEqual(editor.title_field.placeholderText(), "Введите название команды")
        self.assertFalse(editor.phrase_field.isVisible())  # only the «+ Добавить фразу» pill at first
        self.assertEqual([editor.voice_enabled.text(), editor.hotkey_toggle.text()], ["голосом", "+ клавиша"])
        self.assertEqual(editor.action_count.text(), "Нет действий")
        self.assertEqual(editor.phrase_count.text(), "Нет фраз — команду не сказать")
        self.assertEqual(editor.advanced_summary.text(), "включено: связка")
        self.assertEqual(editor.path_label.text(), "Мои команды  →  новая команда")
        editor.title_field.setText("Открыть телеграм")
        self.assertEqual(editor.path_label.text(), "Мои команды  →  Открыть телеграм")
        self.assertEqual(editor.save_button.text(), "Сохранить")
        self.assertTrue(editor.empty_hint.isVisibleTo(editor))


class RunCommandStepTests(unittest.TestCase):
    def fake(self, entries):
        from main import MainWindow
        fake = types.SimpleNamespace(
            command_registry=types.SimpleNamespace(entries=lambda: entries),
            mic_status=mock.Mock(), _schedule_macro_step=mock.Mock(), _finish_visual_macro=mock.Mock(),
            MAX_COMMAND_EXPANSIONS=MainWindow.MAX_COMMAND_EXPANSIONS,
        )
        return fake, MainWindow._insert_command_steps

    def test_the_other_commands_steps_run_next(self):
        other = {"id": "user_b", "title": "B", "enabled": True,
                 "steps": [{"action": "wait_ms", "target": "100"}, {"action": "press_enter"}]}
        fake, insert = self.fake([other])
        ctx = {"index": 1, "messages": [], "steps": [{"action": "run_command", "target": "user_b"},
                                                     {"action": "noop", "target": "", "location": "desktop"}]}
        insert(fake, ctx["steps"][0], ctx)
        self.assertEqual([step["action"] for step in ctx["steps"]], ["run_command", "wait_ms", "press_enter", "noop"])
        fake._schedule_macro_step.assert_called_once_with(0, ctx)

    def test_a_command_calling_itself_stops(self):
        me = {"id": "user_a", "title": "A", "enabled": True, "steps": [{"action": "run_command", "target": "user_a"}]}
        fake, insert = self.fake([me])
        ctx = {"index": 1, "messages": [], "steps": [{"action": "run_command", "target": "user_a"}]}
        for _ in range(fake.MAX_COMMAND_EXPANSIONS):
            insert(fake, ctx["steps"][ctx["index"] - 1], ctx)
            ctx["index"] += 1
        fake._finish_visual_macro.assert_not_called()
        insert(fake, ctx["steps"][ctx["index"] - 1], ctx)
        fake._finish_visual_macro.assert_called_once()
        self.assertIn("по кругу", ctx["messages"][-1])

    def test_a_deleted_or_disabled_command_stops_with_a_message(self):
        fake, insert = self.fake([{"id": "user_off", "title": "Off", "enabled": False, "steps": []}])
        for target, text in (("user_gone", "не найдена"), ("user_off", "выключена")):
            ctx = {"index": 1, "messages": [], "steps": [{"action": "run_command", "target": target}]}
            insert(fake, ctx["steps"][0], ctx)
            self.assertIn(text, ctx["messages"][-1])


if __name__ == "__main__":
    unittest.main()
