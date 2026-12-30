# 09. Reading: the zoom planes of 8.0, 10.0, 14.0, 16.0 and 19.0

Card 1.0-M1-4 (`t_e0e5a4a2`) of [`../roadmap/62-release-1.0-all-levels-plan.md`](../roadmap/62-release-1.0-all-levels-plan.md)
(risk R4). Card 1.0-M1-5 folds this page into [`../file-formats.md`](../file-formats.md);
`§2.x` below means that file.

Grades: **[V]** read from the instructions of `LOMAX.EXE`; **[M]** measured, on the world files or
by running the original code in an emulator (§8); **[derived]** arithmetic on those; **[H]** not
proven. No recording of these five levels was compared.

## 1. Verdicts

**The rule that places, scales and orders the planes is the `VILLAGE` rule, unchanged, in all five
levels** [V + M]. It is one piece of code with no test of the world, and
`engine/zoomplane.py` gives its numbers exactly: 33,942 plane records of the original compared over
the eight zoom sub-levels, **0 differences** (§3). What differs is the content of the planes, and
the engine does not handle that content yet.

| Level | Plane rule | What differs from `VILLAGE` |
|---|---|---|
| **8.0** | **same** | the scroll record is spelled `Scrollmap` (§5.1); blended `Parallax` layers in the hero planes (§5.2); a `Water` seen from every plane (§5.3) |
| **10.0** | **same** | as 8.0, and the `Water` has a second row for the next plane; **no scenery plane**: behind the last room there is only the sky |
| **14.0** | **same** | `Scrollmap`; pads and `Hangover`s that leave the hero at 75 % |
| **16.0** | **same** | as 14.0 |
| **19.0** | **same** | the farthest zoom plane has no tiles, only 19 `Parallax` layers, and a **keyed** `ScrollMap` with y offset +256 (§5.4) |

`Zoom Colors` does nothing in any of them (§6).

## 2. The rule, with addresses

Let the active planes of the sub-level be numbered 0, 1, 2 … in file order, `last` the highest
number, and `W` the word `0x52C5C4`.

1. **Which planes zoom.** The section's byte `+0x0B` must not be 0. Then every active plane but
   `last` gets the flag `+0x3C` = 1 (`0x414E9C`–`0x414EDB`) [V; M in all eight]. Only "not 0" is
   tested. The value is 12, 3, 4, 10, 3, 3, 10 for sections 2, 4, 8, 10, 14, 16, 19 and 1 for the
   map (22), 0 elsewhere [M]. It is not the number of zoom planes: 19.0 has 11.
2. **Distance and depth word.** The `n`-th zoom plane gets `+0x40` = 1000 + 335 n and `+0x36` =
   180 n (`0x40ED25`–`0x40ED41`) [V, M].
3. **Scroll.** `plane.x = cam.x * p1 / 100 + p4`, `plane.y = cam.y * p3 / 100 + p5` from the
   plane's `ScrollMap` (`0x42B80A`–`0x42B849`); the hero's plane is the camera itself [V]. All zoom
   planes of the eight sub-levels have `(p1, p3)` = (100, 100), and `(p4, p5)` = (0, 0) except
   plane 14 of 19.0 [M]. **So there is no scroll factor per plane.** `+0x36` and `+0x40` do not
   enter the scroll: the parallax comes from the scale alone. The `x, y` of the `ScrollMap`
   placement are not read [V].
4. **Scale** per mille = `1,000,000 / (+0x40 + W)`; 2500 at 400 or less; 748–752 → 750, 998–1002 →
   1000. **Screen offset** x = `(320 s / 1000 - 320) / 2 + plane.x * s / 1000`, y =
   `(240 s / 1000 - 240) / 3 + plane.y * s / 1000`. The same code stands twice: `0x4122B9`–`0x41238F`
   for the hero's plane, `0x42B84C`–`0x42B8FD` for the others [V, M].
