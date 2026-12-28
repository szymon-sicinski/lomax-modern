# 58. Milestone — "Bonus levels, unlocked by freeing 50 lemmings"

> **Status: built, awaiting hand-play** (BON-B7, 2026-12-28; checklist
> [`../bonus-playtest.md`](../bonus-playtest.md), results in [§12](#12-verification-bon-b7-2026-12-28); no
> release is decided). The plan below is kept as written: §1 and §7 show the state before the build.
> Decided (plan card t_73a46086; the maintainer answered all 22 questions of
> [§9](#9-questions-for-the-maintainer) on 2026-12-24, "I agree with recommended answers"; folded in with
> BON-R1/R2 by card t_f03aa332, and **Q23–Q26 answered the same day, "Use recommended"**, recorded by card
> t_1ca17f15 — see [§0b](#0b-decisions-of-the-maintainer-2026-12-24) and
> [§8](#8-slice-list-with-owners-and-cards)). **No question is open.** Written against `main` = `88b02b5`, updated at `a558c51`. Docs only: no
> code, no game bytes, frames, art, text or hashes are in this page.
> Grades as in [`57`](57-map-and-autosave-milestone.md) and [`../file-formats.md`](../file-formats.md):
> **[V]** an instruction of `LOMAX.EXE` carries it (cited there), **[M]** measured on the maintainer's
> install (names and integers only), **[derived]** arithmetic, **[H]** a judgement or an unread step.
> **Anything not read is [H] and, where it matters, a question.** Two docs-only research cards read the
> rest of the original: **BON-R1** `t_d246a749` (flow, rules) and **BON-R2** `t_d2e9f34e` (the objects).

## Contents

0. [The maintainer's decision](#0-the-maintainers-decision)
   - [0b. Decisions of the maintainer (2026-12-24)](#0b-decisions-of-the-maintainer-2026-12-24)
1. [What exists today](#1-what-exists-today)
2. [What the original does, and where it differs from the decision](#2-what-the-original-does-and-where-it-differs-from-the-decision)
3. [The five bonus levels: census](#3-the-five-bonus-levels-census)
4. [Scope and non-scope](#4-scope-and-non-scope)
5. [Design options](#5-design-options)
6. [Research cards (docs only)](#6-research-cards-docs-only)
7. [Dependencies on the unfinished MAP cards](#7-dependencies-on-the-unfinished-map-cards)
8. [Slice list with owners and cards](#8-slice-list-with-owners-and-cards)
9. [Questions for the maintainer](#9-questions-for-the-maintainer)
10. [Risks](#10-risks)
11. [Acceptance sketch](#11-acceptance-sketch)
12. [Verification (BON-B7)](#12-verification-bon-b7-2026-12-28)

---

## 0. The maintainer's decision

> "Plan an implementation of bonus levels. They are not accessible via map, we unlock bonus level when
> we free 50 lemmings." (2026-12-24)

Taken as **two decisions**, kept as given, never silently changed:

- **D-B1** the bonus levels are **not on the level map**: the player cannot pick one with LEFT/RIGHT.
- **D-B2** a bonus level is **unlocked by freeing 50 lemmings**.

Everything else (when it starts, what the counter does after, which level plays, the rules inside, the
save) was not said; [§2](#2-what-the-original-does-and-where-it-differs-from-the-decision) shows what the
original does for each, and [§9](#9-questions-for-the-maintainer) asks.

## 0b. Decisions of the maintainer (2026-12-24)

The maintainer answered **all 22 questions** of [§9](#9-questions-for-the-maintainer): *"I agree with recommended
answers"*. So every **(rec.)** of §5 and §9 is decided; the rejected options are struck out in §9. Where an answer said
"as the original", the findings of BON-R1 (`file-formats.md` §2.67) and BON-R2 (§2.68) fill it in below; a finding
never overrides an accepted answer here, it is listed as a question (Q23–Q26) instead.

| Q | Decision | What BON-R1/R2 add (grade) |
|---|---|---|
| 1 | The bonus starts at the **end of the section**, after the `Finish` lift banner and before the map; the 50th lemming only earns it | the original also starts it after the 5.1 Airship's defeat, never after `Exit`, death, continue or game over, and a pending flag waits through `Exit` and death rebuilds [V; M, §2.67.b] |
| 2 | The counter goes back to **0** at the 50th | same [V] |
| 3 | Earnable again every 50, no limit, **never stacks** (one pending bonus) | same [V] |
| 4 | **Levels 21.0 … 21.4 in order, then 21.0 again** | the original's cursor `0x59F178` cycles 0…4 exactly so [V; M] |
| 5 | The position is **saved**; a new game resets it | the original resets it with a new game, a game over and a password; it advances when the bonus **loads**, so win, time-out, pit and death make no difference [V; M, §2.67.g] |
| 6 | Lemmings freed inside a bonus **count** (the counter is carried) | **moot:** no enemy is placed in the five levels, the counter's only adder is called by eight enemy handlers none of which exists there, so a bonus can never earn another bonus [V; M, §2.68.h] |
| 7 | Lives, coins, weapons and helmet are **carried in; what is collected or lost stays** | the original does exactly this; none of the three ways out writes any of them [V; M, §2.67.c] |
| 8 | A time limit **as the original**, no tally | **resolved:** a `Timer` of **54 s = 3,240 ticks** in all five levels; it stands still until the hero has landed, in the weapon wheel and while dying; at 0 the `TIME OUT` banner, no jingle, the map; **there is no tally** (the two addresses once read as one belong to the weapon wheel, which pauses the music in a bonus) [V; M, §2.67.d, f] |
| 9 | Death and pit **as the original** | **resolved:** a pit (4 of 5 levels have one) ends the bonus to the map, **no life lost**; no natural death was found (nothing there is harmful), but the ordinary rules apply if it happens: life −1, the same level again with the clock full [V; M, §2.67.e]. The new game-over flow on the last life is **not** covered: **Q26** |
| 10 | A pending bonus is **lost** at game over / continue | the original's continue screen clears the flag whatever is answered; the cursor stays [V; M, §2.67.b, e] |
| 11 | Esc leaves the bonus to the map; it **counts as played**; what was collected inside is **not saved**; the window close button quits at once | consistent: the cursor already advanced at load |
| 12 | Replays **count** and can earn a bonus | — |
| 13 | After the bonus, **the map**, on the newly unlocked section | the original does this too: the story section advances at the lift, **before** the bonus, and the `MAP` follows [M, §2.67.c] |
| 14 | Saved **twice**: at the section end (bonus already counted as taken), and when the bonus ends | — |
| 15 | One new saved number: **`bonus_cursor` 0…4** (the waiting flag is not saved) | — |
| 16 | The format version goes **1 → 2 with a migration** (old files read with the cursor 0) | a bump without a migration would set a player's save aside |
| 17 | The bonus ships in the **next release**, not with the map | **no bonus code may merge before the map release is cut**: the first build card is held (§8) |
| 18 | **No** save field is reserved now | B2 adds it with the 1 → 2 migration |
| 19 | `play --bonus N` (1…5) and launcher rows, never touching the save | — |
| 20 | The player sees what the original shows: the lift's look and the HUD box; no new text | **resolved:** the lift turns into the `TRAP` clip (84 keyframes) when the hero is within 100 px, with a star puff; the HUD `BONUS` layer means **a bonus is waiting**, shown from the 50th lemming until the bonus loads and **gone inside it** (§2.67.h; the engine's `Hud.bonus_level` must follow that, B5b) [V; M] |
| 21 | The map's panel is unchanged (0…49) | — |
| 22 | At the last modelled section: bonus first, then the End-of-demo dialog | — |

**Q23–Q26, answered the same day ("Use recommended")** — each one was found by BON-R1/R2 and is the suggested option:

| Q | Decision | Consequence |
|---|---|---|
| 23 | **Fix the backdrop `Parallax` art for every world** (each placement draws its own record) | changes the look of 1.0, 1.1, 1.2, 3.2, 5.1 (3 of 3 placements wrong) and 2.0, 2.1, 4.0 (3 of 4); card **O7a**, **not held**, in the map release. Poses, layers, order, lift, `p7`, sway and blend (**O7b**) are bonus-only: held with the bonus cards (§8) |
| 24 | **Draw the playfield `Parallax` everywhere** (depth index 0, behind the hero, with the blend) | changes the look of 5.0 (and 13.0); card **O6**, **not held**, in the map release |
| 25 | **Ship the 54 s bonus as modelled**; the maintainer's hand-play (C9) judges each level; a time-out costs nothing | no extra card; B7's checklist says what is not proven (Q122 a, i stay open in `05`) |
| 26 | **Game over inside a bonus ends the bonus and returns to the map** on the unlocked section, lives topped up as 57 Q18 | BON-B4 (and the flow in B5a) use that path; no continue screen, no section restart, no progress lost |

**What follows for the build (all [derived] from the table):** the bonus is *one level played with the carried
state*; nothing in the five levels can hurt the hero, there is no tally and no reward at the end; a bonus level has
**three exits** (its lift, the clock, a pit) and **no `Exit`**. The five levels need three object types the engine
lacks (`Timer`, `Flash`, the `Geld` landing coins) and three corrections to modelled ones (`Jumppad` numbers, cells
below the plane, `Parallax`); R2 sizes them S/M and none L (§2.68.j), so **no `specialist` card is needed** — every
card is `builder`.

**Q23–Q26 (answered 2026-12-24, all recommended, §0b):** the backdrop and playfield `Parallax` are fixed for
**every** world, which changes the look of eight **built story levels** (Q23, Q24 — cards O7a and O6, **not held**,
in the map release); the 54 s bonus ships as modelled and the maintainer's hand-play judges it (Q25, with Q122);
a game over inside a bonus ends it and returns to the map (Q26). BON-R1's Q121 (a)–(h) and BON-R2's Q122 (a)–(i)
stay in [`05-open-questions.md`](../research/05-open-questions.md); none blocks a card.

## 1. What exists today

| Piece | State on `main` | Where |
|---|---|---|
| The 50 rule | The 50th freed lemming sets `bonus_flag` and the counter goes back to 0; the flag is **never read** by play | `engine/hits.py` `kill_enemy`, `FREED_BONUS_AT = 50` |
| Hand-over | `carry_across_section` **clears the bonus flag**; `carry_across_exit` keeps it. A flag set during a section therefore dies at the hand-over | `engine/sequence.py` (§2.53.h item 8 says this is the stand-in on purpose) |
| The lift | The `Finish` lift has no "bonus look"; `play` prints "bonus flag set (BONUS not built)" | `engine/finish.py` |
| HUD | `Hud.bonus_level` exists (default False): draws the BONUS text layer in the box, drawn while a bonus is **waiting**, not inside it (BON-R1, §2.67.h) | `engine/hud.py` |
| Save | `SaveData.freed_lemmings` is clamped to 0…49; `bonus_flag` is **not** saved (Q20/Q21); `SAVE_VERSION = 1`; a file whose version is not 1 is renamed aside as "unknown version" | `save.py`, `engine/progress.py`, `engine/savestate.py` |
| Map | The panel shows the lemmings count (Q15); the map has no bonus entry (D-B1) | roadmap 57, `engine/mapscreen.py` |
| Levels | `BONUS.WLD` is read by the loader; no BONUS level is built or played; `MODELLED_THROUGH` = 5.0 | `engine/sequence.py`, [`56`](56-levels-0.3-to-5.1-milestone.md) §2 ("out") |
| Debug | `play --section S --sublevel M` starts a level directly and never reads or writes the save (Q25) | `cli.py` |

The save has been **designed but not released** (roadmap 57); this matters for the schema question
(Q16 below).

## 2. What the original does, and where it differs from the decision

*Every row marked "asked" below is now decided: see [§0b](#0b-decisions-of-the-maintainer-2026-12-24).*
All **[V]** from `LOMAX.EXE` unless marked; sources: [`../file-formats.md`](../file-formats.md) §2.10.a (2),
§2.23.f, §2.38.f, §2.53.h item 8, §2.22.d, §2.34.d, §2.12.d.

| Topic | The original | Maintainer's decision | Same? |
|---|---|---|---|
| Reachable from the map? | No. The map handler hands the story section to the selector and the player chooses nothing; `BONUS` is loaded by the **selector**, not by a map node | not on the map (D-B1) | **same** |
| What unlocks it | The shared enemy-defeat routine adds 1 to the freed-lemming counter; **at 50 it sets the bonus flag and resets the counter to 0** | 50 freed lemmings (D-B2) | **same** |
| When it starts | The flag is set mid-level. The selector (run only when a level *ends*: after the `Finish` lift banner, 120 + 64 ticks) loads `BONUS` **first**, before `MAP`. So **at the end of the section**, not at the 50th lemming | not said | **asked** (Q1) |
| Counter afterwards | 0 at the 50th; later kills count on from 0; a second 50 before the bonus is played sets the already-set flag (**no stacking**) | not said | **asked** (Q2, Q3) |
| Which level | `BONUS` has five sub-levels (planes 0…4 [M]); the selector uses a counter `0x59F178` that **cycles 0…4, one step per bonus**; a new game sets it to 0 | not said | **asked** (Q4, Q5) |
| Where play goes after | The map flag stays set, so the bonus level's end returns to `MAP`, which then loads the next story section | not said | **asked** (Q13) |
| Pit inside a bonus | The level ends and returns to `MAP`; **no life is taken** [V, §2.22.d] | not said | **asked** (Q9) |
| Pending flag, game over | The Continue handler clears the flag (`0x4245C0`); a new game clears it | not said | **asked** (Q10) |
| Music | cue 23 → disc track 24 `BONUS`, paused only while the weapon wheel is open; **there is no bonus tally** (BON-R1, §2.67.f) [V; M] | not said | R1 |
| Time limit, rewards, death rules | A `Timer` object (`p1 · 60` ticks) is placed in every bonus level [V partial]; BON-R1 read the rest: 54 s, then `TIME OUT` and back to the map, no life lost, nothing awarded; nothing inside can hurt the hero (§2.67.c–f) [V; M] | not said | R1, asked (Q7, Q8, Q9) |
| Replays | **None**: the original has no way to replay a section | the new map allows replays (roadmap 57 Q6/Q7) | **differs by design of the map** (Q12) |
| Saving the count | **None**: the password never carried lemmings (roadmap 57 §3) | the new save keeps it (57 Q21) | **differs by design of the save** (Q15, Q16) |

**What this means for the decision.** D-B1 and D-B2 both match the original, so nothing needs to be
overruled. The original has no *immediate* bonus: a plan that starts it at the 50th lemming is a
**departure**, not a port (Q1).

## 3. The five bonus levels: census

From the committed census (`docs/research/data/first-world-census.csv`, [M], names and integers only):
five sub-levels, one playfield plane each, **no sub-level reaches another by `Exit`** (each has a
`Finish`, no `Exit`; the `Finish` lift ends it, as do the time limit and a pit: §2.67.c).

| Level | Plane | Size px | Placements | Names that the engine does not have |
|---|---|---|---|---|
| 21.0 | 0 | 560 × 848 | 78 | `Flash` 44, `Geld` 1, `Timer` 1 |
| 21.1 | 1 | 640 × 976 | 107 | `Flash` 62, `Geld` 1, `Timer` 1 |
| 21.2 | 2 | 640 × 848 | 91 | `Flash` 42, `Geld` 1, `Timer` 1 |
| 21.3 | 3 | 2960 × 320 | 39 | `Geld` 1, `Timer` 1 |
| 21.4 | 4 | 640 × 976 | 44 | `Flash` 1, `Geld` 1, `Timer` 1 |
| **Σ** | | | 359 | `Flash` 149, `Geld` 5, `Timer` 5 |

- **Missing:** `Flash` (149; handler `0x4280E0`, 176 bytes), `Geld` (5; the fallback handler `0x434060`),
  `Timer` (5; `0x427EB0`, 560 bytes) — all **unread** (BON-R2).
- **Modelled elsewhere and used here:** `Generator` 29, `Moneybag` 52, `Pots` 28, `Jumppad` 11,
  `Magic box` 5, `Rope` 2, `Thief` 2, `Start` 5, `Finish` 5; `Mega platform` 13 (the census row says
  "not" but `engine/megaplatform.py` exists: a stale row, BON-R2 corrects it); `Parallax` 43 and `Music`
  5 are "partly".
- 21.3 is a **wide, flat** level (2960 × 320) unlike the four tall ones — the camera may need a check [H].
- **Sources of freed lemmings** inside: **none** — the 29 `Generator`s only make `Pots` and no enemy is placed
  (BON-R2, §2.68.h) [M]; so Q6 has nothing to count.

## 4. Scope and non-scope

**In scope**

- The five bonus levels (section 21, sub-levels 0…4) playable through the same engine as the story levels.
- The trigger (50th freed lemming), the pending state, the **start at the chosen moment**, the cursor
  (which of the five), the **return** to the map, and the rules inside as the answers fix them.
- The save fields and the schema decision (Q15, Q16); the debug start (Q19).
- The missing objects `Flash`, `Geld`, `Timer` (sized by BON-R2) and the bonus look of the `Finish` lift.

**Out of scope**

- Any bonus entry on the map (D-B1); a bonus chooser; a bonus menu; scores or high-score tables [V: no
  score exists, `hits.py`].
- Story sections 6 … 20; new music; any change to the story levels.
- The password system; new text (no new strings are written: only what the original draws).

## 5. Design options

Each option names its cost. The recommended one is marked **(rec.)** and repeated in [§9](#9-questions-for-the-maintainer).

**D1 — When the bonus starts.** (a) **at the end of the section** — after the `Finish` lift banner,
before the map — as the original **(rec.)**; (b) **immediately** at the 50th freed lemming, suspending the
level: needs a mid-level snapshot and resume that the engine does not have (the same missing mechanism
that roadmap 57 Q19 rules out), the largest option; (c) at the end of the current **sub-level** (`Exit`):
a hybrid with no original precedent.

**D2 — Shape of the flow.** A new **bonus step** between the `Finish` hand-over and the map: the section
ends → bonus pending? → run bonus level `21.k` → on its end the map opens (as for a finished section).
The map is untouched (D-B1). This reuses `LevelCursor`, `sections`, the carry rule and the map's
`MapEvent`; the new parts are the pending state, the cursor and the bonus level's own end rule (R1 (b)).

**D3 — Where the pending state lives.** (a) **in memory only**, consumed at the next section end
(exactly the original's lifetime) **(rec.)**; (b) also in the save (`bonus_pending`), so a quit between the
50th lemming and the section end keeps it. Today (a) holds by accident: the flag is cleared at the
hand-over. Under roadmap 57 Q19 a quit mid-section saves nothing, so a flag set mid-section is lost with
the section anyway; (b) would only matter if the bonus could start before the save (Q14).

**D4 — The cursor.** The next bonus level (0…4) must outlive a game session, or the first bonus plays every
time after a restart. It is **one number in the save**. (a) save it **(rec.)**; (b) derive it from
something already saved (for example the number of 50s earned) — needs a second counter anyway; (c) do not
save it: restart ⇒ bonus 0.

**D5 — Save timing around a bonus.** (a) **write at the `Finish` (as 57 Q17) with the bonus already counted
as taken, then write again when the bonus ends** (what the player collected inside) **(rec.)**: the section
is safe even if the player quits inside the bonus; a quit inside forfeits that bonus and what it gave;
(b) one write after the bonus: a quit inside loses the **section**, which breaks Q17; (c) write at the
`Finish` with a saved `bonus_pending` and replay the bonus at next start: a new rule the original does not
have.

**D6 — Schema.** Fields to add: `bonus_cursor` (0…4) and nothing else under D3(a)/D5(a). The file format
version is the question (Q16): `SAVE_VERSION` stays 1 **only if no save was released**; otherwise it goes
to 2 with a 1→2 migration that fills `bonus_cursor` = 0. The loader today rejects every version other than
its own and renames the file aside, so a version bump **without** a migration would put the player's save
aside as damaged.

**D7 — Rules inside.** Everything not read is R1/R2 ([H]): lives, coins, weapons, helmet and the freed
counter **cross** into and out of a `BONUS` load as they cross any level load ([V by scan], §2.12.c,
§2.38.f: no level load resets them), so the baseline is "a bonus is a level played with the carried
state". Time limit (`Timer`), tally, death: per R1; the options are in Q7–Q9.

**D8 — The player's cue.** In the original the `Finish` lift changes look when the flag is set (a `Bonus`
clip with a star puff), and the HUD box changes while it is set [V, §2.23.f, §2.12.d]. These are the only
warnings the player gets; no text is involved. Reproduce (rec.), or skip.

## 6. Research cards (docs only)

Created with this plan; routing reason 1 (binary reverse-engineering); both docs-only, no code:

| Card | Id | Answers | Writes |
|---|---|---|---|
| **BON-R1** | `t_d246a749` | every caller of the selector and writer of its trigger; how a bonus level ends and where play goes; the cursor's writers; death inside; the tally; the `Timer`; what the pending flag changes for the player | `file-formats.md`, Q121 |
| **BON-R2** | `t_d2e9f34e` | per level: what `Flash`, `Geld`, `Timer` do; goals; lemming sources; stale census rows; builder-size list | `file-formats.md`, census CSV, Q122 |

Slices that need their answers say so in [§8](#8-slice-list-with-owners-and-cards).

## 7. Dependencies on the unfinished MAP cards

Board state on 2026-12-24, after BON-B0 (roadmap 57 §8; MAP-05 and MAP-08 merged, MAP-09 running, the rest waiting):

| Card | State | Why the bonus waits |
|---|---|---|
| MAP-02 progress, MAP-03 save file, MAP-04 save ↔ state, MAP-06 reader, MAP-07 drawing | **done** | the bonus adds a field to `SaveData`/`CarriedState`/`savestate` (cheap now, a migration later) |
| **MAP-05** `t_da5bbd49` wire the save to the chain | **done** (PR #314) | the bonus step sits **between** the `Finish` hand-over and the map: it edits the same place in `engine/sequence.py` / `engine/run.py` |
| MAP-08 `t_71f151b7` map interaction | **done** (PR #316) | independent (the map gets no bonus entry) |
| **MAP-09** `t_0253ccbc` flow (`play` opens the map; map → level → section end → map) | todo | the bonus step is inserted in this loop; **cannot start before it** |
| MAP-10 `t_d9a23c2e` Esc confirmations | todo | defines Esc/quit inside a level; a bonus level must follow it (Q11) |
| MAP-11 `t_10b681f6` launcher | todo | the debug picker gains the bonus rows (Q19) |
| MAP-12 `t_75815022` verification and hand-play checklist | todo | a bonus checklist is a separate document |

**Hard dependency:** every code slice of this page that touches the flow waits for **MAP-09** (and MAP-05
before it). **Shared files** (`engine/sequence.py`, `engine/run.py`, `cli.py`) run one after the other,
as in 57 §8. The research cards and the docs have no dependency and can run now.

## 8. Slice list with owners and cards

Created by BON-B0 (`t_f03aa332`, 2026-12-24). Sizes are [H]. **Every code card is `builder`**; each ends with
`kanban_request_review(reviewer="reviewer")`, never `kanban_complete`; the coordinator merges after the verdict.
**Held (Q17):** the bonus ships in the **next** release, so no bonus code may merge before the map release is cut.
BON-B1 is created **blocked** (`needs_input`: "held until the map release is out; coordinator unblocks") and every
other build card is its descendant, so one unblock releases the chain.

| # | Card | Slice | Owner | Parents | Size |
|---|---|---|---|---|---|
| R1 | `t_d246a749` | BON-R1 the original's flow and rules (docs) — **done**, PR #315 | specialist | — | M |
| R2 | `t_d2e9f34e` | BON-R2 the objects of the five levels (docs) — **done**, PR #317 | specialist | — | M |
| B0 | `t_f03aa332` | Fold the answers and R1/R2 into this page; create the cards (this card) | lead | R1, R2 | S |
| B1 | `t_b6bbde3f` | **Pending state and cursor**: pure functions (`earn`, `take`, wrap 0…4), `bonus_cursor` on `CarriedState`; **blocked until the map release** | builder | B0 | S |
| B2 | `t_71af973e` | **Save field**: `bonus_cursor`, `SAVE_VERSION` 1 → 2, 1 → 2 migration, tests incl. an old file (Q16, Q18); **done**, format in [`usage.md`](../usage.md) | builder | B1 | S |
| B3a | `t_f54ace2a` | **`Timer`** (O1): the 54 s clock, digits, the `timed_out` signal | builder | B1 | M |
| B3b | `t_8a418adc` | **`Jumppad` numbers from the clip (O4) and open cells below the plane (O5)**; story levels proven unchanged | builder | B3a | S |
| B3c | `t_cc7d3993` | **`Flash` (O2) and `Geld` landing coins (O3)**: the look | builder | B3b | S |
| B4 | `t_e18be936` | **Load and end a bonus level**: 21.k, three exits, no life lost, death rules | builder | B3b | M |
| B5a | `t_f2a122b8` | **Flow**: the bonus step between the section end and the map, the two saves, game over | builder | B2, B4, **MAP-09** `t_0253ccbc` | M |
| B5b | `t_d73c3ab8` | **Waiting cue**: the lift's `TRAP` look and the HUD `BONUS` layer | builder | B5a, B3c | S |
| B5c | `t_93fe0499` | **Esc inside a bonus** (Q11) | builder | B5a, **MAP-10** `t_d9a23c2e` | S |
| B6 | `t_96654b77` | **Debug start**: `play --bonus N`, launcher rows | builder | B5c, **MAP-11** `t_10b681f6` | S |
| B7 | `t_1cfa7f19` | **Verification**: five levels at 320/426, `docs/bonus-playtest.md`, frame time, one end-to-end flow test | builder (verify) | B6, B5b | M |
| O7a | `t_7063a693` | **Backdrop `Parallax` draws its own record** (Q23): fixes 1.0, 1.1, 1.2, 2.0, 2.1, 3.2, 4.0, 5.1; before/after counts, goldens explained, frame time at none and ×4. **Built**: none of the eight story levels needs an O7b item | builder | — (**not held**) | S |
| O6 | `t_ebd3d05c` | **Playfield `Parallax` drawn behind the hero** (Q24): fixes 5.0 (and 13.0); same acceptance. **Built:** 2 story placements (5.0, 13.0) and 43 bonus ones now drawn, none of index 1 | builder | — (**not held**) | S |
| O7b | `t_7474be3a` | **Backdrop `Parallax` poses, layers, order, lift, `p7`, sway, blend** (bonus-only); **built** | builder | O7a | M |
| B8 | — | Review; **release decision (human)**; the maintainer's hand-play first (C9) | reviewer; human | B7 | — |

**O7a and O6 are not held (Q23, Q24 answered, 2026-12-24).** They fix story levels that are already built and
belong in the **map release**: no parent, `ready` now. Each card must give before/after counts per level, synthetic
tests, goldens that change with the reason ("intended"), `realgame` renders only **outside Git** for the
maintainer to look at, and frame time on the affected levels at presenter scaling `none` and `x4`. They are
"look only" (§2.68.j): the bonus can be finished and ended without them.
**O7b is bonus-only** [H]: animation (16 of 21 placements), layers (5), depth order (4, index 7), lift (5), sway (2)
and blend (2) are measured on the shared backdrop of the five bonus levels (§2.68.g rows 2–7); O7a is correct
without them, since it only picks the right record. The later sections use some of them too [M, O7a]: the right
records of sections 6–20 include multi-layer, blended and lifted ones, of which only the first keyframe is drawn,
opaque. It is created **blocked** like B1 (held until the map release,
child of O7a). O7a's first step measures whether any of the eight story levels' records needs one of those six
items; if so the card blocks (`needs_input`) and that item is split out of O7b into a card that is not held.
**Dependency order** (shared files `engine/sequence.py`, `engine/run.py`, `cli.py` run one
after the other): B1 → {B2, B3a}; B3a → B3b → {B3c, B4}; {B2, B4, MAP-09} → B5a → {B5b, B5c}; B5c + MAP-11 → B6;
{B6, B5b} → B7.

`specialist` was used only for R1 and R2 (routing reason 1); R2 sized nothing L (§2.68.j), so no build card needs it.

## 9. Questions for the maintainer

**Q1–Q22 were answered on 2026-12-24: "I agree with recommended answers"; Q23–Q26 the same day: "Use
recommended".** Every ✅ below is decided and every ~~struck~~ option is rejected; the decisions with what
BON-R1/R2 add are listed in [§0b](#0b-decisions-of-the-maintainer-2026-12-24). Q23–Q26 were found while folding
BON-R1/R2 in; they are at the end of this section.

**When and how a bonus starts**

1. **When does the bonus level start?** ✅ *Decided, as recommended: at the end of the section* — after the lift banner, before
   the map opens — as the original does; the 50th lemming only "earns" it. ~~*Other options:* immediately at the
   50th lemming (the level you are in is suspended; a big new mechanism); at the end of the current level
   (the next `Exit`), which is neither the original nor immediate.~~
2. **What does the counter do after the 50th?** ✅ *Decided, as recommended: it goes back to 0* (as the original); the next 50
   earns the next bonus. ~~*Other options:* reduced by 50 (the same result when exactly 50 is reached); never
   reset — a bonus at every total of 50, 100, 150 (looks the same on screen, but the counter would need to
   grow past the 49 the save allows).~~
3. **Can a bonus be earned again, and can two be waiting?** ✅ *Decided, as recommended: yes, every 50 freed lemmings, with no
   limit; if a second 50 is reached before the first bonus has been played, still only one bonus plays*
   (the original does not stack them). ~~*Other options:* each 50 queues one bonus (two waiting = two in a row);
   a bonus can be earned only once per game.~~
4. **Which bonus level plays?** ✅ *Decided, as recommended: the five levels in the original's order, one per bonus, and after
   the fifth it starts again at the first* (the original's counter cycles 0…4). ~~*Other options:* a random one;
   one chosen by the section just finished.~~
5. **Is the position in that order remembered?** ✅ *Decided, as recommended: yes, saved with the game* (so quitting does not
   restart at the first bonus; a new game restarts it, as the original). ~~*Other options:* not saved (every
   start of the game begins with the first bonus); saved but also reset when a new bonus cycle is complete.~~

**What it gives and takes**

6. **Do lemmings freed inside a bonus level count toward the next 50?** ✅ *Decided, as recommended: as the original after BON-R1
   reads it; until then, yes* — the bonus levels hold no enemy at all (BON-R2, §2.68.h) and the counter is carried like every
   other value. ~~*Other options:* no (the counter is frozen inside a bonus); yes, and a bonus can chain straight
   into the next one.~~
7. **What do lives, coins, weapons and helmet do inside and after?** ✅ *Decided, as recommended: nothing special — they are
   carried in, what you collect or lose stays when you come out* (that is how every level load works in the
   original [V]; BON-R1 will report anything the bonus does on top). ~~*Other options:* the bonus is a sealed
   room — you come out with exactly what you went in with, whatever you picked up (a new rule); or the bonus
   gives its own reward and nothing else is kept.~~
8. **Is there a time limit, and an end-of-bonus count?** ✅ *Decided, as recommended: as the original* — each bonus level places
   a `Timer`, and the original pauses the music for a "tally"; BON-R1 reads both, and what they do is
   reproduced as found. ~~*Other options:* no time limit; no tally (the level just ends).~~
9. **What happens on death, and on falling into a pit, inside a bonus?** ✅ *Decided, as recommended: as the original, which
   BON-R1 reads* — known today: a pit ends the bonus and returns to the map **without losing a life**.
   ~~*Other options:* death costs a life and restarts the same bonus; death ends the bonus with no life lost, so a
   bonus can never cost the player the game.~~
10. **What happens to a waiting bonus when the player runs out of lives and the section restarts?**
    ✅ *Decided, as recommended: it is lost* (the original's Continue clears the flag; with the saved-state restart of
    roadmap 57 Q18 the counter returns to its saved value anyway). ~~*Other options:* the bonus is kept;
    the 50 freed lemmings are kept but the bonus is not.~~
11. **What if the player quits (Esc, with the confirmation of 57 Q4) inside a bonus?** ✅ *Decided, as recommended: Esc leaves the
    bonus and opens the map; the bonus counts as played (the cursor moves on) and what was collected inside is not
    saved*; the window close button quits at once, as now. ~~*Other options:* the bonus stays waiting and plays
    again at the next section end; Esc is disabled inside a bonus.~~

**Edges of the map flow**

12. **Do replays of a finished section count freed lemmings, and can they earn a bonus?** ✅ *Decided, as recommended: yes,
    everything counts and a replay's end can start a bonus* — the same as lives and coins, which you already
    accepted can be collected by replaying (57 Q7); simplest and nothing to remember per section. ~~*Other
    options:* replays count lemmings but never start a bonus; replays do not count lemmings at all (needs the
    game to know the section was already beaten).~~
13. **Where does play go after the bonus?** ✅ *Decided, as recommended: to the map, exactly as after a finished section* — the
    miniature stands on the newly unlocked section (57 Q8). ~~*Other options:* straight into the next section
    without the map; back to the map on the section just finished.~~
14. **Is the game saved before the bonus, after it, or both?** ✅ *Decided, as recommended: both* — once at the end of the
    section (as 57 Q17, so the section is safe), with the bonus already counted as taken, and again when the
    bonus ends, with what you collected inside. A quit inside a bonus then forfeits only that bonus.
    ~~*Other options:* only after the bonus (a quit inside loses the finished section); at the section end with
    the bonus saved as "still waiting", played at the next start (a new rule).~~

**The save**

15. **What new thing does the save need to remember?** ✅ *Decided, as recommended: one number, which bonus level is next (0…4)*;
    the waiting flag is not saved (it is used up at the section end, Q1) and the counter already is.
    ~~*Other options:* also a "bonus waiting" flag (only needed if Q14's third option is chosen); nothing new (the
    first bonus plays every time).~~
16. **Does the file format version change, and what about old saves?** ✅ *Decided, as recommended: it depends on the release
    (Q17).* ~~If the bonus ships **in the same release as the map**, no save has ever been released, so the new
    field is added to version 1 in place and no old file exists to break.~~ Q17 = later, so: the version
    goes from 1 to 2 and the loader reads old files by filling the missing number with 0 — the loader today
    would otherwise set an old save aside as "unknown version". ~~*Other options:* add the field to version 1 even
    after the release (an old file is read with the field missing; a newer file in an older game is accepted
    and the field is ignored — works only if the new game never relies on the field); refuse old saves.~~ *Note:* if you already hold test saves from the map builds, tell us, because a version change would set
    them aside.

**Release and debug**

17. **Same release as the map, or the next?** ✅ *Decided, as recommended: the next release.* The map and the save are still
    being built (MAP-05 running, MAP-09 to MAP-12 waiting), 57 Q21 already says "no bonus rooms in that
    release", and the bonus needs three unread object types. ~~*Other options:* the same release, only if BON-R1
    and BON-R2 come back small and the maintainer accepts a later hand-play; or a later release together with
    the sections beyond 5.~~
18. **Reserve the save field now?** ✅ *Decided, as recommended: no, decide with Q17.* If the answer to Q17 is "next release",
    the field and the 1→2 migration are one small card then. ~~*Other options:* add `bonus_cursor` to the unreleased
    version-1 save now (one small change to a finished card, no migration ever); add it only when the bonus is
    built.~~
19. **How does the maintainer start a bonus directly for testing?** ✅ *Decided, as recommended: a command-line option that starts
    bonus level 1…5 (`play --bonus N`) and a row for each in the launcher's "Debug: start at a level" list; they
    never read or write the save* (57 Q25). ~~*Other options:* only through `--section 21 --sublevel N` (works only
    if the section table allows it, unchecked [H]); plus an option that starts a game with the counter at 49 so
    one freed lemming triggers it.~~
20. **What does the player see when a bonus is waiting?** ✅ *Decided, as recommended: what the original shows* — the lift at the
    end of the section changes its look and the HUD box changes; no new text. ~~*Other options:* nothing (the
    bonus just starts); a new message (needs new text and a font check).~~
21. **What does the map's panel show?** ✅ *Decided, as recommended: unchanged, the lemmings count 0…49* (57 Q15). ~~*Other options:*
    "n / 50"; hide the count.~~
22. **If the section just finished is the last one the build models, is the bonus played before the End-of-demo
    dialog?** ✅ *Decided, as recommended: yes, bonus first, then the dialog* (57 Q26). ~~*Other options:* the dialog first
    and the bonus is skipped; no bonus in a build whose last section is the demo end.~~

**Questions found by BON-B0, answered 2026-12-24 (BON-B0b).** Each is something BON-R1/R2 found that the first 22
answers did not cover; all four were answered "Use recommended".

23. **The backdrop's `Parallax` art (O7a, §2.68.g).** The engine drew (until O7a) every backdrop `Parallax` with the art of the
    world's *first* `Parallax` record; in the bonus levels 20 of 21 got the wrong art. Fixing it **also changes the look
    of eight story levels already built** (1.0, 1.1, 1.2, 3.2, 5.1: three of three; 2.0, 2.1, 4.0: three of four),
    which §4 ("any change to the story levels") put out of scope. ✅ *Decided, as recommended: (a) fix it for every
    world, as its own card, the story levels then look as the original* (the maintainer's hand-play of those levels
    is the check). Card **O7a** (`t_7063a693`) is **not held**. O7b (animation, layers, order, lift, sway, blend) is
    bonus-only and held with the bonus cards (§8). ~~*Other options:* (b) fix it for the `BONUS` world only;
    (c) leave it, the bonus backdrop stays wrong.~~
24. **The playfield `Parallax` in front of nothing (O6, §2.68.g).** All 43 in the bonus levels (translucent, depth
    index 0, behind the hero) are not drawn; the same rule exists once in 5.0 (a built level) and in 13.0. Drawing
    them is a look change in 5.0. ✅ *Decided, as recommended: (a) draw them everywhere.* Card **O6**
    (`t_ebd3d05c`) is **not held**. ~~*Other options:* (b) only in the `BONUS` world; (c) not at all.~~
25. **Is "reachable in 54 seconds" proven enough?** Routes to each lift were found **in this engine only**
    (§2.68.i); a replay on the original code separates after about 100 ticks, and 21.1 and 21.2 seem to need their
    bubble and hook pots. Nothing here is a time of the original. ✅ *Decided, as recommended: (a) ship as modelled
    and let the maintainer's hand-play (C9) judge each level, a time-out costs nothing.* ~~*Other options:*
    (b) first run a card that explains the one-tick difference (Q122 a), which may also touch story levels;
    (c) lengthen the limit — that departs from the original.~~
26. **Out of lives inside a bonus.** The original has no natural death in the five levels (§2.67.e) and, on the last
    life, shows the continue screen and replays the same bonus. The new game over (57 Q18) restarts the *section* from
    the saved state, but the bonus is played **after** the section was saved as finished. ✅ *Decided, as
    recommended: (a) game over inside a bonus ends the bonus and returns to the map on the unlocked section, lives
    topped up as 57 Q18 does* (a bonus can never cost the player progress). BON-B4 (`t_e18be936`) and the flow in
    B5a (`t_f2a122b8`) implement it; B4 blocks only if the game-over path cannot return to the map.
    ~~*Other options:* (b) the continue screen of the original (a screen the new flow does not have); (c) the
    section restarts.~~

## 10. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | ~~Three object types are unread and the level end, tally and death rules are unread~~ **Resolved by BON-R1/R2** (§2.67, §2.68). What stays unread: no recording of a bonus level exists; the 54 s reachability is shown only in this engine; the Airship entry was run with the banner called by hand (Q121 b, Q122 a, i) | Q25; B7's hand-play checklist says what is not proven |
| R2 | **Same files as the MAP cards** (`engine/sequence.py`, `engine/run.py`, `cli.py`): a parallel PR collides | slices wait for MAP-09 (§7); one shared-file card at a time |
| R3 | **Save schema** — the loader rejects any other version; a bump without migration sets a player's save aside | Q16; round-trip and old-file tests in B2; `bonus_cursor` is one number |
| R4 | **A bonus costs the player a section's progress** if it is saved after the bonus only | D5(a): save at the section end first |
| R5 | **Farming**: replays count lemmings (Q12) and bonuses give coins; lives can be collected | accepted by the maintainer for lives (57 Q7); revisit if Q12 is answered differently |
| R6 | **Census is stale** (`Mega platform`) and `Parallax`/`Music` are "partly": a bonus level may show a missing backdrop | BON-R2 corrects the rows; B7 compares the five levels by eye |
| R7 | **21.3 is 2960 × 320** (wide and flat), the others tall; camera and view rules were built for the story levels | B7 checks all five at 320 and 426 |
| R8 | **Authentic output**: `--authentic` must still match the original; the bonus step changes the order at a section end | the step exists only when a bonus is pending; levels are untouched |
| R9 | **Scope creep** toward scores, a bonus chooser or a bonus menu | out of scope (§4); any addition is a new decision |

## 11. Acceptance sketch

Written for the recommended answers; tightened after the answers. A line marked `*` is proven by a test.

- **C1\*** Freeing the 50th lemming sets the pending state and the counter becomes 0; the 51st counts from 1;
  a second 50 before the bonus plays still means one bonus (Q2, Q3).
- **C2\*** At the end of a section with a bonus pending, the bonus level `21.k` runs before the map; with none
  pending the flow is exactly as in roadmap 57; the map has no bonus entry (D-B1).
- **C3\*** The bonus levels follow the cursor 0…4 and wrap; the cursor is saved; a new game resets it (Q4, Q5).
- **C4\*** After the bonus, play returns to the map on the newly unlocked section (Q13).
- **C5\*** A pit inside a bonus returns to the map without losing a life; death, quit and game over follow the
  answers to Q9–Q11 (each has a test).
- **C6\*** Save: written at the section end and again after the bonus; a quit inside a bonus keeps the finished
  section; an old save loads; a damaged save is set aside (Q14, Q16).
- **C7\*** Debug start: `--bonus N` and the launcher rows never read or write the save (Q19).
- **C8** All five levels load and can be finished at 320 and 426 px; the missing objects are implemented as
  R2 reads them (B3).
- **C9** The bonus hand-play checklist (`docs/bonus-playtest.md`) is done by the maintainer before any version
  number or tag is decided.
- **C10\*** No game bytes, art or text are in the repository; no file is written into the game folder.

## 12. Verification (BON-B7, 2026-12-28)

Built on `main` = `9fa0b69` (with BON-O7b). Hand-play (C9) is **not done**:
[`../bonus-playtest.md`](../bonus-playtest.md).

### What the scripts show

- **The five levels** (`tests/integration/test_bonus_milestone_real.py`, real install, no input):
  each loads, draws every tick at 320 and 426 px, keeps the camera inside the plane and ends by
  time-out on tick 3688, 3689, 3686, 3685, 3686 (21.0 to 21.4). `play --bonus N --widescreen 16:9`
  starts for all five. The camera follow along 21.3 (2960 x 320, R7) is in `test_bonus_level_real.py`,
  with the hero teleported along the plane.
- **The flow** (`tests/unit/test_bonus_milestone.py`, synthetic): six sections through `play`, each
  with 50 lemmings freed, a `Finish` lift, a bonus ended by its own clock and the map; bonus levels
  0, 1, 2, 3, 4, 0; both saves read from the file each time.
- **Not shown:** that any lift can be reached by playing (C8 "can be finished" stays open), anything
  against a recording of the original, sound, a real window.

### Frame time

`scripts/bench_play.py <install> --section S --sublevel M --ticks 900`, with `--sprite-scale` and
`--widescreen 16:9`: headless, dummy video driver, no pacing, no audio, as for the map
([`57`](57-map-and-autosave-milestone.md), "Map frame time"). Each value is the median of three
interleaved rounds (load average 2.1 to 2.7). ms per frame over all 900 frames, the first ones
included, so `max` is mostly start-up (the map table leaves its fade-in out). The hero stands still,
so the camera does not scroll, and the level runs as an ordinary level (the bonus end rules are
off). Story levels 0.0 and 1.0 are the comparison.

| View | Sprite scale | Level | tick mean | draw mean | present mean | frame mean / p99 / max |
|---|---|---|---|---|---|---|
| 320 | 1 | 0.0 | 0.25 | 3.98 | 1.32 | 5.54 / 8.64 / 38.05 |
| 320 | 1 | 1.0 | 0.26 | 7.95 | 1.38 | 9.59 / 12.18 / 42.52 |
| 320 | 1 | 21.0 | 0.22 | 5.68 | 1.29 | 7.20 / 13.26 / 43.55 |
| 320 | 1 | 21.1 | 0.24 | 5.49 | 1.34 | 7.05 / 13.32 / 37.18 |
| 320 | 1 | 21.2 | 0.30 | 6.06 | 1.42 | 7.80 / 13.53 / 44.06 |
| 320 | 1 | 21.3 | 0.23 | 6.05 | 1.30 | 7.54 / 13.65 / 41.77 |
| 320 | 1 | 21.4 | 0.21 | 5.56 | 1.37 | 7.14 / 13.26 / 44.49 |
| 320 | 2 | 0.0 | 0.21 | 3.56 | 0.38 | 4.15 / 8.28 / 39.42 |
| 320 | 2 | 1.0 | 0.24 | 11.12 | 0.40 | 11.76 / 17.03 / 48.74 |
| 320 | 2 | 21.0 | 0.22 | 7.23 | 0.40 | 7.85 / 13.71 / 45.36 |
| 320 | 2 | 21.1 | 0.24 | 7.10 | 0.43 | 7.77 / 13.88 / 40.54 |
| 320 | 2 | 21.2 | 0.23 | 7.07 | 0.41 | 7.69 / 13.99 / 40.80 |
| 320 | 2 | 21.3 | 0.21 | 8.29 | 0.50 | 9.00 / 14.67 / 45.12 |
| 320 | 2 | 21.4 | 0.22 | 7.55 | 0.46 | 8.24 / 15.58 / 38.67 |
| 320 | 4 | 0.0 | 0.33 | 9.22 | 1.58 | 11.12 / 26.47 / 52.60 |
| 320 | 4 | 1.0 | 0.38 | 22.01 | 1.42 | 23.78 / 46.81 / 65.67 |
| 320 | 4 | 21.0 | 0.29 | 16.41 | 1.50 | 18.22 / 34.10 / 65.23 |
| 320 | 4 | 21.1 | 0.35 | 15.21 | 1.47 | 17.00 / 33.89 / 62.17 |
| 320 | 4 | 21.2 | 0.32 | 15.71 | 1.48 | 17.52 / 38.33 / 61.14 |
| 320 | 4 | 21.3 | 0.27 | 18.63 | 1.56 | 20.42 / 40.29 / 65.19 |
| 320 | 4 | 21.4 | 0.28 | 16.81 | 1.68 | 18.79 / 41.98 / 73.55 |
| 426 | 1 | 0.0 | 0.30 | 4.89 | 1.58 | 6.73 / 10.25 / 38.65 |
| 426 | 1 | 1.0 | 0.30 | 10.46 | 1.55 | 12.28 / 16.24 / 47.27 |
| 426 | 1 | 21.0 | 0.28 | 7.42 | 2.10 | 9.81 / 16.87 / 48.17 |
| 426 | 1 | 21.1 | 0.29 | 6.85 | 1.94 | 9.08 / 16.18 / 42.14 |
| 426 | 1 | 21.2 | 0.26 | 7.11 | 1.93 | 9.30 / 15.64 / 38.60 |
| 426 | 1 | 21.3 | 0.23 | 7.81 | 1.97 | 9.92 / 15.99 / 39.57 |
| 426 | 1 | 21.4 | 0.22 | 6.87 | 1.99 | 9.06 / 16.22 / 42.10 |
| 426 | 2 | 0.0 | 0.24 | 4.25 | 0.58 | 4.98 / 10.21 / 42.53 |
| 426 | 2 | 1.0 | 0.26 | 14.61 | 0.60 | 15.47 / 28.08 / 50.89 |
| 426 | 2 | 21.0 | 0.25 | 8.93 | 0.63 | 9.82 / 15.73 / 49.84 |
| 426 | 2 | 21.1 | 0.25 | 8.48 | 0.54 | 9.26 / 16.95 / 42.48 |
| 426 | 2 | 21.2 | 0.30 | 8.60 | 0.66 | 9.53 / 17.33 / 46.64 |
| 426 | 2 | 21.3 | 0.22 | 9.64 | 0.60 | 10.47 / 17.35 / 45.40 |
| 426 | 2 | 21.4 | 0.24 | 8.88 | 0.72 | 9.85 / 17.54 / 41.74 |
| 426 | 4 | 0.0 | 0.36 | 10.78 | 2.16 | 13.31 / 34.47 / 62.50 |
| 426 | 4 | 1.0 | 0.34 | 27.93 | 1.82 | 30.10 / 52.93 / 80.03 |
| 426 | 4 | 21.0 | 0.30 | 19.71 | 1.95 | 21.97 / 47.31 / 70.88 |
| 426 | 4 | 21.1 | 0.32 | 18.17 | 1.85 | 20.42 / 42.10 / 61.41 |
| 426 | 4 | 21.2 | 0.33 | 19.46 | 1.91 | 21.77 / 47.35 / 69.28 |
| 426 | 4 | 21.3 | 0.28 | 22.50 | 2.01 | 24.62 / 50.42 / 68.73 |
| 426 | 4 | 21.4 | 0.28 | 19.66 | 1.89 | 21.85 / 41.05 / 69.30 |

At sprite scale 1 and 2 every mean is inside a 60 Hz frame (16.7 ms). At scale 1 the bonus levels
(mean 7.05 to 7.80 ms at 320) are between 0.0 (5.54) and 1.0 (9.59). **At scale 4 their mean is above
16.7 ms** (17.00 to 20.42 ms at 320, 20.42 to 24.62 at 426), as is 1.0's (23.78 and 30.10); 0.0's is
not (11.12 and 13.31). Not fixed here. This is one loaded machine and a software video driver.
