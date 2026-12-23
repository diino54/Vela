"""In-app messages and save choices, independent of the preview layout."""

from pathlib import Path

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QObject,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .animation import FocusRing
from .motion import Motion, PropertyMotion
from .panels import room_light
from .theme import RIM, style

NOTICE_STYLE = style("""
    QFrame#notification { background: transparent; border: none; }
    QFrame#notification QLabel { background: transparent; border: none; }
    QLabel#noticeTitle { color: @TEXT@; font-size: 13px; font-weight: 600; }
    QLabel#noticeDetail { color: @QUIET@; font-size: 12px; }
    QPushButton#destination { background: @RAISED@; border: 1px solid @EDGE@;
        border-radius: 10px; text-align: left; padding: 0; min-height: 64px; }
    QPushButton#destination:hover { background: rgba(255, 255, 255, 34); border-color: @EDGE_HOVER@; }
    QPushButton#destination[recommended="true"] { background: rgba(40, 113, 220, 82);
        border-color: rgba(91, 151, 238, 170); }
    QPushButton#destination[recommended="true"]:hover { background: rgba(40, 113, 220, 118);
        border-color: @ACCENT_EDGE@; }
    QPushButton#noticeCancel { background: transparent; border: none; border-radius: 8px; color: @QUIET@;
        min-height: 30px; padding: 0 12px; }
    QPushButton#noticeCancel:hover { background: @RAISED@; color: @TEXT@; }
""")


class ElidedLabel(QLabel):
    """Keep long application and file names within the card's width."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.full_text = text
        self.setTextFormat(Qt.PlainText)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setToolTip(text)
        self.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.ElideMiddle, self.width()))


class WindowFade(QObject):
    """Fade the native surface, including its painted background."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.amount = 1.0

    def opacity(self):
        return self.amount

    def setOpacity(self, amount):
        self.amount = float(amount)
        if QApplication.platformName() != "offscreen":
            self.window.setWindowOpacity(self.amount)

    value = Property(float, opacity, setOpacity)


