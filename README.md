# lomax-modern

Research and read-only tooling for **The Adventures of Lomax** (Psygnosis,
1996/97, Windows 95), plus the beginnings of an open-source engine that presents
the game's own data on a modern screen.

> **Current build: `0.4.0-alpha.1`** — an alpha. It runs, it is tested, and it
> will change. This document covers how to install it, how to launch it, and how
> to configure it. Nothing here is a release candidate.

## What works in this alpha

| | State |
|---|---|
| Read the game's data (`.WLD` worlds, `CELL`/`TTAB`/`MAP` tiles, `ANIM`/`NMY` sprites, audio headers) | **works**, read-only |
| Decode tile art to PNG sheets | **works** (`export`) |
| Headless engine slice: map, collision, 60 Hz tick, 16-bit frame | **works** (`slice`) |
| Present the frame at an integer scale, modern or authentic profile | **works**, writes a PNG (`present`) |
| Fold a frame sequence into one looping animated GIF | **works** (`gif`) |
| Conformance harness: depth 16 vs 24, transparency, integer scale | **works**, `PASS 10/10` |
| A window you can watch | **works** (`window`) — a live SDL2 window that letterboxes the 60 Hz frame with a HUD |
| Keyboard input | **works** (`play`) — arrows/WASD + Space to move/jump, `E` to throw the helmet; gamepad and rebinding are still M5 / v0.7 |
| Sound effects | **works** (`play`) from your install's `SFX/*.WAV`; the level-complete and game-over jingles too; ambience is **not yet** played |
| Music | **works** (`play`): each level's own CD track, from your own cue/bin disc image; none is bundled |

## Why this exists

The question the project starts from: *what can actually be improved in Lomax
today, and which improvements are still missing?* The headline answer is in
[`docs/research/02-resolution.md`](docs/research/02-resolution.md):

- **The game is Windows-only, Win32 + MFC 4.2 + DirectDraw 7**, with an optional
  Direct3D 3 path. It is not a DOS game, so DOSBox is the wrong tool.
- **The internal resolution is hard-coded at 320x240** (8 or 16 bpp, 256-colour
  palettes). Height is effectively locked; only width can grow, and the level
  data does not impose a 512 px ceiling: of the 104 planes, 16 are narrower than
  432 px, 18 than 512 px and 24 than 640 px — beyond 512 the binding constraint
  is the engine, not the data ([measurements](docs/research/06-measurements-and-improvements.md)).
- **The widescreen/high-refresh space is occupied** by a closed-source project,
  `Lomax+`. Competing feature-for-feature is not a good use of effort.
- **What is still open**: an open-source, Linux/Wine-usable presentation layer
  with pixel-art filters; a documented asset pipeline for the `.WLD` files; and —
  as a spike, not a promise — higher-resolution internal rendering.

