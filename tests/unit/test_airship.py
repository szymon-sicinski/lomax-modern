"""LV-31: the ``Airship`` (docs/file-formats.md §2.63) against the known answers of §2.63.l.

Synthetic fixtures only (:mod:`tests.fixtures.lv31`): the numbers of the section are the parameters
and the expected values; the pixels are made up.  The random stream is stubbed wherever a value
depends on it (§2.63.o f): a test fixes the draw, never the original's value.
"""

from __future__ import annotations

import dataclasses

import pytest

from lomax_modern.engine import airship as ak
from lomax_modern.engine.airship import (
    BIG,
    BOSS,
    Bomb,
    Child,
    bomb_hurts,
    bomb_layer,
    bomb_size,
    bomb_x,
    crush_action,
    deck_y,
    distance_word,
    hold_window,
    rebase_shift,
    step_airship,
    step_word,
    sway_step,
    tile_count,
    tile_origin_x,
)
from lomax_modern.engine.contact import step_contact
from lomax_modern.engine.finale import camera_test_x
from lomax_modern.engine.state import capture, restore
from tests.fixtures.lv08 import TABLE
from tests.fixtures.lv14a import place_hero
from tests.fixtures.lv31 import FLOOR, airship_level, airship_state, run, started


class Stub:
    """A random stream that answers a fixed value (the stubs of §2.63.l)."""

    def __init__(self, *values: int) -> None:
        self.values = list(values) or [0]
        self.state = 0
        self.calls = 0

    def __call__(self) -> int:
        self.calls += 1
        return self.values[min(self.calls - 1, len(self.values) - 1)]


@pytest.fixture
def level(tmp_path):
    return airship_level(tmp_path)


# --- the art resolves ----------------------------------------------------------------------------


def test_the_placement_makes_an_airship_and_its_art_resolves(level) -> None:
    art = level.airship_art
    assert art is not None
    assert (len(art.boss.poses), len(art.bomb.poses), len(art.big.poses), len(art.tail.poses)) == (
        1,
        2,
        1,
        3,
    )
    assert art.bomb_box == (-10, -23, 10, 5) and art.obstacle_box == (-15, -57, 15, 0)
    assert art.spikes_box == (-19, -19, 17, -1) and art.eins_box == (-38, -41, 39, 34)
    state = airship_state(level)
    a = state.entities.airship
    assert a is not None and (a.place_x, a.place_y, a.flags, a.spawned) == (537, 30, 0, False)


def test_no_art_no_airship(tmp_path) -> None:
    bare = airship_level(tmp_path, extras=False, main=False)
    assert bare.airship_art is not None  # the Airship's own four clips are enough
    assert bare.airship_art.obstacle is None and bare.airship_art.spikes is None
    assert bare.airship_art.eins is None
    state = airship_state(bare)
    step_airship(state)  # nothing to draw or hurt with, but nothing breaks
    assert state.entities.airship is not None
    state.entities.airship = None
    step_airship(state)


# --- §2.63.d: the step table, the re-base, the init ----------------------------------------------


def test_the_step_table_is_boss_and_big_ten_steps_then_again() -> None:
    counter, words = 0, []
    for _ in range(21):
        word, counter = step_word(counter)
        words.append(word)
    assert words[:10] == [2, 0, 2, 0, 2, 0, 2, 0, 2, 0] and words[10:20] == words[:10]
    assert words[20] == 2  # the 21st is a BOSS again
    c = 0
    for n in range(1, 10):
        _, c = step_word(c)
        assert c == n
    assert step_word(9) == (0, 0)  # the counter wraps to 0 when it reaches 10


@pytest.mark.parametrize(
    ("cam_x", "shift", "after"),
    [(26_879, 0, 26_879), (26_880, 25_984, 896), (27_000, 25_984, 1_016), (40_000, 38_528, 1_472)],
)
def test_the_rebase_rows(cam_x: int, shift: int, after: int) -> None:
    assert rebase_shift(cam_x, 896) == shift and cam_x - shift == after


