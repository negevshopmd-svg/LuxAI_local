LUXAI LOCAL (JARVIS) 0.4.7c — UPDATE 2026-12-26

0.4.7c — Jarvis now gives the meeting journal time to finish writing during a fast restart. Stopping a recording also checks the last short audio fragment.

0.4.7b — Jarvis keeps the original files when meeting recovery is uncertain and protects task history. Telegram menus have pages and distinguish commands with identical names. Fixes cover file creation and undo, Excel formulas and long identifiers, document searches and automatic triggers.

0.4.7a — Confirm actions in your private bot chat. For example, ask the PC to sleep, then tap a button or type yes or no. You can also answer on the PC. Only the first response counts. Turn this off in Extensions → PC Control → Telegram menu. Scripts and permission to send screenshots to cloud AI still require approval on the PC.

0.4.7 — In Extensions → PC Control → Telegram menu, enable Screenshots. In your private bot chat, send /screenshot or “Send me a screenshot”. Type /menu to show the Screenshot button. The bot sends the primary display only to the owner while the PC is unlocked. No copy is saved on the computer.

0.4.6z — Quitting Jarvis waits for the microphone to stop and exits even when the window is hidden. Reopening right away waits for the previous session to finish. Minimizing to the tray keeps listening. Captions, meeting notes and Discord microphone commands respond faster.

0.4.6y — Jarvis recognizes short commands faster and reconnects the microphone. You can turn off Fast response in Settings → Voice input. Say “Press Enter in 20 minutes” or “Cancel key press”. If Jarvis asks which key, say its name or pick one in the bar at the top. The countdown appears in the same bar. Jarvis presses the key only if the same window is active. Quitting Jarvis cancels the request.

0.4.6x — Smart home controls lights, switches and scenes through Home Assistant. In Extensions, enter the local server address and long-lived token, then click Check connection. Assign short names and say “Smart home, set desk to 40%”. Switches and scenes require confirmation on this PC.

0.4.6w — The main window and extensions are now organized by feature. Chat, voice, commands and captions have separate modules to simplify maintenance. The interface and settings stay the same.

0.4.6v — Memory and backups open inside the main Jarvis AI window. Use the back arrow or Esc to return to your chat with your draft intact. During a backup review or deletion prompt, the first press returns to the list without making any changes.

0.4.6u — 39 YouTube commands, AI memory and edit history. Click the player and say “YouTube captions” or “YouTube speed up”. In chat, open AI memory or say “Remember preference: keep replies brief”. Notes are local by default. Open Agent tasks to check progress or resume an interrupted task. Review changes before saving. Under Files and backups you can undo a new edit if the file is still unchanged.

0.4.6t — Consistent menus, file recovery and live caption warnings. In chat, use Files and backups to select a text file from another folder, forget the selection or restore a backup under a new name. Jarvis remembers unchanged files after restart. Request targeted edits on large HTML pages and in PowerPoint tables. For Excel, name the sheet and cells, for example B1100:B1110. Live captions buffer short spikes and report skipped audio. Short phrase detection, interface translations and command speed have also improved.

0.4.6s — The island now has a control centre and a seekable player. Click the grid for CPU, RAM, Windows volume and up to six favourite apps. The gear opens settings and the pin keeps the panel open. The compact player can show a clock instead of the title. Drag the timeline to seek in supported players.

0.4.6r — Python compatibility checks on GitHub. For Python 3.15 and 3.16 the summary lists missing Windows packages before installation. Full regression testing continues on Python 3.11–3.14.

0.4.6q — Settings keeps the last section selected at the bottom of the page. Resizing the window or rewrapping the text after a search keeps the end of the page in view.

0.4.6p — Adding slides keeps the existing presentation intact. Romanian commands also work without diacritics. When creating a file, “Look in Downloads” stays in the text. Jarvis reports a failed step in the app and in Telegram.

0.4.6o — 32 commands for Spotify Desktop. Find playback, sections and extra controls under Manage Spotify. Say “Spotify volume down”, “Spotify queue” or “Spotify restart track”. Start a track in the Windows app to enable playback and volume controls. Like adds the song to Liked Songs or removes it if already saved.

