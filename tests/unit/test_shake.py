"""FL97 (§2.46.d C): the landing shake — a draw-time, vertical-only offset.  Synthetic only."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.render import (
    camera,
    pose_origin,
    render_tiles,
    shaken_camera,
)
from lomax_modern.engine.state import CAM_MIN_Y, Snapshot, capture, restore
from tests.fixtures.synth import backdrop_world, main_world_with_clips
from tests.unit import test_rope_hang_art as art


def _state(tmp_path: Path, *, clips=(), spawn=(64.0, 64.0)):
    if clips:
        (tmp_path / "MAIN.WLD").write_bytes(
            main_world_with_clips(clips, art._sprites())
        )
    (tmp_path / "D.WLD").write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    level = load_level(tmp_path / "D.WLD")
    return level, new_game_state(level, spawn_x=spawn[0], spawn_y=spawn[1])


class _Rand:
    """A fake ``rand()``: returns a fixed value and counts the draws."""

    def __init__(self, value: int = 0) -> None:
        self.value, self.draws = value, 0

    def __call__(self) -> int:
        self.draws += 1
        return self.value


def _step(state, tick: int) -> int:
    state.tick_count = tick
    state._step_shake()
    return state.shake_y


def test_default_frame_is_exactly_the_unshaken_camera(tmp_path):
    level, state = _state(tmp_path)
    assert state.shake_y == 0
    assert shaken_camera(level, state, 320, 240) == camera(
        level, state.player, 320, 240, state.camera
    )


def test_offset_at_ten_is_two_to_four_pixels(tmp_path):
    _, state = _state(tmp_path)
    for bits, want in ((0, 2), (15, 4), (0x30, 2), (0x3F, 4)):  # only rand & 15 counts
        state.shake, state.rand = 10, _Rand(bits)
        assert _step(state, 0) == want  # tick 0: even, bit 2 clear -> positive
    state.shake, state.rand = 10, _Rand(15)
    assert _step(state, 2) == -4 and state.shake == 9  # bit 2 set: negated, decremented


@pytest.mark.parametrize("counter", [1, 2])
def test_counter_two_or_less_gives_no_offset(tmp_path, counter):
    _, state = _state(tmp_path)
    for value in (0, 15):
        state.shake, state.rand = counter, _Rand(value)
        assert _step(state, 0) == 0


def test_sign_pattern_over_four_ticks_is_plus_plus_minus_minus(tmp_path):
    _, state = _state(tmp_path)
    state.shake = 10
    rands = iter([0, 15])  # A from the first even tick, B from the second
    state.rand = lambda: next(rands)
    seen = [_step(state, t) for t in range(4)]
    assert seen == [2, 2, -4, -4]  # +A, +A, -B, -B; odd ticks draw nothing
    assert state.shake == 9


def test_counter_reaches_zero_after_ten_decrements_and_the_offset_clears(tmp_path):
    _, state = _state(tmp_path)
    state.shake, state.rand = 10, _Rand(7)
    decrements = 0
    for t in range(80):
        before = state.shake
        _step(state, t)
        decrements += before - state.shake
        if state.shake == 0:
            break
    assert decrements == 10
    _step(state, t + 1)
    assert state.shake_y == 0
    draws = state.rand.draws
    for k in range(2, 12):
        assert _step(state, t + k) == 0
    assert state.rand.draws == draws  # never draws while the counter is 0


@pytest.mark.parametrize("start", [0, 1, 2, 3])
def test_duration_is_36_plus_w_ticks(tmp_path, start):
    _, state = _state(tmp_path)
    state.shake, state.rand = 10, _Rand(3)
    t = start
    while True:
        before = state.shake
        _step(state, t)
        if before == 1 and state.shake == 0:  # the tenth decrement
            break
        t += 1
    w = (2 - start) % 4  # ticks until tick_count = 2 mod 4
    assert t - start == 36 + w


def test_horizontal_is_unchanged_and_vertical_follows_the_offset(tmp_path):
    level, state = _state(tmp_path, spawn=(200.0, 200.0))
    x, y = camera(level, state.player, 320, 240, state.camera)
    for dy in (-4, -1, 3, 4):
        state.shake_y = dy
        assert shaken_camera(level, state, 320, 240) == (x, y + dy)


def test_clamp_at_the_top_and_the_bottom(tmp_path):
    level, state = _state(tmp_path)
    _x, y = camera(level, state.player, 320, 240, state.camera)
    assert y == CAM_MIN_Y
    state.shake_y = -4
    assert shaken_camera(level, state, 320, 240)[1] == CAM_MIN_Y
    state.camera.cam_y_fp = (
        level.height_px - 240 - 1
    ) << 16  # one above the bottom stop
    state.shake_y = 4
    assert shaken_camera(level, state, 320, 240)[1] == level.height_px - 240
    assert shaken_camera(level, state, 320, 100000)[1] == 0  # a short level clamps at 0


def test_camera_rig_state_is_identical_with_and_without_the_shake(tmp_path):
    outcomes = []  # two fresh worlds so the runs cannot share state
    for shaking in (False, True):
        d = tmp_path / ("s" if shaking else "n")
        d.mkdir()
        _, state = _state(d, spawn=(64.0, 40.0))
        if shaking:
            state.shake = 10
        rig = []
        for _ in range(80):
            state.tick(Input())
            rig.append(
                (state.camera.cam_y_fp, state.camera.speed_fp, state.camera.cam_x)
            )
        outcomes.append((rig, state))
    assert outcomes[0][0] == outcomes[1][0]
    assert outcomes[0][1].shake == 0 and outcomes[1][1].shake == 0  # it ran out
    assert outcomes[1][1].shake_y == 0 and outcomes[0][1].shake_y == 0


def test_tick_applies_the_shake_after_the_camera_pass(tmp_path):
    _, state = _state(tmp_path)
    state.shake, state.rand = 10, _Rand(0)
    state.tick(Input())  # tick_count 0
    assert state.shake_y == 2 and state.shake == 10
    state.tick(Input())
    state.tick(Input())  # tick_count 2: negated, decremented
    assert state.shake_y == -2 and state.shake == 9


def _hud_level(tmp_path):
    clips = (("STA1", (art._body(1),)),)
    level, state = _state(tmp_path, clips=clips)

    class Hud:
        def draw(self, fb, st, palette):
            fb.fill_rect(10, 10, 5, 3, 0xFFFF)  # screen space, fixed position

    return dataclasses.replace(level, hud=Hud()), state


def test_hud_is_unshaken_while_the_world_moves(tmp_path):
    level, state = _hud_level(tmp_path)
    state.player.on_ground = True
    still = render_tiles(level, state)
    state.shake_y = 4
    shaken = render_tiles(level, state)
    w = still.width

    def hud(frame):
        return [frame.pixels[(10 + r) * w + 10 : (10 + r) * w + 15] for r in range(3)]

    assert hud(still) == hud(shaken) == [[0xFFFF] * 5] * 3
    assert still.pixels != shaken.pixels  # the hero body moved up by 4 rows
    ox, oy = pose_origin(state.player)
    assert (oy - 16) * w + ox != 0  # sanity: the body is on screen


def test_snapshot_round_trip_keeps_shake_y(tmp_path):
    _, state = _state(tmp_path)
    state.shake, state.shake_y = 6, -3
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    state.shake, state.shake_y = 0, 0
    restore(state, snap)
    assert (state.shake, state.shake_y) == (6, -3)
    old = capture(state).to_dict()
    del old["shake_y"]
    assert Snapshot.from_dict(old).shake_y == 0  # old saves still load
