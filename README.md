# Lomax Modern

Lomax Modern is a fan recreation of *The Adventures of Lomax*, the 1996/97
platformer from Psygnosis for Windows 95, rebuilt as a new game engine that
reads your own copy of the original's data. It is an unofficial fan project,
not affiliated with or endorsed by the rights holders.

**Current version: 0.5.0, a demo.** The demo contains the first level
only and ends with an "End of demo" screen.

## What you can do in the demo

- Play the first level with the keyboard.
- Hear the original's sound effects and the level's CD music, both taken from
  your own copy of the game.
- Start everything from a small launcher window, or from the command line.

The demo has its limits: it is the first level only. The original's other
levels, the map screen and saving are not part of it.

## What plays on the main branch

The released 0.5.0 above is the first level only. The main branch, after 0.5.0,
plays all of **section 0** of the original, which is three sub-levels, in order:

- **0.0**, **0.1** and **0.2**. `Exit` at the end of 0.0 and 0.1 hands over to the next
  sub-level (the hero walks in; lives, coins, helmets and weapon counts carry over).
- Every object placed in the three sub-levels is modelled: platforms, loose, falling and
  seesaw trees, the water and the fish platforms, the balloon, signs and the foreground
  strips, besides those of the first level. A realgame test counts each placement and
  finds none missing.
- The weapon wheel (`Tab`) and the one weapon section 0 can give (selection 4, from the
  pot in 0.2, five charges, used with `Q`) work.
- The lift at the end of 0.2 ends the section; the "End of demo" dialog follows.
- Not there: the map screen, any section after 0, saving.

Scripted runs show that each sub-level loads and runs, and that the chain
0.0 → 0.1 → 0.2 → lift works when the hero is placed at each stage. Nobody has yet
played a sub-level through against the original: the checklist is
[`docs/section-0-playtest.md`](docs/section-0-playtest.md).

## What you need

- **Your own copy of the original game**, as an install folder that contains
  `WORLDS/` and `SFX/`.
- **For music, your own disc image** (a `.cue` file with its `.bin`). Without
  one the game runs with sound effects only.

This project contains no game files, does not provide them and does not help
you get them. It does not bypass any copy protection. It reads your files in
place and never writes into your game folder.

## Download and run

