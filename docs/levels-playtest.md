# Levels hand-play checklist (sections 1 and later)

For the maintainer. One block per world section, one line per thing to do and what you should see:
the entry, the objects of the level by name, the weapons, the end of the level and the music cue.
No game text, no frames. A tick means "as the original does"; if it does not, file a debug-first fix
card with the level, the place and what you saw.

The list is built from the acceptance list **B1–B16** of
[`roadmap/56-levels-0.3-to-5.1-milestone.md`](roadmap/56-levels-0.3-to-5.1-milestone.md) §6. Objects
are the census names ([`research/data/first-world-census.csv`](research/data/first-world-census.csv));
the cue is the section table's `Music` placement ([`file-formats.md`](file-formats.md) §2.34).

The scripted runs only show that each level loads and runs 900 ticks, that nothing is *missing* from
the census, and that the lift → `Exit` → `Exit` → lift chain works when the hero is *teleported* to
each stage (`tests/integration/test_levels_section1_verify_real.py`). They do **not** show that a
player can win a level; this list is the real proof.

Start: `lomax-modern play "<game folder>"` (starts at 0.0 and flows on by itself). To start in a
level: `play "<game folder>" --section 1 --sublevel 0`. Keys: arrows/`A` `D` move, Space jump (again
in the air = spin), `E` throw helmet, `Q` use weapon, `Tab` weapon wheel, Esc quit (see the README).

## Section 0 (levels 0.0, 0.1, 0.2)

See [`section-0-playtest.md`](section-0-playtest.md).

## Section 1 (levels 1.0, 1.1, 1.2)

### The whole section (B1, B2, B12)

- [ ] **B1** With plain `play`, the lift at the end of 0.2 hands you over to 1.0 (a trapdoor entry, a banner, then control). No End-of-demo dialog appears there any more.
- [ ] **B1** The `Exit` at the end of 1.0 leads to 1.1, and the `Exit` at the end of 1.1 to 1.2, each with the hero walking in from the left.
- [ ] **B1** The lift at the end of 1.2 launches you, the banner appears, the music stops and the End-of-demo dialog shows (only here, never after an `Exit`).
- [ ] **B2** Lives, coins, helmet, spare helmet and weapon charges you hold at an `Exit` or at the 0.2 lift are the same on arrival (the HUD agrees).
- [ ] **B2** Die once in 1.1: only 1.1 restarts; you are not sent back to 1.0 or 0.0.
- [ ] **B12** Each level has music; 1.0 → 1.1 does not restart the track (same cue); the music stops at the end.

### 1.0

