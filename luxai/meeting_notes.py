"""Video and call notes (0.4.4b): record PC sound + microphone, transcribe as it goes, then write notes.

No Qt here (the runtime adds the window and buttons):

- ``TrackWriter`` writes one source (the PC sound or the microphone) as 16 kHz mono 16-bit PCM straight to
  disk, on a wall-clock timeline: Windows sends no loopback packets while nothing plays, so the silence is
  filled in and both tracks stay in step. Hours of recording never sit in memory, and a crash leaves usable
  audio (the reader trusts the file size, not the header).
- ``Transcriber`` (its own thread) reads finished pieces of ~30 s, cut in the quietest moment near the end so
  no word is split, skips silence, and writes each phrase with its time and speaker («Me» = microphone,
  «Others» = PC sound) to ``transcript.txt`` as it goes.
- ``summarize`` turns the transcript into notes — short summary, topics, decisions, tasks, open questions —
  with the cloud AI or the local model, piece by piece for long meetings; ``notes_markdown`` writes the file.

Everything stays on this PC unless the user chose the cloud AI for the summary.
"""
from __future__ import annotations

import datetime as _dt
import difflib
import json
import math
import re
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

RATE = 16_000
WINDOW_SECONDS = 30.0
MIN_CUT_SECONDS = 20.0          # a piece is cut in the quietest 0.1 s between 20 and 30 s
FRAME = RATE // 10
SPEAKERS = {"mic": ("Я", "Me", "Eu"), "system": ("Собеседники", "Others", "Ceilalți")}
LANG_INDEX = {"ru": 0, "en": 1, "ro": 2}
MAX_HOURS = 6
SUMMARY_CHUNK = 5500            # characters of transcript per AI request


# --- writing the audio ------------------------------------------------------------------------------

def _wav_header(samples: int) -> bytes:
    data = samples * 2
    return (b"RIFF" + struct.pack("<I", 36 + data) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
            + b"data" + struct.pack("<I", data))


class TrackWriter:
    """One source → ``<name>.wav`` (header fixed at close; readers use the file size)."""

    def __init__(self, path: Path, started: float, clock=time.monotonic):
        self.path = Path(path)
        self.started = started
        self.clock = clock
        self.samples = 0
        self._lock = threading.Lock()
        self._file = open(self.path, "wb")
        self._file.write(_wav_header(0))
        self.paused_at = 0.0
        self.paused_total = 0.0
        self.last_level = 0.0
        self.last_write = 0.0  # clock() of the last chunk: the pill shows «connecting» until the first one
        self.write_error = ""  # the last write that failed (cleared by the next one that works)
        self.ever_written = False

    def write(self, chunk: np.ndarray):
        """A float32 16 kHz mono chunk; silence is added first when the source was quiet (no packets)."""
        if self.paused_at:
            return
        chunk = np.asarray(chunk, dtype=np.float32).reshape(-1)
        with self._lock:
            if self._file.closed or self.samples >= RATE * 3600 * MAX_HOURS:
                return
            expected_end = int((self.clock() - self.started - self.paused_total) * RATE)
            gap = expected_end - len(chunk) - self.samples
            pcm = (np.clip(chunk, -1.0, 1.0) * 32767).astype(np.int16)
            try:
                if gap > RATE // 2:  # more than half a second missing: the source was silent
                    self._file.write(np.zeros(min(gap, RATE * 600), dtype=np.int16).tobytes())
                    self.samples += min(gap, RATE * 600)
                self._file.write(pcm.tobytes())
                self._file.flush()
            except (OSError, ValueError) as error:
                # audit 8 re-check 2 #23: a disk that refuses the audio is a failed track, not a recording one
                self.write_error = f"{type(error).__name__}: {error}"[:120]
                return
            self.samples += len(pcm)
            if len(chunk):
                self.last_level = float(np.sqrt(np.mean(np.square(chunk))))
            self.last_write = self.clock()  # only after the sound is really in the file
            self.ever_written = True
            self.write_error = ""

    def pause(self):
        self.paused_at = self.clock()

    def resume(self):
        if self.paused_at:
            self.paused_total += self.clock() - self.paused_at
            self.paused_at = 0.0

    def close(self):
        """Fix the header and close. Never raises (audit 8 re-check 3 #23: a disk error here left Stop half done —
        no notes were written). A header that cannot be fixed is harmless: the readers use the file size."""
        with self._lock:
            if self._file.closed:
                return
            try:
                self._file.seek(0)
                self._file.write(_wav_header(self.samples))
            except (OSError, ValueError) as error:
                self.write_error = f"{type(error).__name__}: {error}"[:120]
            finally:
                try:
                    self._file.close()
                except (OSError, ValueError) as error:  # the buffer could not be flushed; the file is closed anyway
                    self.write_error = f"{type(error).__name__}: {error}"[:120]


