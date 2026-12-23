# Validation — 2026-10-29

- Five unittest cases passed: effect roundtrip/off state, idempotence, stock
  defaults, invalid input, inode/limiter preservation, launcher environment.
- Qt offscreen smoke passed: window construction, enabled effect controls,
  12% -> 0.12 conversion, preview updates and shutdown.
- Both shared renderers compiled in Fedora 44 with GCC 16.2.1.
- Checked the patch in reverse against the modified pinned source tree.
- Real XWayland/OpenGL preview used the private libMangoHud_opengl.so, verified
  in /proc/PID/maps. Captured plain, noise 12%, combined frost/noise and off.
  Scene startup and shutdown passed, with no output in scene.log.
- Vulkan vkcube rendered 240 frames and exited 0. Verified the private
  libMangoHud.so was mapped and the stock Vulkan MangoHud library was absent.
  Captured the rendered textured HUD. Existing LSFG and DZN driver diagnostics
  appeared in the loader log; this test does not validate LSFG interoperability.
- The user installation was updated through scripts/install.py.

No game, 32-bit process, HDR or Steam container test was performed. The GPU cost
has not been benchmarked. Screenshots are in the chat's visualizations output.

## Subtle grain revision

- Replaced full-range white grain with separate low-contrast light/dark masks
  (maximum alpha 31/255, distribution concentrated around zero).
- Noise opacity accepts fractional percentages; Qt smoke checked 0.5% -> 0.005.
- Rebuilt both renderers. OpenGL preview verified at 0%, 12% and 100%, with off
  state restored; the private library mapping was checked.
- Vulkan vkcube passed another 240-frame run with opacity 100% and exited 0.
- Existing configuration keys and numeric values remain compatible.
- Installer copies atomically to avoid truncating a library mapped by a running
  preview. Running applications keep the old renderer until restarted.

## Diffuse frost revision

Removed periodic grid components from the frost atlas texture; only the smooth
radial luminance envelope remains. Both renderers rebuilt successfully. Real
OpenGL preview checked with frost enabled and noise at zero, followed by off;
no grid lines remain in the captured HUD. No actual game-image blur is applied.

## Custom border revision

Seven unittest cases passed, including border roundtrip, disabling, defaults and
invalid values. Qt smoke checked width, percent conversion, color and preview
configuration. Real OpenGL screenshots checked a 1 px / 60% blue border, an 8 px
orange border with extra text padding, a border over a fully transparent
background, and off. The native OpenGL library mapping was verified. Vulkan
vkcube rendered the blue border for 240 frames and exited 0. Both renderers and
the local installation were updated. The default border is off.

## Shadow and retired Frosted Grid

Eight unittest cases passed, including shadow roundtrip, signed offsets,
validation, default omission and removal of retired frost keys. Qt smoke
verified shadow controls, opacity conversion and absence of Frosted Grid.
Both native renderers rebuilt. Real OpenGL preview checked black soft shadow,
colored soft shadow, signed offset, zero-softness hard shadow, transparent
background, and off. Changes in shape rebuilt the atlas live without restarting
the preview; private library mapping and cleanup were checked. Vulkan vkcube
rendered a colored shadow for 240 frames and exited 0. Shadow is drawn behind
the panel, outside its clip, with an interior knockout and automatic margins.
The retired frost setting remains accepted as an ignored legacy parser key;
it has no renderer and Vela removes active entries from configurations on save.
No game-frame blur was added. The local installation was updated.

## Stable HUD anchor regression

Removed the shadow-dependent margin from position_layer. Appearance changes now
keep stock MangoHud positioning; shadows may be clipped at physical screen
edges instead of moving the panel. Explicit position and offsets are preserved.

