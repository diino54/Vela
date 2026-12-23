"""HDR snapshots distinguish disabled, missing and failed readings."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from vela.hdr import connected_outputs, desktop_report, mutter_outputs, outputs_report
from vela.hdr_dialog import desktop_backend


def kscreen_report(raw):
    return outputs_report(connected_outputs(raw), "KScreen")


class HdrTests(unittest.TestCase):
    def test_enabled_disabled_and_missing(self):
        report = kscreen_report(
            json.dumps(
                {
                    "outputs": [
                        {
                            "name": "DP-1",
                            "connected": True,
                            "enabled": True,
                            "hdr": True,
                            "wcg": True,
                            "sdr-brightness": 203,
                            "currentModeId": "1",
                            "modes": [{"id": "1", "name": "2560x1440", "refreshRate": 144}],
                        },
                        {"name": "HDMI-1", "connected": True, "hdr": False},
                        {"name": "DP-2", "connected": True},
                        {"name": "DP-3", "connected": False, "hdr": True},
                    ]
                }
            )
        )
        self.assertIn("HDR: Enabled", report)
        self.assertIn("HDR: Disabled", report)
        self.assertIn("HDR: Unknown", report)
        self.assertIn("203 nits", report)
        self.assertIn("144 Hz", report)
        self.assertNotIn("DP-3", report)

    def test_invalid_and_empty(self):
        for raw in ("null", "{}", '{"outputs":{}}', '{"outputs":[null]}', "bad"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                kscreen_report(raw)
        self.assertIn("Unknown", kscreen_report('{"outputs":[]}'))
        self.assertIn("Session: Unknown", desktop_report({}, Path("/nonexistent-vela-test")))


def mutter_state(color_mode=None, logical=True):
    properties = {"display-name": {"type": "s", "data": "Panel"}}
    if color_mode is not None:
        properties["color-mode"] = {"type": "u", "data": color_mode}
    spec = ["HDMI-1", "ACR", "X34", "1"]
    current = {"is-current": {"type": "b", "data": True}}
    modes = [
        ["3840x2160@60", 3840, 2160, 60.0, 1.0, [1.0], {}],
        ["3440x1440@240", 3440, 1440, 239.999, 1.0, [1.0], current],
    ]
    logical_monitors = [[0, 0, 1.5, 0, True, [spec], {}]] if logical else []
    return json.dumps({"data": [3, [[spec, modes, properties]], logical_monitors, {}]})


class MutterTests(unittest.TestCase):
    def test_color_modes_never_guess(self):
        report = outputs_report(mutter_outputs(mutter_state(1)), "GNOME Mutter")
        self.assertIn("HDMI-1 · Panel", report)
        self.assertIn("HDR: Enabled", report)
        self.assertIn("Color mode: BT.2100 (HDR)", report)
        self.assertIn("Mode: 3440x1440", report)
        self.assertIn("Scale: 1.5×", report)
        self.assertIn("HDR: Disabled", outputs_report(mutter_outputs(mutter_state(0)), "G"))
        for mode in (None, 2):
            with self.subTest(mode=mode):
                report = outputs_report(mutter_outputs(mutter_state(mode)), "G")
                self.assertIn("HDR: Unknown", report)
                self.assertIn("Wide color gamut: Unknown", report)

    def test_unused_monitor_is_disabled_without_scale(self):
        (output,) = mutter_outputs(mutter_state(0, logical=False))
        self.assertIs(output["enabled"], False)
        self.assertNotIn("scale", output)

    def test_invalid_responses(self):
        for raw in ("bad", "{}", '{"data": null}', '{"data": [1, [[null]], [], {}]}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                mutter_outputs(raw)

    def test_backend_follows_desktop(self):
        with patch("vela.hdr_dialog.shutil.which", side_effect=lambda name: "/bin/" + name):
            self.assertEqual(desktop_backend({"XDG_CURRENT_DESKTOP": "GNOME"})[0], "GNOME Mutter")
            self.assertEqual(
                desktop_backend({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"})[0], "GNOME Mutter"
            )
            self.assertEqual(desktop_backend({"XDG_CURRENT_DESKTOP": "KDE"})[0], "KScreen")
        with patch("vela.hdr_dialog.shutil.which", side_effect=lambda name: None):
            self.assertIsNone(desktop_backend({"XDG_CURRENT_DESKTOP": "GNOME"}))
