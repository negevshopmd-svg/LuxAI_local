"""Command-library indentation, guides and chevrons in the app palette."""
from __future__ import annotations

from PySide6.QtCore import QPersistentModelIndex, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QTreeWidget

from luxai.styles import theme_colors


class CommandTreeWidget(QTreeWidget):
    """Paint the indentation gutter as part of each row, with tree guides.

    Native branch primitives may use the OS highlight palette rather than the
    application's item stylesheet. Keep QTreeWidget's expansion/keyboard logic,
    but draw this small area ourselves so hover cannot create a green block.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._colors = theme_colors()
        self._hovered_index = QPersistentModelIndex()
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)

    def set_colors(self, colors):
        self._colors = dict(colors)
        self.viewport().update()

    def mouseMoveEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        current = QPersistentModelIndex(index.siblingAtColumn(0))
        if current != self._hovered_index:
            self._hovered_index = current
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        # A row's child edit/menu button is still inside the same viewport.
        if not self.viewport().rect().contains(self.viewport().mapFromGlobal(QCursor.pos())):
            self._hovered_index = QPersistentModelIndex()
            self.viewport().update()
        super().leaveEvent(event)

    def drawRow(self, painter, option, index):
        row = index.siblingAtColumn(0)
        if self.selectionModel().isSelected(row):
            self._draw_row_highlight(painter, option.rect, row, self._colors["selection"])
        elif self._hovered_index == row:
            self._draw_row_highlight(painter, option.rect, row, self._colors["hover"])
        super().drawRow(painter, option, index)

    def _draw_row_highlight(self, painter, row_rect, index, color):
        # Start at the disclosure cell. Ancestor guides remain on the library surface.
        rect = QRectF(row_rect).adjusted(2, 3, -3, -3)
        content = self.visualRect(index)
        inset = max(0, self.indentation() - 2)
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            rect.setRight(min(rect.right(), content.right() + inset))
        else:
            rect.setLeft(max(rect.left(), content.left() - inset))
        if rect.isEmpty():
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(rect, 7, 7)
        painter.restore()

    def drawBranches(self, painter, rect, index):
        """Deliberately avoid the platform's PE_IndicatorBranch primitive."""
        row = index.siblingAtColumn(0)
        selected = self.selectionModel().isSelected(row)
        hovered = self._hovered_index == row
        colors = self._colors
        painter.save()
        painter.setClipRect(rect)
        # Qt paints a native selection rectangle through the branch gutter.
        # Clear that primitive, then repeat only the clipped part of our highlight.
        painter.fillRect(rect, QColor(colors["surface"]))
        if selected or hovered:
            row_rect = QRect(0, rect.y(), self.viewport().width(), rect.height())
            self._draw_row_highlight(painter, row_rect, row, colors["selection"] if selected else colors["hover"])
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        cell = min(self.indentation(), rect.width())
        x = rect.left() + (cell - 1) / 2 if rtl else rect.right() - (cell - 1) / 2
        self._draw_guides(painter, rect, self.itemFromIndex(row), int(x), rtl)
        if self.model().hasChildren(row):
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(colors["text"] if selected or hovered else colors["muted"]))
            pen.setWidthF(1.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            y = rect.center().y() + 0.5
            path = QPainterPath()
            if self.isExpanded(row):
                path.moveTo(x - 3, y - 1.5)
                path.lineTo(x, y + 1.5)
                path.lineTo(x + 3, y - 1.5)
            else:
                direction = -1 if rtl else 1
                path.moveTo(x - 1.5 * direction, y - 3)
                path.lineTo(x + 1.5 * direction, y)
                path.lineTo(x - 1.5 * direction, y + 3)
            painter.drawPath(path)
        painter.restore()

    def _draw_guides(self, painter, rect, item, x, rtl):
        """Keep every rail continuous through its visible subtree."""
        guide = QColor(self._colors["muted"])
        guide.setAlphaF(0.20)
        step = self.indentation() * (1 if rtl else -1)
        continues = item is not None and item.isExpanded() and any(
            not item.child(i).isHidden() for i in range(item.childCount())
        )
        while item is not None and (parent := item.parent()) is not None:
            x += step
            if not rect.left() <= x <= rect.right():
                break
            following = range(parent.indexOfChild(item) + 1, parent.childCount())
            # Later visible rows in an inner branch also extend the outer rail.
            continues = continues or any(not parent.child(i).isHidden() for i in following)
            end = rect.bottom() if continues else rect.center().y()
            painter.fillRect(x, rect.top(), 1, end - rect.top() + 1, guide)
            item = parent
