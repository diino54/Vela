"""Committed native binaries must match the hashes recorded beside them."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vela import runtime


class NativeMetadataTest(unittest.TestCase):
    def test_mangohud_libraries_match_build_metadata(self):
        if not runtime.available():
            self.skipTest("Vela MangoHud libraries are not built")
        self.assertEqual(runtime.library_problems(), [])

    def test_reshade_runtimes_match_build_metadata(self):
        directory = ROOT / "vela/native/reshade"
        metadata = json.loads((directory / "BUILD.json").read_text())
        self.assertEqual(set(metadata["sha256"]), {"32", "64"})
        for bits, expected in metadata["sha256"].items():
            with self.subTest(bits=bits):
                data = (directory / f"ReShade{bits}.dll").read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), expected)

    def test_mismatched_and_missing_libraries_are_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.assertEqual(
                runtime.library_problems(directory), ["BUILD.json is missing or unreadable"]
            )
            hashes = {}
            for name in runtime.LIBRARIES:
                (directory / name).write_bytes(name.encode())
                hashes[name] = hashlib.sha256(name.encode()).hexdigest()
            (directory / "BUILD.json").write_text(json.dumps({"sha256": hashes}))
            self.assertEqual(runtime.library_problems(directory), [])
            (directory / "libMangoHud.so").write_bytes(b"rebuilt without metadata")
            (directory / "libMangoHud_shim.so").unlink()
            self.assertEqual(
                runtime.library_problems(directory),
                [
                    "libMangoHud.so does not match BUILD.json",
                    "libMangoHud_shim.so is missing",
                ],
            )


if __name__ == "__main__":
    unittest.main()
