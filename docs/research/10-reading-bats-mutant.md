# Reading: `Bats` (`0x42D9A0`) and `Mutant` (`0x42E1B0`)

Card 1.0-M2-R2 (`t_186f1798`), 2026-12-31. Input for the fold card, which moves it into
[`../file-formats.md`](../file-formats.md).

**`Bats`: read.** An invisible tripwire that releases 16 bats behind the playfield, once per
visit. They touch nothing: `Bats` is scenery, not an enemy.

**`Mutant`: read.** A walking enemy that takes two hits. The first knocks it into the air and
makes it run at the hero. The fire helmet kills it in one.

Grades: **[V]** read in the instructions at the cited addresses, **[M]** measured (§1),
**[derived]** computed from those, **[H]** hypothesis. Addresses are virtual addresses of the
retail `LOMAX.EXE`. Positions and speeds are in px and px/tick; "x16" is a 16.16 value.

## 1. Method

- **Reading**: a linear disassembly (`capstone`), kept outside the repository. `Bats` is 295
  instructions (`0x42D9A0`–`0x42DD66`), `Mutant` 192 (`0x42E1B0`–`0x42E43E`). All were read, and
  so were the shared routines they call. The code between them belongs to the `Henchlemming`
  (`0x42DD70`) and the `Barrel` (`0x42DFE0`).
- **Placements**: every active plane of every level, with the loader of this repository.
- **Runs**: the original's code under Unicorn with the user's own files (the method of §2.69 and
  §2.70). File reads, textures and the sound start are stubbed. The scripts are scratch, not committed.

| Script | What it ran | Result [M] |
|---|---|---|
| `bats2.py` | the whole tick and draw loop in 6.0, 6.1, 9.0, 9.1, 11.0, 11.1; the hero is moved 5 px a tick across each marker | 53 of 53 placements released a swarm. Flight, pose and draw position had 0 differences over 52 flights: 49 followed from their release, 3 joined in the air (see below) |
| `bats3.py` | the same run, with every release logged at the trigger's first instruction (`0x42DAD1`), whichever marker was being tested | **130 releases from all 53 markers: dx −4 … 4, dy −63 … 28, and the start values equal the rule of §2.3 in 130 of 130** |
| `facts2.py` | trigger and first draw, 6,000 times | §2.5 |
| `mutant.py` | init and update of all 25 `Mutant`s against a model written from the listing: four scripts of hits each, up to 2,500 ticks | 139,950 ticks, 13 fields each: **0 of 100 runs differ**. With the look-ahead one column short, 80 of 100 differ |
| `contact.py`, `stomp.py` | the `Mutant` at (917, 432) of 6.0 in the running level: touch, fall on it, `SPIN`, hit marker, release and return | §3 |

**Three rows of `bats2.py` look like exceptions and are not.** For 6.1 (254, 512), 9.1 (629, 821) and
11.1 (1780, 658) it prints a hero about 412 px away and "start equal False". That script takes the
first tick in which it *sees* a swarm in flight as the release, and these three were already
flying: the hero had crossed them on his way to or from the marker tested just before. `bats3.py`
logs the real releases [M]:

| Level | Marker | Hero at the release | dx, dy | Marker under test | Start values |
|---|---|---|---|---|---|
| 6.1 | (254, 512) | (256, 536) | 2, 24 | (116, 544) | equal |
| 9.1 | (629, 821) | (625, 808) | −4, −13 | (655, 816) | equal |
| 11.1 | (1780, 658) | (1779, 686) | −1, 28 | (1884, 694) | equal |

Each of the three was also run alone in a freshly loaded level (`bats3.py 6.1 254 512`, and so on):
released at dx −3, −3 and 2, start values equal [M].

**Not shown by the runs:** the hero's position was forced. No recording of the original was
compared, and nobody looked at the picture (BM-1).

## 2. `Bats`

### 2.1 Placements

