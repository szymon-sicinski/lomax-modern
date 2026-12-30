# Reading: the `Superpad` (handler `0x420BC0`)

Card 1.0-M1-1 (`t_e86fd1dd`), 2026-12-30. Input for the fold card 1.0-M1-5, which
moves it into `file-formats.md`.

**Superpad ENDS the level: no — because neither the handler nor any routine it calls
writes a level-end, section or map word; it throws the hero into the next or the
previous plane.**

**What ends 8.0, 10.0 and 19.0: a `Finish` lift, in a plane the playfield census does
not count.** 8.0: plane 6, (223, 237). 10.0: plane 18, (96, 233). 19.0: plane 11,
(234, 172). [M]

Grades: **[V]** read in the instructions at the cited addresses, **[M]** measured
(commands in §1), **[derived]** computed from those, **[H]** hypothesis.
Addresses are virtual addresses of the retail `LOMAX.EXE`.

## 1. Method

- **Reading**: a linear disassembly of the code section (`capstone`), outside the
  repository. A walk from the three entry points `0x420BC0`, `0x420C60` and `0x420C40`
  that follows every branch reaches **178 of 178** instructions between `0x420BC0` and
  `0x420EEC` (padding excluded) [M, `xref.py`]. No branch was skipped.
- **Placements**: the recipe below, over *every* active plane.
- **Runs**: the original's loader, level build, spawn, update, hero, draw and selector
  code under Unicorn, with the user's own files (the method of §2.69 and §2.70 of
  `file-formats.md`). Sound start, textures and file reads are stubbed.
  `pad.py <section>` rides every pad and prints one line per tick, `chain.py` logs
  each write to a level-end word with the address of the writer, and `seq.py` plays
  each level's planes in order.
- **What the runs do not prove**: the hero was *carried* between the objects of a
  plane and kept from dying. That a player can walk the route is **not** shown (SP-1).

```python
# PYTHONPATH=src; G = the game folder. Prints every Superpad and Finish of an active plane.
from pathlib import Path
from lomax_modern import exe_tables, wld
from lomax_modern.anim_nmy import decode_gnmy, decode_nmy
from lomax_modern.engine.sections import resolve_level
table = exe_tables.read_section_table(G / "LOMAX.EXE")
for section, entry in enumerate(table.entries):
    for sub, active in enumerate(entry.sublevels):
        name = resolve_level(table, section, sub).world
        chunks = wld.parse_file(G / "WORLDS" / f"{name}.WLD").chunks
        records, _ = decode_nmy(next(c for c in chunks if c.tag == "NMY").payload)
        k_of = {i: (r.flags >> 4) & 15 for i, r in enumerate(records)}
        plane = -1
        for c in chunks:
            plane += c.tag == "HEAD"
            if c.tag == "GNMY" and plane in active:
                for e in decode_gnmy(c.payload, k_of)[0]:
                    if records[e.type_index].name in ("Superpad", "Finish"):
                        print(section, sub, plane, records[e.type_index].name, e.x, e.y, hex(e.flags), e.params)
```

## 2. Verdict in five lines

1. A `Superpad` (name `Supe`, index 27) is a springboard with the `Jumppad`'s timing
   and launch speed that also **moves the hero one plane**: into the picture (clip
   `IN`, plane P + 1) or out of it (clip `OUT`, plane P − 1) [V].
2. The direction and the camera slide are the placement's flag bits 0 and 1. There are
   no parameters [V; M].
3. The plane change happens in the launch tick. The picture follows over 50 ticks [V; M].
4. It creates no object. It writes 12 globals, all of the hero, the camera or the
   crossing; none is a level-end word [V].
5. In 8.0, 10.0 and 19.0 the pads (and in 10.0 also the `Bret` bridges) form the chain
   from the `Start` plane to the plane of the `Finish` lift [M].

## 3. Placement and init (`0x420BC0`–`0x420C3D`)

