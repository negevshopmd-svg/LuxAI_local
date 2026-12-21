# LuxAI Local / Jarvis — Project handoff and architecture

> START HERE for anyone (human or AI) who works on this repository. Rules and the release
> workflow are in **CLAUDE.md**; the full history is in **CHANGELOG.md**. Always check
> `version.txt` and the latest commits first — this file describes 0.4.2x (2026-11-20).

## What it is
A Windows 10/11 (64-bit) desktop voice assistant called **Jarvis**. Python 3.11 + PySide6, its
own `.venv` inside the installation folder. Interface and replies in Russian, Romanian and English.
Local first: speech recognition (faster-whisper), voices (Piper / Windows; optional Fish Audio cloud),
offline translator (NLLB-200), OCR (Tesseract) and an optional local GGUF model all run on the PC.
An optional cloud planner (Gemini, OpenAI, DeepSeek, …, user's own key) handles unfamiliar
commands; the local Windows executor still validates and runs every action.

## Folder layout (installation = repository minus dev files)
| Path | Role |
| --- | --- |
| `run_windows.bat` | Start: checks the venv (cached), builds Jarvis.exe, uses this folder's admin task if any, else starts `launch_windows.py`. |
| `launch_windows.py` | Bootstrap with visible errors: single-instance mutex per folder, refuses to start during an update, finishes an interrupted update (`Update.py --resume`), native crash log. |
| `main.py` | Starts the application. `MainWindow` owns Qt signals, settings, service wiring and shutdown. See the feature map below. |
| `luxai/` | All modules (map below). |
| `Update.bat`, `Update.py`, `scripts/fetch_updater.py`, `scripts/release_signature.py` | Signed updater. |
| `install_windows.bat`, `scripts/install_windows.ps1`, `scripts/setup_ui.ps1` | Installer/repair and the WPF setup window shared with the updater. |
| `browser_extension/` | Chrome/Edge extension (installed on the PC): reports the playing video and its media to Jarvis. |
| `README_RO.txt` / `README_RU.txt` / `README_EN.txt` | User guide + per-version notes (installed on the PC). |
| `release_manifest.json` + `.sig` | Ed25519-signed list of every file of the release. |
| `runtime_cleanup_manifest.json` | Hashes of dev-only files, so old copies are removed from user PCs. |
| `models/`, `voices/`, `.luxai_data/`, `config.json`, `.venv/` | User data — never overwritten by updates, not in git. |

## Startup and update chain
1. `Update.bat` (ASCII, CRLF) finds Python, runs `scripts/fetch_updater.py` from the INSTALLED copy:
   GitHub API exact commit → git blob hash check → signature of the new `Update.py` → no downgrade →
   bootstrap lock. Without `fetch_updater.py` it stops (no unsigned route).
2. `Update.py` (holds `.luxai_data/updater.lock`): closes this folder's Jarvis (also the elevated one
   through its own task), downloads the zip, extracts once, **verifies every file against the signed
   manifest**, validates requirements, then one transaction: stage files + durable journal
   (`.luxai_update_journal.json`) → move into place → remove files the new version dropped →
   libraries (installed only when `requirements.txt` changed; `pip freeze` snapshot restored exactly
   on failure) → GGUF / OCR / translator (optional steps) → write `.luxai_update_state.json`.
   Any failure restores code, removed files and libraries. `.luxai_update_pending.json` marks an
   update in progress.
3. `launch_windows.py` refuses to start while the updater lock is held, finishes a left journal under
   the same lock, and asks before starting when the pending marker is still there.
4. Setup window: `Update.py`/`install_windows.ps1` write JSON-lines events (plan/step/detail/log/bytes/done
   with ro/ru/en text) that `scripts/setup_ui.ps1` shows (fonts copied to temp — WPF locks them).

