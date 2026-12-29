# 52. Automatic upscaling of the game's art — feasibility study

> **Status: proposed — a study, not a plan of record.** Docs only: no engine code, no
> flag, no dependency, no version bump. Nothing here ships until the maintainer decides
> (§8). Written against `main` = `caf3a54` (2026-12-14), card FL88, answering the
> maintainer's request *"explore the possibility of automatic assets upscale, so far
> research + examples. My goal is to have clearer and sharper assets."*
>
> Grades: **[V]** read from code in this repository (file given), **[M]** measured by a
> command in [§9](#9-reproduce) on the maintainer's install, **[W]** read on a public
> web page during this study (licences; not legal advice; re-check before relying),
> **[derived]** arithmetic on graded numbers, **[H]** a judgement or an unmeasured
> expectation. Timings are from a **1-CPU sandbox shared with other jobs** (load
> average ≈ 5, Python 3.14.10, numpy 2.5.5, Pillow 13.0.0, torch 2.15.0 CPU wheel), so
> read them as orders of magnitude.
>
> **Copyright stance (unchanged):** the art is read at run time from the user's install
> and never enters Git, CI, tests, fixtures or a release. Everything an upscaler
> produces is *derived* from that art, so every design below is a **local tool that
> writes a cache on the user's own machine and is never distributed**. The example
> images are in a folder **outside Git** (§4); **no frame, sprite, pixel or hash of the
> game is in this repository.**

## 0. The answer in one screen

**Three lines.**

1. **Yes, but it is an edge-smoothing job, not an HD job.** The art is 320×240 indexed
   pixel art with 6–31 colours per sprite; a deterministic pixel-art scaler (EPX /
   MMPX family) cuts the stair-step runs of a silhouette to 0.3–0.6× at 4× **without
   inventing a single colour**, and a stdlib-only version is bit-identical to the numpy
   one and costs ~1.6 s for the whole first world (§3, §6). Nothing can add detail
   that was never drawn (L3 of `docs/research/02-resolution.md` stands).
2. **Learned super-resolution (Real-ESRGAN) does look "cleaner" on scenery, but it is
   a different picture**: it erases the dither, redraws the hero's eye and face, adds
   hundreds of new colours and takes 0.4–5 ms per source pixel on this CPU. It is an
   **optional offline tool for the maintainer's own machine**, never the default and
   never bundled; its weights carry no licence file of their own (§3.5).
3. **Smallest first step:** ship the frame-level filters already estimated in
   [roadmap 51](51-widescreen-and-filters.md) (sharp-bilinear, then our C EPX; ~5
   cards) — and, only if the maintainer wants per-asset control, a **stdlib
   index-space EPX/MMPX pack generator** plus a "render at k×" path (~8 cards, §6).
   My guess in the card ("de-dither + EPX, ML later") is **half right**: EPX yes;
   de-dither **no** — it is the one step that damages authenticity (§3.3).

**Methods × verdict** (details §3; "run" = I ran it here):

| Family | Licence — code / weights | Where it runs | Verdict | Run here |
|---|---|---|---|---|
| (a) EPX, Scale2x, Eagle, Scale3x | published algorithms (EPX: Johnston 1992); we write our own | stdlib | **ship** EPX (2×, 4× = 2 passes) | EPX and Eagle written and run; Scale3x written, not run on the assets |
| (b) MMPX (McGuire & Gagiu 2021) | MIT reference code `[W]`; ours re-implemented from the paper | stdlib / numpy | **ship as the second style** (smoother, not slot-swap-safe) | run |
| (b) hq2x/3x/4x, xBR, xBRZ, super-xBR | hqx LGPL-2.1 `[W]`; xBR libs LGPL-2.1 `[W]`; xBRZ GPL (not re-checked `[H]`) | C / GPU shader | **reject for now** (MMPX fills the slot, MIT) | **not run** — not implemented, no reference code read |
| (c) de-dither pre-pass | ours | stdlib | **optional flag, default off**; not for `--authentic`-like looks | run (numpy RGB + stdlib index versions) |
| (d) Lanczos / bicubic (+ sharpen) | Pillow HPND | numpy / Pillow | **reject** as an asset scaler (blur, 30–99 % new colours); keep bilinear only at the *presentation* stage (roadmap 51) | run |
| (e) Real-ESRGAN x4plus, anime-6B, general-x4v3 | code BSD-3-Clause `[W]`; weights: no separate licence file `[W]`, training-data licences not stated | torch (CPU/GPU) | **optional external tool**, never default, never bundled | run on CPU (sprites, 2 scenes); tile sheets only for the seam test |
| (e) waifu2x, SwinIR / ESRGAN-family, pixel-art-specific nets | not checked | torch / ncnn | **not evaluated** (time-box) | **not run** |
| (f) diffusion / generative | n/a | GPU | **reject** (style drift, non-determinism) | **not run** (note only) |

**Look first at** `/home/nwah/Development/RetroLab/artifacts/upscale/sheets/sheet_overview.png`
(then `sheets/sheet_sprite-hero.png`, `sheets/sheet_scene.png`, `rows/strip_seq_hero_walk.png`).
Outside Git, mode 644, with a `README.txt` that lists every file and the command that
made it.

## 1. The facts I was asked to check first

| Claim in the card | Result | Grade |
|---|---|---|
| Internal render is 320×240 | yes; the engine frame is a `Framebuffer` of packed **B5G6R5** `u16` words (`renderer.py:417`), 320×240 by default | [V] |
| Sprites/tiles are indexed, index 0 transparent, palette slots per layer | yes: a `HEAD` holds **10** palettes; slots 0–3 have 254–255 non-zero entries (241–247 distinct RGB), slots 4–9 have 14–15 (all distinct) | [M] palette table in `measurements.md` |
| Tiles are 16×16 | yes (`CELL_PX = 16`); level 1 is 198×40 cells (3168×640) | [M] census |
| The engine positions everything in integer source pixels | yes: `blit_sprite(indices, w, h, palette, x0, y0)` takes ints; stamps are cached by identity of the index array and the palette (`renderer.py:531–561`) | [V] |
| "A lot" of 1-px checkerboard dithering | **real but a minority.** A *strict* checkerboard field (interior pixel, 4 orthogonal neighbours equal, ≥3 diagonals equal) covers **0–0.8 %** of the opaque pixels of sprites (0.2 % of the HUD), **1.3 %** of tiles, **3.2 %** of the level-1 ground scene and **4.3 %** of a cloud strip. That is a *lower bound* (the mask is strict: soft or 2-colour-irregular dither is not counted) | [M] D1 `dither_share` |
| Hand-made anti-aliasing | not measured; the extracted sprites use 6–31 distinct colours each (hero 29–31, Henchlemming 22, Lorock 31, pot 6, Moneybag 8) | [M] palette counts |
| Sprites are layered keyframes with mirror flags | yes (see `docs/file-formats.md`); the examples were composed through the engine's own layer, mirror and palette code (`extract` in `run_examples.py`), not hand-coloured | [V] |
| `02-resolution.md` says "no HD without new art" | **still true.** What this study adds is the measured difference between *smoothing* and *inventing*; ML invents (§3.5) | [derived] |

Two numbers I will reuse: the median sprite frame is **26×22 px** (p90 66×55, 1787
distinct frames, 2,256,270 px over the two world files and `MAIN`), the hero idle pose is
43×46; at today's 4× on 1080p that is 172×184 screen pixels **[M]** (census,
`scripts/census_memory.py`).

