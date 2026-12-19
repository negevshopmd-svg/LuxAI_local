"""Timers, alarms, ringing, snoozing and active-time breaks."""
from __future__ import annotations

import datetime as _dt
import sys
import threading
import time

from PySide6.QtCore import QTimer

from luxai.runtime_common import _tr3
from luxai.runtime_desktop import foreground_is_fullscreen, idle_seconds
from luxai.runtime_helpers import (
    BREAK_ACTIVE_IDLE, BREAK_IDLE_RESET, BREAK_KINDS, BREAK_RESUME_DELAY, BREAK_SNOOZE, break_message,
    break_title,
)
from luxai.runtime_widgets import BreakCard, RingDialog


class ReminderMixin:
    def _reminders_init(self):
        self._active_seconds = 0.0
        self._break_index = 0
        self._last_tick = time.monotonic()
        self._break_timer = QTimer(self)
        self._break_timer.setInterval(5_000)
        self._break_timer.timeout.connect(self._tick_breaks)
        self.break_active = {kind: 0.0 for kind in BREAK_KINDS}
        self._break_due: list[str] = []
        self._break_card = None
        self._break_card_kind = ""
        self._break_silenced = False
        self._break_resume_at = 0.0
        self._timer_store = None
        self._timer_tick = QTimer(self)
        self._timer_tick.setInterval(1000)
        self._timer_tick.timeout.connect(self._check_timers)
        self._ringing: list = []  # (timer, dialog)
        self._ring_until = 0.0
        self._ring_beeper = QTimer(self)
        self._ring_beeper.setInterval(1400)
        self._ring_beeper.timeout.connect(self._ring_beep)
        self._break_card_test = False

    # -- timers and alarms --
    @property
    def timer_store(self):
        if self._timer_store is None:
            from luxai.command_registry import DATA_DIR
            from luxai.timers import TimerStore
            self._timer_store = TimerStore(getattr(self, "timers_path", None) or DATA_DIR / "timers.json")
            if self._timer_store.damaged_copy is not None:  # audit 8 #18
                self._notify(_tr3("Файл таймеров был повреждён. Его копия сохранена: ",
                                  "The timers file was damaged. A copy of it is kept: ",
                                  "Fișierul cronometrelor era deteriorat. O copie a lui e păstrată: ", self.language)
                             + str(self._timer_store.damaged_copy))
        return self._timer_store

    def _apply_timers(self):
        if self.enabled("timers"):
            if not self._timer_tick.isActive():
                self._timer_tick.start()
                QTimer.singleShot(0, self._check_timers)  # ring alarms missed while closed
        else:
            self._timer_tick.stop()
            if self._ringing:
                self.stop_ringing()  # turning the extension off silences a ringing alarm too (audit #19)

    def _words(self, key, **values):
        words = {
            "timer_set": ("Таймер на {d} запущен.", "Timer for {d} started.", "Cronometru de {d} pornit."),
            "remind_set": ("Напомню через {d}: {label}.", "I'll remind you in {d}: {label}.", "Îți amintesc în {d}: {label}."),
            "alarm_set": ("Будильник поставлен на {t}{day}.", "Alarm set for {t}{day}.", "Alarmă setată la {t}{day}."),
            "tomorrow": (" (завтра)", " (tomorrow)", " (mâine)"),
            "cancel_one": ("Отменил: {what}.", "Cancelled: {what}.", "Anulat: {what}."),
            "cancel_n": ("Отменено: {n}.", "Cancelled: {n}.", "Anulate: {n}."),
            "none": ("Нет активных таймеров и будильников.", "No active timers or alarms.", "Nu există cronometre sau alarme active."),
            "timer_name": ("таймер на {d}", "{d} timer", "cronometru de {d}"),
            "alarm_name": ("будильник на {t}", "alarm at {t}", "alarmă la {t}"),
            "left": ("{what}: осталось {left}", "{what}: {left} left", "{what}: au mai rămas {left}"),
            "ring_timer": ("Время вышло: таймер на {d}.", "Time is up: {d} timer.", "Timpul a expirat: cronometru de {d}."),
            "ring_remind": ("Напоминание: {label}.", "Reminder: {label}.", "Memento: {label}."),
            "ring_alarm": ("Будильник: {t}.", "Alarm: {t}.", "Alarmă: {t}."),
            "title_timer": ("Таймер", "Timer", "Cronometru"),
            "title_alarm": ("Будильник", "Alarm", "Alarmă"),
            "snooze": ("Отложить на {n} мин", "Snooze {n} min", "Amână {n} min"),
            "stop": ("Стоп", "Stop", "Stop"),
            "too_many": ("Слишком много таймеров (максимум 20).", "Too many timers (20 at most).", "Prea multe cronometre (maximum 20)."),
            "save_failed": ("Не удалось сохранить таймеры (ошибка диска) — ничего не изменено.",
                            "Could not save the timers (disk error) — nothing was changed.",
                            "Nu am putut salva cronometrele (eroare de disc) — nu s-a schimbat nimic."),
            "disabled": ("Таймеры выключены. Включите «Таймеры и будильники» в Расширениях.",
                         "Timers are off. Turn on “Timers and alarms” in Extensions.",
                         "Cronometrele sunt oprite. Activează „Cronometre și alarme” în Extensii."),
        }[key]
        return _tr3(*words, self.language).format(**values)

    def _describe(self, timer) -> str:
        from luxai.timers import format_duration
        if timer.kind == "alarm":
            return self._words("alarm_name", t=_dt.datetime.fromtimestamp(timer.due).strftime("%H:%M"))
        name = self._words("timer_name", d=format_duration(timer.duration, self.language))
        return f"{name} ({timer.label})" if timer.label else name

    def active_timers(self):
        return list(self.timer_store.items)

    def add_timer(self, kind: str, *, seconds: int = 0, at=None, label: str = "") -> str:
        """Create a timer/alarm and return the confirmation sentence."""
        from luxai.timers import format_duration, new_timer
        now = _dt.datetime.now()
        if kind == "alarm":
            due = at.timestamp()
            timer = new_timer("alarm", due, label)
        else:
            due = now.timestamp() + seconds
            timer = new_timer("timer", due, label, seconds)
        try:
            self.timer_store.add(timer)
        except ValueError:
            return self._words("too_many")
        except OSError:
            return _tr3("Не удалось сохранить таймер на диск — попробуйте ещё раз.",
                        "Could not save the timer to disk — please try again.",
                        "Cronometrul nu a putut fi salvat pe disc — încearcă din nou.", self.language)
        self._apply_timers()
        self.timers_changed.emit()
        if kind == "alarm":
            day = self._words("tomorrow") if at.date() != now.date() else ""
            return self._words("alarm_set", t=at.strftime("%H:%M"), day=day)
        if label:
            return self._words("remind_set", d=format_duration(seconds, self.language), label=label)
        return self._words("timer_set", d=format_duration(seconds, self.language))

    def cancel_timer(self, identifier: str) -> bool:
        """Remove one timer. Audit 7 #13: a failed save (locked / full disk) never escapes the Qt slot of
        the ✕ button; the timer stays in the list and the reason is shown. Returns True when removed."""
        try:
            removed = self.timer_store.remove(identifier)
        except OSError:
            self.notice.emit(self._words("save_failed"))
            return False
        if removed:
            self.timers_changed.emit()
        return removed

    def handle_timer_request(self, text: str) -> str | None:
        """Reply text when ``text`` is a timer/alarm request, else None."""
        from luxai.timers import format_countdown, parse_request
        request = parse_request(text)
        if request is None:
            return None
        if not self.enabled("timers"):
            return self._words("disabled")
        if request.kind == "timer":
            return self.add_timer("timer", seconds=request.seconds, label=request.label)
        if request.kind == "alarm":
            return self.add_timer("alarm", at=request.at, label=request.label)
        items = self.active_timers()
        if request.kind == "list":
            if not items:
                return self._words("none")
            lines = []
            for item in items[:8]:
                if item.kind == "alarm":
                    lines.append(self._describe(item))
                else:
                    lines.append(self._words("left", what=self._describe(item), left=format_countdown(item.remaining())))
            return "\n".join(lines)
        kind = request.label if request.label in ("timer", "alarm") else ""
        targets = [item for item in items if not kind or item.kind == kind]
        if not targets:
            return self._words("none")
        if request.all:
            try:
                removed = self.timer_store.remove_many([item.id for item in targets])
            except OSError:
                return self._words("save_failed")
            self.timers_changed.emit()
            return self._words("cancel_n", n=removed)
        first = targets[0]
        try:
            self.timer_store.remove(first.id)
        except OSError:
            return self._words("save_failed")
        self.timers_changed.emit()
        return self._words("cancel_one", what=self._describe(first))

    def _check_timers(self):
        if not self.enabled("timers"):
            return  # a delayed check after the extension was turned off (audit #19)
        rung = getattr(self, "_rung_ids", None)
        if rung is None:
            rung = self._rung_ids = set()
        for timer in self.timer_store.due():
            if timer.id in rung:
                # Rang already, but its removal could not be saved: try again, never ring twice.
                try:
                    self.timer_store.remove(timer.id)
                    rung.discard(timer.id)
                except OSError:
                    pass
                continue
            # Ring FIRST, then remove: a locked file or a crash in between may ring again
            # after a restart, but never loses the alarm (audit #9).
            rung.add(timer.id)
            self.ring(timer)
            try:
                self.timer_store.remove(timer.id)
                rung.discard(timer.id)
            except OSError:
                pass
            self.timers_changed.emit()

    def _ring_text(self, timer) -> str:
        from luxai.timers import format_duration
        if timer.kind == "alarm" and not timer.label:
            return self._words("ring_alarm", t=_dt.datetime.fromtimestamp(timer.due).strftime("%H:%M"))
        if timer.label:  # «remind me at 09:30 to call Ana» shows «call Ana» (audit #15)
            return self._words("ring_remind", label=timer.label)
        return self._words("ring_timer", d=format_duration(timer.duration, self.language))

    def ring(self, timer):
        settings = self.settings("timers")
        message = self._ring_text(timer)
        cfg = getattr(self.host, "cfg", {}) or {}
        self._notify(message, speak=bool(settings.get("speak", True)) and cfg.get("tts_enabled", True))
        dialog = None
        if settings.get("popup", True):
            title = self._words("title_alarm" if timer.kind == "alarm" else "title_timer")
            dialog = RingDialog(title, message, self._words("snooze", n=int(settings.get("snooze", 5))), self._words("stop"))
            dialog.snoozed.connect(lambda t=timer, d=dialog: self.snooze(t, d))
            dialog.stopped.connect(self.stop_ringing)
            dialog.show_centered()
        self._ringing.append((timer, dialog))
        if settings.get("sound", True):
            self._ring_until = time.monotonic() + int(settings.get("ring_seconds", 60))
            self._ring_beep()
            self._ring_beeper.start()

    def _ring_beep(self):
        if time.monotonic() >= self._ring_until or not self._ringing:
            self._ring_beeper.stop()
            return
        if sys.platform == "win32":
            def pattern():
                import winsound
                for frequency in (988, 1319, 988):
                    try:
                        winsound.Beep(frequency, 120)
                    except RuntimeError:
                        return
            threading.Thread(target=pattern, daemon=True).start()

    def stop_ringing(self):
        self._ring_beeper.stop()
        for _, dialog in self._ringing:
            try:
                if dialog is not None:
                    dialog.close()
            except RuntimeError:
                pass
        self._ringing = []

    def snooze(self, timer, dialog=None):
        """Save the snoozed alarm FIRST; only then close THIS alarm's window (audit 2 #18).

        Other alarms that ring at the same time stay open. When the snooze cannot be saved (20
        timers already, disk error) the window stays and the reason is shown.
        """
        from luxai.timers import new_timer
        minutes = int(self.settings("timers").get("snooze", 5))
        due = _dt.datetime.now().timestamp() + minutes * 60
        try:
            self.timer_store.add(new_timer(timer.kind, due, timer.label, timer.duration))
        except ValueError:
            self.notice.emit(self._words("too_many"))
            return False
        except OSError:
            self.notice.emit(self._words("save_failed"))
            return False
        keep = []
        for entry in self._ringing:
            ringing_timer, ringing_dialog = entry
            if (dialog is not None and ringing_dialog is dialog) or (dialog is None and ringing_timer is timer):
                try:
                    if ringing_dialog is not None:
                        ringing_dialog.close()
                except RuntimeError:
                    pass
            else:
                keep.append(entry)
        self._ringing = keep
        if not keep:
            self._ring_beeper.stop()
        self.timers_changed.emit()
        return True

    # -- breaks --
    def _break_interval(self, kind: str) -> int:
        try:
            return int(self.settings("breaks").get(f"{kind}_every", {"eyes": 20, "stretch": 55, "water": 90}[kind])) * 60
        except (TypeError, ValueError):
            return {"eyes": 20, "stretch": 55, "water": 90}[kind] * 60

    def _break_kinds(self):
        settings = self.settings("breaks")
        return [kind for kind in BREAK_KINDS if settings.get(f"{kind}_on", True)]

    def break_stats(self):
        cfg = getattr(self.host, "cfg", None)
        meta = cfg.get("extensions_meta", {}) if isinstance(cfg, dict) else {}
        stats = meta.get("breaks_today", {})
        if stats.get("date") != _dt.date.today().isoformat():
            return 0, 0
        return int(stats.get("done", 0)), int(stats.get("skipped", 0))

    def _count_break(self, field: str):
        cfg = getattr(self.host, "cfg", None)
        if not isinstance(cfg, dict):
            return
        meta = cfg.setdefault("extensions_meta", {})
        today = _dt.date.today().isoformat()
        stats = meta.get("breaks_today", {})
        if stats.get("date") != today:
            stats = {"date": today, "done": 0, "skipped": 0}
        stats[field] = int(stats.get(field, 0)) + 1
        meta["breaks_today"] = stats
        if hasattr(self.host, "save_extensions_meta"):
            self.host.save_extensions_meta()
        self.breaks_changed.emit()

    def _break_silence(self) -> str:
        from luxai import notifications as n
        settings = self.settings("breaks")
        cfg = getattr(self.host, "cfg", {}) or {}
        try:
            start, end = int(settings.get("quiet_from", 22)), int(settings.get("quiet_to", 8))
        except (TypeError, ValueError):
            start, end = 22, 8
        if settings.get("quiet_enabled") and n.in_quiet_hours(_dt.datetime.now().hour, start, end):
            return "quiet_hours"
        if settings.get("silent_quiet_mode", True) and not cfg.get("tts_enabled", True):
            return "quiet_mode"
        if settings.get("silent_fullscreen", True) and foreground_is_fullscreen():
            return "fullscreen"
        if settings.get("silent_calls", True) and n.microphone_in_use_by_other_app():
            return "call"
        if settings.get("silent_windows_dnd", True) and n.windows_do_not_disturb():
            return "windows_dnd"
        return ""

    def _tick_breaks(self):
        from luxai import notifications as n
        now = time.monotonic()
        elapsed = now - self._last_tick
        self._last_tick = now
        # Sleep/hibernate (a long gap), a locked PC or 5 minutes away = a break.
        if elapsed > 120 or n.computer_locked() or idle_seconds() >= BREAK_IDLE_RESET:
            self.break_active = {kind: 0.0 for kind in BREAK_KINDS}
            self._break_due = []
            return
        if idle_seconds() < BREAK_ACTIVE_IDLE:  # only real work counts
            for kind in self._break_kinds():
                self.break_active[kind] += elapsed
                if self.break_active[kind] >= self._break_interval(kind) and kind not in self._break_due \
                        and kind != self._break_card_kind:
                    self._break_due.append(kind)
        if not self._break_due or self._break_card is not None:
            return
        if self._break_silence():
            self._break_silenced = True
            return
        if self._break_silenced:  # wait half a minute after the game/call ended
            self._break_silenced = False
            self._break_resume_at = now + BREAK_RESUME_DELAY
        if now < self._break_resume_at:
            return
        kind = self._break_due.pop(0)
        self._break_due = [k for k in self._break_due if k != kind]
        self.show_break_card(kind)

    def show_break_card(self, kind: str, *, test: bool = False):
        settings = self.settings("breaks")
        self._close_break_card()
        card = BreakCard(break_title(kind, self.language), break_message(kind, self.language),
                         [_tr3("Сделал", "Done", "Gata", self.language), _tr3("Отложить", "Later", "Mai târziu", self.language),
                          _tr3("Пропустить", "Skip", "Sar", self.language)])
        card.answered.connect(lambda answer, k=kind, t=test: self._break_answer(k, answer, t))
        self._break_card = card
        self._break_card_kind = kind
        self._break_card_test = bool(test)
        card.show_in_corner()
        if settings.get("voice") and hasattr(self.host, "_queue_speech"):
            self.host._queue_speech(break_message(kind, self.language), self.language)
        return card

    def _break_answer(self, kind: str, answer: str, test: bool):
        self._close_break_card()
        if test:
            return  # «Попробовать сейчас» never touches counters or statistics
        if answer == "later":
            self.break_active[kind] = max(0.0, self._break_interval(kind) - BREAK_SNOOZE)
            return
        self.break_active[kind] = 0.0
        self._count_break("done" if answer == "done" else "skipped")

    def _close_break_card(self):
        card, self._break_card = self._break_card, None
        self._break_card_kind = ""
        if card is not None:
            try:
                card.close()
                card.deleteLater()
            except RuntimeError:
                pass

    def remind_break(self, force: bool = False) -> str:
        """Show the next enabled reminder now (used by older callers)."""
        kinds = self._break_kinds() or ["eyes"]
        kind = kinds[self._break_index % len(kinds)]
        self._break_index += 1
        if not force and self._break_silence():
            return ""
        self.show_break_card(kind, test=force)
        return break_message(kind, self.language)
