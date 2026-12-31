# Development

## Requirements

- Python 3.10+ (CI runs 3.10–3.13)
- No runtime dependencies. The `dev` extra has `pytest` and `pytest-xdist`.
- A C99 compiler (`cc`) is needed only to build `native/` (CI-only; the Python
  package installs and tests without one).
- Optional: a copy of your own Lomax installation for the integration tests.

## Setup

```bash
git clone https://github.com/szymon-sicinski/lomax-modern
cd lomax-modern
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

## Everyday commands

```bash
python -m pytest tests -m "not realgame" -q -n auto --dist worksteal   # unit tests (no game files)
python -m pytest tests/unit/test_wldscan.py -q                         # one file: no -n
LOMAX_GAME_DIR=/path/to/Lomax python -m pytest tests -m realgame -s
python -m compileall -q src tests
lomax-modern --version
lomax-modern doctor /path/to/Lomax
lomax-modern wldscan /path/to/Lomax/WORLDS/MAIN.WLD
LOMAX_GAME_DIR=/path/to/Lomax python -m lomax_modern wld roundtrip --check
lomax-modern probe-anim-nmy /path/to/Lomax        # structural probe, report only
lomax-modern anim-nmy /path/to/Lomax              # decode the recovered framings
make -C native test                            # build + run the C renderer smoke
```

## Running tests

The documented default is parallel: `-n auto --dist worksteal` (`pytest-xdist`, in
the `dev` extra). It is deliberately not in `addopts`, because starting the workers
costs more than a one-file run saves. Drop `-n` to debug with `-s` or `--pdb`.

- **Sandbox shared by several agents (6 CPUs):** use `-n 3`.
- **Sandbox without xdist:** install it in a venv inside the worktree (`.venv/` is
  git-ignored), and run the tests with that Python:

  ```bash
  python3 -m venv .venv
  .venv/bin/pip install -e ".[dev]"
  .venv/bin/python -m pytest tests -m "not realgame" -q -n 3 --dist worksteal
  ```

- **Realgame:** run the affected files while working, and the whole suite once
  before the PR: `LOMAX_GAME_DIR=/path/to/Lomax python -m pytest tests -m realgame
  -n 3 --dist worksteal`.
- **Review:** a reviewer may rely on green CI for the non-realgame suite on that
  head. They still run the realgame tests the change touches and review the diff.
- **No desktop session (Linux):** `tests/conftest.py` sets `SDL_VIDEODRIVER=dummy`
  when there is no `DISPLAY` or `WAYLAND_DISPLAY`, and makes a private
  `XDG_RUNTIME_DIR` when none is set. Values you set yourself are kept.
- **CI:** `tests.yml` runs on pull requests, and on pushes to `main` and `v*` tags.
  A branch without a pull request gets no run, and neither does a pull request
  that conflicts with its base: merge `main` first.
- **Windows:** `nightly-windows.yml` runs the non-realgame suite on
  `windows-latest`, with SDL2 and SDL2_mixer, every night (02:17 UTC) and on
  demand (`workflow_dispatch`). A scheduled run skips the tests when `main` is
  still at the commit of the last successful run. It publishes nothing and creates
  no cards: the coordinator watches the runs and turns failures into fix cards.

Run times and the measurements behind these rules are in
[test-speed.md](test-speed.md).

### What the run log costs a frame

The limit is 2 % of the frame cost (roadmap 61 §2.7). Two tests in
`tests/unit/test_perf_log.py` cover it:

- **In every run (CI too):** `test_logging_adds_only_bounded_bookkeeping_to_a_frame`
  counts what the frame thread does, with logging on and with `--no-log`. A frame
  may create no log record, format nothing and do no I/O, and the calls and Python
  lines that logging adds are pinned to the measured numbers.
  `test_a_summary_frame_only_enqueues_one_record` covers the frame that writes a
  summary. No result depends on the machine's speed. If you add work to the logged
  frame on purpose, run the benchmark below, then raise `_ADDED_CALLS` or
  `_ADDED_LINES` in the same change.
- **By hand:** the timing benchmark. Run it on an otherwise idle machine, without
  `-n`, after any change to `perf.py`, `runlog.py` or the frame loop:

  ```bash
  LOMAX_BENCH=1 python -m pytest tests/unit/test_perf_log.py -q -s -k within_2_percent
  ```

  It prints both frame costs, the difference in percent and in ms. It is not in CI:
  a shared runner's noise is larger than 2 % of a 1.5 ms frame (about 30 us).
  It also sees what the counts cannot, such as one C call that got slower, or the
  writer thread competing for the interpreter.

## Testing rules

1. **Synthetic fixtures only** in unit tests. `tests/fixtures/synth.py` builds
   chunk containers from scratch; no game bytes ever enter the repository.
2. **Every parser needs a round-trip test** (bytes in == bytes out) before it is
   used for writing anything.
3. **Real-install tests are opt-in** (`-m realgame` + `LOMAX_GAME_DIR`) and must
   skip cleanly when the variable is unset. CI never has game files.
4. **Negative tests matter more than positive ones** for format work: unaligned
   sizes, truncated files, unknown tags, garbage input. All four are covered in
   `tests/unit/test_wldscan.py`.
5. A bug fix comes with a test that fails before the fix.

## Traversal tapes

A tape is our own input, as integers, that must take the hero somewhere (gate G3 of
[roadmap 62](roadmap/62-release-1.0-all-levels-plan.md)). It starts at a level entry, or at a save
that is replayed from one; it cannot place the hero. The format is in the docstring of
`src/lomax_modern/engine/tape.py`; tapes live in `tests/data/tapes/`.

```bash
python -m lomax_modern.engine.tape tests/data/tapes/mine.json --game-dir /path/to/Lomax
```

A path may also be a folder (its `*.json`, not its subfolders). Exit code: 0 all passed, 1 a tape
failed, 2 a tape could not run. `tape.solve_tape` writes an `Exit` route from the `solve` search
(enemies off), and `tape.tape_from_witness` converts a `solve --out` file.

The committed tapes cross the built traversal kinds on 0.0-5.1; which tape covers what, and what
they found, is in [gates.md](gates.md).

Recordings of real play (`play --record-tape`), replayed with the enemies on as full level
tests, are in [recordings.md](recordings.md). The same command lists and runs them.

## Gates

One command runs gates G1-G5 of [roadmap 62](roadmap/62-release-1.0-all-levels-plan.md) §5 for a
list of levels and prints one table:

```bash
LOMAX_GAME_DIR=/path/to/Lomax PYTHONPATH=src python3 scripts/gates.py --levels 2.1 3.0 5.0
```

`--gates G1,G3` runs a subset, `--json FILE` also writes the results (the G5 cells are in the G5
entries). Exit status: 0 with no `FAIL`, 1 with a `FAIL`, 2 when the gates could not be run. A
`SKIP` does not fail the run, and always says why. The command only reads the game folder. G6 is CI;
G7 is hand-play.

| Gate | `PASS` means | `SKIP` |
|---|---|---|
| G1 | no playfield placement without a handler, and the level's row in `research/data/all-levels-census.csv` is current | `MAP` and `TITLE` (their screens drive them) |
| G2 | every placement of every hero plane is seen or allow-listed ([`drawaudit.py`](../src/lomax_modern/engine/drawaudit.py)); a `Flash` is waited for and the `Airship` panned to | never |
| G3 | every tape of the level in `tests/data/tapes/` passes, and one of them reaches the level end | no tape; no tape to the level end |
| G4 | the three checks of [demo-replay.md](demo-replay.md) | no recording; recording not yet measured in the original |
| G5 | all four cells (320 and 426 px, upscaling off and 2x, 900 ticks) have mean <= 14 ms and p99 <= 20 ms (D6) | never |

### Recorded run: 2.1, 3.0, 5.0 (M0 exit)

2026-12-31, the command above, the sandbox (cgroup quota of 6 CPUs, load about 3), Python 3.14,
74 s: **15 `PASS`, 0 `FAIL`, 0 `SKIP`**.

| Level | G1 placements / missing | G2 seen / allowed / failed | G3 tape ticks | G4 death tick (engine / original); progress, end off in px | G5 worst mean / p99 in ms |
|---|---|---|---:|---|---|
| 2.1 | 10 / 0 | 31 / 25 / 0 of 56 | 3101 | 2616 / 2616; 3, 2 | 6.35 / 11.26 |
| 3.0 | 112 / 0 | 58 / 54 / 0 of 112 | 6334 | none / none; 4, 2 | 5.79 / 9.29 |
| 5.0 | 58 / 0 | 36 / 22 / 0 of 58 | 3303 | none / none; 3, 1 | 5.74 / 11.39 |

G5 per cell, mean / p99 in ms, against D6's 14 / 20:

| Level | 320 off | 320 2x | 426 off | 426 2x |
|---|---|---|---|---|
| 2.1 | 3.20 / 4.44 | 5.23 / 9.16 | 3.43 / 4.98 | 6.35 / 11.26 |
| 3.0 | 5.79 / 8.10 | 4.30 / 7.60 | 2.67 / 4.02 | 5.17 / 9.29 |
| 5.0 | 5.74 / 8.38 | 4.53 / 8.30 | 2.87 / 4.55 | 5.68 / 11.39 |

These timings are the sandbox's. D6 also asks for the maintainer's machine, which was not measured.
G5 depends on the host's load, so do not run it beside a test suite.

### How a level-wiring card uses this

Run the command with the card's levels and paste the table. To turn its rows green: **G1**
regenerate the CSV (`scripts/census_all.py`) and lower the level's `EXPECTED_MISSING` in
`tests/integration/test_census_all_real.py`; **G2** fix the drawing, or allow-list a placement with
its reason; **G3** commit `route-S.K.json` and one tape per traversal object of the level (and name
them in `test_tapes_real.py`; the gate cannot tell that an object has no tape, so compare with the
CSV's `traversal` column); **G4** where there is a recording, measure it in the original and add it
to `ORIGINAL` in `engine/demo_gate.py`, never by widening a tolerance; **G5** report a `FAIL` with
its cell. A card that wires a level does not lift the world's cap by itself: the caps are the table
`WORLD_CAPS` in [`worldcaps.py`](../src/lomax_modern/worldcaps.py). `MODELLED_LIMIT` rises to the
world's end once its levels load; `passed_gates` is set only when the whole world has passed every
gate.

## Testing controllers

No test needs a controller. Three layers, all without game data:

- **Pure:** `pad.PadState` (events to pad ids) in `tests/unit/test_pad.py`, and the
  vibration core `rumble.py` with `RecordingSink` in `tests/unit/test_rumble.py`.
- **Fake SDL:** `tests/unit/test_controller.py` has `_FakeLib`, a stand-in for the
  SDL library. The real `Window.poll_input` runs over it: put raw events in
  `lib.queue` (`_button`, `_axis`, `_focus`; `lib.unplug`). `test_hotplug.py` drives
  the map, the dialogs, a level and a bonus level this way, `test_title_pad.py` the
  title, `test_rumble_play.py` the `play` wiring.
- **Virtual pad (opt-in):** SDL's own virtual joystick, through the real library.
  It needs SDL2 2.0.14 or newer and loads the real SDL, which may also open pads
  plugged into the machine:

```bash
python -m pytest tests -m "not realgame" -q -k "pad or controller or hotplug or rumble"
LOMAX_VIRTUAL_PAD=1 SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
    python -m pytest tests/unit/test_hotplug_virtual.py -q -rs
