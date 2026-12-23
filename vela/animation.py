"""Small paint-only transitions that leave button geometry and input unchanged."""

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QRect,
    QRectF,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QCheckBox,
    QComboBox,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QLineEdit,
    QStyle,
    QStyleOptionButton,
    QWidget,
)

from .motion import Motion
from .theme import FOCUS


class ButtonGlow(QObject):
    """A soft pulse for an available save action, with no layout changes."""

    def __init__(self, button, color=(65, 135, 235)):
        super().__init__(button)
        self.button = button
        self.color = color
        self.active = False
        self.effect = QGraphicsDropShadowEffect(button)
        self.effect.setOffset(0, 5)  # light falling below the button, not a halo
        self.effect.setBlurRadius(26)
        self.effect.setColor(QColor(*self.color, 110))
        self.effect.setEnabled(False)
        button.setGraphicsEffect(self.effect)
        self.motion = Motion(self)
        self.motion.setDuration(2400)
        self.motion.setLoopCount(-1)
        self.motion.setEasingCurve(QEasingCurve.InOutSine)
        self.motion.setKeyValueAt(0.0, 100.0)
        self.motion.setKeyValueAt(0.5, 175.0)
        self.motion.setKeyValueAt(1.0, 100.0)
        self.motion.valueChanged.connect(
            lambda value: self.effect.setColor(QColor(*self.color, round(value)))
        )
        button.installEventFilter(self)

    def set_active(self, active):
        self.active = bool(active)
        self.sync()

    def sync(self):
        enabled = self.active and self.button.isVisible() and self.button.isEnabled()
        self.effect.setEnabled(enabled)
        if enabled:
            if self.motion.state() != Motion.Running:
                self.motion.start()
        else:
            self.motion.stop()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Show, QEvent.Hide, QEvent.EnabledChange):
            self.sync()
        return False


class Lamp(QWidget):
    """Soft light around a pill, with the part of an effect ButtonGlow uses."""

    REACH = 23  # px of falloff; the toolbar leaves room for exactly this
    DROP = 4  # the light falls below the button

    def __init__(self, surface):
        super().__init__(surface)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.light = QColor(Qt.transparent)
        self.hide()

    def color(self):
        return self.light

    def setColor(self, color):
        self.light = QColor(color)
        self.update()

    def isEnabled(self):
        return not self.isHidden()

    def setEnabled(self, enabled):
        self.setVisible(enabled)

    def surround(self, pill):
        reach = self.REACH
        self.setGeometry(pill.adjusted(-reach, self.DROP - reach, reach, self.DROP + reach))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        color, below = QColor(self.light), 0.0
        # Nested pills add up to a smooth quadratic falloff.
        for step in range(self.REACH):
            level = self.light.alphaF() * ((step + 1) / self.REACH) ** 2
            color.setAlphaF((level - below) / (1 - below) if below < 1 else 0.0)
            below = level
            painter.setBrush(color)
            pill = QRectF(self.rect()).adjusted(step, step, -step, -step)
            painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)


class DockGlow(ButtonGlow):
    """The same pulse for a pill button inside a pane, which would clip its light.

    The light lies under the pane, on its parent `surface`, so it shows through
    the glass and past the pane's edge.
    """

    def __init__(self, button, pane):
        super().__init__(button, color=(74, 148, 255))
        self.surface = pane.parentWidget()
        button.setGraphicsEffect(None)  # the clipped effect is deleted here
        self.effect = Lamp(self.surface)
        self.effect.stackUnder(pane)
        self.motion.setKeyValueAt(0.0, 70.0)
        self.motion.setKeyValueAt(0.5, 225.0)
        self.motion.setKeyValueAt(1.0, 70.0)
        pane.installEventFilter(self)

    def sync(self):
        super().sync()
        self.follow()

    def follow(self):
        place = self.button.mapTo(self.surface, QPoint())
        self.effect.surround(QRect(place, self.button.size()))

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Move, QEvent.Resize):
            self.follow()
        return super().eventFilter(watched, event)


