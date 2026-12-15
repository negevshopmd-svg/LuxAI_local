"""Plan page-sized edits independently of the model's single-reply budget."""
from __future__ import annotations

from dataclasses import replace
from html import escape, unescape
import re

from luxai import deck_render, site_drafts
from luxai.file_content import FileProblem, _generate

_SLIDES = re.compile(r"\b(?:слайд\w*|презентаци\w*|diapozitiv\w*|prezentare\w*|slide(?:-?uri\w*|s|show)?|presentation)\b", re.I)
_SOLAR = re.compile(
    r"\b(?:вс(?:е|ех|ех восьми|е восемь)\s+планет\w*|солнечн\w+\s+систем\w*|(?:про|о)\s+планет(?:ы|ах)|"
    r"(?:all (?:the |eight )?|the |about )planets|solar system|(?:toate )?planete(?:le)?|sistemul(?:ui)? solar)\b", re.I)
_LINES = re.compile(r"(?<![\d.-])(\d{1,3}(?:[ \u00a0\u202f,]\d{3})+|\d+)\s*(?:строк\w*|lines?\b|(?:de )?linii\b|(?:de )?r[âa]nduri\b)", re.I)
_COUNT = re.compile(r"(?<![\d.-])(\d+)\s*(?:de\s+)?(?:слайд\w*|slides?|slide-?uri|diapozitive)\b", re.I)
_MORE = re.compile(r"\b(?:по\s*больше|больше|добав\w*|ещ[её]|more|add|mai multe|adaug[ăa])\b", re.I)
_TITLE = re.compile(r"<(?:h1|title)\b[^>]*>([^<]+)</(?:h1|title)>", re.I)
_SKIP = re.compile(
    r"\b(?:без слайд\w*|не (?:делай|добавляй|меняй)|no slides|without slides|do not|don't|"
    r"f[ăa]r[ăa] (?:slide|diapozitiv)\w*|nu (?:ad[ăa]uga|modifica))\b", re.I)
_GENERIC = {
    "ru": ("Для презентации на тему «{topic}» подготовь слайды с {first} по {last} из {total}. "
           "Для каждого напиши короткий заголовок и два конкретных предложения. Формат каждой строки — Заголовок | Текст. "
           "Без нумерации, кода и сообщений пользователю. Эти темы уже раскрыты: {done}."),
    "ro": ("Pentru prezentarea despre „{topic}” scrie slide-urile de la {first} la {last} din {total}. "
           "Dă un titlu scurt și două propoziții concrete pentru fiecare. Format pe fiecare linie — Titlu | Text. "
           "Fără numerotare, cod sau explicații. Ai tratat deja aceste subiecte: {done}."),
    "en": ("For a presentation about “{topic}” write slides {first} to {last} of {total}. "
           "Give each a short title and two concrete sentences. One slide per line in the form Title | Text. "
           "No numbering, code or preamble. Already covered: {done}."),
}


def _number(pattern, text, limit):
    match = pattern.search(text)
    if not match:
        return 0
    digits = re.sub(r"\D", "", match[1])
    if len(digits) > 6 or not 1 <= int(digits) <= limit:
        raise FileProblem("deck_limit")
    return int(digits)


def _topic(task):
    value = re.split(r"[,;]\s*(?=(?:сделай|и |добавь|продолжай|make |add |and |cu |f[ăa] |[șs]i ))",
                     task, maxsplit=1, flags=re.I)[0]
    value = re.split(r"\s+(?:на|из|cu|with|in|of)\s+\d+\s+(?:слайд|slide|diapozitiv|строк|lines|linii)",
                     value, maxsplit=1, flags=re.I)[0]
    return site_drafts.topic_from(value)


def _parse_pairs(raw, existing):
    titles = {title.casefold() for title, _ in existing}
    bodies = {body.casefold() for _, body in existing}
    for line in raw.splitlines():
        title, delimiter, body = line.strip(" |").partition("|")
        title = re.sub(r"^(?:#+\s*|\d+[.)]\s*)", "", title).strip(" *")
        body = body.strip()
        if not delimiter or not 2 <= len(title) <= 90 or not 20 <= len(body) <= 600:
            continue
        if title.casefold() in titles or body.casefold() in bodies or body.endswith(("...", "…")):
            continue
        titles.add(title.casefold())
        bodies.add(body.casefold())
        yield title, body


_ANGLES = {
    "ru": ("Знакомство", "Как это устроено", "Разновидности", "Пример из жизни", "История", "Сравнение", "Открытия", "Главная идея",
           "Причины", "Последствия", "Роль в природе", "Что измеряют", "Термины", "Наблюдения", "География", "Исследователи",
           "Технологии", "Распространённая ошибка", "Применение", "Ограничения", "Современные исследования", "Изменения", "Перспективы", "Вывод"),
    "ro": ("Introducere", "Cum funcționează", "Tipuri", "Un exemplu concret", "Istorie", "Comparație", "Descoperiri", "Ideea principală",
           "Cauze", "Efecte", "Rol în natură", "Măsurători", "Termeni", "Observații", "Geografie", "Cercetători",
           "Tehnologie", "O confuzie frecventă", "Aplicații", "Limite", "Cercetări recente", "Schimbări", "Perspective", "Concluzie"),
    "en": ("Introduction", "How it works", "Different types", "A real example", "History", "Comparison", "Discoveries", "The main idea",
           "Causes", "Effects", "Role in nature", "Measurements", "Terms", "Observations", "Geography", "Researchers",
           "Technology", "A common mistake", "Applications", "Limitations", "Current research", "Changes", "Outlook", "Conclusion"),
}