5. **Bucket** (draw order, low = behind) = `trunc((trunc(-180 W / 335) - +0x36) * 100 / 360) + 144`
   (`0x4168E0`) [V, M]. Tiles are drawn for 77 … 176, objects strictly between. **At most two** zoom
   planes are drawn: a third one in range gets bucket 74 (`0x40F476`–`0x40F47B`) [V, M]. The plane
   `last` always has bucket 64 (`0x40F494`) [V, M].
6. **Camera y** is held in 32 … `min(height - 240)` over the zoom planes **without the farthest**
   (`0x412286`–`0x4122B7`, `0x40EC8A`–`0x40ECE9`). One value serves all zoom planes [V, M]. Camera
   x is held in 0 … width − 320 of the hero's own plane [V, M].
7. **`W` at rest** = 1000 − `+0x40` of the hero's plane = −335 n: at the level start and at a touched
   `Revive` (`0x427869`, `0x42A9AD`, `0x42ABE1`); a respawn restores the saved value (`0x42AB15`) [V].

### 2.1 What the hero sees at rest

The same table for all eight sub-levels [V rule, M]. `d` = the plane's number minus the hero's.

| d | Scale | Bucket | Drawn | Objects |
|---:|---:|---:|---|---|
| −2 | 2500 | 244 | no | released |
| −1 | 1503 | 194 | no | alive |
| **0** | **1000** | **144** | yes (he stands here) | alive |
| +1 | 750 | 94 | yes | alive, wide windows |
| +2 | 598 | 44 | no | released |

A portal with "no slide" leaves `W` where it was. The hero is then in the row `d = +1`: he is
played at 75 % with his old plane in front of him, and the plane after his own is **not** drawn.

**The crossings** [M, §3.2]: `Bridge`, `Bret` and `Hangover` move the hero one plane in 125 updates,
`Superpad` in 50. With a slide `W` changes by −335 inwards and +335 outwards; without one it stays.
In no tick were more than two zoom planes drawn. **This answers LE-3**: ten stacked rooms look like
two, his own and the next one.

## 3. Measurements

### 3.1 Plane records, forced sweep

Original code. Each hero plane was made the hero's plane and the hero put at places along it, with
14 values of `W` around the plane's rest value (rest, small steps, mid-slide, one step too far).
Compared after every tick, for every plane: `+0x4`, `+0x8`, `+0xC`, `+0xE`, `+0x36`, `+0x38`,
`+0x3C`, `+0x40`, `+0x42` with `plane_distance`, `zoom_word`, `plane_depth`, `plane_offsets` and
`visible_planes` of `engine/zoomplane.py`.

| Sub-level | Plane records | Differences | Whole tiles at 1000 / 750: same / different |
|---|---:|---:|---|
| 2.0 | 1,656 | 0 | 3,836 / 0 |
| 2.1 | 7,788 | 0 | 13,785 / 0 |
| 4.0 | 1,656 | 0 | 3,328 / 0 |
| 8.0 | 2,280 | 0 | 3,867 / 0 |
| 10.0 | 8,250 | 0 | 10,894 / 0 |
| 14.0 | 1,656 | 0 | 2,317 / 0 |
| 16.0 | 1,656 | 0 | 1,974 / 0 |
| 19.0 | 9,000 | 0 | 8,494 / 0 |
| rows added up | 33,942 | **0** | 48,495 / 0 |

Control: with `PLANE_STEP` changed from 335 to 334 every sub-level reports more than 1,300
differences, so the comparison can fail.

"Tiles" are the tile sprites of the original's draw queue that lie whole inside the view, against
the placement of `draw_zoom_tiles`. **At other scales, that is during a slide, some tiles differ**,
almost all by 1 px. The original starts the rounding of a tile column from the column number
**after** the wrap at the plane's width (`0x40CF55`–`0x40D01F`), the engine from the number before
it. In a second sweep the engine's placement missed on 9,403 set entries and the wrapped one on
143. It shows mostly in the narrow scenery planes. `VILLAGE` has it too, so it is not new (ZP-1).

