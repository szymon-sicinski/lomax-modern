"""A sprite layer scaled and turned about its entity's origin, as ``0x40C270(E, size, angle, 0)`` draws
it (docs/file-formats.md §2.63.r).  Users: the ``Airship``'s balloon and its bombs.

The corners are the original's integers [V]: each edge offset is scaled first (``idiv 1000``), then
turned with the EXE's own sine table; a positive angle is counter-clockwise on screen.  Between the
corners the texel is the nearest one [V], ``0 ... W - 1`` stretched over the turned width [V].

At ``--sprite-scale`` k the art is smoothed once (EPX) and sampled at the k x resolution, so the
edges are as fine as those of the unturned sprites.  A slightly tilted sprite is put together from
row slices, any other pixel by pixel; the results are kept (:data:`TILTED`, :data:`SPUN`).
"""

from __future__ import annotations

import math
import re
import sys
from array import array

from ..renderer import ScaledFramebuffer, Stamp, StampCache, derived
from ..upscale import epx_flat
from .boom import trunc_div
from .rotate import _inside

#: The balloon: 30 angles at each of its few hover sizes, for the body and one hole.
TILTED = StampCache(128)
#: The bombs: the 150 sizes of a flight (the same for every bomb) and the ones of a struck bomb.
SPUN = StampCache(320)

_FIX = 20  # fixed point of the texel coordinates
_SUB = 4  # texel columns are prepared at 1/4 of a logical pixel
_OPAQUE = re.compile(rb"[^\0]+")
_SINE = tuple(round(math.sin(i * math.tau / 1024) * 16384) for i in range(1024))


def turn(x: int, y: int, angle: int, sine=None) -> tuple[int, int]:
    """``(x cos + y sin, y cos - x sin)`` for 1/1024 turns, each product truncated (``0x40CA8D``).
    ``sine`` is the EXE's table (``Level.wheel_sine``); without it a computed one is used."""
    sine = sine or _SINE
    sin, cos = sine[angle & 1023], sine[(angle + 256) & 1023]
    return (
        trunc_div(x * cos, 16384) + trunc_div(y * sin, 16384),
        trunc_div(y * cos, 16384) - trunc_div(x * sin, 16384),
    )


def corners(layer, size: int, angle: int, sine=None) -> tuple[tuple[int, int], ...]:
    """The four corners from the origin: top left, top right, bottom right, bottom left."""
    x0, y0 = trunc_div(layer.dx * size, 1000), trunc_div(layer.dy * size, 1000)
    x1 = trunc_div((layer.dx + layer.width) * size, 1000)
    y1 = trunc_div((layer.dy + layer.height) * size, 1000)
    box = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if angle & 1023 == 0:
        return box
    return tuple(turn(x, y, angle, sine) for x, y in box)


def _columns(tex: bytes, width: int, height: int, step: int, count: int, first: int) -> bytes:
    """``tex`` with every row resampled to ``count`` texels, ``step`` apart from ``first`` (fixed
    point; ``step`` is rounded down, so ``count`` units are added)."""
    first += count
    out = bytearray(count * height)
    for c in range(count):
        out[c::count] = tex[min(width - 1, (c * step + first) >> _FIX) :: width]
    return bytes(out)


