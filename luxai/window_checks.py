"""Cloud, local model and voice availability, previews and connection tests."""

from typing import ClassVar
import hashlib
import json
import queue
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from luxai.api_providers import PROVIDERS
from luxai.api_verification import check_api_key_detailed
from luxai.cloud_status import cloud_status_text
from luxai.icons import set_button_icon
from luxai.response_language import reply_language
from luxai.secure_keys import get_api_key, key_storage_status
from luxai.ui_i18n import get_ui_language, tr
from luxai.window_common import card


def _api_connection_signature(settings, key):
    """Identify the exact credentials and generation destination being tested."""
    provider = settings.get("online_provider", "openai")
    values = [provider, str(settings.get("online_model", "")).strip(),
              str(settings.get("online_custom_url", "")).strip() if provider == "custom" else "",
              key]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode("utf-8")).hexdigest()


class ServiceChecksMixin:
    def _checks_init(self):
        self.api_test_result.connect(self._on_api_test_result)
        self.cloud_check_result.connect(self._on_cloud_check_result)
        self.voice_check_played.connect(self._on_voice_check_played)
        self._voice_check_token = None
        self._voice_check_state = "idle"
        self._api_test_running = False
        self._api_test_requested_model = None
        self._api_test_requested_key = None
        self._api_test_requested_signature = None
        self._cloud_probe_signature = None
        self._cloud_verified_signature = None
        self._cloud_probe_failed = False
        self._cloud_probe_message = ""
        self._cloud_probe_running = False
        self._local_ai_probe_running = False
        self._cloud_first_check_done = False
        self._cloud_applied_signature = self._cloud_signature()

    def build_addons(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Дополнения")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        desc = QLabel("Инструменты, доступные локально на этом компьютере.")
        desc.setObjectName("Muted")
        layout.addWidget(desc)
        def add_ai_header(box, indicator, action_name, callback):
            row = QHBoxLayout()
            row.setSpacing(12)
            indicator.setWordWrap(True)
            row.addWidget(indicator, 1)
            button = QPushButton("Перепроверить")
            button.setToolTip(action_name)
            button.setAccessibleName(action_name)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_icon(button, "refresh-cw", size=15)
            button.clicked.connect(callback)
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            box.addLayout(row)
            return button

        cloud_frame, cloud_box = card()
        self.cloud_indicator = QLabel("●  Облачный AI: не проверен")
        self.cloud_indicator.setObjectName("CloudAIStatus")
        self.cloud_indicator.setStyleSheet("color:#c6a35f;font-size:15px;font-weight:650;")
        self.cloud_check_button = add_ai_header(
            cloud_box, self.cloud_indicator, "Перепроверить облачный AI",
            lambda: self._start_cloud_check(force=True),
        )
        self.cloud_details = QLabel("Ключ и связь с API будут проверены через выбранный провайдер.")
        self.cloud_details.setWordWrap(True)
        self.cloud_details.setObjectName("Muted")
        cloud_box.addWidget(self.cloud_details)
        layout.addWidget(cloud_frame)
        self._update_cloud_indicator()
        local_frame, local_box = card()
        self.local_ai_indicator = QLabel()
        self.local_ai_indicator.setObjectName("LocalAIStatus")
        self.local_ai_check_button = add_ai_header(
            local_box, self.local_ai_indicator, "Перепроверить локальный AI",
            lambda: self._start_local_ai_check(force=True),
        )
        self.local_ai_details = QLabel()
        self.local_ai_details.setObjectName("Muted")
        self.local_ai_details.setWordWrap(True)
        local_box.addWidget(self.local_ai_details)
        layout.addWidget(local_frame)
        from luxai.local_ai_status import LocalAIStatusMonitor
        self._local_ai_monitor = LocalAIStatusMonitor(lambda: dict(self.cfg), parent=page)
        self._local_ai_monitor.changed.connect(self._render_local_ai_status)
        self._local_ai_monitor.watch(local_frame)
        self._render_local_ai_status()
        voice_frame, voice_box = card()
        self.voice_check_title = QLabel()
        self.voice_check_title.setWordWrap(True)
        self.voice_check_title.setProperty("i18n_skip", True)
        voice_box.addWidget(self.voice_check_title)
        self.voice_check_details = QLabel()
        self.voice_check_details.setObjectName("Muted")
        self.voice_check_details.setWordWrap(True)
        self.voice_check_details.setProperty("i18n_skip", True)
        voice_box.addWidget(self.voice_check_details)
        self.voice_check_button = QPushButton("Проверить голос")
        self.voice_check_button.setObjectName("Primary")
        set_button_icon(self.voice_check_button, "volume-2", role="white")
        self.voice_check_button.clicked.connect(self._start_voice_check)
        voice_box.addWidget(self.voice_check_button)
        layout.addWidget(voice_frame)
        self._render_voice_check()
        layout.addStretch()
        self.pages.addWidget(page)

    def _startup_ai_checks(self):
        if self._closed:
            return
        self._report_damaged_data()
        if not self._cloud_first_check_done:
            self._cloud_first_check_done = True
            self._start_cloud_check()
        self._start_local_ai_check()

    _LOCAL_AI_RECHECK_STATES = frozenset({"available", "success", "error"})

    def _start_local_ai_check(self, force=False):
        if self._closed or self._local_ai_probe_running:
            return
        config = dict(self.cfg)
        self._local_ai_probe_running = True
        self._render_local_ai_status()

        def local_check():
            """One tiny real reply from the selected GGUF model (isolated process)."""
            try:
                from luxai.local_ai_status import inspect_local_ai
                from luxai.local_models import resolve_model_path
                eligible = ServiceChecksMixin._LOCAL_AI_RECHECK_STATES if force else {"available"}
                if inspect_local_ai(config).state not in eligible:
                    return
                model = resolve_model_path(config.get("llm_model_path", ""))
                if model is None:
                    return
                from luxai.gguf_backend import IsolatedGGUF
                worker = IsolatedGGUF(str(model))
                self.local_ai_checked.emit()  # show «working» while it loads
                worker.create_chat_completion(
                    messages=[{"role": "user", "content": "Ответь одним словом: да"}],
                    max_tokens=4, temperature=0.0)
            except Exception:
                pass  # the status shows the failure; Jarvis keeps running
            finally:
                self._local_ai_probe_running = False
                if not self._closed:
                    try:
                        self.local_ai_checked.emit()
                    except RuntimeError:
                        pass

        threading.Thread(target=local_check, daemon=True, name="JarvisLocalAICheck").start()

    def _refresh_local_ai_status(self):
        monitor = getattr(self, "_local_ai_monitor", None)
        if monitor is not None:
            monitor.refresh()

    def _render_local_ai_status(self, state=None):
        from luxai.local_ai_status import LocalAIStatus, status_text
        monitor = getattr(self, "_local_ai_monitor", None)
        if monitor is None:
            return
        state = state or monitor.current
        can_recheck = state.state in self._LOCAL_AI_RECHECK_STATES
        self.local_ai_check_button.setEnabled(can_recheck and not self._local_ai_probe_running)
        if can_recheck and self._local_ai_probe_running:
            state = LocalAIStatus("working", state.signature)
        title, detail = status_text(state)
        self.local_ai_indicator.setText(tr(title))
        self.local_ai_details.setText(tr(detail))
        color = {"success": "#32b87a", "error": "#d86b68", "invalid_model": "#d86b68",
                 "disabled": "#98a3b4", "working": "#6f9df5"}.get(state.state, "#c6a35f")
        self.local_ai_indicator.setStyleSheet(f"color:{color};font-size:15px;font-weight:650;")

    def _cloud_signature(self):
        """Bind a status to exactly the stored key, provider, model and endpoint."""
        cfg = self.cfg
        provider = cfg.get("online_provider", "openai")
        if provider not in PROVIDERS:
            return None
        key = get_api_key(provider)
        if not key:
            return None
        canonical = "|".join((
            provider, str(cfg.get("online_model", "")),
            str(cfg.get("online_custom_url", "")),
            key, str(bool(cfg.get("online_agent_enabled", False))),
        ))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _update_cloud_indicator(self):
        if not hasattr(self, "cloud_indicator"):
            return
        provider = self.cfg.get("online_provider", "openai")
        name = PROVIDERS.get(provider, {}).get("label", provider)
        signature = self._cloud_signature()
        storage = key_storage_status(provider) if provider in PROVIDERS else "missing"
        if not self.cfg.get("online_agent_enabled", False):
            state = "disabled"
        elif not signature:
            state = "missing"
        elif self._cloud_probe_running and signature == self._cloud_probe_signature:
            state = "checking"
        elif self._cloud_verified_signature == signature:
            state = "online"
        elif self._cloud_probe_failed and signature == self._cloud_probe_signature:
            state = "offline"
        else:
            state = "unchecked"
        detail = ""
        if state == "missing" and storage == "unreadable":
            detail = {
                "ru": "Сохранённый ключ не читается в текущей учётной записи Windows.",
                "en": "The saved key cannot be decrypted by this Windows user.",
                "ro": "Cheia salvată nu poate fi decriptată de acest utilizator Windows.",
            }.get(get_ui_language(), "Saved key unreadable.")
        if state == "offline":
            detail = self._cloud_probe_message
        title, body, color = cloud_status_text(state, name, get_ui_language(), detail)
        self.cloud_indicator.setText(title)
        self.cloud_indicator.setStyleSheet(f"color:{color};font-size:15px;font-weight:650;")
        self.cloud_details.setText(body)
        self.cloud_check_button.setEnabled(state not in ("disabled", "missing") and not self._cloud_probe_running)

    def _start_cloud_check(self, force=False):
        if self._closed or self._cloud_probe_running:
            return
        signature = self._cloud_signature()
        if not self.cfg.get("online_agent_enabled", False) or not signature:
            self._update_cloud_indicator()
            return
        if not force and self._cloud_verified_signature == signature:
            return
        provider = self.cfg.get("online_provider", "openai")
        key = get_api_key(provider)
        settings = dict(self.cfg)
        self._cloud_probe_signature = signature
        self._cloud_probe_failed = False
        self._cloud_probe_running = True
        self._update_cloud_indicator()
        threading.Thread(
            target=self._cloud_check_worker,
            args=(provider, signature, settings, key),
            name="JarvisCloudHealth", daemon=True,
        ).start()

    def _cloud_check_worker(self, provider, signature, settings, key):
        try:
            valid, message, model = check_api_key_detailed(settings, key)
        except Exception:
            valid, message, model = False, "Ошибка подключения к облачному API.", None
        if not self._closed:
            try:
                self.cloud_check_result.emit(provider, signature, valid, message, model)
            except RuntimeError:
                pass

    def _on_cloud_check_result(self, provider, signature, valid, message, model=None):
        self._cloud_probe_running = False
        if self._closed or signature != self._cloud_signature() or (
            provider != self.cfg.get("online_provider")
        ):
            self._update_cloud_indicator()
            return
        if valid and model and model != self.cfg.get("online_model"):
            # The verifier may select another accessible Gemini model. Persist
            # that exact model before claiming the configured connection works.
            # Never replace a newer Settings draft with an older worker result.
            panel = self.settings_panel
            stored_key = get_api_key(provider)
            draft_key = panel.api_key_entry.text().strip() or stored_key
            if (_api_connection_signature(panel.collect(), draft_key)
                    != _api_connection_signature(self.cfg, stored_key)):
                self._update_cloud_indicator()
                return
            panel.online_model.setText(model)
            if self.apply_settings() is False:
                self._update_cloud_indicator()
                return
            signature = self._cloud_signature()
            self._cloud_probe_signature = signature
        if valid:
            self.online_planner.reset_connection_state()
            self._cloud_verified_signature = signature
            self._cloud_probe_failed = False
        else:
            self._cloud_verified_signature = None
            self._cloud_probe_failed = True
            self._cloud_probe_message = message
        self._update_cloud_indicator()

    def test_online_api(self):
        """Verify the API; save provider, model and key only after test success."""
        if self._api_test_running or self._closed:
            return
        settings = self.settings_panel.collect()
        provider = settings.get("online_provider", "openai")
        if provider not in PROVIDERS:
            self.settings_panel.show_test_result("Выберите поставщика API.", False)
            return
        # Do not persist a failed/unverified key. A successful test may
        # save it automatically for use in the next app session.
        key = self.settings_panel.api_key_entry.text().strip() or get_api_key(provider)
        if not key:
            message = "Введите новый API-ключ или сохраните его перед проверкой."
            self.settings_panel.show_test_result(message, False)
            self.mic_status.setText(message)
            return
        self._api_test_running = True
        self._api_test_requested_model = settings.get("online_model")
        self._api_test_requested_key = key
        self._api_test_requested_signature = _api_connection_signature(settings, key)
        self.settings_panel.set_test_busy(True)
        self.mic_status.setText(tr("Проверяю подключение к API…"))
        threading.Thread(
            target=self._test_online_thread,
            args=(provider, settings, key),
            name="JarvisApiTest",
            daemon=True,
        ).start()

    def _test_online_thread(self, provider, settings, key):
        try:
            valid, message, suggested_model = check_api_key_detailed(settings, key)
        except Exception:
            valid, message, suggested_model = (
                False, "Ошибка проверки API. Проверьте настройки и подключение.", None,
            )
        if not self._closed:
            try:
                self.api_test_result.emit(provider, valid, message, suggested_model)
            except RuntimeError:
                pass

    def _on_api_test_result(self, provider, valid, message, suggested_model):
        self._api_test_running = False
        self._on_activity_status("")
        requested_signature = self._api_test_requested_signature
        self._api_test_requested_signature = None
        self._api_test_requested_key = None
        self._api_test_requested_model = None
        if self._closed or not hasattr(self, "settings_panel"):
            return
        panel = self.settings_panel
        panel.set_test_busy(False)
        current_key = panel.api_key_entry.text().strip() or get_api_key(provider)
        # Bind both success and failure to the complete request. In particular,
        # a successful old endpoint/key cannot certify a newly edited model.
        if (panel.online_provider.currentData() != provider or
                requested_signature != _api_connection_signature(panel.collect(), current_key)):
            panel.show_test_result(
                "Настройки API изменились во время проверки. Проверьте подключение повторно.", False
            )
            return
        if valid and suggested_model and suggested_model != panel.online_model.text().strip():
            panel.online_model.setText(suggested_model)
        if valid:
            if self.apply_settings(allow_api_key=True) is False:
                panel.show_test_result(
                    "Проверка прошла, но ключ НЕ удалось сохранить. Повторите сохранение.",
                    False,
                )
                return
            self._cloud_verified_signature = self._cloud_signature()
            self.online_planner.reset_connection_state()
            self._cloud_probe_failed = False
            self._cloud_first_check_done = True
            self._update_cloud_indicator()
            message += {
                "ru": " Ключ и настройки сохранены.",
                "en": " Key and settings saved.",
                "ro": " Cheia și setările au fost salvate.",
            }.get(get_ui_language(), " Key and settings saved.")
        elif (_api_connection_signature(self.cfg, get_api_key(provider))
              == requested_signature):
            # A failed draft does not invalidate a different stored key, but a
            # failed recheck of the stored connection must clear its old green.
            self._cloud_verified_signature = None
            self._cloud_probe_signature = self._cloud_signature()
            self._cloud_probe_failed = True
            self._cloud_probe_message = message
            self._update_cloud_indicator()
        panel.show_test_result(message, valid)
        self.mic_status.setText(message)

    def preview_voice(self):
        panel = self.settings_panel
        fish = panel.voice_engine.currentData() == "fish"
        if fish and not panel.prepare_fish_preview():
            self.mic_status.setText(tr("Введите ссылку на голос Fish Audio или его ID из 32 символов."))
            return
        if self.save_settings() is False:
            return
        if fish and not get_api_key("fish"):
            message = tr("Добавьте API-ключ Fish Audio в настройках синтеза речи.")
            panel.fish_key_status.setText(message)
            self.mic_status.setText(message)
            return
        example, language = self._voice_example(fish)
        status = {
            "ru": "Загружаю голос при необходимости и воспроизвожу пример…",
            "en": "Downloading the voice if needed and playing a sample…",
            "ro": "Descarc vocea dacă este necesar și redau un exemplu…",
        }
        self.mic_status.setText(tr("Создаю пример голоса через Fish Audio…") if fish else status[language])
        self._queue_speech(example, language)

    def _voice_example(self, fish):
        from luxai.voice_presets import VOICE_PRESETS
        language = self.cfg.get("language", "ru")
        chosen_voice = self.cfg.get("voice_id", "") if not fish else ""
        for voice_language, preset in VOICE_PRESETS.items():
            if preset["id"] == chosen_voice:
                language = voice_language
                break
        if language not in ("ru", "ro", "en"):
            language = "ru"
        if fish:
            language = reply_language(self.cfg)
        example = {
            "ru": "Здравствуйте. Я Джарвис, ваш голосовой помощник.",
            "en": "Hello. I am Jarvis, your voice assistant.",
            "ro": "Salut. Sunt Jarvis, asistentul tău vocal.",
        }[language]
        return example, language

    _VOICE_CHECK_STATES: ClassVar[dict] = {
        "idle": ("Голос не проверен", "Воспроизведите короткий пример выбранным голосом.", "#c6a35f"),
        "checking": ("Проверка голоса…", "Готовлю и воспроизвожу пример.", "#6f9df5"),
        "success": ("Пример воспроизведён", "Если звука не слышно, проверьте устройство вывода Windows.", "#32b87a"),
        "failed": ("Не удалось воспроизвести голос", "Проверьте голос в настройках синтеза речи и устройство вывода.", "#d86b68"),
        "missing_key": ("Нет ключа Fish Audio", "Добавьте ключ в настройках синтеза речи.", "#c6a35f"),
        "muted": ("Громкость голоса 0%", "Увеличьте громкость голоса в Jarvis и повторите проверку.", "#c6a35f"),
        "busy": ("Очередь озвучивания заполнена", "Повторите проверку после текущих ответов.", "#c6a35f"),
        "cancelled": ("Проверка голоса отменена", "Проверку можно запустить снова.", "#98a3b4"),
    }

    def _render_voice_check(self):
        if not hasattr(self, "voice_check_title"):
            return
        title, detail, color = self._VOICE_CHECK_STATES[self._voice_check_state]
        self.voice_check_title.setText(tr(title))
        self.voice_check_title.setStyleSheet(f"color:{color};font-size:15px;font-weight:650;")
        self.voice_check_details.setText(tr(detail))
        self.voice_check_button.setEnabled(self._voice_check_state != "checking")

    def _start_voice_check(self):
        if self._closed or self._voice_check_token is not None:
            return
        fish = self.cfg.get("voice_engine") == "fish"
        if self.cfg.get("voice_volume", 80) == 0:
            self._voice_check_state = "muted"
        elif fish and not get_api_key("fish"):
            self._voice_check_state = "missing_key"
        else:
            example, language = self._voice_example(fish)
            token = object()
            self._voice_check_token = token
            try:
                self._speech_queue.put_nowait((example, language, self._speech_generation, token))
            except queue.Full:
                self._voice_check_token = None
                self._voice_check_state = "busy"
            else:
                self._voice_check_state = "checking"
        self._render_voice_check()

    def _on_voice_check_played(self, token, played):
        if self._closed or token is not self._voice_check_token:
            return
        self._voice_check_token = None
        self._voice_check_state = {True: "success", False: "failed", None: "cancelled"}[played]
        self._render_voice_check()
