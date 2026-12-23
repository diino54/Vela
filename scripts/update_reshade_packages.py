#!/usr/bin/env python3
"""Refresh vela/reshade_packages.json from the official ReShade package list.

Reads the list used by ReShade's own setup, pins every repository to its current
commit and records the effects and size found there. Only file listings are
fetched, never the archives. GitHub allows 60 anonymous requests per hour, so
listings are cached per commit; rerun later if the limit is reached. Review the resulting diff before committing it.
"""

import argparse
import configparser
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vela.reshade_packages import CATALOG, content_roots

LIST = "https://raw.githubusercontent.com/crosire/reshade-shaders/list/EffectPackages.ini"
CACHE = Path.home() / ".cache/vela-reshade-packages"
ARCHIVE = re.compile(
    r"https://github\.com/([\w.-]+/[\w.-]+)/archive/(?:refs/heads/)?([\w./-]+)\.zip"
)
# Repository -> (stable key, categories, required keys). The upstream list has no
# categories, and states dependencies only in prose. Keys name installed folders.
LOCAL = {
    "crosire/reshade-shaders@slim": ("standard", ["All-round"], []),
    "CeeJayDK/SweetFX": ("sweetfx", ["All-round", "Color", "Image quality"], []),
    "crosire/reshade-shaders@legacy": ("legacy", ["All-round", "Image quality"], []),
    "FransBouma/OtisFX": ("otisfx", ["Photography"], []),
    "BlueSkyDefender/Depth3D": ("depth3d", ["3D & VR"], []),
    "luluco250/FXShaders": ("fxshaders", ["All-round", "Lighting", "Color"], []),
    "Daodan317081/reshade-shaders": ("daodan", ["Stylized", "Color"], []),
    "brussell1/Shaders": ("brussell", ["Lighting"], []),
    "Fubaxiusz/fubax-shaders": ("fubax", ["Photography", "Image quality"], []),
    "martymcmodding/qUINT": ("quint", ["All-round", "Lighting"], []),
    "AlucardDH/dh-reshade-shaders": ("alucarddh", ["Lighting", "Stylized"], []),
    "Radegast-FFXIV/Warp-FX": ("warpfx", ["Stylized"], []),
    "prod80/prod80-ReShade-Repository": ("prod80", ["Color"], []),
    "originalnicodr/CorgiFX": ("corgifx", ["Photography"], []),
    "LordOfLunacy/Insane-Shaders": ("insane", ["Image quality", "Stylized"], []),
    "LordKobra/CobraFX": ("cobrafx", ["Photography"], []),
    "BlueSkyDefender/AstrayFX": ("astrayfx", ["Lighting", "Image quality"], []),
    "akgunter/crt-royale-reshade": ("crtroyale", ["Retro"], []),
    "Matsilagi/RSRetroArch": ("rsretroarch", ["Retro"], []),
    "retroluxfilm/reshade-vrtoolkit": ("vrtoolkit", ["3D & VR"], []),
    "AlexTuduran/FGFX": ("fgfx", ["Lighting"], []),
    "papadanku/CShade": ("cshade", ["Image quality"], []),
    "EndlesslyFlowering/ReShade_HDR_shaders": ("lilium", ["HDR"], []),
    "martymcmodding/iMMERSE": ("immerse", ["Lighting", "Image quality"], []),
    "vortigern11/vort_Shaders": ("vort", ["All-round"], []),
    "liuxd17thu/BX-Shade": ("bxshade", ["Color"], []),
    "IAmTreyM/SHADERDECK": ("shaderdeck", ["Color"], []),
    "martymcmodding/METEOR": ("meteor", ["Photography", "Image quality"], []),
    "AnastasiaGals/Ann-ReShade": ("annreshade", ["Stylized"], ["cshade"]),
    "Filoppi/PumboAutoHDR": ("autohdr", ["HDR"], []),
    "Zenteon/ZenteonFX": ("zenteonfx", ["Lighting"], []),
    "Mortalitas/GShade-Shaders": ("gshade", ["All-round", "Stylized"], []),
    "PthoEastCoast/Ptho-FX": ("pthofx", ["Image quality"], []),
    "GimleLarpes/potatoFX": ("potatofx", ["HDR", "Color"], []),
    "nullfrctl/reshade-shaders": ("anagrama", ["Photography"], []),
    "MaxG2D/ReshadeSimpleHDRShaders": ("simplehdr", ["HDR"], []),
    "BarbatosBachiko/Reshade-Shaders": ("barbatos", ["Lighting", "Image quality"], []),
    "smolbbsoop/smolbbsoopshaders": ("smolbbsoop", ["HDR"], []),
    "yplebedev/BFBFX": ("bfbfx", ["Lighting"], ["zenteonfx"]),
    "outmode/rendepth-reshade": ("rendepth", ["3D & VR"], []),
    "P0NYSLAYSTATION/Scaling-Shaders": ("retroshaders", ["Retro"], []),
    "umar-afzaal/LumeniteFX": ("lumenitefx", ["Lighting"], []),
    "JakobPCoder/Reshade-Shades": ("shades", ["Image quality"], ["immerse"]),
    "vertver/verfx": ("verfx", ["Retro"], []),
    "dwojtasik/UniqFX": ("uniqfx", ["Stylized"], []),
    "Zenteon/Azen": ("azen", ["Stylized"], []),
}