53, all in the playfield plane, all with flags `0x0`, no parameters (the record's `K` is 0) and no
extra word: 6.0 14, 6.1 3, 9.0 12, 9.1 7, 11.0 10, 11.1 7 [M]. No `Generator` names one [M].

### 2.2 The marker

| Item | Rule | VA | Grade |
|---|---|---|---|
| Init | flag `0x4` (not drawn); update `0x42DA70`; own draw `0x42DC70`; both clips' 6 poses are copied into a table (sprite, keyframe flags, offsets) at `+0x80` (`B1`) and `+0xC8` (`B2`) | `0x42D9A0`–`0x42DA5C` | [V] |
| Trigger | the hero is in the marker's plane, \|hero x − x\| ≤ 4 and y − 64 ≤ hero y ≤ y + 32, all limits included | `0x42DA88`–`0x42DACB` | [V; M: dx −4…4, dy −64…32 (`facts2.py`); no release outside them in 130 (`bats3.py`)] |
| Not tested | the hero's state, the camera, any key, any timer | `0x42DA70`–`0x42DACB` | [V] |
| Windows | spawn field 0 (80 × 80) and despawn class 0, from the flags. The swarm sets class 3, so the window never releases it | `0x42DB47`; §2.13.f | [V] |

### 2.3 The start, in the trigger tick (`0x42DAD1`–`0x42DBFB`)

```text
plane   := marker plane + 1                      # 0x416990: the next plane record behind
depth index := 3 ; class := 3 ; flag 0x4 cleared
block   := one of the 32 particle blocks (0x412D10) ; none free -> release (0x412B80), no bats
sx := cam.x(plane) + 160 + trunc(hero vx16 / 1200)
sy := cam.y(plane) + 240 + 20
for each of 16 bats, four draws of the shared random source 0x43AAD0, in this order:
    x16  := (sx - 32 + (rand & 63)) << 16
    y16  := (sy + (rand & 63)) << 16
    vx16 := ((rand & 63) << 9) - 0x4000          # -0.25 .. +0.242
    vy16 := -(32 + (rand & 31)) * 5 * 256        # -0.625 .. -1.230
counter := 0
```

- [V; M: 130 of 130 releases]. That is 64 random numbers a swarm.
- `sx` leads the hero: at 2.5 px/tick the swarm starts 136 px further in his direction [derived].
- With `0x46441C` ≠ 0 the factor 5 is 7. That word is 0 in the file and never stored (§2.12.d) [V].
- The scroll x and y are those of the plane *behind*. The bats live in that plane and scroll with it [V].

### 2.4 Flight (`0x42DC20`), from the next tick on

`x16 += vx16 ; y16 += vy16` for each bat, then `counter += 1`. Nothing else: straight lines, no
gravity, no wall, no turn, no random number, no hero [V; M].

### 2.5 Draw and end (`0x42DC70`)

| Item | Rule | VA | Grade |
|---|---|---|---|
| Clip | even bats (0, 2, …) `B1`, odd bats `B2` | `0x42DCE5`–`0x42DCF4` | [V; M] |
| Pose of bat i | `((counter >> 2) + 1 + i) mod 6`: a new pose every 4 ticks, a 24-tick cycle. The clips' own rates (82, 80) are not used | `0x42DC9B`–`0x42DCDC` | [V; M] |
| Position | (x16 >> 16) + dx − cam.x(plane), (y16 >> 16) + dy' − cam.y(plane) | `0x42DCFF`–`0x42DD1C` | [V; M] |
| **dy' is −1 for every bat** | the init packs the offsets as `dy << 16 \| dx` with dx still sign-extended. Every dx is negative, so the high word becomes −1 whatever the stored dy (−4 … −9) is | `0x42D9F5`–`0x42DA05`, `0x42DA42`–`0x42DA52` | [V; M: 12 of 12 cells] |
| Primitive | `0x40AA70(0, sprite, x, y, depth << 24 \| flags, 20000)`: full size, opaque, not mirrored | `0x42DCFA`–`0x42DD2D` | [V; M] |
| Depth | plane depth + 10 (index 3): **74** in all six levels (the plane behind is 64, the playfield 144). In front of the first backdrop, behind the playfield's tiles and sprites | `0x416920`; `0x42DAEB` | [V; M] |
| End | released in the first draw in which no bat's top-left is inside x ∈ [−32, 352], y ∈ [−32, 272] | `0x40AD53`–`0x40AD72`; `0x42DD4A`–`0x42DD57` | [V; M] |
| Catch-up ticks | the primitive returns 1 without drawing, so a swarm cannot end there | `0x40AAA3`–`0x40AABD` | [V] |

- **A flight lasted 367 to 557 ticks** with the hero standing near the marker [M, the 49 flights followed from their release].
- **About 1 trigger in 50 shows nothing.** The bats start up to 63 px below the limit. If all 16
  start out of range, the first draw ends the swarm. With a still camera that is
  (50/64)^16 = 1.9 % [derived]; 122 of 6,000 trials did it [M]. It happened to one of the 53
  placements in `bats2.py` too.
- Two markers that are close to each other release two swarms [M, 6.0 at x 5276 and 5305].

### 2.6 Once per visit

The end clears the placement's spawned bit (`0x412C2E`), so the marker can come back [V; M]. The
window does not make objects inside the picture ± 40 px (x) and ± 30 px (y) (§2.13.f). So it comes
back only after the camera has left it and returned: 0 of 52 came back while the hero stayed, and 50
of 52 gave a second swarm after he walked 420 px away and back [M]. The other two were not
followed up; the 2 % rule above is the likely reason [H].

### 2.7 Contact, sound, children

- **None** [V]. `0x20` (hurts) and `0x10000` (can be hit) are never set, and the handler calls
  neither `0x413E40`, `0x414390` nor `0x413510`. No hero, helmet or explosion can touch a bat.
- **No sound**: no call of `0x40D5F0` or `0x40D570` [V by scan].
- **No child entity**: the 16 bats are data of the marker's own entity [V].

### 2.8 Art

`Bats` is record 11 of `HAUNTED`, palette slot 7 [M]. One keyframe is one pose. The clip boxes
are the default (−20, −20, 20, 10) and nothing reads them [V].

| Clip | Frame of sprite 16, by pose | Size | dx |
|---|---|---|---|
| `B1` | 1, 1, 2, 3, 3, 2 | 20 × 15, 20 × 10, 16 × 14 | −7, −7, −7, −5, −5, −7 |
| `B2` | 4, 4, 5, 6, 6, 5 | 8 × 8, 12 × 5, 8 × 8 | −3 (all) |

## 3. `Mutant`

### 3.1 Placements

25, all in the playfield plane, no parameters (`K` = 0): 6.0 14, 7.0 3, 7.1 5, 11.0 3 [M]. All have
flags `0x0` except (3429, 229) in 6.0: flags `0x2000`, made only by the one-shot `Generator` at
(3213, 251) with the default height of 64 [M]. The list with walks is §3.7.

### 3.2 Fields and init (`0x42E1B0`–`0x42E21B`)

| Field | Meaning | Start | Grade |
|---|---|---|---|
| `+0x4C` / `+0x50` | vx16 / vy16 | `0x8000 + ((x & 7) << 11)`: 0.5 … 0.71875; vy 0 | [V; M] |
| `+0x58` | `0x8` mirrored (faces left), `0x20` hurts, `0x10000` can be hit | `0x10020`; `0x8` and vx negated when **x & 8** | [V; M] |
| `+0x80` | state: 0 calm walk, 1 in the air, −60 … −1 angry | 0 | [V; M] |
| `+0x84` | 1 = never calms down. No instruction of the `Mutant` sets it; the `Zombie` does (§3.8) | 0 | [V] |
| `+0x90` | shield timer after a hit | 0 | [V; M] |
| `+0x54` / `+0x14` | written by the hit test: the hitter's vx, the hitter | 0 | [V] |

Clip `EINS`, class 1 (released outside the picture ± 160 px in x, ± 110 px in y), depth index 1
(plane depth + 4 = 148). There is no draw of its own: the default draw. The start direction does not
depend on the hero [V; M: 25 of 25].

### 3.3 Update (`0x42E220`–`0x42E43E`), in order

```text
if timer > 0: timer -= 1
if timer == 0: +0x78 := 0 ; flags |= 0x10020     # hurts and can be hit again
else:          +0x78 |= 0x2000                   # blinks
if hit(self) [0x413E40]:
    if state != 0 or (flags of the hitter & 0x2000000):          # fire helmet
        defeat [0x42CD00] ; corpse [0x430320] ; y -= 10 ; return
    sound 0x59 ; flags &= ~0x10020 ; state := 1 ; timer := 90 ; vy := -4.0
    if hitter vx < 0: vx := -1.0 ; not mirrored
    else:             vx := +1.0 ; mirrored      # flies away from the blow
    clip DREI
advance the pose [0x4161B0]
x16 += vx
if state == 1:
    vy += 0.25 ; y16 += vy
    if landed [0x414450]:
        state := -60 ; clip ZWEI
        speed := 0x14000 + ((x & 7) << 12)       # 1.25 .. 1.6875
        toward the hero: hero x >= x -> right, else left (vx and mirror bit)
    return
follow the floor [0x414450, vy = 0]
if look_ahead(self, 2) [0x414510]: turn          # as the Barrel, §2.57.o
if state < 0:
    state += 1
    if state == 0:
        state := -1
        if +0x84 == 0 and |hero x - x| > 180:
            state := 0 ; speed := 0x8000 + ((x & 7) << 11), direction kept ; clip EINS
```

All [V; M: 0 differences in `mutant.py`]. Notes:

- **It never looks for the hero while calm**: no wake range, no plane test, no height test. It wakes
  only by being hit [V].
- **Angry, it aims once**, at the landing. After that it turns only at a ledge, a wall-like step or a
  steep slope, exactly as when calm [V].
- **It stays angry for at least 60 ticks** after landing. From then on it is asked every tick and
  calms as soon as the hero is more than 180 px away in x: 180 stays, 181 calms, on both sides
  [V; M]. The hero's height and plane do not count [V].
- On flat ground the landing comes 30 ticks after the hit tick, as for the `Henchlemming`'s hop
  (§2.13.c), and the first possible calm tick is 90 after it [M]. On the real floors: 26 to 35 and 86 to 95 [M].
- While it flies there is no wall test. A `Mutant` knocked over an edge falls until its
  window releases it [V; not run, BM-3].
- **No random number** in either routine [V by scan].
- It has no `0x80000` flag, so the `Water` pass of 7.0 and 7.1 (§2.41.e) ignores it [V].

### 3.4 Hits, kills and rewards

| Blow | Calm (state 0) | Shield (90 ticks) | Angry, shield over | Grade |
|---|---|---|---|---|
| Hero in `SPIN` or `TUMB` | knocked | nothing | **killed** | [V; M for `SPIN`] |
| Plain helmet, bomb or explosion (marker `0x414130`) | knocked | not marked; the helmet flies through | **killed** | [V; M for the marker] |
| Fire helmet (flag `0x2000000`, weapon selection 5) | **killed** | not marked | **killed** | [V; M with the flag on a stand-in hitter] |
| Hero falls on it | harmless bounce, sound 2, the `Mutant` is unchanged | he falls through | harmless bounce | [V, §2.13.g; M when calm] |
| Hero touches it | hero hurt | **nothing** | hero hurt | [V; M] |

- **Hit count: 2**, or 1 with the fire helmet. Calming down resets it: a `Mutant` that has calmed
  needs two hits again [V; M].
- **The shield**: with the hero kept on top of it, the first harm came 90 ticks after the hit tick [M].
- **The kill** is the shared enemy defeat (§2.23.b): a freed lemming, the counter + 1, a coin when x
  is odd, sounds `0x43` and `0x39`, the `PLOP` corpse, no return in this life. There is no score [V; M].
- A `Mutant` that is left behind is *not* dead: it is released and starts again at its placement,
  calm [V; M].

### 3.5 Sounds

`0x59` (`BOUNCE2`, volume 200, rate 310, §2.21.a) at the knock. The kill has the shared
`0x43` and `0x39`. No step, landing or wake sound [V by scan; M].

### 3.6 Art and blink

`Mutant` is record 9 of `HAUNTED`, palette slot 0, one layer per pose [M]. All keyframes carry
the mirror bit `0x08`, which is XOR-ed with the entity's (§2.30.i): the stored art faces −x [derived].

| Clip | Used | Poses, rate, cycle | Box (left, top, right, bottom) |
|---|---|---|---|
| `EINS` | calm | 8, 56, 37 ticks | (−9, −35, 7, −2) |
| `ZWEI` | angry | 8, 70, 30 ticks | (−9, −40, 8, −3) |
| `DREI` | in the air | 1, 64 | (−7, −35, 8, −9) |

The blink is the hero's (§2.27): while the timer runs, the default draw hides the sprite when bit
`0x2` of the word `+0x78` is set (bit `0x1` below 30 fps). The word counts drawn frames, not ticks
(`0x40C2DA`–`0x40C314`) [V].

### 3.7 Known answers [M]

**Undisturbed walk**: the original's init and 2,500 updates, hero far away. "Turns" counts every
change of direction.

| Level | Placement | Start speed | Turns | Position after 2,500 |
|---|---|---|---|---|
| 6.0 | (1257, 368) | −0.53125 | 2 | (1369, 396) |
| 6.0 | (693, 480) | 0.65625 | 3 | (837, 453) |
| 6.0 | (917, 432) | 0.65625 | 3 | (611, 480) |
| 6.0 | (2325, 384) | 0.65625 | 2 | (2653, 432) |
| 6.0 | (1754, 464) | −0.5625 | 2 | (1788, 464) |
| 6.0 | (3429, 229) | 0.65625 | 10 | (3461, 226) |
| 6.0 | (4605, 441) | −0.65625 | 3 | (4650, 432) |
| 6.0 | (4742, 304) | 0.6875 | 11 | (4780, 305) |
| 6.0 | (4978, 177) | 0.5625 | 6 | (4939, 176) |
| 6.0 | (6194, 368) | 0.5625 | 3 | (6416, 320) |
| 6.0 | (6458, 330) | −0.5625 | 3 | (6273, 368) |
| 6.0 | (6821, 410) | 0.65625 | 4 | (6986, 405) |
| 6.0 | (7127, 459) | 0.71875 | 5 | (6888, 400) |
| 6.0 | (5380, 400) | 0.625 | 7 | (5446, 404) |
| 7.0 | (327, 288) | 0.71875 | 5 | (246, 288) |
| 7.0 | (4709, 272) | 0.65625 | 1 | (5682, 320) |
| 7.0 | (6927, 264) | −0.71875 | 4 | (6794, 304) |
| 7.1 | (823, 368) | 0.71875 | 11 | (782, 383) |
| 7.1 | (1629, 320) | −0.65625 | 2 | (1685, 320) |
| 7.1 | (1814, 368) | 0.6875 | 2 | (1834, 368) |
| 7.1 | (6961, 224) | 0.53125 | 2 | (6592, 279) |
| 7.1 | (6291, 176) | 0.59375 | 1 | (6209, 183) |
| 11.0 | (2668, 278) | −0.625 | 3 | (2445, 193) |
| 11.0 | (1709, 273) | −0.65625 | 5 | (1749, 256) |
| 11.0 | (377, 307) | −0.53125 | 2 | (330, 309) |

**A knock**, `Mutant` on a flat floor at y 432, hitter vx +2.0: y after the hit tick and the next three
is 428, 424, 421, 418; x grows by 1 a tick; mirrored; state 1; timer 90.

### 3.8 The `Zombie` shares this update

A risen `Zombie` (`0x42E580`) gets the update `0x42E220` when it lands, with clip `RAGE`, state −1,
`+0x84` := 1 and the angry speed toward the hero (`0x42E61B`–`0x42E67D`) [V]. It follows that it never calms down and
dies at the first hit, because its state is not 0 [V; M for the calming]. No other code
installs either handler's routines, and the EXE holds neither full name, so nothing makes a `Bats` or
a `Mutant` by name [M, scan]. The `Zombie` itself is another card's subject.

## 4. What this corrects (for the fold card)

- `Bats` is not an "enemy": roadmap 62 §3.1 and the label in `scripts/census_all.py` (both [H]) should
  say "scenery".
- §2.46.b, row `Muta`: "semantics [H]" is now [V]: the first plain hit knocks, the second kills.
- §2.22.c and §2.23.e: the return value of `0x40AA70` is "top-left inside x −32 … 352,
  y −32 … 272" [V], as §2.25.e already says.

The packing slip behind dy' = −1 is only in `Bats`. The ten other places that read the pose
offset `0x59F16C` never merge it with dx [V by scan].

## 5. Open

| Draft id | Question | Why it matters |
|---|---|---|
| BM-1 | No recording of 6.0, 6.1, 9.x or 11.x was compared with these numbers | the picture is [V] by code only |
| BM-2 | In a view wider than 320 px, where should a swarm start, and when should it end? The original's 160 is half its view, and 352 its right limit | an engine choice; the original has no answer |
| BM-3 | A `Mutant` knocked over an edge was not run. Its fall has no speed limit, and the landing test accepts only 8 px, so a long fall may pass through a floor [derived, as §2.13.c] | where it ends up |
| BM-4 | The walkers' entity-wall test `0x4145D0` needs a `Wall` or `Pile`. No level with a `Mutant` has one [M], but the `Zombie` with this update meets `Wall`s in 6.1, 9.0 and 11.1 | not a `Mutant` matter; belongs to the `Wall` and `Zombie` cards |

## 6. What the build card needs

**`engine/bats.py`**

1. A hidden marker per placement: the closed trigger of §2.2, spawn window field 0. It is armed again only by
   leaving and re-entering the spawn window.
2. The start of §2.3 with 64 draws in the given order, from the engine's shared random stream (its
   seed stays [H], Q66), and one of the 32 particle blocks.
