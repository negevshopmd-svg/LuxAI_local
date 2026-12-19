"""Microphone capture, diagnostics and queued voice output."""

import json
import queue
import threading
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QFileDialog

from luxai.dictation import DICTATION_ACTIVE
from luxai.icons import set_button_icon, set_label_icon
from luxai.listening_controls import capture_allowed, mode_control
from luxai.response_language import reply_language
from luxai.ui_dialogs import MessageBox as QMessageBox
from luxai.ui_i18n import tr
from luxai.voice import VoiceListener, speak
from luxai.voice_rules import is_stop_speech_command
from luxai.voices import (
    barge_in_ready as voice_output_playing, stop_speaking as stop_voice_output, warm_up_voice,
)
from luxai.window_common import _command_match_options


class VoiceWorker(QThread):
    transcript = Signal(str)
    status = Signal(str)
    state = Signal(str, object)
    level = Signal(float)
    def __init__(self, cfg, registry=None):
        super().__init__()
        self.cfg = cfg
        self.registry = registry  # 0.4.4c: a whole known command is run at the first short pause
        self.listener = None

    def _early_accept(self, text):
        if not self.cfg.get("early_commands", True):
            return False
        from luxai.early_command import complete
        return complete(text, self.registry, self.cfg.get("wake_prefix", "Jarvis"), _command_match_options(self.cfg),
                        prefix_required=bool(self.cfg.get("prefix_enabled", False)))

    def stop_capture(self):
        if self.listener is not None:
            self.listener.stop()

    def run(self):
        failed = False
        try:
            from luxai.voice import ModelLoadError
            if self.isInterruptionRequested():
                return
            model_choice = self.cfg.get("whisper_model_path") or self.cfg.get("whisper_model") or "small"
            params = {
                "prefix_enabled": self.cfg.get("prefix_enabled", False),
                "prefix": self.cfg.get("wake_prefix", "Jarvis"),
                "language": self.cfg.get("language", "auto"),
                "microphone_device": self.cfg.get("microphone_device", -1),
                "beam_size": self.cfg.get("whisper_beam_size", 1),
                "microphone_name": self.cfg.get("microphone_name", ""),
                "microphone_hostapi": self.cfg.get("microphone_hostapi", ""),
                "sensitivity": self.cfg.get("microphone_sensitivity", 1.0),
                "speech_pause": self.cfg.get("speech_pause_seconds", 2.3),
                "status_callback": lambda event, details: self.state.emit(event, details),
                "level_callback": self.level.emit,
                # Smart dictation closes this gate: dictated words are not commands.
                "capture_allowed": lambda: capture_allowed(self.cfg) and not DICTATION_ACTIVE.is_set(),
                "preserve_interrupt_text": True,
                "early_accept": self._early_accept,
                "interrupt_predicate": lambda text: (
                    is_stop_speech_command(text) or mode_control(text, self.cfg) == "stop"
                ),
            }
            try:
                self.listener = VoiceListener(model_path=model_choice, **params)
            except ModelLoadError as exc:
                if str(model_choice) == "small" or self.isInterruptionRequested():
                    raise
                self.status.emit(
                    f"Whisper {model_choice} unavailable ({type(exc).__name__}); trying small..."
                )
                self.listener = VoiceListener(model_path="small", **params)
            if self.isInterruptionRequested():
                self.listener.stop()
                return
            for text in self.listener.listen():
                if self.isInterruptionRequested():
                    break
                if text:
                    self.transcript.emit(text)
        except Exception as e:
            failed = True
            self.status.emit(f"Microfon/Whisper: {e}")
            self.state.emit("error", {"message": str(e)})
        finally:
            if self.listener:
                self.listener.stop()
            if not failed:
                self.state.emit("stopped", {})


class AudioDiagnosticsWorker(QThread):
    completed = Signal(dict)
    level = Signal(float)

    def __init__(self, config, probe=False):
        super().__init__()
        self.config = dict(config)
        self.probe = probe
        self.stop_event = threading.Event()

    def stop_capture(self):
        self.stop_event.set()

    def run(self):
        try:
            from luxai.diagnostics import collect_diagnostics, microphone_probe
            report = collect_diagnostics(self.config)
            if self.probe and not self.stop_event.is_set():
                report["microphone_probe"] = microphone_probe(
                    device=self.config.get("microphone_device", -1),
                    microphone_name=self.config.get("microphone_name", ""),
                    microphone_hostapi=self.config.get("microphone_hostapi", ""),
                    duration=4.0, level_callback=self.level.emit, stop_event=self.stop_event,
                )
            self.completed.emit(report)
        except Exception as exc:
            self.completed.emit({"error": type(exc).__name__})


