"""Header, control centre and slider gestures for the painted, non-activating island."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF

from luxai.extensions_catalog import ISLAND_APPS, PLUGIN_BY_ID, island_apps, text

DAYS = {"ru": ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"), "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        "ro": ("Lu", "Ma", "Mi", "Jo", "Vi", "Sâ", "Du")}
QUICK_LABELS = {s.key[3:]: s.label for s in PLUGIN_BY_ID["status_island"].settings if s.key.startswith("qa_")}
HEADER = 48  # y of the first row below the header, in logical pixels


class IslandPanel:
    """Shared state for layout, hit testing and drawing. No child windows, no focus changes."""

    def _init_panel(self):
        self._page = "auto"
        self._apps = ()
        self._tiles = {}
        self._drag = None
        self._pressed = None

    def _configure_panel(self):
        from luxai.app_icons import tile_icon
        self._apps = island_apps(self.settings)
        # Resolve shell icons once, never on an animation frame.
        self._tiles = {key: tile_icon(key, size=40) for key in self._apps}
        self._pressed = self._drag = None
        self._page = "auto"

    def player(self):
        return next((a for a in (self.main, self.second, self.flags.get("player"))
                     if a is not None and a.kind == "media"), None)

    def _displayed(self):
        if self._page == "panel":
            return None
        if self._page == "music" and self.player() is not None:
            return self.player()
        return self.main

    def showing_panel(self):
        return self.expanded and not self.suppressed and self._displayed() is None

    def shows_volume(self):
        activity = self._displayed()
        return self.expanded and not self.suppressed and (activity is None or activity.kind == "media")

    def _panel_height(self):
        return ((54 if self.settings.get("panel_stats", True) else 0)
                + (38 if self.flags.get("volume") else 0) + (68 if self._apps else 0))

    def _select_panel(self, name):
        if name == "pin":
            self.pinned = not self.pinned
            if self.pinned and self._displayed() is None:
                self._page = "panel"
        elif name == "collapse":
            self._hover_timer.stop()
            self.expanded = self.pinned = False
        else:
            self._page = name
        self._hover_button = ""
        self._buttons.clear()
        self._retarget()
        self.update()

    def _hint(self, name):
        t = self._label
        if name.startswith("quick:"):
            return text(QUICK_LABELS.get(name[6:], ""), self.language)
        if name.startswith("app:"):
            return text(ISLAND_APPS.get(name[4:], ""), self.language)
        return {
            "settings": t("Настройки островка", "Island settings", "Setările insulei"),
            "view:panel": t("Панель управления", "Control centre", "Panou de control"),
            "view:auto": t("Сейчас", "Activity", "Activitate"),
            "view:music": t("Плеер", "Player", "Player"),
            "view:pin": (t("Открепить", "Unpin", "Desprinde") if self.pinned
                         else t("Закрепить", "Pin open", "Fixează")),
            "view:collapse": t("Свернуть", "Collapse", "Restrânge"),
            "sound:mute": (t("Включить звук", "Unmute Windows", "Activează sunetul")
                           if (self.flags.get("volume") or {}).get("muted")
                           else t("Выключить звук", "Mute Windows", "Oprește sunetul")),
            "slider:sound": t("Громкость Windows", "Windows volume", "Volum Windows"),
            "slider:seek": t("Перемотка", "Seek", "Derulare"),
            "media:previous": t("Предыдущий", "Previous", "Înapoi"),
            "media:next": t("Следующий", "Next", "Înainte"),
            "media:play_pause": t("Пуск / пауза", "Play / pause", "Redare / pauză"),
        }.get(name, "")

    def _paint_header(self, p, rect, main):
        s = self.s
        side = s(30)
        y = rect.top() + s(9)

        def button(x, key, icon, selected=False):
            box = QRectF(x, y, side, side)
            name = key if key == "settings" else "view:" + key
            hover = self._hover_button == name
            bg = QColor(self.accent) if selected else QColor("#ffffff")
            bg.setAlpha((80 if hover else 50) if selected else (44 if hover else 18))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawEllipse(box)
            self._icon(p, box.adjusted(s(7), s(7), -s(7), -s(7)), icon,
                       QColor(self.accent).lighter(120).name() if selected else "#dddddf")
            self._buttons.append((box, name))

        left = rect.left() + s(16)
        button(left, "panel", "layout-grid", main is None)
        if self.main is not None:
            music = self.main.kind == "media"
            button(left + s(36), "auto", "audio-lines" if music else "layers", main is self.main)
            if not music and self.player() is not None:
                button(left + s(72), "music", "audio-lines", main is not None and main.kind == "media")
        button(rect.right() - s(118), "settings", "settings")
        button(rect.right() - s(82), "pin", "pin", self.pinned)
        button(rect.right() - s(46), "collapse", "chevron-up" if self.top else "chevron-down")
        now = dt.datetime.now()
        day = DAYS[self.language][now.weekday()]
        hint = self._hint(self._drag[0] if self._drag else self._hover_button)
        label = hint or f"{day} {now:%d.%m}   ·   {now:%H:%M}"
        area = QRectF(rect.center().x() - s(74), y, s(148), side)
        p.setPen(QColor(255, 255, 255, 232 if hint else 182))
        p.setFont(self._font(12, True))
        p.drawText(area, Qt.AlignmentFlag.AlignCenter,
                   QFontMetricsF(p.font()).elidedText(label, Qt.TextElideMode.ElideRight, area.width()))

    def _paint_panel(self, p, rect):
        s = self.s
        y = rect.top()
        if self.settings.get("panel_stats", True):
            width = (rect.width() - s(10)) / 2
            for i, (key, color) in enumerate((("cpu", self.accent), ("ram", "#52c9be"))):
                card = QRectF(rect.left() + i * (width + s(10)), y, width, s(48))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 20))
                p.drawRoundedRect(card, s(14), s(14))
                area = card.adjusted(s(14), s(6), -s(14), -s(21))
                p.setPen(QColor("#c7c7cd"))
                p.setFont(self._font(11.5, True))
                p.drawText(area, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, key.upper())
                value = self.flags.get("system", {}).get(key)
                p.setPen(QColor("#ffffff"))
                p.setFont(self._font(14, True))
                p.drawText(area, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                           f"{value}%" if value is not None else "—")
                self._paint_bar(p, QRectF(area.left(), y + s(32), area.width(), s(5)), (value or 0) / 100, QColor(color))
            y += s(54)
        if self.flags.get("volume"):
            self._paint_volume(p, QRectF(rect.left(), y, rect.width(), s(32)))
            y += s(38)
        if self._apps:
            step = min(s(66), rect.width() / len(self._apps))
            x = rect.center().x() - step * len(self._apps) / 2
            p.setFont(self._font(10.5, True))
            metrics = QFontMetricsF(p.font())
            for key in self._apps:
                name = "app:" + key
                box = QRectF(x, y, step, s(58))
                hovered = self._hover_button == name
                icon = QRectF(box.center().x() - s(20), y, s(40), s(40))
                if hovered:
                    icon.translate(0, -s(2))
                self._tiles[key].paint(p, icon.toAlignedRect())
                caption = QRectF(x + s(1), y + s(40), step - s(2), s(17))
                p.setPen(QColor("#ffffff" if hovered else "#c7c7cd"))
                title = (self._label("Файлы", "Files", "Fișiere") if key == "explorer"
                         else text(ISLAND_APPS[key], self.language))
                p.drawText(caption, Qt.AlignmentFlag.AlignCenter,
                           metrics.elidedText(title, Qt.TextElideMode.ElideRight, caption.width()))
                self._buttons.append((box, name))
                x += step

    def _paint_volume(self, p, rect):
        s = self.s
        volume = self.flags["volume"]
        muted = volume.get("muted")
        value = self._slider_value("slider:sound", volume["level"])
        side = s(30)
        speaker = QRectF(rect.left(), rect.center().y() - side / 2, side, side)
        if self._hover_button == "sound:mute":
            self._button_back(p, speaker, "sound:mute", round_=True)
        self._icon(p, speaker.adjusted(s(6), s(6), -s(6), -s(6)),
                   "volume-x" if muted else "volume-2", "#ff7067" if muted else "#eeeeee")
        self._buttons.append((speaker, "sound:mute"))
        color = QColor("#949498" if muted else "#eeeeee")
        track = QRectF(speaker.right() + s(8), speaker.top(), rect.width() - s(84), side)
        self._paint_slider(p, track, "slider:sound", value, color)
        p.setFont(self._font(12, True))
        p.setPen(color)
        p.drawText(rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{round(value * 100)}%")

    def _slider_value(self, name, default):
        return self._drag[2] if self._drag and self._drag[0] == name else default

    def _paint_slider(self, p, track, name, value, color):
        s = self.s
        active = self._hover_button == name or (self._drag and self._drag[0] == name)
        h = s(7 if active else 5)
        bar = QRectF(track.left(), track.center().y() - h / 2, track.width(), h)
        self._paint_bar(p, bar, value, QColor(self.accent) if active else color)
        if active:
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(bar.center() + (bar.topRight() - bar.topLeft()) * (value - 0.5), s(6), s(6))
        self._buttons.append((track, name))
