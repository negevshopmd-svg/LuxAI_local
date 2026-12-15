"""Control Spotify Desktop only. Never send system media keys or change master volume."""
from __future__ import annotations

import asyncio
import ntpath

from luxai.default_spotify_commands import SPOTIFY_LABELS, SPOTIFY_SHORTCUTS
from luxai.screen_interact import _valid_external_window
from luxai.window_tools import process_path, program_windows, window_pid
from luxai.windows_shortcuts import press_in_window

_SOURCE_IDS = {"spotify", "spotify.exe", "spotifyab.spotifymusic_zpdnekdrzrea0!spotify"}
_VOLUME = {"louder", "quieter", "mute", "unmute"}
_NO_AUDIO = "Включите музыку в Spotify Desktop, чтобы появилась аудиосессия."
_NO_WINDOW = "Откройте окно Spotify Desktop и повторите команду."
_REJECTED = "Spotify не принял команду. Проверьте воспроизведение и доступность функции."


class SpotifyError(OSError):
    """A localized message safe to display in the command history."""


def _spotify_window(preferred_hwnd):
    """Choose by program, never by a song title or a browser tab named Spotify."""
    windows = program_windows()
    if preferred_hwnd in windows:
        windows.remove(preferred_hwnd)
        windows.insert(0, preferred_hwnd)
    for hwnd in windows:
        pid = window_pid(hwnd)
        if ntpath.basename(process_path(pid)).casefold() != "spotify.exe":
            continue
        try:
            if _valid_external_window(hwnd)[0] == pid:
                return hwnd, pid
        except (OSError, ValueError):
            continue
    raise SpotifyError(_NO_WINDOW)


def _set_volume(sessions, target):
    # Take the snapshot first. Several audio streams can share a volume control.
    changes = []
    mute = target in {"mute", "unmute"}
    for session in sessions:
        try:
            process = session.Process
            if not process or process.name().casefold() != "spotify.exe":
                continue
            volume = session.SimpleAudioVolume
            if mute:
                changes.append((volume, int(target == "mute")))
            else:
                delta = 0.1 if target == "louder" else -0.1
                changes.append((volume, min(1.0, max(0.0, volume.GetMasterVolume() + delta))))
        except Exception:  # A process or COM session may have gone away.
            continue
    if not changes:
        raise SpotifyError(_NO_AUDIO)
    for volume, value in changes:
        if mute:
            volume.SetMute(value, None)
        else:
            volume.SetMasterVolume(value, None)


def _audio_control(target):
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        _set_volume(AudioUtilities.GetAllSessions(), target)
    finally:
        comtypes.CoUninitialize()


def _spotify_session(manager):
    for session in manager.get_sessions():
        try:
            source = session.source_app_user_model_id.casefold()
        except (OSError, AttributeError, RuntimeError):
            continue
        if source in _SOURCE_IDS:
            return session
    raise SpotifyError(_NO_AUDIO)


async def _transport(target):
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )

    session = _spotify_session(await Manager.request_async())
    if target in {"pause", "play"}:
        status = session.get_playback_info().playback_status
        if target == "pause" and status == Status.PAUSED:
            return "Spotify уже на паузе."
        if target == "play" and status == Status.PLAYING:
            return "Spotify уже играет."
    if target == "restart":
        accepted = await session.try_change_playback_position_async(0)
    else:
        command = {"pause": session.try_pause_async, "play": session.try_play_async,
                   "next": session.try_skip_next_async, "previous": session.try_skip_previous_async}
        accepted = await command[target]()
    if not accepted:
        raise SpotifyError(_REJECTED)
    return "Команда передана Spotify."


def perform_spotify_control(target, preferred_hwnd=0):
    if not isinstance(target, str) or target not in SPOTIFY_LABELS:
        raise ValueError("Неизвестная команда Spotify.")
    if target in SPOTIFY_SHORTCUTS:
        press_in_window(SPOTIFY_SHORTCUTS[target], *_spotify_window(preferred_hwnd))
        if target == "like":
            return "Отправлена команда Spotify для добавления трека в любимые или удаления из них."
        return "Команда передана Spotify."
    try:
        if target in _VOLUME:
            _audio_control(target)
            return "Команда передана Spotify."
        return asyncio.run(asyncio.wait_for(_transport(target), timeout=4))
    except SpotifyError:
        raise
    except Exception as exc:
        raise SpotifyError(_REJECTED) from exc
