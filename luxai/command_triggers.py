"""Validated command triggers active only while Jarvis is running.

No trigger executes desktop actions itself. Callbacks deliver saved command
entries through the application's existing execution/confirmation pipeline.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import date, datetime
import hashlib
import json
import re
import sys
import threading
import weakref
import time
from pathlib import Path


STATE_PATH = Path(__file__).resolve().parents[1] / ".luxai_data" / "command_trigger_state.json"
APP_PROCESSES = {
    "telegram": {"telegram.exe"}, "discord": {"discord.exe"}, "steam": {"steam.exe"},
    "chrome": {"chrome.exe"}, "firefox": {"firefox.exe"}, "edge": {"msedge.exe"},
    "spotify": {"spotify.exe"}, "notepad": {"notepad.exe"},
    "calculator": {"calculatorapp.exe", "calculator.exe", "calc.exe"},
    "explorer": {"explorer.exe"}, "word": {"winword.exe"},
}


def normalize_hotkey(value):
    if not isinstance(value, str) or len(value) > 60:
        raise ValueError("Некорректное сочетание клавиш.")
    value = value.strip().casefold().replace("control", "ctrl").replace("meta", "win")
    if not value:
        return ""
    parts = [part.strip() for part in value.split("+")]
    if not all(parts) or len(parts) != len(set(parts)):
        raise ValueError("Некорректное сочетание клавиш.")
    modifiers = {"ctrl", "alt", "shift", "win"}
    keys = [part for part in parts if part not in modifiers]
    if len(keys) != 1 or not re.fullmatch(r"[a-z0-9]|f(?:[1-9]|1[0-2])", keys[0]):
        raise ValueError("Укажите букву, цифру или F1–F12 с модификаторами.")
    if len(parts) == 1 and re.fullmatch(r"f(?:[1-9]|1[0-2])", keys[0]) is None:
        raise ValueError("Для буквы или цифры добавьте Ctrl, Alt, Shift или Win.")
    # Avoid intercepting emergency/system combinations.
    result = "+".join([key for key in ("ctrl", "alt", "shift", "win") if key in parts] + keys)
    if result in {"alt+f4", "ctrl+shift+esc", "win+l"}:
        raise ValueError("Это системное сочетание нельзя назначить команде.")
    return result


def validate_schedule(value):
    if value in (None, {}):
        return {}
    if not isinstance(value, dict) or value.get("mode") not in {"once", "daily", "weekly", "interval"}:
        raise ValueError("Некорректное расписание.")
    if value["mode"] == "interval":  # 0.4.5k: every N minutes, counted from midnight (Luxify's «Каждые N минут»)
        minutes = value.get("minutes")
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise ValueError("Интервал — от 1 до 1440 минут.")
        return {"mode": "interval", "minutes": minutes}
    clock = value.get("time")
    if not isinstance(clock, str) or re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock) is None:
        raise ValueError("Время запуска должно быть в формате ЧЧ:ММ.")
    result = {"mode": value["mode"], "time": clock}
    if result["mode"] == "once":
        day = value.get("date")
        if not isinstance(day, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day) is None:
            raise ValueError("Выберите дату запуска.")
        try:
            date.fromisoformat(day)
        except ValueError:
            raise ValueError("Выберите корректную дату запуска.") from None
        result["date"] = day
    elif result["mode"] == "weekly":
        days = value.get("weekdays")
        if (not isinstance(days, list) or not 1 <= len(days) <= 7
                or any(type(day) is not int or not 0 <= day <= 6 for day in days)):
            raise ValueError("Выберите хотя бы один день недели.")
        result["weekdays"] = sorted(set(days))
    return result


def validate_event(value):
    """0.4.5k: every event of luxai.command_events (programs, sound, power, activity, network, Jarvis)."""
    from luxai.command_events import validate_event as check
    return check(value)


MISSED_LOOKBACK_DAYS = 31  # a longer pause is not searched day by day


def _due_times(schedule, previous, now):
    """Every scheduled moment in (previous, now], on EVERY calendar day the interval touches.

    Audit 7 #2: only today's time used to be checked, so a poll from 23:58:55 to 00:00:05 missed a
    23:59 reminder. Recheck 0.4.3r #1: only the first and the last day were checked, so after a pause
    of several days the days in between (a «once» schedule on one of them) were never seen. At most
    the last ``MISSED_LOOKBACK_DAYS`` days are walked.
    """
    from datetime import timedelta
    if schedule["mode"] == "interval":
        return _interval_due_times(schedule["minutes"], previous, now)
    hours, minutes = map(int, schedule["time"].split(":"))
    first = max(previous.date(), now.date() - timedelta(days=MISSED_LOOKBACK_DAYS))
    days = [first + timedelta(days=offset) for offset in range((now.date() - first).days + 1)]
    result = []
    for day in days:
        due = now.replace(year=day.year, month=day.month, day=day.day, hour=hours, minute=minutes,
                          second=0, microsecond=0)
        eligible = (schedule["mode"] == "daily"
                    or (schedule["mode"] == "once" and schedule["date"] == day.isoformat())
                    or (schedule["mode"] == "weekly" and day.weekday() in schedule["weekdays"]))
        if eligible and previous < due <= now:
            result.append(due)
    return result


def _interval_due_times(step, previous, now):
    """The minutes in (previous, now] whose «minutes since midnight» divide by ``step`` (at most one day back)."""
    from datetime import timedelta
    start = max(previous, now - timedelta(days=1)).replace(second=0, microsecond=0) + timedelta(minutes=1)
    result = []
    moment = start
    while moment <= now:
        if (moment.hour * 60 + moment.minute) % step == 0 and previous < moment:
            result.append(moment)
        moment += timedelta(minutes=1)
    return result


def running_applications():
    """Read process names, not window text or application/document contents."""
    import psutil
    names = set()
    for process in psutil.process_iter(["name"]):
        try:
            names.add(str(process.info.get("name", "")).casefold())
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return {app for app, processes in APP_PROCESSES.items() if names & processes}


def headphones_connected():
    words = ("headphone", "headset", "наушник", "гарнитур", "головной",
             "căști", "căşti", "casti", "hands-free")
    if sys.platform == "win32":
        try:
            import comtypes
            from pycaw.pycaw import AudioUtilities
        except ImportError:
            pass
        else:
            # PortAudio may retain a startup device snapshot after hot-plug.
            # Windows endpoint state is live and does not interrupt capture.
            comtypes.CoInitialize()
            try:
                for device in AudioUtilities.GetAllDevices():
                    state = getattr(device, "state", 0)
                    state = getattr(state, "value", state)
                    if int(state) & 1 and any(word in str(device.FriendlyName).casefold() for word in words):
                        return True
                return False
            finally:
                comtypes.CoUninitialize()
    import sounddevice
    return any(device.get("max_output_channels", 0) > 0
               and any(word in str(device.get("name", "")).casefold() for word in words)
               for device in sounddevice.query_devices())


def _legacy_event(event) -> bool:
    """The two events of 0.3.9 keep their own probe (known app keys, headphones by name)."""
    return (event.get("type") == "headphones_connected"
            or ("cooldown" not in event and event.get("type") == "app_started"
                and event.get("app") in APP_PROCESSES))


LAST_CHECK_KEY = "__last_check__"  # in the state file next to the fired keys


class CommandTriggerEngine:
    """Poll schedules/event transitions and dispatch each occurrence once.

    Call poll on a Qt timer and marshal global-hotkey IDs onto that same UI
    thread before calling handle_hotkey. No catch-up work runs after downtime: schedules that came due
    during a pause are only reported (``on_missed``).
    """
    def __init__(self, registry, callback, *, state_path=STATE_PATH, on_missed=None):
        self.registry, self.callback = registry, callback
        # Recheck 0.4.3r #1: schedules that fell into a pause (sleep, PC off, Jarvis closed) are never
        # RUN late — a «shut down at 23:00» must not happen next morning — but they are reported once:
        # on_missed([(title, due datetime), ...]) on the same thread as poll().
        self.on_missed = on_missed
        self.state_path = Path(state_path) if state_path else None
        self._last_poll = None
        self._apps = None
        self._headphones = None
        self._hotkey_times = {}
        self._fired = {}
        self.last_error = ""
        self._probe_lock = threading.Lock()
        self._probe_pending = False
        self._probe_cache = {"apps": None, "headphones": None, "state": None}
        self._probe_thread = None
        self._state = None            # the previous look at the PC for the 0.4.5k events
        self._event_times = {}        # command id -> monotonic time of its last event run («не чаще, чем»)
        self._startup_pending = True
        from luxai.command_events import EventProbe
        self._event_probe = EventProbe()
        if self.state_path:
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._fired = {key: value for key, value in list(data.items())[-3000:]
                                   if isinstance(key, str) and len(key) <= 250
                                   and isinstance(value, str) and len(value) <= 50}
            except (OSError, ValueError, TypeError):
                pass
        # audit 8 #11: the last check is kept on disk too, so schedules missed while Jarvis was CLOSED are
        # reported at the next start, like the ones missed during a sleep (they are still never run late).
        self._saved_last_poll = None
        saved = self._fired.pop(LAST_CHECK_KEY, None)
        try:
            stamp = datetime.fromisoformat(saved) if saved else None
            self._saved_last_poll = stamp if stamp is not None and stamp.tzinfo is not None else None
        except (TypeError, ValueError):
            self._saved_last_poll = None
        self._last_saved_check = None

    def _entries(self, *, fresh: bool = False):
        # The registry has validated JSON; check again at the dispatch boundary
        # so mutable editor drafts cannot be executed as saved triggers.
        # Audit 2 #26: the checked list is kept until the library changes (its fingerprint),
        # instead of validating hundreds of commands again every second.
        from luxai.command_registry import checked_command
        fingerprint = None if fresh else getattr(self.registry, "fingerprint", None)
        key = fingerprint() if callable(fingerprint) else None
        if not isinstance(key, tuple):
            key = None
        cached = getattr(self, "_entries_cache", None)
        if key is not None and cached is not None and cached[0] == key:
            return [dict(entry) for entry in cached[1]]
        entries = []
        for entry in self.registry.entries():
            try:
                checked = checked_command(entry, builtin=entry.get("builtin", False))
                if checked["enabled"]:
                    entries.append(checked)
            except (TypeError, ValueError):
                continue
        if key is not None:
            self._entries_cache = (key, [dict(entry) for entry in entries])
        return entries

    def _dispatch(self, entry):
        try:
            self.callback(dict(entry))
        except Exception as exc:
            self.last_error = f"Command trigger: {type(exc).__name__}"

    def _remember(self, key, now):
        self._fired[key] = now.isoformat()
        if len(self._fired) > 3000:
            self._fired = dict(list(self._fired.items())[-3000:])
        self._write_state(self._last_poll or now)

    def _write_state(self, checked):
        if not getattr(self, "state_path", None):
            return
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            from luxai.atomic_io import atomic_write_text
            data = dict(self._fired)
            data[LAST_CHECK_KEY] = checked.isoformat()
            atomic_write_text(self.state_path, json.dumps(data, indent=2))
        except OSError as exc:
            self.last_error = f"Schedule state: {type(exc).__name__}"

    def _probe_inputs(self, need_apps, need_headphones, needs=frozenset()):
        """One driver/process scan at a time; never block the Qt timer."""
        with self._probe_lock:
            if not self._probe_pending:
                self._probe_pending = True

                def read():
                    values = {}
                    try:
                        if need_apps:
                            values["apps"] = running_applications()
                        if need_headphones:
                            values["headphones"] = headphones_connected()
                        if needs:
                            values["state"] = self._event_probe.read(set(needs))
                    except Exception as exc:
                        self.last_error = f"Command event devices: {type(exc).__name__}"
                    finally:
                        with self._probe_lock:
                            self._probe_cache.update(values)
                            self._probe_pending = False

                self._probe_thread = threading.Thread(target=read, daemon=True, name="JarvisCommandEventProbe")
                self._probe_thread.start()
            return dict(self._probe_cache)

    def poll(self, now=None, *, apps=None, headphones=None, state=None):
        now = now or datetime.now().astimezone()
        startup, self._startup_pending = getattr(self, "_startup_pending", False), False
        entries = self._entries()
        legacy = [entry for entry in entries if _legacy_event(entry.get("event", {}))]
        needs_apps = any(entry["event"]["type"] == "app_started" for entry in legacy)
        needs_headphones = any(entry["event"]["type"] == "headphones_connected" for entry in legacy)
        from luxai.command_events import needed_probes
        needs = needed_probes([entry["event"] for entry in entries
                               if entry.get("event") and entry not in legacy])
        if (needs_apps and apps is None) or (needs_headphones and headphones is None) or (needs and state is None):
            cached = self._probe_inputs(needs_apps and apps is None, needs_headphones and headphones is None,
                                        frozenset(needs) if state is None else frozenset())
            if needs_apps and apps is None:
                apps = cached["apps"]
            if needs_headphones and headphones is None:
                headphones = cached["headphones"]
            if needs and state is None:
                state = cached.get("state")
        apps = set(apps) if apps is not None else None
        previous = self._last_poll
        # First observation establishes state. A sleep/resume or clock jump
        # never replays minutes/hours of missed schedules.
        continuous = previous is not None and 0 <= (now - previous).total_seconds() <= 120
        dispatched = set()

        def dispatch_once(entry):
            if entry["id"] not in dispatched:
                dispatched.add(entry["id"])
                self._dispatch(entry)

        if previous is not None and not continuous and now > previous:
            self._report_missed(entries, previous, now)
        elif previous is None and getattr(self, "_saved_last_poll", None) is not None:
            if now > self._saved_last_poll:
                self._report_missed(entries, self._saved_last_poll, now)
            self._saved_last_poll = None
        for entry in entries:
            schedule = entry.get("schedule", {})
            if schedule and continuous:
                for due in _due_times(schedule, previous, now):
                    key = self._schedule_key(entry, due)
                    if key not in self._fired:
                        self._remember(key, now)
                        dispatch_once(entry)
            event = entry.get("event", {})
            if event.get("type") == "jarvis_started":
                if startup:
                    dispatch_once(entry)
            elif not _legacy_event(event):
                if event and self._event_happened(entry, event, state):
                    dispatch_once(entry)
            elif event.get("type") == "app_started" and self._apps is not None and apps is not None:
                if event["app"] in apps - self._apps:
                    dispatch_once(entry)
            elif event.get("type") == "headphones_connected" and self._headphones is False and headphones is True:
                if self._cooldown_ready(entry, event):
                    dispatch_once(entry)
        if state is not None:
            self._state = dict(state)
        self._last_poll = now
        self._apps = apps
        self._headphones = bool(headphones) if headphones is not None else None
        last_saved = getattr(self, "_last_saved_check", None)
        if last_saved is None or not 0 <= (now - last_saved).total_seconds() < 60:
            self._last_saved_check = now
            self._write_state(now)

    def _event_happened(self, entry, event, state):
        """A 0.4.5k event: compared with the previous look; «не чаще, чем раз в N сек» per command."""
        from luxai.command_events import happened
        if state is None or self._state is None or not happened(event, self._state, state):
            return False
        return self._cooldown_ready(entry, event)

    def _cooldown_ready(self, entry, event):
        moment = time.monotonic()
        last = self._event_times.get(entry["id"])
        if last is not None and moment - last < event.get("cooldown", 0):
            return False
        self._event_times[entry["id"]] = moment
        return True

    def _schedule_key(self, entry, due):
        signature = hashlib.sha256(json.dumps(entry["schedule"], sort_keys=True).encode()).hexdigest()[:16]
        return entry["id"] + ":" + signature + ":" + due.strftime("%Y-%m-%dT%H:%M")

    def _report_missed(self, entries, previous, now):
        """The schedules that came due during a pause: remembered (never reported twice), not run."""
        missed = []
        for entry in entries:
            schedule = entry.get("schedule", {})
            if not schedule or schedule.get("mode") == "interval":  # «every N minutes» is not reported as missed
                continue
            fresh = [due for due in _due_times(schedule, previous, now)
                     if self._schedule_key(entry, due) not in self._fired]
            for due in fresh:
                self._remember(self._schedule_key(entry, due), now)
            if fresh:
                missed.append((str(entry.get("title") or entry["id"]), fresh[-1]))
        if missed and callable(self.on_missed):
            try:
                self.on_missed(missed)
            except Exception as exc:
                self.last_error = f"Missed schedules: {type(exc).__name__}"

    def handle_hotkey(self, identifier):
        now = time.monotonic()
        if now - self._hotkey_times.get(identifier, -100.0) < 0.75:
            return
        for entry in self._entries(fresh=True):  # a pressed hotkey always sees the current library
            if entry["id"] == identifier and entry.get("hotkey"):
                self._hotkey_times[identifier] = now
                self._dispatch(entry)
                break


# audit 8 #14: saved commands and extensions have their own listeners; which one got a shared shortcut
# depended on who registered first. Every listener now publishes what it wants here, and a shortcut wanted
# by a higher-priority owner (the user's own saved commands) is left to it — the other one reports whose it is.
_BOOK_LOCK = threading.Lock()
_WANTED: dict[str, dict[str, str]] = {}   # owner → {shortcut: title of what wants it}
_LISTENERS = weakref.WeakSet()
_PRIORITY = {"commands": 0, "extensions": 1}
TAKEN = "Это сочетание уже назначено другой команде."


def shortcut_owner(owner: str, shortcut: str) -> str | None:
    """The title of what a higher-priority owner assigned this shortcut to, or None."""
    rank = _PRIORITY.get(owner, 9)
    with _BOOK_LOCK:
        for other, wanted in _WANTED.items():
            if other != owner and _PRIORITY.get(other, 9) < rank and shortcut in wanted:
                return wanted[shortcut]
    return None


class WindowsHotkeyListener:
    """Register global shortcuts without installing keyboard hooks.

    on_id is invoked on the message-pump thread; it must only emit a Qt signal.
    An unavailable or already-reserved shortcut is reported via errors.
    """
    def __init__(self, on_id, owner: str = "commands"):
        self.on_id = on_id
        self.owner = owner
        _LISTENERS.add(self)
        self.errors = {}
        self._requested = []
        self._lock = threading.Lock()
        self._thread = None
        self._thread_id = None
        self._stopping = False

    @property
    def last_error(self):
        return "; ".join(dict.fromkeys(self.errors.values()))

    def sync(self, entries):
        active = [entry for entry in entries if entry.get("enabled") and entry.get("hotkey")]
        requested = [(entry["id"], normalize_hotkey(entry.get("hotkey", ""))) for entry in active]
        titles = {shortcut: str(entry.get("title") or entry["id"])[:60]
                  for entry, (_identifier, shortcut) in zip(active, requested)}
        with _BOOK_LOCK:
            changed = _WANTED.get(self.owner) != titles
            _WANTED[self.owner] = titles
        if changed:  # the others may have to give a shortcut up, or may take a freed one
            for other in list(_LISTENERS):
                if other is not self:
                    other._post(0x8001)
        with self._lock:
            if requested == self._requested and self._thread and self._thread.is_alive():
                return
            self._requested = requested
        if sys.platform != "win32":
            self.errors = {identifier: "Глобальные сочетания клавиш доступны в Windows." for identifier, _ in requested}
            return
        if not requested and not (self._thread and self._thread.is_alive()):
            self.errors = {}
            return
        if not self._thread or not self._thread.is_alive():
            self._stopping = False
            self._thread = threading.Thread(target=self._run, daemon=True, name="JarvisCommandHotkeys")
            self._thread.start()
        self._post(0x8001)

    def _post(self, message):
        # Read once (0.4.3x): the pump thread sets _thread_id to None when it exits, which happened between
        # the check and the call and raised ctypes.ArgumentError from stop().
        thread_id = self._thread_id
        if thread_id:
            user32 = ctypes.windll.user32
            user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.PostThreadMessageW(thread_id, message, 0, 0)

    def stop(self):
        self._stopping = True
        with _BOOK_LOCK:
            freed = bool(_WANTED.pop(self.owner, None))
        if freed:
            for other in list(_LISTENERS):
                if other is not self:
                    other._post(0x8001)
        if sys.platform == "win32":
            self._post(0x0012)
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)

    def _run(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = wintypes.BOOL
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        self._thread_id = kernel32.GetCurrentThreadId()
        registered = {}
        held = set()  # shortcuts this listener has registered with Windows now

        def refresh():
            for number in list(registered):
                user32.UnregisterHotKey(None, number)
            registered.clear()
            before = set(held)
            held.clear()
            errors = {}
            with self._lock:
                requested = list(self._requested)
            seen = set()
            for number, (identifier, shortcut) in enumerate(requested, 1):
                if shortcut in seen:
                    errors[identifier] = TAKEN
                    continue
                taker = shortcut_owner(self.owner, shortcut)
                if taker is not None:
                    errors[identifier] = f"{TAKEN} «{taker}»"
                    continue
                seen.add(shortcut)
                parts = shortcut.split("+")
                modifiers = 0x4000  # MOD_NOREPEAT
                for name, flag in (("alt", 1), ("ctrl", 2), ("shift", 4), ("win", 8)):
                    if name in parts:
                        modifiers |= flag
                key = parts[-1]
                virtual_key = 0x70 + int(key[1:]) - 1 if len(key) > 1 else ord(key.upper())
                if user32.RegisterHotKey(None, number, modifiers, virtual_key):
                    registered[number] = identifier
                    held.add(shortcut)
                else:
                    errors[identifier] = "Windows не удалось зарегистрировать сочетание. Возможно, оно уже используется."
            self.errors = errors
            if before - held:
                # audit 8 re-check #14: a shortcut was just given back to Windows. The listener that wants it may
                # have tried BEFORE this release (two pump threads) and failed — it tries again now.
                for other in list(_LISTENERS):
                    if other is not self:
                        other._post(0x8001)

        try:
            refresh()
            while not self._stopping:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == 0x8001:
                    refresh()
                elif message.message == 0x0312 and int(message.wParam) in registered:
                    try:
                        self.on_id(registered[int(message.wParam)])
                    except Exception:
                        pass
        finally:
            for number in registered:
                user32.UnregisterHotKey(None, number)
            self._thread_id = None


# Kept as a convenient import for editor integrations; no hooks start on import.
