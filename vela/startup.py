"""The lamp comes on: one staggered entrance of the main window's columns.

The room starts dark, the scene's light rises and the columns enter in it. A
temporary cover paints cached column images over the live interface, so no
control is moved, faded or restyled. Input reaches the real controls below; a
click or scroll also ends the entrance at once.
"""

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QWidget

from .controls import ScrollFade
from .motion import Motion

DURATION = 420  # each column, matching the font tile reveal
STAGGER = 70
OFFSET = 16  # upward travel, matching the modal entrance
# Keys are left out: typing meant for another program lands here when the new
# window takes focus, and used to cut the entrance off after its first frame.
INPUT = (QEvent.MouseButtonPress, QEvent.Wheel, QEvent.TouchBegin)


def snapshot(widget, rect):
    """Capture a widget on transparency, without Qt's light default background.

    grab() handles descendants with graphics effects; a manual render() into a
    pixmap misplaces them.
    """
    previous = widget.testAttribute(Qt.WA_NoSystemBackground)
    widget.setAttribute(Qt.WA_NoSystemBackground, True)
    try:
        return widget.grab(rect)
    finally:
        widget.setAttribute(Qt.WA_NoSystemBackground, previous)


class StartupReveal(QWidget):
    """Create before the window is shown, so its first frame is already covered."""

    def __init__(self, window, columns):
        super().__init__(window)
        self.columns = columns  # (widget, function returning its part to show)
        self.images = []
        self.curve = QEasingCurve(QEasingCurve.OutCubic)
        self.elapsed = 0.0
        self.done = False
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        total = DURATION + STAGGER * (len(columns) - 1)
        self.motion = Motion(self)
        self.motion.setDuration(total)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(float(total))
        self.motion.valueChanged.connect(self.advance)
        self.motion.finished.connect(self.finish)
        # Capture after layout has settled, never inside a paint or resize event.
        self.capture_timer = QTimer(self)
        self.capture_timer.setSingleShot(True)
        self.capture_timer.timeout.connect(self.capture)
        self.setGeometry(window.rect())
        self.raise_()
        self.show()
        window.installEventFilter(self)
        QApplication.instance().installEventFilter(self)

    def settle_fades(self):
        # Keep the list-edge fades equal in the cached and the live interface.
        for fade in self.parentWidget().findChildren(ScrollFade):
            fade.settle()

    def capture(self):
        if self.done:
            return
        window = self.parentWidget()
        self.images = []
        self.settle_fades()
        for widget, part in self.columns:
            rect = part()
            self.images.append((widget.mapTo(window, rect.topLeft()), snapshot(widget, rect)))
        if self.motion.state() != Motion.Running:
            self.motion.start()
        self.update()

    def advance(self, value):
        self.elapsed = float(value)
        self.update()

    def finish(self):
        if self.done:
            return
        self.done = True
        QApplication.instance().removeEventFilter(self)
        self.parentWidget().removeEventFilter(self)
        self.capture_timer.stop()
        self.motion.stop()
        self.images = []
        self.settle_fades()
        self.hide()
        self.deleteLater()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in INPUT:
            self.finish()
        elif watched is self.parentWidget():
            if kind == QEvent.Resize:
                self.setGeometry(watched.rect())
                self.capture_timer.start(0)
            elif kind in (QEvent.Hide, QEvent.Close):
                self.finish()
        return False

    def paintEvent(self, event):
        # Start only once the cover is on screen: a slow first show would
        # otherwise consume the entrance before anything is visible.
        if not self.images and not self.capture_timer.isActive():
            self.capture_timer.start(0)
        painter = QPainter(self)
        lamp = min(1.0, self.elapsed / self.motion.duration())
        self.parentWidget().light.paint(painter, self.curve.valueForProgress(lamp))
        for index, (origin, image) in enumerate(self.images):
            local = (self.elapsed - index * STAGGER) / DURATION
            amount = self.curve.valueForProgress(min(1.0, max(0.0, local)))
            painter.setOpacity(amount)
            painter.drawPixmap(QPointF(origin) + QPointF(0, OFFSET * (1 - amount)), image)