## Publishing the browser extension (optional, one-click install)
Today the user installs `browser_extension/` once with «Load unpacked» (the guided window in
`luxai/ui_browser_extension.py`; Jarvis offers it when captions start). On Windows Chrome installs other
extensions silently only from the Chrome Web Store, so for a one-click install:
1. `python tests/build_extension_package.py` → `dist/jarvis-film-captions-<version>.zip`.
2. https://chrome.google.com/webstore/devconsole (Google developer account, one-time fee) → New item → upload.
3. Listing: name «Jarvis Film Captions»; summary «Lets the Jarvis desktop assistant (LuxAI Local) prepare film
   captions in advance»; category Accessibility. Single purpose: tell the Jarvis app on the same PC which
   video plays and where. Permissions: `webRequest` + all sites (find the media a page plays),
   `storage` (per-tab list in session storage). Data: no personal data collected or sent anywhere; it only
   talks to 127.0.0.1. Privacy policy: the same sentence, hosted e.g. on the GitHub repository page.
4. After approval put the store ID in `STORE_ID` in `luxai/ui_browser_extension.py`; the guide then opens the
   store page («Add to Chrome»).

## Release signing
Release numbering goes from `0.4.6z` to `0.4.7`, then `0.4.7a`. Always publish the bare number first after z.
The Telegram screenshot release was originally labelled with the letter too early. Its signed
package keeps the existing distribution number so installations can accept the corrected label.

`tests/sign_release.py` builds the manifest from the git index and signs it with the private key
(DPAPI-encrypted at `%USERPROFILE%\.luxai_release\signing_key.bin`; `--init` creates one). The public
key is built into `Update.py` and `scripts/release_signature.py`. `.bat/.cmd` are hashed with LF ends.

## Window and extension features (`luxai/`)

`main.MainWindow` and `luxai.extensions_runtime.ExtensionsRuntime` are the two Qt owners. Both
compose feature mixins. Keep signal declarations on the Qt owner. Place feature state and signal
connections in the corresponding feature's `_*_init()` method. Call that method explicitly from
the owner before starting listeners. Keep the feature modules importable on their own.

| Main window module | Responsibility |
| --- | --- |
| `window_interface.py` | Window shell, navigation, appearance, language, tray and geometry |
| `window_chat.py` | Conversation, drafts, attachments, memory and backup pages |
| `window_common.py` | Recognition options and shared card layout |
| `window_checks.py` | Cloud, local model and voice checks |
| `window_audio.py` | Listener, input diagnostics and speech queue |
| `window_commands.py` | Editor, command wizard, hotkeys, schedules and remote triggers |
| `window_requests.py` | Voice and typed input, pending prompts, command queue and results |
| `window_routing.py` | Ordered dispatch, saved commands and fallbacks |
| `window_agent.py` | Tasks, checkpoints, model replies and file edits |
| `window_desktop.py` | Foreground window, screen inspection, selection and direct input |
| `window_macros.py` | Step sequencing, waits, visual steps and direct macros |
| `window_discord.py` | Discord drafts, review, delivery and call controls |

A typical command enters `RequestMixin.run_command` through the window, reaches
`RoutingMixin._dispatch_command`, then returns to `RequestMixin._resolved_command`.
Keep the stage order in the dispatcher. Use the existing generation checks for late replies.

| Extension module | Responsibility |
| --- | --- |
| `extensions_runtime.py` | Startup, settings application, hotkeys, text dispatch and shutdown |
| `runtime_captions.py`, `runtime_film.py` | Live audio and translated overlay, browser bridge and playback timing |
| `runtime_avatar.py`, `runtime_island.py`, `runtime_pet.py` | Desktop overlays |
| `runtime_dictation.py`, `runtime_text.py` | Dictation, selection tools, document search, translation and reading |
| `runtime_pc_control.py`, `telegram_control.py`, `telegram_screenshot.py`, `telegram_confirmations.py` | Telegram private owner checks, menus, opt-in capture and single-use approvals |
| `runtime_notifications.py` | Notification delivery |
| `runtime_meeting.py`, `runtime_streamer.py` | Meeting notes and streaming |
| `runtime_conversion.py`, `runtime_files.py` | Conversion, screenshots and Downloads cleanup |
| `runtime_home.py`, `runtime_secrets.py` | Home Assistant operations and shared extension credential handling |
| `runtime_clipboard.py` | History, persistence, shortcuts and paste |
| `runtime_reminders.py` | Timers, alarms and breaks |
| `runtime_common.py`, `runtime_helpers.py`, `runtime_desktop.py` | Reply type, local utilities and operating system primitives |
| `runtime_widgets.py` | Shared popup controls and reminders |

