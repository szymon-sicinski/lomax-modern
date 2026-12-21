"""FL108 THIEF-WATER: the thief carries 0x80000, so ``Water`` splashes and slows it (§2.50.b).

Synthetic water world only (S = 669); the thief updates first, then the water pass.
"""

from __future__ import annotations

import itertools
from pathlib import Path

from lomax_modern.engine import Input
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.thief import Thief, step_thieves
from lomax_modern.engine.water import step_water
from tests.fixtures.water import SURFACE, water_state

S = SURFACE
ONE = 65536


def _world_with_thief(tmp_path: Path, y: float, vy: float, vx: float = 0.0):
    state = water_state(tmp_path, feet=300.0)
    state.camera = CameraRig(
        cam_y_fp=464 << 16, speed_fp=0, cam_x=140
    )  # the bottom pin
    thief = Thief(0, 0, 300, 200, spawned=True)
    thief.x, thief.y = 300, int(y)
    thief.x16, thief.y16 = 300 << 16, round(y * ONE)
    thief.vx16, thief.vy16 = round(vx * ONE), round(vy * ONE)
    state.entities.thieves.append(thief)
    return state, thief


def _tick(state) -> None:
    step_thieves(state)
    step_water(state, Input())
    state.tick_count += 1


def test_known_answers_splash_tick_12_limit_tick_19_then_half_a_pixel(
    tmp_path: Path,
) -> None:
    state, t = _world_with_thief(tmp_path, 640.0, 1.0)
    water = state.entities.water
    first_splash = limit = None
    track = []
    for n in range(1, 41):
        before = water.n_splashes
        _tick(state)
        if water.n_splashes > before and first_splash is None:
            first_splash = n
        if limit is None and t.vy16 == ONE // 2 and t.y >= S + 32:
            limit = n
        track.append(t.y16 / ONE)
    assert first_splash == 12
    assert limit == 19
    assert track[11] == 668.5  # y after the splash tick
    steps = [round(b - a, 3) for a, b in itertools.pairwise(track[18:])]
    assert steps == [0.5] * 21
    assert t.vx16 == 0


def test_the_limit_clears_vx(tmp_path: Path) -> None:
    state, t = _world_with_thief(tmp_path, 702.0, 1.0, vx=2.0)
    step_water(state, Input())
    assert (t.vx16, t.vy16) == (0, ONE // 2)


def test_no_limit_at_s_plus_31(tmp_path: Path) -> None:
    state, t = _world_with_thief(
        tmp_path, 700.0, 1.0
    )  # next y 701 = S + 32 is not > S + 32
    step_water(state, Input())
    assert t.vy16 == ONE


def test_pit_release_86_ticks_after_s_plus_32(tmp_path: Path) -> None:
    state, t = _world_with_thief(tmp_path, 640.0, 1.0)
    for _ in range(19):
        _tick(state)
    assert t.y >= S + 32 and t.y16 / ONE == 701.75
    n = 0
    while t.spawned and n < 200:
        _tick(state)
        n += 1
    # integer y > 744 (height - 240 + 0x118) means y16 >= 745: 701.75 + 0.5 k first at k = 87
    # [derived] (the doc's "86 ticks" counts from y 701 to 744 and rounds)
    assert t.removed and n == 87


def test_a_thief_far_from_the_water_is_untouched(tmp_path: Path) -> None:
    state, t = _world_with_thief(tmp_path, 300.0, 1.0, vx=2.0)
    step_water(state, Input())
    assert (t.vx16, t.vy16) == (2 * ONE, ONE)
    assert state.entities.water.n_splashes == 0


def test_an_unspawned_or_clinging_thief_is_ignored(tmp_path: Path) -> None:
    state, t = _world_with_thief(tmp_path, 702.0, 1.0)
    t.spawned = False
    step_water(state, Input())
    assert t.vy16 == ONE
    t.spawned, t.clinging = True, True
    step_water(state, Input())
    assert t.vy16 == ONE
