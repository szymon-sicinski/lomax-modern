# 09. Reading: how 8.0, 10.0 and 19.0 end

Card 1.0-M1-2 (`t_c8865d6f`) of [`../roadmap/62-release-1.0-all-levels-plan.md`](../roadmap/62-release-1.0-all-levels-plan.md)
(risk R1, decision D4). Card 1.0-M1-5 folds this page into
[`../file-formats.md`](../file-formats.md); `§2.x` below means that file.

Grades: **[V]** read from the instructions of `LOMAX.EXE`; **[M]** measured, either from the
world files (names and integers) or by running the original code in an emulator (§7);
**[derived]** arithmetic on those; **[H]** not proven.

## 1. Verdicts

- **8.0 ends by the `Finish` lift at (223, 237) in plane 6, two planes behind the playfield plane 4** [V + M].
- **10.0 ends by the `Finish` lift at (96, 233) in plane 18, nine planes behind the playfield plane 9** [V + M].
- **19.0 ends by the `Finish` lift at (234, 172) in plane 11, nine planes behind the playfield plane 2** [V + M].

The draft of card 1.0-M1-1 (`Superpad`) reached the same three verdicts with its own scripts.

No new end rule exists. It is the ordinary lift of §2.38.e, with banner kind 4. The census of
plan 62 looked only at the playfield plane, the same mistake §2.53.g corrected for 2.1. The hero
gets to the lift's plane through portals: `Superpad` and `Bret`.

The end was run in the original code for each level, with the hero's position forced on the way
to each portal and to the lift. That a player can reach the lift on foot was **not** shown (LE-1).

## 2. The mechanism

1. **Who can complete a story level [V].** `0x52C59C` ("level ended") has 16 setting instructions
   (§2.67.b, scan repeated here). The others belong to menus, the title, demos, the map, bonus
   levels, game over and the `Evil` boss. Three are left: banner kind 4 (`0x427B50`), and the
   Airship's two (`0x41B47E`, `0x427BDD`). Banner kind 4 has one caller, `0x42AFE5`, in the lift.
   An `Exit` ends a sub-level without that flag (§2.10.b). None of the three levels has an
   `Exit`, `Airship`, `Timer`, `ForceScrolling` or boss object **in any active plane**, and each
   has exactly one `Finish` [M, §3].
2. **The lift's condition [V, §2.38.e].** All of: hero plane = the lift's plane
   (`0x42AFF2`–`0x42AFFC`), |hero x − lift x| < 32, lift y < hero y < lift y + 120, not airborne,
   no input lock, no crossing running (`0x52C568` = 0), Up held. All three placements have flags
   `0x0000`, so bit `0x4000` is clear: the lift role [M].
3. **How the hero changes plane [V].** The hero's plane `0x59F25E` has 16 writers: the level
   build (`0x40F85E`), the `Start` (respawn, `0x42AB2B`), and four objects: `Hangover`
   (4 writes, in the handler at `0x41D8B0`), `Superpad` (2), `Bridge` (4) and `Bret` (4). Of these
   four objects the three levels hold only `Superpad` and `Bret` [M].

### 2.1 `Superpad` (`0x420BC0`, update `0x420C60`) as a portal

Card 1.0-M1-1 owns the full reading. What the level end needs:

- **Direction = placement flag bit 0** (`0x420BD1`): clear → clip `IN`, plane P → **P + 1**
  (`0x420D60`–`0x420D7F`); set → clip `OUT`, plane P → **P − 1** (`0x420DE0`–`0x420E05`) [V].
- It fires when the hero is on it (the contact routine `0x413510`) and its clip has reached pose
  index (poses − 2) (`0x420C19`–`0x420C26`, `0x420CDE`–`0x420CF1`): vy := −6.0, hero state `|= 0x403`, sound `0x35` [V]. **No key
  is needed.** The hero keeps his x and is thrown up in the new plane [M].
- The crossing word `0x52C568` runs for **50 updates** (1000 → 750 in steps of 5) [V, M].

### 2.2 `Bret` (index 72, `0x4332D0`, update `0x4333D0`) is a second `Bridge`

`Bret` has the crossing rule of the `Bridge` (§2.57.d): grounded, |Δx| < 8, |Δy| < 10; a fresh
**Up** press goes P → P + 1 (`0x43343F`–`0x4334A0`); a fresh **Down** press in P + 1 goes back
(`0x4334F7`–`0x43356E`); x and y stay; 125 updates [V; both directions M]. Comparing the two
instruction listings gave these differences [V]:

