"""MangoHud's further options: names, defaults and values, without any widgets.

The basic look (fonts, colors, effects, main metrics) stays in mangohud.py. Every
option here keeps MangoHud's own default and is written only while it differs from
the rest of the file, so an untouched option never appears in a configuration.
Names, defaults and formats follow MangoHud 0.8.2 (src/overlay_params.cpp).
"""

import math
import re
from typing import NamedTuple

SHORTCUT = r"[A-Za-z0-9_]{1,32}(?:\+[A-Za-z0-9_]{1,32}){0,3}"


class Option(NamedTuple):
    """One option. `kind` decides its value and its control:

    switch 0/1, number float, choice text, text, folder path, keys "Shift_L+F2",
    set comma-separated names, levels "60,90", colors three RRGGBB values.
    """

    kind: str
    label: str
    tip: str
    default: object = 0
    low: float = 0
    high: float = 0
    step: float = 1
    decimals: int = 0
    suffix: str = ""
    floor: str = ""  # shown instead of the lowest number or for an empty text
    choices: tuple = ()
    table: bool = False  # drawn only by MangoHud's table, not by Vela's layouts
    game: bool = False  # meaningless or unwanted in Vela's own preview
    look: bool = True  # part of the look that Vela's default replaces


def switch(label, tip, **more):
    return Option("switch", label, tip, **more)


def row(label, tip, **more):
    return Option("switch", label, tip, table=True, **more)


def number(label, tip, default, low, high, **more):
    return Option("number", label, tip, float(default), low, high, **more)


def keys(label, tip, default):
    return Option("keys", label, tip, default, look=False, game=True)


LEVELS = "The second color starts at the first value, the third at the second."
LOAD_COLORS = "39F900,FDFD09,B22222"
RESTART = " Restart the game to apply."

