import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vela import mangohud, runtime


class BackgroundTests(unittest.TestCase):
    def test_blur_roundtrip_and_disable(self):
        base = "position=top-right\nbackground_alpha=0.4\n"
        content = mangohud.managed_content(base, 60, "early", True, {"vela_background_blur": 12})
        self.assertEqual(mangohud.appearance_values(content)["vela_background_blur"], 12)
        self.assertTrue(content.startswith(base))
        self.assertEqual(
            content,
            mangohud.managed_content(content, 60, "early", True, {"vela_background_blur": 12}),
        )
        off = mangohud.managed_content(content, 60, "early", True, {"vela_background_blur": 0})
        self.assertEqual(mangohud.appearance_values(off)["vela_background_blur"], 0)
        default = mangohud.managed_content("", 0, "early", True, {"vela_background_blur": 0})
        self.assertNotIn("vela_background_blur", default)
        for value in (-1, 33, float("nan"), float("inf"), "12"):
            with self.subTest(value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {"vela_background_blur": value})

    def test_padding_roundtrip_and_validation(self):
        base = "position=top-right\nwidth=360\ncustom=1\n"
        content = mangohud.managed_content(base, 60, "early", True, {"vela_padding": 24})
        self.assertEqual(mangohud.appearance_values(content)["vela_padding"], 24)
        self.assertTrue(content.startswith(base))
        self.assertEqual(
            content, mangohud.managed_content(content, 60, "early", True, {"vela_padding": 24})
        )
        zero = mangohud.managed_content(content, 60, "early", True, {"vela_padding": 0})
        self.assertEqual(mangohud.appearance_values(zero)["vela_padding"], 0)
        self.assertIn("vela_padding=0", zero)
        default = mangohud.managed_content("", 0, "early", True, {"vela_padding": 5})
        self.assertNotIn("vela_padding", default)
        for value in (-1, 65, float("nan"), float("inf"), "12"):
            with self.subTest(value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {"vela_padding": value})

    def test_appearance_preserves_explicit_position(self):
        base = "position=bottom-right\noffset_x=25\noffset_y=40\nhud_no_margin\n"
        content = mangohud.managed_content(
            base,
            60,
            "early",
            True,
            {
                "vela_shadow_alpha": 0.7,
                "vela_shadow_blur": 40,
                "vela_shadow_offset_x": -30,
                "text_color": "FFFFFF",
            },
        )
        self.assertTrue(content.startswith(base))

    def test_roundtrip_and_disable(self):
        options = {"vela_background_noise": 0.12, "vela_shadow_alpha": 0.5}
        content = mangohud.managed_content("unrelated=1\n", 60, "early", True, options)
        self.assertEqual(mangohud.appearance_values(content)["vela_background_noise"], 0.12)
        self.assertEqual(mangohud.appearance_values(content)["vela_shadow_alpha"], 0.5)
        self.assertEqual(content, mangohud.managed_content(content, 60, "early", True, options))
        disabled = mangohud.managed_content(content, 60, "early", True, dict.fromkeys(options, 0))
        self.assertEqual(mangohud.appearance_values(disabled)["vela_background_noise"], 0)
        self.assertEqual(mangohud.appearance_values(disabled)["vela_shadow_alpha"], 0)
        self.assertIn("unrelated=1", disabled)

    def test_stock_defaults_have_no_custom_keys(self):
        content = mangohud.managed_content(
            "", 0, "early", True, {"vela_background_noise": 0, "vela_shadow_alpha": 0}
        )
        self.assertNotIn("vela_background_", content)

    def test_border_roundtrip_and_defaults(self):
        options = {
            "vela_border_color": "4187eb",
            "vela_border_width": 1.5,
            "vela_border_alpha": 0.35,
        }
        content = mangohud.managed_content("custom=1\n", 45, "late", True, options)
        self.assertEqual(mangohud.color_values(content)["vela_border_color"], "4187EB")
        self.assertEqual(mangohud.appearance_values(content)["vela_border_width"], 1.5)
        self.assertEqual(mangohud.appearance_values(content)["vela_border_alpha"], 0.35)
        self.assertEqual(content, mangohud.managed_content(content, 45, "late", True, options))
        disabled = mangohud.managed_content(content, 45, "late", True, {"vela_border_width": 0})
        self.assertEqual(mangohud.appearance_values(disabled)["vela_border_width"], 0)
        self.assertEqual(mangohud.color_values(disabled)["vela_border_color"], "4187EB")
        default = mangohud.managed_content(
            "",
            0,
            "early",
            True,
            {"vela_border_width": 0, "vela_border_alpha": 1, "vela_border_color": "414141"},
        )
        self.assertNotIn("vela_border_", default)

    def test_capsule_roundtrip_and_defaults(self):
        options = {"vela_capsule": 1, "vela_capsule_pinned": 1}
        content = mangohud.managed_content("custom=1\n", 45, "late", True, options)
        values = mangohud.text_values(content)
        self.assertTrue(values["vela_capsule"])
        self.assertTrue(values["vela_capsule_pinned"])
        self.assertEqual(content, mangohud.managed_content(content, 45, "late", True, options))
        # Turning it off after it was saved writes an explicit override.
        off = mangohud.managed_content(content, 45, "late", True, {"vela_capsule": 0})
        self.assertIn("vela_capsule=0", off)
        self.assertFalse(mangohud.text_values(off)["vela_capsule"])
        default = mangohud.managed_content(
            "", 0, "early", True, {"vela_capsule": 0, "vela_capsule_pinned": 0}
        )
        self.assertNotIn("vela_capsule", default)
        for value in (2, -1, "1"):
            with self.subTest(value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {"vela_capsule": value})

    def test_retired_section_switch_is_dropped(self):
        # The section layout is the only classic layout; an old opt-out goes away.
        self.assertNotIn("vela_sections", mangohud.text_values("vela_sections=0\n"))
        for appearance in (None, {"vela_sections": 0}):
            with self.subTest(appearance=appearance):
                content = mangohud.managed_content(
                    "vela_sections=0\nkeep=1\n", 0, "early", True, appearance
                )
                self.assertNotIn("vela_sections", content)
                self.assertIn("keep=1\n", content)

    def test_outline_switch_and_thickness_are_one_setting(self):
        # Older saves, bare switches and comments: off reads as 0 px.
        for content, expected in (
            ("", 1.5),
            ("text_outline\n", 1.5),
            ("text_outline=1\ntext_outline_thickness=2\n", 2),
            ("text_outline=0\ntext_outline_thickness=2\n", 0),
            ("text_outline = false # off\n", 0),
            ("text_outline_thickness=0\n", 0),
        ):
            with self.subTest(content=content):
                values = mangohud.appearance_values(content)
                self.assertEqual(values["text_outline_thickness"], expected)
                # Saving something else keeps what the HUD looked like.
                saved = mangohud.managed_content(content, 0, "early", True)
                values = mangohud.appearance_values(saved)
                self.assertEqual(values["text_outline_thickness"], expected)
        off = mangohud.managed_content("", 0, "early", True, {"text_outline_thickness": 0})
        self.assertIn("text_outline_thickness=0\ntext_outline=0\n", off)
        on = mangohud.managed_content(off, 0, "early", True, {"text_outline_thickness": 2})
        self.assertIn("text_outline_thickness=2\n", on)
        self.assertNotIn("text_outline=", on)

    def test_capsule_demo_is_preview_only_counter(self):
        content = mangohud.managed_content("", 0, "early", True, {"vela_capsule_demo": 3})
        self.assertIn("vela_capsule_demo=3\n", content)
        # Zero is the default and a re-read never carries the counter over.
        self.assertNotIn(
            "vela_capsule_demo",
            mangohud.managed_content("", 0, "early", True, {"vela_capsule_demo": 0}),
        )
        self.assertNotIn(
            "vela_capsule_demo", mangohud.managed_content(content, 0, "early", True, {})
        )
        for value in (-1, 1.5, True, "2"):
            with self.subTest(value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {"vela_capsule_demo": value})

    def test_capsule_options_and_shortcut(self):
        defaults = {
            "vela_capsule_animations": 1,
            "vela_capsule_events": 1,
            "vela_capsule_toggle": mangohud.CAPSULE_TOGGLE_DEFAULT,
        }
        # Defaults (on, Shift_L+F8) keep the file free of these keys.
        self.assertNotIn("vela_capsule_", mangohud.managed_content("", 0, "early", True, defaults))
        options = {
            "vela_capsule_animations": 0,
            "vela_capsule_events": 0,
            "vela_capsule_toggle": "Control_L+Alt_L+h",
        }
        content = mangohud.managed_content("", 0, "early", True, options)
        self.assertIn("vela_capsule_toggle=Control_L+Alt_L+h\n", content)
        self.assertFalse(mangohud.text_values(content)["vela_capsule_animations"])
        self.assertFalse(mangohud.text_values(content)["vela_capsule_events"])
        self.assertEqual(
            mangohud.shortcut_values(content)["vela_capsule_toggle"], "Control_L+Alt_L+h"
        )
        # Back to the defaults after a save writes explicit overrides.
        restored = mangohud.managed_content(content, 0, "early", True, defaults)
        self.assertIn("vela_capsule_animations=1", restored)
        self.assertIn("vela_capsule_toggle=Shift_L+F8", restored)
        self.assertEqual(
            mangohud.shortcut_values("vela_capsule_toggle=a+b\nfps=1\n")["vela_capsule_toggle"],
            "a+b",
        )
        # Unparseable values on disk fall back to the default.
        self.assertEqual(
            mangohud.shortcut_values("vela_capsule_toggle=a b\n")["vela_capsule_toggle"],
            mangohud.CAPSULE_TOGGLE_DEFAULT,
        )
        for value in ("", "a b", "F8\nfps_limit=0", "a+b+c+d+e", 8):
            with self.subTest(value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {"vela_capsule_toggle": value})

    def test_invalid_border_values(self):
        for key, value in (
            ("vela_border_width", -1),
            ("vela_border_width", 9),
            ("vela_border_alpha", 1.1),
            ("vela_border_width", float("nan")),
            ("vela_border_color", "invalid"),
            ("vela_border_color", "FFFFFF\nfps_limit=0"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {key: value})

    def test_invalid_effects_rejected(self):
        for value in (-1, 1.1, float("nan"), float("inf"), "0.1"):
            with self.subTest(value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {"vela_background_noise": value})

    def test_save_preserves_limiter_inode_and_effects(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "game.conf"
            path.write_text("fps_limit=45\ncustom_option=1\n")
            inode = path.stat().st_ino
            mangohud.save_appearance(
                path, {"vela_background_noise": 0.08, "vela_shadow_alpha": 0.5}
            )
            content = path.read_text()
            self.assertEqual(path.stat().st_ino, inode)
            self.assertEqual(mangohud.values_from_content(content)[0], 45)
            self.assertIn("custom_option=1", content)
            self.assertEqual(mangohud.appearance_values(content)["vela_shadow_alpha"], 0.5)

    def test_shadow_roundtrip_and_retired_frost(self):
        options = {
            "vela_shadow_alpha": 0.6,
            "vela_shadow_blur": 24,
            "vela_shadow_offset_x": -12,
            "vela_shadow_offset_y": 8,
            "vela_shadow_color": "4187eb",
            "vela_background_frost": 1,
        }
        content = mangohud.managed_content(
            "vela_background_frost=1\nkeep=1\n", 60, "early", True, options
        )
        self.assertNotIn("vela_background_frost", content)
        self.assertIn("keep=1", content)
        values = mangohud.appearance_values(content)
        self.assertEqual(values["vela_shadow_offset_x"], -12)
        self.assertEqual(values["vela_shadow_blur"], 24)
        self.assertEqual(mangohud.color_values(content)["vela_shadow_color"], "4187EB")
        self.assertEqual(content, mangohud.managed_content(content, 60, "early", True, options))
        for key, value in (
            ("vela_shadow_alpha", 1.1),
            ("vela_shadow_blur", -1),
            ("vela_shadow_blur", 41),
            ("vela_shadow_offset_x", -41),
            ("vela_shadow_offset_y", float("nan")),
            ("vela_shadow_color", "oops"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(mangohud.ControlError):
                mangohud.managed_content("", 0, "early", True, {key: value})
        defaults = mangohud.managed_content(
            "",
            0,
            "early",
            True,
            {
                "vela_shadow_alpha": 0,
                "vela_shadow_blur": 16,
                "vela_shadow_offset_x": 2,
                "vela_shadow_offset_y": 2,
                "vela_shadow_color": "000000",
            },
        )
        self.assertNotIn("vela_shadow_", defaults)

    def test_shadow_offset_default(self):
        x, y, alpha = "vela_shadow_offset_x", "vela_shadow_offset_y", "vela_shadow_alpha"

        def offset(content):
            values = mangohud.appearance_values(content)
            return values[x], values[y]

        # A configuration without a shadow starts 2 px right and 2 px down.
        self.assertEqual(offset(""), (2, 2))
        self.assertEqual(offset("vela_shadow_alpha=0\n"), (2, 2))
        # Files that relied on the renderer's 0 / 4 px keep it.
        self.assertEqual(offset("vela_shadow_alpha=0.3\n"), (0, 4))
        self.assertEqual(offset("vela_shadow_alpha=0.3\nvela_shadow_offset_x=4\n"), (4, 4))
        # The renderer does not know the new default: a visible shadow names it.
        enabled = mangohud.managed_content("", 0, "early", True, {alpha: 0.3, x: 2, y: 2})
        self.assertIn(f"{x}=2\n{y}=2\n", enabled)
        # Whatever is saved reads back unchanged, and saving again is stable.
        for start in ("", "vela_shadow_alpha=0.3\n", "vela_shadow_offset_x=4\n"):
            for opacity in (0, 0.3):
                for pair in ((0, 4), (2, 2), (0, 2), (2, 4), (0, 0), (5, 2), (-3, 4)):
                    with self.subTest(start=start, opacity=opacity, pair=pair):
                        options = {alpha: opacity, x: pair[0], y: pair[1]}
                        saved = mangohud.managed_content(start, 0, "early", True, options)
                        self.assertEqual(offset(saved), pair)
                        self.assertEqual(
                            saved, mangohud.managed_content(saved, 0, "early", True, options)
                        )

    def test_launcher_preserves_other_layers_and_environment(self):
        base = {
            "VK_INSTANCE_LAYERS": "VK_LAYER_OTHER:VK_LAYER_MANGOHUD_overlay_x86_64",
            "VK_ADD_LAYER_PATH": "/other/layers",
            "LD_PRELOAD": "/other.so:/old/libMangoHud_shim.so",
        }
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(runtime, "available", return_value=True),
        ):
            env = runtime.environment(directory, base)
            manifest = json.loads((Path(directory) / "Vela-MangoHud.json").read_text())
            self.assertEqual(env["DISABLE_MANGOHUD"], "1")
            self.assertIn("VK_LAYER_OTHER", env["VK_INSTANCE_LAYERS"])
            self.assertNotIn(":VK_LAYER_MANGOHUD_overlay_", env["VK_INSTANCE_LAYERS"])
            self.assertIn("/other.so", env["LD_PRELOAD"])
            self.assertNotIn("/old/", env["LD_PRELOAD"])
            self.assertEqual(manifest["layer"]["name"], env["VK_INSTANCE_LAYERS"].split(":")[-1])
            self.assertTrue(env["VK_ADD_LAYER_PATH"].endswith(":/other/layers"))
            self.assertNotIn("DISABLE_MANGOHUD", base)


if __name__ == "__main__":
    unittest.main()
