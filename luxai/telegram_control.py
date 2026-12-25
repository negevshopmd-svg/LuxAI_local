"""PC Control: run saved Jarvis commands from the user's own Telegram bot.

Security model
- The bot token lives in Windows DPAPI storage (``secure_keys``, provider
  "telegram"), never in config.json or logs.
- Only the configured owner Telegram ID can run anything. Before an owner
  is set, the bot only tells a sender their own ID; it executes nothing.
- Buttons run only *saved, enabled* commands from the command editor. Free text
  is first matched against their phrases/titles; since 0.4.4g other text from
  the owner goes to Jarvis as if typed in its chat (setting "free_text", on by
  default): fast commands, then the AI. Supported PC prompts also appear in the private chat.
- Updates queued before the bot started are skipped, so old messages never
  replay commands. Commands marked "ask before run" are confirmed with
  buttons or a direct answer. Each subsequent action asks separately when required.
- Network traffic goes only to https://api.telegram.org (no redirects).
"""
from __future__ import annotations

import json
import queue
import socket
import secrets
import re
import threading
import time
import urllib.error
import urllib.request

API = "https://api.telegram.org/bot{token}/{method}"
TOKEN_RE = re.compile(r"^\d{5,12}:[A-Za-z0-9_-]{30,60}$")
DEFAULT_FOLDER = {"ru": "Команды по умолчанию", "en": "Default commands", "ro": "Comenzi implicite"}