Before the fix, the pixel regression reproduced a jump from (10,10) to (22,22)
when enabling the shadow. After the fix, all 24 OpenGL snapshots passed exactly:
left anchor (10,10), right anchor (790,10), through changes to shadow, softness,
offsets, opacity, noise, border, font, text, background, metrics and corners.
Vulkan passed the left-anchor baseline and shadow, softness, offset, opacity,
noise, border and font cases at (10,10). The remaining Vulkan captures were
interrupted by an active-window focus change, not a renderer error; the invalid
capture was deleted. Nine unit tests passed, including explicit positioning
preservation. The corrected native libraries and user installation were updated.

Manual pixel regression: tests/check_hud_anchor.py. It opens its own graphical
window, which must remain active during screenshot capture.

## HUD padding — 2026-10-30

Ten unit tests passed, including padding roundtrip, zero, default omission and
invalid values. Qt smoke checked the 0/20 px control and preview binding.
Both native renderers rebuilt from the pinned upstream revision and the updated
patch. The patch was reverse-checked against the modified source tree.

The pixel regression tests/check_hud_padding.py passed 20 captures per backend
(OpenGL and Vulkan): padding 0, 5, 20, 40 and 64 px at all four screen corners.
Every pixel of added padding increased content inset by one pixel and normal
panel size by two pixels; text dimensions stayed 92x32 throughout. Anchors were
exactly (10,10), (790,10), (10,440) and (790,440) in an 800x450 test window.
The helper captures only the test process's XComposite pixmap, using _NET_WM_PID
or XRes ownership, so tests do not depend on focus or capture other apps.
The local user installation was updated. Games and Vela need restarting.

## Capsule HUD — 2026-12-17

Patch v11 applied cleanly to a fresh v0.8.2 checkout and matched the
modified source tree. `tests/check_hud_capsule.py` passed on OpenGL (Vela
scene) and Vulkan (vkcube): a 40 px centred pill 10 px from the top with
border and shadow on its outline; a 200 ms SIGSTOP of the owned renderer
turned the status dot red without expanding it, and the dot recovered;
pinning kept it open. With the user's configuration the dot first flickered
between green and yellow several times a second at ~780 FPS: the 15% spread
threshold flipped on sub-millisecond jitter. With the held thresholds it
stayed green for 12 s, and a stutter faded green → yellow → red in about
0.45 s and back the same way. Event badges: filming the scene showed the
left edge grow about 120 px with a small overshoot while the right edge stayed
fixed, hold, and retract; the test checks a green High framerate badge
(OpenGL; vkcube also showed one) and a red Stutter badge growing left, and it
failed on the previous libraries. The Right Shift+F8 hotkey was not exercised: it reads
global keyboard state, and tests do not inject desktop input. A follow-up fixed a dark gap between the pill and its shadow: the
nine-slice sampled full-size corners into shrunken ones. The test now checks
that a hard 6 px shadow starts at the pill edge; it failed before the fix.
Only the test process's own window was captured. Not verified in a
game, under HDR, or for performance.

2026-12-18 options: with `vela_capsule_events=0` a stutter (after the 15 s
badge cooldown) turned the dot red without a badge; with
`vela_capsule_animations=0` captures after pinning showed only 40 and 234 px
heights. Both checks failed on the previous libraries (badge 115 px wide;
intermediate heights 134 and 228 px) and passed twice per backend on the new
ones. The Qt check records Ctrl+F9 through the offscreen fallback; native
keysym naming (for example `Shift_R`) was not exercised there.

2026-12-19 option integration (animations off, pinned): `frame_timing=0`
removed exactly the 65 px graph and gap (206 → 141 px); `engine_version`,
`gamemode` and `vkbasalt` added three secondary-font rows (206 → 265 px);
at `alpha=0.3` text blended once over the panel. A first build that also
applied the ImGui style alpha made text almost vanish (the colours already
carry `alpha`); the test now catches that (0 vs about 1250 blended text
pixels). The graph/rows checks failed on the previous libraries. Passed twice
per backend. Two earlier runs failed only while the container build had just
loaded the machine (the scene stuttered from the start) and passed on retry.