0.4.6n — Large HTML presentations. Say “Change index.html to show all the planets with 24 slides and 3000 lines of code”. Solar System content works offline without a model. For other topics, the local model drafts slides in batches. Navigate with arrow keys or a swipe and edit individual slide headings.

0.4.6m — Websites on your chosen topic. Say “Write a simple website about vibe coding in index.html”. Jarvis accepts text without a separate heading and retries once if the body is missing. A starter page is clearly identified and never replaces existing work.

0.4.6l — Streamer helper and verified file edits. Enable the plugin to control OBS scenes, live streams, recording, the microphone and replay clips. Pick any combination of the status island, on-screen feed and voice for Twitch chat.
After creating an HTML file, say “Write a simple website about you in it” or name index.html. Jarvis checks the saved file and keeps a backup when editing. You can also use owner messages from Telegram.

0.4.6k — Say “Translate the video to English” for this caption session. Jarvis uses loaded subtitle tracks or prepares accessible audio before playback. The precise model can take up to 22 seconds at startup. Reload the Jarvis Film Captions extension or restart the browser, then reopen the video. Live streams and protected video depend on available playback sound.
The status island clears the previous frame as it shrinks. Say “Create an HTML file on the desktop” to create and verify index.html. Existing files keep their contents.

0.4.6j: In Tools, use the Recheck button on either AI card to run an extra local or cloud check.

0.4.6i: In Tools, select Test voice to play a sample and check the selected voice.

0.4.6h: Audit fixes for shutdown cancellation, window position, meeting recovery, document search, PowerPoint tables and formatting, screen actions, and Wi-Fi events.

0.4.6g: Enable Ask your documents in Extensions and choose search folders. Ask “Search my documents for the lease”. Jarvis shows excerpts and sources. Local AI can write an answer. Cloud AI is off by default.

0.4.6f: The Media keys extension has been removed.

0.4.6e: Command-tree guides continue through the last expanded folder to the last visible command.

0.4.6d: Manage Steam adds 10 client commands. Say “Open [game title]” to find a game in the local Steam libraries.

0.4.6c: Manage Telegram has 29 commands for chats, folders, drafts, and the window.

0.4.6b: Manage Google Chrome has 52 commands for tabs, navigation, pages, and tools, including tab search and copying the page address.

0.4.6a: Command and app icons keep their colors when you select a row.

0.4.5z: The Microsoft Office group in Default Commands uses the Office logo with a transparent background.

0.4.5y: Default Commands → Microsoft Office has Word, Excel and PowerPoint folders. Ask for a DOCX, XLSX or PPTX in chat, or attach a file to edit. Review the result before saving.

0.4.5x: Discord is now inside Default Commands, with four folders. Disabled commands are red and partially enabled groups are amber.

0.4.5w: The Commands tree has subtle folder guides, rounded row highlights, and distinct chevrons to expand or collapse every branch.

0.4.5v: Commands → Manage Windows now has 47 presets in six folders, with Russian, Romanian and English phrases.

0.4.5u: «BETA» now sits on the same line as the version, not higher.

0.4.5t: «BETA» beside the version has no outline and sits exactly in the middle.

0.4.5s: The open sidebar shows «BETA» beside the version — until version 1.0.0.

0.4.5r: «What's new» opens inside Jarvis (Settings → What's new): one card per version, like
news in Steam, in the interface language.

0.4.5q: The island shows a paused video again: the other title came from YouTube itself (the same video
has one title in its player and another on the page), not from another tab.

0.4.5p: The island no longer shows an old paused video of another browser tab instead of the one
you are watching (and ▶ cannot start it by mistake).

0.4.5o: «Advanced» in «New command» starts closed; the arrow opens it.

0.4.5n: Questions and messages (delete, rename, «Actions with AI», errors, confirmations) are a card
inside the Jarvis window, like «Full access»: no separate windows, a click beside closes them.

