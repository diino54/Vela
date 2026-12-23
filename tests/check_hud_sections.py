"""Pixel regression for the standard HUD's section layout.

Opens only a disposable Vela scene or vkcube window and captures its own X11
pixmap by process ID. Needs a graphical session.
Usage: python3 -B tests/check_hud_sections.py --backend opengl --output /tmp/vela-sections
       [--library-dir build/src]  # an unpublished build, for development
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from native_capture import fresh_capture

from vela import mangohud, runtime

BASE = (
    "fps_limit=60\nbackground_color=CC00CC\nbackground_alpha=1\ntext_color=FFFFFF\n"
    "font_size=24\ntext_outline=0\nround_corners=0\nvela_padding=12\n"
)
FULL = "fps=1\nframetime=1\nframe_timing=1\ngpu_stats=1\ncpu_stats=1\nram=1\nvram=1\n"


def panel_of(image):
    """Bounds of the opaque magenta panel, read along its own edges."""
    red, green, blue = image.split()
    panel = Image.eval(red, lambda v: 255 if 195 <= v <= 213 else 0)
    for band, test in ((green, lambda v: v <= 45), (blue, lambda v: 195 <= v <= 213)):
        other = Image.eval(band, lambda v, test=test: 255 if test(v) else 0)
        panel = Image.composite(panel, Image.new("L", image.size), other)
    bounds = panel.getbbox()
    assert bounds, "HUD panel not found"
    return bounds


def inspect(path):
    """Panel bounds, separator rows and the graph line's extent."""
    with Image.open(path) as image:
        image = image.convert("RGB")
    x0, y0, x1, y1 = panel = panel_of(image)
    pixels = image.load()
    rows, green = [], []
    for y in range(y0, y1):
        line = [pixels[x, y] for x in range(x0 + 24, x1 - 24)]
        # White at 16% over the magenta panel, across the whole content width.
        if sum(25 <= p[1] <= 60 and p[0] > 195 and p[2] > 195 for p in line) >= 0.97 * len(line):
            rows.append(y - y0)
    for x in range(x0, x1):
        if any(
            pixels[x, y][1] > 170 and pixels[x, y][0] < 110 and pixels[x, y][2] < 110
            for y in range(y0, y1)
        ):
            green.append(x - x0)
    separators = [y for i, y in enumerate(rows) if i == 0 or rows[i - 1] != y - 1]
    return dict(
        panel=panel,
        size=(x1 - x0, y1 - y0),
        separators=separators,
        graph=(green[0], green[-1]) if green else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("opengl", "vulkan"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--library-dir", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.library_dir:
        directory = args.library_dir.resolve()
        runtime.library_directory = lambda: directory
    with tempfile.TemporaryDirectory(prefix="vela-sections-test-") as temporary:
        temporary = Path(temporary)
        config = temporary / "hud.conf"
        config.write_text(BASE + FULL)
        env = runtime.environment(temporary)
        env.update(MANGOHUD_CONFIGFILE=str(config), DISABLE_LSFGVK="1", QT_QPA_PLATFORM="xcb")
        env.pop("MANGOHUD_CONFIG", None)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        command = (
            [sys.executable, "-B", "-m", "vela.scene"]
            if args.backend == "opengl"
            else ["vkcube", "--wsi", "xcb", "--width", "800", "--height", "450"]
        )
        with (args.output / "renderer.log").open("w") as log:
            child = subprocess.Popen(command, env=env, stdout=log, stderr=log)

            def shot(name, content):
                mangohud.replace_watched(config, content.encode())
                time.sleep(0.9)
                assert child.poll() is None, "renderer exited; see renderer.log"
                target = args.output / f"{name}.png"
                fresh_capture(child.pid, target)
                result = inspect(target)
                print(name, result, flush=True)
                return result

            try:
                time.sleep(4)
                full = shot("full", BASE + FULL)
                # Top, GPU and CPU: three sections, two separators; the graph
                # belongs to the top one and spans the content.
                assert len(full["separators"]) == 2, full
                assert full["graph"] and full["graph"][1] - full["graph"][0] > 0.8 * full["size"][0]
                # Equal spacing: same rows in both lower sections, so the last
                # section is as tall as the one between the separators.
                first, second = full["separators"]
                assert abs((second - first) - (full["size"][1] - second)) <= 6, full
                # Sections disappear with their metrics and leave no gap.
                no_gpu = shot("no-gpu", BASE + FULL + "gpu_stats=0\nvram=0\n")
                assert len(no_gpu["separators"]) == 1, no_gpu
                assert no_gpu["size"][0] == full["size"][0]
                assert no_gpu["size"][1] < full["size"][1]
                only_top = shot(
                    "only-top", BASE + FULL + "gpu_stats=0\nvram=0\ncpu_stats=0\nram=0\n"
                )
                assert not only_top["separators"], only_top
                no_top = shot("no-top", BASE + FULL + "fps=0\nframetime=0\nframe_timing=0\n")
                assert len(no_top["separators"]) == 1, no_top
                info = shot("info", BASE + FULL + "engine_version=1\n")
                assert len(info["separators"]) == 3, info
                # A ticked status is always visible, inactive ones included.
                idle = shot("gamemode", BASE + FULL + "gamemode=1\n")
                assert len(idle["separators"]) == 3, idle
                both = shot("statuses", BASE + FULL + "gamemode=1\nvkbasalt=1\n")
                assert both["size"][1] > idle["size"][1], (both, idle)
                # The former opt-out is accepted but changes nothing.
                retired = shot("retired-off", BASE + FULL + "vela_sections=0\n")
                assert retired["size"] == full["size"], (retired, full)
                assert retired["separators"] == full["separators"], (retired, full)
                # The table only takes over for metrics Vela does not offer.
                for name, extra in (
                    ("table-metric", "resolution=1\n"),
                    ("table-custom", "legacy_layout=0\n"),
                ):
                    table = shot(name, BASE + FULL + extra)
                    assert not table["separators"], (name, table)
                    assert table["size"] != full["size"], (name, table)
                # Padding grows the panel by twice its change around the anchor.
                for position in ("top-left", "top-right", "bottom-left", "bottom-right"):
                    corners = {}
                    for padding in (12, 40):
                        result = shot(
                            f"{position}-{padding}",
                            BASE + FULL + f"position={position}\nvela_padding={padding}\n",
                        )
                        x0, y0, x1, y1 = result["panel"]
                        corners[padding] = (
                            x0 if position.endswith("left") else x1,
                            y0 if position.startswith("top") else y1,
                            result["size"],
                        )
                    small, large = corners[12], corners[40]
                    assert max(abs(a - b) for a, b in zip(small[:2], large[:2])) <= 1, corners
                    assert [b - a for a, b in zip(small[2], large[2])] == [56, 56], corners
            finally:
                child.terminate()
                child.wait(timeout=5)
    print("PASS: sections, separators, graph, table fallback, padding and anchors", flush=True)


if __name__ == "__main__":
    main()