OPTIONS = {
    # Frame rate and graphs
    "fps_color_change": row("Color FPS by value", "Color the frame rate by how high it is."),
    "fps_value": Option("levels", "FPS levels", LEVELS, "30,60", 0, 1000),
    "fps_color": Option("colors", "FPS colors", "Low, medium, high.", "B22222,FDFD09,39F900"),
    "fps_metrics": Option(
        "set",
        "Averages",
        "Measured since the game started or since the reset shortcut.",
        "",
        choices=(("Average FPS", "avg"), ("1% low", "0.01"), ("0.1% low", "0.001")),
        table=True,
    ),
    "show_fps_limit": row("FPS limit", "Show the active frame limit."),
    "frame_count": row("Frame count", "Count the frames since the game started."),
    "hide_fps_superscript": switch(
        "Hide FPS unit", "Hide the small FPS next to the number in the table layout."
    ),
    "fps_text": Option(
        "text",
        "FPS row name",
        "Replaces the graphics API name in the table layout.",
        "",
        floor="Graphics API",
    ),
    "fps_sampling_period": number(
        "Refresh values every",
        "Time between updates of the numbers (fps_sampling_period).",
        500,
        50,
        5000,
        step=50,
        suffix=" ms",
    ),
    "dynamic_frame_timing": switch(
        "Fit graph to values", "Scale the frame time graph to its current range."
    ),
    "frame_timing_detailed": row("Detailed graph", "Draw the frame time graph with more detail."),
    "histogram": row("Histogram", "Draw the graphs as bars instead of a line."),
    "throttling_status_graph": row(
        "Mark throttling", "Mark GPU throttling on the frame time graph."
    ),
    "graphs": Option(
        "set",
        "More graphs",
        "Each one adds its own graph.",
        "",
        choices=(
            ("GPU load", "gpu_load"),
            ("GPU temperature", "gpu_temp"),
            ("GPU clock", "gpu_core_clock"),
            ("VRAM clock", "gpu_mem_clock"),
            ("VRAM", "vram"),
            ("CPU load", "cpu_load"),
            ("CPU temperature", "cpu_temp"),
            ("RAM", "ram"),
        ),
        table=True,
    ),
    # System, time and media
    "gpu_name": row("GPU name", "Show the graphics card's name."),
    "resolution": row("Resolution", "Show the resolution the game renders its window in."),
    "present_mode": row("Present mode", "Show how frames reach the screen, such as FIFO."),
    "display_server": row("Display server", "Show whether the game uses X11 or Wayland."),
    "winesync": row("Wine sync", "Show Wine's synchronization method, such as fsync or NTSync."),
    "exec_name": row("Program name", "Show the name of the game's executable."),
    "arch": row("Architecture", "Show whether the game is 32-bit or 64-bit."),
    "version": row("MangoHud version", "Show MangoHud's version."),
    "engine_short_names": switch(
        "Short API names", "Shorten names such as OpenGL to OGL in the table layout."
    ),
    "hide_engine_names": switch(
        "Hide API names", "Hide the graphics API next to the frame rate in the table layout."
    ),
    "time": row("Clock", "Show the current time."),
    "time_no_label": switch("Hide clock label", "Show the time without its name."),
    "time_format": Option(
        "choice",
        "Clock format",
        "How the time is written (time_format).",
        "%T",
        choices=(
            ("24-hour with seconds", "%T"),
            ("24-hour", "%H:%M"),
            ("12-hour", "%I:%M %p"),
            ("Date and time", "%d.%m %H:%M"),
        ),
    ),
    "duration": row("Play time", "Show how long the game has been running."),
    "media_player": row("Now playing", "Show the track from your media player."),
    "media_player_name": Option(
        "text",
        "Player",
        "Follow only this player, such as spotify.",
        "",
        floor="Any player",
    ),
    "media_player_format": Option(
        "text",
        "Track lines",
        "One line per part, separated by ; with {title}, {artist} and {album}.",
        "{title};{artist};{album}",
    ),
    "font_scale_media_player": number(
        "Track text scale",
        "Size of the track text relative to the additional text font.",
        0.55,
        0.1,
        3,
        step=0.05,
        decimals=2,
        suffix=" ×",
    ),
    # Gamescope and Steam Deck
    "fsr": row("FSR status", "Show whether Gamescope upscales with FSR."),
    "hide_fsr_sharpness": switch("Hide sharpness", "Leave out the FSR sharpness value."),
    "hdr": row("HDR status", "Show whether Gamescope outputs HDR."),
    "refresh_rate": row("Refresh rate", "Show the screen's refresh rate in Gamescope."),
    "debug": row("Gamescope latency", "Graph Gamescope's own frame time and latency."),
    "mangoapp_steam": switch("Show over Steam", "Keep the Gamescope overlay above Steam's menus."),
    "fan": row("Steam Deck fan", "Show the Steam Deck's fan speed."),
    # Graphics card
    "gpu_core_clock": row("Core clock", "Show the GPU core clock."),
    "gpu_power": row("Power", "Show the GPU's power draw."),
    "gpu_power_limit": switch("Power limit", "Add the power limit to the power draw."),
    "gpu_efficiency": switch("Frames per joule", "Show how much energy the GPU uses for frames."),
    "gpu_junction_temp": row("Hotspot temperature", "Show the hottest point of the GPU."),
    "gpu_fan": row("Fan speed", "Show the GPU fan: RPM on AMD, percent on NVIDIA."),
    "gpu_voltage": row("Voltage", "Show the GPU voltage. Works only on AMD."),
    "throttling_status": row("Throttling", "Appears only while the GPU slows itself down."),
    "gpu_load_change": row("Color GPU load by value", "Color the GPU load by how high it is."),
    "gpu_load_value": Option("levels", "GPU load levels", LEVELS, "60,90", 0, 100),
    "gpu_load_color": Option("colors", "GPU load colors", "Low, medium, high.", LOAD_COLORS),
    "gpu_text": Option(
        "text",
        "GPU row name",
        "Replaces GPU in the table layout. Separate several cards with commas.",
        "",
        floor="GPU",
    ),
    "gpu_list": Option(
        "set",
        "Shown graphics cards",
        "With none selected, MangoHud chooses.",
        "",
        choices=(("GPU 0", "0"), ("GPU 1", "1"), ("GPU 2", "2"), ("GPU 3", "3")),
        look=False,
    ),
    # Processor
    "cpu_mhz": row("Clock speed", "Show the CPU clock."),
    "cpu_power": row("Power", "Show the CPU's power draw, where the system allows reading it."),
    "cpu_efficiency": switch("Frames per joule", "Show how much energy the CPU uses for frames."),
    "cpu_load_change": row("Color CPU load by value", "Color the CPU load by how high it is."),
    "cpu_load_value": Option("levels", "CPU load levels", LEVELS, "60,90", 0, 100),
    "cpu_load_color": Option("colors", "CPU load colors", "Low, medium, high.", LOAD_COLORS),
    "cpu_text": Option(
        "text", "CPU row name", "Replaces CPU in the table layout.", "", floor="CPU"
    ),
    "core_load": row("Load per core", "Show the load and clock of every CPU core."),
    "core_bars": switch("As bars", "Draw the cores as a bar graph."),
    "core_type": switch("Core type", "Mark performance and efficiency cores."),
    "core_load_change": switch(
        "Color by value", "Color each core by its load, with the CPU load levels."
    ),
    # Memory, storage, network and battery
    "swap": row("Swap", "Show swap next to RAM. Needs RAM usage."),
    "gpu_mem_clock": row("VRAM clock", "Show the VRAM clock. Needs VRAM usage."),
    "gpu_mem_temp": row("VRAM temperature", "Show the VRAM temperature. Needs VRAM usage."),
    "proc_vram": row("Game VRAM", "Show the VRAM used by the game alone. Needs GPU usage."),
    "procmem": row("Game RAM", "Show the memory used by the game alone."),
    "procmem_shared": switch("Shared", "Add the game's shared memory."),
    "procmem_virt": switch("Virtual", "Add the game's virtual memory."),
    "io_read": row("Disk reads", "Show how much the game reads from disk."),
    "io_write": row("Disk writes", "Show how much the game writes to disk."),
    "network": Option(
        "choice",
        "Network traffic",
        "Show upload and download speed.",
        "",
        choices=(("Off", ""), ("All interfaces", "1")),
        table=True,
    ),
    "battery": row("Battery", "Show the battery's charge."),
    "battery_icon": switch("Icon", "Show the charge as an icon."),
    "battery_watt": switch("Power draw", "Add the battery's power draw."),
    "battery_time": switch("Time left", "Add the remaining battery time."),
    "device_battery": Option(
        "set",
        "Device batteries",
        "Show the charge of wireless devices.",
        "",
        choices=(("Gamepad", "gamepad"), ("Mouse", "mouse")),
        table=True,
    ),
    "device_battery_icon": switch("Device icons", "Show the device charge as an icon."),
    "temp_fahrenheit": row("Fahrenheit", "Show every temperature in °F."),
    "flip_efficiency": switch(
        "Joules per frame", "Show efficiency as joules per frame instead of frames per joule."
    ),
    # Layout
    "position": Option(
        "choice",
        "Position",
        "Where the HUD sits in the game.",
        "top-left",
        choices=(
            ("Top left", "top-left"),
            ("Top center", "top-center"),
            ("Top right", "top-right"),
            ("Middle left", "middle-left"),
            ("Middle right", "middle-right"),
            ("Bottom left", "bottom-left"),
            ("Bottom center", "bottom-center"),
            ("Bottom right", "bottom-right"),
        ),
        look=False,
    ),
    "offset_x": number(
        "Horizontal offset",
        "Negative moves left, positive moves right. Any positive offset replaces the edge margin.",
        0,
        -4000,
        4000,
        suffix=" px",
        look=False,
    ),
    "offset_y": number(
        "Vertical offset",
        "Negative moves up, positive moves down. Any positive offset replaces the edge margin.",
        0,
        -4000,
        4000,
        suffix=" px",
        look=False,
    ),
    "hud_no_margin": switch(
        "No edge margin", "Put the HUD right at the edge of the screen.", look=False
    ),
    "horizontal": row("Horizontal", "Lay the metrics out in one line.", look=False),
    "horizontal_stretch": switch(
        "Full width", "Stretch the line across the whole screen.", default=1, look=False
    ),
    "hud_compact": row("Compact", "Shorten the rows by leaving out names.", look=False),
    "width": number(
        "Width",
        "Fixed HUD width. Auto follows the font size and columns.",
        0,
        0,
        4000,
        step=10,
        suffix=" px",
        floor="Auto",
        look=False,
    ),
    "table_columns": number(
        "Table columns", "Columns in MangoHud's table layout.", 3, 1, 64, look=False
    ),
    "cellpadding_y": number(
        "Row spacing",
        "Space between rows of MangoHud's table layout, relative to the text size.",
        -0.085,
        -1,
        2,
        step=0.01,
        decimals=3,
        look=False,
    ),
    # Text
    "font_size_secondary": number(
        "Small text size",
        "Size of secondary text such as versions. Auto is 55% of the font size.",
        0,
        0,
        48,
        suffix=" px",
        floor="Auto",
    ),
    "font_glyph_ranges": Option(
        "set",
        "Extra characters",
        "Load more scripts, if the font has them. Each one uses more memory.",
        "",
        choices=(
            ("Latin Extended-A", "latin_ext_a"),
            ("Latin Extended-B", "latin_ext_b"),
            ("Cyrillic", "cyrillic"),
            ("Vietnamese", "vietnamese"),
            ("Thai", "thai"),
            ("Japanese", "japanese"),
            ("Korean", "korean"),
            ("Chinese", "chinese"),
            ("Simplified Chinese", "chinese_simplified"),
        ),
        look=False,
    ),
    # Game
    "vsync": Option(
        "choice",
        "Vulkan VSync",
        "Also covers DirectX games through Proton." + RESTART,
        "-1",
        choices=(
            ("Game's choice", "-1"),
            ("Adaptive", "0"),
            ("Off", "1"),
            ("Mailbox", "2"),
            ("On", "3"),
        ),
        game=True,
        look=False,
    ),
    "gl_vsync": Option(
        "choice",
        "OpenGL VSync",
        "Used by OpenGL games." + RESTART,
        "-2",
        choices=(
            ("Game's choice", "-2"),
            ("Adaptive", "-1"),
            ("Off", "0"),
            ("On", "1"),
            ("Half refresh rate", "2"),
        ),
        game=True,
        look=False,
    ),
    "af": number(
        "Anisotropic filtering",
        "Sharper textures at an angle, in Vulkan games." + RESTART,
        -1,
        -1,
        16,
        suffix=" ×",
        floor="Game's choice",
        game=True,
        look=False,
    ),
    "picmip": number(
        "Texture detail bias",
        "Negative is sharper, positive is blurrier, in Vulkan games." + RESTART,
        -17,
        -17,
        16,
        floor="Game's choice",
        game=True,
        look=False,
    ),
    "trilinear": switch(
        "Force trilinear", "Smooth steps between texture sizes." + RESTART, game=True, look=False
    ),
    "bicubic": switch(
        "Force bicubic",
        "Smoother enlarged textures, if the driver supports it." + RESTART,
        game=True,
        look=False,
    ),
    "retro": switch(
        "Blocky textures", "Turn texture smoothing off." + RESTART, game=True, look=False
    ),
    "toggle_hud": keys("Show or hide HUD", "Hides the HUD in games (toggle_hud).", "Shift_R+F12"),
    "toggle_hud_position": keys(
        "Next position",
        "Moves the HUD to the next corner or edge (toggle_hud_position).",
        "Shift_R+F11",
    ),
    "toggle_preset": keys("Next preset", "Switches between MangoHud's presets.", "Shift_R+F10"),
    "toggle_fps_limit": keys(
        "Next FPS limit",
        "Switches between limits when the file lists several (fps_limit).",
        "Shift_L+F1",
    ),
    "reset_fps_metrics": keys("Reset averages", "Starts the FPS averages again.", "Shift_R+F9"),
    "reload_cfg": keys(
        "Reload configuration", "Reads the configuration file again (reload_cfg).", "Shift_L+F4"
    ),
    "toggle_logging": keys(
        "Start or stop a log", "Records frame times to a file (toggle_logging).", "Shift_L+F2"
    ),
    "output_folder": Option(
        "folder", "Log folder", "Where logs are saved (output_folder).", "", game=True, look=False
    ),
    "autostart_log": number(
        "Start automatically after",
        "Seconds from the start of the game.",
        0,
        0,
        3600,
        suffix=" s",
        floor="Off",
        game=True,
        look=False,
    ),
    "log_duration": number(
        "Stop after",
        "Length of a log in seconds.",
        0,
        0,
        36000,
        suffix=" s",
        floor="Until stopped",
        game=True,
        look=False,
    ),
    "log_interval": number(
        "Record every",
        "Time between entries in a log.",
        0,
        0,
        10000,
        step=10,
        suffix=" ms",
        floor="Every frame",
        game=True,
        look=False,
    ),
    "log_versioning": switch(
        "Add version details",
        "Write more headers to the log. FlightlessMango.com cannot read these logs.",
        game=True,
        look=False,
    ),
    "permit_upload": switch(
        "Allow uploads",
        "Lets the two shortcuts below send your logs to FlightlessMango.com, a public website.",
        game=True,
        look=False,
    ),
    "upload_log": keys("Upload last log", "Sends the newest log (upload_log).", "Shift_L+F3"),
    "upload_logs": keys("Upload all logs", "Sends every log (upload_logs).", "Control_L+F3"),
    "blacklist": Option(
        "text",
        "Never show in",
        "Program names separated by commas. Only the global configuration can exclude programs.",
        "",
        floor="No programs",
        game=True,
        look=False,
    ),
    "gl_size_query": Option(
        "choice",
        "OpenGL size from",
        "Try another source if the HUD has the wrong size in an OpenGL game.",
        "drawable",
        choices=(("Window", "drawable"), ("Viewport", "viewport"), ("Scissor box", "scissorbox")),
        game=True,
        look=False,
    ),
    "gl_dont_flip": switch(
        "Keep OpenGL origin",
        "Try this if the HUD is upside down, for example in Ryujinx.",
        game=True,
        look=False,
    ),
    "fcat": switch(
        "FCAT bar",
        "Draw a colored bar for frame analysis with a capture device.",
        game=True,
        look=False,
    ),
    "fcat_overlay_width": number(
        "Bar width",
        "At least 20 px is recommended.",
        24,
        1,
        200,
        suffix=" px",
        game=True,
        look=False,
    ),
    "fcat_screen_edge": Option(
        "choice",
        "Bar edge",
        "The side of the screen with the bar.",
        "0",
        choices=(("Left", "0"), ("Bottom", "1"), ("Right", "2"), ("Top", "3")),
        game=True,
        look=False,
    ),
}
GAME_ONLY = frozenset(key for key, option in OPTIONS.items() if option.game)
# MangoHud draws every graphs line it finds; a later one does not replace it.
ADDITIVE = ("graphs",)


