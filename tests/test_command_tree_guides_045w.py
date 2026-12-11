"""Command tree guides show nested ownership and the header controls work by keyboard."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTreeWidgetItem

from luxai.command_registry import CommandRegistry
from luxai.styles import theme_colors
from luxai.ui_command_tree import CommandTreeWidget
from luxai.ui_commands import CommandsPage
from luxai.ui_i18n import tr


class CommandTreeGuidesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tree(self, theme):
        tree = CommandTreeWidget()
        self.addCleanup(tree.close)
        tree.resize(480, 230)
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(True)
        tree.setIndentation(22)
        colors = theme_colors(theme, "#f97316")
        tree.set_colors(colors)
        tree.setStyleSheet(
            f"QTreeWidget {{background:{colors['surface']}; border:0;}}"
            "QTreeWidget::item {height:34px;}"
            "QTreeWidget::item:selected, QTreeWidget::item:hover {background:transparent;}"
        )
        root = QTreeWidgetItem(tree, ["Collection"])
        folder = QTreeWidgetItem(root, ["Nested folder"])
        following = QTreeWidgetItem(root, ["Other folder"])
        first = QTreeWidgetItem(folder, ["First command"])
        last = QTreeWidgetItem(folder, ["Last command"])
        root.setExpanded(True)
        folder.setExpanded(True)
        tree.show()
        self.app.processEvents()
        return tree, following, first, last, QColor(colors["surface"])

    def test_rails_join_rows_and_stop_at_the_last_visible_child_in_both_themes(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                tree, following, first, last, surface = self.tree(theme)
                first_row = tree.visualItemRect(first)
                last_row = tree.visualItemRect(last)
                indent = tree.indentation()
                folder_x = first_row.left() - 1 - indent // 2 - indent
                parent_x = folder_x - indent

                image = tree.viewport().grab().toImage()
                rail = image.pixelColor(folder_x, first_row.bottom())
                self.assertNotEqual(rail, surface)
                self.assertEqual(image.pixelColor(folder_x, last_row.top()), rail)
                self.assertEqual(image.pixelColor(folder_x, last_row.bottom() - 2), surface)
                self.assertNotEqual(image.pixelColor(parent_x, first_row.center().y()), surface)

                following.setHidden(True)
                last.setHidden(True)
                self.app.processEvents()
                image = tree.viewport().grab().toImage()
                folder = first.parent()
                folder_row = tree.visualItemRect(folder)
                self.assertEqual(image.pixelColor(parent_x, folder_row.bottom()), rail)
                self.assertEqual(image.pixelColor(parent_x, first_row.top()), rail)
                self.assertEqual(image.pixelColor(parent_x, first_row.bottom() - 2), surface)
                self.assertEqual(image.pixelColor(folder_x, first_row.bottom() - 2), surface)
                self.assertEqual(image.pixelColor(folder_x, first_row.top() + 2), rail)

                folder.setExpanded(False)
                self.app.processEvents()
                image = tree.viewport().grab().toImage()
                self.assertEqual(image.pixelColor(parent_x, folder_row.top()), rail)
                self.assertEqual(image.pixelColor(parent_x, folder_row.bottom() - 2), surface)

    def test_selected_folder_keeps_its_parent_guide_outside_the_rounded_highlight(self):
        tree, _, first, _, surface = self.tree("dark")
        folder = first.parent()
        row = tree.visualItemRect(folder)
        parent_x = row.left() - 1 - tree.indentation() // 2 - tree.indentation()
        sample_x = row.left() - 4
        before = tree.viewport().grab().toImage()
        tree.setCurrentItem(folder)
        self.app.processEvents()
        after = tree.viewport().grab().toImage()
        self.assertEqual(after.pixelColor(parent_x, row.center().y()),
                         before.pixelColor(parent_x, row.center().y()))
        self.assertEqual(after.pixelColor(sample_x, row.top() + 1), surface)
        self.assertEqual(after.pixelColor(sample_x, row.center().y()), QColor(tree._colors["selection"]))

    def test_command_icons_keep_their_colors_when_selected(self):
        original_palette = self.app.palette()
        self.addCleanup(self.app.setPalette, original_palette)
        green_highlight = QPalette(original_palette)
        green_highlight.setColor(QPalette.ColorRole.Highlight, QColor("#008844"))
        self.app.setPalette(green_highlight)

        directory = self.enterContext(TemporaryDirectory())
        page = CommandsPage(CommandRegistry(Path(directory) / "commands.json"))
        self.addCleanup(page.close)
        for theme in ("dark", "light"):
            page.tree.setProperty("jarvisIconTheme", theme)
            page.refresh()
            defaults = page.tree.topLevelItem(0)
            windows, office = defaults.child(0), defaults.child(2)
            word = office.child(0)
            command = word.child(0).child(0)
            for item in (windows, office, word, command):
                with self.subTest(theme=theme, name=item.text(0)):
                    picture = item.icon(0)
                    size = page.tree.iconSize()
                    normal = picture.pixmap(size, QIcon.Mode.Normal).toImage()
                    selected = picture.pixmap(size, QIcon.Mode.Selected).toImage()
                    self.assertFalse(normal.isNull())
                    self.assertEqual(selected, normal)

    def test_toolbar_controls_use_distinct_icons_and_expand_or_collapse_by_keyboard(self):
        directory = self.enterContext(TemporaryDirectory())
        page = CommandsPage(CommandRegistry(Path(directory) / "commands.json"))
        self.addCleanup(page.close)
        page.resize(900, 650)
        page.show()
        self.app.processEvents()
        defaults = page.tree.topLevelItem(0)
        windows = defaults.child(0)
        nested = windows.child(2)

        self.assertEqual(page.expand_all.property("jarvisIcon"), "tree-expand-all")
        self.assertEqual(page.collapse_all.property("jarvisIcon"), "tree-collapse-all")
        self.assertEqual(page.expand_all.accessibleName(), tr("Развернуть все", page.interface_language))
        self.assertEqual(page.collapse_all.accessibleName(), tr("Свернуть все", page.interface_language))

        page.expand_all.setFocus()
        QTest.keyClick(page.expand_all, Qt.Key.Key_Space)
        self.assertTrue(defaults.isExpanded())
        self.assertTrue(nested.isExpanded())

        page.collapse_all.setFocus()
        QTest.keyClick(page.collapse_all, Qt.Key.Key_Space)
        self.assertFalse(defaults.isExpanded())
        self.assertFalse(nested.isExpanded())


if __name__ == "__main__":
    unittest.main()
