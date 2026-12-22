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
    """One backdrop plane's scroll placements after the keyed-variant rule (§2.11.b, §2.59.f).

    When ``key`` is given and at least one ``ScrollMap`` placement has flags bit 0 *and*
    p6 == ``key``, every ``ScrollMap`` placement without bit 0 (the default) and every bit-0
    one whose p6 differs is dropped.  Otherwise the placements are returned unchanged, so a
    level whose key matches nothing (0.x, 2.x) keeps the default.  Other names (``Parallax``)
    are never touched.
    """
    entries = tuple(entries)
    if key is None:
        return entries
    matched = [
        e
        for e in entries
        if e.name == "ScrollMap" and e.flags & 1 and _params(e)[6] == key
    ]
    if not matched:
        return entries
    return tuple(e for e in entries if e.name != "ScrollMap" or e in matched)


def scroll_map_params(plane) -> tuple[int, ...] | None:
    """The ``ScrollMap`` placement's params, or ``None`` (fixed plane).

    The key rule (§2.11.b) is applied at load by :func:`select_scroll_variants` when a
    key is given (``load_level(variant_key=...)``); this function then sees only the
    selected placement.  [H] The record's ``W_A & 0xF >= 1`` condition is NOT checked.
    Without a key (or when none matches) the first placement *without* bit 0 is used
    (the default, which L1 uses); a plane whose placements all carry bit 0 falls back to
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
