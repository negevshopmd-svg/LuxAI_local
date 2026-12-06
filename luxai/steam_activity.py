"""Steam downloads for the status island (0.4.3y): which game, how far, how fast, how long still.

Steam has no local API for this, and the app manifest is written only when an
update starts or stops, so the island follows Steam's own ``logs/content_log.txt``
(read-only, from where it is now): «update started : download A/B» gives the
start and the size, «Current download rate: X Mbps» comes once a minute, the
state lines tell downloading / verifying / installing / paused / finished.
Between the rate lines the progress is estimated from the last rate (shown with
«≈»). Nothing is written anywhere.
"""
from __future__ import annotations

import datetime as _dt
import re
import time
from pathlib import Path

LINE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] (.*)$")
STARTED = re.compile(r"AppID (\d+) update started : download (\d+)/(\d+), store \d+/\d+, reuse \d+/\d+, delta \d+/\d+, "
                     r"stage (\d+)/(\d+)")
# 0.4.5h: Workshop (mod) updates write «Workshop update changed» — they were not recognised, and the island stayed
# at «preparing 0 %» for good (RimWorld's mods, finished in a second)
CHANGED = re.compile(r"AppID (\d+) (App|Workshop) update changed : (.*)$")
RATE = re.compile(r"Current download rate: ([\d.]+) Mbps")
FINISHED = re.compile(r"AppID (\d+) finished update")
CANCELED = re.compile(r"AppID (\d+) update canceled")
SUSPENDED = re.compile(r"AppID (\d+) state changed : .*\(Suspended\)")
# Steam's scheduler closes EVERY update with this line — a Workshop update has no «finished update» line at all
SCHEDULER = re.compile(r"AppID (\d+) scheduler finished : (removed from|staying in) schedule \(result ([^,]+)")
STALE_SECONDS = 600  # no line for this long: Steam was closed or the log stopped
TAIL_ON_START = 300_000  # bytes of the log read at start: enough to find a download that is already running


def _when(text: str) -> float:
    try:
        return _dt.datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        return time.time()


def phase_of(flags: str) -> str:
    flags = flags.casefold()
    if "verifying" in flags or "validating" in flags:
        return "verifying"
    if "downloading" in flags:
        return "downloading"
    if "committing" in flags or "staging" in flags or "preallocating" in flags or "reconfiguring" in flags:
        return "installing"
    if flags.strip(" ,") == "none":
        return "stopped"
    return "preparing"


