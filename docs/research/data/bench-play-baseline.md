# Frame-rate gate (G5): baseline of the 14 finished levels

Recorded 2026-12-30 in the build sandbox, from the retail install (read-only), with the
engine of `main` at `4e84dc0`. Timings only. The gate is D6 of
[the 1.0 plan](../../roadmap/62-release-1.0-all-levels-plan.md): 60 fps with sprite
upscaling off and at 2x, at 426 px (16:9) and 320 px; mean at most 14 ms and p99 at
most 20 ms. This run does **not** cover the maintainer's machine, which has the final
word.

## Command

From a checkout, with `LOMAX_GAME_DIR` set to the install:

```sh
python3 scripts/bench_play.py --matrix --ticks 900 --json bench-play-baseline.json
```

Result: **gate FAIL, 54 of 56 cells pass** (exit 1). Bench time **453 s** (7 min 33 s).

```text
host: 16 CPUs (16 usable, cgroup quota 6), load 10.31 8.60 8.63 at start, 7.51 8.55 8.67 at end, Python 3.14.11
```

## Caveat

The sandbox host is **shared** ([roadmap 56](../../roadmap/56-levels-0.3-to-5.1-milestone.md)
§19.1), and the load average above was higher than the CPU quota. Other work changes
the numbers, so a cell near a limit can pass in one run and fail in the next.

What a cell measures:

- 900 frames of the engine's default scripted input, level entry included, the first
  120 (warm-up) frames included. The script is not a player and visits only part of a
  level.
- No pacing and no audio. SDL2 with the dummy video driver, so conversion, upload and
  flip run, but no real display or GPU is involved.
- One process per cell, so no cache is carried from one cell to the next.

## Table

ms per frame, whole frame. `upscale` is sprite upscaling.

