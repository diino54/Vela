"""One control per further MangoHud option, all with the same small interface.

`value()` and `set_value()` use the forms of hud_options.py and `changed` reports
every new value, also while loading. The window owns loading, unsaved state and
saving, as everywhere else.
"""

from pathlib import Path

from PySide6.QtCore import QObject, QRegularExpression, Qt, Signal
from PySide6.QtGui import QColor, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QColorDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .controls import (
    ColorButton,
    FileButton,
    NoWheelComboBox,
    NoWheelSpinBox,
    NumberControl,
    Switch,
)
from .hud_options import OPTIONS
from .layout_helpers import icon_button
from .shortcut import ShortcutButton, display_name

TONES = ("Low", "Medium", "High")


def number_field(name, low, high, tip):
    field = NoWheelSpinBox()
    field.setDecimals(0)
    field.setRange(low, high)
    field.setButtonSymbols(QAbstractSpinBox.NoButtons)
    field.setFocusPolicy(Qt.StrongFocus)
    field.setAccessibleName(name)
    field.setToolTip(tip)
    NumberControl(field)
    return field


def row(*widgets, spacing=6):
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return holder


class OptionControl(QObject):
    """`widget` goes into a page; `label` is None when it names itself."""

    changed = Signal()

    def __init__(self, key, window):
        super().__init__(window)
        self.key, self.option = key, OPTIONS[key]
        self.label = self.option.label
        self.widget = self.build()
        self.set_value(self.option.default)

    def is_set(self):
        return self.value() != self.option.default

    def follow(self, widget):
        """Name and explain an input that has a separate label."""
        widget.setAccessibleName(self.option.label)
        widget.setToolTip(self.option.tip)
        return widget


class SwitchControl(OptionControl):
    def build(self):
        self.label = None
        switch = Switch(self.option.label)
        switch.setToolTip(self.option.tip)
        switch.toggled.connect(lambda _: self.changed.emit())
        return switch

    def value(self):
        return int(self.widget.isChecked())

    def set_value(self, value):
        self.widget.setChecked(bool(value))


class NumberOption(OptionControl):
    def build(self):
        option = self.option
        self.field = number_field(option.label, option.low, option.high, option.tip)
        self.field.setDecimals(option.decimals)
        self.field.setSingleStep(option.step)
        self.field.setSuffix(option.suffix)
        self.field.setSpecialValueText(option.floor)
        self.field.valueChanged.connect(lambda _: self.changed.emit())
        return self.field.editing_container

    def value(self):
        return round(self.field.value(), self.field.decimals())

    def set_value(self, value):
        # Keep a hand-written value exactly, even outside the usual range.
        decimals = min(6, len(str(value).partition(".")[2].rstrip("0")))
        self.field.setDecimals(max(self.option.decimals, decimals))
        self.field.setRange(min(self.option.low, value), max(self.option.high, value))
        self.field.setValue(value)


class ChoiceControl(OptionControl):
    def build(self):
        combo = self.follow(NoWheelComboBox())
        combo.setMinimumWidth(0)
        for label, value in self.option.choices:
            combo.addItem(label, value)
        combo.currentIndexChanged.connect(lambda _: self.changed.emit())
        return combo

    def value(self):
        return self.widget.currentData()

    def set_value(self, value):
        index = self.widget.findData(value)
        if index < 0:  # written by hand: offer it too instead of replacing it
            self.widget.blockSignals(True)
            self.widget.addItem(value, value)
            self.widget.blockSignals(False)
            index = self.widget.count() - 1
        self.widget.setCurrentIndex(index)


class TextControl(OptionControl):
    def build(self):
        edit = self.follow(QLineEdit())
        edit.setMinimumWidth(0)
        # A # would start a comment in MangoHud's file.
        allowed = QRegularExpression("[^#\\r\\n]{0,200}")
        edit.setValidator(QRegularExpressionValidator(allowed, edit))
        edit.setPlaceholderText(self.option.floor)
        edit.textChanged.connect(lambda _: self.changed.emit())
        return edit

    def value(self):
        return self.widget.text().strip()

    def set_value(self, value):
        if value != self.value():
            self.widget.setText(value)
            self.widget.setCursorPosition(0)


class FolderControl(OptionControl):
    def build(self):
        self.path = ""
        self.button = FileButton()
        self.button.setAccessibleName(self.option.label)
        self.button.clicked.connect(self.browse)
        reset = icon_button(
            "reset", 16, f"Reset {self.option.label.lower()}", "Use the home folder", 34
        )
        reset.clicked.connect(lambda: self.choose(""))
        holder = row(self.button, reset)
        holder.layout().setStretch(0, 1)
        return holder

    def browse(self):
        start = self.path or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self.button.window(), self.option.label, start)
        if folder and "#" not in folder:
            self.choose(folder)

    def choose(self, path):
        self.set_value(path)

    def value(self):
        return self.path

    def set_value(self, value):
        edited = value != self.path
        self.path = value
        self.button.set_name(Path(value).name or value if value else "Home folder")
        self.button.setToolTip(f"{value or Path.home()}\n{self.option.tip}")
        if edited:
            self.changed.emit()


