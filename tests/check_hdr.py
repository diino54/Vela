"""Owned Qt modal with a local subprocess fixture; no desktop queries or settings writes."""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# The KScreen scenarios must not depend on the desktop running the check.
os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QProcess, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from vela import mangohud
from vela.metric_cards import MetricCard
from vela.preview import Preview
from vela.ui import Window

MUTTER_PANEL = ["DP-2", "ACR", "X34", "1"]
MUTTER = json.dumps(
    {
        "type": "ua((ssss)a(siiddada{sv})a{sv})a(iiduba(ssss)a{sv})a{sv}",
        "data": [
            7,
            [
                [
                    MUTTER_PANEL,
                    [
                        [
                            "2560x1440@165",
                            2560,
                            1440,
                            165.0,
                            1.0,
                            [1.0],
                            {"is-current": {"type": "b", "data": True}},
                        ]
                    ],
                    {
                        "display-name": {"type": "s", "data": "Test Panel"},
                        "color-mode": {"type": "u", "data": 1},
                    },
                ]
            ],
            [[0, 0, 1.25, 0, True, [MUTTER_PANEL], {}]],
            {},
        ],
    }
)

app = QApplication([])
with (
    tempfile.TemporaryDirectory() as temp,
    patch.object(Preview, "start"),
    patch.object(mangohud, "discover", return_value=[]),
):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, temp)
    # Never read the real MangoHud configuration: results must not depend on it.
    os.environ["XDG_CONFIG_HOME"] = temp
    os.environ["XDG_DATA_HOME"] = temp
    w = Window()
    w.timer.stop()
    w.show()
    d = w.hdr_dialog
    helper = Path(temp) / "kscreen-fixture"
    helper.write_text(
        '#!/usr/bin/env python3\nprint(\'{"outputs":[{"name":"DP-1","connected":true,"hdr":true,"wcg":true}]}\')\n'
    )
    helper.chmod(0o755)
    with patch("vela.hdr_dialog.shutil.which", return_value=str(helper)):
        w.open_hdr()
        for _ in range(100):
            QTest.qWait(20)
            if not d.pending:
                break
        QTest.qWait(450)
        assert "HDR: Enabled" in d.report.toPlainText(), d.report.toPlainText()
        assert any(
            card.accessibleName() == "HDR Status: Enabled"
            for card in d.card_body.findChildren(MetricCard)
        )
        assert not w.preview.isVisible()
        assert d.panel.width() <= 900 and d.panel.height() <= 680
        d.copy_report()
        assert "HDR: Enabled" in app.clipboard().text()
        if "--screenshots" in sys.argv:
            w.grab().save("/tmp/vela-hdr-diagnostics.png")
        d.dismiss()
        QTest.qWait(350)
        assert w.preview.isVisible()
    with patch("vela.hdr_dialog.shutil.which", return_value=None):
        d.open()
        QTest.qWait(450)
        assert "Unknown" in d.report.toPlainText() and d.refresh.isEnabled()
        cards = d.card_body.findChildren(MetricCard)
        assert any(card.accessibleName() == "HDR Status: Unknown" for card in cards)
        assert not any(card.accessibleName() == "HDR Status: Enabled" for card in cards)
        d.dismiss()
        QTest.qWait(350)
    os.environ["XDG_CURRENT_DESKTOP"] = "GNOME"
    helper.write_text(
        "#!/usr/bin/env python3\nimport sys\n"
        "assert 'GetCurrentState' in sys.argv, sys.argv\n"
        f"print({MUTTER!r})\n"
    )
    with patch("vela.hdr_dialog.shutil.which", return_value=str(helper)):
        d.open()
        for _ in range(100):
            QTest.qWait(20)
            if not d.pending:
                break
        QTest.qWait(450)
        text = d.report.toPlainText()
        assert "DESKTOP HDR · GNOME Mutter" in text and "HDR: Enabled" in text, text
        assert "Color mode: BT.2100 (HDR)" in text and "Scale: 1.25×" in text, text
        assert any(
            card.accessibleName() == "HDR Status: Enabled"
            for card in d.card_body.findChildren(MetricCard)
        )
        d.dismiss()
        QTest.qWait(350)
    os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
    helper.write_text("#!/usr/bin/env python3\nimport time\ntime.sleep(10)\n")
    with patch("vela.hdr_dialog.shutil.which", return_value=str(helper)):
        d.open()
        QTest.qWait(450)
        d.expired()
        QTest.qWait(100)
        assert "timed out" in d.status.text() and not d.pending
        assert d.process.state() == QProcess.NotRunning
        d.refresh.click()
        QTest.qWait(100)
        d.dismiss()
        QTest.qWait(350)
        assert d.process.state() == QProcess.NotRunning
    w.close()
print(
    "PASS: HDR snapshot, GNOME Mutter source, unknown fallback, timeout, copy, modal lifecycle and process cleanup"
)
