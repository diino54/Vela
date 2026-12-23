"""Construct and wire the main window's three columns.

Side panels are built here once; panel_layout.py moves them between anchors.

This builder installs named controls on Window; ui.Window owns their actions
and lifecycle. Keep construction order: preview callbacks reference controls
created later but cannot fire until the window finishes initialization.
No game configuration is written by this builder.
"""

import time

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from .animation import ButtonMotion, DockGlow
from .appearance_layout import build_customization
from .background import PREVIEW_BACKGROUNDS
from .controls import (
    ApplicationComboBox,
    NoWheelComboBox,
    NoWheelSpinBox,
    NumberControl,
    SettingsScroll,
    Switch,
    ToolRow,
)
from .hdr_dialog import HdrDialog
from .icons import QUIET, line_icon
from .layout_helpers import icon_button, labelled, section
from .notifications import ElidedLabel, Notification
from .page_tabs import PageTabs
from .panel_layout import MovablePanel, PanelArrangement
from .panels import FrostedPanel
from .preview import Preview
from .reshade_dialog import ReShadeDialog
from .scene_picker import ScenePicker
from .settings_dialog import SettingsDialog
from .theme import FOCUS


def round_menu(menu):
    """Leave the popup's shape to the pane inside it."""
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)


def build_window(window):
    """Create the native preview (center) and the movable panels beside it."""
    window.preferences = QSettings("Vela", "Vela")
    # 1. Root splitter and reusable section helpers.
    outer = QHBoxLayout(window)
    outer.setContentsMargins(20, 20, 20, 20)
    outer.setSpacing(0)
    splitter = QSplitter(Qt.Horizontal)
    splitter.setHandleWidth(18)
    outer.addWidget(splitter)
    sidebar = FrostedPanel()
    sidebar.setObjectName("sidebar")
    sidebar_layout = QVBoxLayout(sidebar)
    sidebar_layout.setContentsMargins(6, 6, 6, 6)
    sidebar_layout.setSpacing(0)
    # The title and page tabs stay above the scrolling options: the title is the
    # drag handle, and scrolled controls must not pass under the padlock.
    sidebar_header = QWidget()
    sidebar_header_layout = QVBoxLayout(sidebar_header)
    sidebar_header_layout.setContentsMargins(13, 15, 13, 0)
    sidebar_header_layout.setSpacing(0)
    title = QLabel("Customization")
    title.setObjectName("panelTitle")
    sidebar_header_layout.addWidget(title)
    sidebar_layout.addWidget(sidebar_header)
    scroll = SettingsScroll()
    sidebar_layout.addWidget(scroll, 1)
    scroll.setWidgetResizable(True)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    settings_content = QWidget()
    settings_content.setObjectName("settingsContent")
    scroll.setWidget(settings_content)
    settings_content.setAutoFillBackground(False)
    panel = QVBoxLayout(settings_content)
    panel.setSizeConstraint(QLayout.SetMinAndMaxSize)
    panel.setContentsMargins(13, 20, 13, 15)
    panel.setSpacing(0)

    window.page_tabs = PageTabs(window, scroll, panel, window.preferences)
    sidebar_header_layout.addSpacing(16)
    sidebar_header_layout.addWidget(window.page_tabs.bar)
    window.process = ApplicationComboBox()
    window.process.setAccessibleName("Application with MangoHud")
    window.process.currentIndexChanged.connect(window.selection_changed)
    right_sidebar = FrostedPanel()
    right_sidebar.setObjectName("sidebar")
    right_layout = QVBoxLayout(right_sidebar)
    right_layout.setContentsMargins(6, 6, 6, 6)
    right_layout.setSpacing(0)
    right_scroll = SettingsScroll()
    right_scroll.setWidgetResizable(True)
    right_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    right_content = QWidget()
    right_content.setObjectName("settingsContent")
    right_scroll.setWidget(right_content)
    right_content.setAutoFillBackground(False)
    right_layout.addWidget(right_scroll, 1)
    limits = QVBoxLayout(right_content)
    limits.setContentsMargins(13, 0, 13, 15)
    limits.setSpacing(0)
    limiter_header = QWidget()
    header_layout = QVBoxLayout(limiter_header)
    header_layout.setContentsMargins(13, 15, 13, 0)
    header_layout.setSpacing(0)
    limit_title = QLabel("Frame limiter")
    limit_title.setObjectName("panelTitle")
    header_layout.addWidget(limit_title)
    header_layout.addSpacing(16)
    header_layout.addWidget(window.process)
    # Says why the limiter is unavailable for the chosen program.
    window.limiter_notice = QLabel()
    window.limiter_notice.setObjectName("pageNotice")
    window.limiter_notice.setWordWrap(True)
    window.limiter_notice.setContentsMargins(0, 8, 0, 0)
    window.limiter_notice.hide()
    header_layout.addWidget(window.limiter_notice)
    header_layout.addSpacing(12)
    right_layout.insertWidget(0, limiter_header)
    window.show_hud = Switch("Show overlay")
    window.show_hud.setChecked(True)
    window.fps = NoWheelSpinBox()
    # Qt spin boxes normally take keyboard focus on wheel input, even
    # when wheelEvent ignores the value change. Focus only by click/Tab.
    window.fps.setFocusPolicy(Qt.StrongFocus)
    window.fps.lineEdit().setFocusPolicy(Qt.StrongFocus)
    window.fps.setRange(0, 1000)
    window.fps.setDecimals(0)
    window.fps.setSingleStep(1)
    window.fps.setButtonSymbols(QAbstractSpinBox.NoButtons)
    window.fps.setValue(60)
    window.fps.setAlignment(Qt.AlignCenter)
    window.fps.setSuffix(" FPS")
    window.fps.setSpecialValueText("0 · Unlimited")
    window.fps.setAccessibleName("FPS limit")
    # The panel's title already names this value; it speaks for itself.
    limits.addWidget(NumberControl(window.fps, large=True))
    window.preview_settings = FrostedPanel(solid=True)
    window.preview_settings.setObjectName("sidebar")
    window.preview_settings.setFixedWidth(268)
    settings_layout = QVBoxLayout(window.preview_settings)
    settings_layout.setContentsMargins(18, 18, 18, 18)
    settings_layout.setSpacing(0)
    preview_section = section(settings_layout, "Preview")
    window.pause_preview = Switch("Pause animation")
    window.restart_preview = QPushButton("Restart preview")
    preview_section.addWidget(window.show_hud)
    window.show_hud.toggled.connect(lambda visible: window.preview.set_overlay(visible))
    preview_section.addWidget(window.pause_preview)
    # The choice itself; the picture tiles below are its only view.
    window.preview_background = NoWheelComboBox(window)
    window.preview_background.hide()
    for label, mode in PREVIEW_BACKGROUNDS:
        window.preview_background.addItem(label, mode)
    window.scene_picker = ScenePicker(window.preview_background)
    preview_section.addSpacing(4)
    labelled(preview_section, "Background", window.scene_picker)
    preview_section.addSpacing(4)
    preview_section.addWidget(window.restart_preview)
    window.pause_preview.toggled.connect(lambda paused: window.preview.set_paused(paused))
    window.restart_preview.clicked.connect(window.restart_scene)
    build_customization(window, window.page_tabs)
    window.pacing_panel = QWidget()
    pacing_layout = QVBoxLayout(window.pacing_panel)
    pacing_layout.setContentsMargins(0, 0, 0, 0)
    pacing_layout.setSpacing(0)
    pacing_layout.addSpacing(14)
    limits.addWidget(window.pacing_panel)
    window.method = NoWheelComboBox()
    window.method.addItem("Early · smooth pacing", "early")
    window.method.addItem("Late · low latency", "late")
    labelled(pacing_layout, "Limiter mode", window.method)
    # 4. Optional LSFG ordering controls and configuration editor.
    window.experimental_panel = FrostedPanel()
    window.experimental_panel.setObjectName("sidebar")
    experimental_layout = QVBoxLayout(window.experimental_panel)
    experimental_layout.setContentsMargins(13, 20, 13, 14)
    experimental_layout.setSpacing(2)
    experimental_title = QLabel("Experimental functions")
    experimental_title.setObjectName("panelTitle")
    experimental_title.setContentsMargins(6, 0, 0, 0)
    experimental_layout.addWidget(experimental_title)
    experimental_layout.addSpacing(12)
    fix_row = QHBoxLayout()
    fix_row.setSpacing(2)
    window.fix_lsfg = ToolRow("layers", "Fix LSFG", "Limit base frames", chevron=False)
    window.fix_lsfg.clicked.connect(window.configure_lsfg)
    window.remove_lsfg = icon_button(
        "trash",
        18,
        "Remove LSFG fix",
        "Remove the LSFG fix configuration and Vela layer manifests. Restart the game afterwards.",
        width=30,
    )
    window.remove_lsfg.setObjectName("helpIcon")
    window.remove_lsfg.setFixedSize(30, 30)
    window.remove_lsfg.clicked.connect(window.remove_lsfg_fix)
    window.remove_lsfg.hide()
    window.lsfg_help = icon_button("help", 18, "About Fix LSFG", "Explain how Fix LSFG works", 30)
    window.lsfg_help.setObjectName("helpIcon")
    window.lsfg_help.setFixedSize(30, 30)
    explanation = (
        "Creates a Vulkan Loader configuration that places MangoHud before lsfg-vk.\n"
        "The FPS limit applies to base frames before frame generation.\n"
        "MangoHud then counts base FPS, not the generated frames.\n"
        "Restart the game for the new layer order to take effect.\n"
        "This does not enable LSFG or change its multiplier."
    )
    window.lsfg_help.clicked.connect(window.show_lsfg_help)
    window.fix_lsfg.setToolTip(explanation)
    fix_row.addWidget(window.fix_lsfg, 1)
    fix_row.addWidget(window.remove_lsfg)
    fix_row.addWidget(window.lsfg_help)
    experimental_layout.addLayout(fix_row)
    window.reshade_button = ToolRow("effects", "Set up ReShade", "Install or configure effects")
    window.reshade_button.setToolTip("Install ReShade and shaders for a Proton or Wine game")
    window.reshade_button.clicked.connect(window.open_reshade)
    experimental_layout.addWidget(window.reshade_button)
    window.hdr_button = ToolRow("sun", "HDR diagnostics", "What the desktop reports")
    window.hdr_button.clicked.connect(window.open_hdr)
    experimental_layout.addWidget(window.hdr_button)
    experimental_layout.addStretch(1)

    try:
        saved_width = int(window.preferences.value("window_width", 1400))
    except (TypeError, ValueError, OverflowError):
        saved_width = 1400
    try:
        saved_height = int(window.preferences.value("window_height", 780))
    except (TypeError, ValueError, OverflowError):
        saved_height = 780
    window.resize(
        max(window.minimumWidth(), min(saved_width, window.maximumWidth())),
        max(window.minimumHeight(), min(saved_height, window.maximumHeight())),
    )
    window.settings_dialog = SettingsDialog(window)
    window.reshade_dialog = ReShadeDialog(window)
    window.hdr_dialog = HdrDialog(window)
    window.page_tabs.restore()
    # Future MangoHud controls can be added to this scrollable panel.
    panel.addSpacing(24)
    panel.addStretch()
    window.save_config = QPushButton("Save configuration")
    window.save_config.setObjectName("apply")
    window.save_config.setProperty("pill", True)
    window.save_config.hover_radius = 19
    window.save_config.setToolTip(
        "Save appearance and metrics to the selected game’s existing profile, or to the global configuration if no game profile exists."
    )
    window.save_config.clicked.connect(window.configuration_action)
    footer = QWidget()
    footer_layout = QVBoxLayout(footer)
    footer_layout.setContentsMargins(0, 0, 0, 0)
    footer_layout.setSpacing(12)
    window.status = Notification()
    limits.addSpacing(16)
    buttons = QHBoxLayout()
    buttons.setSpacing(8)
    window.apply = QPushButton("Apply")
    window.apply.setObjectName("apply")
    window.apply.setDefault(True)
    window.disable = QPushButton("Disable limit")
    window.apply.setMinimumWidth(0)
    window.disable.setMinimumWidth(0)
    buttons.addWidget(window.apply, 1)
    buttons.addWidget(window.disable, 1)
    footer_layout.addLayout(buttons)
    left_column = QWidget()
    left_column.setFixedWidth(268)
    left_column_layout = QVBoxLayout(left_column)
    left_column_layout.setContentsMargins(0, 0, 0, 0)
    splitter.addWidget(left_column)
    # 5. Native preview, toolbar, notifications and final column assembly.
    window.preview = Preview()
    background_index = window.preview_background.findData(
        window.preferences.value("preview_background", "frosted")
    )
    window.preview_background.setCurrentIndex(max(0, background_index))
    window.preview.set_background(window.preview_background.currentData())
    window.light.set_scene(window.preview_background.currentData(), animate=False)
    window.update_preview_animation_availability()
    window.preview_background.currentIndexChanged.connect(window.change_preview_background)
    center = QWidget()
    center_layout = QVBoxLayout(center)
    center_layout.setContentsMargins(0, 0, 0, 0)
    center_layout.setSpacing(0)
    window.preview_source = ElidedLabel("Global configuration")
    window.preview_source.setObjectName("stageCaption")
    window.preview_source.setContentsMargins(2, 0, 2, 0)
    window.preview.add_caption(window.preview_source)
    center_layout.addWidget(window.preview, 1)
    window.preview_toolbar = QWidget()
    window.preview_toolbar.setFixedHeight(88)
    toolbar_layout = QHBoxLayout(window.preview_toolbar)
    toolbar_layout.setContentsMargins(8, 12, 8, 22)
    # The dock is a pill of the same glass, like the Capsule HUD it switches on.
    dock = FrostedPanel(radius=27)
    dock.setFixedHeight(54)
    dock_layout = QHBoxLayout(dock)
    dock_layout.setContentsMargins(7, 7, 7, 7)
    dock_layout.setSpacing(4)
    window.save_config.setMinimumWidth(240)
    window.save_config.setFixedHeight(40)

    def dock_tool(icon, name, action):
        button = icon_button(icon, 20, name, name, 44)
        button.setObjectName("dockTool")
        button.setFixedSize(44, 40)
        button.clicked.connect(action)
        return button

    # HUD style button: the only view of the hidden `vela_capsule` text control,
    # which remains the single source of state (preview-only until Save, dirty
    # tracking, profile-switch protection).
    capsule = window.text_controls["vela_capsule"]
    window.hud_style = dock_tool(
        "hud-classic", "HUD style", lambda: capsule.setChecked(not capsule.isChecked())
    )

    def sync_hud_style(enabled):
        window.hud_style.setIcon(line_icon("hud-capsule" if enabled else "hud-classic"))
        current, other = ("Capsule", "classic HUD") if enabled else ("Classic", "Capsule HUD")
        window.hud_style.setAccessibleName(f"HUD style: {current}")
        window.hud_style.setToolTip(
            f"HUD style: {current}. Click to switch to the {other} in the preview; "
            "Save configuration applies it to games."
            if capsule.isEnabled()
            else "Capsule HUD requires Vela MangoHud."
        )

    capsule.toggled.connect(sync_hud_style)
    # The capsule section disables the checkbox when the runtime is missing.
    window.hud_style.setEnabled(capsule.isEnabled())
    sync_hud_style(capsule.isChecked())
    window.preview_options = dock_tool("camera", "Preview options", window.toggle_preview_options)
    window.preview_options.setCheckable(True)
    window.settings_button = dock_tool("settings", "Settings", window.open_settings)
    for tool in (window.hud_style, window.preview_options, window.settings_button):
        dock_layout.addWidget(tool)
    dock_layout.addSpacing(4)
    dock_layout.addWidget(window.save_config)
    toolbar_layout.addStretch(1)
    toolbar_layout.addWidget(dock)
    window.save_glow = DockGlow(window.save_config, dock)
    toolbar_layout.addStretch(1)
    window.preview_menu = QMenu(window)
    round_menu(window.preview_menu)
    preview_action = QWidgetAction(window.preview_menu)
    preview_action.setDefaultWidget(window.preview_settings)
    window.preview_menu.addAction(preview_action)
    window.preview_menu.aboutToHide.connect(lambda: window.preview_options.setChecked(False))
    # The native transient notification stacks above the live GL window.
    center_layout.addWidget(window.preview_toolbar)
    window.status.bottom_inset = 104
    window.status.presenting.connect(window.preview.prepare_notification)
    window.status.opacity_changed.connect(window.preview.set_notification_opacity)
    window.status.dismissed.connect(window.preview.finish_notification)
    window.status.choice_closed.connect(window.finish_save_choice)
    limits.addWidget(footer)
    # The limiter keeps its own spacing when a taller anchor stretches the panel.
    right_sidebar.setParent(window)
    for part in right_sidebar.findChildren(QWidget):
        part.ensurePolished()  # stylesheet heights count in the size hints below
    for part in (right_content, limiter_header):
        part.layout().invalidate()
    limiter_height = right_content.sizeHint().height()
    right_content.setMaximumHeight(limiter_height)
    limiter_height += limiter_header.sizeHint().height() + 12
    splitter.addWidget(center)
    window.status.attach_to(center)
    right_column = QWidget()
    right_column.setFixedWidth(268)
    right_column_layout = QVBoxLayout(right_column)
    right_column_layout.setContentsMargins(0, 0, 0, 0)
    right_column_layout.setSpacing(12)
    right_column_layout.setSizeConstraint(QLayout.SetMinAndMaxSize)
    settings_layout.addStretch()
    right_column_scroll = SettingsScroll()
    right_column_scroll.setFixedWidth(268)
    right_column_scroll.setWidgetResizable(True)
    right_column_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    right_column_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    right_column_scroll.setWidget(right_column)
    right_column.setAutoFillBackground(False)
    splitter.addWidget(right_column_scroll)
    splitter.setSizes([268, 800, 268])
    splitter.setStretchFactor(0, 0)
    splitter.setStretchFactor(1, 1)
    splitter.setStretchFactor(2, 0)
    splitter.setChildrenCollapsible(False)

    # Shows Vela's own look in the preview, or the previous one again.
    window.look_button = icon_button("reset", 16, "", "", 28)
    window.look_button.setObjectName("helpIcon")
    window.look_button.setIcon(line_icon("reset", 16, QUIET, checked=FOCUS))
    window.look_button.setFixedSize(28, 28)
    window.look_button.setCheckable(True)
    window.look_button.clicked.connect(window.toggle_default_look)

    def panel_blocked(blocked):
        # Never replace a pending save choice with an informational message.
        if window.status.actions is None:
            window.status.show_message(
                f"{blocked.title} is locked", "Unlock that panel to swap places with it."
            )
            window.message_until = time.monotonic() + 5

    window.panels = PanelArrangement(
        window,
        window.preferences,
        (
            MovablePanel(
                "customization", "Customization", sidebar, grows=True, action=window.look_button
            ),
            MovablePanel("limiter", "Frame limiter", right_sidebar, natural_height=limiter_height),
            MovablePanel("experimental", "Experimental functions", window.experimental_panel),
        ),
        left_column_layout,
        right_column_layout,
        panel_blocked,
    )
    # Startup entrance order, reading left to right, then the action toolbar.
    window.entrance_columns = (
        (left_column, left_column.rect),
        (center, lambda: center.rect().adjusted(0, 0, 0, -window.preview_toolbar.height())),
        (right_column_scroll, right_column_scroll.rect),
        (window.preview_toolbar, window.preview_toolbar.rect),
    )
    # Tab goes from control to control; their keys still scroll these columns.
    for column in (scroll, right_scroll, right_column_scroll):
        column.setFocusPolicy(Qt.NoFocus)
    # Keep the pointer stable while scrolling over editable controls.
    for control in window.findChildren(QWidget):
        control.setCursor(Qt.ArrowCursor)
        if control.focusPolicy() == Qt.WheelFocus:
            control.setFocusPolicy(Qt.StrongFocus)
    window.panels.restore()
    # 6. Paint-only interactions and temporary configuration-choice fades.
    window.button_motion = [
        ButtonMotion(button)
        for button in window.findChildren(QPushButton) + window.findChildren(QCheckBox)
        if not isinstance(button, Switch)  # a switch lights its own track
    ]
    window.configuration_controls = (
        settings_content,
        right_content,
        window.preview_settings,
        window.preview.retry,
        window.preview_options,
        window.experimental_panel,
    )
    window.configuration_fades = []
    for widget in window.configuration_controls:
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(1.0)
        widget.setGraphicsEffect(effect)
        window.configuration_fades.append(effect)
