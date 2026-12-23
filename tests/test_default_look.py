import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vela import default_look, mangohud


def luminance(color):
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in color
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def rgb(code):
    return [int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)]


class DefaultLookTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        environment = patch.dict(os.environ, XDG_DATA_HOME=directory.name)
        environment.start()
        self.addCleanup(environment.stop)
        default_look.content.cache_clear()
        self.addCleanup(default_look.content.cache_clear)

    def test_every_value_reads_back(self):
        with patch.object(default_look, "vela_mangohud_available", return_value=True):
            values = mangohud.look_values(default_look.content())
        for key, value in default_look.LOOK.items():
            self.assertEqual(values[key], value, key)
        self.assertEqual({k for k in mangohud.METRIC_KEYS if values[k]}, set(default_look.METRICS))
        self.assertEqual(mangohud.values_from_content(default_look.content()), (0, "early", True))

    def test_without_vela_mangohud_only_stock_options_are_used(self):
        with patch.object(default_look, "vela_mangohud_available", return_value=False):
            content = default_look.content()
        self.assertNotIn("vela_", content.replace(str(self.data), "").replace("/vela/", "/"))
        self.assertIn("gpu_color=", content)

    def test_font_is_kept_with_its_license_outside_the_package(self):
        path = Path(mangohud.font_values(default_look.content())["font_file"])
        self.assertTrue(path.is_relative_to(self.data))
        self.assertEqual(path.read_bytes(), (default_look.FONT / "600.ttf").read_bytes())
        self.assertIn("SIL OPEN FONT LICENSE", (path.parent / "OFL.txt").read_text())
        # A second start never rewrites a font that MangoHud may have loaded.
        before = path.stat().st_ino
        default_look.install_font()
        self.assertEqual(path.stat().st_ino, before)

    def test_bundled_font_is_used_when_the_data_directory_is_read_only(self):
        with patch("vela.google_fonts.save_file", side_effect=OSError("read-only")):
            self.assertEqual(default_look.install_font(), str(default_look.FONT / "600.ttf"))

    def test_colors_stay_readable_on_the_glass(self):
        look = default_look.LOOK
        glass, alpha = rgb(look["background_color"]), look["background_alpha"]
        names = ("text_color", *mangohud.LABEL_COLORS)
        for scene, minimum in (((150, 175, 200), 4.5), ((255, 255, 255), 3)):
            behind = [g * alpha + s / 255 * (1 - alpha) for g, s in zip(glass, scene)]
            for key in names:
                ratio = (luminance(rgb(look[key])) + 0.05) / (luminance(behind) + 0.05)
                self.assertGreaterEqual(ratio, minimum, (key, scene))

    def test_label_colors_are_written_only_once_changed(self):
        stock = dict(mangohud.LABEL_COLORS)
        self.assertEqual(mangohud.color_values("")["gpu_color"], "2E9762")
        content = mangohud.managed_content("", 0, "early", True, stock)
        self.assertNotIn("gpu_color", content)
        changed = mangohud.managed_content("", 0, "early", True, {**stock, "gpu_color": "8AB8FF"})
        self.assertIn("gpu_color=8AB8FF\n", changed)
        # Going back must override the saved value, not leave it behind.
        restored = mangohud.managed_content(changed, 0, "early", True, stock)
        self.assertEqual(mangohud.color_values(restored)["gpu_color"], "2E9762")


if __name__ == "__main__":
    unittest.main()
