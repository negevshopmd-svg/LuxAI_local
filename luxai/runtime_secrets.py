"""Route extension credentials to protected Windows storage, outside config.json."""
from __future__ import annotations

from luxai.runtime_common import _tr3


class SecretMixin:
    def has_secret(self, plugin_id: str, key: str) -> bool:
        if (plugin_id, key) == ("smart_home", "ha_token"):
            from luxai.secure_keys import saved_api_key
            return bool(saved_api_key("home_assistant"))
        provider = {("pc_control", "token"): "telegram", ("streamer_helper", "obs_password"): "obs"}.get((plugin_id, key))
        if not provider:
            return False
        try:
            from luxai.secure_keys import has_api_key
            return has_api_key(provider)
        except Exception:
            return False

    def store_secret(self, plugin_id: str, key: str, value: str, *, settings=None):
        """Validate and save a secret in DPAPI; raises ValueError on bad input."""
        if (plugin_id, key) == ("smart_home", "ha_token"):
            # Settings and secret can be saved together before runtime.apply().
            config = self.settings(plugin_id) if settings is None else settings
            self.store_home_token(config.get("url", ""), value)
            return
        if (plugin_id, key) == ("streamer_helper", "obs_password"):
            from luxai.secure_keys import store_api_key
            from luxai.streamer import words
            try:
                if not isinstance(value, str) or not value.isprintable() or len(value) > 256:
                    raise ValueError()
                store_api_key(value, "obs")
            except Exception:
                raise ValueError(words("secret_error", self.language)) from None
            self.reset_obs()
            return
        if (plugin_id, key) != ("pc_control", "token"):
            raise ValueError("unknown secret")
        from luxai.telegram_control import valid_token
        if not valid_token(value):
            raise ValueError(_tr3("Неверный формат токена. Скопируйте его из @BotFather целиком.",
                                  "Invalid token format. Copy the whole token from @BotFather.",
                                  "Format de token invalid. Copiază tot tokenul de la @BotFather.", self.language))
        from luxai.secure_keys import store_api_key
        store_api_key(value, "telegram")
        self._stop_bot()  # restart with the new token on the next apply
