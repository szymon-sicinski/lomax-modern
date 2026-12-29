# Architecture

## 1. Purpose

This repository has two deliverables with a strict separation:

| Layer | Contents | Runs where |
|---|---|---|
| **Research** | `docs/research/*` | read by humans |
| **Read-only tooling** | `src/lomax_modern/` | the user's machine, against the user's own copy |

There is deliberately no C/loader layer yet. The engine core (M3) is a
dependency-free Python reference simulation in this package; the renderer (M4)
ships the same way — a Python reference (`renderer.py`, the oracle) plus a
C99 core in `native/` that reproduces it bit-for-bit and is built in CI only.
The C/Win32 *presenter* (native window + packaging) is still a separate future
component, because this package stays dependency-free Python. A Python
`window` command (`lomax-modern window`) now ships the *live* half: it opens an
SDL2 window through `ctypes` (a system library, `dependencies = []` unchanged),
letterboxes the engine's 320×240 frame at the integer fit and blits with
SDL2-native nearest. Its options, effort and the blit spike that settles the
choice are scoped in
[`docs/roadmap/44-presenter-options.md`](roadmap/44-presenter-options.md).

## 2. The clean-room boundary

The most detailed public source on this game is an **unlicensed** project
(`Lomax+`, all rights reserved). Facts are not copyrightable; expression is.
This repository therefore enforces:

**Allowed**

- Memory addresses, struct offsets, constants, magic values, documented chunk
  layouts and observed behaviour, **with citation** (`[S#]` →
  `docs/research/sources.md`).
- Independent re-derivation of numbers from cited facts (marked `[derived]`).
- Interoperating with that project's *output files* (e.g. reading a `MUSIC`
  folder it created), without linking to or copying its code.

**Not allowed**

- Copying code, comments, doc prose, naming schemes or table contents from an
  unlicensed project.
- Linking against its `LOADER.DLL`, or shipping its `minhook` copy.
- Vendoring its documentation into this repository.

Practically: our scanner was written from a *description* of the chunk order
plus our own plausibility rules; it does not reproduce any upstream function.
Where a future component needs the same technique (import patching, MinHook),
it will be written from public API documentation, and the file will say so.

## 3. Module layout

```
src/lomax_modern/
  __init__.py     version
  cli.py          argparse entry point (doctor, wldscan, measure, export, wld, slice, present, gif)
  doctor.py       install inventory: presence, counts, sizes, SHA-256
  wld.py          .WLD chunk parser/writer (byte-exact round trip)
  wldscan.py      chunk/tag scanner with hypothesis ranking
  measure.py      read-only probes: chunk sequence, plane widths, audio, text
  art.py          TTAB/CELL/MAP decode + palette + PNG sheets (data layer)
  png.py          stdlib-only PNG reader/writer (frames for the GIF writer)
  gif.py          stdlib-only animated GIF89a writer (palette + LZW, no deps)
  scaler.py       integer scalers, pixel-art filter, integer fit + padding
  renderer.py     M4 renderer: 16-bit B5G6R5 blit, palette, transparency, fade
  config.py       presenter settings + the JSON config written on first run
  install.py      P5 install gate: file-by-file manifest, nested-root resolution
  presenter.py    engine frame -> plan -> scaler.present (fit, filter, surface)
  conformance.py  headless harness: depth 16 vs 24, transparency, integer scale
  engine/         engine core (M3): map/collision, 60 Hz tick, entities, frame
    level.py      Level + CollisionModel + load_level
    entities.py   Player, Input, Exit, physics constants
    moneybag.py   Moneybag swing, hit-started fall, coin bursts and coin entities (FL19)
    state.py      GameState, tick, save-state Snapshot, capture/restore
    render.py     16-bit B5G6R5 Frame, camera, collision-layer frame
    run.py        headless vertical-slice runner + report
native/           the C99 hot-path port of renderer.py (CI-only, not at install)
  renderer.c/.h   B5G6R5 palette/blit/fade, bit-for-bit vs renderer.py
  smoke.c         headless golden smoke test (same words test_renderer.py grades)
  Makefile        builds and runs the smoke binary
tests/
  fixtures/synth.py     synthetic chunk containers (no game data)
  unit/                 scanner, inventory, probe, scaler, renderer,
                        conformance, art, engine
  integration/          opt-in, needs LOMAX_GAME_DIR
```

