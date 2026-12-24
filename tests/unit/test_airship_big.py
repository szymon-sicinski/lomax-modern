"""LV-31: the ``BIG`` hull (§2.63.h, K7, K8), what the Airship makes at the floor, the blast of an
``Obstacle`` and the Airship's hurt sources.  Synthetic fixtures only."""

from __future__ import annotations

import pytest

from lomax_modern.engine import airship as ak
from lomax_modern.engine.airship import (
    BIG,
    S_DESCEND,
    S_HOLD,
    S_RISE,
    S_SLAM,
    S_WAIT,
    Bomb,
    Child,
    crush_action,
    deck_y,
    hold_window,
)
from lomax_modern.engine.contact import step_contact
from lomax_modern.engine.finale import end_spikes_due
from tests.fixtures.lv08 import TABLE
from tests.fixtures.lv14a import place_hero
from tests.fixtures.lv31 import FLOOR, airship_level, started
from tests.unit.test_airship import Stub


@pytest.fixture
def level(tmp_path):
    return airship_level(tmp_path)


def big(level, **kw):
    """A state with the Airship in its first ``BIG`` form (the step table's second word)."""
    state, a = started(level, **kw)
    ak.start_form(state, a)
    assert (a.form, a.state, a.timer, a.y, a.counter) == (BIG, S_WAIT, 120, -60, 2)
    a.rng = Stub(0)
    return state, a


def step(state, a, x_test: int = 100, n: int = 1, sine=None) -> None:
    for _ in range(n):
        state.tick_count += 1
        ak.update_big(state, a, x_test, sine)


# --- K7: the five states --------------------------------------------------------------------------


def test_k7_the_wait_lasts_120_ticks_and_the_descent_starts_on_the_last(level) -> None:
    state, a = big(level)
    step(state, a, n=119)
    assert (a.state, a.timer, a.y) == (S_WAIT, 1, -60)
    step(state, a)  # the 120th update: S0 ends and S1 runs on the same tick
    assert (a.state, a.y) == (S_DESCEND, -59)


def test_k7_the_descent_is_119_ticks_to_y_60(level) -> None:
    state, a = big(level)
    step(state, a, n=120)
    step(state, a, n=118)
    assert (a.state, a.y) == (S_DESCEND, 58 + 1)  # y = -59 + 118 = 59
    step(state, a)
    assert (a.state, a.y) == (S_HOLD, 60)


@pytest.mark.parametrize(
    ("x_test", "inside"),
    [(530, False), (531, True), (589, True), (590, False), (820, False), (821, True), (879, True), (880, False)],
)
def test_the_hold_windows(x_test: int, inside: bool) -> None:
    assert hold_window(x_test) is inside


def test_k7_with_rnd_0_the_first_slam_tick_is_the_first_x_above_the_window(level) -> None:
    state, a = big(level)
    a.state, a.y16 = S_HOLD, 60 << 16
    step(state, a, x_test=820)
    assert (a.state, a.y) == (S_HOLD, 60)
    step(state, a, x_test=821)
    assert (a.state, a.y) == (S_SLAM, 61)  # the slam's own +1 runs on the tick of the switch


def test_the_hold_needs_the_one_in_sixteen_draw_and_only_draws_inside_a_window(level) -> None:
    state, a = big(level)
    a.state, a.y16 = S_HOLD, 60 << 16
    a.rng = Stub(1)  # rnd & 15 != 0
    step(state, a, x_test=821, n=5)
    assert a.state == S_HOLD and a.rng.calls == 5
    a.rng = Stub(0)
    step(state, a, x_test=100, n=5)  # outside both windows: no draw at all [H order]
    assert a.state == S_HOLD and a.rng.calls == 0


def test_k7_the_slam_ends_when_the_deck_reaches_230(level) -> None:
    state, a = big(level)
    a.state, a.y16, a.deck = S_SLAM, 179 << 16, 0
    step(state, a)  # deck 229 (before the +1): not yet
    assert (a.state, a.y, a.deck) == (S_SLAM, 180, 229)
    step(state, a)  # deck 230: S4 on this tick, whose own -1 follows the slam's +1
    assert (a.state, a.y, a.deck) == (S_RISE, 180, 230)
    assert a.slams == 1


