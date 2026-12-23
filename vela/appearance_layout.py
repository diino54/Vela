"""Build the customization pages; MangoHud's further options come from option_pages.py.

Each dictionary is keyed by the actual MangoHud option name. Defaults and
ranges remain identical to the controller's existing managed configuration.
Callbacks call Window actions; only those actions decide when to persist.

A value that switches an effect on (border width, shadow opacity, outline
thickness) stays with that effect. Its color row links there while it is off.
"""

from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from . import mangohud
from .controls import (
    ColorButton,
    DependencyRow,
    FileButton,
    NoWheelSpinBox,
    NumberControl,
    Switch,
)
from .layout_helpers import LABEL_GAP, divider, icon_button, labelled
from .option_pages import (
    build_game_page,
    build_layout_page,
    connect_notices,
    connect_shortcuts,
    extend_hardware,
    extend_metrics,
    extend_text,
    notice_line,
)
from .runtime import available as textured_runtime_available
from .shortcut import ShortcutButton, display_name

RULE = 14  # space on both sides of a line between groups
FIELD_GAP = 14  # between labelled inputs


class Field(NamedTuple):
    """One numeric control. `off` shows Off at zero, where the effect stops."""

    label: str
    minimum: float
    maximum: float
    default: float
    suffix: str
    tip: str
    decimals: int = 0
    step: float = 1
    off: bool = False


class Color(NamedTuple):
    """One color row. `switch` is (field, page, link text) while its effect is off.

    `half` colors share a row in pairs, in the order they are listed.
    """

    label: str
    title: str
    default: str
    tip: str
    opacity: str | None = None
    switch: tuple | None = None
    half: bool = False


# Ordered like the managed values; pages place the fields separately.
FIELDS = {
    "font_size": Field("Font size", 8, 48, 24, " px", "Size of the HUD text (font_size)."),
    "font_scale": Field(
        "Font scale",
        0.5,
        3,
        1,
        " ×",
        "Enlarges all HUD text by this factor (font_scale).",
        decimals=1,
        step=0.1,
    ),
    "font_size_text": Field(
        "Additional text size",
        8,
        48,
        24,
        " px",
        "Size of additional text such as media player metadata (font_size_text).",
    ),
    "alpha": Field("Text opacity", 0, 100, 100, " %", "Text opacity (alpha)."),
    "text_outline_thickness": Field(
        "Outline thickness",
        0,
        5,
        1.5,
        " px",
        "Text outline thickness; 0 px disables the outline (text_outline_thickness).",
        decimals=1,
        step=0.1,
        off=True,
    ),
    "background_alpha": Field(
        "Background opacity", 0, 100, 50, " %", "Background opacity (background_alpha)."
    ),
    "round_corners": Field(
        "Corner radius",
        0,
        30,
        0,
        " px",
        "Rounds the HUD corners. With the Capsule HUD, half its height or more (20 px at default sizes) makes a full pill; 0 gives square corners.",
    ),
    "vela_padding": Field(
        "Padding",
        0,
        64,
        5,
        " px",
        "Equal inner spacing on all sides. The panel grows to preserve content width; the HUD anchor stays fixed. Thick borders keep a safe minimum inset. Requires Vela MangoHud.",
    ),
    "vela_background_blur": Field(
        "Background blur",
        0,
        32,
        0,
        " px",
        "Experimental GPU blur of the game behind the HUD; 0 disables it. Requires desktop OpenGL 3+ or a compatible SDR, HDR10 or scRGB Vulkan swapchain. Lower background opacity on the Colors page to see it.",
        off=True,
    ),
    "vela_background_noise": Field(
        "Noise opacity",
        0,
        100,
        0,
        " %",
        "Opacity of a subtle, low-contrast grain layer. 0% is invisible; 100% shows the full texture. Requires Vela MangoHud.",
        decimals=1,
    ),
    "vela_border_width": Field(
        "Border width",
        0,
        8,
        0,
        " px",
        "HUD border thickness; 0 px disables the border. Uses the corner radius. Requires Vela MangoHud.",
        decimals=1,
        step=0.1,
        off=True,
    ),
    "vela_border_alpha": Field(
        "Border opacity",
        0,
        100,
        100,
        " %",
        "Border opacity, independent of the background opacity.",
    ),
    "vela_shadow_alpha": Field(
        "Shadow opacity", 0, 100, 0, " %", "Shadow opacity; 0% disables the shadow.", off=True
    ),
    "vela_shadow_blur": Field(
        "Shadow softness", 0, 40, 16, " px", "Shadow softness; 0 px gives a hard edge."
    ),
    "vela_shadow_offset_x": Field(
        "Shadow horizontal offset", -40, 40, 2, " px", "Negative moves left, positive moves right."
    ),
    "vela_shadow_offset_y": Field(
        "Shadow vertical offset", -40, 40, 2, " px", "Negative moves up, positive moves down."
    ),
}

