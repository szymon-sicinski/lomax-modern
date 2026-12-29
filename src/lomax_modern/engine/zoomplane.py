"""Zoomed planes: how ``VILLAGE``'s sections (2.0, 2.1, 4.0) show several playfields in depth.

The original gives every plane of a "zoom" section (section byte ``+0x0B`` != 0, §2.69) a distance.
The ``n``-th zoom plane in load order stands at ``1000 + 335 n`` (``+0x40``) with the depth word
``180 n`` (``+0x36``); one global word ``W`` (``0x52C5C4``) moves the viewer.  From them come

* the plane's scale, ``1,000,000 / (1000 + 335 n + W)`` per mille (:func:`zoom_word`);
* its place on the screen, scaled about the middle in x and the upper third in y
  (:func:`plane_offsets`);
* its bucket in the draw order (:func:`plane_depth`); a plane is drawn only for 77 ... 176.

With ``W = -335 n`` plane ``n`` is shown 1 : 1, plane ``n + 1`` at 75 % behind it, and plane
``n - 1`` is out of range (it would be in front of the viewer).  A ``Bridge`` crossing slides ``W``
by 335, so the far plane grows to full size while the near one passes the viewer.

Pure integer geometry plus one draw adapter (:class:`ZoomFramebuffer`): the ordinary plane-space
draw functions draw into it unchanged and it scales every stamp.  Tags: [V] an instruction, [M] the
original's code run under an emulator (§2.69), [H] a guess.
"""

from __future__ import annotations

from array import array
from operator import itemgetter

from ..art import DEFAULT_PALETTE_SLOT
from ..renderer import (
    TRANSPARENT_INDEX,
    Framebuffer,
    Stamp,
    StampCache,
    _sprite_stamp,
    cached_head_palette565,
    tile_stamp,
)
from .backdrop_geom import trunc_div

ZOOM_1 = 1000  # per mille: 1 : 1
PLANE_STEP = 335  # [V] 0x40ED33: +0x40 of successive zoom planes; also the slide of W
DEPTH_STEP = 180  # [V] 0x40ED3C: +0x36 of successive zoom planes
DEPTH_BASE = 144  # [V] 0x416912
DEPTH_MIN, DEPTH_MAX = 77, 176  # [V] 0x40F4F5 (tiles, closed), 0x40F37E (sprites, open)
MAX_DRAWN = 2  # [V] 0x40F476: a third plane inside the range is pushed out of it
CAM_MIN_Y = 32  # [V] 0x412293: the camera floor of a zoom plane (16 elsewhere)
VIEW_H = 240
TILE_PX = 16


def plane_distance(n: int) -> int:
    """``+0x40`` of the ``n``-th zoom plane."""
    return ZOOM_1 + PLANE_STEP * n


def rest_offset(n: int) -> int:
    """``W`` that shows zoom plane ``n`` 1 : 1 (level start, ``Revive``: ``0x42A9AD``, ``0x427869``)."""
    return ZOOM_1 - plane_distance(n)


def zoom_word(distance: int) -> int:
    """A plane's scale in per mille from ``+0x40 + W`` (``0x42B857``-``0x42B897``, ``0x4122C9``)."""
    if distance <= 400:
        return 2500
    zoom = trunc_div(1_000_000, distance)
    if 748 <= zoom <= 752:
        return 750
    if 998 <= zoom <= 1002:
        return ZOOM_1
    return zoom


def plane_depth(depth_word: int, w: int) -> int:
    """The draw bucket of a depth word (``0x4168E0``)."""
    slide = trunc_div(-w * DEPTH_STEP, PLANE_STEP)
    return trunc_div((slide - depth_word) * 100, 360) + DEPTH_BASE


def plane_offsets(zoom: int, cam_x: int, cam_y: int, view_w: int = 320) -> tuple[int, int]:
    """``+0xC`` / ``+0xE``: a point ``p`` of the plane is on the screen at ``p * zoom / 1000 - offset``.

    The centre of the scale is the middle of the view in x and a third down in y.  ``view_w`` other
    than 320 is the engine's wide view: the same formula with its width [H].
    """
    x = trunc_div(trunc_div(zoom * view_w, 1000) - view_w, 2) + trunc_div(cam_x * zoom, 1000)
    y = trunc_div(trunc_div(VIEW_H * zoom, 1000) - VIEW_H, 3) + trunc_div(cam_y * zoom, 1000)
    return x, y


def visible_planes(count: int, w: int) -> list[tuple[int, int, int]]:
    """``(n, depth, zoom)`` of the drawn zoom planes among ``count``, back to front (``0x40F420``)."""
    out: list[tuple[int, int, int]] = []
    for n in range(count):
        depth = plane_depth(DEPTH_STEP * n, w)
        if DEPTH_MIN <= depth <= DEPTH_MAX and len(out) < MAX_DRAWN:
            out.append((n, depth, zoom_word(plane_distance(n) + w)))
    out.sort(key=lambda item: item[1])
    return out


