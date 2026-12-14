"""Public Twitch chat. Read-only guest connection, no account, chat history or outgoing messages."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import re
import secrets
import time
import unicodedata

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtWebSockets import QWebSocket

_ENDPOINT = "wss://irc-ws.chat.twitch.tv:443/"
_LOGIN = r"[a-zA-Z0-9_]{1,25}"
_CHANNEL = re.compile(rf"(?:(?:https://)?(?:www\.|m\.)?twitch\.tv/|[@#])?({_LOGIN})/?", re.I | re.ASCII)
_TAG = re.compile(r"\\(.)")
_UNESCAPE = {"s": " ", ":": ";", "r": " ", "n": " ", "\\": "\\"}
_LINK = re.compile(r"(?:https?://|www\.|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|gg|tv|io|ru|me|ro|md|ly|xyz)\b)", re.I)


def channel_name(value):
    match = _CHANNEL.fullmatch(value.strip()) if isinstance(value, str) else None
    return match[1].lower() if match else ""


def _clean(value, limit):
    value = " ".join(value.split())
    return "".join(c for c in value if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))[:limit]


@dataclass(frozen=True)
class ChatLine:
    login: str
    author: str
    body: str
    id: str = ""


def _parse(line):
    tags, prefix = {}, ""
    if line.startswith("@"):
        raw, _, line = line[1:].partition(" ")
        for part in raw.split(";"):
            key, _, value = part.partition("=")
            if key in ("id", "display-name", "target-msg-id"):
                tags[key] = _TAG.sub(lambda m: _UNESCAPE.get(m[1], m[1]), value)
    if line.startswith(":"):
        prefix, _, line = line[1:].partition(" ")
    head, _, body = line.partition(" :")
    return tags, prefix, head.split(), body


def _message(tags, prefix, body):
    login = prefix.partition("!")[0].lower()
    if not re.fullmatch(_LOGIN, login):
        return None
    if body.startswith("\x01ACTION "):
        body = body[8:]
    body = _clean(body, 500)
    if not body:
        return None
    return ChatLine(login, _clean(tags.get("display-name", ""), 32) or login,
                    body, _clean(tags.get("id", ""), 80))


def accepts(line, settings):
    if settings.get("skip_commands", True) and line.body.startswith(("!", "/")):
        return False
    if settings.get("skip_links", True) and _LINK.search(line.body):
        return False
    blocked = settings.get("ignored_users", "").replace(",", "\n").splitlines()
    return line.login not in {name.strip().lstrip("@").lower() for name in blocked}


class TwitchReader(QObject):
    """Bounded input and reconnection. All callbacks run on the Qt event loop."""
    status = Signal(str)
    message = Signal(object)
    cleared = Signal(str, str)  # login, message id. Both empty = clear room.

    def __init__(self, parent=None):
        super().__init__(parent)
        self.channel = ""
        self.socket = None
        self._attempt = 0
        self._ready = False
        self._requested = False
        self._seen = deque(maxlen=256)
        self._nick = ""
        self._retry = QTimer(self, singleShot=True)
        self._retry.timeout.connect(self._connect)
        self._watch = QTimer(self, singleShot=True)
        self._watch.timeout.connect(self._retry_later)
        self._ping = QTimer(self, interval=45000)
        self._ping.timeout.connect(self._heartbeat)
        self._last = 0.0

    def start(self, channel):
        self.stop()
        self.channel = channel_name(channel)
        if self.channel:
            self._connect()
        else:
            self.status.emit("bad_channel")

    def _dispose(self):
        self._watch.stop()
        self._ping.stop()
        self._ready = self._requested = False
        socket, self.socket = self.socket, None
        if socket is not None:
            socket.abort()
            socket.deleteLater()

    def stop(self):
        self.channel = ""
        self._retry.stop()
        self._dispose()
        self._attempt = 0
        self._seen.clear()

    def _connect(self):
        if not self.channel or self.socket is not None:
            return
        socket = self.socket = QWebSocket(parent=self)
        socket.setMaxAllowedIncomingFrameSize(128 * 1024)
        socket.setMaxAllowedIncomingMessageSize(128 * 1024)
        socket.connected.connect(self._login)
        socket.textMessageReceived.connect(self._receive)
        socket.pong.connect(self._pong)
        socket.disconnected.connect(self._disconnected)
        socket.errorOccurred.connect(self._disconnected)
        self._watch.start(16000)
        self.status.emit("joining")
        socket.open(QUrl(_ENDPOINT))

    def _disconnected(self, *_):
        if self.sender() is self.socket:
            self._retry_later()

    def _retry_later(self):
        if not self.channel or self.socket is None:
            return
        self._dispose()
        self._attempt = min(self._attempt + 1, 6)
        self._retry.start(min(60000, 2000 * 2 ** (self._attempt - 1)))
        self.status.emit("retry")

    def _login(self):
        if self.sender() is not self.socket:
            return
        self._nick = "justinfan" + str(1000000 + secrets.randbelow(9000000))
        self.socket.sendTextMessage("CAP REQ :twitch.tv/tags twitch.tv/commands twitch.tv/membership\r\n")
        self.socket.sendTextMessage(f"NICK {self._nick}\r\n")

    def _heartbeat(self):
        if self.socket is None:
            return
        if time.monotonic() - self._last > 100:
            self._retry_later()
            return
        self.socket.ping()

    def _pong(self, *_):
        if self.sender() is self.socket:
            self._last = time.monotonic()

    def _receive(self, chunk):
        if self.socket is None or self.sender() is not self.socket:
            return
        for raw in chunk.split("\r\n"):
            if not self.socket:
                return
            if raw and len(raw) <= 8192:
                self._line(raw)

    def _line(self, line):
        tags, prefix, fields, body = _parse(line)
        if not fields:
            return
        self._last = time.monotonic()
        kind, room = fields[0], "#" + self.channel
        if kind == "PING":
            self.socket.sendTextMessage("PONG :tmi.twitch.tv\r\n")
        elif kind == "RECONNECT":
            self._retry_later()
        elif kind == "376" and not self._requested:
            # Wait for the end of the greeting, or Twitch can silently ignore JOIN.
            self._requested = True
            self.socket.sendTextMessage("JOIN " + room + "\r\n")
        elif kind in ("464", "403", "474", "475") or (kind == "NOTICE" and not self._ready):
            self._dispose()
            self.status.emit("denied")
        elif (self._requested and not self._ready and room in fields[1:] and
              (kind in ("ROOMSTATE", "366") or (kind == "JOIN" and prefix.partition("!")[0] == self._nick))):
            self._ready = True
            self._attempt = 0
            self._watch.stop()
            self._ping.start()
            self.status.emit("joined")
        elif self._ready and fields[1:2] == [room]:
            self._room(kind, tags, prefix, body)

    def _room(self, kind, tags, prefix, body):
        if kind == "CLEARMSG":
            if msg_id := tags.get("target-msg-id"):
                self.cleared.emit("", msg_id)
        elif kind == "CLEARCHAT":
            self.cleared.emit(body.lower(), "")
        elif kind == "PRIVMSG":
            item = _message(tags, prefix, body)
            if item is not None and (not item.id or item.id not in self._seen):
                if item.id:
                    self._seen.append(item.id)
                self.message.emit(item)
