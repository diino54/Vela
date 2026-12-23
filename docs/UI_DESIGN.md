# Visual design and interaction contract

Read [the UI/UX philosophy](UI_UX_PHILOSOPHY.md) for product intent, interaction
principles and extension rules. This file records implemented geometry, visual
values and screen-specific behavior.

These are existing design decisions, not proposed features. Screenshots below
are offscreen renders of the actual widgets, not mockups.

![Main window](images/main-window.webp)

## Main window

The app has three columns: a 268 px customization panel on the left, flexible
embedded 3D preview in the middle, and a 268 px limiter/experimental column on
the right. Outer margins are 20 px and splitter handles 18 px. The window has
a 1060×600 minimum and restores its saved dimensions.

### Light and material

The preview is the only lamp in the room. The chosen scene (cube, daylight, night)
lights the whole window: its colors are strongest behind the picture and fall off
toward the edges, over an unlit #07090d room. `light.py` keeps an 8×5 color grid per
scene, blurs it at one eighth of the window size and caches the result; nothing
reads the preview or a game. Changing the scene crossfades two cached images in
700 ms. Daylight is held to 78% strength so text on the glass stays readable.

Panels, the dock and modals are the same dark glass: #090c12 at 112/255 over the
lit room, 158/255 for modals. A 1 px edge takes the scene's color and is brighter
where the pane faces the picture. Radii: panels 16 px, modals 18 px, dock 27 px,
cards 12 px, inputs and buttons 9 px. Neutral fills are white or black with alpha,
so they take the scene's light too. Fine fixed grain hides gradient banding.

Typography is Noto Sans, 13 px; panel titles are 16 px semibold (18 px in modals),
section labels 12 px semibold, the frame limit 20 px semibold. Text is #eef1f6 and
#dfe4ec, supporting text #b9c1cd, unavailable text #7f8997. Text uses gray, not
subpixel, smoothing: colored fringes would fight the light and differ between live
widgets and moving images. Blue #2871dc marks one primary action, what is on and
what is selected; red #b8383d a configuration that differs on disk. Qt's Fusion is
the base style on every desktop. `theme.py` contains exact values.

Icons are 24-unit line drawings with a constant 1.5 px stroke (`icons.py`), never
text glyphs. Icon-only buttons have a tooltip and an accessible name.

### Controls

- An option is a switch: name on the left, 34×20 px track on the right, and the
  whole row toggles it. A dependent option hangs on a curved elbow line.
- Numbers use one −/value/+ field, 38 px high; the frame limit is 60 px high.
- Experimental functions are 54 px rows with an icon, a name and one line of detail.
- Clicking never outlines a control. One #8ab8ff ring (`FocusRing`) follows Tab and
  disappears with the next click. Text and number fields keep a blue border while
  they are edited, because typing goes there.
- Tab runs from the left column over the dock to the right column, wherever the panels
  are, and enters the page bar at the open page. A closed modal returns the keyboard
  to the control that opened it.
- Every hint is a sentence; MangoHud's option name follows in parentheses.

### Stage and dock

The picture keeps 16:9 and 14 px corners, with the loaded configuration's name above
it. A soft dark shade in the shape of its letters keeps that name readable in bright
scenes. Before the native scene appears, the frame shows the scene's light, a message and
Start preview. The pill dock below holds HUD style, Preview options, Settings and Save
configuration. Preview options shows the backgrounds as three picture tiles.