### The scaler is the specification, the presenter is the port

`scaler.py` is the pure part of the M4 presentation layer: buffers in, buffers
out, no window, no I/O, no compiler, no third-party code. The presenter itself
is C (`native/`, §5), so this module is written to be **reproduced bit-for-bit**
— integer-only arithmetic, no floating point, and one documented rule set — and
it is what the unit tests grade.

Three decisions are load-bearing:

- **Integer factors only.** A non-integer factor makes some source pixels wider
  than others and the widths move as the camera scrolls; that is the shimmer
  analysed in `docs/research/02-resolution.md` §2.3. `fit_scale` returns the
  largest integer scale that fits and refuses when none does, rather than
  silently stretching one axis. (This is `scaler` and the windowed picture.
  `play` in fullscreen fills the screen at any scale with sharp-bilinear,
  `sdl_window.plan_sharp_layout`, unless `--integer-scale` is given.)
- **The pad strategy is explicit.** Both axes share one factor (aspect is
  preserved by construction, never by two different stretches), the content is
  centred, and the odd pad pixel goes to the right and bottom — `Fit` reports
  `offset_x`/`offset_y` and all four pads so a caller never guesses.
- **Index space is not colour space.** In `RGB565` a filter corner blends in
  5/6/5 units. In `INDEXED8` a palette index cannot be averaged, so a corner is
  an index **copy**, and the transparent key (index 0 in this game) is never
  painted into a sprite: that would bite a hole out of the edge instead of
  smoothing it.

The filter is named for what it implements, not for what it resembles:
`epx-aa` is the published Scale2x/EPX corner rule plus fractional coverage.
xBRZ's reference implementation is GPL and this package is MIT, and MMPX was
not re-derived from a source we can cite, so neither was copied. Swapping in a
bit-exact xBRZ or MMPX later is a drop-in behind `Filter`, with
`tests/unit/test_scaler.py` as the contract.

### The presenter resolves settings; it does not invent art

`present` is the M4 seam: `install.py` proves the directory is an unpacked
retail copy, `config.py` holds the persisted look, `presenter.py` turns the
engine frame into the padded surface, and `cli.py` prints the exact geometry it
used. Three rules keep it honest:

- **Modern is the default; authentic is a profile, not a boolean.** The toggle
  swaps the whole package (surface and filter together), and an explicit
  `--filter`/`--surface`/`--scale` afterwards is a reported mix. Command-line
  flags are per-run; only `--save` rewrites the config, so a one-off experiment
  cannot silently become the permanent default.
- **A pinned scale must fit.** `plan_presentation` raises with the largest
  integer fit instead of letting `fit_scale` shrink the request silently; the
  numbers in the report are the numbers that produced the image.
- **The window is live, the C presenter is not.** `lomax-modern window` opens a
  real SDL2 window (via `ctypes`, a system library — `dependencies = []`
  unchanged) and blits the engine frame at the integer fit with SDL2-native
  nearest scaling, with a one-line HUD. `present` stays headless: it computes
  the surface and can write it to PNG (`--frame`, or one PNG
  per 60 Hz tick with `--frames N --out DIR`); the
  native Win32/C presenter (packaging) remains future work (§5; options and
  effort are scoped in
  [`docs/roadmap/44-presenter-options.md`](roadmap/44-presenter-options.md)). The rendered frame is the
  engine's *tile-art* frame — each visible `MAP` cell resolves through `TTAB`
  to its `CELL` blocks and blits with the `HEAD` palette and index-0
  transparency, now that the `MAP` cell -> `TTAB` record link is measured
  (Q20). That frame also carries the player as its decoded `ANIM` standing
  sprite and the `GNMY` placements as name-styled markers (§4). The geometric
  collision grid remains as a debug path.

The P5 gate is deliberately split into required and expected entries:
`LOMAX.EXE` plus `WORLDS/` with at least one `*.WLD` is "the game"; missing
`SFX/`, `AMBIENT/`, `JINGLES/` or `DEMOS/` is printed as incomplete but still
runs. Name case is ignored and exactly one level of nesting is resolved, so a
retail folder copied inside the directory the user points at is not reported as
a missing file.
### Conformance is graded offscreen, at two depths