0.4.5m: The «Run on a schedule» card: the date starts from today (not 01.01.2000), the date field
and the calendar match the app, and the tabs are no longer cut.

0.4.5l: The «New command» page no longer shows a dark line along its sides and between the cards.

0.4.5k: «New command» works like Luxify's: an action is added at once and set up right in its
row (a point picked with a click on the screen, «change action», rows are dragged). Hotkey,
schedule and event have their own cards; new events: program closed, sound, charger, idle,
lock, internet, Wi-Fi, Jarvis started; «every N minutes».

0.4.5j: «Add action» looks like Luxify's: a card in the middle of the window that cannot be
dragged and closes with a click beside it. It now has every Luxify action (click on text, type
into a field, wait for text, mouse drags, sleep timer, arrange windows, run another command,
shut down/restart the PC and more). The «New command» page is redone like Luxify's.

0.4.5i: Film captions in advance now work on any site (kinogo etc.), not only on YouTube: Jarvis
translates the audio the player has already loaded, and the video waits for the first lines.
Restart the browser once after the update so the Jarvis extension 1.13 loads.

0.4.5h: Steam sync: Workshop mod updates (e.g. RimWorld) no longer stay stuck at «0%» — the island
shows them as «Game · Workshop» and clears them when Steam is done; at start, long-finished
downloads are not announced again.

0.4.5g: The «/» list lights one row: the mouse moves the choice (and the explanation on the right).

0.4.5f: The «+» and permission menus open with no row chosen; only the row under the mouse (or the
one picked with the arrows) is lit.

0.4.5e: The chat bar's buttons react to the mouse: «+» lights up as a rounded square with «Add» above
it; the send and permission buttons do too.

0.4.5d: A second click on «+» (or on the permission button) closes the menu instead of reopening it.

0.4.5c: Slash commands in the chat: type «/» and pick from the list (/mic, /quiet, /screenshot, /ocr,
/captions, /notes, /settings, /full and more); the arrows choose, Enter runs, Esc closes. They are in
the «+» menu too.

0.4.5b: The chat's «+» now opens a tidy rounded menu, as in chat assistants: «Add files or photos»
(also Ctrl+U) and «Add folder».

0.4.5a: Jarvis remembers where its window was and how big (and whether it was maximized): the
next start opens it there. When that place is no longer on any screen, it opens in the middle.

0.4.4z: When Jarvis already runs (also hidden in the tray), run_windows.bat opens its window. A
Jarvis whose window closed can no longer stay running without one (the reason nothing started):
after 20 seconds it ends and writes into the log what held it.

0.4.4y: When the updater still has to stop Jarvis by force, the log gives the right reason (it
did not close in time, or it is a version that could not be asked yet).

0.4.4x: During an update Jarvis is asked to close itself (like «Quit» in the tray) and has time to
finish its saves; only when it does not close within 12 seconds is it stopped by force, and the log
says so plainly.

0.4.4w: The «Full access» confirmation now appears inside the Jarvis window (the background is
dimmed), not as a separate window; a click beside it or Esc closes it.

0.4.4v: Next to «+» in the chat there is a new button: how Jarvis confirms actions. «Ask
permission» (always), «Confirm for me» (only risky ones, as before) or «Full access» (asks nothing;
each such action is written into the chat). Full access turns on only after a confirmation window;
commands from Telegram still ask on the PC.

0.4.4u: Eighth re-check of the eighth audit. When a meeting is recovered, a line counts as already
saved only when the very same words were said at the same moment (another number or a «not» is no
longer lost); damaged times in the transcript no longer stop the recovery.

0.4.4t: Seventh re-check of the eighth audit. A meeting recording without a position confirmed on
disk is read again from the beginning after a crash (not from the last saved line), and lines
already saved are not written a second time.

0.4.4s: Sixth re-check of the eighth audit. After a crash, a meeting recording goes on from the last
audio position confirmed on disk (not from the last saved line), so no line is lost without a
trace; the audio device is released also when it starts right at the end of the wait.