def _plain_batch(raw, existing, language):
    """Accept numbered paragraphs and separate heading/body lines from small models."""
    items = []
    pending = ""
    for line in raw.splitlines():
        if not line.strip() or "|" in line:
            continue
        words = re.sub(r"^\s*(?:[-*#]+\s*|\d+[.)]\s*)", "", line).strip(" *")
        if not words:
            continue
        if len(words) <= 82 and not words.endswith((".", "!", "?")):
            pending = words
            continue
        if len(existing) + len(items) >= 24:
            break
        title = pending or _ANGLES[language][len(existing) + len(items)]
        pending = ""
        if words.endswith((".", "!", "?")):
            items.append(f"{title} | {words}")
    return list(_parse_pairs("\n".join(items), existing))


def _one(agent, topic, language, pairs, cancelled):
    """When structured output fails, request just the next slide's prose, once."""
    if cancelled and cancelled():
        raise FileProblem("cancelled")
    title = next((t for t in _ANGLES[language][len(pairs):] if t not in {p[0] for p in pairs}), None)
    if not title:
        raise FileProblem("incomplete")
    lead = {"ru": "Текст про ", "en": "Text about ", "ro": "Text despre "}[language]
    task = lead + topic[:95] + " — " + title
    raw = _generate(agent, task, language, site=True)
    copy = site_drafts.parse_copy(raw, task, language)
    if not copy:
        raise FileProblem("incomplete")
    value = " ".join(copy[1])
    if not 20 <= len(value) <= 1000 or value.casefold() in {p[1].casefold() for p in pairs}:
        raise FileProblem("incomplete")
    pairs.append((title, value))


def _batch(agent, topic, language, total, pairs, cancelled):
    """Never send the current page to the model. Bound each attempt by four short slides."""
    if cancelled and cancelled():
        raise FileProblem("cancelled")
    end = min(total, len(pairs) + 4)
    task = _GENERIC[language].format(topic=topic, first=len(pairs)+1, last=end, total=total,
                                     done=", ".join(t for t, _ in pairs[-8:]) or "—")
    try:
        result = _generate(agent, task, language)
    except FileProblem as exc:
        if str(exc) != "incomplete":
            raise
        result = ""
    new = list(_parse_pairs(result, pairs)) or _plain_batch(result, pairs, language)
    if new:
        pairs.extend(new[:end-len(pairs)])
        return
    while len(pairs) < end:
        _one(agent, topic, language, pairs, cancelled)


def _existing(current):
    """Rearrange a short article or reuse the visible text of an earlier text deck."""
    if '<main id="deck" data-kind="text"' in current:
        pairs = re.findall(r'<h2 [^>]*>([^<]+)</h2>\s*<p>([^<]+)</p>', current)
        return [(unescape(a), unescape(b)) for a, b in pairs]
    parser = site_drafts._VisibleCopy()
    parser.feed(current)
    parser.close()
    parts = [s.strip() for s in "".join(parser.parts).splitlines() if s.strip()]
    pairs, heading = [], ""
    for line in parts:
        if len(line) <= 80 and not line.endswith((".", "!", "?")):
            heading = line
            continue
        if len(line) > 600:
            raise FileProblem("large")
        label = heading or " ".join(line.split()[:4])
        pairs.append((label, line))
        heading = ""
    return pairs


def _text_deck(task, current, language, agent, amount, cancelled):
    topic = _topic(task)
    pairs = [] if topic else _existing(current)
    if not topic:
        heading = _TITLE.search(current)
        if not pairs:
            raise FileProblem("deck_topic")
        topic = unescape(heading[1]).strip()[:140] if heading else pairs[0][0]
    if not amount:
        amount = (len(pairs) + 3 if _MORE.search(task) else max(len(pairs), 2)) if pairs else 8
    if not max(2, len(pairs)) <= amount <= 24:
        raise FileProblem("deck_limit")
    while len(pairs) < amount:
        _batch(agent, topic, language, amount, pairs, cancelled)
    return topic, deck_render.text_chapters(pairs)


_FIELD = re.compile(
    r"^(?:the )?(?P<field>заголовок|текст|title|text|titlu[l]?|textul)\s+(?:(?:of|on)\s+)?"
    r"(?:слайда|slide|slide-ului|diapozitivului)\s*№?\s*(\d{1,3})\s+(?:на|to|cu|[îi]n)\s+(.+)$", re.I)


