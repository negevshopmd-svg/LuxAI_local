"""0.4.4j: the desktop pet plugin — art, behaviour, what it sees, settings page and runtime."""
from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from luxai import extensions_catalog as catalog
from luxai import pet_sprites as sprites
from luxai.pet_brain import PetBrain, World
from luxai.pet_senses import BeatFinder, covered, ledges_from, make_mapper

FLOOR = (0, 1919, 1040, True)   # a 1920×1080 screen with the taskbar at the bottom
AREA = (0, 0, 1919, 1039)


def world(**extra) -> World:
    values = {"floors": [FLOOR], "areas": [AREA]}
    values.update(extra)
    return World(**values)


def brain(character="cat", **settings) -> PetBrain:
    pet = PetBrain(character, settings, rng=random.Random(7))
    pet.scale = 3
    return pet


def run(pet, the_world, seconds, signals=None, dt=0.05):
    frame = None
    for _ in range(int(seconds / dt)):
        frame = pet.update(dt, the_world, dict(signals or {}))
    return frame


class SpriteTests(unittest.TestCase):
    def test_every_character_draws_every_animation(self):
        for character in sprites.CHARACTERS:
            for anim in sprites.animations_for(character) + ["held", "fall", "jump"]:
                for step in (0, 3, 9):
                    pose = sprites.pose_for(character, anim, step, acc=("santa", "scarf"), moving=True)
                    pixels = sprites.render(character, pose, "#6366f1")
                    self.assertGreater(len(pixels), 150, (character, anim, step))
                    self.assertTrue(all(0 <= x < sprites.W and 0 <= y < sprites.H for x, y in pixels))
        self.assertEqual(len(sprites.rgba_bytes(pixels)), sprites.W * sprites.H * 4)

    def test_base_pose_is_symmetric(self):
        for character in sprites.CHARACTERS:
            pose = sprites.Pose(blush=False, step=1)
            pixels = sprites.render(character, pose, "#3b82f6")
            if character in ("jelly", "cat"):
                continue  # tentacles sway, the cat's tail is on one side
            mirrored = {(sprites.W - 1 - x, y) for x, y in pixels}
            self.assertGreater(len(mirrored & set(pixels)) / len(pixels), 0.85, character)

    def test_each_character_has_its_own_trick_and_odd_colours_do_not_crash(self):
        tricks = {character: [a for a in sprites.animations_for(character) if a in sprites.PRANKS] for character in sprites.CHARACTERS}
        self.assertEqual(tricks, {"jelly": ["bubbles"], "girl": ["gum"], "cat": ["stretch"], "robot": ["scan"],
                                  "ghost": ["vanish"]})
        for color in ("", "#zzzzzz", None, "#000000", "#ffffff"):
            self.assertTrue(sprites.render("ghost", sprites.Pose(), color))
        self.assertTrue(sprites.render("unknown", sprites.Pose(), "#123456"))  # falls back to the jellyfish

    def test_labels_and_seasons(self):
        for language in ("ru", "en", "ro"):
            for character in sprites.CHARACTERS:
                for anim in sprites.animations_for(character):
                    label, hint = sprites.animation_label(character, anim, language)
                    self.assertTrue(label and hint, (character, anim, language))
        self.assertEqual(sprites.animation_label("jelly", "move", "ru")[0], "Плавает")
        self.assertEqual(sprites.animation_label("cat", "move", "ru")[0], "Гуляет")
        self.assertEqual(sprites.season_accessories(12), ("santa", "scarf"))
        self.assertEqual(sprites.season_accessories(1), ("scarf",))
        self.assertEqual(sprites.season_accessories(7), ())


