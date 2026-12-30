# Runbook — from your own copy to a running presenter

This is the long form of the README and [`usage.md`](usage.md): how to install the
project, what to put where, how to run `lomax-modern present`, what the modern
defaults and the authentic toggle actually do, and what happens when files are
missing. It assumes one thing you supply yourself: **an unpacked game directory**.

Two statements up front, because they shape everything below:

- **This project ships no game data.** No world files, no audio, no sprites, no
  executable, no disc images. It reads *your* copy in place and writes nothing
  into it.
- **An unpacked install has no music.** It cannot be downloaded here; `play`
  loops the level's CD track from your own disc image — see [§7](#7-audio-sfx-and-optional-cd-music).

## 1. What you need

| Need | Detail |
|---|---|
| Python | 3.10 or newer (`pyproject.toml`), tested on 3.10–3.13 |
| `git` | to clone the repository |
| Your own copy of the game | **unpacked into a normal folder**, retail layout — see [§3](#3-what-you-must-supply-the-data-manifest) |
| Compiler / GPU / network | **not** needed: the package has no runtime dependencies |

Platforms: **Linux** and **Windows** are the target hosts. **macOS is
deferred.** There is no store presence and nothing to buy.

If you only want the read-only inspection tools (`doctor`, `wldscan`,
`measure`, `export`, `wld roundtrip`, `probe-anim-nmy`), §2 is enough; §3–§4 are
about the presenter.

## 2. Install

```bash
git clone https://github.com/szymon-sicinski/lomax-modern.git
cd lomax-modern
python3 -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
lomax-modern --version
```

`".[dev]"` adds `pytest` for the test suite; `pip install -e .` is enough to run
the tools. The package itself is dependency-free, so there is no compiler step
and no download beyond `pip`'s own.

## 3. What you must supply: the data manifest

The engine takes **one path** — a folder holding the retail layout, normally the
folder you installed the game into. It does not take a disc, an image, an
archive, a URL, or a compressed copy:

```text
/path/to/Lomax/
├── LOMAX.EXE          present, never read (the install gate only checks it exists)
├── GAME.TXT           localised text; not read by the engine
├── WORLDS/
│   ├── VILLAGE.WLD    the world the presenter plays by default
│   └── *.WLD          the other eight world containers
├── SFX/               67 WAVs   (sound effects)
├── AMBIENT/           12 WAVs   (6 worlds x a stereo _L/_R pair)
├── JINGLES/           3 WAVs    (LEVELEND, GAMEOVER, WORLDEND)
└── DEMOS/             14 files  (recorded input; used by the original, not by us)
```

`LOMAX.HLP`, `LOMAX.CNT` and `LOMAX.GID` (Windows help) may also be there; they
are ignored. A `MUSIC/` folder does **not** exist in an installed copy — it lives
on the CD only, which is the whole reason for [§7](#7-audio-sfx-and-optional-cd-music).

### Which entries are required, and which the engine actually reads

| Entry | Required | Read by the engine today? | What it is |
|---|---|---|---|
| `LOMAX.EXE` | **yes** (presence only) | **never opened or executed by the engine**; only the read-only `doctor` inventory reports a 16-character digest prefix of it | the retail Win32 binary |
| `WORLDS/` with ≥ 1 `*.WLD` | **yes** | **yes — the only folder the simulation and graphics need** | 9 world containers: levels, tiles, sprites |
| `SFX/` | expected | `play`: sound effects | 67 WAVs, mono 22,050 Hz 16-bit |
| `AMBIENT/` | expected | not yet — M6 | 12 loops, 6 worlds × stereo `_L`/`_R` |
| `JINGLES/` | expected | `play`: `LEVELEND`, `GAMEOVER` | 3 stingers |
| `DEMOS/` | expected | no | recorded input for the original's demo mode |
| `GAME.TXT` | expected | no (`measure` inspects it as a diagnostic) | localised text, marker-delimited |

"Expected" means: its absence is **reported** as an incomplete copy but does not
stop the presenter. "Required" means the gate refuses the path. That split
exists so you can tell *"this is not the game"* apart from *"this is the game,
but an incomplete copy"* — see [§8](#8-when-data-is-missing-or-wrong).

Two leniencies, both for real installs rather than convenience:

- **Name case is ignored.** `worlds/village.wld` is fine; a case difference is
  not a missing file.
- **One level of nesting is resolved.** If you point the tool at a folder that
  contains `LOMAX/` as a sub-folder, the report says
  `install root resolved one level down: LOMAX/`. If **two** sub-folders both
  look like an install, it refuses and names them instead of guessing.

## 4. Run

```bash
export LOMAX_GAME_DIR="/path/to/Lomax"     # your folder; any name works

# What is in there? (read-only inventory: presence, counts, sizes)
lomax-modern doctor "$LOMAX_GAME_DIR"

# The presenter, with the modern defaults
lomax-modern present "$LOMAX_GAME_DIR"

# The authentic profile: native 320x240, nearest-neighbour
lomax-modern present "$LOMAX_GAME_DIR" --authentic

# Pin the surface / filter / scale for one run, and write the frame as a PNG
lomax-modern present "$LOMAX_GAME_DIR" --surface 1280x720 --filter nearest \
    --scale 3 --frame /tmp/frame.png

# Capture a frame sequence: one presented PNG per 60 Hz tick
lomax-modern present "$LOMAX_GAME_DIR" --authentic --surface 640x480 \
    --frames 300 --out /tmp/lomax-frames
```

A run prints the data manifest, then the engine and presentation numbers. Real
output from a retail-layout folder (the per-file table is abridged here):

```text
install: /path/to/Lomax

  entry        kind   state       files       bytes  note
  WORLDS/      dir    present         9     7107048
  SFX/         dir    present        67     1391846
  AMBIENT/     dir    present        12     2480444
  JINGLES/     dir    present         3      503068
  DEMOS/       dir    present        14       65536
  LOMAX.EXE    file   present                505344  unused by the engine
  GAME.TXT     file   present                 19532
  worlds       set    present         9     7107048  *.WLD
    ...one line per world file...

verdict: complete unpacked install (retail layout)
config: /home/you/.config/lomax-modern/config.json (created with modern defaults)
world: VILLAGE.WLD
engine: 300 ticks at 60 Hz (fixed by the engine core), 300 frames, exit reached: no
profile: modern (authentic toggle: off)
filter: epx-aa (runtime switch: --filter nearest|epx-aa)
source: 320x240 (engine frame)
surface: 1920x1080
scale: 4x (auto: largest integer fit)
content: 1280x960 at +320+60; pads left 320, right 320, top 60, bottom 60
frame: none written (pass --frame PATH for a PNG; or use `lomax-modern window` for a live SDL2 window)
```

How to read it:

| Line | Meaning |
|---|---|
| `world` | which `*.WLD` was loaded (`--world NAME` to pick another; default is `VILLAGE` when present, else the first file) |
| `engine` | fixed 60 Hz tick count, frames produced, whether the `Exit` placement was reached in `--ticks` |
| `profile` | modern (default) or authentic |
| `filter` | `epx-aa` or `nearest`; switchable per run with `--filter` |
| `source` / `surface` | the engine frame is **always** 320x240; `surface` is the presentation size |
| `scale` / `content` / `pads` | the integer factor actually used, the scaled content size, its offset, and the letterbox/pillarbox pads |
| `frame` | the PNG written by `--frame`, if any |
| `frames` | the `frame_NNNN.png` sequence written by `--frames N --out DIR`, and its size |

**A window now ships.** `present` computes the padded surface (and can write it
as a PNG with `--frame`, or one PNG per tick with `--frames N --out DIR`);
`lomax-modern window "<install>"` opens a live SDL2 window that letterboxes the
engine frame and prints a one-line HUD — `fps`, plane name, tile count, camera
and `collect N/M`, the `Moneybag`s picked up over those on the playfield
(`0/0` on a world with no `Moneybag` placement) — with `--seconds N`,
`--world NAME`, `--modern`/`--authentic`. The native Win32/C presenter
(packaging) is still future (`docs/architecture.md` §5). `present` is a
presentation pipeline, not a game you can play with the keyboard — `play` is
the interactive form (see §5).

## 5. Controls

`lomax-modern play "<install>"` is the interactive form of the engine: it opens
the same SDL2 window as `window` but reads the keyboard every tick, so you move
and jump live at the engine's 60 Hz. With no level option it opens the title screen, then the level
map, and saves finished sections ([usage.md](usage.md); `--no-title` skips the title). `present`, `slice` and `window` remain
scripted (walk right, jump periodically) — they never read the keyboard.

The default mapping (arrow keys and WASD; `play` prints it at start):

| Action | Keys |
|---|---|
| Move left | ← or `A` |
| Move right | → or `D` |
| Jump | Space (original layout: `W`) |
| Spin | jump again in the air |
| Throw helmet | `E` |
| Run | Right Ctrl |
| Duck (crouch) | ↓ |
| Drop the spare helmet | `S` |
| Climb rope | ↑ or `W` |

The throw needs a worn helmet (in L1 from a `Pots` pot). `--keys original`
switches to the retail layout: arrows only to move, climb and duck, `W` to jump,
`E` to throw, Right Ctrl to run.

- **Left/right are level-triggered** — hold to move, and holding both sides at
  once is neutral. **Jump is level-triggered** — it is the held button: the
  longer it is held the higher the jump (up to the apex cap), and a held key does
  not re-jump on landing; release and press again to jump again. **Down is level-triggered** too:
  a grounded player holding it draws `DUCK` (a one-shot 6-pose clip that holds
  its last pose, §2.6.2 a row 23) and releasing it stands back up; in the air
  the down key has no effect.
- **Esc** quits a direct level start at once. In a game opened on the level map it asks first
  (`Enter`/`Y` confirms, `Esc`/`N` cancels). Closing the window always quits at once.
- `--seconds N` (default 60) bounds the run so the headless
  `SDL_VIDEODRIVER=dummy` check exits cleanly; without the bound a real session
  ends when you reach the exit or quit.
- Rebinding does not exist, for keys or for a controller.

### Game controller

`play` also reads a game controller, with a fixed layout: stick or D-pad to move,
A jump, X throw, B weapon, Y spare helmet, LB wheel, RT/RB run, Back as Esc. The
full table, hot-plug and vibration are in
[`usage.md`](usage.md#game-controllers). Not tried on real hardware.

```bash
lomax-modern doctor "<install>"                  # lists controllers: name, type, rumble yes/no/unknown
lomax-modern play "<install>" --rumble off       # or low | medium (default) | high
```

| Symptom | Check |
|---|---|
| `no controller seen` | Receiver or cable in, pad awake, then run `doctor` again. A reason in parentheses means SDL could not be asked |
| Listed, `rumble: no` or `unknown` | Input still works. On Linux check udev rules / the `steam-devices` package (untested); the pad may have no motors |
| No vibration, `rumble: yes` | Not `--rumble off` or `--authentic`; you are in a level, not the title, the map or a question |
| A direction stays held | Click another window and back (focus loss releases the pads), then replug |

## 6. Modern defaults and the authentic toggle

Quality-of-life first: the modern experience is the default and authenticity is
the opt-in (`docs/roadmap/15-strategy-report.md` §7).

| | Modern (default) | Authentic (`--authentic`) |
|---|---|---|
| Surface | 1920x1080, content integer-scaled and centred | native 320x240, one screen pixel per source pixel |
| Filter | `epx-aa` (edge-directed pixel-art filter) | `nearest` |
| Scale | largest integer factor that fits | 1x |
| Tick rate | engine's fixed 60 Hz | engine's fixed 60 Hz |

The toggle is a **profile**, not one boolean: `--authentic` sets all three axes.
An explicit flag then overrides a single axis, and the report shows the mix, so
`--authentic --filter epx-aa` is a deliberate combination rather than a
contradiction. A `--scale N` that does not fit is refused with the largest factor
that does, instead of being silently shrunk.

### The config file

Settings persist in a small JSON file, created on the first run that gets past
the install gate:

| Platform | Default location |
|---|---|
| Linux / other | `$XDG_CONFIG_HOME/lomax-modern/config.json` (`~/.config/...` when unset) |
| Windows | `%APPDATA%\lomax-modern\config.json` |
| macOS (deferred) | `~/Library/Application Support/lomax-modern/config.json` |

`$LOMAX_CONFIG` or `--config PATH` overrides the location for a portable install.

```json
{
  "version": 1,
  "modern": true,
  "filter": "epx-aa",
  "surface": [1920, 1080],
  "scale": null
}
```

- `scale: null` means *auto* — the largest integer factor that fits.
- Keys: `modern` (bool), `filter` (`nearest` | `epx-aa`), `surface`
  (`[width, height]`), `scale` (`null` or a positive integer), `version` (1).
- **Unknown keys are an error, not a warning.** A silently ignored `filtre`
  would be a setting that never takes effect.
- Command-line flags apply to **one run**; `--save` persists them.
- The config is **refused inside the game folder** (`--config` elsewhere), and it
  is written atomically — a half-written config would break the next run.

## 7. Audio: SFX and optional CD music

**This project ships no audio.** The retail PC build's soundtrack was CD audio
(MCI `cdaudio`); the installed data contains no CD-DA, MP3, OGG or MOD file of
any kind.

What *is* on disk (measured, 82 RIFF/WAVE files, mono 22,050 Hz 16-bit):

| Folder | Files | In this build |
|---|---|---|
| `SFX/` | 67 | sound effects, played by `play` (`--no-sound` to mute) |
| `AMBIENT/` | 12 | 6 worlds × a stereo `_L`/`_R` pair — not played yet |
| `JINGLES/` | 3 | `play`: `LEVELEND` at the `Finish` banner (not built yet; an `Exit` plays none, §2.38), `GAMEOVER` on game over (§2.34.f); `WORLDEND` — not played yet |

Music is on by default: `play` loops the level's CD-audio track read from your own
cue/bin disc image (`--cd-image /path/to/Lomax.cue`, `$LOMAX_CD_IMAGE` or a nearby
`*.cue`); `--no-music` turns it off, `--music-track N` forces a track, `cdinfo`
lists the tracks and `cdinfo --levels` the level table. See [`music.md`](music.md).
`present`, `window` and `slice` are silent (`slice` prints the cue it would request).

## 8. When data is missing or wrong

The gate (`docs/roadmap/30-risks.md` P5) reports **file by file** instead of
failing vaguely. Exit codes: **2** for a rejected path or configuration,
**1** for a world file that cannot be read.

**Not the game** — nothing is written, the run stops:

```text
  entry        kind   state       files       bytes  note
  WORLDS/      dir    MISSING                        required
  SFX/         dir    MISSING                        optional
  ...
  LOMAX.EXE    file   MISSING                        required

verdict: not an unpacked Lomax game directory -- missing: WORLDS/, LOMAX.EXE
error: not an unpacked Lomax game directory: /path/to/Lomax
hint: present expects the retail layout (WORLDS/ with *.WLD, SFX/, AMBIENT/, JINGLES/, DEMOS/, LOMAX.EXE). It never reads a disc image.
```

**The game, but an incomplete copy** — the presenter runs:

```text
verdict: unpacked install, incomplete optional entries: AMBIENT/, JINGLES/, DEMOS/, GAME.TXT (the presenter still runs)
```

Other cases:

| Situation | What happens |
|---|---|
| Path is a file, or does not exist | `verdict: not a directory -- pass the folder that holds WORLDS/ and LOMAX.EXE`, exit 2 |
| Retail folder copied *inside* the folder you named | resolved one level down, and the report says so |
| Two sub-folders look like an install | refused as `ambiguous`, both names printed — point at one |
| `--world` typo | `world 'X' not found; available: BONUS, ED, ...`, exit 2 |
| Config or `--frame` inside the game folder | refused before writing, exit 2 |
| `--out` inside the game folder (with `--frames`) | `error: refusing to write inside the game folder (...)`, exit 2, nothing created |
| `--frames` without `--out`, or `--out` without `--frames` | usage error, exit 2 |
| `--frames` together with `--frame` | usage error from the parser, exit 2 |
| A `*.WLD` that is not a world container | `error: cannot read VILLAGE.WLD: offset 0: empty input: no chunk header`, exit 1 — caught, no traceback (also on `slice` and `anim-nmy`) |

## 9. Sending a log

Every command, including a `play` you start from a shell, writes its own log
file. To report a problem, send that log: from the launcher the easiest way is
**Save log bundle...**, which gives one file to attach.

### Where the logs are

| Platform | Log folder |
|---|---|
| Windows | `%LOCALAPPDATA%\lomax-modern\logs` |
| Linux / other | `$XDG_STATE_HOME/lomax-modern/logs`, else `~/.local/state/lomax-modern/logs` |

`LOMAX_LOG_DIR` moves the folder. Logs are never written inside a game folder:
if the folder would be inside one, the command says `no log written` and runs
without a log.

| File | What it is |
|---|---|
| `lomax-YYYYMMDD-HHMMSS-<pid>.log` | one run of one command (the *run log*) |
| `latest.log` | a text file holding the name of the newest run log, of any command |
| `launcher-YYYYMMDD-HHMMSS-<pid>.log` | one launcher window: what each game it started printed |
| `lomax-….fault` | a native crash dump **not yet redacted**: do not send it. A later run, or the launcher's copy and bundle buttons, redacts it into the run log and deletes it |

A windowed (frozen) build also appends what it prints itself to `launcher.log`,
one level above the default log folder (`LOMAX_LOG_DIR` does not move it). That
file is not redacted or capped, so read it before you send it.

### From the launcher

The second row of the bottom bar has:

- **Open log folder** creates the folder if needed and opens it.
- **Copy latest log** puts the newest run log on the clipboard, leaving out the
  launcher's own runs. A long log keeps its header and the last 2000 lines, with
  a `[... N earlier lines omitted]` line between them. The newest run may be a
  tool such as `doctor`, so copy right after the run you want to report.
- **Save log bundle...** writes one `lomax-log-bundle.txt`: the settings report,
  that run log (whole) and the newest launcher log, redacted again. It cannot be
  saved inside a game folder.
- **Debug log** (check box) adds `--log-level debug` to the games the launcher
  starts. The choice is saved as `debug_log` in the config.

The line above the bar shows the log folder.

### A recording will not verify or a level stays missing

In the launcher: **Debug (for testing)** → **Show recordings**.

| Replays column | Meaning | Do |
|---|---|---|
| `pass` | replays on this build | nothing; a `completed` one covers its level |
| `FAIL at tick N` | the game behaves differently from tick N (select the row for the reason) | if the change was intended, record the level again; else report the tick with the exported zip |
| `cannot check` | the level did not load or the check process stopped | check the game folder, then **Verify** again |
| `not checked` | not run yet (only `completed` ones run by themselves) | **Verify** |

Deleting `verify-results.cache` in the recordings folder forces every check to run again. A dev
checkout with uncommitted changes keeps the same build id: press **Verify** to re-run.

### From a shell

```sh
lomax-modern play "$LOMAX_GAME_DIR" --log-level debug   # more detail
lomax-modern play "$LOMAX_GAME_DIR" --no-log            # write no run log
```

Both options go **after** the command name and work on every command.
`LOMAX_LOG_LEVEL=debug` does the same as `--log-level debug`; the option wins.
The default is `info`. `debug` adds counts of input events per second (never
which keys), entity spawn and despawn counts, the audio queue, every argument
and the save-file read decisions.

### What is hidden, and what is not

Each line is redacted before it is written:

| In the log | Instead of |
|---|---|
| `<game>/…` | the game folder (`GAME_DIR`, `--game-dir` or `LOMAX_GAME_DIR`) |
| `~`, `%LOCALAPPDATA%` | your home folder and, on Windows, the local app data folder |
| `<user>` | your user name, anywhere |
| `<host>` | the machine name, anywhere |
| `<redacted>` | GitHub tokens, `Bearer …`, `x-access-token:…`, and long random-looking base64 or hex strings |

Names are matched without regard to case. A user or machine name of three or
more characters is also replaced inside other words (a user `dev` turns
`device` into `<user>ice`); shorter names only as whole words. Of the
environment, only `DISPLAY`, `XDG_SESSION_TYPE`, `SDL_VIDEODRIVER` and
`LOMAX_*` are logged. The log never holds the contents of game files or saves.

It does hold your system and hardware facts (OS, Python, video and audio setup,
controller names), your settings, and paths outside the folders above, such as a
disc image on another drive. Token detection is a heuristic. **Read the file
before you post it.** What a command prints on the console is not redacted.

### How much is kept

The newest **10** run logs and at most **20 MiB** of them; the oldest are
deleted when a run starts, never during play. Launcher logs are counted
separately, with the same limits. One log is capped at **5 MiB**: after
`log truncated` only the closing lines are written. A line longer than 2000
characters is cut with `…`, and `dropped N log lines` means the writer could not
keep up.

### Reading a run log

A line is `date time LEVEL logger: message`. The first is `RUN START <id>`,
followed by the header (version and commit, OS, Python, log level, command line,
config path, allowed environment). `play` adds video, audio, controller and
settings lines, level changes, save events, and a `perf` line every 10 seconds
of play and at exit. Errors and warnings are `ERROR` and `WARNING` lines.

| Last lines | Meaning |
|---|---|
| `RUN END ok exit=0 duration=…` | a clean exit |
| `RUN END failed exit=N` | the command refused or failed; look for `ERROR` above |
| `RUN END interrupted exit=130` | stopped with Ctrl-C |
| `RUN CRASH (…)` and a traceback | an uncaught exception; on the main thread no `RUN END` follows |
| no `RUN END` | a crash or a kill, or the run is still going |

After a run without `RUN END`, the next run logs
`PREVIOUS RUN <file> ended without RUN END (crash or kill)` and the launcher
shows a `⚠` warning with the file name. **Send the file it names**, not the newer
one: copy it from the log folder, because **Copy latest log** and the bundle
take the newest run. Closing the launcher while a game runs ends the game, so
that run is flagged too.

## 10. Platforms and packaging

| Host | This build (M2/M4 scope) | Planned |
|---|---|---|
| Linux | `pip install` + CLI; `python -m lomax_modern` also works | **AppImage** (M7, v0.8) |
| Windows | `pip install` + CLI | **`.exe`** (M7, v0.8; built in CI) |
| macOS | untested, deferred | not planned for v1 |

Packaging ships **only our MIT code**: no game bytes, no Wine, no closed DLLs. An
AppImage or `.exe` is a launcher that loads *your* data directory and fails with
the file-by-file manifest above when it is missing. A Windows binary is built by
CI; it has not been executed on a Linux development box, so treat "runs on
Windows" as CI-verified only until someone runs it there.

## 11. Where the rest is documented

- [`docs/architecture.md`](architecture.md) — module boundaries, clean-room rule,
  and why the presenter is C while the reference is Python.
- [`docs/file-formats.md`](file-formats.md) — every format claim with its
  evidence grade (**V** verified / **D** documented / **H** hypothesis).
- [`docs/research/05-open-questions.md`](research/05-open-questions.md) — Q29 is
  this manifest; Q30 is the no-music finding.
- [`docs/research/06-measurements-and-improvements.md`](research/06-measurements-and-improvements.md)
  — what a retail install actually contains, measured.
- [`docs/roadmap/10-milestones.md`](roadmap/10-milestones.md) — what each future
  milestone adds (M5 input and what of it is built, M6 audio, M7 packaging).
- [`docs/development.md`](development.md) — tests, fixtures, local game-data
  layout.

The retail executable is **not** part of this path: the project never runs
`LOMAX.EXE` and never works around its CD check. Disc owners who prefer the
original binary have an appendix in
[`docs/roadmap/15-strategy-report.md`](roadmap/15-strategy-report.md) §9, and it
too uses only a physical disc they own.
