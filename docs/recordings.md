# Recordings: real play as full level tests

A recording is what you pressed on each tick of one level attempt. Replaying it through the
engine, with the enemies on, must end exactly as your play did. It complements the hand-made
traversal tapes of [`development.md`](development.md#traversal-tapes).

## Record

```bash
python -m lomax_modern play "/path/to/Lomax" --record-tape
```

It is off by default, works with keyboard and pad, and shows a red `REC` mark in the bottom
right corner while an attempt is being recorded. One file is written per **level attempt**:

| Ends with | `outcome` |
|---|---|
| the `Exit`, the `Finish` lift, the 5.1 defeat, a bonus level's lift | `completed` |
| the game over; a bonus level lost to a pit or the clock | `died` |
| Esc, window close, `--seconds`, an error | `quit` |

A death that leaves a life does not end the attempt: the level is rebuilt and recording goes
on. An `Exit` or `Finish` that leads on closes one file and opens the next.

To record one level without touching the save, start it directly:

```bash
python -m lomax_modern play "/path/to/Lomax" --section 2 --sublevel 1 --record-tape
python -m lomax_modern play "/path/to/Lomax" --bonus 1 --record-tape
```

A direct start of a later sub-level is the walk-in arrival with a new game's equipment.

Files go to the per-user folder next to the logs: `%LOCALAPPDATA%\lomax-modern\recordings` on
Windows, `~/.local/state/lomax-modern/recordings` on Linux (`$XDG_STATE_HOME` if set), or the
folder named by `LOMAX_RECORDINGS_DIR`. A folder inside the game folder is refused. Files are
written atomically. A failed write prints a line and the game goes on.

## List and replay

```bash
python -m lomax_modern.engine.tape --list                       # the recordings folder
python -m lomax_modern.engine.tape --game-dir /path/to/Lomax    # replay all of it
python -m lomax_modern.engine.tape FILE... --game-dir DIR
```

A failure names the first tick that differs. The hero is checked on every tick; enemies, camera
and inventory every 60 ticks, so a difference that only they show is placed in a 60-tick window.
The completion tick, the deaths, the outcome and what the hero ends with are checked too.

## In the launcher

The launcher's debug options have **Record my play**, the list of recordings with Verify, Delete,
Open folder and Export, and the levels still without a completing recording, each with a
**Record** button: see [usage](usage.md#record-my-play-and-manage-recordings). Recording changes
nothing about saving; a level started directly never reads or writes the save.

The exported zip is what to hand over for tests. Each file in it is rebuilt from the format's own
fields (numbers, flags, level and world names, profile, platform, build id) and named
`<level>-<date>-<time>-<outcome>.json`; anything else in a file or its name stays behind.

From a shell, including the bundle:

```bash
lomax-modern verify-recordings --game-dir /path/to/Lomax FILE...
```

It prints one JSON line per file (`passed`, `failed_tick`, `reason`; `passed` is `null` when the
level cannot be loaded) and exits 1 unless all pass.

## Make a recording a committed test

1. Play the level to its end with `--record-tape`; the file name ends in `-completed`.
2. Replay it once: it must pass.
3. Copy it to `tests/data/tapes/playthroughs/`, named after the level (`2.1.json`).
4. Run `LOMAX_GAME_DIR=... python -m pytest tests/unit/test_playthroughs_realgame.py`.

The file holds only integers, level and world names, option names and the build id: no game
data, no path, no user name. It is safe to commit. These tests need the game, so agents and
developers run them; GitHub CI does not. CI runs the synthetic recordings of
`tests/unit/test_recording.py`: on Linux for every pull request, on Windows in the nightly run.

## When to re-record

A recording holds input, not positions. It stops matching when a change alters what a tick
does on its path: a physics, enemy, camera or trigger fix, or a different start state. That is
the test working. If the change is intended and the replay differs because of it, record the
level again and replace the file. If it is not intended, the reported tick is where to look.
A new release alone does not need a new recording: the build id is information only.

## What changes the simulation

| Setting | Effect | In the file |
|---|---|---|
| `--widescreen` | **yes**: the camera and the spawn windows follow the view width | `view_w` |
| `--section` / `--sublevel` / `--bonus`, map | the start state and the carried equipment | `entry`, `carried`, `load` |
| `--skip-entry` | the start state | `entry.skip_entry` |
| `--debug-*` | lives and equipment | `debug` |
| `--modelled-through` | whether a level leads on | `has_next`, `has_next_section` |
| `--sprite-scale`, skipped draws at low frame rate | none: every tick is recorded | `sprite_scale` (information) |
| `--authentic`, `--textbox`, filters, sound, music | none | `profile` (information) |
| `--keys`, keyboard or pad | none: the words are recorded after mapping | |
| Esc question, window dialogs | none: no tick runs while they are up | |
| weapon wheel | runs on ticks, recorded as `select` | `keys` |

The title and map screens are not level play and are not recorded. The random streams of the
engine start from fixed seeds with every level, so there is nothing else to save.

## File format (`lomax-recording`, version 1)

JSON. `keys` is the key words of [`tape.py`](../src/lomax_modern/engine/tape.py) as
`[word, ticks]` runs. `hero` holds one 16-bit check per tick, `world` one 32-bit check per 60
ticks, `start_check` and `end_check` one each. `deaths` and `completed_tick` count ticks from 1.
The full list of fields is what `parse_recording` in
[`recording.py`](../src/lomax_modern/engine/recording.py) checks. A level takes about 6 bytes
per tick: roughly 100 KB for five minutes.

## For the launcher

`lomax_modern.engine.recording` offers `playable_levels(table)` (story, boss and bonus levels
with the `play` arguments that record each), `level_coverage(table)` (local recordings and
committed playthroughs per level), `list_recordings(folder)` and `recordings_dir()`. The
launcher's own coverage (`launcher/recordings.py`) is stricter than `level_coverage`: a
recording counts only once it has replayed on the running build.
