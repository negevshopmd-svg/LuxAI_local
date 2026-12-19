"""Live caption audio, recognition, translation and overlay lifecycle."""
from __future__ import annotations

import re
import threading
import time

from PySide6.QtCore import QTimer

from luxai.runtime_common import _tr3


class CaptionsMixin:
    def _captions_init(self):
        self.captions_visible = False
        self._captions_bar = None
        self._captions_capture = None
        self._captions_engine = None
        self._captions_config = None
        self._captions_autostart_done = False
        self._cap_partial.connect(self._on_cap_partial)
        self._cap_partial_translated.connect(self._on_cap_partial_translated)
        self._cap_corrected.connect(self._on_cap_corrected)
        self._cap_engine_gen = 0
        self._cap_gap.connect(self._on_cap_gap)
        self._cap_engine_partial.connect(
            lambda text, gen: self._on_cap_partial(text) if gen == self._cap_engine_gen else None)
        self._cap_engine_final.connect(
            lambda text, gen: self._on_cap_final(text) if gen == self._cap_engine_gen else None)
        self._cap_engine_corrected.connect(
            lambda draft, precise, gen: self._on_cap_corrected(draft, precise) if gen == self._cap_engine_gen else None)
        self._cap_engine_corrected_many.connect(
            lambda drafts, lines, gen: self._on_cap_corrected_many(drafts, lines) if gen == self._cap_engine_gen else None)
        self._cap_notice.connect(self._on_cap_notice)
        self._caption_session_target = None
        self._cap_phrase = 0  # increases with every finished phrase: late draft translations are dropped
        self._cap_final.connect(self._on_cap_final)
        self._cap_translated.connect(self._on_cap_translated)
        self._cap_error.connect(self._on_cap_error)

    # -- live captions --
    def _captions_settings_key(self):
        settings = self.settings("live_captions")
        return (settings.get("language"), settings.get("source"), settings.get("quality"))

    def _migrate_caption_quality(self):
        """0.4.2y: «Fast and accurate» was the saved default for everyone; it becomes «Hybrid» once.
        A choice the user makes afterwards is never changed again."""
        cfg = getattr(self.host, "cfg", None)
        if not isinstance(cfg, dict):
            return
        meta = cfg.setdefault("extensions_meta", {})
        if meta.get("captions_hybrid_migrated"):
            return
        if getattr(self.host, "extensions_page", None) is None:
            return  # the page saves the change; without it, try again at the next start
        # Marked in memory: it is written with the next save of the settings (no config write at start-up
        # unless the setting really changes), so a «balanced» chosen later is kept.
        meta["captions_hybrid_migrated"] = True
        if self.settings("live_captions").get("quality") == "balanced" and hasattr(self.host, "update_extension_setting"):
            self.host.update_extension_setting("live_captions", "quality", "hybrid")

    def _apply_captions(self):
        if not getattr(self, "_caption_quality_checked", False):
            self._caption_quality_checked = True
            QTimer.singleShot(0, self._migrate_caption_quality)
        if not self.enabled("live_captions"):
            if self.captions_visible:
                self.hide_captions()
            if self._film_bridge is not None:
                self._stop_film()
            return
        if self.settings("live_captions").get("browser_films", True):
            self._start_film_bridge()
        elif self._film_bridge is not None:
            self._stop_film()
        if not self._captions_autostart_done:
            self._captions_autostart_done = True
            if self.settings("live_captions").get("show_on_start") and not self.captions_visible:
                QTimer.singleShot(1500, self.show_captions)
                return
        if self.captions_visible:
            self._configure_bar()
            if self._captions_config != self._captions_settings_key():
                self._start_caption_audio()  # language or source changed
            if self.settings("live_captions").get("browser_films", True):
                self._start_film_bridge()
            elif self._film_bridge is not None:
                self._stop_film()

    def _configure_bar(self):
        settings = self.settings("live_captions")
        if self._captions_bar is None:
            return
        try:
            lines = int(settings.get("lines", "2"))
        except (TypeError, ValueError):
            lines = 2
        self._captions_bar.configure(
            font_size=settings.get("font_size", 26), opacity=int(settings.get("opacity", 72)) / 100, lines=lines,
            show_original=bool(settings.get("show_original", True)) or not (
                self._caption_session_target or settings.get("translate")))

    def _on_cap_gap(self, seconds, generation):
        if generation == self._cap_engine_gen and self._captions_bar is not None:
            self._captions_bar.show_gap(self._captions_words("gap", seconds=f"{seconds:.2f}"))

    def _captions_words(self, key: str, **values) -> str:
        words = {
            "listening": ("Слушаю звук компьютера…", "Listening to the PC sound…", "Ascult sunetul PC-ului…"),
            "listening_app": ("Слушаю {app}…", "Listening to {app}…", "Ascult {app}…"),
            "no_app": ("{app} сейчас не запущен — слушаю весь звук.", "{app} is not running — listening to all sound.",
                       "{app} nu rulează — ascult tot sunetul."),
            "error": ("Субтитры: {error}", "Captions: {error}", "Subtitrări: {error}"),
            "gap": ("Распознавание отстаёт. Пропущено аудио за сеанс — {seconds} с.",
                    "Recognition is falling behind. Audio skipped this session — {seconds} s.",
                    "Recunoașterea a rămas în urmă. Audio omis în această sesiune — {seconds} s."),
            "shown": ("Показал субтитры.", "Captions are on.", "Am afișat subtitrările."),
            "hidden": ("Скрыл субтитры.", "Captions are off.", "Am ascuns subtitrările."),
        }[key]
        index = {"ru": 0, "en": 1, "ro": 2}.get(self.language, 0)
        return words[index].format(**values)

    def show_captions(self):
        from luxai.live_captions import CaptionBar
        if not self.enabled("live_captions"):
            # «Показать субтитры» turns the plugin on, as in Luxify.
            if hasattr(self.host, "set_extension_enabled"):
                self.host.set_extension_enabled("live_captions", True)
            else:
                self.state.setdefault("live_captions", {"enabled": False, "settings": {}})["enabled"] = True
        if self._captions_bar is None:
            bar = CaptionBar()
            bar.closed_by_user.connect(self.hide_captions)
            bar.moved.connect(self._save_captions_position)
            self._captions_bar = bar
        self._configure_bar()
        cfg = getattr(self.host, "cfg", None)
        saved = (cfg.get("extensions_meta", {}) if isinstance(cfg, dict) else {}).get("captions_position")
        self._captions_bar.place(saved)
        self._captions_bar.show()
        self.captions_visible = True
        self._start_caption_audio()
        self._start_film_bridge()
        QTimer.singleShot(1500, self._offer_browser_extension)
        if self._caption_session_target or self.settings("live_captions").get("translate"):
            from luxai import offline_translate
            offline_translate.download_in_background()  # once, ≈640 MB; the original until then
            if offline_translate.installed():  # load it now so the first phrase is not late
                threading.Thread(target=offline_translate.get, daemon=True, name="JarvisTranslatorLoad").start()
        self.captions_changed.emit(True)
        return self._captions_words("shown")

    def hide_captions(self):
        self._caption_session_target = None
        self._stop_film(keep_bridge=self.enabled("live_captions"))
        self._stop_caption_audio()
        bar, self._captions_bar = self._captions_bar, None
        if bar is not None:
            try:
                bar.close()
                bar.deleteLater()
            except RuntimeError:
                pass
        was = self.captions_visible
        self.captions_visible = False
        if was:
            self.captions_changed.emit(False)
        return self._captions_words("hidden")

    def toggle_captions(self):
        return self.hide_captions() if self.captions_visible else self.show_captions()

    def reset_captions_position(self):
        cfg = getattr(self.host, "cfg", None)
        if isinstance(cfg, dict):
            cfg.setdefault("extensions_meta", {}).pop("captions_position", None)
            if hasattr(self.host, "save_extensions_meta"):
                self.host.save_extensions_meta()
        if self._captions_bar is not None:
            self._captions_bar.place(None)

    def _save_captions_position(self, x: int, y: int):
        cfg = getattr(self.host, "cfg", None)
        if isinstance(cfg, dict):
            cfg.setdefault("extensions_meta", {})["captions_position"] = [int(x), int(y)]
            if hasattr(self.host, "save_extensions_meta"):
                self.host.save_extensions_meta()

    def _caption_language(self):
        """None = detect what is spoken (a video's language is not the voice-command one)."""
        language = self.settings("live_captions").get("language", "auto")
        return language if language in ("ru", "en", "ro") else None

    def _captions_translate_only(self) -> bool:
        settings = self.settings("live_captions")
        return not settings.get("show_original", False) and self._caption_target() is not None

    def _caption_source(self, text):
        """A known language takes priority, including Ukrainian and short answers."""
        from luxai import offline_translate as ot
        spoken = self._caption_language() or getattr(self._captions_engine, "detected", None)
        return ot.source_code(spoken) or ot.source_language(text)

    def _start_caption_audio(self):
        from luxai import dictation
        from luxai.live_captions import CaptionEngine
        from luxai.loopback_audio import LoopbackCapture, app_pid
        self._stop_caption_audio()
        settings = self.settings("live_captions")
        self._captions_config = self._captions_settings_key()
        cfg = dict(getattr(self.host, "cfg", {}) or {})
        provider = getattr(self.host, "dictation_model", None)

        quality = settings.get("quality", "hybrid")

        language = self._caption_language()

        def model():
            from luxai.live_captions import QUALITY_MODELS, caption_model, hybrid_draft_model
            if quality == "hybrid":
                return caption_model(hybrid_draft_model(language), threads=6)
            if quality in QUALITY_MODELS:
                return caption_model(QUALITY_MODELS[quality])
            loaded = provider() if callable(provider) else None
            return loaded or dictation.load_model(cfg.get("whisper_model_path") or cfg.get("whisper_model") or "small")

        def precise():
            from luxai.live_captions import caption_model, hybrid_precise_model
            return caption_model(hybrid_precise_model(language), threads=8)

        hybrid = quality == "hybrid"
        self._cap_engine_gen += 1
        gen = self._cap_engine_gen
        engine = CaptionEngine(model, language, lambda text: self._worker_result("_cap_engine_partial", text, gen),
                               lambda text: self._worker_result("_cap_engine_final", text, gen),
                               on_gap=lambda seconds: self._worker_result("_cap_gap", seconds, gen),
                               on_error=self._worker_callback("_cap_error"), precise_provider=precise if hybrid else None,
                               on_correct=(lambda draft, text: self._worker_result("_cap_engine_corrected", draft, text, gen))
                               if hybrid else None,
                               on_correct_many=(lambda drafts, lines: self._worker_result("_cap_engine_corrected_many",
                                   list(drafts), list(lines), gen)) if hybrid else None)
        self._cap_phrase += 1
        source = str(settings.get("source") or "")
        pid = app_pid(source) if source else 0
        if self._captions_bar is not None:
            app = source.removesuffix(".exe")
            if source and not pid:
                self._captions_bar.placeholder = self._captions_words("no_app", app=app)
            else:
                self._captions_bar.placeholder = self._captions_words("listening_app" if pid else "listening", app=app)
            self._captions_bar.show_text()
        from luxai.voices import barge_in_ready as jarvis_speaking
        import numpy as _np
        mute = {"until": 0.0}

        def feed(chunk):
            # Jarvis's own voice never gets into the captions (plus a short tail).
            if jarvis_speaking.is_set():
                mute["until"] = time.monotonic() + 0.5
            if time.monotonic() < mute["until"]:
                chunk = _np.zeros_like(chunk)
            engine.feed(chunk)

        capture = LoopbackCapture(feed, app_pid=pid, on_error=self._worker_callback("_cap_error"), app_name=source,
                                  on_notice=self._worker_callback("_cap_notice"))
        self._captions_engine = engine.start()
        self._captions_capture = capture.start()

    def _stop_caption_audio(self):
        self._cap_last_draft = ("", "")
        self._cap_phrase += 1
        self._cap_engine_gen += 1  # late lines of the stopped engine are dropped (audit 7 #37)
        capture, self._captions_capture = self._captions_capture, None
        engine, self._captions_engine = self._captions_engine, None
        if capture is not None:
            threading.Thread(target=capture.stop, daemon=True).start()
        if engine is not None:
            engine.stop()

    def _on_cap_partial(self, text: str):
        if self._captions_bar is None or self._film_active:
            return
        # «Only the translation»: the growing original is not shown.
        self._cap_draft_text = text
        hide = text and self._captions_translate_only() and self._caption_source(text) != self._caption_target()
        self._captions_bar.set_partial("" if hide else text)
        if text and self.settings("live_captions").get("quality", "hybrid") == "hybrid":
            self._translate_caption_draft(text)

    def _caption_target(self) -> str | None:
        """The translation language when captions are translated, else None."""
        settings = self.settings("live_captions")
        from luxai import offline_translate
        if not (self._caption_session_target or settings.get("translate")) or not offline_translate.installed():
            return None
        target = self._caption_session_target or settings.get("translate_to", "app")
        if target not in ("ru", "en", "ro"):
            from luxai.response_language import reply_language
            target = reply_language(getattr(self.host, "cfg", {}) or {})
        return target

    def _translate_caption_draft(self, text: str):
        """Hybrid: the growing draft is translated too, so the translation appears ~1 s after the words.

        One worker, only the NEWEST draft waits (older ones are skipped); a draft translation that
        comes back after its phrase was finished is ignored (the final translation replaces it).
        """
        target = self._caption_target()
        if target is None:
            return
        source = self._caption_source(text)
        if not source or source == target:
            return
        phrase = self._cap_phrase
        if getattr(self, "_cap_draft_worker", None) is None:
            from luxai.background import LatestWorker
            self._cap_draft_worker = LatestWorker("JarvisCaptionDraftTranslate")

        def work():
            if phrase != self._cap_phrase:
                return  # the phrase finished while this draft waited
            from luxai.translation import translate_offline
            try:
                translated = translate_offline(text, target, source)
            except Exception:
                translated = None
            if translated:
                self._worker_result("_cap_partial_translated", text, translated, phrase)

        self._cap_draft_worker.submit(work)

    def _on_cap_corrected(self, draft: str, precise: str):
        """Hybrid: the precise model finished a line — replace the draft and translate it again."""
        bar = self._captions_bar
        if bar is None or self._film_active:
            return
        if not draft:  # a phrase only the precise model could read: a new line
            self._on_cap_final(precise)
            return
        target = self._caption_target()
        source = self._caption_source(precise)
        translate = target is not None and bool(source) and source != target
        if bar.correct_line(draft, precise, pending=translate) and translate:
            self._queue_caption_translation(precise, target, source)

    def _on_cap_corrected_many(self, drafts, lines):
        """Hybrid (0.4.3w): one precise pass corrected several draft lines at once — its sentences replace them,
        and each new sentence is translated."""
        bar = self._captions_bar
        if bar is None or self._film_active or not lines:
            return
        target = self._caption_target()
        sources = [self._caption_source(line) for line in lines]
        translate = target is not None and any(source and source != target for source in sources)
        if not bar.replace_lines(list(drafts), list(lines), pending=translate) or not translate:
            return
        for line, source in zip(lines, sources):
            if source and source != target:
                self._queue_caption_translation(line, target, source)
            else:
                bar.set_translation(line, "")

    def _on_cap_partial_translated(self, text: str, translated: str, phrase: int):
        if getattr(self, "_cap_draft_text", text) != text:
            return  # a newer partial already replaced this draft
        if phrase == self._cap_phrase:
            self._cap_last_draft = (text, translated)  # a final line with the same text reuses it
        if self._captions_bar is None or self._film_active or phrase != self._cap_phrase:
            return
        self._captions_bar.set_partial("" if self._captions_translate_only() else text, translated)

    def _on_cap_final(self, text: str):
        self._cap_phrase += 1  # a draft translation still on its way is dropped
        last_draft, self._cap_last_draft = getattr(self, "_cap_last_draft", ("", "")), ("", "")
        if self._captions_bar is None or self._film_active:
            return
        self._captions_bar.partial_translation = ""  # the final line replaces the draft
        if last_draft[0] == text and last_draft[1]:
            self._captions_bar.add_final(text, last_draft[1])  # already translated as a draft: no wait
            return
        target = self._caption_target()
        source = self._caption_source(text) if target else None
        if not source or source == target:
            self._captions_bar.add_final(text)
            return
        self._captions_bar.add_final(text, pending=True)
        self._queue_caption_translation(text, target, source)

    def _queue_caption_translation(self, text: str, target: str, source: str = ""):
        """One translation at a time, newest first; a failed one shows the original.

        The offline translator takes ≈0.5 s a phrase; when speech comes faster,
        older waiting phrases show their original so the bar never lags behind.
        """
        import queue as _queue
        if getattr(self, "_cap_translate_queue", None) is None:
            self._cap_translate_queue = _queue.Queue()

            def worker():
                while True:
                    item = self._cap_translate_queue.get()
                    if item is None:
                        return
                    # Too many waiting: the older ones show their original right away.
                    while self._cap_translate_queue.qsize() > 1:
                        stale = self._cap_translate_queue.get()
                        if stale is None:
                            return
                        if item[3] == self._cap_engine_gen and not self._film_active:
                            self._worker_result("_cap_translated", item[0], "")
                        item = stale
                    original, language, spoken, gen = item
                    if gen != self._cap_engine_gen or self._film_active:
                        continue
                    from luxai.translation import translate_offline
                    try:
                        translated = translate_offline(original, language, spoken)
                    except Exception:
                        translated = None
                    if gen == self._cap_engine_gen and not self._film_active:
                        self._worker_result("_cap_translated", original, translated or "")  # "" = show the original

            threading.Thread(target=worker, daemon=True, name="JarvisCaptionTranslate").start()
        self._cap_translate_queue.put((text, target, source, self._cap_engine_gen))

    def _on_cap_translated(self, original: str, translated: str):
        if self._captions_bar is not None and not self._film_active:
            self._captions_bar.set_translation(original, translated)

    def _on_cap_notice(self, kind: str):
        """The capture reopened by itself after a Windows audio error (it keeps going)."""
        bar = self._captions_bar
        if bar is None:
            return
        if kind == "system":
            bar.placeholder = _tr3("Звук программы недоступен — слушаю весь звук компьютера.",
                                   "The program's sound is unavailable — listening to all PC sound.",
                                   "Sunetul programului nu e disponibil — ascult tot sunetul PC-ului.", self.language)
        elif kind == "app":  # the chosen program started (or came back): only its sound now (audit 4 #8)
            source = str(self.settings("live_captions").get("source") or "")
            bar.placeholder = self._captions_words("listening_app", app=source.removesuffix(".exe"))
        else:
            bar.placeholder = self._captions_words("listening")
        bar.show_text()

    def _on_cap_error(self, error: str):
        if self._captions_bar is not None:
            self._captions_bar.placeholder = self._captions_words("error", error=error[:160])
            self._captions_bar.show_text()

    def handle_captions_request(self, text: str) -> str | None:
        from luxai.chat_translate import caption_request
        target = caption_request(text)
        if target:
            self._caption_session_target = target
            return self.show_captions()
        phrase = " ".join(str(text or "").casefold().replace("ё", "е").split()).strip(" .!?")
        phrase = re.sub(r"^(?:джарвис|жарвис|jarvis)[,\s]+", "", phrase)
        show = re.fullmatch(r"(?:покажи|включи|запусти|открой)\s+(?:живые\s+)?субтитры"
                            r"|(?:show|turn\s+on|enable)\s+(?:the\s+)?(?:live\s+)?captions"
                            r"|(?:arat[ăa]|porne[șs]te|activeaz[ăa])\s+subtitr[ăa]rile(?:\s+live)?", phrase)
        hide = re.fullmatch(r"(?:скрой|спрячь|выключи|убери|закрой)\s+(?:живые\s+)?субтитры"
                            r"|(?:hide|turn\s+off|disable)\s+(?:the\s+)?(?:live\s+)?captions"
                            r"|(?:ascunde|opre[șs]te|dezactiveaz[ăa])\s+subtitr[ăa]rile(?:\s+live)?", phrase)
        if show:
            return self.show_captions()
        if hide:
            return self.hide_captions()
        return None