class Notification(QFrame):
    """An opaque card with the room's lit edge and a soft shadow below it."""

    RADIUS = 14
    SHADOW = (18, 10, 18, 24)  # transparent margin the shadow falls into
    choice_closed = Signal()
    presenting = Signal(object)
    dismissed = Signal()
    opacity_changed = Signal(float)

    def __init__(self):
        super().__init__()
        self.setObjectName("notification")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.PointingHandCursor)
        self.highlight = 0.0
        self.exiting = False
        self.bottom_inset = 20
        self.hover_motion = Motion(self)
        self.hover_motion.setDuration(120)
        self.hover_motion.valueChanged.connect(self.set_highlight)
        self.setStyleSheet(NOTICE_STYLE)
        self.layout_box = QVBoxLayout(self)
        # The native surface must be allowed to shrink after a choice card.
        self.layout_box.setSizeConstraint(QLayout.SetNoConstraint)
        self.layout_box.setContentsMargins(38, 28, 38, 42)
        self.layout_box.setSpacing(8)
        self.title = QLabel()
        self.title.setObjectName("noticeTitle")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.detail = QLabel()
        self.detail.setObjectName("noticeDetail")
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setWordWrap(True)
        self.detail.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.layout_box.addWidget(self.title)
        self.layout_box.addWidget(self.detail)
        self.actions = None
        self.fade = WindowFade(self)
        self.motion = PropertyMotion(self.fade, b"value", self)
        self.motion.setDuration(420)
        self.motion.setEasingCurve(QEasingCurve.InOutCubic)
        self.motion.valueChanged.connect(self.reposition)
        self.motion.valueChanged.connect(lambda value: self.opacity_changed.emit(float(value)))
        self.motion.finished.connect(self.finish_transition)
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.timeout.connect(self.dismiss)
        self.generation = 0
        self.waiting = None  # duration of a card held back until Vela is in front
        QApplication.instance().applicationStateChanged.connect(self.application_state_changed)
        self.hide()

    def attach_to(self, parent):
        # A transient native tool surface can stack over a foreign GL child.
        # It has no title bar or taskbar entry and follows the owning app.
        self.setParent(parent, Qt.Tool | Qt.FramelessWindowHint)
        parent.installEventFilter(self)
        parent.window().installEventFilter(self)

    def application_state_changed(self, state):
        if state == Qt.ApplicationActive:
            self.resume()
        else:
            self.suspend()

    def suspend(self):
        """Leave the screen with the window, but keep a question that is still open."""
        if self.actions is None or self.exiting:
            if self.waiting is None:
                self.hide_immediately()
            return
        self.hold(0)

    def hold(self, duration):
        self.waiting = duration
        self.exiting = False
        self.generation += 1
        self.motion.stop()
        self.hover_motion.stop()
        self.expiry.stop()
        self.hide()
        self.fade.setOpacity(0.0)
        self.dismissed.emit()

    def resume(self):
        if self.waiting is not None:
            self.present(self.waiting)

    def hide_immediately(self, force=False):
        if not force and self.isHidden() and self.actions is None:
            return
        self.waiting = None
        self.generation += 1
        self.motion.stop()
        self.hover_motion.stop()
        self.expiry.stop()
        self.hide()
        self.clear_actions()
        self.exiting = False
        self.fade.setOpacity(0.0)
        self.dismissed.emit()

    def check_owner_focus(self):
        owner = self.parentWidget().window() if self.parentWidget() else None
        active = QApplication.activeWindow()
        while active is not None:
            if active in (self, owner):
                return
            active = active.parentWidget()
        self.suspend()

    def set_highlight(self, value):
        self.highlight = float(value)
        self.update()

    def animate_highlight(self, target):
        self.hover_motion.stop()
        self.hover_motion.setStartValue(self.highlight)
        self.hover_motion.setEndValue(target)
        self.hover_motion.start()

    def enterEvent(self, event):
        if not self.exiting:
            self.animate_highlight(0.15)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self.exiting:
            self.animate_highlight(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.hover_motion.stop()
            self.set_highlight(1.0)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.dismiss(quick=True)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def focusNextPrevChild(self, forward):
        return FocusRing.follow(self, super().focusNextPrevChild(forward))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.dismiss(quick=True)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        # Paint an opaque card explicitly; translucent native windows must not
        # depend on a stylesheet or an offscreen graphics effect for their fill.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.transparent)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        left, top, right, bottom = self.SHADOW
        card = QRectF(self.rect()).adjusted(left + 0.5, top + 0.5, -right - 0.5, -bottom - 0.5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 10))
        for spread in range(1, 15, 1):
            shadow = card.adjusted(-spread, -spread + 8, spread, spread + 8)
            painter.drawRoundedRect(shadow, self.RADIUS + spread, self.RADIUS + spread)
        light = room_light(self)
        rim = light.rim() if light else QColor(RIM)
        mix = self.highlight
        painter.setBrush(QColor(20 + round(8 * mix), 25 + round(10 * mix), 34 + round(14 * mix)))
        edge = QLinearGradient(card.topLeft(), card.bottomLeft())
        for stop, alpha in ((0, 150), (min(1.0, 48 / card.height()), 78), (1, 48)):
            rim.setAlpha(min(255, alpha + round(50 * mix)))
            edge.setColorAt(stop, rim)
        painter.setPen(QPen(edge, 1))
        painter.drawRoundedRect(card, self.RADIUS, self.RADIUS)

    def setText(self, text):
        self.show_message(text)

    def text(self):
        return self.title.text()

    def clear_actions(self):
        if self.actions is not None:
            self.layout_box.removeWidget(self.actions)
            self.actions.hide()
            self.actions.deleteLater()
            self.actions = None
            self.layout_box.invalidate()
            self.setMinimumSize(0, 0)
            self.choice_closed.emit()

    def show_message(self, text, details=None, duration=3500):
        self.clear_actions()
        self.title.setText(text)
        self.title.setToolTip(text)
        # File locations belong in a tooltip; the message stays short and readable.
        self.detail.setText(details.name if isinstance(details, Path) else str(details or ""))
        self.detail.setToolTip(str(details or ""))
        self.detail.setVisible(bool(details))
        self.present(duration)

    def show_choice(self, application, global_path, profile_path, on_global, on_profile, on_cancel):
        action = "Update" if profile_path.exists() else "Create"
        self.show_options(
            "Save configuration",
            "Choose where to save these appearance settings.",
            (
                (
                    "This application",
                    f"{action} profile · {application}",
                    profile_path,
                    on_profile,
                    True,
                ),
                (
                    "Global configuration",
                    "Use for applications without their own profile",
                    global_path,
                    on_global,
                    False,
                ),
            ),
            on_cancel,
        )

    def choice_error(self, message):
        """Keep pending choices/edit buffers alive when a save cannot complete."""
        self.detail.setText(message)
        self.detail.setToolTip(message)
        self.detail.show()
        self.reposition()

    def show_options(self, title, detail, options, on_cancel):
        self.clear_actions()
        self.title.setText(title)
        self.title.setToolTip("")
        self.detail.setText(detail)
        self.detail.setToolTip("")
        self.detail.show()
        self.actions = QWidget(self)
        choices = QVBoxLayout(self.actions)
        choices.setContentsMargins(0, 4, 0, 0)
        choices.setSpacing(8)
        for title, description, path, callback, recommended in options:
            button = QPushButton(self.actions)
            button.setObjectName("destination")
            button.setProperty("recommended", recommended)
            button.setAccessibleName(f"{title}: {description}")
            button.setToolTip(str(path) if path is not None else description)
            button.setMinimumHeight(62)
            row = QVBoxLayout(button)
            row.setContentsMargins(14, 10, 14, 10)
            row.setSpacing(3)
            heading = QLabel(title)
            heading.setObjectName("noticeTitle")
            subtitle = ElidedLabel(description)
            subtitle.setObjectName("noticeDetail")
            for label in (heading, subtitle):
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
                row.addWidget(label)
            button.clicked.connect(callback)
            choices.addWidget(button)
        footer = QHBoxLayout()
        footer.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("noticeCancel")
        cancel.clicked.connect(on_cancel)
        footer.addWidget(cancel)
        choices.addLayout(footer)
        self.layout_box.addWidget(self.actions)
        self.present(0)

    def present(self, duration):
        self.expiry.stop()
        self.motion.stop()
        self.generation += 1
        generation = self.generation

        def ready():
            if generation != self.generation:
                return False
            self.present_now(duration)
            return True

        self.presenting.emit(ready)

    def present_now(self, duration):
        if (
            QApplication.platformName() != "offscreen"
            and QApplication.applicationState() != Qt.ApplicationActive
        ):
            self.hold(duration)  # shown when the user returns from the game
            return
        self.waiting = None
        self.exiting = False
        self.hover_motion.stop()
        self.set_highlight(0.0)
        self.motion.setDuration(420)
        opacity = self.fade.opacity() if self.isVisible() else 0.0
        self.fade.setOpacity(opacity)
        self.reposition()
        self.show()
        self.raise_()
        self.motion.setStartValue(opacity)
        self.motion.setEndValue(1.0)
        self.motion.start()
        if duration:
            self.expiry.start(duration)

    def dismiss(self, quick=False):
        if self.exiting:
            return
        self.waiting = None
        self.exiting = True
        self.generation += 1
        self.expiry.stop()
        if self.actions is not None:
            self.actions.setEnabled(False)
        self.motion.stop()
        self.motion.setDuration(150 if quick else 420)
        self.motion.setStartValue(self.fade.opacity())
        self.motion.setEndValue(0.0)
        self.motion.start()

    def reposition(self, *_):
        if self.exiting:
            return
        if self.parentWidget():
            parent = self.parentWidget()
            width = max(1, min(476, parent.width() - 16))
            self.layout_box.invalidate()
            margins = self.layout_box.contentsMargins()
            content_width = max(1, width - margins.left() - margins.right())
            rows = [self.title]
            if not self.detail.isHidden():
                rows.append(self.detail)
            if self.actions is not None:
                rows.append(self.actions)
            height = margins.top() + margins.bottom() + self.layout_box.spacing() * (len(rows) - 1)
            for row in rows:
                row_height = row.heightForWidth(content_width)
                height += max(0, row_height if row_height >= 0 else row.sizeHint().height())
            self.setMinimumSize(0, 0)
            offset = round(12 * (1 - self.fade.opacity()))
            position = parent.rect().topLeft()
            position.setX((parent.width() - width) // 2)
            position.setY(max(8, parent.height() - height - self.bottom_inset + offset))
            if self.isWindow():
                position = parent.mapToGlobal(position)
            self.setGeometry(position.x(), position.y(), width, height)
            self.layout_box.activate()

    def eventFilter(self, watched, event):
        owner = self.parentWidget().window() if self.parentWidget() else None
        if watched is owner:
            if event.type() == QEvent.Hide or (
                event.type() == QEvent.WindowStateChange and owner.isMinimized()
            ):
                self.suspend()
            elif event.type() == QEvent.WindowActivate:
                self.resume()
            elif event.type() == QEvent.WindowDeactivate:
                QTimer.singleShot(50, self, self.check_owner_focus)
        if event.type() in (QEvent.Resize, QEvent.Move) and watched in (self.parentWidget(), owner):
            self.reposition()
        return super().eventFilter(watched, event)

    def finish_transition(self):
        if self.fade.opacity() == 0:
            self.hide()
            self.clear_actions()
            self.exiting = False
            self.dismissed.emit()
