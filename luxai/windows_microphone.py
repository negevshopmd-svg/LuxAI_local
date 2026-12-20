"""Re-enumerate a late Windows microphone without resetting other PortAudio users.

An audio driver can appear after Jarvis has built the input list. PortAudio may
keep its initial list for the lifetime of the process. Only on repeated failure
try the same selected input through Windows shared capture, never loopback.
"""
from __future__ import annotations

import ctypes
import sys
import threading

import numpy as np


def can_reopen(device, name, hostapi):
    if sys.platform != "win32":
        return False
    if not str(name or "").strip():
        return device in (None, "", -1, "-1")
    # A truncated legacy driver label or a numeric ID alone is not an identity.
    return "wasapi" in str(hostapi).casefold()


def _endpoint(name, devices):
    matches = [d for d in devices if (d.FriendlyName or "").strip().casefold() == name.strip().casefold()]
    if len(matches) != 1:
        raise RuntimeError("Selected microphone not connected or ambiguous.")
    return matches[0]


def _input_device(name):
    from pycaw.pycaw import AudioUtilities, EDataFlow
    if not name:
        return AudioUtilities.GetMicrophone()
    return _endpoint(name, AudioUtilities.GetAllDevices(data_flow=EDataFlow.eCapture.value, device_state=1))


def _packets(source):
    """Copy before releasing each driver packet, including silent packets."""
    while source.GetNextPacketSize():
        data, frames, flags, _, _ = source.GetBuffer()
        try:
            if not frames:
                break
            if flags & 2:  # AUDCLNT_BUFFERFLAGS_SILENT
                samples = np.zeros(frames, dtype=np.float32)
            else:
                if not data:
                    raise RuntimeError("Missing Windows microphone packet.")
                raw = ctypes.string_at(data, frames * 2)
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        finally:
            source.ReleaseBuffer(frames)
        yield samples


class WindowsMicrophone:
    """Minimal InputStream interface. COM objects stay on their owning thread."""

    def __init__(self, name, callback):
        self.name = str(name or "").strip()
        self.callback = callback
        self._stop = threading.Event()
        self._opened = threading.Event()
        self._error = ""
        self._thread = threading.Thread(target=self._run, name="JarvisMicRecovery", daemon=True)

    @property
    def active(self):
        if self._error:
            raise RuntimeError(self._error)
        return self._thread.is_alive() and not self._stop.is_set()

    def __enter__(self):
        self._thread.start()
        if not self._opened.wait(3.0):
            self._stop.set()
            raise RuntimeError("Windows microphone did not start in time.")
        if not self.active:
            raise RuntimeError("Windows microphone stopped during startup.")
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join(1.0)

    def _run(self):
        try:
            import comtypes
            comtypes.CoInitialize()
            try:
                self._capture()
            finally:
                comtypes.CoUninitialize()
        except Exception as exc:
            self._error = f"Windows microphone: {type(exc).__name__}: {str(exc)[:160]}"
        finally:
            self._opened.set()

    def _capture(self):
        from .loopback_audio import (
            IAudioClient, IAudioCaptureClient, _pcm16_mono, comtypes,
            AUTOCONVERTPCM, SRC_DEFAULT_QUALITY,
        )
        device = _input_device(self.name)
        raw = getattr(device, "_dev", device)
        unknown = raw.Activate(IAudioClient._iid_, comtypes.CLSCTX_ALL, None)
        client = unknown.QueryInterface(IAudioClient)
        fmt = _pcm16_mono()
        client.Initialize(0, AUTOCONVERTPCM | SRC_DEFAULT_QUALITY, 2_000_000, 0, ctypes.byref(fmt), None)
        pointer = client.GetService(ctypes.byref(IAudioCaptureClient._iid_))
        source = ctypes.cast(pointer, ctypes.POINTER(IAudioCaptureClient))
        if self._stop.is_set():
            return
        client.Start()
        try:
            self._opened.set()
            while not self._stop.wait(0.015):
                for samples in _packets(source):
                    if self._stop.is_set():
                        return
                    self.callback(samples, len(samples), None, None)
        finally:
            client.Stop()
