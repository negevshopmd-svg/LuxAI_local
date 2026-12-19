"""0.4.5n: questions, messages and text prompts are Jarvis cards, like «Full access».

Reported (crops): «Удалить команду?» and «Действия с ИИ» were Windows dialogs — a green system title bar,
«Yes / No», «OK / Cancel» in English — and later: they must not be separate windows, and a click beside
them must close them. They are now cards over the dimmed Jarvis window (luxai.ui_dialogs), with the same
calls as QMessageBox / QInputDialog, imported under those names by every module that shows one."""
from __future__ import annotations

import importlib
import unittest

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox as QtMessageBox, QPlainTextEdit, QWidget

from luxai.ui_dialogs import InputDialog, MessageBox

Std = QtMessageBox.StandardButton


def app():
    return QApplication.instance() or QApplication([])


class MessageCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app()

    def host(self):
        host = QWidget()
        host.resize(900, 600)
        host.show()
        self.addCleanup(host.deleteLater)
        return host

    def answer_with(self, pick):
        """Run ``pick(card)`` as soon as the modal card is up."""
        def later():
            card = QApplication.activeModalWidget()
            pick(card)
        QTimer.singleShot(50, later)

    def test_a_question_is_a_frameless_card_with_jarvis_buttons(self):
        host = self.host()
        seen = {}

        def pick(card):
            seen["frameless"] = bool(card.windowFlags() & Qt.WindowType.FramelessWindowHint)
            seen["geometry"] = card.geometry() == host.geometry()
            seen["labels"] = [button.text() for button in card.buttons()]
            seen["order"] = [card.buttons_row.itemAt(i).widget().text() for i in range(1, card.buttons_row.count())]
            seen["red"] = card.button(Std.Yes).objectName()
            card.button(Std.Yes).click()

        self.answer_with(pick)
        answer = MessageBox.question(host, "Удалить команду?", "Удалить команду «vcl»?")
        self.assertEqual(answer, Std.Yes)
        self.assertTrue(seen["frameless"])
        self.assertTrue(seen["geometry"])  # drawn over the window, not a window of its own
        self.assertEqual(sorted(seen["labels"]), ["Да", "Нет"])
        self.assertEqual(seen["order"], ["Нет", "Да"])  # going back on the left, «yes» on the right
        self.assertEqual(seen["red"], "FullAccessConfirm")  # deleting: the red button of «Full access»

    def test_a_click_beside_the_card_or_esc_means_no(self):
        host = self.host()

        def click_beside(card):
            event = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(card.mapToGlobal(QPoint(5, 5))),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            card.mousePressEvent(event)

        self.answer_with(click_beside)
        self.assertEqual(MessageBox.question(host, "Вопрос", "Продолжить?"), Std.No)
        self.answer_with(lambda card: card.reject())
        self.assertEqual(MessageBox.warning(host, "Ошибка", "Не получилось"), Std.Ok)

    def test_an_ordinary_yes_is_the_accent_pill(self):
        host = self.host()
        seen = {}

        def pick(card):
            seen["name"] = card.button(Std.Yes).objectName()
            card.reject()

        self.answer_with(pick)
        MessageBox.question(host, "Обновления", "Закрыть Jarvis и запустить обновление?")
        self.assertEqual(seen["name"], "MessageConfirm")

    def test_instance_api_used_by_jarvis(self):
        box = MessageBox(self.host())
        self.addCleanup(box.deleteLater)
        box.setWindowTitle("Подтвердите действие")
        box.setText("Удалить файл?")
        box.setInformativeText("Можно сказать «да»")
        box.setStandardButtons(Std.Yes | Std.No)
        box.button(Std.Yes).setText("Да!")
        box.setDefaultButton(Std.No)
        self.assertEqual(box.title.text(), "Подтвердите действие")
        self.assertFalse(box.note.isHidden())
        self.assertTrue(box.button(Std.No).isDefault())
        later = box.addButton("Позже", MessageBox.ButtonRole.RejectRole)
        self.assertEqual(box.buttonRole(later), MessageBox.ButtonRole.RejectRole)
        box._choose(later)
        self.assertIs(box.clickedButton(), later)

    def test_text_prompts(self):
        host = self.host()

        def type_and_done(card):
            card.findChild(QLineEdit, "CardInput").setText("Новая папка")
            next(button for button in card.buttons() if button.text() == "Готово").click()

        self.answer_with(type_and_done)
        self.assertEqual(InputDialog.getText(host, "Переименовать", "Название:"), ("Новая папка", True))

        def type_and_leave(card):
            card.findChild(QPlainTextEdit, "CardInput").setPlainText("открой телеграм")
            card.reject()

        self.answer_with(type_and_leave)
        self.assertEqual(InputDialog.getMultiLineText(host, "Действия с ИИ", "Опишите:"), ("открой телеграм", False))

    def test_every_module_that_asks_uses_the_cards(self):
        for name in ("main", "luxai.window_audio", "luxai.window_desktop",
                     "luxai.runtime_files", "luxai.runtime_dictation", "luxai.runtime_film", "luxai.runtime_streamer",
                     "luxai.settings_panel", "luxai.settings_updates",
                     "luxai.ui_action_picker", "luxai.ui_attachments", "luxai.ui_commands", "luxai.ui_command_editor",
                     "luxai.ui_extensions", "luxai.ui_extension_settings"):
            with self.subTest(module=name):
                module = importlib.import_module(name)
                self.assertIs(module.QMessageBox, MessageBox)
                if hasattr(module, "QInputDialog"):
                    self.assertIs(module.QInputDialog, InputDialog)


if __name__ == "__main__":
    unittest.main()
