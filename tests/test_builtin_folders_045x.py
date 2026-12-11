"""Default Discord folders, search and mixed command states in the Commands library."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from luxai.command_registry import CommandRegistry
from luxai.default_commands import BUILTINS, HIDDEN_DEFAULT_IDS
from luxai.default_discord_commands import DISCORD_PRESET_GROUPS
from luxai.icons import ICON_COLOR_ROLE
from luxai.ui_commands import CommandsPage, GROUP_ROLE
from luxai.ui_i18n import get_ui_language, set_ui_language


class BuiltinFoldersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.registry = CommandRegistry(Path(directory) / "commands.json")
        self.addCleanup(set_ui_language, get_ui_language())
        set_ui_language("ro")

    def open_page(self):
        page = CommandsPage(self.registry)
        self.addCleanup(page.close)
        return page

    def test_discord_stays_in_defaults_even_with_a_personal_folder_named_discord(self):
        self.registry.add_group("Discord", "folders")
        personal_command = self.registry.save_command({
            "title": "Comandă de probă", "category": "Discord", "action": "time", "phrases": ["spune ora mea"],
        })
        page = self.open_page()
        defaults = page.tree.topLevelItem(0)
        discord = defaults.child(1)
        personal = page.tree.topLevelItem(1)
        self.assertEqual(discord.text(0), "Control Discord")
        self.assertEqual(personal.text(0), "Discord")
        self.assertEqual(personal.child(0).data(0, Qt.ItemDataRole.UserRole), personal_command["id"])
        self.assertEqual(set(defaults.data(0, GROUP_ROLE)["ids"]),
                         {entry["id"] for entry in BUILTINS} - HIDDEN_DEFAULT_IDS)
        self.assertEqual(set(discord.data(0, GROUP_ROLE)["ids"]), set(DISCORD_PRESET_GROUPS))
        self.assertEqual([discord.child(i).childCount() for i in range(discord.childCount())], [8, 10, 11, 6])

    def test_search_finds_every_command_in_a_matching_folder(self):
        page = self.open_page()
        defaults = page.tree.topLevelItem(0)
        windows, discord = defaults.child(0), defaults.child(1)
        page.search.setText("servere și canale")
        channels = discord.child(1)

        self.assertTrue(windows.isHidden())
        self.assertTrue(discord.isExpanded())
        self.assertTrue(channels.isExpanded())
        self.assertTrue(all(not channels.child(i).isHidden() for i in range(channels.childCount())))
        self.assertTrue(discord.child(0).isHidden())

    def test_one_disabled_command_keeps_siblings_active_and_marks_ancestors_mixed(self):
        preset = next(entry for entry in self.registry.entries() if entry.get("target") == "mic_off")
        self.registry.save_command(dict(preset, title="My microphone command"))
        page = self.open_page()
        defaults = page.tree.topLevelItem(0)
        discord = defaults.child(1)
        voice = discord.child(0)
        muted = voice.child(0)
        self.assertEqual(muted.text(0), "My microphone command")
        page._item_clicked(muted, 4)

        defaults = page.tree.topLevelItem(0)
        discord = defaults.child(1)
        voice = discord.child(0)
        self.assertEqual(voice.child(0).data(4, ICON_COLOR_ROLE), "danger")
        self.assertEqual(voice.child(1).data(4, ICON_COLOR_ROLE), "success")
        for item in (voice, discord, defaults):
            self.assertEqual(page.tree.itemWidget(item, 4).property("jarvisIconRole"), "warning")
        self.assertIn("7 din 8", page.tree.itemWidget(voice, 4).accessibleName())

        self.registry.set_group_enabled(voice.data(0, GROUP_ROLE)["ids"], False)
        page.refresh()
        discord = page.tree.topLevelItem(0).child(1)
        voice = discord.child(0)
        self.assertEqual(page.tree.itemWidget(voice, 4).property("jarvisIconRole"), "danger")
        self.assertEqual(page.tree.itemWidget(discord.child(1), 4).property("jarvisIconRole"), "success")
        page.tree.itemWidget(voice, 4).click()
        self.assertEqual(page.tree.itemWidget(page.tree.topLevelItem(0), 4).property("jarvisIconRole"), "success")


if __name__ == "__main__":
    unittest.main()