def test_the_rebase_moves_the_camera_the_hero_and_what_the_airship_owns(level) -> None:
    state, a = started(level, cam_x=150)
    state.camera.cam_x = 27_000
    state.player.x = 27_160.0
    a.x16 = 27_450 << 16
    a.children.append(Child("Obstacle", 30_000, 216))
    a.bombs.append(Bomb(27_300, 200, 27_300, 5))
    ak.start_form(state, a)  # a phase boundary: 0x41A750 re-bases first
    assert state.camera.cam_x == 1_016 and state.player.x == 1_176.0
    assert a.children[0].x == 30_000 - 25_984 and a.bombs[0].x == 27_300 - 25_984
    assert a.log and "25984" in a.log[0]


def test_the_init_known_answers_for_the_boss(level) -> None:
    state, a = started(level, cam_x=150)
    assert (a.form, a.x, a.y, a.state, a.timer) == (BOSS, 600, -100, 0, 780)
    assert (a.vx16, a.vy16, a.near, a.bombs_left, a.distance) == (0, 0, 0, 5, 1000)
    assert (a.sway, a.sway_v, a.sway_t, a.pot_timer, a.counter) == (0, 8, 10, 300, 1)
    assert a.hit_countdown == 0 and not a.hit_pending


def test_the_airship_wakes_in_the_window_on_a_phase_tick(level) -> None:
    """Placement (537, 30), flags 0: margins (80, 80), the inner no-pop box excludes it: it is
    made while cam.x is in [137, 176] (§2.63.b, derived)."""
    state = airship_state(level, cam_x=0)
    woke = []
    for cam_x in range(0, 300):
        state.camera.cam_x = cam_x
        state.tick_count = cam_x  # one tick per camera step
        step_airship(state)
        if state.entities.airship.spawned:
            woke.append(cam_x)
            break
    assert woke == [140]  # the first phase-0 tick (tick % 4 == 0) at or after cam.x 137
    a = state.entities.airship
    step_airship(state)  # the next tick updates it
    assert a.x == 140 + 450 - 1  # created at cam.x 140: the first chase step moved it 1 px left


# --- §2.63.e: the BOSS path (K2) -----------------------------------------------------------------

#: tick t -> (dx, y) of §2.63.e's known-answer table [M]
BOSS_PATH = {
    1: (448, -100), 10: (436, -97), 20: (416, -87), 40: (367, -58), 60: (317, -28),
    80: (274, 2), 100: (242, 29), 150: (196, 68), 200: (175, 85), 300: (161, 97),
    400: (158, 99), 500: (157, 100), 779: (157, 100), 780: (158, 99), 800: (144, 85),
    850: (16, -6), 900: (-81, -57), 958: (-130, -83),
}  # fmt: skip


@pytest.fixture(scope="module")
def boss_run(tmp_path_factory):
    """One run of a whole ``BOSS`` form (959 ticks) with the hero standing at x 250; per-tick rows."""
    level = airship_level(tmp_path_factory.mktemp("boss"))
    state, a = started(level, cam_x=150)
    rows: dict[int, dict] = {}
    bombs: list[int] = []
    made = [0]

    def record(n: int) -> None:
        rows[n] = {
            "dx": a.x - state.camera.cam_x,
            "y": a.y,
            "form": a.form,
            "state": a.state,
            "timer": a.timer,
            "near": a.near,
            "distance": a.distance,
            "sway": (a.sway, a.sway_v),
            "angle": a.angle,
            "centred": a.centred,
            "bombs_left": a.bombs_left,
        }
        if a.bombs_made != made[0]:
            made[0] = a.bombs_made
            bombs.append(n)

    run(state, 959, hero_x=250, each=record)
    return rows, bombs, a


@pytest.mark.parametrize("t", sorted(BOSS_PATH))
def test_k2_the_boss_path_per_tick(boss_run, t: int) -> None:
    rows, _bombs, _a = boss_run
    assert (rows[t]["dx"], rows[t]["y"]) == BOSS_PATH[t]


def test_k2_timers_states_and_the_959_tick_length(boss_run) -> None:
    rows, _bombs, a = boss_run
    assert rows[1]["timer"] == 779 and rows[779]["timer"] == 1 and rows[779]["state"] == 0
    assert (rows[780]["state"], rows[780]["timer"]) == (1, 179)  # the switch tick leaves at once
    assert rows[958]["form"] == BOSS and rows[958]["timer"] == 1
    assert rows[959]["form"] == BIG  # the update at t = 959 calls 0x41A750: the hull begins
    assert (a.form, a.state, a.timer, a.y) == (BIG, 0, 120, -60)
    assert a.counter == 2  # the step table is on its second word