| Item | Rule | VA | Grade |
|---|---|---|---|
| Parameters | none: the record's count `K` is 0 in `HAUNTED`, `WEST` and `ED`, the init reads none, and no placement has the extra word | `0x420BC0`–`0x420C3D` | [V]; data [M] |
| Flag bit 0 | set → clip `OUT`, clear → clip `IN`. The clip *is* the direction: the update tests the clip's tag, not the flag | `0x420BD1`–`0x420BE4`; `0x420D28`–`0x420D34` | [V] |
| Flag bit 1 | `+0xF4` := 1 when clear, 0 when set: does the camera offset slide on the way **in**? An `OUT` pad stores it and never reads it | `0x420C2C`–`0x420C36`; `0x420D3E` | [V] |
| Flag bits 8–9 | despawn class `+0x62`, raised to at least 1 | `0x420BEC`–`0x420BF3` | [V] |
| Flag bits 10–12 | depth index `+0x60`, as for every object. Only the pad in plane 13 of 10.0 has it (7) | `0x412761`–`0x41276D` | [V]; [M] |
| Update, draw | update := `0x420C60`. `+0x1C` stays 0, so the default draw is used: the pad has no draw code of its own | `0x420BCA`; `0x4127B5` | [V] |
| `+0x80`, `+0x84`, `+0xA8` | animating, sound done and slide counter, all := 0 | `0x420BF9`–`0x420C1C` | [V] |
| `+0x88` | launch pose := poses − 2 = **3** (both clips have 5 poses; `0x4160E0` counts the pose ends). The `Jumppad`'s special case for more than 5 poses is absent | `0x420C0D`–`0x420C26` | [V]; [M] |

Both clips have the box (−15, −17, 16, −1). The rate is 64 for `IN` and 68 for `OUT`,
the same in all three worlds [M].

## 4. Update (`0x420C60`–`0x420EEC`), in order

```text
if +0x80:                                         # 0x420C65
    advance the pose; on the wrap: +0x80 := 0, pose := 0, layers rebuilt   # 0x420C70-0x420C92
if claim(self, surface):                          # 0x413510 with 0x420C40
    +0x80 := 1 ; 0x59E94C := 0                    # no normal jump from a pad
    if +0x84 == 0: sound 0x3F at the pad ; +0x84 := 1      # 0x420CBF-0x420CD1
    if pose == +0x88:                             # 0x420CDE-0x420CF1
        hero state |= 0x403 ; hero vy := -6.0 ; 0x59E94C := 0xA000 ; sound 0x35 (hero, lock 40)
        +0xF8 := 0x52C5C4 (W) ; +0xA8 := 1000 ; 0x59F164 := 0 ; 0x498F70 := 0
        if clip is IN:                            # 0x420D3A-0x420DBA, P = the pad's plane
            slide := +0xF4 ; 0x59E774 := record P ; 0x498F1C := record P+1 ; +0xAC := -5
        else:                                     # 0x420DBF-0x420E38
            slide := (the hero plane's scale +0x42 == 1000) ; 0x59E774, 0x498F1C := record P-1 ; +0xAC := +5
        0x59F25E := the new record's index (+0x34)
else:
    +0x84 := 0                                    # 0x420E3A
if +0xA8 != 0:                                    # 0x420E44, runs in the launch tick too
    +0xA8 += +0xAC                                # A
    0x52C568 := A          (IN)  or  A - 250  (OUT)        # 0x420E5A-0x420E7D
    0x4777C4 := 0 ; 0x471B20 := 50
    if slide: W := +0xF8 + trunc((A - 1000) * 134 / 100)   # 0x420E82-0x420EB5
    if A in (750, 1000, 1250): 0x52C568 := 0 ; +0xA8 := 0  # 0x420EBC-0x420EE1
```

All of it is [V]. `slide` is the field `+0x11C`. Notes:

- **The claim** is the shared platform test of §2.39.d: same plane, `x − 15 < hero x <
  x + 16`, from above only, refused in helicopter flight and death. The surface is
  `y − 17 + h(pose)`. `h` is the word table `0x466800` = 0, 2, −15, −17, −17, … [M],
  the same values as the `Jumppad`'s table `0x466870` [M].
- **`A = 1000` can never be met** after the first step: it starts at 995 or 1005 and
  moves away [derived].
- **Not tested**: any key, the lock `0x52C52C`, the hurt timer. The hero needs no
  input [V by absence, `0x420CA5`–`0x420CF1`].
- **Not frozen**: unlike the `Bridge`, the pad writes neither the freeze bit `0x10`
  nor vx. The hero steers in flight [V]; holding a direction from the launch moved
  him 115 to 116 px in the 50 ticks (plane 5 of 8.0) [M].
- **While `0x52C568` ≠ 0** the hero takes no contact damage (`0x40FEC2`), the `Finish`
  lift does not take him (`0x42B002`), and his clip is `JPAD` as long as state
  `0x400` is set (`0x411480`–`0x4114A1`) [V].
