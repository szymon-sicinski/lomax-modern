# 54. 120 fps and high-refresh displays for `play` — feasibility study

> **Status: implemented in 0.5.x development, then REMOVED at the maintainer's request (the feature did not launch at 120 on his machine and caused issues); not shipped; the study is kept for reference.** The body below is the historical record and still describes the removed `--fps` option, the launcher control and `engine/interp.py` as planned or built; none of them exist (card REVERT-FPS). Released 0.5.0 never had them.

> **Status: proposed — a study, not a plan of record.** Docs only: no engine code, no
> flag, no dependency, no version bump. Written against `main` = `2a76da8` (2026-12-14),
> card FL91, answering the maintainer's request *"investigate the possibility to add 120
> fps support. If it is not a big effort, add settings to the launcher and CLI."*
>
> Grades: **[V]** read from code or a document in this repository (file given), **[M]**
> measured by a command in [§9](#9-reproduce) on the maintainer's install, **[derived]**
> arithmetic on graded numbers, **[H]** a judgement or an unmeasured expectation.
> Timings come from a **1-CPU sandbox shared with other jobs** (Python 3.14.10, SDL2
> `dummy` video driver); the same command gave 5.0 ms and 7.1 ms per 60 Hz tick on two
> runs minutes apart, so read them as ±30 %.
>
> **Copyright stance (unchanged):** nothing from the game is in this repository. The
> example frames and clips are in `/home/nwah/Development/RetroLab/artifacts/fps120/`
> (**outside Git**); no frame, pixel or hash of the game appears here.
>
> **Could not run or verify here:** a 120/144 Hz display (the sandbox has none; Xvfb and
> the `dummy` driver have no refresh behaviour), a GPU (SDL used its software or the
> sandbox's renderer), real tearing or pacing on a monitor, a real window at 120 Hz.
> Every statement about what a monitor shows is **[H]**.

## 0. The answer in one screen

1. **Yes: render interpolation (option A) at 120 fps is feasible and small.** The
   simulation stays exactly as today (60 Hz tick, same code, same witnesses and goldens);
   only `play`'s presentation loop draws one extra frame per tick with the hero, camera
   and moving enemies placed half-way between the previous and the current tick. I built a
   throw-away prototype (no engine change, ~40 lines, outside Git) and ran it on level 1:
   the camera, which today steps 3 or 4 px every 16.7 ms and then holds, steps 1 or 2 px
   every 8.3 ms **[M]**; the hero's screen-x is identical in the extra frame (0 px
   difference over 150 ticks) **[M]**.
2. **It fits the renderer at 120 fps, not at 180/240.** One 60 Hz tick costs 5.2 ms
   (tick 0.12 + draw 3.7 + present 1.4) **[M]**; with one extra draw+present it costs
   10.4 ms (62 % of the 16.7 ms budget; 65–77 % with widescreen, `--filter sharp` or a
   1080p window) **[M]**. Three frames per tick (180 Hz) are 86–98 %; four (240 Hz) are
   118–155 % — they **do not fit** **[M]**. The p99 at 120 fps is 15–19 ms, i.e. about 1 %
   of ticks overrun the budget here **[M]**; §6 adds a guard so an overrun never slows
   the game.
3. **Option B (simulate at 120 Hz) is rejected, with a measurement.** Halving the hero's
   kinematics and ticking twice as often moves the hero 0.7 px off after 3 s in a straight
   run, lands one tick later and peaks 3.4 px higher in a jump, and is 47 px apart at
   tick 225 (I did not trace why) **[M]** — for the hero alone; the world has hundreds of per-tick
   constants and tick-counted timers (§3.2).
4. **Option C alone (present the same frame twice) is worth nothing visible** and is not
   the minimum: a 120 Hz screen already shows each 60 Hz frame twice today (§1.3). It
   only matters as the plumbing for A.
5. **The GPU-side shortcut (draw once, slide the texture) is rejected:** it makes the extra
   frame nearly free (≈ 0.5 ms [derived]) but the hero would wobble ±1.5–2 px every frame
   [derived], and the hero cannot be split into its own layer without re-writing the
   draw order (§4.3).
6. **Verdict: ship it, opt-in, as `play --fps 120` (and `auto`), in 3 builder cards.** The
   coordinator's "small" rule **holds** (§7): ≤ 3 cards, simulation untouched, default and
   `--authentic` byte-identical, no new dependency, cost fits at 120. What it does **not**
   do: 144/165/240 Hz displays get 120 (an uneven beat on 144, §5), and half-pixel
   motion is impossible on a 320×240 source (§3.1).
7. **One measurement from the maintainer settles the unknown** (§8): the existing
   `--perf` line for 20 s, plus his monitor's refresh rate.

## 1. How time is handled today

### 1.1 The loop **[V]**

`play` is `_cmd_play` in `src/lomax_modern/cli.py`. It does not own a loop: it hands
`run_slice` (`engine/run.py`) a `script` (called before each tick; it polls the window's
input once) and an `on_frame` callback.

```
run_slice: for tick in …:
    state.tick(script(tick, state))     # one 60 Hz logic tick       -> perf "tick"
    sound / music update                #                            -> perf "audio"
    captured = render_tiles(level, state)   # one full 320x240 draw  -> perf "draw"
    on_frame(tick, captured)            # play's callback:
        window.present(frame)           #   convert, upload, flip    -> perf "convert/upload/flip"
        HUD line, quit test
        time.sleep(started + frame_count/60 - now)   # absolute deadline -> perf "pace"
```

- **Tick rate:** `TICK_RATE = 60` (`engine/entities.py`), the pacing constant is
  `_WINDOW_TICK_SECONDS = 1/60` (`cli.py`). One tick, one draw, one present, one sleep:
  ticks and presents are **coupled 1:1 [V]**.
- **Pacing:** `time.sleep` to an **absolute** deadline `started + frames/60` (no drift,
  no busy loop). An overrun is not caught up by dropping frames: the next sleeps return
  immediately until the deadline is met again, so a slow machine plays slow-motion rather
  than skipping **[V]**.
- **vsync: not requested [V].** `create_renderer` calls
  `SDL_CreateRenderer(window, -1, SDL_RENDERER_ACCELERATED)` with no
  `SDL_RENDERER_PRESENTVSYNC` and falls back to `SDL_RENDERER_SOFTWARE`
  (`sdl_window.py`); `grep -rn VSYNC src` finds nothing. `docs/roadmap/51` §4.3 says
  vsync was not modelled either. SDL2's own default is vsync off unless a flag or the
  `SDL_RENDER_VSYNC` hint says otherwise (SDL documentation, from memory; **[H]**).
- **Input:** polled once per tick, before the tick (`keyboard_script` →
  `window.poll_input`). `poll_input` and `poll_quit` **drain the whole SDL event queue**,
  so a second poll between two draws would swallow key edges (§6, risk R3) **[V]**.
- **What `fps=` and `--perf` measure [V]:** the HUD line's `fps=` is presented frames
  per second over the last interval (`frame_count − hud_frames`)/Δt; the final `play:`
  line is the whole-run mean. `--perf` (`perf.py`) books time per phase
  (`tick`, `draw`, `convert`, `upload`, `flip`, `audio`, `other`); `frame` is their sum
  **without** `pace`, i.e. the CPU cost of a frame. SDL scales inside `flip`, so there is
  no separate scale phase.

### 1.2 Does the window present at the monitor's refresh or at 60?

At **60** — the loop's own sleep decides, not the monitor **[V]**. Nothing asks the
display for its refresh rate (`display_size()` reads the desktop mode's width and height
only; the same `SDL_DisplayMode` struct carries `refresh_rate` at index 3, which is
where `auto` (§5) would read it; under the `dummy` driver it answers 60 **[M]**, which
proves the call path, not a real monitor).

### 1.3 What a 120 or 144 Hz monitor shows today **[H]**

None of this can be observed here; it follows from the loop above.

- **120 Hz:** 60 presents per second land on a 120 Hz scan-out, so each frame is shown
  for 2 refreshes, with `time.sleep` jitter occasionally making it 1 or 3. That **is**
  "60 shown twice" — the baseline an interpolated 120 fps has to beat.
- **144 / 165 Hz:** 144/60 = 2.4 refreshes per frame: an uneven 2-2-3-2-3 beat (judder),
  inherent to showing 60 fps on 144 Hz and present in every 60 fps game without VRR.
- **Tearing:** presents are not synchronised to the vertical blank (no vsync flag), so a
  present can land mid-scan-out. Under a compositing window manager (Wayland, DWM,
  most X11 desktops) the compositor usually hides it; fullscreen without a compositor can
  show a tear line. Whether the maintainer sees tearing today is unknown (Q100).

## 2. What the original did

- **Logic: 60 Hz** from a `WINMM.timeSetEvent` timer (`docs/roadmap/15-strategy-report.md`
  §6; `docs/research/01-platform-assessment.md` table row "Tick rate", `mov ebx, 0xA7` in `Game_Frame`;
  `docs/file-formats.md` §2.9) **[V]**.
- **A catch-up loop, not a limiter [V]:** the player routine `0x40FB70` and the entity
  updates are called once per logic tick from the loop at `0x404C5B`–`0x404C9F`, at most
  **5 ticks per rendered frame** (`0x404C1F`) (`file-formats.md` §2.6.2, "The per-tick order", and §2.13.f). So
  the original already **decouples logic from rendering**: the logic is a fixed 60 Hz,
  the picture is drawn once per rendered frame, and a slow machine runs several ticks
  between two pictures. It never drew *more* than once per tick on its 1996 hardware, and
  it had no interpolation (positions are 16.16 fixed point and every blit truncates to
  whole pixels: `int(player.x)` in `render.py`, `e.x >> 16` for enemies).
- **Re-read for UPS-6b [V, objdump of `LOMAX.EXE`, `0x404C1F`–`0x404CA6`]:** the ticks owed are
  clamped to 5; each tick polls the input (`0x416660`) again; every tick but the last calls the
  draw handler (`0x40F040`) with the catch-up flag `0x461C8C` = 1, which the blit routines read
  (that this skips the pixels is **[H]**, `file-formats.md` §2.6.2), and the last tick draws. `play --sprite-scale 2/4` copies the rule with a cap of
  2 extra ticks (**[H]**, our choice) and skips the draw entirely.
- **Prior art:** `Lomax+` (unlicensed, `docs/research/03-prior-art.md` §3.2) lists a
  "high frame rate / VSync override" and `02-resolution.md` says it "genuinely needs
  engine hooks for >60 FPS logic" **[S3]**. Facts only; no code was read or used, and its
  approach (patching the original's logic rate) is not ours — we keep the 60 Hz tick.
- **Consequence:** the simulation at 60 Hz is the ground truth for every recorded
  witness, golden and timing measurement in this repository. It stays.

## 3. Options

### 3.1 (A) Render interpolation — **recommended**

**Idea.** After each 60 Hz tick the loop holds two snapshots of the draw positions,
*previous* and *current*. It draws N frames per tick at α = k/N, k = 1..N, where the last
(α = 1) is exactly today's frame. For N = 2 the extra frame is at α = ½.

**How the engine exposes draw positions [V].** Everything is read straight from `state`
by `render_tiles` (`engine/render.py`), as integers at the blit:

| Thing | Where it lives | Draw reads |
|---|---|---|
| Hero | `state.player.x/y` (float px; 1/32-px fractions, e.g. 496.15625) | `int(player.x)`, `int(player.y)` via `pose_top_left` |
| Camera | `state.camera` (`CameraRig`): `cam_x` int px, `cam_y_fp` 16.16 | `camera()` → `cam_x`, `cam_y_fp >> 16` |
| Henchlemmings | `e.x`, `e.y` (int), `e.x16/y16` 16.16 | `e.x`, `e.y` |
| Moneybags, coins | `x16/y16` 16.16, `x`/`y` are properties `>> 16` | `bag.x`, `coin.x` |
| Thieves, Lorocks, pots, rocks, lids, lemmings, critters, particles | each its own class and field names (`x`/`y`, `px`/`py`, `x16`/`y16`, list slots) | per-type draw functions |

So there are **no float draw positions**: every blit snaps to a whole *source* pixel.
`camera.cam_x` is whole pixels per tick by the original's rule (x = feet − view/2, no
smoothing, `file-formats.md` §2.11.f) **[V]**; in L1 it moves 3 px (89 of 150 sampled
ticks) or 4 px (55) per tick while running, identical to the hero's step **[M]**.

**How to carry "previous" cheaply.** One dict per tick, built from the *draw-visible*
fields only: `{id(obj): (x, y)}` for the entity lists plus two tuples for hero and camera
— about 30 entries on L1, microseconds; no `copy.deepcopy`, no `Snapshot` (that is the
save-state serialiser). The prototype's snapshot (`snap()`) is 6 lines **[M]**.

**How to draw at α without touching the draw code.** The prototype temporarily *overwrites*
the draw-visible positions on the live state (`p.x`, `camera.cam_x`, `e.x`…) with the
interpolated integers, calls the unmodified `render_tiles`, and restores them in a
`finally`. The state is thereby only read **by the draw**, and the sim never sees a
changed value because the restore runs before the next tick. This is the cheapest design:
it adds no parameter to any `draw_*` function. Its price is the discipline "restore is
exact" — a unit test compares `Snapshot.to_dict()` before and after (§6).

**Interpolating on the source-pixel grid — and why that is enough.** Every position is
floored to an integer at the same α for hero, camera and enemies, so a hero that is
camera-locked stays at the same screen x in every sub-frame (0 px difference over 150
ticks **[M]**) — a constant offset survives flooring. A step of *d* px per tick becomes
⌊d/2⌋ and ⌈d/2⌉: the L1 camera goes from **3, 0, 3, 0 / 4, 0, 4, 0 px per frame** to
**1,2,1,2 / 2,2,2,2** (measured sequence for the 120 Hz timeline: `1,2,2,2,1,2,2,2…`
across the 3/4 steps **[M]**). A 3-px step cannot be split evenly on a 1-px grid
(1+2), a mild residual judder that is far better than 3+0. True half-pixel motion would
need drawing the world at 2× the source (an N× render path); the art is 320×240 raster
and there is no such path (`render.py` blits whole-pixel sprites; FL88 and
`51` §3 conclude the same for "HD") so I do **not** propose it **[H]**.

**Combination with the display options [V/derived].** Interpolation changes *what frame
the engine hands to `window.present`*, not the frame's format, so every filter works
unchanged — nearest, `--filter sharp` (the sharp path renders into an SDL target
texture), `--scanlines` (a static mask overlay, independent of content), `--widescreen`
(only `view_w` changes), fullscreen/resize (layout only). Cost with each is in §4.2.

**What must NOT be interpolated, and how each case is handled**

| Case | Rule | Grade |
|---|---|---|
| Animation frame changes (pose, clip step) | untouched: the draw reads the *current* tick's pose in the extra frame, so a pose change appears ½ tick (8.3 ms) before the interpolated position finishes its step; invisible | [H] |
| HUD, text box, `LET'S GO!` banner, fades and dissolves | screen-space, drawn from state counters, never snapshotted; they step at 60 Hz as they do now (a fade changes 1/64 per tick) | [V] draw order, [H] look |
| Level entry, death rebuild, respawn at a `Revive`, the Exit hand-over and its dissolve, sub-level changes | **teleport guard:** if the hero's drawn position moved more than 32 px in either axis since the previous snapshot, or the level/`tick_count` is discontinuous, the sub-frame is drawn without interpolation (the same frame as α = 1) | prototype [M] for hero, rule [H] |
| Spawn / despawn | an entity is interpolated only if its `id` is in **both** snapshots; a new one is drawn at its spawn position; a reused `id` is caught by the same 32-px guard | [H] |
| Backdrop wrap / sky drift | derived from `camera` and `tick_count` inside the backdrop cache; the parallax planes follow the interpolated camera, the sky drift stays per tick | [V] code path, [H] look |
| Worn helmet, clinging Thieves, the burst, the thrown helmet | follow the hero automatically (their origin is the hero's position); the **thrown helmet** (`state.projectile`) is a separate fast mover and belongs in the snapshot | [V] |
| Particles (confetti, rocks, booms, lemming sparks), critters, pots, lids | **not** interpolated in the first cards: slow or short-lived, they keep stepping at 60 Hz. Their error against the ideal path is ≤ half their per-tick step [derived]; their speeds are not measured here [H] | [derived] |

Static world objects need no entry: the camera alone moves them smoothly.

**Not interpolating moving entities at all** (camera + hero only) is a tempting cut: the
extra frame then shows a moving enemy at its tick-N+1 position against the half-way
camera, an error of half its step (a Henchlemming's take-off speed is 1 px/tick,
`HENCH_TAKEOFF_VX`). That is acceptable for slow entities **[derived]**, but not for the hero — the hero is why
interpolating the camera *alone* is wrong (§4.3).

**Latency [derived].** To show a sub-frame *between* two ticks the display must lag the
simulation: at tick N+1 the loop shows α = ½ of N→N+1 first and α = 1 8.3 ms later. So
the picture is **½ tick (8.3 ms) later** than today at N = 2 (the input is still sampled
once per tick, before the tick). I expect nothing visible to be lost in a game at this pace **[H]**; the
alternative (extrapolation) would invent positions and is rejected.

**Prototype evidence [M] (all on the real install, read-only, level 1 = section 0
sub-level 0, 150 ticks of running right with a jump, entry skipped):**
camera px per tick `{3: 89, 4: 55, −2: 3, −3: 3}` (the six negative-step ticks occur early in
the run; I did not investigate them), hero px per tick identical; hero screen-x difference between
the extra and the real frame: **0 px max**; the hero's screen-y differs by up to 3 px in
the extra frame only while it falls, which is real motion (the camera's y eases, §2.11.f).

**Verdict A: ship, opt-in, N = 2 first.**

### 3.2 (B) Simulate at 120 Hz — **rejected**

Halving the tick would give true 120 Hz motion, but the engine is a per-tick machine in
three ways that a half-step does not preserve:

1. **Per-tick constants.** Gravity, speeds and decays are per-tick values (`entities.py`
   `GRAVITY = 0.375`, the `MoveRow` tables, `JUMP_HOLD_*`) and so are at least 14 more in
   the entity modules (`HENCH_GRAVITY`, `COIN_GRAVITY16`, `POT_GRAVITY`, `HOP_GRAVITY16`…
   — `grep -n GRAVITY src/lomax_modern/engine/*.py`) **[V]**.
2. **Tick-counted timers and cadences:** `DEATH_TICKS_HIT_TO_RESPAWN = 214`,
   `HENCH_SPAWN_PERIOD = 4` with the phase `tick_count % 4`, `HENCH_DESPAWN_PERIOD = 3`,
   the 60-draw thumbs-up, 100 idle ticks, a 64-tick dissolve, the 240-tick trapdoor
   (`file-formats.md` §2.23.f thumbs-up, §2.20 trapdoor, §2.22 death) **[V]**.
3. **Per-tick random streams and integer truncation:** the idle cycle, confetti, rocks,
   booms and the critters each draw from their own generator once per tick; positions
   are 16.16 with `>> 16` truncation **[V]**. A different number of draws changes every
   later value, so even a perfectly scaled hero would desynchronise the world.

**Experiment [M]** (`exp_b2.py`, hero only, the *kindest* scaling I could derive:
`GRAVITY/4`, speeds `/2`, accelerations and decays `/4`, hold ramp halved, lockouts and
landing counter ×2, then 2 ticks per 60 Hz tick, same intent on the same wall-clock
time, level 1, no entry):

| | 60 Hz tick | half-step, 120 Hz |
|---|---|---|
| x after 105 ticks of running | 294.24 | 293.62 (−0.62) |
| x at tick 180 (after the jump) | 530.49 | 529.75 (−0.74) |
| jump apex (min y) | 462.53 | 459.18 (3.4 px higher) |
| first grounded tick after the jump | 171 | 172 |
| x at tick 225 | 641.47 | 594.74 (**−46.7**) |
| max \|dx\| / max \|dy\| over the run | — | 81.7 / 34.1 px |

Even with exact kinematics for the hero the result is not the original's (the jump arc,
the landing tick and the position at tick 225 all differ), and nothing but the hero was scaled.
The first, naive scaling (`exp_b.py`: halve everything) was worse (22 px at tick 20).
Every recorded witness, `solve` route and golden in the repository would need
re-recording against a new, unverifiable physics. **Rejected** unless a future card
decides the project is no longer a faithful port.

### 3.3 (C) Present the same frame twice at 120 Hz — **not the minimum**

Mechanically trivial (call `present` twice per tick with a 120 Hz sleep), and with
`SDL_RENDERER_PRESENTVSYNC` it would make the cadence even on a 120 Hz display. But
today's 60 Hz sleep already gives a 120 Hz display "each frame twice" (§1.3); doubling
the presents changes nothing visible and costs 1.4 ms more per tick for the convert and
the flip. **Not worth shipping alone.** The only things in C that A needs are the
sub-frame pacing loop and the counters, so they are **card FPS-1**, not a product.

Enabling vsync on its own is a separate, riskier change **[H]**: with the absolute-deadline
sleep it would make `present` block on the next vblank *and* sleep, which can alias to
30/60 on a display whose refresh is not a multiple of the tick. I do not propose it; the
question "does the maintainer see tearing today?" is Q100.

### 3.4 (D) Other ideas

| Idea | Verdict |
|---|---|
| Time-based α with vsync for any refresh (75, 100, 144, 165) | **Defer** (card FPS-4, optional): needs vsync, a different loop and 2.4 draws per tick on 144 Hz (≈ 12.7 ms [derived], 76 %); only worth it if the maintainer's monitor is 144/165 Hz |
| Draw only the changed part of the frame | Reject: the whole viewport scrolls; no saving |
| Move the draw into a second thread | Reject: GIL, 1 CPU in CI and here; Python 3.14's free-threaded build is not a requirement we can assume |
| Faster pixel conversion (`array('H').tobytes()` instead of `struct.pack`) | Measured, **no gain**: 1.08 vs 1.08 ms for 76 800 px **[M]** (`conv.py`) |
| Interpolate camera only, slide the world texture on the GPU | §4.3: rejected |

## 4. Cost

### 4.1 Today, per 60 Hz tick **[M]**

`scripts/bench_play.py` on level 1 (section 0, sub-level 0), 3000 ticks, SDL `dummy`
driver, no pacing, ms per frame:

| phase | mean | p50 | p99 | max |
|---|---|---|---|---|
| tick (engine) | 0.12 | 0.13 | 0.41 | 0.75 |
| draw (`render_tiles`) | 3.70 | 3.47 | 6.30 | 10.47 |
| convert (`Frame` → bytes) | 0.89 | 0.87 | 1.49 | 2.33 |
| upload | 0.03 | 0.03 | 0.09 | 0.26 |
| flip (SDL scales + presents) | 0.46 | 0.44 | 1.03 | 1.94 |
| **frame** | **5.22** | 4.94 | 8.19 | 12.05 |

(600-tick run: 5.48 / 8.42 / 9.53.) Draw is 71 % of the frame **[derived]** — FIX-J measured ~85 %
and it is 71 % today; convert is 17 %, the SDL flip 9 %. The budget
of a 60 Hz tick is 16.67 ms; of one 120 Hz *frame* it is 8.33 ms. A single frame
(5.2 ms mean, 8.2 ms p99) therefore fits a 120 Hz frame budget **only with no spare**,
and only because the tick (0.12 ms) is tiny.

### 4.2 With the prototype's interpolation loop **[M]**

`cost_interp.py`: tick + snapshot + N × (draw at α + present), 500 ticks after a 60-tick
warm-up, `dummy` driver, ms per **tick** (budget 16.67):

| configuration | N=1 (60) | **N=2 (120)** | N=3 (180) | N=4 (240) |
|---|---|---|---|---|
| 320×240, nearest, 1280×960 | 5.03 (30 %) | **10.38 (62 %)**, p99 15.1 | 14.38 (86 %) | 19.70 (118 %) |
| 320×240, nearest, 1920×1080 | 5.19 (31 %) | **10.85 (65 %)**, p99 16.1 | 16.35 (98 %) | 21.84 (131 %) |
| 426×240 widescreen, nearest, 1704×960 | 6.38 (38 %) | **12.47 (75 %)**, p99 19.1 | 19.16 (115 %) | 25.75 (155 %) |
| 320×240, `--filter sharp`, 1280×960 ¹ | 7.63 (46 %) | **12.90 (77 %)**, p99 17.9 | 19.68 (118 %) | 25.82 (155 %) |

¹ `--scanlines` was requested too but `play` refuses it at this non-integer 3.2× scale
(a standing rule), so the row measures sharp alone; the overlay is one extra
`SDL_RenderCopy` of a static texture **[V]**. The `dummy` driver has no real GPU or
window-system cost, so `flip` is optimistic: the maintainer's real driver may add to it.

- **N = 2 fits on average** in every configuration (62–77 %) and its p99 (15–19 ms) is
  at or just over the tick budget: about 1 % of ticks overrun here **[M]**. An overrun
  slips the absolute deadline once and is caught up by the next shorter sleeps (§1.1), so
  it costs a hitch, not drift. That is the baseline behaviour today (p99 8.2 ms, so
  none today). Card FPS-1 adds the guard of §6 R4.
- **N = 3 and 4 do not fit** (86–155 %): 180/240 fps are **not** proposed.
- **144 Hz by time-based α** would need 2.4 draws per tick ≈ 12.7 ms (76 %)
  **[derived]** — feasible on this box, a different loop (card FPS-4).

### 4.3 The "GPU-side" variant, evaluated seriously — **rejected**

*Idea:* draw the world once per tick, upload once, and for the extra frame only move the
SDL texture by half the camera step; the extra frame then costs `flip + upload` ≈
0.5 ms **[derived from §4.1]** instead of 5.2 ms (N = 2: 5.7 ms/tick, 34 %), and even
180/240 Hz would fit.

*Why it fails:*

1. **The hero.** The frame contains the hero drawn at its tick-N+1 world position.
   Sliding the whole frame by half the camera step moves the hero by the same half step,
   but the hero should move by *its own* half step relative to the world; in L1 they are
   equal (both 3–4 px per tick **[M]**) so the hero should stay at a constant *screen*
   position and instead would swing ±1.5–2 px every frame **[derived]** — a vibration on
   the one object the eye follows.
2. **A layer split is not cheap.** To keep the hero still, it must be a separate layer. But
   the draw order interleaves it with other things **[V]** (`render_tiles`):
   behind-the-hero enemies, bags and a trapdoor, then the hero and its helmet layers,
   then the puff, the umbrella, clinging Thieves and the front critters, then the text
   box, banner, HUD and fade. That is three RGBA layers with alpha blending in SDL, each
   with its own `convert` (0.89 ms per layer [derived]); the saving is gone.
3. **An edge margin.** The shifted frame has an un-drawn strip of the camera step
   (3–4 px) at one edge; it must be drawn wider (+8 px) at every tick.

So the cheap variant makes the *hero* wrong and the right variant is as expensive as
option A. It is a good idea for games whose hero is not camera-locked; not here. If the
maintainer's machine turns out unable to hold N = 2, the cheapest honest fix is
**to degrade to 60** automatically (§6 R4), not to ship the shortcut.

### 4.4 What the maintainer's machine can probably do **[H]**

A current desktop CPU runs this single-threaded Python at least as fast as this shared
1-CPU sandbox (load average several), so N = 2 should sit at or under 62 % there. That
is an expectation, not a measurement; §8 is the one measurement that settles it.

## 5. Settings design

**Flag: `play --fps {60,120,auto}`**, default `60`.

- *Name:* `--fps` says what it changes (presented frames per second) and matches the HUD's
  `fps=` and `--perf`'s `fps`; the other `--fps` flags in the CLI (`gif`, `anim-clip`) are
  playback rates of *output* files and live on other subcommands. `--refresh` would
  suggest the monitor's rate (which `auto` reads), and `--smooth` does not say what it
  does.
- *Values:* `60` = today; `120` = N = 2; `auto` = N from the display's reported refresh
  rate: `N = clamp(floor(refresh/60), 1, 2)` (60 → 60; 75 → 60; 100 → 60; 120 → 120;
  144/165/240 → 120). 100 Hz and 144 Hz screens get 60 and 120 respectively; for 144 the
  beat is 1 in 6 refreshes (a minor judder) until card FPS-4. Any other integer is an
  error listing the choices: only integer multiples have a clean α grid.
- *Refusals:* `--authentic --fps 120` and `--authentic --fps auto` are errors, as for
  `--widescreen` and `--filter sharp` (`cli.py` `_cmd_play`) — authentic means the
  original's exact output. `--fps 60` with `--authentic` is accepted (the default).
- *Not on* `slice`, `window`, `solve`, `present`, `--witness`/replay paths: they do not
  get the flag (argparse rejects it), so **a recorded run can never be produced at 120**.
  A parser test proves it.

**Where it lives.** `play` does not read the shared `PresentSettings` file (§3.3 of
`docs/roadmap/51`), and the launcher builds `play`'s argv from `LauncherSettings`
(`launcher/core.py`). So the key goes in the **launcher block** only, following exactly
the additive rule of `51` §5.2 **[V]**:

1. new field `fps: str = "60"` on `LauncherSettings`, validated against
   `("60", "120", "auto")` like `widescreen` and `filter`;
2. written to the file **only when it differs from the default** (the existing
   `to_mapping` loop that deletes default-valued `textbox`, `widescreen`, `fullscreen`,
   `filter` gets `fps`), so a user who never touches it keeps a file an older build
   still reads, byte for byte; known-answer test: default `to_mapping()` unchanged;
3. an older build refuses a file that has the new key with a message naming it (strict
   unknown-key schema, kept deliberately);
4. `version` stays 1; nothing renamed.

The argv builder emits `--fps 120` / `--fps auto` only in the **modern** profile (like
`--widescreen`), never in authentic, never for `60`.

**Launcher control.** One `ttk.Combobox` next to the filter control in `launcher/gui.py`:
label **"Frame rate"**, values **"60 (original)"**, **"120 (smooth motion)"**, **"Match
the display"**, with the hint "modern profile only; the game logic always runs at 60".

## 6. Builder list

Three cards, safest first. Each is a ready-to-create card body; each ends with the
standard command block (`python -m compileall -q src tests`, `python -m pytest tests -m
"not realgame" -q`, `grep -rniE '[0-9a-f]{64}'` on the diff empty, `git status --short`
shows only the expected files). Collision note: all three touch `cli.py` `_cmd_play`
(marked `# hotspot: cli.py`) and FPS-3 touches `launcher/core.py`/`gui.py`; run them
serially and merge between cards.

### FPS-1 — `--fps` plumbing and the sub-frame loop, default byte-identical (≈ 1 card)

*Build:* `play --fps {60,120,auto}` parsing and refusals (§5); a sub-frame loop in
`_cmd_play`'s `on_frame` (present N times per tick with 1/(60·N) absolute-deadline
sleeps; **every** sub-frame is the same real frame until FPS-2 lands); `auto` reads
`refresh_rate` from the display mode (`display_size` sibling); per-present counters:
HUD `fps=` and `--perf` `fps` count presents, `--perf` gains `frames/tick`; a
**guard**: if the rolling frame cost exceeds 90 % of the tick budget for 1 s, drop to N = 1
and print one `play: frame rate lowered to 60 (this machine cannot keep up)` line; the
sleep deadline is always derived from the *tick*, so the simulation never slows because
of extra presents.
*Known-answer tests:* (1) default: `play --fps 60` and no flag produce the identical
sequence of `window.present` calls on a fake window (count, bytes), and the argparse
default is `60`; (2) `--authentic --fps 120` exits 2 with the message, `--authentic`
alone and `--authentic --fps 60` are unchanged; (3) `slice/window/solve/present --fps`
are argparse errors; (4) `auto` maps refresh {50, 60, 75, 100, 120, 144, 165, 240, 0
(unknown)} to N {1, 1, 1, 1, 2, 2, 2, 2, 1}; (5) with a fake clock and N = 2 the
presents are 8.33 ms apart and the tick is still every 16.67 ms; (6) a fake 20 ms frame
cost lowers N to 1 once and logs once.
*Risk:* until FPS-2 the flag changes nothing visible; keep it undocumented until then.

### FPS-2 — `engine/interp.py`: draw-position snapshot and overlay (≈ 1 card)

*Build:* a new module with `snapshot(state) -> dict` (hero `int(x)`, `int(y)`; camera
`cam_x`, `cam_y_fp`; `{id(obj): (x, y)}` for Henchlemmings, Moneybags and coins,
Thieves, Lorocks and the thrown helmet) and `at_alpha(state, prev, cur, alpha)` — a
context manager that overwrites exactly those fields, with the 32-px teleport guard and
the "id in both snapshots" rule, restoring them in a `finally`; wire it into the
FPS-1 loop so sub-frames k < N are drawn through it. **No change** to `render.py`, to any
`draw_*` or to `state.tick`.
*Known-answer tests (synthetic level, no game data):* (1) hero at x = 100 → 104
(4 px/tick), camera 50 → 54: at α = ½ the hero is drawn at 102, camera 52, hero screen-x
constant; (2) 3 px/tick: positions 100 → 103 → floor 101 (steps 1, 2); (3) teleport:
hero 100 → 400 → the sub-frame is **byte-equal** to the α = 1 frame; (4) an entity
present in `cur` only is drawn at its `cur` position; (5) the `finally`: after
`at_alpha` (also when the draw raises) `state.snapshot().to_dict()` equals the value
before; (6) a 600-tick scripted run with N = 2 leaves the final `GameState` dict and the
sound log **identical** to the same run with N = 1 (the simulation is untouched);
(7) the α = 1 frames of an N = 2 run are byte-equal to the frames of an N = 1 run
(the default's golden).
*Risk R1:* an interpolated thing that must not move — the teleport guard and the
test list are the mitigation; add every future entity type to the snapshot **and** the
test. *Risk R2:* the mid frame shows tick-N+1 poses at tick-N+½ positions (§3.1); it is
invisible [H] and is documented, not corrected.

### FPS-3 — launcher control, config key, docs (≈ 1 card)

*Build:* `LauncherSettings.fps` (additive, written only when changed, §5), the argv
emission in the modern profile only, the combobox, `docs/usage.md` and `docs/runbook.md`
rows, a `changelog.d/FPS-3.added.md`.
*Known-answer tests:* default `to_mapping()` has no `fps`; a file with `"fps": "120"`
round-trips; a file without the key loads (old file); a bad value raises `ConfigError`
naming the key; the argv for authentic has no `--fps`; for modern/`120` it has
`--fps 120`; the combobox choice maps to the three stored values.

### Deferred (not in the three cards)

- **FPS-4 (optional): `--fps` any rate with vsync and time-based α** — only if the
  maintainer's monitor is 144/165 Hz (§8). Needs `SDL_RENDERER_PRESENTVSYNC`, a loop that
  derives α from the clock, and adaptive 2–3 draws per tick.
- **Particles, critters, pots and lids in the snapshot** — only if the maintainer
  notices them stepping.

### Risks

| # | Risk | Grade | Mitigation |
|---|---|---|---|
| R1 | Interpolating a thing that must not move (a teleport, a respawn, the Exit hand-over) | [H] | 32-px guard, `id` in both snapshots, FPS-2 tests 3–4; level/`tick_count` discontinuity resets the snapshot |
| R2 | The extra frame mixes tick-N+1 poses and flags with N+½ positions | [H] | accepted, documented |
| R3 | A second event poll between sub-frames swallows key edges (`poll_*` drain the queue) | [V] | poll **once per tick**, before the tick, as today; sub-frames call no `poll_*`; quit/resize are handled one tick later |
| R4 | N = 2 overruns on a slow PC and the game slows below real time | [M] p99 15–19 ms here | FPS-1 guard drops to 60 and says so; deadlines come from the tick |
| R5 | Audio sync | [V] | sound and music are driven per **tick** (`run_slice`), not per present; unaffected |
| R6 | `--perf` / HUD `fps` double | [V] | defined as presents/s; add `frames/tick`; the `play:` summary line states the rate |
| R7 | Input latency | [derived] | +8.3 ms at N = 2 (½ tick) from the display lag of §3.1; input still sampled per tick, so **no gain in latency, a small loss** |
| R8 | Real-monitor behaviour (tearing, 144 Hz beat, VRR) cannot be tested here | [H] | Q100 and §8 |
| R9 | `cli.py` / `launcher/core.py` collide with sibling cards (widescreen, filters) | [V] hotspot markers | run serially, merge between cards |

## 7. Verdict and the coordinator's "small" rule

**Ship it — opt-in, `--fps 120` / `auto`, N = 2 — as three builder cards.** Honest limits:
it helps only on a ≥ 120 Hz display (on 60 Hz it must not be turned on: the guard and
`auto` keep it at 60), the motion gain is whole-source-pixel (1,2,1,2 not 1.5,1.5), the
latency rises by 8.3 ms, and 144/165/240 Hz displays get 120.

| Rule | Holds? |
|---|---|
| ≤ ~3 builder cards | **Yes** — FPS-1, FPS-2, FPS-3 (FPS-4 is optional and not needed for 120) |
| Simulation exactly as today | **Yes** — `state.tick` and `render.py` untouched; FPS-2 test 6 asserts the state and sound log are identical to N = 1 |
| Default and `--authentic` byte-identical | **Yes** — default `60`, authentic refuses the flag; FPS-1 test 1 and FPS-2 test 7 are the goldens |
| No new dependency | **Yes** — stdlib + the SDL2 already used |
| Cost fits the renderer | **Yes at 120** (62–77 % of the tick budget [M]); **no at 180/240** [M]; a guard covers machines slower than this sandbox |

It is **not** "only for a monitor the maintainer has": any 120 Hz display benefits. It
**is** untestable here for real; §8 closes that.

## 8. The one measurement to ask the maintainer for

On his PC, in the folder where he runs the game, for 20 seconds in the 60 Hz mode that
exists today (no new code needed):

```
lomax-modern play "<LOMAX folder>" --section 0 --sublevel 0 --seconds 20 --perf 2> perf.txt
```

Paste **the last three `perf:` lines** from `perf.txt` and **the monitor's refresh rate**
(Windows: Settings → Display → Advanced display; Linux: `xrandr` or the desktop's
display panel), and say whether he sees **tearing** with the current build. Reading
the paste: `frame` ≤ 5.5 ms mean and p99 ≤ 8 ms → 120 fps is comfortable (as here);
`frame` 6–8 ms → 120 works but the guard may trigger; `frame` > 8 ms → keep `120` off by
default and let the guard decide. A 144/165 Hz answer promotes FPS-4.

## 9. Reproduce

All commands are read-only against the install (`LOMAX_GAME_DIR`, here
`/game-files/LOMAX (1)/LOMAX`), run from the repository root on `main` = `2a76da8`; the
throw-away prototypes and their outputs are in
`/workspace/retrolab/scratch/fl91/` and copied to
`/home/nwah/Development/RetroLab/artifacts/fps120/scripts/` (**outside Git**).

| Claim | Command |
|---|---|
| Per-phase cost today (§4.1) | `LOMAX_GAME_DIR=… python3 scripts/bench_play.py --ticks 3000` |
| Cost of N = 1…4 (§4.2) | `python3 cost_interp.py` (SDL `dummy` driver) |
| Option B (§3.2) | `python3 exp_b2.py` (fair scaling), `python3 exp_b.py` (naive) |
| Camera/hero steps and the hero's constant screen-x (§3.1) | `python3 xcheck.py` |
| Pixel conversion alternatives (§3.4) | `python3 conv.py` |
| Display-mode call path (§1.2) | `python3 refresh.py` |
| Example media | `python3 media.py`, then `ffmpeg` as in the artifact folder: `side_by_side_120fps.webm`, `side_by_side_quarter_speed.webm` (the same clip at ¼ speed so every frame is visible), `frame_strip_dup_vs_interp.png` — left/top = today's 60 fps each frame twice, right/bottom = the prototype's interpolated 120 |

Guards: `grep -rniE '[0-9a-f]{64}' docs/roadmap/54-high-refresh-120fps.md` is empty;
`git status --short` shows only this file, the Q100 row and `changelog.d/FL91.docs.md`.

**Limitations.** One machine (shared 1-CPU sandbox, `dummy` video driver, no GPU, no real
window system, no 120 Hz display), one level (L1), one scripted input (run right with a
jump), 150 ticks of interpolation evidence; the teleport guard, spawn/despawn rule and the
non-hero entity types beyond the Henchlemmings were **not** run; what a monitor shows is
reasoned, not observed; the half-step experiment scales the hero only.
