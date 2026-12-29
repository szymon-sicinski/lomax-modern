"""The vine helper shared by ``Swing`` and ``Flower`` (§2.56.f, LV-08 / LV-09).

The leaf layout random generator (``0x416560`` seed, ``0x416570`` next), the cosine view of the
sine table and the two loops of a rope (leaves, then rings).  Tags as in :mod:`platforms`:
[V] an instruction carries it, [M] emulated, [H] a guess.  What stays open is Q109 a: the blit
internals (the leaf sprite's anchor, a ring's last argument 20000, the rotation pivot of a leaf).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

TABLE_SIZE = 1024  # entries of the sine table (16384 = 1.0)
COS_OFFSET = 256  # [V] the cosine view 0x464400 = 0x463BC0: S[(i + 256) & 1023]
TABLE_UNIT = 16384  # [V] the table's 1.0
SEED_ADD = 0x3039  # [V] state := (seed + 0x3039) as s16
RNG_MUL, RNG_DIV, RNG_MASK = 32517, 178, 0xFF  # [V] q := trunc(32517 * state / 178)
LEAF_FIRST = 10  # [V] r := 10 + (next() & 31); the loop runs while r < ln - 10
LEAF_MARGIN = 10
LEAF_STEP = 20  # [V] r += 20 + (next() & 31)
LEAF_MASK = 31
RING_STEP = 8  # [V] a ring every 8 px along the rope


def trunc_div(a: int, b: int) -> int:
    """C ``idiv``: the quotient truncated toward zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def cos_of(table: Sequence[int], i: int) -> int:
    """The cosine view of the sine table: ``S[(i + 256) & 1023]`` [V]."""
    return table[(i + COS_OFFSET) & (TABLE_SIZE - 1)]


def sin_of(table: Sequence[int], i: int) -> int:
    return table[i & (TABLE_SIZE - 1)]


class VineRng:
    """``0x416560(seed)`` / ``0x416570()`` [V; M against the emulated draw lists].

    A 16-bit state: ``seed`` sets ``(seed + 0x3039)`` as s16; ``next`` returns
    ``sign(q) * (|q| & 0xFF)`` with ``q = trunc(32517 * state / 178)`` and keeps it as the state.
    """

    def __init__(self, seed: int = 0) -> None:
        self.state = 0
        self.seed(seed)

    def seed(self, seed: int) -> None:
        self.state = _s16(seed + SEED_ADD)

    def next(self) -> int:
        q = trunc_div(RNG_MUL * self.state, RNG_DIV)
        self.state = (1 if q >= 0 else -1) * (abs(q) & RNG_MASK)
        return self.state


@dataclass
class Rope:
    """One rope's draw list, in draw order: leaves ``(x, y, angle, variant)`` then rings
    ``(x, y)``; ``variant`` is the leaf's odd bit (1 = ``BLAD`` keyframe 1, 0 = keyframe 0)."""

    leaves: list[tuple[int, int, int, int]] = field(default_factory=list)
    rings: list[tuple[int, int]] = field(default_factory=list)


def rope_points(
    rng: VineRng,
    table: Sequence[int],
    pivot: tuple[int, int],
    idx: int,
    ln: int,
    a_of_r: Callable[[int], int] | None = None,
    *,
    sx: int = 1,
    sy: int = 1,
    leaf_angle: Callable[[int], int] | None = None,
) -> Rope:
    """``0x425D40``: the leaves, then the rings, of one rope of length ``ln`` px from ``pivot``.

    The point ``r`` px along the rope is ``pivot + (sx * trunc(S[a] * r / 16384),
    sy * trunc(S[a + 256] * r / 16384))`` with ``a = a_of_r(r)`` (default: the constant ``idx``,
    a ``Swing``'s straight vine; a ``Flower``'s stalk bends, ``a`` depends on ``r`` and ``sy`` is
    -1).  The leaf's angle is ``leaf_angle(r)`` (default ``a``).  ``rng`` runs on, so a second
    rope continues the first's stream [V].
    """
    px, py = pivot

    def at(r: int) -> tuple[int, int, int]:
        a = idx if a_of_r is None else a_of_r(r)
        x = px + sx * trunc_div(sin_of(table, a) * r, TABLE_UNIT)
        y = py + sy * trunc_div(cos_of(table, a) * r, TABLE_UNIT)
        return x, y, a

    rope = Rope()
    r = LEAF_FIRST + (rng.next() & LEAF_MASK)
    while r < ln - LEAF_MARGIN:
        variant = rng.next() & 1
        x, y, a = at(r)
        rope.leaves.append((x, y, a if leaf_angle is None else leaf_angle(r), variant))
        r += LEAF_STEP + (rng.next() & LEAF_MASK)
    for i in range(0, ln, RING_STEP):
        x, y, _a = at(i)
        rope.rings.append((x, y))
    return rope
