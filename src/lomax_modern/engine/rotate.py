"""A rotated sprite blit: nearest neighbour, integer arithmetic, deterministic (S0-07).

Used by the two trees, whose draw is ``0x40C270(E, 1000, rot, 0)`` (docs/file-formats.md
§2.40.d-e).  The original's blit is read in §2.63.r: unit, sign and pivot below are its own; its
integer corners and texel span are only in :mod:`turnsprite`.
"""

from __future__ import annotations

import math
import re
from array import array
from itertools import repeat

from ..renderer import Framebuffer, Palette565, ScaledFramebuffer, Stamp, StampCache

#: Rotation block.  ``ROT_UNITS_PER_TURN`` [V §2.18 / §2.19: ``and ax, 0x3FF``]; the others
#: are [V §2.63.r]: the pivot is the placement point (the caller passes it), and a positive
#: argument turns the sprite counter-clockwise on screen (``ROT_SIGN`` = +1; -1 flips it).
ROT_UNITS_PER_TURN = 1024
ROT_SIGN = 1  # [V]
ROT_PIVOT = "placement point"  # [V]
_FIX = 16  # sin / cos fixed point: 1.0 == 65536

#: ``round(sin(2 pi k / 1024) * 65536)``; quarter-turn multiples are exact.
_SIN = tuple(
    round(math.sin(2 * math.pi * k / ROT_UNITS_PER_TURN) * (1 << _FIX))
    for k in range(ROT_UNITS_PER_TURN)
)