0.4.4r: Fifth re-check of the eighth audit. A recording whose size cannot be read is no longer
taken for empty (the audio is kept); a piece whose text could not be written to disk stays listed
until the notes are saved; the audio device is released also when its start fails too late.

0.4.4q: Fourth re-check of the eighth audit. A read error in a recording is no longer taken for
«no speech» (the audio is kept), and unrecognised pieces stay listed until the notes are saved; a
stopped voice reply no longer gives even its first samples to the speaker; a clipboard history with
an unknown structure is kept in a copy.

0.4.4p: Third re-check of the eighth audit. Piper voice and WAV replies each play on their own
audio stream: a stopped reply no longer starts late. Stopping meeting notes still writes them when
the disk refuses the WAV header; an untranscribed piece is not skipped when the disk is full;
clipboard items with odd data are repaired and the original is kept in a copy.

0.4.4o: Second re-check of the eighth audit. A clipboard history with a wrong structure is copied
aside before saving; meeting pieces still to retry survive a crash; an audio device stuck while
starting no longer blocks the stop-voice button; the REC pill shows «Paused» and «No sound»
separately, and a disk write error is reported at once.

0.4.4n: Re-check of the eighth audit. The clipboard history is no longer lost on a quick close nor
overwritten when its file is damaged; the «● REC» pill says «Connecting» until sound is really
recorded and shows each track (PC / MIC); pieces not transcribed during a meeting are tried again
at the end; a shortcut a plugin hands over to a saved command no longer stays unregistered; a stuck
audio driver no longer stops the voice.

0.4.4m: Fixes from the eighth audit (25 findings). Meeting recordings are no longer lost when moving
or transcribing fails; damaged command, timer and clipboard history files are copied aside instead of
overwritten; schedules missed while Jarvis was closed are reported; voices download from a pinned,
verified version. Browser extension: 1.12.1.

0.4.4l: Extension cards are always split in half. The status island now opens with Ctrl+Alt+J
(Ctrl+Alt+I stays with Quick inserts — both had it before), Media keys “next track” is Ctrl+Alt+M.

0.4.4k: “Windows sleep mode” (or just “sleep mode”) now puts the PC to sleep — after the usual question.
Jarvis no longer starts other programs' shortcuts that merely contain the word (before, “settings”
started Cheat Engine's “Reset settings”) and never starts “Uninstall / Reset / Update …” shortcuts.

0.4.4j: New “Desktop pet” plugin (Extensions → Desktop): a pixel friend on the screen — Glow the
jellyfish, Nika, Purr the cat, Bolt the robot or Puff the ghost. It walks, sits on windows and the
taskbar, dances to music, sleeps while you are away and answers when you talk to Jarvis. Drag it with
the mouse, click it for a somersault. By voice: “show the pet” / “hide the pet”.

0.4.4i: Jarvis understands short names: “ds” = Discord, “tg” = Telegram, “yt” = YouTube, “mic” =
microphone. For example, “mute my mic in ds” mutes the microphone in Discord.

0.4.4h: “Yes” now answers “Should I put the computer to sleep?” (before, Jarvis asked again and
again), and “put Windows to sleep” is understood directly. The question is in your language.

0.4.4g: The Telegram bot (PC Control) now understands messages in your own words: “volume 10%”,
“create a file…”, a question to the AI. Jarvis runs them like a command typed in its chat and sends
the answer to Telegram. ⚠ steps still ask on the PC. Turn it off in Extensions → PC Control →
“Talk to Jarvis in your own words”.

0.4.4f: Steam downloads in the island now match Steam: once the download is done, the island shows
the full size and 100% (before, an estimate such as «≈201 / 470 MB» stayed), and sizes use the same
units as Steam (448.6 MB).

0.4.4e: Romanian and English commands are understood better at the same speed. Tested on 118 commands per
language: Romanian — errors 46% → 38%, wrong first word 31% → 24%; English — errors 9% → 4%.