### 3.2 Plane records, real portals

Only the hero's place was forced; the portal did the rest. Same comparison on every tick: 0
differences in all runs.

| Sub-level | Portals run (file plane, x, y, flags) | `W` in → out | Hero's scale after |
|---|---|---|---|
| 2.0 | `Bridge` 0 (665, 288) `0x0`, both ways | 0 → −335 → 0 | 1000, 1000 |
| 2.0 | `Bridge` 0 (1633, 256) `0x1`, both ways | 0 → 0 → 0 | **750**, 1000 |
| 2.1, 4.0 | `Bridge` 2 (774, 272) and 11 (117, 2608), both ways | 0 → −335 → 0 | 1000, 1000 |
| 8.0 | `Bret` 4 (1928, 352), both ways; `Superpad` 5 (3755, 336) | 0 → −335 → 0; −335 → −670 | 1000 |
| 10.0 | `Superpad` 9 (1031, 352); `Bret` 10 (136, 352), both ways | 0 → −335; −335 → −670 → −335 | 1000 |
| 14.0 | `Superpad` 2 (376, 480) `0x0`; (2771, 480) `0x2` | 0 → −335; 0 → 0 | 1000; **750** |
| 14.0 | `Hangover` 2 (480, 368) `0x0`; (3657, 464) `0x1`, both ways | 0 → −335 → 0; 0 → 0 → 0 | 1000; **750**, then 1000 |
| 16.0 | `Superpad` 7 (430, 704) `0x0`; `Hangover` 7 (3919, 304) `0x0`, both ways | 0 → −335; 0 → −335 → 0 | 1000 |
| 19.0 | `Superpad` 2 (1240, 320); 10 (1200, 432) | 0 → −335; −2680 → −3015 | 1000 |

**`Hangover` is thereby run for the first time** (the `Superpad` page had only read it): Up goes in,
Down comes back, flag bit 0 = no slide, as the `Bridge` (`0x41D9D0`–`0x41DD81`) [V, M].

### 3.3 The three `VILLAGE` levels as the regression guard

The rule of §2 gives the engine's present behaviour. These existing tests pin it:

- `tests/unit/test_zoom_planes.py`: `test_scale_and_depth_of_three_planes`, `test_plane_offsets`,
  `test_two_planes_are_drawn_and_a_passed_one_is_not`, `test_one_camera_range_for_all_playfields`,
  `test_the_view_slides_to_the_arrival_plane_only_without_the_flag`;
- `tests/unit/test_plane_life.py` (life on the other planes);
- on the user's files: `test_plane_life_real.py`, `test_bridge_backdrop_real.py`,
  `test_place_changes_real.py`, and `test_tall_levels_real.py::test_entry_camera_and_clamp_ends`
  (camera floor 32 in 4.0).

Run for this card: 159 unit tests of the zoom, plane and `Zoom Colors` files and 37 real-install tests
(`plane_life`, `bridge_backdrop`, `tall_levels`), all passed.

## 4. The planes of each level

All words [M] (read from the running original; the sizes from the world files). `n` is the plane's
number, which is what `0x59F25E` holds. "W" is the value that shows the plane 1 : 1. The planes the
hero can be in are those of [`09-reading-level-end-8-10-19.md`](09-reading-level-end-8-10-19.md) and
[`09-reading-superpad.md`](09-reading-superpad.md). He starts in `n = 0`, always.

### 4.1 8.0 (`HAUNTED`), camera y 32 … 240

