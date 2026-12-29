"""The M4 renderer: a 16-bit ``B5G6R5`` framebuffer, palette lookup and blit.

This is the own-engine *renderer* half of the presenter (``docs/roadmap/
15-strategy-report.md`` §6): it draws the decoded ``CELL``/``TTAB``/``MAP`` data
into a 16-bit ``B5G6R5`` framebuffer with correct palette conversion and
transparency.  It is a clean-room implementation — it never reads ``LOMAX.EXE``
and it interprets nothing beyond the measured layout in
``docs/file-formats.md``.

Two halves, one rule set
------------------------

Blits go through cached :class:`Stamp` objects (palette words resolved once,
opaque runs copied by slice assignment); see :class:`StampCache`.

The hot path belongs in C (``native/``, built in CI only — see
``docs/architecture.md`` §5); this module is the **reference implementation and
test oracle**.  ``native/renderer.c`` reproduces these functions bit-for-bit and
its smoke binary asserts the same golden words the unit tests here assert.  The
rules are therefore stated once, in this module, and the C port is graded
against them.

Confidence, per claim (see ``docs/file-formats.md``):

**Verified against the retail install (V)**

* A ``CELL`` record is 8x8 palette indices (whole 64-byte records).
* A ``TTAB`` record is 16 bytes = four ``[index word, flag word]`` cells; the
  index word is a full 16-bit ``CELL`` index and the flag word carries the flip
  pair in bits 13-14 and a palette in bits 8-11.  A ``MAP`` cell is one
  big-endian ``u16`` tile word (a direct ``TTAB`` record index) plus one
  collision byte — ``N`` words then ``N`` collision bytes, padded to a multiple
  of 4.
* The ``HEAD`` palette block is 10 x 256 little-endian 15-bit words.

**Design choice, stated so a test can pin it (H)**

* *Palette conversion.*  The game's palettes are 15-bit (blue bits 0-4, green
  5-9, red 10-14) and the frame is 16-bit ``B5G6R5``, so each 15-bit word is
  widened: red and blue pass through 5->5, green 5->6 by bit replication
  (``g6 = g5<<1 | g5>>4``).  That is the round-trip-preserving expansion and the
  one the hardware uses; whether the retail exe truncated instead is not
  measured, so it is labelled ``[H]``.
* *Transparency.*  Index 0 is the transparent key (``docs/file-formats.md``
  §2.3 ``[D]``): a blit leaves the destination pixel untouched for index 0, so
  the key colour is never painted.
* *Cell pixel order.*  Row-major 8x8, the same ``[H]`` reading the exporter
  uses.
* *Tile cell order.*  A ``TTAB`` record's four cells are placed in stored order
  (``"strip"``) by default; the 16x16 2x2 assembly is an explicit ``"2x2"``
  option and is **column-major**, verified against a retail render (``[V]``,
  G1 answered — see ``art``).
* *Flip pairing.*  Bits 13-14 are the flip pair ``[V]`` (three combinations
  occur, Q21); that ``0x2000`` is the *horizontal* one and ``0x4000`` the
  vertical is ``[V]`` (Q33 answered, ``docs/file-formats.md`` §2.8).  A flipped cell occupies the same 8x8 destination box
  as its unflipped form.

**Kept explicit so a test can pin it**

* *Palette selection.*  A flag word names a palette slot in bits 8-11, but
  :func:`Framebuffer.blit_tile` takes a single :class:`Palette565` (the
  exporter's default slot) and does not switch slots per cell; multi-slot
  selection is out of the M4 blit contract.
* *Map->tile art blit.*  A ``MAP`` word is a direct ``TTAB`` record index
  (Q20).  :meth:`blit_map_field` still draws the raw ``MAP`` byte as greyscale
  — a field visualisation — while the map->tile *art* assembly is the engine's
  job and now lives in :func:`lomax_modern.engine.render_tiles`, which calls
  :meth:`blit_tile` once per visible map cell.

The fade rule
-------------

The fade/dissolve surface is rounded up to a multiple of 32
(``docs/research/02-resolution.md`` §2.4): :func:`fade_surface_width` returns
``ceil(w / 32) * 32``.  Because we own the renderer, this ceiling is ours to
lift (M9) rather than a patch target — but the rule is still honoured so the
authentic frame matches the original allocation.
"""

from __future__ import annotations

import struct
import sys
import weakref
from array import array
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass

from . import art
from .art import (
    FLIP_H,
    FLIP_V,
    PALETTE_BLOCK_OFFSET,
    PALETTE_BLOCK_SIZE,
    PALETTE_ENTRY_COUNT,
    PALETTE_SLOT_COUNT,
    ArtError,
    Cell,
    MapPlane,
    TileRecord,
)
from .scaler import Image, Mode
from .upscale import epx_flat, epx_passes

#: Index into a palette slot that is the transparent key (never painted).
TRANSPARENT_INDEX = 0

#: Pixels per side of a ``CELL`` block (``docs/file-formats.md`` §2.4 ``[V]``).
CELL_PIXELS = 8

#: Tile cell-order layouts: stored order, or the verified (``[V]``) 2x2 tile.
TILE_LAYOUTS = ("strip", "2x2")

#: ``MAP`` raw-byte channels the field blit can visualise.
MAP_CHANNELS = ("collision", "word-hi", "word-lo")


