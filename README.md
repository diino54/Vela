<p align="center">
  <img src="docs/images/hero.webp" width="100%" alt="Vela: your MangoHud, styled live. HUD, frame limiter and ReShade for Linux, beside a night scene with the HUD showing 144 FPS, frame time, GPU, CPU and memory.">
</p>

<p align="center">
  <b>Vela is a desktop control center for MangoHud on Linux.</b><br>
  Design your in-game HUD with a live preview, limit the frame rate while you play
  and set up ReShade for Proton games, all from one window.
</p>

<p align="center">
  <a href="#install"><img src="docs/images/nav-install.svg" height="44" alt="Install"></a>
  <a href="#use-it-in-steam"><img src="docs/images/nav-steam.svg" height="44" alt="Use it in Steam"></a>
  <a href="#what-you-can-do"><img src="docs/images/nav-features.svg" height="44" alt="Features"></a>
  <a href="#documentation"><img src="docs/images/nav-docs.svg" height="44" alt="Documentation"></a>
</p>

<p align="center">
  <img src="docs/images/main-window.webp" width="100%" alt="Vela main window: metric switches on the left, a live preview of the HUD over a valley in the middle, frame limiter and ReShade on the right">
</p>

<p align="center">
  Switch the preview between a 3D cube, daylight and night. The scene you pick lights the whole window.<br>
  Your real configuration changes only when you press <b>Save configuration</b>, for all games or just one.
</p>

## Install

You need Linux with MangoHud, Python 3.11 or newer and PySide6 6.6 or newer
(except 6.12.0).

```bash
git clone https://github.com/diino54/Vela.git
cd Vela
python3 scripts/install.py
```

Start **Vela** from your app menu or run `vela`. If `vela` is not found, add
`~/.local/bin` to your `PATH`.

## Use it in Steam

Open a game's **Properties → General → Launch Options** and enter:

```text
vela-mangohud %command%
```

> [!IMPORTANT]
> Use `vela-mangohud` instead of `mangohud`. Blur, padding, borders, shadows and
> the Capsule HUD live in Vela's own MangoHud build. It loads only for that game,
> so your system packages stay unchanged.

## What you can do

### <img src="docs/images/icon-blur.svg" width="32" align="top" alt=""> Blur the game behind your HUD

<p align="center">
  <img src="docs/images/blur-hud.webp" width="100%" alt="The same HUD over a village: with blur off the houses show through the panel, with blur on they melt into a soft backdrop">
</p>

Blur softens the scene while text and graphs stay sharp. Add padding, rounded corners,
a border, a soft shadow and subtle noise, then choose your metrics and colors.

### <img src="docs/images/icon-capsule.svg" width="32" align="top" alt=""> Shrink it to a capsule

<p align="center">
  <img src="docs/images/capsule-hud.webp" width="100%" alt="Capsule HUD in five states: compact with a green dot, the messages High framerate, Uneven pacing and Stutter, and expanded with a graph and hardware details">
</p>

A small pill shows FPS, frame time and a status dot, which opens into short messages
such as **High framerate**, **Uneven pacing** or **Stutter**. Press
<kbd>Left Shift</kbd> + <kbd>F8</kbd> to expand the graph and hardware details.

### <img src="docs/images/icon-fonts.svg" width="32" align="top" alt=""> Pick any Google Font

<p align="center">
  <img src="docs/images/google-fonts.webp" width="100%" alt="Google Fonts browser in Vela, monospace category: every tile shows 144 FPS in its own typeface, with a weight menu and a Download button">
</p>

Browse the whole catalog without leaving Vela. Every tile shows **144 FPS** in its own
typeface, so you compare the digits you will actually read. Click the font field to use
a font file of your own instead.

### <img src="docs/images/icon-limiter.svg" width="32" align="top" alt=""> Limit the frame rate while you play

<p align="center">
  <img src="docs/images/frame-limiter.webp" width="100%" alt="Frame limiter set to 144 FPS beside the preview, whose HUD reads 144 FPS and 6.9 ms">
</p>

Pick a running game, set an FPS limit, choose smooth pacing or low latency and
press **Apply**. It takes effect without restarting the game.

### <img src="docs/images/icon-reshade.svg" width="32" align="top" alt=""> Set up ReShade without copying files

<p align="center">
  <img src="docs/images/reshade.webp" width="100%" alt="ReShade add-on catalog in Vela with Standard effects and SweetFX selected">
</p>

Install the official ReShade into Proton and Wine games (DirectX 9–12 and OpenGL),
choose from 46 effect add-ons and edit common settings in Vela. It never overwrites
other mods, and it lists what will be removed before you uninstall.

### And also

- **A look to start from:** without a MangoHud configuration, Vela opens with its own
  HUD design. The round arrow in the Customization panel shows it any time, and back.
- **HDR diagnostics:** a read-only report of your desktop's HDR state on KDE and GNOME.
- **Fix LSFG:** puts MangoHud before LSFG-VK, so the FPS counter and limiter use base frames.

## Update or uninstall

To update, run this in the `Vela` folder, then restart Vela and any running games:

```bash
git pull && python3 scripts/install.py
```

To uninstall, keeping your MangoHud profiles, downloaded fonts and Vela's preferences:

```bash
python3 scripts/install.py --uninstall
```

## Documentation

| Guide | What's inside |
| --- | --- |
| [Current state](docs/STATE.md) | What works today, and the known limits |
| [UI/UX philosophy](docs/UI_UX_PHILOSOPHY.md) | The principles behind Vela's design |
| [Visual design](docs/UI_DESIGN.md) | Colors, geometry, timing and workflows |
| [Architecture](docs/ARCHITECTURE.md) | Modules and data flow |
| [Development](docs/DEVELOPMENT.md) | Dependencies, checks and native builds |
| [ReShade](docs/RESHADE.md) · [Google Fonts](docs/GOOGLE_FONTS.md) | Feature guides |
| [MangoHud native](native/README.md) | Patched native component |
| [AGENTS.md](AGENTS.md) | Entry point for contributors and coding agents |

## About

This whole app is 100% vibe-coded with AI. I have no damn clue what's going on
in the code, but it runs, it looks good and it does its job for me 👍

## License

Vela is released under the [MIT License](LICENSE). The bundled MangoHud
build keeps its own licenses: see
[MangoHud notices](vela/native/x86_64/THIRD-PARTY-NOTICES.txt). The bundled JetBrains
Mono font is under the [SIL Open Font License](vela/assets/jetbrains-mono/OFL.txt).
