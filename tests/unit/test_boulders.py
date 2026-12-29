"""LV-14b: ``Boulders`` against the known answers K8-K11 of docs/file-formats.md §2.57.h, its
windows, hurt test, bounce, draw and snapshot.  Synthetic fixtures only (no game bytes)."""

from __future__ import annotations

import pytest

from lomax_modern.anim_nmy import PLACEMENT_ROLES, placement_role
from lomax_modern.engine import boulders as bd
from lomax_modern.engine.boulders import Rock
from lomax_modern.engine.bridge import Crossing
from lomax_modern.engine.contact import HURT_BY_BOULDERS, HURT_BY_NAMES
from lomax_modern.engine.entities import Input
from lomax_modern.engine.lemming import POOL_SLOTS, FreedLemming
from lomax_modern.engine.render import Framebuffer
from lomax_modern.engine.sound import SND_ROCKHITX, SOUND_TABLE
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.fixtures.lv14b import (
    FLOOR,
    Script,
    awake,
    boulders,
    boulders_level,
    place_hero,
    run,
    state_at,
)

CAM_X = 700  # the camera of most tests: 700 .. 1020, cam_y 100


def _one(tmp_path, x=780, *, p0=200, p1=40, flags=1, hero_x=1000, rand=None, cam_x=CAM_X):
    """A level with one ``Boulders`` at ``x`` that is awake, the hero at ``hero_x``."""
    level = boulders_level(tmp_path, [boulders(x, p0, p1, flags)])
    state = state_at(level, hero_x, cam_x=cam_x)
    if rand is not None:
        state.boom_rand = rand
    return state, awake(state)


def _rock(x=800, y=100, vx=0, vy=0, phase=0, spin=12) -> Rock:
    return Rock(x << 16, y << 16, vx, vy, phase, spin)


# --- registry, placement, constants (K8) ---------------------------------------------------------


def test_the_name_is_a_role_and_hidden_from_the_generic_draw() -> None:
    assert PLACEMENT_ROLES["Boul"] == "boulders" and placement_role("Boulders") == "boulders"
    assert SND_ROCKHITX == 0x61 and SOUND_TABLE[0x61].alias == 0x26


def test_the_placement_words_become_speed_period_and_side(tmp_path) -> None:
    level = boulders_level(
        tmp_path,
        [boulders(2895, 200, 40, 0x101), boulders(4019, 150, 40, 0x0), boulders(100, 200, 50, 1)],
    )
    a, b, c = new_boulders_of(level)
    assert (a.speed16, a.period, a.side, a.window) == (131000, 40, 1, 1)  # K8: 655 * 200
    assert (b.speed16, b.period, b.side, b.window) == (98250, 40, 0, 0)  # 655 * 150
    assert (c.period, c.side) == (50, 1)
    assert 131000 / 65536 == pytest.approx(1.9989, abs=1e-4)
    assert 98250 / 65536 == pytest.approx(1.4992, abs=1e-4)


def new_boulders_of(level):
    return bd.new_boulders(level)


def test_a_level_without_the_record_has_no_objects(tmp_path) -> None:
    from tests.fixtures.lv14a import barrel, barrel_level

    level = barrel_level(tmp_path, [barrel(870)])
    assert level.boulders_art is None and bd.new_boulders(level) == []


def test_the_art_holds_the_sign_and_three_rocks(tmp_path) -> None:
    art = boulders_level(tmp_path, [boulders(780)]).boulders_art
    assert (art.warn.poses[0][0].width, art.warn.poses[0][0].height) == (2, 3)
    assert [(c.poses[0][0].width, c.poses[0][0].height) for c in art.rocks] == [(3, 2), (2, 2), (2, 1)]
    assert [c.poses[0][0].palette_slot or c.palette_slot for c in art.rocks] == [5, 6, 7]


# --- the object: arming, the sign, the period (K9) ---------------------------------------------