| | `Bridge` | `Bret` |
|---|---|---|
| y offset at init | −4 | **−5** (`0x43331C`) |
| Reversing during a crossing reads | the held word `0x464435` | the **pressed** word `0x464439` (`0x43365D`, `0x4336AB`) |
| Value `0x4777C4` for the blit | ramp up, plateau, ramp down (§2.57.d) | (c − 750) / 20 (`0x4335F1`–`0x4335F9`) |
| Draw | three quad lists and two marker sprites | **one** quad list, `0x465E98`, no marker (`0x433730`) |

## 3. Every active plane

Read with `load_level(playfield=<plane>)` per plane [M]. "Run-time index" is what `0x59F25E`
holds: the active planes counted from 0 (the loader packs them; seen in every run). "Forward"
means P → P + 1, "back" P → P − 1. Every `Bret` works both ways.

### 3.1 8.0 (section 8, `HAUNTED`): 169 placements, 163 in the three hero planes

| File plane (run-time index) | Size px | n | Objects (count) | Portals, respawn, end (x, y) |
|---|---|---:|---|---|
| 4 (0) | 5600 × 480 | 57 | Bret 3, Bubble 4, Foreground 12, Generator 4, Mast 5, Music 1, Parallax 3, Pirat 12, Pots 4, Revive 1, Scrollmap 1, Shark 1, Skylift 2, Start 1, Superpad 1, Water 1, Zoom Colors 1 | `Bret` (1928, 352); `Bret` (2969, 352); `Bret` (5097, 352); `Revive` (3525, 349); `Start` (245, 255); `Superpad` forward (2325, 352) |
| 5 (1) | 5600 × 480 | 43 | Bret 1, Coffin 5, Foreground 9, Generator 4, Mast 1, Parallax 4, Pirat 9, Pots 5, Rope 3, Scrollmap 1, Superpad 1 | `Bret` (4905, 352); `Superpad` forward (3755, 336) |
| 6 (2) | 5600 × 480 | 63 | Finish 1, Foreground 12, Generator 12, Jumppad 2, Mast 3, Moneybag 1, Parallax 3, Pirat 15, Pots 3, Revive 1, Scrollmap 1, Shark 5, Skylift 1, Tonnetje 3 | **`Finish` (223, 237), flags `0x0000`**; `Revive` (2233, 396) |
| 19 (3), scenery | 1120 × 480 | 3 | Parallax 2, Scrollmap 1 | — |
| 27 (4), scenery | 320 × 240 | 3 | Parallax 2, Scrollmap 1 | — |

Two ways lead from plane 5 to plane 6: the `Superpad` at x 3755 and the `Bret` at x 4905. Both
were run [M]. The lift is at the **left** end of plane 6.

### 3.2 10.0 (section 10, `HAUNTED`): 167 placements, 164 in the ten hero planes

| File plane (run-time index) | Size px | n | Objects (count) | Portals, respawn, end (x, y) |
|---|---|---:|---|---|
| 9 (0) | 1280 × 480 | 24 | Foreground 4, Generator 3, Moneybag 1, Music 1, Parallax 3, Pirat 4, Pots 1, Scrollmap 1, Shark 2, Start 1, Superpad 1, Water 1, Zoom Colors 1 | `Start` (113, 231); `Superpad` forward (1031, 352) |
| 10 (1) | 1280 × 480 | 10 | Bret 1, Generator 1, Parallax 2, Pirat 3, Scrollmap 1, Shark 1, Superpad 1 | `Bret` (136, 352); `Superpad` forward (936, 352) |
| 11 (2) | 1280 × 480 | 15 | Bret 1, Foreground 3, Generator 1, Parallax 2, Pirat 4, Pots 2, Scrollmap 1, Superpad 1 | `Bret` (233, 352); `Superpad` back (645, 336) |
| 12 (3) | 1280 × 480 | 15 | Foreground 3, Generator 2, Parallax 2, Pirat 2, Pots 1, Revive 1, Scrollmap 1, Shark 1, Skylift 1, Superpad 1 | `Revive` (303, 349); `Superpad` forward (1145, 400) |
| 13 (4) | 1280 × 480 | 18 | Foreground 3, Generator 3, Parallax 4, Pirat 2, Pots 1, Scrollmap 1, Shark 2, Superpad 1, Tonnetje 1 | `Superpad` forward (96, 352) |
| 14 (5) | 1280 × 480 | 20 | Foreground 2, Generator 5, Moneybag 1, Parallax 3, Pirat 2, Revive 1, Scrollmap 1, Shark 3, Superpad 1, Tonnetje 1 | `Revive` (185, 348); `Superpad` forward (1196, 384) |
| 15 (6) | 1280 × 480 | 17 | Boot 3, Foreground 1, Generator 4, Parallax 2, Pirat 1, Scrollmap 1, Shark 3, Superpad 1, Tonnetje 1 | `Superpad` forward (125, 368) |
| 16 (7) | 1280 × 480 | 22 | Bret 2, Foreground 5, Generator 2, Parallax 4, Pirat 5, Pots 3, Scrollmap 1 | `Bret` (665, 352); `Bret` (857, 352) |
| 17 (8) | 1280 × 480 | 6 | Bret 1, Parallax 3, Pirat 1, Scrollmap 1 | `Bret` (760, 352) |
| 18 (9) | 1280 × 480 | 17 | Finish 1, Foreground 4, Generator 1, Parallax 4, Pirat 5, Pots 1, Scrollmap 1 | **`Finish` (96, 233), flags `0x0000`** |
| 27 (10), scenery | 320 × 240 | 3 | Parallax 2, Scrollmap 1 | — |

