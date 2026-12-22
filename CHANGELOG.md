# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.6.0] - 2026-12-22

### Added

- **Debug options for hand-testing, off by default.** `play` (and `slice`) get four QA flags in a `debug` help group: `--debug-lives` (a death still plays but the lives count never drops, no game over), `--debug-helmet` and `--debug-spare` (every level start, the first load, each respawn and each sub-level entry, begins with the helmet / a spare helmet), and `--debug-weapons` (every weapon in the engine's table goes into the inventory and the first is selected; one function, `give_all_weapons`, so the weapon cards add theirs in one place). A run with any of them is marked: the window title ends in `[DEBUG: ...]`, `play` prints a `debug:` line on stderr, `slice` and `launcher --report` print `debug:` / `Debug:` lines. They are refused with `--authentic`, and `slice --input` (witness replay) refuses them. The launcher has a separate **Debug (for testing)** group with four checkboxes (modern profile only); the four launcher keys are written only when on, so default settings and old configs are unchanged. Not in the README: these are developer tools (see `docs/usage.md`).
- **The tree push pose and the landing shake (`file-formats.md` §2.46.d, FL97).** A hero leaning on an upright tree now shows the `PUSH` clip (14 poses, four ticks each) and plays sound `0x25` every 32nd tick of the clock. When a falling tree lands for the first time the world view shakes vertically for about 40 ticks (+A, +A, −B, −B px, shrinking as the counter runs down); the HUD, the text boxes and the camera's own easing are not shaken. The random stream behind the shake is the engine's, not the original's [H].
- Launcher: a **Start at** list chooses the level the game starts at (read from your `LOMAX.EXE`; later sections are marked "not modelled yet"), and `launcher --report` prints a `Start:` line. It is the same choice as `play --section N --sublevel M`.
- **The `Exit` advances 0.0 -> 0.1 -> 0.2 (S0-02, §2.38).** `play` now starts at section 0 sub-level 0 from `LOMAX.EXE`'s table (falling back to the old default when the table cannot be read) and an `Exit` runs the original's 94-tick exit run (hero runs right on its own, hurts ignored, 64-tick dissolve out), swaps in the next sub-level and enters it by the walk-in from x = -100 (`LET'S GO!` at walk-in tick 10, trapdoor hidden). Lives, coins, freed lemmings, bonus flag, helmets and the weapon selection/counts carry across (`engine/sequence.py`); the music exit fade starts when the original's counter does (first byte 0 at CD-Volume 100) and the new cue starts at full volume. The `Exit` no longer requests the `LEVELEND` jingle (it was never the original's); the End-of-demo dialog appears only after the last sub-level.
- **`Mega platform` and the hero standing on, being carried by and jumping off an object (`file-formats.md` §2.39, S0-05).** Sub-levels 0.1 and 0.2 now have their four platforms: the sine-table lift (read at run time from your own `LOMAX.EXE`), the sinking platform and the `PART` column, drawn behind the hero. The shared foundation (`engine/platforms.py`) is a one-way top surface that carries the rider's x, never pushes him or bumps his head, and hands no velocity on to a jump or a walk-off; later object families plug into it. Level 0.0 and `--authentic` output are unchanged; the wake phase, the missing pause gate and the slope term are marked `[H]` in the `megas:` report.
- **`Loose tree` and `Falling tree` (`file-formats.md` §2.40.d–e, S0-07).** The thirteen loose boughs and four falling trees of sub-levels 0.1 and 0.2 now behave and are drawn: a bough sags under the hero (10 units per pixel of distance from its hinge, creak sound, springs back when he leaves) and carries him toward its tip; an upright trunk is a solid wall the hero can lean on (each pushing tick tilts it, the lean is kept), after fifty pushing ticks it falls, lands with its sound and becomes a ramp or a bridge, and stays fallen through a death or a respawn. Both trees are drawn from their `TREE` sprite, every layer through its own palette slot, turned by the swing or the lean angle. Level 0.0 and `--authentic` output are unchanged; the `trees:` block of the slice report names what is guessed: the rotation pivot (the placement point) and sign (positive = counter-clockwise on screen), the wake phase, that the camera shake after a landing is only counted (the effect is not drawn), and that the `PUSH` pose is not modelled.
- **`Seesaw tree` (`file-formats.md` §2.40.f, S0-08).** The six seesaw planks of sub-level 0.2 now tilt and are drawn: a plank carries the hero and tips toward the end he stands on (speed four times his distance from the pivot, ramped two units per tick, no restoring when he stands at the pivot), pushes him down the slope, lets him go for nine ticks out of ten once it is tilted past ±80, and rocks by itself between ±2300 with a creak every 117 ticks when nobody is on it. It is drawn from its `TREE` sprite, every layer through its own palette slot, turned by the tilt. Level 0.0 and `--authentic` output are unchanged; the `seesaws:` block of the slice report names what is guessed: the rotation pivot (the placement point), sign (positive = counter-clockwise on screen) and sampling, the wake phase, and what the hero does when the plank drops him (left to the hero hook, Q93 d).
- **`Finish` lift of 0.2 and the section end (`file-formats.md` §2.38.e, S0-10 part 1).** Standing under the lift at the end of 0.2 with Up held now launches the hero into the open trapdoor (vy −4.0, keys locked, hurts ignored, rising with a net −0.0625 px/tick² while the lift pulls him onto its x and his rows above the lift line are cut); once his feet are more than 50 px above the lift the `LEVELEND` jingle plays and the banner of kind 4 (`FUNF`, at the middle of the view at any width) shows for 120 ticks, then the picture dissolves for 64 ticks and the run ends (`result: level complete`, then the End-of-demo dialog in `play`) — the section ends even if the table lists a further sub-level, the CD is ducked by the jingle and stopped at the end, and the Exit's music fade is not used. The slice report gets a `finish:` block naming what is guessed (the wake window, the lift's pose phase and bob, the launch tick's x velocity, the banner's first update, the black fill colour after the dissolve: it is `[H]` (the fill colour `0x469FB8` was not read, Q91 (c)); it is held until the run is closed); the sparkle column, the bonus look and the `BONUS` level are not modelled. Level 0.0 and `--authentic` output are unchanged.
- **`Water` (`file-formats.md` §2.41, S0-10b).** Sub-level 0.2's water level now exists: a hero who falls to 32 px below the surface (669 in 0.2) is captured — control is taken, not health — and has a 120-tick breath (a landing refills it); a held Jump bounces him out once (vy −4.0, sound `HUP`), at breath 0 the keys stay locked and he sinks until the pit rule takes the life. Coins, pot items, lids and freed lemmings splash on crossing the surface and are slowed to 0.5 px/tick once 32 px under it; the hero's splashes, bubbles and the breath and drowning sounds follow §2.41.f/h. The surface is drawn as four layers across the whole view, wide views included (`WAV1` and `BACK` behind the tiles, `WAV2` and `WAV3` in front of the hero, each pose layer through its own palette slot), with the hero's `DROW` clip when the install has it; a platform moving down no longer carries a swimming hero. Level 0.0 and `--authentic` output are unchanged; the `water:` block of the slice report names what is guessed: the blend of `WAV3` is the software checkerboard (the 138/255 alpha is not built, Q94 a), the bubble random stream and seed, the child timing, the `DROW` pose step, and that the drowning death is the engine's existing pit rule (300 px below the view top, §2.10.d) rather than the doc's water branch at 270, so it comes 48 ticks later than the stub trace of §2.41.f. `Vissekop`, `SPL4`, `BUB ` and the second crest pair are not built.
- **The swimming fish of 0.2 (`Vissekop`).** The five fish of the pit-and-water section are now alive: each floats at the water surface, bobbing 694–700, and when the hero lands on it, it sinks 12 px, swims 101 px (left or right as the placement says) while it slows down, then dives for good, trailing bubbles and splashes (`BUB `, `SPL4`, `BUBL`) and a bounce sound at the start. It is a one-way platform like the Mega platform, **not an enemy**: no damage, no hit, no drop, the helmet flies through it, and it reacts only once until it is despawned and re-born. It reads the water surface of the level, runs through the shared platform claim (the hero is carried), draws every layer of every pose of its clip, mirrored when placed so, and the slice report gets a `vissekop:` block. The census lists `Vissekop` as modelled (0.2 now misses only `Foreground`). Levels without a `Vissekop` are unchanged.
- **Foreground sign and the playfield `Parallax` layers.** The `Foreground` placements of 0.1 and 0.2 now draw their first clip's pose 0 (depth 147, after the tiles, before the hero), and the playfield `Parallax` placements are drawn in front of the hero, each resolved by its own record index: 0.0 gains the beanstalk strip in the camera x ranges [0,51], [615,905], [1468,1758], [2322,2611] (same with `--authentic`); 0.1 gains the beanstalk and two blended (stipple) light shafts near the Exit. The census counts 0.2 as fully modelled and 0.1 as missing only `Ballon`.

  **`Ballon`, the bombing balloon of 0.1.** An invisible spawner (one per `Ball` placement, awake while the camera x is in [3220, 4220]) makes a balloon every 140 ticks at the left edge of the view; it chases the hero 80 px above his box's middle while it grows, drops one bomb, then climbs away to the upper right growing to twice the size and is released. The bomb falls (gravity 0.125), explodes on the first floor it reaches and the explosion (`Explosions` `ZWEI`) hurts the hero for 10 ticks even while spinning (death without the helmet, helmet lost with immunity 180 and knockback with it), defeats every enemy in its box, shakes the camera and throws eight harmless debris. The balloon is drawn scaled and passes from behind the playfield tiles, through the playfield layer, to in front of the hero. The census counts 0.1 as fully modelled. The scale pivot, the entity order, the debris motion and the blend path are [H].
- **The weapon select screen ("wheel").** `Tab` (both key layouts) on the ground opens a ring of the six weapon icons around the hero (30 ticks), Left/Right turn it one entry per 15 ticks (Left +1, Right −1, wrapping), `Tab` again closes it (28 ticks); there is no confirm. While it is open the world, the hero's input and the camera are frozen (only the HUD, the wheel and the hero's `WAHL` pose run); the front icon is opaque and animated, the others are blended; sounds `ICONIN`/`ICONSLCT`/`ICONOUT` play. The ring is world-space around the hero, so it looks the same at any view width. The hero's `WAHL` clip is drawn per pose with all its layers. The weapon key and the weapons' use are not built; the world-kind-5 music pause is not done.
- **Weapon pots.** A pot with `p1` 2..7 now releases the weapon icon: it flies out, falls, latches into a hover over the floor and trails sparkles (a wider scatter once it hovers). Touching it sets (not adds) that weapon's count to its pickup amount and plays the pickup sound, then the icon disappears; level 0.2's pot gives `ZWEI` (selection 4) 5 charges and does not change the selected weapon. The HUD weapon element shows pose 0 stippled when the selected weapon's count is 0. The weapons' use is not built.
- **Weapon selection 4 (`BUI1`): the key, the use and the hero's clip.** `Q` (both key layouts) uses the selected weapon on a new press; selection 4 with a non-zero count spends a charge, plays sound `0x31`, hops the hero when grounded (ducking included, no helmet needed) and plays the hero's one-shot `BUI1` clip above the hurt, spin, air and ground clips. A press is refused while the clip runs.

  **The bubble.** At the clip's `0x480` position the use makes a bubble platform 25 px in front of the hero and 20 px above his feet: a one-way, tilted surface that bobs for 600 ticks, then falls and pops on the first floor within 7 px (sound `0x36`, three debris pieces). It freezes with the pause and the wheel, splashes and slows in water, and is freed on respawn or `Exit`; the weapon count persists.

### Changed

- **Launcher says which rule found the game folder.** The detection report (`launcher --report` and the window) now ends the `Install:` line with how the folder was found: the saved setting, `$LOMAX_GAME_DIR`, one of the usual places, `--game-dir`, or chosen in the window, or that nothing usable was found. The order of the search and its result are unchanged. `docs/usage.md` and the README now list every place it looks.

### Fixed

