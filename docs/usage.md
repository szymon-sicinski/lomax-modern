# Usage reference

Command-line material for people who run the tools from a checkout or a wheel. The short end-user guide is the [README](../README.md); the long walkthrough of `present` is [`runbook.md`](runbook.md); development setup is in [`development.md`](development.md).

## Requirements for the command line

- **Python 3.10 or newer** — the package has no Python dependencies.
- **Your own copy of the game, already unpacked** into a folder. The engine reads
  that folder and writes nothing into it. It never executes `LOMAX.EXE`.
- A C compiler only if you want to build the native renderer
  (`make -C native`); the Python package does not need one.

This project ships **no game data** and contains no ISO handling. The only disc
image it reads is your own cue/bin, for the CD-audio tracks (see **Music** below).

## Install

Three ways, in increasing order of commitment.

**1. Editable install (recommended while testing):**

```bash
git clone https://github.com/szymon-sicinski/lomax-modern.git
cd lomax-modern
python3 -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e .
lomax-modern --version          # -> lomax-modern 0.8.0
```

**2. Build and install the wheel:**

```bash
pip wheel . -w dist/
pip install dist/lomax_modern-0.8.0-py3-none-any.whl
```

The wheel filename carries the plain version `0.8.0`; `lomax-modern --version`
prints the same string.

**3. No install at all** — run it from the checkout:

```bash
PYTHONPATH=src python3 -m lomax_modern --version
```

`lomax-modern` and `python -m lomax_modern` are the same program; the examples
below use the short form.

## What you must supply

The engine takes **one path: an unpacked game directory** in the retail layout.
It refuses anything else with a file-by-file manifest instead of a traceback.

| Entry | Required | Read by the engine? |
|---|---|---|
| `LOMAX.EXE` | **yes** — presence only | **never** (a layout marker, never executed) |
| `WORLDS/` with ≥ 1 `*.WLD` | **yes** | **yes — the only folder the simulation and graphics need** |
| `SFX/` (67 WAVs) | expected | `play`: sound effects |
| `AMBIENT/` (12 loops) | expected | not yet (M6) |
| `JINGLES/` (3 stingers) | expected | `play`: `LEVELEND`, `GAMEOVER` |
| `DEMOS/` (14 recordings) | expected | no |
| `GAME.TXT` | expected | no (`measure` reads it as a diagnostic) |

"Expected" means the run reports an incomplete copy and continues; "required"
means the run refuses the path.

**Leniency differs per command, and it is the usual source of confusion.**
`present` matches names case-insensitively and resolves a retail root nested one
level down (`slot/LOMAX/WORLDS/...`). `doctor` matches the retail names exactly
and prints `MISSING` rows for anything else. `measure` finds `*.WLD` in either
case at any depth, but its folder probes (`SFX/`, `AMBIENT/`, `JINGLES/`,
`DEMOS/`, `GAME.TXT`) are root-exact — a lowercased `sfx/` reports `SFX: 0
files` while the worlds are still listed. `slice` expects `WORLDS/VILLAGE.WLD`
literally and stops with `error: no world file at …`. If `doctor` disagrees with
`present`, believe `present`.

## Launch it (command line)

**Step 1 — check the folder before running anything.** `doctor` is read-only and
prints presence, counts, sizes and a hash; never file contents:

```bash
lomax-modern doctor "/path/to/Lomax"
```

Expect `verdict: looks like a complete PC install`. If entries are missing, it
names them. (`present` is stricter about what it will accept, and prints its own manifest —
`verdict: complete unpacked install (retail layout)` — before it renders.)

**Step 2 — present a frame.**

```bash
# Modern defaults: 1920x1080 surface, epx-aa filter, largest integer scale
lomax-modern present "/path/to/Lomax" --frame /tmp/lomax-modern.png

# Authentic: native 320x240, nearest-neighbour, no invented smoothing
lomax-modern present "/path/to/Lomax" --authentic --frame /tmp/lomax-native.png

# One PNG per 60 Hz tick: frame_0000.png ... (the numbering
# `ffmpeg -i frame_%04d.png` expects); --out is created and must be outside
# the game folder
lomax-modern present "/path/to/Lomax" --authentic --surface 640x480 \
    --frames 300 --out /tmp/lomax-frames

# Fold that directory into one looping animated GIF (standard library only;
# --fps sets the delay, --max-frames samples evenly)
lomax-modern gif /tmp/lomax-frames --out /tmp/lomax-demo.gif --fps 30
```

You get a summary on stdout — excerpted below; `present` first prints the install
manifest, the config path and the world it picked — and a PNG where you asked for it:

```
engine: 300 ticks at 60 Hz (fixed by the engine core), 300 frames, exit reached: no
profile: modern (authentic toggle: off)
filter: epx-aa (runtime switch: --filter nearest|epx-aa)
source: 320x240 (engine frame)
surface: 1920x1080
scale: 4x (auto: largest integer fit)
content: 1280x960 at +320+60; pads left 320, right 320, top 60, bottom 60
frame: /tmp/lomax-modern.png (1920x1080)
```

The pads are the letterbox: 4× of 320×240 is 1280×960, centred in 1920×1080.

**Choosing a world.** `--world WEST` selects a world stem from `WORLDS/`;
`--playfield N` picks which map plane is treated as the playable grid;
`--ticks N` sets how long the headless engine runs (300 = 5 s at 60 Hz).

