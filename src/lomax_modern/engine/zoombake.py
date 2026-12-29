"""The tile planes of a zoom section (§2.69) as ready bitmaps, so that a frame scales no tile.

A zoom section shows two tile planes at once, and a ``Bridge`` crossing shows them at a new scale on
every tick of its slide.  Scaling tile by tile meant hundreds of new stamps per frame (and pushed
every other stamp out of the shared cache).  Here each plane is kept as **chunks** of
:data:`CHUNK_COLS` x :data:`CHUNK_ROWS` cells, built when first seen:

* at rest a plane is shown at 1000 or 750 per mille, where a cell is a whole number of pixels: the
  chunk holds that very picture and a frame copies its opaque runs (:meth:`PlaneArt.draw`);
* at any other scale the frame reads the 1 : 1 chunk through one list of source columns and one of
  source rows (:meth:`PlaneArt.draw_scaled`), by the original's own placement rule.  The chunk is
  stored turned (column by column), so that both steps are block copies.

The pictures are those of :func:`zoomplane.draw_zoom_tiles` (the plain path, kept as the oracle and
used when :data:`bake.ENABLED` is off).  :meth:`ZoomArt.prefetch` builds a few chunks per frame
ahead of need: during the first 29 ticks of a crossing the view stands still, which is enough for
the whole slide.  Nothing drawn depends on it.
"""

from __future__ import annotations

import weakref
from array import array
from collections import OrderedDict
from collections.abc import Callable, Iterator

from ..art import DEFAULT_PALETTE_SLOT
from ..renderer import Stamp, _scale_stamp, _tile_stamp, cached_head_palette565
from .zoomplane import TILE_PX, ZOOM_1, _stretch, plane_offsets, visible_planes

CHUNK_COLS, CHUNK_ROWS = 16, 8  # cells
#: Chunks kept (the longest unused go first).  A crossing needs about 70 in a 426 px view.
MAX_CHUNKS = 128
#: The one scale besides 1000 at which a plane can rest, and the pixels of a cell there.
ZOOM_REST, REST_PX = 750, 12
#: Logical pixels around the view whose chunks are built ahead while the hero walks.
AHEAD_PX = 48

#: ``(source, first pixel in it, count, first pixel on the screen)`` along one axis.
_Piece = tuple[int, int, int, int]


class _Chunk:
    """Per row the opaque ``(start, end)`` runs; the words row by row and / or column by column."""

    __slots__ = ("height", "rows", "turned", "width", "words")

    def __init__(self, rows: list, words: array, width: int, height: int) -> None:
        self.rows = rows
        self.words: array | None = words
        self.turned: bytes | None = None
        self.width = width
        self.height = height

    def turn(self) -> None:
        """Make :attr:`turned`: the words of column 0 from top to bottom, then column 1 ..."""
        width, height, words = self.width, self.height, self.words
        out = array("H", bytes(2 * width * height))
        for y in range(height):
            out[y::height] = words[y * width : (y + 1) * width]
        self.turned = out.tobytes()


def _pieces(lo: int, hi: int, total: int, size: int) -> list[_Piece]:
    """Cut ``lo ... hi`` of an axis that repeats after ``total`` into chunk pieces."""
    out: list[_Piece] = []
    at = lo
    while at < hi:
        p = at % total
        index = p // size
        n = min((index + 1) * size, total) - p
        n = min(n, hi - at)
        out.append((index, p - index * size, n, at - lo))
        at += n
    return out


