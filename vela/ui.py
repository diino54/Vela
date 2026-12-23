"""Main-window actions and lifecycle; runnable entry point: python -m vela.ui.

Layout: window_layout.py. Reusable controls: controls.py. Theme: theme.py.
Appearance edits affect the private preview until Save configuration is used.
"""

import os
import signal
import sys
import time
from pathlib import Path

# Foreign Vulkan windows can be embedded by Qt's xcb backend, including on KDE
# Wayland through XWayland. Explicit platform overrides (e.g. tests) are retained.
if os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from PySide6.QtCore import QLocale, QPoint, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication, QColorDialog, QFileDialog, QWidget

from . import default_look, hud_options, layer_order, mangohud
from .animation import FocusRing
from .controls import set_state
from .light import SceneLight
from .profile_switch import ProfileSwitch, profile_name
from .session_scan import SessionScan
from .settings import explain, user_path
from .startup import StartupReveal
from .theme import apply_theme, paint_window_background
from .window_layout import build_window

# Stored as 0-1 by MangoHud, edited as 0-100 %.
PERCENT_KEYS = frozenset(
    (
        "background_alpha",
        "alpha",
        "vela_background_noise",
        "vela_border_alpha",
        "vela_shadow_alpha",
    )
)


def same_font_file(first, second):
    """Compare file identity, including relative paths, symlinks and hard links."""
    if not first or not second:
        return False
    try:
        first, second = user_path(first), user_path(second)
        return first.samefile(second)
    except OSError:
        return first.resolve() == second.resolve()
    except ValueError:
        return False


