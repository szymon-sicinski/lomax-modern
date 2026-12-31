# 62. Plan — "1.0: every level of the original is done"

> **Status: plan, decided** (card `t_1737b6e4`, revised 2026-12-30). The maintainer answered 1–17 of the
> first draft on 2026-12-29 ("Do recommended", Q4 = **no**); they are recorded as **Decisions** in
> [§11](#11-decisions-and-open-questions). Documents only: **no build card is created by this page**; the
> build cards for the first milestone are created by card `t_5eaec7f3` (1.0-B0) from this page once it is
> merged. No code, no version bump, no tag, no release.
> Maintainer request (2026-12-29): *"after the logging expansion let lead prepare plan for 1.0 release so
> all levels need to be done."*
> Written against `main` as of `038e12b` (0.8.0 in `pyproject.toml`). **State of the logging work (roadmap 61)
> on that `main`:** L1 (PR #394), L2 (#395), L3 (#397), L4 (#400) and L5 (#401) are **merged**;
> **L7 (`print` → `log.*`, `t_7c0675fe`) and L6 (docs, `t_f2b413bd`) are not merged.** The card's start-up check ("the logging build cards are merged") is therefore **not met in
> full**; the coordinator released this card on the maintainer's instruction (the open cards were
> unlinked as parents and the card promoted, 2026-12-30), so this page is written with that **override**
> stated, not hidden. The override is safe because the page changes no code; what the open cards still
> touch (`cli.py`, the launcher) is a hotspot for the plan's first build cards, handled in §6 and D19.
> An earlier draft was PR #393 (closed unmerged, kept as branch history). Grades as in [`56`](56-levels-0.3-to-5.1-milestone.md): **[V]** read from `LOMAX.EXE` (cited in
> [`../file-formats.md`](../file-formats.md)), **[M]** measured by a command in [§12](#12-reproduce-every-number)
> on the maintainer's install (names and integers only), **[derived]** arithmetic on those, **[H]** a
> judgement or **unread** (the rule of this repository: *unread = [H]*). Card counts, sizes and windows
> are **[H]**. No game bytes, frames, text or hashes are in this page.

## Contents

1. [What 1.0 means here](#1-what-10-means-here)
2. [Inventory: every level of the game files](#2-inventory-every-level-of-the-game-files)
3. [What is not built: objects, roles, undrawn things](#3-what-is-not-built-objects-roles-undrawn-things)
4. [Bosses, the ending, credits, music](#4-bosses-the-ending-credits-music)
5. [Verification that is not census-only](#5-verification-that-is-not-census-only)
6. [Milestones: order, owners, risks, size](#6-milestones-order-owners-risks-size)
7. [The map screen with more sections](#7-the-map-screen-with-more-sections)
8. [Save format impact](#8-save-format-impact)
9. [Risks](#9-risks)
10. [Not in 1.0](#10-not-in-10)
11. [Decisions and open questions](#11-decisions-and-open-questions)
12. [Reproduce every number](#12-reproduce-every-number)

---

## 1. What 1.0 means here

Today the engine plays the **14 levels 0.0–5.1**, the **five bonus levels** (21.0–21.4), the title and the
level map [M]. The section table of `LOMAX.EXE` has **47 sub-levels in 24 sections** [M]:

| Sections | World file | Sub-levels | State today |
|---|---|---:|---|
| 0, 1, 3, 5 | `MEDIEVAL` | 11 | **done** (0.0–0.2, 1.0–1.2, 3.0–3.2, 5.0, 5.1) |
| 2, 4 | `VILLAGE` | 3 | **done** (2.0, 2.1, 4.0) |
| 6–12 | `HAUNTED` | 12 | **not built** |
| 13–17 | `WEST` | 8 | **not built** |
| 18–20 | `ED` | 5 | **not built** |
| 21 | `BONUS` | 5 | done (roadmap 58), awaiting hand-play |
| 22 | `MAP` | 1 | done (roadmap 57) |
| 23 | `TITLE` | 2 | done (roadmap 59) |

So **25 playable levels (6.0 … 20.1) are left**, **39 story levels in 21 sections** in all [derived: 14 + 25].
The original map has **21 stops** for them, sections 0–20 (§2.66.b); section 21 (`BONUS`) is entered only
from the selector, never from a stop.

**Definition of 1.0** *(decided, D1)*: the 39 story levels play from 0.0 to the end of 20.1;
beating the last boss runs the original's ending; the map offers all 21 stops as the player reaches them; the
save keeps that progress; the verification gates of §5 pass for every level; **and the maintainer has
hand-played every world** (the same last step as roadmaps 53, 56 and 58). Not a release by itself: the
version bump, tag and release stay the maintainer's act.

## 2. Inventory: every level of the game files

Source: `cdinfo --levels` (section table, music) joined with `load_level(...).placement_report` for **all 47
sub-levels** on `main` = `ede964d` [M, §12]. Re-checked for this revision: from `ede964d` to `038e12b` no
object handler, level loader or level data changed (`git diff --stat ede964d 038e12b -- src` touches the launcher, CLI, audio, window,
logging module, log calls in the run loop, the perf clock and the save writer only), so **every count in §2 and §3 stands**. Sizes are the playfield plane's pixels (w × h). **drawn** =
the engine draws it, **hidden** = hidden by design (`Start`, `Music`, `Pots`, generator-spawned things …),
**missing** = no handler, so nothing is drawn or run (the census of roadmap 56). *Tall* = height above
1,000 px, so the vertical camera carries it. The cue is `p1` → disc track → stem (§2.34.c [V]).

### 2.1 Done (for the record)

| Levels | Placements (drawn / hidden / missing) |
|---|---|
| 0.0 0.1 0.2 · 1.0 1.1 1.2 · 2.0 2.1 · 3.0 3.1 3.2 · 4.0 · 5.0 5.1 (14 levels) | 52…108 each; **missing 0 in all 14** [M] |
| 21.0 … 21.4 (bonus) | missing 0 in all five [M] |
| 22.0 (`MAP`), 23.0, 23.1 (`TITLE`) | the census counts them as missing (34, 1, 9: their objects are driven by the screens of roadmaps 57 and 59, not by the level loader [H]) — **not a gap [H]**, see the note in §12 |

### 2.2 To do: the 25 levels

| Level | Size (w × h) | Placements | drawn / hidden / **missing** | Missing objects (placements) | Cue (stem) | Ends with |
|---|---|---:|---|---|---|---|
| **6.0** | 7200 × 560 | 81 | 7 / 30 / **44** | Mutant 14, Bats 14, Mindbender 6, Zombie 5, Doodskist 5 | 4→5 `HAUNTED1` | `Exit` |
| **6.1** | 4000 × 640 | 63 | 13 / 26 / **24** | Zombie 9, Mindbender 8, Bats 3, Wall 3, Werewolf 1 | `HAUNTED1` | `Finish` lift |
| **7.0** | 7120 × 384 | 68 | 2 / 33 / **33** | Shark 10, Zombie 8, Mutant 3, Whale 3, Doodskist 6, Trireme 2, Skylift 1 | 5→6 `HAUNTED2` | `Exit` |
| **7.1** | 7024 × 480 | 77 | 6 / 39 / **32** | Zombie 8, Coffin 6, Doodskist 4, Mutant 5, Skylift 5, Whale 3, Shark 1 | `HAUNTED2` | `Finish` lift |
| **8.0** | 5600 × 480 | 57 | 13 / 20 / **24** | Pirat 12, Mast 5, Bret 3, Skylift 2, Shark 1, Superpad 1 | 6→7 `HAUNTED3` | `Finish` lift in plane 6 [V + M, §2.72] |
| **9.0** | 7200 × 560 | 102 | 21 / 34 / **47** | Zombie 12, Bats 12, Rotator 11, Dracula 5, Doodskist 3, Wall 2, Werewolf 2 | `HAUNTED1` (fade) | `Exit` |
| **9.1** | 1280 × 2000 *tall* | 88 | 33 / 28 / **27** | Rotator 9, Bats 7, Zombie 6, Doodskist 3, Dracula 1, Werewolf 1 | `HAUNTED2` | `Finish` lift |
| **10.0** | 1280 × 480 | 24 | 5 / 12 / **7** | Pirat 4, Shark 2, Superpad 1 | `HAUNTED3` | `Finish` lift in plane 18 [V + M, §2.72] |
| **11.0** | 3760 × 400 | 42 | 1 / 18 / **23** | Bats 10, Zombie 8, Mutant 3, Doodskist 2 | `HAUNTED1` (fade) | `Exit` |
| **11.1** | 3360 × 800 | 70 | 8 / 26 / **36** | Mindbender 12, Bats 7, Rotator 6, Zombie 6, Doodskist 2, Werewolf 2, Wall 1 | `HAUNTED2` | `Finish` lift |
| **12.0** | 2400 × 352 | 28 | 1 / 17 / **10** | Shark 3, Mindbender 3, Whale 2, Zombie 1, Doodskist 1 | `HAUNTED2` (fade) | `Exit` |
| **12.1** | 896 × 384 | 13 | 0 / 10 / **3** | Zombie 1, Shark 1, Coffin 1 | 12→13 `EOL1` | **the `Airship`, kind 2 (3 hits)** [V, §2.64.e] |
| **13.0** | 960 × 1600 *tall* | 50 | 9 / 20 / **21** | Spitze 7, Fragile 8, Cowboy 6 | 7→8 `WESTWLD1` (fade) | `Exit` |
| **13.1** | 5280 × 800 | 90 | 15 / 49 / **26** | Cowboy 11, Buzzard 7, Fragile 6, Maja 2 | 8→9 `WESTWLD2` | `Finish` lift |
| **14.0** | 6400 × 544 | 79 | 10 / 26 / **43** | Cowboy 12, Hangover 12, Spitze 6, Buzzard 6, Superpad 4, Smoke 3 | 9→10 `WESTWLD3` | `Finish` lift |
| **15.0** | 4128 × 752 | 107 | 40 / 46 / **21** | Cowboy 9, Spitze 6, Maja 5, Fragile 1 | `WESTWLD1` (fade) | `Exit` |
| **15.1** | 1040 × 2080 *tall* | 98 | 10 / 63 / **25** | Cowboy 20, Pile 2, Maja 2, Spitze 1 | `WESTWLD2` | `Finish` lift |
| **16.0** | 6720 × 960 | 106 | 20 / 28 / **58** | Cowboy 24, Hangover 21, Spitze 8, Superpad 4, Smoke 1 | `WESTWLD3` | `Finish` lift (**also the ending's level**, §4) |
| **17.0** | 1840 × 352 | 23 | 2 / 14 / **7** | Buzzard 4, Cowboy 3 | `WESTWLD1` (fade) | `Exit` |
| **17.1** | 896 × 384 | 11 | 0 / 9 / **2** | Cowboy 1, Spitze 1 | 14→15 `EOL3` | **the `Airship`, kind 3 (4 hits)** [V] |
| **18.0** | 3744 × 720 | 99 | 11 / 32 / **56** | Smoke 29, Slimer 18, Spitze 7, Pile 2 | 10→11 `EDWRLD1` | `Exit` |
| **18.1** | 960 × 1760 *tall* | 51 | 3 / 17 / **31** | Slimer 17, Smoke 12, Pile 2 | `EDWRLD1` | `Finish` lift |
| **19.0** | 1424 × 560 | 22 | 2 / 9 / **11** | Smoke 6, Slimer 4, Superpad 1 | 11→12 `EDWRLD2` | `Finish` lift in plane 11 [V + M, §2.72] |
| **20.0** | 2640 × 384 | 43 | 2 / 7 / **34** | Smoke 19, Slimer 15 | `EDWRLD2` (fade) | `Exit` |
| **20.1** | 416 × 384 | 8 | 1 / 2 / **5** | `Eviled` 1, `Onmogelijk` 1, Fragile 1, Smoke 2 | 19→20 `SHOWDOWN` | **the `Evil` boss's 13th hit** (3 + 5 + 5) → the ending [V + M, §2.70.f, §2.73.e] |

**Totals [derived from the rows]:** 25 levels, **1,500 placements: 235 drawn, 615 hidden, 650 missing
(43 %)**. By world: `HAUNTED` 12 levels, 713 placements, **310 missing**; `WEST` 8 levels, 564, **203**;
`ED` 5 levels, 223, **137**. Section 7's ambience is `EDWORL`, not `HAUNTD` (§2.34.c); the three world
ambiences `HAUNTD`, `CANYON`, `EDWORL` exist as `AMBIENT/*.WAV` [M].

**Five levels are zoom-plane levels like 2.0 / 2.1 / 4.0** (they carry `ScrollMap` and `Zoom Colors`):
**8.0, 10.0, 14.0, 16.0, 19.0** [M]; 10.0 has 10 backdrop planes and 19.0 has 11 [M]. These are the levels
where roadmap 56 found the most unread behaviour in `VILLAGE` (§2.58, §2.69; Q110, Q111). **None of 6–20
has a `Bridge`** [M]; the 23 `Bridge` placements of the game are all in 0.x–5.x.

**Three levels have no `Exit`, `Finish` or boss object in the playfield plane: 8.0, 10.0 and 19.0**
[M]. They are **read** (M1): each ends by the ordinary `Finish` lift in a deeper plane (6, 18 and 11),
reached through `Superpad` and, in 8.0 and 10.0, `Bret` portals
([file-formats.md](../file-formats.md) §2.72 [V + M]). §2 and §3 count the playfield plane only: the
further planes the hero can reach in the five zoom levels hold 482 more placements (§2.72.c [M]), so the
work of those levels is larger than the rows above.

## 3. What is not built: objects, roles, undrawn things

### 3.1 The 29 object names that have no handler in the engine

Counted over sections 6–20 [M]: **650 placements of 29 names**. The handler size is the distance from
the handler's VA to the next handler's VA in the table at `0x4647B8` — an **upper bound** [M, derived];
`Zombie`'s (11,472 B) is the last handler of its block and certainly includes other code; read it as
"unknown, large". `Onmogelijk` has **no entry in the 89-name table** (`0x464650`): its index is `0xFFFF`, and a
placement that is spawned gets the fallback `0x434060` ([file-formats.md](../file-formats.md) §2.73.b [V]).
The one in 20.1 is never spawned.

| Object | Placements (levels) | Handler VA, ≤ bytes | First world | Role (name only; behaviour **unread [H]**) |
|---|---|---|---|---|
| Zombie | 64 (10 levels) | `0x42E440`, large | HAUNTED | enemy, also spawned by the Airship (§2.63.i) |
| Cowboy | 86 (8) | `0x41FF50`, 1,408 | WEST | enemy; also the Airship's (§2.63.i); update `0x420230` read |
| Smoke | 72 (7) | `0x426570`, 1,184 | WEST | **unknown role** (72 placements, 29 in 18.0: scenery or hazard) |
| Slimer | 54 (4) | `0x41F6B0`, 480 | ED | enemy (name) |
| Bats | 53 (6) | `0x42D9A0`, 976 | HAUNTED | enemy |
| Spitze | 36 (7) | `0x41E9F0`, 1,936 | WEST | enemy; also the Airship's (§2.63.i) |
| Hangover | 33 (2) | `0x41D8B0`, 1,728 | WEST | plane portal (§2.71.g [V + M]); draws through the 3-D quad primitive (`Hang`, §2.65) |
| Mindbender | 29 (4) | `0x422C90`, 2,240 | HAUNTED | enemy / hazard (name) |
| Doodskist | 26 (8) | `0x422990`, 768 | HAUNTED | coffin-like spawner (name) |
| Rotator | 26 (3) | `0x41F180`, 1,328 | HAUNTED | rotating hazard or platform (name) |
| Mutant | 25 (4) | `0x42E1B0`, 656 | HAUNTED | enemy |
| Shark | 18 (6) | `0x426180`, 1,008 | HAUNTED | enemy (the title has one placed [M]) |
| Buzzard | 17 (3) | `0x41F930`, 1,568 | WEST | flying enemy |
| Pirat | 16 (2) | `0x421520`, 880 | HAUNTED | enemy |
| Fragile | 16 (4) | `0x41E8E0`, 272 | WEST | breakable (name) |
| Superpad | 11 (5); 33 with the deeper planes | `0x420BC0`, 816 | HAUNTED | springboard that moves the hero one plane (§2.71 [V + M]); ends no level |
| Maja | 9 (3) | `0x41E730`, 432 | WEST | unknown (name) |
| Whale | 8 (3) | `0x424730`, 672 | HAUNTED | sea creature (name) |
| Skylift | 8 (3) | `0x423550`, 1,296 | HAUNTED | a **lift**: a traversal object |
| Coffin | 7 (2) | `0x422740`, 592 | HAUNTED | spawned by the Airship too (§2.63.i; update `0x4227B0` read) |
| Werewolf | 6 (4) | `0x421890`, 1,040 | HAUNTED | enemy |
| Wall | 6 (3) | `0x420EF0`, 1,584 | HAUNTED | wall / door (name) |
| Dracula | 6 (2) | `0x4204D0`, 1,776 | HAUNTED | enemy, **a mid-boss candidate** [H] (6 placements in 9.0, 9.1) |
| Pile | 6 (3) | `0x41F890`, 160 | WEST | pile (name) |
| Mast | 5 (1) | `0x4312A0`, 464 | HAUNTED | ship mast (name) |
| Bret | 3 (1); 9 with the deeper planes | `0x4332D0`, 1,296 | HAUNTED | plane portal like the `Bridge` (§2.71.g [V + M]); draws through the 3-D quad primitive (§2.65) |
| Trireme | 2 (1) | `0x432450`, 464 | HAUNTED | ship (the title has one [M]) |
| `Eviled` | 1 (20.1) | `0x4180C0`, 8,976 | ED | **the final boss**, handler `Evil` (index 5), three forms of 3, 5 and 5 hits (§2.73.e) |
| `Onmogelijk` | 1 (20.1) | none | ED | the placement is inert (never spawned); the record holds the boss's forms 2 and 3 (§2.73 [V + M]) |

Shared between worlds (built once, used again): `Smoke` (WEST 4, ED 68), `Spitze` (WEST 29, ED 7), `Superpad`
(HAUNTED 2, WEST 8, ED 1), `Pile` (WEST 2, ED 4), `Fragile` (WEST 15, ED 1) [M]. New per world:
**`HAUNTED` 18 names, `WEST` 8, `ED` 3** (`Slimer`, `Eviled`, `Onmogelijk`) [M]. The engine already builds
`Pinball`, `Magic box`, `Swing`, `Rope`, `Jumppad`, `Mega platform`, `Water`, `Lock`, `Airship`, `Lorock`,
`Bubble`, `Spikes`, `Flower`, `Moneybag`, `Revive`, `Ufos` and the generators, which the 25 levels use in
large numbers (`Magic box` 28, `Pinball` 28, `Swing` 21 in 6–20) [M].

### 3.2 Traversal objects the verification must cross (§5.2)

| Kind | In 6.0–20.1 (placements) [M] | Built? |
|---|---|---|
| `Exit` zones | 10 | yes (since 0.0) |
| `Finish` lifts | 12 (3 of them in deeper planes, §2.72) | yes (the planes are not loaded yet, §2.72.i) |
| `Skylift` | 8 (7.0, 7.1, 8.0) | **no** |
| `Superpad` | 33 (8.0 2, 10.0 7, 14.0 6, 16.0 7, 19.0 11; §2.71.f) | **no** |
| `Bret` | 9 (8.0 4, 10.0 5; §2.72.c) | **no** |
| `Magic box` cannons | 28 (11.0, 13.1, 15.0, 15.1) | yes (LV-22) |
| `Jumppad` | 7 | yes |
| `Pinball` | 28 | yes (LV-30) |
| `Bridge` portals | **0** (`Bret` and `Hangover` are portals too, §2.71.g) | yes (LV-12) |
| Airship levels (end by a boss, no plane object) | 12.1, 17.1 | the Airship is built for kind 0 (5.1); kinds 2 and 3 are **data only** (§2.63, §2.64.e) |

### 3.3 Undrawn things and [H] placeholders (to be ledgered)

An undrawn thing is not the same as "missing": the engine can run an object whose picture it does not
draw. Known today [M, from the open questions]:

- **The 3-D quad users `Hang` (`Hangover`: 33 placements in 14.0, 16.0), `Flue` (the `HAUNTED` `Fluegel`:
  none found in the census, §2.65 lists it as a handler) and `Bret` (3 in 8.0)** — §2.65 gives the camera and
  a software formula, `engine/quad.py` exists, and the handlers do not use it yet (§2.65 "not used").
  These are **36 placements** in the playfield planes (more `Bret`s are in deeper planes, §2.72.c) that need the quad primitive in the engine, as the `Bridge` and `Turm` got it.
- **`Zoom Colors`** (8.0, 10.0, 14.0, 16.0, 19.0): stored and applied to nothing (§2.74.f; what it was
  meant for is Q142). **The planes of the same five levels** follow the `VILLAGE` rule (§2.74 [V + M]);
  what differs is their content, among it the spelling `Scrollmap` (§2.74.e).
- **The `Clock`** is placed in 2.0 only; no new level has one.
- Anything the **25 reading cards find** to be a drawn effect with no sprite we can name.

Rule of the plan (decided, D5): **no invented art.** A thing whose original draw is unread is either
hidden with a ledger line (`docs/levels-playtest.md`, "not drawn: …") or drawn with the original clip at the
placement and labelled [H] in the checklist; the level is not "done" while a *gameplay* object (one that
hurts, helps or blocks) is a placeholder.

## 4. Bosses, the ending, credits, music

| What | Where | State |
|---|---|---|
| **Airship kind 0** | 5.1 | done (LV-29..32) |
| **Airship kind 2** (3 hits), **kind 3** (4 hits) | 12.1, 17.1 | the hit counts are [V] (§2.64.e); "`BIG`(1) ring", "variants 1 and 2's `h ≥ 3`/`4`" are **data only** and the handler's spawns for those kinds (`Zombie`/`Coffin` in 12.1, `Cowboy`/`Spitze` in 17.1) need the objects of §3.1 |
| **`Evil` boss** | 20.1 (`SHOWDOWN`) | handler `0x4180C0` ≤ 8,976 B, the **largest in the game** (the Airship's two cards were ≤ 7,712 B); **unread** but for the record's users and hit counts (§2.73); 3 + 5 + 5 hits [V]; "no bonus after that fight" (§2.67) |
| Mid-bosses | `Dracula` (9.0, 9.1) | **unread [H]** whether it is one |
| **The ending** | the 13th hit on `Evil` (the 5th of form 3) | **[V; M with forced flags] §2.70.f:** it clears the title, map and bonus flags, sets the demo flag and writes playlist index 7. The game's end **is a 155-second replay of `DEMOS/DEMO17N1.DAT` on level 16.0** with 22 credit cards over it (first card after 480 ticks, none in the last 780), the sprite `TheEnd` centred 300 ticks before the end, then the title; music cue 21 `TRAINING` (disc track 22) |
| Credits text | the table at `0x464AD0` of the `.EXE` | the cards are text from the user's own install: **read at run time, never committed** (rule 1) |
| Level / world jingles | `LEVELEND`, `WORLDEND`, `GAMEOVER` | built for 5.1 (the banner of kinds 4 and 6); the world-end byte is 2 at sections 5, 12, 17 (so `WORLDEND` after 12.1 and 17.1), section 20 is kind 6 [V, §2.64.e] |
| Music | disc tracks 5–15, 20 (`HAUNTED1-3`, `WESTWLD1-3`, `EDWRLD1-2`, `EOL1`, `EOL3`, `SHOWDOWN`) + tracks 21 and 22 | cues are [V]; the engine already plays any cue by `p1`. Ambience `HAUNTD`, `EDWORL`, `CANYON` stems exist. Unused tracks 15, 17, 24, 25 stay unused (Q83) |

**Consequence [derived]:** the ending needs a **demo replayer** (the engine does not read `DEMOS/` yet:
only `doctor`/`measure` count the files [M]) and the credit overlay (`0x41C870`), plus 16.0 playable. The
replayer is also the best verification oracle we have (§5.3), so it is built **first**, not last.

## 5. Verification that is not census-only

Census `missing == 0` (roadmaps 53, 56) proves that every placement has *a* handler, and nothing else. The
brief names what it cannot show — a bridge, lift or portal that cannot be crossed by input, a structure that
is not drawn, a frame rate under 60 — and the sandbox numbers of roadmap 56 had 1.0 and 1.1 over the frame
budget on average and 3.2 over it at p99. **Proposed gates, in order; a level is "done" when G1–G6 pass
and the maintainer's hand-play of its world (G7) does not file a defect:**

| Gate | What it proves | How | Where it runs |
|---|---|---|---|
| **G1 census** | no placement without a handler | existing `test_census_real.py` pattern, one row per level in `docs/research/data/` | opt-in realgame test |
| **G2 draw audit** | every placement that should be seen is seen | **differential render:** per drawn placement, render the frame with the camera centred on it, once with the entity and once with it removed; assert at least *N* pixels differ. Hidden-by-design placements are an explicit allow-list with the reason. The same pass lists every sprite clip with no draw call (the "undrawn ledger", §3.3). Structures of the 3-D quad class are drawn by the primitive and checked with the same diff. Pixel **counts only**, no frames committed | opt-in realgame |
| **G3 crossing** | every lift, launcher, cannon, portal and exit works by input | an **input tape** per traversal object (our own key words per tick, integers, committed — they are not game bytes) that starts at a saved level state, crosses the object, and asserts the hero's plane, x, y or the level end within *T* ticks. The `solve` command's witness search is the generator for `Exit`/`Finish` routes (enemies off); `Skylift`, `Superpad`, `Magic box`, `Jumppad`, `Pinball` get a hand-written tape each. **No teleporting** the hero (the 0.0–5.1 chain did, roadmap 56 §19.2: "nothing in it is played") | opt-in realgame |
| **G4 recorded play** | the engine agrees with a human's play | the **12 original demo recordings of playable levels** replayed through the engine's input (see §5.3) | opt-in realgame |
| **G5 frame rate** | 60 fps where the player has it | `scripts/bench_play.py` per level at **320 px and at 16:9 (426 px), each with sprite upscaling off and at 2×**: 4 runs × 25 levels; the gate is a **mean ≤ 14 ms and p99 ≤ 20 ms** on the reference runner, with the sandbox-host caveat (a shared host, §19.1 of roadmap 56) and **the maintainer's machine as the final word** | scripted, then G7 |
| **G6 regression** | nothing finished moved | default and `--authentic` output of 0.0–5.1 and bonus byte-identical (existing goldens), compile + `-m "not realgame"` suite | CI |
| **G7 hand-play** | it feels as the original | one block per world in `docs/levels-playtest.md` (the pattern of roadmap 56 §7): per level, the entry, each object by name, each traversal, the end, the cue, "holds 60 fps", "nothing is invisible that should not be" | the maintainer |

### 5.1 What gates still do not prove

A tape proves *a* route exists, not that every route is fair; a differential render proves *something* is
drawn, not that it is the right picture; a demo replay proves the engine's physics agrees *where the demo
goes*, which is a few minutes of one level. They cut the defect rate; **the hand-play stays the proof**
(rule 7: no claim without the command output; a claim here is labelled "scripted", never "plays").

### 5.1a What the gates cost in test time (refreshed 2026-12-30)

Measured in [`../test-speed.md`](../test-speed.md) §8–9 on the tree after the speed-up [M]: the non-realgame
suite is **6,897 tests, 169–222 s** with `-n 6 --dist worksteal` in the sandbox (811 s serial); the realgame
suite is **835 tests, about 1,064 s** with `-n 3`. Consequences for this plan [derived/H]: the new gates are
**opt-in realgame tests** and follow the rule `AGENTS.md` now states (affected files while working, the whole
realgame suite once before the PR); one differential-render pass (G2) over a 100-placement level must stay
in seconds, so it renders each placement once at low size, not per frame; the unit suite stays under four
minutes in CI, which the gates must not push back to 12 minutes. The card TS-3 of the test-speed plan
(profile the slowest realgame files) is a *soft* prerequisite of M0's audit tooling, not a blocker.

### 5.1b What the logs add to the hand-play (logging work L1–L4, merged)

Every `play` run now writes a redacted run log with a header, transitions, saves, music and a perf summary
every 10 s and at exit, plus a slow-frame warning (roadmap 61; `runlog.py`, `perf.py`). So **G5 and G7 gain
a second source**: a world's hand-play report arrives with the real frame times of the maintainer's machine,
not only a verdict, and a crash or a stuck level shows as `RUN CRASH` or a missing `RUN END`. This does not
replace `bench_play` (a log has no fixed route to compare); it makes G7's "holds 60 fps" line checkable.
L5 (launcher: open, copy and bundle the log) is merged (#401); L6 and L7 are still open and the hand-play does not need them.

### 5.2 Traversal inventory (G3's work list) [M, §3.2]

10 `Exit` + 12 `Finish` (one route per level except the two Airship levels), 8
`Skylift`, 33 `Superpad`, 9 `Bret`, 28 `Magic box`, 7 `Jumppad`, 28 `Pinball` — about **60 tapes** if each *kind* is
crossed once per world and each level's end once [H]; per object would be 100+.

### 5.3 The original demo recordings as an oracle [V for the format, M for names, H for use]

`DEMOS/DEMO%02dN%d.DAT` is named by **section + 1** and **sub-level + 1** (§2.10.a, item 3 of the list at `0x466410`; format
§2.70.f: 4-byte records, a held-key word held for n + 1 ticks, `0x7FFF` ends). By that rule the 14 files are
[derived, M `ls`]:

| File | Level | Used by the attract rotation (§2.70.f) | Original ended by |
|---|---|---|---|
| `DEMO03N2` | **2.1** | yes (entry 1) | the hero's death, 183 ticks early [M] |
| `DEMO04N1` | **3.0** | yes (3) | time (30 s) |
| `DEMO06N1` | **5.0** | yes (5) | time (30 s) |
| `DEMO08N1` | **7.0** | yes (6) | time (48 s) |
| `DEMO09N1` | **8.0** | no | — |
| `DEMO10N1` | **9.0** | no | — |
| `DEMO11N1` | **10.0** | yes (0) | time (40 s) |
| `DEMO12N1` | **11.0** | yes (2) | time, the hero dying (40 s) |
| `DEMO14N2` | **13.1** | no | — |
| `DEMO15N1` | **14.0** | yes (4) | the hero's death, 52 ticks early [M] |
| `DEMO17N1` | **16.0** | yes (7, the ending) | time (155 s) |
| `DEMO20N1` | **19.0** | no | — |
| `DEMO24N1`, `DEMO24N2` | the language menu and the title | the title's own | — |

Replaying a recording from tick 1 gives, **without any original frame**, three checks: the hero is alive at
the tick the original's was (or dies at the recorded early tick, 2.1 and 14.0), he progresses along the level
and ends near where the original's clock ran out. **3 of the 12 recordings are on levels we already have
(2.1, 3.0, 5.0)**, so the method can be proved on known ground before it is trusted on 9 new levels
(7.0, 8.0, 9.0, 10.0, 11.0, 13.1, 14.0, 16.0, 19.0). **Result on the three (1.0-M0-2): all three
agree, 5.0 since the barrel fix (Q127); rules and numbers in
[`../demo-replay.md`](../demo-replay.md).** Caveats [H]: the original's random numbers are not
reproduced by the engine (the title's tick counts were the same for three seeds, §2.70.f, but an enemy's
random move in a demo may differ), so a tolerance, not equality, is the gate; the recordings are **read
from the user's own install at test time**, never committed (decided, D7).

**The maintainer's install has no `DEMOS/` folder** (his game report lists it as missing; the sandbox's copy
has all 14 files [M]). **Decided (D19–D21, 2026-12-30): he is not asked to copy it.** G4 uses the sandbox
copy, and the attract rotation (D12) stays **off** in any install without `DEMOS/`; the feature is never
required, and the engine runs without the folder (an expected folder, §architecture "P5 gate"). The
coordinator's string count on the disc image shows the name `DEMOS` (8 hits) and `DEMO17N1` (2 hits) [M, a
string match, not an ISO parse], so the disc probably carries the folder; whether his install can get it is his
choice, not a request of this plan.

## 6. Milestones: order, owners, risks, size

**Owners follow the team's routing table:** `scout` reads docs and locates code; `specialist` reads
`LOMAX.EXE` machine code (reason 1 of the specialist rule: behaviour that exists only in machine code) and
nothing else; `builder` builds, wires, tests and verifies; `reviewer` reviews every behaviour-changing PR;
`lead` merges by the gate. **Every card ends in `kanban_request_review`; the first cards are created by card `t_5eaec7f3` after this page is merged.**

| # | Milestone | Content | Owner mix | Cards [H] | Order / blockers | Main risk |
|---|---|---|---|---:|---|---|
| **M0** | Foundations | the **demo replayer** (read `DEMOS/`, feed the held word to the engine's input as the original's poll does, §2.70.f); the **traversal tape runner** and the **differential-render audit** (G2, G3); `bench_play` for 4 configurations (G5); the census CSV for all 47 levels with the roles column; lift the engine's cap (`MODELLED_LIMIT`, `--modelled-through`) world by world; prove G2–G4 on **2.1, 3.0, 5.0** | builder (the format is read already, §2.70.f), reviewer | **~12** | first; nothing else is verifiable without it. **`cli.py` is a hotspot until L7 merges** (L7 converts its `print`s per command): the replayer's CLI entry (`replay`) and any `bench` option wait for L7, the engine-side replayer and tape runner do not | the replayer disagrees with the original early (RNG, the weapon wheel): tolerance rules decided on known levels |
| **M1** | Reading wave 1: the unread ends (**Superpad, the three Exit-less levels 8.0 / 10.0 / 19.0, `Onmogelijk`**) and the zoom-plane rule for the 5 levels | specialist | **~4** | parallel with M0 | **read**: no new end rule (§2.72), M2–M4 order unchanged |
| **M2** | `HAUNTED` (6.0–12.1): 18 new objects, `Skylift`, `Wall`, the 3-D `Bret`, 12 levels, Airship kind 2 | read specialist ~9 (batched), build builder ~20, level wiring + gates builder 12, hand-play fixes ~8 | **~50** | after M0 and M1 | `Zombie` / `Mindbender` / `Rotator` unread; zoom levels 8.0 and 10.0; the sea levels (7.x) are the first levels with `Shark`/`Whale`/`Trireme` |
| **M3** | `WEST` (13.0–17.1): 8 new objects (`Cowboy` 86 placements is the largest family), `Hangover` through the quad primitive, 8 levels, Airship kind 3 | read ~6, build ~14, wiring 8, fixes ~6 | **~35** | after M2 | 14.0 and 16.0 are zoom levels with 12 / 21 `Hangover`; 16.0 doubles as the ending level, so it must also run under the replayer |
| **M4** | `ED` (18.0–20.1) and the ending: `Slimer`, the `Evil` boss, the ending (replay of 16.0 + credits overlay + `TheEnd`), the last jingles | read **3 on `Evil` alone** + ~2, build ~10, wiring 5, fixes ~5 | **~25** | after M3; the ending needs M0's replayer | the `Evil` handler is 9 KB, the biggest unread block; 19.0 is a zoom level with 11 backdrop planes |
| **M5** | Map and save for 21 stops, completed-game state, the launcher's debug picker to 20.1, `levels-playtest.md` to 20.1 (§7, §8) | builder ~8, reviewer | **~8** | partly parallel (needs no new level); the cap lift per world is M2–M4's | the map picture is 715 px of 960 painted (§7) |
| **M6** | Release readiness: the full chain by tape (not by teleport), docs sweep, README, the 4×25 frame-time table, risks re-reviewed, release notes draft (no tag) | builder ~5, scout 1 | **~6** | last | the maintainer's hand-play time is the critical path |

**Total [H]: about 140 cards** (reading ~24, build and tooling ~65, level wiring and gates ~25, fix rounds ~19, other ~7),
**plus one merge card per PR** by `lead` (the board's pattern; not counted). Calibration: roadmap 56 planned
**33 cards for 11 levels = 3 per level** and 15 % of PRs had a fix round; this plan has **~5.6 per level**
because 29 object names (650 placements) have no handler and the verification is heavier. By the same plan's pacing (**9–10 cards per weekly-limit window**, 2.5–6 working days a window)
that is **~14–16 windows** [H]. In calendar time that is anywhere from **about three weeks** (the pace
roadmap 56 saw: its 33-card chain was built between 2026-12-22 and 2026-12-24) to **about 19 weeks** (16
windows of 6 working days) — a wide range that I cannot narrow from the board's history.
The windows are bounded by the specialist reading cards, which cost most (roadmap 56 §10).

**Where the time goes if it must be cut [H]:** the order M0 → M1 → M2 → M3 → M4 is also the *release
ladder*: each world is a shippable stop (D2), so a plan-limit stop or a hard unread leaves a playable build
up to the world before it, never a half world.

### 6.1 Cards created for M0 and M1 (card `t_5eaec7f3`, 2026-12-30)

15 cards plus the chain card (16 in all), by D19–D21. `L7` (PR #405) is merged, so the `replay` command is not held back. Hot
files are serialised by parent links: `cli.py` (M0-3 then M0-9), `docs/file-formats.md` (only M1-5 edits it; the
four readings write their own `docs/research/09-reading-*.md`). The reading cards run in parallel from the start
(the early hard unknowns first: Superpad, the end of 8.0/10.0/19.0). The test-speed work (`docs/test-speed.md` §8)
asks no extra card: each card states the `-n 3` rule and the "whole realgame suite once before the PR" rule.

| Card | Id | Owner | Parent | Gate or product |
|---|---|---|---|---|
| M0-1 demo replayer core (`engine/demo.py`) | `t_983ba015` | builder | — | G4 tool |
| M0-2 prove the replayer on 2.1, 3.0, 5.0; tolerance rules | `t_9f56be83` | builder | M0-1 | G4 |
| M0-3 CLI `replay` | `t_5c2849f7` | builder | M0-1 | tool (`cli.py`) |
| M0-4 tape format and runner (`engine/tape.py`) | `t_83b97fb3` | builder | — | G3 tool |
| M0-5 tapes for the built traversal kinds | `t_8a671830` | builder | M0-4 | G3 on 0.0–5.1 |
| M0-6 draw audit (`engine/drawaudit.py`) | `t_2637728f` | builder | — | G2 |
| M0-7 census CSV, 47 levels, roles | `t_2ddc3ea0` | builder | — | G1 |
| M0-8 `bench_play` matrix, baseline of the 14 done levels | `t_ef267d8e` | builder | — | G5 |
| M0-9 per-world cap table (no cap raised) | `t_00678bd8` | builder | M0-3 | D17 (`cli.py`) |
| M0-10 one gate command, proved on 2.1, 3.0, 5.0 | `t_b2dde8fb` | builder | M0-2, 5, 6, 7, 8, 9 | M0 exit gate |
| M1-1 Superpad handler | `t_e86fd1dd` | specialist | — | R1 |
| M1-2 the end of 8.0, 10.0, 19.0 | `t_c8865d6f` | specialist | — | R1, D4 |
| M1-3 `Onmogelijk` and the no-handler rule | `t_fc10f3d1` | specialist | — | §3.1 |
| M1-4 zoom-plane rule, five levels | `t_e0e5a4a2` | specialist | — | R4 |
| M1-5 fold M1 into `file-formats.md` and the open questions | `t_7fde0838` | builder | M1-1…4 | M1 exit |
| B1 create M2's cards, then B2 | `t_93151790` | lead | M0-10, M1-5 | the chain |

If an M1 reading ends "unread", the world blocks and the maintainer is asked (D4); no end rule is invented.
`B1` creates the M2 cards and the next `B` card, which does the same for M3 and so on up to M6.

### 6.2 Cards created for M2 `HAUNTED` and the early `Evil` reading (card `t_93151790`, 2026-12-31)

M1's three ends are all read (none `UNREAD`, §2), so **no card is blocked by D4**. 48 cards plus the next
chain card. Hot files are serialised by parent links: every card that touches `engine/level.py` (the 18
build cards B1-B18, in the order below) is chained, the 12 wiring cards follow the last build card (the
census CSV, `EXPECTED_MISSING` and `docs/gates.md` are theirs), `cli.py` and `worldcaps.py` are touched
only by CAP-a, `docs/file-formats.md` and the open questions only by the fold card F. A reading card
writes its own `docs/research/10-reading-*.md`. By the maintainer's rule of 2026-12-30 each wiring card
makes its level recordable (a scripted recording replays identically; the level shows in the launcher's list of levels without
a completing recording) and the maintainer's own recordings are committed by REC after his hand-play;
the recorder cards `t_6de5777d` and `t_2c73b3e0` are merged. `Zoom Colors` stays applied to nothing.

| Card | Id | Owner | Parent(s) | Gate or product |
|---|---|---|---|---|
| R1 read `Zombie` | `t_c66e557a` | specialist | — | reading |
| R2 read `Bats`, `Mutant` | `t_186f1798` | specialist | — | reading |
| R3 read `Mindbender` | `t_68263d30` | specialist | — | reading |
| R4 read `Rotator` | `t_53d9fa79` | specialist | — | reading |
| R5 read `Doodskist`, `Coffin` | `t_494cde95` | specialist | — | reading |
| R6 read `Shark`, `Whale` | `t_7a0aea23` | specialist | — | reading |
| R7 read `Pirat`, `Mast`, `Trireme` | `t_63825008` | specialist | — | reading |
| R8 read `Skylift` | `t_6da3df48` | specialist | — | reading (G3 route) |
| R9 read `Wall`, `Werewolf` | `t_e6f9647e` | specialist | — | reading |
| R10 read `Dracula` | `t_d5604e7d` | specialist | — | reading |
| F fold R1-R10 into `file-formats.md`, open questions, `10-m2-summary.md` | `t_ed083ac0` | builder | R1-R10 | M2 findings (the only editor of the hot docs) |
| B1 `Zombie` (`engine/zombie.py`) | `t_540a8227` | builder | R1 | build, G2 |
| B2 `Bats` | `t_7153899b` | builder | R2, B1 | build, G2 |
| B3 `Mutant` | `t_6278b64d` | builder | R2, B2 | build, G2 |
| B4 `Doodskist`, `Coffin` (`engine/coffin.py`) | `t_c20ae103` | builder | R5, B3 | build, G2 |
| B5 `Mindbender` | `t_68c03749` | builder | R3, B4 | build, G2 |
| B6 `Werewolf` | `t_9a6f2f36` | builder | R9, B5 | build, G2 |
| B7 `Wall` | `t_418fafc7` | builder | R9, B6 | build, G2, G3 if it blocks |
| B8 `Rotator` | `t_fd8b4ef1` | builder | R4, B7 | build, G2, G3 if it carries |
| B9 `Dracula` | `t_ad80e137` | builder | R10, B8 | build, G2 |
| B10 `Shark` | `t_fe690fec` | builder | R6, B9 | build, G2 |
| B11 `Whale` | `t_9c23ba0d` | builder | R6, B10 | build, G2 |
| B12 `Mast`, `Trireme` (`engine/ship.py`) | `t_85a75363` | builder | R7, B11 | build, G2 |
| B13 `Pirat` | `t_aecb91f0` | builder | R7, B12 | build, G2 |
| B14 `Skylift` + its tape | `t_7429d7e5` | builder | R8, B13 | build, G2, G3 |
| B15 `Superpad` as a portal + hero-plane rule (§2.72.i) | `t_e1986979` | builder | F, B14 | build, G3 |
| B16 `Bret` on the quad primitive | `t_3e2b4cac` | builder | F, B15 | build, G2, G3 |
| B17 zoom-plane content of 8.0, 10.0 (§2.74) | `t_e14fea19` | builder | F, B16 | build, G2, G5 |
| B18 Airship kind 2 (12.1) | `t_d985605c` | builder | B1, B4, B17 | build, G3 |
| W1 wire 6.0 | `t_b8e71ab1` | builder | B1-B5, B18 | gates 6.0 |
| W2 wire 6.1 | `t_8dd76327` | builder | W1, B6, B7 | gates 6.1 |
| W3 wire 7.0 | `t_afc5aade` | builder | W2, B10-B12, B14 | gates 7.0, G4 `DEMO08N1` |
| W4 wire 7.1 | `t_1dbf4a72` | builder | W3 | gates 7.1 |
| W5 wire 8.0 | `t_01dd0992` | builder | W4, B13, B15-B17 | gates 8.0, G4 `DEMO09N1` (to tick 5045, Q135) |
| W6 wire 9.0 | `t_f57fee17` | builder | W5, B8, B9 | gates 9.0, G4 `DEMO10N1` |
| W7 wire 9.1 | `t_4eaa2d45` | builder | W6 | gates 9.1 |
| W8 wire 10.0 | `t_56b8790f` | builder | W7 | gates 10.0, G4 `DEMO11N1` |
| W9 wire 11.0 | `t_6b35a246` | builder | W8 | gates 11.0, G4 `DEMO12N1` |
| W10 wire 11.1 | `t_41c1e6b0` | builder | W9 | gates 11.1 |
| W11 wire 12.0 | `t_c79bbf6e` | builder | W10 | gates 12.0 |
| W12 wire 12.1 (Airship kind 2, world end) | `t_daac80bf` | builder | W11, B18 | gates 12.1 |
| CAP-a lift `MODELLED_LIMIT` to (12, 1) | `t_21b3eeeb` | builder | W12 | D17 (`cli.py`), whole-world gate run |
| PLAY the "HAUNTED" checklist block | `t_5798e00d` | builder | CAP-a | G7 |
| REC the maintainer's 12 recordings as tests | `t_81cc89b7` | builder | PLAY | **blocked (`needs_input`)**: his play and verdict |
| CAP-b `passed_gates` of `HAUNTED` | `t_e8a09574` | builder | REC | normal play reaches 12.1; the tag is his (D2) |
| E1 `Evil` reading 1/3 (frame, form 1) | `t_8a1b0045` | specialist | — | R2, D3 (M4) |
| E2 `Evil` reading 2/3 (forms 2, 3; the `ROCK`) | `t_ce043368` | specialist | — | R2, D3 (M4) |
| E3 `Evil` reading 3/3 (hits, defeat, the hand-over to the ending) | `t_3de58fa8` | specialist | — | R2, D3 (M4) |
| **B2** create M3's cards, then B3 | `t_6074c760` | lead | B1, F | the chain |

Why the build cards are chained: all 18 add a hook to `engine/level.py` (R10). The reading cards run in
parallel (priority: `Zombie`, `Skylift`, `Mindbender`, `Rotator` first; `Evil` last). The wiring chain
starts after B18 because the wiring cards own the census CSV and `docs/gates.md`. The sea levels (7.x) are the
first with `Shark`, `Whale` and `Trireme`; 8.0 and 10.0 are the zoom levels with `Superpad` and `Bret`. A
reading that ends "unread" blocks only its own build card (`needs_input`; D5: a gameplay object is never a
placeholder), and the other levels go on.

## 7. The map screen with more sections

What exists [M, `engine/mapscreen.py`, `engine/progress.py`; roadmap 57]: **21 stops are already in the
original's picture** (node = story section + 1, §2.66.b) and the unlocked set is `min(furthest, cap)` with
labels `LEVEL 1` … `LEVEL n` (`label_text`). The cap is `MODELLED_THROUGH`, `(5, 1)` today; so **the map
needs no new mechanism for more sections, only the cap lifted and four checks**:

1. **Right end of the picture (Q120 m):** it is painted to x 715 of 960; sections 17 and above in a 320-px
   view (15 and above in a 426-px view) travel to the unpainted part. The original has 320-px view and the same data, so the
   art is as the original made it; at widescreen (426 px) a clamp at `716 − view_w` shows the painted
   edge. *Recommended:* clamp the camera, no black bar.
2. **Labels:** `LEVEL 1` … `LEVEL 21`, two digits from 10: width of the panel text and the arrow keys must
   stay clear of the miniature (a bench for 21 nodes with the 426-px view).
3. **Unlock rule** (Q5 of roadmap 57: up to the furthest reached) is unchanged; the **debug unlock-all**
   already follows the cap. A section's end writes `furthest = section + 1` (never lowered, Q7).
4. **The top-right panel** (lives, lemmings, coins) is unchanged. Section 21 (`BONUS`) stays off the map: it
   is a hand-over from the selector (the 50-lemming rule, roadmap 58), as in the original.
5. **Time on the map:** a pan of 21 stops is the longest the screen has been; `scripts/bench_map.py` is
   re-run at 21 nodes in both view widths (G5).

## 8. Save format impact

Today: `SAVE_VERSION = 2`, one JSON per installation, fields `lives, coins, freed_lemmings, helmet,
spare_helmet, weapon_select, weapon_counts[6], furthest_section, bonus_cursor` (`save.py`) [M].
`furthest_section` is already clamped to **0 … 20** (`LAST_STORY_SECTION`), so **the 21 sections fit with no
change and no migration** [M]. The save is written at a section's end only (Q17 of roadmap 57), so the
longer levels need no mid-level state.

What 1.0 adds *(decided, D11)*:

- **`completed` (bool)** — the game's ending has been seen. Needs `SAVE_VERSION = 3` and the migration
  `{2: {"completed": False}}`; a version-2 file loads as "not completed", a version-3 file read by an older
  build is set aside by the existing "newer version" rule (never rewritten). A test per old version is the
  existing pattern (`_MIGRATIONS`).
- Nothing else: no per-level best, no checkpoints, no password. What the ending does to `furthest_section`
  is D9: leave it at 20, set `completed`, let New Game (`--new-game`, launcher "Start over") clear both.
- The **weapon counts' ceiling (99)** and the six slots are the original's; the new worlds' weapon pots
  (the flag-bit-0 `Pots` census: 22 in `HAUNTED`, 9 in `WEST`, 8 in `ED` [M, `file-formats.md`]) use the same
  six. No change.

## 9. Risks

| # | Risk | Why | Mitigation |
|---|---|---|---|
| R1 | ~~Three levels (8.0, 10.0, 19.0) with no known end~~ **closed** | a `Finish` lift in plane 6 / 18 / 11 (§2.72 [V + M]); D4 is not needed for them | left: that a player can walk there (Q129) |
| R2 | **The `Evil` boss** is 9 KB of unread code | the Airship took 2 reading + 3 build cards for ≤ 7.7 KB | 3 reading cards in M4 start early, in parallel with M2 (reading is cheap to start, build waits) |
| R3 | **The ending needs the demo replayer to be exact** for 155 s on 16.0 | the credits and `TheEnd` are timed on it | build the replayer in M0, prove it on 3.0 / 5.0 before 16.0 |
| R4 | **Five zoom-plane levels** | `VILLAGE`'s zoom rules were read with open items (Q110 c, i; Q111 b, c) | **read** (§2.74): the `VILLAGE` rule holds; what remains is the content of §2.74.e; budget two extra fix rounds there |
| R5 | **Frame time** | 1.0 and 1.1 (mean) and 3.2 (p99) were over budget in the sandbox; 7,200-px levels with 100 placements and 14 generators will cost more | G5 per level from M0; profile before M2 ends; the draw phase is the known cost |
| R6 | **Unknown roles** (`Smoke`, `Maja`, `Pile`, `Wall`) | 72 placements of `Smoke` and nothing in the docs | read first; if unread after one card, the ledger of §3.3 |
| R7 | **Hand-play volume**: 25 levels | the maintainer's time is the critical path | per-world checklist, one session a world; defects as cards |
| R8 | **Token and plan limits** | 140 cards, ~16 windows | cards park at a limit, never reassign; order M0→M4 keeps every stop shippable |
| R9 | **Clean-room:** `Lomax+` has facts but no licence | many objects are described in its code | cite facts with `[S#]`; never copy; the reading cards read `LOMAX.EXE` |
| R10 | **Hot files** | `engine/level.py` (3,200+ lines) takes every new object | one module per object family (the `airship.py` / `flower.py` pattern); a `hotspot:` comment on the first card that touches it twice |

## 10. Not in 1.0

The password and the continue screen (roadmap 57 §4); the `Lomax+` editor ideas; a new-game-plus; mid-level
saves; any bonus level change; `Zoom Colors` meaning beyond what the original code does; the unused disc
tracks; multi-language text beyond what the install provides; any asset or art not read from the user's
install; a release, tag or version bump (the maintainer's).

## 11. Decisions and open questions

### 11.1 Decisions (maintainer, 2026-12-29: "Do recommended"; Q4 = **no**; D19–D21 on 2026-12-30)

The first draft of this page (PR #393) asked 18 questions. The maintainer answered **"Do recommended"** to 1–17
(the recommended answer was *yes* in every case except Q4, whose recommended answer was *no*); 18 (logging)
was settled with the logging decisions (roadmap 61 §7). They bind the milestones of §6.

| D | Decision | Effect |
|---|---|---|
| D1 | **1.0 = all 39 story levels (0.0–20.1) play, the last boss runs the original ending, the map and save cover all 21 stops, gates G1–G6 pass, and the maintainer hand-plays every world** | §1 |
| D2 | Worlds ship one at a time as pre-1.0 releases **the maintainer tags** (`HAUNTED`, `WEST`, then `ED` + ending), M0/M1 first | the ladder of §6 is the cut line |
| D3 | Order `HAUNTED → WEST → ED`; the reading of the three Exit-less levels and of the `Evil` boss starts early, in parallel | M1, M4 reading cards |
| D4 | **If the end of 8.0, 10.0 or 19.0 cannot be read, no invented [H] end rule: the world blocks and the maintainer is asked** | R1; the first reading card of M1 |
| D5 | No invented art; an object with no readable draw is hidden and ledgered; a *gameplay* object is never a placeholder in a level called done | §3.3 |
| D6 | Frame gate: 60 fps with sprite upscaling **off and 2×**, at **16:9 (426 px) and 320 px**, mean ≤ 14 ms and p99 ≤ 20 ms in the sandbox, then on the maintainer's machine | G5 |
| D7 | The 12 `DEMOS/` recordings of playable levels are read at test time from a `DEMOS/` folder (opt-in, never committed; the sandbox copy, since his install has none), proved first on 2.1, 3.0, 5.0 | G4, §5.3 |
| D8 | Our own input tapes (integers, about 60) are committed as test data | G3 |
| D9 | After the ending: the original ending replay and credits, then the title; `completed` is set; `furthest_section` stays 20; New Game resets both | §8 |
| D10 | Credits text is read from the maintainer's `LOMAX.EXE` at run time, never committed | §4 |
| D11 | Save version 3 adds only `completed`, with a migration from version 2 | §8 |
| D12 | The original idle-title demo rotation is switched on after M4, switchable in the config | M4; off in installs without `DEMOS/` |
| D13 | Map: at sections 15–20 the camera is clamped to the painted 716 px at both widths | §7 |
| D14 | About 24 machine-code reading cards go to `specialist`; everything else to `builder` | §6 |
| D15 | One checklist block and one hand-play session per world | G7 |
| D16 | Keep the whole plan (~140 cards); the world ladder is the cut line | §6 |
| D17 | `--modelled-through` and the launcher's debug start extend to 20.1 world by world as each passes its gates; normal play stops at the last passed world | M5 |
| D18 | Logging first, so hand-play reports arrive with logs (settled by roadmap 61 §7) | §5.1b |
| D19 | The engine-side M0 cards (replayer core, tape runner, draw audit) start at once, in parallel with L6–L7; only the CLI `replay` command waits for L7 (Q19, as recommended) | §6 M0 |
| D20 | **No `DEMOS/` copy is requested from the maintainer** (his install has none). G4 uses the sandbox copy; the attract rotation stays off without `DEMOS/` and is never required (Q20, his answer) | §5.3, G4, D12 |
| D21 | B0 (`t_5eaec7f3`) creates **M0 and M1 together** (about 16 cards); M2's cards only after M1's findings are merged (Q21, as recommended) | §6 |

### 11.2 Open questions

None. Q1–Q21 are all decided (D1–D21); the first draft's numbering is kept in the decision ids.

## 12. Reproduce every number

All read-only on a retail install; names and integers only. `PYTHONPATH=src`, `$G` = the game folder.

```text
python3 -m lomax_modern cdinfo --levels --game-dir "$G"     # the 47 sub-levels, planes, cues, fades
python3 /path/to/census_all.py "$G"                          # §2, §3: load_level(...).placement_report for all 47
```

`census_all.py` (kept outside the repository; 25 lines): for each `(section, sub-level)` of
`exe_tables.read_section_table(G/"LOMAX.EXE")`, `sections.resolve_level` → `load_level(world, playfield,
backdrop_planes, variant_key)`, then the counts of `Level.gnmy` names, `placement_report.drawn / hidden_count /
missing` and the plane size. Handler VAs: the 89-name table at `0x464650` and the handler table at `0x4647B8`
(§2.10.a), the size = the next distinct VA in the table (an upper bound). Demo names: `ls "$G/DEMOS"` and
the `DEMO%02dN%d` rule of §2.10.b. Cue table: §2.34.c. Counts of traversal objects: the `names` of each
level, summed over sections 6–20.

**Note on §2.1.** `MAP` (22) and `TITLE` (23) report "missing" objects in this census because their placements
(`Little Hero`, `Map Control`, `TitleControl`, …) are driven by the map and title screens (roadmaps 57 and
59), not by the level loader. Not a gap [H].

**Not verified here.** Nothing was seen in a running `LOMAX.EXE`; no level of 6–20 was run by the engine
(its objects have no handler); the handler sizes are upper bounds; the card and window counts are
judgements; the role column of §3.1 is the object's **name only**, not read behaviour, except where a
section is cited.