Forward chain: 9 pad → 10 `Bret` → 11 `Bret` → 12 pad → 13 pad → 14 pad → 15 pad → 16 `Bret`
→ 17 `Bret` → 18 lift. The pad (936, 352) in plane 10 also leads to 11, and the pad in 11 leads
back to 10: a detour, which the demo recording takes [M].

### 3.3 19.0 (section 19, `ED`): 170 placements, 136 in the ten hero planes

| File plane (run-time index) | Size px | n | Objects (count) | Portals, respawn, end (x, y) |
|---|---|---:|---|---|
| 2 (0) | 1424 × 560 | 22 | Generator 1, Music 1, Pinball 3, Pots 1, ScrollMap 1, Slimer 4, Smoke 6, Spikes 2, Start 1, Superpad 1, Zoom Colors 1 | `Start` (143, 237); `Superpad` forward (1240, 320) |
| 3 (1) | 1424 × 512 | 13 | Generator 5, Pinball 1, ScrollMap 1, Slimer 3, Smoke 2, Superpad 1 | `Superpad` forward (106, 416) |
| 4 (2) | 1424 × 512 | 28 | Generator 5, Pinball 1, Pots 1, ScrollMap 1, Slimer 3, Smoke 11, Spikes 5, Superpad 1 | `Superpad` forward (1306, 384) |
| 5 (3) | 1424 × 512 | 3 | ScrollMap 1, Superpad 2 | `Superpad` forward (132, 272); `Superpad` forward (969, 320) |
| 6 (4) | 1424 × 512 | 17 | ScrollMap 1, Slimer 1, Smoke 8, Spikes 5, Superpad 2 | `Superpad` back (343, 320); `Superpad` forward (106, 240) |
| 7 (5) | 1424 × 512 | 14 | Generator 3, Pinball 4, Pots 1, Revive 1, ScrollMap 1, Spitze 2, Superpad 1, Tonnetje 1 | `Revive` (312, 288); `Superpad` forward (1285, 304) |
| 8 (6) | 1424 × 512 | 18 | Generator 3, Pinball 3, ScrollMap 1, Slimer 1, Smoke 9, Superpad 1 | `Superpad` forward (168, 384) |
| 9 (7) | 800 × 512 | 4 | ScrollMap 1, Smoke 2, Superpad 1 | `Superpad` forward (562, 384) |
| 10 (8) | 1600 × 512 | 11 | Generator 1, ScrollMap 1, Slimer 7, Smoke 1, Superpad 1 | `Superpad` forward (1200, 432) |
| 11 (9) | 1600 × 512 | 6 | Finish 1, ScrollMap 1, Slimer 2, Smoke 2 | **`Finish` (234, 172), flags `0x0000`** |
| 14 (10), scenery | 320 × 256 | 23 | Parallax 19, ScrollMap 4 | — |
| 15 (11), scenery | 320 × 256 | 11 | Flash 8, Parallax 3 | — |

Ten forward pads for nine steps, and no `Bret`. Plane 5 has two forward pads, (132, 272) and
(969, 320); the pad (343, 320) in plane 6 leads back.

## 4. The end sequence, as run

