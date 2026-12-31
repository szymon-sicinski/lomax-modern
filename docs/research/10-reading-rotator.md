# Reading: the `Rotator`

Card 1.0-M2-R4 (`t_53d9fa79`), 2026-12-31. For the build card of M2
([`../roadmap/62-release-1.0-all-levels-plan.md`](../roadmap/62-release-1.0-all-levels-plan.md) §3.1).
A later builder card folds this page into [`../file-formats.md`](../file-formats.md); section numbers
below (§2.x) are of that file.

**Verdict: read.** Every instruction of the handler is read, and every branch was run except the one
that needs a record with fewer than four parameters (no such record exists).

Grades: **[V]** read in the instructions of `LOMAX.EXE`, **[M]** measured by running the original
code on the user's own files or counted in the world file, **[derived]** computed from those,
**[H]** not proven. Ticks are logic ticks (60 per second), positions are pixels, angles are in
1/16384 turn unless a unit is given.

## 1. In short

A `Rotator` is a **big wheel that carries the hero**. It is a platform, not a hazard.

- Three to five ropes turn about the placement point at a constant speed. At the end of each rope is
  something to stand on. [V + M]
- There are two kinds, chosen by placement flag `0x1` [V; counts M]:
  - **logs** (flag clear, 7 placements): a log that always stays level;
  - **cars** (flag set, 19 placements): a gondola hanging 73 px below the rope's end. It swings, and
    a landing hero sets it swinging. Its update and draw are the `Skylift`'s.
- It never hurts, pushes or blocks the hero, and it makes no sound. Ropes and hub have no contact at
  all. [V + M]
- The hero stands on a log or car by the common platform rule (§2.39.d) and is carried all the way
  round. [V + M]
- Flag `0x2` makes a wheel that turns only while it is ridden. **No placement uses it.** [V; count M]

## 2. Code map

The plan's 1,328 bytes are right: `0x41F180`–`0x41F6AC` plus padding. [V]

| Address | What |
|---|---|
| `0x41F180`–`0x41F453` | init: wheel, then its children |
| `0x41F460`–`0x41F4B5` | update of a **log** |
| `0x41F4C0`–`0x41F5E9` | update of the **wheel** |
| `0x41F5F0`–`0x41F6AC` | draw of the wheel (the ropes) |
| `0x423670`–`0x4239C3` | update of a **car**; shared with `Skylift` and `Mindbender` (`0x422CBD`) |
| `0x4239D0`–`0x423A51` | draw of a car; shared likewise |
| `0x423640`–`0x423662` | surface height of a car (callback) |
| `0x425D40`–`0x425EBD` | one rope; shared with the `Swing` (§2.56.f) |

## 3. Placement parameters and flags

The record (58 of `HAUNTED`) has four parameters and the clips `RING`, `LIFT`, `BLAD`, `TREE`. [M]

| Word | Meaning [V] | Values used [M] |
|---|---|---|
| p0 (`+0x1A`) | rope length = radius, px | 64 … 152 |
| p1 (`+0x1C`) | number of ropes, `n` | 3, 4, 5 |
| p2 (`+0x1E`) | speed: `16 · p2` angle units per tick. **Positive = counter-clockwise on screen** | ±2, ±3, ±4 |
| p3 (`+0x20`) | start angle, in 1/16384 turn as it is (not times 16); read only if the record has ≥ 4 parameters, else 0 | 0, 64, 192, 256, 860 |
| flag `0x1` | cars instead of logs | 19 of 26 |
| flag `0x2` | hero-driven (§4.3) | 0 of 26 |
| flags `0x300` | spawn window and despawn class, the same number (§6) | 0 … 3 |
| flags `0x1C00` | layer: **overwritten with 0** by the init | set in 4 (9.0), no effect |
| flag `0x2000` | made by a `Generator` only (§2.12.b) | 12 of 26 |

A full turn takes 1024 / |p2| ticks: 512, 341 or 256. The rope's end moves
2π · p0 · |p2| / 1024 px per tick: 1.2 to 2.4 px in the 26 placements. [derived]

### The 26 placements [M]

`G` = made by a `Generator`; `class` = flags bits 8–9.

