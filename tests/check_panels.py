"""Movable side panels: locks, dragging, refusal, cancellation and persistence.

Usage: QT_QPA_PLATFORM=offscreen python3 -B tests/check_panels.py
       [--screenshots DIRECTORY]
"""

import argparse
import os
import sys
import tempfile
import time
from itertools import permutations
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from vela import mangohud
from vela.google_fonts import GoogleFonts
from vela.preview import Preview
from vela.ui import Window

DEFAULT = ["customization", "limiter", "experimental"]


def wait_until(predicate, message, timeout=6):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, message
        QTest.qWait(10)


def place(window, widget):
    return QRect(widget.mapTo(window, QPoint()), widget.size())


def drag(window, source, target, release=True):
    """Drag by the title; the pointer ends in the middle of the target."""
    handle = source.handle
    start = QPoint(60, 25)
    end = handle.mapFromGlobal(target.mapToGlobal(target.rect().center()))
    QTest.mousePress(handle, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(handle, start + QPoint(30, 30))
    QTest.mouseMove(handle, end)
    if release:
        QTest.mouseRelease(handle, Qt.LeftButton, Qt.NoModifier, end)
        QTest.qWait(30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    windows = []

    def launch():
        window = Window()
        windows.append(window)
        window.resize(1400, 900)
        window.show()
        QTest.qWait(100)
        return window, window.panels, *window.panels.panels.values()

    def shot(window, name):
        if args.screenshots:
            window.grab().save(str(args.screenshots / f"{name}.png"))

    with (
        tempfile.TemporaryDirectory(prefix="vela-panels-") as preferences,
        patch.object(Preview, "start"),
        patch.object(GoogleFonts, "refresh"),
        patch.object(mangohud, "discover", return_value=[]),
    ):
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, preferences)
        # Never read the real MangoHud configuration: results must not depend on it.
        os.environ["XDG_CONFIG_HOME"] = preferences
        os.environ["XDG_DATA_HOME"] = preferences
        try:
            window, panels, customization, limiter, experimental = launch()
            every = (customization, limiter, experimental)
            assert panels.order == DEFAULT
            # Locked by default: no handle, so a title drag does nothing.
            assert not any(p.unlocked or p.handle.isVisible() for p in every)
            panels.swap(customization, limiter)
            assert panels.order == DEFAULT, "A locked panel moved"

            # A locked target keeps its place and says why.
            customization.lock.click()
            assert customization.handle.isVisible()
            drag(window, customization, limiter)
            assert panels.order == DEFAULT
            assert window.status.title.text() == "Frame limiter is locked"

            # Unlocked panels swap; edits, dirty state and scrolling survive.
            limiter.lock.click()
            window.fps.setValue(77)
            values, label = window.customization_values(), window.save_config.text()
            anchors = place(window, customization), place(window, limiter)
            drag(window, customization, limiter, release=False)
            assert limiter.hint.state == "target" and experimental.hint.state == "locked"
            assert panels.image.isVisible()
            shot(window, "dragging")
            end = customization.handle.mapFromGlobal(limiter.mapToGlobal(limiter.rect().center()))
            QTest.mouseRelease(customization.handle, Qt.LeftButton, Qt.NoModifier, end)
            QTest.qWait(30)
            assert panels.order == ["limiter", "customization", "experimental"]
            assert panels.dragged is None and panels.image is None
            assert place(window, limiter) == anchors[0], "The left anchor moved"
            assert place(window, customization).topLeft() == anchors[1].topLeft()
            assert window.fps.value() == 77 and window.save_config.text() == label
            assert window.customization_values() == values
            wait_until(lambda: customization.hint.isHidden(), "Highlight did not fade")
            shot(window, "swapped")

            # Escape, a resize and a drop outside every anchor all change nothing.
            before = list(panels.order)
            drag(window, limiter, customization, release=False)
            QTest.keyClick(window, Qt.Key_Escape)
            assert panels.dragged is None and all(p.hint.isHidden() for p in every)
            QTest.mouseRelease(limiter.handle, Qt.LeftButton)
            drag(window, limiter, customization, release=False)
            window.resize(1300, 860)
            QTest.qWait(30)
            assert panels.dragged is None
            QTest.mouseRelease(limiter.handle, Qt.LeftButton)
            drag(window, limiter, window.preview)
            assert panels.order == before

            # Arrow keys on an unlocked padlock; focus stays for the next press.
            window.activateWindow()
            customization.lock.setFocus()
            QTest.keyClick(customization.lock, Qt.Key_Left)
            assert panels.order == DEFAULT
            QTest.qWait(20)
            assert window.focusWidget() is customization.lock

            # Every order fits: nothing overlaps or leaves the column.
            for panel in every:
                panel.lock.setChecked(True)
            for size in ((1060, 600), (1400, 780), (1900, 1400)):
                window.resize(*size)
                for order in permutations(DEFAULT):
                    panels.order = list(order)
                    panels.place()
                    QTest.qWait(20)
                    left, top, bottom = (panels.panels[key] for key in order)
                    assert left.height() == window.height() - 40, (size, order)
                    assert top.geometry().bottom() < bottom.y(), (size, order)
                    assert bottom.geometry().bottom() < bottom.parentWidget().height()
                    assert top.height() >= 240 and bottom.height() >= 240, (size, order)
                    assert all(p.isVisible() and p.width() == 268 for p in every)
                    assert window.apply.visibleRegion().boundingRect().height() or size[1] == 600
                    shot(window, f"{size[1]}-{'-'.join(order)}")

            # The next start restores order and locks.
            panels.order = list(DEFAULT)
            panels.place()
            panels.swap(customization, experimental)
            limiter.lock.setChecked(False)
            window, panels, customization, limiter, experimental = launch()
            assert panels.order == ["experimental", "limiter", "customization"]
            assert customization.unlocked and not limiter.unlocked
            assert not limiter.handle.isVisible()

            # Closing during a drag leaves no filter or floating image.
            drag(window, customization, experimental, release=False)
            window.hide()
            assert panels.dragged is None and panels.image is None

            for broken in ("limiter", "limiter limiter customization", "x y z"):
                window.preferences.setValue("panels/order", broken)
                window, panels, *_ = launch()
                assert panels.order == DEFAULT, broken
        finally:
            for window in windows:
                window.timer.stop()
                window.preview.shutdown()
                window.close()
            app.processEvents()
    print("PASS: panel locks, swapping, refusal, cancel, keyboard, every order, persistence")


if __name__ == "__main__":
    main()
