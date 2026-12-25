"""Read-only, bounded search over the folders selected for Ask Your Documents."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
import time

from luxai.chat_attachments import Attachment, AttachmentError, MAX_FILE_BYTES, _check_path, _is_secret_name, load_attachment
from luxai.fast_intents import command_text

FORMAT_GROUPS = {
    "documents": frozenset({".pdf", ".docx"}),
    "spreadsheets": frozenset({".xlsx", ".csv", ".tsv"}),
    "presentations": frozenset({".pptx"}),
    "text": frozenset({".txt", ".md"}),
}
FORMAT_GROUPS["all"] = frozenset().union(*FORMAT_GROUPS.values())

MAX_ROOTS = 8
MAX_ENTRIES = 4400
MAX_SCAN_BYTES = 96 * 1024 * 1024
MAX_SECONDS = 12
MAX_QUERY_CHARS = 380
SNIPPET_SIZE = 380
_STOP_WORDS = frozenset("""
    a an and are as at by can could did do does file files find for from give has have how i in is it
    me much my name of on or please say search show tell that the this to was were what where which who with
    afiseaza afla am arata are care cauta cat ce cine cu da daca de din document documente documentul
    e este fisier fisierul fisierele gaseste imi in intr la le lor mea meu mi o pe pentru rog sa si spune
    un una unde vezi
    а без был в где для документ документы его ее есть из и или как какой каком мне мой на найди
    найти не о от по пожалуйста покажи про с скажи сколько у файл файле файлы что это