T = {
    "screen": ("📸 Снимок экрана", "📸 Screenshot", "📸 Captură de ecran"),
    "screen_off": ("На ПК откройте Расширения → PC Control → Меню в Telegram и включите «Снимки экрана». Затем отправьте /screenshot.",
                   "On your PC, open Extensions → PC Control → Telegram menu and enable Screenshots. Then send /screenshot.",
                   "Pe PC, deschide Extensii → PC Control → Meniul în Telegram și activează „Capturi de ecran”. Apoi trimite /screenshot."),
    "screen_locked": ("Экран недоступен. Разблокируйте компьютер и повторите запрос.",
                      "Screen unavailable. Unlock the PC and try again.",
                      "Ecran indisponibil. Deblochează calculatorul și încearcă din nou."),
    "screen_stale": ("Запрос устарел. Повторите /screenshot.", "Request expired. Send /screenshot again.",
                     "Cererea a expirat. Trimite din nou /screenshot."),
    "screen_failed": ("Не удалось сделать снимок экрана.", "Could not capture the screen.", "Nu am putut face captura de ecran."),
    "screen_unknown": ("Telegram не подтвердил доставку снимка. Автоматического повтора не будет.",
                       "Telegram did not confirm photo delivery. There will be no automatic retry.",
                       "Telegram nu a confirmat livrarea capturii. Nu o retrimit automat."),
    "screen_sending": ("Отправляю снимок основного экрана владельцу в Telegram.",
                       "Sending a screenshot of the primary display to the owner on Telegram.",
                       "Trimit proprietarului o captură a ecranului principal prin Telegram."),
    "menu": ("Главное меню", "Main menu", "Meniul principal"),
    "refresh": ("🔄 Обновить", "🔄 Refresh", "🔄 Reîmprospătează"),
    "back": ("‹ Назад", "‹ Back", "‹ Înapoi"),
    "ambiguous": ("Несколько команд с таким названием. Выберите команду в нужной папке.",
                  "Several commands have this name. Choose one in its folder.",
                  "Mai multe comenzi au același nume. Alege comanda din dosarul dorit."),
    "folder": ("Папка: {name}", "Folder: {name}", "Dosar: {name}"),
    "empty": ("Здесь пока нет команд.", "No commands here yet.", "Încă nu sunt comenzi aici."),
    "not_found": ("Команда не найдена. Выберите в меню:", "Command not found. Pick one from the menu:",
                  "Comanda nu a fost găsită. Alege din meniu:"),
    "your_id": ("Ваш Telegram ID: {id}\nВпишите его в Jarvis → Расширения → PC Control → «Telegram ID владельца» и сохраните.",
                "Your Telegram ID: {id}\nEnter it in Jarvis → Extensions → PC Control → “Owner Telegram ID” and save.",
                "ID-ul tău Telegram: {id}\nIntrodu-l în Jarvis → Extensii → PC Control → „ID Telegram proprietar” și salvează."),
    "question": ("Подтвердите действие", "Confirm action", "Confirmă acțiunea"),
    "reply": ("Ответьте «да» или «нет» в течение {seconds} с.", "Reply yes or no within {seconds} s.",
              "Răspunde cu „da” sau „nu” în {seconds} s."),
    "allow": ("✅ Да", "✅ Yes", "✅ Da"),
    "deny": ("❌ Нет", "❌ No", "❌ Nu"),
    "approved": ("Подтверждено.", "Confirmed.", "Confirmat."),
    "expired": ("Время истекло. Действие отменено.", "Time expired. Action cancelled.", "Timpul a expirat. Acțiune anulată."),
    "no_question": ("Нет активного запроса на подтверждение.", "No confirmation is pending.", "Nu există nicio confirmare în așteptare."),
    "wrong_question": ("Используйте кнопки под последним вопросом.", "Use the buttons on the latest question.",
                       "Folosește butoanele de la ultima întrebare."),
    "answer_first": ("Сначала ответьте на вопрос выше: «да» или «нет».", "Answer the question above first with yes or no.",
                     "Răspunde mai întâi la întrebarea de mai sus cu „da” sau „nu”."),
    "pc_only": ("Это действие нужно подтвердить на компьютере.", "Confirm this action on the PC.",
                "Această acțiune necesită confirmare pe calculator."),
    "sleep_pc": ("Перевести компьютер в спящий режим?", "Put the PC to sleep?", "Pui calculatorul în repaus?"),
    "lock_screen": ("Заблокировать компьютер?", "Lock the PC?", "Blochezi calculatorul?"),
    "monitor_off": ("Выключить монитор?", "Turn off the monitor?", "Oprești monitorul?"),
    "shutdown_pc": ("Выключить компьютер через 5 секунд? Несохранённые данные будут потеряны.",
                    "Shut down the PC in 5 seconds? Unsaved work will be lost.",
                    "Oprești calculatorul în 5 secunde? Vei pierde modificările nesalvate."),
    "restart_pc": ("Перезагрузить компьютер через 5 секунд? Несохранённые данные будут потеряны.",
                   "Restart the PC in 5 seconds? Unsaved work will be lost.",
                   "Repornești calculatorul în 5 secunde? Vei pierde modificările nesalvate."),
    "timer_off": ("Выключить компьютер через {minutes} мин?", "Shut down the PC in {minutes} min?",
                  "Oprești calculatorul peste {minutes} min?"),
    "timer_sleep": ("Перевести компьютер в сон через {minutes} мин?", "Put the PC to sleep in {minutes} min?",
                    "Pui calculatorul în repaus peste {minutes} min?"),
    "confirm": ("Выполнить «{title}»?", "Run “{title}”?", "Rulez „{title}”?"),
    "yes": ("✅ Выполнить", "✅ Run", "✅ Rulează"),
    "no": ("✖ Отмена", "✖ Cancel", "✖ Anulează"),
    "cancelled": ("Отменено.", "Cancelled.", "Anulat."),
    "started": ("▶ Запускаю: {title}", "▶ Running: {title}", "▶ Rulez: {title}"),
    "done": ("✅ {title}", "✅ {title}", "✅ {title}"),
    "failed": ("⚠ {title}", "⚠ {title}", "⚠ {title}"),
    "gone": ("Команда недоступна: её изменили или выключили.", "Command unavailable: it was changed or disabled.",
             "Comandă indisponibilă: a fost modificată sau dezactivată."),
    "busy": ("Jarvis сейчас занят, попробуйте позже.", "Jarvis is busy, try again later.", "Jarvis e ocupat, încearcă mai târziu."),
}


def t(key, language, **values):
    value = dict(zip(("ru", "en", "ro"), T[key])).get(language, T[key][0])
    return value.format(**values) if values else value


def valid_token(token: str) -> bool:
    return bool(TOKEN_RE.fullmatch(str(token or "").strip()))


def valid_owner(owner: str) -> bool:
    return bool(re.fullmatch(r"\d{3,15}", str(owner or "").strip()))


# --- menus (pure) -------------------------------------------------------------

def command_folders(entries, language="ru"):
    """[(folder name, [entries])]: user folders first, then default commands."""
    folders: dict[str, list] = {}
    defaults = []
    for entry in entries:
        if not entry.get("enabled", True) or entry.get("agent"):
            continue
        if entry.get("builtin"):
            defaults.append(entry)
        else:
            folders.setdefault(entry.get("category") or "Мои команды", []).append(entry)
    result = [(name, items) for name, items in folders.items()]
    if defaults:
        label = DEFAULT_FOLDER.get(language, DEFAULT_FOLDER["ru"])
        while label in folders:
            label = "📦 " + label
        result.insert(0, (label, defaults))
    return result


