"""Input validation, plain-language errors and Linux/Wine process-name helpers."""

import errno
import json
import math
from pathlib import Path

REASONS = {
    errno.EACCES: "You do not have permission to use {name}.",
    errno.EPERM: "You do not have permission to use {name}.",
    errno.ENOENT: "{name} does not exist.",
    errno.EISDIR: "{name} is a folder, not a file.",
    errno.ENOTDIR: "Part of the path to {name} is not a folder.",
    errno.ELOOP: "{name} is a symlink that points to itself.",
    errno.EROFS: "{name} is on a read-only disk.",
    errno.ENOSPC: "The disk is full.",
    errno.EDQUOT: "Your disk quota is used up.",
}


def explain(error):
    """Say in plain words what the system reported; Vela's own errors already do."""
    if isinstance(error, UnicodeDecodeError):
        return "The file is not plain UTF-8 text."
    if isinstance(error, json.JSONDecodeError):
        return "The file is damaged: it is not valid JSON."
    if isinstance(error, OSError) and error.errno in REASONS:
        name = Path(str(error.filename)).name if error.filename else ""
        text = REASONS[error.errno].format(name=name or "the file")
        return text[0].upper() + text[1:] if not name else text
    return str(error)


def user_path(text):
    """Expand ~ in typed text; an unknown user is an ordinary invalid value."""
    try:
        return Path(text).expanduser()
    except RuntimeError:
        raise ValueError(f"There is no home folder for {Path(text).parts[0]}.") from None


def validate(process, fps):
    process = process.strip()
    if (
        not process
        or len(process.encode()) > 255
        or any(c in process for c in "\t\r\n/\\\0")
        or process in (".", "..")
    ):
        raise ValueError("Enter a process name only, for example Cyberpunk2077.exe.")
    if not math.isfinite(fps) or not 0 <= fps <= 1000:
        raise ValueError("The limit must be between 0 and 1000 FPS; 0 means unlimited.")
    return process, float(fps)


def command_names(args):
    if not args:
        return []
    hosts = {"wine", "wine64", "wine-preloader", "wine64-preloader"}

    def base(value):
        return ascii_lower(value.replace("\\", "/").rsplit("/", 1)[-1])

    names = [args[0]]
    if base(args[0]) in hosts:
        for arg in args[1:]:
            if base(arg) in hosts:
                continue
            if arg and not arg.startswith("-"):
                names.append(arg)
            break
    return [value.replace("\\", "/").rsplit("/", 1)[-1] for value in names]


def ascii_lower(value):
    return value.translate(
        str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
    )
