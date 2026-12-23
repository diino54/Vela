"""Vela's own look for the HUD: the app's dark glass, one blue and one warm tone.

It fills the editor while no MangoHud configuration exists, and on request from
the Customization panel. Either way it is only a preview until Save
configuration. An existing file always loads as it is: an option missing there
still means MangoHud's value, never this look.

Color says which part of the computer a row is about: the graphics card and its
memory are blue, the processor and its memory are warm. Blue against orange also
stays apart in every common color-vision deficiency.
"""

from functools import lru_cache
from pathlib import Path

from . import mangohud
from .runtime import available as vela_mangohud_available

FONT = Path(__file__).parent / "assets/jetbrains-mono"
BLUE = "8AB8FF"  # theme.FOCUS, the light blue of Vela's window
LOOK = {
    # Digits of equal width: values change without shifting the row.
    "font_size": 20,
    "font_size_text": 20,
    "font_scale": 1,
    "no_small_font": 0,
    "text_color": "EEF1F6",
    "alpha": 1,
    # The glass gives the contrast, so the text needs no outline.
    "text_outline_color": "000000",
    "text_outline_thickness": 0,
    "frametime_color": BLUE,
    "gpu_color": BLUE,
    "vram_color": "BBD3F6",
    "cpu_color": "EFBD82",
    "ram_color": "EBD3B4",
    "engine_color": "B9C1CD",
    "wine_color": "B9C1CD",
    "io_color": "B9C1CD",
    "network_color": "B9C1CD",
    "battery_color": "B9C1CD",
    "media_player_color": "EEF1F6",
    "horizontal_separator_color": "B9C1CD",
    # 65%: names keep 4.5:1 over a bright sky and 3:1 over pure white.
    "background_color": "090C12",
    "background_alpha": 0.65,
    "round_corners": 16,
    "vela_padding": 14,
    "vela_background_blur": 24,
    "vela_background_noise": 0,
    "vela_border_color": "C8D8F5",
    "vela_border_width": 1,
    "vela_border_alpha": 0.18,
    "vela_shadow_color": "000000",
    "vela_shadow_alpha": 0.35,
    "vela_shadow_blur": 18,
    "vela_shadow_offset_x": 2,
    "vela_shadow_offset_y": 2,
    "vela_capsule": 0,
    "vela_capsule_pinned": 0,
    "vela_capsule_animations": 1,
    "vela_capsule_events": 1,
    "vela_capsule_toggle": mangohud.CAPSULE_TOGGLE_DEFAULT,
}
METRICS = ("fps", "frametime", "frame_timing", "gpu_stats", "gpu_temp", "cpu_stats", "cpu_temp")
METRICS += ("ram", "vram")


def install_font():
    """Copy the bundled typeface to Vela's fonts, where a saved path stays valid.

    Profiles outlive this package, and the font browser finds the file there as
    an ordinary downloaded weight. Without a writable directory the bundled
    file itself still works.
    """
    from .google_fonts import FontFamily, save_file

    target = FontFamily("JetBrains Mono", "Monospace", ("600",)).path("600")
    try:
        if not target.is_file():
            for name in ("OFL.txt", "family.json"):
                save_file(target.parent / name, (FONT / name).read_bytes())
            save_file(target, (FONT / "600.ttf").read_bytes())
        return str(target)
    except OSError:
        return str(FONT / "600.ttf")


@lru_cache(maxsize=1)
def content():
    """The look as a complete MangoHud configuration without a frame limit."""
    look = {
        key: value
        for key, value in LOOK.items()
        if vela_mangohud_available() or not key.startswith("vela_")
    }
    metrics = {key: int(key in METRICS) for key in mangohud.METRIC_KEYS}
    fonts = {"font_file": install_font(), "font_file_text": ""}
    return mangohud.managed_content("", 0, "early", True, {**fonts, **look, **metrics})
