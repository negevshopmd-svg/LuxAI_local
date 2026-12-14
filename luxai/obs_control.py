"""Small, explicit OBS WebSocket 5 request sequences. No UI or network access here."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import re
import unicodedata


class ObsError(Exception):
    """A local message key only. Never include the server's response or credentials."""


def obs_url(address: str) -> str:
    # Keep the password challenge and all control traffic on this machine.
    match = re.fullmatch(r"(?:ws://)?(localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?/?",
                         str(address or "").strip(), re.I)
    if not match or not 1 <= int(match[2] or "4455") <= 65535:
        raise ObsError("bad_host")
    host = "[::1]" if match[1] == "[::1]" else "127.0.0.1"
    return f"ws://{host}:{int(match[2] or '4455')}"


def identify(hello: dict, password: str) -> dict:
    if type(hello.get("rpcVersion")) is not int or hello["rpcVersion"] < 1:
        raise ObsError("protocol")
    data = {"rpcVersion": 1, "eventSubscriptions": 1 << 6}  # Outputs, including ReplayBufferSaved
    if "authentication" in hello:
        auth = hello["authentication"]
        if not isinstance(auth, dict) or not all(isinstance(auth.get(k), str) and 1 <= len(auth[k]) <= 512
                                                for k in ("challenge", "salt")):
            raise ObsError("protocol")
        if not password:
            raise ObsError("need_password")

        def digest(text):
            return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")

        data["authentication"] = digest(digest(password + auth["salt"]) + auth["challenge"])
    return {"op": 1, "d": data}


@dataclass
class ObsState:
    stream: bool | None = None
    record: bool | None = None
    paused: bool | None = None
    replay: bool | None = None
    muted: bool | None = None
    mic: str = ""
    scene: str = ""
    scenes: tuple[str, ...] = ()
    inputs: tuple[str, ...] = ()
    replay_saved: bool = False


@dataclass(frozen=True)
class Request:
    method: str
    params: dict | None = None
    optional: bool = False
    delay: int = 0  # ms before a read-back, never a retry of a write


_OUTPUTS = {
    "start_stream": ("stream", "StartStream", True),
    "stop_stream": ("stream", "StopStream", False),
    "start_record": ("record", "StartRecord", True),
    "stop_record": ("record", "StopRecord", False),
    "pause_record": ("paused", "PauseRecord", True),
    "resume_record": ("paused", "ResumeRecord", False),
    "start_replay": ("replay", "StartReplayBuffer", True),
    "stop_replay": ("replay", "StopReplayBuffer", False),
}
_QUERIES = {"stream": "GetStreamStatus", "record": "GetRecordStatus", "replay": "GetReplayBufferStatus"}
SCENE_ACTIONS = ("scene", "next_scene", "prev_scene", "scenes")
MIC_ACTIONS = ("mute", "unmute", "toggle_mic")
READ_ACTIONS = ("status", "scenes")
ACTIONS = (*_OUTPUTS, *SCENE_ACTIONS, *MIC_ACTIONS, "status", "save_clip")


def _name(value):
    return value if isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable() else ""


def _names(items, key):
    if not isinstance(items, list):
        raise ObsError("protocol")
    return tuple(n for item in items[:500] if isinstance(item, dict) and (n := _name(item.get(key))))


def _find_name(names, wanted, failure):
    if wanted in names:
        return wanted

    def form(value):
        return " ".join(unicodedata.normalize("NFC", value).casefold().replace("ё", "е").split())

    found = [name for name in names if form(name) == form(wanted)]
    if len(found) != 1:
        raise ObsError(failure)
    return found[0]


def _output(state, field, *, optional=False, delay=0):
    key = "record" if field == "paused" else field
    data = yield Request(_QUERIES[key], optional=optional, delay=delay)
    active = data.get("outputActive")
    if type(active) is not bool:
        if optional:
            return
        raise ObsError("replay_unavailable" if key == "replay" else "protocol")
    setattr(state, key, active)
    if key == "record":
        paused = data.get("outputPaused")
        state.paused = paused if type(paused) is bool else None
        if field == "paused" and active and state.paused is None:
            raise ObsError("protocol")