def rgb15_to_rgb565(word: int) -> int:
    """Widen a 15-bit little-endian colour to a 16-bit ``B5G6R5`` word.

    Source layout (``docs/file-formats.md`` §2.3 ``[V]``): blue bits 0-4,
    green 5-9, red 10-14.  Red and blue stay 5 bits; green widens 5->6 by bit
    replication (``[H]``, see the module docstring), so a 15-bit value and its
    16-bit form carry the same colour.
    """
    if not 0 <= word < 0x8000:
        raise ValueError(f"not a 15-bit colour word: {word}")
    red = (word >> 10) & 0x1F
    green = (word >> 5) & 0x1F
    blue = word & 0x1F
    green6 = (green << 1) | (green >> 4)
    return (red << 11) | (green6 << 5) | blue


def rgb565_to_rgb15(word: int) -> int:
    """Narrow a ``B5G6R5`` word back to 15-bit (inverse of :func:`rgb15_to_rgb565`).

    Green drops its low bit (``g5 = g6 >> 1``), which inverts the bit-replicated
    widening exactly for every colour a 15-bit source can express.
    """
    if not 0 <= word < 0x10000:
        raise ValueError(f"not a 16-bit colour word: {word}")
    red = (word >> 11) & 0x1F
    green = (word >> 5) & 0x3F
    blue = word & 0x1F
    return (red << 10) | ((green >> 1) << 5) | blue


def rgb565_to_rgb8(word: int) -> tuple[int, int, int]:
    """Widen a ``B5G6R5`` word to 8-bit channels by bit replication.

    Red and blue are 5 bits, green is 6, so each channel is widened with the
    same rule — shift up and replicate the top bits into the gap::

        r8 = r5 << 3 | r5 >> 2      g8 = g6 << 2 | g6 >> 4      b8 = b5 << 3 | b5 >> 2

    Bit replication is the only expansion that keeps full white at 255 and full
    black at 0 while making every 5/6-bit step the same width.  The tempting
    variant ``g6 << 2 | g6 >> 2`` (which the green channel used before the
    conformance harness measured it) is not replication: it changes 55 of the 64 green values — over-brightens 46 by up to 12/255, under-brightens 9 by up to 3/255
    — enough to fail a depth 16 vs 24 comparison.
    """
    if not 0 <= word < 0x10000:
        raise ValueError(f"not a 16-bit colour word: {word}")
    red = (word >> 11) & 0x1F
    green = (word >> 5) & 0x3F
    blue = word & 0x1F
    return ((red << 3) | (red >> 2), (green << 2) | (green >> 4), (blue << 3) | (blue >> 2))


def blend_rgb8(
    src: tuple[int, int, int], dst: tuple[int, int, int], alpha: int
) -> tuple[int, int, int]:
    """``SRCALPHA``/``INVSRCALPHA`` per channel: ``(src*a + dst*(255-a)) // 255``.

    ``docs/file-formats.md`` §2.47.a (alpha 138 -> 117): truncating division.
    """
    inv = 255 - alpha
    return (
        (src[0] * alpha + dst[0] * inv) // 255,
        (src[1] * alpha + dst[1] * inv) // 255,
        (src[2] * alpha + dst[2] * inv) // 255,
    )


