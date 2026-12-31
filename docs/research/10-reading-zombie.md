# Reading: the `Zombie`

Card 1.0-M2-R1 (`t_c66e557a`), 2026-12-31. For the build card of M2
([`../roadmap/62-release-1.0-all-levels-plan.md`](../roadmap/62-release-1.0-all-levels-plan.md) §3.1).
A later builder card folds this page into [`../file-formats.md`](../file-formats.md); section numbers
below (§2.x) are of that file.

**Verdict: read.** Every instruction of the handler is read and every state was run. What is left
open (§11) is one uninitialised word, and situations that were not run.

Grades: **[V]** read in the instructions of `LOMAX.EXE`, **[M]** measured by running the original
code on the user's own files or counted in the world file, **[derived]** computed from those,
**[H]** not proven. Ticks are logic ticks (60 per second), positions are pixels, speeds are pixels
per tick. `Y` is the y of the placement.

## 1. In short

A `Zombie` placement is a patch of sand that waits, unseen, until the hero is within 160 px. Then the
sand shows, and 39 ticks later the zombie bursts out of it, hops 30 px and lands where it came from.
From then on it walks towards the side the hero was on at the landing, at 1.25 to 1.69 px per tick,
turning at ledges and steps, until it is hit or left behind.

- It hurts on contact from the first tick of the burst, while it is still below the ground. [V + M]
- **One hit kills it** (`SPIN`, `TUMB`, the helmet, an explosion). Landing on it only bounces the hero.
  [V + M]
- A defeat is the common one of the enemies: a freed lemming, and a coin when x is odd. [V + M]
- Each placement gives one zombie per life, with one exception (§3.3). [V + M]
- Its walk is not its own code: after the landing it runs the **`Mutant`'s** update. [V]

## 2. Code map

The plan's size for this handler (11,472 bytes) was the distance to the next one. The real handler is
**0x248 = 584 bytes** with its padding, `0x42E440`–`0x42E687`. The code after it, from `0x42E690`, is
the hero's spare helmet (§2.14.a). [V]

| Address | What | Runs |
|---|---|---|
| `0x42E440`–`0x42E48F` | init of a placement | once |
| `0x42E490`–`0x42E570` | update of the **sand**: gate, countdown, birth of the zombie | per tick |
| `0x42E580`–`0x42E687` | update of the **jump**: rise, fall, landing | per tick |
| `0x42E220`–`0x42E43E` | update of the **walk**; this is the `Mutant`'s (init `0x42E1B0`) | per tick |

There is no draw routine: `+0x1C` stays 0 in all three states, so the common draw is used [V; M]. The
handler makes no random draw of its own [V].

Three places in the program make a zombie [V, all references to the name string `0x466938` and to the
two update addresses]:

| Maker | Starts at | Difference |
|---|---|---|
| the placement (`0x42E440`) | sand | §3 |
| the `Airship` of 12.1 (`0x41AE25`–`0x41AEEA`) | sand, already counting | §8 |
| the `Doodskist` (`0x422B1E`–`0x422BAE`) | jump, no sand | §9 |

## 3. The sand

### 3.1 Init `0x42E440` [V; M for all 64 placements]

| Field | Value |
|---|---|
| clip | `SAND` |
| `+0x18` (update) | `0x42E490` |
| `+0x80` (countdown) | 100 if the placement has flag `0x2000`; otherwise −1, and `+0x58` gets bit `0x4` (not drawn) |
| `+0x84` | 0 |
| `+0x60` (layer), `+0x62` (despawn class) | 0, 0 — **overwrites** what the placement flags gave |

The record has no parameters (0 words in all 64 placements [M]). Bits `0x1C00` and `0x300` of the
flags (layer and window) are set in two placements and have no effect on the entity, because the init
overwrites both fields. Both of these also have `0x2000`, so the spawn window does not use them
either. [V]

### 3.2 Update `0x42E490`, in order [V; M]

