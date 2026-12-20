# File formats — what is known, and how much to trust it

**Confidence legend**

- **V** — verified against the retail PC install: a measurement, with the
  command recorded in
  [`research/06-measurements-and-improvements.md`](research/06-measurements-and-improvements.md)
  (2026-11-16), in the LMX-7 reports of 2026-11-17
  ([`research/07-wp3-asset-pipeline.md`](research/07-wp3-asset-pipeline.md),
  [`research/07-wp1-patching-surface.md`](research/07-wp1-patching-surface.md),
  [`research/07-wp4-runtime-distribution.md`](research/07-wp4-runtime-distribution.md)),
  or in the LMX-11 static-analysis pass of 2026-11-18 (the `ANIM`/`NMY`/`GNMY`
  readers in `LOMAX.EXE`, §2.5/§2.6, validated with
  `lomax-modern anim-nmy`), or in the tile-pipeline pass of 2026-11-18 (the
  `HEAD`/`CELL`/`MAP`/`TTAB` readers and the flag-consuming tile-cache builder
  in `LOMAX.EXE`, §2.4/§2.8, validated with `lomax-modern probe-tiles`).
- **D** — documented by a third party `[S2]` `[S3]`, not verified here.
- **H** — hypothesis in this repository, untested against a real file.
- **retracted** — stated here previously and contradicted by measurement. The
  sentence says what was measured instead and links the measurement.

No game data is stored in this repository. Everything below is a description of
a format, not a copy of it.

## 1. Install layout

A `SETUP.EXE` install writes 110 files, ~12 MB `[S3]` `[V: measured]`:

```
LOMAX.EXE        the game (PE32, MFC 4.2, DirectDraw 7, Direct3D 3)
GAME.TXT         localised text, @ # & markers (grammar §2.18.f)      [V]
LOMAX.HLP/.CNT/.GID   Windows help
WORLDS/          *.WLD world files (levels, tiles, sprites)
SFX/             sound effects (WAV)
DEMOS/           DEMOxxNy.DAT input recordings                       [D]
JINGLES/         short music stingers
AMBIENT/         ambient loops
MUSIC/           on the CD only: *.DAT pointers into CD-DA tracks    [D]
```

The disc also holds `DIRECTX/` (DirectX 3 setup), `SETUP.EXE`, `REMLOMAX.EXE`,
`AUTORUN.INF`, `LOMAX.ICO` and `BLANK.BIN` padding `[S3]`.

## 2. `WORLDS/*.WLD` — the world container

### 2.1 Chunk sequence **[V]**

Measured in all 9 retail world files (chunk counts across the set in
parentheses):

```
WRLD  ("PS-X" magic, 1234 little-endian)                                   (9)
NMY   object types and animations                                         (9)
PARA  parallax type names ("Parallax", "ScrollMap", ...)                   (9)
(HEAD, TTAB, MAP, GNMY) repeated once per plane                        (104 each)
MACR                                                                       (7)
PAGE                                                                       (7)
CELL  8x8 cell pixels                                                      (9)
ANIM  sprite frames, many small chunks per file                          (566)
END                                                                        (9)
```

`PARA`, `MACR` and `PAGE` are **not** in the loader's documented list `[S2]`
but occur in every retail file, so they are accepted by the scanner.

World files in the PC build: `BONUS`, `ED`, `HAUNTED`, `MAIN`, `MAP`,
`MEDIEVAL`, `TITLE`, `VILLAGE`, `WEST` **[V]** (`LOGO` is listed in the
executable but not shipped `[S2]`).

### 2.2 Chunk header **[V]**

- A 4-byte tag field, **space-padded** for 3-letter tags: `NMY ` and `END ` were
  observed verbatim, `WRLD` is unpadded.
- A **big-endian** `u32` payload size; the size is payload-only.
- Sizes are multiples of 4, consistent with `File_ReadChunk` advancing by
  `size & ~3` `[S2]`. The pad sits **inside** the declared size, so the rule
  never fires on retail data: 1,041/1,041 chunks are already 4-aligned, and the
  `MAP` payloads that need padding are padded within their declared size
  **[V]** (`research/07-wp3-asset-pipeline.md` G14). A writer must therefore pad
  to 4 and include the pad in the size; a reader must not assume the pad is
  absent.

All 9 files parse as a chain that reaches EOF (`wldscan`: `confirmed-chain`,
`layout=tag+size u32be (payload)`).

### 2.3 `HEAD` **[V]**

- `u32` width and `u32` height in **8-pixel units**, big-endian. Verified on
  104/104 planes by cross-checking the sibling `MAP` (§2.4); the little-endian
  reading fails for all of them.
- Payload size is constant: **5,240 bytes (0x1478)**.
- 10 palettes × 256 colours, little-endian, 15-bit (blue bits 0–4, red bits
  10–14) `[V]` (§2.11.e).
- 0x50 bytes of editor data (0xFF filler) `[D]`.
- A 256-bit ANIM bitmap at +0x1458 `[D]` — arithmetic confirms it:
  0x1458 + 32 = 0x1478, the measured payload size.
- Colour 0 becomes the transparent key: white, with real white moved to 0x7FFE
  `[V]` (§2.11.e).

Plane sizes are **not** bounded by the screen: measured widths 320–7,200 px and
heights 240–2,928 px. Heights 240 and 256 both occur (the 256-line ones are the
PS1 PAL layout leftovers `[S2]`).

Palettes load only from the HEADs whose file plane bit is in the section's third
loader argument `A`, each overwriting all ten global slots; a tile uses the slot
given by its own `TTAB` palette nibble; a sprite uses the slot in its `ANIM`
header — see §2.11.e `[V]`.

### 2.4 `TTAB`, `MAP`, `CELL` — the tile pipeline

Recovered by static analysis of the readers in `LOMAX.EXE` (§2.8) and validated
against all 9 retail world files with `lomax-modern probe-tiles` (2026-11-18).
This subsection closes Q20/Q21/Q22 and opened Q33 (the flip *pairing*, which no
measurement settles); Q33 was closed later by the copy-loop reading in §2.8
(FL2). Every count below is reproduced by that command.

- **`MAP` [V]**: `N` big-endian `u16` tile words, then `N` collision bytes,
  padded with 0–3 zero bytes to a multiple of 4. `N` is the plane's 16x16-cell
  count from the sibling `HEAD` (§2.3). The loader byte-swaps exactly the `2·N`
  word bytes in place (the preprocessor at VA `0x415430`) and keeps the `N`
  collision bytes at `map + 2·N`. Measured: **523,229 map words across 104
  planes, 1,476 distinct, max 1,475**. The earlier "3 bytes per cell,
  word+collision interleaved" reading is **retracted**: its `size − 3·cells`
  arithmetic still holds, but its byte order is wrong — under it 51,381 of
  523,229 words fall outside the plane's `TTAB` bank, against **0** for the
  split reading.
- **`MAP` word → `TTAB` record [V, Q20]**: the map word is a **direct index**
  into the plane's `TTAB` record array. Every one of the 523,229 map words
  resolves to an in-range record (0 out-of-bank, 104/104 planes). The tile
  count per plane is `TTAB` payload size ÷ 16 (the `TTAB` reader stores
  `size >> 4` at plane `+0x2C`).
- **`TTAB` [V]**: 16-byte records = eight big-endian `u16` words = four cells,
  each a `[index word, flag word]` pair. **37,561 records = 150,244 cells**
  across the 9 files (the earlier "75,122 records" was the same data read as
  8-byte records — 300,488 words ÷ 4 — a self-consistent but wrong framing).
  - *Index word*: a full 16-bit `CELL` index. 0/150,244 are out of bank;
    4,909 distinct (max 4,908). The blit resolves `CELL_base + index·64` with
    no mask (§2.8).
  - *Flag word*: bits 13–14 are the flip pair, bits 8–11 the palette index;
    bits 0–7/12/15 are never set (0/150,244).
- **`TTAB` flip bits [V, Q21]**: bits 13–14 of the flag word are the flip pair.
  Exactly three combinations occur across the 150,244 retail cells — `0x2000` on
  15,787, `0x4000` on 1,783, `0x6000` on 716, none on 131,958 — and every other
  high bit is zero. The tile-cache builder dispatches on `flags & 0x6000` into
  four distinct copy loops (§2.8). (The earlier "range" of 15,787–16,503 /
  1,783–2,499 came from two runs counting different units; the per-*flag-word*
  counts above are authoritative — Q27.)
  **`0x2000` = horizontal mirror, `0x4000` = vertical mirror, `0x6000` = both
  `[V, Q33]`**, applied to each 8x8 cell inside its own quadrant (quadrants are
  not swapped). Read from the strides of the copy loops in `0x4154B0` (§2.8). The
  decoder's pairing (`art.py`, `renderer.py`, `native/renderer.h`) was right; no
  rendering change follows.
- **Cell order inside a record [V, G1]**: the four cells assemble **column-major**
  — slot 0 top-left, slot 1 bottom-left, slot 2 top-right, slot 3 bottom-right.
  Measured by rendering a retail plane both ways: row-major produces visible
  vertical striping (cells from different columns meet), column-major is
  continuous art — palm fronds, stone platforms and foliage line up with no
  seams. `renderer.py`, `art.py`, `conformance.py` and `native/renderer.c` all
  use column-major; this closes G1, which had stood open since WP-3.
- **`TTAB` palette nibble [V]**: flag bits 8–11 select a palette (0–15). Retail
  data uses only 0–3: `1` on 124,118 cells, `0` on 21,116, `2` on 2,913, `3` on
  2,097 — consistent with the "palette 1 non-empty in 101/104 `HEAD`s"
  observation, and it narrows Q8: the palette *does* live in the tile word
  after all, in the flag word, not the index word.
- **`CELL` [V]**: whole 64-byte 8x8 palettised cells; 14,974 across the 9
  files, every payload a multiple of 64.
- **`BONUS.WLD` "index 256" [V, Q22]**: not a cell reference. The 1,644 words
  that decode to "index 256" under the 13-bit mask are the `BONUS` *flag* words
  `0x0100` (palette 1) — `0x0100 & 0x1FFF == 256`. The index words themselves
  are all in-bank. There is therefore **no out-of-bank cell index to reject or
  preserve**: a writer round-trips every word verbatim.
- **Collision byte [V for the classes, 2026-11-24]**: on the true collision run
  (the `N` bytes after the `N` words) the byte is `0x00` on **509,860 of 523,229
  cells (97.4 %)**, with 27 distinct values `[M]`. The earlier "third-byte
  bit-field" reading was retracted 2026-11-18 because its histogram was read off
  the interleaved bytes. The **top two bits are the class**: `11` = floor surface,
  `10` = wall/ceiling, and every one of the 27 retail values fits that schema `[M]`;
  the low bits are per class (§2.9.a–c). The engine's 0-vs-non-zero "solid from
  all sides" rule is a hypothesis superseded by §2.9.a; adopting the classes is
  FL7.

### 2.5 `GNMY` placements, and the `NMY` type table **[V]**

Recovered by static analysis of the readers in `LOMAX.EXE` — `NMY` at VA
`0x415199` / file offset `0x14599`, `GNMY` at VA `0x414d16` / file offset
`0x14116` — and validated against all 9 retail world files. Everything below is
little-endian (the readers use plain `mov` on these words; only the chunk-header
size and the `HEAD`/`WRLD` fields are byte-swapped big-endian).

**`NMY`** — a sequence of variable-length records:

```
u16 count0                    # name-field size in bytes; 0 ends the table
repeat (while count0 != 0):
  name                       # NUL-terminated, padded; reader skips (count0>>1)*2 bytes
  u16 W_A                    # flags word (high byte + two nibbles, used by GNMY)
  u16 W_B                    # number of animations for this type
  u16 gap1                   # 2 bytes, not read by the loader (0 in all retail data)
  W_B animations, each:
    u32 tag                  # 4-byte identifier, byte-swapped ASCII ("HANG"→"GNAH",
                             #   "JUMP"→"PMUJ", "GRAB"→"BARG", ...)
    u32 size                 # == 20 + 8·frame_count, not read by the loader
    u16 count2               # frame count
    9 × u16                  # animation parameters (width, height, offsets, ...)
    count2 × 8-byte frames   # each {u8, u8, u16, u16, u16}
  u16 count0                 # next record's name-field size (0 = end)
[2 trailing zero bytes]      # retail files pad the u16 terminator to a u32
```

The documented framing — "a list of `u16` size + NUL-terminated name" `[S2]` — is
**retracted**: the real records carry a *name plus a binary tail*, and the walk
consumes the whole chunk (records/animations counted below), not one record.

Measured record counts: **BONUS 30, ED 44, HAUNTED 74, MAIN 24, MAP 17,
MEDIEVAL 68, TITLE 22, VILLAGE 49, WEST 53** — each equals that world's maximum
`GNMY` type index **+ 1** (BONUS 29, WEST 52, HAUNTED 73) **[V]**, which is
exactly the "records == max type index + 1" falsifier named for Q23.

The 8-byte per-frame record (each `{u8, u8, u16, u16, u16}`) is an animation
keyframe: its **first byte is the referenced `ANIM` sprite slot, 1-based**
(`type_index = byte - 1`) **[V]** — across the 9 retail worlds' `NMY`
animations, 4,789 of 4,891 keyframes resolve to a same-world `ANIM` chunk
under that read (97.9 %; the rest are global-bank/absent bytes such as `169`,
since `MAIN.WLD`'s bank carries the `0x100` flag). Reading it 0-based lands
every clip on the neighbouring chunk — the off-by-one behind the wrong sprite
labels (§2.6.1). The other five bytes (`step`, a sub-frame selector, two signed
draw offsets and a flag word) are mapped in §2.6.1 (Q34). This is what lets
`lomax_modern.engine.level.load_player_sprite` find the player's standing
frame: `MAIN.WLD`'s `Hero` record, its `STA1` ("stand") animation, and that
clip's **whole-body layer** (sprite byte 27 → `type_index` 26, 44×47–49).

**`GNMY`** entries reference those records directly, one per placed object
(3,593 entries across 104 chunks). The loader walks them **structurally** — its
read pointer is bumped by fixed `add $0x2` steps, and the leading `u16` is read
only to test for the `0` list terminator — so the entry layout below is the
reader's own arithmetic, not a size-driven walk. On the retail data that `u16`
equals the entry's structural length on **3,593/3,593** entries, which is what
proves the variable-length part correct. All little-endian:

```
u16 size        # total entry length in bytes; 0 ends the list
u16 type        # zero-based index into the world's NMY table
u16 x           # pixel X
u16 y           # pixel Y
u16 flags       # bit 15 = extra u16 follows; bits 8-9 = a 2-bit subfield
K × u16         # per-animation parameters, K = (W_A >> 4) & 0xF
[u16 extra]     # present iff flags & 0x8000
```

The reader resolves the type with `type_table[bank | type_index]`, where `bank`
is `0x100` for `MAIN.WLD` and 0 for every other world (the loader ORs a
per-world "MAIN" flag into the index). So **a `GNMY` type index is the
zero-based position of the record in the `NMY` table** — not a name, a hash, or
an offset into a string blob. `K` is the high nibble of the type's `W_A` flags
word: the `NMY` reader stores `(W_A >> 4) & 0xF` at record slot `+0x18`, and
the `GNMY` reader loads that slot back as its param-loop count.

Per-field evidence grades:

| Field | Grade | What the reader does (VA `0x414D16`) |
|---|---|---|
| `size` | **[V]** | `0x414D21` `cmpw $0` — terminator test only; never used to advance |
| `type` | **[V]** | `0x414D2B` `or 0x100` (MAIN), then `type_table[type·4 + 0x498F78]` |
| `x` | **[V]** | `0x414D67` stored to object `+0xC` |
| `y` | **[V]** | `0x414D6F` stored to object `+0xE` |
| `flags` | **[V structure, H meaning]** | `0x414D7F` stored to `+0x10`; `and 0x300; shr 8` → `+0x12` (2-bit); `testb $0x80,0x11` gates the extra word |
| `params` | **[V structure, H meaning]** | `0x414DA2` copied to object `+0x1A…` (K values) |
| `extra` | **[V structure, H meaning]** | `0x414DBF` stored to object `+0x4` (dword) when bit 15 set |

The coordinates are **pixel** coordinates: 3,584/3,593 entries place
`(x // 16, y // 16)` inside their plane's cell bounds, against 2/3,593 for
cell units, 9/3,593 for 8-px units and 1,146/3,593 for swapped `x`/`y` — the
pixel reading wins by an order of magnitude **[V]**. On collision — read under
the corrected `MAP` layout (`N` big-endian tile words then `N` collision bytes,
the map→tile pass's revision of §2.4, where byte 0 is passable on 97.4 % of
cells) — 2,881/3,593 entries land on a passable cell, so placements skew
*toward* solid cells (≈7.6× enrichment) — consistent with entities anchored to
ground/platforms, but **not** the "walkable more than chance" signature the
demo plan assumed, so the coordinate→walkability claim stays **[H]**. Reproduce
with `lomax-modern gnmy <dir>`.

**Spawn/exit/collectable is resolved by the *consumer*, not this reader
([V], Q32 closed 2026-11-19).** The reader turns every entry into a *placement*
node (a linked-list element; struct below), and a later pass consumes them. The
three candidate fields resolve as follows:

* **The identity is the `NMY` record's *name*, not a flag.** The `NMY` reader
  (`0x415199`) looks up each record's name — its first four bytes, byte-swapped
  to ASCII — in an **89-entry name table at VA `0x464650`** and stores the
  matched index at record slot `+0x16` (`0xFFFF` when the name is not in the
  table). A spawn pass (`0x4126A0`) then dispatches that index through a
  **function-pointer table at VA `0x4647B8`** (89 handlers, one per type). The
  table's four-byte names are the game's object vocabulary; the retail level
  data uses longer names that match on the first four bytes — `Start`→`Star`
  (index 0), `Finish`→`Fini` (1), `Exit`→`Exit` (2), `Revive`→`Revi` (3),
  `Moneybag`→`Mone` (57). Measured across the 9 retail
  worlds: the **player start** is the type `Start` (present in all 9, ~once per
  plane), the **level/plane exit** is `Exit` (`Finish`/`Revive` are the
  sibling end-of-plane and checkpoint types), and the **collectable** is
  `Moneybag`. The earlier "0 types once-per-world" observation was a *world*-scoped
  heuristic; a plane-based level has a `Start`/`Exit`/`Finish` per *plane*, not
  per world.
* **The 2-bit flags subfield (bits 8–9) is a per-instance state seed, not an
  enum.** The spawn pass copies `(flags & 0x300) >> 8` into the live entity's
  `+0x62`, and the type handlers read and rewrite `+0x62` as a two-bit state
  machine (0–3) across their update loops (`Mone` reads/increments it on
  pickup, `Lock` resets it to 3, most handlers reset it to 3 at update entry).
* **The bit-15 extra word is an intra-plane object reference, not an enum.**
  After a plane's list is built, a post-pass (`0x414DB7`–`0x414E13`) rewrites
  the raw `+0x4` value by calling `0x4165F0(head, extra)`, which walks the
  plane's placement list `extra` steps (0-based) and returns the Nth node's
  pointer. A bit-15 placement therefore names *another placement in the same
  plane* (a switch→door, lock→key or teleporter→destination link); which types
  link to which stays `[H]` (per-type, needs a runtime probe or per-handler
  read).

**Placement and entity structs ([V] offsets).** A `GNMY` entry becomes a
*placement* node — `+0x0` next, `+0x4` extra (the resolved reference), `+0x8`
`NMY` record pointer, `+0xC`/`+0xE` x/y, `+0x10` flags, `+0x12` the 2-bit
field, `+0x16` plane index, `+0x1A…` the `K` params — and the spawn pass
(`0x4126A0`) turns it into a 0x120-byte *entity* keeping the record at `+0x0`,
a back-pointer to the placement at `+0x4`, x/y at `+0x3C`/`+0x40`,
`flags & 0xFF00` at `+0x58`, the plane at `+0x5E`, `(flags >> 10) & 7` at
`+0x60` and the 2-bit state at `+0x62`. The in-memory `NMY` record is `+0x0`
animation list, `+0x4` name, `+0x14` `W_A >> 8`, `+0x16` type index, `+0x18`
`K`, `+0x1A` `W_A & 0xF`, `+0x1C` the `0x100` MAIN bank bit.

**The marker overlay and the simulation consume this mapping.**
`engine.overlay_gnmy` draws the playfield's placements styled by their `NMY`
name: `Start`, `Exit` and `Moneybag` get distinct colours and sizes **[V]**,
and every other name is one grey "other type" bucket — the remaining 86 names'
handlers are unmapped, so no per-name glyph is invented for them. The engine's
*simulation* also consumes the mapping: `Level.spawn` / `Level.collectables` /
`Level.exits` resolve the same placements by name (Q32) and `new_game_state`
turns them into the live spawn, exit and collectables, falling back to the
first passable cell when a plane has no `Start` placement.

### 2.6 `ANIM` / sprites **[V]**

Recovered from the reader at VA `0x414A82` / file offset `0x13E82`, validated on
**566/566** chunks. Little-endian; a 12-byte header then `n` frames:

```
u16 a              # copied verbatim by the reader
u16 b              # copied verbatim by the reader
u16 n              # frame count
u16 flags          # bit 15 = packed (4-bit) pixels; low 15 bits = the sprite's palette slot [V, §2.11.e]
u16 type_index     # animation slot (reader stores the frame array at slot index+1)
u16 pad            # skipped by the reader
n × frame:
   i16 width
   i16 height
   u16 d
   u16 e
   pixel data      # round4(w·h) bytes, or round4((w·h)>>1) when packed
```

The packed flag halves the storage (two 4-bit pixels per byte) and is set on
**340** of the 566 chunks; the remaining **226** are 8-bit. Measured frame
geometry: widths 2–220 px, heights 2–241 px, 1–46 frames per chunk, type indices
0–147.

**Pixel decode** (recovered from the sprite decompressor at VA `0x415E30`,
the loop at `0x415F18` that expands a frame into an 8-bit index buffer):

* **raw** (8-bit) — one palette index per byte, row-major (`mov al,[esi]` /
  `mov [ebx],al` at `0x415F65`).
* **packed** (4-bit) — two pixels per byte, **low nibble first** then high
  nibble: `and al,0xf` stores pixel 0, `shr al,4` stores pixel 1
  (`0x415F18`–`0x415F2C`), `width>>1` bytes per row. An odd `width` drops the
  trailing pixel of each row (the reader halves `width` per row), so it is
  transparent (index 0).

Index 0 is the transparent key (the same rule the tile blit uses); the caller
applies a `HEAD` palette slot to the indices. `lomax-modern` decodes this with
`lomax_modern.anim_nmy.decode_anim_pixels`, and the player's standing frame is
the whole-body layer of `MAIN.WLD`'s `Hero` → `STA1` animation (sprite byte 27
→ `type_index` 26, 44×47–49 — see §2.6.1 for the 1-based byte).

The documented "`SpriteFrame` is 0x38 bytes" `[S2]` is **not the on-disk unit** —
it is the in-memory stride the loader allocates per frame (`0x38` bytes in RAM);
the on-disk framing is the one above, and no chunk is an array of `0x38`-byte
records (re-measured: 0/566 chunk sizes are multiples of 0x38).

### 2.6.1 The `NMY` keyframe record, and the `Hero.WALK` clip (2026-11-20)

The 8-byte keyframe (`{u8, u8, u16, u16, u16}`) is resolved against the retail
install:

```
u8 sprite   # ANIM sprite slot, 1-based: type_index = sprite - 1   [V]
u8 step     # 1-based frame of THIS keyframe's own sprite (step-1); not a
            # pose index; step 0 = not blitted, an attachment point  [V, §2.6.2]
i16 dx      # layer left edge relative to the actor origin x        [V, §2.6.2]
i16 dy      # layer top edge relative to the actor origin y, y DOWN [V, §2.6.2]
u16 flags   # 0x80 = last keyframe of a pose; 0x18 = per-layer mirror
            # (XOR with the actor's); 0x07 = layer / callback slot   [V, §2.6.2]
```

*Updated by §2.6.2 (AN1, 2026-11-23).* The previous block called `step` a
"stride pose index", `dy` "y-up" and the `0x80` bit "unresolved"; those three
readings are **retracted** — the blit at `0x40C270` settles each (§2.6.2 c/d).

**Chunk ↔ clip mapping `[V]`.** A keyframe's first byte is **1-based**: it is
the slot the `ANIM` reader stored the chunk in, `type_index + 1`. The reader
bumps the index (`inc edi` at VA `0x414A9A`) before storing the chunk's frame
array at `sprite_table[bank | index]` (`0x414B52`/`0x414B54`), and the frame
resolver reads a keyframe's raw byte into that same table with **no** offset
before its NULL check (VA `0x4163E4`–`0x4163FC`; sprite byte 0 and step 0 both
return NULL, `0x4163CB`/`0x4163D3`). So `sprite byte S` selects
`type_index S - 1`, and byte 0 is the "no sprite" sentinel.

Measured across all 9 retail worlds (4,891 keyframes): **4,789 resolve
(97.9 %)** under that read, and **0 `ANIM` chunks are unreferenced** in every
world — each world's bank is exactly the set of chunks its own clips point at.
`MAIN.WLD`'s **148** is the number of *sprite images* (`ANIM` chunks,
`type_index` 0–147); the **142** an earlier card compared it against is the
number of *clips* (the sum of every `NMY` record's `W_B`) — different units, not
a six-orphan gap. 160 distinct sprite bytes occur; 13 do not resolve in any
world's bank —
`0, 106, 169, 222, 236, 240, 242, 244, 247, 248, 249, 254, 255` (byte 0 × 9
keyframes) — and are kept as explicit gaps. Reading the byte 0-based shifts
**every** clip onto its *neighbouring* chunk, which is why `WALK` looked like a
18×23/16×17 pair and the maintainer's six state labels were all wrong: the
0-based read gave `RUN` the 54×57 art that is really `SPIN`'s. `169` occurs in
`WALK`/`RUN`/`BRAK`/`SPIN`/… and `Krug.CLAY`. **Retracted** (§2.6.2 d): the
earlier reading "the hero's shared contact pose, its pixels likely embedded in
`LOMAX.EXE`". Every one of the 12 non-zero unresolved bytes sits only on a
`step 0` keyframe, which the blit never draws — it calls an actor callback at
that point — so `169` is an attachment-point marker, not a missing sprite.

**Pose structure `[V]` (step grouping and paint order); the `0x80` bit's
meaning — settled in §2.6.2 d.** `Hero.WALK` is **10 stride poses × 2 sprite layers**, not 22
independent frames. Grouping the 22 keyframes by their second byte (`step`)
gives exactly two keyframes per `step` 1..10 — a **base** layer (sprite byte
33 → `type_index` 32, 36–42 × 44–48, the whole character) and a smaller
**overlay** layer (sprite byte 34 → `type_index` 33, 18–26 × 17–24) — plus two
`step 0` contact keyframes (sprite byte 169). `type_index` 32 has exactly 10
frames and 33's first 10 frames are used, so `step - 1` selects the matching
frame of each layer: the two keyframes sharing a `step` are one composite pose,
not two separate frames. The compositor paints the **base first, then the
overlay** on top. `flags 0x80` sits on the **base** keyframe in 9/10 steps
(step 6's base keyframe 12 is `0x00`). *Settled by §2.6.2 d `[V]`:* `0x80`
ends a pose — a pose is the run of keyframes up to and including the next
`0x80` (step 6's pose ends on the `step 0` marker after the base, flagged
`0x82`) — and the paint order base-first/overlay-on-top is now shown by the
renderer's list order, not inferred from layer size. Grouping by `step` happens
to agree with the `0x80` grouping in `WALK`; it does not in general (`STA1`:
30 poses over 7 distinct steps).

**Timing.** *Retracted (§2.6.2 d):* "none of the animation's 9 `u16` params
carry a per-frame hold". The first of them is the clip's **rate** in `/256`
poses per tick (64 = 4 ticks per pose), and the selector overrides it for
`WALK` (`|vx| / 0x700`, 3.5 ticks per pose at 2.0 px/tick) and `RUN`
(`|vx| >> 11`). The engine still advances one pose every **three** 60 Hz ticks
(`engine.state.MOVE_ANIM_TICKS_PER_POSE = 3`), a rate chosen by eye `[H]`; the
previous wiring advanced one pose per tick and stuttered by construction. Q36.

**The moving player draws `RUN`, one whole-body sprite per step `[V]` structure,
`[H]` layer choice.** `Hero.RUN` is 26 keyframes over **12 steps**: per step a
**whole-body** layer (sprite byte **23** → `type_index` 22, 48–62 × 34–43 across
the 12 frames: one image of head, torso, arms and legs) plus a smaller companion
(sprite byte **24** → `type_index` 23, 26×13–34×14). Measured on the retail install at the recorded
`(dx, -dy)`, the companion's opaque pixels land **on** the body layer's pixels
**39–97 %** of the time (WALK's pair: 65–100 %) — it is a genuine overlay on the
character, not a detached fragment. *Those two ranges were taken under the
`(dx, −dy)` placement that §2.6.2 c retracts; under the verified placement
(top = `+dy`) the same measure is `RUN` 21–65 %, `WALK` 52–66 %
(`an1_audit.py overlap`, [`research/08`](research/08-player-animation-selector.md)):
the overlay still overlaps the body but partly extends beyond it.* The 0-based read made it look detached
(0–8 %) because it paired each clip's overlay with its *neighbour's* body;
`docs/file-formats.md` §2.6.1's `RUN`/`SPIN` swap is the same mistake. The
engine's moving player still blits the whole-body layer alone
(`anim_clip.resolve_body_poses`, chosen by content bounding box, not by a
hard-coded sprite id) because that renders a complete figure on its own; what
the overlay depicts is **answered, §2.28.c: the helmet and plume, drawn only while the helmet is worn** (**Q37**). The `anim-clip` strips composite both
layers (`anim_clip.resolve_poses`), and they too render one coherent character
per pose. **Which clip the original draws while moving is settled `[V]`
(§2.6.2 a, Q38):** `cmp esi, 0x20000` / `jg` at VA `0x411F79` with `esi = |vx|`
draws `WALK` for `0 < |vx| ≤ 2.0` and `RUN` only above 2.0 — so at the
terrain-0 walking speed of exactly 2.0 px/tick the original draws **`WALK`**,
and the engine's `RUN` for every `vx ≠ 0` is a divergence to correct, not the
original's rule. The `dx`/`dy` placement below is likewise settled in §2.6.2 c
(Q39).

**Frame selector when a clip has more steps than its chunk has frames —
retracted (§2.6.2 d).** This paragraph claimed that **45 of 691** retail clips
declare a step beyond one of their layers' frame counts (`Hero.STA2`: 10 steps
over `type_index` 27's 7 frames), and the engine wraps modulo the frame count
(`anim_clip.frame_for_step`) as a chosen convention `[H]`. The count came from
treating `step` as a pose index shared by all layers. In the original each
keyframe's `step` selects a frame of **its own** sprite, and **0 of 4,788**
drawn keyframes in the nine worlds exceed their own sprite's frame count, so
the wrap never fires on retail data and no wrap/clamp rule exists to recover.
`step == 0` is not drawn: the resolver returns NULL (VA `0x4163D3`) and the blit
treats such a keyframe as an attachment point (§2.6.2 d).

**Alignment — the placement is retracted and replaced (§2.6.2 c, Q39).** *The
pre-AN3 text below is kept as the record of the retracted `(dx, -dy)` reading —
the `neg ecx` at `0x415FF9` writes a top-down GDI DIB height, not a y-up axis,
and the actor blit (`0x40C270`) places a layer's top-left at
`origin + (dx, dy)` with y down. Its prose about where the engine drew a pose
describes the engine before AN3; **its composite measurements were re-taken for
AN3 under the verified placement** — 10 `WALK` poses on one 40×59 canvas, 5/10
poses strictly one component at 4-connectivity (steps 1, 2, 5, 6, 7) and 10/10
at 8-connectivity. AN3 now places each pose at origin + (`dx`, `dy`), y down and
mirrors about the origin column, so the offset-placed `RUN` head moves 8 px.*
Pre-AN3 text, measurements re-taken:
`dx`/`dy` are signed offsets with
the game's **y-up** axis — the sprite decompressor at VA `0x415E30` negates the
frame height before storing it (`neg ecx` at `0x415FF9`), so a layer is drawn at
screen position `(dx, -dy)`, which is what puts the head *above* the body. Each
pose composites its layers at those offsets into one canvas (the clip's union
content bounding box, so every pose shares a canvas and there is no per-pose
jitter); `anim_clip.resolve_poses` does this, painting the base first and the
overlay on top. Measured at this head on the retail install with
`anim_clip.resolve_poses(world, record_name="Hero", clip_tag="WALK")` over
`MAIN.WLD` (10 poses on one 40×59 canvas): at **4-connectivity 5/10 poses are
strictly one component** (steps 1, 2,
5, 6, 7); the other five carry one isolated 1-px pixel each (step 10 carries two).
At **8-connectivity 10/10 poses are one component**. The honest claim is "one
figure per pose at 8-connectivity, with a stray 1-px pixel in four poses and two
in one at 4-connectivity" — not "8/10 poses", which also named the wrong steps.
The exact anchor — which point on the collision box the offsets are relative
to — is not confirmed here, so the pre-AN3 engine anchored the composite like
the standing sprite: bottom at the collision-box bottom, horizontally centred,
mirrored by the player's facing direction. Anchor and facing convention were
graded `[H]`. *(§2.6.2 c: the
original's origin is the actor's integer position `0x59F23C`/`0x59F240`, the
standing body's bottom row sits exactly on it, and mirroring reflects about
the origin column, `x ↦ −x`; only the engine-to-original position mapping is
still open.)* Because
`engine.render_tiles` draws each `RUN` pose's whole-body layer and **discards
that pose's `dx`/`dy`**, the bottom-anchored blit moved the top of the sprite —
the head — from pose to pose: the twelve body layers are 34–43 px tall
(measured), so one fixed bottom anchor put their tops up to **9 px** apart. That
was an artefact of the chosen anchor, not a claim about the original's
registration. The `ANIM` frame's
`d`/`e` words (carried verbatim as `field_d`/`field_e`) look like per-frame
registration offsets but their sign and role are unresolved (Q35); the actor
blit does not read them (§2.6.2 c).

**Sprite palette slot `[V]` (§2.11.e).** The `ANIM` header's `flags & 0x7FFF`
is the slot the sprite is converted through. The hero's chunks (`MAIN.WLD` ANIM
26 and 32) carry 0 [M], which is why slot 0 shows the hero's true colours (red
plume 13-15, orange face 1-5, green tunic 16-19, blue helmet/pants 20-23), where
slot 1 maps indices 16-31 to an all-green ramp — the "green hero" defect the
tile slot produced before the split.

**The slot is per `ANIM` chunk, not a global sprite setting** [M]: across all
566 `ANIM` chunks of the 9 worlds the field is 0–9, always one of the ten
slots. In `MAIN.WLD` 95 of 148 chunks carry 0 and the others 1 (1 chunk), 2
(1), 3 (1), 6 (16), 7 (11), 8 (8), 9 (15); in `MEDIEVAL` 0 (10), 1 (19), 4 (4),
5 (12), 6 (27), 7 (11), 8 (2), 9 (1). The earlier reading — that sampling
`Items` (type 35), `Trapdoor` (40), `Explosions` (101) and `Cset` (143) by eye
showed a global setting — is retracted. Reproduce: `env PYTHONPATH=src python3
anim_fields.py "$LOMAX_GAME_DIR" MAIN MEDIEVAL BONUS ED HAUNTED MAP TITLE
VILLAGE WEST` (scratch script, histogram of the field per world).

The engine: `art.SPRITE_PALETTE_SLOT` (0) is the hero's slot and the fallback
(`anim_clip.pose_rgba_frames`, the `anim-clip` CLI), while tiles stay on
`art.DEFAULT_PALETTE_SLOT` (1). **Placed and entity sprites follow the header
field `[V]`** (FIX-F): every placed layer (`PlacedSprite.palette_slot`), every
`PAD` pose layer, the pot (`Krug` `CLAY`), the fallen bag (`Moneybag` `JUMP`)
and the coin (`Items` `COIN`) are blitted through their own `ANIM` chunk's
`flags & 0x7FFF` (≥ 10 → slot 0), like the critters and `Lorock` `STAR`.
Measured slots [M]: `VILLAGE` `Jumppad` `PAD` 6, `Rope` `ROPE` 6, `Moneybag`
`HANG` 6 and `JUMP` 6; `MAIN` `Krug` `CLAY`/`LID`/`BOOM`/`ROCK` 6, `Items`
`COIN` 0, `Items` `STAR` 9, `Items` `UP` 7. Still drawn through slot 0: the hero
(correct, slot 0), the `Henchlemming` and helmet clips, the `Lorock` hat/wizard
clips, `Trapdoor`, `PUFF`, the banner, the `Cset` font and the HUD — their
slots are not measured here (follow-up). Which HEAD's palette set colours the `MAIN`-bank sprites is Q53. `Cset`
(`CSET`/`PINK`/`BLUE`/`GREE`/`RED`) is the candidate for the player's colour
*swap*, not the default selection [H].

`lomax-modern anim-clip <install> --world MAIN --name WALK --out DIR` renders
the clip's **10 composited poses** as PNGs plus a strip and a GIF, each a whole
walking character. The two contact keyframes (sprite 169) are reported as
unresolved and dropped, not half-drawn.

### 2.6.2 Clip → selector → VA: how the original picks, times and places a pose (2026-11-23, AN1)

Read-only `objdump -d -M intel` pass over `LOMAX.EXE` (no execution), plus
measurements over the retail `NMY` data with the audit script in
[`research/08-player-animation-selector.md`](research/08-player-animation-selector.md),
which also gives the command behind every number below. Grades: **[V]** the
instruction at the cited VA was read and carries the claim; **[M]** measured
over retail data with that script; **[H]** a hypothesis — usually the *meaning*
of a state bit whose test is located but whose setter is not traced. This
section **supersedes** the parts of §2.6.1 marked *retracted* there.

**The actor animation state [V].** The player is the actor struct at
`0x59F200` (its position/velocity fields are §2.9's `0x59F23C`…`0x59F250`). Four
routines run every clip, for the player and for every other actor:

| Routine | VA | What it does |
|---|---|---|
| set clip | `0x416140` | finds the tag in the actor's record's clip list; stores the clip at `actor+0x08`, its keyframe count at `+0x66`, its **pose count** at `+0x64`, its **rate** at `+0x68`; zeroes the position `+0x6A`, the resolved pose `+0x6C` and the keyframe index `+0x6E`; clears the hold-last bit 0 of `actor+0x58` (`0x416180`) |
| set clip if different | `0x416110` | returns 0 without touching the state if `actor+0x08` already holds that tag, else calls `0x416140` and returns 1 — so re-selecting the playing clip every tick does **not** restart it |
| advance | `0x4161B0` | `+0x6A += +0x68` (a 16-bit **8.8** position: the high byte `+0x6B` is the pose index); on reaching the pose count it **holds the last pose** if `actor+0x58` bit 0 is set, else **wraps** (subtract the count; add it when the byte has gone negative — a clip played backwards); returns 1 when it wrapped/ended |
| pose → keyframe | `0x416210` | walks the keyframe list counting keyframes whose flag word has bit `0x80`, so pose *n* starts after the *n*-th `0x80`; stores the index at `+0x6E` |

**The clip header [V].** The `NMY` reader (`0x415199`, the clip loop at
`0x41524C`–`0x4152D6`) copies the clip's nine `u16` fields after the keyframe
count to `clip+0x0C`…`clip+0x1E`; the first of them (`clip+0x0C`) is the rate
the set-clip routine loads. The pose count (`clip+0x0A`) is computed, not read:
`0x4160E0` counts the keyframes whose flag word has bit `0x80` (`0x415322`).

**The per-tick order [V].** The game loop calls the player routine
(`0x40FB70`) once per logic tick from the catch-up loop at `0x404C5B`–`0x404C9F`
(at most 5 ticks per rendered frame, `0x404C1F`); the tick is §2.9's 60 Hz
timer. Inside `0x40FB70` the advance runs first (`0x40FC91`; its result — "the
clip wrapped" — is the flag the selector reads) and the clip selector runs
afterwards (`0x411480`–`0x412004`).

#### a. The player's clip selector — every `Hero` clip (Q38)

`|vx|` below is `esi`, the absolute value of the velocity `0x59F24C`
(`0x411454`–`0x411467`) **[V]**; `vy` is `0x59F250`; *state* is the bit field
`0x49C4C4`. The selector is a priority chain: the first matching row wins.
Rows 1–8 are tested before the airborne/grounded split. "set" = `0x416110`
(no restart if already playing), "**force**" = `0x416140` (always restarts).
Rates are `/256` poses per tick: 64 = one pose every 4 ticks.

| # | Clip | Selected when | VA (selector) | Grade | Rate (default, `[M]`) / override |
|---:|---|---|---|---|---|
| 1 | `JPAD` | global `0x52C568` ≠ 0 **and** state `0x400` (with `0x52C568` ≠ 0 and `0x400` clear nothing is selected) | `0x411497` | [V] test; meaning of both [H] | 186 |
| 2 | `WAHL` | state `0x80` | `0x4114B2` | [V] (the weapon wheel is open, §2.14.f) | 47 |
| 3 | `HEL8` / `HEL5` / `HEL0` | state `0x8000` with `0x10000`: `HEL8` if state `0x1` else `HEL5`; without `0x10000`: `HEL0` (one-shot) | `0x4114E2` / `0x4114F9` / `0x411529` | [V] test; "helicopter" [H] | 64 |
| 4 | `THR2` / `THR3` / `THR1` | state `0x100`: `THR2` if state `0x4`, `THR3` if `0x1000`, else `THR1`; one-shot | `0x4115C1` / `0x4115D2` / `0x4115D9` | [V] (the helmet throw, §2.14.d) | 91 / 64 / 96 |
| 5 | `BUI1` | state `0x80000`; one-shot, clears the bit when it ends | `0x41162D` | [V] | 64 |
| 6 | `DROW` | state `0x200` | `0x41165B` | [V] test; "drown" [H] | 78 |
| 7 | `SPIN` | `0x59F164` ≠ 0 or `0x498F70` ≠ 0 | `0x411FD0` | [V] | **override 128** (`0x411FDF`) |
| 8 | *(air or ground split)* | state bit `0x1` set → air branch (rows 9–21); clear → ground branch (rows 22–37) | `0x4116E8` | [V] test; "`0x1` = airborne" [V] by its setters: the jump launch `0x410626`, the walk-off-a-ledge path `0x410F3A`; cleared on touchdown `0x410E19` | — |
| 9 | `OHNO` (or keep `PLOP`) | air, `0x59C708` ≠ 0 (dying); set, not one-shot, so it loops until the hero is hidden 49 ticks after the hit (§2.22.b); the `PLOP` branch never runs on the hero (§2.22.b) | `0x411727` | [V] | 76 |
| 10 | `OUCH` | air, `0x59E938` > 0; one-shot | `0x411747` | [V] test; "hurt" [H] | 34 |
| 11 | `HELI` | air, state `0x20000` | `0x411777` | [V] | 68 |
| 12 | `DROW` | air, state `0x800000` | `0x41179A` | [V] | 78 |
| 13 | `CLIM` / `CLI2` / `CLI3` / `CLI4` | air, state `0x1000` (sub-states `0x2000`/`0x4000`) | `0x411811`–`0x411927` | [V] test; "climb" [H] | `CLIM` override ±128 (`0x411820`, `0x4118C3`) |
| 14 | **`JMP1`** | air, state bit **`0x2`** (straight jump), jump lockout `0x59E764` ≠ 0 | `0x411955` | **[V]** | 64 — time-driven while the lockout runs; **rate 0** once it reaches 0 (`0x411975`) |
| 15 | `JPAD` | air, state `0x2`, state `0x400` and `vy` < 0 | `0x411996` | [V] | 186 |
| 16 | `DROW` | air, state `0x2`, state `0x400000` | `0x4119B9` | [V] | 78 |
| 17 | `HELI` | air, state `0x2`, a held-input / counter / `vy` > 0 condition (`0x4119D0`–`0x411A06`) | `0x411A08` | [V] test; meaning [H] | 68 |
| 18 | **`FLO1`** | air, state `0x2`, **`vy` ≥ 2.5** px/tick (`cmp vy, 0x28000; jl` at `0x411A33`) | `0x411A3A` | **[V]** | 64 |
| 19 | **`JMP1`** | air, state `0x2`, otherwise — pose taken **from `vy`** (§c) | `0x411A51` | **[V]** | pose forced, then `0x416210` (`0x411AC1`) |
| 20 | **`JMP2`** | air, state bit `0x2` **clear** (moving jump): the same chain as 14–19 with `JMP2` / `FLO2` (`0x411AD8`, `0x411B19`, `0x411B3C`, `0x411B8B`, `0x411BBD`, `0x411BD4`) | `0x411AD8` / `0x411BD4` | **[V]** | as 14 / 19 |
| 21 | **`FLO2`** | air, `0x2` clear, `vy` ≥ 2.5 | `0x411BBD` | **[V]** | 68 |
| 22 | `TUMB` | ground, state `0x8` | `0x411C5A` | [V] test; meaning [H] | 64 |
| 23 | `DUCK` | ground, state `0x4`; one-shot (holds its last pose) | `0x411C7A` | [V] test; state `0x4` is set at `0x410A89` together with a facing update from the left/right input bits. **Engine rule [M]/[H]:** this engine selects `DUCK` while grounded and Down is held, one-shot from pose 0 at rate 65, holding its last pose (`engine/state.py`, `_update_duck`); the original sets state `0x4` whenever Down is held, grounded, not tumbling/throwing and the floor kind is not 2 (`0x410A47`–`0x410A8C`, FL39 §2.26.c) and does **not** zero `vx` (the left/right keys are ignored and `vx` decays at the no-key rate); the engine's instant stop is [H] and wrong | 65 |
| 24 | `DIG1` | ground, state `0x1000000`; clears the bit when it ends | `0x411CD1` | [V] | 73 |
| 25 | `PUSH` | ground, `0x59F1FC` ≠ 0 (an object pointer) and not state `0x200000` | `0x411CFD` | [V] test; "pushing" [H] | 64 |
| 26 | **`LND1`** | ground, landing counter `0x59F1CC` ≠ 0 (decremented here, `0x411D37`); cancelled by a left/right input (`test 0x464435, 0xA0` at `0x411D50`) | `0x411D3E` | **[V]** | 64 |
| 27 | `EDGE` | ground, `\|vx\|` = 0, the ledge probe `0x413940` true, not yet teetered (`0x46ABB4`) | `0x411DAB` | [V] test; the `EDGE` selection and its caller `0x411D85` [V] (§2.33; Q81) | 68 |
| 28 | `DIZZ` | ground, `\|vx\|` = 0, `0x4770B0` ≠ 0 (decremented per loop) | `0x411DFA` | [V] | 76 |
| 29 | `WAHL` | ground, `\|vx\|` = 0, `0x52C56C` ≤ 0 | `0x411E46` | [V] test; meaning [H] | 47 |
| 30 | **`STA1`** (frozen) | ground, `\|vx\|` = 0, idle counter `0x46ABBC` < threshold `0x52C584`: **force** `STA1` with **rate 0** (pose 0 held), counter reset, new threshold `30 + (rand & 63)` ticks (`0x411EE7`–`0x411F11`). **Engine rule [M]/[H]:** `engine/state.py` `_update_idle` holds `STA1` pose 0 for 100 ticks at level start; the counter's increment site and the reset to 0 on leaving the idle branch are [H], and the reset/new threshold fires on (re-)entry of the frozen state, not every tick [H] | `0x411EE7` | **[V]** | **override 0** |
| 31 | **`STA2`** or **`STA1`** (played) | ground, idle counter **=** threshold: **force** `STA2` or `STA1` at the clip's own rate, chosen by bit 0 of `0x43AAD0()` (`0x411E7C`–`0x411E9C`); when it wraps the threshold becomes 10,000 so row 30 re-freezes `STA1` next tick. **Engine rule [M]/[H]:** `engine/state.py` `_update_idle` plays exactly one clip from pose 0 at rate 68/64 (`STA2`/`STA1`, 10/7 poses [M]); bit 0 set means `STA2` [H] | `0x411E85` / `0x411E9C` | **[V]** (that `0x43AAD0` is a random-number routine is [H]) | 68 / 64 |
| 32 | `RU45` | ground, `\|vx\|` ≠ 0, `0x52C574` = 2 | `0x411F25` | [V] test; "slope" [H] | **override `\|vx\|` / 0x900** (`0x411F37`) |
| 33 | `BRAK` | ground, `\|vx\|` ≠ 0, the brake flag: the input opposite the facing (`0x8000` while not mirrored, `0x2000` while mirrored) with `vx` ≠ 0 (`0x41038A`, `0x41043B`) | `0x411F54` | [V] | 93 |
| 34 | **`WALK`** | ground, `\|vx\|` ≠ 0, **`\|vx\|` ≤ 2.0** — `cmp esi, 0x20000` / **`jg`** to `RUN` | **`0x411F79`** | **[V]** | **override `\|vx\|` / 0x700** (`0x411F93`) — 73 at 2.0 px/tick |
| 35 | **`RUN`** | ground, `\|vx\|` **> 2.0** | `0x411FA8` | **[V]** | **override `\|vx\|` >> 11** (`0x411FBA`–`0x411FC5`) — 80 at 2.5 px/tick |
| 36 | `IN` / `OUT` | not in this selector: set (`0x416110`) on the player by the door/transfer code (`0x41DA89`/`0x41DB57`, also `0x432DE9`/`0x432EB7`, `0x433486`/`0x433554`) | — | [V] call site; "door" [H] | 64 |
| 37 | `HEL1` / `HEL4` | not in this selector: forced on the player, one-shot (`0x42F13C` / `0x42F208`) | — | [V] call site | 64 |

**Not drawn on the player [V call site, H owner].** `PLOP` (`0x422054`,
`0x42FFD0`), `HEL2`/`HEL6` (`0x42ED51`, `0x42ECD5`), `PLO2` (`0x428703`),
`BUI2` (`0x4285AD`) and `BOOM` (`0x41B084`, `0x41FC98`, …) are set on another
actor (`esi`/`edi`/`eax`, not `0x59F200`) — a separate splash/rotor/debris actor
that uses the `Hero` record is the likely reading [H]; for `PLOP` at `0x42FFD0` it is
[V]: the death burst's child entity (§2.22.c). `HEL3` (`0x42F18C`) and
`HEL7` (`0x42EE48`) are pushed as immediates whose consumer was not traced [H].
All 47 `Hero` tags are accounted for: 39 in the table's rows, 8 here.

**Q38 settled [V].** The comparison is `cmp esi, 0x20000` followed by **`jg`**
(signed `>`) at `0x411F79`, and `esi` is `|vx|` — not the max-speed global
`0x49C4B4`. So `WALK` is drawn for `0 < |vx| ≤ 2.0` and `RUN` only for
`|vx| > 2.0`. At the terrain-0 maximum of **exactly 2.0** (§2.9) the ordinary
walk draws **`WALK`**, at 3.5 ticks per pose (rate `0x20000 / 0x700 = 73`); `RUN`
needs a speed above 2.0, and the only one recorded in §2.9 is terrain 1's
directional 2.5 (`0x426DEC`–`0x426E26`) — whether anything else exceeds 2.0 is
not traced. The `engine/level.py` comment that said "below 2.0" (corrected by AN3)
and PR #64's "moving = `RUN`" are therefore both the exception, not the
original's rule; **AN3b made the engine follow it** — every grounded-moving tick
at the engine's only ground speed (2.0) draws `WALK`, so
`slice --world VILLAGE --frames 120` prints `clips: STA1 61, WALK 59` with no
`RUN`.

#### b. Jumps, landing and falling

* **Which jump is which [V].** The jump launch (`0x4106DE`–`0x41070B`) tests
  `vx`: moving → lockout `0x59E764` = **5** and state bit `0x2` **cleared**
  (`0x4106F5`); standing → lockout **10** and bit `0x2` **set** (`0x410708`).
  The selector draws **`JMP1` for bit `0x2`** and **`JMP2` without it** (rows
  14–21). So **`JMP1` is the straight-up jump and `JMP2` the moving jump** — the
  reverse of the plan's `[H]` "moving-vs-straight ⇒ `JMP1`/`JMP2` in that
  order". The other −4.0 launch sites (`0x41083C`, `0x4108B7`, `0x410929`,
  `0x4109D1`) clear bit `0x2` (`JMP2`); `0x412E72` sets it (`JMP1`).
* **Falling without a jump [V path, H coverage].** Walking off a ledge sets
  the airborne bit at `0x410F3A` without touching bit `0x2`, and touchdown
  (`0x410E19`) does not clear it either — so such a fall draws the clip of the
  *last* jump kind. Every writer of bit `0x2` was not enumerated. Its value at
  **level load** is now traced (§2.10.c, FL1): a fresh entry sets it — the
  straight kind **[V]**. The engine still keeps it in one constant,
  `JUMP_STRAIGHT_AT_LEVEL_START = False` — bit clear, the moving kind, which
  plan 47's FL8 is to change — and with it the 120-tick `VILLAGE` slice's spawn fall draws `JMP2`
  on ticks 0–5 and `FLO2` on ticks 6–17, whose landing at tick 18 arms no
  `LND1` (measured; plan §1.3 AC1).
* **`FLO1` / `FLO2` are the fast-fall clips, not a slow float [V].** They are
  selected when `vy` ≥ 2.5 px/tick downward (rows 18/21), on the same bit `0x2`
  split. The 0.125 held-down fall of §2.9 is a different mechanic; this
  corrects the plan's "float / slow fall" naming guess. The threshold lies below
  the +4.0 touchdown speed of a symmetric −4.0 jump under §2.9's gravity, so an
  ordinary jump is expected to end in `FLO*` for its last few ticks
  [derived from §2.9's constants, not run].
* **The landing [V].** Touchdown (`0x410E96`–`0x410EBF`) sets the landing counter
  `0x59F1CC` to **10** only when bit `0x2` is set (a straight jump) and the
  current clip is not `SPIN` and state `0x100` is clear; otherwise 0. The
  ground branch then draws `LND1` (one pose) while the counter is non-zero
  (row 26), so **`LND1` is shown for 10 ticks after a straight jump, never after
  a moving jump**, and a left/right input cuts it short. The engine follows
  that order (`engine/state.py`, `_update_air_and_landing`): the counter is
  decremented and `LND1` selected first, and only then does a left/right input
  zero the counter (`0x411D50`) — so held left/right draws **exactly one** tick
  and an input first pressed on the *k*-th `LND1` tick draws *k* (both covered
  by `tests/unit/test_air_states.py`). Measured: `slice --world VILLAGE
  --frames 120` prints `clips: STA1 49, WALK 8, LND1 1, JMP1 24, JMP2 23,
  FLO2 15`; the single `LND1` tick is the tick-79 landing after the straight
  jump at tick 65, with right held **[M — measured in this engine, not in the
  original]**. Which frame the arm at `0x410EB4` shares with this block, and
  that no earlier selector branch bypasses `0x411D2D` on that tick, remain
  untraced **[H]**.

#### c. Placement: the sign and origin of `dx`/`dy` (Q39)

The actor blit is `0x40C270`; its per-keyframe loop is `0x40C600`–`0x40CE6A`.
For each keyframe of the current pose it reads the frame at
`table[bank | sprite] + 0x10 + 0x38·step` (`0x40C63C`–`0x40C671`; the `ANIM`
reader lays frame *i* at `+0x48 + 0x38·i`, `0x414AE1`–`0x414B64`, so `step` *S*
is frame *S − 1*, confirming §2.6.1's 1-based step **[V]**), then:

* **Origin [V].** The actor's integer position: `actor+0x3C` (x) and
  `actor+0x40` (y) — for the player `0x59F23C` / `0x59F240`.
* **Sign [V].** The layer's **top-left** is at `origin + (dx, dy)` with screen
  **y pointing down** — **top = `+dy`**, not `(dx, −dy)`. The vertical clip at
  `0x40C6F0`–`0x40C71E` computes the layer's bottom row as
  `y + dy + height − 1` and its top row as `y + dy` (`add ebx, edi` /
  `lea eax, [ebx+ebp−1]`), and adds the clipped rows back onto `dy`
  (`0x40C7A5`). The player sprites are always read from the `MAIN` bank (bank
  flag `0x100` forced for `0x59F200`, `0x40C332`–`0x40C339`).
* **Mirroring [V].** Actor flag `0x08` (`actor+0x58`) mirrors horizontally:
  `dx' = 1 − width − dx` (`0x40C696`), i.e. columns `[dx, dx+w−1]` become
  `[−(dx+w−1), −dx]` — a reflection **about the origin column**, not about the
  sprite's centre. Flag `0x10` mirrors vertically the same way (`0x40C6B1`).
  The player's `0x08` is **cleared when `vx` > 0 and set when `vx` < 0**
  (`0x4104ED`–`0x41050A`; unchanged at `vx` = 0, and not updated while `SPIN`,
  `HELI` or `PUSH` plays or under state `0x400000`, `0x4104C8`–`0x4104EB`), so
  **the hero's art as stored faces +x** [V] (hero only: for the `Thief` and other
  actors it depends on the layer flags below, e.g. §2.30.i); input bit `0x2000` faces +x and `0x8000`
  faces −x (`0x410A8C`–`0x410ABA`). A keyframe's own flag bits `0x18` are XOR-ed with the actor's to
  pick the mirrored surface (`0x40C6E1`), so a single layer can be pre-mirrored.
* **What the measured numbers mean [M].** Under this placement the body layer's
  bottom row `dy + h − 1` is **0 — exactly the origin row — in every pose** of
  16 clips, among them the standing and walking ones: `WALK`, `STA1`, `STA2`,
  `DUCK`, `BRAK`, `PUSH`, `LND1`, `EDGE`, `WAHL`, `DIZZ`, `DIG1`, `IN`, `OUT`
  (and `THR2`, `HEL5`, `HEL8`). So the origin y is the row the feet stand on, and the
  "`dy + h` = +1" regularity of plan §2.4 is the same fact counted from 1.
  `RUN`'s bottom row spans −7 … 0 (feet lifted up to 7 px in two poses), its
  top row −42 … −34: **the offset-placed head moves 8 px over the cycle**,
  against 9 px bottom-pinned — the run cycle genuinely bobs. `JMP1` −18 … 0,
  `JMP2` −16 … 0, `FLO1` +6, `FLO2` +5.
* **The jump arc is not a double count in the original [V].** The blit adds
  `dy` to the physics position with no compensation, so the original itself
  draws a `JMP1` pose up to 18 px above the actor origin while the actor is also
  displaced by the jump. A faithful port applies `dy` as-is at the actor origin;
  what remains open is only how the engine's player position maps onto
  `0x59F23C`/`0x59F240` (Q39).
* **The engine's chosen mapping [H] — a choice, not a finding.** AN3 maps the
  player onto the original's actor origin as: origin column = the collision
  box's horizontal centre (`Player.centre_x`), origin row = the box's last row
  (`y + height − 1`, the feet row). A pose's top-left is
  `(origin_x + dx, origin_y + dy)`, or `(origin_x + 1 − w − dx, origin_y + dy)`
  for facing −x; `dy` is applied as-is on top of the physics y
  (`engine.render.pose_origin` / `pose_top_left`). The original's own mapping
  stays untraced (Q39).
* **The negation at `0x415FF9` is not about `dx`/`dy` [V].** It stores
  `−height` into a header block at `0x471B30` just after a
  `GDI32!SetStretchBltMode` call (`0x415FCF`) — the top-down-DIB height
  convention of the GDI sprite path. It was the evidence for §2.6.1's
  "`(dx, −dy)`, y-up" reading, which is **retracted**.
* **The `ANIM` frame's `d`/`e` words are not read by this blit [V].** The loop
  reads the frame's width (`+0x0C`), height (`+0x0E`) and its two surface
  pointers (`+0x14`, `+0x18`) and nothing at `+0x10`/`+0x12` (Q35 narrowed).

#### d. Pose timing and the layers of a pose (Q36)

* **A pose is a run of keyframes ended by flag `0x80` [V].** The draw loop takes
  keyframes from `actor+0x6E` and stops after the first one with bit `0x80`
  (`test al, 0x80` / `je 0x40C600` at `0x40CE68`); the pose count is the number
  of `0x80` keyframes (`0x4160E0`). So `0x80` is the **end-of-pose marker** —
  not a flip flag or a priority hint. It is not on `WALK`'s base keyframe in
  pose 5 (§2.6.1's "step 6") because that pose ends with a step-0 marker
  keyframe that carries `0x82` instead [M].
* **Each keyframe selects its own frame [V], so steps never overrun [M].**
  `step` is the 1-based frame index within *that keyframe's* sprite, with no
  bounds check or wrap in the blit (`0x40C663`–`0x40C671`). It is **not** a
  pose index shared by the layers: `STA1` has 30 poses over 7 distinct steps,
  `STA2` 76 poses over 10. Across all nine worlds **0 of 4,788** drawn keyframes
  have a step beyond their own sprite's frame count (0 of 691 clips) — the
  "45 of 691 overrun" of §2.6.1 came from treating `step` as a shared pose
  index and is retracted; no wrap/clamp rule is needed.
* **Paint order within a pose [V].** Each drawn keyframe is **prepended** to a
  depth bucket (`0x40C86E`–`0x40C87A`), and the renderer walks each bucket from
  its head, blitting in list order (`0x404DC4`–`0x404E09`). The keyframes are
  stored overlay first, body last (the `0x80` keyframe), so the **body is
  painted first and the overlay on top** — §2.6.1's order, now by mechanism.
* **Step-0 keyframes are attachment points, not sprites [V].** A keyframe with
  sprite ≠ 0 and `step` = 0 is not blitted: the loop calls the actor's callback
  slot `actor+0x1C + 4·(flags & 7)` with `origin + (dx, dy)`, mirrored with the
  facing (`0x40CD39`–`0x40CE52`). The sprite byte is only tested for non-zero.
  **The 12 non-zero sprite bytes that resolve in no `.WLD` bank (`106, 169,
  222, 236, 240, 242, 244, 247, 248, 249, 254, 255`) occur only on step-0
  keyframes** [M]: 94 keyframes have a non-zero sprite and step 0 (93 with
  those bytes, 1 with byte 100, which resolves), and no keyframe with step > 0
  carries one of those 12 bytes. So `169` is a contact-point marker for a callback, not a missing
  sprite, and nothing is "embedded in `LOMAX.EXE`" — §2.6.1's guess is
  retracted. Sprite byte 0 draws nothing (`0x40C609`).
* **Low flag bits [V].** `flags & 7` is a layer slot: a drawn keyframe is
  skipped when bit `(flags & 7)` of the actor's mask `actor+0x70` is set
  (`0x40C72A`–`0x40C740`); on a step-0 keyframe the same three bits pick the
  callback. In `WALK`, `RUN`, `STA1`, `JMP1`, `JMP2` and `LND1` the overlay
  carries slot 1 and the body slot 0; `FLO1`/`FLO2` add a third layer on slot 2
  [M].
* **The hold is per clip, not a fixed count [V].** The advance adds the rate
  (`/256` poses per tick) once per tick; the rate is the clip's first `u16`
  field unless the selector overrides it. Over the 47 `Hero` clips it is **64
  (4 ticks/pose) in 24**, and between 33 (`BUI2`) and 186 (`JPAD`) in the other
  23 [M]. Overrides [V]: `WALK` `|vx|/0x700` (3.5 ticks/pose at 2.0), `RUN`
  `|vx| >> 11` (3.2 at 2.5), `RU45` `|vx|/0x900`, `SPIN` 128, frozen `STA1` 0,
  `CLIM` ±128, `JMP1`/`JMP2` 0 once the lockout ends.
* **Air poses follow `vy`, not time [V].** After the lockout the selector writes
  the pose byte `+0x6B` directly (`0x411A68`–`0x411AB5`, `0x411BEB`–`0x411C38`):
  `vy` > 1.0 → pose 6; > −0.5 → 5; > −2.0 → 4; otherwise 3, and pose 2 when
  `vy` ≤ −3.5 (`JMP1`) / ≤ −3.875 (`JMP2`). During the lockout the clip runs at
  rate 64 from pose 0, which reaches poses 0–2 over a straight jump's 10 ticks
  and 0–1 over a moving jump's 5 [derived]. The engine implements exactly this
  (`engine/state.py`: `select_air_clip`, `air_pose_from_vy`,
  `air_clip_rate_px256`, and the lockout pose carried in `Player.air_frame` at
  rate 64), and AN4 measured the resulting per-tick tags on the `VILLAGE`
  slice: 62 airborne ticks drawn as `JMP1` 24 + `JMP2` 23 + `FLO2` 15, with no
  ground clip inside an air span **[M]** (plan §1.3 AC1).
* **Idle [V].** Standing still holds `STA1` pose 0 (rate 0) for a random
  30–93 ticks (threshold 100 at level start, `0x40F986`), then plays `STA2` or
  `STA1` once at its own rate (50/50), then freezes again (rows 30–31). `STA2`
  is therefore the idle fidget, and it needs no idle *delay* to be invented —
  it is part of the data-driven idle cycle. The engine models it in `engine/state.py` (`_update_idle`, `select_clip`; `tests/unit/test_idle.py`); the counter's increment site, the reset on leaving the idle branch, row 30's reset firing on (re-)entry rather than every tick, and bit 0 set meaning `STA2` are this engine's [H] choices.

**What stays open.** The *meaning* of several state bits (rows graded [H]); the
owner of the clips drawn on other actors; whether anything other than terrain
1 lifts `|vx|` above 2.0; how the engine's player position maps onto the
original's origin (`0x59F23C`/`0x59F240`) — the placement rule itself is
settled; and, for the air states, whether the original zeroes `vx` on a wall
contact, so that a jump launched against a wall is a *straight* jump there too
(Q40b; the jump kind at level start, Q40a, is answered in §2.10.c — a fresh entry
is the straight kind, which the engine's `JUMP_STRAIGHT_AT_LEVEL_START = False`
does not yet follow, FL8).

### 2.7 Palette rules that bite any art pipeline

Because index 0 is the transparent key and real white lives at 0x7FFE,
upscaling must be **matte-aware**: treat index 0 as alpha and scale colour and
coverage separately, or every sprite gets a halo. See
[`research/02-resolution.md §2.5`](research/02-resolution.md#25-layer-3--higher-pixel-density-the-real-ceiling).

### 2.8 Reader locations and the load chain (static analysis)

The `ANIM`/`NMY`/`GNMY` framings above were recovered from the readers inside
`LOMAX.EXE` (read-only `objdump`/Capstone pass, no execution). Addresses are
virtual address + file offset:

| Routine | VA | File offset |
|---|---|---|
| World loader (opens a `.WLD`, dispatches chunks) | `0x4147E0` | `0x13BE0` |
| `ANIM` reader | `0x414A82` | `0x13E82` |
| `CELL` reader (stores the payload pointer at `0x498F68`) | `0x414BFC` | `0x13FFC` |
| `GNMY` reader | `0x414D16` | `0x14116` |
| `HEAD` reader (plane width/height `>> 1`, palettes) | `0x414E18` | `0x14218` |
| `MAP` reader | `0x4150B5` | `0x144B5` |
| `TTAB` reader (stores `size >> 4` = tile count) | `0x415107` | `0x14507` |
| `MAP`/`TTAB` preprocessor (byte-swaps the big-endian words in place) | `0x415430` | `0x14430` |
| tile-cache builder (consumes the `0x2000`/`0x4000` flips) | `0x4154B0` | `0x148B0` |
| `NMY` reader | `0x415199` | `0x14599` |
| sprite decompressor (unpacks a frame: 4-bit low nibble first / 8-bit) | `0x415E30` | `0x15230` |
| `File_Read` (reads N bytes into a buffer) | `0x416A70` | `0x15E70` |
| byte-swap (`bswap`, big-endian→little-endian) | `0x416620` | `0x15A20` |
| spawn pass (placement → 0x120-byte entity; dispatches `record+0x16`) | `0x4126A0` | `0x11AA0` |
| arena allocator (bump allocator for placement/entity nodes) | `0x4165D0` | `0x159D0` |
| placement-list resolver (extra word → Nth node, 0-based) | `0x4165F0` | `0x159F0` |
| player-spawn plane scan (finds the type-0 `Start` placement) | `0x40ED7C` | `0xE17C` |
| player build (uses the spawn plane index; points `0x498F1C` at the spawn plane's record) | `0x40F856` | `0xEC56` |
| `ScrollMap` handler (§2.11.b) | `0x42B670` | `0x2AA70` |
| `Parallax` handler (§2.11.c) | `0x42D460` | `0x2C860` |
| `Birds` handler (§2.11.d) | `0x431110` | `0x30510` |
| `ForceScrolling` handler (§2.11.f) | `0x41C270` | `0x1B670` |
| camera update (in the hero tick; §2.11.f) | `0x4120B2` | `0x114B2` |
| plane depth assignment (§2.11.a) | `0x40F420` | `0xE820` |
| plane blit queue (§2.11.a) | `0x40CE80` | `0xC280` |
| sprite depth (§2.11.a) | `0x416920` | `0x15D20` |
| plane-depth table — **data** | `0x464B28` | — |
| sprite-depth table — **data** | `0x464B48` | — |
| BITMAPINFO palette set — **data** | `0x471B28` | — |
| `Exit` handler (last 50 px of the plane at the Exit's height → exit flag `0x49C4B0`; §2.10.b) | `0x427670` | `0x26A70` |
| `Mone` handler (collectable pickup) | `0x428190` | `0x27590` |
| ledge test (one caller, `0x411D85`; §2.9.b) | `0x413940` | `0x12D40` |
| wall probe (§2.9.c) | `0x412F50` | `0x12350` |
| ceiling probe (§2.9.c) | `0x413130` | `0x12530` |
| floor probe (§2.9.a) | `0x413B90` | `0x12F90` |
| name→type table (89 four-byte names) — **data** | `0x464650` | — |
| type handler table (89 function pointers) — **data** | `0x4647B8` | — |

**Call chain.** The world loader (`0x4147E0`, called from `0x40836A` and
`0x40EC2C`) opens the world file, then loops: it reads the 8-byte chunk header
(tag[4] + big-endian `u32` size) with `File_Read(8)`, byte-swaps the tag and the
size with `0x416620`, compares the tag as a big-endian `u32` (e.g. `"ANIM"` =
`0x414E494D`, `"NMY "` = `0x4E4D5920`) and dispatches. For a chunk it consumes it
calls `File_Read(size)` to get the payload buffer and hands it to the per-tag
reader. `ANIM` receives the payload and a per-world "MAIN" bank flag (`0x100` for
`MAIN.WLD`, else 0); `NMY` receives the payload and the same bank flag; `GNMY`
receives the payload, the bank flag and a plane mask. The `WRLD` chunk is the one
place the loader checks a magic (`"PS-X"` + `1234`).

**Tile-pipeline dispatch.** The same loader dispatches `HEAD` → `0x414E18`,
`CELL` → `0x414BFC`, `MAP` → `0x4150B5`, `TTAB` → `0x415107` (tags compared as
the big-endian `u32`s `0x48454144`, `0x43454C4C`, `0x4D415020`, `0x54544142`).
`PAGE`/`PARA`/`MACR` are read and discarded (the `PARA` *chunk*; the `PARA`
*clip* of a `Parallax` record is unrelated, §2.11.c), and in `MAIN.WLD` (the "MAIN" bank
flag) `CELL`/`TTAB`/`MAP` are skipped entirely. The `MAP` reader calls the
preprocessor `0x415430`, which byte-swaps the `2·N` tile-word bytes in place —
leaving the `N` collision bytes at `map + 2·N` untouched — and then the `size/2`
`TTAB` words; it also records `plane+0x1C = map + 2·N`. The `TTAB` reader stores
the payload at `plane+0x20` and `size >> 4` (the tile count) at `plane+0x2C`.
After `CELL` is loaded, `0x4154B0` builds the per-plane tile cache: for each of
the four cells of a 16-byte record it reads the index word, computes
`CELL_base + index·64` (the `CELL` buffer pointer lives at `0x498F68`), and reads
the flag word — masking bits 13–14 (`and bx, 0x6000`) to dispatch into one of
four copy loops at `0x41566B` (no flip), `0x415686`, `0x4156A8` and `0x4156C6`
(flag word has both bits set — 180°), and bits 8–11 (`and bp, 0xF00; shr bp, 8`)
for the palette index. The loops are read as follows `[V]` (Q33 answered). The 16x16 tile is
assembled in a stack buffer with a **16-byte row stride**; the four cell
pointers are buffer+0 (top-left), +0x80 (bottom-left, 8 rows x 16), +8
(top-right) and +0x88 (bottom-right), stored in slot order TL, BL, TR, BR
(`0x4154CD`–`0x41550B`) — which independently matches the column-major cell
order of §2.4. The buffer is then blitted as a 16x16 surface (`push 0x10` width
and height, `0x415B1C`–`0x415B26`). Each source `CELL` is 64 bytes, 8 rows of 8.
Dispatch on `flags & 0x6000` is at `0x415634`–`0x415667`:

| flag bits | loop VA | what the loop does | transform |
|---|---|---|---|
| none | `0x41566B` | src forward, dst forward 8 bytes, then dst `+8` (`0x41567E`) to the next 16-byte row | identity |
| `0x2000` | `0x415686` | src `+8` (`0x41568B`); reads `[edx-1]` and decrements src (`0x415693`/`0x415696`) while dst increments; after the row src `+8` (`0x41569D`), dst `+8` | each row reversed = **horizontal mirror** |
| `0x4000` | `0x4156A8` | dst starts at `+0x70` = row 7 (`0x4156A8`); src forward 8 bytes; after the row dst `−0x18` (`0x4156BE`): +8 −24 = −16 = previous row | row order reversed = **vertical mirror** |
| `0x6000` | `0x4156C6` | src `+0x40` (`0x4156C6`), all 64 bytes read backwards (`[edx-1]`, `dec edx`), dst forward with the 16-byte stride | both = 180° rotation |

So `0x2000` is horizontal, `0x4000` vertical, `0x6000` both `[V]`. Each loop
writes only through its own quadrant pointer, so quadrants are not swapped `[V]`.
There is also a 12x12 path at `0x41581B` that copies 3 of every 4 bytes of the
already-flipped 16x16 buffer; it does not change the pairing `[V]`. The map word
itself is consumed elsewhere as a direct tile index (Q20).

**GNMY consumer chain (Q32).** After the loader builds each plane's placement
list, a post-pass (`0x414DB7`–`0x414E13`) resolves every bit-15 entry's raw
`+0x4` value into a pointer to the Nth list node via `0x4165F0`. At spawn time,
`0x4126A0` walks the lists, allocates a 0x120-byte entity per placement, copies
the placement fields into it, and calls the type handler at
`0x4647B8[record+0x16]` (index `−1` → `0x434060`, the unknown-name fallback).
The player is *not* spawned from this list: a separate level-load scan
(`0x40ED7C`) walks each plane's list for the `record+0x16 == 0` node (the
`Start` placement), records its plane in `0x52C540`, and `0x40F856` points
`0x498F1C` at that plane's *record* (`0x40F875`–`0x40F87C`), which is the camera
(§2.11.f); the hero entity is `0x59F200` — so the player start is the `Start`
placement's *plane*. `Start` (placement flag `0x4000`) is the hero's entry
point, `Exit` the sub-level exit, `Finish` (flag `0x4000` clear) a section-ending
lift, `Revive` a checkpoint and `Moneybag` a collectable (§2.5, §2.10).

### 2.9 Player movement constants (walk/jump/gravity/fall) **[V]**

Recovered from the player-movement code in `LOMAX.EXE` (read-only `objdump`
pass, 2026-11-19). The player's position and velocity are **16.16 fixed point**
(integer part = pixels, fraction = 1/65536 px): position `X`/`Y` live at
`0x59F244`/`0x59F248`, the integer pixels at `0x59F23C`/`0x59F240`, and
velocity `vx`/`vy` at `0x59F24C`/`0x59F250` (each store then re-reads the high
word back as the integer coordinate — the fixed-point signature). The tick is
the 60 Hz `WINMM.timeSetEvent` loop
([`07-wp1-patching-surface.md`](research/07-wp1-patching-surface.md) §4),
so "per tick" is "per 1/60 s". The four rates, which the engine carries as
`engine/entities.py` constants:

| Constant | Value (px/tick) | Fixed-point | VA (file offset) | Evidence |
|---|---|---|---|---|
| `WALK_SPEED` | **2.0** | `0x20000` | `0x426E28` (`0x26228`) | `mov ebp, 0x20000` — the flat-floor (slope kind 0) speed of the `Tonn` state function `0x426D20`, stored to the hero's max-speed override `0x49C4B4` (`0x426E78`) [V]; it is **not** the hero's own maximum, which is ±3.0 with acceleration from the row table `0x464450` (§2.17.d, Q51) [V] |
| `GRAVITY` | **0.375** | `0x6000`/tick | `0x410BB8` (`0xFFB8`) | `add eax, 0x6000` added to `vy` every airborne tick |
| `JUMP_SPEED` | **−4.0** | `0xFFFC0000` | `0x41083C` (`0xFC3C`) | `mov ds:0x59F250, 0xFFFC0000` (also `0x4108B7`, `0x410929`, `0x4109D1`, `0x412DAB`, `0x412EC2`) |
| `MAX_FALL` | **6.0** | `0x60000` | `0x410BC2` (`0xFFC2`) | `cmp vy, 0x60000; jle` … `mov vy, 0x60000` terminal-velocity clamp |

Measured nuances the engine's simple `impulse + constant gravity` model does
not yet reproduce, recorded here so they are not silently dropped:

- **The normal jump impulse is −4.0 everywhere.** Stomping an enemy uses a
  higher impulse (**−5.0** at `0x412F14`); **−6.0** at `0x41022A` is the death
  hop (it follows the death timer := 300 at `0x410216`), the `Jumppad`'s −6.0 is
  `0x433FCA` (§2.15.g); the **−2.0** hop (`0x41067B`) is the jump off a `Rope`
  (state `0x1000`, §2.15.d). The engine's single `JUMP_SPEED` is the normal
  jump. (FL4d corrected the earlier "spring" / "small hop" readings.)
- **Gravity is skipped for a few ticks after a jump — adopted (FL8).**
  `0x59E764` is set to 5 (jumping while moving) or 10 (a straight-up jump) at
  `0x4106EC`/`0x4106FF`, decremented once a tick (`0x410D36`, in the same tick as
  the set), and while it is non-zero the gravity add (`0x410B19`–`0x410B21`), the
  vertical integration (`0x410BED`–`0x410BF5`) and the ground probe
  (`0x410D4A`–`0x410D52`) are all skipped; x still moves. The hero therefore
  hangs for the launch tick plus N−1 ticks: first vertical move on tick 6
  (moving) / 11 (straight), counting the launch as tick 1. The engine's
  `step_player` gates on `launched or jump_lockout > 1` at the start of the tick
  (its `jump_lockout` is the clip counter, not decremented on the launch tick).
- **Holding the jump raises with reduced gravity — adopted (FL8, normal launch
  only).** Counter `0x59E94C` (16.16): not held → −1 (`0x4105AD`); held with
  counter > 0 and the lockout clear → `new = counter − 0x800`, `vy −= new`,
  counter = new (`0x4105D4`–`0x4105E7`), before the tick's gravity add. The
  normal launch sets `0x9800` (`0x410667`); `0xA800` (`0x41065B`) and `0xB000`
  (`0x4106A5`) are other launch kinds, **not modelled**. There is **no** landing
  reset: none of the 27 writes to `0x59E94C` is in the landing code, and a launch
  needs the counter < 0, i.e. a release since the last jump (FL22, §2.17.b) [V].
  **`play` never reaches this rule**, because its keymap delivers the jump for one tick
  only (§2.17.a) [M]. A held weapon key under the weapon-1 condition instead uses a
  **0.125** fall (`0x2000` at `0x410B9A`) clamped to **1.0** (not modelled; §2.14.f).
- **A speed override depends on the slope kind `[V]`.** `0x426DEC`–`0x426E28`
  lie in the `Tonn` state function `0x426D20` (installed by the `Tonn` handler,
  name index 50, `0x426A10`: `mov [esi+0x18], 0x426D20` at `0x426A1B`), an
  object's code, not the hero's tick; riding a barrel is `[H]`. It branches on
  `0x52C4C8 == 1`, the floor probe's **slope kind** (1 for both shallow shapes,
  §2.9.a), and replaces 2.0 with a directional **1.5** / **2.5**
  (`0x426DEC`–`0x426E26`). Slope kind 2 (steep) forces that object's `vx` to
  ±1.5 (`0x426DC7`–`0x426DEA`). The function writes `0x49C4B4` at `0x426E78`;
  `0x427036` (in the next function, `0x427030`) clears it; the hero reads
  `0x49C4B4` at `0x4103B0`/`0x410461` only as an override when it is non-zero
  (`0x4103B6`–`0x4103B8`). The hero's own limit is Q51.

The jump gravity-lockout and the hold-to-rise counter are adopted by the engine
(FL8); the water capture (§2.41), the slide gravity, the other launch kinds and the
stomp/spring impulses remain unmodelled.

#### §2.9.a The collision byte: classes (2026-11-24, FL2; Q31, Q43)

Recovered by a read-only objdump pass over `LOMAX.EXE`. Grades as in §2.10:
**[V]** an instruction in `LOMAX.EXE` carries it, **[M]** measured by running a
command, **[H]** a guess / interpretation, **[derived]** arithmetic on graded
numbers. Plane records are `0x9C` bytes from `0x49B880`; `plane+0x1C` is the
collision-byte pointer (`map + 2·N`, §2.8), `+0x10` the width in cells, `+0x14`
the height in cells. The **top two bits are the class**; exactly two classes
have a reader:

| bits 7–6 | class | reader(s) | grade |
|---|---|---|---|
| `11` (`0xC0`–`0xFF`) | **floor surface** | `0x413B90` only: `and cl,0xC0; cmp cl,0xC0` at `0x413C46`/`0x413C49` | [V] |
| `10` (`0x80`–`0xBF`) | **wall / ceiling** | `0x412F50` (walls, `and dl,0xC0; cmp dl,0x80` at `0x413064`/`0x413067`) and `0x413130` (ceiling, `0x413196`/`0x413199`) | [V] |
| `01`, `00` (non-zero) | no reader found | — | [M] by a search of the disassembly for every `and/test/cmp …,0xC0` (9 hits; the other 5 are unrelated: `0x40C499`, `0x4161E6`, `0x43E1AA`, `0x43E1E5`, `0x44B4C7`). A reader written another way (e.g. `shr 6`) would be missed; no retail cell carries such a value (C8 below), so it does not matter for data |

**The floor probe `0x413B90(plane, x, y, rows)` [V].**

- Returns the floor y in pixels, or `0x4E20` (20000) = "no floor".
- Special planes: if `plane+0x48` ≠ 0 it returns 190; if the loaded section's
  world-kind byte (section entry +10, `0x46645A`) is 6 it returns 122
  (`0x413BB1`–`0x413BCA`, `0x413D19`–`0x413D38`). The meaning of those two cases
  is [H]; `MEDIEVAL` plane 0 uses neither (plan 47's L1).
- `y < 16` → no floor (`0x413BD4`). `x` outside `[0, width·16)` → no floor,
  unless hero state bit `0x20000000` of `0x49C4C4` is set, in which case `x`
  wraps modulo the plane width (`0x413BEF`–`0x413C10`).
- Scan: column `x >> 4`; first row `max(0, (y − 16) & ~15)`; it walks **down** at
  most `rows` cells (the hero passes 4, `0x410C4E`) while inside the plane, and
  stops at the first byte with `(b & 0xC0) == 0xC0` (`0x413C3A`–`0x413C57`).
- On a hit (`0x413C66`–`0x413C93`): `xi = x & 15`; `0x59E760 = b & 7`
  (material); `0x52C5A4 = 0`; shape `= (b & 0x30) >> 4`, dispatched through the
  4-entry jump table at `0x413D48` (`jmp [ecx*4+0x413D48]` at `0x413C93`), whose
  entries are `0x413C9A`, `0x413CAF`, `0x413CB2`, `0x413CE0` (read from the
  table, C9). Let `top` be the pixel y of the hit cell's top edge:

| shape (`b & 0x30`) | entry | floor y returned | `0x52C4C8` (slope kind) | bit `0x08` |
|---|---|---|---|---|
| 0 (`0x00`) flat | `0x413C9A` | `top + 16` (the cell's **bottom** edge) | 0 | not read |
| 1 (`0x10`) shallow, lower half | `0x413CAF` | `top + 8 + (xi >> 1)` | 1 | if set: `top + 8 + 7 − (xi >> 1)` and `0x52C5A4 = 1` |
| 2 (`0x20`) shallow, upper half | `0x413CB2` (enters shape 1's code after its `+8`) | `top + (xi >> 1)` | 1 | if set: `top + 7 − (xi >> 1)`, `0x52C5A4 = 1` |
| 3 (`0x30`) steep 45° | `0x413CE0` | `top + xi` | 2 | if set: `top + 15 − xi`, `0x52C5A4 = 1` |

y grows downward, so without bit `0x08` a slope **descends to the right**; bit
`0x08` mirrors it (rises to the right) [V for the arithmetic, "descends/rises"
[derived]]. `0x52C4C8` is a slope *kind* (0 flat, 1 shallow, 2 steep), **not** the
raw `(b & 0x30) >> 4`: shapes 1 and 2 both give kind 1, shape 3 gives kind 2 [V].

**Material (low 3 bits).** [V for the plumbing, the name is [H].] `0x59E760` is
copied to `0x46AB40` each hero tick (`0x410C76`/`0x410C8D`; zeroed when an object
platform wins, `0x410D27`). On landing without an object platform the hero calls
`0x4309F0` three times (`0x410E01`–`0x410E0C`): material 0 spawns an object of
`NMY` name `Gras` (string at `0x4669F0`, C10); material 2 spawns `Geld`
(`0x4669F8`) only when the section's world-kind byte is 5 (`0x430A05`–`0x430A23`);
other materials spawn nothing. The particle's launch speed also differs between
material 0 and the rest (`0x430ACE`–`0x430AF8`). A walking-dust spawner `0x42FCA0`
also fires only on material 0 (`0x42FCB3`). "Grass/dust particles" is [H]; the
branches are [V].

#### §2.9.b Floor contact: landing, one-way, ground-follow (Q43)

The hero tick function starts at `0x40FB70` [V].

- At the start of the tick the hero keeps `prev_y` (`[esp+0x34]` ← `0x59F24A`),
  `prev_floor` (`[esp+0x38]` ← `0x52C558`) and `prev_kind` (`[esp+0x44]` ←
  `0x52C574`) (`0x40FCA4`–`0x40FCBE`) [V].
- Each tick after the move it probes `0x413B90(hero plane, x, y, 4)` (`0x410C5E`)
  → `0x52C558` = floor y, `0x52C574` = kind, `0x52C5B0` = mirror, `0x46AB40` =
  material (`0x410C66`–`0x410C8D`). An object platform's top (`0x52C704`,
  `0x4E20` = none, set at `0x40EF16`) replaces the floor when it is higher
  (`0x410CE8`–`0x410D27`) [V]; the exact four-way rule (also the one-way case where
  a tile floor above the previous feet loses to the platform's "none") is §2.39.e.
- **Landing** (airborne bit `0x1` of `0x49C4C4` set, jump gravity-lock `0x59E764`
  = 0, death timer `0x59C708` = 0; `0x410D3D`–`0x410D5F`) [V]:
  1. if `prev_floor` is `0x4E20` it is replaced by the current floor
     (`0x410D65`–`0x410D75`);
  2. a vertical-speed gate by kind: kind 0 needs `vy > 0` (falling); kind 1 needs
     `vy > −1.5` (`0xFFFE8000`); kind 2 needs `vy > −3.25` (`0xFFFCC000`)
     (`0x410D79`–`0x410DB9`);
  3. `prev_floor ≥ prev_y` (the feet were on or above the surface before the move,
     `0x410DBF`–`0x410DC9`) **and** `floor ≤ y` now (`0x410DCF`–`0x410DDC`);
  4. then `y = floor` (`0x410E25`), the airborne/`0x400`/`0x400000` bits are
     cleared (`and 0xFFBFFBFE`, `0x410E19`) and `vy = 0` (`0x410E4E`).

  Rule 3 makes every floor-class cell **one-way**: the hero passes up through it
  from below and lands only when it comes down onto it [V]. Floor-class cells
  never block sideways motion or the head; only the wall/ceiling class does
  (§2.9.c) [V].
- **Staying grounded** (`0x410F09`–`0x410F5E`): with `d = |y − floor|`, the hero
  stays on the ground if `d ≤ 18` when `0x52C704` ≠ 0, or if `d < 3` when it is 0;
  otherwise it becomes airborne (`y += 2`, floor = `0x4E20`). [V] for the
  comparisons **and for the branch**: `0x52C704` is reset to `0x4E20` at the start of
  every tick (`0x40EF16`) and only a platform surface of exactly 0 could make it 0, so the
  **18 px tolerance is the ordinary one** and the `d < 3` branch does not run in play
  (S0-04, §2.39.e; it was `[H]`).
- What the hero does while **standing on a steep (kind 2) slope** (code from
  `0x410F63`, using `prev_kind`) was traced by FL93 (§2.46.c): the block is the **uphill steep-entry
  refusal** (x snapped to the cell boundary, `vx` := 0), the "extra probes at `x ± 1`" being the platform
  case only. The horizontal rule on kind 2 is the table row 3/7 (§2.17.d, §2.26.b, FL39).
- **Ledge test `0x413940`** (called once, at `0x411D85`) [V] is a ledge test, not a
  class probe. With no object platform it probes the floor at `x − 7` and `x + 7`
  (`0x4139AC`–`0x413A49`, rows 4); a side counts as "edge" when there is no floor,
  when the kind is 2 and the floor is below the feet (`0x4139D6`–`0x4139EA`; it
  checks `0x52C4C8 == 2`), or when `|floor − y| > 10`. It returns 1 and records the
  side in bit `0x08` of `0x59F258` (left edge → set, right edge → cleared); 0 when
  both sides have floor. On an object platform it compares `x` with the platform
  box ± 8 instead (`0x413941`–`0x4139AB`). The caller is `0x411D85` in the ground
  branch (selector row 27): it selects the `EDGE` teeter clip [V] (§2.33, which extends this
  section; Q81).

#### §2.9.c Walls and ceilings (Q31)

- **Wall probe `0x412F50(entity, clamp)`** [V]: returns 0 at once when
  `plane+0x48` ≠ 0. Moving left (`vx < 0`) it tests `x − 8` with mask `0x10`;
  moving right `x + 8` with mask `0x20`; `vx = 0` tests right then left (sentinel
  `0xBC614E`, `0x412FC2`, `0x413088`–`0x413092`). Rows: the cells at `y − 1`,
  `y − 17`, `y − 33` (3 cells, stepping up 16 px; `0x41302A`–`0x413086`). A hit is
  `(b & 0xC0) == 0x80` and `b & mask`; it returns 1 (left blocked) or 2 (right
  blocked) and pins the x fraction (`0x413097`–`0x4130BF`). So bit `0x10` blocks
  movement to the left and bit `0x20` movement to the right. The hero calls it at
  `0x411150` with `(0x59F200, 0)` and on a hit sets `vx = 0` (`0x411161`). The
  probe ignores the clip box: the hero's wall width is ±8 px about the feet
  origin [V].
- **Ceiling probe `0x413130(entity)`** [V]: only while moving up (`[entity+0x50]`
  < 0); tests the cell at the box top `+ 11` px; a hit is `(b & 0xC0) == 0x80` and
  `b & 0x08` (`0x413191`–`0x4131A2`). The hero calls it at `0x410AEA` and on a hit
  raises `vy` to at least **+2.0** (`0x20000`, `0x410AF6`–`0x410B05`) — a bonk
  that turns the jump into a fall.
- The low 3 bits of a wall byte (`0x91`, `0xA1` occur): no reader found [H].

#### §2.9.d L1's eight values (AC3)

`MEDIEVAL` plane 0 is 198 × 40 = 7,920 cells. Counts are [M] (C1).

| value | class | shape | mirror | material | count in L1 [M] | behaviour for the engine | grade |
|---|---|---|---|---|---|---|---|
| `0x00` | none | — | — | — | 7,624 | passable | [V: no reader matches 0] |
| `0xC0` | floor | flat (0) | no | 0 | 76 | one-way surface at the cell's bottom edge | [V] |
| `0xC8` | floor | flat (0) | bit set, **not read for shape 0** | 0 | 114 | behaves exactly as `0xC0` | [V] for `0x413B90`; "no other reader" [M] by search |
| `0xD0` | floor | shallow, lower half (1) | no | 0 | 26 | one-way slope, descending to the right | [V] |
| `0xD8` | floor | shallow, lower half (1) | yes | 0 | 18 | one-way slope, rising to the right | [V] |
| `0xE0` | floor | shallow, upper half (2) | no | 0 | 26 | one-way slope, descending to the right | [V] |
| `0xE8` | floor | shallow, upper half (2) | yes | 0 | 18 | one-way slope, rising to the right | [V] |
| `0xF0` | floor | steep 45° (3) | no | 0 | 18 | one-way slope, descending to the right; landing gate `vy > −3.25` | [V] |

Measurements on L1 (all [M] unless marked; commands under **Reproduce**):

1. **Population (C1).** `0x00` 7,624, `0xC0` 76, `0xC8` 114, `0xD0` 26, `0xD8` 18,
   `0xE0` 26, `0xE8` 18, `0xF0` 18. All 296 non-zero cells are floor class (top
   bits `11`); there is **no wall or ceiling cell in L1**.
2. **Slope pairing (C2).** Every `0xE0` has `0xD0` on its right (26/26) and every
   `0xD0` has `0xE0` on its left (26/26); every `0xD8` has `0xE8` on its right
   (18/18) and every `0xE8` has `0xD8` on its left (18/18). Shallow slopes are
   two-cell pieces: `E0,D0` descends 16 px over 32 px to the right, `D8,E8` rises
   to the right [M]+[derived].
3. **Surface continuity (C3).** Emulating `0x413B90` around every slope cell, the
   surface height between adjacent pixel columns changes by 0 px 811 times and by
   1 px 1,097 times, never more. This supports the shape table on real data.
4. **Steep cells (C4).** The 18 `0xF0` cells have `0x00` as left and right
   neighbour; diagonally they form staircases (up-left/down-right neighbours
   `(0xD0, 0xF0)` 3, `(0xF0, 0xF0)` 12, `(0xF0, 0xE0)` 3): three 45° runs of 6
   cells, each entered from a shallow `D0` and left into a shallow `E0`, all
   descending to the right (no `0xF8` in L1).
5. **One cell thick (C5).** All 76 `0xC0` and all 114 `0xC8` have `0x00` directly
   above and below: collision is a surface line, not a solid volume.
6. **Art vs collision (C6).** Mean opaque-pixel share for flat cells — `0xC0`:
   cell above 0.27, own top 8 rows 0.532, own bottom 8 rows 0.995, top 8 rows of
   the cell below 1.0; `0xC8`: 0.307 / 0.516 / 0.982 / 1.0. The drawn ground top
   lies **inside** the flat cell (around its middle), while `0x413B90` puts the
   surface at the cell's **bottom** edge. The 8–16 px difference is unexplained
   (sprite draw offset, map draw offset, or a deliberate sink) → Q52 [H].
7. **Spawn (C7).** `Start (89, 407)`, feet at `(89, 367)` (§2.10.c); the floor
   probe from the feet finds nothing within 4 rows, and the first floor below is
   at **y = 496** (row 30's bottom edge) [M, emulation of `0x413B90`]. Plan 47
   §6 (G) reports the engine's "first solid row 30 (y = 480)"; the original's
   surface rule gives 496 [derived].
8. **Retail census (C8).** All 104 planes (523,229 cells): 27 distinct values and
   **every one fits the class schema** — `0x00` 509,860; wall/ceiling `0x88` 112
   (ceiling only), `0x90` 215 / `0x91` 18 (block left), `0xA0` 242 / `0xA1` 39
   (block right); floors `0xC0` 1,153, `0xC1` 1,874, `0xC2` 146, `0xC8` 1,599,
   `0xC9` 2,921, `0xCA` 136, `0xD0` 569, `0xD1` 371, `0xD2` 100, `0xD8` 459,
   `0xD9` 349, `0xDA` 94, `0xE0` 690, `0xE1` 576, `0xE2` 106, `0xE8` 580, `0xE9`
   522, `0xEA` 106, `0xF0` 130, `0xF1` 232, `0xF8` 30. Materials used: 0, 1, 2
   only; no value with top bits `00`/`01` other than `0x00`.

**Still [H]:**

1. ~~the hero's grounded behaviour on kind-2 (steep, `0xF0`) cells — code from
   `0x410F63` not traced~~ traced by FL93, §2.46.c (the uphill entry onto a steep cell is refused);
2. the 8–16 px offset between the collision surface and the drawn ground (Q52);
3. the meaning of `0xC8`'s bit `0x08` on a flat cell, if any (no reader found);
4. which ground-follow tolerance (18 or 3 px) applies in play.

**For the engine (FL7).**

- Floor class = a one-way surface: land only when coming down from at or above
  it; surface y by the shape formula above; no sideways or head blocking from
  floor-class cells.
- Wall class blocks only in the direction of its bit (`0x10` leftward, `0x20`
  rightward) over the three cells at feet −1/−17/−33.
- Ceiling bit `0x08` bonks to `vy ≥ +2.0`.
- Values outside both classes stay on the conservative rule and are printed.

**Reproduce.** The scripts are scratch files outside the repository and are not
committed; run them against the user's install:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl2/lomax.asm
env PYTHONPATH=src python3 coll_census.py "$LOMAX_GAME_DIR" MEDIEVAL 0   # histogram, slope neighbours, surface continuity, Start landing
env PYTHONPATH=src python3 coll_ctx.py    "$LOMAX_GAME_DIR" MEDIEVAL 0   # 0xF0 diagonals; cells above/below flat cells
env PYTHONPATH=src python3 coll_art.py    "$LOMAX_GAME_DIR" MEDIEVAL 0   # opaque-pixel share around flat cells
env PYTHONPATH=src python3 coll_all.py    "$LOMAX_GAME_DIR"              # every plane of every world
python3 -I va_str.py "$LOMAX_GAME_DIR/LOMAX.EXE" 0x4669f0 0x4669f8       # the two object names
od -A x -t x4 -j $((0x413d48-0x400c00)) -N 16 "$LOMAX_GAME_DIR/LOMAX.EXE"  # the 4 jump-table targets
```

Measured outputs: C1–C8 as listed above. C9: the jump table at `0x413D48` holds
`0x413C9A`, `0x413CAF`, `0x413CB2`, `0x413CE0`. C10: `0x4669F0` = `Gras`,
`0x4669F8` = `Geld`.

### 2.10 Level flow, start state and the fail rule (2026-11-24, FL1)

Recovered by a read-only objdump pass over `LOMAX.EXE` for the first-level plan
([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md), FL1;
Q41, Q42, Q48). Grades as in §2.6.2: **[V]** an instruction in `LOMAX.EXE`
carries it, **[M]** measured by running a command, **[H]** a guess /
interpretation, **[derived]** arithmetic on graded numbers. Every VA can be
re-read with `objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE"`
written to a file outside the repository.

| Global | Meaning | Grade |
|---|---|---|
| `0x4645C4` | section to load (index into the 24-entry table at `0x466450`) | [V] |
| `0x4645BC` | sub-level within the section | [V] |
| `0x4645C0` | the section actually loaded (copy of `0x4645C4`, `0x40EBDB`, `0x417CF8`) | [V] |
| `0x4645C8` | the *story* section: set to the loaded section only when the entry's world index is ≤ 4 (`0x40EBE3`–`0x40EBEF`; indices 0–4 are `MEDIEVAL`…`ED`, plan 47 §1.2), so bonus/map/title loads do not overwrite it | [V] |
| `0x52C56C` | lives | [V] |
| `0x59F160` | credits (continues) | [V] |
| `0x52C6C4` / `0x59E958` / `0x59C718` / `0x52C6D0` | the selector's four mode flags: title, map, bonus, attract demo (names [H], the branches they select are [V]) | [V]/[H] |
| `0x52C59C` | "level ended — run the selector" flag (main loop `0x404AC4`–`0x404AD6` calls the selector `0x417BD0` when it is set and `0x59F1DC` is clear) | [V] |
| `0x52C5F4` | screen-transition counter: set to `+64` at a level start and to `−64` when a level ends or the hero dies; the negative count runs up to 0 and then calls `0x405990` and, unless `0x52C59C` is set, rebuilds the level with `0x40F670` (`0x40F646`–`0x40F65D`). Calling it a fade is [H] | [V] |
| `0x49C4B0` | "exit reached" flag (set by the `Exit` handler) | [V] |
| `0x46AB44` / `0x46AB48` | respawn point x / y: `−1` on every level load (`0x40EC7A`), set by a touched `Revive` | [V] |
| `0x59C708` | death timer (300 at a death) | [V] |
| `0x49C4C4` | hero state bits: `0x1` airborne, `0x2` straight-jump kind (§2.6.2 b), `0x10` frozen (vx and vy zeroed every tick, `0x410BD9`–`0x410BE4`; input cleared, `0x40FBE3`–`0x40FBF8`), `0x200` set at `0x431C89`, inside the code of the `Water` handler (name index 81, `0x4317F0`; the capture, the breath and the jump out: §2.41), `0x40000000` suppresses every life decrement (writers `0x419DEB`, `0x41A00F`; meaning [H]) | [V] bits as read; names [H] where marked |
| `0x59F23C` / `0x59F240` | hero integer x / y (§2.9) — **the feet origin**, see §2.10.c | [V] |

**Reproduce.** The scripts are scratch files outside the repository and are not
committed; run them against the user's install:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl1/lomax.asm
python3 -I names.py "$LOMAX_GAME_DIR/LOMAX.EXE"      # name index -> handler VA (0x464650 / 0x4647B8)
python3 -I demo_check.py "$LOMAX_GAME_DIR"           # 0x466410 entries vs DEMOS/: 8/8 exist, 0 name section 0
env PYTHONPATH=src python3 spawn_facts.py "$LOMAX_GAME_DIR" MEDIEVAL Hero   # Start/Exit/Finish/Revive flags; Hero clip boxes
```

Measured outputs: handler VAs as listed in §2.10.b; `entries 8, DEMOS file
exists for 8/8, entries naming section 0: 0`; `DEMOS files: 14`; `Start`
placement flags have bit `0x4000` in all 11 planes 0–10 that have a `Start`
(plane 3's is `0x4300`, also with bit `0x4000`); `0x464424` = 240 and
`0x464420` = 160 (initialised data) [M].

#### §2.10.a How a new game reaches section 0 (Q41)

1. **The reset `0x40EDC0` [V].** Writes 0 to the sub-level `0x4645BC`
   (`0x40EDD8`) and the story section `0x4645C8` (`0x40EDCD`), 3 to lives
   `0x52C56C` (`0x40EE06`) and credits `0x59F160` (`0x40EDFA`), 1 to the title
   flag `0x52C6C4` (`0x40EE2F`) and the map flag `0x59E958` (`0x40EE35`), 0 to
   the bonus flag `0x59C718` (`0x40EE25`) and the demo flag `0x52C6D0`
   (`0x40EE3B`). It does not write `0x4645C4`. Callers: `0x403453` (start-up),
   `0x40E2AA` (it also sets `0x52C59C` at `0x40E2AF`; a menu "new game"
   command is the reading [H]), `0x417A43` (password accepted), `0x417C27`
   (selector, game over), `0x41D674` and `0x41D86F` (the `TITLE` level's
   handler) [V].
2. **The selector `0x417BD0` [V]** (the branch block is `0x417C2C`–`0x417CDF`).
   It first resets the game (`0x417C27`) when lives < 0, or when lives and
   credits are both 0 (`0x417BFC`–`0x417C25`). Then, first match wins:
   title flag → section 23 (`TITLE`), sub-level 1, lives := 3
   (`0x417C35`–`0x417C49`); bonus flag → section 21 (`BONUS`), sub-level from a
   counter `0x59F178` that cycles 0…4, flag cleared (`0x417C5A`–`0x417C90`);
   map flag → section 22 (`MAP`), sub-level 0 (`0x417C9B`–`0x417CA5`);
   demo flag → section and sub-level from the table at `0x466410`
   (`0x417CBA`–`0x417CDA`); otherwise `0x4645C4`/`0x4645BC` are kept as they
   are. A section ≥ 24 becomes 0 (`0x417CE4`–`0x417CE9`) [V]. Section numbers
   to world names: plan 47 §1.2 [M].
3. **`0x466410` is the attract-mode demo playlist, not a map-node table
   [V]+[M].** Each 8-byte entry holds `section + 1` and `sub-level + 1` as its
   first two `i16`s (`0x417CC4`–`0x417CD3` subtract 1 from each). The selector
   then formats a `DEMOS` file name from `section + 1` and `sub-level + 1` with
   the format string at VA `0x4668A8` (`0x417D02`–`0x417D1A`) and, in title or
   demo mode only, opens it and copies `0x2000` bytes of it to `0x59C758` as
   the input record (`0x417D22`–`0x417D83`). Measured: all **8/8** entries name
   an existing file in `DEMOS/` (14 files), and **0** entries name section 0;
   the `TITLE` load (section 23, sub-level 1) names an existing file too [M,
   commands above]. So section 0 is absent from it because it is a demo list.
   This also narrows Q6 (the `DEMOS` file name is `section + 1`,
   `sub-level + 1`). The demo flag is set by the `TITLE` handler when the hero's
   x passes `plane+0x30` + 320 (`0x41D7BA`–`0x41D7D6` store `0x4D2`, then
   `0x41D88B`) [V] — on the title the hero is driven by the title demo's input,
   so this acts as an idle time-out [H] — and by `0x419E1F`;
   the playlist index `0x46AB50` advances and wraps at `0x41C9D8`–`0x41C9EB`
   [V].
4. **The path of a new game [V for each write; order of ticks H].** Reset
   (title = 1, map = 1, story section = 0) → selector loads `TITLE` (23 / 1) →
   the `TITLE` handler (name-table index 14, `0x41D670`) waits for a key
   (`0x464440` bits `0x1F8` or `0x40`, `0x41D812`–`0x41D832`), sets `0x52C59C`,
   and at the end of the transition calls the reset again and clears the title
   flag (`0x41D86F`–`0x41D874`), leaving the map flag set → selector loads
   `MAP` (22 / 0) → the `MAP` handler (index 41, `0x424100`) clears the map
   flag (`0x424109`), and its update `0x4241C0` writes sub-level := 0
   (`0x424234`), `0x52C59C` := 1 (`0x42423E`) and section := `0x4645C8`
   (`0x424244`–`0x42424A`) once `0x59F1DC` is set (`0x424224`) → selector, no
   flag set → **section 0, sub-level 0** is loaded by `0x40EB80(0)`
   (`0x417DE3`). So a new game reaches section 0 through `TITLE` and `MAP`,
   with no player choice of a node: the map just carries the story section
   [V]. The password path is the same with the decoded section:
   `0x417A43`–`0x417A9C` reset, then set section, lives, credits, story
   section, sub-level 0, title 0, map 1 [V].
5. **Section advance is the story section + 1 [V].** The banner routine
   `0x427940(kind)` with kind 4 (`0x427AFE`) or 6 (`0x427B9E`) sets the map
   flag and `0x52C59C` and adds 1 to `0x4645C8` when the loaded entry's world
   index is ≤ 4 (`0x427B56`–`0x427B62`, `0x427BE7`–`0x427BF3`) — the next `MAP`
   load then hands section + 1 to the selector. Kind 4 is raised by a
   `Finish`-type lift (§2.10.b); kind 6 by `0x41B495` (handler not identified
   [H]). The F1/F2/F3 keys call next-section `0x417DF0`, next-sub-level
   `0x417E30` and the selector only while `0x4645B8` is set
   (`0x40468C`–`0x4046BC`) — a debug path; neither routine has another caller
   [V].

#### §2.10.b `Exit`, `Finish`, `Revive` and the continue screen (Q42)

Handler VAs from the name/handler tables (name index → `0x4647B8[index]`) [M,
the `names.py` command above]: `Start` 0 → `0x42A780`, `Finish` 1 →
`0x42A7B0`, `Exit` 2 → `0x427670`, `Revive` 3 → `0x427760`, the `TITLE`
handler 14 → `0x41D670`, the `MAP` handler 41 → `0x424100`, the continue
handler 42 → `0x424500`.

- **`Exit` (`0x427670`) [V].** Init: clip `EXIT`, `+0x80` := 0, `+0x84` := 30
  (`0x427687`–`0x427694`). Update `0x4276A0`: it fires when the hero is on the
  Exit's plane (`0x4276E7`), is **not airborne** (state bit `0x1`, `0x4276F8`),
  its x is **greater than the plane width in pixels − 50** (`plane+0x10` is the
  width in 16-px cells, written by the `HEAD` reader at `0x414E4B`; compare at
  `0x427701`–`0x427717`) and `|hero y − Exit y| < 48` (`0x427719`–`0x42772B`).
  **The Exit's own x is not read**: the trigger is the last 50 px of the plane
  at the Exit's height. On firing it sets `+0x80` := 1, `0x59F174` := 1,
  `0x52C52C` := 1 (input is cleared every tick while this is set,
  `0x40FBE7`–`0x40FBF8`) and `0x49C4B0` := 1 (`0x42772D`–`0x427744`). It
  **writes neither `0x4645C4` nor `0x4645BC`**. 30 ticks later it starts the
  `−64` transition (`0x4276B9`–`0x4276DB`). For L1 (198 cells wide, `Exit` at
  `(3079, 444)` [M plan 47]): hero x ≥ 3,119 and 396 < hero y < 492 [derived].
- **The sub-level advance is in the level rebuild `0x40F670` [V].** When the
  transition ends without `0x52C59C`, `0x40F670` runs; with lives ≠ 0,
  `0x59C748` = 0 and `0x49C4B0` ≠ 0 it increments `0x4645BC`
  (`0x40F718`–`0x40F720`), reloads the world with `0x40EB80(0)` and rescans the
  spawn with `0x40EC40(0)`. **There is no check against the section's
  sub-level count** at this site [V]; the last sub-level of a section ends on a
  `Finish` instead (section 0's plane 2 has a `Finish` and no `Exit` [M]).
- **`Start` and `Finish` are one object [V].** Both handlers call the same init
  `0x42A820`; placement flag bit `0x4000` (`[placement+0x11] & 0x40`,
  `0x42A853`, `0x42A867`) chooses the role, **not the name**. With the bit set
  it is the **hero's entry point** (§2.10.c). With it clear it is a **lift**:
  update `0x42AD80`, active because `+0x94` = 1 (`0x42A8DC`; `0x42ADF2`). When
  the hero is on its plane, `|hero x − lift x| < 32`, lift y < hero y <
  lift y + 120, not airborne, `0x52C52C` = 0 and the input has bit `0x1000`
  (Up — the bit that subtracts vy at `0x40FDF4`–`0x40FE07`), or any of
  `0x10F0` when lives < 0 (`0x42ADDF`–`0x42ADED`, `0x42AFF2`–`0x42B06F`), the
  hero is launched (vy := −4.0, state `|= 0x43`, `0x42B071`–`0x42B094`),
  pulled to the lift's x and raised (`0x42AF5C`–`0x42AFAF`); once it is 50 px
  above the lift it raises banner kind 4 (`0x42AFE3`), which advances the story
  section and returns to `MAP` (§2.10.a 5). Placement flags measured: every
  `Start` in `MEDIEVAL` planes 0–10 has bit `0x4000` set (11/11) and every
  `Finish`, `Exit` and `Revive` has it clear [M, `spawn_facts.py`]. L1 has no
  `Finish`.
- **`Revive` (`0x427760`) is a checkpoint [V].** Init picks clip `ZWEI` if the
  placement node's run-time bit 0 (`[node+0x14] & 1`) is set, else `EINS`
  (`0x42777C`–`0x427797`). Update `0x4277A0`: when not yet touched, no death in
  progress (`0x59C708` = 0), on the hero's plane, and the Revive's point lies
  inside the hero's box (the current clip's box, §2.10.c, with 20 px slack
  below; `0x4277F0`–`0x427831`), it sets node bit 0, stores its own (x, y) in
  `0x46AB44`/`0x46AB48`, keeps the plane pointer in `0x59E918`, switches to
  `ZWEI` and plays sound `0x21` (`0x427837`–`0x4278AF`). The node bit survives
  a death (the rebuild does not clear it) and is cleared only when the level is
  loaded: `0x40EC40(0)` writes 0 to every node's `+0x14` (`0x40ED8B`) and sets
  `0x46AB44` := −1 (`0x40EC7A`).
- **Respawn rule [V].** After a death the rebuild re-runs the entry point's
  init: if `0x46AB44` ≥ 0 the hero is placed **at the stored respawn point**
  with state 0 (`0x42AAB9`–`0x42AB51`). The first entry itself stores the
  `Start`'s x and the floor under it there (`0x42ABAB`, `0x42ABC1`) and a death
  does not reset it, so without a touched `Revive` the hero respawns standing
  under the open trapdoor: the entry sequence of §2.10.c runs **once per level
  load** (corrected by FL25, §2.20.e; this line said before that it ran again
  from the `Start`). After an `Exit` (`0x49C4B0` set) the
  next sub-level's entry point instead places the hero at x = −100 on the
  floor under the `Start` (`0x42A95F`–`0x42AA15`), and `0x49C4B0` is cleared
  when the hero x reaches the `Start`'s x (`0x42ADB5`–`0x42ADD9`) — a walk-in
  [V writes]. **Corrected by S0-01 (§2.38):** the hero does walk in on its own — `0x49C4B0` ≠ 0
  forces the "Right held" branch of the horizontal update (`0x4103EE` → `0x410429`) — and does so
  from the tick the `Exit` fires, not only on the next level; the walk-in ends one tick after the
  hero's integer x reaches the `Start`'s x (§2.38.b, §2.38.c).

#### §2.10.c The spawn: origin, facing, jump kind, box (Q48, Q40a)

- **The player build `0x40F856`–`0x40FB5D` [V]** (inside the level rebuild
  `0x40F670`): plane from `0x52C540` (the plane of the last type-0 node found
  by the scan `0x40ED7C`), clip `STA1` (`0x40F89A`), a placeholder position
  x = 160, y = the floor probe `0x413B90(plane, 160, 32, 100)`
  (`0x40F8B9`–`0x40F8DB`), vx = vy = 0, entity flags `0x59F258` := 0
  (`0x40F8FD`), **state `0x49C4C4` := 0** (`0x40F9A7`), jump lockout
  `0x59E764` := 0, death timer and contact timer `0x59E938` := 0. Then the
  spawn pass (`0x4123A0`, called at `0x40FB45`) runs every placement's init,
  and the entry point overrides the placeholder.
- **Start origin = the hero's feet, 40 px above the placement [V].** Fresh
  entry (`0x46AB44` < 0, `0x49C4B0` = 0; `0x42ABA0`–`0x42ACDF`): hero x :=
  `Start` x, hero y := `Start` y − 40 (`0x42AC10`, `0x42AC22`–`0x42AC3E`).
  `(x, y)` is the **feet origin (bottom-centre)**, not a box corner: the hero's
  box offsets are signed and straddle it — `STA1`'s box is x −9…+9,
  y −41…−1 [M, `spawn_facts.py`] — and the ground probe reads at the origin
  column `0x413B90(plane, x, y, 4)` (`0x410C4E`–`0x410C66`) [V]. For L1
  (`Start` (89, 407) [M]): the hero's feet start at **(89, 367)** and the first
  solid row under x = 89 is y = 480 (plan 47 G6) — a 113 px drop [derived].
  The engine's "12 × 14 box, top-left on the placement" is therefore not the
  original's [V].
- **The entry sequence [V writes; physical reading H].** The same branch sets
  state `|= 0x53` (airborne `0x1`, straight-jump `0x2`, frozen `0x10`, `0x40`)
  (`0x42AC35`–`0x42AC56`), the entry point's clip `EINS`, its timer `+0x80` :=
  240 (`0x42AC6A`), the camera's left/top to hero x − 160 / floor y − 160
  (`0x42AC77`–`0x42AC9D`; `0x464420` = 160 [M]), `0x59E938` := −1, and starts
  the `+64` transition. While `+0x80` > −200 the input is cleared (`0x42B257`).
  The hero is held (state `0x10` zeroes vx/vy) for **240 ticks**; at 0 the
  entry point clears `0x10`, sets **vy := +4.0 (downward)** and plays sound
  `0x45` (`0x42B18B`–`0x42B1AF`); when the hero is no longer airborne it clears
  `0x40`, plays sound `0x1A` and raises banner kind 1 (clip `ZWEI` of the
  banner object) (`0x42B1ED`–`0x42B242`). That the hero waits inside the
  entry object (`MAIN` `Trapdoor`), hidden by a top clip line, and drops out of
  it is now [V + M] (FL25, §2.20) and built in FL30.
- **Initial facing: +x (right) [V].** Facing is bit `0x8` of the hero's entity
  flags `0x59F258` (set by Left input `0x8000`, cleared by Right `0x2000`,
  `0x410A8C`–`0x410ABA`; `0x8000` subtracts and `0x2000` adds vx,
  `0x40FDC7`–`0x40FDEF`). The build writes 0 (`0x40F8FD`) and no entry branch
  writes it, so a level starts facing right.
- **Jump kind at level start — answers Q40a [V].** A fresh entry sets bit `0x2`
  (`0x42AC3B`, `or 0x53`): the **straight kind**. The drop therefore draws the
  bit-`0x2` clips (`JMP1`, then `FLO1` once vy ≥ 2.5 — already true at the
  +4.0 launch) and its touchdown arms `LND1` for 10 ticks, state `0x100` being
  clear (§2.6.2 b) [derived from §2.6.2 b]. A respawn at a `Revive` and the
  walk-in after an `Exit` keep the build's state 0 — bit clear, the moving kind
  (`JMP2`/`FLO2`) [V]. The engine's `JUMP_STRAIGHT_AT_LEVEL_START = True`
  (`engine/entities.py`, FL8) now matches; a bare `Player(...)` keeps the
  state-0 kind. `new_game_state` also places a Start-derived spawn so the feet
  are at `(sx, sy − 40)` (`START_FEET_OFFSET_Y`); the 240-tick entry hold and
  the vy +4.0 drop are modelled by `engine/entry.py` (FL30; `new_game_state(entry=True)`,
  the default of `slice`/`play`; the `[H]` parts are listed in §2.20.g "Built (FL30)").
  A state built without `entry=True` keeps the legacy start (no hold, no drop).
- **Collision box [V]+[M].** The hero's box for objects is the **current
  clip's** four signed words at animation-node `+0x10..+0x16` (the 2nd–5th of
  the nine `NMY` animation parameters, stored by the `NMY` reader at
  `0x41528D`–`0x4152A3`): left, top, right, bottom, relative to the feet
  origin. The player's contact loop builds it from `[0x59F208] + 0x10`
  (`0x40FB73`–`0x40FB96`, `0x40FE66`–`0x40FEA5`), and the `Revive` test reads
  the same words (`0x4277B0`). It changes with the clip: `STA1` −9, −41, 9, −1;
  `WALK` −9, −42, 9, −1; `JMP1` −11, −31, 11, −4; `JMP2` −10, −33, 12, −2;
  `DUCK` −11, −19, 15, −1 [M, `MAIN.WLD` `Hero` record]. The terrain probes
  this pass read take the origin column only; how wide the hero is against
  walls is FL2's question [H].

#### §2.10.d What takes a life (Q42)

- **Contact with a harmful object [V].** The player update walks the entity
  table at `0x46ABC0` (stride `0x120`, active-slot bitmask `0x52C5A0`,
  `0x40FED7`–`0x40FF0A`; a second bank from `0x59E768`,
  `0x4100B2`–`0x4100C9`). An entity counts when its flags `+0x58` have bit
  `0x20`, it is on the hero's plane, and the hero's clip is not `SPIN` or
  `TUMB` (unless the entity has `0x200000`) (`0x40FF07`–`0x40FF3C`), and its
  box overlaps the hero's (entity box mirrored when its flag `0x8` is set,
  `0x40FF42`–`0x41004F`). The loop is skipped while a death is in progress,
  while `0x59E938` ≠ 0 or `0x52C568` ≠ 0 (`0x40FE8F`–`0x40FEC9`). If the
  entity has flag `0x10000` and the hero is airborne, falling, and its feet
  were above the entity's top on the previous tick, it is a **stomp**:
  `0x412D90` bounces the hero (vy := −4.0) and plays sound 2
  (`0x40FFB6`–`0x410092`). Otherwise the hero is **hurt**:
  `0x412E30(entity x)` (`0x41009A`).
- **The hurt routine `0x412E30` [V].** No effect while dying, while
  `0x59E938` ≠ 0, while `0x59F174` is set or with state `0x20000`
  (`0x412E30`–`0x412E65`). Otherwise state `|= 0x3`. **Without** the power-up
  (`0x52C570` = 0 and `0x59E944` = 0): a death — death timer `0x59C708` := 300,
  `0x59E938` := 1000, vy := −4.0, sound `0x20` (`0x412E9F`–`0x412ECC`).
  **With** it: the power-up is lost (`0x42E850`), sound `0x22`,
  `0x59E938` := 180, vy := −5.0 (`0x412EDB`–`0x412F14`). Both knock the hero
  2.5 px/tick away from the source's x unless state `0x200`
  (`0x412F1E`–`0x412F3C`). While `0x59E938` > 0 the input is cleared and it
  counts down by 1 a tick (`0x4100D0`–`0x4100E7`). `0x52C570` is set by
  picking up an `Items` `HELM` (`0x42C8FF`, §2.12.c), so the power-up is the
  helmet [V]; `0x59E944` is [H]. Other callers of `0x412E30`: `0x41E0D4`,
  `0x41F849`, `0x428ED1` — by address range the `Flue` (16), `Slim` (22) and
  `Boul` (59) handlers, none placed in L1 [V by address range]. Direct writers
  of the 300 death timer: `0x410216` (the pit, below), `0x412EAE`, `0x41BE99`,
  `0x41C0F2`, `0x41C3E3` [V]; by address range the last three lie in the
  `Airs` (7: `0x41BE99`, `0x41C0F2`) and `Forc` (8: `0x41C3E3`) handlers, none
  placed in L1 [V by address range].
- **The pit [V].** In the player update (`0x4101B4`–`0x41025A`): when state
  `0x200` is clear, vy ≥ 0 and hero y − camera top (`plane+0x8`) > view height
  (`0x464424` = 240 [M]) + 60 — i.e. the feet are **more than 60 px below the
  bottom of the view** — the hero dies: death timer 300, `0x59E938` := 1000,
  vy := −6.0, sound `0x20`, the power-up is dropped. In a `BONUS`-world
  section (world index 5) the same fall instead ends the level and returns to
  `MAP` (`0x4101D3`–`0x41020A`) [V]. **So the original has a pit and no solid
  floor under the plane** — the engine's solid bottom border (plan 47 G7) is
  not the original's [derived].
  **Exact trigger and what it reads (FL92, 2026-12-15) [V].** `0x410103`–`0x4101C0`:
  `d = [0x59F240] − [plane + 0x8]` (both **integers**: `0x59F240` is the high word of
  the 16.16 y, stored at `0x410C0A`–`0x410C11`, i.e. floor(y); the plane is the hero's,
  `[0x498F1C]`; `+0x8` is the camera top the camera code writes, §2.11.f) and fires
  when `d > [0x464424] + 0x3C` (`0x4101B6`–`0x4101C0`, `jle` skips: strictly greater)
  **and** `[0x59F250]` (vy, 16.16) ≥ 0 (`0x4101C6`–`0x4101CD`, `jl` skips). `0x464424` =
  240 and `0x464420` = 160 are initialised data and **nothing in the program stores to
  them** (no store to either address in a full disassembly) [V by scan]: the 60 is a
  literal (`0x3C`), the view height a constant. The test reads **no** other variable:
  not the level, not the hurt timer `0x59E938`, not the death timer `0x59C708`, not the
  helmet, not what the hero stands on — it is reached on every hero tick unless the
  water branch (state `0x200`, `0x41011A`) is taken instead. Standing on an object
  (§2.39) is not read either: the object has to stop the fall (vy ≥ 0 fails once it is
  carried, the carrier's effect on vy is §2.39's) before the line is reached; nothing
  in this test holds the hero up. The terrain probe `0x413B90` (the plane's tile rows,
  for the path with `[plane+0x48]` = 0 and world kind ≠ 6, `0x413BB3`–`0x413BCA`; the other
  path `0x413D19` was not read [H]) returns the "no floor" value 20000 (`0x4E20`) for
  any row at or beyond the plane's height in px and for y < 16 (`0x413BD4`–`0x413BDE`,
  `0x413C3A`–`0x413C5C`) [V]. So below the plane the terrain gives no floor: no clamp, no
  stop. **Between ticks:** the check runs
  once per tick, **before** the hero's gravity and move (`0x410B27`–`0x410BCF`, `0x410C11`),
  on the y and the camera the **previous** tick left; the fall speed is capped at 6.0
  px/tick (`0x410BB3`–`0x410BCF`; 1.0 in the helmet float, `0x410B95`–`0x410BB1`), so the
  first tick that sees `d > 300` sees it by **0 to 5 px** over the line when the fall is at
  the cap (d ∈ 301…306) and by exactly 1 when it is slower [derived]. No
  position is clamped or reset when it fires. **Camera at that moment [derived from the
  rule of §2.11.f, V].** The camera's vertical clamp is plane `+0x32` = height_px − 240
  (`0x4122A3`–`0x4122B7`, §2.11.f) = **C**; its view bottom (cam + 240) therefore never
  passes the plane's bottom edge, and the view's vertical speed settles at
  1/16 of the error per tick, so in a steady 6 px/tick fall the camera lags the feet by
  96 px beyond the 160 px anchor (d ≈ 256) — **short of 300**. The trigger can therefore
  only be reached with the camera **pinned at C** (target camera top feet − 160 ≥ C once
  the feet are below C + 160 = height_px − 80; the camera then stays on C because its
  target keeps pointing down). A scratch model of the rule (hero falling from rest, gravity
  0.375/tick to 6.0, `0x410BB3`–`0x410BCF`) fired with the camera on C in every start
  tried (feet 8, 40, 100, 200, 400 px above the plane bottom; the model is not in
  the repo) [derived]. With the camera on C the trigger is
  **feet y > height_px + 60**, i.e. `y − height_px ∈ 61…66` in a normal fall — "60 px
  below the **plane** bottom" and "60 px below the **view** bottom" are the same line in
  the original (view bottom = plane bottom while pinned). **What the engine's rule
  (`_check_fail`: box bottom ≥ height_px) gets wrong is therefore the 61–66 px, not the
  reference (view vs plane)** [derived]. The pad's look-down/up bias (§2.11.f, Page
  Up/Down) shifts the camera's *target*, never the clamp, so it cannot move the line.
  Not read: the shake `0x59E93C` adds an offset to the camera top for one tick
  (`0x412252`–`0x412269`); no source in L1 [H]. Grades in short: addresses,
  strict `>`, the vy test, 240/60/160 constants **[V]**; "camera pinned at C when it
  fires" and the 61–66 px range **[derived]**; the scratch model **[derived, not reproduced
  against a recording]** (the capture has no pit, §2.22.e).
- **Water [V].** With state `0x200` (set at `0x431C89`, inside the code of the `Water` handler, name index 81, `0x4317F0` [V by address range])
  the threshold is 30 px below the view (`0x41011A`–`0x410126`) and the life
  is taken at once, without the death timer (`0x410160`–`0x410166`), then the
  transition starts or, with no lives and no credits, the game-over banner.
  **Drowning is real and read (§2.41.f): the capture at 32 px below the surface, the 120-tick
  breath, the input lock, one jump out; the death below is reached only ≥ 172 ticks after a
  capture in 0.2 [derived].**
- **The death timer [V].** `0x59C708` counts down once a tick
  (`0x41025F`–`0x41026D`). At **250** (50 ticks after the hit): state
  `|= 0x10`, `0x42FFB0` on the hero (the `PLOP` burst and 96 confetti particles,
  §2.22 — not a clip of the hero), entity flag `0x4` (the hero is no longer drawn, §2.22.a),
  and **lives − 1** unless state `0x40000000` (`0x4102AA`–`0x4102FB`). At
  **150**: with lives = 0 and credits = 0 the game-over banner `0x427940(2)`,
  else the `−64` transition (`0x410272`–`0x4102A0`). The transition then
  rebuilds the level (64 ticks) — **214 ticks from the hit to the respawn**
  [derived]. While dying, gravity is 0.125/tick clamped at 6.0
  (`0x410B27`–`0x410B50`). **The lives decrement sites are `0x410166` and
  `0x4102FB`**, nowhere else (the other writers: reset `0x40EE06`, selector
  `0x417C49` and password `0x417A4E` set it, the continue handler sets 0 at
  `0x4245C5` and −1 at `0x42463F`, `0x42B0C3` sets 3, and `0x40F775`,
  `0x42CA3D`, `0x42CAD1` add 1 up to 30) [V].
- **Game over and the spent credit [V].** Lives 0 and credits 0: banner kind 2
  (`0x427A4D`) sets the title flag and `0x52C59C` → the selector resets the
  game (`0x417C27`) → `TITLE`. Lives 0 and credits > 0: the rebuild `0x40F670`
  calls `0x40EC40(0)`, which with lives = 0 scans **only plane slot 19** for
  the entry point (`0x40EC5B`–`0x40EC6E`) — the continue screen [H: which file
  supplies slot 19 is not traced]. The continue handler (index 42, `0x424500`)
  raises banner kind 5 (clip `CONT`), sets lives := 0, shows the credit count,
  and when the hero lands sets **lives := −1** and `0x52C59C`
  (`0x42462B`–`0x424649`). A lift (the rule in §2.10.b, with lives < 0) then
  decides — that the screen carries two of them is [H], the plane was not read:
  a lift at x < 160 (`0x42B0A4`–`0x42B0CE`) **spends a credit**: credits − 1,
  lives := 3, `0x52C59C` := 0, `0x59C748` := 1 — the rebuild then skips the
  sub-level advance and **restarts the same section and sub-level from its
  `Start`** (`0x40F706`–`0x40F72D`; `0x40EC40(0)` resets the `Revive`s). A lift
  at x ≥ 160 leaves `0x52C59C` set with lives −1 → the selector resets the game
  → `TITLE`. Which lift reads "yes" and which "no" is [H] (clips set at
  `0x42A90C`–`0x42A922`). **The only credit decrement is `0x42B0CE`** [V].

### 2.11 Backdrop, palette and camera (2026-11-25, FL3)

Recovered by a read-only objdump pass over `LOMAX.EXE` for the first-level plan
([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md), FL3;
Q44, Q45; risk R2). Grades and the reproduce convention are those of §2.10:
**[V]** an instruction in `LOMAX.EXE` carries it, **[M]** measured by running a
command on the user's install, **[H]** guess / interpretation, **[derived]**
arithmetic on graded numbers. The rules below come from the code, so the console
video/screenshot (plan 47 D4) is not needed for them.

**Reproduce.** The scripts are scratch files outside the repository and are not
committed; run them against the user's install (`$LOMAX_GAME_DIR` = install dir,
`$EXE` = its `LOMAX.EXE`):

```
objdump -d -M intel --no-show-raw-insn "$EXE" > /tmp/fl3/lomax.asm
python3 -I tables.py "$EXE"                                   # 89 names -> handler VAs (0x464650 / 0x4647B8)
python3 -I bytes.py "$EXE" 464b28 8 u16                       # plane depth table -> 144 64 32 16 0 0 0 0
python3 -I bytes.py "$EXE" 464b48 8 i16                       # sprite depth offsets -> 3 4 8 10 12 14 6 2
python3 -I bytes.py "$EXE" 4643c0 13 u32                      # default key table (DirectInput codes)
python3 -I bytes.py "$EXE" 466458 4 u8                        # section 0 bytes +0x08..+0x0B -> 1 0 0 0
env PYTHONPATH=src python3 parallax_entries.py "$LOMAX_GAME_DIR" MEDIEVAL   # ScrollMap/Parallax/Birds/ForceScrolling placements
env PYTHONPATH=src python3 para_probe.py "$LOMAX_GAME_DIR" MEDIEVAL 0 11 12 13  # record index, W_A, clips, sprite sizes
env PYTHONPATH=src python3 chunks.py "$LOMAX_GAME_DIR" MEDIEVAL               # chunk order (CELL after all 17 HEADs)
env PYTHONPATH=src python3 pal_probe.py "$LOMAX_GAME_DIR" MEDIEVAL 0 11 12 13  # tile palette nibble per plane
env PYTHONPATH=src python3 colour_probe.py "$LOMAX_GAME_DIR" MEDIEVAL 12 0     # mean colour, engine rule vs original rule
env PYTHONPATH=src python3 sprite_pal.py "$LOMAX_GAME_DIR" MEDIEVAL 0 16 20 21 # ANIM palette field + mean colour
env PYTHONPATH=src python3 anim_fields.py "$LOMAX_GAME_DIR" MAIN MEDIEVAL BONUS ED HAUNTED MAP TITLE VILLAGE WEST  # ANIM palette field per world
env PYTHONPATH=src python3 sky_cover.py "$LOMAX_GAME_DIR" MEDIEVAL 16 160 128 0 -128  # tiled sky coverage of 320x240
env PYTHONPATH=src python3 head_cmp.py "$LOMAX_GAME_DIR" MAIN 0 MEDIEVAL 0    # slot-by-slot HEAD difference
```

Names table (from `tables.py`) [M]: `Forc` index 8 → `0x41C270`; `Bird` 83 →
`0x431110`; `Scro` 87 → `0x42B670`; `Para` 88 → `0x42D460`. (`Brid` 77 is a
different type.)

#### §2.11.a Plane records and draw order

- Plane records are `0x9C` bytes from `0x49B880`, **one per loaded `HEAD`, in
  file order** [V]: the loader discards `HEAD`/`TTAB`/`MAP`/`GNMY` of a plane
  whose bit is not in the sub-level's plane mask (second loader argument,
  `0x41496B`–`0x414997`; the file plane counter `[ebp-0x38]` still counts every
  `HEAD`, `0x41492D`), and the `HEAD` reader advances the record pointer by
  `0x9C` (`0x414E18`–`0x414E27`). So in L1 (section 0, sub-level 0, planes
  `[0, 11, 12, 13]`, plan 47 §1.2) record 0 = plane 0, 1 = plane 11, 2 = plane
  12, 3 = plane 13 [V rule; plane list M].
- Record fields used by this pass [V]: `+0x0` placement-list head (`0x42B696`);
  `+0x4`/`+0x8` scroll x/y in integer pixels (read `0x42B80A`, `0x42B839`; the
  camera writes the hero's plane, §2.11.f); `+0x10`/`+0x14` width/height in
  16-px cells (`0x414E4B`, `0x414E64`); `+0x30`/`+0x32` maximum scroll x/y
  (`0x40ECC2`, `0x40ECD4`); `+0x38` depth (`0x40F49D`); `+0x3C` zoom flag
  (`0x414ECF`/`0x414ED8`).
- **Depth** [V]: `0x40F420` gives every plane whose `+0x3C` is 0 the next value
  of the `u16` table at `0x464B28` (`0x40F494`–`0x40F49D`) = **144, 64, 32,
  16**, 0, 0, 0, 0 [M, initialised data], in load order. The zoom flag is set
  only when the section entry's byte `+0x0B` is non-zero
  (`0x414EA3`–`0x414EB4`); section 0's is 0 [M] → **no zoom in L1**, so L1's
  depths are plane 0 = 144, plane 11 = 64, plane 12 = 32, plane 13 = 16
  [derived].
- **Draw** [V]: `0x40CE80` queues a plane's blits in the bucket list
  `0x471B24[z+1]` (`0x40CE97`–`0x40CE9B`); the frame loop walks the 256 buckets
  from 0 upward (`0x404DA9`–`0x404EB3`, `add edi,4 / cmp edi,0x400`), so a lower
  depth is drawn first = further back.
- **Sprite depth** [V]: `0x416920`–`0x416982` returns plane depth + `i16` table
  `0x464B48[v]` for `v = entity+0x60` in 0..7, where `+0x60 = (placement flags
  >> 10) & 7` (§2.5). Table = **3, 4, 8, 10, 12, 14, 6, 2** [M]. (For v ≥ 8 it
  returns plane depth − v, for v < 0 it returns 248 − v [V].)
- **L1 back-to-front order** [V rule, derived values]: plane 13 tiles (16; they
  have no visible pixel) → plane 13's `Parallax` = the sky (16+3 = 19) → plane
  12 tiles (32) → the two `Birds` (35) → plane 11 tiles (64) → plane 0 tiles
  (144) with its sprites (144 + 2…14) → plane 0's own `Parallax` (flags
  `0x4C00` → v = 3 → 144+10 = 154), drawn **in front of** the playfield.
- **Backdrop planes wrap** [V]: the non-zoom plane blit takes column = (scroll
  x / 16) mod width and row = (scroll y / 16) mod height, with a fix-up for
  negatives (`0x40D2D8`–`0x40D337`), and fills until x < 320 (`0x40D3DD`) and
  y < 240 (`0x40D344`). This is needed: plane 11 is 592 px wide but scrolls to
  x = 1,424 [derived: 2,848 · 50 / 100].
- **No screen clear in L1**: a fill blit is issued only when bit 2 of the
  section byte `+0x08` is set or `0x4699FC` is non-zero
  (`0x404D1C`–`0x404D33`) [V]; section 0's byte is 1 [M]; that `0x4699FC` is 0
  in L1 is [H]. The tiled sky covers the whole 320 × 240 view (0 uncovered
  pixels, `sky_cover.py`) [M], so nothing shows through.

#### §2.11.b `ScrollMap` — per-plane scroll ratio (`0x42B670`; tick `0x42B790`; draw `0x42B7E0`)

- **Variant selection** [V] (`0x42B686`–`0x42B6F7`): key = sub-level
  (`0x4645BC`) + 10 · section (`0x4645C0`) + 11. A placement with flags bit 0
  (and its record's `W_A & 0xF` ≥ 1) is kept only if its 7th parameter p6
  equals the key; a placement without bit 0 is the default, and is removed
  (`0x412B80`, the entity release, which refuses the hero `0x59F200`) when the
  same plane holds a bit-0 placement of the same record whose p6 equals the key.
- MEDIEVAL's p6 values are 41, 42, 61 [M] = section 3 sub-level 0, section 3
  sub-level 1, section 5 sub-level 0 [derived] — exactly the sections that
  reuse planes 11–13 (plan 47 §1.2). L1 (section 0, keys 11–13 for its three
  sub-levels) therefore uses the defaults [derived]: plane 11 placement
  (53, 147) params `(0, 50, 0, 16, 0, 0, 0)`; plane 12 placement (33, 75)
  params `(0, 25, 0, 5, 0, 24, 0)` [M].
- Parameter → entity field [V]: p0 → `+0x84` = p0 · 655 (X drift in 16.16,
  ≈ p0/100 px/tick; `0x42B727`–`0x42B738`); p1 → `+0x88` X ratio in %
  (`0x42B742`); p2 → `+0x90` = p2 · 655 Y drift (`0x42B755`–`0x42B768`); p3 →
  `+0x94` Y ratio in % (`0x42B773`); p4 → `+0x80` = p4 << 16 X offset
  (`0x42B71A`–`0x42B721`); p5 → `+0x8C` = p5 << 16 Y offset
  (`0x42B748`–`0x42B74F`); p6 = the key above.
- Tick `0x42B790` [V]: `+0x80 -= +0x84`, `+0x8C -= +0x90`
  (`0x42B797`–`0x42B7B9`), and appends the entity to the list
  `0x52C4CC[++0x52C55C]` (`0x42B7C0`–`0x42B7CD`; the list's purpose is [H]).
- Draw `0x42B7E0` [V]: unless the entity's plane is the hero's plane
  (`0x42B802`), **plane.x = cam.x · p1 / 100 + offset_x**
  (`0x42B80A`–`0x42B82A`) and **plane.y = cam.y · p3 / 100 + offset_y**
  (`0x42B82D`–`0x42B849`), integer `imul`/`idiv` (truncating), where cam is the
  hero's plane record (`[0x498F1C]` +0x4/+0x8, §2.11.f) and offset is the
  integer part of `+0x80`/`+0x8C`. The zoom branch after it
  (`0x42B84C`–`0x42B8FD`) only runs when plane `+0x3C` ≠ 0.
- **L1 result**: plane 11 x = cam.x · 50/100, y = cam.y · 16/100; plane 12 x =
  cam.x · 25/100, y = cam.y · 5/100 + 24 [V formula, M params]. The hypothesis
  "the second `ScrollMap` parameter is a scroll ratio" is confirmed [V]: it is
  the X ratio in percent. With cam.x ∈ [0, 2,848] and cam.y ∈ [16, 400]
  (§2.11.f): plane 11 x 0…1,424, y 2…64; plane 12 x 0…712, y 24…44 [derived].
  Plane 11 is 320 px tall and plane 12 304 px, so y + 240 stays inside both: no
  vertical wrap is needed [derived].

#### §2.11.c `Parallax` — tiled sprite layers, and the sky (`0x42D460`; tick `0x42D600`; draw `0x42D6B0`)

- The handler sets the entity's clip to `PARA` (`push 0x50415241` + `0x416140`,
  `0x42D48B`–`0x42D497`) [V]. This is the `NMY` record's animation named
  `PARA`, not the `PARA` *chunk*, which the loader discards (§2.8).
- Parameter → field [V]: p0 → `+0x88` X period (0 = no repeat;
  `0x42D51E`–`0x42D522`); p1 → `+0x98` Y period (`0x42D552`–`0x42D556`); p2 →
  `+0x90` = p2 · 655, added to `+0x8C` every tick (`0x42D531`–`0x42D542`,
  `0x42D679`–`0x42D693`); p3 → `+0x94` X ratio % (`0x42D548`–`0x42D54C`); p4 →
  `+0xA0` = p4 · 655 Y drift (`0x42D565`–`0x42D57B`); p5 → `+0xA4` Y ratio %
  (`0x42D581`–`0x42D586`); p6 → `+0x80`, passed to the sprite draw `0x40C270`
  as its 4th argument (`0x42D514`–`0x42D518`, `0x42D887`–`0x42D89B`; **the
  blend byte, §2.42.g** [V code]); p7, only when the record's K ≥ 8, is added to y
  (`0x42D4A3`–`0x42D4B7`).
- Placement flags [V]: bit 0 (with the record's `W_A & 0xF` ≥ 1) adds a random
  sway (`0x42D4BB`–`0x42D4FA`, tick `0x42D60F`–`0x42D673`) — **a rotation, the
  3rd argument of `0x40C270`, not a horizontal shift (§2.42.g)**; bit 1
  (with `W_A & 0xF` ≥ 2) while `0x46441C` is 0 draws it 16 px higher
  (`0x42D5C0`–`0x42D5D9`, `0x42D77D`–`0x42D790`).
- Draw [V]: screen x = x (integer part of `+0x8C`) − plane.x · p3 / 100
  (`0x42D721`–`0x42D733`), reduced mod the X period (`0x42D735`–`0x42D742`); y
  the same with `+0x9C`, p5 and the Y period (`0x42D744`–`0x42D7A5`). The
  drift accumulator is reset to 0 whenever its integer part is a multiple of
  the period (`0x42D70D`–`0x42D718`, `0x42D753`–`0x42D75E`). It then draws the
  clip on a grid starting one period left and up and stepping by the periods
  across the view (`0x42D7F7`–`0x42D8B3`), skipping copies whose box falls
  outside x ∈ [−10, 330], y ∈ [−10, 250] (`0x42D7D6`–`0x42D7F2`; `0x464424` =
  240).
- **The sky (R2 resolved)**: plane 13's only placement is a `Parallax` at
  (0, 128), record 0, flags `0x4000`, params `(160, 128, −17, 0, 0, 0, 0)` [M].
  Record 0's `PARA` clip is one keyframe: sprite byte 17 = `ANIM` type_index 16,
  164 × 129 px, keyframe dy −128 [M]. So the sky is that sprite **tiled every
  160 × 128 px, fixed to the screen (both ratios 0), drifting left by 17/100 px
  per tick** (≈ 10 px/s at 60 Hz) [V rule, M params, derived speed]; flags bits
  0 and 1 are clear, so no sway and no lift [M]. The copies overlap by 4 px
  horizontally and 1 px vertically [derived] and cover the whole 320 × 240 view
  (0 uncovered px) [M]. Plane 13's tiles stay empty, as measured (plan 47
  §1.3). Plane 16 (section 1's backdrop) has three such `Parallax` placements
  (params `(384, 0, −17, 0, 0, 0, 0)`) [M], not part of L1.
- **Plane 0's own `Parallax`** (L1 playfield): placement (1252, 568), record 7
  (its `PARA` clip has three keyframes on sprite byte 18 = ANIM 17, palette
  field 5), flags `0x4C00` → depth 154, params `(1280, 80, 0, 150, 0, 150, 0)`
  [M]: copies every 1,280 × 80 px moving at 150 % of the camera, in front of
  plane 0 [V rule]. **It is drawn by the original, at depth 154 (in front of the hero):
  a foreground beanstalk strip (§2.42.g, S0-12); 0.1's three playfield placements are
  the same strip (period 640, y ratio 120 %) and two blended light shafts.**

#### §2.11.d `Birds` (`0x431110`; tick `0x431140`)

- Spawn sets x = −1000 (`0x43111D`–`0x431132`) so the first tick re-seeds it;
  the placement's x/y are never used [V].
- Tick [V]: when x − plane.x > 420 or < −100, or y − plane.y < −20
  (`0x431163`–`0x431183`), it re-seeds: clip `EINS` or `ZWEI` at random
  (`0x431189`–`0x43119F`); vx = `0xA000` + (rand & 15) · `0x800` = 0.625…1.094
  px/tick (`0x4311AE`–`0x4311BE`) [V, derived range]; entering from the left at
  x = plane.x − (20 + rand & 31), or (when rand & 4) from the right at x =
  plane.x + 320 + (20 + rand & 31) with vx negated and flag `0x8` (mirrored,
  §2.12.a) set (`0x4311C1`–`0x431227`); y = plane.y + 70 + (rand & 63)
  (`0x43122A`–`0x43124F`); vy = −(rand & 31) · 256 = 0…−0.121 px/tick
  (`0x431251`–`0x43126B`) [derived range]; then it integrates x/y
  (`0x431277`–`0x431298`). `0x43AAD0` is the random source; it is the MSVC
  runtime LCG (FL24, §2.19.f) [V].
- The full per-tick rule, the sprites and the video check are in §2.19.b (FL24).
- L1: two `Birds` placements in plane 12 [M] → two birds at depth 35 in
  plane-12 coordinates, so they scroll with plane 12 [derived]; clips
  `EINS`/`ZWEI` = sprite bytes 21/22 (ANIM 20/21, 8 frames each, palette field
  7) [M].

#### §2.11.e Palettes: why the islands came out teal

- **Which HEADs load palettes** [V]: the `HEAD` reader writes the palettes into
  one global set of ten BITMAPINFOs at `0x471B28` + n · `0x528` (biSize `0x28`
  stored at `0x414FA4`; 8 bpp at `0x414FCF`; loop `0x414F12`–`0x4150AA` up to
  `0x474EE0`) **only when the `HEAD`'s file plane bit is in the section's third
  loader argument `A`** (`[ebp+0x10]`, `0x414EE9`–`0x414EF6`); `MAIN` HEADs
  always load (`0x414EE2`–`0x414EE7`). Every qualifying `HEAD` overwrites all
  ten slots. This settles the meaning of plan 47's field `A` (section `+0x04`):
  it is the palette-source plane mask [V]. Section 0 has A = `0x7` and
  sub-level 0 does not load planes 1 and 2, so **L1's palette set is HEAD 0's
  ten slots** [V rule, M A].
- **A clip's layers may use different slots** [V]: `Classic` `CLA6` has 24 keyframes = 12 poses of two layers, umbrella slot 8 and body slot 7; `CLA1`-`CLA5` and `Lemming` `PLOP` are slot 7, `EINS`/`ZWEI`/`DREI` slot 9 (all single-slot). Each layer is drawn through its own keyframe's slot.
- **Colour conversion** [V]: red and blue fields are swapped in place
  (`0x414F24`–`0x414F51`), then each entry is stored as an RGBQUAD whose
  rgbBlue is bits 0–4, rgbGreen bits 5–9 and rgbRed bits 10–14 of the file word
  (`0x41500A`–`0x415060`), each 5-bit field expanded as (c << 3) | 7
  (`0x415030`–`0x415054`). Entry 0 is forced to `0x7FFF`
  (`0x41500D`–`0x415011`) and a real `0x7FFF` becomes `0x7FFE`
  (`0x415017`–`0x415026`). (The engine expands with bit replication,
  (c << 3) | (c >> 2): at most 7 apart per channel [derived].)
- **Which slot a tile uses** [V]: `CELL` follows all 17 `HEAD`s in `MEDIEVAL`
  [M], and the `CELL` reader builds every plane's tile cache through `0x4154B0`
  (called at `0x414C0E`) only then. Each 16×16 tile is converted through
  BITMAPINFO[n], n = the palette nibble (flag bits 8–11) of the record's last
  non-empty cell (`0x41561D`–`0x415629`, used at `0x415AD9`–`0x415B5F`; the
  conversion is a plain copy, `0xCC0020` at `0x415B39`). So **a tile's colours
  = the global set's slot n, n = its own nibble** — this answers Q8's open
  nibble→slot mapping.
- L1 nibbles [M] (`pal_probe.py`): plane 0: 1 on all 2,668 non-empty cells;
  plane 11: 2 on all 323; plane 12: 3 on all 212; plane 13: none (all 300
  empty).
- **Why teal** [M] (`colour_probe.py`, mean of the drawn pixels): plane 12
  (37,748 px) under the engine's rule (its own HEAD 12, slot 1) is RGB
  (37, 79, 71), hue 169°, lightness 0.23 — dark teal; under the original's rule
  (HEAD 0, slot 3) it is RGB (125, 141, 163), hue 215°, lightness 0.56,
  saturation 0.17 — a pale blue-grey, which matches the reference's pale
  islands. Plane 11 (60,116 px): (24, 37, 16) hue 97° vs (55, 71, 74) hue 189°.
  Plane 0 (466,757 px): (39, 54, 30) under both — the playfield is unaffected.
  So the teal is a **palette-selection difference (wrong HEAD and fixed slot
  1), not a blend, a fog or a different palette slot in the data** [V
  mechanism, M colours]; the measured colours need no blend to explain the
  reference.
- **Sprites carry their slot in the ANIM header** [V]: the `ANIM` reader stores
  `flags & 0x7FFF` at the chunk record `+6` (bit 15 → the packed flag at `+8`)
  (`0x414B1D`–`0x414B32`); `0x415DD0` passes `+6` as the decompressor's 4th
  argument (`0x415DFD`–`0x415E0C`), and `0x415E30` converts the frame through
  BITMAPINFO `0x471B28` + that · `0x528` (`0x415FD5`–`0x415FEF`). The
  conversion runs at load (`0x415DD0` is called from the `ANIM` reader at
  `0x414BDD`/`0x414BEF`), with the palette set current at that moment [V].
- Measured fields [M] (`sprite_pal.py`): the sky sprite (MEDIEVAL ANIM 16) →
  slot 4; under HEAD 0 slot 4 its mean colour is RGB (160, 192, 237), hue 215°,
  lightness 0.78 — light sky blue, 20,480 of 21,156 px opaque. Birds (ANIM 20,
  21) → slot 7. The hero (`MAIN.WLD` ANIM 26 and 32) → slot 0; across all 566
  `ANIM` chunks the field is 0–9 and varies per chunk (`MAIN`: 95 of 148 carry
  0), so the slot is per chunk (§2.6), so the engine's fixed
  `SPRITE_PALETTE_SLOT = 0` is right for the hero's chunks only (placed and entity
  sprites now use the field, see the engine note after §2.6's slot paragraph). Which HEAD colours
  `MAIN`-bank sprites — `MAIN`'s own (loaded by `0x40836A`, with `MAIN`
  palettes always loading) or the level's — is new **Q53**; `MAIN` HEAD 0 slot
  0 and `MEDIEVAL` HEAD 0 slot 0 differ in 9 of 256 entries [M].

#### §2.11.f The camera (`0x4120B2`–`0x4122B7`, in the hero tick) and `ForceScrolling`

- The camera is the hero's plane record [V]: `0x40F856`–`0x40F87C` points
  `0x498F1C` at `0x49B880` + `0x9C` · (spawn plane), and the camera writes its
  `+0x4` (x) and `+0x8` (y), integer px.
- Level start [V]: cam.y = hero_y − 160 (`0x40FA67`–`0x40FA8C`, `0x464420` =
  160 [M]); vertical speed `0x59E78C` = 0 (`0x40FA8F`); forced-y word
  `0x52C588` = sentinel `0xFF439EB2` (`0x40FAE1`). The level build `0x40F856` runs
  straight-line to `0x40FAEB`. It first places the hero provisionally at x = 160
  (`0x40F8B9`) and y = the floor probe `0x413B90` from (160, 32)
  (`0x40F8C3`–`0x40F8DB`); `0x40FA85`–`0x40FA8C` then sets cam.y = that
  provisional y − 160. Only after that does `0x40FB45` call `0x4123A0`, which
  runs the spawn pass `0x4126A0` (call at `0x412423`), where the `Start` handler
  moves the hero (§2.10.c). So in the first ticks cam.y eases from the
  provisional value toward the `Start` position, while cam.x snaps on the first
  tick (no smoothing). The provisional y in L1 was not measured [H].
- Per tick, in this order [V]:
  1. If `0x52C588` ≠ `0xFF439EB2`, cam.y = `0x52C588`
     (`0x4120B7`–`0x4120DD`; it undoes the shake below).
  2. Hero state bit `0x80` skips the whole update (`0x4120E0`–`0x4120E7`).
  3. **Horizontal**, unless hero bit `0x20` (`0x4120ED`): **cam.x = hero_x −
     160** (`0x4120F1`–`0x412102`), then < 0 → 0 (`0x412111`–`0x412115`), >
     plane `+0x30` → plane `+0x30` (`0x41211D`–`0x41212A`). **No dead zone, no
     lead, no smoothing.**
  4. **Vertical target speed** t = (cam.y − bias − hero_y + 160) · 65536 / 16
     (`0x41212C`–`0x41215E`): the error divided by 16, as 16.16 px/tick; bias =
     `0x52C590`.
  5. The speed v (`0x59E78C`) moves toward t by `0x4000` (0.25 px/tick per
     tick), or by `0xC000` (0.75) while v has the opposite sign, and never
     passes t (`0x412161`–`0x4121C1`).
  6. Unless hero bit `0x40` (`0x4121C6`–`0x4121CD`): cam.y −= v, kept in 16.16
     at `0x52C5BC` with the integer in `0x52C5BE` (`0x4121CF`–`0x4121EA`).
  7. **Shake** while `0x59E93C` ≠ 0: on even frames a random offset of
     ((rand & 15) + 15) · counter / 64 (negated, and the counter decremented,
     on frames where frame-counter bit 1 is set; `0x4121EC`–`0x412237`) is
     added to cam.y after saving cam.y to `0x52C588` (`0x412252`–`0x412269`);
     at 0 the sentinel is restored (`0x412246`). Who sets `0x59E93C`: the
     **`Falling tree`** sets it to 10 at its first landing (`0x429475`, §2.40.e) and the
     `Ballon`'s bomb to 6 (`0x4298C0`, at its explosion, §2.42.e); no writer in 0.0. **FL93 (§2.46.d) lists all fourteen
     store sites and specifies the effect (vertical only, +A, +A, −B, −B, decaying over 36–39
     ticks; the HUD does not move).**
  8. **Clamp y**: < 16 → 16 (`0x41226B`–`0x41227B`; 32 when zoomed,
     `0x412281`–`0x412298`), > plane `+0x32` → plane `+0x32`
     (`0x41229E`–`0x4122B7`).
- **Bias** (`0x40FCF7`–`0x40FD37`) [V]: −40 while hero bit `0x2000000`;
  otherwise +40 while pad bit `0x0001`; otherwise −40 while pad bit `0x0004`;
  otherwise 0. The pad word `0x464434` is built in `0x416660`–`0x416803` from
  the key table at `0x4643C0`, whose initialised DirectInput codes are [M]: 203
  → `0x8000`, 205 → `0x2000`, 200 → `0x1000`, 208 → `0x4000`, 17 → `0x0040`,
  18 → `0x0020`, 16 → `0x0080`, 57 → `0x0100`, 157 → `0x0008`, 31 → `0x0010`,
  **209 (Page Down) → `0x0001`**, **201 (Page Up) → `0x0004`**, 25 →
  `0x0800`. So Page Down lowers the view by 40 px (look down) and Page Up
  raises it (look up) [V for the bits, M for the default codes; the
  keys are remappable through the `Controls` profile section, §2.28.a [M]]. The bit layout is the PlayStation
  pad's (up `0x1000`, right `0x2000`, down `0x4000`, left `0x8000` from the
  arrow keys' codes 200/205/208/203) [M].
- **Clamps** (`0x40ECB7`–`0x40ECD4`) [V]: plane `+0x30` = (width_cells − 20) ·
  16 = width − 320, plane `+0x32` = height_cells · 16 − 240. L1 plane 0
  (198 × 40 cells): **cam.x ∈ [0, 2,848], cam.y ∈ [16, 400]** [derived].
- **The rule in words**: horizontally the view is locked to the hero, feet
  origin at screen x 160, except within 160 px of the plane's ends; vertically
  it eases toward keeping the feet at screen y 160 − bias (two thirds of the way
  down a 240-line view), closing 1/16 of the error per tick with the speed
  change capped at 0.25 px/tick per tick (0.75 when reversing); y never goes
  above 16 [V].
- **In the engine (plan 47 G9, FL12)** [V rule]: `CameraRig` in `engine/state.py`
  implements steps 3–6 and 8 in 16.16 (feet origin `int(x + w/2)`, anchors `vw//2`
  and `(2·vh)//3`, so other viewports work; a level shorter than the view clamps
  y at 0), ticked after the player step and snapped at state creation and respawn.
  Residual `[H]`: the original's provisional start y (the engine snaps to
  feet − 160 at the real spawn); the pad bias (Page Up/Down are not bound in
  `Input`, so bias = 0); shake (no known source, L1 has none) and
  `ForceScrolling` (L1 has none) are not implemented; the frame order of camera
  vs backdrop draw (the engine draws against the post-tick camera).
- **`ForceScrolling`** (`0x41C270`; tick `0x41C2E0`) [V]: spawn stores the
  target speed p0 · 655 (p0/100 px/tick) at `+0x80` (`0x41C28B`–`0x41C29C`), the
  hero's vx as the current speed `+0x84` (`0x41C2A2`–`0x41C2A7`) and cam.x in
  16.16 at `+0x88` (`0x41C2AD`–`0x41C2B9`), and sets hero bits `0x28000020`
  (`0x41C2BF`–`0x41C2CB`), whose `0x20` turns off the horizontal follow and its
  clamp. Each tick the speed approaches the target through
  `0x413A80(speed, target, 0x1000)` (`0x41C2E1`–`0x41C300`; the step size is
  [H]); unless the death timer `0x59C708`, `0x59F174` or `0x59E75C` is set,
  cam.x advances by exactly 1 px when the speed equals the target, otherwise by
  the speed (`0x41C306`–`0x41C35A`); the hero is pushed to stay within screen x
  16…304 and its vx clamped to the scroll speed at those edges
  (`0x41C35D`–`0x41C3BA`); hero x − cam.x < 20 while `0x59E950` = 2 kills the
  hero (death timer 300, vy −5.0; `0x41C3BF`–`0x41C428`) — crushed by the scroll
  is the reading [H]. In `MEDIEVAL` it is placed only in plane 10, with p0 = 100
  (1 px/tick) [M]; **L1 has no `ForceScrolling`, so no autoscroll** [M].

**What stays open.** [H]: (`Parallax` p6 = the blend byte and what plane 0's
`Parallax` shows: answered in §2.42.g); the purpose of the `ScrollMap` list `0x52C4CC`;
whether the backdrop draw (which reads the camera) runs before or after the
camera update within a frame (a one-frame lag); who sets hero bits
`0x20`/`0x40`/`0x80`/`0x2000000` besides `ForceScrolling`, and the shake
counter `0x59E93C`; Q53. Builders (FL9, FL12) take the ratios, order, sky
source, palette rule and camera rule from here.

### 2.12 Placed objects of L1 and the HUD (2026-11-25, FL4)

Recovered by a read-only objdump pass over `LOMAX.EXE` for the first-level plan
([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md), FL4;
Q46, Q47; AC5, AC6, AC11). Grades and the reproduce convention are those of
§2.10. L1 = `MEDIEVAL` section 0 sub-level 0, playfield plane 0. The
`Henchlemming`'s behaviour is §2.13 (FL4b); here it is only classified.

**Reproduce.** Scratch files outside the repository, not committed:

```
objdump -d -M intel --no-show-raw-insn "$EXE" > /tmp/fl4/lomax.asm
python3 -I tables.py "$EXE"                                   # 89 names -> handler VAs, sorted by VA (gives each handler's address range)
env PYTHONPATH=src python3 names15.py "$LOMAX_GAME_DIR"         # plan 47 §6 script C + handler VA + placements (x, y, flags, params)
env PYTHONPATH=src python3 l1_types.py "$LOMAX_GAME_DIR"        # placement -> NMY record index -> its clips
env PYTHONPATH=src python3 gen_chain.py "$LOMAX_GAME_DIR"       # bit-15 placements and each Generator's chain
env PYTHONPATH=src python3 hud_clips.py "$LOMAX_GAME_DIR" MAIN Display Icons Items Krug Trapdoor   # keyframes, offsets, sprite sizes
env PYTHONPATH=src python3 poses.py "$LOMAX_GAME_DIR" MEDIEVAL Jumppad            # pose count (keyframes with flag 0x80)
env PYTHONPATH=src python3 hud_boxes.py "$LOMAX_GAME_DIR"       # screen boxes of the HUD draw calls [derived]
python3 -I bytes.py "$EXE" 46441c 1 u32                       # -> 0
python3 -I bytes.py "$EXE" 466818 6 tag                       # -> VIER FUNF SECH EINS ZWEI DREI
python3 -I bytes.py "$EXE" 466830 6 hex                       # -> 0x49c4c0 0x59f1e0 0x59f320 0x46abb8 0x4777d4 0x52c544
python3 -I cstr.py "$EXE" 466920 4669d0 466974 466904 4669b4 4669c0 466984   # Display Icons Items Krug Trapdoor Inserts Classic
```

#### §2.12.a How a placed object lives (the shared machinery)

- **Dispatch [V].** The spawn pass `0x4126A0` turns a placement into an entity
  and calls the type's init through `0x4647B8[index]` (`0x4127CE`). An init sets
  the update pointer `+0x18`, optionally a draw pointer `+0x1C` (0 = the default
  draw, `0x40C270(entity, 1000, 0, 0)`, `0x40F3A1`–`0x40F3AB`) and forces a clip
  with `0x416140(entity, tag)` (the tag is the byte-swapped four-letter name
  pushed as an immediate).
- **Entity flags `+0x58` [V]**, read by the shared code: bit `0x4` — not drawn
  (the update loop leaves it out of the draw mask, `0x40EF89`–`0x40EF90`); bit
  `0x2` — not updated unless bit `0x4000000` (always updated) is set
  (`0x40EF6D`–`0x40EF84`); bit `0x40` — drawn in **screen coordinates**, the
  camera is not subtracted (`0x40C50C`–`0x40C52F`); bit `0x8` — mirrored; bit
  `0x20` — hurts the hero on contact (§2.10.d, `0x40FF07`); bit `0x10000` — can
  be **hit** (below). Removal `0x412C50` sets `0x6` (`0x412D00`–`0x412D03`).
- **When a placement spawns [V].** At level build `0x4123A0` spawns every
  placement whose flags have `0x4000` (`0x412411`–`0x41242F`; in L1: `Start`,
  `Music` `0x4001`, `Parallax` `0x4C00`). The windowed spawn `0x412450` spawns
  the rest as the camera nears, but **skips placements with flag `0x2000`**
  (`test [node+0x11], 0x20` at `0x4125A0`) and those already spawned
  (`0x4125AA`). So placement flag `0x2000` means **"spawned only by a
  trigger"** — in L1 by a `Generator` (`0x42D22F` calls `0x4126A0`). Plan 47
  §1.4's reading of the `Henchlemming`'s `0x2000` as "an initial facing [H]"
  does not hold; the plan file is not edited by this pass.
- **Contact tests [V].** `0x414390` — the hero's box overlaps the entity's box
  (same plane, no death in progress). `0x413510` — the entity is a
  **platform**: the hero lands on its top and `0x59C744` := the entity
  (`0x41368F`; the whole claim, the carry and the hero's side are §2.39). `0x413E40` — the entity is **hit**: true if `+0x58` has
  `0x20000` (set by a projectile through `0x414130`, `0x41423F`), or it has
  `0x10000` and the hero's current clip is `SPIN` or `TUMB`
  (`0x413E97`–`0x413EA3`) and the boxes overlap. Plan 47 revision 3 (D7)
  brings `SPIN`, the helmet throw and `TUMB` into scope; they are specified in
  §2.14.
- **Helpers [V].** `0x4162D0(name)` finds a record by name in the `MAIN.WLD`
  bank (`or 0x100`, `0x4162E9`) — `Krug`, `Trapdoor`, `Display`, `Icons`,
  `Inserts`, `Classic` are `MAIN` records; `0x4160E0(clip)` counts a clip's
  poses (keyframes with flag `0x80`); `0x4161B0` advances the 8.8 pose position
  `+0x6A` by `+0x68` and returns 1 when it wraps; `0x412B50` moves an entity to
  another slot bank (copies it, removes the original) — what the bank changes
  is [H].
- **Shared enemy-defeat routine `0x42CD00`** ([V] writes; the `Henchlemming`'s use: §2.13.g):
  spawns a `Classic` lemming (`MAIN` record, clip `CLA1`;
  `0x42CD06`–`0x42CD54`), adds 1 to the freed-lemming counter `0x52C5A8` — at
  50 it sets the bonus flag `0x59C718` and resets the counter to 0
  (`0x42CD1B`–`0x42CD37`) — sets the HUD flash timer `0x52C700` := 60
  (`0x42CD3C`), and drops one coin when the enemy's x is odd
  (`0x42CDE4`–`0x42CDED`). Callers: `0x41F878`, `0x42030D`, `0x420A1C`,
  `0x421A4E`, `0x42DDF4` (the `Henchlemming`), `0x42E06F`, `0x42E386`,
  `0x42E5C8` — by address range the `Slim`, `Cowb`, `Drac`, `Were`, `Henc`,
  `Barr`, `Muta`, `Zomb` handlers [V by address range]. The lemming's own
  behaviour (update `0x42CE30`: walk, hops, the umbrella leave), the HUD
  thumbs-up and the exact coin rule: §2.23 (FL33).

#### §2.12.b The 15 names: role, idle clip, contact, visibility

| Name (count) | Index → handler | Role | Idle clip | At contact | Drawn? | Grade |
|---|---|---|---|---|---|---|
| `Beestjes` (19) | 52 → `0x4270A0` | ambient critter (a bug is the reading [H]) | `EINS` or `DREI`, by bit 0 of `0x43AAD0` (`0x4270B2`–`0x4270C8`) | walks at ±0.125 px/tick (`0x2000`, `0x4270D5`–`0x4270E0`) and turns on random timers (`0x42724F`–`0x42726D`); when the hero touches it (`0x414390`, `0x4271D5`) it switches to `ZWEI` (from `EINS`) or `VIER` (from `DREI`) and flies off at vy −1.0…−0.758 px/tick (`(rand & 31) << 9` − 1.0; corrected by FL24, §2.19.c) (`0x42728B`–`0x4272F6`; flight `0x427176`–`0x4271AC`). No `0x20`/`0x10000`: harmless | yes, default draw | [V] |
| `Henchlemming` (8) | 84 → `0x42DD70` | **enemy** | `STAY` (`0x42DD82`); mirrored when x & `0x10` (`0x42DDA8`–`0x42DDAF`) | `+0x58` gets `0x20` (hurts the hero, §2.10.d) and `0x10000` (can be hit; stomp per §2.10.d) (`0x42DD7F`–`0x42DD90`); behaviour, contact and defeat: §2.13. The placement at (1018, 320) has flag `0x2000` and is spawned only by the `Generator` at (1231, 336) [M] | yes | role [V]; behaviour §2.13 |
| `Rope` (5) | 67 → `0x429F60` | **climbable rope** | `ROPE`; draw `0x42A280` paints keyframe 0 p1 times stepping y by 32, then keyframe 1 (`0x42A292`–`0x42A2D9`); the tip is drawn after `y -= 0x20`, i.e. at +32·(p1 − 1) plus its own dy [V] | length = p1 · 32 px (`0x429F9A`–`0x429FA1`). Grab `0x413D60`: hero airborne, \|hero x − rope x\| ≤ 2 and rope y + 20 ≤ hero y ≤ rope y + length + 20 → hero x := rope x, vx = vy = 0, state \|= `0x1010` (`0x413DAC`–`0x413E05`). Then (update `0x42A000`) input `0x1000` (Up) climbs and `0x4000` (Down) descends 1 px/tick within that span, leaving the bottom releases (`0x42A0D3`–`0x42A161`); the jump input releases with vx ±2.0 (`0x42A06E`–`0x42A0C9`), being hurt releases (`0x42A019`–`0x42A04F`); 10-tick re-grab delay (`+0x80` := 10). L1 p1 = 5, 3, 4, 5, 3 → 160, 96, 128, 160, 96 px [derived]; placement flags `0x100`/`0x200` reach `+0x58` (no reader) and are the spawn/despawn class 1/2 (`+0x62`, §2.15.e) [V]; hero side: §2.15 | yes | [V] |
| `Generator` (4) | 86 → `0x42D0D0` | **invisible spawn trigger** | none (no clips) | `+0x58` \|= `0x4` (`0x42D0E0`); target = the placement's resolved extra word (`0x42D0DA`–`0x42D0E3`), none → removed (`0x42D0F7`); height = p1, or 64 when p1 = 0 (`0x42D10A`–`0x42D11E`); repeat = placement flag bit 0 (`0x42D128`–`0x42D145`). When the hero (same plane) has the generator's x inside its box's x-span and its box's y-span overlaps [y − height, y] (`0x42D18F`–`0x42D1DA`), it spawns the target and then each placement the target's own extra word names, skipping those already spawned (`0x42D228`–`0x42D25E`); a one-shot generator then removes itself (`0x42D287`–`0x42D292`). L1: all four flags `0x8000`, p1 0 → 64 px, one-shot [M/derived]; chains: (424, 560) → `Pots` (521, 560); (1231, 336) → `Henchlemming` (1018, 320); (1129, 544) → `Pots` (1238, 464); (1934, 272) → `Pots` (2032, 240) [M, `gen_chain.py`] | **hidden by design** | [V] |
| `Jumppad` (3) | 68 → `0x433ED0` | **springboard platform** | `PAD` pose 0, held: the animation advances only while `+0x80` = 1 (`0x433F48`–`0x433F59`) | the hero stands on it (`0x413510` with a per-pose surface-height function `0x433F20`, table `0x466870`; `0x433F5B`–`0x433F69`) → sound `0x3F` once, the pad animates; when its pose (`+0x6A >> 8`) equals the launch pose — poses − 2, or 4 when poses > 5 (`0x433EFC`–`0x433F18`; `PAD` has 9 poses [M] → 4) — the hero gets state \|= `0x403`, **vy := −6.0** (`0xFFFA0000`) and the hold counter `0x59E94C` := `0xA000`, sound `0x35` (`0x433FA0`–`0x433FDE`); at the wrap it re-forces `PAD` and stops (`0x433FF2`–`0x434001`). The normal jump is −4.0 (§2.9) | yes | [V] |
| `Pots` (3) | 85 → `0x42BEE0` | **breakable container** (not a platform: no call to `0x413510` in `0x42BEE0`–`0x42D0CF` [V by scan]; no `0x20`: harmless) | record replaced by `MAIN`'s `Krug` (`0x42BFBC`–`0x42BFC9`), clip `CLAY` (`0x42BFD5`) | content = p1 (`0x42BEED`–`0x42BEF1`); `+0x58` \|= `0x10000` (`0x42BFDA`). With placement flag `0x2000` it attaches `ROCK` (`0x42BFFE`–`0x42C004`) and starts 40 px low, launched at vy −4.0 (`0x42C00C`–`0x42C03C`) and pulled back to its placement y (`0x42C184`–`0x42C18D`) — "it pops out of the ground" is [V + M] (§2.25.d: the generic draw clips the pot at its placement y, and the same call throws a 16-chunk `ROCK` burst, sound `0x3D`, §2.25.e). **Hit** (`0x413E40`, `0x42C067`): sound `0x11`, a `LID` child flies off at vy −6.0, vx ±2.0 (`0x42C0C9`–`0x42C132`), and the pot releases its content (`0x42C2E0`): p1 −200 empty (`0x42C367`–`0x42C372`); p1 < 0 → −p1 coins (`0x42C37C`–`0x42C3BC`); 0 → an `Items` `HELM` (`0x42C42C`–`0x42C48B`); 1 → an `Items` `UP` (`0x42C490`–`0x42C4EB`); 2–7 → an `Icons` weapon icon of item index p1 − 2 (`0x42C4ED`–`0x42C55E`; it grants selection (p1 − 2 + 3) mod 6 with the ammo of §2.44.b, [V] by S0-16); then content := −200 (`0x42C56B`). Hit again it drops one coin when its x is odd and shatters into `BOOM` debris (`0x42C590`–`0x42C5DB`, §2.14.h). L1: (521, 560) p1 0 → helmet; (1238, 464) p1 −5 → 5 coins; (2032, 240) p1 0 → helmet; all three flags `0x2000` → spawned only by their `Generator` [M] | yes, once its `Generator` fires | [V] |
| `Moneybag` (2) | 57 → `0x428190` | **hanging coin bag** | `HANG` (`0x428191`), own draw `0x428400` passing a rotation argument `+0x80`/10 (`0x428400`–`0x42841C`); `+0x80` swings, turning at ±400 (`0x428226`–`0x428280`; from the first tick, amplitude ±805…±1025, period 168–186 ticks, §2.16.b) | `+0x58` \|= `0x10000` (`0x4281B1`), no `0x20`: **not stompable, not harmful**. **Hit** (`0x413E40`, `0x428287`) → clip `JUMP`, falls with \|vx\| = 1.0 + (x & 31)/64 px/tick, signed like the hero's vx at the hit (`+0x54`, stored by `0x413E40` at `0x413F43`), y + 32, default draw, `0x10000` cleared (`0x428297`–`0x4282FC`); gravity 0.1875/tick capped at 5.0 (`0x428391`–`0x4283A3`), bounces off walls (`0x42837A`–`0x42838E`); on the ground sound `0x4A`, vy := −4.0 (`0x4283DB`–`0x4283EA`), and when its pose position reaches 2.0 (`+0x6A` = `0x200`) it releases **3 coins** (`0x428323`–`0x428373`; velocities from `0x4645E8`). It bursts on every landing until the despawn window releases it (Q56, §2.14.h); in L1 that is after 4–5 landings, when it drops into a pit (§2.16.c). Only a `SPIN`/`TUMB` overlap or the helmet's mark starts the fall, and only while it hangs (Q63, §2.16.a) | yes | [V] |
| `Exit` (1) | 2 → `0x427670` | level end (§2.10.b) | `EXIT` | §2.10.b: the last 50 px of the plane at its height | yes | [V] |
| `Lorock` (1) | 69 → `0x4339B0` | **talking NPC** (the wizard) | `HAT` (`0x433A1F`) with four `STAR` satellites (`0x433A0D`–`0x433A17`) in its own draw `0x433DC0`; the hat bobs at ±0.25 px/tick, flipping every 32 ticks (`0x433AFE`–`0x433B2F`) | touch (`0x414390`, `0x433AA5`) → `APPE` (`0x433ACA`), then `STAY`/`TALK`/`EXHA`/`BLAH` at random every 60–183 ticks (`0x433CB9`–`0x433D3A`), with a speech-bubble child (draw `0x433DF0`, created at `0x433B9E`); message index = p1 (`0x433A49`; L1 p1 = 0). When the hero is more than 100 px away horizontally, or \|wizard y − hero y − 20\| > 80 → `DISA`, sound `0x1B`, removed when `DISA` ends (`0x433D47`–`0x433D85`, `0x433C84`–`0x433C95`); the removal re-arms the placement. Full behaviour, the text box and the builder list: §2.18. **No write** to lives, coins, power-up or hero state in `0x4339B0`–`0x433ECF` [V by scan] | yes | [V] |
| `Music` (1) | 37 → `0x423A60` | **music cue** | none | at spawn: p1 > 0 → `0x40E0B0(p1)` (`0x423A65`–`0x423A6E`; "plays track p1" is **[V]**: disc track = p1 + 1, §2.34); flag bit 0 with K ≥ 1 → `0x59F170` := 1, else 0 (`0x423A76`–`0x423A92`) — the `Exit` copies it to `0x59E75C` (`0x42774E`); then removes itself (`0x423AA1`). L1: p1 1, flags `0x4001` (spawned at load) | **hidden by design**; `play` requests the cue (FL57) | [V] |
| `Parallax` (1) | 88 → `0x42D460` | foreground backdrop layer (§2.11.c) | `PARA`, own draw `0x42D6B0`, screen-space flag `0x40` (`0x42D490`) | none | drawn as a tiled layer (§2.11.c), not as a sprite at its placement | [V] |
| `Revive` (1) | 3 → `0x427760` | checkpoint (§2.10.b) | `EINS`; `ZWEI` once touched | §2.10.b | yes | [V] |
| `Start` (1) | 0 → `0x42A780` | hero entry point (§2.10.c) | record replaced by `MAIN`'s `Trapdoor` (`0x42A780`–`0x42A791`); fresh entry forces `EINS` and sets `+0x58` \|= `0x4` (`0x42AC46`–`0x42AC62`), timer 240; at 120 it calls `0x42B2D0(4)` (`0x42B163`–`0x42B16B`; four `Trapdoor` `STA1`/`STA2` star bursts, a `PUFF` and sound `0x2F`, §2.18.c), at 104 it clears `0x4` (`0x42B179`–`0x42B184`) | the shared init also **creates the HUD** (`0x42A862` → `0x42A2F0`) unless the demo flag `0x52C6D0` is set (`0x42A859`) | **hidden for the first 136 ticks** of a fresh entry [derived: 240 − 104], then `Trapdoor` `EINS`; also hidden on the after-`Exit` walk-in (`0x42AA1A`–`0x42AA20`) and on a `Revive` respawn when the node's bit 0 is set (`0x42AB57`–`0x42AB5D`) | [V] |
| `Thief` (1) | 44 → `0x4249D0` | **coin thief** | `STAY` (`0x4249D1`) | `+0x58` \|= `0x90000` (`0x4249F9`: `0x10000` hittable, `0x80000` [H]); no `0x20`: no damage. Hit → knocked away vx ±2.5, vy −4.0, 20 ticks, `0x10000` cleared (`0x424BE8`–`0x424C18`). With `+0x8C` set and \|thief x − hero x\| ≤ 4, \|thief y − hero y + 10\| ≤ 8 it **grabs** the hero: clip `GRAB`, update `0x424A30`, draw `0x424B40` at the hero's position, up to 10 coins (`0x424CDB`–`0x424D68`); every 16 ticks one coin leaves `0x498F2C` and flies out as a collectable coin (`0x424AB7`–`0x424AFD`); it lets go when the hero has no coins after a 30-tick hold, or is hurt/dying (`0x424A50`–`0x424AB1`), with vy −4.0, vx ±3.0 (`0x424B0C`–`0x424B34`). It moves with `WALK`/`JUMP` (`0x424D77`–`0x424E60`); `+0x8C` is set by the lunge; the near test, the chase, the cling and the SPIN release are read in §2.30 (FL48) [V] | yes | [V] |
| `Ufos` (1) | 53 → `0x427300` | **ambient spawner** (rising objects; "UFOs/bubbles" [H]) | none for the spawner; children take a random clip of its record (L1: record 41, `EINS`, `ZWEI`, `DREI` [M]) (`0x42739F`–`0x4273BD`, `0x42741F`–`0x427435`) | spawner `+0x58` \|= `0x4` (`0x427320`–`0x427326`); every p1 ticks (`0x4273DE`–`0x427406`) a child appears at the view's edge: from below (x = cam.x + random · 4/3 − 10, y = cam.y + 240 + 10) when \|p3\| > \|p2\| (`0x427494`–`0x4274EB`), else from the left or right edge (`0x427521`–`0x427590`); velocities p2 · 655, p3 · 655 in 16.16 (`0x427329`–`0x427361`; 650 before FL24, §2.19.d); the child update `0x4275F0` only integrates velocity (no contact test). L1: p (10, 0, −200) → a child every 10 ticks rising from the bottom at −2.31…−0.34 px/tick [derived] | spawner **hidden by design**, children drawn | [V] |

- **Hidden by design (AC6) [V]:** `Generator` (4), `Music` (1), the `Ufos`
  spawner (1; its children are drawn); `Start` for its first 136 ticks (its trapdoor is
  drawn by the FL30 entry sequence from then on, §2.20);
  `Parallax` is drawn, but as a layer (the playfield one too: §2.42.g). The three `Pots` and the `Henchlemming`
  at (1018, 320) do not exist until their `Generator` fires. So of 52
  placements, 6 are never drawn as a sprite at their placement (4 + 1 + 1) and
  1 more (`Parallax`) is a layer [derived].
- **Which the route needs (Q47) [H]:** the handlers fix the mechanics, not the
  route. `Jumppad`s are platforms that launch at −6.0 vs the normal −4.0;
  `Rope`s are climbable over 96–160 px; `Pots` are not platforms and only hold
  pickups. Whether the `Start` → `Exit` route needs a `Jumppad` or a `Rope` is
  for the solver (FL16). **Collecting a `Moneybag` (AC12) needs a hit** —
  `SPIN`/`TUMB` or a projectile (§2.12.a) — brought into scope by plan 47
  revision 3 (D7, D8; §2.14).

#### §2.12.c Coins, lives and the other counters

- **A coin is worth 1 [V].** A coin item is created by `0x42C240` (`MAIN`
  `Items`, clip `COIN`, `+0x84` = −1; `0x42C24B`–`0x42C2DB`); after a 40-tick
  delay (`+0x80` := 40, `0x42C2B6`) touching it (`0x414390`, `0x42C7EA`) adds 1
  to the coin counter `0x498F2C` (`0x42C809`–`0x42C80F`). **At 100** the counter
  becomes 0, `0x59E770` := 1 and a screen-space `Items` `UP` starts at (190, 40)
  moving right (vx 0.5, `0x42C81D`–`0x42C8C1`); when its x passes 295 the lives
  go up by 1, at most 30 (`0x42CAA9`–`0x42CAD6`).
- **What a `Moneybag` is worth:** 3 coins per burst (row 7) [V]; 3 more
  every landing (§2.14.h, Q56). Other coin sources in L1: the `Pots` at (1238, 464),
  5 coins; any defeated enemy with an odd x, 1 (§2.12.a). Sinks: the `Thief`, 1
  per 16 ticks while it holds the hero, at most 10 per cling — the coin is flung out as a
  collectable coin, not destroyed (§2.30.e).
- **Lives** (`0x52C56C`, §2.10.d): + 1 for an `Items` `UP` touched
  (`0x42CA25`–`0x42CA3D`) and for 100 coins, capped at 30 (`0x42CA37`,
  `0x42CACB`) [V].
- **Helmet [V]:** touching an `Items` `HELM` sets `0x52C570` when neither
  `0x52C570` nor `0x59E944` is set, otherwise the spare `0x59F1E4`
  (`0x42C8E8`–`0x42C90B`). This is the "power-up" of §2.10.d.
- **Freed lemmings** `0x52C5A8` (§2.12.a): + 1 per defeated enemy, 50 → the
  bonus flag and back to 0 [V]; what the flag then does (the `Finish` lift's
  `Bonus` `PART`, section 21): §2.23.f.
- **Weapon selection** `0x52C58C` cycles 0–5 on the input bits `0x8000` (**Left**,
  +1) / `0x2000` (**Right**, −1), wrapping (`0x430DAF`–`0x430DF9`, in the weapon wheel
  `0x430BA0`/`0x430C90` opened and closed by the `0x0100` input; the whole screen
  — ring, turn, close, freeze, sounds — is §2.43); its six counts are the u16 words listed by `0x466830` (all 0 at reset).
- **Initial values (new game, reset `0x40EDC0`) [V]:** lives 3 (`0x40EE06`),
  coins 0 (`0x40EE11`), freed lemmings 0 (`0x40EE0C`), weapon selection 1
  (`0x40EDE3`), the six weapon counts 0 (`0x40EDC7`–`0x40EE00`), helmet and
  spare 0 (`0x40EE16`–`0x40EE1B`), `0x59E770` 0 (`0x40EE2A`). The attract-demo
  setup also clears them: `0x41C939`–`0x41C99A` zeroes the six weapon counts,
  the freed-lemming and coin counters, the helmet and spare, the bonus flag and
  `0x59E770`, and sets the weapon selection from the demo table `0x466414`
  (`0x41C992`–`0x41C9A0`) [V]. No level load resets the coin or lemming
  counters (their other writers are the HUD's mod-100 store-back, the pickups,
  the `Thief` and `0x42CD00`) [V by scan], so they carry across levels.

#### §2.12.d The HUD (Q46, AC11)

- **The HUD is one entity [V].** `0x42A2F0` (called by the entry point, §2.12.b
  row `Start`) creates it from `MAIN`'s `Display` record
  (`0x42A2F1`–`0x42A2F8`): update `0x42A370` (a frame counter `+0x80` + 1 per
  tick unless paused, `0x52C5F8`), draw `0x42A390`, `+0x58` \|= `0x4000040`
  (always updated, screen coordinates; `0x42A314`–`0x42A31C`), `+0x74` := 1
  (`0x42A32A`; tested by the draw loop at `0x40F36C`, meaning [H]), `+0x84` =
  the `Display` record, `+0x88` = the `Icons` record (`0x42A341`–`0x42A351`).
- **Coordinates [V]+[M].** Screen pixels of the 320 × 240 view. Each y depends
  on `0x46441C`: 0 in the file [M] and never written by a direct store (only
  read or compared) [V by scan] — so the values below are the `0x46441C` = 0
  branch; with it set every y is 4 less. With it set a `Timer` also counts p1 · 50 ticks
  instead of p1 · 60 (`0x427F19`–`0x427F3C`), so a 50 Hz mode is the reading
  [H]. What could set it is Q55.
- **Draw calls, in order** (what | counter / condition | clip | origin (x, y) |
  VA):
  1. freed-lemming count, `0x52C5A8` mod 100 (stored back,
     `0x42A3C2`–`0x42A3CB`) | `Display` `KLEI` digits | units (138, 41), tens
     (133, 41) only when ≠ 0 | `0x42A3D9`–`0x42A42F`
  2. coin count, `0x498F2C` mod 100 (stored back, `0x42A437`–`0x42A444`) |
     `KLEI` | units (184, 41), tens (179, 41) when ≠ 0 |
     `0x42A453`–`0x42A4A9`
  3. lives `0x52C56C` | `GROS` digits | units (285, 43), tens (278, 43) when
     ≠ 0 | `0x42A4AC`–`0x42A52D`
  4. the box | `EINS` | (160, 51); `+0x70` := 2, or 0 when the bonus flag is set
     (`0x42A545`–`0x42A554`, meaning [H]) | `0x42A55A`–`0x42A579`.
     Layer roles [H] (names; sizes/offsets [V from the FL13b run on the real
     `MAIN.WLD`], stacked draw at (160, 51), the three keyframes in order):
     pose 0 = 22 × 8, dx −10, dy −22, the BONUS text (shown only on bonus
     levels); pose 1 = 34 × 16, dx −16, dy −16, the **bottom** half of the gold
     frame, **mirrored vertically in place**; pose 2 = 34 × 16, dx −16,
     dy −37, the top half (unmirrored). Measured on the real `MAIN.WLD` (FL13c):
     poses 1 and 2 are pixel-identical (ornaments on the top edge) and the
     keyframe flags are 0x10 on pose 1, 0x80 (pose end) on pose 2, 0x01 on
     pose 0. 0x10 is the vertical-mirror bit (§2.6.2 "Mirroring") [V]; the
     retail screenshots show a closed box with the bottom bracket's ornaments
     on the bottom edge. The layer stays at y = oy+dy .. oy+dy+h−1, only its
     rows are reversed (row r drawn at dy + h−1−r, dx and columns unchanged);
     the in-place choice is [H] (the "about the origin" rule would put it at
     y 52..67, contradicting the screenshots).
  5. the spare helmet, only if `0x59F1E4` | `HELM`, keyframe ((`+0x80` >> 2) & 7) ·
     2 = the first keyframe of run (`+0x80` >> 2) & 7. `HELM` has 16 keyframes =
     8 poses, each a run of two layers (top flag 0, bottom flag 0x80, §2.6.2 d);
     both layers are drawn [V by scan] | (160, 51) | `0x42A581`–`0x42A5BD`
  6. the lemming figure | `DREI`, pose 1 while `0x52C700` > 0 (decremented per
     draw), else 0 | (130, 51) | `0x42A5C5`–`0x42A5F9`. Pose 1 is the
     **thumbs-up**; the draw runs once per logic tick, so a kill shows it for 60
     ticks (§2.23.f) [V + M]
  7. the coin | `VIER`, pose (`+0x80` >> 2) & 7 (spins) | (190, 51) |
     `0x42A601`–`0x42A631`
  8. the face (the reading [H]; it is `Display` `ZWEI`, not a `Hero` sprite) |
     `ZWEI` | (295, 51) | `0x42A639`–`0x42A658`
  9. the weapon: count = the u16 that `0x466830[sel]` points to, mod 100 |
     `KLEI` | units (35, 41), tens (30, 41) when ≠ 0 |
     `0x42A660`–`0x42A6F4`; icon = `Icons` clip `0x466818[sel]` (`VIER FUNF
     SECH EINS ZWEI DREI` for 0–5), pose (`+0x80` >> 2) mod its poses, at (27,
     30), drawn with a 4th argument `0xA0` (and the pose forced to 0, not animated) when the count is 0; the count is not stored back (§2.44.h)
     (`0x42A6F7`–`0x42A773`; the 4th argument is the **blend byte**, §2.41.g/§2.42.g:
     a half-transparent draw, not a grey — corrected by S0-15, §2.43.l)
- **The four elements of plan 47 §2.2 [V positions; names H]:** element 1
  (top-left) = the weapon icon and its count; element 2 (top-centre) = the
  lemming figure with the freed-lemming count, beside the box that shows the
  spare helmet; element 3 = the spinning coin and the coin count; element 4
  (top-right) = the face and the life count. Sprite sources: `Display` (all of
  2–4 and the digits) and `Icons` (element 1) [V]; `Items` is used by pickups
  only, `Inserts` by the `Timer` object (`0x427ECE`) and the continue screen
  (`0x42A8F8`), not by this HUD [V]; `Timer` (index 55, `0x427EB0`) is a placed
  object and L1 places none [M].
- **L1's first frame [derived from the initial values]:** lemmings "0", coins
  "0", lives "3", empty box, figure pose 0, the coin spinning, the face, and the
  weapon icon `FUNF` with count "0", drawn with the `0xA0` argument.
- **Screen boxes [derived, `hud_boxes.py`; top-left = origin + (dx, dy), §2.6.2
  c]:** weapon icon x 19–36, y 22–38; weapon digits x 27–39, y 34–41; lemming
  figure x 119–142, y 22–42; lemming digits x 130–142, y 34–41; box x 144–177,
  y 14–50 (three layers); spare helmet x 154–170, y 22–45; coin x 183–200, y
  26–41; coin digits x 176–188, y 34–41; lives digits x 274–291, y 34–43; face
  x 280–309, y 19–44. The digits overlap the icons drawn after them; whether
  `0x40C270` paints the HUD in call order (its `+0x60` is −1) is [H].

#### §2.12.e What stays open

Q54 (the `Moneybag`/`Pots` need a hit; plan 47 rev 3 brought the attacks in,
§2.14), Q55 (`0x46441C`); Q56 (bursts per `Moneybag`) is answered in §2.14.h;
[H]: entity `+0x70`, `+0x74`, `0x80000`, placement
flags `0x100`/`0x200` (the `Thief`'s pursuit: answered in §2.30). (What `0x42B2D0(4)` shows is answered in
§2.18.c.)
Builders: FL6 takes the role column, FL10 the idle clips and the hidden list,
FL11 the coin/lives rules, FL13 the HUD table.


#### §2.12.f The HUD as drawn (FL13)

`engine/hud.py` draws the nine calls of §2.12.d in order, last in `render_tiles`,
at the screen positions above, from `Display` and `Icons` sprites decoded at
runtime from `MAIN.WLD` (nothing is stored). A pose is one keyframe (the box
`EINS` draws all three keyframes as layers); a layer's top-left = origin + its
(dx, dy). Digits: units always, tens only when ≠ 0, value mod 100.

- **Live:** coins (`GameState.coins`, spinning `VIER` pose (tick >> 2) & 7) and
  lives (`GameState.lives`, face `ZWEI`), and the weapon (FL15e): the `Icons`
  clip is chosen by `weapon_select` (`VIER FUNF SECH EINS ZWEI DREI`, pose
  `tick >> 2`), the digits are `weapon_counts[weapon_select]`, and the icon is blended
  (the 4th argument `0xA0` = the blend byte, §2.43.l) when that count is 0; a helmet throw changes no count, so it changes
  no HUD pixel of the weapon. The spare helmet (draw 5, `Display.HELM`, (160, 51),
  keyframe `((tick >> 2) & 7) * 2`) is drawn only while `spare_helmet` is set. The
  pose is a run of two layers (top flag 0, bottom flag 0x80); the pose index is the
  run index `(tick >> 2) & 7`, equal to the original keyframe `* 2`, and both layers
  are drawn [V by scan]. Icons
  clips other than `FUNF` and `Display.HELM` are optional: a part whose clip is
  absent is skipped. **Initial only:** freed lemmings "0".
- **Box layers (FL13b):** `HudPart.vflip_layers` / `bonus_layers` are per-part,
  data-driven. `EINS`: layer 1 (bottom half) flipped vertically in place (FL13c; FL13b's
  horizontal mirror was wrong: the bracket is nearly left-right symmetric, so it
  only shifted 2 px); layer 0 (BONUS text)
  drawn only when `Hud.bonus_level` (default False, L1). Layer-role naming, the
  in-place direction and the bonus condition are [H]; the vertical bit is [V] (§2.12.d draw 4 is the only code
  hint); sizes/offsets and the flip are as §2.12.d. With no helmet (L1) the box
  is the frame alone.
- **[H]:** digit → pose = digit (`KLEI`/`GROS` carry 10 keyframes); the weapon
  icon is drawn dimmed (each RGB565 channel halved) for the `0xA0` argument;
  the face, box and "greyed" readings; the flash timer `0x52C700` (figure pose 1)
  and the 50 Hz branch of `0x46441C` are not modelled.
- Without a `MAIN.WLD` or without the `Display`/`Icons` clips nothing is drawn;
  `slice` says `hud: not drawn (no Display/Icons record)`.

### 2.13 The Henchlemming (2026-11-25, FL4b)

Plan 47 calls this section §2.11; the number moved because FL3/FL4 took §2.11
and §2.12 (the plan file is not edited by this pass). Recovered by a read-only
objdump pass over `LOMAX.EXE` for the first-level plan (FL4b; Q50; AC16–AC18).
Grades and the reproduce convention are those of §2.10; L1 = `MEDIEVAL`
section 0 sub-level 0, plane 0. Entity fields as §2.5/§2.12.a: `+0x3C`/`+0x40`
integer x/y, `+0x44`/`+0x48` 16.16 x/y (the spawn `0x4126A0` sets both 16.16
words with zero fraction and the integer high words from x/y,
`0x4127A1`–`0x4127B1` [V]), `+0x4C` vx, `+0x50` vy (16.16, y grows downward),
`+0x58` flags (`0x8` = mirrored = facing left), `+0x6A` 8.8 pose position,
`+0x68` rate.

**Reproduce.** Scratch files outside the repository, not committed:

```
objdump -d -M intel --no-show-raw-insn "$EXE" > /var/tmp/fl4b/lomax.asm
python3 -I r.py 42dd70 42dfdf                                  # the whole handler (init + update), by address range
python3 -I r.py 414450 41450c; python3 -I r.py 414510 4145cf; python3 -I r.py 4146a0 41474d   # its three probes
python3 -I r.py 42cd00 42ce25; python3 -I r.py 430320 4304c7   # the defeat and the death pop
python3 -I r.py 412450 41269c; python3 -I r.py 40f1c8 40f35d; python3 -I r.py 40f3f3 40f403  # spawn / despawn windows
python3 -I r.py 40ffb6 4100a2; python3 -I r.py 412d90 412e2f; python3 -I r.py 413e40 413f61  # stomp, bounce, hit test
python3 -I owners.py "$EXE" /var/tmp/fl4b/lomax.asm 4146a0 414510 414450 42cd00 430320   # callers -> owning handler
python3 -I bytes.py "$EXE" 464540 8 s16                        # -> 80 80 160 110 340 140 340 140
python3 -I bytes.py "$EXE" 464b70 1 cstr                       # -> Lemming
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MEDIEVAL Henc    # STAY/JUMP keyframes, poses, rate, box
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MAIN Hero Lemming # OUCH/OHNO/TUMB/SPIN, Lemming PLOP
env PYTHONPATH=src python3 henchlemming.py "$LOMAX_GAME_DIR"           # plan 47 §6 script M
python3 -I arith.py                                            # hop arc, cycle lengths, per-placement values [derived]
```

#### §2.13.a Code map, and what is shared (R10)

- **Own code [V]:** init `0x42DD70`–`0x42DDD1`, update `0x42DDE0`–`0x42DFDF` =
  0x270 = 624 bytes; the next handler (`Barr`, index 75) starts at `0x42DFE0`.
  No draw pointer (default draw, §2.12.a).
- **What it calls** (callers counted in the whole executable, owners by address
  range [V]):
  - animation helpers `0x416140` (set clip, 279 callers), `0x416110` (set if
    different, 109), `0x4161B0` (advance, 69), `0x416210` (pose → keyframe,
    29) — the generic clip machinery of §2.6.2;
  - the hit test `0x413E40` (21 callers; §2.12.a);
  - the landing probe `0x414450` (25 callers, 17 handlers), the ledge/step
    probe `0x414510` (8 callers: `Slim` 22, `Cowb` 25 ×2, `Pira` 29, `Thie`
    44, `Henc` 84, `Barr` 75, `Muta` 74), the same-kind-ahead probe `0x4146A0`
    (2 callers: `Pira` 29 at `0x4217E0`, `Henc` at `0x42DEDB`);
  - the sound call `0x40D5F0(entity, id)` (93 callers);
  - on defeat only: `0x42CD00` and `0x430320` (8 callers each, the same 8
    enemy handlers: `Slim` 22, `Cowb` 25, `Drac` 26, `Were` 30, `Henc` 84,
    `Barr` 75, `Muta` 74, `Zomb` 70);
  - the floor probe `0x413B90` is reached only through `0x414450`/`0x414510`
    (§2.9.a).
- **Verdict for R10 [V]: separable.** There is no enemy base routine with
  per-enemy behaviour: every shared routine is a parameterised utility (entity
  in, a yes/no or a position out) that reads only the calling entity, the floor
  probe, the hero globals, and — for `0x4146A0` — other entities whose update
  pointer equals the caller's. No call reaches another enemy's update. The only
  path of a shared utility that depends on other objects is `0x414510`'s
  entity-wall branch `0x4145D0` (entities with flag `0x800000`; read in full in §2.39.i), taken only
  while `0x4777D0` ≠ 0; its setters are `0x41F8E0` (`Pile`, 23) and `0x4210D3`
  (`Wall`, 28), cleared at `0x40EED5` and `0x4210F9`, written at `0x40FA73`
  [V]; neither name is placed in L1 (§2.12.b's 15 names) [derived], so in L1
  the branch is dead. FL14 ports: the handler, `0x414450`, `0x414510` without
  `0x4145D0`, `0x4146A0`, and the floor probe (already specified, §2.9.a). The
  death path (`0x42CD00`, `0x430320`) is shared by 8 enemies but is a single
  fixed effect, not behaviour (§2.13.g).

#### §2.13.b States and transitions [V]

The update uses three counters: `+0x80` (rest timer; −1 = "just landed"),
`+0x84` (ground countdown; 0 = airborne), `+0x88` (turn on the next take-off).
Init (`0x42DD70`–`0x42DDD1`): update `0x42DDE0`; `+0x58` \|= `0x20` \|
`0x10000` (`0x42DD7F`, `0x42DD8B`); `+0x60` := 1 and `+0x62` := 1
(`0x42DD93`–`0x42DD9C`; `+0x60` = sprite depth index → plane depth + 4,
§2.11.a; `+0x62` = despawn class, §2.13.f); force `STAY` (`0x42DD82`,
`0x42DDA0`); mirrored (faces left) when x & `0x10` (`0x42DDA8`–`0x42DDAF`);
`+0x84` := 10, `+0x88` := 0, `+0x80` := x & `0x1F` (`0x42DDB3`–`0x42DDCA`).

Per tick, in order:

| State | Entered when | Each tick | Leaves when | VA |
|---|---|---|---|---|
| 1. **Hit** | every tick, tested first | `0x413E40(self)` true → defeat (§2.13.g) and return | — (the entity becomes a `Lemming`) | `0x42DDE7`–`0x42DE10` |
| 2. **Rest (`STAY`, animated)** | `+0x80` > 0 | `+0x80` − 1; if still > 0: set `STAY` if different and advance the pose at the clip's rate; return | the decrement reaches 0: the same tick falls through to 3 (a rest of R ticks shows `STAY` for R − 1 ticks) | `0x42DE11`–`0x42DE3F` (`0x42DE2C`, `0x42DE35`) |
| 3. **On the ground in `JUMP`** | `+0x80` ≤ 0 and `+0x84` ≠ 0 | set `JUMP` if different (`0x42DE46`), `+0x68` := 0 (poses are chosen by hand, `0x42DE54`); `+0x84` − 1 (`0x42DE62`); pose 0 (`+0x6A` := 0, `0x42DF25`) | `+0x84` reaches 0 with `+0x80` < 0 (**after a landing**): choose the next rest — if (x XOR hero x `0x59F23C`) & 7 ≠ 0, `+0x80` := 20 (`0x42DE89`); else `+0x88` := 1 and `+0x80` := 60 + (x & `0x7F`) (`0x42DE95`–`0x42DEA5`); then `+0x84` := 10, pose 0 (`0x42DEAB`–`0x42DEB5`). `+0x84` reaches 0 with `+0x80` = 0 (**after a rest**): **take-off** (§2.13.c/d), pose 0 | `0x42DEC0`–`0x42DF22` |
| 4. **Airborne** | `+0x84` = 0 (`0x42DE5C`) | integrate and test for landing (§2.13.c) | landing: sound `0x0D`, vy := 0, `+0x84` := 10, `+0x80` := −1 → state 3 | `0x42DF30`, `0x42DF69`–`0x42DF82` |

Every path except the hit and the `STAY` path ends in `0x416210` (pose →
keyframe, `0x42DFD5`).

The cycle on flat ground [derived, `arith.py`]: take-off → 31 airborne ticks →
10 ticks pose 0 of `JUMP` (landing squash) → `STAY` for R − 1 ticks → 10 ticks
pose 0 of `JUMP` (crouch; the 10th is the take-off) — **R + 50 ticks per hop**:
70 ticks for R = 20; 110–237 for the long rest R = 60…187. First action after a
spawn: `STAY` for (x & 31) − 1 ticks (0 when x & 31 ≤ 1), then the 10-tick
crouch and a hop [derived]. **Clips [M, `clips.py`]:** `STAY` 5 keyframes = 5
poses, rate 40 (one loop per 32 ticks [derived]); `JUMP` 6 keyframes = 6
poses, rate 57 in the file but forced to 0 by the handler.

#### §2.13.c Movement: the hop [V]

- **Only hops; no walking.** x and y change only in the airborne branch
  (`0x42DF30`–`0x42DF5A`); on the ground the update never writes the position
  (gravity is not applied while `+0x84` ≠ 0) [V].
- **Take-off** (`0x42DEFE`–`0x42DF22`): vx := −1.0 (`0xFFFF0000`) when facing
  left (`+0x58` & `0x8`), else +1.0 (`0x10000`); vy := −4.0 (`0xFFFC0000`);
  sound `0x19` (`0x40D5F0`, `0x42DF1D`).
- **Per airborne tick** (`0x42DF30`–`0x42DF5D`): vy += 0.25 (`0x4000`); y16 +=
  vy; x16 += vx; integer x/y := the high words; then `0x414450(self)`. No
  horizontal collision test in the air: the hop is committed at take-off.
- **`0x414450` (landing probe) [V]:** if vy < 0 it sets bit 0 of vy (vy \|= 1,
  a 1/65536 drift) and returns 0 (`0x414455`–`0x414465`). That bit matters: on
  a flat hop vy would be exactly 0 on the 16th airborne tick, and with vy = 0
  the depth test below is skipped, so the hop would snap to any floor the probe
  finds; with the bit set vy is 1/65536 there [derived, `arith.py`]. Else floor
  := `0x413B90(plane, x, y, 4)`; none (`0x4E20`) → 0; if vy ≠ 0 and (floor > y
  or y − floor ≥ 8) → 0 (`0x41449E`–`0x4144AE`); otherwise it lands: y := floor
  (integer and 16.16 high word), vy := 0 (`0x4144B2`–`0x4144B9`). On a steep
  slope (`0x52C4C8` = 2) it then **reverses** vx and toggles `0x8` when moving
  uphill — vx > 0 on a rising-right slope (`0x52C5A4` = 1) or vx < 0 on a
  descending-right one — and returns 2, else 1 (`0x4144C0`–`0x414506`). The
  handler only tests non-zero.
- **The arc [derived, `arith.py`]:** on flat ground it lands on the 31st
  airborne tick, 31 px forward, apex 30 px above the take-off y, vy 3.75 at
  landing. Airborne poses by vy (`0x42DF91`–`0x42DFCE`): vy < −3.0 → pose 1;
  < −1.0 → 2; < 0.5 → 3; < 2.0 → 4; else 5 (per tick: 3 × 1, 8 × 2, 6 × 3, 6 ×
  4, 7 × 5 on a flat hop); the landing tick keeps the previous pose. Mean speed
  0.443 px/tick for R = 20, 0.131–0.282 for long rests. vy has no cap: a fall
  longer than ~8 px/tick can pass a floor (`y − floor ≥ 8`) [derived from
  `0x4144A9`].

#### §2.13.d Turning [V]

At take-off, before vx is set, three toggles of `0x8`, each applied once, in
this order, none re-checked (`0x42DEC0`–`0x42DEFA`):

1. `+0x88` set (the long-rest case) → clear it and turn (`0x42DECA`–`0x42DED4`);
2. `0x4146A0(self, 80)` → turn: another entity in the slot banks (`0x52C5A0`,
   then `0x59E768`) with the **same update pointer** (another living
   `Henchlemming`) on the same plane, with \|other y − self y + 16\| < 40, and
   ahead within 80 px (facing left: self x − 80 < other x < self x; facing
   right: self x < other x < self x + 80) (`0x4146C3`–`0x414721`);
3. `0x414510(self, 3)` → turn (§2.13.e).

Then vx takes its sign from the final facing. Because nothing is re-checked, a
`Henchlemming` blocked on both sides hops toward the side it turned to
[derived]. The landing probe's steep-slope reversal (§2.13.c) is a fourth turn,
in the air.

#### §2.13.e Collision with the level; ledges and walls [V]

- **Only the floor probe.** The handler and its probes call `0x413B90` and
  nothing else of the level; the wall and ceiling probes `0x412F50`/`0x413130`
  are never reached, so only floor-class cells (`0xC0`–`0xFF`, §2.9.a) matter.
  L1 has no wall/ceiling cell (§2.9.d) [M].
- **`0x414510(self, n)`, the look-ahead (`0x414510`–`0x4145C5`):** probes n + 1
  columns — x, x ± 16, …, x ± 16n, stepping in the facing direction — with
  `0x413B90(plane, xi, y, 4)`; it returns 1 (turn) at the first column with
  **no floor** (`0x4E20`), a **steep slope** (`0x52C4C8` = 2), or a floor **16
  px or more above or below** y; else 0 (or the `0x4145D0` result, §2.13.a).
  The `Henchlemming` passes n = 3: columns x, x ± 16, x ± 32, x ± 48 — so it
  turns at a ledge or step of ≥ 16 px or a 45° slope within 48 px ahead, before
  a 31 px hop [derived].
- **Box:** the probes use the origin column only; the entity's box is its
  current clip's box (the four words at animation node `+0x10`, as for the
  hero, §2.10.c): `STAY` −9, −24, 9, −3; `JUMP` −10, −31, 10, −7 (left, top,
  right, bottom relative to the feet origin) [M, `clips.py`]. It is used for
  contact (§2.13.g), not for terrain.

#### §2.13.f Wake rule: spawn and despawn windows [V]

- **No wake test of its own:** the handler never reads the camera; the only
  hero read in its live behaviour is hero x in the rest choice (§2.13.b). It
  acts from the tick it is spawned [V].
- **Tick order [V]:** per logic tick `0x412450` (spawn) → `0x40EE50` (entity
  updates, the handler) → `0x40FB70` (hero; its contact loop, §2.10.d) →
  `0x40F530` → … ; `0x40F040` (despawn) runs once per tick (inside the
  catch-up loop and once after it) (`0x404C5B`–`0x404CA6`).
- **Spawn (`0x412450`):** each call handles the placements whose 2-bit field
  (`node+0x12`, flags bits 8–9, §2.5) equals a phase `0x498F30` that cycles
  0–3 (`0x412682`–`0x412697`), skipping `0x2000` and already-spawned nodes
  (§2.12.a). For a plane with zoom flag `+0x3C` = 0 (L1, §2.11.a) a node spawns
  when x ∈ [cam x − mx, cam x + 320 + mx] and y ∈ [cam y − my, cam y + 240 +
  my] with (mx, my) = `0x464540[field]` = (80, 80), (160, 110), (340, 140),
  (340, 140) [M, `bytes.py`] (`0x412520`–`0x4125E0`); while `0x59F1DC` ≠ 0 it
  is **not** spawned inside [cam x − 40, cam x + 360] × [cam y − 30, cam y +
  270] (`0x41262B`–`0x41264C`). `0x59F1DC` := 1 when the countdown `0x52C5F4`
  passes 60 (`0x40F5C6`), := 0 at `0x403C36` [V]; "not after the level's
  opening" is the reading [H]. L1's `Henchlemming` placements have field 0
  (flags `0x0`/`0x2000`) → margin 80 × 80 [derived].
- **Despawn (`0x40F040`):** each call handles entities whose `+0x62` equals a
  phase `0x49B878` that cycles 0–2 (`0x40F3F3`–`0x40F403`) — so `+0x62` = 3 is
  never despawned. With `+0x3C` = 0 an entity outside [cam x − mx, cam x + 320
  + mx] × [cam y − my, cam y + 240 + my], (mx, my) = `0x464540[+0x62]`, is
  released by `0x412B80` (`0x40F320`–`0x40F34F`), which clears the placement's
  spawned bit (`0x412C2E`) so it can spawn again. The `Henchlemming`'s init
  sets `+0x62` := 1 → it is released outside cam x − 160 … cam x + 480, cam y −
  110 … cam y + 350 [derived].
- **Consequence [derived]:** a `Henchlemming` exists only while the camera is
  near; leaving the window resets it, and re-entering re-runs the init at its
  placement (x, y, facing, first rest). The `Generator`-spawned one at (1018,
  320) (flag `0x2000`) is never spawned by the window, so once released it is
  gone unless its one-shot `Generator` fires again (§2.12.b).

#### §2.13.g Contact with the hero, and death [V]

- **Contact is the hero's code, not the handler's.** Flags `0x20` + `0x10000`
  put it in the hero's contact loop (§2.10.d, `0x40FF07`–`0x4100A2`): boxes
  overlap (§2.13.e boxes), same plane, hero clip not `SPIN`/`TUMB`, loop
  skipped while `0x59E938` ≠ 0 or `0x52C568` ≠ 0 or a death is in progress.
- **Stomp [V]:** `0x10000` set, hero airborne (state `0x49C4C4` bit `0x1`), vy
  `0x59F250` > 0, and the hero's previous-tick feet ((y16 − vy) >> 16) + its
  box bottom ≤ the entity's y + box top (`0x40FFB6`–`0x410007`; mirrored branch
  `0x410051`–`0x410090`) → `0x412D90` (`0x410092`): hero vy := −4.0, hero y :=
  previous y − 8 px, \|vx\| < 2.0 → vx := ±2.0 by facing, `0x59E94C` := 0,
  `0x59E764` := 0, sound 2, and a 7-tick `PLO2` effect of the `Hero` record at
  the hero (`0x4286D0`; string `0x464B5C`) (`0x412D90`–`0x412E2F`). **Neither
  routine writes the entity: a stomp does not kill a `Henchlemming`**; it is a
  harmless bounce.
- **Otherwise the hero is hurt:** `0x412E30(entity x)` (`0x41009A`), §2.10.d:
  without the helmet (`0x52C570` = 0 and `0x59E944` = 0) a **death** — death
  timer 300, `0x59E938` := 1000, vy −4.0, sound `0x20`, lives − 1 at timer 250
  (`0x4102FB`, 50 ticks after the hit), respawn 214 ticks after the hit; with
  the helmet: helmet lost, sound `0x22`, `0x59E938` := 180 (input cleared and
  the contact loop skipped for 180 ticks = 3.0 s [derived]), vy −5.0. Both:
  knockback vx := −2.5 (`0xFFFD8000`) when entity x > hero x, else +2.5
  (`0x28000`), unless state `0x200` (`0x412F1E`–`0x412F3C`). The `Henchlemming`
  itself is unchanged by the contact (no write in its code). **In L1 the
  helmet comes only from two `Pots`, which open on a `SPIN`/`TUMB`/projectile
  hit (§2.14.i); until the first is opened a contact is a death** [derived].
  With the helmet in flight a contact costs the helmet, not a life (§2.14.e).
- **Hero clips for it (D6) [V rows of §2.6.2 a, M data]:** death → airborne,
  row 9 `OHNO` while `0x59C708` ≠ 0 (`OHNO` 6 poses, rate 76); helmet hurt →
  row 10 `OUCH` while `0x59E938` > 0 (`OUCH` 3 poses, rate 34); at timer 250
  `0x42FFB0`, the `PLOP` burst and confetti, and the hero is hidden (§2.22).
- **What kills it [V]:** only `0x413E40` true (`0x42DDE7`): flag `0x20000` (a
  projectile, `0x414130`) or `0x10000` with the hero's clip `SPIN` or `TUMB`,
  same plane, `0x52C568` = 0, boxes overlap (`0x413E74`–`0x413F57`). `SPIN` is
  selected while `0x59F164` ≠ 0, set at `0x41074D` when the jump input is
  newly pressed (`0x464438` & `0x4777CC`) while airborne and `0x59E94C` <
  `0x9000` (§2.14.c). **`TUMB`** is state `0x8`, set at
  `0x4107A3` when the Down input (`0x464435` & `0x40` = `0x4000`) is pressed
  **on the ground on a steep slope** (`0x52C574` = 2, the hero's floor kind,
  §2.9.b), with `0x46AB4C` := 180, `0x4770B0` := 3 and sound `0x33`
  (`0x410757`–`0x4107A6`); cleared at `0x4107C9`. That is a movement-only way
  to kill — TUMB is graded cheap in §2.14.g; it has no motion of its own.
- **Defeat (`0x42DDF4`–`0x42DE10`) [V]:** `0x42CD00(self)` (§2.12.a: a `Classic`
  lemming `CLA1` is spawned, vy −4.0, vx = hero vx / 2, `+0x88` := 40 + random
  & 63, sounds `0x43` and `0x39`; freed counter + 1, flash 60; a coin when x is
  odd (the lemming, its update `0x42CE30` and the coin rule in full: §2.23); and **`+0x4` := 0** at `0x42CD18`, detaching the entity from its
  placement, so the release cannot clear the node's spawned bit and **a
  defeated `Henchlemming` never respawns** within the life [V]; a death's level rebuild clears every node's spawned bit and re-creates it, §2.31); then `0x430320(self)`: the
  entity becomes `MAIN`'s `Lemming` record (string `0x464B70`) in clip `PLOP`,
  update `0x42FD20` (advance; release `0x412B80` when it wraps), flags &
  `0xFFD6FFC7` (no longer harmful, hittable or mirrored), `+0x62` := 3, `+0x60`
  := 1, plus a particle burst (`0x412800`, 2 × 16 particles with random
  velocities) (`0x430320`–`0x4304C7`); then y − 10 (`0x42DE05`). `Lemming`
  `PLOP` = 5 poses at rate 92 → removed after 14 ticks [M + derived].

#### §2.13.h Randomness [V]

The living behaviour draws **no** random number: no call to `0x43AAD0` in
`0x42DD70`–`0x42DFDF` or in `0x414450`, `0x414510`, `0x4146A0`. Its only
variation is deterministic: x & 31 (first rest), x & 16 (facing), x & 127 (long
rest), and (x XOR hero x) & 7 (rest choice). The death path uses the shared
source `0x43AAD0` (`0x42CDBD` and the particle loops of `0x430320`), so a kill
would advance the shared random state; FL14's `Snapshot` needs no random state
for the living enemy [derived].

#### §2.13.i L1's eight [M + derived, `henchlemming.py`, `arith.py`]

| Placement (x, y) | Flags | First `STAY` ticks | Initial facing | Long rest | Coin on defeat |
|---|---|---|---|---|---|
| (701, 542) | `0x0` | 28 | left | 121 | yes |
| (1018, 320) | `0x2000` (by `Generator`) | 25 | left | 182 | no |
| (1068, 544) | `0x0` | 11 | right | 104 | no |
| (1454, 208) | `0x0` | 13 | right | 106 | no |
| (1597, 246) | `0x0` | 28 | left | 121 | yes |
| (2115, 265) | `0x0` | 2 | right | 127 | yes |
| (2441, 387) | `0x0` | 8 | right | 69 | yes |
| (2997, 448) | `0x0` | 20 | left | 113 | yes |

No parameters. The x-dependent values change as it hops (they read the current
x). Whether each placement's y lies on a floor, and where each first hop lands,
is FL14's measurement [H].

#### §2.13.j Constants for FL14/FL15 (D5)

| Name | Value | VA | Grade |
|---|---|---|---|
| `HENCH_TAKEOFF_VX` | ±1.0 | `0x42DEFE`/`0x42DF0C` | [V] |
| `HENCH_TAKEOFF_VY` | −4.0 | `0x42DF13` | [V] |
| `HENCH_GRAVITY` | 0.25 | `0x42DF36` | [V] |
| `HENCH_GROUND_TICKS` | 10 | `0x42DDB3`/`0x42DEAB`/`0x42DF78` | [V] |
| `HENCH_SHORT_REST` | 20 | `0x42DE89` | [V] |
| `HENCH_LONG_REST_BASE` | 60 + (x & 127) | `0x42DE9F`–`0x42DEA2` | [V] |
| `HENCH_REST_MATCH_MASK` | 7 | `0x42DE84` | [V] |
| `HENCH_FIRST_REST_MASK` | 31 | `0x42DDC7` | [V] |
| `HENCH_FACING_BIT` | x & 16 | `0x42DDAB` | [V] |
| `HENCH_AHEAD_SAME_KIND` | 80 px, y window \|dy + 16\| < 40 | `0x42DED8`, `0x4146EB`–`0x4146F3` | [V] |
| `HENCH_LOOKAHEAD_COLUMNS` | 3 (→ 4 columns, 16 px apart) | `0x42DEEB` | [V] |
| `LOOKAHEAD_STEP_LIMIT` | 16 px | `0x41457D` | [V] |
| `LANDING_DEPTH_LIMIT` | 8 px | `0x4144A9` | [V] |
| `PROBE_ROWS` | 4 | `0x414466`/`0x41453D` | [V] |
| pose thresholds | −3.0 / −1.0 / 0.5 / 2.0 | `0x42DF94`/`0x42DFA3`/`0x42DFB2`/`0x42DFC7` | [V] |
| `STAY` rate 40, boxes `STAY`/`JUMP` | read from the user's data at run time — not constants | — | [M] |
| despawn class 1 → margins 160 × 110 | `+0x62` := 1, table `0x464540` | `0x42DD98` | [V+M] |
| spawn margins | 80 × 80 | — | [M] |
| sounds | `0x19` take-off, `0x0D` landing | — | [V ids; meaning H] |
| stomp bounce | −4.0, −8 px, \|vx\| ≥ 2.0 | `0x412DAB`/`0x412DC3`/`0x412DE8` | [V] |
| knockback | ±2.5 | `0x412F31`/`0x412F3C` | [V] |
| helmet window | 180 | §2.10.d | [V] |

#### §2.13.k Builder list (FL14, FL15) with `[H]` fallbacks

- **FL14 (movement):** (1) an entity with the three counters and the init of
  §2.13.b; (2) the state order of §2.13.b including "`STAY` shows R − 1 ticks";
  (3) the hop of §2.13.c with 16.16 arithmetic, vy \|= 1 while rising, and the
  landing probe on the FL7 floor probe (one-way floor class only); (4) the turn
  order of §2.13.d; (5) the look-ahead of §2.13.e without the entity-wall
  branch (dead in L1); (6) spawn/despawn windows of §2.13.f, or — simpler,
  labelled `[H]` in code and `slice` output — spawn all 7 window-spawned at
  level start and the eighth when its `Generator` fires, never despawn (differs
  from the original only while the camera is far); (7) poses by vy and the
  `JUMP` rate 0; (8) mirror = facing left. A static fallback `[H]` (stays at its
  placement in `STAY`) is needed only for what FL14 cannot measure; nothing in
  the movement is `[H]` in the code itself.
- **FL15 (contact):** (1) the hero's contact test with the clip boxes; (2)
  stomp = the bounce of §2.13.g, enemy unharmed; (3) side contact =
  `0x412E30`: death (no helmet in L1) with `OHNO`, life − 1 at 50 ticks, or
  with a helmet `OUCH` + 180-tick window; knockback ±2.5; (4) the kill is FL15d's
  (§2.14.k): a `SPIN`, `TUMB` or helmet hit; (5) R9: the enemy update is
  deterministic and needs no random state.

#### §2.13.l What stays open

Q57 answered by the maintainer (D7); `TUMB` graded cheap in §2.14.g. `[H]`: `0x59F1DC`'s meaning, sound meanings,
`TUMB`'s motion, `0x52C568`. Q50 is answered; `0x42FFB0` is answered in §2.22.

#### §2.13.m FL14 implementation notes

Implemented (engine `entities.py` constants + `Henchlemming`, `enemies.py`, `level.py`
`floor_probe`/`EnemyClip`/`Level.enemy_clips`, `render.py` `draw_enemies`, `state.py`
`step_enemies` first in `GameState.tick`, `Snapshot.enemies`, `run.py` `enemies:`): the init, the
state order, the hop in 16.16, the turn order, the look-ahead without the entity-wall branch, the
landing probe and the wake windows of §2.13.b–f. The `STAY` rate is read from the clip data
(`NmyAnim.rate`, `clip+0x0C`); `JUMP` runs at rate 0 with hand-chosen poses. One enemy per `Henc*`
placement; no random number is drawn, so `Snapshot.enemies` is a plain int tuple per enemy
(`enemies.ENEMY_TUPLE_FIELDS`). Contact, stomp and hurt were added by FL15 (§2.13.n); the kill by
a hero attack is FL15d, so enemies are unkillable until then.

`[H]` items:

- the `0x2000` (Generator-spawned) placement is a **static fallback**: it never exists, never
  moves, and is not drawn (the Generator is not ported);
- the alignment of the spawn phase (`tick % 4 == 0`, field 0) and the despawn phase
  (`tick % 3 == 1`, class 1) with logic tick 0 (`HENCH_SPAWN_PHASE_TICK`,
  `HENCH_DESPAWN_PHASE_TICK`);
- the `0x59F1DC` exclusion window of the spawn is not modelled;
- the original's slope flag `0x52C5A4` is mapped to the cell's mirror bit (`rising_right`:
  the surface rises toward +x);
- whether each placement's y lies on a floor is measured by running, not asserted.

#### §2.13.n FL15 implementation notes

Implemented (`engine/contact.py`; `state.py` `GameState.tick`, `select_clip`, `step_player`'s
`knockback_vx` hook, `_take_life`/`respawn`, `Snapshot`; `run.py` `contacts:`): after `step_player`
every `spawned`, non-`static_fallback` enemy is tested against the hero (§2.13.g, §2.10.d):

- **Boxes** relative to the feet origin `(int(centre_x), int(y + height))`: hero by clip tag
  (`STA1`, `WALK`, `JMP1`, `JMP2`, `DUCK` [M, §2.10.c]; any other tag uses `STA1`'s [H]); enemy
  `STAY` (−9, −24, 9, −3) / `JUMP` (−10, −31, 10, −7) at `(e.x, e.y)` [M]; both mirrored facing
  left. Overlap uses open intervals.
- **Stomp** (`0x40FFB6`–`0x410092`, `0x412D90`): hero airborne, `vy > 0`, and last tick's box
  bottom at or above the enemy's box top → `vy = −4.0`, `y` = previous `y` − 8, `|vx| < 2.0` →
  ±2.0 by facing, `0x59E94C` and `0x59E764` := 0. **A stomp does not kill** and never changes the
  enemy; the kill is FL15d.
- **Hurt** (`0x412E30`), one effect per tick, none while `hurt_timer != 0`, dying, game over or
  complete: without the helmet (`GameState.helmet`, `0x52C570`; set by `pick_up_helmet` (§2.14.m), which only FL15d's `Pots` call, or the `--helmet` QA hook) a death —
  `death_timer` 300, `hurt_timer` 1000, `vy` −4.0, clip `OHNO` (rate 76), input ignored, no
  terrain collision, gravity 0.125 capped at 6.0; the life is lost 50 ticks after the hit (the body
  freezes), game over at 0 lives after 150, else the respawn after 214 (as FL11's pit rule; the pit
  rule is suppressed while dying). With the helmet: helmet lost, `hurt_timer` 180, `vy` −5.0, clip
  `OUCH` (rate 34), input cleared for the 180 ticks, no life lost.
- Knockback is ±2.5 away from the enemy. No random number is drawn (R9).

`[H]` items (Q59): the open-interval edge convention; the `STA1` fallback box for clips without a
read row; knockback persistence (applied while airborne, cleared on landing and at the end of the
hurt window); every placement is rebuilt after a lost life, as in the original (§2.31, FL49); the stomp's `PLO2` effect (7 ticks) and sound 2 are
not drawn/played; the `SPIN`/`TUMB` clips, in which the original makes no contact, do not exist yet
(`contact.hero_box` is where they would opt out).

### 2.14 The hero's attacks (2026-11-25, FL4c)

Recovered by a read-only objdump pass over `LOMAX.EXE` for the first-level
plan ([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md)
revision 3: D7, AC20, row FL4c; Q58). Plan 47 asks for "a new subsection after
FL4b's"; this is §2.14. Grades and the reproduce convention are those of
§2.10; L1 = `MEDIEVAL` section 0 sub-level 0, plane 0. Entity fields as §2.13
(`+0x3C`/`+0x40` integer x/y, `+0x44`/`+0x48` 16.16 x/y, `+0x4C` vx, `+0x50`
vy (y grows downward), `+0x58` flags, `+0x60` depth index, `+0x62` despawn
class, `+0x68` rate, `+0x6A` 8.8 pose position). Hero globals: entity
`0x59F200`, clip pointer `0x59F208` (clip tag at clip `+0x4`, clip box = four
signed words at clip `+0x10`–`+0x16`: left, top, right, bottom), x `0x59F23C`,
y `0x59F240`, vx `0x59F24C`, vy `0x59F250`, plane `0x59F25E`, flags `0x59F258`
(bit `0x8` = mirrored = facing left), state bits `0x49C4C4`.

A correction to the card's brief: `0x414130` is **not** the `Pots` hit entry.
It is the projectile's *marker* (it sets `0x20000` on what it touches,
§2.14.e); `Pots` are hit through `0x413E40` at `0x42C067`/`0x42C591`
(§2.12.b) [V].

**Reproduce.** Scratch files outside the repository, not committed:

```
objdump -d -M intel --no-show-raw-insn "$EXE" > /home/nwah/Development/RetroLab/.scratch/fl4c/lomax.asm
python3 -I r.py 4106c3 4107eb     # jump launch tail, SPIN trigger 0x41074D, TUMB trigger 0x4107A3
python3 -I r.py 4107eb 410a47     # the throw (0x4107ED) and the weapon modes (0x41084F–0x410A47)
python3 -I r.py 410520 4105b7     # weapon-1 glide/jump, spare-helmet key (0x410572)
python3 -I r.py 410ed8 410efa; python3 -I r.py 411fd0 412037   # SPIN on touchdown, SPIN row + ground timer
python3 -I r.py 413e40 413fdf; python3 -I r.py 414130 414279   # hit test, projectile marker
python3 -I r.py 42f440 42fb2a     # helmet projectile: spawn, update, draw
python3 -I r.py 42e690 42e9e6     # spare-helmet drop, helmet loss
python3 -I r.py 40cd39 40ce57     # event keyframes in the actor blit
python3 -I r.py 428190 4283fb; python3 -I r.py 42bee0 42c13b; python3 -I r.py 42c2e0 42c5ea; python3 -I r.py 42cd00 42ce25
python3 -I r.py 430ba0 430c84; python3 -I r.py 430d98 430e0f   # weapon wheel
python3 -I r.py 412e30 412f45; python3 -I r.py 40f737 40f75d   # hurt with the helmet in flight; restore at (re)entry
python3 -I bytes.py "$EXE" 464580 1 u32                         # -> 0 (control scheme)
python3 -I bytes.py "$EXE" 464588 16 hex                        # -> 0x40 0x20 0x80 0x10 | 0x80 0x40 0x10 0x20 | 0x20 0x10 0x40 0x80 | 0x0 0x0 0xffffffff 0x0
python3 -I bytes.py "$EXE" 4669e0 1 cstr                        # -> Helmet
python3 -I bytes.py "$EXE" 4645e8 12 s32                        # coin velocity table (6 pairs, 16.16)
python3 -I owners.py "$EXE" --callers lomax.asm 413e40 414130 42cd00 430320 42c240 4286d0
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MAIN Hero Helmet Items Classic    # rate, poses, box, event keyframes
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MEDIEVAL Henchlemming Moneybag
env PYTHONPATH=src python3 henchlemming.py "$LOMAX_GAME_DIR"    # plan 47 §6 script M
env PYTHONPATH=src python3 l1_attack.py "$LOMAX_GAME_DIR"       # Pots/Moneybag/Generator placements, steep cells
python3 -I arith.py                                             # every [derived] number below
```

The scripts are scratch files outside the repository (`r.py` prints an
address range of the listing, `bytes.py` reads values by VA, `owners.py` maps
call sites to the handler whose address range holds them, `clips.py` lists a
record's clips with keyframes, poses (flag `0x80`), rate, box and event
keyframes, `l1_attack.py`/`arith.py` as named) and are not committed.

#### §2.14.a Code map, and what is shared (R10/R11)

- **No weapon framework [V].** The attacks are hero-side: three hero state
  bits/globals (`0x59F164`/`0x498F70` SPIN, state `0x100` throw, state `0x8`
  TUMB), the hero's clips, and one projectile entity. A hit is resolved **in
  the target's own update** by the parameterised test `0x413E40` (hero clip
  `SPIN`/`TUMB` + box overlap, or the projectile mark `0x20000`); the
  projectile marks targets with `0x414130`.
- **Hero weapon code region, from `0x42E690` up to the next handler at
  `0x431110` [V]** (it lies after the
  `Zomb` handler `0x42E440` in address order, so "owner by address range"
  would wrongly say `Zomb`; it is installed from the hero init: `0x59F234`
  := `0x42EC70` and `0x59F238` := `0x42F5F0` at `0x40F966`/`0x40F970`):
  spare-helmet drop `0x42E690` (+ update `0x42E760`, draw `0x42E7E0`), helmet
  loss `0x42E850` (+ update `0x42E980`), the weapon-2 bomb `0x42E9F0`
  (+ `0x42EB20`, `0x42EAE0`), the helicopter hook `0x42EC70`, the throw
  callback `0x42F5F0`, the helmet projectile `0x42F440` (spawn) /
  `0x42F660` (update) / `0x42FA50` (draw), the weapon wheel `0x430BA0`
  (+ update `0x430C90`, draw `0x430FA0`).
- **Shared routines and their other users [V, owners by address range]:**
  - `0x413E40` (hit test): 21 call sites in 17 handlers — `Live` (5),
    `Slim` (22), `Pile` (23), `Cowb` (25, ×2), `Drac` (26, ×2), `Pira` (29,
    ×2), `Were` (30, ×2), `Dood` (34), `Thie` (44), `Shar` (48), `Mone` (57),
    `Pots` (85, ×2: `0x42C067`, `0x42C591`), `Henc` (84, `0x42DDE7`), `Barr`
    (75), `Muta` (74), `Zomb` (70).
  - `0x414130` (projectile marker): 3 sites — `Ball` (63, `0x4298BB`), the
    weapon-2 bomb's explosion (`0x42EB09`) and the helmet projectile
    (`0x42F6AE`).
  - `0x42CD00`/`0x430320` (defeat): the 8 enemies of §2.13.a.
  - `0x42C240` (coin): `Thie` `0x424AC1`, `Mone` `0x428349`, `Pots`
    `0x42C391`/`0x42C5A5`, the defeat `0x42CDED`.
  - `0x4286D0` (the 7-tick `PLO2` effect): the stomp `0x412E26` and the
    helmet's hit `0x42F704`.
  - `0x430690` (break into `BOOM` debris): 9 call sites, among them the
    `Pots` re-hit `0x42C5DB`.
- **Verdict [V]: separable.** Porting SPIN, the helmet throw and TUMB needs
  the hero bits, the clips, the projectile, `0x413E40`/`0x414130` and the
  three L1 targets (`Henchlemming`, `Moneybag`, `Pots`); no other enemy's code
  is reached. In L1 the `Thief` (44) also has `0x10000` and would react to a
  hit (knock-away, §2.12.b) — out of scope for FL15; ported later in FL50: an
  attack that hits it knocks it away (the full handler is §2.30). The weapon modes other than the
  plain throw (bomb, helicopter, glide, `BUI1`, `DREI` throw) are unreachable
  in L1 (their counts are 0 and nothing in L1 raises them, §2.14.f) — so no
  maintainer decision is needed (no R10 block).

#### §2.14.b Inputs [V bits, M default keys]

- Two words (built in `0x416660`–`0x4168DF`): `0x464434` = **held** bits,
  `0x464438` = **newly pressed** bits (`held & ~previous`,
  `0x4168C9`–`0x4168D9`). (§2.13.g formerly called the SPIN input "held"; it
  is an edge — corrected there.)
- The four action masks come from a control-scheme row: `0x464588 +
  16·[0x464580]` → jump `0x4777CC`, throw `0x52C6C8`, weapon `0x52C57C`,
  spare `0x46AB54` (`0x40FB0F`–`0x40FB3B`). `0x464580` = 0 in the file [M];
  row 0 = jump `0x0040`, throw `0x0020`, weapon `0x0080`, spare `0x0010` [M];
  rows 1–2 permute the same four bits; `0x464580` has no writer, so row 0 is the only row [V by scan, §2.28.a].
  With §2.11's default key table [M]: jump = DirectInput code 17, throw = 18,
  weapon = 16, spare = 31; Down = `0x4000` (code 208), Up = `0x1000` (200),
  the wheel = `0x0100` (57).

#### §2.14.c SPIN [V unless marked]

| Item | Rule | VA | Grade |
|---|---|---|---|
| Input / trigger | The jump mask newly pressed (`0x464438` & `0x4777CC`) **while airborne** (state `0x1`) and the jump-hold counter `0x59E94C` < `0x9000` → `0x59F164` := 1. The press that launches a jump cannot also spin: the launch clears its edge bit and sets `0x59F164` := 0; while the jump is still held there is no new edge, and a release sets `0x59E94C` := −1. So **SPIN = press jump again in the air**: after releasing it during a jump, when falling off a ledge, after a stomp bounce (`0x59E94C` := 0), or during the hop of a standing throw (§2.14.d) | `0x410726`–`0x41074D`; `0x4106C3`–`0x4106CB`, `0x410710`; `0x4105AD`; `0x412DA5` | [V] paths; "double-jump spin" is the reading [H] |
| State / clip | The selector draws `SPIN` while `0x59F164` ≠ 0 or `0x498F70` ≠ 0 (row 7 of §2.6.2 a), set-if-different, **rate forced to 128**; `SPIN` has 8 poses → one loop per 16 ticks. A sound `0x2B` is requested through `0x40D570(0, 0x2B, 0x1E)` while the pose position is > `0x200` | `0x4116CE`–`0x4116E2`, `0x411FD0`; `0x411FDF`; `0x411FEB`–`0x411FFC` | [V]; poses [M]; loop [derived]; sound meaning [H] |
| Air phase | Lasts from the trigger to touchdown. No velocity change: of the 11 uses of the `SPIN` tag in the executable, none alters the hero's motion except that SPIN disables the weapon-1 glide/high jump; facing is not updated; at the plane edge | `0x410B8E`, `0x41055D`, `0x410654`; `0x4104D8`; `0x4113DB`, `0x41141D` | [V] by scan |
| Ground phase (after touchdown) | Touchdown sets `0x498F70` := 15 and `0x59F164` := 0 and arms no `LND1`. Each tick the selector decrements `0x498F70` and, while the clip has not wrapped, holds it at 1; the advance's "wrapped" result is the stack flag set at `0x40FC91`. So SPIN stays **15–17 ticks after touchdown, until the first wrap of the 16-tick loop at or after tick 15** | `0x410ED8`–`0x410EEB`; `0x410EA3`; `0x412004`–`0x41202D`; `0x40FC91` | [V]; [derived, `arith.py`]: 16 / 15 / 17 for loop phase 0 / 1 / 15 |
| Duration total | Air time after the re-press + 15–17 ticks | — | [derived] |
| Cooldown | None as a timer: a new spin needs a new airborne re-press; spinning again while spinning only re-sets `0x59F164` | — | [V] |
| Cancelled by | A hurt (zeroes both), death and level entry, a rope grab zero both; **a jump launch zeroes only `0x59F164` (`0x410710`), not the ground counter `0x498F70`** (corrected by FL59, §2.35: the `SPIN` clip survives a launch made during the ground phase) | `0x412E86`, `0x412E8C`; `0x410255`/`0x41025A`, `0x40F9B4`/`0x40F9BA`; `0x413E18`/`0x413E27`; `0x410710` | [V] |
| Hit box | The hero's current clip box, i.e. `SPIN`'s box (−7, −50, 7, −8) around the hero's feet origin; it is **not mirrored** by facing (the hero box is used as is, the target box mirrored when the target's `0x8` is set) | `0x413E86`–`0x413FCB` | [V]; box [M] |
| What it hits | Every entity whose update calls `0x413E40` and has `0x10000`: in L1 the `Henchlemming`, `Moneybag`, `Pots` (and the `Thief`: knock-away only, FL50, §2.30); same plane (`+0x5E` = `0x59F25E`), `0x52C568` = 0, boxes overlap. The test stores the hero's vx in the target's `+0x54` and the hitter `0x59F200` in `+0x14` | `0x413E86`–`0x413FCB`; `0x413F43`, `0x413F4C` | [V] |
| Timing | Targets update before the hero (§2.13.f), so a target sees the clip selected on the previous tick | — | [derived] |
| Protection | While the hero's clip is `SPIN` or `TUMB` the contact loop skips that entity — no hurt and no stomp. So a spinning hero touching a `Henchlemming` kills it and is not hurt | `0x40FF28`–`0x40FF3C` → `0x4100A2` | [V] |

#### §2.14.d The helmet throw — hero side [V unless marked]

- **Input:** throw mask newly pressed (`0x464438` & `0x52C6C8`), the helmet
  worn (`0x52C570` ≠ 0) and no state `0x188100` (not already throwing,
  helicopter, `BUI1`, …) → state \|= `0x100` (`0x4107ED`–`0x410817`). **No
  weapon count and no weapon selection is read** — the plain throw needs only
  the helmet.
- **The throw hop:** if neither airborne (`0x1`) nor ducking (`0x4`), the same
  press launches a jump: airborne, vy := −4.0, jump-hold counter 0, lockout 0,
  bit `0x2` cleared (`0x41081D`–`0x410849`; this is §2.6.2 b's "other −4.0
  launch site `0x41083C`").
- **Clip:** state `0x100` → `THR2` if ducking (`0x4`), `THR3` if climbing
  (`0x1000`), else `THR1` (`0x4115B8`–`0x4115E3`), one-shot (hero `+0x58` \|=
  1, `0x4115EB`); when the clip has wrapped the selector clears `0x100`,
  `0x800`, `0x40000` (`0x41158D`–`0x4115AE`). [M]: `THR1` 7 poses rate 96,
  `THR2` 7 poses rate 91, `THR3` 5 poses rate 64 → `THR1` ends at tick 19,
  `THR2` 20, `THR3` 20 [derived].
- **Release point = an event keyframe [V mechanism, M data].** The actor
  blit `0x40C270` treats a keyframe with a sprite and step 0 as an event: it
  calls the entity's callback slot `+0x1C + 4·(flags & 7)` with the
  keyframe's offset applied to the actor's position (mirrored by facing,
  rotated/scaled when the blit is) (`0x40CD39`–`0x40CE52`). The hero's slot 7
  (`+0x38`) is `0x42F5F0`. Event keyframes with slot 7 [M]: `THR1` keyframe 5
  (pose 4) offset (22, −41); `THR2` keyframe 5 (pose 4) (25, −24); `THR3`
  keyframe 3 (pose 2) (14, −26). So the helmet leaves at pose 4 — **tick 11 of
  `THR1`**, tick 12 of `THR2`, tick 8 of `THR3` [derived, rate]. The callback
  fires on the first draw of that keyframe; it is one-shot because the spawn
  clears the helmet flag and the callback returns when it is 0
  (`0x42F5F0`–`0x42F5F7`) [V]. A port should spawn on the tick the pose
  becomes 4 [H: draw-time vs tick-time].
- **What the callback spawns (`0x42F5F0`):** state `0x800` (weapon 2) → the
  bomb (`0x42F5FE`–`0x42F626`, out of scope); otherwise the helmet projectile
  `0x42F440` from `MAIN`'s `Helmet` record (string `0x4669E0`; `0x412800`
  resolves names in `MAIN`, `0x412992` → `0x4162D0`) (`0x42F62F`–`0x42F652`).
- **One helmet at a time [V]:** the throw needs `0x52C570` ≠ 0 and the spawn
  sets it to 0, so no second throw until the helmet is caught.

#### §2.14.e The helmet projectile (`MAIN` `Helmet`, `0x42F440`/`0x42F660`/`0x42FA50`)

Spawn `0x42F440(entity, x, y)` [V]:

- `0x52C570` := 0 (helmet off), `0x59E944` := 1 (**helmet in flight**),
  `0x52C6F8` := the projectile (`0x42F44C`–`0x42F464`).
- Clip `EINS`; with state `0x40000` (weapon 5) `DREI` and flag `0x2000000`
  instead (`0x42F447`–`0x42F492`). Update `0x42F660`, draw `0x42FA50`, rate
  128, `+0x62` = `+0x60` = 3 (never despawned by the window, §2.13.f)
  (`0x42F495`–`0x42F4B2`). A looping sound `0x13` is started if none is
  playing (channel kept in `0x4645D0`, `0x42F4B6`–`0x42F4CC`).
- Phase `+0x80` := 0 (outbound), `+0x84` := 18, trail index `+0x88` := 0;
  x = the event x; **y = the event y + 16** (+ 5 when ducking)
  (`0x42F4D1`–`0x42F515`); a 16-entry position trail `+0x8C` is filled with
  the start point (`0x42F518`–`0x42F53B`).
- vx := −5.0 when the hero faces left (and the projectile gets `0x8`), else
  +5.0, **plus 3/4 of the hero's vx** (`0x42F53D`–`0x42F590`); vy := +3.0,
  rise rate `+0x11C` := 0.1875 (`0x3000`) and rise limit `+0x118` := −2.5
  (`0x42F569`–`0x42F57A`). Unless the helicopter flag `0x52C52C` is set:
  **Up held** (`0x1000`) → limit −3.25, rate 0.21875, vy 1.5; **Down held**
  (`0x4000`) → rate 0.125, vy 3.0 (`0x42F592`–`0x42F5D5`). Sound `0x30`
  (`0x42F5DC`).

Update `0x42F660` per tick [V]:

- **Hit (first):** while the clip is `EINS` or `DREI`, phase ≠ −1 and no
  death in progress (`0x59C708` = 0): `0x414130(self)` (`0x42F683`–
  `0x42F6AE`). If it marked anything and the clip is `EINS`: clip → `ZWEI`,
  vy := −3.0, vx := 0, phase := 1 (return), `+0x84` := 0, rate 128, and the
  `PLO2` effect `0x4286D0` at (x, y − 20) (`0x42F6BA`–`0x42F709`). So the
  plain helmet **hits once** — every overlapping target on that tick — and
  then only returns (`ZWEI` is not tested again); `DREI` (weapon 5) pierces.
- `0x414130` (`0x414130`–`0x414279`) walks both slot banks (`0x52C5A0`
  entries 0–32, `0x59E768` from 33); for each entity with `0x10000` on the
  projectile's plane whose clip box overlaps the projectile's clip box
  (neither box mirrored) it sets `0x20000`, `+0x54` := the projectile's vx and
  `+0x14` := the projectile (`0x414238`–`0x414252`); returns 1 if it marked
  any. The target's next `0x413E40` returns 1 and clears `0x20000`
  (`0x413E56`–`0x413E6A`).
- Advance the clip (`0x42F70D`).
- **Phase 0, outbound (18 ticks):** vy −= `+0x11C` (`0x42F72D`–`0x42F73D`);
  **hover:** the floor probe `0x413B90(plane, x, y − 48, 8)`
  (`0x42F738`–`0x42F75E`); if it finds a floor and this is not an Up throw:
  d = y − floor + 24, k = `0x200`/`0x400`/`0x800` (1/128, 1/64, 1/32 px/tick
  per px) by slope kind 0/1/2 (`0x42F663`–`0x42F673`, `0x42F794`); on a
  steep floor |vx| decays by 0.125 a tick toward 3.0 (`0x42F79B`–`0x42F7B8`);
  if 0 < d < 40 and vy > −3.0: vy −= d·k; if −40 < d < 0 and vy < 3.0: vy −=
  d·k/2 (`0x42F7BB`–`0x42F806`) — it is pushed toward 24 px above the floor.
  `+0x84` − 1; at 0 → phase 1, `+0x84` := 12 (`0x42F809`–`0x42F829`).
- **Phase 1, return:** x steers toward the hero: target = (hero x − x)/8
  px/tick, at least 4.0 in magnitude; vx moves toward it by 0.34375 a tick,
  clamped to ±5.5 (`0x42F82E`–`0x42F898`). Vertically it first keeps rising
  (vy −= 0.1875) until vy < `+0x118` (`0x42F89B`–`0x42F8B2`), then steers vy
  by 0.1875 a tick toward (hero y + hero box top + 8 − y)/16, at least 1.5
  in magnitude; during a death the target is 500 px higher (it flies off)
  (`0x42F8BE`–`0x42F925`).
- **Integrate** x16 += vx, y16 += vy; store the trail (pose `0xFFFF` once
  caught) (`0x42F928`–`0x42F9A1`).
- **No wall, ceiling or floor collision** — the only level probe is the hover
  probe at `0x42F75E` [V by scan of `0x42F440`–`0x42FA4C`]; the helmet flies
  through terrain, and phase 1 has no probe at all. **No range limit or
  timeout:** it returns until caught.
- **Catch (any phase):** no death in progress, |x − hero x| ≤ 4 and hero y +
  hero box top − 4 ≤ y ≤ hero y + hero box top + 20, phase ≠ −1 → stop the
  loop sound, sound `0x37`, `0x42FB30` (an effect at the hero's head [H]),
  **`0x52C570` := 1, `0x59E944` := 0**, phase := −1 (`0x42F9A7`–
  `0x42FA3B`).
- **Draw `0x42FA50`:** the projectile (unless caught) plus three trail images
  4, 8 and 12 ticks old with a fourth `0x40C270` argument 120, 100, 80
  ((4n + 12)·5 for n = 3, 2, 1; "fading" [H]); when all three trail entries
  are caught-marked it removes itself (`0x412B80`, `0x42FA5D`–`0x42FB20`) —
  about 12 ticks after the catch [derived].
- **Hit box:** the projectile's clip box, `Helmet` `EINS` (−10, −18, 10, −1)
  [M].
- **Numbers [derived, `arith.py`]:** phase-0 vx = 5.0 standing, 6.5 at hero
  vx 2.0, 6.875 at 2.5 → **90 / 117 / 124 px in the 18 outbound ticks**; the
  outbound drop without hover is +21.9 px (Up throw −10.4, Down throw +32.6).
  A full flight with the hero standing still on flat floor: caught after 68
  ticks, farthest 145 px ahead of the hero (including the 22 px release
  offset and the overshoot while turning).
- **Interaction with hurt:** with the helmet in flight a hurt is **not** a
  death (§2.13.g's test is `0x52C570` = 0 **and** `0x59E944` = 0): `0x412E30`
  → `0x42E850`, which releases the projectile and spawns a decorative `Items`
  `HELM` at its position flying off at vy −5.0 (−6.0 with `0x46441C`), then
  `0x52C570` := 0, `0x59E944` := 0 (`0x412EDB`–`0x412EFB`, `0x42E8E7`–
  `0x42E97B`) — the helmet is lost.
- **Level (re)entry:** if a helmet was in flight it is given back (`0x52C570`
  := 1 when `0x59E944` ≠ 0, `0x40F741`–`0x40F753`; `0x59E944` is cleared at
  `0x40FA07`).

#### §2.14.f Helmet, spare, weapon counts and the HUD [V unless marked]

- **`0x52C570` = helmet worn.** Writers: reset 0 (`0x40EE16`), pickup 1
  (`0x42C8FF`), spare pickup 1 (`0x42E7AF`), catch 1 (`0x42FA27`), (re)entry
  restore 1 (`0x40F753`), throw 0 (`0x42F44C`), hurt 0 (`0x412EF1`), death
  0 (`0x410146`, `0x4102DE`; with a helmet the death path first calls
  `0x42E850`, `0x410249`), attract-demo setup 0 (`0x41C970`), `0x4245BB`
  (in the `Cont` (42) handler's address range; its role is [H]), and three
  in `Airs`/`Forc` (`0x41BED4`, `0x41C12D`, `0x41C41E`; not in L1).
- **`0x59E944` = helmet in flight** (set by the throw, cleared by catch, hurt,
  entry).
- **`0x59F1E4` = spare helmet.** An `Items` `HELM` touched while the helmet is
  worn **or in flight** becomes the spare (`0x42C8ED`–`0x42C90B`). The spare
  key (mask `0x46AB54`, **held**) with a spare calls `0x42E690`: the spare is
  cleared and an `Items` `HELM` with a `STAR` overlay falls from the top of
  the view (camera + (160, 40), vy +1.0) (`0x410570`–`0x41058B`,
  `0x42E690`–`0x42E753`); touching it gives the helmet, or the spare again
  if one is worn (`0x42E781`–`0x42E7C5`). Losing the helmet to a hurt with a
  spare and no death in progress drops the spare the same way (`0x42E8A6`–
  `0x42E8B8`). HUD: the spare is drawn in the box (§2.12.d draw 5) as the
  two-layer `HELM` pose (top flag 0, bottom flag 0x80; run index `(tick >> 2) & 7`
  = original keyframe `* 2`) [V by scan].
- **FL79 (the drop, implemented).** `Input.spare` (held) is bound to `S` in both key layouts
  (the default layout's `S` no longer ducks). `pot_items.drop_spare`: needs the spare, no death
  in progress and a free slot of the shared pool; clears the spare and appends a `HELM` pot item
  with `star` set at camera + (`view_w // 2`, 40), vx 0, vy +1.0 [V]; it first moves on the next
  tick. The touch is `pick_up_helmet` (helmet, or the spare again when worn or in flight) [V]. The
  `STAR` ring is the `Items` `STAR` clip (slot 9, rate 68): 4 poses of 4 layers, the same 28x25
  quadrant placed by the keyframe dx/dy (`(0,-2)`, `(-27,-2)`, `(-27,-24)`, `(0,-24)`) with the
  keyframe flags `0x08` = horizontal and `0x10` = vertical mirror [M: measured; the `0x10` meaning is
  inferred from the geometry]. **[H], not read from `0x42E760`/`0x42E7E0`:** a constant fall of
  1.0 px/tick (no gravity, no floor or wall contact; a recording of the original shows a near-constant
  rate, ~70 frames from the HUD frame to the hero), the ring centred 9 px above the item origin
  (on the helmet sprite), the ring's pose timing (the clip's rate), the 40-tick arming delay and
  keeping the spare when the pool
  is full. Not done: the hurt-loses-helmet drop (`0x42E8A6`).
- **Worn helmet on the hero sprite:** `0x52C570` ≠ 0 clears bit `0x2` of hero
  `+0x70`, else sets it (`0x41050F`–`0x410523`); `+0x70` is a draw-layer
  mask whose meaning is [H] ("helmet layer shown" is the reading).
- **Weapon counts / selection.** The six counts are the u16 words of
  `0x466830` (§2.12.c); what a pot's `p1` 2–7 grants (the counter is the **rotated** table `0x466848`, so `p1` = 3 grants selection 4, not 1), the ammo (10, 5, 10, 5, 5, 5 by item index, **set** not added), the pickup, the hover and the HUD are §2.44 (S0-16). The weapon mask (default `0x0080`) newly pressed,
  helmet worn, uses the selected weapon if its count ≠ 0: selection 5 →
  count `0x52C544` − 1, state `0x40100` (a `DREI` throw); 4 → `0x4777D4` − 1,
  state `0x80000` (`BUI1`); 2 → `0x59F320` − 1, state `0x900` (the bomb
  throw); 0 → `0x49C4C0`, state `0x8000` (helicopter, `HEL*`)
  (`0x41084F`–`0x410A47`); 1 (`0x59F1E0`) is the held glide/high jump
  (`0x41052A`–`0x410569`, `0x410633`–`0x41065B`, `0x410B60`–`0x410BB1`).
  Selection is made in a **weapon wheel**: the `0x0100` input newly pressed
  on the ground with no `0x000F` bit held (`0x40FC9D`–`0x40FCD6`) creates
  `0x430BA0` (an `Icons` entity, hero state \|= `0x80` → clip `WAHL`, inputs
  cleared while open, `0x40FCDB`–`0x40FCEC`); Left (`0x8000`) / Right (`0x2000`)
  step `0x52C58C` +1 / −1 through 0–5 with sound `0x41` (`0x430DAF`–`0x430E07`);
  `Select` again closes it. The ring, the turn, the close, the freeze of the whole
  game while it is open, the sounds and the state are specified in §2.43 (S0-15). This replaces
  §2.12.c's former "owner not identified".
- **In L1 [derived]:** all six counts are 0 at reset and L1 has no source of
  them (the three `Pots` hold `HELM`, 5 coins, `HELM`; `Pots` content 2–7 is
  the weapon pickup) → **no weapon mode is usable in L1**; the HUD shows
  `Icons` `FUNF` (selection 1) with count "0" drawn with the `0xA0`
  argument all level long. **A helmet throw changes no count**: the HUD's
  weapon count does not move on a throw (plan 47 AC11b expects it to fall —
  it does not; the only helmet-related HUD element is the spare in the box).

#### §2.14.g TUMB, and the verdict [V unless marked]

- **Input:** Down held (`0x464435` & `0x40` = `0x4000`) **on the ground**
  (state `0x1` clear) with the hero's floor kind `0x52C574` = 2 (a steep,
  `0xF0` cell, §2.9) → state \|= `0x8`, `0x46AB4C` := 180, `0x4770B0` := 3,
  sound `0x33` via `0x40D570(0, 0x33, 0x1E)` only when not already tumbling
  (`0x410757`–`0x4107A6`).
- **Duration:** re-armed every tick while that holds; otherwise cleared when
  the `TUMB` clip wraps or the hero is airborne (`0x4107AD`–`0x4107C9`).
  `TUMB` 9 poses rate 64 [M] → 36 ticks per loop [derived]. Afterwards
  `0x4770B0` = 3 gives `DIZZ` while standing still (§2.6.2 a row 28) until
  `0x46AB4C` counts 180 down (`0x4107D0`–`0x4107E1`).
- **Motion:** state `0x8` is read only by the trigger and the clip selector
  (`0x410778`, `0x411C56`) [V by scan] — TUMB has **no motion of its own**;
  any slide is the steep-slope ground behaviour: row 3 (run: 7) of the movement table, §2.17.d, traced in §2.26 (FL39).
- **Hit box:** `TUMB`'s box (−12, −41, 12, −9) [M]; same test and the same
  contact protection as SPIN (§2.14.c).
- **L1 [M, `l1_attack.py`]:** 18 `0xF0` cells in three 6-cell runs: x
  1648–1743 y 272–367; x 2128–2223 y 272–367; x 2688–2783 y 288–383. The
  `Henchlemming`s at (2115, 265) and (1597, 246) start 36 and 93 px
  (|dx| + |dy| to the nearest steep cell centre) from one; the others 252–1217.
- **Verdict: cheap [V for the rule].** The kill side is one state bit, one
  clip and the shared hit test, all already needed for SPIN; nothing new in
  the projectile or the targets. What is *not* cheap — the steep-slope ground
  motion while tumbling — is FL7's open item, not TUMB's: FL15d can port the
  TUMB hit and leave the slide to whatever FL7 does on `0xF0` cells, labelled
  [H] (resolved in §2.26: it is the steep row of the table).

#### §2.14.h What a hit does [V unless marked]

Drawing [H]: a live `Pots` (not shattered) was drawn as `Krug` `CLAY` pose 0 at the
placement origin in `play`/`slice` (FL38: only once it is hit; a closed pot hops, §2.24.a). The non-art contact keyframe (sprite 169, step 0)
is dropped, so pose 0 is the first art keyframe (step 3, 36x28). **Superseded by §2.24.a:** that
frame is the open, lid-less pot; the original never leaves it static (the hop of `0x42C060`), and
the lid is baked into the other `CLAY` poses. The hop/squash, the LID fly-off, ROCK and the BOOM
debris are not drawn. It is drawn through `CLAY`'s own palette slot (6 [M], §2.11.e).

Drawing the bag and the coins (FIX-F): a bag that no longer hangs is drawn as its
record's `JUMP` clip (from the level world, rate 128), pose `min(+0x6A >> 8, last)`, with
top-left = (bag x, bag y) + (dx, dy) — that the bag position is the clip origin is [H];
each coin is `Items` `COIN` (MAIN, 8 keyframes, slot 0 [M]) at (coin x, coin y) + (dx, dy),
all coins on one phase (`tick × rate >> 8`, looped) [H]. The orange/yellow markers remain
only when a clip does not resolve.

- **`Henchlemming`** (`0x42DDE7`): defeat `0x42CD00` then `0x430320`, y − 10
  (§2.13.g). `0x42CD00`: a `MAIN` `Classic` lemming (string `0x466984`) in
  `CLA1`, update `0x42CE30`, y − 2, vy −4.0, **vx = hero vx / 2** (the hero's
  `0x59F24C` even for a helmet kill), mirrored when vx < 0, `+0x88` := 40 +
  random & 63, sounds `0x43` and `0x39` (`0x42CD4E`–`0x42CDDC`); **`+0x4` :=
  0** (`0x42CD18`: never respawns within the life; a death's rebuild re-creates it, §2.31); **freed-lemming counter `0x52C5A8` + 1**
  (even if the `Classic` could not be created), at 50 → bonus flag `0x59C718`
  := 1 and counter 0, HUD flash `0x52C700` := 60 (`0x42CD1B`–`0x42CD3C`);
  **one coin when the enemy's x is odd** (`0x42CDE4`–`0x42CE1E`: coin vy
  −6.0, vx = 2/3 of (the lemming's vx ± 0.5), which is also written back to
  the lemming). With no `Classic` (full pool) there are no sounds and **no
  coin** either (`0x42CD48` returns first; FL33, §2.23.b). **Score: none** — the game has
  no score counter; `0x42CD00` writes only `0x52C5A8`, `0x59C718`, `0x52C700`
  and the new entities [V by scan]. L1: 8 enemies → at most 8 freed lemmings,
  coins for the five odd-x placements of §2.13.i [derived].
- **`Moneybag`** (`0x428287`): on the hit `+0x8C` := 1, clip `JUMP` at rate
  128, |vx| = 1.0 + (x & 31)/64 signed like the hitter's vx in `+0x54` (0 →
  right), y + 32, `0x10000` cleared, default draw, depth 0, **despawn class
  `+0x62` := 2** and **`+0x4` := 0** (never respawns within the life; §2.31)
  (`0x428297`–`0x4282FC`). Falling: wall bounce (`0x412F50`), gravity
  0.1875 capped 5.0, landing probe `0x414450` (`0x42837A`–`0x4283D9`); on
  landing sound `0x4A`, vy := −4.0, `+0x90` := 1 (`0x4283DB`–`0x4283EA`).
  While `+0x90` = 1 it animates (no motion); **when the pose position is
  exactly `0x200` it releases 3 coins** (velocity pairs from `0x4645E8` at a
  random start 0–3, y − 19) (`0x428323`–`0x428373`); when the clip wraps
  `+0x90` := 0 and it hops (vy −4.0 kept) (`0x42830C`–`0x428319`).
  **Q56 answered: a burst on every landing**, not once — the update never
  removes the bag (no `0x412B80`/`0x412C50` in `0x428210`–`0x4283FB` [V by
  scan]); it stops only when the despawn window releases it (class 2: outside
  camera ± (340, 140), §2.13.f) [V], and it cannot come back. On flat ground
  one cycle is 42 airborne + 12 animation ticks = **3 coins every 54 ticks**
  [derived, `arith.py`]. L1 bags: (2104, 304) |vx| 1.375; (2175, 365) |vx|
  1.484375 [M + derived]. Burst at the 4th animation tick [derived]. In L1 the bags
  reach a pit after 4–5 landings and are released by y: 12 or 15 coins each (§2.16.c).
- **`Pots`** (`0x42C067`): sound `0x11` only when the hitter is not the hero
  (a projectile) (`0x42C07A`–`0x42C087`); a `Generator`-spawned pot gets
  `+0x4` := 0 (`0x42C08F`–`0x42C099`); despawn class 2, clip `CLAY`, update
  `0x42C2E0`, 40-tick delay (`0x42C0A0`–`0x42C0BF`); a `LID` child flies off
  at vy −6.0, vx ±2.0 by the hero's vx sign (`0x42C0C9`–`0x42C132`). Content
  `+0xA8` (= placement p1, `0x42BEED`–`0x42BEF1`) on landing
  (`0x42C34D`–`0x42C56B`): p1 < 0 → −p1 coins from the `0x4645E8` table
  (the (1238, 464) pot: p1 −5 → **5 coins**, `0x42C37C`–`0x42C3BC`); 0 → an
  `Items` `HELM`; 1 → `UP`; 2–7 → a weapon icon; then content := −200
  (empty) (`0x42C56B`). The item: delay 40, vy −5.5, vx ±1.25 by hero vx
  sign (`0x42C3C3`–`0x42C470`). After the 40-tick delay **the next hit
  shatters the opened pot**: one coin if its x is odd (vy −6.0, vx 2/3 of the
  hitter's vx), sound `0x1C`, then `0x430690(self, 0x1400)` turns it into
  `BOOM` debris (clears `0x10000` and `0x80000`, depth 2, update `0x430840`,
  draw `0x4308F0`) (`0x42C575`–`0x42C5DB`, `0x4306E1`–`0x430833`); the
  debris (7 pieces, own update `0x430840`) is §2.29. The `Pots` init's "skip a helmet
  pot when the hero already has a helmet" rule (`0x42BEFA`–`0x42BFB8`)
  applies only to placements with flag bit `0x0001`; L1's three have
  `0x2000` [M] → not applied.
- **`Thief`**: knocked away, no kill or reward (§2.12.b row `Thief`); ported in FL50 (§2.30), with a placeholder hit box [H].

#### §2.14.i The helmet-less L1 start [V + M]

- The hero **starts L1 without the helmet**: reset `0x40EDC0` zeroes
  `0x52C570`, `0x59F1E4` (`0x40EE16`–`0x40EE1B`) and the six counts; the only
  level-entry write (`0x40F753`) restores a helmet that was in flight; no
  `Start`/placement init sets it [V by the writer list of §2.14.f].
- **L1 has no `HELM` placement** (no `Items`/`Helmet`-like name in any
  `MEDIEVAL` plane) [M]. Its helmets come from **two `Pots` with p1 = 0**:
  (521, 560), spawned by the `Generator` at (424, 560), and (2032, 240), by
  the `Generator` at (1934, 272); the third, (1238, 464) by (1129, 544), holds
  5 coins [M, `l1_attack.py`, §2.12.b].
- **Consequence [derived]:** the throw needs the helmet, the first helmet is
  inside a pot, and a pot opens only on a hit → **the first attack of L1 must
  be a SPIN** (or TUMB) that opens the pot at (521, 560); from then on the
  helmet throw is available until the helmet is lost (a hurt while worn or
  in flight, or a death). The first `Henchlemming` (701, 542) lies after that
  pot. The throw needs no weapon count.

#### §2.14.i-bis The FL15d witness script on L1 [M, engine run]

Engine measurement (FL15d, not an executable read), `slice --section 0 --sublevel 0
--input <script> --frames 540`; the script is a JSON list of held keys per tick, run-length
encoded here as `keys x ticks`: `right x198, right+jump x1, right x2, right+jump x1, right x2,
right+jump x1, right x43, right+throw x1, right x3, right+throw x1, right x3, right+throw x1,
right x96, right+jump x1, right x132, (right+jump x1, right x2) x5, right+jump x1, right x35` (540 ticks).
It prints `fired: generator at (424, 560) at tick 162`, `opened: pots 0 at tick 206, +helmet`,
`kill at tick 265: henchlemming 0 by helmet`, `kill at tick 506: henchlemming 2 by spin`,
`fired: generator at (1129, 544) at tick 516, spawned placements [24]`. Not reached: the
`Pots` at (1238, 464) stands on a ledge 80 px above the floor the walk is on (a jump apex is
33 px); getting there needs the `Rope`/`Jumppad` route (FL16), so the +5 coin opening is
unit-tested on a synthetic level only. `Moneybag`s were left unhit per the maintainer's Q54
answer of 2026-11-28 (D8); D9 (2026-11-29) and the executable (§2.16.a, Q63) say an attack
does knock down a *hanging* bag, so this engine run is not the original's rule.

#### §2.14.i-ter The FL16 witness solver and the `--input` replay [M, engine run]

Everything here describes **our engine**, not the retail game; every assumption is `[M]`.

- **Format [M].** A witness is a JSON list, one element per tick, each a list of the `Input`
  field names held on that tick (`left`, `right`, `jump`, `down`, `throw`), e.g.
  `[["right"],["right","jump"],[]]`. `slice --input FILE` replays it from the Start state; after
  the list ends no key is held. `--ticks` defaults to the script length when `--input` is given
  (`--frames N` still wins). The run ends on `result: level complete at tick N`, on
  `result: life lost at tick N: henchlemming i` (the tick of the engine's own `life lost` event
  and `GameState.hurt_by`; exit 0), or on the existing `did not reach exit` / `game over` line.
  Without `--input` a hit does not stop the run (FL15 behaviour).
- **`solve` [M].** `solve GAME_DIR --section S --sublevel L --out FILE [--enemies on|off]
  [--node-limit N] [--time-limit SECONDS] [--collect] [--coins N] [--prefix FILE]` is a weighted A*
  (weight 3, heuristic = remaining x distance through the waypoints / 2.0 px per tick plus a
  quarter of the y distance) over the engine's own `GameState.tick`. Nodes are pickled copies of
  the state (the `Level` is shared); the dedupe key is the player state, the collected set and
  the pot states, plus, with enemies on, the tick mod 12, the camera easing and the enemy
  tuples; airborne `y`/`vy` are bucketed (4 px, 0.5 px/tick) in that key only. The route that
  is returned is always replayed from a fresh state and must complete at the same tick, else
  the result is `no route: internal ...`.
- **Macro-moves [M].** `left`/`right`/none x `jump` held or released x 2, 6 or 16 ticks; `down`
  for 6 ticks; with the helmet a one-tick `throw` press with each direction. A SPIN is a
  `jump` press while airborne, i.e. a released tick followed by a held one. A path whose
  `lives`, `hurt_timer` or `death_timer` show a hit (a lost helmet counts) or that falls into the
  pit is pruned. With collect on (default) the Exit only counts once every Moneybag is
  collected; the two Moneybag orders (by x, then reversed) are tried, 2/3 of the budget first.
  The witness is written outside the repository and the game folder (`--out` inside either is
  refused) and is never padded: a route under 1,495 ticks prints a note.
- **Named causes [M].** `no route:` names the node limit or the time limit, an exhausted
  space, a missing `Exit` placement or a prefix that already loses a life, and always the
  furthest *grounded* x reached. When the level has `Jumppad`/`Rope` placements it adds that the
  engine has no behaviour for them, so a route that needs one cannot be found.
- **Landing-graph pre-check [M].** Before the A*, `solve` runs `reach`: a best-first (closest to the goal) exhaustive search over
  *grounded landing states* with enemies off. An edge is a macro plan (walk 8 ticks either way;
  jump held 1/3/6/10/14/20 ticks x direction kept 0/10/25/45 more ticks, both directions, plus an
  in-place jump) followed by idling until the hero stands still (at most 80 idle ticks; a plan
  that loses a life or falls into the pit is dropped). A state is new by `(x // 2, y, moving
  right, moving left, Moneybags collected)`. The first `complete` state (every Moneybag when
  collect is on) ends it and its witness is replay-verified; an **emptied queue** is the verdict
  `no route: the reachable space is exhausted (N landing states); furthest grounded x X at y Y
  (tick T); <Rope/Jumppad placements within 200 px beyond that point or above it>; rope hang
  edges: A tried, B hangs reached; pad launches: C` (or `the engine has no X behaviour for N
  placement(s)` when the engine built fewer entities than the level places, or `rope edges
  disabled` / `pad edges disabled` when `reach(..., ropes=False / pads=False)` switched an edge
  kind off). Exhausted means exhausted *for this plan set*, not a proof
  about the retail game. With enemies on, the same exhaustion is reported as `without enemies
  already: ...` and the enemy A* is skipped; if a route exists the A* runs and its failure keeps
  `route exists without enemies (N ticks)` in the cause. A limit stop falls back to the A*.
- **Fallbacks [M].** `--enemies off` searches without the Henchlemmings: a route for the
  geometry only, which a replay with enemies may fail with `life lost ...: henchlemming i`.
  `--prefix FILE` plays a scripted segment (same format, e.g. the §2.14.i-bis helmet/attack
  segment) first; the search starts after it and the witness includes it (R11 scripted witness).

#### §2.14.i-quater Witness on the extended engine (FL21) [M, engine run]

Engine measurement on the real L1 (section 0 sub-level 0 = MEDIEVAL, playfield plane 0) with
the FL17-FL20 engine (Rope, Jumppad, Moneybag, rope/pad-aware `solve`), 2026-11-30. Only
numbers and verdicts are recorded; the witness JSON and frames are kept outside Git.

| Run | Command (after `solve GAME_DIR --section 0 --sublevel 0`) | Verdict |
|---|---|---|
| enemies off | `--enemies off` | `route found: 2049 ticks (nodes expanded 2335, 73.6 s)`; the solver's own replay from a fresh state completes at that tick |
| enemies on | (default) | `no route: route exists without enemies (2049 ticks); with enemies the search stopped: time limit 226 s reached after 19055 nodes; furthest grounded x 1443 px at tick 680` |
| enemies on, scripted prefix | `--prefix` = the 537-tick §2.14.i-bis segment | `no route: route exists without enemies (1994 ticks); ... time limit 226 s reached after 17073 nodes; furthest grounded x 1449 px at tick 683` |

- **Rope and Jumppad are now used [M].** The 2049-tick route grabs 5 ropes (jump releases at
  ticks 579, 711, 737, 1055, 1187). The 1994-tick route (with prefix) grabs a rope at (1161, 293).
  The 3 Jumppads see 0 touches in the first route.
- **Replay with enemies (R9) [M].** `slice --input` of the enemies-off route prints
  `life lost at tick 1293 ... respawn (89, 367)` then `result: life lost at tick 1598:
  henchlemming 0`; the prefixed enemies-off route prints `result: life lost at tick 1371:
  henchlemming 4` (contact at (1397, 432)). `slice` has no enemies-off switch, so the
  `level complete` line for the enemies-off route is the solver's internal replay only.
- **Coins [M].** Both replays print `coins: 0` (no pot or bag reached; the prefix route
  `coins: 2`, both from Henchlemmings). The Pots at (1238, 464) and the 2 Moneybags are not hit.
- **Status.** AC8 on real data: pass for geometry (route exists, 2049 >= 1,495 ticks, enemies
  off). AC12 (a route that completes with enemies on): **fail** - neither the full search nor
  R9 nor R11 (scripted attack segments + search) produced a completing witness. The
  enemies-on A* ends at the time limit with the furthest grounded x about 1443-1449 px, so the
  cause is search capacity (an unexplored enemy-state space), not a proven absence of a route.
  The maintainer's fallback is playing L1 by hand; a next card could add enemy-aware pruning or
  scripted attacks at the Henchlemmings met around x 1397 (the contact above).

#### §2.14.j Constants for FL15b–FL15e (D5)

| Name | Value | VA | Grade |
|---|---|---|---|
| `SPIN_TRIGGER` | jump newly pressed, airborne, `0x59E94C` < `0x9000` | `0x41074D` | [V] |
| `SPIN_RATE` | 128 | `0x411FDF` | [V] |
| `SPIN_GROUND_TICKS` | 15, then to the wrap | `0x410EE1`, `0x412024`–`0x41202D` | [V] |
| `SPIN` loop | 16 ticks | — | [derived] |
| `THROW_HOP_VY` | −4.0 | `0x41083C` | [V] |
| `THROW_RELEASE_POSE` | 4 (`THR1`, `THR2`), 2 (`THR3`) | — | [M] |
| release offsets | (22, −41) / (25, −24) / (14, −26) | — | [M] |
| `HELMET_SPAWN_DY` | +16, +5 ducking | `0x42F4F2`–`0x42F4FD` | [V] |
| `HELMET_VX` | ±5.0 + 3/4 hero vx | `0x42F54C`/`0x42F55A`, `0x42F560`–`0x42F590` | [V] |
| `HELMET_VY0` | +3.0 / 1.5 Up | `0x42F569`, `0x42F5B9` | [V] |
| rise rate | 0.1875 / 0.21875 Up / 0.125 Down | `0x42F570`, `0x42F5AF`, `0x42F5CB` | [V] |
| rise limit | −2.5 / −3.25 Up | `0x42F57A`, `0x42F5A5` | [V] |
| `HELMET_OUT_TICKS` | 18 | `0x42F4D1` | [V] |
| hover | height 24, window ±40, gains 1/128, 1/64, 1/32 | `0x42F78D`, `0x42F663`–`0x42F673` | [V] |
| return | accel 0.34375, cap 5.5, min x speed 4.0 | `0x42F82E`, `0x42F84B`/`0x42F85E` | [V] |
| vertical return | step 0.1875, min 1.5, aim box top + 8 | `0x42F917`/`0x42F920`, `0x42F8F8`/`0x42F90B`, `0x42F8CD` | [V] |
| hit bounce | vy −3.0, vx 0 | `0x42F6CD`/`0x42F6D4` | [V] |
| catch window | x ± 4, y box top − 4 … + 20 | `0x42F9CE`–`0x42F9EC` | [V] |
| `TUMB` trigger and timers | 180 / 3 | `0x41078A`/`0x410794` | [V] |
| `Moneybag` hit | \|vx\| 1.0 + (x & 31)/64, y + 32, g 0.1875 cap 5.0, bounce −4.0, burst at pose position `0x200`, 3 coins | §2.14.h | [V] |
| `Pots` re-hit delay | 40 ticks, then the next hit shatters it | `0x42C0BF`, `0x42C5DB` | [V] |
| defeat | counter + 1, flash 60, 50 → bonus | §2.14.h | [V] |
| boxes `SPIN` (−7, −50, 7, −8), `TUMB` (−12, −41, 12, −9), `Helmet` `EINS` (−10, −18, 10, −1) | read from the user's data at run time — not constants | — | [M] |
| sounds | `0x2B` spin, `0x30` throw, `0x13` flight loop, `0x37` catch, `0x33` tumble, `0x11`/`0x1C` pot, `0x4A` bag landing, `0x43`/`0x39` defeat | — | ids [V]; meanings [H] |

#### §2.14.k Builder list (FL15b–FL15e) with `[H]` fallbacks

- **FL15b (SPIN):** (1) the trigger of §2.14.c on the jump edge (needs an
  edge-detected jump input; the engine's `Input` has a jump flag — FL15b
  derives the edge itself); (2) `SPIN` drawn while airborne-spinning and for
  15 ticks after touchdown then to the loop's wrap, rate 128; (3) no motion
  change, facing frozen; (4) contact protection while `SPIN`/`TUMB`;
  (5) `attack_hits(snapshot)` = the current `SPIN`/`TUMB` clip box at the
  hero, unmirrored, applied on the **next** tick's target update (or the
  same tick, labelled [H], if the engine's order differs); (6) no cooldown
  timer. `[H]` fallback: if the engine cannot draw `SPIN` yet, a named
  constant 16-tick loop with the box above.
- **FL15c (helmet throw):** `helmet_worn`, `helmet_in_flight`, `spare` and the
  six counts (all 0 at start); `HELM` pickup from the two L1 pots; the throw
  on the throw edge with the hop, `THR1`/`THR2`/`THR3`, release at pose 4
  (tick 11 of `THR1`) at the keyframe offset + (0, 16); the projectile of
  §2.14.e with phase 0 (18 ticks, hover), phase 1 (homing), catch, no terrain
  collision; one at a time. `[H]` fallbacks: if the floor probe cannot be
  called from the projectile, phase 0 without hover (labelled); if the
  event-keyframe offset is not available, (22, −41) as a named constant.
  `slice` prints `helmet thrown, count a -> b` with **a = b** (the counts do
  not change; the helmet flag does) — the card should print the helmet flag
  instead.
- **FL15d (hits):** the projectile marker `0x414130` (all overlapping
  `0x10000` targets, once per plain helmet, then the `ZWEI` return); the
  `Henchlemming` defeat (no respawn, freed + 1, coin on odd x, `Classic`
  lemming pop, no score); the `Moneybag` (fall, bounce, 3 coins **every
  landing**, released by the class-2 window, never respawned); `Pots` (open,
  contents, 5 coins at (1238, 464), the helmet at (521, 560) and (2032,
  240), the second hit shatters it, with one coin if its x is odd); TUMB hit (cheap; the slide is FL7's
  `[H]`). The `Thief` was not hit-tested by FL15d; since FL50 it is (knock-away only, §2.30). `[H]` fallback: if the window is not
  ported, stop a bag after a named number of bursts and say so in `slice`.
- **FL15e (HUD):** the weapon icon `Icons` clip by selection (`FUNF` for 1)
  at (27, 30) and the count of the selected weapon at (35, 41)/(30, 41),
  drawn with the `0xA0` argument when 0 — in L1 always `FUNF` "0" [derived];
  the spare helmet in the box (§2.12.d draw 5). No change on a throw.

#### §2.14.l What stays open

Q58 is answered (§2.14); Q56 answered (§2.14.h); Q57 answered by the
maintainer (D7) and TUMB graded cheap. `[H]`: the steep-slope ground motion
(§2.9), whether the throw event fires on the tick or the draw, how a control
scheme row is chosen, `+0x70` bit `0x2`, `0x42FB30`'s effect, sound meanings,
the role of `0x4245BB`, the `0x40D570` sound-call variant.

#### §2.14.m FL15c implementation notes

Module `engine/helmet.py` (hero side only; no target is touched, the hit is FL15d). Pure
step functions over `GameState`, no random number drawn.

- **Input and counters.** `Input.throw` is level-triggered; the edge comes from
  `Player.prev_throw`. `GameState` carries `helmet` (`0x52C570`), `helmet_flying` (`0x59E944`),
  `spare_helmet` (`0x59F1E4`), `weapon_select` (`0x52C58C`) and the six `weapon_counts`; the reset
  values are `False`, `False`, `False`, 1 and `[0]*6` (§2.14.i). The throw needs the helmet worn
  and reads no count (counts never change; the log line `helmet thrown, count 1 -> 0` is the
  label of the event, not a count change).
- **`pick_up_helmet`** [V `0x42C8E8`–`0x42C90B`]: if the helmet is worn or in flight the spare
  flag is set, else the helmet is worn. Only FL15d's `Pots` call it. A helmet in flight is given
  back on level (re)entry [V `0x40F741`–`0x40F753`].
- **Throw.** On a new throw edge with the helmet worn and no throw in progress, the hero hops
  (`vy` −4.0, unless airborne or ducking) and plays `THR1`/`THR2`/`THR3` one-shot at rates
  96/91/64 (7/7/5 poses). The release pose is 4/4/2 with offsets (22, −41)/(25, −24)/(14, −26)
  from the feet origin, x mirrored by facing [M]. `spawn_projectile` runs when the release pose
  is reached, after the hero update; the helmet first moves on the next tick. A hurt cancels
  a throw in progress (`Player.cancel_throw`).
- **Projectile** (`Projectile`, §2.14.e): spawned at the keyframe offset + 16 (+5 when
  ducking); out for 18 ticks at vx 5.0 + 3/4 of the hero's vx by facing, vy 3.0, rise 0.1875
  (0.125 with Down held) to −2.5, hovering 24 px over the floor; then the homing return
  (vx cap 5.5, vy step 0.1875); no terrain collision. Caught within the hero's catch window
  → `helmet` back, `helmet_flying` off; the caught projectile is removed 12 ticks later
  [derived]. Box (−10, −18, 10, −1), not mirrored [M]; trail of 16 positions.
- **Hurt interplay.** A contact hurt with the helmet worn **or in flight** (`0x52C570` or
  `0x59E944` [V]) takes the helmet-lost path: helmet and flight flag cleared, projectile
  released, `hurt_timer` 180, no death; the hurt also cancels a throw in progress and a spin.
  A pit death while the helmet is in flight gives it back (`_return_helmet`).
- **`attack_hits(snapshot)`** returns the `SPIN` box (when spinning) followed by
  `helmet_hits(snapshot)`: the helmet's world box, `[]` when none or caught. This is the one query
  FL15d reads.
- **`Snapshot` fields** (old saves load with defaults): `helmet_flying`, `spare_helmet`,
  `weapon_select`, `weapon_counts`, `throw_active`, `throw_clip`, `throw_phase`,
  `throw_released`, `prev_throw`, `projectile` (a dict, `Projectile.to_dict`).
- **Slice report.** A `helmet:` block (`helmet_report`): the start state, spare, weapon and counts,
  plus a `final:` line when the helmet state changed; the `attacks:` block prints the throw rules
  line after the SPIN one.
- **`--helmet` QA hook** (`slice --helmet`, `run_slice(start_helmet=True)`): L1 holds no free
  `HELM` (its helmets are in two `Pots`, FL15d), so the hero starts without the helmet and the
  throw is exercised synthetically or with `--helmet`.
- **`[H]` list** (exactly as `RULES_LINE` in `helmet.py`): the return rising stage is bounded by
  the 12-tick counter; the hover is omitted when there is no floor; the Up-held variant is not
  implemented (no up input); spawn on the tick vs on the draw; the catch box uses the `STA1` top;
  the trail is drawn opaque (fade not drawn); sounds `0x30`/`0x13`/`0x37` are not played; the
  `HELM` drop on a hurt is not drawn; a throw is cancelled by a hurt; target hits are FL15d.

### 2.15 Rope and Jumppad, hero side (2026-11-29, FL4d)

Recovered by a read-only objdump pass over `LOMAX.EXE` for the first-level plan
([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md) rev 4, the
extension for FL16's R1 no-go; Q61 Rope, Q62 Jumppad). §2.12.b read the *object* side of
`Rope` (67 → `0x429F60`) and `Jumppad` (68 → `0x433ED0`); this section reads what the
**hero** does under the states those objects set. Grades as in §2.10: **[V]** the cited
instruction was read in the listing (objdump only, nothing executed), **[M]** measured by
the named command, **[H]** a guess, **[derived]** computed from [V]/[M] inputs by the named
script. Hero globals as in §2.14 (x `0x59F23C`, y `0x59F240`, 16.16 x/y `0x59F244`/`0x59F248`
with integer words `0x59F246`/`0x59F24A`, vx `0x59F24C`, vy `0x59F250`, flags `0x59F258`,
state `0x49C4C4`, hold counter `0x59E94C`, lockout `0x59E764`). Hero x/y are the **feet
point**: every `Hero` clip box has its bottom at −1…−10 and is centred near 0, e.g. `STA1`
(−9, −41, 9, −1), `SPIN` (−7, −50, 7, −8) [M, `fl4d_probe.py`].

**Reproduce.** Scratch files outside the repository, not committed:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl4d/dis.txt
sh r.sh 413d60 413e3e     # grab test                       (r.sh prints an address range of dis.txt)
sh r.sh 429f60 42a2e8     # Rope init, idle update, held update, draw
sh r.sh 40fbde 40fbfe; sh r.sh 410590 410757; sh r.sh 410b0a 410c24; sh r.sh 410d3d 410f09
sh r.sh 4117b1 41193e     # selector row 13 (CLIM/CLI2/CLI3/CLI4)
sh r.sh 433ed0 434010; sh r.sh 413510 4136b0; sh r.sh 40eedf 40ef45; sh r.sh 410f09 41113e
sh r.sh 4161b0 41620b     # pose advance
sh r.sh 412740 412790     # spawn: placement flags -> +0x58 / +0x60 / +0x62
objdump -s --start-address=0x466870 --stop-address=0x466882 "$LOMAX_GAME_DIR/LOMAX.EXE"   # pad height table
sh writers.sh             # hero-global writers inside each L1 handler's table range
env PYTHONPATH=src python3 fl4d_probe.py "$LOMAX_GAME_DIR"    # placements, foot floors, clip headers
python3 fl4d_arith.py --pad-rate 103                           # every [derived] rise/tick below
env PYTHONPATH=src python3 -m lomax_modern solve "$LOMAX_GAME_DIR" --section 0 --sublevel 0 --enemies off --out /tmp/fl4d/w.json
```

`fl4d_probe.py` loads L1 with the repo's own loader (`engine.level.load_level`, as `solve`
does) and its clip reader; it prints numbers only. `fl4d_arith.py` replays the 16.16 order
of §2.15.d/§2.15.g in integers. `writers.sh` greps two-operand writes and single-operand
`inc`/`dec`. The two Python scripts were written for this pass (delegated, then re-run
here; the clip-box word index was corrected and checked against `SPIN`'s known box) and,
like `r.sh`/`writers.sh`, are not committed.

#### §2.15.a Rope: the grab (`0x413D60`, called by the idle update `0x429FC0`)

| Item | Rule | VA | Grade |
|---|---|---|---|
| Re-grab delay | The idle update first tests `+0x80`: non-zero → decrement and return **without** a grab test. A release sets `+0x80` := 10, so the grab test runs again on the **11th** tick after the release tick. Per rope: another rope can be grabbed at once | `0x429FC5`–`0x429FD7`; `0x42A02E`, `0x42A08C`, `0x42A161` | [V] |
| Blocked by | state `0x20000` (helicopter), death timer `0x59C708` ≠ 0, hurt timer `0x59E938` **> 0** (a landing negates it, `0x410EC8`–`0x410ED3`, so a hurt hero that has touched down can grab again), the rope on another plane (`+0x5E` ≠ `0x59F25E`). No test of `+0x58`, of state `0x10` (already on a rope), of vx or of vy | `0x413D61`–`0x413D99` | [V] |
| Airborne only | state bit `0x1` must be set, else return 0. **A hero standing at the rope's foot cannot grab it**: it has to jump (or walk off a ledge) | `0x413D9F`–`0x413DAB` | [V] |
| x window | rope x − 2 ≤ hero x ≤ rope x + 2 (integers, inclusive) | `0x413DAC`–`0x413DC1` | [V] |
| y window | rope y + 20 ≤ hero y ≤ rope y + L + 20, **hero y = the feet point**, L = p1 · 32 (`+0x84`, pushed by `0x429FD8`) | `0x413DC3`–`0x413DDE`; `0x429F9A`–`0x429FA1` | [V] |
| Rising or falling | No velocity test: a rising and a falling hero grab alike, on the first tick both windows hold (the rope updates before the hero, §2.13.f, so it sees the previous tick's position) | `0x413D60`–`0x413E31` | [V] |
| On success | hero x := rope x (integer and the 16.16 high word; the x fraction is kept); vx := vy := 0; state \|= `0x1010` then &= ~`0x400400` (clears the Jumppad bit `0x400` and `0x400000`); SPIN cancelled (`0x59F164` := 0, `0x498F70` := 0); `0x59E94C` := −1. Facing (`0x59F258`) is **not** changed. The rope's update becomes `0x42A000` | `0x413DE0`–`0x413E27`; `0x429FEC` | [V] |
| Boarding from the ground in L1 | foot floor − span bottom (positive = the floor is below the span): (1326, 269) **15 px**; (1163, 407) **21**; (1161, 129) **39**; (1972, 309) **52**; (2027, 291) **121** [M, `fl4d_probe.py`]. A straight tap jump rises 19.375 px, a straight jump held ≥ 20 ticks 69.6–81.5 px, a moving jump held throughout 81.5 px [derived, `fl4d_arith.py` D/C]. So a tap boards only the first; holding the jump boards all but (2027, 291), which needs a ledge or another rope | — | [M] + [derived] |

#### §2.15.b Rope: the hero while held (state `0x10` / `0x1000`)

State bits, not inputs: `0x10` = "held by a rope" (it gates the hero code below), `0x1000` =
"rope climb" (selector row 13 and the release hop). Each tick the rope update (`0x42A000`,
before the hero) clears `0x2000`/`0x4000` and sets `0x2000` when it moved the hero up and
`0x4000` while Down is held. They share their values with the **held-input** masks Up
`0x1000` and Down `0x4000` (word `0x464434`), but nothing copies one into the other.

| Item | Rule | VA | Grade |
|---|---|---|---|
| Hero input | While state `0x10` is set the hero tick **zeroes its own copy** of both input words (held `0x464434`, new `0x464438`) and restores them on exit, so the hero's own jump, throw, walk, duck and SPIN code see no key; only the rope update (which runs first, with the real input) reacts to keys | `0x40FBDE`–`0x40FBF8`; restore `0x4120B2`–`0x4120CE` | [V] |
| Gravity, motion | Gravity is still added (state `0x1` stays set), then **vx := vy := 0** when `0x10` is set, so the vertical integration and x += vx move nothing; the floor probe (`0x413B90`) still runs | `0x410B0A`–`0x410BCF`, `0x410BD4`–`0x410BE4`, `0x410BE9`–`0x410C46` | [V] |
| Landing while held | The touchdown test still runs; with vy = 0 it passes only on a slope cell (kind 1: vy > −1.5; kind 2: vy > −3.25), never on flat floor (kind 0 needs vy > 0). A touchdown clears `0x1`/`0x400`/`0x400000` but **not** `0x10`/`0x1000`, so the hero stays held. None of L1's span bottoms reaches its foot floor (§2.15.a), so it does not happen there | `0x410D79`–`0x410DDC`, `0x410E19` | [V] path; L1 [M] |
| Walls | x does not change while held, so no wall response | — | [derived] |
| Left / Right | Ignored for motion (no x write in `0x42A000`); used only to set the facing at a jump or throw release (Left held `0x8000` → mirrored; Right `0x2000` → not, Right wins when both) | `0x42A096`–`0x42A0AF`, `0x42A190`–`0x42A1A9` | [V] |
| Up (held `0x1000`) | if hero y > rope y + 20: y −= 1 (integer word and `0x59F240`), state \|= `0x2000`. At y = rope y + 20 it **stops**; there is no step-off at the top | `0x42A0D3`–`0x42A103` | [V] |
| Down (held `0x4000`) | state \|= `0x4000`, y += 1; if y > rope y + L + 20 → **release**: state &= ~`0x1010` (`0x1` stays: the hero falls with vx = vy = 0), idle update, delay 10 | `0x42A109`–`0x42A161` | [V] |
| Speed | 1 px/tick both ways, the 16.16 fraction of y untouched | same | [V] |
| Freeze | `0x52C52C` ≠ 0 (the Exit's input freeze, §2.10.b) → the update returns after the hurt test: no key works | `0x42A05F`–`0x42A066` | [V] |

#### §2.15.c Rope: the clips (selector row 13, `0x4117B1`–`0x411939`)

Row 13 is reached in the air branch with state `0x1000`; rows 1–12 win first (`JPAD`, `WAHL`,
`THR3` while throwing, `SPIN`, `OHNO` while dying, `OUCH` while hurt, …; §2.6.2 a). "Wrapped"
is the advance result of this tick (`[esp+0x24]`, §2.14.c).

| Sub-state | Current clip | Result | VA | Grade |
|---|---|---|---|---|
| `0x2000` (moved up) | `CLIM` | keep; sound `0x27` when the pose position is exactly `0x300` or `0xB00` | `0x4117C8`–`0x4117F9` | [V] |
| | `CLI2`, wrapped | set `CLIM`, **rate := +128** (forward) | `0x4117FE`–`0x41182C` | [V] |
| | anything else | set `CLI2` | `0x411831` | [V] |
| `0x4000` (Down held) | `CLIM` | rate := −\|rate\| (**backward**); sound `0x27` at `0x300`/`0xB00` | `0x411848`–`0x41189C` | [V] |
| | `CLI2`, wrapped | set `CLIM`, **rate := −128** | `0x4118A1`–`0x4118CF` | [V] |
| | anything else | set `CLI2` | `0x4118D4` | [V] |
| neither | `CLI3` | keep | `0x4118EB` | [V] |
| | `CLI4` or `THR3`, wrapped | set `CLI3` | `0x4118F6`–`0x411922` | [V] |
| | anything else | set `CLI4` | `0x411927` | [V] |

- **Rate sign = direction of play [V]:** `0x4161B0` adds the signed rate to the 8.8 pose
  position and, on leaving the range with a high byte > `0xC0` (negative), adds the pose
  count back (`0x4161E6`–`0x4161ED`): −128 plays `CLIM` backward, 2 ticks per pose. Going
  from Down straight to Up while `CLIM` plays keeps the negative rate (the Up branch does
  not reset it) [V].
- **Data [M, `fl4d_probe.py`]:** `CLIM` 16 poses (default rate 102, always overridden to ±128
  because `CLIM` is only ever set at `0x411811`/`0x4118B4` [V by tag scan]) → one loop per
  32 ticks, step sound twice per loop [derived]; `CLI2` 3 poses rate 60 → wraps 13 ticks
  after it is set [derived]; `CLI4` 3 poses rate 64 → 12 ticks; `CLI3` 32 poses rate 64 →
  a 128-tick hang loop; `THR3` 5 poses rate 64.
- **Sequence [derived]:** grab → `CLI4` (12 ticks) → `CLI3`; start climbing → `CLI2` for 13
  ticks → `CLIM`; stop → `CLI4` → `CLI3`. The y motion does not wait for the clip.
- **x offset and facing [V]:** the hero's x **is** the rope's x (§2.15.a); facing is kept from
  before the grab (vx = 0 leaves `0x4104ED`–`0x41050A` idle). The `CLIM`/`CLI*` sprite
  offsets relative to the feet point are not measured [H].

#### §2.15.d Rope: the release paths

| Path | What happens | VA | Grade |
|---|---|---|---|
| **Jump** (jump newly pressed) | Rope: state &= ~`0x11` (`0x1000` **stays**), idle update, delay 10, facing from Left/Right, **vx := −2.0 if facing left else +2.0**. Hero, same tick (input no longer zeroed): not airborne and `0x59E94C` = −1 (the hero's own code rewrote −1 every held tick: no jump key seen, `0x400` clear) → the normal launch path: state \|= `0x1`, counter := `0x9800`, and because `0x1000` is set **vy := −2.0** and `0x1000` is cleared (the "small hop −2.0" of §2.9); vx ≠ 0 → lockout 5, `0x2` cleared (a moving jump: `JMP2`); sound `0x16`. Holding the jump then rises like a normal jump | `0x42A06E`–`0x42A0C9`; `0x4105A2`–`0x4105AD`, `0x4105F8`–`0x410685`, `0x4106DE`–`0x41071E` | [V] |
| Jump: height | apex rise 4.375 px (tap), 20.06 (held 10 ticks), **38.0** (held throughout) at tick 24, 48 px sideways [derived, `fl4d_arith.py` B] | — | [derived] |
| Jump: SPIN | Not on the release tick (counter `0x9800` ≥ `0x9000`); the counter does not move during the 5-tick lockout, so with the jump still held SPIN opens at tick 7 (`0x8800`), or at once after a release (counter −1) followed by a new press [derived, B] | `0x410726`–`0x41074D` | [V] gate; [derived] tick |
| **Bottom** | Down past rope y + L + 20 → state &= ~`0x1010`; the hero falls from rest (vx = vy = 0), no jump, no sound | `0x42A14E`–`0x42A161` | [V] |
| **Hurt / death** | `0x59E938` > 0 (a hurt, and 1000 at a death `0x410220`) → state &= ~`0x11` (`0x1000` stays), idle update, delay 10, vx := ±2.0 by facing, vy unchanged (0). The hero is then "grounded" with no floor and drops (`0x410F2A`–`0x410F5E`: \|y − floor\| ≥ 3 → airborne, y += 2). **Quirk [V by writer list]:** the leftover `0x1000` is cleared only by a jump launch (`0x410685`), a bottom release (`0x42A150`), level entry (`0x40F9A7`, state := 0) or `Start` (`0x42AC56`), so the next jump after a hurt-release is a −2.0 hop, and once `OUCH` stops winning row 10 an airborne hero draws `CLI4`/`CLI3` | `0x42A00C`–`0x42A04F` | [V] |
| Level entry / respawn | The hero init sets state := 0, `0x59E94C` := −1, lockout := 0 (`0x40F996`–`0x40F9A7`); a rope's init puts its update back to idle (`0x429F70`) | as cited | [V] |
| **Throw** on a rope | Rope: throw newly pressed, helmet worn (`0x52C570` ≠ 0), not already `0x100` → facing from Left/Right, state \|= `0x100`. The hero's own throw code never sees the key (input zeroed); the selector draws `THR3` (row 4: `0x100` with `0x1000`), one-shot, clearing `0x100` when it ends; the helmet leaves at `THR3` keyframe 3 (§2.14.d [M]: tick 8). No hop: vy is zeroed while held. Weapon key: bomb (weapon 2, `0x900`) and weapon 5 (`0x40100`) also start from here — counts are 0 in L1 (§2.14.f) | `0x42A16B`–`0x42A1B0`, `0x42A1BA`–`0x42A267`; `0x4115C8`–`0x4115D2`, `0x41158D`–`0x4115AE` | [V] |
| **SPIN** on a rope | Impossible: its trigger runs in the hero tick on the zeroed input, and the jump edge releases the rope first (row above) | `0x40FBDE`; `0x410726` | [V] |

#### §2.15.e Rope: camera, draw, placement flags

- **Camera [V]:** the camera code in the hero tick (`0x4120E0`–`0x4122B7`) tests state `0x80`
  and `0x40` only; neither object sets them (writers: §2.15.h). A held hero is followed like a
  standing one (§2.11.f).
- **Placement flags `0x100`/`0x200` [V]:** the spawn copies `flags & 0xFF00` to `+0x58`,
  `(flags & 0x1C00) >> 10` to the depth `+0x60`, and the reader's 2-bit field (node `+0x12`,
  flags bits 8–9, §2.5) to `+0x62` (`0x412751`–`0x412778`). So `0x100` → spawn/despawn class 1
  (margin 160 × 110) and `0x200` → class 2 (margin 340 × 140) of §2.13.f, and depth 0. No
  rope code reads `+0x58` (`0x429F60`–`0x42A2E7`), and no `test` of bits `0x100`/`0x200` follows
  any `+0x58` load in the listing (3-line window, 444 loads) [V by scan]. A held rope is in view
  and is never released [derived]. L1 [M, `fl4d_probe.py`]: (1326, 269) p1 4, `0x100`;
  (1163, 407) p1 3, `0x100`; (1161, 129) p1 5, `0x200`; (1972, 309) p1 5, `0x200`; (2027, 291)
  p1 3, `0x200`. Spans 128/96/160/160/96 px [derived]. (§2.12.b's "p1 = 5, 3, 4, 5, 3" lists
  the same five values in a different placement order.)
- **Neighbour [V]:** `0x413D60` has one caller (`0x429FE0`). Handler index 24
  (`0x41F930`–`0x41FF4F`, not in L1) sets `0x1010` with its own grab (`0x41FBE1`) and clears
  `0x1010` at `0x41FDDB`/`0x41FEBD`: a second climbable outside this milestone.

#### §2.15.f Jumppad: standing on it (`0x413510` with `0x433F20`)

The pad calls the shared platform test every tick with its surface-height callback.

| Item | Rule | VA | Grade |
|---|---|---|---|
| Per-tick setup | Before the object pass: `0x59C750` := last tick's platform surface `0x52C704`; `0x52C6CC` := hero y (start of tick); `0x52C704` := 20000 (none); `0x59C710` := the hero's predicted feet y = high word of (Y + vy) + slope kind + 1 | `0x40EEDF`–`0x40EF3F` | [V] |
| Surface | s = pad y + box top + h(pose); box = `PAD`'s clip box (−16, −16, 15, −2) [M]; h = s16 table `0x466870` indexed by pose (`0x433F20`: `(pos & 0xFF7F) >> 7` = 2 · pose, a byte offset) = **0, 2, −15, −17, −17, 0, 1, 2, 0** for poses 0–8 [M, objdump -s]. So s = pad y − 16, −14, −31, −33, −33, −16, −15, −14, −16 | `0x41351D`–`0x413584`, `0x4135B4`–`0x4135CE`; `0x433F20`–`0x433F38` | [V]; values [M] |
| x | pad x − 16 < hero x < pad x + 15 (strict; box not mirrored) | `0x413625`–`0x41364D` | [V] |
| From above only | Not riding last tick: hero y at tick start ≤ last tick's surface **and** predicted feet y ≥ s, and the hero not rising faster than 1.0 px/tick (vy ≥ min(pad vy, 0) − 1.0; vy counts as 0 while airborne in the lockout). Walking into a pad from the side at floor level fails the first test | `0x41355F`–`0x413566`, `0x4135F1`–`0x413623`, `0x413658`–`0x413668` | [V] |
| Riding | If the pad was the hero's platform last tick (`0x59C744`): the old surface is `0x59C750`, the predicted y is forced to s, and **hero x := pad x + (hero x − pad x)** before the pad moves (pads have no motion code, so this is a no-op) | `0x41351B`–`0x41352B`, `0x413552`–`0x41355D`, `0x4135D5`–`0x4135EC` | [V] |
| Claim | best (lowest y) platform wins: s < `0x52C704` → `0x52C704` := s, `0x59C744` := pad. Refused with state `0x20000`, death, another plane, or state `0x200` with pad vy > 0 | `0x41364F`, `0x413682`–`0x41368F`; `0x413587`–`0x4135AE`, `0x41366A`–`0x413676` | [V] |
| What carries the hero | The hero's floor is the lower of the tile probe and `0x52C704` (slope kind := 0 on the platform, `0x410CE8`–`0x410D27`); a grounded hero is snapped to it when \|y − floor\| ≤ 18 (`0x410F1B`–`0x410F28`, `0x411134`–`0x411139`). The table's largest step is 17 px (pose 1 → 2), so the hero rides the pad up | as cited | [V]; 17 [derived] |

#### §2.15.g Jumppad: the launch (`0x433F40`)

| Item | Rule | VA | Grade |
|---|---|---|---|
| Start | Any tick the test holds — **landing on it or standing on it**: first such tick sound `0x3F` (`+0x84` := 1, re-armed when the test fails), `+0x80` := 1 (animate), **`0x59E94C` := 0** | `0x433F6D`–`0x433F96` | [V] |
| No normal jump from a pad | The counter is 0 every standing tick before the hero runs; the hero's launch needs −1 (`0x4105F2`: 0 → skip) and sets −1 only when the jump is *not* held. So pressing or holding jump on a pad does nothing | `0x433F96`; `0x4105A0`–`0x4105F2` | [V] |
| Animation | `+0x80` = 1 → the pose advances (`0x4161B0`) at the start of each later tick, by `PAD`'s rate 103 [M]; it keeps running after the hero leaves; at the wrap `PAD` is forced (pose 0) and `+0x80` := 0 | `0x433F48`–`0x433F59`, `0x433FF2`–`0x434001` | [V] |
| **Launch tick** | the first standing tick whose pose (`+0x6A >> 8`) equals `+0x88` = 4 (9 poses > 5, init `0x433EFC`–`0x433F09`): **touch tick + 10** (pose 4 at 1,030/256), wrap at touch + 23 (2,369 ≥ 9 · 256) [derived, `fl4d_arith.py --pad-rate 103`]. Leaving before then: no launch. The hero rides poses 0,0,1,1,2,2,2,3,3,4 on ticks +1…+10 and leaves from s = pad y − 33 | `0x433FA0`–`0x433FB3` | [V]; ticks [derived] |
| Launch writes | state \|= `0x403` (`0x1` airborne, `0x2` straight jump, `0x400` pad); **vy := −6.0**; `0x59E94C` := `0xA000`; sound `0x35` via `0x40D570(0, 0x35, 0x28)`. vx and the lockout are **not** written (the lockout is 0 after a landing, `0x410E48`) | `0x433FB5`–`0x433FDE` | [V] |
| Hold-rise **forced** | The hold test reads "jump held **or state `0x400`**", so with `0x400` the counter runs whatever the key does: from the launch tick on, `new = counter − 0x800`, vy −= new, while counter > 0 and the lockout is 0 — 20 ticks (`0x9800` … `0`), Σ = `0x5F000` = 5.9375 px/tick, then counter 0 → nothing. **The jump key does not matter** | `0x4105A2`–`0x4105E7`, `0x4105F2` | [V]; Σ [derived] |
| Per tick | hold-rise, then gravity +0.375 (cap 6.0), then y += vy (§2.9 order) | `0x4105D4`, `0x410BB3`, `0x410BF7` | [V] |
| Horizontal | unchanged: the air control `0x410356`–`0x4104B0` tests state `0x4` only; facing follows vx (`0x4104B9`–`0x41050A`: `0x400` blocks it only while grounded) | as cited | [V] |
| Clip | row 15: air, `0x2`, `0x400`, vy < 0 → `JPAD` rate 186 (21 poses [M] → 28.9 ticks a loop [derived]); after the apex `FLO1` (vy ≥ 2.5) or `JMP1` by vy (rows 18/19); the `HELI` row needs weapon 1 (count 0 in L1) | `0x411983`–`0x4119A8`, `0x4119D0`–`0x411A51` | [V]; data [M] |
| SPIN | eligible from **tick 3** after the launch (counter `0x8800` < `0x9000`) on a new jump press; the `0xA000` start only blocks ticks 1–2 | `0x410726`–`0x41074D` | [V] gate; [derived] |
| Landing | the normal touchdown clears `0x1`, `0x400`, `0x400000`; `0x2` stays, so it arms `LND1` (10 ticks) unless spinning or throwing | `0x410E13`–`0x410E19`, `0x410E96`–`0x410EB4` | [V] |
| Camera | no pad-specific code (§2.15.e) | — | [V] |

**Apex table [derived, `fl4d_arith.py`; tick 1 = the launch tick, y fraction 0 at launch]:**

| Launch | Held | vy tick 1 (after gravity) | Apex rise | Apex tick | x at apex (vx) |
|---|---|---|---|---|---|
| Jumppad | jump held throughout | −6.21875 | **148.4375 px** (integer 149) | 31 | 0 (vx 0) |
| Jumppad | jump never held | −6.21875 | **148.4375 px** (identical: `0x400` forces the rise) | 31 | 0 |
| Rope jump-off | tap / 10 / 20 / throughout | (lockout 5) | 4.375 / 20.0625 / 37.375 / 38.0 px | 10 / 16 / 24 / 24 | 20 / 32 / 48 / 48 px (2.0) |
| Normal, moving | tap / 10 / 20 / throughout | (lockout 5) | 19.375 / 48.4375 / 79.9062 / 81.4688 px | 15 / 22 / 29 / 29 | 30 / 44 / 58 / 58 px (2.0) |
| Normal, straight | tap / 10 / 20 / throughout | (lockout 10) | 19.375 / 19.375 / 69.5625 / 81.4688 px | 20 / 20 / 31 / 34 | 0 |

Pad rise per tick (integer): 7, 13, 20, 26, 33, 40, 47, 54, 61, 67, 74, 81, 87, 93, 99, 105, 110,
116, 120, 125 (ticks 1–20) [derived]. Above the pad: the hero's feet reach pad y − 33 − 148 ≈
pad y − 181 [derived].

#### §2.15.h L1's Jumppads, and what else a Start → Exit walk can touch

- **Placements [M, `fl4d_probe.py`]:** (1836, 400), (2359, 528), (2502, 368), flags `0x0` (class
  0, margin 80 × 80), each on a flat one-way floor at its own y. Distance from FL16's furthest
  grounded point (1449, 418): dx = +387, +910, +1053 [M].
- **Reachable from the tier? [M]:** `solve … --enemies off` ends `no route: the reachable space
  is exhausted (2568 landing states); furthest grounded x 1449 at y 418 (tick 737); Rope at
  (1161,129); Rope at (1163,407); Rope at (1326,269)` — no Jumppad within its 200-px window,
  and all three lie beyond x 1449. So **no Jumppad is reachable before a Rope**; FL17 (Rope)
  comes first, FL18 (Jumppad) after it. Whether the route after the ropes needs a pad is for
  the solver once FL17 lands [H].
- **Hero-global writers in L1's 15 handler ranges** (table range = handler VA up to the next
  table VA; `writers.sh`, counting `mov`/`or`/`and`/`add`/`sub`/`inc`/`dec`/`xor` to state, x/y,
  vx/vy, the hold counter, the lockout and coins `0x498F2C`) [V by scan]: `Rope` 17 + one coin
  write at `0x42A444` that belongs to the HUD code `0x42A2F0` in the same range; `Jumppad` 4;
  `Pots` 2 (coin pickup, `0x42C809`–`0x42C81D`); `Thief` 1 (`dec` coins, `0x424AFD`). **None** in
  `Exit`, `Revive`, `Music`, `Beestjes`, `Ufos`, `Moneybag`, `Lorock`, `Henchlemming` (it hurts
  through the shared contact loop, §2.13.g), `Generator`, `Parallax`. `Start`'s table range
  (`0x42A780`–`0x42A7AF`) is only its record swap; its shared init `0x42A820` lies in the next
  range and sets the hero state at entry (`0x42AC56`, §2.10.c). So beyond
  §2.13 (the `Henchlemming`), the only behaviour FL4 did not class as harmless is the
  **`Thief`** at (2298, 538) [M]: it takes coins (§2.12.b; trigger, chase and cling: §2.30) but
  writes no hero state, position or velocity in `0x4249D0`–`0x424F2F` — it cannot hold the hero
  or block the walk [V by scan]; §2.30.e: it clings as an overlay and drains coins only. Code a handler reaches outside its table range is not covered
  by this scan.

#### §2.15.i Builder list (FL17 Rope, FL18 Jumppad) with `[H]` fallbacks

**Input.** The engine's `Input` (`engine/entities.py`) has no `up`. Add `up: bool`
(level-triggered, like `down`) = the original's **held mask `0x1000`**, default key DirectInput
200 (Up arrow) [M §2.14.b]; Down = `0x4000` (208). The witness format gains `"up"`.

FL17 — Rope:

1. Rope object: span L = p1 · 32; idle state with a re-grab delay counter (release → 10; the
   grab test runs again on the 11th tick).
2. Grab, run in the object pass before the hero: airborne, not hurt (hurt timer > 0), not dying,
   \|feet x − rope x\| ≤ 2, rope y + 20 ≤ feet y ≤ rope y + L + 20 → feet x := rope x, vx = vy =
   0, `on_rope`, `rope_climb` (= `0x1000`), clear the pad flag, cancel SPIN, hold counter := −1.
   Convert the engine's top-left player box to the feet point first [H: the engine's feet
   point].
3. While held: no gravity, no integration, no walk/duck/jump/SPIN of the hero's own; Up
   (feet y > rope y + 20) −1 px/tick; Down +1 px/tick and release past the bottom (fall from
   rest); facing kept.
4. Jump press: release (keep `rope_climb`), vx = ±2.0 by facing (Left/Right held set the facing
   first), then the hero's normal launch the same tick with vy −2.0 instead of −4.0, lockout 5,
   moving-jump clip, hold-rise from `0x9800`; clear `rope_climb`. Unit test: apex 38.0 px at
   tick 24 held, 4.375 px tapped (§2.15.g table).
5. Hurt while held: release with vx ±2.0 by facing, vy 0. The leftover `rope_climb` quirk
   (§2.15.d) — port it or drop it as a named `[H]`.
6. Throw while held: `THR3` with the helmet (§2.14.d); no hop.
7. Clips: row 13 table (§2.15.c) — `CLI4` → `CLI3` when still, `CLI2` → `CLIM` ±128 when moving.
   Fallback [H]: if the clip offsets look wrong, draw `CLI3` at the feet point.
8. Tests: the five L1 ropes' windows (§2.15.e), the foot-floor distances (§2.15.a), boarding by a
   tap jump at (1326, 269) only.

FL18 — Jumppad:

1. Surface s(pose) = pad y − 16 + (0, 2, −15, −17, −17, 0, 1, 2, 0)[pose], x window
   (pad x − 16, pad x + 15) exclusive, landing from above only (§2.15.f); a grounded hero
   follows s (≤ 18 px snap).
2. Animation: starts the tick the hero first stands (pose position 0, +103/tick from the next
   tick), runs to the wrap (touch + 23) even if the hero leaves.
3. Launch at the first standing tick of pose 4 (touch + 10): airborne, straight-jump flag, pad
   flag, vy −6.0, hold counter `0xA000`; the hold-rise runs **without** the jump key while the
   pad flag is set; the pad flag clears on landing. No normal jump while standing on a pad.
4. `JPAD` while rising (rate 186), SPIN gate from tick 3, `LND1` on landing.
5. Tests: launch tick = touch + 10; rise table (7, 13, 20, … ; apex 148.4375 px at tick 31) held
   and not held identical.
6. Fallback [H]: sounds `0x3F`/`0x35` are not played.

**Implemented in FL18** (`engine/jumppad.py`; no new format claim). `[H]` choices: predicted
feet y = `int(box bottom + vy)`; "last tick's surface" (`0x59C750`) is the pad's own previous
surface; the riding flag is set only when the hero ends the tick grounded on the pad; a hurt,
dying or roped hero does not touch a pad; sounds `0x3F`/`0x35` not played; the SPIN gate is the
engine's existing one, which reads the hold counter **before** the tick's rise, so after a pad
launch SPIN opens on tick **4**, not 3 as derived above (the same one-tick lag applies to every
launch kind; ticks 1–2 are blocked as specified); `PAD` is drawn per pose only when its nine
poses resolve, else pose 0 stays; the pad does not read `+0x58` spawn/despawn windows.

**`PAD` poses group by the `0x80` flag `[M]`** (FIX-F, the §2.6.2 d rule): `VILLAGE`
`Jumppad` `PAD` has 19 keyframes of one sprite (sprite 18; sub-frame = `step`; flag word
`0x600`, `0x680` on each pose's last keyframe) but only 7 distinct steps, so grouping by
`step` cannot give 9 poses, and "every keyframe sharing the first keyframe's step" took
keyframes 0, 7, 13 and 17 (all step 2) and drew the pad up to four times. The `0x80` runs
give exactly **9 poses**: keyframes 0–1, 2–3, 4–6, 7–8, 9–10, 11–12, 13–14, 15–16, 17–18.
Both the idle (pose 0 = keyframes 0–1) and the animated poses use this grouping; the slice
report prints `pad poses N/9`.

#### §2.15.j What stays open

Q61 and Q62 are answered (§2.15.a–g). `[H]`: the `CLIM`/`CLI*` sprite offsets relative to the
feet point; the meaning of `0x400000` (cleared by the grab and the landing); what `0x412B50`'s
bank move changes for a rope; whether the route after the ropes needs a Jumppad (FL16 again,
after FL17); code a handler reaches outside its table range (§2.15.h).

### 2.16 The Moneybag: what starts the fall, the coins and the despawn window (2026-11-29, FL4e)

Recovered by a read-only objdump pass over `LOMAX.EXE` for the first-level plan
([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md) rev 4; Q63). It
answers a contradiction: the maintainer's Q54 answer of 2026-11-28 (D8: "not affected by
attacks, coins on their own when they land") against §2.12.b/§2.14.h (the bag hangs and
falls only after a hit). The maintainer's later answer (D9, 2026-11-29, on the card) is
"attacks affect a bag **only while it swings**; a bag that is not swinging does nothing
when hit". Grades as in §2.15: **[V]** read in the listing (nothing executed), **[M]**
measured by the named command on the user's own files, **[H]** a guess, **[derived]**
computed from [V]/[M] inputs by the named script. Entity fields as in §2.13/§2.14. L1 =
`MEDIEVAL` plane 0; its two bags are at (2104, 304) and (2175, 365), flags `0x0` [M].

**Verdict (a) [V]: only a hero attack starts a `Moneybag`'s fall — a `SPIN`/`TUMB` box
overlap tested by the bag itself through `0x413E40`, or the thrown helmet's `0x20000`
mark — and only while the bag hangs, which is also the only state in which it swings;
nothing else writes the bag's `+0x8C`, whose only two writes are `0x4281F9` (`:= 0`,
init) and `0x428297` (`:= 1`, the hit).** The executable supports D9's hit-triggered
fall. It does not support D8's self-started fall: no tick, camera, hero distance,
`Generator` or other entity starts it.

**Reproduce.** Scratch files outside the repository, not committed:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl4e/dis.txt
sh r.sh 428190 428426     # Moneybag init, update, draw        (r.sh prints an address range of dis.txt)
sh r.sh 413e40 413fdf; sh r.sh 414130 414279; sh r.sh 414280 414370   # hit test, marker, flag search
sh r.sh 42c240 42c2df; sh r.sh 42c660 42c96f; sh r.sh 42b910 42ba70   # coin create, draw, update, trail
sh r.sh 412800 4129af; sh r.sh 412740 4127e8; sh r.sh 412b80 412c47   # child alloc, spawn copy, release
sh r.sh 40f260 40f410; sh r.sh 4161b0 41620a; sh r.sh 412f50 413128   # despawn+draw pass, pose advance, wall probe
sh r.sh 414390 41444c; sh r.sh 4145d0 414699; sh r.sh 40c270 40c2d5   # pickup touch, entity walls, blit angle mask
grep -nE '(mov|add|sub|inc|dec|or|and|xor|neg) +(DWORD|WORD|BYTE) PTR \[[a-z]+\+0x8c\]' /tmp/fl4e/dis.txt   # 147 writes
python3 -I owners.py "$LOMAX_GAME_DIR/LOMAX.EXE" <each VA>          # owning handler by table range (as §2.14)
env PYTHONPATH=src python3 bag.py "$LOMAX_GAME_DIR"                  # every [M]/[derived] number below
```

`bag.py` (written for this pass, delegated, then re-run here) loads L1 with the repo's own
loader (`engine.level.load_level`), reuses `engine.enemies._landing_probe` (the `0x414450`
port) and `engine.state.CameraRig`, emulates the `0x412F50` wall probe (not in the engine)
and the bag/coin rules below in 16.16 integers, and prints numbers only. It gates itself on
six known answers before printing anything else: the `HANG` (−8, −3, 8, 44) and `JUMP`
(−12, −29, 11, −3) boxes, `SPIN` (−7, −50, 7, −8) and `TUMB` (−12, −41, 12, −9), the
coin velocity table `0x4645E8`, the margin table `0x464540`, FL4c's 42-tick flat hop
(§2.14.h) and the two L1 placements — all PASS [M]. Like `r.sh`/`owners.py` it is not
committed.

#### §2.16.a Every entry into the fall (`+0x8C`, `0x428287`)

| Path | Rule | VA | Grade |
|---|---|---|---|
| Writes to the bag's `+0x8C` | init `+0x8C` := 0 (`+0x90` := 0 too); the hit `+0x8C` := 1. The spawn does not clear the fields from `+0x80` up (its `rep stos` covers `+0x20`–`+0x3B` only, `0x412799`), so the init's own zeroing is what makes every (re)spawned bag hang | `0x4281F9`, `0x428297`; `0x412799` | [V] |
| Nobody else writes it | 147 writes of `[reg+0x8C]` in the executable; outside the `Mone` range (`0x428190`–`0x42875F`) every one is in another handler on its own entity or on a child it has just created (e.g. `Pots` on its new item, `0x42C54C`; the helmet on its trail child, `0x42FBEF`), or on a non-entity object (`0x4018DD`, `0x40236C`) | grep above + owners | [V by scan] |
| The only branch to `0x428297` | the hanging path calls `0x413E40(self)` every tick (`0x428286`–`0x428291`); a non-zero result is the only way in | `0x428218`–`0x428220`, `0x428287` | [V] |
| `0x413E40`, hit by a mark | `+0x58` has `0x20000` → clear it, return 1, **before** any other test | `0x413E56`–`0x413E73` | [V] |
| Who sets `0x20000` on another entity | (1) `0x414130(hitter)`: every entity of both pools with `0x10000` on the hitter's plane whose box overlaps the hitter's box gets `0x20000`, `+0x54` := hitter vx, `+0x14` := hitter; callers `Ball` (63, `0x4298BB`), the weapon-2 bomb (`0x42EB09`) and the **helmet projectile** (`0x42F6AE`, while its clip is `EINS`/`DREI`, §2.14.e). (2) `Live` (`0x4199D3`) and `Aris` (`0x41B942`) mark the entity `0x414280` finds with flag `0x800000`; `Aris` also marks a linked entity whose `+0xF4` = 12345678 (`0x41BA0A`) | `0x41418C`–`0x414252`; `0x4199BC`–`0x4199DA`, `0x41B925`–`0x41B948`, `0x41B9F5`–`0x41BA0F` | [V] |
| …in L1 | `Ball`, `Live`, `Aris` are not L1 handlers (§2.12.b); the bomb needs a weapon-2 count, 0 in L1 (§2.14.a); the bag never carries `0x800000` (its `+0x58` = placement flags & `0xFF00` = 0, `0x41274D`–`0x412756`, then `\|= 0x10000`, `0x4281B1`). **Only the helmet can mark an L1 bag** | — | [V] |
| `0x413E40`, hit by the hero | `+0x58` has `0x10000`, bag plane = hero plane, hero clip tag `SPIN` or `TUMB`, `0x52C568` = 0, boxes overlap (the hero box unmirrored, §2.14.c). It stores the hero vx in `+0x54` | `0x413E74`–`0x413F4C` | [V] |
| What does **not** start it | the hero walking into, standing on or stomping it: the bag has no `0x20`, so the hero's contact loop skips it (`0x40FF07`), and the handler calls neither `0x414390` (touch) nor `0x413510` (platform); a `Henchlemming`, a coin, `Pots` debris (`BOOM`) or a rope: none calls `0x414130` (3 callers above) and none writes `+0x8C`/`+0x58` of a bag; the grab `0x413D60` reads ropes only (§2.15.a) | handler `0x428190`–`0x428425` calls `0x416140`, `0x43AAD0`, `0x413E40`, `0x4161B0`, `0x42C240`, `0x412F50`, `0x414450`, `0x40D5F0`, `0x40C270` only | [V by scan] |
| After the fall starts | the hit clears `0x10000` (`0x4282E1`) and the falling path never calls `0x413E40` again, so a fallen bag ignores every later hit, and `0x414130` cannot mark it (it needs `0x10000`) | `0x428302`–`0x4283FB` | [V] |

**D9 in the executable [derived from the rows above]:** a hanging bag always swings
(§2.16.b), so "hit only while swinging" and "hit only while hanging" are the same rule.
The one bag that is "not swinging" is a bag already knocked down — falling, bouncing or
sitting in its landing animation — and that one indeed does nothing when hit. That this
is what the maintainer observed is [H].

#### §2.16.b The hanging bag and its swing

- **Init (`0x428190`–`0x428206`) [V]:** clip `HANG`, update `0x428210`, draw `0x428400`;
  `+0x58` \|= `0x10000`; despawn class `+0x62` := `+0x62` + 1 when it is ≤ 1 (L1: placement
  field 0 → class 1, `0x4281B8`–`0x4281C4`; field copied by the spawn at `0x412771`); angle
  `+0x80` := (5·(rand & 31) − 80)·2 = −160…150 in steps of 10; angular velocity `+0x84`
  := 30; target velocity `+0x88` := 28 + (rand & 7) = 28…35; `+0x8C` = `+0x90` := 0
  (`0x4281C8`–`0x4281FF`). rand = `0x43AAD0` (§2.13.h).
- **Swing, per tick while `+0x8C` = 0 (`0x428226`–`0x428280`) [V]:** angle += velocity;
  if angle ≥ 400 the target := −\|target\|; if angle ≤ −400 the target := +\|target\|;
  then the velocity steps 1 toward the target. No condition: it swings **from its first
  tick**, with no read of the hero, the camera, a timer or a `Generator` (the hanging path
  reads only `+0x80`/`+0x84`/`+0x88`/`+0x8C`) [V by scan]. The target is never 0, so the
  swing never stops [V].
- **Numbers [derived, `bag.py` A; 1000 warm-up ticks dropped, all 32 start angles]:**

  | target \|`+0x88`\| | angle `+0x80` | draw argument `+0x80`/10 | period | as degrees, 1024 units per turn [H] |
  |---|---|---|---|---|
  | 28 | ±805 | ±80 | 168–170 ticks | ±28.1° |
  | 30 | ±855 | ±85 | 172–174 | ±29.9° |
  | 32 | ±927 | ±92 | 178 | ±32.3° |
  | 35 | ±1025 | ±102 | 184–186 | ±35.9° |

  (29/31/33/34 lie between.) A period of 168–186 ticks is 2.8–3.1 s at 60 Hz; the first
  turn-round comes 8–20 ticks after spawn.
- **Draw (`0x428400`–`0x428425`) [V]:** `0x40C270(self, 1000, +0x80 / 10, 0)` (C
  division, truncating); the blit keeps the angle argument's low 10 bits
  (`and ax, 0x3FF`, `0x40C2D1`) [V] — that it is a rotation in 1/1024 of a turn, about the
  placement point, is the reading [H].
- **The placement does not move [V]:** the hanging path writes no `+0x3C`/`+0x40`/`+0x44`/
  `+0x48`. The hit box is the **unrotated** `HANG` box (−8, −3, 8, 44) about the placement
  point [M] — the bag's 47 px below its hook, whatever angle is drawn.
- **Hit windows [derived, `bag.py` B]** (feet/origin minus bag placement, inclusive):
  `SPIN` dx −15…15, dy 5…94; `TUMB` dx −20…20, dy 6…85; helmet projectile (`EINS` box
  (−10, −18, 10, −1) [M]) dx −18…18, dy −2…62.
- **What a hero overlap does: nothing** (§2.16.a row "does not start it"): not stompable,
  not harmful, not a platform, not collectable by touch [V].
- **While hanging, class 1 [V, §2.13.f]:** released outside cam ± (160, 110); its placement
  spawned bit is cleared (`0x412C2E`), so it re-spawns inside cam ± (80, 80) (field 0) and
  re-runs the init — a new random angle and target, never a fallen state.

#### §2.16.c After the hit: the fall, the bounces, the bursts

The hit setup, the fall and the 3-coin burst at pose position `0x200` are §2.14.h's [V]
reading, re-read here unchanged (`0x428297`–`0x4283FB`): `JUMP` at rate 128, |vx| = 1.0 +
(x & 31)/64 signed like the hitter's vx (0 → right), y + 32, class 2, `+0x4` := 0 (never
respawns within the life: `0x412B80` then skips the placement, `0x412C27`–`0x412C2E`; a death's rebuild re-hangs the bag, §2.31); per falling tick wall
probe → gravity 0.1875 capped 5.0 → move → landing probe; on landing sound `0x4A`, vy :=
−4.0, 12 animation ticks (6 poses at 0.5 pose/tick, `0x4161B0`), the burst on the 4th, the
hop on the 13th. L1 |vx|: 1.375 (2104 & 31 = 24) and 1.484375 (2175 & 31 = 31) [derived].

**Where the L1 bags hang [M, `bag.py` F]:** in open air under the diagonal ramp that runs
down-right from about (2064, 240) to (2224, 368) (shallow then steep cells; the steep run
of §2.14.g), **195–251 px above the floor below** (bag 0: surfaces 540–555 at x 2089–2119;
bag 1: 560). Inside each bag's SPIN dx window the only standing surfaces are that ramp,
30–61 px *above* the hook (dy −61…−30), and that floor (dy 195…251). So:
- no standing hero is inside the SPIN window, and a held jump from the floor below peaks
  81.47 px up (§2.15.g table), at dy ≥ 114 — out of reach [derived];
- `TUMB` (on the ground, on steep cells) cannot reach either bag: no steep surface in its
  dy window [M];
- a SPIN reaches a bag only from above or the side: dropping or jumping off the ramp past
  the bag with a re-press (SPIN is legal "when falling off a ledge", §2.14.c), or a jump
  off the `Rope` at (2027, 291) (feet span 311–407, §2.15.a), ~31 ticks at 2 px/tick to
  bag 0's dx window — [H], not simulated;
- the helmet from the ramp starts ~25 px above the hero's feet (THR1 event (22, −41) +
  16, §2.14.d), i.e. 55–86 px above the hook, against a window of dy −2…62 — whether a
  throw's arc gets there is [H], not simulated.

**What the fallen bags do [M, `bag.py` C/G, emulation; t = ticks after the hit tick]:**

| Bag, direction | Landings (t: x, y) | Bursts | Released |
|---|---|---|---|
| 0 (2104, 304), right | 58: 2183, 560 · 112: 2241, 560 · 161: 2292, 541 · 211: 2344, 528 · 265: 2402, 528 | 5 (t 62, 116, 165, 215, 269) | t 368–370, by y |
| 0, left | 52: 2032, 528 · 109: 1970, 542 · 167: 1907, 560 · 221: 1849, 560 | 4 | t 317–319, by y |
| 1 (2175, 365), right | 46: 2243, 560 · 94: 2296, 539 · 145: 2354, 528 · 199: 2416, 528 | 4 | t 304–306, by y |
| 1, left | 44: 2109, 550 · 91: 2057, 528 · 145: 1995, 530 · 206: 1922, 560 · 260: 1860, 560 | 5 | t 359–361, by y |

No wall bounce in any run. Every run ends the same way: after 4–5 hops the bag hops off a
ledge (right of x ≈ 2402–2416, left of x ≈ 1849–1860) into a drop with no floor-class cell
down to the plane's bottom (640) and is released by the y window at y ≈ 784–786 (the
"released" ticks span the three unknown phases of §2.16.d). The result is the same with
the camera fixed on a hero standing under the hit spot and with the camera following the
bag. So **in L1 the pit, not the x window, ends a bag**, and Q56's "a burst on every
landing" yields 4 or 5 bursts — **12 or 15 coins per bag**, by hit direction [M]. The
`Jumppad` at (2359, 528) and the `Thief` at (2298, 538) lie on the right-hand path; the bag
tests neither (no `0x413510`/`0x414390`/`0x414130` call) [V].

#### §2.16.d The despawn window, as numbers

- **Class 2 [V, §2.13.f; derived]:** released when x ∉ [cam x − 340, cam x + 660] or y ∉
  [cam y − 140, cam y + 380]. `0x40F040` is also the draw pass (it calls `+0x1C` or the
  default blit, `0x40F38A`–`0x40F3AB`), and it tests one class per call: the phase
  `0x49B878` cycles 0, 1, 2 (`0x40F3F3`–`0x40F403`), so a class-2 entity is tested every
  third call and released **at most 2 calls late** [derived]. The phase at a given hit is
  not known in advance [H] — `bag.py` runs all three.
- **Relative to the hero [derived from the `CameraRig` rule, §2.11.f]:** cam x = feet x −
  160 (clamped to the plane), and cam y settles at feet y − 160 (clamped to 16 … plane
  height − 240 = 400 in L1). With a settled camera the window is feet x ± 500 and feet y −
  300 … feet y + 220 (unless the clamp holds the camera).
- **Can a bag fall out before its first burst?** With the camera settled at the moment of
  the hit, the first landing (y 528–560) is inside when the hero's feet are at y ≥ 308–340;
  bag 1's SPIN window is feet y 370–459 (always inside), bag 0's is 309–398, so a bag-0 hit
  from feet 309–339 with a camera that stays put could put the right-hand landing (560)
  below the window [derived]. In play the hero is airborne at the hit and falls too, and
  the camera eases down after it during the bag's 44–58 falling ticks; that this keeps the
  first landing inside is [H] (the `CameraRig` easing was not replayed with a falling hero).
- **A hanging bag** is class 1 (§2.16.b) and is reloaded fresh; a hit bag is never reloaded.

#### §2.16.e The coin (`0x42C240`, update `0x42C6A0`, draw `0x42C660`)

- **Create (`0x42C240`–`0x42C2DF`) [V]:** `0x412800(bag, "Items")` copies the bag's x, y,
  plane, depth and class and sets `+0x4` := 0 (no placement: a coin never respawns),
  `+0x7C`/`+0x7E` := 20000/−20000 (`0x4128D4`–`0x41294E`); clip `TAIL` and a 4-entry trail
  (`0x42B910`, world-fixed fading sparkles, §2.32), alive flag `+0x88` := 1, kind `+0x84` := −1 (coin), clip `COIN`, depth 1,
  **class 2**, **pickup delay `+0x80` := 40**, y −= 16, `+0x58` \|= `0x80000`. The child
  pool is 29 slots plus the 32 main slots (`0x412820`–`0x4128D4`); a full pool returns 0 and
  the bag skips that coin (`0x428351`) [V].
- **The bag's burst (`0x42832F`–`0x428373`) [V]:** 3 coins with the velocity pairs `s`,
  `s+1`, `s+2` of `0x4645E8`, s = rand & 3; draw clip line `+0x7C` := bag y − 19; depth 1.
  The pairs (vx, vy) in px/tick [M]: (1.375, −5.1875), (−0.4375, −5.0), (1.125, −5.375),
  (−1.0, −5.5), (0.5625, −4.9375), (−1.1875, −5.25).
- **The clip line [V]:** the actor blit trims the rows below `+0x7C` and above `+0x7E`
  (`0x40C6F0`–`0x40C715`); the coin resets `+0x7C` := 20000 on its first falling tick (vy >
  0, `0x42C748`–`0x42C753`). "The coins rise out of the bag's mouth" is the reading [H].
- **Per tick [V]:** while `+0x80` > 0 it counts down and nothing can pick it up
  (`0x42C6DD`–`0x42C6EC`); then animate; wall probe `0x412F50` → vx := −vx; vy += 0.25
  (`0x4000`) capped at 6.0; move; floor `0x413B90(plane, x, y, 4)`; every 8 ticks the
  entity-wall probe `0x4145D0(self, 16)` (inert in L1: `0x4777D0` = 0, §2.13.e)
  (`0x42C6F2`–`0x42C7A3`). **Bounce:** vy ≥ 0, a floor found and 0 ≤ y − floor < 8 → y :=
  floor, **vy := −5.0**, sound 4 (`0x1F` for non-coin items); on a steep cell vx is turned
  downhill (`0x52C4C8` = 2, `0x52C5A4`) (`0x42C7A6`–`0x42C96A`). No damping: it bounces for
  ever.
- **Pickup (`0x42C7EA`–`0x42C915`) [V]:** after the delay, `0x414390`: no death in progress
  (`0x59C708` = 0), same plane, hero box overlaps the `COIN` box (−3, −11, 3, −5) [M];
  then `0x498F2C` += 1 (at 100: 0, and the `UP` item of §2.12.c), sound `0x40D570(self, 5,
  10)`, `+0x88` := 0 — the coin stops drawing (`0x42C665`) and is released once its trail
  has run out (`0x42C6BF`–`0x42C6D2`; the trail is §2.32).
- **Lifetime [V]:** no timer. A coin lives until it is picked up or the class-2 window
  releases it; released, it is gone. In L1 the first-burst coins are 21–72 px above the
  burst point at their apex and leave a fixed camera's window 198–1061 ticks after the hit
  [M, `bag.py` D].

#### §2.16.f What the hero can gain [derived]

- Flat ground: one hop + animation = 42 + 12 = 54 ticks → 3 coins / 54 ticks = **3.33
  coins/s** at most per fallen bag (§2.14.h).
- L1 [M + derived, `bag.py` E]: bag 0 right 15 coins in ~369 ticks (2.44/s), left 12 in
  ~318 (2.26/s); bag 1 right 12 in ~305 (2.36/s), left 15 in ~360 (2.50/s). Both bags:
  24–30 coins released, against the placeholder's 6 (3 per bag, `MONEYBAG_BURST_COINS`).
  How many of them a player actually picks up (bouncing coins, the 40-tick delay, the pits)
  is [H].

#### §2.16.g Builder list (FL19) with `[H]` fallbacks

1. **Replace the placeholder.** `state._collect_and_exit` adds 3 coins when the hero
   overlaps a bag placement; the original bag is not collectable, not stompable and not
   harmful (§2.16.a). Remove that, keep `Exit`.
2. **Hanging bag:** `HANG`, the swing of §2.16.b (rand & 31 and rand & 7 of `0x43AAD0`;
   the engine's `GameState.rand` yields bits only, so the source is [H]), drawn rotated by `+0x80`/10 in 1/1024 turns about the placement point [H
   unit, H pivot; fallback: draw unrotated]. Hit box = unrotated `HANG` box. Class 1
   window; a re-spawn re-inits.
3. **Hit:** add the hanging bags as targets of `engine/hits.py` `step_attack_hits`, which
   already tests `SPIN`, `TUMB` and the helmet against `Pots`/`Henchlemming` and carries the
   hitter's vx (the bag's fall direction); only while hanging.
   Setup of §2.16.c; never respawns.
4. **Fall/bounce:** port the wall probe `0x412F50` (§2.9.c; not in the engine), reuse
   `enemies._landing_probe`; gravity 0.1875 cap 5.0; landing → vy −4.0, 12 animation
   ticks, burst on the 4th, hop on the 13th. Sound `0x4A` [fallback: silent].
5. **Coin entity** of §2.16.e (delay 40, gravity 0.25 cap 6.0, bounce −5.0, steep downhill
   turn, pickup box, `0x498F2C` += 1, trail then release). Fallback [H]: skip the clip line
   and the trail (draw the coin from the burst tick, release on pickup).
6. **Despawn:** class-2 window with the 3-phase test; the bag that falls into L1's pits is
   released by y.
7. **Tests (synthetic level + the L1 numbers):** swing period/amplitude per target (168–186
   ticks, ±805…±1025); hit windows of §2.16.b; flat hop 42 ticks; burst on the 4th
   animation tick; coin bounce vy −5.0 and no pickup before tick 40; on L1, bag 0 hit to
   the right lands first at (2183, 560) at t 58 and bursts 5 times; bags 0/1 yield 15/12
   (right) and 12/15 (left) coins.

**Status (FL19, 2026-11-29):** implemented in `engine/moneybag.py` (hooks in `state.py`,
`hits.py`, `render.py`, `run.py`); clip-line, trail, sound, rotation and the class-1 re-init
cadence are not modelled [H]; the bag's random source is its own LCG [H]; the fall starts with
vy 0 on the tick after the hit [H]; the coin's steep-cell turn is not modelled [H]; the tick on
which a coin's delay reaches 0 is still unarmed (first pickup on tick 41) [H]. The two L1 bags
hang beyond the Rope tier (§2.16.c), so the real-data slice is expected to show 0 hits [derived,
not run here: no game files in this change].

#### §2.16.h What stays open

The rotation unit and pivot of the hanging draw; the clip-line effect as seen; whether the
`CameraRig` easing keeps a bag-0 hit from feet 309–339 inside the window; which of the
airborne routes past a bag (ramp drop, rope jump-off, helmet arc) L1 actually allows — a
witness for FL16; the coin pickup share. All [H] (Q63).

### 2.17 The hero's jump: hold-to-rise, the jump input, and air control (2026-11-30, FL22)

The maintainer played `play` on L1 and reported that the original's jump is much taller,
and that ours is so low he cannot cross a small gap. His clarification on the card: in our
engine the jump is always the small one, matching a **tap** in the original, and holding the
button changes nothing. In the original, holding gives a much taller jump. This section reads
the original's jump and horizontal movement from `LOMAX.EXE` (read-only `objdump` pass),
measures the maintainer's two recordings, and runs the engine's tick on the same inputs (Q64).

Grades: **[V]** read in the listing, nothing executed; **[M]** measured by the named
command on the user's own files or recordings; **[M-maint]** the maintainer's statement;
**[H]** a guess; **[derived]** computed from [V]/[M] inputs. Entity fields as in §2.9 (hero
`vy` `0x59F250`, `vx` `0x59F24C`, state `0x49C4C4`, lockout `0x59E764`, hold counter
`0x59E94C`). Units are game pixels of the 320 × 240 view, ticks are 1/60 s.

#### §2.17.a Verdict

1. **The height defect is in the input layer, not the physics [M].** The engine's
   `step_player` already carries the original's jump: launch −4.0, a 10/5-tick lockout,
   hold counter `0x9800` −`0x800` a tick, gravity 0.375, cap 6.0 (§2.9, FL8). Fed a
   level-triggered `Input.jump`, it gives a **19.375 px** tap and an **81.469 px** full hold,
   on a synthetic floor and on the real L1. `play` builds `Input` with `Keymap.update`
   (`src/lomax_modern/input.py`), which sets `jump` only on the tick a key's press arrives
   (`jump=bool(self.jump & pressed_keys)`). So `step_player` sees the button for one tick,
   the next tick's "not held" branch sets the counter to −1, and every jump is the tap. Through
   the `play` keymap the apex is 19.375 px **whatever the hold length** (1 to 60 ticks, table
   in §2.17.c) [M].
2. **The recording of the original matches the engine's physics with the hold applied
   [M + derived].** The lowest drawn pixel of the hero rises **99.5 px** in video A against
   **100 px** for the engine's full-hold render. The body origin rises 81.469 px; the
   `JMP1` air poses tuck the legs about 18 px above the feet origin. Timing agrees within the
   recordings' ±2–3-tick jitter: press → apex ≈ 33–36 ticks (engine 34), press → landing
   ≈ 52–54 (engine 56). The disassembly and the video **do not disagree**. The difference
   between the two raw numbers (81.5 against ≈ 100) is the pose tuck, not a physics constant.
3. **Horizontal movement is a second, independent gap [V + M].** The original accelerates
   to **±3.0 px/tick** (not 2.0), keeps its momentum in the air (decay 0.03125 px/tick² with no
   key held), and skids to a stop on the ground (0.09375 px/tick²). The engine sets ±2.0 at
   once and drops to 0 on release, so it has no air momentum. This does not change the jump's
   height. It does change how far a jump carries: about 153 px against 102 px for a full-hold
   moving jump [derived, §2.17.d]. Q51 is answered here.

#### §2.17.b The original's jump, by VA [V unless marked]

**Inputs.** `0x464434` is the **held** word and `0x464438` the newly-pressed word
(§2.14.b). The jump bit is the control-scheme mask `0x4777CC` (row 0: `0x0040`, default
DirectInput code 17). The jump section `0x410590`–`0x410723` of the hero tick `0x40FB70`
reads the **held** word only. The pressed word is used by `SPIN` (`0x410726`) and the throw,
not by the jump.

Each tick, in this order:

| # | Condition | Effect | VA |
|---|---|---|---|
| 1 | jump **not held** and state bit `0x400` (pad) clear | counter := −1; skip to the SPIN test | `0x41059E`–`0x4105B7` |
| 2 | held, counter > 0, lockout ≠ 0 | nothing (the counter does not run during the lockout) | `0x4105BC`–`0x4105CE` |
| 3 | held, counter > 0, lockout = 0 | counter −= `0x800`; `vy` −= counter (new value) | `0x4105D4`–`0x4105E7` |
| 4 | held, counter = 0 | nothing | `0x4105F2` (`jge`) |
| 5 | held, counter < 0, airborne (bit `0x1`) | launches only if state bit `0x200` and `0x59E95C` ≠ 0 (the `0xB000` kind), else nothing | `0x4105F8`–`0x410614` |
| 6 | held, counter < 0, grounded | **launch**: state `|= 1`; counter := `0x9800` (`0xA800` under the weapon condition of `0x410633`–`0x410659`); `vy` := −4.0 (−2.0 off a `Rope`, state `0x1000`); lockout := 5 if `vx` ≠ 0, else 10 and state `|= 2`; sound `0x16` | `0x41061A`–`0x410723` |

Later in the same tick, gravity (`0x410B0A`–`0x410BCF`) adds `0x6000` (0.375) to `vy` and
clamps it at `0x60000` (6.0), while airborne with the lockout clear. The death and
weapon-glide variants add `0x2000` (§2.9). The lockout also skips the vertical move and the
floor probe (§2.9).

**What follows [derived from the branches above]:**

- **The launch edge is the counter, not the pressed word.** A launch needs the counter
  below 0, and only "not held" (row 1) writes −1. Holding the button through a landing
  therefore does **not** relaunch: the counter is 0 or positive. All 29 references to
  `0x59E94C` (27 writes, 2 reads) were listed (`grep 0x59e94c` over the listing). None lies in the landing code
  `0x410D3D`–`0x410E4E`, so the original **does not reset the counter on landing** [V].
  The engine does (`jump_hold = JUMP_HOLD_RELEASED` on touchdown, marked [H] since FL8).
- **A tap is a release before the lockout ends.** Rows 1–2: release during the 10 (5) lockout
  ticks and the counter is −1 before it ever runs, so the rise is the bare −4.0 launch.
- **A press in mid-air held until touchdown launches on the first grounded tick** (row 5
  leaves the counter at −1; row 6 fires on the next grounded tick). This is a buffered jump.
  The branch is [V]; that players see it is [H].
- **The counter is not gated on being airborne.** Landing while the counter is still positive
  and the button held applies row 3 on the ground. The effect is [H] (not run).
- **The full hold.** After the lockout the counter adds 0.5625, 0.53125 … 0.03125 to the
  upward speed over 18 ticks, 5.34 px/tick in total. Holding for 10 + 19 = 29 ticks (straight
  jump) or 5 + 19 = 24 ticks (moving jump) gives the full height; shorter holds give
  intermediate heights (§2.17.c table).

#### §2.17.c Measurements

**Engine, unit level [M].** `step_player` on the FL8 synthetic flat level
(`tests/unit/test_jump_physics.py::_flat`), standing start, jump held on ticks 1…N.
"apex" = launch y − minimum y of the body (feet origin), "land" = first grounded tick:

| N (ticks held) | straight: apex px / apex tick / land tick | moving (Right held): apex / apex tick / land / Δx |
|---|---|---|
| 1 (tap), 5 | 19.375 / 20 / 31 | 19.375 / 15 / 26 / 52 |
| 10 | 19.375 / 20 / 31 | 48.438 / 22 / 38 / 76 |
| 11 | 25.500 / 22 / 34 (real L1) | — |
| 15 | 48.438 / 27 / 43 | 69.562 / 26 / 47 / 94 |
| 20 | 69.562 / 31 / 52 | 79.906 / 29 / 51 / 102 |
| 25 | 79.906 / 34 / 56 | 81.469 / 29 / 51 / 102 |
| ≥ 30 | **81.469 / 34 / 56** | **81.469 / 29 / 51 / 102** |
| **any N through the `play` keymap** (`DEFAULT_KEYMAP.update`, Space held N ticks, pressed on tick 1) | **19.375 / 20 / 31** | **19.375 / 15 / 26 / 52** |

The same driver on the real `MEDIEVAL` plane 0 (feet at y 496 after the spawn fall) gives
identical numbers for N = 1, 10, 11, 20, 30, 60 and for the keymap path [M].

**Engine, drawn sprite [M].** The same real-L1 run, with the pose placement of
`engine/render.py` (`pose_top_left`, §2.6.2 c). The lowest opaque row of the drawn pose is
y 494 standing (`STA2`). At a full hold it reaches **394** (`JMP1` pose 5, ticks 34–37), a
**100 px** rise. On a tap it reaches **456** (ticks 20–23), **38 px**. The body rises 81.469
and 19.375. The tuck is pose geometry in the clip data, not physics.

**The recordings [M].** Both are variable-frame-rate WebM (A: 212 frames in 6.57 s; B: 136
in 3.82 s; about 32 fps). Times come from each frame's `pts` × 60, so every tick figure
carries ±2–3 ticks.

- **Which is which.** A is the original under the Lomax+ loader: window title "Lomax+", a
  File/Display/Sound/Language/Help menu, a 16:9 view of 1594 × 886 px inside 1706 × 933.
  B is our `play`: title `fps=60.0 plane=MEDIEVAL tiles=7920 camera=(0,336) collect 0/2`,
  a 1280 × 960 4:3 view, pillarboxed. Both show a HUD (Lomax+ draws the original's), so the
  title bars decide, not the HUD. The card's assignment (A = original, B = ours) stands.
- **Scale.** B: 1280 / 320 = **4.00** screen px per game px. A: **3.70 ± 0.02**. This comes
  from normalised cross-correlation of two B patches (scene at the L1 spawn), resized over
  scales 3.2–4.4 and matched in A frames 150/200 (peaks 3.70 and 3.72). It agrees with
  886 / 240 = 3.69.
- **Camera.** Frame-to-frame shift of a plane-0 region, by minimum absolute difference:
  the tree at x 100–400 (A), cross-checked on the ground at x 100–420 / y 640–880. The two
  agree within 3 screen px over the jumps. A's camera moves up to 229 screen px (62 game px)
  per jump; B's 44 (11).
- **A, jump 1 (held).** The crouch is first seen at t ≈ 77 (standing at t 75). The apex
  plateau runs t 109–112. The first landed frame is at t ≈ 130. The lowest drawn pixel (the
  cape) goes from screen-world y 506 to 138: **368 / 3.70 = 99.5 px** (read by eye on 3×
  zooms with 4-px ticks, about ±1 game px). The tunic median, a pose-sensitive
  cross-check, rises 452 → 80: 100.5 px. **A, jump 2 (held):** apex t 175–178, landing
  t ≈ 196, tunic rise 104 px from the post-landing baseline.
- **B (three identical jumps).** The lowest drawn pixel goes from 720 to 568: **152 / 4 =
  38 px**, the engine's tap exactly. Crouch to standing again takes about 25 ticks.
- **A tap was not recorded.** Both of A's jumps are held. The original's tap height rests
  on the maintainer's statement that it equals ours [M-maint] and on rows 1–2 above [V].
  Settle it with a recording of a tap in the original. The prediction is a 38 px drawn rise
  and a landing about 31 ticks after the press.

| | body rise (px) | drawn rise (px) | press → apex (ticks) | press → land (ticks) |
|---|---|---|---|---|
| original, held (video A) | — | **99.5** (jump 2: ≈ 104 tunic) | ≈ 33–36 | ≈ 52–54 |
| engine physics, held ≥ 30 ticks | 81.469 | **100** | 34 | 56 |
| engine via `play` keymap, any hold (video B) | 19.375 | **38** (B: 38) | 20 | 31 (B: ≈ 25) |
| original, tap | 19.375 predicted [derived] | not recorded | 20 predicted | 31 predicted |

#### §2.17.d Horizontal movement and air control [V unless marked] (Q51)

At the start of the tick (`0x40FC2D`–`0x40FC8D`) the hero picks one row of a table at
**`0x464450`**: 10 rows of six `s32` in 16.16 (row 9, FL39, is the dying hero, §2.26.b). `0x40FC86` is the table's only reference
(`lea edx,[eax*8+0x464450]`, stride 24); no store to it was found. Row index: 8 when
`0x59F1FC` ≠ 0 (an object being pushed, the `PUSH` clip, §2.6.2); else 0 when airborne;
else floor kind (`0x52C574`) + 1. Add 4 when held bits `0x000A` are set (`0x40FC65`). Bit
`0x0008` is the `Run` slot of the key table, DirectInput 157 = Right Ctrl by default (§2.28.a: name [V], default code [M]);
bit `0x0002` has no keyboard source.

| row | when | field 0 / 8: max left / right | +4: rest target | +0xC: accel | +0x10: over-speed decay | +0x14: no-key decay |
|---|---|---|---|---|---|---|
| 0 | air | −3.0 / +3.0 | 0 | 0.125 | 0.03125 | **0.03125** |
| 1 | flat floor | −3.0 / +3.0 | 0 | 0.125 | 0.0078125 | 0.09375 |
| 2 | shallow slope | −2.0 / +3.5 | 0 | 0.125 | 0.0078125 | 0.09375 |
| 3 | steep slope | +4.0 / +4.0 | +4.0 | 0.125 | 0.0625 | 0.09375 |
| 4 | air, run | −3.0 / +3.0 | 0 | 0.125 | 0.0625 | 0.0625 |
| 5, 6 | flat / shallow, run | −4.0 / +4.0 | 0 | 0.125 | 0.0078125 | 0.125 |
| 7 | steep, run | +5.0 / +5.0 | +5.0 | 0.125 | 0.0625 | 0.125 |
| 8 | pushing | −1.0 / +1.0 | 0 | 0.125 | 0.0625 | 0.09375 |
| 9 | death timer `0x59C708` ≠ 0 (FL39) | −1.0 / +1.0 | 0 | 0.125 | 0.0078125 | 0.09375 |

Update (`0x410356`–`0x4104AB`). The fields are negated, and left and right swapped, when the
floor mirror `0x52C5B0` is set. A non-zero override `0x49C4B4` replaces the maximum (§2.9).

- **Left held** (`0x8000`), not state `0x4`: if `vx` is already beyond the left maximum,
  `vx` = approach(`vx`, `+4`, `+0x10`). Otherwise `vx` −= `+0xC`, clamped at the maximum.
- **Right held** (`0x2000`): the mirror case with field 8.
- **Neither:** `vx` = approach(`vx`, `+4`, `+0x14`).

`approach(a, b, c)` (`0x413A80`) moves `a` toward `b` by `c` and does not overshoot.

**Consequences [derived]:** from rest on flat ground the hero reaches 3.0 px/tick in 24
ticks. With no key held, a ground stop from 3.0 takes 32 ticks (≈ 48 px of skid). In the air,
holding a direction accelerates 0.125/tick toward ±3.0. Holding nothing keeps the speed: from
3.0 it loses only 0.03125/tick, so 1.6 px/tick over a full 51-tick moving jump. A full-hold
moving jump at 3.0 carries about **153 px** (≈ 9.5 cells); the engine's 2.0 carries 102. The
"slope kind 2 forces ±1.5" of §2.9 belongs to the `Tonn` barrel, not to the hero; the hero's
steep row slides at +4.0 (mirrored by `0x52C5B0`).

**Video A [M, ±10 %].** Before the jumps the hero walks left at about **3.2 px/tick**
(screen x 877 → 688 over t 0–16, at 3.70; camera x fixed at the level's left edge). He then
slows to a stop over t 16–65, covering about 49 px. Row 1 predicts 48 px from 3.0, but over
32 ticks; the recording's stop takes about 49. The key-release tick is not visible, so the
duration is not a test. The speed above 2.0 and a gradual stop both contradict the
engine's 2.0 with an instant stop.

#### §2.17.e Builder list (two causes, two cards)

**Cause 1, the jump input. This is the reported defect and it alone restores the height.**

1. `src/lomax_modern/input.py` `Keymap.update`: `jump=bool(self.jump & held_keys)`, a level.
   Update the module docstring and `Input`'s docstring (`engine/entities.py`): `jump` is the
   **held** button, the original's `0x464434`.
2. `engine/state.py` `step_player`, launch rule: launch when `inp.jump and on_ground and
   player.jump_hold < 0` (rows 5–6), instead of `inp.jump and on_ground`. Write
   `jump_hold = JUMP_HOLD_RELEASED` on **every** tick on which the button is not held,
   grounded ticks included (row 1). **Remove** the touchdown reset `jump_hold =
   JUMP_HOLD_RELEASED`; the original has none [V].
3. Keep `SPIN` and the throw on the press edge (`prev_jump`/`prev_throw`), as they are.
   Check the `Rope` jump-off (`rope_hop`) and the `Jumppad` (`pad_standing` sets the counter
   to 0, §2.15.g) still gate correctly under a level jump.
4. Scripted inputs (`slice --input`, `solve`) are already level-triggered. With rule 2 a
   held jump no longer relaunches on landing, so re-run `solve` and the FL21 witness and
   regenerate any witness that relied on that.
5. Constants: none change (`JUMP_SPEED`, `GRAVITY`, `MAX_FALL`, `JUMP_HOLD_START`,
   `JUMP_HOLD_STEP`, `JUMP_LOCKOUT_*` are already the original's).

**FL26 fixed (Cause 1).** Items 1–3 are implemented (`Keymap.update` level jump; launch gated on
`jump_hold < 0`; counter written −1 on every non-held tick; touchdown reset removed). Cause 2 is
not. Tests: `tests/unit/test_jump_input.py` (KA1–KA5).

Known-answer tests, on the synthetic flat level of `tests/unit/test_jump_physics.py`:

- **KA1, play path.** `DEFAULT_KEYMAP.update({SPACE}, {SPACE})` on tick 1, then
  `({SPACE}, ∅)` up to tick N, then `(∅, ∅)`. With N = 60, straight: apex **81.469 px**,
  apex tick **34**, land tick **56**. With N = 1: **19.375 / 20 / 31**. Today both give
  19.375 / 20 / 31, so the test fails before the fix.
- **KA2, moving** (Right held as well): N = 60 → **81.469 / 29 / 51**, Δx 102 at 2.0;
  N = 1 → **19.375 / 15 / 26**.
- **KA3, hold length** (straight, through the keymap): N = 10 → 19.375; 11 → 25.5;
  15 → 48.438; 20 → 69.562; 25 → 79.906; 30 → 81.469.
- **KA4, no relaunch while held.** N = 80 straight: the hero lands on tick 56 and stays on the
  floor through tick 80. A release then a press launches again.
- **KA5, buffered jump.** Tap and land. Press again 10 ticks before touchdown and hold: the
  launch happens on the first grounded tick (`vy` = −4.0 on the tick after touchdown). The
  mid-air press also starts `SPIN` (counter −1 < `0x9000`, §2.14.c), as today.
- **KA6, real data** (`realgame` marker). L1 standing at feet y 496, N = 60: the drawn
  pose's lowest opaque row reaches y 394 (a 100 px rise); N = 1 reaches 456 (38 px).

**Cause 2, horizontal momentum. It changes how far a jump carries, not its height. It
deserves its own card; it re-routes `solve`.**

1. `engine/entities.py`: replace `WALK_SPEED` with the 9-row table above (16.16 values) and
   the row-index rule. `0x49C4B4` (`Tonn`) remains an override of the maximum.
2. `engine/state.py`: replace the instant `vx = ±WALK_SPEED / 0` with the accel / approach
   update of §2.17.d, on the row chosen at the start of the tick. The existing selector then
   draws `RUN` above 2.0, as it already does.
3. Known answers: from rest, Right held on the flat → `vx` = min(0.125·n, 3.0); 3.0 at
   n = 24. Release on the ground → −0.09375 a tick (32 ticks from 3.0). Release in the air →
   −0.03125 a tick. Full-hold moving jump from 3.0 → Δx = 153 ± 2 px.
4. Fallback [H] if the run row's key stays unread: rows 0–3 and 8 only (no run).

#### §2.17.f What stays open

The `0xB000` relaunch kind (state `0x200`, `0x59E95C`) is the jump out of the water, traced in
§2.41.f (S0-09); the `0xA800` weapon launch is named, not traced. The effect of a positive counter on the ground is [H]. The default
binding of held bit `0x0002` and the name "run" are [H]. The tap height of the original is
predicted, not recorded. The recordings' timing is ±2–3 ticks; a constant-60 fps capture
would tighten it. All in Q64.

**Reproduce.** Scratch files under `/tmp/fl22/`, not committed. Frames and derived crops
are in the maintainer's `artifacts/jump-compare/` folder, outside Git:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl22/lomax.asm
grep -n '0x59e94c' /tmp/fl22/lomax.asm                    # the 29 writes/reads of the counter
python3 -I movtab.py "$LOMAX_GAME_DIR/LOMAX.EXE"           # the 9 x 6 table at 0x464450
python3 engine_apex.py <repo>                              # §2.17.c table (synthetic level, physics vs keymap)
python3 real_apex.py <repo> "$LOMAX_GAME_DIR"              # the same on MEDIEVAL plane 0
python3 real_sprite.py <repo> "$LOMAX_GAME_DIR" 60         # drawn-pose rows per tick (1 = tap)
ffmpeg -i video_X.webm -vsync 0 fX/%04d.png; ffprobe -show_entries frame=pts_time ...
python3 camtrack.py fA 100 150 400 850 40 camA.csv         # camera shift (plane 0)
python3 scale.py fB/0001.png 400 150 1300 700 fA/0150.png 3.2 4.4 0.1   # A's scale
python3 aligned.py fA camA.csv 460 620 90 170 3.0 3 59 61 1 4 zA_apex.png  # zooms read by eye
```

### 2.18 The wizard's hat, the wizard and the text box (`Lorock`, 2026-11-30, FL23)

The maintainer played L1 in the original and in our engine. In the original a purple
wizard's hat with blue sparkles hangs near the start; touching it brings out a wizard
and a grey text box, and both go away when the hero walks off. Our engine shows none
of this. This section reads the object from `LOMAX.EXE` (read-only `objdump` pass) and the
user's own `MEDIEVAL.WLD`, `MAIN.WLD` and `GAME.TXT`, and checks it against the
maintainer's recordings `video_C` (the touch and the box) and `video_D` (the idle hat).
Both recordings show the retail binary run through the Lomax+ loader. The title bar says
"Lomax+" and the view is about 432 × 240 game pixels at a scale of 3.69 (§2.17 measured
the same).

Grades: **[V]** read in the listing, nothing executed; **[M]** measured by the named
command on the user's own files or recordings; **[M-maint]** the maintainer's statement;
**[H]** a guess; **[derived]** computed from [V]/[M] inputs. Ticks are 1/60 s. Entity
fields as in §2.12.a. Game text is not reproduced here: strings are named by language
block, message index and line count only.

#### §2.18.a Verdict

1. **The hat is the `Lorock` placement (index 69 → init `0x4339B0`), one in L1 at (301,
   451), flags `0x0`, p1 0 [M, `fl23_probe.py`; V handler].** It is not in the "hidden
   by design" list: §2.12.b already lists it as drawn (the talking NPC). It sits 212 px right
   of the `Start` at (89, 407) and 44 px lower.
2. **Three states and one screen-space child [V].** The idle hat bobs and drips four
   sparkle particles. A touch replaces the hat with the wizard: a smoke puff and star burst,
   a hop, a landing, and then a talk loop. When the wizard has landed it creates the text
   box. The text box is a separate entity drawn at the fixed screen point (64, 60). It shows
   message p1 of the current language from `GAME.TXT`, in the `MAIN` `Cset` font, inside a
   9-slice window 192 px wide. The wizard leaves (`DISA`) when the hero is more than 100 px
   away in x or more than 80 px away in y (with a 20 px bias). The text box is removed on
   the same tick.
3. **The hero is never touched [V by scan].** `0x4339B0`–`0x433ECF` writes no global. It
   reads only hero x/y (`0x59F23C`/`0x59F240`), the language `0x464570` and the text tables.
   The hero keeps full control, as in video C, where he walks while the box is up [M].
4. **Re-armed per touch [V mechanism, derived consequence].** When `DISA` ends the wizard
   is released with `0x412B80`. That clears the placement's spawned bit, so the window spawn
   (§2.13.f) makes a fresh hat again later, with the same message. It is not one-shot per
   level life. The new hat can appear only once the spot has left the inner view box,
   because the spawn skips placements inside that box after the opening (`0x59F1DC`).
5. **Video against code.** The idle hat and sparkles, the puff, the hop and landing, and
   the box (9 rows, translucent grey with a dark frame, upper middle of the view, hero free)
   all agree [M]. The row lengths of the box match message 0 of language block 0 [M]. Touch
   → box takes 77–83 ticks in the video and 83–85 ticks in the code [derived]. The two
   ranges meet at 83 ticks, which is the recording's resolution (frames 2 ticks apart,
   §2.18.g). The disappearance is not in either recording. It is [V] in the code and
   [M-maint] from the maintainer.

#### §2.18.b Idle: the hat and its sparkles (init `0x4339B0`, update `0x433A70`, draw `0x433DC0`) [V unless marked]

- **Init.** Update `0x433A70`, draw `0x433DC0` (`0x4339BC`–`0x4339C3`). Four particle
  velocities are fixed once at `+0x80`…`+0x9C`, as pairs (vx, vy) in 16.16:
  vx = (rand & 31)·1024 − 15360 (−0.234…+0.250 px/tick), vy = (rand & 15)·4096 + `0x18000`
  (+1.5…+2.44 px/tick, **downwards**) (`0x4339D0`–`0x4339FD`). Then the init forces clip
  `STAR`, builds a 4-particle emitter at `+0xA8` from it (`0x42B910`, `0x433A0D`–`0x433A17`),
  and forces `HAT` (`0x433A1F`). Bob counter `+0x11C` := 0, child link `+0x118` := 0.
  Message index `+0x114` := placement p1 (`movsx [node+0x1A]`) when the word at
  `[node+8]+0x18` is ≥ 1, else 0 (`0x433A3B`–`0x433A57`). That word is read as the
  parameter count [H]. In L1 p1 = 0, so the index is 0 either way.
- **Emitter `0x42B910(e, buf, 4)`.** It stores K = the `STAR` keyframe count (6 [M]) and
  K frame pointers. Particle i starts with age −1 − i·(4K/4): −1, −7, −13, −19, so the
  four start staggered (`0x42B96B`–`0x42B999`).
- **Each idle tick, in order:**
  1. Advance the `HAT` pose (`0x4161B0`). `HAT` has 6 poses at rate 64, so 4 ticks a pose
     and a 24-tick loop [M].
  2. Particles (`0x42B9B0(e, buf, 1, 3)`): age += 1. At age 0 or age ≥ 4K (24) the particle
     respawns at x = hat x + (rand & 3) − 9, y = hat y + (rand & 3) − 11, age 0
     (`0x42B9DE`–`0x42BA49`).
  3. Move each particle by its fixed velocity (`0x42BA80`). One life is 24 ticks, so a
     particle falls 36–59 px [derived]. That is the "column dripping below the hat" of video D
     [M].
  4. **Touch test** `0x414390` (the hero's box overlaps the hat's box, same plane, no death
     in progress; §2.12.a). The `HAT` box is (−20, −20, 20, 10) [M, `clips.py`]. On a
     touch → §2.18.c, and the bob is skipped on that tick.
  5. **Bob:** `+0x11C` += 1. vy := −0.25 when bit 5 of the counter is set, else +0.25. Then
     y += vy (`0x433AFE`–`0x433B2F`). The hat goes down 8 px over 32 ticks and back up over
     the next 32 (a 64-tick period, y ∈ [451, 459] in L1) [derived].
- **Draw `0x433DC0`:** the default draw of `HAT` (`0x40C270(e, 1000, 0, 0)`), then the
  particles (`0x42BAD0`). Frame = age >> 2 of the K `STAR` frames
  (`and eax,0xFFFFFFFD; sar eax,1` indexes 8-byte pairs, `0x42BB71`–`0x42BB82`). The
  particles are drawn camera-relative and culled when the hat is outside the camera
  window [−200, 520] × [−200, 440] (`0x42BB23`–`0x42BB45`). `STAR` shrinks from 16 × 16 to
  8 × 6 over its 6 frames [M]. Each particle is blitted at
  (particle x + frame `d`, particle y + frame `e`) — `word[frame+0x10]`/`+0x12` of the frame
  returned by `0x4163A0` (`0x42BB89`–`0x42BBB8`) [V] — **not** at the keyframe `dx`/`dy`
  (`0x59F168`/`0x59F16C`, unused by the particle draw), and through the `STAR` chunk's own
  palette slot (`flags & 0x7FFF` = 9 in HAUNTED [M], §2.11.e), not slot 0. Placing `STAR`
  by keyframe `dx`/`dy` on the global palette was the cause of the maintainer's "sparkles
  misaligned / wrong colour" report.
- **Spawn/despawn of the hat:** placement flags `0x0`, so class 0, margin 80 × 80
  (§2.13.f). The hat exists only while the camera is near.

#### §2.18.c The touch and the hop (`0x433AB1`–`0x433AFD`, update `0x433B40`) [V unless marked]

- **On the touch tick:** `0x42B2D0(e, 4)`, then update := `0x433B40`, draw := 0 (the
  default draw; the particles are no longer drawn), clip `APPE`, vy := −3.5
  (`0xFFFC8000`), `+0x62` := 2 (despawn class 2, margin 340 × 140), `+0x58` |= `0x1`
  (meaning [H]), y += 30 (`0x433AB1`–`0x433AF9`).
- **`0x42B2D0(e, n)` (also the `Start`'s call at timer 120, §2.12.b):** it calls `0x42B330`
  n times, and each call spawns one star-burst child from `MAIN` `Trapdoor` clips
  `STA1`/`STA2` (`0x42B39D`, `0x42B3E0`). It then spawns a `Trapdoor` `PUFF` (update
  `0x42FD20`, `+0x60` := 3) and plays sound `0x2F` (`0x42B2EA`–`0x42B31C`). Video C shows a
  grey smoke cloud with blue stars at the touch, from 2.444–2.479 s [M].
- **Hop, each tick (`0x433B40`):** advance the pose. While the clip is not `LAND`:
  vy += 0.125 (`0x2000`), y += vy, then the floor probe `0x413B90(plane, x, y, 4)`
  (§2.9.a). When vy ≥ 0, a floor was found (≠ 20000), and 0 ≤ y − floor < 8: y := floor,
  vy := 0, clip `LAND` (`0x433BEB`–`0x433C61`). `APPE` (12 poses, 48 ticks) loops if the
  hop lasts longer.
- **L1 numbers [M, `wiz_sim.py` with the engine's port of `0x413B90`]:** the hop starts at
  y 481–489 (the hat's bob phase + 30), peaks at 433–441, and lands on the floor at y 534
  after 66–68 ticks. Video C shows the wizard rise and fall onto the platform [M].
- **On the tick `LAND` wraps** (3 poses × 4 = 12 ticks): update := `0x433C70`, clip `EXHA`,
  timer `+0x80` := 120, and the text-box child is created (§2.18.e) (`0x433B60`–`0x433BEA`).
  The timer `+0x80` is the old particle-0 vx slot, which is reused.

#### §2.18.d Talking and leaving (update `0x433C70`) [V unless marked]

Each tick, in order:

1. Advance the pose. If the clip is `DISA`: when it wraps, release the entity
   (`0x412B80`) and stop. `DISA` has 15 poses [M], so 60 ticks (`0x433C84`–`0x433C9E`).
2. If the pose wrapped and the clip is `STAY` → `BLAH` (`0x433C9F`–`0x433CB6`).
3. Timer `+0x80`: decrement while > 0. When it reaches 0, r = rand & 3:
   - 0 → `TALK`, timer 120 + (rand & 63);
   - 1 → `EXHA`, timer 60 + (rand & 63);
   - 2 or 3 → `STAY` (only if the clip is not `BLAH`), timer 120 + (rand & 63)

   (`0x433CB9`–`0x433D3A`). This is the idle chatter. The text does not change.
4. **Leave test**, skipped when `+0x62` = 3: no write of 3 in this handler, so [H] it is
   for another caller. The test is
   |x − hero x| > **100** or |y − hero y − **20**| > **80**, with x, y the wizard's feet and
   the hero's feet origin (`0x433D47`–`0x433D72`). When it fires: sound `0x1B`, clip
   `DISA`, `+0x58` |= `0x1`, the text box's `+0x80` := 1 (it removes itself at its next
   draw), and `+0x118` := 0 (`0x433D74`–`0x433DAA`).
   - L1 known answers [derived]: wizard at (301, 534). Leave when hero x < 201 or > 401, or
     hero y < 434 or > 594.
   - There is no hysteresis and no timer. The test runs every tick from the first talking
     tick. The hop phase has no leave test, so a hero who runs off during the hop gets a
     wizard that lands, leaves on its first talking tick, and kills the box before its first
     visible draw (5-draw delay, §2.18.e) [derived].
5. **What follows the release [V].** `0x412B80` clears the placement node's spawned bit
   (`and word [node+0x14], 0x7FFF`, `0x412C2E`). The window spawn `0x412450` skips only
   nodes with that bit set (`test byte [node+0x15], 0x80`, `0x4125AA`). So the `Lorock`
   spawns again: as a hat, with fresh particles and the same message, when the placement is
   inside the class-0 margin and, after the opening, outside [cam x − 40, cam x + 360] ×
   [cam y − 30, cam y + 270] (§2.13.f). In practice the hero must walk far enough for the
   spot to leave the view, then come back [derived]. A released `Henchlemming` is re-armed
   the same way (§2.13.f).

#### §2.18.e The text box: entity, source, layout (`0x433B87`–`0x433BEA`, draw `0x433DF0`) [V unless marked]

- **Entity.** `0x412800(0, "Cset")` creates a parentless entity whose record is `MAIN`'s
  `Cset` (`0x4162D0`; `0x4668C0` = "Cset"). It gets draw `0x433DF0`, `+0x58` |= `0x2` (never
  updated), `+0x60` := −1, `+0x62` := 3 (never despawned), x := 64, y := 60, kill flag
  `+0x80` := 0, message `+0x84` := the wizard's `+0x114`, delay `+0x88` := 5.
  `MAIN` `Cset` holds `CSET` (46 keyframes), `WIN1` (9) and `WIN2` (8) [M].
- **Screen space.** The text is drawn with `0x40A7B0(kf, flags, x, y)` at the constant
  (64, 60) plus offsets, with no camera term. `0x40A7B0` adds the keyframe's `+0x10`/`+0x12`
  offsets and queues the sprite (`0x40A7EF`–`0x40A81C`). So the box sits at the same screen
  place wherever the hero is. Video C agrees: the upper middle of the view [M].
- **Draw, each rendered frame (`0x433DF0`):**
  1. If the kill flag is set, release it (`0x412B80`) and stop (`0x433E33`–`0x433E47`).
  2. Delay: `+0x88` −= 1 while > 0, and nothing is drawn until it reaches 0. The text
     appears on the **5th draw** and is then drawn every frame (`0x433E48`–`0x433E5B`).
     There is no typewriter: all lines appear at once.
  3. Entry e = message + 90 · language (`0x464570`, 0–4, set by the five Language menu
     items `0x800F`–`0x8013`, `0x40E1B6`–`0x40E276`). The words at `0x4770B8 + 4e`
     (offset) and `0x4770BA + 4e` (line count n) locate the lines in the text block
     `0x4777C8` (`0x433DF3`–`0x433E2F`).
  4. When n is even, y += 4 while the lines are drawn. Line i (0-based) is drawn by
     `0x41F030(box, 64, y + 8i, line)`, and the pointer then skips past the line's NUL
     (`0x433E5D`–`0x433EA5`).
  5. The window: `0x41EC10(box, 12, n / 2)` (n / 2 truncated). That is an interior of
     12 · 16 = **192** × 16 · ⌊n/2⌋ px at (64, 60) (`0x433EA9`–`0x433EB6`).
- **Font `0x41F030(e, x, y, s)` [V].** It sets clip `CSET` and draws one glyph per
  character at an 8 px advance. The glyph is the keyframe `CSET[k]` at (x + 8j, y − 4)
  (`0x41F046`–`0x41F111`). The glyph index k is:

  | k | character(s) |
  |---|---|
  | 0–25 | `A`–`Z` |
  | 26–35 | `0`–`9` |
  | 36 | `.` |
  | 37 | `,` |
  | 38 | `!` |
  | 39 | `?` |
  | 40 | `+` |
  | 41 | `-` |
  | 42 | `'` |
  | 43 | `(` |
  | 44 | `)` |
  | 45 | `/` |

  The mapping is built by the switch at `0x41F124` on the byte table `0x41F154`. A space,
  any lower-case letter and every other byte draw nothing but still advance 8 px. The
  highest index, 45, is consistent with `CSET`'s 46 keyframes [M]. Glyphs are 12 × 8
  (26 of them) or 8 × 8 and smaller [M]. `GAME.TXT` holds 70 lower-case bytes, and these
  would draw as blank cells [M].
- **Window `0x41EC10(e, cols, rows)` [V for the calls, H for the piece offsets].** The
  interior is w = 16·cols, h = 16·rows at (X, Y) = the box's x/y.
  - **`WIN1` pass (only when `0x469A00` ≠ 0).** Fill keyframe 8 is tiled over the
    interior every 16 px. Then corners 0/1/2/3 and edges 4 (top), 5 (right), 6 (bottom) and
    7 (left) are drawn at X − 16 / X + w and Y − 16 / Y + h, all with flags | `0x820000`
    (`0x41EC61`–`0x41EE6A`).
  - **`WIN2` pass (always).** The same eight border pieces (keyframes 0–7) are drawn
    without that flag (`0x41EE6D`–`0x41EFD8`).
  - **`0x469A00`.** Set to 1 only at `0x406E6E`, after a capability test on device tables
    `0x46A1B8`/`0x469EE8`. "The Direct3D path is active" is the reading [H]. Bits 16–23 of
    the flags (`0x82`) select a blended draw in `0x40A7B0` (`0x40A82D`–`0x40A8C6`), so
    "translucent fill" is [H].
  - **Video C [M].** It shows a translucent grey fill (the background shows through) inside
    a dark frame.
  - **Piece offsets.** The keyframe offsets form a nine-slice around one 16 px cell:
    - `WIN1`: corner/side dx ∈ {−8, 0, 16}, sizes 12/20/12;
    - `WIN2`: corner/side offsets ∈ {−11, 0, 16/24}, border 4 px;

    [M]. How these combine with the X − 16 / X + w positions is not settled, so it is
    Q65. Build against the measured geometry below.
- **Measured geometry (video C, 9 lines; game px, x relative to the text start, y
  absolute) [M, `textrows.py`, `rowext.py`, `scan.py`]:**
  - Line pitch: **8.0**.
  - Text rows: y **55.5–126.8** (9 rows).
  - Grey area: **208 × 80** = the 192 × 64 interior + **8** on every side.
  - Frame: a further **3–4 px** beyond the grey (brown, then a 1 px black line).
  - Horizontal centre: 216 of the about 432-px Lomax+ view, which is 64 + 96 + 56. The
    whole box is shifted by (432 − 320)/2 = 56, so the loader centres screen-space draws
    [M]. In a 320 view the box is centred at x 160 [derived].
- **Draw order [H].** `0x40A7B0` pushes each sprite onto the head of its layer list
  (`0x40A929`–`0x40A92D`). The text is queued before the window, so the window comes first
  in the list. The text over the box in video C fits "lists are painted head first", but
  that is [H] until the list walker is read.

The modern readable box is a maintainer-requested deviation from the original look, [M] (here
"maintainer-requested", not "measured"): the grey rect, grown by 3 px on every side and by 2 px
per line after the first, is filled with navy ≈ RGB (16, 20, 36) at 90 % over the background,
inside the same 4 px dark frame; the line pitch is 10 px; the same `CSET` glyph silhouettes are
drawn in off-white ≈ RGB (255, 244, 214) over a 1 px near-black ≈ RGB (8, 8, 12) outline in the
four directions, with no extra tracking; a box that would leave the view is shifted inside it.
`--authentic` / `--textbox original` keep the original pixels described above.

FL85 [M] (maintainer-requested; the maintainer still has to choose one): the flat repaint of
`readable` also turns the glyph's own black outline (palette index 7, and the near-black index 5)
into text colour. In the `CSET` glyphs the shape cue is a tone ramp (indices 1-4 body greys, 6 a
light edge, 5 and 7 near black), so R/A, W/U and N/H, whose silhouettes differ in 6-13 pixels,
differ in only that many pixels once flat (rendered, |ΔL| >= 0.05: 13, 10 and 6), against 30-31
with the ramp. `--textbox shadow|spaced|large` therefore keep the ramp (stretched to 176..255, the
black stays dark) and never dilate; `plain` uses the project's own 5x7 font. Layouts: `shadow`
advance 9, pitch 11, +4 px padding, 1 px down-right shadow; `spaced` advance 10, pitch 12, 16 px
side padding, re-wrapped to 19 columns and tightened by steps `(2,12) (1,11) (0,10) (0,9) (0,8)`
until it fits; `plain` 5x7 at 2x (advance 12, pitch 18) else 1x (advance 6, pitch 8); `large` 2x
(advance 16, pitch 15) else `shadow`. All draw an opaque panel `0x18E6` in the same 4 px frame,
keep the text origin at (64, 60) (+ view centring), stay below y 44 (the HUD is drawn after the
box) and join the engine's `DU-`/`RING` hyphenation back into words before re-wrapping. The
original does not page a message; neither do these. See `engine/lorock_text.py`.

#### §2.18.f `GAME.TXT`: the loader and the message used in L1 [V loader, M counts]

- **Loader `0x416BA0`** (one caller, `0x407FEB`; "once at startup" is §6's `[S2]`) reads `GAME.TXT`
  (`0x464CF8`) into the buffer `0x52C708`. It then copies the kept bytes to the heap and
  sets the base `0x4777C8` (`0x416C83`–`0x416CA9`). The grammar, read byte by byte:
  - Capturing starts **on** at byte 0.
  - `&` ends the file.
  - `@` starts the next language block: entry base += 90, index := 0, offset := here,
    capture off.
  - `#` ends a message: entry[base + index] := (offset, line count), index += 1,
    offset := here, count := 0, capture off.
  - CR while capturing stores a NUL and counts a line.
  - LF turns capture on.
  - Any other byte is stored while capturing.

  So the text before each `#` is one message. The rest of the `#`/`@` line is skipped,
  and lines are NUL-terminated strings packed back to back (`0x416BE8`–`0x416C7E`).
- **The user's file [M, `fl23_probe.py`]:** 5 language blocks (4 `@`), 84 messages each
  (420 `#`). Line counts: 345 one-line messages, the rest 3–12 lines. 70 lower-case bytes
  and no bytes ≥ `0x80`.
- **L1's message** is p1 0, so entry 0 in language 0. It has **9 lines** of lengths
  24, 24, 24, 22, 23, 22, 22, 22, 24, and the longest equals the 24-cell interior.
  - Video C, read with Lomax+'s language setting: the box has 9 rows. Rows 2–8 end at
    right edges that match lengths 24, 24, 22, 23, 22, 22, 22 exactly at 29.5 px (8 game px)
    a cell. Rows 1 and 9 touch the rounded corners and are not measurable [M,
    `rowext.py`].
  - Before the grammar was read, a loader model that started with capture off dropped the
    first line and gave 8. The video's 9 rows are what caught it.
- **Language 0 is the language the recording shows** [M by the row match]. Which language
  0–4 is which name is not established here.

#### §2.18.g What the recordings show next to the code

| What | Video (C: touch/box, D: idle) | Code | Agree? |
|---|---|---|---|
| Idle hat in the air, bobbing, sparkles falling under it | D: from the first frame after the fade-in; C: first frames [M] | bob ±0.25 px/tick, 64-tick period; 4 particles falling 1.5–2.4 px/tick for 24 ticks [V] | yes (period and amplitude not measured) |
| Touch | C: hero jumps into the hat; puff and stars at 2.444–2.479 s [M] | box overlap `0x414390`, no hero-state condition beyond "not dying, same plane" [V] | yes |
| Wizard appears | C: rises out of the puff, falls onto the platform [M] | `APPE` hop, vy −3.5, g 0.125, lands at y 534 after 66–68 ticks [V + M] | yes |
| Box | C: first frame 3.791 s (previous 3.763 s), present to the end (3.93 s) [M, `edgetime.py`] | `LAND` 12 ticks + 5 draws after landing; touch → box 83–85 ticks [derived] | 77–83 ticks measured [derived from pts]; the ranges meet at 83 (frames 2 ticks apart, VFR capture) |
| Box content and size | 9 rows, 208 × 80 grey + frame, translucent [M] | entry 0: 9 lines → interior 192 × 64; fill only on the `0x469A00` path [V + M] | yes (piece offsets: Q65) |
| Hero while the box is up | C: walks freely [M] | no write to any global [V by scan] | yes |
| Box goes away when the hero walks off | not recorded; [M-maint] | 100 / 80 px leave test, `DISA` 60 ticks, box killed at once [V] | not checked by video |
| The two-word caption sprite at the start | C: shown until ≈ 2.5 s [M] | not drawn by `Lorock` (no such call in `0x4339B0`–`0x433ECF`) [V] | not this object (the `Start`, FL25) |

#### §2.18.h Builder list (FL23 build card) with `[H]` fallbacks

Scope note: plan 47's out-of-scope list names "`Lorock`'s speech"
([`../roadmap/47-first-level-plan.md`](../roadmap/47-first-level-plan.md), the scope
table). Building this list is the maintainer's decision, and this pass does not edit the
plan. **FL28 builds it** (`src/lomax_modern/engine/lorock.py`; box offsets [H] per Q65: the
measured grey fill + 4 px frame as plain rectangles, language 0, spawn/despawn reusing the
`Henchlemming` window, `PUFF` only for the touch effect; all labelled in the slice's
`lorock rules` line). Plan 47's reading of the object as a "small hatted creature … trail of blue dots
[H]" is the idle hat and its particles (§2.18.b).

1. **Placement → entity.** `Lorock` with fields: state ∈ {`HAT`, `HOP`, `TALK`, `DISA`};
   x; y (16.16); vy (16.16); bob counter; timer; message = p1 (0 without params); the four
   particle (x, y, age) with fixed (vx, vy) chosen at spawn; and a link to the text box.
   Spawn/despawn: class from the placement (0 in L1). When `DISA` ends, re-arm the
   placement (clear its spawned flag) as §2.13.f does for released entities.
2. **Per tick** (entity updates run before the hero's tick, §2.13.f):
   - `HAT` per §2.18.b: pose, particles, move, touch, bob, in that order.
   - On touch: the `0x42B2D0(4)` effect (four `Trapdoor` `STA1`/`STA2` bursts, a `PUFF`,
     sound `0x2F`; the burst motion is outside this card, so [H] fallback: draw `PUFF` once
     at the hat), then y += 30, vy = −3.5, `APPE`.
   - `HOP` per §2.18.c.
   - `TALK` per §2.18.d, in the listed order. Use the engine's RNG for the three random
     choices.
3. **Text box.** A screen-space overlay entity at (64, 60), shifted by (view width − 320)/2
   in a wider view. It is created on the `LAND` wrap and drawn from its 5th draw. Draw the
   window, then the text on top [H order]. Window: grey translucent fill [H] over
   [X − 8, X + 200) × [Y − 8, Y + 16⌊n/2⌋ + 8) and a 3–4 px frame outside it, taken from
   `WIN1`/`WIN2` by the nine-slice offsets once Q65 settles them. Until then use the
   measured geometry. Text: n lines, line i at y = 60 + 8i (+4 when n is even), 8 px cells
   from x 64, glyph `CSET[k]` by the table in §2.18.e drawn at (x + 8j, y − 4) plus its
   offsets. Kill it on the wizard's leave tick.
4. **Text source.** Port the `0x416BA0` grammar (§2.18.f) as a reader of the user's
   `GAME.TXT`, with the language index from config (default 0). Never ship or log the text.
5. **Constants (VA):**

   | Constant | Value | VA |
   |---|---|---|
   | bob speed | 0.25 | `0x433B12`/`0x433B1A` |
   | bob half-period (bit 5) | 32 | `0x433B0B` |
   | particle count | 4 | `0x4339B7`, `0x433A13` |
   | particle spread / offset | & 3, −9 / −11 | `0x42BA0C`–`0x42BA40` |
   | particle velocity | vx (r & 31)·1024 − 15360, vy (r & 15)·4096 + `0x18000` | `0x4339D8`–`0x4339F4` |
   | particle life | 4 · K = 24 | `0x42B9F3` |
   | hop start | y + 30 | `0x433AF2` |
   | hop vy | −3.5 | `0x433ADB` |
   | hop gravity | 0.125 | `0x433BF1` |
   | landing window | 0 ≤ y − floor < 8 | `0x433C43` |
   | talk timers | 120 + r & 63 (`TALK`, `STAY`), 60 + r & 63 (`EXHA`) | `0x433CF9`–`0x433D37` |
   | first timer | 120 | `0x433B7D` |
   | leave dx / dy bias / dy | 100 / 20 / 80 | `0x433D57`, `0x433D67`, `0x433D6F` |
   | sounds | touch `0x2F`, leave `0x1B` | `0x42B319`, `0x433D74` |
   | box origin | (64, 60) | `0x433BB5`, `0x433BBC` |
   | box columns | 12 | `0x433EB3` |
   | box draw delay | 5 | `0x433BE0` |
   | line pitch | 8 | `0x433E97` |
   | even-n shift | +4 | `0x433E6A` |
   | glyph advance | 8 | `0x41F10B` |
   | glyph y | −4 | `0x41F081` |
   | entries per language | 90 | `0x416C03` |
6. **Known-answer tests:**
   - (a) Synthetic `GAME.TXT`: `"AB\r\nCD\r\n#\r\nEF\r\n#\r\n@\r\nGH\r\n#\r\n&"` → entry 0 =
     2 lines (`AB`, `CD`), entry 1 = 1 line (`EF`), entry 90 = 1 line (`GH`), and nothing
     else.
   - (b) The glyph table at its ends: `A` → 0, `Z` → 25, `0` → 26, `9` → 35, `/` → 45,
     space or `a` → no glyph but an 8 px advance.
   - (c) n = 9 → interior 192 × 64, text rows at y 56 + 8i before glyph offsets; n = 8 →
     192 × 64 with +4.
   - (d) Leave test with the wizard at (301, 534): hero (401, 534) stays, (402, 534) leaves;
     (301, 434) stays, (301, 433) leaves.
   - (e) Hop from y 481: lands at 534 on tick 68; from 489: tick 66 (real L1, `realgame`).
   - (f) Real install (`realgame`): entry 0 of language 0 has 9 lines with lengths 24, 24,
     24, 22, 23, 22, 22, 22, 24 (numbers only); `CSET`/`WIN1`/`WIN2` have 46/9/8 keyframes.
7. **Fallbacks [H]:** draw order window-then-text; translucent fill always on (the
   recording's look); `+0x58` bit `0x1` ignored; the `+0x62` = 3 skip ignored.

#### §2.18.i What stays open

Q65: the per-piece offsets of `WIN1`/`WIN2` (how keyframe `+0x10`/`+0x12` relate to the
file dx/dy for this record), the meaning of `0x469A00` and of the `0x82` blend byte, the
draw-list order, which caller sets a talking wizard's `+0x62` to 3, the language names of
blocks 0–4, and a recording of the walk-away (the leave and the re-arm).

**Reproduce.** Scratch files under `/tmp/fl23/`, not committed. Frames stay in the
maintainer's `artifacts/jump-compare/` folder, outside Git:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl23/lomax.asm
awk '$1=="4339b0:"{p=1} $1=="433ed0:"{exit} p' /tmp/fl23/lomax.asm         # the whole handler
python3 -I bytes.py "$LOMAX_GAME_DIR/LOMAX.EXE" 4668c0 1 cstr                 # -> Cset
python3 -I bytes.py "$LOMAX_GAME_DIR/LOMAX.EXE" 41f154 32 u8                  # glyph switch bytes
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MEDIEVAL Lorock         # 9 clips, poses, boxes
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MAIN Cset               # CSET 46, WIN1 9, WIN2 8
env PYTHONPATH=src python3 fl23_probe.py "$LOMAX_GAME_DIR"   # placements, keyframe sizes, GAME.TXT counts
env PYTHONPATH=src python3 wiz_sim.py "$LOMAX_GAME_DIR"      # the hop on the real floor
ffprobe -show_entries frame=pts_time video_C.webm; ffmpeg ... crop=400:2:600:236 -> edgetime.py
python3 -I textrows.py / rowext.py / scan.py C_4.5.rgb ...    # box rows, row ends, frame edges
```

### 2.19 Ambient birds and ladybugs (`Birds`, `Ufos`, `Beestjes`, 2026-11-30, FL24)

The maintainer's L1 recording of the original (`video_C`, Lomax+ loader, 3.70 screen px per
game px, a view about 431 game px wide, §2.17) shows small birds crossing the sky and red
ladybugs drifting over the screen, some in front of the playfield. Our engine draws none of
them that move. This section reads the three objects responsible from `LOMAX.EXE`
(read-only `objdump` pass) and the user's own `MEDIEVAL.WLD`, then checks them against the
recording. §2.11.d (`Birds`) and the `Beestjes`/`Ufos` rows of §2.12.b were already [V]; this
pass adds what a builder needs (sprites, timers, draw depth, despawn, RNG, video) and fixes
two numbers in those rows.

Grades: **[V]** read in the listing, nothing executed; **[M]** measured by the named command
on the user's own files or recording; **[M-maint]** the maintainer's statement; **[H]** a
guess; **[derived]** arithmetic on [V]/[M] inputs. Ticks are 1/60 s; velocities in game px
per tick; 16.16 values written as decimals. Entity fields as in §2.12.a. No sprite, frame or
game byte is reproduced; sprites are named by bank, record, clip and size only.

#### §2.19.a Verdict

1. **No global ambient system [V].** All three are ordinary `GNMY` placements whose handlers
   are reached only through the names table `0x4647B8` (index 52 → `0x4270A0` `Beestjes`, 53
   → `0x427300` `Ufos`, 83 → `0x431110` `Birds` [M, `bytes.py`]); no code stores any of their
   update pointers (`0x427150`, `0x4273D0`, `0x4275F0`, `0x431140`) outside these inits [V by
   scan]. They are created per level by the normal spawn passes (level build `0x4123A0` for
   flag `0x4000`, the window spawn `0x412450` otherwise, §2.12.a).
2. **L1 has three kinds [M, `fl24_probe.py`]:**

   | What the video shows | Placement(s) in L1 | Record (MEDIEVAL `NMY`) | Plane, depth |
   |---|---|---|---|
   | small dark-blue birds crossing the sky | `Birds` × 2 at (75, 122), (97, 105), flags `0x4000` | 6 `Birds` | plane 12, depth 35 |
   | red (and pink) bugs rising from the bottom of the view | `Ufos` × 1 at (260, 487), flags `0x0`, params (10, 0, −200) | 41 `Ufos` | plane 0, depth 147/148/152/154 |
   | red ladybugs walking on the ground, flying off when touched or after a while | `Beestjes` × 19, flags `0x0`, x 371–1434 and 2604–2942 | 42 `Beestjes` | plane 0, depth 152 |

   So the "ladybugs flying across the screen" are mostly `Ufos` children, the "birds in the
   background" are the two `Birds`, and the ground ladybugs are `Beestjes`.
3. **Purely cosmetic [V by scan].** No handler calls a sound routine, a counter or a hero
   write; `Birds` and `Ufos` children call no contact test at all, and `Beestjes` call only
   `0x414390` (touch → fly off) and the floor probe. None sets `+0x58` bits `0x20` (hurts) or
   `0x10000` (hittable): `Birds` and `Ufos` children store `+0x58` := 0 (`0x4311A4`, and the
   clone `0x4129B0` at `0x412AD8`); `Beestjes` keep the placement's `flags & 0xFF00` = 0 in L1
   [M]. No coins, no score, no damage.
4. **Depth against the hero and the playfield [V rule, derived values].** The hero's depth
   index is 6 (`0x40F90A` stores `0x59F260` := 6) → 144 + 6 = **150**. The birds (35) are
   behind plane 11 (64) and plane 0 (144). Every bug is in front of plane 0's tiles; `Ufos`
   children with depth index 0/1 (147/148) pass **behind the hero**, with 2/3 (152/154) **in
   front of him**, and `Beestjes` (152) are in front of him. Plane 0's own `Parallax` is also at
   154 (§2.11.a); the order inside one depth bucket was not read [H]. This is the
   maintainer's "some in front" [M-maint]; that some pass behind the hero was not checked on
   the video.
5. **Video against code [M, `track2.py`, frames 141–255 where the camera is still]:** birds
   (2 tracks): vx +0.93 and +1.03, vy −0.016 and −0.073 — inside the code's 0.625…1.094 and
   0…−0.121. Rising bugs: 17–20 entries at the bottom edge in 201 ticks (code: one per 10
   ticks → 20); vy median −1.31 (code: uniform over 64 steps from −2.311 to −0.343, median
   −1.33 [derived]); fastest −2.20 (code ≥ −2.311). Details and the disagreements: §2.19.g.

#### §2.19.b `Birds` (init `0x431110`, update `0x431140`) [V unless marked]

- **Init.** `0x412B50` re-creates the entity in a dynamic slot (`0x4129B0(e, 0)` copies
  record, x, y, plane `+0x5E`, depth `+0x60`, class `+0x62`, `+0x74`, and the placement link
  `+0x4`; then the original is removed, `0x412C50`) (`0x431115`). Then update := `0x431140`,
  `+0x62` := 3 (never despawned by the window, §2.13.f), x := −1000 (`0x43111D`–`0x431132`).
  No draw pointer → the default draw (`0x40C270(e, 1000, 0, 0)`).
- **Each tick, in order:**
  1. **Re-seed test** against the bird's own plane record (plane 12 in L1, whose x/y the
     `ScrollMap` draw sets to cam · 25 % and cam · 5 % + 24, §2.11.b): re-seed when
     x − plane.x > 420, x − plane.x < −100, or y − plane.y < −20 (`0x431147`–`0x431183`).
     Spawn x = −1000 makes the first tick re-seed.
  2. **Re-seed** (six `0x43AAD0` calls in this order):
     r1: clip `EINS` when r1 & 4, else `ZWEI` (`0x431189`–`0x43119F`); `+0x58` := 0
     (`0x4311A4`).
     r2: vx = 0.625 + (r2 & 15) · 0.03125 (`0xA000` + (r2 & 15) · `0x800`,
     `0x4311AE`–`0x4311BE`).
     r3: d = 20 + (r3 & 31) (`0x4311C1`–`0x4311CC`).
     r4: when r4 & 4, x = plane.x + 320 + d, `+0x58` |= `0x8` (mirrored), vx := −vx
     (`0x4311CF`–`0x43120B`); else x = plane.x − d (`0x43120D`–`0x431227`).
     r5: y = plane.y + 70 + (r5 & 63) (`0x43122A`–`0x43124F`).
     r6: vy = −(r6 & 31) · 256/65536 = 0 … −0.121 (`0x431251`–`0x43126B`).
     Only the integer words of x/y (`+0x46`, `+0x4A`) are written; the fraction words keep
     their old values (`0x43125C`, `0x431267`).
  3. **Animate** `0x4161B0` (`0x43126F`): `EINS` 8 poses at rate 70, `ZWEI` 8 poses at rate 73
     [M] → one flap cycle per 29.3 and 28.1 ticks [derived].
  4. **Move**: x += vx, y += vy in 16.16 (`0x431277`–`0x431298`).
- **Life of one bird [derived].** With the camera still it crosses 441–472 plane px (enter
  at −20…−51, leave past +420; or the mirror) at 0.625–1.094 px/tick, i.e. 403–755 ticks. It
  starts 90–153 px above the top re-seed line and rises at most 0.121 px/tick (at most 91 px
  in 755 ticks), so it almost always leaves by the side. Only two exist in L1, ever [V + M],
  each re-entering at once at a random side.
- **Draw [V].** Default draw: screen = (x − plane.x, y − plane.y) of the bird's own plane
  (`0x40C591`–`0x40C5B5`), culled outside [−200, 520] × [−200, 440] (`0x40C5BE`–`0x40C5ED`),
  depth = plane depth + `0x464B48[+0x60]` = 32 + 3 = 35 (`+0x60` = (`0x4000` >> 10) & 7 = 0)
  [V rule, M flags]. The birds' parallax factor is plane 12's: 25 % in x, 5 % in y (+24).
- **Sprites [M].** MEDIEVAL `ANIM` type_index 20 (8 frames, 12–16 × 5–10, `EINS`) and 21 (8
  frames, 8–12 × 4–7, `ZWEI`), palette field 7; under `HEAD` 0 slot 7 their mean opaque
  colour is about RGB (33, 41, 107) — dark blue. Keyframe offsets dx −6…−2, dy −8…−3.
- **Widescreen note [derived].** The 420/−100 window and the 20–51 px entry margin assume a
  320 px view. In a 431 px view centred on the same camera (55.5 px more on each side, §2.18.h
  item 3 uses the same shift), a bird would enter 4–36 px inside the visible area and could be
  seen to pop in. Neither bird track in the video starts at an entry (both are first seen
  mid-sky, one leaves through the right edge), so whether Lomax+ widens these windows is
  unknown (Q66).

#### §2.19.c `Beestjes` (init `0x4270A0`, update `0x427150`) [V unless marked]

- **Init** (no slot move; the placement entity itself): `+0x60` := 2 (depth index → 144 + 8 =
  152) (`0x4270A5`); update `0x427150`; then five `0x43AAD0` calls:
  r1: clip `EINS` when r1 & 1, else `DREI` (`0x4270B2`–`0x4270C8`).
  r2: vx = +0.125 when r2 & 1, else −0.125 (`0x4270D5`–`0x4270E0`).
  r3: life `+0x80` = 60 · (r3 & 7) + 240 = 240…660 ticks (`0x4270E7`–`0x4270FC`).
  r4: walk `+0x84` = 10 · (r4 & 31) + 30 = 30…340 (`0x427102`–`0x427110`).
  r5: pause `+0x88` = 10 · (r5 & 15) + 30 = 30…180 (`0x427116`–`0x427124`).
  r6: turn `+0x8C` = 20 · (r6 & 31) + 30 = 30…650 (`0x42712A`–`0x42713B`).
- **Each tick:**
  1. `+0x58` bit `0x8` (mirrored) := vx > 0 (`0x427157`–`0x427169`), so the sprites face left
     unmirrored [derived].
  2. **Flying** (`+0x80` < 0): animate, x += vx, y += vy, then vx += ax (`+0x90`)
     (`0x427176`–`0x4271AC`). Nothing else: no floor, no contact, no removal of its own.
  3. **On the ground:** `+0x80` −= 1 when > 0 (`0x4271B2`–`0x4271B5`). Take off (item 4) when
     it reaches 0 — **every `Beestje` flies off by itself 240–660 ticks after it spawns** —
     or when the floor follow `0x414450` fails — with vy = 0, as on the ground, that is when
     the floor probe `0x413B90(plane, x, y, 4)` returns no floor (20000) (`0x4271C4`,
     `0x414466`–`0x414497`; the 8 px test at `0x4144A0`–`0x4144AC` applies only when vy ≠ 0) —
     so a bug that walks off a ledge takes off; or when the hero's box touches it
     (`0x414390`, `0x4271D5`). Otherwise `0x414450` has set y to the floor.
     Walk: while `+0x84` > 0 it counts down and the bug animates and moves x += vx
     (`0x4271E5`–`0x427210`); at 0 the pause `+0x88` counts down with the pose frozen; when
     the pause reaches 0 both reload (r: walk 30…340, pause 30…180) (`0x427212`–`0x427249`).
     The turn timer `+0x8C` counts down every ground tick; at 0 vx := −vx and it reloads
     30…650 (`0x42724F`–`0x427282`).
  4. **Take-off** (`0x42728B`–`0x4272F6`): clip `ZWEI` if the current clip is `EINS`, else
     `VIER`; `+0x80` := −1; vy = (r & 31) · 512/65536 − 1.0 = **−1.0 … −0.758** (−1.5 …
     −1.258 while `0x46441C` ≠ 0, Q55); ax `+0x90` = ((r & 31) · 64 − 1024)/65536 =
     −0.0156 … +0.0146 px/tick².
- **Despawn and respawn [V rule, derived consequence].** Class `+0x62` = placement bits 8–9
  = 0 → released outside the plane-0 window with margin 80 × 80 (§2.13.f); the release clears
  the placement's spawned bit, so the bug walks again at its placement the next time the
  window spawn reaches it. After the level's opening (`0x59F1DC`) that happens only while the
  spot is outside the inner box [cam x − 40, cam x + 360] × [cam y − 30, cam y + 270], i.e. as
  the camera brings it back in from off-screen. A player who stands still sees each
  `Beestje` near him leave once and not come back.
- **Sprites [M].** MEDIEVAL `ANIM` type_index 61, 10 frames, palette field 8, mean opaque
  colour red (91–126, 15–38, 24–40). Clips: `EINS` (walk, big) 4 keyframes / 4 poses, rate
  46, 16 × 9; `ZWEI` (fly, big) 2 / 2, rate 76, 16 × 15 and 20 × 12; `DREI` (walk, small) 4 /
  4, rate 55, 12 × 5 … 8 × 6; `VIER` (fly, small) 2 / 2, rate 73, 12 × 10 and 12 × 8.

#### §2.19.d `Ufos` (spawner init `0x427300`, update `0x4273D0`; child update `0x4275F0`) [V unless marked]

- **Spawner init.** `0x412B50` (dynamic slot, as for `Birds`); update `0x4273D0`; `+0x58` |=
  `0x4` (not drawn) (`0x427320`–`0x427326`); interval `+0x80` = `+0x84` = p0 (the first
  parameter word, `[node+0x1A]`); vx₀ `+0x88` = p1 · 655; vy₀ `+0x8C` = p2 · 655
  (`(p << 6) + p`, · 2 + p, · 5 = 655 p; `0x427329`–`0x427361`) — §2.12.b said 650. While
  `0x46441C` ≠ 0 both are · 5/4 (`0x427367`–`0x427399`; Q55). Then it copies the record's clip
  list (L1 record 41: `EINS`, `ZWEI`, `DREI` [M]) to `+0xA8` and its count to `+0xA4`
  (`0x42739F`–`0x4273BD`). L1 p = (10, 0, −200) [M] → vx₀ = 0, vy₀ = −131,000/65,536 =
  −1.9989 [derived]. (The params tuple is 1-based in §2.12.b's prose — "every p1 ticks";
  it is the same first word.)
- **Spawner tick.** `+0x84` −= 1 when > 0; at 0 it reloads to the interval and spawns one
  child (`0x4273DE`–`0x427412`), so L1 spawns **one child every 10 ticks**, the first 10 ticks
  after the spawner appears. If `0x4129B0` finds no free dynamic slot (32 in the bank at
  `0x59F1F8`, ids `0x42`–`0x61`, then 29 in `0x59E768`, ids `0x21`–`0x3D` — 61 in all,
  `0x4129B3`–`0x412A5E`), the spawn is skipped silently (`0x427410`–`0x427412`).
- **A child** (`0x4129B0(spawner, 0)`: same record, plane and x/y as the spawner, `+0x58` :=
  0) gets update `0x4275F0`, `+0x62` := 0 (window class 0), and five `0x43AAD0` calls:
  r1: clip = list[(r1 & 255) mod count] (`0x42741F`–`0x427435`). The list is the record's
  in-memory clip chain in walk order (`0x4273A7`–`0x4273BA`); that this is the file order
  `EINS`, `ZWEI`, `DREI` is [H] (the loader's link order was not read). With that order: `EINS`
  86/256, `ZWEI` 85/256, `DREI` 85/256 [derived].
  r2: depth index `+0x60` = r2 & 3 → +3, +4, +8, +10 → 147, 148, 152, 154 in plane 0
  (`0x427443`–`0x42744C`).
  r3: vy = vy₀ + (r3 & 63) · 2048/65536 − 0.3125 (`0x427459`–`0x427471`); L1 −2.311 …
  −0.343 [derived]. vx = vx₀ (`0x427450`–`0x427456`).
  Then, when |vy₀| > |vx₀| (**from below**, L1's case, `0x427474`–`0x42748E`):
  r4: x = plane.x + (r4 & 255) · 4 / 3 − 10 (integer division; plane.x − 10 … + 330), y =
  plane.y + 240 + 10 (`0x464424` = 240 [M]) (`0x427494`–`0x4274EB`);
  r5: ay `+0x80` := 0; ax `+0x84` = ((r5 & 31) · 32 − 512)/65536 = −0.0078 … +0.0073
  px/tick², and `+0x58` |= `0x8` (mirrored) when ax < 0 (`0x4274ED`–`0x42751C`).
  Otherwise (**from a side**, not in L1): vx = |vx| + (r & 31) · 4096/65536 − 1.0; from the
  left at x = plane.x − 10 when vx₀ > 0, else vx negated and x = plane.x + 330; y = plane.y +
  (r & 255); ay = ((r & 31) · 64 + 256)/65536, ax = 0 (`0x427521`–`0x4275CD`).
- **Child tick** (`0x4275F0`): animate; vy −= ay; vx += ax; x += vx; y += vy (all 16.16). No
  contact test, no removal of its own: it lives until the class-0 window releases it
  (outside [cam x − 80, cam x + 400] × [cam y − 80, cam y + 320], §2.13.f).
- **Life of one L1 child [derived].** From y = cam y + 250 to the top release at cam y − 80
  takes 330/|vy| = 143…962 ticks (mean about 320 over the 64 vy steps); for |ax| ≥ 0.002 the
  sideways drift ½ · ax · t² passes 100 px within 320 ticks, so many leave by the side
  first. With one spawn per 10 ticks that is at most about 32 alive and about 24 on screen
  (240/|vy| visible ticks), below the 61-slot pool.
- **Where they appear [derived].** The spawner placement (260, 487), class 0, exists only
  while it is inside the class-0 window: cam x ∈ [−140, 340] and cam y ∈ [167, 567] (L1
  cam y ∈ [16, 400], §2.11.f). So the rising bugs belong to the first ~740 px of L1; past cam
  x 340 the spawner is released, its living children finish their flight, and it spawns again
  (after the opening, only from off-screen) when the camera returns.
- **Sprites [M].** MEDIEVAL `ANIM` type_index 62, 9 frames, palette field 8. `EINS` 4
  keyframes / 4 poses, rate 60, frames 16 × 13, 20 × 6, 16 × 14, 20 × 6 (a big flapping
  ladybug, red, mean ≈ (100–123, 10–14, 21–25)); `ZWEI` rate 55, 12 × 7 / 12 × 4 (mauve, mean
  ≈ (100–106, 52–54, 86–91)); `DREI` rate 56, 12 × 7 / 12 × 4 (small red). Keyframe offsets dx
  −12…−3, dy −8…−2.

#### §2.19.e Draw order in L1, back to front [V rule, derived values]

plane 13 tiles (16) → sky `Parallax` (19) → plane 12 tiles (32) → **`Birds` (35)** → plane
11 tiles (64) → plane 0 tiles (144) → `Ufos` children index 0/1 (147, 148) → hero (150) →
`Beestjes` and `Ufos` children index 2 (152) → `Ufos` children index 3 and plane 0's
`Parallax` (154). The order inside a bucket (several entities at one depth) was not read [H].

#### §2.19.f The random source `0x43AAD0` [V]

`0x43AAD0` fetches the per-thread CRT block (`0x43CE60`) and runs the MSVC `rand`
recurrence on its `+0x14` word: s := s · 214013 + 2531011 (the `lea`/`shl` chain at
`0x43AAD5`–`0x43AAEA` computes 214013 · s; `0x269EC3` = 2531011), return (s >> 16) & `0x7FFF`
(`0x43AAF6`–`0x43AAFB`). It has 220 call sites [M, `grep -c`], so the sequence a bird sees
depends on everything else that ran; where the seed is set was not traced [H]. A builder
should use the engine's own seeded RNG and keep only the ranges and the call order per
object (§2.19.h); the original's exact sequence cannot be reproduced without the whole game.

#### §2.19.g What the recording shows next to the code [M]

`video_C` (7.74 s, 255 frames, variable frame rate; tick = pts × 60). The plane-0 camera is
still from frame 141 to 255 (`camtrack.py` on the ground region: constant (−51, −131) screen
px [M]), so velocities there are world velocities. A grey text box covers part of the view
in those frames; blobs inside it were ignored. Masks: red (R ≥ 140, R ≥ 2G, R ≥ 1.6B),
mauve, and dark blue against light sky.

| Quantity | Video [M] | Code [V/derived] | Agree? |
|---|---|---|---|
| bird speed, 2 tracks | vx +0.929, +1.025; vy −0.016, −0.073 | 0.625…1.094; 0…−0.121 | yes |
| bird size (dark core) | 7.0 × 4.5, 6.6 × 4.6 game px | frames 8–16 × 4–10 | yes |
| bird colour | dark blue against the sky | (33, 41, 107) under slot 7 | yes |
| rising bugs entering at the bottom edge | 17–20 in 201 ticks (some may be one bug split by its wings) | 20 (one per 10 ticks) | yes |
| their vy | median −1.31; fastest −2.20; slowest well-tracked −0.44 | uniform −2.311…−0.343, median −1.33 | yes |
| their ax (long tracks) | −0.0074 … +0.0084, fit RMS ≈ 1 px | −0.0078 … +0.0073 | yes, within fit noise |
| start x of bottom entries | 21 … 387 game px from the view's left edge (a 366 px spread) | a 340 px band, plane.x − 10 … + 330 | **partly**: the spread is wider by 26 px; the bugs drift ½·ax·t² while still below the view, and the loader's view offset is unknown (Q66) |
| moving red blobs per frame | ≈ 15 (20 median minus ≈ 5 static ones: ground `Beestjes`, flowers) | ≤ ≈ 24 on screen | consistent (an upper bound) |
| ground ladybugs | red blobs on the platform, speed 0–0.06 | walk ±0.125 with pauses | consistent |
| a `Beestje` take-off | not isolated in this recording | vy −1.0…−0.758 | not measured |
| bugs behind / in front of the hero | not measured | index 0/1 behind, 2/3 in front | not measured |

Disagreements reported, not resolved: the start-x spread (above) and the widescreen entry
band (§2.19.b note); neither changes a rule.

#### §2.19.h Builder list (FL24 build card) with `[H]` fallbacks

Scope note: plan 47 AC4 lists "Birds not drawn" as [H]; this list adds `Ufos` children and
moving `Beestjes`. Whether all three go into the milestone is the maintainer's call; this
pass does not edit the plan.

1. **Entities and fields.** `Bird`: plane, x/y 16.16, vx/vy 16.16, clip (`EINS`/`ZWEI`),
   pose 8.8, mirrored. `UfoSpawner`: interval, countdown, vx₀/vy₀, clip list. `UfoBug`: plane,
   x/y, vx/vy, ax/ay (16.16), clip, depth index 0–3, mirrored. `Beestje`: x/y, vx, vy, ax,
   clip, timers life/walk/pause/turn, flying flag, mirrored.
2. **Creation.** `Birds` (flag `0x4000`) at level load, one bird per placement, first tick
   re-seeds. `Ufos` and `Beestjes` through the window spawn/despawn of §2.13.f with class 0
   (margin 80 × 80), re-arming on release. `UfoBug`s are not placements: release them by the
   class-0 window; cap the live count at 61 dynamic slots shared with other spawned children
   [H fallback: a per-spawner cap of 61].
3. **Per tick** (entity updates before the hero, §2.13.f): `Bird` per §2.19.b (test,
   re-seed, animate, move); `UfoSpawner` per §2.19.d (countdown, spawn); `UfoBug` (animate,
   vy −= ay, vx += ax, move); `Beestje` per §2.19.c (mirror, fly or ground: life, floor,
   touch, walk/pause, turn).
4. **Draw.** Default sprite draw in the entity's plane coordinates at the depth of §2.19.e;
   mirrored when the flag is set. Birds use plane 12's scroll (25 % / 5 % + 24). [H]: order
   inside a depth bucket = creation order.
5. **Widescreen [H fallback].** Keep the 320-px windows (bird re-seed 420/−100, entry 20–51;
   bug band −10…330) relative to the 320-px camera origin, i.e. as in the original, until Q66
   settles what Lomax+ does; an engine with a wider view may instead widen them by
   (view width − 320)/2 to avoid visible pop-in.
6. **RNG.** The engine's seeded RNG returning 15 bits (0…32767), called in the per-object
   order of §2.19.b–d; [H] that the order matters only for reproducing a recorded run.
7. **Constants (VA):**

   | Constant | Value | VA |
   |---|---|---|
   | bird re-seed window | x − plane.x > 420 or < −100; y − plane.y < −20 | `0x431168`, `0x43116F`, `0x431180` |
   | bird vx | 0.625 + (r & 15) · 0.03125 | `0x4311B3`–`0x4311B9` |
   | bird entry margin | 20 + (r & 31); right side + 320 | `0x4311C6`–`0x4311C9`, `0x4311F3` |
   | bird y | plane.y + 70 + (r & 63) | `0x431247`–`0x43124C` |
   | bird vy | −(r & 31) · 256 / 65536 | `0x431256`–`0x431265` |
   | bird clips / rates | `EINS` 70, `ZWEI` 73, 8 poses each [M] | `0x431192`, `0x431199` |
   | bird class | 3 (never despawned) | `0x431129` |
   | `Beestje` depth index | 2 (→ +8) | `0x4270A5` |
   | `Beestje` walk speed | ±0.125 | `0x4270D5`, `0x4270E0` |
   | `Beestje` life | 60 · (r & 7) + 240 | `0x4270EC`–`0x4270F9` |
   | `Beestje` walk / pause / turn | 10 (r & 31) + 30 / 10 (r & 15) + 30 / 20 (r & 31) + 30 | `0x427107`–`0x427138`, `0x42722C`–`0x427246`, `0x427275`–`0x42727F` |
   | `Beestje` take-off vy / ax | (r & 31) · 512 − 65536; (r & 31) · 64 − 1024 (16.16) | `0x4272D8`–`0x4272DE`, `0x4272EB`–`0x4272F1` |
   | `Beestje` floor probe | `0x413B90` range 4; no floor = 20000 | `0x414466`, `0x41448E` |
   | `Ufos` velocity scale | 655 per unit | `0x42733F`–`0x427347` |
   | `Ufos` child vy jitter | + (r & 63) · 2048 − 0x5000 | `0x42745E`–`0x42746C` |
   | `Ufos` child x / y (from below) | plane.x + (r & 255) · 4/3 − 10; plane.y + 240 + 10 | `0x4274A1`–`0x4274C6`, `0x4274E6`–`0x4274E8` |
   | `Ufos` child ax | (r & 31) · 32 − 512 (16.16) | `0x4274FC`–`0x427502` |
   | `Ufos` child depth index | r & 3 | `0x427448` |
   | dynamic slots | 32 + 29 = 61 | `0x4129E5`, `0x412A34` |
   | depth offsets | 3 4 8 10 12 14 6 2 [M] | `0x464B48` |
   | hero depth index | 6 → 150 | `0x40F90A` |
   | RNG | s · 214013 + 2531011; (s >> 16) & 0x7FFF | `0x43AAD5`–`0x43AAFB` |
8. **Known-answer tests** (feed the rand values directly):
   - (a) `Bird` re-seed, plane (100, 24), r = (4, 7, 10, 0, 33, 16), fraction words 0 →
     `EINS`, vx +0.84375, x 70, not mirrored, y 127, vy −0.0625; after the same tick's move
     x = 70.84375 (int 70), y = 126.9375 (int 126). With r4 = 4 instead: x 450, vx −0.84375,
     mirrored.
   - (b) `Bird` window, plane.x 100: x 520 stays, 521 re-seeds; x 0 stays, −1 re-seeds; with
     plane.y 24, y 4 stays, y 3 re-seeds.
   - (c) `UfoBug` from below, L1 spawner (vx₀ 0, vy₀ −131000/65536), plane (0, 336),
     r = (200, 6, 63, 255, 0) → list index 2 (200 mod 3; `DREI` under the [H] file order),
     depth 152, vy −22456/65536
     (−0.34265), x 330, y 586, ax −512/65536, mirrored. With r3 = 0: vy −151480/65536
     (−2.3114).
   - (d) `Beestje` take-off from `EINS`, r = (0, 16) → `ZWEI`, vy −1.0, ax 0; r = (31, 0) →
     vy −49664/65536 (−0.7578), ax −1024/65536.
   - (e) RNG: seed 1 → first outputs 41, 18467, 6334 (the MSVC sequence; a check of the
     recurrence, not of the original's seed).
   - (f) Real install (`realgame`, numbers only): L1 has 2 `Birds` (plane 12), 1 `Ufos` and
     19 `Beestjes` (plane 0); records 6/41/42 have 2/3/4 clips; `Birds` `EINS` 8 poses rate
     70; ANIM 20/21/61/62 have 8/8/10/9 frames.
9. **Fallbacks [H]:** order inside a depth bucket = creation order; the 61-slot cap
   per spawner; the original's seed and sequence not reproduced.

Implemented in `engine/critters.py` (FL29); its `[H]` choices are the `RULES_LINE` the slice report prints.

#### §2.19.i What stays open

Q66: what Lomax+ (or any widescreen build) does with the 320-px spawn and re-seed windows;
the order inside a depth bucket; who seeds `0x43AAD0`; a recording that isolates a
`Beestje` take-off and one that shows a bug passing behind the hero.

**Reproduce.** Scratch files under `/tmp/fl24/`, not committed; frames stay outside Git:

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl24/lomax.asm
awk '$1=="4270a0:"{p=1} $1=="427670:"{exit} p' /tmp/fl24/lomax.asm        # Beestjes + Ufos
awk '$1=="431110:"{p=1} $1=="4312a0:"{exit} p' /tmp/fl24/lomax.asm        # Birds
awk '$1=="4129b0:"{p=1} $1=="412b80:"{exit} p' /tmp/fl24/lomax.asm        # dynamic slots, clone
python3 -I bytes.py "$LOMAX_GAME_DIR/LOMAX.EXE" 4647b8 89 hex             # index 52/53/83 handlers
python3 -I bytes.py "$LOMAX_GAME_DIR/LOMAX.EXE" 464b48 8 s16              # 3 4 8 10 12 14 6 2
env PYTHONPATH=src python3 fl24_probe.py "$LOMAX_GAME_DIR"   # placements, clips, rates, sizes, colours
ffmpeg -i video_C.webm -vsync 0 fr/%04d.png; ffprobe -show_entries frame=pts_time video_C.webm
python3 camtrack.py fr 100 640 420 880 24 camC.csv           # camera still from frame 141
python3 track2.py                                            # bird and bug tracks, frames 141-255
```

### 2.20 How the hero enters a level: the `Start` trapdoor, the hold, the drop and the banner (2026-11-30, FL25)

Recovered for the maintainer's note on L1 ("Lomax spawns from the box, we also need to
have that") by a read-only objdump pass over `LOMAX.EXE` and two recordings of the
original. Grades as in §2.10. It extends §2.10.b/§2.10.c (which read the writes of the
entry branch but not what they look like) and corrects one rule there (§2.20.e).

**Reproduce.** Scratch scripts outside the repository, not committed; recordings outside
Git (`video_D_spawn_*.webm`: a level start; `video_C_*.webm`: §2.18/§2.19's recording,
which begins with a respawn, §2.20.e):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl25/lomax.asm
python3 -I bytes.py "$LOMAX_GAME_DIR/LOMAX.EXE" 4669b4 3 cstr   # record names used by the entry and the banner
env PYTHONPATH=src python3 clips.py "$LOMAX_GAME_DIR" MAIN Trapdoor Inserts   # clip poses/rates
python3 -I fall.py 367 480 4.0        # hero integrator (§2.9): 20 ticks
ffprobe -v error -select_streams v -show_entries frame=pts_time -of csv=p=0 VIDEO > pts.txt
python3 -I vidstat.py VIDEO pts.txt stat.csv   # per-frame ROI means (no frames are stored)
```

#### §2.20.a Verdict

- **The box is the `Start` placement itself [V].** The handler (name index 0, `0x42A780`)
  replaces the placement's record with `MAIN`'s **`Trapdoor`** (`0x42A780`–`0x42A791`,
  name at `0x4669B4`) and its shared init `0x42A820` takes the entry-point role when the
  placement flag bit `0x4000` is set (§2.10.b). There is no separate box object, spawner
  or `Generator` among L1's 52 placements: the trapdoor is drawn at the `Start`'s
  (89, 407). `Finish` uses the same init in its lift role (§2.10.b).
- **What the player sees on a fresh level start [V + M]:** the view fades in from black
  (64 ticks); nothing is at the `Start` for 120 ticks; then a puff and four star bursts
  (sound `0x2F`) and, 16 ticks later, the closed trapdoor (`EINS` pose 0), bobbing 3 px;
  at tick 240 the trapdoor opens and the hero, held invisibly inside it since tick 0,
  drops out from under it (sound `0x45`, vy +4.0); he lands about 20 ticks later (sound
  `0x1A`), the `LET'S GO!` banner appears and control starts. The trapdoor stays open
  (`ZWEI`, looping) for the rest of the level.
- **Control starts ≈ 260–261 ticks after the level's first frame [derived]; the
  recording gives 260–267 [M]** (§2.20.f). This settles §2.10.c's "240-tick hold [H]": the
  hold is 240 ticks of a frozen, invisible hero, plus the drop.
- **The drop does not replay on a respawn [V + M].** The first entry stores the `Start`'s
  x and floor as the respawn point (`0x42ABAB`, `0x42ABC1`), and a death's rebuild does not
  reset it (`0x40F716` → `0x40F737` skips `0x40EC40`). Every later life starts **standing
  on the floor under the open trapdoor**, with 60 ticks of locked input and then the banner
  (§2.20.e). `video_C` begins with exactly that.
- **Same family as the wizard [V]:** the puff and star bursts are `0x42B2D0(4)`, the
  routine the wizard's hat (`Lorock`, §2.18.c) calls when touched; both spawn `MAIN`
  `Trapdoor` `PUFF`/`STA1`/`STA2` children. The objects are different (`Start` vs
  `Lorock`).
- **The card's first reading is corrected:** the box does not hang at the top left from
  the start. It appears in its puff ≈ 2 s into the level. In a Lomax+ widescreen view the
  banner sits near the top centre, not at the upper right (§2.20.d).

#### §2.20.b The entry branch of the `Start` init (`0x42ABA0`–`0x42ACDF`) [V unless marked]

Fresh entry = role bit `0x4000` set, no `Exit` walk-in pending (`0x49C4B0` = 0) and no
respawn point yet (`0x46AB44` < 0, which `0x40EC40` sets at every level load, `0x40EC7A`).

| Write | Value | VA |
|---|---|---|
| respawn point x / y | `Start` x / floor probe `0x413B90(plane, x, y, 100)` (L1: (89, 480) [derived, §2.10.c]) | `0x42ABAB`, `0x42ABC1` |
| hero x, y (feet) | `Start` x, `Start` y − 40 (L1: (89, 367)) | `0x42AC10`, `0x42AC22`–`0x42AC3E` |
| hero state | `\|= 0x53` (airborne, straight kind, **frozen `0x10`**, `0x40`) | `0x42AC35`–`0x42AC56` |
| hero top clip `+0x7E` (`0x59F27E`) | `Start` y − 8 | `0x42AC43`–`0x42AC50` |
| trapdoor flags `+0x58` | `\|= 0x4` (not drawn, §2.12) | `0x42AC5C`–`0x42AC62` |
| trapdoor clip | `EINS` (`0x42AC46`, `0x42AC65`), pose 0 | `0x42AC65` |
| entry timer `+0x80` | 240 | `0x42AC6A` |
| camera left / top | respawn x − 160 / respawn y − 160 (`0x464420` = 160) | `0x42AC77`–`0x42AC9D` |
| contact timer `0x59E938` | −1 (no hurt contact; −1 counts up to 0 next tick, `0x4100EF`–`0x4100F9`) | `0x42ACA0` |
| `0x59F1DC` | 0 (set again 4 ticks into the fade, `0x40F5BD`–`0x40F5C6`; meaning [H]) | `0x42ACAA` |
| transition `0x52C5F4` | +64 if it was 0 (the level load at `0x417ECB` also writes +64) | `0x42ACB4`–`0x42ACBE` |
| bob counter `+0x88`, lock timer `+0x90`, bob base `+0x84` | 0, 60, `Start` y | `0x42ACC8`–`0x42ACDF` |

Common to every role (`0x42A827`–`0x42A84D`): update `0x42AD80`, despawn class `+0x62` = 3
(never released, §2.13.f), `+0x94` = 0 (not a lift), sprite depth index `+0x60` = 1, and
the HUD is created unless the demo flag is set (§2.12). The player build before it
(`0x40F856`–`0x40FB5D`) writes the hero's clip `STA1`, vx = vy = 0, state 0, facing +x and
`+0x7E` = `0xB1E0` (−20000, "no clip", `0x40F91A`) (§2.10.c).

**The top clip `+0x7E` [V cut, derived frame].** The actor blit compares each sprite's top
row with the entity's `+0x7E` and cuts the rows above it (`0x40C705`–`0x40C71A`: the excess
is subtracted from the height and added to the draw row, `0x40C7A5`); `+0x7C` is the matching
bottom line (`0x40C6F0`–`0x40C700`). The writer passes a world y (`Start` y − 8), so the
line is a world row. The hero's sprite (feet 367, top ≈ 326) lies wholly above 399, so
**the frozen hero is not drawn** [derived], and he appears row by row from under the box as
he falls. That is the "comes out of the box" look in `video_D` [M].

#### §2.20.c The update `0x42AD80` in the entry role, per tick [V unless marked]

The lift block (`0x42ADF2`–`0x42B0DC`) is skipped because `+0x94` = 0. In order:

1. **Lock window `+0x90`** (`0x42B0E6`–`0x42B148`). While it counts down from 60 and stays
   > 0: input lock `0x52C52C` := 1 and idle counter `0x46ABBC` := 0. When it reaches 0:
   := −1, lock := 1 for that tick, and **if** `+0x80` = −200 (a respawn, §2.20.e) sound
   `0x1A` and banner `0x427940(1)`. On a fresh entry `+0x80` is 180 then, so nothing more.
2. **Entry timer `+0x80`** (`0x42B152`–`0x42B1B7`). While > 0 it decrements by 1:
   - at **120**: `0x42B2D0(this, 4)`: four `Trapdoor` star bursts (`STA1`/`STA2`, 12
     particles each, own update `0x42B510` and draw `0x42B580`), then one `Trapdoor`
     `PUFF` (update `0x42FD20`, depth index 3) and sound `0x2F` (`0x42B2D0`–`0x42B321`);
   - at **104**: clears `+0x58` bit `0x4`, so the trapdoor is drawn from now on (closed,
     `EINS` pose 0, not advanced while `+0x80` > 0);
   - at **0** (the 240th update): hero state `&= ~0x10` (thawed), hero **vy := +4.0**
     (`0x40000`), `+0x80` := −100, sound `0x45` (`0x42B18B`–`0x42B1AF`).
   While `+0x80` < 0, the trapdoor's clip advances every tick (`0x4161B0`, `0x42B1B9`).
   When `EINS` ends (8 poses at rate 64 = **32 ticks** [M rate, derived]) it switches to
   `ZWEI` (28 poses, rate 72, a ≈ 100-tick loop [M, derived]) and the hero's top clip is
   switched off (`+0x7E` := `0xB1E0`) (`0x42B1C4`–`0x42B1E1`).
3. **Landing** (`0x42B1ED`–`0x42B247`). When `+0x80` = −100 and the hero is not airborne:
   `+0x80` := −200, state `&= ~0x40` (and `&= ~0x20` in a world of type 7), sound `0x1A`,
   banner `0x427940(1)`.
4. **Hold** (`0x42B24A`–`0x42B279`). While `+0x80` > −200: lock `0x52C52C` := 1, the hero's
   top clip follows the trapdoor (`+0x7E` := trapdoor y − 8 unless already `0xB1E0`), and
   `0x59E938` := −1.
5. **Bob** (`0x42B283`–`0x42B2B9`), every tick: `c` = `+0x88` + 1; `t = c & 63`,
   folded to `63 − t` when ≥ 32; trapdoor y = `+0x84` + ⌊t / 8⌋ − 4. So the box rests at
   `Start` y − 4 … y − 1, a triangle with a 64-tick period [derived]; the hero does not bob.

**Input lock [V].** The per-tick routine `0x40EE50` (called from the main loop, `0x404C6F`)
writes `0x52C52C` := 1 and then 0 unless `0x59F174` is set (`0x40EEAA`–`0x40EEC2`); the
hero update clears the input words while it is set or while state has `0x10`
(`0x40FBE3`–`0x40FBF8`). So the lock is re-derived every tick, and the entry keeps it set
from the init until the landing tick. Whether the first free tick is the landing tick or
the one after depends on the order of the hero and entity updates inside a tick, which was
not traced [H]; the same holds for the contact immunity (`0x59E938` −1 → 0). **Settled by S0-01
(§2.38.a, §2.38.d):** the entity phase (`0x40EE50`, which also recomputes the lock) runs before the
hero update in every tick, so the `Start` clears its hold in the tick *after* the hero's landing
update and the first free input is that tick's hero update; the contact immunity is the same.

**Camera [V init, M motion].** Only the init writes the camera (left = x − 160, top = floor
y − 160); the per-tick camera code (§2.11.f) then runs as usual on the frozen hero. In
`video_D` the view does not move from the end of the fade to the landing (the picture mean
is constant within 0.3 grey levels from 2.85 s to 5.81 s) [M].

**Draw order [V writes, derived depths].** Trapdoor: `+0x60` = 1 → plane 0 depth 144 + 4 =
148, **behind the hero (150)** (§2.19.e). `PUFF`: index 3 → 154, in front. Star bursts:
index 8 when the creator's draw is `0x419150`, else 3 (`0x42B384`–`0x42B391`), i.e. 136 or
154; which applies to the `Start` was not read [H].

#### §2.20.d The `LET'S GO!` banner (`0x427940(1)`) and the fade [V unless marked]

- **Banner entity.** `0x412800(0, "Inserts")` makes an entity from `MAIN`'s `Inserts`
  record (`0x427943`–`0x427956`); kind 1 (jump table `0x427C2C`) sets clip **`ZWEI`**
  (`0x427A29`), update `0x427C50`, lifetime `+0x88` = **120 ticks** (`0x427A3B`). Common
  setup: screen-space anchor x = 160, y = view height / 3 = **80** (`0x4279C8`–`0x4279D7`),
  draw `0x427DD0` (`0x42799E`), depth index −1, `+0x58 |= 0x40`, class 3
  (`0x427C03`–`0x427C1D`). The banner is not shown in worlds of type ≥ 6 or while
  `0x46462C` and `0x464628` are both set (`0x427964`–`0x427996`) [V; meaning H].
- **Its motion (`0x427C50`).** Lifetime −1 per tick; at 0 the entity is removed (kind 1 has
  `+0xCC` = 0). The draw passes `+0x80` and `+0x84` to the actor blit `0x40C270`:
  `+0x80` = 2 · (5 · |c − 15| + 500) with c cycling 0…30 → **1000…1150**, a 31-tick
  pulse; `+0x84` = `+0xA8` / 10, where `+0xA8` integrates a velocity that is stepped by ±1
  towards ±10 and flips at ±100 (`0x427C92`–`0x427CF4`). Reading `+0x80` as a scale in
  1/1000 and `+0x84` as a rotation is [H] (the game-over banner, kind 2, drives `+0x84`
  modulo 1023, `0x427D58`–`0x427D6C`). The draw skips while `0x52C5F8` or `0x59F174` is set
  (`0x427DDB`–`0x427DEB`).
- **Measured [M].** `video_D`: the banner's first frame is the one after the landing
  (6.188 s). `video_C`: visible from 0.527 s to between 2.45 s and 2.50 s (frames checked
  by eye), i.e. 116–119 ticks against 120. Its centre lies at ≈ (216, 74) game px of the
  Lomax+ view (≈ 433 px wide), i.e. (160, 74) after removing the loader's (433 − 320) / 2
  offset: the code's (160, 80) within the measurement error [M + derived].
- **The fade `0x52C5F4` [V counter, H look].** +64 at a level start; −1 per tick
  (`0x40F5AA`–`0x40F5B7`); at 60 it calls `0x438460` with a volume argument (music start [H], `0x40F5BD`–`0x40F5F9`). The sound
  volume is scaled by (64 − t)/64 (`0x40D77D`–`0x40D7A3`). The picture: `0x4055C0` builds a
  32 × 32 mask in which each pixel is kept with probability (64 − t)/64 (`rand & 63` <
  64 − t, `0x405657`–`0x4056E7`, 8- and 16-bit paths) and blits it over the 320 × 240 view
  with a colour key (`0x1008000`), i.e. a **random dissolve from black** [V arithmetic;
  which mask value is the key is H]. `video_D`, recorded under Lomax+, shows instead a
  **smooth, uniform** brightening: picture mean 0.1 → 122 from 1.736 s to ≈ 2.85 s,
  linear, with no visible speckle in a full-resolution crop [M]. Both give 64 ticks within
  a frame or two; the look differs (the loader may replace the presentation path [H]).

#### §2.20.e Respawn, walk-in, and what the trapdoor does afterwards [V unless marked]

- **After a lost life.** A death's rebuild `0x40F670` jumps over the rescan when no `Exit`
  was reached (`0x40F70F`–`0x40F716` → `0x40F737`), so `0x46AB44`/`0x46AB48` keep the last
  respawn point: a touched `Revive`, **or the `Start`'s own (x, floor) stored by the first
  entry**. The init then takes the respawn branch (`0x42AAB9`–`0x42AB9F`): hero at that
  point with the build's state 0 (standing, moving jump kind), trapdoor clip `ZWEI` (open),
  `+0x7E` off, `+0x80` = −200, `+0x90` = **60**, camera as on entry, transition +64. So the
  player sees the fade, the open trapdoor and the hero standing on the floor, input locked
  for **60 ticks**, then sound `0x1A` and the banner (§2.20.c step 1). **This corrects
  §2.10.b**, which said the entry sequence runs again from the `Start` when no `Revive` was
  touched; it runs once per level load. The trapdoor is hidden on a respawn only when the
  node's bit 0 is set, which only the `Exit` walk-in sets (`0x42AB54`–`0x42AB5D`).
- **`video_C` is such a respawn [M].** It starts mid-fade (picture mean 53 → plateau 119.7
  at 0.59 s, the same 113 grey/s slope as `video_D`'s fade, so the fade began ≈ 0.47 s
  before the first frame), with the hero standing under the open trapdoor; the banner
  appears at 0.51 ± 0.02 s, i.e. 0.98 s ≈ 59 ticks after the fade's start, against the
  code's 60.
- **After an `Exit` (the next sub-level).** Branch `0x42A95F`–`0x42AAB8`: hero at x = −100
  on the floor under the `Start`, trapdoor **hidden** (`+0x58 |= 4`, node bit 0 set), `+0x80`
  = −200, `+0x90` = 10, `0x59F174` := 1 (input locked by `0x40EE50` until the hero's x
  reaches the `Start`'s, `0x42ADB5`–`0x42ADD9`). The banner is raised after 10 ticks but its
  draw is skipped while `0x59F174` is set, so a walk-in longer than 130 ticks (10 + the banner's
  120) shows no banner [derived; this line said 120 before S0-01, §2.38.c, which also gives the
  walk-in lengths 78 and 63 ticks for sections 0.1 and 0.2 and the rest of the branch]. L1 is entered fresh, so this branch is outside the L1 build.
- **The trapdoor afterwards.** It is never removed (class 3, no removal call in the entry
  role) and keeps looping `ZWEI` and bobbing for the whole level [V]; `video_C` shows it at
  the top left throughout [M].

#### §2.20.f The recordings next to the code [M unless marked]

Tick = 60 × pts; `video_D` decodes to 229 frames over 7.08 s (≈ 32 distinct frames/s), so
each event is bounded by the last frame before it and the first frame after it. Region
means from `vidstat.py` (a box region around the trapdoor, a region under it, the banner
region); frames confirmed by eye.

| Event (`video_D`) | Last frame before / first after | Interval from fade start [M] | Code [V / derived] |
|---|---|---|---|
| fade starts (first frame brighter than black) | 1.736 / 1.820 s | 0 | tick 0 (= the init) |
| fade ends (plateau) | ≈ 2.82 / 2.854 s | 60–67 ticks | 64 |
| puff and star bursts at the `Start` | 3.750 / 3.785 s | 116–123 ticks | 120 |
| trapdoor opens, hero starts to drop | 5.813 / 5.848 s | 240–247 ticks | 240 |
| hero lands, banner appears (= first control) | 6.160 / 6.188 s | 260–267 ticks | 240 + 20 = 260 (+0…1, §2.20.c) |
| puff → drop | | 122–126 ticks | 120 |
| drop → landing | | 19–22 ticks | 20 (`fall.py 367 480 4.0`) |

Disagreement reported, not resolved: puff → drop is 2–6 ticks longer in the video than in
the code; a variable-frame-rate capture under Wine is the likely cause [H]. The look of the
fade differs (§2.20.d). Nothing else disagrees.

#### §2.20.g Builder list (FL25 build card) with `[H]` fallbacks

Engine scope: a fresh L1 start and a respawn. No engine code is in this card.

1. **Fields.** `EntryState` on the game state: `timer` (240 → 0, then −100, −200), `lock`
   (60 → 0 → −1), `bob` (0…), `box_visible` (False until `timer` reaches 104), `box_clip`
   (`EINS`/`ZWEI`) and its 8.8 pose, `hero_clip_top` (world y or None),
   `respawn_point` (None until the first entry; a touched `Revive` overwrites it), and a
   `Banner` (`ttl` 120, pulse counter `c`, wobble `a8`/`ac`/`b0`). Put all of them in
   `Snapshot`/`restore` (with defaults so older snapshots load) and in the `solve` dedupe
   key while `timer` > −200.
2. **Init, fresh** (`respawn_point` is None): §2.20.b's table. Hero feet (sx, sy − 40),
   state airborne + straight kind (already FL8), **frozen**: vx = vy = 0 every tick, no
   gravity, no input. `respawn_point` := (sx, floor under (sx, sy) within 100 px).
3. **Per tick**, §2.20.c steps 1–5 in that order, then the hero update. Constants: 240,
   120 (effect), 104 (visible), 60 (lock), vy +4.0 (`0x42B196`), −100/−200 phases, bob
   ⌊t/8⌋ − 4 with a 64-tick triangle, `EINS` 32 ticks then `ZWEI` at rate 72.
4. **Draw.** Trapdoor at depth 148 (behind the hero) at (sx, bob y); hero rows above
   `hero_clip_top` cut; `PUFF` at 154; star bursts: [H] fallback, draw the `PUFF` only.
   Banner in screen space, centred at (160, 80) of the 320 × 240 view (shift by the view's
   extra width / 2 in a widescreen view, as §2.18's text box), scale pulse and wobble [H]
   fallback: draw it unscaled for 120 ticks.
5. **Fade.** A 64-tick fade from black at every (re)start; a uniform fade is acceptable
   ([H] fallback; the original's 8/16-bit path is a random dissolve, §2.20.d).
6. **Respawn.** Hero standing at `respawn_point`, state 0, box `ZWEI` visible, lock 60
   ticks, then the banner; no drop. Replaces FL11's "respawn at the `Start`" rule where it
   placed the hero at (sx, sy − 40).
7. **Sounds.** `0x2F` at the puff, `0x45` at the release, `0x1A` at the landing (and at
   the end of a respawn's lock).
8. **`solve` / `slice --input` [derived].** The witnesses assume control from tick 0
   with the hero dropping from (89, 367) at vy 0 (27 ticks to the floor). With the entry
   the first effective input is at tick ≈ 260, standing at (89, 480). A witness replays
   unchanged if the builder adds `--skip-entry` (start in the post-landing state, keeping
   today's tick numbering) or if every old witness is prefixed with 260 − 27 = **233 idle
   ticks** (the old witness's first 27 ticks are its own fall, which needs no input).
   Without either, every recorded input before the landing is discarded and the route
   desynchronises. Witness lengths and `level complete at tick N` grow by 233 (fresh start)
   and by 60 per respawn. Pick one and state it in the build card.
**Built (FL30, `engine/entry.py`).** `GameState.entry` (`None` = legacy, no entry) and the
`Snapshot`/`solve`-key fields of item 1; `new_game_state(entry=True)` is the §2.20.b init;
`step_entry` runs steps 1–5 before the hero update; the Start's `respawn_point` (probe 100 px)
is used for every respawn without a touched `Revive`. `slice` and `play` run the entry by
default; `--skip-entry` (and `solve`'s default) fast-forwards it so tick 0 is the first
controlled tick (`entry.skipped_ticks` = the measured control tick, ≈ 260 on a 20-tick fall).
Witness files are `{"mode": "skip-entry" | "entry", "ticks": [...]}` (a bare list = legacy
skip-entry); `slice --input` without `--skip-entry` prefixes a legacy list with 233 idle ticks
(item 8) and a `skip-entry` object with the measured control tick (tick-exact); each life
lost adds 60 locked ticks inside the sim. **[V]-implemented:** the table of §2.20.b, timer
240 → 0 → −100 → −200, lock 60, puff at 120, trapdoor from 104, release vy +4.0, `EINS`
32 ticks then `ZWEI` (rate 72), landing → banner (120 ticks, the pulse and wobble counters),
top-clip line cut in the blit (world y, follows the bob), box behind the hero and the puff in
front, contact off until the landing, respawn standing under the open trapdoor with a 60-tick
lock. **[H] choices:** a uniform 64-tick fade as a brightness multiplier on the finished
frame (the original is a random dissolve); the banner drawn unscaled and unrotated (the
counters `c`/`a8`/`ac`/`b0` are computed and in the snapshot; the wobble's integration is
a reading of `0x427C92`–`0x427CF4`); the `PUFF` alone at (sx, Start y) with no star bursts
(fallback 24 ticks without a clip); control begins on the tick **after** the landing
tick (the hero/entity order inside a tick was untraced when this was written; S0-01 read it and it
is the original's order, §2.38.d); the input is
ignored, never buffered, while locked; the camera starts at the respawn y − 160 and is held
still while the hero is frozen (the recording shows no motion; the per-tick camera rule
would ease toward the hero, which stays unreconciled [H]) and follows him from the release;
sounds are only an event log `(tick, id)` (`0x2F`, `0x45`, `0x1A`), no audio; the banner
clip is `Inserts` `ZWEI` read from the user's `MAIN.WLD` at run time (nothing stored).
**Measured on the real L1 (FL30) [M]:** the engine's floor probe under the `Start` returns
y = 496 (§2.10.c item 7), not the 480 of the synthetic level, so the drop is 129 px and
`slice` prints `entry: control at tick 263` (inside the video's 260–267, §2.20.f); a respawn
without a `Revive` stands at (89, 496). `--skip-entry` runs 264 ticks (the next multiple of
12) so the spawn schedules keep their phase; the same witness then gives the same
`life lost at tick` with and without the flag (the latter 264 later).
9. **Known answers (tests, synthetic level with Start (89, 407), floor 480):** hero
   invisible and frozen at (89, 367) for ticks 0–239; `box_visible` false at tick 135,
   true at 136; effect spawned at tick 120; vy = +4.0 on tick 240; landing on tick 259/260
   (20 integrator ticks); banner alive for exactly 120 ticks from the landing; input held
   from tick 0 has no effect before the landing; after a death with no `Revive`, the hero
   stands at (89, 480) with `ZWEI` and the banner appears 60 ticks after the rebuild.

#### §2.20.h What stays open

[H]: ~~the update order inside a tick~~ (read by S0-01, §2.38.a: entity phase, then hero update); the
look of the fade (dissolve vs the recording's uniform dim) and the mask's key colour; the
banner's scale and rotation units; the star-burst depth for the `Start`; `0x59F1DC`'s
meaning; the meaning of state `0x40` and of world type 7's `0x20` clear; the puff → drop
2–6-tick excess in the recording (Q67).

### 2.21 Sound effects: the request routine, the id → `SFX/*.WAV` table, the mixer and the event map (2026-11-30, FL31)

The engine plays no sound (FL30 records the entry's sounds as `(tick, id)` events only). This
section reads the effect path of `LOMAX.EXE` from the request down to the mixer voice, maps every
sound id to its file, and lists, for each event the engine already models, the call site and
the trigger. It adds sound call sites to handlers documented in earlier sections and does not
re-read those handlers. File names and ids only: no sample data, waveform or hash is in this
repository. Grades: [V] read from the code, [M] measured on the user's install (headers and
names only), [derived] arithmetic, [H] hypothesis.

Reproduce (read-only): `objdump -d -M intel --start-address=0x401000 LOMAX.EXE > lomax.asm`;
the table is 99 records of `0x14` bytes at VA `0x461D08` (file offset = VA − `0x461000` +
`0x5FA00`, section `.data`); the call sites are every `call 0x40D5F0` / `call 0x40D570` with
the two or three `push`es before them (a block entered by a jump into the `push` run, such as
`push 4 / jmp 0x42C924`, has to be followed by hand; four of them are listed below).

#### §2.21.a The sound table at `0x461D08` [V]

Record layout (reader: the loader `0x403B40` and the request `0x40D5F0`):

| Offset | Width | Meaning | Evidence |
|---|---|---|---|
| `+0x00` | `i32` | **sample handle** after loading; before loading `−1` = "load the file named at `+0x04`", `n ≥ 0` = "alias: copy the handle of record `n`" | loader `0x403BAE`–`0x403C0E` |
| `+0x04` | `u32` | pointer to the file stem (`"JUMPX"`), or 0 for an alias | `0x403BB5`; unloader `0x403EDC` frees only records with a name |
| `+0x08` | `i16` | volume, 0–255 (200 for most) | `0x40D621` |
| `+0x0A` | `i16` | playback rate in 1/256 of the file's rate (256 = as recorded; clamped 16–1024 by `0x438560`/`0x4385F0`) | `0x40D7D5`, `0x40D7F8`; `0x43858A`–`0x4385A1`; the mixer takes its no-resample path only when the voice rate is `0x100` (`0x435DF5`) |
| `+0x0C` | `u16` | **loop flag**: non-zero → started as a looped voice whose channel the caller keeps | `0x40D7CB`–`0x40D7E8` |
| `+0x0E` | `u16` | retrigger lock counter (run time; 0 in the file) | `0x40D58F`–`0x40D5BA`, `0x40EFF1`–`0x40F01A` |
| `+0x10` | `u32` | unused by every reader found (0 in all 99) | [V by scan] |

The 99 records (`vol/rate`; an alias names its target and keeps its **own** volume and rate, so
`0x4A` is `POTBNCE2` played 17 % faster) [V, read from the file with `tbl2.py`]:

| ids | entry (file or → alias target) volume/rate |
|---|---|
| `0x00`–`0x05` | `0x00` BOUNCE1 200/256 · `0x01` BOUNCE2 200/256 · `0x02` BOUNCE3 200/256 · `0x03` 1UP 200/256 · `0x04` COINBNCE 200/256 · `0x05` COINS 200/256 |
| `0x06`–`0x0B` | `0x06` DIG01 200/230 · `0x07` DIZZY 200/256 · `0x08` DROWN 200/256 · `0x09` DUCK1 200/256 · `0x0A` EXPLOS1 200/180 · `0x0B` EXPLOS2 200/150 |
| `0x0C`–`0x11` | `0x0C` FALL1 80/256 · `0x0D` FALL2 80/256 · `0x0E` GRAB1 200/256 · `0x0F` → `0x00` BOUNCE1 200/256 · `0x10` GRSTEP02 200/256 · `0x11` HELMHIT1 100/220 |
| `0x12`–`0x17` | `0x12` HELMRETN 200/128 · `0x13` HELMSPN2 60/200 **loop** · `0x14` FANFARE 200/256 · `0x15` HELP2 200/256 · `0x16` HUP 200/256 · `0x17` ICONIN 200/256 |
| `0x18`–`0x1D` | `0x18` ICONOUT 200/256 · `0x19` JUMPX 150/256 · `0x1A` LETSGO 200/256 · `0x1B` LOROKZIP 200/300 · `0x1C` POTBREAK 200/256 · `0x1D` MTLBNCE1 200/300 |
| `0x1E`–`0x23` | `0x1E` MTLBNCE2 200/256 · `0x1F` MTLBNCE3 200/256 · `0x20` OHNO 200/256 · `0x21` OK 200/256 · `0x22` OUCH 200/256 · `0x23` → `0x00` BOUNCE1 200/256 |
| `0x24`–`0x29` | `0x24` → `0x00` BOUNCE1 200/256 · `0x25` PUSH 200/256 · `0x26` ROCKHITX 200/256 · `0x27` ROPECLIM 200/256 · `0x28` → `0x00` BOUNCE1 200/256 · `0x29` SNDSTEP1 200/256 |
| `0x2A`–`0x2F` | `0x2A` SNDSTEP2 100/300 · `0x2B` SPIN02 120/200 · `0x2C` SPLASH3 200/256 · `0x2D` STRETCH1 200/320 · `0x2E` STRETCH2 200/320 · `0x2F` TDOREXPL 200/256 |
| `0x30`–`0x35` | `0x30` THROW1 200/256 · `0x31` THROW2 200/360 · `0x32` THROW4 200/256 · `0x33` TUMBLE 200/256 · `0x34` SKID 50/256 · `0x35` WOOAAH 200/256 |
| `0x36`–`0x3B` | `0x36` WOODBNC1 200/180 · `0x37` WOODSTP1 200/220 · `0x38` WOODSTP2 200/256 · `0x39` YIPPEE 200/256 · `0x3A` ZAP1 200/256 · `0x3B` ZAP2 200/256 |
| `0x3C`–`0x41` | `0x3C` ZOOM1 200/360 · `0x3D` ZOMBIE1 200/256 · `0x3E` POTBNCE2 200/256 · `0x3F` POTBNCE1 200/256 · `0x40` PICKUP4 200/256 · `0x41` ICONSLCT 200/256 |
| `0x42`–`0x47` | `0x42` HELILOOP 140/256 **loop** · `0x43` DIEXPLOS 200/256 · `0x44` BOMBWHIS 200/256 · `0x45` TDOROPEN 200/256 · `0x46` TREECRK1 200/256 · `0x47` → `0x46` TREECRK1 200/180 |
| `0x48`–`0x4D` | `0x48` → `0x35` WOOAAH 60/256 · `0x49` → `0x39` YIPPEE 60/256 · `0x4A` → `0x3E` POTBNCE2 200/300 · `0x4B` → `0x0B` EXPLOS2 255/80 · `0x4C` → `0x0A` EXPLOS1 100/276 · `0x4D` → `0x0A` EXPLOS1 100/180 |
| `0x4E`–`0x53` | `0x4E` → `0x35` WOOAAH 100/280 · `0x4F` → `0x01` BOUNCE2 200/280 · `0x50` → `0x06` DIG01 200/100 · `0x51` → `0x3F` POTBNCE1 100/180 · `0x52` → `0x1D` MTLBNCE1 200/220 · `0x53` → `0x46` TREECRK1 200/280 |
| `0x54`–`0x59` | `0x54` → `0x46` TREECRK1 200/400 · `0x55` → `0x31` THROW2 200/300 · `0x56` → `0x1C` POTBREAK 200/400 · `0x57` → `0x11` HELMHIT1 200/300 · `0x58` → `0x0B` EXPLOS2 180/80 · `0x59` → `0x01` BOUNCE2 200/310 |
| `0x5A`–`0x5F` | `0x5A` → `0x0A` EXPLOS1 200/320 · `0x5B` → `0x27` ROPECLIM 200/256 · `0x5C` → `0x1D` MTLBNCE1 200/380 · `0x5D` → `0x46` TREECRK1 200/144 · `0x5E` → `0x31` THROW2 200/320 · `0x5F` → `0x44` BOMBWHIS 200/170 |
| `0x60`–`0x62` | `0x60` → `0x22` OUCH 200/200 · `0x61` → `0x26` ROCKHITX 255/256 · `0x62` → `0x1E` MTLBNCE2 200/132 |

- **Names [M]:** the 67 named records are exactly the 67 files of the user's `SFX` folder
  (set comparison, case-insensitive: nothing only in the table, nothing only in the folder).
- **Record count [V]:** 99 = (`0x4624C4` − `0x461D08`) / `0x14`; both loops stop at
  `0x4624C4` (`0x403C13`, `0x403EEF`). The jingle table follows at `0x4624C8` (§2.21.f).
- **Records `0x0F`, `0x23`, `0x24`, `0x28`** have no name and `+0x00` = 0, so the loader makes
  them aliases of record 0 (`BOUNCE1`) [V]; no call site requests them [V by scan].

#### §2.21.b Loading: all at start-up, from `SFX\%s.WAV` [V]

- `0x403B40` is called once at start-up (`0x40362A`). It opens the mixer at 22,050 Hz
  (`0x437F80(…, 2, 0x5622)`, `0x403B4C`), sets the mixed-voice limit (§2.21.d), then for each of
  the 99 records in order: a `−1` record formats `SFX\%s.WAV` (format string at `0x46278C`) with
  its stem, reads the whole file (`0x4169A0`; `0x416A70(100000)` only advances the loading bar —
  it is not a size cap, and no file is above 100,000 bytes [M]), and creates a sample with
  `0x4382D0(buffer, 0, 0)` → handle at `+0x00`; an alias record copies `table[n].+0x00`
  (`0x403C04`–`0x403C0E`). Aliases point at lower records, so their targets are already loaded.
- **Accepted format [V]:** `0x4382D0` reads fixed header offsets — `"WAVE"` at `+0x08`,
  channels (`+0x16`) = 1, sample rate (`+0x18`) = 22,050, bits (`+0x22`) = 16 — and returns
  −3/−4 otherwise (`0x4382F8`–`0x438333`). A failed file leaves the handle negative, and the
  request routine then returns −1 for that id for the whole session: **silently missing, not an
  error**. All 67 files pass: RIFF/WAVE, `fmt ` at 12, `data` at 36, mono, 22,050 Hz, 16-bit [M,
  header fields only; §3].
- Nothing is loaded on demand; the samples are freed on exit (`0x403ED0`–`0x403EF5`, records with
  a name only).

#### §2.21.c The request: `0x40D5F0(entity, id)` and `0x40D570(entity, id, lock)` [V]

`0x40D5F0(entity, id)` → `−1` (not played), `0` (one-shot started or dropped by the mixer), or
the channel of a looped voice.

1. **Gates**: audio initialised `0x461C78`, the `UseEffects` option `0x461CEC` (the settings
   dialog's checkbox, `0x40192E`–`0x40193D`; registry value `UseEffects` under `System`,
   `0x402F83`–`0x402F9A`), a level running `0x59F1DC`, and a loaded handle (`+0x00` ≥ 0)
   (`0x40D5F3`–`0x40D64B`). `v` := the record's volume, pan `p` := 15 (centre).
2. **`entity` = −1** (`0xFFFFFFFF`): no positioning — skip to step 5. **`entity` = 0** means the
   hero (`0x59F200`) (`0x40D65A`–`0x40D671`).
3. **Plane depth**: `P` = plane record `0x49B880` + `0x9C` · `entity.+0x5E`; its depth `+0x38`
   (§2.11.a) must be in **77–176** (`0x4D`–`0xB0`), else return −1 (`0x40D676`–`0x40D6A6`).
   So an object on a back plane is silent: in L1 the planes 11/12/13 have depths 64/32/16
   [derived from §2.11.a], only plane 0 (144) is heard.
4. **Distance and pan** (all integer, truncating):
   - `dx` = |x − P.scroll_x − 160| >> 3. If `dx` > 12: `k` = min(dx − 12, 15),
     `v` := v · (15 − k) / 15, and `p` := 15 + k when the hero's x (`0x59F23C`) is left of the
     entity, else 15 − k (`0x40D6AC`–`0x40D705`). So the volume falls off from 104 px right or
     left of the **screen centre** (dx = 13) to silence at 216 px (dx = 27), while the pan **side** is taken from
     the hero's x [V; derived px].
   - depth: `v` := v · min(depth, 144) / 144 (`0x40D70C`–`0x40D724`).
   - `dy` = |y − P.scroll_y − `0x464424`/2| >> 3 (`0x464424` = 240 [M, §2.10]). If `dy` > 12:
     `k` = min(dy − 12, 10), `v` := v · (10 − k) / 10 (`0x40D72C`–`0x40D76E`): from 104 px
     above or below the centre to silence at 176 px [derived]. No vertical pan.
5. **id `0x20` (`OHNO`)** gets its table volume back after step 4 (`0x40D770`–`0x40D779`): it is
   never attenuated by distance or depth (it keeps its pan).
6. **Screen transition**: with the transition counter `c` = `0x52C5F4` (§2.10, +64 at a level start
   counting down, −64 at an end counting up), `v` := v · (64 − c) / 64 for c > 0 and
   v · |c| / 64 for c < 0 (`0x40D77D`–`0x40D7A6`), so effects fade with the picture.
7. **Master volume**: `v` := v · `0x464578` / 100 (`Effects-Volume`, 0–100, from the dialog's
   slider as 100 − position, `0x4019A6`–`0x4019C3`; registry `0x402F9F`–`0x402FB6`). **v < 10
   → return −1** (`0x40D7A8`–`0x40D7CA`).
8. **Start**: loop flag 0 → `0x438560(handle, v, p, 15, rate, 0)`, return 0; loop flag ≠ 0 →
   `0x4385F0(handle, v, p, 15, rate, 9)` and return its channel (`0x40D7CB`–`0x40D81C`). The
   constant 15 lands in voice `+0x2E` (§2.21.d); what it means is [H] (a priority is the
   reading).

`0x40D570(entity, id, lock)` is the **retrigger lock**: if record `+0x0E` ≠ 0 it returns −1
without playing; otherwise it calls `0x40D5F0` and, when that returned ≥ 0, sets `+0x0E` := lock
and the id's bit in the 128-bit map `0x52C530` (`0x40D57B`–`0x40D5D1`). Once per logic tick
`0x40EE50` (from the tick loop, `0x404C6F`) decrements `+0x0E` for every id whose bit is set and
clears the bit at 0 (`0x40EFE5`–`0x40F036`). So `lock` = **"at most once per `lock` ticks for this
id, game-wide"** (not per entity) [V]. Because a dropped one-shot also returns 0, a request that
found no free voice still arms the lock [V].

`0x40D840(channel)` stops a looped voice (`0x438690`); the callers keep the channel in a global
and reset it to −1.

#### §2.21.d The mixer: 16 voices, 4 or 8 mixed [V unless marked]

- The default path is the game's own software mixer (`0x4343E0`/`0x4345F0`/`0x434710`):
  `0x4382D0` takes it when `0x466B64` is clear and the create flags lack bit 2
  (`0x438388`–`0x4383C5`); `0x466B64` is set from a device-caps bit (`0x438094`–`0x4380A0`) and
  selects a second path (`0x435210`…, handles tagged `| 0x400`) that this card did not read
  [H: a DirectSound-buffer path].
- **Voices**: 16 slots of 8 bytes at `0x59FE08`–`0x59FE87`. A one-shot (`0x4345F0`) takes the
  first free slot; **with all 16 busy it returns and nothing plays — no voice is stolen**
  (`0x43462E`–`0x43464A`). A looped start (`0x434710`) returns −2 in the same case. Samples: up
  to 129 (`0x59F400`, index ≤ `0x80`, `0x43460D`); the game uses 67 + 3 jingles + 12 ambient =
  82 [derived].
- **Mixed-voice limit** `0x5A5570`: 8 by default (`0x4342A0`), **4 when the `4Channels` option
  is set** (`0x461CF8` → `0x4382B0(4 or 8)` → `0x4343C0`, which accepts ≤ 8;
  `0x403B64`–`0x403B73`; registry `4Channels`, `0x402FF1`–`0x40300A`). The mix routines stop after
  that many voices of the active list (`0x435DAA`–`0x435DB7`); whether the voices beyond the limit
  still advance is [H].
- **Voice fields** (`0x4345F0`): `+0x2C` = volume >> 3 (0–31), `+0x2D` = pan 0–30 (clamped,
  15 = centre), `+0x2E` = the constant 15, `+0x26` = rate (16–1024), `+0x22` flags (one-shot 1;
  looped 7, plus `+0x23` bit `0x4` from create flag 8). Pan law and the volume curve are [H].
- **Looped effects** (loop flag set): only `0x13` `HELMSPN2` and `0x42` `HELILOOP`. `ROPECLIM` is
  **not** looped: the climb re-requests it at two pose positions (§2.21.e).
- **Looped effects are not positioned after their start [V]:** every tick `0x40DAF0` (from
  the tick loop, `0x404C5B`) re-sets the volume of channel `0x4645CC` (`HELILOOP`) to
  140 · `Effects-Volume` / 100 and of `0x4645D0` (`HELMSPN2`) to 60 · `Effects-Volume` / 100,
  scaled by the transition fade of §2.21.c.6, and to **0** while `0x52C5F8` is set, while no
  level runs (`0x59F1DC` = 0), while `UseEffects` is off or while `[0x498F1C]+0x48` ≠ 0
  (`0x40DB00`–`0x40DB9C`, the same for the second channel from `0x40DB9F`). What
  `0x52C5F8` and that plane field mean is [H] (a pause is the reading). So a thrown helmet's
  hum does not fade with distance; it is muted, not stopped, by those states.

#### §2.21.e Event → sound for what the engine models

`E` = the `entity` argument (`0` = the hero, `self` = the object, `−1` = unpositioned). "Lock n"
= `0x40D570` with lock n ticks; otherwise `0x40D5F0`. All are one-shots unless marked loop.

| Event (engine module) | id → file | Call site and trigger | E / lock | Grade |
|---|---|---|---|---|
| Hero jump launch, ground jump and rope hop alike (`state.py`, `rope.py`) | `0x16` `HUP` | `0x41071E`, at the end of the launch block `0x4106DE`–`0x410710` (the rope hop at `0x41067B` jumps into it), same tick as vy := −4.0 / −2.0 | 0 | [V] |
| Landing (`state.py`) | `0x0C` `FALL1` (vol 80) | `0x410DE6`, right after the touchdown test `0x410D79`–`0x410DDC` passes — every touchdown, a pad landing too | 0 | [V] |
| Duck start (`state.py` `_update_duck`) | `0x09` `DUCK1` | `0x410A73`: Down held (`0x464434` bit `0x4000`), state & `0x109` = 0, slope kind `0x52C574` ≠ 2, not already ducking (state `0x4`, set right after at `0x410A89`) | 0 | [V] |
| Tumble start (`state.py` `_update_tumb`) | `0x33` `TUMBLE` | `0x410782`: Down held, on the ground, slope kind 2, state `0x8` not yet set (`0x410757`–`0x41077A`) | 0 / lock 30 | [V] |
| SPIN (`attack.py`) | `0x2B` `SPIN02` (120/200) | `0x411FFC`, every tick the `SPIN` pose position is > `0x200` (§2.14.c) — so at most once per 30 ticks while spinning | 0 / lock 30 | [V]; cadence [derived] |
| Helmet throw (`helmet.py`) | `0x13` `HELMSPN2` **loop** (vol 60) + `0x30` `THROW1` | spawn `0x42F440`: the loop starts only when channel `0x4645D0` < 0 (`0x42F4B6`–`0x42F4CC`), `THROW1` at `0x42F5DF` | 0 for the loop, self for the throw | [V] |
| Helmet hits a target | none of its own | no request in the update `0x42F660` before `0x42FA05` [V by scan]; the target makes the sound (the `Pots` and defeat rows) | — | [V] |
| Helmet caught back (`helmet.py`) | stop `0x13`, then `0x37` `WOODSTP1` | `0x42FA05`/`0x42FA1A` in `0x42F9F0`–`0x42FA27` (the return path, then `0x52C570` := 1) | self | [V] |
| Hurt with the helmet (`hits.py`) | `0x22` `OUCH` | `0x412EE4` in `0x412EDB`–`0x412F14` (§2.10.d); the helmet loss `0x42E850` also stops `0x13` when the helmet is in flight (`0x42E884`–`0x42E89A`, `0x42E929`–`0x42E939`) | 0 | [V] |
| Hurt without the helmet = death (`hits.py`) | `0x20` `OHNO` | `0x412ECC` in `0x412E9F`–`0x412ECC` | the toucher (`edx`), but `0x20` ignores distance (§2.21.c.5) | [V] |
| Pit death (`contact.py`) | `0x20` `OHNO` | `0x410238` in `0x4101B4`–`0x41025A` (death timer 300, vy −6.0) | 0 | [V] |
| Death burst (§2.22), death timer = 250 (`state.py`) | `0x43` `DIEXPLOS` | `0x43001B` in `0x42FFB0` (called from `0x4102AA`–`0x4102FB`) | 0 | [V] |
| Life lost / game over (`state.py`) | none | no request in `0x41025F`–`0x4102FB` other than the row above; the game-over banner `0x427940(2)` requests no effect; it does play the `GAMEOVER` jingle (Q68 correction, §2.34.f; the engine requests it on game over) | — | [V] |
| Stomp bounce on an enemy (`hits.py`) | `0x02` `BOUNCE3` | `0x412E10` in `0x412D90` | 0 | [V] |
| `Henchlemming` take-off (`enemies.py`) | `0x19` `JUMPX` (vol 150) | `0x42DF1D` in `0x42DEFE`–`0x42DF22` (§2.13.c) | self | [V] |
| `Henchlemming` landing (`enemies.py`) | `0x0D` `FALL2` (vol 80) | `0x42DF6C` in `0x42DF69`–`0x42DF82` | self | [V] |
| Enemy defeat `0x42CD00` (`hits.py`) | `0x43` `DIEXPLOS` + `0x39` `YIPPEE` | `0x42CDD1`, `0x42CDDC` (§2.14.h) — `JUMPX` is the lemming's, **not the hero's** jump | self | [V] |
| `Pots` hit by a projectile (`hits.py`) | `0x11` `HELMHIT1` (100/220) | `0x42C087`, only when the hitter is not the hero (`0x42C07A`–`0x42C087`) | self | [V] |
| `Pots` shattered (`hits.py`) | `0x1C` `POTBREAK` | `0x42C5CD` in `0x42C575`–`0x42C5DB` | self | [V] |
| `Pots` update bounce | `0x3E` `POTBNCE2` | `0x42C1F3`: falling and y reached `+0x7C` → vy −5.0, `+0x80` := 24 (`0x42C1C8`–`0x42C1F3`) | self | [V] code; which visible motion it is [H] |
| Coin bounce (`moneybag.py`) | `0x04` `COINBNCE` (an `Items` object: `0x1F` `MTLBNCE3`) | `push 4 / jmp` at `0x42C7E3` → call `0x42C925`; items take `0x42C922` (`+0x84` ≥ 0) | self | [V] |
| Coin pickup (`moneybag.py`, `hud.py`) | `0x05` `COINS` | `0x42C8D3` in `0x42C7EA`–`0x42C915` (also on the 100th coin, `0x42C817`) | self / lock 10 | [V] |
| `Items` `UP` = extra life (`hits.py`) | `0x03` `1UP` | `0x42CA45` (`0x42CA25`–`0x42CA3D`) | self | [V] |
| `Items` `HELM`, and the dropped spare helmet (`helmet.py`) | `0x14` `FANFARE` | `0x42C8E0` (`0x42C8DD`–`0x42C90B`); spare `0x42E790` in `0x42E760` | self | [V] |
| Weapon icon pickup | `0x40` `PICKUP4` | `0x42CCB2` (count := the amount `0x466860[i]` = 10, 5, 10, 5, 5, 5 into `0x466848[i]`, a **set**, never reaching the cap 99; §2.44.e) | self | [V]; not modelled |
| `Moneybag` landing (`moneybag.py`) | `0x4A` → `POTBNCE2` at rate 300 | `0x4283DE` in `0x4283DB`–`0x4283EA`; the hit itself has none (no other request in `0x428210`–`0x4283FB`) | self | [V] |
| `Jumppad` touch (`jumppad.py`) | `0x3F` `POTBNCE1` | `0x433F7A`, first tick of a touch, re-armed when the touch test fails (`0x433F6D`–`0x433F96`) | self | [V] |
| `Jumppad` launch (`jumppad.py`) | `0x35` `WOOAAH` | `0x433FDE` (`0x433FB5`–`0x433FDE`, §2.15.g) | 0 / lock 40 | [V] |
| `Rope` grab (`rope.py`) | none | no request in the grab test `0x413D60`–`0x413E31` [V by scan] | — | [V] |
| `Rope` climb (`rope.py`) | `0x27` `ROPECLIM` | `0x4117F1` (up) / `0x411894` (down) when the `CLIM` pose position is exactly `0x300` or `0xB00` (`0x4117C8`–`0x4117F9`, `0x411848`–`0x41189C`) | 0 | [V] |
| Entry puff, timer 120 (`entry.py`) | `0x2F` `TDOREXPL` | `0x42B31C` in `0x42B2D0` (§2.20.c) | self | [V] |
| Entry drop, timer 0 (`entry.py`) | `0x45` `TDOROPEN` | `0x42B1AF` | self | [V] |
| Entry landing / respawn lock end (`entry.py`) | `0x1A` `LETSGO` | `0x42B238` (landing) / `0x42B120` (respawn, E = 0) | self / 0 | [V] |
| `Lorock` touch puff (`lorock.py`) | `0x2F` `TDOREXPL` | `0x42B2D0` called at `0x433AB4` (§2.18) | the hat | [V] |
| `Lorock` leaves (`lorock.py`) | `0x1B` `LOROKZIP` (rate 300) | `0x433D77` (`0x433D47`–`0x433DAA`, §2.18.d) | self | [V] |
| `Revive` first touch (`state.py`) | `0x21` `OK` | `0x4278AF` (`0x427837`–`0x4278AF`) | self | [V] |
| `Exit` / level complete (`state.py`) | none | no request in the `Exit` handler `0x427670`–`0x42775F` [V by scan]. `FANFARE` is the helmet pickup and `YIPPEE` the freed lemming, not level-end sounds. No effect; the jingles are separate (Q68 correction, §2.34.f): `LEVELEND` at banner kind 4 — the `Finish` lift only (§2.38.e); the engine requested it at the `Exit` until S0-02 (wrong: the `Exit` plays no jingle, §2.38.g, builder list item 7), `WORLDEND` at kind 6 (not modelled) | — | [V] |
| Weapon wheel open / close / cycle (not modelled) | `0x17` `ICONIN` / `0x18` `ICONOUT` / `0x41` `ICONSLCT` | `0x430C4A` / `0x430D05` / `0x430E07` (§2.14.f) | E = the wheel / 0 / 0 | [V] |
| Run steps | **none** | `GRSTEP02` (`0x10`), `SNDSTEP1` (`0x29`) and `WOODSTP2` (`0x38`) are never requested; `SNDSTEP2` (`0x2A`) only by the handler `0x41F700`. The hero has no footstep sound [V by scan of all 132 call sites] | — | [V] |

Other hero sounds the engine does not model yet [V call sites; triggers by clip tag]: `DIZZ` `0x07` lock 60 at pose 3 (`0x411E30`), `BRAK` skid `0x34`
lock 9 (`0x411F6C`), `PUSH` `0x25` every 32 ticks of `0x52C564` (`0x411D20`), the `HELI` clip's
`0x42` loop (started at `0x41208C`, stopped at `0x4120A0` when the clip changes; channel
`0x4645CC`), water `0x15`/`0x08` (`0x4116A3`, `0x4116C1`), weapon-4 throw `0x31` (`0x4108F2`),
`DIG1` `0x06` lock 20 (`0x41032C`). `0x4166CD` plays `0x1A` when a key combination in the input
builder sets the debug flag `0x4645B8` (§2.10.a, the F1/F2/F3 keys) [V write; the keys H].

**Never requested** (ids): `0x00`, `0x0F`, `0x23`, `0x24`, `0x28` (all `BOUNCE1`), `0x10`, `0x26`,
`0x29`, `0x38`, `0x3A`, `0x3B`, `0x4E` — so `BOUNCE1`, `GRSTEP02`, `SNDSTEP1`, `WOODSTP2`, `ZAP1`
and `ZAP2` are loaded and never played [V by scan: 132 call sites, the 4 jump-in blocks
followed, no other reference to `0x40D5F0`/`0x40D570`]. 87 ids are requested.

#### §2.21.f Jingles and ambience (context; not effects)

- **Jingles** [V]: table at `0x4624C8`, same record shape: `GAMEOVER`, `LEVELEND`, `WORLDEND`
  (vol 255), file `JINGLES\%s.WAV` (`0x4634DC`), loaded **on demand** by `0x40D8E0`: `GAMEOVER` at
  start-up (`0x403631`), and per map the selector frees 1 and 2 and loads `WORLDEND` (map-table
  byte `0x466458` bit 1) or `LEVELEND` (bit 0) (`0x417D8A`–`0x417DBB`). Played only by
  `0x40D860`, whose single call (`0x427BFB`) is reached from **three** pushes — `GAMEOVER` (`0x427AA5`,
  banner kind 2), `LEVELEND` (`0x427B68`, kind 4) and `WORLDEND` (`0x427BF9`, kind 6); it sets
  `0x52C594` (1 or `0x20`) which ducks the CD-music volume while it counts down (`0x40F530`).
  *Correction (FL53, §2.34.f):* the first version of this note saw only the `push 2` and claimed
  `LEVELEND` and `GAMEOVER` were never requested; all three jingles are played.
- **Ambience** [V]: table `0x462508`, six stems `MEDIEV`, `VILLAG`, `HAUNTD`, `CANYON`, `EDWORL`,
  `AMAZON`, files `AMBIENT\%s_L.WAV` / `_R.WAV`, started by `0x40D9A0` as two looped voices panned
  0 and 30 (`0x40DA4D`–`0x40DA85`), gated by `UseAmbient` `0x461CF0`, faded by `0x40DAF0` each
  tick. Out of scope here; for a later card.

#### §2.21.g Builder list: the engine's audio layer [implemented (FL34)]

**Built (FL34)**: items 2–4 and 6 (`engine/sound.py`, `GameState.sounds`, `slice` lines), and
items 1 and 5 in `src/lomax_modern/audio.py`, wired into `play` via `run_slice(sound=…)`.
SDL2_mixer through ctypes opens at 44,100 Hz S16LSB stereo with a 512-sample buffer (22,050 Hz
before FL54; the effects are converted once at load). **17** channels are allocated: one per voice
slot of §2.21.d (**16**) and one for CD music ([`music.md`](music.md)).
The 8/4 mixed-voice limit (`--4channels`) is applied in software, which differs from item 1's
`Mix_AllocateChannels(8)`. A one-shot takes the first free channel, and when all 16 are busy
the new sound is dropped. Loops are only `0x13`/`0x42` (keys `helmet`/`heli`): they are
gated by §2.21.c at the start, then play at the table volume × master / 100, centred. The
rate is resampled once per id at load (linear, clamped 16–1024). Each stem is loaded lazily
and cached, and checked with `wave` like `0x4382D0`: a failed file gives one warning and is
then silent. `--no-sound` turns sound off. A missing library, device or `SFX` folder prints
one `sound: disabled (…)` line.
**Still [H]**: the pan law (linear: left = 255·(30 − p)/15, right = 255·p/15, each clipped to
255), the volume curve (linear 0..255 → 0..128), and the voices beyond the mixed-voice limit
(they keep playing muted; only the oldest N active ones are audible). The plane depth of an
event comes from §2.11.a's table in load order, with no zoom [derived]. The fade uses the
entry counter, because the level-end fade of the effects is not modelled. The looped voices' per-tick mute
states (`0x40DAF0`, §2.21.d) are not modelled.

1. **Library**: `pyproject.toml` has `dependencies = []` and `play` uses ctypes + SDL2
   (`sdl_window.py`); there is no `pygame`. Use **SDL2_mixer through ctypes** the same way
   (`ctypes.util.find_library("SDL2_mixer")`; present as `libSDL2_mixer-2.0.so.0` in the dev
   container [M]): `Mix_OpenAudio(22050, AUDIO_S16LSB, 2, 512)`, `Mix_AllocateChannels(8)`
   (the default limit; 4 with a `--4channels` switch, §2.21.d), `Mix_LoadWAV_RW` per file,
   `Mix_PlayChannel(-1, chunk, 0 or -1)`, `Mix_Volume`, `Mix_SetPanning`, `Mix_HaltChannel`.
   No library → one warning line and silent play, never an exit (the game is playable mute).
   Rate ≠ 256: resample once at load (linear, stdlib only) into a per-id chunk, cached.
2. **Data**: a new `engine/sound.py` (pure, no I/O): the 99-row table (id, stem or alias
   target, volume, rate, loop) as constants — names and numbers from §2.21.a only; and
   `sound_volume_pan(entity_xy, plane_depth, scroll, hero_x, id, fade)` implementing §2.21.c.3–7
   exactly with integer truncation (a known-answer test per branch: depth 76/77/176/177, dx 12/13,
   dx 27, dy 22, id `0x20`, fade ±32, master 100 with v < 10 dropped).
3. **Events, not audio, in the tick**: `GameState.sounds: list[SoundEvent]` with
   `SoundEvent(tick, id, x, y, plane, channel_key)` appended by the rules; cleared by the
   caller after reading, **not** part of `Snapshot` or the `solve` dedupe key (it is output, like
   a log). The lock of `0x40D570` **is** state (it changes which later requests play): keep it in
   `GameState` as a per-id counter dict, decremented once per tick, and include it in
   `Snapshot`. Move `entry.sounds` onto this queue.
4. **Emit sites** = the rows of §2.21.e that the engine models: jump `0x16`, landing `0x0C`,
   duck `0x09`, tumble `0x33`/30, SPIN `0x2B`/30, helmet throw (`0x13` loop start + `0x30`),
   helmet caught (stop + `0x37`), hurt `0x22`/`0x20`, pit `0x20`, death burst `0x43`, stomp
   `0x02`, `Henchlemming` `0x19`/`0x0D`, defeat `0x43`+`0x39`, `Pots` `0x11`/`0x1C`, coin bounce
   `0x04`, coin pickup `0x05`/10, `UP` `0x03`, `HELM` `0x14`, `Moneybag` landing `0x4A`,
   `Jumppad` `0x3F` and `0x35`/40, rope climb `0x27`, entry `0x2F`/`0x45`/`0x1A`, `Lorock`
   `0x2F`/`0x1B`, `Revive` `0x21`. Loops: a `start_loop(key)`/`stop_loop(key)` pair with keys
   `"helmet"` and `"heli"` instead of channel numbers.
5. **Runtime only**: `play` resolves `$LOMAX_GAME_DIR/SFX` (or the `SFX` beside the resolved
   `LOMAX.EXE`), opens files read-only, lazily on the first request of each file, and caches the
   decoded chunk; it validates the same header fields as `0x4382D0` with the stdlib `wave`
   module and skips a bad file with one warning. Never write, copy or hash a WAV; tests use
   synthetic WAVs generated in `tmp_path` (silence or a counter pattern).
6. **Headless**: `slice` prints one line per event, `sound: tick N id 0xNN FILE` (FILE = the
   stem or the alias target's stem), in tick order, and opens no audio device. `play` sets
   nothing by default; CI and tests run `play` with `SDL_AUDIODRIVER=dummy` (and
   `SDL_VIDEODRIVER=dummy`), and the audio tests must pass with no SDL2_mixer at all (skip the
   device test, keep the event tests).
7. **Known-answer tests per event class** on synthetic levels (no game data): a jump on flat
   floor → exactly `0x16` at the launch tick and `0x0C` at the touchdown tick; SPIN held for 64
   ticks → `0x2B` at most every 30 ticks; a coin landing → `0x04`, a pickup → `0x05` and a second
   pickup within 10 ticks → no event; a `Jumppad` touch then launch → `0x3F` then `0x35`; a helmet
   throw and catch → loop start, `0x30`, loop stop, `0x37`; a `Henchlemming` stomp → `0x02`; the
   entry → `0x2F` at 120, `0x45` at 240, `0x1A` at the landing; an object on a depth-64 plane →
   no event played (filtered by the volume rule, still logged as dropped).

### 2.32 The coin's sparkle trail: the `TAIL` emitter `0x42B910`/`0x42B9B0`/`0x42BAD0` (2026-12-07, FL51)

Maintainer playtest 2026-12-07: "coins should have the particle trail … it is missing in our
version". Grades: **[V]** read in `LOMAX.EXE` (disassembly of the user's own copy, nothing
executed), **[M]** measured on the user's own `MAIN.WLD` (sizes and counts only), **[H]** guess,
**[derived]** arithmetic on [V]/[M].

Reproduce (scratch, not committed): `objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE"`
and read `0x42B910`–`0x42BA70`, `0x42BAD0`–`0x42BBCF`, `0x42C240`–`0x42C2DF`, `0x42C660`–`0x42C6D2`;
clip data: `find_animation`/`resolve_clip` on `MAIN.WLD`, record `Items`, clip `TAIL`.

**Verdict [V]: every coin carries a 4-particle emitter built from the `Items` clip `TAIL`.**
Particles are **world-fixed**: each is written once at spawn (x, y at the coin's position) and
never moves, so a coin that rises and falls draws a *trail* of shrinking sparkles along its own path.
This is the same routine as the `Lorock` hat's `STAR` emitter (§2.18); only the clip, the spawn box and
the particle motion differ.

- **Build (`0x42B910(e, buf, 4)`) [V]:** the coin create forces clip `TAIL` first (`0x42C25D`–
  `0x42C268`), then calls the builder, then forces `COIN` (`0x42C29F`). The builder copies the
  clip's keyframe count K (`[clip+0xA]`) and, per keyframe, the sprite pointer and the keyframe's
  flag word (`0x4163A0`, `0x42B940`–`0x42B969`) into the buffer, then appends 4 particles
  `(x, y, age)` = (0, 0, −1 − i·K) for i = 0…3 (`0x42B96B`–`0x42B999`, K·4/4 = K). **K = 6 [M]**
  (`TAIL`: 6 keyframes, one sprite, rate 64), so ages start at −1, −7, −13, −19. The buffer lives
  **inside the coin entity** at `+0x90` (kind-specific: `+0x94` for the weapon icon), so a particle
  costs **no pool slot** (§2.16.e's 29 + 32) [V].
- **Update (`0x42B9B0(e, buf, enabled, mask)`, first thing in the coin's update `0x42C6A0`, before
  its physics) [V]:** per particle age += 1; if age ≥ 0 the "any alive" result is set; if age = 0 or
  age ≥ 4K (**24**): when `enabled` (= the coin's `+0x88`) is 1 it respawns at
  x = e.x + (rand & mask) − mask/2 − 8, y = e.y + (rand & mask) − mask/2 − 10 (integers, stored
  ·65536) with age := 0; when 0 it dies (age := −10000) (`0x42B9DE`–`0x42BA59`). **The coin passes
  mask 0** (`0x42C6A6`: the 4th argument is the literal 0), so **there is no random scatter: a particle
  spawns exactly at (x − 8, y − 10)** of the coin's position as left by the previous tick (the
  emitter runs before the coin moves). `rand` (`0x43AAD0`) is still called twice but its result is ANDed with 0. For comparison the hat passes 3; the weapon-icon pickup `0x42CB60`
  passes 15 (a 16 × 16 box) while alive.
- **Life [V]/[derived]:** one particle lives 4K = 24 ticks, frame = age >> 2 (`and eax,0xFFFFFFFD;
  sar eax,1` indexing 8-byte pairs, `0x42BB78`–`0x42BB82`): 6 frames × 4 ticks, each a *smaller*
  cloud [M]: 16×16 (95 opaque px), 16×15 (75), 16×14 (51), 12×11 (27), 12×8 (11), 8×6 (2). It
  respawns every 24 ticks, the four phases 6 ticks apart, so after the first 19 ticks **4 sparkles are
  always visible**, one per 6 ticks of the coin's path; there is no alpha: the fade *is* the
  shrinking sprite.
- **Draw `0x42C660` → `0x42BAD0` [V]:** the coin first (`0x40C270(e, 1000, 0, 0)`, only while
  `+0x88` ≠ 0), then the particles, in the same depth bucket (key `0x416920(e) << 24`, OR the
  keyframe flag word). Particles with age < 0 are skipped; entities outside screen x ∈ [−200, 520],
  y ∈ [−200, 440] draw none (`0x42BB23`–`0x42BB45`). Blit `0x40AA70(sprite, x + hotspot, y + hotspot,
  key, 0x4E20)`. Keyframe offsets are (−8, −8), (−8, −8), (−7, −8), (−5, −6), (−4, −5), (−3, −4) [M];
  that the blit adds these (sprite header `+0x10/+0x12`) is the usual convention [H], so a fresh 16×16
  cloud is centred about (x − 8, y − 10) [derived, sign [H]].
- **Palette:** `Items` `TAIL` is slot 9 (blue/white), §2.24.b [M]; the same slot as `STAR`.
- **Start/stop [V]:** it runs **from creation** (not after the 40-tick pickup delay), every tick,
  whether the coin rises, falls or is bouncing (the delay only gates the pickup test,
  `0x42C6DD`–`0x42C6EC`). A coin never rests (§2.16.e), so it always leaves a trail. At pickup the coin
  sets `+0x88` := 0 (`0x42C915`): the coin stops drawing and `enabled` is 0, so no particle respawns;
  those already alive finish their cycle (≤ 24 more ticks) and the entity is released the first tick
  on which no particle reaches age ≥ 0 (`0x42C6BF`–`0x42C6D2`): **up to 25 ticks after pickup** the
  sparkles keep fading in place, without the coin. A coin that leaves the class-2 window is released
  without waiting (§2.16.e).
- **Same for all coin kinds [V]:** the only writer of clip `COIN` is `0x42C240` (`0x42C29F`, the
  only `push 0x434F494E`), reached from five call sites — the `Moneybag` burst (`0x428349`),
  a pot's coins (`0x42C391`) and its second-hit coin (`0x42C5A5`), the hero's coin loss on a hit
  (`0x424AC1`) and the freed lemming's coin (`0x42CDED`). **There is no placed-coin handler**: no
  `Items COIN` placement can exist, so the idle coins of L1 do not exist as placements and there
  are none to check (coins in L1 come from the 2 bags and the `−5` pot, §2.12.c). `HELM` and `UP`
  drops use the same emitter, mask 0 (`0x42C453`/`0x42C4AD`, `0x42C87E`). Which items carry it, and the spare helmet that does not: §2.37.
- **Reference screenshot [M, by eye, not committed]:** a rising/falling coin with ~4 small
  pale-blue/white dithered clouds above and beside it, the oldest smallest and highest, the whole
  cluster about 30 px wide and reaching about 25–40 px above the coin. This is what the code gives:
  no offset box, but four 6-tick-spaced snapshots of the coin's own path (the bounce apex is
  21–72 px above the burst, §2.16.e), each shrinking from 16 × 16 to 8 × 6. A cluster *beside*
  the coin comes from vx. The pale-blue/white look is slot 9 [M].

#### §2.32.a Builder list with known-answer tests [derived]

1. `SparkleTrail(count=4, frames=6, ticks_per_frame=4)`: ages start `[-1, -7, -13, -19]`.
2. `step(x, y, enabled)` **before** the coin's physics: age += 1, `alive |= age >= 0`; at age 0 or
   ≥ 24: `enabled` → pos (x − 8, y − 10), age 0, else age −10000. No scatter, no velocity.
3. Draw after the coin, same depth, frame `age >> 2`, slot 9, skipped for age < 0.
4. The coin is released only when `enabled` is 0 and no particle was alive on the tick.

As built (FL55): `SparkleTrail` takes no size arguments (4 particles, 24-tick life, shared with `STAR`), and a picked-up coin leaves the coin list at once while its trail alone fades on.

Known answers (stationary coin at (100, 200), `enabled` throughout, update `u` = 1, 2, …):
particle 0 spawns at u = 1, 25, 49; particle 1 at 7, 31; 2 at 13; 3 at 19. Visible count 1 for
u = 1–6, 2 for 7–12, 3 for 13–18, 4 for u ≥ 19. Particle 0's frame is 0 for u = 1–4, 1 for 5–8 …
5 for 21–24, and it respawns at u = 25. All spawns at (92, 190). Pickup right after update 19 (ages 18, 12, 6, 0): `enabled` is 0 from update 20 and the entity
is released at update **44** (particle 3 reaches age 24 at update 43). Pickup right after update 1
(ages 0, −6, −12, −18): released at update **26** (particle 0 reaches 24 at update 25; the others
die at their first age-0 tick, updates 7, 13, 19).

Falsifier: a recording with a coin picked up while four sparkles are visible — they keep fading
without the coin for up to 25 ticks, and they do not follow the hero.

### 2.37 Which items carry the `TAIL` sparkle emitter: the pot's `HELM`/`UP`/weapon icon do, the spare helmet does not (2026-12-14, FL82)

Maintainer playtest 2026-12-14: *"Helmet spawned from the pot is missing a particle effect, similar to the one from
coins."* Grades as §2.32: **[V]** read in `LOMAX.EXE` (read-only `objdump -d -M intel --no-show-raw-insn`, nothing
executed), **[M]** measured on the user's `MAIN.WLD` (sizes only), **[derived]** arithmetic on [V]/[M], **[H]** guess.
Reproduce (scratch): read `0x42C240`–`0x42CD00` and `0x42E690`–`0x42E860`, and list every `call 0x42B910` / `0x42B9B0` /
`0x42BAD0` in the disassembly (23 call sites).

**Verdict [V]: the helmet a pot releases carries the same 4-particle `TAIL` emitter as a coin, built and run by the same
routines, so the engine is missing it.** It is not a different clip and not a ring.

#### §2.37.a Item kind → emitter ([V by scan of all 23 call sites])

| Item | Created at | Emitter built at (`0x42B910`) | Update / draw | Buffer | Spawn mask |
|---|---|---|---|---|---|
| Coin (any source) | `0x42C240` | `0x42C275` | `0x42C6A0` / `0x42C660` | `+0x90` | 0 |
| **`HELM` from a pot** (`p1` = 0) | `0x42C3C3` (inside the pot release `0x42C2E0`) | **`0x42C453`** | `0x42C6A0` / `0x42C660`, the *coin's* routines (`+0x84` = `p1` = 0; a value ≥ 0 selects the item branch) | `+0x90` | 0 |
| **`UP` from a pot** (`p1` = 1) | same | **`0x42C4AD`** | `0x42C970` / `0x42C660` | `+0x90` | 0 (`0x42C976`) |
| **Weapon icon from a pot** (`p1` 2–7) | same | **`0x42C4FF`** | `0x42CB60` / `0x42CB20` | `+0x94` (`+0x90` = alive flag) | 0 until `+0x88` := 1, then 15 (`0x42CB67`–`0x42CB79`) |
| `UP` after the 100th coin | `0x42C831` | `0x42C87E` | `0x42CA60` / `0x42C660` | `+0x90` | 0 |
| Spare helmet (spare key, hurt drop; `HELM` + `STAR` overlay) | `0x42E69E` | **none** | `0x42E760` / `0x42E7E0` | n/a | n/a |
| Placed `Items` object | n/a | no handler (§2.32: no placed coin; §2.12.c: L1 has no `HELM` placement) | n/a | n/a | n/a |

- **The tag comes from a table.** The prologue of `0x42C2E0` stores the clip tags `HELM`, `UP`, `EINS`, `ZWEI`, `DREI`,
  `VIER`, `FUNF`, `SECH` at stack slots 0…7 (`0x42C2E3`–`0x42C323`) and the item branch loads slot `p1` (`0x42C435`:
  `mov ebx,[esp+eax*4+0x10]`). Each of the three branches first forces clip `TAIL` (`push 0x5441494C`, `0x42C43B` /
  `0x42C490` / `0x42C4ED`), builds the emitter, then sets the real clip (`0x416140` with `ebx`, `0x42C561`). It is the §2.32
  coin sequence, once per item kind.
- **The spare helmet has no emitter [V by scan].** `0x42E690`–`0x42E853` (create, update `0x42E760`, draw `0x42E7E0`)
  contains no call to `0x42B910`/`0x42B9B0`/`0x42BAD0`. It sets `STAR` (`0x42E6C4`) then `HELM` (`0x42E6DC`) as plain clips and
  the draw blits `HELM`, then `STAR` frame `((+0x88) >> 2 & 3) << 2`, through `0x40C270`: a static overlay that cycles four
  `Items` `STAR` frames, not a particle system (FL79 already draws it).
- **Other creators of the item class** (`0x466974`: `0x41C5D5`, `0x41C6D3`, `0x41D393`, `0x41D47A`, `0x42E851`, `0x42F603`)
  contain no call to `0x42B910` [V by scan]; what they draw is not read here. A shot-type object created at `0x420600`
  does build the emitter (`0x420640`); it is outside this card.

#### §2.37.b Spawn rule for the pot helmet (identical to the coin's, §2.32)

- **Created with the item**, at the release tick of the pot (§2.25.c), in the same call. Four particles `(x, y, age)` =
  (0, 0, −1), (0, 0, −7), (0, 0, −13), (0, 0, −19) (K = 6 `TAIL` keyframes [M]). A particle costs no pool slot [V]; the item
  itself holds one slot, as before.
- **Per tick, first thing in `0x42C6A0`**, before the motion: `0x42B9B0(e, buf, enabled = +0x88, mask 0)`: age += 1; at
  age 0 or ≥ 24 the particle respawns at (e.x − 8, e.y − 10), age 0, where e.x/e.y are the item's integer position left
  by the previous tick (`+0x3C`/`+0x40`). No scatter, no velocity. It runs every tick from creation: while the helmet
  rises clipped to the pot's mouth, flies, bounces and lies. The 40-tick delay (`+0x80`) only gates the pickup test
  (`0x42C6DD`).
- **Not clipped.** The helmet's draw clip `+0x7C` (pot y − 23 until `vy > 0`, §2.25.c) is read by the item blit `0x40C270`
  only; the particle draw `0x42BAD0` never reads `+0x7C` [V by scan of `0x42BAD0`–`0x42BBCF`]. So sparkles appear at
  the spawn point even while the helmet itself is still hidden in the pot.
- **Draw** `0x42C660`: the helmet (`0x40C270(e, 1000, 0, 0)`, only while `+0x88` ≠ 0), then the particles in the same depth
  bucket; frame = age >> 2 (6 frames × 4 ticks, 16×16 down to 8×6); blit offsets as §2.32. Palette slot 9 [M], `Items`
  `TAIL`.
- **Pickup** (`0x42C915`: `+0x88` := 0): the helmet stops drawing, `enabled` = 0 so nothing respawns, the live particles
  finish their ≤ 24 ticks in place (the update returns early, `0x42C6C9`, so the entity no longer moves), and the entity
  (one pool slot) is released the first tick no particle is alive: **up to 25 ticks after pickup**.
- **`UP`** is the same with its own update (`0x42C970`, mask 0). **Weapon icon:** mask 0 while it flies; `+0x88` := 1
  (`0x42CC3C`, when the floor probe `0x413B90` finds ground less than 0x28 = 40 px below while the item is falling) switches the mask to 15, a
  16 × 16 scatter box [V: the write, the mask and the "hover latch" reading, confirmed by running the real update under emulation in §2.44.d/f (S0-16)]. L1 has no weapon pot
  (§2.25.b), so this branch is not reachable in the first level; section 0 has one, in 0.2 (§2.44).

#### §2.37.c What the maintainer's frame shows [M by eye; nothing committed]

The sparkles in the frame look like **`TAIL` frames**, not `STAR`: dithered four-armed crosses from about 16 × 16 down to
8 × 6 in one blue/white palette. Measured on `MAIN.WLD` (sizes only): `Items` `TAIL` has 6 frames of 16×16, 16×15, 16×14,
12×11, 12×8, 8×6; `Items` `STAR` is a different clip (16 frames of 28×25 / 24×23, long diagonal streaks) and is the
spare-helmet overlay. The frame shows **more than 4 sparkles** at several sizes, which one emitter cannot produce (4 alive
at most), so at least some are leftovers of other emitters, most likely our coin trails (FL55) from coins of a pot opened a
few seconds earlier [H]. One frame cannot say whether they trail the helmet; **the code does: 4 world-fixed snapshots of the
helmet's own path, 6 ticks apart, never a ring**. To confirm in the original, a clip is needed of a pot helmet from release
until 1 s after pickup, 2–3 s at native resolution, with no coin pot in view.

#### §2.37.d Builder list with known-answer tests [derived]

- **S**: `pot_items.PotItem` gets a `SparkleTrail` (exists, `engine/sparkle.py`) for `HELM` and `UP`: `enabled` until pickup,
  stepped **before** the item's motion, drawn after the item in the same depth bucket and **not** clipped by `clip_y`;
  `TAIL` clip, slot 9, as the coin. On pickup the item leaves the list and its trail finishes alone (the FL55 coin rule;
  the ≤ 25-tick pool-slot hold is negligible).
- **S**: a test that the trail exists from the release tick, and that a pickup right after update 19 releases the entity at
  update 44 (§2.32.a).
- **M (later, not in L1)**: weapon icon, mask 0 → 15 at the `+0x88` latch; the 100th-coin `UP` (`0x42CA60`) if it is modelled.
- **No change** for the spare helmet (FL79): its `STAR` overlay is the whole effect.

**Implemented (FL83).** `HELM` and `UP` carry a `SparkleTrail` (stepped before the motion, drawn unclipped after the
item, handed to `fading_trails` on pickup, counted in `state.item_trail_spawns`, captured in `Snapshot`; old 10-field
rows load with a fresh trail). The weapon icon and the 100th-coin `UP` are **not** modelled by the engine (coins ≥ 100
grant a life at once; weapon icons are ignored), so they have no emitter yet.

Known answers: pot at (521, 560), so the item starts at (521, 544) (§2.25.c, y − 16); hero facing right so vx = +1.25;
vy = −5.5; gravity 0.25; no wall or floor; 16.16 arithmetic, integer parts used for e.x/e.y; `u` = update number from 1.
Computed by a scratch simulation of the rules above, not read from the game:

| u | item (x, y) after update `u` | vy after | particle spawned during update `u` |
|---|---|---|---|
| 1 | (522, 538) | −5.25 | #0 at **(513, 534)** (the item's position *before* the update) |
| 2 | (523, 533) | −5.0 | none |
| 6 | (528, 516) | −4.0 | none |
| 7 | (529, 512) | −3.75 | #1 at **(520, 506)** |
| 13 | (537, 495) | −2.25 | #2 at **(528, 487)** |
| 19 | (544, 487) | −0.75 | #3 at **(535, 477)** |
| 25 | (552, 487) | +0.75 | #0 again at **(543, 477)**; later spawns depend on floor and walls |

Visible count: 1 for u = 1–6, 2 for 7–12, 3 for 13–18, 4 from u = 19. Falsifier: a recording of a pot helmet in the original
with fewer than 4 sparkles trailing it after about 20 ticks, or sparkles that follow the hero after the pickup.

## 3. `SFX/*.WAV` **[V]**

All 82 audio files (`SFX` 67, `AMBIENT` 12, `JINGLES` 3) are RIFF/WAVE, PCM
mono, 22,050 Hz, 16-bit, with a plain 44-byte header — exactly the format the
loader documents for replacements `[S2]`. Durations: 31.4 s, 56.2 s, 11.4 s.

The executable's loader checks exactly these fields at fixed header offsets and drops a file
that differs (§2.21.b) [V]. The 67 `SFX` names match the sound table one for one; the id →
file map, the request rules and the event map are §2.21.

## 4. `MUSIC/*.DAT` — a trap **[D]**

These are **not** audio files. Each is an ISO 9660 entry pointing at the first
sector of a CD-DA track (`MEDI1.DAT` = track 2 … `WESTWLD4.DAT` = track 25), and
its length counts 2048 bytes per sector while audio sectors are 2352 bytes. A
file-system copy therefore keeps bytes 24–2071 of every sector and silently
drops 13% of the audio `[S3]`. Extract from the raw image, not from a mounted
disc.

**Measured (FL53, 2026-12-07) [M].** The maintainer's `Lomax.bin` ISO directory lists 24 `MUSIC/*.DAT`
files (names, sectors and sizes read; no audio byte): each starts at the first sector of one
CD-DA track (`ISO sector = cue INDEX 01 sector + 150`, the `PREGAP` of track 2 being virtual) and
is 150 sectors shorter than the track. They name tracks 2–25 (`MEDI1`–`MEDI3`, `HAUNTED1`–`3`,
`WESTWLD1`–`3`, `EDWRLD1`–`2`, `EOL1`–`3`, `AMAZON1`–`3`, `MAPLEVEL`, `SHOWDOWN`, `TITLES`,
`TRAINING`, `CONTINU2`, `BONUS`, `WESTWLD4`); track 26 has no file. The retail EXE reads none of
these files — it plays the tracks by number with MCI. The level → track rule is §2.34.

## 5. `DEMOS/DEMOxxNy.DAT` **[V sizes, D layout]**

Input recordings for the title-screen and attract demos, named by section and
sub-level (`DEMO%02dN%d.DAT`) `[S2]`. Measured: 14 files, fixed sizes of
**2,048 bytes (×8)** and **8,192 bytes (×6)** — a size class per demo type,
which is a useful regression handle. The record layout is still unknown (Q6),
and any render-layer change must keep these replaying tick-for-tick.

### 2.22 The hero's death: `OHNO`, the hidden hero, the `PLOP` burst and the confetti (2026-11-30, FL32)

The maintainer's playtest (item 6): "the death animation starts looping at the end; there
should be a confetti boom". This section answers Q69 from `LOMAX.EXE` (static, read-only)
and the recordings. Grades: **[V]** read from the code at the cited VAs; **[M]** measured
this session; **[derived]** computed from [V] facts; **[H]** a hypothesis.

#### §2.22.a Verdict

- **The original's `OHNO` loops as well, but only for 49 ticks [V].** Row 9 of the clip
  selector (`0x411727`) *sets* `OHNO` with `0x416110` and never marks it one-shot, and the
  advance `0x4161B0` wraps a clip without entity flag `0x1` (`0x4161D3`–`0x4161F4`). What
  ends it is not the clip: on the tick the death timer `0x59C708` reaches **250** the hero
  gets entity flag `0x4` (`0x4102D0`–`0x4102EE`), and the hero draw `0x40F040` skips the
  sprite while that flag is set (`0x40F17D`–`0x40F184`, the `0x40C270` call is jumped over).
  **The hero is not drawn again until the level is rebuilt.**
- **The "boom" is `0x42FFB0`, called on that same tick (`0x4102C8`) [V].** It spawns two
  child entities at the hero's point: one plays the `Hero` record's **`PLOP`** clip once
  (the burst sprite), the other carries **96 confetti particles** (6 blocks × 16) drawn
  from the `Confetti` record's eight clips `CON1`–`CON8`, and it plays sound **`0x43`
  `DIEXPLOS`** (`0x430017`–`0x43001B`). §2.10.d called `0x42FFB0` "the death clip [H]";
  that is withdrawn.
- **Our engine's defect [V, `engine/contact.py`]:** `step_dying` freezes the body at
  `DEATH_LIFE_LOST_AT` (correct, §2.22.b) but keeps drawing `OHNO` (`hurt_clip`, advanced
  every tick, wrapped by the renderer) until the respawn 164 ticks later, and spawns no
  burst. The fix is to hide the hero and spawn the burst at the life-loss tick (§2.22.g).

#### §2.22.b The death state machine, per tick [V unless marked]

Tick T is the tick of the killing contact. In the original the hurt routine (`0x412E30`,
called from the contact loop at `0x41009A`) and the pit test (`0x4101B4`–`0x41025A`) run
**inside** the hero update before the timer decrement at `0x41025F`, so the timer reads 299
at the end of tick T and **250 at T + 49** [V by code order]. (The other killers —
`Flue`/`Slim`/`Boul` via `0x412E30`, `Airs`/`Forc` writing 300 directly, §2.10.d — run in
the entity updates `0x40EE50`, which the frame loop calls before the hero update
`0x40FB70` (`0x404C6F`, `0x404C74`), so they too see the decrement on tick T.)

| Ticks | Timer `0x59C708` | What happens | VA |
|---|---|---|---|
| T | 300 → 299 | contact: `0x59E938` := 1000 (input cleared while > 0, `0x4100D0`–`0x4100E7`), vy := −4.0, knockback ±2.5 px/tick, state `\|= 0x3` (airborne), sound `0x20` `OHNO`; pit: vy := −6.0, no knockback | `0x412E9F`–`0x412F3C`; `0x410216`–`0x410238` |
| T … T+48 | 299 … 251 | the hop: gravity +0.125/tick clamped at 6.0 (`0x410B27`–`0x410B50`), **no floor test** while the timer runs (`0x410D58`–`0x410D5F` jumps over the touchdown code), x moves by vx. Clip: `OHNO` (row 9, needs state `0x1`, set at T), drawn from pose 0 on tick T, +76/256 a tick, **6 poses → wraps every 20.2 ticks** | `0x411727` |
| **T+49** | **250** | state `\|= 0x10`; **`0x42FFB0(hero)`** (burst + confetti + `0x43`); hero flag `\|= 0x4` (**hidden**); helmet flag `0x52C570` := 0; **lives − 1** unless state `0x40000000`; lives = 0 sets `0x59E75C` | `0x4102AA`–`0x41030C` |
| T+49 … | 250 … | state `0x10`: input cleared (`0x40FBDE`–`0x40FBF8`) and vx = vy = 0 every tick (`0x410BD4`–`0x410BE4`) → **the hidden body stays where it was** | |
| T+149 | 150 | lives = 0 and credits = 0: game-over banner `0x427940(2)`; else transition `0x52C5F4` := −64 (only if it is 0) | `0x410272`–`0x4102A0` |
| T+149 … T+212 | | the transition counts −64 → 0 in `0x40F530` (`0x40F646`), which the frame loop calls after the hero update (`0x404C79`) → reaches 0 on **T+212** and rebuilds the level (`0x40F65D` → `0x40F670`) [derived: 1 + 63 same-tick increments] | `0x40F605`–`0x40F65D` |

- **Camera [V tests, derived effect].** The camera code `0x4120B2`–`0x4122B7` tests state
  `0x80`, `0x20` and `0x40` only — nothing about death. It follows the hero's point as on
  any tick: up and down with the hop, then still from T+49 because the hidden body is
  frozen. The burst therefore plays in a still view.
  **Pit death, camera (FL92) [V rule, derived effect].** The camera code sits in the **same
  function** as the pit test (the hero update `0x40FB70`, whose only `ret` is `0x41239A`;
  no other prologue between `0x40FB70` and `0x4122B7`), after the move, so each tick runs
  pit test → gravity + move → camera. While the hero is below the view the camera
  neither follows nor stops: its target (feet − 160 + bias) points below the clamp
  C = plane `+0x32` = height_px − 240, the clamp wins every tick (`0x4122A3`–`0x4122B7`)
  and the camera top stays **exactly on C** through the fall, the hop and the frozen
  phase to T+212. Arithmetic: the trigger needs feet − C > 300 (§2.10.d); the body then
  rises 140.875 px (49 moves) and is frozen at feet − C = 160.1…165.1, which is still
  ≥ 160, so the target (C − bias − feet + 160 ≤ 0 for bias ≥ 0) never points up; only
  Page Up (bias −40) can lift the camera, by easing toward target +35…+40 px
  (≤ 2.5 px/tick speed, 0.25 px/tick² from rest, 0.75 on reversing) [derived]. The
  clamp rewrites only the camera top (`0x412281`–`0x4122B7`); the speed `0x59E78C`
  keeps its stored, negative value (its target at the trigger is ≈ −8.75 px/tick, the
  speed itself lags it) and the 16.16 accumulator is re-seeded from the clamped integer
  at the next tick (`0x4121D7`–`0x4121EA`), so only a Page Up reversal would start from
  that stored speed [V code, effect H].
- **The fade [V counter, V arithmetic, H look] (FL92: read in full).** The only darkening
  is the 64-tick transition from T+149 (the same counter as §2.20.d's fade-in, run
  negative), `0x52C5F4` := −64 at T+149 only if it is 0 (`0x410272`–`0x4102A0`, after the
  burst at T+49: **100 ticks** later), then evaluated −64 … −1 in `0x40F530`, the first on
  tick T+149 itself, so the rebuild is on **T+212** (`0x40F646`–`0x40F65D`), **163 ticks
  after the burst** [V]. The picture is the dissolve `0x4055C0` (§2.38.b: `esi` = −counter,
  a mask pixel is drawn when `rand & 63 < esi`, `0x4055E7`–`0x4055FF`, `0x405657`–`0x405666`;
  the same routine as the fade-in, `esi` = 64 − counter there): the share kept falls from
  64/64 to 1/64 over the 64 ticks, then `0x405990` fills (black [H], §2.38.b) on the
  rebuild tick [V arithmetic, H look]. The last life holds the game-over banner instead of
  the transition when both `0x59F160` and the lives are 0 (`0x410279`–`0x410295`). So the
  burst plays **100 ticks in a clear view** and its confetti is dissolved with the scene
  from T+149 (the particles' median return to the spawn height is 104 ticks, above). **The
  original's T+149 dissolve is not in the engine** (confirmed: `fade_eval`/`transition`
  are driven only by `step_exit_run`, the `Exit` run; a death respawns with no
  dissolve-out and then fades in, `entry.fade`). On the last life
  (`0x59E75C` set) `0x40F613`–`0x40F63D` also scales a volume by the counter, a music fade
  [H: the conditions in `ecx`/`edx`/`esi` were not traced].
- **What clears the hidden flag [V] (FL48).** The rebuild `0x40F670`'s hero build stores `0x59F258` := 0
  (`0x40F8FD`), which clears `0x4`; the same build zeroes the timers and the spin flags and rebuilds every
  placed object (§2.31).
- **Dead branch [derived].** Row 9 keeps `PLOP` and sets flag `0x4` if the hero's *own*
  clip is `PLOP` (`0x4116FE`–`0x411722`). Nothing sets `PLOP` on the hero (`0x42FFD0` sets it
  on the child, `0x422054` on another actor), so on the hero that branch never runs.

#### §2.22.c The burst `0x42FFB0` [V unless marked]

Two children are allocated with `0x412800(hero, 0)`, which takes a slot in the second entity
bank (`0x59E768`, slots `0x21`–`0x40`, a parented spawn never takes the top three) and copies
the parent's record pointer, integer x/y (`+0x3C`/`+0x40`), plane `+0x5E`, depth `+0x60`
and `+0x62`; flags `+0x58` start at 0, so the children are **not mirrored**
(`0x4128D4`–`0x412941`).

1. **The `PLOP` sprite.** Child 1 is forced to clip **`PLOP`** of the hero's record
   (`0x416140(e, 'PLOP')`, `0x42FFD0`–`0x42FFDB`): `MAIN` record 0 `Hero`, `PLOP` =
   **5 poses at rate 70**, box (−20, −20, 20, 10) [M, `clips.py`]. Update `0x42FD20`:
   advance (`0x4161B0`), and when the clip wraps release the entity (`0x412B80`). Draw
   handler `+0x1C` = 0 (the default clip draw) [V store at `0x412986`; that 0 means the
   default path is H]. `+0x62` := 3. It wraps on its **19th** advance (70 × 19 = 1330 ≥
   5 × 256) → visible **18 ticks**, T+50 … T+67 [derived; an entity created during the hero
   update is first updated and drawn on the next tick because the draw mask is rebuilt in
   `0x40EE50` (`0x40EF89`–`0x40EF90`), which runs before the hero update].
2. **Sound `0x43` (`DIEXPLOS`)** with entity 0 (no position) (`0x430017`–`0x43001B`).
3. **The confetti.** Child 2: update `0x430180`, draw `0x430210`, `+0x62` := 3. Origin
   X = child x − 12, Y = child y − 10 (`0x430034`–`0x43004C`). For each of **6** blocks
   (`0x430037` count 6, pointers at `+0x80`) a 264-byte particle block is taken from a
   **32-block global pool** (`0x412D10`: bitmask `0x52C5AC`, blocks at `0x499778`, stride
   `0x108`) and linked to the entity (`+0x0C`); a full pool skips that block. Each block
   holds **16 particles** of four 16.16 words (x, y, vx, vy) after an 8-byte header.
   **96 particles** when the pool has 6 free blocks [derived].
4. **Per particle, in `0x43AAD0` call order** (`0x430091`–`0x430132`):
   1. x = (X + (rand & 15)) << 16 → x ∈ [hero x − 12, hero x + 3];
   2. y = (Y − (rand & 15)) << 16 → y ∈ [hero y − 25, hero y − 10];
   3. vx_raw = rand & 31;
   4. vy = 0x14000 − ((rand & 63) << 13) → vy ∈ [−6.625, +1.25] in steps of 0.125;
   5. if vx_raw < 10 and vy > −3.0: vy −= 2.0 (`0x4300E0`–`0x4300F6`);
   6. if bit 0 of rand: vx_raw = −vx_raw (`0x4300FA`–`0x430108`);
   7. (with `0x46441C` ≠ 0, vy × 5/4 — `0x46441C` is 0 in the file and never stored, §2.12.d);
   8. vx = vx_raw << 13 → |vx| ∈ {0, 0.125, …, 3.875}.
   Then **16 frame counters** (words at `+0xA4`, shared by particle k of every block) :=
   rand & 7 (`0x430147`–`0x430167`). **496 draws** of `0x43AAD0` in all [derived].
5. **The random source [V].** `0x43AAD0` is the C runtime's `rand()`: the per-thread
   state at `[_getptd()+0x14]` (`0x43CE60`) becomes state × 214013 + 2531011, and the
   result is (state >> 16) & 0x7FFF (`0x43AAD5`–`0x43AAFB`). Who seeds it is still open
   (Q66), so the burst's exact particles are not reproducible [H].
6. **Update `0x430180`, per tick, per particle [V]:** vy += **0x1000 (1/16 px/tick²)**
   (0x1600 with `0x46441C` ≠ 0), then x += vx, y += vy (`0x4301BA`–`0x4301DC`); then each
   of the 16 frame counters steps 0 → 9 → 0 (`0x4301E1`–`0x430203`). No collision, no
   lifetime counter.
7. **Draw `0x430210` [V].** Particle k of block b uses the sprite pair at
   `0x59E7D8 + 4 × (10 c + (frame_k & 0xFE))`, c = (5 − b − k) mod 8 (the start value 60
   − 10 b, then −10 per particle with 0 → 70, `0x430254`–`0x43028F`, `0x4302E5`–`0x4302FD`);
   that table is filled at every level build from the `Confetti` record (string
   `0x464B64`), clips **`CON1`…`CON8`** in that order, poses 0–4, as (sprite, sprite
   attribute) pairs (`0x40F7ED`–`0x40F854`; tags at `0x40F68B`–`0x40F6D1`) → **pose =
   frame_k >> 1, a 5-pose cycle of 10 ticks, 2 ticks per pose**. `MAIN` `Confetti` is
   record 10, eight clips of 5 poses [M, `clips.py`]; the clips' own rates (70–85) are not
   used. Each particle is drawn at (x >> 16, y >> 16) on the hero's plane with the child's
   depth key (`0x416920` of the child, i.e. the hero's `+0x60`) in the top byte of the
   attribute word and 20000 as the last argument of `0x40AA70` [V; meaning of 20000 H].
8. **End of life [V code, H meaning].** The draw sets a flag when any `0x40AA70` call
   returns non-zero; if none did, the entity is released (`0x430303`–`0x430310`). Reading a
   non-zero return as "on screen" is [H]. The level rebuild at T+212 clears whatever is left
   [H].

**What it looks like [derived from the model, `burst.py`].** 88 % of the particles start
upward (vy₀ < 0); the median particle rises 83 px, the fastest 348 px (above a 240-px view);
the median particle is back at its spawn height 104 ticks after the burst (range 1–212).
Spread after 50 ticks: y from −252 to +142 px around the spawn, |x| up to 194 px; after 100
ticks |x| up to 388 px. A fountain that covers the whole view and is still in flight when
the transition starts 100 ticks later.

#### §2.22.d Death kinds [V unless marked]

| Kind | Entry | `OHNO` + hop | Burst (`PLOP`, confetti, `0x43`) | Life taken | Where the burst is |
|---|---|---|---|---|---|
| Enemy contact without the helmet (`Henchlemming`; `Flue` 16, `Slim` 22, `Boul` 59 via `0x412E30`) | timer 300, vy −4.0, knockback ±2.5 | yes | yes, T+49 | T+49 | the hop's point: **42.9 px above** the contact y [derived: Σ(−4 + 0.125 n), n = 1…49 — 49 moves, T … T+48; at T+49 vy is zeroed before the move] and up to 122.5 px sideways (49 ticks × 2.5) [derived; walls stop x via the normal collision, H] |
| Pit: feet − camera top > 240 + 60 (strict), vy ≥ 0, not water, not `BONUS` | timer 300, vy −6.0, no knockback | yes | yes, T+49 | T+49 | **140.875 px above** the pit trigger point [derived: Σ(−6 + 0.125 n), n = 1…49 = −140.875 exactly]. The camera is pinned on its bottom clamp C = height_px − 240 for the whole fall and hop (§2.22.b, FL92), so the trigger is feet = height_px + 61…66 and the burst point is **160.1…165.1 px below the view top, 74.9…79.9 px above the view bottom: on screen, not clamped to the edge** [derived from V code; no recording of a pit death exists] |
| `Airs` (7) / `Forc` (8): direct timer 300 (`0x41BE99`, `0x41C0F2`, `0x41C3E3`) | timer 300; their vy not read [H] | yes | yes, T+49 | T+49 | the hero's point at T+49 |
| Water (state `0x200`, the `Water` handler) | none: when the feet are 30 px below the view (`0x41011A`–`0x410126`) the life is taken at once (`0x410160`–`0x410166`) and the transition starts (`0x4101A5`) | no (clip `DROW`, row 6) | **no** | at once | — |
| A pit in a `BONUS` world | the level ends and returns to `MAP` (`0x4101D3`–`0x41020A`) | no | no | no | — |

The burst and the hiding belong to the timer's 250 branch in the hero update, so **every
death that sets the timer gets them, whatever set it** [V]. The `DROWN` sound is not on the
hero's death path; where it is played belongs to the sound-table work (FL31) [H].

#### §2.22.e The recordings next to the code [M unless marked]

- **Original footage contains no hero death.** The console capture (`gameplay trimmed.mp4`,
  1920 × 1080, 59.94 fps, 398.9 s) was scanned at 10 frames/s for a mean luma below 25 (a
  death always ends in the transition to black): 10 dark spans (5.2, 59.3, 133.8, 135.6,
  142.0, 215.0, 281.4, 331.2, 333.3, 339.8 s); the ones before them were inspected — level
  exits (`LEVEL COMPLETE`, an `EXIT` walk), the password screen and the game start, **no
  death**. The Lomax+ clip `video_A` (6.6 s) shows jumps only. So the tick of the burst,
  the particle count and the spread are **code-only** here; a retail recording of one death
  is the open item of Q69.
- **Our `playtest_video.webm` (60 fps, engine before this fix).** The hop starts at ≈ 4.3 s;
  the hero is visible in the air in every sampled frame (0.2 s apart) until 8.2 s and the
  view is black at 8.4 s; no burst. ≈ 4.0 s (≈ 240 frames) from the hit to black against
  the code's 212 ticks — the capture's tick rate was not measured, so this is not reported
  as a disagreement.

#### §2.22.f Constants (D5)

| Name | Value | VA | Grade |
|---|---|---|---|
| burst tick (timer value) | 250 (T+49 in the original's order) | `0x4102AF` | V |
| hero hidden flag | entity flag `0x4` on `0x59F258`, set at the burst; draw skip | `0x4102D5`, `0x40F17D`–`0x40F184` | V |
| frozen body | state `0x10`: vx = vy = 0, input cleared | `0x4102C0`, `0x410BD9`, `0x40FBE3` | V |
| `OHNO` | 6 poses, rate 76, looped | `0x411727`; `MAIN` `Hero` | V / M |
| `PLOP` | `Hero` record, 5 poses, rate 70, once, released on wrap | `0x42FFD0`, `0x42FD20` | V / M |
| confetti blocks × particles | 6 × 16 = 96 (pool 32 blocks) | `0x430037`, `0x43007D`, `0x412D10` | V |
| spawn box | x + [−12, +3], y + [−25, −10] | `0x43003F`, `0x430049`, `0x430097`, `0x4300B3` | V |
| vx | ±(rand & 31) / 8 px/tick | `0x4300C4`, `0x4300FF`, `0x43012B` | V |
| vy₀ | 1.25 − (rand & 63) / 8; −2.0 if vx_raw < 10 and vy > −3.0 | `0x4300C7`–`0x4300F6` | V |
| gravity | 1/16 px/tick², applied before the move | `0x430186`, `0x4301C7` | V |
| frame counter | rand & 7, cycle 0…9, pose = counter >> 1 | `0x43015E`, `0x4301ED`–`0x4301FC` | V |
| clip of particle (b, k) | `CON`(1 + (5 − b − k) mod 8) | `0x430254`–`0x43028F`, `0x40F68B`–`0x40F6D1` | V |
| sound | `0x43` (`DIEXPLOS`) at the burst, `0x20` (`OHNO`) at the hit | `0x43001B`, `0x412ECC`, `0x410238` | V |
| rand | MSVC `rand()`, ×214013 + 2531011, (s >> 16) & 0x7FFF | `0x43AAD0` | V (seed H) |

#### §2.22.g Builder list (FL32 build card) with `[H]` fallbacks

Engine scope: the death that `step_dying` already runs (FL15 contact). No engine code is in
this card.

1. **Fields.** `Player.hidden: bool` (default False) and `GameState.death_burst:
   DeathBurst | None` with `origin` (x, y ints), `plop_pos` (8.8 pose position, or None
   once released), `particles` (list of 6 lists of 16 `[x, y, vx, vy]` 16.16 ints; a list
   may be empty), `frames` (16 ints) and `alive`. Put all of them in `Snapshot`/`restore`
   with defaults so older snapshots load, and in the `solve` dedupe key while a burst is
   alive (or exclude the burst there, it is gameplay-neutral [derived]).
2. **Trigger.** In `step_dying`'s existing `death_timer == DEATH_LIFE_LOST_AT` branch (the
   tick of the life loss, already there): `player.hidden = True`, clear `hurt_clip`
   (so no pose is advanced or drawn), spawn the burst at the hero's point (the point the
   clip boxes are relative to, `_feet(player)`), append sound event `0x43`. Keep the
   existing freeze. **Do not** shift the engine's death tick numbering in this card: the
   engine starts counting the tick after the contact, so its burst lands on T+50 against
   the original's T+49 (recorded, not changed).
3. **Spawn.** The §2.22.c item 4 sequence with `state.rand` as the source (496 draws), in
   that order. [H] fallback: the original seed is unknown, any deterministic source is
   acceptable; a full particle pool never happens in the engine, so always 6 blocks.
4. **Per tick** (before the hero update, like the entity bank; first update on the tick
   after the spawn): `plop_pos += 70`, release when it reaches 5 × 256; every particle
   vy += 0x1000, x += vx, y += vy; counters 0…9 cyclic.
5. **Draw.** Skip the hero while `hidden`. `PLOP` from `MAIN` `Hero` at the origin, pose
   `plop_pos >> 8`, not mirrored, at the hero's depth. Each particle: `Confetti` clip
   `CON`(1 + (5 − b − k) mod 8), pose `frames[k] >> 1`, at (x >> 16, y >> 16), same depth.
   Particles and `PLOP` first drawn the tick after the spawn [derived]. Art is read from
   the user's `MAIN.WLD` at run time only.
6. **End.** Drop the particle set when no particle is inside the view (the H reading of
   §2.22.c item 8) or at the respawn, whichever is first; `respawn()` clears
   `player.hidden` and `death_burst`.
7. **The pit (FIX-T, 2026-12-15) [V rule, H trigger].** The engine's pit used to be an
   instant life loss plus respawn at the plane bottom (`_check_fail`), so a fall showed no
   `OHNO` hop and no burst and the respawn's black-out began at once (reproduced on level
   0.0: hero falls out of the view, next tick the screen is black). `_check_fail` now only
   *starts* the death of §2.22.d (timer 300, `hurt_timer` 1000, `PIT_VY` −6.0, no knockback,
   sound `0x20`) and `step_dying` plays it as for a contact death: the burst and the life
   loss at the same tick as an enemy death (50 ticks after the fall), respawn after 214,
   so the black-out follows the burst. The burst point is 140.6 px above the trigger feet
   (50 moves of −6.0 + 0.125 n; §2.22.d's 140.9 is 49 moves, the engine's recorded ±1 tick).
   **FIX-T2 (2026-12-15) [V rule, H look]:** the trigger is now the original's: `_check_fail`
   fires when `floor(feet_y) − camera.cam_y > 300` and `vy ≥ 0`, with the camera the previous
   tick left (the check runs before `camera.update`), so on a normal fall it is the first tick
   with feet ≥ `height_px` + 61 (61…66; the camera stays on `height_px − 240` to the respawn,
   checked on a synthetic level with H = 640 and on level 0.0). Below the plane `_resolve_y`
   no longer lands the hero on the off-map solid (the probe finds no floor, §2.22.d), so the
   fall is free. The burst point and the burst's position on screen follow (160…165 px below
   the view top). **The black-out is the original's too, for a pit death only:** at timer 150
   (100 ticks after the burst) `transition` := −64, evaluated −64…−1 through the existing
   `step_exit_run` / `apply_exit_fade` (the Exit's fade; which mask value is black stays [H]),
   and the respawn is the end of the counter, 163 ticks after the burst (one tick before the
   engine's 164 for a contact death, which is unchanged and has no dissolve [H]: its frames
   are pinned). The last life shows the game-over banner and no dissolve. Not verified: no
   recording of a pit death exists (§2.22.e).
   The camera while the hero is below the view is pinned on the clamp (Q45 residual answered).

**Known-answer tests (synthetic level, no game bytes).**
- Contact at engine tick T (no helmet): `hurt_clip == "OHNO"` and the hero drawn on
  T+1 … T+49; on **T+50** (timer 250) lives − 1, `player.hidden`, a burst with **6 × 16 = 96**
  particles, sound event `0x43` once; the hero is not drawn on any tick from T+50 until the
  respawn, and `hurt_clip` is `""` from T+50 (**no `OHNO` pose after the burst**).
- `OHNO` wraps exactly **twice** before the burst (pose position 76 n crosses 1536 at n = 21
  and 3072 at n = 41).
- `PLOP` visible for 18 ticks (released on its 19th advance).
- With a scripted rand returning 0 for every draw: every particle starts at (X, Y) =
  (x − 12, y − 10) with vx_raw 0 → vy₀ = 1.25 − 2.0 = **−0.75** (the slow-centre rule),
  vx = 0; after one tick vy = −0.6875 and y = Y − 0.6875. With rand returning 0x7FFF: x =
  X + 15, y = Y − 15, vx = −3.875 (bit 0 set → negated), vy₀ = 1.25 − 7.875 = −6.625 (rule
  not applied: vx_raw = 31), frame counters 7.
- `Snapshot` round-trip in the middle of a burst restores the same particles and the same
  next 10 ticks.

#### §2.22.h What stays open

Q69: a retail recording of one death (burst tick against the hit, particle count, look),
the meaning of `0x40AA70`'s return and of its 20000 argument, the store that clears the
hero's `0x4` at the rebuild, the vy of the `Airs`/`Forc` deaths, the `rand()` seed (Q66),
and whether the music fade of `0x40F613` fires on every last-life death.

### 2.23 What a defeated enemy becomes: the freed `Classic` lemming, the HUD thumbs-up and the coin (2026-12-05, FL33)

The maintainer's playtest (item 1): "a defeated enemy should spawn a Lemming, increase the
Lemmings counter and spawn a coin", with a recording of the original. This section answers
Q70 from `LOMAX.EXE` (static, read-only) and that recording. It extends §2.12.a, §2.13.g and
§2.14.h, which already list the counter writes of `0x42CD00`; what is new is the freed
lemming's own update `0x42CE30`, the HUD's thumbs-up pose, the exact coin rule, the corpse's
sparkles and the 50-lemming consequence. Grades: **[V]** read from the code at the cited VAs;
**[M]** measured this session (the user's install or the recording); **[derived]** computed
from [V]/[M]; **[H]** a hypothesis. No sprite, frame, sample or hash is in this repository.

**Reproduce** (scratch, outside the repository, not committed):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl33/lomax.asm
awk '/^  42cd00:/,/^  42d0d0:/' /tmp/fl33/lomax.asm     # 0x42CD00 (defeat) + 0x42CE30 (the freed lemming's update)
awk '/^  430320:/,/^  430690:/' /tmp/fl33/lomax.asm     # the corpse (PLOP) and its sparkle child 0x4304D0 / 0x430580
awk '/^  42a5c5:/,/^  42a601:/' /tmp/fl33/lomax.asm     # HUD draw 6: Display DREI, pose 1 while 0x52C700 > 0
env PYTHONPATH=src python3 clipdump.py "$LOMAX_GAME_DIR" MAIN Classic Display:DREI Lemming Hero:PLOP Hero:OHNO Display:EINS
ffmpeg -i defeat_lemming_original.webm -vsync 0 -start_number 0 g/%04d.jpg   # 144 frames; pts via ffprobe frame=pts_time
```

`clipdump.py` is a read-only scratch probe over the repository's own `NMY`/`ANIM` decoders; it
reproduced six known answers before its numbers were used (`Hero` `PLOP` 5 poses rate 70, `OHNO`
6/76, `Lemming` `PLOP` 5/92, `Display` `EINS`'s three keyframes, flags and offsets, `MEDIEVAL`
`Henchlemming` `STAY` rate 40) [M].

#### §2.23.a Verdict

- **Yes: a defeat spawns a freed lemming, and it is a real entity [V].** `0x42CD00` creates a
  child entity from `MAIN`'s `Classic` record (string `0x466984`), clip **`CLA1`**, update
  **`0x42CE30`**. It jumps out of the enemy (vy −4.0), lands, **walks away at 2.5 px/tick** for
  40–103 ground ticks, hopping over steps and off ledges, then jumps once more and **floats
  down with an umbrella** (`CLA6`), in front of the scenery and through the floors, until the
  despawn window releases it. It is harmless and cannot be hit or collected.
- **The HUD counter and the thumbs-up change on the kill tick [V].** `0x42CD00` adds 1 to
  `0x52C5A8` and sets `0x52C700` := 60; the HUD draws `Display` **`DREI` keyframe 1 (the
  thumbs-up)** while `0x52C700` > 0 and decrements it once per draw, i.e. once per logic tick →
  **60 ticks** of thumbs-up, restarted (not extended) by every kill. Nothing waits for the
  lemming to arrive anywhere: the lemming never goes to the HUD.
- **The coin is the ordinary bouncing coin of §2.16.e [V]**, created at the enemy only when
  the enemy's integer x is odd, with vy −6.0 and vx two thirds of the lemming's.
- **The enemy itself** becomes `MAIN` `Lemming` `PLOP` (the white star burst, ≈ 14 ticks) plus
  32 drifting sparkles from `Lemming` `EINS`/`ZWEI`/`DREI` (§2.23.e) and is gone for good.
- **The recording agrees [M]** (§2.23.g): counter, thumbs-up, burst and lemming in the same
  frame; thumbs-up for 59–62 ticks; the lemming walks right at ≈ 2.4 px/tick, hops off the
  platform edge and walks on; the coin is picked up 52 ticks after the kill.
- **Our engine [FL36, `engine/lemming.py`, `engine/hits.py` `kill_enemy`, `engine/hud.py`]:**
  a defeat spawns the freed lemming (`FreedLemming`, `GameState.freed`, in `Snapshot`) with its
  two sounds, for odd x a real `moneybag.Coin` (the coin counter moves on pickup, not on the
  kill), the `PLOP` corpse and the 32 sparkles; `step_freed` runs the §2.23.c update before the
  hits (a lemming made on tick K first updates on K + 1); the HUD shows the live counter mod 100
  and `Display` `DREI` keyframe 1 while `flash_timer` > 0 (decremented once per tick in
  `GameState.tick`). [H]: the walk count and the sparkles draw from the module's own stream
  `LEMMING_SEED` (Q66), the 61-slot pool counts lemmings + coins + `Ufos` bugs, the despawn test
  runs every tick, sparkle blocks are released when none of their particles is within 16 px of the
  view, the 16 sparkle counters are shared by both blocks (145 draws), the kill coin (made inside
  the hit pass) updates on the kill tick, and a pickup of that coin is booked under `bags` in
  `coin_sources`. The 50th lemming sets `bonus_flag` only; the bonus section is not modelled. The
  builder list is §2.23.i.

#### §2.23.b The defeat call, in order (`0x42CD00`, called with the enemy) [V]

All eight enemy handlers end a defeat with the same three steps: `0x42CD00(self)`,
`0x430320(self)`, then y −= 10 (the `Henchlemming` at `0x42DDF4`–`0x42DE0B`; also `0x42E06F`,
`0x42E386`, `0x42E5C8`, and the other four callers of §2.12.a). The `Henchlemming` takes them
on the first tick its hit test `0x413E40` is true; some other kinds need an earlier hit state
first (e.g. `0x42E256`–`0x42E2DF`, out of scope here). `0x413E40` is true for a `SPIN`/`TUMB`
overlap **or** a projectile's `0x20000` mark, and the `Henchlemming` does not look at which: **every defeat kind (spin, helmet, tumble) gives the same lemming, counter,
thumbs-up, coin rule, corpse and sounds** [V]. A stomp is not a defeat (§2.13.g).

1. `esi` := `0x412800(enemy, "Classic")` — a child in the second slot bank that copies the
   enemy's x, y, plane, depth and class (§2.22.c); 0 when the pool is full (`0x42CD06`–`0x42CD14`).
2. enemy `+0x4` := 0: it never respawns within the life (`0x42CD18`; a death's rebuild re-creates it, §2.31).
3. `0x52C5A8` += 1; **at 50: bonus flag `0x59C718` := 1 and the counter := 0**
   (`0x42CD1B`–`0x42CD37`).
4. HUD flash `0x52C700` := **60** (a plain store: a second kill restarts it) (`0x42CD3C`).
5. **No child → return** (`0x42CD46`–`0x42CD48`): no lemming, **no sound and no coin**, though
   steps 2–4 have happened. (§2.14.h's "even if the `Classic` could not be created" holds for
   the counter only.)
6. The lemming: clip `CLA1` via `0x416140` (which clears flag `0x1`), then `+0x58` \|= `0x1`
   (**one-shot**: `0x4161B0` holds the last pose and reports the end every tick) \| `0x80000`
   ([H] meaning; the coin sets it too); update `+0x18` := `0x42CE30`; despawn class `+0x62` :=
   **1**; depth index `+0x60` := **1**; **y −= 2** (integer and 16.16 high word); **vy :=
   −4.0** (`0xFFFC0000`); **vx := hero vx `0x59F24C` / 2, truncated toward zero** (`cdq / sub /
   sar 1`), the hero's vx even for a helmet kill; mirrored (`0x8`) when vx < 0; `+0x80` := 1
   (airborne); `+0x84` := **7** (the squat count); `+0x88` := **40 + (rand & 63)** (the walk
   count; one `0x43AAD0` draw) (`0x42CD4E`–`0x42CDCB`).
7. Sounds, positioned at the lemming: **`0x43` `DIEXPLOS`** then **`0x39` `YIPPEE`**, both
   `0x40D5F0` one-shots without a lock (`0x42CDC5`–`0x42CDDC`).
8. **Coin when the enemy's integer x (`+0x3C`) is odd** (`0x42CDE4`–`0x42CDEA`): `coin` :=
   `0x42C240(enemy)` (§2.16.e: `Items` `COIN`, at the enemy's x and y − 16, pickup delay 40,
   class 2, depth 1); if created: the **lemming's** vx := vx + 0.5 when vx ≥ 0, else vx − 0.5
   (stored back, `0x42CE13`), coin vx := (2 · that) / 3 with C `idiv` (truncated toward zero),
   **coin vy := −6.0** (`0x42CDFB`–`0x42CE1E`). The mirror bit was set before this, so a
   lemming spawned with vx = 0 and a coin moves right at +0.5 but faces as it did (right,
   flags start at 0) until its next tick's `0x414750`.

#### §2.23.c The freed lemming per tick (`0x42CE30`) [V unless marked]

Fields: `+0x80` airborne, `+0x84` squat count, `+0x88` walk count, `+0x4C`/`+0x50` vx/vy
16.16, `+0x44`/`+0x48` x/y 16.16 (integer `+0x3C`/`+0x40` copied from the high words each move).
`F` = `0x413B90(plane, x, y, 4)` (the floor probe the coins use, §2.16.e; 20000 = none).
Every tick starts with `w` := `0x4161B0(self)` (advance; 1 when the clip wrapped or a one-shot
clip has ended) and ends with `0x414750(self)`: vx > 0 → not mirrored, vx < 0 → mirrored,
vx = 0 → unchanged.

1. **Airborne, walk count ≠ 0** (`0x42CE50`–`0x42CF6E`): vy += 0.25 (`0x4000`, **no cap**);
   x += vx; y += vy; `F` at the new point. **Landing** when vy ≥ 0, `F` ≠ none, y ≥ `F` and
   y − `F` < 8: y := `F`, vy := 0, airborne := 0; if the squat count ≠ 0 and the clip is `CLA1`
   → `CLA2`; **vx := −2.5 if mirrored, else +2.5** (`0xFFFD8000`/`0x28000`) — every landing
   resets the speed. Otherwise, when `w` and the clip is `CLA5` → `CLA4`. **No wall test in
   the air.**
2. **On the ground** (`0x42CF97`–`0x42D0B6`): x += vx (y unchanged); `F` at (x, y).
   - **Steep slope**: when the probe reports a steep cell (`0x52C4C8` = 2) and vx points up it
     (`0x52C5A4` ≠ 0 and vx > 0, or `0x52C5A4` = 0 and vx < 0; the slope-direction reading of
     `0x52C5A4` is [H]), vx := −vx and `F` := none (`0x42CFD1`–`0x42D004`).
   - Entity wall `0x4145D0(self, 40)` → vx := −vx (inert in L1: `0x4777D0` = 0, §2.13.e).
   - **`F` found and y − `F` < 8** (a floor at most 7 px above, or any distance below that the
     probe returns): walk count −= 1. **If it reaches 0 → the leave**: vy := −4.0, vx := vx / 2
     (truncated toward zero: ±2.5 → ±1.25), airborne := 1, clip `CLA1`, flag `0x1`
     (one-shot) (`0x42D06B`–`0x42D09B`); y is not snapped on that tick. Otherwise: squat count
     > 0 → squat count −= 1 (the clip stays `CLA2`), else clip `CLA3` (the walk); **y := `F`**.
   - **Else (no floor, a step ≥ 8 px up, or the steep turn)**: the **hop**: vy := **−3.0**,
     airborne := 1, clip `CLA5` (`0x42D0A0`–`0x42D0B6`).
3. **Airborne, walk count = 0 — the leave** (`0x42CEA9`–`0x42CEF3`): the same move as item 1,
   **without any landing test**; when `w` and the clip is `CLA1` (its 20-tick one-shot ended):
   clip **`CLA6`** and depth index `+0x60` := **3**; then, every tick the clip is `CLA6`:
   **vy := +1.75** (`0x1C000`) and flag `0x80000` cleared. So the next tick adds 0.25 and moves
   **2.0 px/tick down**, x drifting at the halved ±1.25 px/tick, through every floor.
4. **End of life**: no timer and no removal in `0x42CE30`–`0x42D0CB` [V by scan]. Despawn
   class 1 (§2.13.f) releases it outside camera x − 160 … x + 480, y − 110 … y + 350. Floating
   down from the middle of the view (y − cam y ≈ 120) it is released ≈ 115 ticks after the
   umbrella opens [derived]. Created from no placement, it never comes back.
5. **No contact, no sound [V by scan].** No `0x414390`/`0x413E40` call, no `0x20`/`0x10000`
   flag, no request in `0x42CE30`–`0x42D0CB`: it neither hurts, blocks, nor gives anything.

**Timeline on flat ground, from the kill tick K [derived; first update on K+1, H]:** jump from
the enemy's y − 2 with vy −4.0: apex 32 px above the floor at K+16, landing at **K+32**
(Σ(−4 + 0.25 n) ≥ 2 first at n = 32). `CLA1` ended at K+20 and holds its last pose until the
landing sets `CLA2`. `CLA2` for the landing tick + 7 ground ticks, then `CLA3` (10 poses,
rate 72: a 36-tick step cycle). Walk **2.5 × N px, N = 40…103 ground ticks → 100–257.5 px**,
plus any hops. The leave: 20 ticks of `CLA1` rising 30 px to its apex at tick 16 and back to
27.5 px above the floor at tick 20, then `CLA6` down at 2.0 px/tick.

#### §2.23.d The clips (`MAIN` record 12 `Classic`, 6 clips) [M, `clipdump.py`]

| Clip | Role (code [V]; look [M] from a scratch render) | Keyframes / poses | Rate | Ticks | Sprite sizes |
|---|---|---|---|---|---|
| `CLA1` | spawn and leave jump, one-shot; arms spread, rising | 5 / 5 | 64 | 20 (one-shot) | 40–52 × 45–60 |
| `CLA2` | landing squat (first 8 ground ticks) | 1 / 1 | 64 | — | 52 × 34 |
| `CLA3` | walk, loop | 10 / 10 | 72 | 35.6 per loop | 40–60 × 31–38 |
| `CLA4` | hop, after `CLA5` ends, loop | 4 / 4 | 64 | 16 per loop | 44 × 60–62 |
| `CLA5` | hop take-off | 6 / 6 | 64 | 24 to the switch | 40–44 × 43–53 |
| `CLA6` | the leave: floating down under an **umbrella**, loop; each pose = body (sprite chunk `0x58`, 32–36 × 63–66) + umbrella layer (chunk `0x59`, 32 × 13–16 at dy −70) | 24 / 12 | 64 | 48 per loop | — |

Offsets put the feet at the entity's y (dy −30…−62, the body above the origin). The in-game
colours are green hair and a purple robe (the recording); the repository's `anim-clip` render
picks another palette slot (red hair), so the slot is the draw path's, not the data's (Q53).
"Umbrella" is the reading of the `CLA6` layer, an image-level observation [M]; the recording
ends before a leave.

The HUD: `MAIN` `Display` `DREI` = 2 keyframes / 2 poses, both 24 × 21 at (−11, −29), sprite
chunk `0x4B`: keyframe 0 the idle figure, keyframe 1 the **thumbs-up** (raised right hand) [M].

#### §2.23.e The enemy's corpse: `PLOP` and the sparkles (`0x430320`) [V unless marked]

- The enemy entity itself becomes `MAIN` `Lemming` (string `0x464B70`) clip **`PLOP`** (5 poses,
  rate 92: wraps on its 14th advance → **≈ 14 ticks** [M + derived]), update `0x42FD20`
  (advance, release on wrap), flags `&= 0xFFD6FFC7` (no longer harmful, hittable or mirrored),
  clip lines 20000/−20000, class 3, depth index 1; the caller then moves it 10 px up. This is
  the white star burst in the recording.
  **Mirror flags (FIX-Q) [M]:** the 10 keyframes are 5 poses of 2 layers, both the *same*
  sprite frame, a left half-star with a flat right edge; the first layer of each pose has
  flags `0x718` (`0x08` + `0x10`), the second `0x780` (`0x80`). The first is drawn mirrored in
  place (columns and rows reversed, `dx`/`dy` unchanged): its flat edge then lands in the
  column next to the other's, a whole star. Ignoring the flags drew two cut half-stars (the
  maintainer's "boom cut on the right edge"). The same holds for `Hero` `PLOP` (§2.22.c). Other
  `MAIN` clips with `0x08`/`0x10` keyframes: `Hero` `STA2` and `Items` `STAR` (Q89).
- **Sparkles**: a child (`0x412800(corpse, 0)`, class 3 and depth 1 copied) with update
  `0x4304D0` and draw `0x430580` takes **2 particle blocks** from the 32-block pool of
  `0x412D10` (a full pool skips a block) with **16 particles** each (`0x4303B1`, `0x4303EA`).
  Per particle, in `0x43AAD0` order: x = corpse x − 12 + (rand & 15); y = corpse y −
  (rand & 15) (the y before the −10); **vx = ((rand & 15) − 8) · 0.1875 + hero vx / 2**;
  **vy = −(20 + (rand & 31)) · 0.09375** → −1.875 … −4.78 px/tick (`0x4303FE`–`0x430483`).
  Then 16 frame counters := rand & 15 (`0x4304A2`–`0x4304BE`). **145 `rand()` draws per
  defeat** with the lemming's walk count [derived: 1 + 32 × 4 + 16].
- Per tick (`0x4304D0`): vx moves toward 0 by 1/256 (`0x413A80(vx, 0, 0x100)`), **vy +=
  0.09375** (`0x1800`; `0x2400` when `0x46441C` ≠ 0), x += vx, y += vy, every counter + 1. No
  collision.
- Draw (`0x430580`): particle k of a block uses the sprite pair at `0x52C600` for set
  (DREI, ZWEI, EINS)[k mod 3] and **pose (counter >> 1) & 7** (8 poses, 2 ticks each); the table
  is filled at each level build from `Lemming` clips `EINS`, `ZWEI`, `DREI` (8 poses each)
  (`0x40F77A`–`0x40F7EB`). Depth key = the child's (index 1). Released by `0x412C50` when no
  particle's `0x40AA70` call returned non-zero (off-screen is the reading [H], as §2.22.c).

#### §2.23.f The counter, the thumbs-up and the 50-lemming bonus [V unless marked]

- **When**: the counter `0x52C5A8` changes inside the enemy's update, on the kill tick, before
  the lemming has moved. The HUD (draw 1 of §2.12.d) shows it mod 100 the same tick.
- **Thumbs-up**: HUD draw 6 (`0x42A5C5`–`0x42A5F9`) forces `DREI` and, when `0x52C700` ≠ 0,
  decrements it and draws keyframe 1. Entity draws run in `0x40F040`, which the frame loop calls
  **once per logic tick** (inside the catch-up loop with `0x461C8C` = 1, which the blit routines read —
  "pixels skipped" is [H] — and once after it, `0x404C5B`–`0x404CA6`; the draw handler is called
  at `0x40F396` either way), so the timer counts ticks, not frames: **thumbs-up on the
  kill tick and the next 59** (60 draws), idle from K+60 [derived]. No sound (no request in the
  HUD draw `0x42A390`–`0x42A77F` [V by scan]). A kill during the thumbs-up restarts it at 60.
- **Maximum**: the counter never holds 50: the 50th freed lemming sets the bonus flag and
  resets it to 0, so the HUD shows 0–49. The flag is latched: further kills count on from 0
  and a second 50 sets it again (no stacking). Counter and flag survive level loads (§2.12.c).
- **What the bonus flag does** (context; L1 has 8 enemies, so it cannot happen there):
  the `Finish` lift (update `0x42AD80`, §2.10.b) turns into `MAIN` `Bonus` clip `PART` with a
  `0x42B2D0(4)` star puff when the hero is on its plane within 100 px in x and up to 120 px
  below it (`0x42AEC9`–`0x42AF4F`), and the selector, at the next level change, clears the flag
  and loads section **0x15 = 21** with the sub-level of a counter `0x59F178` that cycles 0–4
  (`0x417C5A`–`0x417C8B`). The HUD box's `+0x70` := 0 while the flag is set (§2.12.d draw 4).
  "A bonus level reached through the end-of-section lift" is the reading [H].

#### §2.23.g The recording next to the code [M unless marked]

`defeat_lemming_original.webm`: 1706 × 933, VP9, **variable frame rate** (144 frames in
4.586 s, ≈ 31 fps), times from `ffprobe … frame=pts_time`, ticks = seconds × 60. Screen scale
≈ 3.67 px per game px (HUD digit centres 168 px apart against 184 − 138 = 46 game px). The
first 60 frames show a weapon-wheel selection and a pot; the defeat is a `SPIN` overlap.

| Event | Frame (t) | Ticks after the kill | Code |
|---|---|---|---|
| hero spinning into the crouched enemy; HUD "0", idle figure | 82 (2.632 s) | — | — |
| **HUD "1", thumbs-up, white `PLOP` burst at the enemy, the freed lemming visible behind the hero** | **83 (2.667 s)** | 0 (≤ 2) | all on the kill tick [V]; lemming and corpse at depth 148, behind the hero's 150 [V] |
| lemming rising above the hero, arms spread (`CLA1`) | 85–93 | 4–14 | vy −4.0 [V] |
| coin first visible, above the lemming, then falling | 91 (2.896 s) | ≈ 14 | spawned on the kill tick at vy −6.0 behind the hero and the lemming (depth 148) — hidden until it clears them [H] |
| lemming on the ground | by 104 (3.327 s) | ≈ 40 | K+32 on level ground [derived]; the spinning hero covers it from frame 86 to 102 and the floor may be lower, so this is not reported as a disagreement |
| coin touches the hero and vanishes; HUD coins "0" → "1" | 110 (3.535 s) | ≈ 52 | pickup allowed from K+40 [V] |
| last thumbs-up frame / first idle frame | 114 (3.653 s) / 115 (3.674 s) | **59.2–62.5** | **60** [V] |
| lemming walks right, hops off the platform edge, lands on the next platform, walks on | 104–143 | 40–114 | walk 2.5 px/tick, hop vy −3.0 at the ledge [V] |

- **Walking speed**: lemming centre 192 → 572 screen px between frames 110 and 134 (camera
  still: the background tower stays at x 300) = 103.5 game px in 0.722 s = 43.3 ticks →
  **≈ 2.4 px/tick** against the code's 2.5 (the centre is read by eye on changing poses, ± 15
  screen px) [M].
- **Size**: ≈ 135–150 screen px wide while walking → ≈ 37–41 game px, against `CLA3`'s 40–60 px
  sprites [M].
- **Sparkles**: small blue stars drift around the kill point for the rest of the capture
  (≈ 1 s) — the `0x430320` particles.
- **Not in the capture**: the lemming's leave (`CLA1` again, then `CLA6`), its release, a
  helmet or `TUMB` kill, a second kill during the thumbs-up.

**The 12 "hidden by design" placements of L1 (`slice`) [M]:** `Parallax` 1, `Music` 1, `Ufos`
1, `Generator` 4, `Pots` 3, `Start` 1 and the `Generator`-spawned `Henchlemming` at (1018, 320).
**No lemming is among them, and none can be**: the freed lemming is not a placement; it is
created at run time from the `MAIN` `Classic` record, and no L1 placement is named `Classic` or
`Lemming` (the 15 names of §2.12.b). The hidden `Henchlemming` frees a lemming like the others
once its `Generator` has spawned it.

#### §2.23.h Constants (D5)

| Name | Value | VA | Grade |
|---|---|---|---|
| freed-lemming record / first clip | `MAIN` `Classic`, `CLA1` | `0x466984`, `0x42CD4E` | V |
| update | `0x42CE30` | `0x42CD71` | V |
| spawn offset | (0, −2) from the enemy's (x, y) | `0x42CD80`–`0x42CD89` | V |
| spawn vy / vx | −4.0 / trunc(hero vx / 2) (± 0.5 when a coin is made) | `0x42CD8D`, `0x42CD94`–`0x42CD9E`, `0x42CDFB`–`0x42CE13` | V |
| gravity | +0.25/tick before the move, no cap (air only) | `0x42CE56` | V |
| walk speed | ±2.5 (set at every landing, by facing) | `0x42CF5B`, `0x42CF67` | V |
| squat count | 7 ground ticks (`CLA2`) | `0x42CDB3` | V |
| walk count | 40 + (rand & 63) ground ticks | `0x42CDBD`–`0x42CDCB` | V |
| landing / step tolerance | 0 ≤ y − floor < 8 (air); y − floor < 8 (ground) | `0x42CF0F`–`0x42CF14`, `0x42D02B`–`0x42D030` | V |
| hop | vy −3.0, `CLA5` → `CLA4` | `0x42D0A0`, `0x42CF8D` | V |
| leave | vy −4.0, vx / 2, `CLA1` one-shot (20 ticks) → `CLA6`, depth index 3, vy 1.75 each tick (2.0 px/tick net) | `0x42D06B`–`0x42D09B`, `0x42CEBB`–`0x42CEE1` | V |
| depth index | 1 (148 on plane 0, behind the hero) → 3 (154, in front) | `0x42CD7C`, `0x42CEC6` | V |
| despawn class | 1 (160 × 110 margins) | `0x42CD78` | V |
| HUD flash | 60, one decrement per tick, `Display` `DREI` keyframe 1 | `0x42CD3C`, `0x42A5D3`–`0x42A5E2` | V |
| counter wrap | 50 → bonus flag `0x59C718`, counter 0 | `0x42CD28`–`0x42CD37` | V |
| coin | enemy x odd; `Items` `COIN` at (x, y − 16), vy −6.0, vx = 2/3 of the lemming's (C division) | `0x42CDE4`–`0x42CE1E`, `0x42C240` | V |
| sounds | `0x43` `DIEXPLOS`, `0x39` `YIPPEE` at the lemming; nothing else on this path | `0x42CDD1`, `0x42CDDC` | V |
| corpse | `Lemming` `PLOP` (5 poses, rate 92), y − 10 | `0x430327`–`0x43036F`, `0x42DE05` | V / M |
| sparkles | 2 × 16; vx ((r & 15) − 8)·0.1875 + hero vx / 2; vy −(20 + (r & 31))·0.09375; gravity 0.09375; drag 1/256 | `0x4303B1`–`0x430483`, `0x4304D6`–`0x43054E` | V |

#### §2.23.i Builder list (FL33 build card) with `[H]` fallbacks

Engine scope: `kill_enemy` (`engine/hits.py`), the coin entity of FL19 (`engine/moneybag.py`
`Coin`), the HUD (`engine/hud.py`), `Snapshot`/`restore`. No engine code is in this card.

1. **Entity.** `FreedLemming(x16, y16, vx16, vy16, airborne: bool, squat: int, walk: int, clip:
   str, pos: int (8.8), one_shot: bool, depth_index: int, mirrored: bool, alive: bool)` in a
   `GameState.freed` list. Snapshot every field (defaults so older snapshots load).
2. **Spawn in `kill_enemy`, in the order of §2.23.b:** `killed`, counter (+ bonus at 50),
   `flash_timer = 60`, then the lemming at (x, y − 2), vy −4.0, vx = C-truncated hero vx16 / 2,
   mirrored when vx < 0, squat 7, walk 40 + (rand & 63) from `state.rand` [H: the seed is Q66],
   clip `CLA1` one-shot, depth index 1; then sound events `0x43`, `0x39` at the lemming; then,
   for odd enemy x, a **real coin** (`moneybag.Coin` at (x, y − 16) with its 40-tick delay,
   vy −6.0, vx = C-truncated (2 · v′) / 3 where v′ = lemming vx ± 0.5, written back to the
   lemming) instead of `_add_coins(1)`. A pool limit is not modelled (that the original's child pool
   is never full in L1 is [H]), so a lemming is always created.
3. **Per tick** (with the other entities, before the hero, like `step_enemies`): exactly
   §2.23.c items 1–3, with the engine's existing floor probe (the one the coin uses) for
   `0x413B90`; the steep-slope turn uses the probe's steep-cell flag; skip the entity-wall
   probe (inert in L1). Advance the clip with the clip's own rate; `CLA1` one-shot holds its
   last pose; `CLA5` → `CLA4` on its wrap; `CLA1` end in the leave → `CLA6` + depth 3.
4. **Release** outside the class-1 window of §2.13.f (camera x − 160 … + 480, y − 110 … + 350);
   [H] fallback: when y > camera y + 350.
5. **Draw** `MAIN` `Classic` at (x, y), pose = pos >> 8, mirrored by facing; depth index 1 →
   **after the enemies, before the hero**; index 3 → **after the hero** (in front of plane 0).
   Use the palette slot the engine uses for `MAIN` actor art and check it against the
   recording (green hair, purple robe), not the `anim-clip` default (Q53).
6. **HUD**: draw 1 shows `state.freed_lemmings` (live, mod 100); draw 6 shows `Display` `DREI`
   keyframe 1 while `flash_timer` > 0 and decrements `flash_timer` once per tick (do it in the
   tick, not the renderer, so `slice` and `play` agree and the snapshot carries it).
7. **Corpse** (cosmetic, may be a second card): `Lemming` `PLOP` at (x, y − 10) for 14 ticks and
   the 32 sparkles of §2.23.e (145 draws of `state.rand` per kill, in that order, if the
   sparkles are modelled; otherwise only the 1 draw of the walk count — record which).
8. **Not in this card**: the bonus consequences (the `Finish` lift's `Bonus` `PART`, section
   21) — L1 cannot reach 50; the other seven enemy kinds.

**Known-answer tests (synthetic level, no game bytes):**
- Kill on flat floor, enemy at x = 100 (even), hero vx16 = 0: counter 0 → 1 on the kill tick,
  `flash_timer` 60, **no coin**; lemming at y − 2, vx 0, vy −4.0, clip `CLA1`, not mirrored;
  it lands on the **32nd** update (y = floor, vy 0) with vx = **+2.5** and clip `CLA2`;
  `CLA3` from the 8th ground tick.
- Same with x = 101 (odd) and hero vx16 = −0x30000 (−3.0): lemming vx −1.5 → **−2.0** after the
  coin, mirrored; coin at (101, y − 16), **vx16 = −87381** (C truncation of −262144 / 3), vy
  −6.0, delay 40; the coin count is unchanged until a pickup.
- Rounding: hero vx16 = −3 → lemming vx16 = **−1** (C), not −2 (Python `>>`).
- Walk count forced to 40: **40 ground ticks × 2.5 = 100 px** on flat floor, then vy −4.0, vx
  ±1.25, `CLA1`; 20 ticks later `CLA6`, depth index 3, and from then on y grows by exactly
  **2.0 px/tick** with no floor stopping it.
- A one-cell (16 px) step up in the path → hop with vy −3.0 and `CLA5`; walking off a ledge →
  the same hop; landing resets |vx| to 2.5.
- HUD: `DREI` keyframe 1 on the kill tick and the next 59 ticks, keyframe 0 on K+60; a second
  kill at K+30 → keyframe 1 until K+89. The freed digits read "1" from the kill tick.
- 50 kills → counter 0 and `bonus_flag` set; the 51st → counter 1, flag still set.
- `Snapshot` round-trip mid-walk restores the same position after 10 more ticks.

#### §2.23.j What stays open

Q70: a retail recording of a lemming's leave (`CLA1` + `CLA6`) and of a helmet or `TUMB` kill;
whether a child created during the entity update is first updated on the same tick (the
timeline above assumes the next); the meaning of `+0x58` bit `0x80000`; what the bonus section
21 is and how the `Bonus` `PART` lift plays; the `rand()` seed (Q66); the palette slot of
`MAIN` actor art (Q53).

### 2.24 The `Pots` lid and hop, and the palette slot of every clip the engine draws (2026-12-05, FL37)

Two open points from FIX-F (PR #127). Grades: **[V]** read from `LOMAX.EXE` at the cited VAs;
**[M]** measured from the user's install with a read-only scratch probe (names, integers and
my own viewing of the sprites; no pixel, frame or hash is in this repository); **[derived]**
arithmetic from [V]/[M] (an exact fixed-point re-implementation of the two handlers, scratch);
**[H]** a hypothesis. The reference screenshot is the maintainer's, outside Git.

**Reproduce** (scratch, outside the repository): `objdump -d -M intel --no-show-raw-insn
"$LOMAX_GAME_DIR/LOMAX.EXE" > lomax.asm`; `awk '$1=="42c060:"{p=1} $1=="42c2e0:"{exit} p'`
(pot update) and `awk '$1=="42c5f0:"{p=1} $1=="42c660:"{exit} p'` (lid); a read-only probe over
`wld.parse_file` + `anim_nmy.decode_nmy` printing every clip's keyframes and the slot of the
`ANIM` chunk each resolves to. It reproduced five known answers first (§2.11.e: sky 4, birds 7,
hero 0) [M].

#### §2.24.a The lid is not an entity at rest: it is baked into `CLAY`'s poses [V + M]

> **Corrected by FL39 (§2.25.g, §2.25.d).** The pose numbers below are *poses* (runs of keyframes ending at flag `0x80`), not keyframe indices: pose 0 = keyframes 0 + 1 = the open pot (it draws, it is not "nothing"), and pose p ≥ 1 is keyframe p + 1. Wherever this subsection says "pose p = keyframe p" or "keyframe 0 draws nothing" read §2.25.g. The flag-`0x2000` rise is clipped at the placement y (§2.25.d) and accompanied by the `ROCK` burst (§2.25.e).

- **The `LID` clip is created once, at the hit.** The string `"LID "` (`0x4C494420`) is pushed
  at exactly one place in the executable, `0x42C0E5` (the child spawned by the hit,
  `0x42C0C9`–`0x42C132`, §2.14.h) [V by scan]. Nothing creates it for an unopened pot, the pot's
  init (`0x42BEE0`–`0x42C047`) attaches only `ROCK` (flag `0x2000`), and the pot never sets the
  per-layer callback slot `+0x1C`. Every `CLAY` keyframe has flags `0x0680` (layer 0, last of its
  pose): no second layer exists [M]. **So the original draws no separate lid on a resting pot.**
- **The lid you see is part of `CLAY`'s art [M].** `Krug` (`MAIN`, bank `0x100`) has 4 clips,
  all in palette slot 6: `CLAY` 12 keyframes (rate 111), `LID` 16 (rate 96), `BOOM` 7 (rate 64),
  `ROCK` 4 (rate 64). `CLAY` keyframe 0 is the non-art contact point (sprite byte 169, step 0,
  flags `0x0002`; unresolved in the bank). The rest: kf1 and kf8 are the **open pot** (same
  sprite, step 3, 36×28, offset (−15, −27)); kf2/kf7 (32×40, (−14, −39)), kf3/kf6 (28×49,
  (−11, −48)), kf4/kf5 (20×65, (−9, −64)) are the pot **with a domed lid and knob**, stretched
  taller; kf9/kf11 (44×27, (−19, −26)) the same squashed; kf10 (60×17, (−27, −17)) flat.
  Offsets are (dx, dy) of the top-left from the origin (§2.6.2 c). Compositing `LID` kf0 (28×14,
  (−13, −18)) over kf1 lands the lid in the middle of the body, which is wrong — the `LID` clip
  is only for the flying lid. FIX-A's "pose 0 = kf1 = the rest pose" (§2.14.h) draws the one
  frame **without** a lid; that is why the playtest saw a pot "with a lid" and the engine none.
- **The pot is never at rest [V code, H visible].** The pre-hit update `0x42C060` runs the hop
  every tick (the hit test `0x413E40` first, `0x42C067`): y ≥ the placement y (`+0x7C`) adds
  gravity `0x4000` (0.25), else none (`0x42C184`–`0x42C18D`); `vy` starts at −4.0 (`0x42C03C`);
  the pose is chosen from `vy` (`0x42C1A4`–`0x42C1C5`): `vy` < −3.0 → pose 2, < 0 → 3, < 2.0 →
  5, else 6; on landing (`vy` > 0 and y ≥ rest, `0x42C1CD`–`0x42C1F3`) y := rest, `vy` := −5.0,
  timer `+0x80` := 24, sound `0x3E`; while the timer runs there is no motion and the pose follows
  the timer (`0x42C13C`–`0x42C1C8`, table `0x42C224`, jump table `0x42C208`): timer 24 → pose
  7, 20 → 8, 16 → 9, 12 → 10, 8 → 0 (the contact keyframe: nothing drawn), 4 → 1, other values
  keep the pose. With flag `0x2000` (all three L1 pots) the pot starts 40 px low (`0x42C00C`–
  `0x42C020`) and rises at −4.0 with no gravity until it reaches its y. [derived] (`pot_sim.py`,
  rest y = 100): **no `ROCK`**: bounces at ticks 31, 94, 157, …; first hop apex −30 px, later
  hops −48 px; one steady cycle 63 ticks with poses {0: 4, 1: 4, 2: 7, 3: 12, 5: 8, 6: 12, 7: 4,
  8: 4, 9: 4, 10: 4} ticks. **`ROCK`**: bounces at 41, 104, 167, … (same cycle). Whether the
  retail pot visibly hops forever on L1 is the one thing no recording here shows: the code has no
  guard. **Visible at rest = [M] (maintainer ground truth, FL38):** a closed pot is on screen with
  its lid on, and the lid opens after the attack on the pot (Q71 closed on this point; it was a
  [H] request for a recording). **Implemented in FL38** (`engine/pot_hop.py`), CLAY keyframe index
  used at each moment: closed pot = the hop pose above (2, 3, 5, 6, 7, 8, 9, 10; keyframe 0 draws
  nothing, keyframe 1 appears in the cycle at timer 4 as the open-pot frame, as coded); a hit
  spawns the `LID` and the pot switches to keyframe 1 (`pot_clip.poses[0]`) at the placement,
  until it shatters. **Sense of the gravity test:** the text above says "y ≥ rest adds gravity";
  in the engine's screen y (down) the known answers below (dy −4, −23, −30, −4, 0; bounce at tick
  31) need gravity while the pot is at or above its y (`dy <= 0`) and none while a flag-`0x2000`
  pot is still rising from 40 px below, which is what is coded. The hit box stays at the
  placement [H]; the hop stops at the hit.
- **Depth [V].** Pot: depth index `+0x60` := 0 (`0x42C032`) → plane depth + 3; despawn class
  `+0x62` := 3 at init, 2 after the hit (`0x42BFE0`, `0x42C0A0`). The lid child: depth index 1 →
  plane depth + 4 (`0x42C118`, table `0x464B48` §2.11.a), i.e. **in front of the pot** and not
  behind the hero (150).

#### §2.24.b The lid's flight when the pot is hit [V unless marked]

- **Spawn** (`0x42C0C9`–`0x42C132`): `0x412800(pot, 0)` copies the pot's record (so the clips are
  `Krug`'s) and position; clip `LID` via `0x416140`; update `0x42C5F0`; `+0x62` := 0 (despawn
  class 0, margin 80 × 80, §2.13.f); `+0x58` |= `0x80000`; **y := pot y − 8**; **vy := −6.0**
  (`0xFFFA0000`); depth index 1; **vx := +2.0** when the hero's vx `0x59F24C` ≥ 0, else −2.0.
  No sound at the spawn (the hit's `0x11` is the pot's, §2.21).
- **Per tick** (`0x42C5F0`): `0x4161B0` advances the clip (looping, flag `0x1` clear); vx
  approaches 0 by `0x200` (1/128 px/tick; `0x413A80`, `0x42C602`–`0x42C612`); vy += `0x3800`
  (0.21875; `0x4800` only if `0x46441C` ≠ 0, which is 0 in the file, §2.12.b); x += vx, y += vy
  (`0x42C631`–`0x42C651`). **No timer and no removal** (no `0x412B80`/`0x412C50` in
  `0x42C5F0`–`0x42C65F` [V by scan]): it lives until the class-0 window releases it.
- **Spin** [derived + H]: `LID` has 16 poses (one keyframe each, 28 wide; heights 14, 16, 22, 24,
  22, 16, 14, 10, 14, 17, 22, 24, 22, 17, 14, 10 [M]: face-on, edge-on, underside, edge-on). The
  clip counter `+0x6A`/`+0x6B` gains `+0x68` per tick (`0x4161BB`–`0x4161C3`); if `+0x68` is the
  clip rate 96 [H], the lid shows pose (96·n >> 8) mod 16 at tick n: 0.375 pose/tick, one turn per
  42.7 ticks.
- **Trajectory** [derived] (spawn at pot y − 8, `0x4800` flag off): after tick 1 dy −6, dx +1.99;
  apex **80 px above the spawn at tick 26**; back at the spawn height at tick 54; 40 px below it
  at tick 60; vx 1.53 at tick 60, 0 at tick 256.
- **Second hit (shatter)** is §2.14.h (sound `0x1C`, `BOOM`). New [M]: `BOOM` is **one pose of 7
  pieces**, all slot 6; (sprite step, dx, dy, w×h): (12, −2, −14, 16×11), (11, −12, −17, 16×12),
  (9, 1, −27, 20×24), (8, −14, −16, 20×15), (7, −16, −27, 20×22), (10, −15, −13, 20×14), (13, −4,
  −11, 20×12, last). The pieces' motion is `0x430840` (§2.29).

#### §2.24.c Palette slot per clip: measured vs the engine [M]

Slot = the `ANIM` chunk's `flags & 0x7FFF` of every sprite a clip references (§2.11.e); engine
= `main` + PR #127 (sprites in their chunk's own slot for the placed objects, slot 0 for the
rest). `MAIN` = `MAIN.WLD`, `MED` = `MEDIEVAL.WLD`.

| Clip(s) the engine draws on L1 | Measured slot | Engine | |
|---|---|---|---|
| `MAIN Hero` every clip the engine selects (`STA1` … `FLO2`, `TUMB`, `SPIN`, `OUCH`, `OHNO`, …) | 0 | 0 | ok |
| `MED Henchlemming` `STAY`, `JUMP` | 0 | 0 | ok |
| `MAIN Helmet` `EINS`–`VIER`; `MAIN Items` `HELM`, `COIN` | 0 | 0 / own | ok |
| `MED Lorock` `HAT`, `APPE`, `LAND`, `EXHA`, `TALK`, `STAY`, `BLAH`, `DISA` | 0 | 0 | ok |
| `MED Lorock` `STAR` | 9 | own (9) | ok |
| `MAIN Trapdoor` `EINS`, `ZWEI` | 0 | 0 | ok |
| `MAIN Display` (`EINS`–`VIER`, `HELM`, `KLEI`, `GROS`), `MAIN Icons` | 0 | 0 | ok |
| `MAIN Krug` `CLAY`, `LID`, `BOOM`, `ROCK`; `MED Jumppad`, `Rope`, `Moneybag` | 6 | own (6) | ok |
| `MED Birds` 7; `MED Ufos` 8; `MED Beestjes` 8 | 7 / 8 | own | ok |
| **`MAIN Trapdoor` `PUFF`** (the entry puff) | **7** | 0 | **mismatch** |
| **`MAIN Inserts` `ZWEI`** (the `LET'S GO!` banner) | **6** | 0 | **mismatch** |
| **`MAIN Cset` `CSET`** (the text-box font) | **6** | 0 | **mismatch** |

Not drawn by the engine yet, slots for the builders: `MAIN Classic` `CLA1`–`CLA5` 7, **`CLA6`
7 and 8 (two sprites, two slots in one clip)**; `MAIN Hero` `PLOP`, `PLO2` 7, `BOOM` 6, `BUI2` 6;
`MAIN Lemming` `PLOP` 7, `EINS`–`DREI` 9; `MAIN Confetti` `CON1`–`CON8` 8; `MAIN Explosions`
`EINS`/`ZWEI`/`DEB1`/`DEB2` 9, `TAI1`/`TAI2` 8; `MAIN Dust` `EINS` 6, `ZWEI` 8; `MAIN Items`
`STAR`/`TAIL` 9, `UP` 7; `MAIN Cset` `WIN1` 7, `WIN2` 6 (the text-box pieces, §2.18). The
`Display` thumbs-up (`DREI`) is slot 0, like the rest of the HUD. **FIX-F's list "Henchlemming /
helmet / Lorock hat / trapdoor / puff / HUD still slot 0" is right for every item but the puff;
the banner and the font are the two it did not list.** Mixed-slot clips (`CLA6`) need the slot
per sprite, not per clip (`SpriteClip.palette_slot` holds one).

#### §2.24.d Builder list, fix list and known-answer tests

**FL38 implemented items 1–3 and the tests of item 4** (the three slot mismatches of §2.24.c are
fixed: `PUFF` 7, banner 6, font 6; the hop, the lid and sound `0x3E` are in `engine/pot_hop.py`).

1. **Pot art** — replace "pose 0" by the 11 art keyframes of §2.24.a, driven by the §2.24.a hop
   (per-tick `vy`/timer → pose index; pose 0 draws nothing); sound `0x3E` per bounce; stop the hop
   at the hit. No separate lid at rest.
2. **Lid** — on a hit spawn a `LID` child (§2.24.b); draw it one depth step in front of the pot.
3. **Slot fixes (one line each)**: `Trapdoor` `PUFF` through slot 7 (`load_text_box_clips`,
   `draw_puff`); `Inserts` `ZWEI` banner through slot 6 (`load_entry_clips`, `draw_banner`);
   `Cset` `CSET` font through slot 6 (`load_text_box_clips`, `draw_text_boxes`) — pass
   `slot=True` to `_sprite_clip` and draw through `slot_palettes`, as FIX-F did for the pot.
4. **Known-answer tests** [derived, `pot_sim.py`]: no-`ROCK` pot, rest y 100: bounce (sound
   `0x3E`) at ticks 31, 94, 157; poses ticks 1–3 → 2, 4–15 → 3, 16–23 → 5, 24–31 → 6, 32–35 → 7,
   36–39 → 8, 40–43 → 9, 44–47 → 10, 48–51 → 0, 52–55 → 1, then 56–62 → 2…; dy at tick 1, 8, 15,
   30, 31 = −4, −23, −30, −4, 0; `ROCK` pot: first bounce at tick 41. Lid: spawn y = pot y − 8,
   vy −6.0, vx +2.0 for hero vx ≥ 0 (−2.0 otherwise); after tick 1 (dx, dy) = (+1, −6); apex −80
   at tick 26; back at 0 on tick 54. Slots: every row of §2.24.c with `Krug` = 6, `PUFF` = 7,
   `Inserts` `ZWEI` = 6, `Cset` `CSET` = 6 (the test builds a synthetic `ANIM` header with flags
   `0x0007` and asserts the clip's slot, no game data).

### 2.25 What a `Pots` placement holds, and how a `Generator`-spawned pot appears: the `ROCK` burst (2026-12-06, FL39)

Maintainer playtest 2026-12-05, items 1 and 3 (item 2 is §2.26): *"each pot has a different
reward, the first a helmet, the others coins"*; *"the pot should be spawned like on the recording:
I see it come from underneath the level and we are missing the chunks-of-ground animation"*.
Grades: **[V]** read from `LOMAX.EXE` at the cited VAs (read-only `objdump -d -M intel
--no-show-raw-insn`, no execution); **[M]** measured from the user's install (a read-only probe
over `wld.parse_file` + `anim_nmy.decode_nmy`: names and integers only) or from the maintainer's
recording `vA.webm` (outside Git; 2560×1400, variable frame rate, 99 frames, 3.2 s; my own viewing and a
scratch colour-mask tracker, no frame is in this repository); **[derived]** exact fixed-point
arithmetic from [V]/[M] numbers (scratch `rock_sim.py`); **[H]** a hypothesis. PR #132 (FL38) is
merged and is the baseline: this section does not redo its work, it corrects four statements of
§2.24 (§2.25.g) and adds what §2.24 had not read (the `ROCK` burst, the ground clip, the release).

**Reproduce** (scratch, outside the repository): `objdump -d -M intel --no-show-raw-insn
"$LOMAX_GAME_DIR/LOMAX.EXE" > lomax.asm`; `awk '$1=="42bee0:"{p=1} $1=="42c240:"{exit} p'` (pot
init and update), `0x42C240`–`0x42C660` (coin, release, shatter tail), `0x42BBD0`–`0x42BEDF` (the
burst), `0x40C270`–`0x40CE77` (the generic sprite draw), `0x40AAA0`–`0x40AD92` (the draw
primitive); `GNMY` placements through `engine.level._decode_gnmy_per_plane` on `MEDIEVAL.WLD`;
clips through `anim_nmy.decode_nmy`. It reproduced the known answers first: three `Pots` at
(521, 560), (1238, 464), (2032, 240) with p1 0, −5, 0 (§2.12.b), `Krug` 4 clips in slot 6 (§2.24.a)
[M].

#### §2.25.a Verdict

1. **Item 1 — the reward is the placement's first parameter word `p1`, nothing else, and the
   engine already matches the executable.** L1 (`MEDIEVAL` plane 0) has **three** `Pots`: (521, 560)
   p1 **0 → a helmet**, (1238, 464) p1 **−5 → five coins**, (2032, 240) p1 **0 → a helmet** (the
   third is a helmet again, not coins; with the helmet already worn the pick-up sets the *spare*
   helmet, §2.14.m). No random draw is made in the pot's code (0 calls of `0x43AAD0` in
   `0x42BEE0`–`0x42C65F` [V by scan]). The maintainer's memory "first helmet, the others coins" is
   right for the first two and, by the data, wrong for the third [M]. **Not matching (new,
   §2.25.c):** the content is released when the opened pot **lands** (7–26 ticks after the hit),
   as **entities** (a flying `HELM`, five flying coins), not after a flat 40-tick delay
   and not as an instant counter change.
2. **Item 3 — a `Generator` pot does rise from below, and that is right, but it is cut off at
   its resting y, and the same call throws 16 rock chunks.** The pot's draw is clipped so that
   no row lies below its placement y (`+0x7C`, `0x40C6F0`–`0x40C71C`): the pot shows only the
   part above the ground line, "growing out of the ground"; FL38 draws the whole 40 px under
   the terrain, which is what the maintainer saw. In the same init (`0x42BFFE`) `0x42BBD0` creates
   the **burst**: 16 particles of the 4 `ROCK` sprites, sound `0x3D` `ZOMBIE1`, thrown up and out,
   clipped to the ground line while they rise, drawn unclipped while they fall.
3. **A correction to §2.24.a (§2.25.g).** The `CLAY` pose number is the *pose* (run of keyframes
   ending at flag `0x80`), not the keyframe index: pose 0 is the open pot, not "nothing", and
   every pose `p` ≥ 1 is keyframe `p + 1`. The engine's hop pose is one keyframe off.

#### §2.25.b What decides what a pot holds [V + M]

- **Fields.** Placement (`GNMY` entry, §2.5): type `Pots` (handler 85), `x`, `y`, `flags`,
  `params[0]` = **p1**. The init `0x42BEE0` reads `p1` as a signed word (`movsx`,
  `0x42BEED`) and stores it in the pot's `+0xA8`. Flag `0x2000` = "spawned by a `Generator`"
  (`0x42BFF8`: `test [placement+0x11], 0x20`): ROCK burst and the rise of §2.25.d; it does **not**
  change the content. Flag bit `0x0001` switches on a one-time gate (`0x42BEFA`–`0x42BFB8`: placement flag `0x1` **and**
  the type record's word `+0x1A` ≥ 1; the placement's `+0x14` bit 0 marks "created once"): a p1 = 0 pot is not
  created a second time while a helmet is worn or in flight (`0x52C570`, `0x59E944`); a p1 2–7 pot not a second time
  while that weapon's count is non-zero; a p1 = 1 or negative pot with the flag is removed at once (no such pot
  exists in the data) [V by reading]. None of L1's three has the flag (§2.14.h); it occurs in planes 5–7 (below).
- **Decoding p1** (`0x42C2E0`, §2.14.h, re-read): `−200` empty; `< 0` → `−p1` coins; `0` → one
  `Items` `HELM`; `1` → `Items` `UP`; `2`–`7` → an `Icons` pick-up of item index `p1 − 2`
  (`0x42C4ED`–`0x42C55E`; **the granted selection is `(p1 − 2 + 3) mod 6`**, §2.44.b: `p1` = 3 → selection 4, `p1` = 5 → selection 0); after the release the content is overwritten with −200
  (`0x42C56B`). So the "reward" is fully data: p1 in the level file.
- **Every `Pots` of L1**, with the `Generator` that creates it (all `Generator` flags `0x8000`,
  p1 0 → 64 px, one-shot, §2.12.b) [M, probe over `MEDIEVAL.WLD` plane 0]:

| placement | pot (x, y), flags | p1 | releases | `Generator` (index, x, y) | engine (`hits.new_pots` / `_release_pot`) |
|---|---|---|---|---|---|
| 16 | (521, 560), `0x2000` | 0 | 1 `HELM` | 15, (424, 560) | helmet — matches |
| 24 | (1238, 464), `0x2000` | −5 (`0xFFFB`) | 5 coins | 25, (1129, 544) | 5 coins — matches (instant, see c) |
| 36 | (2032, 240), `0x2000` | 0 | 1 `HELM` (a spare helmet if one is worn) | 37, (1934, 272) | helmet — matches |

  (Generator 23 at (1231, 336) belongs to the `Henchlemming` at (1018, 320), not to a pot.) The
  engine therefore gives the helmet to the right pots and does not give coins where the original
  gives a helmet.
- **Census of `MEDIEVAL.WLD`** [M, the same probe over every plane]: 66 `Pots` in planes 0–9 (none in
  plane 10), `p1` → pots: **0 (helmet) 25**, 1 (`UP`) 9, 3 (weapon icon, item index 1 = selection 4) 4, 5 (item index 3 = selection 0) 13, −4
  (4 coins) 2, −5 (5 coins) 5, −6 2, **−8 (8 coins) 6**; no −1…−3, no −7, no 2, 4, 6, 7. By plane (p1 →
  count): 0: 0×2, −5; 1: 0×3, −4×2, −5×2, −8; 2: 0×2, 1×5, 3, −5, −6, −8×4 (three of them,
  (5103, 368), (4930, 272), (4814, 240), have flags `0x0`: **no `Generator`, present from the start**);
  3: 0×2; 4: 3, −6; 5: 0, 3; 6: 0×5, 3, 5×8; 7: 0×5, 1, 5×5; 8: 0×3, 1×2, −8; 9: 0×2, 1, −5. The
  one-time gate (flag `0x0001`) is on 1 pot of plane 5, all 14 of plane 6 and 10 of plane 7. **L1
  (plane 0) has neither `UP`, nor a weapon pot, nor a gated pot.** The deepest coin pot is −8, which
  uses all 8 entries of the table `0x4645E8` and no more.
- **Recording.** `vA.webm` ends in the pot at (521, 560): it is opened by a `SPIN` (the hero
  curled over it); the content flies out of it after the hop (§2.25.c) [M]. No recording shows
  the other two pots, so "which pot holds what" is [V] by data and code only.

#### §2.25.c When and how the content leaves the pot [V unless marked]

- **The hit** (`0x42C067`): `0x413E40`; sound `0x11` if the hitter is not the hero; `+0x4` := 0
  for a Generator pot (never re-spawned, `0x42C08F`–`0x42C099`); despawn class `+0x62` := 2; clip
  reset to `CLAY` **pose 0 = the open pot** (§2.25.g); update := `0x42C2E0`; `+0x80` := 40
  (the *shatter* delay, `0x42C0BF`); the `LID` child (§2.24.b). The pot keeps the vy it had.
- **The post-hit update** `0x42C2E0`, per tick: `vy += 0x6000` (**0.375**), `y += vy`
  (`0x42C32B`–`0x42C340`); while `vy < 0`, or while y is still above the placement y `+0x7C`, it
  only runs the shatter tail (`0x42C347`–`0x42C353` → `0x42C575`). **The tick `vy ≥ 0` and
  `y ≥ +0x7C`** it snaps y := `+0x7C`, vy := 0 and **releases the content** (`0x42C359`–`0x42C56B`).
  [derived] k = the number of `0x42C2E0` updates after the hit tick; relative to the rest y,
  y_k = v₀·k + 0.1875·k(k+1) and vy_k = v₀ + 0.375·k. Hit while the pot is in its landing squash
  (v₀ = −5.0, y at rest): vy ≥ 0 from k = 14 and y ≥ rest first at **k = 26** (y₂₆ = +1.625 px,
  vy 4.75); hit at rest on the way up (v₀ = −4.0): **k = 21**; hit while the pot is still 40 px
  below the line on its rise (v₀ = −4.0): **k = 11** (it is released while 20.75 px below the line
  and snapped to the line, `0x42C359`); a hit at the apex 30 px above (v₀ = 0): k = 13; at 10 px:
  k = 7 [derived, exact 16.16, `release_sim.py`]. **So the release delay is about 7–26 ticks,
  never 40**: the 40 is `+0x80`, the delay
  until the *second* hit may shatter the pot (decremented in `0x42C575`–`0x42C58E`), and the 40-tick
  pick-up delay of the **coin/item entity** (`+0x80` := 0x28, `0x42C2B6` / `0x42C3EC`). The engine
  uses one 40-tick delay for both (`hits.POT_DELAY_TICKS`, `_release_pot`).
- **Coins** (p1 < 0; `0x42C37C`–`0x42C3BE`): `n = −p1` entities from `0x42C240`
  (coin = `Items` `COIN`, update `0x42C6A0`, draw `0x42C660`, `+0x84` := −1, depth index 1, despawn
  class 2, y := pot y − 16, `+0x7C` := pot y − 20 → it is also clipped at first, delay 40). The loop
  runs the table `0x4645E8` **from index n − 1 down to 0** (one entity per entry); the table has **8
  entries** [M, read from the file, (vx, vy) px/tick]: 0 (1.375, −5.1875), 1 (−0.4375, −5.0),
  2 (1.125, −5.375), 3 (−1.0, −5.5), 4 (0.5625, −4.9375), 5 (−1.1875, −5.25), 6 (0.875, −5.625),
  7 (−1.4375, −5.125); entry 8 is (0, 0). The (1238, 464) pot throws 5 coins with entries 4, 3, 2, 1,
  0 in that order; `Moneybag` uses the same table (§2.16.e, entries 0–5 only: the engine's
  `moneybag.COIN_VELOCITIES16` lacks entries 6–7, which a pot with p1 ≤ −7 needs: planes 1, 2, 8).
  Each coin is the §2.16.e entity (gravity 0.25 to 6.0, bounce −5.0, wall bounce, picked up by touch
  after its 40-tick delay: sound `0x04`/`0x1F` on bounces, counter `0x498F2C` at pick-up).
- **`HELM`** (p1 = 0; `0x42C3C3`–`0x42C48B`): an `Items` entity, `+0x60` := 1, y := pot y − 16
  and **`+0x7C` := pot y − 23** (the item is clipped to the pot's mouth until it falls), `+0x80`
  := 40, `+0x84` := 0, clip `HELM` (15 poses, rate 122, slot 0 [M]), vx **+1.25 if the hero's vx ≥ 0
  else −1.25** (`0x42C412`–`0x42C425`), **vy −5.5** (`0xFFFA8000`), update `0x42C6A0` (the coin's
  update: gravity 0.25 cap 6.0, wall bounce, floor bounce −5.0 with sound `0x1F` for an item, the clip
  of `+0x7C` is removed once vy > 0, `0x42C753`), pick-up by touch after the delay: sound `0x14`
  `FANFARE`, `0x42FB30`, helmet := 1 (or spare := 1 when one is worn/in flight; `0x42C8DD`–`0x42C915`).
  `UP` (p1 = 1): update `0x42C970`, vy −0.5 (`0xFFFF8000`), vx wobbling ±0.5 in steps of 0x800,
  `+0x84` := 0x8000; pick-up: lives (`0x52C56C`) + 1 up to 30, sound `0x03` (`0x42CA32`–`0x42CA4D`).
  The engine instead calls `pick_up_helmet()` / `lives += 1` at the release tick (§2.14.m "[H] the
  item is not a flying entity").
- **The shatter** (second hit after the 40-tick delay) is §2.14.h, unchanged.

#### §2.25.d The `Generator` creates the pot: the order of one tick [V]

The `Generator` update `0x42D160` (§2.12.b) calls `0x4126A0(placement)` for the target and each
chained placement (`0x42D22E`): the spawn pass allocates the entity, copies `x`, `y`, flags and
`+0x60`/`+0x62`, then **calls the type handler at once** (`call [idx*4 + 0x4647B8]`, `0x4127CE`;
`Pots` = 85 → `0x42BEE0`). So **everything below happens on the tick the hero enters the
generator's box**, inside the generator's update:

1. `+0xA8` := p1 (`0x42BEED`); the gate of §2.25.b (flag `0x1` only).
2. The record is replaced by `Krug` (`0x4162D0("Krug")`, `0x42BFBC`–`0x42BFC9`), `+0x18` := `0x42C060`, `+0x58`
   |= `0x10000` (a hittable target), `+0x62` := 3, clip `CLAY` (pose 0) (`0x42BFD5`–`0x42BFE9`).
3. **`+0x7C` := the placement y** (`mov eax,[esi+0x40]; mov [esi+0x7c],ax`, `0x42BFF1`–`0x42BFF4`) —
   the *clip line* of the generic draw.
4. Flag `0x2000` set: **`0x42BBD0(pot, 'ROCK')`** (`0x42BFFE`–`0x42C004`), the burst of §2.25.e,
   created *before* the pot is moved; then the pot is moved **40 px down** (`+0x40` and `+0x4A` +
   0x28, `0x42C00C`–`0x42C020`), `+0x84` := 0; flag clear: `+0x84` := 1 (`0x42C025`).
5. `+0x60` := 0 (depth index 0 → plane depth + 3, §2.24.a), `+0x80` := 0, **vy := −4.0**
   (`0x42C03C`).
6. First update (`0x42C060`) on the next entity pass (this tick or the next, [H] — the new entity's
   slot index decides): `0x413E40` hit test, then the hop (§2.24.a) — with no gravity while y is
   below `+0x7C`, so **10 ticks of rise at −4.0 px/tick (40 px)**, then gravity 0.25.

**Where "from underneath the level" is wrong in the engine (FL38, `pot_hop.RISE_START_PX` /
`render.py`):** the engine draws the pot 40 px lower with no clip, so the pot's body is visible
*over the terrain*. In the original the generic draw `0x40C270` shortens every layer so that its bottom row is
`≤ +0x7C` — `bottom = y + dy + h − 1; if bottom − (+0x7C) > 0 then h −= bottom − (+0x7C)`
(`0x40C6F0`–`0x40C71C`) — and the pot's `+0x7C` is its **placement y**: only the part of the
sprite above the placement y is ever drawn. A pot of pose height H whose origin is d px below the line
shows `H − d` rows (0 when d ≥ H). It is clipped for the whole rise (d = 40 → 0), then free; the hop
keeps the bottom row at or above the line, so the clip never bites again. (The `+0x7C` of an opened
pot stays, so a hit during the rise keeps the clip; `0x42C753` and `0x42C9CE` clear `+0x7C` only for
the flying items.)

#### §2.25.e The `ROCK` burst `0x42BBD0(owner, tag)` [V unless marked]

Callers: `0x42BFFE` (this pot) and, with other owners, `0x4185EE`, `0x422A7F`, `0x42E513` (not read).
- **Entity.** `0x412800(owner)` (a child that copies the owner's record, x, y, `+0x5E`, `+0x60`,
  `+0x62`), a **264-byte particle block** from the 32-block pool `0x499778` (`0x412D10`; none free →
  the child is removed, `0x42BD1F`), `+0x80` := block, **sound `0x3D` (`ZOMBIE1`, 200/256 §2.21)
  requested by the child** (`0x42BC03`–`0x42BC0C`), update `0x42BD40`, draw `0x42BDB0`, `+0x62` := 3
  (despawn class 3), clip `ROCK` (`0x416140`), **`+0x7C` := the owner's y** (`0x42BC2C`–`0x42BC30`)
  — the placement y again, taken before the 40 px shift. The pot has no `+0x1C` draw, the child draws
  itself.
- **Sprites.** For each of the clip's poses (`[clip+0xA]` = number of `0x80`-flagged keyframes,
  `0x4160E0`; **4** for `ROCK` [M]) it keeps one layer pointer (`0x4163A0`, `+0x6A += 0x100`
  between calls): particle `i` uses pose `i mod 4` (`idiv [esi+0x84]`, `0x42BE0F`). `ROCK` [M]: 4
  poses of one keyframe, sprite byte 95 steps 1–4, **20×15, 16×14, 12×9, 8×8**, all palette slot 6;
  the keyframe offsets (−8, −14), (−6, −13), (−3, −8), (−3, −8) are **not** used by the burst
  (`0x59F168`/`0x59F16C`, which `0x4163A0` writes, have no reader in `0x42BDB0`): the sprite's
  **top-left** is the particle position.
- **Particles** (16, 4 random draws each, `0x43AAD0`, order x, y, vx, vy; `0x42BC7A`–`0x42BD11`):
  - x = (pot x − 12) + (r & 15) → **[x − 12, x + 3]**, integer px << 16.
  - y = pot y + (r & 15) → **[y, y + 15]** (at or *below* the placement y).
  - vx = (r & 15) · 0.25 − 2.0 → **−2.0 … +1.75** in steps of 0.25 (`((r&15) << 14) − 0x20000`).
  - vy = (−50 − (r & 31)) · 5 · 1024 / 65536 → **−3.90625 … −6.328125**, steps of 0.078125
    (`0x46441C` = 0 in the file; if it were non-zero: `(−50 − r) << 11) · 3`).
- **Per tick** (`0x42BD40`, all 16, no timer): `vx := approach(vx, 0, 0x200)` (1/128 px/tick),
  `vy += 0x3000` (**0.1875**; `0x4000` if `0x46441C` ≠ 0), then `x += vx`, `y += vy`.
- **Draw** (`0x42BDB0`, once per tick, each particle through `0x40AA70`, depth bucket = the
  child's plane depth + `+0x60`): **while vy < 0 the particle is clipped at the placement y**: its
  rows below `+0x7C − camera y` are not drawn (`0x40AD7F`–`0x40AD8D`, same rule as the generic draw);
  once vy ≥ 0 it is drawn whole (`0x4E20` = no clip). A particle that starts at y + 15 therefore appears
  only after it has risen above the line: the chunks "come out of the ground" and then fall in front
  of the terrain and below it. The clip is on the *particle's top-left row*: rows visible =
  `+0x7C − y_top + 1`.
- **Lifetime.** `0x40AA70` returns 0 when the sprite's top-left is outside x ∈ [−32, 352],
  y ∈ [−32, 272] of the screen (`0x40AD53`–`0x40AD72`), else non-zero (also when clipped to nothing); the child
  removes itself (`0x412B80`, `0x42BEC5`) on the first tick **no particle drew non-zero**. [derived]
  a burst lasts until the last chunk has fallen 32 px below the screen: about 60–90 ticks.
- **Draw order.** The child has the pot's depth index (0) and is created after it; within the
  bucket the order is the submission order of the sprite queue (`0x40C86E`: head insertion),
  [H] later = in front, which is what the recording shows (§2.25.f).
- **[derived] known answers** (scratch `rock_sim.py`, exact fixed point, pot at (521, 560), a tick = one
  update, tick 0 = the init values): all draws 0: x 509.0, y 560, vx −2.0, vy −3.90625; after
  tick 1 (507, 556), vy −3.71875; tick 5 (499, 543); tick 10 (489, 531); apex at **tick 21**
  (rise **39 px**, y 521, vy −0.15625 on tick 20 and +0.03125 on 21); back at y 560 on **tick 41**;
  tick 60 (403, 668), vy 7.34. r = (15, 15, 15, 31): x 524, y 575, vx +1.75, vy −6.328125; tick 1
  (525, 568); tick 10 (541, 522); apex tick 34, rise 104 px; **first drawn on tick 3**
  (y 562 ≤ 560 is false on ticks 0–2: 575, 568, 562); back at its start y on tick 67.

#### §2.25.f What the recording shows next to the code [M]

`vA.webm`, last 1.0 s (frames at 60 Hz time stamps t, ticks = 60·Δt):
- The hero is running right and is still well to the left of the pot when it appears (the
  generator at (424, 560) is 97 px left of the pot at (521, 560), §2.25.b) [M, viewing]. The first
  frame with any pot pixels is t = 2.389 s; no frame up to t = 2.355 s shows one. The spawn tick is
  therefore ≈ t = 2.38 s ± 1 tick.
- **The pot grows out of the ground line.** From t = 2.389 to 2.542 s (9.2 ticks) the mask of the
  pot's clay colour **keeps its bottom row on one fixed screen row** (row 164 of my 360-px-wide
  re-scale = the placement-y line) while its height grows 2.7 → 42.7 px (game px, ±1): 40 px in
  9.2 ticks = −4.3 px/tick, the code's −4.0 for 10 ticks [V/derived]. Only then (t = 2.577 s) does the
  bottom row leave the line. **That is the clipped rise of §2.25.d.**
- **Chunks start with the pot.** Grey chunks are on screen in the first frames that show the pot
  (t = 2.41 s), thrown up and out on both sides of it, four different sprites in several sizes,
  falling past and below the grass line by the last frame (t = 3.2 s, ≈ 50 ticks); several are drawn
  **in front of the pot's edge** and in front of the stump art. About 10–12 are seen at once (16 minus
  those not yet above the line or already off-screen).
- **Pose sequence of the first hop** (height of the clay-colour mask, game px; the mask misses the
  dark rim, bias ≈ −5 px on the tallest): 62, 59, 60, 60, 60 at t = 2.577, 2.611, 2.646, 2.716, 2.736 s (the
  65-px pose), then 43.6, 42.7, 42.7 at 2.757, 2.827, 2.861 s (the 49-px pose), 33.8, 33.8 at 2.896, 2.931 s (the
  40-px pose), 29.3 at 2.966 s (the 28-px pose). So the pot is **thinnest and tallest while it rises, then
  49, 40, 28 px tall while it falls**: pose 3 (`CLAY` keyframe 4, 20×65) while vy < 0, pose 5 (kf 6,
  28×49), pose 6 (kf 7, 32×40), pose 7 (kf 8, 36×28), which is the pose-number reading of §2.25.g. The
  keyframe-index reading of §2.24.a predicts the opposite order (40–49 while rising, 65 while falling) [M].
- **Hop height and timing disagree with the derived first hop** [M vs derived; open, Q73(b)]: the
  measured landing is at ≈ 37–41 ticks after the spawn (derived 41 ✓), but the measured apex is only
  **≈ 11–16 px above the line** (bottom row 18 rows = 16 px; true bottom ≈ 6 rows lower) at t = 2.72–2.74
  s, 21 ticks after the spawn, against 30 px at tick 26 derived from `vy` −4.0 at the line and gravity 0.25.
  Mask bias, the colour threshold and the camera (y moves ≤ 3 px) do not explain a factor 2; a
  native-resolution track of a second recording is the test.

#### §2.25.g Corrections to §2.24.a: the `CLAY` pose number [V + M]

- **Rule.** The pose byte (`+0x6B`) is a *pose* number; `0x416210` converts it to the keyframe
  index by counting keyframes whose flag word has bit `0x80` (`0x41629A`–`0x4162C1`: walk forward, `dec di` per
  flagged keyframe; pose 0 is special-cased to index 0, `0x416230`–`0x4162C1`), and the draw `0x40C270`
  draws **every keyframe from that index up to and including the next flagged one** (`0x40CE57`–`0x40CE6A`).
  The number of poses is `[clip+0xA]` = the count of `0x80` flags (`0x4160E0`) — **11** for `CLAY`.
- **`CLAY` keyframe 0** (sprite byte 169, step 0, flags `0x0002`) has **no** `0x80` flag, so it is the
  first keyframe *of pose 0*, together with keyframe 1 (36×28, flags `0x0680`): **pose 0 = the open pot**
  (36×28, offset (−15, −27)), not "the contact keyframe: nothing drawn". Pose `p` ≥ 1 = keyframe `p + 1`.
- **So the hop poses of §2.24.a draw** [derived]: vy < −3.0 → pose 2 = kf 3 (28×49, (−11, −48));
  vy < 0 → pose 3 = kf 4 (**20×65**, (−9, −64)); vy < 2.0 → pose 5 = kf 6 (28×49); else pose 6 = kf 7
  (32×40, (−14, −39)); the landing timer: 24 → pose 7 = kf 8 (36×28, open art); 20 → pose 8 = kf 9
  (44×27); 16 → pose 9 = kf 10 (**60×17**, flat); 12 → pose 10 = kf 11 (44×27); 8 → pose 0 = kf 1 (36×28,
  open art); 4 → pose 1 = kf 2 (32×40). The squash then stretch is monotone in width/height, with
  no empty frame; §2.24.a had an empty frame (pose 0) every cycle.
- **What was wrong in FL38** (`pot_hop.pot_art`): `k = hop_pose − 1` picks `clip.poses[k]`
  where `poses[j]` is **pose j** (the loader drops the non-art keyframe 0 and groups by `0x80`), so
  it draws pose `hop_pose − 1`, and pose 0 draws nothing. The fix is `index = hop_pose` (no `− 1`,
  and pose 0 draws `poses[0]`, the open pot).
- **Caveat on the maintainer's FL38 ground truth** "a closed pot has its lid on": the lid-bearing art
  is poses 1–3, 5, 6 (kf 2–4, 6, 7) and the squashed 8–10; the **open art appears in poses 0 and 7**,
  i.e. for 4 + 4 of the 63 ticks of a steady cycle (ticks 32–35 and 48–51), when the hero sees the
  open pot hop. Whether the lid is really absent in that frame is the maintainer's to check [H].

#### §2.25.h Builder list (FL39 build card), fix list and known-answer tests

Items are ordered by value; none changes the file format; every number is above.

1. **Pot art (a one-line fix + a test)** — `pot_hop.pot_art`: `index = pot.hop_pose` (pose 0 draws
   `clip.poses[0]`); all other hop arithmetic stays.
2. **Ground clip** — a rising (`rising`) pot is drawn with every row below its placement y removed
   (`y_row ≤ pot.y`); implement as a clip line in `render.draw_pots` (and keep it for a hit during
   the rise). Without it the pot appears over the terrain.
3. **`ROCK` burst** — on the tick a flag-`0x2000` pot is created (`hits._spawn_placement`),
   create one burst of 16 particles with the §2.25.e distributions; its own random stream (like
   `LEMMING_SEED`, never the hero's; the original's `0x43AAD0` stays unported), per tick
   `vx → 0 by 1/128`, `vy += 0.1875`, `x += vx`, `y += vy`; draw the 4 sprites `i mod 4` (slot 6) at
   the top-left, clipped at the placement y while vy < 0; remove when no particle is in
   x ∈ [−32, 352], y ∈ [−32, 272] of the screen; sound `0x3D` (`ZOMBIE1`) once, on the spawn tick; draw
   the burst after the pot in the same depth bucket (the recording shows chunks in front). Entities
   count into the shared pool (§2.23.b); a full pool → no burst.
4. **Pot release** — replace `POT_DELAY_TICKS` for the release by the post-hit physics of §2.25.c
   (`vy += 0.375`, land on `vy ≥ 0 and y ≥ rest`, release on that tick); keep 40 for the shatter
   delay only; spawn the content as entities: the coins of §2.16.e with the `0x4645E8` table
   (extend `COIN_VELOCITIES16` to 8 entries), coin loop index `n − 1 … 0`, y − 16; a `HELM` item
   (vx ±1.25 by hero vx sign, vy −5.5, delay 40, clipped to pot y − 23 until it falls, pick-up
   sound `0x14`; helmet or spare helmet at the pick-up) and an `UP` item (vy −0.5, pick-up sound
   `0x03`).
5. **Sound** — `ZOMBIE1` (`0x3D`) at the burst; the helmet/coin/UP pick-up sounds above.
6. **Known-answer tests** [derived unless marked]:
   - `new_pots(level)` on L1 yields p1 `[0, −5, 0]` and `exists` False for all three until the
     generators 15, 25, 37 fire (existing); a synthetic level with p1 = 1 → `UP`, p1 = −8 → 8 coins
     with table entries 7…0.
   - Rise: pot placement y 560, spawn tick 0: rows visible of the 28×49 pose at tick n = clip of
     `49 − (40 − 4n)` for n = 1…10 (13, 17, 21, …, 49); 0 rows is not reached (d = 36 at n = 1); **bottom
     row ≤ 560 on every tick** [V clip rule]; vy −4.0 until tick 10; y = 560 on tick 10; first gravity on tick 11
     (`vy` −3.75); apex 30 px above rest on tick 26; first bounce tick 41 (§2.24.d).
   - Release (`release_sim.py`, k = updates after the hit tick): v₀ −5.0 at rest → k = 26; v₀ −4.0
     at rest → 21; v₀ −4.0, 40 px below the line → 11 (the pot snaps to the line); v₀ 0, 30 px above →
     13; the coins/`HELM` exist from that tick and cannot be picked up for 40 more ticks.
   - Burst: the §2.25.e known answers: particle (0,0,0,0): (509, 560) → tick 1 (507, 556), tick 10
     (489, 531), apex tick 21 at y 521, back at 560 on tick 41; particle (15,15,15,31): first drawn on
     tick 3; apex tick 34 (104 px); `i mod 4` sprite sizes 20×15, 16×14, 12×9, 8×8; init ranges
     x ∈ [x−12, x+3], y ∈ [y, y+15], vx ∈ [−2.0, 1.75], vy ∈ [−6.328125, −3.90625] over 10⁴ seeds;
     the sound is requested once; the child ends the tick after the last particle left the window.
   - Pose: after fix 1, with a ROCK pot, ticks 1–13 draw pose 2 (28×49), 14–25 pose 3 (20×65), 26–33
     pose 5 (28×49), 34–41 pose 6 (32×40), 42–45 pose 7 (36×28), 46–49 pose 8 (44×27), 50–53 pose 9
     (60×17) [derived; ROCK shifts the FL37 table by the 10-tick rise].

**Implemented in FL40** (`engine/rock.py`, `engine/pot_items.py`, `engine/hits.py`, `engine/pot_hop.py`, `engine/render.py`): items 1-5 above and the known answers of item 6 as unit tests (`tests/unit/test_rock.py`). No layout claim changed. Not in the exe port and so [H]: the burst's seed (`rock.ROCK_SEED`), the item pick-up box, the `UP` wobble turn-around, the coin's own initial clip at pot y - 20 (not drawn), and the burst/items taking slots of the shared pool.

#### §2.25.i What stays open

Q73: (a) the update order of a freshly created entity (same tick or the next); (b) the apex of the
first hop (11–16 px measured vs 30 px derived; §2.25.f); (c) whether the lidless open art of poses 0/7
really appears in the hop on the recording (a native-resolution crop); (d) the other three callers of
`0x42BBD0` (`0x4185EE`, `0x422A7F`, `0x42E513`) and what `0x42BFFE`'s `ROCK` shares with them; (e) the
pick-up of the weapon icon (p1 ≥ 2), which L1 does not use.

### 2.26 Hero speed on slopes and the steep-slope slide with `Down` (2026-12-06, FL39)

Maintainer playtest 2026-12-05, item 2: *"Walking uphill should be slower than normal; when going
down and pressing crouch there is an animation (in the recording)."* Grades as §2.25. `vB.webm`
(5.3 s, 144 frames) is the recording; my own viewing and a scratch tracker (SAD block matching of the
foreground between consecutive frames, 1.125 px per game px; ±0.9 px/tick) are the [M].

#### §2.26.a Verdict

1. **Both are in the executable, and the engine models neither.** The hero's horizontal rule is
   the table at `0x464450` (§2.17.d), indexed by the **floor kind** the probe found at the end of
   the previous tick (`0x52C574`: 0 flat, 1 shallow, 2 steep) and by the **mirror bit**
   (`0x52C5B0`: the cell rises to the right). The engine only ever selects the flat and air rows
   (`entities.py`: "NOT modelled: rows 2, 3, 6, 7").
2. **Uphill is slower, downhill faster [V]:** shallow (kind 1) cells, walking: flat 3.0 px/tick,
   **uphill 2.0, downhill 3.5**; with the run key (held bits `0x000A`) shallow = flat = ±4.0, no
   penalty. Steep (kind 2, 45°) cells: **the hero cannot walk up** — whichever key is held, `vx` is pulled to
   the downhill speed **4.0** (5.0 with run), 0.09375/tick with no key, 0.125 with the downhill key,
   0.0625 with the uphill key.
3. **The "crouch animation on a downhill" is `TUMB` (§2.14.g), the roll**: `Down` held on the
   ground with the floor kind 2 sets state `0x8` instead of the duck (`DUCK` is refused on kind 2,
   `0x410A5C`–`0x410A64`). The slide itself is not part of `TUMB`: it is the steep row's automatic
   slide, which the hero does with or without `Down` (then with the `RU45` clip). Our engine zeroes
   `vx` whenever `Down` is held on the ground (`state.step_player`: "[H] Holding Down on the ground
   suppresses horizontal input"), so it cannot slide at all.

#### §2.26.b Which row, which direction, which speed [V]

- **Row choice** (`0x40FC2D`–`0x40FC8D`): 9 if the death timer `0x59C708` ≠ 0 (a 10th row at
  `0x464528`: −1.0 / +1.0, rest 0, accel 0.125, decay 0.0078125 / 0.09375; **the table has 10 rows**,
  §2.17.d said 9); 8 if pushing; else 0 airborne, else `0x52C574 + 1`; +4 when held bits `0x000A`.
  `0x52C574` and `0x52C5B0` are latched at `0x410C6B`–`0x410C87` from the probe `0x413B90` at the
  new x and the old y: **the row at tick n uses the kind found at the end of tick n − 1.**
- **Mirror.** For a mirrored cell (rises to the right; `0xD8`/`0xE8`/`0xF8`) fields 0 and 8 are swapped
  and negated, and the rest target `+4` is negated (`0x410392`–`0x4103B0`, `0x410443`–`0x41045F`).
  Unmirrored rows:

  | | max left | max right | rest target | accel | over-speed decay | no-key decay |
  |---|---|---|---|---|---|---|
  | 1 flat | −3.0 | +3.0 | 0 | 0.125 | 0.0078125 | 0.09375 |
  | **2 shallow ↘** (`0xD0`/`0xE0`) | **−2.0** (uphill) | **+3.5** (downhill) | 0 | 0.125 | 0.0078125 | 0.09375 |
  | **3 steep ↘** (`0xF0`) | **+4.0** | **+4.0** | **+4.0** | 0.125 | 0.0625 | 0.09375 |
  | 5, 6 run, flat or shallow | −4.0 | +4.0 | 0 | 0.125 | 0.0078125 | 0.125 |
  | 7 run, steep | +5.0 | +5.0 | +5.0 | 0.125 | 0.0625 | 0.125 |

  So on a shallow ↗ cell (mirror) walking right is capped at 2.0 and walking left at 3.5.
- **The rule** (`0x410356`–`0x4104AB`, §2.17.d): left held and not ducking: if `vx` < max-left, `vx :=
  approach(vx, rest, over-speed decay)`, else `vx := max(vx − accel, max-left)`; right mirrored; neither
  (or ducking): `vx := approach(vx, rest, no-key decay)`. **On a steep row max-left = max-right = rest =
  +4.0**: from rest, `vx` < max-left, so even with the uphill key the hero *approaches +4.0* at the over-speed
  decay 0.0625 (with the downhill key `vx := min(vx + 0.125, 4.0)`, with no key
  `approach(vx, 4.0, 0.09375)`).
- **Over-speed carries on.** A hero that reaches a shallow uphill cell at 3.0 is above its new
  maximum 2.0, so the slow decay 0.0078125/tick applies: it needs 128 ticks to fall to 2.0. L1's shallow
  slopes are 32 px long (§2.9.b, kind-1 cells `0xD0`/`0xE0` in pairs), so **uphill slowness shows
  only when starting from rest or after a stop on the slope** [derived].
- **No geometry scaling.** `x += vx` (`0x410C24`–`0x410C37`) whatever the slope; y follows the floor
  probe (`0x410F09`–`0x410F5E`). On a 45° cell at 4.0 px/tick the speed along the slope is 4·√2 =
  5.66 px/tick [derived].
- **Steep cells in `MEDIEVAL`** [M]: plane 0 has three 6-cell (96 px) runs `0xF0` descending right, at
  (1648, 272), (2128, 272), (2688, 288); the longest runs elsewhere are 9 cells (plane 1), 12 cells
  (plane 2, x 2496, y 400) and none in planes 3, 4, 6, 9, 10.

#### §2.26.c `Down` on a slope: `DUCK` or `TUMB` [V]

- **`DUCK`** (`0x410A47`–`0x410AC1`): `Down` held (`0x464435` bit `0x40`), state `& 0x109` = 0 (not
  airborne, not tumbling, not throwing) and **floor kind ≠ 2**: sound `0x09` on the first tick, state
  `0x4` set, facing from the left/right bits; releasing `Down` clears it at once unless state
  `0x100`. **While `0x4` is set the left/right keys are ignored** (`0x410362`–`0x41036D`: the first branch
  needs state `0x4` clear), so `vx` takes the no-key path: **it decays by 0.09375 per tick on flat
  ground** (a 3.0 hero skids ≈ 32 ticks), it is **not zeroed**. The engine's `vx = 0` is wrong
  (§2.26.e item 3) for every floor.
- **`TUMB`** (`0x410757`–`0x4107AB`): `Down`, not airborne (`0x1` clear), kind = 2: sound `0x33` with
  lock 30 on entering (not on re-arm), `0x46AB4C` := 180, `0x4770B0` := 3, state `0x8` set. **State `0x8` has no
  motion of its own** (read only by `0x410778` and the clip selector `0x411C56`: `TUMB`, 9 poses, rate 64 → 36
  ticks per loop [M/derived]). Leaving: not (`Down` and kind 2) → cleared when the clip wraps or the hero is
  airborne (`0x4107AD`–`0x4107C9`): the roll plays to the end of its loop after `Down` is released, and
  keeps sliding.
- **The slide** is therefore row 3 (or 7): from the first tick on a steep cell `vx` rises toward +4.0
  (mirror: −4.0) with no key at 0.09375, with the downhill key at 0.125 [V]; speed tick-by-tick [derived]:
  no key from rest, `vx` = 0.09375·n (n = 1 → 0.09375, n = 10 → 0.9375, n = 42 → 3.9375), **4.0 on tick 43**
  (approach does not overshoot); distance after 43 ticks 4 + 0.09375·(1 + … + 42) = **88.66 px**; a
  6-cell run (96 px) is left on tick 45 at 4.0 px/tick. With the downhill key: 4.0 on tick 32, distance
  after 32 ticks 0.125·(1 + … + 32) = 66 px. On the flat after the run, no key: 4.0 → 0 at 0.09375/tick takes 43
  ticks and ≈ 83 px (Σ over ticks 1–42 of 4.0 − 0.09375·j).
- **While not tumbling on a steep cell** (`Down` not held, `|vx|` ≠ 0): clip `RU45` (8 poses, rate
  73, but overridden to **`|vx| / 0x900`** per tick = 113 at 4.0, `0x411F1B`–`0x411F47`) [V].
- **After a roll** `0x4770B0` = 3 gives `DIZZ` (8 poses, rate 76 → 27 ticks per loop) while standing still,
  decremented at each wrap (`0x411DF4`), so three loops (≈ 81 ticks) unless `0x46AB4C` (180, counted
  down from the last roll tick, `0x4107D0`–`0x4107E1`) reaches 0 first; sound `0x07` (`DIZZY`) with lock
  60 at pose 3 (`0x411E1B`–`0x411E35`). [V]
- **Which sound and what else:** TUMBLE `0x33` only; nothing is spawned.

#### §2.26.d The recording [M]

`vB.webm`: the hero stands at the top of a long diagonal branch (t ≤ 1.73 s), starts to move at t = 1.76 s
and leaves at 4.0 px/tick:

| t (s) | 1.76 | 1.85 | 1.94 | 2.04 | 2.15 | 2.25 | 2.32–2.46 (mean of 5 frames) | 2.46–2.99 (mean) | 2.99–3.30 |
|---|---|---|---|---|---|---|---|---|---|
| speed (px/tick) | 0 | 0.4 | 1.7 | 2.6 | 3.0 | 3.4 | **4.1** | 3.4 | 2.1 → 0.5 |

- It **accelerates from 0 to ≈ 4.0 in ≈ 31 ticks** (0.12–0.16 px/tick²; model: 0.125 with the
  downhill key, 0.09375 without, 43 ticks), then holds **4.0–4.2**; **the cap is 4.0 and not 5.0 or 3.0** [M ±10 %].
  The camera's dy follows dx at 45° (0.6–1.0 of dx), so the slope is steep (kind 2) [derived].
- From t ≈ 2.04 s (frame 46) the hero is in a rolling, scarf-trailing pose through t ≈ 3.06 s
  (≈ 61 ticks ≈ 1.7 loops of `TUMB`'s 36), then rises to the platform and stands. The pose sequence is the
  `TUMB` roll [M, viewing], the start matching "`Down` pressed on the slope".
- The slide covers ≥ 240 game px of dx, more than L1's 96 px runs (plane 0): the recording is
  **not** the first steep run of plane 0; planes 1 and 2 have 9- and 12-cell runs [derived; which one is
  unidentified]. Flat coasting after a run adds ≈ 83 px (§2.26.c), so a 96-px run plus coasting is ≈ 180 px, still short of 240: the branch has more than one steep run, or the coasting is longer with a key held.
- **Uphill was not recorded.** `vA.webm` crosses L1's start slopes (shallow ↘ at x 160–352) and shows a
  steady **3.0–3.4 px/tick** over 45 ticks (mean 3.3, ±10 %), consistent with flat 3.0 and shallow-down 3.5
  but not separable. The uphill 2.0 cap is [V] only; **Q74(a)**.

#### §2.26.e Builder list (FL39 build card), fix list and known-answer tests

1. **Latch the floor state** — at the end of `step_player` keep `floor_kind` (0/1/2) and `mirror`
   (cell rises to the right) of the probe at the new x and old y (`level.floor_probe`), and use
   them at the start of the next tick (grounded rows only; airborne = row 0/4).
2. **Rows 2, 3, 6, 7, 9** in `entities.py` (the 6-value rows of §2.26.b plus the rest target), and the
   mirror rule (swap and negate fields 0/8 and the rest target); `MoveRow` gains `rest`. Row 5/6 are
   the same for flat and shallow; row 3/7 are the steep rows.
3. **Remove `vx = 0` on `Down`** (`state.step_player`) and implement the duck as state `0x4`: ignore the
   left/right keys while ducking, no-key decay; `Down` on a steep cell is `TUMB`, not duck (the existing
   `_update_tumb` already tests kind 2; it needs the clip-wrap exit and the 180-tick/3-loop dizzy).
4. **`RU45`** clip on steep ground with `|vx|` ≠ 0 and no tumble (rate `|vx|/0x900`); **`DIZZ`** after a roll
   (3 loops, sound `0x07` at pose 3, lock 60); `TUMB` loops until the wrap after `Down` is released.
5. **Floor following on steep cells** — the hero already follows `floor_at`; check that the 45° cells keep
   it grounded at 4.0 px/tick (probe `rows = 4`, snap ≤ 18 px, §2.9.d).
6. **Known-answer tests** [derived, exact fixed point]: from rest on a flat cell with Right held `vx` =
   0.125·n, 3.0 on tick 24; on a shallow ↗ cell (mirror) Right held: 2.0 on tick 16, then constant; Left
   held on it: −3.5 on tick 28; on a steep ↘ cell from rest: no key 0.09375·n, 4.0 on tick 43,
   x = 88.66 px after 43 ticks; Right held 0.125·n, 4.0 on tick 32; Left held (uphill) 0.0625·n, **never
   negative** (the hero cannot climb); run key: row 7, 5.0, no-key 0.125·n; ducking from 3.0 on flat:
   `vx` 3.0 → 0 in 32 ticks (0.09375/tick), not 0 at once; `Down` on a steep cell: state `0x8`, sound `0x33`
   once, 180 → `DIZZ` counters; row 9 −1.0/+1.0 while the death timer runs; the latch: a hero stepping
   from flat onto a shallow cell uses row 1 for that tick and row 2 from the next.

**Implemented in FL41** (`tests/unit/test_slopes.py`): items 1–4 and 6 and the floor-following check of item 5
(a 45° ramp at 4.0 and 5.0 px/tick stays grounded each tick). Rows 2, 3, 6, 7 and 9 are in `entities.py`
with the mirror rule; row 9 is not selected by `step_player` (the dying hero runs `step_dying`). The
duck, tumb and dizzy decisions use the floor kind latched in the same call (probe at the new x and the old y), not
the previous tick's. `RU45` pose rate is `|vx| // 0x900` (113 at 4.0). Not checked against the original: the
`DIZZ` counter on a second roll (Q74 d).

#### §2.26.f What stays open

Q74: (a) the uphill cap 2.0 on a recording (L1 start slope: a rising shallow cell); (b) the steep-cell
height rule when `|vx|` > 4 (the landing gates, §2.9.d; the grounded entry block `0x410F63` was traced by FL93, §2.46.c — only its platform branch stays open); (c) which level and plane `vB.webm` is, and
whether its branch is one 12-cell run; (d) the DIZZ counter's reaction to a second roll.

### 2.27 The hero's helmet hurt (`OUCH`): one-shot in the air, then a blinking invulnerability (2026-12-06, FL42)

Maintainer playtest 2026-12-05: "the hurt animation loops the same way the die animation was looping". Unlike `OHNO` (§2.22, which does loop in the original), `OUCH` does **not**. Evidence: `LOMAX.EXE` disassembly (`objdump -d -M intel`), graded [V]/[M]/[derived]; the recording is *our* engine (`vC_hurt_loop.webm`, kept outside Git).

#### §2.27.a Verdict [V unless marked]

- **One timer, two phases.** `0x59E938` is set to **180** by the helmet hurt (§2.10.d, `0x412F05`). While it is **> 0** the input is cleared and it counts down (`0x4100D0`–`0x4100E7`). **Touchdown negates it** (`0x410EC8`–`0x410ED3`: `> 0` → `neg`), after which it counts **up** to 0 (`0x4100EF`–`0x4100F9`) and the input is live again. So the whole window is **180 ticks from the hit** (elapsed + remaining) [derived], but only the **airborne part is input-locked and shows `OUCH`**.
- **`OUCH` is one-shot [V].** Selector row 10 (`0x41173E`–`0x411766`, air branch, `0x59E938 > 0`) selects `OUCH` with `0x416110` and then sets entity flag `0x1` (`0x41175F`), the one-shot flag; the advance `0x4161B0` holds the last pose instead of wrapping (`0x4161D3`–`0x4161DF`; contrast `OHNO`, §2.22.a). `OUCH` has 3 poses at rate 34/256 per tick (§2.6.2 row 10): the last pose is reached after 2 × 256/34 ≈ **15 ticks** and held [derived]. The row needs `0x59E938 > 0` and the air branch, so **it ends at touchdown** (timer negative); the ground branch runs as usual.
- **After touchdown [V code, derived timing].** The hurt sets state `|= 0x3` (§2.10.d), so bit `0x2` ("straight jump") is set and touchdown arms the landing counter `0x59F1CC` := 10 (`0x410E96`–`0x410EB4`, §2.9): the hero shows **`LND1` for up to 10 ticks** (cut short by left/right, row 26), then the normal ground clips. No `OUCH` is drawn on the ground.
- **Knockback [V].** vx := ∓2.5 away from the source (`0x412F1E`–`0x412F3C`, unless state `0x200`), vy := −5.0 (`0x412F05`–`0x412F14`). Flight is ordinary air physics: gravity 0.125 (§2.9) and, with no key, the air row 0 decays `|vx|` by 0.03125 per tick (§2.17.d), so 2.5 reaches 0 in **80 ticks** — the flight time of a −5.0 launch on level ground, 2 × 5.0 / 0.125 = 80 ticks, ≈ 100 px of travel [derived]. **Facing does not change during the flight**: the facing update (`0x4104B9`–`0x41050A`) is jumped over while `0x59E938 > 0` (`0x4104B0`–`0x4104B7`), so a hero knocked backwards keeps looking at the enemy [V by branch].
- **Invulnerability [V].** The hurt routine refuses while `0x59E938 ≠ 0` (`0x412E3F`–`0x412E46`, both signs) and the contact loop is skipped while it is `≠ 0` (`0x40FEB5`–`0x40FEBC`): **no contact hurts for the whole 180 ticks**, in flight and after landing. Not covered: the **pit** (`0x4101B4`–`0x410216` reads no timer, so a fall still kills) and the water rule (§2.10.d). Handlers that write the 300 death timer themselves gate on `> 0` only (`Airs` `0x41BE45`, `Forc` `0x41C0A3`; none in L1), so they can kill in the negative (post-landing) phase [V by address]. A rope grab is blocked only while `> 0` (`0x413D7E`–`0x413D85`, §2.15).
- **Blink [V code; rate is display-bound].** While the timer is **< 0** the hero's entity word `+0x78` gets `0x2000` every tick (`0x40F150`–`0x40F163`; cleared when the timer ≥ 0, `0x40F16A`). The actor blit counts that word up once per **rendered** frame (not on catch-up ticks, `0x461C8C` ≠ 0; `0x40C2E1`–`0x40C2EF`) and skips the sprite on some counts: with the measured frame rate `0x461C60` **≥ 30** it is hidden when bit `0x2` of the count is set (2 shown, 2 hidden: 15 Hz at 60 fps), below 30 when bit `0x1` is set (alternate frames) (`0x40C2FA`–`0x40C314`; the skip flag is read at `0x40C626`). The blink therefore covers only the **grounded** remainder, is absent in flight, and is tied to the display, not the logic tick.
- **Sound [V].** Sound `0x22` (`OUCH`) once, on the hit tick (`0x412EE0`–`0x412EE4`); the engine already plays it (`contact.py`).

#### §2.27.b Our engine against it [V code, M recording]

| | Original | Engine (`engine/contact.py`, `state.py`) since FL43 |
|---|---|---|
| Clip | `OUCH` one-shot (holds pose 2), in the air only | `OUCH` one-shot: pose `min(phase >> 8, 2)`, cleared at touchdown [V] |
| Input | cleared until touchdown | cleared until touchdown; live from the next tick [V] |
| Landing | timer negated, input back, `LND1` ≤ 10 ticks | timer negated (`touch_down_hurt`), `jump_straight` set by the hit so `LND1` ≤ 10 ticks [V] |
| Invulnerability | 180 ticks total | 180 ticks total: counts down while > 0, up while < 0 [V] |
| Blink | after landing, display-bound | `blink_frames` +1 per tick while the timer is < 0; `hero_blink_hidden` (2 shown / 2 hidden ≥ 30 fps, alternate below), no gameplay effect [H]: assumes one render per tick, the real rate is display-bound |
| Facing in flight | frozen | frozen (`step_player` skips the facing update while `hurt_clip` is set) [V by branch] |

Flight time: the engine's air gravity is **0.375** (§2.9), so the −5.0 launch lands on level ground after 2 × 5.0 / 0.375 ≈ 27 ticks (measured: tick 26 on a synthetic floor) [derived], not the 80 ticks §2.27.a derives with 0.125 (the death-hop gravity); the knockback vx also holds 2.5 until touchdown in the engine (no 0.03125 decay). Not reconciled here (Q75).

Recording [M, `vC_hurt_loop.webm`, 9.4 s, window title `fps=48.4`]: from t ≈ 6.6 s to ≈ 9.3 s (≥ 2.7 s) the hero stands on the ground by a pot and cycles a 3-pose hunch (head forward, head back, face turned) — the `OUCH` loop on the ground — and leaves it at ≈ 9.3 s, when another pose appears (the window ending). The hit instant could not be read off 5–10 fps crops (the camera scrolls), so the in-air duration is **not measured**; the grounded loop is the defect and the code explains it.

#### §2.27.c Builder list (FL42 build card), known-answer tests

1. **`OUCH` is one-shot**: pose = `min(phase >> 8, 2)`; known answer: `phase = 34 × 15` → pose 2 and still 2 on any later tick (a wrap to 0 fails).
2. **End `OUCH` at touchdown**: on landing with `hurt_timer > 0` set `hurt_timer := −hurt_timer`, clear `hurt_clip`, give the input back; known answer: a hit on level ground at tick 0 → `hurt_clip == ""` from the landing tick (≈ 80, ± 2), `hurt_timer` < 0 until it reaches 0 at tick 180 (± 1); a `Right` held from tick 81 moves the hero.
3. **Count up while negative**, contact still skipped (`≠ 0`): a contact at tick 120 → no effect; at tick 181 → hurt again.
4. **`LND1` after the hurt landing** (state bit `0x2` is set by the hurt): `LND1` ≤ 10 ticks, 1 tick with `Left` held (§2.9).
5. **Blink**: while `hurt_timer < 0`, skip the sprite on a render-frame counter (2 shown / 2 hidden at ≥ 30 fps, alternate below); no gameplay effect. The count starts after `0x2000` is set, first rendered frame n = 1 is shown (≥ 30 fps).
6. **Facing frozen** while `hurt_timer > 0`: hit from the right while facing right → knocked left, `facing` stays right.
7. The pit stays lethal in the window (already true).

#### §2.27.d What stays open (Q75)

(a) The hit instant and in-air duration of the recording (needs a tick-stamped capture); (b) a hurt while standing on a slope (same floor test, not run); (c) the order of the touchdown negation against the `0x4100D0` decrement (± 1 tick); (d) the retail blink count (needs a retail capture).

### 2.28 The original's keys, and the helmet on the hero's head (2026-12-07, FL44)

Maintainer playtest 2026-12-05: *"After picking up a helmet it does not appear on my head, also I cannot throw it (I am not sure what button to press?)"*. Two gaps on `origin/main` (5ce4df1), both measured: (a) `src/lomax_modern/input.py` `Keymap` has fields `left/right/jump/down/up/run` only — `Input.throw` (`engine/entities.py`) exists and the engine honours it (FL15c), but `Keymap.default()` never sets it, so `play` can never throw; (b) `engine/render.py` draws the helmet *projectile* (`draw_helmet`) and the HUD spare (FL13), nothing draws a *worn* helmet, and the hero is drawn from the whole-body layer alone (`anim_clip.resolve_body_poses`), which is the bare head. Evidence: `LOMAX.EXE` disassembly (`objdump -d -M intel`), the maintainer's recordings (frames viewed, none copied) and a scratch render of the hero's sprites (not committed).

#### §2.28.a The input layer [V unless marked]

- **Keyboard only, through DirectInput.** `0x406A34`–`0x406A86` reads the 256-byte DirectInput keyboard state (`IDirectInputDevice::GetDeviceState`, vtable `+0x24`, 256 bytes) into `0x46A0A0` and keeps bit `0x80` of each byte; the key index is therefore a **DirectInput scancode (DIK_\*)**, i.e. a *physical key position*, not a character. The per-tick poll `0x416660` (calls `0x4068C0`) turns the table at `0x4643C0` into the held word `0x464434` and the newly-pressed word `0x464438` = held & ~previous (`0x4168C9`–`0x4168D9`; §2.14.b). The only code that ORs bits into `0x46443C`/`0x46443D` is this routine (the one other path replaces the held word from a recorded demo, `0x416811`–`0x416896`, §5), so **no joystick or pad bit reaches the held word** [V by scan]; the DirectInput joystick/force-feedback set-up at `0x406AF0`–`0x4093D4` is not traced [H].
- **The table** — 13 `u32` DIK codes at `0x4643C0`, initialised data, one profile name each (strings at `0x461174`–`0x4626F8`):

| Slot | Name (`Controls`) | DIK | Default key | Bit set | `or` at | Consumer |
|---|---|---|---|---|---|---|
| 0 | `Left` | 203 | ← | `0x8000` | `0x4166E4` | move |
| 1 | `Right` | 205 | → | `0x2000` | `0x4166FC` | move |
| 2 | `Up` | 200 | ↑ | `0x1000` | `0x416712` | rope climb (§2.15.i) |
| 3 | `Down` | 208 | ↓ | `0x4000` | `0x41672A` | duck / roll (§2.26) |
| 4 | `Jump` | 17 | **W** | `0x0040` | `0x416740` | **jump, and SPIN** (below) |
| 5 | `Shoot` | 18 | **E** | `0x0020` | `0x416756` | **helmet throw** (below) |
| 6 | `Ability` | 16 | **Q** | `0x0080` | `0x41676C` | weapon key (§2.14, glide with weapon 1) |
| 7 | `Select` | 57 | **Space** | `0x0100` | `0x416782` | **weapon wheel: opens it (new press on the ground) and closes it** [V] (§2.43.b, §2.43.d) |
| 8 | `Run` | 157 | **Right Ctrl** | `0x0008` | `0x416798` | **run** (below) |
| 9 | `Helm` | 31 | **S** | `0x0010` | `0x4167AE` | drop the spare helmet (§2.14.f) |
| 10 | `LookDown` | 209 | Page Down | `0x0001` | `0x4167C4` | camera −40 (§2.11.f) |
| 11 | `LookUp` | 201 | Page Up | `0x0004` | `0x4167DA` | camera +40 |
| 12 | `Pause` | 25 | **P** | `0x0800` | `0x4167F0` | pause on the new-press edge (`0x403F40`–`0x403F57` → `0x404A18`) |

  (The `or` column is the VA of the `or BYTE PTR [0x46443C/D]` of that slot; each slot is `mov eax, [0x4643C0 + 4n]` / `cl = [eax + 0x46A0A0]` / `test cl, cl` just before it, e.g. `0x416731` for `Jump`. `Left`/`Right` and `Up`/`Down` are `else`-chained, below.) The default codes are the initialised bytes [M: read from the file, `python3 -I bytes.py "$EXE" 4643c0 13 u32` → 203 205 200 208 17 18 16 57 157 31 209 201 25]; the *names* of the slots are [V] (the profile strings are pushed next to the same table in `0x40300F`–`0x403186`/`0x403CFE`–`0x403E1F`); the DIK→key reading is the DirectInput 5/7 constant table [M, `dinput.h`, not game data].
- **Priority.** Left beats Right (slot 0 `or`s `0x8000` then jumps over slot 1) and Up beats Down (slot 2 over slot 3); Jump/Shoot/Ability/Select/Run are independent. The engine's "both held ⇒ neutral" (`Keymap.update`) is therefore a modern choice, not the original's [V by branch].
- **Remapping.** The table is **read at start-up** by `0x4578B6` with the section `Controls` and the slot name as entry name and the table value as default (`0x40300F`–`0x403186`), and **written back** by `0x4551B7` (`0x403CFE`–`0x403E1F`) from a key-assignment dialog (`0x402170`–`0x402390`, 13 rows seeded from the table at `0x40232D`). Both are the MFC profile routines [M: call shape `(section, entry, value)`]. `InitInstance` passes the string `Psygnosis` (`0x46276C`) to `0x457792` just before (`0x402F3D`), the MFC `SetRegistryKey` shape [M], so the store is **`HKCU\Software\Psygnosis\Lomax\Controls`** (§7 already names `HKCU\Software\Psygnosis\Lomax`); the install holds no `.INI`. Whether a given player has remapped anything is unknowable from the install: a missing value gives the defaults above [V by the default argument].
- **No control-scheme choice.** The four action masks come from row `[0x464580]` of the table at `0x464588` (§2.14.b); `0x464580` has **no direct writer** (only the read at `0x40FB09`) and is 0 in the file, so **row 0 is the only row** — jump `0x0040`, throw `0x0020`, weapon `0x0080`, spare `0x0010` [V by scan; closes the "how a player picks a row" [H] of §2.14.b].

#### §2.28.b Which key does what [V]

- **Helmet throw = `Shoot` = `E` (DIK 18, bit `0x0020`).** The throw test is `0x464438 & 0x52C6C8` (new press) with `0x52C6C8` = row 0's throw mask = `0x0020`, worn helmet `0x52C570` ≠ 0 and no state `0x188100` (`0x4107ED`–`0x410817`). It needs **no weapon key and no weapon selection** (§2.14.d), so with a worn helmet `E` throws in L1.
- **SPIN = the jump key again (`W`, bit `0x0040`)**, not a separate button: the trigger is `0x464438 & 0x4777CC` (new press of the jump mask) while airborne (`0x410726`–`0x41074D`, §2.14.c). `Shoot` and `Jump` are different bits; the engine's two edges (`prev_jump` for SPIN, `prev_throw` for the throw) match this.
- **Run = `Run` = Right Ctrl (DIK 157, bit `0x0008`)** — the name is now [V] (the slot's profile name), the default code [M]. The hero's movement row adds 4 when held bits `0x000A` are set (`0x40FC65`, §2.17.d); bit `0x0002` has **no keyboard source** (no slot `or`s it) and can only come from a demo word [M], so on a keyboard run is exactly this key.
- **Jump is `W` and Up is the arrow key** in the original; the engine binds `W` to *up* (rope) and Space to jump. Space is the original's `Select`.

#### §2.28.c The worn helmet is a layer of the hero's own clips [V mechanism, M art]

- **Mechanism [V].** A clip pose is a run of keyframes (§2.6.2 d); a drawn keyframe is **skipped when bit `(flags & 7)` of the actor's mask `actor+0x70` is set** (`0x40C72A`–`0x40C740`, §2.6.2 d "Low flag bits"). The hero's mask is `0x59F270`: zeroed at level build (`0x40F903`, `0x40F923`) and then written **every hero tick** at `0x41050F`–`0x410523`: **helmet worn (`0x52C570` ≠ 0) → clear bit 1** (`and WORD [0x59F270], 0xFFFD`), **no helmet → set bit 1** (`or BYTE [0x59F270], 2`). Slot 1 is the **small overlay keyframe** that §2.6.1 pairs with each body (usually sprite byte *n*+1 of body *n*; `JMP1`'s first pose borrows `LND1`'s overlay, type 17, below; "what the overlay depicts is open, Q37" — **answered: the helmet and its plume**). Slot 0 is the body (bare head, green hair); nothing ever sets mask bit 2 or higher, so slot 2 (the `FLO1`/`FLO2` third layer, the step-0 attachment points) is always drawn. No other code reads `0x52C570` to choose art: every other read is a gate (weapon, glide, throw: `0x410546`, `0x41063D`, `0x4107FF`, `0x410871`, `0x410990`, `0x4109FB`, `0x410B78`, `0x4119F6`, `0x411B79`, `0x42A17D`, `0x42A1D8`, `0x42A234`, `0x42F5F0`), the hurt/death/level code (`0x40F741`, `0x410240`, `0x412E75`, `0x41BEC4`, `0x41C11D`, `0x41C40E`) or the `Pots`/spare spawns (`0x41855F`, `0x41AD68`, `0x42BF13`, `0x42C8ED`, `0x42E79D`) — `grep 0x52c570` on the disassembly.
- **Which clips carry it [V by decoding `MAIN.WLD` `Hero`, 47 clips].** **29 have slot-1 keyframes**: `WALK RUN STA1 STA2 DUCK BRAK JPAD PUSH SPIN JMP1 JMP2 LND1 FLO1 FLO2 RU45 TUMB EDGE WAHL DIZZ CLIM CLI2 CLI3 CLI4 DIG1 DROW IN OUT BUI1 HEL8`. **18 have none**: `THR1 THR2 THR3 OUCH OHNO PLOP PLO2 HELI HEL0`–`HEL7 BUI2 BOOM`. `OUCH`/`OHNO` are bare (the hurt clears the flag first, `0x412EF1`; a death without a helmet never had it); `THR1`/`THR2` are body-only sprites whose **pose 0 has the helmet drawn into the body art** and whose later poses show the bare head (my render, [M]) — the throw leaves at pose 4 (§2.14.d) — and `HELI` has the helmet baked in. All hero sprites use palette slot 0 (`flags` = 0, §2.24.c), so the overlay needs no new palette.
- **Placement [V]** (`dx`, `dy` are the keyframe's own `i16`; left = x + dx, top = y + dy, §2.6.2 c; paint order body first, overlay on top, §2.6.2 d). First listed pose of each clip (body ends on the origin row: `-46 + 47 - 1 = 0`):

| Clip | Overlay keyframe (type, step, dx, dy, size) | Body keyframe (type, step, dx, dy, size) | bbox top, worn / bare |
|---|---|---|---|
| `STA1` | 27, 4, −8, −59, 18×21 | 26, 4, −22, −46, 44×47 | −59 / −46 |
| `WALK` | 33, 1, −6, −57, 18×23 | 32, 1, −20, −45, 36×46 | −57 / −45 |
| `RUN` | 23, 1, −6, −44, 26×13 | 22, 1, −31, −40, 60×34 | −44 / −40 |
| `JMP1` | 17, 1, −7, −48, 18×25 | 12, 1, −25, −37, 52×38 | −48 / −37 |
| `DUCK` | 3, 1, −6, −57, 20×39 | 2, 1, −22, −35, 46×36 | −57 / −35 |

  (`type` = sprite byte − 1 (§2.6.1); size is the overlay's frame `step − 1`. Facing left mirrors the overlay exactly as the body (flag bits `0x18`, §2.6.2).)
- **State over time [V].** Worn → overlay drawn on the next hero tick; **thrown** (`0x52C570` := 0 at the spawn, `0x42F44C`) → bare until the catch sets it again (`0x42FA27`, §2.14.e), i.e. the head is bare during the whole flight even though the HUD has a spare or not; **helmet hurt** → cleared at the hit (`0x412EF1`), bare for the whole 180-tick window and after — the helmet is lost, the next `HELM` pickup restores it; pickup (`0x42C8FF`, `0x42E7AF`) → worn at once. During `THR*`/`SPIN` the mask rule still runs: `SPIN` (slot-1 overlay) shows the helmet when worn, `THR1`/`THR2` have none to show (art above).
- **Recordings [M].** `playtest-1205/vB.webm` (original, 5.3 s, sampled at 1.5 fps): the hero **wears a blue helmet with a red plume above the green hair in every sampled frame** — idle and walking — i.e. the worn look; the pickup is not in the clip. `vA.webm`, `vC_hurt_loop.webm` (9.4 s, sampled at 1 fps) and `playtest-1130/playtest_video.webm` (2 s samples): bare head, green hair, no plume, empty HUD bracket, in every sampled frame. **No recording shows a throw**, so the key `E` is read from the table, not seen.

#### §2.28.d Builder list (FL44 build card), known-answer tests

1. **`Keymap.throw`** (new field, level-triggered like `jump`; the engine derives the edge from `Player.prev_throw`): default `E` (the original's `Shoot`). Use **scancodes** (`SDL_SCANCODE_E` = 8, `W` = 26, `Q` = 20, `P` = 19, `LCTRL`/`RCTRL` = 224/228, `PAGEUP`/`PAGEDOWN` = 75/78), because DirectInput codes are positions; if the keymap stays keycode-based, `SDLK_e` = `0x65`. Keep Space/↑/`W` jump; add an **original-layout preset** `Keymap.original()` (jump `W`, throw `E`, run Right Ctrl, up/down/left/right arrows only, pause `P`, look `PgUp/PgDn`, weapon `Q`, spare `S`, select Space) for a `--keys original` switch — `W` cannot be both jump and rope-up in one map. Whether to adopt the original's Left-beats-Right is a maintainer choice (current: neutral).
2. **On-screen help and docs:** `play` prints one line at start (`keys: ←/→ move · Space/W jump (again in the air = spin) · E throw helmet · ↓/S duck · Right Ctrl run · Esc quit`) and README §Controls / `docs/runbook.md` §5 gain the rows *Throw helmet — E*, *Run — Right Ctrl*, *Spin — jump again in the air*, plus a sentence that the throw needs a worn helmet (L1: from a `Pots`, §2.25).
3. **Worn-helmet draw:** draw the hero's pose as the keyframes of `Hero.<clip>` in file order with a mask: skip keyframes whose `flags & 7` is 1 unless `GameState.helmet` (slot 0 and 2 always drawn; step-0 keyframes never). Take the layer from the keyframe flags, not from a content bounding box. **Rule (FIX-M) [M]:** the overlay of a body pose is the slot-1 keyframes of the run (§2.6.2 d) that holds the body's chosen keyframe, each with its own `step` as sub-frame and identical repeats listed once. Grouping by `step` is wrong: `STA1` has 30 runs over 7 steps and `STA2` 76 runs over 10, and an overlay's `step` need not equal the body's in the same run (`STA2` run 8: overlay 7, body 8). It had piled 2+ layers on 11 body poses (`STA2` 9, `STA1` 1, `JMP1` 1: two helmets, one detached); the run rule gives 0. The mirrored `STA2` runs 38–70 (flag `0x08`) are not played by the engine's one-pose-per-step body table, so they are not drawn (Q84). Tests:
   - `STA1`, helmet worn: the pose has 2 layers, overlay (type 27, frame 3, 18×21) at (−8, −59) and body (type 26, frame 3, 44×47) at (−22, −46), body painted first; bare: body only. Same table for `WALK`/`RUN`/`JMP1`/`DUCK` (rows above; the first-listed `WALK`/`RUN` keyframes of a pose may be a step-0 attachment, which is skipped).
   - bbox top is the worn column above; with `helmet = False` the render equals today's `resolve_body_poses` output pixel for pixel (regression).
   - `OUCH`, `OHNO`, `THR1`, `THR2`, `HELI`: identical with and without the flag (no slot-1 keyframe).
   - Over `MAIN.WLD`'s 47 clips exactly 29 have a slot-1 keyframe (list above); a synthetic clip with a flag-`0x1` keyframe is drawn only while worn.
   - State: `helmet` true → overlay; throw (`helmet := False`, flight) → no overlay for the whole flight; catch → overlay; hurt with helmet → no overlay from the hit tick; `pick_up_helmet` → overlay next tick.
   - Mirrored (facing left): overlay x = `x − (dx + w − 1)` exactly as the body.
4. No engine change is needed for the throw itself.

### 2.29 The empty pot's shatter: the `BOOM` debris `0x430690` (2026-12-07, FL45)

Maintainer playtest 2026-12-05: "after attacking an empty pot there should be an animation of breaking it; currently it just disappears." Evidence: `LOMAX.EXE` disassembly (`objdump -d -M intel`, line reader `r.py lo hi` over `42c2e0 42c5ea`, `430690 4309e9`, `413e40 413fdf`, `412d10 412d5e`, `413a80 413aa3`) and a read-only probe of `MAIN.WLD` `Krug.BOOM` (integers only). Graded [V] (read in code), [M] (measured from the data file), [derived]. Closes the "removal is [H]" of §2.14.h and the `0x430840` part of Q71.

#### §2.29.a Verdict [V unless marked]

- **The pot itself becomes the debris; it is a sibling of the `ROCK` burst (§2.25.e), not the same routine.** `0x430690(pot, 0x1400)` is called from the shatter tail (`0x42C5D5`–`0x42C5DB`, after sound `0x1C` `POTBREAK` requested **by the pot** at `0x42C5CD`) and from 8 other sites (§2.12.b). No entity is created: it clears flags `0x10000` and `0x80000` (`0x4306E1`: no longer hittable) and `0x20` (`0x430816`–`0x430829`), sets depth `+0x60` := 2, resets the clip to `BOOM` (`0x416140`), update `+0x18` := `0x430840`, draw `+0x1c` := `0x4308F0`. Despawn class stays 2 (set at the first hit).
- **The body disappears on that very tick; there is no "broken pot" pose.** The pot's old draw is replaced. `BOOM` is **one pose of 7 pieces** (§2.24.b) and they are the open pot's own silhouette cut up [M]: sprite byte 93 (bank `Krug`, slot 6), (step, dx, dy, w×h): (12, −2, −14, 16×11), (11, −12, −17, 16×12), (9, 1, −27, 20×24), (8, −14, −16, 20×15), (7, −16, −27, 20×22), (10, −15, −13, 20×14), (13, −4, −11, 20×12); together x −16…+21, y −27…+1 around the pot's x/y, the open pot's own 36×28 box at (−15, −27) (`CLAY` keyframe 1) [M, probe]. So the visual is **the pot falling apart into its own 7 pieces**, no new art.
- **Particles.** Only the **first pose** is read (the loop ends at flag `0x80`, `0x43080E`), one particle per keyframe whose sprite byte and step are non-zero → **7**, in keyframe order, in one 8-slot block of the 32-block pool (`0x412D10`; pool empty → 0 particles, removed on the first draw). Per particle **2 draws of the shared LCG `0x43AAD0`, vx then vy** (`0x4307AE`–`0x430804`):
  - x = (pot x + dx) << 16, y = (pot y + dy) << 16 (`0x430794`–`0x4307AB`); the sprite's **top-left** is the particle position.
  - vx = ((r & 31) << 13) − 2.0 + trunc(hvx / 3) → **−2.0 … +1.875** in steps of 0.125 **plus a third of the hitter's vx** (`0x4307BD`–`0x4307DB`; `idiv` truncates toward 0). `hvx` is `+0x54`, written by `0x413E40` only on a **hero** SPIN/TUMB overlap (`0x413F43`/`0x413FB7`); a projectile hit (`0x20000` mark) returns earlier and leaves the stale `+0x54` of the first hit (or 0) [V by branch].
  - vy = (−50 − (r & 31)) · `0x1400` / 65536 → **−3.90625 … −6.328125**, steps 0.078125 (same law as `ROCK`; `0x46441C` = 0 in the file, else ×5/4).
- **Per tick** (`0x430840`, all particles, no timer): `vx := approach(vx, 0, 0x100)` (1/256 px/tick, `0x413A80`), then `vy += 0x3000` (**0.1875**; `0x4400` if `0x46441C` ≠ 0), then `x += vx`, `y += vy`.
- **Draw** (`0x4308F0`): each piece through `0x40AA70` with clip argument `0x4E20` = **no ground clip** (unlike `ROCK`: whole from tick 0, in front of and below the terrain). Order within the bucket = submission order, later in front [H, as §2.25.e].
- **Lifetime.** Same rule as `ROCK`: the entity removes itself (`0x412B80`, `0x4309D9`) on the first draw pass in which **no piece drew non-zero**, i.e. all are outside x ∈ [−32, 352], y ∈ [−32, 272] (§2.25.e). [derived] a piece launched at vy −3.9 is back at its start y on tick 41; the debris is gone after roughly **60–90 ticks** (screen-dependent).
- **Odd-x coin [V].** Before the debris (`0x42C59D`–`0x42C5C3`): if the pot's x is odd (`[+0x3c] & 1`) `0x42C240` creates one coin (§2.14.h) with vx = 2·`hvx` / 3, vy −6.0, **in the same tick** as the debris; even x → no coin.

#### §2.29.b Preconditions [V; derived where marked]

- **Timing.** The first hit (`0x42C067`) sets `+0x80` := 40 and the update `0x42C2E0`, whose tail `0x42C575` runs **every tick**: it decrements `+0x80` while > 0 and only when it is 0 tests `0x413E40` (`0x42C58E`–`0x42C59B`; the tick that decrements to 0 tests at once). [derived] The earliest shatter is the **40th `0x42C2E0` update after the hit tick**. A hero hit before that is simply not tested; a projectile's `0x20000` mark stays set until `0x413E40` consumes it (`0x413E5E`), so a helmet that landed during the delay breaks the pot on the first tick after it [derived from the order of the tests].
- **Not tied to the release.** The release (§2.25.c) takes ~7–26 ticks, so it has happened by the 40th in every normal case; the shatter path does not test it. A pot whose content is already −200 (`0x42C36D`) skips the release but keeps the delay.
- **Who breaks it** (`0x413E40`): (a) anything that set the `0x20000` mark (the thrown helmet, §2.14.e); (b) the hero while his clip is **`SPIN` or `TUMB`**, same plane, boxes overlapping, `0x52C568` = 0 (`0x413E97`–`0x413FD6`). Walking does nothing. The pot must still have `0x10000` (set at init, kept by the first hit).

#### §2.29.c Recordings [M]

None of the maintainer's originals shows an empty pot breaking: `playtest-1205/vA.webm` ends with the pot opened by a `SPIN`; `vB.webm` and `playtest-1130/defeat_lemming_original.webm` (contact sheets at 2–3 fps) show no pot shatter. The geometry above is code + data, **not** compared against pixels (Q77).

#### §2.29.d Builder list and known answers [derived, exact 16.16]

1. On the shatter hit (§2.29.b): play `POTBREAK`; coin if `x & 1` (vx 2·hvx/3, vy −6.0); remove the pot body at once; create **7 pieces** from `BOOM` pose 0 (keyframe order, `Krug` slot 6) at (pot x + dx, pot y + dy), top-left anchored, in front of the terrain, **no ground clip**.
2. Per piece, draws in the order vx, vy: vx = (r&31)·0.125 − 2.0 + trunc(hvx/3); vy = −(50 + (r&31))·5120/65536; per tick `vx → 0` by 1/256, `vy += 0.1875`, then move; remove the entity when no piece is on screen ([−32, 352] × [−32, 272]).
3. Known answers, pot at (521, 560), hvx = 0, piece 2 (dx 1, dy −27): r = (0, 0): start (522, 533), vx −2.0, vy −3.90625; tick 1: vx −1.99609375, vy −3.71875, position (520.00390625, 529.28125). r = (31, 31): vx +1.875, vy −6.328125. hvx = 2.5 adds `trunc(0x28000 / 3)` = 0xD555 (0.833328). Piece extents (dx+w, dy+h), keyframes 0–6: (14, −3), (4, −5), (21, −3), (6, −1), (4, −5), (5, 1), (16, 1).
4. Engine hook: implemented in `engine/boom.py` (FL47); the shatter branch of `hits.py` drops the coin entity and calls `spawn_boom`.

#### §2.29.e What stays open (Q77)

(a) Pixel comparison with a recording of an empty pot breaking (none available); (b) the 8 other callers of `0x430690` (same model, scale argument not read); (c) draw order of pieces vs the coin and the lid; (d) the exact despawn tick.

### 2.30 The `Thief`: chase, lunge, cling and the coin drain (2026-12-07, FL48)

Maintainer playtest 2026-12-07: "this character does not move. It should attach to Lomax and steal his coins." Evidence outside Git: `playtest-1207/ours_static_thief.jpg` (our render). Method: read-only `objdump -d -M intel --no-show-raw-insn LOMAX.EXE` (line reader over `4249D0`–`424F2F`, `414450`–`4147DC`, `413A80`–`413AA3`, `414750`–`414770`, `42C240`–`42C2DF`, `42C6A0`–`42C96F`), `bytes`-style reads of `0x4645E8` (16 × `i32`) and a read-only probe of `MEDIEVAL.WLD` (placement list, floor probe, `Thief` clip keyframes and the `ANIM` chunk flags, integers only; no pixels). Grades: **[V]** read in code this session, **[M]** measured from the file, **[derived]** arithmetic on those, **[H]** not read or not compared with a recording. No recording of the `Thief` exists in the repo's evidence; nothing below was compared with pixels.

**FL66 (§2.36):** the empty-purse cling and the ledge look-ahead on L1's half-slopes were re-read against the executable and match this section [V]; no correction.

**Status:** implemented in `engine/thief.py` (FL50). The "no handler" line of §2.30.a describes the engine before FL50. The hit box it uses is an engine placeholder, not read from the file (§2.30.h (c)) [H]. The `0x52C568` = 0 condition of `0x413E40` is not modelled for any hit target, the `Thief` included (older than FL50; open).

#### §2.30.a Identification [V + M]

- **It is the `Thief` placement** (`GNMY` type index 49 in `MEDIEVAL`, table index 44 → handler `0x4249D0`, §2.12.b) and the only one in L1: `Thief` at **(2298, 538), flags 0x0000, no parameters** (`MEDIEVAL` plane 0 [M]). `MEDIEVAL` planes 2, 3 and 4 and `BONUS` plane 4 have more; plane 3's has flag `0x2000` (spawned by a `Generator`) [M].
- **The sprite is the `Thief` record's `STAY` clip** [M]: record `Thief` (index 49 of `MEDIEVAL`'s 68 `NMY` records) has `STAY` 22 keyframes (rate 51; sprite byte 70: 48×41, 68×32 and a 16×8 piece), `WALK` 6 (rate 64; sprite 69, 52–68 × 29–33), `JUMP` 1 (sprite 71, 56×54), `GRAB` 2 (rate 25; sprite 71, 48×41 and 48×39). That the 16×8 piece is the sunglasses is [H].
- **Why ours stands still [V]:** the engine has no handler. `Level` only draws its idle clip (`engine/level.py` table `"Thie": ("STAY",)`), there is no `thief` entity, no probe and no coin sink. It is a missing feature, not a wrong constant.
- **The maintainer's claim is right in substance [V], with one correction.** The original `Thief` does chase, lunge, cling to the hero and take his coins — **but the coins are not kept: each one is flung out as an ordinary collectable coin that the hero can pick up again** (§2.30.e). It never "steals" a coin permanently and never leaves with them.

#### §2.30.b Fields, init, the near test [V]

Init `0x4249D0`–`0x424A22`: clip `STAY` (`0x4249D1`/`0x4249E2`), update `0x424B70` (`0x4249DB`), `+0x60` := 2 (depth index), `+0x62` := 1 (despawn class), `+0x58` \|= `0x90000` (`0x4249F9`), and `+0x80`, `+0x84`, `+0x88`, `+0x8C`, `+0x90` := 0. No `0x20` (harmless to touch). Same wake rule as the `Henchlemming` (§2.13.f): placement flags 0 → spawn margin (80, 80), despawn class 1 → released outside cam x − 160 … cam x + 480, cam y − 110 … cam y + 350 [derived from §2.13.f], and it acts from the tick it is spawned.

| Field | Meaning | VA |
|---|---|---|
| `+0x80` | **hero near** (0/1), written every tick by `0x414770` | `0x424C37`–`0x424C48` |
| `+0x84` / `+0x88` | evade direction (±2.0, 16.16) / evade timer (40) | `0x424E3B`–`0x424E56` |
| `+0x8C` | **lunge flag**: 1 while airborne after the take-off, 0 on every ground tick | `0x424F02`, `0x424DD4` |
| `+0x90` | re-lunge cooldown (20; counts down on ground ticks only) | `0x424F0C`, `0x424DC3`–`0x424DCD` |
| `+0x94` | clinging: coin-direction cursor, seeded `x XOR y` at the grab | `0x424D2C`–`0x424D3D` |
| `+0x98` | clinging: hold timer (30, counts down) | `0x424D5E`, `0x424A36`–`0x424A41` |
| `+0xA4` | clinging: coin budget (10) | `0x424D68`, `0x424B03` |

- **The near test `0x414770(self, r)` [V]:** returns 1 when the hero is on the thief's plane (`+0x5E` = `0x59F25E`), `0x52C568` = 0 (not on a pad), \|thief x − hero x\| < r, and \|(thief y − r / 5) − hero y\| < r / 2 (`0x414770`–`0x4147D6`; integer `idiv` and `(r − sign) >> 1`). The thief calls it with **r = 100 while `+0x80` = 0, r = 160 while `+0x80` = 1** (`0x424C1F`–`0x424C37`: `cmp [+0x80], 1; sbb; and −60; add 0xA0`) — a hysteresis. In numbers [derived]: it **wakes** when \|dx\| < 100 and hero y ∈ (thief y − 70, thief y + 30) (exclusive), and **stays awake** while \|dx\| < 160 and hero y ∈ (thief y − 112, thief y + 48). For the L1 thief (y 538) that is hero feet y ∈ (468, 568) → (426, 586).
- **Hero state is not a gate here:** hurt, dying, spin and a rope do not stop the thief noticing; only a jumppad ride (`0x52C568`) and another plane do.

#### §2.30.c The ground update `0x424B70`, per tick [V]

1. `0x4161B0` (advance the clip) (`0x424B78`); x16 += vx, y16 += vy; `+0x88` − 1 while > 0; integer x/y := the high words (`0x424B80`–`0x424BB5`).
2. **Pit release:** if y > (plane `+0x32`) + `0x118` — i.e. 40 px below the plane's bottom edge [derived: `+0x32` = height − 240, §2.11.e] — `+0x4` := 0 (`0x424BB5`–`0x424BD4`; detached from its placement, never respawns within the life).
3. **Hit** `0x413E40(self)` (§2.14; same-plane `SPIN`/`TUMB`/projectile, `0x10000` required): vy := −4.0, vx := **+2.5 if `+0x54` > 0 else −2.5**, `+0x8C` := 0, `+0x90` := 20, `0x10000` cleared (`0x424BDC`–`0x424C18`). **No defeat, no kill, no sound, no reward**: `0x413E40` itself contains no sound call [V by scan of `0x413E40`–`0x413FFF`] and the thief has no hit points. (§2.12.b's "knocked away" is this.)
4. **Near flag** `+0x80` := `0x414770(self, 100 or 160)` (`0x424C1F`–`0x424C48`); then the landing probe `0x414450(self)` (§2.13.c) → `eax` (0 airborne, 1 landed, 2 landed on a steep slope).
5. **Idle:** `+0x80` = 0 **and** vx = 0 **and** vy = 0 **and** `eax` = 1 → `STAY` if different, `+0x88` := 0, skip the rest (`0x424C61`–`0x424C90`). This is the state the maintainer sees; **the idle thief runs no other code** (in particular no ledge probe) but the facing fix `0x414750` at the end.
6. **Airborne** (`eax` = 0; `0x424C9D`–`0x424D72`): vx := approach(vx, 0, 1/64) (`0x413A80`, step `0x400`), vy += 0.25 (`0x4000`); clip `JUMP` (`0x416110`, which returns 1 when it changed it) and **sound `0x1D`** on that change (`0x424CBB`–`0x424CD8`) — so the sound plays at the take-off and also when a hit or a ledge throws it into the air. Then, **only if `+0x8C` ≠ 0, the grab test** (§2.30.e).
7. **Grounded** (`eax` ≠ 0; `0x424D77`–`0x424F16`):
   - **Steep slope** (`0x52C4C8` = 2 after the probe): clip `WALK`, `0x10000` set, vx := −2.0 if `0x52C5A4` ≠ 0 else +2.0 — it walks along the slope regardless of the hero (`0x424D77`–`0x424DB6`). L1's thief stands on a **shallow** slope (floor kind 1 for x 2256…2312 at y 538 [M, engine floor probe]), so this branch does not apply to it.
   - Otherwise `0x10000` set; `+0x90` − 1 while > 0; `+0x8C` := 0 (`0x424DBB`–`0x424DDE`).
   - **Target speed:** if `+0x88` ≠ 0 (evading) target = `+0x84`; else if `+0x80` = 0 (hero not near) target 0; else **target = ±2.0 toward the hero's x** (−2.0 when thief x > hero x, else +2.0) (`0x424DE0`–`0x424E09`). vx := approach(vx, target, **1/16 per tick** = `0x1000`) (`0x424E0E`–`0x424E20`) — from standing, full speed 2.0 px/tick after 32 ticks [derived].
   - **Ledge/wall probe, every 16th tick** (`0x52C564 & 0xF` = 0): `0x414510(self, 3)` (§2.13.e; looks 0, 16, 32, 48 px ahead of the facing for no floor, a steep slope or a step ≥ 16) true → `+0x88` := 40 and `+0x84` := **±2.0 away from the facing** (+2.0 if `+0x58` & 8 is set, i.e. it faces left, else −2.0) (`0x424E23`–`0x424E56`) — it backs off for 40 ticks, then chases again.
   - Clip `WALK` (`0x424E60`); clip rate `+0x68` := \|vx\| / `0x600` with a floor of 32 (`0x424E7B`–`0x424E93`; 85 at 2.0 px/tick [derived]).
   - **The lunge** (`0x424E98`–`0x424F0C`): when \|hero y − thief y\| < 10, `+0x90` = 0, hero not hurt (`0x59E938` = 0) and not dying (`0x59C708` = 0), **and the hero is 1…31 px ahead in the direction it is moving** (dx = hero x − thief x ∈ (−32, 0) with vx < 0, or ∈ (0, 32) with vx > 0): vx := ∓2.0 (its sign), **vy −= 3.0**, **`+0x8C` := 1**, **`+0x90` := 20**. `+0x8C` is what the previous doc called the unread trigger (§2.12.b, now [V]).
8. Always last: `0x414750(self)` — vx > 0 clears the mirror bit `0x8`, vx < 0 sets it (`0x424F16`).

#### §2.30.d States, in one table [V]

| State | Entered when | What it does | Leaves when |
|---|---|---|---|
| **Idle** | not near, standing still | `STAY` | hero near (§2.30.b) |
| **Chase** | near, grounded | `WALK`, ±2.0 px/tick, speeds up 1/16 per tick, evades ledges 40 ticks | not near → decelerates to 0 → idle; lunge test true; hit |
| **Lunge** | the §2.30.c.7 test | `JUMP` + sound `0x1D`, vx ±2.0 → 0 by 1/64 per tick, gravity 0.25, `+0x8C` = 1 | grab (below), lands (`+0x8C` := 0 next ground tick), hit |
| **Cling** | grab (below) | update `0x424A30`, draw `0x424B40`: positioned **on the hero** | §2.30.e |
| **Thrown off** | release | update back to `0x424B70`, vy −4.0, vx ±3.0, falls | lands → chase again |
| **Knocked** | hit | vx ±2.5, vy −4.0, 20-tick lunge cooldown, `0x10000` off (back on at the next ground tick) | lands |

There is **no flee state and no despawn trigger**: it stays in the world until the pit release or the window releases it (§2.30.b). The `0x52C4C8` = 2 branch above is a slope walk, not a retreat.

#### §2.30.e Cling, steal and release [V]

- **The grab test** (in the airborne branch, `+0x8C` ≠ 0; `0x424CDB`–`0x424D72`): \|thief x − hero x\| ≤ 4 and \|thief y − hero y + 10\| ≤ 8, i.e. the thief's y is 2…18 px **above** the hero's feet origin and within 4 px sideways (**no plane, hurt or dying check here**, unlike the lunge). Then: clip `GRAB`, `+0x94` := x XOR y, `0x10000` **cleared** (it cannot be hit while clinging), `+0x8C` := 0, update := `0x424A30`, draw := `0x424B40`, **`+0x98` := 30, `+0xA4` := 10** (`0x424D1E`–`0x424D72`). No sound.
- **Position:** the draw `0x424B40` writes the hero's x/y (`0x59F23C`/`0x59F240`) into the thief's integer and high-word position every draw pass (once per logic tick, §2.12.d) and calls `0x40C270(self, 1000, 0, 0)` — drawn on the hero's feet origin, depth key 1000. `GRAB` keyframes are (dx −27, dy −47) 48×41 and the same for 48×39 [M], so the thief covers the hero's torso; mirroring follows the bit `0x8` it had at the grab (the clinging update never calls `0x414750`).
- **Hero control effects: none [V].** The thief writes **no** hero global, state bit, position or velocity (§2.12.c scan: its only write outside itself is `dec 0x498F2C`), and nothing else in the executable references `0x424A30`/`0x424B40`. The hero keeps walking and jumping; the thief rides along. (Visible only as the overlay and the draining counter.)
- **Per tick, update `0x424A30`:** `+0x98` − 1 while > 0, advance `GRAB`; then, **in this order**:
  1. **Release** if any of: `+0xA4` = 0 (budget used up); hero hurt/contact timer `0x59E938` ≠ 0; dying `0x59C708` ≠ 0; **`SPIN` in the air `0x59F164` ≠ 0**; **post-landing spin counter `0x498F70` ≠ 0**; hero on a pad `0x52C568` ≠ 0 (`0x424A50`–`0x424A95`). So **the hero shakes it off with `SPIN`** (a second jump press in the air, §2.14.c), by being hurt, or by riding a `Jumppad`.
  2. If the hero's coin counter `0x498F2C` is 0: keep holding until `+0x98` reaches 0, then release (`0x424A97`–`0x424AA8`) — at least **30 ticks** of clinging even with no coins.
  3. Else, **only on ticks with `0x52C564 & 0xF` = 0 (every 16th tick)**: create a coin item with `0x42C240(thief)` (the same routine the `Moneybag` and `Pots` use, §2.12.c; at the thief's position, y − 16, clip `COIN`, `+0x84` = −1, collectable after a **40-tick delay**, `0x42C240`–`0x42C2DF`), set its velocity from the 8-entry table at `0x4645E8` indexed by `(++ +0x94) & 7`, then **`0x498F2C` −= 1 and `+0xA4` −= 1** (`0x424AB7`–`0x424B09`). If the pool cannot give an entity, nothing is taken that tick.
  - **What is taken: 1 coin per 16 ticks, at most 10 per cling**; the counter is not clamped by the thief (it only runs while ≠ 0). A full cling on a rich hero is 10 coins over 145–160 ticks (≈ 2.4–2.7 s) [derived].
  - **The flung coin [M table, V use]:** vx / vy (px/tick) by index 0…7 = (+1.375, −5.6875), (−0.4375, −5.5), (+1.125, −5.875), (−1.0, −6.0), (+0.5625, −5.4375), (−1.1875, −5.75), (+0.875, −6.125), (−1.4375, −5.625) (`0x4645E8[i·8]`, `0x4645EC[i·8] − 0x8000`; raw words `0x16000`, `0xFFFF9000`, … [M]). The coin then behaves as any coin item: gravity, bounces off the floor (vy := −5.0 at each landing, `0x42C931`), pick-up by touch after the delay (+1 on `0x498F2C`, `0x42C80F`). It leaves the world only through the item's own despawn window (class 2: outside cam ± 340 × 140 [derived, §2.13.f]). **The hero can take his coins back** and the **100th coin / extra-life rule applies as usual** (§2.12.c).
- **Release** `0x424B0C`–`0x424B3B`: update := `0x424B70`, draw := none (default), vy := −4.0, vx := **+3.0 if the hero's vx `0x59F24C` > 0 else −3.0** (thrown forward along the hero's last motion). It falls from the hero's position and the chase resumes at once (the lunge cooldown `+0x90` still holds ≈ 20 ground ticks, so about 20 ticks after landing it can lunge again).
- **Kill/shake rules, summarised [V]:** killable — **no**. Hittable while it walks or lunges (SPIN, `TUMB`, thrown helmet: knocked 2.5 / −4.0, a lunge in flight is broken), **not** while clinging. Shakeable while clinging — **yes, SPIN**, hurt, a pad. Reward — **none**. Damage to the hero — **none** (no `0x20`).

#### §2.30.f Sounds, draw order, palette [V + M]

- **Sounds:** `0x1D` at every `JUMP` start (`0x424CD0`); nothing on notice, grab, steal, release or hit. (The coin's own sounds, §2.16.)
- **Draw order:** default draw, depth index `+0x60` = 2 (one step in front of the `Henchlemming`'s 1, §2.13.b) while free; depth key 1000 through `0x40C270` while clinging.
- **Palette slot: 7** [M]: the three sprite chunks the `Thief` clips use (sprite bytes 69, 70, 71) carry `flags & 0x7FFF` = 7 (`ANIM` chunk flags `0x8007`, §2.11.e); the engine's placed-object path (PR #127, §2.24.c) draws a clip in its chunk's own slot, so a builder gets it for free if it resolves the slot per sprite.

#### §2.30.g Builder list and known answers [derived, exact]

Builder card **FL49-thief**, size **M–L** (one specialist-free builder card, ~300 lines `engine/thief.py` + ~25 tests; **no format work left**): reuse `enemies._landing_probe` (0x414450), `enemies` look-ahead (0x414510), the `moneybag.Coin` entity (add a `source="thief"` and the table velocities), the hit path in `hits.py` (add the thief as a target with knock-away instead of a defeat) and the `0x40C270`-style overlay draw at the hero's feet. Items:

1. `thief.py`: placements `Thief` → entity with fields above; update order exactly §2.30.c; near test with the r = 100/160 hysteresis; wake/despawn per §2.13.f; clip rate rule.
2. Cling: hero-position overlay (`GRAB`, slot 7), release rules (budget, hurt, dying, SPIN air/landing counter, pad), steal every 16th tick of the global tick counter `0x52C564` (engine tick count, not "ticks since grab"), coin table, release throw.
3. `play`/`slice`: a `thief:` report line (state changes, coins taken) and a snapshot field.
4. Do **not** add a kill, a reward or a hero slowdown.

Known answers (synthetic; every number from the code above):

- **Near:** thief (0, 0), same plane, hero (99, −10): near (r = 100: \|0 − 20 + 10\| = 10 < 50). Hero (100, −10): not near; with `+0x80` = 1 it is near again (r = 160). Hero (159, 0) with `+0x80` = 1: near; (160, 0): not. Hero y = thief y + 30 with r = 100: \|0 − 20 − 30\| = 50, not < 50: **not near**; y + 29: near.
- **Chase:** grounded, near, hero 80 px to the right, vx = 0, no evade: vx = 0.0625 after tick 1, 1.0 after 16, **2.0 after 32** and stays; clip rate at 2.0 = 85, at vx 0.0625 = 32 (floor).
- **Lunge:** `+0x90` = 0, dx = +31, hero y within 9, vx = +2.0 → vx 2.0, vy −3.0, `+0x8C` = 1, `+0x90` = 20; dx = +32 or dx = 0: no lunge; hero hurt (`0x59E938` ≠ 0): no lunge; `+0x90` = 5: no lunge.
- **Airborne tick after the lunge:** clip `JUMP`, sound `0x1D` once (not again next tick), vx 2.0 − 1/64, vy −3.0 + 0.25.
- **Grab:** `+0x8C` = 1, thief (100, 500), hero feet (104, 508): \|dx\| = 4, \|500 − 508 + 10\| = 2 → grab; hero (105, 508) or (104, 519) (\|500 − 519 + 10\| = 9 > 8): no grab; `+0x8C` = 0: no grab even when overlapping. After the grab: `0x10000` clear, hold 30, budget 10, cursor = x XOR y.
- **Steal:** hero coins = 25, clinging from global tick 1 000 (`& 0xF` = 8): first coin at tick 1 008 (= 1 008 & 15 = 0), then 1 024, 1 040, … — the 10th at tick 1 152; coins 15; coin k has the table entry `(seed + k) & 7` (seed = x XOR y at the grab), delay 40, y − 16. With coins = 3: three coins at ticks 1 008, 1 024, 1 040, then **released at tick 1 041** (coins 0 and the hold timer, which reached 0 at tick 1 030, has expired). With coins = 1: one coin at 1 008, **released at tick 1 030** (the hold timer still runs). With coins = 0: released at tick 1 030, never earlier than 30 updates after the grab.
- **Release by SPIN:** hero `0x59F164` = 1 on any tick of the cling → released that tick (before any coin that tick), vy −4.0, vx +3.0 if hero vx > 0 else −3.0. Same for `0x498F70` ≠ 0, `0x59E938` ≠ 0, `0x59C708` ≠ 0 and `0x52C568` ≠ 0.
- **Hit:** `+0x54` = +1.5 → vx +2.5, vy −4.0, `+0x90` = 20, `0x10000` off; `+0x54` = 0 → vx −2.5.
- **Pit:** y = (height_px − 240) + 280 + 1 → removed; y = (height_px − 240) + 280 → kept.
- **Integration:** the slice report on the L1 route must show the thief walking toward the hero from x 2298 once the hero is within (2198, 2398) at feet y in (468, 568) and the first lunge only when the hero is 1…31 px ahead of it; the exact tick is an output of the engine, not an input here.

#### §2.30.h What stays open (Q78)

(a) A recording of the `Thief` in the original to compare speed, the lunge arc and the cling overlay (none exists; the maintainer's playtest is the only description); (b) the role of flag `0x80000` that the init sets (read by an entity loop at `0x431A57`; coins and freed lemmings carry it too) [H]; (c) the hit box of the `Thief` (the `NMY` record's box words, not read here); (d) whether `0x414770`'s hysteresis is meant as "notice" vs "lose interest" as a player sees it; (e) the other `Thief` placements (`BONUS`, `MEDIEVAL` planes 2–4) were only listed, their surroundings not simulated.

- (f) FIX-N: playtest 2026-12-08 "does not attack" (recording `thief_no_attack.webm`: thief near, hero 0 coins, no cling). Not a regression [M]: the per-tick output of the L1 scenarios is identical on every first-parent merge from #148 to #157. Headless, the engine reproduces a look-alike: a 0-coin hero is released after 30 ticks (`empty`, no coin) and the thrown thief then hovers ~100 ticks at x ≈ 2095 on L1's half-slope, because the 16-tick ledge look-ahead (§2.13.e, step ≥ 16 within 48 px) keeps turning it back (rule kept as documented). That this is what the recording shows is [H]; the maintainer's coin count and route are not logged.

#### §2.30.i The stored art faces −x: keyframe flag `0x08` (2026-12-08, FIX-K)

- **[M]** In `MEDIEVAL.WLD` every `Thief` `WALK`, `JUMP` and `GRAB` keyframe carries flags `0x788` (bit `0x08` set); `STAY` mixes `0x700`/`0x780` and `0x708`/`0x788`. No `Thief` keyframe sets `0x10`.
- **[V]** A keyframe's flag bits `0x18` are XOR-ed with the actor's to pick the mirrored surface (`0x40C6E1`, §2.6.2). So the `WALK`/`JUMP`/`GRAB` art as stored faces **−x** [derived]: it is drawn raw when the actor is mirrored (vx < 0) and mirrored when it is not (vx > 0). The mirror-bit rule of §2.30.c step 8 is unchanged.
- **Engine:** from FL50 until FIX-K the keyframe flags were dropped and the `Thief` was mirrored on facing alone, so it was drawn facing against its motion (maintainer playtest 2026-12-08: "does not move in the direction it is facing"). `HudSprite.flip` now carries bit `0x08` and the draw XORs it with the facing.

### 2.36 The `Thief` with an empty purse, and its ledge look-ahead on L1's half-slopes (2026-12-08, FL66)

Maintainer playtest 2026-12-08: "The Thief now does not attack me at all." FIX-N (PR #160) found no regression and suspected two things: the hero had 0 coins, and the 16-tick ledge look-ahead (§2.30.c.7) keeps turning the `Thief` back on the L1 slopes. This section checks both against `LOMAX.EXE` (read-only `objdump -d -M intel` over `4249D0`–`424F2F`, `414450`–`4147D6`, `413B90`–`413D47`, `42C240`–`42C2DF`; a read-only probe of `MEDIEVAL.WLD` through the engine's `floor_probe`, integers only; no pixels, no recording). Grades as §2.30: **[V]** read in code, **[M]** measured from the file, **[derived]** arithmetic on those, **[H]** unverified. **Verdict: §2.30 describes the original correctly in both cases. No engine change is needed** [V + M]. The recording itself was not examined here, so what the player saw is **[H]** (§2.36.e).

#### §2.36.a The coin counter in the `Thief` handler [V]

- **Every reference to `0x498F2C` in the handler range `0x4249D0`–`0x424F2F` is in the cling update `0x424A30`**: reads at `0x424A97` and `0x424AAA`, the `dec` at `0x424AFD`. A text scan of the whole disassembly lists 12 references to the counter in the executable; none is in the init, the near test `0x414770`, the chase/lunge code `0x424B70`–`0x424F16`, the grab test (`0x424CDB`–`0x424D72`), the landing probe `0x414450`, the ledge probe `0x414510`, the floor probe `0x413B90` or the coin spawner `0x42C240` (the `0x42C809`/`0x42C81D` hits are the coin pick-up).
- So **with 0 coins the `Thief` still notices, chases, lunges and clings exactly as with 25** [V]. Nothing in the approach is gated on the purse; the only visible difference is in the cling.
- **The cling with 0 coins** (`0x424A97`–`0x424AAA`): the release conditions of §2.30.e come first (budget, hurt, dying, `SPIN`, spin counter, pad). Then counter ≠ 0 → steal path; counter = 0 → if the hold timer `+0x98` is 0 release, else keep clinging and return. It is **released when the 30-tick hold expires, with nothing flung** — what the engine does ("released … by empty"). Not "no lunge", not "no cling", not "ends at once" [V].
- **After the release** (`0x424B0C`–`0x424B34`): update back to `0x424B70`, vy −4.0, vx +3.0 if the hero's vx `0x59F24C` > 0 else −3.0. It writes **no cooldown, no flee flag, no despawn**; `+0x90` keeps whatever the lunge set (20, counting down on ground ticks) and the chase resumes on landing [V]. A standing hero (vx = 0) therefore throws it **−x**, about 100–140 px away, and only the near hysteresis (§2.30.b, 160 px) keeps it awake.
- The notice radius is the real reason a player sees "no attack" from a distance: **it wakes only inside \|dx\| < 100 and feet y ∈ (thief y − 70, thief y + 30)** [derived, §2.30.b]. Measured on the engine: a hero standing at x = 2100 (198 px away) never wakes the L1 thief in 300 ticks (it stays at 2298); at x = 2200 it lunges at tick 111 (§2.36.d).

#### §2.36.b What the ledge look-ahead calls a ledge [V]

`0x414510(self, 3)` (`0x414510`–`0x4145CF`; the thief calls it every 16th global tick, §2.30.c.7):

1. Start x = `+0x3C`, **y = `+0x40` (the thief's own y, never updated inside the loop)**, step ±16 by the mirror bit `0x8` (set → −16). Four samples: **0, 16, 32, 48 px ahead** (`ebp` = 3…0, `shl 4`).
2. Each sample calls the floor probe `0x413B90(plane, x, y, 4)` (rows from `(y − 16) & ~15`, four cells down, first cell with `flags & 0xC0 = 0xC0`; shape bits `0x30 >> 4`: 0 flat, 1 half-slope = `+8 + x/2`, 2 steep = `+x`, mirrored by `0x08`) and returns "ledge" (1) when:
   - **no floor** (`0x4E20`), or
   - the **slope class `0x52C4C8` = 2** (steep, shape 2), or
   - **\|floor − y\| ≥ 0x10 (16)** — compared with the **thief's own y**, not with the previous sample (`0x414573`–`0x414580`: `cmp eax, 0x10; jge`).
3. After the loop, only if `0x4777D0` ≠ 0 the **entity-wall** test `0x4145D0` runs (S0-04, §2.39.i: it blocks an enemy against `Pile`/`Wall` entities; it is not a platform test, and `Pile`/`Wall` are not placed in 0.0–0.2, so it is dead there) **[V]**; the engine omits it as for the `Henchlemming`, §2.13.e. Otherwise 0.

**Shape 1 (the L1 half-slope, 8 px per 16 px) is not exempt**: it only passes while the floor 48 px ahead stays within 15 px of the thief's y, i.e. a gradient of 0.5 is "a ledge" as soon as 32 px of it lie ahead (32 × 0.5 = 16). The hero is not the comparison: its teeter probe `0x413940` uses a 10 px drop at x ± 7 (§2.33), a different routine. A flat run in front of a half-slope trips the look-ahead as soon as the 48-px window reaches a floor 16 px away from the thief's y (L1: 2048 for the left ramp, 16 px before the ramp's midpoint) [M].

**The engine's version** (`enemies.look_ahead_turns`, called from `thief._step_ground` with `n` = 3 on `tick_count & 15 == 0`) matches step by step: four samples at `x + k·(±16)`, `floor_probe(…, y, 4)`, `None` → turn, `kind == 2` or `abs(surface − e.y) ≥ 16` → turn, with `e.y` fixed. Checked: an independent transcription of the above from the disassembly reproduces **10 of 10** evade starts in four 450-tick runs (hero x 2200/2230, 0 and 25 coins), none unexplained [M].

#### §2.36.c L1 floor profile and the cells the look-ahead flags [M + derived]

`MEDIEVAL`, playfield 0, the thief's row (y 538 → scan from 512). `floor` = surface y from `floor_probe`, `kind` = shape 0 flat / 1 half-slope; slope direction by the mirror bit (`↗` rises toward +x).

| x range | floor y | kind | note |
|---|---|---|---|
| 1900–1932 | 560 | 0 | |
| 1948–1996 | 553 → 529 | 1 ↗ | ramp up to the left plateau |
| 2012–2060 | 528 | 0 | left plateau |
| 2076–2124 | 534 → 558 | 1 ↘ | **left ramp down into the basin** |
| 2140–2236 | 560 | 0 | basin floor |
| 2252–2316 | 560 → 529 | 1 ↗ | **right ramp** — the thief stands here at (2298, 538) |
| 2332–2396 | 528 | 0 | right plateau |

(per-16-px values: 2076 534, 2092 542, 2108 550, 2124 558; 2252 560, 2268 553, 2284 545, 2300 537, 2316 529; step 8 px.) For a thief standing on the floor at x (y = floor), **the x ranges where `0x414510(self, 3)` is true**, evaluated for every integer x from 1900 to 2419:

| Facing | x ranges flagged | what it blocks |
|---|---|---|
| +x (mirror bit clear) | 1918–1967, **2048–2097**, **2238–2287**, 2400–2419 | walking right into the basin from the left plateau; walking right up the right ramp |
| −x (mirror bit set) | 1966–2015, **2096–2145**, **2286–2335** | walking left up the left ramp; walking left from the right plateau / ramp **into the basin** |

Each flagged band is exactly 50 px (48 px window + 2): at the full chase speed of 2.0 px/tick the thief covers 32 px between the every-16th-tick samples, so **a thief that walks at full speed through a band is always sampled in it** [derived]; it crosses only by being slower and sampling just outside (a lucky phase), or by a lunge / throw-off / knock (airborne ticks run no probe, §2.30.c.6). The thief's own spawn (2298) is inside the −x band 2286–2335: its first attempt to walk left down the ramp is turned back.

#### §2.36.d Engine against the rule, 300 ticks [M]

`new_game_state(level, spawn_x = hx − 6, spawn_y = floor − 14)`, `state.coins` set, idle input; "rule" = §2.30.c/§2.36.b; the engine is the shipped `thief.py`. (The rule and the engine are the same description, so the check is that no tick contradicts the independent probe transcription — §2.36.b — and that the outcomes are plausible.)

| Hero x (feet y) | Coins | Thief at the start | Outcome over 300 ticks |
|---|---|---|---|
| 2000 | 0 / 25 | not spawned (outside the 80 px spawn margin of the placement, §2.13.f) | no thief at all |
| 2100 | 0 / 25 | spawned, idle at 2298 (dx 198 ≥ 100: not near) | never moves, no evade, coins unchanged |
| 2200 | 25 | near at tick 0 (dx 98) | evades at ticks 17 and 49; lunge 111; cling 127; first coin 128, then every 16th tick (ten coins, hero 25 → 15 at the end of the run); thief ends at 2127 |
| 2200 | 0 | same | evades at 17, 49, 193, 241; lunge 111; cling 127; **released at 157 by "empty"** (30 ticks, nothing flung, coins stay 0); thrown −x; walks on |
| 2230 (FIX-N's trace) | 25 / 0 | near at tick 0 (dx 68) | lunge 96 and 160, cling 176; 25 → coins flung from tick 192 every 16 ticks, ten, released 337 "budget" / 0 → released 206 "empty", then it **wobbles at x 2085–2100 for about 100 ticks** (`vx` ≈ 0, `WALK`) until it passes and lunges again at 409 |

The wobble at x ≈ 2090 is the **+x band 2048–2097**: a thief thrown −x lands on the left ramp or plateau and, wanting +x toward the hero in the basin, is turned back every time a sample lands in the band. **§2.30's rule predicts exactly this, and so does the code of the original** (§2.36.b); the original's `Thief` is not known to cross a half-slope into a basin by walking any more easily than ours [V that the probe is the same; the recording of what the original *looked like* there does not exist, **[H]**].

#### §2.36.e What this means for the maintainer, and what stays open

- **Answer:** the `Thief` attacks a hero who is close (within about 100 px and roughly level) whether or not he carries coins; **it only takes (flings) coins from a hero who has some**. With 0 coins it still lunges and clings for 30 ticks, flings nothing and lets go. Then it can look passive, because the look-ahead of the original also refuses to walk it down or up a 0.5 half-slope whose second half lies within 48 px (§2.36.c) and the notice radius is 100 px.
- **No correction of §2.30 is needed.** If the maintainer wants the `Thief` to "attack more" than the original, that is a design change (e.g. a larger notice radius or an exempt look-ahead on shape-1 floors), not a fidelity fix; it must be labelled as a deviation.
- **Open (Q87):** (a) the recording `thief_no_attack.webm` was not seen by this card; it fits the §2.36.d outcome only by the builder's reading. (b) *answered by S0-04 (§2.39.i):* `0x4145D0` is an entity-**wall** test (flag `0x800000`: `Pile`, `Wall`) and `0x4777D0` is set only by those two handlers, so the look-ahead branch is dead in L1 **[V]**. (c) The mirror bit during an evade is re-derived from `vx` at the end of each update (`0x414750`), so the facing used by the probe on the next probe tick depends on the exact tick phase of `0x52C564`; the engine uses `state.tick_count` for it and the first-tick alignment of the two counters is **[H]**. A mismatch would shift *when* a band is sampled, not which bands exist.

#### §2.36.f Builder list [derived]

No change to `thief.py`. Optional regression tests (synthetic, no game data) that pin today's behaviour: (1) `0x414510`-style probe on a synthetic 8-per-16 px ramp: a thief at the foot facing up flags at the cell where the 48-px window first reaches a ≥16 px height difference, and not one cell earlier; (2) coins = 0: lunge and cling happen, the cling ends 30 updates after the grab with zero coins flung, the lunge cooldown is still 20 at release; (3) hero standing at 198 px: thief stays idle. An engine option "never evade on shape 1" would be a **deviation**, off by default.

### 2.31 What a lost life rebuilds: every placed object, and what survives (2026-12-07, FL48)

Maintainer playtest 2026-12-07: "after dying we should reset pots, Moneybags and enemies, please verify with the game files." Method: read-only `objdump` of `LOMAX.EXE` (line reader over `40F530`–`40FB60`, `4123A0`–`412450`, `412450`–`4126A0`, `412B80`–`412C50`, `42BEE0`–`42C060`, `42CD00`–`42CD7C`, `40EC40`–`40ED4A`, `40EDC0`–`40EE40`, `42AA60`–`42AB9F`), a jump-table read at `0x42C048` and a read-only scan of every world's `GNMY` list for pots with placement flag bit 0 (integers only). Grades as §2.30. Everything here is code; **no recording of a respawn with objects before/after was compared**, the maintainer's sentence is the only observation.

#### §2.31.a Verdict [V]

**The maintainer is right, and the engine is wrong.** The original does not "reset" objects one by one: the level rebuild after a lost life (`0x40F670`, §2.10.c/§2.22) calls the spawn pass `0x4123A0`, which **frees every entity slot and clears every placement's "spawned" state**, so *every* placement-derived object is created again from the level data — hanging `Moneybag`s with their coins, closed `Pots` with their content, living `Henchlemming`s, ropes, pads, critters, the `Thief` — and everything that was a child of a placement (flying coins, lids, `ROCK`/`BOOM` pieces, pot items, freed lemmings and their hearts, death confetti) is gone. What survives is a short, explicit list of **hero-global counters** (§2.31.c) and the **respawn point** plus a handful of placement bits (§2.31.d). The engine's `GameState.respawn()` / the pit path in `_check_fail` reset only the hero, the entry lock, the helmet-in-flight and the camera (§2.31.f).

#### §2.31.b The sequence and its timing [V code; derived ticks]

| Step | What | VA |
|---|---|---|
| T | the hit (contact `0x412E30`) or the pit (`0x410216`–`0x410238`): death timer `0x59C708` := 300 | §2.22 |
| T+49/50 | burst, lives − 1 (`0x4102AA`–`0x4102FB`), hero hidden (`0x4` on `0x59F258`) | §2.22.b |
| T+149 | the `−64` transition starts (`0x52C5F4`) | §2.22.b |
| **T+212** | the counter reaches 0 inside `0x40F530` (after the hero update, `0x404C79`): `0x405990` (display call; also `0x59F1DC` := 0), then **`0x40F670`** (rebuild) | `0x40F646`–`0x40F65D` |
| in `0x40F670` | (1) stop two sound handles `0x4645CC`/`0x4645D0` (`0x40D840`), both := −1 (`0x40F6BF`–`0x40F6FC`; they are the hero's looped effects `HELILOOP` and `HELMSPN2`, §2.21, stores `0x412094` and `0x42F4CC` — identified by S0-01, §2.38.b; an `Exit` stops them too); (2) lives = 0 or `0x59C748` ≠ 0 → only the rescan `0x40EC40(0)`; lives ≠ 0, `0x59C748` = 0 and the `Exit` flag `0x49C4B0` ≠ 0 → sub-level advance, world reload `0x40EB80(0)` and the rescan; on a plain death (lives ≠ 0, `0x59C748` = 0, `0x49C4B0` = 0) it **jumps over all of that** (`0x40F702`–`0x40F737`), so the respawn point `0x46AB44`/`0x46AB48` and the placements' low state bytes are kept (§2.10.b, §2.20.e); (3) `0x59C748` := 0; (4) a helmet in flight (`0x59E944` ≠ 0) is put back on the head if none is worn (`0x52C570` := 1, `0x40F741`–`0x40F753`); (5) **a pending 100-coin extra life `0x59E770` ≠ 0 grants it now** (lives + 1 if 0 < lives < 30, flag := 0, `0x40F75D`–`0x40F784`); (6) the hero build (below); (7) `0x40F420` (per-plane cell-bank words, purpose [H]); (8) **`0x4123A0`**, the spawn pass | `0x40F670`–`0x40FB5D` |
| hero build | position, velocity, **entity flags `0x59F258` := 0 (this is what clears the hidden bit; §2.22.b's "store not traced" is closed [V], `0x40F8FD`)**, state `0x49C4C4` := 0, jump lockout, `0x59E938`/`0x59C708` := 0, `0x59F164`/`0x498F70` := 0 (no spin), `0x59E94C` := −1, **`0x59E944` := 0 (in-flight flag)**, `0x52C564` := 0 (the global tick counter restarts), `0x52C5F4` := 0, `0x59F174`, `0x59E75C`, `0x59F170` := 0, camera top := hero y − `0x464420`, `0x52C588`, input tables (`0x40F856`–`0x40FB40`) | |
| **spawn pass `0x4123A0`** | zero the seven slot-occupancy words (`0x52C5A0`, `0x52C5AC`, `0x59E768`, `0x59F324`, `0x46ABB0`, `0x59F1F8`, `0x476DA8`: three 32/33-bit banks, each a used and an active word), the spawn phase `0x498F30` and the despawn phase `0x49B878`; write the **free marker `0x4D2` to `+0x60` of all 99 slots** (`0x46AC20` + 0x120·i, `0x4123D3`–`0x4123E7`); for **every placement of every plane**: `[node+0x14] &= 0xFF` (**clears the high byte = the "spawned" bit `0x8000` and the other run-time bits, keeps the low byte**, `0x412416`) and, if the placement has flag `0x4000`, spawn it now (`0x4126A0`) and set the spawned bit | `0x4123A0`–`0x41244C` |
| next ticks | the ordinary window spawn `0x412450` (§2.13.f) re-creates every other placement as the camera window reaches it, one of four phases per tick; **it is not suppressed inside the screen margin** because `0x59F1DC` = 0 after `0x405990` and only becomes 1 when the fade-in counter passes 60 (`0x40F5BD`–`0x40F5C6`, **5 ticks** after the rebuild [derived]) — by then all four phases have run | `0x412450`–`0x41269C` |
| the 60-tick lock | the `Start` (flag `0x4000`, spawned by the pass) takes the respawn branch (§2.20.e): hero at `0x46AB44`/`0x46AB48`, state 0, camera as on entry, fade-in +64, `+0x90` = 60 locked ticks, then sound `0x1A` and the banner | `0x42AAB9`–`0x42AB9F` |

- **Why the spawned bit matters [V].** An entity detaches from its placement on a "never respawns" event by `+0x4` := 0 (a defeated `Henchlemming` `0x42CD18`; a hit `Moneybag` `0x428297`; a coin; a pit-released `Thief`) so the placement's spawned bit stays set and the window never re-creates it **within the life**. §2.13.g / §2.16 / §2.23 therefore say "never respawns" — that is true until the next rebuild, which clears the bit for every node (`0x412416`). Those sentences are corrected in place (§2.13.g, §2.14.h, §2.16.c, §2.22.b and §2.23).
- **Which placements spawn in the pass itself:** those with flag `0x4000` (`0x41241C`). In L1: `Start` (0x4000), `Music` (0x4001), `Parallax` (0x4C00) [M, §2.12.b]; the `Music` cue therefore **runs again at every rebuild** (§2.12.b row `Music`) — and **the track does not restart**: the repeated request equals the playing cue and `0x40E018` returns (§2.34.e) [V].
- **The `Generator` chain is re-armed [derived].** A generator is an ordinary node (flag `0x8000`, field 0): after the rebuild its spawned bit is clear, it re-spawns when the camera window reaches it and fires again when the hero is in its zone. Its children (flag `0x2000`) never spawn on their own, so after a death **the `Pots` at (521, 560), (1238, 464), (2032, 240) and the `Henchlemming` at (1018, 320) are absent until their `Generator` fires again**, even if the player opened or killed them before.
- **Pit deaths [V]:** same timer and path (`0x410238`, §2.22); in a `BONUS` world a pit ends the level instead (§2.22.d).

#### §2.31.c Table: what resets and what persists, per kind [V unless marked]

| Kind | After a death | Evidence | Engine today (§2.31.f) |
|---|---|---|---|
| `Henchlemming` (killed or alive, any hop state, rest timer, facing) | **re-created at its placement**: init `0x42DD70` again (first rest x & 31, §2.13.b); a Generator-only one (flag `0x2000`) absent until its Generator fires | `0x4123A0`, `0x412416`, `0x42CD18` | ✗ keeps `killed`, `spawned`, hops |
| freed lemmings, hearts, corpses (§2.23) | **gone** (entity pool cleared) | `0x4123D3`–`0x4123E7` | ✗ keeps `freed`, `lemming_fx` |
| `Moneybag` | **hangs again** (`HANG`, swing from the first tick, §2.16.b), full; its flying coins gone; a bag that had burst and bounced is back | same | ✗ keeps bag state and `entities.coins` |
| coins in flight / on the floor (any source, incl. the `Thief`'s) | **gone** (not re-collectable) | same | ✗ keeps `entities.coins` |
| `Pots` (closed/opened/emptied/shattered), flag-`0x2000` pots | **closed again with the original content** (p1) — except the one-time pots below; flag-`0x2000` pots follow their Generator | `0x42BEE0` init | ✗ keeps `state`, `exists`, `generated` |
| pot lids, `ROCK`/`BOOM` pieces, flying `HELM`/`UP` | **gone** | same | ✗ keeps `lids`, `pot_items` |
| `Generator` | **re-armed** (spawned bit cleared); spawns its chain again | `0x412416`, `0x42D0D0` | ✗ keeps `generated` |
| `Rope`, `Jumppad`, `Lorock` (incl. its text/bubble), ambient critters (`Beestjes`, `Ufos` children), `Thief`, `Parallax`, `Music` | **re-created at the placements** (initial pose/animation, timers 0); the wizard's re-arm is the normal one (§2.18) | same | ✗ keeps them (critters have their own stream) |
| `Revive` touched | **stays touched** (low byte of `[node+0x14]` survives; init picks `ZWEI`, §2.10.b); `0x46AB44`/`0x46AB48` respawn point kept | `0x412416` (`&= 0xFF`), `0x42777C`, `0x40F70F`–`0x40F737` | ✓ |
| the hero's clip, vx/vy, state bits, spin, hurt/death timers, jump lockout, `0x59E94C`, hidden flag | **reset** | hero build | ✓ (`Player(...)`, timers) |
| camera | **re-seated**: top := hero y − 160 and x by the usual rule (§2.20.e) | `0x40FA85`–`0x40FA8C`, `0x42AB43`–`0x42AB51` | ✓ `CameraRig.snap` |
| the 60-tick input lock, banner, fade, open trapdoor `ZWEI` | **replayed in the respawn form** (§2.20.e) | `0x42AAB9` | ✓ (FL30/FL38) |
| global tick counter `0x52C564` | **restarts at 0** — every "every 16th tick" rule (the `Thief`'s steal, the ledge probe, §2.30) restarts its phase | `0x40FA0D` | ✗ keeps counting [H: engine tick count] |
| `rand()` state (`0x43AAD0`, per-thread word `+0x14`) | **not re-seeded** (the rebuild's own call list, `0x40F670`–`0x40FB5D`, has no seed routine [V]; the handler inits run by the spawn pass were not scanned [H]) | scan | n/a (engine has own streams) |
| **coin counter `0x498F2C`** | **persists** (the rebuild range has no store to it; HUD mod-100 store-back only) | scan `0x40F670`–`0x40FB5D` | ✓ |
| **freed-lemming counter `0x52C5A8`, bonus flag `0x59C718`, HUD flash `0x52C700`** | **persist** | scan | ✓ (`freed_lemmings`, `bonus_flag`) |
| **lives `0x52C56C`** | − 1 at the burst (`0x4102FB`); + 1 at the rebuild if a 100-coin life is pending (`0x59E770`) | `0x40F75D`–`0x40F775` | ✓ −1; ✗ the pending +1 is not modelled [H] |
| **worn helmet `0x52C570`**, **spare `0x59F1E4`**, weapon selection `0x52C58C`, **six weapon counts** (`0x49C4C0`, `0x59F1E0`, `0x59F320`, `0x46ABB8`, `0x4777D4`, `0x52C544`) | **persist** (a contact death needs no worn helmet and none in flight, §2.14, so the helmet is 0 then); a helmet *in flight* returns to the head (`0x40F741`) — reachable by a **pit death** (it does not test the helmet) or an `Exit` while it is thrown | scan, `0x40EDC0` reset only at a new game | ✓ (`_return_helmet`) |
| **one-time pots** (placement flag bit 0, e.g. `0x2001`; p1 = 0 helmet pot, p1 = 2…7 weapon pots) | **do not reappear if the hero already holds the item**: the init (`0x42BEE0`–`0x42BFB8`) tests the node's persistent bit 0 (set the first time the pot is created, `0x42BFB8`): p1 = 0 and a worn helmet (`0x52C570`) or in-flight helmet (`0x59E944`), or p1 = 2…7 and the matching weapon count ≠ 0 (jump table `0x42C048` → `0x46ABB8`, `0x4777D4`, `0x52C544`, `0x49C4C0`, `0x59F1E0`, `0x59F320` for p1 = 2…7) **and** the bit set → the entity is released at once; otherwise created normally. **No L1 pot has flag bit 0** (§2.31.e), so in L1 every pot reappears | `0x42BEE0`–`0x42BFBC`, `0x42C048` | ✗ (no pot rebuild at all) |

#### §2.31.d What the placements' low state byte keeps [V; scope M]

`[node+0x14] & 0xFF` survives a death and is zeroed only by the full rescan `0x40EC40(0)` (new level load, `Exit`, lives = 0 continue; `0x40ED8B`). Writers of that low byte found in the handlers: the **`Revive`** (bit 0, touched), the **`Start`** (bit 0, set on the after-`Exit` walk-in `0x42AA81`, tested on a respawn `0x42AB57`: a `Start` whose bit is set stays hidden on the respawn branch, §2.12.b), the **`Pots`** one-time bit (`0x42BFB8`), and three writers at `0x42125F`–`0x4212A1` and `0x429485` (not placed in L1; roles [H] — **`0x429485` is the `Falling tree`'s "fallen" bit**, bit 8 of the node word `+0x14` (byte `+0x15` bit 0), §2.40.e; it too survives a death and is zeroed by the level-load rescan `0x40ED8B`). Nothing else stores a persistent bit per placement [V by scan of `0x420000`–`0x437000` for `+0x14`/`+0x15` stores].

#### §2.31.e Measurement behind the one-time pots [M]

All worlds, all planes, `GNMY` `Pots` with flag bit 0: **90 of 268** (`BONUS` 18, `ED` 8, `HAUNTED` 22, `MEDIEVAL` 25 — planes 5, 6, 7 only, `VILLAGE` 8, `WEST` 9 [M]); p1 ∈ {0, 2, 3, 4, 5, 6, 7} (0 = the helmet pot, 2…7 = the weapon pickups `p1 − 2`, §2.25.b). §2.25.b already read this gate ("created once", FL39); what is new here is that the bit lives in the low byte that **survives** a death, so the gate is exactly what decides whether such a pot returns. L1 (`MEDIEVAL` plane 0) has three pots, flags `0x2000` ×3, p1 = 0, −5, 0 → **none is one-time**; they all reset. The init also requires the type record's word `+0x1A` ≥ 1 (`0x42BEFA`, §2.25.b); what that word means is not identified [H] (Q79 c).

#### §2.31.f The engine today [V by reading `engine/state.py`, `entities.py`, `enemies.py`, `hits.py`, `moneybag.py`]

**Since FL49 the engine rebuilds** (`GameState.rebuild_level()`, called by `respawn()` and the pit path). The ✗ marks of §2.31.c and the bullets below describe the engine before FL49. Still not modelled [H]: the pending 100-coin life, the restart of the spawn/despawn phases (the engine keys them, and the `Thief`'s 16-tick rules of FL50, on `tick_count`), the 5-tick window exclusion and the type word `+0x1A`. Pots have no camera-window spawn in the engine, so a non-`Generator` one-time pot counts as created from the level start. For the one-time gate, `p1` = 2…7 reads `weapon_counts` index 3, 4, 5, 0, 1, 2 (the jump-table words in the `0x466830` order, §2.14.f) [derived].

- `GameState.respawn()` (`state.py` `1350`) and the pit branch of `_check_fail` (`1363`) create a new `Player`, call `respawn_standing` (entry lock 60, `ZWEI`), `_return_helmet` (matches `0x40F741`), `CameraRig.snap`, zero the hurt/death timers, un-hide the hero and drop the death burst. **No other list is touched**: `entities.enemies` (`killed`, `spawned`, `hops`: "not reset on respawn", `entities.py:519`, §2.14's `[H]` note), `pots` (`state`, `exists`), `generated`, `moneybags`, `coins`, `lids`, `pot_items`, `freed`, `lemming_fx`, `critters`, `ropes`, `jumppads`, `lorocks`, the `Thief` (none then; since FL50 `rebuild_level()` re-creates `entities.thieves` with the other placement lists).
- `contact.py:80` lists "enemy reset on respawn" as an `[H]` gap; it is now `[V]` and applies to **all** kinds above.
- `Entities.revives`/`touched_revive`, coins, lives, freed counter, bonus flag, weapons and helmet already persist ✓.
- Since FIX-T the engine's pit starts the same death sequence as the contact path (§2.22.b item 7); since FIX-T2 it triggers at the original's line and respawns when its 64-tick dissolve ends (T+213 in engine ticks, one before a contact death's T+214) [derived]; before FIX-T it respawned immediately. Both go through `respawn()`.

#### §2.31.g Builder list and known answers [derived]

Builder card **FL50-rebuild**, size **M** (one function plus tests; no new data): a `GameState.rebuild_level()` called from `respawn()` and the pit path, and from nothing else.

1. Rebuild every list from `level` exactly as `new_game_state` does (`new_enemies`, `new_pots`, `new_generators`, `new_ropes`, `new_jumppads`, `new_moneybags`, `new_lorocks`, critters, later the `Thief`), **keeping** `entities.revives` and `touched_revive`, `entities.exits`; clear `coins`, `lids`, `pot_items`, `freed`, `lemming_fx`, `generated`, the ROCK/BOOM particles, the projectile.
2. Keep the hero-global counters of §2.31.c; restart the global tick phase used by the 16-tick rules (§2.30) at the rebuild tick; apply the pending-1-up rule if the engine models `0x59E770`.
3. One-time pots: carry a per-placement `persist_bit` through the rebuild; skip re-creating a flag-bit-0 pot when its item is already owned (rule in the table). No L1 data exercises it, so test it on a synthetic placement list.
4. Wake: after a rebuild the window spawn is **not** limited by the `0x59F1DC` exclusion for the first 5 ticks (engine already does not model the exclusion, `enemies.py:248`); keep it unmodelled and say so in the report.
5. `slice` report: one `rebuild:` line at the rebuild tick listing counts re-created per kind.

Known answers (synthetic fixtures or the L1 placement list; every number from §2.31.b/c):

- **Enemies:** kill the `Henchlemming` at (2115, 265), die, respawn: after the rebuild `enemies[i].killed` is False for all 8 placements, the one at (1018, 320) is **not spawned** until the (1231, 336) `Generator` has fired again, and the freed-lemming counter is unchanged (e.g. 1 before and after).
- **Pots:** open the pot at (521, 560) (its `Generator` at (424, 560) fired), die: the pot is closed with p1 = 0 only after the generator fires again; the pot at (2032, 240) likewise; coin counter unchanged.
- **Moneybag:** hit the bag at (2104, 304) (3 coins released, bag falling), die: the bag hangs again at its placement, `entities.coins` is empty, `coin_counter` unchanged.
- **Thief (after FL49):** clinging with 4 coins taken, die: the coins stay on the floor? **No** — they are entities, so they are gone with the rebuild; the counter stays at the value after the steals.
- **Persistence set:** lives 3 → 2 at the burst; coins 7 → 7; helmet worn at a contact death → impossible (a worn helmet prevents it); helmet in flight at a pit death → worn after the rebuild; weapon counts (1, 0, 0, 0, 0, 0) unchanged; `touched_revive` unchanged and the hero stands on that `Revive`.
- **One-time pot (synthetic):** placement flags `0x2001`, p1 = 3, weapon count `0x4777D4` = 0 → created and bit set; picked up (count 5, §2.44.e), die: not created; count 0 again (cannot happen in play, test only) → created. p1 = 0 with the helmet worn: not created; without: created.
- **Timing:** hit at tick T: `lives` − 1 at T+49 or T+50 (§2.22.b), transition starts T+149, rebuild T+212, control T+212 + 60 + the banner (§2.20.e); a pit death follows the same ticks (§2.22.d). The spawn pass runs in tick T+212 itself, so the hero stands and the `Start` entities exist on the first tick after the rebuild.

#### §2.31.h What stays open (Q79)

(a) A recording of a respawn that shows an opened pot and a killed enemy back (none exists); (b) the purpose of `0x40F420` and ~~the two stopped sound handles (`0x4645CC`/`0x4645D0`: the hero's looped `HELILOOP`/`HELMSPN2`, §2.38.b)~~ (the music-restart half is answered: it does not restart, §2.34.e); (c) the meaning of the type record's word `+0x1A` that gates the one-time pots (§2.25.b) and the three other writers of the placements' low byte (`0x42125F`–`0x4212A1`, `0x429485`); (d) whether the count of 99 entity slots is the pool's real size (derived from the loop bounds `0x46AC20`–`0x471B80`); (e) the first-5-ticks window claim is derived from the counter arithmetic, not from a trace.

### 2.34 How the original plays music: CD-DA cues, loop, pause, fades, jingles (2026-12-07, FL53)

Recovered for the audio milestone after the maintainer supplied his own disc image
(`Lomax.cue` + `Lomax.bin`, read-only, never copied into the repository). **Inputs:** the
read-only `objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE"` listing
(scratch file outside the repo), the nine `WORLDS/*.WLD`, and the disc image's ISO 9660 directory
(**names, sector numbers and sizes only — no audio byte was read**). Grades as in §2.6.2: **[V]**
an instruction in `LOMAX.EXE` carries it, **[M]** measured by running a command, **[derived]**
arithmetic on graded numbers, **[H]** a guess. Track numbers below are the disc's, 1-based:
track 1 is the data track, tracks 2–26 are audio.

**Answer in one paragraph.** The music is **Red Book CD audio played through MCI `cdaudio`**.
Each level's track is stored in the **level itself**: the `Music` placement (name-table index 37,
handler `0x423A60`) has one parameter `p1`, and at spawn the handler calls `0x40E0B0(p1)` which
issues `play cdaudio from p1+1 to p1+2 notify` — **disc track = `p1` + 1** [V]. There is exactly
one `Music` placement per sub-level (46 of the 47 sub-levels of the 24 sections; the exception is
`TITLE` sub-level 0, which has none [M]), so *no EXE table maps section → track*; the table in §2.34.c is a decode of the WLD data. Playback loops
(the `MM_MCINOTIFY` handler restarts the same cue), is a no-op when the same cue is requested
again, survives sub-level advances and deaths, stops when the selector loads a new section / the
title / the map / a bonus, pauses (stop + remembered position) when the window is deactivated,
and fades through an *aux-device volume* control, never through MCI. All three jingles **are**
played (this corrects §2.21.f). Without a disc the game is silent and keeps running.

#### §2.34.a The API [V]

All calls are `mciSendStringA` through the import slot `0x5A8AA4`; **no return value of a playback
command is ever read**. Command strings (data VAs): `open cdaudio` `0x46265C` (`0x4034CF`),
`close cdaudio` `0x462798` (`0x403F0B`), `set cdaudio time format tmsf` `0x463514`,
`play cdaudio from %d to %d notify` `0x463534`, `stop cdaudio` `0x463558`,
`status cdaudio position` `0x463568`, `play cdaudio from %s to %d notify` `0x463580`,
`status cdaudio length track %d` `0x4635D0` (the disc check, §2.34.g). The notify window is the
main window `0x46A218`. Volume is **not** MCI: it is `auxSetVolume` on the aux device found at
start-up (`0x466B68`, `0x438460`), the original level is read back with `auxGetVolume`
(`0x4384E0`) at start (`0x4034EA`–`0x4034FB`, stored in `0x461CDC`) and restored at shutdown
(`0x403F16`–`0x403F1C`). Globals: `0x461C7C` CD device opened, `0x461CF4` **UseCD** (profile),
`0x464574` **CD-Volume** 0–100 (profile), `0x52C518` the cue now playing (−1 = none), `0x461CFC`
the last cue requested (kept even when nothing could play).

| Routine | VA | What it does |
|---|---|---|
| request cue | `0x40DFF0` (wrapper `0x40E0B0`) | stores the cue in `0x461CFC` (`0x40DFFC`); returns if no CD (`0x461C7C`) or UseCD off (`0x461CF4`) (`0x40E003`–`0x40E012`); **returns if cue = `0x52C518`** (`0x40E018`–`0x40E021`); else `0x52C518` := cue, `sprintf("play cdaudio from %d to %d notify", cue+1, cue+2)` (`0x40E028`–`0x40E03E`), set `tmsf`, send with the window handle (`0x40E052`–`0x40E069`); then, if the mute flag `0x498F6C` is 0, volume := `CD-Volume·255/100` (`0x40E06B`–`0x40E08B`) |
| restart on end | `0x40E0C0` | `0x52C518` := −1 and request the old cue again |
| stop | `0x40E0E0` | `stop cdaudio`, `0x52C518` := −1, then jumps to `0x40DA90`, which stops the ambient voices |
| pause | `0x40E110` | `status cdaudio position` into the buffer `0x46A848`, then `stop` |
| resume | `0x40E150` | `play cdaudio from <buffer> to cue+2 notify` (`0x40E167`–`0x40E1A5`) |

**Volume curve [V, derived numbers].** `0x438460(v)`, `v` a byte: control value
`trunc(65535 · log(1 + v/255) / log 2)` in both halves of the word (`0x4384C8`–`0x4384CF`; the
constants at `0x45A000`/`0x45A008`/`0x45A010` are 255.0, 1.0, 65535.0 and `0x43ACFA` is the CRT
`log`, name string `0x46815A`). From a percentage: `v = (pct·256 − pct) / 100` (integer,
`0x40E07B`–`0x40E082`). Known answers: pct 0 → v 0 → 0; 25 → 63 → 20874; 50 → 127 → 38211;
75 → 191 → 52857; 100 → 255 → 65535 [derived]. That the device scales its output linearly in
the 16-bit control is [H] (it is the Windows aux contract, not read from the binary).

#### §2.34.b Where the track number is stored

The level's `Music` placement is the only source of a level track [V]: `0x423A60` reads
`movsx eax, [placement+0x1A]` (= `p1`, the first `GNMY` parameter, §2.5) at `0x423A65`; if
`p1 > 0` it calls `0x40E0B0` (`0x423A6E`); then removes itself (`0x423AA1`). **`p1` ≤ 0 or no
placement = no request: whatever plays keeps playing.** The placement's flags carry two bits
that matter: `0x4000` = spawned by the build pass (`0x41241C`), so the cue fires at level build
(before the entry sequence, §2.20); `0x2000` = never spawned by the pass (only the `TITLE` one has
it). **Flag bit 0 (`0x4001`)** with the record's `K ≥ 1` sets `0x59F170` := 1 (`0x423A76`–`0x423A92`);
the `Exit` copies it to `0x59E75C` (`0x42774E`) — the **fade-on-exit** bit of §2.34.f. Measured:
the 12 placements with the bit are exactly the 12 sub-levels that are followed, in the same
section, by a sub-level with a **different** cue (12/12; no other sub-level is followed by a
different cue) [M, table †] — so the bit means "this sub-level's music fades out at its `Exit`
because new music follows" (the reading is [H], the rule is [V]).

**The disc side [M].** The ISO 9660 directory of `Lomax.bin` lists `MUSIC/*.DAT`, 24 files; each
starts at the first sector of a CD-DA track (`LBA = INDEX 01 of the cue + 150`; the cue's
`PREGAP 00:02:00` on track 2 is virtual, not in the `.bin`) and is 150 sectors shorter than its
track. The file names therefore label the tracks (§4 said "`MEDI1.DAT` = track 2 … `WESTWLD4.DAT`
= track 25 `[S3]`"; the whole map is now measured):

| Disc track | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p1` | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
| stem | `MEDI1` | `MEDI2` | `MEDI3` | `HAUNTED1` | `HAUNTED2` | `HAUNTED3` | `WESTWLD1` | `WESTWLD2` | `WESTWLD3` | `EDWRLD1` | `EDWRLD2` | `EOL1` |

| Disc track | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p1` | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 |
| stem | `EOL2` | `EOL3` | `AMAZON1` | `AMAZON2` | `AMAZON3` | `MAPLEVEL` | `SHOWDOWN` | `TITLES` | `TRAINING` | `CONTINU2` | `BONUS` | `WESTWLD4` | *(no file)* |

The stems agree with the data: `p1` 4–6 are used only by `HAUNTED`, 7–9 only by `WEST`, 10–11 and
19 only by `ED`, 16 only by the `AMAZON` ambience section, 18 by `MAP`, 20 by `TITLE`, 23 by
`BONUS` [M]. The three `EOL` tracks and `SHOWDOWN` are the last sub-level of `MEDIEVAL` (13),
`HAUNTED` (12), `WEST` (14) and `ED` (19) — the end-of-world levels. That `EOL` means "end of
level" and `SHOWDOWN` is the final boss is [H] (names only).

#### §2.34.c The level → track table (`p1` per sub-level) [V decode, M run]

Sections and sub-levels are the 24-entry table at `0x466450` (§2.10.a, plan 47 §1.2); the playfield
plane of each sub-level is the one carrying the `Music` placement (the shared backdrop planes carry
none). `†` = flags `0x4001` (fade on exit), `‡` = flags `0x2000`. Columns "Ambient" and "Jingle
byte" are the section entry's `+0x09` / `+0x08` (§2.34.h).

| Section | World file | Ambient (`+0x09`) | Jingle byte (`+0x08`) | Sub-level → playfield plane → cue `p1` → disc track (stem) |
|---:|---|---|:-:|---|
| 0 | MEDIEVAL | MEDIEV | 1 | 0: plane 0 → **1** → 2 `MEDI1`†<br>1: plane 1 → **3** → 4 `MEDI3`<br>2: plane 2 → **3** → 4 `MEDI3` |
| 1 | MEDIEVAL | MEDIEV | 1 | 0: plane 3 → **2** → 3 `MEDI2`<br>1: plane 4 → **2** → 3 `MEDI2`†<br>2: plane 5 → **3** → 4 `MEDI3` |
| 2 | VILLAGE | MEDIEV | 1 | 0: plane 0 → **1** → 2 `MEDI1`†<br>1: plane 2 → **2** → 3 `MEDI2` |
| 3 | MEDIEVAL | AMAZON | 1 | 0: plane 6 → **16** → 17 `AMAZON2`<br>1: plane 7 → **16** → 17 `AMAZON2`†<br>2: plane 8 → **3** → 4 `MEDI3` |
| 4 | VILLAGE | MEDIEV | 1 | 0: plane 11 → **2** → 3 `MEDI2` |
| 5 | MEDIEVAL | MEDIEV | 2 | 0: plane 9 → **3** → 4 `MEDI3`†<br>1: plane 10 → **13** → 14 `EOL2` |
| 6 | HAUNTED | HAUNTD | 5 | 0: plane 0 → **4** → 5 `HAUNTED1`<br>1: plane 1 → **4** → 5 `HAUNTED1` |
| 7 | HAUNTED | EDWORL | 1 | 0: plane 2 → **5** → 6 `HAUNTED2`<br>1: plane 3 → **5** → 6 `HAUNTED2` |
| 8 | HAUNTED | HAUNTD | 5 | 0: plane 4 → **6** → 7 `HAUNTED3` |
| 9 | HAUNTED | HAUNTD | 5 | 0: plane 7 → **4** → 5 `HAUNTED1`†<br>1: plane 8 → **5** → 6 `HAUNTED2` |
| 10 | HAUNTED | HAUNTD | 5 | 0: plane 9 → **6** → 7 `HAUNTED3` |
| 11 | HAUNTED | HAUNTD | 5 | 0: plane 20 → **4** → 5 `HAUNTED1`†<br>1: plane 22 → **5** → 6 `HAUNTED2` |
| 12 | HAUNTED | HAUNTD | 2 | 0: plane 23 → **5** → 6 `HAUNTED2`†<br>1: plane 24 → **12** → 13 `EOL1` |
| 13 | WEST | CANYON | 1 | 0: plane 0 → **7** → 8 `WESTWLD1`†<br>1: plane 1 → **8** → 9 `WESTWLD2` |
| 14 | WEST | EDWORL | 1 | 0: plane 2 → **9** → 10 `WESTWLD3` |
| 15 | WEST | CANYON | 1 | 0: plane 5 → **7** → 8 `WESTWLD1`†<br>1: plane 6 → **8** → 9 `WESTWLD2` |
| 16 | WEST | EDWORL | 1 | 0: plane 7 → **9** → 10 `WESTWLD3` |
| 17 | WEST | CANYON | 2 | 0: plane 10 → **7** → 8 `WESTWLD1`†<br>1: plane 11 → **14** → 15 `EOL3` |
| 18 | ED | EDWORL | 5 | 0: plane 0 → **10** → 11 `EDWRLD1`<br>1: plane 1 → **10** → 11 `EDWRLD1` |
| 19 | ED | EDWORL | 5 | 0: plane 2 → **11** → 12 `EDWRLD2` |
| 20 | ED | EDWORL | 6 | 0: plane 12 → **11** → 12 `EDWRLD2`†<br>1: plane 13 → **19** → 20 `SHOWDOWN` |
| 21 | BONUS | — | 5 | 0: plane 0 → **23** → 24 `BONUS`<br>1: plane 1 → **23** → 24 `BONUS`<br>2: plane 2 → **23** → 24 `BONUS`<br>3: plane 3 → **23** → 24 `BONUS`<br>4: plane 4 → **23** → 24 `BONUS` |
| 22 | MAP | — | 5 | 0: plane 0 → **18** → 19 `MAPLEVEL` |
| 23 | TITLE | MEDIEV | 1 | 0: plane 4 → *no `Music` placement* (silence)<br>1: planes 0–3 → plane 0 → **20** → 21 `TITLES`‡ (started by the title entity, not by the pass; §2.34.e) |

**Counts [M].** 47 sub-levels, 46 `Music` placements in the section table's planes (+1 in `MAIN`); distinct `p1` used by the data: 1–14, 16, 18,
19, 20, 22, 23 (the `MAIN` plane carries 22; see §2.34.e); `p1` **15, 17, 21 (code only), 24, 25
are never requested by any placement** (disc tracks 16 `AMAZON1`, 18 `AMAZON3`, 25 `WESTWLD4`,
26 unnamed) — Q83. `MEDIEVAL` sections 0 and 3 share backdrop planes but not cues. `MEDIEVAL`
section 0 sub-level 0 (plane 0, `Music` at (117, 407), flags `0x4001`, `p1` = 1) plays **disc track
2** = `MEDI1`.

#### §2.34.d What each other state plays

| State | Cue `p1` → disc track | Where | Grade |
|---|---|---|---|
| Title screen (`TITLE` sub-level 1) | 20 → 21 `TITLES`, **after 240 ticks** of silence | the title entity (init `0x41D010`, `+0x88` := 240 at `0x41D05B`; update `0x41D1A0`): while `+0x88` > 0 it forces volume 0 and the mute flag `0x498F6C` := 1 (`0x41D1FF`–`0x41D212`); when it reaches 0 it clears `0x52C518` and the mute flag and calls `0x40E0B0(0x14)` (`0x41D1BA`–`0x41D1D0`). The placement itself (flags `0x2000`) is never spawned | [V] |
| Title sub-level 0 | none | no `Music` placement | [M] |
| Map | 18 → 19 `MAPLEVEL` | the `MAP` plane's placement, flags `0x5C00` (spawned at build) | [V] |
| Bonus (5 sub-levels) | 23 → 24 `BONUS` | each sub-level's placement | [V] |
| Bonus tally | music **paused** while the count runs, resumed after | `0x430C67` pause, `0x430D56` resume, both only when the section's world-file index (`+0x0A`) is 5 = `BONUS` | [V] |
| Continue / `MAIN` plane 0 | 22 → 23 `CONTINU2` | `MAIN.WLD` plane 0 holds a `Music` (flags `0x4000`); that plane is the continue screen is [H] (the stem; `MAIN` is not in the section table) | [H] |
| Attract demo, playlist entry 7 | 21 → 22 `TRAINING` | the demo overlay's init `0x41C870` calls `0x40E0B0(0x15)` (`0x41C9C4`) when the playlist index `0x46AB50` = 7; entry 7 is section 16 sub-level 0 (`0x466410`, §2.10.a); other entries get the level's own cue. Whether the overlay's call lands before or after the level's `Music` spawn is not traced | [V call, H order] |
| Level complete, world end, game over | **no track**: three jingles (§2.34.f), music fades out | banner routine `0x427940` | [V] |
| Boss / end-of-world levels | 13 `EOL2`, 12 `EOL1`, 14 `EOL3`, 19 `SHOWDOWN` | sub-level 1 of sections 5, 12, 17, 20 | [V] cue, [H] "boss" |
| Credits / ending | **no request site found** — the strings (`0x463850`–`0x4638B8`) sit in a pointer table at `0x464970` referenced from `0x464AF4`, indexed, so what plays then is whatever cue is running | Q83 | [H] |

#### §2.34.e When the music starts and stops [V unless marked]

- **Start.** The cue fires in the level-build pass (`0x4123A0` spawns every flag-`0x4000`
  placement), i.e. at level *load*, before the fade-in completes and before the trapdoor sequence
  (§2.20): the first level's `MEDI1` is already playing when the box drops. The volume is the
  user's `CD-Volume` at that moment; at the transition counter `0x52C5F4` = 60 (`0x40F5BD`) the
  volume is set to `CD-Volume·255/100` again (`0x40F5E0`–`0x40F5F9`).
- **Loop.** `MM_MCINOTIFY` (`0x3B9`, compare at `0x404495`) with `wParam` = 1
  (`MCI_NOTIFY_SUCCESSFUL`, `0x404949`) calls `0x40E0C0`, which re-requests the same cue: the track
  repeats from its first sample forever. A superseded or aborted play (stop, a different cue)
  does not restart [V by the `wParam` test].
- **Same cue again = nothing.** `0x40E018`–`0x40E021`.
- **Change of cue inside a running game.** A new `play` supersedes the old one at once; there
  is no crossfade. Section changes go through the selector instead (below).
- **Stop.** `0x40E0E0` is called from exactly four places: start-up (`0x403639`), shutdown
  (`0x403EA1`), turning UseCD off in the options dialog (`0x40E471`) and the **section selector**
  (`0x417CFD`, runs on every load of a new section, the title, the map, a bonus or a demo). It
  is **not** called by the sub-level advance (`0x40F670`/`0x40EB80(0)`), by the death rebuild, or
  by the banner routine.
- **Sub-level advance.** The music keeps playing; the next sub-level's cue replaces it only if
  it differs (e.g. section 0: sub-level 0 `MEDI1` → sub-level 1 `MEDI3`; section 6: both
  `HAUNTED1`, so the track does not restart) [V]. A fade-on-exit cue (†) is faded out over the
  64-tick transition first (§2.34.f; the exact byte series, the first-tick silence and the new cue's
  full-volume start are §2.38.g).
- **Death and respawn [V; answers Q79 b].** A lost life neither stops nor fades the music
  (the fade flag `0x59E75C` is set only when the *last* life goes: `0x41016D`, `0x410302`). The
  rebuild runs the build pass again, the `Music` placement fires `0x40E0B0(p1)` again and the
  same-cue test returns — **the track keeps playing without restarting** (§2.31 said the restart
  was [H]; it does not happen). The volume is re-asserted at counter 60 of the next start.
- **Pause / resume.** The pause routine `0x4049D0` stops the ambient loops, sets the pause flag
  `0x52C5F8`, raises the pause banner and calls `0x40E110` (`0x404A2A`): the position is saved and
  the CD stops. Triggers: **the `P` key** (input bit `0x0800`, `0x403F40`–`0x403F8E`, §2.28; it
  toggles, and is ignored during the level-start/-end transitions), `WM_ACTIVATE` (`6`) with the
  active word 0 (`0x40452A`) and `WM_ACTIVATEAPP` (`0x1C`) with 0 (`0x40461F`), and one menu
  command (`0x40E8E1`). The resume routine `0x404A40` runs only while the main window is the
  active window (`GetActiveWindow` compare, `0x404A4A`–`0x404A56`): it clears the flag and
  `0x404A88` → `0x40E150` restarts the CD **from the saved position**. The routine is also called
  at start-up/after dialogs (`0x4035BD`, `0x403625`, `0x40E2A5`, `0x417A3E`).
- **UseCD toggled in the options dialog** (`0x40E2C0`, applied at `0x40E45C`/`0x40E471`): off → stop;
  on → the last requested cue (`0x461CFC`) is requested again **from its beginning**.
- **Shutdown** closes the device (`0x403F0B`) and restores the aux volume.

#### §2.34.f Fades and jingles [V]

State: `0x498F6C` mute flag, `0x52C594` jingle duck counter, `0x59E75C` fade-on-exit flag
(cleared at every level init, `0x40FA5B`/`0x40FA61`/`0x40FA79`/`0x40FA7F`), `0x52C5F4` transition
counter (+64 at a start, −64 at an end, §2.10). Per-tick routine `0x40F530`:

| Rule | Formula | Site |
|---|---|---|
| **Jingle duck** while `0x52C594` = n > 0 and not muted | n := n − 1 each tick; volume byte := `CD-Volume · n · 8 / 100` (integer) | `0x40F551`–`0x40F56C` |
| Fade of a **fade-on-exit** level end | counter −64…−1, only if no jingle ran (`0x52C594` = 0 and `0x59E75C` ≠ 0): volume byte := `CD-Volume · e · 4 / (−100)`, e = counter (negative); i.e. linear over 64 ticks. **Corrected by S0-01 (§2.38.g):** the first evaluation is counter −64, which at `CD-Volume` 100 gives 256, and `0x438460` takes a **byte** (`mov al, [esp+0x10]`, `0x438470`) so the first tick is volume 0; 252/255 is the second evaluation (counter −63), the one this row listed as the first | `0x40F60B`–`0x40F640` |
| Restore | counter = 60 at the next start: volume byte := `CD-Volume·255/100` | `0x40F5BD`–`0x40F5F9` |

`0x59E75C` is raised by: the last life lost (`0x41016D`, `0x410302`), a bonus level's end
(`0x41020A`), banner kinds 2–6 (`0x427A96`, `0x427AEA`, `0x427B44`, `0x427B92`, `0x427BE2`), the
demo-end paths (`0x419E11`, `0x41B483`) and the `Exit` when the `Music` flag bit 0 was set
(`0x42774E`).

**The jingles are played [V; corrects §2.21.f and the Q68 residual].** One routine `0x40D860(id)`
(single call `0x427BFB`) plays `JINGLES\<stem>.WAV` through DirectSound and starts the duck:
`0x52C594` := 1 for id 0, `0x20` for ids 1 and 2 (`0x40D88E`–`0x40D89C`). The call is reached from
three `push` sites, not one: `push 0` at `0x427AA5` (banner kind 2 = game over → `GAMEOVER`),
`push 1` at `0x427B68` (kind 4 = the `Finish` lift → `LEVELEND`) and `push 2` at `0x427BF9` (kind 6
→ `WORLDEND`; this is the only one §2.21.f saw). So: **game over** mutes the music on the next
tick (n = 1 → volume 0); **level end** and **world end** duck it linearly over 32 ticks while the
jingle plays. The jingle is *not* a CD track; no CD track plays during it, and the music is not
resumed until the next level's counter-60 restore (or the selector's stop). Preload: `GAMEOVER` at
start-up (`0x403631`); the section entry's byte `+0x08` bit 1 → `WORLDEND`, else bit 0 →
`LEVELEND` (`0x417D8A`–`0x417DBB`); the byte's bit 2 (values 5, 6) is unexplained (Q82).
Observed values: 1 (sections 0–4, 7, 13–16, 23), 2 (5, 12, 17), 5 (6, 8–11, 18, 19, 21, 22), 6 (20).

#### §2.34.g When the disc is absent [V]

- **No CD device** (`open cdaudio` fails, `0x4034D4`–`0x4034DA`): `0x461C7C` := 0 and the start-up
  runs a modal dialog loop (`0x403508`–`0x403536`; class constructor `0x402B00`, result 2 =
  cancel → shutdown `0x403573`). So a machine with no CD audio device never reaches the game.
- **A device, no or wrong disc**: `open` succeeds, every later `mciSendString` fails and its
  result is ignored → **silence, no message, the game runs normally**. The verification routine
  `0x40E900` is called at `0x40353B` (sets `tmsf`, queries `status cdaudio length track N` for
  N = 2…24 and compares minutes/seconds/frames with a 23-entry table at `0x4625A0`), but **in
  this executable the verdict is not branched on**: `0x403542` is an unconditional `jmp`
  (`EB 79`) to the start-up continuation. Measured: all 23 table entries equal the lengths derived
  from the cue's `INDEX 01` differences (`INDEX(N+1) − INDEX(N)`), so the cue's numbering and
  offsets are the executable's MCI numbering [M, §2.34.i test 1]. Tracks 25 and 26 are not checked
  and not requested.
- Our engine's equivalent is "no `Lomax.cue`/`Lomax.bin` configured → no music, no message".

#### §2.34.h Ambience and the other two section bytes [V]

The section entry's `+0x09` (signed) selects the **ambience loop pair** (not music): index into the
six-entry table `0x462508`: 0 `MEDIEV`, 1 `VILLAG`, 2 `HAUNTD`, 3 `CANYON`, 4 `EDWORL`, 5 `AMAZON`
(−1 or ≥ 6 = none), started by `0x40DE90` (`0x417DD4`, `0x40368E`) as two looped `_L`/`_R` voices
when `UseAmbient` is on. Measured per section in the table of §2.34.c; `VILLAG` is never selected
by any section. It is independent of the CD music and uses `Ambient-Volume`.

#### §2.34.i Builder list and known-answer tests

Builder items (card FL54 owns the disc reader; this list is the policy layer, built by FL57 —
what differs or is not wired is listed in [`music.md`](music.md)):

1. **Cue source.** On level build, read `p1` from the playfield plane's `Music` placement; request
   the cue only if `p1 > 0`; disc track = `p1 + 1`. No EXE table, no hard-coded map — keep §2.34.c
   as a cross-check test only.
2. **Request semantics.** `request(cue)`: remember it; if audio is unavailable or UseCD is off
   → nothing; if it equals the playing cue → nothing; else start the track from its first sample,
   superseding the old one.
3. **Loop.** At the end of the track start it again (same cue); a stop/supersede must not restart.
4. **Stop** on a section/title/map/bonus/demo load and at quit; **keep** across sub-level advance and
   the death rebuild (the rebuild's repeated request is a no-op).
5. **Pause/resume** on the `P` key and on focus loss/gain: keep the position, resume from it.
6. **Volume and fades** per §2.34.a/f: user percent, jingle duck 32 ticks (id 0: mute next tick),
   fade-on-exit over 64 ticks when the `Music` flag bit 0 is set, restore at counter 60.
7. **Title:** silence for 240 ticks after the title screen appears, then cue 20.
8. **Jingles:** play `GAMEOVER`/`LEVELEND`/`WORLDEND` on banner kinds 2/4/6 (separate from the CD
   reader; they are on-disk WAVs under `JINGLES/`).
9. **Absent disc/config:** silent, no error beyond a log line.
10. **Do not** ship, convert or cache any decoded audio; read the user's disc image at run time.

Known-answer tests (all synthetic or arithmetic; no game bytes):

1. **Track geometry.** From the cue's `INDEX 01` times in 75-frame sectors, track N's length is
   `INDEX(N+1) − INDEX(N)` (the last track runs to the end of the `.bin`: 294 388 sectors =
   692 400 576 / 2352). Expected `m:s:f`: 2 → 2:58:58, 3 → 3:03:08, 4 → 2:58:42, 5 → 3:01:39,
   6 → 2:58:14, 7 → 2:46:14, 8 → 3:06:62, 9 → 3:06:48, 10 → 3:07:60, 11 → 2:44:66, 12 → 3:18:19,
   13 → 1:07:27, 14 → 1:08:07, 15 → 1:06:14, 16 → 2:59:07, 17 → 3:01:63, 18 → 2:51:25, 19 → 1:50:08,
   20 → 1:45:43, 21 → 1:54:69, 22 → 2:43:19, 23 → 1:12:33, 24 → 1:01:01, 25 → 3:06:62,
   26 → 3:12:17. Tracks 2–24 equal the 23-entry table in `LOMAX.EXE` at `0x4625A0` (6 bytes
   per track: minutes, seconds, frames as `i16`).
2. **File offset.** Track N's audio begins at byte `INDEX01(N) · 2352` in `Lomax.bin`; the ISO
   file system's `MUSIC/*.DAT` start sector is that sector + 150 (track 2: file sector 14 563,
   ISO sector 14 713, byte 34 252 176 [derived]).
3. **Cue → track.** `MEDIEVAL` plane 0 → `p1` 1 → disc track 2; `MEDIEVAL` plane 1 → 3 → 4;
   `HAUNTED` plane 24 → 12 → 13; `ED` plane 13 → 19 → 20; `MAP` plane 0 → 18 → 19; `BONUS`
   planes 0–4 → 23 → 24; `TITLE` plane 0 → 20 → 21; `TITLE` plane 4 → no cue. Every row of §2.34.c.
4. **Command string.** Cue 1 → `play cdaudio from 2 to 3 notify`; cue 20 → `… from 21 to 22 …`;
   resume of cue 4 at saved position `P` → `play cdaudio from P to 6 notify`.
5. **Same cue.** `request(1)`, `request(1)` → one play command. `request(1)`, `request(3)`,
   `request(1)` → three.
6. **Loop.** After `request(1)`, a successful end-of-track notification issues a second identical
   play command; an aborted/superseded notification issues none.
7. **Death.** `request(1)` … lose a life (rebuild issues `request(1)`) → still one play command,
   no stop; losing the *last* life raises the fade flag.
8. **Sub-level advance.** Section 6 sub 0 → sub 1: no new command; section 0 sub 0 → sub 1: one
   new command (cue 3).
9. **Section load.** The selector's stop precedes the new section's cue: `stop` then `play`.
10. **Disabled and re-enabled.** UseCD off while cue 3 is requested → no command; on again → one
    command for cue 3 from the start.
11. **Volume.** Percent 0/25/50/75/100 → byte 0/63/127/191/255 → control 0/20874/38211/52857/65535.
12. **Fades.** Jingle duck from `CD-Volume` 100: bytes 248, 240, … at ticks 1, 2, … (`100·n·8/100`
    with n = 31, 30, …); game over: 0 at tick 1. Exit fade (flag set, no jingle) at `CD-Volume`
    100: **byte 0 at counter −64 (256 wraps, §2.38.g)**, 252 at counter −63, 128 at −32, 4 at −1.
13. **Title.** No cue for ticks 0–239 after the title entity appears (volume 0, mute flag set);
    at tick 240 one request for cue 20 and the mute flag cleared.
14. **Absent disc.** No configured image → no command, no exception, `request` returns normally.
15. **No game bytes in the repo.** `grep -rniE '[0-9a-f]{64}' docs tests` stays empty; the track
    lengths above are arithmetic on public cue numbers and do not identify audio.

**Reproduce (scratch scripts outside the repository):**

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/fl53/lomax.asm
python3 -I names.py "$LOMAX_GAME_DIR/LOMAX.EXE"                  # 0x464650 / 0x4647B8: index 37 'Musi' → 0x423A60
env PYTHONPATH=src python3 -I music_by_plane.py "$LOMAX_GAME_DIR"  # every plane of every WLD: Music p1 + flags (§2.34.c)
python3 -I section_table.py "$LOMAX_GAME_DIR/LOMAX.EXE"          # 0x466450 selector decode → planes → p1 (the table)
python3 -I iso_music_dir.py Lomax.bin                            # ISO directory only: MUSIC/*.DAT name, sector, size
python3 -I cue_lengths.py Lomax.cue Lomax.bin                    # INDEX differences vs the 0x4625A0 table: 23/23 equal
```

Measured outputs: `Music` placements `p1` per plane as in §2.34.c (one per sub-level, 46/47;
`TITLE` sub-level 0 has none); the
ISO directory lists 24 `MUSIC/*.DAT` entries whose sectors equal `INDEX 01 + 150` of tracks 2–25
(24/24) and none for track 26; the `0x4625A0` table equals the cue-derived lengths for tracks
2–24 (23/23); the four call sites of `0x40E0B0` are `0x40E45C`, `0x41C9C4`, `0x41D1D0`, `0x423A6E`, and the
four of `0x40E0E0` are `0x403639`, `0x403EA1`, `0x40E471`, `0x417CFD` (whole listing) [M].

## 6. `GAME.TXT` **[V shape, V markers]**

Localised strings with `@`, `#` and `&` markers, loaded once at startup `[S2]`.
Measured: 19,532 bytes, 1,321 lines, **0 non-ASCII bytes** (single-byte
encoding, consistent with latin-1/latin-2 for the Polish retail release),
longest line 53 characters, marker counts `#` 420, `@` 4, `&` 1.

The markers' meaning is read from the loader `0x416BA0` (§2.18.f) [V]:
- `#` **ends** a message. The text lines before it are the message.
- `@` starts the next of 5 language blocks of 90 entries.
- `&` ends the file.

The user's file has 84 messages per block [M]. The earlier reading "nearly all strings are
`#`-prefixed" is withdrawn: `#` is a terminator, not a prefix. The in-game font has no
lower-case glyphs (§2.18.e).

## 7. Registry **[D]**

`HKCU\Software\Psygnosis\Lomax` for configuration `[S1]`, with `System` and
`Extra` subkeys used by the existing loader for its own options `[S3]`. Window
size is stored as `WinW`/`WinH` `[S3]`. There are no save files: progress is a
password `[S1]` `[S2]`.

Sound values read and written by `LOMAX.EXE` under `System` [V, §2.21]: `UseEffects`
(`0x461CEC`), `Effects-Volume` (`0x464578`, 0–100), `UseAmbient` (`0x461CF0`),
`Ambient-Volume`, `UseCD`, `CD-Volume` (`0x464574`) and `4Channels` (`0x461CF8`: 4 mixed
voices instead of 8) (`0x402F49`–`0x40300A`).

## 8. Password format **[D]**

The password is XORed with `0xB7A4` and packs section (5 bits), lives (5 bits),
continues (2 bits) and a 4-bit checksum, displayed as eight two-bit gems `[S2]`.
Reimplementing this is LMX-7; the algorithm is documented, the two existing
generators are unlicensed.

## 9. Rules for this repository

1. A format may be **described** here before it can be **parsed** in code.
2. Parsers ship only for **confirmed** layouts; before that, ship a scanner that
   reports offsets.
3. Every parser gets a synthetic-fixture test (`tests/fixtures/synth.py`) and,
   where possible, a byte-exact round-trip test.
4. Never commit a game file, a disc image, extracted art or a full hash of a
   copyrighted binary.

### 2.33 The hero's ledge teeter: `EDGE` and the ledge probe `0x413940` (2026-12-07, FL52)

Maintainer playtest 2026-12-07 item 1: "we are missing the animation when standing close to the edge of the platform" (recording `vD_edge.webm`, outside Git). Method: read-only `objdump -d` of `LOMAX.EXE` (`.text` VA = file offset + `0x400C00`), `MAIN.WLD` `Hero` clips through `anim_clip`, and a frame-difference timeline of the recording (`ffmpeg` crop of the hero, per-frame pixel difference, `pts_time` for timing). No frame, sprite or hash is stored. Extends §2.9.b (probe) and §2.6.2 a row 27 (selector).

#### §2.33.a The clip [V]

`Hero` → **`EDGE`**: 20 keyframes = **10 poses** (each pose is a `0x1` layer plus a `0x80` terminator), rate **68** → one pass = ⌈10·256/68⌉ = **38 ticks** [derived]. It ends by **wrapping**, not by holding: `0x416110` sets it without the hold-last bit, and the selector stops re-selecting it after the first wrap (§2.33.b). The engine selects it since FL56 (one pass, §2.33.f); the other idle clips (`STA1` 30 poses / 120 ticks, `STA2` 76 / 287, `WAHL` 30 / 164, `DIZZ` 8 / 27) are different clips.

#### §2.33.b The trigger and the end [V]

Selector row 27, `0x411D6B`–`0x411DD3`, in the grounded branch after `LND1` (row 26) and **before** `DIZZ`/`WAHL`/the idle rows 28–31, so it wins over idle:

| Step | Test | VA |
|---|---|---|
| 1 | `\|vx\|` = 0 (`esi`; else the moving rows, `0x411F1B`) | `0x411D6B` |
| 2 | wall-probe result `0x59E950` = 0 (stored from `0x412F50` at `0x411158`; zeroed at level load, `0x40F9D8`) | `0x411D73` |
| 3 | "already teetered" flag `0x46ABB4` = 0 | `0x411D7C` |
| 4 | ledge probe `0x413940()` ≠ 0 (§2.33.c); otherwise fall to `DIZZ`/`WAHL`/idle | `0x411D85` |
| 5 | if the clip **wrapped this tick** (`[esp+0x24]`, the advance result, §2.6.2) **and** the playing clip is `EDGE` (`[esp+0x1C]`, the tag at tick start): `0x46ABB4` := 1 — `EDGE` is spent | `0x411D8E`–`0x411DA8` |
| 6 | set `EDGE` with `0x416110` (no restart if playing); **only on the tick it changes** (return 1) play sound `0x35` (`WOOAAH`, sound table) with lock **40**: `0x40D570(0, 0x35, 0x28)` | `0x411DAB`–`0x411DCB` |

* **No timer.** There is no idle-counter condition: `EDGE` starts on the **first tick** the hero is grounded, still, wall-free and the probe reports a ledge. It does not wait for the `STA1` freeze (row 30).
* **One pass per standing episode.** `0x46ABB4` is cleared (`0x411476`) on any tick with `|vx|` ≠ 0 or state `0x49C4C4` & `0x5` (airborne / duck), and at level load (`0x40F9DE`). Standing still at the ledge after a pass therefore falls through to rows 28–31 (idle: `STA1` frozen, then played `STA1`/`STA2`) and **does not teeter again** until the hero moves, jumps or ducks.
* **Idle counter.** Every tick that leaves through `0x412037` without entering the idle branch (`[esp+0x40]` = 0, zeroed at `0x40FBAF`, set only at `0x411E68`) resets `0x46ABBC` := 0 (`0x41203F`), so the idle timer restarts from 0 when `EDGE` ends.
* **What ends it:** the wrap (one pass), any `|vx|` ≠ 0 (step 1), leaving the ground, a wall hit (step 2), or the probe turning false (the same tick falls to the idle rows). The hero **stays put**: row 27 writes no `x`, `vx` or `vy`; nothing pushes it over the edge.

#### §2.33.c The ledge probe `0x413940` and the facing it sets [V]

Extends §2.9.b. `x`/`y` are the hero's integer words `0x59F23C`/`0x59F240`; `floor(px)` is `0x413B90(plane 0x498F1C, px, y, 4)`, `0x4E20` = no floor.

* **Ground (`0x59C744` = 0):** the left side first, at `px = x − 7` (`0x4139AC`): *edge* if `floor == 0x4E20`, **or** (global kind `0x52C4C8` = 2 **and** `floor > y`, below the feet), **or** `|floor − y| > 10`. Edge → **mirrored bit `0x8` of `0x59F258` set** (the hero faces **left**) and return 1 (`0x413A63`). Otherwise the same test at `px = x + 7` (`0x413A01`); edge → bit `0x8` **cleared** (faces **right**), return 1 (`0x413A4F`). Otherwise 0. **Left wins** when both sides are edges. The probe runs every tick until step 5, so the hero is turned to face the drop and stays so afterwards.
* **Object platform (`0x59C744` ≠ 0):** `si = x − obj.x` (`+0x3C`), box words at `[obj+8] + 0x10` (left `+0`, right `+4`). `si` < 0: edge (left, face left) iff `box.left + 8 > si`; `si` ≥ 0: edge (right, face right) iff `si > box.right − 8`. [V] code; that `0x59C744` is the "standing on" object is [H].
* The two sides do not depend on the facing: the hero teeters at a left and at a right ledge, mirrored.

#### §2.33.d Known-answer tests (derived from the disassembly; synthetic floors, `y` = feet)

| Case | floor(x−7) | floor(x+7) | kind | Result | Facing bit `0x8` |
|---|---|---|---|---|---|
| flat | `y` | `y` | any | 0 | unchanged |
| right ledge, void | `y` | none | any | 1 | cleared (right) |
| left ledge, void | none | `y` | any | 1 | set (left) |
| both void | none | none | any | 1 | set (left wins) |
| step down 10 px | `y+10` | `y` | 0 | 0 | unchanged |
| step down 11 px | `y+11` | `y` | 0 | 1 | set |
| step up 11 px | `y−11` | `y` | 0 | 1 | set |
| kind 2, floor 1 px below | `y+1` | `y` | 2 | 1 | set |
| kind 2, floor 5 px above | `y−5` | `y` | 2 | 0 | unchanged |
| platform box (−16, +16), `si` = −8 / −9 | — | — | — | 0 / 1 | unchanged / set |
| platform box (−16, +16), `si` = 8 / 9 | — | — | — | 0 / 1 | unchanged / cleared |

Sequence KATs: (1) still at a right ledge from tick 0: `EDGE` is set on tick 0 and `0x35` is requested once; (2) it wraps after 38 ticks, `0x46ABB4` = 1, and the next tick selects idle (`STA1` frozen) with the idle counter 0; (3) the same position never requests `EDGE` again until a tick with `|vx|` ≠ 0, state `0x1` or `0x4`; (4) `|vx|` ≠ 0 on any tick ends it at once.

#### §2.33.e Measured on the recording [M]

Hero crop, 117 video frames, `pts_time` timing (variable frame rate, 28–35 ms per frame). Frame numbers are 0-based; the tick is 60 Hz (§2.9).

| Event | Frame / time | Evidence |
|---|---|---|
| arms-out idle (`STA1`-like) bursts, then still | 0–26 (0.03–0.91 s); still 0.91–1.55 s | per-frame difference 4–6 k px, then 0 |
| the hero leaves the stance | frame 47, **1.58 s** | 11 k px differ from a stance identical for ≥ 20 frames |
| back in the stance | frame 87, **2.91 s** (last differing frame 86, 2.88 s) | difference to the stance falls from 15.8 k to ≈ 0.2 k px |
| non-stance span | **≈ 1.30–1.33 s ≈ 78–80 ticks** | `pts_time` 1.58 → 2.88/2.91 |
| a dip inside the span | frame 66, 2.20 s (0.62 s after the start) | difference to the stance drops to 10 k px |
| next activity | frame 113, 3.75 s | idle burst (hair/cape motion) |

Two findings. (1) The sequence ends in the frozen `STA1` stance, as the code predicts (`0x411ECE`–`0x411EF1` forces `STA1` after `EDGE`). (2) **The span is about twice the single 38-tick pass of the code reading**, and its two halves are *not* pixel-identical (frame 49 against its best later match: 10.8 k differing pixels), so it is not a plain double play. The second half (2.24–2.88 s ≈ 0.64 s) matches one `EDGE` pass in length and shape (arm windmill with motion trails, lean toward the drop, windmill); the first half (1.58–2.20 s) is a head-turn / lean-right pose set that is not attributed to a clip (Q81). **Feet-to-edge distance [H]:** not measured to the pixel (a scaled window, internal scale unrecorded); the code bound is the probe offset (a side is a ledge when there is no floor at `x ± 7`).

#### §2.33.f Builder list (items 1–4 implemented by FL56; item 5 open)

Engine choices, all [H]: one pass only (Q81); the wrap tick is not drawn as `EDGE`; "no wall" means this tick's horizontal move was not blocked; a conservative-solid cell at the feet row (off-map included) counts as floor; the object-platform branch is a pure function that is not wired (no standing-on object with its box), and on a `Jumppad` no probe runs. The probe's kind is that of the floor probe just made.

1. `engine/state.py`: add the ledge probe of §2.33.c as a pure function over the level's floor query (`floor(px) -> y | None`) with the object-platform branch; unit-test it with the §2.33.d table.
2. Add the `0x46ABB4` "teetered" flag to the player and its snapshot: set on the wrap tick of `EDGE`; cleared on `|vx|` ≠ 0, state `0x1`/`0x4` and level (re)load.
3. `select_clip`: insert row 27 between `LND1` and the idle rows: still, grounded, no wall, flag clear, probe true → `EDGE` (rate 68, 10 poses, wrap-terminated); set or clear the mirrored bit toward the drop; request `0x35` with lock 40 on the changing tick only; keep the idle counter at 0 while it plays.
4. No timer and no `STA1` precondition; do not make the clip hold its last pose.
5. Settle Q81 (the extra ≈ 40 ticks) before tuning the on-screen length.

### 2.35 Chaining `SPIN` while the jump key is held or mashed (2026-12-08, FL59)

Maintainer playtest: in the original a hero whose player keeps pressing the jump key keeps spinning; in the engine each hop shows one spin and then a crouch. Read from `LOMAX.EXE` (`0x410590`–`0x410757`, `0x410D3D`–`0x410F04`, `0x411FD0`–`0x41202D`); grades as in §2.14.c.

#### §2.35.a Which recording is which [M]

**B (`spin_B.webm`, 12.7 s) is the original and A (`spin_A.webm`, 6.7 s) is the engine** — the opposite of the card's first reading. A's window title is the engine's debug line (`fps=… plane=… tiles=… camera=…`) over a terminal running `lomax-modern play`; B's window is titled `Lomax+` with a menu bar (the community loader running the retail game; unlicensed, so only the observation is used). Both captures are variable frame rate (A 219 frames, B 412, 20–69 ms apart); times below are `pts_time`.

| | A (engine) | B (original) |
|---|---|---|
| Pattern [M] | crouch (the launch lockout, `JMP1`'s first pose) → hop with one spin (≈ 0.27–0.65 s in the first cycle) → landing → crouch again; `SPIN` is drawn in the air only, repeated per cycle | one unbroken `SPIN` from ≈ 1.51 s to ≈ 10.54 s (≈ 9.0 s) with no crouch and no standing frame inside it; first non-spin frame is the hero standing on the ground at ≈ 10.7 s |
| Reading | a launch made at touchdown or in the ground phase ends the spin (`cancel_spin` in `_update_spin`) | a launch leaves the `SPIN` clip running (§2.35.b item 3) |

Apex/landing heights in source pixels and the individual press ticks were **not** measured: the hero stays in a low band in B and the captures hold ≈ 30 distinct frames per second against 60 Hz ticks, too coarse to read each hop without tracking (Q85).

#### §2.35.b The mechanism [V unless marked]

1. **`SPIN` needs a new press while airborne; it cannot start on the ground** (`0x410726`–`0x41074D`: new-press word & jump mask, state `0x1`, `0x59E94C` < `0x9000`, signed compare). Nothing else reads the press: attack is the jump key (`Shoot`/`E` is the helmet throw, §2.28.b), so `prev_jump` is the right edge. There is no cooldown or lock apart from the counter gate; a press while spinning only re-sets `0x59F164`.
2. **Touchdown** (`0x410ED8`–`0x410F04`, reached by every landing; `0x410E19` clears state `0x1`): `0x59F164` ≠ 0 → `0x498F70` := 15 and `0x59F164` := 0; else `0x498F70` := 0. A landing without an active air-spin ends the ground phase; one with it re-arms it to 15.
3. **The launch does not clear the ground phase.** `0x410710` writes `0x59F164` := 0 and nothing else. The hero-side zeroing of `0x498F70` is at the hurt/death (`0x412E8C`), the rope (`0x413E27`), level entry (`0x40F9BA`, `0x41025A`) and the touchdown (`0x410EFA`); other stores (`0x41BEDE`–`0x4335B4`) are outside the hero tick and were not read [H: respawn/reset paths]. The selector's `SPIN` row tests `0x59F164` **or** `0x498F70` (`0x4116CE`–`0x4116E2`) and `0x412004`–`0x41202D` decrements `0x498F70` while `0x59F164` = 0 (held at 1 until the loop wraps). So a hop launched in the ground phase **keeps drawing `SPIN`, keeps the hit box and the contact protection** (§2.14.c) through the 10-tick lockout and into the air, until `0x498F70` runs out, a new air press sets `0x59F164`, or the next touchdown (with `0x59F164` = 0) zeroes it. [derived; the same-tick order touchdown → selector decrement follows the address order, not a run]
4. **Holding does not relaunch after a landing; a buffered press does.** A launch needs `0x59E94C` < 0 (§2.17.b); a jump held since the launch has the counter ≥ 0 at landing. A press made in the air (counter −1) and **still held at touchdown** launches on the first grounded tick (rows 5 → 6). A held key alone never spins: the launch tick has `0x9800` ≥ `0x9000` and there is no later edge.
5. **No spin on the launch ticks:** the counter is `0x9800` and falls `0x800` per tick only after the lockout (10 standing, 5 moving), so a held key becomes spin-eligible two ticks after the lockout (`0x8800`) if a new edge arrives; a released key (counter −1) at once.

#### §2.35.c Known-answer tables [derived from §2.35.b; touchdown given as a scripted event]

Per tick: jump section (held word) → SPIN test (new-press word) → touchdown → selector. Standing hero (lockout 10). Flight lengths are inputs from §2.17.c: tap-type hop touches down at launch tick + 30; full hold + 55. `C` = `0x59E94C`, `F` = `0x59F164`, `G` = `0x498F70`; values at the end of the tick; "clip" = selector draws `SPIN`.

**Tap** (press tick 1): C = `0x9800` at tick 1, −1 from tick 2; F = G = 0; clip never `SPIN`; touchdown at tick 31 sets G := 0.

**Hold** (held from tick 1 past the landing at 56): C = `0x9800` ticks 1–10, `0x9000` at 11, `0x8800` at 12 … 0 at 29, then 0; no edge after tick 1 → F = G = 0 all hop; no relaunch at the landing.

**Mash 5/s** (6 ticks down, 6 up, from tick 1; tap-type hops):

| tick | held | edge | C | air | F | G | clip | event |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 1 | `0x9800` | 1 | 0 | 0 | – | launch |
| 7 | 0 | 0 | −1 | 1 | 0 | 0 | – | release |
| 13 | 1 | 1 | −1 | 1 | 1 | 0 | SPIN | spin on |
| 25 | 1 | 1 | −1 | 1 | 1 | 0 | SPIN | re-press |
| 31 | 0 | 0 | −1 | 0 | 0 | 14 | SPIN | touchdown: G := 15, selector −1 |
| 36 | 0 | 0 | −1 | 0 | 0 | 9 | SPIN | ground phase |
| 37 | 1 | 1 | `0x9800` | 1 | 0 | 8 | **SPIN** | **launch with G = 8: the clip survives** |
| 44 | 0 | 0 | −1 | 1 | 0 | 1 | SPIN | |
| 45 | 0 | 0 | −1 | 1 | 0 | 0 | – | counter out (the wrap rule of §2.14.c may hold G at 1 longer) |
| 49 | 1 | 1 | −1 | 1 | 1 | 0 | SPIN | air press: spin on again |
| 67 | 0 | 0 | −1 | 0 | 0 | 14 | SPIN | touchdown (re-armed) |

**Hold, release, press again in the air** (held 1–20, released 21, held again from 27 and kept; first hop touches down at tick 52): C = `0x9800` at 1–10, `0x9000` at 11 … `0x4800` at 20, −1 at 21–26; tick 27: edge, air, C = −1 → F = 1, clip `SPIN`; tick 52 touchdown: F := 0, G := 15 then 14; the key is still held with C = −1, so tick 53 **relaunches** (C := `0x9800`, F := 0, G = 13, `SPIN` still drawn); with no second edge G runs down and the next touchdown (F = 0) zeroes it.

#### §2.35.d Builder list (engine; implemented by FL60)

*FL60 implemented items 1–5 (`_update_spin`, `tests/unit/test_spin_chain.py`). The engine's ground counter reads 15 on the touchdown tick, so its G column is one above the tables here; touchdowns land on ticks 31 / 56 / 52 / 67 as scripted.*

1. `_update_spin`: **remove** `cancel_spin()` on `launched`. A launch clears only `spin_air` (`0x59F164`), keeps `spin_ground`/`spin_phase`, and the ground counter keeps running in the air.
2. Touchdown: `spin_air` → `spin_ground` := 15; otherwise `spin_ground` := 0 (ends the clip). Hurt, death, rope grab and respawn keep zeroing both.
3. Selector, hit box and contact protection follow `spin_air or spin_ground > 0` while airborne too (the `SPIN` row outranks the air clips and the lockout's `JMP1` crouch).
4. Keep the trigger (edge, airborne, counter < `0x9000`) and the level-triggered launch; a held key must not start a spin.
5. Fix the `cancel_spin` docstring ("a ground launch zero the spin [V]") and add the §2.35.c tables as tests (tap, hold, mash, hold-release) over `step_player` on a flat level with scripted `Input`s; the mash test asserts `SPIN` drawn on ticks 37 and 44 and the touchdown at 67.


### 2.38 Sub-level sequencing, the walk-in, the `Finish` lift, what carries over, music at transitions (2026-12-14, S0-01)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md)) by a read-only `objdump` pass over `LOMAX.EXE` (listing written outside the repository; line reader over `0x40EB10`–`0x40EDBF`, `0x40EDC0`–`0x40F040`, `0x40F530`–`0x40FB60`, `0x4101A4`–`0x41046F`, `0x410B00`–`0x410C90`, `0x411340`–`0x411480`, `0x413B90`–`0x413D40`, `0x417BD0`–`0x417C30`, `0x423A60`–`0x423AAA`, `0x424560`–`0x4245EB`, `0x42A2F0`–`0x42A470`, `0x42A780`–`0x42B2D0`, `0x42C7F0`–`0x42C840`, `0x42CAA0`–`0x42CAE0`, `0x42CD00`–`0x42CD7C`, `0x427670`–`0x427760`, `0x427940`–`0x427EA2`, `0x4055C0`–`0x4056F5`, `0x40DFF0`–`0x40E0A0`, `0x438460`–`0x4384D9`), the `MEDIEVAL.WLD` planes 0–2 through the repository's own loader (names and integers only) and arithmetic. Grades as in §2.10: **[V]** an instruction carries it, **[M]** measured by a command (integers and names only), **[derived]** arithmetic on graded numbers, **[H]** a guess or an unread step. Nothing was run in the original; no recording was taken; no game byte, frame or hash is stored. VAs can be re-read with `objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE"`.

**Reproduce** (scratch scripts outside the repository, not committed):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/s001/lomax.asm
python3 -I rng.py 40f530 40f860                       # address-range reader over lomax.asm
python3 -I cstr.py "$LOMAX_GAME_DIR/LOMAX.EXE" 4669b4 4669c0 4669d8   # record names used by the entry, banner and lift
env LOMAX_GAME_DIR=... python3 measure.py             # MEDIEVAL planes 0-2: Start/Finish/Exit/Revive/Music x, y, flags
env LOMAX_GAME_DIR=... python3 measure2.py            # plane widths, floor probes under each Start and the Finish
python3 -I kat.py                                     # the known-answer arithmetic of §2.38.g (no game data)
```

#### §2.38.a Verdict

- **Order inside a tick is now read [V]** (`0x404C5B`–`0x404C9E`): input poll `0x416660` → window spawn `0x412450` → **`0x40EE50`: the input lock, then every entity's update (`[entity+0x18]`, three slot banks, `0x40EF45`–`0x40F03F`)** → **hero update `0x40FB70`** → **transition / volume `0x40F530`** → tick counter `0x52C564` + 1 → draw `0x40F040`. So an entity update (`Start`, `Exit`, the lift, the banner) always runs **before** the hero update of the same tick and **before** `0x40F530`. This closes §2.20.c's "[H] update order" and §2.20.h's first item: the engine's choice that control begins on the tick after the hero's landing update is the original's (§2.38.d).
- **The Exit makes the hero run right on its own [V].** `0x49C4B0` ≠ 0 forces the "Right held" branch of the hero's horizontal update (`0x4103EE`–`0x4103F6` jumps to `0x410429`, §2.17.d) with no key, skips the ground probe (`0x410C31`) and the left-edge clamp (`0x41139F`), and is set at the Exit's firing tick `F`, not at the next level. So the hero accelerates 0.125 px/tick² to the row's maximum for **94 ticks** (`F` … `F + 93`) while input is locked and a hurt does nothing. The same flag drives the walk-in on the next level. This closes the "[H] that the hero walks in on its own" of §2.10.b.
- **The next sub-level's entry is a walk-in, not the trapdoor drop [V].** The `Start` takes the branch `0x42A95F`–`0x42AAB8` whenever `0x49C4B0` ≠ 0: no 240-tick hold, no puff, no drop, no `0x2F`/`0x45` sound, the trapdoor hidden, the hero at x = −100 on the floor under the `Start`, state 0 (§2.38.c). The `LET'S GO!` banner and sound `0x1A` still fire, **10 ticks** after the level start, and the banner is not drawn until the walk-in ends.
- **The transition is 30 + 64 ticks out, 64 in** (§2.38.b): 30 ticks of running, a 64-tick dissolve to black, the rebuild in the last tick of it, then the 64-tick dissolve in (§2.20.d) while the hero walks in.
- **The `Finish` is the open trapdoor as a lift [V]** (§2.38.e). The section ends 120 + 64 ticks after its banner, not at the banner. With the bonus flag set the original loads a `BONUS` level before `MAP`.
- **What carries** (§2.38.f): everything the hero owns carries across an `Exit`; only the placement-derived objects, the `Revive` state, the respawn point and the per-level timers are rebuilt. The six weapon counts and the selection **persist across `Exit`, death and the continue screen and are reset only by a new game** (`0x40EDC0`; the attract-demo overlay `0x41C93B`–`0x41C9A0` and the password path `0x417A74` write the selection too and are not reachable from play).
- **Music** (§2.38.g): `0.0 → 0.1` fades `MEDI1` over the 64-tick transition (first tick silent at `CD-Volume` 100) and starts `MEDI3` at the rebuild at full volume; `0.1 → 0.2` is silent of music changes (no fade flag, same cue, no restart); `Exit` plays **no** jingle; the `Finish` banner plays `LEVELEND`, ducks the CD to 0 in 32 ticks and the CD is stopped only by the selector. The engine's request of `LEVELEND` at the `Exit` was not the original's; removed by S0-02 (§2.38.h, item 7).

#### §2.38.b The `Exit` to the next sub-level, tick by tick [V unless marked]

Let `F` be the tick whose **entity phase** runs the `Exit` update and fires it (§2.10.b: hero on its plane, not airborne, x > plane width in px − 50, |hero y − Exit y| < 48 = `0x30`, `0x427701`–`0x42772B`). Ticks are counted from `F`.

| Tick | What | VA |
|---|---|---|
| `F` (entity phase) | `Exit` `+0x80` := 1, `0x59F174` := 1, `0x52C52C` := 1, **`0x49C4B0` := 1**, and `0x59E75C` := 1 **only if** `0x59F170` ≠ 0 (the level's `Music` placement carries flag bit 0, §2.34.b). Same tick, hero update: with `0x49C4B0` set the horizontal update takes the Right branch (vx += `+0xC` = 0.125, clamp at the row's right maximum, §2.17.d) with the keys cleared by the lock. | `0x42772D`–`0x42774E`; `0x4103EE`; `0x40FBE3`–`0x40FBF8` |
| `F + 1` … `F + 30` | the lock `0x52C52C` := 1 each tick; `+0x84` counts 30 → 0. A hurt is ignored (`0x59F174` ≠ 0, `0x412E4C`); the ground probe is skipped (`0x410C31`: the floor stays what the last probe stored) and so is the wall probe (`0x4103EE`). | `0x4276AF`–`0x4276CC`; `0x412E30`–`0x412E65` |
| `F + 30` (entity phase) | `0x52C5F4` := **−64** (only if it is 0). | `0x4276D2`–`0x4276DB` |
| `F + 30` … `F + 93` | `0x40F530` runs once a tick after the hero update: it evaluates the counter **before** incrementing it, so the evaluations are −64, −63 … −1 (64 of them, the first in tick `F + 30` itself). The picture is the dissolve of `0x4055C0`: with the counter negative `esi` = −counter and a mask pixel is drawn when `rand & 63 < esi` — the share of the scene kept falls from 64/64 to 1/64 [V arithmetic; which mask value is black is [H], as §2.20.d]. Music: §2.38.g. | `0x40F5AA`, `0x40F605`–`0x40F647`; `0x4055E7`–`0x4055FF`, `0x405657`–`0x40566D` |
| `F + 93` | the evaluation at −1 increments the counter to **0**: `0x405990` (a colour-fill `Blt`, flags `0x1000400`; the fill colour at `0x469FB8` was not read, black is [H]; it also writes `0x59F1DC` := 0) and, because `0x52C59C` is clear, **`0x40F670`**. The tick ends there; no `0x40F530` fade evaluation of the new level has run. | `0x40F64D`–`0x40F65D`; `0x405990` |
| in `0x40F670` | stop the two looped sounds `0x4645CC` (`HELILOOP`) and `0x4645D0` (`HELMSPN2`), both := −1 (`0x40F6BF`–`0x40F6FC`; the handles are identified by their stores `0x412094` and `0x42F4CC`, §2.21; this closes §2.31.h (b)'s second half); lives ≠ 0, `0x59C748` = 0 and `0x49C4B0` ≠ 0 → **`0x4645BC` + 1**, `0x40EB80(0)` (world reload: `0x4645C0` := `0x4645C4`, `0x4645C8` re-stored from the same value, the plane list `0x40EB10`), then `0x40EC40(0)` (rescan: **`0x46AB44` := −1**, every placement's `+0x14` := 0, the playfield plane `0x52C540`); `0x59C748` := 0; an in-flight helmet returns (§2.31.b (4)); a pending 100-coin life is granted (§2.38.f); then the hero build and the spawn pass `0x4123A0` (§2.31.b), which spawns every flag-`0x4000` placement of the **new** plane: the `Start` (init `0x42A820` → walk-in branch), `Music`, `Parallax`, and in plane 2 a `Water`. There is **no check against the section's sub-level count**; a plane without an `Exit` ends on its `Finish`. | `0x40F670`–`0x40FB5D`; `0x40EB10`–`0x40ED9F` |
| walk-in tick 1 = `F + 94` | first tick of the new level. The fade-in counter `0x52C5F4` was set to +64 by the `Start`'s init (only if 0, `0x42AA68`–`0x42AA72`); its evaluations are 64, 63 … 1 from this tick; at the 5th (counter 60) `0x59F1DC` := 1 and the music volume is re-asserted (§2.20.d). | `0x42AA68`; `0x40F5AA`–`0x40F5F9` |

**Transition length [derived]:** the level is on screen for 30 ticks after the firing, dissolves out over 64, and the new level dissolves in over 64: `F` → `F + 93` is 94 ticks of old level, the first tick of the new level is `F + 94`, its dissolve ends at `F + 157`. For `L1` that is 94 ticks ≈ 1.57 s out, 64 ticks ≈ 1.07 s in. The pause key is ignored while the counter is non-zero (§2.34.e).

**The hero during the 94 ticks [V + derived].** From rest the Right branch gives vx = 0.125·k up to 3.0 (flat row 1, §2.17.d; the row is chosen from `0x52C574`, the kind of the last ground probe, which the skipped probe no longer updates — for the `Exit`'s own floor this is the kind the hero last stood on [H]). Arithmetic [derived]: x gained in the first 30 ticks 55.5 px, in all 94 ticks **247.5 px** (37.5 px over the first 24 ticks, then 3.0 px/tick). A hero already faster than the row's maximum decays toward it (`0x410493`, over-speed rate). The hero leaves the plane: its x passes the plane width (§2.10.b: the trigger zone is the last 50 px) and the camera is not read here (Q91 (a)). The hero clip while running is the selector's usual `WALK` row for vx ≠ 0 [H].

#### §2.38.c The next sub-level's entry: the walk-in (`0x42A95F`–`0x42AAB8`) [V writes; arithmetic derived]

Branch taken when the init (`0x42A820`) runs with placement bit `0x4000` set (the `Start` role) and `0x49C4B0` ≠ 0. Section 0's planes 1 and 2 each have exactly one `Start` with flags `0x4000` (0.1 at (98, 221), 0.2 at (53, 141) [M]; 0.0's is (89, 407), §2.20). **The trapdoor sequence of §2.20 does not run again: no hold, no puff, no star bursts, no `0x2F`/`0x45`, no vy +4.0 drop** — those belong to the fresh branch `0x42ABA0`–`0x42ACDF` (`0x46AB44` < 0, `0x49C4B0` = 0), which an `Exit` makes impossible to take only through the flag: `0x40EC40(0)` has just set `0x46AB44` := −1 (the fresh branch's other condition), but `0x49C4B0` ≠ 0 is tested first (`0x42A95F`), so the walk-in branch wins and stores the respawn point itself (first row below), exactly as the fresh branch does at `0x42ABAB`/`0x42ABC1`.

| Write | Value | VA |
|---|---|---|
| respawn point x / y `0x46AB44` / `0x46AB48` | the `Start`'s x / the floor probe `0x413B90(plane, x, y, 100)` (the 4th argument is a **row count**: up to 100 cell rows downward, `0x4E20` = 20000 if none, `0x413BD4`–`0x413C59`) | `0x42A977`, `0x42A98D` |
| hero x, integer `0x59F23C` and word `0x59F246` | **−100** (`0xFFFFFF9C`) | `0x42AA04`–`0x42AA15` |
| hero y `0x59F240`, word `0x59F24A`, floor `0x52C558` | the floor probe result (the feet **on** the floor, not 40 px above as the fresh entry) | `0x42A9D6`–`0x42A9E9` |
| hero top clip `+0x7E` (`0x59F27E`) | `0xB1E0` (off) | `0x42A9F6` |
| hero state `0x49C4C4` | **untouched = 0** from the build (not `0x53`): standing, not frozen, the moving jump kind (§2.10.c) | build `0x40F9A7` |
| `Start` flags `+0x58` | `\|= 0x4` (the trapdoor is not drawn) and **node `+0x14` bit 0 set** (`or [placement+0x14], 1`, `0x42AA81`) — so a later respawn in this level also hides it (§2.20.e, tested at `0x42AB57`) | `0x42AA1A`–`0x42AA20`, `0x42AA7C`–`0x42AA81` |
| clip, timers | clip `ZWEI` (`0x42AA0F`), `+0x80` := −200, `+0xA8` := 1 (walk-in pending), `+0x88` := 0, **`+0x90` := 10**, `+0x84` := the `Start`'s y | `0x42AA28`, `0x42AA88`–`0x42AA9F` |
| camera `plane+4` / `+8` | `0x46AB44` − 160 / `0x46AB48` − 160 (`0x464420` = 160). For 0.1: left = −62; for 0.2: left = −107 (the view starts left of the plane; the camera rule of §2.11.f is not re-read here, Q91 (a)) | `0x42AA35`–`0x42AA5B` |
| `0x59F1DC`, `0x52C5F4` | 0; +64 if it was 0 | `0x42AA5E`–`0x42AA72` |
| **`0x59F174`, `0x52C52C`** | **1** (input locked, hurt ignored) | `0x42AAAA`, `0x42AAB1` |
| `0x52C5C4`, `0x46AB7C`, `0x59E918` | the plane's top-clip word, the plane pointer (§2.20.b, same as the fresh path) | `0x42A992`–`0x42A9FF` |

**Per tick, entity phase (`0x42ADAD`–`0x42ADD9`)** while `+0xA8` ≠ 0 and `0x49C4B0` ≠ 0: if the respawn x `0x46AB44` ≤ the hero's integer x `0x59F23C` (`cmp`/`jg` at `0x42ADC3`–`0x42ADCB`), then `0x49C4B0` := 0, `0x59F174` := 0, `+0xA8` := 0. Nothing zeroes the hero's speed: from the next hero update the keys are still locked (`0x40EE50` computed the lock at the start of the tick) but no Right branch is forced, so the hero **decays by 0.09375 px/tick² from 3.0 to 0 over 32 ticks and skids about 46.5 px past the point where he reached the `Start`'s x** [V by reading, derived numbers]. Control returns on the tick after the clear (the lock is re-derived at the start of every tick, `0x40EEAA`–`0x40EEC2`).

**Known answers** (flat row, vx 0.125 per tick up to 3.0, x as 16.16, integer x = floor; `kat.py`): walk-in tick `k` = 1 is the first tick after the rebuild.

| `Start` x | first walk-in tick with hero int x ≥ `Start` x | hero x at that tick | flags cleared in tick | first tick with live input | hero rest x after the skid |
|---:|---:|---:|---:|---:|---:|
| 98 (0.1 [M]) | 78 | 99.5 | 79 | 80 | 146.0 (32 skid ticks) |
| 53 (0.2 [M]) | 63 | 54.5 | 64 | 65 | 101.0 |
| 100 (synthetic) | 79 | 102.5 | 80 | 81 | 149.0 |

The floor kinds under both `Start`s are flat (kind 0) and the floor y under them is 320 (0.1) and 240 (0.2) in the repository's collision model [M, `measure2.py`]; the walk-in's maximum is therefore the flat row's +3.0 [M + V]. The kind used during the walk-in is the last probe's, which is the `Start`'s own probe at `0x42A985` (it runs in the rebuild tick, after the build's placeholder probe at x = 160, which gives kind 1 on planes 0 and 2 [M]) [V order].

**Sound, banner, HUD during the walk-in [V].** At walk-in tick 10 the lock window `+0x90` reaches 0: sound `0x1A` (`LETSGO`) and banner `0x427940(1)` (`0x42B0E6`–`0x42B12F`; `+0x80` = −200 holds). The banner entity (clip `ZWEI` of `Inserts`, lifetime 120, §2.20.d) is drawn by `0x427DD0`, which **skips the draw while `0x59F174` is set** (`0x427DE4`): with the clear in tick 64 (0.2) or 79 (0.1) the banner is visible from that tick until its lifetime ends at about walk-in tick 130 — roughly **67 ticks (0.2)** and **52 ticks (0.1)** [derived; whether the banner's first own update runs in its creation tick is [H], ±1]. A walk-in longer than 130 ticks would show none (this corrects §2.20.e's "longer than 120"). The HUD is a new entity of the new level, created by the `Start` init (`0x42A2F0`, unless the demo flag is set, `0x42A859`–`0x42A862`), reading the carried counters (§2.38.f); it is the same object as at level 0.0.

#### §2.38.d What this settles in §2.20 and §2.10

- **Update order [V]:** entity phase (including the `Start`'s lock writes `0x52C52C` := 1, `0x42B257`) → hero update → `0x40F530`. The `Start` detects the landing in the entity phase of the tick **after** the hero update that cleared the airborne bit, sets `+0x80` := −200 first (`0x42B1ED`–`0x42B247`, step 3 of §2.20.c) and only then evaluates the hold (step 4: `+0x80` > −200 is false), so the lock is not set that tick and **the first free input is in the hero update of that very tick = the tick after the hero's landing update** — the choice FL30 made as [H] ("control begins on the tick after the landing tick") is the original's.
- **`0x49C4B0` is read in three places of the hero update** (`0x4103EE` forces Right, `0x410C31` skips the ground probe, `0x41139F` skips the left clamp) and at `0x42ADB5`; `0x40F70F` reads it in the rebuild. It is **set by the `Exit` and cleared only by the walk-in**; a level that is left by a death never sets it.

#### §2.38.e The `Finish` lift of 0.2 (`0x42A7B0` → init `0x42A820`, update `0x42AD80`) [V unless marked]

`Finish` and `Start` are one object (§2.10.b); the 3,776-byte span of the census (`0x42A7B0` up to the next routine at `0x42B670` [derived]) is the handler stub `0x42A7B0`–`0x42A7D1`, the shared init `0x42A820`, the update `0x42AD80`, the sparkle child `0x42ACF0`, the bob helper `0x42A7E0` and the puff/star routine `0x42B2D0`. Plane 2 of `MEDIEVAL`: `Finish` at **(5077, 458)**, placement flags `0x0000` (bit `0x4000` clear = lift role) [M]; no `Exit` in plane 2 [M]; plane width 5152 px [M]. The floor under it is at y = 560 (flat) and no cell of its column is solid [M, repository model; the original's ceiling code is unread, Q91 (d)].

**Init, lift role** (`0x42A871`–`0x42A95E`): the record is `MAIN`'s `Trapdoor` (the same record as the `Start`, `0x42A780`/`0x42A7B0`), clip `ZWEI` with a random pose phase (`rand() & 0xFF` mod `+0x64`, `<< 8`), `+0x84` := y, **`+0x80` := −200**, `+0x94` := 1 (lift active), `+0x90` := −1, `+0x9C`, `+0xA0`, `+0xA4` := 0, `+0x62` := 0 (the despawn class: the lift role replaces the common 3 that the entry point keeps, §2.20.c; what class 0 does is §2.13.f's window despawn [H]). With **lives = 0** the init instead builds the continue screen's `YES`/`NO` text and `+0x80` := −201 (`0x42A8EC`–`0x42A950`); in play lives ≥ 1 (the third death takes lives to 0 and the level is left, §2.10.d), so a real `Finish` always keeps −200 [V + derived].

**Per tick (entity phase), lift role** (`0x42ADF2`–`0x42B0DC`, then the bob/clip steps of §2.20.c 5 which also run):

1. **Sparkle column.** `+0x98` counts up each tick; when `+0x98 & 3` = 0 a `Trapdoor` child is spawned (`0x4129B0`): clip `STE1`…`STE4` chosen by `rand() & 3`, x = lift x + (`rand` & 0x7F) − 0x40 (−64…+63), y = lift y + (`rand` & 0x1F) + 0x40 (+64…+95), upward speed `+0x50` = −0x4000 − ((`rand` & 0x1F) << 10) (−0.25…−0.72 px/tick), depth index 1; its update `0x42ACF0` homes its x to the lift's (vx = Δx · 2048 in 16.16, i.e. Δx/32 per tick), adds −1/16 px/tick² to vy, and removes it when its y rises above the lift's `+0x84` (the lift y − 16) or the parent is gone [V reading; the visual is the engine's "sparkle" family and is cosmetic, [H] for exact depth].
2. **Bonus look.** With the bonus flag `0x59C718` set (50 freed lemmings, §2.38.f) and the hero within 100 px in x of the lift, on its plane, `0x52C568` = 0 and lift y < hero y < lift y + 120, a one-time change: `0x42B2D0(this, 4)` (the puff and four star bursts, sound `0x2F`), the record becomes `MAIN`'s `Bonus` (`0x4669D8`), clip `TRAP`, `+0xA0` := 1 (`0x42AEC9`–`0x42AF59`). Cosmetic; it does not change the launch rule.
3. **Launch** (`0x42AFF2`–`0x42B09A`), while `+0x9C` = 0: hero on the lift's plane, `0x52C568` = 0, **|hero x − lift x| < 32** (`cmp 0x20`), **lift y < hero y < lift y + 120** (`0x78`; `+0x40` is the *bobbing* y, lift y − 4 … lift y − 1, §2.20.c 5), hero **not airborne** (state `0x1` clear), the lock `0x52C52C` = 0, and **Up held** (`0x464434` & `0x1000`, the held word, not an edge). Then `+0x9C` := 1, `0x52C52C` := 1, **`0x59F174` := 1**, hero state `|= 0x43` (airborne, straight kind, `0x40`), **vy := −4.0** (`0xFFFC0000`) — **no sound** is requested here.
4. **Rise** (`0x42AF5C`–`0x42AFE8`), every tick while `+0x9C` ≠ 0 (from the tick after the launch): hero top clip `+0x7E` := lift y − 8 (the blit cuts the hero's rows above that line: he is swallowed by the trapdoor, §2.20.b); **vy −= 0x7000** (0.4375) on top of the hero update's own gravity (+0.375, state airborne, no jump lockout `0x59E764`, the keys are locked so no glide: `0x410B5A`–`0x410B7F`), a net **−0.0625 px/tick²**; **vx := (lift x − hero x) · 2048** (16.16, Δx/32 px per tick: the hero is pulled onto the lift's x); lock `0x52C52C` := 1.
5. **Banner.** When `lift y − 50` > hero y (`0x42AFAF`–`0x42AFB4`: the feet are **more than 50 px above the lift's y**), once (`+0xA4` := 1) and only if `+0x80` = −200: **`0x427940(4)`** (`0x42AFE3`). The hero keeps rising for the rest of the section (his rows are cut above the lift line, so he is not drawn).

**Banner kind 4** (`0x427AFE`–`0x427B6A`, clip `FUNF` of `Inserts`, update `0x427C50`, draw **`0x427E10`**): anchor x = 160, y = view height / 2 = **120** (`0x427B2F`–`0x427B39`; kind 1's y is `/3` = 80), lifetime `+0x88` = **120**, `+0xCC` := 1 ("end the level when the lifetime ends"); `0x59E75C` := 1 (fade flag), **`0x59E958` := 1 (map flag)**, **`0x52C59C` := 1** (level ended); **the story section `0x4645C8` += 1 if the loaded section's world index is ≤ 4** (`0x427B3C`–`0x427B62`; section 0 is `MEDIEVAL` = 0, so 0 → **1**); `push 1` → `0x40D860(1)` = the `LEVELEND` jingle (§2.34.f) at `0x427B68`/`0x427BFB`. The draw `0x427E10` tests only the pause flag `0x52C5F8`, not `0x59F174`, so **the banner is drawn while the hero is locked** (unlike kind 1). Kind 4 does **not** set `0x59F174` (the lift already did) and does **not** touch `0x4645C4` (the next section to load) — the `MAP` handler hands `0x4645C8` to the selector (§2.10.a (4)).

**What happens after the banner [V].** At lifetime 0 the update `0x427C50` sets `0x52C5F4` := −64 (`0x427C74`–`0x427C7D`, only if 0); 64 evaluations later `0x40F530` calls `0x405990` and, because `0x52C59C` is set, **does not** call `0x40F670`. The main loop (`0x404AC4`–`0x404AD6`) sees `0x52C59C` ≠ 0 and `0x59F1DC` = 0 and calls **the selector `0x417BD0`**, which stops the CD (`0x417CFD`), clears `0x52C59C`, and — first match wins (§2.10.a (2)) — loads the **`BONUS` section 21 if the bonus flag `0x59C718` is set** (sub-level from `0x59F178`; the flag is cleared; the map flag stays set, so the bonus level's end returns to `MAP`), otherwise **`MAP` (section 22, sub-level 0)**; the `MAP` handler then writes sub-level 0 and section := `0x4645C8` = 1 (`0x424234`–`0x42424A`) and the selector loads section 1. **Time from the banner to the selector call [derived]:** 120 + 64 = **184 ticks** (± 2: whether the banner's first update runs in its creation tick is [H]); from the launch to the banner: **33–35 ticks** for a hero standing on the floor 102 px below the lift (y 560 under 458) — Σ of the per-tick vy −3.625, −3.6875, … (launch tick: −4.0 + 0.375; each later tick −0.0625 more) reaches 152 px [derived; the placement of the hero's vertical integration relative to the entity phase, `0x40EF1F` vs `0x410BED`, is not traced, Q91 (g)].

**The instruction the milestone replaces.** The engine does not build `MAP`/`BONUS`. The stand-in replaces **the selector call at `0x404AD6` (`call 0x417BD0`)**, i.e. everything after the 64-tick dissolve that follows the banner; the story-section increment (`0x427B62`) is not needed (no `MAP` reads it). The original's selector also stops the CD at that point (§2.38.g) and would load `BONUS` first when the bonus flag is set — that branch is **not** modelled by the stand-in (say so in the PR that builds it).

#### §2.38.f What carries across, per variable [V by write-site scan, `0x40F670`–`0x40FB5D`, `0x40EB10`–`0x40EDBF` and every writer found]

Columns: **Exit** = the sub-level advance (`0x40F670` with `0x49C4B0`); **Death** = a lost life's rebuild (§2.31); **Continue** = a spent credit (§2.10.d, `0x42B0A4`–`0x42B0CE`, same sub-level restart); **Game over / new game** = `0x40EDC0` (§2.10.a (1)). "—" = untouched.

| State | VA | Exit | Death | Continue | New game |
|---|---|---|---|---|---|
| lives | `0x52C56C` | — (+1 below) | −1 at the burst `0x4102FB` | := 3 (`0x42B0C3`) | := 3 |
| credits | `0x59F160` | — | — | −1 (`0x42B0CE`) | := 3 |
| **coin counter** | `0x498F2C` | **— (0…99)** | — | — | := 0 |
| **100-coin rule** | counter == 100 → counter := 0, `0x59E770` := 1 (`0x42C814`–`0x42C827`), a flying `Items` icon; it grants lives + 1 (if < 30) and clears the flag when it reaches x > 295 (`0x42CAA0`–`0x42CAD6`); **if the level is rebuilt first, `0x40F75D`–`0x40F784` grants it (lives > 0 and < 30) and clears the flag in every case** | **carried by the flag**: granted at the rebuild if pending | same | := 0 (password `0x417A88`) | := 0 |
| lemming (freed) counter | `0x52C5A8` | **—** (the HUD stores the value mod 100 back at its draw, `0x42A3CB`) | — | — | := 0 |
| bonus flag | `0x59C718` | **—** (set at 50 freed: counter := 0, flag := 1, `0x42CD28`–`0x42CD37`); read by the `Finish` lift look and the selector | — | **:= 0** (`0x4245C0`) | := 0 |
| worn helmet | `0x52C570` | — | := 0 at the burst (`0x4102DE`); a **pit** death with the helmet worn throws it (`0x42E850`, §2.10.d) | **:= 0** (`0x4245BB`) | := 0 |
| helmet in flight | `0x59E944` | **returns to the head at the rebuild if none is worn** (`0x40F741`–`0x40F753`) | same | — | (build := 0, `0x40FA07`) |
| spare helmet | `0x59F1E4` | — | — | **:= 0** (`0x4245B6`) | := 0 |
| **weapon selection** | `0x52C58C` | **—** | — | — | **:= 1** (`0x40EDE3`); written elsewhere only by the wheel (`0x430DC8`–`0x430DF9`), the password (`0x417A74` := 1) and the attract-demo overlay (`0x41C9A0`) |
| **six weapon counts** | `0x49C4C0`, `0x59F1E0`, `0x59F320`, `0x46ABB8`, `0x4777D4`, `0x52C544` | **—** | — | — | **:= 0** (`0x40EDC7`–`0x40EE00`); decremented only by use (`0x59F1E0` at `0x411A22`/`0x411BA5`, the glide) |
| bonus-level counter | `0x59F178` | — | — | — | := 0 |
| HUD lemming flash | `0x52C700` | — (set to 60 at a kill, `0x42CD3C`) | — | — | — |
| story section | `0x4645C8` | — (re-stored with the same value, `0x40EBEF`) | — | — | := 0 |
| sub-level | `0x4645BC` | **+ 1** (`0x40F720`) | — | — (restart: `0x59C748` skips the advance) | := 0 |
| respawn point | `0x46AB44`/`0x46AB48` | **:= −1 by `0x40EC40(0)` (`0x40EC7A`), then := the new `Start`'s x and floor (§2.38.c)** | kept | := −1 (`0x40EC40(0)`) | — |
| `Revive` touched bits, one-time-pot bits (`[node+0x14]`) | | **zeroed** (`0x40ED8B`); the planes are reloaded anyway | kept (§2.31.d) | zeroed | — |
| `Start` node bit 0 (hidden trapdoor) | | set by the walk-in (`0x42AA81`) | kept | zeroed | — |
| every placement-derived object, its children, coins in flight, lids, projectiles, freed lemmings, confetti | | re-created from the **new** plane | re-created from the same plane (§2.31) | same plane | — |
| looped sounds `0x4645CC`/`0x4645D0` | | stopped | stopped | stopped | — |
| hero state, vx, vy, clip, timers, `0x52C564` (tick counter), `0x59F174`, `0x59E75C`, `0x59F170`, `0x52C594` (duck), mute `0x498F6C`, camera | | rebuilt (`0x40F856`–`0x40FB5D`) | rebuilt | rebuilt | — |

**One-time pots** (§2.31.c): the gate is "bit 0 of the placement flags **and** the node's persistent bit set **and** the item already held". At an `Exit` the node bits are zeroed and the planes are rebuilt, so **every pot of the new sub-level is created normally even if the hero holds the item**. In section 0 the question is moot: no `Pots` placement of planes 0–2 has flag bit 0 (flags `0x2000`, `0x2100`, `0x0000` only [M, `measure.py`]; §2.31.e measured the one-time pots in planes 5–7 only).

**The weapon carry-over rule for S0-16/S0-19 [V]:** selection and the six counts are **hero-global**; no level load, `Exit`, death, rebuild, the continue screen or the `Finish` writes them. They are reset together **only** by a new game / game over (`0x40EDC0`). A weapon picked up in 0.2 therefore persists across a death in 0.2; one picked up in 0.1 would be in hand in 0.2 (section 0 has no weapon pot before 0.2, §3.1 of the milestone). Pickup details are §2.44's.

**Engine mapping (S0-02) [H as a mapping, V as a rule].** `GameState` fields that cross an `Exit`: `lives`, `coins`, `freed_lemmings`, `bonus_flag`, `helmet`, `helmet_flying` (→ `helmet` if none worn), `spare_helmet`, `weapon_select`, `weapon_counts`, the pending 100-coin life (not modelled today, §2.31.f), the credits (not modelled). Fields that are rebuilt: everything else, including `touched_revive`/`touched_revives` (none carries), the respawn point (= the new `Start`'s), `death_timer`, `hurt_timer`, `tick_count` (§2.31.c: the 16-tick rules restart), the entry state (the walk-in, §2.38.c).

#### §2.38.g Music at the transitions of section 0 [V unless marked]

Cues from §2.34.c: 0.0 → `p1` 1 (disc track 2, `MEDI1`, `Music` flags `0x4001` = fade-on-exit), 0.1 → `p1` 3 (track 4, `MEDI3`, flags `0x4000`), 0.2 → `p1` 3 (track 4, flags `0x4000`) [M, `measure.py`].

| Transition | Fade flag `0x59E75C` | Jingle | CD command at the rebuild | Volume |
|---|---|---|---|---|
| **0.0 → 0.1** (`Exit`) | **1**: the `Exit` copied `0x59F170` (set by 0.0's `Music`, `0x423A76`–`0x423A86`) | none | `0x40E0B0(3)`: not the playing cue (1) → **`play cdaudio from 4 to 5 notify`**, supersedes the old track at once, no stop | fade during the 64-tick transition (below); the new `play` re-asserts **`CD-Volume`·255/100 immediately** (`0x40E06B`–`0x40E08B`), and again at fade-in counter 60 |
| **0.1 → 0.2** (`Exit`) | 0: 0.1's `Music` flags `0x4000`, so `0x59F170` = 0 | none | `0x40E0B0(3)`: **equals the playing cue → returns at `0x40E018`–`0x40E021`: no command, no restart, no volume write** | unchanged (full) the whole time; counter 60 re-asserts it |
| **0.2 `Finish`** | the banner sets `0x59E75C` := 1 but the jingle ran, so the exit fade is **not** used (`0x40F60F`–`0x40F611`: only when `0x52C594` = 0) | **`LEVELEND`** at the banner (`0x427B68`); `0x52C594` := 32 | **none**: the selector (`0x417CFD`) **stops** the CD (`stop cdaudio`, `0x52C518` := −1) when it runs, 184 ticks after the banner; then `MAP`'s cue (18) | duck over 32 ticks from the banner tick (below), then 0 until the stop |
| a death in any of them | untouched (set only when the last life goes) | none | the repeated request is a no-op (§2.34.e) | unchanged |

- **The `Exit` fade [V + arithmetic].** `0x40F530` evaluates `CD-Volume · counter · 4 / (−100)` (integer) for counter −64 … −1 and passes it to `0x438460`, whose argument is **a byte** (`mov al, [esp+0x10]`, `0x438470`). At `CD-Volume` 100 the first evaluation (counter −64, in the tick the `Exit`'s update sets it) is **256 → byte 0 → volume 0 for one tick** (a 16-bit wrap that also corrects §2.34.f's "252/255 at the first tick": 252 is the *second* evaluation); then 252, 248, … 128 at −32, … 4 at −1. For `CD-Volume` ≤ 99 no value exceeds 255: at 75 → 192, 189, 186 …; 50 → 128, 126, …; 25 → 64, 63, …. The control value is `trunc(65535·log2(1 + v/255))` (§2.34.a).
- **The `LEVELEND` duck [V].** The counter 32 runs down by 1 per tick: the volume bytes at `CD-Volume` 100 are 248, 240, … 8, 0 (`V·n·8/100`, n = 31 … 0; 32 evaluations), after which the counter is −1 and nothing changes the volume (the CD keeps "playing" at volume 0, looping on `MM_MCINOTIFY`, until the selector's stop). The `LEVELEND` WAV itself plays on the effects channel (§2.34.f).
- **When the next cue starts.** At the rebuild of the new sub-level — inside `0x40F670`'s spawn pass, in tick `F + 93` — and the new track is audible from that tick; the fade-in dissolve of the picture starts one tick later. The cue **always** starts at the full `CD-Volume`: a † cue's fade does not carry over, because the `play` writes the volume (the same-cue path does not; §2.34.b measured that no † sub-level is followed by the same cue, so the stale fade volume cannot occur).
- **Ambience.** The `MEDIEV` ambient loops (§2.34.h) are started only by the selector (`0x417DD4`) and start-up; the sub-level advance does not call `0x40DE90` and does not stop them [V by call sites] — they run across 0.0 → 0.1 → 0.2 unchanged. (The two stopped handles of `0x40F670` are the hero's looped effects, not ambience, §2.38.b.)

#### §2.38.h Builder list (S0-02 for the `Exit` path and carry-over; S0-10 for the `Finish` lift, per roadmap 53 §9)

The task of this card asked for one list "for S0-02"; the chain table of roadmap 53 gives the `Finish` lift to S0-10 (with `Water` and the section end), so items 10–14 are S0-10's and are written here so no number is invented later. Sizes are [H]: items 1–9 S, items 10–14 S–M.

1. **Level sequence.** A `play` session holds `(section, sublevel)`; `Exit` on sub-level `n` of section 0 advances to `n + 1` through `cdinfo`'s plane table (0.0 = plane 0, 0.1 = plane 1, 0.2 = plane 2, §2.34.c, §2.38.c). No bound check on the sub-level count (`0x40F718`); a plane without `Exit` ends on a `Finish`.
2. **Exit run.** After the `Exit` fires at tick `F`: set `exit_reached`, lock the keys, ignore hurts (`0x412E4C`), force the Right branch of the horizontal update (vx += 0.125, clamp at the row's right maximum), skip the ground probe and the left clamp, `+0x84` = 30 → start the −64 transition at `F + 30`, rebuild at the end of tick `F + 93`. The hero is not drawn differently. (`GameState.complete` stays the engine's flag for "level over".)
3. **Transition.** One counter with the §2.20.d dissolve (uniform brightness is the existing [H] choice): −64 … −1 out, +64 … 1 in; the pause key is ignored while it is non-zero; input stays locked.
4. **Rebuild.** `GameState` for the next plane through the existing `rebuild_level()` path **plus** the reset of §2.38.f's "rebuilt" rows; carry the "carries" rows; zero the `Revive`/node bits; stop the looped effects (`LOOP_HELMET`, the glide loop); `tick_count` restarts; grant a pending 100-coin life ([H] model: the engine adds the life at the 100th coin today, `_add_coins`, so nothing is pending and nothing is lost).
5. **Walk-in.** Hero at x = −100, y = the floor probe under the `Start` (row count 100), state 0, not frozen, keys locked, hurts ignored, `Start`'s trapdoor hidden, respawn point := (`Start` x, floor), camera left/top = respawn x − 160 / floor − 160; per tick the horizontal update takes the forced Right branch until the hero's integer x ≥ `Start` x, then the lock and the flag clear **in the next tick's entity phase** and the hero skids (no key). Banner kind 1 and sound `0x1A` at walk-in tick 10; banner not drawn while the lock is set. The trapdoor drop **is not run**.
6. **Respawn inside 0.1/0.2** uses the existing respawn (§2.20.e) with the trapdoor hidden (node bit 0): hero standing at (`Start` x, floor) with 60 locked ticks, banner at the end of the lock.
7. **Music.** At the rebuild call `request(cue of the new plane)`; the fade-on-exit flag from the `Music` placement's bit 0; the exit fade of §2.38.g from the tick the −64 starts; **no jingle at an `Exit`** (remove the `_collect_and_exit` request of `SND_JINGLE_LEVELEND`, which `docs/music.md` and §2.21's table described as correct); same-cue no-op; new cue at full volume.
8. **HUD and counters.** The HUD reads the carried counters; the mod-100 store-back of the lemming counter is a no-op below 100 and is not modelled.
9. **CLI/stand-in.** After 0.2's `Finish` banner (S0-10): the engine's end-of-section stand-in replaces `0x404AD6`; 0.0 and 0.1 never reach it.
10. **Finish lift (S0-10).** Object from the `Finish` placement (flag bit `0x4000` clear): lift state, the sparkle column (cosmetic), the launch rule (§2.38.e 3), the rise (4), the banner rule (5), banner kind 4 (anchor (view_w / 2, 120) — **use `state.view_w`, never a literal 320** —, 120 ticks, `LEVELEND` jingle, no `0x59F174` skip in its draw), the story-section increment as a counter in the session state.
11. **After the banner.** Banner end → −64 transition → stand-in; music: duck 32 ticks at the banner, stop at the stand-in.
12. **The bonus look** of the lift (2) and the `BONUS` branch: not built; the stand-in notes "bonus flag set" in its log line only.
13. **Tests (synthetic, no game data).** The known answers of §2.38.i.
14. **Not touched:** the default and `--authentic` look of 0.0 at 320 (the walk-in and the transition are new behaviour; nothing in 0.0's own first entry changes).

**Built by S0-02 (2026-12-14).** The walk-in's floor probe scans 100 cell rows (`WALK_IN_FLOOR_PROBE_ROWS`, `0x42A98D`); the fresh entry keeps its 7-row probe, a pre-existing difference left open (Q91 (i): its 4th argument 100 is likely also a row count; no output change for 0.0 because its floor is within 7 rows). Items 1–8 and 14, in `engine/sequence.py` (`LevelCursor`, `ExitRun`, `forced_run_step`, `begin_walk_in`, `carry_across_exit`, `build_next_state`), `engine/entry.py` (walk-in flag, `apply_exit_fade`), `engine/state.py` (`has_next`, `transition`, `fade_eval`, `hurt_immune`, `ending`), `engine/run.py` (`run_slice(cursor=...)`), `music.py` and `cli.py` (`play`: cursor, start at 0.0 with no level arguments; the End-of-demo dialog only after the last sub-level). The known answers of §2.38.i items 1, 2, 3, 5, 6, 7, 8 are pinned by `tests/unit/test_sequence.py`; a real install reproduces the walk-in table (0.1: Start x 98, reach tick 78, clear 79; 0.2: 53, 63, 64) and the 0.0 → 0.1 → 0.2 chain (`tests/integration/test_sequence_real.py`). Deviations and [H]: the `Exit` fires in the entity phase before the hero update (as the original), the engine's `_collect_and_exit` is skipped when a next sub-level exists; `state.transition` is the counter after the tick's increment (0 at the end of `F + 93`) and `state.fade_eval` the value evaluated that tick (what the picture and the music read); the dissolve is the uniform fade (Q91 (c)); the camera rule is unchanged (Q91 (a)); the hero clip in the forced run is the normal `WALK` pose advance (Q91 (b)); the next level's random streams are a fresh state's (the original's rand is global and never reseeded); the glide loop is never started by the engine, so only `LOOP_HELMET`'s stop is emitted at the swap; the pause key is not wired to the simulation (`P` pauses the music only), so there is nothing to ignore; no bound check beyond "the table has a next sub-level"; a missing floor under the `Start` falls back to `Start y − 40` as the fresh entry does [H].

**Direct start (FIX-Y).** The original has no direct start: a sub-level that is not the first is only ever arrived at. `play`/`slice --section S --sublevel N` with N > 0 therefore enters by the walk-in above (`run_slice(walk_in=...)`, derived from the cursor), not by the trapdoor entry whose 7-row probe misses 0.1's and 0.2's floors and left the respawn point at the mid-air fallback (98, 181) / (53, 101). Measured on a real install (idle hero, a pit death at tick 250, 1200 ticks, `--debug-lives`): before the change 0.1 respawned at (98, 181) and 0.2 at (53, 101), fell to the floor (320 / 240) and survived: **one death, no loop**; the direct start was not the cause of the maintainer's reported hang. `--skip-entry` has no effect on the walk-in (no trapdoor hold to skip).

**Built by S0-10 (Finish lift, part 1; `Water` is not in this card).** Items 10, 11 and 13 and the stand-in of item 9, in `engine/finish.py` (`FinishLift`, `step_finish`, `forced_rise_step`, `step_finish_end`, the two draws), `engine/state.py` (`section_end`, `level_over`, `hurt_immune`, `ending`, the tick hooks), `engine/render.py` (lift, banner kind 4, hero clip), `engine/level.py` (clip `FUNF` of `Inserts` next to `BANNER`), `music.py` (the CD is stopped at `section_end`), `run.py`/`cli.py` (every "the run is over" test is `level_over` = `complete and (not has_next or section_end)`). One lift per `Finish` placement with flag bit `0x4000` clear (0.2: (5077, 458)); a `0x4000` placement is the start role and makes none. Per tick, entity phase, before the hero update: launch (grounded, keys free, |dx| < 32, lift y < feet < lift y + 120, Up held as a level) sets vy −4.0, locks the keys and ignores hurts for the rest of the run; from the next tick vy −= 0.4375 and vx := (lift x − centre x) / 32, and the hero update only adds gravity 0.375 and integrates with no collision (so the launch tick ends at vy −3.625 and each later tick is 0.0625 more negative); the hero's rows above lift y − 8 are cut (same render hook as the trapdoor hold). Banner kind 4 when lift y − 50 > feet (strict), once: `FUNF` at (`state.view_w // 2`, 120), 120 ticks, animated by the elapsed lifetime as kind 1, drawn while locked, `LEVELEND` emitted once (unpositioned). When its lifetime reaches 0 the 64-tick dissolve counter starts (−64 … −1 evaluated in `state.fade_eval`, as the `Exit`'s) and at its end `complete` and `section_end` are set, 184 ticks after the banner tick (banner tick B, `section_end` set at the end of tick B + 183); `advance_due` is never set and the `LevelCursor` never advances, whatever the sub-level table says. Music: the dissolve does not make `GameState.ending` true (no exit fade: the jingle ran; the duck is the only volume change) and the CD is stopped once, when `section_end` is set. The `slice` report has a `finish:` block (placement, launched / banner / section-end ticks, the [H] list). Known answers pinned by `tests/unit/test_finish.py` and `tests/unit/test_finish_draw.py` (synthetic; every pose layer through its own slot); `tests/integration/test_finish_real.py` **teleports** the hero under 0.2's lift (the walk through 0.2 is not scripted: it proves the lift and the ending, not that the level can be finished). **[H] or not built:** the wake window (the lift is active from the level build); the lift clip's pose phase (`ZWEI` pose 0, the original's random phase unread) and its bob (the §2.20.c 5 rule); the horizontal velocity of the launch tick (kept; the original's hero update of that tick is not traced, Q91 (g), ±2 ticks on the banner); whether the banner's first update runs in its creation tick (the model: the tick after, Q91 (f), ±2); the banner animation (unscaled, no wobble, as kind 1); the black fill colour after the dissolve is `[H]` (the fill colour `0x469FB8` was not read, Q91 (c)); it is held until the run is closed; the camera during the rise (the engine's follow rule); the story-section counter (`0x4645C8`, not modelled: no `MAP`). **Not modelled:** the sparkle column (`STE1`…`STE4` children), the bonus look and `BONUS` (the report line may say `bonus flag set`), the `MAP`/selector (§2.38.e: the stand-in replaces `0x404AD6`), the continue-screen text of a lives = 0 init.

#### §2.38.i Known answers a synthetic test can pin [derived from the cited instructions]

1. **Exit run.** Flat floor, hero at rest in the zone, `F` = 0: vx after tick `k` = min(0.125·k, 3.0); x gained in ticks 0 … 29 = 55.5, in ticks 0 … 93 = **247.5**; the −64 is set in tick 30; the rebuild runs at the end of tick 93; the first tick of the new level is 94; a hurt in ticks 0 … 93 has no effect.
2. **Walk-in.** The table of §2.38.c: `Start` x 98 → reach in tick 78 (x = 99.5), flags clear in tick 79, live input from tick 80, hero rests at x = 146.0 after 32 skid ticks; 53 → 63 / 54.5 / 64 / 65 / 101.0; 100 → 79 / 102.5 / 80 / 81 / 149.0. Hero x at tick 1 is −99.875 (integer −100), y = the floor, state 0.
3. **Walk-in banner.** Sound `0x1A` and banner kind 1 in walk-in tick 10; the banner has 120 ticks to live and is hidden while the lock is set: for `Start` x 98 it is drawn from tick 79 to about tick 130.
4. **Transition.** Counter evaluations out: −64 … −1 = 64 ticks; in: 64 … 1; the `0x59F1DC` := 1 on the 5th evaluation; the picture's kept share −c/64 out.
5. **Carry (synthetic state).** Before an `Exit`: lives 2, coins 37, freed 12, bonus flag 0, helmet worn, spare 1, `weapon_select` 1, `weapon_counts` (0, 3, 0, 0, 0, 0), a touched `Revive` → after the rebuild: the same values, **no** touched `Revive`, the respawn point = the new `Start`'s; with 99 coins collected before an `Exit` and the 100th just picked up (pending), after the rebuild lives + 1 and coins 0.
6. **Weapons.** After a death, after an `Exit`, after a continue: `weapon_select` and `weapon_counts` unchanged; after a new game: 1 and (0, 0, 0, 0, 0, 0).
7. **Exit fade.** `CD-Volume` 100: bytes 0, 252, 248 … 128 at counter −32 … 4 at −1 (64 evaluations); `CD-Volume` 50: 128, 126 … 2.
8. **Music requests.** 0.0 → 0.1: one `play from 4 to 5 notify` at the rebuild and no stop; 0.1 → 0.2: no command; no `LEVELEND` at either `Exit`.
9. **Finish.** Zone: |hero x − 5077| < 32 (the lift x of a synthetic lift), lift y < hero y < lift y + 120, Up held, not airborne, keys unlocked → launch: vy = −4.0, state `0x43`, lock; the rise per tick vy −= 0.4375 then +0.375; vx = Δx/32; **banner kind 4 when hero y < lift y − 50: 33–35 ticks after the launch for a hero 102 px below a lift at 458** [derived]; banner anchor y = view height / 2; story section 0 → 1; map flag 1; level-ended flag 1; jingle `LEVELEND`; banner lifetime 120 then −64; selector 184 ticks after the banner (± 2); music duck bytes 248 … 0 over 32 ticks at `CD-Volume` 100.

#### §2.38.j What stays open

Q91: (a) the camera during the exit run and the walk-in (left of the plane, right of its end); (b) the hero clip during the forced run; (c) the colour of the `0x405990` fill and which dissolve-mask value is the key (shared with §2.20.d); (d) the original's ceiling collision above the `Finish`; (e) the bonus look and `BONUS`'s own flow (not built); (f) whether the banner's first own update runs in its creation tick; (g) the exact tick of the hero's vertical integration relative to the entity phase (`0x40EF1F` vs `0x410BED`), which moves the rise by about ±2 ticks; (h) a recording of one `Exit` (L1 is the only level that can be played today; 0.1 once S0-02 lands) would confirm the 94-tick run, the dissolve and the skid. See [`research/05-open-questions.md`](research/05-open-questions.md) Q91.


### 2.39 The `Mega platform` and the hero ⇄ object foundation: standing on, being carried by, walking and jumping off (2026-12-15, S0-04)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md), card S0-04; the C5 foundation of [`roadmap/50`](roadmap/50-first-world-estimate.md) §5.1–5.2) by a read-only `objdump` pass over `LOMAX.EXE` (listing written outside the repository; line reader over `0x429A90`–`0x429F54` (the handler), `0x413430`–`0x413934` (the shared tests), `0x40EE50`–`0x40F03F` (the object pass), `0x410C40`–`0x4111A0` (the hero's floor choice), `0x4145D0`–`0x414699`, `0x4126A0`–`0x4127F4`, `0x412B50`–`0x412C47`, `0x41524C`–`0x4152D6`). Grades as in §2.9.a: **[V]** an instruction carries it, **[M]** measured by running something, **[H]** a guess, **[derived]** arithmetic on graded numbers. **New here: [M] also covers the original instructions *executed by an x86 emulator*** (Unicorn; the EXE mapped from the user's install; the only glue is a synthetic hero, placement and clip box): the handler's init `0x429A90`, update `0x429BB0` and the two shared routines `0x4134D0` / `0x413510` ran as they are. The emulator is not the game: nothing below was observed in a running `LOMAX.EXE` or in `play` (§2.39.k).

**Reproduce** (scratch scripts outside the repository, kept in `artifacts/s0-04/`, not committed; they read the EXE only at run time):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/s004/dis.txt
python3 -I r.py 429a90 429f54                     # address-range reader over dis.txt (add | grep call for the call list)
python3 -I callers.py 413510 4136b0 4134d0 4131c0 4145d0   # call sites -> enclosing function (int3-padded starts)
python3 -I owners.py 429bc8 41e928 …              # owning handler by the table ranges (names 0x464650, handlers 0x4647B8)
env PYTHONPATH=src python3 meas3.py ; python3 meas5.py ; python3 meas6.py   # NMY records, clip words, placements, sprite sizes
python3 -I tab.py                                 # the table at 0x4639C0 (file offset 0x623C0): shape, symmetry, deviation
python3 -I sim.py ; python3 -I sim3.py            # the port of 0x429BB0 and the known answers of §2.39.h
python3 -I emu_run.py ; python3 -I emu_claim.py   # the real code under Unicorn: 20 scenarios vs the port; 29 claim cases
```

#### §2.39.a Verdict

1. **The hero stands on an object through one shared routine, `0x413510`, not through the Mega platform.** 14 handlers call it directly and 5 more only through the wrapper `0x4134D0` (§2.39.b). It is a **top-only, one-way surface test**: it never blocks the hero from the side, from below or on the head. The Mega handler's only calls are `0x416140` (set clip), `0x413510`, `0x4134D0` and `0x40C270` (draw) [V by a scan of `0x429A90`–`0x429F54`], so **a Mega platform neither pushes the hero nor bumps his head**: he passes through it from below and from the sides.
2. **The foundation is separable.** §2.39.b–§2.39.f contain no Mega-specific fact. The Mega platform (§2.39.g–§2.39.h) only supplies an `x`, a `y`, a clip box and a per-tick velocity to it. Later platform families reuse §2.39.b–§2.39.f as they are.
3. **What the hero inherits is position, not velocity.** While the platform is the hero's *rider platform* (`0x59C744`) the hero's `x` is moved by the platform's own `dx` each tick **before the hero's tick**; his `y` follows through the ordinary ground-follow (snap to the surface within 18 px). There is **no velocity inheritance** on a jump or a walk-off: the only read of an object's velocity in the hero's own tick is the slope term at `0x410CAF` (§2.39.e); `0x4131C0` (not used by the Mega platform) does copy a pushed object's speed into the hero's `vx` (`0x413447`–`0x413470`).
4. **The `Mega platform`** is one entity type with two movement modes chosen by placement flag `0x4`: a *path* mode (a sine-table offset on `x` and/or `y`; started by the hero's touch, or free-running) and a *sink* mode (moves down at `p3 · 655 / 65536` px per tick while ridden, optionally back up when released). Clip `MAIN` (one pose, static). A second clip `PART` is a column piece drawn below it every `p4` px.
5. **Corrections** (§2.39.i): `0x4145D0` is an *entity-wall* test of the enemies' look-ahead against `Pile`/`Wall`, not an entity-platform test (§2.36.e / Q87 b); the ground-follow tolerance is **18 px in ordinary play** (§2.9.b had the branch `[H]`); the platform-versus-tile floor choice has an exact rule.
6. **Builder list** (§2.39.j): one card, S0-05.

#### §2.39.b The shared hero ⇄ object routines [V]

Entity fields used: `+0x3C`/`+0x40` integer x/y, `+0x44`/`+0x48` the 16.16 x/y (fraction low word, integer high word at `+0x46`/`+0x4A`), `+0x4C`/`+0x50` vx/vy (16.16), `+0x5E` plane, `+0x08` the current clip, whose **box** is the four `s16` at clip `+0x10` (left, top, right, bottom, relative to the entity origin; the four on-disk words after the clip's rate word, copied to clip `+0x10`…`+0x16` by `0x41528D`–`0x4152AE`; §2.6.2 / §2.13.e). The spawn pass leaves `+0x44`, `+0x48`, `+0x4C`, `+0x50` = 0 and `+0x46`/`+0x4A` = x/y (`0x41279B`–`0x4127B1`).

| Routine | Role | Callers (handler by the table ranges; four-letter name-table prefix, index) |
|---|---|---|
| **`0x413510(entity, cb)`** | **top surface**: the claim of §2.39.d (one-way, carries x) | `Frag` 19, `Supe` 27, `Coff` 33, `Tonn` 50 (2 sites), `Mone` 57, `Viss` 58, `Sees` 60, `Loos` 62, **`Mega` 64**, `Trir` 65, `Jump` 68, `Mast` 71, `Boot` 80, `Kipp` 82 (2 sites) |
| `0x4134D0(entity, cb, x, y)` | move-to-target wrapper: `vx := (x − entity.x) << 16`, `vy := (y − entity.y) << 16`, then `0x413510` (`0x4134D0`–`0x413504`) | `Rota` 21, `Skyl` 36, `Whal` 43, `Flow` 45, `Swin` 46, **`Mega` 64** |
| `0x4136B0(entity, cb)` | a second top-surface test with a **box and a side/under branch** (it sets `0x59F1FC`, `0x46AB5C` and hero state `0x200000` at `0x4138E4`–`0x413908`) | `Fall` 61 only (`0x429497`) |
| `0x4131C0(entity, a1, a2)` | a **solid box**: side block / push (sets `0x59F1FC`, `0x46AB5C`, state `0x200000`) and, with `a2 ≠ 0` and the hero's head inside the box's bottom band, `vy := max(vy, +1.0)` (`0x4132D3`–`0x4132F1`; meaning [H]) | `Spit` 20, `Pile` 23, `Wall` 28, `Tonn` 50, `Fall` 61 (2 sites) |

`0x4136B0` and `0x4131C0` are **not used by the Mega platform** and are recorded here only structurally (read in full by S0-06, §2.40.c: `Fall` is the "Falling tree"); `0x413510`'s cb argument is a surface-height callback `cb(entity, hero_x − entity.x)` (the `Jumppad` passes `0x433F20`, §2.15.f; the Mega platform passes 0).

#### §2.39.c The per-tick setup and the order [V]

Per logic tick: spawn `0x412450` → **`0x40EE50`** (setup, then every entity's update in slot order) → the hero `0x40FB70` (§2.13.f "Tick order"). `0x40EE50` (`0x40EED1`–`0x40EF3F`):

| Step | Write | VA |
|---|---|---|
| 1 | `0x4777D0 := 0` when `0x52C564 & 0x3F == 0` (every 64th tick; §2.39.i) | `0x40EED1`–`0x40EED5` |
| 2 | `0x59C750 := 0x52C704` — **last tick's surface** (a word; `0x4E20` if none) | `0x40EEDF`–`0x40EEEB` |
| 3 | `0x52C6CC := hero y` (`0x59F240`, the integer feet y at the start of the tick) | `0x40EEF2`–`0x40EEF8` |
| 4 | `0x59E940 := 0x59F1FC; 0x59F1FC := 0` — the pushed-object pointer of last tick is kept, this tick's is cleared (movement row 8 reads `0x59F1FC`, §2.17.d) | `0x40EEFF`–`0x40EF0C` |
| 5 | `0x52C704 := 0x4E20` — **no surface this tick** | `0x40EF16` |
| 6 | `0x59C710 :=` high word of (`Y` + `vy`) + slope kind `0x52C574` + 1 — the **predicted feet y** (`Y` = `0x59F248`, `vy` = `0x59F250`) | `0x40EF1F`–`0x40EF3F` |
| 7 | the entity loop over the three slot banks (masks `0x52C5A0` slots 0–31, `0x59E768` slots 33–, `0x59F1F8` slots 66–): an entity is updated when `+0x58 & 0x4000000`, **or** when the pause flag `0x52C5F8` is 0 **and** hero state `& 0x4000080` is 0 **and** `+0x58 & 0x2` is 0 | `0x40EE6B`–`0x40EE83`, `0x40EF62`–`0x40EF84` |

So (a) every platform moves and claims **before** the hero's tick reads the result; (b) **platforms stand still** while the game is paused or the hero has state `0x80` or `0x4000000` (names [H], Q92 b); (c) among platforms with equal surfaces the **lower slot wins** (the claim needs a strictly smaller surface, §2.39.d step 10). Slot order is the spawn order (first free bit, `0x4126A0`).

**Globals** [V]: `0x52C704` s16 best surface this tick (`0x4E20` none; written only by `0x413510` at `0x413682` and `0x4136B0` at `0x413856`); `0x59C744` pointer — the **rider platform**, the one the hero was standing on (set `0x41368F`, `0x413863`, `0x411055`; cleared `0x410D0E`, level reset `0x40FAA8`); `0x59C750` last tick's surface; `0x52C6CC` hero y at tick start; `0x59C710` predicted feet y (for the rider: forced to the new surface, `0x4135DD`); hero state `0x49C4C4` (`0x1` airborne, `0x200` water, `0x20000` the `HELI` row of §2.17.c); death timer `0x59C708`; jump lockout `0x59E764`; hero plane `0x59F25E`.

#### §2.39.d The claim `0x413510(entity, cb)` step by step [V; M by emulation]

`B` = the entity's current clip box (left, top, right, bottom); `rider` = (`entity == 0x59C744`).

1. `relx := hero_x − entity.x` (word; `0x59F23C − +0x3C`), taken **before** the platform moves (`0x413532`–`0x41353B`).
2. x: if `+0x4C` ≠ 1: `+0x44 += vx; +0x3C := +0x46` (`0x413540`–`0x41354F`). (`vx = 1` is a frozen-x sentinel; its writer is the `Falling tree`'s init, `0x429323`, §2.40.e; `0x4131C0` and the hero's resolution `0x411306` read it as "does not move".)
3. `prev_top := rider ? 0x59C750 : (y_before_move + B.top)` (`0x41354F`–`0x413566`).
4. y: `+0x48 += vy (+0x50); +0x40 := +0x4A`; `top := y_new + B.top` (`0x41356A`–`0x413584`).
5. **Refuse** (return 0) while hero state has `0x20000` (`0x413587`), the death timer `0x59C708` ≠ 0 (`0x413597`), or the hero's plane ≠ the entity's `+0x5E` (`0x4135A4`–`0x4135AE`).
6. `top += cb(entity, relx)` and, for a non-rider only, `prev_top += cb(…)` (`0x4135B4`–`0x4135CE`).
7. **Carry.** If `rider`: `0x59C710 := top`, and the hero's x := `entity.x + relx` — the integer `0x59F23C` and the 16.16 high word `0x59F246`; the fraction `0x59F244` is kept (`0x4135D5`–`0x4135EC`). That is "hero x moves by the platform's dx". It happens after the three refusals of step 5 and **before** steps 8–13, so a rider is carried even on a tick whose claim then fails.
8. **Rising gate.** `v := (hero airborne and lockout 0x59E764 ≠ 0) ? 0 : hero vy` (`0x4135F1`–`0x413609`). Refuse if `min(entity vy, 0) − 1.0 > v` (`0x41360F`–`0x413623`): a hero rising faster than 1 px/tick relative to the platform passes up through it.
9. **x window.** Refuse unless `entity.x + B.left < hero_x < entity.x + B.right` — both strict; `hero_x` is the feet origin `0x59F23C` (`0x413625`–`0x41364D`). The hero's own width is not used.
10. **Best surface.** Refuse unless `top < 0x52C704` (`0x41364F`): the lowest `y` wins, a tie goes to the earlier slot.
11. **One-way.** Refuse if `0x52C6CC > prev_top` (`0x413658`): a hero that started the tick *below* the platform's previous surface cannot be claimed.
12. **Reached.** Refuse if `0x59C710 < top` (`0x413661`): the predicted feet have not reached the surface (for a rider this holds by step 7).
13. **Water.** Refuse if hero state `0x200` and `entity vy > 0` (`0x41366A`–`0x413676`).
14. **Claim.** `0x52C704 := top; 0x59C744 := entity; return 1` (`0x413682`–`0x41368F`).

Nothing else: no horizontal push, no ceiling test, no write to the hero's `y`, `vy` or state.

#### §2.39.e What the hero does with the result [V; derived where marked]

The tile probe has set the tile floor `0x52C558` and slope kind `0x52C574` (§2.9.b). **Floor choice** (`0x410C93`–`0x410D2C`), with `P := 0x52C704` and `rider := 0x59C744`:

1. If `rider ≠ 0`, `P ≥ tile floor` and the tile's slope kind ≠ 0: `prev_y −= max(1, |((rider.vx + hero.vx + rounding) >> 16)|) · kind` (`0x410C97`–`0x410CE4`; a slope term, meaning [H], Q92 d).
2. **If the tile floor is lower than `P` (greater y): the platform wins** — floor := `P`, slope kind := 0, material := 0 (`0x410CE8`–`0x410CF5`, `0x410D1A`–`0x410D27`). Slope kind 0 selects the flat movement row, and landing spawns no grass/dust (§2.9.a).
3. Otherwise, if `rider ≠ 0` **and the tile floor is above the hero's previous feet** (`floor < prev_y`: a one-way tile the hero is already below): the platform still "wins" — floor := `P`, which is `0x4E20` (none) when this tick's claim failed (`0x410CF7`–`0x410D0A`, `0x410D1A`).
4. Otherwise `0x59C744 := 0` and the tile floor stands (`0x410D0E`).

Then the ordinary floor code of §2.9.b with that floor:

- **Landing from above**: the claim needs `y_start ≤ prev_top` and predicted feet ≥ `top` (steps 11–12); the hero tick then lands (`y := floor`, airborne bits cleared, `vy := 0`) by §2.9.b's rules, with `0x59C744` set. Known answers §2.39.f.
- **Standing / being carried vertically**: grounded, the hero stays on the floor if `|y − floor| ≤ 18` (`0x410F1B`–`0x410F28`) and is snapped `y := floor` (`0x411134`–`0x411139`). **`0x52C704` is `0x4E20` on every tick without a platform and a surface of exactly 0 is the only way it is 0**, so the 18-px branch is the ordinary one and the `< 3` branch of §2.9.b never runs in play [V]. A platform that rises or sinks by ≤ 18 px a tick therefore carries a grounded hero; one that rises faster drops him (airborne, `y += 2`, lockout 0: `0x410F2F`–`0x410F5E`). All Mega steps are ≤ 2 px/tick (§2.39.h) [M].
- **Walking off** (x leaves the window of step 9, or the platform stops being the best surface): this tick's floor is the tile floor (step 4 above, `0x59C744 := 0`); if it is none or more than 18 px below the feet the hero becomes airborne with `vy` unchanged (0) and falls under gravity; if it is within 18 px he steps down onto it [V code; the behaviour of the ledge teeter on a platform is §2.9.b / §2.33's `0x413941` box rule, ± 8 px].
- **Jumping off** [claim part M by emulation, the rest derived]: on the jump tick the entity pass runs first, the hero is still grounded (`vy = 0`) and is claimed; the hero tick launches (airborne, `vy := −4.0`, lockout 5 or 10, §2.9) and **`0x59C744` stays set**. During the lockout ticks the hero's y is frozen (§2.9) and the **rider carry of step 7 keeps moving his x by the platform's `dx`**, and the claim still succeeds on a platform that does not rise (the rider's `0x59C710` is forced and `v := 0`; a platform whose surface has moved above his frozen feet fails step 11 and leaves him). On the first entity pass with the lockout at 0 the rider is carried one last time, the claim is refused by the rising gate (`−1.0 > −4.0`), and the hero tick clears `0x59C744` (the tile floor is none or below the feet). **Nothing of the platform's velocity is added to the hero's `vx`/`vy`.** (Measured: rider + lockout + `vy = −4.0` → claimed; non-rider → refused; rider with lockout 0 → refused.)
- **Head bump**: none from this routine; the hero's ceiling probe `0x413130` reads tile cells only (§2.9.c) [V].
- **Side push**: none from this routine; the hero's wall probe `0x412F50` reads tile cells only, and `0x59F1FC` (the `PUSH` clip, movement row 8) is written only by `0x4131C0` / `0x4136B0` (§2.39.b), never by `0x413510` [V].
- **Order against the tile collision** (per tick): entity pass (the platform moves, claim, carry x) → hero tick: input → `vx`, integrate, tile floor probe → floor choice above → landing / staying / snap → wall probe `0x412F50` at the snapped position (`0x411143`–`0x411161`; a hit sets `vx := 0`). So a carry can place the hero against or inside a wall cell; the wall probe then only zeroes `vx` [V order; the consequence is derived, untested].

#### §2.39.f Known answers for the foundation [M by emulation of `0x413510`; values relative to the platform]

Platform at `(x0, y0)`, box `L, T, R`, surface `S = y0 + T`, at rest (`vy = 0`), hero plane = platform plane, no other platform, state 0, death timer 0, `kind = 0`. The hero's integer feet `(hx, hy)` and `vy` are those at the **entity pass** of a tick (so `hy` is the previous tick's end position).

| Case | Claimed |
|---|---|
| `hx = x0+L` / `x0+L+1` / `x0+R−1` / `x0+R` | no / **yes** / **yes** / no |
| standing `hy = S`, `vy = 0` / `hy = S+1` | **yes** / no |
| falling from `hy = S−8`, `vy = +7.0` (predicted `S`) / `vy = +6.0` (`S−1`) | **yes** / no |
| `hy = S−1`, `vy` 0 or +0.5 (predicted `S`) / `hy = S−2`, `vy = 0` | **yes** / no |
| rising at `hy = S`, `vy = −1.0` / `−1.0 − 1/65536` | **yes** / no |
| rising at `hy = S+1`, `vy = −1.0` (started below the surface) | no |
| airborne, lockout ≠ 0, `vy = −4.0`, at `hy = S`: non-rider / rider | no (predicted `S−3`) / **yes** |
| airborne, lockout 0, `vy = −4.0`, at `hy = S`: non-rider / rider | no / no |
| hero state `0x20000` / death timer 300 / other plane | no / no / no |
| hero state `0x200`, platform `vy = 0` / platform descending (`vy > 0`, non-rider) | **yes** / no |
| `0x52C704` already `S−8` / `S` / `S+12` | no / no / **yes** (`0x52C704 := S`) |
| rider at `hy = S+3` / non-rider at `hy = S+3` | **yes** (predicted forced) / no |
| a claimed rider, hero x after the tick | `x0_new + relx` (carried by the platform's `dx`) |

(27 emulated cases plus 2 on a moving platform; `emu_claim.py`. The jump/walk-off paragraphs above go beyond what the emulation covers: the hero's own tick was **not** emulated, only `0x413510` and the Mega update with synthetic globals.)

#### §2.39.g The `Mega platform` handler [V; M by emulation]

**Identity.** Name-table index 64 (prefix `Mega`, the data spells it `Mega Platform` in 0.1/0.2 and `Mega platform` elsewhere); handler `0x429A90`, update `0x429BB0` (`+0x18`), optional draw `0x429ED0` (`+0x1C`). Three `NMY` records carry the name in `MEDIEVAL.WLD` [M]: **record 23** `Mega Platform` (`W_A` `0x53`: `K` = 5 placement params, 3 flag bits; clips `MAIN`, `PART`) — the only one placed in section 0 — and records 47 and 48 `Mega platform` (`W_A` `0x55`: 5 params, 5 flag bits; clip `MAIN` only), not placed in 0.0–0.2.

**Params and flags.** Placement params are the `K` words from node `+0x1A` (§2.5): **p0 `+0x1A`, p1 `+0x1C`, p2 `+0x1E`, p3 `+0x20`, p4 `+0x22`** (0-based, as §2.11.c; §2.12.b's prose is 1-based). Flags are node `+0x10`.

| Entity field | Init value | Meaning | VA |
|---|---|---|---|
| `+0x08` | clip `MAIN` (`0x416140`, tag `0x4D41494E`) | the box of §2.39.b is `MAIN`'s | `0x429A97`–`0x429AA4` |
| `+0x80` | 0 | x phase (table index; 1024 per turn) | `0x429AB0` |
| `+0x84` | p2 (s16) | x phase step per tick | `0x429ABA`–`0x429AC4` |
| `+0x88` | p0 (s16) | x amplitude (displacement = `trunc(T[phase] · p0 / 32768)`, so ± p0 / 2 with the real table) | `0x429AC4`–`0x429AD2` |
| `+0x8C` | 0 | y phase | `0x429AC8` |
| `+0x90` | p3 (s16) | y phase step per tick **and, in sink mode, the sink speed** | `0x429ADB`–`0x429ADF` |
| `+0x94` | p1 (s16) | y amplitude | `0x429AE8`–`0x429AEC` |
| `+0x98` / `+0x9C` | entity x / y | the path origin (the placement's x, y) | `0x429AD8`–`0x429AFA` |
| `+0xA0` | `!(flags & 1)`, then 0 if `flags & 4` | **running** (free-running path) | `0x429B00`–`0x429B33` |
| `+0xA4` | `flags & 2`, then 0 if running | **once**: stop at the end of a half turn / rise back when released | `0x429B0D`–`0x429B14`, `0x429B3D`–`0x429B47` |
| `+0xA8` | `flags & 4` | **sink mode** | `0x429B1A`–`0x429B21` |
| `+0xAC` | p4 (s16) | column spacing (px); `> 0` also installs the draw `0x429ED0` | `0x429B27`–`0x429B2B`, `0x429B98`–`0x429B9C` |
| `+0xB0` | `1` if the record's `W_A & 0xF ≥ 4` and `flags & 8` | **wobble** (never set in section 0: record 23 has `W_A & 0xF` = 3) | `0x429B51`–`0x429B6D` |
| `+0xB4` | 0 | wobble counter | `0x429B77` |
| `+0x58` | `\|= 0x400000` if `W_A & 0xF ≥ 5` and `flags & 0x10` | a renderer flag (read at `0x40634D`); meaning [H], Q92 c; no physics reads it | `0x429B81`–`0x429B91` |

Consequences of the init [V]: flag `0x1` = "wait for the hero"; flag `0x2` is **only effective together with `0x1` or `0x4`** (with neither it is cleared, so a free-running platform never stops); flag `0x4` selects sink mode and overrides `0x1`. `+0x62` (the spawn/despawn field, flags bits 8–9) and the other generic flag bits are untouched by the init (§2.12.a, §2.13.f): the wake window is the generic one, not the handler's. The handler never reads the camera.

**Update `0x429BB0`, sink mode (`+0xA8` ≠ 0)** [V; M]:
1. `0x413510(self, 0)` — applies **last tick's** `vy` and tests the hero (`0x429BC8`).
2. If it returned 1 (the hero rides it): `vy := p3 · 655` (`0x429BD4`–`0x429BE9`: `655 = 65536/100` rounded; **px/tick = p3 · 0.0100…**; p3 = 50 → 32,750 / 65,536 = 0.49973 px/tick).
3. Else if `+0xA4` (flag 2) and `y > origin y`: `vy := −p3 · 655` (rises back, `0x429BF2`–`0x429C20`); else `vy := 0`. (`y` is the integer; the 16.16 fraction keeps what it had, so a platform that sank and rose back rests at the origin integer with a small fraction.)
   There is **no lower limit**: it sinks for as long as it is ridden.

**Update, path mode (`+0xA8` = 0)** [V; M — 20 emulated scenarios, 0 differences against the port below]:
1. Phases `ph_x := +0x80 & 0x3FF`, `ph_y := +0x8C & 0x3FF` (written back).
2. Targets `tx := x0 + trunc(T[ph_x] · p0 / 32768)`, `ty := y0 + trunc(T[ph_y] · p1 / 32768)` — **from the phase before this tick's advance**; the division truncates toward 0 (`cdq; and edx, 0x7FFF; add; sar 15`). `T` is the `s16` table at `0x4639C0` (§2.39.h).
3. Wobble (only if `+0xB0`): `+0xB4 += 1; ty += |(+0xB4 & 0x1F) − 16| >> 2` — a 0…4 px triangle of period 32 ticks. [V; not in section 0; no known answer from data.]
4. `e_x := ph_x & 0x1FF`, `e_y := ph_y & 0x1FF`.
5. If running (`+0xA0`): `+0x80 := ph_x + p2`, `+0x8C := ph_y + p3` (**the advance happens here, after the targets**).
6. `0x4134D0(self, 0, tx, ty)`: the platform lands exactly on `(tx, ty)` this tick and the hero is tested/carried (§2.39.d).
7. If it returned 1: `running := 1`; return. (**A touch starts a waiting platform; it also keeps a stopping platform going; the stop logic below never runs while the hero is on it.**)
8. If not (`+0xA4` and running): the stop logic, x then y, each only if its amplitude ≠ 0, with `s` the step and `c = 8·|s|`. x (`0x429D52`–`0x429DFF`): if `s > 1` and `512 − c < e_x`: `+0x80 += trunc((512 − e_x − c) · s / c)`; **stop** if `e_x > 500` and `(+0x80 & 0x1FF) < 10`. For `s ≤ 0`: if `s < −1` and `e_x < c`: `+0x80 += trunc((e_x − c + 1) · s / c)`; stop if `e_x < 10` and `(+0x80 & 0x1FF) > 500`. **Stop** = `+0x80 := 0`, `running := 0` (`0x429DEB`–`0x429DFF`). y is the same with `+0x8C`, `e_y`, p3, p1 (`0x429DFF`–`0x429EC6`; its stop returns). So a `0x1 | 0x2` platform eases out over the last `8·s` phase units of each **half** turn (512) and parks at phase 0 = its origin; it can only stop after the hero has stepped off.

**Draw `0x429ED0`** (only when p4 > 0) [V]: bottom := the plane's camera top (`plane +0x8`) + `0x464424` (= 240, §2.10) (`0x429ED0`–`0x429F01`); draw the entity once (`0x40C270(self, 1000, 0, 0)`, `MAIN`); set clip `PART`; then, while `y < bottom`: draw, `y += p4` (the first `PART` is drawn at the entity's own `y`; the loop is `do … while`, so one draw per step until `y ≥ bottom`); restore `y` and clip `MAIN`. With p4 ≤ 0 the default draw (`0x40C270`) draws `MAIN` only.

**Art** (record 23, [M] by the repo's readers): `MAIN` — rate 64, 1 keyframe, box **(−32, −48, 30, −7)**, sprite 31 sub-frame 1, 82 × 94 px at offset (−41, −60), palette slot 1. `PART` — 1 keyframe, sprite 31 sub-frame 2, 80 × 65 px at offset (−39, +33), palette slot 1 (its box words are the filler `(−20, −20, 20, 10)`, unused). With the `MAIN` box the **surface is `y − 48`** and the hero's x window is `x − 31 … x + 29`. Records 47 / 48: `MAIN` box (−24, −4, 23, 11) / (−39, −5, 40, 12), sprite 66 at (−24, −9) 52 × 22 / (−39, −11) 84 × 25, slot 6.

#### §2.39.h The four placements of section 0, and the known answers

Placements [M] (`gnmy` of planes 1 and 2; indices in the placement list):

| Level | # | `(x, y)` | flags | p0 … p4 | Reads as |
|---|---|---|---|---|---|
| 0.1 | 40 | (2407, 436) | `0x6` | 0, 0, 0, **50**, 64 | sink mode + rise back (`0x4`, `0x2`): **0.49973 px/tick** down while ridden, the same up when released; column every 64 px |
| 0.1 | 41 | (2624, 435) | `0x3` | 0, **80**, 0, **8**, 64 | wait for the hero + once: **vertical** lift, ± 40 px, 8 phase units/tick (128 ticks/turn), column 64 |
| 0.1 | 42 | (2877, 459) | `0x3` | **80**, 0, **8**, 0, 64 | the same, **horizontal** (p0, p2) |
| 0.2 | 89 | (4110, 659) | `0x2205` | 0, 0, 0, **50**, 0 | sink mode, **no rise back** (`0x4` without `0x2`; `0x1` is moot), no column; `0x2000` = spawned only by `Generator` #90 at (4147, 526) (flags `0x8001`, p0 120, `extra` → #89), the 2-bit field is 2 (wake window `(340, 140)`, §2.13.f) |

The three 0.1 platforms have field 0, i.e. the narrowest wake window `(80, 80)` (§2.13.f): **leaving it despawns the platform**, and re-entering re-runs the init (origin, phase 0, waiting). Surfaces at rest: `y − 48` = 388, 387, 411, 611.

**The sine table** [M]: 1024 `s16` at VA `0x4639C0` (followed in the file by its first 256 entries again, 1280 in all — the weapon wheel's cosine view `0x463BC0`, §2.43.d) (file offset `0x623C0`; read at run time from the user's `LOMAX.EXE`, never committed): `T[0] = T[512] = 0`, `T[256] = 16384`, `T[768] = −16384`; increasing on 0…256; `T[i + 512] = −T[i]` for 511 of 512 indices (the exception is `i = 414`); a sine of amplitude 16384 with a **jitter of up to ± 27.7** (max |`T[i] − 16384·sin(2πi/1024)`| = 27.70, largest around `i` ≡ 32 mod 64). So the real displacement is **`trunc(T · amp / 32768)` = at most amp / 2** and the `p1 = 80` platform moves ± 40 px (`T[256] · 80 >> 15` = 40 exactly).

**Known answers** (hero touches at tick 1: the first tick on which `0x4134D0` returns 1; `dx`/`dy` from the origin; "off" = not ridden; all [derived] from the port of §2.39.g, [M] where the real table is named):

*Synthetic table fixture* (for unit tests; exact integers, no game data): `T[i] = 64·i` for 0 ≤ i ≤ 256, `T[i] = 64·(512 − i)` for 256 ≤ i ≤ 512, `T[i + 512] = −T[i]`. With p1 = 80, p3 = 8 (placement 41; placement 42 is the same in x):

| Tick | 1 | 2 | 3 | 4 | 5 | 8 | 16 | 32 | 33 | 34 | 35 | 48 | 60 | 64 | 65 | 66 | 70 | 75 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `dy`, hero on tick 1 only | 0 | 0 | 1 | 2 | 3 | 7 | 17 | 37 | 38 | 40 | 38 | 22 | 7 | 4 | 3 | 3 | 1 | 0 |

The platform **starts moving on the second tick after the first claim** (claim at `c`: `running := 1`; tick `c+1` still targets phase 0; the phase advance runs from `c+1`; first displacement at `c+2`), peaks (+40) at tick 34 (phase 256 after 32 advances), eases out, **`running := 0` and phase 0 at tick 78**, last off-origin tick 72, at the origin from tick 73. With the hero on for ticks 1…300 it never stops: `dy` at 1…5 = 0, 0, 1, 2, 3; 8: 7; 16: 17; 32: 37; 34: **40**; 64: 2; **66: 0**; 96: −37; 98: **−40**; 128: −2; 129: −1; 130: 0; 131: 1; 160: 37; 192: 2; 258: 0 (period 128; extremes ± 40).

*Real table* [M by running the port on the user's install; numbers only]: hero on tick 1 only: `dy` at ticks 1, 2, 3, 4, 5, 8, 16, 32, 33, 34, 35, 48, 60, 64, 65, 66, 70, 75, 76 = **0, 0, 1, 3, 5, 11, 25, 39, 39, 40, 39, 30, 11, 6, 5, 4, 2, 1, 0**; stop at tick 78 (`running := 0`); hero staying on: 3: 1, 4: 3, 5: 5, 8: 11, 16: 25, 32: 39, 34: 40, 64: 3, 66: 0, 96: −39, 98: −40, 128: −3, 129: −2, 130: 0, 131: 1, 160: 39, 192: 3, 258: 0. Placement 42's `dx` is the same series. **Largest per-tick step 2 px** (both axes), so a rider is always within the 18-px ground-follow.

*Sink mode* (placements 40 and 89, p3 = 50; hero on from tick 1; identical for both, synthetic and real, no table involved): `dy` at ticks 1, 2, 3 = 0; 4: 1; 5: 1; 6: 2; 7: 2; 8: 3; 10: 4; 20: 9; 50: 24; 100: 49; 200: 99; 400: 199 (`dy(t) = ⌊32750 · (t − 1) / 65536⌋`). Hero on 1…100 then off: placement 40: 101: 49, 102: 49, 150: 25, **200: 0** (back at the origin at tick 200; rise 0.49973 px/tick, stops when the integer `y` ≤ origin); placement 89: stays at **49**.

*Hero riding the vertical platform* [derived from §2.39.d–e]: while the claim holds every tick the hero's feet y = platform y − 48 (|Δ| ≤ 2 ≤ 18) and his x moves with the platform's `dx` each tick (placement 42: the hero's x changes by `dx(t) − dx(t−1)` plus his own motion).

#### §2.39.i Corrections to earlier sections

1. **§2.36.e (b) and Q87 (b)** called `0x4145D0` an "entity-platform test". It is an **entity-wall test for enemy movement** [V]: it scans the active entities (banks `0x52C5A0`, `0x59E768`) for `+0x58 & 0x800000` on the caller's plane with `|e.y − caller.y − 16| < 40`, then compares the caller's x ± margin with the entity's `+0x94` / `+0x98` (the side by the sign of the caller's `vx`, `0x414635`–`0x41466A`) and returns 1 = blocked. It is reached only from the enemy look-ahead `0x414510` (`0x4145A9`, when `0x4777D0 ≠ 0`) and from `0x42C6A0` (the coin update, §2.32) and `0x42CE30` (by the table ranges inside `Pots`); **§2.13.a already says "entity-wall"**. `0x4777D0` is set only by `Pile` (`0x41F8E0`) and `Wall` (`0x4210D3`; cleared `0x4210F9`), and cleared every 64th tick (`0x40EED5`, §2.39.c). The census places `Pile`/`Wall` only in worlds 6, 9, 11, 15 and 18 (`first-world-census.csv`): **in 0.0–0.2 the branch is dead [V + M]**. The Mega platform has neither the flag `0x800000` nor any link to it.
2. **§2.9.b "Staying grounded"** said which of the two branches applies in ordinary play was `[H]`: it is the **18-px branch** [V] (§2.39.e), because `0x52C704` is reset to `0x4E20` every tick. The "object platform's top replaces the floor when it is higher" sentence is refined to the four-way rule of §2.39.e.
3. **§2.12.a "Contact tests"** (`0x413510`): the entity-as-platform test is now §2.39.b–d.
4. **§2.15.f (`Jumppad`) and the engine's FL18** (`engine/jumppad.py`) implement the same routine for one object. Differences to remove when the foundation is shared (§2.39.j B2): FL18's `[H]` "predicted feet y = `int(box bottom + vy)`" is **`high word(Y + vy) + slope kind + 1`** [V]; its "last tick's surface is the pad's own previous surface" is right for a non-rider (`y_before + box top`) but a rider uses the **global** `0x59C750`; its "riding flag set only when the hero ends the tick grounded on the pad" differs from the original's rider (`0x59C744` is kept through a jump's lockout and is carried even on a tick whose claim fails); its "a hurt or dying hero or one on a rope does not touch a pad" is wider than the original (death timer ≠ 0, state `0x20000`, another plane).
5. **§2.13.f "Tick order"** is extended by §2.39.c (the object pass' setup and gate).

#### §2.39.j Builder list for S0-05 (one card) [derived]

B0. **Synthetic fixtures only**: no game bytes. The sine table is read from the user's `LOMAX.EXE` at run time (`0x4639C0`, 1024 `s16`, §2.39.h) through `exe_tables`; unit tests use the triangle fixture of §2.39.h.
B1. **`engine/platforms.py` — the foundation (§2.39.b–e), no Mega fact in it.** A platform record `(x16, y16, vx, vy, box, plane, cb)` and `claim(platform, hero, best, rider)` = §2.39.d steps 1–14; the per-tick setup of §2.39.c steps 2–6 (`prev_surface`, `y_start`, `best := none`, predicted feet); `0x59C744` as the rider; the slot-order loop with the §2.39.c gate (frozen while paused / hero state `0x80` or `0x4000000`; engine names for those states only if they exist, else document the omission). Port `Jumppad` onto it **with its frames and tests unchanged** (the FL18 `[H]` rows of §2.39.i 4 become `[V]`; a differing outcome is a finding, not silently fixed).
B2. **The hero hook in `step_player`**: the floor choice of §2.39.e (four-way rule, slope kind := 0 and material := 0 on a platform, the one-way case), the 18-px ground-follow (already `GROUND_FOLLOW_TOLERANCE_PX`), the carry of x (integer and 16.16 high word, fraction kept) **before** the hero's input, the rider kept through the jump lockout and released as in §2.39.e, no velocity inheritance, the water refusal, no side push, no head bump.
B3. **`engine/megaplatform.py`** (name by the repo's convention): `new_mega_platforms(level)` from the placements with role `Mega` (add the role; today the name is `not` modelled, census), init per §2.39.g (all param/flag rules including wobble and the `0x400000` flag as an inert bit), update both modes (§2.39.g), the generic wake window by `node+0x12` (§2.13.f) and the `Generator`-spawned `0x2000` case of 0.2 (§2.12.b), despawn = reset.
B4. **Draw**: `MAIN` at the entity position, then `PART` at `y`, `y + p4`, … while `y < cam_y + view_h` (`view_h` = the engine's 240; widescreen changes only x, **never a literal 320**); sprite offsets and palette slot from the clip's keyframe as the other placed sprites (§2.12.d, S0-03); the column is drawn behind the hero like the platform itself.
B5. **Tests (synthetic)**: the known answers of §2.39.f (claim table) and §2.39.h (triangle fixture, sink mode); a snapshot round-trip of the new state; mutation checks: flip the strict x window, drop the one-way test, drop the carry, truncate toward −∞ instead of 0, advance the phase before computing the target, drop the "touch keeps it running" return — each must fail a test. A `realgame` test: placements of 0.1/0.2 decode to §2.39.h's table, the real-table series of §2.39.h reproduce, and `play` frames of 0.0 are unchanged.
B6. **Not in S0-05**: `0x4136B0` / `0x4131C0` (trees, S0-06), records 47/48 beyond reading their box, the `Pile`/`Wall` wall branch, any change of the default or `--authentic` look at 320.

#### §2.39.k What stays open (Q92)

(a) **Runtime**: nothing here was observed in a running `LOMAX.EXE` or in `play`; [M] is emulation of `0x429A90`/`0x429BB0`/`0x4134D0`/`0x413510` with a synthetic hero. The hero's own tick (floor choice, jump-off, walk-off, the jump-lockout carry) is [V by reading] only. A recording of 0.1's platforms would settle it. (b) The names of hero state `0x80` and `0x4000000` (the object pass' gate) and `0x20000` (named `HELI` in §2.17.c). (c) The effect of entity flag `0x400000` (`0x40634D`; renderer; never set in section 0). (d) The slope term `0x410C97`–`0x410CE4` and the steep-slope branch `0x410F63`… with a platform (Q43 / Q74 b). (e) ~~`0x4136B0` / `0x4131C0` (next card)~~ read by S0-06, §2.40.c. (f) Which levels place records 47/48 and with which parameters (the census' `Mega platform` rows are probably these, [H]); their `p4` with a clip that has no `PART`. (g) ~~The frozen-x sentinel `+0x4C = 1` (`0x413546`): no writer found~~ its writer is the `Falling tree`'s init (§2.40.e). (h) Whether a carry into a wall cell leaves the hero stuck (§2.39.e). (i) The camera-versus-platform wake window when the sinking platform is ridden out of the window (the hero stands on a despawning entity).

#### §2.39.l Engine status (S0-05)

`engine/platforms.py` (the foundation, no Mega fact), `engine/megaplatform.py`, `exe_tables.read_sine_table`, `Level.mega_art` / `Level.sine_table`, the hook in `state.step_player`. Tests: `tests/unit/test_platforms.py` (§2.39.f claim table), `test_megaplatform.py` (§2.39.h known answers on the triangle table and sink mode), `test_mega_world.py` (art, drawing, the hero on it, snapshots), `test_exe_sine_table.py`; `tests/integration/test_platform_real.py` (`realgame`: the four placements, the real-table series, 120 ticks on each real platform). Six mutations (strict x window, one-way test, carry, truncation toward 0, phase advance order, "touch keeps it running") each fail at least one test.

**Literal** [V]: the claim steps 1-14 incl. the carry before the rising gate; the per-tick setup (last surface, start y, predicted feet `floor(bottom + vy) + 1`); the four-way floor choice (platform wins over a lower or absent tile floor; a rider keeps it under a tile floor above its previous feet; otherwise the rider is cleared); flat row (`floor_kind 0`) on a platform; no velocity inheritance, side push or head bump; the init rows and both update modes of §2.39.g (path targets from the phase before the advance, truncation toward 0, the stop logic, sink `p3 * 655`, rise back); the draw (`MAIN`, then `PART` every `p4` px `do ... while y < cam_y + 240`, every layer through its own chunk's palette slot).

**[H] in the engine** (all named in the `megas:` report line): (1) the wake phase: spawn when `tick % 4 == field`, despawn when `tick % 3 == field` (field 3 never), margins `(80,80) (160,110) (340,140) (340,140)`; (2) the object pass has **no pause / hero-state gate** (the engine has no such states; only `game_over` skips it); (3) the **slope term** of §2.39.e rule 1 is not implemented and the predicted feet use slope kind 0; (4) the ledge teeter is suppressed on a platform (§2.33.c probe not wired) while the jump key still works; (5) a rider is cleared on a rope, in a forced run and in the entry freeze, and when the ridden platform despawns (Q92 i); (6) the water refusal (step 13) and the hero-state-`0x20000` refusal are not modelled (no engine state), one hero plane; (7) "lockout `0x59E764` != 0 at claim time" is the engine's `jump_lockout > 1` while airborne; (8) the stop test of the ease-out sits inside its branch (a step of -1..1 never stops; no such placement exists); (9) without a sibling `LOMAX.EXE` (`Level.sine_table` is `None`) a path platform stays at its origin and stays claimable; (10) the wobble and flag `0x400000` are implemented but inert in section 0.

**Not done**: the `Jumppad` was **not** ported onto the foundation (`jumppad.py` is unchanged; its FL18 `[H]` rows of §2.39.i 4 stand until a later card); `0x4136B0` / `0x4131C0` (trees, S0-06); records 47 / 48 beyond reading their box; nothing was observed in a running `LOMAX.EXE` (§2.39.k a).

### 2.40 The three trees — `Loose tree`, `Falling tree`, `Seesaw tree` — and the solid box they share with the hero (2026-12-15, S0-06)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md), card S0-06; family C5 of [`roadmap/50`](roadmap/50-first-world-estimate.md) §5.1) by the same read-only pass as §2.39: an `objdump` listing of `LOMAX.EXE` (written outside the repository) read over `0x4290D0`–`0x429A90` (the three handlers, their init, update, draw and surface callback), `0x4131C0`–`0x413510` and `0x4136B0`–`0x413934` (the two shared contact routines §2.39.b left open), `0x411160`–`0x411394` (the hero's resolution of a pushed object), `0x40EC40`–`0x40EDB0` (the placement rescan). Grades as in §2.39: **[V]** an instruction carries it, **[M]** the original instructions *executed by an x86 emulator* (Unicorn; the EXE mapped from the user's install at run time; the only glue is a synthetic hero, placement and clip box; the sound, set-clip and draw calls are stubs that log their arguments), **[H]** a guess, **[derived]** arithmetic on graded numbers. The emulator is not the game: **nothing below was observed in a running `LOMAX.EXE` or in `play`**, and the hero's own tick was not emulated (§2.40.k).

**Reproduce** (scratch scripts outside the repository in `artifacts/s0-06/trees/`, not committed; they read the EXE only at run time and write none of its bytes):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/s006/dis.txt
python3 -I r.py 4290d0 429520        # address-range reader over dis.txt (seesaw, falling tree)
python3 -I r.py 429520 429720        # loose tree;   4131c0 413510 / 4136b0 413934: the two contact routines
python3 m1.py                        # NMY records 25..28 (clips, boxes, art) and the placements of 0.1 / 0.2 (PYTHONPATH=src)
python3 emu_trees.py                 # the real handlers under Unicorn -> known_answers.txt (56 scenarios, ~9,500 lines)
python3 compare.py                   # an independent pure-Python port against the emulator: DIFFS: 0
python3 extra.py                     # fixed-hero series (E1..E10) used by §2.40.h
```

#### §2.40.a Verdict

1. **The three are three different mechanisms, not one family**, but they share the §2.39 hook and one more routine pair. All three **set the clip `TREE`** (`0x54524545`) at init, install an update (`+0x18`) and a **rotated** draw (`+0x1C`), keep **no velocity** (`+0x4C`/`+0x50` stay 0 except the Falling tree's frozen-x sentinel) and move only by **rotating** (the clip box never moves; a state word is turned into a surface slope by a callback `cb(entity, hero_x − entity.x)`, §2.39.b).
2. **`Loose tree`** (`0x429520`) is a **hinged bough that sags under the hero**: its far end sinks at a rate proportional to how far from the hinge he stands, down to a limit `p0 · 1000` (units of 1/1000 of a 1/1024 turn), slides him outward while it sags, and springs back at 1 unit/tick when he leaves. "Loose" is the data's name; nothing detaches.
3. **`Falling tree`** (`0x4292A0`) is an **upright, immovable trunk** (a solid box, the hero is stopped 16 px short of its sides) that **topples after the hero has pushed it 50 ticks**, falls to the end angle `p0 · 100` (so `p0` = the tilt it comes to rest at: 0 = flat, a bridge), shakes the camera and plays an explosion sound when it lands, remembers that it fell, and from the first toppling tick is a **walkable ramp** (box `RECH` to the right, `LINK` to the left, `flags & 1`). It is the first writer of the camera shake counter `0x59E93C` and of the `+0x4C = 1` frozen-x sentinel of §2.39.d (both were "no writer found").
4. **`Seesaw tree`** (`0x4290D0`) is a **log on a pivot**: the hero's side goes down at a speed set only by **how far from the pivot** he stands (no weight), beyond ± 81 units of 1/100 it supports him only 1 tick in 10 (in practice it throws him off), it slides him down the slope while he is on it, and **rocks by itself** (± 2300) when nobody is on it, creaking once per swing.
5. **The hero hook is §2.39 plus `0x4131C0` / `0x4136B0` and the hero's pushed-object resolution `0x411174`** (§2.40.c). The "standing on" part is `0x413510` (Loose, Seesaw) and `0x4136B0` (Falling, after it starts to fall) — the same one-way claim, with an **inclusive** x window in `0x4136B0` (§2.40.c); the "stopped by it" part is `0x4131C0` (Falling, upright). Two previous readings change (§2.40.i).
6. **Builder list** (§2.40.j): two cards, S0-07 (Loose + Falling) and S0-08 (Seesaw).

#### §2.40.b Identity, records, parameters, boxes and art [V; M for the records]

Name-table indices (§2.39.b callers): `Sees` 60, `Fall` 61, `Loos` 62. Records in `MEDIEVAL.WLD`'s `NMY` (`W_A` flags word, `K = (W_A >> 4) & 0xF` placement parameters, §2.5; boxes are the four `s16` after the clip's rate word, §2.39.b):

| NMY record | Name | `W_A` | `K` | Clips: box (L, T, R, B) · sprite, offset, size, slot | Handler: init / update / draw / callback |
|---|---|---|---|---|---|
| 25 | `Falling tree` | `0x11` | 1 (p0) | `TREE` (−7, −120, 3, −1) · sprite 1, (−18, −137), 42 × 169, slot 1 — `LINK` (−118, −5, 13, 11) · (−137, −21), 170 × 41 — `RECH` (−14, −6, 123, 36) · (−30, −18), 170 × 41 | `0x4292A0` / `0x429370` / `0x4294B0` / `0x429330` |
| 26 | `Loose tree`, bough to the **left** (placements with flag bit 0 **clear**) | `0x111` | 1 (p0) | `TREE` (−127, −1, 0, 7) · sprite 1, (−134, −15), 144 × 41, slot 1 | `0x429520` / `0x4295D0` / `0x4296F0` / `0x429590` |
| 27 | `Loose tree`, bough to the **right** (flag bit 0 **set**) | `0x111` | 1 (p0) | `TREE` (0, −1, 127, 7) · sprite 1, (−9, −15), 144 × 41, slot 1 | same |
| 28 | `Seesaw tree` | `0x100` | 0 | `TREE` (−89, −1, 84, 16) · sprite 1, (−106, −29), 210 × 76, slot 1 | `0x4290D0` / `0x429150` / `0x429270` / `0x429120` |

(All clip rates are 64; the `LINK`/`RECH` sprites exist in the data but the Falling tree's draw never uses them, §2.40.e. The last four words of each clip, (−20, −20, 20, 10), are filler.) The Loose tree's two records are chosen by the **placement's record index** (data), the **handler's own `dir`** by the flag bit (`+0x88 := (flags & 1) == 0`); the 13 placements of section 0 all agree (flag clear ⇒ record 26, set ⇒ 27).

**Right bough = the same sprite, mirrored by its keyframe flag (FIX-V, 2026-12-19) [V by data, M by the maintainer's side-by-side with the original].** Records 26 and 27 both draw `ANIM` sprite 1 (chunk 33); the only difference besides the offset and the box is the `TREE` keyframe's flag word: `0x180` (26) against `0x188` (27) — the `0x08` bit of §2.6.2's per-layer mirror (`0x10` is its vertical twin). The mirror is **in place**: the layer's columns are reversed inside its own box, `dx`/`dy`/size/palette slot unchanged (the same convention as the `PLOP` star, FIX-Q); with offset (−9, −15) the mirrored 144-px art spans x −9…134, i.e. the thick, curled end sits at the hinge (left) and the leaf tips point right, as in the original. The loader ignored the flag, so every right-hand bough (placements with flag bit 0 set: 3 in 0.1, plus those of 0.2 and 1.0) was drawn as a copy of the left one. Fixed for every placement pose layer (`_placement_layers`, `_mega_layers`: Loose/Falling/Seesaw tree, Mega platform). Not settled: whether the draw routine *also* reflects `dx` about the origin for the XOR of layer and actor flag (§2.6.2 `0x40C6E1`) — for a placement whose own actor flag is 0 the data above fixes the result, so nothing else is needed here. Other roles carrying `0x10` on their only clip (`Spikes` `OUCH`, `0x690`, sections 1+) are not drawn at all yet (census: unmapped).

Entity fields (`+0x80` onward are the handlers'; offsets as §2.39.b):

| Tree | `+0x80` | `+0x84` | `+0x88` | `+0x8C` | `+0x90` | `+0x94` |
|---|---|---|---|---|---|---|
| Seesaw | `s` angle (×100 of 1/1024 turn) | `vel` | `tgt` target velocity | `t8c` no-support timer | `t90` creak debounce | — |
| Loose | `s` swing (×1000) | `limit` = `p0 · 1000` | `dir` | `t8c` creak lock (−1 = armed) | — | — |
| Falling | `angle` (×100) | `vel` | end angle `p0 · 100` | `flag` = `flags & 1` (0 = falls to the right, 1 = left) | `done` | `t94` creak debounce |

The spawn pass leaves `+0x62` as the placement's 2-bit field and the handlers of the Loose and Seesaw tree **do not touch it** [V: no store in `0x4290D0`–`0x429117`, `0x429520`–`0x429581`]; the Falling tree's init writes `+0x62 := 2` and `+0x4C := 1` (`0x4292D0`, `0x429323`).

#### §2.40.c The contact routines `0x4131C0`, `0x4136B0` and the hero's resolution `0x411174` [V; M for the routines]

These close the two rows of §2.39.b left for this card. Entity `E`, box `(L, T, R, B)` of its **current clip**, `relx := hero_x − E.x` (hero feet x `0x59F23C`, hero feet y `0x59F240` = `hy`), `o := 0x46AB5C`. Common refusals (as §2.39.d step 5): hero state `0x20000`, death timer `0x59C708 ≠ 0`, hero plane ≠ `E.+0x5E`.

**`0x4136B0(E, cb)` — a top surface with a side branch** (`0x4136B0`–`0x413934`):

1. The top part is **`0x413510` (§2.39.d)** with two differences: **the x window is inclusive**, `E.x + L ≤ hero_x ≤ E.x + R` (the final claim needs `L < relx < R`, strict, as `0x413510`); and the surface is `E.y_before + T + cb(E, relx)` (`y_before` = before this tick's `vy`, 0 for the trees, so the same).
2. **If it is not claimed**, the side branch runs when the predicted feet are not above the surface (`0x59C710 ≥ top`) and the hero's head is above the box's bottom (`top + (B − T) > 0x59C710 − 32`): the **side zone** is `L ≤ relx ≤ R` (inclusive), split at the origin: **left half** `L ≤ relx ≤ −1`, **right half** `0 ≤ relx ≤ R`. An **airborne** hero is armed in both halves whatever way he faces; a **grounded** hero only **toward the box** — in the left half when he faces right (bit `0x08` of `0x59F258` **clear**), in the right half when he faces left (bit **set**) [V; M: the hero's `vx` is irrelevant, even 0]. When armed: `0x59F1FC := E`, `o := −L` (left half) or `−R` (right half), hero state `|= 0x200000`; on the **first** tick of contact (`0x59E940 ≠ E`) and grounded the hero's `vx` is divided by 16 (`(vx + (vx<0 ? 15 : 0)) >> 4`; 65536 → 4096), later ticks do not divide again. Returns 0.
3. Returns 1 only for a top claim.

**`0x4131C0(E, a1, a2)` — a solid box** (the Falling tree calls it with `a1 = a2 = 0`), [V, M]:

1. `E.+0x4C` with |value| = 1 counts as 0 (the sentinel), then: hero's **16-px reach**: left of the origin (`hero_x < E.x`) `x' := hero_x + 16`, `o := 16 − L`; otherwise `x' := hero_x − 16`, `o := −(R + 16)`. Refuse unless `E.x + L ≤ x' ≤ E.x + R` (inclusive) and `E.y + T < hy` and `E.y + B > hy − 32` (the hero's 32 px span overlaps the box).
2. **Airborne** hero (state bit 0): the hit counts if `vx ≥ 0` (left side) / `vx ≤ 0` (right side) — toward the box; with `a2 ≠ 0` and the head within 8 px of the box bottom `vy := max(vy, +1.0)` and return 0 (not used by the trees).
3. **Grounded** hero (`a1 = 0`): the side is chosen by comparing `E.x` with `x'` (the *adjusted* x), not with `hero_x`; **`vx` must point into the box** (`vx > 0` for a left-classified hero, `vx < 0` for a right-classified one; `vx = 0` never counts) and on a hit bit `0x08` of `0x59F258` is **written** to match the push direction (`vx > 0` clears it, `vx < 0` sets it; a miss leaves it) — the routine does not read the facing bit [M]. So `vx > 0` fires for `relx ∈ [−23, −17]` (`o = 23`) and, by the quirk of comparing the adjusted x, also for `relx ∈ [9, 15]` (`o = −19`); `vx < 0` for `relx ∈ [−16, −13]` and `[16, 19]` — for the Falling tree's TREE box (−7, 3) with the vertical range `E.y − 119 ≤ hy ≤ E.y + 30` [M].
4. On a hit: hero state `0x200000` **cleared** (`a1 = 0`), `0x59F1FC := E`, `0x46AB5C := o`; first contact and grounded ⇒ `vx /= 16` as above; `|vx| > 1.0` ⇒ `0x200000` set again. **Returns 1 iff the hero is grounded** (`not state & 1`), 0 otherwise — but an airborne hit still writes `0x59F1FC`, `o` [M].

**The hero's resolution (`0x411174`–`0x411394`, in the hero tick, only if `0x59F1FC ≠ 0`)** [V reading; not emulated]:

- **Row selection** (`0x40FC2D`): `0x59F1FC ≠ 0` selects movement row 8 = the `PUSH` clip (§2.6.2, §2.17.d) and its sound (id `0x25`, §2.21) — the hero shows the pushing pose whenever the pass above armed the contact.
- **Airborne, rising** (`vy < 0`): if `E.y + clip.B < hy − 30` (the head is below the box) the hero is **knocked down**: `vy := +2.0`, `y += 4`. Otherwise (and when falling) he is **pushed out sideways**: `hero_x := E.x − o` if already within 2 px, else `hero_x ∓= 2` per tick toward it; `vx` toward the box := 0.
- **Grounded**: if `E.vx = 0` the object is **pushed by the hero** (`E.x := hero_x + o`, `+0x46` synced; the pushed-object pointer is cleared once both speeds are 0 — `Pile`, §2.39.b). If `E.vx ≠ 0` — the **sentinel** `1` of the Falling tree — the object does not move: `hero_x := E.x − o` (so the hero stands **23 px left of / 19 px right of the origin** for the TREE box), and if state `0x200000` is set and `|E.vx| = 1`: `vx := 0` and the x fraction := `0x8000`.

#### §2.40.d The `Loose tree` (`0x429520`) [V; M]

**Init** (`0x429520`–`0x429581`): clip `TREE`; `s := 0`; `limit := p0 · 1000` (`p0` = `+0x1A`, `s16`); `dir := (flags & 1) == 0` (1 = the bough is to the left, decreasing `s`); `t8c := −1`. Update `+0x18 = 0x4295D0`, draw `+0x1C = 0x4296F0`.

**Surface callback `0x429590(E, relx)`** = `trunc( (trunc(s / 1000) − k) · relx / 124 )`, `k = +3` if `dir = 0`, **−3** if `dir = 1`: a rest tilt of about 3 units at the far end (−3 px at `relx = ∓127`), growing with `s`. The surface is `E.y + T + cb`, `T = −1`.

**Update `0x4295D0`** (every tick; `claimed := 0x413510(E, cb)` — §2.39.d — **before** `s` changes, so tick `t` uses `s` of tick `t−1`):

1. If `t8c > 0`: `t8c −= 1` (`0x4295D6`–`0x4295E1`).
2. **Claimed** (the hero stands on the bough):
   - if `t8c < 0`: **sound `0x46`** (`TREECRK1` 200/256, §2.21) and `t8c := 30` (`0x429603`–`0x429619`);
   - if `limit > |s|`: `d := 10 · |hero_x − E.x|`; `s := s − d` when `dir ≠ 0`, `s + d` when `dir = 0` (`0x429622`–`0x429660`). So the sag speed is **10 units/tick per pixel of distance from the hinge** and it stops growing once `|s| ≥ limit` (it can overshoot by one step; the value kept is the last one);
   - always: **hero x push** `hero.x16 += 4 · trunc(s / 10)` (a 32-bit add on `0x59F244`; the integer `0x59F23C` := its high word) — **`s/10 · 4 / 65536` px per tick toward the free end** (0.39 px at `s = 64000`) (`0x429666`–`0x429692`). The push uses the **new** `s`. (The Seesaw's push, §2.40.f, uses the **old** `s`.)
3. **Not claimed**: if `t8c = 0`: `t8c := −1` (re-armed); then `s` returns to 0 by **1000 per tick** and is clamped at 0 (`0x429693`–`0x4296E0`).

So the creak plays when the bough is first loaded after being free for ≥ 30 ticks and never more often than every 30 ticks while the hero stays; the lock counts down whether or not he is on it, and arms only when it reaches 0 with nobody on the bough.

**Draw `0x4296F0`**: `0x40C270(E, 1000, trunc(s / −1000), 0)` — the sprite `TREE` rotated by `−s/1000` (1/1024 turn; unit and pivot [H] as §2.17 / §2.19; Q93 b) — **counter-clockwise on screen for a positive argument**, consistent with the sign of the surface callback in all three handlers [derived]. The hit box is the unrotated box.

**What it does to the hero**: he is held on the sloping surface by the §2.39 ground-follow (18 px; the free end sinks at most 68 px over 64 ticks, ≤ 1.3 px/tick at `relx = 126`, so he is always followed), and is pushed toward the tip by the nudge above; if he leaves the box (`relx` outside (L, R)) he falls and the bough springs back. There is no damage and no horizontal block.

**Wake / despawn**: field = placement flags bits 8–9 = 1 (`0x100`, `0x2100`, `0x101`) ⇒ spawn and despawn window **(160, 110)** (§2.13.f); a despawn re-runs the init (`s := 0`, armed). Placement #99 of 0.2 (flags `0x2100`) has bit `0x2000`: the window never spawns it; **`Generator` #100** (4914, 272) (flags `0x8000`, p0 0, one-shot) spawns it (§2.12.b).

#### §2.40.e The `Falling tree` (`0x4292A0`) [V; M]

**Init** (`0x4292A0`–`0x42932C`): clip `TREE`; `angle := 0x6400` (25600 = 256 · 100: upright; **256 units = a quarter turn**); `vel := 0`; `end := p0 · 100`; `flag := flags & 1`; `done := 0`; `t94 := 0`; **`+0x62 := 2`** (despawn window (340, 140) whatever the placement says); **`+0x4C := 1`** (the frozen-x sentinel); and **if the placement's persistent bit is set** (`byte [node + 0x15] & 1`, i.e. bit 8 of the node word `+0x14`) the tree is born fallen: `vel := 100`, `angle := end`. That bit is set at the landing (below); it survives a **death** (the rescan `0x40EC40` with a non-zero argument does not touch `+0x14`) and is zeroed only by the full rescan at a level load (`0x40ED8B`; §2.31.d: this is the writer `0x429485` listed there as "role [H]").

**Update `0x429370`** (`E.vx = 1`, so `0x4136B0` never moves it; `t94` counts down from 60 and stops at 0):

1. **Stage 1, upright (`vel < 100`)**: `r := 0x4131C0(E, 0, 0)` (§2.40.c; the TREE box is the current clip). If `r ≠ 0` (the hero pushes, **grounded**; an airborne hero never advances it [M]): if `t94 = 0`: **sound `0x47`** (`TREECRK1` 200/180) and `t94 := 60`; then `vel += 2`, `angle −= vel`, clamped at `end`. If the hero stops pushing nothing changes: **`vel` and `angle` are kept** (no recovery), so the lean accumulates over any number of separate pushes; after `n` push ticks `vel = 2n` and `angle = 25600 − n(n + 1)` (50 ticks: 100 and 23050 — the push stage ends).
2. **Stage 2, falling (`vel ≥ 100`)**, from the **next** tick on, whether or not the hero pushes (`0x42940C`–`0x42949F`): if `done = 0`: clip `LINK` if `flag ≠ 0`, else `RECH` (`0x416110`, which keeps the clip when it is already current); `vel += 3`; `angle −= vel`. When `angle < end`: `angle := end`, `done := 1`; **if the node's persistent bit was clear: camera shake `0x59E93C := 10`**; the bit is set; **sound `0x4B`** (an alias of `EXPLOS2` 255/80) at that tick — also on a re-spawn of an already fallen tree (the shake is not re-armed). Then, **every tick including after it landed**, `0x4136B0(E, cb 0x429330)` with the clip `LINK`/`RECH`.
3. **Surface callback `0x429330(E, relx)`** = `trunc(± min(trunc(angle / 100), 80) · relx / 150)`, sign **−** when `flag = 0`, **+** when `flag = 1`. The clamp at 80 means the ramp starts at slope 80/150 and flattens only once `angle < 8000`.

**Draw `0x4294B0`**: always the **`TREE`** sprite (it forces the clip, draws, restores): `0x40C270(E, 1000, rot, 0)` with `a := trunc(angle / 100)` and `rot := 0x100 − a` when `flag ≠ 0`, else `a − 0x100` — **0 upright, ∓256 (a quarter turn) when `end = 0`**, i.e. the trunk lies flat; `p0 = 45` gives ∓211, `p0 = 60` ∓196, `p0 = −45` ∓301 (past flat: the tip dips below the base). Unit/pivot [H] (Q93 b); the three sign conventions (callback, rotation, `flag`) agree [derived].

**What it does to the hero**: *upright*: a **solid wall** 11 px wide (TREE box, no top surface): a grounded hero walking into it stops at `E.x − 23` (from the left) or `E.x + 19` (from the right), plays `PUSH`, and with each pushing tick tilts the trunk (stage 1); an airborne hero is pushed out 2 px/tick, and one rising into the box's underside is knocked down (§2.40.c). *Falling / fallen*: the claim is `0x4136B0` with the `RECH` box (−14, −6, 123, 36) to the right or `LINK` (−118, −5, 13, 11) to the left: a **walkable one-way surface** `E.y + T + cb(relx)`, and a side zone that stops a hero who walks into its end at the box edge (`hero_x := E.x + L` or `+ R`; right half only if facing it). The hero is **not hurt** by the falling tree [V: no `0x20` flag set in the init; no call to a hit routine].

**Wake / despawn**: spawn window (160, 110) (placements have field 1), despawn window **(340, 140)** (`+0x62 = 2`); a despawn forgets `vel` and `angle` of a tree that is still standing, a fallen one is re-born fallen (node bit).

#### §2.40.f The `Seesaw tree` (`0x4290D0`) [V; M]

**Init** (`0x4290D0`–`0x429117`): clip `TREE`; `s := 0`, `vel := 50`, `tgt := 50`, `t8c := 0`, `t90 := 0`. No parameters (`K = 0`); only the placement x, y matter (flags `0x100` ⇒ field 1). Update `0x429150`, draw `0x429270`.

**Surface callback `0x429120(E, relx)`** = `trunc( trunc(s / 100) · relx / 150 )` — **positive `s` lowers the right end** (`relx > 0` ⇒ larger y). Surface `E.y + T + cb`, `T = −1`; box (−89, −1, 84, 16).

**Update `0x429150`** (`a := trunc(s / 100)` at the **start** of the tick):

1. If `a = 0` and `t90 = 0`: **sound `0x47`** (`TREECRK1` 200/180), `t90 := 30`. Then `t90` counts down (`> 0 ⇒ −1`).
2. If `t8c > 0`: `t8c −= 1`. **The claim is attempted only if `t8c = 0`**: `claimed := 0x413510(E, cb)`.
3. **Claimed**: `tgt := (hero_x − E.x) << 2` (**four times the distance from the pivot, signed: no weight, only position**); **hero x push** `hero.x16 += 4 · s` (`s · 4 / 65536` px per tick **down the slope**: 0.49 px at `s = 8100`); and if `a > 80` or `a < −80` (the tilt is beyond ± 81 units of 1/100): **`t8c := 10`** (`0x429201`–`0x429210`).
4. **Not claimed** (including the 9 ticks that follow): `tgt := −50` if `a > 16`, `+50` if `a < −16`, otherwise **unchanged**.
5. `vel += 2` if `tgt > vel`, `−= 2` if `tgt < vel`; `s += vel` (`0x429232`–`0x429261`).

So while ridden the angle accelerates **2 units/tick²** toward a speed of `4 · relx` (the ramp, not the target, sets the speed beyond `|relx| ≈ 47`) and **never restores** (at `relx = 0` it freezes where it is); unridden it **rocks forever** between ±2300 with `vel` bouncing between ±50 (period 234 ticks, a creak every 117 [M]); the initial `vel = 50` makes the first swing go right.

**Beyond ± 80**: `t8c = 10` stops the claim for the next 9 ticks and the claim of the 10th tick sets it again while `|a| > 80` — a hero is **supported 1 tick in 10** (he falls off in practice; what the hero tick does with the gap is [H], Q93 d). The tilt keeps growing (`vel` is no longer pulled to the hero's target) until the unridden rule (±50) turns it round.

**Draw `0x429270`**: `0x40C270(E, 1000, trunc(s / −100), 0)` (unit/pivot [H]). Hit box = the unrotated box. No damage.

**Wake / despawn**: field 1 ⇒ window (160, 110); a despawn re-runs the init (`s := 0`, `vel := 50`).

#### §2.40.g The placements of section 0 [M]

Placement index (`gnmy`), `(x, y)`, flags, `p0`; the Generator-spawned loose tree is the only one with `0x2000`.

| Level | `Loose tree` (13) | `Seesaw tree` (6) | `Falling tree` (4) |
|---|---|---|---|
| 0.1 | #52 (5092, 402) `0x100` p0 48 · #53 (5427, 471) `0x100` 64 · #54 (5789, 411) `0x100` 48 · #61 (5144, 411) `0x101` 64 · #62 (5543, 470) `0x101` 64 · #63 (5519, 354) `0x101` 64 · #67 (5771, 291) `0x100` 48 | — | — |
| 0.2 | #30 (353, 255) `0x100` 64 · #31 (113, 316) `0x101` 64 · #32 (358, 375) `0x100` 64 · #33 (109, 438) `0x101` 64 · #34 (359, 498) `0x100` 64 · **#99 (4706, 296) `0x2100` 64**, spawned by `Generator` #100 (4914, 272) | #39 (802, 456) · #40 (1057, 423) · #41 (1298, 471) · #71 (3795, 472) · #72 (3594, 397) · #93 (4559, 429), all `0x100` | #45 (2243, 624) `0x100` **p0 45** · #47 (2204, 464) `0x101` **60** · #53 (2149, 272) `0x100` **−45** (`65491` as `u16`) · #73 (2995, 352) `0x100` **0** |

Reads as: 0.1's loose trees are boughs of 48 or 64 units reaching 127 px; 0.2's #30–#34 are a **staircase of alternating boughs** (right-facing at x ≈ 110, left-facing at x ≈ 355) climbing the first screen; three falling trees stand in a column at x ≈ 2150–2250 (y 624, 464, 272) — #45 falls to the right and comes to rest 45 units (15.8°) above flat (a ramp of slope 45/150 = 0.3), #47 falls to the left and rests 60 units (21.1°) above flat (slope 0.4), #53 to −45 (past flat: a downhill bridge, 0.3 down toward the tip), #73 falls flat (a level bridge). Seesaw placements have no parameters. Rest surfaces: `y − 1` for the seesaw and falling tree's `y − 6` (RECH) / `y − 5` (LINK) at `relx = 0`.

#### §2.40.h Known answers for synthetic tests [M by emulation; numbers only]

All series: entity at (1000, 300) with the boxes of §2.40.b as the *synthetic* clip boxes; **"fixed hero"** = hero feet x := `1000 + relx` before every tick (integer, fraction 0), feet y := the surface the handler claimed the previous tick (`300 + T + cb(relx)` at tick 1), grounded, state 0, plane 0, death timer 0, `kind` 0, so the claim succeeds every tick it is allowed and the hero's own x nudge is **not** applied (the handler still adds it to the hero's x16 — a unit test reads it from `hero.x16` and discards it). Tick 1 = the first update after init. Sound ids printed in decimal (`0x46` = 70, `0x47` = 71, `0x4B` = 75).

**Loose tree**, record 26 (`dir = 1`, flags `0x100`, `p0 = 64`, `limit = 64000`, box (−127, −1, 0, 7)); `s` at the **end** of tick *t*, surface claimed **in** tick *t*:

| relx | *t* = 1 | 2 | 3 | 4 | 5 | 10 | 20 | 40 | 60 | 100 | first tick `\|s\| ≥ 64000` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| −126 `s` | −1260 | −2520 | −3780 | −5040 | −6300 | −12600 | −25200 | −50400 | −64260 | −64260 | **51** |
| −126 surface | 296 | 297 | 298 | 299 | 301 | 307 | 319 | 345 | 360 | 360 | |
| −60 `s` | −600 | −1200 | −1800 | −2400 | −3000 | −6000 | −12000 | −24000 | −36000 | −60000 | **107** (`s` = −64200) |
| −60 surface | 298 | 298 | 299 | 299 | 299 | 299 | 302 | 308 | 314 | 326 | (150: `s` −64200, surface 328) |
| −10 `s` | −100 | −200 | −300 | −400 | −500 | −1000 | −2000 | −4000 | −6000 | −10000 | **640** (150: −15000 → 299; 300: −30000 → 301) |

`s(t) = −10 · |relx| · t` until `|s| ≥ limit`; first reach: relx −126 / −120 / −100 / −60 / −30 / −10 = **51 / 54 / 64 / 107 / 214 / 640**; −3 and −1 do not reach it within 800 ticks (relx = 0 is outside the box: no claim). `p0 = 48` (limit 48000): relx −100 → **48** (`s` −48000, surface 335), relx −60 → **80** (surface 320). Record 27 (`dir = 0`, flags `0x101`, box (0, −1, 127, 7)): the mirror — relx +10 / +30 / +60 / +100 / +120 / +126 → 640 / 214 / 107 / 64 / 54 / 51 with `s` positive and the same surfaces (relx 60: 298, 298, 299, 299, 299, 299, 302, 308, 314, 326, 328).
**Sound**: id 70 at tick 1 (first load); it is requested again only when the hero loads the bough again with `t8c < 0`: hero on 1…40, away 41…149, back 150 ⇒ ticks **1 and 150**; hero on 1…4, away 5…9, back 10 ⇒ **1 only** (`t8c` still 21); on 1…100, away 101…120, back 121 ⇒ **1 and 121**; away 1…100, then on ⇒ **101** (`t8c`: 101 → 30, 102 → 29, …). `t8c` while standing: 30, 29, …, 0 (tick 31 on) and stays 0; once the hero is off and `t8c = 0`, it becomes −1 the **next** tick. Release: `s` −24630 (on 1…40) → −23630, −22630, … (1000/tick) → 0 after 25 ticks; −2430 at tick 4 then away at 5: −1430, −430, 0 at tick 7.
**Callback table** (`cb` for `relx`: −127, −100, −60, −1, 0, 1, 60, 127): `dir = 1`, `s = 0`: −3, −2, −1, 0, 0, 0, 1, 3; `s = 1000`: −4, −3, −1, 0, 0, 0, 1, 4; `s = 32000`: −35, −28, −16, 0, 0, 0, 16, 35; `s = 64000`: −68, −54, −32, 0, 0, 0, 32, 68. `dir = 0`: `s = 0`: 3, 2, 1, 0, 0, 0, −1, −3; `s = 1000`: 2, 1, 0, 0, 0, 0, 0, −2; `s = 32000`: −29, −23, −14, 0, 0, 0, 14, 29; `s = 64000`: −62, −49, −29, 0, 0, 0, 29, 62. **Draw argument** `trunc(s / −1000)`: 0 at `s` −600, 24 at −24630, 64 at −64530. **Hero x push**: the x16 change of tick *t* is `4 · trunc(s / 10)` of the **new** `s` (the unit test reads it from `hero.x16`: relx −60, tick 1: `s = −600` ⇒ −240 units of 1/65536).

**Seesaw tree** (box (−89, −1, 84, 16); state `[s, vel, tgt, t8c, t90]`):
*Unridden* (S1): tick 1 `[50, 50, 50, 0, 29]` + **sound 71**, tick 2 `[100, 50, 50, 0, 28]`, tick 3 `[150, 50, 50, 0, 27]`, tick 34 `[1700, 50, 50, 0, 0]`, tick 35 `[1748, 48, −50, 0, 0]`, tick 36 `[1794, 46, −50, 0, 0]`, tick 37 `[1838, 44, −50, 0, 0]`; maxima `(58, 2300)`, `(292, 2300)`, `(526, 2300)`…, minima `(175, −2300)`, `(409, −2300)`…; **sound 71 at ticks 1, 117, 234, 351, 468, …** (period 117); the draw argument is 0, −1, −1, −2, −2 … −23 at the peak.
*Ridden, fixed hero* (the series is identical for every `relx ≤ −47` up to tick 118, because `vel` is limited by the ramp, not by `tgt`; likewise for every `relx ≥ 47` up to tick 69): relx −60 (`tgt = −240`): tick 1 `s 48, vel 48`; 2: 94/46; 3: 138/44; 4: 180/42; 5: 220/40; 6: 258/38; 8: 328/34; 10: 390/30; 15: 510/20; 20: 580/10; 30: 570/−10; 40: 360/−30; 60: −660/−70; 80: −2480/−110; 100: −5100/−150; **first lockout (`t8c := 10`) at tick 119** (relx −80, −60), 120 (−40), 155 (−20), 253 (−10), none in 300 ticks for −5, −1, 0, +1, +5; +10 → 203; +20 → 105; +40 → 71; +60, +80 → **70**; after it `t8c` runs 9, 8, …, 1 with `claimed = 0`, and at the next tick `claimed = 1`, `t8c := 10` again (period 10). relx +40 (`tgt = 160`): 1: 52/52; 2: 106/54; 3: 162/56; 4: 220/58; 5: 280/60; 6: 342/62; 8: 472/66; 10: 610/70; 15: 990/80; 20: 1420/90; 30: 2430/110; 40: 3640/130; 60: 6630/160 (the speed reaches the target 160 at tick 55). relx 0 (`tgt = 0`): `s` 48, 94, 138, 180, 220, 258, 328 (8), 390 (10), 510 (15), 580 (20), **600 from tick 30 on**, vel 0 (no restoring). relx +10 (`tgt = 40`): `s` 420 at 10, 820 at 20, 4020 at 100, 8020 at 200 (lockout at 203). relx −10 (`tgt = −40`): 390 at 10, 580 at 20, 570 at 30, 360 at 40, −420 at 60, −2020 at 100, −6020 at 200, lockout at 253.
*Left the seesaw*: on 1…30 at relx +40, away: tick 30 `[2430, 110, 164]`, 40 `[3420, 90, −50]`, 100 `[5160, −30, −50]`; sound 71 at ticks **205** and **322** (and 1).
**Callback table** (`cb` for `relx` −89, −40, −1, 0, 1, 40, 84): `s = 0` and `100`: all 0; `s = 1600`: −9, −4, 0, 0, 0, 4, 8; `s = 8000`: −47, −21, 0, 0, 0, 21, 44; `s = 8100` / `8200`: −48, −21, 0, 0, 0, 21, 45.

**Falling tree** (box `TREE` while upright; `end = p0 · 100`):
*Init* (`flags 0x100`, p0 45): `[angle, vel, end, flag, done, t94] = [25600, 0, 4500, 0, 0, 0]`, `+0x62 = 2`, `+0x4C = 1`, clip `TREE`; `flags 0x101` has flag 1; p0 60 / −45 / 0 ⇒ end 6000 / −4500 / 0. Persistent bit set ⇒ `[end, 100, end, flag, 0, 0]`.
*Push stage* (hero at `relx −18`, grounded, `vx = +1.0`, every tick; relx −23…−17 all behave the same): tick 1 `[25598, 2, 0, 0, 0, 60]` + **sound 71**; 20: `[25180, 40]`; 40: `[23960, 80]`; **50: `[23050, 100]`** (stage 1 ends); 51: `[22947, 103]` (stage 2: clip `RECH` — `LINK` for flag 1 — and `0x4136B0`, callback `−53` at relx 100); 60: 21885/130; 80: 18655/190; 100: 14225/250; 120: 8595/310; 140: 1765/370; **145: `[0, 385, 0, 0, 1]` — done, sound 75 and `0x59E93C := 10`** (p0 = 0). Totals with the push-then-walk-away hero: p0 45 → **133** ticks, 60 → **129**, −45 → **156**, 0 → **145** (50 push + 83/79/106/95 fall). `t94`: 60 at tick 1, 41 at 20, 21 at 40, 10 at 51, 1 at 60, 0 from 61: it counts down whether or not the hero pushes, and **the sound repeats at the first pushing tick with `t94 = 0`** (pushing 1…20, idle 21…50, pushing from 51: sounds at ticks **1 and 61**, `[vel 62, angle 24608]` at tick 61; vel 100 / angle 23050 at tick 80, fall done at tick **175**, sounds 71, 71, 75).
*No progress*: hero on the right at `relx +8` with `vx = −1.0`; airborne hero pushing; `vx = 0`; **pushing 25 or 49 ticks then stopping**: `vel` 50 / 98 and `angle` 24950 / 23150 are **kept** (no fall in 400 ticks); pushing in blocks of 10 ticks with 5 idle between: `vel` 20, 40, 60, …, `angle` 25490, 25180, 24670 after 10, 20, 30 ticks of push.
*Callback* (`end = 4500`, flag 0, RECH, after landing): `cb(relx)` for relx −110, −60, −20, 0, 20, 60, 100, 120: 33, 18, 6, 0, −6, −18, −30, −36 (the box is (−14, 123): claims only for relx −13 … 122; surface 294, 288, 276, 264, 258 at relx 0, 20, 60, 100, 120); flag 1 (LINK box (−118, 13)): −33, −18, −6, 0, 6, 18, 30, 36 (surface 262, 277, 289, 295 at relx −110, −60, −20, 0). `end = 6000`, flag 0: `cb` 44, 24, 8, 0, −8, −24, −40, −48 (surface 294, 286, 270, 254, 246 at relx 0, 20, 60, 100, 120); flag 1: −44, −24, −8, 0, 8, 24, 40, 48 (surface 251, 271, 287, 295 at relx −110, −60, −20, 0). `end = −4500`, flag 0: surface 300, 312, 324, 330 at relx 20, 60, 100, 120. `end = 0`: surface 294 (flag 0, RECH, T −6) / 295 (flag 1, LINK, T −5) everywhere inside the box. During the fall `cb(100) = −53` while `angle ≥ 8000` (up to tick ~125), −32 at tick 131 (4987), −8 at 141 (1392), 0 at 145.
*Claim edges* (RECH after landing, standing hero): claimed for relx −13 … 122; at relx −14 (box left) **not claimed but the side zone fires** (`0x59F1FC ≠ 0`, `o = 14`, state `0x200000`); relx 123, 124 neither. LINK: claimed −117 … 12; −118 side zone (`o = 118`); 13, 14 nothing.
*Re-born fallen* (node bit set): tick 1 `[end, 103, end, flag, 1, 0]` — done at tick 1, **sound 75 at tick 1, `0x59E93C` stays 0**; draw argument −256 / +256 (p0 0), −211 / +211 (p0 45).
*Draw argument* at angle 25600 / 23050 / `end` (flag 0): 0 / −26 / `end`-dependent (−256 for 0, −211 for 4500, −196 for 6000, −301 for −4500); flag 1 the negatives.
*Side branch of `0x4136B0`* (hero at feet y = 300, i.e. below the top, grounded; the facing bit is `0x08`; `vx` any of +1.0, −1.0, 0): **RECH** (box −14 … 123): facing right (bit clear) ⇒ armed for relx −14 … −1 with `o = +14`, facing left (bit set) ⇒ armed for relx 0 … 123 with `o = −123`; relx −15 and 124 never. **LINK** (box −118 … 13): facing right ⇒ relx −118 … −1, `o = +118`; facing left ⇒ relx 0 … 13, `o = −13`. Armed ⇒ `0x59F1FC ≠ 0`, state `0x200000` set, first tick `vx` 65536 → 4096 and the second tick keeps it (no second division); return value 0, never claimed. **Airborne** (`vy` ±1.0): armed in both halves with the same `o`, `vx` not divided.
*Side branch of `0x4131C0`* (the upright TREE box (−7, 3), grounded, vertical range `E.y − 119 ≤ hy ≤ E.y + 30`): `vx = +1.0` ⇒ relx −23 … −17 (`o = 23`) and 9 … 15 (`o = −19`); `vx = −1.0` ⇒ relx −16 … −13 (`o = 23`) and 16 … 19 (`o = −19`); `vx = 0` never; the return value is 1 (grounded) and a hit writes bit `0x08` as §2.40.c.

#### §2.40.i Corrections to earlier sections

1. **§2.39.b (rows `0x4136B0` / `0x4131C0`), §2.39.k (e)**: the two routines are now read in full (§2.40.c); the `a2 ≠ 0` head-band branch of `0x4131C0` is unused by the trees (still [H]).
2. **§2.39.d step 2 and §2.39.k (g)** ("`vx = 1` is a frozen-x sentinel; no writer found"): **the Falling tree's init writes it** (`0x429323`), and `0x4131C0` treats |`vx`| = 1 as 0, `0x411306` treats it as "the object does not move, the hero is moved instead" (§2.40.c).
3. **§2.31.d** ("three writers at `0x42125F`–`0x4212A1` and `0x429485`, roles [H]"): `0x429485` is the **Falling tree's persistent "fallen" bit** (bit 8 of the node word `+0x14`, byte `+0x15` bit 0), set at the landing and tested at init (§2.40.e); it survives a death and is cleared by the level-load rescan. The other two writers stay open.
4. **§2.11.f step 7** ("who sets the camera shake `0x59E93C` was not traced"): **the Falling tree sets it to 10 at its landing** (`0x429475`, the first landing of that placement); a second writer, `0x4298C0`, sets it to 6 (the `Ballon`'s bomb, `0x429840`; not this card). `engine/state.py` documents "no source in L1": there is none in 0.0, one in 0.2.
5. **§2.39.i 4 / FL18**: the `Jumppad`'s `0x433F20` callback is the same kind of callback as the trees' (`cb(E, relx)`, §2.39.b) — nothing to change.
6. **`docs/research/data/first-world-census.csv`** lists the three names as "unmapped": still true until S0-07 / S0-08 (a census-regression card would flip them to modelled).

#### §2.40.j Builder list

**S0-07 — `Loose tree` + `Falling tree`** (one card; needs the S0-05 foundation `engine/platforms.py`, PR #207: merge it first):

B0. **Synthetic fixtures only**: the numbers of §2.40.h with the boxes of §2.40.b as test constants; no game bytes; the real `NMY` boxes come from the user's install at run time (`anim_nmy`), as for the `Mega platform`.
B1. **The foundation additions** (`engine/platforms.py`): (a) the surface callback `cb(E, relx)` argument of the claim (the `Jumppad`'s is the same); (b) **`claim_box()` = `0x4136B0`**: the claim with the inclusive window and the side branch of §2.40.c (arming `pushed` and `push_offset`, `|0x200000|`, the first-contact `vx /= 16`); (c) **`solid_box()` = `0x4131C0(E, 0, 0)`** (the 16-px reach, the vx-direction rule, the quirk windows, the return value); (d) the **hero's resolution** of a pushed object in `step_player` (§2.40.c: `PUSH` row, rising knock-down, airborne slide 2 px/tick, grounded stop with the sentinel, the pushed-object kind `E.vx = 0` is left to `Pile`/`Wall`, out of scope) — **before** touching `step_player`, check which of these the `Jumppad` port already has.
B2. **`engine/trees.py` — Loose tree** (§2.40.d): `new_loose_trees(level)` from placements with role `Loose tree` (add the role; records 26/27 by the placement's record), init, update (order: timer, claim, **sound at `t8c < 0`**, sag, x push, release), callback, the rotated draw (`−s/1000`, reuse the Moneybag's rotated blit, `engine/moneybag.py`; sign/pivot [H], Q93 b), wake window by `node+0x12` (field 1 ⇒ (160, 110)), `Generator`-spawn of #99 (§2.12.b, as the Mega platform), despawn = re-init.
B3. **`engine/trees.py` — Falling tree** (§2.40.e): init (incl. `+0x62 := 2`, the sentinel, the persistent node bit; add a per-placement `fallen` bit that **survives death and despawn** and is cleared at level load — as the pots' `persist_bit`), stage 1 (push), stage 2, the callback, clip switch (`RECH`/`LINK` boxes), the draw (TREE rotated by `0x100 − a` / `a − 0x100`), the two sounds (ids 71 and 75 → the engine's sound ids for `0x47`, `0x4B`; `engine/sound.py`), **the camera shake** (`state.shake := 10` at the first landing; `docs`: the shake effect itself is §2.11.f step 7, which `engine/state.py` does not implement yet: implement it only if the card owner agrees, else store the counter and mark [H] in the PR).
B4. **Tests (synthetic)**: the tables of §2.40.h (Loose: `s(t)`, surfaces, first-reach ticks, sound ticks, release, callback table; Falling: init, push stage with `n(n + 1)`, 133/129/156/145 total ticks, kept lean, no progress cases, callbacks, claim edges, re-born fallen, side branch); mutation checks, each must fail a test: drop the 30-tick lock, swap `dir`, use `limit ≥` for `>`, apply the push before the claim, drop the kept lean, make the inclusive window strict, drop the persistent bit, clamp at 80 → 100. A `realgame` test: the 13 + 4 placements decode to §2.40.g's table, and a frame of 0.2 at the first screen shows the staircase of boughs.
B5. **Not in S0-07**: the Seesaw (S0-08); the pushed-object kind (`E.vx = 0`, `Pile`); `a2 ≠ 0` of `0x4131C0`; any change of the default or `--authentic` look at 320; widescreen: every window is relative to `state.view_w`, never a literal 320.

**S0-08 — `Seesaw tree`** (one card, small):

C0. Fixtures only (§2.40.h); the `engine/platforms.py` claim with the callback; **no new contact routine** (the claim is `0x413510`).
C1. **`engine/seesaw.py`**: init, the tick of §2.40.f in its exact order (sound/`t90`, `t8c`, claim only if `t8c = 0`, `tgt`, hero x push `4 · s`, lockout `|a| > 80`, unridden `±50` rule with the dead band, ramp ±2, `s += vel`), callback, rotated draw (`−s/100`), `new_seesaws(level)` for the six placements (no parameters), wake window (160, 110) by the node field, despawn = re-init (`vel` := 50).
C2. **Tests**: S1/S2/S3/S5 of §2.40.h; mutation checks: swap the `tgt` sign, `>` for `≥` in the lockout, advance `s` before the claim, drop the dead band, `t90` 30 → 0. A `realgame` test: the six placements; a frame with the rocking seesaw.
C3. **Not in S0-08**: the hero's behaviour when the seesaw drops him (the §2.39 hook decides; document in the PR what `play` shows and compare with Q93 d).

#### §2.40.k What stays open (Q93)

(a) **Runtime**: nothing here was observed in a running `LOMAX.EXE` or in `play`; [M] is emulation of the three handlers and of `0x413510` / `0x4131C0` / `0x4136B0` with a synthetic hero (fixed x, feet y following the claim). The hero's own tick (the resolution `0x411174`, the claim's rider bookkeeping after an unclaimed tick, the sliding while `x16` is nudged) is [V by reading] only; a recording of 0.2's first screen (the boughs) and of the falling trees would settle it. (b) The **rotation** argument of `0x40C270`: unit 1/1024 of a turn is [V] (`and ax, 0x3FF`, §2.18 / §2.19), pivot = the placement point and the sign (positive = counter-clockwise on screen) are [H], derived from the agreement of the three callbacks; the blit `0x40CD39`–`0x40CE52` is not read. (c) The **quirk windows** of `0x4131C0` (a hero at `relx` 9…15 moving right is "pushing" the upright trunk with `o = −19`): whether play can reach them. (d) **The seesaw tipped beyond ± 81**: the 1-in-10 support leaves the hero's reaction to the hero tick — what he does (fall? slide?) is [H]. (e) The **`PUSH` pose and sound** while pushing the falling tree: that row 8 is chosen is [V], that the animation looks like a push is not seen. (f) The **box asymmetry** of `LINK` (−118, −5, 13, 11, 16 px thick) against `RECH` (−14, −6, 123, 36, 42 px) — read as data; whether the left ramp is really that thin. (g) What the `Generator`'s `p0 = 0` of #100 means for the loose tree #99's spawn (the generic one-shot rule is §2.12.b). (h) Whether a **respawn after death** inside the despawn window re-runs the init of the trees that stayed alive (they do not: only released entities re-run it) — the fallen bit is the only persistence [V]. (i) The `Ballon` (`0x429720`, 0.1) sits between the Loose tree and the Mega platform in the executable and is **not** one of the three; its bomb (`0x429840`) writes the shake counter too. (j) A claim on a Falling tree that is still upright is impossible [V: `0x4131C0` has no top]; what a hero landing on its top does (falls past it) is [H].

### 2.41 `Water` and `Vissekop`: the water level, the breath, the splashes, and the swimming fish that is a platform (2026-12-19, S0-09)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md), card S0-09; names `Water` and `Vissekop` of [`roadmap/50`](roadmap/50-first-world-estimate.md) §5.1) by the same read-only pass as §2.39/§2.40: an `objdump` listing of `LOMAX.EXE` (outside the repository) read over `0x4317F0`–`0x432172` (the `Water` handler: init, update, draw, splash helper; the next handler starts at `0x432180`), `0x428760`–`0x428AA0` (the `Vissekop` handler and its two children; the helper `0x428430` ahead of it is the bubble spawner both it and the hero call) and `0x431700`–`0x4317ED` (the splash child `SPL4`), plus the hero-side readers of the water state (`0x40F97A`, `0x40FA23`, `0x4100FE`–`0x4101B4`, `0x410584`–`0x410726`, `0x410B0A`–`0x410BF5`, `0x410DE2`–`0x410E19`, `0x411651`–`0x4116C9`, `0x412E80`–`0x412F46`), the blit queue `0x40AA70`/`0x40AAA0`/`0x40A510`, and the clip machinery of §2.6.2. The real handlers were run under Unicorn with the **real** clip machinery (`0x416140`, `0x4161B0`, `0x416210`, `0x4163A0`) fed real clip structures built from `MEDIEVAL.WLD`'s `NMY` records; stubbed and logged: the sound call, entity creation (`0x4129B0`/`0x412800`), the random source, the pool allocator, the blit queue, the wall and landing probes. Nothing from the EXE or the data is stored in the repository: the numbers below are integers.

**Reproduce** (scratch scripts outside the repository in `artifacts/s0-09/`, not committed; they read the EXE and the `.WLD` only at run time and write none of their bytes):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/s009/dis.txt
python3 -I r.py 4317f0 432180        # address-range reader over dis.txt (Water); 428760 428ab0 (Vissekop); 428430 428760 (its helpers)
PYTHONPATH=src python3 m1.py         # NMY records 29 / 32 (clips, boxes, art) and the placements of 0.1 / 0.2 / 0.3
python3 viss3.py; python3 viss4.py  # the real Vissekop update (emu9.py = the Unicorn harness): idle bob, step-on, wall, the five placements -> viss_answers.txt, viss_placements.txt
python3 water1.py; python3 water2.py; python3 water3.py; python3 water4.py; python3 water5.py; python3 water6.py; python3 child.py
                                     # init fields, the 24 draw calls, the hero part vs an independent port (6000 cases: DIFFS 0), the entity loop vs a port
                                     # (5000 cases: DIFFS 0), a stub-hero trace, known answers, the children -> water_*_answers.txt, child_answers.txt
```

#### §2.41.a Verdict

1. **`Water` (`0x4317F0`, name index 81, record 32, 0 placement parameters) is not a hazard object that is looked up by the hero: it is the water level of the whole sub-level, a full-width animated overlay, and the hero's drowning logic.** One placement per sub-level (0.2: one, 0.3: one; both flag `0x4000`, "spawn at level build") publishes its y as the global **water surface `0x59F1C4`** (the placement's y − 20), draws three layers across the whole view (wave crest behind the playfield tiles, a second crest and a translucent body in front of the hero) and every tick (a) captures the hero when his feet are ≥ 32 px below the surface, (b) makes entities flagged `0x80000` splash and sink, (c) spawns the splash entities. It has **no clip box and no contact** with anything.
2. **What it takes from the hero** is control, not health: the moment the hero falls to ≥ 32 px below the surface (vy ≥ 0, alive) he gets state `0x201`, `vx := 0`, `vy := 0`, his input is cleared every tick, and a **breath counter `0x59E95C`** (120 at a landing and at a level build) runs down one per tick; the only thing the hero can do is **jump** (held Jump with the input lock clear: `vy := −4.0`, hold counter `0xB000`, sound `0x16`, state `0x201` → `0x3`), which also sets the breath to 0, so a hero who leaves the water and falls back in **before landing** goes straight to the drowning branch. At breath 0 the input stays locked for good (`0x59F174 := 1`) and the hero sinks (`vy := +0.25` every tick) until the existing pit rule of §2.10.d kills him (30 px below the view's bottom). **No life is taken by the object itself.**
3. **`Vissekop` (`0x428760`, name index 58, record 29) is not an enemy.** It has neither `0x20` (harms the hero) nor `0x10000` (can be hit): the hero's contact loop skips it, a helmet passes it, it cannot be killed and drops nothing. It is a **swimming platform** (`0x413510`, §2.39): a fish that floats at the surface, **sinks 12 px when stepped on, then swims 101 px (one placement flag decides the direction) while its speed bleeds away by 0.0195 px/tick, then dives for good** (0.375 px/tick), trailing bubbles and splashes. It is a one-shot: after the first step-on it never reacts again until it is despawned and re-born. Roadmap 53's "0.2's last enemy" is wrong (§2.41.k).
4. **The surface is a global.** `Vissekop`'s init reads `0x59F1C4` (its y := surface + 26, the placement's own y is ignored); the level build resets the global to `0x4E20` = 20000 (`0x40F97A`: "no water"), `Water`'s init sets it. **`Water` must therefore be spawned before any `Vissekop`** (it is: flag `0x4000` is spawned at level build, `Vissekop` by the window).
5. **Draw order:** `WAV1` (wave crest) and `BACK` (a 0.75-parallax body) at plane depth − 10 (**behind** the playfield tiles), `WAV2` (second crest) and `WAV3` (the body, the **only blended layer**) at plane depth + 14 (**in front of** the hero at depth +6): the hero in the water is drawn *under* the front layers.
6. **Builder list** (§2.41.l): S0-10 (`Water` + hero water state + the `Finish` lift of §2.38.h) and S0-11 (`Vissekop`).

#### §2.41.b Identity, records, clips, boxes and art [V; M for the records]

`W_A` flags word, `K = (W_A >> 4) & 0xF` (§2.5); boxes are the four `s16` after the clip's rate word (§2.39.b). Both records are in `MEDIEVAL.WLD`'s `NMY`; a `Water` record also exists in the other worlds' files (not read).

| NMY record | Name | `W_A` | `K` | Handler: init / update / draw | Clips (poses · rate): box (L, T, R, B) · art (sprite id, size, palette slot) |
|---|---|---|---|---|---|
| 29 | `Vissekop` | `0x01` | 0 | `0x428760` / `0x4287E0` / default | `VIS ` (5 poses, 7 keyframes · 64): (−19, −27, 16, −3); poses 56×55, 64×40, 80×24, 80×24, 64×40 (sprite id 35; id 242 is the attachment keyframe of §2.6.2 d), slot 7 — `BUB ` (5 · 72, replaced by 32 at run time): 8×8, 12×10, 16×14, 16×16, 20×16 (id 36), slot 7 |
| 32 | `Water` | `0x00` | 0 | `0x4317F0` / `0x431A20` / `0x431D80` | `WAV1` (12 poses · 64; id 46), 68 wide × 21–25, dy −18, −17, −18, −19, −21, −22, −22, −22, −21, −21, −20, −19, slot 5 — `WAV2` (12 · 64; id 47), 68 × 21–28, dy −12, −11, −8, −5, −7, −7, −6, −5, −8, −12, −12, −12, slot 5 — `WAV3` (1; id 48) 68 × 49, dy 5, slot 5 — `BACK` (1; id 55) 68 × 49, dy 5, **slot 6** — `SPL2` (15 poses incl. two empty · 64; id 49), `SPLA` (15 poses, 21 keyframes · 64; ids 50, 51), `SPL3` (5; id 52, unused by the code read), `SPL4` (8 · 76; id 53), `BUBL` (2 · 64; id 54, 8×8 and 12×10), slot 5 (`BUBL`: 7) |

All other clip words are the filler (−20, −20, 20, 10) of §2.40.b; `Water`'s clips have **no box** (the filler is never read). Key: the **pose count** is the number of keyframes with flag `0x80` (§2.6.2), e.g. `SPLA` 21 keyframes → 15 poses. The keyframe flag words are `0x580` (the crests, `WAV3`, `SPLx`), `0x680` (`BACK`), `0x780` (`VIS `, `BUBL`, `BUB `) and `0x701` for the attachment keyframes.

#### §2.41.c Placements, parameters, wake window [M for the data, V for the rule]

| Sub-level | Name | x, y (placement) | Flags | Entity y |
|---|---|---|---|---|
| 0.2 (5152 × 704) | `Water` | (125, 689) | `0x4000` | **669** (= y − 20); the surface `0x59F1C4` = 669 (35 px above the map's bottom) |
| 0.2 | `Vissekop` × 5 | (2878, 682), (3028, 681), (3576, 684), (4249, 670), (4480, 669) | all `0x0000` (not mirrored: swim right) | **695** = 669 + 26 for all five (the placement y is overwritten) |
| 0.3 (6400 × 368) | `Water` | (6, 334) | `0x4000` | 314 (not section 0's card; recorded for the census) |

No placement carries parameters (`K` = 0). **Flags**: `Water` bit `0x4000` → spawned at level build (§2.12.a); bit 0 → `+0x11C` := 1, a second pair of crests (§2.41.g, unplaced in section 0 [H]). `Vissekop` bit 0 → mirrored (`+0x58 |= 8`), which makes it swim **left** (`0x42878E`–`0x428794`, `0x4289A1`).
**Wake windows**: `Water` sets `+0x62` := 3 (`0x431865`) = never released by the despawn window (§2.13.f: classes 0–2 only); the 5 fish keep the placement's 2-bit field (0 here) → spawn window (80, 80) beyond the camera, despawn at the same margin, **and re-born at their home position when they re-enter** (the placement's spawned bit is cleared by the release, `0x412C2E`), which re-arms the one-shot. A fish that dives leaves the despawn window at y > camera bottom + 80 (704 + 80 = 784 in 0.2 [derived]), i.e. ≈ 235 ticks after the dive starts.

#### §2.41.d `Water` init (`0x4317F0`–`0x431A13`) [V; M]

1. `e := 0x412B50(placement entity)` — the entity is **re-created in a dynamic slot**: `0x4129B0(old, 0)` clones record, x, y, plane, `+0x60`, `+0x62`, `+0x74` and **zeroes the flags `+0x58`**, the clone takes over the placement back-pointer `+0x4`, and the old one is released with `0x412C50` (release **without** clearing the placement's spawned bit, unlike `0x412B80`) (`0x412B50`–`0x412B7B`). Consequences: **flags `+0x58` = 0** and the update runs **after** every placement entity (platforms, fish) in the same tick (slot banks in order, §2.39.c; the dynamic bank is slots 66+).
2. `blk := 0x412D10(e)` — one block of the 32-block global pool (264 bytes, bitmask `0x52C5AC`; the block is chained at `e+0xC`); **if the pool is full the handler releases itself** (`0x412B80`) and nothing exists (`0x431811`–`0x43181E`). The block keeps the per-pose copies of the layer pointers (below).
3. Fields: `+0x80` := blk, `+0x84` := 0 (**tick counter**), `+0xF8` := 0 (**splash cooldown**), `+0xEC` := 0 (not read by the code read), **`+0xE8` := 138 (`0x8A`, the blend byte of `WAV3`)**, `+0x11C` := `placement flags & 1`, `+0x62` := 3, **`+0x40` −= 20** (the surface), `+0x74` := 1 (meaning [H], copied by `0x4129B0`), update `+0x18` := `0x431A20`, draw `+0x1C` := `0x431D80` (`0x43182A`–`0x431888`).
4. **Layer cache** (`0x43188F`–`0x431A05`): clip `WAV1`, `+0x60` := 10, `key1 := 0x416920(e) << 24` (+`0x114`); for each of its 12 poses (`0x4163A0`, `+0x6A += 0x100`): pointer → `e+0x88+8i`, keyframe flags `0x59F1E8` → `e+0x8C+8i`, dy `0x59F16C` → the block (`0x4318D2`–`0x431913`). Clip `BACK`: pointer `+0xFC`, `+0x100` := `key1 | flags` (`0x431915`–`0x431948`; if the clip does not resolve `+0xFC` := −1 and nothing is drawn). Clip `WAV2`, `+0x60` := 5, `key2` (+`0x118`); 12 poses → the block (`0x431954`–`0x4319C8`). Clip `WAV3`: pointer `+0xF0`, `+0xF4` := `key2 | flags | 0xA0000` (`0x4319CE`–`0x4319FF`). With plane 0 of depth 144 [V rule §2.11.a, plane list per sub-level not read]: `key1` = 144 − 10 = **134**, `key2` = 144 + 14 = **158** (`0x416920`: for `+0x60` ≥ 8 it returns plane depth − `+0x60`; for 5 it adds the table `0x464B48[5]` = 14).
5. **Publishes the surface**: `0x59F1C4 := e.y` (`0x431A05`–`0x431A0A`) and again at the start of every update (`0x431A30`–`0x431A33`). The clip left selected is `WAV3`.

#### §2.41.e The update, part 1: the entities that float and splash (`0x431A33`–`0x431AF1`) [V; M]

For every entity of slot bank 0 (mask `0x52C5A0`, slots 0–32) and bank 1 (mask `0x59E768`, slots 33–65) whose `+0x58` has **`0x80000`** (a flag set by the coin item `0x42C240` (`0x42C2D5`), the pot's item (`0x42C483`), the pot's lid (`0x42C0FC`), the freed lemming `0x42CD00` (`0x42CD69`), the hero-made `BUI2` entity of `0x428550` (`0x4285CE`: a platform with its own update `0x428640` that calls `0x413510`; what creates it is unread), and other handlers (`0x4215CB`, `0x42619D`, `0x4249F9` = the `Thief`'s `0x90000`, §2.12.b); **the dynamic bank 66+ is not scanned**): with `S` = the surface, `nxt := high word of (+0x48 + vy)` (the next integer y), `y` = `+0x40`:

1. `S < nxt` **and** `y ≤ S` → splash at the entity (§2.41.h): **falling in**;
2. else `nxt − 16 < S` **and** `y − 16 ≥ S` → splash: **rising out** (the point 16 px above the entity crosses the surface);
3. else `vy > 0.25` **and** `S + 32 < nxt` → `vx := 0`, `vy := +0.5`: **a sink speed limit** (fast fallers are slowed to 0.5 px/tick once 32 px below the surface; slower ones are untouched).

There is no cooldown here: an entity splashes on every crossing tick. A flagged entity in water otherwise falls under its own handler's gravity (nothing else is written). Checked against an independent port over 5,000 random cases (**DIFFS 0**, `water4.py`); known answers (feet integer, `vy` in px/tick, `S` = 669): (y 669, vy 1.0) splash; (669, 0.5) none (`nxt` 669); (668, 2.0) splash; (685, −1.0) splash (rising out); (686, −1.0) none; (702, 1.0) → vy 0.5 and vx 0; (702, 0.5) → vx 0 (vy is already 0.5); (701, 0.5) none; (700, 0.25) none.

#### §2.41.f The update, part 2: the hero (`0x431AF1`–`0x431D71`) [V; M; port DIFFS 0 over 6,000 cases]

Order: `+0xF8` −= 1 (if > 0), `+0x84` += 1 (`0x431AF1`–`0x431B06`); **return at once if the hero has state `0x20000`** (the helicopter row, `0x431B0C`–`0x431B18`). `P` = the predicted feet `0x59C710`, `Y0` = the hero's y at the tick start `0x52C6CC`, `cd` = `+0xF8`. Hero airborne = state bit `0x1`:

| Block | Condition | Effect | VA |
|---|---|---|---|
| 1 splash in | airborne, `P > S`, `Y0 ≤ S`, `cd = 0` | splash at the hero, `cd := 30` | `0x431B1E`–`0x431B5A` |
| 2 splash at 16 | airborne, `P − 16 > S`, `Y0 − 16 ≤ S`, `cd = 0` | splash, `cd := 30` | `0x431B5D`–`0x431BA7` |
| 3 splash out | airborne, `P − 18 ≤ S`, `Y0 − 16 ≥ S` | splash if `cd = 0` (`cd := 30`), **and `0x59E95C` := 0 whether or not it splashed** | `0x431BAA`–`0x431BF3` |
| terminal speed | `vy > 3.0` and `S + 24 < P` | `vy := 3.0` | `0x431BFD`–`0x431C1D` |
| **capture** | `vy ≥ 0`, hero `y` (integer, `0x59F240`) ≥ `S + 32`, death timer `0x59C708` = 0 | `vx := 0`; `0x59E94C` := −1; hurt timer `0x59E938` > 0 → **negated** (the stun that clears input ends, the invulnerability stays); state := `(state & ~0x400) | 0x201` | `0x431C22`–`0x431C93` |

After a capture, with `B` = the breath `0x59E95C` as it was **before** this tick:

* **`B = 0` (drowning)**: `vy := +0.25`, `0x52C52C := 1`, **`0x59F174 := 1`** (input stays locked; the flag is re-derived every tick from `0x59F174`, §2.20 "Input lock", so it is permanent until the level is rebuilt: `0x40FA55`) (`0x431D54`–`0x431D6D`);
* **Jump held** (`0x4777CC & word 0x464434`, the held word, not the pressed one) **and `0x52C52C` = 0**: `vy := −4.0`, `0x59E94C := 0xB000`, `B := 0`, state `|= 3` then `&= ~0x200` (→ `0x3`: airborne, straight-jump kind), `0x59F164` := 0, `0x498F70` := 0, jump lockout `0x59E764` := 10, sound `0x16` (`HUP`, not positional), return (`0x431C9D`–`0x431D0E`). **Holding Jump while falling in therefore bounces the hero out on the capture tick.** The hero's own jump code does the same for a press during the water state (`0x410603`–`0x4106B9`, §2.17.f: this is the `0xB000` kind that §2.17.f left "named, not traced") — both set `B := 0` and the counter `0xB000` (a higher launch than the ground's `0x9800`);
* else: `B −= 1`, `vy := 0`, **`0x52C52C := 1`** (the hero's input is zeroed for his tick, `0x40FBE7`–`0x40FBF8`: pressed and held words), and if the hero's integer y > `S + 32` it is set to `S + 32` with the 16.16 y := `(S + 32) << 16` (`0x431D11`–`0x431D4B`).

The vertical motion afterwards is the hero tick's, **read, not emulated**: gravity `+0.375` is added first (`0x410B0A`–`0x410BC2`, airborne, lockout 0) and `y += vy` follows (`0x410BED`), so a captured hero creeps `0.375` px per tick and is pulled back by the clamp: his integer y is `701, 701, 702, 701, 701, 702 …` (S + 32, S + 32, S + 33; 3-tick period) [derived, stub trace `water5.py`]; during drowning each tick moves him `0.25 + 0.375 = 0.625` px.

**State `0x200` is cleared only by the jump above, by a death without helmet (`0x412E9F`) and by the level reset (`0x40E418`)**: a landing clears `0x1`, `0x400`, `0x400000` only (`0x410E19`: `and ecx, 0xFFBFFBFE`) — and **resets the breath to 120** (`0x410DF3`, with the landing sound `0x0C`; also `0x40FA23` at the level build). While `0x200` is set the hero's other readers are: the selector row 6 (clip `DROW`, set-if-different, `0x411651`–`0x41166A`), the **bubbles** (`0x428430(hero)` every 8th tick of `0x52C564`, §2.41.h), the **sounds** (`0x15` `HELP2` when `B` is 100, 60 or 20; when `B` = 0 sound `0x08` `DROWN` every 64th tick: `0x411683`–`0x4116C9`), the **pit rule** (§2.10.d: the branch `0x41011A` threshold is feet − camera top > 240 + 30 = 270, strict, and takes the life at once), the **hurt routine** (knockback skipped and the `−5.0` vy of the helmet hurt skipped, `0x412F0F`–`0x412F23`; a hurt without helmet clears `0x200`, `0x412E9F`) and the **platform claim** (step 13 of §2.39.d: refused while `0x200` and the platform is moving down).

Known answers (state 1, `S` = 669, entity pass of one tick; `water6.py`): y 665 vy 3.0 → none; y 666 vy 3.0 → splash (block 1), `cd` 30, sound `0x2C`; y 669 vy 0 → splash; y 670 vy 3.0 → none; y 684 vy 3.0 → splash (block 2); y 686 vy 3.0 → none; y 685 vy −4.0 → splash, **breath := 0** (block 3); y 691 vy −4.0 → none; y 689 vy 5.0 → vy 3.0; y 700 vy 0 → no capture; **y 701 vy 0 → capture** (state `0x201`, breath 119, `0x52C52C` = 1, `0x59E94C` = −1); y 701 vy −1/65536 → none; y 702 vy 3.0 → capture, y := 701; y 666 vy 3.0 with `cd` = 5 → no splash, `cd` 4; death timer 300 → no capture; state `0x20000` → nothing; jump held and lock 0 → state `0x3`, vy −4.0, breath 0, sound `0x16`; jump held and lock 1 → plain capture; breath 0 → vy +0.25, `0x59F174` = 1. **Stub-hero trace** (hero tick = gravity + `y += vy` only; fall from y 569, no input): first splash tick 25, capture tick 32 (y 701), breath 0 at tick 151, **death at tick 204 = capture + 172** (119 ticks of breath, then 53 ticks of sinking from 702 to 735 against camera top 464) [derived]; holding Jump from the start: bounce at tick 32, and the fall back into the water goes straight to drowning (breath 0), death at tick 112.

#### §2.41.g The draw (`0x431D80`–`0x4320D6`) [V; M for the 24 calls]

`+0x1C` is called once per frame for the entity; it queues **24 blits** `0x40AA70(0, sprite, x, y, key | flags, 20000)` (top-left coordinates: `0x40AAA0` adds no sprite-header offset, no `+0x10`/`+0x12` read in `0x40AAA0`–`0x40B000` [V by scan]). With `p` = `(+0x84 >> 2) mod 12` (the pose index, one pose per 4 ticks, a 48-tick cycle), `(sx, sy)` = the scroll of the entity's plane record (`0x49B884`/`0x49B888` + `0x9C·plane`, §2.11.a), `x0` = `−(sx & 63)`:

| Order | Layer | Per column `k = 0 … 5` (6 columns, 64 px apart) | Depth key | Flags |
|---|---|---|---|---|
| 1 | `WAV1` pose `p` | x = `x0 + 64k`, y = `S − sy + dy1[p]` | 134 | `0x580` |
| 2 | `WAV2` pose `p` | x = `x0 + 64k`, y = `S − sy + dy2[p]` | 158 | `0x580` |
| (1, 2 alternate per column: the pair for `k = 0`, then `k = 1`, …) | | | | |
| 3 | `WAV3` | x = `x0 + 64k`, y = **`S − sy + 6`** | 158 | `0x580` with bits 16–23 := **`+0xE8` = 0x8A** (`0x431FDA`–`0x431FF1`) |
| 4 | `BACK` | x = `−((sx · 75 / 100) & 63) + 64k` (C division, toward 0), y = `S − sy + 6` | 134 | `0x680` |

Since the sprites are 68 px wide and the columns 64 px apart, six columns cover a view of **320 px** only for `x0 ∈ (−64, 0]` (the last column ends at `x0 + 388`); **a wider view needs `ceil(view_w / 64) + 1` columns — use `state.view_w`, never 320.** The `(sx, sy)` terms make the water follow the camera exactly (the surface is fixed in the world), the `BACK` row scrolls at 75 % of the camera (a slow parallax of the body behind the tiles). With `+0x11C` = 1 (unplaced here) a second pair of `WAV1`/`WAV2` is queued at keys `0x55` and `0x6D` with an offset derived from the plane's scroll, `0x464424` and `0xCF000000` — not read further [H].

**Ordering [V rule §2.11.a, derived values]:** the bucket list is walked from depth 0 up (lower = behind): backdrop planes (≤ 64 + …) < **`WAV1` + `BACK` at 134** < the playfield tiles (144) < sprites 147 – 154, the hero 150 (§2.19.h, `0x40F90A`) < **`WAV2` + `WAV3` at 158**. So the crest and body behind the tiles show only through holes and over the sky; the **body in front of everything**, the hero included.

**The blend byte [V code, runtime path H].** Bits 16–23 of the flags select a blended draw in `0x40A7B0`/`0x40AAA0`: when the byte is non-zero and `0x469A00` is **0** (the software path), `0x40A510` builds a **checkerboard copy** of the sprite — every other pixel is replaced by the colour key `0x46A8BC`, the row parity flips each row, so a pixel is kept iff `(x + y)` of the **sprite-local** coordinates is odd (8-bit and 16-bit display modes, `0x40A610`–`0x40A75F`) — and queues that copy; the byte's value is not used. When `0x469A00` ≠ 0 (set only at `0x406E6E` after a device-capability test; "Direct3D" is [H], §2.18) the byte (0x8A = 138 of 255) is the blend factor of a real alpha blend. **Which path the reference machines ran: the alpha path** — corrected by FL99 (§2.47.b, Q94 a/Q102): the retail screenshot fits an alpha body (138/255 over the backdrop: 7.1/255 mean error against 25.0 for the stipple) and the vertex alpha, `SRCALPHA`/`INVSRCALPHA` states are read (`0x404FF0`, `0x4071D7`); the stipple is the no-device fallback. **Order inside a depth bucket is first-queued-in-front**, so `WAV2` is drawn over `WAV3` and `WAV1` over `BACK` (measured, §2.47.b); the table above lists the queue order, not the draw order.

#### §2.41.h The children: splashes and bubbles [V; M by emulation of each update]

| Child | Made by | Clip, rate (poses) | Position / velocity at birth | Update | Depth `+0x60`, class `+0x62` | Life |
|---|---|---|---|---|---|---|
| `SPL2` | splash `0x4320E0(e)` | `SPL2`, 64 (15) | x = e.x, y = `S + 5` | `0x42FD20` (advance; release on wrap), no motion | 3 (index → depth 154 on plane 0); `+0x62` copied from the parent (3 for `Water`'s own splashes) | 60 ticks |
| `SPLA` | the same, second | `SPLA`, 64 (15) | x = e.x, y = `S + 5` | `0x42FD20` | 0 (147), copied | 60 ticks |
| splash sound | the same, once | — | `0x40D5F0(SPL2 entity, 0x2C)` (`SPLASH3`, positional) | | | |
| `SPL4` (a droplet) | `0x431700(parent)`, by the fish every 16th of its own ticks | `SPL4`, 76 (8) | x = parent.x + (r & 31) − 16, y = `S`; vx = (r & 31)·1/16 − 1.0 (−1.0 … +0.9375); vy = −1.75 − (r & 15)/16 (−1.75 … −2.6875) | `0x4317A0`: `vy += 0.125`, move, advance, release on wrap | 3, copied (0 for the fish) | 27 ticks |
| `BUBL` (a bubble) | `0x428430(parent)`: **the fish every 16th tick of `0x52C564`**, **the hero every 8th while in the water** | `BUBL` (2), advance **not** called: the pose is the initial one, `+0x6E` = 1 iff `r & 4` | x = parent.x + (r & 31) − 16, y = parent.y + (r & 15) − 8; vy = −0.375 − (r & 31)/256 (−0.375 … −0.496), vx 0; `+0x80` := r (a free counter) | `0x4284E0`: `+0x80 += 1`, vx := +0.25 if `+0x80 & 8` else −0.25, move; **released when y ≤ `S + 6`** | 2 (152), 3 | 43 – 63 ticks from a fish at y 700 (mid 55) |
| `BUB ` (the fish's wake) | the fish, §2.41.i | `BUB `, rate := 32 (5) | x = fish.x ∓ 16 (− when not mirrored), y = fish.y − 8; vx = (r & 31)·2048/65536 − 0.5 − fish.vx; vy = (r & 31)·2048/65536 − 0.5 | `0x428A40`: vx → 0 by 0.0078125/tick (`0x200`), `vy −= 0.0039` (`0x100`), move, advance; release on the wrap of `0x4161B0` | 1 (148), 3 | **40 ticks** |

(`r` = a call of `0x43AAD0`, §2.13.h, the MSVC `rand`; the rows give the full range of its low bits.) Entities are made by `0x4129B0(parent, "Water")` — the clone of `Water`'s record in the **dynamic** bank 66+, so none of them is scanned by §2.41.e — or `0x412800(parent, 0)` for the fish's bubbles (the parent's own record, bank 33–65). All of these are visual and harmless (no flags). Both pools can be full: every creation returns 0 and the caller does nothing, no error.

#### §2.41.i `Vissekop` (`0x428760`–`0x428A3B`) [V; M by emulation of the real update, 400 ticks, 5 placements]

**Init (`0x428760`–`0x4287D6`):** clip `VIS `; `y := 0x59F1C4 + 26`, home `+0x80` := y; mirrored iff placement flag bit 0 (`+0x58 |= 8`); `+0x84` (**target y**) := 0; `+0x88` (touch latch), `+0x8C` (animating), `+0x90` (**triggered, one-shot**), `+0x98` (spawn counter), `+0x9C` (own tick counter) := 0; `+0x94` (spawn interval) := 1; **`vy := +0.25`**. The entity flags are the placement's `flags & 0xFF00` = 0: **no `0x20`, no `0x10000`, not drawn specially** (default draw of the clip pose, mirrored by `+0x58 & 8`). The handler never writes x or y: **the position integrates inside the claim `0x413510`** (§2.39.d steps 2 and 4), once per tick, whether or not the hero is there.

**Update (`0x4287E0`), in this order every tick:**
1. every 16th tick of the global counter `0x52C564` (`& 15 = 0`): `0x428430(self)` — a `BUBL` bubble (§2.41.h) (`0x4287E1`–`0x4287F5`);
2. if `+0x8C` ≠ 0: advance the clip (`0x4161B0`); on the wrap: clip `VIS ` again (pose 0), `+0x8C := 0` (`0x4287F8`–`0x428827`) — one run of the 5 poses = **20 ticks** at rate 64;
3. if `vx ≠ 0`: `vx := approach(vx, 0, 0x500)` (0.0195/tick; `0x413A80`); **if it is now 0, or the wall probe `0x412F50(self, 0)` ≠ 0, the swim is over: `vx := 0`, `vy := +0.375`, target `+0x84 := y + 1000`** (the **dive**, `0x428922`–`0x428938`); otherwise the wake: `+0x98 += 1`; if `+0x94 > +0x98` nothing, else `+0x94 += 1`, `+0x98 := 0`, make a `BUB ` (§2.41.h) — so the bubbles are 2, 3, 4, … ticks apart (`0x428860`–`0x428920`);
4. `0x413510(self, 0)` — the claim (§2.39.d); **a first successful claim with `+0x88 = 0` and `+0x90 = 0`** (the hero stands on the top, i.e. he has landed on it) is the **trigger**: `vy := +0.5`, target `+0x84 := y + 12`, `+0x88 := +0x8C := +0x90 := 1`, `vx := −2.0` if mirrored else **+2.0**, sound `0x01` (`BOUNCE2`, positional) (`0x428957`–`0x4289B3`). A tick without a claim re-arms the latch `+0x88 := 0` (`0x4289B5`) but **`+0x90` is never cleared**: **the fish reacts once** (re-armed only by a re-birth, §2.41.c);
5. vertical control (`0x4289BF`–`0x428A0E`): if the target ≠ 0: when `y >` target: `vy := −0.5`, target := 0 (so after the trigger: sink at 0.5 until 12 px below home, then rise at 0.5); else (target 0): `home + 4 < y` and `vy > 0` → `vy := −0.25`; else `home > y` → `vy := +0.25` (**the idle bob**);
6. `+0x9C += 1`; every 16th (`& 15 = 0`): `0x431700(self)` — an `SPL4` droplet at the surface (`0x428A0E`–`0x428A39`).

**Contact and the helmet (nothing to do):** the fish's box is (−19, −27, 16, −3) (`VIS `); the claim's window is x strictly inside `(x − 19, x + 16)` and the surface is **y − 27**, i.e. 1 px above the water surface (`S − 1`) at home; the hero lands, stands and is carried exactly as on the `Mega platform` (§2.39), **including being carried by the fish's sinking**: his feet follow until they reach `S + 32`, where `Water` captures him (state `0x201`) and the claim is refused from then on (`vy > 0`, step 13). A projectile (`0x414130`) marks only entities with `0x10000`: **the helmet flies through the fish**. The hero's stomp/hurt loop needs `0x20`: no damage, no bounce; a jump into the fish from below passes through (one-way). There is no death, no drop, no score.

Timings **[M, emulated; `viss_answers.txt`]**: **idle**: y = 695, 695, 695, 696 … (+1 per 4 ticks) to **700 at tick 20**, back to 694 at tick 41 (vy flips at ticks 20, 41, 62, 83, … = every 21 ticks), range **694 – 700**, period 42, x constant. **Stepped on at tick 5 (unmirrored)**: vx +2.0, vy +0.5, target 708 (y 696 + 12), sound `0x01` once; `y` reaches **709 at tick 31** (then vy −0.5; target 0) and bobs again around home; the animation runs ticks 5 – 24 and ends at tick 25 (`+0x6A` 0); `BUB ` made at ticks 6, 8, 11, 15, 20, 26, 33, 41, 50, 60, 71, 83, 96 (gaps 2 … 13); **vx reaches 0 at tick 108 (trigger + 103)**: x 2878 → **2979 (+101)**, mirrored: **−102**; then **dive**: vy +0.375, target y + 1000, y 696 → 715 in 50 ticks, 733 in 100; `BUBL` at ticks 16, 32, 48, … and `SPL4` at ticks 16, 32, … (own counter) all along. **With the wall probe true from tick 20**: the swim ends at tick 20 (x +25, y 703) and the dive starts. The five placements, with the wall probe replaced by the engine's port of `0x412F50` over the real collision plane (§2.9.c): all five complete the full swim, **+101 px** each (ends at 2979, 3129, 3677, 4350, 4581), no wall in the way [derived]. One-tick touch at tick 5: the swim runs to its end (the trigger needs no further contact); a second touch at tick 200 does nothing (`+0x90`).

#### §2.41.j What the hero sees: the chain in 0.2 [derived]

The fish sit at 2878, 3028, 3576, 4249, 4480 over a **pit-and-water section whose floor is gone**; the surface is 35 px above the map's bottom (669 vs 704). A hero that falls into the water is captured at 701 (S + 32), has 120 ticks of breath (2 s), may jump out once (vy −4.0, hold counter `0xB000`, lockout 10): a 20-line model of rows 1–6 of §2.17.b (not emulated) gives an apex ≈ 114 px above the capture point when Jump is **held** and ≈ 19 px when it is only tapped (a fish's top is 33 px above the capture point), so **only a held jump reaches a fish** [derived]; if he stays, the pit rule fires at feet 735 (≈ 53 ticks of sinking after the breath, §2.41.f). A hero on a fish is carried 101 px, then **dropped by the dive within ≈ 85 ticks** (the fish's top reaches S + 32 after 32 px at 0.375 px/tick), after which `Water` captures him (breath 120, because he **landed** on the fish).

#### §2.41.k Corrections to earlier sections

1. **§2.10.d, "Water [V]" (`file-formats.md` ≈ line 1605): "\"Drowning\" is [H]" is replaced**: the state is real — a 120-tick breath, input locked, one jump out, the hero sinks at breath 0 — and the death is still the pit rule (30 px below the **view's bottom** `[0x464424] + 30`, strict; no timer). The statement "the threshold is 30 px below the view" is unchanged but **it is reached only after the breath** (≥ 172 ticks after the capture in 0.2 [derived]), not at the capture.
2. **§2.11 (camera):** nothing is wrong, but the hero in the water is held at `S + 32` = 701 in 0.2 with the camera's bottom at 704 (`704 − 240 = 464` top at the pin): his feet are 3 px above the view's bottom edge for the whole breath [derived]. The camera is not touched by `Water` or by the fish.
3. **§2.17.f ("the `0xB000` mid-air relaunch kind (state `0x200`, `0x59E95C`) … named, not traced")**: traced — it is the **jump out of the water**, made by `Water`'s update (`0x431CBA`) on the capture tick or by the hero's own jump code (`0x410696`–`0x4106D2`); counter `0xB000`, vy −4.0, lockout 10, breath := 0, sound `0x16`.
4. **§2.39.d step 13 ("Water. Refuse if hero state `0x200` and entity vy > 0")**: unchanged; `engine/platforms.py` marks it "not modelled" — S0-10 supplies the state, then it applies. §2.39.b's caller list names `Viss` 58 for `0x413510` (kept).
5. **`docs/roadmap/53`** (the chain table, S0-11's last column): `Vissekop` is not an enemy (§2.41.a 3); "0.2's last enemy" is corrected there; the census rows of `Water` and `Vissekop` stay "unmapped" until S0-10 / S0-11 (a census-regression card flips them, as for the trees).
6. **§2.5 / §2.12.a (entity struct)**: `+0x11C`, `+0xE8`, `+0xF8` etc. are `Water`'s own fields (above); the entity pool of **264-byte blocks** `0x412D10` (bitmask `0x52C5AC`, 32 blocks) is shared with the confetti (§2.22.c) — a full pool makes `Water` release itself.
7. **§2.21.b sound table**: ids `0x01`, `0x08`, `0x15`, `0x16`, `0x2C` now have their callers listed here (fish trigger, drowning loop, breath warnings, jump out, splash).

#### §2.41.l Builder list

**S0-10 — `Water`, the hero water state, and the `Finish` lift** (the lift is §2.38.h items 10 – 14, not repeated):

W0. **Synthetic fixtures only**; the numbers of §2.41.e/f as test constants; boxes and sprites from the user's install at run time (as for §2.39).
W1. **`engine/water.py`**: `new_water(level)` from the `Water` placement (flag `0x4000`, y − 20 → the surface; **a sub-level without it has the surface 20000** — the global default `0x4E20`, so that no splash and no capture can happen); init fields; the tick counter; the cooldown.
W2. **The entity loop** of §2.41.e for entities that carry the `0x80000` flag in the engine (coin items, pot items and lids, freed lemmings — the engine's equivalents), with the splash and the sink limit; the dynamic bank is not scanned (the engine has no banks: scan the same classes).
W3. **The hero part** of §2.41.f in this exact order, as a hook before `step_player` (it runs in the entity phase, before the hero's tick): the three splash blocks with the shared 30-tick cooldown and the block-3 breath reset, the terminal speed, the **capture** (state `0x201`, `vx := 0`, `0x59E94C := −1`, negated hurt timer), the drowning branch, the jump-out branch (held Jump, input lock clear), the breath countdown with the input lock, the y clamp. Add the **breath counter** to the hero state (120 at a level build and at **every landing**, set to 0 by the jump-out and by block 3) and the lock `0x59F174` (reset at a rebuild).
W4. **The hero hooks**: the `DROW` clip (selector row 6), the bubbles every 8th tick, the sounds `0x15` at breath 100/60/20 and `0x08` every 64th tick at breath 0, the §2.39.d step-13 refusal, the hurt exceptions (§2.41.f), clearing `0x200` on the jump-out and on the death.
W5. **The draw** of §2.41.g: 6 + 6 + 6 + 6 queued layers at the two depths; **tile count from `state.view_w`**; the `BACK` parallax `sx · 75 / 100`; the blend: **default = the stipple of the software path** (keeps the 8-bit pipeline), the alpha factor 138/255 behind a documented flag (Q94 a); default and `--authentic` output at 320 byte-identical except where the original differs.
W6. **The children** of §2.41.h (`SPL2`, `SPLA`, `BUBL`) with their lifetimes and the sound `0x2C`; `SPL4` and `BUB ` belong to S0-11.
W7. **Tests (synthetic)**: the tables of §2.41.e/f (entity loop, the three blocks, capture edges, jump-out, drowning, breath bookkeeping), the draw positions of §2.41.g at three scrolls, the stub-hero trace (capture tick 32, death tick 204). Mutation checks, each must fail a test: `≥` for `>` in block 1, drop the cooldown, drop block 3's breath reset, capture at `S + 31`, keep the hurt timer positive, forget the lock re-derivation, drop the landing's breath reset, `+ 14` for `− 10` in the depth. A `realgame` test: the 0.2 and 0.3 placements decode to §2.41.c's table and a frame of 0.2 at the bottom shows the crest and body.
W8. **Not in S0-10**: `Vissekop` (S0-11); the `+0x11C` pair (unplaced); the other readers of `0x59F1C4` (`0x41ACB2`, `0x41CE60`, `0x421F9F`, `0x42275A`–`0x422963`, `0x4246EF`, `0x4261B8`–`0x426D75`, `0x431636`, `0x43168F`, `0x4322C6`, `0x4323E6`: handlers of other names, e.g. 3.2's `Blowfish`/`Bubble`, not placed in section 0 [H]).

**Built by S0-10b (W1–W7, `Water`).** `engine/water.py` (`Water`, `new_water`, `step_water` = entity pass, then counters, then the hero part, `entity_rule`, the draws, `water_report`, snapshot), hooked in `state.py` (`step_water` after the entity updates and before the ropes and the hero; `Player.in_water` / `breath` / `water_lock` / `water_age`; the landing refills the breath; `rebuild_level` resets breath and lock and keeps the bubble stream; a pit death clears `in_water`), `render.py` (`WAV1`+`BACK` before the tiles, `SPLA` behind the hero, bubbles + `SPL2` + `WAV2`+`WAV3` after it; `DROW` when the clip resolves), `platforms.py` (step 13), `contact.py` (hurt exceptions), `level.py` (`water_art`: the clips of the `Water` record, each layer with its chunk's slot). Known answers of §2.41.e/f and the stub traces (splash 25, capture 32, breath 0 at 151, bounce 32; death 204 and 112 with the stub's own 270 threshold and the lockout) are pinned by `tests/unit/test_water.py`, the draw by `tests/unit/test_water_draw.py`, the real install by `tests/integration/test_water_real.py` (the hero is teleported over 0.2's water; the real clips have 12 / 12 / 1 / 1 poses, `dx` 0, slots 5 / 5 / 5 / 6 and the `dy` list of §2.41.b). **Discrepancy:** the engine's pit rule (`PIT_BELOW_VIEW` = 300, §2.10.d) is not the water branch's 270 (§2.41.f, §2.22.d "Water" row: the life is taken at once, no death hop, no burst); the drowned hero dies through the pit rule (the doc's "do not add a new death path"), so the death comes ≈ 48 ticks later than "capture + 172" and with the pit hop and burst — kept, reported, not changed. **[H] or not built:** every item of `water.RULES_LINE` (the stipple default and no alpha flag, the wake, same-depth order, `WAV3`/`BACK` `y` for every layer, child timing, one rand per bubble and its seed, no pool limit, the `DROW` pose step and its fallback, the skip of the hero part in the exit run / Finish rise / entry freeze, no hurt immunity under the lock), the hero's own press in state `0x200` (§2.17.f; Water's branch covers every reachable case), the `+0x11C` pair, the splash pool limit; `Vissekop`, `SPL4` and `BUB ` belong to S0-11.

**Built by S0-11 (`Vissekop`, V1–V4).** `engine/vissekop.py` (`Vissekop(Platform)`, `new_vissekops`, `init_vissekop`, `update_vissekop` = §2.41.i steps 1–6 in order, `step_vissekops` = children, spawn window, update, despawn window; `draw_vissekops`, `vissekop_report`, snapshot), registered as a platform family like the Mega platform (`platforms.register_family`), hooked in `state.py` (entities, snapshot, rebuild), `render.py` (the fish and `BUB ` behind the hero, `SPL4` in front), `level.py` (`resolve_vissekop_art`: the `VIS ` box and every layer of every pose through its own chunk's slot, `BUB ` from the fish's record, `SPL4` from the `Water` record; a step-0 keyframe, such as `VIS `'s sprite-242 attachment keyframe of §2.6.2 d, is not drawn, so the clip has its 5 poses), `anim_nmy.py` (`Viss` → `vissekop`), sound `0x01`. The timings of §2.41.i (idle bob 694–700, trigger at tick 5, 709 at tick 31, `BUB ` ticks 6 … 96, vx 0 at trigger + 103, +101 / −102, dive 715 / 733, wall probe at tick 20, one-shot, `BUBL` / `SPL4` every 16th tick) are pinned by `tests/unit/test_vissekop.py`, the draw by `test_vissekop_draw.py`, the real install by `tests/integration/test_vissekop_real.py` (five placements at §2.41.c's x list, entity y 695, 5 poses, box (−19, −27, 16, −3)). The census flips `Vissekop` to modelled (placement hidden by design, drawn by the engine): 0.2 now lists only `Foreground` as missing, 3.2's two fish are covered too. **[H] or not built:** every item of `vissekop.RULES_LINE` — the wake window and phase (the Mega family's), the wall probe (`moneybag.wall_blocked`, the engine's port of `0x412F50`, called with vx 0 = both sides; the doc's second argument 0 is read so), the global counter `0x52C564` = `state.tick_count`, one rand per child (the `Water` stream), children update from the tick after their birth and are not stopped by a despawn, draw depth (fish and `BUB ` 148 behind the hero, `SPL4` 154 in front), no pool limit, no fish in a level without a `Water`.

**S0-11 — `Vissekop`** (one card, small; needs S0-05 `engine/platforms.py` and S0-10's surface):

V0. Fixtures only (§2.41.i's timings as test constants).
V1. **`engine/vissekop.py`**: `new_vissekops(level)` for the five placements (`y := surface + 26`, mirrored by bit 0), the update in the exact order of §2.41.i, **through the platform claim** with the surface `y − 27` and the window `(−19, 16)`, position integrating in the claim.
V2. The wake: the shared window by the node field, **re-init on re-birth** (the one-shot re-arms), despawn class 0.
V3. The children: `BUB ` (40 ticks, §2.41.h), `SPL4` (27 ticks), `BUBL` from the fish every 16th tick; sound `0x01` at the trigger.
V4. **Tests**: the idle bob (694 – 700, flips at 20, 41, …), the trigger sequence (vx ±2.0, vy 0.5, target y + 12, y 709 at tick 31), the decay (vx 0 at trigger + 103; displacement 101 / −102), the wall dive (tick 20 case), the one-shot (a second touch does nothing), the bubble gaps (2 … 13), the carry of a hero standing on it. Mutations: `+0x90` never set, vx decay 0x500 → 0x400, trigger on a tick without a claim, target y + 12 → +8, dive vy 0.375 → 0.25, mirrored sign. A `realgame` test: the five placements and a frame with a fish.
V5. **Not in S0-11**: any damage, hit or drop (there is none); changing the claim.

#### §2.41.m What stays open (Q94)

(a) **The blend path** of `WAV3` on the reference machines (`0x469A00`: software stipple or alpha 138/255; §2.18 records the same unknown for the `WIN` box), and the stipple's anchoring (sprite-local parity) [V code, runtime H]; (b) the **hero's own tick in the water** (gravity-then-integrate order read at `0x410B0A`–`0x410BF5` but not emulated; the sawtooth and the 0.625 px/tick sink are [derived]; the camera at the bottom of 0.2; whether the 53-tick sinking is observed); (c) the **`0x80000` handlers** other than the coin/pot/lemming ones (`0x4215CB`, `0x42619D`) and how the *helmet* in flight behaves over water [H]; (d) the **pose and `+0x6E` use** of the default draw for `BUBL` (the 50 % choice of the pose is read, the draw not traced), and the palette slot of the translucent `WAV3` (5) versus `BACK` (6); (e) the **second pair** of crests (`+0x11C` = 1) read only as far as its 12 blits; (f) what **`+0x74` := 1** and `+0x58 = 0x4000` mean (no reader found); (g) the hero–fish interaction at the sink limit (**capture while standing on a sinking fish** at `S + 32`, in the original: the claim is refused at the next tick — emulated for the claim only); (h) nothing here was observed in a running `LOMAX.EXE`: a recording of 0.2's pit (the water, a fall in, a jump out, a fish) would settle (a), (b), (g).

### 2.42 `Ballon`, the `Foreground` fallback and the playfield `Parallax`: a bombing balloon, a static sign, and the foreground layers (2026-12-20, S0-12)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md), card S0-12; names `Ballon`, `Foreground` and the playfield `Parallax` of [`roadmap/50`](roadmap/50-first-world-estimate.md) §4.2/§5.1) by the same read-only pass as §2.39–§2.41: an `objdump` listing of `LOMAX.EXE` (outside the repository) read over `0x429720`–`0x429A8F` (the `Ballon` handler: spawner `0x429720`/`0x429750`, balloon `0x4298D0`/`0x429A60`, bomb `0x429840`; the next handler starts at `0x429A90`), `0x42FD40`–`0x42FEC9` and `0x42FED0`–`0x42FF72` (the shared explosion and its two updates), `0x434060`–`0x4340A4` (the unknown-name fallback), `0x42D460`–`0x42D8EE` (the `Parallax` init, tick and draw, with the part after `0x42D8EF` for a period-less layer), and the helpers they call (`0x412800`, `0x413AB0`, `0x413B90`, `0x414130`, `0x416140`, `0x416480`, `0x416920`, `0x40C270`). The real handlers were then **run under Unicorn** on the real clip records of `MEDIEVAL.WLD` (the clip machinery `0x416140`/`0x4161B0`/`0x416210`, the chase `0x413AB0` and the three `Parallax` routines are the executable's own code; sound, entity allocation and release, the random source, the floor probe `0x413B90`, the explosion `0x42FD40` and the marker `0x414130` are stubs that log their arguments). Grades as §2.10: **[V]** read in the executable (VAs given), **[M]** measured (the emulation, or the engine on the user's own files), **[derived]** arithmetic on those, **[H]** hypothesis. Only addresses, names and integers are recorded here; no frame, sprite or hash of game data is in the repository (the checks of the art were looked at once, outside Git).

**Reproduce** (scratch scripts outside the repository in `artifacts/s0-12/`, not committed; they read the EXE and the `.WLD` only at run time and write none of their bytes):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/s012/dis.txt
python3 -I r.py 429720 429a8f        # address-range reader over dis.txt (Ballon); 434060 434090 (fallback); 42d460 42d8ee (Parallax)
python3 names.py                      # name index -> handler VA: Ball = 63 -> 0x429720; no "Fore" in the 89-entry table
PYTHONPATH=src python3 p1.py          # NMY records 22 (Ballon) / 40 (Foreground) / the Parallax records, and the placements of 0.0-0.2
python3 ball2.py; python3 ball3.py; python3 ball4.py   # the real Ballon handlers (emu12.py = the Unicorn harness): spawner, balloon, bomb
python3 fb.py                         # the real fallback 0x434060 / 0x434090 on the two Foreground placements
PYTHONPATH=src python3 par1.py; python3 par2.py        # the real Parallax init/draw: blit calls per camera -> par_answers.txt
```

#### §2.42.a Verdict

1. **`Ballon` (`0x429720`, name `Ball`, index 63, record 22, one placement parameter) is an invisible spawner of a bombing balloon, not an object at its placement.** The placement (0.1: (3880, 255), flags `0x200`, p0 = 140) is only the wake window and the period: its x/y are never used. Every 140 ticks (the first on its first tick) it creates a balloon **at the left edge of the view** (x = camera x − (hero x & 31) − 32, y = camera y + (hero x & 31) + 100) that **chases the hero** 80 px above his box's middle while it grows from half size to full size, **drops one bomb**, and then climbs away to the upper right, growing to twice the size, and is released 316 ticks after its creation (for a hero who stands still). The bomb falls (gravity 0.125 px/tick²), **explodes on the first floor it reaches** and the explosion is the only thing in the whole object that touches the hero.
2. **What it does to the hero: it is a hazard through the bomb's explosion, and nothing else.** The balloon and the bomb in flight have no flags (not `0x20`, not `0x10000`): they harm nothing, cannot be hit by the helmet or stomped, are not platforms (no call of `0x413510`), do not carry the hero (no `0x414390`, no `0x413E40` in the handler range [V by scan]). At the explosion the bomb entity becomes an `Explosions` (`MAIN`) entity with **`0x20` + `0x200000` for 10 ticks**: any hero whose box overlaps the explosion's clip box (`ZWEI`: −31, −44, 30, 2 around the bomb's position) is hurt by the contact loop of §2.13.g **even while spinning** (`0x200000` skips the `SPIN`/`TUMB` exemption, `0x40FF20`), i.e. a death without the helmet and the loss of the helmet with it. Every `0x10000` entity of the same plane inside the same box is marked as hit (`0x414130`: the engine's enemy-defeat path), the camera shake `0x59E93C` is set to **6** (the second writer of §2.11.f step 7), and eight harmless debris entities fly out.
3. **`Foreground` has no behaviour of its own and is a drawn sign.** The 4-byte name `Fore` is not in the 89-entry name table, so the spawn takes the index −1 path to the fallback `0x434060` (§2.8): it points the update at `0x434090` (advance the clip, nothing else), sets the clip to **the first clip of its record** (`NONE`: one keyframe, one 40 × 41 px sprite at (−18, −40)) and draws through the **default draw** `0x40C270(e, 1000, 0, 0)` at plane depth **147** (depth index 0 → +3): in front of the playfield tiles (144), **behind the hero (150)**. It marks nothing: no flag, no box use, no plane write. The two placements (0.1: (190, 317); 0.2: (36, 237)) sit near the `Start` of their level. The art is a wooden signpost [M, looked at once].
4. **The playfield `Parallax` is drawn by the original** — §2.11.c's "[H] what plane 0's `Parallax` shows" and the census' "a playfield Parallax is not drawn [H]" are **wrong**: the placement spawns like any other, its draw `0x42D6B0` runs in the entity draw pass at plane depth **+10 (154, in front of the hero)** or **+8 (152)**, in screen space (`+0x58` bit `0x40`), and is never released (init sets the despawn class to 3). 0.0's one placement and 0.1's first one are **foreground beanstalk strips** (a three-sprite composite 95 × 81 px, tiled every 80 px vertically so the column is continuous, every 1280 / 640 px horizontally, moving at **150 %** of the camera); 0.1's other two are **light shafts** (single sprites, 100 % of the camera, i.e. fixed in the world, drawn **blended** with p6 = 80). So the `Parallax` p6 of §2.11.c is the **blend byte**: the 4th argument of `0x40C270`, non-zero = the blended draw of §2.41.g (`0x40A510` stipple on the software path).
5. **0.0's look changes — because the original differs.** The engine draws nothing for 0.0's `Parallax` today; the original draws the beanstalk column (in front of the hero) at the 0.0 camera x ranges [0, 51], [615, 905], [1468, 1758], [2322, 2611] [M], at any camera y. This is the first and only 0.0 golden-image change of S0 that is justified by the original (roadmap 53 §A11); **S0-13 must call it out in its handoff.** What is *not* checked: the same frame against the retail footage (the footage's camera position is not known), so the claim rests on the code and the emulation, not on a frame of the running game [H for "visible exactly there"].
6. **Builder list** (§2.42.j, one card S0-13).

#### §2.42.b Records, clips, boxes and art [V; M for the records]

`W_A` flags word, `K = (W_A >> 4) & 0xF` (§2.5); boxes are the four `s16` after the clip's rate word (§2.39.b). Records are in `MEDIEVAL.WLD`'s `NMY`; the first four bytes of the name decide the handler (§2.8).

| NMY record | Name (index) | `W_A` | `K` | Handler: init / update / draw | Clips (poses · rate): box (L, T, R, B) · art (sprite id, size, palette slot) |
|---|---|---|---|---|---|
| 22 | `Ballon` (63) | `0x10` | 1 | `0x429720` / spawner `0x429750`, no draw (hidden `0x4`) | `BALL` (rate 64, box −20, −20, 20, 10 [the default box, unused]): keyframe 0 is an event (sprite byte 242, step 0, not a layer), then three layers of one pose: (29, 16 × 11, slot 1) at (17, −3), (29, 42 × 76, slot 1) at (−19, −44) — **the envelope** — and (30, 16 × 20, slot 6) at (22, 3) — **the bomb in the basket**; `BOMB` (rate 64): one layer (30, 16 × 20, slot 6) at (−6, −12) |
| 40 | `Foreground` (no entry, −1) | `0x0` | 0 | fallback `0x434060` / `0x434090` / default draw | `NONE` (rate 64, 1 keyframe, 1 pose): (61, 40 × 41, slot 6) at (−18, −40) → the screen rectangle (x − 18, y − 40)–(x + 22, y + 1) |
| 7 | `Parallax` (88) | `0x70` | 7 | `0x42D460` / `0x42D600` / `0x42D6B0` | `PARA` (1 pose of 3 layers): (sprite byte 18, 24 × 20, slot 5) at (71, −20), (40 × 33) at (0, −61), (36 × 81) at (39, −80) → union box (L, T, R, B) = (0, −80, 95, 1) |
| 19 / 20 | `Parallax` | `0x70` | 7 | same | `PARA`: one layer (52 × 80, slot 6) at (−20, −40) → box (−20, −40, 32, 40) / (80 × 73, slot 6) at (−33, −36) → box (−33, −36, 47, 37); the art is a dithered gradient streak (a light shaft) [M, looked at once] |
| `MAIN` `Explosions` | — | `0x0` | 0 | (record taken by `0x42FD40`) | `EINS` (rate 94, box −38, −41, 39, 34, 15 keyframes), `ZWEI` (rate 98, box **−31, −44, 30, 2**, 16 keyframes), `DEB1`, `DEB2`, `TAI1`, `TAI2` |

The hero's own box for the contact tests: `STA1` (−9, −41, 9, −1), `WALK` (−9, −42, 9, −1), `OUCH` (−9, −41, 9, −4) [M, `MAIN` `Hero`].

#### §2.42.c `Ballon`, the spawner (`0x429720`, update `0x429750`) [V; M]

- **Init (`0x429720`–`0x429749`):** update := `0x429750`; `+0x58` |= `0x4` (hidden; the spawn already put the placement's `flags & 0xFF00` = `0x200` there, so `+0x58` = `0x204` [M]); `+0x80` := 0 (the countdown); `+0x84` := the placement's p0, a signed word (`0x429734`–`0x429742`). **No clip is set**, there is no draw pointer, and no other field is read: the spawner's own x/y are never used.
- **Update (`0x429750`–`0x429838`):** only while the spawner's plane (`+0x5E`) equals the hero's (`0x59F25E`). If `+0x80` > 0 it is decremented; if the result is not 0 the tick ends; otherwise (`+0x80` was 0, or has just reached 0) `+0x80` := `+0x84` and a balloon is created (below). **Period = p0 ticks, the first balloon on the first tick**: ticks 1, 141, 281 for p0 = 140 [M]. A p0 ≤ 0 would create one every tick (not in the data).
- **Window:** placement flags `0x200` → field `(flags >> 8) & 3` = **2** → the spawn and despawn margins (340, 140) of §2.13.f (`0x464540[2]`); the balloon has its own despawn class (below). So a spawner exists while the camera is within x ∈ [3880 − 660, 3880 + 340] = [3220, 4220] [derived], and **restarts its countdown at 0 each time it is re-created** (a balloon at once). The not-inside-the-view rule of §2.13.f (`0x59F1DC` ≠ 0) applies as to every windowed placement.

#### §2.42.d The balloon (`0x4298D0` update, `0x429A60` draw) [V; M]

- **Creation (`0x42979F`–`0x42982E`)**, by `0x412800(spawner, 0)`: the child copies the spawner's record, x, y, plane, depth index and despawn class (`0x4128E3`–`0x412910`), all its flags are 0, `+0x1C` := 0; then update := `0x4298D0`, draw := `0x429A60`, clip `BALL`, **depth index (`+0x60`) 8**, **despawn class (`+0x62`) 1** (margins (160, 110)); x := plane x − (hero x & 31) − 32, y := plane y + (hero x & 31) + 100 (plane x/y = `[0x49B880 + 156 · plane + 4/8]`, the camera of §2.11.f); `vx` := +2.0 (`0x20000`), `vy` := −2.0 (`0xFFFE0000`); the **scale word `+0x80` := 500000** (`0x7A120`) (`0x42979F`–`0x42982E`).
- **Draw (`0x429A60`):** `0x40C270(self, +0x80 / 1000, 0, 0)` — the clip `BALL` at the scale **`+0x80 / 1000` per mille** (integer `idiv`): 500 at the start, 1000 at 1,000,000, 2012 at the end. The scale's pivot is [H] (the actor blit is §2.6.2; the sprite's own origin is the likely one).
- **The chase `0x413AB0(self, tx, ty, vmax, acc)` [V; M by running it]:** for each axis: `d = trunc((target − pos) · acc / 4)`, clamped to ±`vmax`; the velocity then moves toward `d` by `acc` per tick and stops at `d` instead of passing it; finally x16 += vx, y16 += vy and the integers are re-read from the high words (`0x413B5E`–`0x413B81`). Velocities, `vmax` and `acc` are 16.16.
- **Update (`0x4298D0`–`0x429A56`), every tick:**
  1. Target: **`ty` = hero y + (box top + box bottom) / 2 − 80** (`0x59F208` = the hero's clip, box words at `+0x12`/`+0x16`; the halving truncates toward 0), i.e. 80 px above the middle of the hero's box (STA1: hero y − 21 − 80 = hero y − 101 [derived]); `tx` = hero x (`0x59F23C`).
  2. Phase by the scale `s` (`+0x80`): **depth index** `+0x60` := 3 if `s` > 1,300,000; 2 if > 1,200,000; 1 if > 1,100,000; 0 if > 1,000,000; 7 if > 900,000; otherwise unchanged (8) (`0x429905`–`0x429966`; every comparison strict).
  3. `s` > 2,000,000 (`0x1E8480`) → the balloon releases itself (`0x412B80`) and the tick ends (`0x429905`–`0x429912`).
  4. **`s` < 1,000,000 — the approach:** `s += 3000` (`0x429A37`); chase with `vmax` = 4.0 (`0x40000`), `acc` = 0.25 (`0x4000`) toward (hero x, `ty`).
  5. **`s` ≥ 1,000,000 — the drop and the leaving:** once (the flag `0x2` of `+0x70` is clear, then set, `0x429971`–`0x4299DC`) **the bomb is created** (§2.42.e) — in the tick `s` first reaches 1,000,000 or more; then **`ty` −= 1000**, `tx` := hero x + 64 + (rand & 63) (the random source `0x43AAD0`, the runtime LCG of §2.19.f, drawn every tick of this phase, `0x4299E8`–`0x4299F5`); `s += (s − 1,000,000) / 100 + 3000` (truncating `idiv`, `0x429A07`–`0x429A25`: a geometric growth of 1 % per tick plus 3000); chase with `vmax` = 1.0 (`0x10000`), `acc` = 1/16 (`0x1000`).
- **Known answers (a hero standing still at (3900, 300), camera (3800, 100); the balloon's tick 1 = the first update after its creation) [M]:** creation (3740, 228), `vx` 131072, `vy` −131072, `s` 500000, depth 8; tick 1 → x 3742, y 226, `vx` 147456, `vy` −118784, `s` 503000; tick 10 → (3773, 214), `s` 530000; tick 40 → (3874, 201); tick 100 → (3900, 199), `s` 800000; the depth index becomes 7 at tick 135 and the balloon is exactly above the hero from tick ≈ 100 on (y 199 = 300 − 21 − 80); **tick 168 → `s` 1,004,010, the bomb is created**, depth 0; depth 1 at tick 197, 2 at 220, 3 at 238; **released at tick 316** (`s` 2,012,430, at (3982, 59) with this rand sequence). The depths drawn (plane 0 = 144; `0x416920`: an index < 8 is the table `0x464B48` [3, 4, 8, 10, 12, 14, 6, 2] added to the plane depth, an index ≥ 8 is **plane depth − index**): 8 → **136** (behind the playfield tiles), 7 → **146**, 0 → **147**, 1 → **148** (all behind the hero, 150), 2 → **152**, 3 → **154** (in front of him). So the balloon grows out of the background, passes through the playfield layer and ends up in front of the hero [derived].

#### §2.42.e The bomb and the explosion (`0x429840`; `0x42FD40`) [V; M]

- **Creation (`0x42997A`–`0x4299D9`):** `0x412800(balloon, 0)`; update := `0x429840`; clip `BOMB`; `+0x62` := 0 (despawn class 0, margins (80, 80)), `+0x60` := 1 (depth **148**, behind the hero); position := the balloon's integer position + **(31, 11)**; `vy` := 0; **`vx` := the balloon's `vx` / 2** (truncating; the balloon's velocity of the previous tick's end, i.e. before this tick's chase); sound **`0x44`** at the bomb (`0x40D5F0`). Known answers: balloon at (3900, 199) → bomb at (3931, 210), `vx` 0; a hero walking 2 px/tick → bomb `vx` 65536 (1.0 px/tick) [M]. The default draw (`+0x1C` = 0), scale 1.0.
- **Update (`0x429840`–`0x4298CE`), every tick:** `vy += 0x2000` (0.125 px/tick²); y16 += `vy`, x16 += `vx` (**the velocity is added first, then the position**: `0x429845`–`0x42986A`); integer position from the high words; then the **floor probe `0x413B90(plane record, x, y, 4)`** (the §2.9 floor function; 4 = the row count): if the result `f` ≠ 20000 (`0x4E20`, none) **and `f` ≤ y and y − f < 8**, then y := `f` and the bomb **explodes**: `0x42FD40(self, 1)`, `0x414130(self)`, **`0x59E93C` := 6** (`0x4298A6`–`0x4298CA`). **A bomb that is more than 7 px below a floor in the tick it reaches it never explodes** (reachable only after a fall of ≈ 256 px: `vy` ≥ 8 px/tick), and a bomb with no floor below falls until its window (class 0) releases it [derived].
- **Known answer (floor at y = 340 below the bomb at (3931, 210)):** the bomb explodes **45 ticks** after its creation (tick 213 of the balloon's life), at (3931, 340) with `vy` = 5.75 px/tick (376832), the probe having been (3931, 345) → 340; the shake counter is 6 [M].
- **The explosion `0x42FD40(e, 1)` [V]** (8 callers: `0x419469`, `0x419A02`, `0x41A060`, `0x41AC07`, `0x42012A`, `0x4298B2`, `0x42E0FA`, `0x42EB00`; the other seven are other cards'): the record := `MAIN`'s `Explosions` (name string `0x466948`, `0x4162D0`); the clip := **`ZWEI`** (argument ≠ 0; `EINS` for 0) and sound **`0x0B`** (`0x0A` for `EINS`); `+0x04` := 0, update := **`0x42FED0`**, draw := 0 (default); `+0x58` &= `0xFFF6FFFF` (clears `0x10000` and `0x80000`) then |= **`0x200020`** (`0x42FDA2`–`0x42FDC1`); `+0x80` := 10; `+0x60` := 2 (depth **152**, in front of the hero). The update `0x42FED0` counts `+0x80` down every tick, **clears the `0x200020` bits on the 10th update** (`0x42FEDB`–`0x42FEE4`), advances the clip (`0x4161B0`) and releases the entity when the clip ends (`0x412C50`). **The hero sees the flags on 10 hero ticks (the explosion's own tick and the next 9)**: the entity pass runs before the hero's tick (§2.13.f) [derived]. Eight debris entities (`DEB1`/`DEB2` alternating, `TAI1`/`TAI2` as their trails; update `0x42FF10`, draw `0x42FF80`) get a random position within ±15 px of the bomb and a random upward speed; they have no flags, so **no debris harms or is hit** [V for the flags; the debris motion is [H]].
- **The hurt box:** the entity's current clip box (§2.39.b) = `ZWEI` (−31, −44, 30, 2) around the explosion's (x, y) = the floor position. Example: floor 340 at x 3931 → x ∈ [3900, 3961], y ∈ [296, 342]; a hero standing at (3931, 340) (box x ∈ [3922, 3940], y ∈ [299, 339]) is inside it [derived].
- **What the contact loop does with it (§2.13.g [V]):** the loop needs `0x20`, the same plane and overlapping boxes; `0x200000` makes it skip the `SPIN`/`TUMB` exemption (`0x40FF20`), so a spinning hero is hurt too; `0x10000` is not set, so no stomp. Without the helmet: **death** (timer 300, `0x59E938` := 1000, sound `0x20`); with it: the helmet is lost, 180 ticks of immunity (`0x59E938` := 180), knockback ±2.5 away from the explosion's x. A hero in the hurt state (`0x59E938` ≠ 0) is skipped [V].
- **The marker `0x414130` (§2.14.a, §2.16.a):** every `0x10000` entity of both pools on the same plane whose box overlaps the explosion's box gets `0x20000` (hit), `+0x54` := the bomb's `vx`, `+0x14` := the bomb; the `Henchlemming`, `Moneybag` and `Pots` handlers of 0.1 react as to the helmet's hit. **The bomb therefore kills the enemies it lands on**; it does not mark the hero.

#### §2.42.f `Foreground` (`0x434060`, update `0x434090`) [V; M]

- **How it gets there [V]:** the spawn `0x4126A0`/`0x412712` calls `[0x4647B8 + index · 4]` for the record's handler index at record `+0x16` and `0x434060` for −1 (`0x4127E2`). `Foreground` is −1 because its 4-byte name is not among the 89 names (§2.8; names `Fore`… absent) [M by `names.py`]. 70 placements in 21 levels of the game use it (roadmap 50 §4.2).
- **Init `0x434060`–`0x434080` [V]:** update := `0x434090`; if the record has a clip list, the entity's clip := **the first clip of the record** (`0x416140` with the head clip's tag, `0x434073`–`0x434078`: the record's first `NMY` clip, here `NONE`); if the record has no clip at all, record := 0 and `+0x58` |= `0x4` (hidden) (`0x434081`–`0x43408C`). Nothing else: not the placement's parameters (it has none: K = 0), not the flags (the spawn copies `flags & 0xFF00` = 0 into `+0x58`, `(flags & 0x1C00) >> 10` = 0 into the depth index and `(flags >> 8) & 3` = 0 into the despawn class, §2.12.a).
- **Update `0x434090`:** `0x4161B0(self)` if the entity has a record: it only advances the clip (rate word 64 → one pose, which it wraps to itself every 4th tick). **Measured: 40 updates leave the clip `NONE`, pose 0, keyframe 0 and the position unchanged** [M].
- **Draw [V rule]:** no draw pointer → the default draw (`0x40C270(e, 1000, 0, 0)`, §2.19.b) at depth index 0 → plane depth + 3 = **147** in the plane the placement belongs to (the playfield, [M]: the placements come from the playfield's list). So the sign is drawn **after the tiles (144) and before the hero (150)**, at the placement as its feet origin: the sprite's rectangle is (x − 18, y − 40)–(x + 22, y + 1): 0.1 (172, 277)–(212, 318); 0.2 (18, 197)–(58, 238) [M].
- **Behaviour: none.** No `0x20`, no `0x10000`, no platform call; the window is the standard one for field 0, margins (80, 80), the entity is re-created from its placement each time it re-enters the window and nothing is stored (§2.13.f).
- **Does it "mark" anything?** Nothing in the handler or the two helpers reads or writes a field that another routine looks up by this name [V by scan of the three routines]; whether another routine searches the entity list for the *clip* `NONE` or for the record `Foreground` is not excluded by this scan (a whole-image search of `0x4647B8`-style lookups by name was not done) [H, Q95 b].

#### §2.42.g The playfield `Parallax` [V; M]

- **Spawn and release [V]:** the placement's flag `0x4000` spawns it at the level build (0.0's `0x4C00` and 0.1's `0x4F00`); without it (`0x800`, the two shafts) it is a windowed placement with field 0, margins (80, 80), i.e. it appears when the camera comes within 80 px (x ∈ [cam x − 80, cam x + 400]; the shafts at x 6215/6251: from cam x ≈ 5815). The init (`0x42D460`) clones the entity through `0x412B50` and sets **the despawn class `+0x62` := 3 (never released)** (`0x42D482`), the update := `0x42D600`, the draw := `0x42D6B0`, **`+0x58` |= `0x40`** (screen space: the draw computes screen positions itself) and the clip `PARA`. The depth index is the placement's `(flags & 0x1C00) >> 10`: `0x4C00`/`0x4F00` → 3 → **154**; `0x800` → 2 → **152** [M]. All of these are **in front of the hero (150)** and of the `Ufos` children, the `Beestjes` and the explosion's 152 only ties with the shafts (the order within one depth is [H], §2.19.e).
- **Fields (the init; the doc of §2.11.c stands) [V; M]:** p0 → `+0x88` X period, p1 → `+0x98` Y period, p2 · 655 → `+0x90` x drift per tick (16.16), p3 → `+0x94` x ratio %, p4 · 655 → `+0xA0` y drift, p5 → `+0xA4` y ratio %, **p6 → `+0x80` the 4th argument of `0x40C270`: the blend byte** (0 = opaque, `0x42D887`–`0x42D89B`, `0x42D8BB`–`0x42D8CF`); `+0xB8`/`+0xBC`/`+0xC0`/`+0xC4` := the box (L, R, T, B) of **the clip's first pose** from `0x416480` (the union of the layers up to the keyframe with bit `0x80`): beanstalk (0, 95, −80, 1), shaft A (−20, 32, −40, 40), shaft B (−33, 47, −36, 37) [M].
- **Draw `0x42D6B0` [V; M]:** screen x₀ = `integer(+0x8C)` (the placement's x plus the drift) **− plane x · p3 / 100**; screen y₀ = `integer(+0x9C)` − plane y · p5 / 100, `+0x84` (the "lift" flag, bit 1 of the placement flags with W_A & 0xF ≥ 2 and `0x46441C` = 0) subtracting 16; **with a period the value is reduced by the C remainder** (`idiv`; the grid starts **one period left of / above** the first value and steps by the period while x < 640 and y < 560, `0x42D7F7`–`0x42D8E1`), **each copy is passed to `0x40C270(self, 1000, +0xA8 / 10, p6)` only if its box lies in x ∈ [−10, 330], y ∈ [−10, 250]** (plane `+0x3C` = 0, the L1 case; when the plane's `+0x3C` ≠ 0 and its depth is below `0x80` the window is x ∈ [−50, 370], y ∈ [−50, 290], `0x42D7B0`–`0x42D7D6`); **a layer with no period on an axis is passed on that axis without any cull** (the blit's own clipping then discards it; [M], 0.1's shafts are blitted at every camera). The drift accumulators are zeroed whenever the integer part is a multiple of the period.
- **The `+0xA8 / 10` argument is a rotation, not a horizontal sway (correction of §2.11.c):** the sway state (bit 0 of the flags with `W_A & 0xF` ≥ 1: `+0xA8` ±640, speed up to ±47, `0x42D4BB`–`0x42D4FA`, tick `0x42D60F`–`0x42D673`) is passed as the **3rd argument of `0x40C270`**, which `0x40C2D1` masks with `0x3FF` (the rotation, 1/1024 turn, §2.40.d's `TREE`): ±64 units = ±22.5° [derived]. No playfield placement of 0.0–0.2 has bit 0 set (`0x4C00`, `0x4F00`, `0x800`), so this changes nothing in the first world's playfields; the unit and pivot are [H] as in §2.17.
- **The blend (p6) [V code; the runtime path is [H] as §2.41.g]:** in `0x40C270`, a non-zero 4th argument with `0x469A00` = 0 (software path) calls `0x40A510` (`0x40C759`–`0x40C770`), **the same checkerboard copy** as the `Water`'s blend byte (§2.41.g); with `0x469A00` ≠ 0 the value (80 of 255) is the factor of a real alpha blend (`0x40CD03`–`0x40CD18`: the queue entry's word `+0x46` := the argument, 255 for 0). The shafts are the only blended `Parallax` of the first world's playfields.
- **0.0 (`Parallax` idx 0, record 7, (1252, 568), flags `0x4C00`, params 1280, 80, 0, 150, 0, 150, 0):** the beanstalk strip; screen x₀ = (1252 − 1.5 · cam x) mod 1280, a copy every 80 px of screen y with y₀ = (568 − 1.5 · cam y) mod 80. **Camera x ranges (any camera y) in which at least one copy passes the cull [M]: [0, 51], [615, 905], [1468, 1758], [2322, 2611]** (the next, [3175, 3465], is beyond the level: 0.0 is 3168 px wide, the camera ends at 2848 [derived]).
- **0.1:** (a) idx 28, (222, 528), flags `0x4F00` (field 3, depth idx 3 → 154), params (640, 80, 0, 150, 0, **120**, 0): the same strip, x period 640, **y ratio 120 %**, 15 camera-x ranges over [0, 6032], the first [0, 218], [355, 645], [782, 1071], [1208, 1498], [1635, 1925], [2062, 2351], [2488, 2778], [2915, 3205]; (b) idx 57 (6215, 387) and idx 58 (6251, 366), flags `0x800` (field 0, depth idx 2 → 152), params (0, 0, 0, **100**, 0, **100**, **80**): one blit each at (x − cam x, y − cam y), **blended 80**, in front of the hero, created from cam x ≈ 5815 (A) / 5851 (B) and visible from cam x ≈ 5875 (A) / 5898 (B) to the level's right end (6032): light shafts at the far right end of 0.1 near the `Exit` (6262, 432) [derived from the boxes].
- **The existing backdrop code** (`render.py` `_sky_offsets`, `BackdropCache`) already implements the same draw rule for the backdrop planes (§2.11.c). It was written for plane-relative periodic layers and p6 = 0; it does not cover (i) the playfield plane's placement list, (ii) the foreground depth (draw after the hero), (iii) a period-less layer, (iv) the blend.

**Implemented (S0-13, `engine/ballon.py`):** B1–B8 of §2.42.j are built (B8: Foreground, Parallax, the 0.0 golden image and the blend are the same card's first brief). Still [H]: the balloon's scale pivot (the entity's origin), the entity order (a balloon first updates the tick after its spawner made it, a bomb in its creation tick, an explosion from the next), the debris motion and its draw (0x42FF10/0x42FF80; the `TAI` trails are not drawn), the despawn phases and the blend path.

#### §2.42.h Corrections to earlier sections (this PR)

1. **§2.11.c** ("What it shows on screen was not looked at [H]", "p6 … its meaning is [H]", "random horizontal sway"): plane 0's `Parallax` is the **foreground beanstalk strip**, drawn at depth 154; p6 is the **blend byte**; the sway is a **rotation**; the cull window has a second form (§2.42.g). §2.11.c's rule for the draw itself, the periods and the ratios was right.
2. **§2.12.b** (`Hidden by design (AC6)`: "`Parallax` is drawn, but as a layer"): the rule stands, and the playfield `Parallax` is among them: its 1 placement in 0.0 is **drawn by the original, not hidden**.
3. **§2.11.a** (depth index and the hero at 150): `Ballon`'s balloon uses depth indices ≥ 8, which are **plane depth − index** (`0x416920`), not the table `0x464B48`; the table is for 0..7 only.
4. **`first-world-census.csv`:** the reason text of the `Parallax` rows ("a playfield Parallax is not drawn [H]") and of the `Ballon` / `Foreground` rows ("unmapped name") now point at §2.42.
5. **§2.11.f step 7** ("`Ballon`'s bomb sets the shake to 6"): confirmed and located: `0x4298C0`, once per bomb, at the explosion, not when the bomb is dropped.

#### §2.42.i Known answers (numbers only; the builder's test constants)

| Case | Input | Output |
|---|---|---|
| Spawner ticks | p0 = 140, hero on the plane | balloons at ticks 1, 141, 281 |
| Balloon at creation | camera (3800, 100), hero x 3900 (3900 & 31 = 28) | x 3740, y 228, `vx` 131072, `vy` −131072, `s` 500000, depth idx 8 |
| Chase, static hero (3900, 300), STA1 box | ticks 1 / 10 / 40 / 100 | (3742, 226) `vx` 147456 `vy` −118784 `s` 503000 / (3773, 214) `s` 530000 / (3874, 201) / (3900, 199) `s` 800000 |
| Depth changes | the same | idx 7 at tick 135, 0 at 168, 1 at 197, 2 at 220, 3 at 238 |
| Drop | the same | tick 168, `s` 1,004,010, bomb at (3931, 210), sound `0x44` |
| Release | the same | tick 316, `s` 2,012,430 |
| Bomb, floor 340 | bomb (3931, 210) `vx` 0 | explodes 45 ticks later at (3931, 340), `vy` 376832, shake 6, sound `0x0B`, `0x42FD40(self, 1)` |
| Bomb speed | hero walking 2 px/tick | bomb `vx` 65536 |
| Explosion | `ZWEI` box | (−31, −44, 30, 2) around (x, y), flags `0x200020` for 10 hero ticks |
| Foreground | 0.1 (190, 317) / 0.2 (36, 237) | clip `NONE`, pose 0 for 40 updates; rectangle (172, 277)–(212, 318) / (18, 197)–(58, 238); depth 147 |
| 0.0 beanstalk, cam (0, 0) | placement (1252, 568), params 1280/80/0/150/0/150/0 | blits at x −28, y 8, 88, 168, 248, 328 (scale 1000, rot 0, blend 0) |
| 0.0 beanstalk, cam (100, 100) / (3000, 200) | the same | no blit |
| 0.0 beanstalk, cam (700, 100) / (800, 100) / (900, 100) | the same | x 202 / 52 / −98, y 18, 98, 178, 258 |
| 0.1 beanstalk, cam (0, 0) / (100, 100) / (3000, 200) / (6032, 208) | (222, 528), 640/80/0/150/0/120/0 | x 222, y 48, 128, 208, 288 / x 72, y 8 … 328 / x 202, y 48 … 288 / x 134, y 39, 119, 199, 279 |
| 0.1 shaft A / B, cam (100, 100) / (6000, 100) | blend 80, depth 152 | one blit (6115, 287) / (215, 287); (6151, 266) / (251, 266) |

#### §2.42.j Builder list (one card, S0-13)

B0. **Synthetic fixtures only**; the numbers of §2.42.i as test constants; boxes, sprites and the `Explosions` record from the user's install at run time (as for §2.39); **widescreen: `state.view_w`, never a literal 320** (the spawn x uses the camera's left edge, the Parallax cull window is x ∈ [−10, `view_w` + 10] (the original's 330 = 320 + 10) and its grid loop must run at least to `view_w` + one period, not stop at the literal 640).
B1. **`Ballon` spawner** (`engine/ballon.py`): entity per placement in the §2.13.f window with field 2 (`new_ballons(level)`), countdown and period from p0, the balloon created at the camera's left edge with the §2.42.d fields; hidden (no draw); a re-created spawner starts at 0.
B2. **The balloon**: the chase `0x413AB0` as one pure function `chase(e, tx, ty, vmax, acc)` (C truncating division, 16.16, the snap) with the §2.42.i answers; the two phases, the strict thresholds, the depth indices, `s += 3000` / the geometric growth, the one-shot drop flag, the release at `s` > 2,000,000; the random source is the §2.19.f LCG (a seam so the test fixes it).
B3. **The bomb and the explosion**: creation offset (31, 11), `vx` = balloon `vx` / 2, gravity `0x2000`, the velocity-then-position order, the floor probe through the engine's floor function with the **"y − f < 8" rule** (no explosion otherwise), the explosion as an `Explosions.ZWEI` entity with the §2.42.e flags for **10 hero ticks**, the hurt through the engine's existing contact path with the **spin exemption off**, the `0x414130` marker through the engine's existing enemy-hit path (`engine/hits.py`), shake 6, sounds `0x44` and `0x0B`, eight debris with no flags.
B4. **Draw order**: the balloon at scale `s / 1000` and the depth rule of §2.42.d (indices ≥ 8 below the playfield tiles), the bomb at 148, the explosion at 152; the scale's pivot is [H] (document the choice in the code).
B5. **`Foreground`**: a placement role `Fore` that draws its record's **first clip's pose 0** at depth 147 (after the tiles, before the hero), no behaviour, no box; the census rows `Foreground` flip to `tested`; a record without clips draws nothing.
B6. **Playfield `Parallax`** (`render.py`): extend the draw rule of `_sky_offsets` to the **playfield plane's `Parallax` placements** with the C-remainder grid, the one-period-left/up start, the §2.42.g cull window, the period-less (single blit, uncullled) case, the depth 154/152 (after the hero), the placement-flag spawn (`0x4000` at build, otherwise the window); the clip's first-pose layers composed (the beanstalk has three); **resolve the record by index, not by name** (`_resolve_parallax` finds the first `Parallax` record by name; the eight records share it).
B7. **The blend**: the shafts through the §2.41.g stipple (`engine/water.py: stipple`), default = the stipple, the 80/255 alpha behind the same documented flag as `WAV3` (Q94 a); no new switch.
B8. **0.0's golden image changes** (the beanstalk column over the cameras of §2.42.g). It is the *original's* behaviour, so it is allowed (roadmap 53 §A11); the card's handoff must say so, give the new golden's camera x range list, and keep the `--authentic` output identical to the default (both draw it). 0.1 gains three layers.
B9. **Not in S0-13**: `Ballon` in other worlds (4.0 has one; its placement parameter and flags differ [not read]), the 69 other `Foreground` placements, the backdrop `Parallax` sway (no placement uses it).

#### §2.42.k What stays open (Q95)

(a) **Footage:** no frame of the retail game was compared (the capture's camera position is unknown): that the beanstalk column is visible exactly in the camera ranges of §2.42.g, and that the bomb's explosion hurts as §2.42.e says, are [V code, M emulation], not observed in a running `LOMAX.EXE`. (b) Whether anything searches for the **record or the clip name** `Foreground`/`NONE` at run time (§2.42.f). (c) The **scale pivot** of the balloon (`0x40C270`'s scaled path) and the **rotation unit/pivot** of the `Parallax` sway. (d) The **order inside one depth bucket** (the shafts and the explosion at 152; the `Ufos` children). (e) The **entity order of a balloon created in a tick** (the same tick or the next, depending on the free slot; the table's first tick is the one after the creation) and of the explosion against the hero's tick (the 10-tick count assumes the entity pass first). (f) The runtime path of the **blend** (software stipple or alpha 80/255, as Q94 a). (g) The **debris motion** (`0x42FF10`, `0x42FF80`; the harmless flags are [V]). (h) `Ballon` in **4.0** and the other `Foreground` placements.

### 2.43 The weapon select screen — the wheel: how it opens and closes, the ring, the turn, what it freezes, its sounds (2026-12-20, S0-15)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md), card S0-15; the maintainer's rule: "fully recreate weapons used in those sections **with select screen**") by the same read-only pass as §2.39–§2.42: an `objdump` listing of `LOMAX.EXE` (outside the repository) read over `0x430BA0`–`0x431110` (create `0x430BA0`, update `0x430C90`, draw `0x430FA0`), the hero tick `0x40FB70`–`0x40FD41` (the opening test), its tail `0x411394`–`0x412393` (clip selector, input restore, camera), the entity loop `0x40EE50`–`0x40F03F`, the tick order `0x404C5B`–`0x404C9F`, the input poll `0x416660`–`0x4168DF`, the sound request `0x40D5F0`, and the table data at `0x4639C0`/`0x464400`. The three wheel handlers then ran **unchanged under Unicorn** (`wheel_emu.py`: real create, update, draw, the real clip machinery `0x416140`/`0x4161B0` fed `MAIN.WLD`'s `Icons` records; only the sound request, entity allocation, the actor blit `0x40C270` and the two music calls `0x40E110`/`0x40E150` are stubbed and logged), and a 60-line pure-Python model of them (`wheel_ref.py`) was checked **tick by tick** against that run on seven scripted sessions (40–200 ticks each: idle, Left held, Right held, mixed with a wrap, close from full, close during the opening, close during a turn): **0 mismatching ticks** for the six icon positions, the front flag, the front icon's pose, the sounds, the selection and the release tick; two deliberate mistakes in the model (1° off at one tick; one icon 1 px low) were caught (46 and 60 bad ticks). The opening test of the *hero's* tick (§2.43.b) and the freeze (§2.43.g) are **code reading** — the hero tick was not run. The retail recording `defeat_lemming_original.webm` (frames 17–66, outside Git) shows the ring: it was compared for **geometry** (§2.43.k) and agrees.

**Reproduce** (scratch scripts outside the repository in `artifacts/s0-15/`, not committed; they read the EXE and `MAIN.WLD` only at run time and print integers):

```
objdump -d -M intel "$LOMAX_GAME_DIR/LOMAX.EXE" > /tmp/s015/dis.txt     # then read 430ba0-431110, 40fb70-40fd41, 411394-412393, 40ee50-40f03f, 416660-4168df
python3 -I icons_dump.py Icons ; python3 -I icons_dump.py Hero       # every layer of every pose of the six icon clips and of WAHL: type, step, dx, dy, size, flags, palette slot
python3 -I scen.py A|B|C|D|E|F|G|H ; python3 -I scen2.py              # the real handlers: open, Left/Right held, close, close mid-open, close mid-turn, wrap, lock, app pause
python3 -I anim_seq.py                                                  # the front icon's pose per tick for each of the six selections
python3 -I wheel_ref.py ; python3 -I mut.py                             # the model vs the real handlers: 0 mismatching ticks; the two mutations are caught
python3 -I demo_sel.py ; python3 -I demo_ctx.py DEMO04N1.DAT           # Select runs in the attract demos
```

#### §2.43.a Verdict

1. **The wheel is a ring of the six `Icons` clips (`EINS ZWEI DREI VIER FUNF SECH`) around the hero's body, opened and closed by the `Select` key (`0x0100`, Space in the original) and turned by Left/Right.** It is created by the hero's tick when `Select` is **newly pressed on the ground** with none of the held bits `0x000F` (look down, look up, run) and no state `0x81` (not airborne, not already open); it opens over 30 ticks (the ring grows from the hero's centre to a radius of 39 px while it spins 180°), then waits; **Left/Right turn it one entry per 15 ticks** while held; **`Select` pressed again closes it** over 28 ticks (the ring shrinks and spins). **There is no confirm and no cancel**: the selection `0x52C58C` is changed the tick a Left/Right is accepted and stays whatever it is when the ring closes. Nothing else (no weapon key, no Jump) closes or confirms it.
2. **The game is frozen while it is open — it is not "the level keeps running".** The entity loop `0x40EE50` runs only the entities flagged `0x4000000` (the wheel itself and the HUD) while hero state bit `0x80` is set; the hero's own tick skips everything between the opening test and the clip selector; **the camera does not move**; nothing can hurt, kill, drown or push the hero. Drawing is not gated, so the world stays on screen, still.
3. **The wheel shows no count and never greys an entry.** It draws six icons only; an entry whose count is 0 is selectable and looks like any other (the HUD's count and its blended icon (§2.12.d) are separate and follow the selection immediately). The front icon (at the top) is opaque and animates; the other five are drawn through the half-transparent blend (4th argument `0xA0`); while the ring is opening or closing all six are blended.
4. **Section 0 needs the full wheel even though it uses one weapon** (maintainer decision): the six icons, all six selectable, selection persisting, in every level.
5. **Corrects §2.12.c, §2.14.f and §2.28.a** (§2.43.l): `0x8000` is **Left** and **increments** the selection, `0x2000` is **Right** and **decrements** it (both wrap 0↔5); `Select` is no longer "[H]"; the HUD's `0xA0` is the blend byte, not a "grey".

#### §2.43.b Opening: the hero's test (`0x40FC9D`–`0x40FCD6`) [V by reading]

The hero tick `0x40FB70` returns at once when the application is paused (`0x52C5F8`, `0x40FBB7`) or the hero is in the frozen state `0x10000000` (`0x40FBC4`, derived from state `0x4000000` by `0x40EE92`). It clears this tick's input words (`0x464438`, `0x464434`) before the test when the hero is dying (state `0x10`) or the lock `0x52C52C` is set (`0x40FBE7`–`0x40FBF8`) or the helicopter is out (`0x8000` and `0x10000`, `0x40FC03`–`0x40FC17`). Then, in this order and before any movement:

| Test | Address | Meaning |
|---|---|---|
| `0x464439` bit 0 | `0x40FC9D` | `Select` (`0x0100`) **newly pressed** this tick (the poll sets `0x464438` = held & ~previous held) |
| `0x464434` & `0x000F` = 0 | `0x40FCC4` | none of look-down `0x0001`, (`0x0002`: no keyboard source), look-up `0x0004`, run `0x0008` is held |
| state `0x49C4C4` & `0x81` = 0 | `0x40FCCD`–`0x40FCD4` | on the ground (bit `0x1` clear), wheel not already open (bit `0x80`) |
| `call 0x430BA0` | `0x40FCD6` | create the wheel |

Nothing else is tested: **not** speed (the footage shows it opening on a hero who was running), **not** ducking, rolling, hurt, a held weapon, the water capture (`0x201` has bit `0x1`) or a rope (state not read here; [H] which rope/ledge states carry bit `0x1`). The weapon key mask (`0x0080`) is not involved; `Select` is the fixed bit `0x0100` (slot 7 of the key table, §2.28.a). After the call (same tick, `0x40FCDB`–`0x40FCF2`): state bit `0x80` set ⇒ the hero's input words are zeroed and execution jumps to the tail `0x411394`: **no movement, no gravity, no contact test, no timer in that tick**. The tail's clip selector then sets `WAHL` (row 2, `0x4114AE`–`0x4114C4`: `0x52C568` = 0 and state `0x80`; set-if-different, `0x416110`) in the creation tick itself.

#### §2.43.c The wheel entity (`0x430BA0`) [V; M by emulation]

`0x412800(0, "Icons")` (record at `0x4669D0`, the `MAIN` `Icons` record, index 8) allocates the first free slot of the **second entity bank** (slots 33–64, mask `0x59E768`; the first argument 0 tries it first, the first bank only when it is full). Fields:

| Field | Value | Meaning |
|---|---|---|
| `+0x3C`/`+0x40` | hero `0x59F23C` / `0x59F240` (integer x, y = the feet), **y − 16 when the hero's plane record `+0x42` = `0x2EE`** (the 75 % zoom plane, §2.11.a: only a zoomed section; section 0 has none, so never in section 0) | the entity's own origin; overwritten every tick by the ring (below) |
| `+0x60` | −1 | depth index −1 ⇒ depth 249 (`0x416920`, v < 0 → 248 − v): in front of the hero (150) and the foreground `Parallax` (154); against the HUD (also −1) the order inside the bucket is [H] |
| `+0x80` | 0 | **radius** (0–60) |
| `+0x84` | (6 − selection) · 60 | **ring angle**, degrees (0–359; kept modulo 360, `0x430E6D`–`0x430E92`) |
| `+0x88`/`+0x8C` | x / **y − 20** (after the zoom correction) | the **ring centre**: fixed at creation (the hero cannot move while it is open) |
| `+0x90` | 0 | **turn counter**: 0 = idle, +15 / −15 = a turn in progress (Left / Right), 100 = closing |
| `+0x94`/`+0x98`/`+0x9C` | 0 | the **front icon's clip state** (position word, `+0x6C`, keyframe word `+0x6E`), saved between the six clip switches of one tick |
| `+0x58` | `0x4000000` | "runs even while the hero is in the wheel state" (§2.43.g) |
| `+0x18` / `+0x1C` | `0x430C90` / `0x430FA0` | update / draw |
| hero state | \|= `0x80` | the wheel is open (set here, `0x430C3E`; **cleared only by the wheel's own release**, `0x430D64`–`0x430D6E`: no other write of bit `0x80` exists [V by scan of every store to `0x49C4C4`]) |
| sound | `0x40D5F0(0, 0x17)` | `ICONIN` (§2.43.h) |
| world-kind byte `0x46645A` of the loaded section's entry | = 5 ⇒ `0x40E110` (pause the CD music) | only the table's entry 21 has kind 5; section 0 is kind 0: **no music change** (§2.43.i) |

#### §2.43.d The update, every tick (`0x430C90`) [V; M by emulation]

The entity loop runs it **before** the hero in a tick (`0x404C6F` then `0x404C74`), so the creation tick has no update; the first update is T + 1 (T = the tick the hero created it). With `lock` = `0x52C52C` ≠ 0, `paused` = `0x52C5F8` ≠ 0, `held` = `0x464434`, `new` = `0x464438` (the **raw** words of this tick: §2.43.f), `r` = radius, `a` = angle, `n` = turn counter:

1. **Close request** (`0x430CB4`–`0x430D0D`), only when **not** `lock`: if `new` has `0x0100` and `n ≠ 100`: `n := 100`, `r −= 2`, sound `0x18`. Not gated by `paused` (a press while paused closes the ring as usual) and not by the radius or the turn (a press during the opening or a turn closes at once, aborting the turn; the selection already stepped stays).
2. **If `paused`: skip 3–5** (the position block 6–7 still runs, no clip advance).
3. **If `r < 60`** (`0x430D20`–`0x430D93`): if `n ≠ 0` (closing): `r −= 2`, and **if `r ≤ 0`: release the entity, clear state `0x80`, return** (the hero's tick of the same tick runs normally); else `r += 2`; then `a += 6`. **Input is not read while `r < 60`.**
4. **Else (`r ≥ 60`) and `n = 0`** (`0x430D98`–`0x430E33`): unless `lock`, a held `0x8000` (**Left**) sets `n := 15`, `selection := (selection + 1) mod 6`; otherwise a held `0x2000` (**Right**) sets `n := −15`, `selection := (selection − 1) mod 6` (Left wins); either plays sound `0x41`, and **zeroes the front icon's saved clip state** (`+0x94`/`+0x98`/`+0x9C` := 0, `0x430E0F`–`0x430E2D`). Held keys are read as a level, so holding keeps stepping every 15 ticks.
5. **Turn** (`0x430E35`–`0x430E6D`, also in the tick the step was accepted; reached only from branch 4 or when `r ≥ 60`): `n > 0` ⇒ `n −= 1`, `a −= 4`; `n < 0` ⇒ `n += 1`, `a += 4`. In a closing ring `r < 60` always, so branch 3 jumps over this block: `n` stays 100 until the release.
6. `a := a mod 360` (negative + 360).
7. **The ring** (`0x430E92`–`0x430F89`), for `i` = 0…5 in the order `EINS ZWEI DREI VIER FUNF SECH`: set the clip `i` (`0x416140`: **resets the clip state**), `θ = (a + 60 i) mod 360`, `idx = ⌊28444 · θ / 10000⌋` (a 1024-step circle), then `x = centre x + trunc(S[idx] · r / 24966)` and `y = centre y − trunc(C[idx] · r / 24966)`, where `S` = the `i16` table at `0x4639C0` (1024 entries, amplitude 16384, **followed by its first 256 entries again**) and `C[idx] = S[idx + 256]` (`[0x464400]` = `0x463BC0`). So θ = 0 is the **top** (`y − r·0.656`), θ grows **clockwise**, the radius at `r` = 60 is **39 px** (`16384 · 60 / 24966` = 39.4; the table's rounding gives 33/34 at 60° steps, §2.43.j).
8. **The front icon** (`0x430F19`–`0x430F77`): when `r = 60` **and** `idx < 10` or `idx > 1010` (θ ∈ {356…359, 0…3}), restore the saved clip state into the entity (`+0x6A`/`+0x6C`/`+0x6E`), **advance the clip one tick unless `paused`** (`0x4161B0`: position `+= rate`, pose = position >> 8, wrapping), and save it back. All other icons keep the freshly reset state = **pose 0**, so only the front icon animates.

Timeline with T = the creation tick (selection s, ring angle at T = (6 − s)·60): radius T+k = 2k for k ≤ 30; angle T+k = (6 − s)·60 + 6k, **= (6 − s)·60 + 180 at T+30**, which puts icon `i` = (s + 3) mod 6 at θ = 0; **the front icon is therefore, per selection 0…5, `VIER FUNF SECH EINS ZWEI DREI`** — exactly the HUD's clip table `0x466818` (§2.12.d); input is read from T+31. Close pressed in tick C (`r` = 60): `r` = 56 at C, then −2 per tick, **released in tick C + 28** (the entity loop, before the hero's tick: the hero acts that tick); angle +6 per tick from C. Close pressed during the opening in tick C: `r` after C = `r(C−1)` − 4, released after `⌈(r−4)/2⌉` more ticks.

#### §2.43.e The draw and the art (`0x430FA0`) [V; M by emulation of the real draw]

The draw **recomputes the ring** (same formulas, no state change except the clip resets) and queues six actor blits `0x40C270(entity, 1000, 0, blend)`: scale 1000 (100 %), rotation 0, **blend = 0 for the front icon** (`r` = 60 and `idx` in the front window) **and `0xA0` for every other icon, and for all six while `r < 60`**. `0xA0` is the same blend byte as the `Water`'s and the `Parallax`'s (§2.41.g, §2.42.g): on the software path a **checkerboard** (a pixel is kept iff the sprite-local x + y is odd), on the hardware path an alpha of 160/255 [blend path H, Q96 c]. The front icon is drawn with the clip state restored from `+0x94…` (its animated pose); the others at pose 0. **The icon at the ring position is drawn at the entity origin + the layer's (dx, dy) = (−8, −8): an 18 × 17 sprite whose top-left is 8 px left of and above the ring point.** The entity has no screen-space flag: it is **world space** (the actor blit subtracts the plane's camera). Depth 249 (§2.43.c).

**The six `Icons` clips** (record 8 of `MAIN.WLD`; clip box (−5, −5, 4, 4); [V by decoding, `icons_dump.py`]). **Every pose is exactly one layer** (every keyframe carries flag `0x80`), all 18 × 17 px, (dx, dy) = (−8, −8), **palette slot 0** (the `ANIM` chunk's slot word `flags & 0x7FFF` is 0 for sprite types 67–72 and 117; `art.head_palette(…, 0)`):

| Clip | Rate | Poses | Ticks per loop `⌈poses·256/rate⌉` | Sprite type, sub-frame (`step`) per pose |
|---|---|---|---|---|
| `EINS` | 60 | 10 | 43 | 67: steps 1…10 |
| `ZWEI` | 34 | 8 | 61 | 68: steps 1…8 |
| `DREI` | 80 | 8 | 26 | 117: steps 1…8 |
| `VIER` | 64 | 12 | 48 | 69: steps 1,1,1,1,2,3,4,4,4,4,3,2 |
| `FUNF` | 68 | 4 | 16 | 70: steps 1…4 |
| `SECH` | 64 | 19 | 76 | 71: steps 1,1,1,1,1,2,3,…,12 (poses 0–15); 72: step 1 ×3 (poses 16–18) |

**The hero clip while open: `WAHL`** (record `Hero`, 30 poses, 70 keyframes, rate 47 ⇒ 164 ticks per loop, box (−6, −39, 6, −1); selector row 2, §2.6.2 a). **Each pose is a run of layers closed by the `0x80` body layer; all layers use palette slot 0:** body = type 47 (flags `0x80`), the helmet overlay = type 48 (flags `0x01`: hidden when no helmet is worn, §2.28.c), and in poses 9, 10, 11, 14, 15, 16, 17, 20, 21, 22 a third layer = type 49 (flags `0x00`, always drawn). Per pose (steps, offsets, sizes): poses 0–4 and 26–29: body step 3 at (−18, −46) 40×47 + overlay step 3 at (−6, −59) 16×24; poses 5 and 25: step 2: body (−17, −47) 38×48 + overlay (−5, −60) 14×25; poses 6–24: step 1: body (−16, −48) 38×49 + overlay (−5, −61) 14×25; the type-49 layer: step 1 at (−4, −42) 18×24 (poses 9, 11, 14, 17, 20, 22) or step 2 at (−4, −40) 18×23 (poses 10, 15, 16, 21). Paint order = keyframe order within a pose (type 49 first, then overlay, then body, as listed in the clip). **The engine flattens `WAHL` per `step` today (level.py: "stay on the per-step table [H]"); it has 30 poses on 3 body steps + the extra layer, so S0-18 must read it per `0x80`-closed run** (§2.46.e) and draw all layers.

#### §2.43.f The input: what is read, what is swallowed, and why held keys do not re-trigger [V by reading; M for the poll]

- **The wheel reads the raw words** `0x464434` (held) and `0x464438` (new) **in the entity phase, before the hero's tick.**
- **The hero never sees them while it is open:** the hero's tick zeroes both (`0x40FCE6`/`0x40FCEC`) before the tail, **so every key — Left, Right, Jump, the weapon key, throw, drop-helmet, look keys — is swallowed for the hero** (Jump does not jump, `0x0080` does not use the weapon).
- **They are restored before the tick ends** (`0x4120B2`–`0x4120CE`: the values the hero's tick saved on entry, `[esp+0x10]`/`[esp+0x12]`, are written back) — so the next tick's poll computes `new = held & ~previous held` from the **true** previous state: **holding `Select` does not re-close the ring** (the demo recordings show the same: Select held 7–13 ticks, then the wheel used, §2.43.j).
- **Pause** (`P`, `0x0800`) is handled by `0x403F40` from `0x464438` before everything and works while the wheel is open (the wheel keeps its state: §2.43.d 2).
- **`lock` (`0x52C52C`, set by the Exit run, the lift, …) cancels the wheel's input** (no step, no close) — the open ring just waits; `0x40EE50` recomputes the lock every tick from `0x59F174`.

#### §2.43.g What is frozen and what keeps running while the wheel is open [V by reading; M for the gate]

- **Entity updates.** `0x40EE50` sets its "run the normal entities" flag only when the application is not paused **and** the hero state has neither `0x4000000` nor `0x80` (`0x40EE6F`–`0x40EE7B`); an entity then runs only if its flag `+0x58` has `0x4000000` (`0x40EF70`) — a scan of every store of that flag found exactly two entities: the **HUD** (`0x42A317`, `0x4000040`) and the **wheel** (`0x430C6C`). Everything else stops: enemies, `Water`, platforms, trees, pots, coins, particles, the `Ballon`'s bomb, the `Exit`, every sound lock counter in those handlers. **Draw is not gated**: the frozen world stays on screen. Entity clip animation that lives in a draw handler instead of an update would still run [H, none identified].
- **The hero's tick**: everything after the opening test is skipped (movement, gravity, ground follow, contact with enemies and items, the `0x59E938` hurt timer, the death timer `0x59C708`, the pit rule, the weapon and throw tests). **The hero's clip still advances** (`0x40FC91`, before the test): `WAHL` plays.
- **The camera does not move**: the camera section `0x4120E0`–`0x412393` is skipped when state `0x80` is set (`0x4120E5`). The hero's x clamp against the camera edges in the tail `0x411394`–`0x411480` still runs (no effect on a stationary hero).
- **Death, hurt, drowning, the water capture, a platform carrying the hero: none can happen** — their code is in the skipped part or in frozen entities. Which hero states can *carry into* the opening is §2.43.b (anything on the ground with no `0x000F`: ducking, rolling, mid-walk).
- **`0x59E788`** (a counter that `0x42FCCE` sets to 8) is decremented before the opening test (`0x40FBCF`–`0x40FBD9`) and so keeps counting; its meaning is [H] (Q96 d).
- **Runs on:** the HUD (its weapon icon and count follow the selection the tick it changes), the wheel, the hero's clip, the sound system, the pause key, the tick counter `0x52C564`.

#### §2.43.h Sounds [V; the table is §2.21.a]

All three go through `0x40D5F0(0, id)` — entity 0 = the hero, so the plane-depth and distance rules of §2.21.c always pass (the hero is at the screen centre) and the sound is subject only to the global gates (audio on, `UseEffects`, effects volume, the level running, the screen-transition fade).

| Id | Name | When | Address |
|---|---|---|---|
| `0x17` | `ICONIN` | the creation tick (hero tick, inside `0x430BA0`) | `0x430C4A` |
| `0x41` | `ICONSLCT` | the tick a Left/Right is accepted (once per step, with held keys every 15 ticks); also on a wrap | `0x430E07` |
| `0x18` | `ICONOUT` | the tick the close is accepted (once: a second press while `n = 100` is ignored) | `0x430D05` |

No sound for the release, for a refused step (during the opening, a turn, a lock) or for an empty entry. Not looped, not retrigger-locked (`0x40D5F0`, not `0x40D570`).

#### §2.43.i The wheel's own state: persistence, reset, music [V]

- The selection is the **global `0x52C58C`**, not a wheel field: it survives closing and reopening, a sub-level change and a section end (§2.38.b), and is rewritten only by the wheel (`0x430DC8`, `0x430DD2`, `0x430DF9`), the new-game reset `0x40EDC0` (`:= 1`, `0x40EDE3`; also `0x417A74`, the new-game path) and the attract-demo table (`0x41C9A0`). The wheel's **ring angle is rebuilt from it on every open** (`(6 − s)·60`); nothing else persists.
- The six counts (`0x466830`, §2.12.c) are **never read** by `0x430BA0`/`0x430C90`/`0x430FA0` [V by reading all three]: an empty weapon can be selected; whether it is usable is the weapon key's test (§2.14.f).
- **Music:** in a world whose kind byte (`0x46645A`, 24-byte entries from `0x466450`) is 5 (only table entry 21 of the 25 read) the wheel calls `0x40E110` at creation and `0x40E150` at release — the same pair as the application pause (`0x404A2A`/`0x404A8D`: pause/resume the CD track); **section 0 is kind 0: nothing happens to the music**.
- If the level is torn down while the ring is open (quit, sub-level end — neither can start while it is open) the entity is dropped with the entity table; the hero state is rebuilt at the level build [H, not exercised].

#### §2.43.j Known answers (numbers only; the builder's test constants)

Hero at (1000, 500), selection 1, created in tick T (all values from the **real handlers** under Unicorn, `scen.py`; the model of `wheel_ref.py` reproduces every one). Offsets are (x − hero x, y − hero y) of the entity origin; the sprite's top-left is origin + (−8, −8).

| Case | Result |
|---|---|
| Creation tick | radius 0, angle 300, centre (0, −20), entity origin (0, 0); sound `0x17`; state bit `0x80` set; flags `0x4000000`; depth −1; all six icons drawn at (0, −20) with blend `0xA0` |
| Opening, ticks T+k | radius 2k, angle 300 + 6k mod 360 (T+10: 20, 0°; T+29: 58, 114°; T+30: 60, 120°); no input read, no front icon, all blend `0xA0` |
| Ring at T+1 | `EINS` (−1, −20), `ZWEI` (0, −21), `DREI` (1, −20), `VIER` (1, −20), `FUNF` (0, −19), `SECH` (−1, −20) |
| Ring at T+15 (r 30, 30°) | `EINS` (9, −37), `ZWEI` (19, −20), `DREI` (9, −4), `VIER` (−9, −3), `FUNF` (−19, −20), `SECH` (−9, −36) |
| Ring at T+29 (r 58, 114°) | `EINS` (34, −5), `ZWEI` (4, 17), `DREI` (−30, 2), `VIER` (−34, −35), `FUNF` (−4, −57), `SECH` (30, −42) |
| **Ring at rest, T+30** (r 60, 120°) | `EINS` (34, −1), `ZWEI` (0, 19), `DREI` (−33, −1), `VIER` (−34, −39), **`FUNF` (0, −59) front, blend 0**, `SECH` (33, −39), the others blend `0xA0` |
| The six ring points at rest, θ = 0/60/…/300 | (0, −59), (33, −39), (34, −1), (0, 19), (−33, −1), (−34, −39) = centre (0, −20) + (0, −39), (33, −19), (34, 19), (0, 39), (−33, 19), (−34, −19); `idx` = 0, 170, 341, 511, 682, 853 (`S` = 0, 14145, 14217, 114, −14145, −14217; `C` = 16384, 8266, −8142, −16383, −8266, 8142) |
| Front window | θ ∈ {356, 357, 358, 359, 0, 1, 2, 3} (idx < 10 or > 1010) |
| Front icon's pose, selection 1 (`FUNF`, rate 68), per tick from T+30 | position 68, 136, 204 (pose 0 ×3: T+30…T+32), 272 … (pose 1 ×4: T+33…T+36), pose 2 ×4 (T+37…T+40), pose 3 ×4, then pose 0 ×3 …; the first pose is one tick short because the first advance is in T+30. Selection 0 `VIER`: 0×3, then 1…11 ×4 each; 2 `SECH`: 0×3, 1…18 ×4; 3 `EINS`: 0×4, 1×4, 2×4, 3×5, 4×4 …; 4 `ZWEI`: 0×7, 1×8, 2×7 …; 5 `DREI`: 0×3 1×3 … (3–4 ticks per pose) — `anim_seq.txt` |
| **Left held from T+1**, selection 1 | the first step is accepted at **T+31** (not before: the ring is still opening); sound `0x41` at T+31, T+46, T+61, T+76; selection 2, 3, 4, 5; turn counter 14 after the step tick, 0 at T+45; angle 116 (T+31), 112, …, 60 (T+45); the next step at T+46 (angle 56) |
| After the first Left step (T+31 → T+45) | `SECH` is the front icon at T+45 (θ = 0, pose 0 but its clip position is 132 = **the old `FUNF` icon's saved position 68 + `SECH`'s rate 64**: the saved state is shared, so the new front icon continues the old one's position; the state was zeroed at T+31 and the old `FUNF` advanced once from 0 → 68 in that tick) |
| **Right** from selection 1 | selection 0, turn −14 after the step tick, angle +4 per tick (124 at T+31); sound `0x41` |
| Wrap | selection 5 + Left → 0 (front `DREI` at θ=356 in the step tick); selection 0 + Right → 5 |
| **Close from full** (Select newly pressed in tick C ≥ T+30) | sound `0x18` in C; radius 56 in C (= 60 − 2 − 2), 54 in C+1, … `2` in C+27; **released in C+28** (`r` would be 0); angle +6 per tick from the angle at C; turn counter stays 100; hero state `0x80` cleared in C+28 **before** the hero's tick; a second Select in C+5 is ignored (no second `0x18`, same release tick) |
| Close during the opening (C = T+10, r 18 before) | sound `0x18` in C; radius 14 in C, 12, …, 2; **released in C+7** |
| Close during a turn (Left at T+31, Select at T+36) | selection stays 2; turn counter := 100; radius 56 in T+36; released T+64 |
| Lock `0x52C52C` = 1 during a turn | the turn runs to its end; no new step while locked (steps at T+31, then T+51 after the lock ends at T+50 with Left held); a Select under the lock does nothing |
| App pause `0x52C5F8` = 1 | radius, angle, turn and the front icon's animation freeze (T+10…T+20: radius stays 18; T+35…T+45: stays 46); resumes the tick after |
| Demos | the attract demos record `Select` for 7–13 ticks followed by Right/Left presses and a second `Select` ~100 ticks later (`DEMO04N1.DAT`: ticks 677–687 Select, 735/752 Right, 781 Select, 817 weapon key): the open → turn → close → use sequence of this section |

#### §2.43.k Retail footage [M, geometry only]

`defeat_lemming_original.webm` (maintainer's capture, outside Git; ≈ 3.67 px per game px): frames 17–66 show the wheel: frame 17 the hero running (the wheel opened on a **moving** hero), frame 20 the `WAHL` pose with six small framed icons at his centre (translucent), frames 23–38 the ring growing and spinning, frames 48–57 the full ring with the **top icon opaque and five translucent**, frames 60–66 a turn (the top icon translucent again). In frame 51 the six frame centres sit at 39.2 px (top and bottom) and 33–34 px / 19 px (the four others) from the ring centre — **the model's 39 / 33–34 / 19** — and the ring centre is ≈ 18 px above the hero's feet (model 20 − 0.5). The first frame the ring is visible to its first full-radius frame spans ≈ 0.5 s, the model's 30 ticks. The footage's frame rate is variable (≈ 31 fps) so per-tick timing was not measured there; the per-tick values above are the real handlers' [M by emulation].

#### §2.43.l Corrections to earlier sections (this PR)

- **§2.12.c / §2.14.f:** "left/right step `0x52C58C` through 0–5" gave no direction: **`0x8000` (Left, §2.28.a slot 0) increments, `0x2000` (Right, slot 1) decrements; both wrap.** Both sections now point here for the ring, close, freeze and sounds.
- **§2.28.a table, slot 7:** `Select` — "weapon wheel [H]" is now [V] (§2.43.b); Space.
- **§2.12.d draw 9 / §2.12.f:** the `0xA0` "greyed" [H] is the **blend byte** (§2.41.g, §2.42.g): a half-transparent draw (software checkerboard, or alpha 160/255), not a colour change; the *wheel* uses the same `0xA0` for every non-front icon regardless of count.
- **§2.21.e** (the "Weapon wheel open / close / cycle (not modelled)" row) stays valid; the row now has a spec (§2.43.h); S0-18 builds it.
- **§2.39.h (the sine table)**: `0x4639C0` is 1024 entries **plus its first 256 entries repeated** (1280 `i16`); `0x464400` = `0x463BC0` is the cosine view used here.

#### §2.43.m What the engine has / lacks

| Part | Engine today | S0-15 spec |
|---|---|---|
| Selection and counts | `GameState.weapon_select` (default 1), `weapon_counts` (6), carried across sub-levels (`sequence.py`), snapshot/restore | the same global; the wheel steps it (Left +1, Right −1, wrap) |
| HUD weapon icon + count | `engine/hud.py`: `Icons` clip by `weapon_select`, digits, "dimmed" at count 0 | follows the selection the tick it changes (the HUD runs while open) |
| `Select` key (`0x0100`) | **none** (`input.py` `Keymap` has no select; Space is bound to *jump* — the original's jump is `W`, Space is its `Select`, §2.28.b) | needs an `Input.select` level + a new-press edge **computed from the true previous state** (§2.43.f) and a **key-binding decision** (§2.43.n 1) |
| Weapon key (`0x0080`) | none | out of scope here (§2.14.f); swallowed while open |
| Opening test | none | §2.43.b |
| The ring entity (radius, angle, turn, close, release) | none | §2.43.c–d |
| The six icon clips drawn in a ring, front opaque / rest blend | none (`Icons` clips are loaded for the HUD only) | §2.43.e |
| `WAHL` pose while open | the hero clip `WAHL` exists; flattened **per step** (level.py), not per pose (30 poses, 3-layer poses missing) | per `0x80`-closed run, all layers, palette slot 0 (§2.43.e) |
| Freeze of entities, hero, camera while open | none | §2.43.g: only the HUD and the wheel update |
| Sounds `0x17` / `0x41` / `0x18` | in `SOUND_TABLE` (`ICONIN`, `ICONSLCT`, `ICONOUT`); never requested | §2.43.h, through `emit_sound(id, 0, …)` |
| Blend `0xA0` | the `Water`'s stipple (`engine/water.py`) and the HUD's dimmed icon exist | the same stipple for the five non-front icons; alpha path behind the existing flag (Q94 a) |
| Camera hold | `CameraRig` follows every tick | not advanced while the wheel is open |

#### §2.43.n Builder list (one card, S0-18)

B0. **Synthetic fixtures only**; the numbers of §2.43.j as test constants; clips, sprites and the sine table from the user's install at run time; **widescreen: `state.view_w`, never a literal 320** — the wheel has **no screen anchor**: it is world-space around the hero (centre = hero x, y − 20), drawn through the camera like any entity, so at 426 it looks and sits exactly as at 320; only its clipping at the view edge differs. `--authentic` and the default are identical (the original has no variant).
B1. **Input.** Add `Input.select` (level) and the new-press edge `select_new = select & ~prev_select_raw`, where `prev_select_raw` is the **real** previous key state (not the zeroed one the hero sees): keep the raw copy of the tick's inputs and give the hero an empty `Input()` while the wheel is open (§2.43.f). **Decision (maintainer, 2026-12-21, recorded by S0-16):** the original's `Select` is Space but the engine's Space is jump; **`Select` is bound to Tab, in both layouts (keysym and scancode, like `S` of FL79), Space stays jump, `E` stays the helmet throw, nothing else is remapped**; add Tab to the launcher/README key tables; a held Tab must not re-close the wheel (§2.43.f). The code must not guess: a `Keymap.select` field with the chosen default.
B2. **Opening** in `GameState.tick` at the hero's step: `select_new` ∧ grounded (state bit `0x1` clear in the engine's terms: not airborne, not jumping, not in water/rope states the engine maps to `0x1`) ∧ not run held ∧ not look keys held ∧ wheel not open ∧ not locked (exit run, lift, entry freeze, dying/hurt-input-cleared) ∧ not paused ⇒ create the wheel: sound `0x17`, hero → `WAHL`, hero movement skipped from this tick, input cleared for the hero.
B3. **`engine/wheel.py`** — (the sine table: `exe_tables.read_sine_table` returns 1024 entries; the cosine view is `S[(idx + 256) % 1024]`, identical to the original's 256 repeated entries) a small `Wheel` (radius, angle, turn, saved clip state) with `update(held, new, lock, paused)` and `ring_positions()` exactly as §2.43.d/§2.43.j (integers, C-truncating division, the 1280-entry table, front window idx < 10 or > 1010); a pure function test against the §2.43.j rows. Release in the tick the radius reaches ≤ 0, before the hero's step.
B4. **Freeze**: while the wheel exists run **only** the HUD and the wheel; skip `step_enemies … step_player`, the contact, the hurt/death timers and the camera; keep the hero's clip advancing (`WAHL`); keep sounds, pause, the tick counter.
B5. **Draw**: six blits in the order `EINS ZWEI DREI VIER FUNF SECH` at depth 249 (after everything, after the HUD), origin + (−8, −8), front icon opaque and animated (pose = saved position >> 8), the rest and all six while the radius < 60 through the stipple (`0xA0`); the shared saved clip state (the new front icon continues the old one's position, §2.43.j) is reproduced, not "fixed".
B6. **Selection**: Left → `(s + 1) % 6`, Right → `(s − 1) % 6`, immediately on acceptance; the HUD follows; nothing is confirmed on close; counts are never consulted.
B7. **Sounds**: `0x17` in the creation tick, `0x41` per accepted step, `0x18` per accepted close; none otherwise. World-kind-5 music pause is out of scope (no kind-5 section in the milestone; note it in the code).
B8. **Golden images** with the wheel open at T, T+15, T+30, T+31… (numbers of §2.43.j) at 320 and 426 (identical ring offsets); the world frozen under it (a regression test: an enemy's position is unchanged over a 60-tick open/close).
B9. **Not in S0-18**: the weapon key (`0x0080`) and the six weapons' use (§2.14.f), the pot's weapon pickup (p1 = 3, **which grants selection 4 `BUI1`, not the glide**: §2.44), world-kind-5 music.

#### §2.43.o What stays open (Q96)

(a) **The hero tick was read, not run**: the opening conditions (§2.43.b), the input restore and the freeze (§2.43.f–g) are code reading; nothing was observed in a running `LOMAX.EXE`. (b) **Which hero states carry bit `0x1`** (rope hang, ledge, the hurt hop, the death hop, jump-pad rise): the opening test is on that bit; for each the answer is whether `Select` opens the wheel there [H] (a death hop opens it only if bit `0x1` is clear). (c) **The blend path** of `0xA0` on the reference machines (stipple or alpha 160/255), as Q94 a. (d) `0x59E788` (§2.43.g) and any `0x59E938`-style timers that run before the opening test. (e) **Draw order inside depth 249** (HUD vs wheel) [H]. (f) The weapon key's use of the selection, the `0x59F1E0` glide count and the pot pickup (§2.14.f, §2.31) are not part of this spec. (g) The footage's per-tick timing (variable frame rate): geometry only (§2.43.k). (h) The level-teardown-while-open case (§2.43.i).

### 2.44 Weapon pickups from pots and the weapon HUD: which weapon `p1` grants, the icon's flight, the pickup, the ammo, the HUD, what persists (2026-12-20, S0-16)

Recovered for the milestone "Section 0 fully finished" ([`roadmap/53`](roadmap/53-section-0-milestone.md), card S0-16) by the same read-only pass as §2.39–§2.43: a capstone listing of `LOMAX.EXE` (outside the repository) read over `0x42C2E0`–`0x42C5E0` (the pot's post-hit update, whose `0x42C3C3`–`0x42C56B` builds the content), `0x42CB20`–`0x42CCF8` (the weapon icon's draw `0x42CB20` and update `0x42CB60`), the emitter `0x42B910`/`0x42B9B0`, the touch test `0x414390`, the clip advance `0x4161B0`, the HUD draw `0x42A390`–`0x42A77E`, and a scan of the whole `.text` for every reference to the six counts, their tables and the selection. The **real** create branch, update, draw, emitter, touch test and HUD draw were then run under Unicorn (`LOMAX.EXE` and `MAIN.WLD` read at run time; the sound call, entity allocation and release, `rand`, the record lookup `0x4162D0`, the floor probe `0x413B90` and the blit `0x40C270` stubbed and logged; the engine's own `Level.floor_probe` stands in for `0x413B90` and is [M], not the original's code). A Python model of §2.44.b–§2.44.f matches the real handlers on 17 388 compared ticks (6 icons × 2 hero directions × 5 pickup ticks × 3 floor functions, counts and sound and release tick included; 0 mismatches), and 8 mutations of the model (set → add, delay 39, latch 41, slot map, one amount, gravity, bob phase, friction) are all caught.

**Reproduce** (scratch scripts outside the repository in `artifacts/s0-16/`, not committed; they read the EXE and `MAIN.WLD` only at run time and print integers and clip names):

```
python3 -I xdis.py 42CB20 42CE00 ; python3 -I xdis.py 42C2E0 42C5E0 ; python3 -I xdis.py 42A640 42A7B0   # the listings read
python3 -I tbl.py                               # 0x466818, 0x466830, 0x466848, 0x466860 and the names 0x4669d0
python3 -I xref.py 49c4c0 59f1e0 59f320 46abb8 4777d4 52c544 52c58c   # every reader and writer of the counts and the selection
python3 -I sc1.py ; python3 -I sc2.py ; python3 -I sc3.py ; python3 -I sc4.py ; python3 -I sc5.py   # create, flight, pickup, touch box, poses
python3 -I sc6.py ; python3 -I sc7.py           # the real HUD draw: every count and selection
python3 -I model_w.py ; python3 -I mut.py       # the model vs the real handlers; the mutations
```

#### §2.44.a Verdict

1. **`p1` 2…7 builds one weapon icon whose counter is NOT the one `p1 − 2` suggests.** The item's index is `i = p1 − 2` (`0x42C53B`–`0x42C53E`), its clip tag is the `i`-th of `EINS ZWEI DREI VIER FUNF SECH` (the prologue table of `0x42C2E0`, §2.37.a), and the pickup writes the u16 that `0x466848[i]` points to — but `0x466848` is the count-word list `0x466830` **rotated by three** (`0x466848` = `0x46ABB8 0x4777D4 0x52C544 0x49C4C0 0x59F1E0 0x59F320`; `0x466830` = `0x49C4C0 0x59F1E0 0x59F320 0x46ABB8 0x4777D4 0x52C544`). So `p1` 2, 3, 4, 5, 6, 7 grant **selection 3, 4, 5, 0, 1, 2** (§2.44.b). **`p1` = 3, the only weapon pot of section 0 (0.2), grants selection 4: counter `0x4777D4`, icon `ZWEI`, five charges — not selection 1 (the held glide / high jump), which only `p1` = 6 grants and section 0 has none.** The milestone text that says otherwise (roadmap 53 §3.1, §2.25.b's "weapon icon 1", §2.43.n B9) is corrected by this card (§2.44.k).
2. **A pickup sets the count, it does not add to it.** `mov [counter], amount` (`0x42CC85`–`0x42CC94`): 8 charges and a pickup → 5. The amounts are the u16 table `0x466860` = **10, 5, 10, 5, 5, 5** for `i` = 0…5 (selection 3 → 10, 4 → 5, 5 → 10, 0 → 5, 1 → 5, 2 → 5). The cap (`cmp [counter], 99`, `0x42CCA4`) can never fire: the largest amount is 10.
3. **A pickup does not select the weapon.** `0x52C58C` has exactly these writers: the new-game reset (`0x40EDE3`, := 1), the password (`0x417A74`, := 1), the attract-demo setup (`0x41C9A0`) and the wheel (`0x430DC8`–`0x430DF9`) [V by scan of `.text`]. After picking up selection 4 with selection 1 held, the HUD still shows `FUNF` with a dimmed "0"; the new weapon appears there only after the player turns the wheel to `ZWEI`.
4. **The item is a short flight and then a hover, not a bounce.** Spawned at the pot's rest position with vy −5.5 and a sideways speed of ±1.25 that friction removes, it rises under gravity 0.1875, has **no wall or floor collision at all**, and — the first tick it is falling with the floor probe finding a floor less than 40 px below it — it **latches** and bobs ±0.25 px/tick in the air until it is taken or the sub-level is rebuilt. Class 3: never removed by the spawn/despawn window (§2.13.f).
5. **Pickup**: the hero's box against the icon's clip box (−5, −5, 4, 4), **inclusive**, from the 41st update; sound `0x40` `PICKUP4`; the icon stops drawing at once; its sparkles finish 20–25 ticks later and the entity is then released.
6. **The HUD** (`0x42A660`–`0x42A773`) shows the **selected** weapon: its `Icons` clip at (27, 30), its count mod 100 as `KLEI` digits at (35, 41) and (30, 41); at count 0 the icon is pose 0 only and drawn with the blend byte `0xA0`. Anchor: top-left, `x` never shifts in a wider view.
7. **Persistence** (all six counts and the selection are hero-global): kept over a death and its respawn, over `Exit`, over a spent continue credit; reset to 0 / 1 only by a new game or game over (§2.44.i). The 0.2 pot has no one-time flag, so it comes back after every rebuild.

#### §2.44.b `p1` → icon → counter → amount [V + M by emulation]

| `p1` | item index `i` = `p1 − 2` (`+0x84`) | item clip (`Icons`) | `0x466848[i]` = counter | selection (`0x466830[sel]`) | HUD clip of that selection | amount `0x466860[i]` | what the selection's use is (§2.14.f; not specified here) |
|---:|---:|---|---|---:|---|---:|---|
| 2 | 0 | `EINS` | `0x46ABB8` | 3 | `EINS` | 10 | consumer at `0x4211C1`–`0x421222` (hero state bit `0x1000000`, a per-entity counter `+0x84`; unidentified, S0-17/S0-21) |
| **3** | **1** | **`ZWEI`** | **`0x4777D4`** | **4** | **`ZWEI`** | **5** | **`BUI1`, state `0x80000`** (`0x4108D0`–`0x41093B`: sound `0x31`, count − 1; on the ground a launch with vy −4.0) |
| 4 | 2 | `DREI` | `0x52C544` | 5 | `DREI` | 10 | the `DREI` throw, state `0x40100` (the fire helmet, §2.46) |
| 5 | 3 | `VIER` | `0x49C4C0` | 0 | `VIER` | 5 | helicopter, state `0x8000` |
| 6 | 4 | `FUNF` | `0x59F1E0` | 1 | `FUNF` | 5 | the held glide / high jump |
| 7 | 5 | `SECH` | `0x59F320` | 2 | `SECH` | 5 | the bomb throw, state `0x900` |

The icon on the ground is the same clip as the HUD shows for the selection it grants (item clip = HUD clip in every row — an independent check of the rotation). The same mapping gates the one-time pots (jump table `0x42C048`, §2.31.c) and is what the engine already has in `hits.ONE_TIME_WEAPON_SLOT = {2: 3, 3: 4, 4: 5, 5: 0, 6: 1, 7: 2}`; §2.25.b's census wording "3 (weapon icon 1), 5 (weapon icon 3)" means the **item index** 1 and 3, i.e. selections 4 and 0. By counter slot (the engine's `weapon_counts` order) the amounts are `[5, 5, 5, 10, 5, 10]`.

Census consequence [derived from §2.25.b]: of the 66 `MEDIEVAL` pots, the 4 with `p1` = 3 grant selection 4 (planes 2, 4, 5, 6) and the 13 with `p1` = 5 grant selection 0 (the helicopter; planes 6, 7). **Section 0 (planes 0–2) has exactly one weapon pot: (4742, 624) in 0.2** [M, the repo's loader on the maintainer's install: placement 96, flags `0x2000`, params (3,), created by `Generator` 95 at (4556, 661), flags `0x8000`, p1 120].

#### §2.44.c What the pot builds (the weapon branch of `0x42C2E0`) [V, run under emulation]

At the tick the opened pot lands (§2.25.c: `vy ≥ 0` and `y ≥ +0x7C`; y := the placement y), content `p1` 2…7 (`+0xA8`) runs `0x42C3C3`–`0x42C56B`:

1. `0x412800(pot, "Items")` allocates the item in the second entity bank (slots `0x21`+; one pool slot; copies the pot's record, x, y, plane `+0x5E`, depth, class). No sound is requested here.
2. Depth index `+0x60` := **1**; **clip line `+0x7C` := pot y − 23** (the item is drawn only above it, i.e. it rises out of the pot's mouth, until its vy > 0); **delay `+0x80` := 40**; **y := pot y − 16** (`+0x40`/`+0x4A`); x = the pot's x.
3. **vx := +1.25 (`0x14000`) if the hero's vx `0x59F24C` ≥ 0, else −1.25 (`0xFFFEC000`)** (`0x42C412`–`0x42C42C`); **vy := −5.5 (`0xFFFA8000`)** (`0x42C52E`). The hero's vx is read on the landing tick, as for the helmet (§2.25.c).
4. The clip is forced to `TAIL` of the `Items` record and the 4-particle sparkle emitter is built into `+0x94` (`0x42C4FF`, §2.44.f); then `+0x90` := 1 (alive), `+0x88` := 0 (the latch), `+0x8C` := 0 (the bob counter), `[+0x00]` := the **`Icons`** record (`0x4162D0("Icons")`), update `+0x18` := `0x42CB60`, draw `+0x1C` := `0x42CB20`, `+0x62` := **3** (never despawned by a window), `+0x84` := `p1 − 2`; finally the clip is set to the table tag (`0x416140`, the same call as the helmet's, `0x42C561`). `+0x58` stays 0: **no `0x80000` bit, so the `Water` does not splash it** (Q94), no `0x10000` (not a hit target) and no mirror.
5. The pot's link `+0x4` is copied to the item and cleared in the pot (`0x42C558`–`0x42C55E`) [V]; for a `Generator` pot it is 0 already (`0x42C08F`), so for 0.2's pot it changes nothing. What it means for an ungenerated pot is [H] (Q97).
6. The pot's content := −200 (`0x42C56B`), as for every content (§2.25.c).

Created at (4742, 608) for the 0.2 pot, with `ZWEI`, index 1, vx ±81920 (±1.25), vy −360448 (−5.5), delay 40, clip line 601, depth 1, class 3, `+0x90` = 1, `+0x88` = 0. Whether the new item runs its first update in the creation tick or the next is [H] (the §2.23.i rule: next; Q70/Q97).

#### §2.44.d The update `0x42CB60`: order, flight, latch, hover [V, emulated; 0 mismatches]

Per update, in this order (`E` = the emitter, `L` = the latch `+0x88`, `n` = update number from 1):

1. **Emitter first** (`0x42B9B0(e, +0x94, enabled = +0x90, mask = L ? 15 : 0)`): §2.44.f. If `+0x90` = 0 (taken): return while any particle is alive, else release the entity (`0x412B80`); nothing else runs.
2. **Delay**: if `+0x80` ≠ 0 it is decremented (updates 1…40) and the touch test is **skipped**; with `+0x80` = 0 (update 41 on) the touch test (§2.44.e) runs; a hit ends the update (the item does not move that tick).
3. **Clip line**: if vy > 0 (the value left by the previous update) `+0x7C` := 20000 (no clip) (`0x42CBC0`–`0x42CBC7`).
4. **Advance the clip** `0x4161B0`: the position word `+0x6A` += the clip's rate; pose = its high byte (§2.44.g).
5. **L = 0 (flight)**: `vy += 0x3000` (**0.1875**, no cap); `vx` moves toward 0 by `0x600` (**0.0234375**, `0x413A80`); **if the new vy > 0**: floor = `0x413B90(plane, x, y, 4)` (§2.9.a, the integer x, y left by the previous update; 20000 when none), and **if floor − y < 40 (signed; a floor above the item counts) then L := 1** (`0x42CC0A`–`0x42CC3C`); then `x16 += vx`, `y16 += vy`, integer x, y = the high words (`0x42CC46`–`0x42CC6B`). **The latch update still applies this update's vy (≈ +4.8) and vx.** There is no wall, ceiling or floor collision.
6. **L = 1 (hover)** (`0x42CCC4`–`0x42CCF5`): `vx` is not applied again (x stays), `+0x8C` += 1, **vy := −0.25 (`0xFFFFC000`) if `+0x8C` & 0x20 else +0.25 (`0x4000`)**, `y16 += vy`. So +0.25 for counter 1…31 (31 ticks), −0.25 for 32…63, +0.25 for 64…95, …: a ±8 px triangle wave with a 64-tick period whose first half is one tick short.

Known answers for the 0.2 pot (4742, 624), p1 = 3, with the floor at y = 624 under the whole path (`Level.floor_probe(4742…4774, y, 4)` returns 624 for 576 ≤ y ≤ 639 and nothing above; the latch therefore needs 624 − y < 40, i.e. y ≥ 585, and the first probe with that y is update 55's, at the y 589 left by update 54) [M by emulation]:

| update | hero vx ≥ 0: x, y | hero vx < 0: x | vx (16.16) | vy (16.16) | L | clip line |
|---:|---|---:|---:|---:|---:|---:|
| 0 (created) | 4742, 608 | 4742 | ±81920 | −360448 | 0 | 601 |
| 1 | 4743, 602 | 4740 | ±80384 | −348160 | 0 | 601 |
| 10 | 4753, 563 | 4730 | ±66560 | −237568 | 0 | 601 |
| 20 | 4762, 537 | 4721 | ±51200 | −114688 | 0 | 601 |
| 29 | 4768, 530 | 4715 | ±37376 | −4096 | 0 | 601 |
| 30 | 4768, 530 | 4715 | ±35840 | +8192 | 0 | 601 |
| 31 | 4769, 530 | 4714 | ±34304 | +20480 | 0 | 20000 |
| 41 (first touch test) | 4773, 543 | 4710 | ±18944 | +143360 | 0 | 20000 |
| 54 | 4774, 589 | 4709 | 0 | +303104 | 0 | 20000 |
| **55 (latch)** | **4774, 594** | **4709** | 0 | +315392 | **1** | 20000 |
| 56 | 4774, 594 | 4709 | 0 | +16384 | 1 | 20000 |
| 60 | 4774, 595 | 4709 | 0 | +16384 | 1 | 20000 |
| 80 | 4774, 600 | 4709 | 0 | +16384 | 1 | 20000 |
| 100 | 4774, 598 | 4709 | 0 | −16384 | 1 | 20000 |
| 120 | 4774, 594 | 4709 | 0 | +16384 | 1 | 20000 |
| 140 | 4774, 599 | 4709 | 0 | +16384 | 1 | 20000 |

(Apex y = 530 at updates 29–30; `vx` reaches 0 at update 54: 1.25 / 0.0234375 = 53.3. With no floor within the probe's reach (`floor` = 20000) the item falls without limit — nothing removes it — which cannot happen in 0.2.)

#### §2.44.e The pickup [V, emulated]

- **Rule**: from update 41 (delay 0 at the start of the update), `0x414390(item)`: false if the hero is dead (`0x59C708` ≠ 0) or his plane `0x59F25E` ≠ the item's `+0x5E`; else the **inclusive** box test between the hero's current clip box (`0x59F208` + 0x10: L, T, R, B, words) at his integer (`0x59F23C`, `0x59F240`) and the item's clip box (`Icons` clip: **(−5, −5, 4, 4)**, all six clips) at its integer (`+0x3C`, `+0x40`): touching iff `hR + hx ≥ x − 5` ∧ `x + 4 ≥ hL + hx` ∧ `y − 5 ≤ hB + hy` ∧ `hT + hy ≤ y + 4`. Verified at the edges (item (1000, 500), hero box (−8, −30, 8, 0): x 987…1012 and y 495…534 touch; 986, 1013, 494, 535 do not). **No other condition**: no helmet, no hero state, no selection, no count test — a full count is overwritten.
- **Effect** (`0x42CC7F`–`0x42CCBA`): `counter(i) := amount(i)` (16-bit store, §2.44.b); if the counter > 99 := 99 (dead code); **sound `0x40` `PICKUP4`** (`0x40D5F0(item, 0x40)`, positional at the item) in the same update; `+0x90` := 0. Nothing else: **no selection change**, no other counter touched, no score/HUD flash, no text. In the emulation, preloading 8 → 5, 99 → 10 (selection 3), the other five counters unchanged.
- **After**: the icon is not drawn from this update's draw on; the emitter runs with enabled = 0 (§2.44.f); the entity is **released on the first update where no particle has age ≥ 0**: 21 updates after the pickup when picked in flight (pickup update 41 → release 62); 20–25 when latched, by the phase of the four particles (pickup at 55 → release 80, 60 → 80, 100 → 122).
- **Hero order**: `0x414390` reads the hero's position from the globals, so the result depends on whether the hero's tick ran before the item's update in the same tick [H] (the entity bank vs hero order, §2.38.f/§2.39).

#### §2.44.f The sparkle emitter [V, emulated]

The same 4-particle `TAIL` emitter as a coin (§2.37.a row "Weapon icon from a pot", built at `0x42C4FF`; update `0x42B9B0`, draw `0x42BAD0` (not run, §2.37.b), `Items` `TAIL` 6 frames, palette slot 9 [M, §2.37]). Weapon-specific parts:

- **Buffer** at `+0x94`: K = 6 (the `TAIL` pose count), N = 4, K (sprite pointer, shared word) pairs, then four particles (x16, y16, age) with ages **(−1, −7, −13, −19)**.
- **Per update** (before everything else): `age += 1`; a particle with age 0 or ≥ 24 **respawns** (age := 0) when `enabled` (`+0x90`) is non-zero, else is parked at age −10000; the "alive" result is the OR of `age ≥ 0` after the increment (before the respawn test). Particle k therefore respawns at updates **1 + 6k and every 24 after** (1, 7, 13, 19; 25, 31, 37, 43; …).
- **Respawn position** (`0x42BA0C`–`0x42BA46`): `x16 = ((rand & mask) + e.x − (mask / 2 truncated) − 8) << 16`, `y16 = ((rand & mask) + e.y − (mask / 2) − 10) << 16`, with e.x, e.y the item's integer position **left by the previous update** (`+0x3C`/`+0x40`). **Mask 0 until the latch**: x − 8, y − 10, no scatter (`rand` is still called twice); **mask 15 once L = 1**: x ∈ [e.x − 15, e.x], y ∈ [e.y − 17, e.y − 2] (a 16 × 16 box above the hover). So `+0x88` is the **hover latch** [V] (§2.37's "[H] near the floor" reading is confirmed: the floor probe finds ground under 40 px) and the scatter starts with the first respawn after it.
- Example, the 0.2 pot with `rand & 15` fixed at 3 then 5: update 1: particle 0 at (4734, 598); 7: particle 1 at (4741, 568); latch at 55: particle 1 respawns at update 55 at (4766, 579).
- Not clipped by `+0x7C` (the particle draw never reads it, §2.37.b): sparkles appear at the spawn point while the icon is still hidden in the pot's mouth.

#### §2.44.g Draw, poses, layers, palette [V + M]

- **Item** (`0x42CB20`): `0x40C270(item, 1000, 0, 0)` only while `+0x90` ≠ 0 — scale 1000, rotation 0, blend 0 (opaque, no `0xA0`), at the item's (`+0x3C`, `+0x40`), clip line `+0x7C`, depth index 1; then the emitter's draw `0x42BAD0(item, +0x94)`.
- **Poses.** Every `Icons` pose is **one layer** (keyframe flag `0x80` closes the run), **18 × 17 px, offset (−8, −8), palette slot 0** [M, `MAIN.WLD` `Icons`, 61 poses, all slot 0, the same table as §2.43.d]. Clip, poses, rate (`+0x6A` += rate per update; pose = `+0x6A` >> 8; created at 0), and the (sprite chunk, frame) of each pose:

| clip | poses | rate | pose → (chunk, frame) |
|---|---:|---:|---|
| `EINS` | 10 | 60 | 0…9 → (67, 1…10) |
| `ZWEI` | 8 | 34 | 0…7 → (68, 1…8) |
| `DREI` | 8 | 80 | 0…7 → (117, 1…8) |
| `VIER` | 12 | 64 | (69, 1) ×4 (poses 0–3), (69, 2), (69, 3), (69, 4) ×4 (poses 6–9), (69, 3), (69, 2) |
| `FUNF` | 4 | 68 | 0…3 → (70, 1…4) |
| `SECH` | 19 | 64 | (71, 1) ×5 (poses 0–4), (71, 2…12) (poses 5–15), (72, 1) ×3 (poses 16–18) |

- **`ZWEI` (the 0.2 pot) timeline**: the pose shown in update `n` is `((34 · n) >> 8) mod 8` (0 for n = 1…7, 1 for 8…15, 2 for 16…22, 3 for 23…30, …; 7.53 updates per pose), 0 in the creation tick.

#### §2.44.h The weapon HUD, for every count and selection [V; the real draw run under emulation]

The weapon element is the last of the nine draws of §2.12.d (after the face): units digit, tens digit, then the icon. y values are the `0x46441C` = 0 branch.

- **Selected weapon**: `0x52C58C` (0…5; the wheel wraps, so no other value occurs) picks both the counter (`0x466830[sel]`) and the icon (`0x466818[sel]` = `VIER FUNF SECH EINS ZWEI DREI`, i.e. selections 0…5 → clip `VIER`, `FUNF`, `SECH`, `EINS`, `ZWEI`, `DREI`; poses 12, 4, 19, 10, 8, 8). It shows **only the selected weapon**; the other five counts are not shown anywhere.
- **Digits**: c = the u16 count (signed `idiv`), r = c mod 100 (the count is **not** stored back, unlike the coin and lemming counters). **Units**: `KLEI` pose r mod 10 at **(35, 41)**, always drawn (so 0 → "0"). **Tens**: `KLEI` pose r / 10 at **(30, 41)**, drawn only when r / 10 ≠ 0. Known answers (real draw): c = 1 → units pose 1, no tens; 5 → pose 5; 10 → units 0 at (35, 41) and tens pose 1 at (30, 41); 99 → both pose 9; **100 → units 0 only** (r = 0, no tens), icon still opaque (the dim test reads the raw count). A pickup never leaves more than 10 (§2.44.b); the other values are what the HUD would show for any count.
- **Icon**: the `Icons` clip for the selection at **(27, 30)**; pose = `((+0x80) >> 2) mod poses` with `+0x80` the HUD's own counter (+1 per tick, frozen while paused, `0x42A370`, §2.12.d): ZWEI shows pose 0, 1, 3, 7, 0, 1 at HUD tick 0, 4, 12, 28, 32, 36; `EINS` pose 1 at 44; `FUNF` pose 3 at 15. **Dimming**: when the raw count word is 0 the pose is forced to **0** (not animated) and the draw's 4th argument is **`0xA0`** (the blend byte, §2.43.l; the path — stipple or alpha — is [H], Q94 a); with count ≠ 0 the argument is 0 (opaque, animated).
- **Anchor**: screen space, top-left, **no `view_w` dependence in the original** (the 320-wide view); the engine's `anchor="left"` (offset 0) is right; no literal 320 is needed.
- **The 0.2 sequence** (selection 1 as at reset): before and after the pot's pickup the HUD shows `FUNF` pose 0, dimmed, digit "0". After the wheel turns to `ZWEI` (selection 4): `ZWEI` opaque, animated, digit "5", and the HUD follows the count (a use lowers it by one, §2.14.f). A helmet throw changes no count (§2.14.f).

#### §2.44.i Persistence: death, respawn, `Exit`, continue, game over [V by scan]

Writers of the six counts, found by scanning the whole `.text` for the six addresses and for `0x466848`: the reset `0x40EDC7`–`0x40EE00`; the attract-demo setup `0x41C93B`–`0x41C976`; the pickup `0x42CC94`; and decrements by use (`0x410889`, `0x4108F7`, `0x4109A5`, `0x411A22`, `0x411BA5`, `0x421222`, `0x42A20D`, `0x42EE64`, `0x42F1A8`). Callers of the reset `0x40EDC0`: `0x403453` (start-up), `0x40E2AA`, `0x417A43` (password), `0x417C27` (the selector, **game over**), `0x41D674`, `0x41D86F` (the `TITLE` level) (§2.10.a). Hence:

| event | counts and selection | the pot / an icon in flight |
|---|---|---|
| **death** (burst) and **respawn** after a lost life | **kept** — the rebuild `0x40F670` has no store to them (§2.31.c) | **gone**: every placement-derived object and every child is rebuilt (§2.31); a flying or hovering icon is dropped; **0.2's pot (flags `0x2000`, no one-time bit) is created again by its `Generator`**, so it can be taken again and, since a pickup **sets** the count, refills to 5 but never beyond |
| **`Exit`** to the next sub-level | **kept** (§2.38.f) | none exists in the new sub-level unless its own placements make one |
| **continue** (a spent credit; same sub-level restart) | **kept** | rebuilt as for a death |
| **game over → `TITLE` → new game**, password, start-up | counts := 0 (`0x40EDC7`–`0x40EE00`), selection := 1 (`0x40EDE3`) | rebuilt |
| a pot with the one-time bit (placement flag bit 0) | the count is read: `p1` 2…7 pot is not created a second time while the matching count is ≠ 0 and its node bit is set (§2.31.c) | **not applicable to 0.2** (flags `0x2000`, bit 0 clear) |

So a weapon picked up in 0.2 survives a death in 0.2 with its remaining charges, and one carried out of 0.1 would be in hand in 0.2 (section 0 has none to carry: its only weapon pot is in 0.2). The engine already carries `weapon_select` and `weapon_counts` over `Exit` (`sequence.py`) and over `respawn()`.

#### §2.44.j Selection 3's consumer, found while scanning [V reading, role H]

`0x4211C1`–`0x421222` (in the handler range of `0x420000`…): selection 3 (`0x46ABB8`, granted by `p1` = 2) is consumed there when a key of the mask `0x52C57C` is **held** (`0x464434`), the counter is non-zero, selection = 3, hero state has neither `0x1000000` nor the entity-test bits, the entity's `+0x84` ≥ 0, `0x59F164` = 0 (not spinning) and `0x498F70` = 0: counter − 1, hero state |= `0x1000000`, `+0x84` − 1. §2.14.f's "selection 3: consumer not read" is therefore **partly closed**; what the state `0x1000000` does is S0-17's/§2.45's business and a question (Q97 f). Not in section 0.

#### §2.44.k Corrections to earlier sections (made in this card)

- **§2.14.f / §2.25.b / §2.25.c**: "Pots content 2–7 → weapon p1 − 2" is the **item index**; the granted selection is `(p1 − 2 + 3) mod 6` (§2.44.b). §2.25.b's census words "weapon icon 1 / weapon icon 3" mean item index 1 and 3 = selections 4 and 0. The "ammo [H]" of §2.14.f/§2.24 is now [V]: 10, 5, 10, 5, 5, 5 by item index, **set** not added.
- **§2.37.a/§2.37.b**: the weapon icon's `+0x88` is the **hover latch** (floor probe < 40 px below while falling), [V] not [H]; mask 15 (16 × 16 scatter box) only after it; the weapon icon is **not** `0x80000` (no water splash) and **not** window-despawned (class 3). The row "Weapon icon pickup … capped 99" of §2.21's event map means "count := the table amount, the cap is never reached".
- **§2.43.n B9** (and its `p1` = 3 / "selection 1" wording) and **roadmap 53 §3.1 / §4 / A14\*–A16**: the 0.2 pot grants selection **4** (`ZWEI`, `BUI1`), not the glide; the glide is `p1` = 6. The milestone's weapon-use spec (S0-17 / S0-20) must therefore cover selection 4, or the maintainer must decide that the pot's weapon is out of scope (Q97 a).
- **§2.12.d draw 9**: at count 0 the pose is forced to 0 (the text said "pose (+0x80 >> 2) mod its poses" for every count); the counter is **not** stored back.
- `debug.py` `WEAPON_GRANTS`: the comment "the original's ammo per pickup is not measured" is obsolete (builder item B8).

#### §2.44.l What the engine has and lacks

| Original | Engine today | §2.44 |
|---|---|---|
| `p1` 2…7 → item, index, counter, amount | `hits.ONE_TIME_WEAPON_SLOT` has the slot map; `_release_pot` creates nothing for `p1` ≥ 2 ("not modelled [H]"); `pot_items` kinds are `HELM`, `UP` | §2.44.b–c: a new item kind `WEAPON` |
| flight, latch, hover | none | §2.44.d (no collision; gravity 0.1875; friction 0.0234375; hover ±0.25) |
| pickup (box, set count, sound `0x40`, release) | none; sound `0x40` `PICKUP4` is in `SOUND_TABLE`, never requested | §2.44.e |
| sparkle emitter with the latch mask | `SparkleTrail` exists (mask 0, `engine/sparkle.py`); it has no mask-15 scatter | §2.44.f |
| class 3 (never despawned) | `pot_items` drops items outside the class-2 window every third tick | not for the weapon item |
| HUD weapon element | present (clip by selection, digits, icon at (27, 30), left anchor); the dim is a `(word >> 1) & mask` darkening and the pose keeps animating at count 0 | §2.44.h: forced pose 0 and the blend `0xA0` (shared with the wheel and `Water`, Q94 a) |
| persistence | `weapon_select`/`weapon_counts` carried by `sequence.carry_over` and `respawn()`; game over ends the run | §2.44.i; credits/continue and password are not modelled |

#### §2.44.m Builder list (one card, S0-19) with known-answer tests [derived]

- **B0. Synthetic fixtures only**; clips and sprites from the user's install at run time (`Icons`, `Items` `TAIL`); the numbers of §2.44.b/d/e/h as test constants; **widescreen: `state.view_w`, never a literal 320** — the item and its sparkles are world-space; the only screen-space part is the HUD, anchored left (offset 0); default and `--authentic` output at 320 byte-identical except the new item and the corrected dim/pose of the HUD at count 0.
- **B1. The map** (`hits.py`/`pot_items.py`): `WEAPON_ITEM = {p1: (index = p1 − 2, clip = EINS…SECH[index], slot = ONE_TIME_WEAPON_SLOT[p1], amount = (10, 5, 10, 5, 5, 5)[index])}`; test p1 = 3 → (1, `ZWEI`, 4, 5) and the whole table of §2.44.b; **test that the clip of the item equals `hud.WEAPON_CLIPS[slot]` for every row**.
- **B2. Spawn** in `_release_pot` for p1 2…7: (pot x, pot y − 16), clip line pot y − 23, delay 40, vx = +1.25 if `player.vx ≥ 0` else −1.25 (16.16), vy −5.5, class 3, depth 1, no water splash, no mark. 0.2 pot: (4742, 608), clip 601. First update in the next tick [H] (as the helmet, §2.25.c).
- **B3. Update** in the order of §2.44.d: emitter, delay/touch, clip line, advance, gravity 0x3000, friction 0x600, latch rule (`vy > 0` after gravity, `Level.floor_probe(x, y, 4)` of the previous integer position, `floor − y < 40`), hover. Table-driven known-answer test: the 16 rows of §2.44.d (x, y, vx, vy, L, clip line) for both hero directions, with a synthetic probe returning 624 for 576 ≤ y ≤ 639 and "none" (20000) otherwise (an engine level is not needed; inject the probe).
- **B4. Pickup**: the inclusive box test with (−5, −5, 4, 4) against the hero's box at update ≥ 41 (the 41st, **not** the 40th), dead hero or other plane → no; effect `weapon_counts[slot] := amount` (**set**: 8 → 5, 99 → 10), the other five counts and `weapon_select` untouched; `emit_sound(0x40, at the item)`; draw stops the same tick; release when no particle is alive. Edge tests: x 987/1012 and y 495/534 touch, 986/1013/494/535 do not, for the item at (1000, 500) and the box (−8, −30, 8, 0).
- **B5. Sparkles**: a mask parameter on `SparkleTrail` (0 → none, 15 → `rand & 15` for x and y, `x − 15 + r`, `y − 17 + r`), the item passes 15 from the latch on; four particles with ages −1, −7, −13, −19; respawn at updates 1 + 6k and every 24; **enabled = 0 after the pickup** (parked particles, release when none alive: 21 ticks after an in-flight pickup).
- **B6. Draw**: the item with the `Icons` clip, pose `((rate · n) >> 8) mod poses` (rate and poses of §2.44.g), one layer per pose, palette slot 0 (each pose draws its single layer through its own chunk's slot — use the asymmetric synthetic test of roadmap 53 A17), depth 1, clipped above `+0x7C` until vy > 0; then the sparkles.
- **B7. HUD** (`hud.py`): at count 0 the weapon icon uses pose 0 and the blend `0xA0` through the shared blend path (not a `>> 1` shade); count ≠ 0 animates `(tick >> 2) mod poses`; digits keep mod 100 and the tens-only-when-nonzero rule; add the `100 → "0"` test; anchor stays left. Golden: 0.2 after the pickup with selection 1 is unchanged; with selection 4 shows `ZWEI` and "5".
- **B8. Persistence tests**: death, `respawn()`, `Exit` carry (exists); a new test that the 0.2 pot is created again after `rebuild_level()` and a second pickup after using 2 charges gives 5, not 3; update `debug.WEAPON_GRANTS` amounts/comment (the maxima by slot `[5, 5, 5, 10, 5, 10]` are the original's pickup values; 99 stays only for the debug grant).
- **B9. Not in S0-19**: the use of the weapons (S0-17 → S0-20: note the retarget to selection 4), the wheel (S0-18), one-time-pot node bits beyond what exists, continue credits and the password.

#### §2.44.n What stays open (Q97)

(a) **Scope**: the 0.2 pot grants selection 4 (`BUI1`), not the glide; the milestone's weapon-use card must be retargeted or the pot's weapon declared out of scope — a maintainer/lead decision. (b) **Nothing was observed in a running `LOMAX.EXE`**; the item's handlers were run under emulation with the floor probe, `rand`, sound, allocation and blit stubbed (the floor probe is the engine's port of `0x413B90`, not the original's code over the real collision plane). (c) **Creation-tick vs next-tick first update** of the item (the §2.23.i/Q70 rule) and the hero-before-item order of the touch test. (d) **What `+0x4` moving from the pot to the item means** for a pot that is not `Generator`-spawned (planes 2, 4–7 have some; the effect is on respawn/one-time, not in 0.2). (e) The blend path of `0xA0` on the reference machines (stipple or alpha 160/255, Q94 a) and the sparkle draw's exact offsets (§2.37.b is by reading). (f) Selection 3's consumer (`0x4211C1`…, state `0x1000000`) and the uses of selections 4 and 0 (§2.14.f) are read here only to the extent of §2.44.b/j; the weapon-use specs are S0-17's. (g) Any frame of the original showing the icon or the HUD count after a pickup (none available): the hover height (floor − 26…30 px for 0.2's floor) and the HUD look at count 5 are code-derived. (h) What happens to an icon that falls with no floor (no despawn found; the pit rule of §2.10.d for `0x80000` entities does not apply to it) — not reachable in section 0.

### 2.46 Four playtest differences: the helmet's bounce, the steep-slope foot, the tree push and its landing shake, the hanging idle (2026-12-20, FL93)

Maintainer playtest 2026-12-19, four behaviours where the engine differs from the original (card FL93; Q101). Evidence: a read-only `objdump -d -M intel` pass over `LOMAX.EXE` (no execution), the engine's own code and data tables, and five recordings kept outside Git (`artifacts/playtest-1219/`). Grades as §2.10: **[V]** read in the executable (VAs given), **[M]** measured (a recording, or the engine run on the user's own files), **[derived]** arithmetic on those, **[H]** hypothesis. Only addresses, names and integers are recorded here; no frame, sprite or hash of game data is in the repository. §2.42–§2.45 and Q95–Q98 are other cards' reservations; this card took the next pair it was given, §2.46 and Q101 (no open pull request used them when this was written).

**Reproduce** (scratch files outside the repository, not committed; `r.py` prints an address range of the listing, `owners.py` maps a VA to its handler):

```
objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > lomax.asm
python3 -I r.py 42f660 42f72d; python3 -I r.py 42f809 42f930                       # helmet update: hit, phase 1
python3 -I r.py 413e40 413f61; python3 -I owners.py "$EXE" --callers lomax.asm 413e40 414130   # the 21 hit sites
python3 -I r.py 40fc20 40fcd0; python3 -I r.py 410d1a 411140                        # hero tick: locals, grounded branch 0x410F09, steep entry 0x410F63
python3 -I r.py 411cf0 411d90; python3 -I r.py 411160 411200                        # PUSH row, pushed-object resolution
python3 -I r.py 4121b0 412270; grep -n 59e93c lomax.asm                             # camera shake, its 13 writers
python3 -I r.py 4117b1 411945                                                       # selector row 13 (rope clips)
python3 clips.py "$LOMAX_GAME_DIR" MAIN Hero Helmet; python3 dumpclip.py "$LOMAX_GAME_DIR" MAIN Hero CLI3 CLI4   # clip data: poses, steps, layers
ffprobe -show_entries frame=pts_time ...; numpy SAD tracker (consecutive-frame dy of the world and of the HUD)       # the recordings
```

#### §2.46.a Verdict, and which recording is which

1. **A, the helmet.** The original's plain helmet **hits once and returns**; the engine lets it fly through everything (every overlapping tick, no return on a hit). §2.14.e already had the rule `[V]`; it was never ported (`helmet.py` states "hit test omitted"). Only the **fire helmet** — weapon selection 5, clip `DREI`, `0x42F492` — never leaves its clip and so hits every tick; the engine has **no** `DREI` throw, so today *every* helmet behaves like it. The bounce is the same return flight as the normal one **minus the rising stage**, from a fixed start (vy −3.0, vx 0).
2. **B, the steep slope.** The original **refuses the step from a non-steep cell onto a steep cell that is higher than the floor it came from**: the hero's x is snapped back to the cell boundary and `vx` := 0, *whatever the speed or key* — `0x410F63`–`0x411139`, the block that §2.9, §2.26 and Q43/Q74(b) listed as "not traced". The engine implements only the table rows (§2.26): momentum carries a hero up the slope (a walk gains ≈ 61 px, a run crosses the whole 6-cell run, measured below). This is the root cause of "we can walk up the hill".
3. **C, the tree.** While pushing, the original plays **`PUSH`** (14 poses, rate 64, looping, not one-shot) with a step sound every 32nd global tick; the engine selects no clip for the push (it stands). At the landing the original sets the **camera shake counter** to 10: a **vertical-only** shake of ±2…4 px decaying to 0 over ≈ 28–39 ticks, the HUD unmoved — measured on the recording (`dy` of the world ±10/7/5 px at 1280 scale, HUD 0). The engine stores the counter and draws nothing.
4. **D, the vine.** The hang idle is `CLI3` (32 poses, 128-tick loop) after a `CLI4` settle (3 poses). The selector is already right in the engine (§2.15.c, `rope.py`); **the art lookup is wrong**: the engine's hero clip table holds **one sprite per distinct `step`** (7 for `CLI3`), indexed `pose mod 7`, so it plays a 28-tick 7-frame loop (4, 5, 6, 7, 1, 2, 3 …, with a jump 7 → 1) instead of the original's slow pendulum, and `CLI4` plays 3, 1, 2 instead of 3, 2, 1.

**Which recording is which** [M; by viewing, `ffmpeg` frame extraction and `ffprobe` timestamps]. All five are 60 fps containers holding fewer real frames (variable rate, 20–70 ms between frames, e.g. 142 frames in 4.41 s); times below are `index / 60` of a constant-rate decode.

| File | Length | Who | Shows |
|---|---|---|---|
| `video_e0171f81247f.webm` | 4.41 s, 2560×1400, `Lomax+` title bar with File/Display/Sound/Language/Help | **original** | C: the hero walks to an upright trunk, a crouched push (≈ 0.50–0.88 s), stands, the trunk tilts and lands flat as a bridge; world shake from 3.13 to 3.60 s. Consistent with `Falling tree` #73 (2995, 352) of sub-level 0.2 (flag clear: falls right; p0 0: flat) `[H]` |
| `video_8eea30942b42.webm` | 4.0 s, 2560×1440, bare frame | **ours** | C: the same kind of push in a different place; the hero stands upright throughout, the trunk lands, no camera movement (`dy` = 0 in every frame pair) |
| `video_4d4fe804dd3f.webm` | 4.0 s, 2560×1440 | **ours** | B: the hero stands at the foot of a long diagonal log (rising to the left), jumps and spins up along it in the air (`SPIN`), falls past its upper end and the picture fades to black (a death or a transition [H]) |
| `video_4e7c27bb4f1b.webm` | 1.07 s, 33 real frames | **ours** | D: the hero hangs on a vine, small body sway |
| `video_934da0d768bd.webm` | 11.5 s | — | a level transition (FIX-U's); not used |
| `img_9e350e9b24c4.png`, `img_e5af0df2bba5.png` | stills, `Lomax+` window | **original** | a worn helmet and its HUD box (no flight shown) |
| `img_6b679764960a.png`, `img_d76d77b21d12.png` | stills | **ours** | the same scene |

**There is no recording of the original for A, B or D**: those three rest on the executable, the maintainer's description and our own recordings. The original's helmet flight, steep foot and hang idle were **not** observed running; the rules below are `[V]` by reading, not `[M]`.

#### §2.46.b A — the helmet's bounce (`0x42F660`, `0x414130`, `0x413E40`) [V unless marked]

**Mechanism.** Hits are decided in two halves (§2.14.a). The projectile's update calls the marker `0x414130(self)` first (`0x42F6AE`): it sets `0x20000`, `+0x54` := the helmet's vx and `+0x14` := the helmet on **every** entity with flag `0x10000` on the helmet's plane whose clip box overlaps the helmet's box, and returns 1 if it marked any. The test is on the **flag and the box only** — it does not ask whether the target will react, and it does not look at the kind (`0x414238`–`0x414252`). The gate is the helmet's clip: `0x42F689`/`0x42F691` accept `EINS` (`0x45494E53`) and `DREI` (`0x44524549`), and the phase must not be −1 (caught) and no death in progress (`0x59C708` = 0). Each target's own update then consumes the mark in its `0x413E40` call (§2.14.a).

**What the helmet does on a mark** (`0x42F6BA`–`0x42F709`), only if the clip is `EINS` (the plain helmet; for `DREI` the code jumps over it, `0x42F6BA` → `0x42F70C`):

| Field | Value | VA |
|---|---|---|
| clip | `ZWEI` (`0x5A574549`), set with `0x416140` (restarts it) | `0x42F6C2`–`0x42F6C8` |
| vy / vx | **−3.0** (`0xFFFD0000`) / **0** | `0x42F6CD`, `0x42F6D4` |
| phase `+0x80` / counter `+0x84` | **1 (return)** / **0** | `0x42F6E8`, `0x42F6F2` |
| pose rate `+0x68` | `0x80` (128) | `0x42F6FC` |
| effect | `PLO2` (`0x4286D0`, §2.14.a) at (x, **y − 20**): a 7-tick entity (`+0x80` := 7, removed by its update `0x428740`), no sound call in it | `0x42F6DE`–`0x42F709`, `0x4286D0`–`0x428731` |

The same tick then runs the clip advance and **phase 1** (the phase word is re-read after the hit block, `0x42F715`–`0x42F722`), so the hit tick already steers and moves. After the hit the clip is `ZWEI` and is **never tested again** — one hit per throw, all targets overlapping at that tick. `ZWEI` has the box (−10, −21, 10, −3) [M; `EINS` is (−10, −18, 10, −1)], 8 poses.

**Is the return the normal return?** Phase 1 is the same code (`0x42F82E`–`0x42F925`, §2.14.e): vx steers toward `max(|(hero x − x) / 8|, 4.0)` by 0.34375 a tick, clamped ±5.5; vy steers toward `max(|(hero y + box top + 8 − y) / 16|, 1.5)` by 0.1875. **Two differences:** (1) the rising stage — "keep rising (vy −= 0.1875) until vy < `+0x118`" — runs only while `+0x84` ≠ 0 (`0x42F89B`–`0x42F8B2`), and the hit sets `+0x84` := 0, so a bounced helmet steers at once; the normal return enters phase 1 with `+0x84` = 12 [V: `0x42F809`–`0x42F829`] and rises until vy passes the limit, which clears it (`0x42F8B2`). (2) The start state is fixed: vx 0, vy −3.0, from the hit position, in whatever phase it was (a hit during the return also turns it into a `ZWEI` return). Catch rules, the 12-tick trail removal and the loop sound `0x13` until the catch are unchanged; **the hero catches it as always** (`0x52C570` := 1, `0x59E944` := 0, sound `0x37`). Nothing is lost, spawned or paid by the bounce itself; the *target's* reaction is its own (below). Known answer [derived, `hitreturn.py`; hero standing still at feet (0, 0), box top −41, helmet hit at (60, −30)]: vx −0.34375 −0.6875 −1.03125 −1.375 −1.71875 −2.0625 …; vy −2.8125 −2.625 −2.4375 −2.25 −2.0625 −1.875 …; x 59.6563 58.9688 57.9375 56.5625 54.8438 52.7813 …; y −32.8125 −35.4375 −37.875 −40.125 −42.1875 −44.0625 … (ticks 1–6, the hit tick is tick 1).

**Which weapon pierces.** Only the `DREI` helmet: weapon selection 5, count `0x52C544`, state `0x40100` (`0x41084F`–`0x410A47`, §2.14.f), spawned with clip `DREI` and flag `0x2000000` (`0x42F447`–`0x42F492`). `DREI`'s art is a helmet wrapped in flames [M, viewing the decoded clip; the `Icons` `DREI` weapon icon is a flame too], box (−15, −23, 16, −2), rate 97 — "the fire weapon" is selection 5 `[H: the name]`, `[V]` for the id. It stays `DREI`, so `0x414130` runs **every tick** and marks every overlapping target every tick; it still returns by the normal outbound/return phases. The bomb (selection 2) and `BUI1` (4) are not helmets. Everything else — the plain throw, which needs only the worn helmet (§2.14.d) — is `EINS` and bounces.

**What each target does when marked** (the target's `0x413E40` call returns 1; the 21 call sites in 16 handlers, `owners.py --callers`; the *immediate* reaction is what follows the call within `0x70` bytes, the rest is §2.12.b, §2.13.g, §2.14.h, §2.30). The helmet's bounce does not depend on this column — it happens for **every** marked target, including one that then ignores the hit:

| Handler (index) | `0x413E40` site(s) | Reaction after the call | Grade |
|---|---|---|---|
| `Slim` 22, `Drac` 26 (2nd site), `Were` 30 (1st site), `Henc` 84, `Barr` 75, `Zomb` 70 | `0x41F864`, `0x420A08`, `0x421A3D`, `0x42DDE7`, `0x42E062`, `0x42E5BB` | defeat `0x42CD00` + `0x430320`: a `Classic` lemming pops (vx = hero vx / 2 even for a helmet), a coin when x is odd, sounds `0x43`/`0x39`, freed-lemming counter + 1 (§2.14.h) | [V] |
| `Mone` 57 | `0x428287` | clip `JUMP`, falls with |vx| = 1.0 + (x & 31)/64 signed like the **helmet's** vx, y + 32, `0x10000` cleared (so a *falling* bag is no longer marked and the helmet passes it); 3 coins per landing (§2.14.h, §2.16) | [V] |
| `Pots` 85 | `0x42C067`, `0x42C591` | sound `0x11` only for a non-hero hitter, `LID` flies off, content released; the opened pot shatters on the next hit (`0x430690`) (§2.14.h) | [V] |
| `Thie` 44 | `0x424BDC` | knocked away, no kill or reward (§2.12.b, §2.30) | [V call graph; §2.30] |
| `Pile` 23, `Dood` 34 | `0x41F8FD`, `0x422C0F` | break into `BOOM` debris `0x430690` | [V call graph; semantics [H]] |
| `Live` 5, `Cowb` 25 (2 sites), `Drac` 26 (1st), `Pira` 29 (2 sites), `Were` 30 (2nd), `Shar` 48, `Muta` 74 | `0x419890`, `0x420107`/`0x420237`, `0x4206F9`, `0x421591`/`0x421668`, `0x421C2E`, `0x426383`, `0x42E257` | a sound (`0x40D570`/`0x40D5F0`) and/or a clip change (`0x416110`/`0x416140`), a landing/ledge probe pair (`Cowb`, `Pira`): a hit state rather than the defeat call in the window (`Cowb`, `Muta`, `Drac`, `Pira`, `Were` also reach `0x42CD00` elsewhere in their handlers, §2.13.a); not traced further | [V call graph; semantics [H]] |

**Damage.** No hit-point field is read in any of these call windows (a hit is a state change or a defeat) [V for the windows read; the handlers' later code not read]. The hero is never hurt by his own helmet: the spawn's only flag writes are `0x2000000` (`DREI`, `0x42F47D`) and `0x8` (facing left, `0x42F552`), never the contact flag `0x20` [V by scan of `0x42F440`–`0x42FA4C`]. **Sounds:** none at the bounce itself; the target plays its own; `0x13` (hum) continues; `0x37` at the catch.

**What the engine does** (`src/lomax_modern/engine/helmet.py`, `attack.py`, `hits.py`, `state.py`) [M, by reading]: `step_projectile` (`helmet.py:214`–`273`, docstring "hit test omitted: FL15d") never learns of a hit; `attack_sources` (`attack.py:27`–`46`) returns the helmet box on **every tick** while `projectile` exists and is not caught, and `hits.py` resolves each target against it — i.e. the engine implements `DREI` behaviour (a hit per tick, no return) for the plain helmet. There is no `ZWEI` state, no `DREI` throw. Known answers for a builder are the table above and the tick table in this section.

#### §2.46.c B — the steep slope foot (`0x410F63`–`0x411139`) [V by reading, no emulation]

**Context.** The hero's tick (function `0x40FB70`) latches at its start: `[esp+0x34]` = hero y (`0x59F24A`), **`[esp+0x38]` = the floor y found last tick (`0x52C558`)**, **`[esp+0x44]` = last tick's floor kind (`0x52C574`)** (`0x40FCA4`–`0x40FCBE`); `esi` = the rider platform `0x59C744` (`0x410C7C`, §2.39). `x += vx` (`0x410C24`–`0x410C37`), then the floor probe `0x413B90(plane, x, y, 4)` at the **new x and the old y** (`0x410C4E`–`0x410C66`) and the latch of the new cell's kind/mirror into `0x52C574`/`0x52C5B0` (`0x410C6B`–`0x410C87`; kind 0 flat, 1 shallow, 2 steep; mirror = the cell rises to the right). A **grounded** hero (state bit `0x1` clear, or the jump lockout `0x59E764` ≠ 0) goes to `0x410F09`: with |y − floor| ≤ 18 (`0x52C704` ≠ 0, always, §2.39.e) or < 3 he continues at `0x410F63`; otherwise he becomes airborne (`0x410F2F`–`0x410F5E`). That ground-follow is what §2.26 and the engine implement. The block below is what they lacked.

**The rule** (`0x410F63`–`0x411139`):

1. If the **new** kind `0x52C574` ≠ 2 → accept (`0x411134`: y := the probed floor). If the **previous** kind `[esp+0x44]` = 2 → accept (`0x410F75`–`0x410F78`).
2. Otherwise the hero has just **entered a steep cell from a non-steep one**. If the new floor y is **not above** the old one (`0x52C558` ≥ `[esp+0x38]`, signed `jl` at `0x410F8A`) and there is no rider platform (`esi` = 0, `0x410F8C`–`0x410F8E`) → accept: **walking downhill onto a steep cell is free** (and then the §2.26 slide takes over).
3. If the new floor is **higher** (smaller y: an uphill entry) and there is no rider platform (`esi` = 0, `0x410F94`–`0x410F96` → `0x4110AB`): **reject** —
   - mirrored cell (it rises to the right, `0x52C5B0` ≠ 0): `x16 := (x16 − 0x80000) | 0xFFFFF` (`0x4110B9`–`0x4110C3`) = the last 1/65536 of the cell to the *left* of the boundary the hero crossed;
   - unmirrored: `x16 := (x16 + 0x80000) & 0xFFF00000` (`0x4110CA`–`0x4110D4`) = exactly the boundary (a multiple of 16 px).
   Both are "the nearest 16-px boundary" (±8 px then align), so after a step of ≤ 5 px per tick the hero lands back on the **foot side** of the cell he tried to enter. Then `0x59F23C` := the new integer x, the floor is probed again at (new x, old y) (`0x4110D9`–`0x4110FB`), kind and mirror re-latched from that probe (`0x411103`–`0x411125`), **`vx` := 0** (`0x41112A`), and y := that floor (`0x411134`).
4. With a rider platform (`esi` ≠ 0; both the uphill and the downhill entry take this path, `0x410F8C`–`0x410F94`) the hero is not snapped: he is slid along x one pixel at a time (`0x410FAB`–`0x41105B`, toward the left for a mirrored cell, else the right) until the tile floor there is no higher than the platform's surface, then stays on the platform with kind := 0 (`0x41107C`) — the platform case, not emulated here [V reading only; touches §2.39's open item (d)].

**FL99 (§2.47.c): this block also runs in the jump lockout** — the first N − 1 of the 5/10 lockout ticks go through the grounded branch `0x410F09` (floor follow within 18 px **and** this refusal), the engine's `frozen` branch does neither, which is how a hero that jumps while moving along a slope starts the air phase inside it. There is **no key, speed, run or facing test** in this block, no sound and no animation write. So at the foot of an uphill steep run the original hero stops dead (every tick the step is refused; `vx` = 0 at the end of each tick, then `+0.125` of the key's acceleration, refused again) — "blocked at the bottom of the steep". Walking **down** the steep run, jumping onto it and **standing on it** are unaffected: once he is on a steep cell (previous kind 2) nothing is rejected, and the §2.26 row 3/7 pulls him downhill whichever key is held (so a hero that *lands* on the slope cannot climb either, only slide).

**SPIN, jump, step-up.** `SPIN` in the air (`0x59F164` ≠ 0, state `0x1`) is on the airborne side of `0x410D3D`: this block is never reached, so a spinning (airborne) hero passes through the steep cells' side as the maintainer saw — the cells are one-way floors (§2.9.d) and only a *landing* on one (gate `vy > −3.25`, `0x410DB4`) counts. The **ground phase of the spin** (15–17 ticks after touchdown, §2.14.c) is grounded and is blocked like walking. A **jump** from the foot is allowed (the launch is not rejected). A hero that **lands** on a steep cell is handled by the airborne branch on the landing tick (`0x410D79`–`0x410E96`, gates §2.9.d) and begins the next tick with previous kind 2 (the landing latches the kind, `0x410C87`), so nothing is refused and he slides (§2.26). The **step-up height** is the 18-px ground-follow of `0x410F1B`; it is not a free "walk up 45° at 4 px/tick" — a 45° cell rises 1 px per px, so a 3-px step lands well inside 18, which is exactly why the explicit refusal exists.

**Our rule** (to quote for the builder): `src/lomax_modern/engine/state.py`: `player.x += player.vx` (line 1115), `_resolve_x(level, player)` (1117; solid cells only), `_resolve_floor(...)` (called after `_resolve_y`; grounded branch `if abs(bottom - floor1) > GROUND_FOLLOW_TOLERANCE_PX: return`, line 629, `GROUND_FOLLOW_TOLERANCE_PX = 18` in `entities.py:122`), the latch `player.floor_kind, player.floor_mirror = …` (1166, the probe at the new x and the **start** feet y — the original's `0x410C4E`). Nothing compares the new floor with last tick's floor or snaps x; the comment `level.py:331` ("steep grounded behaviour untraced") is stale after this card.

**Engine measurement** [M; `step_player` on the user's own `MEDIEVAL` section 0 sub-level 2 plane 2; synthetic walk, hero on the foot floor, no entities]: right held at the foot of the `0xF8` run at x 4208–4288 (a 6-cell 45° ramp rising to the right): the hero climbs 61 px (ticks on steep cells: 128, he decays back down); with the run key he climbs **156 px and leaves the top of the run at x 4366**. The `0xF0` run at x 4000–4080 walked up from the right: 49 px / **83 px with run**. The original refuses the first step in all four cases (climb 0 px).

**Known answers for tests** [derived; the rule above on a synthetic grid; flat row at y = 176 (`0xC0`), floor surfaces from `floor_offset`]:

- Mirrored ramp: flat cells in columns 0–19 of row 10, then `0xF8` at (column 20 + k, row 10 − k). Hero feet x 300, Right held from rest: `vx` = 0.125, 0.25, … until the step that would cross x = 320; **on that tick** the new floor is 175 < 176 and the previous kind is 0, so x := 319 + 65535/65536 and `vx` := 0.0; every later tick again ends at x 319.99998, `vx` 0.0 (the next tick's `vx` before the move is 0.125). Same with the run key (row 5): x never reaches 320.
- Unmirrored ramp (`0xF0`, rises to the left): steep cells in columns 15–20 descending to the right, flat floor from column 21; Left held from x 345 at 3.0: the tick that would enter column 20 (x < 336) leaves **x = 336.0 exactly, `vx` = 0.0**.
- Downhill is free: Right held from the top of the same unmirrored ramp: no snap, `vx` follows row 3 (+4.0 at tick 43, §2.26.e).
- Already on the steep cell (previous kind 2): Left held: no snap, `vx` never negative (§2.26.e item 6).
- Airborne, `SPIN` set, rising through the ramp's cells from the side: no snap, no `vx` change.

#### §2.46.d C — the tree push: pose, sound, and the landing shake [V; M for the recordings]

**The push pose.** Selector row 25 (`0x411CFD`, §2.6.2): grounded, `0x59F1FC` ≠ 0 (set by `0x4131C0`/`0x4136B0` when the hero walks into the trunk's solid box, §2.40.c) and state `0x200000` **clear** → `0x416110(hero, PUSH)` (set if different: **no one-shot flag**, so it loops, and it keeps its own rate) and, **when the global tick counter `0x52C564` & 0x1F = 0, sound `0x25` (`PUSH`, 200/256)** (`0x411D0F`–`0x411D20`) — every 32nd tick of the clock, not a 32-tick timer from the start of the push. State `0x200000` set (the contact with |vx| > 1.0 after the first-contact division, §2.40.c) goes to `0x411D2D` instead: `LND1` while `0x59F1CC` ≠ 0 [V]; that this is the squat the recording shows after the crouch is [H]. Clip data [M, `clips.py`]: `PUSH` 14 poses, rate 64 → **4 ticks a pose, 56 ticks a loop**, box (−20, −21, 20, −1); event keyframes (slot 2 = the footstep callback `+0x24`) at pose 0 (offset (−14, −1)) and pose 7 ((−12, −1)): a step every 28 ticks. All 14 poses are a hero bent low, leaning forward [M, viewing the decoded clip]. The movement row while pushing is row 8 (max ±1.0, §2.26.b).

**What the recordings show** [M]. Original: upright walk in, then **crouched push poses from ≈ 0.50 s to ≈ 0.88 s** (≈ 24 ticks), then the hero stands upright with arms out (`LND1`-like squat [H]) while the trunk keeps tilting, and lands at 3.13 s; **ours**: the hero stands upright in every frame (`STA1`; `select_clip` has no `PUSH` row: `state.py:462`–`521`; `platforms.py:54`, `trees.py:64` say so). **Q101 (c) closed by FL99 (§2.47.d):** the pose is held by the sticky pointer `0x59F1FC`, cleared only when `vx` = 0 and the object's `+0x4C` = 0 (`0x411374`–`0x41138A`), not recomputed per tick as the engine does. *Earlier anomaly text, kept for the record:* the rule needs ≥ 50 push ticks (0.83 s at 60 Hz, §2.40.e) but the crouch lasts ≈ 0.4 s; the push-start-to-landing time (0.5 → 3.13 s = 158 ticks) is in the model's range (50 push ticks + the fall: 129–156 for the four placements, §2.40.h), so the push probably continues in the `LND1` branch (state `0x200000` set) after the crouch ends; not proven.

**The shake counter `0x59E93C`** (read in full, `0x4121B1`–`0x41226B`) [V]:

- **Set:** the `Falling tree` sets it to **10** at its first landing (`0x429475`, §2.40.e; not re-armed for an already fallen tree). **Fourteen store sites besides the camera's own decrement** [V by scan of `grep 59e93c`]: the level-build store `0x40FA95` (value [H] 0); `Live` (5) — 7 stores at `0x418931` (13) and `0x4189DA`/`0x418F3A`/`0x4190DA`/`0x419D62`/`0x419F6E`/`0x41A0A9` (10 each); `Airs` (7) `0x41BD4E` (10); `Were` (30) `0x421BE8` (6); `Boul`-class handler (59) `0x428F95`–`0x428FA2`: **+2 up to a cap of 4** when the entity is in the view; `Falling tree` (61) `0x429475` (10); `Ball` (63) `0x4298C0` (6, §2.11.f); the weapon-2 bomb's explosion (70) `0x42EB0E` (10). Only the tree matters for section 0.
- **Applied, per tick, in the camera pass** (after the vertical easing, before the y clamp `0x41226B`): while the counter ≠ 0 — on a tick with `0x52C564` even a new offset is drawn: `r = (rand & 15) + 15` (15…30), `off = (r · c) >> 6` (c = the counter), **negated on ticks with bit `0x2` set, and the counter decremented on those same ticks** (`0x4121F5`–`0x412237`); on odd ticks the stored offset `0x59E798` is kept. So over four ticks the camera is shifted **+A, +A, −B, −B** (A, B drawn independently), the counter falling by 1 per four ticks. The offset is added to **cam.y only** (`0x412258`–`0x412269`): **no horizontal shake**. The unshaken cam.y is saved in `0x52C588` first and restored by the next tick's step 1 (`0x4120B7`–`0x4120DD`), so the offset never accumulates in the easing. When the counter reaches 0 the pass restores the sentinel `0xFF439EB2` (`0x412246`) and applies no offset.
- **Amplitude** [derived]: |offset| ∈ [`15c >> 6`, `30c >> 6`] px of the 320-wide game picture: c = 10 and 9: 2–4; 8, 7: 1–3; 6, 5: 1–2; 4, 3: 0–1; 2, 1: **0**. A linear decay of the envelope over ten steps of four ticks.
- **Duration** [derived]: from the first camera pass after the set (tick L) to the tenth decrement: **36 + w ticks, w = 0…3** (w = ticks until `0x52C564` ≡ 2 mod 4) = 36–39 ticks (0.60–0.65 s); nonzero offsets only while c ≥ 3, i.e. ≈ 28–35 ticks.
- **The HUD does not shake** [M]: in the original recording the HUD regions' `dy` is 0 in every frame pair (3 regions, frames 186–199 and onward) while the world moves **±10, ±7, ±5, ±2 px (1280-scale; 2.5 px per game px at the window's 5× scale)** every second frame from 3.13 s to 3.60 s (28 nominal frames) — the +A,+A,−B,−B pattern (a change every 2 ticks) at the predicted size (A + B = 4 px at c = 10 → 10 at 1280 scale). The HUD is drawn in screen space, not through the plane's y (§2.12.f) [V by design; M by the recording].
- **Ours** [M]: `dy` = 0 in all 129 real frames of `video_8eea…`; the engine stores the counter (`state.py:1366` `shake`, set by `trees.py` at the landing) and `CameraRig` (`state.py:1193`) "does not implement the shake".

#### §2.46.e D — the vine hang idle (`0x4117B1`–`0x411939`) [V; M data]

**What the original shows.** Selector row 13 (§2.15.c, re-read here): with neither Up (`0x2000`) nor Down (`0x4000`): clip `CLI3` → keep; `CLI4` or `THR3` that has wrapped → `CLI3` (`0x416110`); anything else → `CLI4`. So: grab → **`CLI4` (3 poses, rate 64: 12 ticks)** → **`CLI3` for as long as the hero hangs**; Up → `CLI2` (3 poses, 13 ticks) → `CLIM` forward (rate +128); Down → `CLI2` → `CLIM` backward (rate −128); throw → `CLI3`'s sibling `THR3`; hurt → `OUCH`. **`CLI3` is never one-shot** (no `+0x58 |= 1`; the clip advance loops), **and nothing interrupts it**: the idle counter `0x46ABBC` is written only in the grounded idle rows (`0x411E5D`–`0x411F01`) and zeroed on the shared exit `0x41203F`; there is no hang-idle timer, no second idle clip, no swing (the rope does not move; the hero's x *is* the rope's x, §2.15.a). The selector in `engine/rope.py:221`–`245` is a faithful transcription of this.

**The clip data** [M, `dumpclip.py`; a pose = the keyframes up to and including the one flagged `0x80`; each keyframe's `step` indexes **its own** sprite]:

| Clip | Poses | Rate | Ticks per loop | Body `step` per pose, in play order |
|---|---|---|---|---|
| `CLI4` | 3 | 64 | 12 | **3, 2, 1** |
| `CLI3` | 32 | 64 | 128 | 4, 5, 6, **7 ×9**, 6, 5, 4, 3, 2, **1 ×13**, 2, 3 (poses 0…31) |
| `CLI2` | 3 | 60 | 13 | 1, 2, 3 |
| `CLIM` | 16 | 102 (always overridden to ±128) | 32 | 1 … 16 |

`CLI3` also carries an arm layer (slot 1, same step as the body, at an offset that follows it) and a **blink overlay** (sprite 62, slot 0): step 2 at pose 7, step 1 at poses 22 and 25, offsets (−4, −39) and (−9, −39). So the hang idle is a **128-tick pendulum**: the body sways from step 4 up to 7 and holds there for 36 ticks (9 poses), sways down to 1 and holds for 52 ticks (13 poses), and sways back through 2 and 3 to 4.

**Which clip ours plays, and why it is wrong** [M, the repo's functions run on the user's `MAIN.WLD`]: the selection is right (`CLI4` then `CLI3`, `rope.py`), the **art lookup** is not. `Level.clip_pose(tag, i)` (`engine/level.py:1580`) returns `poses[i % len(poses)]`; the clip table is built by `load_clip_table` (`level.py:154`) from `anim_clip.resolve_body_poses` (`anim_clip.py:370`), documented as "one whole-body sprite **per stride step**", then rotated so the first keyframe's step is first (`_play_order`, `level.py:269`). The table holds `CLI3` = steps **[4, 5, 6, 7, 1, 2, 3]** (7 poses) and `CLI4` = **[3, 1, 2]**, while `ROPE_CLIP_POSES` says 32 and 3 (`entities.py:315`). The rope code advances a **pose** counter 0…31, so ours shows step `table[p mod 7]`: the 7-frame loop **4, 5, 6, 7, 1, 2, 3, 4, 5 …** at 4 ticks a frame (28-tick loop, a visible jump from 7 to 1, no holds, no blink), and `CLI4` plays 3, **1, 2**. The recording (`video_4e7c…`) shows exactly that small, fast, looping sway. `CLIM` and `CLI2` are ascending 1…n, so their table equals the original [M], which is why the climb looks right.

**Neighbours (same lookup, same defect)** [M, pose counts from `clips.py`, table lengths from `load_clip_table`; reported, not fixed here]: a clip whose pose count differs from its table length is flattened the same way — `STA1` (30 poses, table 7), `STA2` (76, 10), `WAHL` (30, 3), `THR1`/`THR2` (7, 5), `THR3` (5, 4), `OHNO` (6, 3), `CLI3` (32, 7); and `CLI4`'s order is wrong ([3, 2, 1] against [3, 1, 2]). `WALK`, `JPAD`, `PUSH`, `CLIM`, `CLI2` and most other clips have equal counts and ascending steps (`PUSH` 14 = 14). Where the engine already plays a pose by its own phase (the throw clips hold a pose by index, `STA1` pose 0) the effect is smaller; `STA1`'s idle, `STA2` and `WAHL` are the suspects.

#### §2.46.f Corrections to earlier sections

1. **§2.9 / Q43 (1), §2.26.f / Q74 (b), the level.py comment**: "the extra probes of `0x410F63` are untraced" → traced (§2.46.c): the block is the uphill steep-entry refusal; the horizontal table (§2.26.b) is **necessary but not sufficient** — the hero never gets onto a steep cell from below unless he is already on one or in the air. §2.26's sentence "the hero cannot walk up — whichever key is held, `vx` is pulled …" is correct for a hero *on* a steep cell; the foot refusal is the other half. The FL41 test "Left held (uphill) 0.0625·n, never negative" stays true (it starts on the steep cell).
2. **§2.11.f step 7** ("who sets `0x59E93C`: the `Falling tree` … and the `Ballon`'s bomb"): fourteen store sites, §2.46.d. **§2.40.i item 4** (the shake "has no source in L1") is unchanged; the effect is now specified.
3. **§2.40.c** ("the hero shows the pushing pose whenever the pass above armed the contact"): the pose is `PUSH` only while state `0x200000` is clear; otherwise `LND1` (§2.46.d). **§2.40.e** unchanged.
4. **§2.14.e/§2.14.h**: unchanged in content; §2.46.b adds that the bounce depends on the *mark*, not on the target's reaction, and the return differs from the normal return by the missing rising stage.
5. **§2.15.c** ("data: `CLI3` 32 poses rate 64 → a 128-tick hang loop"): right; add that the 32 poses use 7 distinct steps (§2.46.e), which is what the engine's table loses.

#### §2.46.g Builder list (five cards, safest first; each ends with the known answers it must pass)

All tests use synthetic worlds/fixtures (§2.26 style); game data only at run time. Do not bump versions; one changelog fragment each.

1. **FL94 — D: the vine hang art** (`engine/level.py`, `engine/rope.py`, `engine/render.py`, `tests/unit/test_rope.py` + a fixture). Give the clip table a second lookup keyed by **pose index → (body step, arm step, overlay layers)** built from `anim_clip.pose_runs` (§2.46.e), used by the rope clips (`CLI2/CLI3/CLI4/CLIM`) only; keep `resolve_body_poses` for the others. Known answers: `CLI4` plays steps 3, 2, 1 at 4 ticks each (12 ticks, then `CLI3`); `CLI3` pose `p` shows body step `[4,5,6,7,7,7,7,7,7,7,7,7,6,5,4,3,2,1,1,1,1,1,1,1,1,1,1,1,1,1,2,3][p]`, advances every 4 ticks, wraps after 128; the blink layer (sprite 62) appears at poses 7 (step 2), 22 and 25 (step 1); `CLIM`/`CLI2` unchanged (a regression test that their pose → step map is the identity). Falsifier: a recording of the original's hang over > 128 ticks showing a different cycle.
2. **FL95 — C1: the push pose** *(built as card **FL97**; status: done — `GameState._step_push`: `PUSH` is shown while a grounded, free hero's contact with a tree's solid box is armed (`support.pushed`) and state `0x200000` is clear; pose = the 14-pose loop at rate 64, 4 ticks a pose, the first armed tick shows pose 0; sound `0x25` when `tick_count & 0x1F == 0`; the footstep event keyframes are not played; **engine-measured on the real 0.2 trees #45/#53/#73**: the existing push model (§2.40.c) cycles every 10 ticks — about 8 ticks armed (`PUSH`, vx growing to > 1.0), one tick with state `0x200000` (`STA1`, vx := 0), one tick unarmed (`WALK`, vx = 0) — so the clip restarts and only poses 0–1 are seen, against ≈ 24 continuous crouch ticks in the recording; this is Q101 (c), not fixed here)* (`engine/state.py`, `engine/sound.py`; `tests/unit/test_push_pose.py`, `tests/integration/test_tree_push_real.py`).
3. **FL96 — C2: the landing shake** *(built as card **FL97**; status: done — `GameState._step_shake` and `render.shaken_camera`: the counter draws +A, +A, −B, −B at render time only, y only, clamped to [16, plane height − view height]; the HUD, text boxes and the camera's eased state are not shaken; the random stream is the engine's `GameState.rand` [H]; **engine-measured on the real 0.2 tree #53**: counter live 38 ticks (spec 36–39), 28 ticks with a non-zero offset (spec 28–35), offsets 4, 4, −4, −4, 2, 2, −2, −2, 2, 2, −3, −3, … decaying to ±1, peak 4 px; the recording's world swing ±10/7/5/2 at the 1280 scale is 4/2.8/2/0.8 px at 2.5 per game px)* (`engine/state.py`, `engine/render.py`, `engine/trees.py`; `tests/unit/test_shake.py`).
4. **FL97 — A: the helmet's bounce and the fire helmet** *(built as card **FL95**; status: done — marks are set by `hits.step_attack_hits` and the thief pass into `GameState.helmet_marked`, consumed by `helmet.step_projectile`; `Projectile.clip` is `EINS`/`ZWEI`/`DREI`, written to a snapshot only when not `EINS`; the `ZWEI`/`DREI` art is looked up per pose with every layer through its own chunk's palette slot; a `DREI` throw happens when `weapon_select` is 5, its ammo use and the `PLO2` puff are **not** modelled [H]; what a marked target does is the engine's existing reaction)* (`engine/helmet.py`, `engine/attack.py`, `engine/hits.py`, `engine/state.py`; tests in `tests/unit/test_helmet*.py`). (a) `step_projectile` must learn whether the **mark** was set this tick: a target is *markable* when it is live, on the helmet's plane, hit-eligible (`0x10000`: a hanging `Moneybag`, a live `Henchlemming`/closed-or-opened `Pots`, `Thief`; **not** a falling bag, a shattered pot or a dead lemming) and its box overlaps the helmet box — whether or not it reacts. (b) On the first marked tick of an `EINS` helmet: clip `ZWEI`, vy := −3.0, vx := 0, phase := return, counter := 0 (no rising stage: change the rising test to "`+0x84` ≠ 0", i.e. `counter > 0` only in the normal return), `PLO2` effect at (x, y − 20), same-tick steering and move. (c) A `ZWEI` helmet is not tested again; a helmet hit during its return also turns `ZWEI`. (d) Selection 5 (`DREI`, count `0x52C544`, state `0x40100`) keeps testing every tick and never bounces; until the weapon wheel exists, a `--debug-weapons` path may gate it (the engine has no `DREI` throw today). Known answers: the tick table of §2.46.b (60, −30 → hero at the origin); a standing throw at a `Henchlemming` 40 px away: it is defeated once, the helmet returns and is caught, `helmet` true again, **one** lemming freed; a throw through two overlapping targets marks both on that tick (two reactions, one bounce); a hanging `Moneybag` hit: the bag falls (|vx| 1.0 + (x & 31)/64 signed by the helmet's vx) and the helmet returns; the same helmet does not hit the *falling* bag. Risk: `hits.py`'s per-tick helmet box path is used by the witness scripts (`solve`, FL16 `--input`), re-run them; a bounce shortens flights so any recorded witness that relied on a pass-through must be regenerated.
5. **FL98 — B: the steep foot** *(built as card **FL96**; status: done — `state._refuse_steep_entry`, called from `step_player` after the x move for a hero grounded at tick start, not launching, with no rider platform; steps 1–3 of §2.46.c exactly, "steep" = floor kind 2 = bytes `0xF0`–`0xF8` (the kind of the latch, §2.9), the strict `new floor < last floor` test uses the probe at (new x, start y) against the floor under the old x; the platform branch (step 4) stays as before [H]; engine-measured on the real 0.0/0.1/0.2 runs: from the foot, 14 of 15 runs refuse walk and run (the fifteenth, 0.1 col 82, was not reachable from my foot placement); before, a hero climbed 32 px walking / 51 px running past the foot)* (`engine/state.py` step_player ground branch, new helper beside `_resolve_floor`; `tests/unit/test_slopes.py`). After the floor latch and before the ground-follow: if grounded at tick start, `prev_kind ≠ 2`, new kind = 2, no rider platform, and `new_floor < start_floor` (strict) → snap x (`0x4110B9`/`0x4110CA`, §2.46.c, in 1/65536 px: mirrored `((x16 − 8·65536) | 0xFFFFF)`, else `((x16 + 8·65536) & ~0xFFFFF)`), `vx := 0`, re-probe at (new x, start y), keep y := that floor. The platform case stays as today until S0's open item. Known answers: §2.46.c (mirrored: x stays 319.99998 and `vx` 0.0 at the end of every tick from the first refused step, also with the run key; unmirrored: x = 336.0 exactly; downhill free; on-steep no snap; airborne no snap; a spin in the air passes; the ground phase of a spin is refused). Existing tests that start the hero **on** a steep cell are unchanged; a test that starts on the flat and walks onto the ramp must change (list them). Risk: highest of the five — it changes what is reachable (the `solve` witnesses and `geometric_reachability.py` must be re-run; levels that need a run-up onto a ramp become unreachable *as in the original*). Do it last.

Each card: update `docs/file-formats.md` grades from this section to `[V + M]` once the matching recording of the original exists.

#### §2.46.h What stays open (Q101)

(a) **No recording of the original shows the helmet bounce, the steep foot or the vine idle**; all three are `[V]` by reading (the bounce and the foot also match the maintainer's report). A short recording of each — a throw into a `Henchlemming`, walking and running into the foot of a 45° ramp, hanging for 10 s — settles them. (b) **The platform branch** of the steep entry (`0x410F9C`–`0x41105B`) is read, not emulated; and the fall-through when `0x52C704` = `0x4E20` (`0x411086`–`0x4110A9`). (c) **The push timing**: closed by FL99 (§2.47.d, the sticky pointer `0x59F1FC`); the tick-level length is not measured. (d) **The random source** of the shake (`0x43AAD0`) was not traced; amplitude statistics are `[derived]` for a uniform `rand & 15`. (e) **`0x59E93C`'s other writers** (the `Boul`-class handler's +2 up to 4, the seven `Live` stores) have unread contexts. (f) The names `Live`/`Boul`/`DREI = fire` are the project's reading of 4-byte tags; the id (selection 5) is `[V]`. (g) Whether the body/arm/blink composition of `CLI3` reproduces the original's drawn pose (offsets (−32…−27, −56) body, (−19…−13, −52) arm, blink (−4 / −9, −39)) is `[M]` data, not compared against a frame.

### 2.47 Three more playtest differences: the water's blend, the jump that sinks into a slope, the tree-push pose (2026-12-20, FL99)

Maintainer playtest 2026-12-21 (card FL99; Q102): (A) "water has a weird square effect — it should be clear under the top layer", (B) "jumping on the slope can result in falling through textures", (C) "when pushing the log the animation switches to standing for a short time". Evidence: a read-only `objdump -d -M intel` pass over `LOMAX.EXE` (no execution), the engine's own code run on the user's own files and on synthetic grids, and the maintainer's files kept outside Git (`artifacts/playtest-1221/`, `artifacts/playtest-1221/fl99/`). Grades as §2.10: **[V]** read in the executable (VAs given), **[M]** measured (a screenshot, a recording, or the engine run), **[derived]** arithmetic on those, **[H]** hypothesis. Only addresses, names and integers are recorded; no frame, sprite or hash of game data is in the repository. This card took §2.47 and Q102 (free on `origin/main` when written).

**Reproduce** (scratch outside the repository): `objdump -d -M intel --no-show-raw-insn "$LOMAX_GAME_DIR/LOMAX.EXE" > lomax.asm`; `r.py 404ff0 405180` (vertex setup), `r.py 4071d7 407300` (render states), `r.py 40a7b0 40a935` (sprite queue), `r.py 407650 407830` (texture-format callback), `r.py 410bc2 410f09` / `r.py 410f09 411140` (hero tick: integration, lockout, landing, grounded branch), `r.py 411174 411398`, `r.py 411cf0 411d30` (push); `fit_alpha.py`, `fit_a2.py`, `fit_order.py`, `fit_overlap.py` (screenshot fits), `fuzz_ramp.py`, `kb.py`, `kc.py` (slope probes on synthetic grids) in `artifacts/playtest-1221/fl99/`.

#### §2.47.a Verdict, and which recording is which

1. **A, the water.** The original draws the 54 % water body with a **real alpha blend** (a textured quad with vertex alpha 138/255 through `SRCALPHA`/`INVSRCALPHA`), not the software stipple; the screenshot of the original fits alpha 138 at 7.1/255 mean error per channel against 25.0 for a stipple and 21.6 for an opaque body [M]. The engine's stipple (S0-10b) is the "square effect". A second defect in the same draw: the engine paints the **body over the crest** (`WAV3` after `WAV2`, `BACK` after `WAV1`); the original draws the crest **over** the body (error 1.3 against 13.1 [M]) — within one depth bucket the first-queued blit is the front one.
2. **B, the slope.** Not a missing landing rule: the engine's airborne landing test is structurally the original's (§2.47.c) and 11,500 random-input runs on the real 0.1 and 0.2 geometry produced **no crossing from above** [M]. What differs is the **jump lockout**: the original keeps the hero on the floor (and runs the steep-entry refusal) for the first N − 1 ticks of the 5- or 10-tick lockout, the engine **freezes y** while x keeps moving, so a hero that jumps while moving along a slope starts the air phase **up to 15 px inside it** (steep, 3 px/tick); that embedded start is the "in the slope", and a short hop or low apex never gets out: "through" [M, synthetic, deterministic].
3. **C, the tree push.** The push pose is held by a **sticky pointer** (`0x59F1FC`), cleared only on a tick where the hero's vx is 0 **and** the pushed object's `+0x4C` is 0 (`0x411374`–`0x41138A`); the engine re-arms its contact every tick and so cycles every 10 ticks. Q101 (c) is closed by reading `[V]`, the tick-level equivalence is not emulated `[H]` (§2.47.d).

**Which recording is which** [M; `ffmpeg` frame extraction, `ffprobe` pts, viewing]. Both are 2560×1440 containers of **ours** (no window chrome); real frame rates 28–35 fps.

| File | Length | Shows |
|---|---|---|
| `video_982ba88a267f.webm` | 3.7 s, 105 frames | **C, ours**: a hero pushing an upright trunk that then tilts and falls flat to form a bridge (probably 0.2's `Falling tree` [H]; a push scene like `video_8eea…` of §2.46.a); the hero stands in the push |
| `video_bd1bdecd3974.webm` | 3.8 s, 114 frames | **B, ours**: the hero at the foot of 0.2's long log (right end, beside the orange pad and the upright stump), runs up it with jumps, reaches the arch near the top at ≈ 2.0 s and **drops through the log** (pure fall, plume intact, no enemy touch, no hurt pose), 60+ px below it by 2.3 s and out of the view by 3.0 s |
| `img_4affef8020ce.png` | 2690×1530 | **A, the original** (`Lomax+` window, game area 2560×1200 = 512×240 at 5×) |
| `img_c6891cc654cc.png` | 2560×1440 | **A, ours 0.2** (426×240 at 6×) |

There is **no recording of the original for B or C** in this batch (C: `video_e0171f81247f.webm` of 2026-12-19 is the only one, §2.46.d).

#### §2.47.b A — the water's blend [V code; M by fitting the screenshot]

**Where the flag comes from.** `0x469A00` := 1 only at `0x406E6E`, after a texture-format enumeration (`0x407650`, the `EnumTextureFormats` callback: a pixel format with alpha mask `0x8000` and `DDPF_ALPHAPIXELS`, 16-bit) found a format at the chosen device (`0x406E4E`–`0x406E6E`); it is 0 after `0x406BC3` (no 3-D device). With 0 the sprite queue builds the stipple copy `0x40A510` (§2.41.g); with 1 `0x40A7B0` queues a **textured quad** node instead (`+0x44` = 1, the four corners at `+0x2C`…`+0x42`, the blend byte at `+0x46` = `0x8A`, `0x40A8C6`–`0x40A91A`) from the sprite's own surface (`0x408E80`, a `0xCC0020` copy into a texture). The retail screenshot is therefore the hardware path of a machine whose driver reports the format; the stipple path is what a machine without it shows.

**What the quad is drawn with** [V]. `0x404FF0` writes **diffuse = (alpha << 24) | 0xFFFFFF** into all four vertices (`0x405025`–`0x40505F`, alpha = the node's `+0x46`; a sprite without a blend byte carries `0xFF`, `0x40B9AA`, `0x40CD18`, i.e. opaque). The render states of the frame's execute buffer (`0x4071D7`–`0x40724A`), when `0x46AAA8` ≠ 0: `SRCBLEND` (`0x13`) := **5 (`SRCALPHA`)**, `DESTBLEND` (`0x14`) := **6 (`INVSRCALPHA`)**, `ALPHABLENDENABLE` (`0x1B`) := 1 (otherwise `SRCBLEND` := 2 `ONE`, `DESTBLEND` := 1 `ZERO`: the same quads draw opaque), `TEXTUREMAPBLEND` (`0x15`) := 7 (`COPY`) if `0x46AA48` ≠ 0, else 2 (`MODULATE`).

**The per-pixel formula** [V states, M value] for every colour channel `c` (R, G, B), `src` = the texel (the palette entry of the sprite pixel, colour key = not drawn), `dst` = the frame buffer already holding everything drawn before in the bucket walk:

```
out_c = (src_c * 138 + dst_c * 117) / 255        # 138 = 0x8A (+0xE8), 117 = 255 - 138; integer division by 255 or a >> 8 form: ±1 depending on the driver [H]
```

**Known answer** [derived, synthetic inputs, 8-bit channels, truncating division]: src (40, 80, 160), dst (200, 100, 20) → **(113, 89, 95)** (`28920/255`, `22740/255`, `24420/255`); src = dst → unchanged; src (255,255,255) over dst (0,0,0) → 138. In a 565 frame buffer the mix is done on the expanded 8-bit channels and repacked (`r >> 3`, `g >> 2`, `b >> 3`): (113, 89, 95) → R 14, G 22, B 11.

**Measured on the screenshot** [M; `fit_alpha.py`, `fit_a2.py`: a 512×240 nearest reduction of the game area, `WAV3` and `BACK` rendered through the engine's own palette lookup, alignment fitted over the 64-px phases of both layers and the y of the body]. Fit of `out = mix(WAV3, BACK)` over 11,040 body pixels: **alpha 138: mean |error| 7.06/255 per channel; best alpha 144 (7.02); alpha 128: 7.63; alpha 255 (opaque): 21.57; BACK only: 28.59; stipple (either parity): 25.0.** The floor of ≈ 7 is the 565 quantisation of both layers plus the crest pixels left in the sampled rows; the minimum is flat around 138–144, so `0x8A` is confirmed within ±8 of 255, not to the unit. The 4-px overhang of each 68-px sprite column (columns 64–67) is colour key in `WAV3` (192/192 pixels, 0 equal to columns 0–3), so **no double blend** strip exists (single-blend error 4.28 = double-blend error 4.28 on the 480 overlap samples).

**The "top layer": draw order** [V queue order; M order]. `0x431D80` queues, in this order: `WAV1`+`WAV2` alternately per column (depth 134 / 158), then the six `WAV3` (158), then the six `BACK` (134) (`0x431E34`–`0x431E8A`, `0x431F84`–`0x431FD8`, `0x432028`–`0x432050`). The queue inserts at the **head** of its depth bucket (`0x40A92D`: `[esi] := [eax]`, `[eax] := esi`). The crest is in front: on the screenshot the `WAV2` crest (pose 7 in the frame, top at S − sy − 5) over the body rows 0–9 fits **opaque, on top, 1.3/255** against 13.1 for "`WAV3` over `WAV2`" and 24.3 for "no crest" (3,085 samples, 12 poses tried [M]). So in one bucket the first-queued blit is drawn last (in front), i.e. `WAV2` over `WAV3`, and — the same rule, [derived] — `WAV1` over `BACK`. The hero (150) and the tiles (144) are behind both depth-158 layers, so the body is blended over the hero and the playfield: "clear under the top layer" is the alpha body with the crest opaque on top of it.

**Display depth.** The formula is applied by the device on the frame buffer's own channels, so a 32-bit desktop (the `Lomax+` window) and the game's 16-bit mode differ only by the final quantisation (565 repack, ≤ 1 level per channel in G, ≤ 3 in R/B). The stipple path exists for 8- and 16-bit display modes only (`0x40A610`–`0x40A75F`, §2.41.g) — it is the fallback, not the reference.

**Reproduce in the engine** (builder card FL100, below): `draw_water_back`: `BACK` first, then `WAV1` over it; `draw_water_front`: `WAV3` first, **blended per pixel against `fb`** with the formula (565 in, 565 out: `mix565` of `water_proto.py` is 12 lines), then `WAV2` over it; no `stipple`, `WAV3_BLEND` default `"alpha"`. Every `WAV3` pixel is non-zero (0 colour-key pixels in the 68×48 body); the sprite's row 48 is transparent.

#### §2.47.c B — the jump that sinks into a slope [V by reading; M on synthetic grids]

**The tick, as read** (`0x410B9F`–`0x4110FB`; the engine's counterpart in brackets). With the airborne bit (`0x49C4C4` & 1) and the lockout `0x59E764` = L:

1. The vertical integration (`0x410BED`) runs **only if L = 0 at that point**; the launch writes L := 5 (moving) or 10 (straight) (`0x4106DE`–`0x41070B`). `x += vx` always (`0x410C24`).
2. The floor probe `0x413B90(plane, x_new, y, 4)` (`0x410C4E`) runs every tick; `0x52C558` := its floor y, `0x52C574` := its kind.
3. L is decremented (`0x410D36`) **before** the branch test; `0x410D4A`: **while L ≠ 0 after the decrement the hero goes to the grounded branch `0x410F09`**, not the airborne one. The grounded branch snaps y := floor when |y − floor| ≤ 18 (`0x410F1B`–`0x410F28`, `0x411134`–`0x411139`) **and runs the steep-entry refusal `0x410F63` of §2.46.c** (x snapped to the cell boundary, vx := 0, when the new cell is steep, the previous kind is not and the new floor is higher); beyond 18 px the hero becomes airborne and L := 0 (`0x410F2F`–`0x410F5E`).
4. So of the N ticks in which y is not integrated (the launch tick and N − 1 more), the first N − 1 are grounded-branch ticks (floor-following and refusing); only the last runs the airborne landing test with no follow.

**The engine** (`state.py` `step_player`, the `frozen` branch, §2.17): `frozen = launched or (not was_grounded and jump_lockout > 1)`; `if frozen: player.on_ground = False` — **no floor snap and no `_refuse_steep_entry`** (that call is gated `was_grounded and not launched and not frozen`), x keeps moving. The comment above it, "no ground probe", is wrong: the probe runs, only the airborne branch is skipped.

**The airborne landing test is the same in both** [V by reading both]: `0x410D79`–`0x410DDC`: kind gate (flat vy > 0; shallow vy > −1.5; steep vy > −3.25), old floor `0x52C558` ≥ the tick's start y, new floor ≤ the probe's y; the probe scans from row (y − 16) >> 4 down 4 rows. `state._resolve_floor` has exactly these three tests. Corollary (and why the engine alone shows no crossing [M]): a hero whose feet are **already below last tick's floor** (old floor < start y) can never land, however slowly he falls — he is inside the one-way floor and falls out of its underside.

**Measured** [M; synthetic grids `fuzz_ramp.py`, `ka.py`, `kb.py`, `kc.py`, scratch patched copy of the engine with the two missing steps; no repository code changed]:

- A hero standing on a 45° steep cell (0xF0, descends right; the log's shape) with vx −3.0 preset, Left + Jump held, feet (300, 524): **merged engine** depth below the surface at ticks 1–6 = **3, 6, 9, 12, 15, 13** px, emerges at tick 15; **with the lockout follow** = 0, 0, 0, 0, **3**, 1, 0, then above. A short hop (jump released at tick ≤ 5) at vx −3: merged **falls through the ramp for every release tick 1–12** (feet y 701 at tick 56–72, depth ≤ 29); with the follow only releases 1–5 still fall (the 3-px airborne-branch tick, [V] the original's too), releases ≥ 6 land (depth ≤ 3). At vx −2 the follow makes **every** release land (depth ≤ 2); the merged engine falls through for releases 1–9.
- Realistic start (hero on the steep, vx −0.0625, Left + Jump): merged max depth **6** px, patched **1**; vx 0: 1 vs 0. Landing x differs by 7 px (merged 280.9, patched 273.8).
- A running jump at the foot of the ramp (flat floor, then 45° ramp rising left; jump at the boundary x 415–416, speed ≈ 1.3): merged max depth **10–12** px and lands at feet (350, 574); follow only: 2–3 px (341, 565); **follow + refusal: 1 px, x := 416.0 exactly, vx 0 for the lockout, lands at (378, 602)** — the original does not carry momentum into the slope during the lockout.
- Random plans on isolated ramps, 3,000 each, "feet more than 3 px below the surface while falling after being inside": steep **64 → 25** events with the follow, shallow **7 → 2**, mixed (0.2's profile) **43 → 17**; no **crossing from above** in any run, nor in 11,500 runs of the full `GameState` on the real 0.1/0.2 slopes [M].

**Which maintainer scene this is** [M]. `video_bd1b…` runs on 0.2's long log: the collision lines drawn by the engine (`overlay.py`) lie on the drawn top along the whole arch (shallow `0xE0`/`0xD0` pairs from cell (140, 19), the flat cells (146–151, 22), the steep run `0xF0` cells (156, 25)–(167, 36), the foot at (168–169, 37) and the flat row 38) [M]; the hero reaches the arch top at ≈ 2.0 s and falls from there. The exact input sequence is not recoverable from the recording (the camera follows the hero, no input overlay); the rows above are what the rules produce, not a replay of the recording [H for the match].

**Rule for the builder** (card FL101, `state.py` `step_player`):

1. In the `frozen` branch, for the launch tick and for every later frozen tick **except the last** (engine `jump_lockout` before the tick > 2; the last frozen tick has value 2): after `_resolve_x`, call `_refuse_steep_entry(level, player, start_floor)` (same conditions: no rider platform, previous kind ≠ 2, new kind 2, new floor higher), **then** the ground follow: `found = level.floor_at(feet_x_new, start_feet_y)`; if `found` and `|start_feet_y − found.floor| ≤ 18`: `player.y = found.floor − player.height`; otherwise the lockout ends (`jump_lockout := 0`, the hero is airborne, y unchanged, `vy` kept).
2. The last frozen tick: unchanged (no follow, no refusal; the airborne landing test runs with the new probe).
3. Drop the "no ground probe" comment.

**Known answers** (steep ramp 0xF0, 45°, rising to the **left**, feet (300, 524), `jump_lockout` after the launch tick 5, moving jump): Left + Jump held, vx −3.0 preset → feet y 521, 518, 515, 512 (follow), **512** (tick 5: x −3 more, surface 509, depth 3), then 507, 503, … ; vx 0 → depth 0 at every tick; flat foot with a run into the boundary: x at the end of the launch tick = **416.0**, vx = 0.0, then the lockout ticks keep x 416.0 (only `Left` keeps pressing: each lockout tick refuses again). Existing tests that jump from a slope with momentum change (list them when building); `solve` witnesses that rely on a jump carrying speed into a slope must be re-run (risk: medium — shorter jumps at slope feet, as in the original).

**What stays open:** the original was **not observed** doing this (no recording; the `0x410F09` grounded branch in the lockout is read, not run) — if the original also sinks on short hops at speed (the 3-px tick), the maintainer will still see it; the recording to settle it is below.

**Built (FL101)** [M, synthetic grids and the real 0.2 log]. `state.py` `_follow_lockout_floor`: the launch tick and every frozen tick whose engine `jump_lockout` before the tick is > 2 run `_refuse_steep_entry`, then snap `y` to a floor within 18 px of the tick's start y. Measured on 0.2's real log (steep cell 160, `vx` −3.0, Left + Jump held): depth below the surface at ticks 1–7 = **0, 0, 0, 0, 3, 1, 0** (before: 3, 6, 9, 12, 15, 13, 12); a hop released at tick 6, 8 or 12 lands on the log (before: falls through, depth 28–38); a running jump from the shallow foot stops at x = 2688.0 with `vx` 0 for the four follow ticks (before: depth 8). Two deliberate differences from the rule above: when **no floor lies within 18 px** the engine keeps its old freeze (y unchanged) instead of ending the lockout (a jump off a ledge or a rider platform is unchanged; the original ends the lockout there, `0x410F2F`–`0x410F5E`, not observed); and the jump kind (5 or 10 ticks) is read from `vx` **before** the refusal can zero it. Hops released in the first 5 ticks still sink (the 3-px airborne tick, [V] the original's too).

#### §2.47.d C — the tree-push pose [V by reading; tick-level behaviour not emulated]

**The pointer.** `0x59F1FC` (the pushed object) is set by the contact routines (`0x413429`, `0x4138EA`, §2.40.c) and read by the hero's tick at **three** places: the movement-row choice (`0x40FC2D`: pointer ≠ 0 → row 8, the push row, §2.26.b), the resolution `0x411174`–`0x411394`, and the pose selector row 25 (`0x411CE8`: pointer ≠ 0 and state `0x200000` clear → `PUSH`). It is **cleared at one place only**, `0x41138A`: at the end of the resolution, **only if** the hero's `vx` (`0x59F24C`) is 0 **and** the object's `+0x4C` is 0 (`0x411374`–`0x41138A`) — otherwise it stays set for the next tick without any re-arming by the object (the contact routine is not needed again). The hero's x is also re-aligned to the object's edge each tick it is set against the object's edge (`0x4111E3`–`0x41125E`, read only).

**Consequences** [derived from the reading]: (1) while the hero is moving into the trunk (`vx` ≠ 0 after the resolution) or the object is moving, the pointer **holds** and the selector keeps `0x416110(PUSH)` (set-if-different: the clip is not restarted, the pose advances at rate 64 = one pose per 4 ticks, 14 poses, 56 ticks a loop); (2) the pose drops to standing/walking only on a tick that ends with `vx` = 0 **and** `+0x4C` = 0 — the first tick the pushed object has stopped *and* the hero is stationary against it; (3) the sound `0x25` is every 32nd global tick (§2.46.d) whatever the pose.

**What the engine does differently** [M, FL97 measured: "about 8 ticks armed, one tick with `0x200000` (`STA1`, vx := 0), one tick unarmed (`WALK`)"]: the contact is **recomputed each tick** from the box overlap (`support.pushed`), and the engine's push model zeroes `vx` on the tick of the first-contact division (§2.40.c); that tick has `vx` = 0 so the *engine* has no sticky pointer to hold the pose through it, and the next tick re-arms only after a walk step. Reading says the original holds the pointer through the `vx` = 0 tick **if the object's `+0x4C` ≠ 0** (a `Loose tree` being pushed moves; a `Falling tree` is a different handler) and clears it otherwise; the ≈ 24-tick crouch of `video_e0171f81247f.webm` (§2.46.d) then ends when the trunk stops moving or the hero's vx reaches 0 with the trunk still: the stand-up and the squat that the recording shows after it are state `0x200000` → `LND1` (§2.46.d [H]).

**Q101 (c) closed as:** the crouch is not "24 ticks of an armed contact" but "a pointer that persists while `vx` ≠ 0 or `+0x4C` ≠ 0"; its length is the time the hero's pushed speed stays non-zero, which §2.40.c's model has as the first-contact ramp (`vx` grows 0.125 a tick to > 1.0). The equality of the two lengths is not measured.

**Rule for the builder** (card FL102, `state.py` `_step_push`): hold a `pushed_object` reference on the player; set it when the box contact arms (as today); **clear it only at the end of the tick when `player.vx == 0.0` and the object's own speed (`+0x4C`, 0 for a standing `Loose tree`) is 0**; show `PUSH` while it is set and state `0x200000` is clear (as today); do not restart the clip while it is set. Known answers: a hero held Right into a standing `Loose tree` from 3 px away: the clip stays `PUSH` with pose = `⌊(ticks since the first armed tick) / 4⌋ mod 14` for as long as `vx` ≠ 0 after each tick's resolution; the tick after the first with `vx` = 0 and a stationary trunk: `STA1`. Risk: low (selector only).

**Unverified:** the value of `+0x4C` for the trees (`0x429520`, `0x4292A0`) was not read in this card; the engine's per-tick `vx` trace for 0.2's trees #45/#53/#73 was not re-run; `video_982ba88a267f.webm` was identified but its pose per frame was **not** compared frame by frame (the maintainer's "switches to standing for a short time" is the engine's 10-tick cycle, FL97).

#### §2.47.e Corrections to earlier sections

1. **§2.41.g / Q94 (a)**: the blend path is no longer unobserved: the retail screenshot is the alpha path (§2.47.b); the draw order inside a depth bucket is first-queued-in-front (`WAV2` over `WAV3`, `WAV1` over `BACK`), not later-in-front.
2. **§2.46.c** (steep foot): "the platform branch / the refusal only for grounded heroes" — the refusal also runs in the lockout's first N − 1 ticks (§2.47.c).
3. **§2.46.d / Q101 (c)** and **§2.46.g card 2**: the push pose holds on the sticky pointer (§2.47.d).
4. **§2.25.f / the pot burst "later = in front [H]"** (`file-formats.md`, rock chunks): the water's `WAV2`/`WAV3` shows the opposite within a bucket; the burst's rule is untested against that and stays `[H]`. Neighbour reported, not fixed.
5. **The `state.py` comment** "no ground probe" in the lockout (§2.47.c) is wrong.

#### §2.47.f Builder list (three cards, safest first; each ends with its known answers)

1. **FL100 — water: alpha body, crest on top** (`engine/water.py`, `engine/render.py`; `tests/unit/test_water.py`). §2.47.b: remove `stipple`, blend `WAV3` per pixel with the formula; draw `BACK` then `WAV1`, `WAV3` then `WAV2`; known answers: (40, 80, 160) over (200, 100, 20) = (113, 89, 95); `fb` unchanged where `WAV3` has no pixel (row 48); a `WAV2` pixel over a `WAV3` pixel is opaque; 565 repack. Risk: low (a draw function). Falsifier: a second retail screenshot of the water over a bright background.
2. **FL101 — slope: lockout follow and refusal** (`engine/state.py` `step_player`, `tests/unit/test_slopes.py`). §2.47.c. Known answers there. Risk: medium (changes jump trajectories at slope feet).
3. **FL102 — push pose: sticky pointer** (`engine/state.py` `_step_push`, `engine/trees.py`; `tests/unit/test_push_pose.py`). §2.47.d. Risk: low; read `+0x4C` of `0x429520`/`0x4292A0` first.

#### §2.47.g What stays open (Q102)

(a) **B was not observed in the original**: record the original (`Lomax+`), standing on the long log of 0.2 (or any 45° run), Left + Jump held (moving jump uphill), and the same from the flat foot at a run, 10 s each. (b) The inputs of `video_bd1b…` are unknown; a recording with the input keys visible would pin the exact case. (c) The alpha 138 vs 144 fit is within noise; a flat-colour water screenshot would give the integer. (d) `0x46AA48` (`TEXTUREMAPBLEND` COPY vs MODULATE) was not traced; with COPY the vertex alpha would not apply and the 54 % would come from the texture alpha — the screenshot says translucent, so the MODULATE path (or texel alpha) is what ran. (e) The object `+0x4C` of the trees (§2.47.d). (f) The pot burst draw order (§2.47.e item 4).