Corner radius (same day): the capsule now uses `round_corners`, capped at a
pill. Along the top-left diagonal the outline starts 0 px in at 0, 4 px at 8
and 6 px at 20 (pill), expanded panel included; the previous libraries gave
6 px for all three. Option heights are the lowest of captures over 4 s, since
a stutter on the loaded desktop adds a 3 s caption row. Passed twice per
backend.

GPU/CPU moved to the expanded rows: with both enabled the compact pill
narrowed from 342 to 207 px and holds no `cpu_color` pixels (inset past the
round ends); pinned shows them in the rows. Failed on the previous libraries
(CPU values in the pill), passed twice per backend.

Audit follow-up: the per-swapchain capsule state map is now mutex-guarded,
drops states unused for 30 s when another is added and restarts a stale state
found at a reused address. The capsule test passed twice per backend and
`check_hud_padding.py` passed on OpenGL and Vulkan; the stale/prune path
itself (swapchain recreation, multi-threaded presentation) is not exercised
by the owned harnesses.

Show event message: `vela_capsule_demo=1` and `=3` drew a 93 px green and a
91 px red badge with real events off; the previous libraries drew none. Passed
twice per backend. The Qt check confirms the counter reaches only the preview
appearance, leaves the edit buffer and save button unchanged, and that the
button is disabled while Event messages is off.

Dot glow: the compact capsule's green excess around the dot summed about
29000 (about 10000 without a glow, from anti-aliased text alone), and a badge
shown with animations on varied between about 96000 and 172000 over 1.5 s
(the previous libraries: constant). Passed on both backends; the padding
regression still passed on OpenGL and Vulkan.

Dot gap widened to 0.95 of a line: passed twice per backend. The compact
sample now waits up to 10 s for a dot that is not red, since a loaded desktop
(browser, Steam) stalled the scene and turned the dot red for 1.5 s on the
previous libraries as well.

Fixed number fields: with FPS alone and events off, the pill measured 131 px
both unlimited (three digits) and at fps_limit=60; the previous libraries
narrowed to 118 px at 60 FPS. OpenGL passed both runs. Vulkan passed three of
seven; two runs ended with "scene stopped presenting", one with "XComposite
image unavailable" and one with a 28 px height difference that matches a
Stutter caption.

Separator and graph colour, 2026-12-21: at several hundred FPS the gaps left and
right of the separator measured 23/23 px (previous libraries 16/30), at
fps_limit=60 17/17 px; with Inter Bold 16/16 and 10/11 px, unchanged over twelve
captures each. vkcube measured 22/24 px at 4.2 ms: whole-pixel snapping. After a stutter in the expanded panel the lowest red pixel
stayed on the caption line (66 px; previously 127, inside the graph).

Expanded graph, same day: the bars were replaced by the table HUD's line (same
samples, scale and colour). The test finds a 00FF00 line across the panel with
`frame_timing=1` and none with `frame_timing=0`, on both backends.

Follow-up on those failures: five interleaved 30 s vkcube rounds paused for
0.9-1.6 s in three rounds without MangoHud (8 pauses), in two with the previous
libraries (4) and in three with this build (16, of which 11 in one round).
Pauses therefore occur without Vela; the sample is too small to compare their
frequency. Minimizing the owned vkcube window reproduces "XComposite image
unavailable" with and without MangoHud, so keep the test window unminimized.
The 20 s "scene stopped presenting" stall was not reproduced and its cause
remains unknown. Three further full Vulkan runs of this build all passed.

## Experimental real GPU blur — 2026-10-30

Eleven Python unit tests passed, including blur roundtrip, zero/disable and
invalid values. Qt offscreen smoke verified the new control and preview binding.
The native patch reverse-check passed against the modified pinned source.

Static checkerboard tests passed for desktop OpenGL (four-sample MSAA),
OpenGL with framebuffer sRGB enabled, and Vulkan with synchronization validation.
At radius 24, scene standard deviation fell from 76.5 to 0.0 in OpenGL and
from 76.5 to 0.49 in Vulkan. Opaque glyph cores remained sharp, uniform colors
were preserved within two levels, the scene outside the HUD stayed identical,
and disabling blur restored the original whole frame bit-for-bit. Vulkan
reported no validation errors or synchronization hazards.

