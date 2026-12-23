"""Font-browser leaf widgets: wheel-safe style selector, loader and tile.

FontCard receives the catalog coordinator. It owns specimen registration and
input state, while downloads are delegated to catalog.service (GoogleFonts).
It never writes MangoHud configuration itself.
"""

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionComboBox,
    QStylePainter,
    QVBoxLayout,
    QWidget,
)

from .animation import ButtonMotion, CardMotion
from .controls import round_popup, set_state
from .google_fonts import variant_label
from .layout_helpers import icon_button
from .motion import Motion
from .notifications import ElidedLabel
from .theme import FOCUS, TOKENS


class FontWeightCombo(QComboBox):
    def __init__(self):
        super().__init__()
        view = QListView(self)
        view.setUniformItemSizes(True)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setView(view)
        round_popup(view.window())
        self.setMaxVisibleItems(7)
        self.setStyleSheet("QComboBox { combobox-popup: 0; }")

    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        room = self.width() - 46  # text inset and the arrow
        option.currentText = option.fontMetrics.elidedText(option.currentText, Qt.ElideRight, room)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)

    def wheelEvent(self, event):
        # Scrolling the catalog must never change the selected font weight.
        event.ignore()


class FontLoading(QWidget):
    def __init__(self, parent, surface):
        super().__init__(parent)
        self.surface = surface
        self.phase = 0.0
        self.motion = Motion(self)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(360.0)
        self.motion.setDuration(1100)
        self.motion.setLoopCount(-1)
        self.motion.valueChanged.connect(self.advance)
        self.hide()

    def advance(self, value):
        self.phase = value
        self.update()

    def showEvent(self, event):
        self.motion.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.motion.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        self.surface.paint_underlay(painter, self)
        painter.setRenderHint(QPainter.Antialiasing)
        x, y = self.width() / 2, self.height() / 2 - 20
        painter.setPen(QPen(QColor(255, 255, 255, 40), 3))
        painter.drawEllipse(QRectF(x - 15, y - 15, 30, 30))
        painter.setPen(QPen(QColor(FOCUS), 3, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(QRectF(x - 15, y - 15, 30, 30), -round(self.phase * 16), 100 * 16)
        painter.setPen(QColor(TOKENS["BODY"]))
        painter.drawText(QRectF(0, y + 30, self.width(), 35), Qt.AlignCenter, "Loading fonts…")


class FontCard(QFrame):
    """The typeface first, then its name, style and the one action it offers."""

    HEIGHT = 200

    def __init__(self, catalog, family):
        super().__init__()
        self.catalog = catalog
        self.family = family
        self.busy = False
        self.shown = None  # the variant whose real specimen is on the tile
        self.setObjectName("fontCard")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 12, 14)
        layout.setSpacing(0)
        top = QHBoxLayout()
        self.sample = QLabel("144 FPS")  # what the HUD will show
        self.sample.setFixedHeight(62)
        self.sample.setMinimumWidth(0)
        self.sample.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        top.addWidget(self.sample, 1)
        source = icon_button("external", 16, "", "Google Fonts page and license", 28, quiet=True)
        source.setAccessibleName(f"{family.name} on Google Fonts")
        source.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(family.source)))
        top.addWidget(source, alignment=Qt.AlignTop)
        layout.addLayout(top)
        layout.addSpacing(6)
        name = ElidedLabel(family.name)
        name.setObjectName("cardTitle")
        layout.addWidget(name)
        layout.addSpacing(2)
        meta = QLabel(f"{family.category} · {len(family.variants)} styles")
        meta.setObjectName("fontMeta")
        meta.setFixedHeight(18)
        layout.addWidget(meta)
        self.info = QLabel()
        self.info.setObjectName("fontMeta")
        self.info.setFixedHeight(18)
        layout.addWidget(self.info)
        layout.addStretch()
        self.weight = FontWeightCombo()
        for variant in family.variants:
            self.weight.addItem(variant_label(variant), variant)
        default = self.weight.findData("400")
        self.weight.setCurrentIndex(max(0, default))
        self.weight.setAccessibleName(family.name + " weight and style")
        self.weight.setMinimumWidth(0)
        self.action = QPushButton()
        self.action.setFixedWidth(84)
        self.action.setStyleSheet("padding: 0 4px;")
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.weight, 1)
        row.addWidget(self.action)
        layout.addLayout(row)
        self.motion = CardMotion(self)
        self.button_motions = [ButtonMotion(button) for button in (self.action, source)]
        self.weight.currentTextChanged.connect(self.weight_changed)
        self.action.clicked.connect(self.activate)
        self.refresh(load=False)

    def variant(self):
        return self.weight.currentData()

    def path(self):
        return self.family.path(self.variant())

    def weight_changed(self):
        self.catalog.font_updates.append((self.family.slug, self.variant(), True, ""))
        self.catalog.registration_timer.start()
        self.motion.pulse()
        self.catalog.preview_timer.start()

    def specimen_on_disk(self):
        """A specimen that is already saved: no download will announce it."""
        paths = self.path(), self.family.preview_path(self.variant())
        return self.shown != self.variant() and any(path.is_file() for path in paths)

    def load_preview(self):
        path = self.path()
        if not path.is_file():
            path = self.family.preview_path(self.variant())
        if not path.is_file():
            return False
        if self.family.name in self.catalog.interface_families:
            # A specimen holds only a few glyphs. Registered under the name of the
            # interface's own font, it would replace that font in the whole window.
            self.show_sample(self.family.name)
            return True
        if str(path) not in self.catalog.font_ids:
            identifier = QFontDatabase.addApplicationFont(str(path))
            if identifier < 0:
                path.unlink(missing_ok=True)
                return False
            self.catalog.font_ids[str(path)] = identifier
        identifier = self.catalog.font_ids[str(path)]
        families = QFontDatabase.applicationFontFamilies(identifier)
        if not families:
            return False
        self.show_sample(families[0])
        return True

    def show_sample(self, family):
        weight = int(self.variant().rstrip("i"))
        italic = self.variant().endswith("i")
        font = QFont(family, 26)
        font.setWeight(QFont.Weight(weight))
        font.setItalic(italic)
        self.sample.setFont(font)
        self.sample.setStyleSheet(
            'font-family: "'
            + family.replace('"', "")
            + '"; font-size: 34px; font-weight: '
            + str(weight)
            + "; font-style: "
            + ("italic" if italic else "normal")
            + ";"
        )

    def refresh(self, load=True):
        preview = self.load_preview() if load else False
        self.shown = self.variant() if preview else None
        ready = self.path().is_file()
        if not preview:
            self.sample.setStyleSheet("font-family: monospace; font-size: 34px;")
        if not self.busy:
            self.action.setText("Use font" if ready else "Download")
        set_state(self.action, "primary", ready)
        self.info.setText("Downloaded" if ready else "" if preview else "Loading preview…")

    def activate(self):
        if self.busy:
            return
        if self.path().is_file() and self.load_preview():
            self.catalog.apply_font(self.catalog.key, str(self.path()))
            self.catalog.dismiss()
            return
        self.busy = True
        self.weight.setEnabled(False)
        self.action.setEnabled(False)
        self.action.setText("Downloading…")
        self.info.setText("Font and license")
        self.catalog.service.download(self.family, self.variant())