1. Advance the clip (`0x4161B0`), hidden or not.
2. If `+0x80` < 0: test the gate `0x414770(self, 160)`. If it is not met, return. If it is met,
   `+0x80 := 100`, clear the "not drawn" bit, and go on **in the same tick**.
3. `+0x80 −= 1`.
4. At 0: remove the sand with `0x412C50`. This does **not** clear the placement's "spawned" bit.
5. At 60: make the zombie (§4.1). If no slot is free, no zombie comes and the sand still runs out.

**The gate** (`0x414770`), checked point by point [V + M]:

- the hero is on the same plane, and no plane crossing runs (`0x52C568` = 0);
- |zombie x − hero x| < 160, that is −159 … +159;
- |zombie y − 32 − hero y| < 80, that is hero y − zombie y = −111 … +47.

It does not look at the camera, at walls, or at which way the hero faces.

### 3.3 Coming and going

- **Window placements** (flags `0x0`, 34 of them): the sand is made when the camera comes within
  80 px, and released outside the same window (§2.13.f, field 0 and class 0). [V]
- **`Generator` placements** (`0x2000`): the sand appears, already visible, on the tick the
  `Generator` fires. [V + M]
- **One zombie per life** [V + M]. `0x412C50` leaves the "spawned" bit set, so the placement is spent.
  A defeat does not give it back. A death of the hero does: the rebuild `0x4123A0` clears the bits.
  [V]
- **The exception** [V + M]: if the sand leaves the camera window *before its 100 ticks are over*,
  the window release `0x412B80` clears the bit, even when the zombie is already out. Coming back
  makes a second one. Two runs on (5386, 272) of 7.0, the hero leaving at the birth at 8 px per tick:
  the sand was released 20 and 21 ticks later, and his return made a new zombie. In the first run the
  old one had class 0 (§4.2) and was released together with the sand. In the second the free pool
  slots were zeroed by hand, so it had class 2, and two zombies were alive.
- **The reverse for a `Generator`** [derived from V]: sand made by a one-shot `Generator` and released
  before it hatches is gone for this life, because the window never makes a `0x2000` placement. All
  29 linked `Generator`s are one-shot (flags `0x8000`) [M].

## 4. The jump

### 4.1 Birth (`0x42E4F1`–`0x42E567`) [V; M]

`0x412800(sand, no name)` makes a child with the sand's record, x, y, plane and layer. Then:

- sound `0x52` from the sand; the burst `0x42BBD0(child, ROCK)` with sound `0x3D` (§7);
- clip `JUMP`, update `0x42E580`;
- `+0x7C := Y` (the clip line: no row below it is drawn, §2.25.d);
- y := Y + 40, `vy` := −4.0, `vx` stays 0;
- layer 7;
- `+0x58 |= 0x10028`: hurts, can be hit, mirrored;
- **`+0x62` := 2 if the child's own `+0x84` is 0, else 0** — see the next section.

The child has no link to the placement (`+0x04` = 0).

### 4.2 The despawn class comes from an uninitialised word

`0x42E54B` reads `+0x84` **of the child**, and `0x412800` does not write that field. So the class
depends on what the last user of the pool slot left there [V]. Over the 63 live placements, each woken
once in the running level, **37 children got class 0 and 26 got class 2** [M]. With a zeroed pool all
get class 2 [M]. In the Airship's level both classes occur in one run too [M].

What it changes: class 0 is released 80 px outside the view, class 2 is released 340 px
(x) or 140 px (y) outside it (§2.13.f). It decides only how far a zombie can be left behind before it
is gone. This is ZB-1.

### 4.3 Update `0x42E580`, in order [V; M]

1. If y ≤ the clip line `+0x7C`: `vy += 0.25`. While it is below the ground line there is no gravity.
2. Add the speeds to the position (x and y).
3. **Hit test** `0x413E40`. A hit is a defeat (§6).
4. If `vy` > 0 and the clip is still at its first keyframe: pose 1, **layer 1**, clip line off
   (`+0x7C := 20000`). The clip is never advanced in this state; these are its only two pictures.
