"""Desktop pet behaviour (0.4.4j): where it goes and which animation it plays. Pure logic, no Qt, no Win32.

``PetBrain.update(dt, world, signals)`` is called by the pet window every frame with:

* ``world`` — what the pet can stand on, in Qt logical screen pixels: ``floors`` (one per screen: the
  top of the taskbar or the bottom of the screen), ``ledges`` (visible top edges of windows),
  ``windows`` (hwnd → rect, so a pet sitting on a window moves with it), ``areas`` (work areas) and the
  Recycle Bin icon when it is visible;
* ``signals`` — Jarvis's state (listening / thinking / speaking / agent / mic off / quiet), music, a beat,
  and how long the user has not touched the mouse or keyboard.

It returns a ``Frame``: the anchor point (the canvas row ``anchor`` rests on ``y``, the canvas is centred
on ``x``), the animation and its step. Walkers (girl, cat, robot) stand on surfaces, walk, jump between
windows and fall when the window under them goes away; floaters (jellyfish, ghost) drift anywhere and
perch on window tops and on the taskbar.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from luxai.pet_sprites import FLOATERS, H, ONE_SHOT, PRANKS, W, animations_for, seat_row

ACTIVITY = {  # seconds between decisions, chance of a prank, chance of moving
    "calm": ((8.0, 16.0), 0.06, 0.35),
    "normal": ((4.0, 9.0), 0.12, 0.55),
    "playful": ((2.0, 5.0), 0.22, 0.7),
}
SLEEP_AFTER = {"5": 300, "10": 600, "15": 900, "30": 1800, "never": 0}
GRAVITY = 2200.0
WALK_SPEED = 55.0
SWIM_SPEED = 48.0
JUMP_SECONDS = 0.85
REACTIONS = (("speaking", "speak"), ("listening", "listen"), ("agent", "work"), ("thinking", "think"))


@dataclass
class Surface:
    kind: str          # floor | taskbar | ledge | bin
    x1: float
    x2: float
    y: float
    hwnd: int = 0
    offset: float = 0.0  # x − window left, to follow a moving window


@dataclass
class World:
    floors: list = field(default_factory=list)    # (x1, x2, y, is_taskbar)
    ledges: list = field(default_factory=list)    # (x1, x2, y, hwnd)
    windows: dict = field(default_factory=dict)   # hwnd → (left, top, right, bottom)
    areas: list = field(default_factory=list)     # (left, top, right, bottom) work areas
    bin: tuple | None = None                      # (left, top, right, bottom) of the Recycle Bin icon


@dataclass
class Frame:
    x: float
    y: float
    anim: str
    step: int
    anchor: int
    look: int = 0
    beat: bool = False
    earmuffs: bool = False


class PetBrain:
    def __init__(self, character: str = "jelly", settings: dict | None = None, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.character = character
        self.settings: dict = {}
        self.disabled: set = set()
        self.x, self.y = 400.0, 400.0
        self.vx = self.vy = 0.0
        self.surface: Surface | None = None
        self.state = "air"           # air | ground | held | jump
        self.plan = ""               # walk | swim | sit | eat | peek | "" (stand)
        self.target: tuple | None = None
        self.jump_from = self.jump_to = None
        self.jump_t = 0.0
        self.jump_seconds = JUMP_SECONDS
        self.jump_surface: Surface | None = None
        self.anim = "move"
        self.anim_t = 0.0
        self.oneshot: tuple | None = None    # (anim, seconds left)
        self.forced: tuple | None = None     # settings «На экране»: (anim, seconds left)
        self.pinned = False                  # dropped by the user with «может сама уходить» off
        self.decide_in = 1.5
        self.plan_left = 0.0
        self.look = 0
        self.last_beat = 99.0
        self.mic_was_off = None
        self.placed = False
        self.scale = 3               # screen pixels per art pixel (set by the window)
        self._next_jump: tuple | None = None   # (ledge, x) to jump to once it has walked close enough
        self.areas: list = []
        self._perch: Surface | None = None
        self.configure(character, settings or {})

    # -- settings ------------------------------------------------------------------------------
    def configure(self, character: str, settings: dict):
        if character != self.character:
            self.character = character
            self.oneshot = self.forced = None
            if self.state == "ground" and self.floater and self.surface and self.surface.kind == "floor":
                self.state = "air"
            self.plan = ""
        self.settings = dict(settings)
        allowed = set(animations_for(character))
        self.disabled = {name for name in str(settings.get("off_anims", "")).split(",") if name} | (set(ONE_SHOT) - allowed)

    @property
    def floater(self) -> bool:
        return self.character in FLOATERS

    def on(self, anim: str) -> bool:
        return anim not in self.disabled

    def _flag(self, key: str, default=True) -> bool:
        return bool(self.settings.get(key, default))

    @property
    def speed(self) -> float:
        try:
            return max(0.5, min(2.0, float(self.settings.get("anim_speed", 100)) / 100.0))
        except (TypeError, ValueError):
            return 1.0

    # -- events --------------------------------------------------------------------------------
    def event(self, name: str):
        """done / error / hello / spin / dizzy / muted — a short animation, if it is switched on."""
        anim = {"error": "surprised"}.get(name, name)
        if anim in ("done", "surprised") and not self._flag("react"):
            return
        if anim in ONE_SHOT and self.on(anim) and anim in animations_for(self.character):
            self.oneshot = (anim, ONE_SHOT[anim])
            self.anim_t = 0.0

    def play(self, anim: str, seconds: float = 4.0):
        """Settings page «На экране»: show this animation on the real pet for a moment."""
        if anim in animations_for(self.character):
            self.forced = (anim, max(seconds, ONE_SHOT.get(anim, 0.0)))
            self.anim_t = 0.0

    def place(self, x: float, y: float):
        self.x, self.y = float(x), float(y)
        self.state, self.surface, self.plan = "air", None, ""
        self.placed = True

    def grab(self):
        self.state, self.surface, self.plan, self.target, self._next_jump = "held", None, "", None, None
        self.vx = self.vy = 0.0

    def drag_to(self, x: float, y: float):
        self.x, self.y = float(x), float(y)

    def release(self, shaken: bool = False, clicked: bool = False):
        self.state = "air"
        self.vy = 0.0
        self.pinned = not self._flag("leave")
        self.decide_in = 3.0
        if shaken:
            self.event("dizzy")
        elif clicked:
            self.event("spin")

    # -- the frame -----------------------------------------------------------------------------
    def update(self, dt: float, world: World, signals: dict) -> Frame:
        dt = max(0.0, min(0.2, float(dt)))
        if not self.placed:
            self._first_place(world)
        self.last_beat = 0.0 if signals.get("beat") else self.last_beat + dt
        self._mic_edge(signals)
        for slot in ("oneshot", "forced"):
            value = getattr(self, slot)
            if value is not None:
                left = value[1] - dt
                setattr(self, slot, (value[0], left) if left > 0 else None)
        self.areas = list(world.areas)
        anim = self._choose(signals)
        busy = anim not in ("move", "sit_window", "sit_taskbar", "eat_bin", "peek", "fall", "jump", "held")
        self._physics(dt, world, busy)
        if self.surface is not None and self.surface.kind == "bin" and self.oneshot is None and self.state == "ground":
            self._take_off()  # the snack is over: hop down
        if self.state == "ground" and anim == "move":
            anim = self._behaviour_anim()
        elif self.state == "jump":
            anim = "jump" if anim == "move" else anim
        elif self.state == "air" and not self.floater:
            anim = "fall"
        if anim != self.anim:
            self.anim, self.anim_t = anim, 0.0
        self.anim_t += dt * self.speed
        step = int(self.anim_t * 8)
        return Frame(self.x, self.y, anim, step, seat_row(self.character, anim), self.look,
                     beat=self.last_beat < 0.15, earmuffs=bool(signals.get("mic_off")) and self.on("muted"))

    def _first_place(self, world: World):
        self.placed = True
        if world.floors:
            x1, x2, y, _taskbar = world.floors[0]
            self.x = x2 - 160
            self.y = y - (220 if self.floater else 0)
            if not self.floater:
                self.surface = Surface("taskbar" if _taskbar else "floor", x1, x2, y)
                self.state = "ground"

    def _mic_edge(self, signals: dict):
        off = bool(signals.get("mic_off"))
        if self.mic_was_off is not None and off and not self.mic_was_off:
            self.event("muted")
        self.mic_was_off = off

    def _choose(self, signals: dict) -> str:
        """The animation that Jarvis's state asks for, or «move» when the pet is free."""
        if self.state == "held":
            return "held"
        if self.forced is not None:
            return self.forced[0]
        if self.oneshot is not None:
            return self.oneshot[0]
        if self._flag("react"):
            for flag, anim in REACTIONS:
                if signals.get(flag) and self.on(anim):
                    return anim
        limit = SLEEP_AFTER.get(str(self.settings.get("sleep_after", "10")), 600)
        idle = float(signals.get("idle", 0.0) or 0.0)
        if self.on("sleep") and limit and idle >= limit:
            return "sleep"
        if self._flag("dance") and self.on("dance") and signals.get("music"):
            return "dance"
        return "move"

    def _behaviour_anim(self) -> str:
        if self.plan == "sit":
            return "sit_taskbar" if self.surface and self.surface.kind in ("taskbar", "floor") else "sit_window"
        if self.plan in ("eat", "peek", "prank") and self.oneshot is None and self.forced is None:
            self.plan = ""
        return "move"

    # -- movement ------------------------------------------------------------------------------
    def _physics(self, dt: float, world: World, busy: bool):
        if self.state == "held":
            return
        if self.state == "jump":
            self._jumping(dt)
            return
        if self.state == "ground":
            if not self._follow_surface(world):
                self._take_off()
                return
        elif not self.floater:
            self._falling(dt, world)
            return
        if busy:
            return
        self.decide_in -= dt
        self.plan_left -= dt
        if self.decide_in <= 0 or (self.plan in ("sit", "") and self.plan_left <= 0 and self.target is None):
            self._decide(world)
        if self.target is not None:
            self._move_to_target(dt, world)

    def _take_off(self):
        self.surface, self.plan, self.target, self._next_jump = None, "", None, None
        self.state = "air"
        self.vy = 0.0

    def _follow_surface(self, world: World) -> bool:
        surface = self.surface
        if surface is None:
            return False
        if surface.kind == "ledge":
            rect = world.windows.get(surface.hwnd)
            if rect is None:
                return False
            x = rect[0] + surface.offset
            ledge = next((item for item in world.ledges if item[3] == surface.hwnd and item[0] <= x <= item[1]), None)
            if ledge is None:
                return False
            surface.x1, surface.x2, surface.y = ledge[0], ledge[1], ledge[2]
            self.x, self.y = x, ledge[2]
        elif surface.kind in ("floor", "taskbar"):
            floor = next((item for item in world.floors if item[0] <= self.x <= item[1]), None)
            if floor is None:
                return False
            surface.x1, surface.x2, surface.y = floor[0], floor[1], floor[2]
            surface.kind = "taskbar" if floor[3] else "floor"
            self.y = floor[2]
        elif surface.kind == "bin":
            if world.bin is None:
                return False
            self.y = world.bin[1] + 6
        return True

    def _falling(self, dt: float, world: World):
        self.vy = min(1600.0, self.vy + GRAVITY * dt)
        old_y, new_y = self.y, self.y + self.vy * dt
        landing = self._landing(world, old_y, new_y)
        if landing is not None:
            self._land(landing, world)
            return
        self.y = new_y
        lowest = max((item[2] for item in world.floors), default=new_y)
        if new_y > lowest + 400:  # fell off every screen: back onto the first floor
            self._first_place(world)

    def _landing(self, world: World, old_y: float, new_y: float) -> Surface | None:
        best = None
        candidates = [Surface("taskbar" if t else "floor", x1, x2, y) for x1, x2, y, t in world.floors]
        if self._flag("sit_windows") and self.settings.get("layer", "top") == "top":
            candidates += [Surface("ledge", x1, x2, y, hwnd) for x1, x2, y, hwnd in world.ledges]
        for surface in candidates:
            if surface.x1 <= self.x <= surface.x2 and old_y - 1 <= surface.y <= new_y:
                if best is None or surface.y < best.y:
                    best = surface
        return best

    def _land(self, surface: Surface, world: World):
        self.surface = surface
        self.y = surface.y
        self.vy = 0.0
        self.state = "ground"
        if surface.kind == "ledge":
            rect = world.windows.get(surface.hwnd)
            surface.offset = self.x - (rect[0] if rect else surface.x1)

    def _jumping(self, dt: float):
        self.jump_t += dt * self.speed / self.jump_seconds
        (x0, y0), (x1, y1) = self.jump_from, self.jump_to
        t = min(1.0, self.jump_t)
        height = 70 + abs(y1 - y0) * 0.4
        self.x = x0 + (x1 - x0) * t
        self.y = y0 + (y1 - y0) * t - height * 4 * t * (1 - t)
        if t >= 1.0:
            surface = self.jump_surface
            self.state = "ground" if surface is not None else "air"
            self.surface = surface
            self.target = None
            if surface is not None:
                self.y = surface.y
            if self.plan == "eat" and self.on("eat_bin"):
                self.event("eat_bin")

    def _start_jump(self, surface: Surface, x: float, world: World):
        self.jump_from, self.jump_to = (self.x, self.y), (x, surface.y)
        self.jump_t = 0.0
        self.jump_seconds = JUMP_SECONDS + min(1.0, math.hypot(x - self.x, surface.y - self.y) / 2000)
        self.jump_surface = surface
        if surface.kind == "ledge":
            rect = world.windows.get(surface.hwnd)
            surface.offset = x - (rect[0] if rect else surface.x1)
        self.state = "jump"
        self.surface = None
        self.look = 1 if x > self.x else -1

    def _move_to_target(self, dt: float, world: World):
        tx, ty = self.target
        if self.floater and self.state == "air":
            distance = math.hypot(tx - self.x, ty - self.y)
            pulse = 0.55 + 0.45 * math.sin(self.anim_t * 2 * math.pi * 0.5) ** 2 if self.character == "jelly" else 1.0
            step = SWIM_SPEED * self.speed * pulse * dt
            if distance <= step:
                self.x, self.y = tx, ty
                self._arrived(world)
            else:
                self.x += (tx - self.x) / distance * step
                self.y += (ty - self.y) / distance * step
            self.look = 1 if tx > self.x + 2 else (-1 if tx < self.x - 2 else 0)
            return
        if self.state != "ground":
            return
        step = WALK_SPEED * self.speed * dt
        if abs(tx - self.x) <= step:
            self.x = tx
            self.target = None
            self.plan_left = self.rng.uniform(1.0, 3.0)
            jump, self._next_jump = self._next_jump, None
            if jump is not None and self._reachable(jump[0]):
                self._start_jump(jump[0], jump[1], world)
                self.plan, self.plan_left = "sit", self.rng.uniform(8.0, 20.0) * self._sit_factor()
            return
        delta = step if tx > self.x else -step
        self.x += delta
        self.look = 1 if delta > 0 else -1
        if self.surface is not None and self.surface.kind == "ledge":
            self.surface.offset += delta
        if self.surface is not None and not (self.surface.x1 - 2 <= self.x <= self.surface.x2 + 2):
            self._take_off()  # walked off the end of a window: falls

    def _arrived(self, world: World):
        """A floater reached its target: perch on the ledge/taskbar it aimed for, or keep drifting."""
        self.target = None
        perch, self._perch = self._perch, None
        if perch is not None:
            self.surface = perch
            self.state = "ground"
            if perch.kind == "ledge":
                rect = world.windows.get(perch.hwnd)
                perch.offset = self.x - (rect[0] if rect else perch.x1)
            if self.plan == "eat" and self.on("eat_bin"):
                self.event("eat_bin")
            elif self.plan == "peek" and self.on("peek"):
                self.event("peek")
            else:
                self.plan = "sit"
                self.plan_left = self.rng.uniform(6.0, 18.0)
        else:
            self.plan_left = self.rng.uniform(0.5, 2.0)

    # -- decisions -----------------------------------------------------------------------------
    def _decide(self, world: World):
        interval, prank_chance, move_chance = ACTIVITY.get(str(self.settings.get("activity", "normal")), ACTIVITY["normal"])
        self.decide_in = self.rng.uniform(*interval)
        if self.state == "ground" and self.plan == "sit" and self.plan_left > 0:
            return
        self._next_jump = None
        options = self._options(world, prank_chance, move_chance)
        if not options:
            self.plan = ""
            return
        total = sum(weight for weight, _ in options)
        pick = self.rng.uniform(0, total)
        for weight, action in options:
            pick -= weight
            if pick <= 0:
                action()
                return
        options[-1][1]()

    def _options(self, world: World, prank_chance: float, move_chance: float) -> list:
        options = [(max(0.1, 1.0 - move_chance), self._rest)]
        free = not self.pinned
        wander = free and self._flag("wander") and self.on("move")
        windows = free and self._flag("sit_windows") and self.settings.get("layer", "top") == "top" and self.on("sit_window")
        if wander:
            options.append((move_chance, self._roam))
        if windows and world.ledges:
            options.append((move_chance * 0.8, lambda: self._go_ledge(world)))
        if free and self.on("sit_taskbar") and any(item[3] for item in world.floors):
            options.append((move_chance * 0.3, lambda: self._go_taskbar(world)))
        if self._flag("pranks"):
            own = [name for name in PRANKS if name in animations_for(self.character) and self.on(name)]
            if own:
                options.append((prank_chance, lambda: self.event(own[0])))
            if free and world.bin is not None and self.on("eat_bin"):
                options.append((prank_chance * 0.6, lambda: self._go_bin(world)))
            if self.on("peek") and (world.ledges or world.floors):
                options.append((prank_chance * 0.6, lambda: self._go_peek(world)))
        return options

    def _rest(self):
        if self.state == "ground" and self.rng.random() < 0.5 and self.on(
                "sit_taskbar" if self.surface and self.surface.kind in ("taskbar", "floor") else "sit_window"):
            self.plan = "sit"
            self.plan_left = self.rng.uniform(5.0, 14.0) * self._sit_factor()
        else:
            self.plan = ""
            self.plan_left = self.rng.uniform(1.0, 4.0)
        self.target = None

    @property
    def half(self) -> float:
        """Half the pet's width on the screen."""
        return W * self.scale / 2

    def _roam(self):
        self.plan = "walk"
        if self.floater:
            if self.state == "ground":
                self._take_off()
            left, top, right, bottom = self._area()
            room = H * self.scale
            x1, x2 = left + self.half, right - self.half
            y1, y2 = top + room, bottom - 10
            if x2 > x1 and y2 > y1:
                # Not across the whole screen at once: a stroll of up to ~600 px.
                x = self.rng.uniform(max(x1, self.x - 600), min(x2, self.x + 600)) if x1 < self.x < x2 else self.rng.uniform(x1, x2)
                y = self.rng.uniform(max(y1, self.y - 300), min(y2, self.y + 300)) if y1 < self.y < y2 else self.rng.uniform(y1, y2)
                self.target = (x, y)
            self._perch = None
        elif self.state == "ground" and self.surface is not None:
            span = (self.surface.x1 + self.half, self.surface.x2 - self.half)
            if span[1] > span[0]:
                low, high = max(span[0], self.x - 500), min(span[1], self.x + 500)
                x = self.rng.uniform(low, high) if high > low else self.rng.uniform(*span)
                self.target = (x, self.surface.y)

    def _area(self):
        for area in self.areas:
            if area[0] <= self.x <= area[2] and area[1] <= self.y <= area[3] + 80:
                return area
        return self.areas[0] if self.areas else (0, 0, 1280, 720)

    def _go_surface(self, surface: Surface, x: float, world: World, plan: str):
        self.plan = plan
        if self.floater:
            if self.state == "ground":
                self._take_off()
            self._perch = surface
            self.target = (x, surface.y)
        elif self.state == "ground":
            self._start_jump(surface, x, world)

    def _reachable(self, surface: Surface) -> bool:
        """A walker jumps as high as it likes (it is a cartoon) but not more than ~900 px aside."""
        if self.floater:
            return True
        aside = 0.0 if surface.x1 <= self.x <= surface.x2 else min(abs(surface.x1 - self.x), abs(surface.x2 - self.x))
        return aside < 900

    def _ledges(self, world: World) -> list:
        wide = 3 * self.half
        return [Surface("ledge", x1, x2, y, hwnd) for x1, x2, y, hwnd in world.ledges if x2 - x1 >= wide]

    def _go_ledge(self, world: World):
        ledges = self._ledges(world)
        if not ledges:
            return self._rest()
        near = [item for item in ledges if self._reachable(item)]
        surface = self.rng.choice(near or ledges)
        x = self.rng.uniform(surface.x1 + self.half * 1.2, surface.x2 - self.half * 1.2)
        if not near:
            return self._walk_towards(surface, x)
        self._go_surface(surface, x, world, "sit")
        self.plan_left = self.rng.uniform(8.0, 20.0) * self._sit_factor()

    def _walk_towards(self, surface: Surface, x: float):
        """A window too far aside: walk closer along the current surface, then jump."""
        if self.state != "ground" or self.surface is None or self.pinned or not self._flag("wander"):
            return self._rest()
        edge = surface.x2 + 500 if self.x > surface.x2 else surface.x1 - 500
        span = (self.surface.x1 + self.half, self.surface.x2 - self.half)
        if span[1] <= span[0]:
            return self._rest()
        self.plan = "walk"
        self.target = (min(span[1], max(span[0], edge)), self.surface.y)
        self._next_jump = (surface, x)

    def _sit_factor(self) -> float:
        return {"calm": 1.4, "playful": 0.6}.get(str(self.settings.get("activity", "normal")), 1.0)

    def _go_taskbar(self, world: World):
        floors = [item for item in world.floors if item[3]]
        x1, x2, y, _ = self.rng.choice(floors)
        surface = Surface("taskbar", x1, x2, y)
        x = min(max(self.x, x1 + self.half * 2), x2 - self.half * 2)
        if self.floater:
            self._go_surface(surface, x, world, "sit")
        elif self.surface is not None and self.surface.kind in ("taskbar", "floor"):
            self.plan, self.plan_left, self.target = "sit", self.rng.uniform(6.0, 14.0) * self._sit_factor(), None
        elif self.state == "ground":
            self._start_jump(surface, x, world)
            self.plan, self.plan_left = "sit", self.rng.uniform(6.0, 14.0)

    def _go_bin(self, world: World):
        left, top, right, _bottom = world.bin
        surface = Surface("bin", left, right, top + 6)
        if self._reachable(surface):
            self._go_surface(surface, (left + right) / 2, world, "eat")

    def _go_peek(self, world: World):
        if self.state == "ground" and self.surface is not None:
            self.plan = "peek"
            self.event("peek")
            return
        ledges = self._ledges(world)
        if ledges:
            surface = self.rng.choice(ledges)
            self._go_surface(surface, self.rng.uniform(surface.x1 + self.half * 1.2, surface.x2 - self.half * 1.2), world, "peek")
