# Scripts

Helper scripts for contributors. Nothing here is shipped in the package.

- `new_game_folder.sh <repository-name> [variant ...]` — creates a local-only
  game-data slot next to the repository (`$HOME/projects/game-files/<repo>/`),
  outside every git working tree, and refuses to run if the target would sit
  inside one. See [`docs/development.md`](../docs/development.md#game-files-local-only).
- `measure_worlds.py <game_dir> [--json PATH] [--quiet]` — the Phase 0 probe:
  chunk sequence and counts, plane-width histogram per section, audio formats,
  `GAME.TXT` and `DEMOS` structure. Thin wrapper over
  `lomax_modern.measure`; read-only and prints no asset bytes.

- `geometric_reachability.py <game_dir> [--world MEDIEVAL]` — plan 47 R1: a
  breadth-first search of the engine's own `step_player` on the collision grid
  only (no objects, no enemies); says whether `Start` reaches `Exit` on geometry
  alone. Read-only; prints counts and coordinates only.

- `bench_play.py [game_dir] --matrix [--levels S.K,...] [--json FILE]` — gate G5 of
  roadmap 62: frame times per level at 320 and 426 px, sprite upscaling off and 2x,
  with PASS/FAIL; exit status 1 if a cell does not pass. Without `--matrix`, one run
  with a per-phase table. Read-only. See the
  [baseline](../docs/research/data/bench-play-baseline.md).

- `gates.py --levels S.K ... [--gates G1,...] [--json FILE]` — gates G1-G5 of roadmap 62
  as one `PASS`/`FAIL`/`SKIP` table; exit status 1 on a `FAIL`. Read-only. See
  [`docs/development.md`](../docs/development.md#gates).

- `draw_audit.py --game-dir <dir> --section N [--sublevel M]` — gate G2 of
  [roadmap 62](../docs/roadmap/62-release-1.0-all-levels-plan.md) for one level: renders each
  placement with and without it, prints the ones not seen (pixel counts) and the
  sprite clips no draw call used (an upper bound: only the first ticks are drawn).
  Read-only; writes nothing; exit status 1 if a placement is not seen.

- `changelog_assemble.py [--check | --dry-run | --write --version X --date YYYY-MM-DD]`
  — validates the `changelog.d/` fragments and, at release, folds them into
  `CHANGELOG.md`. See [`changelog.d/README.md`](../changelog.d/README.md).

- `make_upscale_examples.py [game_dir]` — UPS-5: renders level 0.0 idle at sprite
  scale None / x2 / x4 and writes the three example screenshots into
  `src/lomax_modern/assets/upscale-examples/` (the only folder it accepts). Takes
  the game folder from the argument or `$LOMAX_GAME_DIR`; never writes in it.
  `--readme` / `--launcher` write the README's full-screen pictures into
  `docs/screenshots/` instead.
  See [`docs/usage.md`](../docs/usage.md#sprite-scaling).

- `census_all.py [game_dir] [--out PATH]` — gate G1 of roadmap 62: one row per
  sub-level (all 47) in `docs/research/data/all-levels-census.csv`, names and
  integers only. Takes the game folder from the argument or `$LOMAX_GAME_DIR`;
  never writes in it.

Planned:

- `check_no_game_data.sh` — fail if a staged file looks like game data
  (`LOMAX.EXE`, `*.WLD`, `*.WAV` over a size threshold, disc images), to catch
  accidents before a commit.
- `measure_worlds.py` — the Phase 0 measurement harness (map-width histogram,
  palette usage, asset counts) once the `WLD` layout is confirmed (LMX-1/LMX-2).

Until then, the CLI covers the workflow:

```bash
lomax-modern doctor /path/to/Lomax
lomax-modern wldscan /path/to/Lomax/WORLDS/MAIN.WLD
```
