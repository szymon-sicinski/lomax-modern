# Reading: the `Mindbender`

Card 1.0-M2-R3 (`t_68263d30`), 2026-12-31. For the build card of M2
([`../roadmap/62-release-1.0-all-levels-plan.md`](../roadmap/62-release-1.0-all-levels-plan.md) §3.1).
A later card folds this page into [`../file-formats.md`](../file-formats.md); section numbers with a
2 in front (§2.x) are of that file.

**Verdict: read.** Every instruction of the handler and of the `Skylift` code it borrows for its lift
is read, and all 29 placements were run. Open points (§10) are situations that were not run.

Grades: **[V]** read in the instructions of `LOMAX.EXE`, **[M]** measured by running the original code
on the user's own files or counted in the world file, **[derived]** computed from those, **[H]** not
proven. Ticks are logic ticks, positions are pixels, y grows downwards. An angle unit is 1/16384 turn;
a sine-table step is 16 units. `trunc` rounds toward zero.

## 1. In short

It is **not an enemy or a hazard**, whatever its name suggests. A `Mindbender` is a **platform**: a
vine that grows out of the ground, leans over, and carries a wooden lift on ropes at its tip. Both
parts swing when the hero lands on the lift.

- The hero stands on the lift, one way, from above. The vine itself cannot be touched. [V + M]
- It hurts nobody, cannot be hurt or destroyed, and does nothing to the keys or the screen. [V + M]
- At rest it stands still. A landing kicks the lift and, one tick later, the vine, with one creak. The
  two then swing on their own and come to rest. [V + M]
- It is two entities: the **stalk** (the placement) and the **lift** (its child). The stalk is a close
  relative of the `Flower` (§2.56.e), the lift is the `Skylift`'s lift with its travel switched off. [V]
- It uses no random numbers, except a fixed pattern for the leaves. [V]

## 2. Code map

The plan's 2,240 bytes are right: the handler fills its range, `0x422C90`–`0x423543`. [V]