**The title screen.** `lomax-modern play "<install>"` with no level option opens the title screen
first, with `--authentic` too. It is the original's scene, read from your install's `TITLE.WLD` and
`MAIN.WLD`, plus the bottom line `lomax-modern <version>`. Its script ends at tick 745 (about 12 s),
when the hero has landed; after that the camera rests and whatever moves goes on moving, behind the
menu and the questions: the hero idles (no input moves him), and birds, insects, water and the crate
keep their loops ([roadmap 59 §15](roadmap/59-title-screen.md#15-the-loops-go-on-after-the-landing-and-the-bottom-line-2026-12-29)). The
two credit lines and their comet, the star bursts at the crate, the scene's sounds and the recorded
play that follows in the original are not there
([roadmap 59 §12](roadmap/59-title-screen.md#12-new-questions-the-answers-raise)). The timing comes
from `LOMAX.EXE` ([`file-formats.md`](file-formats.md) §2.70); by eye and ear it is not checked [H].

- Any key except `Esc` and `F11` skips to the hero's landing and opens the menu; that press does
  nothing else. Unpressed, the menu opens when the scene ends. A key held since before the title
  does not count until it is released.
- Menu: **Continue** (only with a save; the cursor starts on it), **New game**, **Quit**. Up/Down
  arrows move (they stop at the ends), Enter or keypad Enter chooses. `W`/`S` and Space do not. The
  menu makes no sound.
- **Continue** opens the map on the saved progress. **New game** with a save asks *Erase your
  progress?*; yes resets the save and opens the map on LEVEL 1, no returns to the menu. Without a
  save it asks nothing and writes nothing. **Quit** leaves at once.
- `Esc`, on the scene or in the menu, asks *Quit the game?*; the
  scene stands still meanwhile if it is asked before the landing. Closing the window quits at once.
- The current choice is in yellow text, the others in white; there is no hand cursor.
- Both questions show **YES** and **NO** and start on **NO**. Up/Down move, `Enter`, keypad Enter
  or `Space` take the yellow entry, `Esc` means no. `Y` and `N` do nothing on the title.
- The picture fades in from black and fades out over 64 ticks after **Continue** or **New game**.
- With `--widescreen` the view is wider, as in a level: more of the title's own world shows on
  both sides, never stretched or cropped. The logo, the copyright line, the prompt, the menu and
  the bottom line stay in the middle. Lemmings come in and leave further out, so none appears
  or vanishes on screen [H].
- The title comes back after the end-of-demo dialog (also with `--no-end-dialog`); **Continue**
  then opens the map on the last section. A game over or `Esc` on the map never returns to it.
- No title: `--no-title` (the map opens at once), `--unlock-map`, and every direct level start (the
  debug override below). An install whose title cannot be read prints one `note: no title screen`
  line and opens the map.

**The level map and the save.** After the title, `play` opens the level map.
LEFT/RIGHT (or `A`/`D`; arrows only with `--keys original`) choose a section, Enter or
Space starts it, Esc quits after a confirmation. A finished section is saved automatically and
leads back to the map on the next one; after a game over the map is on the same section, which
restarts with the saved equipment and the lives topped up. Nothing is saved in the middle of a
section. After the last section the end-of-demo dialog leads back to the map.

**Bonus levels.** Freeing 50 lemmings makes a bonus level wait; it is played when the section ends,
before the map (at the last section also before the end-of-demo dialog). The five bonus levels come
in order and then start again. The game is saved before the bonus, with it already counted as
played, and again when it ends, so quitting inside forfeits only that bonus. A game over loses a
waiting bonus. Esc inside a bonus level asks the same *Return to the map?* as in a section:
confirming opens the map, the bonus counts as played and what was collected inside is not saved (at
the last section without the end-of-demo dialog). Closing the window quits. A direct level start
(the debug override below) has no bonus levels.

**Leaving (Esc).** Inside an unfinished section Esc asks *Return to the map?*; on the map it asks
*Quit the game?*. `Enter` or `Y` confirms, `Esc` or `N` cancels, every other key is ignored (the
pad's buttons are under [Game controllers](#game-controllers)). The
level or the map stands still while the question is open (the music plays on; `P` still pauses it),
and after a cancel it goes on exactly where it was. Returning to the map drops the unfinished
section's progress and saves nothing. **Closing the window always quits at once, without a
question.** `--authentic` shows the same dialog (the original has no map to return to). A direct
level start (the debug override below) has no question: Esc quits at once, as before.

The save is one JSON file, never in the game folder: `%LOCALAPPDATA%\lomax-modern\save.json`
(Windows), `~/Library/Application Support/lomax-modern/save.json` (macOS),
`$XDG_DATA_HOME/lomax-modern/save.json` or `~/.local/share/lomax-modern/save.json` (Linux). A
damaged file is renamed aside and a new game starts. `play --new-game` resets the save before the
title opens, without asking; that title has no **Continue**.

**Save format version 2.** The file has a `version` number and these fields: `lives`, `coins`,
`freed_lemmings`, `helmet`, `spare_helmet`, `weapon_select`, `weapon_counts`, `furthest_section` and
`bonus_cursor` (0 to 4, the next bonus level; values out of range are clamped, as for the other
numbers). A version-1 save is still read, with `bonus_cursor` 0; reading it leaves the file as it is,
and the next save writes version 2. A release that only knows version 1 cannot read a version-2 file:
it renames it aside as written by a newer version and starts a new game.

**Debug override.** `--bonus`, `--section`, `--sublevel`, `--modelled-through`, `--skip-entry`,
`--world`, `--playfield` and every `--debug-*` option start a level directly, without the title or
the map:
levels flow on by themselves as before and the save is neither read nor written. `--new-game` is
refused with them. An install whose section table or `MAP.WLD` cannot be found also starts
directly, with a note. The launcher's **Play** button uses the map; its **Debug: start at a level**
control passes `--section` (or `--bonus`), so it uses this path.

**Bonus level (debug).** `play --bonus N` (N from 1 to 5) plays that bonus level alone, with a new
game's equipment. The run ends when the level does (lift, time up, pit or game over); Esc or closing
the window quits at once. It cannot be combined with `--section`, `--sublevel`, `--world`,
`--playfield`, `--new-game` or `--unlock-map`. The launcher's level list has a **Bonus level N** row
for each. The hand-play checklist is [`bonus-playtest.md`](bonus-playtest.md).

**Unlock the full map (debug).** `play --unlock-map` opens the map with every section the build
models (up to 5.1, so all six) selectable; it starts on the last one. The save is read for the
carried equipment (no save: a new game's) and is **never written**: finishing a section does not
raise the furthest-reached mark, what you collect is carried only until you close the game, and a
damaged save file is left where it is. The four `--debug-*` options below may be added; they then
apply inside the map's levels and do not skip the map. It is refused with `--authentic`,
`--new-game` and the other direct level starts. An install without a level map ignores it with a
note. The launcher's checkbox is **Unlock full map (save not written)**.

**Controls.** `lomax-modern play "<install>"` opens the same window as `window`
and reads the keyboard every tick (it prints the active controls at start):

| Action | Keys |
|---|---|
| Move | ← / → or `A` / `D` |
| Jump | Space (original layout: `W`) |
| Spin | jump again in the air |
| Throw helmet | `E` — needs a worn helmet (in L1 from a `Pots` pot) |
| Run | Right Ctrl |
| Duck | ↓ |
| Weapon wheel | `Tab` — opens the weapon-select ring on the ground (the game freezes); Left/Right turn it, `Tab` again closes; Space stays jump |
| Drop the spare helmet | `S` — needs a spare (a second helmet picked up while one is worn); it falls from the middle of the HUD frame and you take it again by touching it |
| Climb rope | ↑ or `W` |
| Fullscreen | `F11` (or start with `play --fullscreen`) |
| Quit | Esc (asks first when the game was opened on the map), or close the window (at once) |

The `play` window is resizable. `--scale auto|N|fit` sets its size: `auto`
(default) opens at the profile surface and re-fits on resize; `N` opens at N times
the source size, which then caps the size when you resize; `fit` opens at the
integer-fit content size with no bars. `F11` or `--fullscreen` uses the desktop
fullscreen.

In fullscreen the picture is as large as the screen allows, whether or not that is a whole
multiple of the source: the frame is scaled by a whole number and then stretched once with
a linear filter (the `--filter sharp` method), so it stays crisp. A 16:9 view
(`--widescreen`) fills a 16:9 screen with no border, and 320x240 on a 16:9 screen has bars
at the sides only. (426x240 is not exactly 16:9; an edge left over of 0.5 % of the screen
or less is stretched away.) `--integer-scale` keeps the largest whole-number scale
instead, with a black border where it does not reach; it cannot be combined with
`--filter sharp`. `--authentic` always keeps the whole-number scale, and so does
`--scanlines` with the default `nearest` filter. `--scale N` still caps the size.

On Windows the game is DPI aware: it sees the screen's real pixels, so Windows display
scaling (125 %, 150 %) does not stretch or blur it. `--scale N` therefore means N screen
pixels per source pixel, a smaller window than before on a scaled display.

`play --filter sharp` smooths non-integer window fits (sharp-bilinear: integer
prescale, then a linear pass) and keeps the dither; it cannot be combined with
`--authentic`. Default is `nearest`.

`play --scanlines` adds a scanline overlay: the last of each source pixel's output
rows is darkened. It only draws at an integer window scale of 3x or more; at any
other size (for example `--filter sharp` at 4.5x) it prints one `play:` note on
stderr and leaves the picture alone. Off by default; not with `--authentic`.

`play --widescreen [16:9|16:10|N]` widens the view to 426, 384 or N pixels (320..512, a
multiple of 16). A wider window pillarboxes; it never shows more world. Off by default; not
with `--authentic`.

`play --sprite-scale none|2|4` composes the frame at 2x or 4x the resolution: the simulation is
unchanged, the art is smoothed with EPX (`4` applies EPX twice) and the window source becomes
640x480 (`2`) or 1280x960 (`4`), or that times the widescreen width. Default `none`; not with
`--authentic`. `4` costs about 2.5x the draw time of `2` in pure Python and may not reach 60 fps
on a given machine: it prints `sprite scale 4 may not reach 60 fps on this machine` on stderr;
check with `--perf`. The tile plane and the backdrop layers are drawn once per level and only the
camera window is copied each frame (same picture; measured about 20 % less frame time at `4` and 30 % at `2`).
At `2` and `4` a late frame no longer slows the game: when the 60 Hz
schedule is a whole tick or more behind after a frame, `play` runs up to 2 extra ticks without
drawing them (the original does the same, up to 5 ticks per drawn frame), so the picture drops
and the speed does not. An extra tick repeats the keys held at the last poll; a one-tick key
press is applied once, not repeated. Measured on `--sprite-scale 4 --widescreen`, level 0.0,
first 10 s: ticks per second `31, 33, 61, 60, 60, 59, 58, 60, 56, 60` before and
`57, 63, 60, 60, 60, 60, 60, 60, 60, 60` after, with draws per second `31, 59, 60, 60, 60, 60,
60, 58, 60, 60` after (the first second draws about 31 pictures). At `none` and with
`--authentic` nothing changed: one tick and one draw per frame, so a slow frame still slows the
game. `--perf` shows `ticks` and `tps` next to `frames` at `2` and `4`.
At `4` the source is 1280x960, so on a 1920x1080 display the window is 1x
letterboxed (fullscreen and `--filter sharp` stretch it to 1.125x), and `--scanlines` needs a window of 3x the
source (3840x2880), so it is refused there with a note.

**Debug options (for testing).** Four `play` flags are for hand-testing without replaying; all
are off by default and none is part of the faithful game: `--debug-lives` (a death still
plays and respawns but the lives count never drops, so there is no game over),
`--debug-helmet` (every level start, the first load, each respawn and each sub-level entry, begins with the
helmet worn), `--debug-spare` (the same with a spare helmet; `S` drops it) and `--debug-weapons`
(every weapon the engine models is in the inventory, the first one selected; today that is the
six counts the HUD can show, each set to 99 — the weapons themselves arrive with their own
cards). A run with any of them says so: the window title ends in `[DEBUG: lives helmet ...]`,
`play` prints one `debug:` line on stderr, and `slice` prints a `debug:` line in its report.
With `--unlock-map` the title says `unlock-map` too. They are refused with `--authentic`, and `slice --input` (a witness replay) refuses them. The
launcher has the same four as checkboxes under **Debug (for testing)** (modern profile only);
the saved keys `debug_lives`, `debug_helmet`, `debug_spare`, `debug_weapons` and `unlock_map`
(the **Unlock full map** checkbox) are written only when on, and `launcher --report` has a `Debug:` line.

`--keys original` switches to the retail layout: arrows only to move, climb and
duck, `W` to jump, `E` to throw, `S` to drop the spare helmet, Right Ctrl to run. It runs until you press Esc or close the window (it stays
open after game over or level complete, printing `press Esc to quit`);
`--seconds N` is an optional cap for headless runs (see the runbook, §5). `present`, `slice` and
`window` stay scripted — they run the engine's built-in walk-right input and
never read the keyboard. Rebinding does not exist.

A game controller works in both layouts, next to the keyboard: see
[Game controllers](#game-controllers). The controls line printed at start names
the keys only.

If a key does nothing, run `play ... --debug-input` and send the lines it prints
(key names, scancodes, `input:` and `throw:` lines).

**An unpacked install has no music.** The PC soundtrack was CD audio on the disc.
Nothing is bundled, downloaded or extracted. `play` plays the sound effects (see
**Sound** below) and, with your disc image, the level's CD track (see **Music**);
every other command is silent.

### Game controllers

`play` takes a game controller next to the keyboard. It needs SDL2 only, the same
library the window uses, and no setup in the game: SDL decides which devices are
game controllers and maps them to one Xbox-shaped layout. `present`, `slice` and
`window` do not read a controller. It is covered by tests with scripted and
virtual SDL events ([`development.md`](development.md#testing-controllers)); the
real controller it has been played with is the maintainer's PowerA 2.4 GHz
wireless pad, on Linux. The layout is a modern addition, not the original's
joystick handling. The hand-play checklist for a real pad is
[`controller-playtest.md`](controller-playtest.md).

#### Layout

One fixed layout, the same with `--keys default` and `--keys original`. There is
no rebinding.

| Action | Xbox name (PlayStation) |
|---|---|
| Move left / right | Left stick or D-pad |
| Climb a rope / duck | Left stick or D-pad up / down |
| Jump, and SPIN in the air | A (Cross) |
| Throw helmet | X (Square) |
| Use the selected weapon | B (Circle) |
| Drop the spare helmet | Y (Triangle) |
| Weapon wheel | LB (L1): press to open, left/right to turn, press again to close; A (Cross) or B (Circle) close it too |
| Run | RT (R2) or RB (R1), held |
| Esc (leave, with the question) | Start / Menu / Options |
| Pause the music | right stick click (R3) |
| Fullscreen | keyboard only (`F11`) |

Back (View, Share) does nothing inside a level. The stick is digital, as the keys
are: a direction starts at 40 % of its travel and ends below 30 %; the right
trigger starts at 50 % and ends below 35 %. Holding left and right (or up and
down) at once, for example on stick and D-pad, is neutral.

#### Map, questions and title

- **Map:** D-pad or stick moves one step per push; A starts the level; Start asks
  *Quit the game?*. Back does nothing.
- ***Return to the map?* / *Quit the game?*** (in a level and on the map)**:** A is yes; B, Back
  or Start is no, so pressing Start twice closes the question and loses nothing. The
  press that opened the question does not answer it.
  While a pad was the last device used, the two key lines name its buttons
  (CROSS and CIRCLE on a PlayStation pad, A and B on every other one); a key press
  brings the keyboard's words back.
- **End-of-demo dialog:** any pad button closes it, like any key.
- **Title screen:** any pad button (stick and right trigger too) is "any key",
  D-pad or stick up/down moves in the menu, A or Start selects, Back is Esc, and B
  is Esc in the menu only. In the title's two questions D-pad or stick up/down
  moves between YES and NO, A or Start takes the yellow one, B or Back is no.
  What a pad already holds when it arrives counts only
  after it is released.

#### Plugging, unplugging, sleep

A controller can come and go on the title, the map, in a level or in a bonus
level; no restart is needed. Unplugging it, pulling a 2.4 GHz receiver or a pad
going to sleep releases everything that pad held, when SDL reports the device as
removed: Lomax stands still, the game does not pause, the keyboard keeps working
and an open question stays open. When the pad comes back it starts clean. Several
pads work at once (their inputs are merged); unplugging one releases only its own.
Losing the window focus, or opening or closing a question, also releases what the
pads hold.

**Limit.** A pad that goes silent *without* SDL reporting it removed keeps its
buttons held until the window loses focus or a question opens (Esc on the
keyboard). Whether a real receiver or a sleeping pad can do this is not known.

#### Vibration

**Pad input works without vibration.** `play --rumble off|low|medium|high` sets
the strength (default `medium`; `low`, `medium` and `high` are 40 %, 70 % and
100 % of the built-in table). It vibrates the pad used last, only in levels and
bonus levels: hurt, death, explosions, rolling rocks, falling trees, hard landings, stomps, the
Magic box shot, jump pads, the hook, the Airship, level complete, game over, extra
life and bonus, the last 10 seconds of a timer, low air and drowning. Which of
these you can reach depends on the levels you play. The title, the map and the
questions never vibrate, and vibration stops on focus loss, on a question, on
unplug and on leaving the level. The music pause (`P` or R3) stops it too, but only
while music is playing. `off` makes no vibration call at all.

A pad that reports no vibration, or whose SDL cannot say (older than 2.0.18),
plays without it. When no connected pad reports vibration, `play` prints once:
`rumble: this controller reports no vibration; playing without it`.

`--authentic` allows the controller but has vibration off; `--authentic --rumble`
with any value other than `off` is refused. The level's and map's questions name the pad's buttons
under `--authentic` too. `play` run by hand does not read the launcher's saved
choice: it uses `medium` unless you pass `--rumble`.

In the launcher the **Vibration** row (off / low / medium / high) is saved as
`rumble` under `launcher` (written only when not `medium`) and passed as
`play --rumble`. **Test vibration** plays the Magic box pattern once at the chosen
strength and says what happened. Both are greyed out in the authentic profile, and
the button also while the game runs.

#### If the controller is not seen or does not vibrate

`lomax-modern doctor "<install>"` prints one line per controller SDL sees, for
example `controller: <name>  type: xbox  rumble: yes` (type `xbox`, `ps`, `switch`
or `unknown`; rumble `yes`, `no` or `unknown`), with a hint when rumble is not
`yes`, or `no controller seen`.

On Linux, a missing permission is a possible cause (untested here): check your
distribution's udev rules or its `steam-devices` package. A pad may also have no
motors. For a pad SDL does not recognise as a game controller, SDL's own
`SDL_GAMECONTROLLERCONFIG` variable can supply a mapping (not tried with this
project); no controller database is bundled.

### Sound

`play` plays the game's **sound effects** from *your* install's `SFX/*.WAV`
through SDL2_mixer (a system library loaded with ctypes, like SDL2; no Python
dependency). Each file is opened read-only the first time its sound is needed,
then kept in memory. No WAV is bundled, copied or written anywhere.

- **What plays:** the effects the engine models (jump, landing, duck, tumble,
  spin, helmet throw/catch and its hum, hurt, death, stomp, enemy hops and
  defeat, pots, coins, extra life, helmet pickup, moneybag, jumppad, rope climb,
  the level entry, the wizard, checkpoints), with the original's volume, distance
  falloff and pan rules ([`file-formats.md`](file-formats.md) §2.21).
- **Jingles:** `JINGLES/LEVELEND.WAV` at the `Finish` banner (not yet built; an `Exit` plays no jingle, S0-02 §2.38) and `GAMEOVER.WAV` on game
  over (the Q68 correction, [`file-formats.md`](file-formats.md) §2.34.f). `WORLDEND` is not played:
  the engine has no world-end event.
- **What does not:** no ambience (music is separate, below). There are no
  footsteps: the original requests none.
- `--no-sound` plays silently. `--4channels` mixes at most 4 voices instead of 8
  (the original's `4Channels` option).
- `--no-end-dialog` skips the end-of-demo dialog (shown 2 s after the level is completed; any key closes it) and keeps the old behaviour of running on until Esc.
- Unverified parts, marked `[H]` in `play --help`: the pan law and the volume
  curve (both linear), and what happens to voices beyond the 8/4 limit (here
  they play muted).
- If SDL2_mixer is missing, the audio device cannot open or there is no `SFX`
  folder, `play` prints one `sound: disabled (...)` line and carries on silently.
  A file that is not mono 22,050 Hz 16-bit PCM is skipped with one warning.
- Headless/CI: `SDL_AUDIODRIVER=dummy` (with `SDL_VIDEODRIVER=dummy`).

### Music

Music comes from **your own** `Lomax.cue`/`.bin` disc image (the CD-audio tracks,
02–26). It is never distributed or bundled, and the image is only read.

```bash
lomax-modern cdinfo --cd-image /path/to/Lomax.cue          # list the tracks
lomax-modern cdinfo --levels --game-dir "/path/to/Lomax"   # level -> track table
lomax-modern play "/path/to/Lomax" --section 0 --sublevel 0 --cd-image /path/to/Lomax.cue
```

- **Default: on** when a disc image is found. `play` loops the track named by the
  level's own `Music` placement; dying does not restart it.
- `--no-music` turns it off (no disc lookup). `--music-track N` forces one track
  instead of the level's. `--music-volume 0..128` (default 128).
- The music ducks under the jingles. `P` and losing window focus pause the **music
  only** (the game keeps running) and resume from the same position.
- In a bonus level the music also pauses while the weapon wheel is open.
- The title screen is silent for 240 ticks (about 4 s), then loops disc track 21 (cue 20) and stops
  it when you leave the title ([`music.md`](music.md)).
- Not implemented: the credits, the ending's music (cue 21), the attract demos, the continue screen.
- Without `--cd-image`, `$LOMAX_CD_IMAGE` is used, then `*.cue` in the game
  folder, its parent or a sibling folder `Game files`.
- The mixer runs at 44,100 Hz stereo; the 22,050 Hz effects are resampled once
  when first loaded ([`docs/music.md`](music.md)).
- A problem (no image, missing `.bin`, not an audio track, no SDL2_mixer) prints
  one `music: disabled (...)` line and the game carries on.

**The three-minute demo.** [`docs/demo.md`](demo.md) is the alpha's whole
capability in seven commands with the output they really printed, and
[`examples/demo.sh`](../examples/demo.sh) runs the same seven in order against
*your* copy — `bash examples/demo.sh "<install>"` — stopping at the first
failure and writing only to `./demo-out`.

## Recording a level

`play --record-tape` writes one file per level attempt (the keys you held on each tick, no
game data) to a per-user recordings folder and shows `REC` in the bottom right corner. It
is off by default. Listing, replaying and committing recordings:
[recordings.md](recordings.md).

## Performance

If `play` is slow or stutters, measure it. The `fps=` in the window title covers
the last interval only; the mean of the whole run is in the final `play:` line.

```sh
lomax-modern play "$LOMAX_GAME_DIR" --section 0 --sublevel 0 --perf
lomax-modern play "$LOMAX_GAME_DIR" --section 0 --sublevel 0 --perf-out /tmp/play.prof --perf-seconds 20
python3 scripts/bench_play.py "$LOMAX_GAME_DIR" --ticks 600   # headless, from a checkout
```

- `--perf` prints one `perf:` line per second on stderr: mean ms per frame for each
  phase, then p99 and max. `pace` is the sleep and is not part of `frame`. SDL
  scales inside `flip`, so there is no separate scale time.
- `--perf-out FILE` also profiles the first `--perf-seconds` (default 20) into `FILE`
  and `FILE.txt`. The profiler slows the game, so compare timings from a run
  without it. Neither file may be inside the game folder.
- `bench_play.py` prints a per-phase table and the cost of the first 120 frames
  (`--json FILE` saves it). It runs without audio or pacing. `--sprite-scale none|2|4` and
  `--widescreen W` (16:9, 16:10 or a width) set the frame size as in `play`.

For a report, send the `perf:` lines, `FILE` and `FILE.txt`. They hold timings and
Python function names, no game data.

The frame-rate gate runs every level at 320 and 426 px, each with sprite upscaling
off and 2x, and prints PASS or FAIL per cell (mean at most 14 ms, p99 at most
20 ms; `--max-mean-ms` and `--max-p99-ms` change the limits, `--levels 1.0,3.2`
picks levels):

```sh
python3 scripts/bench_play.py "$LOMAX_GAME_DIR" --matrix --ticks 900 --json gate.json
```

It exits 1 when a cell does not pass. The last recorded run is in
[`research/data/bench-play-baseline.md`](research/data/bench-play-baseline.md).

## Configure it

Configuration is a **versioned JSON file**, created on first run, kept **outside
your game folder**.

### Where the file lives

| Platform | Path |
|---|---|
| Linux / BSD | `$XDG_CONFIG_HOME/lomax-modern/config.json` (default `~/.config/lomax-modern/config.json`) |
| macOS | `~/Library/Application Support/lomax-modern/config.json` (path implemented, untested) |
| Windows | `%APPDATA%\lomax-modern\config.json` |
| Any | `$LOMAX_CONFIG=/path/to/file.json` wins outright |
| Any | `--config /path/to/file.json` for one run |

### What is in it

```json
{
  "version": 1,
  "modern": true,
  "filter": "epx-aa",
  "surface": [1920, 1080],
  "scale": null
}
```

| Key | Values | Meaning |
|---|---|---|
| `version` | `1` | Schema version. A file written by a newer build is **refused**, not silently misinterpreted. |
| `modern` | `true` / `false` | Profile. `true` = modern defaults; `false` = authentic 320×240 + nearest. |
| `filter` | `"nearest"` / `"epx-aa"` | Pixel-art filter used when scaling. |
| `surface` | `[width, height]` | Presentation surface; content is centred with integer padding. |
| `scale` | `null` or a positive integer | `null` = the largest integer that fits (the CLI spells this `--scale auto`); a number pins that factor. |
| `launcher` | object, optional | The launcher's own settings (below). `present --save` keeps it. |

An unknown key (at the top level or inside `launcher`), a corrupt file, or a
`version` from the future is an error — never a silent fallback — and invalid
JSON is reported with its line and column. A build older than the launcher
rejects a file that has the `launcher` key.

### Launcher

A demo-only front end for `play`; you need your own copy of the game.

```bash
lomax-modern launcher            # window (needs tkinter); plain `lomax-modern` opens it too
lomax-modern launcher --report   # no window: what was found; exit 1 if the install is not OK
```

It finds the game folder (see below), checks sound effects, music and SDL2, and starts `play`.
**Play** passes no level option, so the game opens on the title screen, then the level map, and uses the save.
**Start over** asks for a confirmation (the default answer is No) and then runs `play --new-game`,
which resets the save and opens the title screen without Continue; the debug options are left out of that run, because
`play` refuses them with `--new-game`. The **Skip the title** check box (under **Advanced**, off by default, saved as `skip_title`, written only when on) adds `play --no-title` to **Play** and **Start over** in both profiles, so they open the level map at once. **Start level** and the debug options skip the title anyway. The window has Widescreen, Fullscreen, Filter and Sprite scaling controls;
they become `play --widescreen`, `--fullscreen`, `--filter sharp` and `--sprite-scale`. Widescreen,
filter and sprite scaling are not passed with the authentic profile (the Sprite scaling control is greyed out there, with the reason shown). `--game-dir`,
`--cd-image` and `--config` override. It keeps `game_dir`, `modern`, `keys`,
`sound`, `four_channels`, `music`, `music_volume`, `cd_image`, `level` and
`textbox` (default `shadow`, written only when changed; passed to `play --textbox` in the modern profile, not with `--authentic`; `original` is not a modern-profile look (it is `--authentic`), so a stored `original`, such as the old build wrote, loads as `shadow`), `widescreen` (`off`, `16:9` or `16:10`), `fullscreen`,
`filter` (`nearest` or `sharp`), `rumble` (`off`, `low`, `medium` or `high`; see [Game controllers](#game-controllers)), `sprite_scale` (`none`, `2` or `4`; default `none`, written only when not `none`), plus `debug_lives`, `debug_helmet`, `debug_spare` and
`debug_weapons` and `unlock_map` (written only when on; see **Debug options** above), under `launcher`; a `scanlines` key in an old
config is still read and ignored (scanlines are `play --scanlines` only). It appends the game's
output to a `launcher-<time>-<pid>.log` in the log folder (`LOMAX_LOG_DIR`, else `%LOCALAPPDATA%\lomax-modern\logs`
or `~/.local/state/lomax-modern/logs`), never inside the game folder; the newest ten are kept. The launcher's `modern`
is separate from the top-level one used by `present`.

#### Sprite scaling

Pick **None**, **x2** or **x4** (hint in the window: smooths sprite edges, no new colours). It passes `play --sprite-scale 2` or `4`; with **None** nothing is passed and the output is the same as before. x2 and x4 draw the art with EPX smoothing at twice or four times the size; the simulation does not change. **x4 may not reach 60 fps on slower machines.** The choice is saved as `sprite_scale` and is not passed with the authentic profile, which keeps the art untouched. The window's *what will run* summary lists it (for example `sprite scaling x2`).

**Logs.** The second row of the bottom bar has **Open log folder**, **Copy latest log** (the newest run log
that is not the launcher's own; a long one keeps its header and the last 2000 lines), **Save log bundle...**
(report, that run log and the launcher log in `lomax-log-bundle.txt`, redacted again) and a **Debug log** check box
(saved as `debug_log`, written only when on; adds `play --log-level debug`). The line above the bar says where the
logs are and warns when the previous run ended without `RUN END` (a crash or a kill).

**Small screens.** **Play**, **Start over**, **Copy report**, **Quit** and the log controls sit in an always-visible bar at the bottom of the launcher; the settings above it scroll with the mouse wheel or as **Tab** moves through them, and **Enter** starts Play.

**Example images.** The launcher's *Examples* area (folded away until **Show examples**) shows the same scene of level 0.0 at None, x2 and x4 (shipped as `src/lomax_modern/assets/upscale-examples/none.png`, `x2.png`, `x4.png`, 640 × 480 each; the README shows all three). They are ordinary gameplay screenshots made from the maintainer's own copy. If an image is missing the launcher says "No example image available."

**Regenerate (maintainers).**

```sh
LOMAX_GAME_DIR=<folder> python scripts/make_upscale_examples.py
```

It runs level 0.0 idle (no input, level entry kept) three times, at None, x2 and x4, and keeps the frame of tick 420 (0-based: the trapdoor entry holds the hero 240 ticks, then he drops and stands on the floor). From each frame it cuts the same window in source pixels (x 20, y 48, 160 × 120; the camera keeps the hero's feet at two thirds of the 240-pixel view) and enlarges it by a whole number to 640 × 480. It writes only the three PNGs into the package folder above and prints their names and sizes. It exits with 2 and writes nothing when there is no valid game folder, when `--out` is anything but that folder, or when `--out` is inside the game folder. The budget (at most those three files, each at most 400 KiB, 1 MiB in all, at most 1280 × 960) is checked by `tests/unit/test_upscale_examples_budget.py`, which reads only file names, sizes and the PNG header. No test reads the pixels or the game.

**README pictures.** The same script makes the full-screen pictures of the README, in `docs/screenshots/` only:

```sh
LOMAX_GAME_DIR=<folder> python scripts/make_upscale_examples.py --readme
LOMAX_GAME_DIR=<folder> xvfb-run -s "-screen 0 1400x1600x24" python scripts/make_upscale_examples.py --launcher
```

`--readme` writes `original-view.png` and `widescreen.png` (level 0.0, tick 420, 320 and 426 pixels wide), `title-menu.png` (426 wide) and `level-map.png` (a made-up save: three sections reached, the second chosen), each a whole frame enlarged twice. `--launcher` writes `launcher.png`, the launcher window with default settings and the game folder shown as `Lomax`; it needs tkinter, `ffmpeg` and an X display, and its fonts and theme are those of the machine. The same budget test covers these files (only those five names, each at most 400 KiB, 1 MiB in all, at most 1280 × 1600).

#### Debug: start at a level

For testing. The list, in the window's **Debug (for testing)** frame, shows every level of the chosen game folder, read from its
`LOMAX.EXE`, as section.level and world (for example `0.1  MEDIEVAL`). Levels of the
first world (sections 0 to 5) are the ones the game models; the others are listed too
and marked "not modelled yet". Until a usable game folder is set the list offers only
`0.0`. The choice is saved as `level` (`[section, level]`, default `[0, 0]`).
Only its **Start level** button passes it, as `play --section N --sublevel M`, in both the modern
and the authentic profile; the game then carries on from that level to the next as usual.
A level started this way never reads or writes the save, and there is no map. **Play** ignores
the list. The debug checkboxes apply to both buttons (modern profile); while any of the four is on,
**Play** also skips the map and the save and starts at the first level, unless **Unlock full map**
is on: then **Play** opens the unlocked map and the save is not written. That checkbox does not
affect **Start level** or **Start over**. Starting at 0.1
or 0.2 enters the level the same way as arriving from the previous one, and the debug
options still apply. `lomax-modern launcher --report` prints a `Start:` line.

#### Record my play and manage recordings

In the **Debug (for testing)** frame. A [recording](recordings.md) is what you pressed in one level
attempt; replayed, it is a test of that level.

**Record my play** (off by default, saved as `record_play`) adds `play --record-tape` to **Play**,
**Start over** and **Start level**, in both profiles. A red `REC` mark shows in the game while an
attempt is recorded. **Recording does not change saving:** Play and Start over save progress as
usual (unless a debug option turns the save off); **Start level** and **Record** never read or
write the save.

**Show recordings** opens:

- **Levels covered.** "N of M levels covered, missing: ..." and one row per level `play` can
  start, read from your `LOMAX.EXE`, named as on the map (`LEVEL 2, part 1`, `LEVEL 6, boss`,
  `Bonus level 3`). A level is **covered** when a recording completes it *and* replays on this
  build; otherwise it has only failed or outdated recordings, or none. Playthroughs committed in
  the repository (and shipped in the bundle) count in the same way. A recording made with debug
  options counts too; the list marks it `(debug)`. **Only levels still missing** hides the rest.
- **Record** (on each missing level) starts that level with recording on, whatever the checkbox
  says. Finish the level and press Esc. The launcher then says whether it counted.
- **The list** of your recordings: level, date, length, outcome, build (`*` = this build) and
  whether it replays. Select rows, then **Verify** (replays them without a window and shows
  `pass` or `FAIL at tick N`), **Delete...** (asks first), **Export as zip...** (one zip in the
  folder you choose) or **Open folder**.

Completed recordings without a result are checked by themselves when the list opens and after a
recorded run. The check runs in a separate process (`lomax-modern verify-recordings`), so the
window stays usable; it waits while the game runs. Results are kept per build and game folder in
`verify-results.cache` beside the recordings.

#### Where it looks for the game folder

It takes the first of these that exists and has `WORLDS/` (and `SFX/` for sound):

1. the folder saved in the config;
2. `$LOMAX_GAME_DIR`;
3. `~/Games/`, then your home folder `~/`, each with the names `LOMAX`, `Lomax` and `The Adventures of Lomax`;
4. on Windows only: the Steam library `C:/Program Files (x86)/Steam/steamapps/common`, `C:/GOG Games` and `C:/Program Files (x86)/GOG Galaxy/Games`, each with those three names.

`--game-dir` overrides all of them. The detection report and the folder line in the
window say which one matched ("found via ..."); `launcher --report` prints the same on
its `Install:` line. To change it, choose another folder in the window, or unset or
clear `LOMAX_GAME_DIR`. The launcher never writes into the game folder.

### Precedence

```
command-line flags   >   the config file   >   built-in defaults
```

Flags apply to **one run**. Add `--save` to persist the effective settings:

```bash
# Try the filter, keep it if you like it
lomax-modern present "/path/to/Lomax" --filter nearest
lomax-modern present "/path/to/Lomax" --filter nearest --save

# A bigger surface with an explicit 5x scale
lomax-modern present "/path/to/Lomax" --surface 2560x1440 --scale 5 --save

# Back to the shipped defaults
lomax-modern present "/path/to/Lomax" --modern --filter epx-aa --surface 1920x1080 --scale auto --save
```

`--authentic` and `--modern` are mutually exclusive; the rest combine freely.
Deleting the config file is a safe reset — `present` writes a fresh one on the
next run.

Full runbook — config-file reference, example output, exit codes, the
missing-data paths and the platform/packaging status:
[`runbook.md`](runbook.md).

`--textbox {original,readable,shadow,spaced,plain,large}` (on `play`, `window`, `slice`, `present`) picks the wizard's text box: `shadow` by default, `original` with `--authentic`; `readable`, `spaced`, `plain` and `large` stay selectable. `shadow` keeps the game's glyph pixels with a 1 px drop shadow and a little more spacing, `spaced` adds more letter and line spacing and re-wraps the message, `plain` sets the game's text in this project's own 5x7 font (2x if it fits, else 1x), `large` doubles the game's glyphs (it falls back to `shadow` when the message does not fit the view under the HUD; widescreen gives it room).

## Command reference

Every command is read-only with respect to your game folder, with one exception:
the `--json` report written by `measure` and `probe-anim-nmy` goes to whatever
path you give it, with no install-folder guard. Point it outside the install —
the other writers (`present --frame`, `slice --frame/--frames`, `export --out`,
`--config`) refuse a path inside it.

| Command | What it does |
|---|---|
| `doctor <dir>` | Inventory an install: presence, counts, sizes, executable hash. Also lists each game controller SDL sees (name, layout, rumble yes/no/unknown), or `no controller seen`. |
| `measure <dir>` | Chunk sequence per world, plane widths, audio formats; `--json` for a report. |
| `wldscan <file.wld>` | List chunk tags and offsets; ranks header hypotheses. |
| `wld roundtrip --check` | Prove the reader/writer reproduces every world file byte-for-byte. |
| `export <file.wld> --out DIR` | Decode `CELL`/`TTAB`/`MAP` into PNG sheets. |
| `slice <dir>` | Headless vertical slice: map, collision, 60 Hz tick, 16-bit frame. |
| `present <dir>` | Present the frame at an integer scale; writes a PNG. |
| `window <dir>` | Run the 60 Hz slice in a live SDL2 window (letterboxed, HUD, scripted input). |
| `play <dir>` | Play a level live: the keyboard drives the 60 Hz tick (arrows/WASD to move, Space to jump, ↓ to duck, `E` to throw the helmet, `S` to drop the spare helmet, `Tab` for the weapon wheel; `--keys original` for the retail layout; `--debug-input` reports keys; a [game controller](#game-controllers) works too, `--rumble` sets vibration). Runs until Esc or window close; `--seconds N` is an optional cap. |
| `replay [<dir>] --demo NAME` | Play a [demo recording](#demo-recordings-replay) through the engine, headless, and print integers. |
| `cdinfo [<dir>]` | List the tracks of your own cue/bin disc image (`--cd-image`); reads no audio data. |
| `gif <frame-dir> --out PATH` | Fold a directory of frame PNGs into one looping animated GIF89a; `--fps` sets the delay, `--max-frames` samples evenly. |
| `probe-anim-nmy <dir>` | Structural probe of `ANIM`/`NMY`/`GNMY`: offsets and hypotheses scored by coverage, never a claimed parse. |
| `anim-nmy <dir>` | Decode the recovered `ANIM`/`NMY` framings; report per-world counts. |

Exit codes: `0` success · `1` a run failed (for example the PNG could not be
written) · `2` usage error or a refused install.

### Demo recordings (`replay`)

Some installs have a `DEMOS/` folder with the original's recorded play. It is optional:
nothing else needs it.

```text
lomax-modern replay <dir> --list
lomax-modern replay <dir> --demo DEMO04N1
lomax-modern replay <dir> --demo DEMO04N1 --seconds 30 --gif /tmp/demo.gif
```

`--demo` takes a name in `DEMOS/` (`.DAT` optional) or the path of a recording file. The
level comes from the name `DEMOxxNy` (section `xx - 1`, sub-level `y - 1`); for another
name give `--section N` and, if not 0, `--sublevel N`. The whole recording is run unless
`--seconds N` (60 ticks each) or `--max-ticks N` says otherwise, and the run stops
earlier at the hero's death or the level's end. The original's own demo may end earlier,
by its clock (see [demo replay](demo-replay.md)).

| Line | Meaning |
|---|---|
| `ticks run` | ticks simulated |
| `alive until tick` | the last tick the hero was alive |
| `furthest x` | the largest x of his feet while alive, in pixels |
| `final: x .. y .. plane ..` | his feet at the last tick alive, and the playfield plane |
| `result` | `died`, `level complete` or `alive at the end` |

The engine is not proven to follow the original on every level. `--gif PATH` also writes
the run as a GIF of at most 300 frames; it holds the game's art, so keep it to yourself
(a path inside the game folder is refused). Without a `DEMOS/` folder `--list` says so
and exits 0, and `--demo NAME` exits 2.

## Troubleshooting (command-line tools)

| Symptom | Cause | Fix |
|---|---|---|
| `error: not a directory: /path` | Typo, or a relative path from another shell | Use the absolute path to the folder that contains `WORLDS/` |
| `present`: `verdict: not an unpacked Lomax game directory -- missing: …` | Not an unpacked retail copy; the list names what is absent | Point at the folder holding `LOMAX.EXE` and `WORLDS/`; an ISO or mounted disc image is not accepted |
| `doctor`: `verdict: incomplete install, missing: …` | `doctor` matches retail names exactly; `present` and `measure` are more forgiving | `doctor` still inventories the folder; if `present` accepts the same folder, the `MISSING` rows are the naming difference, not missing files |
| `error: no *.WLD found under …` (from `wld roundtrip` / `anim-nmy`) | No `.WLD`/`.wld` exists anywhere under the path — the search is recursive and case-insensitive, so an oddly named folder is *not* the cause | Point at the install root — both search it recursively; `wld roundtrip` also takes a single world file |
| `unsupported config version N` | The config was written by a newer build | Delete the config file (it is recreated) or point `--config` elsewhere |
| `surface must be WIDTHxHEIGHT` | Malformed `--surface` | `1920x1080`, `1920*1080` and `1920,1080` are accepted |
| `frame: none written` | No `--frame` given | Pass `--frame PATH` for a PNG; for a live view use `lomax-modern window` or `play` |
| Colours look brighter than the original | A build before `0.4.0-alpha.1` | The 6→8-bit green expansion was wrong in three places; fixed in `0.4.0-alpha.1` |
| `lomax-modern: command not found` | The venv is not active | `. .venv/bin/activate`, or use `python -m lomax_modern` |

Only `window` and `play` need a display — they open it through SDL2 (a system
library) or run headless under `SDL_VIDEODRIVER=dummy`; every other command runs
headless, in CI, and over SSH.