Patch external effects in the module that uses them. For example, patch
`luxai.window_audio.speak` for queued speech and `luxai.runtime_clipboard._send_paste` for pasting.
`tests/test_module_boundaries_046w.py` checks for duplicate methods and imports back into the owners.

## Module map (`luxai/`)
- **Voice in/out:** `voice.py` (microphone loop, VAD, «stop» barge-in `_BargeInDetector`),
  `speech_inference.py` (short utterances), `windows_microphone.py` (reconnect),
  `voice_rules.py`, `audio_devices.py`, `listening_controls.py`, `voices.py` (Piper/Windows/Fish,
  prefetch), `fish_tts.py`, `voice_presets.py`.
- **Understanding commands:** `fast_intents.py`, `task_intents.py`, `intent_routing.py`, `voice_desktop.py`,
  `voice_actions.py`, `voice_files.py`, `voice_shortcuts.py`, `response_language.py`.
- **Timed key presses** use `delayed_keys.py` and `ui_delayed_key.py`. They stay in memory for the current session.
- **Command library:** `command_registry.py` (validated, allow-listed; `fingerprint()` for caching),
  `default_commands.py`, `command_triggers.py` (hotkeys, schedules, events), `command_transfer.py`,
  `command_wizard.py`, `command_recording.py`, `action_catalog.py`, `desktop_actions.py`, `macro_planner.py`,
  UI: `ui_commands.py`, `ui_command_*.py`, `ui_action_picker.py`, `app_icons.py`.
- **Agents:** `agent.py` (local executor), `online_agent.py` + `api_providers.py` + `api_verification.py`
  + `gemini_models.py` + `cloud_http.py` (cloud planner), `task_agent.py` / `desktop_agent.py` /
  `adaptive_tasks.py` / `visual_reasoner.py` / `visual_click.py` (evidence-driven task loop),
  `task_memory.py`, `agent_experience.py`, `model_json.py`, `local_shell.py`.
- **Local AI:** `gguf_backend.py` + `gguf_worker.py` (isolated llama.cpp process per request),
  `local_ai_setup.py`, `local_ai_status.py`, `local_ai_health.py`, `local_models.py`.
- **Windows:** `win32.py`, `windows_apps.py`, `windows_control.py`, `windows_volume.py`, `keys.py`,
  `screen.py` + `ocr_setup.py` (Tesseract), `screen_interact.py` (UI Automation), `selection.py`,
  `scroll_assist.py`, `admin_mode.py` (per-folder admin task), `jarvis_exe.py`.
- **Discord / Steam / web:** `discord_audio.py` (mic/deafen via UIA, offline), `discord_shortcuts.py`,
  `discord_*` (visual, verified flows), `steam_games.py`, `steam_profile_visual.py`, `websites.py`,
  `web_research.py`, `research_notepad.py`, `weather_service.py`.