## 2. Question 1 — what "clearer and sharper" means here

I looked at everything at 4× nearest (the "today" column of every row). What limits it,
in the order of how much each is the picture's fault:

| Limit | Evidence | Fixable by upscaling? |
|---|---|---|
| **Staircase silhouettes** | at 4× nearest the mean straight run of a sprite's boundary is **5.8–7.5 output px** (hero 5.8); EPX makes it 2.0–3.1 px (0.32–0.41×), MMPX 2.4–4.2 px (0.41–0.57×) **[M]** D6 | **yes — this is the whole win of (a)/(b)** |
| **Small sprites** | median 26×22 px; nothing to add at 4× | no (only new art) |
| **Palette banding / few colours** | 6–31 colours per sprite **[M]** | no; ML hides it by inventing hundreds of colours, which is a restyle |
| **Dither** | ≤4 % of pixels, strict mask **[M]**; looks like texture at 1×–2×, like noise at 4× | partly: removal is possible (§3.3) but changes the art |
| **Blur from the presentation filter** | sharp-bilinear is measured in roadmap 51 §4 (a final linear pass over an integer pre-scale); not re-measured here | a pack at k× makes the final pass *smaller* (§6.2) **[H]** |

**Three measurable goals** (each is a number the §3 tool already prints, so a future
card can assert it):

* **G1 smoother edges:** mean straight silhouette run at 4× ≤ 0.5 × nearest. EPX
  0.32–0.41 ✔, MMPX 0.41–0.57 (✔ on 4 of 6 classes), Lanczos 0.36–0.44 (✔ but see G2).