def _stamp(tex, width: int, height: int, quad, k: int, turned: bool, words, clip) -> tuple:
    """``(stamp, x, y)``: the texture on the parallelogram ``quad`` (logical, from the origin) at ``k``
    x resolution; ``x``, ``y`` is the stamp's physical place from the origin.  ``clip`` limits it to a
    physical box."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = ((x * k, y * k) for x, y in quad)
    e1x, e1y, e2x, e2y = bx - ax, by - ay, dx - ax, dy - ay
    det = e1x * e2y - e2x * e1y
    left, top = min(ax, bx, cx, dx), min(ay, by, cy, dy)
    right, bottom = max(ax, bx, cx, dx), max(ay, by, cy, dy)
    if clip is not None:
        left, top = max(left, clip[0]), max(top, clip[1])
        right, bottom = min(right, clip[2]), min(bottom, clip[3])
    n = right - left
    if det <= 0 or n <= 0 or bottom <= top:
        return Stamp(0, 0, ()), 0, 0
    # [V] 0x408FF7: a turned quad spans texels 0 ... W - 1, an upright blit all W
    um, vm = ((width - k, height - k) if turned else (width, height))
    um, vm = um << _FIX, vm << _FIX
    centre = int(turned)  # texel of the pixel's centre; an upright blit counts from its corner [H]
    ux, vx = e2y * um // det, -e1y * vm // det
    low = bytes(w & 255 for w in words)
    high = bytes(w >> 8 for w in words)
    if sys.byteorder == "big":
        low, high = high, low
    flat = ux > 0 and abs(vx) * 6 < ux
    if flat:
        sub = max(1, _SUB // k)
        step = max(1, ux // sub)
        count = um // step + sub + 1
        cols = _columns(tex, width, height, step, count, centre * step // 2)
    spare = n if vx else 0
    runs = []
    for y in range(top, bottom):
        rx, ry = 2 * (left - ax) + centre, 2 * (y - ay) + centre  # doubled
        across, down = rx * e2y - ry * e2x, ry * e1x - rx * e1y  # of 2 det
        a, b = _inside(across, 2 * e2y, 0, 2 * det, n)
        a2, b2 = _inside(down, -2 * e1y, 0, 2 * det, n)
        a, b = max(a, a2), min(b, b2)
        if a >= b:
            continue
        u, v = across * um // (2 * det), down * vm // (2 * det)
        u, v, m = u + a * ux + n, v + a * vx + spare, b - a  # + n: the steps are rounded down
        if flat:
            at = u // step
            parts = []
            while m > 0:
                line = v >> _FIX
                if vx > 0:
                    length = min(m, -((v - ((line + 1) << _FIX)) // vx))
                elif vx < 0:
                    length = min(m, (v - (line << _FIX)) // -vx + 1)
                else:
                    length = m
                o = line * count + at
                parts.append(cols[o : o + length * sub : sub])
                at += length * sub
                v += length * vx
                m -= length
            row = b"".join(parts)
        else:
            us = range(u, u + ux * m, ux) if ux else (u,) * m
            vs = range(v, v + vx * m, vx) if vx else (v,) * m
            row = bytes([tex[(q >> _FIX) * width + (p >> _FIX)] for p, q in zip(us, vs)])
        pixels = bytearray(2 * len(row))
        pixels[0::2], pixels[1::2] = row.translate(low), row.translate(high)
        line_words = array("H", bytes(pixels))
        if k == 1:  # the 1 x frame is a list: a tuple is copied into it faster
            line_words = tuple(line_words)
        for part in _OPAQUE.finditer(row):  # index 0 is transparent
            s, e = part.span()
            runs.append((y - top, a + s, a + e, line_words[s:e]))
    return Stamp(n, bottom - top, tuple(runs)), left, top


def draw_turned(
    fb, palette, layer, x: int, y: int, size: int, angle: int, sine=None, *, cache=SPUN, crop=False
) -> None:
    """Draw ``layer`` (indices, width, height, dx, dy) at ``size`` per mille turned by ``angle`` about
    the framebuffer point ``(x, y)``.  ``crop``: a sprite with a quarter or more off the frame is built
    only where it shows (for a large one that is never the same twice while it comes in)."""
    k = fb.scale
    angle &= 1023
    quad = corners(layer, size, angle, sine)
    xs, ys = [x + p[0] for p in quad], [y + p[1] for p in quad]
    if min(xs) >= fb.width or max(xs) <= 0 or min(ys) >= fb.height or max(ys) <= 0:
        return
    clip = None
    if crop:
        shown = min(max(xs), fb.width) - max(min(xs), 0), min(max(ys), fb.height) - max(min(ys), 0)
        if 4 * shown[0] * shown[1] <= 3 * (max(xs) - min(xs)) * (max(ys) - min(ys)):
            clip = (-x * k, -y * k, (fb.width - x) * k, (fb.height - y) * k)
    art, words = layer.indices, palette.words

    def texture() -> tuple:
        if k == 1:
            return bytes(art), layer.width, layer.height
        flat, w, h = epx_flat(art, layer.width, layer.height, 0, 1 if k == 2 else 2)
        return bytes(flat), w, h

    def build() -> tuple:
        tex, w, h = derived(art, ("texture", k, layer.width, layer.height), texture)
        return _stamp(tex, w, h, quad, k, angle != 0, words, clip)

    key = (id(art), quad, k, angle != 0, words, clip)
    stamp, sx, sy = cache.get(key, (art,), build)
    if isinstance(fb, ScaledFramebuffer):
        fb.draw_physical(stamp, x * k + sx, y * k + sy)
    else:
        fb._draw_stamp(stamp, x + sx, y + sy)
