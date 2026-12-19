"""Desktop pet window and preview widget (0.4.4j).

``PetWindow`` is a small frameless, see-through window that holds the pet. Every frame (15/30/60 per
second) it asks ``PetBrain`` where to be and what to play, draws the pixel art scaled up without smoothing
and moves itself. Only the pet's own pixels catch the mouse: the window mask follows the sprite, so a click
next to the pet reaches the window under it. Drag it with the mouse, click it for a somersault, shake it
and it gets dizzy; the right button hides it until Jarvis restarts.

``PetView`` paints one character in place (the settings page: the cards, the preview on the right).
"""
from __future__ import annotations

import sys
import time
from collections import OrderedDict

from luxai.ui_choices import PopupMenu
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QRegion
from PySide6.QtWidgets import QWidget

from luxai import pet_sprites as sprites
from luxai.pet_brain import PetBrain, World
from luxai.pet_senses import PetSenses, idle_seconds, ledges_from, make_mapper, monitors

SCALES = {"xs": 2, "s": 3, "m": 4, "l": 5}
FPS = {"eco": 15, "normal": 30, "smooth": 60}
COLORS = (  # «Основной цвет»: value, ru, en, ro
    ("#3b82f6", "Синий", "Blue", "Albastru"),
    ("#6366f1", "Индиго", "Indigo", "Indigo"),
    ("#14b8a6", "Бирюзовый", "Teal", "Turcoaz"),
    ("#ec4899", "Розовый", "Pink", "Roz"),
    ("#a855f7", "Фиолетовый", "Violet", "Violet"),
    ("#f59e0b", "Янтарный", "Amber", "Chihlimbar"),
)
_CACHE: OrderedDict = OrderedDict()


def pet_image(character: str, pose: sprites.Pose, color: str) -> tuple[QImage, list]:
    """(40×40 image, row runs for the mask), cached: the same pose is drawn once."""
    key = (character, pose, color)
    found = _CACHE.get(key)
    if found is not None:
        _CACHE.move_to_end(key)
        return found
    pixels = sprites.render(character, pose, color)
    data = sprites.rgba_bytes(pixels)
    image = QImage(data, sprites.W, sprites.H, sprites.W * 4, QImage.Format.Format_RGBA8888).copy()
    runs = []
    for y in range(sprites.H):
        x = 0
        while x < sprites.W:
            if (x, y) in pixels and pixels[(x, y)][3] > 0:
                start = x
                while x < sprites.W and (x, y) in pixels:
                    x += 1
                runs.append((start, y, x - start))
            else:
                x += 1
    _CACHE[key] = (image, runs)
    while len(_CACHE) > 600:
        _CACHE.popitem(last=False)
    return image, runs


def season_now(settings: dict) -> tuple:
    if not settings.get("seasonal", True):
        return ()
    return sprites.season_accessories(time.localtime().tm_mon)