- **The slide lives in the pad.** If the pad is released while it runs, the counter
  and W stay where they are and the `Finish` lift then refuses the hero [M: hero
  teleported away at launch + 42, counter left at 765]. Play cannot do that by
  running: 116 px is less than the 160 px margin of despawn class 1 [derived].

## 5. Tick table [M, `pad.py`: identical for all 33 pads]

Tick 0 is the first tick the claim holds.

| Tick | Event |
|---:|---|
| 0 | sound `0x3F`; the pose starts to advance on tick 1 |
| 0–3, 4–7, 8–11 | poses 0, 1, 2; feet at pad y − 17, − 15, − 32 |
| 12 | pose 3: launch, plane change, first step of the slide |
| 19 (`OUT`), 20 (`IN`) | the clip wraps and stops at pose 0 |
| 42 | highest point, 148 px above the launch height (pad y − 180); the tick is from the trace of 8.0's first pad |
| 61 | step 50: `0x52C568` := 0, W at its final value |

| Step `u` (1 at the launch) | 1 | 2 | 10 | 25 | 49 | 50 |
|---|---:|---:|---:|---:|---:|---:|
| `0x52C568`, `IN` | 995 | 990 | 950 | 875 | 755 | 0 |
| `0x52C568`, `OUT` | 755 | 760 | 800 | 875 | 995 | 0 |
| W change, `IN` with slide | −6 | −13 | −67 | −167 | −328 | −335 |
| W change, `OUT` with slide | 6 | 13 | 67 | 167 | 328 | 335 |

[derived] from §4; the run agrees.

**Without a slide** W does not move and the hero is played at 75 % in the far plane
until he comes back. Measured [M, `seq.py`]:

| Sequence | hero plane (0 = playfield), W, scale |
|---|---|
| 14.0: pad (2771, 480) `0x2`, then pad (2790, 416) `0x3` | 1, 0, 750 → 0, 0, 1000 |
| 14.0: pad (376, 480) `0x0`, then pad (2790, 416) `0x3` | 1, −335, 1000 → 0, 0, 1000 |
| 10.0: pads (1031, 352), (936, 352) `0x2`, (645, 336) `0x3` | 1, −335, 1000 → 2, −335, 750 → 1, −335, 1000 |
| 10.0: pads (1031, 352), (936, 352) `0x2`, then `Bret` (233, 352), pad (1145, 400) | … → 3, −670, 750 → 4, −1005, 750 |

In the last row the hero goes on one step too small: slides are relative. A touched
`Revive` or a respawn sets W afresh (`0x427869`, `0x42AB15`) [V].

## 6. Where the pads are, and what ends each level [M]

33 pads in five levels. The plan's 11 are those of the playfield planes. "Plane"
is the world file's plane number; the engine of the original numbers the *active*
planes 0, 1, 2 … and "next plane" means the next active one. All pads have
`params = ()`.

| Level | Plane: pad (x, y) flags |
|---|---|
| **8.0** | **4: (2325, 352) `0x0000`** · 5: (3755, 336) `0x0000` |
| **10.0** | **9: (1031, 352) `0x0000`** · 10: (936, 352) `0x0002` · 11: (645, 336) `0x0003` · 12: (1145, 400) `0x0000` · 13: (96, 352) `0x1C00` · 14: (1196, 384) `0x0000` · 15: (125, 368) `0x0000` |
| **14.0** | **2: (376, 480) `0x0000`, (2771, 480) `0x0002`, (3283, 448) `0x0002`, (3859, 432) `0x0002`** · 3: (2790, 416) `0x0003`, (4124, 464) `0x0003` |
| **16.0** | **7: (430, 704) `0x0000`, (1831, 752) `0x0002`, (5427, 880) `0x0002`, (5813, 640) `0x0002`** · 8: (2108, 752) `0x0003`, (5468, 832) `0x0003`, (5964, 576) `0x0003` |
| **19.0** | **2: (1240, 320) `0x0000`** · 3: (106, 416) `0x0000` · 4: (1306, 384) `0x0000` · 5: (969, 320) `0x0002`, (132, 272) `0x0000` · 6: (343, 320) `0x0003`, (106, 240) `0x0000` · 7: (1285, 304) `0x0000` · 8: (168, 384) `0x0000` · 9: (562, 384) `0x0000` · 10: (1200, 432) `0x0000` |