0.4.4d: Fewer recognition errors at the same speed. Tested on 149 commands (Steam, Discord, apps, music, windows,
timers…) read by three different voices: wrong first word 19% → 12%, word errors 19% → 16%. Jarvis now repairs a
garbled first word of a Russian command («Окрой» → «Открой»).

0.4.4c: Commands are faster and better understood. Jarvis starts recognising at the first short pause and, when
it is a known command, does it at once — without waiting for the whole pause after speech (measured: 6.4 s →
4.5 s after the last word). Russian now has a recognition hint (errors 38% → 23%). “Louder / quieter”, “pause”,
“next track”, “close the window” now run right on the PC — no AI, no internet.

0.4.4b: New plugin “Video and call notes” (Extensions → Voice and sound). Press Ctrl+Alt+N or say “start
notes”: Jarvis records the PC sound and the microphone (a “● REC” pill with pause and stop appears) and
transcribes as it goes. After Stop it writes notes — in short, topics, decisions, tasks (who / what / when)
and open questions — and opens them as a file in Documents\Jarvis\Notes. The cloud AI or the local model
writes them; without AI you get the transcript. The sound stays on the PC and is deleted after the notes.
Record other people only with their consent.

0.4.4a: A new look for the Action circle: round buttons on a ring, each group in its colour (your commands,
search, window, media); the button under the mouse grows smoothly and glows, and its full name shows in the
centre. Commands get a fitting icon (site, app, game…), labels fit in two lines, and the circle opens with a
short animation. The converter's circle looks the same now.

0.4.3z: The update window now shows only what the update itself downloads. Before, it counted all of the PC's
traffic, so a Steam download at the same time looked like a 2 GB update.

0.4.3y: The status island does more. Games: the game's icon and name (from Steam — with its banner), how
long you have played and the total today; it opens by itself for 4 s when a game starts and says “You played
1 h 05 min” when it ends. Steam: what downloads or installs, percent, GB, speed and time left; “Installed” at
the end. Discord: in a call — where / with whom, how long, buttons for the mic, sound and Discord's volume
(louder / quieter). New settings “What to show and what matters more”: for each source Off / Low / Normal /
High / Always first — e.g. keep only Discord.

0.4.3x: New plugin “Status island” (Extensions → Desktop), like the iPhone's Dynamic Island. A black pill at
the top (or bottom) of the screen shows what is happening now: what Jarvis does and answers, a timer with
the time left, the music or video playing (with its cover and time), the volume when you change it, breaks,
dictation, captions and, if you want, notifications. Hover it — a card opens with buttons (pause / next,
+1 min on a timer, “Done” for a break, stop an alarm) and quick actions (microphone, quiet mode, captions,
screenshot, Jarvis). Many settings: island or notch shape, top/bottom, monitor, size, background, colours,
animation. Ctrl+Alt+I opens and pins it. The update installs a small Windows library for music (~300 KB).

0.4.3w: Much more accurate live captions. The precise model now corrects EVERY line (before, many stayed
drafts), reading all phrases finished meanwhile in one pass. Measured on test speech in real time: errors
in Russian 11.4% → 4.5%, Romanian 19.5% → 6.7%, English 2.2% → 1.9%; 3–4 times fewer lost words; the first
words appear ~0.7–1 s sooner. Romanian keeps its diacritics. Film captions no longer lock a wrong language
when a film starts with music.

0.4.3v: New plugin — «Action circle» (Extensions → PC and home control). Press Ctrl+Alt+C: a circle opens at
the cursor with your commands (one click), a search for the selected text, actions for the active window
(minimize, maximize, always on top, close) and media (play/pause, next track, mute). Choose with the mouse,
the arrows and Enter, or the digits 1–9; Esc closes it. In the settings: which commands appear and how many
items the circle has (4–12).

0.4.3u: New plugin — «Text helper» (Extensions → Text and clipboard). Select text in any program and press
Ctrl+Alt+T: the actions 1 Fix · 2 Improve · 3 Shorten · 4 Translate · 5 Reply to the message and a field
for your own request («make it more polite») appear at the cursor. You can edit the result; Ctrl+Enter
puts it in place of the selection. Translation works offline; the rest uses the cloud AI when connected,
otherwise the local model (no internet, ~8–10 s).

