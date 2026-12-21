"""FL110: the steep touchdown nudge (``docs/file-formats.md`` §2.51.b step 4, ``0x410E53``-``0x410E94``).

Synthetic levels only.  A hero who lands on a steep cell while moving uphill or standing gets
``vx`` := 1/65536 downhill; landing while moving downhill, or on a shallow/flat cell, keeps ``vx``
(here: whatever the air left it, i.e. the value of the tick before the landing less its drag).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Player, step_player
from tests.unit.test_slopes import (
    NONE,
    _flat_grid,
    _load,
    _shallow_grid,
    _steep_grid,
    _surface,
)

ONE = 1 / 65536


def _land(level, feet_x: int, vx: float) -> tuple[Player, float]:
    """Drop a hero 10 px above the surface; return him after the landing tick, and his ``vx``
    before that tick (no key is held: the air only drags it)."""
    surface = _surface(level, feet_x)
    hero = Player(x=feet_x - 6.0, y=float(surface - 14 - 10), vx=vx, vy=0.0, on_ground=False)
    for _ in range(60):
        before = hero.vx
        step_player(level, hero, NONE)
        if hero.on_ground:
            return hero, before
    raise AssertionError("the hero never landed")


def _drag(vx: float) -> float:
    """``vx`` after one airborne tick with no key (what a landing that ignores ``vx`` leaves)."""
    return vx - 0.03125 if vx > 0 else vx + 0.03125 if vx < 0 else 0.0


# descends to the right (surface y = x + 48): uphill is left, downhill is right.
@pytest.mark.parametrize("vx", [-3.0, 0.0, -0.0625])
def test_landing_uphill_or_standing_on_a_steep_cell_slides_downhill(
    tmp_path: Path, vx: float
) -> None:
    hero, _ = _land(_load(tmp_path, _steep_grid()), 300, vx)
    assert hero.vx == ONE


def test_landing_downhill_on_a_steep_cell_keeps_vx(tmp_path: Path) -> None:
    hero, before = _land(_load(tmp_path, _steep_grid()), 300, 3.0)
    assert hero.vx == _drag(before) > 1.0


# mirrored: rises to the right, so uphill is right and downhill is left.
@pytest.mark.parametrize("vx", [3.0, 0.0])
def test_mirrored_steep_landing_uphill_or_standing_slides_left(
    tmp_path: Path, vx: float
) -> None:
    hero, _ = _land(_load(tmp_path, _steep_grid(mirror=True)), 300, vx)
    assert hero.vx == -ONE


def test_mirrored_steep_landing_downhill_keeps_vx(tmp_path: Path) -> None:
    hero, before = _land(_load(tmp_path, _steep_grid(mirror=True)), 300, -3.0)
    assert hero.vx == _drag(before) < -1.0


@pytest.mark.parametrize("vx", [-3.0, 0.0, 2.0])
def test_landing_on_a_shallow_slope_keeps_vx(tmp_path: Path, vx: float) -> None:
    hero, before = _land(_load(tmp_path, _shallow_grid(False)), 300, vx)
    assert hero.vx == _drag(before)


@pytest.mark.parametrize("vx", [-3.0, 0.0, 2.0])
def test_landing_on_flat_ground_keeps_vx(tmp_path: Path, vx: float) -> None:
    hero, before = _land(_load(tmp_path, _flat_grid()), 300, vx)
    assert hero.vx == _drag(before)


def test_known_answer_the_hero_no_longer_climbs_after_touchdown(tmp_path: Path) -> None:
    """§2.51.c: touchdown with vx -3.0 on the descends-right run; he slides down at once."""
    level = _load(tmp_path, _steep_grid())
    hero, _ = _land(level, 300, -3.0)
    land_y = hero.y + hero.height
    ys = []
    for _ in range(25):
        step_player(level, hero, NONE)
        ys.append(hero.y + hero.height)
    assert min(ys) >= land_y - 0.5  # never climbs above the touchdown (today: tens of px up)
    assert ys[-1] > land_y  # and slides down the run
    assert hero.vx > 0.0