# The classic HUD draws these names in the dimmed text color.
CAPSULE = " Used by the Capsule HUD and MangoHud's table layout; elsewhere the text color."
TABLE = " Used by MangoHud's table layout."

COLORS = {
    "text_color": Color(
        "Text", "Text color", "FFFFFF", "Values and units (text_color).", opacity="alpha"
    ),
    "text_outline_color": Color(
        "Text outline",
        "Text outline color",
        "000000",
        "Line around every letter (text_outline_color).",
        switch=("text_outline_thickness", "Text", "Off, set thickness"),
    ),
    "frametime_color": Color(
        "Frame time graph",
        "Frame time graph color",
        "00FF00",
        "Line of the frame time graph (frametime_color).",
    ),
    "gpu_color": Color("GPU", "GPU color", "2E9762", "Name of the GPU row (gpu_color).", half=True),
    "cpu_color": Color("CPU", "CPU color", "2E97CB", "Name of the CPU row (cpu_color).", half=True),
    "vram_color": Color(
        "VRAM", "VRAM color", "AD64C1", "Name of the VRAM row (vram_color)." + CAPSULE, half=True
    ),
    "ram_color": Color(
        "RAM", "RAM color", "C26693", "Name of the RAM row (ram_color)." + CAPSULE, half=True
    ),
    "engine_color": Color(
        "System",
        "System color",
        "EB5B5B",
        "Names of the graphics API, driver, GameMode and vkBasalt rows (engine_color)." + CAPSULE,
        half=True,
    ),
    "wine_color": Color(
        "Wine",
        "Wine color",
        "EB5B5B",
        "Name of the Wine / Proton row (wine_color)." + CAPSULE,
        half=True,
    ),
    "io_color": Color("Disk", "Disk color", "A491D3", "Name of the disk rows." + TABLE, half=True),
    "network_color": Color(
        "Network", "Network color", "E07B85", "Names of the network rows." + TABLE, half=True
    ),
    "battery_color": Color(
        "Battery", "Battery color", "FF9078", "Names of the battery rows." + TABLE, half=True
    ),
    "media_player_color": Color(
        "Music", "Music color", "FFFFFF", "Text of the current track." + TABLE, half=True
    ),
    "horizontal_separator_color": Color(
        "Separators",
        "Separator color",
        "AD64C1",
        "Lines between metrics in the horizontal layout." + TABLE,
    ),
    "background_color": Color(
        "Background",
        "Background color",
        "020202",
        "Fill behind the HUD text (background_color).",
        opacity="background_alpha",
    ),
    "vela_border_color": Color(
        "Border",
        "Border color",
        "414141",
        "Border color; set Border width above 0 px to enable. Requires Vela MangoHud.",
        opacity="vela_border_alpha",
        switch=("vela_border_width", "Background", "Off, set width"),
    ),
    "vela_shadow_color": Color(
        "Shadow",
        "Shadow color",
        "000000",
        "Color of the soft shadow behind the HUD. Requires Vela MangoHud.",
        switch=("vela_shadow_alpha", "Background", "Off, set opacity"),
    ),
}


def checkbox_group(page):
    group = QVBoxLayout()
    group.setSpacing(4)
    page.addLayout(group)
    return group


def field_group(page):
    group = QVBoxLayout()
    group.setSpacing(FIELD_GAP)
    page.addLayout(group)
    return group


