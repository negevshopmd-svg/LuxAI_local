"""«Run on an event» (0.4.5k): what can start a saved command, and how Jarvis notices it.

Every event is a change between two looks at the PC (one per second while a command needs it): a
program appeared or disappeared, a sound device came or went, the charger, the battery, the keyboard
and mouse going quiet, the screen lock, the internet, Wi-Fi, Jarvis itself starting. Only names of
running programs and device states are read — never window contents. No network request is made
(Windows reports the connection state itself).
"""
from __future__ import annotations

import ctypes
import re
import subprocess
import sys
import time
from ctypes import wintypes

# type: (group, title, needs) — ``needs`` is the probe that must run for it.
EVENTS = {
    "app_started": ("Программы", "Программа запустилась", "processes"),
    "app_closed": ("Программы", "Программа закрылась", "processes"),
    "audio_connected": ("Звук", "Подключили устройство звука", "audio"),
    "audio_disconnected": ("Звук", "Отключили устройство звука", "audio"),
    "audio_changed": ("Звук", "Сменилось устройство звука", "audio"),
    "headphones_connected": ("Звук", "Подключили наушники", "headphones"),
    "power_connected": ("Питание", "Подключили зарядку", "power"),
    "power_disconnected": ("Питание", "Отключили зарядку", "power"),
    "battery_low": ("Питание", "Заряд упал ниже порога", "power"),
    "user_idle": ("Активность", "Нет ввода (человек ушёл)", "idle"),
    "user_returned": ("Активность", "Человек вернулся", "idle"),
    "pc_locked": ("Активность", "Компьютер заблокирован", "lock"),
    "pc_unlocked": ("Активность", "Компьютер разблокирован", "lock"),
    "internet_lost": ("Сеть", "Пропал интернет", "online"),
    "internet_back": ("Сеть", "Появился интернет", "online"),
    "wifi_connected": ("Сеть", "Подключились к Wi-Fi", "wifi"),
    "wifi_disconnected": ("Сеть", "Отключились от Wi-Fi", "wifi"),
    "jarvis_started": ("Jarvis", "Jarvis запустился", ""),
}
DEFAULT_COOLDOWN = 20
IDLE_DEFAULT_MINUTES = 5
BATTERY_DEFAULT_PERCENT = 20
WIFI_PROBE_EVERY = 5.0  # seconds; `netsh` is a process start, not a cheap call


def program_key(name: str) -> str:
    """A process name as stored: lower case, without «.exe»."""
    value = " ".join(str(name).split()).casefold()
    return value[:-4] if value.endswith(".exe") else value


def validate_event(value):
    """The saved event, checked (raises ValueError with a readable reason)."""
    from luxai.command_triggers import APP_PROCESSES
    if value in (None, {}):
        return {}
    if not isinstance(value, dict) or value.get("type") not in EVENTS:
        raise ValueError("Выберите событие из списка.")
    kind = value["type"]
    result = {"type": kind}
    if kind in ("app_started", "app_closed"):
        app = program_key(value.get("app", ""))
        if app not in APP_PROCESSES and not re.fullmatch(r"[\w.\- ()+]{1,80}", app):
            raise ValueError("Выберите программу.")
        result["app"] = app
    if kind in ("user_idle", "user_returned"):
        result["minutes"] = _number(value.get("minutes", IDLE_DEFAULT_MINUTES), 1, 720, "Минуты без ввода — от 1 до 720.")
    if kind == "battery_low":
        result["percent"] = _number(value.get("percent", BATTERY_DEFAULT_PERCENT), 1, 99, "Порог заряда — от 1 до 99%.")
    if "cooldown" in value:  # older saved events have none: no pause between two runs
        result["cooldown"] = _number(value.get("cooldown", DEFAULT_COOLDOWN), 0, 86400,
                                     "«Не чаще, чем раз в» — от 0 до 86400 секунд.")
    return result


def _number(value, low, high, message):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(message)
    return value


def needed_probes(events) -> set[str]:
    return {EVENTS[event["type"]][2] for event in events if event.get("type") in EVENTS} - {""}


# ---- reading the PC (each one cheap; run on a worker thread by the trigger engine) ----

def running_programs() -> set[str]:
    import psutil
    names = set()
    for process in psutil.process_iter(["name"]):
        try:
            names.add(program_key(process.info.get("name") or ""))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    names.discard("")
    return names


