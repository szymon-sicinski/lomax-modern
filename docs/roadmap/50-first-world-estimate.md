# 50. Reworking the whole first world — census and estimate

> **Status: proposed — planning only.** No code, no implementation card. Written
> against `main` = `5dc377a` (2026-12-08), card FL65. Every number marked **[M]**
> was produced on the maintainer's retail install through `LOMAX_GAME_DIR`
> (read-only; names, integers and handler addresses only — no game bytes, no
> text from `GAME.TXT`, no hashes); the commands are in [§9](#9-reproduce-every-number).
> The raw census is [`../research/data/first-world-census.csv`](../research/data/first-world-census.csv)
> (629 rows: one per sub-level × object name).
>
> Grades: **[V]** an instruction in `LOMAX.EXE` carries it (cited in
> [`../file-formats.md`](../file-formats.md)), **[M]** measured by a command in §9,
> **[derived]** arithmetic on graded numbers, **[H]** a judgement or guess.
> The card counts and day counts in §6–§8 are **[H]** built on [M] inputs: they
> are an estimate, not a measurement. No cost figures appear here, by request.

## Contents

1. [Uncertainties first](#1-uncertainties-first)
2. [The numbers in one table](#2-the-numbers-in-one-table)
3. [Defining "the first world"](#3-defining-the-first-world)
4. [The census](#4-the-census)
5. [What each new object and mechanic needs](#5-what-each-new-object-and-mechanic-needs)
6. [The estimate, in cards](#6-the-estimate-in-cards)
7. [Throughput observed in this project, and the calendar](#7-throughput-observed-in-this-project-and-the-calendar)
8. [Critical path, decisions, risks, and the "second demo" cut](#8-critical-path-decisions-risks-and-the-second-demo-cut)
9. [Reproduce every number](#9-reproduce-every-number)

---

## 1. Uncertainties first

| # | Uncertainty | Why it matters | How big |
|---|---|---|---|
| U1 | **What "first world" means.** The executable has no world grouping; sections 0–5 are the first group only by inference (§3). | Option B (the `MEDIEVAL.WLD` levels only) drops 3 levels; option C adds the map and the bonus levels. | About −8 to −15 cards for B, +6 to +17 for C (§6.3). |
| U2 | **29 of the 33 object names new to the engine have no section in `file-formats.md`.** `Finish` (§2.10.b) and `ScrollMap` (§2.11.b) are documented; `Water` (death rule, §2.10.d) and `ForceScrolling` (camera rule, §2.11.f) only for the rule that touches the hero or the camera; the `Tonn`/`Barr` handlers appear only as a speed constant (§2.9) and a hit-test caller (§2.14.a). | A handler's behaviour is unknown until a specialist reads it. The per-name cost (1 note + 1–2 builders) is an extrapolation from L1's 15 names, not a measurement of these 31. | The largest single error term: ±25 cards. |
| U3 | **`Airship` (section 5.1) is the biggest unread handler**: the next-address span is ≤ 7,712 bytes [M], four times a typical handler. `Pinball`, `Lock`, `Obstacle`, `EndSpikes` and `ForceScrolling` belong to the same finale level. **[Read by LV-28, `file-formats.md` §2.63: not a multi-phase boss in the code sense but a two-form loop; 5.1 builds no `Pinball`.]** | If it is a multi-phase boss, 5.1 alone could cost 15+ cards, not the 8–13 budgeted. | +5 to +10 cards. |
| U4 | **How sections 2.1 and 5.1 end.** Neither has an `Exit` or a `Finish` [M] (§4.3). | The level-sequencing card (C1) assumes `Exit`/`Finish` end every level; two of 14 do not. Q86. | Adds 1 specialist card now, a builder card if the answer is exotic. |
| U5 | **Our "tested" is tested on L1.** Behaviour is selected by object name, so the engine runs every sub-level (14/14 ran 900 ticks, exit 0, §4.5 [M]), but no real-game test pins another level's behaviour, and the draw tables (`PLACEMENT_IDLE_CLIPS`) were built from L1's clips. | A "tested" role may still need per-world fixes (palette slots, clip tags, the `VILLAGE` bank). The estimate carries one loader-generalisation item (C3) for this, not a per-role one. | ±5 cards. |
| U6 | **Throughput is a 18-day sample dominated by small docs and feature cards**, and the Claude weekly limit, not the card count, sets the calendar (§7). The git-observed rate and the token-audit rate (~2.5 working days per weekly limit window) disagree by a factor of 2–3 and were not reconciled in this card. | Calendar and "weekly limit windows" differ by 2–3× depending on which one is right. | 2–6 windows vs 5–13 windows for the same card count. |
| U7 | **Maintainer decisions not yet taken**: map screen in or out, weapon pickups in or out, bonus levels in or out, fidelity of the finale (§8.2). | Each is worth 6–11 cards. | See §6.3. |
| U8 | **The census counts placements, not behaviours.** A `Barrel` placement may be a harmless prop or a rolling hazard; only reading the handler tells. | Placement totals (e.g. 70 `Spikes`, 44 `Barrel`) overstate effort for props and understate it for multi-state objects. | Not quantifiable before the notes are written. |

---

## 2. The numbers in one table

Sub-levels in the original's own table [M, §9 (a)]: **47** in 24 sections; 44 of them are playable levels (the other 3 are `MAP` ×1 and `TITLE` ×2).
The engine plays **1** of them today (section 0, sub-level 0).

| Scope | Sub-levels | New object names | Specialist cards | Builder cards | Fix/QA cards | **Total cards** | Work-session days | Weekly-limit windows |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Second demo, cut:** section 0 only (3 levels; L1 + 2 new), no weapon pickups, no music transitions | 3 | 8 | 10–15 | 19–26 | 7–17 | **36–58** | 5–12 | 1–5 |
| **Second demo, wider:** sections 0–1 (6 levels, `MEDIEVAL` only), same cuts | 6 | 17 | 17–24 | 28–37 | 8–27 | **53–88** | 7–18 | 2–8 |
| **Most likely "first world" (option A):** sections 0–5, 14 sub-levels (`MEDIEVAL` + `VILLAGE`) | 14 | 31 | 31–45 | 50–68 | 14–46 | **95–159** | 12–31 | 2–13 |
| Option A + the map screen and section selector | 14 | 31 | 33–47 | 53–71 | 15–47 | **101–165** | 12–32 | 2–13 |
| Option A + map + the 50-lemming bonus section (21) | 19 | 31 | 35–50 | 57–77 | 17–49 | **109–176** | 13–35 | 3–14 |

*Days* = work-session days (days on which cards merge), range from the optimistic rate to the pessimistic rate of §7.2. *Windows* = weekly-limit windows, range from the git-observed burst length (6 working days per window, low end) to the token-audit burn rate (2.5 days per window, high end). Both are **[H]**; §7.3 explains the factor.

**The one-sentence answer.** Reworking the first world is a project about the size of what has been done so far: **~95–160 cards, ~12–31 working days, ~2–13 weekly-limit windows** depending on which throughput figure is right, with the cost dominated by **31 object names the engine has never seen** (350 of the 868 non-L1 placements, 40%) rather than by the 14 levels themselves.

---

## 3. Defining "the first world"

### 3.1 What the executable says

| Statement | Source | Grade |
|---|---|---|
| The section table has **24** entries (stride 24 bytes at VA `0x466450`); each names a world file and 1–5 sub-levels, each a playfield plane plus shared backdrop planes. | plan 47 §1.2, `exe_tables.py`; re-run `cdinfo --levels` | [V] + [M] |
| Sections 0–5 use `MEDIEVAL.WLD` (0, 1, 3, 5) and `VILLAGE.WLD` (2, 4) — **14 sub-levels** (3+3+2+3+1+2). Sections 6–12 are `HAUNTED` (7 sections, 12 sub-levels), 13–17 `WEST` (5 sections, 8), 18–20 `ED` (3 sections, 5), 21 `BONUS` (5), 22 `MAP` (1), 23 `TITLE` (2). | `cdinfo --levels` | [M] |
| Progress is **linear by section index**: a `Finish` lift raises banner kind 4, which adds 1 to the *story section* `0x4645C8` and returns to `MAP`; the selector then loads that section. There is no node table: `0x466410` is the attract-demo playlist. | file-formats §2.10.a (5), §2.10.b | [V] |
| The story section is only advanced while the world-file index is ≤ 4 (`MEDIEVAL`…`ED`), so `BONUS`, `MAP` and `TITLE` loads never move it. | file-formats §2.10 table | [V] |
| The **last sub-level of sections 5, 12, 17, 20** carries the cues `EOL2`, `EOL1`, `EOL3`, `SHOWDOWN` — the only four cues of that kind. They end the section groups 0–5, 6–12, 13–17, 18–20. | file-formats §2.34.b–c | cue [V]; "end of world / boss" reading [H] |
| The `MEDIEVAL` cues `MEDI1`–`MEDI3` and `AMAZON2` are used only by sections 0–5; `HAUNTED1–3` by 6–12; `WESTWLD1–3` by 13–17; `EDWRLD1–2` by 18–20. | file-formats §2.34.c | [M] |
| `BONUS` (section 21) is entered from the selector when a flag set by the 50-lemming rule is on; its sub-level cycles 0…4 through `0x59F178`. | file-formats §2.10.a (2), §2.23.f | [V] |

Nothing in the executable says "world 1". The grouping above is the only one the data supports: four end-of-world cues partition the 21 story sections into **0–5, 6–12, 13–17, 18–20**, and each group's world files and tracks differ.

### 3.2 The options

| Option | Content | Sub-levels | Verdict |
|---|---|---:|---|
| **A (estimated here)** | Sections 0–5: three `MEDIEVAL` sections, two `VILLAGE` sections, the end-of-world level 5.1 | 14 | Most likely: matches the cue partition and the story order. The maintainer's recording shows a `VILLAGE`-looking sunset level next to the `MEDIEVAL` ones (plan 47 §1.3, [H] on the section number), which fits the table's interleaving. |
| B | Every sub-level of `MEDIEVAL.WLD` (sections 0, 1, 3, 5) | 11 | Reading "first world" as "first world *file*". Ignores that the player meets `VILLAGE` in between; drops 3 levels and the 4 names that occur only in `VILLAGE` (`Bridge`, `Boulders`, `Clock`, `Zoom Colors`). About −8 to −15 cards from A, and a hole in the story order. |
| C | A + the map screen + the bonus section | 14 (+ map, + 5 bonus) | The full shipped first-world experience (§6.3). |
| D | The first section only (sections 0) | 3 | The smallest meaningful demo (§8.4). |

The rest of the document estimates **A** and gives the deltas for B, C and D.

### 3.3 What is *not* part of the first world

`TITLE` (23), password and continue screens, and the attract demos are not levels. The **map** (22) and **bonus** (21) are separate and priced separately (§6.3); the map is between every two levels, so a first world without it needs a stand-in (e.g. direct `Finish` → next section).

---

## 4. The census

### 4.1 Per level

Sizes are the playfield plane in pixels; "(+N)" = backdrop planes. Status counts are placements: **tested** = the engine models the role and a unit or real-game test names it (module and card in the CSV, `engine_ref`); **partly** = modelled with an `[H]` the docs record; **not modelled** = the engine has no code, and the `slice` census prints the placement as *missing* [M, cross-checked: the "missing" count of every level equals its not-modelled count, ±1 for `ScrollMap`/`Parallax` counted as hidden or missing, §9]. No role is "drawn only (static)": the slice census draws nothing for an unmapped name.

| Level | World file | Plane (+ backdrop) | Size px (w × h) | Placements | tested | partly | not modelled | New names (not in L1) |
|---|---|---|---|---:|---:|---:|---:|---|
| 0.0 | MEDIEVAL | 0 (+3) | 3168 × 640 | 52 | 50 | 2 | 0 | — |
| 0.1 | MEDIEVAL | 1 (+3) | 6352 × 528 | 74 | 58 | 4 | 12 | Ballon, Foreground, Loose tree, Mega platform |
| 0.2 | MEDIEVAL | 2 (+3) | 5152 × 704 | 105 | 79 | 1 | 25 | Falling tree, Finish, Foreground, Loose tree, Mega platform, Seesaw tree, Vissekop, Water |
| 1.0 | MEDIEVAL | 3 (+3) | 6400 × 368 | 43 | 14 | 1 | 28 | Blowfish, Boot, Kippfelsen, Loose tree, Seesaw tree, Tonnetje, Tumble, Turm, Water |
| 1.1 | MEDIEVAL | 4 (+3) | 4768 × 448 | 34 | 20 | 1 | 13 | Blowfish, Foreground, Kippfelsen, Seesaw tree, Swing, Tonnetje, Tumble, Water |
| 1.2 | MEDIEVAL | 5 (+3) | 3728 × 800 | 108 | 68 | 1 | 39 | Finish, Flower, Foreground, Spikes, Swing |
| 2.0 | VILLAGE | 0 (+3) | 4880 × 384 | 32 | 10 | 2 | 20 | Barrel, Boulders, Bridge, Clock, ScrollMap, Zoom Colors |
| 2.1 | VILLAGE | 2 (+10) | 960 × 352 | 10 | 3 | 2 | 5 | Bridge, Flower, Foreground, ScrollMap, Zoom Colors |
| 3.0 | MEDIEVAL | 6 (+3) | 704 × 2112 | 112 | 71 | 1 | 40 | Barrel, Mega platform, Pole, Spikes |
| 3.1 | MEDIEVAL | 7 (+3) | 800 × 1360 | 112 | 53 | 1 | 58 | Barrel, Foreground, Mega platform, Pole, Spikes, Tonnetje |
| 3.2 | MEDIEVAL | 8 (+3) | 3840 × 640 | 96 | 64 | 1 | 31 | Barrel, Blowfish, Bubble, Finish, Foreground, Magic box, Spikes, Vissekop, Water |
| 4.0 | VILLAGE | 11 (+3) | 1200 × 2928 | 74 | 37 | 2 | 35 | Ballon, Bridge, Finish, Flower, Mega platform, ScrollMap, Swing, Zoom Colors |
| 5.0 | MEDIEVAL | 9 (+3) | 832 × 2720 | 58 | 17 | 3 | 38 | Barrel, Loose tree, Magic box |
| 5.1 | MEDIEVAL | 10 (+2) | 896 × 384 | 10 | 2 | 2 | 6 | Airship, EndSpikes, ForceScrolling, Lock, Obstacle, Pinball |

Notes on the table.

- **Four levels are tall** (3.0: 704 × 2112, 3.1: 800 × 1360, 4.0: 1200 × 2928, 5.0: 832 × 2720). They are the only places where the vertical camera, the pit rule and the vertical-scroll parallax carry the level (item C4). L1 is 3168 × 640.
- **Section 2.1** (`VILLAGE`, 960 × 352, 10 placements, 10 backdrop planes) is a small room with no `Exit` and no `Finish`; **5.1** (896 × 384, 10 placements) is the finale with none either (§4.3, Q86).
- 14 levels hold **920** placements; **350** (38%) belong to names with no engine code, **24** (3%) to partly modelled roles (`Music`, `Parallax`, `ScrollMap`). Excluding L1 itself: 868 placements, 350 unmodelled.

### 4.2 Distinct roles across the world

48 distinct names occur in the 14 levels: **13 tested**, **3 partly**, **32 not modelled**. L1's 15 names are all modelled or partly; **33 names are new to the engine** (counting `Mega platform`/`Mega Platform` as one: the game's names differ in case between levels, but the handler is the same). "Code span" is the distance to the next-higher handler start in the 89-entry table at `0x4647B8` [M]: an upper bound on the handler, because shared helpers sit in the gap; `Zomb`'s 11,472 includes the hero's weapon code (§2.14.a).

| Name | Levels (of 14) | Placements | In L1? | Engine status | Handler VA | Code span ≤ bytes | VA in file-formats.md (hits) | Size class (new work) |
|---|---:|---:|:-:|---|---|---:|---:|:-:|
| Start | 14 | 14 | yes | tested | `0x42a780` | 48 | 6 | — |
| Generator | 13 | 103 | yes | tested | `0x42d0d0` | 912 | 2 | — |
| Pots | 13 | 77 | yes | tested | `0x42bee0` | 4592 | 9 | — |
| Revive | 11 | 15 | yes | tested | `0x427760` | 1872 | 3 | — |
| Ufos | 9 | 14 | yes | tested | `0x427300` | 832 | 3 | — |
| Beestjes | 8 | 204 | yes | tested | `0x4270a0` | 608 | 3 | — |
| Exit | 8 | 8 | yes | tested | `0x427670` | 240 | 5 | — |
| Henchlemming | 7 | 59 | yes | tested | `0x42dd70` | 624 | 5 | — |
| Lorock | 6 | 8 | yes | tested | `0x4339b0` | 1312 | 6 | — |
| Moneybag | 6 | 10 | yes | tested | `0x428190` | 1488 | 5 | — |
| Thief | 5 | 5 | yes | tested | `0x4249d0` | 1376 | 4 | — |
| Jumppad | 4 | 14 | yes | tested | `0x433ed0` | 336 | 2 | — |
| Rope | 4 | 15 | yes | tested | `0x429f60` | 2080 | 3 | — |
| Music | 14 | 14 | yes | partly | `0x423a60` | 80 | 4 | — |
| Parallax | 4 | 7 | yes | partly | `0x42d460` | 1344 | 4 | — |
| ScrollMap | 3 | 3 | no | partly | `0x42b670` | 2160 | 3 | — |
| Foreground | 7 | 7 | no | not | `fallback 0x434060` | — | 0 | S |
| Barrel | 5 | 44 | no | not | `0x42dfe0` | 464 | 1 | S |
| Mega platform | 5 | 27 | no | not | `0x429a90` | 1232 | 0 | S |
| Finish | 4 | 4 | no | not | `0x42a7b0` | 3776 | 1 | — |
| Loose tree | 4 | 17 | no | not | `0x429520` | 512 | 0 | S |
| Spikes | 4 | 70 | no | not | `0x427060` | 64 | 0 | S |
| Water | 4 | 4 | no | not | `0x4317f0` | 2448 | 2 | M |
| Blowfish | 3 | 3 | no | not | `0x425fb0` | 464 | 0 | S |
| Bridge | 3 | 23 | no | not | `0x432c20` | 1712 | 0 | S |
| Flower | 3 | 28 | no | not | `0x424f30` | 2128 | 0 | S |
| Seesaw tree | 3 | 10 | no | not | `0x4290d0` | 464 | 0 | S |
| Swing | 3 | 14 | no | not | `0x425780` | 2096 | 0 | S |
| Tonnetje | 3 | 6 | no | not | `0x426a10` | 1616 | 1 | S |
| Zoom Colors | 3 | 3 | no | not | `0x427640` | 48 | 0 | S |
| Ballon | 2 | 2 | no | not | `0x429720` | 880 | 0 | S |
| Kippfelsen | 2 | 11 | no | not | `0x431470` | 896 | 0 | S |
| Magic box | 2 | 32 | no | not | `0x4221c0` | 1408 | 0 | M |
| Pole | 2 | 10 | no | not | `0x434020` | — | 0 | S |
| Tumble | 2 | 3 | no | not | `0x432950` | 720 | 0 | S |
| Vissekop | 2 | 7 | no | not | `0x428760` | 848 | 0 | S |
| Airship | 1 | 1 | no | not | `0x41a450` | 7712 | 0 | L |
| Boot | 1 | 5 | no | not | `0x432180` | 720 | 0 | S |
| Boulders | 1 | 2 | no | not | `0x428ab0` | 1568 | 0 | S |
| Bubble | 1 | 4 | no | not | `0x421ca0` | 1312 | 0 | S |
| Clock | 1 | 1 | no | not | `0x4337e0` | 464 | 0 | S |
| EndSpikes | 1 | 1 | no | not | none: made by the Airship by name (§2.62); the placement is inert | — | 0 | S |
| Falling tree | 1 | 4 | no | not | `0x4292a0` | 640 | 0 | S |
| ForceScrolling | 1 | 1 | no | not | `0x41c270` | 448 | 3 | S |
| Lock | 1 | 1 | no | not | `0x41a3d0` | 128 | 0 | S |
| Obstacle | 1 | 1 | no | not | none: made by the Airship by name (§2.62); the placement is inert | — | 0 | S |
| Pinball | 1 | 1 | no | not | `0x41e190` | 1440 | 0 | S |
| Turm | 1 | 3 | no | not | `0x432620` | 816 | 0 | S |

**Handlers with no table entry.** *(Later reading: 123 `Foreground` placements in 21 sub-levels counting every active plane, and `Obstacle`, `EndSpikes` and `Onmogelijk` carry flag `0x2000` and never reach the fallback; [file-formats.md](../file-formats.md) §2.73.)* `Foreground` (70 playfield-plane placements in 21 levels game-wide, 7 placements in this world), `Obstacle`, `EndSpikes`, `Geld`, `Onmogelijk` do not match the first four letters of any of the 89 handlers, so the original uses its unknown-name fallback `0x434060` (§2.8, "index −1 → `0x434060`") [V reading, M on the names]: they have **no behaviour of their own**. The reading that `Foreground` is a drawn layer is [H]. **Corrected by LV-27 (`file-formats.md` §2.62.e):** `Obstacle` and `EndSpikes` are not props that other handlers test: their 5.1 placements carry flag `0x2000` (never spawned) and the **Airship creates both by name** (`0x41B069`, `0x41BC1B`), so the fallback `0x434060` is not reached for them in 5.1.

### 4.3 What ends each level

| Ends with | Sub-levels | Count | Engine |
|---|---|---:|---|
| `Exit` (last 50 px of the plane at the Exit's height, §2.10.b) | 0.0, 0.1, 1.0, 1.1, 2.0, 3.0, 3.1, 5.0 | 8 | Fires; the advance to the next sub-level is **not wired** (`slice` prints "next level: none") |
| `Finish` lift (Up held, banner kind 4, §2.10.b) | 0.2, 1.2, 3.2, 4.0 | 4 | **Not modelled** |
| Neither | 2.1, 5.1 | 2 | Unknown: **Q86** |

### 4.4 Pots, items and weapons in this world

`Pots` placements by content `p1` (§2.25.b; negative = that many coins; 0 = `HELM`; 1 = `UP`; 2–7 = weapon `p1 − 2`) over the 14 levels [M, `pots` script in §9]:

| `p1` | Meaning | Pots | In levels |
|---|---|---:|---:|
| 0 | helmet | 31 | 12 |
| −4, −5, −6, −8 | 4 / 5 / 6 / 8 coins | 3, 7, 3, 6 | 2, 5, 3, 3 |
| 1 | `UP` (extra life item) | 9 | 4 |
| **3** | **weapon 1** (the held glide / high jump, §2.14.f) | **4** | 4 |
| **5** | **weapon 3** (selection 3: no consumer read yet) | **14** | 3 |
| 2, 4, 6, 7 | other weapons (bomb, helicopter, …) | 0 | 0 |

So weapons 2 (bomb), 0 (helicopter), 4 and 5 stay **unreachable in the whole first world** — FL15's "unreachable" verdict holds for them — but **weapons 1 and 3 are reachable in 6 sub-levels** (0.2, 1.1, 1.2, 3.0, 3.1, 4.0 — 18 pots). That is the C6 item. Pots with the one-time gate (flag `0x1`): 14 in 3.0 and 10 in 3.1 (gate modelled, `hits.pot_withheld`).

### 4.5 Does the engine survive them?

`slice --section S --sublevel K --ticks 900 --skip-entry` with the built-in input script, for all 14 [M]: every run exits 0 with "run exit: clean". The hero reaches the exit in none: 7 end with `game over` (the script falls into places the missing platforms, water and ground objects would cover), 7 end after 900 ticks without result. Headless frame time on the unmodified engine (`scripts/bench_play.py`, 300 ticks): 0.0 5.8 ms, 0.2 5.3 ms, 3.0 6.3 ms, 4.0 5.9 ms mean per frame (60 Hz budget 16.7 ms); worst frame 8.6 ms (0.0), 40 ms (0.2), 44 ms (3.0), 29 ms (4.0) in the first 300 ticks (the cause, e.g. cache fills, was not diagnosed). The unmodelled objects will add draw and tick cost, so performance is a **watch item, not a risk yet** (§8.3).

---

## 5. What each new object and mechanic needs

### 5.1 Objects

Costs are cards, as `low–high`; one **specialist** card is a disassembly note (a section of `file-formats.md` with known-answer values), one **builder** card is the engine implementation with tests, **fix/QA** is the rework after review or playtest. **Size class** follows the card's definition: S ≈ one note + one builder (2–3 cards), M = 3–5, L = a subsystem (5+). "Depends on" lists the cross-cutting items of §5.2.

| Name | Levels | Placements | Specialist | Builder | Fix/QA | Class | Depends on |
|---|---:|---:|---:|---:|---:|:-:|---|
| Ballon | 2 | 2 | 1–1 | 1–1 | 0–1 | S | C1, C3, C4 |
| Foreground | 7 | 7 | 1–1 | 1–1 | 0–1 | S | C1, C3, C4 |
| Loose tree | 4 | 17 | 1–1 | 1–1 | 0–1 | S | C1, C3, C5, C4 |
| Mega platform | 5 | 27 | 1–1 | 1–2 | 0–1 | S | C1, C3, C5, C4 |
| Falling tree | 1 | 4 | 0–1 | 1–1 | 0–0 | S | C1, C3, C5 |
| Seesaw tree | 3 | 10 | 0–1 | 1–1 | 0–1 | S | C1, C3, C5 |
| Vissekop | 2 | 7 | 1–1 | 1–2 | 0–1 | S | C1, C3 |
| Water | 4 | 4 | 1–2 | 1–2 | 1–1 | M | C1, C3 |
| Blowfish | 3 | 3 | 1–1 | 1–1 | 0–1 | S | C1, C3 |
| Boot | 1 | 5 | 1–1 | 1–1 | 0–1 | S | C1, C3, C5 |
| Kippfelsen | 2 | 11 | 1–1 | 1–1 | 0–1 | S | C1, C3, C5 |
| Tonnetje | 3 | 6 | 1–1 | 1–2 | 0–1 | S | C1, C3, C5, C4 |
| Tumble | 2 | 3 | 0–1 | 1–1 | 0–0 | S | C1, C3, C5 |
| Turm | 1 | 3 | 0–1 | 1–1 | 0–1 | S | C1, C3, C5 |
| Swing | 3 | 14 | 1–1 | 1–2 | 0–1 | S | C1, C3, C5, C4 |
| Flower | 3 | 28 | 1–1 | 1–1 | 0–1 | S | C1, C3, C5, C4 |
| Spikes | 4 | 70 | 1–1 | 1–1 | 0–1 | S | C1, C3, C4 |
| Barrel | 5 | 44 | 1–1 | 1–1 | 0–1 | S | C1, C3, C5, C4 |
| Boulders | 1 | 2 | 1–1 | 1–2 | 0–1 | S | C1, C3 |
| Bridge | 3 | 23 | 1–1 | 1–2 | 0–1 | S | C1, C3, C5, C4 |
| Clock | 1 | 1 | 0–1 | 1–1 | 0–0 | S | C1, C3 |
| Zoom Colors | 3 | 3 | 0–1 | 1–1 | 0–0 | S | C1, C3, C4 |
| Pole | 2 | 10 | 1–1 | 1–2 | 0–1 | S | C1, C3, C5, C4 |
| Bubble | 1 | 4 | 1–1 | 1–2 | 0–1 | S | C1, C3 |
| Magic box | 2 | 32 | 1–2 | 1–2 | 0–1 | M | C1, C3, C4 |
| Airship | 1 | 1 | 3–4 | 3–5 | 1–2 | L | C1, C3, C5 |
| EndSpikes | 1 | 1 | 0–1 | 1–1 | 0–0 | S | C1, C3 |
| ForceScrolling | 1 | 1 | 0–0 | 1–1 | 0–1 | S | C1, C3 |
| Lock | 1 | 1 | 0–1 | 1–1 | 0–0 | S | C1, C3 |
| Obstacle | 1 | 1 | 0–1 | 1–1 | 0–0 | S | C1, C3 |
| Pinball | 1 | 1 | 1–1 | 1–2 | 0–1 | S | C1, C3 |

Reading the table.

- **Disassembly available:** none of these names has a section of its own in `file-formats.md`; the VA hit counts in §4.2 show at most a passing mention (`Water` 2, `ForceScrolling` 3). **All of them except `Finish`, `ScrollMap` and `ForceScrolling` need a specialist note** (the ledger still gives `Water` and `ForceScrolling` a small one); the method (name index → `0x4647B8[index]` → objdump) is documented and proven on L1's 15.
- **`Spikes`** has the smallest handler (64 bytes) and 70 placements in four levels: if its handler is only a hit-box that reuses the hero's hurt path (§2.27, FL42), it is S. Its count (70) makes it the most-seen unmodelled object after `Barrel` (44) and `Flower` (28).
- **The platform family** (`Mega platform`, the three `… tree` handlers, `Bridge`, `Swing`, `Kippfelsen`, `Boot`, `Turm`, `Tumble`, `Tonnetje`, `Barrel`, `Pole`, `Flower`: 14 names, 205 placements, 12 of the 14 levels [M]) is the bulk of the work and shares one prerequisite, **C5 — the hero standing on, carried by or pushed by an object**. L1 has none (its ground is tile collision, the `Jumppad` and `Rope` only launch or hold). The original's movement row 8 ("pushing an object") is already noted as unmodelled in `entities.py`. Doing C5 once, first, is what keeps the 14 names from costing 14 L cards.
- **`Airship` + `Pinball` + `Lock` + `Obstacle` + `EndSpikes` + `ForceScrolling` (5.1)** is one level that exercises the camera rule (`ForceScrolling`, documented in §2.11.f) with a 7.7 KB handler: treat it as one L subsystem.
- **`Water`** has a documented death rule (§2.10.d: feet 30 px below the view while state `0x200` is set, clip `DROW`) but the placement's own behaviour (2,448-byte handler) is unread.
- **`Magic box`** (32 placements, 24 of them in 5.0 and 8 in 3.2) was the least understood name. **Read by LV-22 (§2.61, 2026-12-22): it is a cannon the hero drops into and is fired from, not a container or a bonus trigger; it does not couple to C13 (the bonus section).**

### 5.2 Cross-cutting work

| ID | Item | Disassembly already available | Size | Depends on | Notes |
|---|---|---|:-:|---|---|
| C1 | **Level sequencing**: `Exit` → next sub-level (walk-in at x = −100, §2.10.b), `Finish` lift and banner, advance to the next section | **Yes**: §2.10.a–b, §2.20, §2.34.f [V] | M | — | Unblocks every multi-level test. The slice has no "next level" today. |
| C2 | **Persistence between levels**: lives, coins, the freed-lemming count, helmet, spare helmet, the bonus flag `0x59E75C`/`0x59F170`, respawn globals | **Partly**: §2.10 globals, §2.14.f helmet writers (restore on entry `0x40F753`), §2.23.f bonus | M | C1 | Needs one specialist read of the rebuild `0x40F670` for what survives. |
| C3 | **Generalise the loaders beyond L1**: `PLACEMENT_IDLE_CLIPS` (keyed by name, built from L1), per-world sprite banks (`VILLAGE`), palette slots per art type (§2.11.e, §2.24.c), HUD per world | **Partly**: §2.11.e/§2.24.c measure L1's slots | M | — | The 4 `VILLAGE` levels are the first levels with a second world bank. |
| C4 | **Tall levels**: vertical camera, the pit rule (`fail rule = box bottom reaches plane bottom [H]`), `ForceScrolling` | **Yes**: §2.11.f camera, §2.10.d | M | C1 | Levels 3.0, 3.1, 4.0, 5.0 (≥ 1,360 px tall). |
| C5 | **Hero ⇄ object support** (platform carry, push, ride, tip) | **No** (movement row 8 and the `Tonn` constants only) | L | — | Foundation for the 14 platform names. |
| C6 | **Weapon pickups 1 and 3**, the weapon wheel `0x430BA0`, the held glide/high jump | **Partly**: §2.14.f documents the selection logic and wheel creation; weapon 3 has no consumer read | M | — | Optional: the demo cut drops it (pots give nothing; recorded as a deviation). |
| C7 | **Music across transitions**: the `MusicDirector` (FL57) plays the level's cue; transitions (fade-on-exit, same-cue no-op, the three jingles of §2.34.f, the stop in the selector) need wiring and a test per section | **Yes**: §2.34 [V] | S | C1 | `play --section` already plays each level's cue. |
| C8 | **Launcher / CLI for more levels**: `play`, `window` and `slice` already take `--section`/`--sublevel`; what is missing is "continue to the next level" and a launcher entry | **Yes** (CLI exists) | S | C1 | |
| C9 | **Docs and tests**: ~5–9 new `file-formats.md` sections, a census regression test over synthetic fixtures, README line for what plays | — | S | all | README states what plays today, never plans. |
| C10 | **Maintainer playtest rework**, per new level | — | — | each level | L1's rework rate is the model (§7.1: 15% of PRs had a fix round). |
| C11 | **Q86**: what ends 2.1 and 5.1 | **No** | S | — | One specialist card; the answer may add a builder card. |
| C12 | **Map screen + section selector** (`MAP`, handler `0x424100`, 1,024 bytes; selector `0x417BD0`; `MAP.WLD` has 1 sub-level and plays `MAPLEVEL`) | **Partly**: the flow (§2.10.a) is [V]; the screen's contents and node drawing are unread | M | C1, C2 | Out of scope until now. A stand-in (direct next-section) costs 0 cards and is the demo choice. |
| C13 | **Bonus section 21** (5 sub-levels, 29 `Generator`, 28 `Pots`, 52 `Moneybag`, 149 `Flash`, 43 `Parallax` placements [M]; no tally, §2.67.f) | **Read** (BON-R1): §2.67, with `Timer`, `Flash` and `Geld` | L | C1, C2 | Optional. |
| — | **Solver / witness** (`solve`, FL16/FL21) | n/a | — | — | **Dropped.** The solver proved L1 reachable with a closed set of mechanics; for 14 levels with moving platforms and water the search space and the engine fidelity both break it. Replace it with a per-level scripted smoke test (`geometric_reachability.py` already measures tile-only reachability) and the maintainer's playtest. |
| — | **Save / continue** (`CONTINU` tracks, `Cont` handler `0x424500`, 560 bytes) | **Partly**: §2.10.b | S–M | C2 | Not in the estimate: not part of the first world's levels. Add ~3 cards if wanted. |

### 5.3 Dependencies in one picture

```
C1 sequencing ──┬─> C2 persistence ──> C12 map (optional) ──> C13 bonus (optional)
                ├─> C3 loaders ───────> every VILLAGE level (2.x, 4.0)
                ├─> C4 tall camera ───> 3.0 3.1 4.0 5.0, ForceScrolling, 5.1
                └─> C7 music, C8 launcher
C5 hero⇄object ───> Mega platform, trees, Bridge, Swing, Kippfelsen, Boot, Turm, Tumble, Tonnetje, Barrel, Pole, Flower
Spikes, Water, Blowfish, Vissekop, Bubble … ─> independent once C3 is done
5.1 finale ─> C4 + C5 + Airship note (the longest serial chain)
```

---

## 6. The estimate, in cards

### 6.1 Assumptions

1. One card = one merged PR (§7.1 counts PRs #61–#158; board cards that never produced a PR, e.g. blocked or requeued ones, are not counted, so the real card rate is slightly higher than the PR rate [H]).
2. Per-name costs of §5.1 (2–5 cards per name, the shared work excluded) are extrapolated from L1: 94 PRs for 15 object names plus the HUD, audio, animation, entry/death and music work is ~6 PRs per name all-in [derived]; the shared work is carried separately by C1–C9. The extrapolation is the weak point (U2).
3. No new decompilation tooling is needed: the method used for L1 (objdump listing, name table → handler) carries over.
4. The maintainer reviews and playtests at the same cadence as for L1; fix rounds follow L1's rate.
5. The existing engine is not rewritten: C3 generalises its tables, it does not replace them.

### 6.2 The ledger for option A

| Item | Specialist | Builder | Fix/QA |
|---|---:|---:|---:|
| 31 unmodelled object names (per-name notes + builders) | 23–35 | 33–46 | 2–25 |
| C1 level sequencing: Exit advance, Finish lift, banners | 0–1 | 3–4 | 1–2 |
| C2 persistence between levels (lives, coins, lemmings, helmet, flags) | 1–1 | 2–2 | 1–1 |
| C3 generalise the loaders beyond L1 (idle-clip table, per-world banks, palettes) | 0–1 | 2–3 | 1–2 |
| C4 tall-level camera and fail rule | 1–1 | 2–2 | 1–1 |
| C5 hero supported or carried by an object (foundation) | 2–2 | 2–2 | 1–2 |
| C6 weapon pickups p1 = 3 and 5 (selections 4 `BUI1` and 0 helicopter, §2.44.b; this row once read them as glide/high jump and weapon 3) + wheel | 2–2 | 3–3 | 1–1 |
| C7 music across transitions and jingles | 0–0 | 1–2 | 1–1 |
| C8 launcher and packaging for several levels | 0–0 | 1–2 | 1–1 |
| C9 docs, tests, census regression | 1–1 | 1–2 | 0–0 |
| C10 per-level maintainer-playtest fix rounds (13 new levels) | 0–0 | 0–0 | 4–10 |
| C11 Q86: how sections 2.1 and 5.1 end | 1–1 | 0–0 | 0–0 |
| **Total** | **31–45** | **50–68** | **14–46** |

Observed mix of the 94 merged PRs: 46 `feat`, 31 `docs`, 13 `fix`, 2 `test`, 2 other → 33% docs (specialist), 49% builder, 16% fix/test. The ledger's mid-point (specialist 31–45, builder 50–68, fix/QA 14–46) has a higher fix share at the top of its range because new levels are exposed to the maintainer's playtest in a way L1's 15 names were by the time most fixes were filed; the bottom of the fix/QA range is the observed 16%.

### 6.3 Deltas

| Change | Cards | Source |
|---|---:|---|
| Option A (base) | 95–159 | §6.2 |
| **Option B** (`MEDIEVAL` levels only: drop 2.0, 2.1, 4.0) | -8 to -15 | 4 names leave (`Bridge`, `Boulders`, `Clock`, `Zoom Colors`: 31 → 27), 3 fewer playtest rounds; `ScrollMap` goes with the backdrop item. Does not price the story hole. |
| **+ map screen and section selector** (C12) | +6 | specialist 2, builder 3, fix 1 |
| **+ bonus section** (C13) | +8 to +11 | specialist 2–3, builder 4–6, fix 2 |
| **+ save/continue** | +3 | one note, two builders |
| **− weapon pickups 1 and 3** (pots give nothing; recorded as a deviation) | −6 | C6 |
| **+ `Airship` turns out to be a phased boss** (U3) | +5 to +10 | |
| **+ the other worlds** (`HAUNTED`, `WEST`, `ED`) | not estimated | the other 30 playable sub-levels add 33 further unmodelled object names (`Bats`, `Bret`, `Buzzard`, `Coffin`, `Cowboy`, `Doodskist`, `Dracula`, `Eviled`, `Flash`, `Fragile`, `Geld`, `Hangover`, `Maja`, `Mast`, `Mindbender`, `Mutant`, `Onmogelijk`, `Pile`, `Pirat`, `Rotator`, `Shark`, `Skylift`, `Slimer`, `Smoke`, `Spike`, `Spitze`, `Superpad`, `Timer`, `Trireme`, `Wall`, `Werewolf`, `Whale`, `Zombie`) [M]; about as many names again (33 against 31 here), so roughly the size of this document once more, plus the same cross-cutting items for each new world |

---

## 7. Throughput observed in this project, and the calendar

### 7.1 From the git log

`git log --first-parent --merges` on `main`, PRs merged to `main` (§9 (e)):

| Date | PRs merged | Date | PRs merged |
|---|---:|---|---:|
| 2026-11-20 | 1 | 2026-11-30 | 18 |
| 2026-11-23 | 1 | 2026-12-05 | 5 |
| 2026-11-24 | 10 | 2026-12-06 | 10 |
| 2026-11-25 | 11 | 2026-12-07 | 12 |
| 2026-11-26 | 3 | 2026-12-08 | 7 |
| 2026-11-28 | 7 | | |
| 2026-11-29 | 9 | | |

- PRs #61–#158: **94 merged** (two more, #159 and #160, are open). Since 2026-11-21: **93 merged PRs** in **18 calendar days** (5.2 per calendar day) on **11 days with at least one merge** (8.5 per active day) [M, derived].
- **Merge days cluster in two bursts**: 11-20…11-30 (8 days with merges, 60 PRs) and 12-05…12-08 (4 days, 34 PRs), with no merge from 12-01 to 12-04 [M]. The gap is consistent with a limit stall; the git log does not say why [H].
- **Mix**: 46 `feat`, 31 `docs`, 13 `fix`, 2 `test`, 2 other (by the first commit type of each PR) [M].
- **Fix rounds**: 80 of the 94 PRs have a single commit; **14 (15%)** have two or more (a review or fix round), mean 1.26 commits per PR, median 1 [M]. The board holds more rounds than git shows (a rejected card is requeued, not committed): this is a lower bound.

### 7.2 From cards to days

| Rate | Cards / day | Use |
|---|---:|---|
| Optimistic: per day with a merge | 8.5 | low end of the days column |
| Pessimistic: per calendar day (stalls and slow cards counted as time) | 5.2 | high end of the days column |

Option A: 95 cards ÷ 8.5 = 12 days (low) … 159 cards ÷ 5.2 = 31 days (high). Only the optimistic rate treats a stalled day as free; the pessimistic rate treats it as work.

Neither rate prices **hard cards**: a merged PR is counted the same whether it is a one-section note or a subsystem. A handler of up to 7.7 KB (`Airship`) is not an average card (U3).

### 7.3 Weekly-limit windows

Two figures exist and they disagree:

- **Token audit** (brief for this card): the weekly limit is exhausted after **~2.5 working days** at the observed burn rate. The audit itself, in the kanban skill's limits reference, was not reachable from this card's sandbox, so the figure is quoted, not re-measured [H].
- **Git bursts**: the 12 merge days fall in two bursts of 8 and 4 days with a 4-day gap — about **6 working days per window** if each burst is one window [derived, H].

The difference (2.5 vs ~6 days) is a factor 2.4 and is **not reconciled**. The table of §2 gives both: the low end of the windows column uses 6 days per window, the high end 2.5. If the token audit is right, **the limit, not the card count, is the bottleneck**: option A needs ~5–13 windows (weeks); if the bursts are right, 2–6. The maintainer should treat the high end as the planning figure until the two are reconciled (open: which of the 8-day burst's days were limit-free).

### 7.4 Calendar summary

| Scope | Cards | Work-session days | Windows at 6 d | Windows at 2.5 d |
|---|---:|---:|---:|---:|
| Section 0 (cut) | 36–58 | 5–12 | 1–2 | 2–5 |
| Sections 0–1 (cut) | 53–88 | 7–18 | 2–3 | 3–8 |
| **Option A** | 95–159 | 12–31 | 2–6 | 5–13 |
| A + map + bonus | 109–176 | 13–35 | 3–6 | 6–14 |

---

## 8. Critical path, decisions, risks, and the "second demo" cut

### 8.1 Critical path

1. **C1 level sequencing** (builder, M). Nothing is playable past L1 without it; it needs no new disassembly.
2. In parallel: **C3 loaders** (builder) and the **C5 specialist note** (hero ⇄ object support: read the `Mega` and `Tonn` handlers together) and **Q86** (one note).
3. **C5 builder**, then the **platform family** in pairs of notes (specialist) feeding pairs of builders. This is the longest serial chain: note → builder → fix per pair, ~8 pairs.
4. **C4 tall camera**, then 3.0, 3.1, 4.0, 5.0.
5. **5.1 finale**: `ForceScrolling` + `Airship` notes, needs C4 and C5.
6. **C2 persistence** and **C7/C8** once C1 is merged; the **per-level playtest rounds** run alongside, one per merged level.

Independent of C5 and runnable early to keep the pipeline full: `Spikes`, `Water`, `Blowfish`, `Vissekop`, `Ballon`, `Bubble`, `Boulders`, `Clock`, `Foreground`, `Zoom Colors`, `Pole`-less items.

### 8.2 What the maintainer must decide

| # | Decision | Default assumed here | Effect |
|---|---|---|---|
| D1 | Which "first world": A (0–5), B (`MEDIEVAL` only), D (section 0)? | A | §6.3 |
| D2 | Map screen: real (C12) or a direct next-section stand-in? | stand-in | +6 cards if real |
| D3 | Weapon pickups 1 and 3 (and the wheel): faithful or deliberately dropped (pot gives nothing)? | faithful (in the estimate) | −6 cards if dropped |
| D4 | Bonus section: in or out? | out | +8 to +11 cards |
| D5 | Finale (5.1): full fidelity, or end the world at the airship's entrance? | full | the U3 risk |
| D6 | Save/continue and the password screen: in or out? | out | +3 cards (continue) |
| D7 | Is the playtest cadence per level (one round after each merged level) or per group? | per level | C10 |

### 8.3 Risks

| Risk | Evidence | Mitigation |
|---|---|---|
| Unread subsystems | 29 of 33 new names have no section (§5.1); the the largest L1 object handler is `Pots` (≤ 4.6 KB) and `Airship` is up to 7.7 KB | Read in pairs; stop and re-estimate after the first five notes (§8.4 checkpoint) |
| The hero ⇄ object foundation (C5) is wrong and every platform family inherits it | One note covers 14 names | Make C5 the first builder card after C1 and ship with a real-game replay on one level before the family |
| The weekly limit is the bottleneck, not the card count | §7.3: 2.5 vs 6 days per window, unreconciled | Reconcile the two figures before committing a date; plan on the 2.5 figure |
| L1-tuned tables hide failures in other worlds (U5) | `PLACEMENT_IDLE_CLIPS`, palette slots per art type | C3 first, with a census regression over every level |
| Performance | 5.3–6.3 ms mean, 9–44 ms worst frame over 300 ticks on four levels without the new objects [M] | Re-run `bench_play.py` per level in the playtest round; the stamp cache's budget is the thing to watch in 3.0/3.1 (112 placements each) |
| Test growth | ~1,580 test functions today; each builder card adds 10–40 | Keep unit tests synthetic; mark real-game tests `realgame`; add one per-level smoke only |
| Documentation drift | `file-formats.md` is 7.5k lines; ~5–9 new sections | One section per note; contradictions fixed in the same PR (AGENTS.md rule) |

### 8.4 The "second demo" cut

A second demo that is smaller than the world but more than L1:

| Option | Content | Cards | Work-session days | Windows (6 d … 2.5 d) | What it leaves out |
|---|---|---:|---:|---:|---|
| **D (smallest)** | Section 0: L1 + 0.1 + 0.2 (3 levels) | 36–58 | 5–12 | 1–2–2–5 | no weapon pickups (p1 = 3 pot in 0.2 gives nothing), no music transitions, `Finish` is the end of the demo |
| **E** | Sections 0–1 (6 levels, `MEDIEVAL` only; no second world bank, no tall levels, no `VILLAGE`) | 53–88 | 7–18 | 2–3–3–8 | `VILLAGE`, tall levels (C4), weapon pickups |

The ledgers behind both rows:

**Section 0 (D):**

| Item | Specialist | Builder | Fix/QA |
|---|---:|---:|---:|
| 8 unmodelled object names (per-name notes + builders) | 6–9 | 8–11 | 1–7 |
| C1 level sequencing: Exit advance, Finish lift, banners | 0–1 | 3–4 | 1–2 |
| C2 persistence between levels (lives, coins, lemmings, helmet, flags) | 1–1 | 2–2 | 1–1 |
| C3 generalise the loaders beyond L1 (idle-clip table, per-world banks, palettes) | 0–1 | 2–3 | 1–2 |
| C5 hero supported or carried by an object (foundation) | 2–2 | 2–2 | 1–2 |
| C8 launcher and packaging for several levels | 0–0 | 1–2 | 1–1 |
| C9 docs, tests, census regression | 1–1 | 1–2 | 0–0 |
| C10 per-level maintainer-playtest fix rounds (2 new levels) | 0–0 | 0–0 | 1–2 |
| **Total** | **10–15** | **19–26** | **7–17** |

**Sections 0–1 (E):**

| Item | Specialist | Builder | Fix/QA |
|---|---:|---:|---:|
| 17 unmodelled object names (per-name notes + builders) | 13–18 | 17–22 | 1–15 |
| C1 level sequencing: Exit advance, Finish lift, banners | 0–1 | 3–4 | 1–2 |
| C2 persistence between levels (lives, coins, lemmings, helmet, flags) | 1–1 | 2–2 | 1–1 |
| C3 generalise the loaders beyond L1 (idle-clip table, per-world banks, palettes) | 0–1 | 2–3 | 1–2 |
| C5 hero supported or carried by an object (foundation) | 2–2 | 2–2 | 1–2 |
| C8 launcher and packaging for several levels | 0–0 | 1–2 | 1–1 |
| C9 docs, tests, census regression | 1–1 | 1–2 | 0–0 |
| C10 per-level maintainer-playtest fix rounds (5 new levels) | 0–0 | 0–0 | 2–4 |
| **Total** | **17–24** | **28–37** | **8–27** |

**Checkpoint.** After D is merged, re-measure the per-name cost (actual cards per new name) and the platform foundation's real size, and re-run this document's model with the observed numbers before committing to E or A. D contains the first instances of `Water`, `Finish`, `Foreground` and the tree platforms, and so tests both the sequencing (C1) and the foundation (C5) at the smallest scale.

---

## 9. Reproduce every number

Scratch scripts live outside the repository; the commands below are the repository's own. `LOMAX_GAME_DIR` points at the install folder that holds `LOMAX.EXE`; nothing writes there.

```bash
export PYTHONPATH=src
# (a) the 47 sub-levels, their world file, plane and music track
python3 -m lomax_modern cdinfo --levels
# (b) the census of one level (placements per name, hidden/missing, plane sizes);
#     loop over the table for all 44 playable sub-levels; first column of the table is section/sub-level
python3 -m lomax_modern slice --section 3 --sublevel 0 --ticks 2
# (c) can the engine run it? (all 14 levels of the first world: rc 0, "run exit: clean")
python3 -m lomax_modern slice --section 3 --sublevel 0 --ticks 900 --skip-entry
# (d) frame time
python3 scripts/bench_play.py --section 3 --sublevel 0 --ticks 300
# (e) throughput
git log --first-parent --merges --format='%ad %s' --date=short origin/main | grep 'Merge pull request'
# (f) handler VAs and next-handler spans: name table 0x464650, handler table 0x4647B8 (89 entries,
#     file-formats §2.5); span = distance to the next-higher handler address
```

The CSV columns: `level, world, section, sublevel, playfield_plane, backdrop_planes, width_px, height_px, placements, drawn, hidden_by_design, missing, name, count, census_role, handler_va, handler_span_bytes, docs_mentions_of_va, engine_status, engine_ref`. The `slice` census prints every placement under its `NMY` record name; the CSV keeps the game's own spelling (including case variants such as `Mega platform` and `Mega Platform`). Engine status is a judgement of the status column of this document, assigned per name from the modules and cards cited in `engine_ref`.

Guards before pushing:

```bash
grep -rniE '[0-9a-f]{64}' docs/roadmap/50-first-world-estimate.md docs/research/data/first-world-census.csv   # must be empty
git -C "$LOMAX_GAME_DIR" rev-parse --show-toplevel                                                            # must fail
git status --short                                                                                           # docs, data and CHANGELOG only
```
