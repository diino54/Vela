# Architecture and code map

Vela is a Linux desktop controller for MangoHud with an opt-in private native
renderer. It is not a browser app and does not run CSS/HTML for the game HUD.
There are three distinct outputs: Qt controls, the owned embedded preview, and
MangoHud injected into games. A Qt visual change does not automatically change
the in-game renderer.

## Start here

```mermaid
flowchart TD
    UI[ui.Window: actions and lifecycle] --> L[window_layout + appearance_layout]
    L --> C[controls + layout_helpers]
    UI --> P[preview: owned process/window]
    UI --> M[mangohud: sessions, config and saves]
    UI --> F[font_catalog: modal coordinator]
    F --> W[font_widgets: tiles, loader, selector]
    F --> G[google_fonts: metadata, TTF, licenses]
    P --> R[runtime: private Vulkan/GL environment]
    R --> N[native libraries built from pinned MangoHud + patch]
```

## Modules by responsibility

| File | Responsibility / change here when… |
| --- | --- |
| `vela/profile_switch.py` | Track the loaded appearance buffer, roll back combo selection, and resolve save/discard/cancel using stable process identities, also before another global file loads or the window closes. Remember the loaded file's look to notice outside edits. |
| `vela/session_scan.py` | Look for running games in a worker thread; only the finished list reaches Window. |
| `vela/ui.py` | Main Window state and user actions: selection, explicit save, limiter, font/color changes, shutdown. `main()` is the stable launcher entry point. |
| `vela/window_layout.py` | Assemble left customization, center preview and right limiter/experimental column. Install named controls on Window and connect its handlers. |
| `vela/panel_layout.py` | Padlocks, dragging and swapping of the three side panels between fixed anchors; saves order and locks as window preferences. |
| `vela/appearance_layout.py` | Describe every numeric and color control once and place them on the customization pages; dictionaries retain native option names. |
| `vela/hud_options.py` | MangoHud's further options: names, defaults, parsing and the lines that differ from the rest of a file. No widgets. |
| `vela/option_widgets.py`, `vela/option_pages.py` | One control per further option with a common value interface, and their place in pages and folds. |
| `vela/page_tabs.py` | Icon tabs of Customization: show one page, keep its scroll position, remember the open page, jump to a field. |
| `vela/settings_dialog.py`, `vela/modal.py` | Gear/configuration page and its inset frosted modal shell, with the owner softened behind it. |
| `vela/reshade.py`, `vela/reshade_dialog.py` | Proton/Wine ReShade backend and modal wizard; PE detection, upstream downloads, staged exclusive installation, hash-based removal, worker-thread I/O. |
| `vela/hdr.py`, `vela/hdr_dialog.py`, `vela/metric_cards.py` | Read-only desktop HDR report formatting and compact modal; bounded asynchronous KScreen or GNOME Mutter query, unknown fallback, no game telemetry. |
| `vela/layout_helpers.py` | Shared section heading, divider, icon button, modal header and category rail. |
| `vela/controls.py` | Wheel-safe inputs, switches, number and color controls, tool rows, process labels, path editor, dependency rows and scroll fades. |
| `vela/shortcut.py` | Key-combination capture button for MangoHud keybinds; stores X keysym names (`Shift_L+F8`) and holds no configuration state. |
| `vela/theme.py` | Color tokens, palette, base style and the window and modal stylesheets. |
| `vela/default_look.py` | Vela's own HUD configuration for a first start or on request; copies its bundled JetBrains Mono SemiBold to Vela's fonts. |
| `vela/light.py` | `SceneLight`: the scene's colors as the window's cached backdrop, its crossfade and the blur used behind modals. |
| `vela/icons.py` | Every line icon, drawn with one stroke width in the requested color. |
| `vela/scene_picker.py` | Picture tiles for the preview background; a hidden combo box keeps the state. |
| `vela/panels.py` | Shared `FrostedPanel` glass, its lit edge and the underlay for covers and fades. |
| `vela/background.py` | The list of preview backgrounds. |
| `vela/animation.py` | Paint-only button feedback, the keyboard focus ring, page spacing and tile hover/reveal effects. |
| `vela/motion.py` | `Motion` and `PropertyMotion`, the only animation classes; they follow the desktop's reduced-motion setting. |
| `vela/startup.py` | One startup entrance: a temporary cover paints cached column images above the live controls. |
| `vela/font_catalog.py` | Modal orchestration, categories, paging, bounded widget cache, staged loading, animations and delayed-callback cancellation. |
| `vela/font_widgets.py` | Weight selector, spinner/Loading fonts cover and one FontCard. Owner/service are injected; no import of Window. |
| `vela/google_fonts.py` | Immutable family metadata, CSS2 TTF resolution, full download/license manifest, local caches and bounded preview requests. |
| `vela/mangohud.py` | Discover eligible processes, select watched config, parse managed values and safely persist profiles/limits. |
| `vela/settings.py` | Process-name validation, Wine executable-name helpers, typed paths and plain words for system errors. |
| `vela/preview.py` | Start/stop only the owned scene subprocess; identify/embed its native window; private config and notification coordination. |
| `vela/scene.py`, `preview_runner.py` | Render and launch the real OpenGL preview scene. |
| `vela/notifications.py` | Animated status/choice presentation above the native preview; save-destination choices. |
| `vela/layer_order.py` | Optional LSFG Vulkan Loader ordering configuration and owned-file cleanup. |
| `vela/runtime.py` | `vela-mangohud`: private Vulkan manifest and GL shim, then exec of the game; BUILD.json hash checks for the libraries. Leaves system MangoHud installed. |
| `scripts/install.py` | User-local install/uninstall and launchers; refuse libraries that do not match BUILD.json, copy them atomically. |
| `scripts/build_mangohud.py` | Verify pinned upstream revision, apply native patch, compile, copy libraries and record their hashes in BUILD.json. |