def test_k2_the_steady_lag_marks_the_airship_centred(boss_run) -> None:
    rows, *_ = boss_run
    assert rows[500]["distance"] == 1015 and rows[500]["centred"]
    assert rows[1]["distance"] == 1000 + 5 * (448 - 160)  # tick 1 ends with the far value ...
    assert rows[1]["centred"] and not rows[2]["centred"]  # ... step 3 reads the init's 1000 first


def test_k2_the_near_counter_starts_at_185_and_the_bombs_follow_every_64(boss_run) -> None:
    rows, bombs, _a = boss_run
    assert rows[184]["near"] == 0 and rows[185]["near"] == 1
    assert bombs == [248, 312, 376, 440, 504]  # whatever the hero does; five, then no more
    assert rows[958]["bombs_left"] == 0


def test_k3_the_sway(boss_run) -> None:
    rows, *_ = boss_run
    assert [rows[n]["sway"] for n in (1, 2, 3)] == [(8, 9), (17, 10), (27, 10)]
    assert rows[10]["sway"][0] == 97 and rows[20]["sway"][0] == 152
    assert rows[60]["sway"][0] == -148 and rows[100]["sway"][0] == 152  # period 80
    assert rows[20]["angle"] == 15 and rows[60]["angle"] == -14


def test_sway_step_reverses_the_target_at_the_limits_and_moves_one_toward_it() -> None:
    assert sway_step(0, 8, 10) == (8, 9, 10, 0)
    assert sway_step(95, 10, 10) == (105, 9, -10, 10)  # the target flips, ac moves 1 toward it
    assert sway_step(-95, -10, -10) == (-105, -9, 10, -10)


def test_distance_word_is_1000_at_the_centre_plus_5_per_px() -> None:
    assert distance_word(160 + 1000, 1000) == 1000
    assert distance_word(1160 + 3, 1000) == 1015
    assert distance_word(1000 - 130, 1000) == 1000 + 5 * 290
    assert distance_word(1160, 1000, centre=240) == 1000 + 5 * 80  # the wide view's centre


# --- §2.63.g: the bomb (K4, K5) ------------------------------------------------------------------

#: k -> size [M]
BOMB_SIZES = {
    1: 335, 10: 352, 20: 375, 30: 400, 40: 428, 50: 461, 60: 500, 70: 545, 80: 600, 90: 666,
    100: 750, 110: 857, 117: 952, 118: 967, 119: 983, 120: 1000, 121: 1016, 122: 1034, 123: 1052,
    130: 1200, 140: 1500,
}  # fmt: skip


def test_k4_the_bomb_size_per_tick_and_the_six_tick_window() -> None:
    for k, size in BOMB_SIZES.items():
        assert bomb_size(150 - k) == size, k
    assert [k for k in range(1, 150) if bomb_hurts(bomb_size(150 - k))] == list(range(117, 123))
    assert bomb_size(0) == 2000  # k = 150: removed


def test_bomb_x_lands_where_the_hero_was_plus_a_pixel_per_tick(level) -> None:
    """x = anchor + aim at size 1000 (k = 120): hero x(release) + 120; at size 333 it is the anchor."""
    assert bomb_x(600, 70, 333) == 600 and bomb_x(600, 70, 1000) == 670
    state, a = started(level, cam_x=150)
    b = Bomb(600, 200, 600, -90)  # a hero 90 px behind the Airship at the release
    xs = []
    for _ in range(150):
        alive = ak.update_bomb(state, a, b)
        xs.append(b.x)
        if not alive:
            break
    assert b.age == 150 and b.size == 2000 and xs[119] == 600 + 120 - 90  # k = 120


def test_bomb_layers_for_the_draw() -> None:
    assert [bomb_layer(s) for s in (335, 500, 750, 999)] == [22, 18, 13, 9]
    assert bomb_layer(1000) == 2 and bomb_layer(1500) == 2


