# 53. Milestone — "Section 0 fully finished"

> **Status (S0-14, 2026-12-21): the chain S0-01 … S0-20 is built and merged; the
> verification slice is done and the milestone waits for the maintainer's hand-play.**
> What the scripts proved and what they did not is [§13](#13-verification-s0-14);
> the checklist is [`../section-0-playtest.md`](../section-0-playtest.md). No release,
> tag or version bump was made. The rest of this page is the plan as written.
>
> **Original status: proposed — planning only (card t_6160fe88, 2026-12-14).** Written
> against `main` = `8992b41` (0.5.0 plus FIX-S). No code. The maintainer asked
> for "the continuation on the next levels; the next milestone will be a fully
> finished section" and delegated the scoping. Grades as in
> [`50-first-world-estimate.md`](50-first-world-estimate.md): **[V]** an
> instruction carries it, **[M]** measured by a command (names and integers
> only), **[derived]** arithmetic, **[H]** a judgement. Card counts and window
> counts are **[H]** built on [M] inputs.
>
> **Revision 1 (card t_51d86ca2, 2026-12-14, maintainer's answer to Q3):** "we
> need to fully recreate weapons used in those sections with select screen".
> The weapon **select screen** (the wheel), the **weapons section 0 uses**,
> their **pickups** and the HUD count are now **in** the milestone; the
> earlier deferral and the "the pot gives nothing" stand-in are withdrawn.
> Measured facts: section 0 has exactly **one** weapon-bearing pot and uses
> exactly **one** weapon (§3.1). Six cards (S0-15 … S0-20) are added (§9).

## Contents

1. [What the milestone is](#1-what-the-milestone-is)
2. [The three sub-levels](#2-the-three-sub-levels)
3. [Object inventory: what is not modelled yet](#3-object-inventory-what-is-not-modelled-yet)
4. [Transitions: what ends a level, what ends the section](#4-transitions-what-ends-a-level-what-ends-the-section)
5. [Music, sounds, HUD, entry per level](#5-music-sounds-hud-entry-per-level)
6. [Acceptance list](#6-acceptance-list)
7. [How the maintainer verifies](#7-how-the-maintainer-verifies)
8. [Not in the milestone](#8-not-in-the-milestone)
9. [The chain](#9-the-chain)
10. [Pacing per weekly-limit window](#10-pacing-per-weekly-limit-window)
11. [Risks](#11-risks)
12. [Maintainer decisions and their defaults](#12-maintainer-decisions-and-their-defaults)
13. [Verification (S0-14)](#13-verification-s0-14)

---

## 1. What the milestone is

0.5.0 plays one level (section 0, sub-level 0, "L1") and ends with an
*End of demo* dialog. **Section 0 fully finished** means: the player starts the
game, plays all **three** sub-levels of section 0 in order, every placed object
in them behaves as in the original, and the section ends the way the original
ends it (a `Finish` lift), followed by the stand-in chosen in
[§12](#12-maintainer-decisions-and-their-defaults) (default: the existing end
dialog). It is roadmap 50's option **D**, priced there at 36–58 cards for the
whole cut; this plan is the part of that ledger that is *new engine work*:
**20 chain cards** (14 object/transition cards plus 6 weapon cards added by
revision 1), plus the fix cards the maintainer's playtests will create
(they are not pre-created, §9). The weapon select screen and the weapon that
section 0 uses are part of "every object behaving as in the original".

The maintainer's rule applies to every card: **minimalise guessing** — read
the original, mark what is unread `[H]`, keep the engine as close to the
original as possible; where the original is unknown, a note and an open
question ship, not a guess.

## 2. The three sub-levels

From the executable's own table, re-run for this plan with
`python3 -m lomax_modern cdinfo --levels` on the maintainer's install **[M]**
(numbers and names only):

| Level | World file | Plane (+ backdrop) | Size px (w × h) | Placements | Music (track, fade flag) | Ends with |
|---|---|---|---|---:|---|---|
| 0.0 | `MEDIEVAL.WLD` | 0 (+3) | 3168 × 640 | 52 | track 2, fade | `Exit` |
| 0.1 | `MEDIEVAL.WLD` | 1 (+3) | 6352 × 528 | 74 | track 4 | `Exit` |
| 0.2 | `MEDIEVAL.WLD` | 2 (+3) | 5152 × 704 | 105 | track 4 | `Finish` lift |

Sources: census [`first-world-census.csv`](../research/data/first-world-census.csv)
(rows `0.0`, `0.1`, `0.2`), roadmap 50 §4.1/§4.3. The section has exactly these
three sub-levels (`cdinfo`: `MEDIEVAL 0 0`, `0 1`, `0 2`). All three are wider
than the 426-px widescreen view (roadmap 51), so no level is narrower than the
view [derived]. Note that 0.1 and 0.2 share **one** cue (track 4): the
"same cue, do not restart" rule of §2.34 is exercised at the 0.1 → 0.2
transition **[V on the rule; S0-01 pinned that it applies here: `file-formats.md` §2.38.g — 0.1 → 0.2 requests the same cue and does nothing]**.

## 3. Object inventory: what is not modelled yet

Census, 0.1 and 0.2 (0.0 has no unmodelled placement). 37 placements in 9
names; 0.1: 12 of 74, 0.2: 25 of 105 **[M]**. "Doc" is the existing section of
`file-formats.md`; the new section number is reserved for the chain card that
writes it.

| Name | Placements | Level | Handler (span ≤ bytes) | Existing doc | Written by |
|---|---:|---|---|---|---|
| Mega platform (`Mega Platform` in the data) | 4 | 0.1 ×3, 0.2 ×1 | `0x429A90` (1,232) | §2.39 (hero hook `0x413510`, the handler, known answers; `0x4145D0` is an enemy-wall test, not a hero hook) | S0-04 → §2.39 |
| Loose tree | 13 | 0.1 ×7, 0.2 ×6 | `0x429520` (512) | none | S0-06 → §2.40 |
| Falling tree | 4 | 0.2 | `0x4292A0` (640) | none | S0-06 → §2.40 |
| Seesaw tree | 6 | 0.2 | `0x4290D0` (464) | none | S0-06 → §2.40 |
| Vissekop | 5 | 0.2 | `0x428760` (848) | none | S0-09 → §2.41 |
| Water | 1 | 0.2 | `0x4317F0` (2,448) | death rule only (§2.10.d), camera §2.11.f | S0-09 → §2.41 |
| Finish | 1 | 0.2 | `0x42A7B0` (3,776, shared with `Start`) | §2.10.b (lift, banner kind 4) | S0-01 → §2.38 |
| Ballon | 1 | 0.1 | `0x429720` (880) | none | S0-12 → §2.42 |
| Foreground | 2 | 0.1, 0.2 | none: unknown-name fallback `0x434060` | none (§2.8: fallback) | S0-12 → §2.42 |

### 3.1 Weapon rows (revision 1)

Measured with the repo's own loader on the maintainer's install **[M]**
(`Pots` `p1` per placement, integers only; census cross-check: the `Pots`
counts 3 / 8 / 14 of the census rows and the `MEDIEVAL` per-plane list of
§2.25 agree):

| `Pots` content (`p1`) | 0.0 | 0.1 | 0.2 |
|---|---:|---:|---:|
| 0 (helmet) | 2 | 3 | 2 |
| 1 (`UP`) | 0 | 0 | 5 |
| −n (n coins) | 1 | 5 | 6 |
| **3 (weapon icon, item index 1 → selection 4 `ZWEI`/`BUI1`; corrected by S0-16, §2.44)** | **0** | **0** | **1** |
| 2, 4–7 (other weapon icons) | 0 | 0 | 0 |

So section 0 contains **one** weapon pickup, in **0.2**, and the only weapon it
can ever hold is **selection 4 — `BUI1`, state `0x80000`** (§2.14.f; its count
word `0x4777D4`, five charges). **Correction by S0-16 (§2.44.b):** revision 1
read the item index `p1 − 2` as the selection and named the held glide /
high jump (selection 1, count `0x59F1E0`); the pickup writes the counter
through the table `0x466848`, which is the count list rotated by three, so
`p1` = 3 grants selection 4 and the glide is granted only by `p1` = 6
(none in section 0). The lead retargeted S0-17 / S0-20 to selection 4 (the weapon the
pot grants): §2.45, Q98. The earlier text of this plan said "`p1` = 3 and 5";
`p1` = 5 (weapon 3) occurs only in planes 3–9 of `MEDIEVAL` (§2.25), **not in
section 0**. 0.0 (shipped in 0.5.0) has no weapon pot, so its pots stay as
documented. No other placement name in the three levels carries a weapon
meaning [M, name list]. That an enemy of 0.1/0.2 drops no weapon rests only on
§2.14.f's reading that `Pots` content 2–7 is *the* weapon pickup **[H]**;
S0-16 states it.

| Item | In the engine today | Doc (existing → new) | Written by |
|---|---|---|---|
| Weapon **select screen** (the wheel, `0x430BA0`/`0x430C90`; input `0x0100`, Select = Space; sound `0x41`) | none (selection and counts exist; no input binding, no wheel) | §2.14.f (creation, stepping) → §2.43 (look, close, pause, sounds) | S0-15 spec → S0-18 build |
| Weapon **icon pickup** (`0x42C4FF`, update `0x42CB60`/`0x42CB20`, ammo table `0x466848`, cap 99) and the HUD count | ignored (`pot_items` has `HELM` and `UP`); HUD draws icon and count | §2.14.f, §2.25, §2.37 → §2.44 | S0-16 spec → S0-19 build |
| **Weapon selection 4 `BUI1`: the bubble platform** (use `0x4108CA`–`0x410951`, spawner `0x428550`, update `0x428640`; retargeted from the glide by the lead, S0-16's finding) | none | §2.14.f, §2.9 → §2.45 | S0-17 spec → S0-20 build |

Not modelled and **not needed by section 0**: weapons 0 (helicopter), 2
(bomb), 3, 4 and 5 (`DREI` throw) — no placement in section 0 can grant them.
The select screen still shows all six entries as the original does.

Partly modelled and in scope: `Music` (cue read and played per level;
transitions unexercised) — S0-01/S0-02; `Parallax` (backdrop sky drawn,
playfield `Parallax` not drawn **[H]**, placements: 0.0 ×1, 0.1 ×3) — S0-12/S0-13.

Modelled and tested **on L1 only**: `Beestjes`, `Ufos`, `Generator`,
`Henchlemming`, `Jumppad`, `Lorock`, `Moneybag`, `Pots`, `Revive`, `Rope`,
`Thief`, `Start`, `Exit`. Their behaviour is by name and runs in 0.1/0.2
(14/14 sub-levels ran 900 ticks, roadmap 50 §4.5), but nothing pins how 0.1/0.2
*look* (roadmap 50 U5): card S0-03.

## 4. Transitions: what ends a level, what ends the section

- **0.0 → 0.1 and 0.1 → 0.2 (`Exit`).** Documented in §2.10.b **[V]**: fires
  in the last 50 px of the plane at the Exit's height; 30 ticks later the
  transition; the level rebuild `0x40F670` increments the sub-level (`0x4645BC`),
  and the next entry point places the hero at x = −100 and walks it in. The
  engine fires the Exit today but prints "next level: none". Card S0-01 read
  what was open (`file-formats.md` §2.38): the entry sequence on a non-first
  sub-level (a walk-in, no trapdoor), what carries over, the transition
  (30 + 64 ticks out, 64 in, the hero running right meanwhile) and the music;
  S0-02 builds it.
- **0.2 → end of the section (`Finish`).** The `Finish` lift: Up held on the
  lift, launch, rise 50 px, banner kind 4, which in the original advances the
  story section and returns to `MAP` (§2.10.b, §2.10.a (5)) **[V]**. We do
  **not** build `MAP`. The stand-in is decision **Q1/Q2** in §12: default, the
  existing *End of demo* dialog, shown after the `Finish` lift of 0.2 only
  (never after an `Exit`).
- **After the section.** Out of scope: the level-selection screen and section
  1. The game ends in the dialog; closing it quits, as today.

## 5. Music, sounds, HUD, entry per level

| Item | Today | Milestone |
|---|---|---|
| Music cue per level | read and played for 0.0 | each level plays its own cue; same-cue no-op (0.1 → 0.2); stop/fade rules at `Exit` and `Finish` as §2.34 (S0-01 pins, S0-02 builds) |
| Sound effects of new objects | none | every new family plays the sounds §2.39–§2.42 name; a sound with no [V] source is left silent and recorded as a question |
| HUD | L1's HUD (§2.12.d/f) | as today, plus the weapon icon/count as the pickup changes them (§2.44); counters and weapon counts carry across sub-levels per §2.38/§2.44 |
| Weapon select screen | none | opened, stepped, closed and drawn as §2.43 says, with the original's sounds (S0-15 → S0-18) |
| Weapon sounds | none | the select step sound (`0x41`), the pickup sound, the use sound (`0x31`) and the bubble's pop (`0x36`) as §2.43–§2.45 name; one with no [V] source is left silent and recorded as a question |
| Entry sequence | trapdoor entry on 0.0 | 0.0 as today; 0.1/0.2 as §2.38 says (walk-in at x = −100 after an `Exit`; the trapdoor sequence does **not** run again: S0-01 read it, `file-formats.md` §2.38.c; a `LET'S GO!` banner still appears after 10 ticks) |
| Lorock text | L1 | the placed `Lorock`s of 0.1 (×1) and 0.2 (×2) use the same box; no new text work |

## 6. Acceptance list

The maintainer can check each line by hand (S0-14 proves the starred ones by
test where it is cheap and says "not proven" for the rest).

- **A1\*** `play` starts at 0.0 and, after its `Exit`, continues into 0.1, then 0.2, with the hero walking in.
- **A2** Lives, coins, helmet/spare helmet and weapon carry from sub-level to sub-level as the original does; a lost life rebuilds only the current level (§2.31).
- **A3\*** In 0.1 and 0.2 every placement of the census (names and counts) is drawn or deliberately hidden; **none is "missing"** (realgame census test).
- **A4** Mega platform: the hero stands on it, rides it, walks and jumps off it, bumps it from below as §2.39 says.
- **A5** Loose tree, Falling tree, Seesaw tree behave as §2.40 (what loosens, falls, tips, resets) and carry the hero.
- **A6** Vissekop and Water behave as §2.41; Water kills through the existing §2.10.d rule.
- **A7** Ballon, Foreground, playfield Parallax as §2.42 (0.1 and 0.0 pictures match the original's layers).
- **A8\*** 0.2's `Finish` lift launches the hero, raises banner kind 4 and ends the section into the chosen stand-in.
- **A9** Each level plays its cue; no restart at 0.1 → 0.2; no silence gap beyond what §2.34 says.
- **A10\*** Every new object family draws all layers of every pose through its own chunk's palette slot (asymmetric synthetic tests).
- **A11\*** Default and `--authentic` output of 0.0 at 320 is byte-identical to 0.5.0, except where §2.42 shows the original differs (called out in that PR).
- **A12\*** Each level runs 900 ticks headless, exit clean, frame time reported per level (`scripts/bench_play.py`).
- **A13\*** The weapon **select screen** opens on the original's input, steps through the six selections with the original's sound, closes, and is drawn as §2.43 says at 320 and at the widescreen width; with it closed the output is unchanged.
- **A14\*** The 0.2 pot with `p1` = 3 releases the weapon icon; touching it **sets** selection 4's count to 5 (§2.44.b/e), plays the pickup sound and shows the count in the HUD once that weapon is selected; the other pots are unchanged.
- **A15\*** The weapon the 0.2 pot grants (selection 4, §2.44; S0-17 was retargeted from the glide to it) behaves as §2.45 says — gate, charge, hop, `BUI1` clip, bubble platform, pop — and the hero is unchanged without it.
- **A16** Weapon counts and selection persist over death, `Exit` and game over as §2.44 says.
- **A17\*** Every weapon clip (wheel, icon, `BUI1`/`BUI2`/`BOOM` poses) draws all layers of every pose through its own chunk's palette slot (asymmetric synthetic tests).

## 7. How the maintainer verifies

- **Hand-play, one report per merged slice** (decision Q6). Per level he walks
  Start → end and ticks the lines of A1–A17 that the slice touched; a
  checklist (`docs/section-0-playtest.md`, one line per item, no game text)
  lands with S0-14.
- **Solver / witness only where cheap**: the scripted-hero smoke runs of S0-14.
  The solver of FL16/FL21 proved L1 with a closed set of mechanics; it is **not**
  promised for 0.1/0.2 (roadmap 50 §5.2: dropped). S0-14 reports "not proven"
  for whatever a script did not reach. Nothing here claims a pass the solver
  did not prove.
- **Defects** he finds are filed as separate debug-first fix cards after each
  playtest; none is pre-created.

## 8. Not in the milestone

The level-selection screen (`MAP`) and any section 1+; **weapons that no
section 0 placement can grant** — helicopter (selection 0), glide / high jump
(1), bomb (2), 3 and 5 (`DREI` throw) and their ammo/behaviour (`p1` = 5 first
occurs in planes 3–9; **selection 4 is granted by 0.2's pot, §2.44**); how the select screen treats entries the player cannot own is §2.43's
(Q96), not a guess here; the
bonus section; save/continue and password; tall-level camera work (C4, sections 3–5);
`ForceScrolling`; other worlds; new art, upscaling (roadmap 52), filters;
a release, tag or version bump (the maintainer decides); any change to the
default look that is not "the original differs".

## 9. The chain

Strictly serial (every card has the previous one as its parent), **except
that revision 1 adds a docs lane that runs beside the last builder card** (see
the end of this section). Docs cards
reserve their section and Q numbers, so no two docs cards touch the same
numbers; builder cards share the hotspot files (`engine/state.py`, `render.py`,
`cli.py`, `launcher/core.py`) and are therefore serial. Each builder card has a
START-UP CHECK that the predecessor's PR is merged. All cards are pinned to
Claude (no fallback; at a plan limit the card parks).

| # | Card | Kind | Deliverable | Reserves | Maintainer can play after merge |
|---|---|---|---|---|---|
| S0-01 | t_b9579304 | specialist, docs | Exit path, `Finish` lift, carry-over, music at transitions | §2.38, Q91 | — |
| S0-02 | t_48d8370f | builder | Exit → 0.1 → 0.2, walk-in, carry-over, music | — | **L1 → 0.1 → 0.2 (objects of 0.1/0.2 still absent)** |
| S0-03 | t_184b576b | builder | loaders: existing roles look right in 0.1/0.2; census regression | — | 0.1/0.2 look right |
| S0-04 | t_50147e23 | specialist, docs | Mega platform + hero-on-object | §2.39, Q92 | — |
| S0-05 | t_9a1bac65 | builder | hero support hook + Mega platform | — | **first platforms (0.1)** |
| S0-06 | t_e1a572dd | specialist, docs | Loose / Falling / Seesaw tree | §2.40, Q93 | — |
| S0-07 | t_971e6a53 | builder | Loose tree, Falling tree | — | **trees in 0.1 and 0.2** |
| S0-08 | t_f80db59f | builder | Seesaw tree | — | seesaws in 0.2 |
| S0-09 | t_997e4793 | specialist, docs | Water, Vissekop | §2.41, Q94 | — |
| S0-10 | t_3d3005de | builder | Water + `Finish` lift + section end | — | **0.2 can be finished; the section ends** |
| S0-11 | t_daacefdf | builder | Vissekop | — | 0.2's last new object — a swimming platform, **not an enemy** (§2.41.a 3) |
| S0-12 | t_134fc782 | specialist, docs | Ballon, Foreground fallback, playfield Parallax | §2.42, Q95 | — |
| S0-13 | t_14f750cd | builder | those three | — | **0.1/0.2 have nothing missing** |
| S0-15 | t_c0e8804f | specialist, docs | weapon select screen (wheel) and its input | §2.43, Q96 | — |
| S0-16 | t_6df7e029 | specialist, docs | weapon icon pickup, ammo, persistence, weapon HUD | §2.44, Q97 | — |
| S0-17 | t_68de6fb6 | specialist, docs | weapon selection 4 `BUI1` (bubble platform) — retargeted from the glide | §2.45, Q98 | — |
| S0-18 | t_75f262c1 | builder | the select screen | — | **the wheel opens in any level** |
| S0-19 | t_70618460 | builder | pot weapon reward, pickup, count, persistence | — | **0.2's weapon pot gives its icon; HUD count** |
| S0-20 | t_331ca65e | builder | weapon selection 4 `BUI1` (bubble platform) | — | **the weapon works** |
| S0-14 | t_06c2d03e | builder | per-level smoke, witness where cheap, census, checklist, README | — | the milestone |

**Revision 1 order (weapons).** S0-14 is still the last card; its parents are
now S0-13 *and* S0-20. The new cards were numbered S0-15…S0-20 in creation
order, they run in this order:

`… S0-12 → S0-13` (builder, unchanged) **in parallel with** `S0-12 → S0-15 → S0-16 → S0-17` (three docs-only specs, serial, no code), then `S0-13 + S0-17 → S0-18 → S0-19 → S0-20 → S0-14`.

Why: (1) the existing chain's links cannot be changed, so the weapon builders
cannot be spliced into the middle; they follow S0-13 and so never run beside
another builder card, which keeps the shared hotspot files (`state.py`,
`render.py`, `input.py`, `hud.py`, the hero tick) strictly serial. (2) The
three specs touch only `docs/` and the end of `file-formats.md` /
`05-open-questions.md` with **reserved** numbers (§2.43–§2.45, Q96–Q98),
so they cannot collide with S0-13's code and are started at S0-12 so the
builders do not wait for them (the cost is three more specialist disassembly cards competing with S0-13
for the same Claude subscription window **[H]**). (3) Playability: nothing weapon-related can be
played earlier than S0-18 anyway (no weapon builder can precede S0-13, see
(1)), and the maintainer plays each merge; the order selects what is
playable earliest: the select screen (works in L1 too), then the pot's icon,
then the weapon itself. (4) Weapon 1 changes the hero's jump, so it is last
among the builders, directly before the verification card S0-14, which then
verifies A13–A17 with the rest.

Order rationale: safest first (S0-01/S0-02 need no new reading beyond the
documented `Exit`); the shared foundation (hero-on-object, S0-05) is first among
the object families because the trees and the platforms depend on it
(roadmap 50 §8.3: "make C5 the first builder card"); `Water` and the `Finish`
lift are in one card because the lift is the only way to leave 0.2 and `Water`
is the only thing in 0.2 whose absence makes the hero fall through.

Follow-ups that the maintainer's reports create (fix cards) and a possible
second slice of an oversized card (a builder hands back `needs_input`) are not
in the table; the chain is designed so that each later builder card can be
re-scoped without touching the others.

## 10. Pacing per weekly-limit window

The weekly window, not the card count, is the bottleneck (roadmap 50 §7.3;
5–13 windows for the whole first world; the 2.5-day-per-window figure is
the planning one). A builder or specialist card in this project merged in
roughly 0.2–0.4 of a working day **[H]**. For the chain plus fix rounds
(about 15 % of PRs had one, roadmap 50 §7.1) expect **~20 chain cards + 5–10
fix cards** [H] (revision 1 added 6 chain cards and 1–2 fix cards: the select
screen and weapon 1 are new hero input and hero physics):

| Window | Cards | What lands (playable) |
|---|---|---|
| 1 | S0-01 … S0-05 (5) | after S0-02: walk from L1 into 0.1 and 0.2; after S0-05: ride the first platform |
| 2 | S0-06 … S0-10 (5) | trees; **0.2 finishable, section ends** (S0-10) |
| 3 | S0-11 … S0-13 (3), S0-15 … S0-17 (3 specs, beside S0-13) | 0.1/0.2 complete; the three weapon specs |
| 4 | S0-18 … S0-20 (3), S0-14 (1) + first fix cards | select screen, weapon pot, weapon 1; verification and checklist |
| 5 (only if a limit or a fix round stalls) | fix cards | maintainer-reported defects |

So **4 windows if the git-observed pace holds (revision 1 adds about one
window: 6 cards at 0.2–0.4 of a day, ≈ 1.2–2.4 working days, against the
2.5-day planning window, plus the three specialist disassembly cards which are
the likelier cost), up to 6 at the token-audit pace [H]**; the 36–58-card figure of roadmap 50 also covers the notes and
fix rounds that this plan counts as separate (it was an estimate before the
chain was cut to the real object list). A card that parks at a plan limit
waits for the window; nothing is reassigned.

## 11. Risks

| Risk | Why | Mitigation |
|---|---|---|
| The hero-on-object hook (S0-04/05) is wrong and every family inherits it | one note covers all platform-like objects; `0x4145D0` is unread (§2.36 open) | S0-05 ships with a real-game 120-tick test on each real placement; trees reuse the hook, they do not re-derive it |
| An object handler is larger than its span estimate (Water ≤ 2,448 bytes, `Finish` 3,776 shared with `Start`) | extrapolation from L1 (roadmap 50 U2) | builder cards hand back `needs_input` for a second slice; specialists record `[H]` rather than guess |
| L1-tuned draw tables hide failures in 0.1/0.2 | roadmap 50 U5 | S0-03 runs before any new family, with a census regression |
| Foreground / playfield Parallax change the look of 0.0 | `[H]` today | S0-12 states it; A11 allows a golden change only with the original as justification |
| Plan limit stalls the chain | one shared Claude subscription | cards park, never reassign; pacing §10 |
| Hand-play finds many defects | roadmap 50: 15 % rework | fix cards, debug-first, one per report; the chain does not wait for them |
| The select screen is larger than a card (look, pause rule, input swallowing, widescreen anchor) | its behaviour is documented only in part (§2.14.f); the screen is the game's own art and the engine has no pause or modal-screen layer yet | S0-15 pins it from the instructions first; S0-18 ships the open/step/close slice and hands back `needs_input` for the rest; Q96 holds what stays unread |
| The weapon adds a hero launch and a platform, so a mistake breaks the jump or the platform pass | the gate, the hop, the 26-tick use period, the platform surface and the pop are pinned and emulated (§2.45); the hero tick was read, not run | S0-20 is last before verification; synthetic tests prove the hero is unchanged without the weapon; L1 goldens byte-identical |
| Persistence (death, `Exit`, game over) of counts is guessed | §2.14.f lists the reset writers, not the per-level rebuild | S0-16 states it from the writers; S0-19 uses S0-02's carry-over code |
| The `End of demo` stand-in is the wrong choice | the original goes to `MAP` | Q1/Q2 in §12; the stand-in is one function and cheap to swap |

## 12. Maintainer decisions and their defaults

Asked once, on card t_6160fe88; work proceeds on the defaults below.

| # | Question | Default |
|---|---|---|
| Q1 | The *End of demo* dialog at the end of section 0: keep, or replace? | Keep unchanged, shown only after 0.2's `Finish` lift |
| Q2 | Map / level-selection screen | Out of scope; `Finish` goes straight to the dialog |
| Q3 | Weapon pickups and the weapon wheel | **Answered by the maintainer (2026-12-14): in the milestone** — "fully recreate weapons used in those sections with select screen". Section 0 has one weapon pot (0.2, `p1` = 3) and uses one weapon (§3.1); cards S0-15 … S0-20 |
| Q4 | Bonus section | Out |
| Q5 | Save / continue / password | Out |
| Q6 | Playtest cadence | One hand-play report per merged slice that the table in §9 marks playable |
| Q7 | Lives and coins between sub-levels | Carry as the original does (§2.38 decides the details), reset on game over |
| Q8 | Release | None until S0-14 is merged; the maintainer decides |

## 13. Verification (S0-14)

Run 2026-12-21 on `main` after PR #242 (S0-20), in the 1-CPU sandbox, against the maintainer's
install, read-only. Nothing was observed in a running `LOMAX.EXE`; the maintainer's hand-play
([`../section-0-playtest.md`](../section-0-playtest.md)) is the real proof. No release, tag or
version bump.

**What was run.** `compileall` ok; `pytest -m "not realgame"`: 3788 passed, 1 skipped (tkinter
absent); `pytest -m realgame` (Xvfb, dummy audio): 169 passed, including the seven new tests of
`tests/integration/test_section0_verify_real.py`; `slice --section 0 --sublevel {0,1,2} --ticks 900
--skip-entry` ran to 900 ticks (exit 0) on all three. Two mutations of the new tests were caught
(Up not held at the lift → chain test fails; `missing == 1` → census test fails).

**Scripted witness.** `solve` (FL16/FL21, enemies on, 120 s limit) found **no route** on 0.0 (furthest
grounded x 1444 of 3168 px), on 0.1 (furthest x 889 of 6352 px) and on 0.2 (no `Exit` placement; the
level ends with the `Finish` lift, which the solver does not know). That is the roadmap 50 §5.2
prediction. So **no input script walks any sub-level from `Start` to its end**; the chain test
teleports the hero into each `Exit` zone and under the lift.

**Frame time** (`scripts/bench_play.py`, 900 ticks, no pacing or audio, dummy SDL video, 1 CPU,
ms per frame, mean / p99 / worst of the whole frame; the engine tick alone is 0.23–0.29 mean):

| Level | mean | p99 | worst | fps equivalent |
|---|---:|---:|---:|---:|
| 0.0 | 5.62 | 8.82 | 9.99 | 177.9 |
| 0.1 | 5.90 | 8.81 | 11.84 | 169.6 |
| 0.2 | 5.78 | 8.14 | 10.68 | 173.0 |

All three are far inside the 16.7 ms budget of 60 Hz on this machine; the maintainer's machine is
not measured here.

**Smoke detail.** The default script (walk right, jump every 45 ticks) is not a player: in 900
ticks it ended 0.0 with 1 life left, 0.1 with 0 lives and no game over reported, and 0.2 with
3 lives. The run is clean (no exception, 900 ticks, a frame produced), nothing more.

| # | Item | Status | Evidence / what is left |
|---|---|---|---|
| A1\* | `play` 0.0 → 0.1 → 0.2 with the walk-in | **proven by test for the glue only**; not proven for playing through | `test_exit_chain_0_0_to_0_2`, `test_the_section_chain_by_teleport_ends_in_the_section_end` (hero teleported into each Exit zone); maintainer check |
| A2 | Lives, coins, helmets, weapon carry; death rebuilds one level | not proven for a played run | carry-over unit and realgame tests (`test_sequence_real`); maintainer check |
| A3\* | No placement missing in 0.1/0.2 | **proven by test** | `test_census_has_no_missing_placement[0.0/0.1/0.2]`, `test_census_counts_and_classes` |
| A4 | Mega platform | not proven by script | per-family tests (`test_platform_real`); maintainer check |
| A5 | Loose, falling, seesaw trees | not proven by script | `test_trees_real`, `test_seesaw_real`; maintainer check |
| A6 | Vissekop, water | not proven by script | `test_water_real`, `test_vissekop_real`; maintainer check |
| A7 | Ballon, Foreground, Parallax | not proven by script | `test_ballon_real`, `test_parallax_real`; no retail frame compared; maintainer check |
| A8\* | `Finish` lift launches, banner kind 4, section end | **proven by test with the hero teleported under the lift**; the walk to it is not proven; the end dialog is not exercised by a test here | `test_finish_real`, the chain test; maintainer check |
| A9 | Cue per level, no restart 0.1 → 0.2 | not proven in a running game | `test_music_levels`, `test_finish` (unit); maintainer check |
| A10\* | All layers through their own palette slot | **proven by test** (existing; S0-14 re-ran them, did not re-audit them) | `test_census_real` (pose 0, own slot, per placement), the per-family synthetic tests |
| A11\* | 0.0 at 320 byte-identical to 0.5.0, except where the original differs | **not re-measured by S0-14**; the full realgame suite (goldens included) passes | S0-13 called out the one intended change (the beanstalk strips); maintainer check |
| A12\* | 900 ticks per level, exit clean, frame time per level | **proven by test and measurement** | the smoke tests, the three `slice` runs, the table above |
| A13\* | Wheel opens, steps, closes, drawn at 320 and wide | **proven by test for behaviour**; look is a maintainer check | `test_wheel_real` and the wheel unit tests |
| A14\* | 0.2's `p1` = 3 pot gives selection 4, count 5, sound, HUD | **proven by test** for the item and the count; the sound is requested, not heard | `test_weapon_pot_real`; maintainer check |
| A15\* | Selection 4 behaves as §2.45 | **proven by test** on the engine's reading of §2.45; §2.45's `[H]` items stay open | `test_bubble_real`; maintainer check |
| A16 | Counts and selection persist over death, `Exit`, game over | partly: death/respawn and `Exit` by test; game over starts clean by construction, not tested end to end | unit tests; maintainer check |
| A17\* | Weapon clips draw all layers through their own slot | **proven by test** (existing; re-run, not re-audited by S0-14) | the synthetic asymmetric tests of S0-18…S0-20 |

\* starred in §6 as provable by test where cheap.
