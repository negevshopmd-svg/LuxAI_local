"""0.4.5e: the chat bar's buttons react to the mouse — a lighter rounded square and a quick «Add» label above «+».

Reported: «when I put the mouse on + nothing happens». Cause: the attachment tray's OWN style sheet set the «+»
background to transparent, and a widget's (or ancestor's) style sheet always wins over the application's, so the
theme's :hover rule never applied."""
from __future__ import annotations

import os
import re
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class StyleTests(unittest.TestCase):
    def test_the_tray_no_longer_overrides_the_plus_button(self):
        qt_app()
        from luxai.ui_attachments import AttachmentTray
        tray = AttachmentTray()
        self.assertNotIn("AttachmentAddButton", tray.styleSheet())

    def test_hover_colours_exist_in_both_themes(self):
        from luxai.styles import build_styles
        for theme in ("dark", "light"):
            css = build_styles(theme, "#f97316")
            self.assertEqual(re.findall(r"\$[a-z_]+", css), [], theme)  # every token replaced (none half-eaten)
            for selector in ("QPushButton#AttachmentAddButton:hover", "QPushButton#ChatSendButton:hover",
                             "QPushButton#PermissionModeButton:hover", "QLabel#HoverHint"):
                self.assertIn(selector, css, (theme, selector))
            plus = css[css.index("QPushButton#AttachmentAddButton:hover"):]
            hover = re.search(r"background: (#[0-9a-f]{6})", plus).group(1)
            normal = css[css.index("QFrame#ChatComposer"):]
            composer = re.search(r"background: (#[0-9a-f]{6})", normal).group(1)
            self.assertNotEqual(hover, composer, theme)  # visible on the bar


class HintTests(unittest.TestCase):
    def setUp(self):
        qt_app()
        from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget
        from luxai.ui_hover_hint import HoverHint
        self.window = QWidget()
        self.window.resize(400, 300)
        layout = QVBoxLayout(self.window)
        layout.addStretch(1)
        self.button = QPushButton("+")
        layout.addWidget(self.button)
        self.window.show()
        self.addCleanup(self.window.close)
        self.words = ["Add"]
        self.hint = HoverHint(self.button, lambda: self.words[0])

    def send(self, kind):
        """Straight to the hint's filter: a bare QEvent of a mouse type sent to the button itself would crash Qt
        (it expects a full mouse event)."""
        from PySide6.QtCore import QEvent
        return self.hint.eventFilter(self.button, QEvent(kind))

    def test_the_label_shows_above_and_goes_away(self):
        from PySide6.QtCore import QEvent, Qt
        self.send(QEvent.Type.Enter)
        self.assertTrue(self.hint.timer.isActive())  # after a short delay, not at once
        self.button.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
        self.hint.show_hint()
        label = self.hint.label
        self.assertTrue(label.isVisible())
        self.assertEqual(label.text(), "Add")
        self.assertIs(label.parentWidget(), self.window)  # drawn inside the window
        self.assertLess(label.geometry().bottom(), self.button.geometry().top())
        self.send(QEvent.Type.Leave)
        self.assertFalse(label.isVisible())

    def test_not_shown_when_the_mouse_already_left_and_follows_the_language(self):
        from PySide6.QtCore import Qt, QEvent
        self.hint.show_hint()  # the mouse is not on it
        self.assertIsNone(self.hint.label)
        self.button.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
        self.words[0] = "Adaugă"
        self.hint.show_hint()
        self.assertEqual(self.hint.label.text(), "Adaugă")
        self.send(QEvent.Type.MouseButtonPress)
        self.assertFalse(self.hint.label.isVisible())  # a click hides it

    def test_the_system_tooltip_is_replaced(self):
        from PySide6.QtCore import QEvent
        self.assertTrue(self.hint.eventFilter(self.button, QEvent(QEvent.Type.ToolTip)))


if __name__ == "__main__":
    unittest.main()
