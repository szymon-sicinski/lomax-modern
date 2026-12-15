"""A rotated sprite blit: nearest neighbour, integer arithmetic, deterministic (S0-07).

Used by the two trees, whose draw is ``0x40C270(E, 1000, rot, 0)`` (docs/file-formats.md
§2.40.d-e).  What the original's blit does is not read (Q93 b), so every rotation rule
lives in the ONE constant block below.
"""

from __future__ import annotations

import math

#: Rotation block.  ``ROT_UNITS_PER_TURN`` [V §2.18 / §2.19: ``and ax, 0x3FF``]; the others
#: are [H] (Q93 b): the pivot is the placement point (the caller passes it), and a positive
#: argument turns the sprite counter-clockwise on screen (``ROT_SIGN`` = +1; -1 flips it).
ROT_UNITS_PER_TURN = 1024
ROT_SIGN = 1  # [H]
ROT_PIVOT = "placement point"  # [H]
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
