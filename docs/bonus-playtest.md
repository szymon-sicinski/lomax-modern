# Bonus level hand-play checklist

The maintainer's sign-off sheet (C9) for the milestone of
[`roadmap/58-bonus-levels-milestone.md`](roadmap/58-bonus-levels-milestone.md). **It is not done**:
every box is unticked until the maintainer has played it. No version or tag is decided before that,
and this page decides no release. No game art, no frames.

Each line ends with what a script already showed, so you know where to look hardest. `C1` to `C8`
are the lines of the acceptance sketch (roadmap 58 §11) that the check belongs to.

- **[unit]** `python3 -m pytest tests -m "not realgame"` (synthetic data).
- **[real]** `LOMAX_GAME_DIR=<game folder> python3 -m pytest tests/integration/test_bonus_*_real.py`
  (the real levels; no input, or the hero *teleported* to a lift or a pit: glue, not play).
- **[frame]** seen by the builder on 2026-12-28 in frames rendered by the engine from the real levels
  with no input. Not a real window, screen or keyboard.
- **[hand]** only you can show it.

A tick means "it does that". If not, file a debug-first fix card with the level and what you did and saw.

## Start a bonus level directly

`lomax-modern play "<game folder>" --bonus N`, N from 1 to 5 (levels 21.0 to 21.4). The launcher's
**Debug: start at a level** list has **Bonus level 1** to **5**. You start as a new game does (3 lives,
no coins, no helmet, no weapons), the save is neither read nor written, Esc and the close button quit
at once without a question, and the run ends when the level does.

`--debug-weapons`, `--debug-helmet` and `--debug-lives` work with `--bonus`. Play each level once
without them first: they change what you are judging.

## Earn one in the real flow

1. Back up `save.json` (paths in [`usage.md`](usage.md)), or on Linux use a throwaway folder:
   `XDG_DATA_HOME=/tmp/bonus-test lomax-modern play "<game folder>"`.
2. Finish one section, so that the file exists. Quit.
3. In `save.json` set `"freed_lemmings": 49`.
4. Start `play`, choose a section, defeat one enemy (the 50th), then finish the section. The bonus
   level follows, then the map.

`play --unlock-map` reads that file, lets you choose any section and writes nothing, so it is the
quick way to try the lift's look. It cannot show the two saves.

## In each of the five levels (C8)

Tick a box when the level did all of: loaded and looked complete; the hero dropped in and could be
steered; pots, coins and jump pads worked; no frame stalls; and you either reached the lift or can
say how far you got. Try both widths: the default (320 px) and `--widescreen` (426 px).

| Level | Start | Pit below | What to know | 320 | 426 |
|---|---|---|---|---|---|
| 21.0 | `--bonus 1` | yes | tall | [ ] | [ ] |
| 21.1 | `--bonus 2` | no | tall; seems to need the **bubble** weapon from a pot | [ ] | [ ] |
| 21.2 | `--bonus 3` | yes | tall; seems to need the **hook** (and so a helmet) from the pots | [ ] | [ ] |
| 21.3 | `--bonus 4` | yes, several | **wide and flat** (2960 × 320); magic boxes; watch the camera | [ ] | [ ] |
| 21.4 | `--bonus 5` | yes | tall; two thieves that take coins | [ ] | [ ] |

- [ ] Each of the five loads, draws and ends by its clock if you do nothing. [real: 320 and 426]
- [ ] The camera follows along the whole width of 21.3 and never shows past an edge. [real: hero
  teleported along it] [hand: while running and being fired from the boxes]

## The clock

- [ ] Digits at the bottom centre start at **54**. [unit] [frame]
- [ ] Below 10 one digit is shown, still centred. [unit]
- [ ] It stands at 54 until you have landed, then counts one a second. [unit] [real]
- [ ] It stands still while the weapon wheel is open. [unit]
- [ ] With `--widescreen` the digits stay centred. [unit] [frame]
- [ ] When you launch from the lift the digits disappear and the clock cannot run out. [unit]
- [ ] At 0: the **TIME OUT** banner near the top for about two seconds, no jingle, you cannot move,
  the picture and the music fade, the level ends. No life is lost. [unit] [real] [frame: the banner]
  [hand: sound]

