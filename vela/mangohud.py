"""Control already-loaded MangoHud through its watched configuration file."""

import ctypes
import fcntl
import math
import os
import re
import stat
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import hud_options
from .settings import command_names, validate

BEGIN = "# BEGIN VELA"
END = "# END VELA"


def default_config():
    return (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "MangoHud/MangoHud.conf"
    )


class ControlError(Exception):
    pass


@dataclass
class Session:
    pid: int
    start: str
    name: str
    config_dir: Path
    watched: Path | None
    explicit: bool
    reason: str = ""

    @property
    def identity(self):
        return self.pid, self.start

    @property
    def profile(self):
        name = self.name
        filename = f"wine-{name[:-4]}.conf" if name.lower().endswith(".exe") else f"{name}.conf"
        if any(c in filename for c in "/\\\0\r\n"):
            raise ControlError("Invalid process name.")
        return self.config_dir / filename

    @property
    def config(self):
        """The one file this program alone reads; None if Vela cannot tell.

        With MANGOHUD_CONFIGFILE MangoHud never looks at a profile by name.
        """
        return self.watched if self.explicit else self.profile


def read_environment(proc):
    return dict(
        item.split("=", 1)
        for item in (proc / "environ").read_bytes().decode(errors="replace").split("\0")
        if "=" in item
    )


def start_time(proc):
    return (proc / "stat").read_text().rsplit(")", 1)[1].split()[19]


def env_options(value):
    return {
        part.split("=", 1)[0].strip(): part.split("=", 1)[1].strip() if "=" in part else "1"
        for part in re.split(r"(?<!\\)[,;:]", value)
        if part.strip()
    }


def watch_details(proc):
    result = {}
    for fd in (proc / "fdinfo").iterdir():
        try:
            for line in fd.read_text().splitlines():
                if not line.startswith("inotify wd:"):
                    continue
                fields = dict(item.split(":", 1) for item in line.split() if ":" in item)
                identity = int(fields["ino"], 16), int(fields["sdev"], 16)
                handle = None
                if fields.get("f_handle"):
                    handle = int(fields["fhandle-type"], 16), bytes.fromhex(fields["f_handle"])
                result[identity] = handle
        except (OSError, ValueError, KeyError):
            continue
    return result


def file_handle(path):
    # Btrfs stat() exposes a subvolume device number, but inotify reports the
    # superblock device. Compare export handles rather than guessing by inode.
    class Handle(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("kind", ctypes.c_int), ("data", ctypes.c_ubyte * 128)]

    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, "name_to_handle_at", None)
    if function is None:
        return None
    function.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.POINTER(Handle),
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_int,
    ]
    function.restype = ctypes.c_int
    handle = Handle()
    handle.size = 128
    mount_id = ctypes.c_int()
    if function(-100, os.fsencode(path), ctypes.byref(handle), ctypes.byref(mount_id), 0) != 0:
        return None
    if handle.size > 128:
        return None
    return handle.kind, bytes(handle.data[: handle.size])


def file_id(path):
    info = path.stat()
    major, minor = os.major(info.st_dev), os.minor(info.st_dev)
    return info.st_ino, (minor & 0xFF) | (major << 8) | ((minor & ~0xFF) << 12)


def watched_config(proc, candidates):
    watches = watch_details(proc)
    for path in candidates:
        try:
            identity = file_id(path)
            if identity in watches:
                return path.resolve()
            same_inode = [
                handle for (inode, _), handle in watches.items() if inode == identity[0] and handle
            ]
            if same_inode and file_handle(path) in same_inode:
                return path.resolve()
        except OSError:
            pass
    return None