| Address | What | Runs |
|---|---|---|
| `0x422C90`–`0x422E82` | init: makes the lift, then sets up the stalk | once |
| `0x422E90`–`0x4231A5` | update of the stalk; also moves the lift's pivot and pushes the lift | per tick |
| `0x4231B0`–`0x423543` | draw of the stalk: leaves and rings | per tick |
| `0x423670`–`0x4239C3` | update of the lift (**the `Skylift`'s**) | per tick |
| `0x423640`–`0x423662` | slope of the lift's floor (the `Skylift`'s) | in the claim |
| `0x4239D0`–`0x423A51` | draw of the lift (the `Skylift`'s) | per tick |

The `Rotator` (`0x41F31F`) gives the same update and draw to its children, so three objects share this
lift [V, all references to `0x423670`].

## 3. Placements and record

### 3.1 The 29 placements [M, all active planes of all sections]

All are in the playfield plane of a `HAUNTED` level and use record 48. No `Generator` or other
placement links to one. `p0` is the length of the stalk, `p1` its lean.

| Level | (x, y): `p0`, `p1` |
|---|---|
| 6.0 (6) | (4476, 259): 128, 60 · (4646, 159): 144, 60 · (5495, 281): 120, 80 · (5879, 300): 120, 60 · (6091, 254): 120, −80 · (6789, 260): 144, −100 |
| 6.1 (8) | (1090, 238): 128, 60 · (1164, 375): 120, 90 · (1317, 286): 120, −100 · (2513, 365): 120, 90 · (2713, 306): 96, −100 · (2820, 263): 144, 90 · (3044, 202): 104, −90 · (3135, 172): 144, 90 |
| 11.1 (12) | (2480, 182): 100, −80 · (2480, 309): 100, −80 · (2480, 366): 100, 80 · (2481, 247): 100, 80 · (2483, 117): 100, 80 · (2668, 77): 144, −80 · (2724, 371): 120, −60 · (2757, 389): 120, 100 · (3032, 381): 100, −100 · (3034, 443): 100, 80 · (3066, 558): 144, 80 · (3243, 482): 144, −80 |
| 12.0 (3) | (862, 100): 100, 80 · (1132, 140): 120, −80 · (1216, 163): 100, 80 |

The flags are `0x100` in 28 placements and `0x200` in one, 11.1 (2668, 77) [M]. The handler reads only
`p0` and `p1`, not the flags [V]. The common code uses the flags for the two windows of §2.13.f:

| Flags | Spawn window | Despawn window (class after the init's +1, §4) |
|---|---|---|
| `0x100` | (160, 110) | class 2: (340, 140) |
| `0x200` | (340, 140) | class 2: (340, 140) |

The windows test the placement's (x, y), not the lift. [V; M on 12.0]

### 3.2 The record [M]

Record 48 has two parameters and three clips.

| Clip | Box | Layers: sprite / step, size, (dx, dy) |
|---|---|---|
| `LIFT` | **(−24, −3, 23, 3)** | one pose of seven layers, slot 6. Front group (`flags & 7` = 1): 55/5, 16 × 33, (−7, −5); 55/7, 12 × 49, (4, 27); 55/6, 20 × 48, (−24, 27). Back group (`flags & 7` = 2): 55/4, 20 × 45, (7, 22); 55/3, 4 × 9, (5, 17); 55/2, 12 × 49, (−8, 16); 55/1, 64 × 23, (−30, 64) |
| `BLAD` | default, unused | the leaf, slot 7, two poses: 69/1, 32 × 17, (−15, −5); 69/2, 24 × 11, (−10, −2) |
| `RING` | default, unused | the ring, slot 7: 69/3, 12 × 10, (−4, −5) |

The offsets of `LIFT` count from the **pivot** at the top of the ropes. The planks are layer 55/1; the
rest is rope and the knot. `Skylift` (record 42) and `Rotator` (record 58) have a `LIFT` clip of the same
sprites with other boxes: (−27, −4, 26, 5) and (−25, −2, 24, 4). Read the box from the placement's own
record.

## 4. Init `0x422C90` [V; M for all 29]

1. **The lift** is made with `0x412800(stalk, 0)`, so it copies the stalk's record, place and plane. If
   there is no free slot, the stalk is released. The spawn code still marks the placement as in use, so
   it stays away until the level is rebuilt.
2. Lift: update `0x423670`, draw `0x4239D0`, clip `LIFT`, `+0x62` = 3. Class 3 is never tested by the
   despawn pass (`0x40F28C`, a counter of 0–2), so the lift never leaves on its own.
3. Stalk: update `0x422E90`, draw `0x4231B0`, `+0x10` = the lift. It fetches the art of `RING` and of
   both `BLAD` poses, and keeps the clip `BLAD`, which it never draws as a clip.
4. `+0x62` goes up by one if it is 1 or less.

| Stalk field | Start | Name below |
|---|---|---|
| `+0x80` | `p0` | `len` |
| `+0x84` | 0 | `s`, sway |
| `+0x88` | `p1` · 16 | `base`, rest lean (±960 to ±1600, 21° to 35°) |
| `+0x8C` | 0 | `θ` = `base + s` |
| `+0x90` | 0 | `u`, speed of the sway |
| `+0x94` | 3 | `a`, step (its sign flips) |
| `+0x98` | 0 | `on`: the hero stood on the lift in the last tick |
| `+0x9C`, `+0xA0` | x, y + `p0` | foot of the stalk (whole pixels) |
| `+0xA4` | 0 | the `Flower`'s "frail" word; nothing here sets it, so that branch is dead |
| `+0xF4` | the lift | link |

| Lift field | Start | Name below |
|---|---|---|
| `+0x80` | 73 | length of the ropes |
| `+0x84` | 0 | `v`, speed |
| `+0x88` | 4 | `b`, step (its sign flips) |
| `+0x8C` | 0 | `φ`, angle |
| `+0x90` | 0 | speed limit; 0 means "swings only when kicked" |
| `+0x94` | 0 | `lon`: the hero stands on it |
| `+0x9C`, `+0xA0` | x, y (16.16) | pivot; the stalk writes it every tick |
| `+0xA4`…`+0xC0` | 0, but `+0xB0` = x | the `Skylift`'s travel; unused here |
| `+0xF4` | the stalk | not 0: this is what keeps the travel off (`0x4238F6`) |

## 5. One tick [V; M: a port of these rules agrees in every tick, §12]

The stalk runs before the lift, and both before the hero (§2.39.c). This always holds: the updates run in
slot order, and the lift takes the first free slot after the stalk has taken its own, in the second
bank or, if that is full, higher in the first [derived from `0x4126A0` and `0x412800`]. The first update
is in the tick of the spawn [M].

`S` is the sine table `0x4639C0`, `C` its cosine view (§2.39.h). `idx(α) = ((α + 7) & 0x3FF0) >> 4`.
`grid(v, n) = trunc(v / n) · n`. `clamp(v, n)` limits v to ±n.

```
stalk:                                              # 0x422E90
    if (u > 0 and s >= 0 and a > 0) or (u < 0 and s <= 0 and a < 0):
        dir := sign(u)                              # the sign before the next line
        a := -a ; u += a
        if |u| > 3 and dir * v > -10:               # the lash: the stalk throws the lift along
            v := grid(clamp(v + 25 * dir, 80), 4)
    u += a ; s += u ; θ := base + s
    lift.pivot := (foot.x + trunc(S[idx θ] * len / 16384),
                   foot.y - trunc(C[idx θ] * len / 16384))
    if not lon:  on := 0 ; done                     # lon as the lift left it in the last tick
    if not on:                                      # a fresh landing, one tick later
        e := trunc(hero_vx / 2048) + (20 if θ > 0 else -20)
        if |e| < 60:       e := -60 if e < 0 else 60
        if |s| > 32:       e := trunc(e / 2)
        if |s| < 64:       u := grid(clamp(u + e, 100), 3)
        on := 1 ; sound 0x53

lift:                                               # 0x423670
    if released with its stalk (+0x58 & 0x100000):  release itself ; done
    if (v > 0 and φ >= 0 and b > 0) or (v < 0 and φ <= 0 and b < 0):
        b := -b ; v += b
    v += b ; φ += v
    x := pivot.x + trunc(S[idx φ] * 73 / 16384)
    y := pivot.y + trunc(C[idx φ] * 73 / 16384)
    claimed := 0x4134D0(lift, slope, x, y)          # moves the lift there, then the claim of §2.39.d
    if not claimed:  lon := 0 ; done
    if not lon:                                     # a fresh landing
        e := trunc(hero_vx / 2048)
        if |e| < 40:  e := 40 if x > hero_x else -40
        v := grid(clamp(v + e, 100), 4)
        lon := 1

slope(relx) := trunc(((φ + 7) >> 4) * relx / -150)  # 0x423640, added to the box top (y - 3)
```

`hero_vx` is `0x59F24C` (16.16). The lift's landing uses the value of the landing tick, the stalk's the
value one tick later. `hero_x` is his x at the claim.

In words:

- **Which way.** The lift swings away from the side the hero stands on, unless he runs at 1.25 px per
  tick or more; then it goes with him. The stalk goes further into its own lean, unless he runs against
  it at about 0.65 or more. [derived]
- **Speed of the hero.** 2.0 px per tick gives the lift 64 and the stalk 84 or 60; the limits are 100
  each. [derived; M]
- **The lash.** Each time the stalk turns through the middle it can push the lift by 25 in its direction
  of travel. This is the only thing the stalk does to the swing of the lift. [V + M]
- **Standing or leaving** after the landing changes nothing. A new landing (at least one tick without
  the claim) kicks again. If the stalk is 64 or more units off its rest lean, only the lift is kicked,
  but the sound still plays. [V + M: 783 landings in one run, 585 of them with the stalk that far off]
- **At rest**, `s` flickers between 0 and ±3 and `φ` between 0 and ±4. The drawn place does not move. [M]

### 5.1 How far and how long

From rest, one landing, five of the real (`p0`, `p1`) pairs, both flicker phases, the hero 10 px left or
right of the middle [derived with the port of §12]:

| Hero's speed at the landing | Largest `s` | Largest `φ` | Largest lean `θ` | At rest after |
|---|---|---|---|---|
| 0 | 573 (13°) | 1312 (29°) | 2173 (48°) | 243–678 ticks |
| ±2.0 | 1137 (25°) | 1736 (38°) | 2737 (60°) | 502–988 ticks |
| ±4.0 | 1584 (35°) | 1504 (33°) | 3184 (70°) | 855–1,124 ticks |

The lift moves at most 4 px in y per tick after a landing from rest, and at most 6 in all runs [M], so a
standing hero is never shaken off by its height (§2.39.e allows 18). A hero who lands at a run can
slide off the end.

## 6. The hero and the lift

- **Standing**: the claim of §2.39.d with the box of `LIFT`: hero x strictly between x − 24 and x + 23,
  floor at y − 3 plus the slope. The box does not turn. The right end is up when `φ` > 0. He is carried
  by the lift's movement in x. [V + M]
- **No other contact**: no push from the side, no bump of the head, no hurt, no stomp. [V: the only
  hero routine called is `0x4134D0`, and no hero variable is written elsewhere]
- **Nothing acts on it**: in the running levels, the behaviour bits of `+0x58` stay 0 for both entities
  while they are alive [M, 694,273 ticks]. So the contact loop (`0x20`), the stomp (`0x10000`), the attacks and
  the stretching hook (`0x400000`, `0x40000`, §2.60.g) all pass it by. [V]
- **Water, screen, controls**: no code. [V]

## 7. The end of a `Mindbender`

It has no life, no counter and no end of its own. When the placement leaves the despawn window, the draw
pass releases the stalk, which marks the lift (`+0x58` bit `0x100000`); the lift releases itself in its
next update. So the lift lives one tick longer. [V; M on three placements]

The placement can then spawn again, and starts at rest. No state is kept. [V + M]

## 8. Draw

### 8.1 The stalk `0x4231B0` [V; M: 16,971 drawn frames, 0 differences]

This is the `Flower`'s stalk (§2.56.f) without a head. The random numbers are those of
`engine/vines.py`, seeded with `foot.y xor foot.x`, so each placement has its fixed leaves.

- `i = idx(θ)`. Right lean (`i` ≤ 512): `m = i`, side +1. Left lean: `m = 1024 − i`, side −1.
- At distance r the direction is `k = trunc(m · r / len)` and the point is
  `foot + (side · trunc(S[k] · r / 16384), −trunc(C[k] · r / 16384))`.
- Leaves: r = 10 + (next & 31), while r < `len` − 10; next odd picks the second pose of `BLAD`, even the
  first; then r += 20 + (next & 31). The leaf is turned by −k on a right lean and by +k on a left lean.
- Rings: r = 0, 8, 16 … < `len`, with the top left corner at the point minus (6, 5), size 12 × 10. The
  constant 20000 in the call has no effect on the size in these planes [M].

### 8.2 The lift `0x4239D0` [V; M]

Two calls of the common draw `0x40C270`, both **at the pivot** (not at the lift's x, y), scale 1000,
turned by `(φ + 7) >> 4`:

| Call | `+0x70` | Layers drawn | Layer index `+0x60` | Place |
|---|---|---|---|---|
| 1 | 2 | the back group with the planks | 1 | behind the hero |
| 2 | 4 | the front group (front ropes, knot) | 2 | in front of the hero |

So the hero stands between the ropes.

### 8.3 How a turned sprite is placed

The corners in the draw list were compared with a formula: 1,390 leaves and 1,386 lift layers, 0
differences [M]. The code for the leaf is `0x40B620` [V].

- The keyframe's own box, from (dx, dy) to (dx + w, dy + h), is turned about the point given to the
  call: the point on the stalk for a leaf, the pivot for the lift.
- A corner (cx, cy) goes to `(px + cx·cos + cy·sin, py + cy·cos − cx·sin)`, each product divided by
  16384 and truncated. A **positive angle turns counter-clockwise** on the screen.

### 8.4 What lies over what [M for the lists, 12.0; V for the order in a list]

The place in the draw lists is measured. The painting order inside one list is [V], §2.65.c: first the
upright sprites, then the turned ones, each from the last sent to the first sent.

| Lift | From back to front |
|---|---|
| turned | rings, back ropes and planks, leaves, hero, front ropes |
| hanging straight (`idx φ` = 0) | rings, leaves, back ropes and planks, hero, front ropes |

The two differ because a turned layer goes one list lower than an upright one. The hero's place is [V],
from his layer index (§2.11). The leaves are over the rings although they are sent first.

## 9. Sound

One: `0x53`, `TREECRK1` at volume 200 and rate 280 (§2.21.a), once per landing, in the tick after it.
It is placed at the placement's point, and has no lock counter (`0x40D5F0`) [V]. In the runs the
original asked for it 1,113 times, each in the tick the rule gives [M].

## 10. Open unknowns

| Id | Unknown | Matters for |
|---|---|---|
| MB-1 | Which of the 29 the player **must** ride, and whether every gap between them can be jumped. The hero was carried to each lift here. | The G3 tapes of 6.0, 6.1, 11.1 and 12.0. |
| MB-2 | No recording shows one: none of the four levels has a file in `DEMOS/`, and no video was checked. The rules come from the code and from runs of it. | Hand-play. |
| MB-3 | The leaf's branch for zoomed planes (`0x425F06`–`0x425F6E`) was read, not run. No placement is in such a plane. | Nothing today. |

## 11. What the build card needs

**Module `engine/mindbender.py`.** Nothing in it is a guess; there is no [H] part to hide.

1. **Class of object**: a traversal platform. Register it with the platform family
   (`engine/platforms.py`: `claim`, `move_to`), as `engine/flower.py` and `engine/swing.py` do. It needs
   no entry in `contact.py`, `hits.py` or the hook's targets.
2. **Reuse**: `vines.VineRng`, `vines.rope_points` with the bending `a_of_r` of `flower.py`, the turned
   blit of `rotate.py`, the wake windows of the `Swing`.
3. **Do not copy the `Flower`'s kick.** The divisor is 2048, not 2560. The minimum of 60 applies before
   `u` is added, not after. The kick is halved above |s| = 32 and skipped from |s| = 64; the `Flower`
   tests |θ| < 1024.
4. **The lift is shared** with `Skylift` (its own reading, 1.0-M2-R*) and `Rotator`. Whichever card is
   built first should put the lift's swing, slope and two-layer draw where the others can call it. Here
   the travel part is off.
5. **Order in a tick**: stalk, lift, hero. The stalk's kick therefore comes one tick after the lift's.
6. **Art** from the placement's own record: `LIFT` (box, seven layers in two groups by `flags & 7`),
   `RING`, both `BLAD` poses; slots 6 and 7. The seven layers are one pose.
7. **Snapshot**: `s, u, a, θ, on` and `v, b, φ, lon`, the pivot and the lift's (x, y). A respawn
   resets all of it.
8. **Wide view**: the windows are tested on the placement. The lift hangs up to about 210 px from it to
   the side at the largest swings [derived], so check that no visible lift is dropped at 426 px and
   more.

**Known answers.** Placement (862, 100), `p0` 100, `p1` 80 (foot (862, 200)). The hero has speed 0 and
is held at lift x − 10, claimed in every tick from 5 on. The numbers are from the port of §12.

| Tick | `s`, `u`, `a` | `θ` | Pivot | `v`, `b` | `φ` | Lift (x, y) | Floor at relx −20 / 0 / +20 | Sound |
|---|---|---|---|---|---|---|---|---|
| 1 | 3, 3, 3 | 1283 | (909, 112) | 4, 4 | 4 | (909, 185) | 182 / 182 / 182 | |
| 2 | 0, −3, −3 | 1280 | (909, 112) | −4, −4 | 0 | (909, 185) | 182 / 182 / 182 | |
| 5 (landing) | 3, 3, 3 | 1283 | (909, 112) | 44, 4 | 4 | (909, 185) | 182 / 182 / 182 | |
| 6 | 0, 57, −3 | 1280 | (909, 112) | 36, −4 | 40 | (909, 184) | 181 / 181 / 181 | `0x53` |
| 7 | 54, 54, −3 | 1334 | (910, 113) | 32, −4 | 72 | (911, 185) | 182 / 182 / 182 | |
| 10 | 198, 45, −3 | 1478 | (915, 116) | 20, −4 | 144 | (918, 188) | 186 / 185 / 184 | |
| 20 | 483, 15, −3 | 1763 | (924, 122) | −20, −4 | 124 | (927, 194) | 192 / 191 / 190 | |
| 40 | 153, −45, −3 | 1433 | (914, 115) | 24, 4 | −96 | (912, 187) | 184 / 184 / 184 | |
| 60 | −408, 0, 3 | 872 | (894, 106) | −16, 4 | −36 | (893, 178) | 175 / 175 / 175 | |
| 200 | 0, −3, −3 | 1280 | (909, 112) | 4, −4 | 216 | (914, 184) | 182 / 181 / 180 | |

The same with the left lean, placement (1132, 140), `p0` 120, `p1` −80 (foot (1132, 260)):

| Tick | `s`, `u`, `a` | `θ` | Pivot | `v`, `b` | `φ` | Lift (x, y) |
|---|---|---|---|---|---|---|
| 5 (landing) | 3, 3, 3 | −1277 | (1076, 155) | 44, 4 | 4 | (1076, 228) |
| 6 (sound) | 0, −63, −3 | −1280 | (1076, 155) | 36, −4 | 40 | (1076, 227) |
| 7 | −57, −57, 3 | −1337 | (1073, 156) | 32, −4 | 72 | (1074, 228) |
| 20 | −525, −18, 3 | −1805 | (1056, 168) | −20, −4 | 124 | (1059, 240) |
| 60 | 450, 9, −3 | −830 | (1095, 147) | −12, −4 | 292 | (1103, 219) |
| 200 | 45, 3, −3 | −1235 | (1078, 154) | −4, −4 | 932 | (1103, 222) |

First placement again, but the hero runs left at 4.0 (in ticks 5 and 6) and is held at lift x + 10:

| Tick | `s`, `u`, `a` | `θ` | `v`, `b` | `φ` | Lift (x, y) |
|---|---|---|---|---|---|
| 5 (landing) | 3, 3, 3 | 1283 | −100, 4 | 4 | (909, 185) |
| 6 (sound) | 0, −99, −3 | 1280 | −96, 4 | −92 | (907, 184) |
| 7 (lash) | −93, −93, 3 | 1187 | −76, 4 | −168 | (901, 183) |
| 25 | −1254, −39, 3 | 26 | −4, 4 | −852 | (840, 170) |
| 100 | 1302, −3, −3 | 2582 | −56, 4 | −476 | (932, 216) |

Draw at tick 1, leaves as (x, y, angle, pose):

| Placement | Leaves | Rings (top left) |
|---|---|---|
| (862, 100), 100, 80 | (862, 190, −8, second), (880, 141, −49, first) | 13: (856, 195), (856, 188), (857, 180) … (899, 110) |
| (1132, 140), 120, −80 | (1131, 241, 13, second), (1114, 195, 45, second) | 15: (1126, 255), (1126, 248), (1126, 240) … (1077, 155) |

**G2 (draw audit)**: one placement, two drawn parts. Remove both together for the difference, and check
each alone once, so that a missing stalk or lift does not pass. Everything is drawn from the first tick;
no allow-list entry is needed.

**G3 (tape)**: at least one ride per world: land on a lift, stand for 60 ticks, jump off. Which level's
route needs one is MB-1. 12.0 has the shortest chain, (862, 100) to (1216, 163).

**G5**: a stalk draws 12 to 18 rings and a few leaves per tick; 11.1 has twelve placements, five of them
in one column at x = 2480.

## 12. How this was measured

- **Reading**: a linear disassembly (`capstone`), outside the repository, of the addresses named here.
- **Runs**: the original's loader, level build, spawn, update, hero and draw code under Unicorn, with the
  user's own files (the method of §2.70 and §2.73.h). Sound start, textures and file reads are stubbed.
- **The port**: the rules of §5 and §8.1 were written as a small Python program and run beside the
  original, for every live `Mindbender`, from its spawn. It got the hero's x and speed and the result of
  the claim from the original.
  - Every placement was landed on, nine landings each: three places on the lift at speed 0, speeds of
    0.5, ±2 and ±4, and one jump off. In 12.0 there were also 783 landings in quick
    succession, 631 of them with the stalk more than 32 units off its rest lean.
  - Compared per tick: 13 state words, the sound, and in some frames the draw list. **694,273 ticks,
    96,435 of them with the hero on a lift, 16,971 drawn frames, 0 differences.**
  - Control: nine rules or constants of the port were changed, one at a time, and each change was
    reported as differences by at least one of the two runs. (A push of 24 instead of 25 in the lash
    cannot be told apart, because the result is cut to a multiple of 4.)
- **What was forced**: the hero was carried to each lift, dropped from 6 or 14 px above its floor, and kept
  alive.

## 13. For the card that folds this page

- plan §3.1, row `Mindbender`, and the role in `scripts/census_all.py` and `all-levels-census.csv`:
  "enemy / hazard" → a traversal platform (a vine with a swinging lift);
- plan §3.2 and §5.2: `Mindbender` is missing from the lists of traversal objects;
- Q109 (a): the anchor of a leaf, the turning point and the sign of the angle are answered by §8.3. The
  stand-ins of `engine/swing.py` and `engine/flower.py` for the leaf are what the original does. The last
  argument of the ring call has no visible effect in an unzoomed plane;
- §2.56.f says the leaves are drawn before the rings. That is the order of the calls; on the screen the
  leaves are on top (§8.4). [V for the painting order] `engine/swing.py` and
  `engine/flower.py` list the rings after the leaves, so that is a small difference to the original. Not changed here.
