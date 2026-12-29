"""FL108 FIN-SPARKLE: the ``Finish`` lift's ``STE1``-``STE4`` sparkle column (§2.50.c).

Synthetic fixtures only.  The corner lives 47 / 49 / 40 / 56 are the doc's known answers.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.confetti import MsvcRand
from lomax_modern.engine.finish import (
    SPARK_SEED,
    draw_finish_sparkles,
    spawn_spark,
    step_sparks,
)
from lomax_modern.engine.render import Framebuffer
from lomax_modern.engine.state import capture, restore
from tests.fixtures.finish import (
    LIFT_X,
    LIFT_Y,
    POSE_LAYERS,
    asym_clip,
    finish_state,
    with_clips,
)


def _script(*draws: int):
    it = iter(draws)
    return lambda: next(it)


@pytest.fixture
def state(tmp_path: Path):
    return finish_state(tmp_path)


def _lifespan(state, y_draw: int, vy_draw: int) -> int:
    lift = state.entities.finishes[0]
    lift.sparks.clear()
    spawn_spark(lift, _script(0, 64, y_draw, vy_draw))
    n = 0
    while lift.sparks:
        step_sparks(lift)
        n += 1
        assert n < 200
    return n - 1  # the last update only releases it


@pytest.mark.parametrize(
    ("y_draw", "vy_draw", "life"),
    [(0, 0, 47), (31, 31, 49), (0, 31, 40), (31, 0, 56)],
)
def test_corner_lives_are_47_49_40_56(state, y_draw, vy_draw, life) -> None:
    assert _lifespan(state, y_draw, vy_draw) == life


def test_spawn_uses_the_four_draws_in_order(state) -> None:
    lift = state.entities.finishes[0]
    # clip = 6 & 3, x = lift x + (0x15 & 0x7F) - 64, y = lift y + (0x23 & 0x1F) + 64,
    # vy = -0.25 - (0x3F & 0x1F) / 64
    spawn_spark(lift, _script(6, 0x15, 0x23, 0x3F))
    s = lift.sparks[0]
    assert s.clip == 2
    assert s.x16 == (LIFT_X + 0x15 - 64) << 16
    assert s.y16 == (LIFT_Y + 3 + 64) << 16
    assert s.vy16 == -0x4000 - (31 << 10)


def test_children_home_in_on_the_lift_and_decelerate(state) -> None:
    lift = state.entities.finishes[0]
    spawn_spark(lift, _script(0, 0, 0, 0))  # x = lift x - 64
    s = lift.sparks[0]
    step_sparks(lift)
    assert s.vx16 == 64 * 2048  # (lift x - x) * 2048
    assert s.x16 == ((LIFT_X - 64) << 16) + 64 * 2048
    assert s.vy16 == -0x4000 - 0x1000  # -0.25 then -1/16
    assert s.y16 == ((LIFT_Y + 64) << 16) + s.vy16


def test_one_spawn_every_fourth_tick_with_four_draws_each(state) -> None:
    lift = state.entities.finishes[0]
    ref = MsvcRand(SPARK_SEED)
    counts = []
    for _ in range(12):
        state.tick(Input())
        counts.append(len(lift.sparks))
    assert counts[:3] == [0, 0, 0]
    assert counts[3] == 1 and counts[7] == 2 and counts[11] == 3
    for _ in range(12):
        ref()
    assert lift.rand.state == ref.state


def test_about_twelve_alive_in_the_steady_state(state) -> None:
    lift = state.entities.finishes[0]
    for _ in range(300):
        state.tick(Input())
    assert 10 <= len(lift.sparks) <= 14


def test_the_column_is_there_before_the_launch(state) -> None:
    for _ in range(8):
        state.tick(Input())
    assert not state.entities.finishes[0].launched
    assert len(state.entities.finishes[0].sparks) == 2


def test_no_lift_no_sparkles(tmp_path: Path) -> None:
    from tests.fixtures.water import water_state

    s = water_state(tmp_path)
    for _ in range(8):
        s.tick(Input())
    fb = Framebuffer(64, 64)
    draw_finish_sparkles(fb, s, lambda slot: None, 0, 0)  # must not raise


def test_snapshot_round_trip_keeps_the_column(state) -> None:
    for _ in range(30):
        state.tick(Input())
    lift = state.entities.finishes[0]
    snap = capture(state)
    before = (
        lift.rand.state,
        lift.ticks,
        [(s.x16, s.y16, s.vy16, s.clip, s.pos) for s in lift.sparks],
    )
    for _ in range(20):
        state.tick(Input())
    restore(state, snap)
    lift = state.entities.finishes[0]
    after = (
        lift.rand.state,
        lift.ticks,
        [(s.x16, s.y16, s.vy16, s.clip, s.pos) for s in lift.sparks],
    )
    assert before == after


# --- the draw ----------------------------------------------------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):
        return (self.slot or 0) * 1000 + i


def _painted(fb: Framebuffer) -> dict[tuple[int, int], int]:
    return {
        (x, y): fb.pixel(x, y)
        for y in range(fb.height)
        for x in range(fb.width)
        if fb.pixel(x, y) != 0
    }


def _one_spark_state(tmp_path: Path, y_offset: int):
    state = with_clips(
        finish_state(tmp_path),
        STE1=asym_clip(),
        STE2=asym_clip(),
        STE3=asym_clip(),
        STE4=asym_clip(),
    )
    lift = state.entities.finishes[0]
    spawn_spark(lift, _script(1, 64, 0, 0))
    s = lift.sparks[0]
    s.y16 = (LIFT_Y + y_offset) << 16
    return state, s


def test_every_layer_goes_through_its_own_slot(tmp_path: Path) -> None:
    state, _s = _one_spark_state(tmp_path, 40)  # well under the cut line
    cam_x, cam_y = LIFT_X - 60, LIFT_Y - 50
    fb = Framebuffer(120, 100)
    draw_finish_sparkles(fb, state, lambda slot: _Pal(slot), cam_x, cam_y)
    ox, oy = LIFT_X - cam_x, LIFT_Y + 40 - cam_y
    want = {}
    for dx, dy, w, h, slot, px in POSE_LAYERS:
        for row in range(h):
            for col in range(w):
                if px[row * w + col]:
                    want[(ox + dx + col, oy + dy + row)] = (
                        slot * 1000 + px[row * w + col]
                    )
    assert _painted(fb) == want
    assert {v // 1000 for v in want.values()} == {3, 5, 7}


def test_rows_above_lift_y_minus_8_are_cut(tmp_path: Path) -> None:
    # layer 0 occupies rows -8 .. -5 around the origin; put the origin at lift y - 4: its rows
    # land on lift y - 12 .. lift y - 9, all above the line lift y - 8
    state, _s = _one_spark_state(tmp_path, -4)
    cam_x, cam_y = LIFT_X - 60, LIFT_Y - 50
    fb = Framebuffer(120, 100)
    draw_finish_sparkles(fb, state, lambda slot: _Pal(slot), cam_x, cam_y)
    line = LIFT_Y - 8 - cam_y
    assert all(y >= line for (_x, y) in _painted(fb))
    assert _painted(fb)  # the lower layers still show