""".split())
_FOLD = str.maketrans("ăâîșşțţё", "aaissttе")
_WORDS = re.compile(r"[^\W_]+", re.UNICODE)
_EXPLICIT = re.compile(
    r"^(?:"
    r"(?:caută|cauta|găsește|gaseste|întreabă|intreaba)\s+(?:în\s+|in\s+)?(?:document(?:ele|e)|fișiere(?:le)?|fisiere(?:le)?)(?:\s+mele)?"
    r"|(?:în|in)\s+ce\s+(?:fișier|fisier|document)"
    r"|(?:search|look\s+up|ask|find)\s+(?:(?:in|through)\s+)?(?:my\s+)?(?:documents|files)"
    r"|(?:which|what)\s+(?:file|document)\s+(?:contains|has|mentions)"
    r"|(?:найди|поищи|ищи|спроси)\s+(?:в\s+)?(?:моих\s+)?(?:документ\w*|файл\w*)"
    r"|в\s+каком\s+(?:файле|документе)"
    r")(?=$|[\s:,.!?])",
    re.IGNORECASE,
)
_NAMED_DOCUMENT = re.compile(
    r"^(?:găsește|gaseste|caută|cauta|find|найди|поищи)\s+(?=(?:(?:my|the|мой|мою)\s+)?"
    r"(?:contract\w*|factur\w*|chitanț\w*|chitant\w*|rețet\w*|retet\w*|"
    r"invoice|receipt|lease|contract|recipe|договор\w*|сч[её]т\w*|квитанци\w*|рецепт\w*)\b)",
    re.IGNORECASE,
)

@dataclass(frozen=True)
class DocumentHit:
    path: Path
    excerpt: str
    score: int


@dataclass(frozen=True)
class SearchResult:
    hits: tuple[DocumentHit, ...]
    scanned: int
    read_errors: int
    skipped_large: int
    missing_roots: int
    capped: bool


def document_query(text: str) -> str | None:
    """Return None for unrelated commands, empty for a request missing its subject."""
    value = command_text(text)
    prefix = _EXPLICIT.match(value) or _NAMED_DOCUMENT.match(value)
    return value[prefix.end():].strip(" :,.!?") if prefix else None


def _terms(value: str) -> tuple[str, ...]:
    return tuple(_WORDS.findall(value.casefold().translate(_FOLD)))


def query_terms(query: str) -> tuple[str, ...]:
    terms = []
    for word in _WORDS.findall(query):
        term = word.casefold().translate(_FOLD)
        if term not in _STOP_WORDS or (len(term) == 1 and word.isupper()):
            terms.append(term)
    return tuple(dict.fromkeys(terms))[:16]


def _matched(query: tuple[str, ...], words: set[str]) -> set[str]:
    return {term for term in query if term in words or (
        not term.isnumeric() and len(term) >= 5 and any(
            abs(len(term) - len(word)) <= 4 and len(word) >= 5
            and (word.startswith(term) or term.startswith(word)) for word in words
        )
    )}


def _candidate_files(roots, recursive, suffixes, size_limit, file_limit, *, cancelled):
    """Collect bounded file metadata for the ranking and reading stages."""
    pending = deque(roots)
    seen_folders = set()
    candidates = []
    missed = 0
    large = 0
    visited = 0
    while pending and not cancelled() and visited < MAX_ENTRIES:
        directory = pending.popleft()
        key = os.path.normcase(os.path.abspath(directory))
        if key in seen_folders:
            continue
        seen_folders.add(key)
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if cancelled() or visited >= MAX_ENTRIES:
                        break
                    visited += 1
                    name = entry.name
                    if name.startswith((".", "~$")) or _is_secret_name(name):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    flags = getattr(info, "st_file_attributes", 0)
                    if flags & (0x2 | 0x400 | 0x1000 | 0x40000 | 0x400000) or stat.S_ISLNK(info.st_mode):
                        continue
                    path = Path(entry.path)
                    if stat.S_ISDIR(info.st_mode):
                        if recursive and name.casefold() not in {
                            "node_modules", "__pycache__", "appdata", "venv", "site-packages",
                        }:
                            pending.append(path)
                    elif stat.S_ISREG(info.st_mode) and path.suffix.casefold() in suffixes:
                        if info.st_size > size_limit:
                            large += 1
                        elif info.st_size:
                            candidates.append((path, info.st_size, info.st_mtime))
        except OSError:
            missed += 1
    capped = cancelled() or visited >= MAX_ENTRIES or bool(pending)
    return candidates, missed, large, capped


def _rank_document(query, path, content):
    # Keep evidence contiguous and use overlap so a phrase crossing a block
    # boundary can still land in the winning excerpt.
    title_words = set(_terms(path.stem))
    title = _matched(query, title_words)
    body = " ".join(content.split())
    best = None
    for offset in range(0, len(body), SNIPPET_SIZE - 100):
        end = min(len(body), offset + SNIPPET_SIZE)
        start = offset
        if start and body[start - 1:start] != " ":
            boundary = body.find(" ", start, min(end, start + 32))
            if boundary >= 0:
                start = boundary + 1
        if end < len(body) and body[end:end + 1] != " ":
            boundary = body.rfind(" ", max(start, end - 32), end)
            if boundary >= 0:
                end = boundary
        chunk = body[start:end].strip()
        words = set(_terms(chunk))
        matches = _matched(query, words)
        coverage = len(title | matches)
        if not coverage:
            if end >= len(body):
                break
            continue
        exact = len(set(query) & (title_words | words))
        score = 12 * coverage + 6 * exact + 4 * len(title) + 2 * len(matches)
        if best is None or score > best.score:
            excerpt = ("… " if start else "") + chunk + (" …" if end < len(body) else "")
            best = DocumentHit(path, excerpt, score)
        if end >= len(body):
            break
    return best


def search_documents(query, roots, settings, *, cancelled=lambda: False):
    """Scan a bounded snapshot on a worker. No file is written or executed."""
    terms = query_terms(query)
    if not terms:
        return SearchResult((), 0, 0, 0, 0, False)
    deadline = time.monotonic() + MAX_SECONDS

    def done():
        return cancelled() or time.monotonic() >= deadline

    selected = []
    missed = 0
    sources = tuple(dict.fromkeys(roots))
    for source in sources:
        if len(selected) + missed >= MAX_ROOTS or done():
            break
        path = Path(os.path.expandvars(str(source))).expanduser()
        try:
            if not path.is_absolute() or str(path).startswith(("\\\\", "//")):
                raise AttachmentError("A local absolute path is required.")
            _check_path(path, file_required=False)
            if not path.is_dir():
                raise AttachmentError("A folder is required.")
        except (OSError, ValueError):
            missed += 1
        else:
            selected.append(path)

    suffixes = FORMAT_GROUPS.get(settings.get("formats"), FORMAT_GROUPS["all"])
    size_limit = min(MAX_FILE_BYTES, int(settings.get("max_size", 10)) * 1024 * 1024)
    file_limit = int(settings.get("max_files", 160))
    results_limit = int(settings.get("results", 4))
    candidates, unavailable, large, capped = _candidate_files(
        selected, settings.get("subfolders", False), suffixes, size_limit, file_limit, cancelled=done
    )
    capped |= len(sources) > MAX_ROOTS
    unique = {os.path.normcase(os.path.abspath(path)): (path, size, changed)
              for path, size, changed in candidates}
    capped |= len(unique) > file_limit
    ranked = sorted(unique.values(), key=lambda entry: (
        -len(_matched(terms, set(_terms(entry[0].stem)))), -entry[2], str(entry[0]).casefold(),
    ))
    hits = []
    scanned = errors = bytes_read = 0
    for path, size, _changed in ranked:
        if scanned >= file_limit or bytes_read + size > MAX_SCAN_BYTES or done():
            capped = True
            break
        scanned += 1
        bytes_read += size
        try:
            attachment = load_attachment(path, allow_folder=False, deadline=deadline, cancelled=cancelled)
        except (AttachmentError, OSError):
            if done():
                capped = True
                break
            errors += 1
            continue
        if done():
            capped = True
            break
        if not attachment.text.strip():
            errors += 1
            continue
        capped |= attachment.truncated
        hit = _rank_document(terms, path, attachment.text)
        if hit is not None:
            hits.append(hit)
    hits.sort(key=lambda hit: (-hit.score, str(hit.path).casefold()))
    return SearchResult(tuple(hits[:results_limit]), scanned, errors, large, missed + unavailable, capped or done())


def evidence_attachments(hits):
    """Use numbered snippets. Absolute paths, file bytes and edit rights stay local."""
    return tuple(Attachment(id=str(number), path=Path(hit.path.name),
                            name=f"[{number}]", kind="text", size=0, sha256="",
                            text=hit.excerpt, content=b"")
                 for number, hit in enumerate(hits, 1))


def search_answer_prompt(query):
    return (
        "Answer the following user's question using only the supplied excerpts. "
        "Use the language of the question. In the reply, cite the excerpt number "
        "in brackets after each supported fact. If the answer is missing, say so. "
        "Return no file edits.\n\n" + query
    )


def answer_from_evidence(query: str, hits, config: dict, *, cloud: bool) -> str:
    """Generate a cited response with the hardware and providers already configured in Jarvis."""
    from luxai.agent import LocalAgent
    from luxai.attachment_chat import respond_to_attachments
    from luxai.local_models import resolve_model_path

    planner = None
    if cloud:
        from luxai.online_agent import OnlinePlanner
        planner = OnlinePlanner(config)
        if not planner.enabled():
            planner = None
    model_path = resolve_model_path(str(config.get("llm_model_path", "") or ""))
    local = LocalAgent(config) if model_path is not None else None
    if planner is None and local is None:
        return ""
    reply = respond_to_attachments(planner, local, search_answer_prompt(query),
                                   evidence_attachments(hits), allow_cloud=cloud, allow_edits=False)
    if not reply.generated:
        return ""
    answer = reply.text.strip()[:2200]
    references = {int(number) for number in re.findall(r"\[(\d{1,4})\]", answer)}
    if not references or not references <= set(range(1, len(hits) + 1)):
        return ""
    return answer


_REPORT = {
    "ru": {
        "found": "Найдено документов: {count}.",
        "empty": "По запросу не найдено подходящих фрагментов.",
        "missing": "Недоступных папок: {count}.",
        "errors": "Файлов без доступного текста: {count}.",
        "large": "Пропущено по размеру: {count}.",
        "partial": "Выполнен ограниченный поиск. Проверено файлов: {count}.",
    },
    "en": {
        "found": "Documents found: {count}.",
        "empty": "No matching excerpts were found.",
        "missing": "Folders unavailable: {count}.",
        "errors": "Files without readable text: {count}.",
        "large": "Files skipped because of size: {count}.",
        "partial": "The search was limited. Files checked: {count}.",
    },
    "ro": {
        "found": "Documente găsite: {count}.",
        "empty": "Nu am găsit fragmente potrivite.",
        "missing": "Dosare indisponibile: {count}.",
        "errors": "Fișiere fără text lizibil: {count}.",
        "large": "Fișiere omise din cauza dimensiunii: {count}.",
        "partial": "Căutarea a fost limitată. Fișiere verificate: {count}.",
    },
}


def format_search_result(result, settings, language, answer=""):
    """Build the display and a short, optional spoken answer."""
    words = _REPORT[language]
    heading = words["found"].format(count=len(result.hits)) if result.hits else words["empty"]
    parts = [answer or heading]
    for number, hit in enumerate(result.hits, 1):
        name = str(hit.path) if settings.get("show_paths", True) else hit.path.name
        parts.append(f"[{number}] {name}\n{hit.excerpt}")
    notices = [words[key].format(count=value) for key, value in (
        ("missing", result.missing_roots), ("errors", result.read_errors), ("large", result.skipped_large)
    ) if value]
    if result.capped:
        notices.append(words["partial"].format(count=result.scanned))
    if notices:
        parts.append(" ".join(notices))
    speech = heading if settings.get("speak") else ""
    return "\n\n".join(parts), speech
