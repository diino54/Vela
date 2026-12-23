"""Read-only facts for diagnostics: labelled values grouped on one surface."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from .icons import QUIET, line_pixmap


class MetricCard(QFrame):
    """One value with its name; the text is selectable and nothing is clickable."""

    def __init__(self, title, value, icon):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        symbol = QLabel()
        symbol.setPixmap(line_pixmap(icon, 20, QUIET))
        symbol.setFixedSize(20, 20)
        layout.addWidget(symbol, alignment=Qt.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        label = QLabel(title)
        label.setObjectName("fontMeta")
        label.setWordWrap(True)
        texts.addWidget(label)
        text = QLabel(str(value))
        text.setObjectName("valueText")
        text.setTextFormat(Qt.PlainText)
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        texts.addWidget(text)
        texts.addStretch()
        layout.addLayout(texts, 1)
        self.setAccessibleName(f"{title}: {value}")


class MetricGrid(QFrame):
    """Metrics of one source, reflowed between one and three columns."""

    def __init__(self, metrics):
        super().__init__()
        self.setObjectName("fontCard")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(18, 16, 18, 16)
        self.grid.setHorizontalSpacing(24)
        self.grid.setVerticalSpacing(18)
        self.cards = [MetricCard(*metric) for metric in metrics]
        self.columns = 0
        self.reflow()

    def reflow(self):
        columns = 3 if self.width() >= 620 else 2 if self.width() >= 400 else 1
        if columns == self.columns:
            return
        for column in range(self.columns):
            self.grid.setColumnStretch(column, 0)
        while self.grid.count():
            self.grid.takeAt(0)
        self.columns = columns
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

    def resizeEvent(self, event):
        self.reflow()
        super().resizeEvent(event)
