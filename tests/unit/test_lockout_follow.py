"""FL101: the jump lockout follows the floor and runs the steep-entry refusal
(``docs/file-formats.md`` §2.47.c, Q102 B).

Synthetic levels only.  ``depth`` is the hero's feet y minus the surface y under his feet: 0 = on
the surface, positive = sunk into the slope.  The known answers are the ones §2.47.c quotes.
"""

from __future__ import annotations

import random
from pathlib import Path

from lomax_modern.engine import Input, Player, step_player
from lomax_modern.engine.state import _feet
from tests.unit.test_slopes import (
    FLAT,
    HEIGHT,
    STEEP,
    WIDTH,
    _empty,
    _hero,
    _load,
    _settled,
    _steep_grid,
    _surface,
)

LEFT_JUMP = Input(left=True, jump=True)
FOOT_ROW = 30  # the flat row of the foot grid: surface y = 496 (a flat cell's floor is its bottom edge)
FOOT_X = 26 * 16  # the boundary between the ramp (cells < 26) and the flat (cells >= 26)


def _depth(level, hero: Player) -> int:
    feet_x, feet_y = _feet(hero)
    return feet_y - _surface(level, feet_x)


def _depths(level, hero: Player, inputs, ticks: int) -> list[int]:
    out = []
    for tick in range(ticks):
        step_player(level, hero, inputs(tick) if callable(inputs) else inputs)
        out.append(_depth(level, hero))
    return out


def _foot_grid() -> list[list[int]]:
    """A flat floor (cells >= 26) and a 45 degree ramp rising to the left from its edge."""
    grid = _empty()
    for cx in range(26, WIDTH):
        grid[FOOT_ROW][cx] = FLAT
    for k in range(26):
        grid[FOOT_ROW - k][25 - k] = STEEP
    return grid


def _moving_jump_hero(level) -> Player:
    hero = _settled(level, 300)  # on the steep, the latch says "steep"
    hero.vx = -3.0
    return hero


def test_a_moving_jump_up_a_steep_ramp_follows_the_floor_for_four_ticks(tmp_path: Path) -> None:
    """§2.47.c known answer: 0, 0, 0, 0 (follow), 3 (the airborne tick), 1, 0, then above."""
    level = _load(tmp_path, _steep_grid())
    hero = _moving_jump_hero(level)
    depths = _depths(level, hero, LEFT_JUMP, 10)
    assert depths[:7] == [0, 0, 0, 0, 3, 1, 0]
    assert max(depths[7:]) <= 0


def test_a_moving_jump_moves_up_with_the_floor_not_with_the_hold(tmp_path: Path) -> None:
    """The follow is feet y 3 px up per tick, like the surface under a 3 px/tick step."""
    level = _load(tmp_path, _steep_grid())
    hero = _moving_jump_hero(level)
    start = _feet(hero)[1]
    ys = []
    for _ in range(4):
        step_player(level, hero, LEFT_JUMP)
        ys.append(_feet(hero)[1] - start)
    assert ys == [-3, -6, -9, -12]


def test_a_short_hop_up_a_steep_ramp_lands_when_released_from_tick_6(tmp_path: Path) -> None:
    for release in range(6, 13):
        level = _load(tmp_path, _steep_grid(), name=f"hop{release}.WLD")
        hero = _moving_jump_hero(level)
        depths = _depths(level, hero, lambda t, r=release: Input(left=True, jump=t < r), 40)
        assert max(depths) <= 3, (release, depths)
        assert hero.on_ground and _depth(level, hero) == 0, release


