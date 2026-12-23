"""One set of line icons, drawn at one stroke weight in the colors a state needs.

Shapes come from the 24-unit table below or from vela/assets/<name>.svg. Icons
are rendered once per size and color; the assets keep their own preview color.
"""

import re
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .theme import TOKENS

STROKE = 1.5  # logical px at every size
INK, QUIET, DIM = TOKENS["TEXT"], TOKENS["QUIET"], "#76808f"  # DIM: disabled icons
ASSETS = Path(__file__).parent / "assets"
SHAPES = {
    "game": '<path d="M8 7h8c3 0 5 3 5 9 0 3-3 3-5 0H8c-2 3-5 3-5 0 0-6 2-9 5-9Z"/><path d="M7 10v5m-2.5-2.5h5M16 11h.01M18 14h.01"/>',
    "download": '<path d="M12 4v11m-4-4 4 4 4-4M4 19h16"/>',
    "sliders": '<path d="M4 7h9m4 0h3M4 17h3m4 0h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10H3Z"/>',
    "edit": '<path d="m14 5 5 5M4 20l5-1L21 7l-5-5L4 14Z"/>',
    "monitor": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "session": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M3 8h18M8 8v13"/>',
    "gpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 3v3m6-3v3M9 18v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
    "color": '<circle cx="9" cy="9" r="5"/><circle cx="15" cy="9" r="5"/><circle cx="12" cy="15" r="5"/>',
    "refresh": '<path d="M20 8a8 8 0 1 0 0 8M20 3v5h-5"/>',
    "scale": '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 16l8-8m-5 0h5v5"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5Z"/><path d="m3 12.5 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    "effects": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9Z"/><path d="M19 16v5m-2.5-2.5h5"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "minus": '<path d="M6 12h12"/>',
    "plus": '<path d="M12 6v12M6 12h12"/>',
    "left": '<path d="m14.5 6-6 6 6 6"/>',
    "right": '<path d="m9.5 6 6 6-6 6"/>',
    "up": '<path d="m6 14.5 6-6 6 6"/>',
    "down": '<path d="m6 9.5 6 6 6-6"/>',
    "external": '<path d="M9 6H6a1.5 1.5 0 0 0-1.5 1.5V18A1.5 1.5 0 0 0 6 19.5h10.5A1.5 1.5 0 0 0 18 18v-3M13 4.5h6.5V11M19 5l-8 8"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5 5"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "save": '<path d="M5 4h11l3 3v13H5Z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
}


@lru_cache(maxsize=256)
def _shape(name, side, color):
    if name in SHAPES:
        grid, body = 24, SHAPES[name]
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round" stroke="{color}" '
            f'stroke-width="0">{body}</svg>'
        )
    else:
        svg = (ASSETS / f"{name}.svg").read_text()
        grid = int(re.search(r'viewBox="0 0 (\d+)', svg)[1])
        svg = re.sub(r"#[0-9a-fA-F]{6}", color, svg)
    return re.sub(r'stroke-width="[\d.]+"', f'stroke-width="{STROKE * grid / side:.3f}"', svg)


@lru_cache(maxsize=256)
def line_pixmap(name, side=20, color=INK, ratio=2):
    """One icon in one color; side is in logical pixels."""
    pixmap = QPixmap(QSize(side, side) * ratio)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(_shape(name, side, color).encode())).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def line_icon(name, side=20, color=INK, checked=None):
    """Resting, dimmed and optional checked states; Qt never dims SVG icons."""
    icon = QIcon()
    for ratio in (1, 2, 3):
        icon.addPixmap(line_pixmap(name, side, color, ratio), QIcon.Normal, QIcon.Off)
        icon.addPixmap(line_pixmap(name, side, DIM, ratio), QIcon.Disabled, QIcon.Off)
        if checked:
            icon.addPixmap(line_pixmap(name, side, checked, ratio), QIcon.Normal, QIcon.On)
    return icon