def audio_outputs() -> tuple[frozenset, str]:
    """(names of the active playback devices, the default one) — from Windows Core Audio."""
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    try:
        names = set()
        try:
            devices = AudioUtilities.GetAllDevices(0, 1)  # eRender, DEVICE_STATE_ACTIVE: playback only
        except TypeError:  # an older pycaw without the filters
            devices = AudioUtilities.GetAllDevices()
        for device in devices:
            state = getattr(device, "state", 0)
            state = getattr(state, "value", state)
            if int(state) & 1 and device.FriendlyName:
                names.add(str(device.FriendlyName))
        default = ""
        try:
            speakers = AudioUtilities.GetSpeakers()
            default = str(getattr(speakers, "FriendlyName", "") or speakers.GetId())
        except Exception:
            pass
        return frozenset(names), default
    finally:
        comtypes.CoUninitialize()


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = (("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD))


def power_state() -> tuple[bool | None, int | None]:
    """(charger plugged in, battery percent) — (None, None) when Windows does not know / no battery."""
    status = SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return None, None
    plugged = {0: False, 1: True}.get(status.ACLineStatus)
    if status.BatteryFlag & 128 or status.BatteryLifePercent == 255:
        return plugged, None
    return plugged, int(status.BatteryLifePercent)


def has_battery() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return power_state()[1] is not None
    except OSError:
        return False


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = (("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD))


def idle_seconds() -> float:
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


def screen_locked() -> bool:
    """True while the lock screen is up: the input desktop cannot be switched to."""
    user32 = ctypes.windll.user32
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    desktop = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not desktop:
        return True
    try:
        return not user32.SwitchDesktop(desktop)
    finally:
        user32.CloseDesktop(desktop)


def internet_online() -> bool:
    flags = wintypes.DWORD()
    return bool(ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(flags), 0))


def wifi_connected() -> bool | None:
    try:
        result = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, timeout=5,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode:
        return None
    output = result.stdout
    text = output.decode("utf-8", "replace") if isinstance(output, bytes) else str(output)
    if not re.search(r"^\s*(?:SSID|Имя SSID)\s*:", text, flags=re.MULTILINE | re.IGNORECASE):
        lines = [line for line in text.splitlines() if ":" in line]
        return False if lines else None
    return True


class EventProbe:
    """Reads only what the saved events need; Wi-Fi at most every ``WIFI_PROBE_EVERY`` s."""

    def __init__(self):
        self._wifi = (0.0, None)

    def read(self, needs: set[str]) -> dict:
        state: dict = {}
        if sys.platform != "win32":
            return state
        readers = {
            "processes": running_programs, "audio": audio_outputs, "power": power_state,
            "idle": idle_seconds, "lock": screen_locked, "online": internet_online,
        }
        for need in needs:
            if need in readers:
                try:
                    state[need] = readers[need]()
                except Exception:  # one unreadable source never hides the others
                    state[need] = None
        if "wifi" in needs:
            stamp, value = self._wifi
            if time.monotonic() - stamp >= WIFI_PROBE_EVERY:
                value = wifi_connected()
                self._wifi = (time.monotonic(), value)
            state["wifi"] = value
        return state


def _program_present(state, app) -> bool | None:
    from luxai.command_triggers import APP_PROCESSES
    processes = state.get("processes")
    if processes is None:
        return None
    names = {program_key(name) for name in APP_PROCESSES.get(app, ())} or {app}
    return bool(names & processes)


def happened(event: dict, before: dict, now: dict) -> bool:
    """Did ``event`` happen between two looks at the PC? (False when either look lacks the data.)"""
    kind = event["type"]
    if kind in ("app_started", "app_closed"):
        was, is_now = _program_present(before, event["app"]), _program_present(now, event["app"])
        if was is None or is_now is None:
            return False
        return (not was and is_now) if kind == "app_started" else (was and not is_now)
    if kind.startswith("audio_"):
        old, new = before.get("audio"), now.get("audio")
        if not old or not new:
            return False
        if kind == "audio_changed":
            return bool(old[1] and new[1] and old[1] != new[1])
        added, removed = new[0] - old[0], old[0] - new[0]
        return bool(added if kind == "audio_connected" else removed)
    return _simple_change(kind, event, before, now)


def _simple_change(kind, event, before, now) -> bool:
    if kind in ("power_connected", "power_disconnected", "battery_low"):
        old, new = before.get("power"), now.get("power")
        if not old or not new:
            return False
        if kind == "battery_low":
            limit = event.get("percent", BATTERY_DEFAULT_PERCENT)
            return old[1] is not None and new[1] is not None and old[1] >= limit > new[1]
        return old[0] is not None and new[0] is not None and old[0] != new[0] and new[0] == (kind == "power_connected")
    if kind in ("user_idle", "user_returned"):
        old, new = before.get("idle"), now.get("idle")
        if old is None or new is None:
            return False
        limit = event.get("minutes", IDLE_DEFAULT_MINUTES) * 60
        return (old < limit <= new) if kind == "user_idle" else (old >= limit and new < old and new < 5)
    pairs = {"pc_locked": ("lock", True), "pc_unlocked": ("lock", False), "internet_back": ("online", True),
             "internet_lost": ("online", False), "wifi_connected": ("wifi", True), "wifi_disconnected": ("wifi", False)}
    if kind in pairs:
        key, target = pairs[kind]
        old, new = before.get(key), now.get(key)
        return old is not None and new is not None and old != new and new is target
    return False


def describe(event: dict) -> str:
    """Short text for the «Запуск» pill, e.g. «Запущена: chatgpt»."""
    from luxai.ui_i18n import tr
    kind = event.get("type")
    if kind == "app_started":
        return tr("Запущена: ") + str(event.get("app", ""))
    if kind == "app_closed":
        return tr("Закрыта: ") + str(event.get("app", ""))
    if kind == "user_idle":
        return tr("Нет ввода {minutes} мин").format(minutes=event.get("minutes", IDLE_DEFAULT_MINUTES))
    if kind == "battery_low":
        return tr("Заряд ниже {percent}%").format(percent=event.get("percent", BATTERY_DEFAULT_PERCENT))
    return tr(EVENTS.get(kind, ("", "Событие", ""))[1])
