# Lomax Modern

Lomax Modern is a fan recreation of *The Adventures of Lomax*, the 1996/97
platformer from Psygnosis for Windows 95, rebuilt as a new game engine that
reads your own copy of the original's data. It is an unofficial fan project,
not affiliated with or endorsed by the rights holders.

**Current version: 0.8.0.** Map sections 1 to 6 play: levels **0.0** to **5.1**,
14 levels in the worlds MEDIEVAL and VILLAGE, plus the five bonus levels.

| Map | Levels | World |
|---|---|---|
| LEVEL 1 | 0.0, 0.1, 0.2 | MEDIEVAL |
| LEVEL 2 | 1.0, 1.1, 1.2 | MEDIEVAL |
| LEVEL 3 | 2.0, 2.1 | VILLAGE |
| LEVEL 4 | 3.0, 3.1, 3.2 | MEDIEVAL |
| LEVEL 5 | 4.0 | VILLAGE |
| LEVEL 6 | 5.0, 5.1 | MEDIEVAL |

The game opens on the title screen, goes on to the level map and saves each
finished section automatically. It can be played with the keyboard or a game
controller, with vibration, in the original width or in widescreen, with the
original art or upscaled. It ends with an "End of demo" screen once the Airship
of level 5.1 is beaten: the other levels of the original are not part of it.

The maintainer has played through it on Linux with a PowerA 2.4 GHz wireless
controller and reports that the playtest checklists pass and that it holds a
steady 60 frames a second. The maintainer has also played all levels on Windows
with a controller, on a draft of the 0.8.0 build, and reports that it works.

## What this project adds to the original

This is an unofficial fan project, and you need your own copy of the game: none
of its files are included. The levels, the hero, his moves and weapons, the bonus
levels and the music are the original's work. The list below is only what this
project adds.

### Widescreen

See more of the level to the left and right: 16:9, 16:10 or a width of your own.
It is off until you turn it on (`--widescreen`, or **Widescreen** in the
launcher).

| ![The start of level 0.0 at the original width](docs/screenshots/original-view.png) | ![The same moment in widescreen](docs/screenshots/widescreen.png) |
|---|---|
| Original width (320 x 240) | 16:9 (426 x 240) |

### Smoother sprites: none, x2 or x4

The original art drawn at two or four times the detail with smoother edges. No
new colours and no new artwork. Choose it in the launcher or with
`--sprite-scale 2` or `4`. x4 can be slow on weaker machines.

| ![None](src/lomax_modern/assets/upscale-examples/none.png) | ![x2](src/lomax_modern/assets/upscale-examples/x2.png) | ![x4](src/lomax_modern/assets/upscale-examples/x4.png) |
|---|---|---|
| None | x2 | x4 |

These three are the same part of one scene of level 0.0, enlarged so that the
difference shows.

### A title menu

