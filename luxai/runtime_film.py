"""Browser extension bridge, playback synchronisation and buffered captions."""
from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Qt

from luxai.runtime_common import _tr3
from luxai.ui_dialogs import MessageBox as QMessageBox


class FilmMixin:
    def _film_init(self):
        self._film_report.connect(self._on_film_report)
        self._film_error.connect(self._on_film_error)
        self._extension_hello.connect(self._on_extension_hello)
        self._extension_dialog = None
        self._extension_offered = False  # asked once per session at most
        self._film_bridge = None
        self._film = None          # (key, clock, timeline, transcriber) of the film being prepared
        self._film_active = False  # prepared lines are on the bar now
        self._film_shown = None
        self._film_doc = ""           # the browser document of the film being prepared
        self._film_looked_at = False  # its tab is the one the user looks at
        self._film_live_browser = None  # (tab, frame, document, last report) for live-only players
        self._film_closed_docs = {}   # documents closed: their late reports are ignored (audit 4 #4)
        self._film_doc_seq = {}
        self._extension_contact = 0.0  # last report of the extension in this session (monotonic)
        self._pairing_error = ""
        self._film_timer = QTimer(self)
        self._film_timer.setInterval(80)  # words appear in step with the film
        self._film_timer.timeout.connect(self._film_tick)

    # -- film captions in advance (Chrome extension) --
    def _pairing_token(self) -> str:
        """The secret in browser_extension/pairing.json that only our own extension can read (audit 3 #2).
        "" when the file cannot be written: the bridge then does not start and the guide says why (audit 4 #7)."""
        from luxai.film_captions import pairing_token
        from luxai.ui_browser_extension import FOLDER
        try:
            token = pairing_token(FOLDER)
        except OSError as error:
            import logging
            logging.getLogger(__name__).warning("Browser extension pairing: %s", error)
            self._pairing_error = str(error)
            return ""
        self._pairing_error = ""
        return token

    def _retry_film_bridge(self, retry: int):
        if self._film_bridge is None and self.enabled("live_captions") and not getattr(self, "_stopping", False):
            self._start_film_bridge(retry)

    def _new_film_bridge(self):
        token = self._pairing_token()
        if not token:
            return None
        from luxai.film_captions import BridgeServer
        bridge = BridgeServer(self._worker_callback("_film_report"), on_hello=self._worker_callback("_extension_hello"), token=token,
                              on_preroll=self._browser_opening_ready, on_underrun=self._browser_underrun)
        return bridge if bridge.start() else None

    BRIDGE_RETRIES = 10  # × 300 ms: the previous bridge frees the port within about a second
    BRIDGE_RETRY_MS = 300

    def _start_film_bridge(self, retry: int = 0):
        if not self.settings("live_captions").get("browser_films", True):
            return
        if self._film_bridge is None:
            self._film_bridge = self._new_film_bridge()
            if self._film_bridge is None and not getattr(self, "_pairing_error", "") and retry < self.BRIDGE_RETRIES:
                # Switched off and on quickly: the old bridge may still hold the port (audit 5 #3).
                QTimer.singleShot(self.BRIDGE_RETRY_MS, lambda: self._retry_film_bridge(retry + 1))
                return
        if self._film_bridge is not None:
            # The extension sends the player's state only while Jarvis shows captions (audit 4 #14).
            self._film_bridge.want = self.captions_visible
            mode = str(self.settings("live_captions").get("film_wait", "start"))
            # Explicit video translation keeps a reserve during playback, unless pauses were disabled.
            self._film_bridge.wait_mode = "always" if self._caption_session_target and mode == "start" else mode
            self._film_bridge.precise_start = bool(self._caption_target()
                and self.settings("live_captions").get("film_model", "precise") == "precise")
        if self._film_bridge is not None and self.captions_visible and not self._film_timer.isActive():
            self._film_timer.start()

    def _stop_film(self, keep_bridge: bool = False):
        """Stop preparing (and showing) film lines; ``keep_bridge`` keeps listening for the extension."""
        self._film_timer.stop()
        self._film_live_browser = None
        if self._film_bridge is not None:
            self._film_bridge.want = False
        if not keep_bridge:
            bridge, self._film_bridge = self._film_bridge, None
            if bridge is not None:
                bridge.stop()
        film, self._film = self._film, None
        if film is not None:
            film[3].stop()
        self._set_film_active(False)

    # -- the browser extension: installed? --
    EXTENSION_FRESH_DAYS = 30

    def extension_installed(self) -> bool:
        """Seen within the last 30 days (a removed extension stops counting; Jarvis offers it again)."""
        meta = (getattr(self.host, "cfg", {}) or {}).get("extensions_meta", {})
        seen = meta.get("browser_extension_seen") if isinstance(meta, dict) else None
        if not isinstance(seen, dict):
            return False
        at = seen.get("at")
        # An entry without a date (an older version) proves nothing: offered again (audit 4 #10).
        return isinstance(at, (int, float)) and 0 <= time.time() - at < self.EXTENSION_FRESH_DAYS * 86400

    def extension_contacted(self, within: float = 120.0) -> bool:
        """The extension talked to THIS Jarvis session recently (the guide turns green only then)."""
        contact = getattr(self, "_extension_contact", 0.0)
        return bool(contact) and time.monotonic() - contact <= within

    def _remember_extension(self, info: dict):
        self._extension_contact = time.monotonic()  # last contact: memory only, every report
        cfg = getattr(self.host, "cfg", None)
        if not isinstance(cfg, dict):
            return
        meta = cfg.setdefault("extensions_meta", {})
        old = meta.get("browser_extension_seen") if isinstance(meta.get("browser_extension_seen"), dict) else {}
        value = {"version": str(info.get("version", "") or old.get("version", ""))[:16],
                 "browser": info.get("browser", old.get("browser", "chrome")), "at": int(time.time())}
        changed = {k: v for k, v in old.items() if k != "at"} != {k: v for k, v in value.items() if k != "at"}
        saved = old.get("at")
        stale = not isinstance(saved, (int, float)) or time.time() - saved > 86400
        # The saved date changes only when it is written to disk, so «once a day» really adds up (audit 4 #10).
        if changed or stale:
            meta["browser_extension_seen"] = value
            if hasattr(self.host, "save_extensions_meta") and self.host.save_extensions_meta() is False:
                # Not written (disk full, locked): the old entry stays, so the next contact tries again
                # instead of waiting a day (audit 5 #15).
                if old:
                    meta["browser_extension_seen"] = old
                else:
                    meta.pop("browser_extension_seen", None)

    def _note_extension_alive(self):
        self._remember_extension({})

    def _on_extension_hello(self, info):
        info = info if isinstance(info, dict) else {}
        self._remember_extension(info)
        dialog = self._extension_dialog
        if dialog is not None:
            try:
                dialog.connected(info)
            except RuntimeError:
                self._extension_dialog = None

    def _offer_browser_extension(self):
        """At captions start: offer the extension once (Yes / Later / Never) when it is not installed yet."""
        from luxai.ui_browser_extension import find_browser
        cfg = getattr(self.host, "cfg", None)
        meta = cfg.get("extensions_meta", {}) if isinstance(cfg, dict) else {}
        if (self._extension_offered or self.extension_installed() or not self.captions_visible
                or not self.settings("live_captions").get("browser_films", True)
                or (isinstance(meta, dict) and meta.get("browser_extension_never")) or find_browser() is None):
            return
        self._extension_offered = True
        box = QMessageBox()
        box.setWindowTitle("Jarvis")
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.setText(_tr3("Установить расширение Jarvis для Chrome?",
                         "Install the Jarvis extension for Chrome?",
                         "Instalez extensia Jarvis pentru Chrome?", self.language))
        box.setInformativeText(_tr3(
            "С ним субтитры фильмов в браузере готовятся заранее: каждое слово появляется ровно тогда, когда его "
            "произносят, с готовым переводом. Без него субтитры работают как сейчас (с задержкой ~1–2 с).",
            "With it, captions of films in the browser are prepared in advance: every word appears exactly when it "
            "is spoken, already translated. Without it, captions work as now (~1-2 s behind).",
            "Cu ea, subtitrările filmelor din browser se pregătesc din timp: fiecare cuvânt apare exact când e rostit, "
            "deja tradus. Fără ea, subtitrările merg ca acum (cu ~1–2 s întârziere).", self.language))
        yes = box.addButton(_tr3("Да, установить", "Yes, install", "Da, instalează", self.language),
                            QMessageBox.ButtonRole.AcceptRole)
        box.addButton(_tr3("Позже", "Later", "Mai târziu", self.language), QMessageBox.ButtonRole.RejectRole)
        never = box.addButton(_tr3("Больше не спрашивать", "Don't ask again", "Nu mai întreba", self.language),
                              QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(yes)
        box.exec()
        if box.clickedButton() is yes:
            self.open_browser_extension()
        elif box.clickedButton() is never and isinstance(cfg, dict):
            cfg.setdefault("extensions_meta", {})["browser_extension_never"] = True
            if hasattr(self.host, "save_extensions_meta"):
                self.host.save_extensions_meta()

    def _film_key(self, report):
        """One film = one player: tab, page, frame, length, address and the settings that shape the lines
        (spoken language, translation) — a change of any of them prepares the film again (audit 3 #8, #20)."""
        settings = self.settings("live_captions")
        return (report["tab"], report["page"], report.get("frame", 0), round(report["duration"]),
                report.get("src", ""), report.get("session", 0), self._caption_language(), self._caption_target(),
                settings.get("film_model", "precise"), settings.get("film_ahead", "180"),
                report["track"][0] if report.get("track") else None, report.get("doc", ""))  # another document (a reload) is another session (audit 5 #6)

    def _film_report_late(self, report) -> bool:
        """A report of a closed document, or older than one already handled (audit 4 #4)."""
        closed = self.__dict__.setdefault("_film_closed_docs", {})
        order = self.__dict__.setdefault("_film_doc_seq", {})
        doc = report.get("doc", "")
        if report.get("event") == "closed":
            for item in report.get("docs", []) or ([doc] if doc else []):
                closed[item] = time.monotonic()
            while len(closed) > 200:
                closed.pop(next(iter(closed)))
            return False
        if not doc:
            return False
        if doc in closed:
            return True
        seq = report.get("seq", 0)
        if seq and seq <= order.get(doc, 0):
            return True
        order[doc] = seq
        while len(order) > 200:
            order.pop(next(iter(order)))
        return False

    def _on_film_report(self, report):
        """A player report (Qt thread): follow ONE player, prepare its film, stop when it goes away."""
        film = self._film
        if self._film_report_late(report):
            return
        if report.get("event") == "closed":
            docs = report.get("docs", [])
            if film is not None and film[0][0] == report["tab"] and (not docs or self._film_doc in docs):
                self._drop_film()  # the tab was closed or left the page (audit 3 #14)
            live = self._film_live_browser
            if live is not None and live[0] == report["tab"] and (not docs or live[2] in docs):
                self._film_live_browser = None
            return
        self._note_extension_alive()
        # Installing the extension only confirms it; media is accepted only with the option on (audit 3 #15).
        if (not self.captions_visible or self._film_bridge is None
                or not self.settings("live_captions").get("browser_films", True)):
            return
        looked_at = report.get("visible", True) and report.get("focused", False)
        from luxai.film_captions import TrackTranscriber
        if report.get("track") and not report.get("ended"):
            self._on_buffered_browser_audio(report, looked_at)
            return
        if (film is not None and isinstance(film[3], TrackTranscriber)
                and (report["tab"], report.get("doc", "")) == (film[0][0], self._film_doc)):
            self._drop_film()
            film = None
        if self._prefer_live_browser_audio(report, looked_at):
            return
        from luxai.film_captions import BufferedFilmTranscriber

        key = self._film_key(report)
        if report.get("visible", True) and report.get("active", looked_at) and (
            report.get("buffer") or (film is not None and film[0] == key
                                     and isinstance(film[3], BufferedFilmTranscriber))
        ):
            self._on_buffered_browser_audio(report, looked_at)
            return
        candidates = list(report.get("media") or [])
        if not candidates:
            return
        stalled = report.get("stalled", False)
        ended = report.get("ended", False)
        if film is not None and film[0] == key and not film[3].stopped:
            film[1].update(report["time"], report["paused"], report["rate"], report["duration"],
                           stalled=stalled, ended=ended, preroll=report.get("preroll", False))
            self._film_looked_at = looked_at
            return
        if film is not None and (film[0][0], film[0][2]) != (key[0], key[2]) and not film[3].stopped:
            # Another tab or frame (an ad, a background tab): it takes over only when it plays and either
            # the current player does not, or the user is looking at the new one and not the old (audit 4 #6).
            current_plays = film[1].alive() and not film[1].paused
            chosen = looked_at and not getattr(self, "_film_looked_at", False)
            opening = report.get("preroll") and report.get("active", looked_at)
            if ended or (not opening and (report["paused"] or (current_plays and not chosen))):
                return
        if self._film_waiting(key):
            return  # this film failed a moment ago: no new attempt yet (audit 3 #10)
        self._start_film(key, report, candidates)
        self._film_looked_at = looked_at

    def _prefer_live_browser_audio(self, report, looked_at: bool) -> bool:
        from luxai.film_captions import GONE_SECONDS, uses_live_audio

        selection = self._film_live_browser
        key = (report["tab"], report.get("frame", 0), report.get("doc", ""))
        now = time.monotonic()
        if uses_live_audio(report.get("page", "")):
            active = report.get("active", looked_at) and report.get("visible", True)
            if active and not report.get("ended", False):
                self._film_live_browser = (*key, now)
                self._on_buffered_browser_audio(report, looked_at)
            elif selection is not None and selection[:3] == key:
                self._film_live_browser = None
                if self._film is not None and self._film[0][0] == key[0] and self._film_doc == key[2]:
                    self._drop_film()
            return True
        if selection is not None:
            if now - selection[3] <= GONE_SECONDS and not looked_at:
                return True  # an off-screen film must not pause live captions for the selected tab
            self._film_live_browser = None
        return False

    def _on_buffered_browser_audio(self, report, looked_at: bool):
        from luxai.film_captions import BufferedFilmTranscriber

        film = self._film
        key = self._film_key(report)
        packet = report.get("track") or report.get("buffer")
        if film is None or film[0] != key or not isinstance(film[3], BufferedFilmTranscriber) or film[3].stopped:
            if film is not None:
                self._drop_film()
            # A failed HTTP fetch (e.g. a cookie-protected player) must not block the
            # browser's own audio arriving a moment later for this same video.
            if packet is None or self._film_waiting(("buffer", key)):
                return  # no buffered audio yet: keep the ordinary live captions visible
            self._start_film(key, report, [], buffered=True)
            film = self._film
        else:
            film[1].update(report["time"], report["paused"], report["rate"], report["duration"],
                           stalled=report.get("stalled", False), ended=report.get("ended", False),
                           preroll=report.get("preroll", False))
        self._film_looked_at = looked_at
        if packet is not None:
            film[3].submit(packet)

    def _start_film(self, key, report, candidates, *, buffered: bool = False):
        from luxai.film_captions import BufferedFilmTranscriber, CueTimeline, FilmTranscriber, PlayerClock
        from luxai.live_captions import caption_model
        self._drop_film()
        clock, timeline = PlayerClock(), CueTimeline()
        target = self._caption_target()
        from luxai.translation import CaptionTranslator
        translate = CaptionTranslator(target) if target else None
        # «Precise»: large-v3-turbo once it is ahead of the player; «Fast»: small only — lighter on a slow
        # PC (audit 3 #22). The fast model always does the catching up.
        fast = lambda: caption_model("small", threads=6)  # noqa: E731
        precise = fast if self.settings("live_captions").get("film_model", "precise") == "fast" \
            else (lambda: caption_model("large-v3-turbo", threads=8))
        worker_type = BufferedFilmTranscriber if buffered else FilmTranscriber
        if report.get("track"):
            from luxai.film_captions import TrackTranscriber
            worker_type = TrackTranscriber
        transcriber = worker_type(candidates, report["page"], clock, timeline, precise,
                                      language=self._caption_language(), translate=translate,
                                      on_error=self._worker_callback("_film_error"), video_duration=report["duration"],
                                      fast_model_provider=fast, ahead_seconds=self._film_ahead_seconds())
        transcriber.precise_opening = bool(getattr(self._film_bridge, "precise_start", False)
            and getattr(self._film_bridge, "wait_mode", "") == "always")
        self._film = (key, clock, timeline, transcriber)
        self._film_doc = report.get("doc", "")
        clock.update(report["time"], report["paused"], report["rate"], report["duration"],
                     stalled=report.get("stalled", False), ended=report.get("ended", False),
                     preroll=report.get("preroll", False))
        transcriber.start()

    def _reported_film(self, report):
        """Select only the visible player that owns the current preparation worker."""
        film = self._film
        if film is None or not report.get("active") or not report.get("visible"):
            return None
        key, _clock, timeline, worker = film
        identity = (report["tab"], report.get("frame", 0), report.get("doc", ""), report.get("session", 0))
        if worker.stopped or identity != (key[0], key[2], key[-1], key[5]):
            return None
        return timeline, worker

    def _browser_underrun(self, report) -> bool:
        film = self._reported_film(report)
        if film is None or report.get("stalled") or report.get("ended"):
            return False
        timeline, worker = film
        position = report["time"]
        # Allow a heartbeat and the worker response before the reserve actually runs out.
        rate = min(4.0, max(1.0, report.get("rate", 1.0)))
        available = getattr(worker, "audio_range", None)
        if available is None:
            if not worker.ready.is_set():
                return False
            available = (0, worker.video_duration)
        begin, end = available
        return (begin <= position + 0.15 and end >= position + 6 * rate
                and timeline.covered_until(position) < position + 2.5 * rate)

    def _browser_opening_ready(self, report) -> bool | None:
        film = self._reported_film(report)
        if film is None:
            return None
        timeline, worker = film
        from luxai.film_captions import (BROWSER_AHEAD_SECONDS, EDGE_SECONDS, OPENING_RESERVE_SECONDS,
                                         SEEK_RESERVE_SECONDS)
        position = report["time"]
        # The first lines and a short reserve are enough to start: the worker stays ahead while it plays.
        # After a jump only the first phrase of the new place is awaited.
        reserve = SEEK_RESERVE_SECONDS if report.get("preroll_kind") == "seek" else OPENING_RESERVE_SECONDS
        reserve *= min(4.0, max(1.0, report.get("rate", 1.0)))
        target = position + min(BROWSER_AHEAD_SECONDS, worker.ahead_seconds, reserve)
        if worker.video_duration:
            target = min(target, worker.video_duration)
        audio_range = getattr(worker, "audio_range", None)
        if audio_range is not None:
            begin, available = audio_range
            if begin > position + 0.5 or available <= position:
                return False
            target = min(target, max(position, available - 2 * EDGE_SECONDS))
        if getattr(worker, "waiting_for_audio", False):
            # A paused player may withhold its next append. Resume on a useful reserve
            # when the recognizer has exhausted this snapshot, even with a cut final phrase.
            target = min(target, position + 12 * min(4.0, max(1.0, report.get("rate", 1.0))))
        until = timeline.covered_until(position + 0.12)
        if report.get("preroll_kind") == "seek" and until > position + 1.0 \
                and timeline.opening_ready(position, allow_silence=True):
            return True  # after a jump the first phrase is enough: the worker keeps ahead while it plays
        return until + 0.15 >= target and timeline.opening_ready(position, allow_silence=True, until=target)

    def _film_ahead_seconds(self) -> float:
        """How far ahead the film is prepared (audit 4 #17): less means less separate download and CPU."""
        try:
            return float(self.settings("live_captions").get("film_ahead", "180"))
        except (TypeError, ValueError):
            return 180.0

    def _drop_film(self):
        film, self._film = self._film, None
        if film is not None:
            film[3].stop()
            if film[3].failed:
                from luxai.film_captions import BufferedFilmTranscriber
                self._film_failed(("buffer", film[0]) if isinstance(film[3], BufferedFilmTranscriber) else film[0])
        self._set_film_active(False)

    def _film_failed(self, key):
        """Remember a failed film: tried again after 30 s, 60 s, 2 min … up to 10 min."""
        failures = getattr(self, "_film_failures", None)
        if failures is None:
            failures = self._film_failures = {}
        count = failures.get(key, (0, 0.0))[0] + 1
        failures[key] = (count, time.monotonic() + min(600.0, 30.0 * 2 ** (count - 1)))

    def _film_waiting(self, key) -> bool:
        entry = getattr(self, "_film_failures", {}).get(key)
        return bool(entry) and time.monotonic() < entry[1]

    def _on_film_error(self, error: str):
        # Not usable (protected or refused media): the normal live captions simply continue.
        import logging
        logging.getLogger(__name__).info("Film captions: %s", error)

    def _film_tick(self):
        film = self._film
        bar = self._captions_bar
        if film is not None and ((film[3].stopped and film[3].failed) or film[1].gone()):
            self._drop_film()  # failed (wait before retrying) or the browser stopped reporting (audit 3 #11, #14)
            film = None
        if film is None or bar is None or not film[1].alive():
            self._set_film_active(False)
            return
        position = film[1].position()
        if film[1].preroll:
            if self._film_active and bar.lines:
                bar.lines = []
                bar.line_reveal = []
                bar.reveal = {}
                self._film_shown = None
                self._film_shown_keys = set()
                bar.show_text()
            self._set_film_active(True)  # reserve CPU for the worker while the browser holds playback
            return
        cues = film[2].lines_at(position, keep=bar.max_lines)
        if not film[2].is_covered(position) and not any(cue.provisional and cue.end > position for cue in cues):
            self._set_film_active(False)
            worker = film[3]
            begin, end = getattr(worker, "audio_range", (0.0, 0.0))
            if (self._captions_engine is not None and begin <= position < end - 2
                    and time.monotonic() < getattr(worker, "priority_until", 0)):
                # Both paths use the same local recognizer. Keep the loopback worker
                # from taking its next turn while this playable audio is being prepared.
                self._captions_engine.paused = True
            return
        self._set_film_active(True)
        # Words appear as they are spoken in the film (the rest of the line waits invisible).
        # Audit 7 #36: two lines with the same words (a repeated «Yes.») are two cues; each keeps its own
        # progress, keyed by (text, start) — a dict by text merged them and mixed up their timing.
        kept = getattr(self, "_film_shown_keys", set())
        cues = [cue for cue in cues if position < cue.end or (cue.text, cue.start) in kept]
        pairs = [(cue, cue.shown(position)) for cue in cues]
        pairs = [(cue, cut) for cue, cut in pairs if cut[0] or cut[1]]
        shown = [(cue.text, cue.start, cue.translation, cut) for cue, cut in pairs]
        if shown != self._film_shown:
            self._film_shown = shown
            self._film_shown_keys = {(cue.text, cue.start) for cue, _cut in pairs}
            bar.reveal = {cue.text: cut for cue, cut in pairs}
            bar.line_reveal = [cut for _cue, cut in pairs]
            bar.lines = [(cue.text, cue.translation) for cue, _cut in pairs]
            bar.partial = ""
            bar.partial_translation = ""
            bar.show_text()

    def _set_film_active(self, active: bool):
        engine = self._captions_engine
        if engine is not None:
            engine.paused = active  # also a live engine restarted meanwhile (settings changed)
        if active == self._film_active:
            return
        self._film_active = active
        self._cap_phrase += 1
        self._cap_last_draft = ("", "")
        self._film_shown = None
        self._film_shown_keys = set()
        if self._captions_bar is not None:
            self._captions_bar.reveal = {}
            self._captions_bar.line_reveal = []
        bar = self._captions_bar
        if bar is not None:
            bar.lines = []
            bar.partial = ""
            bar.partial_translation = ""
            bar.show_text()

    def open_browser_extension(self):
        """The guided installation window: opens the extensions page, copies the folder path, turns green
        by itself when the extension reports (the bridge listens while the window is open)."""
        from luxai.ui_browser_extension import ExtensionInstallDialog
        dialog = self._extension_dialog
        try:
            if dialog is not None and dialog.isVisible():
                dialog.raise_()
                dialog.activateWindow()
                return
        except RuntimeError:
            pass
        dialog = ExtensionInstallDialog(self.language)
        dialog.destroyed.connect(lambda *_: setattr(self, "_extension_dialog", None))
        self._extension_dialog = dialog
        dialog.finished.connect(self._extension_guide_closed)
        dialog.show()
        self._start_film_bridge_for_install(dialog)
        if self._film_bridge is None and getattr(self, "_pairing_error", ""):
            return
        dialog.start()
        if self._film_bridge is not None and self.extension_contacted():
            meta = (getattr(self.host, "cfg", {}) or {}).get("extensions_meta", {})
            dialog.connected(meta.get("browser_extension_seen") if isinstance(meta, dict) else None)

    def _extension_guide_closed(self, *_):
        """The bridge opened only for the guide closes with it (audit 3 #15)."""
        if not (self.enabled("live_captions") and self.settings("live_captions").get("browser_films", True)):
            if self._film_bridge is not None:
                self._stop_film()

    def _start_film_bridge_for_install(self, dialog, retry: int = 0):
        if (getattr(self, "_stopping", False) or dialog is not self._extension_dialog
                or not dialog.isVisible() or self._film_bridge is not None):
            return
        self._film_bridge = self._new_film_bridge()
        if self._film_bridge is not None:
            if self.enabled("live_captions") and self.settings("live_captions").get("browser_films", True):
                self._start_film_bridge()  # also enable reports if captions were already showing
        elif getattr(self, "_pairing_error", ""):
            dialog.pairing_failed()
        elif retry < self.BRIDGE_RETRIES:
            QTimer.singleShot(self.BRIDGE_RETRY_MS, lambda: self._start_film_bridge_for_install(dialog, retry + 1))
        else:
            dialog.port_unavailable()
