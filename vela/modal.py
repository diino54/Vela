"""Inset frosted modal shell shared by every dialog, with the room behind it.

Capture only the owner's Qt surface, hide its native GL child while open,
and animate a cached panel image rather than scaling live input widgets.
Opening moves the focus: the sharp room softens into light behind the pane.
"""

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QLabel, QWidget
from shiboken6 import isValid

from .animation import FocusRing
from .light import soften
from .motion import Motion
from .panels import FrostedPanel
from .startup import snapshot
from .theme import MODAL_STYLE


class Room:
    """The owner's frozen image, sharp and softened, behind one modal pane."""

    def __init__(self, owner, pane):
        self.sharp = owner.grab()
        image = self.sharp.toImage().convertToFormat(QImage.Format_RGB32)
        image.setDevicePixelRatio(1)
        soft = soften(image, 48)
        painter = QPainter(soft)
        painter.scale(self.sharp.devicePixelRatio(), self.sharp.devicePixelRatio())
        painter.fillRect(owner.rect(), QColor(5, 7, 11, 78))
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        # A soft shadow under the pane, painted once.
        painter.setBrush(QColor(0, 0, 0, 7))
        for spread in range(2, 46, 3):
            shadow = QRectF(pane).adjusted(-spread, -spread + 16, spread, spread + 16)
            painter.drawRoundedRect(shadow, 16 + spread, 16 + spread)
        painter.end()
        self.soft = QPixmap.fromImage(soft)

    def paint(self, painter, rect, progress=1.0):
        opacity = painter.opacity()
        if progress < 1:
            painter.drawPixmap(rect, self.sharp)
        painter.setOpacity(opacity * progress)
        painter.drawPixmap(rect, self.soft)
        painter.setOpacity(opacity)


class FocusReturn:
    """Where the keyboard was when a modal opened, and whether Tab had marked it."""

    def __init__(self, owner):
        self.owner = owner
        self.widget = owner.focusWidget()
        self.marked = any(
            ring.active and ring.control is self.widget for ring in owner.findChildren(FocusRing)
        )

    def restore(self):
        widget = self.widget
        if widget is None or not isValid(widget) or not widget.isEnabled():
            return
        if widget.isVisibleTo(self.owner):
            widget.setFocus(Qt.OtherFocusReason)
            if self.marked:
                FocusRing(widget)


class FrostedModal(QFrame):
    limits = None  # (width, height) for compact dialogs; None is a wide inset

    def __init__(self, owner):
        super().__init__(owner)
        self.setObjectName("fontCatalog")
        self.setStyleSheet(MODAL_STYLE)
        self.setFocusPolicy(Qt.StrongFocus)
        self.panel = FrostedPanel(self, radius=18)
        self.panel.floating = True
        self.panel.setObjectName("fontBrowser")
        self.progress = 0.0
        self.closing = False
        self.backdrop = None
        self.focus_return = None
        self.proxy = QLabel(self)
        self.proxy.setScaledContents(True)
        self.proxy.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.opacity = QGraphicsOpacityEffect(self.proxy)
        self.proxy.setGraphicsEffect(self.opacity)
        self.motion = Motion(self)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.animate)
        self.motion.finished.connect(self.finished)
        self.escape = QShortcut(QKeySequence("Escape"), self)
        self.escape.setContext(Qt.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self.dismiss)
        owner.installEventFilter(self)
        self.hide()

    def fit_panel(self):
        self.setGeometry(self.parentWidget().rect())
        if self.limits:
            width = min(self.limits[0], max(0, self.width() - 48))
            height = min(self.limits[1], max(0, self.height() - 48))
        else:
            width = self.width() - 2 * max(18, int(self.width() * 0.045))
            height = self.height() - 2 * max(18, int(self.height() * 0.045))
        self.panel.setGeometry(
            (self.width() - width) // 2, (self.height() - height) // 2, width, height
        )
        self.target_rect = self.panel.geometry()

    def animate(self, value):
        self.progress = float(value)
        inset = round(12 * (1 - value))
        dy = round(16 * (1 - value))
        self.proxy.setGeometry(self.target_rect.adjusted(inset, inset + dy, -inset, -inset + dy))
        self.opacity.setOpacity(value)
        self.update()

    def transition(self, target):
        self.motion.stop()
        self.motion.setDuration(400 if target else 260)
        self.motion.setStartValue(self.progress)
        self.motion.setEndValue(target)
        self.motion.start()

    def finished(self):
        if self.closing:
            self.hide()
        else:
            self.proxy.hide()
            self.panel.show()
            self.panel.setFocus()

    def open(self):
        owner = self.parentWidget()
        if not self.isVisible():
            self.fit_panel()
            self.backdrop = Room(owner, self.target_rect)
            self.focus_return = FocusReturn(owner)
            self.disabled_background = [
                widget
                for widget in owner.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                if widget is not self and widget.isEnabled()
            ]
            for widget in self.disabled_background:
                widget.setEnabled(False)
            self.restore_preview = owner.preview.isVisible()
            if self.restore_preview:
                owner.preview.hide()
        self.closing = False
        self.motion.stop()
        self.panel.show()
        self.fit_panel()
        self.panel.ensurePolished()
        self.panel.layout().activate()
        self.proxy.setPixmap(snapshot(self.panel, self.panel.rect()))
        self.panel.hide()
        self.proxy.show()
        self.proxy.raise_()
        self.show()
        self.raise_()
        self.setFocus()
        self.transition(1.0)

    def dismiss(self):
        if self.closing or not self.isVisible():
            return
        self.closing = True
        if self.panel.isVisible():
            self.proxy.setPixmap(snapshot(self.panel, self.panel.rect()))
        self.panel.hide()
        self.proxy.show()
        self.proxy.raise_()
        self.transition(0.0)

    def hideEvent(self, event):
        self.motion.stop()
        self.proxy.hide()
        owner = self.parentWidget()
        preview = getattr(owner, "preview", None)
        if getattr(self, "restore_preview", False) and preview is not None and not preview.closed:
            preview.show()
        self.restore_preview = False
        for widget in getattr(self, "disabled_background", []):
            widget.setEnabled(True)
        self.disabled_background = []
        self.backdrop = None
        if self.focus_return is not None and preview is not None and not preview.closed:
            self.focus_return.restore()
        self.focus_return = None
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        if watched is self.parentWidget() and event.type() == QEvent.Resize:
            self.fit_panel()
            if self.motion.state() == Motion.Running:
                self.animate(self.progress)
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event):
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.dismiss()
        else:
            super().mousePressEvent(event)

    def paint_room(self, painter):
        if self.backdrop is not None:
            self.backdrop.paint(painter, self.rect())

    def paintEvent(self, event):
        if self.backdrop is not None:
            self.backdrop.paint(QPainter(self), self.rect(), self.progress)
