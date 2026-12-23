"""Shared layout primitives."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .icons import line_icon

LABEL_GAP = 6  # between a label and its input


def section(parent, title):
    group = QVBoxLayout()
    group.setContentsMargins(0, 0, 0, 0)
    group.setSpacing(10)
    heading = QLabel(title)
    heading.setObjectName("sectionTitle")
    group.addWidget(heading)
    parent.addLayout(group)
    return group


def divider(parent, spacing=24):
    parent.addSpacing(spacing)
    line = QFrame()
    line.setObjectName("sectionDivider")
    line.setFixedHeight(1)
    parent.addWidget(line)
    parent.addSpacing(spacing)


def labelled(group, label, content):
    """Place a label (text, widget or layout) above its input or input row."""
    block = QVBoxLayout()
    block.setSpacing(LABEL_GAP)
    for item in (QLabel(label) if isinstance(label, str) else label, content):
        if item.isWidgetType():
            block.addWidget(item)
        else:
            block.addLayout(item)
    group.addLayout(block)


def icon_button(icon, side, name, tip, width=38, quiet=False):
    """A square icon action; the name is spoken, the tip explains it."""
    button = QPushButton()
    if quiet:
        button.setObjectName("quiet")
        button.setFixedHeight(width)
    button.setIcon(line_icon(icon, side))
    button.setIconSize(QSize(side, side))
    button.setFixedWidth(width)
    button.setAccessibleName(name)
    button.setToolTip(tip)
    return button


def close_button(dismiss):
    button = icon_button("close", 18, "Close", "Close (Esc)", 34, quiet=True)
    button.clicked.connect(dismiss)
    return button


def modal_header(layout, title, dismiss, hint=None):
    """Title, optional supporting line and Close; returns the labels and button."""
    row = QHBoxLayout()
    row.setSpacing(16)
    texts = QVBoxLayout()
    texts.setSpacing(4)
    heading = QLabel(title)
    heading.setObjectName("panelTitle")
    texts.addWidget(heading)
    detail = QLabel(hint or "")
    detail.setObjectName("fontMeta")
    detail.setWordWrap(True)
    detail.setVisible(bool(hint))
    texts.addWidget(detail)
    row.addLayout(texts, 1)
    close = close_button(dismiss)
    row.addWidget(close, alignment=Qt.AlignTop)
    layout.addLayout(row)
    return heading, detail, close


class CategoryRail(QFrame):
    """Category buttons with one lit marker; the owner moves it between them."""

    def __init__(self, spacing=4):
        super().__init__()
        self.setObjectName("fontSidebar")
        self.setFixedWidth(164)
        rail = QVBoxLayout(self)
        rail.setContentsMargins(0, 0, 0, 0)
        rail.setSpacing(spacing)
        self.indicator = QFrame(self)
        self.indicator.setObjectName("railMarker")
        self.indicator.lower()
