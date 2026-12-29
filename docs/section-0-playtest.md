# Section 0 hand-play checklist

For the maintainer. It is generated from the acceptance list of
[`roadmap/53-section-0-milestone.md`](roadmap/53-section-0-milestone.md) §6 (A1–A17): one line per
thing to do and what you should see, no game text, no frames. A tick means "as the original does";
if it does not, file a debug-first fix card with the level, the place and what you saw.

This list is the real proof. The scripted runs (`tests/integration/test_section0_verify_real.py`)
only show that each level loads and runs 900 ticks, that nothing is *missing* from the census, and
that the Exit → Exit → `Finish` chain works when the hero is teleported to each stage. They do not
show that a player can win a level.

Start: `lomax-modern play "<game folder>" --section 0` (starts at 0.0, without the map and the save). Keys: arrows/`A` `D` move, Space jump
(again in the air = spin), `E` throw helmet, `Q` use weapon, `Tab` weapon wheel, Esc quit
(see the README).

## The whole section (A1, A2, A9, A16)

- [ ] **A1** From the start of 0.0, walk to the end: the level ends at its `Exit`, the hero runs on by himself, the picture dissolves and 0.1 begins with the hero walking in from the left (no trapdoor).
- [ ] **A1** Same from 0.1 to 0.2.
- [ ] **A2** Lives, coins, helmet and spare helmet you hold at an `Exit` are the same on arrival (the HUD agrees).
- [ ] **A2** Die once in 0.1: only 0.1 restarts, you are not sent back to 0.0.
- [ ] **A9** Each level has music; 0.1 → 0.2 does not restart the track; the music stops when the section ends.
- [ ] **A16** The weapon count and the selection you hold survive a death and an `Exit`; a game over starts clean.

## 0.0

- [ ] The start is the trapdoor entry, then the banner appears and you can move.
- [ ] **A7** The beanstalk strips draw in front of the hero at four places along the level (this is a change from 0.5.0, on purpose); nothing else about the look differs.
- [ ] **A3** Everything placed is visible or deliberately hidden (pots show once hit); nothing is a blank hole.
- [ ] **A11** With `--authentic` at 320 the picture is the 0.5.0 one except the beanstalk strips above.
- [ ] The `Exit` at the right end ends the level (see A1).

## 0.1

- [ ] **A1** You arrive by walking in; the `LET'S GO!` banner appears shortly after.
- [ ] **A4** Each of the three mega platforms: you can stand on it, ride it, walk and jump off it, and bump it from below.
- [ ] **A5** Each loose tree bends under your weight and springs back when you leave; it carries you.
- [ ] **A7** The balloon appears, follows you, drops one bomb and leaves; the explosion hurts you and enemies and shakes the screen.
- [ ] **A7** The sign (foreground) is a still picture with no behaviour; the three parallax strips draw.
- [ ] **A3** Nothing placed is missing.
- [ ] The `Exit` at the right end ends the level.

## 0.2

- [ ] **A1** You arrive by walking in.
- [ ] **A5** Falling trees, seesaw trees and loose trees behave as the original (what loosens, falls, tips and resets) and carry you.
- [ ] **A4** The one mega platform behaves as in 0.1.
- [ ] **A6** The water behaves as the original: it kills through the existing death rule, the body is see-through and the crest draws over it.
- [ ] **A6** The fish platforms swim; you can stand on one (they are platforms, not enemies).
- [ ] **A7** The sign and the parallax draw as in 0.1.
- [ ] **A3** Nothing placed is missing.
- [ ] **A14** Hit the pot near the right end that holds a weapon: an icon flies out and settles; touching it plays the pickup sound.
- [ ] **A14** The HUD shows the weapon icon; with `Tab` select it (fifth entry of the wheel), the count reads 5.
- [ ] **A13** `Tab` on the ground opens the wheel; Left/Right step it through all six entries with a sound each; `Tab` again closes it; the game is frozen while it is open; with it closed nothing changes.
- [ ] **A13** The wheel looks right at 320 and with `--widescreen` (centred on the hero).
- [ ] **A15** With the weapon selected press `Q`: a hop and a sound, the count drops by one, a platform bubble appears under you, carries you, and pops after a while (sound and debris); six presses do nothing (count 0 after five).
- [ ] **A15** Without the weapon (count 0, or another one selected) `Q` does nothing and the jump is unchanged.
- [ ] **A17** The weapon icon, the wheel icons and the bubble poses show every layer in the right colours (no wrong palette on one layer).
- [ ] **A8** Stand on the lift at the end and press Up: you are launched, the banner appears, the music stops, and after the pause the end dialog shows (only here, never after an `Exit`).

## Performance (A12)

- [ ] On your machine the game holds 60 fps in each level (the sandbox measured about 170–180 fps equivalent without pacing; see the PR).

## What the scripts did not show

See the table in the PR and [`roadmap/53-section-0-milestone.md`](roadmap/53-section-0-milestone.md)
§13. In short: no input script walks any level from `Start` to its end (the solver finds no route
on 0.0 or 0.1 within its limits, and 0.2 has no `Exit`), nothing was observed in a running
`LOMAX.EXE`, and every `[H]` in `file-formats.md` §2.38–§2.47 is still a hypothesis.