def inspect(pid):
    proc = Path("/proc") / str(pid)
    if proc.stat().st_uid != os.getuid():
        return None
    maps = (proc / "maps").read_text()
    if not re.search(r"/libMangoHud(?:_opengl)?\.so", maps):
        return None
    env = read_environment(proc)
    args = (proc / "cmdline").read_bytes().rstrip(b"\0").decode(errors="replace").split("\0")
    names = command_names(args)
    exe = (proc / "exe").readlink()
    name = next((name for name in names if name.lower().endswith(".exe")), exe.name)
    config_root = (
        Path(env.get("XDG_CONFIG_HOME") or str(Path(env.get("HOME", str(Path.home()))) / ".config"))
        / "MangoHud"
    )
    candidates = []
    explicit = bool(env.get("MANGOHUD_CONFIGFILE"))
    if explicit:
        path = Path(env["MANGOHUD_CONFIGFILE"])
        if not path.is_absolute():
            path = (proc / "cwd").resolve() / path
        candidates.append(path)
    else:
        candidates.extend(sorted(config_root.glob("*.conf")))
        candidates.extend(
            [
                exe.parent / "MangoHud.conf",
                (proc / "cwd") / "MangoHud.conf",
                Path("/etc/MangoHud.conf"),
            ]
        )
    watched = watched_config(proc, candidates)
    options = env_options(env.get("MANGOHUD_CONFIG", ""))
    reason = ""
    if "MANGOHUD_CONFIG" in env and options.get("read_cfg", "0") == "0":
        reason = "Its launch options replace the configuration file (MANGOHUD_CONFIG)."
    elif set(options) & {"fps_limit", "fps_limit_method", "no_display", "preset"}:
        reason = "Its launch options already set the limiter or the overlay (MANGOHUD_CONFIG)."
    elif watched is None:
        reason = "MangoHud uses no configuration file here, so there is nothing to limit."
    return Session(int(pid), start_time(proc), name, config_root, watched, explicit, reason)


# Programs seen without MangoHud: {pid: (start time, when to look again)}. Reading
# every memory map is most of a scan, and MangoHud is loaded early if at all.
_without = {}
SETTLED = 120  # seconds after which a program is looked at less often
LOOK_AGAIN = 10


def discover():
    """Running programs with MangoHud, those Vela can control first."""
    global _without
    result, without = [], {}
    now, user = time.monotonic(), os.getuid()
    uptime = float(Path("/proc/uptime").read_text().split()[0])
    ticks = os.sysconf("SC_CLK_TCK")
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        pid = int(proc.name)
        try:
            if proc.stat().st_uid != user:
                continue
            start = start_time(proc)
            seen = _without.get(pid)
            if seen is not None and seen[0] == start and now < seen[1]:
                without[pid] = seen
                continue
            session = inspect(pid)
            if session:
                result.append(session)
            else:
                settled = uptime - int(start) / ticks > SETTLED
                without[pid] = (start, now + (LOOK_AGAIN if settled else 0))
        except (OSError, ValueError, IndexError):
            continue
    _without = without
    return sorted(
        result, key=lambda session: (bool(session.reason), session.name.lower(), session.pid)
    )


def text_outline_enabled(content):
    values = re.findall(r"^\s*text_outline\s*(?:=\s*([^#\n]*))?(?:#.*)?$", content, re.M)
    return not values or values[-1].strip().lower() not in ("0", "false")


# A missing offset means the renderer's value. A configuration without a shadow
# starts from Vela's own offset instead, written out once the shadow is used, so
# existing shadows saved without an offset never move.
SHADOW_OFFSET_RENDERER = {"vela_shadow_offset_x": 0.0, "vela_shadow_offset_y": 4.0}
SHADOW_OFFSET_DEFAULT = {"vela_shadow_offset_x": 2.0, "vela_shadow_offset_y": 2.0}


def has_shadow_offset(content):
    return re.search(r"^\s*vela_shadow_offset_[xy]\s*=", content, re.M) is not None


def appearance_values(content):
    defaults = {
        "round_corners": 0.0,
        "background_alpha": 0.5,
        "font_size": 24.0,
        "alpha": 1.0,
        "font_scale": 1.0,
        "font_size_text": 24.0,
        "text_outline_thickness": 1.5,
        "vela_padding": 5.0,
        "vela_background_noise": 0.0,
        "vela_background_blur": 0.0,
        "vela_border_width": 0.0,
        "vela_border_alpha": 1.0,
        "vela_shadow_alpha": 0.0,
        "vela_shadow_blur": 16.0,
        **SHADOW_OFFSET_RENDERER,
    }
    for key in defaults:
        values = re.findall(r"^\s*" + key + r"\s*=\s*([^#\n]+)", content, re.M)
        if values:
            try:
                value = float(values[-1])
                low, high = {
                    "round_corners": (0, 100),
                    "background_alpha": (0, 1),
                    "font_size": (1, 256),
                    "alpha": (0, 1),
                    "font_scale": (0.1, 10),
                    "font_size_text": (1, 256),
                    "text_outline_thickness": (0, 10),
                    "vela_background_noise": (0, 1),
                    "vela_background_blur": (0, 32),
                    "vela_border_width": (0, 8),
                    "vela_border_alpha": (0, 1),
                    "vela_shadow_alpha": (0, 1),
                    "vela_shadow_blur": (0, 40),
                    "vela_shadow_offset_x": (-40, 40),
                    "vela_shadow_offset_y": (-40, 40),
                    "vela_padding": (0, 64),
                }[key]
                if low <= value <= high:
                    defaults[key] = value
            except ValueError:
                pass
    # Vela has one outline control: MangoHud's separate switch reads as 0 px.
    if not text_outline_enabled(content):
        defaults["text_outline_thickness"] = 0.0
    if not defaults["vela_shadow_alpha"] and not has_shadow_offset(content):
        defaults.update(SHADOW_OFFSET_DEFAULT)
    return defaults


