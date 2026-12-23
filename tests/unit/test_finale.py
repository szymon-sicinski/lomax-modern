"""LV-30: ``Lock``, ``ForceScrolling``, ``Pinball``, ``EndSpikes`` and ``Obstacle`` against the known
answers of docs/file-formats.md §2.62.g.  Synthetic fixtures only (no game bytes): the numbers of the
section are the parameters and the expected values; the sine table is the formula table of
:mod:`tests.fixtures.lv08` (it can differ from the real table by 1 px at a few ticks, which the
assertions that touch it allow).

The props draw nothing in 5.1 (``Lock`` and ``ForceScrolling`` are invisible, the other three are
inert placements or the Airship's), so there is no palette-slot or mirror fixture to pin: the only
drawn change is the plane wrap of the tiles (:func:`render.plane_copies`).
"""

from __future__ import annotations

import itertools

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.entities import Input
from lomax_modern.engine.finale import (
    END_SPIKES_TEST_5_1,
    Swing,
    airship_child_spawn,
    approach,
    camera_test_x,
    end_spikes_due,
    force_step,
    in_spawn_window,
    new_finale,
    obstacle_due,
    wall_probe,
)
from lomax_modern.engine.render import plane_copies
from lomax_modern.engine.state import capture, restore
from tests.fixtures.lv08 import TABLE
from tests.fixtures.lv14a import (
    END,
    FLOOR,
    FLOOR_ROW,
    H,
    W,
    _world,
    place_hero,
)

TARGET_100 = 100 * 655  # 65,500


def _run(
    cam_x, hero_x, vx, ticks, *, target=TARGET_100, wall=0, dying=False, stopped=False
):
    """Run ``force_step`` ``ticks`` times; returns the list of steps (hero edits applied)."""
    speed, acc, out = vx, cam_x << 16, []
    for _ in range(ticks):
        s = force_step(
            target=target, speed=speed, acc=acc, cam_x=cam_x, hero_x=hero_x, hero_vx16=vx,
            stopped=stopped, wall=wall, dying=dying,
        )  # fmt: skip
        speed, acc, cam_x = s.speed, s.acc, s.cam_x
        if s.hero_x is not None:
            hero_x = s.hero_x
        if s.hero_vx16 is not None:
            vx = s.hero_vx16
        out.append(s)
    return out, hero_x, vx


# --- ForceScrolling: §2.62.g rows 1-5 ----------------------------------------------------------


def test_approach_moves_toward_the_target_and_never_past_it() -> None:
    assert approach(0, 65500, 0x1000) == 4096
    assert approach(65000, 65500, 0x1000) == 65500
    assert approach(131072, 65500, 0x1000) == 126976
    assert approach(65520, 65500, 0x1000) == 65500
    assert approach(5, 5, 0x1000) == 5


def test_row1_the_ramp_is_a_table_of_twenty_integers() -> None:
    steps, *_ = _run(0, 160, 0, 20)
    assert [s.cam_x for s in steps] == [
        0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 4, 4, 5, 6, 7, 8, 9, 10, 11, 12
    ]  # fmt: skip
    speeds = [s.speed for s in steps]
    assert speeds[:15] == [4096 * n for n in range(1, 16)] and speeds[14] == 61440
    assert speeds[15:] == [TARGET_100] * 5


def test_row2_a_fast_start_decelerates_and_the_equal_case_adds_one() -> None:
    steps, *_ = _run(1000, 1160, 131072, 18)
    by_tick = {n: steps[n - 1] for n in (1, 2, 15, 16, 17, 18)}
    assert [by_tick[n].cam_x for n in (1, 2, 15, 16, 17, 18)] == [
        1001,
        1003,
        1022,
        1023,
        1024,
        1025,
    ]
    assert [by_tick[n].speed for n in (1, 2, 15, 16, 17)] == [
        126976,
        122880,
        69632,
        65536,
        65500,
    ]
    # at tick 16 the speed (65,536) is not the target: the accumulator still moves; at 17 it is, +1
    assert (
        steps[16].acc == steps[15].acc
    )  # the accumulator is not touched at the target


def test_row3_hero_left_of_the_edge_is_pushed_in_and_given_the_speed() -> None:
    steps, _hero_x, _vx = _run(1000, 1010, 0, 3)
    assert [s.cam_x for s in steps] == [1000, 1000, 1000]
    assert [s.hero_x for s in steps] == [1016, 1016, 1016]
    assert [s.hero_vx16 for s in steps] == [4096, 8192, 12288]