def mix565(src: int, dst: int, alpha: int = 138) -> int:
    """Blend two ``B5G6R5`` words: expand to 8 bits, :func:`blend_rgb8`, repack (``>> 3/2/3``)."""
    r, g, b = blend_rgb8(rgb565_to_rgb8(src), rgb565_to_rgb8(dst), alpha)
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def fade_surface_width(width: int) -> int:
    """Round ``width`` up to a multiple of 32 — the fade/dissolve surface rule.

    ``ceil(w / 32) * 32`` (``docs/research/02-resolution.md`` §2.4).  A negative
    or non-integer width is rejected rather than silently rounded, because a
    wrong surface width is a bug that survives to the screen.
    """
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError(f"width must be an int, got {type(width).__name__}")
    if width < 0:
        raise ValueError(f"width must be >= 0, got {width}")
    return -(-width // 32) * 32


@dataclass(frozen=True)
class Palette565:
    """One ``HEAD`` palette slot converted to 256 ``B5G6R5`` words.

    ``transparent_index`` is never painted by a blit; the word stored at that
    index is kept so the palette round-trips, but the blit path skips it.
    """

    slot: int
    words: tuple[int, ...]
    transparent_index: int = TRANSPARENT_INDEX

    def __post_init__(self) -> None:
        if len(self.words) != PALETTE_ENTRY_COUNT:
            raise ArtError(
                f"palette slot {self.slot} holds {len(self.words)} words, "
                f"expected {PALETTE_ENTRY_COUNT}"
            )
        bad = [w for w in self.words if not 0 <= w < 0x10000]
        if bad:
            raise ArtError(f"palette word {bad[0]} does not fit in 16 bits")

    def __len__(self) -> int:
        return len(self.words)

    def word(self, index: int) -> int:
        if not 0 <= index < len(self.words):
            raise ArtError(f"palette index {index} outside 0-{len(self.words) - 1}")
        return self.words[index]


def head_palette565(head_chunk, slot: int = art.DEFAULT_PALETTE_SLOT) -> Palette565:
    """Build a :class:`Palette565` from a ``HEAD`` chunk's ``slot``.

    Reads the same 512-byte slot region the exporter reads (``art``), then
    widens each 15-bit word to ``B5G6R5`` with :func:`rgb15_to_rgb565`.
    """
    if head_chunk.tag != "HEAD":
        raise ArtError(f"head_palette565() needs a HEAD chunk, got {head_chunk.tag!r}")
    payload = head_chunk.payload
    if len(payload) < PALETTE_BLOCK_OFFSET + PALETTE_BLOCK_SIZE:
        raise ArtError(
            f"HEAD payload is {len(payload)} bytes; the palette block needs "
            f"{PALETTE_BLOCK_OFFSET + PALETTE_BLOCK_SIZE}"
        )
    if not 0 <= slot < PALETTE_SLOT_COUNT:
        raise ArtError(f"palette slot must be 0-{PALETTE_SLOT_COUNT - 1}, got {slot}")
    start = PALETTE_BLOCK_OFFSET + slot * PALETTE_ENTRY_COUNT * 2
    raw = struct.unpack(
        "<" + "H" * PALETTE_ENTRY_COUNT,
        payload[start : start + PALETTE_ENTRY_COUNT * 2],
    )
    return Palette565(slot=slot, words=tuple(rgb15_to_rgb565(w) for w in raw))


_PALETTES: dict[tuple[int, int], tuple[weakref.ref, Palette565]] = {}


def cached_head_palette565(head_chunk, slot: int = art.DEFAULT_PALETTE_SLOT) -> Palette565:
    """:func:`head_palette565`, built once per ``(chunk object, slot)``.

    Keyed by identity and dropped when the chunk (that is, its level) is freed.
    """
    key = (id(head_chunk), slot)
    hit = _PALETTES.get(key)
    if hit is not None and hit[0]() is head_chunk:
        return hit[1]
    palette = head_palette565(head_chunk, slot)
    ref = weakref.ref(head_chunk, lambda _r, k=key: _PALETTES.pop(k, None))
    _PALETTES[key] = (ref, palette)
    return palette


# -- stamps -------------------------------------------------------------------

#: Entry bound of each cache below; the oldest entry is evicted beyond it.
CACHE_LIMIT = 4096

#: Only these are cached by identity: they cannot change under the cache.
_IMMUTABLE = (bytes, tuple)


@dataclass(frozen=True)
class Stamp:
    """A pre-resolved blit: opaque runs ``(dy, dx, end, words)`` of palette words."""

    width: int
    height: int
    runs: tuple[tuple[int, int, int, tuple[int, ...]], ...]


class StampCache:
    """Identity-keyed cache whose entries keep the key objects alive.

    Because an entry holds a strong reference to every object whose ``id()`` is
    in its key, that ``id()`` cannot be reused while the entry lives.
    """

    def __init__(self, limit: int = CACHE_LIMIT) -> None:
        self.limit = limit
        self.entries: dict[Hashable, tuple[object, tuple]] = {}
        self.hits = 0
        self.builds = 0

    def get(self, key: Hashable, refs: tuple, build: Callable[[], object]):
        entry = self.entries.get(key)
        if entry is not None:
            self.hits += 1
            return entry[0]
        value = build()
        self.builds += 1
        if len(self.entries) >= self.limit:
            del self.entries[next(iter(self.entries))]
        self.entries[key] = (value, refs)
        return value

    def clear(self) -> None:
        self.entries.clear()
        self.hits = self.builds = 0


#: Stamps of cells, tiles and sprites.
STAMPS = StampCache()
#: Objects derived from a source (mirrored, cropped), one per source.
DERIVED = StampCache()


def derived(source, tag: Hashable, build: Callable[[], object]):
    """``build()`` once per ``(source object, tag)``, so its stamp is reused too.

    A mutable ``source`` is rebuilt every time.
    """
    if isinstance(source, (list, bytearray)):
        return build()
    return DERIVED.get((id(source), tag), (source,), build)


def _make_stamp(width: int, height: int, rows: Sequence[list]) -> Stamp:
    """Cut ``rows`` (``None`` = transparent) into opaque runs."""
    runs = []
    for dy, row in enumerate(rows):
        start = -1
        for x, word in enumerate(row):
            if word is None:
                if start >= 0:
                    runs.append((dy, start, x, tuple(row[start:x])))
                    start = -1
            elif start < 0:
                start = x
        if start >= 0:
            runs.append((dy, start, len(row), tuple(row[start:])))
    return Stamp(width, height, tuple(runs))


def _resolve(palette: Palette565, index: int) -> int:
    if isinstance(palette, Palette565) and 0 <= index < len(palette.words):
        return palette.words[index]
    return palette.word(index)  # raises the ArtError; or a duck-typed palette


def _paint_cell(
    rows: list[list],
    cell: Cell,
    palette: Palette565,
    x0: int,
    y0: int,
    flip: int,
    transparent_index: int,
) -> None:
    pixels = cell.pixels
    for dy in range(CELL_PIXELS):
        sy = (CELL_PIXELS - 1 - dy) if flip & FLIP_V else dy
        row = rows[y0 + dy]
        for dx in range(CELL_PIXELS):
            sx = (CELL_PIXELS - 1 - dx) if flip & FLIP_H else dx
            index = pixels[sy * CELL_PIXELS + sx]
            if index != transparent_index:
                row[x0 + dx] = _resolve(palette, index)


def _cell_stamp(
    cell: Cell, palette: Palette565, flip: int, transparent_index: int
) -> Stamp:
    rows = [[None] * CELL_PIXELS for _ in range(CELL_PIXELS)]
    _paint_cell(rows, cell, palette, 0, 0, flip, transparent_index)
    return _make_stamp(CELL_PIXELS, CELL_PIXELS, rows)


def _tile_stamp(
    record: TileRecord,
    cells: Sequence[Cell],
    palette: Palette565,
    layout: str,
    transparent_index: int,
) -> Stamp:
    placed = []
    for slot, cell_slot in enumerate(record.slots):
        if not 0 <= cell_slot.index < len(cells):
            continue
        if layout == "strip":
            dx, dy = slot * CELL_PIXELS, 0
        else:
            # Column-major: slot 0/1 fill the left column, 2/3 the right.
            # Verified against a retail render -- row-major produces visible
            # vertical striping because cells from different columns meet.
            dx = (slot // 2) * CELL_PIXELS
            dy = (slot % 2) * CELL_PIXELS
        placed.append((cells[cell_slot.index], dx, dy, cell_slot.flip))
    width = max((p[1] + CELL_PIXELS for p in placed), default=0)
    height = max((p[2] + CELL_PIXELS for p in placed), default=0)
    rows = [[None] * width for _ in range(height)]
    for cell, dx, dy, flip in placed:
        _paint_cell(rows, cell, palette, dx, dy, flip, transparent_index)
    return _make_stamp(width, height, rows)


def tile_stamp(
    record: TileRecord,
    cells: Sequence[Cell],
    palette: Palette565,
    layout: str = "strip",
    transparent_index: int = TRANSPARENT_INDEX,
) -> Stamp:
    """The :class:`Stamp` :meth:`Framebuffer.blit_tile` draws for ``record`` (cached when safe)."""
    if layout not in TILE_LAYOUTS:
        raise ArtError(f"layout must be {TILE_LAYOUTS}, got {layout!r}")
    # A list bank (or a duck-typed palette) could change in place: not cached.
    if type(cells) is tuple and isinstance(palette, Palette565):
        ids = (id(record), id(cells), id(palette))
        return STAMPS.get(
            ("tile", *ids, layout, transparent_index),
            (record, cells, palette),
            lambda: _tile_stamp(record, cells, palette, layout, transparent_index),
        )
    return _tile_stamp(record, cells, palette, layout, transparent_index)


def _sprite_stamp(
    indices: Sequence[int],
    width: int,
    height: int,
    palette: Palette565,
    transparent_index: int,
) -> Stamp:
    rows = []
    for y in range(height):
        base = y * width
        row = []
        for x in range(width):
            index = indices[base + x]
            clear = index == transparent_index
            row.append(None if clear else _resolve(palette, index))
        rows.append(row)
    return _make_stamp(width, height, rows)


# --- alpha blits ------------------------------------------------------------------------------
#
# :func:`mix565` is per channel, so a whole sprite is blended with a few big-integer operations
# instead of a Python loop over its pixels: each pixel is a 16-bit lane, and no intermediate
# value leaves its lane (at most 255 * 255 + 1 + 254).  ``v // 255`` is
# ``(v + 1 + (v >> 8)) >> 8`` for every such ``v``.


def _alpha_stamp(
    k: int,
    indices: Sequence[int],
    width: int,
    height: int,
    palette: Palette565,
    alpha: int,
    transparent_index: int,
    art: Callable[[], tuple],
) -> tuple:
    """``(dy, dx, end, red, green, blue)`` runs of the sprite ``art()`` returns at scale ``k``.

    The channel fields are the run's 8-bit source channels already multiplied by ``alpha``, one
    16-bit lane per pixel.  Built once for immutable art, like :meth:`Framebuffer.blit_sprite`.
    """

    def build() -> tuple:
        big, w, h = art()
        stamp = _sprite_stamp(big, w, h, palette, transparent_index)
        runs = []
        for dy, dx, end, words in stamp.runs:
            rgb = [rgb565_to_rgb8(word) for word in words]
            lanes = (array("H", [c[i] * alpha for c in rgb]).tobytes() for i in range(3))
            runs.append((dy, dx, end, *lanes))
        return tuple(runs)

    if type(indices) in _IMMUTABLE and isinstance(palette, Palette565):
        ident = (id(indices), width, height, id(palette), transparent_index, alpha)
        return STAMPS.get(("alpha", k, *ident), (indices, palette), build)
    return build()


def _blend_runs(pixels, fw: int, fh: int, stamp: tuple, x0: int, y0: int, alpha: int) -> None:
    """:func:`mix565` the ``stamp`` at ``(x0, y0)`` over the ``fw`` x ``fh`` buffer ``pixels``.

    All visible pixels are gathered into one integer, blended, and written back.
    """
    # runs are in row order, so a sprite wholly above or below the buffer is rejected at once
    if not stamp or y0 + stamp[0][0] >= fh or y0 + stamp[-1][0] < 0:
        return
    spans, under, red, green, blue = [], [], [], [], []
    words = isinstance(pixels, array)  # the k x buffer; the 1x buffer is a list
    view = memoryview(pixels) if words else None
    for dy, dx, end, sr, sg, sb in stamp:
        y = y0 + dy
        if not 0 <= y < fh:
            continue
        a, b = x0 + dx, x0 + end
        lo, hi = max(a, 0), min(b, fw)
        if lo >= hi:
            continue
        row = y * fw
        spans.append((row + lo, row + hi))
        under.append(view[row + lo : row + hi] if words else array("H", pixels[row + lo : row + hi]))
        if lo != a or hi != b:
            cut = slice(2 * (lo - a), 2 * (hi - a))
            sr, sg, sb = sr[cut], sg[cut], sb[cut]
        red.append(sr)
        green.append(sg)
        blue.append(sb)
    if not spans:
        return
    order = sys.byteorder
    dst = b"".join(under)
    size = len(dst)
    ones = int.from_bytes(array("H", [1]).tobytes() * (size // 2), order)
    m3, m7, m31, m63, m255 = ones * 3, ones * 7, ones * 31, ones * 63, ones * 255
    d = int.from_bytes(dst, order)
    inv = 255 - alpha

    def mix(under8: int, src: list) -> int:
        v = under8 * inv + int.from_bytes(b"".join(src), order)
        return ((v + ones + ((v >> 8) & m255)) >> 8) & m255

    r, g, b = (d >> 11) & m31, (d >> 5) & m63, d & m31
    r = mix((r << 3) | ((r >> 2) & m7), red)
    g = mix((g << 2) | ((g >> 4) & m3), green)
    b = mix((b << 3) | ((b >> 2) & m7), blue)
    out = (((r >> 3) & m31) << 11) | (((g >> 2) & m63) << 5) | ((b >> 3) & m31)
    result = array("H", out.to_bytes(size, order))
    source = memoryview(result) if words else result
    target = view if words else pixels
    at = 0
    for start, stop in spans:
        target[start:stop] = source[at : at + stop - start]
        at += stop - start


class Framebuffer:
    """A mutable 16-bit ``B5G6R5`` framebuffer with the blit primitives.

    Pixels are packed ``u16`` words; ``to_bytes()`` emits little-endian words
    suitable for a 16-bit surface, and :meth:`to_image` hands the buffer to the
    scaler/presenter unchanged.  ``set`` clips silently, so a tile blitted
    partly off-screen is clipped rather than rejected.
    """

    #: Sprite-scale factor k; ``width`` / ``height`` are always LOGICAL.
    scale = 1

    def __init__(self, width: int, height: int, fill: int = 0) -> None:
        if width <= 0 or height <= 0:
            raise ValueError(f"framebuffer must be positive, got {width}x{height}")
        self.width = width
        self.height = height
        self.pixels = [fill] * (width * height)

    def set(self, x: int, y: int, value: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y * self.width + x] = value

    def pixel(self, x: int, y: int) -> int:
        return self.pixels[y * self.width + x]

    def row_words(self, y: int, x: int, n: int) -> list[int]:
        """The ``n`` logical words of logical row ``y`` from ``x`` (a new list)."""
        at = y * self.width + x
        return self.pixels[at : at + n]

    def write_row(self, y: int, x: int, words: Sequence[int]) -> None:
        """Store ``words`` at logical ``(x, y)``; the caller has clipped."""
        at = y * self.width + x
        self.pixels[at : at + len(words)] = words

    def remap(self, mapping: Sequence[int]) -> None:
        """Replace every word ``w`` by ``mapping[w]`` (fade tables)."""
        self.pixels[:] = map(mapping.__getitem__, self.pixels)

    def fill_all(self, value: int) -> None:
        """Set every pixel to ``value``."""
        self.pixels[:] = [value] * len(self.pixels)

    def fill_rect(self, x0: int, y0: int, w: int, h: int, value: int) -> None:
        a, b = max(x0, 0), min(x0 + w, self.width)
        if a >= b:
            return
        pixels, width = self.pixels, self.width
        row = [value] * (b - a)
        for y in range(max(y0, 0), min(y0 + h, self.height)):
            pixels[y * width + a : y * width + b] = row

    def _draw_stamp(self, stamp: Stamp, x0: int, y0: int) -> None:
        """Copy a stamp's opaque runs to ``(x0, y0)``, clipped at the edges."""
        pixels, width, height = self.pixels, self.width, self.height
        if 0 <= x0 <= width - stamp.width and 0 <= y0 <= height - stamp.height:
            origin = y0 * width + x0
            for dy, dx, end, words in stamp.runs:
                row = origin + dy * width
                pixels[row + dx : row + end] = words
            return
        if x0 >= width or y0 >= height:
            return
        if x0 + stamp.width <= 0 or y0 + stamp.height <= 0:
            return
        for dy, dx, end, words in stamp.runs:
            y = y0 + dy
            if not 0 <= y < height:
                continue
            a, b = x0 + dx, x0 + end
            lo = a if a > 0 else 0  # noqa: FURB136 (hot loop)
            hi = b if b < width else width  # noqa: FURB136
            if lo < hi:
                row = y * width
                pixels[row + lo : row + hi] = words[lo - a : hi - a]

    def blit_cell(
        self,
        cell: Cell,
        palette: Palette565,
        x0: int,
        y0: int,
        *,
        flip: int = 0,
        transparent_index: int = TRANSPARENT_INDEX,
    ) -> None:
        """Draw one 8x8 cell at ``(x0, y0)``; index ``transparent_index`` is skipped.

        ``flip`` is ``FLIP_H``/``FLIP_V`` (or both) from a tile flag word; the
        cell is mirrored about its own axis so it still occupies the same 8x8
        destination box.
        """
        if type(cell.pixels) in _IMMUTABLE and isinstance(palette, Palette565):
            stamp = STAMPS.get(
                ("cell", id(cell), id(palette), flip, transparent_index),
                (cell, palette),
                lambda: _cell_stamp(cell, palette, flip, transparent_index),
            )
        else:
            stamp = _cell_stamp(cell, palette, flip, transparent_index)
        self._draw_stamp(stamp, x0, y0)

    def blit_tile(
        self,
        record: TileRecord,
        cells: Sequence[Cell],
        palette: Palette565,
        x0: int,
        y0: int,
        *,
        layout: str = "strip",
        transparent_index: int = TRANSPARENT_INDEX,
    ) -> None:
        """Draw a ``TTAB`` record as its four cells, in ``layout`` order.

        ``"strip"`` places the four cells side by side (stored order, 32x8);
        ``"2x2"`` assembles the 16x16 tile in **column-major** order (``[V]``).
        Each cell honours its flag word's flip; a cell index outside the bank
        is left empty (background), never repaired.
        """
        self._draw_stamp(
            tile_stamp(record, cells, palette, layout, transparent_index), x0, y0
        )

    def blit_sprite(
        self,
        indices: Sequence[int],
        width: int,
        height: int,
        palette: Palette565,
        x0: int,
        y0: int,
        *,
        transparent_index: int = TRANSPARENT_INDEX,
    ) -> None:
        """Draw an indexed sprite (row-major palette indices) at ``(x0, y0)``.

        This is the ANIM-sprite counterpart of :meth:`blit_cell`: each index is
        looked up in ``palette`` and index ``transparent_index`` is skipped, so
        the sprite's transparent border never paints.  The blit clips at the
        buffer edge, so a sprite partly off-screen is clipped rather than
        rejected.
        """
        if type(indices) in _IMMUTABLE and isinstance(palette, Palette565):
            ident = (id(indices), width, height, id(palette), transparent_index)
            stamp = STAMPS.get(
                ("sprite", *ident),
                (indices, palette),
                lambda: _sprite_stamp(
                    indices, width, height, palette, transparent_index
                ),
            )
        else:
            stamp = _sprite_stamp(indices, width, height, palette, transparent_index)
        self._draw_stamp(stamp, x0, y0)

    def blit_sprite_alpha(
        self,
        indices: Sequence[int],
        width: int,
        height: int,
        palette: Palette565,
        x0: int,
        y0: int,
        alpha: int,
        *,
        transparent_index: int = TRANSPARENT_INDEX,
    ) -> None:
        """Draw an indexed sprite blended over what is already in the buffer.

        Every opaque pixel becomes :func:`mix565` ``(sprite, backdrop, alpha)``;
        ``transparent_index`` pixels and everything off-buffer are left alone.
        """
        stamp = _alpha_stamp(
            1, indices, width, height, palette, alpha, transparent_index,
            lambda: (indices, width, height),
        )  # fmt: skip
        _blend_runs(self.pixels, self.width, self.height, stamp, x0, y0, alpha)

    def alpha_runs(
        self,
        indices: Sequence[int],
        width: int,
        height: int,
        palette: Palette565,
        alpha: int,
    ) -> tuple:
        """The sprite's blend runs at logical size, for :meth:`scaled_alpha_runs`.  Not cached
        here: the caller keeps what it needs."""
        art = list(indices)  # a list keeps _alpha_stamp from holding it in STAMPS
        return _alpha_stamp(
            1, art, width, height, palette, alpha, TRANSPARENT_INDEX, lambda: (art, width, height)
        )

    def scaled_alpha_runs(self, runs: tuple) -> tuple:
        """:meth:`alpha_runs` at this buffer's scale, for :meth:`blit_alpha_runs`."""
        return runs

    def blit_alpha_runs(self, runs: tuple, x0: int, y0: int, alpha: int) -> None:
        """:meth:`blit_sprite_alpha` of :meth:`scaled_alpha_runs`."""
        _blend_runs(self.pixels, self.width, self.height, runs, x0, y0, alpha)

    def blit_map_field(
        self,
        plane: MapPlane,
        x0: int = 0,
        y0: int = 0,
        *,
        channel: str = "collision",
        scale: int = 1,
    ) -> None:
        """Draw one raw ``MAP`` byte per cell as greyscale (no invented art).

        ``channel`` picks the collision byte or one byte of the tile word (a
        direct ``TTAB`` record index); the value is drawn verbatim as greyscale,
        so the field is made visible, never re-derived.  Value 0 (empty) is
        skipped.  This is a field visualisation, not the map->tile art blit.
        """
        if channel not in MAP_CHANNELS:
            raise ArtError(f"channel must be {MAP_CHANNELS}, got {channel!r}")
        if scale < 1:
            raise ArtError(f"scale must be >= 1, got {scale}")
        for cy in range(plane.height_cells):
            for cx in range(plane.width_cells):
                cell = plane.at(cx, cy)
                if channel == "collision":
                    value = cell.collision
                elif channel == "word-hi":
                    value = (cell.tile_word >> 8) & 0xFF
                else:
                    value = cell.tile_word & 0xFF
                if value == 0:
                    continue
                # 8-bit byte -> 5/6/5 grey by truncation; byte values 1..7
                # collapse to black in 5-bit precision (inherent, not a bug).
                grey = (value >> 3) << 11 | (value >> 2) << 5 | (value >> 3)
                self.fill_rect(x0 + cx * scale, y0 + cy * scale, scale, scale, grey)

    def to_bytes(self) -> bytes:
        """The buffer as little-endian ``u16`` words (a real 16-bit surface)."""
        return struct.pack("<" + "H" * len(self.pixels), *self.pixels)

    def to_image(self) -> Image:
        """Freeze the buffer as a scaler ``Image`` in ``RGB565`` mode."""
        return Image(Mode.RGB565, self.width, self.height, tuple(self.pixels))

    def to_rgba(self) -> bytes:
        """Convert the buffer to RGBA8888 bytes (opaque), for PNG export.

        Channels are widened with :func:`rgb565_to_rgb8` (bit replication), so
        the exported image carries the same colour the surface does.
        """
        out = bytearray()
        for word in self.pixels:
            out += bytes((*rgb565_to_rgb8(word), 255))
        return bytes(out)


# --- the k x framebuffer (UPS-1) ------------------------------------------------------------


def _scale_stamp(stamp: Stamp, k: int) -> Stamp:
    """``stamp`` made ``k`` times bigger: runs become PHYSICAL ``array('H')`` runs.

    This is the one place that grows a stamp.  ``k == 2`` smooths it with EPX in WORD space
    (the words are already resolved through the layer's own palette slot and flip, and EPX
    commutes with an injective palette permutation); other ``k`` replicate.  Every physical
    row of each logical row is present.
    """
    if k in (2, 4):
        return _epx_stamp(stamp, 1 if k == 2 else 2)
    runs = []
    for dy, dx, end, words in stamp.runs:
        wide = array("H", bytes(2 * k * len(words)))
        for j in range(k):
            wide[j::k] = array("H", words)
        for j in range(k):
            runs.append((dy * k + j, dx * k, end * k, wide))
    return Stamp(stamp.width * k, stamp.height * k, tuple(runs))


def _epx_stamp(stamp: Stamp, passes: int = 1) -> Stamp:
    w, h = stamp.width, stamp.height
    grid: list[list] = [[None] * w for _ in range(h)]
    for dy, dx, end, words in stamp.runs:
        grid[dy][dx:end] = words
    big = epx_passes(grid, w, h, None, passes)
    runs = []
    for y, row in enumerate(big):
        start = -1
        for x, word in enumerate(row):
            if word is None:
                if start >= 0:
                    runs.append((y, start, x, array("H", row[start:x])))
                    start = -1
            elif start < 0:
                start = x
        if start >= 0:
            runs.append((y, start, len(row), array("H", row[start:])))
    return Stamp(w << passes, h << passes, tuple(runs))


def _scale_bitmap(rows: Sequence[Sequence[int]], k: int) -> list[array]:
    """Logical rows of words made ``k`` times bigger (physical rows of ``array('H')``)."""
    out = []
    for row in rows:
        wide = array("H", bytes(2 * k * len(row)))
        for j in range(k):
            wide[j::k] = array("H", row)
        out.extend(wide[:] for _ in range(k))
    return out


def _scale_indices(
    indices: Sequence[int], width: int, height: int, k: int
) -> tuple[list[int], int, int]:
    """A row-major index bitmap made ``k`` times bigger; returns ``(indices, w*k, h*k)``."""
    out: list[int] = []
    for y in range(height):
        row = indices[y * width : (y + 1) * width]
        wide = [0] * (width * k)
        for j in range(k):
            wide[j::k] = row
        for _ in range(k):
            out.extend(wide)
    return out, width * k, height * k


class ScaledFramebuffer(Framebuffer):
    """A framebuffer composed at ``k`` x resolution; the draw API stays LOGICAL.

    ``width`` / ``height`` are the logical size; :attr:`pixels` is an ``array('H')`` of the
    PHYSICAL size ``(width * k) * (height * k)``.  Every primitive takes logical
    coordinates and writes ``k`` x ``k`` blocks.

    ``k == 1`` draws the very picture of the base class; its ``array`` takes a run of words as
    one block copy and needs no conversion for the window (:func:`new_framebuffer`'s ``words``).
    """

    def __init__(self, width: int, height: int, fill: int = 0, scale: int = 2) -> None:
        super().__init__(1, 1)
        if width <= 0 or height <= 0:
            raise ValueError(f"framebuffer must be positive, got {width}x{height}")
        self.width = width
        self.height = height
        self.scale = scale
        self.pw = width * scale
        self.ph = height * scale
        self.pixels = array("H", [fill]) * (self.pw * self.ph)

    def set(self, x: int, y: int, value: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            k, pw = self.scale, self.pw
            block = array("H", [value]) * k
            for j in range(k):
                at = (y * k + j) * pw + x * k
                self.pixels[at : at + k] = block

    def pixel(self, x: int, y: int) -> int:
        return self.pixels[y * self.scale * self.pw + x * self.scale]

    def row_words(self, y: int, x: int, n: int) -> array:
        """``n`` logical words of logical row ``y`` from ``x`` (an ``array('H')``)."""
        k = self.scale
        at = y * k * self.pw + x * k
        return self.pixels[at : at + n * k : k]

    def write_row(self, y: int, x: int, words: Sequence[int]) -> None:
        k, pw = self.scale, self.pw
        n = len(words)
        if n == 0:
            return
        src = words if isinstance(words, array) else array("H", words)
        if k == 1:
            at = y * pw + x
            self.pixels[at : at + n] = src
            return
        wide = array("H", bytes(2 * k * n))
        for j in range(k):
            wide[j::k] = src
        for j in range(k):
            at = (y * k + j) * pw + x * k
            self.pixels[at : at + k * n] = wide

    def remap(self, mapping: Sequence[int]) -> None:
        self.pixels = array("H", map(mapping.__getitem__, self.pixels))

    def fade_rgb(
        self, red: Sequence[int], green: Sequence[int], blue: Sequence[int]
    ) -> None:
        """Replace every word by ``red[r] | green[g] | blue[b]`` (RGB565 fields, UPS-3).

        Same result as :meth:`remap` with the table built from those three, but computed on the
        byte planes with ``bytes.translate`` and big-int ``|`` (all C), about 4x faster over
        the k x buffer.  ``red`` values must lie in the high byte (``r << 11``) and ``blue``
        in the low byte; ``green`` may span both (``g << 5``).
        """
        n = len(self.pixels)
        if n == 0:
            return
        swap = sys.byteorder == "big"
        if swap:
            self.pixels.byteswap()  # little-endian words from here on
        raw = self.pixels.tobytes()
        lo, hi = raw[0::2], raw[1::2]
        t_r = bytes(red[h >> 3] >> 8 for h in range(256))
        t_hg = bytes((h & 7) << 3 for h in range(256))  # high byte's low 3 green bits
        t_lg = bytes(v >> 5 for v in range(256))  # low byte's top 3 green bits
        t_b = bytes(blue[v & 31] for v in range(256))
        t_gh = bytes(green[g] >> 8 for g in range(64)) + bytes(192)
        t_gl = bytes(green[g] & 255 for g in range(64)) + bytes(192)
        fi = int.from_bytes
        gcode = (fi(hi.translate(t_hg), "little") | fi(lo.translate(t_lg), "little")).to_bytes(
            n, "little"
        )
        out_hi = fi(hi.translate(t_r), "little") | fi(gcode.translate(t_gh), "little")
        out_lo = fi(gcode.translate(t_gl), "little") | fi(lo.translate(t_b), "little")
        res = bytearray(2 * n)
        res[0::2] = out_lo.to_bytes(n, "little")
        res[1::2] = out_hi.to_bytes(n, "little")
        out = array("H")
        out.frombytes(bytes(res))
        if swap:
            out.byteswap()
        self.pixels = out

    def fill_all(self, value: int) -> None:
        self.pixels = array("H", [value]) * len(self.pixels)

    def fill_rect(self, x0: int, y0: int, w: int, h: int, value: int) -> None:
        a, b = max(x0, 0), min(x0 + w, self.width)
        if a >= b:
            return
        k, pw = self.scale, self.pw
        row = array("H", [value]) * ((b - a) * k)
        for y in range(max(y0, 0) * k, min(y0 + h, self.height) * k):
            self.pixels[y * pw + a * k : y * pw + b * k] = row

    def _scaled_stamp(self, stamp: Stamp) -> Stamp:
        k = self.scale
        return STAMPS.get(
            ("scaled", k, id(stamp)), (stamp,), lambda: _scale_stamp(stamp, k)
        )

    def _draw_stamp(self, stamp: Stamp, x0: int, y0: int) -> None:
        """Copy a stamp's opaque runs to logical ``(x0, y0)``; clipped in PHYSICAL space."""
        k = self.scale
        self.draw_physical(self._scaled_stamp(stamp), x0 * k, y0 * k)

    def draw_physical(self, big: Stamp, px0: int, py0: int) -> None:
        """Copy the runs of a stamp that is at the physical size already."""
        pw, ph = self.pw, self.ph
        if px0 >= pw or py0 >= ph or px0 + big.width <= 0 or py0 + big.height <= 0:
            return
        pixels = self.pixels
        for dy, dx, end, words in big.runs:
            y = py0 + dy
            if not 0 <= y < ph:
                continue
            a, b = px0 + dx, px0 + end
            lo = a if a > 0 else 0  # noqa: FURB136 (hot loop)
            hi = b if b < pw else pw  # noqa: FURB136
            if lo < hi:
                row = y * pw
                pixels[row + lo : row + hi] = (
                    words if (lo == a and hi == b) else words[lo - a : hi - a]
                )

    def blit_sprite_alpha(
        self,
        indices: Sequence[int],
        width: int,
        height: int,
        palette: Palette565,
        x0: int,
        y0: int,
        alpha: int,
        *,
        transparent_index: int = TRANSPARENT_INDEX,
    ) -> None:
        """As the base method: the opaque sprite is scaled first, then blended per PHYSICAL pixel."""
        k = self.scale

        def art() -> tuple:
            if k in (2, 4):
                return epx_flat(indices, width, height, transparent_index, 1 if k == 2 else 2)
            return _scale_indices(indices, width, height, k)

        stamp = _alpha_stamp(k, indices, width, height, palette, alpha, transparent_index, art)
        _blend_runs(self.pixels, self.pw, self.ph, stamp, x0 * k, y0 * k, alpha)

    def scaled_alpha_runs(self, runs: tuple) -> tuple:
        """Pixel blocks, not smoothing, as for other turned sprites."""
        k, out = self.scale, []
        for dy, dx, end, *lanes in runs:
            wide = []
            for lane in lanes:
                small = array("H", lane)
                big = array("H", bytes(2 * k * len(small)))
                for j in range(k):
                    big[j::k] = small
                wide.append(big.tobytes())
            out += [(dy * k + j, dx * k, end * k, *wide) for j in range(k)]
        return tuple(out)

    def blit_alpha_runs(self, runs: tuple, x0: int, y0: int, alpha: int) -> None:
        k = self.scale
        _blend_runs(self.pixels, self.pw, self.ph, runs, x0 * k, y0 * k, alpha)

    def to_bytes(self) -> bytes:
        """The buffer as little-endian ``u16`` words (physical size)."""
        if sys.byteorder == "big":
            swapped = array("H", self.pixels)
            swapped.byteswap()
            return swapped.tobytes()
        return self.pixels.tobytes()

    def to_image(self) -> Image:
        return Image(Mode.RGB565, self.pw, self.ph, tuple(self.pixels))


def new_framebuffer(
    width: int, height: int, fill: int = 0, scale: int = 1, *, words: bool = False
) -> Framebuffer:
    """A framebuffer for a ``width`` x ``height`` LOGICAL view at sprite scale ``scale``.

    ``words`` asks for an ``array('H')`` of pixels at scale 1 too (it always is one above): for
    pictures made of large ready bitmaps.
    """
    if scale == 1 and not words:
        return Framebuffer(width, height, fill)
    if scale in (1, 2, 4):
        return ScaledFramebuffer(width, height, fill, scale)
    raise ValueError(f"sprite scale must be 1, 2 or 4, got {scale}")
