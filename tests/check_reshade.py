"""Exercise the actual modal and threaded install/removal with offline fixtures."""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_reshade import download, pe

from vela import mangohud, reshade
from vela.preview import Preview
from vela.ui import Window

app = QApplication([])


def wait_until(predicate, message, timeout=6):
    """Wait for a state, not for a time: a slow machine stretches every animation."""
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, message
        QTest.qWait(10)


def opened(modal):
    wait_until(modal.panel.isVisible, "The modal did not finish opening")


def closed(modal):
    wait_until(lambda: not modal.isVisible(), "The modal did not finish closing")


original_install = reshade.install
with (
    tempfile.TemporaryDirectory() as temp,
    patch.object(Preview, "start"),
    patch.object(mangohud, "discover", return_value=[]),
    patch.object(reshade, "steam_games", return_value=[]),
    patch.object(
        reshade,
        "install",
        side_effect=lambda plan, report: original_install(plan, report, download),
    ),
):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, temp)
    # Never read the real MangoHud configuration: results must not depend on it.
    os.environ["XDG_CONFIG_HOME"] = temp
    os.environ["XDG_DATA_HOME"] = temp
    exe = Path(temp) / "Game.exe"
    exe.write_bytes(pe())
    w = Window()
    w.timer.stop()
    w.show()
    w.open_reshade()
    d = w.reshade_dialog
    opened(d)
    assert d.isVisible() and not w.preview.isVisible()
    # A selected target can disappear before a queued Configure transition.
    vanished = Path(temp) / "Vanished.exe"
    vanished.write_bytes(pe())
    d.choose_mode("configure")
    d.executable.setText(str(vanished))
    vanished.unlink()
    d.configure_target()
    assert d.step == 0 and d.validation_glows[d.executable].active
    d.reset_defaults()

    assert d.step == 5 and d.install_choice.isVisible() and d.configure_choice.isVisible()
    assert d.panel.width() <= 720 and d.panel.height() <= 380
    if "--screenshots" in sys.argv:
        w.grab().save("/tmp/vela-reshade-home.png")
    d.install_choice.click()
    assert d.step == 0
    assert d.next.isEnabled() and d.next.property("awaitingChoice")
    d.advance()
    assert d.step == 0 and not d.error.isVisible()
    assert d.validation_glows[d.executable].active
    glow = d.validation_glows[d.executable]
    wait_until(lambda: not glow.effect.isEnabled(), "The validation pulse did not end")
    assert glow.active and not glow.effect.isEnabled()
    assert glow.intro.state().name == "Stopped"
    d.advance()
    assert glow.effect.isEnabled() and glow.intro.currentTime() < 100
    d.executable.setText(str(exe))
    assert not d.next.property("awaitingChoice")
    d.advance()
    assert d.step == 1
    assert d.vela_ui.isChecked() and d.make_plan().vela_ui
    d.vela_ui.setChecked(False)
    assert not d.make_plan().vela_ui
    d.vela_ui.setChecked(True)
    # The whole tile toggles its checkbox once; a disabled tile stays inert.
    tile = d.vela_ui.parentWidget()
    QTest.mouseClick(tile, Qt.LeftButton, pos=tile.description.geometry().center())
    assert not d.vela_ui.isChecked()
    QTest.mouseClick(d.vela_ui, Qt.LeftButton, pos=QPoint(8, 8))
    assert d.vela_ui.isChecked()
    # The add-on catalog opens above this dialog and edits only its choice.
    d.browse_addons.click()
    catalog = d.catalog
    opened(catalog)
    assert catalog.isVisible() and catalog.isEnabled() and not d.isEnabled()
    assert len(catalog.visible_cards) == len(reshade.PACKAGES) and not w.preview.isVisible()
    catalog.search.setText("smaa")
    keys = {card.package.key for card in catalog.visible_cards}
    assert "sweetfx" in keys and "depth3d" not in keys
    assert catalog.cards["sweetfx"].info.text() == "Includes SMAA"
    catalog.search.setText("no-such-addon")
    assert not catalog.visible_cards and not catalog.empty.isHidden()
    catalog.search.clear()
    # Dependencies follow the add-on that needs them and are locked meanwhile.
    card = catalog.cards["shades"]
    catalog.select_category("Image quality")
    QTest.qWait(50)
    catalog.scroll.ensureWidgetVisible(card)
    QTest.mouseClick(card, Qt.LeftButton, pos=card.description.geometry().center())
    assert d.make_plan().packages == ("standard", "sweetfx", "immerse", "shades")
    assert catalog.cards["immerse"].locked and not catalog.cards["immerse"].checkbox.isEnabled()
    catalog.cards["immerse"].checkbox.click()
    assert "immerse" in d.make_plan().packages
    catalog.select_category("Selected")
    assert len(catalog.visible_cards) == 4
    card.checkbox.click()
    assert d.make_plan().packages == ("standard", "sweetfx")
    # Every tile fits its column, and the categories fit the smallest window.
    normal = w.size()
    w.resize(1060, 600)
    catalog.select_category("All add-ons")
    QTest.qWait(400)
    last = catalog.category_buttons["Selected"]
    assert last.geometry().bottom() < last.parentWidget().height()
    assert catalog.content.width() <= catalog.scroll.viewport().width() and catalog.columns == 3
    for card in catalog.visible_cards:
        assert card.description.geometry().bottom() < card.info.geometry().top(), card.package.key
    w.resize(normal)
    # Rapid category changes leave no tile transparent.
    for category in ("HDR", "Retro", "All add-ons"):
        catalog.select_category(category)
    wait_until(
        lambda: all(not card.reveal.opacity.isEnabled() for card in catalog.visible_cards),
        "A tile stayed transparent",
    )
    assert all(not card.reveal.opacity.isEnabled() for card in catalog.visible_cards)
    catalog.dismiss()
    closed(catalog)
    assert not catalog.isVisible() and d.isVisible() and d.isEnabled()
    assert not w.preview.isVisible() and d.step == 1
    # Escape closes only the catalog, including while it is still opening.
    d.browse_addons.click()
    QTest.keyClick(catalog, Qt.Key_Escape)
    closed(catalog)
    assert not catalog.isVisible() and d.isVisible() and d.isEnabled()
    d.vela_ui.setEnabled(False)
    QTest.mouseClick(tile, Qt.LeftButton, pos=QPoint(20, 50))
    assert d.vela_ui.isChecked()
    d.vela_ui.setEnabled(True)
    assert d.step_bar.isVisible() and d.step_bar.accessibleName() == "Step 2 of 5: Effects"
    # Rapid interrupted transitions and repeated layout updates must leave the
    # event loop responsive, including hide events on formerly invalid fields.
    ticks = []
    from PySide6.QtCore import QTimer

    heartbeat = QTimer()
    heartbeat.setInterval(10)
    heartbeat.timeout.connect(lambda: ticks.append(1))
    heartbeat.start()
    for index in range(12):
        d.advance()
        assert d.step == 2
        QTest.qWait(15)
        d.back.click()
        assert d.step == 1
        QTest.qWait(15)
    QTest.qWait(350)
    wait_until(lambda: not d.fade.isEnabled(), "The page fade did not end")
    heartbeat.stop()
    assert len(ticks) >= 12 and not d.fade.isEnabled()
    d.advance()
    assert d.step == 2 and d.next.isEnabled() and d.next.property("awaitingChoice")
    # The confirmation must be reachable without scrolling, even when small.
    normal = w.size()
    w.resize(1060, 600)
    QTest.qWait(350)
    assert d.stack.currentWidget().verticalScrollBar().maximum() == 0
    w.resize(normal)
    QTest.qWait(50)
    d.advance()
    assert d.step == 2 and d.validation_glows[d.confirm].active
    assert not d.error.isVisible()
    if "--screenshots" in sys.argv:
        QTest.qWait(400)
        w.grab().save("/tmp/vela-reshade-review.png")
    d.confirm.setChecked(True)
    d.advance()
    assert d.step == 3
    for _ in range(100):
        QTest.qWait(20)
        if d.step != 3:
            break
    assert d.step == 4, d.error.text()
    assert (
        d.command.toPlainText() == 'WINEDLLOVERRIDES="dxgi=n,b" %command%'
        and (exe.parent / "dxgi.dll").exists()
    )
    # Existing installation routes to Configure instead of flagging the EXE.
    d.go(0)
    d.advance()
    assert d.step == 6 and d.mode == "configure" and not d.validation_glows[d.executable].active
    assert d.remove.isVisible() and "Vela-managed" in d.configure_info.text()
    assert d.editor.loaded and not d.next.isEnabled()
    from PySide6.QtWidgets import QAbstractSpinBox

    assert all(
        field.buttonSymbols() == QAbstractSpinBox.NoButtons for field in d.editor.controls.values()
    )
    d.editor.search.setText("rounding")
    QTest.qWait(20)
    visible = [keywords for card, keywords in d.editor.cards if not card.isHidden()]
    assert len(visible) == 1 and "rounding" in visible[0], visible
    assert len(d.editor.cards) == 15
    # A fresh ReShade.ini has no ShowFPS: ReShade then shows it with its menu.
    assert d.editor.modes["fps"].currentData() == 2
    assert not d.editor.dirty()
    d.editor.search.setText("no-such-reshade-setting")
    assert d.editor.empty.isVisible()
    d.editor.search.clear()

    before = (exe.parent / "ReShade.ini").read_bytes()
    d.editor.controls["alpha"].setValue(0.55)
    assert d.editor.dirty() and d.next.isEnabled() and d.next_glow.active
    assert (exe.parent / "ReShade.ini").read_bytes() == before
    d.next.click()
    assert not d.editor.dirty() and not d.next.isEnabled()
    assert "Alpha=0.55" in (exe.parent / "ReShade.ini").read_text()
    assert "EffectSearchPaths=" in (exe.parent / "ReShade.ini").read_text()

    # Back, Escape, an outside click and closing Vela ask before edits are dropped.
    ini = exe.parent / "ReShade.ini"

    def reopen_editor():
        if not d.isVisible():
            d.open()
            opened(d)
        if d.step != 6 or not d.editor.loaded:
            d.reset_defaults()
            d.choose_mode("configure")
            d.executable.setText(str(exe))
            if d.step != 6:
                d.advance()
        wait_until(lambda: d.step == 6 and d.editor.loaded, "Configure did not open")

    for leave in (d.go_back, d.dismiss, w.close):
        for save in (False, True):
            reopen_editor()
            saved = ini.read_bytes()
            value = 0.6 if d.editor.controls["alpha"].value() != 0.6 else 0.7
            d.editor.controls["alpha"].setValue(value)
            leave()
            assert d.step == 6 and d.isVisible() and w.isVisible() and d.editor.dirty()
            assert not d.discard.isHidden() and d.back.text() == "Keep editing"
            assert ini.read_bytes() == saved
            d.back.click()
            assert d.discard.isHidden() and d.back.text() == "Back" and d.editor.dirty()
            assert d.step == 6 and d.error.isHidden() and d.next.text() == "Save changes"
            if leave == w.close:
                d.ask_before_leaving(lambda: None)  # the window itself is needed below
            else:
                leave()
            (d.next if save else d.discard).click()
            assert (ini.read_bytes() != saved) == save and d.discard.isHidden()
            if leave == d.dismiss:
                closed(d)
    # Escape answers the question with "keep editing"; undoing the edit removes it.
    reopen_editor()
    value = d.editor.controls["alpha"].value()
    d.editor.controls["alpha"].setValue(0.4)
    d.dismiss()
    d.dismiss()
    assert d.leaving is None and d.isVisible() and d.editor.dirty()
    d.dismiss()
    d.editor.controls["alpha"].setValue(value)
    assert d.leaving is None and d.discard.isHidden() and d.error.isHidden()

    # A home folder that does not exist is an ordinary invalid path.
    d.reset_defaults()
    d.install_choice.click()
    d.executable.setText("~no-such-user-here/Game.exe")
    d.advance()
    assert d.step == 0 and d.validation_glows[d.executable].active
    reopen_editor()

    if "--screenshots" in sys.argv:
        QTest.qWait(350)
        w.grab().save("/tmp/vela-reshade-configure.png")
    d.go(4)

    # Completion must leave a normal painted page, not a cached opacity layer
    # retaining the previous log viewport. Check minimum and restored sizes.
    for width, height in ((1060, 600), (1400, 780)):
        w.resize(width, height)
        QTest.qWait(50)
        wait_until(lambda: not d.fade.isEnabled(), "The page fade did not end")
        assert not d.fade.isEnabled()
        assert d.command.isVisible() and d.title.isVisible() and not d.log.isVisible()
        assert d.command.width() <= d.stack.width()
    d.dismiss()
    closed(d)
    d.open()
    opened(d)
    assert d.step == 5 and not d.command.isVisible() and not d.log.isVisible()
    assert not d.executable.text() and d.games.currentIndex() == 0 and d.api.currentIndex() == 0
    d.api.setCurrentIndex(1)
    d.preset.setText("old.ini")
    d.set_addons(())
    assert d.make_plan().packages == () and d.addon_names.text() == "None selected"
    d.vela_ui.setChecked(False)
    d.confirm.setChecked(True)
    d.complete_removal.setChecked(True)
    d.dismiss()
    closed(d)
    d.open()
    opened(d)
    assert d.api.currentIndex() == 0 and not d.preset.text()
    assert d.make_plan().packages == ("standard", "sweetfx")
    assert d.vela_ui.isChecked()
    assert not d.confirm.isChecked() and not d.complete_removal.isChecked()
    d.install_choice.click()
    d.executable.setText(str(exe))
    wait_until(lambda: d.step == 6, "An existing installation did not open Configure")
    assert d.step == 6 and d.mode == "configure"
    d.back.click()
    assert d.step == 5
    d.configure_choice.click()
    assert d.step == 0
    assert not d.api.isVisible() and not d.api_heading.isVisible() and not d.api_hint.isVisible()
    assert d.panel.width() <= 720 and d.panel.height() <= 460
    d.advance()
    assert d.step == 6
    if "--screenshots" in sys.argv:
        folder = Path("/tmp/vela-reshade-ui")
        folder.mkdir(exist_ok=True)
        for step in (0, 1, 2, 4):
            d.go(step)
            QTest.qWait(350)
            w.grab().save(str(folder / f"step-{step}.png"))
        w.resize(1060, 600)
        d.go(0)
        QTest.qWait(350)
        w.grab().save(str(folder / "small.png"))
    (exe.parent / "VelaPreset.ini").write_text("modified preset")
    d.go(0)
    d.review_removal()
    assert d.removing and d.step == 2 and d.title.text() == "Remove ReShade"
    assert not d.step_bar.isVisible()
    d.back.click()
    assert d.step == 6 and not d.removing
    d.review_removal()
    assert d.removing and d.step == 2
    d.complete_removal.setChecked(True)
    assert d.removal_files.isVisible() and "VelaPreset.ini" in d.removal_files.toPlainText()
    assert not d.confirm.isChecked()
    if "--screenshots" in sys.argv:
        d.advance()
        QTest.qWait(550)
        QTest.mouseMove(d.complete_removal, d.complete_removal.rect().center())
        QTest.qWait(350)
        w.grab().save("/tmp/vela-reshade-removal-options.png")
    d.confirm.setChecked(True)
    d.advance()
    assert d.step == 3
    for _ in range(100):
        QTest.qWait(20)
        if d.step != 3:
            break
    assert d.step == 4 and not (exe.parent / "dxgi.dll").exists(), d.error.text()
    assert d.panel.width() <= 720 and d.panel.height() <= 320
    assert not d.close_button.isVisible() and not d.another_game.isVisible() and d.next.isVisible()
    assert (
        not (exe.parent / "VelaPreset.ini").exists() and not (exe.parent / reshade.JOURNAL).exists()
    )
    assert (
        not d.command.isVisible()
        and not d.copy_launch.isVisible()
        and not d.game_directory.isVisible()
    )
    d.dismiss()
    closed(d)
    assert w.preview.isVisible()
    # Closing during an installation also returns to step 1, without allowing
    # another operation or jumping to Ready when the background job completes.
    d.open()
    opened(d)
    d.install_choice.click()
    d.executable.setText(str(exe))
    gate = threading.Event()

    def delayed_install(plan, report):
        if not gate.wait(5):
            raise RuntimeError("test gate timed out")
        return original_install(plan, report, download)

    with patch.object(reshade, "install", side_effect=delayed_install):
        d.advance()
        d.advance()
        d.confirm.setChecked(True)
        d.advance()
        assert d.operation_active
        d.dismiss()
        closed(d)
        d.open()
        opened(d)
        assert d.step == 5 and not d.install_choice.isEnabled()
        gate.set()
        for _ in range(100):
            QTest.qWait(20)
            if not d.operation_active:
                break
        assert not d.operation_active and d.step == 5 and d.install_choice.isEnabled()
    d.dismiss()
    closed(d)
    # A failed scan must finish safely and permit a retry on the next opening.
    d.library_worker.deleteLater()
    d.library_worker = None
    with patch.object(reshade, "steam_games", side_effect=OSError("unreadable library")):
        d.open()
        opened(d)
        wait_until(lambda: d.library_worker is None, "The failed scan did not finish")
        assert d.library_worker is None and not d.busy()
        assert "scan failed" in d.library_status.text()
        assert "unreadable library" in d.library_status.toolTip()
        d.dismiss()
        closed(d)
    d.open()
    opened(d)
    assert d.library_worker is not None
    wait_until(
        lambda: "0 installed Steam games" in d.library_status.text(),
        "The repeated scan did not finish",
    )
    assert "0 installed Steam games" in d.library_status.text()
    d.dismiss()
    closed(d)
    w.close()
print(
    "PASS: ReShade modal, validation, worker install, command preservation, removal and preview restoration"
)