def test_the_object_waits_for_the_hero_and_arms_on_its_first_update(tmp_path) -> None:
    state, b = _one(tmp_path)
    assert (b.armed, b.sign_timer, b.counter, b.sign_visible) == (False, 120, 40, False)
    run(state)
    assert (b.armed, b.sign_timer, b.n, b.counter, b.sign_visible) == (True, 119, 1, 39, True)


def test_the_sign_is_drawn_until_the_timer_runs_out(tmp_path) -> None:
    state, b = _one(tmp_path, p1=200)
    shown = []
    for _ in range(125):
        run(state)
        shown.append(b.sign_visible)
    assert shown.index(False) == 119 and not any(shown[119:])  # timer 0 at the 120th update
    assert sum(shown) == 119


@pytest.mark.parametrize(
    ("n", "scale"), [(0, 1150), (15, 1000), (30, 1150), (1, 1140), (14, 1010), (29, 1140)]
)
def test_the_pulse_scale(tmp_path, n, scale) -> None:
    _state, b = _one(tmp_path)
    b.n = n
    assert b.sign_scale == scale  # K9: 1000 + 10 * |n - 15|


def test_the_pulse_phase_has_period_31(tmp_path) -> None:
    state, b = _one(tmp_path, p1=500)
    run(state, 31)
    assert b.n == 0
    run(state, 1)
    assert b.n == 1


def test_a_shower_every_period_ticks_and_the_first_at_the_period(tmp_path) -> None:
    state, b = _one(tmp_path, rand=Script())
    run(state, 39)
    assert b.showers == []
    run(state, 1)
    assert len(b.showers) == 1 and b.counter == 40
    run(state, 39)
    assert len(b.showers) == 1  # the first shower is still in the air; no second one yet
    run(state, 1)
    assert len(b.showers) == 2


# --- the shower (K8) -----------------------------------------------------------------------------


def test_the_rocks_from_the_left_known_answer(tmp_path) -> None:
    rand = Script(5, 100, 0x1000, 7, 3, 31, 127, 0x7C00, 31, 7, 0, 0, 0, 0, 0)
    state, b = _one(tmp_path, rand=rand, flags=1)
    b.counter = 1
    run(state)
    (rocks,) = b.showers
    assert rand.draws == 15  # five a rock
    assert [(r.x16 >> 16, r.y16 >> 16) for r in rocks] == [(625, 200), (651, 227), (620, 100)]
    assert [r.vx16 for r in rocks] == [0x1000 + 131000, 0x7C00 + 131000, 131000]
    assert [r.vy16 for r in rocks] == [7 - 0x1E00, 31 - 0x1E00, -0x1E00]  # -0.117 px/tick
    assert [(r.phase, r.spin) for r in rocks] == [(0, 15), (0, 19), (0, 12)]
    assert 0x7C00 / 65536 == pytest.approx(0.4844, abs=1e-4)


def test_the_rocks_from_the_right_known_answer(tmp_path) -> None:
    rand = Script(31, 127, 0x7C00, 31, 7, 0, 0, 0, 0, 0, 2, 3, 0x400, 4, 5)
    state, b = _one(tmp_path, rand=rand, flags=0, cam_x=500)
    b.counter = 1
    run(state)
    (rocks,) = b.showers
    assert [(r.x16 >> 16, r.y16 >> 16) for r in rocks] == [(881, 227), (850, 100), (852, 103)]
    assert [r.vx16 for r in rocks] == [-(0x7C00 + 131000), -131000, -(0x400 + 131000)]
    assert [(r.vy16, r.spin) for r in rocks] == [(31 - 0x1E00, 19), (-0x1E00, 12), (4 - 0x1E00, 17)]


def test_no_shower_from_the_right_once_the_camera_is_past_x_plus_100(tmp_path) -> None:
    state, b = _one(tmp_path, flags=0, cam_x=560)  # 560 + 320 = 880 = x + 100: not past
    b.counter = 1
    run(state)
    assert len(b.showers) == 1
    state, b = _one(tmp_path, flags=0, cam_x=561)  # 881 > 880
    b.counter = 1
    run(state)
    assert b.showers == [] and b.counter == 40  # the period restarts anyway
    state, b = _one(tmp_path, flags=1, cam_x=561)  # the left side has no such test
    b.counter = 1
    run(state)
    assert len(b.showers) == 1


