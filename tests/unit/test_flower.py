"""LV-09: ``Flower`` against the known answers K6-K9 of docs/file-formats.md §2.56.h.  Synthetic
fixtures only (no game bytes): the numbers of the section are used as parameters and as the
expected values; the sine table is the formula table of :mod:`tests.fixtures.lv08` (the real
table's rounding can differ by 1 px at a few ticks, which the assertions that touch it allow)."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from lomax_modern.engine import new_game_state
from lomax_modern.engine.entities import Input
from lomax_modern.engine.flower import (
    _step,
    flower_cb,
    flower_draw_sprites,
    flower_head_rot,
    flower_position,
    flower_report,
    flower_stalk,
    new_flowers,
    spawn_by_generator,
)
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.fixtures.lv08 import TABLE
from tests.fixtures.lv09 import SMALL_BOX, FlowerSim, flower, lv09_level

RIGHT = (96, 30)  # 1.2 #5
LEFT = (96, -40)  # 1.2 #6's lean, as a parameter of a synthetic fixture
FRAIL = (64, 20)  # 1.2 #71


def _landed(params=RIGHT, *, relx=0, vx=0.0, flags=0x0, box=None) -> FlowerSim:
    """The landing of K6: idle for 4 ticks, the hero lands on tick 5."""
    kw = {"box": box} if box else {}
    sim = FlowerSim(flower(params=params, flags=flags, **kw))
    sim.run(4)
    sim.tick(relx, vx=vx)
    return sim


def test_k6_init_and_the_idle_flicker() -> None:
    f = flower()
    assert (f.s, f.u, f.a, f.base, f.on, f.pivot) == (0, 0, 3, 480, 0, (1162, 705))
    sim = FlowerSim(f)
    sim.run(4)
    assert sim.log == [  # (theta, s, u, x, y, claimed): the head does not visibly move
        (483, 3, 3, 1179, 611, False),
        (480, 0, -3, 1179, 611, False),
        (483, 3, 3, 1179, 611, False),
        (480, 0, -3, 1179, 611, False),
    ]
    assert sim.sounds == []


def test_k6_the_landing_and_the_sway() -> None:
    sim = _landed()
    assert sim.log[4] == (483, 3, 60, 1179, 611, True)  # tick 5: claimed, u 60
    assert sim.surface == 608 and sim.f.on == 1
    sim.run(55, 0)
    known = {
        6: (537, 57, 54, 1181, 612),
        7: (588, 108, 51, 1183, 612),
        8: (636, 156, 48, 1185, 612),
        9: (681, 201, 45, 1187, 613),
        10: (723, 243, 42, 1188, 613),
        20: (978, 498, 12, 1197, 616),
        40: (588, 108, -48, 1183, 612),
        60: (-33, -513, -3, 1161, 610),
    }
    for tick, row in known.items():
        assert sim.log[tick - 1][:5] == row, tick
    assert max(s for _t, s, *_ in sim.log) == 516  # the first peak, around tick 23


def test_k6_sound_requests_ticks_6_to_8_then_a_burst_at_each_pass() -> None:
    sim = _landed()
    sim.run(100, 0)
    ticks = [t for t, *_ in sim.sounds]
    assert ticks[:3] == [6, 7, 8]  # right after the landing at tick 5
    assert {sid for _t, sid, _lock in sim.sounds} == {0x51}
    assert {lock for _t, _sid, lock in sim.sounds} == {
        15
    }  # the retrigger lock of §2.56.e
    assert 39 in ticks and 40 in ticks  # the next pass through the middle
    assert not any(9 <= t <= 38 for t in ticks)  # |s| >= 160 in between
    assert sim.sounds[0][0] == 6 and 5 not in ticks  # not on the landing tick


def test_k6_at_rest_from_tick_231_whether_the_hero_stays_or_leaves() -> None:
    stays = _landed()
    stays.run(300, 0)
    leaves = _landed()
    leaves.run(35, 0)  # the hero leaves at tick 40
    leaves.run(260, None)
    for sim in (stays, leaves):
        assert all(abs(s) <= 3 for _t, s, *_ in sim.log[230:]), sim
        assert max(abs(s) for _t, s, *_ in sim.log[:230]) > 400
    assert not any(t >= 231 for t, *_ in stays.sounds)  # silent once it rests


@pytest.mark.parametrize(
    "relx, tick5, tick20",
    [(-25, 603, 603), (0, 608, 613), (25, 613, 623)],
)
def test_k6_surfaces_tilt_toward_the_lean(relx, tick5, tick20) -> None:
    sim = _landed(relx=relx)
    assert sim.surface == tick5
    sim.run(15, relx)
    assert sim.surface == tick20


def test_the_callback_has_the_sign_of_the_lean_opposite_to_swing() -> None:
    f = flower()
    f.theta = 483  # idx 30
    assert [flower_cb(f, r) for r in (-25, 0, 25, 150)] == [-5, 0, 5, 30]
    f.theta = -483  # leaning left: the left side is lower
    assert [flower_cb(f, r) for r in (-25, 0, 25)] == [5, 0, -5]
    f.theta = 978
    assert [flower_cb(f, r) for r in (-25, 25)] == [
        -10,
        10,
    ]  # trunc(61 * -25 / 150) = -10
    f.theta = 7  # (7 + 7) >> 4 = 0
    assert flower_cb(f, 100) == 0


@pytest.mark.parametrize(
    "params, vx, u",
    [
        (RIGHT, 0.0, 60),
        (RIGHT, 1.0, 60),
        (RIGHT, 1.5, 60),
        (RIGHT, 2.0, 72),
        (RIGHT, 5.0, 99),
        (RIGHT, -1.0, -60),
        (RIGHT, -1.5, -60),
        (
            RIGHT,
            -2.0,
            -60,
        ),  # against the lean: the sum -28 -> the minimum, sign of the sum
        (LEFT, 0.0, -60),
        (LEFT, 2.0, 60),
        (LEFT, -2.0, -66),
    ],
)
def test_k7_the_landing_kick(params, vx, u) -> None:
    sim = _landed(params, vx=vx)
    assert sim.log[-1][2] == u and sim.f.on == 1


def test_k7_the_kick_saturates_and_is_a_multiple_of_the_step() -> None:
    assert (
        _landed(RIGHT, vx=9.0).log[-1][2] == 99
    )  # u 100 clipped, rounded to a multiple of 3
    assert _landed(LEFT, vx=-9.0).log[-1][2] == -99
    assert _landed(RIGHT, vx=3.0).log[-1][2] == 3 * (
        (int(3.0 * 65536) // 2560 + 23) // 3
    )


def test_k7_no_kick_when_the_stalk_leans_a_quarter_turn_or_more() -> None:
    sim = FlowerSim(flower(params=(96, 64)))  # base 1024: |theta| >= 1024
    sim.run(4)
    sim.tick(0, vx=2.0)
    assert (
        sim.f.on == 1 and sim.log[-1][2] == 3
    )  # the idle step only: a kick would be 60+


def test_a_second_landing_kicks_again_and_standing_does_not() -> None:
    sim = _landed()
    sim.run(2, 0)
    assert sim.log[-1][2] == 51  # K6: 54, 51 (no new kick while standing)
    sim.run(300, None)  # leaves and rests
    sim.tick(0)  # lands again: |s| small, the same kick
    assert sim.log[-1][2] == 60


def test_asymmetric_lean_and_position_mirror_for_a_negative_p1() -> None:
    right, left = (
        FlowerSim(flower(params=(96, 30))),
        FlowerSim(flower(params=(96, -30))),
    )
    right.run(1)
    left.run(1)
    assert (
        right.log[0][0] == 483 and left.log[0][0] == -477
    )  # base +-480, the step lands +3
    assert right.f.x > 1162 > left.f.x  # the head leans toward the sign of p1
    assert right.f.y == left.f.y == 611


# --- K8: the frail stalk ----------------------------------------------------------------------


def _frail(vx: float) -> FlowerSim:
    sim = FlowerSim(flower(1796, 627, FRAIL, flags=0x1))
    sim.run(4)
    sim.tick(0, vx=vx)
    return sim


def test_k8_init_and_the_landing() -> None:
    sim = _frail(0.0)
    f = sim.f
    assert (f.base, f.pivot, f.frail) == (320, (1796, 691), True)
    assert (
        sim.log[-1][:3] == (325, 5, 16) and sim.log[-1][5]
    )  # tick 5: theta 325, u 16, claimed
    sim.tick(0)
    assert sim.log[-1][:3] == (341, 21, 16) and sim.log[-1][3:5] == (
        1804,
        628,
    )  # tick 6
    sim.tick(0)
    assert sim.log[-1][0] == 357
    sim.run(43, 0)
    assert sim.log[49][0] == 1045 and sim.log[49][3:5] == (1820, 633)  # tick 50


@pytest.mark.parametrize(
    "vx, tip_tick, theta, pos",
    [
        (0.0, 105, 1925, (1838, 644)),
        (2.0, 105, 1925, (1838, 644)),
        (-2.0, 146, -1931, (1753, 644)),
    ],
)
def test_k8_the_frail_flower_tips_at_105_or_146(vx, tip_tick, theta, pos) -> None:
    sim = _frail(vx)
    sim.run(tip_tick - 5 - 1, 0)
    last = sim.log[-1]
    assert sim.n == tip_tick - 1 and last[5], "claimed one tick before the tip"
    assert abs(last[0]) <= 1920
    sim.tick(0)  # the tip
    assert sim.n == tip_tick
    th, _s, u, x, y, claimed = sim.log[-1]
    assert (th, claimed, (x, y)) == (theta, False, pos)
    assert (x, y) == (sim.f.x, sim.f.y) and sim.f.on == 0
    assert u == (16 if vx >= 0 else -16)  # the bending speed is constant


def test_k8_the_other_frail_placements_tip_at_the_same_ticks() -> None:
    for x, y, p in ((1996, 265, (80, 20)), (2906, 216, (96, 20))):
        sim = FlowerSim(flower(x, y, p, flags=0x1))
        sim.run(4)
        sim.tick(0, vx=0.0)
        sim.run(100, 0)
        assert sim.log[103][5] and not sim.log[104][5], (
            x,
            y,
        )  # claimed at 104, tipped at 105


def test_a_tipped_frail_flower_is_not_claimed_and_springs_back_when_left() -> None:
    sim = _frail(0.0)
    sim.run(100, 0)
    assert not sim.log[104][5]  # tick 105: tipped
    sim.run(5, None)  # the hero has fallen
    assert sim.f.on == 0
    sim.run(700, None)  # amplitude ~1600 with step 5: at rest after ~700 ticks
    assert all(
        abs(s) <= 7 for _t, s, *_ in sim.log[-60:]
    )  # springs back by the normal law


def test_a_frail_flower_left_before_the_tip_springs_back() -> None:
    sim = _frail(0.0)
    sim.run(20, 0)  # tick 25: still bending
    sim.run(1, None)
    sim.run(250, None)
    assert max(abs(s) for _t, s, *_ in sim.log[25:]) < 700  # never reaches the tip
    assert all(abs(s) <= 7 for _t, s, *_ in sim.log[-30:])


def test_frail_kick_picks_the_side_by_the_hero_speed_else_by_the_lean() -> None:
    assert (
        _landed(FRAIL, flags=0x1, vx=1.5).log[-1][2] == 16
    )  # faster than +1.0 px/tick
    assert _landed(FRAIL, flags=0x1, vx=-1.5).log[-1][2] == -16
    assert (
        _landed(FRAIL, flags=0x1, vx=0.5).log[-1][2] == 16
    )  # slower: the lean (right)
    assert _landed((64, -20), flags=0x1, vx=0.5).log[-1][2] == -16  # the lean (left)
    assert _landed((64, -20), flags=0x1, vx=-0.5).log[-1][2] == -16
    assert (
        _landed((64, -20), flags=0x1, vx=1.5).log[-1][2] == 16
    )  # the hero's side wins


def test_the_frail_flower_uses_step_five() -> None:
    assert flower(params=FRAIL, flags=0x1).a == 5 and flower(params=FRAIL).a == 3


# --- position and the claim box ---------------------------------------------------------------


def test_position_is_the_pivot_minus_the_rounded_stalk() -> None:
    f = flower()
    f.theta = 483
    assert flower_position(f, TABLE) == (1179, 611)
    f.theta = -483  # asymmetric: x mirrors, y does not
    assert flower_position(f, TABLE) == (1145, 611)
    assert flower_position(f, None) == (1162, 609)  # no table: upright [H]


def test_the_claim_uses_the_given_box() -> None:
    sim = _landed(box=SMALL_BOX)  # rec 52: the surface is y + top(-1)
    assert sim.surface == 611 - 1


# --- draw (§2.56.f) ---------------------------------------------------------------------------


def test_k9_the_stalk_of_1_2_number_5() -> None:
    f = flower()
    f.theta = 483
    rope = flower_stalk(f, TABLE)
    assert f.idx == 30 and f.pivot == (1162, 705)
    assert rope.leaves == [(1162, 690, -5, 0), (1167, 649, -17, 0), (1173, 629, -24, 1)]
    assert (
        len(rope.rings) == 12
        and rope.rings[0] == (1162, 705)
        and rope.rings[-1] == (1176, 619)
    )


def test_k9_the_left_lean_mirrors_the_x_offsets_and_the_leaf_angle() -> None:
    f = flower()
    f.theta = -480  # idx 994: m = 1024 - 994 = 30
    assert f.idx == 994
    rope = flower_stalk(f, TABLE)
    assert rope.leaves == [(1162, 690, 5, 0), (1157, 649, 17, 0), (1151, 629, 24, 1)]
    assert rope.rings[0] == (1162, 705) and rope.rings[-1] == (1148, 619)
    assert [y for _x, y in rope.rings] == [
        y for _x, y in flower_stalk(_at(483), TABLE).rings
    ]


def _at(theta: int):
    f = flower()
    f.theta = theta
    return f


def test_both_lean_branches_meet_at_the_switch() -> None:
    right, left = (
        _at(8192),
        _at(8192 + 16),
    )  # idx 512 (right branch) and 513 (left branch)
    assert (right.idx, left.idx) == (512, 513)
    r, ln = flower_stalk(right, TABLE), flower_stalk(left, TABLE)
    assert r.rings[1][0] > 1162 > ln.rings[1][0]  # leaning right / left of the pivot x
    assert flower_head_rot(right) == -512 and flower_head_rot(left) == -513


def test_no_table_or_no_length_draws_no_stalk() -> None:
    assert flower_stalk(flower(), None) is None
    assert flower_stalk(flower(params=(0, 30)), TABLE) is None


# --- wake windows, generator, snapshot --------------------------------------------------------


def _wake_state(flowers, cam_x=0, tick=0):
    from lomax_modern.engine.platforms import ObjectSupport
    from tests.fixtures.trees import make_state

    state = make_state()
    state.camera = SimpleNamespace(cam_x=cam_x, cam_y=0)
    state.view_w = 320
    state.entities = SimpleNamespace(flowers=flowers)
    state.level = SimpleNamespace(sine_table=TABLE, wheel_sine=TABLE)
    state.support = ObjectSupport()
    state.tick_count = tick
    return state


def test_the_spawn_window_is_80_80_and_the_phase_follows_the_field() -> None:
    near = 320 + 70  # inside (80, 80)
    mid = 320 + 120  # outside (80, 80), inside (160, 110)
    a = flower(near, 100, flags=0x0)
    b = flower(mid, 100, flags=0x0)
    c = flower(mid, 100, flags=0x100)
    for f in (a, b, c):
        f.spawned = False
    state = _wake_state([a, b, c])
    for tick in range(4):
        state.tick_count = tick
        _step(state, state.support)
        assert (a.spawned, b.spawned, c.spawned) == (True, False, tick >= 1)


def test_despawn_by_class_reruns_the_init() -> None:
    f = flower(1000, 100, RIGHT, flags=0x0)
    assert (f.field, f.cls) == (0, 1)
    state = _wake_state([f], cam_x=0)
    f.s, f.u, f.on = 300, 20, 1
    for tick in range(3):
        state.tick_count = tick
        _step(state, state.support)  # far away: despawns on tick % 3 == class 1
    assert not f.spawned
    assert (f.s, f.u, f.a, f.on) == (0, 0, 3, 0) and (f.x, f.y) == (1000, 100)


def test_a_2000_placement_is_spawned_only_by_its_generator() -> None:
    f = flower(300, 100, RIGHT, flags=0x2000)
    f.spawned = False
    state = _wake_state([f])
    state.tick_count = 0
    _step(state, state.support)
    assert not f.spawned
    f.gnmy_index = 7
    spawn_by_generator(state, 3)
    assert not f.spawned
    spawn_by_generator(state, 7)
    assert f.spawned


# --- the loaded level: art from the record, snapshot, draw -------------------------------------

FLOWER_AT = (1, 250, 150, 0x0, (96, 30), None)
FRAIL_AT = (1, 400, 150, 0x1, (64, 20), None)


def _level(tmp_path, *placements):
    level = lv09_level(tmp_path, list(placements))
    return dataclasses.replace(level, wheel_sine=TABLE)


def test_the_level_builds_the_flower_from_its_record(tmp_path) -> None:
    level = _level(tmp_path, FLOWER_AT, FRAIL_AT)
    art = level.flower_art[1]
    assert art.box == (-42, -3, 40, 11)  # the STAY clip's box, read at load
    assert [lay.palette_slot for lay in art.head] == [3] and art.ring.palette_slot == 7
    assert [lay.palette_slot for lay in art.leaves] == [5, 6]
    state = new_game_state(level)
    assert [(f.x, f.y, f.p0, f.p1, f.frail, f.a) for f in state.entities.flowers] == [
        (250, 150, 96, 30, False, 3),
        (400, 150, 64, 20, True, 5),
    ]
    assert state.entities.flowers[0].box == (-42, -3, 40, 11)
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Flow" for e in level.placement_report.missing)
    assert all((sp.entry.name or "")[:4] != "Flow" for sp in level.placed_sprites)


def test_the_flower_runs_in_the_game_tick_and_is_snapshotted(tmp_path) -> None:
    level = _level(tmp_path, FLOWER_AT)
    state = new_game_state(level)
    for _ in range(30):
        state.tick(Input())
    f = state.entities.flowers[0]
    assert f.spawned and f.theta != 0
    f.s, f.u, f.on = 200, -9, 1
    snap = capture(state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.flowers == snap.flowers and len(again.flowers[0]) == 11
    before = (f.s, f.u, f.a, f.theta, f.on, f.x16, f.y16)
    for _ in range(10):
        state.tick(Input())
    assert (f.s, f.u) != before[:2]
    restore(state, again)
    r = state.entities.flowers[0]
    assert (r.s, r.u, r.a, r.theta, r.on, r.x16, r.y16) == before
    assert r.spawned and "flower:" in flower_report(state)


def test_an_old_snapshot_without_flowers_loads(tmp_path) -> None:
    level = _level(tmp_path, FLOWER_AT)
    state = new_game_state(level)
    data = capture(state).to_dict()
    data.pop("flowers")
    assert Snapshot.from_dict(data).flowers == ()


def test_the_draw_stalk_then_the_turned_head(tmp_path) -> None:
    level = _level(tmp_path, FLOWER_AT)
    state = new_game_state(level)
    f = state.entities.flowers[0]
    f.spawned = True
    f.s = 500  # theta 980 + ...: leaning right
    f.theta = f.base + f.s
    out = flower_draw_sprites(level, state, [], 0)
    head, stalk = out[-1], out[:-1]  # the stalk is one depth step behind: listed first
    assert (head.palette_slot, head.rot, head.pivot) == (3, -f.idx, (f.x, f.y))
    kinds = [sp.palette_slot for sp in stalk]
    assert set(kinds) <= {5, 6, 7} and kinds.count(7) == 12  # 96 px: a ring every 8
    first_ring = kinds.index(7)
    assert 7 not in kinds[:first_ring] and set(kinds[:first_ring]) <= {
        5,
        6,
    }  # leaves first
    ring = next(sp for sp in stalk if sp.palette_slot == 7)
    px, py = f.pivot
    assert (ring.x, ring.y) == (
        px - 2,
        py - 1,
    ) and ring.rot == 0  # point - (w // 2, h // 2)
    leaves = [sp for sp in stalk if sp.palette_slot in (5, 6)]
    assert leaves and all(sp.rot < 0 for sp in leaves)  # the right lean: angle -k
    f.theta = (
        -f.theta
    )  # asymmetric: leaning left, the leaf angle is +k and the head turns +idx
    left = flower_draw_sprites(level, state, [], 0)
    assert left[-1].rot == -f.idx and left[-1].rot < 0 < f.idx - 512
    assert all(sp.rot > 0 for sp in left if sp.palette_slot in (5, 6))


def test_unspawned_flowers_are_not_drawn_and_keep_the_other_sprites(tmp_path) -> None:
    level = _level(tmp_path, FLOWER_AT)
    state = new_game_state(level)
    state.entities.flowers[0].spawned = False
    assert flower_draw_sprites(level, state, ["x"], 0) == ["x"]
    assert flower_draw_sprites(level, state, [], 0) == []
    state.entities.flowers = []
    sentinel = [1, 2]
    assert flower_draw_sprites(level, state, sentinel, 0) is sentinel


def test_new_flowers_without_art_creates_nothing(tmp_path) -> None:
    level = _level(tmp_path)
    assert new_flowers(level) == []
