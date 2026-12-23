"""Reusable inputs and scroll feedback, independent of the main window.

Wheel input never changes numeric/combo values. SettingsScroll paints edge
fades; NumberControl owns the spin-box chrome and Switch the on/off rows.
"""

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListView,
    QPushButton,
    QScrollArea,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionFrame,
    QStyleOptionViewItem,
    QStylePainter,
    QWidget,
)

from .icons import DIM, INK, QUIET, line_icon, line_pixmap
from .motion import Motion
from .panels import paint_beneath
from .theme import ACCENT, FOCUS, TOKENS


class PopupDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        option.state &= ~QStyle.State_HasFocus
        super().paint(painter, option, index)


def set_state(widget, name, value):
    """Set a stylesheet property; repolish only when it really changes."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class ClearFrame(QObject):
    """Keep Qt's square popup frame unpainted; the rounded list is its child."""

    def eventFilter(self, watched, event):
        return event.type() == QEvent.Paint


def round_popup(popup):
    """Let a combo list draw its own rounded, opaque surface."""
    popup.setObjectName("comboPopup")
    popup.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    popup.setAttribute(Qt.WA_TranslucentBackground)
    popup.installEventFilter(ClearFrame(popup))


class NoWheelComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        view = QListView(self)
        view.setItemDelegate(PopupDelegate(view))
        view.setFrameShape(QFrame.NoFrame)
        self.setView(view)
        round_popup(view.window())

    def wheelEvent(self, event):
        event.ignore()


class ApplicationComboBox(NoWheelComboBox):
    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        text = option.currentText
        name, separator, pid = text.rpartition(" · PID ")
        pid_text = f"PID {pid}" if separator else ""
        text = name if separator else text
        option.currentText = ""
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        rect = self.style().subControlRect(
            QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, self
        )
        # The stylesheet already reserves the arrow width; the style's edit
        # rectangle can subtract it again. Use the available space up to it.
        arrow = self.style().subControlRect(
            QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxArrow, self
        )
        rect.setRight(arrow.left() - 6)
        if rect.width() <= 0 or rect.height() <= 0:
            return
        if self.currentIndex() < 0:
            painter.setPen(QColor(TOKENS["QUIET"]))
            hint = "Choose a program" if self.count() else "No program running"
            painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, hint)
            return
        if pid_text:
            pid_width = self.fontMetrics().horizontalAdvance(pid_text)
            pid_rect = QRectF(rect.right() - pid_width + 1, rect.top(), pid_width, rect.height())
            painter.setPen(QColor(TOKENS["QUIET"]))
            painter.drawText(pid_rect, Qt.AlignRight | Qt.AlignVCenter, pid_text)
            rect.setRight(round(pid_rect.left()) - 5)
        scale = self.devicePixelRatioF()
        layer = QPixmap(round(rect.width() * scale), round(rect.height() * scale))
        layer.setDevicePixelRatio(scale)
        layer.fill(Qt.transparent)
        text_painter = QPainter(layer)
        text_painter.setFont(self.font())
        text_painter.setPen(self.palette().color(QPalette.Text))
        text_painter.drawText(
            0,
            0,
            rect.width(),
            rect.height(),
            Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine,
            text,
        )
        if self.fontMetrics().horizontalAdvance(text) > rect.width():
            fade = QLinearGradient(max(0, rect.width() - 32), 0, rect.width(), 0)
            fade.setColorAt(0, QColor(0, 0, 0, 255))
            fade.setColorAt(1, QColor(0, 0, 0, 0))
            text_painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            text_painter.fillRect(0, 0, rect.width(), rect.height(), fade)
        text_painter.end()
        painter.drawPixmap(rect.topLeft(), layer)