Bold = the playfield plane. For the card's three levels: **no parameters, flags
`0x0000`**, so each leads one plane inwards with a slide [M; V].

**The chains** [M, `seq.py`; `Bret` = Up at the bridge, §7]:

| Level | Route by plane | Lift | Result of the run |
|---|---|---|---|
| **8.0** | 4 → 5 → 6, both by pad. Also by `Bret`: 4 → 5 at x 1928, 2969, 5097; 5 → 6 at x 4905 | `Finish` (223, 237), flags `0x0000`, plane 6 | banner 4; story section 8 → 9; `MAP` loaded |
| **10.0** | 9 → 10 pad; 10 → 11 `Bret` (136, 352) or the pad; 11 → 12 **`Bret` (233, 352) only**; 12 → 13 → 14 → 15 → 16 pads; 16 → 17 **`Bret`** (665 or 857, 352); 17 → 18 **`Bret`** (760, 352) | `Finish` (96, 233), flags `0x0000`, plane 18 | banner 4; 10 → 11; `MAP` loaded |
| **19.0** | 2 → 3 → … → 11, nine pads. The no-slide pad (969, 320) of plane 5 and the `OUT` pad (343, 320) of plane 6 are a side trip | `Finish` (234, 172), flags `0x0000`, plane 11 | banner 4; 19 → 20; `MAP` loaded |

- The lift is the ordinary one of §2.38.e: hero in the lift's plane
  (`0x42AFF2`–`0x42AFFC`), `0x52C568` = 0 (`0x42B002`), \|Δx\| < 32, lift y < hero y <
  lift y + 120, standing, Up held [V]. It alone wrote the end: map flag `0x427B4A`,
  level ended `0x427B50`, story section `0x427B62`, 32 to 35 ticks after Up [M].
- **Control** [M]: in 8.0 the hero standing at the same x one plane earlier, Up held for
  400 ticks, gave no banner and no level-end write. In 10.0 and 19.0 there is no floor
  at that place, so the control says nothing there.
- Riding each of the 33 pads gave **no** write to `0x52C59C`, `0x59E958`, `0x49C4B0`,
  `0x52C5F4`, `0x4645BC`, `0x4645C0`, `0x4645C4`, `0x4645C8`, `0x59C718` or `0x59E918`
  [M, `chain.py`]. By reading, the same for the handler and all it calls
  (`0x416140`, `0x4160E0`, `0x4161B0`, `0x416210`, `0x413510`, `0x40D5F0`, `0x40D570`):
  one *read* of `0x52C5F4` in `0x40D5F0` and nothing else [V by scan, `xref.py`].

**Landing** [M, `chain.py`]. Without input the hero lands in the arrival plane from 18
pads. From the other 15 there is no floor straight below, and he must steer. Holding one
direction from the launch landed him every time:

- left: 10.0 (645, 336), (1145, 400), (1196, 384); 19.0 (1240, 320), (1306, 384),
  (343, 320), (1285, 304), (1200, 432)
- right: 14.0 (4124, 464); 16.0 (1831, 752); 19.0 (106, 416), (132, 272), (106, 240),
  (168, 384), (562, 384)

## 7. Two neighbours that also change the plane

Only the plane-changing part of these two was read; the rest belongs to their own cards.

- **`Bret`** (index 72, update `0x4333D0`) is the `Bridge` of `HAUNTED`: \|Δx\| < 8,
  \|Δy\| < 10, standing, lock clear (`0x4333E4`–`0x433428`); **Up** in plane P → P + 1
  (`0x43342E`–`0x4334DB`), **Down** in P + 1 → P (`0x4334E0`–`0x4335A8`); 2 per tick
  between 1000 and 750 [V].
  Up at each of the nine `Bret`s of 8.0 and 10.0 moved the hero one plane inwards [M].
- **`Hangover`** (update `0x41D9D0`) has the same two branches, Up
  (`0x41DA31`–`0x41DADE`) and Down (`0x41DAE3`–`0x41DBAB`) [V]. Not run.

So both are **traversal objects**, not only pictures. 10.0 cannot be finished without
`Bret` [M: plane 11 holds no `IN` pad, planes 16 and 17 hold no pad].

## 8. Globals, and who else touches them

[M, `xref.py`]. One address per owner; "+n" = n more places. "Engine" is code below
the first handler `0x417E60`. Owners are the nearest handler start below the address
[derived], so a shared routine is counted under the handler before it. "Block
`0x42E440`" is `Zombie` and the shared routines after it (helmet, bursts, weapon
wheel). `Lang`, `Copy`, `TitT`, `MapT` and `Mapf` are names of the handler table.
A register-held access would not show.

