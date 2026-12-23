"""LV-08: ``Swing`` against the known answers K1-K5 of docs/file-formats.md §2.56.h.  Synthetic
fixtures only (no game bytes): the numbers of the section are used as parameters and as the
expected values; the sine table is the formula table of :mod:`tests.fixtures.lv08` (the real
table's rounding can differ by 1 px at a few ticks, which the one affected assertion allows)."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from lomax_modern.engine import new_game_state
from lomax_modern.engine.entities import Input
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.engine.swing import (
    _step,
    integrate,
    new_swings,
    spawn_by_generator,
    swing_cb,
    swing_draw_sprites,
    swing_head_rot,
    swing_position,
    swing_report,
    vine_layout,
)
from tests.fixtures.lv08 import (
    SMALL_BOX,
    TABLE,
    SwingSim,
    lv08_level,
    swing,
)

SELF = (100, 70, 2, 48, 0)  # 1.1 #22
HERO_DRIVEN = (100, 0, 2, 48, 0)  # K5: a synthetic origin


def test_k1_a_free_swing_tick_by_tick() -> None:
    s = swing()
    assert (s.v, s.a, s.theta, s.vmax, s.pivot) == (70, 2, 0, 70, (3146, 252))
    sim = SwingSim(s)
    sim.run(142)
    known = {
        1: (72, 72, 2, 3148, 351),
        2: (140, 68, -2, 3151, 351),
        3: (206, 66, -2, 3153, 351),
        4: (270, 64, -2, 3156, 351),
        10: (612, 52, -2, 3169, 349),
        20: (1022, 32, -2, 3184, 344),
        31: (1242, 10, -2, 3192, 340),
        71: (2, -70, -2, 3146, 352),
        142: (0, 70, 2, 3146, 352),
    }
    for tick, row in known.items():
        assert sim.log[tick - 1] == row, tick
    theta, v, a, x, y = sim.log[99]  # tick 100: x within one px of 3101 (formula table)
    assert (theta, v, a, y) == (-1218, -14, 2, 341) and abs(x - 3101) <= 1
    assert min(t for t, *_ in sim.log) == -1260 and max(t for t, *_ in sim.log) == 1262
    assert {x for *_r, x, _y in sim.log} <= set(range(3100, 3193))
    assert sim.log[141] == sim.log[-1] and sim.log[141][0] == 0  # period 142
    sim.run(142)
    assert sim.log[142:] == sim.log[:142]  # periodic, never damped


def test_k2_a_small_swing() -> None:
    sim = SwingSim(swing(2528, 629, (64, 80, 3, 40, 0), flags=0, box=SMALL_BOX))
    assert (sim.s.v, sim.s.a, sim.s.pivot) == (78, 3, (2528, 565))
    sim.run(106)
    known = {
        1: (81, 81, 3, 2529, 628),
        2: (156, 75, -3, 2531, 628),
        3: (228, 72, -3, 2533, 628),
        10: (648, 51, -3, 2543, 627),
        20: (993, 21, -3, 2551, 624),
        30: (1038, -9, -3, 2552, 623),
        53: (3, -78, -3, 2528, 629),
        106: (0, 78, 3, 2528, 629),
    }
    for tick, row in known.items():
        assert sim.log[tick - 1] == row, tick
    assert min(t for t, *_ in sim.log) == -1053 and max(t for t, *_ in sim.log) == 1056


def test_k3_the_pre_roll_starts_the_swing_in_mid_cycle() -> None:
    s = swing(3667, 349, (100, 70, 2, 48, 30), flags=0x2100)
    assert (s.v, s.a, s.theta, s.pivot) == (12, -2, 1232, (3667, 249))
    sim = SwingSim(s)
    sim.tick()
    assert sim.log[0][:3] == (1242, 10, -2) and (s.x, s.y) == (3713, 337)
    # the same placement without K >= 5 or without p4 is not rolled
    assert swing(3667, 349, (100, 70, 2, 48, 30), k=4).theta == 0
    assert swing(3667, 349, (100, 70, 2, 48, 0)).theta == 0


def test_k4_a_standing_hero_is_carried_and_the_surface_tilts() -> None:
    surfaces = {}
    for relx in (-40, 0, 39):
        sim = SwingSim(swing())
        sim.run(4)
        sim.tick(relx)  # the landing: tick 5
        at5 = sim.surface
        sim.run(15, relx)
        surfaces[relx] = (at5, sim.surface)
    assert surfaces[-40] == (350, 355)  # tick 5 / tick 20
    assert surfaces[0] == (345, 338)
    assert surfaces[39] == (
        340,
        323,
    )  # the doc's 322 is relx 40: outside the window here
    sim = SwingSim(swing())
    sim.run(4)
    feet = []
    for _ in range(30):
        sim.tick(-40)
        feet.append(int(sim.state.player.x + 1))
    assert (feet[0], feet[15]) == (3116, 3142)  # carried by the platform's dx
    assert sim.support.rider is sim.s


def test_the_callback_sign_follows_theta_and_relx() -> None:
    s = swing()
    s.theta = 1022
    assert (swing_cb(s, -40), swing_cb(s, 0), swing_cb(s, 40)) == (17, 0, -17)
    s.theta = -1022  # asymmetric: mirrored swing, mirrored tilt
    assert (swing_cb(s, -40), swing_cb(s, 40)) == (-17, 17)
    s.p3 = 0  # no tilt without the V
    assert swing_cb(s, -40) == 0
    s.p3 = -48
    assert swing_cb(s, -40) == 0


def test_a_self_swinging_swing_never_reacts_to_the_hero() -> None:
    free = SwingSim(swing())
    free.run(60)
    ridden = SwingSim(swing())
    ridden.run(4)
    ridden.run(56, 0)
    assert ridden.log == free.log
    assert ridden.s.on == 0 and ridden.s.rides == 56


@pytest.mark.parametrize(
    ("relx", "vx", "v_after"),
    [
        (-20, 0.0, 42),  # K5: the hero is left of x -> the swing goes right
        (0, 0.0, 42),
        (20, 0.0, -38),  # the hero is right of x -> the swing goes left
        (0, 0.5, 48),
        (0, 2.0, 80),
        (0, -2.0, -38),
        (30, 4.0, 80),
    ],
)
def test_k5_the_landing_kicks_a_hero_driven_swing(relx, vx, v_after) -> None:
    sim = SwingSim(swing(params=HERO_DRIVEN))
    sim.run(4)
    assert sim.s.on == 0 and sim.log[-1][0] in (0, 2)  # idle: flickers around 0
    sim.tick(relx, vx=vx)  # tick 5: the landing
    assert sim.log[-1][:2] == (2, v_after) and sim.s.on == 1


def test_k5_the_swing_then_damps_and_a_second_landing_kicks_again() -> None:
    sim = SwingSim(swing(params=HERO_DRIVEN))
    sim.run(4)
    sim.tick(-20)
    sim.run(3, -20)
    assert sim.log[-1][:2] == (110, 34)  # tick 8, the hero stays: carried, no new kick
    left = SwingSim(swing(params=HERO_DRIVEN))
    left.run(4)
    left.tick(20)
    left.run(3, 20)
    assert left.log[-1][:2] == (
        -100,
        -32,
    )  # asymmetric: the other side swings the other way
    peak = max(abs(t) for t, *_ in sim.log)
    sim.run(900)
    assert (
        max(abs(t) for t, *_ in sim.log[-100:]) < 10 and peak < 400
    )  # standing kick: 8 deg
    sim.tick(-20)  # a new landing (the claim failed for a tick): kicks again
    sim.tick(None)
    sim.tick(-20)
    assert sim.s.on == 1 and abs(sim.log[-1][1]) >= 38


def test_k5_no_kick_when_the_swing_is_already_wide() -> None:
    sim = SwingSim(swing(params=HERO_DRIVEN))
    sim.s.theta, sim.s.v = -200, -30
    sim.tick(0)  # tick 100's landing of the section: v unchanged but the step's +2
    assert sim.log[-1][:2] == (-228, -28) and sim.s.on == 1
    wide = SwingSim(swing(params=HERO_DRIVEN))
    wide.s.theta, wide.s.v = 90, 10  # past +-80: the kick (40) is halved
    wide.tick(-20)
    assert wide.log[-1][:3] == (
        96,
        26,
        -2,
    )  # step: v 6, a flipped; kick 40 halved to 20


def test_p2_zero_does_not_crash_and_hangs_still() -> None:
    s = swing(params=(100, 70, 0, 48, 0))  # the original faults (idiv by zero)
    sim = SwingSim(s)
    sim.run(5)
    sim.run(20, 0)
    assert (s.v, s.a, s.theta, s.x, s.y) == (0, 0, 0, 3146, 352)


def test_integrate_flip_rule_is_per_side() -> None:
    s = swing()
    s.vmax, s.v, s.a, s.theta = 70, 72, 2, 100
    integrate(s)
    assert (s.v, s.a, s.theta) == (68, -2, 168)
    s.vmax, s.v, s.a, s.theta = 70, -72, -2, -100  # the mirrored situation
    integrate(s)
    assert (s.v, s.a, s.theta) == (-68, 2, -168)
    s.vmax, s.v, s.a, s.theta = (
        70,
        72,
        2,
        -100,
    )  # past the limit on the wrong side: no flip
    integrate(s)
    assert (s.v, s.a) == (74, 2)


def test_position_is_the_pivot_plus_the_rounded_rope() -> None:
    s = swing()
    s.theta = 1022
    assert swing_position(s, TABLE) == (3184, 344)
    s.theta = -1022
    assert swing_position(s, TABLE) == (3108, 344)  # asymmetric: x mirrors, y does not
    assert swing_position(s, None) == (3146, 352)  # no table: straight down [H]


# --- wake windows, generator, snapshot ---------------------------------------------------------


def _wake_state(swings, cam_x=0, tick=0):
    from lomax_modern.engine.platforms import ObjectSupport
    from tests.fixtures.trees import make_state

    state = make_state()
    state.camera = SimpleNamespace(cam_x=cam_x, cam_y=0)
    state.view_w = 320
    state.entities = SimpleNamespace(swings=swings)
    state.level = SimpleNamespace(sine_table=TABLE, wheel_sine=TABLE)
    state.support = ObjectSupport()
    state.tick_count = tick
    return state


def test_the_spawn_window_and_phase_follow_the_field() -> None:
    near = 320 + 70  # inside (80, 80) and (160, 110)
    mid = 320 + 120  # outside (80, 80), inside (160, 110)
    a = swing(near, 100, flags=0x0)
    b = swing(mid, 100, flags=0x0)
    c = swing(mid, 100, flags=0x100)
    for s in (a, b, c):
        s.spawned = False
    state = _wake_state([a, b, c])
    for tick in range(4):
        state.tick_count = tick
        _step(state, state.support)
        assert (a.spawned, b.spawned, c.spawned) == (tick >= 0, False, tick >= 1)
    # widescreen-aware: a wider view moves the window with it
    d = swing(320 + 150, 100, flags=0x0)
    d.spawned = False
    state = _wake_state([d])
    state.view_w = 480
    _step(state, state.support)
    assert d.spawned


def test_despawn_by_class_reruns_the_init() -> None:
    s = swing(1000, 100, SELF, flags=0x0)
    assert (s.field, s.cls) == (0, 1)
    state = _wake_state([s], cam_x=0)
    s.theta, s.v = 700, 12
    for tick in range(3):
        state.tick_count = tick
        _step(state, state.support)  # far away: despawns on tick % 3 == class 1
    assert not s.spawned
    assert (s.theta, s.v, s.a, s.on) == (0, 70, 2, 0) and (s.x, s.y) == (1000, 100)
    assert swing(1000, 100, SELF, flags=0x200).cls == 2  # field 2 stays 2
    assert swing(1000, 100, SELF, flags=0x300).cls == 3  # field 3: never despawned


def test_a_2000_placement_is_spawned_only_by_its_generator() -> None:
    s = swing(300, 100, SELF, flags=0x2100)
    s.spawned = False
    state = _wake_state([s])
    state.tick_count = 1
    _step(state, state.support)
    assert not s.spawned
    s.gnmy_index = 7
    spawn_by_generator(state, 3)
    assert not s.spawned
    spawn_by_generator(state, 7)
    assert s.spawned


# --- the loaded level: art from the record, snapshot, draw -------------------------------------


def _level(tmp_path, *placements):
    level = lv08_level(tmp_path, list(placements))
    return dataclasses.replace(level, wheel_sine=TABLE)


SWING_AT = (1, 250, 150, 0x0, (100, 70, 2, 48, 0), None)


def test_the_level_builds_the_swing_from_its_record(tmp_path) -> None:
    level = _level(
        tmp_path, SWING_AT, (1, 300, 150, 0x0, (64, 80, 3, -20 & 0xFFFF, 0), None)
    )
    art = level.swing_art[1]
    assert art.box == (-48, -6, 40, 7) and art.k == 5
    assert [lay.palette_slot for lay in art.head] == [1] and art.ring.palette_slot == 7
    assert [lay.palette_slot for lay in art.leaves] == [5, 6]
    state = new_game_state(level)
    assert [(s.x, s.y, s.p0, s.p3, s.k) for s in state.entities.swings] == [
        (250, 150, 100, 48, 5),
        (300, 150, 64, -20, 5),
    ]
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Swin" for e in level.placement_report.missing)
    assert all((sp.entry.name or "")[:4] != "Swin" for sp in level.placed_sprites)


def test_the_swing_runs_in_the_game_tick_and_is_snapshotted(tmp_path) -> None:
    level = _level(tmp_path, SWING_AT)
    state = new_game_state(level)
    for _ in range(30):
        state.tick(Input())
    s = state.entities.swings[0]
    assert s.spawned and s.theta != 0
    snap = capture(state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.swings == snap.swings and len(again.swings[0]) == 11
    before = (s.v, s.a, s.theta, s.vmax, s.on, s.x16, s.y16)
    for _ in range(10):
        state.tick(Input())
    assert (s.v, s.a, s.theta) != before[:3]
    restore(state, again)
    r = state.entities.swings[0]
    assert (r.v, r.a, r.theta, r.vmax, r.on, r.x16, r.y16) == before
    assert r.spawned and "swing:" in swing_report(state)


def test_the_draw_head_vines_leaves_then_rings(tmp_path) -> None:
    level = _level(tmp_path, SWING_AT)
    state = new_game_state(level)
    s = state.entities.swings[0]
    s.spawned = True
    s.theta = 1022
    out = swing_draw_sprites(level, state, [], 0)
    head, rest = out[0], out[1:]
    assert (
        head.palette_slot == 1 and head.rot == s.idx == 64 and head.pivot == (s.x, s.y)
    )
    kinds = [sp.palette_slot for sp in rest]
    assert set(kinds) <= {5, 6, 7} and kinds.count(7) == 26  # two vines of 13 rings
    first_ring = kinds.index(7)
    assert 7 not in kinds[:first_ring] and set(kinds[:first_ring]) <= {
        5,
        6,
    }  # leaves first
    # the second vine's leaves come after the first vine's rings
    assert kinds.index(7, first_ring) < max(
        i for i, k in enumerate(kinds) if k in (5, 6)
    )
    ring = next(sp for sp in rest if sp.palette_slot == 7)
    px, py = s.pivot
    assert (ring.x, ring.y) == (
        px - 2,
        py - 1,
    ) and ring.rot == 0  # point - (w // 2, h // 2)
    leaf = next(sp for sp in rest if sp.palette_slot in (5, 6))
    assert leaf.rot in (64 + 48, 64 - 48)  # the vine's angle
    s.theta = -1022  # asymmetric: the other side tilts the head the other way round
    assert swing_head_rot(s) == s.idx == 960  # not 64


def test_the_hanger_selects_the_vine_layout() -> None:
    s = swing()
    s.theta = 1022
    assert vine_layout(s) == [(64 + 48, 3146), (64 - 48, 3146)]  # a V from the pivot
    s.p3 = 0
    assert vine_layout(s) == [(64, 3146)] and swing_head_rot(s) == 0
    s.p3 = -20
    assert (
        vine_layout(s) == [(64, 3166), (64, 3126)] and swing_head_rot(s) == 0
    )  # parallel


def test_new_swings_without_art_creates_nothing(tmp_path) -> None:
    level = _level(tmp_path)
    assert new_swings(level) == []