class PathEdit(QLineEdit):
    def paintEvent(self, event):
        if self.hasFocus() or not self.text():
            super().paintEvent(event)
            return
        painter = QStylePainter(self)
        option = QStyleOptionFrame()
        self.initStyleOption(option)
        painter.drawPrimitive(QStyle.PE_PanelLineEdit, option)
        rect = self.rect().adjusted(11, 1, -11, -1)
        scale = self.devicePixelRatioF()
        layer = QPixmap(round(rect.width() * scale), round(rect.height() * scale))
        layer.setDevicePixelRatio(scale)
        layer.fill(Qt.transparent)
        text = QPainter(layer)
        text.setFont(self.font())
        text.setPen(self.palette().color(QPalette.Text))
        overflow = self.fontMetrics().horizontalAdvance(self.text()) > rect.width()
        alignment = Qt.AlignRight if overflow else Qt.AlignLeft
        text.drawText(0, 0, rect.width(), rect.height(), alignment | Qt.AlignVCenter, self.text())
        if overflow:
            fade = QLinearGradient(0, 0, 30, 0)
            fade.setColorAt(0, QColor(0, 0, 0, 0))
            fade.setColorAt(1, QColor(0, 0, 0, 255))
            text.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            text.fillRect(0, 0, rect.width(), rect.height(), fade)
        text.end()
        painter.drawPixmap(rect.topLeft(), layer)


class NoWheelSpinBox(QDoubleSpinBox):
    def focusInEvent(self, event):
        container = getattr(self, "editing_container", None)
        if container is not None:
            container.set_editing(True)
        self.display_suffix = self.suffix()
        self.display_special = self.specialValueText()
        self.setSuffix("")
        self.setSpecialValueText("")
        super().focusInEvent(event)
        self.selectAll()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        container = getattr(self, "editing_container", None)
        if container is not None:
            container.set_editing(False)
        self.setSuffix(getattr(self, "display_suffix", self.suffix()))
        self.setSpecialValueText(getattr(self, "display_special", self.specialValueText()))

    def stepBy(self, steps):
        super().stepBy(steps)
        self.lineEdit().deselect()

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.clearFocus()

    def wheelEvent(self, event):
        event.ignore()


