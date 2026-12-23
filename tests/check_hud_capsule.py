"""Pixel regression for the Capsule HUD: shape, event badges, pinning, effects.

Opens only a disposable Vela scene window, captures its own X11 pixmap by
process ID, and creates the stutter by briefly stopping that same process.
Needs a graphical session.
Usage: python3 tests/check_hud_capsule.py --backend opengl --output /tmp/vela-capsule
       [--library-dir build/src]  # an unpublished build, for development
"""

import argparse
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from native_capture import capture

from vela import mangohud, runtime

# 24 px text and 8 px padding give a 40 px capsule; Corner radius 20 makes it a
# full pill (a larger value is capped there).
BASE = (
    "fps=1\nframetime=1\ngpu_stats=1\ncpu_stats=1\nram=1\n"
    "background_color=CC00CC\nbackground_alpha=1\nfont_size=24\ntext_outline=0\n"
    "vela_padding=8\nvela_border_color=00FFFF\nvela_border_width=2\nvela_border_alpha=1\n"
    "vela_shadow_color=00FF00\nvela_shadow_alpha=1\nvela_shadow_blur=0\nvela_shadow_offset_y=6\n"
    "round_corners=20\nvela_capsule=1\n"
)
COMPACT_HEIGHT = 40


def mask(image, test):
    width, height = image.size
    pixels = image.load()
    result = Image.new("L", image.size)
    output = result.load()
    for y in range(height):
        for x in range(width):
            if test(pixels[x, y]):
                output[x, y] = 255
    return result


def measure(path):
    with Image.open(path) as image:
        image = image.convert("RGB")
    panel = mask(image, lambda p: p[0] > 150 and p[2] > 150 and p[1] < 90).getbbox()
    if not panel:
        raise AssertionError(f"capsule not found in {path}")
    border = mask(image, lambda p: p[1] > 180 and p[2] > 180 and p[0] < 90).getbbox()
    shadow = mask(image, lambda p: p[1] > 180 and p[0] < 90 and p[2] < 90).getbbox()
    red = mask(image.crop(panel), lambda p: p[0] > 200 and p[1] < 120 and p[2] < 110).getbbox()
    # The hard 6 px shadow must start right at the pill's lower edge: a gap
    # means its knocked-out interior was misplaced (squeezed nine-slice).
    pixels = image.load()
    centre = (panel[0] + panel[2]) // 2
    gap = [y for y in range(panel[3] + 1, panel[3] + 5) if not pixels[centre, y][1] > 180]
    # Event badge: the status dot (about 10 px) widens to the left into a pill.
    # Measure the green / red extent near the row centre in the left part of
    # the capsule, away from the green GPU values further right.
    middle = (panel[1] + panel[3]) // 2
    left = image.crop(
        (panel[0], middle - 6, panel[0] + int((panel[2] - panel[0]) * 0.35), middle + 6)
    )

    def extent(test):
        box = mask(left, test).getbbox()
        return box[2] - box[0] if box else 0

    # MangoHud's default cpu_color (2E97CB): CPU values, shown only expanded.
    # Inset past the border and the 20 px round ends, where the scene shows.
    inner = image.crop((panel[0] + 20, panel[1] + 5, panel[2] - 20, panel[3] - 5))
    cpu = mask(inner, lambda p: p[0] < 90 and 120 < p[1] < 180 and p[2] > 170).getbbox()
    badge_green = extent(lambda p: p[1] > 150 and p[0] < 120 and p[2] < 140)
    badge_red = extent(lambda p: p[0] > 200 and p[1] < 120 and p[2] < 110)
    # Glow: the status colour bleeding into the magenta panel around the dot
    # or badge (green over magenta raises G while R and B stay panel-like).
    # Summed green excess, so both reach and strength count.
    halo = image.crop(
        (panel[0] + 4, panel[1] + 3, panel[0] + int((panel[2] - panel[0]) * 0.45), panel[3] - 3)
    )
    glow = sum(p[1] for p in halo.getdata() if 12 < p[1] < 140 and p[0] > 110 and p[2] > 110)
    return dict(
        width=image.size[0],
        panel=panel,
        border=border,
        shadow=shadow,
        red=red,
        gap=gap,
        badge_green=badge_green,
        badge_red=badge_red,
        cpu=cpu,
        glow=glow,
    )


