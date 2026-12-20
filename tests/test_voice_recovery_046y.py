"""Lifecycle checks with a Qt event loop, synthetic inputs and no hardware access."""
import ctypes
from types import SimpleNamespace
import threading
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from luxai import voice, window_audio, windows_microphone as win


class _Host(QObject, window_audio.AudioMixin):
    tts_played = Signal(bool, int)

    def __init__(self):
        super().__init__()
        self.cfg = {"microphone_enabled": True, "language": "ru"}
        self._closed = False
        self.states = []
        self.mic_status = Mock()
        self.handle_voice = Mock()
        self._audio_init()

    def _on_audio_state(self, event, details):
        self.states.append((event, dict(details)))
        self._audio_event = event

    def _provider_status_text(self):
        return "ready"

    def _speech_loop(self):
        pass


class _Listener:
    def __init__(self, **params):
        self.stopped = threading.Event()
        self.model = params["loaded_model"] or object()
        self.state = params["status_callback"]
        self.fresh = params["fresh_input"]

    def listen(self):
        self.state("listening", {})
        self.stopped.wait(8)
        return iter(())

    def stop(self):
        self.stopped.set()


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.host = _Host()
        self.created = []
        self.failures = []

        def make(**params):
            if self.failures:
                raise self.failures.pop(0)
            item = _Listener(**params)
            self.created.append(item)
            return item

        self.constructor = patch.object(window_audio, "VoiceListener", side_effect=make)
        self.make = self.constructor.start()
        self.addCleanup(self.constructor.stop)
        self.addCleanup(self.shutdown)

    def wait_for(self, condition):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            self.app.processEvents()
            if condition():
                return
            time.sleep(.005)
        self.fail(str(self.host.states[-12:]))

    def shutdown(self):
        self.host._closed = True
        self.host.stop_listener()
        self.wait_for(lambda: self.host.worker is None)
        self.assertFalse(self.host._mic_watch.isActive())
        self.assertTrue(all(listener.stopped.is_set() for listener in self.created))

    def test_late_device_uses_same_selection_and_retries_without_saving(self):
        h = self.host
        h.cfg.update(microphone_name="Headset", microphone_device=9, microphone_hostapi="Windows WASAPI")
        self.failures = [RuntimeError("not connected"), OSError("busy")]
        h.start_listener()
        for delay in (1, 2):
            self.wait_for(lambda: self.make.call_count == delay and h.worker is None and h._mic_retry.isActive())
            self.assertEqual(h.states[-1], ("reconnecting", {"seconds": delay}))
            h._mic_retry.start(1)
        self.wait_for(lambda: h._audio_event == "listening")
        self.assertEqual([call.kwargs["fresh_input"] for call in self.make.call_args_list], [False, False, True])
        self.assertTrue(all(call.kwargs["microphone_name"] == "Headset" for call in self.make.call_args_list))
        self.assertEqual(h.states[-1], ("listening", {"recovered": True}))
        self.created[-1].state("listening", {})
        self.assertEqual(h.states[-1], ("listening", {}))
        h.mic_status.setText.assert_called_with("ready")

    def test_resume_reopens_stream_reuses_model_and_drops_stale_transcripts(self):
        h = self.host
        h.start_listener()
        self.wait_for(lambda: h._audio_event == "listening")
        worker = h.worker
        h._mic_last_tick -= 30
        h._check_microphone()
        worker.transcript.emit("stale speech")
        h.handle_voice.assert_not_called()
        self.wait_for(lambda: h._mic_retry.isActive())
        h._mic_retry.start(1)
        self.wait_for(lambda: len(self.created) == 2 and h._audio_event == "listening")
        self.assertIs(self.created[0].model, self.created[1].model)
        self.assertTrue(self.created[0].stopped.is_set())
        h.start_listener()
        h._check_microphone(restored=True)
        h.worker.transcript.emit("fresh speech")
        h.handle_voice.assert_called_once_with("fresh speech")
        self.assertEqual(len(self.created), 2)

    def test_stop_during_retry_or_queued_start_never_turns_mic_back_on(self):
        h = self.host
        self.failures = [OSError("unavailable")]
        h.start_listener()
        self.wait_for(lambda: h._mic_retry.isActive())
        h.cfg["microphone_enabled"] = False
        h.stop_listener()
        h._mic_last_tick -= 30
        h._check_microphone(restored=True)
        h._retry_microphone()
        h.start_listener()
        self.assertFalse(h._mic_retry.isActive())
        self.assertIsNone(h.worker)
        self.assertEqual(self.make.call_count, 1)

    def test_full_stop_and_start_of_fresh_instance_works_twice(self):
        for _ in range(2):
            h = self.host
            h.start_listener()
            self.wait_for(lambda: h._audio_event == "listening")
            h.worker.transcript.emit("Привет")
            h.handle_voice.assert_called_once_with("Привет")
            self.shutdown()
            self.assertFalse(h._mic_retry.isActive())
            self.host = _Host()
        self.assertEqual(len(self.created), 2)
        self.assertIsNot(self.created[0].model, self.created[1].model)

    def test_zero_input_recovers_once_without_churning_on_mute(self):
        h = self.host
        h._on_audio_level = Mock()
        h.start_listener()
        self.wait_for(lambda: h._audio_event == "listening")
        self.created[0].state("input_silent", {})
        h._check_microphone()
        self.wait_for(lambda: h._mic_retry.isActive())
        h._mic_retry.start(1)
        self.wait_for(lambda: len(self.created) == 2 and h._audio_event == "listening")
        self.created[1].state("input_silent", {})
        for _ in range(5):
            h._check_microphone(restored=True)
        self.assertFalse(self.created[1].stopped.is_set())
        h.worker.level.emit(.02)
        self.assertFalse(h._silent_retry_used)

    def test_audio_probe_owns_the_device_while_export_only_defers_retry(self):
        h = self.host
        diagnostic = SimpleNamespace(probe=True, isRunning=lambda: True, stop_capture=Mock())
        h.audio_diagnostics_worker = diagnostic
        h._retry_microphone()
        self.assertIsNone(h.worker)
        self.assertFalse(h._probe_resume_listener)
        diagnostic.probe = False
        h._retry_microphone()
        self.assertTrue(h._probe_resume_listener)
        self.assertIsNone(h.worker)
        self.make.assert_not_called()

    def test_missing_model_does_not_cause_endless_downloads(self):
        self.failures = [voice.ModelLoadError("offline")]
        self.host.start_listener()
        self.wait_for(lambda: self.host.worker is None)
        self.assertEqual(self.host._audio_event, "error")
        self.assertFalse(self.host._mic_retry.isActive())

    def test_stop_then_restart_during_queued_finish_ignores_previous_worker(self):
        h = self.host
        h.start_listener()
        self.wait_for(lambda: h._audio_event == "listening")
        before = h.worker
        h.stop_listener()
        h.start_listener()
        before.transcript.emit("obsolete")
        self.wait_for(lambda: len(self.created) == 2 and h._audio_event == "listening")
        h.handle_voice.assert_not_called()
        self.assertFalse(h._mic_retry.isActive())


