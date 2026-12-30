# Reading: `Onmogelijk` in 20.1, and objects without a handler

Card 1.0-M1-3 (`t_fc10f3d1`), 2026-12-30. Input for the fold card 1.0-M1-5.
`§2.x` means [`../file-formats.md`](../file-formats.md); "plan 62" means
[`../roadmap/62-release-1.0-all-levels-plan.md`](../roadmap/62-release-1.0-all-levels-plan.md).

**inert: yes** for the *placement* in 20.1. It never becomes an object: not drawn, not
updated, not hit-tested, and no script reads it.

**But the *record* `Onmogelijk` is not inert.** It holds the pictures and boxes of the
final boss's second and third forms and of everything they throw. The `Evil` handler looks
it up by name in four places. The plan's reading "no handler: an inert record" is right
for the placement and wrong for the record.

Grades: **[V]** read in the instructions at the cited addresses, **[M]** measured (§1),
**[derived]** computed from those, **[H]** hypothesis. Addresses are virtual addresses of
the retail `LOMAX.EXE`.

## 1. Method

- **Reading**: a linear disassembly (`capstone`), outside the repository. Read: the `NMY`
  and `GNMY` readers, the three spawn paths, the fallback, and the `Evil` handler from
  `0x4180C0` to `0x41A2AA`, the last only for its uses of the record.
- **Placements**: the census of §6, over every *active* plane.
- **Runs**: the original's loader, level build, spawn, update and draw code for 20.1
  under Unicorn, with the user's own files (the method of §2.70). Sound start, textures
  and file reads are stubbed. The hooks were live from the level load on. They saw the
  spawn of `Eviled` and of the other placements, so an empty result is a real one.
- **What was forced**: the hero was kept alive, and the boss was "hit" by setting its
  pending-hit bit (`+0x58` bit `0x20000`), not by play.

## 2. The rule: what a record without a table entry gets

"Index `0xFFFF`" does not mean "no handler". It means the **fallback handler**
`0x434060`, and only if the placement is spawned at all.

| Step | What happens | VA | Grade |
|---|---|---|---|
| 1. `NMY` reader | the type index `+0x16` is set to `0xFFFF`, then the first four letters are compared with the 89 names at `0x464650`; a match overwrites it. The record is kept in the record table either way | `0x415353`–`0x415396` | [V] |
| 2. `GNMY` reader | the placement node is built from the record (K, x, y, flags). The type index is not looked at | `0x414D16`–`0x414DDB` | [V] |
| 3a. Spawn at level build | only placements with flag `0x4000` | `0x41241C`–`0x412423` | [V] |
| 3b. Spawn by the camera window | skipped if the 2-bit class does not match this tick's class, **if flag `0x2000` is set** (`0x4125A0`), or if already spawned | `0x412594`–`0x41265B` | [V] |
| 3c. Spawn by a `Generator` | follows the chain of extra words (flag `0x8000`) from the generator | `0x42D1E0`–`0x42D263` | [V] |
| 4. Dispatch | `0x4126A0` makes the entity. Index ≥ 0 calls the table at `0x4647B8`, a negative index calls `0x434060` | `0x4127C6`–`0x4127E2` | [V] |
| 5. Fallback init | update := `0x434090`; clip := the record's **first** clip. A record without clips is hidden (`+0x58` bit `0x4`) | `0x434060`–`0x43408C` | [V] |
| 6. Fallback update | advances the clip, nothing else | `0x434090`–`0x4340A4` | [V] |
| 7. Draw | the draw pointer stays 0, so the default draw is used | `0x4127B5` | [V], §2.42.f |

`0x4126A0` has five callers [V by scan]: 3a (`0x412423`), three in 3b (`0x4125FA`,
`0x41261D`, `0x41264F`, all behind the same flag test) and 3c (`0x42D22F`).

So a spawned object without a table entry is **drawn, animated and never hit**: its only
flags are the placement's bits 8 to 15, and neither the contact bit `0x20` nor the
hittable bit `0x10000` is among them [V; derived].

