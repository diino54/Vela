"""Place the further MangoHud options on the customization pages.

What most people change stays in sight. The rest waits in folds, which say how
many of their options are set, so nothing hidden acts unnoticed.
"""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .controls import DependencyRow, Fold
from .hud_options import OPTIONS, uses_table
from .layout_helpers import divider, labelled
from .option_widgets import option_control
from .shortcut import display_name

RULE = 14
EXPAND = "Expand capsule"
FIELD_GAP = 14


def stack(spacing=4):
    holder = QWidget()
    layout = QVBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    return holder, layout


def add(window, layout, *items):
    """Add options in order. (key, children) are options that only act with `key`.

    Switches that depend on another stay in sight, dimmed; larger inputs appear
    once their switch is on.
    """
    previous = None
    for item in items:
        key, children = (item, ()) if isinstance(item, str) else item
        control = option_control(window, key)
        inline = OPTIONS[key].kind == "switch"
        if previous is not None and not (inline and previous):
            layout.addSpacing(FIELD_GAP - 4)
        place(layout, control)
        extra, details = None, None
        for child_key in children:
            child = option_control(window, child_key)
            if OPTIONS[child_key].kind == "switch":
                layout.addWidget(DependencyRow(control.widget, child.widget))
                continue
            if extra is None:
                extra, details = stack(FIELD_GAP)
                details.setContentsMargins(0, 6, 0, 0)
                layout.addWidget(extra)
                shown_while_on(window, control.widget, extra)
            place(details, child)
        previous = OPTIONS[key].kind in ("switch", "set") and extra is None


def place(layout, control):
    if control.label is None:
        layout.addWidget(control.widget)
    else:
        labelled(layout, control.label, control.widget)


def shown_while_on(window, switch, extra):
    def follow(on):
        extra.setVisible(on)
        fit(window)

    switch.toggled.connect(follow)
    extra.setVisible(switch.isChecked())


def fit(window):
    """Give the open page its new height once its layout has run."""
    tabs = window.page_tabs
    QTimer.singleShot(0, tabs, tabs.fit)


def fold(window, page, title, *groups, note=None):
    """A closed group of options; `groups` are lists separated by space."""
    before = set(window.option_controls)
    body, layout = stack()
    layout.setContentsMargins(0, 6, 0, 14)
    if note:
        hint = QLabel(note)
        hint.setObjectName("pageNotice")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addSpacing(8)
    for index, items in enumerate(groups):
        if index:
            layout.addSpacing(FIELD_GAP)
        add(window, layout, *items)
    header = Fold(title)
    page.addWidget(header)
    page.addWidget(body)
    body.hide()
    inside = [window.option_controls[key] for key in window.option_controls if key not in before]

    def count():
        header.set_count(sum(control.is_set() for control in inside))

    for control in inside:
        control.changed.connect(count)

    def unfold(opened):
        body.setVisible(opened)
        fit(window)

    header.toggled.connect(unfold)
    window.folds[title] = header
    return body


def needs(window, parents):
    """Dim options whose row is drawn inside another one that is off."""
    for parent_key, keys in parents.items():
        parent = window.metric_controls[parent_key]
        for key in keys:
            widget = window.option_controls[key].widget
            parent.toggled.connect(widget.setEnabled)
            widget.setEnabled(parent.isChecked())


def notice_line(below=0):
    """A line of explanation, hidden until it has something to say."""
    label = QLabel()
    label.setObjectName("pageNotice")
    label.setWordWrap(True)
    label.setContentsMargins(0, 0 if below else 6, 0, below)
    label.hide()
    return label


def notice(page):
    """The line under a page's heading."""
    label = notice_line(FIELD_GAP)
    page.insertWidget(2, label)  # after the heading and its space
    return label


def extend_metrics(window, page):
    window.table_notices = [notice(page)]
    divider(page, RULE)
    fold(
        window,
        page,
        "Frame rate",
        ("fps_metrics",),
        (
            "show_fps_limit",
            "frame_count",
            "hide_fps_superscript",
            ("fps_color_change", ("fps_value", "fps_color")),
        ),
        ("fps_text", "fps_sampling_period"),
    )
    fold(
        window,
        page,
        "Graphs",
        (
            "dynamic_frame_timing",
            "frame_timing_detailed",
            "histogram",
            "throttling_status_graph",
        ),
        ("graphs",),
    )
    fold(
        window,
        page,
        "Game and system",
        (
            "gpu_name",
            "resolution",
            "present_mode",
            "display_server",
            "winesync",
            "exec_name",
            "arch",
            "version",
            "engine_short_names",
            "hide_engine_names",
        ),
    )
    fold(
        window,
        page,
        "Clock and music",
        (
            "duration",
            ("time", ("time_no_label", "time_format")),
            (
                "media_player",
                ("media_player_name", "media_player_format", "font_scale_media_player"),
            ),
        ),
    )
    fold(
        window,
        page,
        "Gamescope, Steam Deck",
        (("fsr", ("hide_fsr_sharpness",)), "hdr", "refresh_rate", "debug", "mangoapp_steam", "fan"),
        note="These rows stay empty outside Gamescope and the Steam Deck.",
    )


