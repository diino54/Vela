"""Verify HDR backdrop blur on exact swapchain values read back from the GPU.

The scene lives on a headless Vulkan surface: nothing is shown or captured from
the desktop. Needs a C++ compiler and the Vulkan development files.
Usage: python3 -B tests/check_hud_blur_hdr.py --output /tmp/vela-blur-hdr
       [--library-dir build/src] [--validation DIR]
"""

import argparse
import array
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vela import mangohud, runtime

WIDTH, HEIGHT = 800, 450
# HUD at (120, 80), 360 px wide; the scene's flat stripe starts at x = 360.
BASE = (
    "position=top-left\noffset_x=120\noffset_y=80\nwidth=360\nlegacy_layout=0\n"
    "background_alpha=0\nround_corners=12\nfont_size=32\nfont_size_secondary=32\n"
    "text_color=FFFFFF\ntext_outline=0\nfps=0\nframetime=0\nframe_timing=0\ngpu_stats=0\n"
    "cpu_stats=0\ncustom_text=SHARP\n"
)
# Stored dark and bright cells, flat stripe, and the value a blurred cell pair
# must have: their mean as seen, i.e. in PQ code or in gamma 2.2 for linear light.
# Last: solid white HUD text, 203 nits in PQ and 1.0 elsewhere.
PQ = (0.15, 0.75, (0.6, 0.4, 0.3), 0.45, 0.58)
LINEAR = (
    0.05,
    12.5,
    (6.0, 1.0, -0.25),
    ((0.05 ** (1 / 2.2) + 12.5 ** (1 / 2.2)) / 2) ** 2.2,
    1.0,
)
SCENES = {
    "hdr10": PQ,
    "scrgb": LINEAR,
    "sdr10": (*PQ[:4], 1.0),
    # HDR games under Wine's Wayland driver arrive as VK_COLOR_SPACE_PASS_THROUGH_EXT.
    "hdr10-pass": PQ,
    "scrgb-pass": LINEAR,
}


def region(frame, x0, y0, x1, y1, channel=0):
    return [frame[(y * WIDTH + x) * 4 + channel] for y in range(y0, y1) for x in range(x0, x1)]


