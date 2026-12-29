# Map and auto-save hand-play checklist

The maintainer's sign-off sheet (Q30) for the milestone of
[`roadmap/57-map-and-autosave-milestone.md`](roadmap/57-map-and-autosave-milestone.md). **It is not
done**: every box is unticked until the maintainer has played it. No version or tag is decided before
that. No game text, no frames.

Each line ends with what a script already showed, so you know where to look hardest:

- **[unit]** `python3 -m pytest tests -m "not realgame"` (synthetic data).
- **[real]** `LOMAX_GAME_DIR=<game folder> python3 -m pytest tests/integration/test_map_milestone_real.py`
  (the shipped `play --no-title`, map, levels and save; injected keys, the hero *teleported* to each
  end: glue, not play).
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

## The title screen

The design is [`roadmap/59-title-screen.md`](roadmap/59-title-screen.md). This block is part of the
maintainer's hand-play before the release (card T7, his); no box is ticked and nothing here has been
seen or heard on a real screen. **[unit]** here means `tests/unit/test_titlescreen.py`,
`test_cli_play_title.py`, `test_title_pad.py` or `test_launcher_title.py`, on synthetic art; `play`
with real art is not proven beyond what `tests/integration/test_title_screen_real.py` reaches.

Not built, so do not report: the two credit lines and their comet, the star bursts at the crate, the
scene's sounds, the hero's recorded play after landing, a restart of the scene, attract demos.

### Scene

- [ ] Plain `play` shows the title first: black, a fade in, a camera pan, lemmings on umbrellas, the
  logo flying in at about 4 s, the crate, the hero landing at about 12 s. Positions, drawing order
  and speed look like the original [H: your eye]. [unit: the tick formulas, `test_titlescene.py`]
- [ ] The prompt blinks; the copyright line and `lomax-modern <version>` under it are shown. [unit]
- [ ] Left alone, the menu opens by itself when the hero has landed (tick 745). [unit]
- [ ] After that, leave it for several minutes: the hero idles, birds, insects, water and the crate
  go on moving, also behind *Quit the game?*; the camera rests and no key moves him. [unit] [H: your eye]
- [ ] Any key skips to the hero's landing and opens the menu; that press chooses nothing. [unit]
- [ ] A key already held at the start (hold one while the game loads) does not open the menu until it
  is released and pressed again. [unit] [hand: from a real launcher click and a real keyboard]
- [ ] With a disc image: about 4 s of silence, then the title track; skipping the scene does not
  bring it earlier; it stops when you leave. [unit: cue and tick] [hand: sound]
- [ ] Without a disc image the title is silent and nothing fails. [unit]

### Menu

- [ ] No save: **New game** and **Quit**, cursor on New game. New game asks nothing, fades out and
  opens the map on LEVEL 1. [unit]
- [ ] With a save: **Continue**, **New game**, **Quit**, cursor on Continue, **Continue** in yellow and no hand. Up
  and Down move and stop at the ends; Enter chooses. [unit]
- [ ] **Continue** fades out to the map on the saved progress. [unit]
- [ ] **New game** asks "ERASE YOUR PROGRESS?" with **YES** and **NO**, **NO** in yellow. Enter on NO, or Esc, returns to the menu and the save is
  unchanged. [unit]
- [ ] Up, then Enter or Space, at that question resets the save and opens the map on LEVEL 1. [unit]
- [ ] **Quit** leaves at once; the save is unchanged. [unit]
- [ ] Esc on the scene and in the menu asks "QUIT THE GAME?"; no goes back to where you were, yes
  leaves. [unit]
- [ ] The window's close button quits at once. [unit: injected event] [hand: a real window button]
- [ ] With a controller: any button opens the menu, D-pad or stick moves, A or Start chooses, Back
  asks to quit (B too, in the menu); the prompt names a button. [unit] [hand: real pad]

### Flow and picture

- [ ] After the end-of-demo dialog the title comes back; Continue opens the map on LEVEL 6. [unit]
- [ ] A game over and Esc on the map never show the title. [unit]
- [ ] `--no-title`, `--unlock-map`, `--section` and the debug options show no title. [unit]
- [ ] `--new-game` opens the title without Continue. [unit]
- [ ] With `TITLE.WLD` missing (try it on a **copy** of the install): one note, then the map. [unit]
- [ ] `--widescreen` (16:9 and 16:10): the scene fills the whole width with more of the title's
  world, through the pan and at its end; no border, nothing stretched; the logo, copyright line,
  prompt, menu and bottom line are in the middle; no lemming appears or vanishes on screen.
  [unit: camera, centring, lemming band] [shot: 426 and 512, windowed and resized] [H: your eye]
- [ ] F11 and `--fullscreen` on the widescreen title show the whole picture: no border on a 16:9 screen. [hand:
  the builder's virtual X server has no window manager]
- [ ] The current choice is yellow, in the menu and in *Erase your progress?* and *Quit the
  game?* (there: the *yes* line, what Enter picks); no hand anywhere. [unit] [shot] [H: the shade]
- [ ] `--sprite-scale 2` and `4`, and `--authentic`: the title looks right and keeps its speed.
  [unit: frame size] [hand]
- [ ] The launcher's **Play** opens the title; with **Skip the title** ticked it opens the map.
  [unit: the command line] [hand: the window]

## The map (new save)

- [ ] The map opens after **Continue** or **New game** on the title. [unit]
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
- [ ] Finish LEVEL 6: the End-of-demo dialog, then the title; Continue opens the map on LEVEL 6.
  [unit]
- [ ] `play --new-game` resets without asking; after **New game** on its title the map is at LEVEL 1
  with 3 lives. [unit] [real: the reset]
- [ ] Damage the save (type rubbish into it): one notice line, a new game, and the old file kept as
  `save.json.bad-1`. [unit] [real]
- [ ] A direct start never changes the save: `--section`, `--sublevel`, `--modelled-through`,
  `--skip-entry`, `--world`, `--playfield`, `--debug-input` and every `--debug-*` cheat. [unit] [real:
  `--section`, `--skip-entry`, `--debug-lives`, `--debug-weapons --debug-helmet --debug-spare`]

## The launcher

- [ ] **Play** opens the title, then the map. [unit: the command line it builds] [hand: the window]
- [ ] **Debug: start at a level** starts that level and leaves the save alone. [unit] [hand]
- [ ] **Start over** asks first (default No); Yes resets the save. [unit] [hand]

## Not verified by any script

- Winning any section by playing it (all the finishes above are teleport glue).
- Sound of any kind.
- A real window manager: close button, focus change, fullscreen switch on the map.
- Windows and macOS, including their save folders (the paths are unit-tested only).
- The launcher window (no tkinter in the sandbox).
- Whether the glide, hop, fades and camera *feel* right.