def parse(key, raw):
    """The value MangoHud would read, in this module's form; None if it is unusable."""
    option, raw = OPTIONS[key], raw.strip()
    if option.kind == "switch":
        digits = re.match(r"[+-]?\d+", raw)  # as strtol: words such as "true" mean 0
        return int(bool(digits and int(digits[0])))
    if option.kind == "number":
        try:
            value = float(raw)
        except ValueError:
            return None
        return value if math.isfinite(value) and abs(value) < 1e9 else None
    if option.kind == "set":
        names = [name.strip().lower() for name in re.split("[,:+]", raw) if name.strip()]
        known = [name for _, name in option.choices if name in names]
        return ",".join([*known, *dict.fromkeys(name for name in names if name not in known)])
    if option.kind == "levels":
        return raw.replace(" ", "") if re.fullmatch(r"\d{1,6}\s*,\s*\d{1,6}", raw) else None
    if option.kind == "colors":
        value = raw.replace(" ", "").upper()
        return value if re.fullmatch(r"[0-9A-F]{6}(,[0-9A-F]{6}){2}", value) else None
    if option.kind == "keys":
        return raw if re.fullmatch(SHORTCUT, raw) else None
    return raw


def values(content):
    """Every option as the configuration sets it; MangoHud's default elsewhere."""
    result = {key: option.default for key, option in OPTIONS.items()}
    for line in content.splitlines():
        key, separator, raw = line.split("#", 1)[0].partition("=")
        key = key.strip()
        if key not in OPTIONS:
            continue
        raw = raw if separator else "1"
        if key in ADDITIVE and result[key]:
            raw = f"{result[key]},{raw}"
        value = parse(key, raw)
        if value is not None:
            result[key] = value
    return result