| Level | (x, y) | Kind | p0, p1, p2, p3 | Class | |
|---|---|---|---|---:|---|
| 9.0 | (724, 313) | cars | 152, 4, −2, 0 | 2 | |
| 9.0 | (1626, 338) | cars | 120, 3, −2, 0 | 1 | |
| 9.0 | (1938, 249) | cars | 120, 3, 3, 0 | 1 | |
| 9.0 | (3319, 417) | logs | 80, 4, −3, 0 | 1 | |
| 9.0 | (3568, 380) | logs | 96, 4, 3, 0 | 1 | |
| 9.0 | (3736, 264) | logs | 64, 3, −3, 0 | 0 | |
| 9.0 | (4517, 213) | cars | 144, 3, 2, 0 | 2 | G, with the next |
| 9.0 | (4523, 376) | cars | 100, 3, −2, 192 | 2 | G |
| 9.0 | (5328, 410) | cars | 64, 3, −3, 0 | 1 | |
| 9.0 | (6549, 348) | cars | 100, 3, −3, 0 | 3 | G, with the next |
| 9.0 | (6554, 137) | cars | 100, 3, 3, 256 | 3 | G |
| 9.1 | (405, 693) | logs | 100, 5, −3, 0 | 2 | |
| 9.1 | (212, 1298) | cars | 64, 3, 4, 0 | 2 | G |
| 9.1 | (1075, 1639) | cars | 96, 3, 4, 0 | 2 | |
| 9.1 | (760, 1654) | logs | 64, 5, −3, 64 | 1 | |
| 9.1 | (561, 1596) | logs | 64, 5, −3, 64 | 1 | |
| 9.1 | (211, 1439) | cars | 64, 3, −4, 256 | 2 | G, with (212, 1298) |
| 9.1 | (742, 1219) | cars | 120, 4, 3, 0 | 1 | |
| 9.1 | (180, 517) | logs | 100, 5, 3, 0 | 2 | |
| 9.1 | (961, 238) | cars | 104, 3, 3, 0 | 2 | |
| 11.1 | (498, 565) | cars | 80, 3, 3, 860 | 2 | G, with the next two |
| 11.1 | (572, 491) | cars | 80, 3, −3, 0 | 2 | G |
| 11.1 | (647, 416) | cars | 80, 3, 3, 860 | 2 | G |
| 11.1 | (2034, 568) | cars | 64, 3, −4, 0 | 2 | G, with the next two |
| 11.1 | (2150, 513) | cars | 80, 3, 4, 0 | 2 | G |
| 11.1 | (2262, 593) | cars | 80, 3, −4, 0 | 2 | G |

The `Generator`s are at 9.0 (4745, 420), (4186, 160), (6192, 464); 9.1 (478, 1634); 11.1
(155, 685), (1745, 640), (2531, 710). Each makes its whole group in one tick [M, all seven run].

## 4. The wheel

### 4.1 Init `0x41F180` [V; M for all 26]

One entity for the wheel, then `n` children linked in order. Fields of the wheel:

| Field | Value |
|---|---|
| `+0x80` / `+0x98` | radius p0 / count p1 |
| `+0x84` | target speed, `16 · p2` |
| `+0x88` | speed now: the target, or 0 with flag `0x2` |
| `+0x8C` | angle, from p3 |
| `+0x90` | flag `0x2` |
| `+0x9C`, `+0xA0` | hub = the placement point |
| `+0xF4` … | the children |
| `+0x60` (layer) | 0 |
| `+0x62` (despawn class) | unchanged from the flags (the `Swing` raises its own by one; this does not) |

Each child has layer 1, class 3 and no flags. A log uses clip `TREE`, a car clip `LIFT`. A car starts
at rest: rope 73, step 4, angle 0. No child has a contact flag (`0x20`, `0x10000`), and neither has
the wheel, so nothing can hit it and it hits nothing. [V + M]

**If a child cannot be made** (no free entity slot), the init removes what it made and the wheel too.
The spawn pass still marks the placement as made (`0x41265B`), so that wheel is gone until the level
is rebuilt. [V + M, pool filled by hand]

### 4.2 Update, each tick [V; M]

All divisions truncate toward zero; `S` is the table `0x4639C0` (§2.39.h, 16384 = 1.0).

```
angle += speed
idx := ((angle + 7) >> 4) & 1023
for each child i = 0 … n−1:
    end.x := hub.x + trunc(S[idx] · p0 / 16384)
    end.y := hub.y + trunc(S[idx + 256] · p0 / 16384)
    idx := (idx + 1024 // n) & 1023
```

