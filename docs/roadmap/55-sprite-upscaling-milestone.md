# 55. Milestone: sprite upscaling (EPX) with a launcher choice None / x2 / x4

> **Status: plan of record (docs only).** Card t_8b5612c9 (UPS-00), 2026-12-22, written
> against `main` = `8bccfab`. Maintainer instruction: *"sprite upscaling. Let the player
> choose the scaling in the launcher: none, x2 and x4, with screenshot examples."* He
> looked at the sheets of [roadmap 52](52-asset-upscaling-study.md) and **chose EPX**
> (edge smoothing, no new colours; no machine learning). No engine code, flag, dependency
> or version bump is in this change.
>
> Grades: **[V]** read in the code of this repository, **[M]** measured by the commands
> of [§11](#11-reproduce), **[derived]** arithmetic on graded numbers, **[H]** a judgement
> or something not read/measured. Timings: a **1-CPU sandbox shared with other jobs**,
> Python 3.14.10, SDL2 `dummy` video driver; ±30 % between runs. **Nothing was seen on a
> real screen or on the maintainer's PC.**
>
> **Copyright stance.** Upscaled art is produced **on the player's machine, in memory,
> from his own install, at run time**; it is never committed, shipped or released, and
> nothing is written into the game folder. The only game-derived files that may enter Git
> are the few **ordinary gameplay screenshots** the maintainer allowed on 2026-12-22
> ([§6](#6-example-screenshots)). No frame, pixel or hash of the game is in this plan.

## 0. The answer in one screen

1. **Per-asset upscaling, not a frame filter.** EPX is applied to each tile, sprite layer,
   backdrop bitmap and HUD/text art when it is built, and the whole frame is composed at
   k× (`--sprite-scale none|2|4`). The 320×240 simulation, `slice`, witnesses and
   goldens are untouched. A frame-level EPX is *not* sprite upscaling (it also smooths
   text, fades and the sprite/background boundary) and, in pure Python, it is **more
   expensive** than per-asset at x2 (§2).
2. **The limit is the Python framebuffer, not EPX.** Measured, level 0.0, pure Python:
   today 5.9 ms/frame; per-asset **x2 15.7–17.2 ms** (budget 16.7) and **x4 50 ms**. 4.4 ms
   (x2) and 16.5 ms (x4) of that is only turning the list of words into bytes, and the draw
   is `list` slice copies. An `array('H')` buffer copies rows **7–18× faster** and
   `tobytes()` is ~free (§2.3) **[M, micro-benchmark]**. So the **first design decision is
   an `array('H')` buffer for k>1**; whether x4 then fits is a **measured gate** in card
   UPS-3 (I predict x2 ≈ 8–12 ms, x4 uncertain **[H]**), not a promise.
3. **No disk cache.** EPX of the art of level 0.0 costs 0.3 s at x2 and 1.1 s at x4 and
   +33 / +147 MiB RAM (list buffer) **[M]**; build it in memory when a sub-level loads,
   with a one-line progress message. A disk cache stays a deferred option (§4.2).
4. **Five cards, serial, the first playable after card 2** (`play --sprite-scale 2`),
   launcher control in card 4, screenshots in card 5 (§8). Everything is **off by
   default**; default and `--authentic` frames stay byte-identical (golden test first).
5. **Lesson of roadmap 54 (120 fps, built then removed):** measure before the expensive
   part, smallest step first, off by default. Hence: card 1 builds the k× plumbing with
   *nearest* art and proves it bit-exact; EPX comes in card 2; x4 is gated by a
   measurement; and **one number from the maintainer's PC is requested now** (§7, Q2).

## 1. Scope and acceptance (checkable by hand)

In scope: `play --sprite-scale none|2|4` (default `none`); EPX per asset; k× composition
incl. `--widescreen`; launcher choice *Sprite scaling: None / x2 / x4*; three static
example screenshots in README, docs and launcher; a generator script for them.

Out of scope: machine learning, MMPX/hq/xBR, de-dither, disk cache, a runtime preview pane,
sub-pixel motion, a new window mode, 120 fps.

The maintainer can check:

| # | Check | After card |
|---|---|---|
| A1 | `play ... --sprite-scale 2` on level 0.0 runs at full speed and edges (hero, enemies, trees) look smoother than `none`; no new colours; no halo around sprites | UPS-2 |
| A2 | `--sprite-scale 4` the same, smoother again; either it holds 60 fps or the line 'may not reach 60 fps' appears | UPS-3 |
| A3 | Without the flag, and with `--authentic`, the game looks exactly as 0.6.0; `--authentic --sprite-scale 2` is refused with exit 2 | UPS-1 |
| A4 | `--widescreen`, `--filter sharp`, `--scale fit`, `--fullscreen` still work with 2 and 4; `--scanlines` keeps its existing rule | UPS-2/3 |
| A5 | Water, the wheel icons, fades, the HUD and text boxes look right (no seams, no stripes, nothing swapped between layers) | UPS-2 |
| A6 | The launcher shows *Sprite scaling: None / x2 / x4*; a settings file written before this change loads; with the default nothing new is written to it | UPS-4 |
| A7 | README, `docs/usage.md` and the launcher show the three example images; `scripts/make_upscale_examples.py` rebuilds them | UPS-5 |

## 2. Where the upscale happens — measured

### 2.1 What I ran **[M]**

Throw-away prototypes **outside Git** (`/home/nwah/Development/RetroLab/scratch/UPS-00/`),
level 0.0, 300–400 ticks after a 120-frame warm-up, `Window` on the SDL dummy driver, the
same loop as `scripts/bench_play.py`:

* **A, frame-level:** EPX on the finished 320×240 frame (pure Python, row-wise), then the
  bytes for the window; x4 = two passes.
* **B, per-asset:** `Framebuffer` replaced by a k× subclass; every stamp (tile, cell,
  sprite layer) EPX'd once and cached by identity, every backdrop bitmap EPX'd once,
  positions ×k; the frame is composed at 640×480 / 1280×960.
* **C, frame-level in C** (`gcc -O2`, ctypes): only to show the cost of the helper.

### 2.2 Result (ms per frame; 16.7 is the 60 Hz budget; today 5.8–5.9, p99 8.3–8.6)

| Variant | mean | p99 | Fits 16.7? | Note |
|---|---|---|---|---|
| today (`none`) | 5.9 | 8.6 | yes | `draw` 4.3, `convert` 0.9, `flip` 0.4 |
| **A x2**, pure Python | 32.6 | 51.5 | **no** | EPX of the whole frame every frame |
| **A x4**, pure Python | 131 | 164 | **no** | |
| A x2 / x4 in C (EPX only, ctypes call included) | +0.6 / +2.1 | — | yes | needs a compiled library next to a pure-Python package: **new** distribution problem (Windows DLL, per-platform wheel) **[H]** |
| **B x2**, per asset, list buffer | 15.7–17.2 | 24.7–26.7 | **marginal / no** | `draw` 10.6, `convert` 4.4 |
| **B x4**, per asset, list buffer | 50.3–50.8 | 80–95 | **no** | `draw` 32.9, `convert` 16.5, +147 MiB |

The B prototype leaves about ten direct-`fb.pixels` sites (fades, HUD, text boxes, the
Lorock overlay, `entry`, `parallax_fg`) at 1× cost, so the **real B is slower than the
rows above** by 1–2 ms at x2 **[H]**. numpy was not installable here (and is not a
dependency); not measured.

### 2.3 What the numbers say

* **EPX itself is cheap if done once per asset** (§4.2); per frame it is unaffordable in
  pure Python (A). So the answer to *frame-level or per-asset* is **per-asset**, and this is
  also the true meaning of sprite upscaling. Frame-level in C is the fallback (§3.5) only
  if per-asset x4 cannot fit.
* **The buffer type decides.** Full-frame row copy, `list` vs `array('H')`: 1×
  0.15 vs 0.02 ms, 2× 0.48 vs 0.04 ms, 4× 1.99 vs 0.11 ms; `tobytes()` 0.01 / 0.02 /
  0.07 ms **[M]**. Words → bytes with `struct.pack` today costs 1.3 / 8.7 / 37 ms at
  1×/2×/4×, with `array('H')` 1.2 / 4.5 / 18 ms (the prototype's own `convert` phase
  was 0.9 / 4.4 / 16.5 ms in the loop) **[M]**; a buffer that *is* an `array('H')` needs
  no conversion at all.
* **Predictions after the buffer change [H, not measured]:** x2 ≈ 8–12 ms; x4 somewhere
  between 12 and 30 ms, i.e. **x4 may not fit**. That is why UPS-3 is a measured gate and
  why the maintainer's own number is asked for (Q2).

## 3. Design

### 3.1 Per-asset EPX, composed at k×

* `play --sprite-scale none|2|4` sets k ∈ {1, 2, 4}; `none` is today's code path (list
  buffer), unchanged. Only `play` uses k>1 (`slice`, witnesses, demos, snapshots stay at
  native resolution) **[V]**: `render_tiles` is called from `engine/run.py` for all of
  them, so k is an explicit parameter defaulting to 1, never a global.
* Draw sites keep **logical (source) coordinates**; the k× buffer multiplies. The
  simulation has no sub-pixel position **[V]** (roadmap 52 §6.2), so integer ×k is exact.
* The window gets `source_size = (view_w·k, 240·k)`; `plan_layout`, `--scale`, `fit`,
  fullscreen and `--filter sharp` act on the bigger source (sharp now smooths a smaller
  ratio) **[V]**.

### 3.2 The buffer (`array('H')` for k>1)

`renderer.Framebuffer` is a `list` of `u16` words; `Stamp` runs are tuples **[V]**. For
k>1: an `array('H')` buffer, stamps as `array('H')` runs, `to_bytes()` = `tobytes()`. The
~10 direct `fb.pixels` sites (list in §5) are re-expressed on k×. k=1 keeps the list, so
the default path is **byte-identical by construction** and still pinned by a golden.

### 3.3 EPX rule

The classic four-neighbour EPX (§3.1 of roadmap 52; Johnston 1992, a published
algorithm, our own code, no GPL/LGPL source read). Edges clamp. **Transparent value:** a
transparent centre stays transparent and a corner never takes the transparent value, so
no halo and no eroded silhouette. EPX commutes with a palette permutation **[M, roadmap
52 D5]**, so scaling indices or resolved words is equivalent; the builder states which.

### 3.4 x4

x4 = EPX applied twice (the study's *epx-4x*). Same code, k=4 composition. Gate in UPS-3:
mean ≤ 12 ms and p99 ≤ 16.7 ms on the sandbox → ships as a normal choice; otherwise it
ships with a printed warning and the maintainer's `--perf` numbers decide (Q2). Never
silently slower.

### 3.5 Fallback if per-asset x4 cannot fit (not planned)

Frame-level EPX in a small C helper (2.1 ms at x4) behind the same flag, **or** x4 offered
only as a documented "fast PC" choice. Both need a decision by the maintainer, so they are
not cards; they become one if Q2's answer demands it.

## 4. Interactions, cache, launcher

### 4.1 Existing options

| Option | Behaviour with `--sprite-scale k` |
|---|---|
| `--authentic` | **refuses**, exit 2, like `--filter sharp` (`cli.py` ~1419 **[V]**): authentic = untouched art |
| `--scale`, `fit`, `--fullscreen` | work on the k× source; at x4 on 1080p the integer fit is 1×, `fit` 1.125× **[derived]** (UPS-3 reports it) |
| `--filter sharp` | works (smaller ratio) |
| `--widescreen` / `view_w` | source `view_w·k` wide; every card uses `state.view_w`, never 320 |
| `--scanlines` | keeps its rule (integer scale ≥ 3, else refused with the existing note) |
| debug options, `--section`, `--sublevel` | unchanged |
| snapshots, `slice`, witnesses, goldens | native resolution, never see k |

### 4.2 Cache

**No disk cache in the chain.** Per sub-level, in memory, with a stderr line
`sprite scale 4: preparing art ...`. Measured on level 0.0 (3 backdrop bitmaps, 288
stamps in 300 ticks): x2 **0.29 s**, x4 **1.06 s**, RSS +33 / +147 MiB with a list buffer
**[M]**; for the first world the study gives ≈ 1.6 s at 2× and ≈ 200 MiB indexed at 4×
(roadmap 52 §6.3) **[derived]**. If it proves too slow on his PC, a deferred card adds a
cache **outside every repo and outside the game folder**: `$XDG_CACHE_HOME/lomax-modern`
(`~/.cache`) or `%LOCALAPPDATA%\lomax-modern\cache`, key = size + mtime-ns of the source
file + code version + k, atomic write via temp dir + rename, a read-only or full directory
→ silently stay in memory with one note, never a write into the game folder.

### 4.3 Launcher and configuration

* One control *Sprite scaling: None / x2 / x4* (default None), disabled with a reason
  when the profile is Authentic; hint *Smooths sprite edges, no new colours; x4 needs a
  fast PC*.
* **Additive key** `sprite_scale` per roadmap 51 §5.2: dataclass default `none`, added to
  the `known` set, written only when it differs from the default, `SETTINGS_VERSION`
  stays 1, old files load, an unknown key is still refused, `SPRITE_SCALE_FLAG_AVAILABLE`
  constant, `play_argv` appends `--sprite-scale N` only when not `none`.
* Report line in the `play:` summary: `sprite scale: 2 (EPX)`.

## 5. Correctness traps (each has a test in the chain)

| Trap | Rule |
|---|---|
| Palette slot per layer, 0x80-closed poses | every layer of a pose upscaled through **its own** slot; **asymmetric synthetic fixture** (different slot, mirrored copy) so a swap fails |
| Mirror flag | `mirror(upscale(x)) == upscale(mirror(x))` tested |
| Transparent border | no halo, no erosion (§3.3) |
| Alpha-blended items (water, wheel icons) | upscale the opaque art, **blend after** at k× |
| Rotated/tilted items (trees, platforms) | the builder **reads** how they are drawn first and states rotate-then-upscale or the reverse in the PR **[H until read]** |
| Backdrop tiling and sky wrap | each bitmap upscaled **with a one-block context**, so seams equal the whole map (roadmap 52 D4: 0 difference with context); seam test at two camera offsets |
| HUD and text boxes | upscaled like other art (default; Q1); fades, dissolves and tinted overlays act on the k× buffer, nearest |
| Direct `fb.pixels` sites | `entry.py` (fade/black), `hud.py:438`, `lorock.py:861–948`, `lorock_text.py:379`, `parallax_fg.py:133`, `render.py` (427, 706, 789) **[V]**: all re-expressed at k |
| Frame digests of the default | golden test **first**, in UPS-1 |

## 6. Example screenshots

**Maintainer decision 2026-12-22:** *"We can insert pre-generated screenshots in the
README and the launcher, it is no problem; screenshots are not part of that rule."*
It supersedes the earlier reading (previews only on the player's machine).

* **Allowed:** ordinary gameplay views (hero in a level, HUD visible), few, small.
* **Still forbidden:** `EXE`/`WLD`/`WAV`/data bytes or hashes; sprite sheets, tile sets,
  atlas dumps, isolated sprite exports, standalone backdrops; frame sequences and
  videos; the upscaled-art cache or any per-asset pack. Tests and CI never read the
  images (synthetic fixtures only). `REL-0.6` keeps its "no game screenshots" wording;
  card UPS-5 is the one that changes README, `docs/usage.md` and `AGENTS.md` text.
* **Plan:** `scripts/make_upscale_examples.py` reads `$LOMAX_GAME_DIR` read-only, renders
  one documented gameplay moment of level 0.0 through the engine at none/2/4, crops the
  same 160×120 source-pixel scene window, writes **three** PNGs (stdlib writer, zlib 9)
  to `assets/upscale-examples/`. **Budget (a test enforces it from file names and sizes
  only):** ≤ 3 files, ≤ 400 KiB each, ≤ 1 MiB total, none larger than 1280×960. The
  launcher bundles them as package data and shows them; missing files never crash it.
* A **runtime preview** from the player's own install is **not planned** (Q4): it needs a
  Tk preview pane that cannot be seen or tested in this sandbox (tkinter absent), for
  little gain over three static images.

## 7. Questions for the maintainer (defaults used if unanswered)

Posted as ONE numbered comment on card t_8b5612c9.

## 8. The chain

Strictly serial (every card shares `renderer.py`, `engine/render.py`, `cli.py` or
`launcher/core.py`/`gui.py`); all `builder`, pinned to Claude (no fallback; at a plan
limit a card parks, never reassigned); each has a START-UP CHECK (predecessor's PR merged,
and the 0.6.0 release-prep PR not open, else block with `PR #N not merged yet`). No docs
card reserves §2.x or Q numbers (the milestone adds no format claim); an unanswered format
question found on the way becomes a Q106+ in the card that finds it.

| # | Card | Deliverable | Size | Maintainer can try after merge |
|---|---|---|---|---|
| UPS-1 | t_04f08e0a | golden first; `array('H')` k× buffer; k× composition with **nearest** art (bit-exact proof); `play --sprite-scale none\|2`; authentic refuses; measured ms | L | flag exists; looks like `none`, bigger source |
| UPS-2 | t_61831858 | `upscale.py` EPX; per-asset caches; seam/halo/palette tests; load-time line | L | **`play --sprite-scale 2`: smoother edges** |
| UPS-3 | t_f40654bf | k=4 (EPX twice); frame-time gate and its numbers; layout at 1080p/1440p/2160p | M | `--sprite-scale 4` |
| UPS-4 | t_c42564f1 | launcher control, additive `sprite_scale`, usage docs | M | the launcher choice |
| UPS-5 | t_9222db10 | generator, 3 PNGs, README/docs/launcher, AGENTS wording | M | the examples |

Defects the maintainer finds while testing become separate debug-first fix cards; none are
pre-created.

## 9. Pacing (all profiles share one Claude plan)

Roughly 0.2–0.4 of a working day per builder card **[H, roadmap 53 §10]**; two of the five
are L. Expect **5 chain cards + 1–3 fix cards**: **window 1:** UPS-1, UPS-2 (play x2
after the second), **window 2:** UPS-3, UPS-4, UPS-5 and the first fix round. A parked
card waits for the window; nothing is reassigned.

## 10. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | x4 does not fit in pure Python | measured gate (UPS-3), warning not silence, Q2, fallback §3.5 |
| R2 | the maintainer's PC is slower than this sandbox (his machine and the 120 fps option did not get along: roadmap 54) | everything off by default; one `--perf` paste requested now (Q2) |
| R3 | the ~10 direct-pixel sites hide a defect (a stripe in a fade, a swapped layer) | UPS-1 bit-exact nearest test, asymmetric fixtures, a list of the sites in the card |
| R4 | `renderer.py`/`render.py` collide with a sibling card | serial chain; START-UP CHECK; the 0.6.0 release PR must not wait |
| R5 | screenshots slip the "no extractable art" rule | budget test, forbidden list in the card, generator refuses other paths |
| R6 | EPX at x4 smooths dither/pattern art (clouds, leaves) more than at x2 (retained contrast 0.58–0.78 vs 0.83–0.98, roadmap 52 D1b) | the maintainer chose EPX after seeing the sheets; x2 stays the cautious choice |
| R7 | memory at x4 (+147 MiB list buffer **[M]**; indexed ≈ 200 MiB for a world **[derived]**) | `array('H')`, build per sub-level, free on level change |

## 11. Reproduce

Prototypes and numbers are outside Git: `/home/nwah/Development/RetroLab/scratch/UPS-00/`
(`proto.py A|B|base K TICKS`, `epx.c`+`ctime.py`, `conv.py`, `arr.py`), run with
`LOMAX_GAME_DIR=/game-files/'LOMAX (1)'/LOMAX SDL_AUDIODRIVER=dummy`. Baseline in the
repository: `python scripts/bench_play.py` (5.80 ms mean, p99 8.27, 172 fps equivalent in
this session).

**Could not verify:** a real window, a real screen, the maintainer's machine, numpy (not
installable here), the cost of the ~10 direct-pixel sites at k×, the `array('H')`
whole-pipeline numbers (only micro-benchmarks), the look of EPX in motion.

## 12. UPS-2 as built

EPX x2 per asset for `play --sprite-scale 2` (`src/lomax_modern/upscale.py`; written from the
public EPX description, no third-party code).

- **Word space.** `_scale_stamp` runs EPX over the stamp's already-resolved words (each layer
  through its own palette slot and mirror/flip flag), so tiles, cells and sprites (everything
  drawn with `blit_sprite`/`blit_tile`/`blit_cell`) all go through that one place and the existing `("scaled", k, id(stamp))`
  cache. EPX commutes with an injective palette permutation; two indices that share a word
  count as one colour. A transparent pixel stays transparent and no corner takes the
  transparent value: no halo, no erosion, the silhouette is the replicated 1x mask.
- **Backdrops: wrap as context.** `_Bitmap.scaled` runs EPX once per bitmap; tile layers wrap
  both axes, sky layers wrap per axis as `_periodic` decides (others clamp), so a periodic
  layer equals the cropped EPX of the whole wrapped map (tested against a 3 x 3 tiling).
  The scaled bitmaps are built when the sub-level starts (one stderr line, `sprite scale 2:
  preparing art ...` / `... done in N s`); nothing is printed at k = 1; no disk cache.
- **Foreground tiles are not seam-aware.** Each foreground stamp is EPX'd on its own and
  clamps at its own edge, so the neighbours of an edge pixel are not the next tile's pixels:
  a seam between two foreground tiles can differ from the whole-map EPX result.
- **Alpha art** (water, wheel icons): the opaque index grid is EPX'd (clear = transparent
  index, cached for immutable `indices`), then blended per physical pixel as before.
- **Rotated trees: fallback, not upgrade.** Upscale-then-rotate (EPX the index grid once,
  `blit_rotated` at physical resolution about pivot x k) was built and measured on a synthetic
  scene of two rotated sprites (ms per frame, this sandbox): 11 x 6: 0.34 vs 0.31 for the
  old path; 40 x 70: 12.8 vs 8.3; 80 x 120: 35.4 vs 27.9 (1x: 0.10 / 2.6 / 8.4). That is
  far above the 1.5 ms budget for anything but a tiny sprite, so rotated sprites keep
  rotate-then-nearest-block (colours of the 1x frame only, blocky rotated edges). The real
  trees' size was not read **[H]**.
- **Nearest at k** (unchanged): fades (`remap`), dissolves, tinted overlays and rectangles
  (`fill_rect`, `set`, `write_row`).
- Direct art draws with `fb.set` loops: only the rotated-tree `_Collect` loop. **The HUD
  is EPX'd at k = 2:** `Hud._blit` draws each layer as a stamp (`blit_sprite`, or
  `blit_sprite_alpha` at `FADE_ALPHA` for the dim weapon icon; vertically mirrored layers
  use a once-built, cached mirrored index tuple); the k = 1 span path is unchanged. **Art
  that stays nearest:** the lorock text boxes (`lorock_text.py`) and the `lorock.py`
  frames/panels, which are coloured run spans and rectangles rather than sprites.