`conformance.py` is the M4 exit criterion as a command:
`python -m lomax_modern.conformance` renders synthetic scenes (our own cells,
our own palettes, deliberate index-0 holes) through `renderer.py` at depth 16
(`B5G6R5`) and at depth 24 (`RGB888`, an independent reference that shares no
blit code — it places cells itself, so a geometry or transparency divergence is
a pixel mismatch rather than a silent pass) and asserts the output pixels.

The colour tolerance is **measured, not chosen**: it enumerates all 32,768
15-bit words and reports the worst per-channel difference the two arithmetics
can produce — `(0, 2, 0)`, i.e. red and blue agree exactly and green's
5 -> 6 -> 5 round trip costs at most 2/255. Transparency is asserted twice
(every index-0 source pixel still shows the background, and the key *colour*
appears nowhere) and integer scaling is asserted on pixels (uniform `k x k`
blocks, and a one-source-pixel scroll moves the output by exactly `k`), which is
where "no shimmer" stops being an adjective. No display, window, GPU or game
data is involved, so it runs under a bare `python` in CI. Every `check_*` takes
the render call as a parameter, so `tests/unit/test_conformance.py` can hand it
a broken renderer and require a failure — a checker that cannot fail is a
tautology. (It earned that keep immediately: the depth-16 -> 24 green expansion
was widening 6-bit green with `g >> 2` instead of `g >> 4`, which changes 55 of the 64 green values — over-brightens 46 by up to 12/255, under-brightens 9 by up to 3/255.)

### Why the scanner ranks hypotheses instead of assuming one

`docs/file-formats.md` §2.2 lists four unknowns in an 8-byte header (tag order,
endianness, size semantics, tag padding). Guessing wrong produces plausible
offsets that are silently off by four bytes — the worst failure mode for format
work. The scanner enumerates the plausible combinations, scores each by how
cleanly the chain reaches EOF with known tags, and refuses to decode payloads
until a real file resolves the ambiguity.

### `doctor` never reads content

It reports which expected files exist, how many files and bytes each folder
holds, and the SHA-256 of the executable — never file contents. This keeps game
bytes out of logs, bug reports and CI output. A unit test asserts that a string
written into `GAME.TXT` never appears in the report.

## 4. Data flow

```
user's install ──> doctor ──> inventory report (sizes, hashes, completeness)
                 └> wldscan ─> chunk table (tags, offsets) ──> research docs
                 └> wld/art ─> decoded TTAB/CELL/MAP ──> engine ──> 16-bit frame
                 └> present ─> P5 manifest + config ──> engine ──> scaler ──> PNG
```

All paths are read-only; none writes to the game folder. Fixtures used in
tests are generated by `tests/fixtures/synth.py` at test time.

### The engine core is a reference simulation, not the presenter

`engine/` (M3) loads a world through `wld` + `art` and advances a fixed 60 Hz
tick (input, gravity, axis-separated collision, collect, exit) to a 16-bit
`B5G6R5` frame. It is deliberately the *logic* half only:

- **Collision is a labelled hypothesis.** The `MAP` collision byte's per-value
  semantics are unresolved (Q31), so `CollisionModel` uses only the measured
  0-vs-non-zero rule, flags it `[H]` in its report, and preserves every byte
  verbatim — a future decode plugs in without losing data.
- **Two render paths.** `engine.render_tiles` composes the tile art — each
  visible `MAP` cell resolves through `TTAB` to its four `CELL` blocks and
  blits them with the `HEAD` palette and index-0 transparency at native
  320x240 — while `engine.render` keeps the geometric collision grid and
  entity markers as a debug path. The tile blit, palette transparency and the
  fade rule ship in `renderer.py` (oracle) + `native/` (C99); scaling and
  filters stay in `scaler.py`. The tile cell order is the 2x2 **column-major**
  assembly (`[V]`, G1 — verified against a retail render) and the flip-axis
  pairing is read from the original's copy loops (`[V]`, Q33 answered,
  `file-formats.md` §2.8: `0x2000` horizontal, `0x4000` vertical, `0x6000` both)
  — both are measured, neither is invented.