0.4.3t: The local AI works again. The engine update (llama-cpp-python 0.3.38) does not start on some
processors («illegal instruction»), although the check said it was fine. Jarvis now really starts the
engine when it checks it; a version that does not run on your PC is remembered and replaced
automatically by the last one that works (0.3.36).

0.4.3s: Three fixes after the recheck of 0.4.3r. When the PC slept or Jarvis was closed for days, Jarvis
says in the chat which scheduled commands were missed (they are not run late — e.g. a PC shutdown planned
for the evening does not happen next morning). The first OCR setup finds a working Tesseract even when
the first one found is damaged. The Downloads cleanup can no longer move a new file with the same name.

0.4.3r: Fixes from the seventh audit (47 points). Among them: «translate …» no longer cuts the start of the
text; a 23:59 reminder is no longer lost at midnight; two commands with the same phrase are reported when
saved; live captions no longer fall behind on a slow PC; portrait phone videos no longer come out turned;
an interrupted update no longer leaves new code with old libraries; the Fish voice stops at once on
«stop». The extension (1.12.0) starts captions with the audio the page has already loaded.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3q: The extension (1.11.1) no longer reports «Failed to execute 'postMessage' … origin ('null')» on
sites with sandboxed frames (e.g. chatgpt.com).
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions, then
«Clear all» on the old errors.

0.4.3p: Fixes from the sixth audit (14 points). Update.bat now reinstalls program files that are missing
or damaged, even when the version is current. «Remind me at 6 pm to check the 19:45 departure» rings
at 18:00; «2 ore și jumătate» lasts 2.5 hours. The extension (1.11.0) also captures fragmented AAC
audio, no longer resumes the film on the answer for the old place after a seek, and resumes the
video after a source change.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3o: New tests for the 7 modules that had none. They found two mistakes, now fixed: the converter's
circle crashed on the arrow keys when it had no items, and a selected screen region came out one
pixel larger.

0.4.3n: The notification reader now says once why it is silent, e.g. «I'm not reading notifications while
Discord uses the microphone (a call)» — with «Silent during calls» on, a Discord voice channel kept
every notification only for «what came in», without a word.

0.4.3m: Captions are no longer doubled (one sentence recognised twice shows once). After a jump
in the film (or when YouTube moves to another minute) the video waits a little — usually 3–4 s,
at most 8 s — until the first phrase there is ready. The extension (1.10.0) touches sites other
than YouTube only while captions are on.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3l: YouTube captions are lighter and faster. The extension (1.9.0) sends Jarvis only the new sound
(about 6 times less traffic), never pauses ads or short videos, and the film starts after a few
seconds instead of half a minute. New setting «Wait for captions»: only at the start (default),
never, or also during the film.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3k — Extension 1.8.0 prepares translations ahead when starting or resuming a video. It can wait up to one minute at the start and up to 15 seconds when captions run low. Press Play again to skip a wait.

0.4.3j: In the active tab Jarvis can wait up to 7 seconds at the start to prepare the first spoken line.
Press Play again to skip the wait. Later phrases are translated as soon as they are recognized.
Reload Jarvis extension 1.7.0 on the extensions page and refresh the video tab.

0.4.3i: Jarvis can prepare up to a minute of captions from audio YouTube has already buffered.
Precise mode uses the stronger speech model when there is enough time ahead. YouTube still controls
buffering. Reload Jarvis extension 1.6.0 and refresh the video tab.

0.4.3h: Jarvis prepares and translates audio already buffered by YouTube in the browser.
Prepared text appears on the playback clock. Live captions fill in when buffered audio is unavailable.
Reload Jarvis extension 1.5.0 on the extensions page and refresh the YouTube tab.

