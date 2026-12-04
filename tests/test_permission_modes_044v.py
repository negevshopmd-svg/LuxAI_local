"""0.4.4v: the chat's permission picker (ask / confirm for me / full access) and how confirm_action follows it."""
from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class ModeRulesTests(unittest.TestCase):
    def test_an_old_config_keeps_its_meaning(self):
        from luxai.ui_permissions import permission_mode
        self.assertEqual(permission_mode({}), "auto")
        self.assertEqual(permission_mode({"confirm_all_actions": True}), "ask")
        self.assertEqual(permission_mode({"confirm_all_actions": "yes"}), "auto")
        self.assertEqual(permission_mode({"permission_mode": "full", "confirm_all_actions": True}), "full")
        self.assertEqual(permission_mode({"permission_mode": "everything"}), "auto")
        self.assertEqual(permission_mode(None), "auto")

    def test_who_asks_in_each_mode(self):
        from luxai.ui_permissions import needs_confirmation as ask
        for risky, force in ((False, False), (True, False), (False, True)):
            self.assertTrue(ask("ask", risky=risky, force=force, remote=False))
            self.assertFalse(ask("full", risky=risky, force=force, remote=False))
        self.assertFalse(ask("auto", risky=False, force=False, remote=False))
        self.assertTrue(ask("auto", risky=True, force=False, remote=False))
        self.assertTrue(ask("auto", risky=False, force=True, remote=False))
        # a Telegram command under full access still asks on the PC for ⚠ steps (as PC Control promises)
        self.assertTrue(ask("full", risky=True, force=False, remote=True))
        self.assertFalse(ask("full", risky=False, force=False, remote=True))

    def test_the_settings_toggle_and_the_picker_agree(self):
        from luxai.ui_permissions import mode_after_settings
        self.assertEqual(mode_after_settings("auto", True), "ask")
        self.assertEqual(mode_after_settings("full", True), "ask")
        self.assertEqual(mode_after_settings("ask", False), "auto")
        self.assertEqual(mode_after_settings("full", False), "full")  # saving other settings keeps full access
        self.assertEqual(mode_after_settings("auto", False), "auto")

    def test_the_chat_note_names_the_action(self):
        from luxai.ui_permissions import ran_without_asking
        note = ran_without_asking("⚠ Golește\n  Coșul de reciclare?", "ro")
        self.assertTrue(note.startswith("Acces complet"))
        self.assertTrue(note.endswith("Golește Coșul de reciclare?"))
        self.assertNotIn("⚠", note)
        self.assertLess(len(ran_without_asking("x" * 5000, "en")), 400)

    def test_a_wrong_mode_in_config_is_dropped(self):
        from luxai.config_schema import validate_config
        data = {"permission_mode": "root"}
        self.assertIn("permission_mode", validate_config(data))
        self.assertNotIn("permission_mode", data)
        good = {"permission_mode": "full"}
        self.assertEqual(validate_config(good), [])