| n | File plane | Role | Size | `+0x40` | `+0x36` | W | Max camera x |
|---:|---:|---|---|---:|---:|---:|---:|
| 0 | 4 | hero, start | 5600 × 480 | 1000 | 0 | 0 | 5280 |
| 1 | 5 | hero | 5600 × 480 | 1335 | 180 | −335 | 5280 |
| 2 | 6 | hero, lift | 5600 × 480 | 1670 | 360 | −670 | 5280 |
| 3 | 19 | scenery: tiles and 2 `Parallax` | 1120 × 480 | 2005 | 540 | −1005 | – |
| 4 | 27 | sky, no zoom, bucket 64 | 320 × 240 | – | – | – | – |

The scenery plane is seen only while the hero is in plane 6, or on his way there.

### 4.2 10.0 (`HAUNTED`), camera y 32 … 240

Every room is 1280 × 480, max camera x 960.

| n | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| File plane | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 27 |
| `+0x40` | 1000 | 1335 | 1670 | 2005 | 2340 | 2675 | 3010 | 3345 | 3680 | 4015 | sky, |
| `+0x36` | 0 | 180 | 360 | 540 | 720 | 900 | 1080 | 1260 | 1440 | 1620 | no zoom, |
| W | 0 | −335 | −670 | −1005 | −1340 | −1675 | −2010 | −2345 | −2680 | −3015 | bucket 64 |

Of plan 62's "10 backdrop planes" nine are rooms and one is the sky. The farthest zoom plane is
itself a hero plane, with the lift. In it one zoom plane is drawn, not two [M].

### 4.3 14.0 and 16.0 (`WEST`)

| Level, camera y | n | File plane | Role | Size | `+0x40` | `+0x36` | W | Max camera x |
|---|---:|---:|---|---|---:|---:|---:|---:|
| 14.0, 32 … 304 | 0 | 2 | hero, start, lift | 6400 × 544 | 1000 | 0 | 0 | 6080 |
| | 1 | 3 | hero | 6400 × 608 | 1335 | 180 | −335 | 6080 |
| | 2 | 4 | scenery, tiles only | 640 × 608 | 1670 | 360 | −670 | – |
| | 3 | 13 | sky, bucket 64 | 320 × 256 | – | – | – | – |
| 16.0, 32 … 720 | 0 | 7 | hero, start, lift | 6720 × 960 | 1000 | 0 | 0 | 6400 |
| | 1 | 8 | hero | 6720 × 1024 | 1335 | 180 | −335 | 6400 |
| | 2 | 9 | scenery, tiles only | 640 × 1024 | 1670 | 360 | −670 | – |
| | 3 | 13 | sky, bucket 64 | 320 × 256 | – | – | – | – |

The scenery plane is seen from plane 3 (8) only when the hero came by a portal **with** a slide.
After one without, he is at 75 % and only the sky is behind him [derived from §2.1]. In both levels the
lowest 64 px of the farther hero plane are below the camera's range [derived].

### 4.4 19.0 (`ED`), camera y 32 … 272

| n | File plane | Role | Size | `+0x40` | `+0x36` | W | Max camera x |
|---:|---:|---|---|---:|---:|---:|---:|
| 0 | 2 | hero, start | 1424 × 560 | 1000 | 0 | 0 | 1104 |
| 1 | 3 | hero | 1424 × 512 | 1335 | 180 | −335 | 1104 |
| 2 | 4 | hero | 1424 × 512 | 1670 | 360 | −670 | 1104 |
| 3 | 5 | hero | 1424 × 512 | 2005 | 540 | −1005 | 1104 |
| 4 | 6 | hero | 1424 × 512 | 2340 | 720 | −1340 | 1104 |
| 5 | 7 | hero | 1424 × 512 | 2675 | 900 | −1675 | 1104 |
| 6 | 8 | hero | 1424 × 512 | 3010 | 1080 | −2010 | 1104 |
| 7 | 9 | hero | 800 × 512 | 3345 | 1260 | −2345 | 480 |
| 8 | 10 | hero | 1600 × 512 | 3680 | 1440 | −2680 | 1280 |
| 9 | 11 | hero, lift | 1600 × 512 | 4015 | 1620 | −3015 | 1280 |
| 10 | 14 | scenery: no tiles, 19 `Parallax` | 320 × 256 | 4350 | 1800 | −3350 | – |
| 11 | 15 | sky, bucket 64, **no `ScrollMap`** | 320 × 256 | – | – | – | – |