def test_the_deck_bobs_with_the_sine_table_period_128(level) -> None:
    state, a = big(level)
    a.state, a.y16, a.phase = S_HOLD, 100 << 16, 248
    step(state, a, sine=TABLE)  # phase 256: S = 16384: bob +10
    assert (a.bob_px, a.deck) == (10, deck_y(100, 10)) and a.deck == 160
    a.phase = 768 - 8
    step(state, a, sine=TABLE)  # phase 768: bob -10
    assert (a.bob_px, a.deck) == (-10, 140)
    state2, b = big(level)
    step(state2, b, sine=None)  # no table (a world without LOMAX.EXE): no bob
    assert b.bob_px == 0
    assert ak.bob(TABLE, 0) == 0 and ak.bob(TABLE, 1024 + 256) == 10


def test_the_rise_is_y_minus_one_per_tick_and_ends_at_minus_60(level) -> None:
    state, a = big(level)
    a.state, a.y16 = S_RISE, -58 << 16
    step(state, a)
    assert (a.form, a.y) == (BIG, -59)
    step(state, a)  # y = -60: 0x41A750 picks the next word: a BOSS again
    assert (a.form, a.counter, a.y, a.timer, a.state) == (0, 3, -100, 780, 0)
    assert a.x == state.camera.cam_x + 450 and a.bombs_left == 5


def test_the_hull_texture_drifts_one_and_a_half_pixels_a_tick(level) -> None:
    state, a = big(level)
    t0 = a.texture16
    step(state, a, n=2)
    assert a.texture16 - t0 == 2 * 0x18000


def test_the_hull_tiles_are_144_apart_and_start_left_of_the_view(level) -> None:
    # r = the truncated remainder of ((+0x80 >> 16) - cam.x) by 144
    assert [ak.tile_origin_x(0, 1000, i) for i in range(5)] == [720, 864, 1008, 1152, 1296]  # r -136
    assert ak.tile_origin_x(10 << 16, 1000, 0) == 1000 - 126 - 144  # r = -990 % 144 truncated: -126
    assert ak.tile_origin_x(300 << 16, 100, 0) == 100 + 56 - 144  # r = 200 % 144 = 56
    assert ak.tile_count(320) == 5 and ak.tile_count(480) == 6  # a wide view needs more tiles [H]
    for cam_x in (0, 1, 143, 144, 700):
        for tex in (0, 77, 500):
            xs = [ak.tile_origin_x(tex << 16, cam_x, i) for i in range(5)]
            assert xs[0] < cam_x and xs[-1] + 72 >= cam_x + 320  # the five tiles span the 320 view


# --- EndSpikes at the camera test (§2.63.h step 3), K6 ---------------------------------------------


def test_endspikes_are_made_at_the_four_camera_values_in_any_state(level) -> None:
    state, a = big(level)
    for state_no, cam_x in ((S_WAIT, 610), (S_DESCEND, 770), (S_HOLD, 20), (S_SLAM, 290), (S_RISE, 610)):
        a.state = state_no
        state.camera.cam_x = cam_x  # X = cam.x mod 896 + 350 = 960, 1120, 370, 640
        before = a.spikes_made
        step(state, a, x_test=ak.camera_test_x(cam_x, 896))
        assert a.spikes_made == before + 1, state_no
        sp = a.children[-1]
        assert (sp.kind, sp.x, sp.y) == (ak.ENDSPIKES, cam_x + 350, 224)
    assert end_spikes_due(610, 896) and not end_spikes_due(611, 896)
    n = a.spikes_made
    step(state, a, x_test=961)
    assert a.spikes_made == n


# --- K8: the slam --------------------------------------------------------------------------------


def test_k8_the_slam_shakes_sounds_and_throws_16_pieces(level) -> None:
    state, a = big(level, cam_x=300)
    a.rng = Stub(0x25)  # delay 5, x (0x25 * 340 // 255 - 10), vx -5 * 4096, vy -5 * 2048
    a.state, a.y16, a.deck = S_SLAM, 180 << 16, 0
    state.shake = 0
    step(state, a)  # deck 230
    assert state.shake == 10
    sound = state.sounds[-1]
    assert (sound.id, sound.x, sound.y) == (0x4B, None, None)  # 0x40D570(-1, 0x4B, 10)
    assert len(a.slam) == 16
    sl = a.slam[0]
    assert (sl.delay, sl.vx16, sl.vy16) == (5, -5 * 4096, -5 * 2048)
    assert sl.x16 >> 16 == 300 + 0x25 * 340 // 255 - 10 and sl.y16 >> 16 == 230 - 10
    assert a.rng.calls == 16 * 4


