# Experimental MangoHud backgrounds

Vela adds subtle noise, a configurable HUD border, a soft drop shadow and
experimental GPU backdrop blur.
The preview automatically uses the private build when it is present. All effects default to off. Frosted Grid has been removed; old configurations are
accepted without rendering that effect, and Vela removes its key when saving.
Optional backdrop blur samples the game image before the HUD is drawn. Text
remains sharp.

The extension is a patch against MangoHud v0.8.2, commit
`a37b007e8018738270c9282c3a53b0ed7e786bcf`. The system package is not replaced.
The build also includes an explicit `<sstream>` include needed with GCC 16.

## Build

On Fedora 44, use an isolated Podman container:

```sh
python3 scripts/build_mangohud.py --container
```

Alternatively, install the dependencies listed in the build script in your
build environment and run it without `--container`. The output goes into
`vela/native/x86_64/`, with third-party notices and `BUILD.json` (upstream
revision, patch version and SHA-256 of each library). The installer refuses
libraries that do not match it, and `tests/test_native_metadata.py` checks the
committed set. Commit libraries and BUILD.json together. Restart Vela after building.
Controls are disabled if the runtime is missing.

## Try it

Run from the repository:

```sh
python3 -m vela.ui
```

The appearance controls update only the private preview until Save configuration
is pressed. Save the desired global or game configuration before testing a game.

An application already using stock MangoHud cannot acquire the new renderer
while running. Start it through the opt-in launcher instead:

```sh
python3 -m vela.runtime -- /absolute/path/to/game
```

After `python3 scripts/install.py`, the user install also contains a
`vela-mangohud` launcher. Steam launch options for a directly accessible game:

```text
/home/YOUR_USER/.local/bin/vela-mangohud %command%
```

Do not prepend another `mangohud` command. The launcher disables the stock
implicit Vulkan MangoHud layer for that process, adds a private explicit layer,
and preloads the private OpenGL shim. Other named Vulkan layers are retained.
It does not install a global Vulkan manifest: the layer is enabled only through
the launched process environment. Its deterministic manifest is kept per
installation under `$XDG_CACHE_HOME/vela/vulkan-layers/`.

The launcher must exec the command, as the stock `mangohud` script does. Steam
starts launch options through `steam-runtime-launch-client --forward-fd` and
`steam-runtime-supervisor --edit-env-fd`; a child process with closed inherited
descriptors left `steam-launch-wrapper` waiting and the game never started.
The private GL shim is appended to `LD_PRELOAD`, again like the stock script:
preloaded before Steam's `gameoverlayrenderer.so`, a MangoHud shim spins forever
in every process (reproduced with `steam-launch-wrapper -- /bin/true`).
`tests/test_runtime.py` guards descriptor inheritance, PID replacement and
preload order.

## Scope and limitations

This initial build targets 64-bit Linux on Fedora 44. OpenGL and Vulkan use the
same alpha-texture drawing code. Blur was confirmed by the user in three Proton
games: S.T.A.L.K.E.R. 2 (SDR), Resident Evil 4 Remake (HDR) and Elden Ring.
These are examples; other games have not been tested yet. 32-bit games, Flatpak
Steam and lsfg-vk inside a commercial game need separate validation.
A containerized game may not see the host runtime paths. The LSFG fix lists LSFG
after `unordered_layer_location`, so the separately named private layer is
ordered before it too. Checked with lsfg-vk generating frames (2x) for an owned
Direct3D 9 program under Proton's Wine and DXVK, inside and outside Steam's
container (SteamLinuxRuntime_4): with the fix a limit of 40 left the program its
40 FPS, without it only 20.

The noise setting is `vela_background_noise=0..1`. Stock MangoHud does not
implement the Vela extension keys. Defaults are omitted when there is nothing
to override; changing an existing effect to zero writes an explicit override.
With background opacity zero, noise is hidden. Border and shadow opacity are
independent of background opacity.

The noise uses separate light and dark deterministic alpha tiles baked into the
existing font atlas once. Each tile has a maximum alpha of 31/255, with a
distribution concentrated near zero. The 0–100% control changes the opacity of
this low-contrast texture, rather than introducing full-contrast white speckles.
The tiles are drawn behind the text. Set noise to zero to disable it. To return
to the stock renderer, start the game without `vela-mangohud`.

## HUD border

