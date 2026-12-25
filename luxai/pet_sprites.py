"""Desktop pet pixel art (0.4.4j): five original characters drawn from code, no image files.

Every frame is built from simple shapes (ellipses, rectangles, a few hand-placed pixels), shaded, outlined
and decorated (eyes, mouth, accessories, effects) on a 40×40 canvas. ``pose_for`` turns an animation and a
step number into a ``Pose``; ``render`` turns a pose into ``{(x, y): (r, g, b, a)}``. Pure Python, no Qt:
the window (``luxai/pet.py``) only converts the pixels to an image and scales them up without smoothing.

The character sits in a 32×32 area at (OX, OY); the margin above and at the sides is for hats, notes,
«Zz» and the other effects. The bottom row (y = 39) is where the feet (or tentacle tips) touch the ground.
"""
from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass, replace

W = H = 40
OX, OY = 4, 8
CHARACTERS = ("jelly", "girl", "cat", "robot", "ghost")
FLOATERS = frozenset({"jelly", "ghost"})   # fly anywhere; the others walk on the taskbar and window tops


def _rgb(value: str) -> tuple[int, int, int]:
    value = str(value or "").lstrip("#")
    try:
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except (ValueError, IndexError):
        return 106, 92, 255


def _mix(color, other, amount: float) -> tuple[int, int, int]:
    a, b = _rgb(color) if isinstance(color, str) else color, _rgb(other) if isinstance(other, str) else other
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def _accent(main: str) -> tuple[int, int, int]:
    """A friendly second colour that goes with ``main`` (tentacles, headphones, notes)."""
    r, g, b = (part / 255 for part in _rgb(main))
    hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
    r, g, b = colorsys.hsv_to_rgb((hue - 0.19) % 1.0, max(0.45, sat * 0.75), max(0.85, val))
    return int(r * 255), int(g * 255), int(b * 255)


COMMON = {
    "k": "#151522", "w": "#ffffff", "m": "#5c1f33", "tg": "#ff7a95", "pk": "#ff8fb3",
    "red": "#e5383b", "red_d": "#a4161a", "fur": "#f8f9fa", "fur_d": "#cfd4dd",
    "hat": "#ffc533", "hat_d": "#d99a00", "hat_l": "#ffe48f", "hp": "#2c2f3a",
    "muff": "#ffb3cf", "muff_d": "#e3849f", "z": "#e4ecff", "spark": "#ffe066", "bang": "#ffd23f",
    "bubble": "#c4f6ff", "crumb": "#a06a35", "gum": "#ff8fc8", "fo": "#20243a", "scan": "#7ff9ff",
    "gold": "#ffd34d",
}


def palette(character: str, main: str) -> dict:
    """Colour keys → (r, g, b). ``main`` is the «Основной цвет» chosen in the settings."""
    base = _rgb(main)
    accent = _accent(main)
    colors = {key: _rgb(value) for key, value in COMMON.items()}
    colors.update({
        "b": base, "l1": _mix(base, "#ffffff", 0.32), "l2": _mix(base, "#ffffff", 0.58), "hi": _mix(base, "#ffffff", 0.85),
        "d1": _mix(base, "#000000", 0.28), "ol": _mix(base, "#000000", 0.62),
        "ta": accent, "tb": _mix(accent, "#ffffff", 0.35), "tl": _mix(accent, "#ffffff", 0.7), "hp_c": accent,
        "note": _mix(accent, "#ffffff", 0.25),
    })
    if character == "ghost":
        colors.update({"gw": _rgb("#f3f5ff"), "gs": _rgb("#c9d0ea"), "gh": _rgb("#ffffff"), "ol": _mix(base, "#000000", 0.45)})
    elif character == "cat":
        colors.update({"f": _rgb("#f2a03d"), "fl": _rgb("#ffd08c"), "fd": _rgb("#c66f22"), "ol": _rgb("#5a2c10"),
                       "col": base, "col_d": _mix(base, "#000000", 0.3), "wh": _rgb("#fff4e6")})
    elif character == "robot":
        colors.update({"mt": _rgb("#b8c2d6"), "mt_d": _rgb("#7d879c"), "scr": _rgb("#151b2e"), "eye": _rgb("#5ff3ff"),
                       "led1": _rgb("#7dff9a"), "led2": _rgb("#ff6b6b"), "bulb": _rgb("#ff5a5a"), "bulb2": _rgb("#ffd34d")})
    elif character == "girl":
        colors.update({"hr": _rgb("#3a2440"), "hr_l": _rgb("#5e3d6b"), "sk": _rgb("#ffd9c4"), "sk_d": _rgb("#f0b9a0"),
                       "ol": _rgb("#2a1a22"), "shoe": _rgb("#2b2b3a")})
    return colors


@dataclass(frozen=True)
class Pose:
    dy: int = 0              # the whole body up (−) or down (+)
    squash: int = 0          # +1 flatter and wider, −1 taller (jelly bell, ghost)
    eyes: str = "open"       # open blink happy closed wide dizzy focus
    look: int = 0            # pupils −1 left, +1 right; −2 = up
    mouth: str = "smile"     # smile grin open o flat small chew none
    arms: str = "down"       # down up wave wave2 out hold
    legs: str = "stand"      # stand step_a step_b sit sit_a sit_b tuck
    phase: int = 0           # 0..15 secondary motion: tentacles, tail, hem
    acc: tuple = ()          # santa scarf hardhat headphones earmuffs
    fx: tuple = ()           # zz notes dots bang sparkle waves talk bubbles crumbs stars gum scan
    step: int = 0            # animation step for the effects
    alpha: int = 255
    turn: int = 0            # quarter turns (salto)
    blush: bool = True
    sitting: bool = False