def hero_crossing_view(counter: int, n: int, w: int) -> tuple[int, int]:
    """``(zoom, bucket)`` of the hero while he crosses from zoom plane ``n`` (``0x40C365``-``0x40C4BA``).

    He is at his own distance between the two planes: ``1,000,000 / counter`` runs from 1000 (in
    plane ``n``) to 1333 (in plane ``n + 1``).
    """
    distance = plane_distance(n) + trunc_div(1_000_000, counter) + w - ZOOM_1
    depth_word = trunc_div((ZOOM_1 - counter) * 8, 10) + DEPTH_STEP * n - 50
    return trunc_div(1_000_000, distance), plane_depth(depth_word, w)


# -- the draw adapter -----------------------------------------------------------------------------


def _stretch(stamp: Stamp, width: int, height: int) -> Stamp:
    """``stamp`` resized to ``width`` x ``height``, nearest neighbour: output pixel ``x`` reads source
    column ``x * stamp.width // width``.  Works on whole runs; repeated rows share their words."""
    by_row: dict[int, list] = {}
    for dy, dx, end, words in stamp.runs:
        first = -(-dx * width // stamp.width)  # the first and the past-the-last output column
        last = -(-end * width // stamp.width)
        if first < last:
            picks = [x * stamp.width // width - dx for x in range(first, last)]
            got = itemgetter(*picks)(words) if len(picks) > 1 else (words[picks[0]],)
            if isinstance(words, array):
                got = array("H", got)
            by_row.setdefault(dy, []).append((first, last, got))
    runs = [
        (y, first, last, words)
        for y in range(height)
        for first, last, words in by_row.get(y * stamp.height // height, ())
    ]
    return Stamp(width, height, tuple(runs))


#: Stretched sprites.  A cache of their own: a crossing makes new sizes on every tick, which must
#: not push the stamps of the ordinary draw out of ``STAMPS``.
STRETCHED = StampCache(1024)


def stretched(stamp: Stamp, width: int, height: int) -> Stamp:
    """:func:`_stretch`, cached."""
    if (width, height) == (stamp.width, stamp.height):
        return stamp
    return STRETCHED.get(
        ("zoom", id(stamp), width, height), (stamp,), lambda: _stretch(stamp, width, height)
    )


def _blit_physical(
    target: Framebuffer, stamp: Stamp, px: int, py: int, w: int, h: int
) -> None:
    """Draw ``stamp`` over the physical rectangle ``(px, py, w, h)`` of ``target``, clipped."""
    k = target.scale
    pw, ph = target.width * k, target.height * k
    if px >= pw or py >= ph or px + w <= 0 or py + h <= 0:
        return
    pixels = target.pixels
    flat = isinstance(pixels, array)  # its stamps are arrays at the physical size
    if flat:
        stamp = target._scaled_stamp(stamp)
    for dy, dx, end, words in stretched(stamp, w, h).runs:
        y = py + dy
        if not 0 <= y < ph:
            continue
        a, b = px + dx, px + end
        lo, hi = max(a, 0), min(b, pw)
        if lo < hi:
            run = words if lo == a and hi == b else words[lo - a : hi - a]
            if flat and not isinstance(run, array):
                run = array("H", run)
            pixels[y * pw + lo : y * pw + hi] = run


class ZoomFramebuffer(Framebuffer):
    """A plane-space view of a framebuffer: what is drawn at 1 : 1 lands scaled by ``zoom``.

    The caller draws as if the camera were at ``(cam_x, cam_y)`` over a view of ``width`` x
    ``height`` plane pixels, which covers the whole screen at this zoom.  ``dy`` moves everything
    in plane pixels (the hero's rise on a ``Bridge``, ``0x4777C4``).

    ``scale`` is 2 so that the draw functions take their "no direct pixel access" path; the size
    of the real framebuffer's pixels is ``target.scale``.
    """

    scale = 2
    pixels = None  # a zoomed view has no pixels of its own

    def __init__(
        self, target: Framebuffer, zoom: int, offset: tuple[int, int], dy: int = 0
    ) -> None:
        self.target = target
        self.zoom = zoom
        self.offset = offset
        self.dy = dy
        self.cam_x = offset[0] * 1000 // zoom - 1
        self.cam_y = offset[1] * 1000 // zoom - 1 - dy
        self.width = target.width * 1000 // zoom + 4
        self.height = target.height * 1000 // zoom + 4 + abs(dy)

    def _sx(self, x: int) -> int:
        """Physical screen x of view column ``x``."""
        k = self.target.scale
        return trunc_div((x + self.cam_x) * k * self.zoom, 1000) - self.offset[0] * k

    def _sy(self, y: int) -> int:
        k = self.target.scale
        return trunc_div((y + self.cam_y + self.dy) * k * self.zoom, 1000) - self.offset[1] * k

    def _draw_stamp(self, stamp: Stamp, x0: int, y0: int) -> None:
        if x0 >= self.width or y0 >= self.height:
            return
        px, py = self._sx(x0), self._sy(y0)
        w, h = self._sx(x0 + stamp.width) - px, self._sy(y0 + stamp.height) - py
        if w > 0 and h > 0:
            _blit_physical(self.target, stamp, px, py, w, h)

    def blit_sprite_alpha(
        self,
        indices,
        width,
        height,
        palette,
        x0,
        y0,
        alpha,
        *,
        transparent_index=TRANSPARENT_INDEX,
    ) -> None:
        """Drawn opaque [H]: no blended sprite was met in a zoom section of the modelled levels."""
        self._draw_stamp(_sprite_stamp(indices, width, height, palette, transparent_index), x0, y0)

    def fill_rect(self, x0: int, y0: int, w: int, h: int, value: int) -> None:
        k = self.target.scale
        a, b = self._sx(x0) // k, self._sx(x0 + w) // k
        c, d = self._sy(y0) // k, self._sy(y0 + h) // k
        self.target.fill_rect(a, c, b - a, d - c, value)

    def set(self, x: int, y: int, value: int) -> None:
        self.fill_rect(x, y, 1, 1, value)

    def _edges(self, first: int, count: int, offset: int) -> list[int]:
        """The target's logical pixel at which each of ``count`` plane pixels from ``first`` begins,
        and the end of the last one (``_sx(x) // k`` / ``_sy(y) // k``)."""
        k = self.target.scale
        step, back = k * self.zoom, offset * k
        return [
            ((p // 1000 if p >= 0 else -(-p // 1000)) - back) // k
            for p in range(first * step, (first + count) * step + 1, step)
        ]

    def draw_pixels(self, stamp: Stamp, x0: int, y0: int) -> None:
        """The stamp's pixels as :meth:`set` would put them one by one: each becomes the logical
        pixels of the target it covers (none, one or two), a row at a time."""
        target = self.target
        width, height = target.width, target.height
        edges = self._edges(x0 + self.cam_x, stamp.width, self.offset[0])
        lines = self._edges(y0 + self.cam_y + self.dy, stamp.height, self.offset[1])
        left = edges[0]
        if left >= width or edges[-1] <= 0 or lines[0] >= height or lines[-1] <= 0:
            return
        source = [i for i in range(stamp.width) for _ in range(edges[i + 1] - edges[i])]
        pixels = target.pixels if target.scale == 1 else None
        for dy, dx, end, words in stamp.runs:
            top, bottom = lines[dy], lines[dy + 1]
            if top == bottom or bottom <= 0 or top >= height:
                continue
            a, b = edges[dx], edges[end]
            if a < 0:  # noqa: PLR1730 (hot loop)
                a = 0
            if b > width:  # noqa: PLR1730
                b = width
            if a < b:
                row = array("H", [words[i - dx] for i in source[a - left : b - left]])
                for y in range(max(top, 0), min(bottom, height)):
                    if pixels is not None:
                        pixels[y * width + a : y * width + b] = row
                    else:
                        target.write_row(y, a, row)

    def pixel(self, x: int, y: int) -> int:
        k = self.target.scale
        sx = min(max(self._sx(x) // k, 0), self.target.width - 1)
        sy = min(max(self._sy(y) // k, 0), self.target.height - 1)
        return self.target.pixel(sx, sy)

    def row_words(self, y: int, x: int, n: int) -> list[int]:
        return [self.pixel(x + i, y) for i in range(n)]

    def write_row(self, y: int, x: int, words) -> None:
        for i, word in enumerate(words):
            self.set(x + i, y, word)


def draw_zoom_tiles(fb: Framebuffer, level, plane_number: int, zoom: int, offset, slot_of=None):
    """One plane's tiles at ``zoom`` (``0x40CE80``); returns the number of tiles drawn.

    The original places whole tiles: column ``c`` starts at ``c * 16 * zoom / 1000`` (truncated), so
    the tile widths alternate and the picture has no seams, and the plane wraps on both axes.
    ``slot_of(record)`` picks a tile's palette slot (default: the tile slot).
    """
    section = level.sections[plane_number]
    plane, tiles, cells = section.plane, section.tiles, level.cells
    k = fb.scale
    step = TILE_PX * zoom * k  # thousandths of a physical pixel per tile
    ox, oy = offset[0] * k, offset[1] * k
    pw, ph = fb.width * k, fb.height * k
    columns = []
    c = ox * 1000 // step
    while (x := c * step // 1000 - ox) < pw:
        columns.append((c % plane.width_cells, x, (c + 1) * step // 1000 - ox - x))
        c += 1
    drawn = 0
    r = oy * 1000 // step
    while (y := r * step // 1000 - oy) < ph:
        h = (r + 1) * step // 1000 - oy - y
        row = r % plane.height_cells
        for col, x, w in columns:
            word = plane.at(col, row).tile_word
            if not 0 < word < len(tiles):  # [V] 0x40D178: word 0 draws nothing
                continue
            slot = DEFAULT_PALETTE_SLOT if slot_of is None else slot_of(tiles[word])
            palette = cached_head_palette565(level.palette_head, slot)
            stamp = tile_stamp(tiles[word], cells, palette, "2x2")
            if stamp.runs:
                _blit_physical(fb, stamp, x, y, w, h)
                drawn += 1
        r += 1
    return drawn
