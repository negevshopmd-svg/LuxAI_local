"""Offline website copy. Structure belongs to Jarvis, never to the text model."""
from __future__ import annotations

from html.parser import HTMLParser
import re


_TOPIC = re.compile(r"\b(?:на тему|про|обо?|о|посвящ[её]нн\w+|about|on the topic of|on|despre|cu tema)\s+", re.I)
_VIBE = re.compile(r"(?:вайб[\s-]*кодинг(?:е|а)?|vibe[\s-]*coding)", re.I)
_LABEL = re.compile(r"^(?:#{1,6}\s*)?(?:\*\*|__)?(?:title|заголовок|название|titlu|"
                    r"(?:paragraph|абзац|paragraf(?:ul)?)\s*\d*|text|текст)\s*:(?:\*\*|__)?\s*", re.I)
_MARKUP = re.compile(r"<(?:!doctype\s+html|html\b|body\b|h1\b|p\b|article\b|main\b)", re.I)
_INSTRUCTIONS = {
    "ru": (
        "Напиши понятный текст для читателя сайта на русском языке. Только готовый текст, без HTML и Markdown.",
        "Тема страницы — «{}». Объясните суть в двух предложениях и приведите один пример. "
        "Используйте только общеизвестные факты. Всего до 60 слов, без заголовка.",
        "Объясни тему «{}» в трёх коротких предложениях на русском языке. Начни сразу с объяснения.",
        "В первой строке дай короткий заголовок. Затем напиши два абзаца для такой страницы: {}.",
    ),
    "ro": (
        "Scrie un text clar în limba română pentru cititorul unui site. Fără HTML sau Markdown.",
        "Tema paginii este „{}”. Explică subiectul în două propoziții și dă un exemplu concret. "
        "Folosește doar fapte bine cunoscute. Cel mult 60 de cuvinte, fără titlu.",
        "Explică tema „{}” în trei propoziții scurte în limba română. Începe direct cu explicația.",
        "Scrie un titlu scurt pe prima linie, apoi două paragrafe pentru această pagină. Cererea este „{}”.",
    ),
    "en": (
        "Write clear website copy in English for a general reader. Return only plain text, no HTML or Markdown.",
        "The topic is “{}”. Explain it in two sentences and give one concrete example. "
        "Use only well-established facts. Up to 60 words, no title.",
        "Explain “{}” in three short sentences in English. Start with the explanation.",
        "Write a short title on the first line followed by two paragraphs for this page request. Request: {}.",
    ),
}

# A worked example also makes a complete offline page when no model is available.
_VIBE_GUIDE = {
    "ru": ("Вайбкодинг", "Вайбкодинг начинается с описания того, что вы хотите получить. "
           "ИИ предлагает код, вы запускаете результат и словами объясняете, что стоит изменить.",
           "Попробуйте на примере таймера",
           ("Задача", "«Сделай таймер на 25 минут с кнопками „Старт“ и „Пауза“»."),
           ("Проверка", "Запустите таймер, нажмите паузу и проверьте, остановились ли секунды."),
           ("Доработка", "«Добавь кнопку сброса. После нажатия покажи 25:00 и жди старта».")),
    "ro": ("Vibe coding", "Descrii în cuvinte ce vrei să facă aplicația. Inteligența artificială propune codul, "
           "tu încerci rezultatul și explici ce ai vrea să schimbi.",
           "Încearcă un cronometru",
           ("Cerință", "„Creează un cronometru de 25 de minute cu butoanele Start și Pauză.”"),
           ("Verificare", "Pornește cronometrul, apasă Pauză și verifică dacă secundele s-au oprit."),
           ("Modificare", "„Adaugă un buton de resetare. La apăsare, afișează 25:00 și așteaptă pornirea.”")),
    "en": ("Vibe coding", "You describe what you want an app to do in everyday language. "
           "An AI suggests code, you try it out, then describe what you want to change.",
           "Try a countdown timer",
           ("Describe", "“Build a 25-minute timer with Start and Pause buttons.”"),
           ("Test", "Start the timer, press Pause and check that the seconds stop counting down."),
           ("Refine", "“Add a reset button. When I press it, show 25:00 and wait for me to start.”")),
}
_STUDY = {
    "ru": ("Мои заметки", "Что стоит выяснить", ("Суть", "Как объяснить тему своими словами?"),
           ("Пример", "Где это встречается в повседневной жизни?"), ("Проверка", "Какие детали ещё нужно проверить?")),
    "ro": ("Notițele mele", "Întrebări de început", ("Idee", "Cum aș explica subiectul în cuvintele mele?"),
           ("Exemplu", "Unde întâlnesc asta în viața de zi cu zi?"), ("Verificare", "Ce detalii mai am de verificat?")),
    "en": ("My notes", "Questions to explore", ("Idea", "How would I explain this in my own words?"),
           ("Example", "Where does this come up in everyday life?"), ("Check", "What details should I verify?")),
}