def test_the_release_makes_a_bomb_a_puff_and_a_sound(level) -> None:
    state, a = started(level, cam_x=150, hero_x=320)
    a.x16, a.y16 = 600 << 16, 100 << 16
    ak._release_bomb(state, a)
    (b,) = a.bombs
    assert (b.x, b.y, b.anchor, b.aim, b.c) == (600, 200, 600, 320 - 600, 150)  # y + 100
    (puff,) = a.smoke
    assert (puff.x, puff.y, puff.size, puff.vx16) == (600, 200, 600, 0x10000)
    assert a.bombs_left == 4 and a.bombs_made == 1
    assert [e.id for e in state.sounds][-1] == 0x4C


def _struck_run(state, a, obstacle_at_c: int = 29):
    """K5: ``0x414280`` is forced to find an Obstacle at ``c`` (the original's own run did that)."""
    obstacle = Child(ak.OBSTACLE, 700, 216)
    a.children.append(obstacle)
    real = ak._bomb_hits_obstacle
    ak._bomb_hits_obstacle = lambda a_, art, b: obstacle if b.c == obstacle_at_c else None
    try:
        b = Bomb(600, 193, 600, 0)
        a.bombs.append(b)
        trace = []
        for k in range(1, 400):
            state.tick_count += 1
            alive = ak.update_bomb(state, a, b)
            trace.append((k, b.c, b.size, b.y, b.branch))
            if not alive:
                return b, trace, obstacle
    finally:
        ak._bomb_hits_obstacle = real
    raise AssertionError("the bomb never left")


def test_k5_a_struck_bomb_rises_a_pixel_a_tick_and_flags_a_centred_airship(level) -> None:
    state, a = started(level, cam_x=150)
    a.centred = True
    b, trace, obstacle = _struck_run(state, a)
    assert obstacle.hit and a.hit_pending and a.hits_flagged == 1
    struck = next(row for row in trace if row[4] == 1)
    assert struck[1] == 29 and struck[0] == 121  # the tick after the strike it flies back
    k, c, size, y, _ = trace[-1]
    assert (c, k) == (129, 221)  # flagged on the tick c reaches 129, the previous size was 379
    assert bomb_size(128) == 379 and y == 193 - (c - 29)  # y falls by 1 per tick from 193


def test_k5_an_uncentred_airship_is_not_flagged_and_the_bomb_flies_on(level) -> None:
    state, a = started(level, cam_x=150)
    a.centred = False
    b, trace, _ = _struck_run(state, a)
    assert not a.hit_pending and a.hits_flagged == 0
    assert trace[-1][1] == 271 and trace[-1][2] < 200  # removed at size < 200 (c > 270)


def test_a_bomb_finds_the_obstacle_by_box_overlap(level) -> None:
    state, a = started(level, cam_x=150)
    art = level.airship_art
    near, far = Child(ak.OBSTACLE, 700, 216), Child(ak.OBSTACLE, 760, 216)
    a.children += [far, near]
    b = Bomb(700 + 24, 200, 0, 0)  # box (-10, ..) against (-15, ..): overlap needs |dx| < 25
    assert ak._bomb_hits_obstacle(a, art, b) is near
    b.x = 700 + 25
    assert ak._bomb_hits_obstacle(a, art, b) is None
    b.x, b.y = 700, 100  # above the Obstacle's box (y 159..216)
    assert ak._bomb_hits_obstacle(a, art, b) is None
    near.hit = True  # flagged already: the bit 0x800000 is cleared
    b.x, b.y = 700, 200
    assert ak._bomb_hits_obstacle(a, art, b) is None
    kinds = Child(ak.ENDSPIKES, 700, 224)
    a.children = [kinds]
    assert ak._bomb_hits_obstacle(a, art, b) is None  # only an Obstacle carries the bit


def test_the_bomb_sets_the_branch_on_the_first_overlap_in_the_window(level) -> None:
    state, a = started(level, cam_x=150)
    a.children.append(Child(ak.OBSTACLE, 600, 216))
    b = Bomb(600, 200, 600, 0, c=34)  # next tick c = 33: size 952, in the window
    assert ak.update_bomb(state, a, b) and b.branch == 1 and a.children[0].hit
    b2 = Bomb(600, 200, 600, 0, c=40)  # c = 39: size 869: out of the window, no query
    a.children.append(Child(ak.OBSTACLE, 600, 216))
    assert ak.update_bomb(state, a, b2) and b2.branch == 0


# --- §2.63.f: what it makes (K6) -----------------------------------------------------------------