The title scene is the original's. The menu on it is new: **Continue**, **New
game** and **Quit**. More in [The title screen](#the-title-screen).

![The title screen with the menu open](docs/screenshots/title-menu.png)

### Choose your level on the map, with auto-save

The original only passes through the map and remembers progress with passwords.
Here you pick any section you have reached, and your progress is saved by itself
when you finish a section: no passwords to write down. More in
[The level map and the save](#the-level-map-and-the-save).

![The level map with LEVEL 2 chosen and the saved lives, lemmings and coins](docs/screenshots/level-map.png)

The picture uses a made-up save.

### A launcher

One window to choose your game folder and the options, with a check of what was
found.

<img src="docs/screenshots/launcher.png" alt="The launcher window" width="480">

### Also added

- **A modern window:** resize it, go fullscreen with `F11`, and choose sharp
  square pixels or a filter for odd window sizes; scanlines are a command-line
  option.
- **Game controllers:** a new button layout, and you can plug a
  controller in or out while playing. The original has some joystick code of its
  own; this is not a copy of it.
- **Vibration:** off, low, medium or high. We found none in the
  original.
- **Linux:** runs natively on Linux as well as on Windows.

The screenshots are made from the maintainer's own copy of the game by
`scripts/make_upscale_examples.py`.

## What you can do

- Play levels 0.0 to 5.1 with the keyboard or a controller: the `Exit` at the
  end of 0.0, 0.1, 1.0, 1.1, 2.0, 3.0, 3.1 and 5.0 leads to the next level, the
  lifts at the end of 0.2, 1.2, 2.1, 3.2 and 4.0 finish a section, and your
  lives, coins, helmets and weapon charges carry over.
- Choose a section on the level map and come back to it later: progress is saved
  automatically.
- Hear the original's sound effects and the CD music, both taken from your own
  copy of the game.
- Start everything from a small launcher window, or from the command line.

## What plays

- **Levels 0.0 to 5.1.** The hero walks into each level and the lift or `Exit`
  at its end leads on. Section 2 (2.0, 2.1) is in the VILLAGE
  world: the barrels, the boulders and the bridge portals; 2.1 is nine small
  rooms joined by bridges, with the lift in the last. Neighbouring islands are
  drawn in depth with the 3-D footbridge between them. The clock
  tower of 2.0 and the 3-D towers of 1.0 and 1.1 are drawn too; some of those
  topple when the hero comes past.
- **What is in the levels:** the moving, sinking and column platforms, the
  loose, falling and seesaw trees, the water (you can drown), the fish you can
  stand on, the bomber balloon with its bomb, the signs and the foreground
  strips, besides everything from the first level; and in section 1 the tilting
  rocks, the boot, the barrel and the blowfish, the swinging log, the spike
  strips and the bending flowers.
- **Weapons:** `Tab` opens the weapon wheel and `Q` uses the selected weapon.
  Pots give the bubble weapon (0.2, 1.1, 1.2 and 3.0) and a hook that pulls you
  to a platform or pole (3.0, 3.1 and 4.0).
- **Levels 3.0 to 5.1:** two tall levels with the hook weapon pots, the magic
  boxes that fire the hero like a cannon and the rising bubbles; 4.0, a tall
  village level with bridges that move you to another plane, swings, flowers and
  bomber balloons; 5.0, a tall level of cannon boxes and barrels; and 5.1, the
  Airship, which is hurt only by its own bombs coming back off a barrier.
- **Left out:** the original's passwords, its attract demos, the two credit lines
  and the recorded play of its title screen, and every level after 5.1 except the
  five bonus levels.

Many behaviours are read from the original's executable and have not been
compared with a recording of the original, so differences may remain. If you see
a difference, please report it (see "Reporting bugs" below).

## The title screen

`play` with no level option (and the launcher's **Play**) shows
the title screen first: the original's scene, drawn from your own install, with
the original's copyright line and `lomax-modern <version>` below it. It fades in from
black, the logo flies in after about 4 seconds (with the title music, if you have
a disc image) and the scene ends after about 12 seconds, with the hero landing.
He then idles, and the rest keeps moving, for as long as you stay; the camera
rests and no key moves him. The lemmings, the crate and the hero have their sounds,
from your own `SFX` files; the title's background ambience is not played.

- **Any key** skips to the hero's landing and opens the menu. If you press
  nothing, the menu opens when the scene ends. A key already held when the title
  appears does not count until you release it.
- **The menu:** **Continue** (only when there is a save), **New game** and
  **Quit**. Up and Down arrows move, Enter chooses. **Continue** opens the level
  map on your saved progress. **New game** asks "ERASE YOUR PROGRESS?" when
  there is a save (pick **YES** or **NO** with Up and Down, then Enter or Space;
  it starts on NO), then opens the map on
  LEVEL 1. **Quit** leaves at once and leaves the save alone.
- **Esc** asks "QUIT THE GAME?", answered the same way. Closing the window quits at once.
- A game controller works too (see [docs/usage.md](docs/usage.md)).
- The title comes back after the last section. Esc on the map does
  not return to it.
- `--no-title` (or the launcher's **Skip the title** box) opens the map at once.
  A direct level start (`--section`, the debug options) and `--unlock-map` never
  show the title.

The scene is not complete (the background ambience is missing); the design and
what differs from the original are in
[docs/roadmap/59-title-screen.md](docs/roadmap/59-title-screen.md).

## The level map and the save

`play` (and the launcher's **Play**) opens the level map after the title. LEFT and RIGHT (or
`A` and `D`) choose a section, LEVEL 1 to LEVEL 6, up to the furthest you have
reached; Enter or Space starts it. A panel shows your lives, lemmings and coins.

- **Saved when you finish a section**, automatically, and only then: quitting or
  returning to the map in the middle of a section loses that section's progress.
- What is saved: lives, coins, lemmings, helmets, weapons and the furthest
  section reached. A replayed section starts with what you hold now, and
  finishing it saves what you end with.
- One file, `save.json`, in your per-user data folder, never in the game folder
  (paths in [docs/usage.md](docs/usage.md)).
- Start over with `play <game folder> --new-game` or the launcher's **Start
  over**: both reset the save and then show the title without **Continue**. A
  direct level start (`--section` and the debug options) never reads or writes
  the save.

**Bonus levels.** Every 50 lemmings you free
earn one: a timed level of 54 seconds, with things to collect and nothing that
hurts, played when the section ends and before the map. There are five and they
come in turn. To try one alone, `play <game folder> --bonus N` (N from 1 to 5),
which leaves your save alone.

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

- **Windows (64-bit):** unzip `lomax-modern-0.8.0-windows-x64.zip`, open the
  folder and run `lomax-modern-launcher.exe`.
- **Linux (x86_64):** extract `lomax-modern-0.8.0-linux-x86_64.tar.gz`, then
  run `./lomax-modern-launcher` from the extracted folder.

In the launcher:

1. Choose your game folder (the one with `WORLDS/` and `SFX/`). Add your disc
   image if you want music.
2. Check the status lines under the folders. They say what was found: the
   install, the sound effects, the music and the SDL2 libraries.
3. Press **Play**. The game opens on the title screen, then the level map, and
   saves your progress.
   **Start over** resets the save after asking.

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

A game controller has its own layout (A jumps, X throws the helmet, B uses the
weapon, Start asks to leave); the full table is in
[docs/usage.md](docs/usage.md#game-controllers).

| Action | Keys |
|---|---|
| Move | Left / Right arrows, or `A` / `D` |
| Jump | Space |
| Spin attack | Space again while in the air |
| Throw helmet | `E` (you need a helmet; pots in the levels give them) |
| Run | Right Ctrl |
| Duck | Down arrow |
| Weapon wheel (select a weapon) | `Tab` — on the ground; Left/Right turn it, `Tab` again closes |
| Use the selected weapon | `Q` — the selected weapon's count must not be 0 (the bubble weapon from the pot in 0.2: pick it with the wheel; it makes a bubble you can hop on) |
| Drop the spare helmet | `S` (you need a spare: pick up a second helmet while wearing one; walk into the helmet that falls to wear it, or keep it as the spare) |
| Climb a rope | Up arrow, or `W` |
| Pause the music | `P` |
| Fullscreen | `F11` (or `play --fullscreen`) |
| Back to the map / quit | `Esc`, then `Enter` or `Y` to confirm (`Esc` or `N` cancels); closing the window quits at once, without asking |
| Title screen | any key opens the menu; Up / Down arrows move, `Enter` chooses, `Esc` asks to quit |

### Window and picture

The game window can be resized by dragging its edge. By default the picture is
scaled to the largest whole-number size that fits and centred, with bars around
it. `F11` switches fullscreen on and off. In fullscreen the picture grows to fill
as much of the screen as its shape allows: a widescreen view fills a 16:9 screen,
and the 4:3 view has bars at the sides only.

| Option | What it does |
|---|---|
| `--scale auto\|N\|fit` | `auto` (default) re-fits the picture when you resize. `N` opens the window at N times the native resolution (and caps the size when you resize). `fit` opens at the whole-number fit with no bars. |
| `--fullscreen` | Start in fullscreen. |
| `--integer-scale` | In fullscreen, keep the largest whole-number size (with a border) instead of filling the screen. Not with `--filter sharp`. |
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
music and its volume, picture profile, widescreen, fullscreen and filter, "Skip
the title", and the level picked for "Debug: start at a level")
in a small JSON file and remembers them
for next time. On Windows it is `%APPDATA%\lomax-modern\config.json`; on Linux
it is `~/.config/lomax-modern/config.json` (or under `$XDG_CONFIG_HOME`).
Deleting the file resets everything. Logs are kept apart, in the log folder the
launcher shows (**Open log folder**). Command-line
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

## How this project is made

The code is written by AI: Claude, by Anthropic, working as coding agents. The
maintainer manages the project and decides what is built, and plays and tests
the game by hand against the original, reporting what differs. The original
game's rules are read from the maintainer's own copy of its executable; no game
files are included in this project. Automated tests run on every change, and an
AI reviewer reads every change before it is merged.

## Licence and credits

The code and documentation are MIT licensed (see [LICENSE](LICENSE)). The
downloadable builds include SDL2 and SDL2_mixer (zlib licence), Python, Tcl/Tk
and PyInstaller; their notices are in
[THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). The game's own data, music
and artwork are not covered by this licence and belong to their owners.

Developer and research documentation starts at [docs/development.md](docs/development.md).