| Level | Width | Upscale | mean | p50 | p99 | max | Verdict |
|---|---:|---|---:|---:|---:|---:|---|
| 0.0 | 320 | off | 6.56 | 6.06 | 11.16 | 13.12 | PASS |
| 0.0 | 320 | 2x | 5.52 | 4.90 | 10.56 | 16.88 | PASS |
| 0.0 | 426 | off | 7.69 | 7.06 | 12.53 | 15.50 | PASS |
| 0.0 | 426 | 2x | 6.28 | 5.37 | 13.80 | 17.30 | PASS |
| 0.1 | 320 | off | 6.85 | 6.43 | 11.05 | 13.58 | PASS |
| 0.1 | 320 | 2x | 5.24 | 4.51 | 10.63 | 14.08 | PASS |
| 0.1 | 426 | off | 7.92 | 7.32 | 12.85 | 13.69 | PASS |
| 0.1 | 426 | 2x | 6.61 | 5.74 | 12.49 | 17.15 | PASS |
| 0.2 | 320 | off | 6.34 | 6.01 | 9.80 | 11.31 | PASS |
| 0.2 | 320 | 2x | 5.05 | 4.47 | 10.54 | 14.19 | PASS |
| 0.2 | 426 | off | 7.29 | 6.89 | 11.82 | 13.40 | PASS |
| 0.2 | 426 | 2x | 6.01 | 5.36 | 12.37 | 18.53 | PASS |
| 1.0 | 320 | off | 4.03 | 3.84 | 6.92 | 7.58 | PASS |
| 1.0 | 320 | 2x | 7.16 | 6.69 | 12.84 | 17.26 | PASS |
| 1.0 | 426 | off | 4.26 | 3.97 | 7.68 | 12.92 | PASS |
| 1.0 | 426 | 2x | 8.25 | 7.62 | 15.44 | 17.74 | PASS |
| 1.1 | 320 | off | 5.02 | 4.41 | 9.61 | 12.21 | PASS |
| 1.1 | 320 | 2x | 8.36 | 7.91 | 15.91 | 18.33 | PASS |
| 1.1 | 426 | off | 5.72 | 5.02 | 10.79 | 12.10 | PASS |
| 1.1 | 426 | 2x | 10.51 | 10.01 | 18.83 | 23.58 | PASS |
| 1.2 | 320 | off | 8.61 | 8.30 | 13.58 | 14.86 | PASS |
| 1.2 | 320 | 2x | 6.47 | 5.82 | 13.16 | 17.71 | PASS |
| 1.2 | 426 | off | 9.32 | 8.87 | 15.40 | 18.35 | PASS |
| 1.2 | 426 | 2x | 6.71 | 5.94 | 13.46 | 17.91 | PASS |
| 2.0 | 320 | off | 4.87 | 4.51 | 9.77 | 12.84 | PASS |
| 2.0 | 320 | 2x | 7.16 | 6.76 | 13.24 | 19.99 | PASS |
| 2.0 | 426 | off | 5.06 | 4.78 | 8.62 | 9.98 | PASS |
| 2.0 | 426 | 2x | 8.86 | 8.26 | 16.23 | 20.24 | PASS |
| 2.1 | 320 | off | 5.06 | 4.91 | 8.53 | 12.36 | PASS |
| 2.1 | 320 | 2x | 7.65 | 7.15 | 13.74 | 18.46 | PASS |
| 2.1 | 426 | off | 5.30 | 5.15 | 8.65 | 11.15 | PASS |
| 2.1 | 426 | 2x | 8.41 | 7.33 | 16.03 | 23.43 | PASS |
| 3.0 | 320 | off | 7.12 | 6.75 | 10.86 | 14.04 | PASS |
| 3.0 | 320 | 2x | 5.92 | 5.27 | 11.35 | 16.62 | PASS |
| 3.0 | 426 | off | 8.82 | 8.36 | 13.74 | 16.85 | PASS |
| 3.0 | 426 | 2x | 6.86 | 5.97 | 13.14 | 15.61 | PASS |
| 3.1 | 320 | off | 6.64 | 6.13 | 10.96 | 12.62 | PASS |
| 3.1 | 320 | 2x | 5.40 | 4.75 | 11.17 | 14.34 | PASS |
| 3.1 | 426 | off | 8.14 | 7.64 | 12.70 | 15.03 | PASS |
| 3.1 | 426 | 2x | 7.20 | 6.59 | 14.47 | 18.52 | PASS |
| 3.2 | 320 | off | 10.84 | 10.49 | 17.65 | 23.81 | PASS |
| 3.2 | 320 | 2x | 11.20 | 10.95 | 18.26 | 19.20 | PASS |
| 3.2 | 426 | off | 12.94 | 12.60 | 20.56 | 26.00 | **FAIL** |
| 3.2 | 426 | 2x | 13.32 | 13.15 | 23.21 | 37.60 | **FAIL** |
| 4.0 | 320 | off | 4.40 | 4.27 | 7.18 | 8.57 | PASS |
| 4.0 | 320 | 2x | 6.26 | 5.68 | 10.87 | 14.48 | PASS |
| 4.0 | 426 | off | 5.05 | 4.87 | 8.70 | 10.50 | PASS |
| 4.0 | 426 | 2x | 7.62 | 6.70 | 13.56 | 22.82 | PASS |
| 5.0 | 320 | off | 7.70 | 7.26 | 12.36 | 16.80 | PASS |
| 5.0 | 320 | 2x | 6.90 | 6.41 | 12.29 | 15.12 | PASS |
| 5.0 | 426 | off | 8.21 | 7.70 | 12.85 | 15.66 | PASS |
| 5.0 | 426 | 2x | 7.13 | 6.40 | 14.08 | 16.45 | PASS |
| 5.1 | 320 | off | 8.83 | 8.66 | 14.19 | 15.42 | PASS |
| 5.1 | 320 | 2x | 9.21 | 9.19 | 14.28 | 17.56 | PASS |
| 5.1 | 426 | off | 9.93 | 9.77 | 14.73 | 20.14 | PASS |
| 5.1 | 426 | 2x | 11.53 | 11.36 | 19.79 | 22.80 | PASS |

