"""Rearrange the side panels between three fixed anchors.

The anchors are the panels' original places: the left column and the upper and
lower right column. Panels swap places, so an anchor is never empty, and a
locked panel never moves. The center preview is not a panel here: its native
window must stay in place.

Order and locks are window preferences, saved at once. They are unrelated to
MangoHud configuration and never mark appearance as changed.
"""

from itertools import pairwise

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QPushButton,
    QWidget,
)

from .icons import QUIET, line_icon
from .motion import Motion
from .startup import snapshot
from .theme import ACCENT, FOCUS, SHADE

LEFT, RIGHT_TOP, RIGHT_BOTTOM = range(3)
PANEL_WIDTH = 268
MAX_HEIGHT = 16777215  # QWIDGETSIZE_MAX, not exported by PySide6
ORDER_KEY = "panels/order"
# Anchor reached from each place with an arrow key on an unlocked padlock.
ARROWS = {
    Qt.Key_Left: {RIGHT_TOP: LEFT, RIGHT_BOTTOM: LEFT},
    Qt.Key_Right: {LEFT: RIGHT_TOP},
    Qt.Key_Up: {RIGHT_BOTTOM: RIGHT_TOP},
    Qt.Key_Down: {RIGHT_TOP: RIGHT_BOTTOM},
}


class LockButton(QPushButton):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setObjectName("panelLock")
        self.setCheckable(True)  # checked = unlocked
        self.setIconSize(QSize(16, 16))
        self.setFixedSize(28, 28)

    def keyPressEvent(self, event):
        if event.key() in ARROWS and self.isChecked():
            self.panel.arrangement.move_by_key(self.panel, event.key())
            event.accept()
            return
        super().keyPressEvent(event)