5. Landing probe `0x414450` (§2.13.c). On landing: update := `0x42E220`, `vy` := 0, clip `RAGE`,
   and
   - speed = **1.25 + (x & 7) / 16**, so 1.25 … 1.6875;
   - to the right if hero x ≥ x, else to the left with the mirror bit;
   - `+0x80 := −1`, `+0x84 := 1`, `+0x90 := 0`.

### 4.4 Timeline

`W` is the tick on which the gate was met. For a `Generator` placement every number is one later,
counted from the tick the `Generator` fired. [M]

| Tick | What | y |
|---|---|---|
| W | the sand is visible (counter 99) | |
| W + 39 | first tick of the zombie (its tick 1), both sounds, the burst | Y + 36 |
| W + 48 | tick 10: level with the ground line | Y |
| W + 49 | tick 11: gravity begins | Y − 4 |
| W + 61 … 66 | ticks 23–28: top | Y − 30 |
| W + 64 | tick 26: pose 1, layer 1, clip line off | Y − 30 |
| W + 79 | tick 41: lands, `RAGE`, gets its speed | Y |
| W + 80 | first step | |
| W + 99 | the sand is gone | |

All 63 live placements land on tick 41 at exactly `Y`, from either side [M].

## 5. The walk

`0x42E220` with the fields of §4.3 [V; M]. In order:

1. `+0x90` is 0, so the blink word `+0x78` := 0 and `+0x58 |= 0x10020`.
2. **Hit test**. `+0x80` is −1, not 0, so the branch taken is the defeat, at once.
   (The `Mutant` with `+0x80` = 0 takes a first hit that does not kill it. A zombie never has 0.)
3. Advance the clip; x += `vx`.
4. Landing probe `0x414450`: with `vy` = 0 it puts y on the floor below, whatever the slope. On a steep
   cell it reverses an uphill walker. Its answer is not used: **there is no fall**.
5. Look-ahead `0x414510(self, 2)`: columns x, x ± 16, x ± 32. No floor, a steep cell, or a step of
   16 px or more turns it round (§2.13.e as corrected in §2.57.o).
6. `+0x80` goes −1 → 0 → back to −1. Because `+0x84` is 1 it then stops, so the zombie **never calms
   down, never speeds up and never turns towards the hero again**.

This is the `Barrel`'s walk (§2.57.c) with another speed: same calls, same order, same n = 2.

**Checked against our own probes** [M]: the rule of §4.3 and §5, written on top of the engine's
`_landing_probe` and `look_ahead_turns`, was run beside the original for 63 placements × 2 hero sides ×
1,500 ticks. x, y, speed, facing, state and layer agree on every tick (126 of 126 walks, 965 changes
of facing). With a wrong base speed, or n = 3, all 126 differ.

Four zombies are shut in on a platform 96 px wide and turn 33–35 times in 1,500 ticks:
(2772, 405) and (3092, 309) in 6.1, (2725, 213) in 11.1, (1172, 261) in 12.0 [M].

## 6. Hurting and being hurt

Contact is the hero's own code (§2.10.d). The zombie only sets the flags. [V]

| Case | Result | Grade |
|---|---|---|
| Sand | no `0x20`, no `0x10000`: harmless, cannot be hit | V + M |
| Hero touches jump or walk, no helmet | death: death timer, sound `0x20` | V + M |
| … with the helmet, or with the helmet in flight (`0x59E944`) | helmet lost, 180 ticks of immunity, sound `0x22` | V + M |
| Hero stands still on the sand | hurt on **tick 1** of the zombie, when |hero x − x| ≤ 17; at 18 not | M |
| Hero falls on it (previous feet above its box) | bounce, sound `0x02`; the zombie is unchanged | V + M |
| Hero in `SPIN` or `TUMB`, boxes meet | defeat | V + M |
| Mark `0x20000` (helmet, explosion) | defeat, in the jump and in the walk, also below the ground line | V + M (the mark was set by hand) |

**Hit count: 1.** There is no blink and no second state.