class KeysControl(OptionControl):
    def build(self):
        self.button = ShortcutButton(self.option.default)
        self.button.setMinimumWidth(0)
        self.button.setToolTip("Click, then press the keys; Escape cancels.")
        self.button.changed.connect(lambda _: self.changed.emit())
        reset = icon_button(
            "reset",
            16,
            f"Reset {self.option.label.lower()}",
            f"Restore {display_name(self.option.default)}",
            34,
        )
        reset.clicked.connect(lambda: self.set_value(self.option.default))
        holder = row(self.button, reset)
        holder.layout().setStretch(0, 1)
        return holder

    def value(self):
        return self.button.keys

    def set_value(self, value):
        edited = value != self.button.keys
        self.button.set_keys(value)
        if edited:
            self.changed.emit()


class SetControl(OptionControl):
    """A switch per name; names Vela does not know stay in the value."""

    def build(self):
        self.unknown = []
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.switches = {}
        for label, name in self.option.choices:
            switch = Switch(label)
            switch.setToolTip(self.option.tip)
            switch.toggled.connect(lambda _: self.changed.emit())
            layout.addWidget(switch)
            self.switches[name] = switch
        return holder

    def value(self):
        on = [name for name, switch in self.switches.items() if switch.isChecked()]
        return ",".join([*on, *self.unknown])

    def set_value(self, value):
        names = [name for name in value.split(",") if name]
        self.unknown = [name for name in names if name not in self.switches]
        for name, switch in self.switches.items():
            switch.setChecked(name in names)


class LevelsControl(OptionControl):
    def build(self):
        self.fields = []
        for tone in TONES[1:]:
            name = f"{tone} from, {self.option.label}"
            field = number_field(name, self.option.low, self.option.high, self.option.tip)
            field.valueChanged.connect(lambda _: self.changed.emit())
            # Two share a row: the panel decides their width, not the numbers.
            field.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.fields.append(field)
        holder = QWidget()
        columns = QHBoxLayout(holder)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(8)
        for tone, field in zip(TONES[1:], self.fields):
            column = QVBoxLayout()
            column.setSpacing(6)
            column.addWidget(QLabel(f"{tone} from"))
            column.addWidget(field.editing_container)
            columns.addLayout(column, 1)
        self.label = None
        return holder

    def value(self):
        return ",".join(str(int(field.value())) for field in self.fields)

    def set_value(self, value):
        for field, part in zip(self.fields, value.split(",")):
            field.setMaximum(max(self.option.high, int(part)))
            field.setValue(int(part))


class ColorsControl(OptionControl):
    def build(self):
        self.buttons = []
        holder = QWidget()
        columns = QHBoxLayout(holder)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(8)
        for tone in TONES:
            code = QLabel(holder)  # the swatch alone; its code is in the tooltip
            code.hide()
            button = ColorButton(code)
            button.setAccessibleName(f"{tone}, {self.option.label}")
            button.clicked.connect(lambda _=False, button=button: self.choose(button))
            column = QVBoxLayout()
            column.setSpacing(6)
            column.addWidget(QLabel(tone))
            column.addWidget(button, alignment=Qt.AlignLeft)
            columns.addLayout(column, 1)
            self.buttons.append(button)
        self.label = None
        return holder

    def choose(self, button):
        color = QColorDialog.getColor(
            QColor("#" + button.property("color")), button.window(), button.accessibleName()
        )
        if color.isValid():
            self.paint(button, color.name()[1:].upper())
            self.changed.emit()

    def paint(self, button, color):
        button.set_color(color)
        button.setToolTip(f"#{color}")

    def value(self):
        return ",".join(button.property("color") or "" for button in self.buttons)

    def set_value(self, value):
        edited = value != self.value()
        for button, color in zip(self.buttons, value.split(",")):
            self.paint(button, color)
        if edited:
            self.changed.emit()


CONTROLS = {
    "switch": SwitchControl,
    "number": NumberOption,
    "choice": ChoiceControl,
    "text": TextControl,
    "folder": FolderControl,
    "keys": KeysControl,
    "set": SetControl,
    "levels": LevelsControl,
    "colors": ColorsControl,
}


def option_control(window, key):
    """Create an option's only control and register it with the window."""
    control = CONTROLS[OPTIONS[key].kind](key, window)
    window.option_controls[key] = control
    return control