Index 0 is straight down. With `n` = 3 the steps are 341, 341 and 342; with 5 they are 204 four
times and then 208. The children are updated after the wheel in the same tick, as long as they sit
in higher entity slots. That was so in all 26 with a free pool [M]; with the second bank full a child
can land in a lower slot and is then one tick late [V].

### 4.3 The hero-driven wheel (flag `0x2`, unused) [V; M with the flag forced]

After placing the children, the speed moves by **1 unit per tick** (`0x413A80`) towards the target if
any child was ridden in the tick before, else towards 0. So it needs `16 · |p2|` ticks to full speed
and as many to stop.

## 5. What the hero stands on

Both kinds call the wrapper `0x4134D0` → `0x413510`, so all of §2.39.d applies: top side only, from
above only, x carried with the platform, no push from the side, no bump from below. A jump inherits no
speed. [V]

| | Log | Car |
|---|---|---|
| Position | the rope's end | 73 px from the rope's end along its own swing angle |
| Clip box | (−28, −5, 26, 4) | (−25, −2, 24, 4) |
| The hero stands for | `x − 28 < hero x < x + 26` | `x − 25 < hero x < x + 24` |
| Surface | `y − 5` | `y − 2 + tilt` |

**Boxes** [M], the rest [V + M].

### 5.1 The car's swing [V; M]

The same pendulum as the `Swing`'s (§2.56.d) with speed limit 0 and step 4, so it always calms down.
State: speed `v`, step `a` (starts at 4), angle `θ`.

```
if v > 0 and θ >= 0 and a > 0:    a := −a ; v += a
elif v < 0 and θ <= 0 and a < 0:  a := −a ; v += a
v += a ; θ += v
idx := ((θ + 7) >> 4) & 1023
car.x := end.x + trunc(S[idx] · 73 / 16384)
car.y := end.y + trunc(S[idx + 256] · 73 / 16384)
tilt(relx) := trunc(relx · ((θ + 7) >> 4) / −150)        relx = hero x − car x
```

**The kick**, once per landing (again only after at least one tick without the hero):

```
e := trunc(hero vx (16.16) / 2048)
if |e| < 40:  e := 40 if car.x > hero x else −40
v := clamp(v + e, −100, 100) ; v := trunc(v / 4) · 4
```

This is **not** the `Swing`'s kick: no ±30 for the side, no halving, no limit on the angle, and the
clamp is 100 instead of 80. The turning of the wheel does not feed the swing.

| Hero vx at the landing | `v` after | Widest angle | Sideways, px | Still after, ticks |
|---|---:|---:|---:|---:|
| 0, hero left of centre | 36 | 3.2° | 4 | 41 |
| 0, hero right of centre | −44 | 4.0° | 5 | 50 |
| +2.0 | 60 | 9.2° | 12 | 116 |
| +3.0 | 92 | 22.2° | 28 | 272 |
| +4.0 | 100 | 26.4° | 32 | 321 |
| −4.0 | −100 | 24.3° | 30 | 295 |

[M: 9.0 (5328, 410), landing in tick 10 of an undisturbed car. The numbers depend a little on the tick,
because a car at rest flickers between `θ` 0 and 4.]

### 5.2 Riding it in the running level [M]

The hero was dropped on the highest log or car of each of the 26 wheels in the running level, with no
key pressed, for up to 700 ticks.

- In 22 he was still on it at the end, after 1.4 to 2.7 turns, never a pixel off his place. The whole
  round is safe if nothing else is in the way.
- Three rides ended by **another object**: a `Dracula` at 9.0 (3319, 417), and the `Spikes` below the
  two log wheels of 9.1, (760, 1654) and (561, 1596), at the lowest point.
- At 9.1 (961, 238) the first drop missed (there was a tile floor just above
  his feet, and the landing rule of §2.9.b then refuses). From 20 px up he rode for 694 ticks.

## 6. Coming and going [V; M]

- **Windows** (§2.13.f), measured from the **hub**, not from the logs or cars. A wheel comes at up to
  80, 160 or 340 px outside the view and goes one pixel further out: classes 0, 1, 2. Up and down the
  margins are 80, 110 and 140 px.