**Defeat** (`0x42E5C7`–`0x42E5DF`, `0x42E385`–`0x42E39D`) [V + M] is `0x42CD00`, then `0x430320`, then
y − 10, the chain of the `Henchlemming` (§2.13.g, §2.23): one freed lemming, the thumbs-up, sounds
`0x43` and `0x39`, a coin **when the zombie's x at that moment is odd**, the `PLOP` corpse on layer 1
and the sparkles. There is no score. In the jump the hit is tested after the move of the tick, in the
walk before it.

**Boxes** [M] (left, top, right, bottom from the feet; mirrored when the mirror bit is set; closed on
all edges): `JUMP` −8, −43, 8, −11; `RAGE` −7, −39, 7, −7.

## 7. Picture and sound

The record is `Zombie` (index 24 of `HAUNTED.WLD`), four clips [M]. Sizes are in pixels.

| Clip | Poses | Rate / 256 | Sprite, steps | Palette slot | Size | Used by |
|---|---|---|---|---|---|---|
| `SAND` | 3 | 38 (a loop is about 20 ticks) | 31, 1–3 | 6 | 48 × 16, 48 × 16, 52 × 17 | sand |
| `ROCK` | 3 | 64 | 31, 4–6 | 6 | 12 × 9, 8 × 7, 8 × 5 | the burst |
| `JUMP` | 2 | not advanced | 30, 1–2 | 0 | 42 × 57, 52 × 52 | jump |
| `RAGE` | 8 | 72 (a loop is about 28 ticks) | 12, 1–8 | 0 | 44–56 × 47–51 | walk |

- One keyframe per pose. `RAGE` uses the same sprite, steps and offsets as the `Mutant`'s `ZWEI`;
  only the rate and the box differ. [M]
- **The keyframes of `JUMP` and `RAGE` carry the mirror flag `0x08`.** The blit combines it with the
  entity's mirror bit by exclusive or for the pixels, and mirrors the offset by the entity's bit alone
  (`0x40C67C`–`0x40C6E5`) [V]. The engine's `_flagged_layer` does the first half.
- The rising zombie always has the mirror bit, whichever side the hero is on. The landing sets it
  right. [V + M]

