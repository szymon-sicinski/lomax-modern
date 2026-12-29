"""LV-08: the shared vine helper against §2.56.f.  Synthetic table (formula), no game bytes."""

from __future__ import annotations

from lomax_modern.engine.vines import VineRng, cos_of, rope_points, sin_of, trunc_div
from tests.fixtures.lv08 import TABLE


def test_the_generator_known_answers() -> None:
    rng = VineRng(3254)
    assert [rng.next() for _ in range(8)] == [85, 167, 43, 175, 224, 216, 34, 67]
    # seed 1611 (1.2 #5's pivot y xor pivot x): the brief names "first value 33"; the generator
    # of §2.56.f gives 230, 32, 213, ... which yields the leaf variants of K9 (even, even, odd)
    rng = VineRng(1611)
    assert [rng.next() for _ in range(6)] == [230, 32, 213, 254, 64, 171]


def test_reseeding_restarts_the_stream() -> None:
    rng = VineRng(3254)
    first = [rng.next() for _ in range(3)]
    rng.seed(3254)
    assert [rng.next() for _ in range(3)] == first


def test_the_cosine_view_is_the_table_a_quarter_turn_on() -> None:
    assert cos_of(TABLE, 0) == TABLE[256] == 16384
    assert cos_of(TABLE, 768) == TABLE[0] == 0
    assert cos_of(TABLE, 1000) == TABLE[(1000 + 256) & 1023]
    assert sin_of(TABLE, 1024 + 5) == TABLE[5]
    assert sin_of(TABLE, 256) != sin_of(TABLE, 768)  # asymmetric: a swapped view fails


def test_trunc_div_truncates_toward_zero() -> None:
    assert (trunc_div(7, 2), trunc_div(-7, 2), trunc_div(7, -2), trunc_div(-7, -2)) == (
        3,
        -3,
        -3,
        3,
    )


def test_a_straight_rope_matches_the_swing_known_answer() -> None:
    # 1.1 #22's vine 1: pivot (3146, 252), idx + 48 = 48, length 100, seed 3254
    rope = rope_points(VineRng(3254), TABLE, (3146, 252), 48, 100)
    assert [(x, y, v) for x, y, _a, v in rope.leaves] == [
        (3154, 281, 1),
        (3163, 311, 1),
        (3169, 330, 0),
    ]
    assert len(rope.rings) == 13 and rope.rings[:2] == [(3146, 252), (3148, 259)]
    assert rope.rings[-1] == (3173, 343)
    assert all(a == 48 for _x, _y, a, _v in rope.leaves)


def test_the_second_rope_continues_the_stream() -> None:
    rng = VineRng(3254)
    rope_points(rng, TABLE, (3146, 252), 48, 100)
    second = rope_points(rng, TABLE, (3146, 252), 976, 100)
    assert [(x, y, v) for x, y, _a, v in second.leaves] == [
        (3143, 264, 1),
        (3131, 304, 1),
        (3124, 324, 0),
    ]
    assert second.rings[-1] == (3119, 343)


def test_signs_and_the_bend_hook_are_asymmetric() -> None:
    down = rope_points(VineRng(1611), TABLE, (1000, 1000), 100, 96)
    up = rope_points(VineRng(1611), TABLE, (1000, 1000), 100, 96, sy=-1)
    left = rope_points(VineRng(1611), TABLE, (1000, 1000), 100, 96, sx=-1)
    assert [(x, 2000 - y) for x, y, _a, _v in down.leaves] == [
        (x, y) for x, y, _a, _v in up.leaves
    ]
    assert [(2000 - x, y) for x, y, _a, _v in down.leaves] == [
        (x, y) for x, y, _a, _v in left.leaves
    ]
    # the angle may depend on the distance (a bending stalk) and the leaf angle can differ
    bent = rope_points(
        VineRng(1611), TABLE, (1000, 1000), 0, 96, lambda r: r, leaf_angle=lambda r: -r
    )
    assert [a for _x, _y, a, _v in bent.leaves] == [-16, -57, -77]
    assert [v for *_p, v in bent.leaves] == [0, 0, 1]  # K9: even, even, odd
