"""EPX 2x pixel-art upscaling (UPS-2), pure functions over grids of hashable values.

Written from the public description of EPX (Eric Johnston, LucasArts, 1992): each pixel P
becomes a 2 x 2 block; with the four neighbours A (up), B (right), C (left), D (down) the
corners start as P and

* top-left     = A  if C == A and C != D and A != B
* top-right    = B  if A == B and A != C and B != D
* bottom-left  = C  if D == C and D != B and C != A
* bottom-right = D  if B == D and B != A and D != C

Additional rules for sprites with transparency: a ``clear`` pixel stays ``clear`` in all four
outputs, and a corner never takes the ``clear`` value (so no halo and no erosion).  Neighbours
outside the grid are the centre pixel itself (the edge clamps), or wrap round on an axis
whose ``wrap_*`` flag is set (periodic backdrops).  The output holds only input values.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence


def epx2(
    grid: Sequence[Sequence[Hashable]],
    w: int,
    h: int,
    clear: Hashable,
    *,
    wrap_x: bool = False,
    wrap_y: bool = False,
) -> list[list]:
    """``grid`` (``h`` rows of ``w`` values) scaled to ``2h`` rows of ``2w`` by EPX."""
    out: list[list] = []
    if w <= 0 or h <= 0:
        return [[] for _ in range(2 * h if h > 0 else 0)]
    last_x = w - 1
    for y in range(h):
        row = grid[y]
        up = grid[y - 1] if y > 0 else (grid[h - 1] if wrap_y else row)
        down = grid[y + 1] if y < h - 1 else (grid[0] if wrap_y else row)
        if up == row and down == row:
            # Every vertical neighbour equals the centre: no rule can fire.
            dbl = [v for p in row for v in (p, p)]
            out.append(dbl)
            out.append(dbl[:])
            continue
        top = [None] * (2 * w)
        bot = [None] * (2 * w)
        for x in range(w):
            p = row[x]
            x2 = 2 * x
            t1 = t2 = b1 = b2 = p
            if p != clear:
                a = up[x]
                d = down[x]
                c = row[x - 1] if x > 0 else (row[last_x] if wrap_x else p)
                b = row[x + 1] if x < last_x else (row[0] if wrap_x else p)
                if c == a and c != d and a != b and a != clear:
                    t1 = a
                if a == b and a != c and b != d and b != clear:
                    t2 = b
                if d == c and d != b and c != a and c != clear:
                    b1 = c
                if b == d and b != a and d != c and d != clear:
                    b2 = d
            top[x2] = t1
            top[x2 + 1] = t2
            bot[x2] = b1
            bot[x2 + 1] = b2
        out.append(top)
        out.append(bot)
    return out


def epx2_flat(
    values: Sequence[Hashable],
    width: int,
    height: int,
    clear: Hashable = 0,
    *,
    wrap_x: bool = False,
    wrap_y: bool = False,
) -> tuple[list, int, int]:
    """:func:`epx2` over a flat row-major list; returns ``(values2, 2 * width, 2 * height)``."""
    grid = [values[y * width : (y + 1) * width] for y in range(height)]
    rows = epx2(grid, width, height, clear, wrap_x=wrap_x, wrap_y=wrap_y)
    flat: list = []
    for row in rows:
        flat.extend(row)
    return flat, 2 * width, 2 * height


def epx_passes(
    grid: Sequence[Sequence[Hashable]],
    w: int,
    h: int,
    clear: Hashable,
    passes: int,
    *,
    wrap_x: bool = False,
    wrap_y: bool = False,
) -> list[list]:
    """:func:`epx2` applied ``passes`` times, each on the previous output (``passes >= 1``)."""
    out = epx2(grid, w, h, clear, wrap_x=wrap_x, wrap_y=wrap_y)
    for _ in range(passes - 1):
        w, h = 2 * w, 2 * h
        out = epx2(out, w, h, clear, wrap_x=wrap_x, wrap_y=wrap_y)
    return out


def epx_flat(
    values: Sequence[Hashable],
    width: int,
    height: int,
    clear: Hashable = 0,
    passes: int = 1,
    *,
    wrap_x: bool = False,
    wrap_y: bool = False,
) -> tuple[list, int, int]:
    """:func:`epx2_flat` applied ``passes`` times; returns ``(values, width << passes, height << passes)``."""
    flat, w, h = epx2_flat(values, width, height, clear, wrap_x=wrap_x, wrap_y=wrap_y)
    for _ in range(passes - 1):
        flat, w, h = epx2_flat(flat, w, h, clear, wrap_x=wrap_x, wrap_y=wrap_y)
    return flat, w, h