def test_a_wide_view_moves_the_right_edge_numbers(tmp_path) -> None:
    state, b = _one(tmp_path, flags=0, cam_x=300, rand=Script())
    state.view_w = 480
    b.counter = 1
    run(state)
    assert b.showers[0][0].x == 300 + 480 + 30  # off the wider screen's edge
    state, b = _one(tmp_path, flags=0, cam_x=401, rand=Script())
    state.view_w = 480
    b.counter = 1
    run(state)
    assert b.showers == []  # 401 + 480 = 881 > x + 100: the gate follows the edge


def test_a_full_pool_makes_no_shower_and_no_draws(tmp_path) -> None:
    rand = Script()
    state, b = _one(tmp_path, rand=rand)
    state.freed = [FreedLemming.__new__(FreedLemming) for _ in range(POOL_SLOTS)]
    b.counter = 1
    run(state)
    assert b.showers == [] and rand.draws == 0 and b.counter == 40


def test_a_shower_takes_a_pool_slot(tmp_path) -> None:
    from lomax_modern.engine.lemming import pool_used

    state, b = _one(tmp_path)
    before = pool_used(state)
    b.showers.append([_rock(), _rock(), _rock()])
    assert pool_used(state) == before + 1


# --- the rocks ------------------------------------------------------------------------------------


def test_gravity_then_position_and_the_cap(tmp_path) -> None:
    state, b = _one(tmp_path)
    rocks = [_rock(vx=0x10000, vy=0), _rock(vy=0x5F000), _rock(vy=0x60000)]
    bd.update_shower(state, b, rocks)
    assert [r.vy16 for r in rocks] == [0x2000, 0x60000, 0x60000]  # +0.125, capped at 6.0
    assert rocks[0].x16 == (800 << 16) + 0x10000 and rocks[0].y16 == (100 << 16) + 0x2000
    assert rocks[1].y16 == (100 << 16) + 0x60000


def test_a_bounce_keeps_the_whole_speed_and_adds_the_jitter(tmp_path) -> None:
    """K10, shifted to this level's floor (y = 256): rock 0 (k = 20) lands when y + 20 >= 256."""
    state, b = _one(tmp_path, rand=Script(0, 0, 7, 3))
    rock = _rock(x=800, y=240, vx=0x20000, vy=0)  # after the update y = 240, y + 20 = 260
    state.shake = 0
    bd.update_shower(state, b, [rock, _rock(y=0), _rock(y=0)])
    assert rock.y16 == (256 - 20) << 16
    assert rock.vy16 == -0x2000 + (0 << 8) - 0xF00  # the speed back, plus the first jitter draw
    assert rock.vx16 == 0x20000 - 0xF00  # the vx jitter is drawn first
    assert [(e.id, e.x, e.y) for e in state.sounds][-1] == (SND_ROCKHITX, 802, 240)


def test_the_bounce_draws_are_vx_then_vy(tmp_path) -> None:
    state, b = _one(tmp_path, rand=Script(31, 1))
    rock = _rock(x=800, y=240, vx=0x20000, vy=0)
    bd.update_shower(state, b, [rock, _rock(y=0), _rock(y=0)])
    assert rock.vx16 == 0x20000 + (31 << 8) - 0xF00
    assert rock.vy16 == -0x2000 + (1 << 8) - 0xF00