class MenuState:
    """Short callback tokens (Telegram limits callback_data to 64 bytes)."""

    def __init__(self):
        self.tokens: dict[str, tuple] = {}
        self._prefix = secrets.token_hex(3)
        self._counter = 0

    def token(self, kind, value):
        self._counter += 1
        key = f"{kind}{self._prefix}-{self._counter}"
        self.tokens[key] = (kind, value)
        if len(self.tokens) > 2000:
            for old in list(self.tokens)[:1000]:
                self.tokens.pop(old, None)
        return key

    def resolve(self, data):
        return self.tokens.get(str(data or ""))


def main_menu(folders, language, mode, state: MenuState, *, screenshots=False):
    if mode == "keyboard":
        rows = [[{"text": name}] for name, _ in folders] + [[{"text": t("refresh", language)}]]
        if screenshots:
            rows.insert(0, [{"text": t("screen", language)}])
        return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True}
    rows = [[{"text": "📁 " + name, "callback_data": state.token("f", name)}] for name, _ in folders]
    if screenshots:
        rows.insert(0, [{"text": t("screen", language), "callback_data": state.token("s", "")}])
    rows.append([{"text": t("refresh", language), "callback_data": state.token("r", "")}])
    return {"inline_keyboard": rows}


PAGE_SIZE = 60


def page_bounds(count, page):
    pages = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
    return max(0, min(page, pages - 1)), pages


def folder_menu(name, entries, language, mode, state: MenuState, *, page=0):
    """Reply keyboards send plain strings. Bind each visible choice to its own short token."""
    from collections import Counter
    page, pages = page_bounds(len(entries), page)
    titles = Counter(item["title"].strip().casefold() for item in entries)

    def button(label, kind, value):
        token = state.token(kind, value)
        if mode == "keyboard":
            return {"text": f"〔{token}〕 {label}"}
        return {"text": label, "callback_data": token}

    rows = []
    start = page * PAGE_SIZE
    for index, entry in enumerate(entries[start:start + PAGE_SIZE], start + 1):
        title = entry["title"]
        if titles[title.strip().casefold()] > 1:
            hint = next(iter(entry.get("phrases") or []), "")
            title = f"{index}. {title}" + (f" · {hint}" if isinstance(hint, str) and hint else "")
        rows.append([button(title[:100], "c", entry["id"])])
    navigation = [button(f"{arrow} {dest + 1}/{pages}", "p", (name, dest))
                  for dest, arrow in ((page - 1, "◀"), (page + 1, "▶")) if 0 <= dest < pages]
    if navigation:
        rows.append(navigation)
    if mode == "keyboard":
        rows.append([{"text": t("back", language)}])
        return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True}
    rows.append([button(t("back", language), "m", "")])
    return {"inline_keyboard": rows}


class ConfirmationPrompt(dict):
    """Only the public Bot API fields are serialized. No Qt widgets on the sender thread."""

    def __init__(self, chat, question, seconds, language):
        self.question = question
        self.deadline = time.monotonic() + seconds
        self.due = time.time() + seconds
        self.message_id = None
        self.closed = ""
        prefix = "approval:" + secrets.token_urlsafe(16) + ":"
        self.choices = {prefix + "yes": True, prefix + "no": False}
        buttons = [{"text": t("allow" if answer else "deny", language), "callback_data": token}
                   for token, answer in self.choices.items()]
        body = t("question", language) + "\n\n" + question + "\n\n" + t("reply", language, seconds=seconds)
        super().__init__(chat_id=chat, text=body, reply_markup={"inline_keyboard": [buttons]})

    def expired(self):
        return time.monotonic() >= self.deadline or time.time() >= self.due


# --- HTTP ---------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Redirect blocked", headers, fp)


class TelegramError(RuntimeError):
    pass


class TelegramNotSent(TelegramError):
    """The request certainly never reached Telegram (refused connection, unknown host): safe to retry.

    Audit 7 #25: any other lost connection may have delivered the message before the answer was lost,
    so it is not sent again.
    """


