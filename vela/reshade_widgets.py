"""Painted building blocks of the ReShade modal: progress, option tiles, summary.

State stays with the dialog. Tiles paint their own feedback instead of swapping
stylesheets, so showing or hiding a page never repolishes them.
"""

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from .controls import set_state
from .motion import Motion
from .notifications import ElidedLabel
from .theme import ACCENT, TOKENS


def over(alpha, color="#ffffff"):
    color = QColor(color)
    color.setAlpha(round(alpha))
    return color


def form_card(title=None):
    """One group on the modal surface; returns the card and its layout."""
    card = QFrame()
    card.setObjectName("fontCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    if title:
        layout.addWidget(section_label(title))
    return card, layout


def section_label(text):
    label = QLabel(text)
    label.setObjectName("sectionTitle")
    return label


def meta_label(text=""):
    label = QLabel(text)
    label.setObjectName("fontMeta")
    label.setWordWrap(True)
    return label


class StepBar(QWidget):
    """Installer progress: one line and caption per step."""

    def __init__(self, steps):
        super().__init__()
        self.steps = steps
        self.position = 0.0
        self.setFixedHeight(30)
        self.motion = Motion(self)
        self.motion.setDuration(340)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.move_to)

    def move_to(self, value):
        self.position = float(value)
        self.update()

    def set_step(self, step, animate=True):
        self.setAccessibleName(f"Step {step + 1} of {len(self.steps)}: {self.steps[step]}")
        self.motion.stop()
        if animate and self.isVisible():
            self.motion.setStartValue(self.position)
            self.motion.setEndValue(float(step))
            self.motion.start()
        else:
            self.move_to(step)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        gap = 8
        width = (self.width() - gap * (len(self.steps) - 1)) / len(self.steps)
        font = self.font()
        font.setPixelSize(12)
        painter.setFont(font)
        for index, name in enumerate(self.steps):
            x = index * (width + gap)
            reached = max(0.0, min(1.0, self.position - index + 1))
            current = max(0.0, 1.0 - abs(self.position - index))
            painter.setPen(Qt.NoPen)
            painter.setBrush(over(40))
            painter.drawRoundedRect(QRectF(x, 0, width, 3), 1.5, 1.5)
            if reached:
                painter.setBrush(QColor(TOKENS["ACCENT_EDGE"]))
                painter.drawRoundedRect(QRectF(x, 0, max(3, width * reached), 3), 1.5, 1.5)
            painter.setPen(QColor(TOKENS["TEXT" if current > 0.5 else "QUIET"]))
            painter.drawText(QRectF(x, 9, width, 20), Qt.AlignLeft | Qt.AlignVCenter, name)


class OptionTile(QWidget):
    """A checkbox with its explanation; the whole tile toggles it."""

    def __init__(self, text, description):
        super().__init__()
        self.checkbox = QCheckBox(text)
        self.checkbox.setAccessibleDescription(description)
        self.checkbox.focus_frame = self  # the ring belongs around the whole tile
        self.hover_radius = 12
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(5)
        layout.addWidget(self.checkbox)
        self.description = meta_label(description)
        self.description.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addWidget(self.description)
        layout.addStretch()
        self.selected = 0.0
        self.hover = 0.0
        self.pressed = False
        self.locked = False
        self.selection_motion = self.motion("selected", 220)
        self.hover_motion = self.motion("hover", 180)
        self.checkbox.toggled.connect(
            lambda checked: self.animate(self.selection_motion, "selected", checked)
        )
        self.checkbox.installEventFilter(self)

    def set_locked(self, locked):
        """Keep a required choice visibly selected while it cannot be changed."""
        if locked != self.locked:
            self.locked = locked
            set_state(self.checkbox, "locked", locked)
            self.checkbox.setEnabled(not locked)
            self.update()

    def motion(self, name, duration):
        motion = Motion(self)
        motion.setDuration(duration)
        motion.setEasingCurve(QEasingCurve.OutCubic)
        motion.valueChanged.connect(lambda value: self.set_amount(name, value))
        return motion

    def set_amount(self, name, value):
        setattr(self, name, float(value))
        self.update()

    def animate(self, motion, name, active):
        motion.stop()
        if not self.isVisible():
            self.set_amount(name, float(active))
            return
        motion.setStartValue(getattr(self, name))
        motion.setEndValue(float(active))
        motion.start()

    def enterEvent(self, event):
        self.animate(self.hover_motion, "hover", True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.animate(self.hover_motion, "hover", False)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self.hover_motion.stop()
        self.selection_motion.stop()
        self.hover = 0.0
        self.selected = float(self.checkbox.isChecked())
        self.pressed = False
        super().hideEvent(event)

    def mousePressEvent(self, event):
        self.pressed = event.button() == Qt.LeftButton

    def mouseReleaseEvent(self, event):
        if self.pressed and self.rect().contains(event.position().toPoint()):
            self.checkbox.click()
        self.pressed = False

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut, QEvent.EnabledChange):
            self.update()
        return False

    def paintEvent(self, event):
        enabled = self.checkbox.isEnabled()
        selected = self.selected if enabled or self.locked else 0.0
        hover = self.hover if enabled else 0.0
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        shape = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(over(26 + 54 * hover), 1))
        painter.setBrush(over(14 + 12 * hover))
        painter.drawRoundedRect(shape, 12, 12)
        if selected:
            painter.setPen(QPen(over(230 * selected, TOKENS["ACCENT_EDGE"]), 1))
            painter.setBrush(over(74 * selected, ACCENT))
            painter.drawRoundedRect(shape, 12, 12)


class SummaryList(QFrame):
    """Compact label/value rows for reviewing choices before an operation."""

    def __init__(self, rows):
        super().__init__()
        self.setObjectName("fontCard")
        grid = QGridLayout(self)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(9)
        grid.setColumnMinimumWidth(0, 116)
        grid.setColumnStretch(1, 1)
        for index, (name, value, path) in enumerate(rows):
            label = QLabel(name)
            label.setObjectName("fontMeta")
            grid.addWidget(label, index, 0, Qt.AlignTop)
            if path:
                # Paths have no wrap points; elide and keep the full tooltip.
                text = ElidedLabel(value)
                text.setToolTip(value)
            else:
                text = QLabel(value)
                text.setTextFormat(Qt.PlainText)
                text.setWordWrap(True)
                text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            text.setObjectName("summaryValue")
            text.setAccessibleName(f"{name}: {value}")
            grid.addWidget(text, index, 1)


class StepNumber(QWidget):
    """Small numbered marker for the finishing instructions."""

    def __init__(self, number):
        super().__init__()
        self.number = number
        self.setFixedSize(24, 24)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(over(150, TOKENS["ACCENT_EDGE"]), 1))
        painter.setBrush(over(90, ACCENT))
        painter.drawEllipse(QPointF(12, 12), 11, 11)
        font = self.font()
        font.setPixelSize(12)
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(self.rect(), Qt.AlignCenter, str(self.number))