The original loader, selector, tick loop, input poll and draw handlers were run. Forced: the
hero's position on the way to each portal and to the lift, and immunity to hurt. Not forced: the
plane, the crossings, the launch, or anything after it. T = the tick of the launch.

| | 8.0 | 10.0 | 19.0 |
|---|---:|---:|---:|
| Hero standing under the lift (x, y) | 223, 336 | 96, 336 | 234, 256 |
| Launch: `0x59F174` := 1, vy −4.0, state `0x43` | T | T | T |
| Banner kind 4, jingle slot 1 (`LEVELEND`) | T + 34 | T + 34 | T + 30, 31 |
| Story section `0x4645C8`, written in the banner's tick | 8 → **9** | 10 → **11** | 19 → **20** |
| Black fill and selector, ticks after the banner | 182 | 182 | 182 |
| Loaded next | `MAP` (22.0) | `MAP` | `MAP` |
| Loaded after a key press on the map | **9.0** | **11.0** | **20.0** |

[M; random seeds 1 and 2. The two launch-to-banner values of 19.0 are the two seeds; 8.0 by its
second `Superpad` gave T + 33.] The 182 ticks equal §2.67.c.

- **Banner and jingle:** kind 4, `LEVEL COMPLETE`, `LEVELEND`. The jingle byte (`+0x08`) is 5 for
  sections 8, 10 and 19: bit 0 is set (`LEVELEND` is loaded) and bit 1 is clear (no `WORLDEND`)
  [M; rule V §2.34.f]. **None of the three is a world end.**
- **`furthest_section`:** the original's counterpart is the story section. It is raised by 1 at
  `0x427B62` because the world indices are 2, 2 and 4, all ≤ 4 [V, M]. These sections have one
  sub-level each, so there is no sub-level advance [M].
- **With the bonus flag set** the selector loads `BONUS` before `MAP` (§2.67.b) [V, not run here].
- **Negative control [M]:** Up held for 60 ticks at the lift's x, inside its y window, but in the
  playfield plane: no launch in 8.0 (223, 352) and 10.0 (96, 336). 19.0 has no valid control: the
  playfield's floor there (y 341) is below the window (172 to 292). The plane test at `0x42AFF2`
  is the same code.

## 5. 10.0 and 19.0 are normal levels

They are small because each is **ten rooms, one behind the other**, not one wide map: ten planes
of 1280 × 480 in 10.0; in 19.0 one of 1424 × 560, six of 1424 × 512, one of 800 × 512 and two of
1600 × 512 [M]. Nothing found in them is like a cut-scene:

- The `Start` has flags `0x4000`: the fresh trapdoor entry. `LET'S GO!` (banner kind 1) comes at
  tick 266 (10.0), 263 (19.0) and 265 (8.0), and the recordings steer the hero after it [M].
- There is no `Timer`, `ForceScrolling` or boss [M]. Enemies, pots and checkpoints are placed as
  in other levels.
- A `Revive` in an inner plane respawns the hero **in that plane**. In 10.0, touching the one in
  plane 12 and then falling into a pit cost one life and rebuilt the hero at (303, 352) in
  plane 12 [M]. The same try in plane 7 of 19.0 produced no death, so it shows nothing (LE-5).

## 6. The demo recordings

Played by the original's own input poll, with the playlist entry changed in emulator memory. Hero
planes are given as file planes.

| Recording | Length, ticks | Plane changes: tick → plane (x, y) | Last state | What it shows |
|---|---:|---|---|---|
| `DEMO11N1` (10.0) | 2,813 | 760 → 10 (1026, 314); 903 → 11 (927, 314); 1233 → 10 (649, 297); 1783 → 11 (131, 352); 2045 → 12 (237, 352) | its 40 s clock ends at tick 2585 (§2.70.f): plane 12, (518, 276), alive | pads both ways, `Bret` twice; **not the end** |
| `DEMO09N1` (8.0) | 10,178 | 1615 → 5 (1924, 352); 2531 → 4 (2968, 352); 3521 → 5 (2327, 314); 3862 → 4 (2972, 352) | first pit death at tick 5045, plane 4, (3961, 512) | `Bret` in and out, one pad; **not the end** |
| `DEMO20N1` (19.0) | 6,821 | 1162 → 3 (1237, 281); 1868 → 4 (113, 378); 2651 → 5 (1308, 346); 2811 → 6 (971, 281) | dying at tick 3141, plane 6, (582, 398) | four pads; **not the end** |

