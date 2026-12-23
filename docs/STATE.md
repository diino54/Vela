# Current implementation state

Recorded 2026-11-01, updated 2026-12-22. This file describes current behavior; use Git history for
implementation history and [the architecture map](ARCHITECTURE.md) for ownership.

## Appearance and preview

- Private MangoHud v15 extensions provide subtle noise, borders, shadows,
  inward padding and GPU backdrop blur on supported desktop GL/Vulkan paths.
- The classic HUD uses only the section layout: frame rate, frame time and
  graph on top, then GPU, CPU and system sections split by separators.
  MangoHud's table remains only for hand-written configurations with metrics
  Vela does not offer, so that none disappear. Verified only in owned test windows.
- Experimental Capsule HUD (toolbar HUD style button; options on the
  Capsule page): a top-centre pill with
  eased status dot, FPS and frame time. It springs open into a frame-time
  graph and hardware (GPU/CPU load and temperature, RAM, VRAM)
  rows only on a configurable shortcut (Left Shift+F8), or permanently with
  Always expanded. The dot briefly grows left into High framerate, Uneven
  pacing or Stutter badges, previewable with Show event message; messages and
  animations can be turned off. Vela
  effects, colours, fonts, text opacity and the Miscellaneous items apply;
  the frame time graph follows its metric option.
  Verified in owned test windows; the user confirmed it works in Resident Evil 4
  Remake and Elden Ring. These are examples; other games have not been tested yet.
- Without a MangoHud configuration Vela proposes its own default look, unsaved; the
  Customization header shows it over an existing one and back. GPU, CPU, VRAM, RAM,
  graph, System and Wine colors are editable. Checked in the owned preview scenes and
  with the system MangoHud, not in games.
- Shadow/padding changes preserve HUD anchors. SDR blur supports 8-bit and
  packed 10-bit surfaces; the user confirmed blur works in
  S.T.A.L.K.E.R. 2 (SDR), Resident Evil 4 Remake (HDR) and Elden Ring.
  These are examples; other games have not been tested yet.
- Surface-specific HDR color state fixes the user-confirmed Alt-Tab HUD issue.
  Vulkan backdrop blur also covers HDR10 (PQ) and scRGB surfaces, verified on
  exact values of owned headless scenes. The user confirmed HDR blur in Resident
  Evil 4 Remake through Proton on Wayland; other games are unchecked. Those game
  confirmations predate the faster separable blur of patch v15, which has only
  been tested in owned scenes.
  HDR that Wine's Wayland driver presents as pass-through is recognised, for
  blur and HUD colours alike.
- The owned preview offers an animated cube scene and generated day/night
  aerial images. Still images disable/dim Pause animation.
- Side panels can be unlocked and swapped between their three places; order and
  locks persist. The center preview does not move.
- Customization covers MangoHud 0.8.2's options for metrics, layout, shortcuts, VSync,
  textures and logging. Left out on purpose: `custom_text`, `custom_text_center` and
  `exec` (they need `legacy_layout=0`, where the file's line order is the layout),
  `preset`, `full` and `fps_only` (they override the single options), `height`,
  `pci_dev`, `control`, `ftrace`, `fex_stats`, `output_file`, `fsr_steam_sharpness`
  and the obsolete `benchmark_percentiles`. Such lines in a file are kept.
- Options for the game itself (VSync, textures, logs, uploads, blacklist, shortcuts)
  are not applied to the private preview.
- Customization is split into eight icon pages: Metrics, Hardware, Layout, Text,
  Colors, Background, Capsule and Game. The open page persists. Appearance edits affect only
  the private preview until explicit save; live frame limiting is separate.
- Preview captions reflect the loaded profile. Process switches protect
  unsaved appearance edits with Save/Discard/Cancel, as do loading another global file
  and closing the window. Edits stay with their file when its game exits, and move to the
  copy that the first limit creates for a game.
- A look that another program saves into the loaded file is shown at once, or asked about
  on Save while there are unsaved edits. A list in `fps_limit` survives saving.
- A game with `MANGOHUD_CONFIGFILE` is edited and saved in that file.
- Animations follow the desktop's reduced-motion setting where Qt reports it (checked with
  PySide6 6.12 on KDE Plasma; older Qt versions always animate).