## 13. UPS-7 as built

Static art at k = 2 and 4 is drawn once and only a camera window is copied per frame
(`src/lomax_modern/engine/bake.py`; at k = 1 only zoom sections, 3-D towers and views wider than
320 px reach it, so the 320 px `--authentic` frame does not).

- **Baked: the tile plane.** The playfield `MAP` cells are drawn through the same stamps
  `blit_tile` uses (`renderer.tile_stamp`, scaled by `_scale_stamp`) into bands of 16 cell
  columns (256 logical px). A band keeps, per physical row, the merged opaque runs and their
  words (`array('H')`), so a solid floor is one run, not one per tile. A frame copies the runs
  that meet the window. Bands are built when first seen, the one beyond the edge the camera
  moves towards is built 3 cell rows per frame ahead of time, and all but the visible bands
  plus one are dropped, so memory follows the window, not the level.
- **Live: everything else**, in the unchanged order: water back, balloons, markers, placed
  sprites (trees, platforms, the Finish lift), enemies, pots, items, hero, water front, text
  boxes, HUD, fades. The tile plane sits at the same place in the order, so what is drawn over
  or under it is unchanged.
- **Backdrops.** The pre-rendered k x layer bitmaps are as before; `composite_window` indexes
  each row's runs and copies only those inside the window (two segments when the window
  crosses the wrap seam). A layer whose period is shorter than the window (the sky) is stored
  repeated, so it is one slice per row instead of one per period.