- **Class 3 never goes** once made: 9.0 (6549, 348) and (6554, 137). The release pass counts 0, 1, 2
  only.
- **Children are never released by a window** (they are class 3). When the wheel goes, it marks the
  first child, each child marks the next, and all are gone in the next entity pass.
- A wheel that comes back starts over at angle p3 with cars at rest.
- The vertical margins are smaller than the wheels. A class 1 car wheel of radius 120 reaches 207 px
  below its hub, so it can vanish with up to about 96 px still in the picture. [derived; not seen in
  a recording]

## 7. The draw

No new drawing method is needed: ropes are the `Swing`'s, cars are the common turned blit (§2.63.r).
There is no 3-D quad (§2.65) here. [V]

**Clips** [M]; sizes in px, offsets from the keyframe:

| Clip | Layers | Palette slot |
|---|---|---:|
| `RING` | 12 × 10 | 7 |
| `BLAD` | 32 × 17 at (−15, −5); 24 × 11 at (−11, −2) | 7 |
| `TREE` | 58 × 17 at (−27, −8) | 1 |
| `LIFT` | seven layers, from (−30, −5) to (34, 87) | 6 |

All clips hold one pose; the handler never advances an animation. [V]

- **Ropes** (`0x41F5F0`): seed the leaf generator **once** with `hub x xor hub y`, then call `0x425D40`
  for each rope in child order, with the rope's `idx`, length p0 and a ring every 8 px. `0x416560`
  and the leaf rule are §2.56.f; the generator runs on from rope to rope. `engine/vines.rope_points`
  gives the same lists: 0 differences in 720 ropes (26 wheels, 8 angles). [V + M]
- **Leaves**: the init adds the vertical-mirror bit to both `BLAD` layers. It has **no effect**: the
  leaf is a turned quad, and the quad drawer (`0x405070`) knows the horizontal mirror only. So the
  leaves look as on a `Swing`. [V]
- **Leaf anchor** (this answers the first part of Q109 a): the leaf's rectangle is put at the
  keyframe's own (dx, dy) and turned about the rope point by the rope's angle, counter-clockwise.
  [V; M: all 1,488 leaf quads have those corners]
- **Log**: the common draw, never turned. [V + M]
- **Car** (`0x4239D0`): drawn at the **rope's end**, not at the car's own position, turned by its
  swing `(θ + 7) >> 4`, in two passes: [V + M]

| Pass | Layer | Mask `+0x70` | Layers of the clip drawn |
|---|---:|---:|---|
| back | 1 | 2 | keyframes 3, 4, 5, 6 |
| front | 2 | 4 | keyframes 0, 1, 2, 4 |

  Keyframe 4 (4 × 9) is in both.

**Depth** [M, playfield at 144]: leaves and rings 147, logs and the car's back 148, **hero 150**, the
car's front 152. A turned car is one lower in both passes (147, 151). So the hero stands *in* a car,
between its halves, and in front of a log. Within depth 147 the quads are painted after the plain
blits, so the leaves lie over the rings and a turned car's back lies over the rings too. [V]

## 8. Sounds

None. Neither the handler nor the shared car routines call a sound routine. [V] In 187,174 ticks with
landings none was requested. [M]

## 9. The original recording of 9.0 crosses three wheels [M]

`DEMO10N1`, replayed on the original code; the same for five of six random seeds:

| Wheel | Lands at tick | Hero | vx | Car | Jumps off at tick | Hero |
|---|---:|---|---:|---:|---:|---|
| (724, 313) | 627 | (573, 324) | 2.06 | 1 | 791 | (856, 276) |
| (1626, 338) | 1,083 | (1501, 383) | 2.56 | 0 | 1,356 | (1742, 452) |
| (1938, 249) | 1,395 | (1849, 417) | 2.88 | 1 | 1,550 | (2061, 244) |

The first row is the same for all six. With the sixth seed he lands on the second wheel **one tick
earlier**, is 2 px further on, and at tick 1,101 steps from the car onto the ground beside it
(floor y 349 at x 1557) instead of riding on. So the second wheel is a knife edge: one tick of phase
strands him.

## 10. Open

