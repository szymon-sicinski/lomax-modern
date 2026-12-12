# Development

## Requirements

- Python 3.10+ (CI runs 3.10–3.13)
- No runtime dependencies. `pytest` is the only dev requirement.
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
python -m pytest tests -m "not realgame" -q     # unit tests (no game files)
python -m pytest tests -q                       # same, realgame skipped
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
- the game's output is captured through a pipe (log pane and `launcher.log`);
- a frozen build can do the same by re-executing its own executable.

Normally the command is `sys.executable -m lomax_modern play ...`. When
`sys.frozen` is set (PyInstaller) it is `sys.executable play ...` without
`-m lomax_modern`: the frozen executable's entry point must dispatch its
arguments to `lomax_modern.cli.main` (which also opens the launcher when there
are none). Because the game writes into the launcher's pipe, closing the
launcher ends a running game.

`core.TEXTBOX_FLAG_AVAILABLE` is `False` (TODO, FL58 / PR #162): the `textbox`
setting is stored but not passed to `play`, and its combobox is disabled.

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
  `%LOCALAPPDATA%\lomax-modern` (`$XDG_STATE_HOME/lomax-modern` elsewhere).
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

## Commits and PRs

Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`). One topic
per PR; research changes and code changes in separate PRs when possible.
`CHANGELOG.md` gets an entry under `## [Unreleased]` for user-visible changes.

## Local checks before pushing

```bash
python -m compileall -q src tests
python -m pytest tests -m "not realgame" -q
grep -rn "LOMAX.GAME\|\.WLD" --include="*.py" tests | head   # sanity: fixtures only
git status --short
```
