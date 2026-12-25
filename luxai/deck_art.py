"""Original offline SVG illustrations. One reusable drawing per chapter."""
from __future__ import annotations

from math import cos, pi, sin, sqrt
from random import Random


_PALETTES = (
    ("#b4a69a", "#e6d5c6", "#765d52", "#675e58"),
    ("#d98e36", "#ffe5af", "#fbb75e", "#8d502c"),
    ("#1762a7", "#eeffff", "#76bae8", "#4c9281"),
    ("#c15938", "#e59868", "#883a26", "#5a372f"),
    ("#e6c095", "#ffe2ba", "#bd7844", "#88432b"),
    ("#d3ad78", "#fff0ce", "#c28e55", "#b27333"),
    ("#74cecc", "#c9ffff", "#b7e7ec", "#65b9bf"),
    ("#1e59be", "#99d3ff", "#487cdc", "#183d97"),
)
_LAND = (
    "M155 80L238 40 315 75 350 103 327 135 271 140 254 169 227 152 193 181 162 153 122 151Z",
    "M353 113L409 77 511 131 564 222 532 288 462 280 451 257 424 274 452 322 406 329 376 271 340 257 325 230 268 207 281 179 323 183 348 146Z",
    "M228 218L294 218 317 245 357 248 380 303 410 325 370 362 358 421 308 469 286 391 255 358 186 341 171 303 182 250Z",
    "M36 178L87 100 146 137 118 204 90 199 132 223 109 265 64 247Z",
    "M55 295L112 277 148 319 166 360 117 440 75 479 109 397 84 364Z",
    "M378 419L394 380 399 415 388 440Z",
    "M116 508Q284 478 444 511L465 567 146 560Z",
)


def lighting():
    return """<radialGradient id="shadow" cx="24%" cy="21%" r="80%">
  <stop stop-color="#fff2df" stop-opacity=".32"/>
  <stop offset=".35" stop-color="#442713" stop-opacity="0"/>
  <stop offset=".6" stop-color="#100e18" stop-opacity=".28"/>
  <stop offset=".81" stop-color="#060911" stop-opacity=".89"/>
  <stop offset="1" stop-color="#02050a" stop-opacity=".99"/>
</radialGradient>
<linearGradient id="edge" x2=".85" y2=".65">
  <stop stop-color="#ffffff" stop-opacity=".78"/>
  <stop offset=".55" stop-color="#ffedda" stop-opacity=".32"/>
  <stop offset=".91" stop-color="#8b9fce" stop-opacity=".05"/>
</linearGradient>
<radialGradient id="pit" cx=".72" cy=".73" r=".78">
  <stop stop-color="#f7e3ca" stop-opacity=".34"/>
  <stop offset=".64" stop-color="#653620" stop-opacity=".14"/>
  <stop offset=".86" stop-color="#170f0e" stop-opacity=".63"/>
  <stop offset=".97" stop-color="#fff7ed" stop-opacity=".66"/>
  <stop offset="1" stop-color="#665852" stop-opacity=".12"/>
</radialGradient>
<clipPath id="disc"><circle cx="300" cy="300" r="228"/></clipPath>
<filter id="rock" x="-10%" y="-10%" width="120%" height="120%" color-interpolation-filters="sRGB">
  <feTurbulence type="fractalNoise" baseFrequency=".032" numOctaves="6" seed="9" result="rockNoise"/>
  <feColorMatrix in="rockNoise" type="saturate" values="0"/>
  <feComponentTransfer>
    <feFuncR type="linear" slope="3.9" intercept="-1.46"/>
    <feFuncG type="linear" slope="3.9" intercept="-1.46"/>
    <feFuncB type="linear" slope="3.9" intercept="-1.46"/>
    <feFuncA type="linear" slope="0" intercept="1"/>
  </feComponentTransfer>
</filter>
<filter id="flow" x="-15%" y="-15%" width="130%" height="130%">
  <feTurbulence type="fractalNoise" baseFrequency=".017 .032" numOctaves="4" seed="4" result="wind"/>
  <feDisplacementMap in="SourceGraphic" in2="wind" scale="34" xChannelSelector="R" yChannelSelector="G"/>
</filter>
<filter id="cloud">
  <feTurbulence type="fractalNoise" baseFrequency=".009 .018" numOctaves="5" seed="3"/>
  <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  4 0 0 0 -1.97"/>
</filter>""".splitlines()


def _crater(rng, index, body):
    """Foreshorten impact marks near the limb, including their raised rims."""
    angle = rng.uniform(0, 2 * pi)
    d = 226 * sqrt(rng.random())
    x, y = 300 + d * cos(angle), 300 + d * sin(angle)
    radius = (3 + 31 * rng.random()) if index < 14 else 1 + 14 * rng.random() ** 3
    ratio = sqrt(1 - (d / 228) ** 2)
    opacity = rng.uniform(.42, .97) if body == 0 else rng.uniform(.12, .55)
    return (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{radius * ratio:.1f}" ry="{radius:.1f}" '
            f'transform="rotate({angle*180/pi:.2f} {x:.1f} {y:.1f})" fill="url(#pit)" opacity="{opacity:.2f}"/>')


