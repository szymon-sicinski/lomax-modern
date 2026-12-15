"""S0-08: the Seesaw tree in a synthetic world: placements, wake / despawn, the object pass,
snapshots, the report and the widescreen window.  Synthetic fixtures only (no game bytes)."""

from __future__ import annotations

import json

from lomax_modern.engine import Input, new_game_state
from lomax_modern.engine.seesaw import init_seesaw, seesaw_report
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore
from tests.fixtures.seesaw import TILE_FLOOR, seesaw_level

IDLE = Input()
SY = TILE_FLOOR - 30
NEAR = (1, 200, SY, 0x100, (), None)
FAR = (1, 900, SY, 0x100, (), None)


def _state(tmp_path, *placements):
    return new_game_state(seesaw_level(tmp_path, list(placements)))


def _put_hero(state, x: float, y: float | None = None) -> None:
    p = state.player
    p.x = x
    p.y = float(TILE_FLOOR - p.height) if y is None else y
    p.vx = p.vy = 0.0
    p.on_ground = True
    state.camera = CameraRig.snap(state.level, p, state.view_w)


def test_placement_becomes_a_seesaw_with_its_art(tmp_path):
    state = _state(tmp_path, NEAR, FAR)
    seesaws = state.entities.seesaws
    assert [(t.x, t.y, t.field, t.box) for t in seesaws] == [
        (200, SY, 1, (-89, -1, 84, 16)),
        (900, SY, 1, (-89, -1, 84, 16)),
    ]
    assert all((t.s, t.vel, t.tgt, t.t8c, t.t90) == (0, 50, 50, 0, 0) for t in seesaws)
    assert not any(t.spawned for t in seesaws)
    assert "Seesaw tree" not in {e.name for e in state.level.placement_report.missing}


def test_a_world_without_seesaws_has_none_and_no_report(tmp_path):
    state = _state(tmp_path)
    assert state.entities.seesaws == [] and seesaw_report(state) == ""


def _tick_until(state, t, spawned: bool, limit: int = 4) -> int:
    """Tick until ``t.spawned == spawned``; returns the updates ``t`` had (ticks since spawn)."""
    for _ in range(limit):
        state.tick(IDLE)
        if t.spawned == spawned:
            return 1
    raise AssertionError(f"spawned never became {spawned}")


def test_the_wake_window_spawns_and_the_despawn_reruns_the_init(tmp_path):
    state = _state(tmp_path, NEAR, FAR)
    near, far = state.entities.seesaws
    _tick_until(state, near, True)  # field 1: window (160, 110)
    assert not far.spawned
    # the init ran, then the first update: [s, vel, tgt, t8c, t90] of tick 1 (§2.40.h S1)
    assert (near.s, near.vel, near.tgt, near.t8c, near.t90) == (50, 50, 50, 0, 29)
    assert [e.id for e in state.sounds].count(
        0x47
    ) == 1  # the creak of the first update
    near.s, near.vel, near.tgt = 900, -30, -50
    _put_hero(state, 880.0)  # the camera leaves the near seesaw and reaches the far one
    _tick_until(state, near, False, limit=6)
    _tick_until(state, far, True)
    near.s, near.vel = 777, -30  # whatever it was, the next spawn re-runs the init
    _put_hero(state, 64.0)
    _tick_until(state, near, True, limit=8)
    assert (near.s, near.vel, near.tgt, near.t8c, near.t90) == (50, 50, 50, 0, 29)


def test_the_window_is_the_logic_view_not_a_literal_320(tmp_path):
    for view_w, spawns in ((320, False), (640, True)):
        state = _state(tmp_path, (1, 700, SY, 0x100, (), None))
        state.view_w = view_w
        _put_hero(state, 64.0)
        for _ in range(4):
            state.tick(IDLE)
        assert state.entities.seesaws[0].spawned is spawns, view_w


def test_a_hero_standing_on_the_seesaw_rides_it_in_the_object_pass(tmp_path):
    state = _state(tmp_path, NEAR)
    t = state.entities.seesaws[0]
    for _ in range(4):
        state.tick(IDLE)
    assert t.spawned
    init_seesaw(t)
    _put_hero(state, t.x + 40.0, t.y - 1 - state.player.height)
    for _ in range(30):
        state.tick(IDLE)
    assert t.rides > 0 and t.s != 0
    assert seesaw_report(state).startswith("seesaws: 1 placements, 1 spawned")


def test_snapshot_round_trip_and_json_and_old_saves(tmp_path):
    state = _state(tmp_path, NEAR)
    t = state.entities.seesaws[0]
    t.spawned = True
    t.s, t.vel, t.tgt, t.t8c, t.t90, t.rides = -4000, -30, -50, 7, 12, 5
    data = json.loads(json.dumps(capture(state).to_dict()))
    snap = Snapshot.from_dict(data)
    t.s = t.vel = t.t8c = 0
    t.spawned = False
    restore(state, snap)
    t = state.entities.seesaws[0]
    assert t.spawned
    assert (t.s, t.vel, t.tgt, t.t8c, t.t90, t.rides) == (-4000, -30, -50, 7, 12, 5)
    del data["seesaws"]  # a save from before S0-08
    old = Snapshot.from_dict(data)
    assert old.seesaws == ()
    restore(state, old)
    assert (state.entities.seesaws[0].s, state.entities.seesaws[0].vel) == (0, 50)


def test_the_report_names_every_unverified_rule(tmp_path):
    state = _state(tmp_path, NEAR)
    text = seesaw_report(state)
    assert text.startswith("seesaws: 1 placements, 0 spawned, 0 ride ticks")
    for needle in (
        "[H]",
        "wake phase",
        "rotation pivot",
        "sign",
        "nearest-neighbour",
        "drops him",
    ):
        assert needle in text, needle