- **GNMY markers by NMY name.** `engine.render_tiles` also overlays the
  playfield's `GNMY` placements as markers at their pixel `(x, y)`
  (`engine.overlay_gnmy`), styled by the placement's `NMY` name: `Start`
  (spawn), `Exit` (level exit) and `Moneybag` (collectable) get distinct
  colours and sizes `[V]` (Q32), and every other name is one grey "other type"
  bucket — the remaining handlers are unmapped, so no per-name glyph is
  invented. `slice`'s console digest counts the four buckets by name.
- **Entity placement from `GNMY`.** `Level.spawn` / `Level.collectables` /
  `Level.exits` resolve the playfield plane's `GNMY` placements by their `NMY`
  name — `Start` (spawn), `Exit` (level exit), `Moneybag` (collectable) `[V]`
  (Q32) — and `new_game_state` turns them into the live spawn, exit and
  collectables. A plane without a `Start` placement falls back to the first
  passable cell; the remaining names are unmapped and yield no entity.
- **Player as a decoded ANIM sprite.** `render_tiles` draws the player as a
  whole-body `ANIM` frame, not a marker: `decode_anim_pixels` expands the frame's
  packed 4-bit (low nibble first, `[V]` from the sprite decompressor at VA
  `0x415E30`) or raw 8-bit pixels to palette indices, and the level's **clip
  table** (`engine.level.load_clip_table`) resolves a clip **tag** to its poses
  from `MAIN.WLD`'s `Hero` record (`STA1` and `RUN` today; the keyframe's first
  byte is a **1-based** `ANIM` sprite slot, `type_index = byte - 1`, and each
  pose is that step's whole-body layer — `load_player_sprite` is the `STA1`
  case). Which clip is drawn is data, not a sprite id: the pure
  `engine.state.select_clip(player)` returns `(tag, pose index)` — `vx != 0` →
  `RUN`, else `STA1` — and `Level.clip_pose` resolves it. The indexed sprite is
  blitted through the level's `HEAD` palette; a synthetic world without
  `MAIN.WLD` falls back to the marker. The keyframe's remaining fields are
  mapped in `file-formats.md` §2.6.1 (Q34).

### Planes: one level, several playfields

Most levels have one playfield. Three `VILLAGE` levels have more, joined by `Bridge`
portals (`file-formats.md` §2.53.f, §2.57.d): 2.0 (planes 0, 1), 2.1 (2 to 10) and 4.0
(11, 12). A *hero plane* is a plane the hero can be in; the other active planes (13 and 14
in those levels, 11 to 16 in `MEDIEVAL`) hold only `ScrollMap`, `Parallax` and `Birds` and
stay backdrops.

| What | Where | Rule |
|---|---|---|
| Which planes are hero planes | `level.bridge_planes` | from the playfield, plane P + 1 is added while plane P holds a `Bridge` and P + 1 is active; `load_level(hero_planes=...)` overrides it |
| Collision, placements, art, palette, own `ScrollMap` of a plane | `Level`, one view per hero plane, reached with `Level.on_plane(n)` | a view equals what `load_level(playfield=n, backdrop_planes=<active planes above n>)` returns; sprite banks and hero art are shared, not copied |
| Which plane the hero is in | `Player.plane` (the original's `0x59F25E`) | written by `GameState.enter_plane(n)`, its only writer in play |
| Entities, critters and effect particles of the other planes | `GameState.dormant[n]` (`PlaneState`) | swapped with the live fields by `enter_plane` |
| Camera | `GameState.camera` for the hero's plane, `GameState.plane_camera(n)` for any | another plane's scroll follows the hero's camera through its own `ScrollMap` (§2.11.b) |
| Census | `Level.census()` | one placement report per hero plane |

**Invariant.** `state.level`, `state.entities` and `state.camera` always belong to the hero's
plane. Every probe, contact test, spawn window, draw and sound reads those three, so they are
keyed by plane without a plane argument, and a one-plane level runs the same code with
`Level.planes` and `GameState.dormant` empty.

**Entering a plane** keeps the hero's x, y and velocity. The camera's x follows the usual
rule; its y starts at the entered plane's own scroll and the vertical speed carries on (the
camera pass reloads y from the plane record at `0x4121CF`; the speed is the global
`0x59E78C`). References into the plane left behind (platform, rope, pushed tree, box, hook)
are dropped.