def build_capsule_page(window, page):
    """Capsule HUD options. The style itself is the toolbar HUD style button."""
    # Not placed in a layout: the toolbar button is its only view. It remains a
    # text control so load, dirty state and save use the established path.
    capsule = Switch("Capsule HUD", window)
    capsule.hide()
    capsule.setEnabled(textured_runtime_available())
    window.text_controls["vela_capsule"] = capsule
    # Shown while the options are unavailable, so the dimmed page explains itself.
    notice = QLabel()
    notice.setObjectName("pageNotice")
    notice.setWordWrap(True)
    notice.setIndent(0)
    notice.setContentsMargins(0, 0, 0, FIELD_GAP)
    page.addWidget(notice)
    group = checkbox_group(page)
    options = []
    for key, label, default, tip in (
        (
            "vela_capsule_pinned",
            "Always expanded",
            False,
            "Keep the capsule open with the frame time graph and hardware rows.",
        ),
        (
            "vela_capsule_animations",
            "Animations",
            True,
            "Spring the capsule open and closed and cross-fade the status dot. "
            "Off: every change is instant.",
        ),
        (
            "vela_capsule_events",
            "Event messages",
            True,
            "Widen the status dot briefly into High framerate, Uneven pacing or Stutter messages.",
        ),
    ):
        if key == "vela_capsule_animations":
            divider(page, RULE)
            group = checkbox_group(page)
        checkbox = Switch(label)
        checkbox.setChecked(default)
        checkbox.setToolTip(tip)
        window.text_controls[key] = checkbox
        group.addWidget(checkbox)
        options.append(checkbox)
    # Preview-only demo of the event messages; nothing is saved or dirtied.
    demo = QPushButton("Show event message")
    demo.setMinimumWidth(0)
    demo.setToolTip(
        "Plays the next event message in the preview: High framerate, Uneven pacing, "
        "then Stutter. Nothing is saved."
    )
    demo.clicked.connect(window.show_capsule_event)
    window.capsule_demo_button = demo
    group.addWidget(demo)
    divider(page, RULE)
    shortcut_label = QLabel("Expand shortcut")
    row = QHBoxLayout()
    row.setSpacing(6)
    shortcut = ShortcutButton(mangohud.CAPSULE_TOGGLE_DEFAULT)
    shortcut.setMinimumWidth(0)
    shortcut.setToolTip(
        "Opens or closes the frame time graph and hardware rows in games. "
        "Click, then press the keys; Escape cancels."
    )
    window.shortcut_controls["vela_capsule_toggle"] = shortcut
    reset = icon_button(
        "reset",
        16,
        "Reset expand shortcut",
        f"Restore {display_name(mangohud.CAPSULE_TOGGLE_DEFAULT)}",
        34,
    )
    reset.clicked.connect(
        lambda: window.set_customization_shortcut(
            "vela_capsule_toggle", mangohud.CAPSULE_TOGGLE_DEFAULT, apply=True
        )
    )
    row.addWidget(shortcut, 1)
    row.addWidget(reset)
    labelled(page, shortcut_label, row)
    window.shortcut_notices = [notice_line()]
    page.addWidget(window.shortcut_notices[0])
    controls = [*options, demo, shortcut_label, shortcut, reset]
    events = window.text_controls["vela_capsule_events"]
    tips = {control: control.toolTip() for control in controls}

    def sync(enabled):
        # Disabled options explain their prerequisite instead of looking dead.
        if not capsule.isEnabled():
            hint = "Capsule HUD requires Vela MangoHud."
        elif not enabled:
            hint = "Switch the HUD style to Capsule with the button next to the camera."
        else:
            hint = None
        notice.setText(hint or "")
        notice.setVisible(hint is not None)
        # The demo also needs Event messages on: it shows exactly those.
        if hint is None and not events.isChecked():
            demo_hint = "Turn on Event messages to preview them."
        else:
            demo_hint = hint
        for control in controls:
            available = (demo_hint if control is demo else hint) is None
            control.setEnabled(available)
            control.setToolTip((demo_hint if control is demo else hint) or tips[control])

    capsule.toggled.connect(sync)
    events.toggled.connect(lambda _checked: sync(capsule.isChecked()))
    sync(capsule.isChecked())


def create_fields(window):
    """Create every numeric control once; pages only decide where it appears."""
    runtime = textured_runtime_available()
    window.appearance_controls = {}
    for key, spec in FIELDS.items():
        field = NoWheelSpinBox()
        field.setDecimals(spec.decimals)
        field.setSingleStep(spec.step)
        field.setRange(spec.minimum, spec.maximum)
        field.setValue(spec.default)
        field.setSuffix(spec.suffix)
        if spec.off:
            field.setSpecialValueText("Off")
        field.setButtonSymbols(QAbstractSpinBox.NoButtons)
        field.setFocusPolicy(Qt.StrongFocus)
        field.setAccessibleName(spec.label)
        field.setToolTip(spec.tip)
        container = NumberControl(field)
        if key.startswith("vela_") and not runtime:
            container.setEnabled(False)
        window.appearance_controls[key] = field