**Draw call**: `0x40C270(self, 1000, 0, 0)`, unscaled, not turned [V]. **Depth** in a level whose plane
is at 144 [M, the original's own draw queue]:

| What | Layer | Bucket |
|---|---|---|
| jump, rising | 7 | 146 |
| sand; the burst | 0 | 147 |
| jump, falling; walk | 1 | 148 |
| (hero) | 6 | 150 |

Low is behind: the zombie rises behind the sand, falls and walks in front of it, always behind the
hero. The clip line cuts the first ten pictures: 18 rows are drawn on tick 1, then 4 more each tick,
all 57 from tick 11 [M].

**The burst** is the pot's (§2.25.e) with two differences [V + M]: its picture is the `Zombie` record's
own `ROCK` of **3** poses (piece `i` shows pose `i mod 3`; the pot's has 4), and its line is `Y`. It has
16 pieces and draws 64 random numbers.

**Sounds** [V + M]: `0x52` (`MTLBNCE1` at 200 / 220) from the sand and `0x3D` (`ZOMBIE1`) from the burst,
both on tick 1 of the zombie; `0x43` and `0x39` at the defeat. Waking, landing, walking and turning are
silent.

## 8. From the `Airship` (12.1)

`0x41AE25`–`0x41AEEA`, in the spawner of §2.63.f [V; M in four runs of 9,000 ticks, hero carried]:

- only for variant 1 (`HAUNTED`), and only while the Airship is in its `BOSS` form or in `BIG`(1);
- one random number is drawn on every such tick; the spawn needs its low two bits to be 0;
- and `X` = camera x mod 896 + 350 must be one of 980, 210, 1200, 840.

`X` is never below 350, so **210 never happens** [derived]. That leaves three places, each passed once
per 896 px of camera travel, with a chance of 1 in 4:

| `X` | Sand at x mod 896 | Lands on tick | Landing y | Walking speed |
|---|---|---|---|---|
| 840 | 840 | 42 | 227 | 1.25 |
| 980 | 84 | 42 | 226 | 1.5 |
| 1200 | 304 | 41 | 224 | 1.25 |

Differences from a placement:

| | Placement | Airship |
|---|---|---|
| position | its own | x = camera x + 350, y = 224 |
| start | waits for the hero (flags `0x0`) | `+0x80` := 100, no gate, visible at once |
| `+0x84` of the sand | 0 | 1; **nothing reads it** (§4.2 reads the child's) |
| layer, class of the sand | 0, 0 | 0, 0 |
| can come again | §3.3 | yes, there is no placement |

The rest is the same code. The zombie's tick 1 comes one tick after its birth, not in the same tick:
the sand of the Airship sits in the second slot bank, like its child. (On the birth tick it stands at
Y + 40, already harmful.) The camera moves 1 px per tick there, so the birth is at camera x + 311 and
the landing at about + 270. In the four runs 2 to 8 were made.

**The placement (180, 82) of 12.1 is inert**: flag `0x2000` and no `Generator` in the level names it
[M]. As with the `Obstacle` and the `EndSpikes` of 5.1 it is there to bring the record.

## 9. From the `Doodskist`

Only the birth is read here; the `Doodskist` itself is another card. [V; M in one run on 11.0]

- It starts in the jump state: y at the `Doodskist`'s y (not 40 px below), clip line off, layer 0,
  class 1 (margins 160 / 110), `+0x58` = `0x10020`, sound `0x52`, no burst.
- It is thrown: `vx` = 2.0, or −2.0 with the mirror bit when the `Doodskist` has it; `vy` = −4.0, with
  gravity from the first tick.
- The code also moves it 8 px (right) or 4 px (left), but writes only the integer x. The first update
  takes x from the 16.16 value, so **the shift is lost**: the first tick ends at 2 px, not 10 [V + M].
- `vx` holds until the landing. Then §4.3 step 5 gives the usual speed, again by the hero's side.
- In the run two zombies came, 60 ticks apart, for the parameters 60 and 2.

## 10. Where they are

64 placements [M]. The recipe of §2.71.b, with `"Zombie"` for the two names, prints them.

| Level | Window (`0x0`) | `Generator` | Inert |
|---|---:|---:|---:|
| 6.0 | 4 | 1 | |
| 6.1 | 4 | 5 | |
| 7.0 | 5 | 3 | |
| 7.1 | 3 | 5 | |
| 9.0 | 7 | 5 | |
| 9.1 | 3 | 3 | |
| 11.0 | 4 | 4 | |
| 11.1 | 3 | 3 | |
| 12.0 | 1 | 0 | |
| 12.1 | 0 | 0 | 1 |
| **Sum** | **34** | **29** | **1** |

Two window placements are also named by a `Generator`: (5562, 320) in 7.0 and (5863, 339) in 7.1 [M].
The `Generator` skips a placement that is already spawned (`0x42D228`), and the window makes these
first when the hero walks up to them [V; not run]. Whoever makes them, they wait for the gate,
because the flag `0x2000` is not set. The two with extra flag bits are (1984, 311) in 11.0 (`0x2100`)
and (1047, 240) in 9.1 (`0x3C00`).

## 11. Open

| Id | What | Why it matters |
|---|---|---|
| ZB-1 | **The despawn class of a zombie is 0 or 2 by the leftover of a pool slot** (§4.2). The mechanism is read. Which one a given zombie gets in a real play follows from every entity made before it, and was not worked out. | How far a zombie can be outrun. The engine has no such pool, so one of the two must be **chosen**; that is a decision for the plan's ledger, not a finding. |
| ZB-2 | `Wall` (6.1, 9.0, 11.1): the look-ahead has a branch for solid entities (`0x4145D0`, §2.39.i), used while `0x4777D0` is set. In the walks of §5 it was off. | A zombie may turn at a closed `Wall`. |
| ZB-3 | Not run: a full entity pool; a real helmet throw or bomb (the mark was set by hand); the two placements with both makers. | Low; all are read. |
| ZB-4 | Not compared with a recording or with the original demos of 7.0, 9.0 and 11.0. | Gate G4. |
| ZB-5 | At a 426-px view the Airship's sand (camera x + 350) appears inside the picture. In the original it is 30 px outside. | A choice for the wide view, as for the `Obstacle` and the pot. |

## 12. What the build card needs

**Module `engine/zombie.py`**, after the pattern of `engine/barrel.py`:

1. States `hidden → sand → (zombie made) → sand ends` for the placement, and a list of live zombies
   (`jump`, `walk`) that outlives it. One placement can have two zombies (§3.3), and the `Airship` and
   the `Doodskist` make zombies with no placement: give the module one entry point for each start.
2. Reuse, do not rewrite: `enemies._landing_probe`, `enemies.look_ahead_turns(…, 2)`,
   `hits.kill_enemy`, `rock.blit_layers_clipped`. The walk should be a function that the `Mutant` card
   can call too, since the original's is one routine.
3. `rock.spawn_rock` takes a `Pot` and `draw_rocks` the pot's clip. Both need the clip and the line as
   arguments (`ROCK` of `Zombie`: 3 poses, slot 6).
4. `hits.apply_attack_sources`: closed boxes; hittable in jump and walk only.
   `contact.hurt_sources`: `closed`, `stompable`, not spin-proof.
5. `hits._spawn_placement`: the `Generator` start (visible at once, counter 100).
6. `engine/airship.py`: the spawn of §8. It belongs to the card that builds Airship kind 2.
7. ZB-1 needs a decision before the despawn is written.

**Art to resolve**: `SAND`, `ROCK`, `JUMP`, `RAGE` of §7, with each sprite's own palette slot (6 and 0)
and the keyframe mirror flag.

**Known answers for unit tests**: the gate limits (§3.2), the timeline (§4.4), the speeds (§4.3), the
drawn rows (§7), the defeat table (§6), and one spent and one twice-used placement (§3.3).

**G2 (draw audit)**:

- A window zombie draws nothing until the hero is within 160 px. The audit must put the hero inside
  the gate; the sand is then drawn on the same tick. Do not excuse the whole name.
- `Generator` placements belong in `GENERATOR_MADE`. The one of 12.1 needs its own reason (inert), as
  no `Generator` makes it.
- `JUMP`, `ROCK` and `RAGE` appear only 39 ticks and more after the wake, so the usual 8 ticks list
  them as undrawn. One frame each at W + 45, W + 70 and W + 90 shows all four clips.

**G3 (tape)**: 12.0, (1172, 261), the only zombie of its level, shut in on its platform. One tape
crosses the platform without dying. The tape format has no goal for a defeat, so "killed by a spin,
freed count + 1, never back in this life" is a unit test.

## 13. For the card that folds this page

Statements elsewhere that this reading settles or corrects:

- plan §3.1, row `Zombie`: "large" → 584 bytes, plus the `Mutant`'s update;
- §2.25.e: the caller `0x42E513` is the zombie's birth; the burst's pose count comes from the caller's
  record (3 here, 4 for the pot);
- §2.63.f: the four words of variant 1 are 980, 210, 1200, 840, and 210 cannot occur;
- §2.63.i: `+0x80` = 100 is the sand's countdown; `+0x84` = 1 is read by nothing.

## 14. How this was measured

- **Reading**: a linear disassembly (`capstone`), outside the repository, of the addresses named here.
- **Runs**: the original's loader, level build, spawn, update and draw code under Unicorn, with the
  user's own files (the method of §2.70 and §2.73.h). Sound start, textures and file reads are
  stubbed. All 63 live placements were woken in the running level, by carrying the hero to the sand or
  to the `Generator`.
- **Walks** (§5): the original's init and updates called for one placement at a time, with an
  otherwise empty pool.
- **What was forced**: the hero was carried and kept alive. So nothing here shows that a player
  reaches a zombie on foot.