0.4.3g: Film captions recognize extensionless media URLs, including after Back, and close interrupted
connections. Reminders understand “a.m.”, “p.m.” and durations such as “two and a half hours”.
For YouTube, Jarvis transcribes the browser's playback audio live, including embedded players.
After updating, reload Jarvis extension 1.4.0 at chrome://extensions or edge://extensions.

0.4.3f: When Fish Audio rejects the key (wrong/expired), the account is out of credit or the service does
not answer, Jarvis is no longer silent («Voice unavailable»): it reads with the local voice and says
why once in the chat. For the Fish voice again, put a new key in Settings → Speech synthesis.

0.4.3e: Fixes from the fifth audit (18 points). Jarvis now downloads the film sound itself, with full
HTTPS certificate checks for every piece of the film. Captions keep working after «Back» in the
browser, for films with shifted timestamps and after a page reload. The extension (1.3.0) records
nothing while captions are off. Reminders with «tomorrow forecast» / «seara» / «un sfert de oră» are
read correctly; «minus 5 minutes» is refused. «Prepare ahead» is now 3 minutes by default, and at
most one minute while paused.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3d: Scroll bars no longer have a dark stripe behind them, and the section icons in the
extension settings no longer have a square background.

0.4.3c: Fixes from the fourth audit (19 points). The Chrome extension (1.2.0) sends nothing to
Jarvis while captions are off, prefers the tab you are looking at and starts correctly on a new
episode in the same player. The film sound goes through a local filter that allows no connection
to this PC or the home network. New setting «Prepare ahead» (10/3/1 min). The reminder
«at 08:00 tomorrow to call Ana» gets the right label. When the program chosen for captions starts
later, the capture switches to it by itself.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3b: Fixes from the third audit (29 points). The Chrome extension now has a secret pairing key
with Jarvis (other extensions or programs cannot talk to it), follows one player, stops when the tab
closes and handles pause and buffering. Reminders «at 08:00 … 5 minutes» and «PM» in the text are
read correctly; pasting no longer pastes something copied in between.
IMPORTANT: after the update, click «Reload» on the Jarvis extension in chrome://extensions.

0.4.3a: Captions no longer stop on «COMError … Catastrophic failure» (a momentary Windows audio
error, e.g. when Chrome restarts its audio part). The capture restarts by itself, finds the
program again after a restart, and falls back to all PC sound if it cannot. Details go to
logs\captions_error.log.

