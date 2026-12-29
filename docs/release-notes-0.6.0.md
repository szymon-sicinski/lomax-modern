# Lomax Modern 0.6.0 (demo)

Lomax Modern is a fan recreation of *The Adventures of Lomax* (Psygnosis,
1996/97), an engine that reads your own copy of the original's data. It is an
unofficial fan project, not affiliated with or endorsed by the rights holders.

This release is a demo. Only the first three levels are finished and playable:
levels 0.0, 0.1 and 0.2, the first section of the first world, MEDIEVAL. The
game ends after the lift at the end of 0.2 with an "End of demo" screen. The
other levels of the original are not part of this version.

## What is new since 0.5.0

- **Three levels, connected.** 0.0, 0.1 and 0.2 now play one after the other.
  The `Exit` at the end of 0.0 and 0.1 leads to the next level, and the hero
  walks in. Lives, coins, helmets and weapon charges carry over. The launcher
  has a **Start at** list to begin at any of them, and its report says which
  rule found your game folder (a "found via" line).
- **New things in the levels.** Moving and sinking platforms; loose, falling
  and seesaw trees (the hero shows a push pose when he leans on a tree, and
  the view shakes when a tree lands); the water, which is see-through and in
  which the hero can drown; the fish you can stand on; the bomber balloon,
  with the bomb held in the pilot's hand until it is dropped; the beanstalk
  strips in front of the hero; signs.
- **Weapons.** `Tab` opens the weapon wheel on the ground. The pot in 0.2
  gives the bubble weapon, used with `Q`: it makes a bubble you can hop on.
  Inactive weapon icons are drawn faded. The pot's extra-life bubble no longer
  blinks.
- **The end of 0.2.** The lift at the end of 0.2 carries the hero up with the
  camera and sparkles, then the "End of demo" screen follows.
- **Falling and drowning.** Falling into a pit now plays the death burst
  before the screen goes black, and the music keeps playing afterwards.
  Drowning ends as in the original.
- **Fixes to movement.**
  - Steep slopes: a jump that starts on a slope no longer starts inside it,
    a hero who lands on a steep slope slides at once, and a coin that bounces
    on one turns downhill.
  - Hanging on a vine plays the original's idle sway, a thrown helmet that
    hits something comes back instead of flying through it, and the hero can
    use a spring while he is blinking after a hit.
  - The game no longer runs too fast after a level change.
  - Vine boughs that point right are drawn mirrored, like the original.
- **Debug options.** Four options for hand-testing (lives, helmet, spare
  helmet, all weapons) are off by default and are described only in
  [docs/usage.md](usage.md).

The [changelog](../CHANGELOG.md) has the full list.

## What you need

Your own copy of the original game (the install folder with `WORLDS/` and
`SFX/`) and, for music, your own disc image (`.cue` with its `.bin`). This
project provides neither and does not bypass any copy protection.

## How to run

- **Windows:** unzip `lomax-modern-0.6.0-windows-x64.zip` and run
  `lomax-modern-launcher.exe`.
- **Linux:** extract `lomax-modern-0.6.0-linux-x86_64.tar.gz` and run
  `./lomax-modern-launcher`.
- Then: choose your game folder, check the status lines, press **Play**.

## Controls

Arrows or `A`/`D` move, Space jumps (again in the air for the spin attack),
`E` throws the helmet, Right Ctrl runs, Down ducks, `Tab` opens the weapon
wheel (Left/Right turn it, `Tab` again closes it), `Q` uses the selected
weapon, `S` drops the spare helmet, Up or `W` climbs a rope, `P` pauses the
music, `F11` toggles fullscreen, Esc quits. The [README](../README.md) has the
full table and troubleshooting.

## Known limits

- Only levels 0.0, 0.1 and 0.2 are finished. The original's other levels, the
  map screen and saving are not part of this demo.
- Many behaviours are read from the original's executable and have not been
  compared with a recording of the original. Differences from the original may
  remain; please report them.
- The builds are unsigned, so Windows SmartScreen or your antivirus may warn
  about the exe. Download only from this repository's Releases page.
- The 0.6.0 Windows bundle has not been verified by the author on Windows at
  the time of writing.
- Sound needs a working audio device; music needs your disc image.

## How this is made

The code is written by AI (Claude, by Anthropic, through its Claude Code
tooling). The maintainer manages the project and plays and tests every change
by hand against the original game; no game files are included.

## Reporting bugs

Press **Copy report** in the launcher (or run `lomax-modern launcher --report`)
and paste the text into a GitHub issue. Do not attach game files.

## Checksums (SHA-256)

<filled by the release step>

## Licence

Code and documentation: MIT. SDL2 and SDL2_mixer: zlib. Notices are in
`THIRD_PARTY_NOTICES.txt` inside the download. The game's own data, music and
artwork belong to their owners and are not included.