## What you need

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
lomax-modern --version          # -> lomax-modern 0.4.0-alpha.1
```

**2. Build and install the wheel:**

```bash
pip wheel . -w dist/
pip install dist/lomax_modern-0.4.0a1-py3-none-any.whl
```

The wheel filename carries `0.4.0a1` because PEP 440 normalises the `-alpha.1`
tag; `lomax-modern --version` and the changelog keep the readable spelling.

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

## Launch it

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

**Controls.** `lomax-modern play "<install>"` opens the same window as `window`
and reads the keyboard every tick (it prints the active controls at start):

| Action | Keys |
|---|---|
| Move | ← / → or `A` / `D` |
| Jump | Space (original layout: `W`) |
| Spin | jump again in the air |
| Throw helmet | `E` — needs a worn helmet (in L1 from a `Pots` pot) |
| Run | Right Ctrl |
| Duck | ↓ or `S` |
| Climb rope | ↑ or `W` |
| Quit | Esc |

`--keys original` switches to the retail layout: arrows only to move, climb and
duck, `W` to jump, `E` to throw, Right Ctrl to run. It runs until you press Esc or close the window (it stays
open after game over or level complete, printing `press Esc to quit`);
`--seconds N` is an optional cap for headless runs (see the runbook, §5). `present`, `slice` and
`window` stay scripted — they run the engine's built-in walk-right input and
never read the keyboard. Gamepad support and rebinding remain M5.

If a key does nothing, run `play ... --debug-input` and send the lines it prints
(key names, scancodes, `input:` and `throw:` lines).

**An unpacked install has no music.** The PC soundtrack was CD audio on the disc.
Nothing is bundled, downloaded or extracted. `play` plays the sound effects (see
**Sound** below) and, with your disc image, the level's CD track (see **Music**);
every other command is silent.

### Sound

`play` plays the game's **sound effects** from *your* install's `SFX/*.WAV`
through SDL2_mixer (a system library loaded with ctypes, like SDL2; no Python
dependency). Each file is opened read-only the first time its sound is needed,
then kept in memory. No WAV is bundled, copied or written anywhere.

- **What plays:** the effects the engine models (jump, landing, duck, tumble,
  spin, helmet throw/catch and its hum, hurt, death, stomp, enemy hops and
  defeat, pots, coins, extra life, helmet pickup, moneybag, jumppad, rope climb,
  the level entry, the wizard, checkpoints), with the original's volume, distance
  falloff and pan rules (`docs/file-formats.md` §2.21).
- **Jingles:** `JINGLES/LEVELEND.WAV` on level complete and `GAMEOVER.WAV` on game
  over (the Q68 correction, `docs/file-formats.md` §2.34.f). `WORLDEND` is not played:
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
lomax-modern play "/path/to/Lomax" --cd-image /path/to/Lomax.cue
```

- **Default: on** when a disc image is found. `play` loops the track named by the
  level's own `Music` placement; dying does not restart it.
- `--no-music` turns it off (no disc lookup). `--music-track N` forces one track
  instead of the level's. `--music-volume 0..128` (default 128).
- The music ducks under the jingles. `P` and losing window focus pause the **music
  only** (the game keeps running) and resume from the same position.
- Not implemented: the title screen's music, the credits, the attract demo's cue,
  the continue screen, the bonus-tally pause.
- Without `--cd-image`, `$LOMAX_CD_IMAGE` is used, then `*.cue` in the game
  folder, its parent or a sibling folder `Game files`.
- The mixer runs at 44,100 Hz stereo; the 22,050 Hz effects are resampled once
  when first loaded ([`docs/music.md`](docs/music.md)).
- A problem (no image, missing `.bin`, not an audio track, no SDL2_mixer) prints
  one `music: disabled (...)` line and the game carries on.

**The three-minute demo.** [`docs/demo.md`](docs/demo.md) is the alpha's whole
capability in seven commands with the output they really printed, and
[`examples/demo.sh`](examples/demo.sh) runs the same seven in order against
*your* copy — `bash examples/demo.sh "<install>"` — stopping at the first
failure and writing only to `./demo-out`.

## Performance

If `play` is slow or stutters, measure it. The `fps=` in the window title covers
the last interval only; the mean of the whole run is in the final `play:` line.

```sh
lomax-modern play "$LOMAX_GAME_DIR" --perf
lomax-modern play "$LOMAX_GAME_DIR" --perf-out /tmp/play.prof --perf-seconds 20
python3 scripts/bench_play.py "$LOMAX_GAME_DIR" --ticks 600   # headless, from a checkout
```

- `--perf` prints one `perf:` line per second on stderr: mean ms per frame for each
  phase, then p99 and max. `pace` is the sleep and is not part of `frame`. SDL
  scales inside `flip`, so there is no separate scale time.
- `--perf-out FILE` also profiles the first `--perf-seconds` (default 20) into `FILE`
  and `FILE.txt`. The profiler slows the game, so compare timings from a run
  without it. Neither file may be inside the game folder.
- `bench_play.py` prints a per-phase table and the cost of the first 120 frames
  (`--json FILE` saves it). It runs without audio or pacing.

For a report, send the `perf:` lines, `FILE` and `FILE.txt`. They hold timings and
Python function names, no game data.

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

It finds the game folder (saved value, `$LOMAX_GAME_DIR`, a few usual places),
checks sound effects, music and SDL2, and starts `play`. `--game-dir`,
`--cd-image` and `--config` override. It keeps `game_dir`, `modern`, `keys`,
`sound`, `four_channels`, `music`, `music_volume`, `cd_image`, `level` and
`textbox` (stored, not used yet) under `launcher`, and writes `launcher.log`
beside the config file — never inside the game folder. The launcher's `modern`
is separate from the top-level one used by `present`.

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
[`docs/runbook.md`](docs/runbook.md).

`--textbox {original,readable}` (on `play`, `window`, `slice`, `present`) picks the wizard's text box: `readable` by default, `original` with `--authentic`.

## Command reference

Every command is read-only with respect to your game folder, with one exception:
the `--json` report written by `measure` and `probe-anim-nmy` goes to whatever
path you give it, with no install-folder guard. Point it outside the install —
the other writers (`present --frame`, `slice --frame/--frames`, `export --out`,
`--config`) refuse a path inside it.

| Command | What it does |
|---|---|
| `doctor <dir>` | Inventory an install: presence, counts, sizes, executable hash. |
| `measure <dir>` | Chunk sequence per world, plane widths, audio formats; `--json` for a report. |
| `wldscan <file.wld>` | List chunk tags and offsets; ranks header hypotheses. |
| `wld roundtrip --check` | Prove the reader/writer reproduces every world file byte-for-byte. |
| `export <file.wld> --out DIR` | Decode `CELL`/`TTAB`/`MAP` into PNG sheets. |
| `slice <dir>` | Headless vertical slice: map, collision, 60 Hz tick, 16-bit frame. |
| `present <dir>` | Present the frame at an integer scale; writes a PNG. |
| `window <dir>` | Run the 60 Hz slice in a live SDL2 window (letterboxed, HUD, scripted input). |
| `play <dir>` | Play a level live: the keyboard drives the 60 Hz tick (arrows/WASD to move, Space to jump, ↓/S to duck, `E` to throw the helmet; `--keys original` for the retail layout; `--debug-input` reports keys). Runs until Esc or window close; `--seconds N` is an optional cap. |
| `cdinfo [<dir>]` | List the tracks of your own cue/bin disc image (`--cd-image`); reads no audio data. |
| `gif <frame-dir> --out PATH` | Fold a directory of frame PNGs into one looping animated GIF89a; `--fps` sets the delay, `--max-frames` samples evenly. |
| `probe-anim-nmy <dir>` | Structural probe of `ANIM`/`NMY`/`GNMY`: offsets and hypotheses scored by coverage, never a claimed parse. |
| `anim-nmy <dir>` | Decode the recovered `ANIM`/`NMY` framings; report per-world counts. |

Exit codes: `0` success · `1` a run failed (for example the PNG could not be
written) · `2` usage error or a refused install.

## Troubleshooting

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

## Develop

```bash
pip install -e ".[dev]"

python -m pytest tests -m "not realgame"                  # synthetic fixtures only
LOMAX_GAME_DIR="/path/to/Lomax" python -m pytest tests    # + real-install checks

make -C native && ./native/smoke                          # C99 renderer, 20 golden checks
python -m lomax_modern.conformance                        # M4 exit criterion, PASS 10/10
```

The conformance harness is the interesting one: it renders the same synthetic
scene through the 16-bit renderer and an independent RGB888 reference and
asserts pixels, with a tolerance **measured** over all 32,768 colour words
(`(0, 2, 0)`). It exists because a checker that cannot fail proves nothing —
it is what caught a green-channel bug in three separate copies.

## Repository layout

```
docs/runbook.md        the long-form guide: manifest, config, examples, exit codes
docs/demo.md           the alpha in seven commands, with the output each printed
examples/demo.sh       runs those seven against your own copy, into ./demo-out
docs/architecture.md   layering, the windowed-presenter plan, clean-room boundary
docs/file-formats.md   what is known about .WLD / CELL / TTAB / MAP / ANIM / NMY
docs/roadmap/          milestones, releases, risks, budget
docs/research/         the research deliverables (read in order)
src/lomax_modern/      CLI, engine core, renderer, scaler, presenter, config,
                       install gate, conformance harness
native/                C99 hot path + golden smoke test
tests/                 unit tests on synthetic fixtures + opt-in real-install tests
```

## Research documents

1. [Platform assessment](docs/research/01-platform-assessment.md) — what the
   binary actually is, and what that rules out.
2. [Resolution and display](docs/research/02-resolution.md) — the main question,
   in three layers, with the numbers.
3. [Prior art and licensing](docs/research/03-prior-art.md) — what exists, what
   may be reused, what may not.
4. [Improvement backlog](docs/research/04-improvement-backlog.md) — ranked, with
   effort and risk.
5. [Open questions](docs/research/05-open-questions.md) — what needed a real
   installation to answer, and which are now answered.
6. [Measurements and improvements](docs/research/06-measurements-and-improvements.md)
   — what a retail install actually contains.
7. [Sources](docs/research/sources.md) — every claim's provenance.

## What this repository is not

- Not a game download, and it contains **no game assets**.
- Not a CD-check bypass, and it does not patch or redistribute `LOMAX.EXE`.
- Not a fork of `Lomax+` (that project has no licence; see
  [`docs/research/03-prior-art.md`](docs/research/03-prior-art.md)).
- Not a finished engine: see the alpha table at the top.

## Licence

Code and documentation: MIT (see `LICENSE`). Game data belongs to its
rightsholders and is never included. Facts taken from third-party
reverse-engineering notes are cited, not copied; the clean-room boundary is
described in [`docs/architecture.md`](docs/architecture.md).
