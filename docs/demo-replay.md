# Demo replay: how far the engine agrees with the original (gate G4)

> **Status: proven on the three.** 2.1, 3.0 and 5.0 pass all three checks. 5.0 failed two of them until
> 2026-12-30, when the walkers' look-ahead was corrected (Q127).

Roadmap 62 §5.3 asks for three checks per recording, without any original frame. The test is
`tests/integration/test_demo_replay_real.py` (opt-in, `LOMAX_GAME_DIR` with `DEMOS/`):

```text
python -m pytest tests/integration/test_demo_replay_real.py -m realgame -q
```

The three replays take about 5 s together [M: 2.4 s, 1.1 s, 1.0 s on the sandbox host].

## How a recording is replayed

The level is built as a fresh start (the trapdoor entry), also for 2.1, which is sub-level 1: a demo
is started by a reset, not by an `Exit` (`file-formats.md` §2.70.f). The weapon selection is the
playlist entry's (2.1: 0, 3.0: 0, 5.0: 1). Script tick 0 is the recording's tick 1
(`engine/demo.py`), and the engine runs to the tick at which the original's demo ends.

**Left/Right and Up/Down priority** (§2.28.a) is not applied to a recording. That priority is in the
code that builds the held word from the keyboard; the demo poll puts the recorded word in its place
(§2.70.f [V]). None of the 14 recordings holds both of a pair (`test_demo_real.py`), so it could not
change these results either way.

## The original's side

The original numbers were measured by running `LOMAX.EXE` under Unicorn (real loader, level build,
tick loop and input poll; the harness of §2.70), with the playlist index at entries 1, 3 and 5
[M]. The way-out ticks came out as the table of §2.70.f has them: 2,765, 2,166 and 1,864. The
harness loads the user's own executable and is not in the repository; only integers were copied.
Positions are the hero's feet in pixels. A few of them per level, with the engine's beside them,
are in [`research/data/demo-replay.csv`](research/data/demo-replay.csv).

## The rules

The constants and the original's numbers are in `engine/demo_gate.py`, which the test and
the [gate command](development.md#gates) share.

| Constant | Value | Check | Why this value |
|---|---:|---|---|
| `DEATH_TICK_TOLERANCE` | 6 ticks | the hero dies when the original's does, or not at all | measured difference 0; 6 ticks are a tenth of a second |
| `END_TOLERANCE_PX` | 16 px per axis | feet at the last tick the hero is alive | one map cell; measured at most 2 |
| `PROGRESS_TOLERANCE_PX` | 16 px per side | the box (min x, max x, min y, max y) the feet sweep while alive | one map cell; measured at most 4 |

"Progress" is the swept box and not the largest x, because 3.0 and 5.0 are climbed, and their
recordings run both ways. "End" is the last tick alive: on 2.1 that is where the recording's run
stops, and what the dead body does afterwards is a separate difference (below).

The engine's random numbers are not the original's, so these are tolerances and not equality. A
recording that fails them is a finding; the values are not to be widened to make it pass.

## Measured

| Level | Death tick, original / engine | Last tick alive, original | engine | Swept box (min x, max x, min y, max y), original | engine | Largest difference per tick while alive (x, y) |
|---|---|---|---|---|---|---|
| 2.1 | 2,616 / 2,616 | (224, 413) | (222, 411) | 43, 836, 90, 413 | 40, 834, 89, 411 | 8, 9 |
| 3.0 | none / none | (504, 1299) | (505, 1297) | 58, 572, 1283, 2048 | 62, 573, 1284, 2048 | 4, 9 |
| 5.0 | none / none | (238, 1152) | (237, 1151) | 99, 709, 1152, 2640 | 96, 708, 1151, 2640 | 10, 6 |

## Where they parted

- **5.0, a `Barrel` (Q127, fixed).** The engine's `Barrel` (placed at (394, 1392)) turned round at the foot of a
  slope, about tick 1,466; the original's walks up it (x 313, y 1,346 at tick 1,600). The hero bounced off ours at
  tick 1,599. The original's look-ahead compares each column with the floor of the column before, ours compared it with
  the walker's own y ([`file-formats.md`](file-formats.md) §2.57.o). Our barrel is now on the same pixel at all
  eight ticks of the table, and a test checks four of them.
- **2.1, the body after a pit death (Q128, fixed here).** The original's body keeps its horizontal speed, slows down
  and rests at x 257; ours stopped at 225 and now rests at 255. Where the camera stops at the plane's
  bottom the hero is below the plane when he dies, and there ours still stops (Q128).

## What this does not prove

Three recordings cover the objects their routes pass. The nine levels not yet modelled may meet
other differences. A route that agrees is not a picture that agrees (roadmap 62 §5.1).
