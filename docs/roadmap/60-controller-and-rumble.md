# 60. Plan — game controller support with vibration (current release)

> **Status: DECIDED — build cards created (card CTL-B0, t_debc8bda).** Written by card t_1dfdb676 against `main` = `a0d0128`; the maintainer's answers of 2026-12-27 are folded in under [Decisions](#0-decisions-maintainer-2026-12-27) and the rejected options of §8 are struck through.
> **Built (card CTL-C6):** slices C0–C5 are in `main`: pad input, hot-plug, the title, map and dialogs,
> vibration in `play`, the launcher row and test button, and the automated hot-plug tests; C6 is the
> documentation ([usage](../usage.md#game-controllers)). **Remains:** the maintainer's hardware checklist (C7);
> nothing has been tried on a real pad or receiver. **Where the code differs from the text below:** the launcher
> passes its saved choice as `play --rumble`, while `play` run by hand does not read it (default *medium*);
> the music pause stops vibration only while music is playing; `--authentic` shows the pad's button names in the
> questions (§6.4 expected the original wording). §1 describes the code before these slices.
>
> Maintainer, 2026-12-27: *"Also add controller support in this release, think where we can utilize controller
> vibrations."* The current release is map + auto-save + bonus levels + title screen
> ([`57`](57-map-and-autosave-milestone.md), [`58`](58-bonus-levels-milestone.md), title plan card t_18609137),
> released together from `main`. **Docs only:** no code, no game bytes, no frames, art, text or hashes are in this
> page. Grades as in [`57`](57-map-and-autosave-milestone.md): **[V]** an instruction or the import table of
> `LOMAX.EXE` carries it, **[M]** measured on the maintainer's install, **[derived]** arithmetic, **[H]** a
> judgement or an unread step. **Anything not read is [H].**

## Contents

0. [Decisions](#0-decisions-maintainer-2026-12-27)
1. [What exists today](#1-what-exists-today)
2. [SDL2 controller and rumble API the binding can use](#2-sdl2-controller-and-rumble-api-the-binding-can-use)
3. [What the original did with joysticks](#3-what-the-original-did-with-joysticks)
4. [Proposed button mapping](#4-proposed-button-mapping)
5. [Vibration table](#5-vibration-table)
6. [Design rules](#6-design-rules)
7. [Slice list, collisions, testing](#7-slice-list-collisions-testing)
8. [Questions for the maintainer](#8-questions-for-the-maintainer)
9. [Risks](#9-risks)

## 0. Decisions (maintainer, 2026-12-27)

The maintainer answered: *controller = **PowerA 2.4 GHz wireless, generic Xbox layout**; every other question "as
recommended"* and added *"Please include hot plug for controller."* Consequences, one line each:

| Topic | Decision |
|---|---|
| Pad (Q1) | PowerA 2.4 GHz wireless (receiver + pad), generic Xbox layout: SDL maps it, no per-model preset. **Unknown, not assumed:** whether this model has rumble motors, and the name Linux/SDL gives it. `doctor` reports name, layout and rumble capability (yes/no/unknown); pad **input works without rumble**; every rumble row is skipped when the capability is not `yes`. |
| OS (Q2) | Both, Linux (Nobara) first, Windows from the CI bundle. |
| **Hot-plug (maintainer addition)** | **Required acceptance item, not optional.** Plugging/unplugging the pad or its 2.4 GHz receiver, and the pad sleeping or waking, during the **title, map, level and bonus level** is picked up **without restart**; unplug **releases every held input**; replug works with a clean slate (no stuck direction, no phantom press); several pads are OR-merged. Proven by automated tests with fake/virtual device events (card CTL-C5) and by the maintainer's checklist (CTL-C7). A pad that goes silent without a `REMOVED` event is a documented limit, **not proven** until the maintainer tries it. |
| Rumble events (Q3), default (Q4), setting (Q7), test button (Q20) | The "on" rows of §5; on by default at *medium*; Off/Low/Medium/High in `config.json`, a launcher row and `play --rumble`; one "Test vibration" button. |
| Mapping (Q5, Q6, Q8, Q16, Q17) | One fixed layout (§4), no rebinding; fixed dead zone (engage 40 %, release 30 %); R3 = music pause only; wheel = hold L1 + stick/D-pad. |
| Behaviour (Q9, Q10, Q11, Q12, Q19) | Unplug in a level: Lomax stands still, keyboard still works, no pause. No rumble for helmet kills until the C3 audit. Body motors only. All pads merged, rumble to the one used last. Never rumble in menus/title. |
| `--authentic` (Q13) | Pad input allowed, rumble refused/off, original wording. |
| Misc (Q14, Q15, Q18, Q21, Q22, Q23) | No R1 research card; prompt text by pad type, text only; the release waits for pad support but C3/C4 (rumble) may slip; no bundled `gamecontrollerdb.txt`; document udev and print a `doctor` hint; **the maintainer runs the hardware checklist** (C7). |
| Title and dialogs | The pad also drives the **title menu** (slice C2b, after the title cards of plan `59`) and the Esc/confirm and end dialogs (C2). |

## 1. What exists today

| Part | Fact (measured in the repo at `a0d0128`) |
|---|---|
| Keys reach the engine | `sdl_window.Window.poll_input()` drains `SDL_PollEvent`, folds `SDL_KEYDOWN/KEYUP` into two sets (`fold_key_events`): `held` (every keycode down) and `pressed` (the non-repeat down edges of this tick); it returns `(held, pressed, quit)` and sets `esc_pressed`, `close_requested`, `focus_events`. `input.Keymap.update(held, pressed)` turns them into one `engine.entities.Input` per tick (`left right jump down up run throw spare select weapon`, all booleans). Keycodes are SDL keysyms; letters also bind the scancode (`SCANCODE_FLAG = 1 << 32`). |
| Layouts | `Keymap.default()` (arrows/AD, Space jump, E throw, S spare, Tab wheel, Q weapon, Right Ctrl run) and `Keymap.original()` (`play --keys original`, §2.28.a). |
| Menus and dialogs | The map (`engine/mapscreen_loop.map_inputs`), the Esc confirmation (`confirm.answer`, Enter/Y yes, Esc/N no) and the level-end dialog (`end_dialog`) read the same `pressed` set and `window.esc_pressed`; they do not use `Keymap` for Enter/Y/N. The title screen (plan `59`, card t_18609137, not yet merged) will read them the same way. |
| SDL binding | `sdl_window._SDL2` is a **ctypes** binding to the system/bundled `libSDL2` (`_sdl_lib.find_library_path`). It calls `SDL_Init(SDL_INIT_VIDEO)` only; no controller, joystick or haptic function is bound. `pyproject.toml` has `dependencies = []`: no pygame. |
| Sound as an event stream | The engine appends a `SoundEvent(tick, id, x, y, plane, key, action)` to `state.sounds` for every effect (§2.21); `engine/run.py` (≈ line 866) hands the list to `music.update(state)` and `sound.update(state)` and then clears it. **This is already a presentation-side event feed; rumble can read it without touching the simulation.** |
| Launcher | `launcher/core.py` builds the `play` command line from settings (`--keys`, `--textbox`, debug rows …), `launcher/gui.py` is a thin tkinter view, settings live in `config.json` (`config.py`, `SETTINGS_VERSION = 1`, e.g. `music_volume`). |
| Existing statements | `input.py` and `docs/usage.md` say "gamepad … remain M5"; [`10`](10-milestones.md#m5--controller--input) scoped M5 as pad + hot-plug + presets + rebinding with **rumble out of scope**; this plan reverses only that last part, on the maintainer's instruction. |

## 2. SDL2 controller and rumble API the binding can use

The Windows bundle ships **SDL2 2.32.10** (`THIRD_PARTY_NOTICES.txt`); the Linux bundle ships the build machine's
`libSDL2-2.0.so.0`. Every call below exists in 2.32 (the version in which it appeared is in the table; the
repo needs none newer than 2.0.18). Signatures are SDL2's public headers, not copied code.

| Need | SDL2 call / event | Since |
|---|---|---|
| Start the subsystem | `SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER = 0x2000)` after the existing `SDL_Init(SDL_INIT_VIDEO)`; it pulls in joystick. Haptic is **not** needed for rumble. | 2.0 |
| Open / close, name, type | `SDL_IsGameController(i)`, `SDL_GameControllerOpen(i)`, `SDL_GameControllerClose`, `SDL_GameControllerName`, `SDL_GameControllerGetType` (Xbox 360/One, PS3/4/5, Switch Pro, … for the on-screen prompt wording) | 2.0 / 2.0.12 |
| Buttons and axes | `SDL_GameControllerGetButton`, `SDL_GameControllerGetAxis`; events `SDL_CONTROLLERBUTTONDOWN 0x651`, `…UP 0x652`, `…AXISMOTION 0x650` (stick axes −32768…32767, triggers 0…32767). SDL maps every supported pad to one Xbox-shaped layout (A/B/X/Y, shoulders, triggers, sticks, d-pad, Start/Back/Guide), using its built-in controller database, so **no per-controller preset is needed**: the presets of M5 reduce to *label wording* (§4). | 2.0 |
| Hot-plug | `SDL_CONTROLLERDEVICEADDED 0x653` (`which` = device index → open it) and `SDL_CONTROLLERDEVICEREMOVED 0x654` (`which` = instance id → close it, release every held pad id). Pads already connected at start arrive as `ADDED` events once the subsystem is initialised. | 2.0 |
| **Rumble** | `SDL_GameControllerRumble(pad, low_u16, high_u16, duration_ms)` — low = heavy/left motor, high = light/right motor; **non-blocking**, a new call **replaces** the running effect, `duration 0` or `(0,0)` stops it, returns −1 if the pad has no rumble (never an exception we must handle). `SDL_GameControllerHasRumble` (2.0.18) tells in advance. | 2.0.9 / 2.0.18 |
| Trigger rumble | `SDL_GameControllerRumbleTriggers` — Xbox One pads only; **not used** (question 11). | 2.0.14 |
| Background input | hint `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS`: leave **off** (an unfocused game must not move Lomax); `focus_events` already stops the music, rumble stops with it. | 2.0 |
| Labels on Nintendo pads | hint `SDL_GAMECONTROLLER_USE_BUTTON_LABELS` (default on) swaps A/B and X/Y by *label*; the plan treats it as the intended behaviour and says "A" in prompts for the bottom button on Xbox/Xbox-like pads only (§4). | 2.0.12 |

**Dependency and licence.** No new Python dependency and **no new DLL or `.so`**: the same `SDL2.dll` / `libSDL2` gains
code paths (XInput, DirectInput, Windows.Gaming.Input, HIDAPI for DualShock/DualSense/Switch, evdev on Linux) that are
already inside it. Licence stays **zlib** (SDL2); `THIRD_PARTY_NOTICES.txt` needs **no new entry**, only a sentence
in `docs/usage.md`. The community `gamecontrollerdb.txt` is **not bundled** (its licence is not checked; SDL2 has a
built-in database, and `SDL_GAMECONTROLLERCONFIG` lets a user add one) — **[H]**, question 21.

**Platform notes [H] (not testable here).** Windows: an Xbox pad over USB or Bluetooth, and a DualSense over USB
or Bluetooth, are handled by the bundled SDL2; DualSense *rumble* over Bluetooth uses the HIDAPI driver that
SDL2 enables by default. Linux: the bundle's SDL2 reads `/dev/input/event*`; DualSense/Switch/Xbox-wireless rumble
may need the usual `udev` rule (`uaccess`) or the distro's `steam-devices` package, and a distro SDL2 built without
HIDAPI/udev would show a pad but not rumble. The first slice therefore prints what SDL found (`doctor`-style: name,
type, `HasRumble`) so a missing rumble is a diagnosable fact, not a mystery.

## 3. What the original did with joysticks

Read from `LOMAX.EXE` on the maintainer's install for this card (read-only byte read of the PE import table and of the poll routine at
`0x4068C0`; no `objdump`/Capstone was available in the sandbox, so the routine was **decoded by hand from its
bytes**, which is why the details below are graded and the hand decoding is offered to a reviewer to re-check):

- **Imports [V]:** `WINMM.dll!joyGetPosEx` (one call site, `0x406907`, inside `0x4068C0`) and `DINPUT.dll!DirectInputCreateA`
  (no direct `call [IAT]` site found; reached by another path). **No** `XInput`, **no** force-feedback / `joySetThreshold`
  / `joyGetDevCaps` import. Rumble is therefore **not** an original feature [V by imports; the DirectInput set-up at
  `0x406AF0`–`0x4093D4` is still untraced, so a DirectInput force-feedback use is **[H]**].
- **The joystick *is* read [V by bytes]:** `0x4068C0` calls `joyGetPosEx(0, …)` with `dwSize 0x34`, `dwFlags 0x83`
  (X, Y, buttons) and, for joystick 0 only, writes **virtual key slots** just past the 256-byte keyboard state table
  (`0x46A0A0 + 0x100 = 0x46A1A0`): X < 20000 → slot 0, X ≥ 40000 → slot 1, Y < 20000 → slot 2, Y ≥ 40000 → slot 3 (axes are
  0…65535, so the digital dead zone is the middle 31 % of the travel [derived]), and joystick buttons 1…7 → slots 4…10, each as
  bit `0x80`, the same convention as a pressed key. A nonzero error result is handled by a cool-down counter (value `0x78`, **[H]**: 120 ticks
  without polling an absent stick).
- **Does it reach the game? [H].** The held word is built from the 13-entry DIK table at `0x4643C0` (§2.28.a); its
  defaults are keyboard scancodes < 256, so with the default profile **no joystick bit moves Lomax** — this is consistent
  with, and does not contradict, the "no joystick bit reaches the held word" finding of §2.28.a. Whether a `Controls`
  profile value ≥ 256 (a joystick slot) can be stored — the original's options screen, if it had one for pads — is **not
  read** and stays [H]. Recorded in `file-formats.md` §2.28.a and `05-open-questions.md` Q76(b).
- **What this means for the port.** The original offers us nothing to be faithful to beyond "digital stick on slots 0–3, up to 7
  buttons, no rumble, no hot-plug, one stick". Our mapping is therefore a **modern addition**, labelled as such in `docs/usage.md`
  (`--authentic` question: 13).

## 4. Proposed button mapping

SDL names (Xbox layout; PlayStation names in brackets). The engine's `Input` is **digital** (booleans), so the
stick is converted to left/right/up/down with hysteresis — no analogue speed.

| Action (`Input` field / screen) | Pad | Notes |
|---|---|---|
| Move left / right (`left`,`right`) | Left stick X **or** D-pad ← → | Both held and opposite ⇒ neutral, as for keys. |
| Climb rope (`up`) / duck, roll, descend (`down`) | Left stick Y **or** D-pad ↑ ↓ | Same hysteresis; stick diagonal counts per axis. |
| Jump, and SPIN in the air (`jump`) | **A** (Cross) | The held button, as the keyboard's jump (the engine derives edges). |
| Throw helmet (`throw`) | **X** (Square) | |
| Use the selected weapon (`weapon`, Q) | **B** (Circle) | |
| Drop the spare helmet (`spare`, S) | **Y** (Triangle) | |
| Weapon wheel (`select`, Tab, held) | **Left shoulder** (L1) | As Tab: a press opens it, stick/D-pad left/right turns it, a **second press** closes it. Releasing L1 does not close it (read from `engine/wheel.py` and `engine/state.py` in slice C1; the "hold" of §0 and Q17 is not how the engine works). While the wheel is open **A or B** close it too and keep the selection (maintainer, 2026-12-28); that press neither jumps nor uses the weapon until the button is released. |
| Run (`run`, Right Ctrl, held) | **Right trigger** (R2) at ≥ 50 % travel, **or** right shoulder (R1) | Trigger as a digital button; R1 is the fallback for pads with a digital trigger. |
| Esc: "Return to the map?" / "Quit the game?" | **Start** (Menu, Options) | Sets the same `esc_pressed`. Maintainer, 2026-12-29 (was Back). |
| Start a level (map) | **A** | Enter/Space equivalent. |
| Select on the title and in its questions | **A or Start** | Unchanged; on the title Back is Esc. |
| Question in a level, bonus or on the map (`confirm.answer`): yes / no | **A** = yes; **B / Back / Start** = no | Pressing Start twice loses nothing. The opening press answers nothing, held or re-reported after a hot-plug. B being "weapon" in play does not clash: the dialog is modal. |
| Map: move the miniature | Left stick X / D-pad ← → | Edges only (one step per press, as the keys). |
| Title screen (plan `59`) | any pad button = "any key"; D-pad ↑ ↓ + A in the menu if design B wins | |
| Music pause (`P`, FL57) | **Right stick click** (R3) | Optional; question 8. |
| Fullscreen (`F11`) | none | Keyboard only. |
| Guide / Home, left-stick click | unused | Left to the OS / Steam overlay. |

**Dead zone and hysteresis.** Stick axes are −32768…32767. Proposed: a direction **engages** at ≥ 40 % of full travel
(`13107`) and **releases** below 30 % (`9830`) — close to the original's 31 % band [derived, §3] — with a round
(radial) test on the whole stick so a diagonal does not trip the other axis early. The trigger engages at 50 %, releases at
35 %. The numbers are constants in one module and a **setting** only if question 6 says so.
Hot-plug and **stuck inputs**: on `REMOVED`, on focus lost and on a dialog opening every pad id is released.

**Last-used device and prompts.** The text that tells the player what to press follows the last device used
(keyboard or pad): `controls_hint` (console line), the confirm dialog's key lines (`ENTER/Y - YES / ESC/N - NO`,
CSET font: capitals, no `=`/`:`) and the title/map prompts. With a pad they become `A - YES`, `START/B - NO` (or
`CROSS`, `CIRCLE` … for PlayStation pads, by `SDL_GameControllerGetType`). **Text only**: no controller glyph art is drawn, so
nothing is taken from the game and nothing new has to be licensed. Rebinding: see question 5; the structure in §6 keeps
it possible without making it part of this release.

## 5. Vibration table

Source column: where the event is observable **without touching the engine** (§6). "Sound id" is the id in
`engine/sound.py` (§2.21.a); several emit sites share an id, so slice C3 first audits each id against its callers
and keys the rule on the pair *(id, caller kind)* where an id is ambiguous. Strength is the motor pair
**(low/heavy, high/light)** as a fraction of full power **before** the player's intensity setting (§6) is applied. Length
is milliseconds; at the logic rate of 60 Hz one tick is 16.7 ms [derived]. Positional events are
scaled by the same distance rule as the sound (`sound_volume_pan`, §2.21.g.3), so a far explosion is silent.

| # | Event | Source | Strength (low, high) | Length | Default | Why |
|---|---|---|---|---|---|---|
| 1 | **Lomax hurt** (helmet lost / bounced back) | `OUCH 0x22` (`contact.py`) | 0.50, 0.30 | 250 ms, fast decay | **on** | the one event the player must not miss |
| 2 | **Lomax dies** | `OHNO 0x20` (`contact.py`, `state.py`), pit/drown death | 0.90, 0.60 | 600 ms, linear decay | **on** | strongest effect in the game |
| 3 | **Barrel explodes** | `EXPLOS1 0x0A` (`barrel.py`) | 0.80, 0.40 | 350 ms | **on** | |
| 4 | **Balloon bomb / hit explosion** | `EXPLOS2 0x0B` | 0.70, 0.40 | 300 ms | **on** | |
| 5 | **Boulders / rock bounce** | `ROCKHITX 0x61` (`boulders.py`) | 0.45, 0.00 | 120 ms, scaled by distance | **on** (low) | rhythm of the rolling rocks; silent when far |
| 6 | **Landing from height** | `FALL1 0x0C` (`state.py`) plus the drop height the director measures (audit below) | 0.40, 0.10 | 150 ms | **on** | |
| 7 | **Stomp bounce on an enemy** (harmless bounce, no kill, `contact.py`) | contact event / `BOUNCE` | 0.00, 0.30 | 60 ms | **on** (very light) | gives the bounce a "tick" |
| 8 | **Magic box: the cannon shot** | `WOOAAH 0x35` + `TDOREXPL 0x2F` (`magicbox.py`) | 0.60, 0.80 | 400 ms, rising then falling | **on** | the launch is a big moment |
| 9 | **Jump pad / spring** | `WOOAAH 0x35` (`jumppad.py`) | 0.35, 0.20 | 100 ms | **on** (low) | |
| 10 | **Hook attaches** (grapple weapon) | `GRAB1 0x0E` (`hook.py`) | 0.30, 0.50 | 90 ms | **on** | the "click" of the catch |
| 11 | **Airship hit** (its own bomb returning) | `AIRSHIP_BLAST 0x4D` (`airship.py`) | 0.85, 0.50 | 400 ms | **on** | boss hits |
| 12 | **Airship bomb released / falling tree** | `AIRSHIP_BOMB 0x4C`, `TREEFALL 0x4B` | 0.40, 0.00 | 150 ms | on | |
| 13 | **Airship defeated / world end** | jingle `WORLDEND 0x102` | 0.70, 0.70, three pulses | 1.2 s total | **on** | the one long celebration |
| 14 | **Level complete** | jingle `LEVELEND 0x101`, `Finish` | 0.30, 0.50, two pulses | 500 ms | **on** | |
| 15 | **Game over** | jingle `GAMEOVER 0x100` | 0.60, 0.00, slow fade | 800 ms | **on** | |
| 16 | **Extra life / fanfare** | `1UP 0x03`, `FANFARE 0x14` (`pot_items.py`) | 0.20, 0.50, double pulse | 250 ms | **on** | **bonus earned** includes the bonus-level star and the freed-lemming milestone (§58) — hook the same event the banner uses |
| 17 | **Bonus level won / lift reached** | `bonus_play` outcome (a state/outcome field, not a sound) | as 14 | 500 ms | on | |
| 18 | **Time running out** (bonus clock, `engine/timer.py`) | a state field: remaining ≤ 10 s | 0.00, 0.25, one pulse per second | 80 ms each | **on** | |
| 19 | **Low air under water** | `HELP2 0x15` at breath 100/60/20 (`water.py`) | 0.25, 0.25 | 120 ms | on | |
| 20 | **Drowning damage** | `DROWN 0x08` every 64th tick | 0.45, 0.00 | 200 ms | on | |
| 21 | **Enemy defeated by the helmet** | `DIEXPLOS 0x43` (shared with the confetti / freed-lemming sites: key on the caller) | 0.00, 0.35 | 70 ms | **off** until audited | frequent; decide after the audit (question 10) |
| 22 | Weapon pickup | `PICKUP4 0x40` | 0.00, 0.15 | 40 ms | **off** | |
| 23 | Throw / helmet hit / spin | `THROW*`, `HELMHIT1`, `SPIN02` | — | — | **off** | every few seconds, adds nothing |
| 24 | Coins, gems, footsteps, jump, splash, water ambience, helicopter loop | many | — | — | **off** | too frequent: constant buzzing is the failure mode of cheap rumble |

### 5.1 Sound id and caller audit (slice C3, card t_7d867fa4)

Read from the emit sites in `engine/*` at `c88f307`; the same text is the docstring of `rumble.py`.

| Id | Emit callers | Rule in `rumble.py` |
|---|---|---|
| `OUCH`, `OHNO`, `EXPLOS2`, `ROCKHITX`, `BOUNCE3`, `GRAB1`, `AIRSHIP_BLAST`, `AIRSHIP_BOMB`, `WORLDEND`, `LEVELEND`, `GAMEOVER`, `1UP`, `FANFARE`, `HELP2`, `DROWN`, `PICKUP4` | one meaning each | keyed by id |
| `EXPLOS1` | `barrel`; the Airship's blown-up `Obstacle` | both row 3 |
| `TREEFALL` | `trees`; the Airship's slam | both row 12 |
| `WOOAAH` | ledge teeter (`state`), `jumppad`, `magicbox` | teeter silent; rows 8 and 9 come from the box's and pad's launch counters, so the sound's retrigger lock cannot lose a launch |
| `TDOREXPL` | entry puff, `finish` lift, `lorock`, `magicbox` | not used (row 8 uses the counter) |
| `DIEXPLOS` | `lemming.spawn_freed` (with `YIPPEE` at the same spot); the hero's death burst (`contact`) | defeat = row 21 (**off**); death burst silent |
| `FALL1` | **every** touchdown of the hero | rumbles only after a drop of at least 96 px; a full held jump on flat ground falls 81 px (measured on a synthetic level) |
| `TUMBLE` | the start of a roll | not a landing: no rumble |

Two things differ from what §5 assumed: `FALL1` does not say "from height", and `TUMBLE` is not a landing.
The 96 px threshold is a judgement **[H]** for the maintainer to tune (one constant).
Row 21 fires at **every** enemy or barrel defeat (helmet, spin, tumble). How often that is in real play was
**not measured**, so it stays off; turning it on is `on=True` in one line.

Other choices of the core, all **[H]** and constants in `rumble.py`: a cap of 4 effects in any second and 4 s of
motor time in any 10 s, of which effects below power 0.75 (low + high) may use only 3 and 3 s, so the weakest
are dropped first; envelopes are a few steps, one sink call per step. The bonus sign's flag rising is row 16.
Card C4 must update the director **before** the sound mixer (which clears `state.sounds`), pass the mixer's
plane depth as `depth_of`, and report dialog, map, title, focus loss and music pause with `set_blocked`.
How any of this feels on a pad is **not proven**.

**Where it must NOT vibrate.** The title screen, the map, the confirm and end-of-level dialogs and the **pause** (music
pause `P` or focus lost): all rumble **stops at once** (`SDL_GameControllerRumble(pad, 0, 0, 0)`); nothing is queued across a
dialog. No effect is allowed to last longer than 1.2 s, effects never stack (the strongest running one wins, a later
one of equal power replaces it), a **global cap of 4 effects per second** drops the weakest, and the cumulative duty in any
10 s is bounded so a pad does not heat up. No rumble while `--authentic` (question 13). Rumble is also off when the controller
reports no rumble motors (`HasRumble`).

**Option to disable.** Three layers, all proposed: `play --rumble off|low|medium|high` (default from the settings), a row in the launcher
("Vibration: off / low / medium / high" plus a "Test vibration" button that plays pattern 3), and `config.json`. `off`
makes the module construct a no-op sink: no SDL call is ever made. Intensity multiplies the table's strengths
(low 0.4, medium 0.7, high 1.0 [H, to be tuned by the maintainer on his own pad, question 4]).

## 6. Design rules

1. **Presentation only.** A `RumbleDirector` is an *observer* with the same shape as `music`/`sound`: `update(state)` once per tick,
   reading `state.sounds`, `state.player` flags and the bonus timer **before** `state.sounds.clear()`. It never writes
   `GameState`, never draws from the engine's random generator, never delays a tick and never feeds back into
   `Input`. The engine gains **no** import of SDL or of `rumble`. Hook point: wrap the `sound` object the play loop already
   passes in a small fan-out (`update(state)` to the mixer and to the director) in `cli.py`, so `engine/run.py` need not change.
2. **Pure core, thin SDL edge.** `rumble.py` holds the pattern table, the mixer (strongest-wins, duty cap, decay envelope) and a
   `RumbleSink` protocol: `rumble(low, high, ms)` / `stop()`. `SdlRumbleSink` is the only class that calls `SDL_GameControllerRumble`; a
   `RecordingSink` lists `(tick, low, high, ms)`. The director turns ticks into at most one call per change, never one per tick.
3. **Same simulation with or without.** A test runs one recorded input script twice (rumble off / rumble on with a recording sink)
   and compares the `sound:` lines and the final state hash: identical. Rumble code also may not import from `engine.*` anything
   that mutates.
4. **`--authentic`.** Recommended: pad *input* is allowed (the original read a joystick too, §3) but **rumble is off** and the
   prompt wording stays as in the original box; combining `--authentic --rumble medium` is refused with the same kind of
   message as the other refusals in `cli.py`. (Question 13.)
5. **Input as pseudo-keycodes.** The pad is folded into the existing `held`/`pressed` sets as ids with a flag bit (`PAD_FLAG = 1 << 33 | button`
   — keyboard keysyms are < 2³², scancodes use bit 32), produced by a pure `PadState` (events → ids, hysteresis, trigger threshold).
   `Keymap` just lists pad ids next to keys; `confirm.answer`, `map_inputs`, the end dialog and the title read the same set and need only
   the pad ids added to their constants. *Other option:* a second `Input` merged per tick — rejected, it would duplicate the
   left/right neutral rule and every dialog.
6. **Hot-plug (required, §0).** Open on `ADDED`, close on `REMOVED`; all pads' inputs merge (OR) and rumble goes to the pad that was used last.
   Losing the pad (unplug, receiver pulled, pad asleep) in the title, map, a level or a bonus level releases that pad's ids (Lomax stands still, no pause);
   a replug starts from a clean slate without a phantom press and re-resolves rumble capability. Per-instance state, so one pad leaving does not release another's.
   Tested with scripted fake events (C5), which is the only automated proof; a pad that goes silent without `REMOVED` is a limit, not proven.
7. **No hardware in tests.** (a) `PadState` and the rumble core are pure: tests feed event tuples and read `RecordingSink`. (b) The
   map loop already accepts any window-like object with `poll_input`/`present`; a fake one gets a `pad_events` list. (c) SDL2 ≥ 2.0.14 can create a
   **virtual joystick** (`SDL_JoystickAttachVirtual`) under the `dummy` video driver, so one integration test, marked like the other
   SDL tests and skipped without the library, can feed real `SDL_CONTROLLER*` events through `poll_input` and read a rumble request back
   from the virtual device's rumble callback — **[H]** until tried against 2.32.10 and the Linux distro build.
8. **Only the maintainer can test real hardware.** Feel (strengths, lengths, DualSense Bluetooth, udev rights) cannot be judged by an agent
   or in CI; every build card names a *manual checklist* in `docs/` for him (slice C7) and ships the strengths as one table of constants so
   tuning is a one-line change.
9. **No game bytes, no new binary.** Nothing here writes into the game folder; the rumble table is numbers and sound ids only.

## 7. Slice list, collisions, testing

All slices are `builder` (default). **`specialist` is not needed**: nothing here is binary reverse-engineering, a build-system change or a
public-API change that cannot be split. R1 (original-side DirectInput set-up) is **not** done (Q14). Cards were created by CTL-B0 (t_debc8bda)
and form **one serial chain** so each shared file has one writer at a time; each card's start-up check blocks on its parents' merged PRs.

| Slice | Card | Content | Files | Parents |
|---|---|---|---|---|
| **C0** | `t_fb6fc840` | SDL binding: subsystem init, open/close, **hot-plug**, button/axis events, rumble call; `doctor` line (name, layout, rumble yes/no/unknown); no pad = no-op | `sdl_window.py`, `doctor.py` | this docs PR |
| **C1** | `t_87d0212d` | `PadState`, pad ids, `Keymap` additions, dead zone/hysteresis, release rules; pure tests | `input.py`, new `pad.py`, `sdl_window.py` (fold into sets) | C0 |
| **C2** | `t_c5483ef5` | pad in map, Esc/confirm, end dialog, bonus screens, weapon wheel; last-device prompt text | `confirm.py`, `end_dialog.py`, `engine/mapscreen_loop.py`, `input.controls_hint` | C1, `t_645fe935` |
| **C2b** | `t_4453ccde` | pad drives the title screen and its menu | title loop | C2, TTL-B0 `t_5fb4dab2` (+ its title cards, checked at start) |
| **C3** | `t_7d867fa4` | `rumble.py`: pattern table, mixer, sinks, director, id/caller audit; "same state with and without" test | new `rumble.py` | docs PR, `t_aa9e057e`, `t_b5bda836` |
| **C5** | `t_c5fb184a` | **required** hot-plug tests: fake/virtual device events through title, map, level, bonus loops (+ opt-in virtual joystick) | `tests/…` | C2 |
| **C4** | `t_1623c674` | wire: `play --rumble`, config key, launcher row + "Test vibration", `--authentic` rule, fan-out in the play loop | `cli.py`, `config.py`, `launcher/core.py`, `launcher/gui.py` | C3, C5, C2b |
| **C6** | `t_ea3f2839` | docs: usage, development, runbook, mapping table, notices sentence | docs | C4 |
| **C7** | `t_e1d387ff` | maintainer hardware checklist `docs/controller-playtest.md` incl. hot-plug rows and A / B closing the weapon wheel (no jump, no weapon use while held); **only the maintainer can run it** | docs | C6 |

**File collisions with open cards (board read at this commit; diffs of the other cards were not inspected).**
`cli.py` (C0/C4) — the title card's T4 flow, `t_96654b77` BON-B6 (`play --bonus`, launcher rows) and every `play`-flag card touch it:
**one card at a time; BON-B6 is merged, C4 runs after the title cards via C2b**. `launcher/core.py`/`gui.py` — BON-B6, and any title option (`--no-title`).
`engine/mapscreen_loop.py`, `confirm.py` — the title cards T2/T4 and MAP fixes (`t_645fe935` map animation fix is rendering, probably no
overlap). `input.py` — no open card. `sdl_window.py` — none open; C0 then C1 write it, serially. `engine/run.py` — **not touched** by design (§6.1). The
engine-fix cards (`t_aa9e057e` hook, `t_b5bda836` village) touch only `engine/*`, so there is no clash, but C3's id/caller audit must run
**after** they merge so the hook (`hook.py`) and bridge emit sites are final.

**Testing summary.** `python -m compileall -q src tests` and `python -m pytest tests -m "not realgame" -q`; new tests use synthetic event
tuples and the recording sink only. No game files are read by any test.

## 8. Questions for the maintainer

Each: **recommended answer first**, then the other options. **Answered 2026-12-27: all as recommended** (Q1: PowerA 2.4 GHz wireless, generic Xbox layout), with hot-plug added as required (§0). ~~Struck through~~ = rejected.

1. **Which controller(s) do you own, and how are they connected?** **Answer: PowerA 2.4 GHz wireless (receiver), generic Xbox layout; rumble capability unknown.** *Was: tell us the model and "wired" or "Bluetooth" for each — it
   decides which paths we can promise (XInput, HIDAPI DualSense, Switch Pro), and which one the C7 checklist is written for.* *Other options:*
   ~~an Xbox-style pad (wired USB, wireless dongle, Bluetooth); a PlayStation DualShock 4/DualSense (USB or Bluetooth); another/generic pad.~~
2. **Which operating system do you test on, Windows or Linux (Nobara), or both?** **Answer: both, Linux first.** *Recommended: both, Linux first (the box you build on),
   Windows from the CI bundle.* *Other options:* ~~Windows only; Linux only.~~
3. **Which vibration events should be on?** *Recommended: the "on" rows of §5 (hurt, death, explosions, rocks, landing, stomp, Magic box
   shot, hook, Airship, level/bonus/1UP, time running out, low air).* *Other options:* ~~only the big ones (hurt, death, explosions, Magic box,~~
   ~~Airship, level end); or everything in §5 including the "off" rows (not recommended: constant buzzing).~~
4. **Default for vibration and intensity setting?** *Recommended: on by default at "medium", with Off/Low/Medium/High in the launcher and
   `play --rumble`.* *Other options:* ~~off by default (you switch it on); on at "high"; a 0–100 slider instead of four steps.~~
5. **Rebinding of pad buttons: yes or no in this release?** *Recommended: no — one fixed layout (§4) now, rebinding later as its own card; the
   pseudo-keycode design keeps it possible.* *Other options:* ~~a `config.json` table of button names (no screen); an in-game rebinding screen~~
   ~~(large; also needs keyboard rebinding, which does not exist).~~
6. **Is the stick dead zone fixed or a setting?** *Recommended: fixed (engage 40 %, release 30 %, §4).* *Other options:* ~~a launcher row~~
   ~~"Stick sensitivity: low / normal / high"; a free percentage in `config.json` only.~~
7. **Where does the vibration setting live?** *Recommended: `config.json` + a launcher row + `play --rumble`, saved like `music_volume`.* *Other options:* ~~`play` flag only; launcher only (no flag).~~
8. **Do you want the extra buttons (R3 = music pause, no fullscreen)?** *Recommended: yes, R3 pauses the music only, as `P` does; nothing else
   is bound.* *Other options:* ~~no extra buttons; Back/Start doubling as pause (changes the Esc meaning).~~
9. **A pad is unplugged during a level: what happens?** *Recommended: Lomax simply stands still (all inputs released), the keyboard still works,
   no pause.* *Other options:* ~~open a pause box "CONTROLLER LOST – PRESS ANY KEY"; pause only the music (as focus loss does).~~
10. **Defeating an enemy with the helmet: vibrate?** *Recommended: no until the id/caller audit (C3) shows it is rare enough; then a 70 ms tick.*
    *Other options:* ~~yes now (very light); never.~~
11. **Trigger motors (Xbox One pads only) and stronger "boss" effects?** *Recommended: no — two body motors only, so every pad behaves the same.*
    *Other options:* ~~use the trigger motors for the Magic box shot and Airship hits when present; later, as an extra.~~
12. **Several pads connected at once?** *Recommended: all work at once (inputs merged), rumble goes to the pad used last.* *Other options:*
    ~~first pad only; pick in the launcher.~~
13. **`--authentic` (the original look): pad input and rumble?** *Recommended: pad input allowed, rumble refused/off, text prompts as the
    original (the original had a one-stick digital joystick read but no rumble, §3).* *Other options:* ~~nothing pad-related in `--authentic`;~~
   ~~both allowed.~~
14. **Should we spend a research card on the remaining original-side unknown (`0x406AF0`–`0x4093D4`, DirectInput set-up, whether a joystick
    option exists)?** *Recommended: no — it changes no design decision here.* *Other options:* ~~yes, as R1 in this release; yes, but later.~~
15. **Prompt wording when a pad is in use ("START/A - YES")?** *Recommended: text only, names by pad type (A/B on Xbox, CROSS/CIRCLE on
    PlayStation), switching with the last-used device.* *Other options:* ~~always the Xbox names; keep "ENTER/Y" everywhere (keyboard words only).~~
16. **Pad layout: is this the mapping you want (jump A, throw X, weapon B, spare Y, wheel L1, run R2/R1, Start/Back)?** *Recommended: yes, §4.* **Changed 2026-12-29:** Start, not Back, opens the
    question (§4).
    *Other options:* ~~swap throw and weapon (X = weapon, B = throw); put jump on the shoulder button / "Lomax Plus" style (name any layout).~~
17. **Weapon wheel on the pad: hold L1 and use the stick/D-pad, release to pick?** *Recommended: yes, same as Tab (held).* *Other options:*
    ~~toggle-press L1 to open and A to choose; take it out of this release and ship wheel on keyboard only.~~
18. **Does the release wait for pad support?** *Recommended: yes, it is in "this release", but slices C0–C1 (play with a pad) and C3–C4
    (rumble) are separable, so rumble may slip without blocking the others.* *Other options:* ~~ship only after the full list incl. C7 passes;~~
   ~~ship pad input now, rumble in the next release.~~
19. **Rumble that continues in menus or the title?** *Recommended: never (§5, "must not vibrate").* *Other options:* ~~a light tick on~~
   ~~menu moves.~~
20. **"Test vibration" button in the launcher?** *Recommended: yes, one button playing the Magic-box pattern.* *Other options:* ~~no button.~~
21. **Bundle the community `gamecontrollerdb.txt`?** *Recommended: no — SDL2's built-in database covers Xbox/PlayStation/Switch; a user may add
    `SDL_GAMECONTROLLERCONFIG`.* *Other options:* ~~yes, after checking its licence; ship the file next to the exe.~~
22. **Linux permissions for the pad (udev rules, `steam-devices`): do we document them only, or also check at start?** *Recommended: document
    in `usage.md` and print a one-line hint from `doctor` when a pad is seen but rumble is unavailable.* *Other options:* ~~docs only; nothing.~~
23. **Who runs the hardware checklist (C7) and when?** *Recommended: you, once, on the integration build before the release is tagged;
    findings come back as one comment per pad.* *Other options:* ~~each card's reviewer on a virtual controller only; skip until after release.~~

## 9. Risks

- **Rumble that feels bad cannot be found by an agent**: mitigated by one constants table and the C7 checklist, owned by the maintainer.
- **`cli.py` collisions** with the title and bonus cards: §7 orders the cards; C4 is the last writer.
- **Id ambiguity** (one sound id, several meanings, e.g. `WOOAAH`, `DIEXPLOS`): C3 audits callers before any row is turned on.
- **SDL from the distro on Linux** may lack HIDAPI/udev, then a pad moves Lomax but never rumbles: C0's diagnostic line shows it.
- **Hand-decoded joystick routine (§3)** was read without a disassembler: a reviewer with `objdump` should re-check `0x4068C0` (grade stays [V by bytes] for the
  constants, [H] for the reading of the rest).