class Window(QWidget):
    """Own selected game, preview state, configuration actions and shutdown."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Vela")
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "assets/vela.svg")))
        self.setMinimumSize(1060, 600)
        self.resize(1400, 780)
        apply_theme(self)
        self.light = SceneLight(self, self.stage_rect)
        self.light.changed.connect(self.update)
        build_window(self)
        self.setFocus()  # no focus ring on a control before the first Tab
        self.sessions = []
        self.profile_switch = ProfileSwitch(self)
        self.pending = None
        self.closing_confirmed = False
        self.message_until = 0
        self.apply.clicked.connect(lambda: self.write(self.fps.value()))
        self.loading_customization = False
        self.look_before = None  # the look to return to from Vela's default
        self.capsule_demo = 0
        self.global_config_value = self.config_path.text()
        for field in self.appearance_controls.values():
            field.valueChanged.connect(self.apply_customization)
        for checkbox in self.metric_controls.values():
            checkbox.toggled.connect(self.apply_customization)
        for checkbox in self.text_controls.values():
            checkbox.toggled.connect(self.apply_customization)
        for button in self.shortcut_controls.values():
            button.changed.connect(self.apply_customization)
        for control in self.option_controls.values():
            control.changed.connect(self.apply_customization)
        self.disable.clicked.connect(self.disable_limit)
        try:
            self.load_global_preview()
        except (OSError, ValueError, mangohud.ControlError) as error:
            self.report("Cannot load global configuration", error)
        self.selection_changed()
        self.scan = SessionScan(self)
        self.scan.found.connect(self.refresh, Qt.QueuedConnection)
        self.choice_waits = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1500)
        self.refresh()

    def stage_rect(self):
        """Where the picture stands; it is the light source of the window."""
        preview = getattr(self, "preview", None)
        if preview is None:
            return self.rect()
        return QRect(preview.frame.mapTo(self, QPoint()), preview.frame.size())

    def change_preview_background(self, *_):
        mode = self.preview_background.currentData()
        self.preview.set_background(mode)
        self.light.set_scene(mode)
        self.preferences.setValue("preview_background", mode)
        self.update_preview_animation_availability()

    def update_preview_animation_availability(self):
        animated = self.preview_background.currentData() == "frosted"
        self.pause_preview.setEnabled(animated)
        self.pause_preview.setToolTip(
            "Pause the rotating cube."
            if animated
            else "Image backgrounds are static; there is no animation to pause."
        )

    def open_reshade(self):
        self.preview_menu.hide()
        self.reshade_dialog.open()

    def open_hdr(self):
        self.preview_menu.hide()
        self.hdr_dialog.open()

    def open_settings(self):
        self.preview_menu.hide()
        self.settings_dialog.open()

    def restart_scene(self):
        self.preview.stop()
        self.preview.start()

    def toggle_preview_options(self):
        if self.preview_menu.isVisible():
            self.preview_menu.hide()
            return
        self.preview_menu.ensurePolished()
        size = self.preview_menu.sizeHint()
        position = self.preview_options.mapToGlobal(
            QPoint((self.preview_options.width() - size.width()) // 2, -size.height() - 8)
        )
        available = self.screen().availableGeometry()
        position.setX(
            max(available.left(), min(position.x(), available.right() - size.width() + 1))
        )
        position.setY(max(available.top(), position.y()))
        self.preview_options.setChecked(True)
        self.preview_menu.popup(position)

    def paintEvent(self, event):
        paint_window_background(self)

    def report(self, problem, error, seconds=6):
        """Show a failure in plain words; the system's own text is the tooltip."""
        self.status.setText(f"{problem}: {explain(error)}" if problem else explain(error))
        self.status.title.setToolTip(str(error))
        self.message_until = time.monotonic() + seconds

    # Configuration loading, destination selection and explicit persistence.
    def update_config_contents(self):
        path = self.global_path()
        try:
            content = path.read_text()
            self.config_contents.setPlainText(
                content if content.strip() else "# Empty configuration"
            )
        except FileNotFoundError:
            self.config_contents.setPlainText(
                "# This file does not exist yet. Save configuration creates it."
            )
        except (OSError, UnicodeError) as error:
            self.config_contents.setPlainText(f"# Cannot read configuration: {explain(error)}")

    def change_global_config(self):
        """Load the entered path, never dropping unsaved appearance edits."""
        value = self.config_path.text().strip() or str(mangohud.default_config())
        previous = self.global_config_value
        dirty = self.profile_switch.dirty()
        # Enter or focus loss also reports an unchanged path.
        if dirty and value == previous:
            self.config_path.setText(value)
            return
        try:
            path = user_path(value).absolute()
            if path.exists():
                path.read_bytes().decode("utf-8")
        except (OSError, ValueError) as error:
            self.config_path.setText(previous)
            self.report("Cannot load configuration", error)
            return
        if dirty:
            self.config_path.setText(previous)
            self.profile_switch.request_global(value)
            # The choice card belongs to the main window, below this modal.
            self.settings_dialog.dismiss()
            return
        self.load_global_config(value)

    def load_global_config(self, value):
        self.config_path.setText(value)
        self.global_config_value = value
        self.preferences.setValue("global_config", value)
        self.load_global_preview()
        if hasattr(self, "sessions"):
            self.selection_changed()
        self.update_config_contents()

    def configuration_target(self):
        """The file that belongs to the selected program, its own or the global one."""
        own = self.own_config()
        return own if own is not None and own.is_file() else self.selected_config()

    def own_config(self):
        """The selected program's own file, or None if it has only the global one."""
        session = self.selected()
        if session is None or session.pid == self.preview.pid or session.config is None:
            return None
        own = session.config.absolute()
        # MANGOHUD_CONFIGFILE may name the global file itself.
        return None if same_font_file(own, self.global_path()) else own

    def global_path(self):
        value = self.config_path.text().strip() or str(mangohud.default_config())
        return Path(value).expanduser().absolute()

    def edited_file(self):
        """The file Save writes to: unsaved edits stay with the one they came from."""
        path = self.configuration_target()
        return self.preview.global_config if self.profile_switch.dirty() else path

    def update_configuration_button(self):
        path = self.edited_file()
        different = path != self.preview.global_config
        changed = self.configuration_has_changes(path) if not different else False
        self.save_config.setText(
            ("Load game config" if path == self.own_config() else "Load global config")
            if different
            else ("Save configuration" if changed else "No changes to save")
        )
        self.save_config.setEnabled(different or changed)
        # A different file on disk asks for attention before anything can be saved.
        set_state(self.save_config, "attention", different)
        self.save_config.setToolTip(
            f"{'A different configuration is available. Load it into the preview' if different else 'Save appearance and metrics' if changed else 'No changes to save — settings match this file'}:\n{path}"
        )
        choosing = self.status.actions is not None
        self.save_config.setEnabled((different or changed) and not choosing)
        self.save_glow.set_active(changed and not different and not choosing)
        for widget, effect in zip(self.configuration_controls, self.configuration_fades):
            widget.setEnabled(not different and not choosing)
            effect.setOpacity(0.5 if different else 0.7 if choosing else 1.0)
        session = self.selected()
        available = session is not None and not session.reason and not different and not choosing
        self.apply.setEnabled(available)
        self.disable.setEnabled(available)
        self.update_look_button(not different and not choosing)

    def configuration_has_changes(self, path):
        try:
            if not path.exists():
                return True
            content = path.read_text()
            if any(
                button.property("font_path") != mangohud.font_values(content)[key]
                for key, button in self.font_controls.items()
            ):
                return True
            appearance = mangohud.appearance_values(content)
            for key, field in self.appearance_controls.items():
                scale = 100 if key in PERCENT_KEYS else 1
                if field.value() != round(appearance[key] * scale, field.decimals()):
                    return True
            if any(
                button.property("color") != mangohud.color_values(content)[key]
                for key, button in self.color_controls.items()
            ):
                return True
            if any(
                field.isChecked() != mangohud.text_values(content)[key]
                for key, field in self.text_controls.items()
            ):
                return True
            if any(
                button.keys != mangohud.shortcut_values(content)[key]
                for key, button in self.shortcut_controls.items()
            ):
                return True
            saved = hud_options.values(content)
            if any(item.value() != saved[key] for key, item in self.option_controls.items()):
                return True
            return any(
                field.isChecked() != mangohud.metric_values(content)[key]
                for key, field in self.metric_controls.items()
            )
        except (OSError, ValueError):
            return True

    def configuration_action(self):
        try:
            path = self.edited_file()
            if path != self.preview.global_config:
                # Read first so an unreadable profile leaves the preview intact.
                path.read_text()
                if self.selection_changed(force=True):
                    self.status.show_message("Configuration loaded", path)
                    self.message_until = time.monotonic() + 6
            else:
                self.save_configuration()
        except (OSError, ValueError, mangohud.ControlError) as error:
            self.report("Cannot load configuration", error)
        self.update_configuration_button()

    def save_configuration(self, destination=None, expected_identity=None, overwrite=False):
        """Write the look to the loaded file, or to the one chosen for a program."""
        try:
            global_path, loaded = self.global_path(), self.preview.global_config
            session, own = self.selected(), self.own_config()
            if expected_identity is not None and (
                session is None or session.identity != expected_identity
            ):
                self.status.setText("Application changed. Choose where to save again.")
                return
            if loaded not in (global_path, own):
                # The edits belong to a program that is no longer selected.
                destination = path = loaded
            elif own is None or destination == "global":
                path = global_path
            elif destination is None:
                self.choose_save_destination(session, own, global_path)
                return
            else:
                path = own
            if path != global_path and path.is_symlink():
                raise mangohud.ControlError(
                    "The MangoHud profile is a symlink; the shared file will not be changed."
                )
            if path == loaded and not overwrite and self.profile_switch.changed_outside():
                self.choose_version(path, destination, expected_identity)
                return
            appearance = self.customization_values()
            appearance.update(
                {key: int(field.isChecked()) for key, field in self.metric_controls.items()}
            )
            mangohud.save_appearance(path, appearance, template=global_path)
            if path == global_path:
                self.load_global_preview()
                self.update_config_contents()
            else:
                self.load_preview_configuration(path)
            self.look_before = None
            self.profile_switch.accepted(self.preview.global_config)
            self.status.show_message(
                "Game profile saved" if path != global_path else "Global configuration saved", path
            )
            self.status.setToolTip(str(path))
        except (mangohud.ControlError, OSError, ValueError) as error:
            self.report("Cannot save configuration", error)
        self.message_until = time.monotonic() + 10
        self.update_configuration_button()

    def choose_version(self, path, destination, identity):
        """Two versions of one look: neither replaces the other unasked."""
        self.status.show_options(
            "File changed outside Vela",
            f"{path.name} now has another look than the one you started from.",
            (
                (
                    "Keep my version",
                    "Replace the look saved outside Vela",
                    path,
                    lambda: self.save_configuration(destination, identity, overwrite=True),
                    False,
                ),
                (
                    "Load the file",
                    "Discard my unsaved changes",
                    path,
                    self.load_changed_file,
                    False,
                ),
            ),
            self.status.dismiss,
        )
        self.message_until = 0
        self.update_configuration_button()

    def load_changed_file(self):
        """Show the look that something else saved into the loaded file."""
        path = self.preview.global_config
        if self.selection_changed(force=True):
            self.status.show_message("Configuration reloaded", f"{path.name} changed outside Vela")
            self.message_until = time.monotonic() + 6

    def choose_save_destination(self, session, own, global_path):
        identity = session.identity
        self.status.show_choice(
            session.name,
            global_path,
            own,
            lambda: self.save_configuration("global", identity),
            lambda: self.save_configuration("profile", identity),
            self.status.dismiss,
        )
        self.message_until = 0
        self.update_configuration_button()

    def finish_save_choice(self):
        if hasattr(self, "profile_switch"):
            self.profile_switch.cancelled()
        self.message_until = 0
        if hasattr(self, "sessions"):
            self.update_configuration_button()

    # Optional LSFG layer-order integration.
    def show_lsfg_help(self):
        self.status.show_message(
            "How Fix LSFG works",
            "Places MangoHud before LSFG so the limiter and FPS counter use base frames.\n"
            "Click Fix LSFG to enable it, then restart the game.\n"
            "Use the trash icon to remove the fix, then restart the game again.\n"
            "It does not enable frame generation or change the LSFG multiplier.",
            duration=15000,
        )
        self.message_until = time.monotonic() + 15

    def configure_lsfg(self):
        try:
            path = layer_order.configure()
            self.status.setText("LSFG order configured. Restart the game.")
            self.status.setToolTip(str(path))
        except (OSError, ValueError, KeyError) as error:
            self.report("Cannot set up the LSFG fix", error)
        self.update_lsfg_status()
        self.message_until = time.monotonic() + 10

    def remove_lsfg_fix(self):
        try:
            layer_order.remove()
            self.status.setText("LSFG fix removed. Restart the game.")
        except (OSError, ValueError) as error:
            self.report("Cannot remove the LSFG fix", error)
        self.update_lsfg_status()
        self.message_until = time.monotonic() + 10

    def update_lsfg_status(self):
        state, description = layer_order.configuration_status()
        self.fix_lsfg.setText(
            {
                "missing": "Fix LSFG",
                "enabled": "LSFG fix enabled",
                "invalid": "Repair LSFG fix",
                "foreign": "LSFG config in use",
                "unreadable": "LSFG config damaged",
            }[state]
        )
        self.fix_lsfg.setEnabled(state in ("missing", "invalid"))
        self.fix_lsfg.setToolTip(description)
        self.remove_lsfg.setVisible(state == "enabled")

    def open_configuration_directory(self):
        path = self.global_path().parent
        if not path.is_dir():
            self.status.setText("Configuration directory does not exist.")
            self.message_until = time.monotonic() + 6
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.status.setText("Could not open the configuration directory.")
            self.message_until = time.monotonic() + 6

    def choose_global_config(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Global MangoHud configuration",
            str(self.global_path()),
            "Configuration files (*.conf);;All files (*)",
        )
        if path:
            self.config_path.setText(path)
            self.change_global_config()

    # Preview lifecycle and selected-process synchronization.
    def load_global_preview(self):
        self.load_preview_configuration(self.global_path())

    def load_preview_configuration(self, path):
        content = path.read_bytes() if path.exists() else default_look.content().encode()
        _, _, visible = mangohud.values_from_content(content.decode("utf-8"))
        self.preview.set_global_config(path, content=content)
        self.show_hud.blockSignals(True)
        self.show_hud.setChecked(visible)
        self.show_hud.blockSignals(False)
        self.update_preview_source(path)

    def update_preview_source(self, path):
        name = "Vela default, not saved"
        if path.exists():
            name = profile_name(path, self.global_path())
        self.preview_source.full_text = f"Preview - {name}"
        self.preview_source.setToolTip(str(path))
        self.preview_source.setText(
            self.preview_source.fontMetrics().elidedText(
                self.preview_source.full_text, Qt.ElideMiddle, self.preview_source.width()
            )
        )

    def focusNextPrevChild(self, forward):
        # Every Tab step inside the window, including modals, passes through here.
        return FocusRing.follow(self, super().focusNextPrevChild(forward))

    def finish_closing(self):
        self.closing_confirmed = True
        self.close()

    def ask_before_closing(self):
        """Keep the window for a question about unsaved edits; False if there is none."""
        if self.closing_confirmed:
            return False
        editing = self.reshade_dialog.unsaved()
        if not editing and not self.profile_switch.dirty():
            return False
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if editing:
            self.reshade_dialog.ask_before_leaving(self.close)
            return True
        for dialog in self.findChildren(QWidget, "fontCatalog", Qt.FindDirectChildrenOnly):
            dialog.dismiss()  # the card belongs to the main window, below a modal
        self.profile_switch.request_close()
        return True

    def closeEvent(self, event):
        if self.reshade_dialog.busy():
            event.ignore()
            self.reshade_dialog.open()
            self.reshade_dialog.show_error(
                "Wait for the ReShade operation to finish before closing Vela."
            )
            return
        if self.ask_before_closing():
            event.ignore()
            return
        size = (
            self.normalGeometry().size()
            if self.isMaximized() or self.isFullScreen()
            else self.size()
        )
        self.preferences.setValue("window_width", max(self.minimumWidth(), size.width()))
        self.preferences.setValue("window_height", max(self.minimumHeight(), size.height()))
        self.preferences.sync()
        self.timer.stop()
        self.scan.wait()
        self.status.motion.stop()
        self.status.expiry.stop()
        self.status.hide()
        self.hdr_dialog.stop()
        self.preview.shutdown()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.status.actions is not None:
            self.status.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def selected(self):
        identity = self.process.currentData()
        return next((session for session in self.sessions if session.identity == identity), None)

    def selected_config(self):
        global_path = self.global_path()
        session = self.selected()
        if session is None or session.pid == self.preview.pid:
            return global_path
        return mangohud.profile_config(session, global_path) or global_path

    def selection_changed(self, _index=None, *, force=False):
        """Load the selected program's look; False if it could not be loaded."""
        if not hasattr(self, "sessions"):
            return False
        if not force and not self.profile_switch.request():
            return False
        if self.status.actions is not None:
            self.status.dismiss()
        self.pending = None
        self.message_until = 0
        self.loading_customization = True
        try:
            path = self.configuration_target()
            # A first start has nothing to load: offer Vela's look, still unsaved.
            content = path.read_text() if path.exists() else default_look.content()
            fps, method, _ = mangohud.config_values(path)
            self.look_before = None
            self.show_look(content)
            self.fps.setValue(fps if 0 <= fps <= 1000 else 0)
            self.method.setCurrentIndex(1 if method == "late" else 0)
            self.load_preview_configuration(path)
            self.profile_switch.accepted(path)
            return True
        except (OSError, ValueError, mangohud.ControlError) as error:
            self.profile_switch.restore_selection()
            self.report("Cannot load application configuration", error)
            return False
        finally:
            self.loading_customization = False
            self.update_configuration_button()

    def show_look(self, content):
        """Put a configuration's look into the controls; the caller guards signals."""
        for key, value in mangohud.font_values(content).items():
            self.set_customization_font(key, value)
        for key, enabled in mangohud.metric_values(content).items():
            self.metric_controls[key].setChecked(enabled)
        for key, color in mangohud.color_values(content).items():
            self.set_customization_color(key, color)
        for key, enabled in mangohud.text_values(content).items():
            self.text_controls[key].setChecked(enabled)
        for key, keys in mangohud.shortcut_values(content).items():
            self.set_customization_shortcut(key, keys)
        for key, value in hud_options.values(content).items():
            self.option_controls[key].set_value(value)
        appearance = mangohud.appearance_values(content)
        for key, field in self.appearance_controls.items():
            value = appearance[key] * (100 if key in PERCENT_KEYS else 1)
            decimals = min(3, len(str(value).partition(".")[2].rstrip("0")))
            field.setDecimals(max(field.decimals(), decimals))
            field.setRange(min(field.minimum(), value), max(field.maximum(), value))
            field.setValue(value)

    def toggle_default_look(self):
        """Show Vela's look in the preview, then the edited one again; saves nothing."""
        before = None if self.look_before else self.profile_switch.values()
        # Position, shortcuts, logs and the like are not part of a look.
        kept = {
            key: control.value()
            for key, control in self.option_controls.items()
            if not hud_options.OPTIONS[key].look
        }
        content = (
            mangohud.managed_content(default_look.content(), 0, "early", True, kept)
            if before
            else mangohud.managed_content("", 0, "early", True, self.look_before)
        )
        self.loading_customization = True
        try:
            self.show_look(content)
        finally:
            self.loading_customization = False
        self.apply_customization()
        self.look_before = before
        self.update_configuration_button()

    def update_look_button(self, available):
        shown = self.look_before is not None
        default = not shown and self.shows_default_look()
        self.look_button.setChecked(shown)
        self.look_button.setEnabled(available and not default)
        name, tip = (
            "Show Vela's default look",
            (
                "Try Vela's default look in the preview. Click again to return to yours; "
                "only Save configuration keeps it."
            ),
        )
        if shown:
            name = "Return to your look"
            tip = "Showing Vela's default look. Click to return to yours, or save to keep this one."
        elif default:
            tip = "This is Vela's default look."
        self.look_button.setAccessibleName(name)
        self.look_button.setToolTip(tip)

    def shows_default_look(self):
        current, default = (
            self.profile_switch.values(),
            mangohud.look_values(default_look.content()),
        )
        return all(
            abs(value - default[key]) < 1e-6
            if isinstance(default[key], (int, float))
            else value == default[key]
            for key, value in current.items()
            if key not in hud_options.OPTIONS or hud_options.OPTIONS[key].look
        )

    # Appearance actions: update preview first; save only on request.
    def set_customization_color(self, key, value):
        self.color_controls[key].set_color(value)

    def choose_customization_color(self, key):
        button = self.color_controls[key]
        color = QColorDialog.getColor(
            QColor("#" + button.property("color")), self, button.accessibleName()
        )
        if color.isValid():
            self.set_customization_color(key, color.name()[1:].upper())
            self.apply_customization()

    def customization_values(self):
        values = {
            key: field.value() / (100 if key in PERCENT_KEYS else 1)
            for key, field in self.appearance_controls.items()
        }
        values.update(
            {key: button.property("color") for key, button in self.color_controls.items()}
        )
        values.update({key: int(field.isChecked()) for key, field in self.text_controls.items()})
        values.update({key: button.keys for key, button in self.shortcut_controls.items()})
        values.update(
            {key: button.property("font_path") for key, button in self.font_controls.items()}
        )
        values.update({key: item.value() for key, item in self.option_controls.items()})
        return values

    def set_customization_shortcut(self, key, keys, apply=False):
        button = self.shortcut_controls[key]
        if button.keys == keys and not button.recording:
            return
        button.set_keys(keys)
        if apply:
            self.apply_customization()

    def set_customization_font(self, key, path):
        if key == "font_file_text" and same_font_file(
            path, self.font_controls["font_file"].property("font_path")
        ):
            path = ""  # An empty override means inherit the main font in MangoHud.
        button = self.font_controls[key]
        button.setProperty("font_path", path)
        label = (
            Path(path).name
            if path
            else ("Default font" if key == "font_file" else "Same as main font")
        )
        button.set_name(label)
        hint = "Choose a TTF/OTF file."
        button.setToolTip(
            (path or label) + "\n" + hint + " Use Restart preview if the font does not refresh."
        )
        found = not path or Path(path).is_file()
        self.font_notices[key].setHidden(found)
        additional = self.font_controls.get("font_file_text")
        if (
            key == "font_file"
            and additional is not None
            and same_font_file(path, additional.property("font_path"))
        ):
            self.set_customization_font("font_file_text", "")

    def open_font_catalog(self, key):
        from .font_catalog import FontCatalog

        if not hasattr(self, "font_catalog"):
            self.font_catalog = FontCatalog(self, self.use_catalog_font)
        self.font_catalog.open(key)

    def use_catalog_font(self, key, path):
        self.set_customization_font(key, path)
        self.apply_customization()

    def browse_customization_font(self, key):
        current = self.font_controls[key].property("font_path")
        if key == "font_file_text" and not current:
            current = self.font_controls["font_file"].property("font_path")
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Choose font",
            current or str(Path.home() / ".local/share/fonts"),
            "Fonts (*.ttf *.otf *.TTF *.OTF)",
        )
        if not filename:
            return
        path = Path(filename).expanduser().absolute()
        try:
            if path.suffix.lower() not in (".ttf", ".otf") or not path.is_file():
                raise ValueError("Choose an existing TTF or OTF font file.")
            mangohud.managed_content("", 0, "early", True, {key: str(path)})
            font_id = QFontDatabase.addApplicationFont(str(path))
            if font_id < 0:
                raise ValueError("This file could not be loaded as a font.")
            QFontDatabase.removeApplicationFont(font_id)
            self.set_customization_font(key, str(path))
            self.apply_customization()
        except (OSError, ValueError, mangohud.ControlError) as error:
            self.report("Cannot use font", error)

    def reset_customization_font(self, key):
        self.set_customization_font(key, "")
        self.apply_customization()

    def show_capsule_event(self):
        # Each new counter value plays the next event badge in the preview only:
        # customization_values() (used by every save) never contains it, and the
        # next ordinary edit drops it again.
        self.capsule_demo += 1
        self.apply_customization(demo=self.capsule_demo)

    def apply_customization(self, *_, demo=0):
        if self.loading_customization:
            return
        if not demo:
            self.look_before = None  # an edit starts from what is shown now
        try:
            options = self.customization_values()
            options.update(
                {key: int(field.isChecked()) for key, field in self.metric_controls.items()}
            )
            if demo:
                options["vela_capsule_demo"] = demo
            # Only the private preview changes until Save configuration is used.
            self.preview.appearance = options
            self.preview.update_options(*self.preview.options)
        except (mangohud.ControlError, OSError, ValueError) as error:
            self.report("", error)
        finally:
            self.update_configuration_button()

    # Live FPS limiter updates and process polling.
    def disable_limit(self):
        self.fps.setValue(0)
        self.write(0)

    def write(self, fps):
        session = self.selected()
        if session is None:
            return
        try:
            own = self.own_config()
            created = own is not None and not own.exists()
            _, _, saved_hud = mangohud.config_values(self.selected_config())
            target = mangohud.apply(
                session,
                fps,
                self.method.currentData(),
                saved_hud,
                global_config=str(self.global_path()),
            )
            if created:
                self.follow_new_profile(target)
            self.preview.update_options(fps, self.method.currentData(), self.show_hud.isChecked())
            self.pending = (
                session.identity,
                target,
                fps,
                self.method.currentData(),
                time.monotonic(),
            )
            self.status.setText("Applying settings…")
            self.message_until = 0
        except (mangohud.ControlError, OSError, ValueError) as error:
            self.report("Cannot apply the limit", error)

    def follow_new_profile(self, path):
        """The first limit gave the game a copy of the loaded file; edit that copy."""
        loaded = self.preview.global_config
        if loaded.exists() and not self.profile_switch.dirty():
            self.selection_changed(force=True)
            return
        # Unsaved edits, or Vela's look on a first start, stay in the editor.
        self.preview.global_config = path.absolute()
        self.update_preview_source(path)
        self.profile_switch.adopt(path)

    def show_limiter_notice(self, reason):
        notice = self.limiter_notice
        notice.setText(reason)
        notice.setVisible(bool(reason))
        width = self.process.width()
        self.panels.set_extra_height("limiter", notice.heightForWidth(width) if reason else 0)

    def poll(self):
        """Look for programs in the background; refresh() receives the result."""
        if not self.isMinimized() and not self.scan.isRunning():
            self.scan.start()

    def preferred_index(self):
        """The first program that can be controlled; Vela's own scene comes last."""
        for index, session in enumerate(self.sessions):
            if not session.reason and session.pid != self.preview.pid:
                return index
        scene = (i for i, item in enumerate(self.sessions) if item.pid == self.preview.pid)
        return next(scene, 0)

    def program_name(self, session):
        return "3D scene (preview)" if session.pid == self.preview.pid else session.name

    def refresh(self, sessions=None):
        if self.preview.closed:  # a scan that ended while the window was closing
            return
        self.update_lsfg_status()
        identity, own_before = self.process.currentData(), self.own_config()
        self.sessions = mangohud.discover() if sessions is None else sessions
        entries = [
            (
                f"{self.program_name(session)} · PID {session.pid}",
                session.identity,
            )
            for session in self.sessions
        ]
        old = [
            (self.process.itemText(i), self.process.itemData(i))
            for i in range(self.process.count())
        ]
        resume = (
            self.choice_waits
            and not self.profile_switch.dirty()
            and self.status.actions is None
            and time.monotonic() >= self.message_until
        )
        if old != entries or resume:
            self.process.blockSignals(True)
            self.process.clear()
            for label, identity_key in entries:
                self.process.addItem(label, identity_key)
            index = next(
                (i for i, session in enumerate(self.sessions) if session.identity == identity),
                None,
            )
            # Unsaved edits stay with their file. Nobody asked to switch, so
            # choose no other program until they are saved or the user picks one.
            self.choice_waits = index is None and self.profile_switch.dirty()
            if index is None:
                index = -1 if self.choice_waits else self.preferred_index()
            self.process.setCurrentIndex(index)
            self.process.blockSignals(False)
            if not self.choice_waits and self.process.currentData() != identity:
                self.selection_changed()
        session = self.selected()
        # A game picked while it starts has not opened its own file yet.
        own = self.own_config()
        if (
            own is not None
            and own_before is None
            and own != self.preview.global_config
            and self.status.actions is None
            and not self.profile_switch.dirty()
        ):
            self.selection_changed(force=True)
        reason = session.reason if session else ""
        self.process.setToolTip(reason or self.process.currentText())
        self.show_limiter_notice(reason)
        if (
            self.status.actions is None
            and self.profile_switch.source == self.configuration_target()
            and not self.profile_switch.dirty()
            and self.profile_switch.changed_outside()
        ):
            self.load_changed_file()
        self.update_configuration_button()
        if self.status.actions is not None or time.monotonic() < self.message_until:
            return
        if self.pending and session and not session.reason:
            selected, target, fps, method, started = self.pending
            if session.identity != selected:
                self.pending = None
            elif session.watched == target:
                limit = f"{fps:g} FPS" if fps else "Unlimited FPS"
                pacing = "Early · smooth pacing" if method == "early" else "Late · low latency"
                self.status.show_message("Applied successfully", f"{limit} · {pacing}")
                self.pending = None
                self.message_until = time.monotonic() + 5
            elif time.monotonic() - started > 3:
                self.status.setText("MangoHud did not switch profiles. Limit unconfirmed.")
                self.pending = None
                self.message_until = time.monotonic() + 6


def main():
    QLocale.setDefault(QLocale(QLocale.English, QLocale.UnitedStates))
    app = QApplication(sys.argv)
    app.setApplicationName("Vela")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets/vela.svg")))
    app.setDesktopFileName("vela")
    window = Window()
    app.aboutToQuit.connect(window.preview.shutdown)

    def terminate(*_):
        window.closing_confirmed = True  # nobody is left to answer a question
        app.quit()

    signal.signal(signal.SIGTERM, terminate)
    StartupReveal(window, window.entrance_columns)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
