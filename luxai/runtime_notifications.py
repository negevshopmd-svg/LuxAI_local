"""Notification filtering, translation and spoken delivery."""
from __future__ import annotations

from typing import ClassVar
import datetime as _dt
import time

from PySide6.QtCore import QTimer

from luxai.runtime_common import _tr3
from luxai.runtime_desktop import foreground_is_fullscreen


class NotificationMixin:
    def _notifications_init(self):
        self._notif_ready.connect(self._on_notification_translated)
        from collections import deque
        self._notif_watcher = None
        self._notif_timer = QTimer(self)
        self._notif_timer.setInterval(2000)
        self._notif_timer.timeout.connect(self._poll_notifications_async)
        self._notif_items.connect(self._on_notif_items)
        from luxai.background import LatestWorker as _LatestWorker
        self._notif_reader = _LatestWorker("JarvisNotificationRead")
        self.notification_memory = deque(maxlen=20)  # composed texts, memory only
        self.missed_notifications = deque(maxlen=20)
        self._notif_session = 0  # audit 7 #9: turning the reader off drops translations still running
        self._notif_pending = []
        self.dnd_until = 0.0
        self.seen_notification_apps: set[str] = set()

    # -- notification reader --
    NOTIFICATION_SAMPLE: ClassVar[dict] = {
        "ru": "Telegram: Мама — Купи хлеба по дороге домой, пожалуйста. И молоко, если будет.",
        "en": "Telegram: Mom — Please grab some bread on the way home. And milk, if they have it.",
        "ro": "Telegram: Mama — Te rog, ia pâine în drum spre casă. Și lapte, dacă găsești.",
    }

    def _apply_notifications(self):
        from luxai.notifications import NotificationWatcher
        if not self.enabled("notification_reader"):
            self._notif_timer.stop()
            if self._notif_watcher is not None or self._notif_pending:
                self._notif_session += 1
            self._notif_watcher = None
            self._notif_pending = []
            return
        if self._notif_watcher is None:
            self._notif_watcher = NotificationWatcher(getattr(self, "notifications_db", None))
            self._notif_watcher.prime()  # never read what was already there
        # audit 7 #11: extensions_meta or its notification_apps may be null / another type in config.json
        meta = (getattr(self.host, "cfg", {}) or {}).get("extensions_meta")
        apps = meta.get("notification_apps") if isinstance(meta, dict) else None
        if isinstance(apps, (list, tuple)):
            self.seen_notification_apps.update(str(name)[:40] for name in apps[:100]
                                               if isinstance(name, str) and name)
        if not self._notif_timer.isActive():
            self._notif_timer.start()

    def _remember_app(self, app):
        if not app or app in self.seen_notification_apps:
            return
        self.seen_notification_apps.add(app)
        cfg = getattr(self.host, "cfg", None)
        if isinstance(cfg, dict):
            meta = cfg.get("extensions_meta")
            if not isinstance(meta, dict):
                meta = cfg["extensions_meta"] = {}
            meta["notification_apps"] = sorted(self.seen_notification_apps)[:100]
            if hasattr(self.host, "save_extensions_meta"):
                self.host.save_extensions_meta()
        self.notification_apps_changed.emit()

    def _silence_reason(self) -> str:
        from luxai import notifications as n
        settings = self.settings("notification_reader")
        cfg = getattr(self.host, "cfg", {}) or {}
        if n.computer_locked():
            return "locked"
        if time.time() < self.dnd_until:
            return "dnd"
        if settings.get("quiet_enabled") and n.in_quiet_hours(_dt.datetime.now().hour, int(settings.get("quiet_from", 23)),
                                                              int(settings.get("quiet_to", 8))):
            return "quiet_hours"
        if settings.get("silent_quiet_mode", True) and not cfg.get("tts_enabled", True):
            return "quiet_mode"
        if settings.get("silent_fullscreen", True) and foreground_is_fullscreen():
            return "fullscreen"
        if settings.get("silent_calls", True) and n.microphone_in_use_by_other_app():
            return "call"
        return ""

    def notification_texts(self, items) -> list[str]:
        """Compose (and group) a batch of {app, texts} into sentences."""
        from luxai import notifications as n
        settings = self.settings("notification_reader")
        rules = n.parse_rules(settings.get("app_rules", ""))
        options = dict(say_app=bool(settings.get("say_app", True)), mode=settings.get("read_mode", "text"),
                       skip_codes=bool(settings.get("skip_codes", True)), skip_links=bool(settings.get("skip_links", True)),
                       limit=int(settings.get("max_length", 140)), language=self.language)
        by_app: dict[str, list] = {}
        for item in items:
            self._remember_app(item["app"])
            if not item["texts"] or not n.app_allowed(item["app"], rules):
                continue
            by_app.setdefault(item["app"], []).append(item["texts"])
        result = []
        for app, entries in by_app.items():
            if len(entries) > 1 and settings.get("group", True):
                # audit 7 #7: the sender lines go through the same link / code filters as single messages
                senders = [n.clean_for_speech(texts[0], skip_codes=options["skip_codes"],
                                              skip_links=options["skip_links"], limit=60, language=self.language)
                           for texts in entries]
                result.append(n.group_message(app, senders, len(entries), self.language,
                                              say_app=options["say_app"]))
            else:
                result.extend(filter(None, (n.compose(app, texts, **options) for texts in entries)))
        return result

    def _poll_notifications_async(self):
        """Read the Windows notification database on a worker (audit 2 #27): a busy database can wait
        its 0.5 s there, never in the window. One read at a time; results come back as one batch."""
        watcher = self._notif_watcher
        if watcher is None:
            return

        def work():
            try:
                items = watcher.poll()
            except Exception:
                return
            self._worker_result("_notif_items", items or [], watcher)  # also empty: pending «missed» are flushed

        self._notif_reader.submit(work)

    def _on_notif_items(self, items, watcher):
        if watcher is not self._notif_watcher or getattr(self, "_stopping", False):
            return  # turned off (or restarted) meanwhile
        self._handle_notification_items(items)

    def _poll_notifications(self):
        if self._notif_watcher is None:
            return
        self._handle_notification_items(self._notif_watcher.poll())

    def _handle_notification_items(self, items):
        for value in self.notification_texts(items):
            if self.settings("notification_reader").get("translate", True) and self._notification_foreign(value):
                self._translate_notification(value)  # arrives later through _notif_ready
            else:
                self._accept_notification(value, flush=False)
        self._flush_notifications()

    def _split_app(self, value: str):
        for app in sorted(self.seen_notification_apps, key=len, reverse=True):
            if app and value.startswith(app + ": "):
                return app + ": ", value[len(app) + 2:]
        return "", value

    def _notification_foreign(self, value: str) -> bool:
        from luxai.translation import needs_translation
        _, body = self._split_app(value)
        return needs_translation(body, self.reading_target())

    def reading_target(self) -> str:
        from luxai.response_language import reply_language
        return reply_language(getattr(self.host, "cfg", {}) or {})

    def _translate_notification(self, value: str, *, wait: bool = False):
        prefix, body = self._split_app(value)
        target = self.reading_target()
        session = self._notif_session

        def work():
            translated = None
            try:
                from luxai.translation import translate_offline
                translated = translate_offline(body, target)
            except Exception:
                translated = None
            self._worker_result("_notif_ready", prefix + translated if translated else value, session)

        if wait:
            work()
        elif not self._translations.submit(work):
            self._worker_result("_notif_ready", value, session)  # the queue is full: read it untranslated rather than lose it

    def _on_notification_translated(self, value: str, session: int):
        """Audit 7 #9: a translation that finishes after the reader was turned off is dropped."""
        if session != self._notif_session or not self.enabled("notification_reader"):
            return
        if getattr(self, "_stopping", False):
            return
        self._accept_notification(value)

    def _accept_notification(self, value: str, flush: bool = True):
        self.notification_memory.append(value)
        self._notif_pending.append(value)
        if flush:
            self._flush_notifications()

    def _flush_notifications(self):
        from luxai.dictation import DICTATION_ACTIVE
        if not self._notif_pending:
            # A call that ended while nothing arrived still ends its episode: the NEXT call is told again
            # (audit 6 #9). The check runs only while an explained silence is open.
            if getattr(self, "_held_reason", "") and not self._silence_reason():
                self._held_reason = ""
            return
        if DICTATION_ACTIVE.is_set() or self.dictating:
            return  # wait for our turn
        settings = self.settings("notification_reader")
        reason = self._silence_reason()
        if reason or not settings.get("read_now", True):
            self.missed_notifications.extend(self._notif_pending)
            self._notif_pending = []
            self._explain_held_notifications(reason)
            return
        self._held_reason = ""
        pending, self._notif_pending = self._notif_pending, []
        for value in pending:
            self._speak_notification(value)

    def _explain_held_notifications(self, reason: str):
        """Say ONCE why notifications are kept instead of read (reported: «the plugin does not work» while a
        Discord voice channel held the microphone). Expected reasons (Jarvis quiet mode, locked PC, the user's
        own quiet hours or «don't disturb») stay silent; a call or a full-screen app are told, with the program."""
        if reason == getattr(self, "_held_reason", "") or reason not in ("call", "fullscreen"):
            self._held_reason = reason
            return
        self._held_reason = reason
        app = ""
        if reason == "call":
            from luxai.notifications import call_app
            app = call_app() or "?"
        texts = {
            "call": ("Не читаю уведомления, пока {app} использует микрофон (звонок). Скажите «что пришло», чтобы "
                     "услышать их, или выключите «Молчать во время звонка» в Расширениях → Озвучка уведомлений.",
                     "I'm not reading notifications while {app} uses the microphone (a call). Say “what came in” to "
                     "hear them, or turn off “Silent during calls” in Extensions → Notification reader.",
                     "Nu citesc notificările cât timp {app} folosește microfonul (apel). Spune „ce a venit” ca să le "
                     "auzi, sau oprește „Tăcere în timpul apelurilor” în Extensii → Citirea notificărilor."),
            "fullscreen": ("Не читаю уведомления, пока открыто полноэкранное приложение. Скажите «что пришло», "
                           "чтобы услышать их.",
                           "I'm not reading notifications while a full-screen app is open. Say “what came in” to hear them.",
                           "Nu citesc notificările cât timp o aplicație e pe tot ecranul. Spune „ce a venit” ca să le auzi."),
        }[reason]
        self._notify(_tr3(*texts, self.language).format(app=app))

    def _speak_notification(self, value):
        if hasattr(self.host, "_queue_speech"):
            from luxai.translation import text_language
            _, body = self._split_app(value)
            language = text_language(body)
            if language not in ("ru", "ro", "en"):
                language = self.reading_target()
            self.host._queue_speech(value, language)

    def repeat_last_notification(self):
        if self.notification_memory:
            self._speak_notification(self.notification_memory[-1])

    def _nw(self, key, **values):
        words = {
            "none": ("Новых уведомлений нет.", "No new notifications.", "Nu sunt notificări noi."),
            "no_last": ("Уведомлений ещё не было.", "There were no notifications yet.", "Încă nu au fost notificări."),
            "off": ("Хорошо, уведомления читать не буду. Спросите «что пришло», чтобы узнать пропущенное.",
                    "OK, I won't read notifications. Ask “what came in” to hear missed ones.",
                    "Bine, nu mai citesc notificările. Întreabă „ce a venit” ca să auzi ce ai ratat."),
            "on": ("Хорошо, буду читать новые уведомления.", "OK, I'll read new notifications.", "Bine, voi citi notificările noi."),
            "dnd": ("Хорошо, час не буду читать уведомления.", "OK, no notifications for an hour.",
                    "Bine, o oră nu citesc notificările."),
            "disabled": ("Озвучка уведомлений выключена. Включите её в Расширениях.",
                         "Notification reader is off. Turn it on in Extensions.",
                         "Citirea notificărilor e oprită. Pornește-o în Extensii."),
            "more": ("И ещё {n} — скажите «что пришло» ещё раз.", "And {n} more — say “what came in” again.",
                     "Și încă {n} — spune „ce a venit” din nou."),
        }[key]
        return _tr3(*words, self.language).format(**values)

    def handle_notification_request(self, text: str) -> str | None:
        from luxai.notifications import parse_voice_request
        request = parse_voice_request(text)
        if request is None:
            return None
        if not self.enabled("notification_reader"):
            return self._nw("disabled")
        if request == "missed":
            items = list(self.missed_notifications) + self._notif_pending
            self._notif_pending = []
            if not items:
                return self._nw("none")
            # audit 7 #10: only the five read now are consumed; the rest wait for the next «what came in»
            shown, rest = items[:5], items[5:]
            self.missed_notifications.clear()
            self.missed_notifications.extend(rest)
            return "\n".join(shown) + (("\n" + self._nw("more", n=len(rest))) if rest else "")
        if request == "last":
            return self.notification_memory[-1] if self.notification_memory else self._nw("no_last")
        if request == "dnd":
            self.dnd_until = time.time() + 3600
            return self._nw("dnd")
        enable = request == "on"
        updater = getattr(self.host, "update_extension_setting", None)
        if callable(updater):
            updater("notification_reader", "read_now", enable)
        else:
            self.state["notification_reader"]["settings"]["read_now"] = enable
        return self._nw("on" if enable else "off")
