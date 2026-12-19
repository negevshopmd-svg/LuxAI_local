"""Clipboard history, disk snapshots, pinning, paste and clipboard AI."""
from __future__ import annotations

import os
import re
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from luxai.extensions_catalog import parse_snippets
from luxai.runtime_common import _tr3
from luxai.runtime_desktop import (
    _foreground_window, _mute_clipboard_history, _send_paste, _set_foreground,
)
from luxai.runtime_helpers import expand_snippet, looks_secret
from luxai.runtime_widgets import PickerPopup


def _merge_saved_history(snapshot, path, keep: int, wanted):
    """Read the history saved on disk while the start-up load has not reached the UI yet (audit 8 #19).

    ``wanted`` says which saved items still belong to the history: "all", "pinned" (the history was cleared
    during the load — pinned items survive a clear) or None (only check the file can be read). Saved items the
    snapshot does not have are added behind it. Raises ``DamagedHistory`` for a file that exists but cannot be
    read (the caller copies it aside first) and OSError for one that cannot be opened (it is not replaced)."""
    from luxai.clipboard_store import ClipboardHistory
    saved = ClipboardHistory()
    saved.load_checked(path)
    if getattr(saved, "dropped", 0):
        raise SkippedRows(saved)
    _add_saved_items(snapshot, saved, keep, wanted)


class SkippedRows(Exception):
    """The saved history was read, but some of its rows could not be: the file is copied aside first."""

    def __init__(self, saved):
        super().__init__(f"{saved.dropped} saved clipboard rows could not be read")
        self.saved = saved


def _add_saved_items(snapshot, saved, keep: int, wanted):
    if wanted is None:
        return
    known = {item.get("key"): item for item in snapshot.items}
    for item in saved.items:
        if wanted == "pinned" and not item.get("pinned"):
            continue
        current = known.get(item.get("key"))
        if current is not None:
            if item.get("pinned"):
                current["pinned"] = True
            continue
        snapshot.items.append(item)
    snapshot.trim(keep)


def _damaged_still_there(path) -> bool:
    """After ``keep_damaged_copy`` returned None: is there still an unreadable file that must not be replaced?"""
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return True


