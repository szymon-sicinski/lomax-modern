"""FL96: the uphill steep-entry refusal (``docs/file-formats.md`` §2.46.c, ``0x410F63``-``0x411139``).

Synthetic levels only (floor bytes as in ``test_slopes``).  A grounded hero who steps from a
non-steep cell onto a steep one whose floor is higher is put back on the foot side of the cell
(x snapped to the 16-px boundary, ``vx := 0``).  Downhill entry, a jump, a landing, the hero
already on a steep cell and an airborne SPIN are not refused.
"""

from __future__ import annotations

import itertools
from pathlib import Path

from lomax_modern.engine import Input, Player, step_player
from lomax_modern.engine.platforms import ObjectSupport
from lomax_modern.engine.state import _feet
from tests.unit.test_slopes import (
    FLAT,
    LEFT,
    MIRROR,
    NONE,
    RIGHT,
    RUN_RIGHT,
    STEEP,
    WIDTH,
    _empty,
    _hero,
    _load,
    _settled,
)

LAST_SUBPIXEL = 65535 / 65536


def _feet_x(player: Player) -> float:
    return player.x + player.width / 2


def _up_ramp_grid() -> list[list[int]]:
    """Flat row 10 (y 176) in columns 0-19, then a mirrored 45 degree ramp rising to the right."""
    grid = _empty()
    for cx in range(20):
        grid[10][cx] = FLAT
    for k in range(6):
        grid[10 - k][20 + k] = STEEP | MIRROR
    return grid


def _down_ramp_grid() -> list[list[int]]:
    """Flat row 4 (y 80) in columns 0-14, an unmirrored ramp in 15-20 down to the flat row 10 (y 176)."""
    grid = _empty()
    for cx in range(15):
        grid[4][cx] = FLAT
    for k in range(6):
        grid[5 + k][15 + k] = STEEP
    for cx in range(21, WIDTH):
        grid[10][cx] = FLAT
    return grid


def test_mirrored_foot_walk_stops_at_the_last_subpixel_before_the_boundary(
    tmp_path: Path,
) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = _settled(level, 300)
    refused = 0
    for _ in range(60):
        step_player(level, hero, RIGHT)
        assert _feet_x(hero) < 320.0
        if hero.vx == 0.0:
            refused += 1
            assert _feet_x(hero) == 319 + LAST_SUBPIXEL
    assert refused > 20 and hero.on_ground


def test_mirrored_foot_run_is_refused_too(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = _settled(level, 300)
    for _ in range(60):
        step_player(level, hero, RUN_RIGHT)
        assert _feet_x(hero) < 320.0
    assert _feet_x(hero) == 319 + LAST_SUBPIXEL and hero.vx == 0.0


def test_a_run_up_does_not_carry_the_hero_up_the_ramp(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = _settled(level, 200)
    for _ in range(200):
        step_player(level, hero, RUN_RIGHT)
    assert _feet_x(hero) < 320.0 and _feet(hero)[1] == 176


def test_unmirrored_foot_is_the_boundary_exactly(tmp_path: Path) -> None:
    level = _load(tmp_path, _down_ramp_grid())
    hero = _hero(level, 345)  # on the flat row 10, right of the ramp
    step_player(level, hero, NONE)
    hero.vx = -3.0
    for _ in range(12):
        step_player(level, hero, LEFT)
        assert _feet_x(hero) >= 336.0
    assert _feet_x(hero) == 336.0 and hero.vx == 0.0


def test_downhill_entry_is_free(tmp_path: Path) -> None:
    level = _load(tmp_path, _down_ramp_grid())
    hero = _settled(level, 200)
    kinds = []
    for _ in range(60):
        step_player(level, hero, RIGHT)
        kinds.append(hero.floor_kind)
        assert hero.vx > 0.0
    assert 2 in kinds and _feet_x(hero) > 250


def test_a_hero_already_on_the_steep_cell_is_not_snapped(tmp_path: Path) -> None:
    level = _load(tmp_path, _down_ramp_grid())
    hero = _settled(level, 17 * 16 + 4)  # inside column 17
    assert hero.floor_kind == 2
    start = _feet_x(hero)
    for _ in range(10):
        step_player(level, hero, LEFT)
        assert hero.vx >= 0.0
        assert _feet_x(hero) >= start  # pulled downhill, never put on a boundary


def test_an_airborne_spin_passes_through_the_ramp_side(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = Player(x=300.0 - 6, y=150.0 - 14, on_ground=False, vx=3.0)
    hero.spin_air = True
    xs = []
    for _ in range(8):
        step_player(level, hero, RIGHT)
        xs.append(_feet_x(hero))
        assert not hero.on_ground
    assert xs[-1] > 320.0
    assert all(b - a == 3.0 for a, b in itertools.pairwise(xs))


def test_the_ground_phase_of_a_spin_is_refused_like_walking(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = _settled(level, 300)
    hero.spin_ground = 16
    for _ in range(14):
        step_player(level, hero, RIGHT)
        assert _feet_x(hero) < 320.0


def test_a_jump_from_the_foot_is_not_refused(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = _settled(level, 316)
    hero.vx = 3.0
    step_player(level, hero, Input(right=True, jump=True))
    assert not hero.on_ground
    for _ in range(4):
        step_player(level, hero, Input(right=True, jump=True))
    assert _feet_x(hero) > 320.0


def test_a_landing_on_the_ramp_is_not_refused(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    # column 22: row 8, surface 8*16 + 15 - xi
    hero = Player(x=356.0 - 6, y=130.0 - 14, on_ground=False, vx=1.0, vy=3.0)
    for _ in range(6):
        step_player(level, hero, RIGHT)
        if hero.on_ground:
            break
    # Not refused (x stays on the ramp), but the touchdown itself (§2.51.b, FL110) replaces an
    # uphill vx by 1/65536 downhill (rising right: left), so he does not keep climbing.
    assert hero.on_ground and _feet_x(hero) > 320.0 and hero.vx == -1 / 65536


def test_a_hero_riding_a_platform_is_not_snapped(tmp_path: Path) -> None:
    level = _load(tmp_path, _up_ramp_grid())
    hero = _settled(level, 316)
    hero.vx = 4.0
    support = ObjectSupport(rider=object())  # type: ignore[arg-type]
    step_player(level, hero, RUN_RIGHT, support=support)
    assert _feet_x(hero) >= 320.0 and hero.vx != 0.0


def test_levels_without_steep_cells_are_unchanged(tmp_path: Path) -> None:
    grid = _empty()
    grid[10] = [FLAT] * WIDTH
    level = _load(tmp_path, grid)
    hero = _settled(level, 100)
    for _ in range(40):
        step_player(level, hero, RUN_RIGHT)
    assert _feet_x(hero) > 190 and hero.vx == 4.0
