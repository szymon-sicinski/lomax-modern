# 56. Milestone — "Every level of the MEDIEVAL and VILLAGE worlds, 1.0 to 5.1"

> **Level map (the answer to "0.3 … 5.1").** Section 0 has **three** sub-levels (0.0, 0.1, 0.2), so
> **there is no level 0.3**: "from 0.3" means *the first level after 0.2*, which is **1.0**. The target
> is **11 levels in 5 sections**: **1.0, 1.1, 1.2** (`MEDIEVAL.WLD`), **2.0, 2.1** (`VILLAGE.WLD`),
> **3.0, 3.1, 3.2** (`MEDIEVAL.WLD`), **4.0** (`VILLAGE.WLD`), **5.0, 5.1** (`MEDIEVAL.WLD`); **5.1 is the
> last sub-level of section 5 and of the whole target** (the `EOL2` level, where the first group of
> sections ends). All eleven are playable levels (no map, hub or bonus screen among them); the level
> selection map (`MAP.WLD`, section 22) is skipped. Full table in [§2](#2-the-level-map).

> **Update 2026-12-24 (LV-33): the chain is built and scripted verification is done; the milestone waits
> for the maintainer's hand-play** — see [§19](#19-verification-51-and-the-whole-range) (proven / not
> proven / maintainer check per acceptance line). The plan text below is the historical record of
> 2026-12-22 and is not rewritten: where §2-§13 still say "unbuilt" or "proposed", the build is as
> §15-§19 report.
>
> **Status: proposed — planning only** (card t_638dc4bd, 2026-12-22). Written against `main` =
> `726a83c` (0.6.0 plus the sprite-upscaling steps UPS-1..4; UPS-5, PR #261, is open and independent).
> No code. Maintainer instruction (2026-12-22): *"Ask lead to plan work for finishing modelling all
> medieval and village levels, so up to 5.1 included. For now we skip the level selection map."*
> Grades as in [`50-first-world-estimate.md`](50-first-world-estimate.md): **[V]** an instruction in
> `LOMAX.EXE` carries it (cited in [`../file-formats.md`](../file-formats.md)), **[M]** measured by a
> command on the maintainer's install (names and integers only; commands in [§14](#14-reproduce-every-number)),
> **[derived]** arithmetic, **[H]** a judgement. Card counts and window counts are **[H]** built on [M]
> inputs. No game bytes, frames or hashes are in this page.

## Contents

1. [What the milestone is](#1-what-the-milestone-is)
2. [The level map](#2-the-level-map)
3. [Gap analysis: what is not modelled yet (measured)](#3-gap-analysis-what-is-not-modelled-yet-measured)
4. [Transitions: what ends a level, what ends a section](#4-transitions-what-ends-a-level-what-ends-a-section)
5. [Flow without the map, music, entry, widescreen](#5-flow-without-the-map-music-entry-widescreen)
6. [Acceptance list](#6-acceptance-list)
7. [How the maintainer verifies](#7-how-the-maintainer-verifies)
8. [The chain](#8-the-chain)
9. [Card rules and verification slices](#9-card-rules-and-verification-slices)
10. [Pacing per weekly-limit window](#10-pacing-per-weekly-limit-window)
11. [Risks and the largest uncertainties](#11-risks-and-the-largest-uncertainties)
12. [Not in the milestone](#12-not-in-the-milestone)
13. [Maintainer decisions and their defaults](#13-maintainer-decisions-and-their-defaults)
14. [Reproduce every number](#14-reproduce-every-number)
15. [Verification (section 1)](#15-verification-section-1)
16. [Verification (section 3)](#16-verification-section-3)
17. [Verification (section 2)](#17-verification-section-2)
18. [Verification (4.0 and 5.0)](#18-verification-40-and-50)
19. [Verification (5.1 and the whole range)](#19-verification-51-and-the-whole-range)

---

## 1. What the milestone is

0.6.0 plays **0.0, 0.1, 0.2** and ends with an *End of demo* dialog after the lift of 0.2
([`53`](53-section-0-milestone.md), [`../section-0-playtest.md`](../section-0-playtest.md)).
**This milestone models every remaining level of the first two world files up to and including 5.1.**
"Modelling a level" means the same as in the section 0 milestone:

1. **Census `missing == 0`**: every placement of the level is drawn or deliberately hidden, as
   `tests/integration/test_census_real.py` checks for 0.0-0.2 (the S0-14 approach).
2. **Every object and mechanic behaves as in the original** (read from `LOMAX.EXE`, `[H]` for anything
   unread), including the weapons, pickups and enemies that level uses.
3. **The level plays end to end**: entry, the exit or lift (or the boss fight for 5.1), the hand-over to
   the next level or section, the level's music cue.
4. **A hand-play checklist for it exists** (`docs/levels-playtest.md`, one line per item, no game text).

The standing choices of the previous milestone stay: weapon wheel on `Tab`, weapon key `Q`, spare
helmet `S`; **minimalise guessing** (read the original; `[H]` for the unread; a note and an open
question beat a guess); widescreen awareness (`state.view_w`); default and `--authentic` output of
finished levels byte-identical unless the original differs. The sprite-upscaling milestone
([`55`](55-sprite-upscaling-milestone.md)) is independent and untouched.

**In scope by world file** ([M], `ls WORLDS/` names only, and `cdinfo --levels`):

| World file | Sections | In? | Why |
|---|---|---|---|
| `MEDIEVAL.WLD` | 0, 1, 3, 5 (11 sub-levels; section 0 done) | **in** | the target |
| `VILLAGE.WLD` | 2, 4 (3 sub-levels) | **in** | the target (interleaved with MEDIEVAL in the story order) |
| `HAUNTED.WLD` | 6-12 (12 sub-levels) | out | the next group of sections, after `EOL2` |
| `WEST.WLD` | 13-17 (8) | out | later group |
| `ED.WLD` | 18-20 (5) | out | last group (`SHOWDOWN`) |
| `BONUS.WLD` | 21 (5) | out | reached only from the map when the 50-lemming flag is set (§2.10.a (2)); see decision Q-L4 |
| `MAP.WLD` | 22 (1) | **out, skipped** | the level-selection map: not part of this milestone (added later, [`57`](57-map-and-autosave-milestone.md)) |
| `TITLE.WLD` | 23 (2) | out | title screen: not part of this milestone (added later, [`59`](59-title-screen.md)) |
| `MAIN.WLD` | (not in the section table) | out | continue/password screen and attract overlays (§2.34.e) |

## 2. The level map

From the executable's own section table (`python3 -m lomax_modern cdinfo --levels`, run for this plan
**[M]**; numbers and names only) joined with the committed census
([`../research/data/first-world-census.csv`](../research/data/first-world-census.csv), rows `1.0` … `5.1`).
`play --section N --sublevel M` takes exactly these numbers. The cue is the section table's `Music`
placement: `p1` → disc track → stem ([`../file-formats.md`](../file-formats.md) §2.34); "fade" = flags
`0x4001` (fade on exit).

| Level | World | Plane (+backdrop) | Size px (w × h) | Placements | Cue (stem, track) | Kind | Ends with |
|---|---|---|---|---:|---|---|---|
| 0.0, 0.1, 0.2 | MEDIEVAL | 0, 1, 2 (+3) | done in 0.6.0 | 52 / 74 / 105 | MEDI1 / MEDI3 / MEDI3 | normal | `Exit`, `Exit`, `Finish` |
| **1.0** | MEDIEVAL | 3 (+3) | 6400 × 368 | 43 | MEDI2, 3 | normal | `Exit` |
| **1.1** | MEDIEVAL | 4 (+3) | 4768 × 448 | 34 | MEDI2, 3 (fade) | normal | `Exit` |
| **1.2** | MEDIEVAL | 5 (+3) | 3728 × 800 | 108 | MEDI3, 4 | normal | `Finish` lift (section end) |
| **2.0** | VILLAGE | 0 (+3) | 4880 × 384 | 32 | MEDI1, 2 (fade) | normal (sunset look [H]) | `Exit` |
| **2.1** | VILLAGE | 2 (+10) | 960 × 352 | 10 | MEDI2, 3 | plane 2 is the entry room of **nine chained planes** (2-10, §2.53.f) | **`Finish` lift in plane 10** at (574, 145), reached through `Bridge` portals (LV-01, §2.53; corrects the first draft's "neither") |
| **3.0** | MEDIEVAL | 6 (+3) | **704 × 2112 (tall)** | 112 | AMAZON2, 17 | normal, a column | `Exit` |
| **3.1** | MEDIEVAL | 7 (+3) | **800 × 1360 (tall)** | 112 | AMAZON2, 17 (fade) | normal, a column | `Exit` |
| **3.2** | MEDIEVAL | 8 (+3) | 3840 × 640 | 96 | MEDI3, 4 | normal | `Finish` lift |
| **4.0** | VILLAGE | 11 (+3) | **1200 × 2928 (tall)** | 74 | MEDI2, 3 | normal, a column | `Finish` lift |
| **5.0** | MEDIEVAL | 9 (+3) | **832 × 2720 (tall)** | 58 | MEDI3, 4 (fade) | normal, a column | `Exit` (into 5.1) |
| **5.1** | MEDIEVAL | 10 (+2) | 896 × 384 | 10 | **EOL2, 14** | **boss / end of the first group** (cue [V], "boss" [H]) | none in the planes: **the `Airship`'s second hit ends it** (§2.64, LV-29) |

Counts: sections 1-5 hold **11 sub-levels**: 3 + 2 + 3 + 1 + 2 [M]. Six end with `Exit`, four with a
`Finish` lift (1.2, 2.1, 3.2, 4.0; 2.1's is in plane 10, §2.53.f), one (5.1) with neither; no level of the target is a map, hub or bonus screen
(those are sections 21-23). Four are tall (3.0, 3.1, 4.0, 5.0: 1,360-2,928 px high and 704-1,200 px wide, so wider than the
426-px widescreen view too), which makes the vertical camera carry them [derived]. 5.1 is the last sub-level
of the whole target and the only one with the `EOL2` cue, one of the four end-of-group cues
(`EOL1`..`EOL3`, `SHOWDOWN`, §2.34.d).

## 3. Gap analysis: what is not modelled yet (measured)

**Method [M].** The repo's own loader and placement report run on the maintainer's install on
`main` = `726a83c`: for every target level, `load_level(...).placement_report` (the census of
`tests/integration/test_census_real.py`), plus
`python3 -m lomax_modern slice --section N --sublevel M --ticks 900 --skip-entry` with the built-in
input script (the previous milestone's smoke), and the `Pots` contents by `p1`. Raw output:
[§14](#14-reproduce-every-number). **Nothing was seen in a running `LOMAX.EXE` or on screen.**

### 3.1 Per level

"drawn" = the engine draws the placement; "hidden" = deliberately not drawn (`Start`, `Music`, `Pots`,
spawned things, `Foreground` handled by its own layer, …); "missing" = no handler, nothing drawn
(the S0 census numbers: 0.0-0.2 are now at 0 missing).

| Level | Placements | drawn | hidden | **missing** | Missing names (placements) | 900-tick smoke |
|---|---:|---:|---:|---:|---|---|
| 1.0 | 43 | 12 | 8 | **23** | Kippfelsen 9, Boot 5, Tonnetje 3, Turm 3, Tumble 2, Blowfish 1 | clean; `game over` at tick 807 |
| 1.1 | 34 | 16 | 9 | **9** | Swing 3, Kippfelsen 2, Tonnetje 2, Blowfish 1, Tumble 1 | clean; `game over` at 897 |
| 1.2 | 108 | 56 | 15 | **37** | Flower 16, Spikes 15, Swing 6 | clean |
| 2.0 | 32 | 11 | 18 | **3** | Clock 1, ScrollMap 1, Zoom Colors 1 (Boulders built by LV-14b) | clean |
| 2.1 | 10 | 2 | 6 | **2** | ScrollMap 1, Zoom Colors 1 (playfield plane only: planes 3-10 hold 46 more placements, §2.53.f) | clean |
| 3.0 | 112 | 54 | 58 | **0** | — (Barrel built by LV-14a) | clean |
| 3.1 | 112 | 82 | 30 | **0** | — (Barrel built by LV-14a) | clean |
| 3.2 | 96 | 54 | 42 | **0** | — (Bubble built by LV-24) | clean; `game over` at 878 |
| 4.0 | 74 | 37 | 35 | **2** | ScrollMap 1, Zoom Colors 1 | clean |
| 5.0 | 58 | 5 | 53 | **0** | — (Barrel built by LV-14a) | clean |
| 5.1 | 10 | 0 | 4 | **6** | Airship, Lock, Pinball, ForceScrolling, EndSpikes, Obstacle (1 each) | clean |
| **Total** | **689** | **241** | **179** | **269 (39 %)** | **24 names** | 11 / 11 run 900 ticks, exit 0 |

[M]; `drawn + hidden + missing = total` holds for every row. (Roadmap 50's 2026-12-08 table said 350 of
920 placements for the fourteen levels; the section 0 milestone has since modelled the platform and
tree families, `Water`, `Vissekop`, `Finish`, `Ballon`, `Foreground` and the playfield `Parallax`, so
the engine now models `Water`, the three trees and `Mega platform` in these levels already.) Two
more gaps show in the `slice` output [M]: (a) **`VILLAGE` levels draw 1 of 32 (2.0) and 1 of 10 (2.1)
placements** although their `Start`/`Pots`/`Generator` roles are modelled; whether the *existing* roles
look right with the VILLAGE art bank is unmeasured (roadmap 50 U5) → LV-11; (b) most levels print
`backdrop: several ScrollMap placements -> default (flags bit 0 clear) used; variant-key rule not
implemented [H]` → LV-15/LV-16.

**LV-11 result (measured on the build after LV-10, [M]).** The existing roles *do* look right in the
VILLAGE bank; the engine needed no change, only the census file was stale. Per level, drawn / hidden by
design / missing: **2.0** 1 / 10 / 21 (drawn: `Exit`; missing: `Barrel` 6, `Boulders` 2, `Bridge` 10,
`Clock` 1, `ScrollMap` 1, `Zoom Colors` 1), **2.1** 1 / 6 / 3 (drawn: `Foreground`; missing: `Bridge`,
`ScrollMap`, `Zoom Colors`), **4.0** 25 / 35 / 14 (drawn: `Beestjes` 10, `Henchlemming` 9, `Mega platform`
5, `Revive` 1; missing: `Bridge` 12, `ScrollMap`, `Zoom Colors`). The census CSV said 0/6/4 for 2.1 and
20/34/20 for 4.0 (it predates `Foreground`, `Ballon` and `Mega platform`); it is corrected and pinned by
`tests/integration/test_village_census_real.py` (opt-in), which also re-derives each drawn layer's slot
from the world's clip table. The missing names are the work of LV-12..LV-16, and the test's
`EXPECTED_MISSING` table must change with each of them. Other levels' stale rows (for example
`Foreground` in 1.1) are not touched here.

### 3.2 Per name: what each new object needs

24 names, none with a section of its own in `file-formats.md` yet (roadmap 50 §4.2 span column; spans are
upper bounds). Size class: **S** ≈ one note + one builder share, **M** ≈ a note and a builder slice with a
2 KB handler or a cross-cutting dependency, **L** = a subsystem. `Written by` = the reserved §2.N / Q.

| Name | Placements (levels) | Handler VA, span ≤ | Class | Docs card → section | Builder card |
|---|---|---|:-:|---|---|
| Kippfelsen | 11 (1.0 ×9, 1.1 ×2) | `0x431470`, 896 | S (read by LV-03: a tilting platform, 7 falling + 4 rocking, `0x413510` hook only) | LV-03 → §2.54 / Q107 | LV-04 |
| Tumble | 3 (1.0, 1.1) | `0x432950`, 720 | **M** (LV-03: logic S; its draw is the 3-D quad primitive below) | LV-03 → §2.54 | built (LV-04 logic; drawn since t_a4c74595, §2.54.l) |
| Turm | 3 (1.0) | `0x432620`, 816 | **M** (LV-03: no update at all; draw as Tumble) | LV-03 → §2.54 | built (LV-04 logic; drawn since t_a4c74595, §2.54.l) |
| **3-D quad primitive** (`0x4326D0` → `0x40B9D0` → `0x404FF0`, Direct3D camera) | used by Turm, Tumble, Bridge (2.0, 2.1, 4.0), Clock (2.0) and the `Hang`, `Flue`, `Bret` handlers (Pinball area, 5.1) | `0x40B9D0`–`0x40C263`, `0x404FF0`–`0x4053E3` | **M-L** (found by LV-03: the engine has no textured-quad draw; **read by LV-03b**: a fixed perspective camera, affine nearest-neighbour textured triangles with back-face culling and a z buffer among the quads, hooked into the depth-bucket loop — a small software rasteriser, §2.65.f) | LV-03b (t_667ed1aa) → §2.65 / Q118 | built (`engine/quad.py`; `Bridge` §2.69, `Turm`, `Tumble`, `Clock` §2.54.l) |
| Boot | 5 (1.0) | `0x432180`, 720 | S (read by LV-05: a tilting platform that sinks for good once stood on, cork + droplets) | LV-05 → §2.55 / Q108 | built (LV-06) |
| Tonnetje | 6 (1.0, 1.1, 3.1) | `0x426A10`, 1,616 | **M** (read by LV-05: ground + water state, speed cap, side push; the rider arithmetic is Q108 a) | LV-05 → §2.55 | built (LV-06) |
| Blowfish | 3 (1.0, 1.1, 3.2) | `0x425FB0`, 464 | S (read by LV-05: a harmful follower, class 3, chase integrated twice) | LV-05 → §2.55 | built (LV-06) |
| Swing | 14 (1.1, 1.2, 4.0) | `0x425780`, 2,096 | M (read: a pendulum platform; 11 self-swinging, 3 hero-driven in 4.0) | LV-07 → §2.56 / Q109 | LV-08 |
| Spikes | 70 (1.2, 3.0, 3.1, 3.2) | `0x427060`, 64 | S (read: a hit box on the hurt path; **hurts a spinning hero too**, `0x200000`) | LV-07 → §2.56 | LV-08 |
| Flower | 28 (1.2, 2.1, 4.0) | `0x424F30`, 2,128 | M (read: the largest of the three; 3 frail placements in 1.2; LV-08 builds the shared vine helper) | LV-07 → §2.56 | LV-09 |
| Bridge | 23 (2.0, 2.1, 4.0) | `0x432C20`, 1,712 | **L** (read by LV-12, §2.57: a plane portal, 125-update crossing, drawn as a 3-D arched footbridge; the cost is the second collision plane, the §2.65 quads and the transition blit, not the handler) | LV-12 → §2.57 / Q110 | LV-13 |
| Barrel | 44 playfield (2.0, 3.0, 3.1, 3.2, 5.0) + 16 in 2.0's plane 1 and 2.1's rooms | `0x42DFE0`, 464 | **S-M** (read by LV-12: a `Henchlemming`-like walker that hops and **explodes** 80 ticks after the hero comes near; not a prop) | LV-12 → §2.57 | built (LV-14a) |
| Boulders | 2 playfield + 2 in 2.0's plane 1 = 4 (2.0) | `0x428AB0`, 1,568 | **M** (read by LV-12: a warning sign and a spawner of showers of three bouncing rocks that hurt by their centre point) | LV-12 → §2.57 | built (LV-14b) |
| Clock | 1 (2.0) | `0x4337E0`, 464 | S (read by LV-15: **a static 3-D column**, 32 quads, update a bare `ret`, no hit, no sound; drawn with the §2.65 quad primitive) | LV-15 → §2.58 / Q111 | built (LV-16; drawn since t_a4c74595, §2.54.l) |
| Zoom Colors | 3 (2.0, 2.1, 4.0) | `0x427640`, 48 | S (read by LV-15: **three stores no instruction reads**; a census role, no effect) | LV-15 → §2.58 | built (LV-16) |
| ScrollMap (variants) | 3 + backdrop line of most levels | `0x42B670`, 2,160 (§2.11.b documented) | S (read by LV-15: the variant rule is **already built by LV-19**; the three VILLAGE ones are no-ops on the hero's plane; one invisible difference (plane 16 of 1.0–1.2, 3.2) and a stale report line remain) | LV-15 → §2.58 | built (LV-16: the rule drops every unmatched keyed placement; 4 planes change, no frame does) |
| Pole | 10 (3.0, 3.1) | `0x434020`, 39 bytes (read by LV-18: **scenery**, a clip and a no-op update; no hero interaction) | S (a static draw) | LV-18 → §2.59 / Q112 | LV-19 |
| Tall-level camera, pit and backdrop rules | 3.0, 3.1, 4.0, 5.0 | §2.11.f, §2.10.d | S (read by LV-18: the camera and the pit need **no code** at any height; the one change is the **keyed `ScrollMap`** of 3.0, 3.1, 5.0, §2.59.f) | LV-18 → §2.59 | LV-19 |
| Weapon selection 0 (`p1` = 5 pots) | 14 pots (3.0 ×8, 3.1 ×5, 4.0 ×1) | **read by LV-20**: a stretching hook (up / side), pulls the hero to `Mega platform` / `Pole` anchors; the count falls at the latch (§2.60) | M | LV-20 → §2.60 / Q113 | LV-21 |
| Magic box | 32 (3.2 ×8, 5.0 ×24) | `0x4221C0`, 1,408 | M | LV-22 → §2.61 / Q114 | LV-23 |
| Bubble | 4 (3.2) | `0x421CA0`, 1,312 | S-M | LV-22 → §2.61; **built in LV-24** (`engine/risingbubble.py`) | LV-24 |
| Lock | 1 (5.1) | `0x41A3D0`, 128 | S | LV-27 → §2.62 / Q115 | LV-30 |
| ForceScrolling | 1 (5.1) | `0x41C270`, 448 (§2.11.f) | S | LV-27 → §2.62 | LV-30 |
| Pinball | 1 (5.1) | `0x41E190`, 1,440 (5.1's placement is never spawned and **5.1's Airship builds no ball either** — its step table never selects the ball form, §2.63.d (LV-28); only HAUNTED/WEST do) | S-M | LV-27 → §2.62 | LV-30 |
| EndSpikes, Obstacle | 1 + 1 (5.1) | none; inert placements (flag `0x2000`), created by the Airship by name (§2.62.e, LV-27) | S (read) | LV-27 → §2.62 | LV-30 |
| **Airship** | 1 (5.1) | `0x41A450`, **7,712** (**read in full by LV-28**: two forms in 5.1, `BOSS` and `BIG`, alternating; §2.63) | **L** | LV-28, LV-29 → §2.63 / Q116, §2.64 / Q117 | LV-31, LV-32 |
| Level sequencing across sections, world switch, 2.1 end | — | §2.10.a-b, §2.38 | M | LV-01 → §2.53 / Q106 | LV-02 |
| VILLAGE loaders (existing roles with the second bank) | 2.0, 2.1, 4.0 | — | M | — (measured) | LV-11 |

**Weapons [M].** `Pots` contents by `p1` in the target: `p1` = 0 (helmet) in every level except 1.1 and 5.1;
coins (negative) in 1.1, 2.0, 3.2, 4.0, 5.0; `UP` (`p1` = 1) in 3.1, 3.2, 5.0; **`p1` = 3** (selection 4,
`BUI1`, **already built**) in 1.1, 1.2, 3.0 (3 pots); **`p1` = 5** (selection 0, a stretching hook (§2.60), pickup and
HUD already work, **use read by LV-20, §2.60**) in 3.0 (8), 3.1 (5), 4.0 (1) = **14 pots**. No other weapon `p1` occurs
in 1.0-5.1. So the milestone needs **one** new weapon (LV-20/LV-21), not four.

**Already modelled and now exercised by new levels (no card, only verification):** `Water` (1.0, 1.1,
3.2), `Loose tree` (1.0, 5.0), `Seesaw tree` (1.0, 1.1), `Mega platform` (3.0 ×15, 3.1 ×3, 4.0 ×5),
`Vissekop` (3.2 ×2), `Finish` (1.2, 3.2, 4.0), `Exit` (1.0, 1.1, 2.0, 3.0, 3.1, 5.0), `Ballon` (4.0),
`Foreground`, playfield `Parallax` (5.0, 5.1), `Henchlemming`, `Thief`, `Ufos`, `Beestjes`,
`Generator`, `Pots`, `Moneybag`, `Revive`, `Jumppad`, `Rope`, `Lorock`. Their behaviour in the new
levels has **not** been pinned by a test (roadmap 50 U5), which is why each section ends with a
verification slice.

**Probably playable already [H on "probably"]:** all 11 levels *run* (900 ticks, exit 0); with 39 % of
their placements missing none is *modelled*. The nearest to done after the unmodelled names are
**1.1** (9 missing, 5 names, all shared with 1.0/1.2) and **2.1** (5 missing, 4 names, tiny), the
cheapest by count; the cheapest by *chain position* is 1.0 (LV-06), see [§13](#13-maintainer-decisions-and-their-defaults) Q-L2.

## 4. Transitions: what ends a level, what ends a section

| Level | Ends with | Hands over to | Engine today |
|---|---|---|---|
| 1.0, 1.1 | `Exit` (§2.10.b, walk-in §2.38) | next sub-level | wired within a section since S0-02 |
| 1.2, 3.2, 4.0 | `Finish` lift (banner kind 4: +1 to the story section, return to `MAP`) | **next section's sub-level 0** | `Finish` modelled; **crossing a section is not** (`LevelCursor` stays in one section) → LV-02 |
| 2.0, 3.0, 3.1, 5.0 | `Exit` | next sub-level (2.0 → 2.1, 3.0 → 3.1, 3.1 → 3.2, 5.0 → 5.1) | as above |
| 2.1 | `Finish` lift in plane 10 (§2.53.f), reached by `Bridge` portals | **section 3 (3.0)** [V, §2.53.b] | `Finish` and the section arithmetic modelled; the `Bridge` portal is not (LV-13) |
| 5.1 | **neither**: the `Airship`'s **second hit** → banner kind 6 (`WORLDEND` jingle) 60 ticks later → dissolve; ≈ 304 ticks after the hit (§2.64.d) | story section 6 (HAUNTED, out of scope): the original goes through the `MAP`; **no ending or credits in this path** | the End-of-demo stand-in replaces the selector call; the fight is LV-31/LV-32 (§2.64.g) |

Without the map the lift of 1.2, 3.2 and 4.0 hands over to the next section directly (decision Q-L7);
the original goes through the map every time. After 5.1 the session ends with the existing *End of
demo* dialog. Until the milestone is finished, a single constant (`MODELLED_THROUGH`, LV-02) decides
where that dialog appears, so the **default `play` stays what 0.6.0 is** and each section's
verification slice moves it forward; a hidden `play --modelled-through S.M` lets the maintainer play
work-in-progress levels continuously.

## 5. Flow without the map, music, entry, widescreen

| Item | Today | Milestone |
|---|---|---|
| Section hand-over | not built | LV-01 (§2.53) read it: nothing is written by the MAP round trip, so every carried row of §2.38.f crosses; the first level of a section is the **trapdoor** entry; the loader has no world switch (one `load_level` for all); LV-02 builds it |
| Music | `play --section` already plays each level's cue; transitions exercised only 0.1 → 0.2 | per level: 1.0/1.1/4.0/2.1 `MEDI2`, 1.2/3.2/5.0 `MEDI3`, 2.0 `MEDI1`, 3.0/3.1 `AMAZON2` (the first non-`MEDI` cue), 5.1 `EOL2`; same-cue no-restart (1.0 → 1.1, 3.0 → 3.1); jingles at section ends per §2.34.f; **no new tracks are built, nothing is composed**; each verification slice lists the cue per level in the checklist (decision Q-L6) |
| HUD | L1's HUD with the weapon icon/count | unchanged; VILLAGE HUD per §2.53 |
| Entry | trapdoor on 0.0, walk-in after an `Exit` | per §2.53 for a new section's first level |
| Widescreen (`state.view_w` = 426) | levels 0.0-0.2 | every new level is run at 320 and 426; tall levels have a vertical camera (LV-19); `ForceScrolling` of 5.1 must work at both widths (LV-30) [H on feasibility] |
| Other | — | the `Lorock` text box and the pickups are as in section 0; no save, no password |

## 6. Acceptance list

The maintainer can check each line by hand. Lines marked `*` are proven by a test where that is cheap;
the verification slices ([§9](#9-card-rules-and-verification-slices)) say "not proven" for the rest. The
numbering continues the style of roadmap 53 §6 (A1…A17) with a **B** prefix.

- **B1\*** `play --modelled-through 5.1` starts at 0.0 and flows 0.0 → 0.1 → 0.2 → **1.0** → 1.1 → 1.2 → 2.0 → 2.1 → 3.0 → 3.1 → 3.2 → 4.0 → 5.0 → 5.1 → the End-of-demo dialog; the default `play` flows as far as `MODELLED_THROUGH` and ends in the same dialog.
- **B2** Lives, coins, helmet/spare helmet and weapon charges carry over `Exit`s *and* section hand-overs as §2.53 says; a lost life rebuilds only the current level.
- **B3\*** Census `missing == 0` for **all 14 levels 0.0-5.1** (realgame census test, expected counts from the committed CSV).
- **B4\*** Every level runs 900 ticks headless, exit clean, frame time per level reported (`scripts/bench_play.py`), inside the 16.7 ms budget on the sandbox.
- **B5** Section 1: Kippfelsen, Tumble, Turm, Boot, Tonnetje, Blowfish, Swing, Flower, Spikes behave as §2.54-§2.56 (stand/carry/hurt/kill, motion, sounds); 1.0, 1.1, 1.2 can be finished by hand.
- **B6** Section 2: Bridge, Barrel, Boulders, Clock, Zoom Colors and the ScrollMap variants behave as §2.57-§2.58; 2.0 and 2.1 can be finished by hand and 2.1 ends the way §2.53 says.
- **B7** Tall levels 3.0, 3.1, 4.0, 5.0: the camera follows up and down, the bottom/pit rule and the backdrop scroll are as §2.59 says, **Pole** works; 3.0 and 3.1 can be climbed to their `Exit`s.
- **B8\*** The weapon of the `p1` = 5 pots (selection 0) is granted, shown in the wheel and HUD, used and ended as §2.60 says; the hero is unchanged without it (golden).
- **B9** Magic box and Bubble behave as §2.61; 3.2 can be finished by hand with its `Finish` lift.
- **B10** 4.0 and 5.0 play end to end with every placement behaving as in the earlier sections; 4.0's lift hands over to section 5.
- **B11** 5.1: Lock, ForceScrolling, Pinball, EndSpikes, Obstacle and the **Airship** behave as §2.62-§2.64; the fight can be won by hand; the end of 5.1 shows the End-of-demo dialog (the stand-in).
- **B12** Each level plays its cue; no restart where the cue repeats; the jingles at section ends as §2.34.f.
- **B13\*** Every new object family draws all layers of every pose through its own chunk's palette slot, mirrored copies correct (asymmetric synthetic tests).
- **B14\*** Default and `--authentic` output of 0.0-0.2 at 320 byte-identical to 0.6.0, except where §2.58 shows the original differs (called out in that PR).
- **B15** Widescreen: each new level runs at `view_w` = 426 without a seam, a wrong camera or a broken forced scroll.
- **B16** `docs/levels-playtest.md` exists with one line per item per level (no game text); `README.md` states exactly what plays and never plans.

## 7. How the maintainer verifies

- **One hand-play report per section verification slice** (decision Q-L8): LV-10, LV-17, LV-25, LV-26,
  LV-33, plus an optional first look at **1.0 after LV-06** (the first fully modelled new level) and at
  the work-in-progress flow after LV-02. Per level he walks start → end and ticks the lines of B1-B16
  that the slice touched.
- **The solver is not promised.** The section 0 verification found no route for any of 0.0, 0.1, 0.2
  ([`53` §13](53-section-0-milestone.md#13-verification-s0-14)); the verification slices run it and
  report "not proven" where it finds nothing; the chain tests *teleport* the hero to each exit
  ("glue only") and say so.
- **Defects** he reports are debug-first fix cards, one per report, never pre-created (process rule).

## 8. The chain

Strictly serial: every card has the previous one as its parent, every card but the first is created
`blocked` and the coordinator unblocks it after the predecessor's PR is merged. All 33 cards are
pinned to Claude (no fallback; at a plan limit the card parks). **12 docs cards (assignee
`specialist`, justified by *binary/format reverse-engineering*: new object handlers read from machine
code) and 21 builder cards (5 of them verification slices).** A docs card covers at most three
behaviours and reserves its own §2.N and Q numbers; two docs cards are parent-linked so they never
collide. Reserved numbers were checked on `origin/main` (last `file-formats.md` section **§2.52**, last
question **Q105**) and in the open PRs (#261 touches neither file): **§2.53-§2.64, Q106-Q117**.

| # | Card | Kind | Deliverable | Reserves | Maintainer can play after merge |
|---|---|---|---|---|---|
| LV-01 | t_765c1abc | specialist, docs | Finish → next section without the map, world switch, what ends 2.1 | §2.53, Q106 | — |
| LV-02 | t_d6cb97eb | builder | sections chain, `--modelled-through`, `MODELLED_THROUGH` | — | **0.2 → 1.0 (…) with `--modelled-through`; every level playable with objects missing** |
| LV-03 | t_695f6234 | specialist, docs | Kippfelsen, Tumble, Turm | §2.54, Q107 | — |
| LV-03b | t_667ed1aa | specialist, docs | the 3-D quad primitive under Direct3D (camera, states, software formula) — proposed by LV-03, approved later, so it takes the next free pair after the reserved range | §2.65, Q118 | — |
| LV-04 | t_54a25097 | builder | those three | — | 1.0 (14 of 23 missing placements gone) |
| LV-05 | t_d472e728 | specialist, docs | Boot, Tonnetje, Blowfish | §2.55, Q108 | — |
| LV-06 | t_289e0016 | builder | those three | — | **1.0 fully modelled — the first new level** |
| LV-07 | t_a359036f | specialist, docs | Swing, Flower, Spikes | §2.56, Q109 | — |
| LV-08 | t_3e06e2ef | builder | Swing, Spikes | — | **1.1 fully modelled** |
| LV-09 | t_bd6a5e27 | builder | Flower | — | **1.2 fully modelled; section 1 ends into section 2 (with the flag)** |
| LV-10 | t_8f6d86d3 | builder, verify | section 1: smoke, census, checklist, README, `MODELLED_THROUGH` = 1.2 | — | **default `play` goes 0.0 → 1.2** |
| LV-11 | t_725a1b75 | builder | VILLAGE loaders (existing roles right in 2.0, 2.1, 4.0) | — | 2.0/2.1 look right (objects still missing) |
| LV-12 | t_420225f0 | specialist, docs | Barrel, Bridge, Boulders | §2.57, Q110 | — |
| LV-13a | t_2572770e | specialist | Planes in the engine: collision, entities, camera, census per hero plane | — | none visible (no switch in play yet) |
| LV-13 | t_a8643bee | builder | Bridge | — | bridges in 2.0, 4.0 |
| LV-14a | t_73212319 | specialist | Barrel (split from LV-14) | — | barrels in 2.0, 3.x, 5.0 |
| LV-14b | t_a33a6c0b | builder | Boulders (split from LV-14) | LV-14a | rock showers in 2.0 |
| LV-15 | t_9c6e5bba | specialist, docs | Clock, Zoom Colors, ScrollMap variant key | §2.58, Q111 | — |
| LV-16 | t_d725904d | builder | those three + the end of 2.1 | — | **2.0 and 2.1 fully modelled** |
| LV-17 | t_47fcec78 | builder, verify | section 2 | — | **default `play` goes 0.0 → 2.1** |
| LV-18 | t_0a65d49b | specialist, docs | Pole, tall camera, pit/backdrop rules | §2.59, Q112 | — |
| LV-19 | t_d3321a1e | builder | those | — | **3.0 and 3.1 climbable** (weapon use, Magic box still absent) |
| LV-20 | t_214f812e | specialist, docs | weapon selection 0 (the stretching hook) | §2.60, Q113 | — |
| LV-21 | t_9e386a76 | builder | that weapon | — | **the weapon works** (3.0, 3.1, 4.0) |
| LV-22 | t_91e09b33 | specialist, docs | Magic box, Bubble | §2.61, Q114 | — |
| LV-23 | t_529350d0 | builder | Magic box | — | Magic boxes in 3.2, 5.0 |
| LV-24 | t_bccf1b57 | builder | Bubble | — | **3.2 fully modelled; 3.0-3.2 whole** |
| LV-25 | t_94c7c560 | builder, verify | section 3 | — | **default `play` goes 0.0 → 3.2** |
| LV-26 | t_ea3438e3 | builder, verify | 4.0 and 5.0 (no new object expected) | — | **4.0 and 5.0 verified; `play` goes 0.0 → 5.0** |
| LV-27 | t_14b2fe0d | specialist, docs | Lock, ForceScrolling, Pinball (+ EndSpikes/Obstacle roles) | §2.62, Q115 | — |
| LV-28 | t_4133e5af | specialist, docs | Airship, part 1 | §2.63, Q116 | — |
| LV-29 | t_76f9c616 | specialist, docs | Airship, part 2: damage, defeat, end of 5.1, what follows | §2.64, Q117 | — |
| LV-30 | t_906ab6e7 | builder | 5.1's props: `Lock`, `ForceScrolling`, `Pinball` swing, `EndSpikes`/`Obstacle` query side (`engine/finale.py`) | §2.62.j, Q119 | 5.1's props (census: only the Airship missing) |
| LV-31 | t_fec2cf65 | builder | Airship, part 1 | — | 5.1 up to the fight |
| LV-32 | t_65fe9c82 | builder | Airship, part 2, end of 5.1, End of demo | — | **the whole range plays; the Airship can be beaten** |
| LV-33 | t_eecfc13e | builder, verify + closing | whole range census/smoke, checklist, README, synthesis | — | the milestone |

**First level the maintainer can play: with LV-02** (the work-in-progress flow `0.2 → 1.0` with
`--modelled-through`; today `play --section 1 --sublevel 0` already runs but 23 of 43 placements are
missing); **the first *modelled* new level: 1.0 at LV-06**, the sixth card; the first section: LV-10.
The docs cards ahead of a builder can run beside it (they only touch `docs/` with reserved numbers)
but are kept in the chain by default; decision Q-L9.

A card created by mistake while building this chain (t_a4460cf1, empty body, wrong parent) is **not**
part of the chain: it is `blocked` with a "DO NOT RUN" comment and should be archived.

## 9. Card rules and verification slices

Every card body carries the rules of the previous milestones: ground truth (`minimalise guessing`,
`[H]` for the unread); no game bytes, frames, pixels, text or hashes in the repo, PR or CI (everything
read at run time from `$LOMAX_GAME_DIR`, tests use synthetic fixtures, pictures for the maintainer only
to `/home/nwah/Development/RetroLab/artifacts/levels-0.3-5.1/` outside Git); signed commit, merge
commit never rebase, no force-push, no push to `main`; one `changelog.d/<id>.<category>.md` fragment
(bold lead sentence, no `- `, no trailing card id), never `CHANGELOG.md`; **no version bump, tag or
release**; default and `--authentic` output byte-identical unless the original differs;
asymmetric-fixture tests for palette slots and mirror flags; the PR states what could not be verified
(tkinter may be absent in the sandbox; Xvfb `:98`, `SDL_AUDIODRIVER=dummy` for real-game runs).
**Workflow:** builder and specialist cards finish with `kanban_request_review` (no reviewer argument,
never `kanban_complete`) and sit in Review; the cron-made reviewer card is the only review
(reviewer-lite); the coordinator completes the card after the merge. Each builder card opens with a
START-UP CHECK (predecessor's PR merged, else block with "PR #N not merged yet").

**Verification slices** (LV-10, LV-17, LV-25, LV-26, LV-33, modelled on S0-14): `slice` 900 ticks per
level with frame time; census `missing == 0` per level as an opt-in realgame test; a chain test with
the hero teleported at each exit ("glue only"); a block of `docs/levels-playtest.md` (new; created by
LV-10); the README line; `MODELLED_THROUGH` moved; a "Verification" section appended to this page
(the table of §6 with *proven / not proven / maintainer check*). They add no engine behaviour; a check
that forces a fix lists it in the PR.

## 10. Pacing per weekly-limit window

**Inputs [M].** The section 0 milestone: plan merged 2026-12-14, the last chain card (S0-14)
merged 2026-12-21, i.e. **20 chain cards plus the fix rounds (Q101-Q105 record five rounds of playtest differences) in 8 calendar
days**, in a period that also merged the 120 fps, widescreen and upscaling work (67 pull requests in
all on `main` in those days). Roadmap 50 §7.3 prices a weekly-limit window at 2.5-6 working days;
roadmap 53 predicted 4-6 windows for 20 cards and the git-observed pace was the fast end. The number of
plan-limit stops was **not** recorded, so a window count below is a **[H]**.

| Window | Cards | What lands (playable) |
|---|---|---|
| 1 | LV-01 … LV-10 (10: 4 docs, 6 builder) | after LV-02 the flow; **after LV-06 level 1.0**; after LV-10 section 1 |
| 2 | LV-11 … LV-19 (9: 3 docs, 6 builder) | section 2 whole (LV-17); the tall levels 3.0/3.1 climbable (LV-19) |
| 3 | LV-20 … LV-26 (7: 2 docs, 5 builder) | the weapon, Magic box, Bubble, section 3 (LV-25), 4.0 and 5.0 (LV-26) |
| 4 | LV-27 … LV-33 (7: 3 docs) | 5.1 and the closing verification |
| 5 (only if a limit or a fix round stalls) | fix cards | maintainer-reported defects |

**So about 4 windows for the chain** if the section 0 pace holds (about 1.6× its 20 cards), **3 at the
git-observed best, up to 6-7 at the token-audit pace** [H]; plus 8-15 fix cards (15 % of PRs had a fix
round, roadmap 50 §7.1; the tall levels and 5.1 are new kinds of behaviour, so the upper end is likelier).
The windows are bounded by the *specialist* disassembly cards (12 of 33), which read machine code and
cost more per card than the builders [H]. A card that parks at a plan limit waits for the window;
nothing is reassigned. The hand-play reports of §7 (one per verification slice) fall at the end of
each window.

## 11. Risks and the largest uncertainties

| # | Risk | Why | Mitigation |
|---|---|---|---|
| **R1** | **The Airship (5.1) is bigger than two docs and two builder cards** | the biggest unread handler (≤ 7,712 bytes, four times a typical one; roadmap 50 U3 priced 3-4 + 3-5 cards); 5.1 has no `Exit`/`Finish`, so its end is unread; the "boss" reading of `EOL2` is [H] | **LV-28 read the whole handler** (§2.63): in 5.1 it is a sequencer of two forms (a bomber and a crushing hull), two reading cards suffice, §2.64 holds the damage/defeat region; LV-28/LV-29 list what stays [H]; LV-31/LV-32 hand back `needs_input` with the part left and the lead adds a card; Q-L3 lets the maintainer stop at 5.0 and decide on the fight later; **largest single uncertainty: +3 to +8 cards, +1 window** |
| R2 | The four tall levels expose camera, pit and backdrop-scroll rules the engine only has for ≤ 704 px | 3.0 is 2112 px, 4.0 2928 px; roadmap 50 C4 | LV-18 compares the engine with the instructions with numbers before LV-19 builds; 0.0-2.1 goldens must stay identical |
| R3 | The VILLAGE art bank draws wrongly (2.0 draws 1 of 32, 2.1 1 of 10, 4.0 25 of 74) and the generalised draw tables break MEDIEVAL | roadmap 50 U5: tables were built from L1 | LV-11 first in section 2 with a census regression and goldens of 0.0-1.2 byte-identical |
| R4 | The platform family (Kippfelsen, Tumble, Turm, Boot, Tonnetje, Swing, Bridge, Barrel, Pole, Flower) is bigger than "S" | 2 KB handlers (Swing, Flower, Bridge); the hero-on-object hook (§2.39/§2.40) covers some of them only | docs cards cap at three behaviours; builders split (LV-08/09, LV-13/14) and hand back `needs_input` |
| R5 | ~~Magic box (32 placements, 24 in 5.0) is the least understood name; it may lead to the bonus section~~ **Closed by LV-22 (§2.61): it is a cannon the hero is fired from and never leads to the bonus section** | roadmap 50 §5.1 | no stand-in needed (Q-L4); bonus section 21 stays out |
| R6 | A level has no end the original shows (5.1; 2.1 was resolved by LV-01: its `Finish` is in plane 10, §2.53.f) | Q86 (5.1 half) — **closed by LV-29 (§2.64)** | the Airship's second hit ends 5.1; the End-of-demo stand-in replaces the original's `MAP` → section 6 |
| R7 | Hidden gaps in "modelled" roles (Water in 1.0, Thief, Henchlemming in VILLAGE) | behaviour is by name and was tested on section 0 only | one verification slice per section; census shows presence, not behaviour (U8), so hand-play reports drive fix cards |
| R8 | Plan limit stalls the chain | one shared Claude subscription | cards park; the UPS chain (UPS-5 open now) is independent but shares the plan |
| R9 | Stale roadmap numbers | roadmap 50's per-name table predates S0 | this page re-measured them (§3); `first-world-census.csv` placement counts stay valid, only the engine status column is stale |

## 12. Not in the milestone

The level-selection map (`MAP.WLD`, section 22) and anything only reachable from it; the title screen,
save/continue/password, the attract demos, the bonus section 21 (and the 50-lemming rule's reward);
`HAUNTED`, `WEST`, `ED` and sections 6-20; `MAIN.WLD`; new art, upscaling (roadmap 55) and filters;
composing or fixing music tracks beyond the cue per level; a release, tag or version bump (the
maintainer decides); any change to the default look that is not "the original differs".

*Later:* the map and auto-save ([`57`](57-map-and-autosave-milestone.md)), the bonus levels
([`58`](58-bonus-levels-milestone.md)) and the title screen ([`59`](59-title-screen.md)) were added by
their own plans.

## 13. Maintainer decisions and their defaults

Asked once, in one numbered comment on card t_638dc4bd; work proceeds on the defaults.

| # | Question | Default |
|---|---|---|
| Q-L1 | The target is **1.0 … 5.1** (11 levels), because there is no 0.3 | yes, 11 levels |
| Q-L2 | Order | play order (1.0 first), grouped so each section is playable; the cheaper level by count is 2.1 |
| Q-L3 | The Airship boss fight in scope, last | in scope, last (LV-27…LV-32); stopping at 5.0 is a cut the maintainer may order after LV-26 |
| Q-L4 | Magic box leading to the bonus section: bonus out; stand-in per LV-22 | out; **answered by LV-22 (§2.61): it does not lead there, no stand-in** |
| Q-L5 | Release after each section? | no release, no version bump, no tag; the maintainer decides; the verification slices end at "ready" points (after LV-10, LV-17, LV-25, LV-26, LV-33) |
| Q-L6 | Music per level | the cue per level as the section table says; no more music work now |
| Q-L7 | Flow without the map: after a `Finish` straight into the next section; End-of-demo dialog after 5.1 | yes |
| Q-L8 | Hand-play cadence | one report per verification slice (+ optional 1.0 after LV-06) |
| Q-L9 | Docs cards run ahead of builders on a second lane? | no: strictly serial |

## 14. Reproduce every number

Environment: `LOMAX_GAME_DIR` = the maintainer's install, read-only; names and integers only.

1. Level map: `python3 -m lomax_modern cdinfo --levels` (section, sub-level, plane, `Music` `p1`,
   fade). `ls "$LOMAX_GAME_DIR/WORLDS"` lists nine files: `BONUS`, `ED`, `HAUNTED`, `MAIN`, `MAP`,
   `MEDIEVAL`, `TITLE`, `VILLAGE`, `WEST` (`.WLD`).
2. Placement census per level: for each row of the committed CSV (`level`, `world`, `playfield_plane`,
   `backdrop_planes`) call `lomax_modern.engine.load_level(world_path, playfield=…, backdrop_planes=…)`
   and read `placement_report` (`total`, `drawn`, `hidden_count`, `missing`); the names of the missing
   placements are counted with `collections.Counter`. This is what `test_census_real.py` asserts for
   0.0-0.2.
3. Smoke: `python3 -m lomax_modern slice --section N --sublevel M --ticks 900 --skip-entry` with
   `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`; "run exit: clean" and the `result:` line.
4. Pots: the first parameter of each `Pots` placement (`entry.params[0]`), by level.
5. Next free numbers: `grep -n '^### 2\.' docs/file-formats.md | tail -3` (2.52) and the last `| Q`
   row of `docs/research/05-open-questions.md` (Q105) on `origin/main`; open PRs listed with the GitHub
   API (only #261).

## 15. Verification (section 1)

Run 2026-12-23 by LV-10 on `main` after PR #284 (LV-09), in the 1-CPU sandbox, against the
maintainer's install, read-only. Nothing was observed in a running `LOMAX.EXE`; the maintainer's
hand-play ([`../levels-playtest.md`](../levels-playtest.md)) is the real proof. No release, tag or
version bump. `MODELLED_THROUGH` is now `(1, 2)`: plain `play` flows 0.0 → … → 1.2 and the End-of-demo
dialog appears after the lift of 1.2. The only edits to existing code are that constant, the help
text of `--modelled-through`, and the tests that pinned the old default (`test_sections_chain.py`,
`test_lv09_chain.py`, `test_sections_chain_real.py`, `test_section0_verify_real.py`: now pinned to
0.2 with an explicit limit). No engine behaviour was added; no check forced a fix. A consequence:
`--modelled-through` now accepts only values from `1.2` up (its lower bound is the default).

**What was run.** `compileall` ok; `pytest -m "not realgame"`: see the PR for the final count;
`pytest -m realgame` (Xvfb `:98`, dummy audio) on the full suite: 264 passed, 1 failed (the section 0
chain test, which pinned the old default; fixed, re-run green). The new opt-in tests are in
`tests/integration/test_levels_section1_verify_real.py` (8 tests). `slice --section 1 --sublevel
{0,1,2} --ticks 900 --skip-entry` ran 900 frames, exit 0, "run exit: clean" on all three.

**Scripted witness.** `solve` (enemies on, 60 s limit) found **no route** on 1.0 (furthest grounded
x 1680 of 6400 px) nor on 1.1 (furthest x 926 of 4768 px); 1.2 ends with the `Finish` lift, which the
solver does not know, so it was not run. So **no input script walks any sub-level from `Start` to its
end**; the chain test teleports the hero.

**Frame time** (`scripts/bench_play.py`, 900 ticks, no pacing or audio, dummy SDL video, 1 CPU, ms per
frame of the whole frame; the engine tick alone is 0.28 mean). Section 0 re-measured in the same
session for reference (0.0: frame 5.93 mean, draw 4.26):

| Level | mean | p50 | p99 | max | fps equivalent |
|---|---:|---:|---:|---:|---:|
| 1.0 | 15.60 | 20.82 | 25.72 | 47.20 | 64.1 |
| 1.1 | 17.55 | 17.05 | 25.54 | 48.71 | 57.0 |
| 1.2 | 6.69 | 6.83 | 9.21 | 10.15 | 149.4 |
| 1.2 at 16:9 (426) | 8.61 | — | 12.18 | — | 116.1 |

**1.0 and 1.1 are not inside the 16.7 ms budget on this machine** (the draw phase is 13.9–15.9 ms
mean, against 4.3 for 0.0; p99 about 25 ms, so frames are dropped on a 60 Hz display). A profile of
400 frames of 1.0 puts the time in `blit_sprite_alpha` / `mix565` (per-pixel alpha blending), with
`_content_bbox` (once, at load, 3.2 s of the 5 s load) as the other hot spot. The cause is not
established beyond that profile (which object blends so much is not named); it is not fixed here
(no new behaviour). Recommend a performance card (debug-first) before the maintainer's hand-play of 1.0
and 1.1. The maintainer's machine is not measured here. Smoke detail: the default script (walk right,
jump every 45 ticks) is not a player; in 900 ticks `slice` lost two lives on each of 1.0, 1.1 and 1.2
and ran on to 900; the test run of 1.0 reached game over at tick 896. Both are clean exits.

| # | Item | Status | Evidence / what is left |
|---|---|---|---|
| B1\* | `play` flows 0.0 → … → 1.2 → End of demo; with `--modelled-through 5.1` on to 5.1 | **proven by test for the glue only** (0.2 lift → 1.0 → Exit → 1.1 → Exit → 1.2 → lift → end, hero teleported, default cursor); not proven for playing through; the sections beyond 1.2 are not built | `test_the_chain_0_2_to_1_2_by_teleport_ends_in_the_section_end`, `test_the_default_hands_over_to_1_0_since_lv10`; maintainer check |
| B2 | Carry-over over `Exit`s and the hand-over; a lost life rebuilds one level | hand-over carry **proven by test** (existing, `test_sections_chain_real`); not proven for a played run | maintainer check |
| B3\* | Census `missing == 0` | **proven for 1.0, 1.1, 1.2** (not yet for 2.0–5.1) | `test_census_has_no_missing_placement[1.0/1.1/1.2]` |
| B4\* | 900 ticks per level, clean, frame time | **900 ticks and clean: proven for 1.0–1.2**; **frame time: measured, 1.0 and 1.1 over the 16.7 ms budget** (see above) | `test_smoke_900_ticks_headless_ends_clean`, the `slice` runs, the table above |
| B5 | Section 1 families behave as §2.54–§2.56; 1.0, 1.1, 1.2 can be finished by hand | **not proven by script** (per-family tests exist, `test_kippfelsen*`, `test_boot*`, `test_swing*`, `test_flower*`); the solver found no route on 1.0 or 1.1; `Tumble`/`Turm` draw nothing | maintainer check; [H] items under Q109 |
| B6, B7, B9, B10, B11 | sections 2–5 | out of this slice | later slices |
| B8\* | weapon `p1` = 5 | out of this slice (no such pot in 1.0–1.2) | LV-17 and later |
| B12 | Cue per level, no restart where it repeats, jingles | not proven in a running game; cues taken from the section table (§2) | `test_music_levels` (unit); maintainer check |
| B13\* | Every layer through its own palette slot | existing synthetic tests re-run in the full suite, **not re-audited** here | maintainer check |
| B14\* | Default and `--authentic` of 0.0–0.2 byte-identical | **by construction** (only a constant, a help string and tests changed; the full realgame suite with its goldens passed); not re-measured byte for byte | maintainer check |
| B15 | Widescreen | only 1.2 benchmarked at 426 px (it runs, no seam checked); not proven | maintainer check |
| B16 | `docs/levels-playtest.md` and a README that states exactly what plays | **written**; whether they match the game is the hand-play | maintainer check |

## 16. Verification (section 3)

Run 2026-12-23 by LV-25 on `main` after PR #291 (LV-24), in the 1-CPU sandbox, against the
maintainer's install, read-only. Nothing was observed in a running `LOMAX.EXE`; the maintainer's
hand-play ([`../levels-playtest.md`](../levels-playtest.md), block *Section 3*) is the real proof. No
release, tag or version bump. **`MODELLED_THROUGH` stays `(1, 2)`** (coordinator decision, 2026-12-23,
replacing item (e) of the card): section 2 is not verified (LV-15, LV-16 and LV-17 have not run;
`Clock`, `ScrollMap` and `Zoom Colors` are unbuilt, `Boulders` is in the open PR #292), so raising it
would send plain `play` into section 2. The raise to 3.2 waits for LV-17. Section 3 is reached with
`play --section 3 --sublevel 0`; the `Exit` hops then run 3.0 → 3.1 → 3.2 and the lift of 3.2 ends the
session (a cap of 4.0 or more, `--modelled-through 4.0`, hands over to 4.0). No engine code was
changed and no check forced a fix; `main` of the engine is untouched. The README and the checklist
say this. The card text called selection 0 "the helicopter weapon"; §2.60 corrects that to a
grappling hook, and the checklist says hook.

**What was run.** `slice --section 3 --sublevel {0,1,2} --ticks 900 --skip-entry`: 900 frames,
exit 0, "run exit: clean" on all three; the default script (walk right, jump) is not a player: it
lost two lives on each (3.0 at ticks 153 and 528, 3.1 at 240 and 645, 3.2 at 198 and 607, mostly barrel
contact, in 3.2 a blowfish and then drowning), had one life left at tick 900 and reached no exit.
The new opt-in tests are in `tests/integration/test_levels_section3_verify_real.py` (15 tests, all
passed). Counts measured at run time: pots by `p1` (3.0: five helmets, one `p1` = 3, eight `p1` = 5;
3.1: five helmets, one `UP`, five `p1` = 5; 3.2: three helmets, two `UP`, one coin pot), so the plan's
"`p1` = 3 in 3.0 (3 pots)" in §3.2 meant one pot in each of 1.1, 1.2 and 3.0, not three in 3.0;
`Music` `p1` 16 (fade off) in 3.0, 16 (fade on) in 3.1, 3 in 3.2.

**Frame time** (`scripts/bench_play.py`, 900 ticks, no pacing or audio, dummy SDL video, 1 CPU, ms per
frame of the whole frame):

| Level | mean | p50 | p99 | max | fps equivalent |
|---|---:|---:|---:|---:|---:|
| 3.0 | 6.33 | 5.99 | 9.20 | 9.76 | 157.9 |
| 3.1 | 5.89 | 5.49 | 8.71 | 9.89 | 169.7 |
| 3.2 | 12.21 | 9.66 | 22.15 | 39.33 | 81.9 |
| 3.2 at 16:9 (426) | 15.13 | 11.07 | 29.27 | 39.59 | 66.1 |

3.0 and 3.1 are well inside the 16.7 ms budget; **3.2 is inside it on average but its p99 (22 ms) and max
(39 ms) are over it** (the draw phase is 10.3 ms mean, 37.7 max). The cause is not investigated here;
recommend a performance card (debug-first) if the maintainer sees stutter in 3.2. The maintainer's
machine is not measured.

| # | Item | Status | Evidence / what is left |
|---|---|---|---|
| B1\* | `play` flows 2.1 → 3.0 → 3.1 → 3.2 → section 4 | **proven by test for the glue only** (hero put in plane 10 under 2.1's lift, teleported into each `Exit` zone and under 3.2's lift; with a cap of 3.2 the run ends, with a cap of 4.0 it hands over to 4.0); not proven for playing through; **plain `play` does not reach it (cap 1.2)** | `test_the_chain_2_1_to_3_2_by_teleport_ends_in_the_section_end`, `test_the_chain_with_a_cap_of_4_0_hands_over_to_section_4`; maintainer check |
| B2 | carry-over over `Exit`s and the hand-over | existing tests only; not proven for a played run | maintainer check |
| B3\* | census `missing == 0` | **proven for 3.0, 3.1, 3.2** (112, 112, 96 placements) | `test_census_has_no_missing_placement[3.x]` |
| B4\* | 900 ticks, clean, frame time | **900 ticks and clean: proven for 3.0-3.2**; frame time **measured**: inside the budget on average, 3.2's p99 and max over it | `test_smoke_900_ticks_headless_ends_clean`, the `slice` and bench runs above |
| B7 | tall levels 3.0, 3.1: camera, pole, climbable to the `Exit` | camera rule and `Pole` exist (§2.59, `test_tall_levels_real.py`); **not proven that either level can be climbed** (no input script reaches an `Exit`) | maintainer check |
| B8\* | `p1` = 5 pots grant and use the hook | pot counts **proven by test** (3.0 ×8, 3.1 ×5); pickup and use exist (`test_hook_real.py`); use in a played level **not proven**; "hero unchanged without it (golden)" not re-run beyond the full suite | maintainer check |
| B9 | `Magic box`, `Bubble`; 3.2 can be finished | both exist (`test_magicbox_real.py`, `test_bubble_rising_real.py`); **not proven that 3.2 can be finished**; the lift hand-over is proven by teleport | maintainer check |
| B12 | cue per level | cue **numbers** proven (3.0, 3.1 `p1` 16 = AMAZON2, 3.2 `p1` 3 = MEDI3, fade on 3.1); nothing heard, restart-free hand-over not proven | `test_the_music_cue_per_level`; maintainer check |
| B13\* | palette slots | not re-audited | maintainer check |
| B14\* | default and `--authentic` of 0.0-1.2 byte-identical | **by construction**: only a test, docs, README and a changelog fragment were added; no source changed | maintainer check |
| B15 | widescreen | only 3.2 benchmarked at 426 px (it runs, no seam checked); tall levels not run at 426 | maintainer check |
| B16 | checklist and README match what runs | **written**; whether they match the game is the hand-play | maintainer check |
| B5, B6, B10, B11 | sections 1, 2, 4, 5 | out of this slice | LV-17, LV-26 |

## 17. Verification (section 2)

Run 2026-12-24 by LV-17 on `main` after PR #300 (LV-16), in the 1-CPU sandbox, against the
maintainer's install, read-only. Nothing was observed in a running `LOMAX.EXE`; the maintainer's
hand-play ([`../levels-playtest.md`](../levels-playtest.md), block *Section 2*) is the real proof. No
release, tag or version bump. **`MODELLED_THROUGH` is now `(2, 1)`**: plain `play` flows 0.0 → … →
1.2 → 2.0 → 2.1 and the End-of-demo dialog appears after the lift of 2.1 (`--modelled-through`
accepts values from `2.1` up; with `3.0` the lift hands over to 3.0). The only edits to existing
code are that constant and the help text of `--modelled-through`; the tests that pinned the old
default were moved (`test_lv09_chain.py`, `test_sections_chain.py`, `test_sections_chain_real.py`,
`test_levels_section1_verify_real.py` now pinned to a cap of 1.2, `test_levels_section3_verify_real.py`).
No engine behaviour was added and no check forced a fix. The default and `--authentic` output of
0.0–1.2 is unchanged by construction (the realgame suite with its goldens ran green; not re-measured byte
for byte beyond that).

**What was run.** `compileall` ok; `pytest -m "not realgame"` and `pytest -m realgame` (Xvfb `:98`,
dummy audio): see the PR for the final counts. The new opt-in tests are in
`tests/integration/test_levels_section2_verify_real.py` (10 tests). `slice --section 2 --sublevel
{0,1} --ticks 900 --skip-entry` ran 899 (2.0, game over at tick 898) and 900 (2.1) frames, exit 0,
"run exit: clean". The default script (walk right, jump) is not a player: in 2.0 it lost a life to
barrel contact at ticks 98, 448 and 798, always at the respawn point; in 2.1 at ticks 184, 530 and 890;
neither reached an exit. Two mutation checks: with `MODELLED_THROUGH = (1, 2)` the cap test and the
default-chain test fail.

**Scripted witness.** The chain test puts the hero under 1.2's lift, into 2.0's `Exit` zone and into
plane 10 under 2.1's lift (the nine chained rooms are skipped by `enter_plane`); no input script walks
2.0 or 2.1 from `Start` to the end, and `solve` was not run on them.

**Frame time** (`scripts/bench_play.py`, 900 ticks, no pacing or audio, dummy SDL video, 1 CPU, ms per
frame of the whole frame; measured with nothing else running):

| Level | mean | p50 | p99 | max | fps equivalent |
|---|---:|---:|---:|---:|---:|
| 2.0 | 6.16 | 5.96 | 9.30 | 9.77 | 162.4 |
| 2.1 | 12.83 | 13.62 | 18.05 | 18.87 | 77.9 |
| 2.0 at 16:9 (426) | 7.33 | 7.02 | 12.56 | 13.17 | 136.4 |
| 2.1 at 16:9 (426) | 15.55 | 15.77 | 21.90 | 23.30 | 64.3 |

2.0 is well inside the 16.7 ms budget. **2.1 is inside it on average but its p99 (18 ms) and max are
over it** (the draw phase is 11.3 ms mean; at 426 px the mean is 15.6 ms and p99 21.9 ms). The cause is
not investigated here; recommend a performance card (debug-first) if the maintainer sees stutter in
2.1. The maintainer's machine is not measured. (A first measurement taken while the realgame suite
shared the CPU gave larger, noisy numbers and was discarded.)

| # | Item | Status | Evidence / what is left |
|---|---|---|---|
| B1\* | `play` flows 1.2 → 2.0 → 2.1 → End of demo; with `--modelled-through 3.0` the lift hands over to 3.0 | **proven by test for the glue only** (hero teleported to 1.2's lift, 2.0's `Exit` zone and plane 10 under 2.1's lift; default cursor and cap 3.0); not proven for playing through | `test_the_default_chain_1_2_to_2_1_by_teleport_ends_in_the_end_of_demo`, `test_with_a_cap_of_3_0_the_lift_of_2_1_hands_over_to_section_3`, `test_the_chain_1_2_to_2_1_by_teleport_ends_in_the_end_of_demo`; maintainer check |
| B2 | carry-over over the hand-over and the `Exit`; a lost life rebuilds one level | existing tests only; not proven for a played run | maintainer check |
| B3\* | census `missing == 0` | **proven for 2.0 and 2.1** (32 and 10 placements, also on the hero planes of 2.1) | `test_census_has_no_missing_placement[2.0/2.1]` (both files) |
| B4\* | 900 ticks, clean, frame time | **900 ticks and clean: proven for 2.0 and 2.1**; frame time **measured**: 2.1's p99 and max over the budget (above) | `test_smoke_900_ticks_headless_ends_clean[0/1]`, the `slice` and bench runs |
| B5, B7, B9, B10, B11 | sections 1, 3, 4, 5 | out of this slice | other slices |
| B6 | `Bridge`, `Barrel`, `Boulders`, `Clock`, `Zoom Colors`, `ScrollMap` as §2.57–§2.58; 2.0 and 2.1 can be finished by hand; 2.1 ends as §2.53 says | per-family tests exist; **not proven that either level can be finished**; the 3-D footbridge (§2.69) and the `Clock` (§2.54.l) are drawn; the lift of 2.1 ending the session is proven by teleport only | maintainer check; Q107, Q110 |
| B8\* | weapon `p1` = 5 | out of this slice (no such pot in 2.0 or 2.1: `p1` values -5 ×2 and 0 ×2 in 2.0, 0 ×1 in 2.1, measured) | LV-26 |
| B12 | cue per level, no restart where it repeats, jingles | cue **numbers** proven (2.0 `p1` 1 = track 2 `MEDI1`, fade on exit; 2.1 `p1` 2 = track 3 `MEDI2`); nothing heard; MEDIEVAL → VILLAGE hand-over audio not proven | `test_the_music_cue_per_level`; maintainer check |
| B13\* | palette slots | existing tests re-run in the full suite, **not re-audited** (LV-11 audited the VILLAGE bank) | maintainer check |
| B14\* | default and `--authentic` of 0.0–1.2 byte-identical | **by construction** (a constant, a help string and tests); the full realgame suite with its goldens ran green | maintainer check |
| B15 | widescreen | 2.0 and 2.1 benchmarked at 426 px (they run; no seam checked) | maintainer check |

## 18. Verification (4.0 and 5.0)

Run 2026-12-24 by LV-26 on `main` after PR #303 (LV-17), in the 1-CPU sandbox, against the maintainer's
install, read-only. Nothing was observed in a running `LOMAX.EXE`; the maintainer's hand-play
([`../levels-playtest.md`](../levels-playtest.md), block *Sections 4 and 5*) is the real proof. No
release, tag or version bump. The census had nothing missing for either level, so no object was built
here: 4.0 has 74 placements (37 drawn, 37 hidden by design, 0 missing), 5.0 has 58 (5 drawn, 53 hidden,
0 missing). Section 2 was verified by LV-17 (section 17) and section 3 by LV-25; neither has been hand-played, and the default cap now passes through both.

**What changed in the engine (the only two fixes the checks forced).**

1. `MODELLED_THROUGH` is `(5, 0)` (item (f) of the card). The End-of-demo dialog now follows 5.0's
   `Exit`; `--modelled-through` accepts `5.0` and `5.1` only (its floor is the default cap).
2. `LevelCursor.has_next()` (the `Exit` hop inside a section) is now bounded by the default cap too,
   not only by an explicit `limit`. Without this, 5.0's `Exit` would have hopped to 5.1, whose `Airship`
   is unbuilt (LV-32), instead of ending the run. For sections 0-4 nothing changes (every hop there is at
   or below 5.0). A mutation check (back to the unbounded hop) fails the new unit test and the new
   default-cap chain test.

Updated tests that asserted the old default (LV-17's 2.1): `test_sections_chain.py`, `test_lv09_chain.py` (the floor
of `parse_modelled_through` is monkeypatched where a synthetic table needs 1.2), the section 1 and 3
verification tests, and `test_sections_chain_real.py` (`has_next_section` at 1.0 is now true).

**What was run.** `slice --section {4,5} --sublevel 0 --ticks 900 --skip-entry`: 900 frames, exit 0,
"run exit: clean" on both; the default script (walk right, jump) is not a player: 4.0 lost its three
lives at ticks 122, 482 and 842, 5.0 at ticks 138, 501 and 864 (barrel contact), neither reached its end.
The new opt-in tests are in `tests/integration/test_levels_section45_verify_real.py` (12 tests, all
passed). Counts measured at run time: pots by `p1` (4.0: three helmets, one six-coin, one four-coin, one
`p1` = 5; 5.0: two helmets, one `UP`, one five-coin); `Music` `p1` 2 (fade off) in 4.0, 3 (fade on) in
5.0.

**Frame time** (`scripts/bench_play.py`, 900 ticks, no pacing or audio, dummy SDL video, 1 CPU, ms per
frame of the whole frame; one run each):

| Level | mean | p50 | p99 | max | fps equivalent |
|---|---:|---:|---:|---:|---:|
| 4.0 | 7.26 | 6.85 | 10.38 | 11.23 | 137.8 |
| 4.0 at 16:9 (426) | 8.92 | - | 12.77 | - | 112.1 |
| 5.0 | 6.20 | 5.83 | 9.11 | 12.84 | 161.4 |
| 5.0 at 16:9 (426) | 7.34 | - | 11.45 | - | 136.3 |

Both are inside the 16.7 ms budget on this machine at 320 and at 426 px. The maintainer's machine is
not measured.

| # | Item | Status | Evidence / what is left |
|---|---|---|---|
| B1\* | `play` flows 3.2 → 4.0 → 5.0 → End of demo; with `--modelled-through 5.1` on to 5.1 | **proven by test for the glue only** (hero put under 3.2's and 4.0's lift, teleported into 5.0's `Exit` zone; default cap ends after 5.0, cap 5.1 hops to 5.1); not proven for playing through; sections 2 and 3 lie in front of it and were checked by their own cards | `test_the_chain_3_2_to_5_0_with_the_default_cap_ends_in_the_end_of_demo`, `test_the_chain_with_a_cap_of_5_1_hands_over_from_5_0_to_5_1`; maintainer check |
| B2 | carry-over and the hand-over | existing tests only; not proven for a played run | maintainer check |
| B3\* | census `missing == 0` | **proven for 4.0 and 5.0** (74 and 58 placements) | `test_census_has_no_missing_placement[4.0/5.0]` |
| B4\* | 900 ticks, clean, frame time | **900 ticks and clean: proven for 4.0 and 5.0** (the script loses its lives, see above); frame time **measured**, inside the budget | `test_smoke_900_ticks_headless_ends_clean`, the `slice` and bench runs above |
| B5, B6, B9 | Flower, Swing, Bridge, Ballon, Henchlemming, Mega platform, Magic box, Barrel behave as §2.54-§2.61 | per-family tests exist; **not proven in these two levels**; the 3-D footbridge of `Bridge` is not drawn (Q110); `Loose tree` is the one census row marked not tested; whether a `Bridge` crossing is needed in 4.0 is not proven | maintainer check |
| B7 | tall levels: camera, climbable to the lift and the `Exit` | camera rule exists (§2.59); **not proven that either level can be climbed** | maintainer check |
| B8\* | `p1` = 5 pot (one in 4.0) | pot count **proven by test**; use in 4.0 not proven | `test_the_pots_the_checklist_names`; maintainer check |
| B12 | cue per level | cue **numbers** proven (4.0 `p1` 2 = MEDI2, 5.0 `p1` 3 = MEDI3, fade on 5.0); nothing heard | `test_the_music_cue_per_level`; maintainer check |
| B13\* | palette slots | not re-audited | maintainer check |
| B14\* | default and `--authentic` of 0.0-3.2 byte-identical | **by construction** for the engine (the changed `has_next` only differs where a hop passes 5.0); the realgame suite with its goldens passed (see the PR) | maintainer check |
| B15 | widescreen | 4.0 and 5.0 benchmarked at 426 px (they run, no seam checked) | maintainer check |
| B16 | checklist and README match what runs | **written**; whether they match the game is the hand-play | maintainer check |

## 19. Verification (5.1 and the whole range)

Run 2026-12-24 by LV-33 on `main` after PR #307 (LV-32), in the sandbox (a shared host: the load average
was 2-3 while the frame times were taken), against the maintainer's install, read-only. Nothing was
observed in a running `LOMAX.EXE`; the maintainer's hand-play
([`../levels-playtest.md`](../levels-playtest.md), with the *Index of the levels* and the *5.1* block)
is the real proof. **No release, tag or version bump.** `MODELLED_THROUGH` is `(5, 1)` since LV-32 and is
not touched here. **No engine code was changed and no check forced a fix**; the card adds one opt-in
test file (`tests/integration/test_levels_range_verify_real.py`, 43 tests), the 5.1 block and the index
of `levels-playtest.md`, the README lines, a changelog fragment and this section. The default and
`--authentic` output of 0.0-5.0 is unchanged **by construction** (no file under `src/` changed); the
full realgame suite with its goldens was run (550 passed), the output was not re-measured byte for byte
beyond that.

### 19.1 What was run

- `compileall`, `pytest -m "not realgame"` and `pytest -m realgame` (Xvfb `:98`, `SDL_AUDIODRIVER=dummy`,
  `SDL_VIDEODRIVER=dummy`): `compileall` ok; `-m "not realgame"` **5215 passed, 1 skipped** (the
  launcher test: `tkinter` is not installed in the sandbox); `-m realgame` **550 passed** (15 min).
- The new opt-in file: **(a)** census `missing == 0` for **all 14 levels 0.0-5.1** (counts from
  `docs/research/data/first-world-census.csv`: total, drawn and hidden also equal the CSV);
  **(a)** `slice` 900 ticks per level through `run_slice` (14 tests); the cue and the pots of the 11
  levels of the index; **(b)** the whole chain 0.0 → … → 5.1 → End of demo with the default cursor.
- `scripts/bench_play.py --ticks 900` at 320 and at 16:9 (426) for all 14 levels, three passes;
  `solve --time-limit 60` on the six `Exit` levels of 1.0-5.0.

### 19.2 The chain (b): glue only

One test, `test_the_whole_range_0_0_to_5_1_by_teleport_ends_in_the_end_of_demo`: the default cursor (cap
5.1) from 0.0; **the hero is put into every `Exit` zone (0.0, 0.1, 1.0, 1.1, 2.0, 3.0, 3.1, 5.0) and under
every `Finish` lift (0.2, 1.2, 2.1, 3.2, 4.0), plane 10 of 2.1 is entered directly, and in 5.1 the
Airship's hit count is set to its last hit point with the returning bomb flagged** (the glue of
`test_airship_defeat_real`). It visits the 14 levels in order and ends at the End-of-demo hand-over
(`complete`, no game over) after **3,128 ticks**. Nothing in it is played. **Finding:** the same run with
that hit glue switched off (a mutation check) *still* ended 5.1: with the hero pinned at screen x 100
and unhurtable (that is glue too) the Airship's own bombs came back twice and it was defeated. A
separate test records this without the hit glue: the defeat came at tick **2,366** of 5.1 (hero pinned
at screen x 100; 2,206 at x 250 and 4,237 at x 40 in a manual re-run), 10 bombs made. That shows the
engine's fight logic can run to the defeat; **it does not show that a hero who can be hurt and has to
move can win by hand** (not proven).

### 19.3 Census and 900-tick smoke per level

All 14: `missing = 0`; `slice --section N --sublevel M --ticks 900 --skip-entry` (the CLI, with
its built-in script: walk right, jump) printed `run exit: clean` and exited 0 on all 14 (13 ran the
full 900 frames; 2.0 ended with a game over at tick 899). The opt-in test runs the same 900 ticks
through `run_slice` with its default script and asserts `clean_exit` and either 900 ticks or a game
over before tick 900 (it saw game overs at ticks 896 in 1.0, 834 in 2.0, 811 in 2.1, 870 in 3.0, 884 in
3.2, 808 in 4.0 and 840 in 5.0; the two scripts differ). The script is not a player: nothing here says
a level can be won.

| Level | Placements | drawn | hidden | missing | `slice --ticks 900 --skip-entry` |
|---|---:|---:|---:|---:|---|
| 0.0 | 52 | 40 | 12 | 0 | 900 frames |
| 0.1 | 74 | 50 | 24 | 0 | 900 frames |
| 0.2 | 105 | 64 | 41 | 0 | 900 frames |
| 1.0 | 43 | 12 | 31 | 0 | 900 frames |
| 1.1 | 34 | 16 | 18 | 0 | 900 frames |
| 1.2 | 108 | 71 | 37 | 0 | 900 frames |
| 2.0 | 32 | 11 | 21 | 0 | 899 frames, game over at tick 899 |
| 2.1 | 10 | 2 | 8 | 0 | 900 frames |
| 3.0 | 112 | 54 | 58 | 0 | 900 frames |
| 3.1 | 112 | 82 | 30 | 0 | 900 frames |
| 3.2 | 96 | 54 | 42 | 0 | 900 frames |
| 4.0 | 74 | 37 | 37 | 0 | 900 frames |
| 5.0 | 58 | 5 | 53 | 0 | 900 frames |
| 5.1 | 10 | 0 | 10 | 0 | 900 frames |

**Drawn, hidden and missing now vs at
the start of the milestone** (plan §3.1 for 1.0-5.1, measured on `726a83c`; 2.0, 2.1 and 4.0 again after
LV-11, §3.1 "LV-11 result"):

| Level | Placements | start: drawn / hidden / missing | after LV-11 (2.0, 2.1, 4.0 only) | now: drawn / hidden / missing |
|---|---:|---|---|---|
| 1.0 | 43 | 12 / 8 / 23 | | 12 / 31 / 0 |
| 1.1 | 34 | 16 / 9 / 9 | | 16 / 18 / 0 |
| 1.2 | 108 | 56 / 15 / 37 | | 71 / 37 / 0 |
| 2.0 | 32 | 11 / 18 / 3 | 1 / 10 / 21 | 11 / 21 / 0 |
| 2.1 | 10 | 2 / 6 / 2 | 1 / 6 / 3 | 2 / 8 / 0 |
| 3.0 | 112 | 54 / 58 / 0 | | 54 / 58 / 0 |
| 3.1 | 112 | 82 / 30 / 0 | | 82 / 30 / 0 |
| 3.2 | 96 | 54 / 42 / 0 | | 54 / 42 / 0 |
| 4.0 | 74 | 37 / 35 / 2 | 25 / 35 / 14 | 37 / 37 / 0 |
| 5.0 | 58 | 5 / 53 / 0 | | 5 / 53 / 0 |
| 5.1 | 10 | 0 / 4 / 6 | | 0 / 10 / 0 |
| **1.0-5.1** | **689** | **329 / 278 / 82** (sum of the rows) | | **344 / 345 / 0** |

[M] for the "now" column (`test_census_has_no_missing_placement_in_any_level`). **A correction to §3.1:**
the *Total* row there (241 / 179 / 269, "39 %") does not equal the sum of its own rows (329 / 278 / 82);
the rows add up to 689 and are used here, the Total row is left in place as the historical record and is
wrong. Per-name counts of the 24 names that were missing at the start are in §3.1, all 24 are built.

### 19.4 Frame time per level

`scripts/bench_play.py`, 900 ticks, no pacing or audio, dummy SDL video, ms per frame of the whole frame,
the sandbox of §19 (shared host; the maintainer's machine is not measured). Three passes; the table
gives the pass with the median mean per level and the spread of the three means, because single
passes on this host were noisy (single frames up to 40-75 ms in places that are 6-9 ms elsewhere).

| Level | mean | p50 | p99 | max | fps equiv. | means of the 3 passes | 16:9 (426) mean | p99 | max |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| 0.0 | 5.92 | 5.51 | 8.97 | 10.23 | 168.8 | 5.8 / 5.9 / 6.0 | 6.89 | 11.54 | 13.67 |
| 0.1 | 6.04 | 5.75 | 9.07 | 10.06 | 165.7 | 6.0 / 6.0 / 6.0 | 7.26 | 11.32 | 11.62 |
| 0.2 | 6.18 | 5.97 | 8.13 | 8.96 | 161.8 | 6.1 / 6.2 / 6.7 | 7.30 | 10.47 | 11.15 |
| 1.0 | 8.24 | 8.87 | 12.36 | 16.90 | 121.4 | 8.0 / 8.2 / 9.1 | 9.95 | 14.39 | 47.55 |
| 1.1 | 9.29 | 9.88 | 11.62 | 31.64 | 107.7 | 9.1 / 9.3 / 9.5 | 11.48 | 15.41 | 17.13 |
| 1.2 | 6.48 | 6.69 | 8.87 | 10.24 | 154.3 | 6.4 / 6.5 / 13.6 | 8.49 | 12.09 | 13.53 |
| 2.0 | 6.13 | 5.84 | 9.98 | 10.91 | 163.1 | 6.1 / 6.1 / 6.3 | 7.37 | 11.86 | 12.60 |
| 2.1 | 13.54 | 13.70 | 44.35 | 50.54 | 73.9 | 12.8 / 13.5 / 13.6 | 15.24 | 20.72 | 22.98 |
| 3.0 | 6.04 | 5.71 | 8.86 | 9.45 | 165.6 | 6.0 / 6.0 / 6.0 | 7.36 | 11.02 | 12.02 |
| 3.1 | 5.78 | 5.34 | 8.70 | 13.42 | 172.9 | 5.7 / 5.8 / 5.9 | 6.84 | 11.07 | 11.82 |
| 3.2 | 7.78 | 7.33 | 12.23 | 33.97 | 128.6 | 7.8 / 7.8 / 7.8 | 9.18 | 14.43 | 35.28 |
| 4.0 | 7.37 | 7.04 | 10.10 | 11.43 | 135.7 | 7.3 / 7.4 / 7.8 | 9.11 | 13.06 | 15.72 |
| 5.0 | 6.13 | 5.75 | 8.93 | 9.04 | 163.2 | 6.1 / 6.1 / 6.6 | 7.25 | 11.32 | 12.37 |
| 5.1 | 7.33 | 5.99 | 19.63 | 40.73 | 136.3 | 7.3 / 7.3 / 7.6 | 9.19 | 25.48 | 47.35 |

Reading it: **inside the 16.7 ms budget on average at 320 and at 426 px in all 14 levels**; the
slowest are 2.1 (13.5 ms mean, 15.2 at 426) and 1.1 (9.3). **Frames over the budget** (p99 above 16.7
ms) show in **2.1** (p99 44 ms in the median pass, 20.7 at 426) and **5.1** (p99 19.6 ms, max 41; 25.5
at 426); 3.2 has a max of 34 ms (p99 12.2). The cause is not investigated here (no profile was taken);
recommend a debug-first performance card for 2.1 and 5.1 only if the maintainer sees stutter there.
**1.0 and 1.1 are inside the budget now** (8.2 and 9.3 ms mean; section 1's first measurement, §15, was
15.6 and 17.6 ms: the blended-water speed-up that landed since is the likely cause, **not proven here**).
The numbers of the earlier slices (§15-§18) were each taken on a different day and load and are not
re-stated.

### 19.5 Scripted witness (the solver)

`python3 -m lomax_modern solve --section N --sublevel M --out FILE --time-limit 60` (enemies on, the
default 200,000-node limit never reached): the solver knows the `Exit` only, so it was run on the six
`Exit` levels of 1.0-5.0; **none found a route**. Reported as
**not proven**, which is *not* "no route exists": the 60 s limit stopped each search after only 218-424
nodes, because the planner is slow on this host.

| Level | Result | Furthest grounded x reached | Nodes expanded |
|---|---|---:|---:|
| 1.0 | no route found in 60 s | 1,680 of 6,400 px | 339 |
| 1.1 | no route found in 60 s | 926 of 4,768 px | 424 |
| 2.0 | no route found in 60 s | 377 of 4,880 px | 290 |
| 3.0 | no route found in 60 s | 504 px (a tall level: x is not the progress) | 218 |
| 3.1 | no route found in 60 s | 788 px (tall) | 286 |
| 5.0 | no route found in 60 s | 820 px (tall) | 329 |
| 0.0, 0.1 | not re-run; S0-14 found no route ([`53` §13](53-section-0-milestone.md#13-verification-s0-14)) | | |
| 0.2, 1.2, 2.1, 3.2, 4.0 | **not run: the solver knows no `Finish` lift** | | |
| 5.1 | **not run: no `Exit`** (the end is the Airship); see §19.2 | | |

So **no input script walks any level of the range from `Start` to its end**. The only things that carry
a run from level to level are the teleports of §19.2.

### 19.6 Acceptance lines B1-B16

`*` = the line the plan said a test can prove where that is cheap. "Proven by test" names the test
(file `tests/integration/test_levels_range_verify_real.py` unless another is named).

| # | Item | Status | Evidence / what is left |
|---|---|---|---|
| B1\* | `play --modelled-through 5.1` (now the default) flows 0.0 → … → 5.1 → End of demo | **proven by test for the glue only** (every exit teleported to, the Airship's last hit set); **not proven for playing through** | `test_the_whole_range_0_0_to_5_1_by_teleport_ends_in_the_end_of_demo`; the per-section chain tests of LV-10/17/25/26; maintainer check |
| B2 | lives, coins, helmet, weapon charges carry over `Exit`s and hand-overs; a lost life rebuilds one level | the hand-over carry has an existing test (`test_sections_chain_real`); **not proven for a played run**; the new chain test does not assert the carry | maintainer check |
| B3\* | census `missing == 0` for all 14 levels | **proven for all 14** (counts equal the CSV) | `test_census_has_no_missing_placement_in_any_level[0.0 … 5.1]` |
| B4\* | 900 ticks, exit clean, frame time per level | **900 ticks and clean exit: proven for all 14**; frame time **measured** (§19.4); the 16.7 ms budget is met on the sandbox on average in the levels marked below, not in all | `test_smoke_900_ticks_headless_ends_clean[0.0 … 5.1]`, the bench runs |
| B5 | section 1 families behave as §2.54-§2.56; 1.0-1.2 can be finished | per-family tests exist; **not proven that any can be finished** (solver: no route on 1.0, 1.1); `Tumble` and `Turm` are drawn since t_a4c74595; Q107, Q108, Q109 items open | maintainer check |
| B6 | section 2 families behave as §2.57-§2.58; 2.0 and 2.1 can be finished | per-family tests exist; **not proven that either can be finished** (solver: no route on 2.0); the 3-D footbridge (§2.69) and the `Clock` (§2.54.l) are drawn | maintainer check; Q110, Q111 |
| B7 | tall levels: camera, pit, backdrop scroll, `Pole`; 3.0 and 3.1 climbable to their `Exit`s | the camera rule and `Pole` exist (§2.59, `test_tall_levels_real.py`); **not proven that any tall level can be climbed** (solver: no route on 3.0, 3.1, 5.0) | maintainer check; Q112 |
| B8\* | the `p1` = 5 pot (hook) granted, shown, used, ended; hero unchanged without it | pot counts **proven** (3.0 ×8, 3.1 ×5, 4.0 ×1: `test_the_cue_and_the_pots_of_the_index`); pickup and use exist (`test_hook_real.py`); use in a played level **not proven**; "unchanged without it (golden)" is the full suite, not a new test | maintainer check; Q113 |
| B9 | `Magic box` and `Bubble`; 3.2 can be finished | both exist (`test_magicbox_real.py`, `test_bubble_rising_real.py`); **not proven that 3.2 can be finished** | maintainer check; Q114 |
| B10 | 4.0 and 5.0 play end to end; 4.0's lift hands over to section 5 | the hand-over is **proven by teleport** (LV-26 and §19.2); **not proven that either can be played to its end** | maintainer check |
| B11 | 5.1: `Lock`, `ForceScrolling`, `Pinball`, `EndSpikes`, `Obstacle` and the Airship behave as §2.62-§2.64; **the fight can be won by hand**; the end shows the End-of-demo dialog | the props and the defeat/end have tests (`test_finale_real.py`, `test_airship_real.py`, `test_airship_defeat_real.py`); the end shows the dialog **by teleport** and, without the hit glue, for a pinned unhurtable hero (§19.2); **"can be won by hand" is NOT proven**; the three smoke vents and the bomber's tilt are not drawn | maintainer check; Q115-Q117, Q119 |
| B12 | each level plays its cue; no restart where it repeats; jingles at section ends | the cue **numbers** (`p1`, fade) of all 11 levels are **proven by test**; nothing was heard; the repeats (1.0 → 1.1, 3.0 → 3.1) and the jingles are not proven in a running game | `test_the_cue_and_the_pots_of_the_index`; maintainer check; Q83 |
| B13\* | every layer of every pose through its own palette slot, mirrors correct | the per-family synthetic tests exist and ran green in the full suite; **not re-audited** here | maintainer check |
| B14\* | default and `--authentic` of 0.0-0.2 (and of the finished levels) byte-identical | **by construction**: no source file changed; the full realgame suite with its goldens ran green (counts in the PR); not re-measured byte for byte | maintainer check |
| B15 | widescreen: each level at `view_w` 426 without a seam, a wrong camera or a broken forced scroll | all 14 levels **benchmarked at 426** (§19.4: they run); **no seam, camera or forced scroll was checked** | maintainer check; Q119 a |
| B16 | `levels-playtest.md` one line per item per level, `README.md` states exactly what plays | **written** (index of 11 levels, block per section, 5.1 block; README lines); whether they match the game is the hand-play | maintainer check |

### 19.7 What stays open: the `[H]` and unread items of §2.53-§2.64

Collected from the open-question rows Q106-Q117 (with Q118, Q119 for the 5.1 props and the quad
primitive); the full text of each is in
[`../research/05-open-questions.md`](../research/05-open-questions.md). Everything below is a
**hypothesis or an unread place**; none was settled by this card. "Hand-play" = the maintainer would see
a difference if it were wrong.

| Q / § | Open item | Matters to the player? |
|---|---|---|
| Q106 / §2.53 | the `MAP` round trip read for the §2.38.f variables only; **2.1 end to end** (`Bridge` arrival point, camera, whether a route exists and a player can finish it); the section byte `+0x0B`; the ambience restart at a section load; the non-playfield planes of 2.0, 2.1 and 4.0 are counted by no census; the bonus-flag clear at a map-less hand-over is a choice | yes: 2.1 and the hand-overs |
| Q107 / §2.54 | ~~the Direct3D camera and primitive behind `Turm`/`Tumble`~~ (answered by §2.65, drawn by §2.54.l); `Kippfelsen` rotation sign and pivot, the `SPL3` child's first update, the hero on a tilting or released rock | yes: 1.0 and 1.1 look |
| Q108 / §2.55 | **the hero's net motion on a walking `Tonnetje`** (the rider terms are taken literally, [H]); `Boot` art and rotation pivot; the children's pools; the `Blowfish` facing derived; no recording of 1.0, 1.1, 3.1, 3.2 | yes: the `Tonnetje` feel |
| Q109 / §2.56 | the vine/leaf draw (anchor, pivot, order); the hero-driven `Swing` kick and the `Flower` tilts, code-read and emulated only; the frail `Flower` after it tipped; `Swing` placement flag bits; unreal branches | yes: `Swing`, `Flower` look and feel |
| Q110 / §2.57 | nothing of `Barrel`, `Bridge`, `Boulders` was run in the original: trigger bands, the portal window, the shower law are [V]/derived, not [M]; the transition-blit branch; `Bridge`'s `p1`/`p2`; the arrival frame | yes: 2.0, 2.1, 4.0 |
| Q111 / §2.58 | **nothing seen in a running game**; `Zoom Colors` has no reader found (what it means is [H]); the zoom values of a VILLAGE plane; the Clock's look and depth; the plane with no `ScrollMap` | no: the Clock is drawn since t_a4c74595 |
| Q112 / §2.59 | `Pole` marker at four `Generator`s [H]; **4.0's plane 12** and which camera/pit/backdrop applies after a portal; the Page Up/Down look unbound; the 426-px x clamp (an engine decision); the keyed `ScrollMap` effect of 3.0, 3.1, 5.0 derived, not compared with a frame; no floor-less column is the engine's classification | yes: the tall levels |
| Q113 / §2.60 | what `HEL` stands for; the hook's first-update tick; the hero's own tick under a pull; **whether any level requires the weapon** (no solver run); the `Mega platform` anchor bit; LV-21's choices are [H] (no floor probe during the pull, link x offsets, a `Mega`'s plane always matches) | yes: 3.0, 3.1, 4.0 |
| Q114 / §2.61 | `Magic box` rotation sign and pivot, the blink, the clip drawn while seated, the −40 px look of a seated hero (not implemented); **whether the 24 cannons of 5.0 and the 8 of 3.2 each reach the next**; the `Bubble` x offset uses the engine's own random numbers; no recording | yes: 3.2 and 5.0 |
| Q115 / §2.62 | the x wrap of tiles and backdrop past the plane width; what stops `ForceScrolling` (answered by §2.64.c for 5.1); the `Pinball` draw (code read, not run); the first spawn tick of `ForceScrolling` (derived) | partly: 5.1's scroll |
| Q116 / §2.63 | the **blit meaning of the Airship's size and angle words** (the tilt is not drawn); the first spawn tick; the random sources (state-2 wait of the `BIG` form, pot timer, debris scatter) known as ranges only; the hurt contact of a bomb and of `EndSpikes`; `0x430690(entity, 0x1400)` unread | yes: the 5.1 look |
| Q117 / §2.64 | **no code of §2.64 was run** (the hit test, the countdown, the defeat writes and the banner were read, not emulated); the pool order (±1 tick); the debris helpers; **whether a player can steer a bomb into an `Obstacle` at will** (no solver, no recording) and what an unstruck `Obstacle` does; what ends the whole game; a death in the 300 ticks after the defeat; the `SECH` clip of banner kind 6; **playability: can the fight be won in one pass** | yes: 5.1 is the least verified level |
| Q118, Q119 | (not in the card's range, but they bear on it) the 3-D quad primitive's driver-level details and that no recording exists; the hold edge of `ForceScrolling` at `view_w` 426 (106 px further right than the original lets the hero stand) [H] | yes at 426 |

Nothing in this table was resolved by LV-33; it only collects them. New unknowns found by this card:
**none beyond** (i) the solver's 60 s limit on this host stops after a few hundred nodes, so "no route"
is not evidence about the levels (§19.5), and (ii) the Airship ends by itself for an unhurtable pinned
hero (§19.2), which says nothing about a hero who can be hurt.

### 19.8 What the maintainer should check first

1. **5.1** (the least verified level): can the Airship be beaten by hand; what the bomber, the bombs and
   the barriers look like; the forced scroll at 320 and at 426.
2. **1.0 and 1.1** (the slowest on the first measurement, §15; see §19.4 now) and **2.1, 3.2** (single
   slow frames).
3. The hand-overs with carried lives, coins and weapons (B2), the MEDIEVAL ↔ VILLAGE switches (1.2 → 2.0,
   3.2 → 4.0 → 5.0) and the cue changes (B12).
4. 2.1's nine rooms and 4.0's `Bridge` portals; the tall levels' camera.
5. The `Tonnetje`, `Swing` and `Flower` feel (Q108, Q109).

Defects found go to debug-first fix cards, one per report.
