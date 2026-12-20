"""Closing a hidden Jarvis must end its event loop before the next launch."""
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

import main
from luxai import quit_signal


class _Window(QWidget):
    """Run the actual close handlers without starting a microphone or other services."""
    closeEvent = main.MainWindow.closeEvent
    _finish_close = main.MainWindow._finish_close
    show_from_tray = main.MainWindow.show_from_tray
    quit_from_tray = main.MainWindow.quit_from_tray

    def __init__(self):
        super().__init__()
        self._owns_event_loop = True
        self._closed = self._quitting = self._pending_close = False
        self.cfg = {"minimize_to_tray": False}
        self._attachment_token = 0
        self.worker = self.audio_diagnostics_worker = None
        self.tray_icon = None
        self._window_state_writer = Mock()
        self.settings_panel = Mock()
        self.delayed_key = Mock()
        self._remove_foreground_hook = Mock()
        self._speech_queue = Mock()
        self.extensions_runtime = Mock()
        self.stop_listener = Mock()
        self.stop_speaking = Mock()
        self._check_microphone = Mock()


class ShutdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.start_shutdown = self.enterContext(patch.object(quit_signal, "begin_shutdown"))
        self.window = _Window()
        self.addCleanup(self.window.deleteLater)
        self.window.show()
        self.app.processEvents()

    def run_until_closed(self, callback):
        # Real event loop with a bounded failure, even when no lastWindowClosed
        # signal is delivered (the original problem).
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(lambda: self.app.exit(72))
        timeout.start(2200)
        QTimer.singleShot(0, callback)
        try:
            self.assertEqual(self.app.exec(), 0)
        finally:
            timeout.stop()
        self.start_shutdown.assert_called_once()
        self.window.settings_panel.flush_auto_save.assert_called_once()
        self.window.stop_listener.assert_called_once()
        self.window.extensions_runtime.stop.assert_called_once()
        self.window._window_state_writer.close.assert_called_once()
        self.assertFalse(self.window._pending_close)

    def test_tray_quit_without_visible_windows_finishes(self):
        self.window.hide()
        self.run_until_closed(self.window.quit_from_tray)

    def test_deferred_audio_close_waits_for_both_workers_and_does_not_revive(self):
        w = self.window
        w.worker = Mock()
        w.audio_diagnostics_worker = Mock()
        seen = []

        def finish_input():
            w.worker = None
            w.close()
            w.show_from_tray()
            seen.append((w.isVisible(), w._pending_close))
            QTimer.singleShot(10, finish_probe)

        def finish_probe():
            w.audio_diagnostics_worker = None
            w.close()

        def quit():
            w.close()
            seen.append((w.isVisible(), w._pending_close))
            QTimer.singleShot(10, finish_input)

        self.run_until_closed(quit)
        self.assertEqual(seen, [(False, True), (False, True)])
        w._check_microphone.assert_not_called()

    def test_minimize_to_tray_keeps_listener_and_accepts_show(self):
        w = self.window
        w.cfg["minimize_to_tray"] = True
        w.tray_icon = Mock()
        with patch.object(main.QSystemTrayIcon, "isSystemTrayAvailable", return_value=True):
            w.close()
        self.assertFalse(w.isVisible())
        self.assertFalse(w._closed)
        self.start_shutdown.assert_not_called()
        w.stop_listener.assert_not_called()
        w.show_from_tray()
        self.assertTrue(w.isVisible())
        w._check_microphone.assert_called_once_with(restored=True)
        w._owns_event_loop = False
        w.quit_from_tray()
        self.start_shutdown.assert_not_called()


class RelaunchTests(unittest.TestCase):
    def test_marker_and_watchdog_begin_before_native_shutdown(self):
        with patch.object(quit_signal, "create", return_value=17) as create, \
                patch.object(quit_signal, "_closing_handle", None), \
                patch.object(quit_signal, "_arm_watchdog") as arm:
            quit_signal.begin_shutdown(Path("example"))
            self.assertEqual(quit_signal._closing_handle, 17)
            create.assert_called_once_with(Path("example"), "closing")
            arm.assert_called_once_with(quit_signal.EXIT_WATCHDOG_SECONDS)

    def test_wait_is_bounded_and_does_not_keep_the_marker_alive(self):
        kernel = Mock()
        kernel.OpenEventW.side_effect = [7, 8, None]
        with patch.object(quit_signal, "time", SimpleNamespace(monotonic=lambda: 0, sleep=Mock())):
            self.assertTrue(quit_signal._wait_for_previous_exit(kernel, "example"))
        self.assertEqual([c.args for c in kernel.CloseHandle.call_args_list], [(7,), (8,)])
        kernel.OpenEventW.reset_mock(side_effect=True)
        kernel.OpenEventW.return_value = 4
        clock = SimpleNamespace(monotonic=Mock(side_effect=[0., 1., 100.]), sleep=Mock())
        with patch.object(quit_signal, "time", clock):
            self.assertFalse(quit_signal._wait_for_previous_exit(kernel, "example"))
        kernel.CloseHandle.assert_called_with(4)

    @unittest.skipUnless(os.name == "nt", "Windows named events")
    def test_launch_during_shutdown_does_not_show_the_old_instance(self):
        with tempfile.TemporaryDirectory() as root:
            kernel = quit_signal._kernel()
            show = quit_signal.create(root, "show")
            closing = quit_signal.create(root, "closing")
            self.assertTrue(show and closing)
            # The old process releases both handles while run_windows.bat is waiting.
            def finish():
                kernel.CloseHandle(show)
                kernel.CloseHandle(closing)
            stop = threading.Timer(.2, finish)
            stop.start()
            try:
                self.assertFalse(quit_signal.request(root, "show"))
            finally:
                stop.join(2)
            self.assertFalse(stop.is_alive())
