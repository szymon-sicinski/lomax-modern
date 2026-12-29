# Controller hand-play checklist

The maintainer's hardware sheet (slice C7) for
[`roadmap/60-controller-and-rumble.md`](roadmap/60-controller-and-rumble.md), written for a PowerA
2.4 GHz wireless pad with a receiver. **Every box is unticked and this page records no result.** Only
a person with the pad can fill it. No game art, no frames.

The **Expected** column is what the code and [`usage.md`](usage.md#game-controllers) say should
happen. It is not something anyone has seen on your pad.

**How to fill it.** In **Result** tick `pass` or `fail`, or tick **Not tried**. For every `fail`,
and wherever a row asks for a note, write one line with the row ID. Send the findings as **one
comment per pad** ([template](#findings-one-comment-per-pad)).

**Order:** Linux (Nobara) first, then [Windows](#windows-from-the-ci-bundle). Run section 1 first: it
decides whether section 5 (vibration) applies.

## Setup (Linux)

From a checkout of `main`, with `G` set to your unpacked game folder:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -e .
export G="<game folder>"
export XDG_DATA_HOME="$HOME/lomax-pad-test"   # a throwaway save; your real one is not touched
git rev-parse --short HEAD; lomax-modern --version
```

The `export` lines apply to that terminal only. The rows use these commands; each table says which.

| Name | Command | What it gives |
|---|---|---|
| **TITLE** | `lomax-modern play "$G"` | The title, then the map |
| **LEVEL** | `lomax-modern play "$G" --unlock-map --debug-helmet --debug-spare --debug-weapons` | No title; the map with every section open, then a level with a helmet, a spare and weapons. The save is not written. Move left on the map to reach section 0 |
| **DIRECT** | `lomax-modern play "$G" --section 0 --sublevel 0 --debug-helmet --debug-spare --debug-weapons --debug-input` | Level 0.0 with no map. Esc or Start quits at once |
| **BONUS** | `lomax-modern play "$G" --bonus 1 --debug-helmet --debug-weapons --debug-input` | Bonus level 1 alone. Esc or Start quits at once |

`--debug-input` prints an `input:` line in the terminal whenever what the game reads changes, for
example `input: right jump`, then `input: (none)`.

## 1. What SDL sees

Receiver in, pad on: `lomax-modern doctor "$G"`.

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| D1 | Read the `controller:` line. **Copy it into the comment** | One line for your pad: `controller: <name>  type: …  rumble: …` | [ ] pass [ ] fail | [ ] |
| D2 | Note the **name** | Any name. It is not known in advance | [ ] pass [ ] fail | [ ] |
| D3 | Note the **type** (layout) | `xbox` or `unknown` for this generic Xbox-layout pad. Note any other value | [ ] pass [ ] fail | [ ] |
| D4 | Note **rumble** | `yes`, `no` or `unknown`; none is assumed. With `no` or `unknown`, a `hint:` line follows | [ ] pass [ ] fail | [ ] |
| D5 | Pull the receiver, run `doctor` again | `no controller seen` | [ ] pass [ ] fail | [ ] |

**If D4 says `no` or `unknown`, tick Not tried on every row of section 5** (except V1) and carry on:
pad input does not need vibration.

## 2. Buttons and sticks

The dead-zone rows (M-rows about the stick and trigger) are judged by hand; write what felt wrong.

### Title (TITLE)

For T6 to T8 the throwaway folder needs a save: finish a section in it, or copy your real `save.json`
to `$XDG_DATA_HOME/lomax-modern/` ([save paths](usage.md)).

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| T1 | On the title scene, press any pad button | The scene is skipped and the menu opens | [ ] pass [ ] fail | [ ] |
| T2 | Restart; push the stick, or pull RT, on the scene | Also counts as "any key" | [ ] pass [ ] fail | [ ] |
| T3 | D-pad up and down, then stick up and down | The yellow choice moves one entry per push and stops at the ends | [ ] pass [ ] fail | [ ] |
| T4 | Press Back | **Quit the game?** with **YES** and **NO**, **NO** in yellow and no button names | [ ] pass [ ] fail | [ ] |
| T5 | Press B on that question; press B again in the menu, then B once more | First B: no, back to the menu. Second B: asks again (B is Esc in the menu). Third B: closes it | [ ] pass [ ] fail | [ ] |
| T6 | With a save: choose **New game** with A | **Erase your progress?**, **NO** in yellow; D-pad and stick up/down move between YES and NO | [ ] pass [ ] fail | [ ] |
| T7 | Answer B | No: the menu again, the save kept | [ ] pass [ ] fail | [ ] |
| T8 | Choose **Continue** with Start | The map opens on the saved progress | [ ] pass [ ] fail | [ ] |
| T9 | With **New game**'s question open, keep holding the A that opened it; unplug and replug while holding | Nothing is chosen until A is released and pressed again | [ ] pass [ ] fail | [ ] |
| T10 | On the title, press Back and answer **Quit the game?** with Up, then A | The game closes | [ ] pass [ ] fail | [ ] |

### Map (TITLE, or LEVEL)

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| P1 | D-pad left/right, then stick left/right; hold one | One step per push; holding does not repeat | [ ] pass [ ] fail | [ ] |
| P2 | Press A on an open section | The level starts | [ ] pass [ ] fail | [ ] |
| P3 | On the map, press Back | Nothing happens | [ ] pass [ ] fail | [ ] |
| P4 | Press Start, and keep holding it | **Quit the game?** with the pad's key lines; the map stands still; the held Start answers nothing | [ ] pass [ ] fail | [ ] |
| P5 | Answer with B; ask again and answer with Back; ask again and press Start again | Each time: no, the map goes on | [ ] pass [ ] fail | [ ] |
| P6 | Ask again, answer with A | The game closes | [ ] pass [ ] fail | [ ] |

### Level (LEVEL)

Each button should do what the named key does.

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| M1 | D-pad left/right | Walks, as the arrow keys | [ ] pass [ ] fail | [ ] |
| M2 | Stick left/right | Walks, the same as the D-pad | [ ] pass [ ] fail | [ ] |
| M3 | Leave the stick at rest; then tilt it very slowly | No drift at rest; walking starts a little before half travel and stops as it returns, without flicker (note otherwise) | [ ] pass [ ] fail | [ ] |
| M4 | Hold stick left and D-pad right together | Neutral: Lomax does not walk | [ ] pass [ ] fail | [ ] |
| M5 | Stick and D-pad **up** on a rope | Climbs, as Up | [ ] pass [ ] fail | [ ] |
| M6 | Stick and D-pad **down** | Ducks, rolls or climbs down, as Down | [ ] pass [ ] fail | [ ] |
| M7 | Push the stick fully sideways, slightly tilted | Stays a plain walk: no duck or climb | [ ] pass [ ] fail | [ ] |
| M8 | A; hold it; A again in the air | Jump as Space, then SPIN | [ ] pass [ ] fail | [ ] |
| M9 | X, wearing the helmet | Throws it, as `E` | [ ] pass [ ] fail | [ ] |
| M10 | B | Uses the selected weapon, as `Q` | [ ] pass [ ] fail | [ ] |
| M11 | Y | Drops the spare helmet, as `S` | [ ] pass [ ] fail | [ ] |
| M12 | Standing still on the ground (no run, up or down held), press LB; release it | The weapon wheel opens and **stays open** | [ ] pass [ ] fail | [ ] |
| M13 | Wheel open: left and right with D-pad and stick | The wheel turns | [ ] pass [ ] fail | [ ] |
| M14 | Press LB again | The wheel closes with the chosen weapon; B uses it | [ ] pass [ ] fail | [ ] |
| M15 | Hold RT while walking; try a half pull | As Right Ctrl (run), from about half travel | [ ] pass [ ] fail | [ ] |
| M16 | Hold RB while walking | As RT | [ ] pass [ ] fail | [ ] |
| M17 | Back; left-stick click | Nothing happens | [ ] pass [ ] fail | [ ] |
| M18 | Right-stick click, with [music](usage.md) playing | The music pauses and resumes, as `P`; the game goes on. Without music: Not tried | [ ] pass [ ] fail | [ ] |
| M19 | Add `--keys original` to LEVEL and repeat a few rows | The pad layout is the same | [ ] pass [ ] fail | [ ] |

### Bonus (BONUS)

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| B1 | Move, jump, spin with stick, D-pad and A | As in a level | [ ] pass [ ] fail | [ ] |
| B2 | X, with the helmet | Throws it | [ ] pass [ ] fail | [ ] |
| B3 | Standing on the ground: LB, left/right, LB, then B | The wheel opens, turns, closes; B uses the weapon; the clock stands while the wheel is open | [ ] pass [ ] fail | [ ] |
| B4 | Hold up under the lift | You are launched and the level ends | [ ] pass [ ] fail | [ ] |
| B5 | Press Start (direct start) | The game closes at once, no question | [ ] pass [ ] fail | [ ] |

### Questions and end dialogs

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| Q1 | **LEVEL**, in a level: press Back (nothing happens), then Start | **Return to the map?** with the pad's key lines; the level stands still | [ ] pass [ ] fail | [ ] |
| Q2 | Hold right and A, press Start with a free finger (or use the keyboard's Esc), then answer B | The level goes on; nothing stays stuck. The answering press does not throw or use a weapon | [ ] pass [ ] fail | [ ] |
| Q3 | Ask again, press Start again | The level goes on: Start is no | [ ] pass [ ] fail | [ ] |
| Q3b | Ask again, answer A | The map; no level starts by itself | [ ] pass [ ] fail | [ ] |
| Q4 | A bonus level **earned** in the map flow ([how](bonus-playtest.md#earn-one-in-the-real-flow)): press Start | **Return to the map?**, answered as above | [ ] pass [ ] fail | [ ] |
| Q5 | The **End of demo** dialog: `lomax-modern play "$G" --section 5 --sublevel 1`, beat the Airship | The dialog says `Press any button to close.`; no close in the first 2 s; then any pad button closes it (and the game, on this direct start). Whether the fight can be won by hand is not verified: Not tried is a good answer | [ ] pass [ ] fail | [ ] |

## 3. Hot-plug (required)

Do all the rows in all four places, **without restarting the game**. While the pad is gone, the
keyboard must still work. To see whether SDL noticed, run `lomax-modern doctor "$G"` in a second
terminal (`export G=…` again there) and note what it lists.

With DIRECT and BONUS, "removed" should show as `input: (none)` in the terminal and Lomax
standing still, with no pause. A jump already in the air still comes down.

A press made in the quarter second after a pad arrives on the title is ignored on purpose.

For HT3, HP3, HL3 and HB3 (held while pulled) you may need a second pair of hands. On the title and
map, A chooses at once, so hold **X** there instead of A.

### Title (TITLE)

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| HT1 | In the menu: unplug the receiver, plug it back | The menu stays; nothing is chosen or moved. After a moment the pad works | [ ] pass [ ] fail | [ ] |
| HT2 | Switch the pad off (or let it sleep), wake it | Nothing is chosen or moved while it is off; the pad works after waking. **Note:** did `doctor` still list it while off, and did the waking press choose anything? | [ ] pass [ ] fail | [ ] |
| HT3 | Hold D-pad down and X, pull the receiver | The choice moves once and then nothing more happens | [ ] pass [ ] fail | [ ] |
| HT4 | Leave it out, use the arrows and Enter, then plug in | Keyboard works meanwhile; the pad then works with no phantom press and no stuck direction | [ ] pass [ ] fail | [ ] |
| HT5 | Make the pad quiet **without** unplugging (see below) | See below. **Note what happens** | [ ] pass [ ] fail | [ ] |
| HT6 | With **Quit the game?** open: unplug and replug | The question stays open; the pad then answers it | [ ] pass [ ] fail | [ ] |
| HT7 | Start the game with the receiver out, plug it in on the title | The pad works without restart | [ ] pass [ ] fail | [ ] |

### Map (TITLE or LEVEL)

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| HP1 | Unplug the receiver, plug it back | The map is unchanged; no level starts; the pad works | [ ] pass [ ] fail | [ ] |
| HP2 | Switch the pad off or let it sleep, wake it | The same. Note what `doctor` listed while off | [ ] pass [ ] fail | [ ] |
| HP3 | Hold right and X, pull the receiver | At most the one step of the push; no further steps, no level starts | [ ] pass [ ] fail | [ ] |
| HP4 | Leave it out, use the keyboard, plug in | Clean start: no phantom step or start | [ ] pass [ ] fail | [ ] |
| HP5 | Quiet pad (below), with right held | **Note what happens** | [ ] pass [ ] fail | [ ] |

### Level (DIRECT)

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| HL1 | Unplug the receiver, plug it back | No pause, no jump or throw; the pad works again | [ ] pass [ ] fail | [ ] |
| HL2 | Switch the pad off or let it sleep, wake it | Lomax does not move by himself; the pad works after waking. Note what `doctor` listed while off | [ ] pass [ ] fail | [ ] |
| HL3 | **Hold right and A, pull the receiver** | **Lomax stops** (after landing); `input: (none)` | [ ] pass [ ] fail | [ ] |
| HL4 | Plug back while holding nothing | No stuck direction, no phantom press; walking and jumping work | [ ] pass [ ] fail | [ ] |
| HL5 | Quiet pad (below), with right held | **Note what happens** | [ ] pass [ ] fail | [ ] |
| HL6 | With the weapon wheel open: unplug, replug, then LB | The wheel stays and does not turn by itself; LB closes it | [ ] pass [ ] fail | [ ] |

### Bonus (BONUS)

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| HB1 | Unplug the receiver, plug it back | No pause; the clock runs on; the pad works | [ ] pass [ ] fail | [ ] |
| HB2 | Switch the pad off or let it sleep, wake it | Lomax does not move by himself; the pad works after waking | [ ] pass [ ] fail | [ ] |
| HB3 | **Hold right and A, pull the receiver** | **Lomax stops** (after landing); `input: (none)` | [ ] pass [ ] fail | [ ] |
| HB4 | Plug back | No stuck direction, no phantom press | [ ] pass [ ] fail | [ ] |
| HB5 | Quiet pad (below), with right held | **Note what happens** | [ ] pass [ ] fail | [ ] |

### A quiet pad with no disconnect

Try what you can while holding right: walk out of the receiver's range, take a battery out, or let it
sleep if D-pad input does not keep it awake. Whether your pad and receiver can go quiet without SDL
reporting a removal is **not known**. Note which of these happens:

- SDL reports it gone: everything is released, as in the rows above.
- It does not: the direction stays held. This is the documented limit. It should end when the window
  loses focus or a question opens (keyboard Esc). Note whether that recovered it, and how you got
  the pad back.

## 4. Vibration strength and the test button

Skip if D4 was not `yes`. `lomax-modern launcher` opens the launcher.

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| S1 | Vibration **medium**, press **Test vibration** | A pulse of about 0.4 s that rises and falls; status `Vibration test sent.` | [ ] pass [ ] fail | [ ] |
| S2 | The same on **low**, then **high** | Weaker, then stronger than medium | [ ] pass [ ] fail | [ ] |
| S3 | The same on **off** | No vibration; `Vibration is off.` | [ ] pass [ ] fail | [ ] |
| S4 | Pull the receiver, press the button | `No controller found.` | [ ] pass [ ] fail | [ ] |
| S5 | Choose **high**, close and reopen the launcher | The row still says high | [ ] pass [ ] fail | [ ] |
| S6 | Press **Play** with **off**, get hurt in a level | No vibration | [ ] pass [ ] fail | [ ] |
| S7 | **LEVEL** with `--rumble low`, `medium`, `high`; use a jump pad in 0.0 each time | Three rising strengths. **Note which you would keep as default** | [ ] pass [ ] fail | [ ] |

## 5. Vibration events

Skip if D4 was not `yes` (V1 excepted). A level in brackets, such as (2.0), is section `S` = 2,
sub-level `L` = 0 in:

```bash
lomax-modern play "$G" --section S --sublevel L --debug-helmet --debug-weapons --debug-lives
```

For each row also note **Feel:** `weak`, `ok` or `strong` (and `too long` or `too short`). Each
strength and length is one line in `PATTERNS` in `src/lomax_modern/rumble.py`; a weak or strong row
is a one-line change. The default is `medium`. Far-off events are weaker or silent, like their sound.
To save the motors, effects are limited per second and per 10 s: in a busy moment weak ones are
dropped, and a stronger one replaces a weaker one.

| ID | Do | Expected | Result | Feel | Not tried |
|---|---|---|---|---|---|
| V1 | **D4 was `no` or `unknown`:** run **LEVEL** and get hurt | No vibration, input works, and one line `rumble: this controller reports no vibration; playing without it` | [ ] pass [ ] fail | — | [ ] |
| V2 | Hurt while wearing a helmet (0.0, an enemy) | A short jolt that fades | [ ] pass [ ] fail | | [ ] |
| V3 | Die: a second hit (the first takes the helmet), or a pit | The strongest effect, about 0.6 s, fading | [ ] pass [ ] fail | | [ ] |
| V4 | A barrel explodes (2.0) | One strong pulse | [ ] pass [ ] fail | | [ ] |
| V5 | The bomber balloon's bomb explodes (0.1) | One strong pulse | [ ] pass [ ] fail | | [ ] |
| V6 | Stand near the rolling boulders (2.0) | Short low thumps with the bounces; fainter or none when far | [ ] pass [ ] fail | | [ ] |
| V7 | Drop from high up (more than a full jump) | A short thud on landing | [ ] pass [ ] fail | | [ ] |
| V8 | Full held jump on flat ground | **Nothing** | [ ] pass [ ] fail | | [ ] |
| V9 | Bounce on an enemy or barrel from above | A very light tick | [ ] pass [ ] fail | | [ ] |
| V10 | Be fired from a Magic box (5.0 or 3.2) | A strong pulse that rises and falls | [ ] pass [ ] fail | | [ ] |
| V11 | Use a jump pad (0.0) | A light short pulse | [ ] pass [ ] fail | | [ ] |
| V12 | Catch something with the hook (3.0) | A short click | [ ] pass [ ] fail | | [ ] |
| V13 | A falling tree comes down (0.2) | A short low pulse | [ ] pass [ ] fail | | [ ] |
| V14 | The Airship releases a bomb or slams down (5.1) | A short low pulse | [ ] pass [ ] fail | | [ ] |
| V15 | A returned bomb hits the Airship (5.1) | A strong pulse | [ ] pass [ ] fail | | [ ] |
| V16 | Beat the Airship (5.1) | Three pulses | [ ] pass [ ] fail | | [ ] |
| V17 | Finish a section at a lift (0.2) | Two pulses. (An `Exit` gives none) | [ ] pass [ ] fail | | [ ] |
| V18 | Lose your last life (run without `--debug-lives`) | A long low rumble that fades | [ ] pass [ ] fail | | [ ] |
| V19 | Collect an extra life (`UP`, 3.1) | Two light pulses | [ ] pass [ ] fail | | [ ] |
| V20 | Free the 50th lemming: the bonus is earned ([how](bonus-playtest.md#earn-one-in-the-real-flow)) | Two light pulses | [ ] pass [ ] fail | | [ ] |
| V21 | **BONUS**, reach the lift | Two pulses | [ ] pass [ ] fail | | [ ] |
| V22 | **BONUS**, wait until the clock shows 10 | A very light pulse each second to the end | [ ] pass [ ] fail | | [ ] |
| V23 | Stay under water (0.2) until the air runs low | A light pulse at each of the three warnings | [ ] pass [ ] fail | | [ ] |
| V24 | Keep staying under until you drown | A low pulse about once a second | [ ] pass [ ] fail | | [ ] |
| V25 | Defeat an enemy (not by bouncing on it); pick up a weapon | Nothing: these rows are off | [ ] pass [ ] fail | | [ ] |
| V26 | Walk, jump, collect coins, throw the helmet for a minute | No buzzing from these | [ ] pass [ ] fail | | [ ] |

### Where it must stop

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| X1 | Use the title, the map and their questions | No vibration at all | [ ] pass [ ] fail | [ ] |
| X2 | **LEVEL**: press Start during a death rumble | Stops at once; nothing replays after you answer | [ ] pass [ ] fail | [ ] |
| X3 | Switch to another window during a rumble | Stops at once | [ ] pass [ ] fail | [ ] |
| X4 | Press `P` during a rumble, with music playing | Stops; stays off while paused. Without music: Not tried | [ ] pass [ ] fail | [ ] |
| X5 | Pull the receiver during a rumble; replug | Stops; nothing left running; later events vibrate again | [ ] pass [ ] fail | [ ] |
| X6 | Quit the game during a rumble | The pad is still | [ ] pass [ ] fail | [ ] |

## 6. `--authentic`

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| A1 | `lomax-modern play "$G" --authentic`: title, map, a level | The pad drives all three | [ ] pass [ ] fail | [ ] |
| A2 | In that level, get hurt | No vibration | [ ] pass [ ] fail | [ ] |
| A3 | Press Start there | The question names the pad's buttons | [ ] pass [ ] fail | [ ] |
| A4 | `lomax-modern play "$G" --authentic --rumble medium` | Refused: `error: --authentic cannot be combined with --rumble` | [ ] pass [ ] fail | [ ] |
| A5 | The launcher, authentic profile | The Vibration row and **Test vibration** are greyed out | [ ] pass [ ] fail | [ ] |

## 7. Linux permissions (udev)

Note first: is Steam running (it can take over pads), and what do `rpm -q SDL2 sdl2-compat
steam-devices` print?

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| U1 | `ls -l /dev/input/by-id/`; note the `…-event-joystick` entry | An entry for the receiver or pad | [ ] pass [ ] fail | [ ] |
| U2 | `getfacl /dev/input/by-id/<that entry>` | Your user can read and write it without `sudo` | [ ] pass [ ] fail | [ ] |
| U3 | Run `doctor` and the rows above **as your normal user** | No `sudo`, no hand-made udev rule needed. If one was, **write what you did** | [ ] pass [ ] fail | [ ] |
| U4 | Only if `doctor` shows no pad, or rumble is not `yes`: install `steam-devices`, replug, run `doctor` | Note the line before and after. No change can also mean the pad has no motors | [ ] pass [ ] fail | [ ] |

## Windows (from the CI bundle)

On GitHub: **Actions** → **build** → **Run workflow** on `main`, then download the
`lomax-modern-windows-x64` artifact and unpack it (and the zip inside). No Python is needed. In
PowerShell, in the unpacked folder:

```powershell
$G = "<game folder>"
$env:LOCALAPPDATA = "$env:TEMP\lomax-pad-test"   # a throwaway save, this window only
.\lomax-modern.exe doctor $G
```

Use the commands above with `.\lomax-modern.exe` in place of `lomax-modern` and `$G` in place of
`"$G"`; the launcher is `.\lomax-modern-launcher.exe`.

| ID | Do | Expected | Result | Not tried |
|---|---|---|---|---|
| W1 | Section 1 (D1 to D5). Copy the `controller:` line | As on Linux; name, type and rumble may differ | [ ] pass [ ] fail | [ ] |
| W2 | Section 2, title to questions | As on Linux. Note failing IDs | [ ] pass [ ] fail | [ ] |
| W3 | Section 3, HT1 to HT7 | As on Linux. Note failing IDs | [ ] pass [ ] fail | [ ] |
| W4 | Section 3, HP1 to HP5 | As on Linux. Note failing IDs | [ ] pass [ ] fail | [ ] |
| W5 | Section 3, HL1 to HL6 | As on Linux. Note failing IDs | [ ] pass [ ] fail | [ ] |
| W6 | Section 3, HB1 to HB5 | As on Linux. Note failing IDs | [ ] pass [ ] fail | [ ] |
| W7 | Sections 4 and 5, if rumble is `yes` | As on Linux. Note any difference in feel | [ ] pass [ ] fail | [ ] |
| W8 | Section 6, with `.\lomax-modern.exe` | As on Linux | [ ] pass [ ] fail | [ ] |

## Findings (one comment per pad)

```text
Pad: <model and receiver>
OS and version:            build: <git hash, or CI run>
SDL packages (Linux):      Steam running: yes/no
controller: <the doctor line, copied>
Failed rows: <ID - what you did - what you saw>
Quiet pad (HT5/HP5/HL5/HB5): <what happened>
Vibration feel: <ID - weak/strong/long/short>
Default strength you would keep: off/low/medium/high
Not tried: <IDs or sections>
```