Plane 15 stays at scroll (0, 0) [M]. Its three `Parallax` have ratio 0, so its place has no effect on
them [derived]. Its eight `Flash` were not looked at.

### 4.5 The three `VILLAGE` levels, for comparison

`+0x40`, `+0x36` and W follow the same steps: 2.0 → file planes 0, 1, 13 (camera y 32 … 144); 2.1 →
2 … 10, 13 (32 … 112); 4.0 → 11, 12, 13 (32 … 2688); plane 14 is the sky in all three [M].

## 5. What differs

### 5.1 The scroll record's name: `Scrollmap`

In `HAUNTED` and `WEST` the record is spelled `Scrollmap`, with a small m. The original looks at the
first four letters (§2.10.a), so its handler runs, and the planes follow the camera [M, §3]. The engine
compares the whole name (`BACKDROP_SCROLL_NAMES` in `engine/level.py`, and
`select_scroll_variants` and `scroll_map_params` in `engine/backdrop_geom.py`). It finds no
`ScrollMap` in 8.0, 10.0, 14.0 and 16.0 and would keep their planes at (0, 0) [M].

**This is not only about zoom levels:** all 12 `HAUNTED` and all 8 `WEST` sub-levels have the small
m (75 and 44 placements in active planes); `MEDIEVAL`, `VILLAGE`, `ED`, `BONUS` and `TITLE` have the
capital one [M].

### 5.2 `Parallax` in a zoom plane is not scaled

- **The rule** [V, M]. The `Parallax` draw works out a **screen** place from the plane's scroll
  before any scale (`0x42D721`–`0x42D7A5`) and sets the entity flag `0x40`. The sprite blit then
  takes place and size as they are (`0x40C508`–`0x40C52F`). In 285 draw calls in 8.0, 10.0, 14.0 and
  19.0 (the sky planes included), at rest and with W = −160, every one was at the unscaled place and at size 1000, in planes
  at 750, 851, 1000 and 1190.
- The **bucket** does follow the zoom: the plane's own plus the depth table (3, 4, 8, 10, 12, 14, 6, 2)
  of §2.11.a [V, M].
- In a plane with a bucket below 128 the window for the copies is wider: x −50 … 370, y −50 … 290
  instead of −10 … 330, −10 … 250 (`0x42D7A9`–`0x42D7F2`) [V].
- **Where** [M]: each hero plane of 8.0 and 10.0 has 2 to 4 of them, plane 19 of 8.0 has 2. All have
  depth index 4 in the hero planes (3 in plane 19), so bucket + 12: **in front of the hero** (+ 6). They
  drift in x and have a blend byte of 80 to 120. Plane 14 of 19.0 has 19 with depth indices 0, 1, 2,
  3, 4 and 5; eleven of them are blended (50 to 90).
- **`VILLAGE` has none in a zoom plane** [M], so the present engine was never asked: it draws a zoom
  plane's `Parallax` through the scaling view, knows only depth indices 0 to 3
  (`engine/parallax_fg.py`), draws scenery planes as tiles only (`engine/zoomrender.py`), and
  `ZoomFramebuffer.blit_sprite_alpha` draws a blended sprite opaque.

The three ways a sprite is placed in a zoom plane [V, `0x40C4C3`–`0x40C5B9`]:

| Entity | Place | Size |
|---|---|---|
| ordinary | plane place × scale − offset | × scale |
| flag `0x40` (`Parallax`) | screen place | unscaled |
| flag `0x80` | screen place | × scale |
| `+0x60` = −1 or less | plane place − scroll | unscaled |