@pytest.mark.parametrize(
    ("k_rock", "y", "bounce"),
    [(0, 236, True), (0, 235, False), (0, 245, True), (0, 246, False), (1, 241, True),
     (1, 251, False), (2, 246, True), (2, 256, False)],
)  # fmt: skip
def test_the_bounce_window_per_rock(tmp_path, k_rock, y, bounce) -> None:
    """y + k within [floor, floor + 10) after the update; k = 20, 15, 10 for EINS, ZWEI, DREI."""
    state, b = _one(tmp_path, rand=Script())
    rocks = [_rock(y=0), _rock(y=0), _rock(y=0)]
    rocks[k_rock] = _rock(x=800, y=y)
    bd.update_shower(state, b, rocks)
    assert (rocks[k_rock].vy16 < 0) == bounce
    assert any(e.id == SND_ROCKHITX for e in state.sounds) == bounce


def test_the_bounce_sound_is_locked_for_ten_ticks(tmp_path) -> None:
    state, b = _one(tmp_path, rand=Script())
    bd.update_shower(state, b, [_rock(y=240), _rock(x=900, y=245), _rock(y=0)])
    assert sum(e.id == SND_ROCKHITX for e in state.sounds) == 1


@pytest.mark.parametrize(("shake", "want"), [(0, 2), (2, 4), (3, 5), (4, 4)])
def test_the_shake_bump_stops_at_four(tmp_path, shake, want) -> None:
    state, b = _one(tmp_path, rand=Script())
    state.shake = shake
    bd.update_shower(state, b, [_rock(x=800, y=240), _rock(y=0), _rock(y=0)])
    assert state.shake == want  # +2 only below 4: from 3 it reaches 5


def test_no_shake_for_a_bounce_far_from_the_screen_centre(tmp_path) -> None:
    state, b = _one(tmp_path, rand=Script())
    bd.update_shower(state, b, [_rock(x=CAM_X + 160 + 200, y=240), _rock(y=0), _rock(y=0)])
    assert state.shake == 0  # |x - cam_x - 160| < 200 is open
    bd.update_shower(state, b, [_rock(x=CAM_X + 160 + 199, y=240), _rock(y=0), _rock(y=0)])
    assert state.shake == 2


def test_the_rock_turns_the_way_it_rolls(tmp_path) -> None:
    state, b = _one(tmp_path)
    rocks = [_rock(vx=-1, spin=12), _rock(vx=1, spin=13), _rock(vx=0, spin=14)]
    bd.update_shower(state, b, rocks)
    assert [r.phase for r in rocks] == [12, -13, -14]  # vx < 0 adds, else subtracts


def test_the_shower_ends_when_every_rock_is_dead(tmp_path) -> None:
    state, b = _one(tmp_path, flags=1)
    low = 100 + bd.BOTTOM  # cam_y + 290
    assert bd.update_shower(state, b, [_rock(y=low - 20), _rock(y=0), _rock(y=0)]) is True
    below = [_rock(y=low - 19), _rock(y=low - 14), _rock(y=low - 9)]  # y + k = cam_y + 290 + 1
    assert bd.update_shower(state, b, below) is False
    right = [_rock(x=CAM_X + 400 + 80 - 320) for _ in range(3)]
    assert bd.update_shower(state, b, right) is True  # side 1: x < cam_x + 400 is alive
    gone = [_rock(x=CAM_X + 400) for _ in range(3)]
    assert bd.update_shower(state, b, gone) is False
    state, b = _one(tmp_path, flags=0)
    assert bd.update_shower(state, b, [_rock(x=CAM_X - 79)] * 3) is True  # side 0: x > cam_x - 80
    assert bd.update_shower(state, b, [_rock(x=CAM_X - 80)] * 3) is False


def test_a_finished_shower_is_removed_and_the_others_stay(tmp_path) -> None:
    state, b = _one(tmp_path, p1=500, flags=1)
    b.showers = [[_rock(x=CAM_X + 400) for _ in range(3)], [_rock() for _ in range(3)]]
    run(state)
    assert len(b.showers) == 1 and b.showers[0][0].x == 800


# --- the hurt test (K11) ---------------------------------------------------------------------


def _hurt_state(tmp_path, rock_x, rock_y, *, helmet=True):
    state, b = _one(tmp_path, p1=500)
    place_hero(state, 800)  # the standing hero's box: (-9, -41, 9, -1) around (800, 256)
    state.helmet = helmet
    bd.update_shower(state, b, [_rock(x=rock_x, y=rock_y), _rock(y=0), _rock(y=0)])
    return state