class SteamDownloads:
    """Feed it the log lines (``feed``) or let it read the log (``poll``); ``state()`` is what the island shows."""

    def __init__(self, log_path: Path | None = None):
        self.path = Path(log_path) if log_path else None
        self.offset = None
        self.app = None   # the download now: dict
        self.done: list[dict] = []  # finished since the last state() call
        self._partial = ""

    # -- reading -----------------------------------------------------------------------------------
    def _locate(self) -> Path | None:
        if self.path is None:
            from luxai.game_detect import SteamIndex
            root = SteamIndex().root()
            self.path = root / "logs" / "content_log.txt" if root else None
        return self.path

    def poll(self):
        path = self._locate()
        if path is None:
            return
        try:
            size = path.stat().st_size
        except OSError:
            return
        first_look = self.offset is None
        if self.offset is None or size < self.offset:
            self.offset = max(0, size - TAIL_ON_START) if self.offset is None else 0  # first look / log rotated
            self._partial = ""
            skip_first = self.offset > 0
        else:
            skip_first = False
        if size == self.offset:
            return
        try:
            with open(path, "rb") as handle:
                handle.seek(self.offset)
                data = handle.read(min(size - self.offset, 2_000_000))
        except OSError:
            return
        self.offset += len(data)
        text = self._partial + data.decode("utf-8", errors="replace")
        lines = text.split("\n")
        self._partial = lines.pop()  # an unfinished last line waits for the rest
        if skip_first and lines:
            lines.pop(0)  # we started in the middle of a line
        for line in lines:
            self.feed(line.rstrip("\r"))
        if skip_first or first_look:
            self.done = []  # 0.4.5h: what finished BEFORE Jarvis started is not announced again at every start

    def feed(self, line: str):
        match = LINE.match(line)
        if not match:
            return
        when, body = _when(match.group(1)), match.group(2)
        started = STARTED.search(body)
        if started:
            appid, got, total, staged, stage_total = started.groups()
            total_bytes = int(total) or int(stage_total)
            done_bytes = int(got) if int(total) else int(staged)
            self.app = {"appid": appid, "downloaded": float(done_bytes), "total": float(total_bytes), "rate": 0.0,
                        "at": when, "phase": "preparing", "started": when}
            return
        app = self.app
        rate = RATE.search(body)
        if rate and app is not None:
            self._advance(when)
            app["rate"] = float(rate.group(1)) * 1_000_000 / 8
            return
        for pattern, kind in ((FINISHED, "finished"), (CANCELED, "paused"), (SUSPENDED, "paused")):
            found = pattern.search(body)
            if found and app is not None and found.group(1) == app["appid"]:
                self._advance(when)
                if kind == "finished":
                    self._finish(when)
                else:
                    app["phase"], app["rate"] = "paused", 0.0
                return
        scheduled = SCHEDULER.search(body)
        if scheduled and app is not None and scheduled.group(1) == app["appid"]:
            self._advance(when)
            removed, result = scheduled.group(2) == "removed from", scheduled.group(3).strip()
            if removed and result == "No Error":
                self._finish(when)
            elif removed:
                self.app = None  # given up (an error): nothing more will come for it
            else:
                app["phase"], app["rate"] = "paused", 0.0  # «staying in schedule (result Suspended)»
            return
        changed = CHANGED.search(body)
        if changed and app is not None and changed.group(1) == app["appid"]:
            self._advance(when)
            if changed.group(2) == "Workshop":
                app["workshop"] = True
            phase = phase_of(changed.group(3))
            if phase == "stopped":
                app["phase"], app["rate"] = ("paused" if app["phase"] != "finished" else "finished"), 0.0
                return
            if app["phase"] == "downloading" and phase in ("installing", "verifying", "preparing"):
                # Steam drops «Downloading» only when every chunk is here: the download is complete, whatever the
                # once-a-minute rate let us estimate (0.4.4f: the island stayed at «≈201 / 470 MB» while Steam said done)
                app["estimate"], app["downloaded"], app["rate"] = app["downloaded"], app["total"], 0.0
                app["complete"] = True
            elif phase == "downloading" and app.pop("complete", False):
                app["downloaded"] = app.pop("estimate", app["downloaded"])  # it went on downloading after all
            app["phase"] = phase

    def _finish(self, when: float):
        app = self.app
        self.done.append({"appid": app["appid"], "total": app["total"], "seconds": when - app["started"],
                          "workshop": bool(app.get("workshop"))})
        self.app = None

    def _advance(self, when: float):
        """Bytes downloaded since the last line, at the last known rate."""
        app = self.app
        if app is None:
            return
        if app["phase"] == "downloading" and app["rate"] > 0:
            app["downloaded"] = min(app["total"], app["downloaded"] + app["rate"] * max(0.0, when - app["at"]))
        app["at"] = when

    # -- what the island shows ------------------------------------------------------------------
    def state(self, now: float | None = None) -> dict | None:
        app = self.app
        if app is None:
            return None
        now = time.time() if now is None else now
        downloaded = app["downloaded"]
        if app["phase"] == "downloading" and app["rate"] > 0:
            downloaded = min(app["total"], downloaded + app["rate"] * max(0.0, min(now - app["at"], 180)))
        left = max(0.0, app["total"] - downloaded)
        eta = left / app["rate"] if app["rate"] > 0 and app["phase"] == "downloading" else None
        quiet = now - app["at"] > STALE_SECONDS
        if quiet and app["phase"] == "preparing":
            return None  # 0.4.5h: «preparing» with nothing more for 10 min is over (a paused one stays: Steam keeps it)
        stale = app["phase"] == "downloading" and quiet  # Steam closed or the log stopped
        return {"appid": app["appid"], "phase": "paused" if stale else app["phase"], "downloaded": downloaded,
                "total": app["total"], "rate": 0.0 if stale else app["rate"], "eta": None if stale else eta,
                "complete": bool(app.get("complete")), "workshop": bool(app.get("workshop"))}

    def take_done(self) -> list[dict]:
        done, self.done = self.done, []
        return done


def human_bytes(value: float, language: str) -> str:
    """Sizes as Steam itself shows them (1 MB = 1024² bytes, one decimal), so both windows give the same number."""
    units = {"ru": ("МБ", "ГБ"), "en": ("MB", "GB"), "ro": ("MB", "GB")}.get(language, ("MB", "GB"))
    mega = value / 1024 ** 2
    text = f"{mega / 1024:.1f} {units[1]}" if mega >= 1000 else f"{mega:.1f} {units[0]}"
    return text.replace(".", ",") if language != "en" else text


def human_rate(value: float, language: str) -> str:
    unit = {"ru": "МБ/с", "en": "MB/s", "ro": "MB/s"}.get(language, "MB/s")
    number = value / 1e6
    text = f"{number:.1f}" if number < 10 else f"{number:.0f}"
    return f"{text.replace('.', ',') if language != 'en' else text} {unit}"


def human_eta(seconds: float | None, language: str) -> str:
    if seconds is None:
        return ""
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes = max(1, rest // 60) if not hours else rest // 60
    h, m = {"ru": ("ч", "мин"), "en": ("h", "min"), "ro": ("h", "min")}.get(language, ("h", "min"))
    return f"{hours} {h} {minutes:02d} {m}" if hours else f"{minutes} {m}"
