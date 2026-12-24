# Map and auto-save hand-play checklist

The maintainer's sign-off sheet (Q30) for the milestone of
[`roadmap/57-map-and-autosave-milestone.md`](roadmap/57-map-and-autosave-milestone.md). **It is not
done**: every box is unticked until the maintainer has played it. No version or tag is decided before
that. No game text, no frames.

Each line ends with what a script already showed, so you know where to look hardest:

- **[unit]** `python3 -m pytest tests -m "not realgame"` (synthetic data).
- **[real]** `LOMAX_GAME_DIR=<game folder> python3 -m pytest tests/integration/test_map_milestone_real.py`
  (the shipped `play`, map, levels and save; injected keys, the hero *teleported* to each end: glue,
  not play).
- **[shot]** seen by the builder on 2026-12-24 in screen grabs of the real `play` under a virtual X
  server, some with real X key events. Not a real screen, keyboard or sound card.
- **[hand]** only you can show it.

A tick means "it does that". If not, file a debug-first fix card with what you did and saw.

## Which sections this covers

`MODELLED_THROUGH` is `(5, 1)`, so the release has sections **0 to 5**, shown as **LEVEL 1 to
LEVEL 6** (14 levels, Q27). The levels themselves have their own sheets:
[`section-0-playtest.md`](section-0-playtest.md) and [`levels-playtest.md`](levels-playtest.md).

## Before you start

- Start with `lomax-modern play "<game folder>"`, no level option.
- The save is `save.json` in your data folder (paths in [`usage.md`](usage.md)). Back it up, or on
  Linux use a throwaway one: `XDG_DATA_HOME=/tmp/map-test lomax-modern play "<game folder>"`.
- To reach the far end of the map without playing five sections, finish one section so the file
  exists, then set `"furthest_section": 5` in it.

## The map (new save)

- [ ] `play` opens on the map with no title screen and nothing to press first. [real] [shot]
- [ ] The wait before the picture appears is acceptable. The builder's sandbox took about 4 s to load
  the map (black window) on a loaded machine. [hand]
- [ ] The miniature stands on the first place and hops between its two poses. [unit] [shot: position only]
- [ ] The label at the top centre reads LEVEL 1. [unit] [shot]
- [ ] With a new save both arrows are dimmed, and LEFT and RIGHT do nothing. [unit] [shot: dimmed]
- [ ] The panel at the top right shows lives, lemmings and coins (3, 0, 0 on a new save). [unit] [shot]
- [ ] There is **no** password caption and no pad symbol anywhere. [unit] [shot]

## The map (all sections unlocked)

- [ ] The map opens on LEVEL 6: left arrow bright, right arrow dimmed; RIGHT does nothing. [unit] [shot]
- [ ] LEFT (arrow key) steps one section back; the miniature glides and the camera follows. [unit] [shot]
- [ ] LEFT down to LEVEL 1: the left arrow dims and one more LEFT does nothing. [unit] [shot]
- [ ] `A` and `D` step like the arrow keys. [unit] [shot]
- [ ] With `--keys original` only the arrow keys step. [unit]
- [ ] Keys pressed during a glide are ignored, not stored. [unit]
- [ ] Enter, keypad Enter and Space each start the section shown; pressed during the fade-in they do
  nothing. [unit] [real: Enter] [shot: Enter]
- [ ] The map fades in and out. [unit]
- [ ] With a disc image the map plays its own music, `P` pauses it, and it stops when the section
  starts. [real, `tests/integration/test_mapscreen_loop_real.py`: the track is requested, no sound]
  [hand: sound]
- [ ] `--widescreen`: a wider picture, the panel and label placed well. [shot]
- [ ] `--sprite-scale 2` and `4`: the same layout, smoothed art; glides stay smooth (scale 4 did not
  reach 60 fps in the sandbox). [unit] [shot]
- [ ] `--authentic`: 320 x 240 at 1x, the same map and save. [shot]

## Leaving

- [ ] Esc in a level asks before returning to the map; `N` or Esc goes on where you were. [unit] [shot]
- [ ] `Y` or Enter at that question returns to the map; the unfinished section is not kept. [unit] [real] [shot]
- [ ] Esc on the map asks before quitting; `N` or Esc stays on the map. [unit] [shot]
- [ ] `Y` or Enter at that question quits. [unit] [shot]
- [ ] The window's close button quits at once, with no question: on the map, in a level and with a
  question open. [unit] [real: in a level; injected event] [hand: a real window button]
- [ ] Quit in the middle of a section, start again: the map and counts are as before it. [unit] [real]

## Saving

- [ ] Finish a section: the map opens on the next one, and the panel shows what you ended with. [unit] [real]
- [ ] Quit and start again: the same section and counts; in the level your helmet, spare helmet,
  selected weapon and weapon charges are back. [unit] [real] [shot: counts and charges in the HUD]
- [ ] Replay LEVEL 1 with later equipment: you start with what you hold now. [unit] [real]
- [ ] Finish that replay: the save takes what you ended with, and LEVEL 6 stays unlocked. [unit] [real]
- [ ] Lose all lives: the map opens on the same section; nothing was saved. [unit] [real: game over set by hand]
- [ ] Start it again: you have your saved equipment and at least 3 lives. [unit] [real]
  (The top-up lasts for this session only: after a restart you have the saved number of lives.)
- [ ] Finish LEVEL 6: the End-of-demo dialog, then the map on LEVEL 6. [unit] [real]
- [ ] `play --new-game` starts again at LEVEL 1 with 3 lives, without asking. [unit] [real]
- [ ] Damage the save (type rubbish into it): one notice line, a new game, and the old file kept as
  `save.json.bad-1`. [unit] [real]
- [ ] A direct start never changes the save: `--section`, `--sublevel`, `--modelled-through`,
  `--skip-entry`, `--world`, `--playfield`, `--debug-input` and every `--debug-*` cheat. [unit] [real:
  `--section`, `--skip-entry`, `--debug-lives`, `--debug-weapons --debug-helmet --debug-spare`]

## The launcher

- [ ] **Play** opens the map. [unit: the command line it builds] [hand: the window]
- [ ] **Debug: start at a level** starts that level and leaves the save alone. [unit] [hand]
- [ ] **Start over** asks first (default No); Yes resets the save. [unit] [hand]

## Not verified by any script

- Winning any section by playing it (all the finishes above are teleport glue).
- Sound of any kind.
- A real window manager: close button, focus change, fullscreen switch on the map.
- Windows and macOS, including their save folders (the paths are unit-tested only).
- The launcher window (no tkinter in the sandbox).
- Whether the glide, hop, fades and camera *feel* right.