Written or read by the handler itself:

| Global | Superpad | Other writers | Other readers |
|---|---|---|---|
| `0x49C4C4` | R `0x420CF7`, W `0x420D07` | engine `0x40EEB4` +42; `Lang` `0x417EA8`; Evil `0x41847A` +2; Lock `0x41A3FE` +1; Airship `0x41B10C` +3; ForceScrolling `0x41C2CB` +1; `TitT` `0x41D5F9`; TitleControl `0x41D6A1`; Hangover `0x41DAAF` +2; Buzzard `0x41FBF1` +5; Wall `0x421229`; Bubble `0x421E9F` +4; Magic box `0x4223AB` +4; Coffin `0x4228AE`; `MapT` `0x423C3E` +1; Map `0x424136`; Continue `0x42456C`; Smoke `0x426814` +1; Rope `0x42A012` +8; Start/Finish `0x42AC56` +4; block `0x42E440` `0x42ECB4` +12; Water `0x431C84` +3; Bridge `0x432E0F` +2; Bret `0x4334AC` +2; Jumppad `0x433FC5` | engine `0x40EE6F` +102; `Lang` `0x417E96`; Evil `0x41816E` +5; Lock `0x41A3F5` +1; Airship `0x41A521` +8; ForceScrolling `0x41C2BF` +1; `TitT` `0x41D5CE`; TitleControl `0x41D697` +1; Hangover `0x41DA17` +3; Buzzard `0x41FB44` +3; Wall `0x4211E2` +1; Bubble `0x421E6A` +4; Magic box `0x422360` +3; Coffin `0x42289E`; `MapT` `0x423C17` +2; Map `0x424369` +1; Continue `0x424558` +1; Smoke `0x42677F` +3; Exit `0x4276F8`; Falling tree `0x4293A2`; Rope `0x42A001` +6; Start/Finish `0x42AC35` +5; block `0x42E440` `0x42ECA5` +15; Water `0x431B0C` +4; Bridge `0x432D77` +3; Bret `0x433414` +3; Jumppad `0x433FB5` |
| `0x59F250` | W `0x420D0C` | engine `0x40F8EB` +25; Airship `0x41BE76` +3; ForceScrolling `0x41C3F7`; `TitT` `0x41D5DC`; TitleControl `0x41D792`; Buzzard `0x41FBE7` +2; Bubble `0x422002` +1; Magic box `0x42257A`; Coffin `0x4228B3`; `MapT` `0x423E1C` +1; Smoke `0x4267B2` +1; Start/Finish `0x42AF89` +2; block `0x42E440` `0x42EE21` +5; Water `0x431C1D` +3; Jumppad `0x433FCA` | engine `0x40EF1F` +41; Airship `0x41BE6B` +1; Magic box `0x422369` +1; `MapT` `0x423E00`; Map `0x424385`; Smoke `0x42679C`; Start/Finish `0x42AF6D`; Water `0x431C02` +1 |
| `0x59E94C` | W `0x420CB5`, W `0x420D16` | engine `0x40F996` +12; Buzzard `0x41FD7E` +1; Bubble `0x42200C` +1; Magic box `0x42259C`; Coffin `0x4228BD`; block `0x42E440` `0x42EFC7` +1; Water `0x431C5A` +1; Jumppad `0x433F96` +1 | engine `0x4105BC` +1 |
| `0x59F164` | W `0x420DA6`, W `0x420E2E` | engine `0x40F9B4` +6; Airship `0x41BED9` +1; ForceScrolling `0x41C423`; Hangover `0x41DBB1`; Buzzard `0x41FC04`; Bubble `0x421E99`; Magic box `0x422540`; Water `0x431CDC`; Bridge `0x432F11`; Bret `0x4335AE` | engine `0x410ED8` +2; Wall `0x421206`; Thief `0x424A78` |
| `0x498F70` | W `0x420DB0`, W `0x420E33` | engine `0x40F9BA` +7; Airship `0x41BEDE` +1; ForceScrolling `0x41C428`; Hangover `0x41DBB7`; Buzzard `0x41FC09`; Bubble `0x421EA4`; Magic box `0x422546`; Water `0x431CF6`; Bridge `0x432F17`; Bret `0x4335B4` | engine `0x4116DB` +2; Wall `0x421214`; Thief `0x424A85` |
| `0x59F25E` | W `0x420D7F`, W `0x420E05` | engine `0x40F85E`; Hangover `0x41DAA3` +3; Start/Finish `0x42AB2B`; Bridge `0x432E03` +3; Bret `0x4334A0` +3 | engine `0x40FF10` +8; Hangover `0x41DA35` +1; Buzzard `0x41FB76`; Bubble `0x421E15`; Magic box `0x42237E`; Smoke `0x4266EB` +1; Exit `0x4276E7`; Revive `0x4277DF`; Boulders `0x428B79` +1; Ballon `0x429750`; Start/Finish `0x42AEEA` +1; Generator `0x42D16F`; Bats `0x42DA8C`; Barrel `0x42E140`; Bridge `0x432D95` +1; Bret `0x433432` +1 |
| `0x498F1C` | W `0x420D75`, R `0x420DBF`, W `0x420DF5` | engine `0x40F87C`; Hangover `0x41DA9A` +3; Start/Finish `0x42AB22`; Bridge `0x432DFA` +3; Bret `0x433497` +3 | engine `0x40DB3C` +34; Evil `0x4184FB` +5; Lock `0x41A40C` +1; Airship `0x41A753` +19; ForceScrolling `0x41C2AD` +3; `TitT` `0x41D58F`; TitleControl `0x41D76F` +2; Hangover `0x41DB07`; Fluegel `0x41E07A`; Map `0x424158` +4; Exit `0x427701`; Revive `0x427886`; Start/Finish `0x42A971` +8; ScrollMap `0x42B7F5` +1; Generator `0x42D2DC` +1; block `0x42E440` `0x430BCC`; Bridge `0x432E67`; Bret `0x433504` |
| `0x59E774` | W `0x420D5B`, W `0x420DFB` | Hangover `0x41DA6D` +1; Bridge `0x432DCD` +1; Bret `0x43346A` +1 | engine `0x40C372` +3 |
| `0x52C5C4` | R `0x420D99`, R `0x420E21`, W `0x420EB5` | engine `0x40FA42`; Hangover `0x41DC7F`; `MapT` `0x423E5C`; Map `0x4241A3` +2; Revive `0x427874` +1; Start/Finish `0x42A9B8` +4; Bridge `0x432FDF`; Bret `0x43362E` | engine `0x40C0E7` +3; Hangover `0x41DACE` +1; Little Hero `0x423BAF`; `MapT` `0x423CE5`; `Mapf` `0x42407D`; Revive `0x427898`; Start/Finish `0x42A9EF` +1; ScrollMap `0x42B85B`; Bridge `0x432E2E` +1; Bret `0x4334CB` +1 |
| `0x52C568` | W `0x420E7D`, W `0x420ED7` | engine `0x40F9F5`; Hangover `0x41DBCB` +1; Bridge `0x432F2B` +1; Bret `0x4335DB` +1 | engine `0x40C365` +8; Hangover `0x41DBE6` +2; Fluegel `0x41E0A9`; Buzzard `0x41FB86`; Thief `0x424A8E`; Smoke `0x4266F8` +1; Boulders `0x428E1D`; Start/Finish `0x42AEF6` +1; Barrel `0x42E156`; Bridge `0x432F46` +2 |
| `0x471B20` | W `0x420E73` | engine `0x40FA19`; Hangover `0x41DBD5`; Bridge `0x432F35`; Bret `0x4335E7` | engine `0x40C476` |
| `0x4777C4` | W `0x420E69` | Hangover `0x41DBF6` +3; Bridge `0x432F56` +3; Bret `0x4335F9` | engine `0x40C448`; Hangover `0x41DC2C`; Bridge `0x432F87` |

