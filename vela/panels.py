"""Glass surfaces lit by the preview, used by the side panels, dock and modals.

The glass is translucent and takes its color from the light behind it. Edges
that face the picture catch more of that light than the far ones.
"""

import math

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame

from .theme import RIM

GLASS = (9, 12, 18)
PANE = 112  # alpha over the lit room
SHEET = 158  # alpha over a modal's softened backdrop


def rounded(rect, radius):
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(rect), radius, radius)
    return shape


def room_light(widget):
    """The window's SceneLight, also for popups and modals; None outside Vela."""
    while widget is not None:
        light = getattr(widget, "light", None)
        if light is not None:
            return light
        widget = widget.parentWidget()
    return None


def paint_beneath(widget, painter):
    """Repaint the surface under a widget: its pane, or the lit room itself."""
    surface = widget.parentWidget()
    while surface is not None and not isinstance(surface, FrostedPanel):
        surface = surface.parentWidget()
    if surface is not None:
        surface.paint_underlay(painter, widget)
    elif room_light(widget):
        painter.save()
        painter.translate(-widget.mapTo(widget.window(), QPoint()))
        room_light(widget).paint(painter)
        painter.restore()


def tint(color, alpha):
    color = QColor(color)
    color.setAlpha(round(alpha))
    return color


class FrostedPanel(QFrame):
    """One pane. `solid` is for popups, which have no lit room behind them."""

    def __init__(self, parent=None, radius=16, solid=False):
        super().__init__(parent)
        self.radius = radius
        self.solid = solid
        self.floating = False  # a modal: lit from behind instead of from the side

    def rim(self):
        light = room_light(self)
        return light.rim() if light else QColor(RIM)

    def fill(self, painter, rect):
        """The glass itself, without its edge."""
        if self.solid:
            base, rim = QColor(18, 22, 30), self.rim()
            painter.fillRect(rect, base)
            painter.fillRect(rect, tint(rim, 12))
            return
        painter.fillRect(rect, QColor(*GLASS, SHEET if self.floating else PANE))

    def paint_underlay(self, painter, child):
        """Paint what lies beneath a child, so a cover or fade can hide content."""
        origin = child.mapTo(self, QPoint())
        painter.save()
        painter.translate(-origin)
        room = self.parentWidget()
        if self.floating and getattr(room, "paint_room", None):
            offset = self.mapTo(room, QPoint())
            painter.save()
            painter.translate(-offset)
            room.paint_room(painter)
            painter.restore()
        elif not self.solid and room_light(self):
            offset = self.mapTo(self.window(), QPoint())
            painter.save()
            painter.translate(-offset)
            room_light(self).paint(painter)
            painter.restore()
        self.fill(painter, self.rect())
        painter.restore()

    def edge(self):
        """A pen that is bright where the pane faces the picture."""
        rim, rect = self.rim(), QRectF(self.rect())
        light = room_light(self)
        if self.solid or self.floating or light is None:
            pen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            pen.setColorAt(0, tint(rim, 118))
            pen.setColorAt(min(1.0, 90 / max(1.0, rect.height())), tint(rim, 52))
            pen.setColorAt(1, tint(rim, 34))
            return QPen(pen, 1)
        center = QPointF(self.mapFrom(self.window(), light.stage().center()))
        near = math.hypot(
            max(rect.left() - center.x(), 0, center.x() - rect.right()),
            max(rect.top() - center.y(), 0, center.y() - rect.bottom()),
        )
        far = max(
            math.hypot(center.x() - x, center.y() - y)
            for x in (rect.left(), rect.right())
            for y in (rect.top(), rect.bottom())
        )
        glow = QRadialGradient(center, far)
        start = near / far
        for step, alpha in ((0.0, 150), (0.22, 96), (0.55, 48), (1.0, 26)):
            glow.setColorAt(start + (1 - start) * step, tint(rim, alpha))
        return QPen(glow, 1)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        shape = rounded(rect.adjusted(0.5, 0.5, -0.5, -0.5), self.radius)
        painter.setClipPath(shape)
        self.fill(painter, self.rect())
        sheen = QLinearGradient(0, 0, 0, 120)
        sheen.setColorAt(0, QColor(255, 255, 255, 13))
        sheen.setColorAt(1, QColor(255, 255, 255, 0))
        painter.fillRect(QRectF(0, 0, rect.width(), 120), sheen)
        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(self.edge())
        painter.drawPath(shape)