class Switch(QCheckBox):
    """A setting's name with its switch at the right edge; the whole row toggles.

    It stays a QCheckBox, so state, signals and keyboard use are unchanged.
    """

    TRACK = QSize(34, 20)

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.knob, self.hover, self.keyboard = 0.0, False, False
        self.motion = Motion(self)
        self.motion.setDuration(180)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.move_knob)
        self.toggled.connect(self.slide)

    def sizeHint(self):
        text = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(text + (12 if text else 0) + self.TRACK.width() + 2, 30)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, position):
        return self.rect().contains(position)

    def track(self):
        size = self.TRACK
        return QRectF(
            self.width() - size.width() - 1,
            (self.height() - size.height()) / 2,
            size.width(),
            size.height(),
        )

    def move_knob(self, value):
        self.knob = float(value)
        self.update()

    def slide(self, checked):
        self.motion.stop()
        if not self.isVisible():
            self.move_knob(float(checked))
            return
        self.motion.setStartValue(self.knob)
        self.motion.setEndValue(float(checked))
        self.motion.start()

    def hideEvent(self, event):
        self.motion.stop()
        self.knob = float(self.isChecked())
        super().hideEvent(event)

    def enterEvent(self, event):
        self.hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.keyboard = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def mousePressEvent(self, event):
        self.keyboard = False
        self.update()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        enabled, hover = self.isEnabled(), self.hover and self.isEnabled()
        track = self.track()
        painter.setPen(QColor("#ffffff" if hover else TOKENS["BODY" if enabled else "OFF"]))
        room = self.rect().adjusted(0, 0, -round(track.width()) - 12, 0)
        painter.drawText(
            room,
            Qt.AlignLeft | Qt.AlignVCenter,
            self.fontMetrics().elidedText(self.text(), Qt.ElideRight, room.width()),
        )
        if not enabled:
            painter.setOpacity(0.45)
        shape = track.adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(255, 255, 255, 110 if hover else 74), 1))
        painter.setBrush(QColor(3, 5, 9, 96))
        painter.drawRoundedRect(shape, shape.height() / 2, shape.height() / 2)
        if self.knob > 0:
            fill, edge = QColor(ACCENT), QColor(TOKENS["ACCENT_EDGE"])
            fill.setAlphaF(self.knob)
            edge.setAlphaF(self.knob)
            painter.setPen(QPen(edge, 1))
            painter.setBrush(fill)
            painter.drawRoundedRect(shape, shape.height() / 2, shape.height() / 2)
        radius = 6.0 + self.knob
        left = track.left() + 10 + (track.width() - 20) * self.knob
        painter.setPen(Qt.NoPen)
        lit = self.knob > 0.5 or hover
        painter.setBrush(QColor("#ffffff" if lit else TOKENS["KNOB"]))
        painter.drawEllipse(QPointF(left, track.center().y()), radius, radius)
        if self.hasFocus() and self.keyboard:
            painter.setPen(QPen(QColor(FOCUS), 1.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(track.adjusted(-0.2, -0.2, 0.2, 0.2), 10, 10)


class ColorButton(QPushButton):
    """The chosen color itself; `color` holds RRGGBB and the code is beside it."""

    def __init__(self, code=None):
        super().__init__()
        self.code = code
        self.setMinimumWidth(0)
        self.setFixedHeight(38)
        self.setObjectName("colorSwatch")
        if code is not None:
            self.setFixedWidth(38)

    def set_color(self, value):
        self.setProperty("color", value)
        text = f"#{value}"
        self.setAccessibleDescription(text)
        if self.code is not None:
            self.code.setText(text)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.4)
        value = QColor(f"#{self.property('color')}")
        side = 24
        swatch = QRectF(7, (self.height() - side) / 2, side, side)
        # The pale edge keeps near-black colors visible on dark glass.
        painter.setPen(QPen(QColor(255, 255, 255, 96), 1))
        painter.setBrush(value)
        painter.drawRoundedRect(swatch.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        if self.code is None:
            painter.setPen(QColor(TOKENS["TEXT"]))
            painter.drawText(
                self.rect().adjusted(side + 18, 0, -8, 0),
                Qt.AlignLeft | Qt.AlignVCenter,
                self.accessibleDescription(),
            )


class FileButton(QPushButton):
    """A file name shortened to the room it gets, so it never widens its panel."""

    ROOM = 26  # horizontal padding and border of the shared button style

    def __init__(self):
        super().__init__()
        self.full_text = ""

    def set_name(self, name):
        self.full_text = name
        self.fit()

    def fit(self):
        self.setText(
            self.fontMetrics().elidedText(
                self.full_text, Qt.ElideMiddle, max(0, self.width() - self.ROOM)
            )
        )

    def sizeHint(self):
        # The page takes its width from these hints; the row's stretch fills it.
        return QSize(0, super().sizeHint().height())

    minimumSizeHint = sizeHint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Fold(QPushButton):
    """The heading of a closed group, with the number of options set inside."""

    def __init__(self, title):
        super().__init__(title)
        self.setObjectName("fold")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setMinimumWidth(0)
        self.setFixedHeight(36)
        self.count = 0
        self.turn = Motion(self)
        self.turn.setDuration(180)
        self.turn.setEasingCurve(QEasingCurve.OutCubic)
        self.turn.valueChanged.connect(lambda _: self.update())
        self.toggled.connect(self.rotate)
        self.rotate(False)

    def set_count(self, count):
        self.count = count
        self.setAccessibleDescription(f"{count} set" if count else "")
        self.update()

    def rotate(self, opened):
        self.turn.stop()
        self.turn.setStartValue(float(self.turn.currentValue() or 0.0))
        self.turn.setEndValue(90.0 if opened else 0.0)
        self.turn.start()
        if not self.isVisible():
            self.turn.setCurrentTime(self.turn.duration())

    def sizeHint(self):
        return QSize(120, 36)

    minimumSizeHint = sizeHint

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        enabled = self.isEnabled()
        lit = enabled and self.underMouse()
        painter.setPen(QColor("#ffffff" if lit else TOKENS["BODY" if enabled else "OFF"]))
        font = self.font()
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        painter.setFont(self.font())
        if self.count:
            painter.setPen(QColor(TOKENS["LINK" if enabled else "OFF"]))
            room = self.rect().adjusted(0, 0, -24, 0)
            painter.drawText(room, Qt.AlignRight | Qt.AlignVCenter, f"{self.count} set")
        painter.translate(self.width() - 9, self.height() / 2)
        painter.rotate(float(self.turn.currentValue() or 0.0))
        painter.drawPixmap(
            -8, -8, line_pixmap("right", 16, INK if lit else QUIET if enabled else DIM)
        )


class DependencyRow(QWidget):
    def __init__(self, parent_option, child_option):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 0, 0)
        layout.addWidget(child_option)
        parent_option.toggled.connect(self.set_available)
        self.set_available(parent_option.isChecked())

    def set_available(self, available):
        self.setEnabled(available)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 64 if self.isEnabled() else 34), 1))
        center = self.height() / 2
        elbow = QPainterPath(QPointF(4.5, 0))
        elbow.lineTo(4.5, center - 5)
        elbow.quadTo(4.5, center + 0.5, 10, center + 0.5)
        elbow.lineTo(13, center + 0.5)
        painter.drawPath(elbow)


