"""Control centre, player and non-activating island gestures with no desktop side effects."""
import os
import unittest
from datetime import timedelta
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from luxai import extensions_catalog as catalog
from luxai import status_island as si
from luxai.ui_status_island import IslandWindow
from tests import test_status_island_043x as base


def track(name="Song"):
    return dict(title=name, artist="Artist", app="Spotify.exe", duration=250, position=50, playing=True,
                target=("Spotify.exe", name, "Artist", 0, 250), can_seek=True)


VOLUME = {"level": 0.35, "muted": False}


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = IslandWindow()
        self.addCleanup(self.dispose)
        self.window.apply({"animation": "off"}, "ro", "#f97316")
        self.window.expanded = True
        self.fired = []
        self.window.action.connect(self.fired.append)

    def dispose(self):
        self.window.close()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def draw(self):
        w = self.window
        w._tick()
        w.grab()
        return {key: rect for rect, key in w._buttons}

    def click(self, name):
        QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, pos=self.draw()[name].center().toPoint())

    def test_favourites_have_a_stable_order_and_cannot_be_paths(self):
        settings = dict(animation="off", app_1="word", app_2="word", app_3="none", app_4="path.exe", app_5=[], app_6="chrome")
        self.assertEqual(catalog.island_apps(settings), ("word", "chrome"))
        self.window.apply(settings, "ro", "#f97316")
        self.assertEqual([k for k in self.draw() if k.startswith("app:")], ["app:word", "app:chrome"])
        self.click("app:word")
        self.assertEqual(self.fired, ["app:word"])

    def test_sizes_languages_and_edges_have_distinct_in_bounds_targets(self):
        w = self.window
        for language in ("ru", "ro", "en"):
            for size in si.SIZES:
                for edge in ("top", "bottom"):
                    w.apply(dict(animation="off", size=size, edge=edge, qa_timer=True, qa_clipboard=True),
                            language, "#f97316")
                    for main in (None, si.media_activity(track(), language), si.Activity("timer", "Timer")):
                        w.set_content(main, None, {"volume": VOLUME, "player": si.media_activity(track(), language)})
                        boxes = self.draw()
                        self.assertIn("settings", boxes)
                        self.assertIn("quick:clipboard", boxes)
                        self.assertIn("view:collapse", boxes)
                        for name, box in boxes.items():
                            self.assertTrue(w._rect.contains(box), (edge, size, name, box))
                            for other, second in boxes.items():
                                if name != other:
                                    intersection = box.intersected(second)
                                    self.assertLess(intersection.width() * intersection.height(), 0.01, (name, other))

    def test_switch_player_under_timer_and_preserve_alarm_priority(self):
        w = self.window
        timer = si.Activity("timer", "Tea")
        w.set_content(timer, None, {"player": si.media_activity(track(), "ro")})
        self.click("view:music")
        self.assertIn("slider:seek", self.draw())
        self.assertIs(w.main, timer)
        self.click("view:auto")
        self.assertIn("timer:cancel", self.draw())
        self.click("view:panel")
        self.click("view:pin")
        w._hover = False
        w._collapse_after_leave()
        self.assertTrue(w.pinned and w.showing_panel())
        self.assertFalse(w._has_motion())
        w.set_content(si.Activity("ring", "Alarm"), None, {})
        self.assertIn("ring:stop", self.draw())
        self.click("view:collapse")
        self.assertFalse(w.expanded or w.pinned)
        self.assertFalse(self.draw())
        self.assertFalse(self.fired)

    def test_drag_seeks_once_on_release_and_does_not_toggle_playback(self):
        w = self.window
        w.set_content(si.media_activity(track(), "ro"), None, {"volume": VOLUME})
        bar = self.draw()["slider:seek"]
        QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=bar.center().toPoint())
        finish = QPointF(bar.left() + 0.8 * bar.width(), bar.center().y()).toPoint()
        QTest.mouseMove(w, finish)
        self.assertAlmostEqual(w._drag[2], 0.8, places=2)
        w.grab()
        self.assertFalse(self.fired)
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=finish)
        self.assertEqual(len(self.fired), 1)
        self.assertTrue(self.fired[0].startswith("media:seek:"))
        self.assertAlmostEqual(int(self.fired[0].split(":")[-1]), 8000, delta=25)
        self.click("slider:sound")
        self.click("sound:mute")
        self.assertEqual(self.fired[1:], ["sound:50", "sound:mute"])

    def test_change_of_song_cancels_a_drag_and_read_only_timeline_is_inert(self):
        w = self.window
        w.set_content(si.media_activity(track(), "en"), None, {})
        pos = self.draw()["slider:seek"].center().toPoint()
        QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=pos)
        w.set_content(si.media_activity(track("New"), "en"), None, {})
        self.draw()
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=pos)
        w.set_content(si.media_activity(dict(track(), can_seek=False), "en"), None, {})
        self.assertNotIn("slider:seek", self.draw())
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(self.fired, [])

    def test_clock_is_optional_and_live_sessions_have_no_seek_row(self):
        w = self.window
        w.set_content(si.media_activity(dict(track(), duration=0), "ru"), None, {})
        self.assertNotIn("slider:seek", self.draw())
        w.expanded = False
        wide = w._compact_width()
        w.apply({"media_clock": True, "animation": "off"}, "ru", "#f97316")
        self.assertLess(w._compact_width(), wide)
        self.assertFalse(self.draw())


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.reader = si.MediaReader(None)
        self.reader._wait = lambda operation: operation
        self.props = NS(title="First", artist="Artist", thumbnail=None)
        self.controls = NS(is_next_enabled=True, is_previous_enabled=True, is_play_pause_toggle_enabled=True,
                           is_playback_position_enabled=True)
        self.session = NS(source_app_user_model_id="music.exe", try_get_media_properties_async=lambda: self.props,
                          get_timeline_properties=lambda: NS(start_time=timedelta(seconds=4),
                                                             end_time=timedelta(seconds=124),
                                                             position=timedelta(seconds=34), last_updated_time=None),
                          get_playback_info=lambda: NS(controls=self.controls, playback_status=4),
                          try_change_playback_position_async=mock.Mock(), try_skip_next_async=mock.Mock())
        self.reader.manager = NS(get_current_session=lambda: self.session)

    def test_nonzero_start_absolute_ticks_and_stale_player_guard(self):
        media = self.reader.read()
        self.assertTrue(media["can_seek"])
        self.assertEqual(media["position"], 30)
        self.reader.command("seek", 5000, media["target"])
        self.session.try_change_playback_position_async.assert_called_once_with(640_000_000)
        self.controls.is_playback_position_enabled = False
        self.reader.command("seek", 2000, media["target"])
        self.controls.is_playback_position_enabled = True
        self.props.title = "Second"
        self.reader.command("seek", 7500, media["target"])
        self.props.title = "First"
        self.session.source_app_user_model_id = "browser.exe"
        self.reader.command("next", target=media["target"])
        self.session.try_skip_next_async.assert_not_called()
        self.assertEqual(self.session.try_change_playback_position_async.call_count, 1)

    def test_one_pending_value_per_slider_and_only_valid_values(self):
        probe = si.IslandProbe(mock.Mock())
        target = self.reader.read()["target"]
        for i in range(100):
            probe.command("volume", i)
            probe.command("seek", i * 100, target)
        probe.command("seek", 55)
        probe.command("seek", 10001, target)
        probe.command("volume", -1)
        probe.command("volume", 101)
        probe.command("volume", True)
        self.assertEqual(probe._commands, [("volume", 99, None), ("seek", 9900, target)])

    def test_probe_only_samples_while_panel_requests_it(self):
        snapshots = []
        steps = iter(range(6))
        probe = si.IslandProbe(snapshots.append, battery=False, media=False, volume=False)
        def advance(_):
            self.assertIsNotNone(next(steps, None))
            if len(snapshots) == 1:
                probe.monitor_system(True)
            elif len(snapshots) == 2:
                probe.monitor_system(False)
            else:
                probe.stop()
        with mock.patch.object(si, "enter_multithreaded_apartment"), mock.patch.object(
                si, "read_system", return_value={"cpu": 42, "ram": 32}) as sample, mock.patch.object(
                probe._stop, "wait", side_effect=advance):
            probe._run()
        sample.assert_called_once_with(first=True)
        self.assertEqual([s.get("system") for s in snapshots], [None, {"cpu": 42, "ram": 32}, None])

    def test_mute_independent_from_volume(self):
        reader = si.VolumeReader()
        endpoint = reader.endpoint = mock.Mock()
        endpoint.GetMasterVolumeLevelScalar.return_value = 0.2
        endpoint.GetMute.return_value = 1
        reader.command("volume", 38)
        reader.command("volume", 140)
        endpoint.SetMasterVolumeLevelScalar.assert_called_once_with(0.38, None)
        endpoint.SetMute.assert_not_called()
        reader.command("mute")
        endpoint.SetMute.assert_called_once_with(0, None)


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_demand_sampling_and_volume_updates_do_not_displace_the_panel(self):
        engine, _, probe = base.RuntimeTests.make(self)
        engine._on_island_probe({"volume": VOLUME})
        engine.toggle_island()
        engine._tick_island()
        probe.monitor_system.assert_called_with(True)
        engine._on_island_probe({"volume": dict(VOLUME, level=0.25), "system": {"cpu": 15, "ram": 53}})
        engine._tick_island()
        self.assertNotIn("volume", engine._island_flashes)
        self.assertEqual(engine._island.flags["system"]["ram"], 53)
        engine.toggle_island()
        engine._tick_island()
        probe.monitor_system.assert_called_with(False)

    def test_disabled_sources_and_unknown_launchers_are_inert(self):
        engine, _, probe = base.RuntimeTests.make(self, p_media="off", p_volume="off", app_1="none")
        with mock.patch("threading.Thread") as thread:
            for action in ("app:unknown.exe", "app:explorer", "media:next", "sound:mute", "sound:92"):
                engine._on_island_action(action)
            thread.assert_not_called()
        probe.command.assert_not_called()

    def test_runtime_targets_player_and_routes_sound(self):
        engine, _, probe = base.RuntimeTests.make(self)
        engine._on_island_probe({"media": track(), "volume": VOLUME})
        engine._tick_island()
        engine._on_island_action("media:seek:7500")
        probe.command.assert_called_once_with("seek", 7500, track()["target"])
        engine._on_island_action("sound:68")
        probe.command.assert_called_with("volume", 68)

    def test_open_app_once_or_focus_existing_window(self):
        engine, _, _ = base.RuntimeTests.make(self)
        with mock.patch("threading.Thread") as thread, mock.patch("luxai.windows_apps.activate_app_window",
                side_effect=[42, 0]), mock.patch("luxai.windows_apps.launch_installed_app", return_value=(True, "")) as start:
            engine._island_app("chrome")
            engine._island_app("chrome")
            thread.assert_called_once()
            thread.call_args.kwargs["target"]()
            start.assert_not_called()
            engine._island_app("telegram")
            thread.call_args.kwargs["target"]()
            start.assert_called_once_with("telegram")

    def test_gear_opens_the_actual_panel_section(self):
        from luxai.ui_extensions import ExtensionsPage
        engine, host, _ = base.RuntimeTests.make(self)
        page = host.extensions_page = ExtensionsPage(catalog.normalize_state({}), engine)
        self.addCleanup(page.deleteLater)
        self.addCleanup(page.close)
        host.pages = NS(indexOf=lambda item: 5 if item is page else -1)
        host.show_page = mock.Mock()
        page.resize(1020, 620)
        page.show()
        engine._on_island_action("settings")
        self.app.processEvents()
        view = page.settings_view
        host.show_page.assert_called_once_with(5)
        self.assertEqual(view.plugin.id, "status_island")
        self.assertIn("app_6", view.fields)
        self.assertIn("media_clock", view.fields)
        self.assertGreater(view.scroll.verticalScrollBar().value(), 0)
