"""Nonblocking, one-command OBS sessions on the Qt event loop."""
from __future__ import annotations

import json
import threading
import uuid

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtWebSockets import QWebSocket

from luxai.obs_control import ObsError, ObsState, identify, obs_url, program


def _password():
    from luxai.secure_keys import get_api_key
    return get_api_key("obs")


class ObsJob(QObject):
    """One request in flight. A broken connection never replays a write."""
    finished = Signal(str, object)  # result key, ObsState (None on failure)
    _identity = Signal(object)

    def __init__(self, settings, action, target="", parent=None):
        super().__init__(parent)
        self.address = settings.get("obs_host", "")
        self.state = ObsState()
        self.steps = program(self.state, action, target, settings.get("mic_input", ""))
        self.phase = "new"
        self.sent_write = False
        self.request = None
        self.id = ""
        self.socket = QWebSocket(parent=self)
        self.socket.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.socket.setMaxAllowedIncomingMessageSize(1024 * 1024)
        self.socket.setMaxAllowedIncomingFrameSize(1024 * 1024)
        self.socket.textMessageReceived.connect(self._message)
        self.socket.errorOccurred.connect(self._lost)
        self.socket.disconnected.connect(self._lost)
        self._identity.connect(self._identify)
        self.deadline = QTimer(self, singleShot=True)
        self.deadline.timeout.connect(self._lost)
        self.delay = QTimer(self, singleShot=True)
        self.delay.timeout.connect(self._request)

    def start(self):
        if self.phase != "new":
            return
        self.phase = "hello"
        self.deadline.start(4000)
        try:
            self.socket.open(QUrl(obs_url(self.address)))
        except ObsError as error:
            self._finish(str(error))

    def cancel(self):
        self.phase = "done"
        self.delay.stop()
        self.deadline.stop()
        self.steps.close()
        self.socket.abort()

    def _finish(self, code, success=False):
        if self.phase == "done":
            return
        self.cancel()
        self.finished.emit(code, self.state if success else None)

    def _lost(self, *_):
        if self.phase == "done":
            return
        if self.phase == "identify" and self.socket.closeCode().value == 4009:
            self._finish("bad_password")
        else:
            self._finish("unverified" if self.sent_write else "offline")

    def _send(self, packet):
        if self.socket.sendTextMessage(json.dumps(packet, ensure_ascii=False)) <= 0:
            self._lost()

    def _hello(self, data):
        self.phase = "secret"
        if "authentication" not in data:
            self._identify(identify(data, ""))
            return

        def work():
            try:
                packet = identify(data, _password())
            except ObsError as error:
                packet = str(error)
            except Exception:
                packet = "need_password"
            try:
                self._identity.emit(packet)
            except RuntimeError:
                pass  # window closed while Windows was decrypting the password

        threading.Thread(target=work, name="JarvisOBSAuth", daemon=True).start()

    def _identify(self, packet):
        if self.phase != "secret":
            return
        if isinstance(packet, str):
            self._finish(packet)
            return
        self.phase = "identify"
        self._send(packet)

    def _advance(self, response=None):
        try:
            self.request = self.steps.send(response)
        except StopIteration as result:
            self._finish(result.value, success=True)
            return
        self.phase = "delay"
        if self.request.delay:
            self.delay.start(self.request.delay)
        else:
            self._request()

    def _request(self):
        if self.phase != "delay":
            return
        self.id = uuid.uuid4().hex
        method = self.request.method
        self.phase = "response"
        self.sent_write |= not method.startswith("Get")
        self._send({"op": 6, "d": {"requestType": method, "requestId": self.id,
                                     "requestData": self.request.params or {}}})

    def _response(self, data):
        if data.get("requestId") != self.id or data.get("requestType") != self.request.method:
            raise ObsError("protocol")
        status = data.get("requestStatus")
        if not isinstance(status, dict) or type(status.get("result")) is not bool:
            raise ObsError("protocol")
        if not status["result"]:
            if self.request.optional:
                self._advance({})
                return
            if self.request.method in ("StartReplayBuffer", "GetReplayBufferStatus"):
                raise ObsError("replay_unavailable")
            if self.request.method == "StartStream":
                raise ObsError("stream_failed")
            if self.sent_write and self.request.method.startswith("Get"):
                raise ObsError("unverified")
            raise ObsError("rejected")
        payload = data.get("responseData", {})
        if not isinstance(payload, dict):
            raise ObsError("protocol")
        self._advance(payload)

    def _message(self, message):
        if self.phase == "done":
            return
        try:
            packet = json.loads(message)
            if not isinstance(packet, dict) or type(packet.get("op")) is not int or not isinstance(packet.get("d"), dict):
                raise ObsError("protocol")
            op, data = packet["op"], packet["d"]
            if op == 0 and self.phase == "hello":
                self._hello(data)
            elif op == 2 and self.phase == "identify" and data.get("negotiatedRpcVersion") == 1:
                self.phase = "ready"
                self.deadline.start(10000)
                self._advance()
            elif op == 5 and self.phase in ("response", "delay"):
                if data.get("eventType") == "ReplayBufferSaved" and self.sent_write:
                    self.state.replay_saved = True
            elif op == 7 and self.phase == "response":
                self._response(data)
            else:
                raise ObsError("protocol")
        except ObsError as error:
            self._finish(str(error))
        except (TypeError, ValueError, RecursionError, KeyError, OverflowError):
            self._finish("unverified" if self.sent_write else "protocol")
