"""UPS-7: static art drawn once, a camera window copied per frame (frames in an array of words).

At ``--sprite-scale 2|4`` the frame is composed at k x resolution and two parts of it never
change while a level runs, so they are prepared once and only copied each frame:

* the **tile plane** (:class:`TileBake`): the playfield's ``MAP`` cells, drawn through the very
  stamps :meth:`Framebuffer.blit_tile` uses and cut into vertical bands of
  :data:`BAND_CELLS` cell columns.  A band stores, per physical row, the merged opaque runs and
  their words; a frame copies the runs that meet the camera window.  Bands are built the first
  time they are seen and the oldest unseen ones are dropped, so memory is bounded by the
  window, not the level.
* the **backdrop layers** (:func:`composite_window`): the same pre-rendered k x bitmaps as
  before, but each row's runs are indexed so a frame copies exactly the runs inside the window
  (a layer whose period is shorter than the window is stored tiled, so it is one slice per row).

Everything that moves or changes (sprites, hero, enemies, water, HUD, text boxes, fades) is
drawn live on top, in the unchanged order, so the output is identical to the plain path.
:data:`ENABLED` switches the whole module off (the plain path); tests use it as the oracle.
"""

from __future__ import annotations

import weakref
from array import array
from bisect import bisect_right
from collections import OrderedDict

from ..art import DEFAULT_PALETTE_SLOT
from ..renderer import _scale_stamp, cached_head_palette565, tile_stamp

#: Master switch: ``False`` draws every frame the plain way (the test oracle).
ENABLED = True

#: Tile-plane band width, in cell columns (16 px each, so 256 logical px).
BAND_CELLS = 16

#: Bands kept beyond the ones the window needs (the oldest unseen are dropped first).
SPARE_BANDS = 1

#: Cell rows of the next band built per frame while it is prefetched (a band has 40-44).
PREFETCH_ROWS = 3


# -- backdrop layers ----------------------------------------------------------------------


class _Index:
    """One bitmap's rows with their run starts/ends, tiled ``m`` times along x."""

    __slots__ = ("ends", "rows", "solid", "starts")

    def __init__(self, rows, starts, ends) -> None:
        #: Per row: it has no hole.
        self.solid = [
            len(a) == 1 and a[0] == 0 and b[0] == len(row) for row, a, b in zip(rows, starts, ends)
        ]
        self.rows = rows
        self.starts = starts
        self.ends = ends


def _index(bm, m: int) -> _Index:
    """``bm``'s row index, with every row repeated ``m`` times (cached on the bitmap)."""
    cache = bm.__dict__.setdefault("_windows", {})
    ix = cache.get(m)
    if ix is not None:
        return ix
    width = bm.width
    if m == 1:
        rows = bm.rows
        runs_by_row = bm.runs
    else:
        rows = [row * m for row in bm.rows]
        runs_by_row = []
        for runs in bm.runs:
            merged: list[tuple[int, int]] = []
            for j in range(m):
                for a, b in runs:
                    a += j * width
                    b += j * width
                    if merged and merged[-1][1] == a:
                        merged[-1] = (merged[-1][0], b)
                    else:
                        merged.append((a, b))
            runs_by_row.append(merged)
    starts = [tuple(a for a, _ in runs) for runs in runs_by_row]
    ends = [tuple(b for _, b in runs) for runs in runs_by_row]
    ix = cache[m] = _Index(rows, starts, ends)
    return ix


