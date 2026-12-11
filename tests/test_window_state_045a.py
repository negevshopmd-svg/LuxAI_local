"""0.4.5a: the Jarvis window comes back where it was and as big as it was."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = Path(__file__).resolve().parents[1]


def qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def temp_file(case) -> Path:
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name) / "window_state.json"


class ReadTests(unittest.TestCase):
    def good(self, **changes):
        state = {"version": 1, "rect": [10, 20, 960, 1040], "maximized": False}
        state.update(changes)
        return state

    def test_a_well_formed_file_is_read(self):
        from luxai import window_state
        path = temp_file(self)
        path.write_text(json.dumps(self.good()), encoding="utf-8")
        state = window_state.read(path)
        self.assertEqual(state, {"rect": [10, 20, 960, 1040], "maximized": False})

    def test_hostile_files_are_ignored(self):
        from luxai import window_state
        path = temp_file(self)
        for bad in ("{broken", "[]", json.dumps(self.good(version=2)), json.dumps(self.good(rect=[1, 2, 3])),
                    json.dumps(self.good(rect=[1, 2, "3", 4])), json.dumps(self.good(rect=[1, 2, True, 4])),
                    json.dumps(self.good(rect=[1, 2, 0, 4])), json.dumps(self.good(rect=[10 ** 9, 2, 3, 4])),
                    json.dumps(self.good(rect=[1.5, 2, 3, 4])), json.dumps(self.good(maximized="yes"))):
            path.write_text(bad, encoding="utf-8")
            self.assertIsNone(window_state.read(path), bad)
        path.write_text(json.dumps(self.good(padding="x" * 5000)), encoding="utf-8")
        self.assertIsNone(window_state.read(path))  # far too big for this file
        self.assertIsNone(window_state.read(path.with_name("missing.json")))

    def test_a_window_must_still_be_reachable(self):
        from PySide6.QtCore import QRect
        from luxai.window_state import on_some_screen
        screens = [QRect(0, 0, 1920, 1040)]
        self.assertTrue(on_some_screen([0, 0, 960, 1040], screens))          # the left half
        self.assertTrue(on_some_screen([1700, 900, 1120, 720], screens))     # mostly off, still grabbable
        self.assertFalse(on_some_screen([2500, 100, 1120, 720], screens))    # on a monitor that is gone
        self.assertFalse(on_some_screen([1900, 1030, 1120, 720], screens))   # a sliver only
        self.assertTrue(on_some_screen([2500, 100, 1120, 720], screens + [QRect(1920, 0, 1920, 1080)]))


class RoundTripTests(unittest.TestCase):
    def setUp(self):
        qt_app()

    def test_position_and_size_come_back(self):
        from PySide6.QtWidgets import QWidget
        from luxai import window_state
        path = temp_file(self)
        first = QWidget()
        first.setGeometry(0, 0, 960, 700)
        first.show()
        self.assertTrue(window_state.write(window_state.snapshot(first), path))
        first.close()
        second = QWidget()
        second.resize(1120, 720)
        with mock.patch.object(window_state, "on_some_screen", return_value=True):
            self.assertTrue(window_state.restore(second, path))
        self.assertEqual((second.width(), second.height()), (960, 700))

    def test_a_maximized_window_comes_back_maximized_with_its_normal_size(self):
        from luxai import window_state
        path = temp_file(self)
        path.write_text(json.dumps({"version": 1, "rect": [100, 50, 1000, 650], "maximized": True}), encoding="utf-8")
        from PySide6.QtWidgets import QWidget
        widget = QWidget()
        with mock.patch.object(window_state, "on_some_screen", return_value=True):
            self.assertTrue(window_state.restore(widget, path))
        self.assertTrue(widget.windowState() & window_state.Qt.WindowState.WindowMaximized)

    def test_an_unreachable_place_keeps_the_default(self):
        from PySide6.QtWidgets import QWidget
        from luxai import window_state
        path = temp_file(self)
        path.write_text(json.dumps({"version": 1, "rect": [99000, 99000, 960, 700], "maximized": False}),
                        encoding="utf-8")
        widget = QWidget()
        widget.resize(1120, 720)
        self.assertFalse(window_state.restore(widget, path))
        self.assertEqual((widget.width(), widget.height()), (1120, 720))

    def test_a_full_disk_is_not_an_error(self):
        from luxai import window_state
        with mock.patch("luxai.atomic_io.atomic_write_text", side_effect=OSError(28, "No space")):
            self.assertFalse(window_state.write({"version": 1}, temp_file(self)))


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        qt_app()

    def fake(self, visible=True, minimized=False):
        timer = mock.Mock()
        writer = mock.Mock()
        return SimpleNamespace(_window_state_timer=timer, _window_state_writer=writer,
                               isVisible=lambda: visible, isMinimized=lambda: minimized)

    def test_moves_are_saved_once_after_they_stop(self):
        import main
        window = self.fake()
        main.MainWindow._remember_window_state(window)
        window._window_state_timer.start.assert_called_once()
        hidden = self.fake(visible=False)
        main.MainWindow._remember_window_state(hidden)
        hidden._window_state_timer.start.assert_not_called()
        small = self.fake(minimized=True)
        main.MainWindow._remember_window_state(small)
        small._window_state_timer.start.assert_not_called()  # a minimized window keeps its last place

    def test_the_write_happens_on_the_same_worker_at_close(self):
        import main
        window = self.fake()
        with mock.patch("luxai.window_state.snapshot", return_value={"version": 1}), \
                mock.patch("luxai.window_state.write") as write:
            main.MainWindow._save_window_state(window)
            write.assert_not_called()  # the Qt thread only reads the geometry
            job = window._window_state_writer.submit.call_args[0][0]
            job()
            write.assert_called_once_with({"version": 1})
            main.MainWindow._save_window_state(window, now=True)
            window._window_state_writer.wait.assert_called_once_with(1.0)
            write.assert_called_once_with({"version": 1})  # the Qt thread never writes out of order
            window._window_state_writer.submit.call_args.args[0]()
            self.assertEqual(write.call_count, 2)


@unittest.skipUnless(sys.platform == "win32", "a real Windows window")
class RealWindowTests(unittest.TestCase):
    """Two real processes on the Windows platform (not offscreen): the second one opens where the first was."""

    CHILD = r"""
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtCore import Qt
from luxai import window_state
from pathlib import Path
app = QApplication([])
path = Path(sys.argv[2])
window = QMainWindow()
window.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
window.resize(1120, 720)
if sys.argv[3] == "place":
    area = app.primaryScreen().availableGeometry()
    window.show()
    window.setGeometry(area.x(), area.y(), max(900, area.width() // 2), area.height())  # the left half
    app.processEvents()
    window_state.write(window_state.snapshot(window), path)
else:
    print("restored", window_state.restore(window, path))
    window.show()
    app.processEvents()
g = window.geometry()
print("geometry", g.x(), g.y(), g.width(), g.height())
"""

    def run_child(self, path, mode):
        env = dict(os.environ)
        env.pop("QT_QPA_PLATFORM", None)
        result = subprocess.run([sys.executable, "-c", self.CHILD, str(REPO), str(path), mode], env=env,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [line for line in result.stdout.splitlines() if line.startswith(("geometry", "restored"))]

    def test_the_left_half_comes_back_after_a_restart(self):
        path = temp_file(self)
        placed = self.run_child(path, "place")[-1]
        again = self.run_child(path, "restore")
        self.assertEqual(again[0], "restored True")
        self.assertEqual(again[-1], placed)


if __name__ == "__main__":
    unittest.main()
