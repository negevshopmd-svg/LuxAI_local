"""Default commands in registry order. The preset families live in their own modules."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_chrome_commands import CHROME_COMMANDS
from luxai.default_discord_commands import DISCORD_COMMANDS
from luxai.default_office_commands import OFFICE_COMMANDS
from luxai.default_steam_commands import STEAM_COMMANDS
from luxai.default_telegram_commands import TELEGRAM_COMMANDS
from luxai.default_windows_commands import (
    WINDOWS_COMMANDS, WINDOWS_FILE_COMMANDS, WINDOWS_LEGACY_COMMANDS,
    WINDOWS_PRESET_GROUPS as WINDOWS_PRESET_GROUPS,
)

BUILTINS = [
    *APP_COMMANDS,
    *WINDOWS_LEGACY_COMMANDS,
    *STEAM_COMMANDS,
    *WINDOWS_FILE_COMMANDS,
    *WINDOWS_COMMANDS,
    *DISCORD_COMMANDS,
    *OFFICE_COMMANDS,
    *CHROME_COMMANDS,
    *TELEGRAM_COMMANDS,
]