## 3. The placement in 20.1

One placement, playfield plane 13, at (210, 248): **flags `0x2000`**, no parameters, no
extra word [M]. Type index −1, K = 0 [M].

- 3a does not take it: flag `0x4000` is clear. 3b does not: flag `0x2000` is set. 3c does
  not: 20.1 has no `Generator` and no placement of its three active planes has an extra
  word [M].
- **Run** [M]: from the level load through all three boss forms to the level's end (8,414
  ticks, two random seeds), `0x4126A0` was never called for it and `0x434060` was never
  entered. The only code that read the placement was the reader, the two loops over all
  placements at level build (`0x40ED7C`, `0x412416`) and the class and flag test of 3b.
  **Nothing in the `Evil` handler read it.**
- **Counter-test** [M]: with flag `0x2000` cleared in memory, 3b spawned it on tick 1
  through `0x434060`. It stood at (210, 248) with the clip `MEGA`, flags 0 and the default
  draw for all 700 ticks. So the flag, not the missing name, is what keeps it away.

## 4. Who uses the record

The name occurs once in the program, at `0x466914`, and four instructions refer to it.
All four are in the `Evil` handler [V by scan]:

| Use | VA | Grade |
|---|---|---|
| Boss form 2, init: the boss entity's record pointer := `Onmogelijk`, clip `MEGA` | `0x418CA3`–`0x418CCA` | [V; M] |
| Boss form 3, init: the same swap, clip `MEGA` | `0x419AD3`–`0x419AFA` | [V; M] |
| Spawner of a `ROCK`: from form 1 (`0x418B8D`, `0x418BCF`) and form 3 (`0x41A221`, `0x41A288`) | `0x419710` | [V; M] |
| Spawner of a `BOMB`: from form 3 (`0x41A22B`, `0x41A29B`) | `0x4192E0` | [V; M] |

The lookup `0x4162D0` compares the whole name and searches the record table, `MAIN` first.
In the run it returned the same record the placement points to [M]. The children of forms 2
and 3 are made without a name, so they take the boss's record, `Onmogelijk` [V].

All six clips are used [V for the clip choice, M for the run]:

| Clip | Poses, rate | User (update, draw) |
|---|---|---|
| `MEGA` | 2, 64 | the boss: form 2 (`0x418F20`, `0x419150`), form 3 (`0x419D40`, `0x419150`) |
| `DOLL` | 2, 64 | two children of form 2, one with the mirror bit (`0x419510`, `0x4196E0`) |
| `ARMS` | 2, 64 | two children of form 3, one with the mirror bit (`0x41A2B0`, default draw) |
| `ROCK` | 1, 64 | thrown rocks (`0x4197E0`, `0x419AA0`); also held by `DOLL` |
| `BOMB` | 1, 64 | thrown bombs (`0x4193D0`, `0x419480`); also held by `DOLL` |
| `ROOK` | 8, 76 | small puffs from the boss's four clip events (`0x4183E0`, `0x418430`) |

Only form 1 uses the record `Eviled`. Its rocks already need `Onmogelijk`: the first one
came at tick 375 [M].

## 5. The hit count: 3 + 5 + 5, not 5

This came out of finding where the record is swapped, and it changes the size of the boss.
The boss keeps its state in its placement's word `+0x14`: bits 0–3 count hits, bits 4–5
hold the form [V `0x4180ED`–`0x41811D`].

| Form | Record | Hits | Then | VA |
|---|---|---:|---|---|
| 1 | `Eviled` | 3 | he falls; below y 1000 form 2 starts, count 0 | `0x418971`, `0x4188F0`–`0x418905` |
| 2 | `Onmogelijk` | 5 | 240 ticks later form 3 starts, count 0 | `0x418FA3`, `0x4190EA`–`0x4190FB` |
| 3 | `Onmogelijk` | 5 | the level-end flag and playlist index 7 are set; the scene runs on to the fade | `0x419DCB`–`0x419E1F` |

