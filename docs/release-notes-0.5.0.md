# Lomax Modern 0.5.0 (demo)

Lomax Modern is a fan recreation of *The Adventures of Lomax* (Psygnosis,
1996/97), an engine that reads your own copy of the original's data. It is an
unofficial fan project, not affiliated with or endorsed by the rights holders.

This release is a demo: the first level only, ending with an "End of demo"
screen.

## What is in it

- The first level, playable with the keyboard.
- The original's sound effects and the level's CD music, read from your own
  game folder and your own disc image. Nothing from the game is included in
  the download.
- A launcher window: choose the game folder, check what was found, press Play.
- Windows (64-bit) and Linux (x86_64) builds that bring their own SDL2,
  SDL2_mixer and Tcl/Tk.

## What is new since 0.5.0-rc.1

- **Window and picture.** The game window can be resized and keeps the picture
  at the largest whole-number size that fits. `F11` toggles fullscreen.
  `--scale auto|N|fit` sets the window size.
- **Picture options.** `--filter sharp` smooths the picture when the window is
  not a whole-number multiple of the native size. `--scanlines` darkens one row
  per source row at 3x or larger (command line only, not in the launcher).
  `--widescreen 16:9` or `--widescreen 16:10` widens the view; it does not
  show more of the level.
- **Spare helmet.** With a spare helmet (a second helmet picked up while one
  is worn), `S` drops it. Walk into it to wear it, or keep it as the spare.
- **Checkpoints.** Checkpoints now switch to their touched look when you reach
  them.
- **Sparkles.** Helmets that come out of pots carry the same sparkle trail as
  the coins.
- **Defeat star.** The star of a defeated enemy (and of the hero's death) is a
  whole star; before, its right side ended in a hard vertical edge.
- **Lorock text box.** The message box now uses a more readable `shadow` look
  by default. `--textbox readable|spaced|plain|large|original` picks another;
  `--authentic` keeps the original box.
- **Helmet HUD.** The spare helmet in the HUD draws both of its layers.
- **Launcher.** New settings for widescreen, fullscreen, filter and the text
  box look, passed on to the game. The report has `Output:` and `Text box:`
  lines.

The [changelog](../CHANGELOG.md) has the full list.

## What you need

Your own copy of the original game (the install folder with `WORLDS/` and
`SFX/`) and, for music, your own disc image (`.cue` with its `.bin`). This
project provides neither and does not bypass any copy protection.

## How to run

- **Windows:** unzip `lomax-modern-0.5.0-windows-x64.zip` and run
  `lomax-modern-launcher.exe`.
- **Linux:** extract `lomax-modern-0.5.0-linux-x86_64.tar.gz` and run
  `./lomax-modern-launcher`.
- Then: choose your game folder, check the status lines, press **Play**.

Controls: arrows or `A`/`D` move, Space jumps (again in the air for the spin
attack), `E` throws the helmet, Right Ctrl runs, Down ducks, `S` drops the
spare helmet, Up or `W` climbs a rope, `P` pauses the music, `F11` toggles
fullscreen, Esc quits. The [README](../README.md) has the full table and
troubleshooting.

## Known limits

- First level only. The original's other levels, the map screen and saving are
  not part of this demo.
- The builds are unsigned, so Windows SmartScreen or your antivirus may warn
  about the exe. Download only from this repository's Releases page.
- The Windows build was built and smoke-tested on a CI runner. It has not been
  run on a real Windows machine with a real display and audio device by the
  author. The same holds for the launcher window on both systems.
- Sound needs a working audio device; music needs your disc image.

## Reporting bugs

Press **Copy report** in the launcher (or run `lomax-modern launcher --report`)
and paste the text into a GitHub issue. Do not attach game files.

## Checksums (SHA-256)

<filled by the release step>

## Licence

Code and documentation: MIT. SDL2 and SDL2_mixer: zlib. Notices are in
`THIRD_PARTY_NOTICES.txt` inside the download. The game's own data, music and
artwork belong to their owners and are not included.