def separator_gaps(path):
    """Blank columns left and right of the dot between FPS and frame time."""
    with Image.open(path) as image:
        image = image.convert("RGB")
    x0, y0, x1, y1 = measure(path)["panel"]
    # White or dimmed text over the magenta panel raises green; the green
    # status dot keeps red low. Inset past the border.
    row = image.crop((x0 + 20, y0 + 5, x1 - 8, y1 - 5))
    text = mask(row, lambda p: p[1] > 70 and p[0] > 150 and p[2] > 150)
    clusters = []
    for x in range(text.width):
        box = text.crop((x, 0, x + 1, text.height)).getbbox()
        if not box:
            continue
        if clusters and clusters[-1][1] == x:
            _, _, top, bottom = clusters[-1]
            clusters[-1][1:] = [x + 1, min(top, box[1]), max(bottom, box[3])]
        else:
            clusters.append([x, x + 1, box[1], box[3]])
    # The separator is small and near the middle; a decimal point sits lower
    # and the raised units higher.
    middle = text.height / 2
    dots = [
        index
        for index, (left, right, top, bottom) in enumerate(clusters)
        if right - left <= 5 and bottom - top <= 5 and abs((top + bottom) / 2 - middle) <= 2
    ]
    assert len(dots) == 1 and 0 < dots[0] < len(clusters) - 1, (clusters, dots)
    before, dot, after = clusters[dots[0] - 1 : dots[0] + 2]
    return dot[0] - before[1], after[0] - dot[1]


def graph_line(path):
    """Bounds of the pure green graph line below the compact row."""
    with Image.open(path) as image:
        image = image.convert("RGB")
    x0, y0, x1, y1 = measure(path)["panel"]
    # Inset past the 20 px round corners, where the green test shadow shows.
    inner = image.crop((x0 + 16, y0 + COMPACT_HEIGHT, x1 - 16, y1 - 20))
    return mask(inner, lambda p: p[1] > 190 and p[0] < 90 and p[2] < 90).getbbox()


def size(result):
    x0, y0, x1, y1 = result["panel"]
    return x1 - x0, y1 - y0