# Where the face and the accessories go, in the 32×32 area: eye row, left eye x (2 wide), mouth row,
# top of the head, half head width, neck row, ear row, row of the seat when sitting on an edge.
LAYOUT = {
    "jelly": {"ey": 11, "ex": 11, "my": 15, "top": 5, "half": 9, "neck": 17, "ear": 11, "seat": 16},
    "ghost": {"ey": 10, "ex": 11, "my": 14, "top": 3, "half": 9, "neck": 18, "ear": 11, "seat": 24},
    "cat": {"ey": 10, "ex": 11, "my": 13, "top": 5, "half": 8, "neck": 17, "ear": 11, "seat": 27},
    "robot": {"ey": 9, "ex": 12, "my": 12, "top": 5, "half": 8, "neck": 17, "ear": 10, "seat": 26},
    "girl": {"ey": 12, "ex": 12, "my": 16, "top": 3, "half": 9, "neck": 19, "ear": 12, "seat": 27},
}


class Canvas:
    def __init__(self):
        self.px: dict[tuple[int, int], str] = {}

    def put(self, x: int, y: int, key: str):
        if 0 <= x < W and 0 <= y < H and key:
            self.px[(x, y)] = key

    def outline(self, key: str = "ol"):
        ring = set()
        for (x, y) in self.px:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                point = (x + dx, y + dy)
                if point not in self.px and 0 <= point[0] < W and 0 <= point[1] < H:
                    ring.add(point)
        for point in ring:
            self.px[point] = key

    def stamp(self, other: "Canvas"):
        self.px.update(other.px)


class Pen:
    """Draws in the character's 32×32 coordinates, moved by the pose's ``dy``."""

    def __init__(self, canvas: Canvas, dy: int = 0):
        self.canvas, self.dx, self.dy = canvas, OX, OY + dy

    def put(self, x, y, key):
        self.canvas.put(int(x) + self.dx, int(y) + self.dy, key)

    def mirror(self, x, y, key):
        """Both sides: the body is symmetric around the line between x = 15 and x = 16."""
        self.put(x, y, key)
        self.put(31 - x, y, key)

    def rect(self, x1, y1, x2, y2, key):
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                self.put(x, y, key)

    def ellipse(self, cx, cy, rx, ry, shade, rows=None):
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            if rows is not None and not rows[0] <= y <= rows[1]:
                continue
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0:
                    key = shade(x, y) if callable(shade) else shade
                    self.put(x, y, key)


def _soft_shade(cx, cy, rx, ry, base="b", light="l1", dark="d1", hi="hi"):
    def shade(x, y):
        u, v = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
        if (u + 0.45) ** 2 + (v + 0.5) ** 2 < 0.05:
            return hi
        if u + v > 0.75 or v > 0.62:
            return dark
        if u + v < -0.45:
            return light
        return base
    return shade


# -- faces -----------------------------------------------------------------------------------------
def _eyes(pen: Pen, layout: dict, pose: Pose, ink: str = "k"):
    ey, left = layout["ey"], layout["ex"]
    look = pose.look if pose.look in (-1, 0, 1) else 0
    up = -1 if pose.look == -2 else 0
    for base_x in (left, 30 - left):
        x0 = base_x + look
        y0 = ey + up
        if pose.eyes in ("open", "focus"):
            rows = range(y0 + 1, y0 + 3) if pose.eyes == "focus" else range(y0, y0 + 3)
            for y in rows:
                pen.put(x0, y, ink)
                pen.put(x0 + 1, y, ink)
            if ink == "k":
                pen.put(x0 + (1 if look > 0 else 0), rows[0], "w")
        elif pose.eyes == "blink":
            for x in range(x0 - 1, x0 + 3):
                pen.put(x, y0 + 2, ink)
        elif pose.eyes == "happy":
            for x, y in ((x0 - 1, y0 + 2), (x0, y0 + 1), (x0 + 1, y0 + 1), (x0 + 2, y0 + 2)):
                pen.put(x, y, ink)
        elif pose.eyes == "closed":
            for x, y in ((x0 - 1, y0 + 1), (x0, y0 + 2), (x0 + 1, y0 + 2), (x0 + 2, y0 + 1)):
                pen.put(x, y, ink)
        elif pose.eyes == "wide":
            for y in range(y0 - 1, y0 + 3):
                for x in range(x0 - 1, x0 + 2):
                    edge = y in (y0 - 1, y0 + 2) or x in (x0 - 1, x0 + 1)
                    pen.put(x, y, ink if edge else "w")
            pen.put(x0, y0 + 1, ink)
        elif pose.eyes == "dizzy":
            for x, y in ((x0 - 1, y0), (x0 + 1, y0), (x0, y0 + 1), (x0 - 1, y0 + 2), (x0 + 1, y0 + 2)):
                pen.put(x, y, ink)


def _mouth(pen: Pen, layout: dict, pose: Pose, ink: str = "m"):
    my = layout["my"]
    kind = pose.mouth
    if kind == "chew":
        kind = "o" if pose.step % 2 else "flat"
    cells = {
        "smile": ((14, my, ink), (15, my + 1, ink), (16, my + 1, ink), (17, my, ink)),
        "grin": ((14, my, ink), (15, my, ink), (16, my, ink), (17, my, ink), (15, my + 1, "tg"), (16, my + 1, "tg")),
        "open": ((15, my, ink), (16, my, ink), (15, my + 1, "tg"), (16, my + 1, "tg")),
        "o": ((15, my, ink), (16, my, ink), (15, my + 1, ink), (16, my + 1, ink)),
        "flat": ((14, my, ink), (15, my, ink), (16, my, ink), (17, my, ink)),
        "small": ((15, my, ink), (16, my, ink)),
    }.get(kind, ())
    for x, y, key in cells:
        pen.put(x, y, key)


def _cheeks(pen: Pen, layout: dict, pose: Pose):
    if pose.blush:
        x = layout["ex"] - 2
        pen.mirror(x, layout["ey"] + 3, "pk")
        pen.mirror(x + 1, layout["ey"] + 3, "pk")