def _samples(
    offset: int, step: int, length: int, cells: int, cell: int, per_chunk: int
) -> list[tuple[int, int, list[int]]]:
    """``(chunk, first screen pixel, source pixels in the chunk)`` along one axis.

    Cell ``c`` covers the pixels from ``c * step // 1000`` to the next one's, minus ``offset``
    (``0x40CE80``); inside it output pixel ``x`` reads source pixel ``x * cell // width``.
    """
    out: list[tuple[int, int, list[int]]] = []
    tables: dict[int, list[int]] = {}
    c = offset * 1000 // step
    while (x := c * step // 1000 - offset) < length:
        width = (c + 1) * step // 1000 - offset - x
        table = tables.get(width)
        if table is None:
            table = tables[width] = [i * cell // width for i in range(width)]
        chunk, inside = divmod(c % cells, per_chunk)
        first, last = max(0, -x), min(width, length - x)
        if first < last:
            base = inside * cell
            picks = [base + i for i in table[first:last]]
            if out and out[-1][0] == chunk and inside:
                out[-1][2].extend(picks)
            else:
                out.append((chunk, x + first, picks))
        c += 1
    return out


def _first_at(picks: list[int], size: int) -> list[int]:
    """For every source pixel ``0 ... size``: how many of the (rising) ``picks`` lie before it."""
    out: list[int] = []
    for i, pick in enumerate(picks):
        if pick >= len(out):
            out += [i] * (pick + 1 - len(out))
    return out + [len(picks)] * (size + 1 - len(out))


class PlaneArt:
    """One tile plane with cells of ``cell`` physical pixels."""

    def __init__(self, art: ZoomArt, plane: int, cell: int) -> None:
        section = art.sections[plane]
        self.art = art
        self.key = (plane, cell)
        self.map = section.plane
        self.records = section.tiles
        self.cell = cell
        self.width = self.map.width_cells * cell
        self.height = self.map.height_cells * cell
        self.tiles: dict[int, tuple | None] = {}

    def tile(self, word: int) -> tuple | None:
        """The ``(start, end, words)`` runs per row of a tile word; ``None`` = nothing to draw."""
        got = self.tiles.get(word, 0)
        if got == 0:
            got = None
            if 0 < word < len(self.records):  # [V] 0x40D178: word 0 draws nothing
                got = self.art.tile(self.key[0], self.records[word], self.cell)
            self.tiles[word] = got
        return got

    def prepare(self) -> None:
        """Resolve every tile the plane uses (load time)."""
        for word in {cell.tile_word for cell in self.map.cells}:
            self.tile(word)

    def _build(self, cx: int, cy: int) -> _Chunk | None:
        cell, plane = self.cell, self.map
        c0, r0 = cx * CHUNK_COLS, cy * CHUNK_ROWS
        c1, r1 = min(c0 + CHUNK_COLS, plane.width_cells), min(r0 + CHUNK_ROWS, plane.height_cells)
        width, height = (c1 - c0) * cell, (r1 - r0) * cell
        words = array("H", bytes(2 * width * height))
        rows: list[tuple] = [()] * height
        for r in range(r0, r1):
            line = plane.cells[r * plane.width_cells + c0 : r * plane.width_cells + c1]
            here = [
                (i * cell, tile)
                for i, map_cell in enumerate(line)
                if (tile := self.tile(map_cell.tile_word)) is not None
            ]
            for dy in range(cell if here else 0):
                y = (r - r0) * cell + dy
                at = y * width
                runs: list[tuple[int, int]] = []
                start = end = -1
                for x, tile in here:
                    for dx, stop, run in tile[dy]:
                        words[at + x + dx : at + x + stop] = run
                        if x + dx != end:
                            if end >= 0:
                                runs.append((start, end))
                            start = x + dx
                        end = x + stop
                if end >= 0:
                    runs.append((start, end))
                rows[y] = tuple(runs)
        return _Chunk(rows, words, width, height) if any(rows) else None

    def chunk(self, cx: int, cy: int, turned: bool = False) -> _Chunk | None:
        """The chunk, with its words in the asked order; ``None`` when nothing in it is opaque."""
        return self.art.chunk(self, cx, cy, turned)

    def window(self, ox: int, oy: int, pw: int, ph: int) -> list[tuple[int, int]]:
        """The chunks under a window of the plane at this size."""
        size_x, size_y = CHUNK_COLS * self.cell, CHUNK_ROWS * self.cell
        columns = {p[0] for p in _pieces(ox, ox + pw, self.width, size_x)}
        rows = {p[0] for p in _pieces(oy, oy + ph, self.height, size_y)}
        return [(cx, cy) for cy in sorted(rows) for cx in sorted(columns)]

    def draw(self, fb, ox: int, oy: int) -> None:
        """Copy the plane, whose pixel ``(ox, oy)`` is the screen's first; it wraps on both axes."""
        k = fb.scale
        pw, ph, pix = fb.width * k, fb.height * k, fb.pixels
        columns = _pieces(ox, ox + pw, self.width, CHUNK_COLS * self.cell)
        for cy, y0, m, sy in _pieces(oy, oy + ph, self.height, CHUNK_ROWS * self.cell):
            for cx, x0, n, sx in columns:
                chunk = self.chunk(cx, cy)
                if chunk is None:
                    continue
                words, width = chunk.words, chunk.width
                x1 = x0 + n
                at = sy * pw + sx - x0
                src = y0 * width
                for runs in chunk.rows[y0 : y0 + m]:
                    for a, b in runs:
                        if b > x0 and a < x1:
                            if a < x0:  # noqa: PLR1730 (hot loop)
                                a = x0
                            if b > x1:  # noqa: PLR1730
                                b = x1
                            pix[at + a : at + b] = words[src + a : src + b]
                    at += pw
                    src += width

    def draw_scaled(self, fb, zoom: int, ox: int, oy: int) -> None:
        """Draw the plane, whose cells are 1 : 1 here, at ``zoom`` per mille; ``(ox, oy)`` is the
        physical offset of the scaled plane."""
        k, cell, pix = fb.scale, self.cell, fb.pixels
        pw, ph = fb.width * k, fb.height * k
        step = TILE_PX * zoom * k  # thousandths of a physical pixel per cell
        columns = [
            (cx, sx, picks, _first_at(picks, CHUNK_COLS * cell))
            for cx, sx, picks in _samples(ox, step, pw, self.map.width_cells, cell, CHUNK_COLS)
        ]
        for cy, sy, picked_rows in _samples(oy, step, ph, self.map.height_cells, cell, CHUNK_ROWS):
            top, bottom = picked_rows[0], picked_rows[-1] + 1
            for cx, sx, picks, first_at in columns:
                chunk = self.chunk(cx, cy, turned=True)
                if chunk is None or not any(chunk.rows[top:bottom]):
                    continue
                turned, stride, rows = chunk.turned, 2 * chunk.height, chunk.rows
                lo, hi = 2 * top, 2 * bottom
                block = array("H")
                block.frombytes(b"".join([turned[c * stride + lo : c * stride + hi] for c in picks]))
                span = bottom - top
                last = -1
                at = sy * pw + sx
                for row in picked_rows:
                    if row != last:
                        last = row
                        runs = [
                            (a, b)
                            for start, end in rows[row]
                            if (a := first_at[start]) < (b := first_at[end])
                        ]
                        line = block[row - top :: span] if runs else None
                    for a, b in runs:
                        pix[at + a : at + b] = line[a:b]
                    at += pw


class ZoomArt:
    """The tile planes of one zoom section at sprite scale ``k``."""

    def __init__(self, level, k: int, slot_of: Callable) -> None:
        self.k = k
        self.sections = level.sections
        self.cells = level.cells
        self.palette_head = level.palette_head
        self.zoom_planes = level.zoom_planes
        self.hero_planes = level.hero_planes
        self.slot_of = slot_of
        self.planes: dict[tuple[int, int], PlaneArt] = {}
        self.chunks: OrderedDict[tuple, _Chunk | None] = OrderedDict()
        self.builds = 0  # chunks built so far
        #: Other art to make in spare time, one piece per step (the rocks of ``Boulders``).
        self.spare: Iterator[None] | None = None
        self._tiles: dict[tuple, tuple | None] = {}  # shared by planes with equal tiles
        self._ready: tuple | None = None  # the last prefetch that found nothing to build

    def tile(self, plane: int, record, cell: int) -> tuple | None:
        slot = DEFAULT_PALETTE_SLOT if plane in self.hero_planes else self.slot_of(record)
        palette = cached_head_palette565(self.palette_head, slot)
        key = (record.slots, palette.words, cell)
        if key not in self._tiles:
            self._tiles[key] = self._make_tile(record, palette, cell)
        return self._tiles[key]

    def _make_tile(self, record, palette, cell: int) -> tuple | None:
        stamp: Stamp = _tile_stamp(record, self.cells, palette, "2x2", 0)
        if self.k > 1:
            stamp = _scale_stamp(stamp, self.k)
        if (stamp.width, stamp.height) != (cell, cell):
            stamp = _stretch(stamp, cell, cell)
        if not stamp.runs:
            return None
        rows: list[list] = [[] for _ in range(cell)]
        for dy, dx, end, words in stamp.runs:
            rows[dy].append((dx, end, words if isinstance(words, array) else array("H", words)))
        return tuple(tuple(row) for row in rows)

    def plane(self, plane: int, cell_px: int = TILE_PX) -> PlaneArt:
        key = (plane, cell_px * self.k)
        got = self.planes.get(key)
        if got is None:
            got = self.planes[key] = PlaneArt(self, *key)
        return got

    def prepare(self) -> None:
        """Scale every tile the zoom planes use, for both sizes (load time)."""
        for plane in self.zoom_planes:
            for cell_px in (TILE_PX, REST_PX):
                self.plane(plane, cell_px).prepare()

    def chunk(self, art: PlaneArt, cx: int, cy: int, turned: bool) -> _Chunk | None:
        key = (*art.key, cx, cy, turned)
        chunks = self.chunks
        if key in chunks:
            chunks.move_to_end(key)
            return chunks[key]
        got = art._build(cx, cy)
        self.builds += 1
        if got is not None and turned:
            got.turn()
            got.words = None
        chunks[key] = got
        while len(chunks) > MAX_CHUNKS:
            chunks.popitem(last=False)
        return got

    def draw(self, fb, plane: int, zoom: int, offset: tuple[int, int]) -> None:
        """One plane's tiles at ``zoom``; ``offset`` is :func:`zoomplane.plane_offsets`'."""
        ox, oy = offset[0] * fb.scale, offset[1] * fb.scale
        if zoom == ZOOM_1:
            self.plane(plane).draw(fb, ox, oy)
        elif zoom == ZOOM_REST:
            self.plane(plane, REST_PX).draw(fb, ox, oy)
        else:
            self.plane(plane).draw_scaled(fb, zoom, ox, oy)

    # -- ahead of need ----

    def _needs(self, w: int, cam: tuple[int, int], size: tuple[int, int], ahead: int) -> Iterator:
        """``(plane art, cx, cy, turned)`` of the chunks a frame at zoom offset ``w`` reads."""
        k = self.k
        for n, _depth, zoom in reversed(visible_planes(len(self.zoom_planes), w)):
            ox, oy = plane_offsets(zoom, *cam, size[0])
            pw, ph = size
            turned = zoom not in (ZOOM_1, ZOOM_REST)
            if turned:  # the window in the pixels of the 1 : 1 plane
                ox, oy = ox * 1000 // zoom - 1, oy * 1000 // zoom - 1
                pw, ph = pw * 1000 // zoom + 3, ph * 1000 // zoom + 3
            art = self.plane(self.zoom_planes[n], REST_PX if zoom == ZOOM_REST else TILE_PX)
            window = ((ox - ahead) * k, (oy - ahead) * k, (pw + 2 * ahead) * k, (ph + 2 * ahead) * k)
            for cx, cy in art.window(*window):
                yield art, cx, cy, turned

    def prefetch(
        self, offsets: tuple[int, ...], cam: tuple[int, int], size: tuple[int, int], budget: int,
        ahead: int = 0,
    ) -> None:  # fmt: skip
        """Build at most ``budget`` missing chunks for the views at the zoom offsets ``offsets``
        (soonest first), with ``ahead`` logical pixels around each."""
        asked = (offsets, cam, size, ahead)
        if asked == self._ready:
            return
        for w in offsets:
            for art, cx, cy, turned in self._needs(w, cam, size, ahead):
                if (*art.key, cx, cy, turned) not in self.chunks:
                    if budget <= 0:
                        return
                    self.chunk(art, cx, cy, turned)
                    budget -= 1
        self._ready = asked


_ARTS: dict[tuple[int, int], tuple[weakref.ref, ZoomArt]] = {}


def zoom_art(level, k: int, slot_of: Callable) -> ZoomArt:
    """The section's :class:`ZoomArt` for scale ``k``: one for all its plane views, built on first
    use.  ``slot_of(record)`` is the palette slot of a scenery tile."""
    home = level.home
    key = (id(home), k)
    hit = _ARTS.get(key)
    if hit is not None and hit[0]() is home:
        return hit[1]
    art = ZoomArt(home, k, slot_of)
    _ARTS[key] = (weakref.ref(home, lambda _r, kk=key: _ARTS.pop(kk, None)), art)
    return art