## The three ways out (C5)

- [ ] **Lift:** hold Up under it. The banner and jingle of any finished section, then the map.
  [unit] [real: teleported under each of the five lifts]
- [ ] **Pit** (21.0, 21.2, 21.3, 21.4): a short fade, no banner, no life lost, the map. [unit]
  [real: teleported into a pit]
- [ ] **Time out:** as above. [unit] [real]
- [ ] Nothing in the five levels hurts you, so no death or game over should be possible. If you die,
  note where. (The death and game-over rules are tested on synthetic data only.) [unit]
- [ ] Coins, pots, lives and weapons you collect or lose inside are still yours afterwards. [unit]
- [ ] No enemy is inside, so the lemmings count does not move and no second bonus is earned. [hand]

## Waiting for the bonus (C1, C2)

- [ ] At the 50th freed lemming the **BONUS** sign lights in the HUD box and the count goes back to 0;
  nothing else happens yet. [unit]
- [ ] The sign stays lit until the bonus starts, and is off inside the bonus level. [unit]
- [ ] At the lift that ends the section, as you come near (from below), the trapdoor changes to the
  bonus look with a puff and a sound. The four star bursts of the original are **not drawn**. [unit]
  [hand]
- [ ] With no bonus waiting the lift looks and behaves as always, and the map follows. [unit]
- [ ] Freeing 50 more before the bonus plays still gives only one bonus. [unit]
- [ ] An `Exit` or a lost life keeps the waiting bonus; a game over loses it. [unit]
- [ ] The map has no bonus entry. [unit]

## Flow, order and save (C2, C3, C4, C6)

- [ ] The bonus level plays between the finished section and the map. [unit]
- [ ] The map then stands on the newly unlocked section, with what you ended the bonus with. [unit]
- [ ] **Replay earns:** finishing an old section again with a bonus waiting plays it. [unit]
- [ ] The next bonus is the next level: 21.0, 21.1, 21.2, 21.3, 21.4, then 21.0 again. [unit]
- [ ] Quit and start again between two bonuses: the order goes on where it was. [unit]
- [ ] `--new-game` or the launcher's **Start over** puts the order back to 21.0. [unit]
- [ ] After LEVEL 6 (the Airship): the bonus first, then the End-of-demo dialog, then the map. [unit]
- [ ] A save from before the bonus levels (version 1) still loads, with its progress. [unit]

## Leaving inside (C5, C6)

- [ ] **Esc** asks *Return to the map?*. `N` or Esc goes on exactly where you were, the clock too.
  [unit]
- [ ] `Y` or Enter: the map. The finished section is kept, the bonus counts as played, what you
  collected inside is gone. [unit]
- [ ] **Quit inside:** close the window during a bonus, start again. The same as above. [unit]

## Direct start (C7)

- [ ] `--bonus N` and the launcher rows leave your save as it was. [unit] [real: `--bonus` never
  asks where the save is]
- [ ] The launcher rows start the level they name. [unit] [hand: the window]

## Not proven

- **That a lift can be reached in 54 seconds in the original** (Q122 a). Routes to all five were
  found in this engine only (`file-formats.md` §2.68.i). A list of 21.0 replayed on the original's
  code separates from the engine after about 100 ticks, cause not traced. If a level feels
  impossible, say so: a time-out costs nothing.
- **That 21.1 needs the bubble and 21.2 the hook** (Q122 h): a search stopped, which is not a proof.
- **No recording of a bonus level exists** (Q121 a, Q122 i), so no look, sound or timing has been
  compared with what the original shows.
- **The backdrop.** Roadmap 58 questions Q23 and Q24 are answered and built: each backdrop `Parallax`
  draws its own art (O7a), the playfield ones are drawn behind the hero (O6), and the backdrop's
  animation, layers, order, lift, sway and blend are built (O7b). The sway's sense and pivot, the
  blend path and the order of sprites within one depth are guesses (Q122 d, e, f).
- **Winning any of the five by playing it, or the trigger reached by playing** (the tests set or
  script both).
- Sound of any kind, a real window manager, Windows, macOS, and the launcher window.
