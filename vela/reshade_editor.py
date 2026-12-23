"""Editable ReShade settings, one row each; changes stay local until Save changes."""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import reshade_config
from .controls import NoWheelComboBox, NoWheelSpinBox, NumberControl, Switch


class NoWheelSlider(QSlider):
    def wheelEvent(self, event):
        event.ignore()


class ReShadeEditor(QWidget):
    dirtyChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.loaded = False
        self.loading = False
        self.path = None
        self.baseline = {}
        self.controls = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search settings…")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Search ReShade settings")
        outer.addWidget(self.search)
        self.empty = QLabel("No matching settings.")
        self.empty.setObjectName("fontMeta")
        self.empty.hide()
        outer.addWidget(self.empty)
        self.surface = QFrame()
        self.surface.setObjectName("fontCard")
        self.list = QVBoxLayout(self.surface)
        self.list.setContentsMargins(0, 5, 0, 5)
        self.list.setSpacing(0)
        outer.addWidget(self.surface)
        self.cards = []
        self.toggles = {}
        self.modes = {}
        self.theme = NoWheelComboBox()
        for title, value in (
            ("Keep current theme", "current"),
            ("Vela", "vela"),
            ("Default", "default"),
        ):
            self.theme.addItem(title, value)
        entries = [("theme", "UI Theme", self.theme)]
        for name, title in (
            ("alpha", "Global Alpha"),
            ("font", "Global Font Size"),
            ("editor_font", "Editor Font Size"),
            ("rounding", "Rounding"),
            ("hdr", "HDR Overlay Brightness"),
            ("font_scale", "Global Font Scale"),
            ("fps_scale", "FPS Counter Scale"),
        ):
            field = NoWheelSpinBox()
            field.setAccessibleName(title)
            field.setButtonSymbols(QAbstractSpinBox.NoButtons)
            low, high = reshade_config.FIELDS[name][3:]
            field.setRange(low, high)
            field.setDecimals(
                2 if name in ("alpha", "font_scale", "fps_scale") else 0 if name == "hdr" else 1
            )
            field.setSingleStep(
                0.05 if name in ("alpha", "font_scale", "fps_scale") else 1 if name != "hdr" else 10
            )
            if name == "hdr":
                field.setSuffix(" nits")
            if name == "rounding":
                field.setSuffix(" px")
                field.setToolTip(
                    "Rounds windows, popups, controls, scrollbars and tabs together, "
                    "like Frame rounding in ReShade."
                )
            self.controls[name] = field
            entries.append((name, title, NumberControl(field)))
            field.valueChanged.connect(self.changed)
        for name, title in (
            ("fps", "Overlay FPS Counter"),
            ("clock", "Clock"),
            ("frametime", "Frame Time"),
            ("preset_name", "Preset Name"),
        ):
            field = NoWheelComboBox()
            for label, mode in (("Off", 0), ("Always", 1), ("With ReShade menu", 2)):
                field.addItem(label, mode)
            field.setAccessibleName(title)
            field.setToolTip("With ReShade menu: shown only while the ReShade overlay is open.")
            self.modes[name] = field
            field.currentIndexChanged.connect(self.changed)
            entries.append((name, title, field))
        for name, title in (
            ("screenshot_message", "Screenshot Notifications"),
            ("auto_save_preset", "Auto-save Preset"),
            ("variable_tabs", "Effect Variable Tabs"),
        ):
            field = Switch()
            field.setAccessibleName(title)
            self.toggles[name] = field
            field.toggled.connect(self.changed)
            entries.append((name, title, field))
        for name, title, control in entries:
            row = QFrame()
            row.setObjectName("settingRow")
            row.setMinimumHeight(50)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(16, 5, 12, 5)
            layout.setSpacing(16)
            layout.addWidget(QLabel(title), 1)
            if name == "alpha":
                self.alpha_slider = NoWheelSlider(Qt.Horizontal)
                self.alpha_slider.setRange(10, 100)
                self.alpha_slider.setFixedWidth(170)
                self.alpha_slider.setAccessibleName("Global alpha slider")
                self.alpha_slider.valueChanged.connect(
                    lambda value: self.controls["alpha"].setValue(value / 100)
                )
                self.controls["alpha"].valueChanged.connect(self.sync_alpha_slider)
                layout.addWidget(self.alpha_slider)
            if not isinstance(control, Switch):
                control.setFixedWidth(200)
            layout.addWidget(control)
            self.list.addWidget(row)
            self.cards.append((row, (title + " " + name).casefold()))
        self.theme.currentIndexChanged.connect(self.changed)
        self.search.textChanged.connect(self.filter_cards)

    def filter_cards(self, query):
        words = query.casefold().split()
        matches = [all(word in keywords for word in words) for _, keywords in self.cards]
        for (row, _), match in zip(self.cards, matches):
            row.setVisible(match)
        self.surface.setVisible(any(matches))
        self.empty.setVisible(not any(matches))

    def sync_alpha_slider(self, value):
        with QSignalBlocker(self.alpha_slider):
            self.alpha_slider.setValue(round(value * 100))

    def values(self):
        return dict(
            theme=self.theme.currentData(),
            **{name: field.isChecked() for name, field in self.toggles.items()},
            **{name: field.currentData() for name, field in self.modes.items()},
            **{name: field.value() for name, field in self.controls.items()},
        )

    def dirty(self):
        return self.loaded and self.values() != self.baseline

    def changed(self, *_):
        if not self.loading:
            self.dirtyChanged.emit()

    def load(self, path):
        self.loaded = False
        self.path = path
        self.search.clear()
        raw, values = reshade_config.load(path)
        self.loading = True
        try:
            self.original = raw
            self.theme.model().item(0).setEnabled(values["theme"] == "current")
            self.theme.setCurrentIndex(self.theme.findData(values["theme"]))
            for name, field in self.toggles.items():
                field.setChecked(values[name])
            for name, field in self.modes.items():
                field.setCurrentIndex(field.findData(values[name]))
            for name, field in self.controls.items():
                low, high = reshade_config.FIELDS[name][3:]
                field.setRange(min(low, values[name]), max(high, values[name]))
                field.setValue(values[name])
            self.baseline = self.values()
            self.loaded = True
        finally:
            self.loading = False
        self.setEnabled(True)
        self.dirtyChanged.emit()

    def save(self):
        query = self.search.text()
        reshade_config.save(self.path, self.original, self.values(), self.baseline)
        self.load(self.path)
        self.search.setText(query)
