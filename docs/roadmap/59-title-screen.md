# 59. Milestone — "A title screen in the current release"

> **Status: shipped in PRs #356 (T1), #358 (T2), #360 (T3), #361 (T4) and #363 (T5), with the pad on the title in
> #362 (roadmap 60 C2b); docs are T6. T7, the maintainer's hand-play before the release, is still his.** Plan card
> `t_18609137`; decisions folded in by `t_5fb4dab2` (TTL-B0). The maintainer answered Q1–Q23 **as recommended**,
> Q24 **yes** and Q25–Q27 **as recommended** on 2026-12-27 (§11, §12). §1–§10 are the plan as written before the
> build. This page holds no game bytes, frames, art, text or hashes.
> **On 2026-12-28 the maintainer reversed Q21 (centred 320 x 240) and Q7's hand cursor: [§14](#14-reversal-of-q21-and-of-q7s-hand-cursor-2026-12-28).**
> The maintainer said on 2026-12-27: *"prepare title screen, it goes into current release. Gather all
> questions to me."* The current release is the one release of [`57`](57-map-and-autosave-milestone.md) (map +
> auto-save) and [`58`](58-bonus-levels-milestone.md) (bonus levels), shipped **together** from `main`.
> Grades as in [`57`](57-map-and-autosave-milestone.md) and [`../file-formats.md`](../file-formats.md):
> **[V]** an instruction of `LOMAX.EXE` carries it (cited there), **[M]** measured on the maintainer's install
> (names and integers only), **[derived]** arithmetic, **[H]** a judgement or an unread step.
> **Anything not read is [H] and, where it matters, a question.** One docs-only research card reads the rest of the
> original: **TTL-R1** `t_3d394a53` (§6).

## Contents