While there are unsaved changes, blue light (#4a94ff) pulses around Save configuration
over 2400 ms, from 70 to 225/255. It is painted under the dock (`DockGlow`), 23 px wide
and 4 px low, so the pane does not cut it off. Combo lists are rounded, with
nothing painted in the corners of their window.

On startup the lamp comes on: the room rises from dark while the left column, preview
area, right column and dock fade in. Each rises 16 px in 420 ms (OutCubic), 70 ms
after the previous one, 630 ms in total. Only cached images move (`startup.py`). A
click or scroll ends the entrance and still reaches its control; keys do not end it.
The 3D scene and its HUD appear afterwards, when the native window is embedded.

Customization pages use a 200 ms spacing transition. Buttons have paint-only
hover/press feedback, while save availability has a soft blue pulse below the button.
These effects do not move the HUD or resize input hit regions.

## Movable panels

Customization, Frame limiter and Experimental functions each have a 28 px padlock
in the upper right corner. The three anchors are their default places: the left
column and the upper and lower right column. The preview is not movable.

Panels start locked. An unlocked padlock is blue and the panel's title becomes a
drag handle. Dragging shows an 85% opaque cached image under the pointer; the
source dims, unlocked anchors get a blue tint and locked ones a gray veil.
Dropping on another unlocked panel swaps the two and a 320 ms highlight fades out.
Dropping on a locked panel changes nothing and explains why. Escape, a window
resize or losing focus cancels. Arrow keys on a focused, unlocked padlock do the
same swap.

The left anchor uses the full height. In the right column Frame limiter keeps its
natural height, and grows for the line that says why a program cannot be limited.
Customization takes the rest and scrolls (at least 240 px), and
the whole column scrolls when the window is too short. Titles stay above the
scrolling options. Order and locks are saved immediately in QSettings
(`panels/order`, `panels/unlocked/<panel>`), never in MangoHud configuration.

## Font browser

![Font browser](images/font-browser.webp)

The browser is an inset modal, not a replacement full-window page. As every modal,
it moves the focus: a frozen image of Vela softens into light behind the pane. The
real native preview is temporarily hidden to prevent native child stacking above Qt.

The left category rail is 164 px. The right side has search, Popular/Name
sorting, refresh status, responsive tiles and previous/next page navigation.
The full Google Fonts catalog is browsable, 24 families per page. At most a
few visited pages' widgets are kept; only visible tiles fetch specimens.

A tile leads with `144 FPS` in the real typeface at 34 px after loading, then the
name, category, numeric weight/italic selection, Download/Use and a source/license
link. Only Use font is blue: it is the step that changes the HUD. Mouse wheel
never changes the selected weight. The open list itself scrolls and shows at
most seven rows. Both font fields open the local-file chooser on left-click, while their
catalog icons browse downloadable fonts. There is no right-click font menu.

## Timing and responsiveness

- Modal opens in 400 ms and closes in 260 ms; the softened room follows the same progress.
- Category marker moves in 340 ms; the outgoing grid fades/slides in 320 ms.
- Tiles enter in reading order, every 65 ms, over 420 ms each. A small upward
  starting offset settles downward into place while opacity rises to 1.
- Loading fonts has a 1100 ms looping spinner. Widgets are built three at a
  time with 12 ms yields; Qt font registration drains one item every 20 ms.
- The loader holds for 650 ms after preparation, with bounded extra waits for
  pending previews. It never waits indefinitely for the network.
- Closing, reopening, paging and filtering invalidate queued reveal/loading
  callbacks by generation. Test these interruptions after animation changes.

Qt frosted material and in-game GPU blur are separate renderers. The UI can
have frosted panels while the game uses a different supported HUD background.

## Preview backgrounds

The camera button opens Preview options. Background offers Cube scene
(the animated cube in a dark blue room lit by it), Daylight · aerial view and Night · aerial view (generated day/night
versions of the same game-like landscape, image only). Selection is saved in QSettings, sent to
the owned GL scene through background.txt, and switches live without restarting
the scene. No MangoHud game/profile option is added or changed. Both textures
are uploaded once; only the selected texture is drawn per frame.

## Classic HUD sections

The classic HUD uses only Vela's section layout; it has no switch. On top:
the frame rate in digits 1.6 times the font size with a small dimmed unit, the
frame time at the right edge, and MangoHud's graph (200 frames, 0–50 ms,
`frametime_color`) across the content. Below, split by 1 px lines (one more
per 24 px of font size) in the text colour at 16%: GPU with VRAM, CPU with
RAM, then a system section in the Additional text size (graphics API, driver,
Wine/Proton, GameMode and vkBasalt as On or a dimmed Off). Only the GPU and CPU
labels are coloured; other labels and units use the text colour at 60%.
Values share a right edge, load and temperature have their own columns, and the
width comes from the widest value a row can hold, so numbers changing do not
resize the panel. Sections without metrics disappear with their separator.
Spacing is measured between visible glyph edges: 0.62 of the font size around
separators, 0.58 between rows, and the padding plus 0.2 at the panel edge.
Position, padding, corners, background, blur, border and shadow are unchanged.
Hand-written configurations with metrics or layouts it does not draw (for
example `legacy_layout=0`, `horizontal`, clocks or power) keep the table, so
nothing disappears.

