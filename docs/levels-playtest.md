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

Start: `lomax-modern play "<game folder>" --modelled-through 5.1` (starts at 0.0 and flows on by
itself, without the map and the save). To start in a level: `play "<game folder>" --section 1
--sublevel 0`. Where this page says plain `play` goes on to the next section, use such a direct start:
a plain `play` now opens the title and the level map and plays one section at a time (its sheet is
[`map-playtest.md`](map-playtest.md)). Keys: arrows/`A` `D` move, Space jump (again
in the air = spin), `E` throw helmet, `Q` use weapon, `Tab` weapon wheel, Esc quit (see the README).

## Index of the levels

Eleven levels in five sections (the plan's target, 1.0 to 5.1; there is no 0.3), after section 0's
three. `Ends with`: `Exit` = walk into the last 50 px of the level, grounded; lift = `Finish`, press
Up on it. Cue: `p1` of the section table's `Music` placement, disc track = `p1` + 1 (numbers read
by LV-33 from the install at run time). Weapons: what the level's pots hold (counts measured by
LV-33; helmet = a helmet pot, `UP` = an extra life, coins = a coin pot). *Bubble* = the bubble
weapon (selection 4, `p1` = 3), *hook* = the stretching hook (selection 0, `p1` = 5); `Tab` opens
the wheel, `Q` uses it. Whether any level *needs* a weapon is not proven.

| Level | Where | Size px (w × h) | Ends with | Cue (stem, track) | Weapons in its pots |
|---|---|---|---|---|---|
| 1.0 | MEDIEVAL | 6400 × 368 | `Exit` | `MEDI2`, 3 | none (2 helmets) |
| 1.1 | MEDIEVAL | 4768 × 448 | `Exit` | `MEDI2`, 3, fade | bubble ×1; one 6-coin pot |
| 1.2 | MEDIEVAL | 3728 × 800 | lift | `MEDI3`, 4 | bubble ×1; one helmet |
| 2.0 | VILLAGE | 4880 × 384 | `Exit` | `MEDI1`, 2, fade | none (2 helmets, 2 five-coin pots) |
| 2.1 | VILLAGE | 960 × 352 (9 chained rooms) | lift (in room 10) | `MEDI2`, 3 | none (1 helmet) |
| 3.0 | MEDIEVAL | 704 × 2112 (tall) | `Exit` | `AMAZON2`, 17 | bubble ×1, **hook ×8**; 5 helmets |
| 3.1 | MEDIEVAL | 800 × 1360 (tall) | `Exit` | `AMAZON2`, 17, fade | **hook ×5**; 5 helmets, 1 `UP` |
| 3.2 | MEDIEVAL | 3840 × 640 | lift | `MEDI3`, 4 | none (3 helmets, 2 `UP`, 1 eight-coin pot) |
| 4.0 | VILLAGE | 1200 × 2928 (tall) | lift | `MEDI2`, 3 | hook ×1; 3 helmets, two coin pots |
| 5.0 | MEDIEVAL | 832 × 2720 (tall) | `Exit` | `MEDI3`, 4, fade | none (2 helmets, 1 `UP`, 1 five-coin pot) |
| 5.1 | MEDIEVAL | 896 × 384 | the Airship's second hit | `EOL2`, 14 | none (no pots) |

Sections: **1** = 1.0, 1.1, 1.2 · **2** = 2.0, 2.1 · **3** = 3.0, 3.1, 3.2 · **4** = 4.0 · **5** =
5.0, 5.1. The map screen between sections is skipped. Your `Exit`s lead on by a walk-in; a lift leads
to the next section's first level by the trapdoor entry; the end of 5.1 is the End-of-demo dialog.

How the whole range was checked by script (LV-33, `tests/integration/test_levels_range_verify_real.py`):
all 14 levels 0.0-5.1 have no missing placement, each runs 900 ticks headless, and the chain 0.0 →
… → 5.1 → End of demo works **with the hero teleported to every exit and the Airship set to its last
hit point (glue only)**. The scripts did **not** win any level by playing it; this list is the proof.