class WindowsInputTests(unittest.TestCase):
    def test_fresh_lookup_requires_default_or_precise_wasapi_identity(self):
        with patch.object(win.sys, "platform", "win32"):
            self.assertTrue(win.can_reopen(-1, "", ""))
            self.assertTrue(win.can_reopen(7, "Microphone (Headset)", "Windows WASAPI"))
            self.assertFalse(win.can_reopen(7, "", ""))
            self.assertFalse(win.can_reopen(2, "Microphone", "MME"))
        with patch.object(win.sys, "platform", "linux"):
            self.assertFalse(win.can_reopen(-1, "", ""))
        selected = SimpleNamespace(FriendlyName="Mic (Headset)")
        other = SimpleNamespace(FriendlyName="Webcam")
        self.assertIs(win._endpoint("Mic (Headset)", [other, selected]), selected)
        for entries in ([other], [selected, selected]):
            with self.assertRaises(RuntimeError):
                win._endpoint("Mic (Headset)", entries)

    def test_packet_conversion_silence_and_release_on_bad_data(self):
        source = Mock()
        source.GetNextPacketSize.side_effect = [2, 4, 3]
        pcm = (ctypes.c_int16 * 2)(16384, -8192)
        source.GetBuffer.side_effect = [(pcm, 2, 0, 0, 0), (None, 4, 2, 0, 0), (None, 3, 0, 0, 0)]
        packets = win._packets(source)
        np.testing.assert_array_equal(next(packets), np.array([.5, -.25], dtype=np.float32))
        np.testing.assert_array_equal(next(packets), np.zeros(4))
        with self.assertRaises(RuntimeError):
            next(packets)
        self.assertEqual([c.args for c in source.ReleaseBuffer.call_args_list], [(2,), (4,), (3,)])

    def test_windows_recovery_never_uses_a_cached_numeric_device(self):
        with patch.object(win.sys, "platform", "win32"), patch.object(voice, "resolve_microphone_device") as resolve:
            listener = voice.VoiceListener(microphone_device=9, microphone_name="Headset",
                                          microphone_hostapi="Windows WASAPI", loaded_model=object(),
                                          fresh_input=True)
            self.assertEqual(listener._windows_input, "Headset")
            resolve.assert_not_called()
