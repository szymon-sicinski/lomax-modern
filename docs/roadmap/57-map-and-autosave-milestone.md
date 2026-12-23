# 57. Milestone — "Start on the level map, and save automatically"

> **Status: proposed — planning only, waiting for the maintainer's answers** (card t_656f8d6e,
> 2026-12-23). Written against `main` = `e0f7652` (the levels chain 1.0–5.1 is mostly merged; see §7).
> **No build card exists and none will be created until every question in [§9](#9-questions-for-the-maintainer)
> is answered** (maintainer instruction, 2026-12-23: *"gather all questions and wait with non doc
> development until I answer all of them"*). Two docs-only research cards are already open
> ([§6](#6-research-cards-docs-only)). No code, no game bytes, frames, art, text or hashes are in this page.
> Grades as in [`56`](56-levels-0.3-to-5.1-milestone.md) and [`../file-formats.md`](../file-formats.md):
> **[V]** an instruction of `LOMAX.EXE` carries it (cited there), **[M]** measured by a command on the
> maintainer's install (names and integers only), **[derived]** arithmetic, **[H]** a judgement or an
> unread step. **Minimalise guessing:** anything not read is `[H]` and, where it matters, a question.

## Contents

1. [What the maintainer asked for](#1-what-the-maintainer-asked-for)
2. [What exists today](#2-what-exists-today)
3. [What the original does (and why this milestone differs on purpose)](#3-what-the-original-does-and-why-this-milestone-differs-on-purpose)
4. [Scope and non-scope](#4-scope-and-non-scope)
5. [Design options](#5-design-options)
6. [Research cards (docs only)](#6-research-cards-docs-only)
7. [Dependencies on the unfinished level chain](#7-dependencies-on-the-unfinished-level-chain)
8. [Ordered slice list with owners (not carded)](#8-ordered-slice-list-with-owners-not-carded)
9. [Questions for the maintainer](#9-questions-for-the-maintainer)
10. [Risks](#10-risks)
11. [Acceptance sketch](#11-acceptance-sketch)
12. [Appendix A — asset inventory (filled by MAP-R2)](#appendix-a--asset-inventory-filled-by-map-r2)

---

## 1. What the maintainer asked for

1. **The map is the start screen.** By default the game opens on the level-selection map; a launcher or
   CLI start-at-level option stays only as a **debug override**. Deliberate difference from the original:
   **no password system and none of its UI.** The map shows a miniature Lomax where he is on the journey.
   **LEFT** moves the miniature to the previous section, **RIGHT** to the next. On the first level LEFT is
   inactive (does nothing); on the last *unlocked* level RIGHT is inactive. Mockup (outside Git):
   `artifacts/map-milestone/maintainer-mockup.jpg` — the original map picture with a hand-drawn
   "<- LEVEL X ->" at the top centre, the password panel scribbled out and the crate top left.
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
| Where a session ends | `MODELLED_THROUGH = (1, 2)` today (the End-of-demo dialog); `--modelled-through S.M` raises it up to `MODELLED_LIMIT = (5, 1)` | `engine/sequence.py` |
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
(`p1` 2 and 3, at (20, 220) and (300, 220): the hat-and-sparkles object of §2.18.b), `Music` ×1,
`MapTrapdoor` ×1 (53, 53), `Zoom Colors` ×1, `Map Control` ×1 (143, 34), `Start` ×1 (211, 22). Ten `ANIM`
chunks, none named; 17 NMY records. **What they do is unread** (no handler read for `Little Hero`,
`Map Control`, `Mapforeground`, `MapTrapdoor`; §2.53.i (a) says the map round trip was read for the
carried variables only).

**Readings that are [H] until MAP-R1 / MAP-R2 report:**

- The **21 `Little Hero` placements are the 21 journey positions** (story sections 0 … 20; node `k + 1` =
  section `k`). Supported by: 21 placements with consecutive `p1`, the section table has 21 story sections
  (0 … 20) before `BONUS`/`MAP`/`TITLE`. Not read.
- The **picture is wider than the 320- or 426-px view** (960 px, [derived]) so the screen scrolls or
  shows only part of the journey; the maintainer's screenshots show one view. How the original scrolls is
  unread (`Map Control`?).
- The **crate top left is `MapTrapdoor`** (the entry-trapdoor art of §2.20, drawn on the map) — a guess
  from the record name and the placement (53, 53).
- The **small blue shape bottom left is the `Message` hat** at (20, 220) of §2.18.b. A twin sits at
  (300, 220) and is not in the screenshot. What the map does with them is unread.
- The **password panel and its eight pad symbols are not among the 17 NMY records** of `MAP.WLD`: they are
  drawn by the text routine `0x4243C0` or come from another bank (MAP-R2).

## 4. Scope and non-scope

**In scope**

- A map screen drawn from the original `MAP.WLD` picture, with the miniature Lomax, LEFT/RIGHT stepping
  between sections, a "LEVEL X" label and two arrows (art: see [§5](#5-design-options) D4).
- The map is the **default start** of `play` and of the launcher's *Play*.
- Entering the chosen section's first level and **returning to the map** at a section end (and from a
  level, per Q4).
- A **progress model** (furthest section reached) deciding what is unlocked.
- **Automatic save** after a finished section (what and when: Q17–Q21), loaded at start; one file, no UI.
- The **debug override**: `--section/--sublevel/--modelled-through` (and the launcher's level picker,
  relabelled) start a level directly as today and **do not touch the save** (Q25).
- Docs, a hand-play checklist, a changelog fragment, no game bytes.

**Out of scope (maintainer instruction or this plan's boundary)**

- **The password system and every piece of its UI**: no password panel, no pad symbols, no entry screen,
  no encoder/decoder, no "your password" text.
- **Save slots, a save menu, "continue" screens, the credits/continue counters of the original**, cloud or
  profile features; any user-facing save management (a `--new-game` switch is the only reset, Q22).
- The `BONUS` rooms (the 50-lemming flag, §2.10.a (2)); the `TITLE` screen and attract demos; the `MAIN`
  continue screen.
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

**D2 — Where the arrival state comes from when a level is entered from the map.**
(a) **a snapshot of the carried state taken when the section was first reached**, so replaying never gives
more than the player had then **(rec.)**; (b) the latest save, whatever the section (simple; allows
re-playing section 0 with section 5's weapons); (c) a fresh new-game inventory every time (no carry).

**D3 — What "unlocked" means.** (a) every section up to the furthest one the player has *reached*
(finished section `k` unlocks `k + 1`) **(rec.)**; (b) everything up to the last modelled section (no
progression, a pure level picker); (c) only the next section after the furthest finished one (no replay).

**D4 — Arrow art.** (a) an original sprite, if MAP-R2 finds one (usable as is or mirrored); (b) draw two
small triangles in the picture's palette (procedural, no asset) **(rec. until MAP-R2 reports)**; (c) the
text characters "<" and ">" in the HUD font if the font has them. No original arrow is *known* to exist
today: nothing in `docs/` names one, and the 10 sprite banks (`ANIM` chunks) of `MAP.WLD` carry no names [M].

**D5 — The miniature's movement.** (a) a short glide along a straight line between the two node positions
at a fixed speed, input ignored while gliding **(rec.)**; (b) an instant jump; (c) the original's
behaviour, if MAP-R1 finds one (unread).

**D6 — The save.** One human-readable file (JSON with a `version` number), written atomically (write a
temporary file next to it, then rename), in a **per-user data directory outside the game folder and outside
the config file** **(rec.)**; a corrupt or unknown-version file is renamed aside and the game starts a new
game with a one-line notice, never a crash. No checksum or obfuscation (no cheat protection; the
maintainer asked for none). It is the first file the game writes besides the launcher config, so AGENTS
rule 6 applies: the *component owns the operation*, it refuses any path inside the game folder, and it
has a test that proves the round trip (write, read, equal) and the refusal.

**D7 — What triggers the save.** (a) the section end only (the `Finish` hand-over, after the lift banner)
**(rec., the maintainer's wording)**; (b) also every sub-level `Exit`; (c) also on quitting.

**D8 — The screen's geometry.** The picture is 960 px wide. Rec.: the same view rules as a level
(`state.view_w` 320 or 426, "a wider window pillarboxes, it never shows more world", `--sprite-scale`
applies as in levels), the camera follows the miniature horizontally and is clamped to the picture, the
`Zoom Colors` and fade effects only if MAP-R1 says they are the screen's. Without MAP-R1 the camera rule is
[H].

## 6. Research cards (docs only)

Created with this plan (specialist is justified by routing reason 1, *binary / format reverse-engineering*;
both are docs-only and change no code):

| Card | Id | What it answers | Writes |
|---|---|---|---|
| **MAP-R1** | `t_6cf31b1e` | The original MAP handler: which `Little Hero` placement is shown for which section, what `Map Control`, `Mapforeground`, `MapTrapdoor` and the two `Message` objects do, every key the screen reads, whether any unlock/visited logic exists (expected: none), the tick timeline | `file-formats.md` §2.66, open question Q119 |
| **MAP-R2** | `t_8df6092c` | Asset inventory of `MAP.WLD`, `MAIN.WLD`, `TITLE.WLD`: arrow candidates (as is / mirrored / not an arrow), glyphs for "LEVEL X", the miniature, the crate, what draws the password panel and whether the frame can be separated, the palette and width of the picture | Appendix A below, contact sheets under `artifacts/map-milestone/` (outside Git), Q119 |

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

## 8. Ordered slice list with owners (not carded)

**No card exists for slices 2 … 10; they will be created only after every question is answered.** Owner
names are the routing table's (specialist = research/docs, builder = code). All code slices keep the
default `play` (the map) separate from the debug path, add tests with synthetic fixtures only, and a
changelog fragment.

| # | Slice | Owner | Needs | Output |
|---|---|---|---|---|
| 0a | **MAP-R1** the original map screen | specialist (docs) | — | `file-formats.md` §2.66, Q119 |
| 0b | **MAP-R2** asset inventory, arrows | specialist (docs) | — | Appendix A, contact sheets outside Git |
| 1 | **Answers** to §9 folded into this page (decisions list; options struck) | lead | the maintainer, 0a, 0b | this page, "decided" |
| 2 | **Progress model**: a pure `Progress` (furthest section, per-section arrival snapshot, clamp to `MODELLED_THROUGH`), the left/right navigation as a pure function (first: LEFT does nothing; last unlocked: RIGHT does nothing); tests for the table of cases | builder | 1 | `engine/progress.py` + tests |
| 3 | **Save file**: the schema (`version`, fields of Q20), atomic write, load, corrupt/unknown-version handling, the data-directory resolver (Windows/macOS/Linux, `XDG_DATA_HOME`), refusal of a path inside the game folder; tests with a temp directory | builder | 1 (Q20–Q24) | `save.py` + tests |
| 4 | **Wire the save to the chain**: snapshot at a section end (the `Finish` hand-over), restore when a section is entered from the map, game over / quit behaviour (Q17–Q19), debug runs never write (Q25) | builder | 2, 3 | `engine/sequence.py`, `engine/run.py` |
| 5 | **Map data reader**: `MAP.WLD` → picture + the node positions, for any `view_w`; known answers asserted against the integers of §3 (opt-in `realgame` test, no bytes committed) | builder | 0a, 0b | `engine/mapscreen.py` (data part) |
| 6 | **Map screen**: draw the picture, the miniature, the label, the arrows (D4), fades, the camera (D8), the music cue; LEFT/RIGHT/start key/Esc per Q3, Q4 | builder | 2, 5, 0a, 0b | `engine/mapscreen.py` |
| 7 | **Flow**: `play` with no level option opens the map; the map → level → section end → map loop; the end of the last modelled section (Q26); `--section/--sublevel/--modelled-through` stay as the debug override; headless `--seconds` and `slice` unchanged | builder | 4, 6 | `cli.py`, `engine/run.py` |
| 8 | **Launcher**: default *Play* opens the map; the level picker becomes "debug: start at a level"; a "start over" action if Q22 says so | builder | 7 | `launcher/` |
| 9 | **Verification slice**: smoke on the map at 320 and 426, a hand-play checklist (`docs/map-playtest.md`, one line per item, no game text), save/load round trip on real sections, frame-time budget on the map, README/CHANGELOG fragment | builder (verify) | 8 | checklist + report |
| 10 | **Review and release decision** (version number, tag: **human**, never an agent) | reviewer; human | 9 | — |

The slices 2 and 3 are independent and can run in parallel; 5 needs only the research. Estimated size
[H]: 2 = S, 3 = S-M, 4 = M, 5 = S-M, 6 = M, 7 = M, 8 = S, 9 = M.

## 9. Questions for the maintainer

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
   Esc on the map quits the game.* *Other options:* a separate key (for example M) for "back to the map" and
   Esc keeps quitting; or no way back except finishing or losing the section.
5. **What does "unlocked" mean?** *Recommended: every section up to the furthest one reached* — finishing a
   section unlocks the next; RIGHT stops at the furthest one. *Other options:* all sections the build
   models are open from the start (a plain level picker); or only the next section after the furthest one
   finished, with no replay.
6. **Can finished sections be replayed, and with what equipment?** *Recommended: yes, with the equipment the
   player had when first arriving at that section* (the save keeps one small snapshot per section reached),
   so replaying never makes the later game easier. *Other options:* with the current/latest saved equipment
   (simple, but section 1 can then be played with section 5's weapons); or always with a new game's
   equipment.
7. **Does finishing a replayed section change the save?** *Recommended: no, except it can raise the
   "furthest reached" mark if it was the furthest.* A replay never overwrites a later section's snapshot.
   *Other options:* a replay overwrites everything from that section on (the older state is lost); or a
   replay overwrites that section's own snapshot only.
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
15. **What fills the top-right panel area now the password is gone?** *Recommended: nothing — the panel and
    its symbols are not drawn at all.* *Other options:* the same frame showing the saved lives, coins,
    helmet and weapon; or the frame showing the name or number of the section under the miniature.
16. **Should finished sections be marked on the map** (for example a small tick or a dimmed place)?
    *Recommended: no marks in this release* — the arrows and the label already tell the story.
    *Other options:* a mark on finished sections; or a different miniature pose on a finished one.

**What is saved, and when**

17. **When is the game saved?** *Recommended: at the end of a section only* (after the lift banner, as you
    asked). *Other options:* also after every sub-level (between 0.0 and 0.1); or also when the window is
    closed.
18. **What happens when the lives run out?** *Recommended: back to the map, the section can be started
    again with the equipment it was first entered with, and the lives topped up to the starting number if
    the save had fewer* (so a bad save can never trap the player). *Other options:* the whole progress is
    reset (the original's game over → new game); or the player continues in the section with a fixed
    set of lives.
19. **What happens when the player quits in the middle of a section?** *Recommended: nothing is saved; the
    next start opens the map at the last saved state.* *Other options:* save a "resume here" state
    (not possible mid-level without a new snapshot mechanism — a later feature); or save the carried state
    at quit.
20. **What exactly is saved?** *Recommended: everything the original carries from section to section, not
    only the five you named:* lives, coins, freed lemmings, the worn helmet, the **spare helmet**, the
    **selected weapon**, the six weapon counts, plus the furthest section reached and the per-section
    snapshots of Q6. *Other options:* exactly your five (the spare helmet and the selected weapon then reset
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
28. **Is there a title screen or "press a key" before the map?** *Recommended: no — the game opens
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
| R1 | **No original arrow asset.** None is known; the map file's sprite banks carry no names. | D4(b) procedural triangles are the fallback; MAP-R2 decides; the feature does not wait on art |
| R2 | **The map's own logic is unread** (`Little Hero` handler, `Map Control` camera, the key mask). A faithful camera/animation is [H]. | MAP-R1 first; D5/D8 default to simple, documented rules; a note beats a guess |
| R3 | **The picture is 960 px wide** against a 320/426-px view; the miniature's 21 positions are one journey, only 6 are reachable. | the camera follows and clamps (D8); only reachable nodes are stepped through |
| R4 | **The chain's verification cards move `MODELLED_THROUGH`.** The map slices read it, so an unfinished section never appears; a copied constant would break either feature or chain. | one source of truth; a test that the last unlocked section equals the constant |
| R5 | **First file the game writes** (AGENTS rule 6, read-only by default): a bug could corrupt a save or write into the game folder. | D6: refuse paths in the game folder; atomic write; version; corrupt → aside; round-trip test; the debug runs never write (Q25) |
| R6 | **Authentic output.** `--authentic` and the default output of finished levels are kept byte-identical to the original; a map at the start changes what `play` opens with. | levels are untouched; the map is a new screen; headless `slice` and `bench_play` stay on the debug path, so the benches and goldens do not change |
| R7 | **Test hygiene.** Real-game tests exist for the map picture; all other tests are synthetic. The picture and the screenshots are game art. | opt-in `realgame` tests, integers only; mockup and extracted images stay under `artifacts/` |
| R8 | **Snapshot design (Q6)** adds a small per-section record; a wrong carry makes replays easier or harder. | the carry table is the existing one (§2.38.f); tests assert snapshot == `carry_across_section` output |
| R9 | **Save from a newer or older build** (more or fewer modelled sections). | version number; clamp; never rewrite a save the build did not understand (Q26) |
| R10 | **Scope creep toward a menu** (slots, password, options). | out of scope in §4; any addition is a new decision card |
| R11 | **MAP-R2 starts before this PR merges** (its card is ready now). | its card says rebase on this branch; it edits only Appendix A and Q119 |

## 11. Acceptance sketch

To be tightened when the questions are answered. A line marked `*` is proven by a test where that is cheap.

- **C1\*** `play GAME_DIR` with no level option opens the map; `play --section S` starts that level
  directly and neither reads nor writes the save.
- **C2\*** On the first section LEFT does nothing; on the furthest unlocked section RIGHT does nothing;
  in between both move one section.
- **C3\*** Finishing a section writes the save once; restarting the game opens the map on the right
  section with the equipment of Q20; a damaged file starts a new game without a crash.
- **C4** The map looks like the original picture without the password panel, at 320 and 426 px, with the
  label and the two arrows; the arrows are inactive at the ends.
- **C5\*** The save file is never inside the game folder; no game bytes or art are in the repository.
- **C6** The hand-play checklist (`docs/map-playtest.md`) is done by the maintainer.

## Appendix A — asset inventory (filled by MAP-R2)

*Empty until card MAP-R2 (`t_8df6092c`) reports. It will list names, sizes and counts only; contact sheets
stay under `artifacts/map-milestone/`. Verdict per candidate for the arrows: usable as is / usable mirrored /
not an arrow.*
