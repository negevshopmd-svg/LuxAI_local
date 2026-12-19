"""Menu-style choices with the standard Qt model, popup and keyboard handling."""
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QFrame, QListView,
                               QMenu, QStyle, QStyledItemDelegate)

from luxai.icons import icon


def _rounded(window):
    window.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)


class PopupMenu(QMenu):
    def __init__(self, parent=None):
        super().__init__(parent)
        _rounded(self)


class _ChoiceRow(QStyledItemDelegate):
    def sizeHint(self, option, index):
        metrics = option.fontMetrics
        return QSize(metrics.horizontalAdvance(str(index.data() or "")) + 74, max(33, metrics.height() + 14))

    def paint(self, painter, option, index):
        self.initStyleOption(option, index)
        view = self.parent()
        combo = view.combo
        active = combo is not None and index.row() == combo.currentIndex()
        highlighted = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        palette = view.palette()
        box = option.rect
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if enabled and (active or highlighted):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(palette.highlight() if highlighted else palette.alternateBase())
            painter.drawRoundedRect(box, 6, 6)
        color = palette.color(QPalette.ColorGroup.Active if enabled else QPalette.ColorGroup.Disabled,
                              QPalette.ColorRole.Text)
        offset = 12
        if view.with_icons:
            if not option.icon.isNull():
                option.icon.paint(painter, QRect(box.left()+10, box.center().y()-9, 18, 18),
                                  Qt.AlignmentFlag.AlignCenter, QIcon.Mode.Normal if enabled else QIcon.Mode.Disabled)
            offset = 40
        if active:
            icon("check", color=color.name()).paint(painter, QRect(box.right()-26, box.center().y()-8, 16, 16))
        area = box.adjusted(offset, 0, -34 if combo else -12, 0)
        painter.setFont(option.font)
        painter.setPen(color)
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         option.fontMetrics.elidedText(option.text, Qt.TextElideMode.ElideRight, max(0, area.width())))
        painter.restore()


class _ChoiceList(QListView):
    def __init__(self, combo=None):
        super().__init__()
        self.combo = combo
        self.with_icons = False
        self.setObjectName("JarvisChoices")
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setFrameShape(QFrame.Shape.NoFrame)


class ChoiceBox(QComboBox):
    """Let a wheel scroll the settings page without silently changing a saved option."""

    def wheelEvent(self, event):
        event.ignore()

    def showPopup(self):
        if not self.count():
            return
        if not isinstance(self.view(), _ChoiceList):
            view = _ChoiceList(self)
            self.setView(view)
            self.setItemDelegate(_ChoiceRow(view))
            window = view.window()
            window.setObjectName("JarvisChoiceWindow")
            _rounded(window)
        view = self.view()
        view.with_icons = any(not self.itemIcon(i).isNull() for i in range(self.count()))
        # Long option labels (models, monitors, audio devices) may need more room than the field.
        screen = self.screen().availableGeometry()
        width = min(screen.width(), max(self.width(), min(view.sizeHintForColumn(0) + 26, 560)))
        view.setMinimumWidth(width)
        super().showPopup()


class ChoiceCompleter(QCompleter):
    def __init__(self, items, parent):
        super().__init__(items, parent)
        view = _ChoiceList()
        view.setProperty("completion", True)
        self.setPopup(view)
        _rounded(view)
        # This view paints the popup itself. Allow Qt to draw its styled background.
        view.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
        view.setItemDelegate(_ChoiceRow(view))