class FieldGlow(ButtonGlow):
    """One attention pulse per failed attempt, then a quiet persistent error."""

    def __init__(self, field):
        super().__init__(field, color=(230, 80, 85))
        self.sync_pending = False
        self.syncing = False
        self.pending_pulse = False
        self.original_style = field.styleSheet()
        self.placeholder_color = field.palette().color(QPalette.PlaceholderText)
        self.text_color = field.palette().color(QPalette.Text)
        self.intro = Motion(self)
        self.intro.setDuration(1100)
        self.intro.setStartValue(0.45)
        self.intro.setKeyValueAt(0.45, 0.75)
        self.intro.setEndValue(0.45)
        self.intro.setEasingCurve(QEasingCurve.InOutSine)
        self.intro.valueChanged.connect(self.reveal)
        self.intro.finished.connect(self.settle)

    def reveal(self, value):
        # Shared finite pulse for all invalid controls. Keep the text bright
        # even after the border/background settle to a quiet error state.
        selector = self.button.metaObject().className()
        if self.button.objectName():
            selector += "#" + self.button.objectName()

        def brighten(base):
            return QColor(
                *(
                    round(a + (b - a) * max(0.9, value))
                    for a, b in zip(base.getRgb(), QColor("#fff4f4").getRgb())
                )
            ).name(QColor.HexArgb)

        text_style = f" color: {brighten(self.text_color)};"
        if isinstance(self.button, QLineEdit):
            text_style += f" placeholder-text-color: {brighten(self.placeholder_color)};"
        border = f"rgba(230, 80, 85, {round(255 * value)})"
        style = (
            self.original_style
            + f" {selector} {{ border: 1px solid {border}; background: rgba(95, 30, 36, {round(180 * value)}); border-radius: 9px; {text_style} }}"
        )
        if isinstance(self.button, QCheckBox):
            style += (
                f" {selector}::indicator:unchecked {{ border: 1px solid {border}; "
                f"border-radius: 6px; background: rgba(230, 80, 85, {round(30 * value)}); }}"
            )
        if self.button.styleSheet() != style:
            self.button.setStyleSheet(style)
        self.effect.setColor(QColor(*self.color, round(150 * value)))

    def set_active(self, active):
        self.active = bool(active)
        self.pending_pulse = self.active
        self.sync()

    def settle(self):
        if self.active and self.button.isVisible() and self.button.isEnabled():
            self.reveal(0.45)
        self.effect.setEnabled(False)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Show, QEvent.Hide, QEvent.EnabledChange):
            # QWidget is still inside show/hide/style propagation here. Never
            # repolish it synchronously: xcb can get stuck in inheritStyle().
            if not self.sync_pending:
                self.sync_pending = True
                QTimer.singleShot(0, self.deferred_sync)
        return False

    def deferred_sync(self):
        self.sync_pending = False
        self.sync()

    def sync(self):
        if self.syncing:
            return
        self.syncing = True
        try:
            enabled = self.active and self.button.isVisible() and self.button.isEnabled()
            if enabled:
                if self.pending_pulse:
                    self.pending_pulse = False
                    self.intro.stop()
                    self.effect.setEnabled(True)
                    self.intro.start()
                elif self.intro.state() != Motion.Running:
                    self.settle()
            else:
                self.intro.stop()
                self.motion.stop()
                self.effect.setEnabled(False)
                if self.button.styleSheet() != self.original_style:
                    self.button.setStyleSheet(self.original_style)
        finally:
            self.syncing = False


# Hover shape per button object name: corner radius and inset.
SHAPES = {"dockTool": (19, 1), "toolRow": (9, 1), "fpsStep": (7, 1)}
LINKS = ("effectLink", "fontSource", "fold")  # text links show hover in their own color


class _Highlight(QWidget):
    def __init__(self, button):
        super().__init__(button)
        self.amount = 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setGeometry(button.rect())
        self.show()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, round(self.amount)))
        name = self.parentWidget().objectName()
        radius, inset = SHAPES.get(name, (getattr(self.parentWidget(), "hover_radius", 8), 1))
        if isinstance(self.parentWidget(), QCheckBox):
            button = self.parentWidget()
            option = QStyleOptionButton()
            button.initStyleOption(option)
            indicator = button.style().subElementRect(QStyle.SE_CheckBoxIndicator, option, button)
            painter.drawRoundedRect(indicator.adjusted(1, 1, -1, -1), 5, 5)
        else:
            painter.drawRoundedRect(
                self.rect().adjusted(inset, inset, -inset, -inset), radius, radius
            )


class FocusRing(QWidget):
    """The one focus border of buttons, lists and sliders, for keyboard users only.

    Stylesheets cannot tell a click from Tab, so they draw no :focus border on
    these controls. A ring is created for a Tab step and removed by the next
    focus change or by a click. Text and number fields keep their own border.
    """

    def __init__(self, control):
        frame = getattr(control, "focus_frame", control)
        super().__init__(frame)
        self.control, self.frame = control, frame
        self.active = True
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setGeometry(frame.rect())
        control.installEventFilter(self)
        if frame is not control:
            frame.installEventFilter(self)
        self.show()

    @classmethod
    def follow(cls, window, moved):
        """Mark where a Tab step ended; returns the step's own result."""
        control = window.focusWidget() if moved else None
        own_ring = hasattr(control, "keyboard")
        if isinstance(control, (QAbstractButton, QComboBox, QAbstractSlider)) and not own_ring:
            rings = window.findChildren(cls)
            if not any(ring.active and ring.control is control for ring in rings):
                cls(control)
        return moved

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Resize and watched is self.frame:
            self.setGeometry(self.frame.rect())
        elif kind == QEvent.MouseButtonPress or (
            kind == QEvent.FocusOut
            and event.reason() not in (Qt.ActiveWindowFocusReason, Qt.PopupFocusReason)
        ):
            self.active = False
            self.control.removeEventFilter(self)
            self.frame.removeEventFilter(self)
            self.hide()
            self.deleteLater()
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(FOCUS), 1.5))
        name = self.frame.objectName()
        radius, inset = SHAPES.get(name, (getattr(self.frame, "hover_radius", 8), 1))
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), radius, radius
        )