# MangoHud's own colors for row names and the graph; written only once changed.
LABEL_COLORS = {
    "frametime_color": "00FF00",
    "gpu_color": "2E9762",
    "cpu_color": "2E97CB",
    "vram_color": "AD64C1",
    "ram_color": "C26693",
    "engine_color": "EB5B5B",
    "wine_color": "EB5B5B",
    "io_color": "A491D3",
    "network_color": "E07B85",
    "battery_color": "FF9078",
    "media_player_color": "FFFFFF",
    "horizontal_separator_color": "AD64C1",
}
COLORS = {
    "text_color": "FFFFFF",
    "background_color": "020202",
    "text_outline_color": "000000",
    "vela_border_color": "414141",
    "vela_shadow_color": "000000",
    **LABEL_COLORS,
}


def color_values(content):
    values = dict(COLORS)
    for raw in content.splitlines():
        key, _, value = raw.split("#", 1)[0].strip().partition("=")
        if key.strip() in values and re.fullmatch(r"[0-9a-fA-F]{6}", value.strip()):
            values[key.strip()] = value.strip().upper()
    return values


def text_values(content):
    values = {
        "no_small_font": False,
        "vela_capsule": False,
        "vela_capsule_pinned": False,
        "vela_capsule_animations": True,
        "vela_capsule_events": True,
    }
    for raw in content.splitlines():
        key, _, value = raw.split("#", 1)[0].strip().partition("=")
        if key.strip() in values:
            values[key.strip()] = value.strip().lower() not in ("0", "false")
    return values


METRIC_KEYS = (
    "fps",
    "frametime",
    "frame_timing",
    "gpu_stats",
    "gpu_temp",
    "cpu_stats",
    "cpu_temp",
    "ram",
    "vram",
    "gamemode",
    "vkbasalt",
    "engine_version",
    "vulkan_driver",
    "wine",
)


def metric_values(content):
    values = {
        key: key in ("fps", "frametime", "frame_timing", "gpu_stats", "cpu_stats")
        for key in METRIC_KEYS
    }
    for raw in content.splitlines():
        line = raw.split("#", 1)[0].strip()
        key, _, value = line.partition("=")
        if key.strip() in values:
            values[key.strip()] = value.strip().lower() not in ("0", "false")
    return values


def font_values(content):
    values = {"font_file": "", "font_file_text": ""}
    for raw in content.splitlines():
        key, separator, value = raw.split("#", 1)[0].strip().partition("=")
        if separator and key.strip() in values:
            values[key.strip()] = value.strip()
    return values


# Capsule HUD shortcut: X keysym names joined by "+", as MangoHud parses them.
CAPSULE_TOGGLE_DEFAULT = "Shift_L+F8"
SHORTCUT_PATTERN = r"[A-Za-z0-9_]{1,32}(?:\+[A-Za-z0-9_]{1,32}){0,3}"


def shortcut_values(content):
    values = {"vela_capsule_toggle": CAPSULE_TOGGLE_DEFAULT}
    for raw in content.splitlines():
        key, _, value = raw.split("#", 1)[0].strip().partition("=")
        if key.strip() in values and re.fullmatch(SHORTCUT_PATTERN, value.strip()):
            values[key.strip()] = value.strip()
    return values


# Still accepted, and ignored, by the native parser; dropped on the next save.
RETIRED_KEYS = ("vela_background_frost", "vela_sections")