def _cloud(rng, index, count, body):
    y = 300 + 228 * sin(((index + .5) / count - .5) * pi)
    bend = rng.uniform(3, 15) if body in (4, 5, 6, 7) else rng.uniform(-85, 72)
    base, light, mid, dark = _PALETTES[body]
    color = rng.choice((base, light, mid, dark))
    opacity = rng.uniform(.11, .65) if body in (1, 4) else rng.uniform(.04, .26)
    if body == 4:
        color = rng.choice((light, base, mid) if sin(y * .085) > -.48 else (dark, mid))
    if body == 2:
        color, opacity = "#ffffff", rng.uniform(.09, .62)
    width = max(1.0, 480 / count * rng.uniform(.35, 2))
    x = rng.uniform(40, 470) if body in (2, 7) else 5
    end = rng.uniform(x+22, 592) if x != 5 else 595
    return (f'<path d="M{x:.1f} {y:.1f}q{(end-x)/2:.1f} {bend:.1f} {end-x:.1f} 0" '
            f'stroke="{color}" stroke-width="{width:.1f}" opacity="{opacity:.2f}" fill="none"/>')


def _rings(front):
    """Two halves, so the globe hides only the far side."""
    sweep = 0 if front else 1
    for radius, thickness, color in [(209, 10, "#705d53"), (222, 13, "#e7c899"), (238, 18, "#f4dcaf"),
                                     (251, 6, "#a99b85"), (264, 8, "#e1d6b9"), (274, 9, "#c4b098"),
                                     (283, 3, "#9e8f79"), (292, 1, "#f4ce91")]:
        yield (f'<path d="M{300-radius} 300a{radius} {radius*.23:.1f} 0 0 {sweep} {radius*2} 0" '
               f'stroke="{color}" stroke-width="{thickness}" fill="none" opacity=".85"/>')


def planet(index, resolution):
    """Resolution controls the number of visible surface features at export."""
    rng = Random(804 + index)
    base = _PALETTES[index][0]
    lines = [f'<g id="art-{index}" transform="rotate({(-15, -37, -11, 14, -9, -21, 76, -19)[index]} 300 300)">']
    if index == 5:
        lines.extend(_rings(False))
        lines.append('<g transform="translate(90 90) scale(.7)">')
    lines.extend(['<g clip-path="url(#disc)">', f'<circle cx="300" cy="300" r="228" fill="{base}"/>'])
    if index in (0, 2, 3):
        lines.append('<path d="M60 60h480v480H60z" filter="url(#rock)" opacity=".47" style="mix-blend-mode:overlay"/>')
    if index == 2:
        lines.extend(f'<path d="{d}" fill="#689774" filter="url(#flow)"/>' for d in _LAND)
        lines.append('<path d="M60 60h480v480H60z" filter="url(#cloud)" opacity=".85"/>')
    if index == 3:
        lines.append('<path d="M50 130Q230 30 359 95T550 100V0H50Z" filter="url(#flow)" fill="#f4eeeb"/>')
        lines.append('<path d="M150 240q100-34 130 17t138 80q-97 24-179-4z" fill="#572619" opacity=".55" filter="url(#flow)"/>')
    if index in (0, 3):
        lines.extend(_crater(rng, i, index) for i in range(resolution))
    else:
        lines.append('<g filter="url(#flow)">')
        lines.extend(_cloud(rng, i, resolution, index) for i in range(resolution))
        if index == 4:
            for rx, ry, color in [(62, 31, "#efd1a6"), (53, 24, "#b45530"), (40, 19, "#df8453"), (28, 12, "#bb4a31")]:
                lines.append(f'<ellipse cx="218" cy="368" rx="{rx}" ry="{ry}" fill="{color}"/>')
        lines.append('</g>')
    lines.extend(['</g>', '<circle cx="300" cy="300" r="228" fill="url(#shadow)" stroke="url(#edge)" stroke-width="2"/>'])
    if index == 5:
        lines.append('</g>')
        lines.extend(_rings(True))
    lines.append('</g>')
    return lines


def waves(index, resolution):
    """Parametric illustration for a text chapter without its own imagery."""
    angle = 20 + index * 13
    lines = [f'<g id="art-{index}" transform="rotate({angle} 300 300)" fill="none" stroke="currentColor">']
    for i in range(resolution):
        t = i / max(resolution - 1, 1)
        scale = 1 + .18 * sin(pi * 3 * t + index)
        x, y = 100 + 400 * t, 300 + 55 * sin(pi * 2 * t)
        lines.append(f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{63*scale:.2f}" ry="{166*scale:.2f}" '
                     f'transform="rotate({t*180:.2f} {x:.2f} {y:.2f})" opacity="{min(.82,60/resolution):.3f}"/>')
    return [*lines, "</g>"]