Fixtures: tests/check_hud_blur.py, tests/blur_checker_gl.py and
tests/blur_checker_vulkan.cpp. Captures use the test process's own window.
This validates SDR test scenes, not S.T.A.L.K.E.R. 2 or game performance.
HDR, GLES and distinct Vulkan graphics/present queue families use the normal
HUD fallback. The local installation was updated; restart Vela and games.

## Stalker blur compatibility follow-up — 2026-10-30

The running game mapped Vela v8 correctly, with blur=32 and background alpha
0.7, but emitted the native unsupported-swapchain warning. That warning did
not distinguish format from queue-family limitations, so the exact cause
was not established. V9 logs numeric format/colorspace, capabilities, queue
families and image count, and confirms successful blur enablement as well.
Packed A2B10G10R10/A2R10G10B10 UNORM SDR is now accepted with the same
capability checks. HDR remains excluded.

Eleven Python unit tests and the native patch reverse-check passed. The
10-bit fixture explicitly reports unavailable on this X11 surface; no
10-bit rendering success is claimed. The game must restart to load v9.

V9 8-bit Vulkan pixel regression passed all five states with synchronization
validation enabled: sharp text, stable uniform colors, unchanged outside
region and bit-exact off-state restoration.

## Section layout — 2026-12-21

`tests/check_hud_sections.py` passed on OpenGL (Vela scene) and Vulkan (vkcube):
two separators with GPU and CPU sections, one or none as their metrics go, a
third for the API version or an inactive GameMode, the graph across the
content, the table for `vela_sections=0`, `resolution=1` and `legacy_layout=0`,
and exact 56 px growth from 12 to 40 px padding at four anchors. The capsule
sources are byte-identical and its regression passed on both backends. The
padding regression (table) first failed on both backends, and equally on the
previous libraries: its single capture 0.7 s after a reload sometimes held the
old frame, although reloads measured 0.2–0.4 s on both. It now waits up to 3 s
for a change that two captures agree on, with unchanged assertions, and passed
three times per backend on the new libraries and once on the previous ones. No game was tested.

Status rows, same day: a ticked GameMode or vkBasalt now always has a row, a
dimmed Off when inactive. The section test passed on both backends, and with
only `libgamemode.so.0` preloaded into the owned scene the row read On. The
OpenGL capsule test passed five of seven runs; one missed the opacity reload
and one caught no red frame after the stutter. The libraries from before the
section layout passed three of three beside three of the passes, and the
capsule sources are unchanged, so this looks like capture timing; unproven.

Only layout — 2026-12-22 (patch v12): `vela_sections` no longer has an effect.
The section test now expects `vela_sections=0` to match the default exactly.

## HDR/Alt-Tab color-state fix — 2026-10-31

The game log showed A2B10G10R10 with HDR10 ST2084 (format 64, colorspace
1000104008). No running game was available during this diagnosis. Upstream
conversion mutated instance params only at swapchain creation; subsequent
color updates used instance params while HUD drawing used the published
configuration snapshot. V10 separates the surface transfer state from saved
settings and refreshes the active context palette from the latest snapshot.

Both native backends compiled. Native color-state regression passed HDR/SDR/HDR
context switches, config replacement, dirty style invalidation, no unnecessary
updates and snapshot immutability. Seventeen Python tests passed. The patch
reverse-check passed. Vulkan pixel blur regression passed all five states.
A separate live Vulkan color test passed white/red/green/white config reloads
and exact final-frame restoration. Actual HDR Alt-Tab behavior in Stalker
still requires an in-game check after restarting with the new library.

## HDR backdrop blur — 2026-12-22 (patch v13)