## Fonts and settings

- Full Google Fonts browsing uses cached metadata, bounded lazy previews,
  downloadable weights/italics and preserved licenses. Font tiles reveal with
  staggered fade/motion; numeric fields and weights ignore wheel changes.
- Both font fields open a local chooser. Identical main/additional files
  normalize to Same as main font. There is no additional-font context menu.
- The gear opens a compact configuration modal.
- The chosen preview scene lights the whole window; panels, dock and modals are
  glass in that light.

## ReShade

- Configure/Install entry tiles lead to a game chooser or five-step installer.
  Existing installations redirect to Configure. Closing resets to entry;
  active jobs finish in the background and prevent overlapping operations.
- Steam appinfo filtering excludes tools/runtimes while preserving games/demos
  and manual EXE browsing. Failed scans report an error and can be retried.
- Installation supports x86/x64 DirectX 9/10/11/12 and Windows OpenGL under
  Proton/Wine. Downloads are bounded; existing files are never overwritten.
- The add-on catalog offers the 46 official ReShade packages, pinned to commits,
  with search by effect, categories and automatic requirements. Installing eight
  of them was checked with real downloads and a synthetic game; compiling the
  shaders in a real game was not.
- Configure has a blue game/action card, 15 searchable settings and an explicit
  dirty-state Save changes action. Writes preserve unrelated INI keys/comments,
  BOM/newlines and presets; stale snapshots and special/symlink files are rejected.
- Removal validates ownership. Ordinary removal preserves modifications;
  complete removal lists all owned/known ReShade files before confirmation.
- Shared finite validation pulses replace continuous red animation. Queued
  style synchronization fixes the reproduced xcb step-switch hang.
- Vela installs the latest official ReShade from reshade.me. The optional Vela
  theme sets colors only; every other option keeps ReShade's defaults. Checked
  2026-12-22 with ReShade 6.9.1 x64 in an owned OpenGL test window under Wine.
- The former bundled Vela ReShade runtime (blur, animations, spacing) is a separate
  project, [vela-reshade](https://github.com/diino54/vela-reshade). Games that already use it keep working and stay removable;
  Configure preserves their [VELA] settings but no longer edits them.

## HDR diagnostics

- Read-only session/desktop/driver information and KScreen display HDR/WCG,
  mode, refresh, scale and SDR brightness. The helper selects the real session
  even when Vela itself uses xcb inside Wayland.
- GNOME reads Mutter's DisplayConfig GetCurrentState through `busctl`: color
  mode (Default SDR / BT.2100 HDR), current mode, refresh rate and scale.
  Undocumented color modes stay Unknown; Mutter exposes no SDR brightness.
  Verified live on GNOME 51 in SDR; the BT.2100 path is covered by fixtures only.
- Refresh/copy, timeout, Unknown fallback and separate Qt geometry reporting.
  No monitor changes, game swapchain inspection or calibration tools.

## Refactor and validation

- First-party text, comments and documentation are English. Proper names and
  third-party licenses retain their original spelling.
- Python formatting/imports are standardized with Ruff; configuration is in
  pyproject.toml and optional tooling in requirements-dev.txt. CI runs lint,
  formatting, unit and isolated Qt smoke checks.
- ReShade widgets, navigation and workers are separate modules. Shared metric
  cards no longer live under the HDR-specific module name.
- Unit and offscreen/live-xcb GUI checks cover the Python changes. Native
  binaries were not rebuilt or changed by this refactor.
- Earlier native verification used owned Windows OpenGL x86/x64 and
  DirectX 11/DXVK test applications. Real Stalker 2 HDR/font-scale behavior
  still requires a game test; desktop Qt checks cannot establish it.

## Boundaries

- Native Linux/Windows Vulkan ReShade setup is not implemented.
- CSS game-HUD themes and Frosted Grid are not implemented. Vela's own
  glass is a separate renderer from game backdrop blur.
- GL/Vulkan blur still depends on supported surface/present arrangements.
- Google metadata endpoints may change; bundled metadata/cache is the fallback.
- The 2026-11-01 refactor involved no commit, push, game-file replacement or
  native rebuild. The Capsule HUD work since then rebuilt the native libraries
  (patch v15).