class AudioMixin:
    def _audio_init(self):
        self.tts_played.connect(self._on_tts_played)
        self._speech_queue = queue.Queue(maxsize=8)
        self._speech_generation = 0
        self._speech_thread = threading.Thread(target=self._speech_loop, daemon=True, name="JarvisSpeech")
        self._speech_thread.start()
        self.worker = None
        self.audio_diagnostics_worker = None
        self._pending_microphone_test = None
        self._probe_resume_listener = False
        self._audio_event = "stopped"
        self._audio_details = {}
        self._last_microphone_probe = None

    def _on_audio_level(self, rms):
        import math
        if self._closed:
            return
        if self._audio_event in ("stopped", "error", "input_stalled"):
            rms = 0.0
        value = 0 if rms <= 0 else int(max(0, min(100, (20 * math.log10(max(rms, 1e-8)) + 70) / 0.7)))
        self.home_page.microphone_level.setValue(value)
        self.settings_panel.audio_level.setValue(value)
        self.avatar.set_audio_level(value / 100.0)

    def _on_audio_state(self, event, details):
        """Show capture readiness separately from the requested on/off switch."""
        if self._closed:
            return
        self._audio_event, self._audio_details = event, dict(details or {})
        self.avatar.set_listening(event in (
            "listening", "speech_started", "no_speech", "transcription_error",
            "input_warning", "input_silent", "testing",
        ))
        messages = {
            "stopped": "Микрофон выключен",
            "loading_model": "Загрузка модели распознавания… Первый запуск может занять несколько минут.",
            "model_ready": "Модель готова. Открытие микрофона…",
            "listening": "Микрофон принимает звук",
            "speech_started": "Речь обнаружена…",
            "transcribing": "Распознавание речи…",
            "no_speech": "Речь не распознана. Проверьте язык и уровень сигнала.",
            "transcription_error": "Ошибка распознавания",
            "input_warning": "Проблема аудиопотока",
            "input_stalled": "Нет аудиоданных. Переподключите гарнитуру и перезапустите микрофон.",
            "input_silent": "Звука нет. Проверьте вход Headset / Hands-Free, кнопку Mute и разрешения Windows.",
            "error": "Микрофон не запущен",
            "testing": "Проверка микрофона: говорите в течение четырёх секунд…",
            "waiting_for_capture": "Ожидание завершения текущей загрузки или распознавания. Проверка начнётся после остановки микрофона.",
            "probe_ok": "Микрофон слышит звук. Если команд нет, проверьте язык и модель Whisper.",
            "probe_silent": "Звука нет. Проверьте вход Headset / Hands-Free, кнопку Mute и разрешения Windows.",
            "probe_clipped": "Сигнал перегружен. Уменьшите усиление микрофона в Windows.",
        }
        message = tr(messages.get(event, "Проблема аудиопотока"))
        detail = self._audio_details.get("message", "") if event in ("error", "transcription_error", "input_warning") else ""
        if detail:
            message += ": " + str(detail)[:400]
        if event == "listening" and self._audio_details.get("device"):
            message += ": " + str(self._audio_details["device"])
        self.home_page.microphone_state.setText(message)
        self.settings_panel.audio_status.setText(message)
        if event in ("no_speech", "transcription_error", "error", "input_warning", "input_stalled", "input_silent", "probe_ok", "probe_silent", "probe_clipped"):
            self.settings_panel.audio_feedback.setText(message)
        elif event in ("speech_started", "testing"):
            self.settings_panel.audio_feedback.clear()
        live = event in ("listening", "speech_started", "transcribing", "no_speech", "transcription_error", "input_warning")
        error = event in ("error", "input_stalled", "input_silent", "probe_silent", "probe_clipped")
        waiting = event in ("loading_model", "model_ready", "testing", "waiting_for_capture")
        glyph = "circle-alert" if error else "audio-lines" if event in ("speech_started", "transcribing") else "mic" if live else "loader-circle" if waiting else "mic-off"
        role = "danger" if error else "success" if live else "warning" if waiting else "muted"
        set_button_icon(self.header_mic_button, glyph, size=21, role=role)
        if hasattr(self.settings_panel, "audio_status_icon"):
            set_label_icon(self.settings_panel.audio_status_icon, glyph, size=18, role=role)
        self.header_mic_button.setToolTip(message)
        self.header_mic_button.setAccessibleName(message)
        if event in ("stopped", "error", "input_stalled"):
            self._on_audio_level(0)

    def restart_microphone(self):
        if self._pending_microphone_test is not None:
            self._set_diagnostic_controls(True)
        self._pending_microphone_test = None
        self.settings_panel.mic.setChecked(True)
        self.header_mic_button.setChecked(True)
        if self.save_settings() is False:
            return
        diagnostic = self.audio_diagnostics_worker
        if diagnostic and diagnostic.isRunning():
            self._probe_resume_listener = True
            diagnostic.stop_capture()
            return
        self._listener_restart_pending = True
        self.stop_listener()
        if not self.worker or not self.worker.isRunning():
            self.start_listener()

    def test_microphone(self):
        """Test the selected input without downloading or initializing Whisper."""
        if self._closed or self._pending_microphone_test is not None or (self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning()):
            return
        self._pending_microphone_test = self.settings_panel.collect()
        self._probe_resume_listener = bool(self.worker and self.worker.isRunning())
        self._listener_restart_pending = False
        self._set_diagnostic_controls(False)
        if self.worker and self.worker.isRunning():
            self.stop_listener()
            self._on_audio_state("waiting_for_capture", {})
        else:
            self._begin_microphone_test()

    def _begin_microphone_test(self):
        config = self._pending_microphone_test
        self._pending_microphone_test = None
        if config is None or self._closed:
            return
        self._on_audio_state("testing", {})
        self._start_audio_diagnostics(config, probe=True)

    def export_diagnostics(self):
        if self._closed or self._pending_microphone_test is not None or (self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning()):
            return
        self._start_audio_diagnostics(self.settings_panel.collect(), probe=False)

    def _start_audio_diagnostics(self, config, probe):
        if self._closed or (self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning()):
            return False
        worker = AudioDiagnosticsWorker(config, probe=probe)
        self.audio_diagnostics_worker = worker
        worker.level.connect(self._on_diagnostic_level)
        worker.completed.connect(self._on_audio_diagnostics)
        worker.finished.connect(self._on_audio_diagnostics_finished)
        self._set_diagnostic_controls(False)
        worker.start()
        return True

    def _set_diagnostic_controls(self, enabled):
        self.settings_panel.test_microphone.setEnabled(enabled)
        self.settings_panel.export_diagnostics.setEnabled(enabled)

    def _on_diagnostic_level(self, rms):
        if self.sender() is self.audio_diagnostics_worker:
            self._on_audio_level(rms)

    def _on_audio_diagnostics(self, report):
        if self._closed:
            return
        worker = self.sender()
        if worker is not self.audio_diagnostics_worker:
            return
        if worker.probe:
            result = report.get("microphone_probe", {})
            if result.get("cancelled"):
                self._on_audio_state("stopped", {})
                return
            self._last_microphone_probe = dict(result)
            self._last_microphone_probe["requested_endpoint"] = {
                "index": worker.config.get("microphone_device", -1),
                "name": worker.config.get("microphone_name", ""),
                "hostapi": worker.config.get("microphone_hostapi", ""),
            }
            if not result.get("ok"):
                self._on_audio_state("error", {"message": result.get("error") or report.get("error", "Audio input unavailable")})
            elif result.get("silent"):
                self._on_audio_state("probe_silent", {})
            elif result.get("clipped"):
                self._on_audio_state("probe_clipped", {})
            else:
                self._on_audio_state("probe_ok", {})
        else:
            if self._last_microphone_probe is not None:
                report["last_microphone_probe"] = self._last_microphone_probe
            path, _ = QFileDialog.getSaveFileName(self, tr("Сохранить диагностику"), "luxai-diagnostics.json", "JSON (*.json)")
            if path:
                try:
                    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                except OSError:
                    QMessageBox.warning(self, tr("Ошибка"), tr("Не удалось сохранить диагностику."))

    def _on_audio_diagnostics_finished(self):
        worker = self.sender()
        if worker is not self.audio_diagnostics_worker:
            return
        self.audio_diagnostics_worker = None
        worker.deleteLater()
        self._set_diagnostic_controls(True)
        if getattr(self, "_pending_close", False):
            self._pending_close = False
            QTimer.singleShot(0, self.close)
        elif self._probe_resume_listener and not self._closed:
            self._probe_resume_listener = False
            if self.cfg.get("microphone_enabled", True):
                QTimer.singleShot(0, self.start_listener)

    def toggle_mic(self, enabled):
        self.save_settings()
        if enabled:
            self.start_listener()
        else:
            if self._pending_microphone_test is not None:
                self._set_diagnostic_controls(True)
            self._pending_microphone_test = None
            self._probe_resume_listener = False
            self._listener_restart_pending = False
            self.stop_listener()
            self.mic_status.setText(tr("●  Микрофон выключен"))

    def start_listener(self):
        if self._closed:
            return
        if self.audio_diagnostics_worker and self.audio_diagnostics_worker.isRunning():
            self._probe_resume_listener = True
            return
        if self.worker and self.worker.isRunning():
            self._listener_restart_pending = True
            return
        if self.save_settings() is False:
            return
        # Always pass the latest saved prefix settings to a newly started listener.
        if not self.cfg.get("microphone_enabled", True):
            self._listener_restart_pending = False
            self._probe_resume_listener = False
            self._on_audio_state("stopped", {})
            return
        self._listener_restart_pending = False
        self.worker = VoiceWorker(dict(self.cfg), getattr(self, "command_registry", None))
        self.worker.finished.connect(self._on_listener_finished)
        self.worker.transcript.connect(self._on_voice_transcript)
        self.worker.status.connect(self._on_voice_status)
        self.worker.state.connect(self._on_voice_state)
        self.worker.level.connect(self._on_voice_level)
        self._on_audio_state("loading_model", {})
        self.worker.start()

    def _on_voice_transcript(self, text):
        worker = self.sender()
        if (not self._closed and worker is not None and worker is self.worker and not worker.isInterruptionRequested()
                and self.cfg.get("microphone_enabled", True)):
            self.handle_voice(text)

    def _on_voice_status(self, message):
        worker = self.sender()
        if not self._closed and worker is not None and worker is self.worker and not worker.isInterruptionRequested():
            self.mic_status.setText(message)

    def _on_voice_state(self, event, details):
        worker = self.sender()
        if worker is not None and worker is self.worker and not worker.isInterruptionRequested():
            self._on_audio_state(event, details)

    def _on_voice_level(self, rms):
        worker = self.sender()
        if worker is not None and worker is self.worker and not worker.isInterruptionRequested():
            self._on_audio_level(rms)

    def stop_listener(self):
        """Request safe stop; never terminate a thread inside PortAudio / CTranslate2."""
        diagnostic = self.audio_diagnostics_worker
        if diagnostic and diagnostic.isRunning():
            diagnostic.stop_capture()
        worker = self.worker
        if worker and worker.isRunning():
            worker.requestInterruption()
            worker.stop_capture()
            # Keep the QThread alive until it actually finishes.
            # Qt terminate() can crash native microphone/Whisper runtimes.
            if not worker.wait(250):
                self.mic_status.setText(tr("Микрофон завершает текущую обработку…"))
        self._on_audio_state("stopped", {})

    def _on_listener_finished(self):
        worker = self.sender()
        if worker is not self.worker:
            return
        self.worker = None
        worker.deleteLater()
        if getattr(self, "_pending_close", False):
            self._pending_close = False
            QTimer.singleShot(0, self.close)
            return
        if self._pending_microphone_test is not None and not self._closed:
            self._begin_microphone_test()
            return
        if getattr(self, "_listener_restart_pending", False) and not self._closed:
            self._listener_restart_pending = False
            QTimer.singleShot(0, self.start_listener)

    def stop_speaking(self):
        """Stop current voice and discard queued replies without killing threads."""
        self._speech_generation += 1
        if getattr(self, "_voice_check_token", None) is not None:
            self._on_voice_check_played(self._voice_check_token, None)
        while True:
            try:
                item = self._speech_queue.get_nowait()
                if item is None:
                    self._speech_queue.put_nowait(None)
                    break
            except queue.Empty:
                break
        stop_voice_output()
        if not self._closed:
            self.mic_status.setText(tr("Jarvis: воспроизведение остановлено."))

    def _queue_speech(self, text, language):
        if self._closed:
            return
        from luxai.translation import split_chunks
        pieces = split_chunks(str(text or ""), limit=600, first_limit=240)
        if len(pieces) > 1:
            # The voice engine reads at most 700 characters per call: the rest of a long answer was
            # silently dropped (audit #31). Audit 2 #7: the whole answer is ONE queue item (its
            # pieces are fed to the voice one by one), so a long answer can never push its own
            # beginning out of the queue, and only the next piece is prepared ahead.
            self._queue_speech_piece(tuple(pieces), language)
            return
        self._queue_speech_piece(text, language)

    def _queue_speech_piece(self, text, language):
        item = (text, language, self._speech_generation)
        if self._speech_queue.qsize() or voice_output_playing.is_set():
            # Something is already speaking: prepare the start of this reply meanwhile.
            from luxai.voices import prefetch
            prefetch(text[0] if isinstance(text, tuple) else text, language)
        try:
            self._speech_queue.put_nowait(item)
        except queue.Full:
            try:
                removed = self._speech_queue.get_nowait()
                self._speech_queue.put_nowait(item)
                if removed is not None and len(removed) == 4:
                    self._on_voice_check_played(removed[3], None)
            except queue.Empty:
                pass

    def _speech_loop(self):
        # Prepare the same voice instance used for replies on this worker,
        # without delaying construction of the interface or playing a greeting.
        if self.cfg.get("tts_enabled", True):
            try:
                warm_up_voice(dict(self.cfg))
            except Exception:
                # Normal playback retains its own error/fallback reporting.
                pass
        while True:
            task = self._speech_queue.get()
            if task is None:
                return
            text, language, generation = task[:3]
            if generation != self._speech_generation:
                continue
            if len(task) == 4:
                token = task[3]
                if token is not self._voice_check_token:
                    continue
                try:
                    played = speak(text, language=language, allow_fallback=False)
                except Exception:
                    played = False
                if not self._closed:
                    try:
                        self.voice_check_played.emit(token, played)
                    except RuntimeError:
                        pass
                continue
            pieces = list(text) if isinstance(text, (tuple, list)) else [text]
            played = True
            for index, piece in enumerate(pieces):
                if generation != self._speech_generation:
                    break  # «stop» discards the rest of this answer
                if index + 1 < len(pieces):
                    try:
                        from luxai.voices import prefetch
                        prefetch(pieces[index + 1], language)  # one piece ahead, never the whole answer
                    except Exception:
                        pass
                try:
                    played = speak(piece, enabled=True, language=language)
                except Exception:
                    played = False
                if not played:
                    break
            if generation != self._speech_generation:
                continue
            if not self._closed:
                try:
                    self.tts_played.emit(played, generation)
                except RuntimeError:
                    pass

    def _on_tts_played(self, played, generation):
        # A deliberate spoken stop is not a missing voice or synthesis error.
        if generation != self._speech_generation:
            return
        if hasattr(self, "settings_panel"):
            self.settings_panel.refresh_voice_status()
        self._show_voice_notice()
        if not played:
            language = reply_language(self.cfg)
            message = {
                "ru": "Голос недоступен. Проверьте voice_error.log.",
                "en": "Voice unavailable. Check voice_error.log.",
                "ro": "Vocea nu este disponibilă. Verifică voice_error.log.",
            }[language]
            self.mic_status.setText(message)
            # Report in text only: a failed voice must not enqueue itself again.
            self.append_message("Jarvis", message, "#a5b9dc")

    VOICE_NOTICES = {
        "fish_auth": ("Fish Audio отклонил ключ API (неверный или истёк). Говорю локальным голосом; новый ключ — "
                      "в Настройки → Синтез речи.",
                      "Fish Audio rejected the API key (wrong or expired). Speaking with the local voice; a new key "
                      "goes in Settings → Speech synthesis.",
                      "Fish Audio a refuzat cheia API (greșită sau expirată). Vorbesc cu vocea locală; o cheie nouă "
                      "se pune în Setări → Sinteza vorbirii."),
        "fish_payment": ("Fish Audio: на счёте закончился кредит. Говорю локальным голосом.",
                         "Fish Audio: the account is out of credit. Speaking with the local voice.",
                         "Fish Audio: s-a terminat creditul contului. Vorbesc cu vocea locală."),
        "fish_missing": ("Ключ Fish Audio не задан. Говорю локальным голосом; ключ — в Настройки → Синтез речи.",
                         "No Fish Audio key is set. Speaking with the local voice; add it in Settings → Speech synthesis.",
                         "Nu e setată cheia Fish Audio. Vorbesc cu vocea locală; cheia se pune în Setări → Sinteza vorbirii."),
        "fish_unavailable": ("Fish Audio сейчас не отвечает. Пока говорю локальным голосом.",
                             "Fish Audio is not answering right now. Speaking with the local voice meanwhile.",
                             "Fish Audio nu răspunde acum. Între timp vorbesc cu vocea locală."),
    }

    def _show_voice_notice(self):
        """Why the voice changed, once (never spoken: the text goes to the chat only)."""
        try:
            from luxai.voices import take_voice_notice
            code = take_voice_notice()
        except Exception:
            return
        texts = self.VOICE_NOTICES.get(code)
        if not texts:
            return
        ru, en, ro = texts
        message = {"ru": ru, "en": en, "ro": ro}[reply_language(self.cfg)]
        self.append_message("Jarvis", message, "#a5b9dc")