def line(key, value):
    """One configuration line; refuses anything MangoHud could misread."""
    if OPTIONS[key].kind in ("switch", "number"):
        if isinstance(value, str) or not math.isfinite(value):
            raise ValueError(f"{OPTIONS[key].label} must be a number.")
        return f"{key}={int(value) if OPTIONS[key].kind == 'switch' else format(value, '.10g')}\n"
    if not isinstance(value, str) or re.search("[\r\n\0#]", value) or value != value.strip():
        raise ValueError(f"{OPTIONS[key].label} cannot contain line breaks or #.")
    if parse(key, value) != value:
        raise ValueError(f"{OPTIONS[key].label} has an unusable value.")
    return f"{key}={value}\n"


def difference(content, chosen):
    """Lines that turn what `content` already sets into the chosen values."""
    present = values(content)
    return "".join(line(key, chosen[key]) for key in OPTIONS if chosen[key] != present[key])


def for_preview(content):
    """Leave out what must not act on Vela's own scene, such as automatic logs."""
    return "".join(
        text
        for text in content.splitlines(keepends=True)
        if text.split("#", 1)[0].partition("=")[0].strip() not in GAME_ONLY
    )


def uses_table(chosen):
    """Whether a row is on that only MangoHud's own table layout can draw."""
    return any(chosen[key] != option.default for key, option in OPTIONS.items() if option.table)