### 5.3 `Water`: seen from every plane, never scaled

8.0 (plane 4, flags `0x4000`) and 10.0 (plane 9, flags `0x4001`) have one `Water` each, in the start
plane [M].

- It sets `+0x74` = 1 (`0x43187A`). A thing with that word is drawn while its plane's bucket is above
  77, with no upper limit (`0x40F36C`–`0x40F378`) [V]. So the sea of the start plane is drawn **in every
  room**, also in plane 18 of 10.0, nine planes farther in [M].
- Its buckets are computed once, at the level build: back row 134, front row 158 [V, M]. They do not
  move with `W`. The art is drawn at 1 : 1 [V, M].
- **Flag bit 0 = a second pair of rows for the next plane** (`0x431E8A`–`0x431FD8`), set only in 10.0.
  It stands where a plane at 750 per mille would have its surface, 49 buckets farther back: 85 and
  109, around that plane's tiles (94) [V, M]. The 750 is a constant, not the plane's present scale.
  Its x is `-((cam x * 750 / 1000 + 24) & 63)`. This closes the "`+0x11C` pair, unplaced" of §2.41.
- The water's update does not test the hero's plane [V by scan].

The things that set `+0x74`, and so stay visible after their plane has passed the hero: `Hangover`,
`Bridge`, `Bret`, `Water`, the HUD, the `Timer` and the credits [V by scan].

### 5.4 The keyed `ScrollMap` of 19.0

Plane 14 has four: keys 192, 201, 212 (18.1, 19.0, 20.1) and a default. 19.0 takes
`(0, 100, 0, 100, 0, 256, 201)`: **plane.y = cam.y + 256** [V rule, M]. The engine's
`select_scroll_variants` already picks it [M], but `zoomrender` gives every zoom plane the plain camera,
which was right for `VILLAGE`. The plane has no tiles, so only its `Parallax` with a y ratio see the
difference [derived].

### 5.5 Which handlers know about zoom [V by scan]

Readers of a plane's zoom words outside the shared draw, spawn and camera code: `Bridge`, `Bret` and
`Hangover` (`+0x36` as the z of the model; scale = 1000 decides the slide back), `Superpad` (same test),
`Swing` (scales its chain, `0x425EFF`), `Generator` (the live windows, `0x42D387`), `Revive` and
`Start` (W), `Parallax` (§5.2) and the weapon ring (16 px higher when the hero's plane is at 750,
`0x430BD2`). Everything else goes through the shared blit and needs no zoom code of its own.

## 6. The open items of `VILLAGE`

| Item | State | Answer |
|---|---|---|
| **Q110 c**, the flag `+0x3C` | **closed** [V, M] | §2 item 1 |
| **Q110 c**, the spawn and release branch of a zoom plane | **closed** [V; M] | Spawn `0x4124AC`–`0x41257F`: flag set and bucket < 128 → the wide windows of `0x464550`, else `0x464540`. Buckets 68–71 and 202–205: no keep-out box (`0x4125E9`–`0x412629`). Release `0x40F29D`–`0x40F348`: bucket > 216 or < 67 → at once; < 128 → wide windows; class 3 never, because the pass counter runs 0 to 2 (`0x40F3FE`). §2.69.f, now also run in the five levels |
| **Q110 i**, the camera's top | **closed** [V, M] | 32 in every zoom plane (`0x412286`–`0x412298`), 16 elsewhere. Measured 32 at the top in all eight sub-levels. The engine has it (`zoomplane.CAM_MIN_Y`) |
| **Q111 b**, a reader of `Zoom Colors` | **closed: none** [V by scan, M] | The three words have no reader by address. Every table and address taken in the 1,024 bytes below them ends before them, as far as the variables between bound them [derived]. A read watch on the three words during all runs of §3 saw **0 reads** (the same kind of watch on `W` counted thousands), and each word was written. The Direct3D code was stubbed in the runs, so for it only the scan speaks |
| **Q111 b**, what the name means | **restated** [H], ZP-2 | No effect in this build. The engine must not invent one |
| **Q111 c**, values of `+0x36`, `+0x40`, scale and bucket | **closed** [V, M] | §2, §4 |
| **Q111 c**, the branch plane 0 of 2.0 takes | **closed** [V, M] | Its bucket is 144 at `W` = 0, so not below 128: the normal windows, (80, 80) for the `Clock`. While the hero is in plane 1 it is 194: still the normal windows |
| **Q111 c**, the "slot limiter" `0x4126A0` | **closed** [V] | It is no limiter. It is the ordinary routine that makes an object; it returns 0 when no slot is free. In the two bucket ranges above it is reached without the keep-out test |

