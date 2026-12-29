"""Pure backdrop-plane geometry (``ScrollMap`` scroll), shared by ``render`` and ``critters``.

Split out of ``render`` so the ambient critters (``Birds``, FL29) can read a backdrop plane's
origin without importing the renderer (which imports the game state).
"""

from __future__ import annotations

#: ``ScrollMap``/``Parallax`` drift parameters are hundredths of a pixel per
#: tick, stored as ``p * 655`` in 16.16 fixed point (VA ``0x42B727``-``0x42B768``,
#: ``0x42D531``-``0x42D57B``; ``docs/file-formats.md`` §2.11.b/c [V]).
DRIFT_16_16 = 655


def trunc_div(a: int, b: int) -> int:
    """Integer ``a / b`` truncating toward zero, like x86 ``idiv`` (§2.11.b).

    Python's ``//`` floors, which differs for a negative quotient.
    """
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def first_written_row(scroll_y: int) -> int:
    """The first view row a backdrop tile plane writes at ``scroll_y``.

    The original's blit truncates a negative scroll y toward zero and, unlike x, takes no extra
    tile row, so the rows above that first one are not written and what is behind the plane
    shows there (``0x40D30C``-``0x40D344``; §2.11.a [V]).  Below them the plane wraps as usual.
    Non-negative scroll: row 0.
    """
    return -scroll_y % 16 if scroll_y < 0 else 0


def _s16(word: int) -> int:
    return word - 0x10000 if word & 0x8000 else word


def _params(entry, count: int = 7) -> tuple[int, ...]:
    """A placement's params as signed words, zero-padded to ``count``."""
    values = [_s16(p) for p in entry.params]
    return tuple(values + [0] * (count - len(values)))


def variant_key(section: int, sublevel: int) -> int:
    """The original's ``ScrollMap`` variant key: sub-level + 10 * section + 11 (§2.11.b [V])."""
    return sublevel + 10 * section + 11


def select_scroll_variants(entries, key: int | None) -> tuple:
    """One backdrop plane's scroll placements after the keyed-variant rule (§2.58.b, K1-K3).

    The original's ``0x42B670`` decides *whether a ``ScrollMap`` is built at all*: a placement
    with flags bit 0 is built only when its p6 equals the key, whether or not another
    ``ScrollMap`` exists to take its place; a default (bit 0 clear) is built unless some
    bit-0 placement of the same plane carries p6 == key.  So, with a ``key``: every bit-0
    placement with p6 != key is dropped, and the defaults are dropped too when one bit-0
    placement matches.  A plane left with none has no ``ScrollMap`` at all (a fixed plane,
    :func:`scroll_map_params` returns ``None``).  Other names (``Parallax``) are never touched;
    the scan is over the placement list, so the order of the nodes does not matter (K3).
    Without a ``key`` the placements are returned unchanged.
    """
    entries = tuple(entries)
    if key is None:
        return entries
    keyed = [e for e in entries if e.name == "ScrollMap" and e.flags & 1]
    matched = [e for e in keyed if _params(e)[6] == key]
    return tuple(
        e
        for e in entries
        if e.name != "ScrollMap"
        or (e in matched if e.flags & 1 else not matched)
    )


def scroll_map_params(plane) -> tuple[int, ...] | None:
    """The ``ScrollMap`` placement's params, or ``None`` (fixed plane).

    The key rule (§2.58.b) is applied at load by :func:`select_scroll_variants` when a
    key is given (``load_level(variant_key=...)``); this function then sees only the
    survivor.  The record's ``W_A & 0xF >= 1`` condition always holds for ``ScrollMap``
    (§2.58.b).  Without a key the first placement *without* bit 0 is used (the default);
    a plane whose placements all carry bit 0 (only possible without a key) falls back to
    the first one.
    """
    found = [e for e in plane.scroll if e.name == "ScrollMap"]
    if not found:
        return None
    default = next((e for e in found if not e.flags & 1), found[0])
    return _params(default)


def backdrop_plane_origin(plane, cam_x: int, cam_y: int, ticks: int) -> tuple[int, int]:
    """``plane.x/y`` of a backdrop plane (``ScrollMap`` draw ``0x42B7E0``, [V]).

    ``plane.x = cam.x * p1 / 100 + offset_x`` and ``plane.y = cam.y * p3 / 100 +
    offset_y`` with truncating division; the offsets start at ``p4``/``p5`` and
    drift by ``p0``/``p2`` * 655 in 16.16 per tick (integer part = ``acc >> 16``).
    [H] A plane with no ``ScrollMap`` placement stays at (0, 0): nothing in the
    code writes its scroll.
    """
    p = scroll_map_params(plane)
    if p is None:
        return 0, 0
    off_x = ((p[4] << 16) - ticks * p[0] * DRIFT_16_16) >> 16
    off_y = ((p[5] << 16) - ticks * p[2] * DRIFT_16_16) >> 16
    return trunc_div(cam_x * p[1], 100) + off_x, trunc_div(cam_y * p[3], 100) + off_y