class BrainTests(unittest.TestCase):
    def test_a_walker_falls_onto_a_window_below_and_rides_along(self):
        pet = brain(wander=False, pranks=False)
        pet.place(500, 100)
        ledge_world = world(ledges=[(300, 900, 400, 42)], windows={42: (300, 400, 900, 800)})
        run(pet, ledge_world, 1.5)
        self.assertEqual(pet.state, "ground")
        self.assertEqual((pet.surface.kind, pet.y), ("ledge", 400))
        moved = world(ledges=[(400, 1000, 450, 42)], windows={42: (400, 450, 1000, 850)})
        run(pet, moved, 0.2)
        self.assertEqual((round(pet.x), pet.y), (600, 450))  # moved with the window

    def test_a_walker_falls_when_its_window_closes_and_lands_on_the_taskbar(self):
        pet = brain(wander=False, pranks=False)
        pet.place(500, 100)
        run(pet, world(ledges=[(300, 900, 400, 42)], windows={42: (300, 400, 900, 800)}), 1.0)
        frame = run(pet, world(), 0.05)
        self.assertEqual(frame.anim, "fall")
        run(pet, world(), 2.0)
        self.assertEqual((pet.state, pet.surface.kind, pet.y), ("ground", "taskbar", 1040))

    def test_a_walker_walks_closer_to_a_far_window_and_jumps_up(self):
        pet = brain(activity="playful", pranks=False)
        pet.place(1800, 1000)
        far = world(ledges=[(100, 500, 300, 7)], windows={7: (100, 300, 500, 900)})
        for _ in range(6000):
            pet.update(0.05, far, {})
            if pet.surface is not None and pet.surface.kind == "ledge":
                break
        self.assertEqual((pet.surface.kind, pet.y), ("ledge", 300))

    def test_desktop_only_never_lands_on_windows(self):
        pet = brain(layer="desktop", pranks=False)
        pet.place(500, 100)
        run(pet, world(ledges=[(300, 900, 400, 42)], windows={42: (300, 400, 900, 800)}), 2.0)
        self.assertEqual(pet.surface.kind, "taskbar")

    def test_jarvis_state_wins_over_walking_and_respects_the_switches(self):
        pet = brain()
        run(pet, world(), 0.5)
        self.assertEqual(run(pet, world(), 0.1, {"speaking": True}).anim, "speak")
        self.assertEqual(run(pet, world(), 0.1, {"listening": True}).anim, "listen")
        self.assertEqual(run(pet, world(), 0.1, {"thinking": True, "agent": True}).anim, "work")
        pet.configure("cat", {"react": False})
        self.assertEqual(run(pet, world(), 0.1, {"speaking": True}).anim, "move")
        pet.configure("cat", {"off_anims": "speak"})
        self.assertEqual(run(pet, world(), 0.1, {"speaking": True}).anim, "move")

    def test_one_shots_sleep_and_dance(self):
        pet = brain()
        run(pet, world(), 0.5)
        pet.event("done")
        self.assertEqual(run(pet, world(), 0.1, {"speaking": True}).anim, "done")
        run(pet, world(), 2.5)
        self.assertEqual(run(pet, world(), 0.1, {"idle": 601}).anim, "sleep")
        self.assertEqual(run(pet, world(), 0.1, {"idle": 0, "music": True}).anim, "dance")
        pet.configure("cat", {"sleep_after": "never", "dance": False})
        self.assertEqual(run(pet, world(), 0.1, {"idle": 99999, "music": True}).anim, "move")
        pet.event("bubbles")  # the jellyfish's trick, not the cat's
        self.assertIsNone(pet.oneshot)

    def test_microphone_off_puts_earmuffs_on_once(self):
        pet = brain()
        run(pet, world(), 0.2)
        frame = run(pet, world(), 0.1, {"mic_off": True})
        self.assertEqual(frame.anim, "muted")
        self.assertTrue(frame.earmuffs)
        pet.configure("cat", {"off_anims": "muted"})
        self.assertFalse(run(pet, world(), 3.0, {"mic_off": True}).earmuffs)

    def test_drag_click_and_shake(self):
        pet = brain(leave=False)
        run(pet, world(), 0.5)
        pet.grab()
        pet.drag_to(800, 300)
        self.assertEqual(run(pet, world(), 0.1).anim, "held")
        pet.release(shaken=True)
        self.assertEqual(pet.oneshot[0], "dizzy")
        self.assertTrue(pet.pinned)  # «may leave the place» is off: it stays where it was dropped
        run(pet, world(), 3.0)
        self.assertEqual(pet.state, "ground")
        x = pet.x
        run(pet, world(), 30.0)
        self.assertEqual(pet.x, x)
        pet.event("spin")
        self.assertEqual(pet.oneshot[0], "spin")

    def test_a_jellyfish_floats_and_perches_on_windows(self):
        pet = brain("jelly", activity="playful")
        pet.place(900, 500)
        ledge_world = world(ledges=[(300, 1500, 400, 42)], windows={42: (300, 400, 1500, 800)})
        anims = set()
        for _ in range(4000):
            frame = pet.update(0.05, ledge_world, {})
            anims.add(frame.anim)
            self.assertNotEqual(frame.anim, "fall")
        self.assertTrue({"move", "sit_window"} <= anims or {"move", "sit_taskbar"} <= anims, anims)
        self.assertTrue(0 <= pet.x <= 1919)

    def test_it_never_leaves_the_screens(self):
        for character in sprites.CHARACTERS:
            pet = brain(character, activity="playful")
            pet.place(1000, 500)
            the_world = world(ledges=[(100, 700, 300, 1), (900, 1800, 600, 2)],
                              windows={1: (100, 300, 700, 900), 2: (900, 600, 1800, 1000)}, bin=(1800, 50, 1870, 120))
            for _ in range(3000):
                pet.update(0.05, the_world, {})
                self.assertTrue(-50 <= pet.x <= 1970 and -400 <= pet.y <= 1500, (character, pet.x, pet.y))

    def test_odd_settings_do_not_crash(self):
        pet = PetBrain("robot", {"anim_speed": "fast", "activity": [1], "sleep_after": None, "off_anims": None})
        self.assertEqual(pet.speed, 1.0)
        run(pet, world(), 2.0, {"idle": float("nan")})
        run(pet, World(), 1.0)  # no screens at all