def test_k6_the_obstacle_ticks_and_the_pot(level) -> None:
    """The first form (cam.x 150 at the init): Obstacles at t = 90, 200, 460, 700 (cam.x 240, 350,
    610, 850), the first pot at t = 410 (cam.x 560, X 910)."""
    state, a = started(level, cam_x=150, hero_x=250)
    a.rng = Stub(0)  # the pot timer 1200 + 0
    seen: dict[str, list[int]] = {"obstacle": [], "pot": []}
    counts = [0, 0]

    def watch(n: int) -> None:
        if a.obstacles_made != counts[0]:
            counts[0] = a.obstacles_made
            seen["obstacle"].append(n)
        if a.pots_made != counts[1]:
            counts[1] = a.pots_made
            seen["pot"].append(n)

    run(state, 710, hero_x=250, each=watch)
    assert seen["obstacle"] == [90, 200, 460, 700]
    assert seen["pot"] == [410]
    obstacle = a.children[0]
    assert obstacle.kind == ak.OBSTACLE and obstacle.y == 216
    (pot,) = [p for p in state.entities.pots if p.gnmy_index < 0]
    assert (pot.x, pot.y, pot.p1, pot.exists, pot.state) == (560 + 350, 224, 0, True, 0)
    assert a.pot_timer == 1200 - 300  # re-armed at 410 to 1200 + 0, 300 ticks (t = 710) later


def test_obstacle_and_spike_spawn_x_values_are_the_camera_test_values(level) -> None:
    for cam_x, due in ((610, True), (850, True), (240, True), (350, True), (611, False)):
        assert (camera_test_x(cam_x, 896) in (960, 1200, 590, 700)) is due
    state, a = started(level, cam_x=150)
    state.camera.cam_x = 610
    ch = ak.make_child(state, a, ak.OBSTACLE)
    assert (ch.x, ch.y) == (610 + 350, 216)
    sp = ak.make_child(state, a, ak.ENDSPIKES)
    assert (sp.x, sp.y) == (610 + 350, 224)


def test_the_pot_timer_is_rearmed_before_the_helmet_gate(level) -> None:
    state, a = started(level, cam_x=150)
    a.rng = Stub(7)
    state.helmet = True  # the hero has one: no pot, but the timer is spent (1200 + (rnd & 255))
    a.pot_timer = 1
    state.camera.cam_x = 560  # X = 910
    ak._spawner(state, a, camera_test_x(560, 896))
    assert a.pot_timer == 1207 and a.pots_made == 0
    state.helmet = False
    state.helmet_flying = True  # 0x59E944: a helmet in flight counts as owned
    a.pot_timer = 1
    ak._spawner(state, a, 910)
    assert a.pots_made == 0
    state.helmet_flying = False
    a.pot_timer = 1
    ak._spawner(state, a, 910)
    assert a.pots_made == 1 and a.pot_timer == 1207


def test_the_pot_waits_for_its_camera_value_and_retries_every_tick(level) -> None:
    state, a = started(level, cam_x=150)
    a.rng = Stub(0)
    a.pot_timer = 2
    ak._spawner(state, a, 910)  # 2 -> 1: nothing yet
    assert a.pots_made == 0 and a.pot_timer == 1
    ak._spawner(state, a, 123)  # 1 -> 0 but X does not match: no pot, the timer stays 0
    assert a.pots_made == 0 and a.pot_timer == 0
    ak._spawner(state, a, 1160)  # a later tick with a matching X: the pot (retried every tick)
    assert a.pots_made == 1 and a.pot_timer == 1200
    ak._spawner(state, a, 680)
    assert a.pots_made == 1  # held back again for 1,200+ ticks


@pytest.mark.parametrize(
    ("x_test", "made"),
    [(910, True), (1160, True), (680, True), (909, False), (681, False), (1161, False), (960, False)],
)
def test_the_pot_is_made_only_at_its_three_camera_values(level, x_test: int, made: bool) -> None:
    state, a = started(level, cam_x=150)
    a.rng = Stub(0)
    a.pot_timer = 0
    ak._spawner(state, a, x_test)
    assert (a.pots_made == 1) is made


def test_the_bomb_window_is_open_at_both_ends() -> None:
    assert [bomb_hurts(s) for s in (949, 950, 951, 1049, 1050, 1051)] == [False, False, True, True, False, False]