def fps_limits(content):
    """Every saved limit in order: MangoHud uses the first, a shortcut the next."""
    found = re.findall(r"^\s*fps_limit\s*=\s*([^#\n]*)", content, re.M)
    limits = []
    for part in re.split("[,:+]", found[-1]) if found else ():
        try:
            value = float(part)
        except ValueError:
            continue
        if math.isfinite(value) and 0 <= value <= 1000:
            limits.append(value)
    return limits


def with_limit(limits, fps):
    """Make `fps` the active limit and keep the others for the shortcut."""
    if len(limits) < 2:
        return [fps]
    if fps in limits:
        first = limits.index(fps)
        return limits[first:] + limits[:first]
    return [fps, *limits[1:]]


def managed_content(content, fps, method, show_hud, appearance=None, limits=None):
    """The configuration with Vela's block; `limits` is a whole list for the shortcut."""
    if method not in ("early", "late"):
        raise ControlError("Unknown limiter mode.")
    validate("process", fps)
    outline_enabled = text_outline_enabled(content)
    further = hud_options.values(content)
    if appearance is not None:
        further.update({k: v for k, v in appearance.items() if k in further})
        appearance = {k: v for k, v in appearance.items() if k not in further}
    # Remove retired options when saving or preparing a preview. The outline
    # switch is derived from the thickness below, and graphs lines add up.
    content = "".join(
        line
        for line in content.splitlines(keepends=True)
        if line.split("#", 1)[0].partition("=")[0].strip()
        not in (*RETIRED_KEYS, *hud_options.ADDITIVE, "text_outline")
    )
    saved_appearance = {}
    for key, value in font_values(content).items():
        if re.search(r"^\s*" + key + r"\s*=", content, re.M):
            saved_appearance[key] = value
    for key, value in text_values(content).items():
        if re.search(r"^\s*" + key + r"\s*(?:=|$)", content, re.M):
            saved_appearance[key] = int(value)
    for key, value in color_values(content).items():
        if re.search(r"^\s*" + key + r"\s*=", content, re.M):
            saved_appearance[key] = value
    for key, value in shortcut_values(content).items():
        if re.search(r"^\s*" + key + r"\s*=", content, re.M):
            saved_appearance[key] = value
    for key, value in appearance_values(content).items():
        if re.search(r"^\s*" + key + r"\s*=", content, re.M):
            saved_appearance[key] = value
    for key, value in metric_values(content).items():
        if re.search(r"^\s*" + key + r"\s*(?:=|$)", content, re.M):
            saved_appearance[key] = int(value)
    if not outline_enabled:
        saved_appearance["text_outline_thickness"] = 0
    if appearance is not None:
        saved_appearance.update(appearance)
    for key in (*RETIRED_KEYS, "text_outline"):
        saved_appearance.pop(key, None)
    # Canonical order for the extension regardless of which options were read
    # from disk first. Do not reorder metrics: their order controls HUD layout.
    for key in (
        "vela_padding",
        "vela_background_noise",
        "vela_background_blur",
        "vela_border_color",
        "vela_border_width",
        "vela_border_alpha",
        "vela_shadow_color",
        "vela_shadow_alpha",
        "vela_shadow_blur",
        "vela_shadow_offset_x",
        "vela_shadow_offset_y",
        "vela_capsule",
        "vela_capsule_pinned",
        "vela_capsule_animations",
        "vela_capsule_events",
        "vela_capsule_toggle",
    ):
        if key in saved_appearance:
            saved_appearance[key] = saved_appearance.pop(key)
    # Offsets left out of the file must read back as the same values.
    implied_offset = SHADOW_OFFSET_RENDERER
    offset = {key: saved_appearance.get(key) for key in SHADOW_OFFSET_DEFAULT}
    if not saved_appearance.get("vela_shadow_alpha") and not has_shadow_offset(content):
        if offset == SHADOW_OFFSET_DEFAULT:
            implied_offset = SHADOW_OFFSET_DEFAULT
        elif offset == SHADOW_OFFSET_RENDERER:
            implied_offset = {}
    extra = ""
    for key, value in saved_appearance.items():
        if key == "vela_padding":
            if (
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 <= value <= 64
            ):
                raise ControlError("Padding must be between 0 and 64 px.")
            if value == 5 and not re.search(r"^\s*vela_padding\s*=", content, re.M):
                continue
        if key == "vela_background_blur":
            if (
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 <= value <= 32
            ):
                raise ControlError("Background blur must be between 0 and 32 px.")
            if not value and not re.search(r"^\s*vela_background_blur\s*=", content, re.M):
                continue
        if key == "vela_background_noise":
            if (
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 <= value <= 1
            ):
                raise ControlError("Background effects must be between 0 and 1.")
            # Keep default configurations compatible with stock MangoHud.
            # An explicit zero is needed if an earlier setting must be overridden.
            if not value and not re.search(r"^\s*" + key + r"\s*=", content, re.M):
                continue
        if key in ("vela_border_width", "vela_border_alpha"):
            high = 8 if key == "vela_border_width" else 1
            if (
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 <= value <= high
            ):
                raise ControlError("Border width must be 0–8 px and opacity must be 0–100%.")
        if key in ("vela_border_color", "vela_border_width", "vela_border_alpha"):
            default = {
                "vela_border_color": "414141",
                "vela_border_width": 0,
                "vela_border_alpha": 1,
            }[key]
            if value == default and not re.search(r"^\s*" + key + r"\s*=", content, re.M):
                continue
        if key.startswith("vela_shadow_"):
            defaults = {
                "vela_shadow_color": "000000",
                "vela_shadow_alpha": 0,
                "vela_shadow_blur": 16,
            }
            if key not in defaults and key not in SHADOW_OFFSET_DEFAULT:
                raise ControlError("Unknown shadow setting.")
            if key != "vela_shadow_color":
                low, high = {
                    "vela_shadow_alpha": (0, 1),
                    "vela_shadow_blur": (0, 40),
                    "vela_shadow_offset_x": (-40, 40),
                    "vela_shadow_offset_y": (-40, 40),
                }[key]
                if (
                    not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or not low <= value <= high
                ):
                    raise ControlError("Invalid shadow opacity, softness or offset.")
            default = {**defaults, **implied_offset}.get(key)
            if value == default and not re.search(r"^\s*" + key + r"\s*=", content, re.M):
                continue
        if key in (
            "vela_capsule",
            "vela_capsule_pinned",
            "vela_capsule_animations",
            "vela_capsule_events",
        ):
            if value not in (0, 1):
                raise ControlError("HUD layout options must be on or off.")
            value = int(value)
            # Write the default only to override an earlier saved value.
            default = int(key in ("vela_capsule_animations", "vela_capsule_events"))
            if value == default and not re.search(r"^\s*" + key + r"\s*=", content, re.M):
                continue
        if key == "vela_capsule_demo":
            # Preview-only trigger for the event badge demo; never saved.
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < 2**31:
                raise ControlError("Invalid Capsule HUD demo counter.")
            if value:
                extra += f"{key}={value}\n"
            continue
        if key == "vela_capsule_toggle":
            if not isinstance(value, str) or not re.fullmatch(SHORTCUT_PATTERN, value):
                raise ControlError("The Capsule HUD shortcut must be one to four key names.")
            if value == CAPSULE_TOGGLE_DEFAULT and not re.search(
                r"^\s*" + key + r"\s*=", content, re.M
            ):
                continue
            extra += f"{key}={value}\n"
            continue
        if key in ("font_file", "font_file_text"):
            if not isinstance(value, str) or any(c in value for c in "\r\n\0#"):
                raise ControlError("Font paths cannot contain line breaks, null characters or #.")
            extra += f"{key}={value}\n"
        elif key in COLORS:
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{6}", value):
                raise ControlError("Colors must use six hexadecimal digits (RRGGBB).")
            if value.upper() == LABEL_COLORS.get(key) and not re.search(
                r"^\s*" + key + r"\s*=", content, re.M
            ):
                continue
            extra += f"{key}={value.upper()}\n"
        else:
            extra += f"{key}={value:g}\n"
            if key == "text_outline_thickness" and not value:
                # MangoHud's horizontal separators only look at the switch.
                extra += "text_outline=0\n"
    content = re.sub(r"(?m)^# BEGIN VELA\n.*?^# END VELA\n?", "", content, flags=re.S)
    try:
        extra += hud_options.difference(content, further)
    except ValueError as error:
        raise ControlError(str(error)) from None
    return (content.rstrip("\n") + "\n\n" if content else "") + (
        f"{BEGIN}\nfps_limit={','.join(f'{limit:g}' for limit in limits or [fps])}\n"
        f"fps_limit_method={method}\n"
        f"no_display={0 if show_hud else 1}\n{extra}{END}\n"
    )