```

`tests/integration/test_play_rumble_real.py` (`-m realgame`) runs `play --rumble
medium` headless on your install. It shows the wiring runs, not that anything
vibrates. None of these says how a real pad or receiver behaves.

The strengths and lengths of the vibration table are constants in
`src/lomax_modern/rumble.py` (`PATTERNS`, `INTENSITY`).

## Adding a format parser

Use this order, and stop at the first step that fails:

1. Add a synthetic fixture that encodes the documented layout.
2. Extend the scanner so the fixture is detected with `confirmed-chain`.
3. Verify the hypothesis against a real file with `wldscan`; record what you
   saw in `docs/file-formats.md` (change **H** → **V** with the evidence).
4. Only then decode payloads, behind a function that validates lengths instead
   of trusting them.
5. Add a byte-exact rebuild test.

## Game files (local only)

Game data must never enter this repository, so it lives in a sibling tree that
is not a git repository at all:

```
$HOME/projects/
├── lomax-modern/            the repository (this)
└── game-files/              not a repo, not publishable
    └── lomax-modern/        one folder per repository
        └── pc-retail/       LOMAX.EXE, WORLDS/, SFX/, AMBIENT/, JINGLES/,
                             DEMOS/, GAME.TXT  (an unpacked install)
```

One slot, because the game data has one input: an unpacked directory. A disc image
is not a source of game data — there is no image slot, no mounting step and no
extraction step (see the [runbook](runbook.md) §3 and
`docs/roadmap/15-strategy-report.md` §8). The one exception reads in place: the
user's own cue/bin for CD-audio music ([music.md](music.md)).

Create a slot for a new project (never inside a checkout):

```bash
scripts/new_game_folder.sh lomax-modern pc-retail
```

Point the tools at the variant folder, not at the slot root:

```bash
export LOMAX_GAME_DIR="$HOME/projects/game-files/lomax-modern/pc-retail"
lomax-modern doctor "$LOMAX_GAME_DIR"
python -m pytest tests -m realgame -s
```

Verify the guarantee before adding data:

```bash
git -C "$HOME/projects" rev-parse --show-toplevel   # must fail: not a repo
```

Three independent layers keep it unpublished: the tree is outside every
working copy, every slot has a `.gitignore` containing `*`, and this
repository's own `.gitignore` covers `game-files/`, `gamedata/`, `GAMES/` plus
the data extensions.

## Launcher architecture

`src/lomax_modern/launcher/`: `core.py` holds every decision (settings,
install validation, autodetect, detection report, the `play` command line) and
never imports tkinter; `gui.py` is a thin tkinter/ttk view, imported only inside
`launcher.run` when a window is wanted. Importing `lomax_modern.launcher` must
not load tkinter (a test checks this in a clean interpreter).

**Play runs a subprocess**, not an in-process `cmd_play`:

- the SDL window and audio get their own process, so a game crash or
  `SystemExit` cannot kill the launcher;
- the tkinter and SDL event loops would conflict in one process;
- the game's output is captured through a pipe (log pane and the launcher's session log);
- a frozen build can do the same by re-executing its own executable.

Normally the command is `sys.executable -m lomax_modern play ...`. When
`sys.frozen` is set (PyInstaller) it is `sys.executable play ...` without
`-m lomax_modern`: the frozen executable's entry point must dispatch its
arguments to `lomax_modern.cli.main` (which also opens the launcher when there
are none). Because the game writes into the launcher's pipe, closing the
launcher ends a running game.

The `textbox` setting is passed to `play` as `--textbox <look>` in the modern
profile (always explicitly) and not at all with `--authentic`; a test compares
`TEXTBOX_STYLES` with the real `play --textbox` choices. A stored `"textbox":
"original"` (written by the FL61/FL77 build, never applied) loads as the default.

**Tests** (`tests/unit/test_launcher_*.py`) need neither tkinter nor a display.
The one GUI smoke test skips without them; run it with
`xvfb-run -a env PYTHONPATH=src python3 -m pytest tests/unit/test_launcher_cli.py -k smoke`
on a Python that has tkinter. CI does not cover the window itself, Windows
paths on real Windows, or a frozen build; the workflow is unchanged.

## Building the bundle

The binary bundle (a PyInstaller one-folder build, FL62) is made by one script, the
same one CI runs:

```bash
python -m pip install -e . -r build/requirements-build.txt
python scripts/build_bundle.py --smoke              # Linux: needs tkinter + libSDL2/libSDL2_mixer
python scripts/build_bundle.py --sdl-dll-dir DIR --windowed --smoke   # Windows
```

`--sdl-lib-dir DIR` points the Linux build at a folder holding `libSDL2-2.0.so.0` and
`libSDL2_mixer-2.0.so.0` instead of resolving them with `ldconfig -p`. Work files go to
`.bundle-work/`, the bundle and its archive (`.tar.gz`, `.zip` on Windows) to
`dist-bundle/`; both are git-ignored.

- **What it contains:** two executables built from `build/lomax-modern.spec`:
  `lomax-modern` (console) and `lomax-modern-launcher` (windowed on Windows); both
  start the same entry (`build/lomax_modern_entry.py`, `cli.main`), because the launcher
  starts the game by re-running its own executable with `play ...`. Beside them:
  `SDL2` and `SDL2_mixer` (and, on Linux, the non-system libraries `ldd` lists for
  the mixer), `LICENSE`, `THIRD_PARTY_NOTICES.txt`, `licenses/` and a three-line
  `README-FIRST.txt`. No game data: the script fails on any `*.wld *.wav *.bin *.cue
  *.img` or on an `.exe` other than the two above.
- **How libraries are found:** `lomax_modern/_sdl_lib.py` looks in the bundle first
  (`sys._MEIPASS`, then the executable's folder), then at `ctypes.util.find_library`.
  On Windows it also calls `os.add_dll_directory` for the bundle folder.
- **Windowed exe:** with no console, `sys.stdout`/`sys.stderr` are `None`; the entry
  replaces them (`_console.ensure_std_streams`) and writes to `launcher.log` in
  `%LOCALAPPDATA%\lomax-modern` (`$XDG_STATE_HOME/lomax-modern` elsewhere). It is
  appended to and is separate from the run logs
  ([runbook](runbook.md#9-sending-a-log)).
- **Smoke test (`--smoke`):** runs the built `lomax-modern` on synthetic fixtures
  (`build/smoke_fixtures.py`): `--version`, `launcher --report` (expects `Install: OK`),
  `cdinfo` on a generated cue/bin, and `play --seconds 2` with the `dummy` SDL video and
  audio drivers.
- **CI:** `.github/workflows/build.yml` (manual run, or a `v*` tag) builds on
  `windows-latest` and `ubuntu-22.04` (glibc 2.35 is the Linux floor) and uploads the
  archive as an artifact for 14 days. It publishes nothing. Windows SDL DLLs come from
  the official zips, verified against pinned SHA-256 digests in the workflow.
- **Not covered:** nothing here was run on a real Windows machine by the author; no
  real window or sound device is used (the `dummy` drivers); the GUI is not shown in
  CI; on Linux the bundled SDL copy is not distinguishable from a system one in the
  smoke run (the container `ldd` step checks that its dependencies resolve).

## Style

- Standard library first; `pathlib` over `os.path`; type hints on public
  functions; dataclasses for records.
- Keep the CLI honest: exit code `2` for usage errors, non-zero for "nothing
  found", `0` for success.
- Never print file contents. Print sizes, counts, offsets and hashes.

## Logging rules

The run log is written by `src/lomax_modern/runlog.py`; what a user sees of it is
in the [runbook](runbook.md#9-sending-a-log).

- **Use `log`, not `print`, for diagnostics.** Take
  `log = logging.getLogger(__name__)` so the logger sits under `lomax_modern`
  (`cli.py` names it `lomax_modern.cli`). A command's result stays a `print`. In
  `cli.py`, send an error, warning or note through `_diag`, which logs and prints
  it.
- **No `print` in hot paths** (the tick, the draw, the present).
- **No per-frame lines**, at any level. Log changes (a level start, a save) or an
  aggregate over an interval, as `perf.py` and `logfacts.py` do.
- **Lazy `%`-args:** `log.info("level %d", n)`, never an f-string. The writer
  thread formats the record later, so do not mutate an argument after the call.
- **Guard hot-path and costly calls** with `log.isEnabledFor(logging.DEBUG)`.
- **Never log file or save contents**, or environment variables outside
  `redact.ENV_ALLOWED` and `LOMAX_*`.
- **Redaction also hits words:** a user name of three or more characters is
  replaced inside them. A test of log text reads the real log file, because
  `caplog` is not redacted.
- After a change near the frame loop, see
  [what the run log costs a frame](#what-the-run-log-costs-a-frame).

## Commits and PRs

Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`). One topic
per PR; research changes and code changes in separate PRs when possible.
For user-visible changes, add a fragment under `changelog.d/` (see
`changelog.d/README.md`); do not edit `CHANGELOG.md`; the release step runs
`scripts/changelog_assemble.py`.

