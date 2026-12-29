# Lomax Modern 0.5.0-rc.1 (demo)

Lomax Modern is a fan recreation of *The Adventures of Lomax* (Psygnosis,
1996/97), an engine that reads your own copy of the original's data. It is an
unofficial fan project, not affiliated with or endorsed by the rights holders.

This release candidate is a demo: the first level only, ending with an
"End of demo" screen.

## What is in it

- The first level, playable with the keyboard.
- The original's sound effects and the level's CD music, read from your own
  game folder and your own disc image. Nothing from the game is included in
  the download.
- A launcher window: choose the game folder, check what was found, press Play.
- Windows (64-bit) and Linux (x86_64) builds that bring their own SDL2,
  SDL2_mixer and Tcl/Tk.

## What you need

Your own copy of the original game (the install folder with `WORLDS/` and
`SFX/`) and, for music, your own disc image (`.cue` with its `.bin`). This
project provides neither and does not bypass any copy protection.

## How to run

- **Windows:** unzip `lomax-modern-0.5.0-rc.1-windows-x64.zip` and run
  `lomax-modern-launcher.exe`.
- **Linux:** extract `lomax-modern-0.5.0-rc.1-linux-x86_64.tar.gz` and run
  `./lomax-modern-launcher`.
- Then: choose your game folder, check the status lines, press **Play**.

Controls: arrows or `A`/`D` move, Space jumps (again in the air for the spin
attack), `E` throws the helmet, Right Ctrl runs, Down ducks, `P` pauses the
music, Esc quits. The [README](../README.md) has the full table and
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