def test_the_slam_debris_waits_then_moves_without_gravity_and_ends_with_its_clip(level) -> None:
    state, a = big(level)
    a.slam.append(ak.Slam(100 << 16, 200 << 16, -4096, -2048, delay=2))
    for _ in range(2):
        ak.update_children(state, a)
    sl = a.slam[0]
    assert (sl.x16, sl.y16, sl.delay, sl.pos) == (100 << 16, 200 << 16, 0, 0)  # still hidden
    for k in range(1, 6):
        ak.update_children(state, a)
        assert (sl.x16, sl.y16) == ((100 << 16) - 4096 * k, (200 << 16) - 2048 * k)  # no gravity
    ak.update_children(state, a)  # the 6th step: TAIL's three poses at rate 128 are over
    assert a.slam == []


# --- the hull on the hero (step 9, the crush table) ------------------------------------------------


def hero_top(state) -> int:
    return ak._hero_top(state)


@pytest.mark.parametrize(
    ("kw", "want"),
    [
        (dict(top=160, deck=110, dying=False, hurt_timer=0, airborne=False, rising=False), "none"),
        (dict(top=160, deck=159, dying=False, hurt_timer=0, airborne=False, rising=False), "none"),
        (dict(top=160, deck=160, dying=False, hurt_timer=0, airborne=False, rising=False), "death"),
        (dict(top=160, deck=161, dying=False, hurt_timer=0, airborne=False, rising=False), "death"),
        (dict(top=160, deck=170, dying=False, hurt_timer=0, airborne=True, rising=False), "push"),
        (dict(top=160, deck=170, dying=False, hurt_timer=0, airborne=False, rising=True), "none"),
        (dict(top=160, deck=170, dying=False, hurt_timer=0, airborne=True, rising=True), "push"),
        (dict(top=160, deck=170, dying=True, hurt_timer=0, airborne=False, rising=False), "none"),
        (dict(top=160, deck=170, dying=False, hurt_timer=5, airborne=False, rising=False), "none"),
        (dict(top=160, deck=170, dying=False, hurt_timer=-3, airborne=False, rising=False), "death"),
    ],
)
def test_crush_action_table(kw, want: str) -> None:
    assert crush_action(**kw) == want


def test_a_grounded_hero_under_the_deck_dies_even_with_the_helmet(level) -> None:
    state, a = big(level, hero_x=250)
    state.helmet = True
    a.state, a.deck = S_HOLD, hero_top(state)  # the deck reaches the top of his box
    ak._crush(state, a)
    assert state.death_timer == 300 and state.hurt_timer == 1000 and state.player.vy == -3.0
    assert not state.helmet and not state.helmet_flying and not state.player.on_ground
    assert a.crushes == 1 and "airship hull" in state.contacts[-1]
    assert state.sounds[-1].id == 0x20  # OHNO
    ak._crush(state, a)
    assert a.crushes == 1  # the death timer is running: nothing more


def test_a_hero_above_the_deck_is_left_alone(level) -> None:
    state, a = big(level)
    a.state, a.deck = S_HOLD, hero_top(state) - 1
    ak._crush(state, a)
    assert state.death_timer == 0 and a.crushes == 0 and a.pushes == 0


def test_an_airborne_hero_is_pushed_down_at_half_a_pixel_per_tick(level) -> None:
    state, a = big(level)
    place_hero(state, 250, FLOOR - 30, vy=0.0, ground=False)
    a.state, a.deck = S_SLAM, 10_000
    ak._crush(state, a)
    assert state.player.vy == 0.5 and a.pushes == 1 and state.death_timer == 0
    state.player.vy = 0x9000 / 0x10000  # faster than 0.5: unchanged
    ak._crush(state, a)
    assert state.player.vy == 0x9000 / 0x10000
    state.player.vy = -4.0  # rising fast: clamped up to 0.5
    ak._crush(state, a)
    assert state.player.vy == 0.5


def test_a_rising_hull_does_not_kill_a_grounded_hero(level) -> None:
    state, a = big(level)
    a.state, a.deck = S_RISE, 10_000
    ak._crush(state, a)
    assert state.death_timer == 0 and a.crushes == 0


def test_the_hurt_window_and_the_death_timer_protect(level) -> None:
    state, a = big(level)
    a.state, a.deck = S_HOLD, 10_000
    state.hurt_timer = 5  # 0x59E938 > 0
    ak._crush(state, a)
    assert state.death_timer == 0
    state.hurt_timer, state.death_timer = 0, 50
    ak._crush(state, a)
    assert a.crushes == 0 and state.death_timer == 50
    state.death_timer = 0
    state.game_over = True
    ak._crush(state, a)
    assert a.crushes == 0


def test_the_crush_runs_every_tick_in_every_state_of_update_big(level) -> None:
    state, a = big(level, hero_x=250)
    a.state, a.y16 = S_HOLD, 150 << 16  # deck = 200: above the hero's top (feet 224 - 41 = 183)? no: below
    step(state, a)
    assert state.death_timer == 300  # top 183 <= deck 200 in the hold: the hull is on him


