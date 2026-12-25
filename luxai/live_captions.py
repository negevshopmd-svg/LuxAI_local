"""Live captions: turn what the PC plays into text on an always-on-top bar.

Audio comes from ``loopback_audio`` (all PC sound, or one program). The
recogniser re-reads the current phrase as often as the model allows (partial
text grows while someone speaks) and finishes it after a short pause or at
most 5 seconds — cut at the quietest moment, so continuous speech in videos
keeps flowing. A fast model of its own keeps it live. Finished phrases can be
translated by the local model. Audio is never saved or sent.
"""
from __future__ import annotations

import os
import threading

import numpy as np

SAMPLE_RATE = 16000
FRAME = 480                 # 30 ms
PAUSE_SECONDS = 0.45        # quiet this long after speech = the phrase is finished
MAX_PHRASE_SECONDS = 5.0    # continuous speech is cut into short phrases
CUT_SEARCH_SECONDS = 1.5    # look for the quietest moment in the last 1.5 s
MIN_PARTIAL_GROWTH = 0.25   # re-read only when at least this much new audio came
KEEP_FINAL = 12
REDETECT_SECONDS = 30.0     # re-check the spoken language after this much speech
# Audit 7 #34: while a slow PC is still reading, new audio piled up (28.5 s behind in a probe) and came
# out late in huge pieces. At most this much waits; older audio is dropped and counted.
MAX_BACKLOG_SECONDS = MAX_PHRASE_SECONDS + 3.0
FIX_BATCH_SECONDS = 26.0    # the precise model reads at most this much waiting speech in one pass
FIX_GAP_SECONDS = 0.25      # silence put between the phrases of one correction pass


def plausible_correction(drafts: list[str], text: str) -> bool:
    """A correction replaces its drafts only when it says about as much. Measured: once the precise pass
    stopped after «Muzeul orașului va rămâne deschidat.» and two whole draft sentences (29 words) vanished.
    Fewer than 60 % or more than 170 % of the draft words: the drafts stay."""
    draft_words = sum(len(_words(draft)) for draft in drafts)
    if draft_words < 4:
        return True  # too short to judge; a lone short phrase is simply corrected
    return 0.6 * draft_words <= len(_words(text)) <= 1.7 * draft_words + 2


def split_sentences(text: str) -> list[str]:
    """A corrected pass as caption lines: one per sentence (very short ones join the next)."""
    import re
    parts = [part.strip() for part in re.split(r"(?<=[.!?…])\s+", str(text or "").strip()) if part.strip()]
    lines = []
    for part in parts:
        if lines and len(lines[-1]) < 10:
            lines[-1] = lines[-1] + " " + part
        else:
            lines.append(part)
    return lines


_FILLERS = frozenset({"you", "you.", "thank you.", "thanks.", "bye.", "спасибо.", "мне.", "и", "а", "ну"})


def lone_filler(text: str) -> bool:
    """A single word Whisper writes for a pause or a breath («you», «Спасибо.»)."""
    return text.strip().casefold() in _FILLERS


def trustworthy(segment) -> bool:
    """Whisper's own confidence: drop invented words (silence, music, noise)."""
    no_speech = getattr(segment, "no_speech_prob", 0.0)
    logprob = getattr(segment, "avg_logprob", 0.0)
    ratio = getattr(segment, "compression_ratio", 1.0)
    if no_speech > 0.6 and logprob < -0.7:
        return False
    return logprob > -1.25 and ratio < 2.4

# quality setting -> faster-whisper model ("precise" = the voice-command model)
QUALITY_MODELS = {"fast": "tiny", "balanced": "small"}
# «hybrid» (0.4.2y): a fast DRAFT model writes the line (and its translation) at once; a precise model
# reads the finished phrase again in the background and corrects that line when it is done.
# Measured on a Ryzen 7 5800X (CPU int8, FLEURS, 5 s phrases): one pass of base ≈0.4 s, small ≈1.2 s,
# medium ≈3.7 s, large-v3-turbo ≈4.4 s, large-v3 ≈6.1 s — Whisper always encodes a 30 s window, so
# the cost per pass is nearly fixed. Only the draft must keep up with speech; the correction is
# best effort (a phrase still waiting is skipped when a newer one is finished).
# Word error rate on those phrases: en base 14 %, small 16 % (whole sentences 6 %), turbo 16 %;
# ru small 23 %, turbo 20 % (whole sentences 11 % vs 4 %); ro small 39 %, turbo 27 % (34 % vs 11 %).