def test_a_standing_jump_on_a_steep_ramp_stays_on_the_surface(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = _settled(level, 300)
    depths = _depths(level, hero, Input(jump=True), 9)  # the launch tick + the N-1 = 9 follow ticks
    assert max(depths) <= 0, depths


def test_a_running_jump_at_the_foot_is_refused_at_the_boundary(tmp_path: Path) -> None:
    """§2.47.c: x := 416.0 exactly, vx 0 for the lockout; the hero lands behind the ramp."""
    level = _load(tmp_path, _foot_grid())
    hero = _hero(level, 440)
    step_player(level, hero, Input())  # settle the latch on the flat
    hero.x, hero.vx = 417.0 - 6.0, -1.25
    step_player(level, hero, LEFT_JUMP)
    assert hero.x + hero.width / 2 == FOOT_X
    assert hero.vx == 0.0
    # the jump kind was read before the refusal zeroed vx: still the 5-tick moving jump
    assert hero.jump_lockout == 5 and not hero.jump_straight
    for _ in range(3):  # the lockout ticks keep pressing against the foot and are refused again
        step_player(level, hero, LEFT_JUMP)
        assert hero.x + hero.width / 2 == FOOT_X
    depths = _depths(level, hero, LEFT_JUMP, 60)
    assert max(depths) <= 2, depths


def test_landing_on_a_ramp_from_above_is_unchanged(tmp_path: Path) -> None:
    level = _load(tmp_path, _steep_grid())
    hero = Player(x=300 - 6.0, y=float(_surface(level, 300) - 14 - 40), on_ground=False)
    for _ in range(60):
        step_player(level, hero, Input())
        if hero.on_ground:
            break
    assert hero.on_ground and _depth(level, hero) == 0


def test_a_jump_off_a_ledge_keeps_the_freeze_when_no_floor_is_within_18(tmp_path: Path) -> None:
    """No floor within 18 px: the engine keeps its old freeze (y unchanged), as before FL101."""
    grid = _empty()
    for cx in range(10):
        grid[10][cx] = FLAT  # surface y = 160, the ledge ends at x = 160
    for cx in range(10, WIDTH):
        grid[20][cx] = FLAT  # 160 px lower
    level = _load(tmp_path, grid)
    hero = _hero(level, 156)
    step_player(level, hero, Input())
    hero.vx = 3.0
    y0 = hero.y
    step_player(level, hero, Input(right=True, jump=True))
    step_player(level, hero, Input(right=True, jump=True))
    assert hero.y == y0 and not hero.on_ground


def _random_runs(grid: list[list[int]], level, seed: int, runs: int):
    """Yield per-run depth traces of random input plans from a hero standing on the ramp."""
    rng = random.Random(seed)
    for _ in range(runs):
        feet_x = rng.randrange(120, 440)
        hero = _settled(level, feet_x)
        hero.vx = rng.choice((-3.0, -2.0, 0.0, 1.0, 3.0))
        plan = [
            Input(left=rng.random() < 0.6, right=rng.random() < 0.2, jump=rng.random() < 0.5)
            for _ in range(48)
        ]
        trace, prev = [], _depth(level, hero)
        for inp in plan:
            step_player(level, hero, inp)
            trace.append((prev, _depth(level, hero), hero.on_ground))
            prev = trace[-1][1]
        yield trace


def test_random_jumps_on_a_steep_ramp_never_cross_it_from_above(tmp_path: Path) -> None:
    """The 11,500-run property of §2.47.c, smaller and seeded (400 runs of 48 ticks).

    (1) No tick takes the feet from on/above the surface to more than 4 px below it.  (2) The
    follow cuts the runs that end up sunk (feet > 3 px below the surface at some tick) from 216
    (measured on the engine before FL101, same seed) to 119; what stays are the hops released in
    the first 5 ticks, which the original also sinks in (the 3 px airborne tick, §2.47.c).
    """
    level = _load(tmp_path, _steep_grid())
    crossings = sunk_runs = 0
    for trace in _random_runs(_steep_grid(), level, seed=1996, runs=400):
        crossings += sum(1 for before, after, _ in trace if before <= 0 and after > 4)
        sunk_runs += any(after > 3 for _, after, _ in trace)
    assert crossings == 0
    assert sunk_runs <= 125, sunk_runs


def test_the_unused_grid_height_is_what_the_helpers_expect() -> None:
    assert (WIDTH, HEIGHT) == (40, 48)


def test_a_jump_from_flat_ground_keeps_the_feet_on_the_floor_through_the_lockout(
    tmp_path: Path,
) -> None:
    """No slope: the follow snaps to the same floor, so a flat jump is what it was (y frozen)."""
    from tests.unit.test_slopes import _flat_grid

    level = _load(tmp_path, _flat_grid())
    for vx, lockout in ((0.0, 10), (3.0, 5)):
        hero = _settled(level, 200)
        hero.vx = vx
        floor_feet = _feet(hero)[1]
        for _ in range(lockout - 1):
            step_player(level, hero, Input(right=vx != 0.0, jump=True))
            assert _feet(hero)[1] == floor_feet and not hero.on_ground
