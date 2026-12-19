"""Screenshot capture and scheduled or manual download cleanup."""
from __future__ import annotations

import datetime as _dt
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from luxai.runtime_common import _tr3
from luxai.runtime_desktop import _foreground_rect, capture_raw, screenshots_folder
from luxai.runtime_helpers import downloads_folder, plan_cleanup, run_cleanup, unique_path
from luxai.ui_dialogs import MessageBox as QMessageBox


class FileToolsMixin:
    def _files_init(self):
        self._auto_cleanup_done.connect(self._on_auto_cleanup_done)
        self._screenshot_done.connect(self._on_screenshot_done)
        self._auto_cleanup_running = False
        self._cleanup_timer = QTimer(self)
        self._cleanup_timer.setInterval(60 * 60 * 1000)
        self._cleanup_timer.timeout.connect(self._auto_cleanup)

    # -- screenshots --
    def take_screenshot(self, window: bool = False) -> Path | None:
        settings = self.settings("screenshots")
        to_clipboard, to_file = bool(settings.get("to_clipboard", True)), bool(settings.get("to_file", True))
        if not (to_clipboard or to_file):
            self._notify(_tr3("Снимок не сделан: включите «В буфер обмена» или «Сохранять в папку».",
                              "No screenshot: turn on «To clipboard» or «Save to folder».",
                              "Nicio captură: activează „În clipboard” sau „Salvează în folder”.", self.language))
            return None
        region = _foreground_rect() if window else None
        if window and not region:
            # None means «whole screen» to capture_png: a window shot must never become a full-screen
            # picture (with everything else on it) — audit #37.
            self._notify(_tr3("Не удалось определить активное окно — снимок не сделан.",
                              "Could not find the active window — no screenshot taken.",
                              "Fereastra activă nu a putut fi găsită — nu am făcut captura.", self.language))
            return None
        try:
            pixels, width, height = capture_raw(region)
            # The raw pixels become the picture directly (audit 2 #36): no PNG encode + decode on the
            # UI thread for the clipboard; the file is encoded and written on a worker.
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_RGB32).copy()
        except Exception as error:
            self._notify(_tr3("Не удалось сделать снимок: ", "Screenshot failed: ", "Captura a eșuat: ", self.language) + str(error))
            return None
        copied = False
        if to_clipboard and not image.isNull():
            self._ignore_clipboard_text = None
            QApplication.clipboard().setImage(image)
            copied = True
        if to_file:
            folder = screenshots_folder(settings.get("folder", ""))
            name = _dt.datetime.now().strftime("Screenshot %Y-%m-%d %H-%M-%S.png")

            def work():
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                    saved = unique_path(folder / name)
                    if not image.save(str(saved), "PNG"):
                        saved.unlink(missing_ok=True)
                        raise OSError("PNG")
                    self._worker_result("_screenshot_done", str(saved), copied, "")
                except OSError as error:
                    self._worker_result("_screenshot_done", "", copied, str(error))

            threading.Thread(target=work, daemon=True, name="JarvisScreenshotSave").start()
            return None
        self._on_screenshot_done("", copied, "")
        return None

    def _on_screenshot_done(self, saved: str, copied: bool, error: str):
        if error:
            self._notify(error)
        places = ([saved] if saved else []) + ([_tr3("буфер обмена", "clipboard", "clipboard", self.language)]
                                               if copied else [])
        if not places:
            self._notify(_tr3("Снимок не сохранён.", "The screenshot was not saved.", "Captura nu a fost salvată.",
                              self.language))
            return None
        self._notify(_tr3("Снимок сохранён: ", "Screenshot saved: ", "Captură salvată: ", self.language)
                     + " + ".join(places))

    def open_screenshots_folder(self):
        folder = screenshots_folder(self.settings("screenshots").get("folder", ""))
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(folder))  # noqa: S606 - opens our own output folder

    # -- downloads cleanup --
    def _cleanup_plan(self):
        settings = self.settings("downloads_cleanup")
        configured = settings.get("folder", "")
        folder = Path(os.path.expandvars(os.path.expanduser(configured))) if configured else downloads_folder()
        return folder, plan_cleanup(folder, min_age_days=int(settings.get("min_age", 1)),
                                    installer_trash_days=int(settings.get("old_installers", 0)),
                                    language=self.language)

    def cleanup_dialog(self, parent=None, execute: bool = False):
        folder, steps = self._cleanup_plan()
        title = _tr3("Уборка загрузок", "Downloads cleanup", "Curățenie în Descărcări", self.language)
        if not steps:
            QMessageBox.information(parent, title, _tr3(f"В папке {folder} нечего убирать.",
                                                        f"Nothing to clean in {folder}.",
                                                        f"Nimic de curățat în {folder}.", self.language))
            return (0, 0, [])
        lines = []
        for step in steps[:25]:
            where = _tr3("→ Корзина", "→ Recycle Bin", "→ Coș", self.language) if step.target is None \
                else f"→ {step.target.parent.name}"
            lines.append(f"{step.source.name}  {where}")
        if len(steps) > 25:
            lines.append(f"… +{len(steps) - 25}")
        summary = "\n".join(lines)
        if not execute:
            QMessageBox.information(parent, title, summary)
            return (0, 0, [])
        trashed = sum(1 for step in steps if step.target is None)
        question = _tr3(f"Переместить {len(steps) - trashed} файл(ов) по папкам" + (f" и {trashed} — в Корзину" if trashed else "") + "?",
                        f"Move {len(steps) - trashed} file(s) into folders" + (f" and {trashed} to the Recycle Bin" if trashed else "") + "?",
                        f"Mut {len(steps) - trashed} fișier(e) în dosare" + (f" și {trashed} în Coș" if trashed else "") + "?",
                        self.language)
        if QMessageBox.question(parent, title, question + "\n\n" + summary) != QMessageBox.StandardButton.Yes:
            return (0, 0, [])
        result = run_cleanup(steps)
        self._report_cleanup(result, parent)
        return result

    def _report_cleanup(self, result, parent=None):
        moved, trashed, errors = result
        message = _tr3(f"Разложено: {moved}, в Корзину: {trashed}.", f"Sorted: {moved}, to Recycle Bin: {trashed}.",
                       f"Sortate: {moved}, în Coș: {trashed}.", self.language)
        if errors:
            message += "\n" + "\n".join(errors[:5])
        if parent is not None:
            QMessageBox.information(parent, _tr3("Уборка загрузок", "Downloads cleanup", "Curățenie în Descărcări", self.language), message)
        else:
            self._notify(message)

    def _auto_cleanup(self):
        """Scan and move on a worker (audit 2 #19): a big folder, a slow disk or the Recycle Bin can no
        longer freeze the window. The day is marked done only AFTER a run without errors; with errors
        it is tried again at the next hourly check."""
        if not (self.enabled("downloads_cleanup") and self.settings("downloads_cleanup").get("auto")):
            return
        if self._auto_cleanup_running:
            return
        cfg = getattr(self.host, "cfg", None)
        today = _dt.date.today().isoformat()
        meta = cfg.get("extensions_meta", {}) if isinstance(cfg, dict) else {}
        if isinstance(meta, dict) and meta.get("downloads_last_run") == today:
            return
        self._auto_cleanup_running = True

        def work():
            try:
                _folder, steps = self._cleanup_plan()
                result = run_cleanup(steps) if steps else (0, 0, [])
            except Exception as error:
                result = (0, 0, [f"{type(error).__name__}: {error}"])
            self._worker_result("_auto_cleanup_done", result, today)

        threading.Thread(target=work, daemon=True, name="JarvisDownloadsCleanup").start()

    def _on_auto_cleanup_done(self, result, day: str):
        self._auto_cleanup_running = False
        if getattr(self, "_stopping", False):
            return
        moved, trashed, errors = result
        if not errors:
            cfg = getattr(self.host, "cfg", None)
            if isinstance(cfg, dict):
                cfg.setdefault("extensions_meta", {})["downloads_last_run"] = day
                if hasattr(self.host, "save_extensions_meta"):
                    self.host.save_extensions_meta()
        if moved or trashed or (errors and getattr(self, "_cleanup_error_day", "") != day):
            if errors:
                self._cleanup_error_day = day  # the same failure is reported once a day, not every hour
            self._report_cleanup((moved, trashed, errors))
