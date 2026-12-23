"""Limits, game files, scans and error texts; every file is temporary."""

import errno
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vela import mangohud
from vela.settings import explain, user_path


def saved_limit(path):
    # MangoHud uses the last line of an option; the block Vela writes ends the file.
    lines = path.read_text().splitlines()
    return [line for line in lines if line.startswith("fps_limit=")][-1]


class LimitTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.file = self.folder / "MangoHud.conf"

    def test_saving_a_look_keeps_every_limit(self):
        self.file.write_text("fps_limit=60,30,0\nfont_size=22\n")
        mangohud.save_appearance(self.file, {"font_size": 30})
        self.assertEqual(saved_limit(self.file), "fps_limit=60,30,0")

    def test_the_last_line_counts_and_broken_parts_are_dropped(self):
        self.assertEqual(mangohud.fps_limits("fps_limit=60\nfps_limit=90:x+45 # two\n"), [90, 45])
        self.assertEqual(mangohud.fps_limits("fps_limit=-5,2000,nan\n"), [])
        self.assertEqual(mangohud.fps_limits("font_size=22\n"), [])

    def test_a_listed_limit_becomes_active_without_losing_the_others(self):
        self.assertEqual(mangohud.with_limit([60, 30, 0], 30), [30, 0, 60])
        self.assertEqual(mangohud.with_limit([60, 30, 0], 75), [75, 30, 0])
        self.assertEqual(mangohud.with_limit([60], 75), [75])
        self.assertEqual(mangohud.with_limit([], 0), [0])

    def test_apply_changes_only_the_active_limit(self):
        self.file.write_text("fps_limit=60,30\n")
        game = mangohud.Session(7, "7", "Game", self.folder, self.file, True)
        with (
            patch.object(mangohud, "inspect", return_value=game),
            patch.object(mangohud, "discover", return_value=[game]),
        ):
            self.assertEqual(mangohud.apply(game, 75), self.file)
        self.assertEqual(saved_limit(self.file), "fps_limit=75,30")


class SessionTests(unittest.TestCase):
    def test_a_named_file_replaces_the_profile(self):
        folder, own = Path("/c"), Path("/own.conf")
        self.assertEqual(mangohud.Session(1, "1", "Game", folder, own, True).config, own)
        self.assertIsNone(mangohud.Session(1, "1", "Game", folder, None, True).config)
        by_name = mangohud.Session(1, "1", "Game", folder, own, False)
        self.assertEqual(by_name.config, by_name.profile)

    def test_programs_vela_can_control_come_first(self):
        sessions = {
            1: mangohud.Session(1, "1", "explorer.exe", Path("/c"), None, False, "No file."),
            2: mangohud.Session(2, "2", "zombie.exe", Path("/c"), Path("/c/f"), False),
        }
        found = iter([*sessions.values()])
        with (
            tempfile.TemporaryDirectory(),
            patch.object(mangohud, "inspect", side_effect=lambda pid: next(found, None)),
            patch.object(mangohud, "_without", {}),
        ):
            names = [session.name for session in mangohud.discover()]
        self.assertEqual(names, ["zombie.exe", "explorer.exe"])

    def test_settled_programs_are_not_read_again_at_every_scan(self):
        with (
            patch.object(mangohud, "_without", {}),
            patch.object(mangohud, "SETTLED", -1),
            patch.object(mangohud, "inspect", return_value=None) as inspect,
        ):
            mangohud.discover()
            first = {call.args[0] for call in inspect.call_args_list}
            inspect.reset_mock()
            mangohud.discover()
            again = {call.args[0] for call in inspect.call_args_list}
        self.assertTrue(first)
        self.assertFalse(first & again)


class ErrorTextTests(unittest.TestCase):
    def test_system_errors_are_plain_sentences(self):
        for error, expected in (
            (PermissionError(errno.EACCES, "x", "/a/b.conf"), "permission to use b.conf"),
            (IsADirectoryError(errno.EISDIR, "x", "/a/b"), "b is a folder"),
            (OSError(errno.ENOSPC, "x"), "The disk is full."),
            (OSError(errno.EACCES, "x"), "permission to use the file"),
            (OSError(errno.EROFS, "x"), "The file is on a read-only disk."),
            (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "x"), "not plain UTF-8"),
        ):
            self.assertIn(expected, explain(error))
            self.assertNotIn("Errno", explain(error))
        with self.assertRaises(json.JSONDecodeError) as caught:
            json.loads("{")
        self.assertIn("damaged", explain(caught.exception))
        self.assertEqual(explain(ValueError("Vela's own words.")), "Vela's own words.")

    def test_an_unknown_home_folder_is_an_invalid_path(self):
        with self.assertRaisesRegex(ValueError, "home folder"):
            user_path("~no-such-user-here/game.exe")


if __name__ == "__main__":
    unittest.main()
