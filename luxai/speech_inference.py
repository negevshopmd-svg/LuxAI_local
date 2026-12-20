"""Bound the padding cost for short microphone turns, never crop recorded speech."""
from __future__ import annotations

from contextvars import ContextVar
import math
import os
from pathlib import Path

import numpy as np

from luxai.voice_rules import is_hallucinated_outro, is_repetitive_transcript


# A recognizer can be borrowed by captions or dictation in another thread. Only
# this microphone call opts in, including iteration over Whisper's lazy segments.
_window = ContextVar("command_audio_window", default=None)


def _cached_path(name):
    if Path(name).is_dir():
        return name
    try:
        from faster_whisper.utils import download_model
        folder = Path(download_model(str(name), local_files_only=True))
        if all((folder / f).is_file() for f in ("config.json", "model.bin", "tokenizer.json")):
            return str(folder)
    except (ImportError, ValueError, OSError, RuntimeError):
        pass
    return name


def _command_class(base):
    class CommandWhisper(base):
        def encode(self, features):
            window = _window.get()
            if window is None:
                return super().encode(features)
            limit = window.frames
            # A different backend or longer segment must never lose real features.
            if limit and features.shape[-1] > limit and not np.any(features[..., limit:]):
                window.trimmed = True
                features = np.ascontiguousarray(features[..., :limit])
            # Automatic language detection can encode the same block twice.
            if window.features is not None and np.array_equal(features, window.features):
                return window.encoded
            encoded = super().encode(features)
            if window.auto:
                window.features, window.encoded = features.copy(), encoded
            return encoded

    return CommandWhisper


def load_recognizer(name):
    from faster_whisper import WhisperModel
    model = WhisperModel
    if isinstance(model, type) and callable(getattr(model, "encode", None)):
        model = _command_class(model)
        name = _cached_path(name)
    return model(name, device="cpu", compute_type="int8", cpu_threads=max(2, min(6, os.cpu_count() or 4)),
                 num_workers=1)


class _Window:
    def __init__(self, samples, auto=False):
        # Whisper features are 100 frames/s. Include at least a second of context
        # and keep an even frame count for the encoder's downsampling.
        self.frames = max(800, (math.ceil(samples / 16000) + 1) * 100) if samples else None
        self.auto = auto
        self.features = self.encoded = None
        self.trimmed = False


def _pass(model, audio, options, window=None):
    token = _window.set(window)
    try:
        segments, info = model.transcribe(audio, **options)
        segments = list(segments)
        text = " ".join(segment.text.strip() for segment in segments).strip()
        return text, segments, info
    finally:
        _window.reset(token)


def _uncertain(text, segments, info, language):
    if not text or is_repetitive_transcript(text) or is_hallucinated_outro(text):
        return True
    detected = language or getattr(info, "language", None)
    if language is None and getattr(info, "language_probability", 1.0) < .65:
        return True
    # A malformed search verb can signal a lost consonant elsewhere in
    # the query. Recheck the audio before normalising that verb.
    if detected == "ru" and text.casefold().startswith("надей в "):
        return True
    # Very short unsegmented output can be several words fused by a short
    # decoding window. Ask for the standard pass instead of guessing a verb.
    if len(text.split()) == 1 and len(text.strip(" .!?")) > 8:
        return True
    threshold = {"ro": -.39, "ru": -.41}.get(detected, -.47)
    return any(getattr(s, "avg_logprob", 0.) < threshold or getattr(s, "no_speech_prob", 0.) > .3
               or getattr(s, "compression_ratio", 0.) > 2.2 for s in segments)


def recognize(model, audio, options, *, fast, cancelled=None):
    """Return a single transcript. Retry with standard padding before dispatch if uncertain."""
    if cancelled and cancelled():
        return ""
    auto = options.get("language") is None
    short = fast and 0 < len(audio) <= 16 * 16000
    window = _Window(len(audio), auto) if short else None
    try:
        text, segments, info = _pass(model, audio, options, window)
    except (ValueError, RuntimeError):
        if not window or not window.trimmed:
            raise
        text, segments, info = "", [], None
    if cancelled and cancelled():
        return ""
    if window and window.trimmed and _uncertain(text, segments, info, options.get("language")):
        # Full-length retry uses fresh features, even in auto-detect mode.
        text, _, _ = _pass(model, audio, options, _Window(None, auto=True) if auto else None)
    if cancelled and cancelled():
        return ""
    if options.get("initial_prompt") and is_repetitive_transcript(text):
        text, _, _ = _pass(model, audio, dict(options, initial_prompt=None))
    if is_hallucinated_outro(text) or is_repetitive_transcript(text):
        return ""
    return text