def edit_watched(path, transform, skip_unchanged=False):
    # Preserve inode: MangoHud watches the file rather than the directory.
    with path.open("r+b") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        info = os.fstat(stream.fileno())
        if info.st_uid != os.getuid() or not stat.S_ISREG(info.st_mode):
            raise ControlError(
                "The configuration must be a regular file owned by the current user."
            )
        previous = stream.read()
        content = transform(previous)
        if skip_unchanged and content == previous:
            return
        stream.seek(0)
        stream.write(content)
        stream.truncate()
        stream.flush()
        os.fsync(stream.fileno())


def replace_watched(path, content):
    edit_watched(path, lambda previous: content)


def values_from_content(content):
    options = {}
    for line in content.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            key, separator, value = line.partition("=")
            options[key.strip()] = value.strip() if separator else "1"
    fps = next(iter(fps_limits(content)), 0)
    method = options.get("fps_limit_method", "early")
    return (
        fps,
        method if method in ("early", "late") else "early",
        options.get("no_display", "0").lower() not in ("1", "true"),
    )


def look_values(content):
    """Everything the Customization panel edits, as MangoHud reads it."""
    return {
        **font_values(content),
        **metric_values(content),
        **color_values(content),
        **text_values(content),
        **shortcut_values(content),
        **appearance_values(content),
        **hud_options.values(content),
    }