@pytest.mark.parametrize(
    ("dx", "dy", "hurt"),
    [
        (0, -20, True), (9, -20, True), (10, -20, False), (-9, -20, True), (-10, -20, False),
        (0, -41, True), (0, -42, False), (0, -1, True), (0, 0, False),
    ],
)  # fmt: skip
def test_the_point_in_box_test_is_closed(tmp_path, dx, dy, hurt) -> None:
    state = _hurt_state(tmp_path, 800 + dx, FLOOR + dy)
    assert (state.hurt_timer != 0) == hurt  # K11


def test_a_hurt_without_the_helmet_is_a_death_by_a_rock(tmp_path) -> None:
    state = _hurt_state(tmp_path, 800, FLOOR - 20, helmet=False)
    assert state.hurt_timer == 1000 and state.hurt_by == HURT_BY_BOULDERS
    assert HURT_BY_NAMES[HURT_BY_BOULDERS] == "falling rock" and "falling rock" in state.contacts[-1]


def test_the_knock_back_is_away_from_the_rock(tmp_path) -> None:
    right = _hurt_state(tmp_path, 805, FLOOR - 20)
    left = _hurt_state(tmp_path, 795, FLOOR - 20)
    assert right.player.knockback_vx < 0 < left.player.knockback_vx


def test_a_rock_hurts_a_spinning_hero_too(tmp_path) -> None:
    state, b = _one(tmp_path, p1=500)
    place_hero(state, 800)
    state.helmet, state.spin_seen_by_targets = True, True
    bd.update_shower(state, b, [_rock(x=800, y=FLOOR - 20), _rock(y=0), _rock(y=0)])
    assert state.hurt_timer != 0  # no 0x10000 / exemption: the routine is called directly


@pytest.mark.parametrize("gate", ["hurt_timer", "death_timer", "crossing", "complete"])
def test_a_rock_does_not_hurt_a_hero_who_is_hurt_dead_crossing_or_done(tmp_path, gate) -> None:
    state, b = _one(tmp_path, p1=500)
    place_hero(state, 800)
    state.helmet = True
    if gate == "crossing":
        state.crossing = Crossing(0, 900, -2, True)
    elif gate == "complete":
        state.complete = True
    else:
        setattr(state, gate, 50)
    before = state.hurt_timer
    bd.update_shower(state, b, [_rock(x=800, y=FLOOR - 20), _rock(y=0), _rock(y=0)])
    assert state.hurt_timer == before and state.helmet is True


def test_only_one_hurt_per_tick_and_a_rock_touches_no_enemy(tmp_path) -> None:
    state, b = _one(tmp_path, p1=500)
    place_hero(state, 800)
    state.helmet = True
    rocks = [_rock(x=800, y=FLOOR - 20), _rock(x=800, y=FLOOR - 25), _rock(x=800, y=FLOOR - 30)]
    bd.update_shower(state, b, rocks)
    assert len(state.contacts) == 1
    assert not hasattr(bd, "kill_enemy") and "enemies" not in vars(bd)


# --- the window: spawn, despawn, the latch -----------------------------------------------------


def test_the_object_wakes_inside_its_window_and_not_outside(tmp_path) -> None:
    level = boulders_level(tmp_path, [boulders(780)])
    state = state_at(level, 1000, cam_x=CAM_X)
    run(state)
    b = state.entities.boulders[0]
    assert b.spawned and b.armed  # created on tick 0, updated at once
    far = state_at(level, 1000, cam_x=0)
    run(far)
    assert not far.entities.boulders[0].spawned  # 780 > 0 + 320 + 80


