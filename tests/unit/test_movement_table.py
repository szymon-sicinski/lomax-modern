"""FL27: the hero's horizontal movement table (``docs/file-formats.md`` §2.17.d, cause 2).

Known answers on a synthetic flat level (no game data).  The table is at ``0x464450``;
rows 0, 1, 4 and 5 are modelled (air, flat floor, and their run variants).
"""

from __future__ import annotations

import pytest

from lomax_modern.engine import Input, Player, load_level, step_player
from lomax_modern.engine.entities import (
    MOVE_ROW_AIR,
    MOVE_ROW_AIR_RUN,
    MOVE_ROW_FLAT,
    MOVE_ROW_FLAT_RUN,
    approach,
)
from lomax_modern.input import DEFAULT_KEYMAP, SDLK_RCTRL, SDLK_RIGHT, Keymap
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_payload,
    head_payload,
    map_payload,
    ttab_payload,
)

ROWS = 12
WIDTH = 120
FLOOR_Y = (ROWS - 1) * 16 - 14  # grounded top-left y of a 14 px box
START_X = 16.0
RIGHT = Input(right=True)
LEFT = Input(left=True)


def _flat(tmp_path, rows: int = ROWS):
    grid = [[0] * WIDTH for _ in range(rows)]
    grid[rows - 1] = [1] * WIDTH
    cells = [(0, grid[y][x]) for y in range(rows) for x in range(WIDTH)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", b"\0" * 16),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(WIDTH * 2, rows * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(WIDTH * 2, rows * 2, cells=cells)),
        ("GNMY", gnmy_payload((0,))),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "move.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return load_level(path)


def _hero(vx: float = 0.0, x: float = START_X) -> Player:
    return Player(x=x, y=float(FLOOR_Y), vx=vx, on_ground=True)


def _vx_series(level, player, inp, ticks):
    out = []
    for _ in range(ticks):
        step_player(level, player, inp)
        out.append(player.vx)
    return out


def test_approach_moves_toward_the_target_without_overshoot() -> None:
    assert approach(3.0, 0.0, 0.5) == 2.5
    assert approach(-3.0, 0.0, 0.5) == -2.5
    assert approach(0.25, 0.0, 0.5) == 0.0
    assert approach(-0.25, 0.0, 0.5) == 0.0
    assert approach(0.0, 0.0, 0.5) == 0.0


def test_the_modelled_rows_are_the_original_s() -> None:
    assert (MOVE_ROW_AIR.max_right, MOVE_ROW_AIR.no_key_decay) == (3.0, 0.03125)
    assert MOVE_ROW_FLAT.no_key_decay == 0.09375
    assert (MOVE_ROW_AIR_RUN.over_speed_decay, MOVE_ROW_AIR_RUN.no_key_decay) == (0.0625,) * 2
    assert MOVE_ROW_FLAT_RUN.max_left == -4.0 and MOVE_ROW_FLAT_RUN.no_key_decay == 0.125


def test_from_rest_right_ramps_to_3_in_24_ticks(tmp_path) -> None:
    series = _vx_series(_flat(tmp_path), _hero(), RIGHT, 30)
    for n, vx in enumerate(series, start=1):
        assert vx == min(0.125 * n, 3.0), n
    assert series[22] < 3.0 and series[23] == 3.0  # tick 24 exactly


def test_from_rest_left_mirrors(tmp_path) -> None:
    series = _vx_series(_flat(tmp_path), _hero(x=900.0), LEFT, 30)
    for n, vx in enumerate(series, start=1):
        assert vx == -min(0.125 * n, 3.0), n


def test_reversal_decreases_by_accel_and_flips_facing_on_the_first_tick(tmp_path) -> None:
    level = _flat(tmp_path)
    hero = _hero(vx=3.0, x=300.0)
    hero.facing = 1
    step_player(level, hero, LEFT)
    assert hero.vx == 2.875 and hero.facing == -1  # still moving right, already facing left
    series = _vx_series(level, hero, LEFT, 4)
    assert series == [2.75, 2.625, 2.5, 2.375]


def test_ground_release_from_3_stops_in_32_ticks_over_about_47_px(tmp_path) -> None:
    level = _flat(tmp_path)
    hero = _hero(vx=3.0)
    x0, series = hero.x, []
    for _ in range(40):
        step_player(level, hero, Input())
        series.append(hero.vx)
    for n, vx in enumerate(series[:32], start=1):
        assert vx == pytest.approx(3.0 - 0.09375 * n), n
    assert series[31] == 0.0 and min(series) == 0.0  # 32 ticks, never negative
    assert series[30] > 0.0
    # Σ vx after each update = 0.09375 * (0 + 1 + ... + 31) = 46.5 px.  §2.17.d quotes
    # "≈ 48" for the same rows (it sums 3.0 - 0.09375 * n from n = 0); both are derived.
    assert hero.x - x0 == pytest.approx(46.5)


TALL = 40  # rows: room for a long free fall above the floor


def _high(vx: float = 0.0, x: float = START_X) -> Player:
    return Player(x=x, y=20.0, vx=vx)  # airborne for ~100 ticks


def test_air_release_loses_one_32nd_per_tick(tmp_path) -> None:
    level = _flat(tmp_path, TALL)
    hero = _high(vx=3.0)
    for n in range(1, 52):
        step_player(level, hero, Input())
        assert not hero.on_ground
        assert hero.vx == 3.0 - 0.03125 * n, n  # exact in binary


def test_air_with_a_direction_held_accelerates_toward_3(tmp_path) -> None:
    level = _flat(tmp_path, TALL)
    right = _high()
    series = _vx_series(level, right, RIGHT, 26)
    assert series[:3] == [0.125, 0.25, 0.375]
    assert series[23] == 3.0 and series[22] < 3.0 and not right.on_ground
    left = _high(vx=3.0, x=900.0)
    assert _vx_series(level, left, LEFT, 3) == [2.875, 2.75, 2.625]


def _jump_travel(level, hero, jump_ticks=60, right=True):
    """Launch on tick 0, hold the jump ``jump_ticks``; return Δx at the touchdown."""
    x0, airborne = hero.x, False
    for tick in range(200):
        step_player(level, hero, Input(right=right, jump=tick < jump_ticks))
        airborne = airborne or not hero.on_ground
        if airborne and hero.on_ground:
            return hero.x - x0
    raise AssertionError("never landed")


def test_full_hold_moving_jump_from_3_carries_about_153_px(tmp_path) -> None:
    level = _flat(tmp_path)
    hero = _hero(x=START_X)
    _vx_series(level, hero, RIGHT, 30)  # walk up to 3.0
    assert hero.vx == 3.0
    travel = _jump_travel(level, hero)
    assert 151.0 <= travel <= 155.0, travel  # §2.17.d: 153 ± 2


def test_standing_jump_holding_right_from_rest_exceeds_the_old_102(tmp_path) -> None:
    travel = _jump_travel(_flat(tmp_path), _hero())
    assert travel == pytest.approx(118.5)  # regression value measured on this model
    assert travel > 102.0  # the instant-2.0 model's carry


def test_run_on_flat_ramps_to_4_after_32_ticks(tmp_path) -> None:
    series = _vx_series(_flat(tmp_path), _hero(), Input(right=True, run=True), 36)
    assert series[30] < 4.0 and series[31] == 4.0
    assert series[-1] == 4.0


def test_over_speed_decays_at_the_row_rate_while_the_key_is_held(tmp_path) -> None:
    (tmp_path / "tall").mkdir()
    level = _flat(tmp_path)
    hero = _hero(vx=4.0)
    step_player(level, hero, RIGHT)  # run released, Right held: row 1, max 3.0
    assert hero.vx == 4.0 - 0.0078125
    step_player(level, hero, RIGHT)
    assert hero.vx == 4.0 - 2 * 0.0078125
    air = _high(vx=4.0)
    step_player(_flat(tmp_path / "tall", TALL), air, RIGHT)
    assert air.vx == 4.0 - 0.03125  # air row 0's over-speed decay


def test_crouch_on_the_ground_skids_instead_of_zeroing_vx(tmp_path) -> None:
    """FL41 (§2.26.c): the duck ignores left/right and takes the no-key decay 0.09375; the
    old ``vx = 0`` on Down was wrong, so this test no longer asserts a zero."""
    level = _flat(tmp_path)
    hero = _hero(vx=3.0)
    step_player(level, hero, Input(right=True, down=True))
    assert hero.vx == 3.0 - 0.09375


@pytest.mark.parametrize(("hold", "travel"), [(1, 73.5), (60, 133.5)])
def test_rope_jump_off_sideways_travel(tmp_path, hold, travel) -> None:
    """§2.15.g (FL4d): the rope hop's sideways travel on the new model, measured here.

    Right held throughout; ``hold`` is how many ticks the jump stays down (1 = a tap).
    Measured, not derived: vx is 2.0 on the launch tick (``ROPE_RELEASE_VX``), then rises
    0.125/tick to 3.0.  §2.15.g's 48 px for the original is not reproduced by either.
    """
    level = _flat(tmp_path)
    hero = Player(x=300.0, y=float(FLOOR_Y) - 40.0, facing=1)
    x0 = hero.x
    step_player(level, hero, Input(right=True, jump=True), rope_hop=True)
    assert hero.vx == 2.0
    for tick in range(200):
        step_player(level, hero, Input(right=True, jump=tick < hold - 1))
        if hero.on_ground:
            break
    assert hero.on_ground
    assert hero.x - x0 == pytest.approx(travel)


def test_keymap_right_ctrl_is_run() -> None:
    assert SDLK_RCTRL == 0x400000E4
    assert DEFAULT_KEYMAP.update({SDLK_RCTRL}, set()).run is True
    assert DEFAULT_KEYMAP.update({SDLK_RIGHT}, set()).run is False
    assert Keymap().update({SDLK_RCTRL}, set()).run is False  # not bound otherwise
    assert Keymap(run=[SDLK_RCTRL]).run == frozenset({SDLK_RCTRL})  # coerced