- [ ] **Entry** after the 0.2 lift: the trapdoor entry, then the banner and you can move.
- [ ] **Music** `MEDI2`, disc track 3 (the plan's table, §2).
- [ ] **Objects** `Start`, `Kippfelsen` (rocks), `Tumble` and `Turm` (position and fall only: they draw nothing yet), `Boot`, `Tonnetje` (barrel), `Blowfish`, `Water`, `Seesaw tree`, `Loose tree`, `Henchlemming`, `Thief`, `Generator`, `Pots`, `Revive`, `Music`, `Exit`.
- [ ] **B5** `Kippfelsen`: some rocks rock and slide for ever; the others stay still until you stand on them, then fall to the water with a splash and are gone until the level is rebuilt; you are carried.
- [ ] **B5** `Boot`: tilts and bobs, sinks for good once you stand on it, spits a cork and droplets.
- [ ] **B5** `Tonnetje`: you can stand on it and walk it; it rolls back under a held key, is pushed from the side, falls off ledges and floats, splashing, in the water.
- [ ] **B5** `Blowfish`: follows you under water and hurts on touch; it cannot be stomped or killed.
- [ ] **B5** `Tumble` and `Turm`: nothing is drawn for them (known gap); the level is still passable.
- [ ] **Weapons** the pots hold the helmet; no weapon is needed.
- [ ] **B3** Nothing placed is a blank hole (the census lists none missing; `Loose tree` is the one object its own census row marks as not yet tested).
- [ ] **B15** With `--widescreen`, no seam, camera as at 320.
- [ ] **End** the `Exit` at the right end ends the level (see B1).

### 1.1

- [ ] **Entry** you arrive by walking in; the banner appears shortly after.
- [ ] **Music** `MEDI2`, disc track 3, fade on exit; no restart from 1.0.
- [ ] **Objects** `Start`, `Kippfelsen`, `Tumble`, `Swing` (log pendulum), `Rope`, `Tonnetje`, `Blowfish`, `Water`, `Seesaw tree`, `Henchlemming`, `Thief`, `Lorock`, `Generator`, `Pots`, `Revive`, `Foreground`, `Music`, `Exit`.
- [ ] **B5** `Swing`: swings by itself, never damped; you stand on it and are carried as the surface tilts; vines and leaves draw.
- [ ] **B5** `Rope`: it behaves as the engine models it (the census marks it tested); no new behaviour in this slice, a maintainer check.
- [ ] **B5** `Lorock`: the text box behaves as in section 0 (not changed by this slice).
- [ ] **B5** `Foreground` strip draws in front of the hero.
- [ ] **Weapons** the plan lists the bubble weapon (`p1` = 3) for pots of 1.1 and coins for the others; pick one up, open the wheel with `Tab`, select it, and `Q` makes the bubble you can hop on (as 0.2). The split between the two pots was not read here.
- [ ] **B3** Nothing placed is missing.
- [ ] **B15** With `--widescreen`, no seam, camera as at 320.
- [ ] **End** the `Exit` at the right end ends the level.

### 1.2

- [ ] **Entry** you arrive by walking in.
- [ ] **Music** `MEDI3`, disc track 4 (a new cue: the track changes here).
- [ ] **Objects** `Start`, `Flower` (16), `Swing`, `Spikes`, `Beestjes`, `Ufos`, `Henchlemming`, `Lorock`, `Moneybag`, `Generator`, `Pots`, `Revive`, `Foreground`, `Music`, `Finish`.
- [ ] **B5** `Flower`: you can stand on it; it sways after a landing (harder with a running start) and comes to rest; the three small-head flowers bend further under you and tip over after about 100 ticks.
- [ ] **B5** `Spikes`: hurt you whether you walk, jump, spin or tumble; cannot be stomped; ceiling strips are drawn mirrored.
- [ ] **B5** `Beestjes` and `Ufos` move and hurt as the original's critters do (no spec beyond the census: a maintainer check).
- [ ] **Weapons** the plan lists the helmet and the bubble weapon (`p1` = 3) for the pots; as in 1.1.
- [ ] **B3** Nothing placed is missing.
- [ ] **B15** With `--widescreen`, no seam, camera as at 320; the level is 800 px high, so check the camera going up and down.
- [ ] **End** stand on the lift at the end and press Up: you are launched, the banner appears, the music stops, and after the pause the End-of-demo dialog shows.

### Performance (B4)

- [ ] On your machine the game holds 60 fps in each of 1.0, 1.1 and 1.2. **The sandbox measured 1.0 and 1.1 over the 16.7 ms budget** (mean about 15–18 ms, mostly the draw phase, see the Verification section of the milestone page), 1.2 well inside it: please look at 1.0 and 1.1 first.

## What the scripts did not show

See the table in the *Verification (section 1)* section of
[`roadmap/56-levels-0.3-to-5.1-milestone.md`](roadmap/56-levels-0.3-to-5.1-milestone.md). In short:
no input script walks any level from `Start` to its end, nothing was observed in a running
`LOMAX.EXE`, and every `[H]` named in the changelog for these levels (Q109: the `Swing` leaf anchor
and head pivot, the `Flower` pivot, anchor and draw order) is still a hypothesis.