Get the archive for your system from the
[Releases page](https://github.com/szymon-sicinski/lomax-modern/releases).

- **Windows (64-bit):** unzip `lomax-modern-0.5.0-windows-x64.zip`, open the
  folder and run `lomax-modern-launcher.exe`.
- **Linux (x86_64):** extract `lomax-modern-0.5.0-linux-x86_64.tar.gz`, then
  run `./lomax-modern-launcher` from the extracted folder.

In the launcher:

1. Choose your game folder (the one with `WORLDS/` and `SFX/`). Add your disc
   image if you want music.
2. Check the status lines under the folders. They say what was found: the
   install, the sound effects, the music and the SDL2 libraries.
3. Press **Play**.

### Run from source

For people with Python 3.10 or newer (no Python packages are needed):

```bash
git clone https://github.com/szymon-sicinski/lomax-modern.git
cd lomax-modern
python3 -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e .
lomax-modern launcher    # or: lomax-modern play "/path/to/Lomax" --section 0 --sublevel 0 --cd-image /path/to/Lomax.cue
```

From source, sound needs the SDL2 and SDL2_mixer libraries on your system
(Fedora: `sudo dnf install SDL2 SDL2_mixer`; Debian/Ubuntu:
`sudo apt install libsdl2-2.0-0 libsdl2-mixer-2.0-0`), and the launcher window
needs tkinter (`python3-tkinter` on Fedora, `python3-tk` on Debian/Ubuntu).

## Controls

| Action | Keys |
|---|---|
| Move | Left / Right arrows, or `A` / `D` |
| Jump | Space |
| Spin attack | Space again while in the air |
| Throw helmet | `E` (you need a helmet; the first level has one in a pot) |
| Run | Right Ctrl |
| Duck | Down arrow |
| Weapon wheel (select a weapon) | `Tab` — on the ground; Left/Right turn it, `Tab` again closes |
| Use the selected weapon | `Q` — the selected weapon's count must not be 0 (selection 4 makes a bubble hop; pick it with the wheel) |
| Drop the spare helmet | `S` (you need a spare: pick up a second helmet while wearing one; walk into the helmet that falls to wear it, or keep it as the spare) |
| Climb a rope | Up arrow, or `W` |
| Pause the music | `P` |
| Fullscreen | `F11` (or `play --fullscreen`) |
| Quit | Esc |

### Window and picture

The game window can be resized by dragging its edge. By default the picture is
scaled to the largest whole-number size that fits and centred, with bars around
it. `F11` switches fullscreen on and off.

| Option | What it does |
|---|---|
| `--scale auto\|N\|fit` | `auto` (default) re-fits the picture when you resize. `N` opens the window at N times the native resolution (and caps the size when you resize). `fit` opens at the whole-number fit with no bars. |
| `--fullscreen` | Start in fullscreen. |
| `--filter sharp` | Smooths the picture when the window is not a whole-number multiple of the native resolution. The default is `nearest`. |
| `--scanlines` | Darkens one output row per source row. Drawn only when the window is 3x the native resolution or larger; otherwise it prints one note and leaves the picture alone. |
| `--widescreen [16:9\|16:10\|N]` | Makes the view 426 pixels (16:9), 384 pixels (16:10) or N pixels wide (320 to 512, a multiple of 16). A wider window gets bars at the sides; it does not show more of the level. |

`--filter sharp`, `--scanlines` and `--widescreen` are off by default and are
refused with `--authentic`. The launcher has the same choices for the first
three: **Widescreen** (off, 16:9 or 16:10), **Fullscreen** and **Filter**
(nearest or sharp). Scanlines are a command-line option only (`play --scanlines`).
With the original look (authentic) selected, only Fullscreen is passed on.

`--keys original` (or the "original" key layout in the launcher) switches to
the retail layout: arrows to move, climb and duck, `W` to jump, and the same
keys for the rest.

Message boxes use the `shadow` look by default (the original look with
`--authentic`); `--textbox readable|spaced|plain|large|original` picks another.

## Settings

The launcher keeps its settings (game folder, disc image, key layout, sound,
music and its volume, picture profile, widescreen, fullscreen and filter, and
the level you start at)
in a small JSON file and remembers them
for next time. On Windows it is `%APPDATA%\lomax-modern\config.json`; on Linux
it is `~/.config/lomax-modern/config.json` (or under `$XDG_CONFIG_HOME`).
`launcher.log` sits next to it. Deleting the file resets everything. Command-line
options and the full list of settings are in [docs/usage.md](docs/usage.md).

To find the game folder it looks at its saved setting, then the `LOMAX_GAME_DIR`
variable, then `~/Games` and your home folder under `LOMAX`, `Lomax` and
`The Adventures of Lomax`, and on Windows the Steam and GOG library folders. The
report says which one matched. To change it, clear the variable or choose another
folder; the launcher never writes into the game folder. Deleting the config file
does not stop `LOMAX_GAME_DIR` from being found.

## Troubleshooting

| Problem | What to try |
|---|---|
| No sound | The launcher's status lines say why. Check that the game folder has `SFX/` and, from source, that SDL2_mixer is installed. |
| No music | Music needs your disc image. Pick the `.cue` file in the launcher, or set `LOMAX_CD_IMAGE`. Otherwise the game looks for a `.cue` in the game folder, its parent folder and a sibling folder named `Game files`. The `.bin` must sit where the `.cue` says. |
| The window does not open | Run `lomax-modern play "<game folder>" --section 0 --sublevel 0` in a terminal and read the message it prints. A folder without `WORLDS/` is refused. |
| Low frame rate | Add `--perf`. It prints timings once a second; paste them into a bug report. |
| A key does nothing | Add `--debug-input`. It prints every key it sees; paste those lines into a bug report. |
| The launcher says tkinter is missing | Install it (`python3-tkinter` or `python3-tk`), or skip the launcher and use `lomax-modern play`. The downloaded builds carry their own copy. |
| Windows SmartScreen or antivirus warns about the exe | The build is unsigned, so Windows does not know the publisher. Download only from this repository's Releases page. If you trust it, choose "More info", then "Run anyway". |

## Reporting bugs

Open an issue on GitHub. Press **Copy report** in the launcher, or run
`lomax-modern launcher --report`, and paste the text into the issue. It lists
what was found and your system, and holds no game data. Do not attach game
files, disc images or screenshots of the game.

## Licence and credits

The code and documentation are MIT licensed (see [LICENSE](LICENSE)). The
downloadable builds include SDL2 and SDL2_mixer (zlib licence), Python, Tcl/Tk
and PyInstaller; their notices are in
[THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). The game's own data, music
and artwork are not covered by this licence and belong to their owners.

Developer and research documentation starts at [docs/development.md](docs/development.md).
