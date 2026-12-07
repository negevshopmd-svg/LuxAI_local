"""0.4.5l: no dark line along the sides of the «New command» page.

Reported (with crops): a thin line and dark strips along the sides of the cards. The editor, shown inside
the Commands page, still painted its separate-window look: a black panel with a 1 px frame and rounded
corners behind the cards. Inside the page it now paints nothing of its own."""
from __future__ import annotations

import unittest

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

PROBE = QColor("#3a6ea5")


class EmbeddedEditorEdgesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def render(self, embedded):
        from luxai.styles import build_styles
        from luxai.ui_command_editor import CommandEditor
        host = QWidget()
        host.setObjectName("Probe")
        host.setStyleSheet(build_styles("dark", "#f97316", "#000000") + "QWidget#Probe { background: #3a6ea5; }")
        host.resize(1100, 700)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        editor = CommandEditor(parent=host)
        if embedded:
            editor.set_embedded(True)
        layout.addWidget(editor)
        host.show()
        for _ in range(5):
            self.app.processEvents()
        self.addCleanup(host.deleteLater)
        # the gap between the cards column and the side panel belongs to the editor itself
        point = editor.sidebar.mapTo(host, editor.sidebar.rect().center())
        return host.grab().toImage().pixelColor(point.x() - editor.sidebar.width() // 2 - 6, point.y()), editor

    def test_inside_the_page_nothing_is_painted_behind_the_cards(self):
        color, editor = self.render(embedded=True)
        self.assertEqual(color.name(), PROBE.name())
        self.assertTrue(editor.property("embedded"))

    def test_as_a_separate_window_it_keeps_its_panel(self):
        color, _editor = self.render(embedded=False)
        self.assertNotEqual(color.name(), PROBE.name())


if __name__ == "__main__":
    unittest.main()