def get(url):
    with urlopen(Request(url, headers={"User-Agent": "Vela-ReShade/1.0"}), timeout=40) as response:
        return response.read()


def listing(repository, sha):
    """A commit never changes, so its cached file listing stays valid."""
    cached = CACHE / f"{sha}.json"
    if not cached.is_file():
        data = get(f"https://api.github.com/repos/{repository}/git/trees/{sha}?recursive=1")
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    return json.loads(cached.read_bytes())


def commit(repository, branch):
    """The list keeps old branch names; GitHub redirects those to the default."""
    remote = subprocess.run(
        ["git", "ls-remote", f"https://github.com/{repository}", "HEAD", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout
    refs = {name: sha for sha, name in (line.split() for line in remote.splitlines())}
    return refs.get(f"refs/heads/{branch}") or refs["HEAD"]


def entry(section):
    repository, branch = ARCHIVE.fullmatch(section["DownloadUrl"]).groups()
    name = f"{repository}@{branch}"
    if name not in LOCAL:
        name = repository
    if name not in LOCAL:
        raise SystemExit(f"New package {repository}: add its key and categories to LOCAL.")
    key, categories, requires = LOCAL[name]
    sha = commit(repository, branch)
    tree = listing(repository, sha)
    if tree["truncated"]:
        raise SystemExit(f"{repository}: the file listing is truncated.")
    sizes = {item["path"]: item["size"] for item in tree["tree"] if item["type"] == "blob"}
    shaders, textures = content_roots(sizes)
    deny = [item for item in section.get("DenyEffectFiles", "").split(",") if item]
    installed = [
        path
        for path in sizes
        if any(root is not None and path.startswith(root) for root in (shaders, textures))
        and path.rsplit("/", 1)[-1] not in deny
    ]
    effects = {path.rsplit("/", 1)[-1][:-3] for path in installed if path.endswith(".fx")}
    if not effects:
        raise SystemExit(f"{repository}: no effects found.")
    title, _, author = section["PackageName"].partition(" by ")
    return {
        "key": key,
        "name": title,
        "author": author or repository.split("/")[0],
        "description": section["PackageDescription"],
        "repository": repository,
        "commit": sha,
        "categories": categories,
        "requires": requires,
        "deny": deny,
        "effects": sorted(effects, key=str.casefold),
        "size": sum(sizes[path] for path in installed),
    }


parser = argparse.ArgumentParser(description=__doc__)
parser.parse_args()
source = configparser.ConfigParser(interpolation=None)
source.optionxform = str
source.read_string(get(LIST).decode("utf-8-sig"))
with ThreadPoolExecutor(6) as pool:
    packages = list(pool.map(entry, (source[name] for name in source.sections())))
CATALOG.write_text(json.dumps(packages, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"{len(packages)} packages, {sum(len(item['effects']) for item in packages)} effects")