def extend_hardware(window, page):
    window.table_notices.append(notice(page))
    divider(page, RULE)
    fold(
        window,
        page,
        "GPU details",
        (
            "gpu_core_clock",
            ("gpu_power", ("gpu_power_limit", "gpu_efficiency")),
            "gpu_junction_temp",
            "gpu_fan",
            "gpu_voltage",
            "throttling_status",
            ("gpu_load_change", ("gpu_load_value", "gpu_load_color")),
        ),
        ("gpu_text", "gpu_list"),
    )
    fold(
        window,
        page,
        "CPU details",
        (
            "cpu_mhz",
            ("cpu_power", ("cpu_efficiency",)),
            ("core_load", ("core_bars", "core_type", "core_load_change")),
            ("cpu_load_change", ("cpu_load_value", "cpu_load_color")),
        ),
        ("cpu_text",),
    )
    fold(
        window,
        page,
        "Memory and disk",
        ("swap", "gpu_mem_clock", "gpu_mem_temp", "proc_vram"),
        (("procmem", ("procmem_shared", "procmem_virt")),),
        ("io_read", "io_write"),
    )
    fold(
        window,
        page,
        "Network and battery",
        ("network",),
        (("battery", ("battery_icon", "battery_watt", "battery_time")),),
        ("device_battery", "device_battery_icon"),
    )
    fold(window, page, "Units", ("temp_fahrenheit", "flip_efficiency"))
    needs(
        window,
        {
            "gpu_stats": (
                "gpu_core_clock",
                "gpu_power",
                "gpu_junction_temp",
                "gpu_fan",
                "gpu_voltage",
                "gpu_load_change",
                "proc_vram",
            ),
            "cpu_stats": ("cpu_mhz", "cpu_power", "cpu_load_change"),
            "ram": ("swap",),
            "vram": ("gpu_mem_clock", "gpu_mem_temp"),
        },
    )


def section(window, page, *items):
    """Options that are always in sight, spaced like the ones in a fold."""
    holder, layout = stack()
    page.addWidget(holder)
    add(window, layout, *items)


def build_layout_page(window, page):
    window.layout_notice = notice(page)
    section(window, page, "position", "offset_x", "offset_y", "hud_no_margin")
    divider(page, RULE)
    section(window, page, ("horizontal", ("horizontal_stretch",)), "hud_compact")
    divider(page, RULE)
    section(window, page, "width", "table_columns", "cellpadding_y")


def extend_text(window, page):
    divider(page, RULE)
    fold(window, page, "More text options", ("font_size_secondary",), ("font_glyph_ranges",))


def build_game_page(window, page):
    window.shortcut_notices.append(notice(page))
    section(window, page, "toggle_hud", "toggle_hud_position")
    divider(page, RULE)
    fold(
        window,
        page,
        "More shortcuts",
        ("toggle_fps_limit", "toggle_preset", "reset_fps_metrics", "reload_cfg"),
    )
    fold(
        window,
        page,
        "VSync and textures",
        ("vsync", "gl_vsync"),
        ("af", "picmip"),
        ("trilinear", "bicubic", "retro"),
        note="These change the game's own picture, not the HUD.",
    )
    fold(
        window,
        page,
        "Logging",
        ("toggle_logging", "output_folder", "autostart_log", "log_duration", "log_interval"),
        ("log_versioning", ("permit_upload", ("upload_log", "upload_logs"))),
    )
    fold(
        window,
        page,
        "Compatibility",
        ("blacklist", "gl_size_query"),
        ("gl_dont_flip", ("fcat", ("fcat_overlay_width", "fcat_screen_edge"))),
    )


def connect_notices(window):
    """Say when an option leaves Vela's own HUD layouts or has no effect there."""
    capsule = window.text_controls["vela_capsule"]

    def update(*_):
        table = uses_table({key: item.value() for key, item in window.option_controls.items()})
        on = capsule.isChecked()
        for label in window.table_notices:
            label.setText(
                "The Capsule HUD leaves out the extra rows and styles set here."
                if on
                else "Extra rows and styles switch the HUD to MangoHud's table layout."
            )
            label.setVisible(table)
        label = window.layout_notice
        label.setText(
            "The Capsule HUD stays at the top center. Only offsets and the edge margin apply."
            if on
            else "MangoHud's table layout is on, because of extra rows or styles."
        )
        label.setVisible(on or table)
        for key in (
            "position",
            "horizontal",
            "horizontal_stretch",
            "hud_compact",
            "width",
            "table_columns",
            "cellpadding_y",
        ):
            window.option_controls[key].widget.setEnabled(not on)
        fit(window)

    capsule.toggled.connect(update)
    for key, control in window.option_controls.items():
        if OPTIONS[key].table:
            control.changed.connect(update)
    update()


def shared_shortcuts(shortcuts):
    """Name what one key combination does at once; `shortcuts` maps labels to keys."""
    uses = {}
    for label, keys in shortcuts.items():
        # MangoHud ignores the order in which the keys are written.
        uses.setdefault(frozenset(keys.lower().split("+")), []).append((label, keys))
    return [
        f"{display_name(found[0][1])} is used for: {', '.join(label for label, _ in found)}."
        for found in uses.values()
        if len(found) > 1
    ]


def connect_shortcuts(window):
    """Warn about a combination with two uses; it stays the user's choice."""
    capsule = window.shortcut_controls["vela_capsule_toggle"]
    options = [item for item in window.option_controls.values() if item.option.kind == "keys"]

    def update(*_):
        shortcuts = {item.option.label: item.value() for item in options}
        if window.text_controls["vela_capsule"].isChecked():
            shortcuts[EXPAND] = capsule.keys
        lines = shared_shortcuts(shortcuts)
        own = [line for line in lines if EXPAND in line]
        for label, found in zip(window.shortcut_notices, (own, lines)):
            text = "\n".join(found)
            if label.text() != text:
                label.setText(text)
                label.setVisible(bool(text))
                fit(window)

    for item in options:
        item.changed.connect(update)
    capsule.updated.connect(update)
    window.text_controls["vela_capsule"].toggled.connect(update)
    update()
