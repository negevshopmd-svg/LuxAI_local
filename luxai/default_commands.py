"""Default commands in registry order. The preset families live in their own modules."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_chrome_commands import CHROME_COMMANDS
from luxai.default_discord_commands import DISCORD_COMMANDS
from luxai.default_office_commands import OFFICE_COMMANDS
from luxai.default_youtube_commands import YOUTUBE_COMMANDS
from luxai.default_spotify_commands import SPOTIFY_COMMANDS
from luxai.default_steam_commands import LEGACY_STEAM_GAME_COMMANDS, STEAM_COMMANDS
from luxai.default_telegram_commands import TELEGRAM_COMMANDS
from luxai.default_windows_commands import (
    WINDOWS_COMMANDS, WINDOWS_FILE_COMMANDS, WINDOWS_LEGACY_COMMANDS,
    WINDOWS_PRESET_GROUPS as WINDOWS_PRESET_GROUPS,
)

BUILTINS = [
    *APP_COMMANDS,
    *WINDOWS_LEGACY_COMMANDS,
    *LEGACY_STEAM_GAME_COMMANDS,
    *WINDOWS_FILE_COMMANDS,
    *WINDOWS_COMMANDS,
    *DISCORD_COMMANDS,
    *OFFICE_COMMANDS,
    *CHROME_COMMANDS,
    *YOUTUBE_COMMANDS,
    *TELEGRAM_COMMANDS,
    *SPOTIFY_COMMANDS,
    *STEAM_COMMANDS,
]

# Keep IDs for existing phrases and user overrides without duplicate library rows.
HIDDEN_DEFAULT_IDS = {entry["id"] for entry in LEGACY_STEAM_GAME_COMMANDS}
HIDDEN_DEFAULT_IDS.update(entry["id"] for entry in APP_COMMANDS if entry["target"] in {"firefox", "edge"})
