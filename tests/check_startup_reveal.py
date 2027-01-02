"""Startup entrance: covered first frame, exact end state, and interruptions.

Usage: QT_QPA_PLATFORM=offscreen python3 -B tests/check_startup_reveal.py
       [--screenshots DIRECTORY]
"""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QFont, QFontDatabase, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from vela import default_look, mangohud
from vela.google_fonts import GoogleFonts
from vela.preview import Preview
from vela.startup import DURATION, STAGGER, StartupReveal
from vela.theme import UI_FONT
from vela.ui import Window


def wait_until(predicate, message, timeout=6):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, message
        QTest.qWait(5)


def pin_font():
    """Without Noto Sans use Vela's bundled typeface, not whatever the system offers.

    Qt draws light text of OpenType/CFF fonts, such as Inter, brighter on an opaque
    widget than on a transparent image, so cached and live text could never be equal.
    """
    font = QFontDatabase.addApplicationFont(str(default_look.FONT / "600.ttf"))
    QFont.insertSubstitutions(UI_FONT, QFontDatabase.applicationFontFamilies(font))


def compare(covered, live):
    """Allow only rounding: glass, its controls and their text each add up to 1/255."""
    images = [image.toImage().convertToFormat(QImage.Format_RGB888) for image in (covered, live)]
    assert images[0].size() == images[1].size()
    differences = []
    for y in range(images[0].height()):
        first, second = (bytes(image.constScanLine(y)) for image in images)
        if first != second:
            differences += [abs(a - b) for a, b in zip(first, second) if a != b]
    assert max(differences, default=0) <= 3, (len(differences), max(differences))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    app = QApplication([])
    pin_font()
    windows = []

    def launch():
        window = Window()
        window.resize(1400, 780)
        reveal = StartupReveal(window, window.entrance_columns)
        window.ended = []
        reveal.destroyed.connect(lambda: window.ended.append(time.monotonic()))
        window.show()
        windows.append(window)
        return window, reveal

    with (
        tempfile.TemporaryDirectory(prefix="vela-startup-") as preferences,
        patch.object(Preview, "start"),
        patch.object(GoogleFonts, "refresh"),
        patch.object(mangohud, "discover", return_value=[]),
    ):
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, preferences)
        # Never read the real MangoHud configuration: results must not depend on it.
        os.environ["XDG_CONFIG_HOME"] = preferences
        os.environ["XDG_DATA_HOME"] = preferences
        try:
            # Full run: monotonic progress, then exactly the live interface.
            window, reveal = launch()
            painted = []
            paint = reveal.motion.valueChanged
            paint.connect(lambda value: painted.append((time.monotonic(), float(value))))
            wait_until(lambda: painted, "Entrance did not start")
            for index, moment in enumerate((60, 200, 340, 500)):
                wait_until(lambda: painted[-1][1] >= moment, "Entrance stalled")
                if args.screenshots:
                    args.screenshots.mkdir(parents=True, exist_ok=True)
                    window.grab().save(str(args.screenshots / f"entrance-{index}.png"))
            wait_until(lambda: window.ended, "Cover was not removed")
            assert [v for _, v in painted] == sorted(v for _, v in painted)
            assert painted[-1][1] == DURATION + STAGGER * (len(window.entrance_columns) - 1)
            gaps = [b[0] - a[0] for a, b in zip(painted, painted[1:])]
            print(f"frames {len(painted)}, longest gap {max(gaps) * 1000:.0f} ms")
            final = window.grab()
            if args.screenshots:
                final.save(str(args.screenshots / "entrance-final.png"))

            # A resize recaptures: the last cached frame must equal live widgets.
            window, reveal = launch()
            wait_until(lambda: reveal.elapsed > 0, "Entrance did not start")
            window.resize(1200, 700)
            wait_until(lambda: not reveal.capture_timer.isActive(), "No recapture")
            QTest.qWait(20)
            assert (
                reveal.size() == window.size()
                and reveal.motion.state() == reveal.motion.State.Running
            )
            reveal.motion.pause()
            reveal.capture()
            reveal.motion.pause()
            reveal.elapsed = 10000.0
            covered = window.grab()
            reveal.finish()
            compare(covered, window.grab())

            # Input reaches the real control and removes the cover at once.
            window, reveal = launch()
            wait_until(lambda: reveal.elapsed > 0, "Entrance did not start")
            QTest.keyClick(window, Qt.Key_A)
            assert not reveal.done, "A stray key cut the entrance off"
            tab = window.page_tabs.buttons["Colors"]
            QTest.mouseClick(tab, Qt.LeftButton)
            assert reveal.done and tab.isChecked()
            wait_until(lambda: window.ended, "Cover survived a click")

            # Hiding before the first frame leaves no cover or filter behind.
            window, reveal = launch()
            window.hide()
            assert reveal.done
            wait_until(lambda: window.ended, "Cover survived hiding")
            QTest.qWait(50)
        finally:
            for window in windows:
                window.timer.stop()
                window.preview.shutdown()
                window.close()
            app.processEvents()
    print("PASS: startup entrance, resize, click-through and early hide")


if __name__ == "__main__":
    main()