- **What is static (evidence).** `MapPlane`/`MapCell`/`Level.cells`/`TTAB` are frozen
  dataclasses and tuples (a test pins it) and no engine code assigns to them: moving
  platforms, trees, doors, the Finish lift, pots and water are placed sprites or entities drawn
  after the tiles, never tile edits. So there is **no invalidation**: a bake is keyed to
  `(level object, k)` and dropped with the level; a rebuilt level (restart, next sub-level) is
  a new object and gets a new bake. Window width (`view_w`) is not part of the bake: bands
  are the same for 320 and 426, only the bands a frame touches differ. Foreground strips
  (`draw_parallax_layers`) stay live: they are drawn in front of the hero.
- **Exactness.** The baked frame equals the plain frame word for word (tests compare the
  plain path, `bake.ENABLED = False`, with the baked one on the UPS-1 scenes at k = 2 and 4,
  on the water, Finish lift, moving platform and rotated-tree cases, and on 400-frame runs of
  0.0, 0.1 and 0.2). Every case stayed bit-exact; none was left on the live path.
- **Cost, measured** (1-CPU sandbox, `scripts/bench_play.py --ticks 900`, mean frame ms,
  bake off -> on; fps equivalent = 1000 / mean; RSS = whole-process peak):

  | level | scale / view | frame ms | fps eq. | RSS MiB |
  |---|---|---|---|---|
  | 0.0 | x4 wide (1704x960) | 22.3 -> 17.3 | 44.8 -> 57.9 | 162 -> 174 |
  | 0.0 | x4 narrow | 16.7 -> 13.5 | 59.8 -> 74.2 | 149 -> 163 |
  | 0.0 | x2 wide | 8.6 -> 6.1 | 116 -> 164 | 103 -> 108 |
  | 0.1 | x4 wide | 23.4 -> 18.1 | 42.8 -> 55.4 | 164 -> 177 |
  | 0.2 | x4 wide | 18.5 -> 15.3 | 54.1 -> 65.5 | 147 -> 159 |

  Per frame at 0.0 x4 wide (micro-benchmark, moving camera): backdrop layers 6.8 -> 4.8 ms,
  tile plane 4.4 -> 2.0 ms. Slice writes per frame (counted, 0.0 x4 wide, same 60 camera
  positions): backdrop 10679 -> 8759, tile plane 11509 -> 5966 and the 424 `blit_tile` calls
  per frame (each with a stamp lookup) -> none; at x2 narrow 4357 -> 3397 and 3476 -> 1822.
  The tile art is fragmented (about 3 runs per row per band), which is why the copy count
  only halves. Level load: the first frame costs about 40 to 100 ms more (it builds the
  visible bands); "preparing art" is unchanged (0.8 s).