def test_a_despawn_disarms_and_the_next_spawn_re_runs_the_init(tmp_path) -> None:
    level = boulders_level(tmp_path, [boulders(780, p1=500)])
    state = state_at(level, 1000, cam_x=CAM_X)
    run(state, 8)
    b = state.entities.boulders[0]
    assert b.armed and b.sign_timer < 120
    state.camera.cam_x = 0
    run(state, 6)
    assert not b.spawned and b.released
    state.camera.cam_x = CAM_X
    run(state, 4)
    assert b.spawned and b.armed and b.sign_timer > 110 and b.counter > 490  # a fresh init


def test_a_shower_outlives_the_release_of_its_object(tmp_path) -> None:
    level = boulders_level(tmp_path, [boulders(780, p1=500)])
    state = state_at(level, 1000, cam_x=CAM_X)
    run(state, 1)
    b = state.entities.boulders[0]
    b.showers.append([_rock(x=CAM_X + 100) for _ in range(3)])
    state.camera.cam_x = 300  # 300 + 320 + 80 < 780: the object is out
    run(state, 8)
    assert not b.spawned and len(b.showers) == 1  # class 3: never released by the window


def test_field_3_never_despawns(tmp_path) -> None:
    level = boulders_level(tmp_path, [boulders(780, flags=0x301)])
    state = state_at(level, 1000, cam_x=CAM_X)
    run(state, 4)  # field 3 spawns on phase 3
    assert state.entities.boulders[0].window == 3 and state.entities.boulders[0].spawned
    state.camera.cam_x = 0
    run(state, 12)
    assert state.entities.boulders[0].spawned


def test_it_does_nothing_in_a_game_that_is_over(tmp_path) -> None:
    state, b = _one(tmp_path)
    state.game_over = True
    run(state, 3)
    assert not b.armed


# --- the draw: asymmetric slots, the rotation --------------------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i

    @property
    def words(self):
        return tuple(self.word(i) for i in range(256))


def _pixels(fb) -> dict[tuple[int, int], int]:
    return {(x, y): fb.pixel(x, y) for y in range(fb.height) for x in range(fb.width) if fb.pixel(x, y)}


def test_the_sign_at_scale_one_is_the_clip_through_its_slot(tmp_path) -> None:
    state, b = _one(tmp_path, flags=1)
    run(state)
    b.n = 15  # scale 1000
    fb = Framebuffer(320, 240)
    bd.draw_boulder_signs(fb, state, _Pal)
    # WARN: slot 4, 2 x 3 at (-1, -3), index 0 transparent; the sign stands at (40, 80)
    assert _pixels(fb) == {
        (39, 77): 4001, (40, 77): 4002, (39, 78): 4003, (39, 79): 4004, (40, 79): 4005,
    }  # fmt: skip


def test_the_sign_stands_at_the_other_edge_when_the_rocks_come_from_the_right(tmp_path) -> None:
    state, b = _one(tmp_path, flags=0)
    run(state)
    b.n = 15
    fb = Framebuffer(320, 240)
    bd.draw_boulder_signs(fb, state, _Pal)
    assert min(x for x, _y in _pixels(fb)) == 279
    state.view_w = 480
    fb = Framebuffer(480, 240)
    bd.draw_boulder_signs(fb, state, _Pal)
    assert min(x for x, _y in _pixels(fb)) == 439  # 40 px from the wider screen's edge


