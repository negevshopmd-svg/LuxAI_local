"""Prepare, confirm and verify edits to named files in the user's known folders."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from luxai import chat_attachments as attachments
from luxai import file_actions as files
from luxai.file_content import FileProblem, StarterPage, compose
from luxai.file_requests import FileRequest

_MESSAGES = {
    "target": ("Уточните имя файла, например «Напиши в index.html простой сайт про тебя».",
               "Name the file, for example “Write a simple website about you in index.html”.",
               "Spune numele fișierului, de exemplu „Scrie în index.html un site simplu despre tine”."),
    "unsafe": ("Укажите только имя файла TXT, MD, LOG, JSON, CSV, HTML или HTM на рабочем столе, в документах или загрузках.",
               "Use a TXT, MD, LOG, JSON, CSV, HTML or HTM filename in Desktop, Documents or Downloads.",
               "Indică numele unui fișier TXT, MD, LOG, JSON, CSV, HTML sau HTM din Desktop, Documente sau Descărcări."),
    "missing": ("Файл «{name}» не найден ({location}). Проверьте имя и папку.",
                "I couldn’t find “{name}” ({location}). Check the name and folder.",
                "Nu am găsit „{name}” ({location}). Verifică numele și dosarul."),
    "empty": ("Уточните, что записать в файл.", "Tell me what to write in the file.",
              "Spune-mi ce să scriu în fișier."),
    "replace": ("Укажите точный фрагмент и замену, например «Замени в нём „Привет“ на „Здравствуй“».",
                "Specify the exact text, for example ‘Replace “Hi” with “Hello” in that file’.",
                "Indică textul exact, de exemplu «Înlocuiește în el „Bună” cu „Salut”»."),
    "page_large": ("Эту страницу нельзя целиком отправить локальной модели. Укажите правку, например «Измени в index.html заголовок слайда 2 на „Марс“».",
                   "The whole page won't fit in the local model. Try a specific edit such as “Change title of slide 2 in index.html to ‘Mars’”.",
                   "Pagina întreagă nu încape în modelul local. Cere o editare precisă, de exemplu „Modifică în index.html titlul slide-ului 2 în «Marte»”."),
    "deck_limit": ("Запрошенный размер презентации недоступен. Файл не изменён.",
                   "I can’t build a presentation of that size. The file is unchanged.",
                   "Nu pot genera o prezentare de dimensiunea cerută. Fișierul a rămas neschimbat."),
    "deck_topic_mismatch": ("Для другой темы создайте отдельную презентацию. Файл не изменён.",
                            "Use a separate presentation for a different topic. The file is unchanged.",
                            "Folosește o prezentare separată pentru alt subiect. Fișierul a rămas neschimbat."),
    "deck_topic": ("Укажите тему слайдов или добавьте текст на страницу. Файл не изменён.",
                   "Give a topic or add text to the page first. The file is unchanged.",
                   "Spune tema slide-urilor sau adaugă text în pagină. Fișierul a rămas neschimbat."),
    "deck_result": ("Слайдов — {name}. Строк кода — {location}.",
                    "Slides — {name}. Lines of code — {location}.",
                    "Am verificat {name} slide-uri și {location} rânduri de cod."),
    "large": ("Текст слишком длинный для безопасного изменения. Прикрепите файл в чате.",
              "The text is too long for this edit. Attach the file in chat.",
              "Textul este prea lung pentru această modificare. Atașează fișierul în chat."),
    "format": ("Не могу сохранить формат файла. Прикрепите его в чате, чтобы проверить изменения.",
               "I couldn’t preserve the file format. Attach it in chat to review the changes.",
               "Nu am putut păstra formatul. Atașează fișierul în chat pentru a verifica modificările."),
    "model": ("Для такого текста выберите локальную модель в настройках AI или продиктуйте готовый текст в кавычках.",
              "Select a local model in AI settings to draft this, or give the exact text in quotes.",
              "Alege un model local în setările AI pentru redactare sau scrie textul exact între ghilimele."),
    "busy": ("Локальная модель занята. Повторите запрос, когда она освободится. Файл не изменён.",
             "The local model is busy. Retry when it is available. The file is unchanged.",
             "Modelul local este ocupat. Reîncearcă după ce se eliberează. Fișierul a rămas neschimbat."),
    "timeout": ("Время ожидания локальной модели истекло. Файл не изменён.",
                "The local model timed out. The file is unchanged.",
                "Modelul local nu a răspuns la timp. Fișierul a rămas neschimbat."),
    "worker_failed": ("Процесс локальной модели завершился без ответа. Файл не изменён.",
                      "The local model stopped before returning an answer. The file is unchanged.",
                      "Procesul modelului local s-a oprit înainte de răspuns. Fișierul a rămas neschimbat."),
    "engine": ("Не удалось запустить локальную генерацию. Проверьте модель в «Дополнениях». Файл не изменён.",
               "Local generation failed. Check the model in Add-ons. The file is unchanged.",
               "Generarea locală a eșuat. Verifică modelul în Suplimente. Fișierul a rămas neschimbat."),
    "starter": ("Модель не подготовила статью. В «{name}» ({location}) сохранён и проверен только шаблон с вопросами.",
                "The model could not draft the article. Only a starter page with questions was saved and verified in “{name}” ({location}).",
                "Modelul nu a produs articolul. Am salvat și verificat doar un șablon cu întrebări în „{name}” ({location})."),
    "ask_starter": ("Нет готового текста. Сохранить только шаблон с вопросами в «{name}» ({location})?",
                    "The article is unavailable. Save only a starter page with questions in “{name}” ({location})?",
                    "Articolul nu e gata. Salvez doar un șablon cu întrebări în „{name}” ({location})?"),
    "incomplete": ("Локальная модель не вернула полный текст. Файл не изменён.",
                   "The local model did not return complete text. The file is unchanged.",
                   "Modelul local nu a returnat textul complet. Fișierul a rămas neschimbat."),
    "read": ("Не могу безопасно прочитать «{name}». Проверьте доступ и выберите обычный файл без ссылок.",
             "I couldn’t safely read “{name}”. Check access and use a regular file, without links.",
             "Nu am putut citi în siguranță „{name}”. Verifică accesul și folosește un fișier obișnuit, fără legături."),
    "write": ("Не удалось подтвердить запись в «{name}». Проверьте, не изменён ли файл и не заблокирован ли он.",
              "I couldn’t verify the write to “{name}”. Check whether it changed or is locked.",
              "Nu am putut verifica scrierea în „{name}”. Verifică dacă fișierul a fost modificat sau blocat."),
    "checking": ("Готовлю изменения файла…", "Preparing file changes…", "Pregătesc modificările fișierului…"),
    "create": ("Создать и заполнить «{name}» ({location})?", "Create and fill “{name}” ({location})?",
               "Creez și completez „{name}” ({location})?"),
    "edit": ("Изменить «{name}» ({location}) с резервной копией?",
             "Edit “{name}” ({location}) and keep a backup?",
             "Modific „{name}” ({location}) și păstrez o copie de siguranță?"),
    "overwrite": ("Заменить содержимое «{name}» ({location}) с резервной копией?",
                  "Replace the contents of “{name}” ({location}) and keep a backup?",
                  "Înlocuiesc conținutul din „{name}” ({location}) și păstrez o copie de siguranță?"),
    "cancelled": ("Действие отменено.", "Action cancelled.", "Acțiune anulată."),
    "created": ("Проверено. Файл «{name}» создан и заполнен ({location}).",
                "Created and verified the contents of “{name}” ({location}).",
                "Am creat și am verificat conținutul fișierului „{name}” ({location})."),
    "saved": ("Проверено. Файл «{name}» обновлён ({location}). Резервная копия сохранена.",
              "Updated and verified “{name}” ({location}). A backup was saved.",
              "Am actualizat și verificat „{name}” ({location}). Am păstrat o copie de siguranță."),
    "same": ("В «{name}» уже такой текст. Изменения не нужны.",
             "“{name}” already contains that text. No changes were needed.",
             "„{name}” conține deja acest text. Nu a fost nevoie de modificări."),
}


def message(key, language, name="", location=""):
    return _MESSAGES[key][{"ru": 0, "en": 1, "ro": 2}[language]].format(name=name, location=location)


@dataclass(frozen=True)
class FileResult:
    key: str
    name: str = ""
    location: str = ""
    size: tuple[int, int] | None = None

    @property
    def ok(self):
        return self.key in {"created", "saved", "same"}

    def reply(self, language):
        answer = message(self.key, language, self.name, self.location)
        if self.size and self.ok:
            answer += " " + message("deck_result", language, *self.size)
        return answer


def _deck_size(content):
    if '<main id="deck" data-kind="' in content:
        return content.count('<section class="slide" '), len(content.splitlines())
    return None


@dataclass(frozen=True)
class PreparedEdit:
    name: str
    location: str
    text: str
    proposal: attachments.EditProposal | None
    question: str
    starter: bool = False


def _destination(request, last):
    name, place = request.target, request.location
    if name == "@last":
        if not last or (place and last.get("location") != place):
            raise FileProblem("target")
        name, place = last.get("name", ""), last.get("location", "")
    elif not place:
        place = last.get("location") if last and last.get("name", "").casefold() == name.casefold() else "desktop"
    if place not in files.ALLOWED_LOCATIONS:
        # A local file-picker selection is permission for exactly one existing file.
        if (request.create or request.location or not last or place != last.get("location")
                or name.casefold() != last.get("name", "").casefold() or not Path(place).is_absolute()):
            raise FileProblem("unsafe")
        name = last["name"]
    if not name or Path(name).suffix.lower() not in files.ALLOWED_EXTENSIONS:
        raise FileProblem("unsafe")
    suffix = Path(name).suffix.lower()
    if request.file_type and request.file_type != (".html" if suffix == ".htm" else suffix):
        raise FileProblem("target")
    if files.safe_name(name) != name or attachments._is_secret_name(name):
        raise FileProblem("unsafe")
    return name, place


def _read(name, place):
    if place in files.ALLOWED_LOCATIONS:
        path = files.resolve_user_item(name, place)
    else:
        from luxai.file_context import context_path
        path = context_path({"name": name, "location": place})
    if not path.is_file() or path.stat().st_nlink > 1:
        raise FileProblem("read")
    item = attachments.load_attachment(path, allow_folder=False, local_page=True)
    if item.truncated:
        raise FileProblem("large")
    if not item.editable or item.kind != "text":
        raise FileProblem("format")
    return item


def _blank(item):
    if item is None or not item.text.strip():
        return True
    return (item.path.suffix.lower() in {".html", ".htm"} and
            item.text.strip() == files.html_scaffold(item.name).strip())


def _question(request, item, content, language, location):
    original = "" if _blank(item) else item.text.strip()
    replaced = request.operation in {"rewrite", "revise"} or (
        request.operation == "write" and content.startswith("<!doctype html>")
        and not content.startswith(original.split("</body>")[0].rstrip()))
    kind = "overwrite" if original and replaced else "edit"
    return ("⚠ " if original else "") + message(kind, language, item.name, location)


def prepare(request: FileRequest, last, language, agent, cancelled=None) -> PreparedEdit | FileResult:
    """Called on a worker. Nothing is written while selecting or drafting."""
    name, location = "", ""
    try:
        if request.problem:
            raise FileProblem(request.problem)
        name, location = _destination(request, last)
        item = None if request.create else _read(name, location)
        old = item.text if item else ""
        target = Path(name)
        content = compose(request, old, target.suffix.lower(), language, agent, target.stem, cancelled)
        starter = isinstance(content, StarterPage)
        if starter:
            if not _blank(item):
                raise FileProblem(content.reason)
            content = content.text
        if target.suffix.lower() == ".json":
            try:
                json.loads(content)
            except (ValueError, RecursionError):
                raise FileProblem("format")
        local_page = target.suffix.lower() in (".html", ".htm")
        if item is None:
            if len(content) > files.creation_limit(name, local_page=local_page):
                raise FileProblem("large")
            question = message("ask_starter" if starter else "create", language, name, location)
            return PreparedEdit(name, location, content, None, question, starter)
        if len(content) > (attachments.MAX_LOCAL_PAGE_CHARS if local_page else attachments.MAX_EXTRACTED_CHARS):
            raise FileProblem("large")
        if old == content:
            return FileResult("same", name, location, _deck_size(content))
        proposal = attachments.propose_text_edit([item], item.id, content, local_page=local_page)
        if proposal.export_only:
            raise FileProblem("format")
        question = (message("ask_starter", language, name, location) if starter else
                    _question(request, item, content, language, location))
        return PreparedEdit(name, location, content, proposal, question, starter)
    except FileProblem as exc:
        return FileResult(str(exc), name, location)
    except FileNotFoundError:
        return FileResult("missing", name, location)
    except (OSError, ValueError):
        return FileResult("read", name, location)


def commit(edit: PreparedEdit, *, confirmed=False, cancelled=None) -> FileResult:
    """Use the exact approved snapshot and verify bytes before reporting success."""
    if not confirmed or (cancelled and cancelled()):
        return FileResult("cancelled")
    try:
        if edit.proposal is None:
            path = files.create_user_item("create_file", edit.name, edit.location, content=edit.text,
                                          local_page=True, cancelled=cancelled)
            return FileResult("starter" if edit.starter else "created", path.name, edit.location, _deck_size(edit.text))
        result = attachments.apply_text_edit(edit.proposal, confirmed=True, cancelled=cancelled)
        return FileResult("starter" if edit.starter else "saved", result.path.name, edit.location, _deck_size(edit.text))
    except InterruptedError:
        return FileResult("cancelled")
    except (OSError, ValueError):
        return FileResult("write", edit.name, edit.location)