- **Not done / left as it was.** The entry fade (`fade_rgb`, about 20 ms per frame at 1704x960,
  UPS-6) and the live sprite and alpha draws are untouched, so the p99 frame (30-40 ms) is
  still the fade and the busy scenes. The stamp warm-up UPS-6 measured was not added.

## 14. UPS-8: the level-change hitch, measured and moved

The maintainer saw the start of the next level at 6.9 fps, then 25.8, 24.4, then 46.4
(`play --sprite-scale 4 --widescreen --perf`). This section is what was measured (timings only,
1-CPU sandbox, `LOMAX_GAME_DIR` install, view 480 wide so 1920x960 at x4; **[M]**, the
maintainer's Ryzen 7 5700G and a real Wayland present were not available) and what changed.
The harness (a throw-away script, not in the repo) timed `run_slice` across an injected Exit
(0.0 -> 0.1) and an injected Finish (0.2 -> 1.0), wrapping `TileBake`, the backdrop index,
`_scale_stamp`, the fades, the level load and `prepare_scaled_art`.

- **Cause.** The hypothesis was right for the Exit hand-over and only half right for the Finish
  one. `run_slice` called `prepare_scaled_art` at start-up and after a Finish, but **not after an
  Exit** (the sub-level swap, the case in the report), and in neither case did anything build
  the new level's tile bands, window indexes or first-view stamps. They were built inside the
  first frame shown.
- **The hitch, split** (Exit 0.0 -> 0.1, x4, one frame = the interval between two frames
  shown):

  | | before | after |
  |---|---|---|
  | pause at the swap | 2536 ms | 2665 ms |
  | of which loading the next world (`load_level`, unchanged) | 1553 ms | 1621 ms |
  | of which art built in the first frame | 984 ms (scaled backdrops 705, tile band 173, stamps 21, rest 85) | 0 |
  | of which "preparing art" (new, with its one stderr line) | 0 | 1007 ms |
  | first frame shown, render only | 984 ms | 37 ms (with the fade) |
  | peak RSS | 215 MiB | 216 MiB |

  A Finish hand-over (0.2 -> 1.0, x4): pause 2694 -> 2612 ms, first frame shown, render only,
  128 -> 34 ms; peak RSS 280 -> 281 MiB.
- **What it does not fix.** The pause itself is about as long as before: **60% of it is
  `load_level`** (the clip table, overlay counts and plane fields of the next world; about
  1.6 s here), which is a decode of the world file and cannot move. It is now one labelled
  loading phase instead of an unlabelled stall that ended in a 1 s frame. The pacer drops a
  stall (`MAX_CATCH_UP_TICKS`), so it does not leave the game catching up.
- **What the first 150 frames after the swap look like** (Exit, x4): frames 1..149 average
  22 ms before and after, 62 of them over 25 ms in both, **all of them the level-entry fade**
  (`fade_rgb`, 1.35 s over those frames, about 20 ms each; UPS-6/UPS-7 left it untouched). That
  is the 25-29 fps stretch after the pause. Tile bands beyond the first view are still built
  ahead 3 cell rows per frame (2 to 18 ms in 5 frames).
- **The busy spot, not reproduced.** Pinning the camera at (265, 391) in 0.0 and drawing the
  scene 60 times gives 9.4 ms per frame at x4, split backdrops 4.4, tile plane 2.9, HUD 1.1,
  every other draw call under 0.3 ms, nothing else on screen (a frozen scene, no ticks). With
  the hero teleported there and 200 ticks run, frames are 9 to 12 ms and scaled-stamp builds
  stop after about 70 frames (at most 1.6 ms per frame). So the 43 -> 35 fps dip is not a
  stable draw cost at that position; it needs the maintainer's own `--perf-out` capture there.
- **The one big draw cost found on the way: water.** In 1.0 (a level with `Water`) the frame
  is 70 ms at x4 and `draw_water_front` is about 55% of the profile: `blit_sprite_alpha` blends
  the translucent WAV3 layer pixel by pixel in Python on the k x frame, 1501 calls over 150
  frames. 0.0 has no water. A byte-identical speed-up (blend per run through a table instead of
  per pixel) is not a one-line change, so it is proposed as its own card, not done here
  (done since: §15).
- **Exactness.** Every frame of synthetic runs across an Exit and a Finish hashes to the same
  known answer as before the change at x2 and x4, with and without the warm-up draw
  (`tests/unit/test_level_change_prepare.py`); against the install, a real 0.0 -> 0.1 swap is
  drawn with and without the preparation at x2 and x4 and all 81 frames of each are equal
  (counts only, `tests/integration/test_level_change_prepare_real.py`). `--sprite-scale none`
  prints nothing and draws nothing extra.

## 15. UPS-9: level 1.0, the water and the blowfish

The maintainer reported 9 to 12 fps standing still in 1.0 at camera (1693, 128), x4, widescreen.
Measured in the build sandbox (one CPU, `render_tiles` plus `to_bytes`, no SDL present, 90
ticks per run, camera pinned; "moving" is x 100 to 1700, y 70 to 128). Mean ms per frame,
before -> after:

| level | camera | none | x2 | x4 |
|---|---|---|---|---|
| 1.0 | still | 26 -> 8 | 26 -> 9 | 81 -> 23 |
| 1.0 | moving | 14 -> 7 | 16 -> 8 | 46 -> 19 |
| 1.1 | still | 8 -> 7 | 13 -> 12 | 24 -> 20 |
| 1.1 | moving | 7 -> 6 | 11 -> 9 | 23 -> 18 |

- **The cost was `draw_water_front`**: 64 of the 81 ms at x4 (19 of 26 without upscaling).
  `blit_sprite_alpha` mixed the translucent WAV3 layer in a Python loop over every pixel of
  every frame. It now blends all visible pixels of a sprite as one integer with a 16-bit lane
  per pixel (exactly `mix565`), from channel terms built once per sprite. 10 ms remain at x4.
- **Second: the blowfish** (about 5 ms at x4 in 1.0 and 1.1). `scaled_layer` returned a new
  tuple every frame, so its stamp, and at x2/x4 its EPX, was rebuilt every frame. It is now
  built once per (art, size). About 1 ms remains.
- **Not changed.** In 1.1 the swaying trees' rotated layers are still turned and written pixel
  by pixel (several ms at x4).
- **Exactness.** Frames along both paths in 1.0 and 1.1 at none/x2/x4 are equal before and
  after (compared in memory; nothing from the game is committed).
- **Not verified.** The maintainer's PC, the SDL present and the audio load.