def _slide_field(current, match):
    """Address only a single known slide. Never regenerate the deck for a small text edit."""
    from luxai.file_content import _unquote
    value = _unquote(match[3])
    tag = "p" if match["field"].casefold() in ("текст", "text", "textul") else "h2"
    marker = f'<h2 id="heading-{int(match[2])-1}"'
    start = current.find(marker)
    end = current.find("</section>", start)
    if start < 0 or end < 0 or not value.strip() or len(value) > (120 if tag == "h2" else 1000):
        raise FileProblem("format")
    edited, count = re.subn(rf"(<{tag}\b[^>]*>)[^<]*(</{tag}>)", lambda m: m[1] + escape(value) + m[2],
                            current[start:end])
    if count != 1:
        raise FileProblem("format")
    return current[:start] + edited + current[end:]


def _restore_solar_text(current, chapters):
    """Carry over the user's slide text by planet and position when adding comparisons."""
    for i, (_, _, pages) in enumerate(chapters):
        blocks = re.findall(rf'<section class="slide" data-chapter="{i}"[^>]*>(.*?)</section>', current, re.S)
        for j, block in enumerate(blocks[:len(pages)]):
            old_title = re.search(r"<h2 [^>]*>([^<]+)</h2>", block)
            body = re.search(r"<p>([^<]+)</p>", block)
            if old_title:
                pages[j] = replace(pages[j], title=unescape(old_title[1]),
                                   body=unescape(body[1]) if body else pages[j].body)


def _solar(task, current, language, amount, solar, existing_solar, previous):
    if not amount:
        amount = (previous+8 if existing_solar and not solar and _MORE.search(task)
                  else max(previous if existing_solar else 0, 24 if _MORE.search(task) else 16))
    if not 8 <= amount <= 32:
        raise FileProblem("deck_limit")
    title, chapters = deck_render.solar_chapters(language, amount)
    if existing_solar and not solar:
        _restore_solar_text(current, chapters)
        if heading := re.search(r"<h1>([^<]+)</h1>", current):
            title = unescape(heading[1])
    return title, chapters


def _extend(task, current, language, agent, amount, cancelled, solar, existing_solar, previous, goal):
    """An append always adds to the saved deck, even when the subject is repeated."""
    if match := re.search(r'<html lang="(ru|ro|en)"', current):
        language = match[1]
    topic = _topic(task)
    total = previous + (amount or (8 if existing_solar else 3))
    if total > (32 if existing_solar else 24):
        raise FileProblem("deck_limit")
    if existing_solar:
        if topic and not solar:
            raise FileProblem("deck_topic_mismatch")
        _, chapters = deck_render.solar_chapters(language, total)
    else:
        pairs = _existing(current)
        if not pairs or len(pairs) != previous:
            raise FileProblem("format")
        heading = _TITLE.search(current)
        topic = topic or (unescape(heading[1]).strip()[:140] if heading else pairs[0][0])
        while len(pairs) < total:
            _batch(agent, topic, language, total, pairs, cancelled)
        chapters = deck_render.text_chapters(pairs)
    if cancelled and cancelled():
        raise FileProblem("cancelled")
    try:
        result = deck_render.extend(current, chapters, "solar" if existing_solar else "text", previous, total)
    except ValueError as exc:
        raise FileProblem("format") from exc
    if goal and len(result.splitlines()) != goal:
        raise FileProblem("deck_limit")
    return result


def build_if_requested(task, current, language, agent, cancelled, *, append=False):
    """Return None for ordinary edits, including literal appends and simple title changes."""
    if _SKIP.search(task):
        return None
    existing = '<main id="deck" data-kind="' in current
    if existing and (field := _FIELD.fullmatch(task)):
        return _slide_field(current, field)
    wants_slides = bool(_SLIDES.search(task))
    solar = bool(_SOLAR.search(task))
    existing_solar = '<main id="deck" data-kind="solar"' in current
    if not (wants_slides or ((solar or existing) and _LINES.search(task))):
        return None
    if len(task) > 1500:
        raise FileProblem("large")
    if cancelled and cancelled():
        raise FileProblem("cancelled")
    goal = _number(_LINES, task, 7000)
    amount = _number(_COUNT, task, 32)
    previous = current.count('<section class="slide" ') if existing else 0
    if existing and (append or re.match(r"^(?:добав\w*|add|append|adaug[ăa])\b", task, re.I)):
        if not previous:
            raise FileProblem("format")
        return _extend(task, current, language, agent, amount, cancelled, solar, existing_solar, previous, goal)
    if existing and not solar and not _topic(task) and not (amount or goal or _MORE.search(task)):
        raise FileProblem("format")
    if solar or (existing_solar and not _topic(task)):
        kind = "solar"
        title, chapters = _solar(task, current, language, amount, solar, existing_solar, previous)
    else:
        kind = "text"
        title, chapters = _text_deck(task, current, language, agent, amount, cancelled)
    if cancelled and cancelled():
        raise FileProblem("cancelled")
    try:
        return deck_render.render(title, chapters, language, kind, goal)
    except ValueError as exc:
        raise FileProblem("deck_limit") from exc