class SensesTests(unittest.TestCase):
    def test_ledges_are_cut_by_windows_above_them(self):
        windows = [(1, (500, 100, 900, 700), True),     # on top
                   (2, (100, 300, 1200, 800), True),    # its top edge at y=300 passes under window 1
                   (3, (0, 0, 1920, 1040), False)]      # maximised: no ledge
        self.assertEqual(ledges_from(windows), [(506, 894, 100, 1), (106, 500, 300, 2), (900, 1194, 300, 2)])
        self.assertTrue(covered((600, 200), windows))
        self.assertFalse(covered((1500, 900), windows[:2]))

    def test_beats(self):
        finder = BeatFinder()
        peaks = [0.05, 0.05, 0.05, 0.6, 0.05, 0.05, 0.05, 0.05, 0.7, 0.65, 0.05]
        beats = [finder.push(peak, t * 0.1) for t, peak in enumerate(peaks)]
        self.assertEqual([index for index, beat in enumerate(beats) if beat], [3, 8])  # 0.65 is too close to 0.7
        self.assertFalse(finder.push(0.0, 2.0))

    def test_physical_to_logical_pixels(self):
        mapper = make_mapper([("\\\\.\\DISPLAY1", (0, 0, 1920, 1080), 1.5)], [("\\\\.\\DISPLAY1", (0, 0, 2880, 1620))])
        self.assertEqual(mapper(1440, 810), (960.0, 540.0))
        self.assertEqual(make_mapper([], [])(10, 20), (10.0, 20.0))