## Local checks before pushing

```bash
python -m compileall -q src tests
python -m pytest tests -m "not realgame" -q
grep -rn "LOMAX.GAME\|\.WLD" --include="*.py" tests | head   # sanity: fixtures only
git status --short
```

## Repository layout
```
runbook.md        the long-form guide: manifest, config, examples, exit codes
docs/demo.md           the alpha in seven commands, with the output each printed
examples/demo.sh       runs those seven against your own copy, into ./demo-out
docs/architecture.md   layering, the windowed-presenter plan, clean-room boundary
docs/demo-replay.md    the original's recordings replayed: tolerance rules and results
docs/file-formats.md   what is known about .WLD / CELL / TTAB / MAP / ANIM / NMY
docs/roadmap/          milestones, releases, risks, budget
docs/research/         the research deliverables (read in order)
src/lomax_modern/      CLI, engine core, renderer, scaler, presenter, config,
                       install gate, conformance harness
native/                C99 hot path + golden smoke test
tests/                 unit tests on synthetic fixtures + opt-in real-install tests
```

## Research documents
1. [Platform assessment](research/01-platform-assessment.md) — what the
   binary actually is, and what that rules out.
2. [Resolution and display](research/02-resolution.md) — the main question,
   in three layers, with the numbers.
3. [Prior art and licensing](research/03-prior-art.md) — what exists, what
   may be reused, what may not.