class PickerTests(unittest.TestCase):
    def setUp(self):
        qt_app()

    def host(self):
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        from luxai import ui_permissions as up
        window = QWidget()
        window.resize(900, 640)
        button = up.PermissionButton("auto", window)
        QVBoxLayout(window).addWidget(button)
        window.show()
        self.addCleanup(window.close)
        return window, button

    def overlay(self, window):
        from luxai import ui_permissions as up
        found = window.findChildren(up.FullAccessOverlay)
        return found[-1] if found else None

    def test_full_access_needs_the_card_inside_the_window(self):
        window, button = self.host()
        changes = []
        button.mode_changed.connect(changes.append)
        button._choose("full")
        card = self.overlay(window)
        self.assertIsNotNone(card)  # drawn INSIDE the window: no separate window to drag
        self.assertIs(card.parentWidget(), window)
        self.assertFalse(card.isWindow())
        self.assertEqual(card.geometry(), window.rect())
        self.assertTrue(card.cancel_button.hasFocus() or not card.isActiveWindow())
        self.assertEqual((button.mode, changes), ("auto", []))  # nothing changes before Confirm
        card.cancel_button.click()
        self.assertEqual((button.mode, changes), ("auto", []))
        button._choose("full")
        self.overlay(window).confirm_button.click()
        self.assertEqual((button.mode, changes), ("full", ["full"]))
        self.assertTrue(button.property("full"))
        button._choose("ask")  # a safer mode needs no card
        self.assertEqual(changes, ["full", "ask"])

    def test_a_click_beside_the_card_or_esc_closes_it(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        window, button = self.host()
        button._choose("full")
        card = self.overlay(window)
        answers = []
        card.finished.connect(answers.append)
        QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
        self.assertEqual(answers, [False])
        self.assertEqual(button.mode, "auto")
        button._choose("full")
        card = self.overlay(window)
        card.finished.connect(answers.append)
        QTest.mouseClick(card.card, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))  # on the card itself: stays
        self.assertEqual(answers, [False])
        QTest.keyClick(card, Qt.Key.Key_Escape)
        self.assertEqual(answers, [False, False])
        self.assertEqual(button.mode, "auto")

    def test_the_card_follows_the_window_size(self):
        window, button = self.host()
        button._choose("full")
        card = self.overlay(window)
        window.resize(700, 500)
        qt_app().processEvents()
        self.assertEqual(card.geometry(), window.rect())
        inner = card.card.geometry()
        self.assertTrue(card.rect().contains(inner))
        self.assertLessEqual(abs(inner.center().x() - card.rect().center().x()), 2)

    def test_the_menu_lists_three_modes_and_reports_the_choice(self):
        from luxai import ui_permissions as up
        menu = up.PermissionMenu("full", "en")
        self.assertEqual([row.mode for row in menu.rows], ["ask", "auto", "full"])
        self.assertEqual([row.accessibleName() for row in menu.rows], ["Ask permission", "Confirm for me", "Full access"])
        chosen = []
        menu.chosen.connect(chosen.append)
        menu.rows[1].click()
        self.assertEqual(chosen, ["auto"])

    def test_texts_in_three_languages(self):
        from luxai import ui_permissions as up
        button = up.PermissionButton("full")
        seen = set()
        for language in ("ru", "en", "ro"):
            button.set_language(language)
            seen.add(button.text())
            card = up.FullAccessOverlay(language)
            self.assertTrue(card.title.text())
            self.assertTrue(card.card.accessibleName())
        self.assertEqual(seen, {"Полный доступ", "Full access", "Acces complet"})

    def test_tab_stays_on_the_two_buttons(self):
        window, button = self.host()
        button._choose("full")
        card = self.overlay(window)
        card.cancel_button.setFocus()
        self.assertTrue(card.focusNextPrevChild(True))
        self.assertIs(card.focusWidget(), card.confirm_button)
        card.focusNextPrevChild(True)
        self.assertIs(card.focusWidget(), card.cancel_button)
        card.finish(False)


class ConfirmActionTests(unittest.TestCase):
    def setUp(self):
        qt_app()

    def window(self, mode, queue=()):
        return SimpleNamespace(cfg={"permission_mode": mode, "ui_language": "ro", "response_language": "ro"},
                               _command_queue=list(queue), append_message=mock.Mock(),
                               pending_confirmation_dialog=None, pending_confirmation_result=None)

    def confirm(self, window, description, **kwargs):
        import main
        with mock.patch.object(main, "QMessageBox") as box, mock.patch.object(main, "set_button_icon"), \
                mock.patch.object(main, "QTimer"):
            result = main.MainWindow.confirm_action(window, description, **kwargs)
        return result, box.return_value.exec.called

    def test_full_access_runs_risky_actions_and_writes_them_in_the_chat(self):
        window = self.window("full")
        self.assertEqual(self.confirm(window, "⚠ Golește Coșul de reciclare?"), (True, False))
        window.append_message.assert_called_once()
        self.assertIn("Coșul de reciclare", window.append_message.call_args[0][1])
        window.append_message.reset_mock()
        self.assertEqual(self.confirm(window, "Deschide Notepad"), (True, False))
        window.append_message.assert_not_called()  # ordinary actions are not listed

    def test_full_access_still_asks_for_a_telegram_command(self):
        window = self.window("full", [{"origin": {"chat": 1}}])
        result, shown = self.confirm(window, "⚠ Oprește calculatorul?")
        self.assertTrue(shown)
        self.assertFalse(result)

    def test_ask_mode_asks_even_for_ordinary_actions(self):
        self.assertTrue(self.confirm(self.window("ask"), "Deschide Notepad")[1])
        self.assertFalse(self.confirm(self.window("auto"), "Deschide Notepad")[1])
        self.assertTrue(self.confirm(self.window("auto"), "⚠ Oprește calculatorul?")[1])

    def test_the_picker_saves_and_moves_the_settings_toggle(self):
        import main
        toggle = mock.Mock()
        toggle.blockSignals.return_value = False
        window = SimpleNamespace(cfg={}, permission_button=mock.Mock(), append_message=mock.Mock(),
                                 settings_panel=SimpleNamespace(confirm=toggle))
        with mock.patch.object(main, "save_config") as save:
            main.MainWindow._set_permission_mode(window, "ask")
        save.assert_called_once()
        self.assertEqual((window.cfg["permission_mode"], window.cfg["confirm_all_actions"]), ("ask", True))
        toggle.setChecked.assert_called_with(True)
        with mock.patch.object(main, "save_config", side_effect=OSError(28, "No space")):
            main.MainWindow._set_permission_mode(window, "full")
        self.assertEqual(window.cfg["permission_mode"], "ask")  # not saved → put back, the button too
        window.permission_button.set_mode.assert_called_with("ask")
        window.append_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
