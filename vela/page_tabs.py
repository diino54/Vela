"""Icon tabs that show one customization page at a time.

Pages are built once and only hidden, so switching never changes a value, the
preview or unsaved state. The open page is a window preference, saved at once.
"""

from PySide6.QtCore import QEasingCurve, QObject, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .animation import PageMotion
from .icons import QUIET, line_icon
from .motion import Motion
from .theme import FOCUS

PAGE_KEY = "customization/page"


class PageButton(QPushButton):
    """One tab. The focus ring appears for keyboard focus, not after a click."""

    def __init__(self, title):
        super().__init__()
        self.keyboard = False
        self.setObjectName("tab")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setIcon(line_icon(f"page-{title.lower()}", 20, QUIET, checked="#ffffff"))
        self.setIconSize(QSize(20, 20))
        self.setAccessibleName(f"{title} page")
        self.setToolTip(title)

    def focusInEvent(self, event):
        self.keyboard = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def mousePressEvent(self, event):
        self.keyboard = False
        self.update()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.hasFocus() and self.keyboard:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(FOCUS), 1.5))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)


class TabBar(QFrame):
    """A dark track with one lit thumb that glides to the open page."""

    def __init__(self):
        super().__init__()
        self.setObjectName("customizationTabs")
        self.active = None
        self.thumb = QRectF()
        self.motion = Motion(self)
        self.motion.setDuration(240)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.move_thumb)

    def move_thumb(self, value):
        self.thumb = QRectF(value)
        self.update()

    def follow(self, button):
        self.active = button
        target = QRectF(button.geometry())
        self.motion.stop()
        if self.isVisible() and self.thumb.isValid():
            self.motion.setStartValue(self.thumb)
            self.motion.setEndValue(target)
            self.motion.start()
        else:
            self.move_thumb(target)

    def settle(self):
        self.motion.stop()
        if self.active is not None:
            self.move_thumb(QRectF(self.active.geometry()))

    def hideEvent(self, event):
        self.settle()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout().activate()
        self.settle()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.setBrush(QColor(3, 5, 9, 104))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        if self.thumb.isValid():
            painter.setPen(QPen(QColor(255, 255, 255, 66), 1))
            painter.setBrush(QColor(255, 255, 255, 44))
            painter.drawRoundedRect(self.thumb.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)


class PageTabs(QObject):
    """Own the tab bar, the pages inside one scroll area, and the open page."""

    def __init__(self, window, scroll, parent_layout, preferences):
        super().__init__(window)
        self.scroll = scroll
        self.parent_layout = parent_layout
        self.preferences = preferences
        self.pages, self.buttons, self.positions = {}, {}, {}
        self.current = None
        self.bar = TabBar()
        self.row = QHBoxLayout(self.bar)
        self.row.setContentsMargins(3, 3, 3, 3)
        self.row.setSpacing(0)
        # Exclusive: the arrow keys move between tabs and open them.
        self.group = QButtonGroup(self)
        self.motion = PageMotion(self, [])

    def add(self, title):
        """Create a page with its heading and return the layout for controls."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        layout.addSpacing(10)
        page.hide()
        self.parent_layout.addWidget(page)
        button = PageButton(title)
        button.toggled.connect(lambda active: self.open(title) if active else None)
        self.group.addButton(button)
        self.row.addWidget(button, 1)
        self.pages[title], self.buttons[title] = page, button
        return layout

    def restore(self):
        """Open the saved page; anything unknown opens the first one."""
        saved = str(self.preferences.value(PAGE_KEY, ""))
        self.select(saved if saved in self.pages else next(iter(self.pages)))

    def select(self, title):
        self.buttons[title].setChecked(True)

    def open(self, title):
        if title == self.current:
            return
        bar = self.scroll.verticalScrollBar()
        if self.current is not None:
            self.positions[self.current] = bar.value()
            self.pages[self.current].hide()
            self.motion.layouts = [self.pages[title].layout()]
            self.pages[self.current].layout().setContentsMargins(0, 0, 0, 0)
            self.motion.start()
        self.current = title
        # Tab enters the bar at the open page; the arrow keys reach the others.
        for name, button in self.buttons.items():
            button.setFocusPolicy(Qt.StrongFocus if name == title else Qt.ClickFocus)
        self.bar.follow(self.buttons[title])
        self.pages[title].show()
        self.preferences.setValue(PAGE_KEY, title)
        # The scroll range follows the new page only after its layout runs.
        QTimer.singleShot(0, self, lambda: self.settle(title))

    def settle(self, title):
        if title != self.current:
            return
        self.fit()
        self.scroll.verticalScrollBar().setValue(self.positions.get(title, 0))

    def fit(self):
        """Follow a page that grew or shrank, without moving what is in view."""
        self.scroll.widget().adjustSize()
        self.scroll.update_fade()

    def reveal(self, title, field):
        """Open a page and put the keyboard in one of its numeric fields."""
        self.select(title)

        def focus():
            if title == self.current:
                self.scroll.ensureWidgetVisible(field.editing_container, 0, 60)
                field.setFocus(Qt.OtherFocusReason)
                field.selectAll()

        QTimer.singleShot(0, self, focus)