def hybrid_draft_model(language) -> str:
    """base is fast and fine for English; Russian/Romanian need at least small (base/tiny garble them)."""
    return "base" if language == "en" else "small"


def hybrid_precise_model(language) -> str:
    """English: small corrects within ~1-2 s, while the line is still on screen. Russian/Romanian (and
    «auto»): large-v3-turbo — much better there, its corrections simply arrive a few seconds later."""
    return "small" if language == "en" else "large-v3-turbo"
_models: dict = {}
_models_lock = threading.Lock()


def caption_model(name: str, threads: int = 0):
    """A captions-only model, loaded once per (name, threads) (int8 on the CPU)."""
    threads = threads or max(2, min(8, (os.cpu_count() or 4) // 2))
    with _models_lock:
        if (name, threads) not in _models:
            from faster_whisper import WhisperModel
            _models[(name, threads)] = WhisperModel(name, device="cpu", compute_type="int8",
                                                    cpu_threads=threads, num_workers=1)
        return _models[(name, threads)]


def level_up(audio: np.ndarray) -> np.ndarray:
    """Quiet audio (peak under 0.1) is amplified up to 16x, as Whisper and the voice checks expect."""
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if 0.0 < peak < 0.1:
        return (audio * min(16.0, 0.1 / peak)).astype(np.float32)
    return audio


def _words(text: str) -> list[str]:
    import re
    return re.findall(r"\w+", text.casefold())


def frame_rms(audio: np.ndarray) -> np.ndarray:
    usable = len(audio) // FRAME * FRAME
    if not usable:
        return np.zeros(0, dtype=np.float32)
    frames = audio[:usable].reshape(-1, FRAME)
    return np.sqrt(np.mean(frames * frames, axis=1))


class PhraseSegmenter:
    """Pure logic: collects audio, says when a phrase is ready to be read."""

    def __init__(self, threshold: float = 0.008):
        self.threshold = threshold
        self._level = 0.0  # slowly decaying loudest frame: quiet sources lower the speech gate
        self.buffer = np.zeros(0, dtype=np.float32)
        self.heard_speech = False
        self.quiet_frames = 0
        self._pending = np.zeros(0, dtype=np.float32)
        self.backlog_seconds = MAX_BACKLOG_SECONDS
        self.dropped_seconds = 0.0  # audio skipped because recognition could not keep up

    def feed(self, audio: np.ndarray) -> None:
        audio = np.asarray(audio, dtype=np.float32)
        self._pending = np.concatenate([self._pending, audio])
        usable = len(self._pending) // FRAME * FRAME
        if not usable:
            return
        chunk, self._pending = self._pending[:usable], self._pending[usable:]
        for value in frame_rms(chunk):
            self._level = max(float(value), self._level * 0.998)  # ~halves in 10 s
            if value >= self.active_threshold:
                self.heard_speech = True
                self.quiet_frames = 0
            else:
                self.quiet_frames += 1
        if self.heard_speech:
            self.buffer = np.concatenate([self.buffer, chunk])
            limit = int(SAMPLE_RATE * self.backlog_seconds) // FRAME * FRAME
            if len(self.buffer) > limit:
                extra = len(self.buffer) - limit
                self.buffer = self.buffer[extra:]
                self.dropped_seconds += extra / SAMPLE_RATE
        else:
            # Keep a little lead-in so the first word is not cut.
            self.buffer = np.concatenate([self.buffer, chunk])[-int(SAMPLE_RATE * 0.3):]

    @property
    def active_threshold(self) -> float:
        """The speech gate. A quiet video (low app volume, quiet recording) never reached the fixed 0.008
        and whole sentences were lost; the gate follows the source down to 0.0015 (1/5 of its loudness)."""
        return min(self.threshold, max(0.0015, self._level * 0.2))

    @property
    def seconds(self) -> float:
        return len(self.buffer) / SAMPLE_RATE

    @property
    def paused(self) -> bool:
        return self.heard_speech and self.quiet_frames * FRAME / SAMPLE_RATE >= PAUSE_SECONDS

    def phrase_finished(self) -> bool:
        if not self.heard_speech:
            return False
        return self.paused or self.seconds >= MAX_PHRASE_SECONDS

    def cut_point(self) -> int:
        """Sample index after the quietest 30 ms frame in the last 1.5 s (between words)."""
        # A backlog is several phrases. Find a boundary near the first five seconds.
        length = int(MAX_PHRASE_SECONDS * SAMPLE_RATE) // FRAME * FRAME
        rms = frame_rms(self.buffer[:length])
        if not len(rms):
            return len(self.buffer)
        first = max(1, len(rms) - int(CUT_SEARCH_SECONDS * SAMPLE_RATE / FRAME))
        quietest = first + int(np.argmin(rms[first:]))
        return (quietest + 1) * FRAME

    def take(self, until: int | None = None) -> np.ndarray:
        """The phrase audio; with ``until`` the rest stays for the next phrase."""
        if until is None or until >= len(self.buffer):
            audio, self.buffer = self.buffer, np.zeros(0, dtype=np.float32)
            self.heard_speech = False
            self.quiet_frames = 0
            return audio
        audio, self.buffer = self.buffer[:until], self.buffer[until:]
        rms = frame_rms(self.buffer)
        self.heard_speech = bool(len(rms) and (rms >= self.active_threshold).any())
        quiet = 0
        for value in rms[::-1]:
            if value >= self.active_threshold:
                break
            quiet += 1
        self.quiet_frames = quiet
        return audio


class CaptionEngine:
    """Recognition thread. Callbacks run on that thread — re-emit them as Qt signals."""

    def __init__(self, model_provider, language, on_partial, on_final, on_error=None,
                 precise_provider=None, on_correct=None, on_correct_many=None, on_gap=None):
        self.model_provider = model_provider
        # Hybrid mode: ``model_provider`` is the fast draft model; every finished line is read again by
        # ``precise_provider`` on its own thread and ``on_correct(draft, precise)`` replaces it.
        self.precise_provider = precise_provider
        self.on_correct = on_correct
        # 0.4.3w: on_correct_many(draft lines, corrected lines) replaces several draft lines at once
        self.on_correct_many = on_correct_many
        self._last_precise = ""
        self._corrector = None
        self._precise = None
        self._fix_queue = []              # (audio, draft, prompt) waiting for the precise model
        self._fix_lock = threading.Lock()
        self.language = language          # None = detect the spoken language
        self.detected = None              # sticky detected language
        self._speech_since_detect = 0.0
        self._votes: dict[str, float] = {}  # language -> summed probability of the recent checks
        self._confident = False
        self._prompt = ""                 # end of the previous phrase: context for the next one
        self._last_final = ""
        self.on_partial = on_partial
        self.on_final = on_final
        self.on_error = on_error
        self.on_gap = on_gap
        self._reported_gap = 0.0
        self.segmenter = self._new_segmenter()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._partial_len = 0
        self._partial_text = ""
        self.paused = False  # film mode: prepared lines are shown, live recognition rests

    @staticmethod
    def _new_segmenter():
        # Keep an extra phrase for short CPU spikes, with a hard limit for sustained overload.
        segmenter = PhraseSegmenter()
        segmenter.backlog_seconds += MAX_PHRASE_SECONDS
        return segmenter

    def feed(self, audio: np.ndarray) -> None:
        if self.paused or self._stop.is_set():
            return
        with self._lock:
            self.segmenter.feed(audio)

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="JarvisCaptions")
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._corrector is not None:
            self._corrector.close()

    def _spoken_language(self, model, audio):
        """The language to decode with: fixed, or voted over several checks, then re-checked every ~30 s.

        One check on a short or noisy piece can be wrong (a Romanian video once
        locked as Russian for 30 s), so checks repeat on every pass until the
        summed probabilities clearly agree; after that only every ~30 s.
        """
        if self.language:
            return self.language
        due = not self._confident or self._speech_since_detect >= REDETECT_SECONDS
        if due and len(audio) >= SAMPLE_RATE * 1.5 and model is None:
            return None  # detect inside the next transcription
        if due and len(audio) >= SAMPLE_RATE * 1.5 and hasattr(model, "detect_language"):
            try:
                language, probability, ranked = model.detect_language(audio)
                self._vote(language, probability, ranked)
                self._speech_since_detect = 0.0
            except Exception:
                pass
        return self.detected

    def _vote_from_pass(self, info) -> None:
        """The language Whisper detected while transcribing this pass counts as one check."""
        language = getattr(info, "language", None)
        probability = getattr(info, "language_probability", None)
        if not isinstance(language, str) or not isinstance(probability, (int, float)):
            return
        ranked = [(code, float(value)) for code, value in list(getattr(info, "all_language_probs", None) or [])[:3]]
        self._vote(language, float(probability), ranked or [(language, float(probability))])
        self._speech_since_detect = 0.0

    def _vote(self, language: str, probability: float, ranked) -> None:
        if self._confident:  # a re-check: older votes count half
            self._votes = {code: value * 0.5 for code, value in self._votes.items()}
        candidates = list(ranked or [])[:3] or [(language, probability)]
        for code, value in candidates:
            self._votes[code] = self._votes.get(code, 0.0) + float(value)
        ordered = sorted(self._votes.items(), key=lambda item: item[1], reverse=True)
        top, score = ordered[0]
        second = ordered[1][1] if len(ordered) > 1 else 0.0
        self.detected = top
        self._confident = score >= 1.5 and score - second >= 0.8

    def _transcribe(self, model, audio, final: bool = False) -> str:
        from luxai.dictation import voiced_seconds
        from luxai.voice_rules import is_hallucinated_outro, is_repetitive_transcript
        if len(audio) < SAMPLE_RATE * 0.3:
            return ""
        audio = level_up(audio)  # BEFORE the voice check: a quiet source was judged silent
        if voiced_seconds(audio) < 0.2:
            return ""
        # A periodic language check uses the same encoder pass as recognition, too.
        language = self._spoken_language(None, audio)
        start_detection = language is None and len(audio) >= SAMPLE_RATE * 1.5
        segments, info = model.transcribe(
            audio, language=language, beam_size=1, best_of=1, temperature=0.0,
            # Silero VAD drops music/noise, where Whisper invents words.
            vad_filter=True, vad_parameters={"min_silence_duration_ms": 300, "speech_pad_ms": 200},
            condition_on_previous_text=False, without_timestamps=True,
            no_speech_threshold=0.6, log_prob_threshold=-1.0, compression_ratio_threshold=2.4,
            initial_prompt=(self._prompt or None) if final else None)
        if start_detection:
            previous = self.detected
            self._vote_from_pass(info)
            if previous and previous != self.detected:
                self._prompt = self._last_precise = ""
        kept = [segment.text.strip() for segment in segments if trustworthy(segment)]
        text = " ".join(part for part in kept if part).strip()
        if is_hallucinated_outro(text) or is_repetitive_transcript(text) or lone_filler(text):
            return ""
        return text

    def step(self, model) -> bool:
        """One pass: finish a phrase or refresh the growing partial text. True = did work."""
        with self._lock:
            segmenter = self.segmenter
            finished = segmenter.phrase_finished()
            paused = finished and segmenter.paused and segmenter.seconds <= MAX_PHRASE_SECONDS + 0.5
            lost = segmenter.dropped_seconds - self._reported_gap
            if lost > 0:
                self._reported_gap = segmenter.dropped_seconds
                # Partial timestamps and language context referred to the skipped samples.
                self._partial_len, self._partial_text, self._prompt = 0, "", ""
            if finished:
                audio = segmenter.take() if paused else segmenter.take(segmenter.cut_point())
            else:
                audio = segmenter.buffer.copy()
            speaking = segmenter.heard_speech
        if lost > 0 and self.on_gap is not None:
            self.on_gap(self._reported_gap)
        if finished:
            # The last partial already read (almost) this audio: no second pass.
            extra = frame_rms(audio[self._partial_len:]) if self._partial_len <= len(audio) else None
            only_quiet_added = extra is not None and (not len(extra) or float(extra.max()) < self.segmenter.active_threshold)
            prompted = False
            if self._partial_text and self._partial_len <= len(audio) and (
                    only_quiet_added or len(audio) - self._partial_len <= SAMPLE_RATE * MIN_PARTIAL_GROWTH):
                text = self._partial_text
            else:
                prompted = bool(self._prompt)
                text = self._transcribe(model, audio, final=True)
            if text and prompted and text.casefold() == self._last_final.casefold():
                # Audit 7 #35: the same words twice are kept when they were really said twice («Yes.» /
                # «Yes.»); only an echo of the previous line, given as the prompt, is dropped. Without the
                # prompt Whisper no longer echoes it.
                text = self._transcribe(model, audio)
            self._partial_len, self._partial_text = 0, ""
            self._speech_since_detect += len(audio) / SAMPLE_RATE
            self.on_partial("")
            if text:  # each final comes from its own audio (taken out of the buffer)
                prompt = self._prompt
                self._last_final = text
                self._prompt = text[-160:]
                self.on_final(text)
                self._correct_later(audio, text, prompt, paused)
            elif not text and self.precise_provider is not None:
                from luxai.dictation import voiced_seconds
                if voiced_seconds(level_up(audio)) >= 0.5:
                    # The draft model dropped a phrase that has speech: the precise model may still read
                    # it (a lost half-sentence in the probe), then it is added as a new line.
                    self._correct_later(audio, "", self._prompt, paused)
            return True
        if speaking and len(audio) >= SAMPLE_RATE * 0.5 \
                and len(audio) - self._partial_len >= SAMPLE_RATE * MIN_PARTIAL_GROWTH:
            text = self._transcribe(model, audio)
            self._partial_len = len(audio)
            self._partial_text = text  # an empty retry must not validate an earlier, incomplete phrase
            if text:
                self.on_partial(text)
            return True
        return False

    def _correct_later(self, audio, draft: str, prompt: str, paused: bool = True) -> None:
        """Hybrid: queue the finished phrase for the precise model (read on its own thread).

        0.4.3w: every phrase finished while the precise model was busy is read in ONE pass — a pass costs about
        the same for 3 s or 25 s of audio (Whisper encodes a 30 s window), so it keeps up with speech and every
        line is corrected. Before, a phrase still waiting was replaced by the newer one and stayed a draft (in a
        benchmark 2 of 10 English and 5 of 8 Russian lines were corrected). A pass ends only at a phrase that
        ended in a PAUSE (``paused``): a phrase cut in the middle of speech waits for the next one, so the
        precise model never hears half a word at the edge of a pass.
        """
        if self.precise_provider is None or (self.on_correct is None and self.on_correct_many is None):
            return
        if self._corrector is None:
            from luxai.background import LatestWorker
            self._corrector = LatestWorker("JarvisCaptionsPrecise")
        with self._fix_lock:
            self._fix_queue.append((audio, draft, prompt, paused))
            # the newest phrases that fit one pass wait; older ones keep their draft
            while sum(len(item[0]) for item in self._fix_queue) > SAMPLE_RATE * FIX_BATCH_SECONDS \
                    and len(self._fix_queue) > 1:
                self._fix_queue.pop(0)
        self._corrector.submit(self._correct_batch)  # one job drains what is ready

    def _take_fix_batch(self) -> list:
        """The waiting phrases up to the last one that ended in a pause (all of them when the queue is nearly
        full, so continuous speech is still corrected)."""
        with self._fix_lock:
            queue = self._fix_queue
            last_pause = max((index for index, item in enumerate(queue) if item[3]), default=-1)
            waiting = sum(len(item[0]) for item in queue) / SAMPLE_RATE
            count = len(queue) if waiting >= FIX_BATCH_SECONDS * 0.6 else last_pause + 1
            batch, self._fix_queue = queue[:count], queue[count:]
        return batch

    def _correct_batch(self) -> None:
        batch = self._take_fix_batch()
        if not batch or self._stop.is_set():
            return
        language = self.language or self.detected
        prompt = self._last_precise or batch[0][2]
        try:
            if self._precise is None:
                self._precise = self.precise_provider()
            text = self._transcribe_batch(self._precise, batch, language, prompt)
        except Exception as error:
            if self.on_error is not None:
                self.on_error(f"{type(error).__name__}: {error}")
            return
        if not text or self._stop.is_set():
            return
        # The corrected text is the context of the next pass (the drafts lack e.g. Romanian diacritics, and
        # the model copied that style from a draft prompt).
        self._last_precise = text[-160:]
        drafts = [item[1] for item in batch if item[1]]
        if _words(" ".join(drafts)) == _words(text):
            return  # the drafts were already right
        if not plausible_correction(drafts, text):
            return  # the precise pass stopped early (or repeated itself): the drafts stay
        lines = split_sentences(text)
        if self.on_correct_many is not None:
            self.on_correct_many(drafts, lines)
        elif len(drafts) <= 1 and self.on_correct is not None:
            self.on_correct(drafts[0] if drafts else "", text)  # "" = a phrase only the precise model read

    def _transcribe_batch(self, model, batch, language, prompt: str) -> str:
        """The phrases of one pass joined with a short silence between them, read once."""
        from luxai.voice_rules import is_hallucinated_outro, is_repetitive_transcript
        gap = np.zeros(int(SAMPLE_RATE * FIX_GAP_SECONDS), dtype=np.float32)
        pieces = []
        for item in batch:
            pieces += [level_up(item[0]), gap]
        segments, _info = model.transcribe(
            np.concatenate(pieces), language=language, beam_size=1, best_of=1, temperature=0.0,
            vad_filter=True, vad_parameters={"min_silence_duration_ms": 300, "speech_pad_ms": 200},
            condition_on_previous_text=False, without_timestamps=True,
            no_speech_threshold=0.6, log_prob_threshold=-1.0, compression_ratio_threshold=2.4,
            initial_prompt=prompt or None)
        text = " ".join(segment.text.strip() for segment in segments if trustworthy(segment)).strip()
        if is_hallucinated_outro(text) or is_repetitive_transcript(text) or lone_filler(text):
            return ""
        return text

    def _transcribe_with(self, model, audio, language, prompt: str) -> str:
        """The precise pass: same filters as ``_transcribe``, a fixed language, no detection."""
        from luxai.voice_rules import is_hallucinated_outro, is_repetitive_transcript
        audio = level_up(audio)
        segments, _info = model.transcribe(
            audio, language=language, beam_size=1, best_of=1, temperature=0.0,
            vad_filter=True, vad_parameters={"min_silence_duration_ms": 300, "speech_pad_ms": 200},
            condition_on_previous_text=False, without_timestamps=True,
            no_speech_threshold=0.6, log_prob_threshold=-1.0, compression_ratio_threshold=2.4,
            initial_prompt=prompt or None)
        text = " ".join(segment.text.strip() for segment in segments if trustworthy(segment)).strip()
        if is_hallucinated_outro(text) or is_repetitive_transcript(text) or lone_filler(text):
            return ""
        return text

    def _run(self):
        model = None
        while not self._stop.is_set():
            try:
                if model is None:
                    model = self.model_provider()
                    if model is None:
                        raise RuntimeError("speech model is not loaded")
                if self.paused:
                    with self._lock:
                        self.segmenter = self._new_segmenter()
                        self._reported_gap = 0.0
                    self._partial_len, self._partial_text = 0, ""
                    self._stop.wait(0.1)
                    continue
                if not self.step(model):
                    self._stop.wait(0.05)
            except Exception as error:
                if self.on_error is not None:
                    self.on_error(f"{type(error).__name__}: {error}")
                self._stop.wait(3)


# -- the bar -------------------------------------------------------------------
from PySide6.QtCore import QPoint, Qt, QTimer, Signal  # noqa: E402
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter  # noqa: E402
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget  # noqa: E402


class _Handle(QLabel):
    def __init__(self, bar):
        super().__init__("⋮⋮")
        self.bar = bar
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setStyleSheet("color: rgba(255,255,255,0.6); padding: 0 6px;")
        font = self.font()
        font.setPointSize(16)
        font.setBold(True)
        self.setFont(font)
        self._grab = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.globalPosition().toPoint() - self.bar.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._grab is not None:
            self.bar.move(event.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, event):
        if self._grab is not None:
            self._grab = None
            self.bar.moved.emit(self.bar.x(), self.bar.y())


PENDING = "\u2026pending"


def _revealed(text: str, shown) -> str:
    """HTML: the first ``shown`` characters visible, the rest invisible but holding its place."""
    import html
    if shown is None or shown >= len(text):
        return html.escape(text)
    return (html.escape(text[:shown]) + "<span style='color:rgba(0,0,0,0);'>"
            + html.escape(text[shown:]) + "</span>")


class CaptionBar(QWidget):
    """Always-on-top strip with the last lines of text. Never takes the focus."""
    closed_by_user = Signal()
    moved = Signal(int, int)

    def __init__(self):
        super().__init__(None)
        self.setObjectName("CaptionBar")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setProperty("i18n_skip", True)
        self.font_size = 26
        self.opacity = 0.72
        self.max_lines = 2
        self.show_original = True
        self.lines: list[tuple[str, str]] = []   # (original, translation)
        self.partial = ""
        self.partial_translation = ""  # hybrid: the translation of the draft line
        self.retranslating: set[str] = set()  # corrected lines whose new translation is on its way
        # Film mode: original text -> (characters shown, translation characters shown). The rest of the
        # line is drawn invisible, so words appear where they belong and nothing jumps.
        self.reveal: dict[str, tuple[int, int]] = {}
        # The same per line of ``lines`` (film mode, audit 7 #36): two lines with the same words keep
        # their own progress. Used only while it has one entry per line.
        self.line_reveal: list[tuple[int, int]] = []
        self.placeholder = ""
        self._gap = ""
        self._gap_timer = QTimer(self)
        self._gap_timer.setSingleShot(True)
        self._gap_timer.timeout.connect(lambda: self.show_gap(""))
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 8, 6, 8)
        row.setSpacing(6)
        row.addWidget(_Handle(self), 0, Qt.AlignmentFlag.AlignVCenter)
        column = QVBoxLayout()
        column.setSpacing(2)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.text)
        row.addLayout(column, 1)
        close = QToolButton()
        close.setText("×")
        close.setAutoRaise(True)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setStyleSheet("QToolButton{color: rgba(255,255,255,0.7); border: none; background: transparent; padding: 0 6px;}"
                            "QToolButton:hover{color: white;}")
        font = close.font()
        font.setPointSize(15)
        close.setFont(font)
        close.clicked.connect(self.closed_by_user.emit)
        row.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.show_text()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(12, 14, 18, int(255 * self.opacity)))
        painter.drawRoundedRect(self.rect(), 14, 14)

    def configure(self, *, font_size=None, opacity=None, lines=None, show_original=None):
        if font_size is not None:
            self.font_size = int(font_size)
        if opacity is not None:
            self.opacity = max(0.0, min(1.0, float(opacity)))
        if lines is not None:
            self.max_lines = max(1, min(3, int(lines)))
        if show_original is not None:
            self.show_original = bool(show_original)
        self.show_text()
        self.update()

    def add_final(self, original: str, translation: str = "", pending: bool = False):
        """``pending``: a translation is coming; with «only translation» the
        original is never shown, a «…» waits instead."""
        if pending and not translation:
            translation = PENDING
        self.lines.append((original, translation))
        self.lines = self.lines[-KEEP_FINAL:]
        self.show_text()

    def correct_line(self, draft: str, precise: str, pending: bool = False) -> bool:
        """Hybrid: the precise text replaces its draft line (the translation follows when ``pending``)."""
        for index in range(len(self.lines) - 1, -1, -1):
            if self.lines[index][0] == draft:
                old = self.lines[index][1]
                if pending and old not in ("", PENDING):
                    # The draft's translation stays visible until the new one arrives (no flicker).
                    self.retranslating.add(precise)
                    self.lines[index] = (precise, old)
                else:
                    self.lines[index] = (precise, PENDING if pending else "")
                self.show_text()
                return True
        return False  # the line already scrolled away

    def replace_lines(self, drafts: list[str], lines: list[str], pending: bool = False) -> bool:
        """Hybrid (0.4.3w): the corrected sentences of one pass replace its draft lines (the newest
        consecutive run of them). A translation already shown stays until the new one arrives."""
        drafts = [draft for draft in drafts if draft]
        if not lines:
            return False
        if not drafts:
            for line in lines:
                self.lines.append((line, PENDING if pending else ""))
            self.lines = self.lines[-KEEP_FINAL:]
            self.show_text()
            return True
        first = None
        for index in range(len(self.lines) - len(drafts), -1, -1):
            if [line[0] for line in self.lines[index:index + len(drafts)]] == drafts:
                first = index
                break
        if first is None:
            return False  # scrolled away or already replaced
        old = [translation for _original, translation in self.lines[first:first + len(drafts)]]
        new = []
        for position, line in enumerate(lines):
            previous = old[position] if position < len(old) else ""
            if pending and previous not in ("", PENDING):
                self.retranslating.add(line)
                new.append((line, previous))
            else:
                new.append((line, PENDING if pending else ""))
        self.lines[first:first + len(drafts)] = new
        self.lines = self.lines[-KEEP_FINAL:]
        self.show_text()
        return True

    def set_translation(self, original: str, translation: str):
        """``translation`` "" = it failed or came too late: the original is shown instead."""
        for index in range(len(self.lines) - 1, -1, -1):
            if self.lines[index][0] != original:
                continue
            if original in self.retranslating:
                self.retranslating.discard(original)
                if translation:  # a failed re-translation keeps the draft's translation
                    self.lines[index] = (original, translation)
                break
            if self.lines[index][1] in ("", PENDING):
                self.lines[index] = (original, translation)
                break
        self.show_text()

    def set_partial(self, text: str, translation: str = ""):
        """The growing draft line; ``translation`` its draft translation (hybrid mode)."""
        if translation:  # the previous draft translation stays until a newer one arrives
            self.partial_translation = translation
        self.partial = text
        self.show_text()

    def visible_lines(self) -> list[tuple[str, str]]:
        shown = list(self.lines)
        if self.partial or self.partial_translation:
            shown.append((self.partial, self.partial_translation))
        return shown[-self.max_lines:]

    def show_gap(self, notice):
        self._gap = notice
        if notice:
            self._gap_timer.start(6500)
        else:
            self._gap_timer.stop()
        self.show_text()

    def show_text(self):
        import html
        small = max(10, int(self.font_size * 0.8))
        blocks = []
        lines = list(self.lines)
        per_line = list(self.line_reveal) if len(self.line_reveal) == len(lines) else None
        cuts = per_line if per_line is not None else [self.reveal.get(original) for original, _t in lines]
        if self.partial or self.partial_translation:
            lines.append((self.partial, self.partial_translation))
            cuts.append(self.reveal.get(self.partial))
        for pair, cut in list(zip(lines, cuts))[-self.max_lines:]:
            original, translation = pair
            parts = []
            if translation == PENDING:
                if self.show_original:
                    translation = ""  # the original shows now, the translation will follow
                else:
                    blocks.append(f"<div style='margin:0; font-size:{small}px; color:rgba(255,255,255,0.5);'>…</div>")
                    continue
            if self.show_original or not translation:
                body = _revealed(original, cut[0] if cut else None)
                parts.append(f"<div style='margin:0; font-size:{self.font_size}px; color:white;'>{body}</div>")
            if translation:
                size = small if self.show_original else self.font_size
                color = "#ffd166" if self.show_original else "white"
                body = _revealed(translation, cut[1] if cut else None)
                parts.append(f"<div style='margin:0; font-size:{size}px; color:{color};'>{body}</div>")
            blocks.append("".join(parts))
        if not blocks and self.placeholder:
            blocks.append(f"<div style='margin:0; font-size:{small}px; color:rgba(255,255,255,0.6);'>{html.escape(self.placeholder)}</div>")
        if self._gap:
            blocks.insert(0, f"<div style='font-size:14px;color:#ffd166;'>{html.escape(self._gap)}</div>")
        self.text.setText("".join(blocks))
        inner = max(200, self.width() - 90)
        self.text.setFixedHeight(max(24, self.text.heightForWidth(inner)))
        # Grow upwards: the bottom edge stays where the user put the bar.
        bottom = self.geometry().bottom() if self.isVisible() else None
        self.adjustSize()
        if bottom is not None:
            self.move(self.x(), bottom - self.height() + 1)

    def place(self, saved=None):
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        width = min(1100, int(area.width() * 0.8))
        self.setFixedWidth(width)
        self.adjustSize()
        if saved and len(saved) == 2 and any(s.availableGeometry().contains(QPoint(*saved)) for s in QGuiApplication.screens()):
            self.move(int(saved[0]), int(saved[1]))
        else:
            self.move(area.center().x() - width // 2, area.bottom() - self.height() - 70)

    def reset_position(self):
        self.place(None)
        self.moved.emit(self.x(), self.y())