class NumberControl(QFrame):
    """Shared minus/value/plus control for every numeric setting."""

    def __init__(self, field, large=False):
        super().__init__()
        self.setObjectName("fpsControl")
        self.edit_amount = 0.0
        self.edit_motion = Motion(self)
        self.edit_motion.setDuration(240)
        self.edit_motion.setEasingCurve(QEasingCurve.OutCubic)
        self.edit_motion.valueChanged.connect(self.set_edit_amount)
        height = 60 if large else 38
        self.setFixedHeight(height)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(0)
        field.setMinimumWidth(0)
        field.setAlignment(Qt.AlignCenter)
        if large:
            field.setObjectName("largeValue")
        self.down, self.up = QPushButton(), QPushButton()
        for button, icon, direction, action in (
            (self.down, "minus", "Decrease", field.stepDown),
            (self.up, "plus", "Increase", field.stepUp),
        ):
            button.setObjectName("fpsStep")
            button.setIcon(line_icon(icon, 16, TOKENS["BODY"]))
            button.setIconSize(QSize(16, 16))
            button.setFocusPolicy(Qt.NoFocus)
            button.setAutoDefault(False)
            button.setFixedSize(40 if large else 34, height - 6)
            button.setAccessibleName(f"{direction} {field.accessibleName()}")
            button.setAutoRepeat(True)
            button.clicked.connect(action)
        row.addWidget(self.down)
        row.addWidget(field, 1)
        row.addWidget(self.up)
        field.editing_container = self

    def set_edit_amount(self, value):
        self.edit_amount = float(value)
        self.update()

    def set_editing(self, active):
        self.edit_motion.stop()
        if active:
            self.set_edit_amount(1.0)
        else:
            self.edit_motion.setStartValue(self.edit_amount)
            self.edit_motion.setEndValue(0.0)
            self.edit_motion.start()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        shape = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        edge = 0 if not enabled else 70 if self.underMouse() else 34
        painter.setPen(QPen(QColor(255, 255, 255, edge), 1))
        painter.setBrush(QColor(3, 5, 9, 118) if enabled else QColor(255, 255, 255, 12))
        painter.drawRoundedRect(shape, 9, 9)
        if self.edit_amount > 0:
            painter.setOpacity(self.edit_amount)
            painter.setPen(QPen(QColor(FOCUS), 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(shape, 9, 9)


class ToolRow(QPushButton):
    """An icon, a name, what it does and a chevron; the whole row opens it."""

    def __init__(self, icon, text, detail, chevron=True):
        super().__init__(text)
        self.setObjectName("toolRow")
        self.icon_name, self.detail, self.chevron = icon, detail, chevron
        self.setMinimumWidth(0)
        self.setFixedHeight(54)
        self.setAccessibleDescription(detail)

    def sizeHint(self):
        return QSize(120, 54)

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        painter.drawControl(QStyle.CE_PushButton, option)
        painter.setRenderHint(QPainter.Antialiasing)
        enabled = self.isEnabled()
        well = QRectF(6, 9, 36, 36)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 22 if enabled else 10))
        painter.drawRoundedRect(well, 9, 9)
        painter.drawPixmap(15, 18, line_pixmap(self.icon_name, 18, INK if enabled else DIM))
        room = QRectF(52, 8, self.width() - 52 - (26 if self.chevron else 8), 20)
        font = self.font()
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(TOKENS["TEXT" if enabled else "OFF"]))
        painter.drawText(room, Qt.AlignLeft | Qt.AlignVCenter, self.fit(font, self.text(), room))
        font.setWeight(QFont.Normal)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(TOKENS["QUIET" if enabled else "OFF"]))
        room.translate(0, 19)
        painter.drawText(room, Qt.AlignLeft | Qt.AlignVCenter, self.fit(font, self.detail, room))
        if self.chevron:
            painter.drawPixmap(
                self.width() - 24, 19, line_pixmap("right", 16, QUIET if enabled else DIM)
            )

    @staticmethod
    def fit(font, text, room):
        return QFontMetrics(font).elidedText(text, Qt.ElideRight, int(room.width()))


