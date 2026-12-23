"""The preview is the only lamp in Vela: the chosen scene lights every surface.

SceneLight paints one cached backdrop for the window: the colors of the scene,
brightest around the stage and falling off toward the edges. Glass surfaces are
translucent, so they take that light without a second blur. Changing the scene
crossfades two cached images; nothing here reads the preview or a game.
"""

import math
import random
from functools import lru_cache

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPixmap, QRadialGradient

from .motion import Motion

CROSSFADE = 700
ROOM = QColor("#07090d")  # the unlit window
CELLS = (8, 5)
STEP = 8  # the light is computed at one eighth of the window and scaled up

# Light each scene casts, row by row. The two photographs were sampled once with
# bright pixels weighted up, like a wall behind a screen; the cube scene uses the
# colors of its cube. Preview-only: no MangoHud value is derived from these.
SCENES = {
    "frosted": (
        "1c4a96 265fc0 3a80e2 5aa6f4 66b0f6 4590e0 2f74bc 276096",
        "1a4696 2459c2 2f72e6 4090f6 4a9af6 3680da 296cb2 22628e",
        "183f8c 1f4eb0 2760d4 2c74e6 2f7ae2 2a6cc4 2264a0 1f6286",
        "163778 1a4394 1f50b0 215cbc 225fb6 1f589c 1d5a82 1d5e72",
        "142f62 173a78 19438a 19498e 1a4a86 194876 1a4a64 1b4e5a",
    ),
    "daylight": (
        "82a7c8 7ba0c2 80aad0 87aed1 95bbe1 8db8e2 9dc0e3 adc7de",
        "81743c aa9663 8b7f4f 7a7446 6f735b 64716e 586760 4b503f",
        "958230 9f824a 8f8154 877c50 797a62 5e6f77 746a3f 997f44",
        "8f773c a68249 9a8962 7f6a44 977547 8e8559 727a73 6f7d7e",
        "92773b 8b7b33 a08853 7d735c 726c23 8a7e21 b29e6d aa9971",
    ),
    "night": (
        "002965 173564 053071 022d69 073474 134184 456ea7 0c3d81",
        "373e45 7b695c 4c4b4f 3d4042 1d3f69 133c71 6586ad 16263c",
        "373d34 725b4d 59514f 344359 244671 365b8c 4b6588 383c43",
        "3b3b3a 745b46 3b4967 5b4736 69513c 415b7e 476897 345d92",
        "7e5b36 47453c 3c4353 2f384f 2d3527 3e4528 485671 3b4c6b",
    ),
}


# A bright sky would wash out text on the glass; hold it to a readable level.
STRENGTH = {"frosted": 1.0, "daylight": 0.78, "night": 1.0}


def scene_image(mode):
    """The scene's light as a tiny image; scaling it up smoothly blurs it."""
    image = QImage(*CELLS, QImage.Format_RGB32)
    for y, row in enumerate(SCENES[mode]):
        for x, color in enumerate(row.split()):
            image.setPixelColor(x, y, QColor("#" + color))
    return image