def composite_window(
    pix, vw: int, vh: int, bm, ox: int, oy: int, wrap_x: bool, wrap_y: bool, top: int = 0
) -> None:
    """Draw ``bm`` into ``pix``: the same picture as :func:`render._composite`, window-indexed.

    Screen pixel ``(sx, sy)`` shows bitmap pixel ``(sx + ox, sy + oy)`` (modulo the size on a
    wrapping axis, absent outside it otherwise); only opaque runs are written, none above row
    ``top``.
    """
    width, height = bm.width, bm.height
    if wrap_x:
        m = 1 if width >= vw else -(-(width + vw) // width)
        x0 = ox % width
        if m > 1 or x0 + vw <= width:
            segs = ((x0, x0 + vw, 0),)
        else:
            n = width - x0
            segs = ((x0, width, 0), (0, vw - n, n))
    else:
        m = 1
        lo, hi = max(ox, 0), min(ox + vw, width)
        if lo >= hi:
            return
        segs = ((lo, hi, lo - ox),)
    ix = _index(bm, m)
    rows, starts_by_row, ends_by_row, solid = ix.rows, ix.starts, ix.ends, ix.solid
    if wrap_y:
        sy_lo, sy_hi = top, vh
    else:
        sy_lo, sy_hi = max(top, -oy), min(vh, height - oy)
    for sy in range(sy_lo, sy_hi):
        by = (sy + oy) % height if wrap_y else sy + oy
        if solid[by]:
            for lo, hi, dst in segs:
                pix[sy * vw + dst : sy * vw + dst + hi - lo] = rows[by][lo:hi]
            continue
        ends = ends_by_row[by]
        if not ends:
            continue
        starts = starts_by_row[by]
        src = rows[by]
        base = sy * vw
        count = len(ends)
        for lo, hi, dst in segs:
            shift = base + dst - lo
            i = bisect_right(ends, lo)
            while i < count:
                a = starts[i]
                if a >= hi:
                    break
                b = ends[i]
                if a < lo:  # noqa: PLR1730 (hot loop)
                    a = lo
                if b > hi:  # noqa: PLR1730
                    b = hi
                pix[shift + a : shift + b] = src[a:b]
                i += 1


# -- tile plane ---------------------------------------------------------------------------


class _Band:
    """One band: per band-local physical row the opaque ``(x0, x1, w0, w1)`` runs, and the words.

    ``buf[w0:w1]`` are the run's words, ``x0..x1`` its columns inside the band.
    """

    __slots__ = ("buf", "rows", "width")

    def __init__(self, rows: list, buf: array, width: int) -> None:
        self.rows = rows
        self.buf = buf
        self.width = width


def _finish(job):
    """Run a :meth:`TileBake._build` generator to its end and return its band."""
    while True:
        try:
            next(job)
        except StopIteration as done:
            return done.value


class TileBake:
    """The playfield tile plane at scale ``k``, built in bands and copied by camera window."""

    def __init__(self, level, k: int, cell_px: int) -> None:
        section = level.sections[level.playfield]
        self.k = k
        self.cell = cell_px * k  # physical pixels per cell side
        self.plane = section.plane
        self.tiles = section.tiles
        self.cells = level.cells
        self.palette = cached_head_palette565(level.palette_head, DEFAULT_PALETTE_SLOT)
        self.bands: OrderedDict[int, _Band] = OrderedDict()
        self.builds = 0  # bands completed so far
        self._rows_by_tile: dict[int, tuple | None] = {}
        self._job: tuple[int, object] | None = None  # the band being prefetched
        self._last_x: int | None = None  # the previous frame's window x, for the direction

    # -- building ----

    def _tile_rows(self, tile_word: int):
        """``tile_word``'s scaled stamp as per-row ``(dx, end, words)`` runs, or ``None`` if empty."""
        got = self._rows_by_tile.get(tile_word, 0)
        if got != 0:
            return got
        rows = None
        if 0 <= tile_word < len(self.tiles):
            stamp = tile_stamp(self.tiles[tile_word], self.cells, self.palette, "2x2")
            big = _scale_stamp(stamp, self.k)
            if big.runs:
                grouped: list[list] = [[] for _ in range(self.cell)]
                for dy, dx, end, words in big.runs:
                    if dy < self.cell:
                        grouped[dy].append((dx, end, words))
                rows = tuple(tuple(g) for g in grouped)
        self._rows_by_tile[tile_word] = rows
        return rows

    def _build(self, index: int):
        """Build band ``index``; a generator that yields after each cell row and returns the band."""
        plane, cell = self.plane, self.cell
        c0 = index * BAND_CELLS
        c1 = min(c0 + BAND_CELLS, plane.width_cells)
        map_cells = plane.cells
        rows: list = [()] * (plane.height_cells * cell)
        buf = array("H")
        for cy in range(plane.height_cells):
            here = []
            for cx in range(c0, c1):
                tile_rows = self._tile_rows(map_cells[cy * plane.width_cells + cx].tile_word)
                if tile_rows is not None:
                    here.append(((cx - c0) * cell, tile_rows))
            if here:
                for dy in range(cell):
                    runs = []
                    cur_a = cur_e = cur_off = -1
                    for x_off, tile_rows in here:
                        for dx, end, words in tile_rows[dy]:
                            a, e = x_off + dx, x_off + end
                            if a == cur_e:
                                cur_e = e
                            else:
                                if cur_a >= 0:
                                    runs.append((cur_a, cur_e, cur_off, len(buf)))
                                cur_a, cur_e, cur_off = a, e, len(buf)
                            buf.extend(words)
                    if cur_a >= 0:
                        runs.append((cur_a, cur_e, cur_off, len(buf)))
                        rows[cy * cell + dy] = tuple(runs)
            yield
        self.builds += 1
        return _Band(rows, buf, (c1 - c0) * cell)

    def _band(self, index: int) -> _Band:
        band = self.bands.get(index)
        if band is not None:
            self.bands.move_to_end(index)
            return band
        if self._job is not None and self._job[0] == index:
            job = self._job[1]
            self._job = None
        else:
            job = self._build(index)
        band = self.bands[index] = _finish(job)
        return band

    def prepare(self, cam_x: int, vw: int) -> None:
        """Build the bands the window ``[cam_x, cam_x + vw)`` (logical px) needs (load time)."""
        for index in self._visible(cam_x * self.k, vw * self.k):
            self._band(index)

    def _visible(self, wx0: int, pw: int) -> range:
        band_w = BAND_CELLS * self.cell
        last = (self.plane.width_cells * self.cell - 1) // band_w
        lo = max(0, wx0 // band_w)
        hi = min(last, (wx0 + pw - 1) // band_w)
        return range(lo, hi + 1)

    def _prefetch(self, visible: range, wx0: int) -> None:
        """Advance the build of the band next to the window, :data:`PREFETCH_ROWS` cell rows.

        The band beyond the edge the camera is moving towards (right when it stands still) is
        built a few cell rows per frame, so it is ready before it is seen and no frame pays a
        whole band.  The result never depends on this: a band that is needed first is built
        at once (:meth:`_band`).
        """
        if self._job is None:
            last = (self.plane.width_cells - 1) // BAND_CELLS
            left = self._last_x is not None and wx0 < self._last_x
            for index in (visible.start - 1, visible.stop) if left else (visible.stop, visible.start - 1):
                if 0 <= index <= last and index not in self.bands:
                    self._job = (index, self._build(index))
                    break
        if self._job is not None:
            index, job = self._job
            for _ in range(PREFETCH_ROWS):
                try:
                    next(job)
                except StopIteration as done:
                    self.bands[index] = done.value
                    self._job = None
                    break
        self._last_x = wx0

    # -- drawing ----

    def draw(self, fb, cam_x: int, cam_y: int) -> None:
        """Copy the tile plane's opaque pixels under the camera into ``fb`` (a k x buffer)."""
        k, cell, plane = self.k, self.cell, self.plane
        pw, ph = fb.pw, fb.ph
        wx0, wy0 = cam_x * k, cam_y * k
        if wx0 >= plane.width_cells * cell or wx0 + pw <= 0:
            return
        sy_lo = max(0, -wy0)
        sy_hi = min(ph, plane.height_cells * cell - wy0)
        if sy_lo >= sy_hi:
            return
        pix = fb.pixels
        band_w = BAND_CELLS * cell
        visible = self._visible(wx0, pw)
        for index in visible:
            band = self._band(index)
            bx = index * band_w - wx0  # screen x of the band's left edge
            lo = -bx if bx < 0 else 0  # band-local clip
            hi = band.width if bx + band.width <= pw else pw - bx
            buf = band.buf
            band_rows = band.rows[wy0 + sy_lo : wy0 + sy_hi]
            at = sy_lo * pw + bx
            if lo == 0 and hi == band.width:  # wholly inside the window: no clipping
                for runs in band_rows:
                    for a, e, w0, w1 in runs:
                        pix[at + a : at + e] = buf[w0:w1]
                    at += pw
                continue
            for runs in band_rows:
                for a, e, w0, w1 in runs:
                    if e <= lo:
                        continue
                    if a >= hi:
                        break
                    if a < lo:
                        w0 += lo - a
                        a = lo
                    if e > hi:
                        w1 -= e - hi
                        e = hi
                    pix[at + a : at + e] = buf[w0:w1]
                at += pw
        keep = len(visible) + SPARE_BANDS
        while len(self.bands) > keep:
            self.bands.popitem(last=False)
        self._prefetch(visible, wx0)


_BAKES: dict[tuple[int, int], tuple[weakref.ref, TileBake]] = {}


def tile_bake(level, k: int, cell_px: int) -> TileBake:
    """The level's :class:`TileBake` for scale ``k``, built on first use (keyed by identity)."""
    key = (id(level), k)
    hit = _BAKES.get(key)
    if hit is not None and hit[0]() is level:
        return hit[1]
    bake = TileBake(level, k, cell_px)
    _BAKES[key] = (weakref.ref(level, lambda _r, kk=key: _BAKES.pop(kk, None)), bake)
    return bake
