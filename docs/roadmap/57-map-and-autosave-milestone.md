# 57. Milestone — "Start on the level map, and save automatically"

> **Status: decided — build cards created** (plan card t_656f8d6e; the maintainer answered all 30
> questions of [§9](#9-questions-for-the-maintainer) on 2026-12-23; folded in by card t_34d6f652, see
> [Decisions](#decisions-of-the-maintainer-2026-12-23)). Written against `main` = `e0f7652` (the levels
> chain 1.0–5.1 is mostly merged; see §7). The build cards for slices 2 … 9 are listed in
> [§8](#8-ordered-slice-list-with-owners-and-cards). Two docs-only research cards
> ([§6](#6-research-cards-docs-only)) feed them. No code, no game bytes, frames, art, text or hashes are in
> this page.
> Grades as in [`56`](56-levels-0.3-to-5.1-milestone.md) and [`../file-formats.md`](../file-formats.md):
> **[V]** an instruction of `LOMAX.EXE` carries it (cited there), **[M]** measured by a command on the
> maintainer's install (names and integers only), **[derived]** arithmetic, **[H]** a judgement or an
> unread step. **Minimalise guessing:** anything not read is `[H]` and, where it matters, a question.

## Contents

0. [Decisions of the maintainer (2026-12-23)](#decisions-of-the-maintainer-2026-12-23)
1. [What the maintainer asked for](#1-what-the-maintainer-asked-for)
2. [What exists today](#2-what-exists-today)
3. [What the original does (and why this milestone differs on purpose)](#3-what-the-original-does-and-why-this-milestone-differs-on-purpose)
4. [Scope and non-scope](#4-scope-and-non-scope)
5. [Design options](#5-design-options)
6. [Research cards (docs only)](#6-research-cards-docs-only)
7. [Dependencies on the unfinished level chain](#7-dependencies-on-the-unfinished-level-chain)
8. [Ordered slice list with owners and cards](#8-ordered-slice-list-with-owners-and-cards)
9. [Questions for the maintainer](#9-questions-for-the-maintainer)
10. [Risks](#10-risks)
11. [Acceptance sketch](#11-acceptance-sketch)
12. [Appendix A — asset inventory (filled by MAP-R2)](#appendix-a--asset-inventory-filled-by-map-r2)
13. [Verification (MAP-12)](#verification-map-12)

---

## Decisions of the maintainer (2026-12-23)

The maintainer answered all 30 questions of [§9](#9-questions-for-the-maintainer). **Every recommended
answer is accepted, except the four below.** Text marked *[derived]* is the coordinator's consequence of a
decision, not something the maintainer wrote; the maintainer may overrule it.

**Changed answers**

- **Q4 (start / back / quit).** As recommended (Enter or Space starts the chosen level; Esc inside a level
  returns to the map and the unfinished section is not kept; Esc on the map quits) **and Esc needs an extra
  confirmation in both places**: in a level, before returning to the map; on the map, before quitting.
- **Q6 (replay equipment).** A replayed section is played with the player's **current** equipment — what
  the save holds now — **not** the equipment of the first arrival. Therefore **no per-section arrival
  snapshots** exist (D2 is decided as option (b), see §5).
- **Q7 (finishing a replay).** Finishing a replayed section **does save** what the player ended with (lives,
  coins, freed lemmings, helmet, weapons, as Q20). The *furthest-reached* mark is **never lowered**. The
  maintainer accepts that lives can be collected by replaying.
- **Q15 (top-right panel).** The panel is **kept**; instead of the password it shows the **lives, lemmings
  and coins** counts. (The pad symbols and the password caption stay out, §4.)

**Consequences** *[derived from Q6 / Q7 by the coordinator]*

- **Q18 (lives run out).** Back to the map; the section restarts with the **current saved equipment**
  (which is what it was entered with, because nothing is saved mid-section, Q17/Q19); the lives are topped
  up to the starting number if the save held fewer.
- **Q20 (what is saved).** The carried state (lives, coins, freed lemmings, worn helmet, spare helmet,
  selected weapon, six weapon counts) **plus the furthest section reached**. No snapshots.
- **Window close button.** Nobody asked. **It keeps closing the game at once, without a confirmation**
  (only Esc is guarded, Q4); nothing is saved at that moment (Q19).
- **Release contents.** Sections follow Q27: 0 … 5 if the level chain closes, otherwise every section whose
  verification slice passed at the cut-off.

**Accepted as recommended** (short form; the full text of each stays in §9): Q1 one stop per section; Q2
label "LEVEL 1" … "LEVEL 6"; Q3 arrow keys and A/D (arrows only under `--keys original`); Q5 unlocked =
up to the furthest reached; Q8 miniature starts on the newest unlocked section, then the next after a
finish, else on the section just played; Q9 glide at a fixed speed, keys ignored meanwhile; Q10 original
64-tick fades and the map's music cue, no move sound; Q11 level view rules, camera follows and clamps;
Q12 inactive arrows dimmed; Q13 original arrow art if MAP-R2 finds one, else two procedural triangles;
Q14 crate kept as decoration (reversed in part 2026-12-27, see Q14); Q16 no marks on finished sections; Q17 save at a section end only; Q19 quit
mid-section saves nothing; Q21 lemming count stored, no bonus rooms; Q22 `--new-game` plus a launcher
"Start over" with confirmation; Q23 one file in the per-user data folder; Q24 readable versioned JSON,
damaged file renamed aside; Q25 debug and special runs never read or write the save; Q26 End-of-demo dialog
then the map on the last section; Q27 as above; Q28 ~~no title screen~~ (reversed, the title shipped:
[`59`](59-title-screen.md)); Q29 launcher picker kept and relabelled
"Debug: start at a level"; Q30 release waits for the maintainer's hand-play.

---

## 1. What the maintainer asked for

1. **The map is the start screen.** By default the game opens on the level-selection map; a launcher or
   CLI start-at-level option stays only as a **debug override**. Deliberate difference from the original:
   **no password system and none of its UI.** The map shows a miniature Lomax where he is on the journey.
   **LEFT** moves the miniature to the previous section, **RIGHT** to the next. On the first level LEFT is
   inactive (does nothing); on the last *unlocked* level RIGHT is inactive. Mockup (outside Git):
   `artifacts/map-milestone/maintainer-mockup.jpg` — the original map picture with a hand-drawn
   "<- LEVEL X ->" at the top centre, the password panel scribbled out and the crate top left.
   *(Answer to Q15, 2026-12-23: the panel itself stays and shows the lives, lemmings and coins counts in
   place of the password; only the password and its pad symbols are gone.)*
   Also asked: *check whether an original asset can serve as the back/forward arrows.*
2. **Automatic save.** After a finished section the game saves helmet, weapons, lives, coins and lemmings.
   **No save management for the player** for now (no slots, no menu), automatic only.
3. **Plan the next release** as "the levels now being built plus these two features".

The maintainer also supplied the original screen
(`artifacts/map-milestone/original-map.jpg`, outside Git). What it shows, read by eye and checked against
the file ([§3](#3-what-the-original-does-and-why-this-milestone-differs-on-purpose)): a wide painted
landscape; a wooden crate at the top left; a framed panel at the top right headed with the password
caption and eight round pad symbols; a miniature Lomax among the castles and trees left of centre; the
villain standing on the right; a small blue shape in the bottom-left corner.

## 2. What exists today

| Piece | State on `main` | Source |
|---|---|---|
| Level chain | `play --section S --sublevel M` starts one level and chains on `Exit` (inside a section) and `Finish` (to the next section) up to a limit | `engine/sequence.py` (`LevelCursor`, LV-02, [`../file-formats.md`](../file-formats.md) §2.53.j) |
| Where a session ends | `MODELLED_THROUGH = (5, 0)` since LV-26 (the End-of-demo dialog); `--modelled-through S.M` raises it up to `MODELLED_LIMIT = (5, 1)` | `engine/sequence.py` |
| Hand-over rule | `carry_across_exit` / `carry_across_section`: lives, coins, freed lemmings, bonus flag (cleared at a section hand-over), worn helmet, helmet in flight (returns to the head), spare helmet, weapon selection, six weapon counts, HUD flash timer | `engine/sequence.py`, §2.38.f, §2.53.c/h |
| `play` default | with no `--section`, `play` takes the old single-world path (`--world`, default `VILLAGE`) | `play --help` [M] |
| Launcher | a level picker (`DEMO_LEVELS`, one row "MEDIEVAL level 1" plus every section of the executable's table marked modelled or not), passing `--section/--sublevel`; the debug toggles map to `--debug-lives/-helmet/-spare/-weapons` | `launcher/core.py` |
| Per-user files | the launcher config lives in `%APPDATA%` / `~/Library/Application Support` / `$XDG_CONFIG_HOME` (default `~/.config`); **nothing else is written to disk** by the game, and `--perf-out` refuses a path inside the game folder | `config.py`, AGENTS rule 6 |
| Map screen | **none.** The map level (section 22, `MAP.WLD`) is skipped: the `Finish` hand-over is an atomic unload / load / build ([`56`](56-levels-0.3-to-5.1-milestone.md) §4, §2.53.j) | — |

## 3. What the original does (and why this milestone differs on purpose)

**[V] from `LOMAX.EXE`** (file-formats §2.10.a (4)–(5), §2.53.b, §2.53.c):

- A new game goes `TITLE` → `MAP` → section 0, and a `Finish` goes (lift banner) → `MAP` → next section.
  **The map is a transit screen: it hands the story section number to the loader and the player chooses
  nothing.** Its update waits a fixed delay, fades in over 64 ticks, writes sub-level 0 and the story
  section every tick, and any key (mask `0x1F8` or bit `0x40`) starts the 64-tick fade out. So **LEFT/RIGHT
  selection, "unlocked" and replay do not exist in the original**; they are new design, not a port.
- The story section is `+1` at the lift banner; **nothing else** is written by the map round trip, so lives,
  credits, coins, lemmings, helmets and weapons cross exactly as they cross an `Exit` (§2.53.a).
- **There are no save files.** Progress is the password [S1][S2]: it packs the section (5 bits), lives
  (5 bits), continues (2 bits) and a 4-bit checksum into eight pad symbols (§7–§8 of the same file; the
  decoder `0x417A43`–`0x417A9C` resets the game and sets section, lives, credits). The password therefore
  **never carried** helmet, weapons, coins or lemmings: **the maintainer's save is a larger state than the
  original ever persisted** [derived from the password layout; whether the new-game reset also zeroes
  weapons is [V] §2.38.f].
- The map's own cue is the `Music` placement with `p1` = 18 (disc track 19), no ambience (§2.53.b) [M].

**[M] `MAP.WLD` read with the repository's own loader (names and integers only).** One playfield plane,
**960 × 240 px**, 37 placements: `Little Hero` ×21 (`p1` = 1 … 21, x = 88 … 661, y = 154 … 181; NMY
record 8, a two-frame `HERO` clip), `Mapforeground` ×9 (clips `PARA`, `ZOOM`, `ATEM`/`RAUG`), `Message` ×2
(`p1` 2 and 3, at (20, 220) and (300, 220); both remove themselves on the map, §2.66.f), `Music` ×1,
`MapTrapdoor` ×1 (53, 53), `Zoom Colors` ×1, `Map Control` ×1 (143, 34), `Start` ×1 (211, 22). Ten `ANIM`
chunks, none named; 17 NMY records. What they do was read by MAP-R1: `file-formats.md` §2.66.

**Answered by MAP-R1 (§2.66, 2026-12-23; these were [H] when the plan was written):**

- The **21 `Little Hero` placements are the 21 journey positions**: node `p1` = story section + 1, one
  miniature at a time, no unlock or visited state (§2.66.b, §2.66.e) [V, M].
- The **original shows a 320-px view of the 960-px plane** (only 716 px of it are painted, A.6). `Map Control` starts it at the far right end,
  zoomed in, and pans and zooms out to the miniature (§2.66.c) [V, M]. A wider view is a port decision
  (Q120 d).
- The **crate top left is `MapTrapdoor`**, the entry trapdoor of §2.20; it drops the full-size hero on to
  the tree beside it (§2.66.d) [V, M].
- The **small blue shape bottom left is not a `Message`** (this plan first took it for the hat of §2.18.b):
  both `Message` placements delete themselves in the build (§2.66.f) [V, M]. What the shape is stays [H]
  (Q120 b).
- The **password panel and its eight pad symbols are drawn by `0x4243C0`**; the frame is a separate call
  from the symbols (§2.66.g) [V, M]. The empty frame can be drawn on its own (MAP-R2, A.5).

## 4. Scope and non-scope

**In scope**

- A map screen drawn from the original `MAP.WLD` picture, with the miniature Lomax, LEFT/RIGHT stepping
  between sections, a "LEVEL X" label and two arrows (art: see [§5](#5-design-options) D4), and the
  **top-right panel showing the lives, lemmings and coins counts** (Q15; frame art: D9).
- Two **Esc confirmations**: in a level before returning to the map, on the map before quitting (Q4).
- The map is the **default start** of `play` and of the launcher's *Play*.
- Entering the chosen section's first level and **returning to the map** at a section end (and from a
  level, per Q4).
- A **progress model** (furthest section reached) deciding what is unlocked.
- **Automatic save** after a finished section (what and when: Q17–Q21), loaded at start; one file, no UI.
- The **debug override**: `--section/--sublevel/--modelled-through` (and the launcher's level picker,
  relabelled) start a level directly as today and **do not touch the save** (Q25).
- Docs, a hand-play checklist, a changelog fragment, no game bytes.

**Out of scope (maintainer instruction or this plan's boundary)**

- **The password system and every piece of its UI**: no password caption, no pad symbols, no entry screen,
  no encoder/decoder, no "your password" text. (The panel *frame* stays and shows the counts, Q15.)
- **Save slots, a save menu, "continue" screens, the credits/continue counters of the original**, cloud or
  profile features; any user-facing save management (a `--new-game` switch is the only reset, Q22).
- The `BONUS` rooms (the 50-lemming flag, §2.10.a (2)); the `TITLE` screen and attract demos; the `MAIN`
  continue screen. *(Later: the bonus levels are [`58`](58-bonus-levels-milestone.md) and the title
  screen is [`59`](59-title-screen.md); the attract demos and the continue screen are still out.)*
- Sections 6 … 20 (HAUNTED, WEST, ED worlds); anything not modelled stays unreachable (Q26, Q27).
- New music or sound design; nothing is composed.
- Any change to the levels themselves; the current chain cards are untouched.

## 5. Design options

Each option names what it costs. The recommended choice is marked **(rec.)** and repeated in the questions.

**D1 — Selection granularity.** (a) **one stop per section** (6 stops for 0 … 5; the level inside runs
0.0 → 0.1 → 0.2 by `Exit` as in the original) **(rec.)**; (b) one stop per sub-level (14 stops: 0.0, 0.1,
0.2, 1.0 …) — closer to the word "level", but the original never lets a player enter sub-level 1 or 2
of a section from the map, and a sub-level entered cold has no entry/walk-in precedent for an arbitrary
start (it does: `--sublevel` today, but with the fresh entry); (c) sections on the map and a second pick
for the sub-level. The 21 map positions fit (a) [H]; (b) would need 14 positions the file does not have.

**D2 — Where the arrival state comes from when a level is entered from the map.** **DECIDED: (b)**
(maintainer, Q6, 2026-12-23). ~~(a) a snapshot of the carried state taken when the section was first
reached~~ *(rejected: no per-section snapshots)*; **(b) the latest save, whatever the section** — replaying
section 0 with section 5's weapons is accepted; ~~(c) a fresh new-game inventory every time~~ *(not
chosen)*. Consequence *[derived]*: a section entered from the map, whether new or replayed, starts from the
one saved carried state; finishing it writes the ended state back (Q7).

**D3 — What "unlocked" means.** (a) every section up to the furthest one the player has *reached*
(finished section `k` unlocks `k + 1`) **(rec.)**; (b) everything up to the last modelled section (no
progression, a pure level picker); (c) only the next section after the furthest finished one (no replay).

**D4 — Arrow art.** (a) an original sprite, if MAP-R2 finds one (usable as is or mirrored); (b) draw two
small triangles in the picture's palette (procedural, no asset) **(rec. until MAP-R2 reports)**; (c) the
text characters "<" and ">" in the HUD font if the font has them. **MAP-R2 (2026-12-24): (a) is possible.**
`MAIN` `Cset` `STAR` is a right-pointing triangle, usable as is and mirrored, but dark on the black sky; (c) is
ruled out, the font has neither character. ~~Brightened original or (b) is a look decision for the maintainer (A.1).~~ **DECIDED (maintainer, 2026-12-24): (a), the original mirrored for left, twice as bright when active, as stored when inactive.**

**D5 — The miniature's movement.** (a) a short glide along a straight line between the two node positions
at a fixed speed, input ignored while gliding **(rec.)**; (b) an instant jump; (c) the original's
behaviour, if MAP-R1 finds one (unread).

**D6 — The save.** *Content (decided, Q20/Q6/Q7):* the carried state — lives, coins, freed lemmings, worn
helmet, spare helmet, selected weapon, six weapon counts — plus the **furthest section reached**; **no
per-section snapshots**. A finished section (first play or replay) overwrites the carried state with what
the player ended with and raises the furthest mark only if the section is beyond it, never lowers it.
*Container:* one human-readable file (JSON with a `version` number), written atomically (write a
temporary file next to it, then rename), in a **per-user data directory outside the game folder and outside
the config file** **(rec.)**; a corrupt or unknown-version file is renamed aside and the game starts a new
game with a one-line notice, never a crash. No checksum or obfuscation (no cheat protection; the
maintainer asked for none). It is the first file the game writes besides the launcher config, so AGENTS
rule 6 applies: the *component owns the operation*, it refuses any path inside the game folder, and it
has a test that proves the round trip (write, read, equal) and the refusal.

**D7 — What triggers the save.** (a) the section end only (the `Finish` hand-over, after the lift banner)
**(rec., the maintainer's wording)**; (b) also every sub-level `Exit`; (c) also on quitting.

**D8 — The screen's geometry.** The plane is 960 px wide, painted to x 715 (A.6; no effect in sections 0 … 5). Rec.: the same view rules as a level
(`state.view_w` 320 or 426, "a wider window pillarboxes, it never shows more world", `--sprite-scale`
applies as in levels), the camera follows the miniature horizontally and is clamped to the picture, the
`Zoom Colors` and fade effects only if MAP-R1 says they are the screen's. Without MAP-R1 the camera rule is
[H].

**D9 — The top-right panel (Q15, decided).** The panel stays and shows the **lives, lemmings and coins**
counts instead of the password. Art options: (a) **the original frame without the password art**, if
MAP-R2 finds that the frame can be separated from the caption and pad symbols — **it can (MAP-R2, 2026-12-24,
A.5): take (a)**, nothing of the panel is painted into the picture; (b) **a procedural frame** in the picture's palette drawn
over the area, if the frame is baked into the picture together with the password art (the original
picture cannot be edited in Git, and no art is committed); the numbers use the game's own HUD font (the
renderer already draws lives and coins this way). The map-screen card (slice 6a) reads Appendix A and
takes (a) or (b) from MAP-R2's verdict; (b) is the fallback and needs no asset. If the picture carries the
password art *inside the panel area* and no layer can hide it, the panel area is covered by (b) —
the cover is drawn, never copied.

## 6. Research cards (docs only)

Created with this plan (specialist is justified by routing reason 1, *binary / format reverse-engineering*;
both are docs-only and change no code):

| Card | Id | What it answers | Writes |
|---|---|---|---|
| **MAP-R1** | `t_6cf31b1e` | The original MAP handler: which `Little Hero` placement is shown for which section, what `Map Control`, `Mapforeground`, `MapTrapdoor` and the two `Message` objects do, every key the screen reads, whether any unlock/visited logic exists (expected: none), the tick timeline | `file-formats.md` §2.66, open question Q120 |
| **MAP-R2** | `t_8df6092c` | Asset inventory of `MAP.WLD`, `MAIN.WLD`, `TITLE.WLD`: arrow candidates (as is / mirrored / not an arrow), glyphs for "LEVEL X", the miniature, the crate, what draws the password panel and whether the frame can be separated, the palette and width of the picture | Appendix A below, contact sheets under `artifacts/map-milestone/` (outside Git), Q120 |

**Already answered, no card:** *what state the original carries between sections* — §2.53.c and the
`carry_across_*` code (all rows of §2.38.f cross; the password stores only section and lives, §3).
MAP-R2 is told to rebase on this plan's branch; both cards carry the "docs only, no game bytes" rules.

## 7. Dependencies on the unfinished level chain

State of the board on 2026-12-23 (cards of roadmap 56; "done" = built and reviewed):

| Needed for | Cards | State |
|---|---|---|
| Sections 0, 1 playable end to end | S0-*, LV-02 … LV-10 | done (default `MODELLED_THROUGH` = 1.2 today) |
| Section 2 (2.0, 2.1) | LV-11 … LV-15 done; **LV-16** (Clock, Zoom Colors, ScrollMap variants) **ready**; **LV-17** (verify section 2) todo | **open** |
| Section 3 (3.0 … 3.2) | LV-18 … LV-25 | done |
| Sections 4 and 5.0 | **LV-26** (verify 4.0 and 5.0) ready | **open** |
| 5.1 (the Airship, end of the target) | LV-27 … LV-30 done; **LV-31**, **LV-32** (the fight), **LV-33** (closing verification) | **open** |

What the **map needs** from the chain:

- The map and the save do **not** need 5.1. They need only `MODELLED_THROUGH`: the **last unlocked
  section is clamped to the highest section the build models** (Q26/Q27). The features can be built and
  verified on sections 0 … 1 today and widen as LV-17, LV-26 and LV-33 move the constant.
- **The release should contain every section whose verification slice passed by the cut-off** (Q27);
  recommended target: sections 0 … 5 (14 levels) if LV-33 lands, otherwise through the last verified section.
- **Order risk:** every verification slice (LV-17, LV-26, LV-33) edits `MODELLED_THROUGH`. The map slices
  must read that constant, not copy it, so the chain's cards keep working (§10 R4).

## 8. Ordered slice list with owners and cards

**Cards created 2026-12-23** (card t_34d6f652, after the maintainer's answers). Owner names are the
routing table's (specialist = research/docs, builder = code). Every build card is a `builder` card in its
own worktree, takes its code from `.claude-agent/bin/claude-task` (a plan limit parks the card, never
reassigns it), starts with a *"PR #N not merged yet"* check on its predecessors (block with kind
`dependency`), merges `origin/main` first, adds a `changelog.d/MAP-NN.*.md` fragment, uses synthetic
fixtures only, and ends in `kanban_request_review(reviewer="reviewer")`; the coordinator merges after the
verdict. All code slices keep the default `play` (the map) separate from the debug path.

| # | Slice | Card | Owner | Needs (parents) | Output |
|---|---|---|---|---|---|
| 0a | **MAP-R1** the original map screen | `t_6cf31b1e` | specialist (docs) | — | `file-formats.md` §2.66, Q120 |
| 0b | **MAP-R2** asset inventory, arrows, the panel frame | `t_8df6092c` | specialist (docs) | — | Appendix A, contact sheets outside Git |
| 1 | **MAP-01** answers folded into this page | `t_34d6f652` | lead | the maintainer | this page, "decided" |
| 2 | **MAP-02 Progress model**: a pure `Progress` (furthest section + the one carried state; **no snapshots**), `finish_section` (a replay saves too, furthest never lowered), clamp to `MODELLED_THROUGH`, pure LEFT/RIGHT navigation, game-over life top-up, the Q8 selection rule | `t_ecb10fdc` | builder | 1 | `engine/progress.py` + tests |
| 3 | **MAP-03 Save file**: schema (`version`, the carried state + furthest section), atomic write, load, damaged / too-new handling, data-directory resolver, refusal inside the game folder, `--new-game` reset helper | `t_5652ffd3` | builder | 1 | `save.py` + tests |
| 4a | **MAP-04 Save ↔ state mapping**: capture at a section end, restore on entry, game-over restore with top-up, clamp of a too-far saved section without rewriting | `t_21723e08` | builder | 2, 3 | `engine/savestate.py` + tests |
| 4b | **MAP-05 Wire the save to the chain**: one write at the `Finish` hand-over (replays too), entry from the saved state, game-over result, `SectionResult` values, debug runs never read or write (Q25) | `t_da5bbd49` | builder | 4a, LV-16 `t_d725904d`, LV-31 `t_fec2cf65` | `engine/sequence.py`, `engine/run.py` (**shared**) |
| 5 | **MAP-06 Map data reader**: `MAP.WLD` → picture, 21 node positions, crate, panel rectangle, camera function; opt-in `realgame` integers | `t_4de9b85e` | builder | 1, MAP-R1, MAP-R2 | `engine/mapscreen.py` (data part) |
| 6a | **MAP-07 Map drawing**: picture, miniature, "LEVEL n", two arrows (dimmed when inactive), **the top-right panel with lives, lemmings and coins** (D9), fades, glide function | `t_260aec95` | builder | 5 | `engine/mapscreen.py` (draw part) |
| 6b | **MAP-08 Map interaction**: LEFT/RIGHT/A/D, glide, Enter/Space, Esc as an event, window close, music cue, a headless-testable loop | `t_71f151b7` | builder | 6a, 2 | `engine/mapscreen.py` (loop) |
| 7a | **MAP-09 Flow**: `play` opens the map; map → level → section end → map; `--new-game`; the End-of-demo dialog then the map (Q26); the debug override unchanged | `t_0253ccbc` | builder | 4b, 6b | `cli.py`, `engine/run.py` (**shared**) |
| 7b | **MAP-10 Esc confirmations**: in a level before returning to the map, on the map before quitting; the window close button stays unconfirmed | `t_d9a23c2e` | builder | 7a | `engine/run.py` (**shared**) |
| 8 | **MAP-11 Launcher**: *Play* opens the map; the picker becomes "Debug: start at a level"; "Start over" with confirmation | `t_10b681f6` | builder | 7a | `launcher/` only |
| 9 | **MAP-12 Verification**: smoke on the map at 320 and 426, the hand-play checklist (`docs/map-playtest.md`, no game text), save round trip on real sections, frame time, README | `t_75815022` | builder (verify) | 7b, 8 | checklist + report |
| 10 | **Review and release decision** (version number, tag: **human**, never an agent); the maintainer's hand-play comes first (Q30) | — | reviewer; human | 9 | — |

**As built, MAP-05** (`engine/savesession.py`, `run_slice(save_session=...)`). With a session one run is one
section: the `Finish` writes the save and ends the run instead of handing over; at the last modelled section the
run keeps going for the End-of-demo dialog. A game over writes nothing and ends the run 120 ticks later, so its
jingle is heard ([H]: the engine draws no game-over banner and the original's length is not read). The lives
top-up is remembered by the session, not in the file: after quitting and restarting, a section is entered with the
saved lives. A failed write is reported in the run's events and `SaveSession.error`, and the game goes on.
`SectionResult.LEFT_TO_MAP` is set by the confirmed Esc of MAP-10.

**As built, MAP-09** (`engine/mapflow.py`, `play`). With no level option `play` alternates the map and the
chosen section's first level under one `SaveSession`. The debug override is `--section`, `--sublevel`,
`--modelled-through`, `--skip-entry`, `--world`, `--playfield` and `--debug-*`; `--new-game` is refused with it.
An install without a readable section table or `MAP.WLD` starts directly, with a note, and leaves the save
alone. After a section has ended, Esc (or the dialog's key) leads to the map. The window close button always
quits. `--seconds` counts map and level ticks together.

**As built, MAP-10** (`confirm.py`, `engine/mapscreen_loop.py`, `play`). Esc in an unfinished section asks
"RETURN TO THE MAP?", Esc on the map "QUIT THE GAME?"; `Enter`/`Y` confirms, `Esc`/`N` cancels, other keys are
ignored. Nothing is ticked while the question is open, so the level needs no pause state and
`engine/run.py` is unchanged; the music plays on and `P` still pauses it. The words are this project's, the
glyphs the install's `CSET`. The close button leaves at once, also from the open dialog. Frames of the open
dialog count towards `--seconds`. The debug override has no dialog.

**Order and shared files.** The running level chain (LV-16 `t_d725904d`, LV-17 `t_47fcec78`, LV-26
`t_ea3438e3`, LV-31 `t_fec2cf65`, LV-32 `t_65fe9c82`, LV-33 `t_eecfc13e`) edits `engine/sequence.py` (the
`MODELLED_THROUGH` constant), engine object modules and possibly `engine/run.py` and `cli.py`. Therefore:
MAP-02, 03, 04, 06, 07, 08 and 11 add new files or touch only `launcher/` and **never edit** those three
files, so they run beside the chain; the three cards that edit them (MAP-05, 09, 10) run **one after the
other** (parents), MAP-05 additionally waits for LV-16 and LV-31, and each of the three checks the open PR
list at start and blocks (kind `dependency`) while a chain PR changes those files beyond the one-line
constant. The chain cards LV-17, LV-26, LV-33 move only that constant; the map cards read it and never copy
it (R4). **The chain cards themselves are not changed by this plan.** Estimated size [H]: 2 = S, 3 = S-M,
4a = S, 4b = M, 5 = S-M, 6a = M, 6b = S-M, 7a = M, 7b = S, 8 = S, 9 = M.

## 9. Questions for the maintainer

**All 30 answered on 2026-12-23** — see [Decisions](#decisions-of-the-maintainer-2026-12-23): every
recommended answer was accepted except Q4, Q6, Q7 and Q15 (changed) and Q18, Q20 (adjusted as a
consequence, *[derived]*). Below, the rejected parts of the recommendations are ~~struck~~ and the
decision is marked **DECIDED**; the questions are kept for the record.

Each has a **recommended answer** and two or three options, in plain words. Answering "as recommended"
to all is enough; please just correct the ones you want different.

**The map and the choice of level**

1. **What does LEFT/RIGHT step through?** *Recommended: sections* — six stops (0 … 5), one per place on the
   journey; inside a section the levels follow one another by themselves, as in the original.
   *Other options:* every single level (0.0, 0.1, 0.2, 1.0 … — 14 stops); or sections on the map and a
   second pick for the level inside.
2. **What does the label at the top centre say?** *Recommended: "LEVEL 1" … "LEVEL 6"*, counting from 1
   (players count from 1; the debug flags and these docs keep counting from 0).
   *Other options:* count from 0 like the docs; or the plain "section.level" code (for example "1.0").
3. **Which keys move the miniature?** *Recommended: the left/right arrow keys and also A/D* (the game's
   default key layout), and only the arrows under `--keys original`. *Other options:* arrows only; also a
   gamepad later.
4. **How does the player start a level, and get back to the map?** *Recommended: Enter or Space starts the
   chosen level; Esc inside a level returns to the map (progress of the unfinished section is not kept);
   Esc on the map quits the game.* **DECIDED: as recommended, plus an extra confirmation for Esc in both
   places (before returning to the map, before quitting).** *Other options:* a separate key (for example M) for "back to the map" and
   Esc keeps quitting; or no way back except finishing or losing the section.
5. **What does "unlocked" mean?** *Recommended: every section up to the furthest one reached* — finishing a
   section unlocks the next; RIGHT stops at the furthest one. *Other options:* all sections the build
   models are open from the start (a plain level picker); or only the next section after the furthest one
   finished, with no replay.
6. **Can finished sections be replayed, and with what equipment?** ~~*Recommended: yes, with the equipment
   the player had when first arriving at that section* (the save keeps one small snapshot per section
   reached), so replaying never makes the later game easier.~~ *Other options:* **with the current/latest
   saved equipment** (simple, but section 1 can then be played with section 5's weapons); or always with a
   new game's equipment. **DECIDED: replay with the player's CURRENT equipment; no per-section
   snapshots.**
7. **Does finishing a replayed section change the save?** ~~*Recommended: no, except it can raise the
   "furthest reached" mark if it was the furthest.* A replay never overwrites a later section's
   snapshot.~~ *Other options:* a replay overwrites everything from that section on (the older state is
   lost); or a replay overwrites that section's own snapshot only. **DECIDED: yes, finishing a replay
   saves what the player ended with (lives, coins, lemmings, helmet, weapons); the furthest-reached mark
   is never lowered; collecting lives by replaying is accepted.**
8. **Where does the miniature stand when the map opens?** *Recommended: on the newest unlocked section at
   start; after a finished section, on the next (newly unlocked) one; after losing or leaving a level, on
   the section that was just played.* *Other options:* always on the furthest section; always where the
   player left it.
9. **How does the miniature move?** *Recommended: a short glide between the two places at a fixed speed
   (keys ignored while it moves), with the two-frame animation the map file has for him.* *Other options:*
   an instant jump; or exactly the original's behaviour once MAP-R1 has read it.
10. **Fades and sound on the map.** *Recommended: the same 64-tick fade in and out as the original, the map's
    own music cue (the game's own cue for the map, played through the same disc/music path as the levels, so
    silent without a disc image just as now), no extra move sound.* *Other options:* no fades (a plain cut);
    a small sound per step (which one is not yet chosen — nothing is composed).
11. **Widescreen and scaling.** The map picture is 960 px wide, more than the 320/426-px view.
    *Recommended: the same rules as levels* — the view follows the miniature and is clamped to the
    picture, `--widescreen`, `--scale` and `--sprite-scale` behave as in a level, `--authentic` stays
    320 × 240 at 1×. *Other options:* stretch the picture to fill a wide window; or always show a fixed
    320-px window centred.
12. **How are the two arrows drawn when they cannot be used?** *Recommended: shown dimmed* (the maintainer's
    "inactive"), so the player sees the end of the road. *Other options:* hidden; or drawn normally and
    simply ignoring the key.
13. **Which art for the arrows?** *Recommended: decide after MAP-R2 reports; if no original sprite is an
    arrow, draw two small triangles in the picture's colours* (nothing copied, no asset). *Other options:*
    the "<" ">" characters in the game's own HUD font (if the font has them); or hold the release until a
    suitable original sprite is found.
14. **What is the crate top left for?** *Recommended: keep it as the decoration it is in the picture* (it is
    probably the trapdoor art of the level entry [H]). *Other options:* hide it; or use it to show something
    useful (for example the lives and coins), which this plan would add as a slice.
    **REVERSED IN PART (maintainer, 2026-12-27: "There should be large lomax that exits from the box."):** the
    crate is no longer decoration only. It opens and the full-size hero drops out of it on to the flowering
    tree and waits there, on every visit, as in the original (`file-formats.md` §2.66.d). Input does not wait
    for him, and the original's camera pan and zoom stay out.
15. **What fills the top-right panel area now the password is gone?** ~~*Recommended: nothing — the panel
    and its symbols are not drawn at all.*~~ *Other options:* the same frame showing the saved lives, coins,
    helmet and weapon; or the frame showing the name or number of the section under the miniature.
    **DECIDED: keep the panel; in place of the password it shows the lives, lemmings and coins counts**
    (art question: D9, MAP-R2).
16. **Should finished sections be marked on the map** (for example a small tick or a dimmed place)?
    *Recommended: no marks in this release* — the arrows and the label already tell the story.
    *Other options:* a mark on finished sections; or a different miniature pose on a finished one.

**What is saved, and when**

17. **When is the game saved?** *Recommended: at the end of a section only* (after the lift banner, as you
    asked). *Other options:* also after every sub-level (between 0.0 and 0.1); or also when the window is
    closed.
18. **What happens when the lives run out?** *Recommended: back to the map, the section can be started
    again with the equipment it was ~~first~~ entered with, and the lives topped up to the starting number if
    the save had fewer* (so a bad save can never trap the player). **DECIDED *[derived from Q6]*: the
    section restarts with the current saved equipment, which is what it was entered with.** *Other options:* the whole progress is
    reset (the original's game over → new game); or the player continues in the section with a fixed
    set of lives.
19. **What happens when the player quits in the middle of a section?** *Recommended: nothing is saved; the
    next start opens the map at the last saved state.* *Other options:* save a "resume here" state
    (not possible mid-level without a new snapshot mechanism — a later feature); or save the carried state
    at quit.
20. **What exactly is saved?** *Recommended: everything the original carries from section to section, not
    only the five you named:* lives, coins, freed lemmings, the worn helmet, the **spare helmet**, the
    **selected weapon**, the six weapon counts, plus the furthest section reached ~~and the per-section
    snapshots of Q6~~. **DECIDED *[derived from Q6]*: no snapshots.** *Other options:* exactly your five (the spare helmet and the selected weapon then reset
    to their defaults after every load); or additionally the bonus flag (it is always cleared at a section
    hand-over in this game, so it would never be stored).
21. **What about the lemming count and the 50-lemming bonus?** *Recommended: store the count only;* the
    bonus rooms stay out of this release (§4) and the count has no effect yet.
    *Other options:* cap the count at 49 so a later bonus feature starts clean; or do not store the count
    until the bonus rooms exist.
22. **How does the player start over?** *Recommended: a documented `--new-game` switch for `play` and a
    "Start over" button in the launcher (with a confirmation); no in-game menu.* *Other options:* the
    player deletes the save file by hand (documented in the README, nothing else); or a key on the map.
23. **Where does the save file live?** *Recommended: one file in the per-user data folder* (for example
    `$XDG_DATA_HOME/lomax-modern/save.json`, the Windows and macOS equivalents), outside the game folder,
    separate from the launcher's config, one save for the whole installation. *Other options:* next to the
    launcher config file; or one save per game folder (so two installs do not share progress).
24. **File format and damage.** *Recommended: readable JSON with a version number, written safely (never a
    half-written file); a damaged or too-new file is renamed aside and a new game starts with a one-line
    notice; no checksum or secrecy.* *Other options:* a compact binary file; or a checksum so a
    hand-edited file is refused.
25. **Do debug and special runs write the save?** *Recommended: `--section`, `--sublevel`,
    `--modelled-through`, `--skip-entry` and every `--debug-*` switch (infinite lives, free helmet and
    weapons) **never read or write the save**, so QA runs cannot spoil real progress and a spoiled save
    cannot leak in; `--authentic` is the same game with the faithful look and **does** use the map and the
    save.* *Other options:* every run saves, even the debug ones; or `--authentic` also never saves.

**Edges of the release**

26. **What happens after the last section the build models?** *Recommended: the existing End-of-demo
    dialog, then the map opens on that last section with RIGHT inactive; the save keeps "all modelled
    sections finished"; a newer build with more sections simply unlocks the next one.* *Other options:* the
    dialog and quit; or straight to the map without a dialog. (A save from a newer build that names a
    section this build does not model is clamped to the last modelled one and left untouched.)
27. **Which sections does the release contain?** *Recommended: 0 … 5 (all 14 levels) if the level chain
    closes (LV-16, LV-17, LV-26, LV-31 … LV-33), otherwise every section whose verification slice passed
    at the cut-off, with the map and the save shipped either way.* *Other options:* ship now through the
    sections that are verified today (0 and 1) and add the rest in later releases; or hold the release
    until 0 … 5 are all done.
28. **Is there a title screen or "press a key" before the map?** **[Reversed 2026-12-27: the maintainer put a title screen into the current release, and it is built; see [`59`](59-title-screen.md).]** *Recommended: no — the game opens
    directly on the map* (as you asked). *Other options:* a one-second plain fade-in with no text;
    or a one-line "press a key" before the map.
29. **What does the launcher's level picker become?** *Recommended: keep it, relabel it "Debug: start at a
    level" under the advanced options, with the normal *Play* button opening the map.* *Other options:*
    remove it from the launcher and keep `--section` on the command line only; or keep it unchanged in
    the main window.
30. **Does the release wait for the maintainer's hand-play?** *Recommended: yes, as for section 0 — a
    hand-play checklist (slice 9) and your sign-off before any version number or tag is decided (a human
    decision).* *Other options:* release after the reviewer's approval and the automated checks only.

## 10. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | ~~**No original arrow asset.**~~ **Found by MAP-R2** (A.1): one dark triangle in `MAIN.WLD`; the risk left is its low contrast. | D4(b) procedural triangles are the fallback; MAP-R2 decides; the feature does not wait on art |
| R2 | **The map's own logic is unread** (`Little Hero` handler, `Map Control` camera, the key mask). A faithful camera/animation is [H]. | MAP-R1 first; D5/D8 default to simple, documented rules; a note beats a guess |
| R3 | **The plane is 960 px wide (painted: 716)** against a 320/426-px view; the miniature's 21 positions are one journey, only 6 are reachable. | the camera follows and clamps (D8); only reachable nodes are stepped through |
| R4 | **The chain's verification cards move `MODELLED_THROUGH`.** The map slices read it, so an unfinished section never appears; a copied constant would break either feature or chain. | one source of truth; a test that the last unlocked section equals the constant |
| R5 | **First file the game writes** (AGENTS rule 6, read-only by default): a bug could corrupt a save or write into the game folder. | D6: refuse paths in the game folder; atomic write; version; corrupt → aside; round-trip test; the debug runs never write (Q25) |
| R6 | **Authentic output.** `--authentic` and the default output of finished levels are kept byte-identical to the original; a map at the start changes what `play` opens with. | levels are untouched; the map is a new screen; headless `slice` and `bench_play` stay on the debug path, so the benches and goldens do not change |
| R7 | **Test hygiene.** Real-game tests exist for the map picture; all other tests are synthetic. The picture and the screenshots are game art. | opt-in `realgame` tests, integers only; mockup and extracted images stay under `artifacts/` |
| R8 | ~~Snapshot design (Q6) adds a per-section record~~ **retired: no snapshots (Q6 decided).** Replacement risk: a replay overwrites the carried state (Q7), so a wrong carry changes the player's save, and lives can be collected by replaying (accepted by the maintainer). | one carried state; the field list is the existing one (§2.38.f); a test asserts capture → restore equals `carry_across_section` output |
| R12 | **Window close is unguarded** (nobody asked; only Esc is confirmed, Q4). A close mid-section loses that section's progress by design (Q19). | documented in the README and the hand-play checklist; revisit only if the maintainer asks |
| R9 | **Save from a newer or older build** (more or fewer modelled sections). | version number; clamp; never rewrite a save the build did not understand (Q26) |
| R10 | **Scope creep toward a menu** (slots, password, options). | out of scope in §4; any addition is a new decision card |
| R11 | **MAP-R2 starts before this PR merges** (its card is ready now). | its card says rebase on this branch; it edits only Appendix A and Q120 |

## 11. Acceptance sketch

Tightened after the answers (2026-12-23). A line marked `*` is proven by a test where that is cheap.

- **C1\*** `play GAME_DIR` with no level option opens the map; `play --section S` starts that level
  directly and neither reads nor writes the save.
- **C2\*** On the first section LEFT does nothing; on the furthest unlocked section RIGHT does nothing;
  in between both move one section.
- **C3\*** Finishing a section writes the save once (and nothing is written at a sub-level `Exit`, at a
  game over, at Esc-to-map or at quit); restarting the game opens the map on the right section with the
  carried state of Q20 (no snapshots); a damaged file starts a new game without a crash.
- **C3a\*** Replay (Q6/Q7): a section entered from the map starts with the **current** saved equipment;
  finishing a replayed section saves what the player ended with and **never lowers** the furthest mark.
- **C3b\*** Game over (Q18, *[derived]*): back to the map; the section restarts with the current saved
  equipment and the lives topped up to the starting number if fewer; nothing is written by the game over.
- **C4** The map looks like the original picture **without the password art**, at 320 and 426 px, with the
  label and the two arrows; the arrows are dimmed at the ends; **the top-right panel shows the lives,
  lemmings and coins counts** (Q15).
- **C4a\*** Esc in a level and Esc on the map each open a confirmation; cancel changes nothing; confirm
  returns to the map / quits; the window close button quits at once without a confirmation (Q4).
- **C5\*** The save file is never inside the game folder; no game bytes or art are in the repository.
- **C6** The hand-play checklist (`docs/map-playtest.md`) is done by the maintainer before any version or
  tag is decided (Q30).

## Appendix A — asset inventory (filled by MAP-R2)

*Card MAP-R2 (`t_8df6092c`), 2026-12-24. Names, sizes and counts only.* Every `ANIM` frame of `MAP.WLD` (10 sprite
types, 49 frames), `MAIN.WLD` (148, 1,145) and `TITLE.WLD` (24, 148) and every `CELL` (982, 1, 2,044) was decoded and
looked at on contact sheets [M]. A silhouette scan (four directions, solid or outline) was run over the same frames and
cells as a cross-check: of its hits only A1 below is an arrow; the others are parts of figures, puffs, pots, digits or
landscape [M, sorted by eye]. **No other world file was searched.** *Byte* is the 1-based sprite byte of a keyframe
(`type_index` + 1); sizes are the opaque pixels, w × h. The sheets are in `artifacts/map-milestone/map-r2/` (outside
Git).

### A.1 Verdict

1. **There is an original arrow.** `MAIN` `Cset` clip `STAR` (byte 141, frame 2) is a solid triangle **pointing right**,
   13 × 9 px. **Right arrow: usable as is. Left arrow: usable mirrored.** Together with `SEL ` (frame 1, a rounded bar)
   it reads as the START / SELECT buttons of a console pad [H, by its look and its neighbours, the pad symbols].
   Nothing was found that draws either clip on the PC: the tag `SEL ` occurs nowhere in the executable, and none of the
   three places that push `STAR` was seen to use the `Cset` record (`Items`, `Flash`/`Flash2`, and the `Flas` handler)
   [V by scan; a computed tag cannot be excluded].
2. **Its weakness is brightness.** On the black sky it has mean luminance 40 and peak 119 of 255; the font's letters
   have 116 and 222 [M]. Drawn dimmed for "inactive" (Q12) it nearly disappears. Two ways out, both a choice for the
   maintainer [H]: draw the **active** arrow brightened (about 2 ×) and the **inactive** one as stored; or draw a
   procedural triangle in the font's greys. `arrow-choices-on-black.png` shows them side by side.
   **Decided (maintainer, 2026-12-24): the first way** (active brightened 2 ×, inactive as stored; see D4).
3. **"LEVEL n" exists twice**: in the 8-px font, and as banner lettering (a whole-word sprite plus big digits).
4. **The password panel can be drawn empty**, at any size, from original art: it is a nine-piece window, a separate call
   from the symbols and the caption. D9 (a) holds; no procedural frame is needed.
5. **The picture is painted only 716 px wide**, not 960 (A.6).

### A.2 Arrow, cursor and marker candidates

| Candidate | File, record, clip | Byte / frame | Size | Palette slot | Verdict |
|---|---|---|---|---|---|
| **START triangle** | `MAIN` `Cset` `STAR` | 141 / 2 | 13 × 9 | 6 | **arrow: right usable as is, left usable mirrored** (dark, see A.1) |
| SELECT bar | `MAIN` `Cset` `SEL ` | 141 / 1 | 12 × 8 | 6 | not an arrow |
| Pointing hand | `MAIN` `Cset` `HAND`, 2 frames | 138 / 1, 2 | 22 × 24, 21 × 22 | 6 | not an arrow: the finger points up and to the right, about 45°. **It is the original's selection cursor** (below); mirrored it points up-left |
| Pad triangle | `MAIN` `Cset` `GREE` | 144 / 3 | 15 × 16 | 0 | points **up**; an arrow only if turned by 90°, which also turns the button's shading. Not recommended: it is a password symbol (§4 excludes those) |
| Pad square, cross, circle; `R1` | `MAIN` `Cset` `PINK`, `BLUE`, `RED `; `R1  ` | 144 / 1, 2, 4; 5 | 15 × 16; 19 × 12 | 0 | not an arrow |
| `+ - ( ) /` glyphs | `MAIN` `Cset` `CSET` | 143 / 41–46 | ≤ 6 × 7 | 6 | not an arrow; the font has **no `<` or `>`**, so D4 (c) is ruled out |
| Empty icon box | `MAIN` `Icons` `SECH` (last pose) | 72 / 1 | 16 × 16 | 0 | not an arrow; possible frame for a marker |
| Yellow star, 3 sizes | `MAIN` `Bonus` `STAR` | 116 / 1–3 | 15 × 16, 11 × 10, 7 × 6 | 9 | not an arrow; possible "finished" marker (Q16 decided: none) |
| Blue sparkles | `MAIN` `Trapdoor` `STA1`, `STA2`, `STE1`–`STE4` | 90, 91, 127–130 | ≤ 23 × 23 | 9 | not an arrow |
| Lock, padlock, chain, tick | — | — | — | — | **none exists in the three files** |
| Any sprite of `MAP.WLD` | trees, stump, wizard, strip, miniature | 1–10 | — | 0, 1 | not an arrow |
| Any sprite of `TITLE.WLD` | water, birds, insects, shark, logo, flashes, copyright line | 1–24 | — | — | not an arrow |
| Any `CELL` of the three files | landscape pieces (`MAIN`: one cell) | — | 8 × 8 | — | not an arrow |

**The hand as a cursor [V].** The `Lang` handler's draw (`0x417F00`, the language menu) prints five centred lines 8 px
apart, puts `HAND` at (text left − 8, line y + 12) through `0x41EBB0` (its only caller, `0x418090`) and frames them with
the window of A.5 at 4 × 2 cells. It is the original's own example of a menu on this window.

### A.3 "LEVEL n" lettering

| Set | File, record, clip | Byte / frames | Size | Verdict |
|---|---|---|---|---|
| 8-px font: `A`–`Z`, `0`–`9`, 10 signs | `MAIN` `Cset` `CSET` | 143 / 1–46 | ≤ 8 × 7, advance 8 | **usable as is**; "LEVEL n" = 7 cells = 56 px |
| The whole word LEVEL | `MAIN` `Inserts` `FUNF`, second layer | 125 / 9 | 62 × 22 | **usable as is**, drawn alone (the clip also draws a second word, frame 10) |
| Big digits `0`–`9`, same lettering | `MAIN` `Inserts` `ZAHL` | 126 / 1–10 | 13–15 × 16–17 | **usable as is** next to the word |
| HUD digits, large | `MAIN` `Display` `GROS` | 79 / 1–10 | 6–10 × 9 | usable as is (digits only) |
| HUD digits, small | `MAIN` `Display` `KLEI` | 78 / 1–10 | 5–7 × 7 | usable as is (digits only) |

Free space at the top of a 320-px view at rest [M, derived]: the sky is black above y 39; the crate covers x 23 … 75
from y 27 down, the panel x 177 … 310 from y 39 down. **A label centred on x 160 must therefore stay above y 39**: the
banner word with one digit and two arrows is about 120 × 22 px and fits at y 8 … 30. Level with the panel only
x 76 … 176 is free (centre 126).

### A.4 The miniature and the crate

| What | File, record, clip | Byte / frames | Size | Notes |
|---|---|---|---|---|
| **Miniature Lomax** | `MAP` record 8 `Little Hero`, `HERO` | 9 / 1, 2 | 16 × 16 standing, 15 × 16 arms up | offsets (−8, −16) and (−7, −18) from the node; slot 0; **2 frames, both facing the viewer**. No mirrored or walking frame exists, and no keyframe has a mirror bit; a glide (D5) can only use these two [M]. (§2.66.b gives the stored 18 × 17 and 16 × 17, which include the blank edge.) |
| **Crate** | `MAIN` record 5 `Trapdoor`, `EINS` then `ZWEI` | 40 (13 frames), 41, 42 (15 each) | closed 53 × 29 | drawn by `MapTrapdoor`, whose own record has no clip (§2.66.d). Closed = first pose of `EINS`: frame 12 (53 × 26) with frame 1 (53 × 12) over it. Rests at (50, 53) |

### A.5 The top-right panel

| Part | Source | Separable? |
|---|---|---|
| Fill, 9 pieces | `MAIN` `Cset` `WIN1` (byte 137, slot 7), blend byte `0x82` = 130 / 255 | yes |
| Frame, 8 pieces | `MAIN` `Cset` `WIN2` (byte 136, slot 6), opaque | yes |
| Eight pad symbols | `MAIN` `Cset` `PINK`/`BLUE`/`GREE`/`RED ` (byte 144) | yes, own calls |
| Caption | `GAME.TXT` message 78 in `CSET` | yes, own call |

**None of it is in `MAP.WLD` or painted into the picture.** The window call `0x41EC10(self, columns, rows)` takes only a
position and a size, and the original uses three sizes: 7 × 1 here, 4 × 2 in the language menu, 12 × ⌊n/2⌋ for the text
box. Run alone under Unicorn it queues 47 pieces (20 without the fill) and no symbol or caption [M]. Exact geometry
[V, M; the piece rule is in `file-formats.md` §2.18.e]:

- anchor (188, 50), 7 × 1 cells: **frame x 177 … 310, y 39 … 76 (134 × 38)**, inside it the grey **x 180 … 307,
  y 42 … 73 (128 × 32)**; against the maintainer's screenshot the outer size and one stray light pixel inside the
  top-left corner piece agree [M].
- To show the three counts (Q15), skip the caption and the symbols and keep the window. Icons that fit the 32-px
  height: lives = `Cset` `ICON` (byte 140, two frames, 16 × 16, slot 3) or the HUD face `Display` `ZWEI` (byte 75 /
  3, 29 × 25); lemmings = `Display` `DREI` (75 / 1, 22 × 20); coins = `Display` `VIER` (byte 76, 8 frames, 16 × 15).
  With the 16-px face the three icons take 54 px and leave 74 px for digits [derived].
- The original draws the panel only when the story section is > 0 (§2.66.g). For a panel that shows counts, whether it
  also appears on section 0 is a port decision [H: yes].

### A.6 The picture: palette, blend, scroll, width

| Fact | Value | Grade |
|---|---|---|
| Declared plane | 960 × 240 px (60 × 15 tiles) | M |
| **Painted part** | 268 of 900 tiles, all in columns 0–44, rows 2–10; opaque pixels **x 0 … 715, y 39 … 175** | M |
| Rest of the plane | empty: colour index 0, black behind it | M |
| Tile palette | slot 1 for all 1,072 cells drawn; no flip, no other flag bit | M |
| Sprite palettes | miniature and wizard slot 0; trees, stump, island strip slot 1 | M |
| `MAIN` sprites here | `MAIN`'s and `MAP`'s own palettes differ in at most 4 of a candidate's colours, by at most 9 of 255 per channel; which one the original uses stays Q53, and the eye cannot tell | M |
| Blend | trees, stump, wizard, strip and pad symbols are drawn opaque (4th argument of `0x40C270` = 0); **the panel fill is the only blended art here** | V |
| Order at the stump | drawn in two passes: the stump without its single near horn at depth index 2, then that horn alone at index 4 (skip mask `+0x70` = 4, then 2: §2.28.c). The wizard is index 3 and the depth table rises from 2 to 4 (+8, +10, +12, §2.11.a), so **he stands between the stump and the horn** | V |
| Island strip | 6 pieces 128 px wide, x 0 … 767 at camera 0, scrolling at 110 % | M |
| Scroll | §2.66.c: 320-px view, centred on the miniature, clamped at x = 0 only | V |

**What the width means for the camera (D8) [derived].** For a view of width `V`, black shows at the right once the
camera passes 716 − `V`: 396 at 320 px, 290 at 426 px. **Sections 0 … 5 never get there** (camera at most 70). The
original does run into it: at section 20 (camera 501) the right-hand 105 px have no picture, only the stump and the
strip. A later release with sections 17 and up (15 and up at 426 px) has to choose: clamp at 716 − `V`, or keep the
black. Clamping at 960 − `V` does nothing useful.

### A.7 Files for the maintainer (outside Git)

`artifacts/map-milestone/map-r2/`: `NOTES.md`; `candidates.png`; `arrow-choices-on-black.png`; `panel-empty.png`;
`map-plane-and-nodes.png`; layout mocks `mock-*.png` (sample numbers, positions not decided); full contact sheets
`sheet-*.png`; and the scripts that made them.

## Verification (MAP-12)

*Card `t_75815022`, 2026-12-24, on `main` = `4791a3c` (MAP-10 = PR #320, MAP-11 = PR #321). Linux
container, Python 3.14.10, one CPU, SDL2 through `sdl2-compat`, the maintainer's install read-only.
No file under `src/` changed, so what the levels draw is unchanged; the golden tests are in the unit
run.* The hand-play sheet is [`../map-playtest.md`](../map-playtest.md) and **is not done** (Q30, C6).

### Test runs

```text
$ python3 -m compileall -q src tests scripts                  -> exit 0
$ python3 -m pytest tests -m "not realgame" -q
SKIPPED [1] tests/unit/test_launcher_cli.py:110: could not import 'tkinter': No module named 'tkinter'
5520 passed, 1 skipped, 557 deselected in 377.36s (0:06:17)
$ DISPLAY=:98 SDL_AUDIODRIVER=dummy LOMAX_GAME_DIR=<install> python3 -m pytest tests -m realgame -q
571 passed, 5521 deselected in 1156.18s (0:19:16)
$ ... python3 -m pytest tests/integration/test_map_milestone_real.py -v
11 passed in 168.18s (0:02:48)
```

(`PYTHONPATH=src`, `-p no:cacheprovider` for the two full runs; pytest from a virtual environment.)

### Save round trip on real sections

`tests/integration/test_map_milestone_real.py` runs the shipped `play` with a temporary save and a
stand-in window. **Glue, not play:** the hero is teleported to every `Exit` and lift, the Airship is
set to its last hit point, the game over is set by hand. Asserted, integers only:

- New game, sections 0 … 5 finished in turn (14 levels, End-of-demo dialog, map): each section is
  entered with what the one before ended with; the last write is lives 10, coins 16, lemmings 26,
  helmet and spare worn, weapon 5, charges 5 … 10, furthest 5.
- A second `play`: the map gets furthest 5 and those values, the miniature is on section 5, the level
  starts with them; leaving by the close button keeps the file byte-identical.
- A replay of section 0 starts with the current values, overwrites them, and leaves furthest at 5.
- Game over: file byte-identical, map on the same section, saved lives 1 -> 3 on the next entry.
- Close button, and Esc then confirm, mid-section: file byte-identical.
- `--section 0`, `--skip-entry`, `--debug-lives`, the three other cheats: a whole section and its lift
  finished, no map, file byte-identical, loader never called.
- `--new-game` resets; a damaged file gives one notice and is kept as `save.json.bad-1`.

Mutation check: with the furthest mark allowed to fall, the top-up removed, or the write removed,
the matching tests fail.

### Smoke: the real `play` under a virtual X server

`play <install> --seconds 10 --no-sound --no-music` plus the options below, one screen grab each,
with a temporary `XDG_DATA_HOME` (new save, or one with furthest 5):

| Options | Save | Source size | Mean fps |
|---|---|---|---|
| `--scale 4` | new | 320 × 240 | 58.9 |
| `--widescreen --scale 4` | new | 426 × 240 | 53.4 |
| `--scale 4` | furthest 5 | 320 × 240 | 58.9 |
| `--widescreen --scale 4` | furthest 5 | 426 × 240 | 52.7 |
| `--sprite-scale 2 --scale 2` | furthest 5 | 640 × 480 | 57.6 |
| `--widescreen --sprite-scale 2 --scale 2` | furthest 5 | 852 × 480 | 48.6 |
| `--widescreen --sprite-scale 4 --scale 1` | furthest 5 | 1704 × 960 | 28.2 |
| `--authentic` | furthest 5 | 320 × 240 | 60.0 |

All eight exited 0 after 600 frames; the save file was not created for a new game. `--authentic` with
`--widescreen` or `--sprite-scale` is refused, as designed. **Seen in the grabs:** the map picture in
all eight; LEVEL 1 with both arrows dimmed (new) and LEVEL 6 with the left one bright (furthest 5);
the panel with 3 / 0 / 0 or 7 / 12 / 33 and no password art; the crate; the miniature. These fps are
of a virtual server that renders in software on a loaded machine, not of a real screen.

A second run drove `play` with real X key events: LEFT to LEVEL 5 and on to LEVEL 1, LEFT again (no
change), `D`, `A`, Esc on the map then `N`, Enter into section 0 (HUD shows the saved counts), Esc then
`N`, Esc then `Y` back to the map, Esc then `Y`: exit 0, save unchanged.

The scripts of both runs and the grabs are outside Git, in `artifacts/map-milestone/map-12/`.

### Map frame time

`python3 scripts/bench_map.py <install>`: 900 frames of the map loop, miniature gliding part of the
time, dummy video driver, no pacing, no music. ms per frame after the 64-frame fade-in (load average
about 2.8 when it started):

| View | Sprite scale | draw mean | present mean | frame mean / p99 / max | fade-in mean / max |
|---|---|---|---|---|---|
| 320 | 1 | 2.71 | 1.24 | 3.96 / 4.69 / 6.06 | 7.13 / 22.8 |
| 426 | 1 | 3.44 | 1.45 | 4.90 / 5.70 / 8.21 | 8.95 / 30.0 |
| 320 | 2 | 3.67 | 0.34 | 4.01 / 4.87 / 19.11 | 8.36 / 61.6 |
| 426 | 2 | 5.13 | 0.56 | 5.70 / 6.76 / 7.37 | 11.02 / 71.9 |
| 320 | 4 | 7.84 | 1.36 | 9.20 / 11.59 / 13.86 | 30.96 / 195.0 |
| 426 | 4 | 10.77 | 1.76 | 12.53 / 14.24 / 17.06 | 39.93 / 226.4 |

With a real window path (the smoke table) the higher scales are slower than this; `play --perf` does
not time the map.

### Found, not fixed here

- **About 4 s from start to the first map picture** (`load_map_assets`: 3.9 to 4.2 s in the bench);
  the window is open and black meanwhile.
- **The first map frames are slow at sprite scale 2 and 4** (max 62 to 226 ms in the fade-in).

### Not verified

Winning a section by playing; any sound; a real window manager (close button, focus, fullscreen);
keypad Enter and Space in a real window; the launcher window (no tkinter); Windows and macOS; the feel
of the glide, hop, fades and camera.