What they are: `0x49C4C4` hero state, `0x59F250` hero vy, `0x59E94C` jump-hold
counter, `0x59F164` / `0x498F70` `SPIN` in the air / on the ground, `0x59F25E` hero
plane, `0x498F1C` hero's plane record, `0x59E774` nearer record of a crossing,
`0x52C5C4` camera distance W, `0x52C568` crossing counter, `0x471B20` depth bias of
the crossing hero, `0x4777C4` his lift in px (0 on a pad).

Touched through the claim `0x413510`:

| Global | Superpad | Other writers | Other readers |
|---|---|---|---|
| `0x52C704` | (callee) | engine `0x40EF16` +3 | engine `0x40EEDF` +10 |
| `0x59C744` | (callee) | engine `0x40FAA8` +4 | engine `0x410C7C` +5; Shark `0x426233` +1; block `0x42E440` `0x42FCBC` |
| `0x59C710` | (callee) | engine `0x40EF3F` +2 | engine `0x413661` +3; Water `0x431B23` +3 |
| `0x59F23C` | (callee) | engine `0x40F8B9` +14; Airship `0x41A7B6`; ForceScrolling `0x41C381` +1; `TitT` `0x41D5B5`; Buzzard `0x41FC50`; Bubble `0x421F33`; Magic box `0x4224E4`; `MapT` `0x423BFF` +1; Continue `0x424567`; Whale `0x424983`; Tonnetje `0x426BDB` +5; Seesaw tree `0x4291F9`; Loose tree `0x42968C`; Start/Finish `0x42AA15` +2; block `0x42E440` `0x42EF27` +1 | engine `0x40D6F1` +29; Airship `0x41A7A9` +1; ForceScrolling `0x41C362`; TitleControl `0x41D7BF`; Hangover `0x41D9E7`; Fluegel `0x41E08A`; Slimer `0x41F75F` +1; Buzzard `0x41F9F9` +4; Cowboy `0x4201B9` +2; Dracula `0x420671` +6; Wall `0x421145` +1; Pirat `0x421846`; Werewolf `0x421974` +1; Bubble `0x421D60` +3; Magic box `0x422348` +1; Doodskist `0x422A13`; Skylift `0x423946`; `MapT` `0x423C0A` +1; Whale `0x42491F` +2; Thief `0x424B40` +3; Swing `0x425AEE`; Blowfish `0x426042` +3; Shark `0x4261CA` +1; Smoke `0x4266C9`; Tonnetje `0x426BEF` +3; Exit `0x427706`; Revive `0x4277A0` +1; Moneybag `0x428586`; Boulders `0x428E38`; Seesaw tree `0x4291C7`; Loose tree `0x429636`; Ballon `0x4297D5` +2; Start/Finish `0x42ADBE` +3; Generator `0x42D195` +1; Bats `0x42DA70`; Henchlemming `0x42DE7C`; Barrel `0x42E030` +1; Mutant `0x42E36B` +1; block `0x42E440` `0x42E646` +6; Bridge `0x432D47`; Bret `0x4333E4`; Lorock `0x433D4A` |
| `0x59F246` | (callee) | engine `0x40F940` +10; Airship `0x41A7B0`; ForceScrolling `0x41C37B` +1; `TitT` `0x41D5BE`; Buzzard `0x41FC5F`; Bubble `0x421F47`; `MapT` `0x423C10` +1; Continue `0x424551`; Whale `0x42498D`; Tonnetje `0x426C06` +1; Start/Finish `0x42AA09` +2; block `0x42E440` `0x42F283` | engine `0x40FE3F` +2; Magic box `0x4224D7`; Tonnetje `0x426BD4` +3; Seesaw tree `0x4291F2`; Loose tree `0x429685`; block `0x42E440` `0x42EF1D` |
| `0x59C750` | (callee) | engine `0x40EEEB` | engine `0x413556` +1 |
| `0x52C6CC` | (callee) | engine `0x40EEF8` | engine `0x413658` +1; Water `0x431B31` +2 |
| `0x59C708` | (callee) | engine `0x40F9D2` +3; Airship `0x41BE99` +1; ForceScrolling `0x41C3E3` | engine `0x407FCC` +15; Airship `0x41B3A8` +2; ForceScrolling `0x41C306` +1; `Copy` `0x41CA87`; Fluegel `0x41E097`; Buzzard `0x41FB5C`; Bubble `0x421E25`; Thief `0x424A6B` +1; Smoke `0x426772`; Revive `0x4277D1`; Time `0x427F7C`; Boulders `0x428DEE`; block `0x42E440` `0x42E8AF` +5; Water `0x431C43` |
| `0x59E764` | (callee) | engine `0x40F9A0` +11; Water `0x431CFB` | engine `0x4105C6` +10 |