3. The flight of §2.4 and the draw of §2.5 **with dy' = −1, not the stored dy**, in the scroll of the
   plane behind the hero's, between that plane and the playfield. `rock.py` has the same kind of
   draw-driven end.
4. The empty start (2 %) follows from the end rule. Do not special-case it.
5. In a wide view: a labelled engine choice (BM-2).
6. Snapshot: 16 × (x16, y16, vx16, vy16), the counter and the marker's armed state.

**`engine/mutant.py`**

1. The table of §3.2 and the update of §3.3. The landing probe and the look-ahead (`n` = 2) exist in
   `engine/enemies.py` and serve the `Barrel` already.
2. The hit pass must hand over the hitter's vx *and* whether it is the fire helmet.
3. No contact, no mark and no stomp while the timer runs.
4. Defeat through `hits.kill_enemy`; the hero's blink rule; sound `0x59`.
5. Keep the update separate from the record, so that the `Zombie` can use it with `RAGE` and `+0x84` = 1.
6. The `Generator` target (3429, 229) in 6.0.
7. Snapshot: x16, y16, vx16, vy16, mirror, state, `+0x84`, timer, blink count, clip and pose, detached.

**Gates**

- **G2 (draw audit)**: all 53 `Bats` markers are hidden by design and need an allow-list entry with
  that reason. A separate check should trigger one swarm per level and count its pixels. The 25
  `Mutant`s are ordinary drawn placements; (3429, 229) needs its `Generator` first.
- **G3 (crossing)**: neither is a traversal object, so no tape of its own. A tape through a `Mutant`
  should show both hits.
- **Known answers**: the trigger limits of §2.2, the pose rule and depth of §2.5, the walks and the
  knock of §3.7, the 180/181 limit, the 90-tick shield, two hits against one with fire.