class ButtonMotion(QObject):
    def __init__(self, button):
        super().__init__(button)
        self.button = button
        self.link = button.objectName() in LINKS
        self.overlay = _Highlight(button)
        self.animation = Motion(self)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.valueChanged.connect(self.update_amount)
        button.installEventFilter(self)
        button.toggled.connect(lambda _: self.pulse_toggle())

    def pulse_toggle(self):
        if self.link:
            return
        self.animation.stop()
        self.animation.setStartValue(32.0)
        self.animation.setEndValue(20.0 if self.button.underMouse() else 0.0)
        self.animation.setDuration(340)
        self.animation.start()

    def update_amount(self, amount):
        self.overlay.amount = float(amount)
        self.overlay.update()

    def transition(self, pressed=False):
        pressed_amount = 28 if self.button.objectName() == "fpsStep" else 0
        target = (
            (pressed_amount if pressed else 20 if self.button.underMouse() else 0)
            if self.button.isEnabled()
            else 0
        )
        self.animation.stop()
        self.animation.setStartValue(self.overlay.amount)
        self.animation.setEndValue(float(target))
        self.animation.setDuration(110 if pressed else 200)
        self.animation.start()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Resize:
            self.overlay.setGeometry(self.button.rect())
        elif self.link:
            return False
        elif kind in (
            QEvent.Enter,
            QEvent.Leave,
            QEvent.EnabledChange,
            QEvent.MouseButtonRelease,
            QEvent.KeyRelease,
        ):
            self.transition()
        elif kind in (QEvent.MouseButtonPress, QEvent.KeyPress):
            self.transition(pressed=True)
        return False


class PageMotion(QObject):
    def __init__(self, parent, layouts):
        super().__init__(parent)
        self.layouts = layouts
        self.animation = Motion(self)
        self.animation.setDuration(200)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.valueChanged.connect(self.update_spacing)

    def start(self, *_):
        self.animation.stop()
        self.animation.setStartValue(10.0)
        self.animation.setEndValue(0.0)
        self.animation.start()

    def update_spacing(self, value):
        for layout in self.layouts:
            layout.setContentsMargins(0, round(value), 0, 0)


class _CardHighlight(QWidget):
    def __init__(self, card):
        super().__init__(card)
        self.amount = 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, round(80 * self.amount)), 1))
        painter.setBrush(QColor(255, 255, 255, round(10 * self.amount)))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)


class _TileRevealEffect(QGraphicsOpacityEffect):
    def __init__(self, parent):
        super().__init__(parent)
        self.offset = 0.0

    def draw(self, painter):
        painter.save()
        painter.translate(0, self.offset)
        super().draw(painter)
        painter.restore()

    def boundingRectFor(self, rect):
        return super().boundingRectFor(rect).adjusted(0, -16, 0, 16)


class CardMotion(QObject):
    """Paint-only hover plus a reusable, cancellable reveal for catalog tiles."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self.highlight = _CardHighlight(card)
        self.highlight.show()
        self.hover = Motion(self)
        self.hover.setEasingCurve(QEasingCurve.OutCubic)
        self.hover.valueChanged.connect(self.paint_hover)
        self.opacity = _TileRevealEffect(card)
        self.opacity.setOpacity(1.0)
        self.opacity.setEnabled(False)
        card.setGraphicsEffect(self.opacity)
        self.reveal = Motion(self)
        self.reveal.setDuration(420)
        self.reveal.setEasingCurve(QEasingCurve.OutCubic)
        self.reveal.valueChanged.connect(self.update_reveal)
        self.reveal.finished.connect(lambda: self.opacity.setEnabled(False))
        card.installEventFilter(self)

    def update_reveal(self, value):
        self.opacity.offset = -14.0 * (1.0 - value)
        self.opacity.setOpacity(value)
        self.card.update()

    def paint_hover(self, value):
        self.highlight.amount = float(value)
        self.highlight.update()

    def pulse(self):
        self.hover.stop()
        self.hover.setStartValue(0.85)
        self.hover.setEndValue(1.0 if self.card.underMouse() else 0.0)
        self.hover.setDuration(420)
        self.hover.start()

    def prepare(self):
        self.reveal.stop()
        self.opacity.setEnabled(True)
        self.opacity.offset = -14.0
        self.opacity.setOpacity(0.0)

    def appear(self):
        self.reveal.setStartValue(self.opacity.opacity())
        self.reveal.setEndValue(1.0)
        self.reveal.start()

    def settle(self):
        self.reveal.stop()
        self.opacity.offset = 0.0
        self.opacity.setOpacity(1.0)
        self.opacity.setEnabled(False)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize:
            self.highlight.setGeometry(self.card.rect())
            self.highlight.raise_()
        elif event.type() in (QEvent.Enter, QEvent.Leave):
            self.hover.stop()
            self.hover.setStartValue(self.highlight.amount)
            self.hover.setEndValue(1.0 if event.type() == QEvent.Enter else 0.0)
            self.hover.setDuration(180 if event.type() == QEvent.Enter else 280)
            self.hover.start()
        elif event.type() == QEvent.Hide:
            self.settle()
            self.hover.stop()
            self.paint_hover(0.0)
        return False