- **The Linux bundle no longer crashes in `play` on a real X11 display.** The 0.5.0 bundle ships SDL 2.0.20, whose OpenGL renderer segfaults inside `SDL_SetTextureScaleMode`; `play` now sets the texture filter only through the creation-time `SDL_RENDER_SCALE_QUALITY` hint (identical pixels on SDL 2.0.20 and 2.32). CI now also smoke-tests the built bundle under a real X server (`xvfb-run`) with a new hidden `window-selftest` command and `play` runs (`--filter sharp`, `--scale 3 --scanlines`, `--widescreen`, `--fullscreen`), not only on SDL's dummy video driver.
- **Falling into a pit now plays the death burst before the screen goes black.** The hero used to lose the life and respawn at once (black-out started on the next frame, no `OHNO` hop, no burst). A pit death now runs the same sequence as an enemy death (§2.22): the hop with vy −6.0, the `PLOP` burst and confetti with the life loss 50 ticks after the fall, and the respawn with its black-out after 214 ticks. Enemy deaths are byte-identical; the respawn point, lives and carry rules are unchanged. The fall's trigger point is still the engine's plane-bottom rule, not the original's 60 px below the view (open, `docs/file-formats.md` §2.22.b item 7).
- **Falling into a pit now behaves as in the original.** The death starts when the hero's feet are more than 60 px below the bottom of the view (in practice 61–66 px below the bottom of the level, and only once he is no longer rising), not the moment he reaches the bottom edge, so the hop and the burst play lower and in a still view. The screen then dissolves to black 100 ticks after the burst for 64 ticks (the same fade the Exit uses; which colour the original dissolves to is still a guess) and the level rebuilds when it ends, 163 ticks after the burst. Respawn point, lives, carried items and the Revive checkpoint are unchanged; enemy deaths are byte-identical to before. No recording of a pit death exists, so the trigger and camera are derived from the code (`docs/file-formats.md` §2.10.d, §2.22.b).
- **The game no longer plays too fast after a level transition.** `play` and `slice --window` paced themselves against an absolute schedule (`start + frames / 60`), so one long frame — the level rebuild when the Exit swaps to the next level, a window drag, a pause in a debugger — left them far behind and every following frame skipped its sleep until the lost time was "caught up". The pacer (`lomax_modern/pacing.py`) now drops any lag beyond two ticks and resumes at exactly 60 Hz from the moment the stall ends. The simulation and the frames it produces are unchanged. Not checked on a real display or sound device.
- **Right-hand vine boughs are now mirrored.** Vine boughs that point right (the `Loose tree` placements with flag bit 0 set, as in 0.1, 0.2 and 1.0) are drawn mirrored like the original: the record's `TREE` keyframe carries the layer mirror flag `0x08`, which the loader ignored, so they looked like copies of the left boughs. Keyframe flags `0x08`/`0x10` now mirror a placement pose layer in place (trees, Mega platforms, static placements); levels without such a layer render unchanged.
- **The hero can use a jumppad again while invulnerable after a hit.** The pad ignored the hero for the whole hurt window (`hurt_timer != 0`), so the blinking phase after the knockback, in which input is live again (§2.27.a), could not stand on or launch from a spring. Only the knockback phase (`hurt_timer > 0`, no control) is still held off; damage and invulnerability rules are unchanged.
- **The music no longer dies when you fall into a pit.** The black-out after a pit death reused the level-exit fade, so on 0.0 (whose track fades on exit) the music faded out and stayed silent after the respawn. A lost life now neither stops nor fades the music, as in the original (`docs/file-formats.md` §2.34). A death before the `Revive` on 0.1 and 0.2 respawns the hero standing at that sub-level's `Start`; the reported hang did not reproduce headless and the behaviour is now pinned by tests.
- `play`/`slice --section 0 --sublevel 1|2` (a direct start of a later sub-level) now enters like the arrival by an `Exit` (the walk-in from x = -100, the 100-row floor probe) instead of the trapdoor entry: the respawn point after a death before any Revive is the Start's real floor, not the mid-air `(x, Start y - 40)` fallback (FIX-Y, §2.38.c, Q91 (i)). The 0.0 start and the Exit hand-over are unchanged.
- **Water is see-through again: no more "square" (checkerboard) effect.** The water body (`WAV3`) was drawn as a checkerboard of opaque pixels and then painted *over* the wave crest. The original blends the body with a real alpha — `out = (src × 138 + dst × 117) / 255` per colour channel over whatever is already drawn (backdrop and playfield), repacked to 565 — and draws the crest *over* the body (`BACK` then `WAV1`, `WAV3` then `WAV2`) (`docs/file-formats.md` §2.47.a, Q102 A; fitted on the retail screenshot at 7.1/255 mean error against 25.0 for the stipple). New `Framebuffer.blit_sprite_alpha` / `mix565` in `renderer.py`; the stipple function stays only for the parallax foreground layers. Levels without water are unchanged. The HUD's wheel icons are not touched.
- **A hero that jumps while moving along a slope no longer starts the jump inside it, and short hops up the long log of 0.2 no longer fall through.** In the first ticks of a jump (the 5-tick moving and 10-tick straight lockout) the engine froze the hero's height while he kept moving sideways, so a jump along a slope began up to 15 px inside it and a short hop never got out. Now, as in the original (`docs/file-formats.md` §2.47.c, Q102), the hero follows the floor during all but the last lockout tick and the uphill steep-entry refusal (§2.46.c) also runs there, so a running jump at the foot of a steep ramp stops at its edge. On the real log of 0.2 a moving jump now measures 0, 0, 0, 0, 3, 1, 0 px deep (was 3, 6, 9, 12, 15, 13) and a hop released from tick 6 lands on it. Hops released in the first 5 ticks still sink, as the document says the original's do (a 3 px airborne tick). Jumps with no floor within 18 px (ledges, platforms) keep the old frozen height; runs without a slope are unchanged.
- **The hero's push pose is no longer interrupted while pushing a tree.** Pushing a tree showed only the first two of the 14 `PUSH` poses and dropped to the standing/walking pose every ten ticks. Now, as in the original (`docs/file-formats.md` §2.47.d, Q102 c), the pose is held by a pointer that is cleared only when the hero's speed is 0 and the tree is not moving, so the whole 14-pose clip plays until the tree starts to fall (on 0.2's real trees: 54 `PUSH` ticks, poses 0–13). The engine's stand-in for the tree's speed, a hero turning away, and the engine's own first-contact tick are hypotheses, named in the document. Runs without a tree push are unchanged.
- **The faded weapon icons no longer show a checker.** The five inactive icons of the weapon wheel (Tab) and the HUD weapon icon at count 0 now use the original's real alpha blend (160/255 over what is drawn, fitted on a retail screenshot) instead of a stipple; the front icon is still opaque and animated.
- The `Finish` lift no longer scrolls the camera vertically during the rise: the original's hero state bit `0x40`, set by the launch, skips the vertical camera step (FL106, docs §2.50.c); x still follows.
- Drowning now ends as in the original: the life is lost 172 ticks after the splash and the level
  restarts 63 ticks later, with the hero still sinking in the drowning pose. No "oh no", hop, burst or
  confetti any more (FL107, §2.50.a).
- A thief thrown into the water now splashes and then sinks slowly, as in the original: below 32 px
  under the surface it drops at exactly 0.5 px/tick with no sideways speed. The `Finish` lift also
  rains its column of small blue sparkles (`STE1`-`STE4`) into the box from the first frame (FL108,
  §2.50.b/c).
- A bouncing coin no longer climbs a slope: on a steep (45°) cell an uphill sideways speed is turned downhill at the same speed, as in the original; shallow and flat cells never turn it, and a coin with no sideways speed bounces in place (FL109, §2.51.d).
- A hero who lands on a steep (45°) cell while moving uphill or standing still now slides downhill at once, as in the original (his sideways speed becomes 1/65536 downhill), instead of carrying the jump up the slope; landing while moving downhill, or on a shallow or flat cell, is unchanged (FL110, §2.51.b).
- The extra-life bubble that rises from an opened pot no longer blinks. The `UP` item is four poses of two layers (tail piece and bubble) stepped at its own rate 39, not eight one-layer poses stepped at the helmet's rate 122, so the bubble was drawn on only 28 of 61 ticks; it is now drawn on every one (`docs/file-formats.md` §2.52.c, FL111/FL112). The helmet item, the weapon icons and the sparkle trail are unchanged (frame digests identical on 0.2).
- Bomber balloon (FL113, §2.52): the bomb the pilot holds in his hand (BALL keyframe 3, flags 0x81) is drawn until the drop and no longer after it; the hand, the basket and the envelope stay, and the falling bomb child takes its place.
- **Hanging on a vine now plays the original's idle: a 32-pose pendulum with a blink, not a 7-frame loop.** The engine looked the hang art up one sprite per distinct step (`pose mod 7`), so `CLI3` looped a 28-tick sway and `CLI4` (the settle after the grab) played 3, 1, 2. Both clips are now looked up per pose as in the executable (§2.46.e): `CLI4` plays steps 3, 2, 1 for 12 ticks, then `CLI3` sways 4 → 7, holds, sways down to 1, holds, and back (128 ticks, 4 ticks a pose) with the blink at poses 7, 22 and 25. Only `CLI3` and `CLI4` change, so no other level's idle animation differs; `STA1`, `STA2`, `WAHL`, `THR1`–`THR3` and `OHNO` have the same flattening but no pose list is recorded yet, so they stay as they were.
- **A thrown helmet that hits something now returns instead of flying through it.** The plain helmet marks every target it overlaps on its first hit — an enemy, a hanging moneybag, a pot, a thief, whether or not the target reacts — then turns into the `ZWEI` helmet (vx 0, vy −3.0, no rising stage), is never tested again and flies back to the hero, who catches it as usual (§2.46.a/b). Only weapon selection 5, the flame helmet (`DREI`), keeps its clip and pierces every target on its way; selection 5 cannot be reached in section 0 (the weapon wheel does not exist yet), so it is only thrown when `weapon_select` is 5, and its ammo use is not modelled. A helmet that hits nothing flies exactly as before. What a marked target does is unchanged: the engine's existing kill, drop and knock rules. The original's `PLO2` puff at the hit is not drawn.
- **The hero can no longer walk or run up a steep slope from its foot.** An uphill step from a non-steep cell onto a steep (`0xF0`) cell is now refused as in the original (§2.46.c, `0x410F63`–`0x411139`): x is put back on the foot side of the 16-px boundary and `vx` is zeroed, whatever key or speed. Before, a run-up carried the hero up the whole slope (measured 51 px past the foot running, 32 walking). Walking down, jumping onto a slope, landing on it, standing on it and an airborne spin are unaffected, as is a hero riding a platform (that branch of the original is not modelled, [H]). Levels and paths without steep cells play byte-identically. No original recording of a steep slope exists, so the rule is read from the executable, not seen.
- **Placed objects are now looked up the way the level file points at them.** A placement's sprite comes from the `NMY` record its type index names, not from the first record that happens to share its name (`Parallax`, `Ufos` and `Loose tree` each have several), its pose is the run of layers closed by the `0x80` flag rather than "every keyframe with the first step", and `Level.palette` is the playfield plane's own palette instead of plane 0's. Sub-levels 0.0, 0.1 and 0.2 render byte-identically to before (the old lookups happened to agree for every object the engine draws today); the change keeps the next sub-levels from inheriting a level-1-shaped assumption. A new real-game census test pins the drawn / hidden-by-design / missing split of 0.0, 0.1 and 0.2 against `docs/research/data/first-world-census.csv`: the missing names are exactly the objects section 0 does not model yet.

### Removed

- **Removed the unreleased `play --fps` option and the launcher *Frame rate* control.** The 120 fps feature (render interpolation, cost guard, `fps` launcher key, `Frame rate:` report line) was reverted at the maintainer's request; it was never in a release, and `play` is back to its single 60 fps path with byte-identical default and `--authentic` frames. An `fps` key left in a launcher config by a development build is ignored and never written back. The study `docs/roadmap/54-high-refresh-120fps.md` stays, marked not shipped.

### Documentation

- **Research: three section-0 playtest differences read from `LOMAX.EXE` and the maintainer's recordings (FL103, §2.50, Q103).** `docs/file-formats.md` §2.50 pins (no game bytes in the repository) that a drowned hero dies through the water branch of the pit test (threshold 270, `0x41011A`) — no `OHNO`, hop, burst or confetti; the life is lost at capture + 172, the 63-tick black-out runs while the hero keeps sinking in `DROW`, and the level restarts at capture + 235 (the engine's dry pit rule gives capture + 432); that the `Thief` carries `0x80000` and so splashes and then sinks at exactly 0.5 px/tick below the surface + 32 (the engine does not put it in the water pass); and that the "Exit box" of the recordings is the 0.2 `Finish` lift, whose launch sets hero state `0x40` and so freezes the camera's vertical step for the rise, and which rains a sparkle column (`STE1`–`STE4`, every 4th tick, life 40–56 updates). It also closes Q91 (a) (the `Exit` run's camera follows the hero within `[0, plane + 0x30]`), corrects §2.12.b, §2.22.d, §2.38.b/e, §2.41.f/k and the S0-10b note, and lists four builder cards. No engine change.
- **Research: two playtest differences read from `LOMAX.EXE` and the maintainer's recordings (FL104, §2.51, Q104).** `docs/file-formats.md` §2.51 pins (no game bytes in the repository) that a bouncing coin reflects an uphill `vx` downhill on steep cells only (`0x42C93B`–`0x42C96A`; the engine has no such rule, so coins roll uphill for ever), and that the hero's "keeps moving up after the jump" is the steep touchdown (`0x410E53`–`0x410E94`): landing on a steep cell while moving uphill or standing replaces `vx` by 1/65536 downhill, whereas the engine keeps the jump's momentum and climbs the run for ≈ 55 px more; steep cells are never a wall or a ceiling for the hero. It corrects §2.46.c, §2.9.b and §2.16.e in place and lists two builder cards (COIN-DOWNHILL, STEEP-TOUCHDOWN) with [derived] known answers (runtime unconfirmed). No engine change.
- **Research: the bomber balloon's held bomb and the pot's blinking `UP` bubble (FL111, §2.52, Q105).** `docs/file-formats.md` §2.52 pins (no game bytes in the repository) that a `Ballon` keeps one clip and one pose for its whole life: the "sprite change" at the drop is its bomb-in-the-basket layer (keyframe flag `0x81`) being skipped once the drop sets bit `0x2` of its `+0x70` (`0x4299DC`), while the engine draws every layer for ever; and that the pot's `UP` item is four poses of two layers at rate 39, which the engine splits into eight single-layer poses stepped at the helmet's rate 122, so the bubble is drawn on 28 of the first 61 ticks. It identifies the maintainer's recordings (the `Lomax+` window is the original), corrects §2.42 and §2.37 in place and lists two builder cards. No engine change.
- **Study: automatic upscaling of the game's art.** `docs/roadmap/52-asset-upscaling-study.md` compares EPX/MMPX, de-dithering, Lanczos/bicubic and Real-ESRGAN on the real install (measured: edge smoothness, colour closure, dither, seams, halos, cost), designs a local per-user asset-pack cache and lists the builder cards; open question Q99. Docs only: no engine change, no dependency; the example images are outside Git.
- **Study: 120 fps and high-refresh displays for `play`.** `docs/roadmap/54-high-refresh-120fps.md` measures how `play` handles time today (a 60 Hz sleep-paced loop, no vsync), why simulating at 120 Hz is rejected (a half-step run of the hero diverges from the original) and why render interpolation at N = 2 is feasible (a 120 fps tick costs 62–77 % of the 60 Hz budget on the 1-CPU sandbox; 180/240 fps do not fit), and designs `play --fps {60,120,auto}`, the launcher key and three builder cards; open question Q100 asks the maintainer for one `--perf` measurement. Docs only: no engine change, no flag, no dependency; the example clips are outside Git.
- **The original's pit death is pinned down (FL92, docs only).** It fires when the hero's feet are more than 300 px below the camera's top (240 px view + 60) and the hero is not rising. The camera stays pinned on its bottom clamp during the whole fall, so that is 61–66 px below the plane's bottom edge, not at it, and "view bottom" and "plane bottom" are the same line. The burst is on screen about 160 px below the view top, the black-out starts 100 ticks after the burst and the level rebuilds 163 ticks after it. `docs/file-formats.md` §2.10.d and §2.22.b/d/g and Q45 are updated in place; the engine is unchanged (builder list in the PR).
- **Spec: four playtest differences.** `docs/file-formats.md` §2.46 (Q101) pins, from `LOMAX.EXE` and the playtest recordings, why the engine differs from the original: the plain helmet **bounces back** off the first target it marks (`ZWEI`, vy −3.0, no rising stage) and only the flame helmet pierces; the hero is **refused an uphill step onto a steep cell** (`0x410F63`, previously untraced: x snapped to the cell boundary, `vx` 0); a tree push plays `PUSH` with sound `0x25` and the tree's landing shakes the camera **vertically** for 36–39 ticks (HUD unmoved); the vine hang idle is `CLI3`'s 128-tick pendulum, which the engine's one-sprite-per-step clip table flattens to a 7-frame loop. Known-answer tables, five ready builder cards, corrections to §2.9/§2.11.f/§2.26 and Q43/Q74. Docs only; no game bytes.
- **Spec: three more playtest differences.** `docs/file-formats.md` §2.47 (Q102) pins, from `LOMAX.EXE`, the retail water screenshot and synthetic slope grids: the original draws the water body as a **real alpha blend** (vertex alpha `0x8A`, `SRCALPHA`/`INVSRCALPHA`, `out = (src*138 + dst*117)/255`) with the crest **over** the body, not the engine's stipple (the "square effect"); a jump launched while moving along a slope **follows the floor and refuses a steep entry** for the first N-1 lockout ticks where the engine freezes y, which is how the hero ends up in or through the slope; and the tree-push pose is held by a sticky pointer (`0x59F1FC`) cleared only when `vx` = 0 and the pushed object stands still. Known answers, three builder cards (FL100-FL102), corrections to §2.41.g, §2.46.c/d and Q94/Q101. Docs only; no game bytes.
- **Milestone "Section 0 fully finished".** `docs/roadmap/53-section-0-milestone.md`: the three sub-levels of section 0, the 37 unmodelled placements in 9 names from the census, the acceptance list, the 14-card chain (S0-01 … S0-14) with reserved `file-formats.md` sections §2.38–§2.42 and Q91–Q95, pacing per weekly window, risks and the maintainer decisions with defaults; `10-milestones.md` points at it. Docs only.
- **Milestone "Section 0 fully finished", revision 1.** `docs/roadmap/53-section-0-milestone.md`: the weapon select screen and the weapons section 0 uses are now in the milestone (maintainer's answer to Q3). Measured: section 0 has one weapon pot (0.2, `p1` = 3, selection 1 = glide/high jump); six cards S0-15 … S0-20 are added (three specs reserving §2.43–§2.45 and Q96–Q98, three builders), acceptance A13–A17, pacing and risks updated. Docs only.
- **Sub-level sequencing, walk-in, `Finish` lift, carry-over and music at transitions (§2.38, Q91).** `file-formats.md` §2.38 pins, from the original's instructions, the `Exit` → next sub-level path (30 ticks of forced running, 64-tick dissolve, rebuild, walk-in from x = −100 with no trapdoor drop), the `Finish` lift of 0.2 (launch, 50-px rise, banner kind 4, story section + 1, what replaces the selector), what carries across an `Exit`, a death, a continue and a new game (including the weapon selection and counts), and the music at each transition, with known answers and a builder list for S0-02/S0-10. Corrects §2.10.b, §2.20.c/e/g, §2.21, §2.31, §2.34.f and `music.md` where they disagreed (the walk-in is read, not a guess; an `Exit` plays no jingle; the first fade tick is silent). Docs only.
- **Spec: the `Mega platform` and the hero standing on, riding, walking off and jumping off an object (`file-formats.md` §2.39, Q92).** Read from `LOMAX.EXE` (and run under an emulator for the handler and the shared platform routine): one shared top-surface claim `0x413510` serves 19 object types, carries the hero's x before his tick, never pushes him or bumps his head; the `Mega platform` follows a sine-table path or sinks while ridden; four section-0 placements decoded, known answers for a synthetic test, and a one-card builder list (S0-05). Corrections: `0x4145D0` is an entity-wall test, not a platform test (Q87 b), and the hero's ground-follow tolerance is the 18-px branch (§2.9.b). Docs only: no engine change, no game bytes.
- **Spec: the three trees (`Loose tree`, `Falling tree`, `Seesaw tree`) and the solid box they share with the hero.** `docs/file-formats.md` §2.40 pins, from `LOMAX.EXE` read as disassembly and run under an x86 emulator with a synthetic hero (no game bytes in the repository), for each tree: init and clips, boxes, states and the numbers that drive them (the loose bough's sag and release, the falling tree's 50-tick push and fall to `p0·100` with the persistent "fallen" bit, camera shake and sounds, the seesaw's position-driven tilt, lockout and idle rock), what each does to a hero, the wake windows and the 23 placements of section 0, plus known-answer tables for synthetic tests and a two-card builder list (S0-07 loose + falling, S0-08 seesaw). It also reads the shared routines `0x4131C0`/`0x4136B0` and the hero's pushed-object resolution, names the first writers of the frozen-x sentinel and the camera shake, and corrects §2.39.d/k, §2.31.d and §2.11.f. Open question Q93. Docs only: no engine change.
- **Spec: `Water` and `Vissekop`.** `docs/file-formats.md` §2.41 pins the two handlers by emulating the real code (no game bytes in the repository): `Water` is the sub-level's water level — it publishes the surface, draws a three-layer overlay (one translucent layer in front of the hero), splashes floating entities and **captures the hero 32 px below the surface** (120-tick breath, input locked, one jump out, then he sinks to the existing pit rule); `Vissekop` is **not an enemy** but a one-shot swimming platform (sinks 12 px, swims 101 px, dives). Known-answer tables, the two builder lists (S0-10 `Water` + the `Finish` lift, S0-11 `Vissekop`), corrections to §2.10.d and §2.17.f, and open question Q94. Docs only.
- **Spec: `Ballon`, the `Foreground` fallback and the playfield `Parallax`.** `docs/file-formats.md` §2.42 pins the three by reading and emulating the real handlers (no game bytes in the repository): `Ballon` is a hidden spawner of a balloon that chases the hero, drops one bomb and leaves — the only thing that touches the hero is the bomb's explosion (a hazard for 10 ticks, also marks enemies and shakes the camera); `Foreground` is the unknown-name fallback, a static sign drawn behind the hero with no behaviour; the playfield `Parallax` **is drawn by the original** (foreground beanstalk strips in front of the hero, two blended light shafts at the end of 0.1), so **0.0's look will change in S0-13 because the original differs**. Known-answer table, the S0-13 builder list, corrections to §2.11.c and the census, and open question Q95. Docs only.
- **Section 0 verification slice.** A hand-play checklist for the maintainer (`docs/section-0-playtest.md`, one line per acceptance item per sub-level), a "what plays on the main branch" section in the README, roadmap 53 §13 (per acceptance item: proven by test, not proven, or maintainer check), corrected census rows for `Exit`, `Music` and the 0.2 weapon pot, an honest status note on Q91–Q95 and `file-formats.md` §2.48 (stale "not modelled" notes). New realgame tests: a 900-tick smoke run per sub-level, an explicit `missing == 0` census check, and the 0.0 → 0.1 → 0.2 → `Finish` chain with the hero teleported to each stage. Nothing here claims a level can be won by an input script: the solver finds no route.
- **Spec: the weapon select screen (the wheel).** `docs/file-formats.md` §2.43 pins the wheel by reading and by running the real create/update/draw handlers under emulation (no game bytes in the repository): a ring of the six `Icons` clips around the hero (radius 39 px, 30 ticks to open, one entry per 15 ticks), opened and closed by `Select`, with **no confirm or cancel, no counts and no greyed entries**; the **whole game is frozen while it is open** (only the HUD and the wheel update; the camera and the hero's tick stop); sounds `0x17` / `0x41` / `0x18`; the selection persists as a global. Known-answer table (checked tick by tick against the real handlers), a what-the-engine-has/lacks table, the S0-18 builder list, corrections to §2.12.c/§2.12.d/§2.14.f/§2.28.a (Left is `0x8000` = +1; the `0xA0` is a blend, not a grey) and open question Q96. Docs only.
- **Spec: weapon pickups from pots and the weapon HUD.** `docs/file-formats.md` §2.44 pins, by reading `LOMAX.EXE` and by running the real create/update/draw/emitter/touch/HUD handlers under emulation (no game bytes in the repository), which weapon a pot's `p1` grants — **`p1` 2…7 grant selections 3, 4, 5, 0, 1, 2 (the counter table is the count list rotated by three), so 0.2's only weapon pot (`p1` = 3) grants selection 4 (`ZWEI`/`BUI1`), not the glide** — the ammo (10, 5, 10, 5, 5, 5, a **set**, never added), no auto-select, the icon's flight (vy −5.5, vx ±1.25, gravity 0.1875, no collision), the hover latch and ±0.25 px bob, the inclusive (−5, −5, 4, 4) touch from update 41, sound `0x40`, the sparkle emitter, the weapon HUD for every count and selection, and what persists over death, `Exit`, continue and game over. Known-answer tables (a model matches the real handlers on 17 388 ticks, 8 mutations caught), the S0-19 builder list, corrections to §2.12.d/§2.14.f/§2.25/§2.37/§2.43.n and roadmaps 50/53 (the milestone's "selection 1" was wrong), the Select key decision (Tab) and open question Q97. Docs only.
- **Spec: weapon selection 4 (`BUI1`), the bubble platform.** `docs/file-formats.md` §2.45 pins, by reading `LOMAX.EXE` and by running the real spawner, update, platform claim, landing probe, debris and clip handlers under emulation (no game bytes in the repository), what 0.2's weapon pot gives the hero to *use*: the gate (weapon key newly pressed, selection 4, count ≠ 0, state without `0x188100` — **no helmet needed**, ducking allowed), the charge (spent at once, never refunded, 5 presses), the −4.0 hop and its arc, the hero's `BUI1` clip (6 poses, rate 64, above hurt/SPIN/air/ground) and its layers, the finish at U+24 and the **U+25 press that wastes a charge**, and the **bubble**: a `BUI2` one-way platform created at clip position `0x480` (25 px in front, 20 px above the feet) with a tilted surface `y − 2 + trunc(T[pose]·relx/150)`, a 600-update ±0.25 px/tick bob, then a fall until the landing probe pops it (sound `0x36`, three `BOOM` droplets). Known-answer tables (a model matches the real handlers on 7 508 ticks, 9 mutations caught), corrections to §2.9/§2.14.f/§2.41.e/§2.44.b, the S0-20 builder list with every existing test it changes, the retargeting of roadmap 53's S0-17/S0-20 from the glide, and open question Q98. Docs only.

## [0.5.0] - 2026-12-14

### Added

- FL83: a pot's `HELM` and `UP` carry the coin's `TAIL` sparkle emitter (§2.37.d): stepped before the item moves, drawn unclipped, left to fade in place on pickup; `coin trail:` report gains a `pot items N sparkles spawned` line; snapshots carry the trail (old saves load with a fresh one). Visual only. The spare helmet, weapon icon and 100th-coin `UP` have none.
- FL82: `docs/file-formats.md` §2.37 — which items carry the coin's `TAIL` sparkle emitter: a pot's `HELM`, `UP` and weapon icon do (same routines, mask 0), the dropped spare helmet does not (a static `STAR` overlay); builder list and known-answer tests for a pot-released helmet; `05-open-questions.md` Q90. Docs only.
- `Revive` checkpoints (FL81, §2.10.b, §2.31): the node bit is set per Revive on first touch (never during a death, survives rebuilds, in `Snapshot`), a touched checkpoint draws every ZWEI layer in place of every EINS layer (each with its own palette slot), and the slice report gains a `checkpoint:` line.
- Spare helmet (`S`): with a spare helmet (a second helmet picked up while one is worn) `S` drops it from the middle of the HUD frame as a falling helmet inside a star ring (camera + (view_w // 2, 40), vy +1.0, one shared-pool slot); touching it gives the helmet, or the spare again if one is worn. New `Input.spare` (held) and `S` binding in both layouts, in the controls line, README and `docs/usage.md`; a test that every `Input` field is reachable from each keymap. **Changed:** in the default layout `S` no longer ducks (Down arrow only), because the original uses `S` for the helmet; `--keys original` keeps its keys and gains `S` `slice --spare` gives the hero a spare for headless runs (§2.14.f, §2.28, FL79).
- Docs: README and `docs/usage.md` describe the resizable window, `F11` fullscreen, `--scale`, `--filter sharp`, `--scanlines`, `--widescreen` and the matching launcher settings (roadmap 51, F3).
- Launcher: `widescreen` (off/16:9/16:10), `fullscreen`, `filter` (nearest/sharp) and `scanlines` settings with GUI controls, passed to `play`; stored in the config only when set, and the report gains an `Output:` line. The authentic profile drops widescreen, sharp and scanlines (roadmap 51 §5, B6).
- `play --widescreen [16:9|16:10|N]`: widens the view to 426 / 384 / N px (320..512, multiple of 16); the window source size follows the view and re-fits when a narrow level caps it. A wider window pillarboxes and never shows more world. Off by default, `--authentic` rejects it, and `slice`/`window`/`present` stay at 320 and refuse the flag (roadmap 51, B5).
- A level narrower than the requested view gets a view as wide as its plane (`fit_view_w`), and the ambient bird/Ufo bands (entry, re-seed limit, bug band) follow `view_w`; identical at 320, no user-visible option yet (roadmap 51, B4).
- HUD parts carry a left / centre / right anchor (`+0`, `+(W-320)//2`, `+(W-320)`) and the positional-sound pan centre is `view_w // 2`; both are identical at 320, so nothing changes by default (roadmap 51, B3). The Lorock text box and the end dialog already centre on the view.
- `play --scanlines`: optional scanline overlay (one darkened row per source row) at integer window scales of 3x or more; off by default, refused with a stderr note at other scales, and `--authentic` rejects it (roadmap 51, S2).
- `play --filter sharp`: sharp-bilinear window scaling (integer prescale into a render target, then a linear pass) for non-integer fits; `nearest` stays the default and `--authentic` rejects `sharp` (roadmap 51, S1).
- `play` window is resizable and re-fits the integer scale when resized; `--scale auto|N|fit` (roadmap 51, F1). Default and `--authentic` frames are unchanged.
- `play --fullscreen` and F11 toggle desktop fullscreen; the default window shrinks to the display when the surface is larger (roadmap 51, F2). Default and `--authentic` frames are unchanged.

- **Changelog fragments (FL84).** Each PR adds one fragment file under `changelog.d/` (`<id>.<category>.md`) instead of editing `CHANGELOG.md`; `scripts/changelog_assemble.py` (`--check`, `--dry-run`, `--write`) folds the fragments into the new version section at release, so PRs no longer conflict on `CHANGELOG.md`.
- **Four more Lorock text box looks (FL85, §2.18).** `--textbox shadow|spaced|plain|large` on `play`, `window`, `slice` and `present` (`readable` stays the default, `--authentic` the original): `shadow` keeps the game's glyph tones with a 1 px drop shadow, `spaced` adds letter/line spacing and re-wraps the message, `plain` sets it in the project's own 5x7 font, `large` doubles the glyphs and falls back to `shadow` when it does not fit. `readable` flattens the glyph's tone ramp, so R/A, W/U and N/H differ in only 13, 10 and 6 pixels; the new looks keep the ramp (27 or more). No new art; `docs/file-formats.md` §2.18 has the numbers.

### Changed

- `GameState.view_w` (default 320) is plumbed through the camera, `render_tiles`, level entry and `run_slice`; behaviour at 320 is unchanged and pinned by a synthetic-level golden test (default and `--authentic`). No user-visible option yet (roadmap 51, B1).

- **Default Lorock text box look is now `shadow` (FL86).** It was `readable`; `--authentic` still gives `original`, and `--textbox readable|spaced|plain|large|original` still works on `play`, `window`, `slice` and `present`. In the launcher a config without a saved `textbox` now means `shadow` (the key is written only when changed); a saved `original` or `readable` keeps its meaning.

### Removed

- Launcher: the Scanlines checkbox and `scanlines` setting are removed (use `play --scanlines`); a `scanlines` key in an existing config is still accepted and ignored (FL80).

### Fixed

- The `PLOP` star of a defeated enemy (and of the hero's death) is whole: its two layers are one half-star sprite and the first keyframe carries the mirror flags `0x08`/`0x10`, which were ignored, so two identical half-stars ended in a hard vertical edge on their right. The flags are now applied in place (FIX-Q, §2.23.e).
- HUD spare helmet draws both layers of its `Display.HELM` pose (a run of two keyframes closed by flag 0x80) instead of only the top one.
- README and `docs/usage.md` `play` examples now pass `--section 0 --sublevel 0`; bare `play` starts VILLAGE, not the demo level.
- `launcher --report` says `SDL2 bundled` in a frozen build instead of `SDL2 no (bundled)`.

- The launcher's text box setting did nothing: `play` never received `--textbox`. The modern profile now passes the chosen look (`shadow`, `readable`, `spaced`, `plain` or `large`; the game's own box is the authentic profile, not a choice in the modern one) to `play`; `--authentic` passes none and keeps the original box. The launcher report has a `Text box:` line. A config with `"textbox": "original"` written by the earlier launcher (which wrote it for default settings and never applied it) now loads as the default `shadow`; other saved values keep their meaning.

## [0.5.0-rc.1] - 2026-12-12

### Added

- FL62: a PyInstaller bundle for Windows x64 and Linux x86_64 (`scripts/build_bundle.py`, `build/lomax-modern.spec`, `.github/workflows/build.yml`; see `docs/development.md`): `lomax-modern` plus `lomax-modern-launcher`, SDL2 and SDL2_mixer, licences and `THIRD_PARTY_NOTICES.txt`; SDL libraries are looked up in the bundle first (`_sdl_lib.py`); a windowed exe without a console no longer crashes on `print` and logs to `launcher.log` in the user state folder; the launcher decodes the game's output as UTF-8.
- FL63: `play` shows an end-of-demo dialog 2 s after the level is completed (any key closes the window); `--no-end-dialog` restores the old run-until-Esc behaviour.
- FL58 (§2.18): a readable wizard text box for the modern profile (dark panel, outlined off-white glyphs, 3 px more padding, 10 px line pitch), selected by `--textbox {original,readable}` on `play`, `window`, `slice` and `present`; `--authentic` keeps the original look. `slice` prints a `lorock: box ...` line.
- FL61: a tkinter launcher (`lomax-modern launcher`, `lomax-modern-launcher`, `python -m lomax_modern.launcher`) that finds the install, reports sound/music/SDL2, saves its settings under a new optional `launcher` key in the config file and starts `play` as a subprocess; `launcher --report` prints the detection report without a window. Running `lomax-modern` with no arguments opens it when a display and tkinter are available. Standard library only.
- FIX-N (§2.30.h f): regression guards for the `Thief` (tick-loop unit tests; opt-in real-L1 attack and draw tests). No logic regression was found since #148; no engine code changed.
- FL67: `docs/roadmap/51-widescreen-and-filters.md` — a study (docs only; nothing ships) of a true 16:9 `play` view and display filters: what depends on 320 px (wake windows, HUD, sound centre, ambient bands) measured on level 1 at 427 wide, why 426 rather than 427 is the 16:9 width, what `play` does today (no filter, fixed 1920×1080 window, no config), filter costs on the software renderer, the flag/config plan and a ~11-card builder list. Opens Q88.
- FL65: `docs/roadmap/50-first-world-estimate.md` — a census of the 14 sub-levels of the first world (sections 0–5, 920 placements, 48 object names, 33 new to the engine) against what the engine models, the cost of reworking it in cards, the throughput observed in the git log and the calendar in work-session days and weekly-limit windows; raw census in `docs/research/data/first-world-census.csv` (names and integers only); new question Q86.
- Research FL59 (docs only, §2.35, Q85): how the original chains `SPIN` under a held or mashed jump key — a launch zeroes only `0x59F164` (`0x410710`), the ground counter `0x498F70` survives the launch and lockout, a new air press re-arms it, a touchdown without an air-spin ends it; recording A is the engine and B the original; per-tick tables (tap, hold, mash, hold-release) and a builder list; corrects §2.14.c's "cancelled by a new jump launch".
- `play --perf` (per-second frame timings on stderr), `--perf-out FILE` / `--perf-seconds N` (a cProfile capture) and `scripts/bench_play.py` (headless per-phase benchmark); see README, Performance.
- FL56 (§2.33): the hero teeters at a ledge — one pass of `EDGE` (38 ticks) on standing still next to a drop, facing it, with sound `0x35`; moving, jumping or ducking re-arms it. `slice` prints `edge:` lines; snapshots carry the state (old ones load with defaults). The recording's longer span stays open (Q81).
- Research (FL52, §2.33, Q81): the hero's ledge teeter — clip `EDGE` (10 poses, rate 68), the ledge probe `0x413940` (`x ± 7`, drop > 10, kind 2, object-platform ± 8), the facing it sets, the one-pass flag `0x46ABB4`, sound `0x35`, known-answer table and builder list; the recording's ≈ 2× span is recorded as Q81. Docs only.
- FL57 (§2.34): per-level CD music in `play`, **on by default** when a disc image is found (disc track = the level's `Music` `p1` + 1; kept across deaths; ducked under the jingles; `P`/focus loss pause the music only); `--music-track` now overrides the level's track; `cdinfo --levels` prints the level table; `slice` prints a `music:` line; `LEVELEND`/`GAMEOVER` jingles are requested on level complete / game over (Q68 correction, §2.34.f).
- Research FL53 (docs only, §2.34, Q82, Q83): how the original plays music. MCI `cdaudio` (`play from p1+1 to p1+2 notify`), the track number is the level's own `Music` placement `p1` (46/47 sub-levels; full section → track table with the disc's `MUSIC/*.DAT` names), loop by the notify handler, same-cue no-op, stop only in the section selector (not on a sub-level advance or a death — the track does not restart), pause on `P`/deactivation with a saved position, aux-device volume curve, 32-tick jingle duck, 64-tick fade-on-exit, title music after 240 silent ticks, silence without a disc; corrects §2.21.f (all three jingles are played). No code, no audio, no hashes.
- FL50: the `Thief` (§2.30) now moves: it notices the hero, chases, lunges, clings and flings the hero's coins out as collectable coins; `SPIN`, being hurt or a jumppad shakes it off, and a hit knocks it away (no kill, no reward). `slice` prints `thief:` lines. Snapshots carry its state (old ones load with defaults). Its hit box is a placeholder [H].
- Coin sparkle trail (FL55, §2.32): every coin leaves 4 world-fixed `Items` `TAIL` sparkles, which keep fading in place after pick-up; visual only (coin physics, counts, pool and random streams unchanged). `slice` prints `coin trail:` lines; snapshots carry the trails (old ones load with fresh ones).
- CD-audio music (FL54): `play --music-track N` loops a CD-DA track read from your own `Lomax.cue`/`.bin` (`--cd-image`, `$LOMAX_CD_IMAGE` or a nearby `*.cue`; `--music-volume`, `--no-music`; the default at FL54 was no music, superseded by FL57: on by default when a disc image is found), and `cdinfo` lists the disc's tracks. Nothing from the disc is bundled or written. The mixer now opens at 44,100 Hz stereo (effects are converted once at load) with channel 16 reserved for music (`docs/music.md`).
- Research FL51 (docs only, §2.32, Q80): the coin's sparkle trail is the `TAIL` emitter (`0x42B910`/`0x42B9B0`/`0x42BAD0`): 4 world-fixed fading sparkles per coin, spawned at (x − 8, y − 10) every 6 ticks, 24-tick life, run from creation and up to 25 ticks past pickup, no pool slots; builder list with known-answer tests.
- Level rebuild on a lost life (FL49, §2.31): `GameState.rebuild_level()` re-creates enemies, pots, `Moneybag`s, `Generator`s, ropes, pads, `Lorock`s and critters from the placements and drops their children (coins, lids, pot items, freed lemmings, `ROCK`/`BOOM` pieces, projectile); coins, lives, helmet, weapons, freed count and touched `Revive` persist; one-time pots (placement flag bit 0) stay away while their item is owned. `slice` prints one `respawn: rebuild at tick …` line per rebuild. Snapshots carry the pots' persistent bit (old ones load with defaults).
- Changed: placed objects are no longer left as they were after a death (killed enemies and opened pots come back), and a pit death during a helmet-hurt knockback now ends the hurt window.
- `play`: the letter keys (`A`, `D`, `S`, `W`, `E`) now also bind by physical position (scancode), so they work when the layout or IME reports another keysym; `play --debug-input` prints key events, input changes and why a throw was ignored to stderr.
- Empty pot shatter (FL47, §2.29): a shattered pot now breaks into its 7 `BOOM` pieces (own random stream, plus a third of the hitter's vx, gravity 0.1875, no ground clip, gone when all are off-screen; one slot of the shared 61-slot pool). The odd-x coin is now a coin entity (vx 2/3 of the hitter's vx, vy −6; counted on pick-up, not at the hit). `slice` prints `pot: broken at tick N, 7 pieces` / `pot: not broken` and a coin line. Snapshots carry the debris (old ones load with defaults).
- Research FL48 (docs only, §2.30–§2.31, Q78, Q79): (1) the L1 `Thief` (the static tree-creature in sunglasses) is a full handler in the original — near test with hysteresis, chase at ≤ 2.0 px/tick, ledge back-off, lunge, a 30-tick cling at the hero with a coin flung out every 16th tick (≤ 10, recoverable), released by `SPIN`/hurt/pad; knock-away only, no kill; builder list and known answers. (2) A lost life rebuilds every placement-derived object (pots, `Moneybag`s, enemies, `Generator`s, children), keeping only the hero-global counters, the respawn point and the one-time pots' gate bit; the engine resets none of the objects. Corrects "never respawns" wording to "within the life" and closes the hidden-flag store of §2.22.
- Research FL45 (docs only, §2.29, Q77): the empty pot's shatter is the pot itself turning into 7 `BOOM` pieces (`0x430690`/`0x430840`/`0x4308F0`): launch law, gravity 0.1875, no ground clip, lifetime, odd-x coin, 40-update delay, `SPIN`/`TUMB`/projectile hitters; builder list and known answers.
- Helmet throw key and the worn helmet (FL46, §2.28): `play` now throws with `E`, prints one
  controls line at start and takes `--keys original` (arrows, `W` jump, `E` throw, Right Ctrl run);
  while the helmet is worn the hero's slot-1 overlay keyframes are drawn over the body, through
  their own palette slot, mirrored with the facing. Pause, weapon, spare and look keys are not bound.
- Research (FL44, §2.28, Q76; docs only): the original's keys and the worn helmet. Input is DirectInput keyboard only: 13 slots at `0x4643C0` (`Controls` profile names), defaults Jump **W**, helmet throw (`Shoot`) **E**, Run **Right Ctrl**, Ability Q, Select Space, Helm S, Pause P, arrows, Page Up/Down look; SPIN is the jump key pressed again in the air; Left beats Right and Up beats Down. The worn helmet is the slot-1 overlay keyframe of 29 of the 47 `Hero` clips, shown while `0x52C570` ≠ 0 (hero mask `0x59F270` bit 1, `0x41050F`) — answers Q37; bare while thrown and after a hurt. Builder list: `Keymap.throw` (E), README/runbook controls, the worn-helmet draw rule with known-answer tests.
- Hero helmet hurt (FL43, §2.27): `OUCH` is one-shot (holds pose 2) and ends at touchdown, which negates
  the 180-tick timer (input live again, `LND1` via state bit 0x2, counts up to 0, contact still skipped);
  facing is frozen in flight; the hero blinks (`blink_frames`, `hero_blink_hidden`) while the timer is
  negative; the slice report prints one `hurt:` line per hurt. Death/`OHNO` unchanged.
- Research (FL42, §2.27; docs only): the helmet hurt in the original — `OUCH` is one-shot and air-only, touchdown negates the 180-tick timer (input back, `LND1`), invulnerable for 180 ticks with a post-landing blink; the engine loops `OUCH` for the whole window (builder list with known-answer tests).
- Slope movement, steep slide, `TUMB` roll (FL41, §2.26): the hero's movement table gains the
  shallow (2: −2.0 uphill / +3.5 downhill), steep (3: slides to 4.0, run 7: 5.0) and dying (9) rows
  with the mirror rule, selected by the floor kind latched at the end of the previous tick;
  `Down` no longer zeroes `vx` (a duck skids at 0.09375/tick, left/right ignored); `Down` on a
  steep cell is a `TUMB` roll that outlives the key until its clip wraps, then the `DIZZ` stand
  (3 loops, sound `0x07`); new clips `TUMB`, `RU45`, `DIZZ`; `slice` prints `slope:` peak speeds
  and `tumb:` spans when the run had them. Row 9 is in the table but not wired (the dying hero
  does not run `step_player`).
- Generator pot appearance and release (FL40, §2.25): a flag-`0x2000` pot is drawn with every row below its placement y removed (it grows out of the ground line) and throws a 16-chunk `ROCK` burst (own LCG stream, sound `0x3D` `ZOMBIE1` once, chunks clipped at the line while rising, gone when all are off-screen; one slot of the shared 61-slot pool, a full pool makes no burst); the `CLAY` hop pose is now `poses[hop_pose]` (pose 0 is the open pot, §2.25.g); an opened pot keeps moving (gravity 0.375) and releases its content on the landing tick (7-26 ticks after the hit, not a flat 40) as entities: coins (8-entry table `0x4645E8`, `COIN_VELOCITIES16` extended, entries 0-5 unchanged for the Moneybag), a flying `HELM` and an `UP` item picked up by touch after 40 ticks (helmet / +1 life). 40 ticks is now only the shatter delay. New `slice` lines `pot: grows at tick N`, `rock: 16 particles at tick N`, `pot: released at tick M`. Snapshots carry the bursts, their stream and the items (old ones load with defaults). [H]: burst seed, item pick-up box, `UP` wobble turn-around, items/burst sharing the pool, update order of a fresh entity (Q73a).
- Research (FL39, §2.25, §2.26; docs only): what each L1 `Pots` holds (p1: helmet, 5 coins, helmet; the engine matches), when the content leaves the pot (at the hop landing, as entities), how a `Generator` pot appears (clipped at its placement y, plus a 16-chunk `ROCK` burst, sound `0x3D`), the hero's slope rows (uphill 2.0 / downhill 3.5 on shallow, a 4.0 slide on steep), `TUMB` as the roll on a steep downhill, and a correction of §2.24's `CLAY` pose numbering. New open questions Q73, Q74.
- Pots in play (FL38, §2.24): a closed `Pots` hops (63-tick cycle, `CLAY` lid-bearing poses, sound `0x3E` per bounce; flag-`0x2000` pots rise from 40 px below, first bounce at tick 41), the hit stops the hop, spawns the flying `LID` (`Krug` `LID`, vy −6, vx ±2, drawn in front of the pot) and switches the pot to the open keyframe 1; "visible at rest, lid opens after the attack" is the maintainer's ground truth [M] (Q71). New `slice` lines `pots: pose p, hop cycle ok` and `lid: spawned at tick N`. Snapshots carry the hop and lids (old ones load with defaults).
- Freed lemming on enemy defeat (FL36, §2.23): a `SPIN`/helmet/`TUMB` kill now spawns the
  `Classic` lemming (jump, 7-tick squat, 40-103 ground ticks at 2.5 px/tick, hops over steps and
  off ledges, then a `CLA1` leave and the `CLA6` umbrella at 2.0 px/tick, released by the class-1
  window), a real coin entity for an odd enemy x (the coin counter moves on pickup only, replacing
  the direct `+1`), the `PLOP` corpse with its 32 sparkles, and a live HUD: the freed digits show
  the counter and `Display` `DREI` keyframe 1 (thumbs-up) is drawn for 60 ticks from the kill
  tick. Own random stream (`LEMMING_SEED`, never the hero's), 61-slot pool shared with coins and
  `Ufos` bugs (full: no lemming, sounds or coin), all of it in `Snapshot`. `slice` prints
  `lemming: freed at tick ...`, `lemming: left at tick ...` and the coin line per kill. The 50th
  freed lemming sets `bonus_flag` only; the bonus level is not modelled.
- Hero death burst (FL35, §2.22): OHNO plays until the burst tick (engine T+50; the original's T+49, recorded not changed), then the hero is hidden (entity flag 0x4) until the respawn, the `Hero` `PLOP` sprite (5 poses, 18 visible ticks) and 6 x 16 = 96 `Confetti` `CON1`-`CON8` particles spawn (own MSVC `rand()` stream, seed [H], in `Snapshot`, never the gameplay RNG; new `engine/confetti.py`) and `DIEXPLOS` is emitted. `slice` prints `death: burst at tick N, 96 particles` and `death: hero hidden at tick N`. Art is read from the user's `MAIN.WLD` at run time only.

- `play` sound effects (FL34, §2.21.g): the engine's sound events are played through SDL2_mixer
  (ctypes, no new dependency) from the install's `SFX/*.WAV`, read-only and loaded on first use,
  with the §2.21.c volume/pan rule, 16 voices and no stealing, the two loops, and the rate
  resampled at load. New switches `--no-sound` and `--4channels`. A missing library, device or
  `SFX` folder prints one `sound: disabled (...)` line and play continues silently.
- FL64: README rewritten as a short end-user page; the developer material moved to docs/usage.md and docs/development.md; docs/release-notes-rc1.md drafted; version 0.5.0-rc.1.

### Research

- **`Thief` with an empty purse and its ledge look-ahead (FL66, §2.36, Q87):** re-read `LOMAX.EXE`: the purse is read only inside the cling update, so the `Thief` notices, lunges and clings with 0 coins (30-tick hold, nothing flung, release); the 16-tick look-ahead treats a 0.5 half-slope as a ledge once 32 px of it lie ahead, which blocks four 50-px bands on L1. §2.30 stands; docs only, no engine change.

### Fixed

- FL60 (§2.35): the `SPIN` clip now survives a jump relaunch: a launch clears only the air flag, the ground counter keeps running in the air (clip, hit box and contact protection included), a touchdown without an air spin ends it, and `slice` prints one `spin: chain of N spins from tick A to B (relaunch lockouts bridged: K)` line per chain.
- FIX-L: `play` no longer loses a jump or throw key tapped within one poll (down and up together now count for one tick); `--debug-input` notes such taps and reports gaps over 40 ms between ticks.
- FIX-M (§2.28.d): the worn helmet is no longer drawn twice or detached in the hero's idle clips (`STA1`, `STA2`) and `JMP1`; each body pose now takes the overlay of its own keyframe run instead of every overlay sharing its `step`. `slice` prints a `helmet overlay:` line.
- FIX-K (§2.30.i): the `Thief` is no longer drawn facing against its motion; its keyframes' mirror flag `0x08` is now XOR-ed with its facing (the `WALK`/`JUMP`/`GRAB` art faces −x as stored).

### Changed

- Faster drawing with identical pixels: cells, tiles and sprites are blitted from cached pre-resolved stamps instead of pixel by pixel.
- The `play` HUD/title `fps` now covers the last HUD interval instead of the mean since the first frame (the mean stays in the final `play:` line).
- Fewer stalls early in a level and on the first use of a sound: the entry fade is much cheaper (about 18 ms to 3 ms per frame on the dev box), sound effects are loaded before the first frame, and level palettes are built once. Rendered frames are unchanged.
- `play` runs until Esc or window close instead of auto-exiting after 60 s or at game over /
  level complete: `--seconds N` is now an optional cap (default none), the window stays open
  after game over or level complete (one `game over: press Esc to quit` /
  `level complete: press Esc to quit` line), Ctrl-C exits cleanly with code 0 and the final
  `play:` line. `run_slice` gains `stop_on_end` (default `True`) and accepts `max_ticks=None`.

### Fixed

- Two stale realgame tests (FIX-H, tests only): `test_hud_real` now expects the four live HUD elements (weapon, lemmings, coins, lives) since FL36 (PR #131); `test_render_tiles_scrolls_the_village_playfield` runs 100 ticks and asserts `lives == 3`, because since PR #115 (FL27) the hero loses its first life at tick 135 and the respawn masked the end position.
- Umbrella lemming (`Classic` `CLA6`) is drawn with each layer's own palette slot (umbrella slot 8, body slot 7) instead of the first keyframe's slot for the whole clip (§2.11.e).
- Palette slots (FL38, §2.24.c): the entry puff (`Trapdoor` `PUFF`) is drawn through slot 7, the `LET'S GO!` banner (`Inserts` `ZWEI`) and the text-box font (`Cset` `CSET`) through slot 6, each from its `ANIM` chunk.
- HUD counter digits now draw on top of their icons and frame (digits pass after all sprite
  parts; maintainer direction, not original draw order).
- Wizard-hat sparkles (`Lorock` `STAR`) now use their own blue palette slot and the original's
  draw origin (frame `d`/`e` instead of keyframe `dx`/`dy`), moving them ~7 px right and ~8 px
  down relative to before.
- Placed and entity sprites are drawn through their own `ANIM` palette slot (`flags & 0x7FFF`)
  instead of slot 0: the Jumppad, Rope, hanging Moneybag and pots now come out brown, not red.
- The Jumppad is drawn once per frame: `PAD` poses are grouped by the `0x80` keyframe flag
  (9 poses), so the idle pose no longer stacks four keyframes and the animated poses resolve.
- A hit Moneybag is drawn from its `JUMP` clip (falling, landed, until released) and coins from
  the `Items` `COIN` clip; the orange/yellow markers remain only when a clip does not resolve.
  The slice report adds `drawn clips: moneybag fall …, coin …, pad poses N/9`.

### Added

- Research FL37 (docs only): `docs/file-formats.md` §2.24 — the `Pots` lid is baked into `CLAY`'s poses (no separate lid at rest; the pot hops every tick), the lid's flight when hit, and the measured palette slot of every clip the engine draws (three mismatches: entry puff 7, banner 6, text-box font 6); Q71/Q72.

- **What a defeated enemy becomes (FL33), docs only.** New `docs/file-formats.md` §2.23
  (Q70), read from `LOMAX.EXE` and checked against the maintainer's recording: every defeat
  spawns a `MAIN` `Classic` lemming (update `0x42CE30`) that jumps out, walks away at
  2.5 px/tick for 40–103 ground ticks, hops steps and ledges, then leaves floating down under
  an umbrella (`CLA6`) in front of the scenery; the freed counter and the HUD `DREI`
  thumbs-up (60 ticks, restarted by each kill) change on the kill tick; the odd-x coin is the
  ordinary bouncing coin with vy −6.0; the corpse is a `Lemming` `PLOP` burst plus 32
  sparkles; the 50-lemming bonus flag's effect. Includes a builder list and known-answer
  tests; §2.12.a/c/d, §2.13.g and §2.14.h now point to it (and §2.14.h notes that a full
  pool drops the coin too).
- **The hero's death sequence (FL32), docs only.** New `docs/file-formats.md` §2.22 (Q69),
  read from `LOMAX.EXE`: `OHNO` loops for the 49 ticks before death timer 250, then the hero
  is hidden and `0x42FFB0` spawns the `PLOP` burst and 96 `Confetti` particles with sound
  `0x43`; the per-particle model, the death kinds that get it (not water), the recordings
  checked (no original death found), a builder list and known-answer tests for the engine
  fix. §2.10.d's "death clip [H]" is withdrawn; §2.6.2.a row 9 is updated.
- **Sound effects in the original (FL31), docs only.** New `docs/file-formats.md` §2.21 reads
  the effect path of `LOMAX.EXE`: the 99-record id → `SFX/*.WAV` table at `0x461D08` (volume,
  rate, loop flag, aliases), start-up loading with the header checks, the request routine's
  gates and its distance, depth, pan and fade rules, the per-id retrigger lock, the 16-voice
  mixer (8 mixed, 4 with `4Channels`, no stealing), the two looped effects, and an event →
  sound table with call sites for every event the engine models (jump `HUP`, landing
  `FALL1`, SPIN `SPIN02`, helmet, coins, pads, rope, entry, `Lorock`, defeats). It ends with a
  builder list for an SDL2_mixer (ctypes) audio layer fed by a sound-event queue. File names
  and ids only; no audio data. Q68 added.
- **Level entry: the `Start` trapdoor drop, the `LET'S GO!` banner, the respawn lock (FL30).**
  New `engine/entry.py` builds `docs/file-formats.md` §2.20: the hero is frozen and hidden in
  the trapdoor for 240 ticks (puff at 120, trapdoor from 104), drops with vy +4.0, lands, and
  the banner runs 120 ticks; input is ignored (not buffered) until the tick after the landing.
  A respawn stands the hero under the open trapdoor with 60 locked ticks and no drop.
  `GameState.entry` (`None` = the old behaviour) is in `Snapshot` and the `solve` dedupe key.
  `slice` and `play` run it by default and print `entry: control at tick N` /
  `respawn: control at tick M`; `--skip-entry` starts at control (tick 0). `solve` skips the
  entry by default (`--no-skip-entry` prefixes the witness with the idle ticks) and writes
  `{"mode": ..., "ticks": [...]}` witnesses; `slice --input` still reads a bare list (legacy
  skip-entry: prefixed with 233 idle ticks, §2.20.g.8, unless `--skip-entry`). `[H]`: uniform
  fade, unscaled banner, puff only (no star bursts), control = landing tick + 1, no audio
  (sounds are an event log); the camera is held still while the hero is frozen (the recording
  shows no motion). The skip runs on to a multiple of 12 ticks (L1: control 263, skip 264) so
  the enemy and bag spawn schedules keep their phase and a skip-entry replay equals an
  idle-prefixed one tick for tick. Trapdoor and banner art come from the user's own `MAIN.WLD`.
- **Lorock: the wizard's hat, the wizard and the text box (FL28).** New
  `engine/lorock.py` builds `docs/file-formats.md` §2.18: the bobbing hat with four `STAR`
  particles, the touch (hero box vs the `HAT` box), the `APPE` hop with the engine's floor
  probe, `LAND`, the talk loop with its random clip/timer choices, the 100/80 px leave test,
  `DISA` (60 ticks), re-arm, and a screen-space text box read at run time from the user's own
  `GAME.TXT` (§2.18.f grammar) in the `MAIN` `Cset` font. The hero is never written. `slice`
  prints `lorock: touched at tick N, box at tick M, left at tick K`, a counts-only detail line
  and a `lorock rules` line naming every `[H]` (box offsets per Q65, language 0, random source,
  window reuse, `PUFF` only). Snapshots carry the Lorock state. No game text is stored or
  printed.
- **Ambient critters (FL29, `engine/critters.py`, file-formats §2.19).** The two `Birds` cross
  the sky behind plane 11 (re-seed windows, six-call re-seed, flap rates), the `Ufos` spawner
  sends a bug up every p0 ticks (depth 147/148 behind the hero, 152/154 in front, cap 61), and
  the 19 `Beestjes` walk, pause, turn and fly off on life end, ledge or hero touch. Own MSVC
  `rand` stream (never `GameState.rand`), read-only on gameplay, `Snapshot.critters` round-trips
  exactly (old saves load fresh), slice prints `critters: ...` plus the `[H]` list; the backdrop
  report no longer claims Birds are not drawn. `ScrollMap` geometry moved to `backdrop_geom.py`.

### Fixed

- **Rope tip drawn one step too low.** The `Rope` tip piece (keyframe 1) was placed at +32·p1
  instead of +32·(p1 − 1) (the original steps `y -= 0x20` before drawing it, `0x42A280`), leaving a
  32 px gap under the stack. The grab window (p1 · 32) is unchanged.
- **`Pots` were invisible in `play`/`slice`.** `Level.pot_clip` (`Krug` `CLAY` from
  `MAIN.WLD`, `load_pot_clip`) is now drawn by `render.draw_pots` for every existing,
  unshattered pot at its placement origin (pose 0; hop, lid, ROCK and BOOM not drawn [H]).
  No gameplay change.
- **Horizontal movement table (FL27, FL22 cause 2).** `step_player` replaces the instant
  `vx = +-2.0` with the original's table at VA `0x464450` (`docs/file-formats.md` §2.17.d):
  per-tick acceleration 0.125 toward a maximum of 3.0 (4.0 while run is held, new
  `Input.run`, Right Ctrl in the default keymap), air momentum that decays 0.03125/tick with no
  key held, and a 0.09375/tick ground deceleration. Rows 0, 1, 4 and 5 are modelled
  (`MOVE_ROW_*` in `entities.py`); slope and push rows are not. The facing follows the held
  key. Every replay changes: synthetic-level tests were re-measured, and the real-L1 `solve`
  result is reported on the PR. `WALK_SPEED` stays for the Tonn barrel and the solver's cost
  estimate only.
- **Level-triggered jump (FL26, FL22 cause 1).** `Keymap.update` now maps `jump` to the held
  key and `step_player` launches only with the hold counter released (`jump_hold < 0`);
  the counter is written `-1` on every tick the button is not held and the touchdown reset is
  removed (`docs/file-formats.md` §2.17.e). A full-hold jump now reaches the original's 81.469 px
  apex (was 19.375 px); a held key still does not relaunch on landing. Horizontal momentum
  (cause 2) is unchanged.

### Added

- **How the hero enters a level (FL25), docs only.** New `docs/file-formats.md` §2.20 reads the
  original's level start from the executable and checks it against two recordings. The "box"
  is the `Start` placement drawn with `MAIN`'s `Trapdoor`. The hero waits inside it, frozen and
  hidden, for 240 ticks. The trapdoor appears in a puff at tick 120 and drops him at vy +4.0.
  He lands about 20 ticks later, when the `LET'S GO!` banner appears and control starts.
  The section covers the input lock, the camera, the fade, the draw order, a builder list with
  known answers, and how an entry hold shifts `solve`/`slice --input` witnesses. It corrects
  §2.10.b: the drop plays once per level load, and a later life starts standing under the open
  trapdoor after a 60-tick lock. Open question Q67 is added.
- **Ambient birds and ladybugs (FL24), docs only.** New `docs/file-formats.md` §2.19 reads
  the three L1 objects behind the original's flying birds and ladybugs from the executable
  and checks them against the maintainer's recording: the two `Birds` in plane 12, the
  `Ufos` spawner whose children rise from the bottom of the view, and the 19 walking
  `Beestjes`. It covers spawn, motion, take-off, despawn and respawn, draw depth against the
  hero, sprites, the random source (MSVC `rand`), a builder list with constants and VAs, and
  known answers. It corrects §2.12.b's `Ufos` velocity scale (655) and `Beestjes` take-off
  speed (−1.0…−0.758 px/tick). New open question Q66.

- **The wizard's hat, the wizard and the text box (FL23), docs only.** New
  `docs/file-formats.md` §2.18 reads L1's `Lorock` from the executable and checks it
  against the maintainer's recordings. It covers:
  - the idle hat and its four sparkle particles;
  - the touch, the puff and the hop;
  - the talk loop, and the 100/80 px leave test with no hysteresis;
  - the re-arm on release;
  - the screen-space text box: `GAME.TXT` loader grammar, `CSET` glyph table, a nine-slice
    window 192 px wide, and the 5-draw delay.

  It ends with a builder list, constants with their VAs, and known answers. §6 now gives the
  `GAME.TXT` markers' meaning (`#` ends a message). Q65 is added, with the window piece
  offsets left open.
- **Witness on the extended engine (FL21), docs only.** Real L1 `solve`: enemies off finds a
  2049-tick route (5 ropes used); enemies on (with and without the §2.14.i-bis prefix) hits the
  time limit with no route; replays with enemies lose a life to a Henchlemming. Verdicts and
  numbers in `docs/file-formats.md` §2.14.i-quater; the witnesses are not committed.
- **Solver uses Rope and Jumppad; collect = the engine's coin counter (FL20).** `solve`/`reach`
  gain rope-hang edges (board by a jump into the grab window, climb up/down, release left/right
  by a new jump press, step off at the top), pad edges (wait for the launch, steer in flight) and
  `ropes=`/`pads=` switches; the A* gains `Up` holds; node keys include rope/pad state. The
  "no route" cause is derived from the engine (placements vs built entities, edges tried)
  instead of the fixed "no Jumppad or Rope behaviour (R1)" sentence. **Changed:** `--no-collect`
  is removed; `--collect` requires the coin counter (counter + 100 per life) to reach `--coins N`
  (default 5) before the Exit counts, the Moneybag waypoints are gone, `SolveResult.collected`
  is now `coins`. Old FL16 witnesses still replay.

- **Moneybag and coin (FL19).** New `engine/moneybag.py` (file-formats §2.16): a `Moneybag`
  per placement hangs and swings (`HANG`, angle/velocity/target of §2.16.b, drawn unrotated),
  is knocked down by a `SPIN`, `TUMB` or the thrown helmet **only while it hangs** (`hits.py`;
  behind `MONEYBAG_FALLS_ON_HIT` and `MONEYBAG_HIT_REQUIRES_SWING`), falls (|vx| = 1.0 + (x & 31)/64
  signed by the hitter's vx, +32 px, gravity 0.1875 cap 5.0, the `0x412F50` wall probe, the
  landing probe), and on **every landing** bursts 3 coin entities on the 4th animation tick
  and hops on the 13th (54 ticks on flat ground). Coins (delay 40, gravity 0.25 cap 6.0,
  bounce vy -5.0, pool 29) are picked up by the hero box; the class-2 window (3-phase cadence)
  releases bags and coins for good. Snapshot fields, `state.coin_sources`, a `moneybags:` block
  and a `coins: N (from bags A, pots B, enemies C)` line in `slice`. `[H]`: the bag's own random
  source, no rotation, no sound/trail/clip line, class-1 re-init cadence not modelled.

- **Changed: attacks now affect hanging Moneybags (FL19).** Reverses D8 ("bags are not affected by
  attacks") by D9 and §2.16.a: a hanging bag is hit, a falling, landing or released one ignores
  hits. The touch-to-collect placeholder (`Entities.collectibles`/`collected`, `Collectible`,
  `new_game_state(collectibles=)`, 3 coins on overlap) is gone; overlapping a bag placement
  gives nothing. `solve --collect` keeps its waypoints from `Level.collectables` (a position
  goal, FL20 replaces it). The `collect: N Moneybag(s)` line of `slice` is now the `coins:` line. The HUD `collect n/m` label now counts Moneybags that have been hit (burst), not bags touched.
  Real-data note: both L1 bags hang beyond the Rope tier (§2.16.c), so the slice on L1 shows 0 hits.

- **Jumppad (FL18).** A `Jumppad` per placement: the animated platform surface (`PAD`, 9 poses,
  rate 103), landing from above, the launch at touch + 10 (vy -6.0, hold counter `0xA000`,
  hold-rise forced by the new pad flag), the hero's `JPAD` clip while rising, `PAD` drawn per
  pose, snapshot fields and a `jumppads:` block in `slice` (file-formats §2.15.f/g/i; `[H]`
  choices listed in it). `solve` does not use pads yet (FL20).
- **Rope (FL17).** `Input.up` (held; `up` in `slice --input` JSON; Up/W in `play`, which no
  longer jump), a `Rope` per placement (span `p1 * 32`, 10-tick re-grab delay), the grab
  window, climb, jump/bottom/hurt releases, the `CLIM`/`CLI2`/`CLI3`/`CLI4` clips and a
  `ropes:` block in `slice` (file-formats §2.15.a–e, §2.15.i; `[H]` choices listed in it).
- **HUD weapon icon/count by selection and spare-helmet box (FL15e).** The weapon `Icons`
  clip follows `weapon_select`, the digits read `weapon_counts[weapon_select]` (icon dimmed
  at 0), a helmet throw changes no HUD count, and `Display.HELM` is drawn at (160, 51)
  while `spare_helmet` is set. `slice` reports `hud: weapon <CLIP>, count N` and
  `hud: spare helmet 0|1`.

### Fixed

- **HUD box bottom half is flipped vertically (FL13c).** FL13b mirrored the bottom bracket
  horizontally, which was nearly invisible because the bracket is almost left-right symmetric.
  Measured on the real `MAIN.WLD`: layers 1 and 2 of `Display.EINS` are pixel-identical and layer 1
  carries keyframe flag 0x10 (vertical mirror). `HudPart.vflip_layers` now reverses the rows in
  place (dx/dy and columns unchanged; in-place choice [H]) (`engine/hud.py`,
  `docs/file-formats.md` §2.12.d).

### Added

- **Witness solver and full `slice --input` replay (FL16).** `solve GAME_DIR --section S
  --sublevel L --out FILE [--enemies on|off] [--node-limit N] [--time-limit SECONDS]
  [--no-collect] [--prefix FILE]` searches the engine's own `GameState.tick` (weighted A* over
  macro-moves, Moneybags as waypoints) for an input witness from Start to Exit and writes it
  outside the repository and the game folder. A grounded-landing-graph pre-check (`reach`,
  enemies off) runs first and gives a decisive verdict: a verified route, or `no route: the
  reachable space is exhausted (N landing states); furthest grounded x ...` naming the nearby
  Rope/Jumppad placements (no engine behaviour, R1); otherwise `no route:` names the node/time limit. `slice --input` now replays
  the whole script (ticks default to its length) and stops with `result: life lost at tick N:
  henchlemming i` when a Henchlemming costs a life (`run_slice(stop_on_life_lost=...)`)
  (`engine/solve.py`, `engine/run.py`, `docs/file-formats.md` §2.14.i-ter).
- **Attack hits (FL15d).** SPIN, TUMB (Down on a steep cell, no slide) and the helmet projectile
  now kill living `Henchlemming`s (never respawn; freed-lemming counter, coin on odd x) and open
  `Pots` (contents after 40 ticks; second hit shatters, coin on odd x; helmet via
  `pick_up_helmet`); `Generator`s spawn their chains. `Moneybag`s are not affected (Q54/D8
  answered). Kill and opening state are in `Snapshot`; `slice --input FILE` (minimal JSON
  script) and `kill at tick N` / `opened: pots` / `enemies: 8 Henchlemming, K killed` lines.

- **Hero helmet throw (FL15c, hero side).** With the helmet worn (no weapon count), a new
  throw edge makes the hero hop and play `THR1`/`THR2`/`THR3`; at the release pose the `Helmet`
  projectile flies out 18 ticks, hovers, homes back and is caught (helmet restored, no terrain
  collision, one at a time). New `Input.throw`, `engine/helmet.py`, `Snapshot` helmet/throw fields,
  `helmet_hits` via `attack_hits`, a `helmet:` slice block and a `slice --helmet` QA hook (L1 has
  no free `HELM`; its helmets are in the FL15d `Pots`). No target is hit yet.
- **Hero SPIN attack (FL15b, hero side).** Pressing jump again in the air (a new edge, hold
  counter below `0x9000`) starts the `SPIN` clip (8 poses, rate 128, 16-tick loop); touchdown
  keeps it 15–17 ticks with no `LND1`; a hurt or a ground launch cancels it; the contact loop
  skips a spinning hero. New `Snapshot.attack*` / `prev_jump` fields, `attack_hits(snapshot)` and
  an `attacks:` block in the slice report. No target is touched yet (the kill is FL15d).
- **Henchlemming contact (FL15).** After the hero steps, a living `Henchlemming` whose box
  overlaps the hero's either bounces the hero (stomp: `vy` -4.0, a harmless bounce, the enemy is
  never changed), costs the helmet (180-tick hurt window, `OUCH`) or, without a helmet, starts the
  death sequence (`OHNO`, life lost 50 ticks later, respawn at 214 or game over at 150)
  (`engine/contact.py`, `docs/file-formats.md` §2.13.n). New `GameState.helmet/hurt_timer/
  death_timer`, `Player.hurt_clip/hurt_phase/knockback_vx`, saved in `Snapshot` (old saves load),
  `OUCH`/`OHNO` in the player clip table, and a `contacts:` block in `slice`. `[H]`: overlap edges,
  the fallback hero box, knockback persistence, no enemy reset on respawn, the stomp `PLO2`
  effect is not drawn. No kill (FL15d), no helmet pickup (FL15c).
- **Henchlemming movement (FL14).** The L1 `Henchlemming` hops: init, the 4-state update, the
  16.16 hop with `vy |= 1`, the three turn toggles, the 4-column look-ahead, the landing probe and
  the spawn (80x80) / release (160x110) camera windows follow `docs/file-formats.md` §2.13 [V]
  (`engine/enemies.py`, `Entities.enemies`, `Level.floor_probe`, `Level.enemy_clips` with the
  `STAY` rate read from `NmyAnim.rate`). Enemies are drawn from their `STAY`/`JUMP` poses
  (mirrored when facing left), saved in `Snapshot.enemies`, and listed in `slice` as `enemies:`.
  `[H]`: the Generator-spawned one stays static and hidden, spawn/release phase alignment with
  tick 0, the `0x59F1DC` exclusion window is not modelled. No contact, stomp or kill (FL15):
  they are harmless and unkillable here.
- **HUD (FL13).** `render_tiles` draws the original's four HUD elements last, in screen
  coordinates, from `Display`/`Icons` sprites decoded at runtime from the user's `MAIN.WLD`
  (`engine/hud.py`, a data-driven ordered element list): dimmed weapon icon + count, freed-lemming
  figure + count + box (initial values), spinning coin + coin count (live), face + life count
  (live). Positions and draw order are [V]; digit→pose mapping, the dimming, and the face/box
  meanings are [H]. `slice` prints `hud: 4 elements, 2 live` (or `hud: not drawn (no
  Display/Icons record)`). Not live: weapon selection/counts (FL15e), flash timer, 50 Hz mode.
- **HUD box fixes (FL13b).** The `EINS` box's bottom frame half is mirrored horizontally and its
  BONUS text layer is drawn only when `Hud.bonus_level` is set (default off): per-part
  `flip_layers`/`bonus_layers` in `engine/hud.py`. Layer roles, mirror axis and bonus condition
  are [H] (`docs/file-formats.md` §2.12.d/f).
- **Camera (FL12).** The viewport follows the original's rule (`docs/file-formats.md` §2.11.f [V]):
  x = feet − 160 clamped, no dead zone; y eased 1/16 of the error per tick toward feet − 160 with
  a 0.25 px/tick² cap (0.75 reversing), clamped to [16, H − 240]. New `CameraRig` in
  `engine/state.py` (`GameState.camera`, saved in snapshots; old saves snap). Look-up/down bias,
  shake and `ForceScrolling` are not applied. `slice` prints a `camera:` line.
- **Rules (FL11).** Lives start at 3; leaving through the plane's bottom [H] costs a life and
  respawns at Start or the last-touched Revive; 0 lives is `game over`. A Moneybag is 3 coins,
  100 coins = +1 life (cap 30). The Exit fires on the last 50 px of the plane, grounded, within
  48 px of its y. `slice` prints `life lost at tick N: ...` and `result: level complete at tick N`.

- **Placed-object sprites (FL10).** `render_tiles` draws each playfield placement
  with its idle clip from the world's own `ANIM` bank instead of a grey marker;
  names hidden by design (spawn triggers, music cue, Generator-spawned objects)
  are listed with the reason. `slice` prints
  `sprites: N/52 drawn, M hidden by design, K missing`.
- **Backdrop planes and sky (FL9).** `render_tiles` draws `Level.backdrops` behind
  the playfield, back to front (reverse of the tuple, each plane's `Parallax` sky
  right after its tiles; `docs/file-formats.md` §2.11): `ScrollMap` ratio/offset/
  drift, wrapping tiles, per-tile palette slot from the tile nibble, and the
  periodic drifting sky sprite, all pre-rendered once per level and composited
  with row slices. `slice` prints a graded `backdrop:` block; the playfield's own
  `Parallax`, `Birds`, the `ScrollMap` variant key and section-mask palette sets
  stay `[H]`/not drawn.
- **Jump gate, hold-to-rise, fresh-entry start (FL8).** While the jump lockout
  runs (launch tick + 4 moving / + 9 straight) the hero takes no gravity, no
  vertical move and no floor probe (`0x410B19`, `0x410BED`, `0x410D4A`); holding
  jump in the air subtracts the `0x59E94C` counter (`0x9800` at launch, `-0x800`
  per tick) from `vy`. A Start-derived spawn puts the feet at `(sx, sy - 40)`,
  facing +x, straight jump kind (`JUMP_STRAIGHT_AT_LEVEL_START = True`, Q40a).
  `slice` prints a `start:` line; `spawn:` prints the placement. `Snapshot`
  gains `jump_hold`. Tests: `tests/unit/test_jump_physics.py`.
- **Collision classes (FL7).** `CollisionModel` decodes the FL2 classes
  (`docs/file-formats.md` §2.9.a-d): `0xC0`-class bytes are one-way floors with
  flat/shallow/steep, mirrored surfaces; every other non-zero byte stays
  conservative solid `[H]`. `Level.floor_at` is the floor probe; `step_player`
  lands on floors (vy gate by slope kind) and follows them while grounded
  (`GROUND_FOLLOW_TOLERANCE_PX`). `slice` prints a multi-line `collision:` block
  with one line per level-1 value and the remaining `[H]` residues. Flip pairing
  labels are now `[V]` (Q33); behaviour unchanged. The surface sits at the
  collision cell's bottom edge (spawn lands at feet y = 496, was 480), so the
  120-tick `clips:` line moves (`WALK 34, JMP2 62, FLO2 24` ->
  `WALK 49, JMP2 50, FLO2 21`). `scripts/geometric_reachability.py` is the
  R1 geometry-only reachability pass (no objects, no enemies).
- **Research answers from the FL4c disassembly pass (docs only).** Q58 is
  answered `[V]`: `SPIN` is the jump pressed again in the air (rate 128, 15–17
  ticks more after touchdown, no cooldown, contact-immune); the helmet throw
  needs only the helmet and launches a boomerang `Helmet` projectile (18 ticks
  out, hovering over the floor, then homing back; hits once; no terrain
  collision); `TUMB` is graded cheap. A `Moneybag` bursts 3 coins on every
  landing (Q56 answered). The hero starts L1 without the helmet — the first is
  in the pot at (521, 560), opened by a `SPIN` — and a throw changes no HUD
  count. New `file-formats.md` §2.14; Q54 narrowed, Q57 marked answered by the
  maintainer.
- **`slice` prints an `objects:` block (FL6).** `placement_role` now names the
  15 level-1 object names (critter, enemy, rope, generator, jumppad, pots,
  moneybag, exit, npc, music, parallax, revive, start, thief, ufos); the block
  lists placements per name with role and grade (`docs/file-formats.md`
  §2.12.b), and unknown names show as `other` / `[H] unmapped`. Rendering and
  the `GNMY markers:` line are unchanged.
- **`slice`/`play --section N [--sublevel M]` (FL5b).** The CLI reads the
  section table from the user's own `LOMAX.EXE`, resolves the world and planes,
  prints a `level:` line (also for `--world`, best effort), and `Level` now
  carries decoded `backdrops` (never drawn). Read-only; one-line error and
  exit 2 when the executable has no such table.
- **Research answers from the FL4b disassembly pass (docs only).** Q50 is
  answered `[V]`: the `Henchlemming` only hops (vx ±1.0, vy −4.0, 31 px per
  hop), rests 20 or 60 + (x & 127) ticks, and turns at a long rest, beside
  another `Henchlemming`, at ledges/steps and on steep slopes; it has its own
  spawn/despawn windows. A stomp is a harmless bounce for both; side contact
  kills the hero without a helmet; it is killed only by `SPIN`/`TUMB`/a
  projectile; it is separable from the other enemies (shared utilities only).
  New `file-formats.md` §2.13; Q57 added (maintainer decision on the `TUMB`
  kill).
- **Research answers from the FL4 disassembly pass (docs only).** Q46 is
  answered `[V]` (the HUD: one entity from `MAIN`'s `Display`/`Icons`, four
  elements, positions, initial values, update rules; a coin is worth 1, 100
  coins a life), Q47 is narrowed (role, idle clip, contact and visibility of
  L1's 15 names; placement flag `0x2000` = spawned by a `Generator`), Q50 gets
  pointers, and Q54–Q56 are added. New `file-formats.md` §2.12; three §2.10.d
  residuals resolved by address range.
- **Research answers from the FL3 disassembly pass (docs only).** Q44 is
  answered `[V]` (draw order, `ScrollMap` ratios 50 %/25 %, the sky is plane
  13's tiled `Parallax` sprite, the teal islands were a palette-selection
  difference), Q45 is answered `[V]` (the camera rule and `ForceScrolling`), Q5
  and Q8 are answered, and Q53 is added as open. New `file-formats.md` §2.11;
  the sprite palette slot is the `ANIM` header field and varies per chunk (the
  earlier "global sprite setting" reading is retracted), and the `0x498F1C`
  plane-record pointer is corrected in §2.6/§2.8.
- **Research answers from the FL2 disassembly pass (docs only).** Q33 is
  answered `[V]`: `0x2000` mirrors horizontally, `0x4000` vertically, `0x6000`
  both, read from the strides of the tile-cache copy loops (`file-formats.md`
  §2.8), so the decoder's pairing was right. Q31 (collision-byte classes) is
  answered `[V]` and Q43 (the eight `MEDIEVAL` values) is answered with named
  `[H]` residues. Q51 (the hero's own on-foot speed limit) and Q52 (floor
  surface vs drawn ground) are added as open. Pairing claims elsewhere in the
  docs are marked superseded.
- **First-level plan (`docs/roadmap/47-first-level-plan.md`, docs only, no
  code).** The next milestone — make the first level of the first world fully
  recreated and improve the test worlds — is scoped. Reading the executable's
  24-entry section table (VA `0x466450`) shows the first level is
  `MEDIEVAL.WLD` section 0, sub-level 0 (plane 0, 198 x 40 cells, backdrop
  planes 11-13); `VILLAGE` and `ED`, today's test worlds, are sections 2 and 18.
  The plan defines "fully recreated" as 19 acceptance criteria, measures the
  engine against them (no backdrop, all-solid collision, no fail state, 3 of 15
  object names resolved, a text-only HUD, no enemies), adds Q41-Q50 to the open
  questions, and slices the work into 5 disassembly passes, 13 builder PRs and a
  closing synthesis. Per the maintainer's answers the `Henchlemming` moves (its
  handler is read in its own pass; no other enemy AI is ported), and the section
  table is read at runtime from the user's own `LOMAX.EXE` — nothing from the
  executable is embedded. Plan 46's Status block now says AC8/AC9 were verified
  by unit tests only until the maintainer watched them on a real display.

- **Character-animation milestone shipped (plan 46, slices AN1-AN6).**
  The engine now draws the original's own clips for the player: `STA1`/`STA2`
  idle, `WALK`/`RUN`, `JMP1`/`JMP2`, `FLO1`/`FLO2`, `LND1` and `DUCK`.
  Deferred: attack, hurt/death, climb, slope running, brake, edge and push.
  Still open: Q40 and the `[H]` idle rules (the counter's increment site,
  the reset on leaving idle, "bit 0 = `STA2`", and the random source not
  being in a `Snapshot`). See `docs/roadmap/46-character-animation-plan.md`.
- **The idle cycle (AN6).** Standing still no longer freezes on `STA1`: the
  player holds `STA1` pose 0 for 100 ticks at level start, then plays `STA1` or
  `STA2` once at the clip's own rate (28 / 38 ticks), then holds `STA1` again
  for a new 30-93 tick threshold (`30 + (rand & 63)`), and repeats. Moving,
  jumping, landing (`LND1`) or ducking resets it. The thresholds, rates and
  pose counts are `[V]`/`[M]` (§2.6.2 a rows 30-31); the counter's increment
  site, the reset on leaving idle, row 30's reset firing on re-entry and
  "bit 0 set means `STA2`" are `[H]`. The random source is seedable
  (`new_game_state(..., seed=)`) and snapshots keep the idle fields.
- **`DUCK` while Down is held (AN5).** `Input` gains `down` (level-triggered)
  and the default keymap binds it to `↓` / `S`. A grounded player holding Down
  draws `DUCK`: a one-shot, 6-pose clip at rate 65/256 that starts at pose 0
  and holds its last pose; releasing Down resumes stand/walk. Down on the
  ground suppresses horizontal input; the collision box is unchanged. The
  clip, its rate and its hold-last behaviour are `[V]` (§2.6.2 a row 23); when
  the original sets state `0x4` is untraced, so the engine's setter rule is
  `[H]`.
- **`file-formats.md` §2.6.2 — how the original picks, times and places the
  player's poses (AN1, docs only, no code).** A read-only `objdump` pass over
  the player routine (`0x40FB70`) and the actor blit (`0x40C270`) lists all 47
  `Hero` clips with their selector, VA and grade. **Q38 answered:**
  `cmp esi, 0x20000` / `jg` at `0x411F79` with `esi = |vx|`, so the ordinary
  2.0 px/tick walk draws `WALK` and `RUN` needs more than 2.0. `JMP1` is the
  straight jump and `JMP2` the moving jump, with poses driven by `vy` once the
  jump lockout ends. `FLO1`/`FLO2` are the fast-fall clips (`vy` ≥ 2.5).
  `LND1` holds for 10 ticks, and only after a straight jump. **Q39 answered
  for the placement:** a layer's top-left is at origin + (dx, dy), screen y
  down, and facing mirrors about the origin column. **Q36 answered:** a pose
  ends at flag `0x80`, each keyframe's `step` picks its own sprite's frame
  (0 of 4,788 overrun), and the clip's first `u16` field is its rate in
  1/256 poses per tick. Step-0 keyframes, including byte `169`, are
  attachment points, not missing sprites. §2.6.1's `(dx, −dy)`/y-up reading,
  its "45 of 691 overrun" count and its "`169` embedded in `LOMAX.EXE`" guess
  are marked retracted, and Q34/Q35/Q37 are updated to match. Reproduction
  commands are in the new `research/08-player-animation-selector.md`.
- **Fixed the `07-wp1-patching-surface.md` link in `file-formats.md` §2.9**
  (`../research/…` → `research/…`).
- **`46-character-animation-plan.md` reconciled with §2.6.2.** The facts
  table, candidate table, §2.4 findings, slices, acceptance criteria and risks
  now state the AN1 results in place (superseded text is tagged). New slice
  **AN3b** owns the switch from "moving = `RUN`" to the original's `WALK`/`RUN`
  choice by `|vx|`; AN4 now uses `JMP1` straight / `JMP2` moving, `FLO*` for
  the fast fall and `LND1` only after a straight jump; AN6 is the data-driven
  idle cycle; AC1/AC2/AC3/AC9 expect `WALK` at 2.0 and the verified landing.

- **`46-character-animation-plan.md` — plan + budget for more player-character
  animations (docs only, no code).** Scopes the next milestone to stand / move /
  jump-fall / land with per-pose `dx`/`dy` anchoring (stretch: duck, idle
  fidget), lists all 47 `Hero` clips in `MAIN.WLD` with measured steps, layers
  and sizes (no other world carries a `Hero` record), grades every trigger
  `[V]`/`[H]` (only the `WALK` gate and the two-jump-kind split are located),
  slices the work into six reviewable PRs with owners, and budgets it in tokens
  and dollars (core 16 / 20 / 37 cards ≈ $2.64 / $3.30 / $6.11) against the
  previous milestone's measured 2.3× overrun. Acceptance criteria are checked
  for reachability against the data (scripted walk ends at 40.7 s on `VILLAGE`,
  31.8 s on `ED`). Opens Q38 (does the ordinary 2.0 px/tick walk draw `WALK` or
  `RUN`?) and Q39 (which reading of `dx`/`dy` places a pose). Every figure
  reproduces with the audit script embedded in the document.

- **`45-playable-level-plan.md` §8.4 spend figures corrected and scoped.** The
  §8.2 rework note no longer claims P2 was rebased: PR #57 merged `main` into
  its branch (merge commit `40c23e9`, parents `958b58f` + `7cfea87`), so §8.1,
  §8.2 and §8.4 now say the same thing and the sentence a reader quotes for the
  never-rewrite-published-history rule is true. The unit-rate caveat names the
  counts `scripts/token_cost_report.py` actually prints — `cards measured` and
  `runs without a matching log`, which are per-card and per-run and must not be
  folded into one fraction — and the 21-card ≈$3.47 row is labelled the
  superseded estimate with its composition shown (+3 rework cards, +3 net merge
  cards over the plan's single S1). The 35-card ≈$5.78 figure is pinned to the
  PR #61 merge.

- **The moving player draws `RUN`, one whole-body sprite per step.** While the
  player moves, `engine.render_tiles` blits a complete character — `Hero.RUN`'s
  whole-body layer (sprite byte 23 → `type_index` 22, 48–62 × 34–43), 12 poses
  — mirrored for the facing direction. The standing path is the `STA1`
  whole-body layer (sprite byte 27 → `type_index` 26, 44×47–49), previously the
  neighbouring chunk's 54×41 art. `ANIM` sprites still resolve through `HEAD`
  palette slot 0 while tiles keep slot 1, and output is still refused inside the
  game folder (`art.refuse_into_game_folder`). Two measured conventions
  (`docs/file-formats.md` §2.6.1, Q36/Q37): the frame selector **wraps** because
  45 of 691 retail clips declare more steps than a layer's frame count (RUN and
  WALK themselves are exact: 12/12 and 10/10), and the pose hold is **3 ticks at
  60 Hz** (`state.MOVE_ANIM_TICKS_PER_POSE`, 0.6 s per cycle), chosen by eye
  `[H]` rather than the previous one-pose-per-tick strobe. RUN's companion layer
  (sprite byte 24 → `type_index` 23, 26×13–34×14) overlaps the body **39–97 %**
  at its recorded offset once the byte is read 1-based — it is a real overlay,
  so what it depicts is Q37; the engine draws the body layer alone.
  `WALK` is the slow-walk clip (`|vx| ≤ 2.0` at VA `0x411F79`).

- **`Hero.WALK` animated end to end (animation spike).** A new `anim-clip`
  command renders any `NMY` clip to per-pose PNGs plus a preview strip and a
  GIF: `lomax-modern anim-clip <install> --world MAIN --name WALK --out DIR`.
  The `anim-clip` command and the WALK composite remain the research surface;
  the engine's moving player is wired to `RUN` instead (entry above), because
  `WALK` is the slow-walk clip the original enters below 2.0 px/tick. The
  keyframe record is
  resolved (`docs/file-formats.md` §2.6.1): byte 0 is a **1-based** `ANIM`
  sprite slot — `type_index = byte - 1`, byte 0 draws nothing **[V]** — then a
  stride **pose index** (`step`, 0 draws nothing), two signed draw offsets and a
  flag word whose bit `0x80` is still **[H]** (9/10 steps, contradicted by
  step 6). `Hero.WALK` is **10 poses × 2 layers** — a *base* sprite (byte 33 →
  `type_index` 32, the whole character) plus a smaller *overlay* (byte 34 → 33)
  — each composited at its
  recorded `(dx, -dy)` screen offset into one shared canvas, base first and
  overlay on top. Sprites now resolve through their own palette slot
  (`SPRITE_PALETTE_SLOT = 0`, the true Lomax colours) while tiles stay on
  slot 1; this is `[H]` "user-confirmed against retail" pending a VA trace. The
  two contact frames reference the shared pose `169`, which is not in any
  `.WLD` bank and stays an explicit gap (Q34); the exact anchor the offsets are
  relative to and the per-frame hold remain hypotheses.

- **C-playable milestone closed (S1).** The one-playable-level plan
  (`docs/roadmap/45-playable-level-plan.md` §8) landed end to end: all seven
  implementation cards (P1–P7) are merged and verified by execution on `main` —
  567 unit tests pass; `lomax-modern play --world ED --seconds 10` runs headless
  at 60 fps with the HUD reading `collect 0/2` and the player spawned at
  `Start (159, 528)`; `slice --world ED` renders the player as its decoded
  `ANIM` standing sprite (54×41, not the marker); `slice --world VILLAGE` reads
  `collect 0/0` and does not divide by zero. The honest boundary is in §8.3:
  the spawn/collect/exit *mechanics* are proven, but on ED the two `Moneybag`s
  sit 186–244 px and the `Exit` 76 px above the walkway, so a scripted
  right-walk passes underneath them and never completes — reaching them needs a
  climbing route, which is the next milestone.
- The `window` HUD line now ends with `collect N/M` — `Moneybag`s picked up
  over those on the playfield (P7 of
  `docs/roadmap/45-playable-level-plan.md` §1.1), so progress is visible while
  playing: `fps=60.1 plane=MEDIEVAL tiles=7920 camera=(57,385) collect 0/2`.
  Counts come from the live state (`Entities.collected` / `collectibles`), not
  a second store; a world with no `Moneybag` placement reads `collect 0/0`
  rather than a percentage. Measured read-only on the retail install: ED and
  MEDIEVAL report `0/2` at spawn and `1/2` after one pickup, VILLAGE `0/0`.
- `lomax_modern.input` — the pure keyboard → `Input` mapping, the keyboard
  half of M5 (P3 of `docs/roadmap/45-playable-level-plan.md` §1.1):
  `Keymap.update(held, pressed)` folds two keycode sets into one `Input`,
  with `left`/`right` level-triggered and mutually exclusive (both held ⇒
  neutral) and `jump` edge-triggered (a held jump key never re-jumps on
  landing, per `Input.jump`'s contract in `engine/entities.py`). Ships a
  default arrow-keys-and-WASD layout (Space / Up / W jump) plus the SDL
  keysym constants it binds. It imports no SDL and reads no events, so it is
  unit-tested with no display and no pad attached; the `play` loop that
  consumes it lands in P4.
- The player is now its **standing ANIM sprite** instead of a marker. `decode_anim`
  carries each frame's raw pixel bytes and the new `decode_anim_pixels` expands
  them to palette indices — the recovered nibble order is **low nibble first**
  for 4-bit packed frames and one byte per pixel for raw frames (sprite
  decompressor at VA `0x415E30`, `file-formats.md` §2.6). Each `NMY` keyframe's
  first byte is the referenced `ANIM` type_index, so `load_player_sprite`
  resolves the standing frame as `MAIN.WLD`'s `Hero` → `STA1` animation, first
  keyframe (a 54×41 raw sprite); `load_level` attaches it to `Level.player_sprite`
  and `render_tiles` blits it (feet at the collision box's bottom, through the
  `HEAD` palette with index-0 transparency), falling back to the marker when
  `MAIN.WLD` is absent. The keyframe's remaining five bytes stay unmapped (Q34).
- GNMY markers now consume the `NMY` name Q32 resolved. `decode_nmy` returns
  each record's `name` and `load_level` attaches it to every placement
  (`GnmyEntry.name`); `engine.overlay_gnmy` styles `Start` (white 7×7),
  `Exit` (green 5×5) and `Moneybag` (orange 3×3) distinctly, and every other
  name falls into one grey 3×3 "other type" bucket — no glyph is invented for
  the remaining 86 names. `slice`'s digest counts the four buckets by name.
  The stale "Q32 unresolved" wording in `engine/run.py`, `engine/state.py`,
  `engine/render.py`, `engine/level.py`, `docs/architecture.md` and
  `docs/demo.md` is replaced with the resolved statement, and the
  tracked-stale paragraph in `docs/file-formats.md` §2.5 is gone. Measured on
  the retail install: VILLAGE carries `Start` 3 / `Exit` 1 / `Moneybag` 0
  across its 15 planes, so its opening playfield shows no collectable marker.
- The engine now consumes the `GNMY` placements as entities (Q32 **[V]**).
  `Level.spawn` / `Level.collectables` / `Level.exits` resolve the playfield
  plane's placements by `NMY` name — `Start` (spawn), `Exit` (level exit),
  `Moneybag` (collectable) — and `new_game_state` turns them into the live
  spawn, exit and collectables (pixel position → `CELL_PX` map cell), falling
  back to the first passable cell when a plane has no `Start`. `slice` now
  reports `spawn: Start (x, y) px`, `collect: N Moneybag(s)` and
  `exit: Exit (x, y) px` instead of the old placeholders, and `present` /
  `window` inherit the same wiring through `run_slice`. VILLAGE's opening
  playfield carries `Start (99, 189)` and `Exit (4747, 246)` and no `Moneybag`.
- `docs/roadmap/45-playable-level-plan.md` — the plan + budget for the next
  milestone, **one level fully playable** (C-playable): the scope table, a
  seven-card decomposition (NMY-name role classifier → Level semantics → input
  → `play` loop → sprite → physics → HUD, one reviewer pass each, one lead
  synthesis), and the cost — **15 cards ≈ $2.48 off-peak** of *new* work (high ≈$3.50;
  ≈$3.47–$3.97 end to end with the already-shipped C-animated). It replaces the
  §6.2 M5 re-forecast rather than adding to it, and prices the loop
  `43-demo-plan.md` §6.2 had to leave open, now that Q32 is answered (the
  `GNMY` identity is the `NMY` name, not the flags).
- The engine now consumes the `GNMY` placements as entities (Q32 **[V]**).
  `Level.spawn` / `Level.collectables` / `Level.exits` resolve the playfield
  plane's placements by `NMY` name — `Start` (spawn), `Exit` (level exit),
  `Moneybag` (collectable) — and `new_game_state` turns them into the live
  spawn, exit and collectables (pixel position → `CELL_PX` map cell), falling
  back to the first passable cell when a plane has no `Start`. `slice` now
  reports `spawn: Start (x, y) px`, `collect: N Moneybag(s)` and
  `exit: Exit (x, y) px` instead of the old placeholders, and `present` /
  `window` inherit the same wiring through `run_slice`. VILLAGE's opening
  playfield carries `Start (99, 189)` and `Exit (4747, 246)` and no `Moneybag`.
- `lomax_modern.sdl_window` — the SDL2 window backend, first half of demo
  option C's presentation half: `open_window` opens a window at the configured
  surface, uploads a 320×240 `B5G6R5` buffer to an `SDL_PIXELFORMAT_RGB565`
  streaming texture and blits it to the integer-fit letterboxed rect with
  SDL2-native nearest scaling — the per-frame path never calls
  `scaler.nearest`/`scaler.epx_aa` (40 ms / 142 ms per 4× frame vs the 1.18 ms
  SDL2 blit; `44-presenter-options.md` §2). Paces at 60 Hz by sleeping to the
  16.67 ms tick, quits on window-close and Esc, and runs headless under
  `SDL_VIDEODRIVER=dummy`. SDL2 is a *system* library via
  `ctypes.util.find_library("SDL2")` (`dependencies = []` unchanged); when it is
  absent `open_window` prints one line
  (`install libsdl2 (e.g. apt install libsdl2-2.0-0)`) and exits 1. The
  `Window` class is the push-style seam the `window` command (card B) drives.
  21 unit tests over synthetic buffers, including the RGB565 format constant
  pinned against the real SDL2 mask tables.
- `lomax-modern window "<install>"` — the second half of demo option C's
  presentation: drives `engine.run.run_slice`'s `on_frame` sink into the
  `sdl_window.Window` backend, letterboxing the 320×240 frame at the integer
  fit from `scaler.fit_scale` (geometry only) and scaling the pixels with
  SDL2-native nearest — `scaler.nearest`/`epx_aa` stay off the per-frame path.
  Prints a one-line HUD (`fps`, plane name, tile count, camera x/y) to stdout
  and the window title ~1×/s, and a final `mean fps` (≥ 55 on a real run).
  `--seconds N` (default 60) runs N wall-clock seconds at the engine's 60 Hz;
  `--world` (default `VILLAGE`) and `--modern`/`--authentic` (1920×1080 at 4× /
  native 320×240 at 1×) select the playfield and surface. Read-only on the
  install (no config, no PNG); a missing SDL2 prints one line and exits 1.
  Headless (`SDL_VIDEODRIVER=dummy`) tests assert frame count, dimensions and
  zero writes; CI now installs SDL2 so they run instead of skipping.
- `lomax-modern play "<install>"` — the playable core (P4 of
  `docs/roadmap/45-playable-level-plan.md` §1.1): drives `run_slice` into the
  `sdl_window.Window` backend exactly like `window`, but the input script is
  the P3 `Keymap` over `Window.poll_input` instead of `default_script` — once
  per 60 Hz tick it polls the keyboard (held keys plus the press edge) and
  folds them into one `Input`, so a human moves and jumps live. `Window` gains
  `poll_input` (held/pressed/quit) built on the pure, SDL-free
  `fold_key_events` (a held key that repeats never re-edges the jump), and the
  event decoder now reads `SDL_KeyboardEvent.repeat` alongside the keysym.
  Esc or window-close quits; `--seconds N` (default 60) bounds the run so
  `SDL_VIDEODRIVER=dummy` exits cleanly headless. Controls are the P3 default
  (arrows/WASD to move, Space/Up/W to jump); `--world`, `--playfield` and
  `--modern`/`--authentic` mirror `window`. Read-only on the install; a missing
  SDL2 prints one line and exits 1.
- `lomax-modern probe-tiles` — a read-only probe that validates the recovered
  `MAP`/`TTAB`/`CELL` tile-pipeline layouts against an install and reports the
  counts (map words, tiles, flips, palettes, collision bytes) plus the scores of
  the superseded interleaved/8-byte readings, so a wrong assumption stays visible.
- `engine.render_tiles` — the tile-art composition path: each visible `MAP`
  cell resolves its `tile_word` to a `TTAB` record and blits the record's four
  `CELL` blocks (flips applied) with the `HEAD` palette (slot 1) and index-0
  transparency into the 320x240 viewport, with the player marker overlaid so
  camera-follow and scrolling are visible. `run_slice`'s `on_frame` (and
  `present`/`slice` frames) now emit tile art instead of the grey collision
  grid; `engine.render` stays as the geometric debug path. The 2x2 tile cell
  order (`[H]`, G1) and the flip-axis pairing (`[H]`, Q33) remain flagged.
- `engine.overlay_gnmy` + `gnmy_type_colour` — the GNMY density markers: the
  tile-art frame now overlays one small marker per `GNMY` placement at its
  pixel `(x, y)`, colour-coded on `type_index` only (position + type index, no
  semantics — what an entry *means* is Q32 unresolved, so nothing names a
  spawn/collectable/exit). `load_level` decodes the playfield plane's `GNMY`
  chunk into `Level.gnmy`; `slice` reports the marker count. 6 synthetic unit
  tests + 1 opt-in real-install test (in-view marker count matches the
  independently decoded placement count).
- `gnmy` command: decodes the recovered `GNMY` entry layout (`u16 size/type/x/y/
  flags` + `K` params + optional extra) and reports the placement correlation —
  3,593 entries, `size == structural length` on 3,593/3,593, `x`/`y` as pixel
  coordinates (3,584/3,593 on-map) — recovered from the reader at VA `0x414D16`
  (file offset `0x14116`) in `LOMAX.EXE` and validated on all 104 retail chunks
  (`docs/file-formats.md` §2.5). Read-only; accepts `$LOMAX_GAME_DIR`.
- Q32 resolved (`docs/file-formats.md` §2.5/§2.8, `docs/research/05-open-questions.md`):
  the `GNMY` flags' 2-bit subfield and bit-15 extra word are **not** a
  spawn/collectable/exit enum. Tracing their consumer in `LOMAX.EXE` shows the
  identity is the `NMY` record's **name**, resolved through an 89-entry name
  table (VA `0x464650`) to a per-type handler (VA `0x4647B8`, dispatched by the
  spawn pass at `0x4126A0`): `Start` is the player spawn (found by the level-load
  scan at `0x40ED7C`), the level/plane exit is `Exit` (`0x427670`; `Finish`/
  `Revive` are the end-of-plane and checkpoint types), `Moneybag` the collectable
  (`0x428190`). The 2-bit field seeds a
  per-instance 2-bit state (entity `+0x62`); the extra word is an intra-plane
  object reference (rewritten to the Nth list node's pointer by `0x4165F0`).
- `docs/roadmap/44-presenter-options.md` scopes the window presenter for demo
  option C: the minimum window, a ranked option table (default **ctypes + SDL2**,
  ≈$0.50 for 3 cards / ≈$0.66 for 4 with `epx-aa` parity), and the blit spike
  that settled the choice (SDL2 software renderer 847 fps, ~14× headroom).
  `docs/architecture.md` §1/§3/§5 now point at it in addition to still calling
  the presenter future at §1/§3, and `43-demo-plan.md` §6 links the now-costed
  presentation half.
- `examples/demo.sh` and [`docs/demo.md`](docs/demo.md): the alpha's capability
  as one runnable walkthrough — `doctor` → `present --modern` →
  `present --authentic` → `slice --frames` → `gif` → `conformance` → `export` —
  against the viewer's own unpacked copy. The script prints each command before
  running it, stops at the first failure, and writes only to `demo-out/` (or
  `--out DIR`); the doc quotes the output each command really printed.
- `slice` and `present` accept `--frames N --out DIR`: one PNG per 60 Hz tick,
  written as `frame_0000.png` … (`ffmpeg -i frame_%04d.png` numbering) through
  the same scale/pad/PNG path as `--frame`. `--out` is created if absent and
  refused inside the game folder (`art.check_output_dir`); `--frames` and
  `--frame` are mutually exclusive, and `--frames` without `--out` is a usage
  error (exit 2).
- `engine.run.run_slice` gained an optional `on_frame(tick_index, frame)` sink,
  so a capture writes each tick instead of holding the whole run in memory.
- `lomax-modern gif <frames-dir> --out demo.gif`: folds a directory of frame
  PNGs (one file per 60 Hz tick) into one looping animated **GIF89a** with no
  new dependency — `src/lomax_modern/gif.py` implements the format on the
  standard library alone (logical screen descriptor, `NETSCAPE2.0` loop
  extension, a graphic control extension per frame, LZW with 12-bit codes and a
  table-reset path). The colour table is chosen by *measured* size: one global
  palette against one palette per frame, whichever encodes smaller, using the
  frames' exact colours when they fit in 256 and median-cut quantisation above
  that. `--fps N` (default 30) writes the delay in centiseconds, floored at 1
  because GIF cannot express 0; `--max-frames N` samples every k-th frame so a
  300-tick capture does not become a 60 MB file. A sequence whose frames differ
  in size is refused with both file names instead of being written broken, and
  `--out` is refused inside a folder that holds `LOMAX.EXE` (the same
  `art.refuse_into_game_folder` rule the art exporter uses).
- `lomax_modern.png.decode` / `png.read`: the reader the GIF command needs to
  read its own frame sequence back — non-interlaced 8-bit RGBA or RGB, all five
  scanline filters, every chunk CRC verified, with the unsupported shapes
  (palettised, 16-bit, interlaced) refused by name.

### Changed

- **An airborne player draws the original's jump and fast-fall clips, and a
  straight jump lands on `LND1`** — AN4 of
  `docs/roadmap/46-character-animation-plan.md`, per `docs/file-formats.md`
  §2.6.2 a rows 14–21/26, b and d. The jump kind comes from the **resolved**
  `vx` at launch (a wall zeroes it): `vx = 0` → `JMP1` with a 10-tick lockout,
  `vx ≠ 0` → `JMP2` with 5, and a fall without a jump keeps the last kind (its
  value at level start is not traced, so one constant,
  `JUMP_STRAIGHT_AT_LEVEL_START = False`, holds the choice **[H]**). The
  lockout clip runs at 64/256 pose per tick from pose 0; after it the pose is
  taken from `vy` (> 1.0 → 6, > −0.5 → 5, > −2.0 → 4, else 3, pose 2 near the
  apex) at rate 0, and `vy ≥ 2.5` switches to `FLO1`/`FLO2` (rates 64/68).
  Touchdown arms a 10-tick `LND1` counter only after the straight kind, and a
  left/right input cancels it **after** that tick's `LND1` is selected, so a
  straight-jump landing with left/right held draws exactly one tick. `LND1`,
  `JMP1`, `JMP2`, `FLO1`, `FLO2` join the clip table, and no airborne tick can
  select `STA1`/`WALK`/`RUN` any more; `slice --world VILLAGE --frames 120`
  prints `clips: STA1 49, WALK 8, LND1 1, JMP1 24, JMP2 23, FLO2 15` (was
  `STA1 61, WALK 59`), with the air-clip total equal to the 62 airborne ticks.
  Q40 records what stays untraced: the original's level-start kind, and
  whether it zeroes `0x59F24C` on a wall contact.
- **The ground-moving player draws `WALK`, not `RUN`** — the original's rule
  (`docs/file-formats.md` §2.6.2 a rows 34–35, VA `0x411F79`): grounded and
  `0 < |vx| ≤ 2.0` → `WALK`, `|vx| > 2.0` → `RUN`, tested with a strict `>`, so
  exactly 2.0 is `WALK`. `engine.state`'s fixed 3-tick hold
  (`MOVE_ANIM_TICKS_PER_POSE`, "chosen by eye") is replaced by each clip's own
  measured rate, in **1/256 pose per tick** — `WALK` `|vx|/0x700` = 73 at 2.0
  (3.5 ticks/pose), `RUN` `|vx|>>11` = 80 at 2.5 — accumulated as an integer, so
  the rate cannot drift; `Player.anim_ticks` becomes `anim_phase`. `RUN` stays in
  the clip table (it needs a speed above 2.0, which the engine does not have) and
  `slice`'s `clips:` line now names only the clips actually drawn, so
  `slice --world VILLAGE --frames 120` prints `clips: STA1 61, WALK 59` (was
  `STA1 61, RUN 59`). Supersedes the "still draws `RUN` until AN3b" note below;
  air states remain AN4's.
- **Player poses are placed at origin + (dx, dy), y down, mirrored about the
  origin column** (`docs/file-formats.md` §2.6.2 c). `render_tiles` no longer
  bottom-pins and centres the pose and discards `dx`/`dy`; the origin is the
  collision box's centre column and feet row (a documented choice, Q39).
  `anim-clip` prints an `anchor:` line (`RUN` 8 px offset-placed vs 9 px
  bottom-pinned, `WALK` 4 px both). The `(dx, −dy)` composite is gone, and the
  stale "slow-walk" / "below 2.0" wording is corrected (the original draws
  `WALK` for `0 < |vx| ≤ 2.0`; this engine still draws `RUN` until AN3b).
- **The player's clip choice is data: a tag-keyed clip table plus a pure
  `select_clip(player)`.** `engine.level.load_move_poses` (one hard-coded clip)
  becomes `load_clip_table`, which resolves **any** clip tag to its whole-body
  poses (`Hero`'s `STA1` and `RUN` today, a later tag without touching the
  loader), and `engine.state.select_clip(player)` returns the `(clip tag, pose
  index)` pair as a pure function of the player. The whole stand/run rule is one
  table — `MOTION_CLIP_TAGS`: `vx != 0` → `RUN`, else `STA1` (PR #64's choice,
  unchanged) — so Q38's `WALK` question is a one-line change and AN4/AN5/AN6
  change the selector, not the render path. `render_tiles` resolves the pair
  through `Level.clip_pose`, so no sprite id or per-clip branch is left in it.
  Behaviour-neutral: all **120/120** rendered frames of
  `slice --world VILLAGE --frames 120` are byte-identical before and after, and
  the only report change is a new line naming what was drawn and for how many
  ticks — `clips: STA1 61, RUN 59` on that run (the 62 airborne ticks resolve as
  before: 50 `RUN`, 12 `STA1`, since the air clips arrive with AN4).
- Player physics tuned to the rates measured from `LOMAX.EXE` (P6):
  `WALK_SPEED` 2.0, `GRAVITY` 0.35 → **0.375**, `JUMP_SPEED` −5.5 → **−4.0**,
  `MAX_FALL` 8.0 → **6.0** px/tick, each with its virtual-address citation in
  the `entities.py` comment and a unit test pinning value and source. The
  measured 16.16-fixed-point immediates and the two mechanics the engine's
  simple model does not yet reproduce (post-jump gravity lockout, hold-to-rise
  counter) are recorded in `docs/file-formats.md` §2.9.
- `docs/roadmap/43-demo-plan.md` §6 no longer calls option C "unbudgeted": the
  three research cards are folded into a real estimate. C now splits into a
  costed **animated** slice (window + tile-art port + population density,
  ≈$0.99–$1.49, 6–9 cards) and a **playable** slice that stays a milestone
  gated on `Q32` (which `GNMY` entry is the spawn/collectable/exit), with the
  experiment priced at ≈$0.17–$0.33 rather than a total invented. §2 and §7
  updated to match.
- README rewritten as an alpha install/launch/configure guide: what works and what
  does not, three install paths, the config file and its five keys, a command
  reference with exit codes, and a troubleshooting table keyed on the strings the
  CLI prints. Documents the per-command leniency: `present` ignores name case and
  resolves one level of nesting, `doctor` matches retail names exactly,
  `measure` globs worlds recursively but probes folders at the root, `slice`
  expects `WORLDS/VILLAGE.WLD` literally.
- `docs/file-formats.md` §2.4/§2.8: the `MAP` payload is `N` big-endian `u16`
  tile words then `N` collision bytes (not 3 bytes interleaved per cell); a
  `TTAB` record is 16 bytes = four `[16-bit index word, flag word]` cells (not
  four 13-bit indices). The map word is a direct `TTAB` record index; the flag
  word carries the flip pair (bits 13-14) and the palette (bits 8-11).
- `docs/research/05-open-questions.md`: Q20, Q21, Q22 and Q27 answered; Q8, Q9
  and Q31 narrowed by the same correction.
- The `TTAB` flip claim is split into its two grades everywhere it appears
  (`docs/file-formats.md` §2.4/§2.8, `docs/research/05-open-questions.md`,
  `art.py`, `renderer.py`, `probe_tiles.py`, `native/renderer.h`): *bits 13-14
  are the flip pair* is `[V]` (exactly three combinations across 150,244 retail
  cells, every other high bit zero), while *which bit is horizontal* is the
  decoder's convention `[H]` — nothing has compared a render against the game.
  Q21 now answers only the bit roles; the pairing is the new open question
  **Q33**, and `probe-tiles` prints the axis names as a convention. Docstrings
  and comments only: no decode behaviour changed and no test was touched.
- Re-graded the caveats the CLI prints instead of calling `Q23`/`Q24`
  unresolved: `art export` now reports `sprite frames: not exported`
  (sprite-frame export is not implemented) and notes that the `ANIM` record
  layout is verified 566/566 (`docs/file-formats.md` §2.6); the `slice`/`present`
  spawn and collect lines and the `new_game_state` docstring now state that the
  `GNMY` entry layout is verified — `size`/`type`/`x`/`y` all [V], with `size`
  the entry length and `x`/`y` pixel coordinates (§2.5) — and only the
  spawn/exit/collectable *semantics* are unverified (`Q32` in
  `docs/research/05-open-questions.md`). The placeholder spawn itself is
  unchanged. `wldscan` and `measure` docstrings no longer describe the `ANIM`
  layout as unknown or unmeasured — those modules simply do not decode it.

### Fixed

- **Every sprite we drew was the neighbouring one: the `NMY` keyframe's sprite
  byte is 1-based.** `anim_clip` read the byte as a 0-based `type_index`, so
  each clip resolved to the chunk before the one it names — `RUN` drew `SPIN`'s
  54×57 art, `WALK` drew a cape and a boot, `STA1` drew a 14×23 fragment, and
  the maintainer's six state labels were all off by one. The byte is the sprite
  table slot `type_index + 1` (reader `inc edi` at VA `0x414A9A`, resolver reads
  the raw byte with no offset at `0x4163FC`; `[V]`, `docs/file-formats.md`
  §2.6.1), and the mapping now lives in one place
  (`anim_clip.chunk_index_for_sprite` / `sprite_for`). Byte 0 stays unresolvable
  and out-of-bank bytes are still gaps. Re-rendered on the retail install:
  `Hero.WALK`'s 10 poses, `Hero.RUN`'s 12 and `Hero.STA1`'s 7 each show one
  coherent character, and the standing sprite the engine draws is now `STA1`'s
  44×47–49 whole body instead of the 54×41 chunk next door.
- **`step == 0` now draws nothing instead of a frame.** The frame resolver
  returns NULL for a zero step (VA `0x4163D3`), and `anim_clip.frame_for_step`
  returns `None` for it (previously it wrapped to the chunk's *last* frame);
  such a keyframe is reported unresolved, its step is dropped from the pose
  list, and no pose invents frame 0. Pinned by
  `tests/unit/test_anim_clip.py::test_step_zero_draws_nothing`.

- `measure --json` and `probe-anim-nmy --json` now refuse a report destination
  inside the game folder, with the same wording and exit code as every other
  writer (`error: refusing to write inside the game folder (<dir>); choose an
  output directory outside it`, exit 2, nothing created). They were the last two
  paths that would drop a derived file into the install; `--json` outside the
  install, and the JSON-on-stdout `--quiet` form, are unchanged.
- `anim-nmy` refuses a `*.WLD` that is not a world container the way `slice`
  and `present` already did: one `error: cannot read …` line and exit 1,
  instead of a `WLDParseError` traceback.
- `export` and the M4 renderer now decode the corrected `MAP`/`TTAB` layouts
  (port of the map→tile pipeline findings, `docs/file-formats.md` §2.4): a
  `MAP` is `N` big-endian `u16` tile words — each a **direct `TTAB` record
  index** — then `N` collision bytes, and a `TTAB` record is 16 bytes of four
  `[index word, flag word]` cells, the flag word carrying an H/V flip (bits
  13-14) and a palette (bits 8-11). The exporter reports the resolved map→tile
  link (no longer "unresolved (Q20)") and the corrected counts (16-byte
  framing, 0 out-of-bank), and `renderer.blit_tile` honours the flips. The
  `native/renderer.c` port stays bit-for-bit with the Python oracle.
- `probe-tiles --json` follows that same rule: a report destination inside the
  game folder is refused with the shared message and exit 2, nothing created.
  The command landed alongside the guard for the other two readers, so it was
  the one remaining `--json` path that could drop a file into the install.

## [0.4.0-alpha.1] — 2026-11-18

The M2–M4 vertical slice: decoded data layer, headless engine, 16-bit
renderer with a C99 hot path, a presenter you can look at, and the runbook
that ties them together. Everything below under *Added* since 0.1.0.

### Added

- Token-cost measurement and reduction analysis: `scripts/token_cost_report.py`
  joins the board's `worker_session_id` against per-call `logs/agent.log` lines
  and now splits input into **cached vs fresh** (from the per-call `cache=`
  field), so the processed-vs-billed split is reproducible
  (`docs/roadmap/41-measured-cost.md`). `docs/roadmap/42-input-token-reduction.md`
  shows the 91:1 input:output headline is a cache artifact — 2.4:1 fresh:output,
  ~$10 off-peak rather than the ~$104 the raw number implies — and ranks the
  measured levers on `calls × context`.
- Research report: platform assessment (Win32/MFC/DirectDraw 7, not DOS),
  three-layer resolution analysis, prior-art and licence review, ranked
  improvement backlog, open questions, cited source list.
- `lomax-modern` CLI with two read-only commands:
  - `doctor <game_dir>` — install inventory (presence, counts, sizes, SHA-256 of
    the executable, world-file listing). Prints no file contents.
  - `wldscan <file>` — `.WLD` chunk scanner that ranks header hypotheses
    (tag/size order, endianness, size semantics) and reports tag names and
    offsets without decoding payloads.
- Synthetic chunk-container fixtures and 16 unit tests, including negative cases
  (unaligned sizes, truncation, garbage, unknown tags).
- Measurement probe: `lomax-modern measure` / `scripts/measure_worlds.py` reports
  the chunk sequence and counts per world file, the plane-width histogram per
  section (the number that decides the widescreen ceiling), the HEAD endianness
  vote, RIFF/WAVE formats in `SFX`/`AMBIENT`/`JINGLES`, `GAME.TXT` structure and
  `DEMOS` framing — read-only, sizes and header fields only, with the documented
  HEAD layout labelled as a hypothesis until real files confirm it.
- **First measurements against the retail PC install** (`06-measurements-and-improvements.md`):
  - `.WLD` container confirmed on 9/9 files: tag[4] space-padded + big-endian
    `u32` payload size; order includes the previously undocumented `PARA`,
    `MACR`, `PAGE`.
  - `HEAD` width/height verified on **104/104 planes** by cross-checking the
    sibling `MAP` (3 bytes per 16x16 cell, padded to 4). `CELL` payloads are
    whole 64-byte cells (14,974 cells).
  - 104 plane widths measured: 16 are narrower than 432 px, 18 narrower than
    512, 24 narrower than 640 — so the 512 px widescreen ceiling is a code
    limit, not a level-data limit.
  - All 82 audio files are RIFF/WAVE mono 22,050 Hz 16-bit with a 44-byte
    header; `DEMOS` are fixed 2,048/8,192-byte recordings; `GAME.TXT` is
    19,532 bytes / 1,321 lines with no non-ASCII bytes.
  - `LOMAX.EXE` imports `DINPUT.dll`, so DirectInput is used by the PC build.
  - `measure.py`'s first geometry heuristic was replaced by the `MAP`
    cross-check after it discarded 69 of 104 real planes.
- Opt-in integration tests behind `LOMAX_GAME_DIR`.
- **Presenter data layer (M4)**: `lomax_modern.scaler` — pure, dependency-free,
  integer-only scaling for the 16-bit `B5G6R5` framebuffer:
  - `nearest` (exact block replication, invents no colour) and `epx_aa` (Scale2x/
    EPX corner rule with fractional edge anti-aliasing; index copies in
    palettised mode, and the transparent key is never painted into a sprite);
  - `fit_scale` / `present` — largest integer scale that fits, shared by both
    axes so aspect is never stretched, explicit letterbox/pillarbox offsets and
    per-side pads, optional `max_scale`;
  - `Image` buffer type with explicit little-endian `B5G6R5` conversion, and
    `pack_rgb565`/`unpack_rgb565` in the hardware's 5/6/5 units.
  - 50 unit tests over synthetic buffers, including the negative cases (no
    smear of 1-px dither, no erasure of 1-px detail, ≤50 % neighbour coverage,
    no colour outside the 3x3 window, rejection of fractional/zero factors and
    of surfaces too small for any integer fit).
- `examples/scale_demo.py` — side-by-side demonstration of both filters on a
  generated 16x16 sprite: ASCII in indexed mode (diffable) plus an optional
  truecolour PNG written with `zlib` only.
- `lomax_modern.wld` — a `.WLD` parser/writer that reads a world file into
  `Chunk`/`World` records and re-emits it byte-for-byte. Only the verified
  layout is interpreted (chunk header `tag[4]` + big-endian `u32` payload size,
  `HEAD` width/height, whole 64-byte `CELL` count, `MAP` cell/padding math);
  every other tag (`TTAB`, `ANIM`, `NMY`, `MACR`, `PAGE`, ...) round-trips as
  opaque bytes. Round-trip is proven against all 9 retail world files
  (SHA-256 in == out).
- `lomax-modern probe-anim-nmy` — a structural probe for the `ANIM`/`NMY`/`GNMY`
  chunks that reports offsets, sizes and token-stream diagnostics, then scores
  candidate record framings by how cleanly each consumes the chunks. Every
  framing is labelled a hypothesis (or `retracted` for the two falsified `[S2]`
  claims); the group prints `unresolved` when no framing wins. No layout is
  asserted and no payload is decoded. Run against the retail install it shows:
  `ANIM` only **44/566** chunk sizes are multiples of 0x38 (so the "array of
  0x38-byte records" claim stays retracted), `NMY`'s "`u16` size + NUL name"
  walk consumes **0/9** chunks, and `GNMY`'s `u16` size + `u16` type walk holds
  on **104/104** chunks (3,593 entries). `docs/file-formats.md` §2.5–2.6 and the
  Q23/Q24 open questions were corrected to these numbers.
- `lomax-modern wld roundtrip [--check]` — re-parses every `WORLDS/*.WLD` file
  (a single file, or the whole folder via `LOMAX_GAME_DIR`/`--game-dir`),
  re-emits it in memory and reports per-file `identical`/`DIFFERENT` without
  ever printing payload bytes or a digest. `--check` exits non-zero on the
  first mismatch. `python -m lomax_modern` now works via a new `__main__.py`.
- Local-only game-data layout: `scripts/new_game_folder.sh` creates one slot per
  repository outside every git working tree, and `.gitignore` covers
  `game-files/`, `gamedata/`, `GAMES/` as a second line of defence.
- **`ANIM`/`NMY` framings recovered from `LOMAX.EXE` (LMX-11)** — `lomax_modern.anim_nmy`
  plus `lomax-modern anim-nmy`, which decodes and validates the recovered sprite and
  type-table framings against an install (read-only, counts only). `ANIM` is a
  12-byte header + `n` frames (`i16` width/height, `u16` fields, then `w·h`
  (or packed 4-bit `(w·h)>>1`) pixel bytes) — **566/566** chunks parse cleanly;
  `NMY` is a variable-length name + binary-tail type table (tag/animations/frames)
  — **9/9** parse cleanly, and each world's record count equals its max `GNMY`
  type index + 1. Addresses and the load chain are in `docs/file-formats.md`
  §2.8. Unit tests use synthetic fixtures only.
- CI workflow: Python 3.10–3.13, byte-compile, unit tests, CLI smoke test.
- Project scaffolding: `AGENTS.md`, `CONTRIBUTING.md`, `docs/architecture.md`,
  `docs/development.md`, `docs/file-formats.md`, `.gitignore` covering game data.
- **Engine core (M3) — vertical slice**: `lomax_modern.engine`, the simulation
  half of the own engine, and `lomax-modern slice`, a headless vertical-slice
  runner:
  - `level` — loads a `.WLD` into a playable grid via `wld` + `art`, with a
    `CollisionModel` that uses only the measured 0-vs-non-zero rule (`0`
    passable, non-zero solid `[H]`), preserves every collision byte verbatim,
    and retracts the documented `[D]` bit-field.
  - `state` — a fixed **60 Hz** tick: input, gravity, axis-separated movement
    and collision resolution (player bounded by the level edge), collect and
    exit detection, and a JSON-serialisable `Snapshot` save-state design.
  - `render` — a 16-bit `B5G6R5` `Frame` (little-endian `u16` words) and a
    camera that composes the collision grid plus player/collectible/exit
    markers at the native 320x240 viewport; the art blit/palette path is M4's.
  - `run` — `run_slice`, the headless harness that reports ticks, frames, the
    collision-byte histogram, and a clean exit, without a display or
    `LOMAX.EXE`.
  - 23 unit tests over synthetic worlds (loading, collision model, gravity,
    walking, wall/floor collision, jump, collect, exit, next-level transition,
    fixed timestep, save-state round-trip, `B5G6R5` packing, frame
    serialisation, camera, rendering, the headless runner).
- **Renderer (M4) — 16-bit blit**: `lomax_modern.renderer`, the own-engine
  renderer, plus a C99 core in `native/`:
  - a 16-bit `B5G6R5` `Framebuffer` with palette lookup and the cell/tile blit
    path from decoded `CELL`/`TTAB`, honouring transparency (index 0 leaves the
    destination pixel untouched, so the key colour never leaks);
  - `rgb15_to_rgb565` — the 15-bit `HEAD` palette widened to `B5G6R5` (green
    5→6 by bit replication, `[H]`) with its inverse for round-tripping;
  - `blit_map_field` — the raw `MAP` byte drawn as greyscale, because the
    map→tile art link is still unresolved (Q20); no art is invented;
  - `fade_surface_width` — the fade/dissolve surface rule `⌈w/32⌉·32`, the
    ceiling we own and will lift at M9;
  - `native/` reproduces the palette/blit/fade path bit-for-bit in C99, built
    only in CI (`make -C native`), with a headless smoke binary asserting the
    same golden `B5G6R5` words the Python oracle grades;
  - 34 unit tests over synthetic fixtures, including the hand-derived golden
    frame (transparent key never painted, green 5→6 expansion pinned).
- **Presenter CLI (M4)**: `lomax-modern present <game_dir>` — the engine frame
  through the presentation layer, with the config file written on first run:
  - `config.py` — versioned, validated JSON (`modern`, `filter`, `surface`,
    `scale`) at the platform config path (`--config` / `$LOMAX_CONFIG`
    override). Modern defaults are 1920x1080, `epx-aa`, auto integer scale;
    authentic is a whole profile (`--authentic`: native 320x240, `nearest`).
    Flags apply to one run; `--save` persists the effective settings.
  - `install.py` — the P5 gate: a file-by-file manifest (names, counts, sizes;
    no contents, no digests). Required: `LOMAX.EXE` and `WORLDS/` with at least
    one `*.WLD`. Expected: `SFX/`, `AMBIENT/`, `JINGLES/`, `DEMOS/`, reported as
    incomplete but non-fatal. Name case is ignored and exactly one level of
    nested install (retail folder copied inside the slot) is resolved.
  - `presenter.py` — one plan (source size, surface, integer fit, filter) and
    one call to `scaler.present`; a pinned scale that does not fit is refused
    with the largest integer fit instead of being silently shrunk.
  - `present --frame out.png` writes the padded surface with the stdlib PNG
    writer. There is no window in this build (the Win32 presenter remains
    future), and the frame is the engine's geometric frame: the `MAP`→`TTAB`
    art link (Q20) is still unresolved, so no art is invented to fill it.
  - `engine.run_slice` accepts an explicit world path, so a resolved install
    with lower-case folder names runs without renaming the user's files.
  - 79 unit tests over synthetic installs and frames: first-run config, schema
    rejection, modern/authentic resolution, `--save` persistence, manifest
    refusal, nested and case-insensitive layouts, runtime filter change (the
    written frame differs), and scale refusal.
- **Conformance harness (M4)**: `lomax_modern.conformance` +
  `python -m lomax_modern.conformance` — renders synthetic scenes (own cells,
  own palettes, deliberate index-0 holes) through the renderer and asserts the
  output pixels:
  - **depth 16 vs 24**: the same scene rendered as a 16-bit `B5G6R5` frame and
    as an independent `RGB888` reference that shares no blit code, compared with
    a tolerance *measured* by enumerating all 32,768 15-bit words — red and blue
    must match exactly, green may differ by at most 2/255 (its 5→6→5 round
    trip);
  - **transparency**: every index-0 source pixel must still show the background
    at both depths, and the transparent key colour must appear nowhere in the
    frame (the fixture rejects an ambiguous palette, so the assertion is not
    vacuous);
  - **no shimmer at integer scale**: every source pixel becomes a uniform
    `k x k` block, a one-source-pixel scroll moves the output by exactly `k`
    pixels, and a 2.5x surface applies 2x with integer pads;
  - headless by construction (no display, window, GPU, `LOMAX.EXE` or game data)
    and run as its own CI step; 31 unit tests, including negative cases that
    hand the harness a truncated green channel, a key-colour leak, a placement
    offset and a fractional-scale presentation and require it to fail.
- **Runbook + data manifest (M2/M7, docs only)**: `docs/runbook.md`, linked from
  the README, takes a new user from `pip install` to `lomax-modern present` with
  only their own unpacked game directory:
  - the Q29 manifest in full — which entries are **required** (`LOMAX.EXE`
    presence, `WORLDS/` with ≥1 `*.WLD`) and which are **expected but
    non-fatal** (`SFX/`, `AMBIENT/`, `JINGLES/`, `DEMOS/`, `GAME.TXT`), with
    which of them the engine actually reads today (only `WORLDS/*.WLD`), plus
    the case-insensitivity and one-level-nesting rules;
  - install, run, the modern-defaults/authentic toggle and the config-file
    reference (location per platform, keys, `--save`, unknown-key rejection);
  - an honest controls section: **no interactive input in this build** (the
    engine runs a scripted input for `--ticks`; keyboard/pad is M5/v0.7) — no
    invented key bindings;
  - an honest audio section: **there is no music track** (the PC build's music
    was CD audio; the installed data holds 67 SFX, 12 ambient loops and 3
    jingles → 82 WAVs), nothing bundled, downloaded or extracted;
  - the missing-data behaviour (required vs expected verdicts, exit codes, typo
    and nesting cases) and the platform/packaging status (Linux AppImage +
    Windows `.exe` at M7/v0.8, macOS deferred, no store).
- `docs/development.md` — the local game-data layout now has **one** slot, an
  unpacked install; the disc-image slot is gone, since an unpacked directory is
  the project's only input.
- **Measurement (2026-11-18)**: the `MAP` collision byte is near-uniform over
  all 256 values across the 104 retail planes (`0x00` 81–95 % by world, `0x01`
  the clear second in playable worlds) — retracting the `[D]` "`0x80` solid /
  `0xC0` one-way" bit-field and filing the byte's true semantics as **Q31**.

### Fixed

- `renderer.Framebuffer.to_rgba()` over-brightened green: the 6-bit channel was
  widened with `g<<2 | g>>2` instead of the bit-replicating `g<<2 | g>>4`, which
  changes 55 of the 64 green values — over-brightens 46 by up to 12/255, under-brightens 9 by up to 3/255. The expansion now lives in
  `renderer.rgb565_to_rgb8()` (5-bit red/blue `r<<3 | r>>2`, 6-bit green
  `g<<2 | g>>4`) and is pinned by pixel tests; found by the new depth 16 vs 24
  conformance harness.
- `engine.render.unpack_rgb565` had the same over-brightened green (it feeds
  `frame_to_rgba()`, i.e. every PNG the engine frame writes); now widened by bit
  replication too, matching `renderer.rgb565_to_rgb8`.
- `lomax-modern present` and `lomax-modern slice` no longer dump a traceback on
  a `*.WLD` that is not a world container: the `WLDParseError` is caught and
  reported as `error: cannot read <name>: offset …` with exit 1.

### Notes

- Format claims are graded V/D/H in `docs/file-formats.md`: the chunk container,
  `HEAD` dimensions, `MAP` cell math, `CELL` sizing, the audio formats and the
  `ANIM`/`NMY`/`GNMY` framings are verified against the retail install; `TTAB`
  internals (cell order, flag semantics) remain documented or hypothetical.
- The engine core (M3) is a Python reference simulation: a playable first world
  at the original 60 Hz, drawing a geometric frame from decoded `CELL`/`TTAB`/
  `MAP` data. The tile-art blit, palette transparency and the fade rule ship in
  `renderer.py` (+ C99 `native/`); scaling and filters stay in `scaler.py`.
  Composing them into the engine frame, entity/spawn placement (Q23) and the
  map→tile link (Q20) remain for the synthesis card.

## [0.1.0] - 2026-11-16

Initial research-phase scaffold.
