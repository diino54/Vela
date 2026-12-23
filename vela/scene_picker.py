"""Picture tiles for the preview background; the hidden combo box keeps the state."""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from .light import scene_image
from .theme import FOCUS, TOKENS

NAMES = {"frosted": "Cube", "daylight": "Day", "night": "Night"}
PICTURE = QSize(70, 44)


def draw_cube(painter, center, size):
    """The scene's cube in miniature: three faces with its own blues."""
    half, rise = size * 0.87, size * 0.5
    top = center + QPointF(0, -size)
    left, right = center + QPointF(-half, -rise), center + QPointF(half, -rise)
    low_left, low_right = center + QPointF(-half, rise), center + QPointF(half, rise)
    bottom = center + QPointF(0, size)
    for face, color in (
        ((top, right, center, left), "#a8dcff"),
        ((left, center, bottom, low_left), "#2f7df0"),
        ((right, center, bottom, low_right), "#1b4fae"),
    ):
        painter.setBrush(QColor(color))
        painter.setPen(QPen(QColor(color), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolygon(QPolygonF(face))


def thumbnail(mode, ratio=2):
    pixmap = QPixmap(PICTURE * ratio)
    pixmap.fill(QColor("#0b1424"))
    painter = QPainter(pixmap)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    asset = Path(__file__).parent / "assets" / f"preview-{mode}.jpg"
    if asset.is_file():
        reader = QImageReader(str(asset))
        full = reader.size()
        scale = max(pixmap.width() / full.width(), pixmap.height() / full.height())
        reader.setScaledSize(QSize(round(full.width() * scale), round(full.height() * scale)))
        painter.drawImage(0, 0, reader.read())
    else:
        painter.drawImage(QRectF(pixmap.rect()), scene_image(mode))
        painter.scale(ratio, ratio)
        draw_cube(painter, QPointF(PICTURE.width() / 2, PICTURE.height() / 2), 11)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


class SceneTile(QPushButton):
    def __init__(self, mode, description):
        super().__init__(NAMES[mode])
        self.mode, self.picture = mode, None
        self.setObjectName("sceneTile")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setFixedSize(PICTURE.width() + 4, PICTURE.height() + 24)
        self.setAccessibleName(f"Background: {description}")
        self.setToolTip(description)

    def paintEvent(self, event):
        if self.picture is None:  # decoded once, when the menu first opens
            self.picture = thumbnail(self.mode)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        frame = QRectF(2, 2, PICTURE.width(), PICTURE.height())
        shape = QPainterPath()
        shape.addRoundedRect(frame, 8, 8)
        painter.setClipPath(shape)
        painter.drawPixmap(frame.topLeft(), self.picture)
        shade = QLinearGradient(frame.topLeft(), frame.bottomLeft())
        shade.setColorAt(0, QColor(255, 255, 255, 26 if self.underMouse() else 0))
        shade.setColorAt(1, QColor(255, 255, 255, 14 if self.underMouse() else 0))
        painter.fillRect(frame, shade)
        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        chosen = self.isChecked()
        if chosen:
            painter.setPen(QPen(QColor(FOCUS), 2))
            painter.drawRoundedRect(frame.adjusted(-0.5, -0.5, 0.5, 0.5), 8.5, 8.5)
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 60), 1))
            painter.drawRoundedRect(frame.adjusted(0.5, 0.5, -0.5, -0.5), 7.5, 7.5)
        font = self.font()
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(TOKENS["TEXT" if chosen else "QUIET"]))
        painter.drawText(
            QRectF(0, PICTURE.height() + 6, self.width(), 18), Qt.AlignCenter, self.text()
        )


class ScenePicker(QWidget):
    def __init__(self, choice):
        super().__init__()
        self.choice = choice
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)
        self.group = QButtonGroup(self)
        self.tiles = {}
        for index in range(choice.count()):
            mode = choice.itemData(index)
            tile = SceneTile(mode, choice.itemText(index))
            tile.clicked.connect(lambda _=False, index=index: choice.setCurrentIndex(index))
            self.group.addButton(tile)
            self.tiles[mode] = tile
            row.addWidget(tile)
        choice.currentIndexChanged.connect(self.sync)
        self.sync()

    def sync(self, *_):
        self.tiles[self.choice.currentData()].setChecked(True)
