"""S0-05: the Mega platform's init and update (docs/file-formats.md §2.39.g-h).

The path tests use the synthetic triangle table of §2.39.h and a fake hero that follows the
platform the way ``step_player`` leaves him (feet on the claimed surface).  No game bytes.
"""

from __future__ import annotations

from tests.fixtures.mega import BOX, Sim, make, triangle  # noqa: F401

# --- init (§2.39.g table) ----------------------------------------------------------------------


def test_init_fields_follow_the_flags() -> None:
    m = make(2624, 435, 0x3, (0, 80, 0, 8, 64))
    assert (m.running, m.once, m.sink) == (
        False,
        True,
        False,
    )  # wait for the hero + once
    assert (m.amp_y, m.step_y, m.amp_x, m.step_x, m.spacing) == (80, 8, 0, 0, 64)
    assert (m.origin_x, m.origin_y) == (2624, 435) and (m.x, m.y) == (2624, 435)
    m = make(0, 0, 0x0, (0, 0, 0, 0, 0))
    assert (m.running, m.once) == (True, False)  # free running
    m = make(0, 0, 0x2, (0, 0, 0, 0, 0))
    assert (m.running, m.once) == (True, False)  # flag 2 alone is cleared
    m = make(0, 0, 0x5, (0, 0, 0, 50, 0))
    assert (m.running, m.sink) == (False, True)  # 4 overrides 1
    m = make(0, 0, 0x6, (0, 0, 0, 50, 0))
    assert (m.running, m.once, m.sink) == (False, True, True)


def test_params_are_signed_words_and_wobble_rules() -> None:
    from lomax_modern.engine.megaplatform import _s16

    assert _s16(0xFFF8) == -8 and _s16(80) == 80
    assert make(0, 0, 0x8, (0,) * 5, w_a=0x53).wobble is False  # W_A & 0xF = 3
    assert make(0, 0, 0x8, (0,) * 5, w_a=0x55).wobble is True
    assert make(0, 0, 0x0, (0,) * 5, w_a=0x55).wobble is False
    assert make(0, 0, 0x10, (0,) * 5, w_a=0x55).flag400000 is True
    assert make(0, 0, 0x10, (0,) * 5, w_a=0x54).flag400000 is False


# --- path mode, vertical (placement 41) ---------------------------------------------------------

ONCE = {1: 0, 2: 0, 3: 1, 4: 2, 5: 3, 8: 7, 16: 17, 32: 37, 33: 38, 34: 40, 35: 38}
ONCE |= {48: 22, 60: 7, 64: 4, 65: 3, 66: 3, 70: 1, 75: 0}
STAY = {
    1: 0,
    2: 0,
    3: 1,
    4: 2,
    5: 3,
    8: 7,
    16: 17,
    32: 37,
    34: 40,
    64: 2,
    66: 0,
    96: -37,
}
STAY |= {98: -40, 128: -2, 129: -1, 130: 0, 131: 1, 160: 37, 192: 2, 258: 0}


def test_hero_on_tick_one_only_known_answers() -> None:
    sim = Sim(make(2624, 435, 0x3, (0, 80, 0, 8, 64)), triangle())
    series = sim.run(80, lambda t: t == 1)
    assert {t: series[t][1] for t in ONCE} == ONCE
    assert all(series[t][0] == 0 for t in series)


def test_platform_starts_two_ticks_after_the_claim_and_stops_at_78() -> None:
    sim = Sim(make(2624, 435, 0x3, (0, 80, 0, 8, 64)), triangle())
    flags = {}
    series = {}
    for t in range(1, 90):
        sim.tick(t == 1)
        flags[t] = (sim.m.running, sim.m.ph_y)
        series[t] = sim.m.y - sim.m.origin_y
    assert flags[1][0] is True and series[1] == series[2] == 0 and series[3] == 1
    assert series[72] != 0 and all(series[t] == 0 for t in range(73, 90))
    assert flags[77][0] is True and flags[78] == (False, 0)
    assert flags[90 - 1] == (False, 0)


def test_hero_staying_on_never_stops() -> None:
    sim = Sim(make(2624, 435, 0x3, (0, 80, 0, 8, 64)), triangle())
    series = sim.run(300, lambda t: True)
    assert {t: series[t][1] for t in STAY} == STAY
    assert sim.m.running