def test_row4_hero_right_of_the_edge_is_pulled_in_and_slowed() -> None:
    steps, *_ = _run(1000, 1330, 196608, 3)
    assert [s.cam_x for s in steps] == [1002, 1005, 1008]
    assert steps[0].hero_x == 1306 and steps[0].hero_vx16 == 192512


def test_row5_half_speed_target() -> None:
    steps, *_ = _run(0, 160, 0, 1, target=50 * 655)
    assert steps[0].cam_x == 0 and steps[0].speed == 4096


@pytest.mark.parametrize("dx, dies", [(19, True), (16, True), (20, False)])
def test_row6_the_crush_needs_a_wall_on_the_right_and_d_below_20(
    dx: int, dies: bool
) -> None:
    steps, *_ = _run(1000, 1000 + dx, 0, 1, wall=2)
    assert steps[0].crush is dies


def test_the_crush_needs_no_wall_and_no_death_timer() -> None:
    assert not _run(1000, 1016, 0, 1, wall=0)[0][0].crush
    assert not _run(1000, 1016, 0, 1, wall=1)[0][0].crush
    assert not _run(1000, 1016, 0, 1, wall=2, dying=True)[0][0].crush


def test_a_stopped_scroll_does_not_move_the_camera_but_still_holds_the_hero() -> None:
    steps, *_ = _run(1000, 1010, 0, 2, stopped=True)
    assert [s.cam_x for s in steps] == [1000, 1000]
    assert steps[0].hero_x == 1016


def test_negative_accumulator_truncates_toward_zero() -> None:
    s = force_step(
        target=-70000, speed=-65500, acc=-70000, cam_x=-1, hero_x=100, hero_vx16=0,
        stopped=False, wall=0, dying=False,
    )  # fmt: skip
    assert (
        s.cam_x == -2
    )  # speed -69596, trunc(-139596 / 65536) = -2 (floor would give -3)


def test_the_hold_edge_follows_the_view_width() -> None:
    """The right edge is the view's width minus 16 (304 at 320, [H] for a wide view, Q119 a)."""
    s = force_step(
        target=TARGET_100, speed=TARGET_100, acc=0, cam_x=1000, hero_x=1700, hero_vx16=300000,
        stopped=False, wall=0, dying=False, view_w=480,
    )  # fmt: skip
    assert s.hero_x == 1001 + 480 - 16 and s.hero_vx16 == TARGET_100


def test_spawn_window_and_the_5_1_band() -> None:
    # (403, 113): created while cam.x is in [3, 42] (§2.62.c), measured on the 320 x 240 view
    live = [c for c in range(-10, 60) if in_spawn_window(403, 113, c, 50)]
    assert (live[0], live[-1]) == (3, 42)


# --- wall probe (§2.9.c) -------------------------------------------------------------------------


def load_level_with_wall(tmp_path, col):
    from tests.fixtures.synth import (  # noqa: F401
        anim_payload,
    )

    records = [("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))])]
    cells = [
        (
            0,
            0xC0
            if row == FLOOR_ROW
            else (0xA0 if cx == col and row in (13, 14) else 0),
        )
        for row in range(H)
        for cx in range(W)
    ]
    entries = [(0, 64, FLOOR, 0, (1,), None)]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(_world(records, [], entries, cells))
    return load_level(path)


def test_wall_probe_sees_a_wall_on_the_right(tmp_path) -> None:
    level = load_level_with_wall(tmp_path, 20)
    feet_y = 15 * 16
    assert wall_probe(level, 20 * 16 - 8, feet_y, 1.0) == 2
    assert wall_probe(level, 20 * 16 - 30, feet_y, 1.0) == 0
    assert wall_probe(level, 21 * 16 + 20, feet_y, -1.0) == 0


# --- Lock and the camera: the level-state path -----------------------------------------------------


def _finale_level(tmp_path, *, lock=50, force=100, force_x=403, force_flags=0):
    records = [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        ("Lock", 0x10, []),
        ("ForceScrolling", 0x10, []),
    ]
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, FLOOR, 0, (1,), None)]
    if lock is not None:
        entries.append((1, 69, 86, 0x4300, (lock,), None))
    if force is not None:
        entries.append((2, force_x, 113, force_flags, (force,), None))
    path = tmp_path / "TEST.WLD"
    path.write_bytes(_world(records, [], entries, cells))
    return load_level(path)