class PetView(QWidget):
    """One character playing an animation in place (settings cards and preview)."""

    def __init__(self, character: str = "jelly", color: str = "#6366f1", parent=None, *, scale: int = 3):
        super().__init__(parent)
        self.character, self.color, self.scale = character, color, scale
        self.base = "move"
        self.anim = "move"
        self.until = 0.0
        self.speed = 1.0
        self.acc: tuple = ()
        self.started = time.monotonic()
        self.setMinimumSize(sprites.W * scale, sprites.H * scale)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(60)

    def set_look(self, character: str, color: str, speed: float = 1.0, acc: tuple = ()):
        self.character, self.color, self.speed, self.acc = character, color, speed, tuple(acc)
        self.update()

    def play(self, anim: str, seconds: float = 4.0):
        self.anim = anim
        self.until = time.monotonic() + max(seconds, sprites.ONE_SHOT.get(anim, 0.0) + 0.5)
        self.started = time.monotonic()
        self.update()

    def current(self) -> str:
        if self.anim != self.base and time.monotonic() > self.until:
            self.anim = self.base
            self.started = time.monotonic()
        return self.anim

    def paintEvent(self, _event):
        anim = self.current()
        step = int((time.monotonic() - self.started) * 8 * self.speed)
        walker = self.character not in sprites.FLOATERS
        pose = sprites.pose_for(self.character, anim, step, acc=self.acc, moving=walker and anim == "move")
        image, _runs = pet_image(self.character, pose, self.color)
        side = min(self.width(), self.height())
        scale = max(1, side // sprites.W)
        size = sprites.W * scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(QRect((self.width() - size) // 2, (self.height() - size) // 2, size, size), image)
        painter.end()


class PetWindow(QWidget):
    """The pet on the desktop."""
    moved = Signal(int, int)
    hide_requested = Signal()

    def __init__(self, signals, language: str = "ru"):
        super().__init__(None)
        self.setObjectName("PetWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setProperty("i18n_skip", True)
        self.signals = signals          # () → dict of Jarvis's state
        self.language = language
        self.settings: dict = {}
        self.character = "jelly"
        self.color = "#6366f1"
        self.scale = 3
        self.brain = PetBrain()
        self.senses = PetSenses()
        self.world = World()
        self._world_at = 0.0
        self._monitors: list = []
        self._monitors_at = 0.0
        self._idle = 0.0
        self._idle_at = 0.0
        self._beats = 0
        self._last = time.monotonic()
        self._key = None
        self._image = None
        self._runs: list = []
        self._press = None
        self._offset = QPoint()
        self._dragging = False
        self._turns: list = []
        self._last_dx = 0
        self._full_seconds = 0
        self._visible_wanted = True
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.guard = QTimer(self)
        self.guard.setInterval(1000)
        self.guard.timeout.connect(self._keep_visible)
        self._flags()

    # -- settings ------------------------------------------------------------------------------
    def _flags(self):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus
        if self.settings.get("layer", "top") == "top":
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.windowFlags() != flags:
            visible = self.isVisible()
            self.setWindowFlags(flags)
            if visible:
                self.show()

    def apply(self, settings: dict, language: str = "ru"):
        self.settings = dict(settings)
        self.language = language
        character = settings.get("character", "jelly")
        self.character = character if character in sprites.CHARACTERS else "jelly"
        self.color = settings.get("color") or "#6366f1"
        self.scale = SCALES.get(settings.get("size", "s"), 3)
        self.brain.scale = self.scale
        self.brain.configure(self.character, settings)
        side = sprites.W * self.scale
        self.setFixedSize(side, side)
        self._flags()
        self.timer.setInterval(int(1000 / FPS.get(settings.get("smooth", "normal"), 30)))
        windows = settings.get("layer", "top") == "top" and bool(settings.get("sit_windows", True))
        self.senses.configure(windows=True, bin=bool(settings.get("pranks", True)) and self.brain.on("eat_bin"),
                              music=bool(settings.get("dance", True)) and self.brain.on("dance"))
        self._windows_wanted = windows
        self._key = None
        self._runs = []  # a new size or a re-created window needs the mask again
        self._world_at = 0.0
        if self.timer.isActive():
            # «Где показывать» re-creates the native window: the senses must keep skipping the pet itself.
            self.senses.ignore = {int(self.winId())}

    def start(self):
        self.senses.ignore = {int(self.winId())}
        self.senses.start()
        self._last = time.monotonic()
        self._tick()
        self.show()
        self.timer.start()
        self.guard.start()

    def stop(self):
        self.timer.stop()
        self.guard.stop()
        self.senses.stop()

    # -- the world -----------------------------------------------------------------------------
    def _build_world(self) -> World:
        screens = QGuiApplication.screens()
        world = World()
        for screen in screens:
            full, area = screen.geometry(), screen.availableGeometry()
            taskbar = area.bottom() < full.bottom() - 4
            world.floors.append((area.left(), area.right(), area.bottom() + 1, taskbar))
            world.areas.append((area.left(), area.top(), area.right(), area.bottom()))
        snapshot = self.senses.snapshot()
        now = time.monotonic()
        if now - self._monitors_at > 5 or not self._monitors:
            self._monitors, self._monitors_at = monitors(), now
        mapper = make_mapper([(s.name(), (s.geometry().x(), s.geometry().y(), s.geometry().width(), s.geometry().height()),
                               s.devicePixelRatio()) for s in screens], self._monitors)

        def rect(r):
            left, top = mapper(r[0], r[1])
            right, bottom = mapper(r[2], r[3])
            return left, top, right, bottom
        windows = snapshot.get("windows") or []
        world.windows = {hwnd: rect(r) for hwnd, r, _sit in windows}
        if getattr(self, "_windows_wanted", True):
            room = sprites.H * self.scale
            for x1, x2, y, hwnd in ledges_from(windows):
                left, top = mapper(x1, y)
                right, _ = mapper(x2, y)
                area = next((a for a in world.areas if a[0] <= left <= a[2]), None)
                if area is not None and top - area[1] >= room and top < area[3] - 20:
                    world.ledges.append((left, right, top, hwnd))
        if snapshot.get("bin") and snapshot.get("bin_visible"):
            world.bin = rect(snapshot["bin"])
        return world

    def _signals(self) -> dict:
        try:
            values = dict(self.signals() or {})
        except Exception:
            values = {}
        now = time.monotonic()
        if now - self._idle_at > 0.5:
            self._idle, self._idle_at = idle_seconds(), now
        values["idle"] = self._idle
        snapshot = self.senses.snapshot()
        values["music"] = bool(snapshot.get("music"))
        beats = int(snapshot.get("beats") or 0)
        values["beat"] = beats != self._beats
        self._beats = beats
        return values

    # -- every frame ---------------------------------------------------------------------------
    def _tick(self):
        now = time.monotonic()
        dt, self._last = now - self._last, now
        if now - self._world_at > 0.25:
            self.world, self._world_at = self._build_world(), now
        frame = self.brain.update(dt, self.world, self._signals())
        acc = season_now(self.settings) + (("earmuffs",) if frame.earmuffs and frame.anim != "dance" else ())
        moving = self.brain.target is not None and self.brain.state == "ground"
        pose = sprites.pose_for(self.character, frame.anim, frame.step, look=frame.look, acc=acc, beat=frame.beat,
                                moving=moving)
        key = (self.character, pose, self.color)
        if key != self._key:
            self._key = key
            self._image, runs = pet_image(self.character, pose, self.color)
            if runs != self._runs:
                self._runs = runs
                self._apply_mask()
            self.update()
        left = round(frame.x - sprites.W * self.scale / 2)
        top = round(frame.y - (frame.anchor + 1) * self.scale)
        if (left, top) != (self.x(), self.y()):
            self.move(left, top)

    def _apply_mask(self):
        scale = self.scale
        region = QRegion()
        for x, y, length in self._runs:
            region = region.united(QRegion(x * scale, y * scale, length * scale, scale))
        if region.isEmpty():
            region = QRegion(0, 0, 1, 1)
        self.setMask(region)

    def paintEvent(self, _event):
        if self._image is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(QRect(0, 0, self.width(), self.height()), self._image)
        painter.end()

    def _keep_visible(self):
        """Once a second: hidden in full-screen games/videos, otherwise back on top (or on the desktop)."""
        from luxai.avatar import fullscreen_app_running
        full = bool(self.settings.get("hide_fullscreen", True)) and fullscreen_app_running()
        self._full_seconds = self._full_seconds + 1 if full else 0
        if self._full_seconds >= 2:
            if self.isVisible():
                self.hide()
            return
        if not self.isVisible():
            self.show()
        if sys.platform != "win32":
            return
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = int(self.winId())
        flags = 0x0001 | 0x0002 | 0x0010 | 0x0040  # no size, no move, no activate, show
        if self.settings.get("layer", "top") == "top":
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)
            return
        # Only on the desktop: right above the desktop itself, under every other window.
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.GetWindow.restype = ctypes.c_void_p
        user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_uint]
        progman = user32.FindWindowW("Progman", None)
        above = user32.GetWindow(progman, 3) if progman else None  # GW_HWNDPREV
        if above and int(above) != hwnd:
            user32.SetWindowPos(hwnd, above, 0, 0, 0, 0, flags)

    # -- mouse ---------------------------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            anchor = QPoint(round(self.brain.x), round(self.brain.y))
            self._offset = anchor - self._press
            self._dragging = False
            self._turns, self._last_dx = [], 0

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        point = event.globalPosition().toPoint()
        if not self._dragging and (point - self._press).manhattanLength() > 5:
            self._dragging = True
            self.brain.grab()
        if self._dragging:
            target = point + self._offset
            dx = target.x() - round(self.brain.x)
            if abs(dx) > 6:
                if self._last_dx and (dx > 0) != (self._last_dx > 0):
                    self._turns.append(time.monotonic())
                self._last_dx = dx
            self.brain.drag_to(target.x(), target.y())
            self._tick()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        self._press = None
        if self._dragging:
            now = time.monotonic()
            shaken = len([t for t in self._turns if now - t < 1.2]) >= 4
            self.brain.release(shaken=shaken)
            self.moved.emit(round(self.brain.x), round(self.brain.y))
        else:
            self.brain.event("spin")
        self._dragging = False

    def contextMenuEvent(self, event):
        words = {"ru": ("Погладить", "Спрятать до перезапуска"), "en": ("Pat", "Hide until restart"),
                 "ro": ("Mângâie", "Ascunde până la repornire")}.get(self.language, ("Pat", "Hide"))
        menu = PopupMenu(self)
        pat = menu.addAction(words[0])
        hide = menu.addAction(words[1])
        chosen = menu.exec(event.globalPos())
        if chosen is pat:
            self.brain.event("spin")
        elif chosen is hide:
            self.hide_requested.emit()
