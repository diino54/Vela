"""vela-mangohud must hand Steam's launch chain over intact."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vela import runtime


@unittest.skipUnless(runtime.available(), "Vela MangoHud libraries are not built")
class LauncherTest(unittest.TestCase):
    def launch(self, cache, script, **kwargs):
        env = dict(os.environ, XDG_CACHE_HOME=cache, PYTHONPATH=str(ROOT))
        return subprocess.Popen(
            [sys.executable, "-B", "-m", "vela.runtime", "--", "/bin/sh", "-c", script],
            env=env,
            stdout=subprocess.PIPE,
            text=True,
            **kwargs,
        )

    def test_exec_keeps_inherited_descriptors_and_pid(self):
        # Steam's launch client forwards a descriptor (--forward-fd) that
        # steam-launch-wrapper reads; closing it hung games indefinitely.
        read_end, write_end = os.pipe()
        try:
            with tempfile.TemporaryDirectory() as cache:
                process = self.launch(
                    cache,
                    f'test -e /proc/self/fd/{write_end} && echo "$$"',
                    pass_fds=(write_end,),
                )
                output, _ = process.communicate(timeout=20)
        finally:
            os.close(read_end)
            os.close(write_end)
        self.assertEqual(process.returncode, 0, "the inherited descriptor was closed")
        self.assertEqual(output.strip(), str(process.pid), "the game did not replace the launcher")

    def test_manifest_is_stable_and_complete(self):
        with tempfile.TemporaryDirectory() as cache:
            for _ in range(2):
                process = self.launch(cache, 'printf %s "$VK_ADD_LAYER_PATH"')
                output, _ = process.communicate(timeout=20)
                self.assertEqual(process.returncode, 0)
            directory = Path(output.split(os.pathsep)[0])
            self.assertTrue(directory.is_relative_to(cache))
            self.assertEqual([path.name for path in directory.iterdir()], ["Vela-MangoHud.json"])
            layer = json.loads((directory / "Vela-MangoHud.json").read_text())["layer"]
            self.assertEqual(
                layer["library_path"], str(runtime.library_directory() / "libMangoHud.so")
            )

    def test_shim_is_preloaded_after_existing_libraries(self):
        # Before Steam's gameoverlayrenderer.so the shim hangs every process.
        with tempfile.TemporaryDirectory() as directory:
            env = runtime.environment(
                directory,
                {"LD_PRELOAD": "/steam/gameoverlayrenderer.so:/usr/lib/libMangoHud_shim.so"},
            )
        self.assertEqual(
            env["LD_PRELOAD"].split(),
            [
                "/steam/gameoverlayrenderer.so",
                str(runtime.library_directory() / "libMangoHud_shim.so"),
            ],
        )

    def test_missing_command_fails_without_hanging(self):
        with tempfile.TemporaryDirectory() as cache:
            env = dict(os.environ, XDG_CACHE_HOME=cache, PYTHONPATH=str(ROOT))
            result = subprocess.run(
                [sys.executable, "-B", "-m", "vela.runtime", "--", "/nonexistent/game"],
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
        self.assertEqual(result.returncode, 127)
        self.assertIn("/nonexistent/game", result.stderr)


if __name__ == "__main__":
    unittest.main()