[V], and the run needed exactly **13** hits in both seeds [M]. The "fifth hit" of §2.70.f is
the fifth hit *of form 3*.

The form survives a death: the rebuild keeps the low byte (`0x412416`) and the init clears
only the hit count (`0x4180C8`) [V]. Forced rebuild in form 2 with 2 hits: form 2, 0 hits [M].

## 6. The same rule elsewhere in sections 6–20

**Four names in sections 6–20 have no table entry. `Obstacle` (2: 12.1, 17.1), `EndSpikes`
(1: 12.1) and `Onmogelijk` (1: 20.1) all carry flag `0x2000` and never spawn, while
`Foreground` (116 placements in 14 levels: 63 in playfield planes, 53 in deeper active
planes) never carries it, is spawned, and is drawn by the fallback** [M; V].

Two findings for later cards:

- **`Foreground` in front of the hero.** 110 of the 116 have depth index 2 (106) or 3 (4),
  which is plane depth + 8 or + 10. The hero is at + 6, so they cover him [derived from
  §2.11.a; data M]. The engine draws every `Foreground` behind him, which is right only for
  index 0 (§2.42.f). None of 0.x–5.x has an index above 0 [M].
- **Flag `0x2000` and no `Generator` that leads to the placement: 17 placements never spawn.**
  The flag alone does not say that. 371 placements in sections 6–20 carry `0x2000`, and 354
  of them are left to path 3c: a `Generator` names them in its extra word, or they come later
  in the chain that starts there [M]. The other 17 are in no `Generator`'s chain, so by
  §2 none of them ever spawns [derived]:

  | Level (plane) | Placements | Number |
  |---|---|---:|
  | 12.1 (24) | `Zombie`, `Shark`, `Coffin`, `Pinball`, `Obstacle`, `EndSpikes` | 6 |
  | 16.0 (8) | `Pots` ×2: the first names the second, nothing names the first | 2 |
  | 17.1 (11) | `Cowboy`, `Spitze`, `Pinball`, `Obstacle` | 4 |
  | 20.1 (13) | `Lorock`, `Onmogelijk`, `Fragile`, `Smoke` ×2 | 5 |

  The filter, per plane: flag `0x2000` set, and the placement's index not reached by starting
  at the extra word of a `Generator` and following extra words. Flag `0x8000` on the
  placement *itself* is a different test: it says that the placement names a successor, not
  that something names it. 308 of the 371 have it clear, and a
  `Generator`'s chain reaches 292 of those 308 [M].

```python
# PYTHONPATH=src; G = the game folder. (a) Active placements whose name has no table entry;
# (b) placements with flag 0x2000 that no Generator's chain of extra words reaches.
from collections import Counter
from pathlib import Path
from lomax_modern import exe_tables, wld
from lomax_modern.anim_nmy import decode_gnmy, decode_nmy
from lomax_modern.engine.sections import resolve_level
exe = (G / "LOMAX.EXE").read_bytes()
at = 0x464650 - 0x461000 + 0x5FA00  # the 89 names, four letters each, reversed
known = {exe[at + 4 * i : at + 4 * i + 4][::-1].decode("latin1") for i in range(89)}
table, count = exe_tables.read_section_table(G / "LOMAX.EXE"), Counter()
flagged, never = 0, Counter()
for section in range(6, 21):
    for sub, active in enumerate(table.entries[section].sublevels):
        name = resolve_level(table, section, sub).world
        chunks = wld.parse_file(G / "WORLDS" / f"{name}.WLD").chunks
        records, _ = decode_nmy(next(c for c in chunks if c.tag == "NMY").payload)
        k_of = {i: (r.flags >> 4) & 15 for i, r in enumerate(records)}
        plane = -1
        for c in chunks:
            plane += c.tag == "HEAD"
            if c.tag == "GNMY" and plane in active:
                entries, reached = decode_gnmy(c.payload, k_of)[0], set()
                for e in entries:
                    if records[e.type_index].name == "Generator":
                        while e.extra is not None and e.extra not in reached:
                            reached.add(e.extra)
                            e = entries[e.extra]
                for i, e in enumerate(entries):
                    n = records[e.type_index].name
                    if e.flags & 0x2000:
                        flagged += 1
                        never[section, sub, plane, n] += i not in reached
                    if n[:4].ljust(4, "\0") not in known:
                        count[n, bool(e.flags & 0x2000), (e.flags >> 10) & 7] += 1
print(count)  # (name, flag 0x2000, depth index): placements
print(flagged, sum(never.values()), +never)  # 371, 17, (section, sub-level, plane, name)
```