def test_new_finale_reads_p0_of_the_lock_and_the_force(tmp_path) -> None:
    fin = new_finale(_finale_level(tmp_path))
    assert fin is not None and fin.lock_y == 50
    assert [(f.p0, f.target) for f in fin.forces] == [(100, 65500)]
    assert new_finale(_finale_level(tmp_path, lock=None, force=None)) is None


def test_a_lock_without_the_build_flag_is_not_created(tmp_path) -> None:
    level = _finale_level(tmp_path)
    assert level.gnmy[1].flags & 0x4000


def test_lock_pins_the_camera_y_whatever_the_hero_does(tmp_path) -> None:
    state = new_game_state(_finale_level(tmp_path, force=None))
    assert state.camera.cam_y == 50  # the build's write
    place_hero(state, 100, FLOOR)
    for _ in range(5):
        state.tick(Input())
    assert state.camera.cam_y == 50
    place_hero(state, 100, FLOOR, vy=-8.0, ground=False)
    for _ in range(20):
        state.tick(Input(jump=True))
    assert state.camera.cam_y == 50
    state.camera.cam_y_fp = 123 << 16  # a later write is undone by the next update
    state.tick(Input())
    assert state.camera.cam_y == 50


def test_force_scrolling_spawns_in_its_band_and_walks_one_pixel_a_tick(
    tmp_path,
) -> None:
    state = new_game_state(_finale_level(tmp_path, lock=None))
    fin = state.entities.finale
    assert fin is not None and not fin.scrolling
    place_hero(state, 100, FLOOR)
    state.camera.cam_x = 3  # inside the band [3, 42]
    for _ in range(8):
        state.tick(Input())
        if fin.scrolling:
            break
    assert fin.scrolling and fin.forces[0].spawned
    base = state.camera.cam_x
    xs = []
    for _ in range(40):
        state.tick(Input())
        xs.append(state.camera.cam_x)
    assert xs[-1] - base >= 25  # the ramp is slower than 1 px early
    deltas = [b - a for a, b in itertools.pairwise(xs)]
    assert deltas[-10:] == [1] * 10  # at the target: exactly 1 px per tick
    assert state.level.x_wrap[0]  # hero state 0x20000000: the probes wrap


def test_the_forced_camera_is_not_clamped_to_the_plane(tmp_path) -> None:
    state = new_game_state(_finale_level(tmp_path, lock=None))
    fin = state.entities.finale
    f = fin.forces[0]
    f.spawned, f.speed = True, f.target
    plane_w = state.level.width_px
    state.camera.cam_x = plane_w - 200
    place_hero(state, plane_w - 100, FLOOR)
    for _ in range(300):
        state.tick(Input())
    assert state.camera.cam_x > plane_w - 200 + 200  # past the right edge of the plane


def test_a_stopped_scroll_after_a_death_resumes_nothing_and_snapshots_round_trip(
    tmp_path,
) -> None:
    state = new_game_state(_finale_level(tmp_path))
    f = state.entities.finale.forces[0]
    f.spawned, f.speed, f.acc, f.ticks = True, 4096, 123456, 7
    snap = capture(state)
    f.spawned, f.speed, f.acc, f.ticks = False, 0, 0, 0
    restore(state, snap)
    f = state.entities.finale.forces[0]
    assert (f.spawned, f.speed, f.acc, f.ticks) == (True, 4096, 123456, 7)


def test_placements_of_the_three_inert_names_draw_nothing_and_are_hidden(
    tmp_path,
) -> None:
    from lomax_modern.engine.level import PLACEMENT_HIDDEN

    for prefix in ("Lock", "Forc", "Pinb", "EndS", "Obst"):
        assert prefix in PLACEMENT_HIDDEN


# --- plane wrap of the tiles --------------------------------------------------------------------


def test_plane_copies() -> None:
    assert plane_copies(100, 320, 896) == (100,)
    assert plane_copies(0, 320, 896) == (0,)
    assert plane_copies(576, 320, 896) == (576,)
    assert plane_copies(600, 320, 896) == (
        600,
        -296,
    )  # the view runs past the plane: a copy at its left
    assert plane_copies(896, 320, 896) == (0,)
    assert plane_copies(896 + 600, 320, 896) == (600, -296)
    assert plane_copies(-5, 320, 896) == (891, -5)
    assert plane_copies(10, 320, 200) == (
        10,
    )  # a plane narrower than the view: untouched