* **G2 authentic colours:** no output pixel whose RGB is not in the source, and the
  silhouette ring has no halo (|mean ring luma − nearest's| ≤ 4 levels). EPX/MMPX: 0 new
  colours, ring +0.1…+3.5; Lanczos/bicubic 66–99 % of ring pixels new; sharpened
  Lanczos ring +6.6…+23.6 (bright halo); every Real-ESRGAN model 94–100 % new, ring −3…−12
  (dark outline) **[M]** D3b.
* **G3 stability:** the output of a pixel must depend only on a fixed small window of
  source pixels, so (i) a sprite looks the same wherever it is drawn, (ii) a tile-by-tile
  upscale equals a whole-map upscale once each block carries its context, (iii) no
  flicker between animation frames that share pixels. §5 measures these.

## 3. Question 2 — the method families

All "[M]" numbers in this section are in `measurements.md` in the examples folder
(table names in brackets) and were produced by `run_examples.py` — **one file, stdlib +
numpy + Pillow, torch only for §3.5**, with versions pinned in its header.

### 3.1 (a) EPX / Scale2x, Eagle, Scale3x — ours

*How:* look at the four orthogonal neighbours of a pixel; when two touching ones are
equal and differ from the other two, the matching quarter of the 2×2 block takes that
colour, else the pixel is replicated. 4× is two passes. *Licence:* EPX is described in
a 1999 MacTech article as Eric Johnston's 1992 LucasArts algorithm `[W]`; Scale2x is
the same idea with a different corner rule, first published with AdvanceMAME (the
AdvanceMAME *code* is GPL — **I did not read it**). We write our own from the
description, as roadmap 51 §6 already does for `scaler.epx_aa`. I found no patent
claim in the descriptions I read; that is not a legal opinion **[H]**.
*Runs:* stdlib. **Speed (stdlib, pure CPython, 2×):** 75–156 ns per source pixel;
the whole first world (13,098,638 source px) ≈ **1.6 s**, level 1 alone (1,659,406 px)
≈ **0.23 s** **[derived]** from `purepy_epx.py --timing-only` (0.31 ms for the hero
sprite, 9.0 ms for a 320×240 scene). **Parity:** the stdlib function equals the numpy
reference on **20 of 20** real assets bit-for-bit **[M]** (`--parity`).

| Property | EPX | Evidence |
|---|---|---|
| Dither | keeps it at 2× (contrast retained 0.83–0.98); at 4× the second pass halves it (0.58–0.78) because it rewrites 12–32 % of the 2×2 blocks | [M] D1, D1b |
| Index 0 / alpha | never grows or fades the silhouette (alpha grow 0, no semi-transparent pixel), ring luma change +0.1…+3.5 | [M] D3, D3b |
| Palette slots | **closed** (every output pixel is a source index) **and commutes with a palette permutation** (`recoloured_ok` = 1 on every class) → scale once in index space, recolour per slot at draw time | [M] D5 |
| Tile seams | tile-by-tile EPX differs from the whole map in 3–6 % of the seam band; with a one-block (16 px) context around each block the difference is **0** | [M] D4 `seam_diff`, `seam_diff_ctx` |
| Animation | shift-equivariant (a sprite moved by one source px gives the identical output, `differs` = 0) | [M] D2 |

*Eagle* is the same family and leaves more of the picture alone (rewrites 5–22 %); it
is closed and slot-safe too (ring luma +0.4…
+3.5). *Scale3x* (k = 3) is in the runner but I did not run it on the assets; 2×/4× do not need it. **Verdict:
ship EPX at 2× (and 4× as two passes); keep Eagle as a note.**

### 3.2 (b) MMPX and the hq/xBR family

**MMPX** (McGuire & Gagiu, JCGT 2021) is a 2× scaler that *"preserves the palette,
transparency, and single-pixel features"* `[W]` — exactly the properties §2 asks for.
Reference code is MIT `[W]`; mine is re-implemented from the published listing (the
paper excerpt used is not in the repo). **[M]** It keeps every colour (palette closed =
1.0), rewrites fewer blocks than EPX (5–20 % of source pixels), retains more dither at
4× (0.63–0.85) and gives slightly longer runs than EPX (0.41–0.57×). Its tie-break uses
luma, so it does **not** commute with a palette permutation (`recoloured_ok` = 0): a
slot-recoloured pack must be baked per slot, or the pack kept in RGB (§6.3).

**hq2x/3x/4x** (Stepin, LGPL-2.1 `[W]`), **xBR** (Hyllian; a standalone C library is
LGPL-2.1 `[W]`), **xBRZ** (GPL — not re-checked **[H]**) and **super-xBR** (shader; not
re-checked **[H]**): *how:* they compare YUV distances in a 3×3–5×5 neighbourhood to
choose among edge patterns, so they **invent blended colours** and are not
palette-closed. **I did not run them**: the reference code is (L)GPL, I did not read it,
and writing one from a description is a large piece of work whose result MMPX already
approximates under a permissive licence. Roadmap 51 §4 already rejected hq-style
smoothing for the live filter. **Verdict: reject now; revisit only if the maintainer
wants a rounder look than MMPX.**

### 3.3 (c) De-dither pre-pass

*How:* find pixels inside a strict 1-px checkerboard and replace them by the mean of
the two colours (RGB version) or the nearer of the two (index version, which cannot
invent a colour), then EPX/MMPX. *Licence:* ours. **[M]** On the real art it removes
**~75 %** of the local dither contrast (retained 0.23–0.46) — and that is the problem:
(1) the dithers are the artists' gradients (clouds, leaf shading, shadows); averaging
them turns a soft 2-tone ramp into a flat patch; (2) the RGB version leaves the
palette (up to **4.4 %** of a cloud strip's and 3.3 % of the ground scene's pixels now
have colours not in the source, `palette closed` 0.956–1.0) and loses slot-recolouring; (3) it touches only
0.15–4 % of the pixels, so it does not make the whole picture "sharper". The index-space
version (`purepy_epx.py`, never emits an index outside the palette, leaves non-dither
pixels untouched) avoids (2) only. **Verdict: optional flag, default off, and my
card-time guess is withdrawn** — de-dither is the one pre-pass that *changes the art*.

### 3.4 (d) Lanczos / bicubic, with an edge-preserving sharpen

*How:* classic separable resampling at 2×/4×, optionally an unsharp pass, optionally an
integer pre-scale first. *Licence:* Pillow (HPND). *Runs:* numpy/Pillow, 0.3–0.9 s for the
whole example set. **[M]** The ring of every sprite is a blend: 66–99 % of ring pixels
have a colour that does not exist in the source; plain Lanczos/bicubic *lose* the
dither (contrast retained 0.46–0.74) and the palette (closed 1–30 %); sharpened Lanczos
re-creates contrast (0.9–1.3×) but adds a bright halo (ring +6.6…+23.6 levels) and
rings on the dither. Tile-by-tile resampling differs from the whole map in **34–49 %** of
the seam band (and 3–16 % of the interior: the kernel reaches 2–3 px). **Verdict:
reject as an asset scaler**; the final bilinear pass of roadmap 51 stays, it is a
presentation step.

### 3.5 (e) Learned super-resolution

Real-ESRGAN (Wang et al., 2021) is an RRDB / compact-VGG network trained to undo real-world
blur and noise; it always scales ×4 and is resampled to the requested k. I ran three
publicly released weights on this CPU, loaded with `weights_only=True` after a sha256
check (the pins are in the header of `run_examples.py`; I wrote the two network classes
from the papers' descriptions and matched the state-dict key names — no
`basicsr`/`realesrgan` code was imported), in a scratch venv outside the repo:
`RealESRGAN_x4plus`, `RealESRGAN_x4plus_anime_6B`, `realesr-general-x4v3`.

* **Licence.** The Real-ESRGAN repository is BSD-3-Clause; public Hugging Face mirrors
  state the weights are "distributed under the BSD 3-Clause License … (upstream
  LICENSE)" `[W]`. The release page I downloaded from carries **no separate licence
  file for the weights**, and the licences of the training datasets are not stated —
  I could not verify more than the repository licence, so **do not bundle the weights
  and do not ship a pack made with them**; the user downloads them himself. ESRGAN code
  is Apache-2.0 (from the earlier part of this study; not re-checked **[H]**).