## Section 0 (levels 0.0, 0.1, 0.2)

See [`section-0-playtest.md`](section-0-playtest.md).

## Section 1 (levels 1.0, 1.1, 1.2)

### The whole section (B1, B2, B12)

- [ ] **B1** With plain `play`, the lift at the end of 0.2 hands you over to 1.0 (a trapdoor entry, a banner, then control). No End-of-demo dialog appears there any more.
- [ ] **B1** The `Exit` at the end of 1.0 leads to 1.1, and the `Exit` at the end of 1.1 to 1.2, each with the hero walking in from the left.
- [ ] **B1** The lift at the end of 1.2 launches you and the banner appears; since LV-26 it hands over to section 2 (the End-of-demo dialog now follows 5.0's `Exit`).
- [ ] **B2** Lives, coins, helmet, spare helmet and weapon charges you hold at an `Exit` or at the 0.2 lift are the same on arrival (the HUD agrees).
- [ ] **B2** Die once in 1.1: only 1.1 restarts; you are not sent back to 1.0 or 0.0.
- [ ] **B12** Each level has music; 1.0 → 1.1 does not restart the track (same cue); the music stops at the end.

### 1.0

- [ ] **Entry** after the 0.2 lift: the trapdoor entry, then the banner and you can move.
- [ ] **Music** `MEDI2`, disc track 3 (the plan's table, §2).
- [ ] **Objects** `Start`, `Kippfelsen` (rocks), `Tumble` and `Turm` (3-D towers), `Boot`, `Tonnetje` (barrel), `Blowfish`, `Water`, `Seesaw tree`, `Loose tree`, `Henchlemming`, `Thief`, `Generator`, `Pots`, `Revive`, `Music`, `Exit`.
- [ ] **B5** `Kippfelsen`: some rocks rock and slide for ever; the others stay still until you stand on them, then fall to the water with a splash and are gone until the level is rebuilt; you are carried.
- [ ] **B5** `Boot`: tilts and bobs, sinks for good once you stand on it, spits a cork and droplets.
- [ ] **B5** `Tonnetje`: you can stand on it and walk it; it rolls back under a held key, is pushed from the side, falls off ledges and floats, splashing, in the water.
- [ ] **B5** `Blowfish`: follows you under water and hurts on touch; it cannot be stomped or killed.
- [ ] **B5** `Turm` (3: x 3431, 4015, 5346): two 3-D towers one behind the other with a wooden walkway between them. You pass between the two: the near tower hides you.
- [ ] **B5** `Tumble` (2: x 6045 over the water, 6253 near the `Exit`): a tower that starts to topple and sink when it is in the middle of the screen, that is when you come past. It never carries, stops or hurts you. It is back only after the level is rebuilt.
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
- [ ] **Weapons** the plan lists the bubble weapon (`p1` = 3) for pots of 1.1 and coins for the others; pick one up, open the wheel with `Tab`, select it, and `Q` makes the bubble you can hop on (as 0.2). Measured by LV-33: of the two pots one holds the bubble weapon, the other six coins.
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
- [ ] **Weapons** two pots (measured by LV-33): one helmet and one bubble weapon (`p1` = 3); as in 1.1.
- [ ] **B3** Nothing placed is missing.
- [ ] **B15** With `--widescreen`, no seam, camera as at 320; the level is 800 px high, so check the camera going up and down.
- [ ] **End** stand on the lift at the end and press Up: you are launched and the banner appears; since LV-26 section 2 starts after the pause (the dialog used to appear here).

### Performance (B4)

- [ ] On your machine the game holds 60 fps in each of 1.0, 1.1 and 1.2. **The sandbox measured 1.0 and 1.1 over the 16.7 ms budget** (mean about 15–18 ms, mostly the draw phase, see the Verification section of the milestone page), 1.2 well inside it: please look at 1.0 and 1.1 first.

## Section 2 (levels 2.0, 2.1)

Added by LV-17. Plain `play` goes on from the lift at the end of 1.2 to 2.0 and, since LV-26, from the
lift at the end of 2.1 on to 3.0 (the cap was `2.1` when this block was written). Start in the section with
`play "<game folder>" --section 2 --sublevel 0`. Scripts
(`tests/integration/test_levels_section2_verify_real.py`, `test_levels_section2_chain_real.py`): each
level runs 900 ticks, the census has nothing missing, and the chain 1.2 → 2.0 → 2.1 → End of demo
works when the hero is *teleported* (into 2.0's `Exit` zone; into plane 10 under 2.1's lift); with
an explicit cap of 3.0 the lift of 2.1 hands over to 3.0. Nobody has walked these levels
from `Start` to the end by script: please say what looks wrong.

### The section (B1, B2, B12)

- [ ] **B1** The lift at the end of 1.2 no longer ends the demo: a banner, then 2.0 starts with the trapdoor entry. **The art changes world here: 1.x is `MEDIEVAL`, 2.x is `VILLAGE`** (different tiles and backdrop; check that nothing in 2.0 looks like a wrong palette or a blank hole).
- [ ] **B1** The `Exit` at the end of 2.0 leads to 2.1 with the hero walking in from the left.
- [ ] **B1** The lift at the end of 2.1 launches you, the banner appears, the music stops and (since LV-26) 3.0 starts.
- [ ] **B2** Lives, coins, helmet, spare helmet and weapon charges are the same after the 1.2 → 2.0 hand-over and after the `Exit` (HUD agrees). Die once in 2.1: only 2.1 restarts.
- [ ] **B12** 1.2 → 2.0 changes the cue; 2.0 → 2.1 changes it again; the music stops at the end.

### 2.0 (4880 × 384 px)

- [ ] **Entry** after the 1.2 lift: the trapdoor entry, then the banner and you can move.
- [ ] **Music** `MEDI1`, disc track 2 (the section table's cue, fade on exit).
- [ ] **Objects** `Start`, `Barrel` (6), `Boulders` (2), `Bridge` (10), `Clock`, `Generator` (4), `Pots` (4), `ScrollMap`, `Zoom Colors`, `Music`, `Exit`.
- [ ] **B5** `Barrel` (6 of them): they behave as the engine models them (§2.57.c: wake, contact, debris); no spec beyond the census, so this is a maintainer check.
- [ ] **B5** `Boulders` (2): modelled in §2.57.e (an arming latch, a shower of three rocks, a hurt box); no spec beyond the census, so this is a maintainer check.
- [ ] **B5** `Bridge`: stepping onto a portal takes you across (about 125 ticks, you are frozen while crossing). Both islands are on the screen, the far one smaller; the brown footbridge joins them and the view moves over with you, without a fade. Four bridges (x 1100, 1633, 2957, 3461) leave the view where it is: you play on the far island at three-quarter size (§2.69.d).
- [ ] **B5** `Clock`: a 3-D clock tower at x 3324; its hands do not move and it changes nothing about how you move; the floor has a gap near it (x about 3040–3440), check you can pass it.
- [ ] **B5** `ScrollMap`, `Zoom Colors`: invisible; nothing should look different from the original except what you notice.
- [ ] **Weapons** two of the four pots give five coins, two hold the helmet; no weapon is needed.
- [ ] **B3** Nothing placed is a blank hole (the census lists none missing; the `Clock` and the `Bridge` are the marked-partial rows).
- [ ] **B15** With `--widescreen`, no seam, camera as at 320.
- [ ] **End** the `Exit` at the right end ends the level (see B1).

### 2.1 (960 × 352 px, chained rooms)

- [ ] **Entry** you arrive by walking in; the banner appears shortly after.
- [ ] **Music** `MEDI2`, disc track 3 (a new cue: the track changes from 2.0).
- [ ] **Objects** `Start`, `Bridge` (portal), `Flower` (2), `Foreground`, `Generator`, `Pots`, `ScrollMap`, `Zoom Colors`, `Music`; the `Finish` lift is in the tenth room (plane 10).
- [ ] **B5** The level is **nine chained rooms** (planes 2 to 10) joined by `Bridge` portals; the lift is in the last room. Check you can get from the first room to the lift.
- [ ] **B5** `Flower`: as in 1.2 (stand on it, it sways and tips).
- [ ] **B5** `Foreground` strip draws in front of the hero.
- [ ] **Weapons** one pot (a helmet pot); no weapon is needed.
- [ ] **B3** Nothing placed is missing.
- [ ] **B15** With `--widescreen`, no seam, camera as at 320.
- [ ] **End** stand on the lift at the end and press Up: you are launched, the banner appears, the music stops, and after the pause 3.0 starts (since LV-26; the End-of-demo dialog used to appear here).

### Performance (B4)

- [ ] On your machine the game holds 60 fps in 2.0 and 2.1 (the sandbox numbers are in the *Verification (section 2)* section of the milestone page).

## Section 3 (levels 3.0, 3.1, 3.2)

Added by LV-25. Since LV-26 plain `play` does reach section 3 and goes on to 5.0 (the default
End-of-demo cap is 5.0; it was 2.1 when this block was written). Start in it with
`play "<game folder>" --section 3 --sublevel 0`: that plays 3.0, then the `Exit` hop to 3.1, the
`Exit` hop to 3.2; since LV-26 the lift of 3.2 hands over to 4.0 (the old end after 3.2 is gone;
`--modelled-through` now accepts only 5.0 and 5.1). Scripts
(`tests/integration/test_levels_section3_verify_real.py`): each level runs 900 ticks, the census has
nothing missing, and the chain 2.1 → 3.0 → 3.1 → 3.2 → section 4 works when the hero is
*teleported* to each exit. Nobody has walked these levels from `Start` to the end by script.

Two of the three are **tall** (704 × 2112 and 800 × 1360 px, both also wider than the 426-px
widescreen view): the camera follows the hero up and down.

### The section (B1, B2, B12)

- [ ] **B1** `Exit` at the end of 3.0 → 3.1, `Exit` at the end of 3.1 → 3.2, each with a walk-in from the left; the lift at the end of 3.2 launches you, the banner shows and (since LV-26) 4.0 starts.
- [ ] **B2** Lives, coins, helmet, spare helmet and weapon charges are the same after each `Exit` (HUD agrees); die once in 3.1: only 3.1 restarts.
- [ ] **B12** 3.0 and 3.1 share a cue: no restart between them; 3.2 changes the cue; the music stops at the end.

### 3.0 (tall, 704 × 2112 px)

- [ ] **Entry** you start at the **bottom** (the trapdoor entry, banner, then control).
- [ ] **Music** `AMAZON2`, disc track 17 (the section table's cue; the `AMAZON` ambience belongs to this section too).
- [ ] **Objects** `Start`, `Mega platform` (15), `Pole` (4), `Barrel` (13), `Spikes` (8), `Jumppad` (3), `Beestjes`, `Ufos`, `Generator`, `Thief`, `Moneybag`, `Pots` (14), `Revive` (2), `Music`, `Exit` (in the upper part of the plane).
- [ ] **Weapons** 14 pots: five hold the helmet; **one is a `p1` = 3 pot** (the bubble weapon: wheel (`Tab`) shows it, `Q` makes a bubble you can hop on); **eight are `p1` = 5 pots** (selection 0, a *grappling hook*, not a helicopter): pick one up, select it, wear the helmet; `Q` shoots a chain (Up held on the ground = up hook; else sideways); a miss costs nothing; a latch on a `Mega platform` or `Pole` uses one charge and pulls you to it, then launches you.
- [ ] **B7** Tall camera, **bottom**: at the start the view shows the floor with no wrap or gap under it; falling from a ledge never shows the plane's end.
- [ ] **B7** Tall camera, **top**: climb to the top of the plane and the view stops there (nothing above it); the camera lags when you rise or fall fast and catches up.
- [ ] **B7** Backdrop while climbing: it scrolls with you and does not jump (the original's keyed backdrop scroll is a known open item, §2.59.f of `file-formats.md`).
- [ ] **B7** `Pole` is scenery (the hook can latch on it); `Mega platform`s can be stood on.
- [ ] **B5/B6** `Barrel` walks, hops, counts down and explodes; `Spikes` hurt.
- [ ] **B3** Nothing placed is missing (census 0).
- [ ] **B15** With `--widescreen` the 704-px level fits the view with no seam.
- [ ] **End** the `Exit` at the top ends the level (B1). Whether the level can be climbed **with or without** the hook is not proven.

### 3.1 (tall, 800 × 1360 px)

- [ ] **Entry** you walk in; the start is near the top-left.
- [ ] **Music** `AMAZON2`, disc track 17, fade on exit; no restart from 3.0.
- [ ] **Objects** `Start`, `Mega platform` (3), `Pole` (6), `Rope` (3), `Spikes` (43), `Barrel` (4), `Tonnetje`, `Lorock`, `Beestjes`, `Ufos`, `Generator`, `Pots` (11), `Revive`, `Foreground`, `Music`, `Exit`.
- [ ] **Weapons** 11 pots: five helmets, one `UP` (extra life), **five `p1` = 5 pots** (the hook, as in 3.0). There is no `p1` = 3 pot here.
- [ ] **B7** Tall camera at the **top** and **bottom** as in 3.0 (this level is 1360 px high, the range is shorter).
- [ ] **B7** `Rope`: you can grab and climb it as in section 1 (existing behaviour).
- [ ] **B5** `Foreground` strip draws in front of the hero.
- [ ] **B3** Nothing placed is missing.
- [ ] **B15** With `--widescreen` (426): the level is 800 px wide; check the camera at both edges.
- [ ] **End** the `Exit` ends the level (B1).

### 3.2 (3840 × 640 px)

- [ ] **Entry** you walk in.
- [ ] **Music** `MEDI3`, disc track 4 (the cue changes here).
- [ ] **Objects** `Start`, `Magic box` (8), `Bubble` (4), `Water`, `Vissekop` (2), `Blowfish`, `Barrel` (9), `Spikes` (4), `Beestjes` (46), `Ufos`, `Generator`, `Moneybag`, `Pots` (6), `Revive`, `Foreground`, `Music`, `Finish`.
- [ ] **B9** `Magic box`: drop into its mouth from above while falling; you sink in, it turns (depending on the box, it swings or turns to one side and holds), press jump to be fired out (left, straight up or right by the angle). It gives nothing.
- [ ] **B9** `Bubble`: a spawner (nothing drawn at its own place) of rising bubbles; touch one in the air and you ride it; it pops on jump, at the water surface or on a floor.
- [ ] **Weapons** 6 pots: three helmets, two `UP`, one coin pot. No weapon pot here.
- [ ] **B3** Nothing placed is missing.
- [ ] **B15** With `--widescreen`, no seam, camera as at 320.
- [ ] **End** stand on the lift and press Up: you are launched, the banner appears and (since LV-26) 4.0 starts.

### Performance (B4)

- [ ] On your machine the game holds 60 fps in 3.0, 3.1 and 3.2. The sandbox measured 3.0 at about 6.3 ms and 3.1 at about 5.9 ms per frame (inside the 16.7 ms budget), and **3.2 at about 12.2 ms mean with p99 22 ms and a max of 39 ms** (above budget on some frames; 15.1 ms mean at 426 px). Look at 3.2 first.

## Sections 4 and 5 (levels 4.0 and 5.0)

Added by LV-26, updated by LV-32. Since LV-32 the default End-of-demo cap is **5.1**: plain `play` flows
0.0 → … → 2.1 → 3.0 → 3.1 → 3.2 → 4.0 → 5.0 → 5.1, and the End-of-demo dialog appears after the Airship
of 5.1 is beaten (it was 5.0's `Exit` between LV-26 and LV-32). To look at these levels directly start
in them: `play "<game folder>" --section 4 --sublevel 0` runs 4.0, hands over to 5.0 and on to 5.1;
`play "<game folder>" --section 5 --sublevel 0` runs 5.0 and 5.1; `--section 5 --sublevel 1` runs 5.1
only. (`--modelled-through 5.1` is accepted and is now the default.)
Scripts (`tests/integration/test_levels_section45_verify_real.py`): each level runs 900 ticks, the
census has nothing missing, and the chain 3.2 → 4.0 → 5.0 → 5.1 works when the hero is
*teleported* under each lift and into the `Exit` zone. Nobody has walked either level from `Start` to
the end by script.

Both levels are **tall** (4.0: 1200 × 2928 px, 5.0: 832 × 2720 px, both wider than the 426-px
widescreen view): the camera follows the hero up and down. In both the start is near the bottom and
the end (the lift of 4.0, the `Exit` of 5.0) in the upper part of the plane.

### The two levels (B1, B2, B12)

- [ ] **B1** The lift at the end of 3.2 hands you over to 4.0 (a fresh trapdoor entry); the lift at the end of 4.0 hands you over to 5.0 (a trapdoor entry too: a section hand-over); the `Exit` at the end of 5.0 runs on into 5.1 with a walk-in (the End-of-demo dialog now follows the Airship's defeat, see the 5.1 block).
- [ ] **B2** Lives, coins, helmet, spare helmet and weapon charges are the same after each hand-over (HUD agrees); die once in 5.0: only 5.0 restarts.
- [ ] **B12** 3.2 plays `MEDI3`, 4.0 changes the cue to `MEDI2`, 5.0 changes it back to `MEDI3`; no restart inside a level; the music stops (4.0 has no fade) or fades (5.0) at its end.

### 4.0 (tall, 1200 × 2928 px)

- [ ] **Entry** the trapdoor entry (from 3.2's lift, or with `--section 4`): banner, then control, near the bottom of the plane.
- [ ] **Music** `MEDI2`, disc track 3 (the section table's cue; no fade on exit).
- [ ] **Objects** `Start`, `Mega platform` (5), `Ballon`, `Henchlemming` (10), `Flower` (10), `Swing` (5), `Bridge` (12), `Beestjes` (10), `Ufos` (2), `Generator` (7), `Pots` (6), `Revive`, `ScrollMap`, `Zoom Colors`, `Music`, `Finish`.
- [ ] **B5** `Flower` and `Swing`: as in section 1 (stand on a flower, it sways; the log pendulum swings and carries you).
- [ ] **B6** `Bridge` (12 portals): standing on its marker and pressing Up crosses to the next plane (Down comes back); the crossing takes about 125 ticks (2 s), you are frozen and cannot be hurt; holding the opposite key reverses it. Both towers and the brown footbridge are drawn in depth and the view moves over with you (§2.69). Whether a crossing is needed to finish 4.0 is **not proven**.
- [ ] **B6** `Ballon` (the bomber balloon with its bomb), `Henchlemming` (10 enemies) and `Mega platform` (5, can be stood on): as in the earlier levels (the bomber balloon is section 0's, the enemies section 1's, the platform section 3's).
- [ ] **Weapons** 6 pots: three hold the helmet, one holds six coins, one four coins and **one is a `p1` = 5 pot** (selection 0, the *grappling hook*: pick it up, select it with `Tab`, wear the helmet; `Q` shoots a chain, Up held on the ground = up hook; a latch on a `Mega platform` pulls you to it). There is no bubble-weapon pot here.
- [ ] **B7** Tall camera, **bottom**: at the start the view shows the floor with no wrap or gap under it; falling never shows the plane's end.
- [ ] **B7** Tall camera, **top**: climb to the lift and the view stops at the plane's upper end; the camera lags when you rise or fall fast and catches up. Backdrop (planes 12-14) scrolls with you and does not jump; `ScrollMap` and `Zoom Colors` change nothing visible.
- [ ] **B3** Nothing placed is missing (census 0; 74 placements, 37 drawn, 37 hidden by design).
- [ ] **B15** With `--widescreen` (426): the level is 1200 px wide; check the camera at both edges.
- [ ] **End** stand on the lift at the top and press Up: you are launched, the banner appears, the music stops and 5.0 starts. Whether the level can be climbed (with or without the hook) is **not proven**.

### 5.0 (tall, 832 × 2720 px)

- [ ] **Entry** the trapdoor entry (after 4.0's lift, or with `--section 5`): banner, then control, near the bottom of the plane.
- [ ] **Music** `MEDI3`, disc track 4, fade on exit (a cue change from 4.0).
- [ ] **Objects** `Start`, `Magic box` (24), `Barrel` (12), `Loose tree` (2), `Parallax` (2), `Generator` (9), `Moneybag`, `Pots` (4), `Revive`, `Music`, `Exit`.
- [ ] **B9** `Magic box` (24 cannons): drop into its mouth from above while falling; you sink in, it turns, press jump to be fired out (left, straight up or right by the angle). It gives nothing. Whether the boxes carry you up the level is **not proven**.
- [ ] **B5/B6** `Barrel` (12): walks, hops, counts down and explodes; contact hurts. `Loose tree` (2) is the one object whose census row is marked as not tested (an unmapped name; what it does in the original is not proven). `Parallax` (2) is scenery (census: partly).
- [ ] **Weapons** 4 pots: two helmets, one extra life (`UP`) and one holding five coins. No weapon pot.
- [ ] **B7** Tall camera as in 4.0 (2720 px high), bottom and top; the plane's bottom is where the pit is.
- [ ] **B3** Nothing placed is missing (census 0; 58 placements, 5 drawn, 53 hidden by design).
- [ ] **B15** With `--widescreen`, the 832-px level has no seam; the camera as at 320.
- [ ] **End** walk into the last 50 px of the plane at the `Exit`'s height, grounded: the 94-tick exit run starts, then 5.1 starts with its walk-in. **Not proven** that the `Exit` can be reached by playing; the hand-over is proven by teleport only.

### 5.1 (the Airship, 896 × 384 px; LV-30, LV-31, LV-32, checked by LV-33)

Not tall: 896 × 384 px, a single screen height. Nothing in it is placed to be picked up or stood on:
the census lists ten placements (`Start`, `Music`, `Parallax`, `Ufos`, `Lock`, `ForceScrolling`,
`Pinball`, `EndSpikes`, `Obstacle`, `Airship`), none missing (0 drawn, 10 hidden: the engine draws
the props itself). There are no pots, so **no weapon** is used or found here; the helmet you carry is
thrown with `E` as everywhere, but the Airship is hurt by nothing you do (see *Fight*).

- [ ] **Entry** you arrive from 5.0's `Exit` by walking in (the walk-in), then control; the level scrolls only after you have walked right.
- [ ] **Music** `EOL2`, disc track 14, no fade (the section table's cue, the only `EOL2` in the range; 5.0 plays `MEDI3`, so the cue changes here).
- [ ] **Lock** the view stays on the same rows for the whole level (the camera's y is pinned; jumping does not move the view up or down).
- [ ] **ForceScrolling** once you have walked right a little, the view starts to scroll on its own (about 1 px per tick after a short ramp) and never stops by itself; you are held on screen between about 16 and 304 px from the left edge (at `--widescreen` the right edge moves with the view, a port choice, Q119 a); standing against a wall at the left edge **kills** you; the ground and the tiles wrap at the level's width.
- [ ] **Pinball, EndSpikes, Obstacle** the placements of `Pinball`, `EndSpikes` and `Obstacle` are inert (nothing at their own places); the Airship makes `EndSpikes` and `Obstacle` itself during the fight, and **no swinging ball ever appears in 5.1** (`Pinball` is modelled, not reachable here).
- [ ] **Fight** the bomber drops bombs at where you stand; a bomb that lands on a barrier (`Obstacle`) explodes it and **flies back**: if it reaches the Airship while the Airship is near the centre of the view it counts as a hit. The Airship is hurt by nothing else (no jump, helmet or pot). Two counted hits beat it; one hit per bomber pass at most, so the second hit comes in a later pass, after the hull has come down once.
- [ ] **Bomb riders** the lemming on a bomb faces you; once his bomb strikes a rock he flies back with his back to you (§2.63.q).
- [ ] **Rocks and spikes** each stands on the deck, never over a pit, in 4:3 and in the wide view (§2.63.q).
- [ ] **Hit** after a hit: for two seconds smoke puffs and, every 16th tick, an explosion with four pieces and a sound; nothing happens at the moment of the hit. One second after the hit a **torn hole** appears at the lower left of the balloon and smokes; it stays (§2.63.q).
- [ ] **Defeat** at the second hit the Airship drifts down and left, the screen stops scrolling, you cannot be hurt (not even by the pit) for the next five seconds; after one second the banner and the `WORLDEND` jingle, after four more the picture fades, and the End-of-demo dialog appears about 304 ticks after the hit.
- [ ] **End** the End-of-demo dialog appears (a stand-in: the original goes on to the next world through its map, which is not part of the game); nothing follows it, no credits.
- [ ] **B15** With `--widescreen` (426): the forced scroll, the hold at the right edge and the bomber's passes show no seam and no jump.
- [ ] **B3** Nothing placed is missing (census 0; 10 placements, 0 drawn, 10 hidden by design).
- [ ] **Unverified** whether the fight can be won by hand (the bomb has to be steered onto a barrier twice); the tests reach the defeat by *setting* the hit count (a teleport). If you cannot win it, say how far you got and what you saw: that is the most useful report this level can give.

### Performance (B4), sections 4 and 5

- [ ] On your machine the game holds 60 fps in 4.0 and 5.0. The sandbox measured 4.0 at about 7.3 ms and 5.0 at about 6.2 ms per frame (inside the 16.7 ms budget; p99 10.4 ms and 9.1 ms), at 426 px 8.9 ms and 7.3 ms. The maintainer's machine is not measured.

### Performance (B4), 5.1

- [ ] On your machine the game holds 60 fps in 5.1. The sandbox numbers are in the *Verification (5.1 and the whole range)* section of the milestone page; the maintainer's machine is not measured.

## What the scripts did not show

See the tables in the *Verification* sections of
[`roadmap/56-levels-0.3-to-5.1-milestone.md`](roadmap/56-levels-0.3-to-5.1-milestone.md) (section
1, 3, 2, 4 and 5, and the closing one, *5.1 and the whole range*, which collects the open `[H]`
items of §2.53-§2.64 and Q106-Q117). In short:
no input script walks any level from `Start` to its end, nothing was observed in a running
`LOMAX.EXE`, whether the Airship can be beaten by hand is not proven, and every `[H]` named in the
changelog for these levels (Q109: the `Swing` leaf anchor and head pivot, the `Flower` pivot,
anchor and draw order) is still a hypothesis.
