"""ReShade page construction; actions and mutable state stay in the dialog."""

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import reshade
from .controls import NoWheelComboBox, SettingsScroll
from .icons import INK, line_icon, line_pixmap
from .layout_helpers import icon_button
from .reshade_editor import ReShadeEditor
from .reshade_flow import Page
from .reshade_widgets import OptionTile, StepNumber, form_card, meta_label, section_label
from .theme import TOKENS

REVIEW_HINT = "Check your choices. Existing mods and configuration files are never overwritten."
READY_HINT = "Three steps left. Vela does not change Steam settings automatically."


class ReShadePages:
    """Widget-only builders shared by the ReShade dialog coordinator."""

    def page(self, title, hint):
        """Add a scrolling page; the dialog header shows its title and hint."""
        scroll = SettingsScroll()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Edge fades mark hidden content, as in the main window's columns.
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("settingsContent")
        scroll.setWidget(body)
        body.setAutoFillBackground(False)
        content = QVBoxLayout(body)
        # Side room keeps validation halos from being clipped by the viewport.
        content.setContentsMargins(12, 4, 12, 12)
        content.setSpacing(12)
        self.page_texts.append((title, hint))
        self.stack.addWidget(scroll)
        self.pages.append(content)
        return content

    def path_row(self, layout, field, callback):
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(field, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(callback)
        row.addWidget(browse)
        layout.addLayout(row)

    def game_page(self):
        content = self.page(
            "Choose your game",
            "Select the game’s Windows executable, not a launcher. Unreal Engine games keep it in Binaries/Win64.",
        )
        card, group = form_card("Steam library")
        content.addWidget(card)
        self.games = NoWheelComboBox()
        self.games.setAccessibleName("Installed Steam games")
        self.games.addItem("Browse a game executable manually", None)
        self.games.currentIndexChanged.connect(self.select_game)
        group.addWidget(self.games)
        self.library_status = meta_label("Steam libraries are scanned when this panel opens.")
        group.addWidget(self.library_status)
        card, group = form_card("Game executable")
        content.addWidget(card)
        self.executable = QLineEdit()
        self.executable.setPlaceholderText("Select a game executable…")
        self.executable.setAccessibleName("ReShade game executable")
        self.path_row(group, self.executable, self.choose_executable)
        self.executable.textChanged.connect(self.inspect_executable)
        self.detected = meta_label("Choose a game to detect its architecture.")
        group.addWidget(self.detected)
        self.api_card, group = form_card()
        self.api_heading = section_label("Rendering API")
        group.addWidget(self.api_heading)
        content.addWidget(self.api_card)
        self.api = NoWheelComboBox()
        self.api.setAccessibleName("Rendering API")
        for label, hook in reshade.APIS.items():
            self.api.addItem(label, hook)
        group.addWidget(self.api)
        self.api_hint = meta_label(
            "Choose the game’s own DirectX version, even when DXVK or VKD3D translates it. Native Linux games and Windows Vulkan are not supported."
        )
        group.addWidget(self.api_hint)
        self.remove = QPushButton("Remove ReShade installation…")
        self.remove.clicked.connect(self.review_removal)
        self.remove.hide()
        content.addStretch()

    def option_row(self, layout, options):
        """Lay out equal tiles side by side; the checkboxes stay the state."""
        row = QHBoxLayout()
        row.setSpacing(12)
        fields = []
        for text, description in options:
            tile = OptionTile(text, description)
            if len(options) == 1:
                # A lone tile spans the panel: one line of text, no spare height.
                tile.description.setWordWrap(False)
                tile.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            row.addWidget(tile, 1)
            fields.append(tile.checkbox)
        layout.addLayout(row)
        return fields

    def effects_page(self):
        content = self.page(
            "Choose effects",
            "Effects stay disabled until you select them in the ReShade in-game menu.",
        )
        card, group = form_card("Add-ons")
        content.addWidget(card)
        row = QHBoxLayout()
        row.setSpacing(16)
        details = QVBoxLayout()
        details.setSpacing(4)
        self.addon_names = QLabel()
        self.addon_names.setTextFormat(Qt.PlainText)
        self.addon_names.setWordWrap(True)
        details.addWidget(self.addon_names)
        self.addon_totals = meta_label()
        details.addWidget(self.addon_totals)
        row.addLayout(details, 1)
        self.browse_addons = QPushButton("Browse add-ons…")
        self.browse_addons.setMinimumWidth(140)
        self.browse_addons.clicked.connect(self.open_catalog)
        row.addWidget(self.browse_addons, alignment=Qt.AlignVCenter)
        group.addLayout(row)
        content.addSpacing(6)
        content.addWidget(section_label("Interface"))
        (self.vela_ui,) = self.option_row(
            content,
            (
                (
                    "Vela theme",
                    "Charcoal, white and blue colors for the ReShade menu. All other options keep ReShade’s defaults.",
                ),
            ),
        )
        self.vela_ui.setChecked(True)
        content.addSpacing(6)
        card, group = form_card("Preset (optional)")
        content.addWidget(card)
        self.preset = QLineEdit()
        self.preset.setPlaceholderText("Start clean, or import an existing .ini")
        self.preset.setAccessibleName("ReShade preset")
        self.path_row(group, self.preset, self.choose_preset)
        group.addWidget(
            meta_label(
                "A preset may need more shaders or textures than the add-ons above. Those are not installed automatically."
            )
        )
        content.addStretch()

    def confirmation_option(self, text, name):
        field = QCheckBox(text)
        field.setObjectName(name)
        field.setProperty("confirmation", True)
        field.setMinimumHeight(54)
        return field

    def review_page(self):
        content = self.page(
            "Ready to install",
            REVIEW_HINT,
        )
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.summary.setObjectName("reviewSummary")
        content.addWidget(self.summary)
        self.complete_removal = self.confirmation_option(
            "Delete everything, including modified presets and shaders", "reshadeRemovalScope"
        )
        self.complete_removal.hide()
        self.complete_removal.toggled.connect(self.update_removal_review)
        content.addWidget(self.complete_removal)
        self.removal_files = QPlainTextEdit()
        self.removal_files.setReadOnly(True)
        self.removal_files.setMaximumHeight(140)
        self.removal_files.setObjectName("code")
        self.removal_files.hide()
        content.addWidget(self.removal_files)
        self.confirm = self.confirmation_option(
            "The game is closed and this is the correct executable.", "reshadeConfirm"
        )
        content.addWidget(self.confirm)
        self.review_tiles = QVBoxLayout()
        self.review_tiles.setContentsMargins(0, 0, 0, 0)
        content.insertLayout(0, self.review_tiles)
        content.addStretch()

    def install_page(self):
        content = self.page(
            "Installing ReShade",
            "Keep Vela open until this finishes. You can close this panel; the work continues in the background.",
        )
        self.install_progress = QProgressBar()
        self.install_progress.setRange(0, 0)
        self.install_progress.setFixedHeight(6)
        self.install_progress.setTextVisible(False)
        content.addWidget(self.install_progress)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(150)
        self.log.setObjectName("code")
        content.addWidget(self.log, 1)

    def ready_page(self):
        content = self.page(
            "ReShade is installed",
            READY_HINT,
        )
        self.ready_steps, steps = form_card()
        steps.setSpacing(14)
        content.addWidget(self.ready_steps)

        def step(number, text):
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(StepNumber(number), alignment=Qt.AlignTop)
            column = QVBoxLayout()
            column.setSpacing(8)
            label = QLabel(text)
            label.setWordWrap(True)
            label.setMinimumHeight(24)
            column.addWidget(label)
            row.addLayout(column, 1)
            steps.addLayout(row)
            return column

        column = step(1, "Copy the launch options")
        self.command = QPlainTextEdit()
        self.command.setReadOnly(True)
        self.command.setFixedHeight(40)
        self.command.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.command.setAccessibleName("Steam launch options")
        self.command.setObjectName("launchOptions")
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.command, 1)
        self.copy_launch = copy = QPushButton("Copy")
        copy.setAccessibleName("Copy launch options")
        copy.setFixedHeight(40)
        copy.setMinimumWidth(72)
        copy.clicked.connect(self.copy_command)
        row.addWidget(copy)
        column.addLayout(row)
        step(2, "In Steam, open the game’s Properties and paste them into Launch Options")
        step(3, "Start the game and press Home to open ReShade")
        self.ready_detail = QLabel()
        self.ready_detail.setWordWrap(True)
        content.addWidget(self.ready_detail)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.game_directory = directory = QPushButton("Open game directory")
        directory.clicked.connect(self.open_directory)
        row.addWidget(directory)
        self.another_game = another = QPushButton("Set up another game")
        another.clicked.connect(lambda: self.go(Page.HOME))
        row.addWidget(another)
        row.addStretch()
        content.addLayout(row)
        content.addStretch()

    def entry_pages(self):
        content = self.page(
            "ReShade", "Install ReShade for a game, or manage an existing installation."
        )
        row = QHBoxLayout()
        row.setSpacing(12)
        for mode, title, description, icon in (
            ("install", "Install", "Set up ReShade for a game", "download"),
            ("configure", "Configure", "Manage an existing installation", "sliders"),
        ):
            button = QPushButton()
            button.setObjectName("entryTile")
            button.hover_radius = 13
            button.setAccessibleName(title)
            button.setAccessibleDescription(description)
            tile = QVBoxLayout(button)
            tile.setContentsMargins(20, 20, 20, 18)
            tile.setSpacing(4)
            symbol = QLabel()
            symbol.setPixmap(line_pixmap(icon, 28, INK))
            caption = QLabel(title)
            caption.setObjectName("entryTitle")
            detail = QLabel(description)
            detail.setObjectName("fontMeta")
            detail.setWordWrap(True)
            tile.addWidget(symbol)
            tile.addStretch()
            tile.addWidget(caption)
            tile.addWidget(detail)
            for label in (symbol, caption, detail):
                label.setAttribute(Qt.WA_TransparentForMouseEvents)
            button.clicked.connect(lambda _=False, choice=mode: self.choose_mode(choice))
            setattr(self, mode + "_choice", button)
            row.addWidget(button, 1)
        content.addLayout(row)
        source = QPushButton("ReShade website")
        source.setIcon(line_icon("external", 14, TOKENS["LINK"]))
        source.setIconSize(QSize(14, 14))
        source.setLayoutDirection(Qt.RightToLeft)
        source.setObjectName("fontSource")
        source.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(reshade.HOME)))
        content.addWidget(source, alignment=Qt.AlignRight)
        content.addStretch()
        content = self.page(
            "Configure ReShade", "Edit values, then save. Restart the game to apply them."
        )
        self.game_card = QFrame()
        self.game_card.setObjectName("reshadeGameCard")
        game = QHBoxLayout(self.game_card)
        game.setContentsMargins(16, 16, 16, 16)
        game.setSpacing(12)
        symbol = QLabel()
        symbol.setPixmap(line_pixmap("game", 24, INK))
        game.addWidget(symbol, alignment=Qt.AlignTop)
        details = QVBoxLayout()
        details.setSpacing(6)
        self.game_title = QLabel()
        self.game_title.setTextFormat(Qt.PlainText)
        self.game_title.setWordWrap(True)
        self.game_title.setObjectName("entryTitle")
        details.addWidget(self.game_title)
        self.configure_info = QLabel()
        self.configure_info.setWordWrap(True)
        self.configure_info.setObjectName("fontMeta")
        self.configure_info.setTextFormat(Qt.PlainText)
        details.addWidget(self.configure_info)
        game.addLayout(details, 1)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        directory = icon_button(
            "folder", 18, "Open game directory", "Open game directory", 34, quiet=True
        )
        directory.clicked.connect(self.open_directory)
        actions.addWidget(directory)
        self.open_ini = icon_button("edit", 18, "Open ReShade.ini", "Open ReShade.ini", 34, True)
        self.open_ini.clicked.connect(self.open_configuration)
        actions.addWidget(self.open_ini)
        self.remove.setObjectName("quiet")
        self.remove.setText("")
        self.remove.setIcon(line_icon("trash", 18))
        self.remove.setIconSize(QSize(18, 18))
        self.remove.setFixedSize(34, 34)
        self.remove.setToolTip("Remove ReShade installation")
        self.remove.setAccessibleName("Remove ReShade installation")
        actions.addWidget(self.remove)
        game.addLayout(actions)
        content.addWidget(self.game_card)
        self.editor_status = QLabel()
        self.editor_status.setWordWrap(True)
        self.editor_status.setObjectName("fontMeta")
        content.addWidget(self.editor_status)
        self.editor = ReShadeEditor()
        self.editor.dirtyChanged.connect(self.sync_action)
        content.addWidget(self.editor)
        content.addStretch()