## 7. What the build card must do for 20.1

1. **The placement: hide it, with a ledger line.** Spawn nothing and draw nothing. It
   belongs with `Geld`, `Obstacle` and `EndSpikes` in the hidden-by-design list: "inert
   placement (flag `0x2000`); the boss uses the record by name". Today the engine counts it as
   missing [M].
2. **The record: keep it.** The boss cards load `Onmogelijk` by name from `ED`, all six
   clips, with their boxes. It is needed from form 1 on, because of the rocks.
3. **The other `0x2000` placements of 20.1** (`Lorock`, `Fragile`, `Smoke` ×2): the same
   treatment. The boss makes these by name himself: `Smoke` `0x418648`, `Fragile`
   `0x4187AF`, `Lorock` `0x41A0DA` [V; M]. Today the engine draws the `Lorock` at (248, 115)
   from the start [M]; the original makes it only 360 ticks after the last hit [V; M].
4. **The `Evil` cards**: plan for three forms with 3, 5 and 5 hits, two records, and a form
   that survives a death.

## 8. Open unknowns

| Id | Question | Why it matters | How to settle it |
|---|---|---|---|
| ON-1 | How each form moves, how a thrown `ROCK` is turned back by the hero, and which of the boss's parts can be hit in play. Only the record's users and the hit counters were read closely here | the fight | the `Evil` reading cards of M4 |
| ON-2 | Do the 13 hits hold in play? They were forced, one flag each, never two in one invulnerable phase | length of the fight | play it by input in the original code, or a recording |
| ON-3 | The 110 `Foreground`s with depth index 2 or 3 were not looked at in a frame, and the depth in the zoom levels' deeper planes was not computed | they hide the hero | render one per world and compare |
| ON-4 | Are the two linked 16.0 `Pots` in plane 8 (§6) leftovers, or can another rule spawn them? The three spawn paths say they never appear; 16.0 was not run | two pots | run 16.0, plane 8 |

## 9. Statements elsewhere that this contradicts (for the fold card)

- Plan 62 §3.1, the paragraph before the table: "not given a handler at all (index
  `0xFFFF`)". It gets `0x434060` if it is spawned. §2.42.f has the rule; plan 62 cites
  §2.10.a, which does not.
- Plan 62 §3.1, row `Onmogelijk`: "an inert record". The placement is inert, the record is
  the boss's.
- Plan 62 §2.2 (row 20.1), §3.1 (row `Eviled`) and §4 ("five hits", "the 5th hit on
  `Evil`"), and §2.70.f "the fifth hit": 13 hits in three forms, the fifth of form 3 ends
  the game.
- Roadmap 50 §4.2 "Handlers with no table entry": for `Onmogelijk` (as for `Obstacle` and
  `EndSpikes`) the fallback is never reached. `first-world-census.csv` has the same
  "fallback `0x434060`" for it.
- §2.42.f and roadmap 50 §4.2: "70 placements in 21 levels" of `Foreground` game-wide. That
  counts the playfield planes only: 7 in seven levels of 0.x–5.x and 63 in fourteen levels of
  6–20. The deeper active planes of 8.0 (21), 10.0 (21), 14.0 (2) and 16.0 (9) hold 53 more, so
  the full count is **123 in the same 21 levels** [M]. The 116 of §6 is 63 + 53.
