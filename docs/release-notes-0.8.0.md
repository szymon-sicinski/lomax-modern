# Lomax Modern 0.8.0

Lomax Modern is a fan recreation of *The Adventures of Lomax* (Psygnosis,
1996/97), an engine that reads your own copy of the original's data. It is an
unofficial fan project, not affiliated with or endorsed by the rights holders.

Map sections 1 to 6 play: levels 0.0 to 5.1, 14 levels in the worlds MEDIEVAL
and VILLAGE, plus five bonus levels. The game ends with an "End of demo" screen
after the Airship of level 5.1 is beaten. The other levels of the original are
not part of this version.

## What is new since 0.6.0

There is no 0.7 release.

- **Eleven more levels.** 1.0 to 5.1, after the three levels of 0.6.0, with the
  things in them: tilting rocks, the floating boot, rolling barrels, the
  blowfish, swinging logs, spikes, bending flowers, walking and exploding barrel
  enemies, rock showers, bridges to another plane, the barrel-cannon boxes,
  rising bubbles and the Airship fight.
- **A new weapon.** Besides the bubble weapon, pots now give a hook that pulls
  you to a platform or pole and launches you.
- **Five bonus levels.** Every 50 lemmings you free earn one: a 54-second level
  with things to collect and nothing that hurts, played at the end of the
  section.
- **A title screen** with **Continue**, **New game** and **Quit**.
- **The level map and auto-save.** Choose any section you have reached, LEVEL 1
  to LEVEL 6. Your progress is saved when you finish a section; there are no
  passwords.
- **Game controllers and vibration.** You can plug a controller in or out while
  playing. Vibration is off, low, medium or high.
- **Smoother sprites.** None, x2 or x4: the original art with smoother edges.
- **Faster drawing**, and a shorter pause between levels.
- **The launcher fits small and scaled-up screens**: **Play** is always visible
  and the settings scroll.

The [changelog](../CHANGELOG.md) lists every change in the order it was made, so
some early entries describe work that later entries finished.

## What you need

Your own copy of the original game (the install folder with `WORLDS/` and
`SFX/`) and, for music, your own disc image (`.cue` with its `.bin`). This
project provides neither and does not bypass any copy protection.

## How to run

- **Windows (64-bit):** unzip `lomax-modern-0.8.0-windows-x64.zip` and run
  `lomax-modern-launcher.exe`.
- **Linux (x86_64):** extract `lomax-modern-0.8.0-linux-x86_64.tar.gz` and run
  `./lomax-modern-launcher`. It needs glibc 2.35 or newer (Ubuntu 22.04 or
  later).
- Then: choose your game folder, check the status lines, press **Play**.

## Controls

| Action | Keyboard | Controller |
|---|---|---|
| Move | Arrows or `A` / `D` | D-pad or left stick |
| Jump (again in the air: spin attack) | Space | A (Cross) |
| Throw the helmet | `E` | X (Square) |
| Use the selected weapon | `Q` | B (Circle) |
| Drop the spare helmet | `S` | Y (Triangle) |
| Weapon wheel | `Tab` | LB (L1) |
| Run | Right Ctrl | RT (R2) or RB (R1) |
| Duck / climb | Down / Up or `W` | D-pad or stick down / up |
| Leave (asks first) | Esc | Start |
| Pause the music | `P` | Right stick click |
| Fullscreen | `F11` | keyboard only |

The [README](../README.md) has the full table and troubleshooting, and
[usage.md](usage.md#game-controllers) has more about controllers.

## Tested on

The maintainer played on Linux with a PowerA 2.4 GHz wireless controller and
reports that the playtest checklists pass and that the game holds a steady 60
frames a second.

On Windows, the maintainer played all levels with a controller on a draft of the
0.8.0 build and reports that it works.

## Known limits

- The PowerA pad is the only real controller the author has tried. Whether a
  controller vibrates depends on the pad and its driver. A pad that goes silent
  without the system reporting it removed keeps its buttons held until the
  window loses focus or you press Esc.
- Nothing after level 5.1 is included, apart from the five bonus levels: no
  further worlds, ending or credits.
- The original's passwords, attract demos and continue screen are not included.
- The title scene is not complete (its background ambience is missing), and some
  small effects are not drawn, such as the star bursts of the bonus trapdoor and
  the barrel-cannons.
- Progress is saved only when you finish a section.
- `x4` sprites can be slow on weaker machines.
- Many behaviours are read from the original's executable and have not been
  compared with a recording of the original. Differences from the original may
  remain; please report them.
- The builds are unsigned, so Windows SmartScreen or your antivirus may warn
  about the exe. Download only from this repository's Releases page.
- Sound needs a working audio device; music needs your disc image.

## How this is made

The code is written by AI (Claude, by Anthropic, working as coding agents). The
maintainer manages the project and plays and tests the game by hand against the
original; no game files are included.

## Reporting bugs

Press **Copy report** in the launcher (or run `lomax-modern launcher --report`)
and paste the text into a GitHub issue. Do not attach game files.

## Checksums (SHA-256)

<filled by the release step>

## Licence

Code and documentation: MIT. SDL2 and SDL2_mixer: zlib. Notices are in
`THIRD_PARTY_NOTICES.txt` inside the download. The game's own data, music and
artwork belong to their owners and are not included.