@lru_cache(maxsize=3)
def scene_glow(mode):
    """The same light without visible cells, for painting at any size."""
    grown = scene_image(mode).scaled(96, 60, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return diffuse(grown, 5)


def diffuse(image, radius, passes=2):
    """A true blur for small opaque images: average shifted copies, then repeat.

    Scaling alone leaves visible cells; 64-bit color keeps dark ramps smooth.
    """
    image = image.convertToFormat(QImage.Format_RGBA64_Premultiplied)
    for _ in range(passes):
        for dx, dy in ((1, 0), (0, 1)):
            result = image.copy()
            painter = QPainter(result)
            for count in range(1, 2 * radius + 1):
                shift = (count + 1) // 2 * (1 if count % 2 else -1)
                painter.setOpacity(1 / (count + 1))
                painter.drawImage(shift * dx, shift * dy, image)
            painter.end()
            image = result
    return image


def soften(image, radius):
    """Blur a full-size image by about `radius` pixels; returns the same size."""
    size = image.size()
    small = image.scaled(
        max(2, size.width() // STEP),
        max(2, size.height() // STEP),
        Qt.IgnoreAspectRatio,
        Qt.SmoothTransformation,
    )
    result = QImage(size, QImage.Format_RGBX64)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawImage(QRectF(result.rect()), diffuse(small, max(1, radius // STEP)))
    painter.fillRect(result.rect(), QBrush(grain()))
    painter.end()
    return result.convertToFormat(QImage.Format_RGB32)


def grain():
    """Fixed fine noise: a matte texture that also hides gradient banding."""
    global _grain
    if _grain is None:
        source = random.Random(1)
        pixels = bytearray()
        for _ in range(160 * 160):
            level = 255 if source.random() < 0.5 else 0
            pixels.extend((level, level, level, source.randrange(0, 6)))
        _grain = QImage(bytes(pixels), 160, 160, 640, QImage.Format_RGBA8888).copy()
    return _grain


_grain = None


def render_light(mode, size, stage, scale):
    """Paint the window's backdrop for one scene around the stage rectangle."""
    width, height = max(2, size.width() // STEP), max(2, size.height() // STEP)
    colors = scene_image(mode).convertToFormat(QImage.Format_RGBA64_Premultiplied)
    small = QRectF(stage.x() / STEP, stage.y() / STEP, stage.width() / STEP, stage.height() / STEP)
    field = QImage(width, height, QImage.Format_RGBA64_Premultiplied)
    field.fill(Qt.black)
    painter = QPainter(field)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    grow = small.width() * 0.1
    # A wide wash over the whole room, then the halo right behind the picture.
    painter.setOpacity(0.55 * STRENGTH[mode])
    painter.drawImage(QRectF(0, 0, width, height), colors)
    painter.setOpacity(STRENGTH[mode])
    painter.drawImage(small.adjusted(-grow, -grow, grow, grow), colors)
    painter.end()
    field = diffuse(field, max(3, width // 26))
    painter = QPainter(field)
    painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    center = small.center()
    reach = math.hypot(max(center.x(), width - center.x()), max(center.y(), height - center.y()))
    fall = QRadialGradient(QPointF(0, 0), 1.0)
    for stop, alpha in ((0, 240), (0.3, 214), (0.55, 164), (0.8, 116), (1, 74)):
        fall.setColorAt(stop, QColor(0, 0, 0, alpha))
    painter.translate(center)
    painter.scale(reach, reach * 0.86)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(fall))
    painter.drawRect(QRectF(-4, -4, 8, 8))
    painter.end()
    canvas = QImage(round(size.width() * scale), round(size.height() * scale), QImage.Format_RGBX64)
    canvas.fill(ROOM)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawImage(QRectF(canvas.rect()), field)
    painter.fillRect(canvas.rect(), QBrush(grain()))
    painter.end()
    result = QPixmap.fromImage(canvas.convertToFormat(QImage.Format_RGB32))
    result.setDevicePixelRatio(scale)
    return result


def scene_rim(mode):
    """The scene's light as one pale color, for edges that face the stage."""
    image = scene_image(mode).scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    color = image.pixelColor(0, 0)
    return QColor.fromHslF(max(0.0, color.hslHueF()), min(0.9, color.hslSaturationF() + 0.2), 0.8)


class SceneLight(QObject):
    """Own the current scene's light, its crossfade and the cached backdrops."""

    changed = Signal()

    def __init__(self, window, stage):
        super().__init__(window)
        self.window = window
        self.stage = stage  # function returning the picture's rectangle in the window
        self.mode, self.previous = "frosted", None
        self.amount = 1.0
        self.cache = {}
        self.motion = Motion(self)
        self.motion.setDuration(CROSSFADE)
        self.motion.setEasingCurve(QEasingCurve.InOutCubic)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.valueChanged.connect(self.advance)
        self.motion.finished.connect(self.settle)

    def set_scene(self, mode, animate=True):
        if mode not in SCENES or mode == self.mode:
            return
        self.motion.stop()
        self.previous, self.mode = self.mode, mode
        if animate and self.window.isVisible():
            self.motion.start()
        else:
            self.settle()

    def advance(self, value):
        self.amount = float(value)
        self.changed.emit()

    def settle(self):
        self.amount, self.previous = 1.0, None
        self.cache = {mode: entry for mode, entry in self.cache.items() if mode == self.mode}
        self.changed.emit()

    def rim(self):
        """The current light as one pale color, for the edges of glass."""
        color = scene_rim(self.mode)
        if self.previous is None:
            return color
        old = scene_rim(self.previous)
        return QColor(
            *(
                round(a + (b - a) * self.amount)
                for a, b in zip(old.getRgb()[:3], color.getRgb()[:3])
            )
        )

    def pixmap(self, mode):
        """The backdrop for a scene, rendered again only when the room changes."""
        stage, scale = QRectF(self.stage()), self.window.devicePixelRatioF()
        key = (self.window.size(), stage, scale)
        if self.cache.get(mode, (None,))[0] != key:
            self.cache[mode] = (key, render_light(mode, self.window.size(), stage, scale))
        return self.cache[mode][1]

    def paint(self, painter, strength=1.0):
        """Light the window from (0, 0); strength 0 is the dark room."""
        rect, opacity = self.window.rect(), painter.opacity()
        if strength < 1:
            painter.fillRect(rect, ROOM)
        if self.previous is not None:
            painter.setOpacity(opacity * strength)
            painter.drawPixmap(rect, self.pixmap(self.previous))
        painter.setOpacity(opacity * strength * self.amount)
        painter.drawPixmap(rect, self.pixmap(self.mode))
        painter.setOpacity(opacity)

    def paint_scene(self, painter, rect):
        """The scene itself as colored light, at full strength, inside a rectangle."""
        if self.previous is not None:
            painter.drawImage(rect, scene_glow(self.previous))
            painter.setOpacity(self.amount)
        painter.drawImage(rect, scene_glow(self.mode))
        painter.setOpacity(1.0)