The `Zoom Colors` words, stored and unused [M]: 8.0 (−40, −20, 20), 10.0 (−40, −30, −20), 14.0
(50, 45, 55), 16.0 (−25, −30, −20), 19.0 (−40, −40, −30). Negative values make "percentages" an
unlikely reading [derived].

**One cost of ten planes** [M]: a plane out of range still *makes* objects (the spawn pass has no
lower limit), and they are released within 1 or 2 ticks. In 240 ticks, in the three rooms tried
of each, 19.0 made about 570 to 910 such objects and 10.0 about 310 to 620; 14.0 and 16.0 made none. They run their first update and draw random
numbers. The object pool of 19.0 held 50 to 84 objects at a time (2.1: 24 to 34). The engine keeps far
planes empty; whether a full pool ever hides something is ZP-3.

## 7. What the build cards need

**Loader**

1. Match the scroll record by its first four letters (`Scro`), in all three places of §5.1. Needed by
   every `HAUNTED` and `WEST` level.
2. Read the section byte `+0x0B` and derive `Level.zoom_planes` from it. Today it stands for
   "several hero planes", which is empty for these five levels, because `bridge_planes` follows only
   `Bridge`. With `hero_planes` given by hand, `load_level` already returns the zoom planes of §4 and
   the camera limits 240, 240, 304, 720 and 272 [M].
3. Hero planes: 8.0 → 4–6, 10.0 → 9–18, 14.0 → 2–3, 16.0 → 7–8, 19.0 → 2–11. The chain rule of
   `09-reading-level-end-8-10-19.md` §8 must also count `Hangover`; in 14.0 and 16.0 the `Superpad`s
   alone would do.
4. Resolve the `Parallax` of the scenery zoom planes (8.0 plane 19, 19.0 plane 14).

**Draw order**

5. Keep the bucket sort. Per zoom plane: tiles + 0, the things behind + 3 and + 4, the hero + 6, in front
   + 8 to + 14; the blended layers at + 12 come after the hero and before the water's front.
6. `Parallax` of a zoom plane: screen place from the **unscaled** scroll, size 1 : 1, bucket from the
   plane, real blending. Not through `ZoomFramebuffer`. All depth indices 0 to 7.
7. `Water`: one screen layer for the whole level, not part of plane `n = 0`. Buckets 134 and 158,
   and 85 and 109 with flag bit 0.
8. No change to `zoomplane.py`. The 1 px rounding of ZP-1 is optional.

**Camera**

9. No change: one camera, y 32 … the limit of §4, x inside the hero's plane. Use the plane's own
   `ScrollMap` offsets for its `Parallax` (19.0).
10. No portal of the five levels moves the camera x by its own place, neither at 320 nor at 426 px
    [derived; the hero's steering in a pad's flight is not counted]. So the wide-view jump of 2.1
    (§2.69.g) does not come back, though plane 9 of 19.0 is only 800 px wide.
11. The hero stays at 75 % after a no-slide portal, until he comes back or a `Revive` sets W.

**Known answers for tests**: §2.1; the tables of §4; W after each portal in §3.2; the buckets of the
blended layers of 8.0 and 10.0 (156 in the hero's plane, 106 in the next one, 67 for the sky's index 0).