# -- characters ------------------------------------------------------------------------------------
def _draw_jelly(canvas: Canvas, pose: Pose):
    pen = Pen(canvas, pose.dy)
    sq = max(-1, min(1, pose.squash))
    cx, cy, rx, ry = 16.0, 13.0, 9.0 + sq, 8.0 - sq
    bottom = 15
    pen.ellipse(cx, cy, rx, ry, _soft_shade(cx, cy, rx, ry), rows=(0, bottom))
    for x in range(int(cx - rx) + 1, int(cx + rx) - 1):  # scalloped rim
        if (x - 16) % 3 != 1:
            pen.put(x, bottom + 1, "l1")
    for x, y in ((19, 7), (21, 9), (16, 6)):  # three glowing spots on the bell
        pen.put(x, y + sq, "l2")
    sitting = pose.sitting
    for index, (base, length) in enumerate(((10, 8), (14, 11), (17, 11), (21, 8))):
        for k in range(length):
            amp = 0.6 if sitting else 1.5
            sway = round(amp * math.sin(pose.phase / 16 * 2 * math.pi + index * 1.4 + k * 0.6) * min(1.0, k / 3))
            key = "tl" if k == length - 1 else ("tb" if k % 3 == 1 else "ta")
            pen.put(base + sway, bottom + 2 + k - (sq if k else 0), key)
    canvas.outline("ol")
    layout = LAYOUT["jelly"]
    _eyes(pen, layout, pose)
    _cheeks(pen, layout, pose)
    _mouth(pen, layout, pose)
    if pose.arms in ("wave", "wave2", "up"):  # a tentacle waves next to the bell
        lift = 0 if pose.arms == "wave" else 1
        side = Canvas()
        sp = Pen(side, pose.dy)
        for k, (x, y) in enumerate(((26, 14), (27, 13 - lift), (28, 12 - lift), (28, 11 - lift), (29, 10 - lift))):
            sp.put(x, y, "tb" if k % 2 else "ta")
        if pose.arms == "up":
            for k, (x, y) in enumerate(((5, 14), (4, 12), (3, 11), (3, 10), (2, 9))):
                sp.put(x, y, "tb" if k % 2 else "ta")
        side.outline("ol")
        canvas.stamp(side)


