"""0.4.5s: «BETA» to the left of the version in the open sidebar, until Jarvis reaches 1.0.0."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication

from luxai.ui_sidebar import NavigationSidebar, is_beta


class BetaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_below_one_is_beta(self):
        for version, expected in (("0.4.5r", True), ("0.9.9z", True), ("1.0.0", False), ("1.2.3a", False),
                                  ("v0.5.0", True), ("—", False), ("", False)):
            with self.subTest(version=version):
                self.assertIs(is_beta(version), expected)

    def sidebar(self, version):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "version.txt"
            path.write_text(version + "\n", encoding="utf-8")
            with mock.patch("luxai.ui_sidebar.VERSION_FILE", path):
                sidebar = NavigationSidebar()
        sidebar.resize(sidebar.width(), 640)
        self.addCleanup(sidebar.close)
        sidebar.show()
        self.app.processEvents()
        return sidebar

    def test_the_chip_sits_left_of_the_number_in_the_open_sidebar(self):
        sidebar = self.sidebar("0.4.5s")
        self.assertTrue(sidebar.beta_label.isVisible())
        self.assertEqual(sidebar.beta_label.text(), "BETA")
        self.assertLess(sidebar.beta_label.geometry().right(), sidebar.version_label.geometry().left())
        self.assertIn("Beta", sidebar.version_label.toolTip())
        sidebar.toggle_collapsed()
        self.assertFalse(sidebar.beta_label.isVisible())  # the narrow rail keeps only the number
        sidebar.toggle_collapsed()
        self.assertTrue(sidebar.beta_label.isVisible())

    def test_the_pair_is_centred_and_has_no_outline(self):
        # 0.4.5t (reported: «a bit to the right» and «why is it circled»)
        import re
        from PySide6.QtCore import QPoint
        from luxai.styles import build_styles
        sidebar = self.sidebar("0.4.5t")
        sidebar.setStyleSheet(build_styles("dark", "#f97316", "#000000"))
        self.app.processEvents()
        left = sidebar.beta_label.mapTo(sidebar, QPoint(0, 0)).x()
        right = sidebar.version_label.mapTo(sidebar, QPoint(0, 0)).x() + sidebar.version_label.width()
        self.assertLessEqual(abs((left + right) / 2 - sidebar.width() / 2), 2)
        version = sidebar.version_label
        self.assertLessEqual(version.width() - version.fontMetrics().horizontalAdvance(version.text()), 2)
        rule = re.search(r"QLabel#SidebarBeta \{(.*?)\}", build_styles("dark"), flags=re.S).group(1)
        self.assertIn("border: none", rule)

    def test_beta_stands_on_the_version_s_baseline(self):
        # 0.4.5u (reported: «BETA» sat higher than the version): one font, one size, one height, one top
        from PySide6.QtCore import QPoint
        from luxai.styles import build_styles
        sidebar = self.sidebar("0.4.5u")
        sidebar.setStyleSheet(build_styles("dark", "#f97316", "#000000"))
        self.app.processEvents()
        beta, version = sidebar.beta_label, sidebar.version_label
        self.assertEqual(beta.font().family(), version.font().family())
        self.assertEqual(beta.font().pixelSize(), version.font().pixelSize())
        self.assertEqual(beta.height(), version.height())
        self.assertEqual(beta.mapTo(sidebar, QPoint(0, 0)).y(), version.mapTo(sidebar, QPoint(0, 0)).y())
        self.assertEqual(beta.fontMetrics().ascent(), version.fontMetrics().ascent())

    def test_from_one_point_zero_there_is_no_chip(self):
        sidebar = self.sidebar("1.0.0")
        self.assertFalse(sidebar.beta_label.isVisible())
        self.assertNotIn("Beta", sidebar.version_label.toolTip())


if __name__ == "__main__":
    unittest.main()