class ClipboardMixin:
    def _clipboard_init(self):
        from luxai.clipboard_store import ClipboardHistory
        self.clip_history = ClipboardHistory()
        self._clip_loaded = False
        self._clip_save_timer = QTimer(self)
        self._clip_save_timer.setSingleShot(True)
        self._clip_save_timer.setInterval(1500)
        self._clip_save_timer.timeout.connect(self._save_clip_history)
        self._clip_read_timer = QTimer(self)
        self._clip_read_timer.setSingleShot(True)
        self._clip_read_timer.setInterval(60)
        self._clip_read_timer.timeout.connect(self._read_clipboard)
        self._clip_image_ready.connect(self._on_clip_image_ready)
        self._clip_native_ready.connect(self._on_clip_native)
        self._clip_history_loaded.connect(self._on_clip_history_loaded)
        self._clip_save_lock = threading.Lock()
        # One worker each instead of a thread per event (audit 2 #14-#17): reads, picture encoding and
        # saves run in order, a waiting job is replaced by a newer one, and close waits for the last save.
        from luxai.background import LatestWorker
        self._clip_reader = LatestWorker("JarvisClipboardRead")
        self._clip_images = LatestWorker("JarvisClipboardImage")
        self._clip_saver = LatestWorker("JarvisClipboardSave")
        self._clip_load_generation = 0
        self._clip_loading = None  # the load generation not merged into memory yet (audit 8 #19)
        self._clip_load_keep = None  # which saved items it may still bring back: "all" / "pinned"
        self._clip_clear_generation = 0  # audit 7 #16: pictures encoded before «clear» are dropped
        self._clip_persist_seen = None  # audit 7 #17: «keep after restart» turned off deletes the file
        self._clip_ai_ready.connect(self._on_clip_ai_ready)
        self._ignore_clipboard_text = None
        self._clipboard_connected = False

    # -- clipboard history --
    @property
    def clipboard_items(self) -> list[dict]:
        """Text items, newest first (older callers and tests)."""
        return [item for item in self.clip_history.items if item["kind"] == "text"]

    def _on_clipboard(self):
        """dataChanged arrives inside a Windows clipboard notification; reading OLE data there failed
        with 0x8001010D / 0x80010108 (logs/fatal_error.log). Read a moment later, on the Qt loop."""
        if getattr(self, "_stopping", False):
            return
        if not self._clip_read_timer.isActive():
            self._clip_read_timer.start()

    def _read_clipboard(self):
        if getattr(self, "_stopping", False) or not self.enabled("clipboard_history"):
            return
        if sys.platform == "win32" and not getattr(self, "_clip_qt_only", False):
            # Audit 2 #14: read on a worker with the Win32 API; a slow clipboard owner can no longer
            # freeze the window. Qt's reader stays as the fallback.
            settings = dict(self.settings("clipboard_history"))
            self._clip_reader.submit(lambda: self._native_clipboard_job(settings))
            return
        try:
            self._read_clipboard_now()
        except Exception as error:  # a clipboard owner that fails to deliver must not break Jarvis
            self._clip_error(error)

    def _native_clipboard_job(self, settings: dict):
        """Worker thread: read, filter private/excluded copies, decode pictures; the GUI only adds text."""
        from luxai import clipboard_native as native
        from luxai import clipboard_store as store
        if store.suppressed() or getattr(self, "_stopping", False):
            return
        generation = self._clip_clear_generation
        try:
            snapshot = native.read_clipboard()
        except Exception as error:
            self._clip_error(error)
            self._worker_result("_clip_native_ready", {"fallback": True})
            return
        if snapshot is None or store.marked_private(snapshot["formats"]):
            return
        app = store.clipboard_owner_app()
        if store.excluded_app(app, store.parse_names(settings.get("exclude_apps", ""))):
            return
        if not snapshot["text"]:
            if snapshot["image"] and settings.get("images", True):
                if not snapshot["dib"]:
                    self._worker_result("_clip_native_ready", {"fallback": True})  # too big or unusual: Qt decides
                    return
                image = QImage()
                if not image.loadFromData(native.dib_to_bmp(snapshot["dib"]), "BMP") or image.isNull():
                    self._worker_result("_clip_native_ready", {"fallback": True})
                    return
                self._encode_clip_image(image, app, generation)
            return
        self._worker_result("_clip_native_ready", {"text": snapshot["text"], "html": snapshot["html"], "app": app})

    def _on_clip_native(self, payload):
        if getattr(self, "_stopping", False) or not self.enabled("clipboard_history"):
            return
        if payload.get("fallback"):
            try:
                self._read_clipboard_now()
            except Exception as error:
                self._clip_error(error)
            return
        value = payload.get("text", "")
        if not value or not value.strip():
            return
        if value == self._ignore_clipboard_text:
            self._ignore_clipboard_text = None
            return
        self.remember_clipboard(value, html=payload.get("html", ""), app=payload.get("app", ""))

    def _clip_error(self, error):
        try:
            folder = Path(__file__).resolve().parents[1] / "logs"
            folder.mkdir(exist_ok=True)
            with (folder / "clipboard_error.log").open("a", encoding="utf-8") as stream:
                stream.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {type(error).__name__}: {str(error)[:200]}\n")
        except OSError:
            pass

    def _read_clipboard_now(self):
        from luxai import clipboard_store as store
        if store.suppressed():
            return
        clipboard = QApplication.clipboard()
        data = clipboard.mimeData()
        if data is None:
            return
        settings = self.settings("clipboard_history")
        formats = {}
        for name in data.formats():
            if any(marker in name.casefold() for marker in ("exclude", "canincludeinclipboardhistory", "viewer ignore")):
                formats[name] = bytes(data.data(name))
        if store.marked_private(formats):
            return
        app = store.clipboard_owner_app()
        if store.excluded_app(app, store.parse_names(settings.get("exclude_apps", ""))):
            return
        if data.hasImage() and not data.hasText():
            if settings.get("images", True):
                self._remember_image(clipboard.image(), app)
            return
        value = data.text() if data.hasText() else ""
        if not value or not value.strip():
            return
        if value == self._ignore_clipboard_text:
            self._ignore_clipboard_text = None
            return
        html = data.html() if data.hasHtml() else ""
        self.remember_clipboard(value, html=html, app=app)

    def remember_clipboard(self, value: str, *, html: str = "", app: str = ""):
        if self.settings("clipboard_history").get("ignore_secrets", True) and looks_secret(value):
            return
        self.clip_history.add_text(value, html=html, app=app)
        self._clip_changed()

    def _remember_image(self, image, app: str = ""):
        """Qt path (fallback/tests): copy the picture, encode it on the single picture worker."""
        if image is None or image.isNull():
            return
        picture = image.copy()  # QImage is safe to use on another thread once copied
        generation = self._clip_clear_generation
        self._clip_images.submit(lambda: self._encode_clip_image(picture, app, generation))

    def _encode_clip_image(self, image, app: str = "", generation: int | None = None):
        """Worker thread. One picture at a time; a picture still waiting is replaced by a newer copy
        (audit 2 #16), so fast copies of big images cannot pile up encoders and memory."""
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice

        def png(picture) -> bytes:
            array = QByteArray()
            buffer = QBuffer(array)
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            picture.save(buffer, "PNG")
            return bytes(array)

        try:
            width, height = image.width(), image.height()
            # A huge screenshot is reduced BEFORE encoding (the store keeps at most MAX_IMAGE_BYTES anyway).
            if width * height > 12_000_000:
                image = image.scaled(4096, 4096, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            thumb = image.scaled(96, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if generation is None:
                generation = self._clip_clear_generation
            self._worker_result("_clip_image_ready", png(image), png(thumb), width, height, app, generation)
        except Exception as error:
            self._clip_error(error)

    def _on_clip_image_ready(self, data: bytes, thumb: bytes, width: int, height: int, app: str,
                             generation: int = -1):
        if getattr(self, "_stopping", False) or not self.enabled("clipboard_history"):
            return
        if generation != -1 and generation != self._clip_clear_generation:
            return  # copied before the history was cleared
        self.clip_history.add_image(data, thumb=thumb, size=(width, height), app=app)
        self._clip_changed()

    def _clip_changed(self):
        self._trim_clipboard()
        self._clip_save_timer.start()
        self.clipboard_changed.emit()

    def _trim_clipboard(self):
        settings = self.settings("clipboard_history")
        try:
            keep = int(settings.get("keep", "100"))
            age = int(settings.get("max_age", "0"))
        except (TypeError, ValueError):
            keep, age = 100, 0
        self.clip_history.trim(keep)
        self.clip_history.prune(age)

    def _save_clip_history(self, *, wait: bool = False):
        """Encrypt and write the history on the single save worker (it can be megabytes).

        Audit 2 #15: saves run in the order they were requested and a save still waiting is replaced
        by the newer snapshot, so an old snapshot is never written after a new one. ``wait`` (on close)
        waits — at most 8 s — for the last accepted save, never for the lock on the UI thread.
        """
        from luxai.clipboard_store import ClipboardHistory, history_file
        path = history_file()
        persist = self.settings("clipboard_history").get("persist", True) and self.enabled("clipboard_history")
        snapshot = ClipboardHistory()
        snapshot.items = [dict(item) for item in self.clip_history.items]
        # audit 8 #19: until the start-up load has been merged INTO MEMORY (on the UI thread), memory holds only
        # this session's copies — the file is read again here first, so a save (or the save on close) never
        # replaces the old history with them alone. ``wanted`` follows a clear made during the load.
        check = self._clip_loading is not None
        wanted = self._clip_saved_wanted()
        try:
            keep = int(self.settings("clipboard_history").get("keep", "100"))
        except (TypeError, ValueError):
            keep = 100

        def work():
            from luxai.clipboard_store import DamagedHistory
            with self._clip_save_lock:
                try:
                    if persist:
                        if check:
                            try:
                                _merge_saved_history(snapshot, path, keep, wanted)
                            except SkippedRows as skipped:  # the readable rows are kept, the file copied first
                                _add_saved_items(snapshot, skipped.saved, keep, wanted)
                                self._clip_damaged = True
                            except (DamagedHistory, MemoryError):
                                self._clip_damaged = True
                        if getattr(self, "_clip_damaged", False):
                            from luxai.atomic_io import keep_damaged_copy
                            self._clip_damaged = keep_damaged_copy(path) is None and _damaged_still_there(path)
                            if self._clip_damaged:
                                raise OSError("the unreadable history could not be copied aside")
                        snapshot.save(path)
                    elif path.exists():
                        for attempt in range(15):  # the history may still be open for loading for a moment
                            try:
                                path.unlink()
                                break
                            except PermissionError:
                                if attempt == 14:
                                    raise
                                time.sleep(0.2)
                except OSError as error:  # reported, and the previous file stays as it was (audit #14)
                    self._clip_error(error)
                except (TypeError, ValueError, AttributeError) as error:
                    # an item that slipped through with odd data: reported, the previous file stays (re-check 3 #19)
                    self._clip_error(error)

        if wait:
            self._finish_clip_saves_at_exit(work)
            return
        self._clip_saver.submit(work)

    CLIP_EXIT_BUDGET = 8.0  # seconds, for ALL saves still to do at exit together (audit 5 #14)

    def _finish_clip_saves_at_exit(self, work):
        """On close the window goes at once (nothing waits on the Qt thread, audit 4 #15). A NON-daemon guard
        thread keeps the process alive after the event loop for at most ``CLIP_EXIT_BUDGET`` seconds in total:
        first the save already running, then the last snapshot ``work`` on a daemon thread with the time that is
        left. When the budget ends the process exits anyway; the file is replaced atomically, so a cut save
        leaves the previous history whole, and the miss is written to the log."""
        import time as _time
        deadline = _time.monotonic() + self.CLIP_EXIT_BUDGET

        def finish():
            if not self._clip_saver.wait(max(0.0, deadline - _time.monotonic())):
                self._clip_error(RuntimeError("clipboard history save still running at exit (previous file kept)"))
                return
            if work is None:
                return
            last = threading.Thread(target=work, name="JarvisClipboardLastSnapshot", daemon=True)
            last.start()
            last.join(max(0.0, deadline - _time.monotonic()))
            if last.is_alive():
                self._clip_error(RuntimeError("last clipboard snapshot not written within the exit budget "
                                              "(previous file kept)"))

        threading.Thread(target=finish, name="JarvisClipboardFinalSave", daemon=False).start()

    def _load_clip_history_async(self):
        """Read, decrypt and decode the saved history on a worker (audit 2 #17)."""
        from luxai.clipboard_store import ClipboardHistory, history_file
        from luxai.clipboard_store import DamagedHistory
        self._clip_load_generation += 1
        generation = self._clip_load_generation
        self._clip_loading = generation
        self._clip_load_keep = "all"
        path = history_file()

        def work():
            loaded = ClipboardHistory()
            try:
                loaded.load_checked(path)
                if loaded.dropped:  # some rows were not valid: the file is copied aside before the next save
                    self._clip_damaged = True
                    self._clip_error(ValueError(f"{loaded.dropped} saved clipboard rows could not be read"))
            except (OSError, ValueError, MemoryError) as error:
                if isinstance(error, (DamagedHistory, MemoryError)):
                    self._clip_damaged = True  # copied aside by the next save, before it replaces the file
                    loaded = None
                else:
                    loaded = False  # could not be OPENED (locked): every save keeps reading it first
                self._clip_error(error)
            # Always handed to the UI thread: «loading» ends only once the result is IN MEMORY (audit 8 re-check
            # #19b — it used to end here, and a save in between wrote this session's copies alone).
            self._worker_result("_clip_history_loaded", loaded, generation)

        threading.Thread(target=work, daemon=True, name="JarvisClipboardLoad").start()

    def _clip_saved_wanted(self):
        """Which saved items still belong to the history while the start-up load is not merged yet: "all",
        "pinned" (cleared meanwhile) or None (cleared completely, «keep after restart» turned off, no load)."""
        if self._clip_loading is None or self._clip_loading != self._clip_load_generation:
            return None
        return getattr(self, "_clip_load_keep", "all")

    def _on_clip_history_loaded(self, loaded, generation: int):
        if loaded is False:
            return  # the file could not be opened: «loading» stays, so each save merges the file before writing
        wanted = None
        if generation == self._clip_load_generation:  # not made stale by «clear all» / «keep after restart» off
            wanted = getattr(self, "_clip_load_keep", None) or "all"
        if self._clip_loading == generation:
            self._clip_loading = None
        if loaded is None or wanted is None or getattr(self, "_stopping", False):
            return  # a stale load; on close the last save has already merged the file itself
        # Copies made while the file was loading stay on top; saved items follow (same content once).
        known = {item.get("key"): item for item in self.clip_history.items}
        for item in loaded.items:
            if wanted == "pinned" and not item.get("pinned"):
                continue  # cleared during the load (audit 3 #4); pinned items survive a clear
            current = known.get(item.get("key"))
            if current is not None:
                if item.get("pinned"):
                    current["pinned"] = True  # audit 7 #15: a pinned saved item stays pinned
                continue
            item["id"] = self.clip_history._new_id()
            self.clip_history.items.append(item)
        self._trim_clipboard()
        self.clipboard_changed.emit()

    def clear_clipboard(self):
        if getattr(self, "_clip_load_keep", None) == "all":
            self._clip_load_keep = "pinned"  # a history still loading brings back only its pinned items
        self._clip_clear_generation += 1
        self.clip_history.clear()
        self._clip_changed()

    def clear_clipboard_all(self):
        self._clip_load_generation += 1
        self._clip_clear_generation += 1
        self.clip_history.clear_all()
        self._clip_changed()

    def clipboard_counts(self) -> tuple[int, int]:
        items = self.clip_history.items
        return len(items), sum(1 for item in items if item.get("pinned"))

    def _popup_texts(self):
        return {
            "search": _tr3("Поиск…", "Search…", "Caută…", self.language),
            "empty_clip": _tr3("История пуста. Скопируйте что-нибудь (Ctrl+C).", "History is empty. Copy something (Ctrl+C).",
                               "Istoricul e gol. Copiază ceva (Ctrl+C).", self.language),
            "empty_snip": _tr3("Нет фрагментов. Добавьте их в настройках «Быстрых вставок».",
                               "No snippets. Add them in the Quick inserts settings.",
                               "Nu există fragmente. Adaugă-le în setările Inserții rapide.", self.language),
            "pin": _tr3("Закрепить / открепить", "Pin / unpin", "Fixează / anulează", self.language),
            "clip": _tr3("История буфера обмена", "Clipboard history", "Istoric clipboard", self.language),
            "snip": _tr3("Быстрые вставки", "Quick inserts", "Inserții rapide", self.language),
        }

    def open_clipboard_history(self):
        from luxai.ui_clipboard import ClipboardPopup
        self._trim_clipboard()
        target = _foreground_window()
        popup = ClipboardPopup(self.clip_history.ordered(), self.language)
        popup.picked.connect(lambda item_id, plain: self._paste_clip(item_id, plain, target))
        popup.pin_toggled.connect(self._toggle_pin)
        popup.removed.connect(self._remove_clip)
        popup.ai_requested.connect(self._clip_ai)
        self.clipboard_changed.connect(popup.refresh_from_runtime)
        popup.runtime_items = lambda: self.clip_history.ordered()
        popup.show_at_cursor()
        self._popup = popup
        return popup

    def _toggle_pin(self, value):
        """``value`` is an item id (popup) or a text (older callers)."""
        if isinstance(value, str):
            item = next((entry for entry in self.clip_history.items if entry.get("text") == value), None)
            if item is None:
                return
            value = item["id"]
        self.clip_history.toggle_pin(value)
        self._clip_changed()

    def _remove_clip(self, item_id: int):
        self.clip_history.remove(item_id)
        self._clip_changed()

    def _clip_mime(self, item: dict, plain: bool):
        from PySide6.QtCore import QMimeData
        data = QMimeData()
        if item["kind"] == "image":
            data.setImageData(QImage.fromData(item["png"]))
        else:
            data.setText(item["text"])
            if not plain and item.get("html"):
                data.setHtml(item["html"])
        return data

    def _paste_clip(self, item_id: int, plain: bool, target_hwnd: int):
        from luxai import clipboard_store as store
        item = self.clip_history.find(item_id)
        if item is None:
            return
        # The chosen item becomes the newest one; our own clipboard write is muted.
        self.clip_history.items.remove(item)
        self.clip_history.items.insert(0, item)
        self._clip_changed()
        store.suppress(1.5)
        if item["kind"] == "text":
            self._ignore_clipboard_text = item["text"]
        QApplication.clipboard().setMimeData(self._clip_mime(item, plain))
        if not target_hwnd:
            return
        from luxai.selection import clipboard_sequence
        self._paste_into(target_hwnd, sequence=clipboard_sequence())

    def _paste_into(self, target_hwnd: int, after=None, sequence: int | None = None):
        """Bring the target forward and press Ctrl+V only while it is STILL the foreground window.

        Audit 2 #6: the result of the activation was ignored and the window could change during the
        120 ms wait, so private text could land in another program. Now: activation must succeed and
        the foreground is checked again right before Ctrl+V; otherwise nothing is pasted and the
        text simply stays on the clipboard. ``after`` runs only after a real paste.
        """
        def refused():
            self.notice.emit(_tr3(
                "Окно для вставки сменилось — ничего не вставлено. Текст в буфере обмена: Ctrl+V вставит его.",
                "The target window changed — nothing was pasted. The text is on the clipboard: Ctrl+V pastes it.",
                "Fereastra țintă s-a schimbat — nu am lipit nimic. Textul e în clipboard: Ctrl+V îl lipește.",
                self.language))

        def do_paste():
            if not _set_foreground(target_hwnd):
                refused()
                return
            QTimer.singleShot(120, finish)

        def finish():
            if _foreground_window() != int(target_hwnd):
                refused()
                return
            if sequence is not None:
                from luxai.selection import clipboard_sequence
                if clipboard_sequence() != sequence:
                    # Something else was copied during the wait: Ctrl+V would paste THAT (audit 3 #3).
                    self.notice.emit(_tr3("Буфер обмена изменился — ничего не вставлено.",
                                          "The clipboard changed meanwhile — nothing was pasted.",
                                          "Clipboardul s-a schimbat între timp — nu am lipit nimic.", self.language))
                    return
            try:
                _send_paste()
            except Exception as error:
                self.notice.emit(str(error))
                return
            if after is not None:
                after()

        QTimer.singleShot(80, do_paste)

    def paste_previous(self) -> str:
        """«Вставь предыдущее» — the text copied before the current one."""
        value = self.clip_history.previous_text()
        if value is None:
            return _tr3("В истории нет предыдущей записи.", "There is no previous item in the history.",
                        "Nu există un element anterior în istoric.", self.language)
        item = next(entry for entry in self.clip_history.items if entry["kind"] == "text" and entry["text"] == value)
        target = _foreground_window()
        from luxai.screen_interact import _window_pid
        own = bool(target) and _window_pid(target) == os.getpid()
        self._paste_clip(item["id"], False, 0 if own else target)
        if own:
            return _tr3("Скопировал предыдущее в буфер обмена — Ctrl+V вставит его.",
                        "Copied the previous item to the clipboard — Ctrl+V pastes it.",
                        "Am copiat elementul anterior în clipboard — Ctrl+V îl lipește.", self.language)
        return _tr3("Вставил предыдущее.", "Pasted the previous item.", "Am lipit elementul anterior.", self.language)

    def handle_clipboard_request(self, text: str) -> str | None:
        if not self.enabled("clipboard_history"):
            return None
        phrase = " ".join(str(text or "").casefold().replace("ё", "е").split()).strip(" .!?")
        phrase = re.sub(r"^(?:джарвис|жарвис|jarvis)[,\s]+", "", phrase)
        if re.fullmatch(r"(?:вставь|вставить|вставка)\s+(?:предыдущ\w*|прошл\w*|предпоследн\w*)(?:\s+(?:скопированн\w*|текст|запис\w*))?"
                        r"|paste\s+(?:the\s+)?previous(?:\s+(?:one|item|copy))?"
                        r"|lipe[șs]te\s+(?:precedentul|anteriorul|ce\s+am\s+copiat\s+[îi]nainte)", phrase):
            return self.paste_previous()
        return None

    def _clip_ai(self, item_id: int, mode: str):
        item = self.clip_history.find(item_id)
        planner = getattr(self.host, "online_planner", None)
        if item is None or item["kind"] != "text":
            return
        if mode == "translate":
            self._clip_translate(item["text"])
            return
        if planner is None or not planner.enabled():
            self.notice.emit(_tr3("Для этого нужен облачный ИИ — подключите ключ в настройках Jarvis.",
                                  "This needs the cloud AI — add a key in Jarvis settings.",
                                  "E nevoie de AI în cloud — adaugă o cheie în setările Jarvis.", self.language))
            return
        value = item["text"]
        self.notice.emit(_tr3("Нейросеть работает…", "AI is working…", "AI lucrează…", self.language))

        def work():
            result = None
            try:
                result = planner.transform_text(value, mode)
            except Exception:
                result = None
            self._worker_result("_clip_ai_ready", mode, result or "")

        threading.Thread(target=work, daemon=True, name="JarvisClipboardAI").start()

    def _clip_translate(self, value: str):
        """«Перевести» in the clipboard history: the offline translator, no key needed."""
        from luxai import offline_translate
        from luxai.response_language import reply_language
        from luxai.offline_translate import source_language
        from luxai.translation import translate_offline
        target = reply_language(getattr(self.host, "cfg", {}) or {})
        if source_language(value) == target:
            target = "en" if target != "en" else "ru"
        if not offline_translate.installed():
            offline_translate.download_in_background()
            self.notice.emit(_tr3("Переводчик ещё скачивается (≈640 МБ) — попробуйте через пару минут.",
                                  "The translator is still downloading (≈640 MB) — try again in a few minutes.",
                                  "Traducătorul încă se descarcă (≈640 MB) — încearcă peste câteva minute.", self.language))
            return

        def work():
            try:
                result = translate_offline(value, target)
            except Exception:
                result = None
            self._worker_result("_clip_ai_ready", "translate", result or "")

        threading.Thread(target=work, daemon=True, name="JarvisClipboardTranslate").start()

    def _on_clip_ai_ready(self, mode: str, result: str):
        from luxai import clipboard_store as store
        if not result:
            if mode == "translate":
                self.notice.emit(_tr3("Не получилось перевести этот текст.", "Could not translate this text.",
                                      "Textul nu a putut fi tradus.", self.language))
            else:
                self.notice.emit(_tr3("Нейросеть не ответила. Попробуйте ещё раз.", "The AI did not answer. Try again.",
                                      "AI nu a răspuns. Încearcă din nou.", self.language))
            return
        self.clip_history.add_text(result, app="Jarvis AI")
        self._clip_changed()
        store.suppress(1.5)
        self._ignore_clipboard_text = result
        _mute_clipboard_history()
        QApplication.clipboard().setText(result)
        self.notice.emit(_tr3("Готово — результат в буфере обмена и первым в истории. Ctrl+V вставит его.",
                              "Done — the result is on the clipboard and first in the history. Ctrl+V pastes it.",
                              "Gata — rezultatul e în clipboard și primul în istoric. Ctrl+V îl lipește.", self.language))

    def open_snippets(self, paste: bool = True):
        words = self._popup_texts()
        target = _foreground_window()
        snippets = parse_snippets(self.settings("quick_inserts").get("snippets", ""))
        items = [(f"{name} — {' '.join(body.split())[:80]}", body, False) for name, body in snippets]
        popup = PickerPopup(words["snip"], items, placeholder=words["search"], empty=words["empty_snip"])
        popup.picked.connect(lambda body: self._insert_text(expand_snippet(body), target, paste=paste, restore=True))
        popup.show_at_cursor()
        self._popup = popup
        return popup

    def _insert_text(self, value: str, target_hwnd: int, *, paste: bool, restore: bool):
        from luxai.selection import capture_clipboard, clipboard_sequence, restore_clipboard
        clipboard = QApplication.clipboard()
        # Audit 2 #24: keep ALL formats (image, files, formatting), not only the text, and put them
        # back only while the clipboard still holds Jarvis's own write (sequence unchanged).
        previous = None
        if restore and paste and target_hwnd:
            try:
                previous = capture_clipboard(clipboard)
            except Exception:
                previous = None
        self._ignore_clipboard_text = value
        _mute_clipboard_history()
        clipboard.setText(value)
        if not paste or not target_hwnd:
            return
        ours = clipboard_sequence()

        def put_back():
            if previous is None or clipboard_sequence() != ours:
                return  # the user copied something else meanwhile: never overwrite it
            try:
                restore_clipboard(QApplication.clipboard(), previous)
            except Exception:
                pass

        self._paste_into(target_hwnd, after=lambda: QTimer.singleShot(700, put_back), sequence=ours)