def _draw_ghost(canvas: Canvas, pose: Pose):
    pen = Pen(canvas, pose.dy)
    sq = max(-1, min(1, pose.squash))
    cx = 16.0
    shade = _soft_shade(cx, 13, 9, 11, base="gw", light="gh", dark="gs", hi="gh")
    pen.ellipse(cx, 12.0, 9.0 + sq, 9.0, shade, rows=(0, 12))
    hem = 23 - sq
    for y in range(12, hem + 1):
        for x in range(7 - sq, 25 + sq):
            pen.put(x, y, shade(x, y))
    for x in range(7 - sq, 25 + sq):  # wavy hem, moving with the phase
        if ((x + pose.phase // 2) // 2) % 2 == 0:
            pen.put(x, hem + 1, "gs")
            pen.put(x, hem + 2, "gs" if x > 16 else "gw")
        else:
            pen.put(x, hem + 1, "gw")
    if pose.arms in ("up",):
        pen.put(5, 11, "gw"), pen.put(6, 12, "gw"), pen.put(26, 11, "gw"), pen.put(25, 12, "gw")
    elif pose.arms in ("wave", "wave2"):
        high = pose.arms == "wave"
        pen.put(5, 16, "gw"), pen.put(6, 16, "gw")
        pen.put(26, 12 if high else 13, "gw"), pen.put(25, 13 if high else 14, "gw")
    else:
        pen.put(5, 16, "gw"), pen.put(6, 16, "gw"), pen.put(26, 16, "gw"), pen.put(25, 16, "gw")
        pen.put(6, 17, "gs"), pen.put(25, 17, "gs")
    canvas.outline("ol")
    layout = LAYOUT["ghost"]
    _eyes(pen, layout, pose)
    _cheeks(pen, layout, pose)
    _mouth(pen, layout, pose)


def _legs(pen: Pen, pose: Pose, left: int, right: int, top: int, length: int, key: str, foot: str, wide_foot: bool = False):
    lifts = {"step_a": (1, 0), "step_b": (0, 1), "sit_a": (1, 0), "sit_b": (0, 1), "tuck": (2, 2)}.get(pose.legs, (0, 0))
    for x0, lift in ((left, lifts[0]), (right, lifts[1])):
        bottom = top + length - lift
        pen.rect(x0, top, x0 + 1, bottom - 1, key)
        if wide_foot:
            pen.rect(x0 - (1 if x0 < 16 else 0), bottom, x0 + (2 if x0 >= 16 else 1), bottom, foot)
        else:
            pen.rect(x0, bottom, x0 + 1, bottom, foot)


def _arms(pen: Pen, pose: Pose, x_left: int, top: int, key: str, hand: str):
    """Short arms on both sides; ``x_left`` is the left arm's first column (the right one is mirrored)."""
    x_right = 30 - x_left
    if pose.arms == "up":
        pen.rect(x_left - 1, top - 5, x_left, top - 2, key), pen.rect(x_left - 1, top - 6, x_left, top - 6, hand)
        pen.rect(x_right, top - 5, x_right + 1, top - 2, key), pen.rect(x_right, top - 6, x_right + 1, top - 6, hand)
        return
    pen.rect(x_left, top, x_left + 1, top + 2, key), pen.rect(x_left, top + 3, x_left + 1, top + 3, hand)
    if pose.arms in ("wave", "wave2"):
        high = 6 if pose.arms == "wave" else 4
        pen.rect(x_right + 1, top - high + 1, x_right + 2, top - 1, key)
        pen.rect(x_right + 1, top - high, x_right + 2, top - high, hand)
    elif pose.arms == "hold":
        pen.rect(x_right - 1, top - 1, x_right, top + 1, key), pen.rect(x_right - 2, top - 2, x_right - 1, top - 2, hand)
    elif pose.arms == "out":
        pen.rect(x_left - 2, top - 1, x_left - 1, top, key)
        pen.rect(x_right, top, x_right + 1, top + 2, key), pen.rect(x_right + 2, top - 1, x_right + 3, top, key)
    else:
        pen.rect(x_right, top, x_right + 1, top + 2, key), pen.rect(x_right, top + 3, x_right + 1, top + 3, hand)


def _draw_cat(canvas: Canvas, pose: Pose):
    pen = Pen(canvas, pose.dy)
    body = _soft_shade(16, 22, 6, 5.5, base="f", light="fl", dark="fd", hi="fl")
    wag = (0, 1, 1, 0, -1, -1)[pose.phase % 6]
    for k, (x, y) in enumerate(((22, 25), (23, 24), (24, 23), (25, 22), (25 + wag, 21), (25 + wag, 20), (24 + wag, 19))):
        pen.put(x, y, "fl" if k == 6 else ("fd" if k % 2 else "f"))
    _legs(pen, pose, 12, 18, 26, 4, "f", "fl")
    pen.ellipse(16, 22, 6, 5.5, body)
    pen.ellipse(16, 23.5, 3, 3.2, "fl")
    _arms(pen, pose, 9, 19, "f", "fl")
    head = _soft_shade(16, 11, 8, 6.5, base="f", light="fl", dark="fd", hi="fl")
    for y, (x1, x2) in enumerate(((9, 9), (9, 10), (9, 11), (9, 12)), start=1):  # ears
        for x in range(x1, x2 + 1):
            pen.mirror(x, y + 1, "f")
    pen.ellipse(16, 11, 8, 6.5, head)
    for x, y in ((10, 3), (10, 4), (11, 4)):
        pen.mirror(x, y, "pk")
    for x, y in ((15, 5), (15, 6), (12, 6)):  # stripes on the forehead
        pen.mirror(x, y, "fd")
    pen.rect(11, 17, 20, 17, "col")  # collar in the main colour, with a little bell
    canvas.outline("ol")
    pen.put(15, 18, "gold"), pen.put(16, 18, "gold")
    layout = LAYOUT["cat"]
    _eyes(pen, layout, pose)
    _cheeks(pen, layout, pose)
    pen.put(15, layout["my"] - 1, "pk"), pen.put(16, layout["my"] - 1, "pk")
    _mouth(pen, layout, pose)
    for y in (12, 14):  # whiskers
        pen.mirror(5, y, "wh"), pen.mirror(6, y, "wh")


def _draw_robot(canvas: Canvas, pose: Pose):
    pen = Pen(canvas, pose.dy)
    _legs(pen, pose, 12, 18, 27, 3, "mt", "mt_d", wide_foot=True)
    _arms(pen, pose, 7, 19, "mt", "mt_d")
    pen.rect(14, 17, 17, 17, "mt_d")
    for y in range(18, 27):
        for x in range(10, 22):
            pen.put(x, y, "d1" if x == 21 or y == 26 else ("l1" if x == 10 or y == 18 else "b"))
    pen.rect(13, 20, 18, 23, "scr")
    for x, y in ((8, 5), (23, 5), (8, 16), (23, 16)):  # rounded corners: skip them
        pass
    for y in range(5, 17):
        for x in range(8, 24):
            if (x in (8, 23)) and (y in (5, 16)):
                continue
            pen.put(x, y, "d1" if x == 23 or y == 16 else ("l1" if x == 8 or y == 5 else "b"))
    pen.rect(7, 9, 7, 11, "mt"), pen.rect(24, 9, 24, 11, "mt")
    pen.rect(15, 3, 16, 4, "mt")
    pen.rect(15, 1, 16, 2, "bulb2" if pose.step % 6 < 3 else "bulb")
    pen.rect(10, 7, 21, 14, "scr")
    canvas.outline("ol")
    pen.rect(10, 7, 21, 14, "scr")
    pen.put(14, 21, "led1" if pose.step % 4 < 2 else "led2"), pen.put(17, 21, "led2" if pose.step % 4 < 2 else "led1")
    pen.rect(14, 22, 17, 22, "eye")
    layout = LAYOUT["robot"]
    _eyes(pen, layout, pose, ink="eye")
    if pose.mouth in ("open", "o", "grin"):
        pen.rect(14, 12, 17, 13, "eye") if pose.mouth != "o" else pen.rect(15, 12, 16, 13, "eye")
    elif pose.mouth in ("flat", "small", "chew"):
        pen.rect(14, 13, 17, 13, "eye") if pose.mouth != "chew" or pose.step % 2 else pen.rect(15, 12, 16, 13, "eye")
    elif pose.mouth == "smile":
        for x, y in ((13, 12), (14, 13), (15, 13), (16, 13), (17, 13), (18, 12)):
            pen.put(x, y, "eye")


def _draw_girl(canvas: Canvas, pose: Pose):
    pen = Pen(canvas, pose.dy)
    hair = _soft_shade(16, 11, 9, 8.5, base="hr", light="hr_l", dark="hr", hi="hr_l")
    pen.ellipse(8.0, 4.0, 3.0, 3.0, hair), pen.ellipse(24.0, 4.0, 3.0, 3.0, hair)  # two buns
    pen.rect(7, 12, 9, 22, "hr"), pen.rect(22, 12, 24, 22, "hr")
    _legs(pen, pose, 13, 17, 27, 3, "sk", "shoe", wide_foot=True)
    for y in range(19, 28):  # dress, widening downwards
        half = 4 + (y - 19) // 2
        for x in range(16 - half, 16 + half):
            pen.put(x, y, "d1" if y == 27 or x == 15 + half else ("l1" if x == 16 - half else "b"))
    _arms(pen, pose, 10, 20, "sk", "sk")
    pen.ellipse(16, 11, 9, 8.5, hair, rows=(0, 12))
    pen.ellipse(16, 13.5, 6.5, 5.5, "sk")
    for y in (8, 9):  # fringe
        for x in range(10, 22):
            if not (y == 9 and x in (12, 13, 18, 19)):
                pen.put(x, y, "hr")
    pen.rect(15, 19, 16, 19, "sk")
    canvas.outline("ol")
    pen.rect(13, 19, 18, 19, "w")  # white collar
    pen.mirror(10, 3, "hr_l"), pen.mirror(14, 5, "hr_l")
    layout = LAYOUT["girl"]
    _eyes(pen, layout, pose)
    _cheeks(pen, layout, pose)
    _mouth(pen, layout, pose)


DRAW = {"jelly": _draw_jelly, "ghost": _draw_ghost, "cat": _draw_cat, "robot": _draw_robot, "girl": _draw_girl}


# -- accessories -----------------------------------------------------------------------------------
def _band(body: Canvas, layer: Canvas, half: int, key: str):
    """A headband that follows the top of the head (the first pixel of every column)."""
    for x in range(OX + 16 - half + 1, OX + 16 + half - 1):
        top = next((y for y in range(H) if (x, y) in body.px), None)
        if top is not None:
            layer.put(x, top, key)


def _accessories(canvas: Canvas, character: str, pose: Pose):
    layout = LAYOUT[character]
    top, half, neck, ear = layout["top"], layout["half"], layout["neck"], layout["ear"]
    for name in pose.acc:
        layer = Canvas()
        pen = Pen(layer, pose.dy)
        if name == "santa":
            for row, width in enumerate((8, 7, 6, 4, 3, 2)):
                y = top - 2 - row
                shift = row // 2
                for x in range(16 - width + shift, 16 + width + shift):
                    pen.put(x, y, "red_d" if x >= 16 + width + shift - 2 else "red")
            pen.rect(16 - half + 1, top - 1, 15 + half, top, "fur")
            pen.rect(19, top - 10, 20, top - 9, "fur")
        elif name == "hardhat":
            for row, width in enumerate((7, 6, 5)):
                y = top - 1 - row
                for x in range(16 - width, 16 + width):
                    pen.put(x, y, "hat_l" if x < 16 - width + 3 and row == 2 else ("hat_d" if x >= 14 + width else "hat"))
            pen.rect(16 - half, top, 15 + half, top, "hat_d")
            pen.rect(15, top - 4, 16, top - 2, "hat_d")
        elif name == "headphones":
            _band(canvas, layer, half, "hp")
            pen.rect(16 - half - 1, ear - 1, 16 - half + 1, ear + 3, "hp_c")
            pen.rect(14 + half, ear - 1, 16 + half, ear + 3, "hp_c")
        elif name == "earmuffs":
            _band(canvas, layer, half, "muff_d")
            pen.rect(16 - half - 2, ear - 1, 16 - half + 1, ear + 2, "muff")
            pen.rect(14 + half, ear - 1, 17 + half, ear + 2, "muff")
        elif name == "scarf":
            for x in range(16 - half + 2, 16 + half - 2):
                pen.put(x, neck, "red" if (x // 2) % 2 else "fur")
                pen.put(x, neck + 1, "red_d" if (x // 2) % 2 else "fur_d")
            for y in range(neck + 2, neck + 6):
                pen.put(18 + half // 2, y, "red" if (y // 2) % 2 else "fur")
                pen.put(19 + half // 2, y, "red_d" if (y // 2) % 2 else "fur_d")
        layer.outline("ol")
        canvas.stamp(layer)


# -- effects ---------------------------------------------------------------------------------------
_Z = ("###", ".#.", "###")
_NOTE = ("..##", "..#.", "..#.", "###.", "##..")
_BANG = ("##", "##", "##", "..", "##")
_PLUS = (".#.", "###", ".#.")
_SMALL = ("#",)


def _glyph(layer: Canvas, rows, x0: int, y0: int, key: str):
    for dy, row in enumerate(rows):
        for dx, char in enumerate(row):
            if char == "#":
                layer.put(x0 + dx, y0 + dy, key)


def _ring(layer: Canvas, cx: int, cy: int, radius: int, key: str):
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            d = math.hypot(x - cx, y - cy)
            if radius - 0.6 <= d <= radius + 0.4:
                layer.put(x, y, key)


def _effects(canvas: Canvas, character: str, pose: Pose):
    layout = LAYOUT[character]
    s = pose.step
    head_top = OY + layout["top"] + pose.dy
    mouth_y = OY + layout["my"] + pose.dy
    right = OX + 16 + layout["half"]
    for name in pose.fx:
        layer = Canvas()
        outline = True
        if name == "zz":
            for k in range(2):
                t = (s + k * 4) % 8
                _glyph(layer, _Z, right - 1 + t // 2 + k * 2, head_top - 1 - t, "z")
        elif name == "notes":
            for k in range(2):
                t = (s + k * 5) % 10
                x = (OX + 3 - t // 3) if k else (right + 1 + t // 3)
                _glyph(layer, _NOTE, x, head_top + 2 - t, "note")
        elif name == "dots":
            for k in range(min(3, s % 5)):
                layer.put(right - 3 + k * 3, head_top - 3 - k, "z")
                layer.put(right - 2 + k * 3, head_top - 3 - k, "z")
        elif name == "bang":
            _glyph(layer, _BANG, right, head_top - 4 - (s % 2), "bang")
        elif name == "sparkle":
            for k, (x, y) in enumerate(((OX + 1, head_top + 1), (right + 2, head_top + 3), (OX + 25, head_top - 4))):
                if (s + k) % 3 != 2:
                    _glyph(layer, _PLUS, x, y, "spark")
        elif name in ("waves", "talk"):
            reach = 1 + s % 3
            x = right + 1
            y = (mouth_y - 1) if name == "talk" else (OY + layout["ear"] + pose.dy - 1)
            for k in range(reach):
                for dy in range(-1 - k, 2 + k):
                    layer.put(x + k * 2 + (1 if abs(dy) < k + 1 else 0), y + dy, "z")
                if name == "waves":
                    for dy in range(-1 - k, 2 + k):
                        layer.put(OX + 15 - layout["half"] - k * 2 - (1 if abs(dy) < k + 1 else 0), y + dy, "z")
            outline = False
        elif name == "bubbles":
            for k in range(3):
                t = (s + k * 3) % 9
                _ring(layer, OX + 4 + k * 12, head_top + 8 - t * 2, 1 + (k % 2), "bubble")
            outline = False
        elif name == "crumbs":
            for k in range(3):
                t = (s + k * 2) % 5
                layer.put(OX + 13 + k * 3, mouth_y + 2 + t, "crumb")
            outline = False
        elif name == "stars":
            for k in range(2):
                angle = (s / 8 + k / 2) * 2 * math.pi
                _glyph(layer, _PLUS, int(OX + 15 + math.cos(angle) * 10), int(head_top - 2 + math.sin(angle) * 2), "spark")
        elif name == "gum":
            size = s % 8
            if size < 6:
                for y in range(-size, size + 1):
                    for x in range(-size, size + 1):
                        if x * x + y * y <= size * size + 1:
                            layer.put(OX + 16 + x, mouth_y + 1 + y // 2, "gum")
            outline = size < 6
        elif name == "scan":
            y = OY + 6 + pose.dy + s % 9
            for x in range(OX + 9, OX + 23):
                layer.put(x, y, "scan")
            outline = False
        if outline:
            layer.outline("fo")
        canvas.stamp(layer)


# -- render ----------------------------------------------------------------------------------------
def render(character: str, pose: Pose, main: str) -> dict:
    """``{(x, y): (r, g, b, a)}`` for one frame."""
    character = character if character in DRAW else "jelly"
    canvas = Canvas()
    DRAW[character](canvas, pose)
    _accessories(canvas, character, pose)
    _effects(canvas, character, pose)
    colors = palette(character, main)
    alpha = max(0, min(255, int(pose.alpha)))
    pixels = {}
    for point, key in canvas.px.items():
        x, y = point
        color = colors.get(key)
        if color is None:
            continue
        for _ in range(pose.turn % 4):
            x, y = W - 1 - y, x
        pixels[(x, y)] = (*color, alpha)
    return pixels


def rgba_bytes(pixels: dict) -> bytes:
    data = bytearray(W * H * 4)
    for (x, y), (r, g, b, a) in pixels.items():
        if 0 <= x < W and 0 <= y < H:
            index = (y * W + x) * 4
            data[index:index + 4] = bytes((r, g, b, a))
    return bytes(data)


# -- animations ------------------------------------------------------------------------------------
def L(ru: str, en: str, ro: str) -> dict:
    return {"ru": ru, "en": en, "ro": ro}


# id → (label, hint, characters or None for everyone). The order is the order on the settings page.
ANIMATIONS = {
    "move": (L("Гуляет", "Walks", "Se plimbă"), L("Основное состояние: бродит, оглядывается и отдыхает.",
                                                  "The main state: roams, looks around and rests.",
                                                  "Starea de bază: se plimbă, se uită în jur și se odihnește."), None),
    "listen": (L("Слушает", "Listens", "Ascultă"), L("Вы позвали Jarvis и говорите команду.",
                                                    "You called Jarvis and are saying a command.",
                                                    "L-ai strigat pe Jarvis și spui o comandă."), None),
    "think": (L("Думает", "Thinks", "Se gândește"), L("Jarvis выполняет команду или готовит ответ.",
                                                     "Jarvis runs a command or prepares an answer.",
                                                     "Jarvis execută o comandă sau pregătește un răspuns."), None),
    "speak": (L("Говорит", "Talks", "Vorbește"), L("Пока звучит ответ Jarvis.", "While Jarvis's answer plays.",
                                                  "Cât timp se aude răspunsul lui Jarvis."), None),
    "dance": (L("Танцует", "Dances", "Dansează"), L("В наушниках, в такт, пока на компьютере играет музыка.",
                                                   "With headphones, to the beat, while music plays on the PC.",
                                                   "Cu căști, în ritm, cât timp cântă muzica pe PC."), None),
    "sleep": (L("Спит", "Sleeps", "Doarme"), L("Вы давно не трогали мышь и клавиатуру.",
                                              "You have not touched the mouse or keyboard for a while.",
                                              "N-ai atins de mult mouse-ul și tastatura."), None),
    "done": (L("Ура!", "Hooray!", "Ura!"), L("Команда выполнена.", "A command is done.", "Comanda e gata."), None),
    "muted": (L("Не слышит", "Can't hear", "Nu aude"), L("Микрофон выключен — надевает наушники-грелки.",
                                                        "The microphone is off — puts on earmuffs.",
                                                        "Microfonul e oprit — își pune apărătoare de urechi."), None),
    "hello": (L("Привет", "Hello", "Salut"), L("Машет при запуске Jarvis.", "Waves when Jarvis starts.",
                                              "Face cu mâna când pornește Jarvis."), None),
    "surprised": (L("Удивлён", "Surprised", "Surprins"), L("Ошибка или команда не найдена.",
                                                          "An error, or a command was not found.",
                                                          "O eroare sau o comandă negăsită."), None),
    "work": (L("Работает", "Works", "Lucrează"), L("В каске, пока агент выполняет долгое задание.",
                                                  "Wears a hard hat while the agent does a long task.",
                                                  "Poartă cască cât timp agentul face o sarcină lungă."), None),
    "sit_window": (L("Сидит на окне", "Sits on a window", "Stă pe fereastră"),
                   L("Устраивается на верхнем краю окна.", "Settles on the top edge of a window.",
                     "Se așază pe marginea de sus a unei ferestre."), None),
    "sit_taskbar": (L("Сидит на панели задач", "Sits on the taskbar", "Stă pe bara de activități"),
                    L("Болтает ногами и смотрит по сторонам.", "Swings its legs and looks around.",
                      "Dă din picioare și se uită în jur."), None),
    "eat_bin": (L("Перекус из Корзины", "Snack from the Recycle Bin", "Gustare din Coș"),
                L("Садится на значок Корзины и что-то жуёт.", "Sits on the Recycle Bin icon and munches.",
                  "Se așază pe iconița Coșului și ronțăie ceva."), None),
    "bubbles": (L("Пускает пузыри", "Blows bubbles", "Face bule"), L("Пузыри от скуки.", "Bubbles out of boredom.",
                                                                    "Bule de plictiseală."), ("jelly",)),
    "vanish": (L("Исчезает", "Fades away", "Dispare"), L("Становится прозрачным и возвращается.",
                                                        "Turns see-through and comes back.",
                                                        "Devine transparent și revine."), ("ghost",)),
    "stretch": (L("Потягивается", "Stretches", "Se întinde"), L("Потягивается и зевает.", "Stretches and yawns.",
                                                               "Se întinde și cască."), ("cat",)),
    "scan": (L("Сканирует", "Scans", "Scanează"), L("Проверяет экран лучом.", "Checks the screen with a beam.",
                                                   "Verifică ecranul cu o rază."), ("robot",)),
    "gum": (L("Жвачка", "Bubble gum", "Gumă"), L("Надувает пузырь из жвачки.", "Blows a bubble-gum bubble.",
                                                "Face un balon din gumă."), ("girl",)),
    "peek": (L("Выглядывает", "Peeks", "Se uită pe furiș"), L("Выглядывает из-за верхнего края окна.",
                                                             "Peeks over the top edge of a window.",
                                                             "Se uită peste marginea de sus a unei ferestre."), None),
    "spin": (L("Сальто", "Somersault", "Salt mortal"), L("Когда его гладят щелчком.", "When you pat it with a click.",
                                                        "Când îl mângâi cu un clic."), None),
    "dizzy": (L("Голова кружится", "Dizzy", "Amețit"), L("Если потрясти его мышью.", "If you shake it with the mouse.",
                                                        "Dacă îl scuturi cu mouse-ul."), None),
}
CHARACTER_INFO = {  # name, one line about it
    "jelly": (L("Глоу", "Glow", "Glow"), L("Медуза: плывёт по экрану и светится", "A jellyfish: drifts and glows",
                                         "O meduză: plutește și strălucește")),
    "girl": (L("Ника", "Nika", "Nika"), L("Девочка с пучками: гуляет и сидит на окнах", "A girl with hair buns: walks and sits on windows",
                                         "O fată cu coc: se plimbă și stă pe ferestre")),
    "cat": (L("Мурчик", "Purr", "Mițu"), L("Рыжий кот: гуляет и дремлет на панели задач", "A ginger cat: strolls and naps on the taskbar",
                                           "Un motan roșcat: se plimbă și ațipește pe bară")),
    "robot": (L("Болт", "Bolt", "Bolț"), L("Робот с экраном вместо лица и лампочками", "A robot with a screen for a face and blinking lights",
                                          "Un robot cu ecran în loc de față și becuri")),
    "ghost": (L("Пуф", "Puff", "Puf"), L("Добрый призрак: парит и иногда тает", "A friendly ghost: floats and sometimes fades",
                                        "O fantomă prietenoasă: plutește și uneori dispare")),
}
FLOAT_MOVE = (L("Плавает", "Floats", "Plutește"), L("Основное состояние: плывёт, покачивается и дрейфует.",
                                                     "The main state: drifts, bobs and wanders.",
                                                     "Starea de bază: plutește, se legănă și se plimbă."))
# One-shot animations and how long they play (seconds, at speed 100 %).
ONE_SHOT = {"done": 1.8, "surprised": 1.8, "hello": 2.4, "spin": 1.0, "dizzy": 2.6, "muted": 2.2, "bubbles": 3.0,
            "vanish": 3.0, "stretch": 2.6, "scan": 2.6, "gum": 3.0, "peek": 4.5, "eat_bin": 5.0}
PRANKS = ("bubbles", "vanish", "stretch", "scan", "gum")


def animations_for(character: str) -> list[str]:
    return [key for key, (_label, _hint, only) in ANIMATIONS.items() if only is None or character in only]


def animation_label(character: str, key: str, language: str) -> tuple[str, str]:
    if key == "move" and character in FLOATERS:
        label, hint = FLOAT_MOVE
    else:
        label, hint = ANIMATIONS.get(key, (L(key, key, key), L("", "", ""), None))[:2]
    return label.get(language) or label["ru"], hint.get(language) or hint["ru"]


def season_accessories(month: int) -> tuple:
    if month == 12:
        return ("santa", "scarf")
    if month in (1, 2):
        return ("scarf",)
    return ()


@dataclass(frozen=True)
class _Ctx:
    character: str
    floater: bool
    acc: tuple
    beat: bool
    moving: bool
    look: int
    blink: str


def _with(acc: tuple, extra: str) -> tuple:
    return tuple(dict.fromkeys((*tuple(acc), extra)))


def _pose_move(base, s, c):
    if c.floater:
        dy = (0, 0, -1, -1, -1, 0, 0, 1)[s % 8] if c.character == "ghost" else (0, 0, 1, 1, 0, 0, -1, -1)[s % 8]
        return replace(base, dy=dy, squash=(0, 0, 1, 1, 0, -1, -1, 0)[s % 8] if c.character == "jelly" else 0)
    if c.moving:
        legs = ("step_a", "step_a", "stand", "stand", "step_b", "step_b", "stand", "stand")[s % 8]
        return replace(base, legs=legs, dy=-1 if legs == "stand" else 0)
    return replace(base, look=c.look or (0, 0, 0, -1, -1, 0, 0, 1, 1, 0)[(s // 6) % 10])


def _pose_dance(base, s, c):
    up = c.beat or (s % 4 < 2)
    return replace(base, dy=-2 if up else 0, squash=-1 if up else 1, eyes="happy", mouth="grin",
                   arms="up" if up else "out", legs="step_a" if (s // 2) % 2 else "step_b",
                   acc=_with(c.acc, "headphones"), fx=("notes",))


def _pose_sleep(base, s, c):
    breath = s % 16 < 8
    return replace(base, eyes="closed", mouth="small", dy=2 if breath else 1, squash=1 if breath else 0, fx=("zz",),
                   legs="stand" if c.floater else "sit")


def _pose_done(base, s, c):
    jump = (0, -2, -4, -4, -2, 0, -2, 0)[s % 8]
    return replace(base, dy=jump, eyes="happy", mouth="grin", arms="up", fx=("sparkle",), legs="tuck" if jump < -1 else "stand")


def _pose_sit(base, s, c, taskbar: bool):
    legs = ("sit_a", "sit_a", "sit", "sit_b", "sit_b", "sit")[s % 6] if taskbar else "sit"
    whistle = taskbar and (s // 6) % 4 == 3
    return replace(base, legs=legs, look=(0, -1, -1, 0, 1, 1, 0, 0)[(s // 5) % 8], mouth="small" if whistle else "smile",
                   fx=("notes",) if whistle else (), sitting=True)


def _pose_vanish(base, s, c):
    cycle = s % 24
    alpha = 255 - min(200, cycle * 25) if cycle < 12 else 55 + min(200, (cycle - 12) * 25)
    return replace(base, alpha=alpha, eyes="happy", mouth="o")


def _pose_stretch(base, s, c):
    up = s % 12 < 8
    return replace(base, arms="up" if up else "down", eyes="closed", mouth="o" if up else "smile", dy=-1 if up else 0)


def _pose_peek(base, s, c):
    rise = (16, 13, 11, 10, 10, 10, 10, 10, 10, 10, 11, 13, 16)
    return replace(base, dy=rise[min(len(rise) - 1, s // 3)], look=(0, -1, -1, 1, 1, 0)[(s // 4) % 6], eyes="open")


POSES = {
    "move": _pose_move, "idle": _pose_move, "dance": _pose_dance, "sleep": _pose_sleep, "done": _pose_done,
    "sit_window": lambda b, s, c: _pose_sit(b, s, c, False), "sit_taskbar": lambda b, s, c: _pose_sit(b, s, c, True),
    "vanish": _pose_vanish, "stretch": _pose_stretch, "peek": _pose_peek,
    "listen": lambda b, s, c: replace(b, eyes="open", look=0, mouth="small", fx=("waves",),
                                      dy=(0, 0, -1, -1)[s % 4] if c.floater else 0),
    "think": lambda b, s, c: replace(b, eyes="open", look=-2, mouth="flat", fx=("dots",),
                                     dy=(0, 0, 0, -1)[(s // 2) % 4] if c.floater else 0),
    "speak": lambda b, s, c: replace(b, mouth=("open", "small", "grin", "small")[s % 4], fx=("talk",)),
    "muted": lambda b, s, c: replace(b, eyes="closed", mouth="small", acc=_with(c.acc, "earmuffs")),
    "hello": lambda b, s, c: replace(b, eyes="happy", mouth="grin", arms="wave" if s % 4 < 2 else "wave2"),
    "surprised": lambda b, s, c: replace(b, eyes="wide", mouth="o", fx=("bang",), dy=(-2, -1, 0, 0)[min(3, s)], arms="out"),
    "work": lambda b, s, c: replace(b, eyes="focus", mouth="flat", acc=_with(c.acc, "hardhat"),
                                    arms="hold" if s % 4 < 2 else "down", dy=0 if s % 4 < 2 else -1),
    "eat_bin": lambda b, s, c: replace(b, mouth="chew", eyes="happy" if s % 8 < 4 else "open", arms="hold",
                                       fx=("crumbs",), sitting=True, legs="sit"),
    "bubbles": lambda b, s, c: replace(b, mouth="o", fx=("bubbles",), squash=(0, 1, 0, -1)[s % 4]),
    "scan": lambda b, s, c: replace(b, eyes="focus", mouth="flat", fx=("scan",)),
    "gum": lambda b, s, c: replace(b, mouth="small", fx=("gum",), eyes="open" if s % 8 < 6 else "wide"),
    "spin": lambda b, s, c: replace(b, turn=min(4, s // 2), dy=-3, eyes="happy", mouth="grin", arms="up"),
    "dizzy": lambda b, s, c: replace(b, eyes="dizzy", mouth="flat", fx=("stars",), look=0),
    "held": lambda b, s, c: replace(b, eyes="wide" if s % 16 < 2 else "open", mouth="o", arms="up"),
    "fall": lambda b, s, c: replace(b, eyes="wide", mouth="o", arms="up", legs="tuck"),
    "jump": lambda b, s, c: replace(b, eyes="happy", arms="up", legs="tuck"),
}


def pose_for(character: str, anim: str, step: int, *, look: int = 0, acc: tuple = (), beat: bool = False,
             moving: bool = False) -> Pose:
    """The pose of ``anim`` at ``step`` (8 steps per second at speed 100 %)."""
    s = max(0, int(step))
    blink = "blink" if s % 31 in (29, 30) else "open"
    base = Pose(phase=s % 16, step=s, acc=tuple(acc), look=look, eyes=blink)
    make = POSES.get(anim)
    if make is None:
        return base
    return make(base, s, _Ctx(character, character in FLOATERS, tuple(acc), beat, moving, look, blink))


SITTING = frozenset({"sit_window", "sit_taskbar", "eat_bin"})


def seat_row(character: str, anim: str) -> int:
    """Canvas row that rests on the edge: the feet (the bottom row) or, sitting, the seat."""
    if anim in SITTING:
        return OY + LAYOUT.get(character, LAYOUT["jelly"])["seat"]
    return H - 1