`tests/check_hud_blur_hdr.py` first failed on patch v12 for HDR10 and scRGB and
passed for 10-bit SDR. On v13 all three pass: the checkerboard under the HUD is
blurred, its mean is the perceived mean, flat colours (including a negative scRGB
component) and everything outside the HUD are unchanged, text stays solid, and
turning blur off restores the frame exactly. Khronos validation with
synchronization checks reports only that a headless surface does not list the HDR
formats, which the test ignores by its exact ID. An intermediate scRGB version
that let the sampler interpolate linear light was 57% too bright and was rejected.
Not tested: a visible HDR display, a game, and GPU cost.

Patch v14, same day: v13 did not blur Resident Evil 4 with HDR. Its log showed
format 64 with colorspace 1000104013, pass-through: disassembly of Proton-CachyOS
11.0-20261204 `winewayland.so` shows it substitutes that for HDR10 and scRGB only.
HUD colours were therefore not converted either. The test gained both cases, run
as a Wine process; they failed on v13 and pass on v14, including HUD white at 203
nits. The user then confirmed blur in the game with HDR on. GPU cost was not measured.

## Separable backdrop blur — 2026-12-22 (patch v15)

Measured on a Radeon RX 6700 XT (RADV, Mesa 26.3.2) with GPU timestamps around the
overlay's own submission in an owned headless scene. Extra GPU time with blur on:

| Surface | HUD | v14 | v15 |
| --- | --- | --- | --- |
| SDR 8-bit | 660x364 px | 110-129 us | 5-38 us |
| HDR10 | 660x364 px | 115 us | 6-50 us |
| scRGB | 332x204 px | 185 us | below the noise |
| scRGB | 660x364 px | 609 us | 6 us (one run) |

The desktop shared the GPU during these runs, so the small v15 values are rough; the
v14 cost was repeatable. v14 took 81 samples per HUD pixel, each converted four times
on scRGB, and its single 4x reduction read only a quarter of the pixels. The new
thin-line scene in `tests/check_hud_blur_hdr.py` shows the latter: v14 lost 1 px lines
completely (mean 0.150 instead of 0.225), v15 keeps them at 0.224.

Passed on v15: all HDR modes, thin lines and capsule resizing under Khronos validation
with synchronization checks (no reports besides the known headless format one); the SDR
checkerboard on OpenGL (four samples, with and without framebuffer sRGB) and Vulkan;
the section test on both backends. Against a Gaussian of radius/√8 on random 8 px
blocks, blur at 16 and 32 px was within 1-3 levels RMS on OpenGL and on Vulkan UNORM
and sRGB swapchains, and not displaced by more than one pixel.
The first version was too weak at 8 px, because sampled narrow Gaussians blur less than
their deviation says; `vela_blur_sigma` corrects that.

The window tests ran in hidden gamescope or KWin sessions, which sometimes stop
presenting. The captures therefore waited for a new frame; assertions were unchanged.
With the test's own fixed wait, the section test failed on v14 and v15 alike.
`check_hud_capsule.py` finished with neither v14 nor v15 on this loaded machine (real
stalls turn its status dot red), so its pixel checks are missing for v15; the capsule
sources are unchanged. No game was tested.

## Fresh pictures and hidden sessions — 2026-12-23

The section test failed at a different step on every run, on old and new code alike.
A HUD showing only a clock, with an untouched file, explained it: after a pause the
first X11 picture is often an old frame, although MangoHud's log shows even frames.
`native_capture.fresh_capture` keeps taking pictures for a second and uses the last
one. With it the section test passed on OpenGL (twice) and Vulkan, and still fails
when the HUD never receives the changed file.

`check_hud_anchor.py` captured the active window through Spectacle. The Vela scene is
never the active window, so OpenGL had nothing to capture and another window could
have been taken. It now captures its own window by process ID; both backends pass.
The padding test passed on both backends.

A hidden `kwin_wayland --virtual` session stalls presenting for about 75 ms every
second, also without MangoHud, which keeps the capsule's dot red. A hidden
`gamescope --backend headless` session showed no such gap. An owned Direct3D 9 program
under Proton's Wine had no frame gap above 6 ms, with the full HUD none above 1 ms.