Border settings (width on the Background page, color and opacity on Colors):

- Color: RGB border color (default #414141).
- Border width: 0–8 px, in 0.1 px steps; zero disables the border.
- Border opacity: 0–100%, independent of the background opacity.

The border follows Background's corner radius and stays inside the HUD bounds.
Thick borders reserve enough content padding to keep the text clear. A fully
transparent background can still have a visible border. The border defaults to
off, so existing configurations keep their previous appearance.

Keys: `vela_border_color=RRGGBB`, `vela_border_width=0..8`,
`vela_border_alpha=0..1`. Like the background textures, these settings require
the updated Vela MangoHud renderer and a restart of an already-running game.

## HUD shadow

Shadow settings (color on the Colors page, the rest on Background):

- Color: RGB, default black.
- Shadow opacity: 0–100%; zero disables it.
- Softness: 0–40 px; zero gives a hard edge, default 16 px.
- Horizontal/vertical offset: -40–40 px. Vela starts a new shadow at 2 / 2 px
  (right and down) and saves that explicitly. The renderer reads a missing offset
  as 0 / 4 px, so shadows saved earlier without one stay where they were.

Try opacity 40–60% and softness 16–24 px.
The shadow follows the panel's corner radius and is drawn behind it with a
viewport-wide clip. The panel interior is knocked out of the shadow texture,
so a transparent HUD does not acquire an opaque fill. Shadow appearance does not change HUD position or margins. At the physical
screen edge the shadow can be clipped; use explicit HUD offsets if more space
is desired.

A rounded shadow is baked into the alpha-only font atlas and drawn as nine
image patches. Softness, offsets and corner radius rebuild the baked texture
when configuration changes. Changing color or opacity only changes the tint.
Corner slices are copied 1:1 and shrink together for panels shorter than a
full corner, such as the capsule, so the knocked-out interior stays aligned.
There is no game-frame readback or per-frame blur pass. Shadow image drawing
still has a cost; no performance guarantee is implied.

Keys: `vela_shadow_color=RRGGBB`, `vela_shadow_alpha=0..1`,
`vela_shadow_blur=0..40`, `vela_shadow_offset_x=-40..40`,
`vela_shadow_offset_y=-40..40`.

## Section layout

`src/vela_sections.h` draws the standard HUD instead of the MangoHud table.
The former `vela_sections` switch is accepted but ignored; Vela drops it on save.
`vela_sections_fit` accepts only configurations whose every enabled element it
can draw and otherwise falls back to the table. It computes its size from the
content and calls `position_layer` again, so the anchor uses this frame's size.
`create_fonts` adds digits at 1.6 times the font size as the last atlas font. `vela_capsule=1` takes precedence.

## Capsule HUD

`vela_capsule=1` replaces the MangoHud table with a pill at the top centre;
`vela_capsule_pinned=1` keeps it expanded and `vela_capsule_toggle` (default
`Shift_L+F8`) opens or closes it. `vela_capsule_animations=0` snaps springs
and fades to their targets; `vela_capsule_events=0` disables the badges (both
default to 1). Vela's preview writes an increasing `vela_capsule_demo` to
play each badge in turn (only a change after the first frame triggers it, so a
stored value never replays; real events wait meanwhile). `src/vela_capsule_shape.h` derives the
half height from font size and padding and caps `round_corners` at it, so the
baked shadow matches the shape; it
keys the font/shadow rebuild hash together with padding and border width.
`src/vela_capsule.h` reads the swapchain frame-time ring, detects stutters
for the status dot and its event badges, expands only on the hotkey or when pinned, animates size
with a spring on a monotonic clock and draws through the existing shadow, blur,
noise and border helpers. Fixed status colours pass through the surface
transfer function like other HUD colours. The expanded panel honours
`frame_timing`, and shows `engine_version`, `vulkan_driver`, `wine`,
`gamemode` and `vkbasalt` as rows in `font_secondary`. Colours already carry
`alpha`, so the capsule converts them without the ImGui style alpha, as the
standard HUD's TextColored does. Benchmark summaries still render.

## HUD padding

Background → Padding sets equal inner spacing on all sides, 0–64 px.
The default is 5 px. Normal HUD panels expand by twice the padding change,
preserving the content width and font size instead of squeezing the metrics.
Their selected screen anchor stays fixed. A full-width horizontal HUD keeps its
viewport width. Thick borders retain a safe minimum inset; ImGui also enforces
its minimum window size for very small HUD layouts.

Key: `vela_padding=0..64`. The setting is saved with the selected appearance
configuration and requires the updated Vela MangoHud renderer. Restart Vela and
applications using the earlier renderer after updating.

## Experimental real backdrop blur

Background → Background blur controls the sampling radius, 0–32 px.
Zero disables the effect and its scene capture. Try 8–16 px with Background
opacity at 30–60%; an opaque background hides the blurred image underneath.
Save configuration before starting a game through vela-mangohud.

This is a real current-frame GPU copy, not a frosted texture. Only the panel
region plus a sampling margin is copied. Every 4×4 pixels are averaged into one,
the small image is blurred by a separable Gaussian (horizontal, then vertical)
and enlarged with a cubic B-spline. The deviation is radius/√8 px, including
what averaging and enlarging already add; below about 6 px the radius changes
little. The reduced grid is fixed to the screen, so a moving or resizing panel
does not shimmer. Rounded masking, tint,
noise, text and border are composited separately. There is no CPU readback or
screenshot file in the runtime rendering path. Default settings leave blur off.

Desktop OpenGL 3+ resolves the region (including multisample sources), then
runs the passes in the HUD's own program into private 10-bit framebuffer textures. Texture, framebuffer, unpack,
sRGB and renderer state are restored. OpenGL ES, older GL and gl_dont_flip=1
leave blur disabled. The implementation is currently intended for 8-bit SDR.

Vulkan negotiates TRANSFER_SRC usage when the surface and image format permit
it, then captures before the overlay render pass. Each in-flight overlay draw
has its own three images (half-size capture and two reduced ones), protected by
its existing fence. The blur pipeline (`src/vela_blur.vert`, `src/vela_blur.frag`,
`src/vela_blur_vk.h`) is created on first use, so a HUD without blur pays nothing. Transfer waits,
image layouts and read/write dependencies are explicit. Capture images are
reused across frames and recreated only when their region size changes.

Vulkan blur accepts filterable/copyable 8-bit RGBA/BGRA and packed 10-bit RGB
SDR, packed 10-bit HDR10 (ST2084) and half-float extended linear sRGB (scRGB)
swapchains with standard presentation modes and the same graphics/present queue
family. PQ codes are perceptual and blur like SDR. scRGB is linear and unbounded,
so the reduction pass encodes it in gamma 2.2, preserves out-of-gamut signs and
drops NaN, and the HUD pass decodes the result; only the first 2x2 average is
linear. sRGB-format swapchains, which shaders also read as light, do the same. Under Wine,
`VK_COLOR_SPACE_PASS_THROUGH_EXT` is resolved to HDR10 (10-bit) or scRGB (half
float): its Wayland driver substitutes that space for exactly these two. Other formats and
separate queue families fall back to the ordinary HUD and emit a diagnostic.
This is a prototype; compatibility
and cost in games have not been broadly benchmarked. Measured cost in owned test
scenes is in `native/TESTING.md`.

tests/check_hud_blur.py verifies a static checkerboard loses detail only under
the panel, uniform colors stay stable, HUD glyph cores remain sharp, and off
restores the original frame. tests/blur_checker_gl.py includes an MSAA fixture;
tests/blur_checker_vulkan.cpp is the matching shader-free Vulkan fixture.
The latter can be compiled in the build container with Vulkan/XCB development
headers. Optional Khronos synchronization validation is supported by the test.

tests/check_hud_blur_hdr.py compiles tests/blur_checker_hdr.cpp and checks HDR10,
scRGB and 10-bit SDR, and that 1 px lines keep their brightness wherever they
fall on the reduced grid, without a visible pattern. It renders to a headless surface and reads the swapchain
back, because screenshots cannot represent HDR values.

## HDR color stability

V10 resolves HUD colors from the presented swapchain's format/color space and
the current configuration snapshot. Surface transfer functions are applied to
a private copy; they no longer mutate the shared instance configuration. The
palette is refreshed on context changes, configuration replacement and explicit
style invalidation. This addresses stale color state across HDR/SDR surfaces
and settings reloads.

After applying the native patch, run the cache regression with:

```sh
c++ -std=c++17 -I /path/to/MangoHud native/color_state_test.cpp -o /tmp/vela-color-state-test
/tmp/vela-color-state-test
```
