# 51. True 16:9 and display filters for `play` — feasibility study

> **Status: proposed — a study, not a plan of record.** Docs only: no engine code,
> no flag, no version bump. Nothing here ships until the maintainer says so.
> Written against `main` = `612247b` (2026-12-13), card FL67, answering the
> maintainer's question *"check if we can add full resolution support for 16:9, and
> whether other effects like antialiasing make sense"*.
>
> Grades: **[V]** read from code or an instruction in `LOMAX.EXE` (file:line or VA
> given), **[M]** measured by a command in [§9](#9-reproduce), **[derived]**
> arithmetic on graded numbers, **[H]** a judgement or an unmeasured expectation.
> Every timing was taken on a **1-CPU sandbox with SDL2's software renderer** (Ryzen
> 7 5700G, SDL 2.32.74, CPython 3.14.10); [§5.3](#53-what-a-real-gpu-would-change-h)
> says what a GPU changes. No game bytes, frames, text or hashes are in this
> repository; the review frames are outside Git (§9).

## 0. The answer in one screen

| Question | Answer | Grade |
|---|---|---|
| Can `play` show a true 16:9 view (more world on the sides, no pillarbox)? | **Yes, as an opt-in modern option.** The camera, the renderer and the banner / text-box / end-dialog layout already take a view width; I ran level 1 (`MEDIEVAL` 0/0) at 427 wide and saw no void, seam or black bar at the start, the Lorock, the Thief, the exit or the right edge. What does **not** follow the width is a list of ~9 hard-coded `320`s (§2.2): the wake windows, the right-hand HUD, the sound pan centre, a few bands. | [M] + [V] |
| Is it a rewrite? | **No: about 6 cards** for the viewport (§7), one of them a golden-test card that proves the default and `--authentic` stay byte-identical. | [H] on [M] inputs |
| What width? | **426, not 427.** 427 breaks the integer fit on 720p, 1440p and 4K (2562 > 2560, 3843 > 3840, 1281 > 1280); 426 fits all three at 99.8 %. Add 384 for 16:10 (exact on 1920×1200). | [derived] |
| Does a wider view change the game? | **Yes, unless we are careful.** The original has **no** "on screen" test: every wake and release window is a box around the camera with `320`/`240` as instruction immediates. A wider view makes enemies pop in *inside* the picture (measured, §2.3). The fix is to rebase the windows on the view width; replays recorded at 320 must stay pinned to 320. | [V] + [M] |
| What does "full resolution" mean without new art? | **Native-resolution output of the same 320×240 art**: integer 4× / 6× / 9× on 1080p / 1440p / 2160p. The art is the ceiling: there is no HD without new art (`docs/research/02-resolution.md` L3). `play` today cannot even do this: it opens a fixed 1920×1080 window, not resizable, no fullscreen, and never reads the config file (§3.3). | [V] |
| Antialiasing? | **MSAA / FXAA do not apply** (no geometry; a fixed 2D bitmap). The honest meaning is *smoothing the edges between scaled pixels*. Only **sharp-bilinear** is worth shipping; scanlines are an optional toggle; EPX needs compiled code and rewrites ~30 % of the picture; hq-style smoothing is rejected. | [M] + [H] |
| Cost, in cards | Widescreen ~6, window fit ~3, filters ~2 (+3 deferred for EPX in C): **~11 cards** plus review. | [H] |

## 1. What "320 wide" is made of

### 1.1 In the original

- The camera is `x = feet − 0xA0` (`sub ecx, 0xA0` at `0x4120FC`) and the level start is
  `y = feet − 160` (`0x464420` = 160, `docs/file-formats.md` §2.10, §2.11.f) **[V]**.
- The spawn test of `0x412450` builds its right edge as `lea eax,[eax+ebx+0x140]` at
  `0x412535`: **cam x + 320 + margin**, with `0x140` an instruction immediate **[V]**
  (`docs/file-formats.md` §2.13.f).
- The despawn test `0x40F040` and every handler window use the same box with margins
  from the table at `0x464540` (80×80, 160×110, 340×140, 340×140) **[V]**.
- **Nothing in the original wakes on "is on screen".** There is no visibility test; the
  boxes are camera-relative constants **[V]** (§2.13.f: "the handler never reads the
  camera"). So there is no "original behaviour" at a wider view: any wide window rule
  is *our* design **[derived]**. The prior art reaches 432/512 by patching 199 sites
  `[S2]` `[S3]`; we re-implement, so the cost is our own constants (§2.2), not
  patching.

### 1.2 In our engine

`render_tiles(level, state, viewport=(w, h))` and `CameraRig.snap/update(…, vw, vh)`
already take a size **[V]** (`engine/render.py:202,832`; `engine/state.py:1161,1178`).
What does not: `GameState.tick` calls `camera.update(level, player)` with the **default**
`vw = 320` (`state.py:1378`), as do the snaps at `state.py:1307,1521,1612,2259` and
`entry.py:143`. The window hard-codes `source_size = (VIEWPORT_WIDTH, VIEWPORT_HEIGHT)`
(`cli.py:1021,1329`). **[V]**

## 2. Question A — true widescreen

### 2.1 What I ran

A throw-away harness (not in Git; §9) loads `MEDIEVAL` section 0 sub-level 0, patches
the camera defaults and the renderer's viewport to a width `W`, and renders: the
entry (tick 20 and 125), the start, the Lorock talking, the Thief, the exit, the
right edge and the left edge (hero at x = 5). `W` ∈ {320, 427}; for 427 once with
the 320 wake windows ("naive") and once with them widened ("windows"). Level 1 is
**3168 × 640 px** (198 × 40 cells) **[M]**; `Start` (89, 407), `Lorock` (301, 451),
`Thief` (2298, 538), `Exit` (3079, 444) **[M]**.

### 2.2 Everything that depends on 320, found by grep and by eye

| Piece | Where | What happens at 427 | Fix | Grade |
|---|---|---|---|---|
| Camera clamp | `state.py:1197` `_clamp_cam_x` = `max(0, min(feet − vw//2, width − vw))` | **Nothing shows left of x = 0 or right of the level** (left frame: hero at x = 5, no void; end frame: clamp at 2741) | none; it already takes `vw` | [M] |
| Level narrower than the view | the same clamp: `max(0, width − vw)` → 0 | the view overhangs the level; the strip shows only the backdrop. At 427, 2 of 47 sub-levels: `TITLE` 23/0 (320 px, not a play level) and `ED` 20/1 (416 px); at 384 / 400 only `TITLE` | cap the view at the plane width per level (§2.4) | [M] |
| Backdrop planes | `render.py:539-573` `_composite(wrap_x)`, `_periodic` | planes 11/12/13 are **592 / 560 / 320 px** wide and **tile periodically**; the 427 view shows less than one period, no seam seen | none | [M] |
| Wake windows (spawn) | `enemies.py:253`, `thief.py:393`, `lorock.py:421`, `pot_hop.py:136`, `critters.py:443`, all use `VIEW_W` (`entities.py:263`; own copies at `confetti.py:59`, `pot_hop.py:38`) | **Pop-in inside the picture** (§2.3) | rebase: `cam + view_w + margin` | [M] |
| Wake windows (release) | `enemies.py:274`, `thief.py:407`, `lemming.py:49,319-321,351`, `moneybag.py:84` (−340…660), `critters.py:440-443` | an entity inside the view is released if the margin is smaller than the extra width (class 0 = 80: `cam + 400` is inside a 427 view) | same rebase | [V] by code, [derived] |
| Death-burst end rule | `confetti.py:121-122` `_in_view` (320 × 240, itself [H]) | a particle in the extra band counts as "not on screen" and ends the burst early | rebase | [V] |
| HUD | `hud.py:194-258`: left group x 27–35, centre group 130–190, right group 278–295 | **the lives counter stays at x ≈ 295, 130 px from the right edge**; the centre coin box sits 53 px left of the centre (frames) | left stays; centre `+ (W−320)//2`; right `+ (W−320)` | [M] |
| Entry banner | `entry.py:465` `shift = (fb.width − 320)//2` | already centred (banner at x ≈ 213) | none | [M] |
| Lorock text box | `lorock.py:323,902` `shift = (width − VIEW_W)//2` | already shifted by 53 (frames) — **but** it reads the same `VIEW_W` the wake windows use, so widening that constant would zero the shift | split the two meanings: `DESIGN_W = 320` (layout) vs `state.view_w` (windows) | [M] + [V] |
| End dialog | `end_dialog.py:189-204` `layout_panel(view_w)`, `scale = max(1, view_w // 320)` | centred in the frame at any width; scale stays 1 below 640 | none | [V], not rendered |
| Fade / transitions | `entry.py:35` uniform 64-tick fade; `render.py:1019` `apply_fade` | full-frame, width-independent (the original's dissolve tiles are not drawn, [H] already) | none | [V] |
| Sound pan / falloff | `sound.py:150` `SCREEN_CX = 160` (§2.21.c) | **on-screen sounds go silent on the right 12 %** (§2.5) | `SCREEN_CX = view_w // 2` | [M] |
| Ambient bands | `critters.py:82,93,117` (birds enter at `plane.x + 320 + 20…51`, bug band −10…330) | birds enter **inside** a 427 view; no bugs spawn in the right 97 px. Was marked "[H] widescreen windows kept at 320" | rebased on the view width in B4 (FL75): entry `view_w + 20…51`, limit `view_w + 100`, bug band `−10…view_w + 10`; 320 reproduces the original | [V] |
| Hero look bias | `state.py` `CameraRig` docstring: Page Up/Down bias is not implemented | nothing to widen | none | [V] |
| Music | CD audio, no x | unaffected | none | [V] |
| Window / layout | `cli.py:1021,1329` source size; `sdl_window.py` `plan_layout` | the window is created for 320×240 sources; a 427 frame fails `_frame_bytes` (wrong length is an error by design) | pass the viewport through | [V] |

### 2.3 The wake windows: the one real gameplay change

A known-answer test I ran (§9): place the first `Henchlemming` (L1 placement at
(701, 542)) **410 px right of the camera** and tick 8 times.

| view | window rule | spawned | in the picture |
|---|---|---|---|
| 320 | original | **no** | no |
| 427 | original `320 + 80` | **no** | **yes** (an enemy that is on screen does not exist) |
| 427 | rebased `427 + 80` | **yes** | yes |

**[M].** The visible-but-absent band is `[cam + 400, cam + 427]`, 27 px, and an enemy
appears inside the picture when the camera passes it **[derived]**. Left side: the
camera is `feet − 213` now, so the left edge `cam − 80` is *further* from the hero
(293 instead of 240) — it is the right side that breaks.

Consequences for a design decision (**mine to recommend, the maintainer's to take**):

| Option | Simulation | Visible result | Verdict |
|---|---|---|---|
| **R — render-only** (logic camera stays at 320, the picture is wider) | byte-identical to today, replays survive | pop-in inside the picture on both sides (up to 53 px), and a clamp mismatch at the level start: logic cam 0, render cam would be −53 (void) unless clamped separately | reject for play |
| **L — logic follows the view** (`view_w` in `GameState`, windows rebased) | differs from 320: enemies wake up to 53 px earlier in hero-relative terms | clean | **recommend, modern option only** |

Prior art took R for its demo-attract mode and verified tick-for-tick equality
`[S3]`; that is a reason to pin `--input` replays and the attract demos to 320, not
to choose R for live play **[H]**. **Default and `--authentic` stay at 320 and stay
byte-identical** (§7, B1's golden test). Witness replays recorded at 320 diverge at
any other width **[derived]**; they must pin `view_w = 320` and refuse
`--widescreen` (loudly, not by drifting).

### 2.4 Candidate widths

Height stays 240 (the levels, the HUD and the vertical camera are designed for it;
`docs/research/02-resolution.md` §2.4).

| width | aspect | tiles | fits integer on | verdict |
|---|---|---|---|---|
| 320 | 4:3 | 20 | — | today / `--authentic` |
| 384 | 16:10 | 24 | 1920×1200 at 5× **exactly** (100 %), 3840×2400 at 10× | **offer** (`16:10`) |
| 400 | 5:3 | 25 | no common screen | skip |
| **426** | 16:9 | 26.6 | 1280×720 3× (99.8 %), 2560×1440 6× (99.8 %), 3840×2160 9× (99.8 %); **1080p only at 4.5×** | **the 16:9 width** |
| 427 | 16:9 | 26.7 | 720p **2×**, 1440p **5×**, 4K **8×** (see §3.1) | reject: one pixel breaks three fits |
| 480 | 2:1 | 30 | 1920×1080 4× (1920×960) | ultra-wide cap only |

Cap policy **[H]**: `--widescreen` = 426; `--widescreen 16:10` = 384; `--widescreen N`
(320…512, 16-px steps, the prior art's range `[S3]`) for experiments. A wider window
pillarboxes (21:9 at 1440p: 442 px bars each side, §3.1) rather than showing
more world, so every player sees the same width and the same wake distances.

**Per-level cap [M]:** of the **47** sub-levels in the executable's table, **2** have a
playfield narrower than 427 (320 and 416 px: `TITLE` 23/0 and `ED` 20/1), **1** narrower
than 384/400, **0** narrower than 320 (counted by `widths.py`, §9). Unit: sub-levels
(table rows), **not** the 104 container layers of
`docs/research/06-measurements-and-improvements.md` §6.5 — a layer is not a playfield.
Policy: `view_w = min(requested, plane width)`, and the window re-lays-out when the
source size changes between levels.

### 2.5 Sound — "unaffected" is not quite true

The music is, but the positional effects are not: `sound_volume_pan` measures
`|x − cam − SCREEN_CX| >> 3` with `SCREEN_CX = 160` (`sound.py:150`, §2.21.c) **[V]**.
With a 427 view and the constant left at 160, the same call for a sound at offsets
from the camera gives **[M]**:

| offset from cam x | 0 | 60 | 213 (centre) | 300 | 350 | 376 | 400 | 426 |
|---|---|---|---|---|---|---|---|---|
| `SCREEN_CX = 160` (volume, pan) | 93, 7 | 200, 15 | 200, 15 | 133, 20 | 53, 26 | **not played** | **not played** | **not played** |
| `SCREEN_CX = 213` | 13, 1 | 106, 8 | 200, 15 | 200, 15 | 133, 20 | 93, 23 | 53, 26 | 13, 29 |

So the rightmost 51 px (12 %) of a 427 view is silent and the whole mix leans left.
Fix: `SCREEN_CX = view_w // 2`.

### 2.6 What the 427 frames show (visual defect list)

Eight frames each, with and without the window rebase, plus the entry; reviewed
by eye (frames are in the maintainer artifact folder, §9):

1. **No** black bars, void, seams or repeated-backdrop joins at the start, Lorock,
   Thief, exit, end-of-level or left-edge frames.
2. **Lives counter stuck at x ≈ 295** (≈ 130 px short of the right edge) and the
   coin box off-centre by 53 px.
3. An **unspawned enemy** visible in the right 27 px (the naive run); gone with the rebase.
4. The text box, banner and fade behave (the first two are already shifted by `(W−320)/2`).
5. 11-px strip of backdrop only at the right of the 416-px `ED` level (§2.2).

That is the whole list **[M]**, for level 1 and one narrow level; the other 13
first-world sub-levels (`docs/roadmap/50-first-world-estimate.md`) are **not**
looked at **[H]**.

### 2.7 Draw cost

`render_tiles` for 150 ticks near the level start: 2.9 ms (320), 3.2 ms (384),
**3.6 ms** (427) per frame; the tick is 0.11–0.12 ms **[M]**. The 60 Hz budget is
16.67 ms; widescreen costs about **+24 %** of the draw and nothing of the tick
**[derived]**. The pure-Python draw stays far inside the budget at this position;
a busy scene was not measured **[H]**.

## 3. Question B — what "full resolution" can mean

### 3.1 Scale factors that fit common screens (view 240 high)

`k = min(⌊Sw / W⌋, ⌊Sh / 240⌋)`; "used" = content area ÷ screen area **[derived]**:

| screen | 320 (today) | 384 | **426** | 427 |
|---|---|---|---|---|
| 1280×720 | 3× → 960×720, 75 % | 3× → 1152×720, 90 % | **3× → 1278×720, 99.8 %** | **2×**, 44.5 % |
| 1366×768 | 3× → 960×720, 66 % | 3×, 79 % | 3× → 1278×720, 88 % | 3×, 88 % |
| **1920×1080** | **4× → 1280×960, bars 320 L/R + 60 T/B, 59 %** | 4×, 71 % | **4× → 1704×960, bars 108 L/R + 60 T/B, 79 %**; exact fit is **4.5×** | 4×, 79 % |
| 1920×1200 | 5× → 1600×1200, 83 % | **5× → 1920×1200, 100 %** | 4×, 71 % | 4×, 71 % |
| **2560×1440** | **6× → 1920×1440 — exactly 1440 high (it fits; bars 320 L/R only), 75 %** | 6×, 90 % | **6× → 2556×1440, 99.8 %** | **5×**, 69.5 % |
| 3440×1440 (21:9) | 6×, 56 % | 6×, 67 % | 6× → 2556×1440, 74 % | 6× → 2562×1440, 74.5 % |
| **3840×2160** | **9× → 2880×2160, 75 %** | 9×, 90 % | **9× → 3834×2160, 99.8 %** | **8×**, 79 % |

Three corrections to the card's premises **[derived]**: today's 1080p picture is
**1280×960 with 60 px top and bottom (120 in total) and 320 px left and right**, using
59 % of the screen; 6× at 1440p is **exactly** 1440 high, so it does *not* exceed
the screen; and a 240-line picture fills 1080p only at **4.5×**, a non-integer.

### 3.2 The three meanings

| Meaning | What it is | Verdict |
|---|---|---|
| **Native-resolution output**, integer scale, border | the same pixels, 4×/6×/9×, crisp | **ship** (it is what `fit_scale` does today) |
| **Fill the screen at 4.5× (1080p)** | integer pre-scale + linear final pass = *sharp-bilinear*, §5 | **optional**, `--filter sharp` |
| **Crop** (zoom-to-fill 4:3 → 16:9 loses 60 of 240 lines, 25 %) | hides the top of the picture: the hero's head at the screen top and the HUD fall outside | **reject** |
| **Stretch** (4:3 → 16:9, ×1.333 horizontally) | distorts the art | **reject** |
| **A taller view** (480×270 gives 4× on 1080p exactly) | changes the vertical camera, the y wake windows and the level design | **out of scope**; if wanted, its own study **[H]** |
| **HD art** | `docs/research/02-resolution.md` L3 | not without new art |

### 3.3 What `play` does today **[V]**

- The window is created at the **profile's surface** (1920×1080 or 320×240):
  `SDL_WINDOW_SHOWN` only (`sdl_window.py:197-206`), **no `RESIZABLE`, no fullscreen**;
  on a 1366×768 laptop the 1920×1080 window overflows.
- The scale is `plan_layout` → `fit_scale` (integer, centred), applied by **SDL's own
  nearest** (`set_scale_quality_nearest`, `sdl_window.py:188`); the filter in
  `PresentSettings` is **ignored** by `play` and `window` (the comment at `cli.py:1018`).
  The modern profile's default `epx-aa` exists only in `present` (a PNG).
- **`play` never reads `config.json`** (`load_or_create` is called once, in `present`,
  `cli.py:867`); `play` has no `--filter`, `--surface` or `--scale`. The launcher builds
  `play`'s argv from its own stored settings (`launcher/core.py:581-616`).
- **`play` does not use the C presenter**: `native/renderer.c` is 87 lines of
  palette/blit/fade, built by CI only (`native/Makefile`), and nothing in `src/` loads
  it (no `CDLL` of it). The only compiled thing `play` touches is SDL2 itself.

## 4. Question C — the filters

### 4.1 What "antialiasing" can honestly mean here

The picture is a **fixed 16-bit bitmap composed by blitting sprites and tiles**; there
is no polygon edge. So **MSAA, FXAA, SMAA and TAA do not apply** (they need geometry,
depth, or a temporal history we do not have). What a player means by it is one of:

1. **Softening the staircase when pixels are enlarged** — a *scaling* filter (sharp-bilinear, EPX, hq/xBR).
2. **Removing shimmer when the scale is not an integer** — the same, for fractional fits.
3. **A CRT look** — scanlines / mask; not antialiasing, but what people ask for next.

The art is **heavily dithered**: in four rendered frames **6.9–8.1 %** of the pixels
are strict one-pixel checker pixels (all four neighbours equal each other and differ
from the pixel) **[M]**. Any filter must keep those, or the sky and the shadows
go grey.

### 4.2 Options, measured

Mean ms per frame, 300 frames after 20 warm-up, `SDL_VIDEODRIVER=dummy`, software
renderer, **including the ctypes calls and the 150 KiB texture upload**. Source is 427×240
unless stated **[M]**:

| # | Option | 1080p (4× → 1708×960) | 1440p (5×) | 2160p (8×) | Notes |
|---|---|---|---|---|---|
| 1 | **nearest** (today) | **1.08** | 1.84 | 5.43 | 320×240 at 1080p: 0.99 |
| 1b | nearest at a non-integer rect (4.5×) | 1.31 | 2.26 | 6.10 | cheap but **shimmers** (columns 4 and 5 px wide, moving with the camera, `docs/research/02-resolution.md` §2.3) |
| 2 | **sharp-bilinear** (nearest to an integer *target texture*, then linear to the exact rect) | **4.21** | 7.41 | **17.64** | 320×240 at 1080p: 3.25; plain linear 3.7 / 6.4 / 14.7 |
| 4 | nearest + scanline overlay (a static ARGB texture, blended) | 1.71 | 3.81 | 10.84 | +0.6 / +2.0 / +5.4 over nearest |
| 3 | **EPX, our own C**, 2 passes → 4×, pure compute | 1.2 | 1.2 | 1.2 | 0.27 ms for one 2× pass; 3d: + upload + present = **3.08** / 3.30 / 4.65 |
| 3p | EPX-AA, our pure-Python `scaler.epx_aa` | — | — | — | **~150 ms** (module docstring); cannot run in `play` |
| 5 | hq / xBR family | not built | | | rejected on principle, below |

Under `Xvfb` with the **x11 driver** the present itself dominates (35 ms at 1080p for
*nearest*: the X server shares the only CPU); the *deltas* over nearest there —
**+3.9 ms** sharp-bilinear, **+2.4 ms** scanlines, **+2.7 ms** C-EPX — match the dummy
run, so the extra cost of a filter is real and the absolute x11 number is a property
of the sandbox, not of the code **[M]**.

### 4.3 Per option

| Filter | Ships? | Why |
|---|---|---|
| **Nearest** | **default** (and `--authentic`, always) | exact block copy; no colour invented; shimmer-free at integer fits. 1–5 ms. |
| **Sharp-bilinear** (`--filter sharp`) | **ship, for fractional fits only** | The one filter that fixes a real defect (1080p's 4.5× and any resized window) and keeps dither: integer-prescale means the blend zone is one output pixel wide at each source edge. **Possible with the ctypes SDL2 we use [M]**: `SDL_CreateTexture(…, TARGET)`, `SDL_SetRenderTarget`, `SDL_SetTextureScaleMode` all resolve in SDL 2.32 and the two-pass run above is real. At an integer fit pass 2 is skipped, so it costs **0**. Needs SDL ≥ 2.0.12 for per-texture scale mode; on older SDL the hint at creation time is the fallback **[H, untested]**. |
| **Scanlines** (`--scanlines`) | **optional toggle, default off** | +0.6–5 ms on software. Only valid at an **integer** scale ≥ 3 (a darker row every k-th output row); at 4.5× it would moiré, so refuse it there. Cheap enough on a GPU. |
| **EPX / Scale2x** | **reject for `play` now; keep in `present`** | Needs a compiled filter: `play` is stdlib + ctypes, `dependencies = []`, and the C code is CI-only; shipping it means a per-platform binary in the launcher bundle (3 deferred cards, §7). It also **rewrites ~30 % of 2×2 blocks** (28–31 % in four frames) **[M]** — an opinionated look, not a faithful one. It *does* keep dither: **0 of the 5,263–6,186 checker pixels** per frame are altered by `epx_aa` **[M]**, as the module docstring proves. Revisit with a C presenter. |
| **hq2x / xBR** | **reject** | These weigh neighbours by colour distance and smooth anything below a threshold; **a 1-px checker is exactly what they erase** **[H]** — I did not build one, and say so. With 7 % of the picture being dither, one regression there is visible in every frame. |
| **MSAA / FXAA / SMAA / TAA** | **not applicable** | No geometry; FXAA on a pixel-art bitmap blurs the dither and the outlines. |

### 4.4 What a real GPU would change **[H]**

An accelerated renderer does the linear pass in the texture unit: pass 2 of
sharp-bilinear and the scanline blend are free at any resolution, so the software
17.6 ms at 2160p (over the 16.67 ms budget) disappears. `sdl_window` already tries
`SDL_RENDERER_ACCELERATED` first and falls back to software (`sdl_window.py:210-214`).
Not measured: there is no GPU in the sandbox. The upload of 150 KiB per tick, and
`SDL_RenderPresent`, are the other costs; vsync was not modelled.

## 5. Question D — launcher and configuration

### 5.1 Where each option lives

| Option | `play` flag | Config key (`config.json`) | Launcher key (`launcher.*`) |
|---|---|---|---|
| widescreen | `--widescreen [16:9\|16:10\|N]` (off = 320) | `widescreen` | `widescreen` |
| fit | `--fullscreen`, `--scale auto\|N\|fit` | `fullscreen`, `scale` (exists) | `fullscreen` |
| filter | `--filter nearest\|sharp` (`epx-aa` stays `present`-only for now) | `filter` (exists; add `sharp`) | `filter` |
| scanlines | `--scanlines` | `scanlines` | `scanlines` |

`--authentic` = 320 + nearest + no scanlines, and **refuses** `--widescreen`/`--filter sharp`
as the same kind of conflict `--section` already reports. The launcher maps its
stored keys to flags in `play_argv` (`launcher/core.py:581`), behind a
`*_FLAG_AVAILABLE` constant per flag, the pattern `TEXTBOX_FLAG_AVAILABLE`
(`core.py:56`) already uses to ship a setting before its flag.

### 5.2 Adding keys safely — the strict schema

`PresentSettings.from_mapping` raises on **unknown keys** (`config.py:209-218`), as
does `LauncherSettings.from_mapping` (`launcher/core.py:153-159`), and `version` is 1
(`SETTINGS_VERSION`; an unequal version is refused). So **a build older than the new
keys refuses a file that contains them** **[V]**. That is the intended strictness;
the safe procedure is:

1. **Add the key to the dataclass with a default** and to the `known` set — additive,
   `version` stays 1 (the rule FL61 used for `launcher`).
2. **Write a new key only when it differs from its default** (today `to_mapping()` writes
   every field, `asdict`): a user who never turns on widescreen keeps a file that an
   older build still reads, byte for byte. Known-answer test: the default settings'
   `to_mapping()` is unchanged.
3. Accept that a file with the new key is **refused by an older build with a message
   naming the key** (the current text does); do not make the reader tolerant of unknown
   keys just for this — it would hide typos, and the strictness is tested.
4. **Do not rename** `modern`/`filter`/`surface`/`scale`.
5. `play` should start **reading** the shared file (it does not today, §3.3) only in
   the card that adds the first key, and a CLI flag must override it (the order
   `resolve_settings` already uses).

## 6. Prior art and licence

The loader that already ships widescreen (432/512, 199 patch sites) is **unlicensed**
(`license: null`) `[S3]` `[S5]`: only its **facts** (the ranges, the cap, the demo-pinning
idea) are cited here, with no code, comment or prose. EPX and Scale2x are published
algorithms; the C and Python in this study were written from their descriptions
and live outside Git. Our own `scaler.epx_aa` is original work.

## 7. Question E — builder list, tests and cost

Cards are specialist-sized (the unit of `41-measured-cost.md`: ~13–25 min each); no
money. **~11 cards** are the core, plus a reviewer lane that is not counted. Order
matters: B1 is the golden-test card and everything else leans on it.

### 7.1 Widescreen viewport (6 cards)

| # | Card | Known-answer test |
|---|---|---|
| **B1** | **`GameState.view_w = 320` plumbed through**: camera snap/update, `render_tiles`, entry, `run_slice`, and a golden test. `# hotspot: engine/state.py` | **Golden:** a digest of N=300 frames and the end state of a *synthetic* level (our own fixture, no game data), computed on `main` *before* the change, equal after, for the default and for `--authentic`. `_clamp_cam_x(width 1000, feet 500, vw 427)` = 287; feet 100 → 0; feet 990 → 573. |
| B2 | **Rebase wake windows** on `state.view_w` (`enemies`, `thief`, `lemming`, `lorock._in_window`, `pot_hop`, `confetti`, `critters`, `moneybag`); split `DESIGN_W` (layout) from the window width | The §2.3 test: a placement 410 px right of the camera **spawns at 427 and not at 320**; boundary exactly `cam + view_w + 80` spawns, `+ 81` does not; at `view_w = 320` every existing test unchanged. |
| B3 | **HUD anchors** (left / centre `+ (W−320)//2` / right `+ (W−320)`), the readable text box and the end dialog, `SCREEN_CX = view_w // 2` | HUD part origins at 320 equal today's constants; at 426 the lives origin is 285 + 106; `sound_volume_pan` offsets of §2.5 at 213 give the right-hand column of that table. |
| B4 | **Narrow levels and ambient bands**: `view_w = min(requested, plane width)`, critter entry / bug bands on the view width, a test that every table row loads at 426 | 2 of 47 sub-levels are capped (§2.4); the capped frame has no overhang column; the bird enters outside `[0, view_w)`. |
| B5 | **`play --widescreen`**, window source size from the viewport, relayout when the size changes, `--authentic` conflict | `plan_layout((426, 240), (2560, 1440))` = 6×, 2556×1440; `(427, 240)` = 5× (pins the choice of 426). **Done in FL76:** `parse_widescreen`, `Window.set_source_size`, `slice`/`window`/`present` keep no flag (pinned at 320). |
| B6 | **Launcher + config keys** (§5), `play_argv` | An old-format file loads; default `to_mapping()` unchanged; the new key round-trips; an unknown key still refuses. |

### 7.2 Window / fullscreen fit (3 cards)

| # | Card | Known-answer test |
|---|---|---|
| F1 | `SDL_WINDOW_RESIZABLE` + relayout on `SDL_WINDOWEVENT_SIZE_CHANGED`; `--scale auto\|N\|fit` | `fit_scale` golden rows of §3.1 (e.g. 426 on 2560×1440 → 6×). |
| F2 | `--fullscreen` (`SDL_WINDOW_FULLSCREEN_DESKTOP`), a display-aware default window instead of a fixed 1920×1080 | headless: the window size is clamped to the display; the 1366×768 row fits. |
| F3 | Docs and the launcher control for F1/F2 | settings round-trip. |

### 7.3 Filters (2 cards, +3 deferred)

| # | Card | Known-answer test |
|---|---|---|
| S1 | **Sharp-bilinear** in `sdl_window` (target texture, per-texture scale mode, fallback on old SDL), skipped at integer fits; `--filter sharp` | geometry: 4.5× → pre-scale 4×, rect 1917×1080 at 426; integer fit → pass 2 absent; `SDL_SetTextureScaleMode` missing → the fallback path chosen (a fake SDL). |
| S2 | **Scanlines**: a pure `scanline_rows(k)` mask, an overlay texture, refused at non-integer scale | rows `y % k == k − 1` darkened for k ≥ 3, none for k < 3; the overlay is refused at 4.5×. |
| S3–S5 | *deferred* — EPX in C: the port, a build and bundle recipe, and a golden against `scaler.epx_aa` | the same 0-of-N checker-altered rule as §4.3. |

### 7.4 Risks

| # | Risk | Grade | Mitigation |
|---|---|---|---|
| R1 | Wider wake windows change difficulty versus the original | [derived] | modern, opt-in; default and `--authentic` pinned by B1's golden |
| R2 | Recorded `--input` witnesses diverge at any other width | [derived] | witnesses pin `view_w = 320` and refuse `--widescreen` |
| R3 | `VIEW_W` means two things (design width and window width) in `lorock.py` | [V] | B2 splits them; widening it as-is zeroes the Lorock shift |
| R4 | Only L1 and one narrow level were looked at; 13 other first-world sub-levels not | [H] | B4's "every table row loads at 426" smoke, plus a look at each |
| R5 | 4K on software renderer is over budget (17.6 ms) | [M] | accelerated renderer first (already so); note in the docs |
| R6 | A config file with new keys is refused by older builds | [V] | §5.2 steps 1–3 |
| R7 | `hotspot: engine/state.py` and `config.py` collide with sibling cards | [V] | both already carry a `# hotspot` marker; run B1 alone, merge before the rest |
| R8 | Positional-sound change (`SCREEN_CX`) is audible in every level at width ≠ 320 | [derived] | only when `view_w ≠ 320` |
| R9 | The title / map screens are 320 px layouts | [M] (title plane = 320×256) | out of scope: `view_w` is per level, the window relayouts |

## 8. Recommendation

1. **Widescreen: do it, as `--widescreen` (426, with 384 for 16:10), opt-in,** after the
   maintainer accepts option **L** (§2.3). Start with **B1 alone** (the golden test);
   it is the only card that can break anyone today.
2. **Fit: do F1 + F2 before widescreen is announced.** A 1366×768 laptop cannot use
   today's 1920×1080 window at all, and the fix is independent of widescreen.
3. **Filters: ship sharp-bilinear (S1)**, add scanlines (S2) as a default-off toggle,
   keep nearest the default and `--authentic` the only truly pure path. Do **not** ship
   EPX in `play` and do **not** build hq/xBR.
4. **Say "native resolution", not "HD".** The picture stays 240 lines of 1996 art.

## 9. Reproduce

All commands are read-only against the install (`$LOMAX_GAME_DIR`, here
`/game-files/LOMAX (1)/LOMAX`), run from the repo root with `PYTHONPATH=src`. The
harness files are throw-aways in `/home/nwah/Development/RetroLab/artifacts/widescreen/scripts/`
(outside Git); frames and contact sheets are in `…/artifacts/widescreen/` (outside Git;
**no frame, text or hash from the game is in this repository**).

| Claim | Command (file in `scripts/`) |
|---|---|
| Level geometry, placements (§2.1) | `python3 info.py` — prints `3168 640`, `Start 89 407`, `Thief 2298 538` … *(do not paste its full backdrop dump: it prints bitmaps)* |
| Frames at 320 / 427 naive / 427 windows | `python3 proto.py 427 windows OUTDIR` (and `320 naive`, `427 naive`) |
| The §2.3 spawn test | `python3 pop.py 320 naive; python3 pop.py 427 naive; python3 pop.py 427 windows` |
| Level widths, narrower than N (§2.4) | `python3 widths.py` → `sublevels 47`, narrower than 427: **2**, than 384/400: **1** |
| Backdrop plane sizes | `python3 bd.py` → planes 0/11/12/13 = 3168×640 / 592×320 / 560×304 / 320×240 |
| Narrow-level frame (`ED` 20/1) | `python3 narrow.py 427` |
| Dither share, `epx_aa` effect (§4.1, §4.3) | `python3 dither.py` (needs the frames above) |
| Sound table (§2.5) | `python3 snd.py` |
| Draw cost (§2.7) | `python3 drawcost.py 320; … 384; … 427` |
| Fit table (§3.1) | `python3 fits.py` |
| Filter timings (§4.2) | `cc -O2 -shared -fPIC -o libepx.so epx.c` in an **exec-allowed** directory (`/tmp` is `noexec` here), then `N=300 python3 bench.py dummy 1920 1080 427` (also `2560 1440`, `3840 2160`); with `Xvfb :99` and `bench.py x11 …` for the present path |
| The immediates in the original | `objdump -d -M intel --start-address=0x412520 --stop-address=0x4125e8 LOMAX.EXE` shows `lea eax,[eax+ebx*1+0x140]` at `0x412535`; `--start-address=0x4120f0` shows `sub ecx,0xa0` at `0x4120fc` (the disassembly of the second window starts mid-instruction; the `0xA0` is the one §2.11.f already cites) |

Guards: `grep -rniE '[0-9a-f]{64}' docs/roadmap/51-widescreen-and-filters.md` is empty;
`git status --short` shows only this file, the open-question row, and the CHANGELOG line.
