"""Desktop pet glue (0.4.4j): a mixin of ``ExtensionsRuntime``.

``_apply_pet`` opens or closes the pet window when the plugin is switched or its settings change,
``pet_signals`` turns Jarvis's state into what the pet reacts to (it is called by the pet window every
frame, so it only reads flags already in memory), ``pet_event`` passes «done» / «error» from the main
window, ``pet_play`` is the settings page's «На экране», and «покажи / спрячь питомца» work by voice.
"""
from __future__ import annotations

import re
import time

AGENT_ROUTES = ("наблюдение", "инструмент", "визуальн")


def _tr3(ru, en, ro, language):
    return {"ru": ru, "en": en, "ro": ro}.get(language, ru)


class PetMixin:
    """Needs: self.host, self.enabled/settings/language/state of ExtensionsRuntime."""

    def _pet_init(self):
        self._pet = None
        self._pet_session_hidden = False
        self._pet_busy_since = 0.0

    def _apply_pet(self):
        if not self.enabled("desktop_pet") or self._pet_session_hidden:
            self._close_pet()
            return
        settings = self.settings("desktop_pet")
        from luxai.pet import PetWindow
        first = self._pet is None
        if first:
            self._pet = PetWindow(self.pet_signals, self.language)
            self._pet.moved.connect(self._pet_moved)
            self._pet.hide_requested.connect(self.hide_pet)
        self._pet.apply(settings, self.language)
        if first:
            spot = str(settings.get("spot") or "")
            match = re.fullmatch(r"(-?\d{1,6}),(-?\d{1,6})", spot)
            if match and not settings.get("leave", True):
                self._pet.brain.place(int(match.group(1)), int(match.group(2)))
                self._pet.brain.pinned = True
            self._pet.start()
            self._pet.brain.event("hello")

    def _close_pet(self):
        window, self._pet = self._pet, None
        if window is not None:
            try:
                window.stop()
                window.close()
                window.deleteLater()
            except RuntimeError:
                pass

    def pet_signals(self) -> dict:
        host = self.host
        from luxai.voices import barge_in_ready
        cfg = getattr(host, "cfg", {}) or {}
        processing = bool(getattr(host, "_processing", False))
        if processing and not self._pet_busy_since:
            self._pet_busy_since = time.monotonic()
        elif not processing:
            self._pet_busy_since = 0.0
        route = str(getattr(host, "_current_route", "") or "").casefold()
        long_task = processing and time.monotonic() - self._pet_busy_since > 8.0
        agent = processing and (long_task or any(word in route for word in AGENT_ROUTES))
        speaking = barge_in_ready.is_set()
        return {
            "speaking": speaking,
            "listening": getattr(host, "_audio_event", "") in ("speech_started", "transcribing"),
            "agent": agent and not speaking,
            "thinking": processing and not speaking,
            "mic_off": not cfg.get("microphone_enabled", True),
        }

    def pet_event(self, name: str):
        """«done» or «error» after a command (from the main window)."""
        if self._pet is not None:
            self._pet.brain.event(name)

    def pet_play(self, anim: str) -> bool:
        """Settings page «На экране»: the real pet plays this animation now."""
        if self._pet is None:
            return False
        self._pet.brain.play(anim)
        return True

    @property
    def pet_visible(self) -> bool:
        return self._pet is not None

    def _pet_moved(self, x: int, y: int):
        value = f"{int(x)},{int(y)}"
        if hasattr(self.host, "update_extension_setting"):
            self.host.update_extension_setting("desktop_pet", "spot", value)
        else:
            self.state.setdefault("desktop_pet", {"enabled": True, "settings": {}})["settings"]["spot"] = value

    def show_pet(self) -> str:
        self._pet_session_hidden = False
        if not self.enabled("desktop_pet") and hasattr(self.host, "set_extension_enabled"):
            self.host.set_extension_enabled("desktop_pet", True)  # saves and applies
        else:
            self.state.setdefault("desktop_pet", {"enabled": True, "settings": {}})["enabled"] = True
            self._apply_pet()
        return _tr3("Питомец уже здесь.", "Your pet is here.", "Animăluțul e aici.", self.language)

    def hide_pet(self) -> str:
        self._pet_session_hidden = True
        self._close_pet()
        return _tr3("Спрятал питомца до перезапуска. Вернуть: «покажи питомца».",
                    "The pet is hidden until restart. Bring it back: “show the pet”.",
                    "Am ascuns animăluțul până la repornire. Înapoi: „arată animăluțul”.", self.language)

    def handle_pet_request(self, text: str) -> str | None:
        phrase = " ".join(str(text or "").casefold().replace("ё", "е").split()).strip(" .!?")
        phrase = re.sub(r"^(?:джарвис|жарвис|jarvis)[,\s]+", "", phrase)
        pet = r"(?:питомц\w*|питомец|зверушк\w*)"
        if re.fullmatch(rf"(?:покажи|включи|верни|позови)\s+{pet}|(?:show|bring\s+back)\s+(?:the\s+|my\s+)?(?:desktop\s+)?pet"
                        r"|(?:arat[ăa]|porne[șs]te|adu)\s+anim[ăa]lu[țt]ul", phrase):
            return self.show_pet()
        if re.fullmatch(rf"(?:спрячь|скрой|убери|выключи)\s+{pet}|(?:hide)\s+(?:the\s+|my\s+)?(?:desktop\s+)?pet"
                        r"|(?:ascunde|opre[șs]te)\s+anim[ăa]lu[țt]ul", phrase):
            return self.hide_pet()
        return None
