"""LV-13b: the ``Bridge`` portal (§2.57.d, K5, K6).  Synthetic placements only.

The world is the two-plane fixture of ``test_planes`` (plane 0 floor, plane 1 floor, a ``Bridge``
placement in plane 0).  The known answers of §2.57.h K5/K6 are on the counter, the window and the
reversal; the real 2.0 / 2.1 / 4.0 placements are only *positions* here (no game data).
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.anim_nmy import PLACEMENT_ROLES, placement_role
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import bridge as br
from lomax_modern.engine.contact import hero_hurtable
from lomax_modern.engine.level import PLACEMENT_IDLE_CLIPS
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.fixtures.synth import backdrop_world
from tests.unit import test_planes as tp

UP, DOWN = Input(up=True), Input(down=True)


def _world(tmp_path: Path, flags: int = 0) -> Path:
    plane0 = tp._plane0()
    plane0["gnmy"] = [
        g if g[0] != tp.BRIDGE else (tp.BRIDGE, 200, tp.SURF0, flags, (0,), None)
        for g in plane0["gnmy"]
    ]
    out = tmp_path / "TWO.WLD"
    out.write_bytes(
        backdrop_world([plane0, tp._plane1(), tp._plane2()], records=tp.RECORDS)
    )
    return out


@pytest.fixture
def state(tmp_path: Path):
    s = new_game_state(
        load_level(_world(tmp_path), playfield=0, backdrop_planes=(1, 2))
    )
    tp._settle(s)
    return s


def _stand(state, dx=0, dy=0):
    """Put the (grounded) hero's feet at the bridge + (dx, dy), then make him grounded."""
    b = (
        state.entities.bridges[0]
        if state.player.plane == 0
        else state.dormant[0].entities.bridges[0]
    )
    p = state.player
    p.x = b.x + dx - p.width / 2
    p.y = b.y + dy - p.height
    p.on_ground = True
    return b


def _ticks(state, n, inp=None):
    inp = inp or Input()
    for _ in range(n):
        state.tick(inp)


# --- the placements ---------------------------------------------------------------------------


def test_role_and_marker_clip() -> None:
    assert PLACEMENT_ROLES["Brid"] == "bridge" and placement_role("Bridge") == "bridge"
    assert (
        placement_role("Bret") == "other"
    )  # the next handler in the image is a different name
    assert PLACEMENT_IDLE_CLIPS["Brid"] == ("EINS",)


def _fake_level(placements):
    gnmy = [
        SimpleNamespace(name="Bridge", x=x, y=y, flags=f, params=p)
        for x, y, f, p in placements
    ]
    return SimpleNamespace(gnmy=gnmy, playfield=0)


def test_object_y_is_the_placement_minus_four_and_flag_bit_zero_is_no_tween() -> None:
    # 2.0 plane 0, the ten real positions (§2.57.b); \* = flags 1
    pos = [(330, 256, 0), (665, 288, 0), (1100, 224, 1), (2110, 256, 0), (2447, 224, 0),
           (2957, 256, 1), (3461, 256, 1), (3866, 192, 0), (4394, 224, 0), (1633, 256, 1)]  # fmt: skip
    bridges = br.new_bridges(_fake_level([(x, y, f, (0, 0, 0)) for x, y, f in pos]))
    assert [(b.x, b.y) for b in bridges] == [(x, y - 4) for x, y, _ in pos]
    assert [b.tween for b in bridges] == [not f for _, _, f in pos]
    assert [b.index for b in bridges] == list(range(10)) and {
        b.plane for b in bridges
    } == {0}


def test_model_offset_is_a_signed_word_nine_bridges_of_the_2_1_chain() -> None:
    offsets = [
        0,
        -16,
        -32,
        -47,
        -64,
        -78,
        -91,
        -108,
        0,
    ]  # §2.57.b: rooms 2..9 (nine objects)
    level = _fake_level(
        [(100 + i, 200, 0, (o & 0xFFFF, 0, 0)) for i, o in enumerate(offsets)]
    )
    assert [b.model_dy for b in br.new_bridges(level)] == offsets


