import unittest

from vela import hud_options, mangohud
from vela.hud_options import OPTIONS


def save(content, **chosen):
    return mangohud.managed_content(content, 0, "early", True, chosen)


class HudOptionsTest(unittest.TestCase):
    def test_defaults_read_back_and_are_never_written(self):
        for key, option in OPTIONS.items():
            if option.kind != "folder" and option.default != "":
                shown = f"{option.default:g}" if option.kind == "number" else str(option.default)
                self.assertEqual(hud_options.parse(key, shown), option.default, key)
            if option.kind == "choice":
                self.assertIn(option.default, [value for _, value in option.choices], key)
        written = save("", **{key: option.default for key, option in OPTIONS.items()})
        self.assertFalse([line for line in written.splitlines() if line.split("=")[0] in OPTIONS])

    def test_names_are_unique_across_the_editor(self):
        basic = set(mangohud.look_values("")) - set(OPTIONS)
        self.assertFalse(set(OPTIONS) & (basic | {"fps_limit", "fps_limit_method", "no_display"}))
        self.assertIn("gpu_temp", basic)

    def test_values_are_read_as_mangohud_reads_them(self):
        values = hud_options.values(
            "gpu_power\nframe_count=true\nbattery = 1 # comment\nswap=1\nswap=0\n"
            "position=bottom-right\noffset_x=-30\nfps_metrics=0.01,AVG,0.05\n"
        )
        self.assertEqual(values["gpu_power"], 1)
        self.assertEqual(values["frame_count"], 0)  # strtol("true") is 0
        self.assertEqual((values["battery"], values["swap"]), (1, 0))
        self.assertEqual((values["position"], values["offset_x"]), ("bottom-right", -30))
        self.assertEqual(values["fps_metrics"], "avg,0.01,0.05")

    def test_only_differences_are_written_and_can_be_taken_back(self):
        user = "gpu_power=1\ngpu_fan\n# note\n"
        self.assertNotIn("gpu_power=1\n", save(user).split(mangohud.BEGIN)[1])
        off = save(user, gpu_power=0, swap=1)
        self.assertTrue(off.startswith(user))
        self.assertEqual(hud_options.values(off)["gpu_power"], 0)
        # Without an edit of the look, as when only the limit is applied.
        limited = mangohud.managed_content(off, 60, "late", True)
        self.assertEqual(hud_options.values(limited), hud_options.values(off))
        back = save(off, gpu_power=1, swap=0)
        self.assertNotIn("gpu_power=0", back)
        self.assertNotIn("swap", back)

    def test_graph_lines_do_not_pile_up(self):
        # MangoHud draws every graphs line, so an override must replace the first.
        content = save("graphs=ram\ngraphs=cpu_load\n", fps_text="A")
        self.assertEqual(content.count("graphs="), 1)
        self.assertEqual(hud_options.values(content)["graphs"], "cpu_load,ram")
        self.assertNotIn("graphs", save(content, graphs=""))

    def test_unusable_values_are_refused(self):
        for key, value in (
            ("fps_text", "a#b"),
            ("fps_text", "a\nexec=true"),
            ("cpu_text", " padded"),
            ("fps_value", "30"),  # MangoHud reads both levels without checking
            ("fps_color", "red,green,blue"),
            ("toggle_hud", "F12;"),
            ("offset_x", float("nan")),
            ("offset_x", "1"),
        ):
            with self.assertRaises(mangohud.ControlError, msg=(key, value)):
                save("", **{key: value})
        # An unusable line of the user's own means the default and stays as it is.
        content = save("fps_value=thirty\n")
        self.assertIn("fps_value=thirty\n", content)
        self.assertEqual(content.count("fps_value"), 1)

    def test_preview_never_logs_uploads_or_hides_itself(self):
        content = "autostart_log=1\npermit_upload=1\n blacklist = python3\nvsync=0\ngpu_power=1\n"
        self.assertEqual(hud_options.for_preview(content), "gpu_power=1\n")


if __name__ == "__main__":
    unittest.main()