| Draft id | What | Needed for |
|---|---|---|
| RO-1 | Why one seed lands a tick earlier on the second wheel (§9) was not traced. | G4 of 9.0: our replay may be stranded there with a correct wheel. Check the first wheel firmly, the other two by phase |
| RO-2 | The vanishing of a tall wheel (§6) is computed, not seen. | Nothing; keep the original's windows |
| RO-3 | Whether each wheel **must** be ridden to finish its level was not studied. | Choosing the tape |
| RO-4 | A record with fewer than four parameters, and flag `0x2` in a real level: neither exists. | Nothing |

## 11. What the build card needs

**Module `engine/rotator.py`**, after the pattern of `engine/swing.py`:

1. A `Wheel` with `n` child `Platform`s; register one family. Update the wheel first, then the children
   in order, all before the hero.
2. Reuse `platforms.move_to` for the claim, `vines.VineRng` and `vines.rope_points` for the ropes, and
   the turned `PlacedSprite` for the car.
3. **Put the car in its own function or module** (pendulum, kick, tilt, two-pass draw). `Skylift` and
   `Mindbender` run the same routine. Differences known here: a `Skylift` starts with step 3, not 4,
   and it travels; under a `Rotator` the travel part never runs, because `+0xF4` holds the wheel.
4. Do not reuse `swing.update_swing`'s kick (§5.1).
5. Windows from the hub; class not raised; class 3 never released; a release resets everything.
6. Flag `0x2`: build §4.3 or refuse it with a message; no level needs it.
7. The full-pool loss (§4.1) has no counterpart in the engine, which has no entity pool. Leave it out.

**Art**: `RING`, `BLAD`, `TREE` as `_resolve_vine_art` does for the `Swing`; `LIFT` with its layer
groups (flag bits 0–2) and slot 6. The car needs a part behind the hero and a part in front of him.

**Snapshot**: per wheel `angle`, `speed`; per car `v`, `a`, `θ`, `on`; per child the position.

**Known answers for unit tests** (synthetic wheel at (1000, 1000), p = (80, 4, −3, 0)): tick 1 has angle
−48 and first index 1021; the four indices are 1021, 253, 509, 765; after 1024 ticks the angle is
−49,152, three whole turns. For the kick use the table of §5.1.

**G2 (draw audit)**: a window wheel is drawn from its first tick. The 12 `G` placements belong in
`GENERATOR_MADE` (prefix `Rota`). The clip list needs both kinds to be seen: 9.0 has both.

**G3 (tape)**: yes, one tape per kind, since a wheel is a moving crossing.

- cars: 9.0 (724, 313), the first wheel of the level, clear of enemies in the runs made here;
- logs: 9.0 (3568, 380) or 9.1 (405, 693). Avoid (3319, 417): a `Dracula` stands in its circle.

**G4**: `DEMO10N1` rides three car wheels in its first 1,550 ticks (§9), so 9.0's replay tests this
module against the original. The first wheel is the firm part.

## 12. For the card that folds this page

- Plan §3.1 and `scripts/census_all.py`, row `Rotator`: "rotating hazard or platform" → **platform, a
  big wheel with logs or swinging cars**.
- Plan §3.2 (traversal objects) does not list the `Rotator`: 26 placements in 9.0, 9.1 and 11.1.
- Q109 (a): the leaf's anchor and turn are answered (§7); the stand-in of `engine/swing.py` and
  `engine/flower.py` is right.
- §2.39.b's caller list has `Rota` for `0x4134D0`: that is the log update.

## 13. How this was measured

- **Reading**: a linear disassembly (`capstone`), outside the repository, of the addresses named here.
- **Rule against original** (§4, §5): all 26 placements, alone, with the original's init and entity
  pass beside a model written from the listing. Five runs each: no hero; a hero standing on child 0
  (three landing speeds); flag `0x2` forced. 187,174 ticks, 72,046 of them ridden: 0 differences in
  angle, speed, positions, swing and surface. Two deliberately wrong models were caught: without the
  `+ 7` (13,062 ticks differ) and with the kick's side reversed (1,045).
- **Running level** (§5.2, §9): the original's loader, level build, tick loop and draw pass under
  Unicorn, with the user's own files. Sound start, textures and file reads are stubbed.
- **What was forced**: the hero was carried to each wheel and dropped on it, and 11 of the 12 `G`
  wheels were made by hand for the ride test (all were made by their `Generator` in another run).
  Only the recording of §9 shows a hero who gets on and off by input, on three car wheels.
- Nothing was compared with a picture of the running game.