[M; weapon selection 1, all counts and helmets 0, seeds 1 to 3 alike.] The recordings of 8.0 and
19.0 are not in the attract rotation, and here the hero dies long before their end mark. A grid of
72 start states per level (weapon selection 0–5, worn and spare helmet 0/1, weapon counts
0/3/20, seed 1) did not get any of the three to a lift. So **the recordings confirm the portals
and say nothing about the end**. The end rests on §2 and §4.

## 7. How to reproduce

Read-only on a retail install. The scripts are kept outside the repository, because they load the
user's `LOMAX.EXE`; only integers and names were copied from them.

- **Objects:** `exe_tables.read_section_table` → `sections.resolve_level(table, s, 0)` →
  `load_level(world, playfield=p).gnmy` for the playfield and every backdrop plane `p`.
- **Code:** capstone over `0x401000`–`0x459000`; writers of `0x59F25E`, `0x498F1C`, `0x52C59C`,
  `0x4645C8`; callers of `0x427940`; then `0x420BC0`–`0x420EEC` and `0x4332D0`–`0x4337DB`.
  The scan finds direct addresses only; the runs of §4 are the check on it.
- **Runs:** Unicorn with the real loader and the main loop's order (the harness of §2.70). File
  reads, textures, sound output, CD and the random generator are stubbed.

## 8. What the build card needs

1. **No new end rule.** `engine/finish.py` implements it (§2.38.e). What is missing is that the
   lift's plane is not a hero plane: `bridge_planes` (`engine/level.py`) follows only names
   starting with `Brid`, so today `Level.hero_planes` is `(4,)`, `(9,)` and `(2,)` [M].
2. **Hero planes to load:** 8.0 → 4…6, 10.0 → 9…18, 19.0 → 2…11. `load_level(hero_planes=…)`
   already accepts these three lists [M]. Rule [derived]: P + 1 joins while plane P holds a
   `Bridge`, a `Bret` or a `Superpad` with flag bit 0 clear. (`Hangover` also writes the hero's
   plane; it matters for 14.0 and 16.0, not here.)
3. **`Superpad`** as a portal, direction by flag bit 0, 50 updates (details: card 1.0-M1-1).
4. **`Bret`** = `engine/bridge.py` with the four differences of §2.2.
5. **Portals in a row:** up to nine crossings, and back.
6. **Respawn plane** from an inner `Revive` (8.0: planes 4, 6; 10.0: 12, 14; 19.0: 7).
7. **Known answers for tests:** the table of §4 (lift positions, story section, 182 ticks, next
   level); no launch from another plane at the same x and y.
8. **Scenery planes** 19 and 27 (8.0), 27 (10.0), 14 and 15 (19.0) are not hero planes.
9. **Census:** count missing objects in all hero planes. The inner planes hold 106, 140 and 114
   placements that plan 62 §2.2 does not count [derived].

For the fold card (1.0-M1-5): plan 62 §2.2 ("none in the plane"), §3.1 and §3.2 (`Superpad`
counts, "the unread end") and R1 need the correction. The active planes hold 2 `Superpad`s in
8.0, 7 in 10.0 and 11 in 19.0, and 4, 5 and 0 `Bret`s [M]. The other zoom levels, 14.0 and 16.0,
have their `Finish` in the playfield plane [M].

## 9. Open questions

| Id | Question | Settled by |
|---|---|---|
| LE-1 | Can the player reach each lift on foot? Every step of a full chain works, but the ground between the portals was flown over, not walked. | A route or input tape (gate G3), or the maintainer's hand-play |
| LE-2 | Why does the hero die early in `DEMO09N1` and `DEMO20N1`? An unknown start state, an older version of the level, or a fault of the emulation are all possible [H]. Until then they are an oracle only up to ticks 5045 and 3141. | The start state, if one exists; matters to gate G4 |
| LE-3 | How do the crossings look in ten stacked planes (camera slide, which planes are drawn)? | Card 1.0-M1-4 |
| LE-4 | Four portals were not run forward **here**: the `Bret`s (2969, 352) and (5097, 352) in 8.0 (the first was seen in the back direction) and (857, 352) in 10.0, and the `Superpad` (132, 272) in plane 5 of 19.0 (the run and the recording both left plane 5 by (969, 320)). By the code they behave as the others. | Card 1.0-M1-1's draft reports running every pad and `Bret`; close this when that page is merged |
| LE-5 | Respawn in an inner plane was measured in 10.0 only. | A run of 19.0 with a real death |