def config_values(path):
    try:
        content = path.read_text() if path else ""
    except FileNotFoundError:
        content = ""
    return values_from_content(content)


def save_appearance(path, appearance, template=None):
    """Save editor values, preserving the file's limiter and unrelated options.

    Existing watched files keep their inode. The read/modify/write operation is
    held under one lock so cooperating Vela instances do not lose updates.
    """

    def updated(content):
        return managed_content(
            content, *values_from_content(content), appearance, limits=fps_limits(content)
        ).encode()

    if path.exists():
        edit_watched(path, lambda previous: updated(previous.decode("utf-8")), skip_unchanged=True)
    else:
        content = template.read_text() if template and template.exists() else ""
        content = updated(content)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation avoids overwriting a profile created concurrently.
        with path.open("xb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())


def profile_config(session, global_config=None):
    """Choose existing game settings before falling back to the global template."""
    if session.config is not None and session.config.is_file():
        return session.config
    global_path = (
        Path(global_config).expanduser() if global_config else session.config_dir / "MangoHud.conf"
    )
    return global_path if global_path.is_file() else session.watched


def apply(session, fps, method="early", show_hud=False, global_config=None):
    current = inspect(session.pid)
    if current is None or current.identity != session.identity:
        raise ControlError("The selected application is no longer running.")
    if current.reason:
        raise ControlError(current.reason)
    source = current.watched
    if source is None:
        raise ControlError("MangoHud configuration not found.")
    if source.stat().st_uid != os.getuid():
        raise ControlError("MangoHud is watching a system file; it cannot be changed.")
    if current.explicit:
        others = [
            other for other in discover() if other.pid != current.pid and other.watched == source
        ]
        if others:
            raise ControlError(
                "This configuration file is shared with another MangoHud application."
            )
        target = source
    else:
        if current.profile.is_symlink():
            raise ControlError(
                "The MangoHud profile is a symlink; the shared file will not be changed."
            )
        target = current.profile.resolve()

    def limited(content):
        limits = with_limit(fps_limits(content), float(fps))
        return managed_content(content, fps, method, show_hud, limits=limits).encode()

    def updated(previous):
        return limited(previous.decode("utf-8"))

    if target == source:
        edit_watched(source, updated)
    else:
        # Create a per-game profile; nudge the current watcher to re-evaluate
        # config precedence and move its watch to that profile.
        target.parent.mkdir(parents=True, exist_ok=True)
        template = profile_config(current, global_config)
        base = template.read_text() if template else ""
        content = limited(base)
        if target.exists():
            edit_watched(target, updated)
        else:
            fd, temp = tempfile.mkstemp(prefix=".vela-", dir=target.parent)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, target)
            finally:
                Path(temp).unlink(missing_ok=True)
        edit_watched(source, lambda previous: previous or b"\n")
    return target