# --- K5: the window and the counter -----------------------------------------------------------


@pytest.mark.parametrize(
    ("dx", "dy", "starts"),
    [(0, 0, True), (7, 0, True), (-7, 0, True), (8, 0, False), (-8, 0, False),
     (0, 9, True), (0, -9, True), (0, 10, False), (0, -10, False)],
)  # fmt: skip
def test_k5_window_is_strict(state, dx, dy, starts) -> None:
    _stand(state, dx, dy)
    state.tick(UP)
    assert (state.crossing is not None) is starts


def test_k5_needs_a_fresh_up_press_not_a_held_key(state) -> None:
    state.prev_up_raw = True
    _stand(state)
    state.tick(UP)
    assert state.crossing is None
    state.tick(Input())
    state.tick(UP)  # released, then pressed
    assert state.crossing is not None


def test_k5_airborne_or_locked_hero_does_not_start(state) -> None:
    _stand(state)
    state.player.on_ground = False
    state.player.vy = -1.0
    br.step_bridges(state, UP, True, False)
    assert state.crossing is None
    _stand(state)
    state.exit_run = object()
    br.step_bridges(state, UP, True, False)
    assert state.crossing is None


def test_k5_first_update_changes_plane_keeps_xy_and_freezes(state) -> None:
    b = _stand(state)
    x, y = state.player.x, state.player.y
    state.tick(UP)
    cr = state.crossing
    assert state.player.plane == 1 and cr.plane == 0 and (cr.c, cr.d) == (998, -2)
    assert (state.player.x, state.player.y) == (x, y)
    assert (
        b is state.dormant[0].entities.bridges[0]
    )  # the object stays in the plane left behind
    assert br.freeze_word(state) == 998 and not hero_hurtable(state)
    assert select_clip(state.player)[0] == "IN"


def test_k5_the_crossing_is_125_updates_and_the_hero_is_free_in_the_last(state) -> None:
    _stand(state)
    state.tick(UP)
    for k in range(2, 125):
        state.tick(Input())
        assert state.crossing is not None, k
    assert state.crossing.c == 1000 - 2 * 124
    state.tick(Input())  # update 125: counter 750, freeze cleared in the same update
    assert state.crossing is None and br.freeze_word(state) == 0
    assert state.player.plane == 1 and state.player.door_clip == ""
    assert select_clip(state.player)[0] != "IN"


def test_k5_the_frozen_hero_does_not_move_and_ignores_input(state) -> None:
    _stand(state)
    state.tick(UP)
    x = state.player.x
    _ticks(state, 30, Input(right=True, jump=True, up=True))
    assert state.player.x == x and state.crossing is not None


def test_k5_blit_word_known_answers() -> None:
    cases = {
        1000: 0,
        980: 6,
        920: 24,
        900: 24,
        830: 24,
        808: 16,
        800: 15,
        770: 6,
        750: 0,
    }
    for c, shift in cases.items():
        assert br.blit_shift(c) == shift, c


def test_k5_camera_offset_known_answers() -> None:
    assert br.camera_offset(942, 0) == 0 and br.camera_offset(808, 0) == -335
    assert br.camera_offset(942, 40) == 40 and br.camera_offset(808, 40) == -295


def test_k5_camera_offset_is_computed_only_with_the_tween(tmp_path: Path) -> None:
    for flags, tween in ((0, True), (1, False)):
        s = new_game_state(
            load_level(_world(tmp_path, flags), playfield=0, backdrop_planes=(1, 2))
        )
        tp._settle(s)
        _stand(s)
        s.tick(UP)
        _ticks(s, 100)
        assert (s.crossing.cam_offset < 0) is tween
        assert s.crossing.tween is tween


# --- the way back, K6 ---------------------------------------------------------------------------


def _across(state):
    _stand(state)
    state.tick(UP)
    _ticks(state, 124)
    assert state.crossing is None and state.player.plane == 1