## Capsule HUD

The style is chosen only with the preview toolbar's HUD style button (44×40,
left of the camera), which shows the current style: a pill icon for Capsule,
a panel icon for the classic HUD. It toggles a hidden `vela_capsule` checkbox
kept in the text controls, so the change is preview-only and dirty until Save
configuration; it is disabled when the Vela runtime is missing.
The Capsule page holds the options (label above the shortcut row, which mirrors
the font row: button plus 32 px reset). While the style is classic a line at the
top says how to switch it, and they are disabled and dimmed to #686868, reset icon included,
with a tooltip pointing to the button: `Always expanded` (off), `Animations` (on;
off makes springs, badge and dot fade instant), `Event messages` (on; off keeps
the dot but never widens it into a badge), a `Show event message` button and
`Expand shortcut`. The button plays the next badge in the preview (High
framerate, Uneven pacing, Stutter, in turn, each in its colour) by sending an
increasing `vela_capsule_demo` counter to the private preview only: it is not
part of the edit buffer, so nothing is saved or marked dirty, and the next
edit drops it. It is disabled while Event messages is off. The shortcut
button records a combination when clicked: held modifiers, then one other
key; Escape alone or leaving the button cancels. It stores X keysym names
joined by `+` (from the native keysym, so Right Shift stays `Shift_R`); the
reset button restores `Shift_L+F8`. Options are written only when they differ
from their defaults or override an earlier saved value. Natively the capsule sits 10 px below the
top edge, centred (offsets still apply). Its height is one text line plus
twice the padding. Its corners use Background's Corner radius, capped at half
that height: at or above it the capsule is a full pill, 0 gives square
corners, and the expanded panel keeps the same radius. It never expands by itself: the shortcut opens or closes
the details, or Always expanded keeps them open. Width and height follow a
slightly under-damped spring; details fade in once the shape is mostly open.
FPS and frame time sit right-aligned in fixed fields sized by the widest digit
(at least three FPS digits and two frame-time integer digits), so the pill
keeps its width while values change. A field widens at once when a value needs
another digit and narrows only after 3 s of fitting in fewer.
The status dot (radius 0.28 of the text line, 0.95 of a line before the first
metric, so it reads as a separate status mark rather than part of the FPS) glows softly in its own colour (seven translucent layers over 1.1
dot radii at 42% strength, following the cross-fade and HUD alpha). While an
event badge is shown the glow breathes over a 1.4 s period, up to 72% strength
and 35% more reach; with Animations off it stays static. The dot is green, yellow for uneven pacing and red for 1.5 s after a
stutter (a frame over twice the recent median and 8 ms longer). Yellow needs
a frame-time spread over 20% of the mean and over 1 ms for 0.5 s, and clears
after 1.5 s under 12% or 0.7 ms; sub-millisecond jitter never changes the
dot. Each change cross-fades for 0.45 s (smoothstep) through hue, so red to
green passes orange and yellow; a new change starts from the colour on screen.
Events grow the dot to the left into a badge in the status colour with dark
text in the main font at 72% of the line (never smaller than the small font;
badge height 1.3× that size): `High framerate` once on entering 120 FPS or more for 2 s
(again only after 3 s below 100 FPS), `Uneven pacing` when yellow begins and
`Stutter N ms` on a stutter. Badge width follows the same spring as the panel,
text fades in once it is mostly open and is clipped to it, the right edge of
the capsule stays still, and after 2.6 s it shrinks back into the dot. A
higher-priority event (stutter, then pacing, then frame rate) replaces an open
badge; stutter and pacing badges repeat at most every 15 s. The pill shows
only the dot, FPS and frame time. Numbers sit right-aligned in fixed fields, so
the pill keeps its width; the separator sits halfway between the visible edges of the
FPS unit and the number, and shifts noticeably only when the digit count changes. GPU and CPU (load, then temperature) appear
only in the expanded rows, whose names use MangoHud's `gpu_color`/`cpu_color`
(RAM and VRAM use `ram_color`/`vram_color`). Motion uses
a monotonic clock, since MangoHud leaves ImGui's frame delta at 1/60 s.

