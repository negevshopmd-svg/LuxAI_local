"""0.4.4l: the «Desktop» cards were split about 60/40 instead of in half, and the island said
«Это сочетание уже назначено другой команде» — it came with the same shortcut as quick inserts (Ctrl+Alt+I)."""
from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication

from luxai import extensions_catalog as catalog


class ShortcutDefaultsTests(unittest.TestCase):
    def test_no_two_plugins_share_a_default_shortcut(self):
        owners = {}
        for plugin in catalog.PLUGINS:
            for setting in plugin.settings:
                if setting.kind == "hotkey" and setting.default:
                    self.assertNotIn(setting.default, owners, (plugin.id, setting.key, owners.get(setting.default)))
                    owners[setting.default] = f"{plugin.id}.{setting.key}"

    def test_a_saved_clashing_old_default_moves(self):
        state = catalog.normalize_state({
            "status_island": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "quick_inserts": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "media_keys": {"enabled": True, "settings": {"next": "ctrl+alt+n"}},
            "meeting_notes": {"enabled": True, "settings": {"hotkey": "ctrl+alt+n"}},
        })
        self.assertEqual(state["status_island"]["settings"]["hotkey"], "ctrl+alt+j")
        self.assertEqual(state["quick_inserts"]["settings"]["hotkey"], "ctrl+alt+i")
        self.assertNotIn("media_keys", state)
        self.assertFalse(any(plugin_id == "media_keys" for plugin_id, _, _ in catalog.active_hotkeys(state)))
        self.assertEqual(state["meeting_notes"]["settings"]["hotkey"], "ctrl+alt+n")
        self.assertEqual(catalog.hotkey_conflicts(state), {})

    def test_a_shortcut_chosen_on_purpose_stays(self):
        state = catalog.normalize_state({
            "status_island": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "quick_inserts": {"enabled": True, "settings": {"hotkey": "ctrl+alt+q"}},
        })
        self.assertEqual(state["status_island"]["settings"]["hotkey"], "ctrl+alt+i")  # nobody else uses it
        state = catalog.normalize_state({
            "status_island": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "quick_inserts": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "clipboard_history": {"enabled": True, "settings": {"hotkey": "ctrl+alt+j"}},
        })
        self.assertEqual(state["status_island"]["settings"]["hotkey"], "ctrl+alt+i")  # the new one is taken too
        state = catalog.normalize_state({  # audit 8 #15: a plugin that is OFF uses no shortcut
            "status_island": {"enabled": True, "settings": {"hotkey": "ctrl+alt+i"}},
            "quick_inserts": {"enabled": False, "settings": {"hotkey": "ctrl+alt+i"}},
        })
        self.assertEqual(state["status_island"]["settings"]["hotkey"], "ctrl+alt+i")


class GridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_tiles_are_split_in_half_whatever_the_text(self):
        from luxai.ui_extensions import ExtensionsPage
        page = ExtensionsPage(catalog.normalize_state({}))
        self.addCleanup(page.deleteLater)
        page.resize(1100, 900)
        page.show()
        self.app.processEvents()
        widths = {}
        for plugin_id, card in page.cards.items():
            widths.setdefault(catalog.PLUGIN_BY_ID[plugin_id].category, set()).add(card.width())
        for category, values in widths.items():
            self.assertLessEqual(max(values) - min(values), 2, (category, values))
        page.close()


if __name__ == "__main__":
    unittest.main()