These are: best surface this tick, rider platform, predicted feet y, hero x (integer,
and its 16.16 high word), last tick's surface, hero y at tick start, death timer,
jump lockout. It also reads `0x49C4C4`, `0x59F250` and `0x59F25E`. The sound requests
`0x40D5F0` and `0x40D570` read `0x461C78`, `0x461CEC`, `0x59F1DC`, `0x52C5F4`,
`0x464578`, `0x464424` and the sound table, and write the
sound's lock word in that table and a bit at `0x52C530`; their users are in §2.21.

## 9. What the build card needs

- **Placement**: x, y, plane, `out = flags & 1`, `slide_in = not flags & 2`. No parameters.
- **State per pad**: animating, pose position (8.8), sound armed, slide counter A
  (0 = idle), direction, slide on/off, W at the launch. All of it goes in snapshots.
- **Constants**: box (−15, −17, 16, −1); surface offsets 0, 2, −15, −17, −17; rate 64
  `IN`, 68 `OUT`; launch pose 3 (tick 12); vy −6.0; hold counter `0xA000`; state
  `0x403`; sounds `0x3F` at the pad, `0x35` at the hero (lock 40); A 1000 ± 5 per
  tick, 50 steps; W ± 335 as in §4 (truncate toward zero); depth bias 50, lift 0.
