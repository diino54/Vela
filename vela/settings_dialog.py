"""Application settings modal; retains Window's configuration action handlers."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from . import mangohud
from .controls import PathEdit
from .layout_helpers import icon_button, modal_header
from .modal import FrostedModal
from .settings import user_path


class SettingsDialog(FrostedModal):
    limits = (780, 620)

    def __init__(self, owner):
        super().__init__(owner)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(8)
        modal_header(
            layout,
            "Settings",
            self.dismiss,
            "Choose the global configuration used by Vela and inspect its contents. "
            "Appearance changes are saved with Save configuration in the main window.",
        )
        layout.addSpacing(12)
        owner.config_path = PathEdit(self.saved_path(owner.preferences))
        owner.config_path.setAccessibleName("Global MangoHud configuration")
        owner.config_path.setToolTip(
            "Preview inherits this file; changing this path loads it into the preview."
        )
        layout.addWidget(QLabel("Global MangoHud file"))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(owner.config_path, 1)
        owner.browse_config = QPushButton("Browse…")
        owner.browse_config.setAccessibleName("Choose MangoHud configuration")
        row.addWidget(owner.browse_config)
        owner.open_config_directory = icon_button(
            "folder", 18, "Open directory", "Open the configuration directory"
        )
        owner.open_config_directory.clicked.connect(owner.open_configuration_directory)
        row.addWidget(owner.open_config_directory)
        layout.addLayout(row)
        layout.addSpacing(12)
        layout.addWidget(QLabel("File contents"))
        owner.config_contents = QPlainTextEdit()
        owner.config_contents.setObjectName("code")
        owner.config_contents.setReadOnly(True)
        owner.config_contents.setAccessibleName("Global configuration contents")
        owner.config_contents.setMinimumHeight(180)
        layout.addWidget(owner.config_contents, 1)
        owner.config_path.editingFinished.connect(owner.change_global_config)
        owner.browse_config.clicked.connect(owner.choose_global_config)

    @staticmethod
    def saved_path(preferences):
        """The remembered file, or MangoHud's own place if that is unusable."""
        saved = str(preferences.value("global_config", "") or "").strip()
        try:
            user_path(saved or "/")
        except ValueError:
            saved = ""
        return saved or str(mangohud.default_config())

    def open(self):
        self.parentWidget().update_config_contents()
        super().open()