## Data flow and ownership

1. Window builds controls, loads the global preview configuration and polls
   MangoHud sessions in a worker. Programs without MangoHud are read again only every
   ten seconds once they have run for two minutes. UI dictionaries match `appearance_values`/`metric_values`.
2. Editing a control calls `apply_customization`: only the preview's private
   watched file is changed. The native preview renders the real backend.
3. Save chooses global configuration or game profile, checks the selected
   process identity again, then uses `mangohud.save_appearance`.
4. Apply/Disable limit is the separate live limiter workflow.
5. Font downloads write Vela's font/cache directories, not MangoHud profiles.
   Use font returns `(key, path)` to Window and updates preview appearance.

Builders have no independent application state. They expose named controls
on Window intentionally, avoiding a second source of configuration truth. The
controller remains the authority for persistence and process selection.

## Native renderer boundary

Private x86_64 binaries are in `vela/native/x86_64`. They implement noise,
borders, shadows, padding, real GPU blur, the section layout and the Capsule HUD. `native/mangohud-background.patch`
is the reproducible source delta against pinned MangoHud v0.8.2. Never assume
a `/tmp` source tree is present; reconstruct it from the build script.

Vulkan keeps blur images per in-flight overlay draw. Blur copies only the HUD
region plus sampling margin, reduces it, blurs it in two passes and enlarges it
under the HUD; text stays sharp.
HDR color conversion is surface-dependent and uses a private copy of the
latest settings. It must not mutate the shared configuration snapshot. See
`native/README.md`, `native/TESTING.md` and `native/color_state_test.cpp`.

ReShade Configure delegates existing INI parsing/targeted atomic writes to `reshade_config.py` and 15 searchable editable metric cards to `reshade_editor.py`. The dialog coordinates loading, dirty state and explicit Save changes. Neither editor startup nor field changes writes game files. Numeric inputs and the alpha slider ignore wheel events.

## ReShade module boundaries

- `reshade_dialog.py` owns mutable dialog state, navigation, validation and explicit actions.
- `reshade_pages.py` constructs widgets; its builder mixin holds no separate state model.
- `reshade_widgets.py` paints the progress bar, option tiles and review summary.
- `reshade_catalog.py` is the add-on browser above the dialog; it reports the choice, which the dialog owns.
- `reshade_packages.py` loads the pinned add-on list, resolves requirements and locates package folders; no Qt.
- `reshade_flow.py` defines stable `Page` IDs and page-specific panel sizes.
- `reshade_workers.py` performs background installation/removal and Steam-library reads.
- `reshade_config.py` patches only edited INI keys and checks snapshot conflicts.
- `reshade_editor.py` builds searchable editable cards and tracks the unsaved buffer.
- `reshade_theme.py` writes the optional Vela color palette (STYLE keys of the official runtime).
- `steam_library.py` reads Steam's local appinfo types to list games/demos without tools or runtimes.
- `metric_cards.py` provides shared read-only cards and icons, independent of HDR logic.

Signals crossing worker boundaries use explicit queued connections. A failed library
scan reports a recoverable error and releases its worker only after `finished`.
No controller should mutate Qt widgets from a worker thread.