def sin_cos(angle: int) -> tuple[int, int]:
    """``(sin, cos)`` of ``angle`` (1/1024 turn, any integer) in 16.16 fixed point."""
    k = (ROT_SIGN * angle) % ROT_UNITS_PER_TURN
    return _SIN[k], _SIN[(k + ROT_UNITS_PER_TURN // 4) % ROT_UNITS_PER_TURN]


def rotated_box(
    x: int, y: int, width: int, height: int, angle: int, pivot: tuple[int, int]
) -> tuple[int, int, int, int]:
    """Bounding box ``(x0, y0, x1, y1)`` (``x1``, ``y1`` exclusive) of the ``width x height``
    sprite whose top-left is ``(x, y)`` turned about ``pivot``."""
    s, c = sin_cos(angle)
    px, py = pivot
    xs, ys = [], []
    for cx in (x - px, x + width - px):
        for cy in (y - py, y + height - py):
            xs.append(cx * c + cy * s)  # counter-clockwise on screen, y down
            ys.append(-cx * s + cy * c)
    return (
        px + (min(xs) >> _FIX),
        py + (min(ys) >> _FIX),
        px - (-max(xs) >> _FIX),  # ceil
        py - (-max(ys) >> _FIX),
    )


def blit_rotated(
    pix,
    vw: int,
    vh: int,
    words,
    indices,
    width: int,
    height: int,
    x: int,
    y: int,
    angle: int,
    pivot: tuple[int, int],
) -> None:
    """Draw the sprite (top-left ``(x, y)`` and ``pivot`` in framebuffer pixels) turned by
    ``angle``; ``words`` maps a palette index to its pixel word, index 0 is transparent.

    Each destination pixel centre is mapped back into the source (nearest neighbour), so
    ``angle == 0`` reproduces the unrotated blit exactly.
    """
    s, c = sin_cos(angle)
    px, py = pivot
    x0, y0, x1, y1 = rotated_box(x, y, width, height, angle, pivot)
    left, top = x - px, y - py
    shift = _FIX + 1  # doubled coordinates: pixel centres at 2 * X + 1
    for dy in range(max(y0, 0), min(y1, vh)):
        ry = 2 * (dy - py) + 1
        for dx in range(max(x0, 0), min(x1, vw)):
            rx = 2 * (dx - px) + 1
            col = ((rx * c - ry * s) >> shift) - left
            if not 0 <= col < width:
                continue
            row = ((rx * s + ry * c) >> shift) - top
            if not 0 <= row < height:
                continue
            index = indices[row * width + col]
            if index:
                pix[dy * vw + dx] = words[index]


# -- rotated stamps -------------------------------------------------------------------------------

#: Turned sprites: room for the 3 rocks of ``Boulders`` at all their 1024 angles and for the swings
#: and trees beside them (at most 446 in a walk through 1.0, 2.x or 4.0); and the k x
#: copies of the last ones.
ROTATED = StampCache(4 * ROT_UNITS_PER_TURN)
ROTATED_BLOCKS = StampCache(256)


_OPAQUE = re.compile(rb"[^\0]+")


def _inside(first: int, slope: int, low: int, high: int, n: int) -> tuple[int, int]:
    """The ``i`` in ``0 ... n - 1`` with ``low <= first + slope * i < high``, as ``(start, stop)``."""
    if slope == 0:
        return (0, n) if low <= first < high else (0, 0)
    if slope > 0:
        a, b = -((first - low) // slope), -((first - high) // slope)
    else:
        a, b = (first - high) // -slope + 1, (first - low) // -slope + 1
    return max(a, 0), min(b, n)


def _turned(
    indices, width: int, height: int, dx: int, dy: int, angle: int, words
) -> tuple[Stamp, int, int]:
    """:func:`blit_rotated`'s pixels for a sprite at ``(dx, dy)`` from its pivot, as a stamp and the
    stamp's own place from the pivot."""
    s, c = sin_cos(angle)
    x0, y0, x1, y1 = rotated_box(dx, dy, width, height, angle, (0, 0))
    shift = _FIX + 1
    n = x1 - x0
    rx = 2 * x0 + 1
    runs = []
    origin = dy * width + dx
    cc, ss = 2 * c, 2 * s
    for y in range(y0, y1):
        ry = 2 * y + 1
        u, v = rx * c - ry * s, rx * s + ry * c  # of the row's first pixel; 2 c and 2 s per pixel
        a, b = _inside(u, cc, dx << shift, (dx + width) << shift, n)
        a2, b2 = _inside(v, ss, dy << shift, (dy + height) << shift, n)
        a, b = max(a, a2), min(b, b2)
        if a >= b:
            continue
        count = b - a
        u, v = u + a * cc, v + a * ss
        us = range(u, u + cc * count, cc) if cc else repeat(u, count)
        vs = range(v, v + ss * count, ss) if ss else repeat(v, count)
        row = bytes(
            [indices[(q >> shift) * width + (p >> shift) - origin] for p, q in zip(us, vs)]
        )
        for part in _OPAQUE.finditer(row):  # index 0 is transparent
            at, end = part.span()
            runs.append((y - y0, a + at, a + end, array("H", [words[i] for i in part[0]])))
    return Stamp(n, y1 - y0, tuple(runs)), x0, y0


_SAME_INDEX = tuple(range(256))


def rotated_indices(
    indices, width: int, height: int, dx: int, dy: int, angle: int
) -> tuple[bytes, int, int, int, int]:
    """:func:`_turned` as indexed art, ``(indices, width, height, dx, dy)`` from the pivot, for
    the blits that need palette indices (the translucent path)."""
    stamp, x0, y0 = _turned(indices, width, height, dx, dy, angle, _SAME_INDEX)
    out = bytearray(stamp.width * stamp.height)
    for row, a, end, run in stamp.runs:
        out[row * stamp.width + a : row * stamp.width + end] = bytes(run.tolist())
    return bytes(out), stamp.width, stamp.height, x0, y0


def _blocks(stamp: Stamp, k: int) -> Stamp:
    """Every pixel of ``stamp`` as a ``k`` x ``k`` block (no smoothing)."""
    runs = []
    for dy, dx, end, words in stamp.runs:
        wide = array("H", bytes(2 * k * len(words)))
        for j in range(k):
            wide[j::k] = words
        runs += [(dy * k + j, dx * k, end * k, wide) for j in range(k)]
    return Stamp(stamp.width * k, stamp.height * k, tuple(runs))


def turned(
    palette: Palette565, indices, width: int, height: int, dx: int, dy: int, angle: int
) -> tuple[Stamp, int, int]:
    """:func:`_turned`, kept when the art and the palette cannot change."""
    angle %= ROT_UNITS_PER_TURN
    size = width, height, dx, dy
    if not isinstance(palette, Palette565) or not isinstance(indices, (bytes, tuple)):
        words = [palette.word(i) for i in range(256)]
        return _turned(indices, *size, angle, words)
    words = palette.words
    key = (id(indices), *size, angle, words)
    return ROTATED.get(key, (indices,), lambda: _turned(indices, *size, angle, words))


def draw_rotated(
    fb: Framebuffer,
    palette: Palette565,
    indices,
    width: int,
    height: int,
    pivot: tuple[int, int],
    dx: int,
    dy: int,
    angle: int,
) -> None:
    """Draw a sprite whose top-left is ``(dx, dy)`` from ``pivot`` turned by ``angle`` about it.

    The picture is :func:`blit_rotated`'s, each pixel put with ``fb.set``: turned at logical
    resolution, then a block of the framebuffer's scale.  The turned sprite is kept, and a frame
    copies its runs.
    """
    # no pixel is farther from the pivot than the farthest corner (one more for the rounding)
    reach = math.isqrt(max(-dx, dx + width) ** 2 + max(-dy, dy + height) ** 2) + 2
    if not (-reach < pivot[0] < fb.width + reach and -reach < pivot[1] < fb.height + reach):
        return
    stamp, x0, y0 = turned(palette, indices, width, height, dx, dy, angle)
    x, y = pivot[0] + x0, pivot[1] + y0
    draw_pixels = getattr(fb, "draw_pixels", None)
    if draw_pixels is not None:  # a zoomed view places each pixel itself
        draw_pixels(stamp, x, y)
    elif isinstance(fb, ScaledFramebuffer):
        k = fb.scale
        big = ROTATED_BLOCKS.get((id(stamp), k), (stamp,), lambda: _blocks(stamp, k))
        fb.draw_physical(big, x * k, y * k)
    else:
        fb._draw_stamp(stamp, x, y)
