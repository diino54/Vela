"""Keyboard order, focus after a modal, plain hints, dimmed colors and reduced motion."""

import os
import re
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QApplication, QComboBox

from vela import mangohud, motion
from vela.animation import FocusRing
from vela.google_fonts import GoogleFonts
from vela.preview import Preview
from vela.ui import Window

app = QApplication([])
with (
    tempfile.TemporaryDirectory() as temp,
    patch.object(Preview, "start"),
    patch.object(GoogleFonts, "refresh"),
    patch.object(mangohud, "discover", return_value=[]),
    patch.object(motion, "reduced", return_value=False) as reduced,
):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, temp)
    os.environ.update(XDG_CONFIG_HOME=temp, XDG_DATA_HOME=temp, XDG_CACHE_HOME=temp)
    folder = Path(temp) / "MangoHud"
    folder.mkdir()
    (folder / "MangoHud.conf").write_text(
        "font_file=/no/such/Font.ttf\ntext_outline_thickness=0\ntoggle_logging=Shift_R+F12\n"
    )
    w = Window()
    w.timer.stop()
    w.show()
    w.activateWindow()
    QTest.qWait(50)

    def tab_stops():
        """Every control one round of Tab reaches, starting at the window."""
        w.setFocus()
        stops = []
        for _ in range(120):
            QTest.keyClick(w.focusWidget() or w, Qt.Key_Tab)
            if stops and w.focusWidget() is stops[0]:
                return stops
            stops.append(w.focusWidget())
        raise AssertionError("Tab never came back to the first control")

    def column(control):
        for anchor, key in enumerate(w.panels.order):
            if w.panels.panels[key].isAncestorOf(control):
                return 0 if anchor == 0 else 1 + anchor
        return 1

    # Tab goes from left to right, also after two panels have changed places.
    for page in ("Colors", "Metrics"):
        w.page_tabs.select(page)
        QTest.qWait(30)
        stops = tab_stops()
        columns = [column(stop) for stop in stops]
        assert columns == sorted(columns) and set(columns) == {0, 1, 2, 3}, columns
        assert stops[0] is w.page_tabs.buttons[page], "the open page is not the first stop"
        assert w.lsfg_help in stops
        assert not any(type(stop).__name__ == "SettingsScroll" for stop in stops)
    first, second = w.panels.panels["customization"], w.panels.panels["experimental"]
    for panel in (first, second):
        panel.lock.setChecked(True)
    assert w.panels.swap(first, second)
    QTest.qWait(30)
    columns = [column(stop) for stop in tab_stops()]
    assert columns == sorted(columns) and set(columns) == {0, 1, 2, 3}, columns
    assert w.panels.swap(first, second)

    # A closed modal gives the keyboard back; the ring returns only for Tab users.
    def rings():
        return [ring for ring in w.findChildren(FocusRing) if ring.active]

    def wait_for(state, message):
        for _ in range(300):
            if state():
                return
            QTest.qWait(10)
        raise AssertionError(message)

    for opener, start, modal in (
        (w.settings_button, w.open_settings, lambda: w.settings_dialog),
        (w.reshade_button, w.open_reshade, lambda: w.reshade_dialog),
        (w.font_controls["font_file"], lambda: w.open_font_catalog("font_file"), None),
    ):
        w.page_tabs.select("Text")
        for keyboard in (False, True):
            QTest.qWait(30)
            opener.setFocus(Qt.TabFocusReason)
            if keyboard:
                FocusRing(opener)
            start()
            dialog = modal() if modal else w.font_catalog
            wait_for(dialog.panel.isVisible, "a modal did not open")
            QTest.qWait(450)
            dialog.dismiss()
            wait_for(lambda dialog=dialog: not dialog.isVisible(), "a modal did not close")
            assert w.focusWidget() is opener, (opener.accessibleName(), w.focusWidget())
            assert bool(rings()) == keyboard, (opener.accessibleName(), keyboard)
            w.setFocus()

    # Hints are sentences, never a bare option name.
    for control in w.findChildren(QAbstractButton) + w.findChildren(QAbstractSpinBox):
        hint = control.toolTip().split("\n")[0]
        assert not re.fullmatch(r"[a-z]+(_[a-z]+)*", hint), (control, hint)

    # The color of an effect is dimmed with its opacity while the effect is off.
    for color, switch, opacity in (
        ("text_outline_color", "text_outline_thickness", None),
        ("vela_border_color", "vela_border_width", "vela_border_alpha"),
        ("vela_shadow_color", "vela_shadow_alpha", None),
    ):
        if color not in w.effect_links:
            continue  # the private MangoHud build is not installed
        field = w.appearance_controls[switch]
        for value in (0, 2, 0):
            field.setValue(value)
            assert w.color_controls[color].isEnabled() == bool(value), color
            assert w.effect_links[color].isHidden() == bool(value), color
            if opacity:
                container = w.appearance_controls[opacity].editing_container
                assert container.isEnabled() == bool(value)

    # A font that is gone and a key combination with two uses are named in place.
    assert not w.font_notices["font_file"].isHidden()
    assert w.font_notices["font_file_text"].isHidden()
    w.reset_customization_font("font_file")
    assert w.font_notices["font_file"].isHidden()
    capsule_notice, game_notice = w.shortcut_notices
    assert "Right Shift + F12" in game_notice.text() and not game_notice.isHidden()
    assert "Start or stop a log" in game_notice.text() and capsule_notice.isHidden()
    w.option_controls["toggle_logging"].set_value("Shift_L+F2")
    assert game_notice.isHidden()
    w.text_controls["vela_capsule"].setChecked(True)
    w.set_customization_shortcut("vela_capsule_toggle", "F2+Shift_L")
    assert not capsule_notice.isHidden() and "Expand capsule" in capsule_notice.text()
    w.set_customization_shortcut("vela_capsule_toggle", mangohud.CAPSULE_TOGGLE_DEFAULT)
    assert capsule_notice.isHidden() and game_notice.isHidden()

    # Nothing is cut off at the smallest window.
    w.resize(w.minimumSize())
    QTest.qWait(50)
    assert w.preview.width() >= w.preview.minimumWidth()
    for combo in w.findChildren(QComboBox):
        if combo.isVisible():
            assert combo.mapTo(w, combo.rect().bottomRight()).x() <= w.width()
    edge = w.preview.mapTo(w, w.preview.rect().topRight()).x()
    limiter = w.panels.panels["limiter"]
    assert edge < limiter.mapTo(w, limiter.rect().topLeft()).x(), "the preview is clipped"

    # Less motion: the same states at once, and no endless pulse.
    w.save_glow.set_active(False)
    reduced.return_value = True
    w.save_config.setEnabled(True)
    w.save_glow.set_active(True)
    assert w.save_glow.motion.state() != motion.Motion.Running
    assert w.save_glow.effect.isEnabled() and w.save_glow.effect.color().alpha() > 200
    w.open_settings()
    QTest.qWait(60)
    assert w.settings_dialog.panel.isVisible() and w.settings_dialog.progress == 1.0
    w.settings_dialog.dismiss()
    assert w.settings_dialog.isVisible(), "closing must stay asynchronous"
    QTest.qWait(60)
    assert not w.settings_dialog.isVisible()
    reduced.return_value = False
    w.open_settings()
    QTest.qWait(60)
    assert not w.settings_dialog.panel.isVisible(), "full motion did not come back"
    w.closing_confirmed = True
    w.close()
    print("PASS: keyboard order, focus return, hints, dimmed colors, notices, reduced motion")