0. [The maintainer's decision and what it changes](#0-the-maintainers-decision-and-what-it-changes)
1. [What exists today](#1-what-exists-today)
2. [What the original does](#2-what-the-original-does)
3. [Where the original and this project's game differ](#3-where-the-original-and-this-projects-game-differ)
4. [Design options](#4-design-options)
5. [Flow and dependencies](#5-flow-and-dependencies)
6. [Research card (docs only)](#6-research-card-docs-only)
7. [Slices with owners (held until the questions are answered)](#7-slices-with-owners-held-until-the-questions-are-answered)
8. [Questions for the maintainer](#8-questions-for-the-maintainer)
9. [Risks](#9-risks)
10. [Acceptance sketch](#10-acceptance-sketch)
11. [Decisions (maintainer, 2026-12-27)](#11-decisions-maintainer-2026-12-27)
12. [New questions the answers raise](#12-new-questions-the-answers-raise)
13. [Build cards](#13-build-cards)
14. [Reversal of Q21 and of Q7's hand cursor](#14-reversal-of-q21-and-of-q7s-hand-cursor-2026-12-28)
15. [The loops go on after the landing, and the bottom line](#15-the-loops-go-on-after-the-landing-and-the-bottom-line-2026-12-29)

---

## 0. The maintainer's decision and what it changes

**Roadmap 57 Q28 is reversed.** Q28 asked *"Is there a title screen or 'press a key' before the map?"* and was
accepted as recommended: **no — the game opens directly on the map.** On 2026-12-27 the maintainer reversed it:
the title screen **is** part of the current release. Consequences recorded here and nowhere else (the older
pages keep their history and point to this one):

- [`57`](57-map-and-autosave-milestone.md) Q28 and the "no title screen" line of its decision summary are
  **superseded by this page**; `docs/map-playtest.md` ("`play` opens on the map with no title screen") and
  `README.md` ("Left out: the original's title screen") become wrong when the title ships and are fixed by the
  slice that ships it (§7, T6). [`56`](56-levels-0.3-to-5.1-milestone.md) §"out" (`TITLE.WLD`, "skipped by
  instruction") likewise.
- The "No title screen" wording in `usage.md`/`music.md` ("`play` shows no title"; the 240-tick delay and cue 21
  "not wired") is true today and stays true until slice T3.
- The maintainer answered §8 on 2026-12-27 (§11); the build chain is §13. The release is not delayed by this page.
- **Since the build (T1–T6):** the pages named above say what ships. The bullets keep the wording of the plan.

## 1. What exists today

All [V] by reading the tree at `a0d0128`:

| Part | State |
|---|---|
| `play` with no level option | `engine/mapflow.py` `run_map_flow`: opens the **level map** straight away; map → section → map under one `SaveSession` (MAP-09). No title, no "press a key". |
| Save | `engine/savesession.py` / `save.py`: auto-save at section end and bonus end; a save always exists after the first section; `--new-game` resets it **without confirmation**. |
| Esc | MAP-10 (`confirm.py`): Esc in a section asks "RETURN TO THE MAP?", Esc on the map asks "QUIT THE GAME?" (`Enter`/`Y` yes, `Esc`/`N` no). Esc inside a bonus level leaves to the map (BON-B5c). |
| End of the last modelled section / end-of-demo | `end_dialog.py` (the dialog drawn in this project's own glyphs), then the map (57 Q26). |
| Debug starts | `--section`, `--sublevel`, `--bonus…`, `--unlock-map` and the `--debug-*` family start **past** the map and never read or write the save; `--new-game` is refused with them. |
| Launcher | `launcher/gui.py`: **Play** (opens the map), **Start over** (asks first, then `play --new-game`), a debug frame with the level picker and the *unlock map* check box, **Quit**. |
| Music | `music.py` has `TITLE_MUSIC_DELAY_TICKS = 240` and `TITLE_CUE = 20`, unit-tested, **no caller** (`music.md`). |
| Art | `TITLE.WLD` is decoded by the reader (24 sprites, section 23 with two sub-levels, `CELL`s); nothing draws it. 57 Appendix A lists the sprites by kind: water, birds, insects, shark, logo, flashes, a copyright line. |
| Sound | the `TITLES` track is on the user's disc image; no code requests it. |
| Password | **none** (57 Q15: the password panel shows lives / lemmings instead). |

## 2. What the original does

Only what the repository already records; everything else is TTL-R1's job (§6).

1. **The title is a level.** `TITLE` is section 23 with two sub-levels [V, `file-formats.md` §2.10.a item 2,
   §2.34.c]. The selector `0x417BD0` loads section 23 / sub-level 1 first whenever the *title flag* is set;
   a reset (`0x40EDC0`: start-up, game over, password) sets the title flag, the map flag, lives 3, credits 3.
2. **It is a scene, not a menu [V/H].** The `TITLE` handler (index 14, `0x41D670`) *waits for a key*
   (`0x464440` bits `0x1F8` or `0x40`), then starts the transition; at its end it resets the game again, clears
   the title flag and the selector goes on to the **map** (item 4 of §2.10.a). Which physical keys those bits are,
   and whether the mouse counts, is unread [H] (question 11 and TTL-R1).
3. **Idle → attract demo [V + H].** The handler sets the demo flag when "the hero" passes `plane+0x30 + 320`
   (`0x41D7BA`–`0x41D88B`); on the title the hero is driven by recorded input (`DEMOS`), so this acts as an
   idle time-out [H]. The selector then loads one of the **8** attract demos (table `0x466410`) and the demo
   overlay (`0x41C870`) runs; a demo's own cue is 21 → `TRAINING` for entry 7 (*corrected by TTL-R1: entry 7 is the
   game's ending, not an attract demo, §2.70.f*). How long the title waits and how a
   demo returns to the title is unread [H].
4. **Music [V].** Silence for **240 ticks** after the title appears, then the `TITLES` track (cue 20 → disc track
   21); the title entity forces volume 0 and the mute flag meanwhile (`0x41D1A0`–`0x41D212`).
   **240 ticks ≈ 4 s at the original's 60 Hz [derived].** Sub-level 0 has no music [M].
5. **Return paths [V].** Game over with no lives and no credits, a lift at x ≥ 160 with lives −1 and the
   continue screen's 10-second `Timer` all end in the reset and therefore in the title (§2.10.b).
6. **The password and continue screens** are separate handlers (the continue screen is `MAIN` plane 0, cue 22).
   Whether the title offers a way *into* the password screen is **unread [H]**; there is no menu text in the
   sprite list, which has only logo, water, birds, insects, shark, flashes and one copyright line [M].
7. **Language menu.** The `Lang` handler (`0x417F00`) is a five-line centred menu with the hand cursor
   (57 Appendix A) — the original's one known menu. Where it is reached from is unread [H] (question 6).

What the screen *looks* like (positions, animation order, timing, transition length and colour) is **not
recorded in the repository**. Only a read of the handler or a recording settles it (§6; question 24).

## 3. Where the original and this project's game differ

| The original | This project's game |
|---|---|
| Title → map → section 0, then the story section advances. | `play` opens the map on the **saved** progress; there is no "new game" step except `--new-game`. |
| Game over → reset → title (progress lost, passwords carry it). | Lives run out → map, section restarts with saved equipment (57 Q18). **Nothing sends the player to a title today.** |
| Password screen resumes a game. | No password; the auto-save resumes it. So "continue" is a **save**, not a code. |
| Any key leaves the title. | Open (question 5). |
| Quit = close the window / Alt-F4. | Esc on the map asks "QUIT THE GAME?" (MAP-10). |
| 320 × 240 source. | 320 × 240 source, optionally 16:9 (51; the map is painted 716 of 960 px wide). |

## 4. Design options

**A. Faithful scene, "press any key"** — the title plane plays as the original does (art animated by the
engine's existing plane/object pipeline), any key starts, no text menu. Smallest, closest to the original; but
with a save on disk the player has no way to choose *new game* (it stays in the launcher's "Start over" and
`--new-game`).

**B. Faithful scene + a small menu (recommended).** The same scene; a key press opens a short menu in this
project's own glyphs (`confirm.py` style, the original's hand cursor from `MAIN`): **Continue** (shown only if a
save exists), **New game** (asks first, as `Start over` does), **Quit**. No options entry (the launcher owns
options). Costs one more small slice, gives a way to start over from the game itself and a place for Esc to go.

**C. Plain fade-in, no scene** — the old Q28 "other option": one second of black → map. Cheapest and needs no
`TITLE.WLD` work, but it is not what was asked ("prepare title screen").

Common to all: art is read from the user's install at run time (nothing copied), the music is the user's disc
image (silence otherwise, no error), every debug start skips the title (question 17).

## 5. Flow and dependencies

```
launcher Play ─┐
play (no option) ─► TITLE ─► [menu B] ─► MAP ─► section ─► [bonus] ─► MAP …
                      ▲                  │ Esc (confirm) ─► quit
                      └── Esc on map? ───┘ (question 15)
                      ▲
                      └── after the end-of-demo dialog? (question 16)
```

- **MAP-09 flow** (`engine/mapflow.py`, `cli.py`, `engine/run.py` — the shared files of 57 §8 / 58 R2): the title is
  a new first step of `run_map_flow`. MAP-09 and MAP-10 are **merged**; the bonus flow (BON-B5a/B5c) is merged
  too, so no running card owns these files for this plan *(re-check the open PR list at slice start; block with
  kind `dependency` if one does)*. One shared-file card at a time.
- **Save / new game.** "Continue" and "New game" need only `SaveSession` (exists) and `--new-game`'s reset
  (exists, no confirmation in the CLI; the menu adds one — **reuse `confirm.py`**, do not add a second dialog
  system).
- **Esc confirmations (MAP-10).** The title needs its own rule: Esc on the title = quit with the existing
  question, or quit at once (question 14).
- **Launcher.** *Play* keeps meaning "open the game"; with a title that now means "open the title". *Start over*
  stays (it resets the save, then opens the title with *Continue* hidden). The *Debug: start at a level* and
  *unlock map* controls are unchanged and skip the title. A launcher option "Skip the title" is a question
  (18).
- **Music.** Wiring `TITLE_CUE` / the 240-tick silence is new `MusicDirector` work: stop on load, start cue
  20 (disc track 21) after 240 ticks, **stop when leaving** (`file-formats.md` §2.34.i items 4 and 7); the map's
  `MAPLEVEL` cue then starts as today.
- **Widescreen/scaling.** The window already takes a view width; the title plane must either be centred in the
  wider frame or stretched (question 21). The map is painted 716 px of 960 [M]; a title plane's width is not yet
  measured (TTL-R1 item 9).
- **Release gate.** The title is part of the hand-play checklist of 57 slice 9 (`docs/map-playtest.md` gains a
  "title" block); the release still waits for the maintainer's sign-off (57 Q30).

## 6. Research card (docs only)

| Card | Id | Question | Output |
|---|---|---|---|
| **TTL-R1** | `t_3d394a53` | What `TITLE` sub-levels 0 and 1 do, every object's motion in ticks, the key mask, the exit transition, the idle time-out and the demo playlist order, how a demo returns, whether the password/continue/language screens hang off the title, the plane's width | a new section of `file-formats.md`, items in `05-open-questions.md`, `changelog.d/TTL-R1.docs.md`; owner **specialist** (binary reading, justification 1 of the routing table); `[H]` where unread |

**Result (2026-12-27): [`file-formats.md`](../file-formats.md) §2.70 (tick table, formulas, key and demo rules), Q123.**
Where it differs from §2 or touches a question of §8:

- **Q1, Q2:** the scene is a level: a pan, umbrella lemmings, the spinning logo, two credit lines, then a hero who
  *plays* the level from a recording and leaves by boat (to tick 1702). A build that stops at the drop from the
  crate (tick 745) needs no title-specific replay; the rest needs the level's own objects (`Trireme`, `Shark`,
  `Henchlemming`, water, pots) and exact replay [derived].
- **Q5, Q6, Q8:** no menu, no password entry and no reachable language menu in the original.
- **Q9:** the music starts in the tick the logo flies in (240). **Q10:** no confirm sound.
- **Q11:** the original's idle time-out is 28.4 s, not about 8 s; presses are lost for the 63 ticks of the dissolve-in.
- **Q12:** the `DEMOS` format is now known (Q6 of the open questions is answered); seven demos rotate.
- **Q13:** 64 ticks of dissolve in, 64 out, black.
- **§5, width:** the playfield is 2112 px, empty for its first 928 px; text and logo are placed for 320 × 240.

The questions below do not wait for it, but questions 1, 2, 5, 9, 11, 12, 13 and 24 are re-asked in
its light if it finds the original differs from §2.

## 7. Slices with owners (cards created: §13)

Cards T1–T6 exist (ids in §13); T7 is the maintainer's hand-play. Sizes [H]: S, M. **Order as built: T1 → T2 → T3 →
T4 → T5 → T6, strictly one after the other** (the title files and `cli.py` / `engine/run.py` are shared; T3 and T4
are no longer parallel, T5 and T6 are no longer parallel).

| # | Slice | Owner | Depends on | Size |
|---|---|---|---|---|
| T0 | This page; TTL-R1 research | lead / specialist | — | S |
| T1 | **Scene reader**: load `TITLE` sub-level 1 from the install (reader exists) into a scene object; unit tests on synthetic data only | builder (specialist if TTL-R1 says an object kind is new) | TTL-R1, Q1–Q3 | M |
| T2 | **Title screen loop** (`engine/titlescreen.py`, new file): animates the scene, any-key / menu per Q4–Q8, returns an outcome (`CONTINUE`, `NEW_GAME`, `QUIT`) | builder | T1, Q5–Q8 | M |
| T3 | **Music**: silence 240 ticks, then the title cue; stop on exit | builder | T2, Q9–Q10 | S |
| T4 | **Flow**: title as the first step of `run_map_flow`; Esc and end-of-demo returns; debug starts skip; `--new-game`/`--no-title` | builder (shared files `cli.py`, `engine/run.py`: one card at a time) | T2, answers to Q11–Q20 | M |
| T5 | **Launcher**: relabel text, *Skip the title* check box if Q17 says so | builder | T4 | S |
| T6 | **Docs & playtest**: README, `usage.md`, `music.md`, `map-playtest.md`, 57 Q28 cross-reference, changelog | builder | T4 | S |
| T7 | **Review and hand-play** by the maintainer | reviewer / human | T2–T6 | — |

Original plan order (superseded by the line above): T1 → T2 → {T3, T4} → {T5, T6} → T7.

## 8. Questions for the maintainer

**One list; answer by number. Each question has a recommended answer; "recommended" for all of them is a valid
reply.** **Answered 2026-12-27: all AS RECOMMENDED (1–23); 24: yes.** Rejected options are struck through. Three new questions the answers raise are §12. The plain-words options are the choices.

**What is shown**

1. **What does the title show?** *Recommended: the original's scene, drawn from your install's `TITLE.WLD` (logo,
   sea, birds, insects, the flashes), as the original shows it, as far as the research card can establish.*
   ~~*Other options:* a still of the logo only; or our own plain "LOMAX" title with no game art (nothing from your
   install).~~
   **Accepted: as recommended (2026-12-27).**
2. **What is animated?** *Recommended: whatever moves in the original's scene, at its timing; where TTL-R1
   could not read the timing it is marked [H] and the maintainer's eye is the test.* ~~*Other options:* only the
   logo and the water; nothing moves (still picture).~~
   **Accepted: as recommended (2026-12-27).** *Conflict to settle: see Q26.*
3. **Is the copyright line shown?** *Recommended: yes, it is part of the original picture and comes from your
   install, not from us.* ~~*Other options:* hide it; replace it with this project's own credit line.~~
   **Accepted: as recommended (2026-12-27).**
4. **A project line ("fan project, not the original", version number)?** *Recommended: a small line in this
   project's own glyphs at the bottom, so nobody takes it for the retail game.* ~~*Other options:* none; the
   version only.~~
   **Accepted: as recommended (2026-12-27).**

**Menu or "press a key"**

5. **Menu or just "press a key"?** *Recommended: a short menu that opens on the first key (design B): the scene
   plays alone first, any key opens the menu.* ~~*Other options:* "press any key" only (A: any key starts, the
   save is used silently); a menu shown at once with no wait.~~
   **Accepted: as recommended (2026-12-27).**
6. **Which entries?** *Recommended: **Continue** (only if a save exists), **New game** (asks "ERASE YOUR
   PROGRESS?" first), **Quit** — three entries, in that order.* ~~*Other options:* add **Options** (it would
   repeat the launcher's, which owns them); add **Credits** or **Language** (the original's `Lang` menu, §2 item 7); only Continue and Quit.~~
   **Accepted: as recommended (2026-12-27).**
7. **Where does the cursor start and how is it driven?** *Recommended: on Continue if a save exists, else on
   New game; up/down and Enter, the original's hand as the cursor, the mouse not used.* ~~*Other options:* the
   same with number keys too; mouse support.~~
   **Accepted: as recommended (2026-12-27).**
8. **There is no password system. How do we say so?** *Recommended: no entry, no text; "Continue" is the
   auto-save.* ~~*Other options:* a disabled "Password" line with a note; list it under "Not in this version" in
   the README only.~~
   **Accepted: as recommended (2026-12-27).**

**Sound, keys, timing**

9. **Music.** *Recommended: as the original — silence for 240 ticks (4 s) after the title appears, then the
   `TITLES` track from your disc image, looping, stopped on leaving; silent with no disc, no error.* ~~*Other
   options:* start the track at once; no music on the title.~~
   **Accepted: as recommended (2026-12-27).**
10. **Sound effects on the title (menu moves, confirm)?** *Recommended: reuse the effects the game already
    plays for the map's cursor; none new.* ~~*Other options:* silent menu; the original's effects if TTL-R1 finds
    any.~~
   **Accepted: as recommended (2026-12-27).**
11. **Skippable, and the timing.** *Recommended: any key skips the *scene* at once and opens the menu; the
    scene plays at most once through before the menu shows by itself after ~8 s [H] (to be checked against the
    original's idle time-out in TTL-R1); no forced wait.* ~~*Other options:* locked for the first second so a held
    key from the launcher does not skip it; skip only with Enter/Space.~~
   **Accepted: as recommended (2026-12-27).** *Conflict to settle: the ~8 s is not the original's 28.4 s (Q25); a key held across the start is Q27.*
12. **Attract mode (the original starts one of its 8 demo recordings when the title is left idle).**
    *Recommended: **not in this release** — the recordings and their input format are not decoded for play (Q6
    of the open questions), the demo cues are unwired; the title just loops.* ~~*Other options:* wire the demos
    in a later release; wire them now (a separate, larger plan).~~
   **Accepted: as recommended (2026-12-27).**
13. **Fade in/out.** *Recommended: a fade from black in, and the original's exit transition (length and
    colour from TTL-R1) out to the map.* ~~*Other options:* cut with no fade; a plain one-second fade only.~~
   **Accepted: as recommended (2026-12-27).**

**Flow**

14. **Esc on the title.** *Recommended: opens the existing "QUIT THE GAME?" question (Enter/Y yes, Esc/N no),
    exactly as on the map.* ~~*Other options:* quits at once; Esc does nothing (menu only).~~
   **Accepted: as recommended (2026-12-27).**
15. **Return to the title from the map.** *Recommended: **no** — Esc on the map keeps asking "QUIT THE GAME?" as
    decided in MAP-10; the title is only the first screen.* ~~*Other options:* Esc on the map asks "RETURN TO THE
    TITLE?" with a Quit entry on the title; a dedicated key (e.g. F10) returns to the title.~~
   **Accepted: as recommended (2026-12-27).**
16. **After the end-of-demo dialog (the last modelled section).** *Recommended: the dialog, then the **title**
    (not the map), with the save keeping "all modelled sections finished" so Continue reopens the map on the
    last section.* ~~*Other options:* the dialog, then the map (as 57 Q26 decided before the title existed);
    the dialog, then quit.~~
   **Accepted: as recommended (2026-12-27).**
17. **Debug starts (`--section`, `--sublevel`, `--bonus…`, `--unlock-map`, `--debug-*`).** *Recommended: they
    skip the title, as they skip the map today (the title never reads or writes the save for them); the only
    new option is `--no-title`, which skips the title in an ordinary run and opens the map directly.* ~~*Other
    options:* `--unlock-map` still shows the title; every start shows it unless `--no-title`.~~
   **Accepted: as recommended (2026-12-27).**
18. **The launcher.** *Recommended: no change except that *Play* now opens the title; the *Start over* button
    stays (it resets, then opens the title with Continue hidden); a check box "Skip the title" in the advanced
    options, off by default.* ~~*Other options:* no check box (command line only); remove *Start over* because
    the title's New game replaces it.~~
   **Accepted: as recommended (2026-12-27).**
19. **What does New game do if a save exists?** *Recommended: asks "ERASE YOUR PROGRESS? ENTER = YES, ESC = NO"
    (the project's own words, in the project's own glyphs); on yes it resets the save and opens the map on
    section 0.* ~~*Other options:* no confirmation (as `--new-game` today, "no confirmation" by decision); keep the
    old save as a numbered backup before resetting.~~
   **Accepted: as recommended (2026-12-27).**
20. **Game over with no lives (the original goes to the title).** *Recommended: unchanged — back to the map
    with the topped-up lives (57 Q18); no title.* ~~*Other options:* the title after game over, as the original.~~
   **Accepted: as recommended (2026-12-27).**

**Looks**

21. **Widescreen and scaling.** *Recommended: the title is drawn at 320 × 240 and centred in the frame with the
    border in the picture's own colour at any width (the map's treatment); with `--widescreen` the picture is
    centred, never stretched.* ~~*Other options:* stretched to fill; letter-boxed in black.~~
   **Accepted: as recommended (2026-12-27).**
22. **Fonts.** *Recommended: menu text in this project's own glyphs (as `confirm.py`, `end_dialog.py`), so no
    game text is copied.* ~~*Other options:* the install's `CSET` font read at run time (as the map's "LEVEL"
    lettering does).~~
   **Accepted: as recommended (2026-12-27).**
23. **First run: skip the title?** *Recommended: no, the title shows on every start.*
    ~~*Other options:* show it only if a save exists; never show it for a new player.~~
   **Accepted: as recommended (2026-12-27).**

**Evidence**

24. **Do you want to give me an original recording of the title?** *Recommended: **yes, if it is easy** — one
    screen recording (60 fps, windowed, original under its own loader) of: the title from the start for 20 s
    without pressing anything (to time the animation, the 240-tick silence and the music's entry), then a key
    press (to time the exit transition). We keep **no copy in Git**; it is only for timing. Without it
    everything the research card cannot read stays [H] and the maintainer's eye decides.* ~~*Other options:* a
    single still frame of the title (to compare the layout only); no recording.~~
   **Accepted: yes.** The recording is `artifacts/playtest-1227/Screencast_20261227_155902.webm` (outside Git, never committed).

## 9. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | **Shared files.** `cli.py` and `engine/run.py` collide with other cards (57 R-shared, 58 R2). | One shared-file card at a time; T4 checks the open PR list at start and blocks (kind `dependency`). |
| R2 | **Unread behaviour.** Timing, key mask, idle time-out and transition are [H] until TTL-R1 or a recording. | Mark [H] in the docs; the maintainer's eye is the test; ask for the recording (Q24). |
| R3 | **No title on a bare install.** An install without `TITLE.WLD`, or without the disc, must not fail. | Skip the title with a one-line note and open the map (as a missing `MAP.WLD` does today); music silent. |
| R4 | **Two systems for Esc.** Adding "back to the title" (Q15) re-opens the MAP-10 rules. | Recommended answer keeps MAP-10 unchanged. |
| R5 | **Save / New game hazard.** A New game that wipes the save by one key is irreversible. | Q19: ask first; reuse the tested reset; a unit test per path. |
| R6 | **Attract demo scope creep.** The recordings are 14 files with an undecoded layout (Q6). | Recommended answer 12: not in this release. |
| R7 | **Wrong-looking art.** Without timing, an animation that is "close" may feel wrong. | Original recording (Q24); a hand-play block in `map-playtest.md`. |
| R8 | **Release wait.** The title is a new card chain in a release already in flight. | Slices are small, T2 can start the moment Q1–Q8 are answered; if the chain is late, option C (plain fade) is the fallback, decided by the maintainer. |
| R9 | **Copyright.** The title's picture and the copyright line come from the install. | Read at run time only; nothing copied into Git, no frames in docs, no hashes. |

## 10. Acceptance sketch

- `play` with no level option shows the title first; a key/menu per the answers reaches the map on the saved
  progress; *New game* asks first and resets; *Quit* leaves.
- With `--section`, `--sublevel`, `--bonus…`, `--unlock-map`, `--debug-*` or `--no-title` there is no title
  and the save is untouched.
- The title's music follows §2 item 4; stopped on leaving; silent with no disc.
- An install with no `TITLE.WLD` opens the map with a one-line note.
- Tests: `python -m pytest tests -m "not realgame" -q` green (synthetic fixtures only); an opt-in real-install
  test like `tests/integration/test_play_map_real.py`.
- No game byte, frame or text appears in Git, tests or CI logs; changelog fragments per slice.
- **Every build card's acceptance includes a test that feeds real key events into the real loop** (through
  `cli.main(["play", …])` from T4 on), not only draw-function tests; what a test did not reach is written
  "not proven" in the PR.

## 11. Decisions (maintainer, 2026-12-27)

The maintainer answered §8 on 2026-12-27: **Q1–Q23 all as recommended, Q24 yes.** These are the decisions; the
build cards carry this list in their own bodies.

| Q | Decision |
|---|---|
| 1 | The original's scene, from the user's own `TITLE.WLD`, read at run time; nothing copied. |
| 2 | Whatever moves in the original moves, at the original's timing (§2.70.b); unread timing stays [H]; the maintainer's eye is the test. |
| 3 | The copyright sprite is shown (from the install). |
| 4 | A small project line at the bottom in the project's own glyphs ("fan project, not the original", the version). |
| 5 | Design B: the scene plays alone first, any key opens a menu. |
| 6 | Entries, in order: **Continue** (only if a save exists), **New game** (asks first), **Quit**. No Options, Credits or Language. |
| 7 | Cursor on Continue if a save exists, else on New game; up/down and Enter; ~~the install's hand as cursor~~ yellow text (§14); no mouse. |
| 8 | No password entry and no text about it; Continue is the auto-save. |
| 9 | Silence for 240 ticks (4 s), then the `TITLES` track (cue 20) looping, stopped on leaving; silent with no disc, no error. |
| 10 | The menu moves reuse the map cursor's sound effects; none new (the original has no confirm sound, §2.70.e). |
| 11 | Any key skips the scene at once and opens the menu; the menu also shows by itself after ~8 s [H]; no forced wait. **Conflict: Q25, Q27.** |
| 12 | No attract demos in this release; the title loops. |
| 13 | Fade in from black; the original's 64-tick dissolve to black out to the map (§2.70.e). The look of the dissolve is unseen (Q123 a): [H]. |
| 14 | Esc on the title opens "QUIT THE GAME?" (Enter/Y yes, Esc/N no), as on the map. |
| 15 | No return to the title from the map; Esc on the map keeps MAP-10's question. |
| 16 | After the end-of-demo dialog: the **title**, the save keeping "all modelled sections finished" so Continue reopens the map on the last section. |
| 17 | Debug starts (`--section`, `--sublevel`, `--bonus…`, `--unlock-map`, `--debug-*`) skip the title and never touch the save; new `--no-title` skips it in an ordinary run. |
| 18 | Launcher: Play opens the title; Start over stays (resets, then the title with Continue hidden); a "Skip the title" check box in the advanced options, off by default. |
| 19 | New game with a save asks "ERASE YOUR PROGRESS? ENTER = YES, ESC = NO" (project words and glyphs); yes resets the save and opens the map on section 0. Without a save there is nothing to erase and no question. |

**Superseded (2026-12-29):** how the questions of 14 and 19 are worded and answered is [§16](#16-the-title-questions-are-yes--no-entries-2026-12-29).
| 20 | Game over unchanged: back to the map, no title. |
| 21 | ~~320 × 240, centred with the border in the picture's own colour at any width~~ a wider view of the world (§14); never stretched. |
| 22 | Menu text in the project's own glyphs (as `confirm.py`, `end_dialog.py`). |
| 23 | The title shows on every start. |
| 24 | Yes: the recording is `artifacts/playtest-1227/Screencast_20261227_155902.webm` (outside the repository, **never in Git**). |

**Timing, from TTL-R1 ([`file-formats.md`](../file-formats.md) §2.70) and the recording.** The recording was compared
with the original code's run in §2.70.h: it covers about tick 115 to 829 only, has no audio and no key press, so it
confirms the pan, logo, credit lines, crate and the prompt's blink (tick = 59.88 · t + c) and **nothing of the
dissolves, the exit or the music** (Q123 a, b). Constants the build cards use, all [V]/[M] in §2.70: 59.88 ticks/s; 29
black ticks, dissolve in from tick 30 (64 ticks); the pan to camera (824, 336) by tick 412; the logo in at tick 240
(= the music's entry); credit lines 402–470, gone at 538; logo at rest (72, 56) from 581; the crate opens at 721 and
the hero lands at 744; the prompt is lit while (tick mod 64) < 32; the exit dissolve is 64 ticks. `[derived]` 240
ticks = 4.0 s; 745 ticks = 12.4 s; 1702 ticks = 28.4 s.

**Consequences of the accepted answers that differ from the original** (decisions, not errors): any key opens the
menu, where the original accepts six keys only and loses presses in ticks 30–92 (§2.70.e); the original has no menu
and no confirm sound; the original idles into a demo, here the title loops (Q12).

**Controller (roadmap 60) is not decided.** No controller card is made here. The menu's input sits behind a small
`TitleInput` abstraction (actions ANY / UP / DOWN / ACCEPT / BACK) that a pad adapter can feed later without changing
the loop (T2). CTL-C2b (`t_4453ccde`) is the card that would connect a pad, and waits for T2 and T4.
*Since:* CTL-C2b connected it ([usage](../usage.md#game-controllers)).

## 12. New questions the answers raise

The recording and TTL-R1 contradict or did not settle three accepted answers. **Answered 2026-12-27: Q25, Q26 and
Q27 as recommended.** The "interim" notes below record what the cards started with.

| Q | Decision | On `main` |
|---|---|---|
| 25 | The menu opens by itself at tick 745 (12.4 s), never earlier than a key. | `TITLE_AUTO_MENU_TICKS = 745` |
| 26 | Ticks 1–745; the recorded play is a later card. | `TITLE_SCENE_END_TICK = 745`; ~~the final picture holds under the menu~~ (changed 2026-12-29, §15). **The recommendation's "the scene starts again from tick 1" is not built**: the menu opens at the same tick, and nothing restarts the scene. |
| 27 | The original's rule: a held key counts only after its release. | `TITLE_IGNORE_HELD_KEYS = True` |

**Other differences from §11 as shipped** (read from `engine/titlescreen.py` and `engine/mapflow.py`):
*New game* opens the map with LEVEL 1 selected, and Enter starts section 0 (decision 19); the menu is silent, since
the map plays no cursor sound (decision 10); the two credit lines and their comet, the star bursts at the crate and
the scene's sounds are not drawn or played (decisions 1, 2; the sounds came later, §17); the music stops at the end of the fade-out and is not
faded with it. Not proven: anything by eye or ear against the original.

25. **When does the menu open by itself?** Accepted Q11 says ~8 s [H], "to be checked against the original's idle
    time-out". The original's is **28.4 s** (tick 1702, §2.70.a 5) and its scene is 745 ticks (12.4 s) to the
    crate's drop, so 8 s would cut the scene short. *Recommended: the menu opens by itself only when the scene has
    played through once (tick 745, 12.4 s), and never earlier than a key.* *Other options:* 28.4 s as the original;
    exactly 8 s; never by itself (a key only). **Interim in the cards: 8 s** (`TITLE_AUTO_MENU_TICKS`).
26. **How much of the scene is built?** Q2 says "whatever moves, at its timing". The original's last 957 ticks
    (746–1701) are a hero who *plays* the level from a recording (swims, fights two `Henchlemming`s, rides a
    `Trireme`; needs the level's objects and exact replay, §2.70.d). *Recommended: ticks 1–745 (to the hero's
    landing), then the final picture holds and, if nothing is pressed, the scene starts again from tick 1; the recorded
    play is a later card.* *Other options:* build the play now (a separate, larger card); stop at the logo (tick
    ~600). **Interim in the cards: 1–745** (`TITLE_SCENE_END_TICK`).
27. **A key held across the start.** The original ignores a key held since before the level until it is released and
    pressed again (§2.70.e); Q11 rejected a timed lock but did not say this. *Recommended: adopt the original's rule
    (no timer, no wait): a key held from the launcher does not open the menu until released.* *Other options:* any
    held key counts at once. **Interim in the cards: the original's rule**, behind one constant.

## 13. Build cards

Created by TTL-B0 (`t_5fb4dab2`); each is built by `builder` (it writes the code itself), ends in
`kanban_request_review(reviewer="reviewer")`, and is merged by the coordinator after the verdict. No game bytes, no
version bump, tag or release. One card at a time (shared files `cli.py`, `engine/run.py`, the title files).

| Card | Id | Slice | After |
|---|---|---|---|
| TTL-T1 | `t_90d4ebb4` | scene model from `TITLE.WLD` sub-level 1 (§2.70 formulas, known answers §2.70.i) | this page merged |
| TTL-T2 | `t_fc8b9290` | `engine/titlescreen.py`: draw, fades, menu, `TitleInput` abstraction, outcome | T1 |
| TTL-T3 | `t_d6c39bda` | music: 240 ticks of silence, cue 20, stop on leaving | T2 |
| TTL-T4 | `t_46c00ab8` | flow: title first in `play`, `--no-title`, debug skip, end-of-demo → title, New game; **the only card touching `cli.py` / `engine/run.py`** | T3, no conflicting open PR |
| TTL-T5 | `t_e9bda015` | launcher: Play, Start over, "Skip the title" | T4 |
| TTL-T6 | `t_41f01bd0` | docs and the hand-play block | T5 |
| T7 | — | maintainer's hand-play before the release (his) | T6 |

Open cards on the shared files when this page was written: FIX level-entry camera `t_48d36dfc` (PR #343), FIX map
screen `t_645fe935`, BON-O7b `t_7474be3a`; CTL-C4 `t_1623c674` (`play --rumble`) comes later. T4 checks the open PR
list at its start and blocks with kind `dependency` on any that touches those files beyond a constant line.

## 14. Reversal of Q21 and of Q7's hand cursor (2026-12-28)

The maintainer: *"I want title to support widescreen and use text in yellow color as indicator of current choice
instead of hand icon."* Card `t_07b2de75`. §8, §11 and §4 keep their wording as history; this section is what holds.

| Was | Is |
|---|---|
| Q21: 320 x 240, centred, with a border of the picture's own colour | A `view_w` x 240 view of the title's world, the original camera's centre kept and clamped to the world, as levels and the map do. Never stretched or cropped. |
| Q7: the install's hand beside the chosen entry | The chosen entry's text is yellow, the others white; no hand, and its art is no longer read. Keys and pad unchanged. |

- **The two questions** have no cursor, and their keys are unchanged: the yellow line is *yes*, what Enter and
  `A` pick [H: this reading of "current choice" is the builder's]. The level's and the map's questions are unchanged.
  Superseded by §16.
- **The world fills the view** [M]: at widths 320, 336, 384, 416, 426, 432, 480 and 512, no pixel of any tick from 30
  to 745 was left unpainted by the scene's layers. The playfield is 2112 px wide; the pan's camera runs from 125 to
  824 at 320, and from 29 to 728 at 512, so the clamp never acts on this world.
- **Screen things** (logo, its stars, copyright line, prompt, menu, project line) keep their places from the middle.
  The credit lines are still not drawn (§12).
- **Lemmings** come in and leave `(view_w - 320) / 2` px further out, so none appears or vanishes on screen [H].
  Birds use the widescreen bands the levels already use. At 320 the scene is as before.

## 15. The loops go on after the landing, and the bottom line (2026-12-29)

The maintainer: *"After lomax is spawn keep all animation running, user still doesn't control lomax on title"* and
*"change wording, remove 'fan project, not the original', say lomax-modern version"*. Card `t_a3f3e905`. This replaces
"the final picture holds" (§12, Q26) and the wording of decision 4.

- **After tick 745** the scene ticks on for ever, behind the menu and behind a question. A question asked **before**
  the landing still holds the scene. The camera rests at (824, 336). No input reaches the hero.
- **The hero** idles by the level's rule (`file-formats.md` §2.6.2 a rows 30-31: `STA1` frozen for 30 + (rand & 63)
  ticks, then `STA1` or `STA2` once), the same cycle the map uses. [H]: that it starts at tick 745, and its random
  seed. In the original the recorded play takes over at tick 746 (§2.70.d); it is **not** built.
- **Also looping:** the crate's `ZWEI` clip, the birds, the insects, the water, and the prompt's blink (seen only when
  no menu is open).
- **What the original does once, stays once** (§2.70.b-c [V]): the logo comes to rest at tick 581 as one still frame;
  its stars stop before the shrink (the last by tick 507); the 24 umbrella lemmings are made in ticks 1-277 and the
  last has left by about tick 476 (in a wider view they leave later); the crate's puff plays once. None of these is
  restarted.
- **Bottom line:** exactly `lomax-modern <version>`, the version of the installed package. The original's copyright
  sprite stays.
- **Cost** [M, real data, this builder's machine]: the picture is now drawn every tick after the landing as it is
  before it (about 7 ms at 320 x 240, 11 ms at 426 x 240 with sprite scale 2); it does not grow from tick 800 to tick
  100,000.

## 16. The title questions are YES / NO entries (2026-12-29)

The maintainer: *"Confirmation for starting new game should be consistent with title screen, so highlight and moving
up and down, no enter/y esc/n options."* Card `t_80c39b9c`. This supersedes the wording and keys of Q14 and Q19
("Enter/Y yes, Esc/N no", "ENTER = YES, ESC = NO") and §14's note on the two questions. When each question is asked,
and what yes and no do, are unchanged.

- **Both title questions** ("ERASE YOUR PROGRESS?", "QUIT THE GAME?") show the question and two entries, **YES** and
  **NO**, the current one in yellow. No key or button names are written.
- **The cursor starts on NO**, every time a question opens (the coordinator's choice: the safe default).
- **Up/Down** (arrows, D-pad, left stick) move and stop at the ends. **Enter**, keypad Enter, **Space**, or the pad's
  `A` or `Start` take the current entry. `Start` is kept because it takes the current entry in the menu too.
- **`Esc`**, or the pad's `B` or `Back`, means no, with no text for it. **`Y` and `N` do nothing.**
- Only a new press counts: the key or button that opened a question, held or auto-repeating, neither moves nor
  answers, and neither does one that a re-plugged pad reports as already down.
- **The level's and the map's Esc questions are unchanged**, so they still name the keys (`ENTER/Y - YES`,
  `ESC/N - NO`, or the pad's buttons) and differ from the title's.

## 17. The scene has its sounds (2026-12-29)

The maintainer: *"Also on title we are missing lemmings sounds, I attach recording with sounds."* Card `t_99fc2839`. The
measurements, and the comparison with the recording, are in [`file-formats.md`](../file-formats.md) §2.70.l.

- **Played, from the user's `SFX/` files:** the umbrella lemmings' cries (`WOOAAH`, `YIPPEE`, quiet, each at a random
  pitch), the crate's puff (tick 600) and opening (721), the hero's landing (744) and "let's go" (745).
- **Rules:** the same mixer, volume and `--no-sound` as in a level; sounds fade with the picture. No files, no sound
  library or no device: a silent title, never an error. Each event sounds once. A question before the landing holds
  the scene and its sounds. A key that skips the scene skips its sounds too. The menu stays silent, and the music is
  unchanged.
- **After the landing nothing sounds.** The only thing the original repeats there is a hopping pot.
- **Not played:** that pot (the title does not draw it) and the ambience loop (the engine has none, in levels either).
- **The cries' random stream is their own**, so the picture is the same as before.