**A lost life** returns the hero to the *respawn plane*: the plane of the last touched
`Revive`, else the playfield. The rebuild re-creates the entities of every hero plane.

**Save states** keep `playfield` as the level's identity. A level with several hero planes
adds `plane`, `respawn_plane` and `planes` (one sub-snapshot per dormant plane); a one-plane
save is unchanged.

**The other planes live on** (`engine/planelife.py`, `file-formats.md` §2.69.f). In a zoom
section every tick also runs the ordinary object steps for each plane whose draw depth is in the
original's range: at rest the next plane and the one before. The plane's objects are put in place
with `_in_plane`, the hero is replaced by an `AwayHero` that nothing can touch, and
`GameState.sight` picks the spawn and release windows (`planelife.in_window`). A new object kind
that a zoom section can hold must be added to `planelife._step_objects`; a new test of the hero
that does not go through `hero_box` or `claim` must check `player.away`.

**Drawing several playfields** (2.0, 2.1, 4.0; `file-formats.md` §2.69): `GameState.zoom_offset`
is the viewer's place among the planes, `engine/zoomplane.py` turns it into a scale, a screen
offset and a draw bucket per plane, and `engine/zoomrender.py` draws two planes, the hero and the
3-D footbridges (`engine/quad.py`) in bucket order. Every other level keeps the one-plane path.
Its tiles come from `engine/zoombake.py`: chunks of a plane as bitmaps, copied at the two rest
scales and sampled during a slide, and built a few per frame before they are needed.
`zoomplane.draw_zoom_tiles` is the plain path and the oracle of the tests.
Colours come from `Level.palette_head`, one `HEAD` for all planes of a level (§2.69.h); a draw
function must not take the `HEAD` of `level.playfield`, which changes with the hero's plane.

**The garbage collector is off while a level is played** (`run._collect_now`): it runs at the load
and at each level change. Play makes almost no cyclic garbage, and a full collection walks the
whole loaded level, which was a pause of up to 90 ms.

The `Bridge` (`engine/bridge.py`, LV-13b, `file-formats.md` §2.57.l) is the one object that calls
`enter_plane` in play, apart from respawning and loading a save state. It keeps the running
crossing on `GameState.crossing`, not on the object, because the object lives in the plane the
hero has just left.

## 5. Future components and where they sit

| Component | Language | Boundary |
|---|---|---|
| `WLD` reader/writer (LMX-5) | Python | shipped in `lomax_modern.wld`, byte-exact round trip verified |
| Exporter (LMX-6) | Python | shipped in `lomax_modern.art` + `lomax-modern export` |
| **Engine core (M3)** | Python | shipped in `lomax_modern.engine`; reference simulation, not the presenter |
| **Renderer (M4)** | Python reference + C core | `renderer.py` is the oracle; `native/` (C99) reproduces it bit-for-bit and is built in CI only; `scaler.py` grades the presentation half; `conformance.py` grades colour at depth 16 vs 24, transparency and integer scale offscreen |
| **Presenter CLI (M4)** | Python | shipped as `lomax-modern present` (`config.py`, `install.py`, `presenter.py`): P5 manifest, persisted modern/authentic profile, integer fit and runtime filter; writes a PNG. `lomax-modern window` (`sdl_window.py`, `cli.py`) opens a live SDL2 window via `ctypes` and letterboxes the frame with SDL2-native nearest scaling and a one-line HUD — options, effort and the blit spike are in [`docs/roadmap/44-presenter-options.md`](roadmap/44-presenter-options.md) |
| Upscaler (LMX-8) | Python + NumPy | index-space only; output is never committed |
| 2x render spike (LMX-10) | C (Win32) | separate spike branch, may be abandoned |

The Python package must never grow a dependency that requires a compiler, a GPU
or network access. Tools that do belong in `native/`.

## 6. Failure policy

- Unknown layout → report, do not parse.
- Ambiguous hypothesis → say so in output and in tests.
- Missing game files → skip integration tests, never fail the build.
- Anything that would write into the game folder → requires an explicit backup
  path and a refuse-if-no-round-trip rule.