def topic_from(task):
    """Pull the subject out of 'write code for a site about ...', keeping names and acronyms."""
    match = _TOPIC.search(task)
    if not match:
        return ""
    value = task[match.end():].strip().rstrip(".!?").strip(' «»"„“”')
    if not value or len(value) > 140 or "\n" in value or not any(c.isalnum() for c in value):
        return ""
    return value[0].upper() + value[1:]


def prompts(task, language, retry):
    system, body, shorter, generic = _INSTRUCTIONS[language]
    topic = topic_from(task)
    if not topic:
        return system, generic.format(task)
    if _VIBE.fullmatch(topic):
        name, intro = _VIBE_GUIDE[language][:2]
        return system, (shorter if retry else body).format(name) + "\n" + intro
    return system, (shorter if retry else body).format(topic)


def example(topic, language):
    return _VIBE_GUIDE[language] if _VIBE.fullmatch(topic) else None


def describes_ai(paragraphs):
    # Some small models interpret the English word "vibe" as mood or music.
    return bool(re.search(r"\b(?:ИИ|нейросет\w*|искусственн\w+\s+интеллект\w*|AI|IA|"
                          r"inteligen[țt]\w+\s+artificial\w*|artificial intelligence|ChatGPT)\b",
                          " ".join(paragraphs), re.I))


def study_guide(language):
    return _STUDY[language]


class _VisibleCopy(HTMLParser):
    """If the model ignored the format, salvage visible copy, never executable markup or attributes."""
    _hidden = frozenset({"script", "style", "noscript", "template", "svg", "iframe"})
    _blocks = frozenset({"h1", "h2", "p", "li", "div", "br", "main", "section", "article", "body"})

    def __init__(self):
        super().__init__()
        self.hidden = []
        self.parts = []
        self.in_title = False
        self.title = []

    def handle_starttag(self, tag, attrs):
        if tag in self._hidden:
            self.hidden.append(tag)
        elif not self.hidden:
            if tag == "title":
                self.in_title = True
            if tag in self._blocks:
                self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
        elif tag == "title":
            self.in_title = False
        elif tag in self._blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            (self.title if self.in_title else self.parts).append(data)


def _heading(value):
    value = re.sub(r"^#{1,6}\s+", "", value.strip())
    for tag in ("**", "__", "*", "_"):
        if len(value) > 2 * len(tag) and value.startswith(tag) and value.endswith(tag):
            value = value[len(tag):-len(tag)].strip()
    return value


def _paragraphs(lines):
    """Split a single long paragraph only at a sentence boundary, never discard text."""
    if len(lines) != 1 or len(lines[0]) < 155:
        return lines
    text = lines[0]
    breaks = list(re.finditer(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁĂÎȘȚÂ])", text))
    if not breaks:
        return lines
    cut = min(breaks, key=lambda m: abs(m.start() - len(text) // 2))
    return [text[:cut.start()], text[cut.end():]]


def parse_copy(draft, task, language):
    """A title line is optional when the user supplied a topic. A body is always required."""
    topic = topic_from(task)
    title = ""
    if _MARKUP.search(draft):
        parser = _VisibleCopy()
        parser.feed(draft)
        parser.close()
        draft = "".join(parser.parts)
        title = "".join(parser.title).strip()
    lines = [_LABEL.sub("", line.strip()).strip() for line in draft.splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return None
    first = _heading(lines[0])
    if len(lines) > 1 and len(first) <= 150 and (not topic or not first.endswith((".", "!", "?", "…"))
                                                or first.casefold() == topic.casefold()):
        title = first
        lines.pop(0)
    title = title or topic or {"ru": "Главная", "ro": "Acasă", "en": "Home"}[language]
    text = " ".join(lines)
    if len(title) > 150 or text.casefold() in {topic.casefold(), title.casefold(), task.casefold()}:
        return None
    if len(text) < 16 or len(text.split()) < 3 or text.endswith(("…", "...", ":", ",", "—")):
        return None
    if len(lines) == 1 and len(text) < 60 and not re.search(r"[.!?]", text):
        return None
    if re.search(r"(?im)^\s*(?:#{1,6}\s+|<<<|>>>|/no_think\b|(?:system|assistant|user)\s*:)", text):
        return None
    if language == "ru" and re.search(r"[а-яё]", task, re.I) and not re.search(r"[а-яё]", text, re.I):
        return None
    if language != "ru" and re.search(r"[а-яё]", text, re.I) and not re.search(r"[a-z]", text, re.I):
        return None
    if not any(char.isalpha() for char in text):
        return None
    return title, _paragraphs(lines)