def _set_output(state, action):
    field, method, desired = _OUTPUTS[action]
    yield from _output(state, field)
    if field == "paused" and not state.record:
        raise ObsError("no_record")
    if getattr(state, field) is desired:
        return action
    yield Request(method)
    for delay in (90, 200, 400, 600, 900, 1300, 1800):
        yield from _output(state, field, delay=delay)
        if field == "paused" and not state.record:
            raise ObsError("no_record")
        if getattr(state, field) is desired:
            return action
    raise ObsError("unverified")


def _scenes(state, action, target):
    data = yield Request("GetSceneList")
    state.scenes = _names(data.get("scenes"), "sceneName")
    state.scene = _name(data.get("currentProgramSceneName"))
    if action in READ_ACTIONS:
        return action
    if action != "scene":
        if state.scene not in state.scenes:
            raise ObsError("no_scene")
        index = state.scenes.index(state.scene) + (1 if action == "next_scene" else -1)
        target = state.scenes[index % len(state.scenes)]
    scene = _find_name(state.scenes, target, "no_scene")
    if state.scene != scene:
        yield Request("SetCurrentProgramScene", {"sceneName": scene})
        for delay in (80, 300, 550, 850, 1400):
            data = yield Request("GetCurrentProgramScene", delay=delay)
            state.scene = _name(data.get("sceneName") or data.get("currentProgramSceneName"))
            if state.scene == scene:
                break
        else:
            raise ObsError("unverified")
    return "scene"


def _microphone(state, action, mic):
    # A blank setting only selects an OBS Mic/Aux input. Never fall back to desktop audio.
    check = action == "status"
    if check or mic:
        data = yield Request("GetInputList", optional=check)
        state.inputs = _names(data.get("inputs", []), "inputName")
    if mic:
        state.mic = _find_name(state.inputs, mic, "no_mic")
    else:
        data = yield Request("GetSpecialInputs", optional=True)
        state.mic = next((name for i in range(1, 5) if (name := _name(data.get(f"mic{i}")))), "")
    if not state.mic:
        raise ObsError("no_mic")
    params = {"inputName": state.mic}
    data = yield Request("GetInputMute", params, optional=True)
    if type(data.get("inputMuted")) is not bool:
        raise ObsError("no_mic")
    state.muted = data["inputMuted"]
    if check:
        return "status"
    desired = not state.muted if action == "toggle_mic" else action == "mute"
    if desired != state.muted:
        yield Request("SetInputMute", dict(params, inputMuted=desired))
        data = yield Request("GetInputMute", params)
        if data.get("inputMuted") is not desired:
            raise ObsError("unverified")
        state.muted = desired
    return "mute" if desired else "unmute"


def _save_clip(state):
    yield from _output(state, "replay")
    if not state.replay:
        raise ObsError("replay_off")
    before = yield Request("GetLastReplayBufferReplay", optional=True)
    state.replay_saved = False
    yield Request("SaveReplayBuffer")
    for delay in (180, 320, 650, 950, 1500, 1800):
        if state.replay_saved:
            return "save_clip"
        data = yield Request("GetLastReplayBufferReplay", optional=True, delay=delay)
        path = data.get("savedReplayPath")
        if state.replay_saved or (isinstance(path, str) and path and "savedReplayPath" in before
                                  and path != before["savedReplayPath"]):
            return "save_clip"
    raise ObsError("unverified")


def program(state: ObsState, action: str, target: str = "", mic: str = ""):
    """Yield a finite sequence of OBS operations. Mutations are explicit and verified."""
    if action == "status":
        yield from _scenes(state, action, "")
        for key in _QUERIES:
            yield from _output(state, key, optional=True)
        try:
            yield from _microphone(state, action, mic)
        except ObsError as error:
            if str(error) != "no_mic":
                raise
        return action
    if action in _OUTPUTS:
        return (yield from _set_output(state, action))
    if action in SCENE_ACTIONS:
        return (yield from _scenes(state, action, target))
    if action in MIC_ACTIONS:
        return (yield from _microphone(state, action, mic))
    if action == "save_clip":
        return (yield from _save_clip(state))
    raise ObsError("unsupported")
