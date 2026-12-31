"""The replayer against the original on the three recordings of levels the engine has (G4).

Rules, reasons and measured numbers: ``docs/demo-replay.md``.  Set ``LOMAX_GAME_DIR`` to a
game folder with ``DEMOS/`` to run these.  The files are only read; the output is integers.
"""

from __future__ import annotations

import functools
import os

import pytest

from lomax_modern.engine import demo_gate
from lomax_modern.engine.demo import find_recordings

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")
RECORDINGS = find_recordings(GAME_DIR) if GAME_DIR else ()

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not RECORDINGS, reason="set LOMAX_GAME_DIR to a Lomax installation with DEMOS/ to run"
    ),
]

#: Per axis, for one object at one tick (Q127, Q128); measured 0-2.
OBJECT_TOLERANCE_PX = 4
LEVELS = [
    pytest.param(level, id=f"{level[0]}.{level[1]}") for level in demo_gate.ORIGINAL
]


@functools.cache
def _replay(level_id: tuple[int, int]) -> demo_gate.Replay:
    return demo_gate.replay(GAME_DIR, level_id)


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_hero_lives_as_long_as_in_the_original(level_id) -> None:
    check = demo_gate.check_death(_replay(level_id), demo_gate.ORIGINAL[level_id])
    print(check.detail)
    assert check.ok, check.detail


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_hero_gets_as_far_as_in_the_original(level_id) -> None:
    check = demo_gate.check_progress(_replay(level_id), demo_gate.ORIGINAL[level_id])
    print(check.detail)
    assert check.ok, check.detail


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_hero_ends_near_where_the_original_does(level_id) -> None:
    check = demo_gate.check_end(_replay(level_id), demo_gate.ORIGINAL[level_id])
    print(check.detail)
    assert check.ok, check.detail


def _near(got: tuple[int, int], want: tuple[int, int]) -> bool:
    return max(abs(a - b) for a, b in zip(got, want)) <= OBJECT_TOLERANCE_PX


@pytest.mark.parametrize(
    ("tick", "want"),
    [(1450, (395, 1392)), (1475, (381, 1390)), (1525, (352, 1376)), (1600, (313, 1346))],
)
def test_the_barrel_of_5_0_walks_up_the_slope(tick, want) -> None:
    """Q127: it turned at x 386, stayed there and the hero bounced off it at tick 1599."""
    assert _near(_replay((5, 0)).barrels[394, 1392, tick], want)


@pytest.mark.parametrize(("tick", "x"), [(2624, 242), (2645, 257), (2765, 257)])
def test_the_body_of_2_1_drifts_on_after_the_pit(tick, x) -> None:
    """Q128: only x; the engine's hop starts one tick later than the original's."""
    assert abs(_replay((2, 1)).feet[tick - 1][0] - x) <= OBJECT_TOLERANCE_PX
