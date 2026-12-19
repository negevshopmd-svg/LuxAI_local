"""Foreground tracking, selection, screen inspection and direct desktop input."""

import sys
import threading

from PySide6.QtCore import QTimer, Qt

from luxai.desktop_actions import _type_unicode_windows
from luxai.screen import capture_screen, read_screen_text
from luxai.screen_interact import (
    _foreground_hwnd, _valid_external_window, click_inspected_button, inspect_screen_buttons,
)
from luxai.selection import copy_selected_text, extractive_fallback, finish_selected_copy
from luxai.ui_dialogs import MessageBox as QMessageBox
from luxai.ui_i18n import tr
from luxai.ui_screen_assist import ScreenAssistDialog
from luxai.voice_desktop import dictation_text, is_dictation_stop
from luxai.win32 import get_user32


class DesktopMixin:
    def _desktop_init(self):
        self.screen_inspection_ready.connect(self._on_screen_inspection_ready)
        self.selected_summary_ready.connect(self._on_selected_summary_ready)
        self.ocr_text_ready.connect(self._on_ocr_text_ready)
        self._screen_snapshot = None
        self._pending_screen_click = None
        self._screen_dialog = None
        self._last_external_hwnd = 0

    def _type_voice_chunk(self, spoken):
        if is_dictation_stop(spoken):
            self.dictation_active = False
            answer = "Диктовка остановлена. Ничего больше не печатаю."
            self.append_message("Jarvis", answer, "#a5b9dc")
            self.mic_status.setText(answer)
            return
        from PySide6.QtWidgets import QApplication
        if self.isActiveWindow() or QApplication.activeWindow() is self:
            self.mic_status.setText(
                tr("Откройте и активируйте окно редактора. "
                "В окне Jarvis диктовка не печатает.")
            )
            return
        part = dictation_text(spoken)
        if not part:
            return
        try:
            # Windows Unicode SendInput inserts the transcribed content as text,
            # without clipboard copies or LLM-generated arbitrary hotkeys.
            _type_unicode_windows(part[:350])
            self.mic_status.setText(tr("Диктовка: текст отправлен в активное окно"))
        except (OSError, ValueError) as error:
            self.mic_status.setText(tr("Диктовка: текст не введён: {0}").format(error))
            self.append_message("Jarvis", tr("Не удалось ввести текст: {0}").format(error), "#a5b9dc")

    def _start_selection_request(self, spoken, mode):
        """Copy a deliberate browser/editor selection, preserving clipboard.

        The clipboard and GUI focus are touched only on the Qt main thread.
        Selected text is sent to the configured cloud AI only when the user
        has explicitly requested a summary and cloud AI is enabled.
        """
        if sys.platform != "win32":
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(
                spoken, tr("Чтение выделенного текста доступно только в Windows.")
            )
            return
        from ctypes import wintypes
        target = _foreground_hwnd()
        try:
            _valid_external_window(target)
        except (OSError, ValueError):
            target = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(target)
        except (OSError, ValueError):
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(
                spoken,
                tr("Не вижу внешнее окно с выделением. "
                "Выделите текст в браузере или редакторе, переключитесь "
                "в него и повторите команду."),
            )
            return
        self._last_external_hwnd = target
        try:
            get_user32().SetForegroundWindow(wintypes.HWND(target))
        except (AttributeError, OSError):
            pass
        self.mic_status.setText(tr("Читаю выделенный текст из активного окна…"))
        QTimer.singleShot(
            150,
            lambda: self._copy_selection_start(spoken, mode, target),
        )

    def _copy_selection_start(self, spoken, mode, hwnd):
        if self._closed or not self._processing or spoken != self._active_text:
            return
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        try:
            _, before, saved = copy_selected_text(clipboard, hwnd)
        except Exception as exc:
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(spoken, str(exc))
            return
        QTimer.singleShot(
            300,
            lambda: self._copy_selection_finish(
                spoken, mode, hwnd, before, saved,
            ),
        )

    def _copy_selection_finish(self, spoken, mode, hwnd, before, saved):
        if self._closed or not self._processing or spoken != self._active_text:
            return
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        try:
            selected = finish_selected_copy(
                clipboard, hwnd, before, saved,
            )
        except Exception as exc:
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(spoken, str(exc))
            return
        if mode == "read":
            answer = "Выделено: " + selected[:1500]
            if len(selected) > 1500:
                answer += "… (показано только начало)"
            self._current_route = "Windows: выделенный текст"
            self._resolved_command(spoken, answer)
            return
        self.mic_status.setText(tr("Составляю краткий пересказ выделения…"))
        threading.Thread(
            target=self._selected_summary_worker,
            args=(spoken, selected),
            daemon=True, name="JarvisSelectedTextSummary",
        ).start()

    def _selected_summary_worker(self, spoken, selected):
        """Cloud first when connected, then offline GGUF, then extractive."""
        answer = None
        route = "выделение: исходный текст"
        try:
            if self.online_planner.enabled():
                answer = self.online_planner.summarize_selection(selected)
                if answer:
                    route = "выделение → облачный AI"
            if not answer and self.cfg.get("local_llm_fallback_enabled", True):
                answer = self.agent.summarize_selection(selected)
                if answer:
                    route = "выделение → локальный GGUF"
        except Exception:
            # Neither the selected text nor credentials enter error messages.
            answer = None
        if not answer:
            answer = extractive_fallback(selected)
        if not self._closed:
            try:
                self.selected_summary_ready.emit(spoken, route, answer)
            except RuntimeError:
                pass

    def _on_selected_summary_ready(self, spoken, route, answer):
        if self._closed or not self._processing or spoken != self._active_text:
            return
        self._current_route = route
        self._resolved_command(spoken, answer)

    def _install_foreground_hook(self) -> bool:
        """EVENT_SYSTEM_FOREGROUND, delivered on this (Qt) thread's message loop; False when unavailable."""
        self._foreground_hook = None
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            from ctypes import wintypes
            procedure = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG,
                                           wintypes.LONG, wintypes.DWORD, wintypes.DWORD)

            def changed(_hook, _event, _hwnd, _object, _child, _thread, _time):
                try:
                    self._remember_external_window()
                except Exception:
                    pass

            self._foreground_callback = procedure(changed)  # kept alive as long as the hook
            user32 = ctypes.WinDLL("user32")
            user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, procedure,
                                               wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
            user32.SetWinEventHook.restype = wintypes.HANDLE
            # 3 = EVENT_SYSTEM_FOREGROUND; 0 = WINEVENT_OUTOFCONTEXT, 2 = WINEVENT_SKIPOWNPROCESS
            hook = user32.SetWinEventHook(3, 3, None, self._foreground_callback, 0, 0, 0x0002)
        except (AttributeError, OSError, TypeError):
            return False
        self._foreground_hook = hook or None
        return bool(hook)

    def _remove_foreground_hook(self):
        hook = getattr(self, "_foreground_hook", None)
        if hook and sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.WinDLL("user32")
                user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
                user32.UnhookWinEvent(hook)
            except (AttributeError, OSError):
                pass
        self._foreground_hook = None

    def _remember_external_window(self):
        if sys.platform != "win32" or self._closed:
            return
        try:
            hwnd = _foreground_hwnd()
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            return
        self._last_external_hwnd = hwnd

    def request_screen_inspection(self, checked=False):
        """Home panel button: inspect the most recently focused other app."""
        self._start_screen_inspection("__GUI_SCREEN__")

    def _start_screen_inspection(self, original_text):
        if sys.platform != "win32":
            if original_text != "__GUI_SCREEN__":
                self._current_route = "Windows UI Automation"
                self._resolved_command(original_text, tr("Просмотр кнопок доступен только в Windows."))
            else:
                self.mic_status.setText(tr("Просмотр кнопок доступен только в Windows."))
            return
        hwnd = _foreground_hwnd()
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            hwnd = getattr(self, "_last_external_hwnd", 0)
        try:
            _valid_external_window(hwnd)
        except (OSError, ValueError):
            message = (
                "Не нашёл другое активное окно. Откройте нужную программу, "
                "переключитесь в неё и скажите «Жарвис, покажи кнопки на экране»."
            )
            if original_text == "__GUI_SCREEN__":
                self.mic_status.setText(message)
            else:
                self._current_route = "Windows UI Automation"
                self._resolved_command(original_text, message)
            return

        self._last_external_hwnd = hwnd
        self.mic_status.setText(tr("Сканирую видимые кнопки Windows UI Automation…"))
        try:
            from ctypes import wintypes
            get_user32().SetForegroundWindow(wintypes.HWND(hwnd))
        except (AttributeError, OSError):
            pass

        def begin():
            if self._closed:
                return
            threading.Thread(
                target=self._screen_inspection_worker,
                args=(original_text, hwnd),
                daemon=True,
                name="JarvisScreenInspector",
            ).start()
        QTimer.singleShot(240, begin)

    def _screen_inspection_worker(self, text, hwnd):
        try:
            inspected = inspect_screen_buttons(hwnd)
            error = ""
        except Exception as exc:
            inspected = None
            error = f"{type(exc).__name__}: {str(exc)[:230]}"
        if not self._closed:
            try:
                self.screen_inspection_ready.emit(text, inspected, error)
            except RuntimeError:
                pass

    def _on_screen_inspection_ready(self, text, snapshot, error):
        if self._closed:
            return
        gui_request = text == "__GUI_SCREEN__"
        if not gui_request and (
            not self._processing or text != self._active_text
        ):
            return
        if error or snapshot is None:
            self._pending_screen_click = None
            answer = (
                "Не удалось проверить кнопки: " + (error or "нет доступного окна")
            )
            if gui_request:
                self.mic_status.setText(answer)
            else:
                self._current_route = "Windows UI Automation"
                self._resolved_command(text, answer)
            return

        self._screen_snapshot = snapshot
        if self._screen_dialog is None:
            panel = ScreenAssistDialog(snapshot, self)
            panel.click_requested.connect(
                lambda kind: self.run_command(
                    "Нажми да" if kind == "yes" else "Нажми нет"
                )
            )
            panel.refresh_requested.connect(self.request_screen_inspection)
            self._screen_dialog = panel
        else:
            self._screen_dialog.set_snapshot(snapshot)
        self._screen_dialog.show()
        self._screen_dialog.raise_()
        self._screen_dialog.activateWindow()
        count = len(snapshot.buttons)
        message = (
            f"Снимок экрана готов: {snapshot.title}. "
            f"Распознано доступных кнопок Да/Нет: {count}. "
            "Скажите «нажми да» или «нажми нет»."
        )
        self.mic_status.setText(message)
        auto_click = getattr(self, "_pending_screen_click", None)
        self._pending_screen_click = None
        if not gui_request and auto_click:
            # A direct «нажми да» triggers inspection automatically; the
            # subsequent modal confirmation still requires an explicit yes.
            self._current_route = "Windows UI Automation"
            self._resolved_command(
                text, self._click_screen_choice(auto_click),
            )
        elif not gui_request:
            self._current_route = "Windows UI Automation"
            self._resolved_command(text, message)

    def _click_screen_choice(self, choice):
        snapshot = getattr(self, "_screen_snapshot", None)
        if snapshot is None:
            return (
                "Сначала скажите «Покажи кнопки на экране», "
                "чтобы выбрать окно и кнопку."
            )
        panel = getattr(self, "_screen_dialog", None)
        if panel is not None:
            panel.hide()
        result = click_inspected_button(
            snapshot, choice, confirm=self.confirm_action,
        )
        if result.startswith("Нажал"):
            self._screen_snapshot = None
            if panel is not None:
                panel.close()
        elif panel is not None:
            panel.show()
        return result

    def _run_direct_input(self, text, steps):
        """Act on explicitly spoken keyboard/mouse input without prompts.

        This only accepts local validated keyboard/mouse operations and a
        currently focused external application. It cannot authorize a cloud
        screenshot, a Discord message, scripts, deletion or shutdown.
        """
        from luxai.action_catalog import validate_step
        from luxai.screen_interact import _valid_external_window, _foreground_hwnd
        allowed = {
            "press_key", "key_sequence", "hotkey", "press_enter",
            "save_document", "type_text", "mouse_click", "mouse_right_click",
            "mouse_double_click", "mouse_middle_click", "mouse_move",
            "mouse_scroll", "wait_seconds",
        }
        try:
            if not 1 <= len(steps) <= 8:
                raise ValueError("Invalid input sequence")
            safe = [validate_step(step) for step in steps]
            if any(step["action"] not in allowed for step in safe):
                raise PermissionError("This action needs its dedicated tool")
            hwnd = _foreground_hwnd()
            _valid_external_window(hwnd)
            if self.isActiveWindow():
                raise RuntimeError("Сначала выберите окно другой программы.")
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            self._current_route = "Windows: локальные клавиши и мышь"
            self._resolved_command(text, tr("Не удалось отправить ввод:") + " " + str(exc)[:145])
            return
        self._current_route = "Windows: локальные клавиши и мышь"
        if len(safe) > 1:
            self._run_saved_steps(text, safe)
            return
        self.agent.last_execution_success = False
        # These actions have no mandatory approval in the execution allowlist.
        # Never use a universal 'approve anything' callback.
        result = self.agent.execute_plan(
            text, safe[0], confirm_callback=lambda _: False,
        ) or "Не удалось выполнить ввод."
        self._resolved_command(text, result)

    def screen_action(self):
        try:
            path = capture_screen()
            QMessageBox.information(self, tr("Снимок экрана"), tr("Снимок сохранён на этом компьютере:") + "\n" + str(path))
        except Exception as e:
            QMessageBox.warning(self, tr("Снимок экрана"), str(e))

    def ocr_action(self):
        """Screen OCR on a worker thread: capture and Tesseract (up to 45 s, or an install) never
        freeze the window (audit #41); the result is shown when ready."""
        tesseract = self.cfg.get("tesseract_path", "")

        def work():
            try:
                text = read_screen_text(capture_screen(), tesseract)
                error = ""
            except Exception as exc:
                text, error = "", str(exc) or type(exc).__name__
            if not self._closed:
                self.ocr_text_ready.emit(text, error)

        threading.Thread(target=work, daemon=True, name="JarvisOCRAction").start()

    def _on_ocr_text_ready(self, text, error):
        if error:
            QMessageBox.warning(self, "OCR", tr("Распознавание текста недоступно или завершилось ошибкой:") + "\n" + error)
            return
        try:
            dialog = QMessageBox(self)
            dialog.setWindowTitle(tr("Текст на экране"))
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(text[:4000] or tr("(Текст не обнаружен.)"))
            dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
            dialog.exec()
            if text:
                self.append_message("OCR", text[:10000], "#a5b9dc")
        except Exception as e:
            QMessageBox.warning(self, "OCR", str(e))