0.4.3: When captions start, Jarvis asks whether to install the Chrome extension (Yes / Later /
Don't ask again). «Yes» opens a guide: Chrome opens, the chrome://extensions address and the
folder path are copied for you, and the window turns green as soon as the extension works.
Jarvis remembers that the extension is installed.

0.4.2z: Captions in advance for films in the browser. With the Jarvis extension for Chrome/Edge,
the part of the film already loaded is recognised and translated BEFORE it plays, and every line
word appears exactly when it is spoken in the film (also after seeking). Install once: Extensions → Live captions → Chrome
extension → Install…, then in Chrome turn on «Developer mode», click «Load unpacked» and choose
the browser_extension folder. Does not work with protected video (Netflix, Disney+ etc.);
there the normal live captions stay.

0.4.2y: Live captions have a new «Hybrid» mode (the default): the text and its translation
appear ~1-2 seconds after the words, while the person is still talking, then a precise model
corrects the line. Before, the translation came only at the end of a phrase (up to ~6 s).
Quiet speech (a video with low volume) is no longer lost. Settings → Recognition model now
also offers Whisper Large-v3.

0.4.2x: The documentation on GitHub is cleaned up: old, outdated guides were removed and
README.md and PROJECT_HANDOFF.md were rewritten for the current version. The program itself is unchanged.

0.4.2w: Fixes from the second audit (50 points). Pasting from the clipboard history can no
longer land in another window; long spoken answers are read from the start;
«remind me in -5 minutes» is refused and the reminder text is no longer lost;
GIFs keep their real length; the window no longer freezes on the clipboard, notifications,
downloads cleanup or administrator mode. Updates are safer: removed files and libraries
come back when something fails, and Jarvis does not start during an update.
Each Jarvis copy now has its own administrator task and its own autostart.

0.4.2v: Internal code simplified (the microphone loop and the agent loop are split into
small parts), no change in behaviour.

0.4.2u: install_windows.bat works again («The property 'Count' cannot be found»).
Updates are digitally signed, finish by themselves after an interruption, and libraries
change only when the project's requirements change.

0.4.2t: The update no longer fails with «Access is denied … Onest.ttf»: the update window
kept the app's font open. It now uses a temporary copy.

0.4.2s: Update.bat of 0.4.2r did not start the verified download («The system cannot find
the path specified»). If you have it, run once in the Jarvis folder:
.venv\Scripts\python.exe Update.py

0.4.2r: Fixed the findings of the 19 November audit: the clipboard no longer causes native
errors, dictation never types into another window, video conversion keeps frame times,
alarms are not lost, reminders keep their message, translation keeps punctuation and no
longer freezes the window, Telegram does not hang, one Jarvis per folder, the update
closes Jarvis safely, checks the updater against GitHub's hash, restores libraries on
failure and tells the truth about the restore.

0.4.2q: The Discord microphone works without the cloud in Russian Discord too: the button is
«Заглушить», the headphones «Откл. звук»; Jarvis reads and presses them directly.

0.4.2p: Discord buttons (microphone, headphones) are searched more patiently; when they
are not found, Jarvis writes what it sees to logs\discord_buttons.txt (local only).

0.4.2o: Commands look like Luxify: real program icons (Chrome, Telegram, Word,
Discord, Steam) and a separate «Manage Discord» group — 35 commands Jarvis runs by
itself, without the cloud: mute/unmute the microphone and headphones, answer or
decline a call, channels, servers, search, mentions and more. The Discord
microphone and headphones are now read and pressed directly (Windows accessibility),
without screenshots; a cloud screenshot is only the fallback.
.gitattributes, .gitignore and manifest.example.json stay on GitHub only.

0.4.2n: Update.bat works again (in 0.4.2l the Windows console cut its commands).
If Update.bat prints «'ho' is not recognized», run once in the Jarvis folder:
.venv\Scripts\python.exe Update.py

0.4.2m: The refresh button next to «What to listen to» (captions) has no black square.

0.4.2l: Update.bat and install_windows.bat show a Jarvis-style window: what is done
now, time left, internet speed, amount downloaded. A running Jarvis is closed first.

0.4.2k: Update.bat installs the offline translator. In the chat and by voice:
«translate to Romanian: …», «переведи на английский: …», «how do you say … in
Russian» — translated in ~0.4 s without internet.

0.4.2j: All translation is offline, on this PC (captions, read aloud,
notifications, clipboard «Translate»). Also understands Ukrainian, German, French,
Spanish, Italian, Portuguese and Polish.

0.4.2i: Offline NLLB translator (~640 MB in models\): ~0.5 s per phrase.

0.4.2h: Live captions detect the language (English, Romanian, Russian), do not
invent text, and show only the translation when translation is on.

0.4.2f: Settings → System: «Run Jarvis as administrator» — to read text from and
press keys in programs started as administrator.

0.4.2: The visual avatar listens and speaks differently; new Jarvis logo.


INSTALL
1. Download the archive from GitHub and extract it to any folder.
2. Run install_windows.bat — a setup window opens (Python, libraries, OCR, local
   AI, offline translator). Nothing to click.
3. Run run_windows.bat.

UPDATE
Run Update.bat in the Jarvis folder. An open Jarvis is closed by itself. The window
shows the steps, time and speed; at the end — «Launch Jarvis».
Settings, keys, models and the .venv folder are kept. Rollback copies are temporary.

WHERE THINGS ARE
config.json — settings; .luxai_data — your commands, history, OCR; .luxai_secrets —
keys (encrypted by Windows); models — models (never removed by an update).

Full version history: CHANGELOG.md on GitHub
https://github.com/negevshopmd-svg/LuxAI_local
Do not publish keys or personal data.
