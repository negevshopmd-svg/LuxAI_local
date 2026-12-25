"""Small, LAN-only Home Assistant REST client. No discovery broadcasts or proxies."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
from urllib.parse import urlsplit

PROVIDER = "home_assistant"
_LOCAL = tuple(map(ipaddress.ip_network, (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "fc00::/7", "::1/128",
)))
_ENTITY = re.compile(r"(light|switch|scene)\.(?!all$)[a-z0-9_]{1,240}")
_LIMIT = 12 * 1024 * 1024


class HomeError(Exception):
    """Only stable codes cross the worker boundary."""


def _local(ip):
    return any(ip in network for network in _LOCAL)


def origin(url: str) -> str:
    """A server origin only. Never persist URL credentials, paths or queries."""
    try:
        if not isinstance(url, str) or not re.fullmatch(r"[a-zA-Z0-9.:\[\]/-]{1,200}", url):
            raise ValueError
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme not in ("http", "https") or parts.path not in ("", "/") or not host:
            raise ValueError
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", p) for p in host.split(".")):
                raise ValueError
            if "." in host and not host.endswith((".local", ".lan", ".home", ".home.arpa")):
                raise ValueError
        else:
            if not _local(ip):
                raise ValueError
            host = f"[{ip}]" if ip.version == 6 else str(ip)
        port = parts.port
        if port == 0 or parts.netloc.lower() != host + (f":{port}" if port else ""):
            raise ValueError
        default = 443 if parts.scheme == "https" else 80
        return f"{parts.scheme}://{host}:{port or default}"
    except ValueError:
        raise HomeError("address") from None


def _binding(url):
    return hashlib.sha256(origin(url).encode("ascii")).hexdigest() + ":"


def save_token(url, token):
    from luxai.secure_keys import store_api_key
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._~-]{12,1900}", token):
        raise HomeError("bad_token")
    store_api_key(_binding(url) + token, PROVIDER)


def load_token(url):
    from luxai.secure_keys import saved_api_key
    binding = _binding(url)
    saved = saved_api_key(PROVIDER)
    if not saved:
        raise HomeError("token")
    if not saved.startswith(binding):
        raise HomeError("changed")
    return saved[len(binding):]


def supported(entity_id):
    return isinstance(entity_id, str) and bool(_ENTITY.fullmatch(entity_id))


@dataclass(frozen=True)
class Device:
    entity_id: str
    name: str
    state: str
    brightness: int | None = None
    dimmable: bool = False

    @property
    def domain(self):
        return self.entity_id.partition(".")[0]

    @property
    def available(self):
        # A scene may have no last-activated timestamp yet.
        return self.state != "unavailable" if self.domain == "scene" else self.state in ("on", "off")

    @classmethod
    def parse(cls, item):
        if not isinstance(item, dict) or not supported(item.get("entity_id")):
            return None
        key = item["entity_id"]
        state, attrs = item.get("state"), item.get("attributes")
        if not isinstance(state, str) or not state or not isinstance(attrs, dict):
            return None
        name = attrs.get("friendly_name")
        name = " ".join(name.split())[:100] if isinstance(name, str) else ""
        name = "".join(c for c in name if c.isprintable() and c not in "<>") or key
        level = attrs.get("brightness")
        pct = round(level * 100 / 255) if type(level) is int and 0 <= level <= 255 else None
        modes = attrs.get("supported_color_modes")
        dim = isinstance(modes, list) and any(m in ("brightness", "white", "color_temp", "hs", "xy",
                                                    "rgb", "rgbw", "rgbww") for m in modes)
        return cls(key, name, state, pct, key.startswith("light.") and (dim or pct is not None))


class HomeClient:
    def __init__(self, url, token, cancelled):
        self.server = urlsplit(origin(url))
        self._token = token
        self.cancelled = cancelled
        self._ip = None

    def _connect(self, _address, timeout, source_address=None):
        # Pin a checked numeric address across discovery and action. HTTPS keeps
        # the configured hostname for SNI and certificate verification.
        if not self._ip:
            for info in socket.getaddrinfo(self.server.hostname, self.server.port, type=socket.SOCK_STREAM):
                ip = ipaddress.ip_address(info[4][0])
                if _local(ip):
                    self._ip = str(ip)
                    break
            if not self._ip:
                raise HomeError("address")
        if self.cancelled.is_set():
            raise HomeError("cancel")
        return socket.create_connection((self._ip, self.server.port), timeout, source_address)

    def _request(self, path, data=None):
        cls = http.client.HTTPSConnection if self.server.scheme == "https" else http.client.HTTPConnection
        conn = cls(self.server.hostname, self.server.port, timeout=5)
        conn._create_connection = self._connect
        sent = False
        try:
            conn.connect()
            if self.cancelled.is_set():
                raise HomeError("cancel")
            sent = data is not None
            conn.request("POST" if sent else "GET", "/api/" + path,
                         body=json.dumps(data) if sent else None,
                         headers={"Authorization": "Bearer " + self._token, "Content-Type": "application/json"})
            with conn.getresponse() as response:
                if response.status in (401, 403):
                    raise HomeError("auth")
                if response.status != 200:  # including redirects, even within the LAN
                    raise HomeError("unconfirmed" if sent and response.status >= 500 else "rejected")
                raw = response.read(_LIMIT + 1)
                if len(raw) > _LIMIT:
                    raise ValueError
                return json.loads(raw)
        except ssl.SSLCertVerificationError:
            raise HomeError("certificate") from None
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            raise HomeError("unconfirmed" if sent else "offline") from None
        finally:
            conn.close()

    def discover(self):
        items = self._request("states")
        if not isinstance(items, list):
            raise HomeError("invalid")
        result = {}
        for item in items:
            device = Device.parse(item)
            if device:
                if device.entity_id in result:
                    raise HomeError("invalid")
                result[device.entity_id] = device
        return result

    def execute(self, device, action, level=None):
        key = device.entity_id
        if not supported(key) or not device.available:
            raise HomeError("unavailable")
        data = {"entity_id": key}
        if device.domain == "scene":
            if action != "scene":
                raise HomeError("unsupported")
        elif action == "dim" and device.domain == "light" and device.dimmable:
            if type(level) is not int or not 1 <= level <= 100:
                raise HomeError("range")
            data["brightness_pct"] = level
        elif action not in ("on", "off"):
            raise HomeError("unsupported")
        service = "turn_off" if action == "off" else "turn_on"
        changes = self._request(f"services/{device.domain}/{service}", data)
        if not isinstance(changes, list):
            raise HomeError("unconfirmed")
        if action == "scene":
            return None  # Service accepted. Individual scene members are not verified.
        for delay in (0, .35, .7):
            if self.cancelled.wait(delay):
                raise HomeError("cancel")
            try:
                result = Device.parse(self._request("states/" + key))
            except HomeError:
                break
            if result and result.entity_id == key and result.state == ("off" if action == "off" else "on"):
                if action != "dim" or (result.brightness is not None and abs(result.brightness - level) <= 1):
                    return result
        raise HomeError("unconfirmed")