class DragHandle(QWidget):
    """Transparent title strip, present only while its panel is unlocked."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.pressed = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed = event.position().toPoint()

    def mouseMoveEvent(self, event):
        arrangement = self.panel.arrangement
        point = event.position().toPoint()
        if self.pressed is None:
            return
        if arrangement.dragged is None:
            if (point - self.pressed).manhattanLength() < QApplication.startDragDistance():
                return
            arrangement.begin(self.panel, self.mapTo(self.panel, self.pressed))
        arrangement.move(event.globalPosition().toPoint())

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        self.pressed = None
        if self.panel.arrangement.dragged is not None:
            self.panel.arrangement.drop(event.globalPosition().toPoint())


class AnchorHint(QWidget):
    """Painted anchor state inside a panel; it never receives input.

    A child of the panel rather than of the window: above the native preview's
    siblings a translucent window-level overlay would not blend.
    """

    def __init__(self, panel):
        super().__init__(panel)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.state = ""
        self.amount = 1.0
        self.motion = Motion(self)
        self.motion.setDuration(320)
        self.motion.setStartValue(1.0)
        self.motion.setEndValue(0.0)
        self.motion.valueChanged.connect(self.fade)
        self.motion.finished.connect(self.hide)
        self.hide()

    def show_state(self, state):
        self.motion.stop()
        self.state, self.amount = state, 1.0
        self.setVisible(bool(state))
        self.raise_()
        self.update()

    def settle(self):
        """Confirm a finished move with a highlight that fades away."""
        self.show_state("target")
        self.motion.start()

    def fade(self, value):
        self.amount = float(value)
        self.update()

    def paintEvent(self, event):
        # veil, veil alpha, border, border alpha
        veil, depth, border, strength = {
            "source": (SHADE, 170, FOCUS, 110),
            "available": (ACCENT, 26, FOCUS, 130),
            "target": (ACCENT, 86, FOCUS, 255),
            "locked": (SHADE, 120, "#ffffff", 40),
        }[self.state]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setOpacity(self.amount)
        fill, line = QColor(veil), QColor(border)
        fill.setAlpha(depth)
        line.setAlpha(strength)
        painter.setBrush(fill)
        painter.setPen(QPen(line, 1.5))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 15, 15)


class DragImage(QWidget):
    """Cached panel image under the pointer.

    A separate input-transparent surface, because the native preview covers
    ordinary child widgets while the pointer crosses the center.
    """

    def __init__(self, window, image):
        super().__init__(window, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.image = image
        self.resize(image.deviceIndependentSize().toSize())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setOpacity(0.85)
        painter.drawPixmap(0, 0, self.image)


class MovablePanel(QWidget):
    """One frosted panel with its padlock, title handle and anchor hint."""

    def __init__(self, key, title, content, *, natural_height=None, grows=False, action=None):
        super().__init__()
        self.key, self.title = key, title
        self.natural_height = natural_height  # exact height within the right column
        self.base_height = natural_height
        self.grows = grows
        self.arrangement = None
        self.setFixedWidth(PANEL_WIDTH)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content)
        self.handle = DragHandle(self)
        self.handle.setToolTip(f"Drag to move {title}")
        self.hint = AnchorHint(self)
        self.lock = LockButton(self)
        self.lock.toggled.connect(self.show_lock)
        self.show_lock(False)
        self.action = action  # an optional header button beside the padlock
        if action is not None:
            action.setParent(self)
            action.raise_()

    @property
    def unlocked(self):
        return self.lock.isChecked()

    def show_lock(self, unlocked):
        name, color = ("lock-open", FOCUS) if unlocked else ("lock", QUIET)
        self.lock.setIcon(line_icon(name, 16, color))
        self.lock.setAccessibleName(f"{'Lock' if unlocked else 'Unlock'} {self.title} panel")
        self.lock.setToolTip(
            "Unlocked. Drag the title onto another unlocked panel to swap them, "
            "or use the arrow keys here. Click to lock."
            if unlocked
            else "Locked in place. Click to unlock and move this panel."
        )
        self.handle.setCursor(Qt.OpenHandCursor)
        self.handle.setVisible(unlocked)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.lock.move(self.width() - 13 - self.lock.width(), 17)
        if self.action is not None:
            self.action.move(self.lock.x() - 2 - self.action.width(), 17)
        self.handle.setGeometry(0, 0, self.lock.x(), 50)
        self.hint.setGeometry(self.rect())


class PanelArrangement(QObject):
    """Own panel order, locks and the drag; widgets keep all their state."""

    def __init__(self, window, preferences, panels, left, right, blocked):
        super().__init__(window)
        self.window = window
        self.preferences = preferences
        self.panels = {panel.key: panel for panel in panels}
        self.order = list(self.panels)  # panel keys by anchor
        self.left, self.right = left, right
        self.blocked = blocked  # called with a locked panel after a refused swap
        self.dragged = None
        self.image = None
        self.grip = QPoint()
        for panel in panels:
            panel.arrangement = self
            panel.lock.toggled.connect(
                lambda unlocked, key=panel.key: self.save_lock(key, unlocked)
            )
        self.place()

    def restore(self):
        """Apply saved preferences; anything malformed keeps the default order."""
        saved = str(self.preferences.value(ORDER_KEY, "")).split()
        if sorted(saved) == sorted(self.panels):
            self.order = saved
        for key, panel in self.panels.items():
            panel.lock.setChecked(
                self.preferences.value(f"panels/unlocked/{key}", False, type=bool)
            )
            panel.show_lock(panel.unlocked)
        self.place()

    def save_lock(self, key, unlocked):
        self.cancel()
        self.preferences.setValue(f"panels/unlocked/{key}", unlocked)
        self.preferences.sync()

    def place(self):
        """Put panels at their anchors, sized for that place."""
        focus = self.window.focusWidget()
        ordered = [self.panels[key] for key in self.order]
        for layout in (self.left, self.right):
            for panel in ordered:
                layout.removeWidget(panel)
        self.left.addWidget(ordered[LEFT])
        growing = any(panel.grows for panel in ordered[RIGHT_TOP:])
        for anchor, panel in enumerate(ordered):
            panel.setMinimumHeight(0)
            panel.setMaximumHeight(MAX_HEIGHT)
            if anchor == LEFT:
                continue
            if panel.natural_height:
                panel.setFixedHeight(panel.natural_height)
            else:
                panel.setMinimumHeight(240)
            # One panel takes the spare height: the scrolling one if present.
            stretch = panel.grows or (not growing and not panel.natural_height)
            self.right.addWidget(panel, int(stretch))
        for panel in ordered:
            panel.show()
        self.order_focus()
        # Reparenting drops keyboard focus.
        if focus is not None and any(panel.isAncestorOf(focus) for panel in ordered):
            focus.setFocus()

    def order_focus(self):
        """Tab follows the window from left to right, wherever the panels are."""

        def column(widget):
            for anchor, key in enumerate(self.order):
                if self.panels[key].isAncestorOf(widget):
                    return 0 if anchor == LEFT else 1 + anchor
            return 1  # the preview and its dock

        chain, widget = [], self.window.nextInFocusChain()
        while widget is not self.window:
            # Closed page tabs take only clicks now, but Tab once they are open.
            if widget.focusPolicy() != Qt.NoFocus:
                chain.append(widget)
            widget = widget.nextInFocusChain()
        chain.sort(key=column)
        # Qt takes two controls with only the window between them for neighbors, so
        # gather all of them behind the first one before putting them in order.
        for widget in chain[1:] * 2:
            QWidget.setTabOrder(chain[0], widget)
        for first, second in pairwise(chain):
            QWidget.setTabOrder(first, second)

    def set_extra_height(self, key, extra):
        """Let a panel of exact height grow for a line that is only there at times."""
        panel = self.panels[key]
        height = panel.base_height + extra
        if height == panel.natural_height:
            return
        panel.natural_height = height
        if self.order.index(key) != LEFT:
            panel.setFixedHeight(height)

    def swap(self, first, second):
        if first is second or not (first.unlocked and second.unlocked):
            return False
        a, b = self.order.index(first.key), self.order.index(second.key)
        self.order[a], self.order[b] = self.order[b], self.order[a]
        self.place()
        self.preferences.setValue(ORDER_KEY, " ".join(self.order))
        self.preferences.sync()
        first.hint.settle()
        second.hint.settle()
        return True

    def request(self, panel, target):
        if target is None or target is panel:
            return
        if not self.swap(panel, target):
            self.blocked(target)

    def move_by_key(self, panel, key):
        anchor = ARROWS[key].get(self.order.index(panel.key))
        if anchor is not None and self.dragged is None:
            self.request(panel, self.panels[self.order[anchor]])

    # Dragging: only cached images and hints change until the drop.
    def begin(self, panel, grip):
        self.dragged, self.grip = panel, grip
        self.image = DragImage(self.window, snapshot(panel, panel.rect()))
        panel.handle.setCursor(Qt.ClosedHandCursor)
        QApplication.instance().installEventFilter(self)

    def target_at(self, position):
        for panel in self.panels.values():
            area = panel.visibleRegion().boundingRect()
            if area.contains(panel.mapFromGlobal(position)):
                return panel
        return None

    def move(self, position):
        if self.dragged is None:
            return
        self.image.move(position - self.grip)
        self.image.show()
        target = self.target_at(position)
        for panel in self.panels.values():
            if panel is self.dragged:
                state = "source"
            elif not panel.unlocked:
                state = "locked"
            else:
                state = "target" if panel is target else "available"
            if panel.hint.state != state or panel.hint.isHidden():
                panel.hint.show_state(state)

    def drop(self, position):
        panel, target = self.dragged, self.target_at(position)
        self.cancel()
        # The handle is still delivering its release; reparent it afterwards.
        QTimer.singleShot(0, self, lambda: self.request(panel, target))

    def cancel(self):
        """End the drag without moving anything; safe to call at any time."""
        if self.dragged is None:
            return
        QApplication.instance().removeEventFilter(self)
        self.dragged.handle.pressed = None
        self.dragged.handle.setCursor(Qt.OpenHandCursor)
        self.dragged = None
        self.image.hide()
        self.image.deleteLater()
        self.image = None
        for panel in self.panels.values():
            panel.hint.show_state("")

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in (QEvent.KeyPress, QEvent.ShortcutOverride) and event.key() == Qt.Key_Escape:
            self.cancel()
            return True
        if watched is self.window and kind in (
            QEvent.Hide,
            QEvent.Close,
            QEvent.Resize,
            QEvent.WindowDeactivate,
        ):
            self.cancel()
        return False
