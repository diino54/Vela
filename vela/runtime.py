"""Opt-in launcher for the private, textured MangoHud build (64-bit Linux)."""

import argparse
import hashlib
import json
import os
import platform
import tempfile
from pathlib import Path


def library_directory():
    return Path(__file__).resolve().parent / "native" / platform.machine()


def available():
    return all((library_directory() / name).is_file() for name in LIBRARIES)


LIBRARIES = ("libMangoHud.so", "libMangoHud_opengl.so", "libMangoHud_shim.so")


def library_problems(directory=None):
    """Compare published libraries with BUILD.json; an empty list means they match.

    Hashing reads every library, so this belongs to installation and tests,
    not to each game or preview launch.
    """
    directory = library_directory() if directory is None else Path(directory)
    try:
        expected = json.loads((directory / "BUILD.json").read_text())["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return ["BUILD.json is missing or unreadable"]
    problems = []
    for name in LIBRARIES:
        try:
            actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        except OSError:
            problems.append(f"{name} is missing")
            continue
        if expected.get(name) != actual:
            problems.append(f"{name} does not match BUILD.json")
    return problems


def manifest_directory():
    """Stable per-installation layer directory, visible inside Steam containers.

    The launcher execs the game, so nothing remains to delete a temporary
    directory afterwards. The manifest only names this installation's library,
    so one deterministic copy per library directory is shared by every launch.
    """
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    key = hashlib.sha256(str(library_directory()).encode()).hexdigest()[:16]
    return cache / "vela" / "vulkan-layers" / key


def write_manifest(path, content):
    """Publish atomically: concurrent launches must never read a partial file."""
    try:
        if path.read_text() == content:
            return
    except OSError:
        pass
    fd, temporary = tempfile.mkstemp(prefix=".vela-layer-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def environment(directory, base=None):
    """Create a process-private explicit Vulkan manifest; keep other layers."""
    if not available():
        raise RuntimeError("Vela MangoHud is not built. Run scripts/build_mangohud.py first.")
    libraries = library_directory()
    name = f"VK_LAYER_VELA_MANGOHUD_overlay_{platform.machine()}"
    manifest = {
        "file_format_version": "1.0.0",
        "layer": {
            "name": name,
            "type": "GLOBAL",
            "api_version": "1.3.0",
            "library_path": str(libraries / "libMangoHud.so"),
            "implementation_version": "1",
            "description": "Vela textured MangoHud",
            "functions": {
                "vkGetInstanceProcAddr": "overlay_GetInstanceProcAddr",
                "vkGetDeviceProcAddr": "overlay_GetDeviceProcAddr",
            },
        },
    }
    write_manifest(Path(directory) / "Vela-MangoHud.json", json.dumps(manifest))
    env = dict(os.environ if base is None else base)
    # Disable only the stock implicit MangoHud layer. Ours is explicitly enabled.
    env.update(
        MANGOHUD="1",
        DISABLE_MANGOHUD="1",
        MANGOHUD_OPENGL_LIBS=str(libraries / "libMangoHud_opengl.so"),
    )
    env["VK_ADD_LAYER_PATH"] = str(directory) + (
        os.pathsep + env["VK_ADD_LAYER_PATH"] if env.get("VK_ADD_LAYER_PATH") else ""
    )
    layers = [
        v
        for v in env.get("VK_INSTANCE_LAYERS", "").split(":")
        if v and "MANGOHUD_overlay_" not in v
    ]
    env["VK_INSTANCE_LAYERS"] = ":".join(layers + [name])
    preload = env.get("LD_PRELOAD", "").replace(":", " ").split()
    preload = [v for v in preload if "libMangoHud" not in Path(v).name]
    # Append like the stock mangohud script. Loaded before Steam's
    # gameoverlayrenderer.so, the shim spins forever in every preloaded process,
    # starting with steam-launch-wrapper, so Steam games never start.
    env["LD_PRELOAD"] = " ".join(preload + [str(libraries / "libMangoHud_shim.so")])
    return env


def main():
    parser = argparse.ArgumentParser(
        description="Launch a 64-bit application with Vela textured MangoHud."
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("Provide an application command after --.")
    try:
        directory = manifest_directory()
        directory.mkdir(parents=True, exist_ok=True)
        env = environment(directory)
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
    # Replace this process like the stock mangohud script does. Steam launches
    # through steam-runtime-launch-client/supervisor, which pass descriptors
    # (--forward-fd/--edit-env-fd) that steam-launch-wrapper needs; a Python
    # child process would close them and the game never starts. exec also keeps
    # the PID Steam tracks and lets its Stop signal reach the game directly.
    try:
        os.execvpe(command[0], command, env)
    except OSError as error:
        parser.exit(127, f"{command[0]}: {error.strerror}\n")


if __name__ == "__main__":
    raise SystemExit(main())