- **Extensions (plugins page):** `extensions_catalog.py` (21 plugins, settings schema),
  `extensions_runtime.py` (coordinates the feature modules listed above), UI `ui_extensions.py`, `ui_extension_settings.py`.
  Working: smart dictation (`dictation.py`), notification reader (`notifications.py`), read aloud
  (`translation.py`), live captions (`live_captions.py`, `loopback_audio.py`; «Hybrid»: fast draft + translation,
  precise correction on its own thread), film captions in advance (`film_captions.py` + the Chrome/Edge
  extension in `browser_extension/`, local bridge on 127.0.0.1:47321; FFmpeg talks only to the media
  gateway `media_proxy.py`: public addresses, verified HTTPS, rewritten HLS playlists, per-film sessions), clipboard history
  (`clipboard_store.py`, `clipboard_native.py`, `ui_clipboard.py`), quick inserts, visual avatar
  (`avatar.py`), breaks, PC Control via Telegram bot (`telegram_control.py`), timers and
  alarms (`timers.py`), converter (`converter.py`, `ui_convert_circle.py`), screenshots, downloads cleanup,
  text helper (`text_helper.py` + `ui_text_helper.py`: selection → fix / improve / shorten / translate / reply /
  own request → replace; cloud AI or the local GGUF model, offline NLLB for translation), action circle
  (`action_circle.py`: radial menu with your commands, window actions, media keys, search of the selection;
  drawn by `ui_convert_circle.RadialMenu`), status island (`status_island.py` activities + `IslandProbe` thread for
  media session / volume / battery / toasts via WinRT in MTA, `ui_status_island.py` painted morphing window,
  `runtime_island.py` mixin of the runtime; `game_detect.py` games + Steam names/pictures, `steam_activity.py`
  Steam downloads from content_log, `discord_island.py` Discord call / mute / volume; per-source priorities `p_*`).
  meeting notes (`meeting_notes.py` recording/transcription/notes, `runtime_meeting.py` session mixin,
  `ui_meeting.py` REC pill).
  Ask your documents (`documents_search.py`) searches selected folders on a worker and reuses the attachment
  reader for text extraction. It returns excerpts and source paths in chat. The optional AI receives
  numbered excerpts. It uses a local model by default, with cloud access controlled by an explicit setting.
  Desktop pet and streamer helper have their own runtime modules. Smart home uses
  home_assistant.py for local REST calls, smart_home.py for exact device commands, runtime_home.py
  for worker results and confirmation, and ui_smart_home.py for the embedded device controls.
  Credentials stay in Windows protected storage. The Home Assistant token is bound to its server origin.
- **Translation:** `offline_translate.py` (NLLB-200 600M CTranslate2 int8, pinned revision + SHA-256,
  repair in background), `chat_translate.py` («translate …» in the chat).
- **Attachments:** `chat_attachments.py`, `attachment_chat.py`, `attachment_documents.py`,
  `clipboard_attachments.py`, `file_actions.py`, `ui_attachments.py`, `ui_chat_composer.py`.
- **UI shell:** `styles.py`, `icons.py` (Lucide + project SVGs), `ui_fonts.py` (Onest, Fuzzy Bubbles,
  Pangolin), `ui_home.py`, `ui_sidebar.py`, `ui_window_chrome.py`, `settings_panel.py`,
  `ui_preferences.py`, `settings_updates.py` (update check), `ui_i18n.py` (RU source → EN/RO table),
  `ui_screen_assist.py`, `cloud_status.py`, `diagnostics.py`.
- **Shared helpers:** `atomic_io.py` (unique temp + fsync + replace with retry), `background.py`
  (`LatestWorker`, `SerialQueue`), `secure_keys.py` (DPAPI keys; `saved_api_key` vs environment).

## Threading rules
Qt objects only on the GUI thread. Everything slow runs on a worker and comes back through a Signal:
clipboard reads (Win32 API), picture encoding, history load/save, notifications SQLite, translations,
downloads cleanup, UAC wait, screenshot PNG, OCR, model loading, cloud calls. Late results are
dropped by a generation number (dictation, Telegram bot, clipboard load, speech).

## Data the app keeps (never in git)
`config.json` (validated on load, original copied aside when fixed), `.luxai_data/` (commands,
timers, clipboard history encrypted with DPAPI, OCR, admin task name, updater lock), `.luxai_secrets`
/ DPAPI key files, `models/` (Whisper, GGUF, NLLB), `voices/` (Piper), `logs/`.

## Tests
`tests/` (~160 modules, ~1650 tests): `tests/run_suite.py` runs each module in its own process.
Qt tests use real widgets with mocks for Windows. `tests/build_runtime_manifest.py` refreshes the
dev-file catalog; `tests/test_runtime_distribution.py` fails until it is run after editing dev files.
`tests/test_audit_fixes_042r.py` and `tests/test_audit2_fixes_042w.py` cover the two audit reports.

## Known limits / open points
- Not testable here: real slow clipboard owners, UAC prompt, a real Telegram bot, the live microphone loop.
- The local GGUF model starts a fresh isolated process per request (deliberate crash isolation).
- Clipboard events within ~60 ms are read once (the current content) — documented in `clipboard_native.py`.
- Many functions are still long (C901 under 40 but above Ruff's default); split when you touch them.