## 8. How to reproduce

Read-only on a retail install. The scripts stay outside the repository (`artifacts/zp1/`), because they
load the user's `LOMAX.EXE`; only integers and names were copied from them.

- **Code**: a capstone listing; `0x414E18`–`0x414EE2`, `0x40EC40`–`0x40EDB0`, `0x40F040`–`0x40F41A`,
  `0x40F420`–`0x40F521`, `0x4168E0`–`0x416982`, `0x40CE80`–`0x40D560`, `0x40C270`–`0x40C5F7`,
  `0x41226B`–`0x41239A`, `0x4123A0`–`0x41275D`, `0x42B670`–`0x42B904`, `0x42D460`–`0x42D8CF`,
  `0x4317F0`–`0x431A13`, `0x431D80`–`0x4320D6`, `0x41D8B0`–`0x41DF64`.
- **Runs**: Unicorn with the original loader, level build, spawn, update, hero, camera and draw code
  (the harness of §2.69). File reads, textures, sound, CD and random numbers are stubs. `rule.py` = §3.1,
  `cross.py` = §3.2, `phase.py` = the rounding, `par.py` = §5.2 and §5.3, `churn.py` = the last
  paragraph of §6, `table.py` = §4 and the camera limits.
- **Placements**: `exe_tables.read_section_table` → `sections.resolve_level` → `anim_nmy.decode_gnmy` over
  every active plane.
- **Not done**: no frame was composed or compared, and no recording was looked at (ZP-4).

## 9. Open questions

| Id | Question | Settled by |
|---|---|---|
| ZP-1 | During a slide the engine's tiles are off by 1 px in places (§3.1), in `VILLAGE` too. The wrapped column number explains 98 % of it; the rest (143 of about 112,000 entries) is unread. Visible for about a second per crossing at most [H]. | Port the phase of `0x40CF55`–`0x40D01F`, if wanted |
| ZP-2 | What `Zoom Colors` was meant to do [H]. | Nothing in this build can tell |
| ZP-3 | Can the object pool fill up in 10.0 or 19.0, so that something is not made? 84 objects were the most seen, over short runs without fights. | A long run of each room |
| ZP-4 | The look of the five levels: the blended layers, the sea, the 19 layers of 19.0. The places, sizes and buckets are measured; no picture was compared. | One capture of 8.0 and 19.0, or a composed queue against the engine once it draws them |
| ZP-5 | How the original's software path shows a blended sprite here (a checkerboard elsewhere, Q122 e). | Same as Q122 e |
| ZP-6 | The eight `Flash` in the sky plane of 19.0: not read for a non-hero plane. | Its handler |
| ZP-7 | Which floor and pit rule holds for the 64 px of planes 3 (14.0) and 8 (16.0) below the camera's range. | Read the bottom test for a zoom plane (with SP-4) |

## 10. Statements elsewhere that this corrects (for the fold card)

- §2.58.c: "`WEST`, `HAUNTED` … have none". They have 44 and 75, spelled `Scrollmap`.
- §2.53.d: the flag is set for every plane of the section "whose `+0x0B` is non-zero"; the last active
  plane does not get it (§2.69.b has it right).
- §2.41: the second pair of crests is placed in 10.0, and `+0x74` means "drawn also after its plane has
  passed".
- §2.11.b: the list `0x52C4CC` is drawn first in the draw pass (`0x40F112`–`0x40F14E`), so every plane is
  placed before any other object is drawn. That was [H].
- `09-reading-superpad.md` §7 "`Hangover` … Not run": run here. §9 of
  `09-reading-level-end-8-10-19.md`: LE-3 is answered by §2.1.
- Q110 c and i, Q111 b and c: see §6.
- `roadmap/62` §2.2 and §3.3: the plane rule of the five levels is read; R4 comes down to the content
  of §5.