def spread(values):
    mean = sum(values) / len(values)
    return (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5


def read_back(child, target, log_path):
    target.unlink(missing_ok=True)
    child.stdin.write(f"{target}\n".encode())
    child.stdin.flush()
    deadline = time.monotonic() + 5
    while not target.exists():
        assert child.poll() is None, log_path.read_text()[-2000:]
        assert time.monotonic() < deadline, "No frame was read back"
        time.sleep(0.02)
    frame = array.array("f", target.read_bytes())
    assert len(frame) == WIDTH * HEIGHT * 4
    return frame


def capture_states(mode, checker, output, validation, states):
    with tempfile.TemporaryDirectory(prefix="vela-blur-hdr-") as directory:
        directory = Path(directory)
        config = directory / "hud.conf"

        def content(radius):
            return mangohud.managed_content(
                BASE, 60, "early", True, {"vela_background_blur": radius}
            )

        config.write_text(content(0))
        env = runtime.environment(directory)
        env.update(MANGOHUD_CONFIGFILE=str(config), DISABLE_LSFGVK="1", MANGOHUD_LOG_LEVEL="info")
        env.pop("MANGOHUD_CONFIG", None)
        if validation:
            env["VK_ADD_LAYER_PATH"] += os.pathsep + str(validation)
            env["VK_INSTANCE_LAYERS"] += ":VK_LAYER_KHRONOS_validation"
            env["VK_LAYER_VALIDATE_SYNC"] = "1"
        log_path = output / f"{mode}.log"
        frames, last = {}, None
        with log_path.open("w") as log:
            child = subprocess.Popen(
                # Named and started like a game under Wine for the pass-through scenes.
                ["Z:/vela-test.exe", mode],
                executable=str(checker.with_name("wine64-preloader"))
                if mode.endswith("-pass")
                else str(checker),
                env=env,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=log,
            )
            try:
                time.sleep(1.5)
                for name, radius in states:
                    mangohud.replace_watched(config, content(radius).encode())
                    # A reload takes a moment: wait for a changed frame that repeats.
                    deadline = time.monotonic() + 8
                    previous = None
                    while True:
                        frame = read_back(child, directory / "frame.raw", log_path)
                        changed = not frames or frame != frames[last]
                        if changed and frame == previous:
                            break
                        assert time.monotonic() < deadline, f"{mode}: {name} did not take effect"
                        previous = frame
                        time.sleep(0.2)
                    frames[name] = frame
                    last = name
                child.stdin.close()
                assert child.wait(timeout=10) == 0
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
    check_log(log_path, validation)
    return frames


def check_log(log_path, validation):
    log = log_path.read_text()
    if validation:
        # Headless surfaces do not list HDR formats, though the driver creates them.
        errors = [
            line
            for line in log.splitlines()
            if ("Validation Error" in line or "SYNC-HAZARD" in line)
            and "VUID-VkSwapchainCreateInfoKHR-imageFormat-01273" not in line
        ]
        assert not errors, errors[:5]


def run_lines(checker, output, validation):
    """Thin lines keep their brightness wherever they fall on the reduced grid."""
    frames = capture_states(
        "lines", checker, output, validation, (("off", 0), ("blur12", 12), ("blur32", 32))
    )
    expected = 0.15 + (0.75 - 0.15) / 8
    for name in ("blur12", "blur32"):
        for x0, x1 in ((264, 312), (408, 456)):
            values = region(frames[name], x0, 90, x1, 106)
            mean = sum(values) / len(values)
            print("lines", name, x0, dict(mean=mean, spread=spread(values)), flush=True)
            assert abs(mean - expected) < 0.004, ("Thin lines lost or gained light", mean)
            # Sparse sampling at a large radius used to leave a visible grid.
            assert spread(values) < 0.01, ("The blur shows a grid", spread(values))


def run(mode, checker, output, validation):
    dark, bright, flat, blurred_mean, white = SCENES[mode]
    # One 10-bit step, or half-float and shader rounding on the linear surface.
    tolerance = 1.5 / 1023 if not mode.startswith("scrgb") else 0.01
    states = (("off", 0), ("blur12", 12), ("blur32", 32), ("off-again", 0))
    frames = capture_states(mode, checker, output, validation, states)
    off = frames["off"]
    scene = region(off, 240, 88, 300, 108)
    assert abs(min(scene) - dark) <= tolerance and abs(max(scene) - bright) <= tolerance * 2, (
        mode,
        min(scene),
        max(scene),
    )
    assert frames["off-again"] == off, "Off state did not restore the original scene"
    # Solid glyph cores: the most common value there that is not a scene cell.
    title = [(y * WIDTH + x) * 4 for y in range(80, 125) for x in range(120, 235)]
    values = [off[i] for i in title if min(abs(off[i] - dark), abs(off[i] - bright)) > 0.02]
    ink = max(set(values), key=values.count)
    glyphs = [i for i in title if off[i] == ink]
    assert len(glyphs) > 200, ("HUD text missing", ink, len(glyphs))
    assert abs(ink - white) <= 0.01, ("HUD white has the wrong brightness", ink, white)
    for name in ("blur12", "blur32"):
        frame = frames[name]
        under = region(frame, 240, 88, 300, 108)
        mean = sum(under) / len(under)
        print(mode, name, dict(before=spread(scene), after=spread(under), mean=mean), flush=True)
        assert spread(under) < spread(scene) * 0.2, "Scene under the HUD is not blurred"
        # A highlight must neither flood the panel nor disappear from it.
        assert abs(mean - blurred_mean) <= blurred_mean * 0.08, (mode, mean, blurred_mean)
        for channel, value in enumerate(flat):
            inside = region(frame, 430, 92, 450, 104, channel)
            assert max(abs(v - value) for v in inside) <= tolerance, (mode, channel, inside[:4])
        kept = sum(frame[i] == ink for i in glyphs) / len(glyphs)
        assert kept > 0.98, ("Text lost sharpness or colour", kept)
        # Nothing outside the HUD, right up to its edges, may change.
        for box in ((0, 0, 800, 78), (0, 78, 118, 450), (482, 78, 800, 450), (118, 260, 482, 450)):
            for channel in range(4):
                assert region(frame, *box, channel) == region(off, *box, channel), (name, box)
        assert all(v == v and abs(v) < 1e4 for v in frame), "Not a number in the frame"
    print(f"{mode}: {len(glyphs)} solid text pixels at {ink:.3f}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--library-dir", type=Path)
    parser.add_argument("--validation", type=Path)
    parser.add_argument("--mode", choices=[*SCENES, "lines"], action="append")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.library_dir:
        directory = args.library_dir.resolve()
        runtime.library_directory = lambda: directory
    checker = args.output / "blur_checker_hdr"
    source = ROOT / "tests/blur_checker_hdr.cpp"
    subprocess.run(["g++", "-std=c++17", "-O2", source, "-o", checker, "-lvulkan"], check=True)
    shutil.copy2(checker, checker.with_name("wine64-preloader"))
    for mode in args.mode or [*SCENES, "lines"]:
        if mode == "lines":
            run_lines(checker, args.output, args.validation)
        else:
            run(mode, checker, args.output, args.validation)
    print("PASS: HDR scene is blurred at its own brightness, flat colours and surroundings exact")


if __name__ == "__main__":
    main()
