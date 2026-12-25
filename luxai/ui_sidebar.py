"""Navigation rail for Jarvis. The main window owns page selection."""
from __future__ import annotations

from typing import ClassVar
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFont, QPainter
from luxai.icons import icon, set_button_icon, theme_color
from luxai.ui_i18n import tr, normalize_language
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

VERSION_FILE = Path(__file__).resolve().parents[1] / "version.txt"


def application_version() -> str:
    """Read the installed version independently of the process directory."""
    try:
        value = VERSION_FILE.read_text(encoding="utf-8-sig").strip()
        return value if value and len(value) <= 32 and not any(c.isspace() for c in value) else "—"
    except (OSError, UnicodeError):
        return "—"


def is_beta(version: str) -> bool:
    """Before 1.0.0 Jarvis is a beta (0.4.5r → True, 1.0.0 → False, «—» → False)."""
    import re
    match = re.match(r"v?(\d+)\.", str(version).strip())
    return bool(match) and int(match.group(1)) < 1


class BrandMark(QWidget):
    """The same scalable Jarvis mark used by the window and system tray."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(48, 48)
        self.setProperty("jarvisBrandMark", True)

    def paintEvent(self, event):
        painter = QPainter(self)
        icon("jarvis", color=theme_color("accent", self), size=48).paint(painter, self.rect())


class VersionLabel(QLabel):
    """Keep the release number readable with native Windows font metrics."""

    def __init__(self, text):
        super().__init__(text)
        self._fitting_font = False
        self.companion = None  # 0.4.5u: the «BETA» word beside it, kept in the same font and line
        self._fit_font()

    def set_companion(self, label):
        self.companion = label
        self._fit_font()

    def _set_font_size(self, pixels):
        font = QFont("Segoe UI")
        font.setPixelSize(pixels)
        font.setWeight(QFont.Weight.Normal)
        font.setStretch(QFont.Stretch.Unstretched)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        if self.font() != font:
            self.setFont(font)
        # A local declaration wins over inherited native/stylesheet fonts.
        # Color still comes from the shared dark/light SidebarVersion rule.
        style = (
            f"font-family:'Segoe UI','Onest'; font-size:{pixels}px; "
            "font-weight:400; letter-spacing:0px; padding:0;"
        )
        if self.styleSheet() != style:
            self.setStyleSheet(style)
        companion = getattr(self, "companion", None)
        if companion is not None:
            # the same family and size as the number (only bolder), so both stand on one baseline;
            # different fonts centred in one row put «BETA» higher than the version (reported)
            bold = QFont(font)
            bold.setWeight(QFont.Weight.Bold)
            bold.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
            companion.setFont(bold)
            companion_style = (f"font-family:'Segoe UI','Onest'; font-size:{pixels}px; "
                               "font-weight:700; letter-spacing:1px; padding:0; border:none;")
            if companion.styleSheet() != companion_style:
                companion.setStyleSheet(companion_style)

    def _fit_font(self):
        if self._fitting_font:
            return
        self._fitting_font = True
        try:
            # Qt's Windows style/font substitution can differ from Linux even
            # at the same logical DPI. Measure the effective font, rather than
            # assuming a stylesheet pixel size guarantees the string fits.
            for pixels in (10, 9, 8):
                self._set_font_size(pixels)
                if self.fontMetrics().horizontalAdvance(self.text()) <= self.contentsRect().width():
                    break
            self.setMinimumHeight(max(16, self.fontMetrics().height()))
            companion = getattr(self, "companion", None)
            if companion is not None:  # one height for both: the same vertical place for the same font
                height = max(16, self.fontMetrics().height(), companion.fontMetrics().height())
                self.setFixedHeight(height)
                companion.setFixedHeight(height)
        finally:
            self._fitting_font = False

    def event(self, event):
        result = super().event(event)
        if hasattr(self, "_fitting_font") and event.type() in (
            QEvent.Type.Resize, QEvent.Type.Show,
            QEvent.Type.FontChange, QEvent.Type.StyleChange,
        ):
            self._fit_font()
        return result


class NavigationSidebar(QFrame):
    page_selected = Signal(int)
    collapsed_changed = Signal(bool)

    PAGES: ClassVar[list] = [
        ("house", "Главная"),
        ("list-checks", "Команды"),
        ("blocks", "Дополнения"),
        ("bot", "Jarvis AI"),
        ("settings", "Настройки"),
        ("puzzle", "Расширения"),
    ]
    # Page indices stay stable (tests and MainWindow refer to them); the
    # Extensions page (index 5) is shown between Addons and Jarvis AI.
    NAV_ORDER = (0, 1, 2, 5, 3, 4)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(177)
        self._collapsed = False
        self._language = "ru"

        column = QVBoxLayout(self)
        column.setContentsMargins(14, 18, 14, 18)
        column.setSpacing(6)

        brand = QHBoxLayout()
        brand.setContentsMargins(3, 0, 0, 0)
        self.mark = BrandMark()
        brand.addWidget(self.mark)
        self.brand_text = QLabel("JARVIS")
        self.brand_text.setObjectName("SidebarBrand")
        self.brand_text.setStyleSheet("font-size:15px; font-weight:700; letter-spacing:1px;")
        brand.addWidget(self.brand_text)
        brand.addStretch()
        column.addLayout(brand)
        column.addSpacing(23)

        self.nav_buttons = []
        for idx, (icon_name, label) in enumerate(self.PAGES):
            button = QPushButton(label)
            button.setObjectName("Nav")
            button.setProperty("active", idx == 0)
            button.setProperty("collapsed", False)
            set_button_icon(button, icon_name, size=21)
            button.setToolTip(label)
            button.setAccessibleName(label)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(45)
            button.clicked.connect(lambda checked=False, i=idx: self.page_selected.emit(i))
            self.nav_buttons.append(button)
        for idx in self.NAV_ORDER:
            column.addWidget(self.nav_buttons[idx])
        column.addStretch()

        self.collapse = QPushButton("Свернуть")
        self.collapse.setObjectName("Nav")
        set_button_icon(self.collapse, "panel-left-close", size=21, role="muted")
        self.collapse.setMinimumHeight(42)
        self.collapse.clicked.connect(self.toggle_collapsed)
        column.addWidget(self.collapse)

        version = application_version()
        beta = is_beta(version)
        self.version_label = VersionLabel(version)
        self.version_label.setObjectName("SidebarVersion")
        self.version_label.setTextFormat(Qt.TextFormat.PlainText)
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.version_label.setMinimumHeight(16)
        name = f"Jarvis {version}" + (" (Beta)" if beta else "")
        self.version_label.setToolTip(name)
        self.version_label.setAccessibleName(name)
        # 0.4.5s: «BETA» to the left of the number while the version is below 1.0.0 (open sidebar only)
        self.version_row = QWidget()
        self.version_row.setObjectName("SidebarVersionRow")
        row = QHBoxLayout(self.version_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self.beta_label = QLabel("BETA")
        self.beta_label.setObjectName("SidebarBeta")
        self.beta_label.setProperty("i18n_skip", True)
        self.beta_label.setToolTip(name)
        self.beta_label.setVisible(beta)
        self._beta = beta
        row.addStretch(1)
        row.addWidget(self.beta_label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.version_label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        # 0.4.5t: both hug their text, so the pair is centred as one piece (a wider label read as «to the right»)
        self.version_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.beta_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.beta_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        self.version_label.set_companion(self.beta_label)
        column.addWidget(self.version_row)

    def set_active(self, index):
        for i, button in enumerate(self.nav_buttons):
            button.setProperty("active", i == index)
            set_button_icon(button, self.PAGES[i][0], size=21)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def set_collapsed(self, collapsed: bool):
        """Restore a saved boolean without emitting a user preference change."""
        collapsed = collapsed is True
        if self._collapsed == collapsed:
            return
        self._collapsed = collapsed
        self.setFixedWidth(76 if self._collapsed else 177)
        # The longer release string also needs room with Windows font metrics.
        # Keep the icon centres unchanged while using the rail's spare width.
        margin = 10 if self._collapsed else 14
        self.layout().setContentsMargins(margin, 18, margin, 18)
        self.brand_text.setVisible(not self._collapsed)
        self.beta_label.setVisible(self._beta and not self._collapsed)
        self.version_label.setMinimumWidth(76 - 2 * margin if self._collapsed else 0)
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter if self._collapsed
                                        else Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.set_language(self._language)

    def toggle_collapsed(self):
        self.set_collapsed(not self._collapsed)
        self.collapsed_changed.emit(self._collapsed)

    def set_language(self, language):
        self._language = normalize_language(language)
        for (icon_name, title), button in zip(self.PAGES, self.nav_buttons):
            label = tr(title, self._language)
            button.setToolTip(label)
            button.setAccessibleName(label)
            button.setProperty("collapsed", self._collapsed)
            button.setText("" if self._collapsed else label)
            set_button_icon(button, icon_name, size=21)
            button.style().unpolish(button)
            button.style().polish(button)
        caption = ({"ru": "Развернуть", "en": "Expand", "ro": "Extinde"}[self._language]
                   if self._collapsed else tr("Свернуть", self._language))
        self.collapse.setText("" if self._collapsed else caption)
        self.collapse.setToolTip(caption)
        self.collapse.setAccessibleName(caption)
        self.collapse.setProperty("collapsed", self._collapsed)
        set_button_icon(self.collapse, "panel-left-open" if self._collapsed else "panel-left-close", size=21, role="muted")
        self.collapse.style().unpolish(self.collapse)
        self.collapse.style().polish(self.collapse)
