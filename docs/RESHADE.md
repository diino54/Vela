# ReShade integration

The experimental panel's **Set up ReShade…** button opens Configure/Install entry tiles, with a five-step installer under Install
for Windows games under Proton/Wine. Select an installed Steam game to browse
its executable, or browse manually. Select the actual rendering executable
(e.g. `Binaries/Win64/*Shipping.exe`), its API and add-ons, optionally
import a preset, review the plan and confirm installation with the game closed.

Supported hooks: DirectX 9 (`d3d9.dll`), DirectX 10/11/12 (`dxgi.dll`), Windows
OpenGL (`opengl32.dll`). PE headers detect x86/x64; ARM and native Linux targets
are rejected. A DirectX game translated through DXVK/VKD3D still needs its
DirectX hook. Windows Vulkan requires a different layer/prefix setup and is
not implemented. Native Linux Vulkan/vkBasalt is a separate feature.

## Sources and configuration

- [Official ReShade download](https://reshade.me/): resolve the latest **standard**
  setup URL at install time, download via HTTPS, extract its appended ZIP with
  Python, validate the selected DLL's PE architecture. Never execute the setup.
  It intentionally follows upstream releases, so there is no pinned hash.
- [Upstream setup implementation](https://github.com/crosire/reshade/blob/main/setup/MainWindow.xaml.cs)
  documents the embedded `ReShade32.dll` / `ReShade64.dll` archive and API hooks.
- **Add-ons**: the 46 packages of the
  [official ReShade list](https://github.com/crosire/reshade-shaders/blob/list/EffectPackages.ini),
  downloaded from their authors' GitHub repositories at installation time.
  Standard effects and SweetFX are selected initially.

### Add-on catalog

**Browse add-ons…** in the Effects step opens a searchable catalog. Search covers
names, authors, descriptions and effect names. Categories are Vela's own; the
upstream list has none. The choice applies at once and resets with the wizard.

`vela/reshade_packages.json` bundles the list with every package pinned to one
commit, its effects and installed size, so browsing needs no network and the same
choice always installs the same effects. Pinned is not audited: the shaders are
third-party work that Vela does not review or test. Refresh the snapshot with:

```sh
python3 -B scripts/update_reshade_packages.py
```

The script reads file listings only. A package new to the list needs a key,
categories and requirements in its `LOCAL` table. Review the diff, then commit it.

- Any add-on also selects Standard effects, which ships `ReShade.fxh`. Shades needs
  iMMERSE, Ann-ReShade needs CShade and BFBFX needs ZenteonFX; the catalog adds
  these and locks them while they are needed.
- Installed paths are always `<key>/Shaders` and `<key>/Textures`, wherever the
  repository keeps them. Files upstream marks as denied are left out. License and
  readme files are kept.
- ReShade identifies an effect by its filename. If two chosen packages ship the
  same one, only the first in catalog order is installed; the log names it.
- One failed download cancels the installation before anything is written.

The DLL, `ReShade.ini`, `VelaPreset.ini`, `vela-shaders/` and
`.vela-install.json` are local to the selected executable. The generated INI
points at each selected shader/texture directory recursively. The initial empty
preset enables no techniques. Importing a preset does not fetch arbitrary
custom dependencies. ReShade's own menu (Home) configures effects after launch.

The final page generates `WINEDLLOVERRIDES="<hook>=n,b"` with a single
`%command%`. The final page supplies a minimal command. Review contains no launch-options
editor or command preview. Users with existing wrappers such as `vela-mangohud`
should retain them when adding the displayed DLL override in Steam.
Vela never edits Steam's settings or Wine registry. It does not install compiler
DLLs into prefixes; if shaders fail to compile, the ready page points to
`d3dcompiler_47` installation with Protontricks in the game's own prefix.

## Files, failure and removal

`reshade.py` has no Qt dependency. It bounds downloads/extraction and rejects
archive traversal. Validate before network access, prepare downloads in memory,
revalidate, stage under a temporary folder on the destination filesystem, then
publish using exclusive hard links, or exclusive copies on drives without them
(exFAT). Existing DLL/config/shader installations,
including conflicting hook DLLs from other mods, cause an error. No file is
silently replaced. An interrupted publication rolls back files created by this
operation. A process crash/power loss during publication is not a journaled
recovery transaction; inspect any partial files before retrying.

The final ownership journal records SHA-256 hashes. Removal validates its paths
before deleting anything and removes only unchanged owned regular files.
Modified configuration/presets/shaders are retained and listed, with the reduced
journal retained for later inspection. Other game files remain untouched.
Automatic migration/update of existing installations is not implemented.

`reshade_dialog.py` owns the wizard, animation and QThreads. Worker signals use
explicit queued connections to Qt slots on the GUI thread. Completion prepares
the ready page before switching; the stack opacity effect is disabled after each
transition to avoid stale scroll/text viewport rendering. Closing the panel
leaves any active operation alive; reopening always starts at the Configure/Install entry screen. Continue
is disabled until that operation finishes, preventing overlapping installs.
A background completion does not pull the reopened wizard away from the entry screen. Vela's main
window refuses shutdown while either installer or library worker is active,
preventing QThread destruction mid-operation. No Steam game is installed merely
by opening the wizard. Steam library indexing reads only local manifests.

Validation: unit fixtures cover install/remove/failure paths; `check_reshade.py`
exercises the actual Qt wizard and worker threads offline. Live ReShade 6.8.0
32/64-bit runtime and all three upstream shader archives were downloaded and
parsed on 2026-11-01. Actual game injection still needs a user game test.

## Vela theme

Effects includes **Vela theme**, initially selected and summarized in Review.
It writes only colors to the newly created game-local ReShade.ini: `StyleIndex=4`
(Custom Advanced) with charcoal backgrounds, gray controls, white text (#ffffff),
brighter disabled text (#b8b8b8) and blue #246bce accents.

Everything else keeps ReShade's own defaults: global alpha 1, no rounding, font
sizes, HDR overlay brightness (203 nits) and overlay options. Change them in
Configure or in-game. Turning the theme off leaves
the ReShade palette untouched. Existing installations are not modified.

The keys are those read by upstream runtime_gui.cpp; `reshade_theme.py` owns the
palette and its RGBA mapping.

## Complete removal

When a Vela installation is detected, Remove ReShade offers an optional
**Delete everything, including modified presets and shaders** checkbox. The
review lists the files and resets confirmation when the removal mode changes.
The default still preserves modifications. Full removal deletes modified
journaled files, game-local ReShade.ini/VelaPreset.ini, the installed hook,
ReShade.log/ReShade.log.old, the entire dedicated vela-shaders tree
(including manually added files), and the ownership journal. Other root-level
presets or mods are outside this installation's ownership and are untouched.
Symlinks and invalid journals reject the operation before deletion. This
operates on detected Vela installations; arbitrary third-party installations
are still not adopted automatically.

## Former bundled runtime

Older Vela versions could install a modified ReShade 6.8 with blur, animations and
spacing. It is now the separate
[vela-reshade](https://github.com/diino54/vela-reshade) project and Vela no longer ships it.
Older versions also named their files `vela-reshade-shaders/` and
`.vela-reshade.json`; Vela still recognizes and removes both.
Existing installations keep working: the journal value `runtime=vela-rounded` is
still accepted, removal works as before, and Configure preserves the `[VELA]`
section without editing it. To switch such a game to the official runtime, remove
the installation and install again; opening the wizard never replaces a DLL.

Steam selection uses local appinfo common/type metadata (cache versions 27–29)
to show games/demos and exclude tools, applications and DLC. With unavailable
metadata, narrow fallback filters hide known Steam runtimes and helper apps.
The manual executable chooser remains available. steam_library.py owns this
read-only parsing and performs no network request.

Configure owns the removal action and exposes the game directory and ReShade.ini via the default desktop editor. Install automatically redirects to Configure when the selected executable folder already contains ReShade/hook files. A protected hook alone is described as a possible graphics hook, not proof of ReShade. External installations are detected but automatic removal still requires a valid Vela ownership journal. Back from removal review returns to Configure. Page indexes 0–4 remain the installation steps, 5 is the entry chooser and 6 is Configure; mode tracks the current branch.

Configure offers editable rows on one surface: UI theme (preserve current / Vela / ReShade Default), global alpha with slider, global/editor font size, rounding, HDR overlay brightness and the FPS counter. Save changes pulses only when dirty; changes need a game restart. Palette selection preserves numeric controls and preset paths. Rounding works like ReShade's own Frame rounding slider (0–12): it reads FrameRounding and, only when edited, writes all seven rounding keys.

`reshade_config.py` reads at most 2 MiB, rejects symlinks/nonregular files, preserves unknown keys, comments, BOM and newline style, and changes only edited keys. Saving compares the current bytes to the loaded snapshot, then publishes through a same-directory temporary file with original mode. Concurrent external edits require reopening Configure. The ownership journal is intentionally not updated: an edited INI remains modified and is preserved by ordinary removal. Explicit complete removal still deletes it. Tests use temporary files, never user game configurations.

Configure contains 15 searchable rows, including font/FPS scales, clock, frame time, preset name, screenshot notifications, auto-save preset and variable tabs. The FPS, clock, frame time and preset name counters are Off, Always or With ReShade menu (stored as 0, 1, 2). Search matches all entered words against the setting label/key and does not change dirty state. Numeric editors hide native spin arrows, retaining shared −/+ controls; wheel events still cannot change values. Saving keeps the current search query.