4. [Improvement backlog](research/04-improvement-backlog.md) — ranked, with
   effort and risk.
5. [Open questions](research/05-open-questions.md) — what needed a real
   installation to answer, and which are now answered.
6. [Measurements and improvements](research/06-measurements-and-improvements.md)
   — what a retail install actually contains.
7. [Sources](research/sources.md) — every claim's provenance.

## What this repository is not
- Not a game download, and it contains **no game assets**.
- Not a CD-check bypass, and it does not patch or redistribute `LOMAX.EXE`.
- Not a fork of `Lomax+` (that project has no licence; see
  [`docs/research/03-prior-art.md`](research/03-prior-art.md)).
- Not a finished engine: the playable part is the demo described in the README.

## Why this exists
The question the project starts from: *what can actually be improved in Lomax
today, and which improvements are still missing?* The headline answer is in
[`docs/research/02-resolution.md`](research/02-resolution.md):

- **The game is Windows-only, Win32 + MFC 4.2 + DirectDraw 7**, with an optional
  Direct3D 3 path. It is not a DOS game, so DOSBox is the wrong tool.
- **The internal resolution is hard-coded at 320x240** (8 or 16 bpp, 256-colour
  palettes). Height is effectively locked; only width can grow, and the level
  data does not impose a 512 px ceiling: of the 104 planes, 16 are narrower than
  432 px, 18 than 512 px and 24 than 640 px — beyond 512 the binding constraint
  is the engine, not the data ([measurements](research/06-measurements-and-improvements.md)).