def read_samples(path: Path, start: int, count: int) -> np.ndarray:
    """``count`` samples from ``start`` (float32), whatever the header says (it is fixed only at the end)."""
    try:
        with open(path, "rb") as handle:
            handle.seek(44 + start * 2)
            data = handle.read(max(0, count) * 2)
    except OSError:
        return np.empty(0, dtype=np.float32)
    usable = len(data) // 2 * 2
    return np.frombuffer(data[:usable], dtype=np.int16).astype(np.float32) / 32768.0


def track_samples(path: Path) -> int | None:
    """Samples in a track (the readers trust the size, not the header). 0 for a track that is not there; None when
    the size could not be read (audit 8 re-check 5 #09: an I/O error was taken for an empty track, the recording
    ended as «no speech» and its audio was cleaned up)."""
    try:
        return max(0, (Path(path).stat().st_size - 44) // 2)
    except FileNotFoundError:
        return 0
    except OSError:
        return None


def available_samples(path: Path) -> int:
    return track_samples(path) or 0


# --- cutting and filtering ------------------------------------------------------------------------

def cut_point(audio: np.ndarray, final: bool) -> int:
    """Where this piece ends: all of it when the recording stopped, else the quietest 0.1 s after 20 s."""
    if final or len(audio) <= MIN_CUT_SECONDS * RATE:
        return len(audio)
    first = int(MIN_CUT_SECONDS * RATE) // FRAME
    frames = len(audio) // FRAME
    if frames <= first:
        return len(audio)
    energy = [float(np.mean(np.square(audio[i * FRAME:(i + 1) * FRAME]))) for i in range(first, frames)]
    quietest = first + int(np.argmin(energy))
    return (quietest + 1) * FRAME


def voiced(audio: np.ndarray) -> bool:
    """Anything worth transcribing: at least ~0.3 s of real sound. Pure silence (nothing played, a muted mic)
    is skipped to save the CPU; noise and music are left to Whisper's own voice filter and confidence checks —
    a threshold relative to the noise floor would skip a piece of speech without pauses."""
    if len(audio) < FRAME:
        return False
    frames = audio[: len(audio) // FRAME * FRAME].reshape(-1, FRAME)
    rms = np.sqrt(np.mean(np.square(frames), axis=1))
    return int(np.sum(rms > 0.008)) >= 3


_INVENTED = re.compile(r"(?:субтитр\w* (?:сделал|делал|создавал)|dimatorzok|редактор субтитров|продолжение следует|"
                       r"thanks? for watching|please subscribe|подпиш\w+ на канал|amara\.org|субтитры (?:by|от))", re.I)


def invented(text: str) -> bool:
    """Whisper's well-known inventions on silence and music."""
    return bool(_INVENTED.search(text)) or not re.search(r"\w", text)


@dataclass
class Line:
    start: float   # seconds from the beginning of the recording
    end: float
    source: str    # mic | system
    text: str


def sentence_lines(start: float, end: float, source: str, text: str) -> list[Line]:
    """A long Whisper segment (it can hold half a minute of speech) as one line per sentence, each with its own
    time, shared out by the length of the sentences."""
    from luxai.live_captions import split_sentences
    parts = split_sentences(text) if len(text) > 160 else [text]
    if len(parts) <= 1:
        return [Line(start, end, source, text)]
    total = sum(len(part) for part in parts)
    lines, moment = [], start
    for part in parts:
        length = (end - start) * len(part) / total
        lines.append(Line(moment, moment + length, source, part))
        moment += length
    return lines


def drop_echo(lines: list[Line]) -> list[Line]:
    """Without headphones the microphone hears the speakers too: a «Me» line that repeats an «Others» line at the
    same time is that echo, not something you said."""
    others = [line for line in lines if line.source == "system"]
    kept = []
    for line in lines:
        if line.source == "mic":
            twin = any(abs(other.start - line.start) < 6 and
                       difflib.SequenceMatcher(None, other.text.casefold(), line.text.casefold()).ratio() > 0.6
                       for other in others)
            if twin:
                continue
        kept.append(line)
    return kept


def stamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    return f"{hours:02d}:{rest // 60:02d}:{rest % 60:02d}"


def transcript_text(lines: list[Line], language: str, two_sources: bool) -> str:
    index = LANG_INDEX.get(language, 0)
    rows = []
    for line in sorted(lines, key=lambda item: item.start):
        who = f"{SPEAKERS[line.source][index]}: " if two_sources else ""
        rows.append(f"[{stamp(line.start)}] {who}{line.text}")
    return "\n".join(rows)


# --- transcribing as it goes --------------------------------------------------------------------------

DEFERRED_FILE = "deferred.json"  # pieces to try again at the end (kept for a recovery after a crash)
REREAD_SECONDS = 3.0  # the index of saved lines (recovery) groups them by this many seconds of start time


def _words(text: str) -> tuple[str, ...]:
    """What a line says, without case and punctuation: «Începem, acum.» and «începem acum» are the same."""
    return tuple(re.findall(r"\w+", str(text).casefold()))


def same_reading(saved: Line, line: Line) -> bool:
    """``line`` is ``saved`` read again (audit 8 re-check 8 #09): the times overlap (at least half of the shorter
    line) and the WORDS are the same. Only punctuation and case may differ — a «similar» text with another number,
    date or a «not» is a different line (12 vs 20 boxes was merged away as 96 % alike). A duplicate is kept rather
    than a line lost."""
    overlap = min(saved.end, line.end) - max(saved.start, line.start)
    shorter = min(saved.end - saved.start, line.end - line.start)
    return overlap >= 0.5 * max(0.0, shorter) and _words(saved.text) == _words(line.text)


def finite_line(start, end, source, text) -> Line | None:
    """A line from transcript.jsonl, or None when its times are not finite non-negative numbers (a huge value
    became inf and stopped the recovery — audit 8 re-check 8 #09). An end before the start is set to the start."""
    start, end = float(start), float(end)
    if not (math.isfinite(start) and math.isfinite(end)) or start < 0 or start > 3600 * MAX_HOURS * 2:
        return None
    return Line(start, max(start, min(end, start + 3600.0)), str(source), str(text))
# audit 8 re-check 6 #09: how far each track is CONFIRMED on disk — every piece before it has its lines in
# transcript.jsonl or is listed in deferred.json. A recovery goes on from here, not from the last saved line (a
# piece whose first line failed and whose second was saved used to hide the first one for good).
POSITION_FILE = "position.json"


class Transcriber:
    """Reads the tracks while they grow and transcribes finished pieces; ``finish()`` does the rest."""

    def __init__(self, folder: Path, sources: list[str], model_provider, language: str | None, on_line=None,
                 beam_size: int = 2):
        self.folder = Path(folder)
        self.sources = list(sources)
        self.model_provider = model_provider
        self.language = language
        self.on_line = on_line
        self.beam_size = beam_size
        self.done = {source: 0 for source in sources}   # samples already transcribed
        self.lines: list[Line] = []
        self.context = {source: "" for source in sources}
        self.errors: list[str] = []
        # audit 8 #09: pieces that could NOT be transcribed — (source, start second, error). The audio of such a
        # recording is kept, and the notes say they are incomplete.
        self.failed: list[tuple[str, float, str]] = []
        self.deferred: list[tuple[str, int, int]] = []  # (source, first sample, end sample) to try again at the end
        self.kept: list[tuple[str, int, int]] = []  # still missing at the end: on disk until the notes exist
        self.write_errors = 0           # audit 8 #10: transcript.jsonl lines that could not be written
        self.lines_unsaved = 0          # of those, the transcript lines (they exist only in memory)
        self._size_failed: set[str] = set()  # tracks whose size could not be read at the end (reported once)
        self.position = {source: 0 for source in sources}  # confirmed on disk (see POSITION_FILE)
        self.replay_only = False
        self._deferred_read_only = False
        self._position_held: set[str] = set()  # a piece was passed unconfirmed: the position stays before it
        self._unconfirmed = False
        self._saved: dict[tuple[str, int], list[Line]] = {}  # recovery: lines already in transcript.jsonl
        self._retries = {source: 0 for source in sources}
        self._stop = threading.Event()
        self._final = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="JarvisMeetingTranscribe")
        self._thread.start()
        return self

    def _run(self):
        self._save_position()  # a new recording has a position file from the start (its absence = before 0.4.4s)
        while not self._stop.is_set():
            final = self._final.is_set()
            worked = self.step(final=final)
            if final and not worked:
                break
            if not worked:
                # A stop between the first check and step() still needs one
                # final read of the short tail. Don't sleep through that request.
                self._wake.wait(2.0)

    def finish(self, timeout: float | None = None) -> bool:
        """Transcribe what is left (the end of the recording) and stop. True when everything was read."""
        self._final.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout)
            return not self._thread.is_alive()
        while self.step(final=True):
            pass
        return True

    def cancel(self):
        self._stop.set()
        self._wake.set()
        # Allow the last atomic journal write to settle before reopening the
        # session. Don't block shutdown indefinitely on a slow model or disk.
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=0.75)

    def pending_seconds(self) -> float:
        return max((available_samples(self.folder / f"{s}.wav") - self.done[s]) / RATE for s in self.sources)

    def _retry_deferred(self) -> bool:
        """At the end: one piece that failed three times WHILE recording is tried again (audit 8 re-check #09 —
        a model that started late used to lose those pieces for good). Still failing → recorded as missing."""
        if not self.deferred:
            return False
        source, start, end = self.deferred[0]
        piece = read_samples(self.folder / f"{source}.wav", start, end - start)
        # audit 8 re-check 2 #09: a piece that cannot be read back in full is missing, not done
        error = "unreadable" if len(piece) < end - start else self._transcribe_kept(piece, start, source, True)
        self.deferred.pop(0)
        if error is not None:
            self._record_failed(source, start, end, error)
        else:
            self._save_deferred()
        return True

    def _record_failed(self, source: str, start: int, end: int, error: str) -> bool:
        """A piece still missing at the end. It stays in deferred.json («kept») until the notes are saved or the
        audio is set aside (audit 8 re-check 4 #09): when finishing is cut off (a second crash), the next start
        tries it again instead of going on after the last saved line without it. True when that list is on disk."""
        self.failed.append((source, start / RATE, error))
        self.kept.append((source, start, end))
        return self._save_deferred()

    def _save_position(self, source: str | None = None, confirmed: bool = True) -> bool:
        """Move the confirmed position of ``source`` to where the transcription is, and write it. A piece passed
        unconfirmed (its text and the list that brings it back are both only in memory) holds the position of that
        track before it for good: a recovery then reads it again (a doubled line at worst, never a gap)."""
        if self.replay_only:
            return False
        if source is not None:
            if not confirmed:
                self._position_held.add(source)
            if source not in self._position_held:
                self.position[source] = self.done[source]
        try:
            from luxai.atomic_io import atomic_write_text
            atomic_write_text(self.folder / POSITION_FILE, json.dumps(self.position))
        except OSError:
            self.write_errors += 1
            return False
        return True

    def load_position(self) -> bool:
        """Recovery: go on from the confirmed position. Without the file (False) or with one that cannot be read, the
        tracks are read again from the beginning (lines already saved are not added twice, gaps are not left)."""
        try:
            data = json.loads((self.folder / POSITION_FILE).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return False
        except (OSError, ValueError):
            data = {}
        for source in self.sources:
            value = data.get(source, 0) if isinstance(data, dict) else 0
            samples = int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) \
                and value == value and 0 <= value < RATE * 3600 * MAX_HOURS * 2 else 0
            self.done[source] = self.position[source] = samples
        return True

    def _save_deferred(self):
        """The pieces still to try again (and those still missing) are kept next to the tracks: a recording
        recovered after a crash goes on from the last saved line, so without this file a piece before that line
        was skipped for good."""
        if self.replay_only or self._deferred_read_only:
            return False
        path = self.folder / DEFERRED_FILE
        pieces = self.deferred + self.kept
        try:
            if pieces:
                from luxai.atomic_io import atomic_write_text
                atomic_write_text(path, json.dumps([list(piece) for piece in pieces]))
            else:
                path.unlink(missing_ok=True)
        except OSError:
            self.write_errors += 1
            return False
        return True

    def load_deferred(self):
        """Recovery: the pieces a crashed session still had to try again (or had not read at all)."""
        try:
            rows = json.loads((self.folder / DEFERRED_FILE).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            rows = None
        corrupt = not isinstance(rows, list)
        seen = set(self.deferred)
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, list) or len(row) != 3:
                corrupt = True
                continue
            source, start, end = row
            if (not isinstance(source, str) or source not in self.done
                    or type(start) is not int or type(end) is not int
                    or not 0 <= start < end <= RATE * 3600 * MAX_HOURS * 2
                    or end - start > int(WINDOW_SECONDS * RATE)):
                corrupt = True
                continue
            piece = (source, start, end)
            if piece not in seen:
                self.deferred.append(piece)
                seen.add(piece)
        if corrupt:
            # Reread every interval from the tracks, including the valid deferred ranges.
            # The saved transcript is used for deduplication and the audio stays available for review.
            self.failed.append(("", 0.0, "deferred list: invalid entries"))
            self.deferred.clear()
            for source in self.sources:
                self.done[source] = self.position[source] = 0
            if not self._save_position():
                self._deferred_read_only = True
                self._position_held.update(self.sources)

    def remember_saved(self, lines: list[Line]):
        """Recovery: the lines already in transcript.jsonl. Audio read again (audit 8 re-check 7 #09: from the start
        when no position was confirmed) gives the same speech at the same moment — such a line (``same_reading``)
        is not added (nor written) a second time. Lines with times that are not finite are left out."""
        for line in lines:
            if not (math.isfinite(line.start) and math.isfinite(line.end)):
                continue
            slot = int(line.start // REREAD_SECONDS)
            self._saved.setdefault((line.source, slot), []).append(line)

    def _already_saved(self, line: Line) -> bool:
        if not self._saved or not math.isfinite(line.start):
            return False
        slot = int(line.start // REREAD_SECONDS)
        return any(same_reading(other, line)
                   for index in (slot - 1, slot, slot + 1) for other in self._saved.get((line.source, index), ()))

    def _read_piece(self, path: Path, source: str, ready: int, final: bool):
        """(end, error) of the next piece of ``source``: transcribed when it holds speech."""
        wanted = min(ready, int(WINDOW_SECONDS * RATE))
        audio = read_samples(path, self.done[source], wanted)
        if len(audio) < wanted:
            # audit 8 re-check 4 #09: the file size says the sound is there and the read gave less (an I/O error):
            # a failed piece — never «silence», which ended as «no speech» and the audio was deleted
            return wanted, "unreadable"
        end = cut_point(audio, final and ready <= WINDOW_SECONDS * RATE)
        piece = audio[:end]
        return end, (self._transcribe_kept(piece, self.done[source], source, final) if voiced(piece) else None)

    def _transcribe_kept(self, piece: np.ndarray, start: int, source: str, final: bool) -> str | None:
        """``_transcribe``, and a piece whose lines could not be written to transcript.jsonl stays in deferred.json
        («kept») until the notes are saved (audit 8 re-check 5 #09): its text exists only in memory, and a crash
        before the notes used to go on after the next saved line without it. When even that list cannot be
        written while recording, the piece is taken back (its lines and context undone) and «unsaved» is
        returned, so the position does not move past it."""
        mark = (len(self.lines), self.context[source], self.lines_unsaved)
        error = self._transcribe(piece, start / RATE, source)
        if error is not None or self.lines_unsaved == mark[2]:
            return error
        self.kept.append((source, start, start + len(piece)))
        if self._save_deferred():
            return None
        if final:  # the notes come right after and use the lines in memory; the position stays before the piece
            self._unconfirmed = True
            return None
        self.kept.pop()
        with self._lock:
            del self.lines[mark[0]:]
        self.context[source] = mark[1]
        return "unsaved"

    def _track_size(self, path: Path, source: str, final: bool) -> int:
        """Samples still to read in ``source``; a size that cannot be read is tried again later while recording and
        recorded as a missing part at the end — never an empty track (audit 8 re-check 5 #09)."""
        total = track_samples(path)
        if total is not None:
            return total - self.done[source]
        if final and source not in self._size_failed:
            self._size_failed.add(source)
            self.failed.append((source, self.done[source] / RATE, "unreadable size"))
        return 0

    def step(self, final: bool = False) -> bool:
        """One piece of the source that is most behind. False when nothing was ready."""
        if final and self._retry_deferred():
            return True
        for source in sorted(self.sources, key=lambda s: self.done[s]):
            path = self.folder / f"{source}.wav"
            ready = self._track_size(path, source, final)
            if ready <= 0 or (not final and ready < WINDOW_SECONDS * RATE):
                continue
            self._unconfirmed = False
            end, error = self._read_piece(path, source, ready, final)
            if error is not None:
                # audit 8 #09: the position moves on only after the piece was read (or found silent). While
                # recording, the same piece is tried again later (the model may still be loading); at the
                # end, a piece that still fails is recorded as missing instead of silently dropped.
                self._retries[source] += 1
                if not final and self._retries[source] < 3:
                    return False
                start = self.done[source]
                if final:
                    if not self._record_failed(source, start, start + end, error):
                        self._unconfirmed = True
                else:  # the recording goes on; this piece is tried once more at the end
                    self.deferred.append((source, start, start + end))
                    if not self._save_deferred():
                        # audit 8 re-check 3 #09: the position moves past a failed piece only once the list
                        # that brings it back is ON DISK — otherwise a crash now would skip it for good. The
                        # piece stays where it is (tried again next time, and at the end at the latest).
                        self.deferred.pop()
                        return False
            self._retries[source] = 0
            self.done[source] += end
            self._save_position(source, confirmed=not self._unconfirmed)
            return True
        return False

    def _transcribe(self, audio: np.ndarray, offset: float, source: str) -> str | None:
        """None when the piece was read, otherwise the error's name."""
        try:
            model = self.model_provider()
            from luxai.live_captions import level_up, trustworthy
            segments, _info = model.transcribe(
                level_up(audio), language=self.language, beam_size=self.beam_size, vad_filter=True,
                condition_on_previous_text=False, initial_prompt=self.context[source][-200:] or None,
                no_speech_threshold=0.6, log_prob_threshold=-1.0, compression_ratio_threshold=2.4)
            for segment in segments:
                text = " ".join(str(segment.text or "").split())
                if not text or invented(text) or not trustworthy(segment):
                    continue
                self.context[source] = (self.context[source] + " " + text)[-400:]
                for line in sentence_lines(offset + float(segment.start), offset + float(segment.end), source, text):
                    if self._already_saved(line):
                        continue
                    with self._lock:
                        self.lines.append(line)
                    self._save_line(line)
                    if self.on_line is not None:
                        self.on_line(line)
        except Exception as error:  # one bad piece must not stop the notes
            self.errors.append(type(error).__name__)
            return type(error).__name__
        return None

    def _save_line(self, line: Line):
        if self.replay_only:
            return  # Never append new JSON to an incomplete or unreadable last line.
        try:
            with open(self.folder / "transcript.jsonl", "a", encoding="utf-8") as handle:
                handle.write(json.dumps(line.__dict__, ensure_ascii=False) + "\n")
        except OSError:
            self.write_errors += 1
            self.lines_unsaved += 1


def merge_lines(*groups) -> list[Line]:
    """The saved transcript and the lines in memory together, each line once (audit 8 #10: a failed write
    used to leave only the first lines in the file, and the file alone was used)."""
    seen, merged = set(), []
    for group in groups:
        for line in group or ():
            key = (line.source, round(float(line.start), 2), line.text)
            if key not in seen:
                seen.add(key)
                merged.append(line)
    return sorted(merged, key=lambda item: (item.start, item.source))


def read_transcript(folder: Path) -> tuple[list[Line], bool]:
    """Decode each record independently. The flag distinguishes damage from silence."""
    lines = []
    damaged = False
    try:
        with (Path(folder) / "transcript.jsonl").open("rb") as source:
            for row in source:
                try:
                    data = json.loads(row.decode("utf-8"))
                    if (data["source"] not in ("mic", "system") or not isinstance(data["text"], str)
                            or not data["text"].strip()):
                        raise ValueError("Invalid transcript entry")
                    data["text"].encode("utf-8")
                    line = finite_line(data["start"], data["end"], data["source"], data["text"])
                    if line is None:
                        raise ValueError("Invalid times")
                    lines.append(line)
                    if not row.endswith(b"\n"):
                        damaged = True
                except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
                    damaged = True
    except FileNotFoundError:
        pass  # Silent recordings may never create a transcript.
    except OSError:
        damaged = True
    return lines, damaged


def load_lines(folder: Path) -> list[Line]:
    return read_transcript(folder)[0]


# --- the notes ---------------------------------------------------------------------------------------

HEADINGS = {
    "summary": ("Коротко", "In short", "Pe scurt"),
    "topics": ("Темы", "Topics", "Teme"),
    "decisions": ("Решения", "Decisions", "Decizii"),
    "tasks": ("Задачи", "Tasks", "Sarcini"),
    "questions": ("Открытые вопросы", "Open questions", "Întrebări deschise"),
    "transcript": ("Расшифровка", "Transcript", "Transcriere"),
    "title": ("Конспект", "Notes", "Rezumat"),
    "duration": ("Длительность", "Duration", "Durată"),
    "sources": ("Источники", "Sources", "Surse"),
    "made_by": ("Конспект составил", "Notes by", "Rezumat făcut de"),
    "no_ai": ("Нейросеть не подключена — ниже только расшифровка. Подключите облачный ИИ или локальную модель в "
              "настройках Jarvis, и конспект будет составляться сам.",
              "No AI is connected — below is only the transcript. Connect a cloud AI or a local model in Jarvis' "
              "settings and the notes will be written by themselves.",
              "Nu e conectat niciun AI — mai jos e doar transcrierea. Conectează un AI în cloud sau un model local în "
              "setările Jarvis și rezumatul se va face singur."),
    "nothing": ("В записи не распознано ни одной фразы.", "No speech was recognised in the recording.",
                "În înregistrare nu s-a recunoscut nicio frază."),
    "none": ("—", "—", "—"),
}
LANGUAGE_NAMES = {"ru": "Russian", "en": "English", "ro": "Romanian"}


def heading(key: str, language: str) -> str:
    return HEADINGS[key][LANG_INDEX.get(language, 0)]


def _task(language: str, partial: bool) -> str:
    name = LANGUAGE_NAMES.get(language, "the language of the transcript")
    scope = ("This is one part of a longer meeting; note only what is in this part." if partial else "")
    return ("You write meeting notes from a transcript (times in brackets, speakers before the colon; «Me» is the "
            "user). " + scope + " Write in " + name + ". Answer ONLY with JSON: "
            '{"summary": "2-4 sentences", "topics": ["..."], "decisions": ["..."], '
            '"tasks": [{"who": "", "what": "", "when": ""}], "questions": ["..."]}. '
            "Use only what was really said; leave a list empty when there is nothing. Keep each item short.")


def _merge_task(language: str) -> str:
    name = LANGUAGE_NAMES.get(language, "the same language")
    return ("You receive notes of the consecutive parts of ONE meeting as JSON objects. Merge them into one set "
            "of notes: remove repeats, keep every decision and task. Write in " + name + ". Answer ONLY with the "
            'same JSON shape: {"summary": "3-5 sentences", "topics": [], "decisions": [], '
            '"tasks": [{"who": "", "what": "", "when": ""}], "questions": []}.')


def parse_notes(answer: str) -> dict | None:
    """The JSON the AI answered (also inside ```json fences or with text around it), cleaned; None if unusable."""
    if not answer:
        return None
    text = str(answer)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None

    def strings(value):
        return [" ".join(str(item).split())[:300] for item in (value if isinstance(value, list) else [])
                if isinstance(item, (str, int, float)) and str(item).strip()][:40]

    tasks = []
    for item in data.get("tasks") if isinstance(data.get("tasks"), list) else []:
        if isinstance(item, dict) and str(item.get("what") or "").strip():
            tasks.append({key: " ".join(str(item.get(key) or "").split())[:200] for key in ("who", "what", "when")})
        elif isinstance(item, str) and item.strip():
            tasks.append({"who": "", "what": item.strip()[:200], "when": ""})
    notes = {"summary": " ".join(str(data.get("summary") or "").split())[:2000], "topics": strings(data.get("topics")),
             "decisions": strings(data.get("decisions")), "tasks": tasks[:40], "questions": strings(data.get("questions"))}
    return notes if notes["summary"] or any(notes[key] for key in ("topics", "decisions", "tasks", "questions")) else None


def split_transcript(text: str, size: int = SUMMARY_CHUNK) -> list[str]:
    """Pieces of whole lines, each at most ``size`` characters."""
    pieces, current = [], ""
    for row in text.splitlines():
        if current and len(current) + len(row) + 1 > size:
            pieces.append(current)
            current = ""
        current = (current + "\n" + row).strip("\n") if current else row[:size]
    if current:
        pieces.append(current)
    return pieces


def summarize(transcript: str, language: str, ask) -> tuple[dict | None, str]:
    """Notes from the transcript. ``ask(text, task) -> answer | None`` is the AI. Returns (notes, error code)."""
    if not transcript.strip():
        return None, "empty"
    pieces = split_transcript(transcript)
    parts = []
    for piece in pieces:
        notes = parse_notes(ask(piece, _task(language, len(pieces) > 1)) or "")
        if notes is not None:
            parts.append(notes)
    if not parts:
        return None, "no_answer"
    if len(parts) == 1:
        return parts[0], ""
    joined = json.dumps(parts, ensure_ascii=False)
    merged = parse_notes(ask(joined, _merge_task(language)) or "") if len(joined) <= 5900 else None
    if merged is not None:
        return merged, ""
    combined = {"summary": " ".join(part["summary"] for part in parts)[:2000],
                "topics": [], "decisions": [], "tasks": [], "questions": []}
    for part in parts:  # the AI could not merge: the parts one after another, nothing lost
        for key in ("topics", "decisions", "tasks", "questions"):
            combined[key].extend(part[key])
    return combined, ""


def notes_markdown(notes: dict | None, transcript: str, *, language: str, started: _dt.datetime, seconds: float,
                   sources: list[str], made_by: str = "", include_transcript: bool = True) -> str:
    h = lambda key: heading(key, language)  # noqa: E731
    index = LANG_INDEX.get(language, 0)
    source_names = {"mic": ("микрофон", "microphone", "microfon"), "system": ("звук компьютера", "PC sound", "sunetul PC")}
    rows = [f"# {h('title')} — {started.strftime('%d.%m.%Y %H:%M')}", "",
            f"**{h('duration')}:** {stamp(seconds)} · **{h('sources')}:** "
            + ", ".join(source_names[s][index] for s in sources), ""]
    if notes is None:
        rows += [f"> {h('no_ai') if transcript.strip() else h('nothing')}", ""]
    else:
        rows += [f"## {h('summary')}", "", notes["summary"] or h("none"), ""]
        for key in ("topics", "decisions", "questions"):
            rows += [f"## {h(key)}", ""] + ([f"- {item}" for item in notes[key]] or [h("none")]) + [""]
        rows += [f"## {h('tasks')}", ""]
        if notes["tasks"]:
            for task in notes["tasks"]:
                extra = " · ".join(part for part in (task.get("who"), task.get("when")) if part)
                rows.append(f"- [ ] {task['what']}" + (f" ({extra})" if extra else ""))
        else:
            rows.append(h("none"))
        rows.append("")
        if made_by:
            rows += [f"_{h('made_by')}: {made_by}_", ""]
    if include_transcript and transcript.strip():
        rows += [f"## {h('transcript')}", "", "```text", transcript, "```", ""]
    return "\n".join(rows)


def notes_folder(configured: str, language: str) -> Path:
    if configured:
        return Path(configured)
    name = {"ru": "Конспекты", "en": "Notes", "ro": "Rezumate"}.get(language, "Notes")
    return Path.home() / "Documents" / "Jarvis" / name


def safe_name(started: _dt.datetime, language: str) -> str:
    return f"{heading('title', language)} {started.strftime('%Y-%m-%d %H-%M')}.md"