def test_the_scaled_sign_is_larger_and_keeps_its_slot(tmp_path) -> None:
    state, b = _one(tmp_path, flags=1)
    run(state)
    b.n = 0  # scale 1.15: 2 x 3 -> 2 x 3 (rounded), but the offsets scale
    fb = Framebuffer(320, 240)
    bd.draw_boulder_signs(fb, state, _Pal)
    assert {v // 1000 for v in _pixels(fb).values()} == {4}
    layer = state.level.boulders_art.warn.poses[0][0]
    indices, w, h, dx, dy = bd._scaled(layer, 2000)
    assert (w, h, dx, dy) == (4, 6, -2, -6) and indices[:4] == (1, 1, 2, 2)


def test_no_sign_before_the_object_is_armed_or_after_its_timer(tmp_path) -> None:
    state, b = _one(tmp_path)
    fb = Framebuffer(320, 240)
    bd.draw_boulder_signs(fb, state, _Pal)
    assert _pixels(fb) == {}
    b.armed, b.sign_timer = True, 0
    bd.draw_boulder_signs(fb, state, _Pal)
    assert _pixels(fb) == {}


def _rocks_drawn(state, rocks, *, size=60):
    state.entities.boulders[0].showers = [rocks]
    fb = Framebuffer(size, size)
    bd.draw_boulder_rocks(fb, state, _Pal, 800 - size // 2, 200 - size // 2)
    return {(x - size // 2, y - size // 2): v for (x, y), v in _pixels(fb).items()}


def test_each_rock_is_its_own_clip_through_its_own_slot(tmp_path) -> None:
    state, _b = _one(tmp_path)
    drawn = _rocks_drawn(
        state, [_rock(800, 200), _rock(810, 200), _rock(820, 200)]
    )
    # EINS slot 5: 3 x 2 at (-3, -2); ZWEI slot 6: 2 x 2 at (-2, -2); DREI slot 7: 2 x 1 at (-1, -1)
    assert drawn == {
        (-3, -2): 5011, (-2, -2): 5012, (-1, -2): 5013, (-3, -1): 5014, (-1, -1): 5016,
        (8, -2): 6021, (9, -2): 6022, (8, -1): 6023,
        (19, -1): 7031, (20, -1): 7032,
    }  # fmt: skip


def test_a_half_turn_reverses_the_rock_about_its_origin(tmp_path) -> None:
    state, _b = _one(tmp_path)
    still = _rocks_drawn(state, [_rock(800, 200, phase=0), _rock(y=0), _rock(y=0)])
    turned = _rocks_drawn(state, [_rock(800, 200, phase=512), _rock(y=0), _rock(y=0)])
    assert set(turned.values()) == set(still.values()) == {5011, 5012, 5013, 5014, 5016}
    flipped = {(-x - 1, -y - 1): v for (x, y), v in still.items()}  # point reflection, pixel grid
    assert turned == flipped


def test_a_rock_far_off_the_screen_draws_nothing(tmp_path) -> None:
    state, _b = _one(tmp_path)
    assert _rocks_drawn(state, [_rock(3000, 3000, phase=77), _rock(y=0), _rock(y=0)]) == {}


# --- report, snapshot ------------------------------------------------------------------------


def test_the_report_names_the_rules_and_the_unknowns(tmp_path) -> None:
    state, _b = _one(tmp_path)
    text = bd.boulders_report(state)
    assert text.startswith("boulders: 1 placements, 1 awake, 0 showers falling")
    assert "from the left, every 40 ticks" in text and "[H]" in text
    assert bd.boulders_report(new_state_without(tmp_path)) == ""


def new_state_without(tmp_path):
    from lomax_modern.engine import new_game_state
    from tests.fixtures.lv14a import barrel, barrel_level

    return new_game_state(barrel_level(tmp_path, [barrel(870)]))


@pytest.mark.parametrize("ticks", [1, 41, 100, 140])
def test_a_snapshot_replays_the_same(tmp_path, ticks) -> None:
    level = boulders_level(tmp_path, [boulders(780, flags=1), boulders(900, 150, 45, 0)])
    state = state_at(level, 1000, cam_x=CAM_X)
    state.helmet = True
    for _ in range(ticks):
        state.tick(Input())
    snap = Snapshot.from_dict(capture(state).to_dict())
    assert snap.boulders == capture(state).boulders
    twin = state_at(level, 1000, cam_x=CAM_X)
    restore(twin, snap)
    for _ in range(30):
        state.tick(Input())
        twin.tick(Input())
    assert capture(twin).boulders == capture(state).boulders
    assert twin.boom_rand.state == state.boom_rand.state


def test_an_old_snapshot_without_boulders_loads(tmp_path) -> None:
    state, _b = _one(tmp_path)
    data = capture(state).to_dict()
    data.pop("boulders", None)
    assert Snapshot.from_dict(data).boulders == ()