def _photo_form(owner, photo):
    """Single fixed destination and JPEG part, never a path, URL or arbitrary form fields."""
    from luxai.telegram_screenshot import MAX_PHOTO
    if type(owner) is not int or not valid_owner(owner) or not isinstance(photo, bytes) or not 0 < len(photo) <= MAX_PHOTO:
        raise TelegramError("Invalid photo request")
    boundary = secrets.token_hex(24)
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{owner}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="protect_content"\r\n\r\ntrue\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="screen.jpg"\r\n'
            'Content-Type: image/jpeg\r\n\r\n').encode("ascii")
    return body + photo + f"\r\n--{boundary}--\r\n".encode("ascii"), "multipart/form-data; boundary=" + boundary


def call(token, method, params=None, timeout=15, opener=None):
    """POST one Bot API method. Errors never include the token."""
    if not valid_token(token):
        raise TelegramError("Неверный формат токена.")
    if method == "sendPhoto":
        data, mime = _photo_form(params["chat_id"], params["photo"])
    else:
        data = json.dumps(params or {}, ensure_ascii=False).encode("utf-8")
        mime = "application/json"
    request = urllib.request.Request(
        API.format(token=token, method=method), data=data,
        headers={"Content-Type": mime, "User-Agent": "JarvisLocalAssistant/2.1"}, method="POST")
    opener = opener or urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            payload = json.loads(response.read(2_000_000).decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read(100_000).decode("utf-8"))
        except Exception:
            raise TelegramError(f"HTTP {error.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        reason = getattr(error, "reason", None) if isinstance(error, urllib.error.URLError) else error
        if isinstance(reason, (ConnectionRefusedError, socket.gaierror)):
            raise TelegramNotSent(f"Нет связи с Telegram ({type(reason).__name__}).") from None
        raise TelegramError(f"Нет связи с Telegram ({type(error).__name__}).") from None
    except (ValueError, UnicodeDecodeError):
        raise TelegramError("Telegram ответил не в формате JSON.") from None
    if not isinstance(payload, dict):
        raise TelegramError("Неожиданный ответ Telegram.")  # audit #23: a list / null / number root
    if not payload.get("ok"):
        description = str(payload.get("description") or "unknown error")[:200]
        raise TelegramError(description.replace(token, "***"))
    return payload.get("result")


# --- bot thread -----------------------------------------------------------------

class TelegramBot:
    """Long-polls getUpdates in one thread and sends replies in another.

    ``on_update(update)`` and ``on_status(state, details)`` are called from
    worker threads: connect them to Qt signals only.
    """

    def __init__(self, token, on_update, on_status, *, caller=call):
        self.token = token
        self.on_update = on_update
        self.on_status = on_status
        self.call = caller
        self.outbox: queue.Queue = queue.Queue(maxsize=200)
        self._stop = threading.Event()
        self._send_lock = threading.Lock()  # audit 7 #24: «stopped?» and «queue it» are one step
        self.me: dict = {}
        self._threads = []
        self.undelivered = 0  # replies that could not be sent (queue full or Telegram error)

    def start(self):
        for target, name in ((self._poll, "JarvisTelegramPoll"), (self._send_loop, "JarvisTelegramSend")):
            thread = threading.Thread(target=target, daemon=True, name=name)
            thread.start()
            self._threads.append(thread)

    def stop(self, wait: float = 0.0):
        """Every way out (user, error, crash) ends BOTH threads (audit #22)."""
        with self._send_lock:
            self._stop.set()
        while True:  # make room for the wake-up item even when the queue is full
            try:
                self.outbox.put_nowait(None)
                break
            except queue.Full:
                try:
                    self.outbox.get_nowait()
                except queue.Empty:
                    pass
        if wait:
            for thread in self._threads:
                if thread is not threading.current_thread():
                    thread.join(wait)

    @property
    def running(self):
        """True only while the POLLER lives — a lone send thread is not a running bot (audit #23)."""
        poll = self._threads[0] if self._threads else None
        return not self._stop.is_set() and poll is not None and poll.is_alive()

    def send(self, method, params) -> bool:
        with self._send_lock:
            if self._stop.is_set():
                # audit 7 #24: a reply queued after stop() would never be sent — say so instead
                self._undelivered(method, "bot stopped")
                return False
            try:
                self.outbox.put_nowait((method, params))
                return True
            except queue.Full:
                pass
        self._undelivered(method, "queue full")
        return False

    def _undelivered(self, method, reason):
        # Never silent (audit #24): the status line shows it, and the command is not resent automatically,
        # because the action itself was already done.
        self.undelivered += 1
        try:
            self.on_status("undelivered", {"message": f"{method}: {reason}"[:200], "count": self.undelivered})
        except Exception:
            pass

    def _send_screenshot(self, request):
        """Only the request is queued. Capture and upload once on the sender thread."""
        from luxai import telegram_screenshot as screen

        def report(result):
            if not self._stop.is_set() and not request.cancelled.is_set():
                self.on_status("screenshot", {"request": request, "result": result})

        def ready():
            if self._stop.is_set() or request.cancelled.is_set():
                return False
            if not request.fresh():
                report("screen_stale")
                return False
            if not screen.unlocked():
                report("screen_locked")
                return False
            return True

        try:
            if not ready():
                return
            photo = screen.capture_primary()
            if not ready():
                return
        except Exception:
            report("screen_failed")
            return
        report("screen_sending")
        if self._stop.is_set() or request.cancelled.is_set():
            return
        try:
            self.call(self.token, "sendPhoto", {"chat_id": request.owner, "photo": photo}, timeout=25)
        except Exception:
            # Even a lost response may mean delivery. Never repeat a capture/upload.
            report("screen_unknown")
            return
        report("done")

    def _send_loop(self):
        while not self._stop.is_set():
            item = self.outbox.get()
            if item is None:
                break
            method, params = item
            if method == "sendPhoto":
                self._send_screenshot(params)
                continue
            for attempt in (1, 2):
                try:
                    prompt = isinstance(params, ConfirmationPrompt)
                    if prompt and (params.closed or params.expired()):
                        break
                    result = self.call(self.token, method, params, timeout=15)
                    if prompt and isinstance(result, dict) and type(result.get("message_id")) is int:
                        self.on_status("question_sent", {"prompt": params, "message_id": result["message_id"]})
                    break
                except TelegramNotSent as error:
                    # The request never left: one retry cannot duplicate the message.
                    if attempt == 1 and not self._stop.wait(2):
                        continue
                    self._undelivered(method, str(error))
                    break
                except TelegramError as error:
                    # A lost answer may follow a delivered message (audit 7 #25): report, never resend.
                    reason = str(error)
                    if "связи" in reason:
                        reason += " — может быть, уже доставлено / maybe delivered"
                    self._undelivered(method, reason)
                    break
                except Exception as error:
                    self._undelivered(method, type(error).__name__)
                    break

    def _poll(self):
        try:
            self._poll_loop()
        except Exception as error:  # anything unexpected still ends in a known state
            try:
                self.on_status("error", {"message": f"{type(error).__name__}: {str(error)[:160]}"})
            except Exception:
                pass
        finally:
            self.stop()  # the send thread never stays behind (audit #22)

    def _poll_loop(self):
        backoff = 2
        try:
            self.me = self.call(self.token, "getMe", timeout=15) or {}
            self.call(self.token, "deleteWebhook", {"drop_pending_updates": False}, timeout=15)
            # Skip everything sent while Jarvis was off: no replayed commands.
            pending = self.call(self.token, "getUpdates", {"timeout": 0, "offset": -1}, timeout=15) or []
            offset = (pending[-1]["update_id"] + 1) if pending else 0
        except TelegramError as error:
            self.on_status("error", {"message": str(error)})
            return
        self.on_status("connected", {"name": self.me.get("first_name", ""), "username": self.me.get("username", "")})
        while not self._stop.is_set():
            try:
                updates = self.call(self.token, "getUpdates",
                                    {"timeout": 25, "offset": offset,
                                     "allowed_updates": ["message", "callback_query"]}, timeout=35) or []
                backoff = 2
            except TelegramError as error:
                if self._stop.is_set():
                    break
                message = str(error)
                if "conflict" in message.casefold():
                    # Another program (e.g. Luxify) polls the same bot.
                    message = ("Этот бот уже используется другой программой (например, PC Control в Luxify). "
                               "Выключите его там или создайте отдельного бота в @BotFather.")
                self.on_status("retrying", {"message": message})
                self._stop.wait(backoff)
                backoff = min(60, backoff * 2)
                continue
            if not isinstance(updates, list):
                updates = []
            for update in updates:
                if not isinstance(update, dict):
                    continue
                try:
                    offset = max(offset, int(update.get("update_id", 0)) + 1)
                except (TypeError, ValueError):
                    continue
                if not self._stop.is_set():
                    self.on_update(update)
        self.on_status("stopped", {})