class ScrollFade(QWidget):
    """Dissolve scrolled content into the glass at an edge that hides more."""

    def __init__(self, parent, top=False):
        super().__init__(parent)
        self.top = top
        self.amount = 0.0
        self.present = False
        self.motion = Motion(self)
        self.motion.setDuration(220)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.set_amount)
        self.motion.finished.connect(self.finish_transition)
        self.hide()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)

    def set_amount(self, amount):
        self.amount = float(amount)
        self.update()

    def finish_transition(self):
        if not self.present:
            self.hide()

    def settle(self):
        """Jump to the end of a transition."""
        self.motion.stop()
        self.set_amount(1.0 if self.present else 0.0)
        self.finish_transition()

    def set_present(self, present):
        if self.present == present:
            return
        self.present = present
        self.motion.stop()
        self.show()
        self.motion.setStartValue(self.amount)
        self.motion.setEndValue(1.0 if present else 0.0)
        self.motion.start()

    def paintEvent(self, event):
        scale = self.devicePixelRatioF()
        layer = QPixmap(round(self.width() * scale), round(self.height() * scale))
        layer.setDevicePixelRatio(scale)
        layer.fill(Qt.transparent)
        painter = QPainter(layer)
        paint_beneath(self, painter)
        near, far = (0, self.height()) if self.top else (self.height(), 0)
        gradient = QLinearGradient(0, near, 0, far)
        for stop, alpha in ((0, 255), (0.25, 225), (0.6, 90), (1, 0)):
            gradient.setColorAt(stop, QColor(0, 0, 0, alpha))
        painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        painter.fillRect(self.rect(), gradient)
        painter.end()
        painter = QPainter(self)
        painter.setOpacity(self.amount)
        painter.drawPixmap(0, 0, layer)
        side = 14
        icon = line_pixmap("up" if self.top else "down", side, QUIET)
        y = 1 if self.top else self.height() - side - 1
        painter.drawPixmap((self.width() - side) // 2, y, icon)


class SettingsScroll(QScrollArea):
    def __init__(self):
        super().__init__()
        self.viewport().setAutoFillBackground(False)
        self.fade = ScrollFade(self.viewport())
        self.top_fade = ScrollFade(self.viewport(), top=True)
        self.verticalScrollBar().rangeChanged.connect(self.update_fade)
        self.verticalScrollBar().valueChanged.connect(self.update_fade)

    def update_fade(self, *_):
        viewport = self.viewport()
        self.fade.setGeometry(0, max(0, viewport.height() - 48), viewport.width(), 48)
        self.fade.set_present(self.verticalScrollBar().value() < self.verticalScrollBar().maximum())
        self.fade.raise_()
        self.top_fade.setGeometry(0, 0, viewport.width(), 48)
        self.top_fade.set_present(
            self.verticalScrollBar().value() > self.verticalScrollBar().minimum()
        )
        self.top_fade.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_fade()
