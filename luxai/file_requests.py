"""Explicit local file destinations for chat, owner messages and voice.

The destination is taken only from the spoken command. Never use a model to
pick a path or treat the rest of the message as more desktop commands.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from luxai.fast_intents import command_text, strip_wake_name
from luxai.file_actions import ALLOWED_EXTENSIONS, parse_create_request, safe_name, take_file_location


@dataclass(frozen=True)
class FileRequest:
    operation: str
    target: str
    payload: str
    location: str = ""
    create: bool = False
    problem: str = ""
    file_type: str = ""


_VERB = re.compile(
    r"^(?:(?P<append>добавь(?:те)?|добавить|допиши(?:те)?|дописать|дополни|вставь(?:те)?|"
    r"append|add|insert|adaug[ăa]|adaugi|insereaz[ăa])|"
    r"(?P<replace>замени(?:те)?|заменить|replace|[îi]nlocuie[șs]te)|"
    r"(?P<revise>измени(?:те)?|поменяй|исправь(?:те)?|отредактируй|обнови|переделай|"
    r"edit|update|modify|fix|change|modific[ăa]|corecteaz[ăa]|editeaz[ăa])|"
    r"(?P<rewrite>перепиши(?:те)?|перезапиши|rewrite|overwrite|rescrie)|"
    r"(?P<write>напиши(?:те)?|написать|запиши(?:те)?|записать|впиши|напечатай|введи|"
    r"write|type|put|save|scrie|scrii|tasteaz[ăa]|introdu|salveaz[ăa]))\s+",
    re.I,
)
_IN = r"(?:в|во|для|in|into|to|inside|inside of|[îi]n|pentru)"
_LEAD = re.compile(rf"^(?:(?:мне\s+)?{_IN}\s+)?", re.I)
_FORMAT = r"html|хтмл|htm|txt|тхт|текстов(?:ый|ом)|text|markdown|md|csv|json|log"
_TYPED = re.compile(r"^(?:(?:this|the|that|этот|этом|новом|acest)\s+)?"
                    rf"(?:(?P<before>{_FORMAT})[ -]+(?:файл(?:е)?|file|fi[șs]ier(?:ul)?)|"
                    rf"fi[șs]ier(?:ul)?\s+(?P<after>{_FORMAT}))(?=\s|$|[,:])\s*", re.I)
_FILE = re.compile(r"^(?:(?:the|этот|этого|этом|acest)\s+)?"
                   r"(?:файл(?:е|а|ик)?|file|fi[șs]ier(?:ul)?)(?=\s|$)\s*", re.I)
_LAST = re.compile(
    r"^(?:н[её]м|него же|него|этот файл|этом файле|последн(?:ий файл|ем файле)|нов(?:ый файл|ом файле)|"
    r"(?:только что )?созданн(?:ый файл|ом файле)|тот файл|том файле|"
    r"it|(?:this|that|the (?:last|new|same|created)) file|"
    r"el|acesta|acest fi[șs]ier|fi[șs]ierul (?:acesta|creat|nou)|ultimul fi[șs]ier)"
    r"(?=$|[\s,:.!?])", re.I,
)
_QUOTED = re.compile(r'''^(?:"([^"\n]+)"|'([^'\n]+)'|«([^»\n]+)»|“([^”\n]+)”|„([^”\n]+)”)''')
_NAME = re.compile(r"^([^\s,;<>]+?(?:\s+\(\d{1,5}\))?\.[\w-]{1,20})(?=$|[\s,:;!?]|\.$)", re.I)
_SPACED = re.compile(r"^([\w-]+(?:\s+[\w()-]+){1,7}\.(?:html?|хтмл|тхт|txt|log|csv|json|md))(?=$|[\s,:;!?]|\.$)", re.I)
_APP_START = re.compile(r"^(?:discord|дискорд\w*|telegram|телеграм\w*|notepad|блокнот\w*|чат\w*|word|ворд\w*)\b", re.I)
_SUBJECT = re.compile(
    r"^(?:мне\s+)?(?:(?:простой|небольшой|короткий|a|an|the|simple|short|un|o)\s+)*"
    r"(?:код|текст|сайт|строку|фразу|запись|(?:html )?code|text|(?:web)?site|line|cod|textul|site|pagin[ăa])$", re.I)
_SPOKEN = re.compile(r"^([\w-]+)\s+(?:точка|dot|punct)\s+"
                     r"(html|хтмл|htm|txt|тхт|md|json|csv|log)\b", re.I)
_TRAILING = re.compile(rf"\s+{_IN}\s+", re.I)
_CREATE = re.compile(r"^(?:создай|создать|сделай|создайте|создавай|create|make|creeaz[ăa]|creezi|f[ăa])\s+", re.I)
_JOIN = re.compile(r"[,;]?\s+(?:и(?: затем| потом)?|затем|потом|and(?: then)?|then|[șs]i(?: apoi)?|apoi)\s+", re.I)
_LITERAL = re.compile(r"\s+(?:с текстом|с содержимым|cu textul|with (?:the )?text|containing)\b", re.I)


def _typed_suffix(typed):
    if not typed:
        return ""
    fmt = (typed["before"] or typed["after"]).casefold()
    if fmt in ("хтмл", "htm"):
        fmt = "html"
    if fmt in ("тхт", "текстовый", "текстовом", "text"):
        fmt = "txt"
    return "." + ("md" if fmt == "markdown" else fmt)


def _short_name(named, marker, lead, pronoun):
    if short := _NAME.match(named):
        return short
    if not pronoun and (marker or (lead and not _APP_START.match(named))):
        spaced = _SPACED.match(named)
        if spaced and not _TRAILING.search(spaced[1]):
            return spaced
    return None


def _reference(text, lead, operation, typed):
    marker = typed or _FILE.match(text)
    named = text[marker.end():] if marker else text
    if marker:
        named = re.sub(r"^(?:с именем|с названием|под названием|named|called|numit|cu numele)\s+", "", named, flags=re.I)
    quoted = _QUOTED.match(named)
    pronoun = _LAST.match(text)
    if quoted and (lead or marker or operation in {"revise", "rewrite"}) and re.search(r"\.[\w-]{1,20}$", quoted[0][1:-1]):
        return next(value for value in quoted.groups() if value), named[quoted.end():]
    if short := _short_name(named, marker, lead, pronoun):
        name = short[1]
        if not (marker or lead) and "." + name.rsplit(".", 1)[1].casefold() not in ALLOWED_EXTENSIONS:
            return None
        return name, named[short.end():]
    if spoken := _SPOKEN.match(named):
        stem = "index" if spoken[1].casefold() == "индекс" else spoken[1]
        return f"{stem}.{spoken[2]}", named[spoken.end():]
    if typed:
        return "@last", named
    if pronoun and (lead or " " in pronoun[0] or operation in {"revise", "rewrite"}):
        return "@last", text[pronoun.end():]
    if quoted and marker:
        return next(value for value in quoted.groups() if value), named[quoted.end():]
    if marker or (lead and re.match(r"^(?:[a-z]:[\\/]|[\\/]|\.{1,2}[\\/])", named, re.I)):
        return "", ""
    return None


def _target(text, operation):
    """Parse the head of a destination. Return None for ordinary dictation."""
    text, first = take_file_location(text)
    lead = _LEAD.match(text)
    text = text[lead.end():]
    typed = _TYPED.match(text)
    reference = _reference(text, lead[0], operation, typed)
    if reference is None:
        return None
    name, rest = reference
    if not name:
        return FileRequest(operation, "", "", problem="target")
    if name != "@last":
        try:
            name = safe_name(name)
        except ValueError:
            return FileRequest(operation, "", "", problem="unsafe")
    rest = rest.lstrip(" \r\n\t,:")
    payload, second = take_file_location(rest)
    if first and second and first != second:
        return FileRequest(operation, "", "", problem="target")
    return FileRequest(operation, name, payload, first or second, file_type=_typed_suffix(typed))


_WEB_TASK = re.compile(
    r"^(?:(?:мне|простой|простую|обычный|небольшой|красивый|a|an|simple|basic|small|un|o|simpl[ăau])\s+)*"
    r"(?:сайт|страницу|веб[ -]?(?:сайт|страницу)|(?:html[ -]?)?код|web[ -]?(?:site|page)|page|"
    r"(?:html )?code|site|pagin[ăa]|cod(?:ul)?)\b", re.I)
_THERE = re.compile(r"^(?:туда|там|there|acolo)\s+", re.I)


def _edit(command: str) -> FileRequest | None:
    match = _VERB.match(command)
    if not match:
        return None
    operation = match.lastgroup
    body = command[match.end():]
    direct = _target(body, operation)
    if direct is not None:
        return direct
    # Only infer a web file for "there" when both destination and content are unambiguous.
    there = _THERE.match(body)
    if there and operation == "write" and _WEB_TASK.match(body[there.end():]):
        return FileRequest("write", "@last", body[there.end():], file_type=".html")
    # "Write hello to Notes.txt" and "Замени «А» на «Б» в файле X.txt".
    # Do not search inside quoted data or peel off arbitrary app names.
    for split in reversed(list(_TRAILING.finditer(body))[-5:]):
        left = body[:split.start()].rstrip()
        if not left or left.count('"') % 2 or left.count("«") != left.count("»"):
            continue
        tail = _target(body[split.start():].lstrip(), operation)
        if tail and (tail.problem or tail.payload in ("", ".", "!", "?")):
            return replace(tail, payload=left)
        if tail and (operation in {"revise", "replace"} or _SUBJECT.fullmatch(left)):
            return replace(tail, payload=left + " " + tail.payload)
    return None


def _combined(command: str) -> FileRequest | None:
    """Create and populate the same file in one exclusive write, even on a name collision."""
    if not _CREATE.match(command):
        return None
    for join in _JOIN.finditer(command):
        first, second = command[:join.start()], command[join.end():]
        if _LITERAL.search(first):
            return None
        if not _VERB.match(second):
            continue
        plan = parse_create_request(first)
        if not plan or plan["action"] != "create_file":
            return None
        edit = _edit(second)
        if edit is None:
            verb = _VERB.match(second)
            payload = second[verb.end():]
            implicit_site = (verb.lastgroup == "write" and plan["target"].lower().endswith((".html", ".htm"))
                             and _WEB_TASK.match(payload))
            if implicit_site or _QUOTED.fullmatch(payload) or re.match(r"^(?:текст|text|textul)\s*:", payload, re.I):
                edit = FileRequest(verb.lastgroup, "@last", payload)
            else:
                return None
        if edit.problem or edit.operation not in {"write", "append", "rewrite"}:
            return replace(edit, problem="target")
        target_type = "." + plan["target"].rsplit(".", 1)[-1].casefold()
        if edit.file_type and edit.file_type != (".html" if target_type == ".htm" else target_type):
            return replace(edit, problem="target")
        if ((edit.target != "@last" and edit.target.casefold() != plan["target"].casefold())
                or (edit.location and edit.location != plan["location"])):
            return replace(edit, problem="target")
        return replace(edit, target=plan["target"], location=plan["location"], create=True)
    return None


def parse_file_edit(text: str, prefix="Jarvis") -> FileRequest | None:
    command = command_text(strip_wake_name(text, prefix, strip_trailing=False),
                           trim_trailing_politeness=False, normalize_unicode=False)
    return _edit(command) or _combined(command)


def file_command(text, prefix="Jarvis"):
    """Identify the whole request before aliases, extensions or command chaining."""
    return parse_file_edit(text, prefix) or parse_create_request(text, prefix)


# An explicit composition request without a destination is a chat response.
# Keep actual dictation ("type ...", "напечатай ...") and app-specific workflows separate.
_DRAFT_REQUEST = re.compile(
    r"^(?:напиши(?:те)?\s+(?:мне\s+)?(?:(?:коротк\w*|прост\w*|небольш\w*|пример|html)\s+)*"
    r"(?:рассказ|стих(?:отворение)?|историю|эссе|сочинение|статью|сайт|код(?:а)?(?=\s+(?:для|на|который|чтобы)\b))|"
    r"write\s+(?:me\s+)?(?:(?:a|an|some|short|simple|small|html|sample)\s+)*"
    r"(?:story|poem|essay|article|website|code(?=\s+(?:for|in|to|that)\b))|"
    r"scri(?:e|i)(?:-mi)?\s+(?:(?:un|o|mic[ăa]?|scurt[ăa]?|simpl[ăau])\s+)*"
    r"(?:poveste|poezie|eseu|articol|site|cod(?:ul)?(?=\s+(?:pentru|[îi]n|care)\b)))\b", re.I)
_EXTERNAL = re.compile(r"\b(?:нажми|press|apas[ăa]|notepad|блокнот\w*|word|ворд\w*|excel|powerpoint|"
                       r"discord|дискорд\w*|telegram|телеграм\w*)\b", re.I)


def is_chat_draft(text, prefix="Jarvis"):
    command = command_text(strip_wake_name(text, prefix, strip_trailing=False),
                           trim_trailing_politeness=False, normalize_unicode=False)
    return bool(_DRAFT_REQUEST.match(command) and not _EXTERNAL.search(command))