def build_checkboxes(window, metrics, hardware):
    window.metric_controls = {}

    def metric_checkbox(group, key, label, tip):
        checkbox = Switch(label)
        checkbox.setChecked(mangohud.metric_values("")[key])
        checkbox.setToolTip(f"{tip} ({key}).")
        group.addWidget(checkbox)
        window.metric_controls[key] = checkbox

    group = checkbox_group(metrics)
    metric_checkbox(group, "fps", "FPS", "Frames per second")
    metric_checkbox(group, "frametime", "Frame time", "Milliseconds spent on one frame")
    metric_checkbox(group, "frame_timing", "Frame time graph", "Graph of the latest frame times")
    for parent_key, child_key, name, part in (
        ("gpu_stats", "gpu_temp", "GPU", "graphics card"),
        ("cpu_stats", "cpu_temp", "CPU", "processor"),
    ):
        group = checkbox_group(hardware)
        metric_checkbox(group, parent_key, f"{name} usage", f"How busy the {part} is")
        temperature = Switch(f"{name} temperature")
        temperature.setChecked(False)
        temperature.setToolTip(f"Temperature of the {part} ({child_key}).")
        window.metric_controls[child_key] = temperature
        group.addWidget(DependencyRow(window.metric_controls[parent_key], temperature))
        divider(hardware, RULE)
    group = checkbox_group(hardware)
    metric_checkbox(group, "ram", "RAM usage", "System memory in use")
    metric_checkbox(group, "vram", "VRAM usage", "Graphics memory in use")
    divider(metrics, RULE)
    group = checkbox_group(metrics)
    for key, name in (("gamemode", "GameMode"), ("vkbasalt", "vkBasalt")):
        metric_checkbox(
            group,
            key,
            f"{name} status",
            f"Show whether {name} is active; does not enable {name}",
        )
    divider(metrics, RULE)
    group = checkbox_group(metrics)
    metric_checkbox(
        group, "engine_version", "Graphics API / engine", "Version of the graphics API or engine"
    )
    metric_checkbox(group, "vulkan_driver", "Vulkan driver", "Name and version of the driver")
    metric_checkbox(group, "wine", "Wine / Proton version", "Version that runs the game")


def place_fields(window, page, *keys):
    group = field_group(page)
    for key in keys:
        labelled(group, FIELDS[key].label, window.appearance_controls[key].editing_container)
    return group


def build_text_page(window, page):
    window.font_controls = {}
    window.font_notices = {}
    group = field_group(page)
    for key, label in (("font_file", "Font"), ("font_file_text", "Additional text font")):
        row = QHBoxLayout()
        row.setSpacing(6)
        choose = FileButton()
        choose.setAccessibleName(label)
        window.font_controls[key] = choose
        # A saved file can be moved or deleted later; say so next to its name.
        missing = QLabel("File not found. Choose another font or reset it.")
        missing.setObjectName("pageNotice")
        missing.setWordWrap(True)
        missing.hide()
        window.font_notices[key] = missing
        window.set_customization_font(key, "")
        choose.clicked.connect(lambda checked=False, key=key: window.browse_customization_font(key))
        presets = icon_button(
            "fonts",
            18,
            f"Font presets for {label.lower()}",
            "Browse downloadable fonts and weights",
            34,
        )
        presets.clicked.connect(lambda checked=False, key=key: window.open_font_catalog(key))
        reset = icon_button(
            "reset",
            16,
            f"Reset {label.lower()}",
            "Restore default font" if key == "font_file" else "Use the main font",
            34,
        )
        reset.clicked.connect(lambda checked=False, key=key: window.reset_customization_font(key))
        row.addWidget(choose, 1)
        row.addWidget(presets)
        row.addWidget(reset)
        column = QVBoxLayout()
        column.setSpacing(LABEL_GAP)
        column.addLayout(row)
        column.addWidget(missing)
        labelled(group, label, column)
    divider(page, RULE)
    group = place_fields(window, page, "font_size", "font_scale", "font_size_text")
    units = Switch("Full-size units")
    units.setToolTip("Draw units such as FPS as large as the values (no_small_font).")
    window.text_controls["no_small_font"] = units
    group.addWidget(units)
    divider(page, RULE)
    place_fields(window, page, "text_outline_thickness")


