"""0.4.5b: the chat's «+» opens a rounded card (files or photos — Ctrl+U — and a folder), not the system menu."""
from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class AttachMenuTests(unittest.TestCase):
    def setUp(self):
        qt_app()

    def test_three_choices_in_three_languages(self):
        from luxai.ui_attach_menu import AttachMenu
        names = {}
        for language in ("ru", "en", "ro"):
            menu = AttachMenu(language)
            names[language] = [item.accessibleName() for item in menu.items]
            self.assertEqual([item.key for item in menu.items], ["files", "folder", "slash"])  # 0.4.5c
        self.assertEqual(names["en"], ["Add files or photos", "Add folder", "Slash commands"])
        self.assertEqual(names["ro"], ["Adaugă fișiere sau fotografii", "Adaugă un folder", "Comenzi cu slash"])
        self.assertEqual(names["ru"], ["Добавить файлы или фото", "Добавить папку", "Команды со слешем"])

    def test_a_choice_is_reported_and_closes_the_card(self):
        from luxai.ui_attach_menu import AttachMenu
        menu = AttachMenu("en")
        chosen = []
        menu.chosen.connect(chosen.append)
        menu.show()
        menu.items[1].click()
        self.assertEqual(chosen, ["folder"])
        self.assertFalse(menu.isVisible())

    def test_it_opens_above_the_button(self):
        from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget
        from luxai.ui_attach_menu import AttachMenu
        window = QWidget()
        window.setGeometry(100, 400, 600, 300)
        layout = QVBoxLayout(window)
        layout.addStretch(1)
        plus = QPushButton("+")
        layout.addWidget(plus)
        window.show()
        qt_app().processEvents()
        menu = AttachMenu("en", window)
        menu.show_above(plus)
        bottom, left = menu.geometry().bottom(), menu.x()
        menu.close()
        window.close()
        self.assertLessEqual(bottom, plus.mapToGlobal(plus.rect().topLeft()).y())
        self.assertLessEqual(abs(left - plus.mapToGlobal(plus.rect().topLeft()).x()), 8)


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        qt_app()

    def test_plus_shows_the_card_anchored_to_the_button(self):
        import main
        window = SimpleNamespace(attachment_tray=SimpleNamespace(add_button=object()))
        with mock.patch("luxai.ui_attach_menu.AttachMenu") as menu_class:
            main.MainWindow._pick_chat_attachments(window)
        menu_class.return_value.show_above.assert_called_once_with(window.attachment_tray.add_button)
        self.assertIs(window._attach_menu, menu_class.return_value)

    def test_each_choice_opens_its_picker(self):
        import main
        tray = mock.Mock()
        window = SimpleNamespace(attachment_tray=tray, _pick_chat_files=mock.Mock())
        main.MainWindow._attach_menu_chosen(window, "files")
        window._pick_chat_files.assert_called_once()
        with mock.patch.object(main.QFileDialog, "getExistingDirectory", return_value=r"C:\Docs") as pick:
            main.MainWindow._attach_menu_chosen(window, "folder")
        pick.assert_called_once()
        tray.add_paths.assert_called_once_with([r"C:\Docs"])
        with mock.patch.object(main.QFileDialog, "getExistingDirectory", return_value=""):
            main.MainWindow._attach_menu_chosen(window, "folder")  # cancelled: nothing added
        tray.add_paths.assert_called_once()


class SecondClickTests(unittest.TestCase):
    """0.4.5d: with the menu open, a click on its own button closes it (the click used to open it again)."""

    def setUp(self):
        qt_app()

    def press(self, popup, widget):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        point = widget.mapToGlobal(widget.rect().center())
        local = popup.mapFromGlobal(point)
        event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(local), QPointF(point), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        qt_app().sendEvent(popup, event)

    def host(self):
        from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget
        window = QWidget()
        window.setGeometry(100, 500, 700, 200)
        row = QHBoxLayout(window)
        plus, other = QPushButton("+"), QPushButton("other")
        row.addWidget(plus)
        row.addWidget(other)
        window.show()
        qt_app().processEvents()
        self.addCleanup(window.close)
        return window, plus, other

    def check(self, make):
        from PySide6.QtCore import Qt
        window, plus, other = self.host()
        menu = make(window)
        menu.show_above(plus)
        self.press(menu, plus)
        self.assertTrue(menu.testAttribute(Qt.WidgetAttribute.WA_NoMouseReplay))  # the button does not get it
        self.assertFalse(menu.isVisible())
        menu = make(window)
        menu.show_above(plus)
        self.press(menu, other)
        self.assertFalse(menu.testAttribute(Qt.WidgetAttribute.WA_NoMouseReplay))  # elsewhere: a normal click
        self.assertFalse(menu.isVisible())

    def test_plus_menu(self):
        from luxai.ui_attach_menu import AttachMenu
        self.check(lambda window: AttachMenu("en", window))

    def test_permission_menu(self):
        from luxai.ui_permissions import PermissionMenu
        self.check(lambda window: PermissionMenu("auto", "en", window))

    def test_a_press_inside_is_not_a_close(self):
        from luxai.ui_attach_menu import AttachMenu
        window, plus, _other = self.host()
        menu = AttachMenu("en", window)
        menu.show_above(plus)
        self.press(menu, menu.items[0])
        self.assertTrue(menu.isVisible())
        menu.close()


class NothingChosenTests(unittest.TestCase):
    """0.4.5f: when a menu opens no row looks chosen (the first one did, and stayed lit under the mouse elsewhere)."""

    def setUp(self):
        qt_app()

    def check(self, menu, rows):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget
        window = QWidget()
        window.setGeometry(100, 500, 600, 200)
        layout = QVBoxLayout(window)
        anchor = QPushButton("+")
        layout.addWidget(anchor)
        window.show()
        self.addCleanup(window.close)
        menu.setParent(window, menu.windowFlags())
        menu.show_above(anchor)
        qt_app().processEvents()
        self.assertFalse(any(row.hasFocus() for row in rows))
        self.assertFalse(any(row.property("current") for row in rows))
        chosen = []
        menu.chosen.connect(chosen.append)

        def key(code):
            menu.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, code, Qt.KeyboardModifier.NoModifier))
        key(Qt.Key.Key_Down)
        self.assertEqual([bool(row.property("current")) for row in rows], [True] + [False] * (len(rows) - 1))
        key(Qt.Key.Key_Up)
        self.assertTrue(rows[-1].property("current"))  # wraps around
        menu.keys.eventFilter(rows[0], QEvent(QEvent.Type.Enter))  # the mouse comes onto a row
        self.assertFalse(any(row.property("current") for row in rows))
        key(Qt.Key.Key_Return)
        self.assertEqual(chosen, [])  # nothing picked by the keyboard: Enter does nothing
        key(Qt.Key.Key_Down)
        key(Qt.Key.Key_Return)
        return chosen

    def test_plus_menu(self):
        from luxai.ui_attach_menu import AttachMenu
        menu = AttachMenu("en")
        self.assertEqual(self.check(menu, menu.items), ["files"])

    def test_permission_menu(self):
        from luxai.ui_permissions import PermissionMenu
        menu = PermissionMenu("full", "en")
        self.assertEqual(self.check(menu, menu.rows), ["ask"])

    def test_the_style_lights_only_hover_and_the_keyboard_row(self):
        from luxai.styles import build_styles
        css = build_styles("dark", "#f97316")
        self.assertNotIn("AttachMenuItem:focus", css)
        self.assertNotIn("PermissionOption:focus", css)
        self.assertIn('QPushButton#AttachMenuItem[current="true"]', css)


if __name__ == "__main__":
    unittest.main()