def live_capture(pid, target, timeout=20):
    """Capture once the animated scene has visibly advanced."""
    deadline = time.monotonic() + timeout
    capture(pid, target)
    while True:
        with Image.open(target) as image:
            before = image.convert("RGB")
        time.sleep(0.25)
        capture(pid, target)
        with Image.open(target) as image:
            if ImageChops.difference(before, image.convert("RGB")).getbbox():
                return
        assert time.monotonic() < deadline, "scene stopped presenting"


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
    results = {}
    results_limited = {}
    gaps = {}
    graph_red = []
    snap_heights = []
    options = {}
    heights = {}
    demo = {}
    pulse = []
    with tempfile.TemporaryDirectory(prefix="vela-capsule-test-") as temporary:
        temporary = Path(temporary)
        config = temporary / "hud.conf"
        config.write_text(BASE)
        env = runtime.environment(temporary)
        env.update(MANGOHUD_CONFIGFILE=str(config), DISABLE_LSFGVK="1", QT_QPA_PLATFORM="xcb")
        env.pop("MANGOHUD_CONFIG", None)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        with (args.output / "renderer.log").open("w") as log:
            command = (
                [sys.executable, "-B", "-m", "vela.scene"]
                if args.backend == "opengl"
                else ["vkcube", "--wsi", "xcb", "--width", "800", "--height", "450"]
            )
            child = subprocess.Popen(command, env=env, stdout=log, stderr=log)
            try:
                launched = time.monotonic()
                time.sleep(1.5)
                assert child.poll() is None, "scene exited"
                # High frame rate (120 FPS or more for 2 s) shows a green badge
                # once; watch for it until it has had time to close again.
                high = 0
                while time.monotonic() - launched < 7.5:
                    capture(child.pid, args.output / "launch.png")
                    high = max(high, measure(args.output / "launch.png")["badge_green"])
                    time.sleep(0.1)
                results_high = high
                # Compact geometry once no badge is open and the dot is not red:
                # a loaded desktop can stall the scene, and a real stall keeps
                # the dot red for 1.5 s. A dot red for all 10 s still fails.
                deadline = time.monotonic() + 10
                while True:
                    live_capture(child.pid, args.output / "compact.png")
                    results["compact"] = measure(args.output / "compact.png")
                    badge = max(results["compact"]["badge_green"], results["compact"]["badge_red"])
                    quiet_dot = badge < 20 and results["compact"]["red"] is None
                    if quiet_dot or time.monotonic() > deadline:
                        break
                    time.sleep(0.5)
                # Fixed number fields: with FPS alone (no badges), 60 FPS (two
                # digits) keeps the width of several hundred FPS (three).
                fps_only = BASE + "frametime=0\nvela_capsule_events=0\n"
                for name, extra in (("unlimited", ""), ("limited", "fps_limit=60\n")):
                    mangohud.replace_watched(config, (fps_only + extra).encode())
                    time.sleep(2.5)
                    widths = []
                    for _ in range(4):
                        live_capture(child.pid, args.output / f"{name}.png")
                        widths.append(size(measure(args.output / f"{name}.png"))[0])
                        time.sleep(0.3)
                    results_limited[name] = widths
                # The separator stays centred whether the frame time uses one
                # integer digit (blank reserved digit) or two (60 FPS).
                for name, extra in (("dot-limited", "fps_limit=60\n"), ("dot-unlimited", "")):
                    mangohud.replace_watched(
                        config, (BASE + "vela_capsule_events=0\n" + extra).encode()
                    )
                    time.sleep(4.5)
                    live_capture(child.pid, args.output / f"{name}.png")
                    gaps[name] = separator_gaps(args.output / f"{name}.png")
                mangohud.replace_watched(config, BASE.encode())
                time.sleep(4)
                # A 200 ms stop of our own scene process is a real stutter.
                # The unfocused test window sometimes pauses presenting by
                # itself, hiding the stop inside an ignored >1 s gap, so each
                # attempt starts from a presenting window and looks for the
                # red dot during its 1.5 s window; at most three attempts.
                for _attempt in range(3):
                    live_capture(child.pid, args.output / "stutter.png")
                    os.kill(child.pid, signal.SIGSTOP)
                    time.sleep(0.2)
                    os.kill(child.pid, signal.SIGCONT)
                    deadline = time.monotonic() + 1.2
                    while True:
                        time.sleep(0.1)
                        capture(child.pid, args.output / "stutter.png")
                        results["stutter"] = measure(args.output / "stutter.png")
                        # Wait for the badge to open, not only the red dot.
                        if results["stutter"]["badge_red"] > 50 or time.monotonic() > deadline:
                            break
                    if results["stutter"]["badge_red"] > 50:
                        break
                stutter_at = time.monotonic()
                # The badge closes after 2.6 s and the red status eases back
                # 1.5 s after the last stutter. A spontaneous presentation pause
                # is itself a stutter, so wait for recovery rather than sampling
                # once.
                time.sleep(3)
                deadline = time.monotonic() + 10
                while True:
                    live_capture(child.pid, args.output / "recovered.png")
                    results["recovered"] = measure(args.output / "recovered.png")
                    if not results["recovered"]["red"] or time.monotonic() > deadline:
                        break
                    time.sleep(0.5)
                mangohud.replace_watched(config, (BASE + "vela_capsule_pinned=1\n").encode())
                time.sleep(3)
                live_capture(child.pid, args.output / "pinned.png")
                results["pinned"] = measure(args.output / "pinned.png")
                # A stutter while expanded: at 60 FPS its frame stays in the
                # graph for over a second, below the red "Stutter" caption.
                mangohud.replace_watched(
                    config, (BASE + "vela_capsule_pinned=1\nfps_limit=60\n").encode()
                )
                time.sleep(3)
                os.kill(child.pid, signal.SIGSTOP)
                time.sleep(0.2)
                os.kill(child.pid, signal.SIGCONT)
                stutter_at = time.monotonic()
                while time.monotonic() - stutter_at < 1.2:
                    time.sleep(0.15)
                    capture(child.pid, args.output / "graph-stutter.png")
                    red = measure(args.output / "graph-stutter.png")["red"]
                    if red:
                        graph_red.append(red[3])
                # Options: without event messages a stutter only turns the dot
                # red; without animations pinning jumps straight to full size.
                quiet = BASE + "vela_capsule_events=0\nvela_capsule_animations=0\n"
                mangohud.replace_watched(config, quiet.encode())
                # Outlast the 15 s stutter-badge cooldown, or a missing badge
                # would prove nothing.
                time.sleep(max(3, 16 - (time.monotonic() - stutter_at)))
                quiet_badge = 0
                for _attempt in range(3):
                    live_capture(child.pid, args.output / "quiet.png")
                    os.kill(child.pid, signal.SIGSTOP)
                    time.sleep(0.2)
                    os.kill(child.pid, signal.SIGCONT)
                    deadline = time.monotonic() + 1.2
                    seen_red = False
                    while time.monotonic() < deadline:
                        time.sleep(0.1)
                        capture(child.pid, args.output / "quiet.png")
                        results["quiet"] = measure(args.output / "quiet.png")
                        seen_red = seen_red or bool(results["quiet"]["red"])
                        quiet_badge = max(quiet_badge, results["quiet"]["badge_red"])
                    if seen_red:
                        break
                results["quiet"]["seen_red"] = seen_red
                live_capture(child.pid, args.output / "snap.png")
                mangohud.replace_watched(config, (quiet + "vela_capsule_pinned=1\n").encode())
                deadline = time.monotonic() + 1
                while time.monotonic() < deadline:
                    capture(child.pid, args.output / "snap.png")
                    snap_heights.append(size(measure(args.output / "snap.png"))[1])
                # Other Vela options, with animations off so sizes are final:
                # the Frame time graph option, Miscellaneous rows and opacity.
                pinned_quiet = quiet + "vela_capsule_pinned=1\n"
                for name, extra in (
                    ("graph", "frame_timing=1\n"),
                    ("no_graph", "frame_timing=0\n"),
                    ("info", "frame_timing=1\nengine_version=1\ngamemode=1\nvkbasalt=1\n"),
                    ("opaque", ""),
                    ("faded", "alpha=0.3\n"),
                    ("square", "round_corners=0\n"),
                    ("rounded", "round_corners=8\n"),
                ):
                    mangohud.replace_watched(config, (pinned_quiet + extra).encode())
                    time.sleep(1.5)
                    # A stutter adds a 3 s "Stutter" caption row (a loaded
                    # desktop stutters the scene), so keep the lowest of the
                    # captures over 4 s: the panel without the caption.
                    best = None
                    deadline = time.monotonic() + 4
                    while best is None or time.monotonic() < deadline:
                        target = args.output / f"{name}-try.png"
                        live_capture(child.pid, target)
                        height = size(measure(target))[1]
                        # Ties keep the latest capture: it surely shows the
                        # reloaded configuration.
                        if best is None or height <= best:
                            best = height
                            target.replace(args.output / f"{name}.png")
                    options[name] = args.output / f"{name}.png"
                    heights[name] = best
                # Preview demo: each new vela_capsule_demo value plays the next
                # badge (1 High framerate, 3 Stutter), even with real events off.
                mangohud.replace_watched(config, quiet.encode())
                time.sleep(1.5)
                for value, colour in ((1, "badge_green"), (3, "badge_red")):
                    mangohud.replace_watched(
                        config, (quiet + f"vela_capsule_demo={value}\n").encode()
                    )
                    deadline = time.monotonic() + 2
                    demo[value] = 0
                    while time.monotonic() < deadline and demo[value] <= 50:
                        time.sleep(0.1)
                        capture(child.pid, args.output / f"demo-{value}.png")
                        demo[value] = measure(args.output / f"demo-{value}.png")[colour]
                    time.sleep(3)
                # With animations on, the glow around a shown badge breathes
                # (1.4 s period): sample it across one period of the hold.
                mangohud.replace_watched(
                    config, (BASE + "vela_capsule_events=0\nvela_capsule_demo=4\n").encode()
                )
                time.sleep(0.9)
                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline:
                    capture(child.pid, args.output / "pulse.png")
                    pulse.append(measure(args.output / "pulse.png")["glow"])
                    time.sleep(0.05)
            finally:
                child.terminate()
                child.wait(timeout=10)
    for name, result in results.items():
        print(name, result, flush=True)
    print("high framerate badge width", results_high, flush=True)

    compact, stutter = results["compact"], results["stutter"]
    recovered, pinned = results["recovered"], results["pinned"]

    # Compact: a 40 px pill, horizontally centred, 10 px from the top.
    width, height = size(compact)
    assert abs(height - COMPACT_HEIGHT) <= 3, compact
    assert width > height * 3, compact
    centre = (compact["panel"][0] + compact["panel"][2]) / 2
    assert abs(centre - compact["width"] / 2) <= 2, compact
    assert abs(compact["panel"][1] - 10) <= 2, compact
    assert compact["red"] is None, compact
    # Same pill width at 60 FPS as unlimited: numbers sit in fixed fields.
    print("fps-only widths", results_limited, flush=True)
    widths = results_limited["unlimited"] + results_limited["limited"]
    assert max(widths) - min(widths) <= 1, results_limited
    # The graph keeps one colour: red ends with the caption's line, above it.
    print("lowest red while expanded", graph_red, flush=True)
    assert graph_red and max(graph_red) < 2 * COMPACT_HEIGHT, graph_red
    print("separator gaps", gaps, flush=True)
    # Snapping the dot to a whole pixel moves it by up to one, so the two gaps
    # may differ by two.
    assert all(abs(left - right) <= 2 for left, right in gaps.values()), gaps
    # GPU and CPU are enabled but appear only in the expanded rows.
    assert compact["cpu"] is None and width < 260, compact
    # Effects follow the capsule: border on its edge, shadow below it.
    assert compact["border"] and abs(compact["border"][1] - compact["panel"][1]) <= 3, compact
    assert compact["shadow"] and compact["shadow"][3] > compact["panel"][3], compact
    assert not [name for name, result in results.items() if result["gap"]], results
    # A stutter never opens the panel (only the hotkey does). The dot grows
    # into a red badge to the left: the left edge moves, the right edge stays
    # (FPS digit changes may move both edges by a few pixels).
    assert abs(size(stutter)[1] - COMPACT_HEIGHT) <= 3, stutter
    assert stutter["badge_red"] > 50, stutter
    assert compact["panel"][0] - stutter["panel"][0] > 40, (compact, stutter)
    assert abs(compact["panel"][2] - stutter["panel"][2]) <= 12, (compact, stutter)
    # Then it shrinks back to a green dot.
    assert recovered["red"] is None, recovered
    assert recovered["badge_green"] < 20, recovered
    assert abs(size(recovered)[1] - COMPACT_HEIGHT) <= 3, recovered
    assert abs(recovered["panel"][0] - compact["panel"][0]) <= 12, (compact, recovered)
    # The Vela scene renders far above 120 FPS. vkcube may be limited to the
    # display refresh rate, so its high-frame-rate badge is only reported.
    if args.backend == "opengl":
        assert results_high > 50, results_high
    # Pinned stays open.
    assert size(pinned)[1] > 2.5 * COMPACT_HEIGHT, pinned
    assert pinned["cpu"] and pinned["cpu"][1] > COMPACT_HEIGHT - 5, pinned
    # Event messages off: red dot, no badge.
    quiet = results["quiet"]
    assert quiet["seen_red"] and quiet_badge < 20, (quiet, quiet_badge)
    # Animations off: the first frame after pinning is already full size, so
    # only two heights appear (a spring passes through intermediate ones).
    print("snap heights", snap_heights, flush=True)
    full = snap_heights[-1]
    assert full > 2.5 * COMPACT_HEIGHT, snap_heights
    assert all(abs(h - COMPACT_HEIGHT) <= 3 or abs(h - full) <= 3 for h in snap_heights), (
        snap_heights
    )
    # Frame time graph off removes the graph (round(2.2 * 24) + 12 px gap).
    print("heights", heights, flush=True)
    assert abs(heights["graph"] - heights["no_graph"] - 65) <= 4, heights
    # It is MangoHud's own graph: a line in frametime_color (00FF00 by default)
    # across the panel, not part of the status dot's row.
    lines = {name: graph_line(options[name]) for name in ("graph", "no_graph")}
    print("graph line", lines, flush=True)
    panel_width = size(measure(options["graph"]))[0]
    assert lines["graph"] and lines["graph"][2] - lines["graph"][0] > 0.8 * panel_width, lines
    assert lines["no_graph"] is None, lines

    # GameMode, vkBasalt and the API version add three rows in MangoHud's
    # smaller secondary font (about 17 px each plus an 8 px gap here).
    assert heights["info"] - heights["graph"] >= 45, heights

    # Text opacity applies once, as in the standard HUD: at 30% white text over
    # the magenta panel blends to about (220, 77, 220). Applied twice (9%) the
    # glyphs would almost vanish (green near 23).
    def blended(path):
        with Image.open(path) as image:
            image = image.convert("RGB")
        white = mask(image, lambda p: min(p) > 235).getbbox()
        faded = mask(image, lambda p: p[0] > 180 and p[2] > 180 and 55 < p[1] < 110)
        return white, sum(1 for value in faded.getdata() if value)

    assert blended(options["opaque"])[0], options
    faded_white, faded_text = blended(options["faded"])
    assert not faded_white and faded_text > 30, (faded_white, faded_text)

    # Corner radius shapes the capsule: square at 0, a small round at 8, a
    # pill at 20 (the expanded panel keeps the radius). Check how far in from
    # the top-left corner, along the diagonal, the panel or border starts.
    def corner_inset(path):
        with Image.open(path) as image:
            image = image.convert("RGB")
        x0, y0 = measure(path)["panel"][:2]
        pixels = image.load()
        for step in range(30):
            p = pixels[x0 + step, y0 + step]
            if (p[0] > 150 and p[2] > 150 and p[1] < 90) or (p[1] > 180 and p[2] > 180):
                return step
        return 30

    insets = {name: corner_inset(options[name]) for name in ("square", "rounded", "graph")}
    print("corner insets", insets, flush=True)
    assert insets["square"] == 0 < insets["rounded"] < insets["graph"], insets
    # The demo trigger shows a green then a red badge in the preview.
    print("demo badges", demo, flush=True)
    assert demo[1] > 50 and demo[3] > 50, demo
    # The dot glows in its colour at rest; the badge glow pulses visibly.
    print("glow compact", results["compact"]["glow"], "pulse", min(pulse), max(pulse), flush=True)
    # Without a glow, anti-aliased text edges alone sum to about 10000.
    assert results["compact"]["glow"] > 18000, results["compact"]
    assert len(pulse) >= 6 and max(pulse) > 1.25 * min(pulse), pulse
    print(
        "PASS: capsule shape, event badges, stutter without expansion, pinning, border and shadow"
    )


if __name__ == "__main__":
    main()
