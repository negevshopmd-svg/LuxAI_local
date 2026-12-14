"""Assemble standalone HTML from typed slides. Scripts, CSS and SVG are local, fixed code."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from random import Random

from luxai import deck_art, planet_guide as planets


_ASSETS = Path(__file__).resolve().parent / "assets"
_UI = {
    "ru": ("Назад", "Далее", "Разделы", "Правильно!", "Попробуйте ещё раз.", "Слайды"),
    "en": ("Previous", "Next", "Chapters", "Correct!", "Try again.", "Slides"),
    "ro": ("Înapoi", "Înainte", "Capitole", "Corect!", "Mai încearcă.", "Slide-uri"),
}


@dataclass(frozen=True)
class Slide:
    title: str
    body: str
    label: str = ""
    facts: tuple = ()
    answers: tuple = ()
    source: tuple = ()


def _num(n, language, precision=0):
    value = f"{n:,.{precision}f}".replace(",", "\u202f")
    return value if language == "en" else value.replace(".", ",")


def solar_chapters(language, amount):
    """At least one chapter per planet. Spread optional detail and quiz slides evenly."""
    words = planets.WORDS[language]
    chapters = []
    for i, (slug, hue, radius, year, gravity, density) in enumerate(planets.BODIES):
        name, intro, feature, detail, question, *answers = planets.GUIDE[language][i]
        facts = ((words[5], _num(radius*2, language), words[8]),
                 (words[6], _num(year*365.256, language), ""),
                 (words[7], _num(gravity, language, 2), words[9]))
        compare = ((words[5], _num(radius*2, language), words[8]),
                   (words[12], _num(planets.BODIES[2][2]*2, language), words[8]),
                   (words[10], _num(density, language, 2), words[11]))
        unit = _num(radius / planets.BODIES[2][2], language, 2)
        ratio = {"ru": f"Отношение диаметра этой планеты к диаметру Земли равно {unit}.",
                 "en": f"The ratio of this planet’s diameter to Earth’s diameter is {unit}.",
                 "ro": f"Raportul dintre diametrul acestei planete și al Pământului este de {unit}."}[language]
        pages = [Slide(name, intro, words[1], facts),
                 Slide(feature, detail, words[2], source=(f"https://science.nasa.gov/{slug}/facts/", words[14])),
                 Slide(question, "", words[3], answers=tuple(answers)),
                 Slide(name, ratio, words[4], compare, source=("https://ssd.jpl.nasa.gov/planets/phys_par.html", words[13]))]
        n = amount // 8 + (i < amount % 8)
        chapters.append((name, hue, pages[:n]))
    return words[0], chapters


def text_chapters(pairs):
    hues = ("#9dd3ff", "#ffb478", "#8ee4cc", "#e9b8ff", "#ff978f")
    return [(title, hues[i % len(hues)], [Slide(title, body)]) for i, (title, body) in enumerate(pairs)]


def _details(page, chapter):
    if page.body:
        yield f'        <p>{escape(page.body)}</p>'
    if page.facts:
        yield '        <dl>'
        for label, value, unit in page.facts:
            suffix = f' <small>{escape(unit)}</small>' if unit else ""
            yield '          <div>'
            yield f'            <dt>{escape(label)}</dt>'
            yield f'            <dd>{escape(value)}{suffix}</dd>'
            yield '          </div>'
        yield '        </dl>'
    if page.answers:
        yield '        <div class="choices">'
        for choice in range(len(page.answers)):
            index = (choice + 2 * chapter + 1) % len(page.answers)
            yield f'          <button type="button" data-answer="{str(index == 0).lower()}">'
            yield f'            <span>{chr(65 + choice)}</span> {escape(page.answers[index])}'
            yield '          </button>'
        yield '          <output class="feedback" aria-live="polite"></output>'
        yield '        </div>'
    if page.source:
        url, name = page.source
        yield f'        <a class="source" href="{url}" target="_blank" rel="noopener noreferrer">{escape(name)} ↗</a>'


def _section(index, label, hue, pages, tab, offset):
    page = pages[tab]
    ident = offset + tab
    secondary = ' class="copy secondary"' if tab or len(page.title) > 13 else ' class="copy"'
    hidden = " hidden" if ident else ""
    yield (f'    <section class="slide" data-chapter="{index}" data-hue="{hue}" '
           f'aria-labelledby="heading-{ident}"{hidden}>')
    yield f'      <div{secondary}>'
    yield f'        <h2 id="heading-{ident}" tabindex="-1">{escape(page.title)}</h2>'
    yield from _details(page, index)
    if len(pages) > 1:
        yield f'        <nav class="tabs" aria-label="{escape(label)}">'
        for k, item in enumerate(pages):
            current = ' aria-current="step"' if k == tab else ""
            yield f'          <button type="button" data-go="{offset+k}"{current}>{escape(item.label)}</button>'
        yield '        </nav>'
    yield '      </div>'
    yield '      <figure class="figure" aria-hidden="true">'
    yield '        <svg viewBox="0 0 600 600">'
    yield '          <circle cx="300" cy="300" r="263" fill="none" stroke="currentColor" opacity=".19"/>'
    yield '          <circle cx="300" cy="300" r="284" fill="none" stroke="currentColor" stroke-dasharray="1 12" opacity=".52"/>'
    yield '          <circle cx="142.2" cy="89.6" r="4" fill="currentColor"/>'
    yield f'          <use href="#art-{index}"/>'
    yield '        </svg>'
    yield '      </figure>'
    yield '    </section>'


def _top(title, total, ui):
    yield '    <header class="top">'
    yield '      <div class="identity">'
    yield '        <svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    yield '          <circle cx="24" cy="24" r="14"/>'
    yield '          <ellipse cx="24" cy="24" rx="24" ry="7" transform="rotate(-34 24 24)"/>'
    yield '          <circle cx="38" cy="9" r="2.5" fill="currentColor"/>'
    yield '        </svg>'
    yield f'        <h1>{escape(title)}</h1>'
    yield '      </div>'
    yield '      <div class="controls">'
    yield f'        <output id="counter" aria-live="polite"><b>01</b><span> / {total:02d}</span></output>'
    for name, label, path in [("previous", ui[0], "M20 12H4m7-7-7 7 7 7"), ("next", ui[1], "M4 12h16m-7-7 7 7-7 7")]:
        yield f'        <button type="button" class="arrow" id="{name}" aria-label="{label}">'
        yield '          <svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" fill="none">'
        yield f'            <path d="{path}"/>'
        yield '          </svg>'
        yield '        </button>'
    yield '      </div>'
    yield '    </header>'


def _sky():
    rng = Random(416)
    yield '<div class="sky" aria-hidden="true">'
    yield '  <svg xmlns="http://www.w3.org/2000/svg">'
    yield '    <pattern id="stars" patternUnits="userSpaceOnUse" width="610" height="535">'
    for _ in range(106):
        x, y = rng.randrange(610), rng.randrange(535)
        yield f'      <circle cx="{x}" cy="{y}" r="{.4+rng.random()**4:.2f}" fill="white" opacity="{rng.uniform(.12,.81):.2f}"/>'
    yield '    </pattern>'
    yield '    <rect width="100%" height="100%" fill="url(#stars)"/>'
    yield '  </svg>'
    yield '</div>'


def _body(title, chapters, language, kind):
    ui = _UI[language]
    yield (f'<main id="deck" data-kind="{kind}" data-right="{ui[3]}" data-again="{ui[4]}" '
           f'aria-label="{ui[5]}">')
    yield from _top(title, sum(len(pages) for _, _, pages in chapters), ui)
    offset = 0
    links = []
    for i, (name, hue, pages) in enumerate(chapters):
        for tab in range(len(pages)):
            yield from _section(i, name, hue, pages, tab, offset)
        links.append(f'      <button type="button" class="chapter" data-go="{offset}" data-chapter="{i}" title="{escape(name)}">')
        if kind == "solar":
            links.append(f'        <svg viewBox="0 0 600 600" aria-hidden="true"><use href="#art-{i}"/></svg>')
        else:
            links.append(f'        <i>{i+1:02d}</i>')
        links.extend([f'        <span>{escape(name)}</span>', '      </button>'])
        offset += len(pages)
    yield f'    <nav class="chapters" aria-label="{ui[2]}">'
    yield from links
    yield '    </nav>'
    yield '</main>'


def _illustrate(draw, amount, fixed, goal):
    # Each curve, crater or cloud band is a visible SVG primitive. A larger line
    # budget buys more detail, never blank lines, repeated comments or dead code.
    overhead = sum(len(draw(i, 0)) for i in range(amount))
    if goal:
        available = goal - fixed - overhead
        if available < 18 * amount or available > 5000:
            raise ValueError("deck_limit")
        base, extra = divmod(available, amount)
    else:
        base, extra = (134 if draw == deck_art.planet else 48), 0
    for i in range(amount):
        yield from draw(i, base + (i < extra))


def render(title, chapters, language, kind, goal=0):
    css = (_ASSETS / "deck.css").read_text(encoding="utf-8")
    js = (_ASSETS / "deck.js").read_text(encoding="utf-8")
    prefix = ['<!doctype html>', f'<html lang="{language}">', '<head>', '  <meta charset="utf-8">',
              '  <meta name="viewport" content="width=device-width, initial-scale=1">',
              f'  <title>{escape(title)}</title>', '  <style>', *css.splitlines(), '  </style>', '</head>', '<body>',
              '<svg id="sprites" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">', '<defs>']
    if kind == "solar":
        prefix.extend(deck_art.lighting())
    suffix = ['</defs>', '</svg>', *_sky(), *_body(title, chapters, language, kind),
              '<script>', *js.splitlines(), '</script>', '</body>', '</html>']
    draw = deck_art.planet if kind == "solar" else deck_art.waves
    illustration = _illustrate(draw, len(chapters), len(prefix) + len(suffix), goal)
    html = "\n".join([*prefix, *illustration, *suffix]) + "\n"
    if goal and len(html.splitlines()) != goal:
        raise ValueError("deck_limit")
    return html