* **Speed on this CPU** (loaded, 1 core): `realesr-general-x4v3` ≈ **0.4 ms/px**,
  `anime-6B` ≈ **1.6 ms/px**, `x4plus` ≈ **5.3 ms/px**, i.e. a 43×46 hero in 0.6–10 s
  **[M]**; for the 13.1 M source px of the first world that is ≈ **1.4 h / 5.8 h / 19 h**
  **[derived]**. A GPU should be 10–100× faster **[H, unmeasured]**.
* **What it does to the art [M] (and to the eye, see the sheets):**
  * *Dither:* contrast retained **0.08–0.14** on scenes/backdrops/hero — the checkerboards
    become smooth gradients; the foliage scene looks painted (`anime-6B` strongest;
    `x4plus` keeps the most texture).
  * *Colour:* 94–100 % of ring pixels and ~100 % of a scene's pixels are new colours;
    the palette is no longer closed (0–15 %).
  * *Face:* it visibly redraws the hero's eye and face in the anime-6B row (I did not
    compare the other two eye by eye; the original eye is a few pixels, the network
    cannot know what they stand for).
  * *Edges:* dark outline, ring −3…−12 levels; silhouette runs as short as bicubic.
* **Verdict: optional external tool** for the maintainer's own use ("what would a
  remaster look like on my screen"), never the default, never in the engine, never in a
  release. §5 explains why it cannot be the default even if the licence were clear.

