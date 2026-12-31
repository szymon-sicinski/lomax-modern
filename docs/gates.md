# Gates

The verification gates of [roadmap 62](roadmap/62-release-1.0-all-levels-plan.md) §5. This page
records what has been run.

## G3: crossing by input, levels 0.0-5.1

Each tape is our own key words as integers, starts at a level entry (or a save replayed from one),
has no teleport, runs with **enemies off** and must not die. It proves that input crosses the
geometry and the object, not that a level can be won. Format and runner:
[development.md](development.md#traversal-tapes).

```bash
LOMAX_GAME_DIR=/path/to/Lomax python -m pytest tests/integration/test_tapes_real.py -m realgame -q
```

The 17 tapes and six "without the object, the tape fails" controls take about 20 s on one core.

### Kinds

| Kind | Level | Tape (`tests/data/tapes/`) | Ticks |
|---|---|---|---|
| `Exit` zone | 0.0 | `route-0.0.json` | 2201 |
| `Finish` lift | 0.2 | `route-0.2.json` | 3049 |
| `Jumppad` | 0.0 | `jumppad-0.0.json` | 138 |
| `Magic box` cannon | 3.2 | `magicbox-3.2.json` | 122 |
| `Bridge` portal | 2.0 | `bridge-2.0.json` | 636 |
| Airship, kind 0 | 5.1 | `route-5.1.json` | 2626 |
| `Pinball` | — | none, see finding 1 | — |

`Skylift` and `Superpad` are not built yet (milestone M2).

### Routes

| Level | Ends at | Ticks | Level | Ends at | Ticks |
|---|---|---|---|---|---|
| 0.0 | `Exit` | 2201 | 2.1 | `Finish` (deeper plane) | 3101 |
| 0.1 | `Exit` | 2918 | 3.0 | `Exit` | 6334 |
| 0.2 | `Finish` | 3049 | 3.1 | `Exit` | 1576 |
| 1.0 | `Exit` | 3509 | 3.2 | `Finish` | 2916 |
| 1.1 | `Exit` | 4864 | 4.0 | `Finish` | 13236 |
| 1.2 | `Finish` | 5598 | 5.0 | `Exit` | 3303 |
| 2.0 | `Exit` | 6892 | 5.1 | Airship defeated | 2626 |

A route is *a* way through, found by machine. It is not a short or a natural one.

`route-0.0` is the output of `tape.solve_tape`. The other 13 are not: `solve_tape` found no route
for them (finding 2), so they come from a one-off best-first search over the engine's own saved
states, which is not part of the repository. The three short kind tapes are cuts of such routes,
each starting at a recorded save.

### Findings

Engine behaviour was not changed for any of these.

1. **`Pinball` cannot be crossed on 0.0-5.1.** The only placement, on 5.1 at (324, 109), is never
   spawned, and 5.1's `Airship` builds no ball ([file-formats.md](file-formats.md) §2.63.d). The
   swing law in `engine/finale.py` is not wired into any level. This is what §2.63.d says the
   original does, so it is a gap in coverage, not a defect.
2. **`solve_tape` cannot generate most routes.** With a 600 s limit per level it found 0.0 only
   (after 310 s). It found none on 0.1, 1.0, 1.1, 3.0, 3.1 and 5.0 (time limit) or on 2.0
   (reachable space exhausted), and it has no target on 0.2, 1.2, 2.1, 3.2, 4.0 and 5.1, which
   have no `Exit` placement. M2 cannot rely on it for new `Finish` levels.
3. **The hero can leave level 3.1 (800 × 1360, plane 7) by input**, enemies off, without dying.
   From the entry, one key list puts his feet right of the level at (802, 729) on tick 1411, on
   the ground. Another puts them above the top at (886, -2) on tick 4156. No committed tape does
   either. Not compared with the original, so it is not yet known whether this is a port defect.