# --- the Obstacle's blast and what hurts the hero -------------------------------------------------


def test_a_flagged_obstacle_is_removed_and_explodes(level) -> None:
    state, a = started(level)
    ob = Child(ak.OBSTACLE, 700, 216, hit=True)
    other = Child(ak.OBSTACLE, 720, 216)
    state.camera.cam_x = 600
    a.children += [ob, other]
    ak.update_children(state, a)
    assert a.children == [other]
    (ex,) = a.explosions
    assert (ex.x, ex.y, ex.hurting) == (700, 216, True)
    assert len(a.blast_debris) == 8
    assert state.sounds[-1].id == 0x0A


def test_the_blast_hurts_for_ten_ticks_even_a_spinning_hero(level) -> None:
    state, a = started(level)
    state.camera.cam_x = 600
    place_hero(state, 700, 216)
    a.children.append(Child(ak.OBSTACLE, 700, 216, hit=True))
    ak.update_children(state, a)
    (src,) = list(ak.airship_hurt_sources(state))
    assert (src.box, src.origin, src.closed, src.stompable) == ((-38, -41, 39, 34), (700, 216), True, False)
    assert src.ignores_spin_exemption and src.label == "airship blast"
    for _ in range(9):
        ak.update_children(state, a)
    assert [s.label for s in ak.airship_hurt_sources(state)] == ["airship blast"]
    ak.update_children(state, a)  # the 10th update clears the flags
    assert list(ak.airship_hurt_sources(state)) == []


def test_a_bomb_hurts_only_in_its_window_and_a_spin_protects(level) -> None:
    state, a = started(level)
    b = Bomb(600, 200, 600, 0)
    a.bombs.append(b)
    assert list(ak.airship_hurt_sources(state)) == []
    b.hurting = True
    (src,) = list(ak.airship_hurt_sources(state))
    assert (src.box, src.origin) == ((-10, -23, 10, 5), (600, 200))
    assert not src.ignores_spin_exemption and src.closed and not src.stompable
    place_hero(state, 600, 205)
    state.spin_seen_by_targets = True
    step_contact(state)
    assert state.death_timer == 0 and state.hurt_timer == 0  # a SPIN skips a 0x20-only source
    state.spin_seen_by_targets = False
    state.helmet = True
    step_contact(state)
    assert not state.helmet and state.hurt_timer == 180 and "airship bomb" in state.contacts[-1]


def test_the_spikes_hurt_a_spinning_hero_and_a_death_has_a_name(level) -> None:
    state, a = started(level)
    a.children.append(Child(ak.ENDSPIKES, 620, 224))
    (src,) = list(ak.airship_hurt_sources(state))
    assert (src.box, src.ignores_spin_exemption) == ((-19, -19, 17, -1), True)
    place_hero(state, 625, 224)
    state.spin_seen_by_targets = True  # 0x200000: not exempted
    state.helmet = False
    step_contact(state)
    assert state.death_timer > 0
    from lomax_modern.engine.contact import HURT_BY_AIRSHIP_SPIKES, HURT_BY_NAMES

    assert state.hurt_by == HURT_BY_AIRSHIP_SPIKES and HURT_BY_NAMES[state.hurt_by] == "airship spikes"


def test_the_children_scroll_out_of_the_window_and_are_released(level) -> None:
    state, a = started(level)
    state.camera.cam_x = 1000
    a.children += [Child(ak.ENDSPIKES, 1350, 224), Child(ak.ENDSPIKES, 700, 224)]  # inside / 300 behind
    state.tick_count = 3  # the class-0 despawn phase (tick % 3 == 0) [H]
    ak.update_children(state, a)
    assert [c.x for c in a.children] == [1350]
    state.tick_count = 4
    a.children.append(Child(ak.ENDSPIKES, 100, 224))
    ak.update_children(state, a)  # not its phase: kept until the next one
    assert len(a.children) == 2


def test_the_pot_made_by_the_airship_is_released_with_the_class_1_window(level) -> None:
    state, a = started(level)
    state.camera.cam_x = 1000
    a.rng = Stub(0)
    a.pot_timer = 1
    state.camera.cam_x = 560
    ak._spawner(state, a, 910)
    assert len(state.entities.pots) == 1
    state.camera.cam_x = 1100
    state.tick_count = 4  # tick % 3 == 1: class 1's phase
    assert ak._prune_pots(state) == 1 and state.entities.pots == []