Other Vela options apply to the capsule. Background colour and opacity, blur,
noise, padding, border and shadow follow the capsule outline and its Corner
radius. Font, Font size and scale set the row, the small font
the units and badges, and Text colour, outline and opacity apply as in the
standard HUD; opacity is applied once, through the colours. Metrics choose
the pieces: FPS and Frame time in the pill, the rest in the panel. The
expanded panel stacks, with fixed gaps: the stutter caption, the frame time
graph only when Frame time graph is on (MangoHud's own line:
200 frames, 0–50 ms, `frametime_color`), the hardware rows (GPU, CPU, RAM,
VRAM), and Miscellaneous rows in the Additional text font and size: the API
version (`VULKAN`/`OPENGL`, with DXVK/VKD3D), Vulkan driver, Wine/Proton,
GameMode and vkBasalt, labelled in MangoHud's engine/Wine colours with values
right-aligned and elided with … past 22 text lines of width. With nothing to
show it does not expand.

## Customization pages

Eight equal 20 px line icons (`vela/assets/page-*.svg`) replace text tabs under the
panel title: Metrics, Hardware, Layout, Text, Colors, Background, Capsule and Game. The bar stays
above the scrolling options. Resting icons are #b9c1cd; the open page is white on a
lighter thumb that glides there in 240 ms. The page name follows as a section title, and tooltips name every icon.
Left/Right arrows move between tabs; a #8ab8ff ring marks keyboard focus only.

| Page | Contents |
| --- | --- |
| Metrics | FPS, frame time, graph; GameMode, vkBasalt; API, driver, Wine/Proton; folds: Frame rate, Graphs, Game and system, Clock and music, Gamescope and Steam Deck |
| Hardware | GPU and CPU usage with dependent temperature; RAM, VRAM; folds: GPU details, CPU details, Memory and disk, Network and battery, Units |
| Layout | Position, offsets, edge margin; horizontal, compact; width, table columns, row spacing |
| Text | Both fonts, sizes, scale, full-size units, outline thickness; fold: small text size, extra characters |
| Colors | Text and outline; graph, GPU, CPU and the Capsule HUD's and table's VRAM, RAM, System, Wine, disk, network, battery, music and separator colors; background, border and shadow; text, background and border opacity |
| Background | Corner radius, padding, border width; blur, noise; shadow opacity, softness, offsets |
| Capsule | Capsule HUD options and its shortcut |
| Game | Show/hide and position shortcuts; folds: More shortcuts, VSync and textures, Logging, Compatibility |

Groups are separated by a line with 14 px on both sides. Labels sit 6 px above
inputs, inputs 14 px apart, switches 4 px. A color with an opacity is one row:
a 38 px swatch, then the opacity stepper, with the code beside the label. Other
colors use a full-width swatch button; row names share a line in pairs. The classic HUD
draws VRAM, RAM, System and Wine in the dimmed text color, so they sit under
`Capsule and table layout` with the colors of the table's further rows. The font field shortens its file name to its own width.

The value that switches an effect on stays with the effect: outline thickness,
border width, shadow opacity. While it is zero, the color row shows a blue link
(`Off, set width`) that opens that page and focuses the field, and the color is
dimmed with its opacity.

A font file that no longer exists is named under its field. A key combination with
two uses is named on the Game page, and on Capsule if the capsule's own shortcut is
one of them. Neither blocks saving.

A fold is a 36 px semibold heading with a chevron that turns 90° in 180 ms. It starts
closed on every launch and shows how many of its options differ from MangoHud's
default (`3 set`), so nothing hidden acts unnoticed. Its hover only brightens the
text. Dependent switches stay visible and dimmed; levels, colors and texts of an
option appear once its switch is on.

Vela's own HUD layouts draw only the basic rows. Any further row or style makes the
classic HUD use MangoHud's table, and the Capsule HUD leaves it out; Metrics,
Hardware and Layout say so in one line while that is the case. With the Capsule HUD
on, position, width and table options are dimmed.

Pages are only hidden, so switching never changes values or the preview. Each
keeps its scroll position while Vela runs; the open page is saved immediately in
QSettings as `customization/page`. `page_tabs.py` owns this behavior.

Pause animation is dimmed/disabled for still-image backgrounds, including
when restoring a saved image choice at launch. The previous pause selection
is retained and becomes editable again for the cube scene. The day and
night images (`vela/assets/preview-daylight.jpg`, `preview-night.jpg`) are original
AI-generated scenes made for Vela, not screenshots of a game.

