"""Uninstall boundaries, exercised with a temporary HOME only."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Uninstall(unittest.TestCase):
    def uninstall(self, home, working_directory, **environment):
        outside = ("XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME")
        env = {key: value for key, value in os.environ.items() if key not in outside}
        env.update(HOME=str(home), **environment)
        subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/install.py"), "--uninstall"],
            cwd=working_directory,
            env=env,
            check=True,
            capture_output=True,
        )

    def test_downloaded_fonts_survive(self):
        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary) / ".local/share/vela"
            (data / "vela").mkdir(parents=True)
            (data / "vela/ui.py").write_text("")
            font = data / "fonts/inter/inter-400.ttf"
            font.parent.mkdir(parents=True)
            font.write_bytes(b"font")
            self.uninstall(temporary, temporary)
            self.assertFalse((data / "vela").exists())
            self.assertEqual(font.read_bytes(), b"font")

    def test_cache_goes_and_preferences_stay(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / ".cache/vela/google-fonts"
            cache.mkdir(parents=True)
            preferences = Path(temporary) / ".config/Vela/Vela.conf"
            preferences.parent.mkdir(parents=True)
            preferences.write_text("[General]\n")
            self.uninstall(temporary, temporary)
            self.assertFalse(cache.parent.exists())
            self.assertTrue(cache.parent.parent.is_dir())
            self.assertTrue(preferences.exists())

    def test_empty_data_home_does_not_mean_working_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            checkout = Path(temporary) / "checkout"
            (checkout / "vela/vela").mkdir(parents=True)
            installed = Path(temporary) / ".local/share/vela/vela"
            installed.mkdir(parents=True)
            self.uninstall(temporary, checkout, XDG_DATA_HOME="")
            self.assertTrue((checkout / "vela/vela").is_dir())
            self.assertFalse(installed.parent.exists())


if __name__ == "__main__":
    unittest.main()