- **Reuse**: `Jumppad` for the claim, the forced rise and the `JPAD` clip; `Bridge`
  (§2.69) for the planes in depth and the hero drawn between them. **Different from
  the `Bridge`**: no key, no freeze, 50 ticks instead of 125, a straight-line W, no
  way to turn back, hero lift 0.
- **Order**: the plane changes in the launch tick, before that tick's hero step.
  The slide's first step is in the same tick.
- **While the counter runs**: no contact damage, no lift; landing early (8.0's second
  pad, 42 ticks after the launch) does not end it.
- **The slide must finish** even if the engine would release the pad.
- **`Bret` comes with it**: 10.0 needs both. 8.0 and 19.0 need only pads [M].
- **The level end needs no new rule**: the `Finish` lift, in the last playfield plane.
- **Known answers**: the tables of §5 and the chains of §6.

## 10. Open questions (draft ids; the fold card gives the Q numbers)

| Id | Question | Why it matters | How to settle it |
|---|---|---|---|
| SP-1 | Can each of 8.0, 10.0 and 19.0 be **played** from `Start` to `Finish`? The hero was carried between the objects here, and the levels' other objects (`Pirat`, `Skylift`, `Shark`, `Mast`, `Smoke`, `Slimer`) were not read | gate G3 of the plan | an input tape once the objects are built |
| SP-2 | Can a second portal be started while a pad's slide still runs (both write `0x52C568` and W)? | the engine must pick one owner | look for a `Bret`, `Hangover` or pad within 50 ticks of each landing |
| SP-3 | 10.0 through pad (936, 352) and then `Bret` (233, 352): the rest is played at 75 % until a `Revive` (planes 12, 14). Does the engine's camera limit hold there, also in the wide view? | 10.0's look on that route | render plane 12 at W = −670 in both |
| SP-4 | What the hero falls into where the arrival plane has no floor (15 pads): which rule kills him, and at what y? | the penalty for not steering | read the bottom test for a zoom plane; deaths were held off here |
| SP-5 | Does the depth index 7 of 10.0's pad (96, 352) visibly change its order against the tiles? | drawing order | compare a frame |
| SP-6 | The pictures of `IN` and `OUT` and their crossing were not compared with a recording | look | one capture of 14.0 |

## 11. Statements elsewhere that this contradicts (for the fold card)

- `roadmap/62` §2.2, rows 8.0, 10.0, 19.0 "none in the plane [H]", the paragraph after
  the table, §3.1 (`Superpad` "the unread end"), §6 M1 and §9 R1: the end is a
  `Finish` lift in plane 6 / 18 / 11. D4 is not needed for these levels.
- `roadmap/62` §3.2: 33 `Superpad`s, not 11; 12 `Finish` lifts, not 9; 9 `Bret`s, not 3;
  "`Bridge` portals 0" is right for the name only, `Bret` and `Hangover` are portals too.
- `roadmap/62` §3.3 lists `Hangover` and `Bret` as undrawn quads only.
- **The size of the work**: §2 and §3 of the plan and `first-world-census.csv` count
  only the playfield plane. The further planes the hero can reach in the five zoom
  levels hold **482** more placements: 8.0 106 (planes 5, 6), 10.0 140 (10–18), 14.0 40
  (3), 16.0 82 (8), 19.0 114 (3–11) [M].
- `file-formats.md` §2.53.f names the hero build, the `Start` and the `Bridge` as
  writers of the hero's plane; `Superpad`, `Bret` and `Hangover` write it too (§8).
