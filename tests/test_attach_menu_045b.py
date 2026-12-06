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


if __name__ == "__main__":
    unittest.main()