def test_out_with_a_fresh_down_press_in_plane_one(state) -> None:
    _across(state)
    _stand(state)
    state.tick(DOWN)
    cr = state.crossing
    assert state.player.plane == 0 and (cr.c, cr.d) == (752, 2) and cr.clip == "OUT"
    assert select_clip(state.player)[0] == "OUT"
    _ticks(state, 124)
    assert state.crossing is None and state.player.plane == 0


def test_out_needs_the_hero_in_plane_one(state) -> None:
    _stand(state)
    state.tick(DOWN)
    assert state.crossing is None and state.player.plane == 0


def test_k6_down_held_reverses_an_in(state) -> None:
    _stand(state)
    state.tick(UP)
    _ticks(state, 49)  # 998 - 2 * 49 = 900
    assert state.crossing.c == 900 and state.player.plane == 1
    state.tick(
        DOWN
    )  # held: plane := P, clip OUT, d := +2 (the counter moved first: 898)
    cr = state.crossing
    assert state.player.plane == 0 and cr.d == 2 and cr.clip == "OUT" and cr.c == 898
    assert state.player.door_clip == "OUT"
    ticks = 0
    while state.crossing is not None:
        state.tick(Input())
        ticks += 1
    assert (
        ticks == (1000 - 898) // 2 and state.player.plane == 0
    )  # ends at 1000, in plane P


def test_k6_up_held_reverses_an_out_again(state) -> None:
    _across(state)
    _stand(state)
    state.tick(DOWN)
    _ticks(state, 20)
    state.tick(UP)
    cr = state.crossing
    assert state.player.plane == 1 and cr.d == -2 and cr.clip == "IN"
    ticks = 0
    while state.crossing is not None:
        state.tick(Input())
        ticks += 1
    assert state.player.plane == 1 and state.crossing is None


def test_k6_with_the_lock_neither_key_does_anything(state) -> None:
    _stand(state)
    state.tick(UP)
    state.exit_run = object()
    c = state.crossing.c
    br.step_bridges(state, DOWN, False, False)
    assert (
        state.player.plane == 1 and state.crossing.d == -2 and state.crossing.c == c - 2
    )


def test_the_crossing_ends_a_spin(state) -> None:
    _stand(state)
    state.player.spin_ground = 5
    state.player.spin_phase = 600
    state.tick(UP)
    assert not state.player.spin_active and state.player.spin_phase == 0


# --- state: snapshot and respawn -----------------------------------------------------------------


def test_snapshot_round_trip_mid_crossing(state) -> None:
    _stand(state)
    state.tick(UP)
    _ticks(state, 10)
    snap = capture(state)
    assert snap.crossing and snap.crossing[0] == 0 and snap.crossing[2] == -2
    blob = json.loads(json.dumps(snap.to_dict()))
    restore(state, Snapshot.from_dict(blob))
    assert state.crossing.c == 998 - 20 and state.player.door_clip == "IN"
    _ticks(state, 114)
    assert state.crossing is None and state.player.plane == 1


def test_a_snapshot_without_a_crossing_has_no_new_keys(state) -> None:
    data = capture(state).to_dict()
    assert (
        "crossing" not in data
        and "prev_up_raw" not in data
        and "prev_down_raw" not in data
    )


def test_restoring_over_a_crossing_clears_it(state) -> None:
    quiet = capture(state)
    _stand(state)
    state.tick(UP)
    restore(state, quiet)
    assert state.crossing is None and state.player.door_clip == ""
    assert state.player.plane == 0


def test_a_respawn_ends_a_crossing(state) -> None:
    _stand(state)
    state.tick(UP)
    state.respawn()
    assert state.crossing is None and state.player.door_clip == ""


# --- the transition stand-in ---------------------------------------------------------------------


def test_dim_follows_the_blit_word_and_is_off_outside_a_crossing(state) -> None:
    assert br.crossing_dim(state) == 0
    _stand(state)
    state.tick(UP)
    assert br.crossing_dim(state) == br.blit_shift(998) == 0
    _ticks(state, 40)
    assert br.crossing_dim(state) == br.blit_shift(state.crossing.c) > 0