## What fails

| Cell | Over the limit | mean |
|---|---|---|
| 3.2, 426 px, upscaling off | p99 20.56 ms (limit 20) | 12.94 ms, inside |
| 3.2, 426 px, upscaling 2x | p99 23.21 ms (limit 20) | 13.32 ms, inside |

No cell fails on the mean. The cause was not investigated (no profile taken).

**Repeatability.** 3.2 was run twice more (`--matrix --levels 3.2 --ticks 900`):

| 3.2 cell | p99 in the baseline | p99, repeat 1 | p99, repeat 2 |
|---|---:|---:|---:|
| 320 px, off | 17.65 | 15.57 | 14.39 |
| 320 px, 2x | 18.26 | 17.02 | 15.94 |
| 426 px, off | 20.56 | 18.73 (pass) | 20.19 |
| 426 px, 2x | 23.21 | 20.84 | 21.25 |

So 3.2 at 426 px with 2x failed in all three runs; with upscaling off it is at the
limit (failed twice, passed once).

**Close to the p99 limit, passing in this run:** 5.1 426 px 2x (19.79), 1.1 426 px 2x
(18.83). They were not repeated.

Some cells are faster at 2x than with upscaling off (for example 0.0 at 320 px). The
reason was not investigated.

## After the 3.2 fix (card t_bf86f47d)

The table above is the engine **before** the fix and is kept as recorded.

**Cause**, from a profile of the 45 slowest frames of 3.2 at 426 px (the last of them
around frames 790-870, where the exit fade runs):

- The fade, with upscaling off: the frame was a Python list, so every fading frame took a
  Python step per pixel (`apply_exit_fade` with `remap`), and so did the conversion for
  the window.
- Stretched bubbles: a new index tuple every frame, so their stamp (and, at 2x, its EPX)
  was rebuilt for every bubble on every frame.
- The fade at 2x already works on byte planes (`fade_rgb`) and was left as it is.

**Fix.** A stretched layer is built once per (art, scale), and a view wider than 320 px is
composed in an array of words with upscaling off too. All 56 cells (14 levels, 320 and
426 px, off and 2x) gave the same hash over every frame of the 900, and the same slice
report, before and after.

p99 in ms, `--matrix --levels 3.2,5.1,1.1 --ticks 900`, before and after alternating on
the same shared host (cgroup quota 6). Both runs are given; load is the 1-minute average
at start and end.

| Cell | before 1 (5.8 to 17.2) | after 1 (16.9 to 12.9) | before 2 (12.9 to 7.7) | after 2 (7.7 to 5.3) |
|---|---:|---:|---:|---:|
| 3.2, 426, off | 22.53 | 10.75 | 32.02 | 6.31 |
| 3.2, 426, 2x | 27.19 | 23.00 | 26.79 | 13.94 |
| 5.1, 426, 2x | 47.48 | 27.44 | 20.40 | 18.67 |
| 1.1, 426, 2x | 25.33 | 23.14 | 15.36 | 15.27 |

`after 2` passed 12 of 12 cells. The full matrix that followed it (load 5.3 to 6.2) passed
53 of 56: 2.1 failed three cells (p99 21.43, 21.53, 29.53), and 2.1 alone then passed 4 of
4 twice, before and after the fix (after: 14.46 and 14.34 at 426 px 2x). Two later full
runs, under other work on the host, failed in most levels; they say nothing about the
engine. So a single clean 56 of 56 run was **not** recorded here.

**5.1 at 426 px 2x is not helped by this fix and stays at the limit.** It read 17.8 to
19.6 ms in the calmer runs after the fix (19.79 in the baseline), but 20.3 to 22.3 ms in
later ones. Three alternating pairs at load 7 to 12 gave, before / after: 20.24 / 21.10,
20.60 / 20.64 and 20.56 / 20.28 ms, over the limit on both sides.
