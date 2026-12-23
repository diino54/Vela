"""Protect the loaded profile's appearance buffer while changing processes or files.

The combo is rolled back before presenting a choice, so Save always targets
its original loaded file. Session identities, not combo indices, survive polls.
Closing the window and loading a newly available file ask the same question.
"""

from dataclasses import dataclass
from pathlib import Path

from . import mangohud
from .settings import explain


def profile_name(path, global_path):
    path, global_path = Path(path).absolute(), Path(global_path).absolute()
    if path == global_path:
        return "Global configuration"
    name = path.stem
    return name[5:] if name.startswith("wine-") else name


def find_identity(combo, identity):
    # QVariant's PyObject comparison can use tuple object identity. Polls create
    # new tuples, so compare the stable (pid, start-time) values in Python.
    return next((i for i in range(combo.count()) if combo.itemData(i) == identity), -1)


def file_stamp(path):
    """Changes whenever the file does; None while there is no file."""
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


def file_look(path):
    """The look a configuration file sets, or None without a readable file."""
    try:
        return mangohud.look_values(path.read_text())
    except (OSError, ValueError):
        return None


@dataclass
class Choice:
    """An open question about unsaved edits; `proceed` runs once they are settled."""

    source: Path
    proceed: object
    target: tuple | None = None  # a session that must still be running by then


class ProfileSwitch:
    def __init__(self, window):
        self.window = window
        self.identity = None
        self.baseline = None
        self.source = None
        self.pending = None
        self.stamp = None
        self.on_disk = None  # the look in the loaded file, as Vela last read it

    def values(self):
        values = self.window.customization_values()
        values.update(
            {key: int(field.isChecked()) for key, field in self.window.metric_controls.items()}
        )
        return values

    def accepted(self, path):
        self.identity = self.window.process.currentData()
        self.source = Path(path).absolute()
        self.baseline = self.values()
        self.remember_file()

    def remember_file(self):
        self.stamp, self.on_disk = file_stamp(self.source), file_look(self.source)

    def adopt(self, path):
        """Continue the unsaved edits on a new file made from the loaded one."""
        self.source = Path(path).absolute()
        self.remember_file()

    def dirty(self):
        return self.baseline is not None and self.values() != self.baseline

    def changed_outside(self):
        """Whether something else saved another look into the loaded file."""
        if self.source is None:
            return False
        stamp = file_stamp(self.source)
        if stamp is None or stamp == self.stamp:
            return False
        look = file_look(self.source)
        if look is None:
            return False
        if look == self.on_disk:  # only the limiter or an unrelated line
            self.stamp = stamp
            return False
        return True

    def restore_selection(self):
        combo = self.window.process
        index = find_identity(combo, self.identity) if self.identity is not None else -1
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)

    def request(self):
        window = self.window
        target = window.process.currentData()
        if self.pending is not None:
            self.restore_selection()
            return False
        if target == self.identity or not self.dirty():
            return True
        self.restore_selection()
        destination = next(
            (window.program_name(item) for item in window.sessions if item.identity == target),
            "Global configuration",
        )

        def switch():
            window.process.blockSignals(True)
            window.process.setCurrentIndex(
                find_identity(window.process, target) if target is not None else -1
            )
            window.process.blockSignals(False)
            window.selection_changed(force=True)

        self.choose(switch, f"Switch to {destination}?", "switch", "switching", target)
        return False

    def request_global(self, value):
        """Offer the same choice before another global configuration is loaded."""
        self.choose(
            lambda: self.window.load_global_config(value),
            f"Load {Path(value).name}?",
            "load",
            "loading",
        )

    def request_close(self):
        self.choose(self.window.finish_closing, "Close Vela?", "close", "closing")

    def choose(self, proceed, question, verb, gerund, target=None):
        window = self.window
        if window.status.actions is not None:
            window.status.hide_immediately(force=True)
        self.pending = Choice(self.source, proceed, target)
        name = profile_name(self.source, window.global_path())
        window.status.show_options(
            "Unsaved changes",
            f"{name} has unsaved appearance changes. {question}",
            (
                (
                    f"Save and {verb}",
                    f"Save the current profile before {gerund}",
                    self.source,
                    lambda: self.resolve(True),
                    True,
                ),
                (
                    f"Discard and {verb}",
                    f"{verb.capitalize()} without saving these changes",
                    None,
                    lambda: self.resolve(False),
                    False,
                ),
            ),
            window.status.dismiss,
        )
        window.message_until = 0
        window.update_configuration_button()

    def resolve(self, save):
        if self.pending is None:
            return
        window, choice = self.window, self.pending
        if choice.target is not None and find_identity(window.process, choice.target) < 0:
            window.status.choice_error(
                "The selected application has exited. Cancel to keep editing."
            )
            return
        if save:
            try:
                self.save(choice.source)
            except (OSError, ValueError, mangohud.ControlError) as error:
                window.status.choice_error("Cannot save: " + explain(error))
                return
        self.pending = None
        window.status.hide_immediately(force=True)
        choice.proceed()

    def save(self, path):
        global_path = self.window.global_path()
        if self.changed_outside():
            raise mangohud.ControlError(
                "this file was changed outside Vela. Cancel, then use Save configuration "
                "to choose which version to keep."
            )
        # A linked global file is the user's own arrangement; a linked game
        # profile may be shared with other games.
        if path != global_path and path.is_symlink():
            raise mangohud.ControlError(
                "The profile is a symlink; the shared file will not be changed."
            )
        mangohud.save_appearance(path, self.values(), template=global_path)
        self.baseline = self.values()
        self.remember_file()

    def cancelled(self):
        if self.pending is not None:
            self.pending = None
            self.restore_selection()
