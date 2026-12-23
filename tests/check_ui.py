"""Offline Qt integration smoke; captures only this process's widgets."""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QFontDatabase, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from vela import default_look, hud_options, mangohud
from vela.animation import FocusRing
from vela.controls import Switch
from vela.font_widgets import FontCard
from vela.google_fonts import FontFamily, GoogleFonts
from vela.preview import Preview
from vela.ui import Window


def wait_until(predicate, message, timeout=6):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError(message)
        QTest.qWait(20)


def check_focus_rings(window):
    """A click never outlines a control; a Tab step does, until the next click."""

    def rings():
        return [ring.control for ring in window.findChildren(FocusRing) if ring.active]

    def outlined(control):
        image = control.grab().toImage()
        return any(
            image.pixelColor(x, 1).blue() > 200 and image.pixelColor(x, 1).red() < 200
            for x in range(image.width() // 3, image.width() * 2 // 3)
        )

    window.activateWindow()
    for control in (window.hud_style, window.reshade_button, window.method, window.settings_button):
        control.setFocus(Qt.MouseFocusReason)
        assert window.focusWidget() is control and not rings(), control
        assert not outlined(control), control
    for _ in range(2):  # twice, so the HUD style is unchanged
        QTest.mouseClick(window.hud_style, Qt.LeftButton)
    assert window.focusWidget() is window.hud_style and not rings()
    QTest.keyClick(window.hud_style, Qt.Key_Tab)
    assert window.focusWidget() is window.preview_options
    assert rings() == [window.preview_options] and outlined(window.preview_options)
    QTest.keyClick(window.preview_options, Qt.Key_Backtab)
    assert rings() == [window.hud_style]
    for _ in range(2):
        QTest.mouseClick(window.hud_style, Qt.LeftButton)
    assert not rings() and not outlined(window.hud_style)


def other_value(option, value):
    """A valid value that differs from the current one."""
    if option.kind == "switch":
        return 1 - value
    if option.kind == "number":
        return round(value + option.step, 4)
    if option.kind in ("choice", "set"):
        return next(name for _, name in option.choices if name != value)
    return {
        "text": "Vela test",
        "folder": "/tmp/vela logs",
        "keys": "Control_L+F6",
        "levels": "11,22",
        "colors": "112233,445566,778899",
    }[option.kind]


def check_further_options(window):
    """Every further option loads, previews, saves and returns to its default."""
    options, controls = hud_options.OPTIONS, window.option_controls
    path = mangohud.default_config()
    original = path.read_text()
    assert set(controls) == set(options)
    assert set(options) <= set(window.customization_values())
    preview = window.preview.config
    try:
        path.write_text("custom_text=Mine\n")
        window.selection_changed(force=True)
        assert not window.save_config.isEnabled()
        for key, control in controls.items():
            pages = window.page_tabs.pages.values()
            assert any(page.isAncestorOf(control.widget) for page in pages), key
            changed = other_value(options[key], control.value())
            control.set_value(changed)
            assert control.value() == changed, key
            assert window.save_config.isEnabled(), key
            # Logs, uploads and the game's own picture never reach Vela's scene.
            shown = any(line.startswith(f"{key}=") for line in preview.read_text().splitlines())
            assert shown != options[key].game, key
        chosen = window.customization_values()
        window.save_configuration()
        saved = hud_options.values(path.read_text())
        assert all(saved[key] == chosen[key] for key in options)
        assert "custom_text=Mine" in path.read_text() and not window.save_config.isEnabled()
        # Vela's look replaces the look alone: shortcuts, logs and position stay.
        window.look_button.click()
        for key, control in controls.items():
            assert (control.value() == chosen[key]) != options[key].look, key
        window.look_button.click()
        assert window.customization_values() == chosen
        path.write_text("")
        window.selection_changed(force=True)
        assert all(control.value() == options[key].default for key, control in controls.items())

        # A closed fold says how much is set; larger inputs follow their switch.
        tabs, header = window.page_tabs, window.folds["Frame rate"]
        tabs.select("Metrics")
        levels = controls["fps_value"].widget
        assert not levels.isVisible() and header.count == 0
        header.click()
        assert not levels.isVisible() and controls["fps_metrics"].widget.isVisible()
        controls["fps_color_change"].set_value(1)
        assert levels.isVisible() and header.count == 1
        # An extra row changes the HUD's layout, and the page says so.
        assert "table layout" in window.table_notices[0].text()
        assert window.table_notices[0].isVisible()
        # In a window of ordinary height the page scrolls instead of squeezing the
        # headings, and a click leaves no box behind them.
        size = window.size()
        window.resize(1400, 780)
        highlights = {motion.button: motion.overlay for motion in window.button_motion}
        # A switch lights its own track; a second highlight would sit under its name.
        assert window.findChildren(Switch)
        assert not any(isinstance(button, Switch) for button in highlights)
        assert not any(
            switch.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
            for switch in window.findChildren(Switch)
        )
        for title, page in tabs.pages.items():
            tabs.select(title)
            QTest.qWait(50)
            for fold in (fold for fold in window.folds.values() if page.isAncestorOf(fold)):
                fold.setChecked(False)
                tabs.scroll.ensureWidgetVisible(fold)
                QTest.mouseClick(fold, Qt.LeftButton)
                assert fold.isChecked() and highlights[fold].amount == 0, fold.text()
                QTest.qWait(50)
                assert highlights[fold].amount == 0, fold.text()
            content = tabs.scroll.widget()
            assert content.height() >= content.layout().sizeHint().height(), title
            for fold in window.folds.values():
                assert not fold.isVisible() or fold.height() == 36, (title, fold.text())
        window.resize(size)
        for title in tabs.pages:
            tabs.select(title)
            QTest.qWait(260)
            assert tabs.scroll.widget().width() == tabs.scroll.viewport().width(), title
        capsule = window.text_controls["vela_capsule"]
        if capsule.isEnabled():
            capsule.setChecked(True)
            assert "Capsule" in window.table_notices[0].text()
            assert not controls["position"].widget.isEnabled()
            assert controls["offset_x"].widget.isEnabled()
            capsule.setChecked(False)
        for fold in window.folds.values():
            fold.setChecked(False)
        tabs.select("Metrics")

        # Hand-written values that Vela does not offer survive an unrelated save.
        path.write_text("network=eth0,wlo1\nfps_metrics=avg,0.05\nposition=bottom-right\n")
        window.selection_changed(force=True)
        assert controls["network"].value() == "eth0,wlo1" and not window.save_config.isEnabled()
        controls["frame_count"].set_value(1)
        window.save_configuration()
        text = path.read_text()
        assert "network=eth0,wlo1\nfps_metrics=avg,0.05\n" in text and "frame_count=1" in text
        assert text.count("position=") == 1
    finally:
        path.write_text(original)
        window.selection_changed(force=True)
        window.status.hide_immediately(force=True)
        window.activateWindow()
        wait_until(window.isActiveWindow, "The main window did not become active again")


def check_pages(window, screenshots):
    """Navigation shows one page, keeps every value and remembers the page."""
    tabs = window.page_tabs
    values, label = window.customization_values(), window.save_config.text()
    for title, button in tabs.buttons.items():
        button.click()
        QTest.qWait(260)
        assert [name for name, page in tabs.pages.items() if page.isVisible()] == [title]
        assert QSettings("Vela", "Vela").value("customization/page") == title
        assert button.toolTip() == title and button.accessibleName()
        assert tabs.scroll.widget().width() == tabs.scroll.viewport().width(), title
        if screenshots:
            window.grab().save(str(screenshots / f"page-{title.lower()}.png"))
    assert window.customization_values() == values and window.save_config.text() == label

    # Each page returns to its own scroll position.
    size = window.size()
    window.resize(1400, 600)
    tabs.select("Background")
    QTest.qWait(260)
    bar = tabs.scroll.verticalScrollBar()
    bar.setValue(90)
    assert bar.value() == 90
    tabs.select("Hardware")
    QTest.qWait(260)
    assert bar.value() == 0
    tabs.select("Background")
    QTest.qWait(260)
    assert bar.value() == 90
    # Rapid switching ends on the last page without leftover offsets.
    for title in list(tabs.pages) * 3:
        tabs.select(title)
    QTest.qWait(260)
    assert [name for name, page in tabs.pages.items() if page.isVisible()] == ["Game"]
    assert all(page.layout().contentsMargins().top() == 0 for page in tabs.pages.values())

    # Arrow keys open neighbouring pages; only keyboard focus draws a ring.
    window.activateWindow()
    tabs.buttons["Metrics"].click()
    tabs.buttons["Metrics"].setFocus(Qt.TabFocusReason)
    QTest.keyClick(tabs.buttons["Metrics"], Qt.Key_Right)
    assert tabs.current == "Hardware"
    assert window.focusWidget() is tabs.buttons["Hardware"] and tabs.buttons["Hardware"].keyboard
    QTest.keyClick(tabs.buttons["Hardware"], Qt.Key_Left)
    assert tabs.current == "Metrics"
    QTest.mouseClick(tabs.buttons["Colors"], Qt.LeftButton)
    assert tabs.current == "Colors" and not tabs.buttons["Colors"].keyboard

    # A color whose effect is off links to the value that turns it on.
    for key, field_key, page in (
        ("text_outline_color", "text_outline_thickness", "Text"),
        ("vela_border_color", "vela_border_width", "Background"),
        ("vela_shadow_color", "vela_shadow_alpha", "Background"),
    ):
        link = window.effect_links.get(key)
        if link is None:  # Vela effects without their runtime
            assert key.startswith("vela_") and not window.color_controls[key].isEnabled()
            continue
        field = window.appearance_controls[field_key]
        before = field.value()
        tabs.select("Colors")
        field.setValue(2)
        assert link.isHidden(), key
        field.setValue(0)
        QTest.qWait(260)
        assert link.isVisible(), key
        link.click()
        QTest.qWait(260)
        assert tabs.current == page and window.focusWidget() in (field, field.lineEdit()), key
        assert not field.editing_container.visibleRegion().isEmpty(), key
        field.setValue(before)
    window.resize(size)
    assert window.customization_values() == values

    # The next start opens the same page; an unknown one falls back to the first.
    tabs.select("Colors")
    tabs.select("Text")
    tabs.restore()
    assert tabs.current == "Text"
    window.preferences.setValue("customization/page", "Removed page")
    tabs.restore()
    assert tabs.current == "Metrics"


def check_popup_corners(window):
    """Only the rounded list is painted, never the square window around it."""
    combo = window.method
    combo.showPopup()
    QTest.qWait(50)
    image = combo.view().window().grab().toImage()
    combo.hidePopup()
    right, bottom = image.width() - 1, image.height() - 1
    for x, y in ((0, 0), (right, 0), (0, bottom), (right, bottom)):
        assert image.pixelColor(x, y).alpha() == 0, (x, y)
    assert image.pixelColor(right // 2, bottom // 2).alpha() == 255


def check_save_glow(window):
    """Unsaved changes pulse in blue past the dock's edge, and only then."""
    glow, size = window.save_glow, window.appearance_controls["font_size"]
    button, toolbar = window.save_config, window.preview_toolbar
    dock = button.parentWidget()
    spot = QPoint(dock.geometry().center().x(), dock.geometry().bottom() + 4)
    spot.setX(button.mapTo(toolbar, button.rect().center()).x())

    def blue():
        return window.grab().toImage().pixelColor(toolbar.mapTo(window, spot)).blue()

    before = size.value()
    assert not glow.active and not glow.effect.isVisible()
    dark = blue()
    size.setValue(before + 1)
    assert glow.active and glow.effect.isVisible()
    glow.motion.pause()
    glow.motion.setCurrentTime(0)
    dim = blue()
    glow.motion.setCurrentTime(glow.motion.duration() // 2)
    assert dark < dim < blue(), (dark, dim, blue())
    glow.motion.resume()
    size.setValue(before)
    assert not glow.active and not glow.effect.isVisible()


def check_default_look(window):
    """Vela's look fills a first start and can be tried on, without saving anything."""
    path, button = mangohud.default_config(), window.look_button
    size, color = window.appearance_controls["font_size"], window.color_controls["gpu_color"]
    default = window.customization_values()
    assert not path.exists() and not button.isEnabled()
    assert size.value() == 20 and color.property("color") == default_look.LOOK["gpu_color"]
    assert window.save_config.isEnabled() and window.save_config.text() == "Save configuration"
    assert window.preview_source.full_text == "Preview - Vela default, not saved"
    assert "gpu_color=8AB8FF" in window.preview.config.read_text()

    # A long font file name must not push the page out of the panel.
    window.page_tabs.select("Text")
    QTest.qWait(260)
    scroll = window.page_tabs.scroll
    assert window.font_controls["font_file"].text().endswith(".ttf")
    assert scroll.widget().width() == scroll.viewport().width()

    # One click shows the default, the next returns every value.
    size.setValue(31)
    window.set_customization_color("gpu_color", "123456")
    window.apply_customization()
    mine = window.customization_values()
    assert button.isEnabled() and not button.isChecked()
    button.click()
    assert window.customization_values() == default and button.isChecked() and button.isEnabled()
    assert "font_size=20\n" in window.preview.config.read_text()
    button.click()
    assert window.customization_values() == mine and not button.isChecked()
    assert "font_size=31\n" in window.preview.config.read_text()
    # An edit made on top of the default is the new starting point.
    button.click()
    size.setValue(22)
    assert not button.isChecked() and button.isEnabled()
    assert color.property("color") == default["gpu_color"] and not path.exists()

    # An existing file loads as it is; missing options keep MangoHud's values.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("font_size=28\n")
    window.selection_changed(force=True)
    assert size.value() == 28 and color.property("color") == "2E9762"
    assert window.preview_source.full_text == "Preview - Global configuration"
    assert window.save_config.text() == "No changes to save"
    button.click()
    assert path.read_text() == "font_size=28\n"
    window.save_configuration()
    assert "gpu_color=8AB8FF" in path.read_text() and window.customization_values() == default
    assert not button.isEnabled() and not button.isChecked()
    path.write_text("")
    window.selection_changed(force=True)
    # Offscreen, the hidden save message would stay the active window.
    window.status.hide_immediately(force=True)
    window.activateWindow()
    wait_until(window.isActiveWindow, "The main window did not become active again")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    with (
        tempfile.TemporaryDirectory(prefix="vela-ui-settings-") as preferences,
        patch.object(Preview, "start"),
        patch.object(GoogleFonts, "refresh"),
        patch.object(GoogleFonts, "queue_preview"),
        patch.object(mangohud, "discover", return_value=[]),
    ):
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, preferences)
        # Never read the real MangoHud configuration: results must not depend on it.
        os.environ["XDG_CONFIG_HOME"] = preferences
        os.environ["XDG_DATA_HOME"] = preferences
        window = Window()
        try:
            window.resize(1400, 900)
            window.show()
            QTest.qWait(500)
            check_default_look(window)
            if args.screenshots:
                args.screenshots.mkdir(parents=True, exist_ok=True)
                window.grab().save(str(args.screenshots / "main.png"))
            tabs = window.page_tabs
            pages = tabs.pages
            assert list(pages) == [
                "Metrics",
                "Hardware",
                "Layout",
                "Text",
                "Colors",
                "Background",
                "Capsule",
                "Game",
            ]
            field_pages = {
                "font_size": "Text",
                "font_scale": "Text",
                "font_size_text": "Text",
                "text_outline_thickness": "Text",
                "alpha": "Colors",
                "background_alpha": "Colors",
                "vela_border_alpha": "Colors",
                "round_corners": "Background",
                "vela_padding": "Background",
                "vela_border_width": "Background",
                "vela_background_blur": "Background",
                "vela_background_noise": "Background",
                "vela_shadow_alpha": "Background",
                "vela_shadow_blur": "Background",
                "vela_shadow_offset_x": "Background",
                "vela_shadow_offset_y": "Background",
            }
            for key, field in window.appearance_controls.items():
                assert pages[field_pages[key]].isAncestorOf(field), key
            assert set(window.appearance_controls) == set(field_pages)
            for key, button in window.color_controls.items():
                assert pages["Colors"].isAncestorOf(button), key
            hardware = {"gpu_stats", "gpu_temp", "cpu_stats", "cpu_temp", "ram", "vram"}
            for key, checkbox in window.metric_controls.items():
                page = "Hardware" if key in hardware else "Metrics"
                assert pages[page].isAncestorOf(checkbox), key
            capsule_options = (
                "vela_capsule_pinned",
                "vela_capsule_animations",
                "vela_capsule_events",
            )
            for key in capsule_options:
                assert pages["Capsule"].isAncestorOf(window.text_controls[key]), key
            shortcut = window.shortcut_controls["vela_capsule_toggle"]
            assert pages["Capsule"].isAncestorOf(shortcut)
            # The style itself lives only in the toolbar; its checkbox is never shown.
            capsule = window.text_controls["vela_capsule"]
            assert not pages["Capsule"].isAncestorOf(capsule) and capsule.isHidden()
            # One outline control: 0 px is Off and leaves its colour unavailable.
            assert "text_outline" not in window.text_controls
            outline = window.appearance_controls["text_outline_thickness"]
            before = outline.value()
            outline.setValue(1.5)
            outline.setValue(0)
            assert outline.text() == "Off", outline.text()
            assert not window.color_controls["text_outline_color"].isEnabled()
            assert window.preview.appearance["text_outline_thickness"] == 0
            outline.setValue(1.5)
            assert window.color_controls["text_outline_color"].isEnabled()
            outline.setValue(before)
            # The section layout is the only classic layout: no switch for it.
            assert "vela_sections" not in window.text_controls
            # Capsule options are only available while the capsule is on.
            capsule.setChecked(False)
            assert not window.text_controls["vela_capsule_pinned"].isEnabled()
            assert not shortcut.isEnabled()
            capsule.setChecked(True)
            assert shortcut.isEnabled() == capsule.isEnabled()
            if capsule.isEnabled():
                # Recording: modifiers are held, the next key completes it.
                original = shortcut.keys
                shortcut.click()
                assert shortcut.recording
                QTest.keyPress(shortcut, Qt.Key_Control)
                QTest.keyClick(shortcut, Qt.Key_F9, Qt.ControlModifier)
                QTest.keyRelease(shortcut, Qt.Key_Control)
                assert not shortcut.recording and shortcut.keys == "Control_L+F9"
                assert window.preview.appearance["vela_capsule_toggle"] == "Control_L+F9"
                shortcut.click()
                QTest.keyClick(shortcut, Qt.Key_Escape)
                assert not shortcut.recording and shortcut.keys == "Control_L+F9"
                window.set_customization_shortcut("vela_capsule_toggle", original, apply=True)
                assert window.preview.appearance["vela_capsule_toggle"] == original
                # Show event message: preview-only counter, no dirty state, and
                # unavailable while Event messages is off.
                demo = window.capsule_demo_button
                events = window.text_controls["vela_capsule_events"]
                before = window.save_config.text(), window.customization_values()
                demo.click()
                demo.click()
                assert window.preview.appearance["vela_capsule_demo"] == 2
                assert "vela_capsule_demo" not in window.customization_values()
                assert (window.save_config.text(), window.customization_values()) == before
                events.setChecked(not events.isChecked())
                assert demo.isEnabled() == events.isChecked()
                events.setChecked(not events.isChecked())
                assert demo.isEnabled() and "vela_capsule_demo" not in window.preview.appearance
            capsule.setChecked(False)
            # The toolbar HUD style button is a view of the same checkbox.
            assert window.preview_toolbar.isAncestorOf(window.hud_style)
            assert window.hud_style.isEnabled() == capsule.isEnabled()
            assert window.hud_style.accessibleName() == "HUD style: Classic"
            if capsule.isEnabled():
                window.hud_style.click()
                assert capsule.isChecked()
                assert window.hud_style.accessibleName() == "HUD style: Capsule"
                # Preview-only: the private preview receives it, nothing is saved.
                assert window.preview.appearance["vela_capsule"] == 1
                window.hud_style.click()
                assert not capsule.isChecked()
                assert window.preview.appearance["vela_capsule"] == 0
            capsule.setChecked(True)
            assert window.hud_style.accessibleName() == "HUD style: Capsule"
            capsule.setChecked(False)
            assert window.settings_dialog.isAncestorOf(window.config_path)
            check_popup_corners(window)
            check_save_glow(window)
            check_pages(window, args.screenshots)
            check_further_options(window)
            check_focus_rings(window)
            window.settings_button.click()
            settings = window.settings_dialog
            wait_until(lambda: settings.panel.isVisible(), "Settings modal did not open")
            assert not window.preview.isVisible()
            previous_config = window.config_path.text()
            test_config = Path(preferences) / "settings-smoke.conf"
            test_config.write_text("fps_limit=72\ntext_color=ABCDEF\n")
            window.config_path.setText(str(test_config))
            window.change_global_config()
            assert window.preview.global_config == test_config
            assert "fps_limit=72" in window.config_contents.toPlainText()
            assert test_config.read_text() == "fps_limit=72\ntext_color=ABCDEF\n"
            window.config_path.setText(previous_config)
            window.change_global_config()
            QTest.keyClick(settings, Qt.Key_Escape)
            wait_until(lambda: not settings.isVisible(), "Settings Escape did not close")
            assert window.preview.isVisible()
            window.preview_background.setCurrentIndex(
                window.preview_background.findData("daylight")
            )
            assert window.preview.background_control.read_text() == "daylight"
            assert not window.pause_preview.isEnabled()
            assert window.preferences.value("preview_background") == "daylight"
            assert "preview_background" not in window.customization_values()
            window.preview_background.setCurrentIndex(window.preview_background.findData("night"))
            assert window.preview.background_control.read_text() == "night"
            assert not window.pause_preview.isEnabled()
            window.preview_background.setCurrentIndex(window.preview_background.findData("frosted"))
            assert window.preview.background_control.read_text() == "frosted"
            assert window.pause_preview.isEnabled()
            window.open_font_catalog("font_file")
            catalog = window.font_catalog
            # A category picked while tiles still load must not keep the old list.
            wait_until(
                lambda: catalog.panel.isVisible() and catalog.cards,
                "Font tiles were not built",
            )
            assert catalog.loading_fonts, "The loader ended before the check"
            catalog.category_buttons["Serif"].click()
            wait_until(
                lambda: catalog.panel.isVisible() and not catalog.loading_fonts,
                "Font catalog loader did not finish",
            )
            assert catalog.result.text().endswith("Serif"), catalog.result.text()
            # A specimen saved earlier has no download to announce it.
            with (
                tempfile.NamedTemporaryFile(suffix=".ttf") as saved,
                patch.object(FontFamily, "preview_path", lambda *_: Path(saved.name)),
                patch.object(FontCard, "load_preview", return_value=True),
            ):
                catalog.select_category("Display")
                wait_until(
                    lambda: catalog.cards[0].info.text() == "",
                    "A saved specimen was not shown",
                )
            # A specimen of the interface's own font has only a few glyphs. It must not
            # be registered: that swapped the font of the whole window.
            assert "Noto Sans" in catalog.interface_families
            with (
                tempfile.NamedTemporaryFile(suffix=".ttf") as saved,
                patch.object(FontFamily, "path", lambda *_: Path("/nonexistent.ttf")),
                patch.object(FontFamily, "preview_path", lambda *_: Path(saved.name)),
                patch.object(QFontDatabase, "addApplicationFont", return_value=-1) as register,
            ):
                for name in catalog.interface_families:
                    own = FontCard(catalog, FontFamily(name, "Sans Serif", ("400", "700")))
                    assert own.load_preview() and name in own.sample.styleSheet()
                    own.deleteLater()
                register.assert_not_called()
            catalog.select_category("All fonts")
            wait_until(
                lambda: all(card.motion.opacity.opacity() == 1 for card in catalog.cards),
                "Tile animations did not finish",
            )
            assert not window.preview.isVisible()
            if args.screenshots:
                window.grab().save(str(args.screenshots / "fonts.png"))
            catalog.select_category("Monospace")
            catalog.search.setText("JetBrains")
            wait_until(lambda: len(catalog.cards) == 1, "Family filtering failed")
            weight = catalog.cards[0].weight
            assert weight.findData("700i") >= 0
            before = weight.currentIndex()
            event = QWheelEvent(
                QPointF(10, 10),
                QPointF(10, 10),
                QPoint(),
                QPoint(0, -120),
                Qt.NoButton,
                Qt.NoModifier,
                Qt.NoScrollPhase,
                False,
            )
            app.sendEvent(weight, event)
            assert weight.currentIndex() == before, "Wheel changed the font weight"
            catalog.search.setText("no-matching-font-family")
            assert catalog.empty.isVisible()
            # Interrupt close with reopen: stale loading/reveal timers must not hide it.
            catalog.dismiss()
            QTest.qWait(40)
            window.open_font_catalog("font_file_text")
            wait_until(
                lambda: catalog.panel.isVisible() and not catalog.loading_fonts,
                "Reopening during close failed",
            )
            QTest.keyClick(catalog.search, Qt.Key_Escape)
            wait_until(lambda: not catalog.isVisible(), "Escape did not close the modal")
            assert window.preview.isVisible()
            with (
                patch.object(window, "apply_customization") as apply,
                patch.object(window, "browse_customization_font") as browse,
            ):
                window.set_customization_font("font_file", "/tmp/vela-main-font.ttf")
                window.font_controls["font_file_text"].click()
                assert window.font_controls["font_file_text"].property("font_path") == ""
                assert window.font_controls["font_file_text"].text() == "Same as main font"
                apply.assert_not_called()
                browse.assert_called_once_with("font_file_text")
                window.set_customization_font("font_file_text", "/tmp/vela-main-font.ttf")
                assert window.font_controls["font_file_text"].property("font_path") == ""
        finally:
            window.preview.shutdown()
            window.close()
    print(
        "PASS: layout, loader, filtering, wheel safety, interrupted modal, preview restoration, font reuse"
    )


if __name__ == "__main__":
    main()