class CatalogTests(unittest.TestCase):
    def test_plugin_is_ready_with_valid_defaults(self):
        plugin = catalog.PLUGIN_BY_ID["desktop_pet"]
        self.assertTrue(plugin.ready)
        keys = {setting.key for setting in plugin.settings}
        for section in catalog.sections_for(plugin):
            for key in section.keys:
                self.assertTrue(key.startswith("@") or key in keys, key)
        for key in catalog.HIDDEN_SETTINGS["desktop_pet"]:
            self.assertIn(key, keys)
        for setting in plugin.settings:
            catalog.validate_value(setting, setting.default)
        state = catalog.normalize_state({"desktop_pet": {"enabled": True, "settings": {
            "character": ["cat"], "spot": "1,2;rm", "off_anims": "dance,../x", "size": "xxl"}}})
        settings = state["desktop_pet"]["settings"]
        self.assertEqual((settings["character"], settings["spot"], settings["off_anims"], settings["size"]),
                         ("jelly", "", "", "s"))


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, enabled=True, **settings):
        from luxai import extensions_runtime as runtime
        host = SimpleNamespace(cfg={"ui_language": "ru", "microphone_enabled": True, "tts_enabled": True},
                               tray_icon=None, online_planner=None, _queue_speech=lambda *a: None,
                               _processing=False, _command_queue=[], _audio_event="", _current_route="")
        engine = runtime.ExtensionsRuntime(host)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        engine.timers_path = Path(folder.name) / "timers.json"
        self.addCleanup(lambda: (engine.stop(), engine.deleteLater(),
                                 QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)))
        patcher = mock.patch("luxai.pet.PetSenses.start")
        patcher.start()
        self.addCleanup(patcher.stop)
        engine.apply(catalog.normalize_state({"desktop_pet": {"enabled": enabled, "settings": settings}}))
        return engine, host

    def test_window_opens_says_hello_and_closes(self):
        engine, _host = self.make(character="robot")
        self.assertIsNotNone(engine._pet)
        self.assertEqual(engine._pet.brain.character, "robot")
        self.assertEqual(engine._pet.brain.oneshot[0], "hello")
        self.assertTrue(engine.pet_play("dance"))
        self.assertEqual(engine._pet.brain.forced[0], "dance")
        engine.apply(catalog.normalize_state({"desktop_pet": {"enabled": False, "settings": {}}}))
        self.assertIsNone(engine._pet)
        self.assertFalse(engine.pet_play("dance"))

    def test_signals_follow_jarvis(self):
        engine, host = self.make()
        self.assertFalse(any(engine.pet_signals().values()))
        host._processing, host._current_route = True, "AI → инструмент → наблюдение → проверка"
        host._audio_event = "speech_started"
        host.cfg["microphone_enabled"] = False
        signals = engine.pet_signals()
        self.assertTrue(signals["agent"] and signals["thinking"] and signals["listening"] and signals["mic_off"])
        host._current_route = "быстрый ответ"
        self.assertFalse(engine.pet_signals()["agent"])

    def test_voice_show_and_hide(self):
        engine, _host = self.make()
        self.assertIn("Спрятал", engine.handle_text_request("Джарвис, спрячь питомца"))
        self.assertIsNone(engine._pet)
        engine.apply(engine.state)  # hidden for this session even when settings are applied again
        self.assertIsNone(engine._pet)
        self.assertIsNotNone(engine.handle_text_request("покажи питомца"))
        self.assertIsNotNone(engine._pet)
        self.assertIsNotNone(engine.handle_pet_request("hide the pet"))
        self.assertIsNotNone(engine.handle_pet_request("arată animăluțul"))
        self.assertIsNone(engine.handle_pet_request("покажи погоду"))

    def test_pinned_spot_is_restored(self):
        engine, _host = self.make(leave=False, spot="700,300")
        self.assertEqual((engine._pet.brain.x, engine._pet.brain.y), (700.0, 300.0))
        self.assertTrue(engine._pet.brain.pinned)


class SettingsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_cards_colours_and_animation_switches(self):
        from luxai.ui_extension_settings import PluginSettingsView
        state = catalog.normalize_state({"desktop_pet": {"enabled": True, "settings": {"off_anims": "peek"}}})
        view = PluginSettingsView(catalog.PLUGIN_BY_ID["desktop_pet"], state["desktop_pet"], "en")
        self.addCleanup(view.deleteLater)
        self.assertEqual(set(view.pet_cards), set(sprites.CHARACTERS))
        self.assertFalse(view.pet_anim_switches["peek"].isChecked())
        self.assertIn("bubbles", view.pet_anim_switches)
        view.pet_cards["robot"][0].click()
        self.assertEqual(view.draft()["character"], "robot")
        self.assertIn("scan", view.pet_anim_switches)
        self.assertNotIn("bubbles", view.pet_anim_switches)
        view.pet_anim_switches["dance"].setChecked(False)
        self.assertEqual(view.draft()["off_anims"], "dance,peek")
        view.pet_swatches["#ec4899"][0].click()
        self.assertEqual(view.collect()["color"], "#ec4899")
        view.pet_preview.play("done")
        self.assertEqual(view.pet_preview.current(), "done")
        view.reset_all()
        self.assertEqual(view.draft()["character"], "jelly")
        self.assertTrue(view.pet_anim_switches["dance"].isChecked())


if __name__ == "__main__":
    unittest.main()
