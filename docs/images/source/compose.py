"""Compose the README images from real Vela captures, lit by Vela's own light.

Every picture is a small Vela room: light.py casts the light of the scene shown on
its stage, exactly as in the app. Captures sit beside this file. Run from the
repository root: QT_QPA_PLATFORM=offscreen python3 -B docs/images/source/compose.py
"""

import re
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE.parents[2]))

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from vela.icons import _shape
from vela.light import diffuse, render_light, scene_rim
from vela.panels import rounded, tint

OUT = SOURCE.parent
WIDTH = 1200  # canvas units; GitHub shows about 900 px
SCALE = 1.5
TEXT, BODY, QUIET, LINK = "#eef1f6", "#dfe4ec", "#b9c1cd", "#a9cbff"


def capture(name):
    image = QImage(str(SOURCE / f"{name}.webp"))
    assert not image.isNull(), name
    return image


class Room:
    """One lit canvas; `stage` is the picture the light comes from."""

    def __init__(self, mode, height, stage, edge=True):
        self.mode, self.height, self.edge = mode, height, edge
        self.image = QImage(round(WIDTH * SCALE), round(height * SCALE), QImage.Format_ARGB32)
        self.image.fill(Qt.transparent)
        self.painter = painter = QPainter(self.image)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        painter.scale(SCALE, SCALE)
        painter.setClipPath(rounded(QRectF(0, 0, WIDTH, height), 22))
        light = render_light(mode, QSize(WIDTH, height), QRectF(stage), SCALE)
        painter.drawPixmap(0, 0, light)

    def picture(self, image, target, crop=None, radius=14):
        """A capture behind rounded glass, with the thin edge of the app's stage."""
        painter, target = self.painter, QRectF(target)
        crop = QRectF(crop or image.rect())
        # Reduce in one good step; the painter alone would skip source pixels.
        size = (target.size() * SCALE).toSize()
        part = image.copy(crop.toRect()).scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        painter.save()
        painter.setClipPath(rounded(target, radius), Qt.IntersectClip)
        painter.drawImage(target, part)
        painter.restore()
        painter.setPen(QPen(tint(scene_rim(self.mode), 92), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(rounded(target.adjusted(0.5, 0.5, -0.5, -0.5), radius))

    def halo(self, image, target, strength=0.9):
        """Extra spill right behind a picture, from that picture's own colors."""
        target = QRectF(target)
        small = image.scaled(150, 94, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        field = QImage(240, 188, QImage.Format_RGB32)
        field.fill(Qt.black)
        painter = QPainter(field)
        painter.drawImage(45, 47, small)
        painter.end()
        field = diffuse(field, 13, passes=3)
        width, height = target.width() * 240 / 150, target.height() * 188 / 94
        spread = QRectF(0, 0, width, height)
        spread.moveCenter(target.center())
        self.painter.save()
        self.painter.setCompositionMode(QPainter.CompositionMode_Plus)
        self.painter.setOpacity(strength)
        self.painter.drawImage(spread, field)
        self.painter.restore()

    def shadow(self, target, radius, spread=30, strength=74):
        painter = self.painter
        painter.save()
        painter.setPen(Qt.NoPen)
        for step in range(spread, 0, -2):
            painter.setBrush(QColor(2, 4, 9, round(strength * 2.6 / spread)))
            painter.drawPath(
                rounded(QRectF(target).adjusted(-step, -step + 8, step, step + 8), radius + step)
            )
        painter.restore()

    def text(self, x, baseline, text, size, color=TEXT, weight=QFont.DemiBold, spacing=0.0):
        font = QFont("Noto Sans")
        font.setPixelSize(size)
        font.setWeight(weight)
        font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        path = QPainterPath()
        path.addText(QPointF(x, baseline), font, text)
        self.painter.fillPath(path, QColor(color))
        return path.boundingRect()

    def save(self, name):
        painter = self.painter
        if self.edge:
            fade = QLinearGradient(0, 0, 0, self.height)
            fade.setColorAt(0, tint(scene_rim(self.mode), 90))
            fade.setColorAt(1, tint(scene_rim(self.mode), 28))
            painter.setPen(QPen(fade, 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(rounded(QRectF(0.5, 0.5, WIDTH - 1, self.height - 1), 22))
        painter.end()
        publish(self.image, name)


def publish(image, name):
    path = OUT / f"{name}.webp"
    assert image.save(str(path), "webp", 90), path
    print(name, f"{image.width()}x{image.height()}", path.stat().st_size // 1024, "KiB")


def logo(painter, target):
    QSvgRenderer(str(SOURCE.parents[2] / "vela/assets/vela.svg")).render(painter, QRectF(target))


def hero():
    stage = QRectF(500, 50, 640, 400)
    room = Room("night", 500, stage)
    room.halo(capture("scene-night"), stage)
    logo(room.painter, QRectF(60, 84, 74, 74))
    room.text(55, 262, "Vela", 104, weight=QFont.Bold, spacing=-2.5)
    room.text(60, 324, "Your MangoHud,", 34, BODY)
    room.text(60, 368, "styled live.", 34, BODY)
    room.text(60, 420, "HUD, frame limiter and ReShade for Linux", 20, LINK, QFont.Normal)
    room.picture(capture("scene-night"), stage, radius=16)
    room.save("hero")


def blur():
    left, right = QRectF(28, 84, 562, 362), QRectF(610, 84, 562, 362)
    room = Room("daylight", 474, left.united(right))
    for target, name, title in ((left, "blur-off", "Blur off"), (right, "blur-on", "Blur on")):
        room.text(target.left() + 2, 62, title, 23)
        room.picture(capture(name), target)
    room.save("blur-hud")


def capsule():
    pills = [QRectF(28, 28 + i * 100, 560, 90) for i in range(4)]
    detail = QRectF(608, 28, 564, 390)
    room = Room("night", 446, pills[0].united(detail))
    for target, state in zip(pills, ("compact", "high", "uneven", "stutter")):
        room.picture(capture(f"capsule-{state}"), target)
    room.picture(capture("capsule-open"), detail)
    room.save("capsule-hud")


def limiter():
    stage = QRectF(28, 28, 785, 390)
    room = Room("frosted", 446, stage)
    room.picture(capture("limit-scene"), stage)
    image = capture("limit-panel")
    width = image.width() * 390 / image.height()
    room.picture(image, QRectF(1172 - width, 28, width, 390), radius=16 * width / 268)
    room.save("frame-limiter")


def modal(name, source, mode="frosted"):
    """The top of a modal at reading size, over the room it opens in."""
    image = capture(source)
    target = QRectF(40, 36, 1120, 1120 * image.height() / image.width())
    room = Room(mode, 470, QRectF(260, -60, 680, 300))
    room.shadow(target, 18)
    room.picture(image, target, radius=17)
    fade = QLinearGradient(0, 380, 0, 470)
    fade.setColorAt(0, QColor(7, 9, 13, 0))
    fade.setColorAt(1, QColor(7, 9, 13, 170))
    room.painter.fillRect(QRectF(0, 380, WIDTH, 90), fade)
    room.save(name)


GLASS = """<defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="{0}"/><stop offset="1" stop-color="{1}"/></linearGradient>
<linearGradient id="e" x2="0" y2="1"><stop stop-color="{2}"/><stop offset="1" stop-color="{3}"/></linearGradient></defs>"""
DARK = ("#232b3a", "#121722", "#6f7f98", "#333d4e")
BLUE = ("#2f7bea", "#2468ce", "#8ab8ff", "#4a88e4")


def line_icon(name, x, y, side):
    svg = re.sub(r' (width|height)="\d+"(?=[^>]*viewBox)', "", _shape(name, side, TEXT))
    return svg.replace("<svg ", f'<svg x="{x}" y="{y}" width="{side}" height="{side}" ', 1)


def outline(path):
    """Text as shapes, so a button looks the same without the font."""
    data, index = [], 0
    while index < path.elementCount():
        item = path.elementAt(index)
        if item.isMoveTo() or item.isLineTo():
            data.append(f"{'M' if item.isMoveTo() else 'L'}{item.x:.1f} {item.y:.1f}")
            index += 1
        else:
            points = [path.elementAt(index + step) for step in range(3)]
            data.append("C" + " ".join(f"{point.x:.1f} {point.y:.1f}" for point in points))
            index += 3
    return "".join(data)


def vector(name, title, width, height, radius, colors, body):
    text = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img"><title>{title}</title>{GLASS.format(*colors)}'
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="{radius}" '
        f'fill="url(#g)" stroke="url(#e)"/>{body}</svg>\n'
    )
    (OUT / f"{name}.svg").write_text(text)


def button(name, title, icon, colors=DARK):
    """A pill from Vela's dock, linked from the README."""
    font = QFont("Noto Sans")
    font.setPixelSize(16)
    font.setWeight(QFont.DemiBold)
    path = QPainterPath()
    path.addText(QPointF(46, 27.5), font, title)
    width = round(path.boundingRect().right() + 22)
    body = f'{line_icon(icon, 18, 12, 20)}<path fill="#fff" d="{outline(path)}"/>'
    vector(name, title, width, 44, 21.5, colors, body)


def tile(name, title, icon):
    """The icon tile of a tool row, beside a feature heading."""
    vector(name, title, 40, 40, 10, DARK, line_icon(icon, 9, 9, 22))


def whole(name, source, radius, width):
    """A capture as it is, except for its rounded corners."""
    image = capture(source).scaledToWidth(width, Qt.SmoothTransformation)
    result = QImage(image.size(), QImage.Format_ARGB32)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setClipPath(rounded(QRectF(result.rect()), radius))
    painter.drawImage(0, 0, image)
    painter.end()
    publish(result, name)


if __name__ == "__main__":
    app = QApplication([])
    hero()
    whole("main-window", "window-daylight", 24, 1800)
    blur()
    capsule()
    limiter()
    modal("google-fonts", "fonts-modal")
    modal("reshade", "reshade-modal")
    whole("font-browser", "fonts-modal", 26, 1600)
    button("nav-install", "Install", "download", BLUE)
    button("nav-steam", "Use it in Steam", "game")
    button("nav-features", "Features", "effects")
    button("nav-docs", "Documentation", "session")
    tile("icon-blur", "Background", "page-background")
    tile("icon-capsule", "Capsule", "page-capsule")
    tile("icon-fonts", "Fonts", "page-text")
    tile("icon-limiter", "Frame limiter", "page-metrics")
    tile("icon-reshade", "ReShade", "effects")
