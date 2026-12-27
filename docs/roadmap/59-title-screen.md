# 59. Milestone — "A title screen in the current release"

> **Status: PLAN — questions open, no build card exists.** Plan card `t_18609137`. Written against `main` =
> `a0d0128`. Docs only: no code, no game bytes, frames, art, text or hashes are in this page.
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
- Nothing is built before the maintainer answers §8. The release is not delayed by this page.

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
   overlay (`0x41C870`) runs; a demo's own cue is 21 → `TRAINING` for entry 7. How long the title waits and how a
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
  21's track after 240 ticks, **stop when leaving** (`file-formats.md` §2.34.i items 4 and 7); the map's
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

## 7. Slices with owners (held until the questions are answered)

No card exists for T1–T7. Sizes [H]: S, M.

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

Order: T1 → T2 → {T3, T4} → {T5, T6} → T7.

## 8. Questions for the maintainer

**One list; answer by number. Each question has a recommended answer; "recommended" for all of them is a valid
reply.** Nothing is built until you answer 1–23 (24 can follow at any time). The plain-words options are the choices.

**What is shown**

1. **What does the title show?** *Recommended: the original's scene, drawn from your install's `TITLE.WLD` (logo,
   sea, birds, insects, the flashes), as the original shows it, as far as the research card can establish.*
   *Other options:* a still of the logo only; or our own plain "LOMAX" title with no game art (nothing from your
   install).
2. **What is animated?** *Recommended: whatever moves in the original's scene, at its timing; where TTL-R1
   could not read the timing it is marked [H] and the maintainer's eye is the test.* *Other options:* only the
   logo and the water; nothing moves (still picture).
3. **Is the copyright line shown?** *Recommended: yes, it is part of the original picture and comes from your
   install, not from us.* *Other options:* hide it; replace it with this project's own credit line.
4. **A project line ("fan project, not the original", version number)?** *Recommended: a small line in this
   project's own glyphs at the bottom, so nobody takes it for the retail game.* *Other options:* none; the
   version only.

**Menu or "press a key"**

5. **Menu or just "press a key"?** *Recommended: a short menu that opens on the first key (design B): the scene
   plays alone first, any key opens the menu.* *Other options:* "press any key" only (A: any key starts, the
   save is used silently); a menu shown at once with no wait.
6. **Which entries?** *Recommended: **Continue** (only if a save exists), **New game** (asks "ERASE YOUR
   PROGRESS?" first), **Quit** — three entries, in that order.* *Other options:* add **Options** (it would
   repeat the launcher's, which owns them); add **Credits** or **Language** (the original's `Lang` menu, §2 item 7); only Continue and Quit.
7. **Where does the cursor start and how is it driven?** *Recommended: on Continue if a save exists, else on
   New game; up/down and Enter, the original's hand as the cursor, the mouse not used.* *Other options:* the
   same with number keys too; mouse support.
8. **There is no password system. How do we say so?** *Recommended: no entry, no text; "Continue" is the
   auto-save.* *Other options:* a disabled "Password" line with a note; list it under "Not in this version" in
   the README only.

**Sound, keys, timing**

9. **Music.** *Recommended: as the original — silence for 240 ticks (4 s) after the title appears, then the
   `TITLES` track from your disc image, looping, stopped on leaving; silent with no disc, no error.* *Other
   options:* start the track at once; no music on the title.
10. **Sound effects on the title (menu moves, confirm)?** *Recommended: reuse the effects the game already
    plays for the map's cursor; none new.* *Other options:* silent menu; the original's effects if TTL-R1 finds
    any.
11. **Skippable, and the timing.** *Recommended: any key skips the *scene* at once and opens the menu; the
    scene plays at most once through before the menu shows by itself after ~8 s [H] (to be checked against the
    original's idle time-out in TTL-R1); no forced wait.* *Other options:* locked for the first second so a held
    key from the launcher does not skip it; skip only with Enter/Space.
12. **Attract mode (the original starts one of its 8 demo recordings when the title is left idle).**
    *Recommended: **not in this release** — the recordings and their input format are not decoded for play (Q6
    of the open questions), the demo cues are unwired; the title just loops.* *Other options:* wire the demos
    in a later release; wire them now (a separate, larger plan).
13. **Fade in/out.** *Recommended: a fade from black in, and the original's exit transition (length and
    colour from TTL-R1) out to the map.* *Other options:* cut with no fade; a plain one-second fade only.

**Flow**

14. **Esc on the title.** *Recommended: opens the existing "QUIT THE GAME?" question (Enter/Y yes, Esc/N no),
    exactly as on the map.* *Other options:* quits at once; Esc does nothing (menu only).
15. **Return to the title from the map.** *Recommended: **no** — Esc on the map keeps asking "QUIT THE GAME?" as
    decided in MAP-10; the title is only the first screen.* *Other options:* Esc on the map asks "RETURN TO THE
    TITLE?" with a Quit entry on the title; a dedicated key (e.g. F10) returns to the title.
16. **After the end-of-demo dialog (the last modelled section).** *Recommended: the dialog, then the **title**
    (not the map), with the save keeping "all modelled sections finished" so Continue reopens the map on the
    last section.* *Other options:* the dialog, then the map (as 57 Q26 decided before the title existed);
    the dialog, then quit.
17. **Debug starts (`--section`, `--sublevel`, `--bonus…`, `--unlock-map`, `--debug-*`).** *Recommended: they
    skip the title, as they skip the map today (the title never reads or writes the save for them); the only
    new option is `--no-title`, which skips the title in an ordinary run and opens the map directly.* *Other
    options:* `--unlock-map` still shows the title; every start shows it unless `--no-title`.
18. **The launcher.** *Recommended: no change except that *Play* now opens the title; the *Start over* button
    stays (it resets, then opens the title with Continue hidden); a check box "Skip the title" in the advanced
    options, off by default.* *Other options:* no check box (command line only); remove *Start over* because
    the title's New game replaces it.
19. **What does New game do if a save exists?** *Recommended: asks "ERASE YOUR PROGRESS? ENTER = YES, ESC = NO"
    (the project's own words, in the project's own glyphs); on yes it resets the save and opens the map on
    section 0.* *Other options:* no confirmation (as `--new-game` today, "no confirmation" by decision); keep the
    old save as a numbered backup before resetting.
20. **Game over with no lives (the original goes to the title).** *Recommended: unchanged — back to the map
    with the topped-up lives (57 Q18); no title.* *Other options:* the title after game over, as the original.

**Looks**

21. **Widescreen and scaling.** *Recommended: the title is drawn at 320 × 240 and centred in the frame with the
    border in the picture's own colour at any width (the map's treatment); with `--widescreen` the picture is
    centred, never stretched.* *Other options:* stretched to fill; letter-boxed in black.
22. **Fonts.** *Recommended: menu text in this project's own glyphs (as `confirm.py`, `end_dialog.py`), so no
    game text is copied.* *Other options:* the install's `CSET` font read at run time (as the map's "LEVEL"
    lettering does).
23. **First run: skip the title?** *Recommended: no, the title shows on every start.*
    *Other options:* show it only if a save exists; never show it for a new player.

**Evidence**

24. **Do you want to give me an original recording of the title?** *Recommended: **yes, if it is easy** — one
    screen recording (60 fps, windowed, original under its own loader) of: the title from the start for 20 s
    without pressing anything (to time the animation, the 240-tick silence and the music's entry), then a key
    press (to time the exit transition). We keep **no copy in Git**; it is only for timing. Without it
    everything the research card cannot read stays [H] and the maintainer's eye decides.* *Other options:* a
    single still frame of the title (to compare the layout only); no recording.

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