*Not evaluated (time-box, no download attempted):* waifu2x (code MIT per my memory
**[H]**, model licences unknown), SwinIR and the wider ESRGAN family (SwinIR code is
Apache-2.0 per my memory **[H]**), and any network trained for pixel art. A pixel-art
network might keep dithers better; that is the one open question (**Q99**).

### 3.6 (f) Diffusion / generative upscalers — note only

Seeded diffusion upscalers are non-deterministic across hardware and versions, drift in
style per image (a hero redrawn differently in every frame), and their weights carry
use restrictions I have not read. **Reject** unless the maintainer wants a one-off
concept-art experiment; not run.

## 4. Question 3 — the examples

### 4.1 What is in the folder (outside Git)

`/home/nwah/Development/RetroLab/artifacts/upscale/` (mode 644; `README.txt` lists
every file and the exact command):

| Part | What |
|---|---|
| `assets/` | 1× RGBA PNGs extracted **through the engine's own layer/palette code**: hero idle / walk 03 / SPIN 02 (+ 10- and 8-frame sequences), Henchlemming, Moneybag, pot, `Revive` EINS and ZWEI, Lorock, one `CSET` font row, HUD (frame, helmet icon, top bar, full), two 320×240 tile screens of level 1 (ground, foliage) with their 16×16 tile sheets, two cloud strips |
| `up/<method>-<k>x/` | every method at 2× and 4× (`prescale-lanczos_sharp` and the ML methods at what they support) |
| `rows/row_<asset>.png` | one row per asset, **same display size**, labelled: nearest (today), then each method |
| `rows/strip_seq_*.png` | the walk and SPIN sequences, one line per method |
| `sheets/sheet_<class>.png`, `sheet_overview.png` | a contact sheet per class and one overview |
| `seams/` | ML whole-window vs block-by-block previews |
| `measurements.md`, `.json` | every table quoted here (counts/ratios only, no pixels) |
| `run_examples.py`, `scripts/` | the runner and the three small probes of §5/§6 |

### 4.2 What I could **not** run — plainly

* **No GPU, no CUDA:** every ML row was made on the CPU with the torch CPU wheel; the
  runner picks `--device cuda` when present, so the maintainer's GPU gives the same
  pictures faster.
* **ML rows are partial:** all sprite/HUD/font assets and two 320×240 scenes
  (`scene_ground`, `backdrop_clouds_a`) have ML rows; the tile sheets, the foliage scene,
  the second cloud strip and the full-frame HUD were skipped by the runner's
  `--max-pixels` guard (time) and exist only in the seam test.
* **Not implemented / not run:** hq2x/3x/4x, xBR, xBRZ, super-xBR (§3.2), waifu2x,
  SwinIR, pixel-art networks, diffusion.
* **Not tested at all:** a *playing* game at k× (§6 is a design, not a prototype).
* **Maintainer's GPU run:** `run_examples.py` is self-contained (header: pinned
  versions, licence notes, the three model URLs and their sha256, the safety posture).
  On his machine: `python run_examples.py all --game-dir "<LOMAX folder>" --out <dir> --ml
  --device cuda --weights-dir <dir> --download` (`--check-env` prints installed versus
  pinned versions and exits). It refuses an `--out` inside the game folder or inside a
  Git working tree, and never executes anything it downloads.

## 5. Question 4 — the quality problems, tested

