"""Dictation sessions, microphone capture and insertion into the target window."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from luxai.runtime_common import _tr3
from luxai.runtime_desktop import _beep, _foreground_window, _set_foreground
from luxai.runtime_widgets import DictationOverlay
from luxai.ui_dialogs import MessageBox as QMessageBox


class DictationMixin:
    def _dictation_init(self):
        self._recorder = None
        self._dictation_target = 0
        self._dictation_test = False
        self._dictation_busy = False
        self._dictation_source = "key"
        self._overlay = None
        self.last_dictation = ""
        self.test_sink = None  # settings page test box, when focused inside Jarvis
        self._dictation_timer = QTimer(self)
        self._dictation_timer.setInterval(60)
        self._dictation_timer.timeout.connect(self._dictation_tick)
        from luxai.dictation import DoubleTapDetector
        self._double_tap = DoubleTapDetector()
        self._tap_timer = QTimer(self)
        self._tap_timer.setInterval(25)
        self._tap_timer.timeout.connect(self._poll_double_tap)
        self.dictation_result.connect(self._on_dictation_result)

    # -- smart dictation --
    def _dictation_words(self, key: str) -> str:
        words = {
            "listening": ("● Говорите… ({key} — закончить)", "● Speak… ({key} to finish)", "● Vorbește… ({key} pentru stop)"),
            "listening_hold": ("● Говорите, пока держите {key}", "● Speak while holding {key}", "● Vorbește cât ții {key}"),
            "listening_voice": ("● Говорите… (пауза — закончить)", "● Speak… (pause to finish)", "● Vorbește… (pauza oprește)"),
            "test": ("● Проверка: говорите 5 секунд…", "● Test: speak for 5 seconds…", "● Test: vorbește 5 secunde…"),
            "working": ("Распознаю…", "Recognizing…", "Recunosc…"),
            "nothing": ("Речь не распознана.", "No speech recognized.", "Nu s-a recunoscut nimic."),
            "mic": ("Диктовка: ", "Dictation: ", "Dictare: "),
            "busy": ("Диктовка ещё распознаётся.", "Dictation is still being recognized.", "Dictarea încă se recunoaște."),
            "result": ("Распознано:", "Recognized:", "Recunoscut:"),
            "empty": ("Пока ничего не продиктовано.", "Nothing dictated yet.", "Nimic dictat încă."),
            "copied": ("Последняя диктовка скопирована.", "The last dictation was copied.", "Ultima dictare a fost copiată."),
            "rctrl": ("Правый Ctrl", "Right Ctrl", "Ctrl dreapta"),
        }[key]
        return _tr3(*words, self.language)

    @property
    def dictating(self) -> bool:
        return self._recorder is not None

    def _key_label(self) -> str:
        settings = self.settings("smart_dictation")
        if settings.get("trigger") != "hotkey":
            return self._dictation_words("rctrl") + " ×2"
        return "+".join(part.capitalize() for part in str(settings.get("hotkey", "")).split("+")) or "…"

    def _poll_double_tap(self):
        from luxai.dictation import right_ctrl_down
        event = self._double_tap.update(right_ctrl_down(), time.monotonic())
        mode = self.settings("smart_dictation").get("mode", "hold")
        if event == "double":
            if self.dictating:
                if mode != "hold":
                    self.stop_dictation()
            else:
                self.start_dictation()
        elif event == "release" and mode == "hold" and self.dictating and self._dictation_source == "key":
            self.stop_dictation()

    def toggle_dictation(self):
        if self.dictating:
            if self.settings("smart_dictation").get("mode") != "hold":
                self.stop_dictation()
            return
        self.start_dictation()

    def start_dictation(self, test: bool = False, *, source: str = "key", target: int | None = None):
        from luxai.dictation import DICTATION_ACTIVE, Recorder
        if self.dictating:
            return False
        if self._dictation_busy:
            self._notify(self._dictation_words("busy"))
            return False
        settings = self.settings("smart_dictation")
        cfg = dict(getattr(self.host, "cfg", {}) or {})
        DICTATION_ACTIVE.set()  # close the command listener gate first
        if settings.get("sound", True):
            _beep(880)
        try:
            recorder = Recorder(cfg)
            recorder.start()
        except Exception as error:
            DICTATION_ACTIVE.clear()
            self._notify(self._dictation_words("mic") + str(error))
            return False
        self._recorder = recorder
        self._dictation_gen = getattr(self, "_dictation_gen", 0) + 1
        self._dictation_test = test
        self._dictation_source = source
        self._dictation_target = 0 if test else (target if target is not None else _foreground_window())
        self._dictation_started = time.monotonic()
        if self._overlay is None:
            self._overlay = DictationOverlay()
        if test:
            key = "test"
        elif source == "voice":
            key = "listening_voice"
        else:
            key = "listening_hold" if settings.get("mode", "hold") == "hold" else "listening"
        self._overlay.show_text(self._dictation_words(key).format(key=self._key_label()))
        self._dictation_timer.start()
        return True

    def _dictation_tick(self):
        from luxai.dictation import key_held
        recorder = self._recorder
        if recorder is None:
            self._dictation_timer.stop()
            return
        settings = self.settings("smart_dictation")
        elapsed = time.monotonic() - self._dictation_started
        mode = settings.get("mode", "hold")
        pause = int(settings.get("silence_pause", 2))
        if recorder.full or (self._dictation_test and elapsed >= 5):
            self.stop_dictation()
        elif self._dictation_test:
            return
        elif self._dictation_source == "voice" or mode == "toggle":
            if recorder.silent_for() >= pause or (not recorder.voiced_once and elapsed >= 8):
                self.stop_dictation()
        elif (settings.get("trigger") == "hotkey" and elapsed > 0.25
                and not key_held(settings.get("hotkey", ""))):
            self.stop_dictation()

    def cancel_dictation(self):
        from luxai.dictation import DICTATION_ACTIVE
        self._dictation_gen = getattr(self, "_dictation_gen", 0) + 1  # a running transcription is dropped
        self._dictation_busy = False
        self._dictation_timer.stop()
        if self._recorder is not None:
            self._recorder.stop()
            self._recorder = None
        if self._overlay is not None:
            self._overlay.hide()
        DICTATION_ACTIVE.clear()

    def stop_dictation(self):
        from luxai import dictation
        recorder = self._recorder
        if recorder is None:
            return
        self._recorder = None
        self._dictation_timer.stop()
        audio = recorder.stop()
        settings = dict(self.settings("smart_dictation"))
        if settings.get("sound", True):
            threading.Thread(target=_beep, args=(660,), daemon=True).start()
        if self._overlay is not None:
            self._overlay.show_text(self._dictation_words("working"))
        cfg = dict(getattr(self.host, "cfg", {}) or {})
        language = settings.get("language", "auto")
        if language == "auto":
            language = cfg.get("language", "auto")
        language = None if language in ("auto", "", None) else language
        model_provider = getattr(self.host, "dictation_model", None)
        planner = getattr(self.host, "online_planner", None)
        test = self._dictation_test
        self._dictation_busy = True
        generation = getattr(self, "_dictation_gen", 0)

        def current() -> bool:
            return generation == getattr(self, "_dictation_gen", 0) and not getattr(self, "_stopping", False)

        def work():
            try:
                model = model_provider() if callable(model_provider) else None
                if model is None:
                    model = dictation.load_model(cfg.get("whisper_model_path") or cfg.get("whisper_model") or "small")
                text = dictation.transcribe(model, audio, language, int(cfg.get("whisper_beam_size", 1) or 1))
                result = (self.finish_text(text, settings, planner), "", test)
            except Exception as error:
                result = ("", f"{type(error).__name__}: {error}", test)
            if current():
                self._dictation_result_gen = generation
                self._worker_result("dictation_result", *result)

        threading.Thread(target=work, daemon=True, name="JarvisDictation").start()

    @staticmethod
    def finish_text(text: str, settings: dict, planner=None) -> str:
        from luxai.dictation import apply_spoken_punctuation
        if text and settings.get("punctuation", True):
            text = apply_spoken_punctuation(text)
        if text and settings.get("ai_cleanup") and planner is not None and hasattr(planner, "polish_dictation"):
            text = planner.polish_dictation(text) or text
        return text

    def _on_dictation_result(self, text: str, error: str, test: bool):
        from luxai.dictation import DICTATION_ACTIVE
        if getattr(self, "_dictation_result_gen", 0) != getattr(self, "_dictation_gen", 0):
            # An older recording (cancelled meanwhile): cancel_dictation already released the state;
            # a NEWER dictation may be running now, so nothing is touched (audit 2 #22).
            return
        if getattr(self, "_stopping", False) or not self.enabled("smart_dictation"):
            # Turned off or closing: release the state, but never insert the text (audit #4, 2 #22).
            self._dictation_busy = False
            if self._overlay is not None:
                self._overlay.hide()
            DICTATION_ACTIVE.clear()
            return
        self._dictation_busy = False
        if self._overlay is not None:
            self._overlay.hide()
        DICTATION_ACTIVE.clear()
        if error:
            self._notify(self._dictation_words("mic") + error)
            return
        if not text:
            self._notify(self._dictation_words("nothing"))
            return
        self.last_dictation = text
        self.dictation_done.emit(text)
        if test:
            QMessageBox.information(None, _tr3("Умная диктовка", "Smart dictation", "Dictare inteligentă", self.language),
                                    self._dictation_words("result") + "\n\n" + text)
            return
        self.insert_dictation(text, self._dictation_target)

    def insert_dictation(self, text: str, target: int):
        if not target and self.test_sink is not None and self.test_sink(text):
            return
        if not target:
            QApplication.clipboard().setText(text)
            self._notify(_tr3("Нет активного поля — текст скопирован в буфер обмена.",
                              "No active field — the text was copied to the clipboard.",
                              "Niciun câmp activ — textul a fost copiat în clipboard.", self.language))
            return
        self._type_when_released(text, target, time.monotonic() + 1.5)

    def _type_when_released(self, text: str, target: int, deadline: float):
        """Type only after Ctrl/Alt/Shift/Win are released, checked with a Qt timer instead of sleeping
        on the UI thread (audit 2 #38); a key still held after 1.5 s → the text goes to the clipboard."""
        from luxai.dictation import modifiers_held, type_text
        if modifiers_held():
            if time.monotonic() < deadline:
                QTimer.singleShot(40, lambda: self._type_when_released(text, target, deadline))
                return
            QApplication.clipboard().setText(text)
            self._notify(_tr3("Клавиша Ctrl/Alt/Shift всё ещё нажата — текст скопирован в буфер обмена.",
                              "Ctrl/Alt/Shift is still held — the text was copied to the clipboard.",
                              "Ctrl/Alt/Shift e încă apăsată — textul a fost copiat în clipboard.", self.language))
            return
        if not _set_foreground(target):
            # The window was closed or Windows refused to bring it forward: typing now would land in
            # whatever window is active (audit #3). Keep the text for an explicit paste instead.
            QApplication.clipboard().setText(text)
            self._notify(_tr3("Окно, куда вы диктовали, недоступно — текст скопирован в буфер обмена.",
                              "The window you dictated into is not available — the text is on the clipboard.",
                              "Fereastra în care dictai nu mai e disponibilă — textul e în clipboard.", self.language))
            return
        try:
            type_text(text)
        except Exception as error:
            QApplication.clipboard().setText(text)
            self._notify(_tr3("Не удалось напечатать, текст в буфере обмена: ",
                              "Could not type; the text is on the clipboard: ",
                              "Nu am putut scrie; textul e în clipboard: ", self.language) + str(error))

    def handle_voice_request(self, spoken: str, target: int) -> bool:
        """«Джарвис, напиши …»: type at once, or record until a pause."""
        if not self.enabled("smart_dictation"):
            return False
        settings = self.settings("smart_dictation")
        if not settings.get("voice_trigger"):
            return False
        from luxai.dictation import voice_dictation_request
        cfg = getattr(self.host, "cfg", {}) or {}
        request = voice_dictation_request(spoken, settings.get("voice_phrases", ""), cfg.get("wake_prefix", ""))
        if request is None:
            return False
        if request:
            text = self.finish_text(request, settings)
            self.last_dictation = text
            self.dictation_done.emit(text)
            self.insert_dictation(text, target)
        else:
            self.start_dictation(source="voice", target=target)
        return True

    def copy_last_dictation(self):
        if not self.last_dictation:
            self._notify(self._dictation_words("empty"))
            return
        QApplication.clipboard().setText(self.last_dictation)
        self._notify(self._dictation_words("copied"))