Choosing the same file for main and additional text fonts normalizes the
additional override to empty and displays Same as main font. File identity
comparison also handles symlink and hard-link aliases. Distinct weights/files
remain independent. Changing the main font to the existing additional file
also restores inheritance.

## Settings

The gear opens a Settings modal of at most 780 × 620 px with the shared 400/260 ms
entrance/exit. It holds the global file path, Browse, Open directory and a
read-only contents view.
The existing path-change/load/save handlers remain owned by Window. Loading
another global file with unsaved appearance edits closes Settings and offers Save
and load / Discard and load / Cancel; an unreadable file is refused and the
previous path stays.

Outline thickness is the only outline switch: 0 px reads Off, disables Outline
color and saves `text_outline=0`; an older saved `text_outline=0` loads as Off.

## Vela's default look

`default_look.py` holds the HUD that Vela proposes: its own dark glass over the game,
one blue and one warm tone.

| Part | Value |
| --- | --- |
| Typeface | JetBrains Mono SemiBold, 20 px; no outline |
| Text | #EEF1F6 |
| Graph, GPU / VRAM | #8AB8FF / #BBD3F6 |
| CPU / RAM | #EFBD82 / #EBD3B4 |
| System and Wine names | #B9C1CD |
| Glass | #090C12 at 65%, blur 24 px, radius 16 px, padding 14 px |
| Edge | 1 px #C8D8F5 at 18% |
| Shadow | Black at 35%, softness 18 px, offset 2/2 px |
| Metrics | FPS, frame time, graph, GPU and CPU with temperature, VRAM, RAM |

Color says which part of the computer a row belongs to; blue against orange stays
apart in the common color-vision deficiencies. On this glass every colored name keeps
at least 4.5:1 over a bright sky and 3:1 over pure white (MangoHud's own label colors
reach about 2:1 to 3:1 there).

It fills the editor while the configuration file does not exist: the caption reads
`Preview - Vela default, not saved` and Save configuration creates the file. The round
arrow beside the Customization padlock shows it over an existing configuration; the
icon turns blue and a second click returns every previous value. Editing makes the
shown look the new starting point. Nothing is written before Save configuration.
Without Vela MangoHud the look leaves out every `vela_` option. It turns off the further
rows, but keeps layout, shortcuts, logging and the other Game options.

## Preview profile and unsaved edits

The caption is `Preview - Global configuration` or `Preview - <profile name>`.
Profile names come from the actual loaded file, without `.conf` or the Wine
`wine-` prefix. Selecting a process loads its applicable profile into both the
editor and preview. Processes without their own profile use global settings.

If the appearance buffer differs from its last loaded/saved snapshot, process
selection is rolled back and the existing notification card presents Save and
switch / Discard and switch / Cancel. Save writes the original loaded file,
not the destination process's profile. Cancel or dismissal keeps the editor
unchanged. Failed saves and missing destination processes keep the choice
and edit buffer alive. Limiter Apply remains a separate live action.

Closing the window with unsaved edits asks the same way: Save and close / Discard and
close / Cancel. A question that is open while another program comes to the front
leaves the screen and returns with Vela.

When a game exits, its edits stay in the editor and Save still writes the game's own
file. Vela asks nothing and chooses no other program (`Choose a program`) until the
edits are saved. The first limit for a game copies the global file into a profile; unsaved
edits then belong to that copy. When something else saves another look into the
loaded file, Vela shows it if there is nothing unsaved; otherwise Save asks Keep my
version / Load the file / Cancel. Changed limits and unrelated lines are no conflict.

The program list starts with a program that Vela can control. If the chosen one
cannot be limited, a line under the list says why. An empty list reads `No program
running`. A game chosen while it starts loads its own file as soon as MangoHud opens it.

## ReShade

Set up ReShade opens the shared frosted modal, hides the owned native preview,
and softens the main window. The entry screen has two equal, fully clickable tiles:
Install and Configure. Each tile vertically aligns its icon, title and description.

### Navigation and geometry

All panels are centered with at least 24 px outer margins. Content scrolls when
necessary; dimensions below are maximums, not minimum window requirements.

