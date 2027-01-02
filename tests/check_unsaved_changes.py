"""Unsaved looks survive closing, a new game profile, an exited game and outside edits."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from vela import mangohud
from vela.preview import Preview
from vela.ui import Window

app = QApplication([])
games = []


def font_size(path):
    return mangohud.appearance_values(path.read_text())["font_size"]


def limit_line(path):
    # MangoHud uses the last line of an option; the block Vela writes ends the file.
    lines = path.read_text().splitlines()
    return [line for line in lines if line.startswith("fps_limit=")][-1]


with (
    tempfile.TemporaryDirectory() as temp,
    patch.object(Preview, "start"),
    patch.object(mangohud, "discover", lambda: list(games)),
    patch.object(mangohud, "inspect", lambda pid: next(g for g in games if g.pid == pid)),
):
    d = Path(temp)
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, temp)
    os.environ.update(XDG_CONFIG_HOME=temp, XDG_DATA_HOME=temp, XDG_CACHE_HOME=temp)
    folder = d / "MangoHud"
    folder.mkdir()
    shared = folder / "MangoHud.conf"
    windows = []

    def session(pid, name, watched=None, explicit=False, reason=""):
        return mangohud.Session(pid, str(pid), name, folder, watched, explicit, reason)

    def fresh(text="font_size=22\n", *running):
        """A new window over new files; the previous one closes without a question."""
        if windows:
            windows[-1].closing_confirmed = True
            windows[-1].close()
        for path in folder.iterdir():
            path.unlink()
        if text is not None:
            shared.write_text(text)
        games[:] = running
        window = Window()
        window.timer.stop()
        window.show()
        window.refresh()
        QTest.qWait(30)
        windows.append(window)
        return window

    def edit(window, value):
        window.appearance_controls["font_size"].setValue(value)
        app.processEvents()

    def shown(window):
        return window.appearance_controls["font_size"].value()

    def answer(window, label):
        buttons = window.status.actions.findChildren(type(window.save_config))
        button = next(item for item in buttons if item.accessibleName().startswith(label))
        button.click()
        QTest.qWait(30)

    # Closing: untouched windows close, edited ones ask first.
    w = fresh(None)
    assert not w.profile_switch.dirty() and w.close(), "Vela's untouched default look asked"
    w = fresh()
    edit(w, 30)
    assert not w.close() and w.isVisible() and w.status.actions is not None
    w.status.dismiss()
    QTest.qWait(500)
    assert w.profile_switch.pending is None and shown(w) == 30 and font_size(shared) == 22
    assert not w.close()
    w.profile_switch.resolve(True)
    assert not w.isVisible() and font_size(shared) == 30
    w = fresh()
    edit(w, 30)
    w.close()
    w.profile_switch.resolve(False)
    assert not w.isVisible() and font_size(shared) == 22
    w = fresh()
    edit(w, 30)
    w.open_settings()
    QTest.qWait(450)
    assert not w.close() and w.status.actions is not None
    QTest.qWait(450)
    assert not w.settings_dialog.isVisible(), "the question stayed below a modal"

    # Limiter: the first Apply copies the global file, the edits follow the copy.
    game = session(301, "Game.exe", shared)
    w = fresh("font_size=22\n", game)
    assert w.selected() is not None and w.preview.global_config == shared
    edit(w, 31)
    w.write(60)
    assert game.profile.is_file() and limit_line(game.profile) == "fps_limit=60"
    assert w.preview.global_config == game.profile and shown(w) == 31 and w.profile_switch.dirty()
    assert font_size(shared) == 22 and "fps_limit=60" not in shared.read_text()
    w.save_configuration("profile", game.identity)
    assert font_size(game.profile) == 31 and font_size(shared) == 22
    w = fresh("font_size=22\n", game)
    w.write(60)
    assert w.preview.global_config == game.profile and not w.profile_switch.dirty()
    assert not w.profile_switch.changed_outside()

    # A limit changes only the limiter: the preview keeps the look beside it, also
    # Vela's proposed one on a first start, which no file holds yet.
    for text, size in ((None, None), ("font_size=22\n", None), ("font_size=22\n", 32)):
        w = fresh(text)
        with patch.object(Preview, "pid", 305):
            games[:] = [session(305, "python3", w.preview.config, True)]
            w.refresh()
            if size is not None:
                edit(w, size)
            before = mangohud.look_values(w.preview.config.read_text())
            assert w.apply.isEnabled() and before["font_size"] == shown(w)
            w.write(60)
            assert limit_line(w.preview.config) == "fps_limit=60"
            assert mangohud.look_values(w.preview.config.read_text()) == before
            assert shared.exists() == (text is not None), "a limit wrote the global file"
            w.show_hud.setChecked(False)
            assert "no_display=1" in w.preview.config.read_text()
            w.disable_limit()
            content = w.preview.config.read_text()
            assert limit_line(w.preview.config) == "fps_limit=0" and "no_display=1" in content
            assert mangohud.look_values(content) == before

    # The game exits: its unsaved look is not loaded over or saved to another file.
    game.profile.write_text("font_size=24\n")
    w = fresh("font_size=22\n")
    game.profile.write_text("font_size=24\n")
    games[:] = [game]
    w.refresh()
    w.selection_changed(force=True)
    assert w.preview.global_config == game.profile and shown(w) == 24
    edit(w, 33)
    games.clear()
    w.refresh()
    QTest.qWait(30)
    assert shown(w) == 33 and w.preview.global_config == game.profile
    if w.profile_switch.pending is not None:
        w.status.dismiss()
        QTest.qWait(500)
    assert shown(w) == 33 and w.preview.global_config == game.profile
    w.configuration_action()
    assert font_size(game.profile) == 33 and font_size(shared) == 22

    # Vela's own preview and other games stay in the list. Nobody asked to switch to them.
    scene = session(302, "python3.15", shared)
    other = session(303, "Other.exe", shared)
    w = fresh("font_size=22\n", scene)
    game.profile.write_text("font_size=24\n")
    with patch.object(Preview, "pid", 302):
        games[:] = [scene, game, other]
        w.refresh()
        w.process.setCurrentIndex(1)
        assert w.selected().identity == game.identity and shown(w) == 24
        edit(w, 36)
        games[:] = [scene, other]
        for _ in range(3):
            w.refresh()
        assert w.status.actions is None and w.profile_switch.pending is None
        assert w.selected() is None and shown(w) == 36 and w.preview.global_config == game.profile
        w.process.setCurrentIndex(0)
        assert "3D scene (preview)" in w.status.detail.text(), "the question named python"
        w.status.dismiss()
        QTest.qWait(500)
        w.configuration_action()
        assert font_size(game.profile) == 36 and font_size(shared) == 22
        w.message_until = 0
        w.refresh()
        assert w.selected() is not None and shown(w) == 22, "nothing was chosen after saving"

    # A game picked while it starts: its own file is loaded once MangoHud opens it.
    own = d / "own.conf"
    own.write_text("font_size=29\n")
    w = fresh("font_size=22\n", session(304, "Start.exe", None, True, "Not ready."))
    assert shown(w) == 22 and w.preview.global_config == shared
    games[:] = [session(304, "Start.exe", own, True)]
    w.refresh()
    assert shown(w) == 29 and w.preview.global_config == own and w.apply.isEnabled()
    w = fresh("font_size=22\n", session(304, "Start.exe", None, True, "Not ready."))
    edit(w, 39)
    games[:] = [session(304, "Start.exe", own, True)]
    w.refresh()
    assert shown(w) == 39 and w.preview.global_config == shared, "unsaved edits were replaced"

    # A question waits while another program is in front, then comes back.
    w = fresh()
    edit(w, 34)
    w.close()
    w.status.application_state_changed(Qt.ApplicationInactive)
    assert w.status.isHidden() and w.profile_switch.pending is not None
    assert w.status.actions is not None
    w.status.application_state_changed(Qt.ApplicationActive)
    QTest.qWait(60)
    assert not w.status.isHidden() and w.status.actions is not None
    w.profile_switch.resolve(False)
    assert not w.isVisible() and font_size(shared) == 22

    # Another program saves a new look into the loaded file.
    w = fresh()
    shared.write_text("font_size=26\n")
    w.refresh()
    assert shown(w) == 26 and not w.profile_switch.dirty(), "a clean window must follow the file"
    shared.write_text("font_size=26\nfps_limit=90\n")
    w.refresh()
    assert not w.profile_switch.changed_outside(), "a limit is not a look"
    edit(w, 35)
    shared.write_text("font_size=27\nfps_limit=90\n")
    w.refresh()
    assert shown(w) == 35
    w.save_configuration()
    assert font_size(shared) == 27 and w.status.actions is not None
    answer(w, "Keep my version")
    assert font_size(shared) == 35 and limit_line(shared) == "fps_limit=90"
    edit(w, 36)
    shared.write_text("font_size=28\n")
    w.save_configuration()
    answer(w, "Load the file")
    assert shown(w) == 28 and font_size(shared) == 28 and not w.profile_switch.dirty()
    edit(w, 36)
    shared.write_text("font_size=29\n")
    w.close()
    w.profile_switch.resolve(True)
    assert w.isVisible() and font_size(shared) == 29 and "outside Vela" in w.status.detail.text()
    w.status.hide_immediately(force=True)

    # Saving a look keeps the whole list of limits that a shortcut switches between.
    w = fresh("font_size=22\nfps_limit=60,30,0\n")
    edit(w, 32)
    w.save_configuration()
    assert font_size(shared) == 32 and limit_line(shared) == "fps_limit=60,30,0"

    # MANGOHUD_CONFIGFILE: the named file is the only one this game reads.
    own = d / "own.conf"
    own.write_text("font_size=25\n")
    explicit = session(302, "Explicit.exe", own, True)
    w = fresh("font_size=22\n", explicit)
    assert w.preview.global_config == own and shown(w) == 25
    edit(w, 37)
    w.save_configuration("profile", explicit.identity)
    assert font_size(own) == 37 and not explicit.profile.exists()
    w = fresh("font_size=22\n", session(303, "Shared.exe", shared, True))
    edit(w, 38)
    w.save_configuration()
    assert w.status.actions is None and font_size(shared) == 38

    # A linked global file is saved through; a linked game profile is refused.
    w = fresh()
    real = d / "real.conf"
    real.write_text("font_size=22\n")
    shared.unlink()
    shared.symlink_to(real)
    w.selection_changed(force=True)
    edit(w, 39)
    w.close()
    w.profile_switch.resolve(True)
    assert shared.is_symlink() and font_size(real) == 39 and not w.isVisible()

    # The regular scan runs in a worker and may still be running when Vela closes.
    w = fresh()
    games[:] = [game]
    w.poll()
    for _ in range(200):
        if w.sessions:
            break
        QTest.qWait(10)
    assert w.selected() is not None and w.selected().identity == game.identity
    w.poll()

    # The program Vela can control comes first; a refusal is readable without a tooltip.
    launcher = session(304, "explorer.exe", None, False, "Nothing to limit here.")
    w = fresh("font_size=22\n", launcher, game)
    assert w.selected().identity == game.identity and w.limiter_notice.isHidden()
    w.process.setCurrentIndex(w.process.findText("explorer.exe", Qt.MatchStartsWith))
    w.refresh()
    QTest.qWait(30)
    assert w.limiter_notice.isVisibleTo(w) and not w.apply.isEnabled()
    assert w.limiter_notice.text() == "Nothing to limit here."
    w.closing_confirmed = True
    w.close()
    print("PASS: closing, limiter copy, exited game, outside edits, limit list, own file, symlink")