def build_colors_page(window, page):
    """One row per color: swatch with its opacity, or a full-width swatch."""
    runtime = textured_runtime_available()
    window.color_controls = {}
    window.effect_links = {}
    group = field_group(page)
    pair = None
    for key, (label, title, default, tip, opacity, switch, half) in COLORS.items():
        if key in ("frametime_color", "background_color"):
            divider(page, RULE)
            group = field_group(page)
        if key == "vram_color":
            group.addSpacing(6)
            note = QLabel("Capsule and table layout")
            note.setObjectName("sectionTitle")
            group.addWidget(note)
        header = QHBoxLayout()
        header.setSpacing(6)
        header.addWidget(QLabel(label))
        header.addStretch(1)
        code = QLabel() if opacity else None
        button = ColorButton(code)
        button.setAccessibleName(title)
        button.setToolTip(tip)
        button.clicked.connect(
            lambda checked=False, key=key: window.choose_customization_color(key)
        )
        window.color_controls[key] = button
        window.set_customization_color(key, default)
        if code is not None:
            code.setObjectName("colorCode")
            header.addWidget(code)
        available = runtime or not key.startswith("vela_")
        button.setEnabled(available)
        if switch and available:
            connect_effect_link(window, header, key, code, switch)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(button, 0 if opacity else 1)
        if opacity:
            row.addWidget(window.appearance_controls[opacity].editing_container, 1)
        if half and pair is None:
            pair = QHBoxLayout()
            pair.setSpacing(8)
            group.addLayout(pair)
            labelled(pair, header, row)
        else:
            labelled(pair if half else group, header, row)
            pair = None


def connect_effect_link(window, header, key, code, switch):
    """While an effect is off, link its color to the value that turns it on.

    The color itself then has nothing to change, so it is dimmed with its opacity.
    """
    field_key, page, text = switch
    field = window.appearance_controls[field_key]
    link = QPushButton(text)
    link.setObjectName("effectLink")
    link.setAutoDefault(False)
    link.setAccessibleName(f"{COLORS[key].label} is off. Open {FIELDS[field_key].label}")
    link.setToolTip(f"Open {FIELDS[field_key].label} on the {page} page")
    link.clicked.connect(lambda: window.page_tabs.reveal(page, field))
    header.addWidget(link)
    window.effect_links[key] = link

    inputs = [window.color_controls[key]]
    if COLORS[key].opacity:
        inputs.append(window.appearance_controls[COLORS[key].opacity].editing_container)

    def sync(value):
        link.setVisible(value == 0)
        for item in inputs:
            item.setEnabled(value != 0)
        if code is not None:
            code.setVisible(value != 0)

    field.valueChanged.connect(sync)
    sync(field.value())


def build_customization(window, tabs):
    """Fill the pages; `tabs` owns navigation, Window owns every action."""
    window.text_controls = {}
    window.option_controls = {}
    window.folds = {}
    window.shortcut_controls = {}
    create_fields(window)
    metrics, hardware = tabs.add("Metrics"), tabs.add("Hardware")
    build_checkboxes(window, metrics, hardware)
    extend_metrics(window, metrics)
    extend_hardware(window, hardware)
    build_layout_page(window, tabs.add("Layout"))
    text = tabs.add("Text")
    build_text_page(window, text)
    extend_text(window, text)
    build_colors_page(window, tabs.add("Colors"))
    background = tabs.add("Background")
    place_fields(window, background, "round_corners", "vela_padding", "vela_border_width")
    divider(background, RULE)
    place_fields(window, background, "vela_background_blur", "vela_background_noise")
    divider(background, RULE)
    place_fields(
        window,
        background,
        "vela_shadow_alpha",
        "vela_shadow_blur",
        "vela_shadow_offset_x",
        "vela_shadow_offset_y",
    )
    build_capsule_page(window, tabs.add("Capsule"))
    build_game_page(window, tabs.add("Game"))
    connect_notices(window)
    connect_shortcuts(window)