def test_horizontal_platform_has_the_same_series_in_x() -> None:
    sim = Sim(make(2877, 459, 0x3, (80, 0, 8, 0, 64)), triangle())
    series = sim.run(80, lambda t: t == 1)
    assert {t: series[t][0] for t in ONCE} == ONCE
    assert all(series[t][1] == 0 for t in series)


def test_a_free_running_platform_starts_at_once_and_never_stops() -> None:
    sim = Sim(make(100, 300, 0x0, (0, 80, 0, 8, 0)), triangle())
    series = sim.run(300, lambda t: False)
    assert series[1][1] == 0 and series[2][1] == 1  # first displacement one tick after
    assert sim.m.running and max(v[1] for v in series.values()) == 40


def test_without_a_table_the_platform_stays_at_its_origin_and_is_claimable() -> None:
    sim = Sim(make(2624, 435, 0x0, (0, 80, 0, 8, 0)), None)
    series = sim.run(50, lambda t: True)
    assert set(series.values()) == {(0, 0)}
    assert sim.support.claimed is sim.m


# --- sink mode (placements 40 / 89) --------------------------------------------------------------

SINK = {1: 0, 2: 0, 3: 0, 4: 1, 5: 1, 6: 2, 7: 2, 8: 3, 10: 4, 20: 9, 50: 24, 100: 49}
SINK |= {200: 99, 400: 199}


def test_sink_mode_dy_with_the_hero_on() -> None:
    sim = Sim(make(2407, 436, 0x6, (0, 0, 0, 50, 64)), None)
    series = sim.run(400, lambda t: True)
    assert {t: series[t][1] for t in SINK} == SINK
    assert all(series[t][1] == (32750 * (t - 1)) // 65536 for t in series)


def test_sink_rises_back_with_flag_2() -> None:
    sim = Sim(make(2407, 436, 0x6, (0, 0, 0, 50, 64)), None)
    series = sim.run(200, lambda t: t <= 100)
    assert (series[100][1], series[101][1], series[102][1]) == (49, 49, 49)
    assert series[150][1] == 25 and series[200][1] == 0
    assert sim.m.y == sim.m.origin_y


def test_sink_without_flag_2_stays_down() -> None:
    sim = Sim(make(4110, 659, 0x2205 & 0x7, (0, 0, 0, 50, 0)), None)  # 0x4 + 0x1: moot
    series = sim.run(300, lambda t: t <= 100)
    assert series[100][1] == series[300][1] == 49


# --- truncation and the order of the phase -----------------------------------------------------------


def test_truncation_is_toward_zero_for_a_negative_displacement() -> None:
    # T[768] = -T[256] = -16384; with amp 3: -16384 * 3 / 32768 = -1.5 -> -1 (floor would be -2)
    table = triangle()
    m = make(100, 300, 0x0, (0, 3, 0, 256, 0))  # step 256: phase 256, 512, 768, ...
    sim = Sim(m, table)
    sim.tick(False)  # phase 0 target, advance to 256
    sim.tick(False)  # target from phase 256: +1.5 -> 1
    assert m.y - m.origin_y == 1
    sim.tick(False)  # target from phase 512 = 0
    sim.tick(False)  # target from phase 768: -1.5 -> -1
    assert m.y - m.origin_y == -1


def test_the_target_uses_the_phase_before_the_advance() -> None:
    m = make(100, 300, 0x0, (0, 80, 0, 8, 0))
    sim = Sim(m, triangle())
    sim.tick(False)
    assert m.y == m.origin_y and m.ph_y == 8  # target of phase 0, then advanced
    sim.tick(False)
    assert m.y - m.origin_y == (64 * 8 * 80) // 32768  # T[8] * 80 / 32768 = 1


def test_a_touch_keeps_a_stopping_platform_running() -> None:
    # near the end of a half turn the stop logic would park it, but only without the hero
    m = make(2624, 435, 0x3, (0, 80, 0, 8, 64))
    sim = Sim(m, triangle())
    sim.run(40, lambda t: True)
    assert m.running
    sim.run(100, lambda t: True)
    assert m.running