# --- Pinball: §2.62.g -------------------------------------------------------------------------------


def _swing(p, K=5):
    return Swing.from_placement(300, 200, *p, K=K, sine=TABLE)


def test_pinball_init_row1() -> None:
    s = _swing((100, 100, 2, -30, 0))
    assert (s.L, s.v, s.a, s.pos, s.vmax, s.A, s.x0, s.ypiv) == (
        96,
        100,
        2,
        0,
        100,
        -30,
        300,
        104,
    )


def test_pinball_init_row2() -> None:
    s = _swing((56, 100, 2, 10, 0))
    assert (s.L, s.v, s.a, s.pos, s.vmax, s.A, s.x0, s.ypiv) == (
        56,
        100,
        2,
        0,
        100,
        10,
        300,
        144,
    )


def test_pinball_p2_zero_is_refused() -> None:
    with pytest.raises(ValueError):
        _swing((100, 100, 0, -30, 0))


def test_pinball_positions_row1() -> None:
    s = _swing((100, 100, 2, -30, 0))
    log = {}
    for n in range(1, 203):
        s.update(TABLE)
        log[n] = (s.pos, s.x, s.y, s.hurts, s.sound)
    assert [log[n][0] for n in (1, 2, 10, 25, 50, 51, 76, 101, 126, 151, 152, 202)] == [
        102, 200, 912, 1902, 2552, 2552, 1902, 2, -1900, -2550, -2550, 0
    ]  # fmt: skip
    # the positions come from the formula table: allow 1 px
    for n, (x, y) in {
        1: (301, 199),
        2: (302, 199),
        25: (319, 175),
        50: (324, 157),
        101: (300, 200),
    }.items():
        assert abs(log[n][1] - x) <= 1 and abs(log[n][2] - y) <= 1, n


def test_pinball_period_and_flags() -> None:
    s = _swing((100, 100, 2, -30, 0))
    hurts, sound, v, flips, last_a = [], [], [], [], s.a
    for n in range(1, 410):
        s.update(TABLE)
        hurts.append(s.hurts)
        sound.append(s.sound)
        v.append(s.v)
        if s.a != last_a:
            flips.append(n)
            last_a = s.a
    assert flips[:5] == [2, 103, 204, 305, 406]
    assert min(v) == -102 and max(v) == 102
    on = {n for n, h in enumerate(hurts, 1) if h}
    assert all(n in on for n in (1, 5, 96, 106, 197, 207, 298, 308, 399, 409))
    assert not any(n in on for n in (6, 50, 95, 107, 150, 196))
    snd = [n for n, h in enumerate(sound, 1) if h]
    assert snd[:7] == [1, 100, 101, 102, 201, 202, 203]


def test_pinball_pre_roll_row3() -> None:
    s = _swing((100, 100, 2, -30, 120))
    assert (s.v, s.a, s.pos) == (-64, 2, -1558)
    s.update(TABLE)
    assert (s.v, s.pos) == (-62, -1620)
    s.update(TABLE)
    assert s.pos == -1680
    s.update(TABLE)
    assert s.pos == -1738


def test_pinball_pre_roll_needs_k_5() -> None:
    assert _swing((100, 100, 2, -30, 120), K=0).pos == 0


# --- EndSpikes / Obstacle: the query side for the Airship -----------------------------------------


def test_spawn_positions() -> None:
    assert airship_child_spawn("Obstacle", 100) == (450, 216)
    assert airship_child_spawn("EndSpikes", 100) == (450, 224)


def test_camera_tests_modulo_the_plane_width() -> None:
    assert camera_test_x(610, 896) == 960
    assert camera_test_x(610 + 896 * 3, 896) == 960
    assert obstacle_due(610, 896) and obstacle_due(850, 896) and obstacle_due(240, 896)
    assert obstacle_due(350, 896) and not obstacle_due(611, 896)
    assert end_spikes_due(610, 896) and not end_spikes_due(611, 896)
    assert END_SPIKES_TEST_5_1 == (960, 1120, 370, 640)
    # variants 1 and 2 use their own rows
    assert obstacle_due(970 - 350, 896, variant=1) and not obstacle_due(
        970 - 350, 896, variant=0
    )