| # | Problem | Result | Grade |
|---|---|---|---|
| i | **Dither → noise / moiré after ML** | not moiré but **erasure**: contrast retained 0.08–0.14 (scenes), 0.10–0.43 (HUD/enemies/items). EPX 2×: 0.88–0.98 kept; 4×: 0.58–0.78 (two passes). Strict-mask share is small (§1), so the visible effect is texture loss in clouds, leaves and shadows | [M] D1b |
| ii | **Animation flicker** (independent frames vs a consistent method) | the *strong* test is shift-equivariance: EPX, MMPX, Eagle, Lanczos, bicubic and both de-dither variants upscale a sprite identically wherever it sits (`differs` = 0). The *weak* test is a walk cycle: **9 of 10 consecutive hero poses share no identical 5×5 neighbourhood even after alignment**, so the "still part" `S` is 5 px (0.5 % of the opaque area) in the one usable pair; on that set EPX/MMPX/bicubic introduce 0, Lanczos 0.29–0.55 (an artefact of the metric's 2-px radius: Lanczos reaches 3 px), ML **0.90–1.00** with a mean RGB change of 5.5–15.7 levels. **Do not read the ML flicker numbers as proof** (5 px); the frame-to-frame test over a whole sequence needs the GPU run | [M] D2, weak for ML |
| iii | **Alpha / index-0 fringes, halos** | alpha edges are hard in the source, so nothing grows (`grow` 0 for all). Halo: EPX/MMPX none (+0.1…+3.5), sharpened Lanczos bright (+6.6…+23.6), ML dark (−3…−12); fully new colours in the ring: 0 / 66–99 % / 94–100 % | [M] D3, D3b |
| iv | **Tile seams, per-tile vs whole map** | deterministic scalers: seam band differs 1–6 % (Eagle/EPX/MMPX) and **0** with a one-block context; resamplers 34–49 %. ML (4×, 64×48 window, block 16): the band differs from the whole-window result by a mean of **6.3–11.5** levels against **2.8–6.6** in the interior, and **43–62 %** of seam pixels move by more than 8 levels against 15–42 % inside → separately upscaled tiles *would* show a grid; a whole-map ML upscale is mandatory, and costs 17–22 s for a 64×48 window at `anime-6B` on this CPU | [M] D4, `ml-seams` |
| v | **Palette slots, flashes, fades, helmet colour** once the art is RGB | EPX is palette-**closed** and **commutes with a palette permutation**; MMPX closed but not permutation-safe; every resampler/ML output leaves the palette (closed 0–28 %) so a slot swap becomes an RGB re-derivation. The engine applies fades to the finished `Framebuffer` (`apply_fade(fb, state)`, `engine/entry.py:481`), so fades should survive any pack **[V]**; per-slot art (the helmet's colour set, slots 4–9, 14–15 entries) must be **baked per slot**, multiplying the ML work | [M] D5, [V] |
| vi | **Consistency between sprite and backdrop styles** | with EPX/MMPX applied to *every* class the style is uniform (same rule, same palette). With ML the sprite and the backdrop come out in different styles (a smooth-shaded outlined hero beside a painted foliage texture) — see `sheet_overview.png`; judged by eye only | **[H]** |

## 6. Question 5 — how it plugs into the engine

### 6.1 The shape (nothing here is built)

A **high-res asset pack**, generated locally from the user's install, loaded by a
modern-profile option:

```
<state dir>/upscaled/<method>-<k>x/
    manifest.json      method, k, tool version, per-file source fingerprint
    tiles-<world>.bin  the 16x16 tiles at k (indices if the method is closed, RGBA otherwise)
    sprites-<file>.bin every ANIM frame at k  (+ per-slot variants where needed)
    backdrops-<world>-<plane>.bin
    hud.bin  font.bin
```

The engine keeps simulating at 320×240; the only change is that drawing uses `k ×`
coordinates and the pack's art. `--authentic` never reads a pack and is refused with
`--hires-pack`, as it already refuses `--widescreen`/`--filter sharp`/`--scanlines`
(`cli.py:1326–1333`) **[V]**.

### 6.2 What changes in the code **[V]/[H]**

* `Framebuffer(320, 240)` → `Framebuffer(320·k, 240·k)` (view width from roadmap 51:
  426·k when `--widescreen`). `render_tiles` already takes a viewport.
* Every draw site multiplies its position by `k` and uses the pack's array for the
  sprite/tile — grep finds **36 mentions of `blit_*` / `.set(` / `fill_rect` in 10 files**
  (17 in `engine/render.py`, 10 in `renderer.py` — definitions included, so an upper
  bound on call sites; HUD/text-box helpers that draw otherwise are not counted)
  **[M]**. **Integer `k ×` positions are enough**: the simulation has no
  sub-pixel position, so no sub-pixel blit is needed.
* If the pack is **index-space** (EPX at 2×/4×), `blit_sprite(indices, w, h, palette,
  x0, y0)` and the stamp cache **work unchanged**: the scaled arrays are just bigger
  index arrays, palette slots, helmet colour and `apply_fade` all keep working. That is
  the decisive advantage of a palette-closed scaler **[V]**. An RGBA pack needs a new
  32-bit (or 565-quantised) blit and per-slot variants.
* `sdl_window.py` / presenter: `source_size = (320k, 240k)`; `plan_layout` already fits
  an integer scale; `--scanlines` is refused below an integer scale of 3 (roadmap 51
  §4), so at k = 2 on 1080p (integer fit 2×) and at k = 4 (source 1280×960 in a 1920×1080
  window: integer fit 1×, 1.125× to fill) it is refused **[derived]**; `--filter sharp` then
  smooths 1.125×, i.e. much less than it smooths 4.5× today.

### 6.3 Memory and generation time

Counts from the census (`scripts/census_memory.py`, first world: 14 sub-levels, MEDIEVAL +
VILLAGE): **1427 distinct tiles** (365,312 px), **1787 distinct sprite frames**
(2,256,270 px), **18 backdrop bitmaps** (10,477,056 px; VILLAGE plane 12 alone is
3,560,448 px) → **13,098,638 source px** **[M]**.

| Cache | 1× | 2× | 4× |
|---|---|---|---|
| RGBA8, whole first world | 50 MiB | **200 MiB** | **800 MiB** (backdrops 640 MiB) |
| Index-space (1 byte/px) | 12.5 MiB | **50 MiB** (`4·px`) | 200 MiB |
| Level 1 only (1,659,406 px: tiles 128,512 + backdrops 380,160 + sprites 1,150,734) | | 6.3 MiB indexed / 25 MiB RGBA | 25 MiB indexed / 101 MiB RGBA |

**[derived]** from the census. Hence: load per sub-level, not per world, and build the
backdrops from tiles (as the engine does) rather than as whole bitmaps at 4×.

| Generation (one-off, per user) | Time on this CPU |
|---|---|
| EPX 2×, stdlib, whole first world | ≈ 1.6 s **[derived]** |
| EPX / MMPX, numpy, the whole example set at 2× and 4× | 0.06 s / 0.33 s **[M]** |
| ML `general-x4v3` / `anime-6B` / `x4plus`, whole first world | ≈ 1.4 h / 5.8 h / 19 h **[derived]**, GPU unmeasured |

**Run-time cost [M]** (`scripts/bench_hires.py`, pure-Python framebuffer): today's frame
costs 3.0–3.4 ms to render; a 2× frame is predicted at ≈ **2.4 ms compose + 4.5 ms to
turn the 307,200 words into bytes** — under the 16.67 ms budget; a 4× frame at ≈ 9.9 ms
compose + **19.8 ms** upload prep, **over budget by itself**. So in pure Python **k = 2
is a 60 Hz option and k = 4 is not** unless the upload goes through a C/`ctypes` path.
That, not the algorithm, is the real limit on "sharper".

### 6.4 Cache invalidation, authenticity, launcher

* **Fingerprint** each source file by size + mtime-ns + the tool's version + method + k
  (no content hash needed, and no hash is ever printed); rebuild on mismatch; write
  atomically to a temp dir then rename.
* **Never write into the game folder** (read-only by repo rule 6); the pack lives in the
  state dir; the generator refuses a destination inside the install or a Git tree.
* **`--authentic` byte-for-byte unchanged** is guarded by the same golden test as
  roadmap 51's first widescreen card, extended: default and `--authentic` frames are
  compared with today's before any pack code lands.
* **Launcher:** one dropdown "Asset pack: none / EPX 2× / MMPX 2× (/ external ML pack…)"
  that builds on first use with a progress line, and a "rebuild" button.

### 6.5 Ordered builder list (known-answer tests; sizes S ≤ 1 session, M ≈ 2, L ≈ 4)

| # | Card | Size | Known-answer test |
|---|---|---|---|
| U-0 | **Roadmap 51's sharp-bilinear + C EPX** (already estimated: ~2 cards + 3 deferred) | — | its own tests |
| U-1 | `engine/upscale.py`: stdlib index-space `epx2`, 4× = two passes | S | hand-computed 3×3 fixtures; output uses only input indices; shift-equivariance; `epx2(w,h,x)` of a flat image is flat; **the first-world numbers above are not asserted** (no game data in tests) |
| U-2 | optional `dedither_idx` (index space) | S | never emits an index outside the palette; non-dither pixels untouched; a synthetic checkerboard becomes the nearer colour |
| U-3 | Pack format + fingerprint + atomic cache + `lomax-modern upscale-pack` | M | synthetic container → pack → read back equal; stale fingerprint rebuilds; refuses a destination in the game dir or a Git tree |
| U-4 | Render at k: `Framebuffer` k×, ×k positions at the 36 sites, tile/backdrop/HUD from the pack | L | **with a nearest "pack" at k the frame equals today's frame nearest-scaled by k, bit for bit**; k = 1 is byte-identical to today |
| U-5 | Window/presenter at `(320k, 240k)`; widescreen ×k; refusals (`--scanlines` < 3×) | M | `plan_layout` fits on 1080p/1440p/2160p for k = 2, 4 |
| U-6 | `--hires-pack`, refused with `--authentic`; launcher dropdown | S | argv parse test; refusal message |
| U-7 | MMPX second style (index pack baked per slot) | S | the paper's published test patterns for MMPX as fixtures (re-typed, not copied) |
| U-8 | Optional external ML tier: a documented *script* that reads the same pack layout (never in `src/`) | S | none in CI (needs torch); the script's `--check-env` only |

**About 8 cards for the EPX pack path (U-1…U-6 plus U-8; U-7 later) plus the ~5
cards of U-0**, one of them (U-4) the large one. **[H]** on the sizes.

## 7. Recommendation

**The smallest step that gives visibly sharper art with the least risk**, in order:

1. **Ship roadmap 51's presentation filters first** (U-0): sharp-bilinear at once, our
   C EPX next. A *frame-level* EPX rewrites the same ~30 % of 2×2 blocks as an
   asset-level one and needs **no engine change** — for edge smoothing alone it is the
   cheaper road, and the maintainer can judge the look in a week. **[H]**: that the two
   look alike was not measured side by side (the frame-level filter also smooths the
   boundary between a sprite and its background, an asset-level pack does not).
2. **Only if per-asset control or an ML tier is wanted**, build U-1…U-6: stdlib
   index-space EPX, k = 2, `--hires-pack`. It costs ~8 cards, 50 MiB, ~2 s once, and
   buys: no smearing of dither over scene edges, the engine's palette/fade/slot code
   untouched, and the *only* road to an ML tier (§3.5) without an engine rewrite.
3. **ML stays outside:** a script + the maintainer's own GPU, writing a pack in the same
   layout, never default (§3.5).

**Reject:** Lanczos/bicubic as an asset scaler; hq/xBR (for now); the RGB de-dither as a
default; diffusion; bundling any weights; a 4× pure-Python path.

**Be honest about expectations.** EPX/MMPX make the staircase *shorter*; they do not add
detail, and at display size the 2× EPX rows are very close to nearest — the improvement is
visible mainly on the hero, the Henchlemming, the font and the HUD frame, at 4×.
The "clearer" look people expect from "AI upscaling" is what Real-ESRGAN gives on scenery
**and it is a restyle**: it deletes the dither, repaints faces and adds ~100 % new colours.
Whether that is "better" is the maintainer's taste, so the decision is his (§8).

## 8. Three decisions for the maintainer

1. **What is "sharper" — smoother edges of the same art (EPX/MMPX, safe, ~8 + 5 cards)
   or a repainted look (ML, optional external, unlicensed weights)?** Default of this
   study: the first, ML as an opt-in tool run by himself.
2. **Frame-level (U-0 only) or asset-level (U-1…U-6)?** Default: U-0 first; start U-1…U-6
   only after he has looked at U-0 and still wants per-asset control.
3. **k = 2 only, or also k = 4?** Default: 2 — a pure-Python 4× misses the 60 Hz budget
   by itself (§6.3); 4× needs the C upload path.

**Open (Q99 in `docs/research/05-open-questions.md`):** pixel-art-specific networks,
waifu2x/SwinIR licences and the GPU timing of everything in §3.5; the walk-cycle
flicker over a whole sequence; whether asset-level and frame-level EPX look alike in
play.

## 9. Reproduce

All commands are read-only against the install (`$LOMAX_GAME_DIR`, here
`/game-files/LOMAX (1)/LOMAX`); outputs go to
`/home/nwah/Development/RetroLab/artifacts/upscale/` (outside Git); the FL88 scratch venv
(numpy, Pillow, torch CPU) is under `/home/nwah/Development/RetroLab/scratch/FL88/`
(outside Git; weights verified by sha256 before loading, never executed).

| Claim | Command |
|---|---|
| Extraction through the engine's code (§4) | `python run_examples.py extract --game-dir "<LOMAX folder>" --out <dir> --repo-src <repo>/src` |
| Every classic method at 2× and 4× | `python run_examples.py upscale --out <dir>` (+ `--methods eagle --scales 2`) |
| ML rows (CPU here, `--device cuda` on a GPU) | `python run_examples.py ml --out <dir> --device cpu --weights-dir <dir>` (+ `--assets scene_ground,backdrop_clouds_a`) |
| ML seam test (§5 iv) | `python run_examples.py ml-seams --out <dir> --device cpu --weights-dir <dir>` |
| Rows, sheets, strips | `python run_examples.py rows --out <dir>` |
| All `[M]` tables, `measurements.md` | `python run_examples.py measure --out <dir>` |
| Memory and counts (§6.3) | `PYTHONPATH=<repo>/src python3 scripts/census_memory.py --game-dir "<LOMAX folder>"` |
| 2×/4× frame cost (§6.3) | `PYTHONPATH=<repo>/src python3 scripts/bench_hires.py --game-dir "<LOMAX folder>"` |
| Stdlib EPX parity and speed (§3.1) | `python3 scripts/purepy_epx.py --timing-only --repo-src <repo>/src`; `<venv>/bin/python scripts/purepy_epx.py --parity --repo-src <repo>/src` → "assets compared: 20, not identical: none" |

Guards: `grep -rniE '[0-9a-f]{64}' docs/roadmap/52-asset-upscaling-study.md` is empty;
`git status --short` shows only this file, the Q99 row and `changelog.d/FL88.docs.md`.

**Limitations.** One machine, one install, one world's art examined by eye; the
timings come from a shared 1-CPU box; licences are read from public pages on the day,
not legal advice; the ML models are the three I could download and run; no game was
played at k×.
