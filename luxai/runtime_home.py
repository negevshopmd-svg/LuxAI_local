"""Local Home Assistant operations. Qt owns prompts and state, workers own I/O."""
from __future__ import annotations

from dataclasses import dataclass, field
import threading

from luxai.home_assistant import Device, HomeClient, HomeError, load_token, save_token
from luxai.runtime_common import AsyncReply
from luxai.smart_home import aliases, describe, home_request, resolve, words
from luxai.ui_dialogs import MessageBox as QMessageBox

PLUGIN = "smart_home"


@dataclass
class _Operation:
    action: str
    target: str
    level: int | None
    language: str
    chat: bool
    settings: dict
    cancelled: threading.Event = field(default_factory=threading.Event)
    devices: dict[str, Device] | None = None
    client: HomeClient | None = None
    device: Device | None = None
    code: str = ""


class HomeMixin:
    def _home_init(self):
        self._home_op = None
        self._home_config = None
        self.home_devices = {}
        self.home_connected = False
        self.home_result = "idle"
        self.home_target = ""
        self._home_done.connect(self._home_received)

    def _apply_home(self):
        config = (self.enabled(PLUGIN), dict(self.settings(PLUGIN)))
        previous, self._home_config = self._home_config, config
        if previous == config:
            return
        if (not previous or self._home_op or previous[1].get("url") != config[1].get("url")
                or (previous[0] and not config[0])):
            self.reset_home()
        else:
            self.home_changed.emit()

    def reset_home(self):
        op, self._home_op = self._home_op, None
        if op:
            op.cancelled.set()
            if op.chat and not self._stopping:
                self.chat_reply.emit(words("reset", op.language), op.language)
        self.home_connected = False
        self.home_devices = {}
        self.home_result = "idle"
        self.home_target = ""
        if not self._stopping:
            self.home_changed.emit()

    def store_home_token(self, url, token):
        try:
            save_token(url, token)
        except HomeError as exc:
            raise ValueError(words(str(exc), self.language)) from None
        except Exception:
            raise ValueError(words("storage", self.language)) from None
        self.reset_home()

    def handle_home_request(self, text):
        if self._stopping:
            return None
        cfg = getattr(self.host, "cfg", {}) or {}
        command = home_request(text, cfg.get("wake_prefix", "Jarvis"))
        if not command:
            return None
        from luxai.response_language import reply_language
        language = reply_language(cfg, text)
        if isinstance(getattr(self.host, "_remote_text_replies", None), list):
            return words("local", language)
        if not self.enabled(PLUGIN):
            return words("disabled", language)
        if not self.settings(PLUGIN).get("voice", True):
            return words("voice_off", language)
        if command[0] == "help":
            return words("help", language)
        error = self.run_home(*command, chat=True, language=language)
        return words(error, language) if error else AsyncReply(words("busy", language))

    def run_home(self, action="list", target="", level=None, *, chat=False, language=""):
        if self._stopping or (not self.enabled(PLUGIN) and (chat or action != "list")):
            return "disabled"
        if self._home_op:
            return "busy"
        if action == "dim" and (type(level) is not int or not 1 <= level <= 100):
            return "range"
        op = _Operation(action, target, level, language or self.language, chat, dict(self.settings(PLUGIN)))
        self._home_op = op
        self.home_result = "busy"
        self.home_changed.emit()
        self._home_worker(op)

    def _home_worker(self, op, *, execute=False):
        def work():
            try:
                if execute:
                    verified = op.client.execute(op.device, op.action, op.level)
                    if verified:
                        op.devices[verified.entity_id] = verified
                        op.device = verified
                    else:
                        # One scene can change multiple lights and switches.
                        try:
                            op.devices = op.client.discover()
                        except HomeError:
                            op.devices = {op.device.entity_id: op.device}
                    op.code = "verified" if verified else "scene_sent"
                else:
                    url = op.settings.get("url", "")
                    op.client = HomeClient(url, load_token(url), op.cancelled)
                    op.devices = op.client.discover()
                    if op.action == "list":
                        op.code = "ok" if op.devices else "empty"
                    else:
                        op.device = resolve(op.devices, op.target, aliases(op.settings.get("aliases", "")))
                        if op.action == "status":
                            op.code = "verified"
                        elif not op.device.available:
                            op.code = "unavailable"
                        elif ((op.action == "scene") != (op.device.domain == "scene")
                              or (op.action == "dim" and not op.device.dimmable)):
                            op.code = "unsupported"
                        else:
                            op.code = "confirm"
            except HomeError as exc:
                op.code = str(exc)
            except Exception:
                op.code = "unconfirmed" if execute else "invalid"
            self._worker_result("_home_done", op)

        threading.Thread(target=work, name="HomeAssistant", daemon=True).start()

    def _confirm_home(self, op):
        device = op.device
        if device.domain == "light" and not op.settings.get("confirm_lights", False):
            return True
        from PySide6.QtWidgets import QWidget
        parent = self.host if isinstance(self.host, QWidget) else None
        action = words(op.action, self.language)
        level = f" · {op.level}%" if op.level else ""
        answer = QMessageBox.question(parent, "Home Assistant",
                                      f"{action} «{device.name}»{level}?\n{device.entity_id}",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes

    def _home_received(self, op):
        if self._stopping or self._home_op is not op:
            return
        if op.code == "confirm":
            allowed = self._confirm_home(op)
            # The settings may have changed during the nested event loop.
            if self._home_op is not op or self._stopping:
                return
            if allowed and self.enabled(PLUGIN):
                self._home_worker(op, execute=True)
                return
            op.code = "cancel"
        self._home_op = None
        self.home_connected = op.devices is not None and op.code not in ("auth", "offline", "certificate")
        self.home_devices = dict(op.devices or {}) if self.home_connected else {}
        self.home_target = op.device.entity_id if op.device else ""
        if op.code == "unconfirmed" and op.device:
            self.home_devices.pop(self.home_target, None)
        self.home_result = op.code
        self.home_changed.emit()
        if op.chat:
            self.chat_reply.emit(self.home_description(op.language, chat=True), op.language)

    def home_description(self, language, *, chat=False):
        device = self.home_devices.get(self.home_target)
        if self.home_result == "verified" and device:
            return describe(device, language)
        if self.home_result == "scene_sent":
            return words("scene_sent", language, device.name if device else self.home_target)
        if self.home_result == "ok":
            count = words("ok", language, len(self.home_devices))
            if chat:
                return count + ". " + ", ".join(d.name for d in list(self.home_devices.values())[:12])
            return count
        return words(self.home_result, language)