- **The widescreen/high-refresh space is occupied** by a closed-source project,
  `Lomax+`. Competing feature-for-feature is not a good use of effort.
- **What is still open**: an open-source, Linux/Wine-usable presentation layer
  with pixel-art filters; a documented asset pipeline for the `.WLD` files; and —
  as a spike, not a promise — higher-resolution internal rendering.

## Tooling and engine status
| | State |
|---|---|
| Read the game's data (`.WLD` worlds, `CELL`/`TTAB`/`MAP` tiles, `ANIM`/`NMY` sprites, audio headers) | **works**, read-only |
| Decode tile art to PNG sheets | **works** (`export`) |
| Headless engine slice: map, collision, 60 Hz tick, 16-bit frame | **works** (`slice`) |
| Present the frame at an integer scale, modern or authentic profile | **works**, writes a PNG (`present`) |
| Fold a frame sequence into one looping animated GIF | **works** (`gif`) |
| Conformance harness: depth 16 vs 24, transparency, integer scale | **works**, `PASS 10/10` |
| A window you can watch | **works** (`window`) — a live SDL2 window that letterboxes the 60 Hz frame with a HUD |
| Keyboard input | **works** (`play`) — arrows/WASD + Space to move/jump, `E` to throw the helmet; a game controller and vibration too ([usage](usage.md#game-controllers), not tried on real hardware); rebinding does not exist |
| Sound effects | **works** (`play`) from your install's `SFX/*.WAV`; the level-complete and game-over jingles too; ambience is **not yet** played |
| Music | **works** (`play`): each level's own CD track, from your own cue/bin disc image; none is bundled |

## Conformance harness and native renderer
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