| Page | Maximum size |
| --- | --- |
| Install/Configure chooser | 720 × 318 px |
| Configure game selection | 720 × 400 px |
| Editable Configure | 720 × 600 px |
| Installation steps | 720 × 600 px |
| Installation finished | 720 × 504 px |
| Completed removal | 720 × 200 px |

One width keeps the panel steady between pages. The header shows the current
page's title and one-line hint; content sits directly on the frosted surface,
in one level of cards, never a card inside a page-sized card. Lists hide their
scrollbar and use the same edge fades as the main columns.

Install shows a horizontal progress bar under the header: Game → Effects → Review
→ Install → Ready, one 3 px line and caption per step, 340 ms between steps.
Vela theme is a tile: a click anywhere toggles the checkbox, and a selected tile
uses the blue game-card colors. The Add-ons card names up to four
chosen packages and opens the add-on catalog.

The add-on catalog matches the font browser: same inset panel, 164 px category
rail with a sliding 340 ms marker, and a 14 px grid. Its 164 px tiles, at least
226 px wide, are the same option tiles. A required add-on stays blue but locked
and says what needs it; a search names the matching effects. Tiles enter 40 ms
apart. Done, Close and Escape all keep the choice and return to the installer.
Step content fades in over 280 ms. Configure game selection hides Rendering API;
installation retains it. Detecting existing ReShade/hook files during Install
redirects to Configure. A hook from another mod is not proof of ReShade ownership.

Closing resets both branches, all choices and scroll positions to the entry
screen. Active work finishes in the background; both entry actions remain disabled
until completion. Background completion cannot switch the reset screen to Ready.
Closing the main application is deferred while installer/library work is active.
Back from removal review returns to Configure. The completed-removal page has
only Done; Close and Set up another game are hidden there.

### Configure

A full-width blue card shows the gamepad icon, Steam game name (EXE-stem fallback),
location and installation state. Its folder, pen and trash icons open the game
directory, open ReShade.ini, and begin the separately confirmed removal flow.
Trash is available only for Vela-managed installations.

Below it, 15 settings are rows on one surface, name left and control right, with a
search field above. Filtering hides rows without changing values or dirty state. Native number-input arrows are
hidden; shared −/+ controls remain. Numeric inputs and the alpha slider ignore
wheel events. Save changes pulses only when values differ from the loaded buffer.
Loading, searching and editing do not write files. Saving preserves unrelated
INI settings and presets. External file edits block a stale save. Restart the game
to apply changes.

Leaving with unsaved settings turns the footer into a question, with the settings still
in view: Keep editing / Discard changes / Save and leave. Back, Close, Escape, a click
outside and closing Vela all lead there; Escape then means Keep editing.

### Validation and removal

Missing/invalid fields remain clickable and use one shared validation style.
The primary action is softly dimmed until required choices are present. A failed
attempt plays a gentle 1100 ms pulse (75% peak), then retains a subtle 45% red
border/background with no animated halo. Text stays bright. Another failed
attempt restarts the pulse; editing clears it. The removal scope and game-closed
confirmation share the same padded card style; the card turns blue once checked.

FieldGlow queues/coalesces show/hide/enabled synchronization. Never restore a
stylesheet synchronously from Hide propagation: this caused a reproduced xcb
hang. A switch lights only its own track and name. Checkbox hover painting uses Qt's actual indicator rectangle, including
padding, rather than a fixed rectangle that leaves a white artifact.

Review lists the choices as compact label/value rows, so the confirmation is
visible without scrolling at the minimum window size. The finished page has three
numbered steps, with the launch options and Copy in the first one. Installation/removal still requires
explicit game-closed confirmation. Ordinary removal preserves modified files;
complete removal lists its broader scope before confirmation. Operational errors
retain diagnostic messages rather than masquerading as an invalid EXE.

## HDR diagnostics

HDR diagnostics uses centered 820 × 680 px modal bounds. Each connected display has
one surface with its values in up to three columns; system information has another.
Values are read-only and selectable, without hover motion. Refresh runs a bounded asynchronous
desktop query: GNOME Mutter (`busctl` GetCurrentState) on GNOME, KScreen
elsewhere, each falling back to the other. Missing data is Unknown, not Disabled, and Qt fallback geometry
is explicitly labeled. Copy report exports the full plain-text snapshot.

The report describes desktop state, not a game's PQ/scRGB swapchain, calibration
or active HDR rendering. Diagnostic reads do not change display settings.
