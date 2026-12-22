"""S0-08: the Seesaw tree's known answers (docs/file-formats.md §2.40.f, §2.40.h).

Synthetic fixtures only (no game bytes); the hero is the "fixed hero" of §2.40.h.
"""

from __future__ import annotations

import pytest

from lomax_modern.engine.seesaw import seesaw_cb, seesaw_rot
from tests.fixtures.seesaw import SeesawSim, seesaw

# --- init and the unridden rocking (S1) -----------------------------------------------------


def test_init_state():
    t = seesaw()
    assert (t.s, t.vel, t.tgt, t.t8c, t.t90) == (0, 50, 50, 0, 0)
    assert t.box == (-89, -1, 84, 16)


def test_unridden_first_ticks_and_the_sound():
    sim = SeesawSim()
    sim.run(40)
    assert sim.at(1) == (50, 50, 50, 0, 29) and sim.sound_ticks() == [1]
    assert sim.at(2) == (100, 50, 50, 0, 28)
    assert sim.at(3) == (150, 50, 50, 0, 27)
    assert sim.at(34) == (1700, 50, 50, 0, 0)
    assert sim.at(35) == (1748, 48, -50, 0, 0)  # a = 17 > 16: the target flips
    assert sim.at(36) == (1794, 46, -50, 0, 0)
    assert sim.at(37) == (1838, 44, -50, 0, 0)


def test_unridden_rocks_forever_between_plus_minus_2300_with_a_period_of_234():
    sim = SeesawSim()
    sim.run(600)
    s = [h[0] for h in sim.history]
    assert s[57] == 2300 and s[291] == 2300 and s[525] == 2300  # maxima (58, 292, 526)
    assert s[174] == -2300 and s[408] == -2300  # minima (175, 409)
    assert max(s) == 2300 and min(s) == -2300
    assert {h[1] for h in sim.history} <= set(range(-50, 51, 2))
    assert sim.sound_ticks() == [1, 117, 234, 351, 468, 585]


def test_unridden_draw_argument():
    sim = SeesawSim()
    args = []
    for _ in range(175):
        sim.tick()
        args.append(seesaw_rot(sim.tree))
    assert args[:5] == [
        0,
        -1,
        -1,
        -2,
        -2,
    ]  # trunc(s / -100): s = 50, 100, 150, 200, 250
    assert args[57] == -23  # the peak, s = 2300
    assert args[174] == 23


# --- ridden, fixed hero (S2) ----------------------------------------------------------------


def _ridden(relx: int, ticks: int) -> SeesawSim:
    sim = SeesawSim()
    for _ in range(ticks):
        sim.tick(relx)
    return sim


def test_ridden_left_end_relx_minus_60():
    sim = _ridden(-60, 120)
    assert sim.claimed[:118] == [True] * 118
    expect = {
        1: (48, 48),
        2: (94, 46),
        3: (138, 44),
        4: (180, 42),
        5: (220, 40),
        6: (258, 38),
        8: (328, 34),
        10: (390, 30),
        15: (510, 20),
        20: (580, 10),
        30: (570, -10),
        40: (360, -30),
        60: (-660, -70),
        80: (-2480, -110),
        100: (-5100, -150),
    }
    for tick, (s, vel) in expect.items():
        assert sim.at(tick)[:2] == (s, vel), tick
    assert sim.at(1)[2] == -240  # tgt = 4 * relx
    assert sim.first_lockout() == 119


def test_ridden_right_end_relx_plus_40():
    sim = _ridden(40, 60)
    expect = {
        1: (52, 52),
        2: (106, 54),
        3: (162, 56),
        4: (220, 58),
        5: (280, 60),
        6: (342, 62),
        8: (472, 66),
        10: (610, 70),
        15: (990, 80),
        20: (1420, 90),
        30: (2430, 110),
        40: (3640, 130),
        60: (6630, 160),
    }
    for tick, (s, vel) in expect.items():
        assert sim.at(tick)[:2] == (s, vel), tick
    assert (
        sim.at(1)[2] == 160 and sim.at(55)[1] == 160
    )  # the speed reaches the target at 55


def test_ridden_at_the_pivot_freezes_where_it_is_and_never_restores():
    sim = _ridden(0, 300)
    assert [sim.at(t)[0] for t in (1, 2, 3, 4, 5, 6, 8, 10, 15, 20)] == [
        48, 94, 138, 180, 220, 258, 328, 390, 510, 580,
    ]  # fmt: skip
    assert all(sim.at(t)[:2] == (600, 0) for t in range(30, 301))
    assert sim.first_lockout() is None


@pytest.mark.parametrize(
    ("relx", "checks"),
    [
        (10, {10: 420, 20: 820, 100: 4020, 200: 8020}),
        (-10, {10: 390, 20: 580, 30: 570, 40: 360, 60: -420, 100: -2020, 200: -6020}),
    ],
)
def test_ridden_near_the_pivot_samples(relx, checks):
    sim = _ridden(relx, 200)
    for tick, s in checks.items():
        assert sim.at(tick)[0] == s, tick


@pytest.mark.parametrize(
    ("relx", "first"),
    [
        (-80, 119), (-60, 119), (-40, 120), (-20, 155), (-10, 253),
        (10, 203), (20, 105), (40, 71), (60, 70), (80, 70),
    ],
)  # fmt: skip
def test_first_lockout_tick(relx, first):
    assert _ridden(relx, 300).first_lockout() == first


@pytest.mark.parametrize("relx", [-5, -1, 0, 1, 5])
def test_no_lockout_in_300_ticks_near_the_pivot(relx):
    assert _ridden(relx, 300).first_lockout() is None


def test_lockout_runs_t8c_9_to_1_without_a_claim_then_claims_and_locks_again():
    sim = _ridden(60, 70 + 10 * 4 + 1)
    # periods of ten ticks: 70, 80, 90, 100, 110
    assert sim.first_lockout() == 70
    for period in range(4):
        base = 70 + 10 * period
        assert sim.at(base)[3] == 10 and sim.claimed[base - 1]
        for k in range(1, 10):  # t8c 9, 8, ..., 1: no claim
            assert sim.at(base + k)[3] == 10 - k
            assert not sim.claimed[base + k - 1]
        assert sim.at(base + 9)[3] == 1
        assert (
            sim.at(base + 10)[3] == 10 and sim.claimed[base + 9]
        )  # the 10th tick claims
    assert all(sim.claimed[:70])  # supported every tick up to the first lockout
    assert sum(sim.claimed[69:110]) == 5  # then 1 tick in 10: 70, 80, 90, 100, 110


def test_the_lockout_threshold_is_strictly_beyond_80():
    sim = SeesawSim()
    sim.tree.s = 8099  # a = 80 at the start of the tick: no lockout
    sim.tree.vel = 0
    sim.tick(40)
    assert sim.tree.t8c == 0
    sim2 = SeesawSim()
    sim2.tree.s = 8100  # a = 81
    sim2.tree.vel = 0
    sim2.tick(40)
    assert sim2.tree.t8c == 10
    sim3 = SeesawSim()
    sim3.tree.s = -8100
    sim3.tick(-40)
    assert sim3.tree.t8c == 10


# --- left the seesaw, the hero's push, hero positions ---------------------------------------


def test_left_the_seesaw():
    sim = SeesawSim()
    for _ in range(30):
        sim.tick(40)
    for _ in range(70):
        sim.tick()
    # §2.40.h prints [2430, 110, 164] here; the ridden series of relx +40 says tgt = 160, which
    # is what the handler computes (4 * relx): the third number is not asserted.
    assert sim.at(30)[:2] == (2430, 110) and sim.at(30)[2] == 160
    assert sim.at(40)[:3] == (3420, 90, -50)
    assert sim.at(100)[:3] == (5160, -30, -50)
    sim.run(400 - 100)
    assert sim.sound_ticks()[:3] == [1, 205, 322]


def test_the_hero_x_push_uses_the_old_s():
    sim = SeesawSim()
    sim.tick(-60)
    assert sim.push16 == 0  # old s = 0 (the Loose tree would push with the new s)
    sim.tick(-60)
    assert sim.push16 == 4 * 48  # old s = 48 (after tick 1), not 94
    sim.tick(-60)
    assert sim.push16 == 4 * 94
    sim.tick()  # away: no claim, no push
    assert sim.push16 == 0


def test_the_push_is_down_the_slope_and_follows_the_sign_of_s():
    for s, relx in ((-8100, -40), (8100, 40)):
        sim = SeesawSim()
        sim.tree.s = s
        sim.tick(relx)
        assert sim.push16 == 4 * s


def test_the_push_is_applied_on_a_lockout_tick_and_not_on_the_blocked_ticks():
    sim = _ridden(60, 80)
    assert sim.claimed[69]  # tick 70: the lockout is armed
    sim.tick(60)  # tick 81: t8c = 9
    assert not sim.claimed[-1] and sim.push16 == 0


def test_hero_on_one_end_tilts_the_seesaw_that_way_and_a_second_hero_on_the_other_end_cancels():
    right = _ridden(60, 20)
    assert right.tree.s > 0 and right.tree.vel > 0
    # the initial vel = 50 makes the first swing go right; the left-end hero turns it round
    left = _ridden(-60, 20)
    assert left.tree.s > 0 and left.tree.vel == 10
    assert _ridden(-60, 60).tree.s < 0  # the target is position only


def test_two_hero_positions_in_turn_alternate_the_target_every_tick():
    sim = SeesawSim()
    for n in range(100):
        sim.tick(60 if n % 2 == 0 else -60)
    # tgt = +-240 alternately: vel goes 52, 50, 52, 50 ...; s gains 102 per two ticks
    assert [sim.at(t)[1] for t in (1, 2, 3, 4)] == [52, 50, 52, 50]
    assert sim.at(100)[0] == 50 * 102
    assert sim.first_lockout() is None or sim.first_lockout() > 100


def test_hero_hopping_between_the_ends_reverses_the_tilt_direction():
    sim = SeesawSim()
    for _ in range(40):
        sim.tick(60)
    s_right = sim.tree.s
    assert s_right > 0 and sim.tree.vel > 0
    for _ in range(100):
        sim.tick(-60)  # hopped to the left end: the ramp turns the speed round
    assert sim.tree.vel < 0 and sim.tree.tgt == -240
    peak = max(h[0] for h in sim.history)
    assert peak > s_right and sim.tree.s < peak  # it overshot, then came back


def test_hero_leaving_hands_the_seesaw_back_to_the_unridden_rule():
    sim = SeesawSim()
    for _ in range(30):
        sim.tick(-60)
    assert sim.at(30)[:2] == (570, -10)
    sim.tick()
    assert (
        sim.tree.tgt == -240
    )  # |a| <= 16 beyond the dead band: tgt is kept (no change)
    for _ in range(199):
        sim.tick()
    assert (
        abs(sim.tree.s) <= 2400
    )  # back in the unridden orbit [-2300 - ramp, 2300 + ramp]


def test_dead_band_keeps_the_target_between_minus_16_and_plus_16():
    sim = SeesawSim()
    sim.tree.s, sim.tree.tgt, sim.tree.vel = 1600, 123, 0  # a = 16: kept
    sim.tick()
    assert sim.tree.tgt == 123
    sim.tree.s = 1700  # a = 17: -50
    sim.tick()
    assert sim.tree.tgt == -50
    sim.tree.s, sim.tree.tgt = -1600, 123
    sim.tick()
    assert sim.tree.tgt == 123
    sim.tree.s = -1700
    sim.tick()
    assert sim.tree.tgt == 50


def test_claim_is_before_s_changes():
    sim = SeesawSim()
    sim.tick(40)  # tick 1: the hero stands on the surface of s = 0 (no tilt)
    assert sim.claimed == [True]
    # a hero put on the *advanced* surface would be missed: the surface is 300 - 1 + cb(40)
    assert sim.surface == 299


# --- the callback table ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("s", "row"),
    [
        (0, [0, 0, 0, 0, 0, 0, 0]),
        (100, [0, 0, 0, 0, 0, 0, 0]),
        (1600, [-9, -4, 0, 0, 0, 4, 8]),
        (8000, [-47, -21, 0, 0, 0, 21, 44]),
        (8100, [-48, -21, 0, 0, 0, 21, 45]),
        (8200, [-48, -21, 0, 0, 0, 21, 45]),
    ],
)
def test_callback_table(s, row):
    t = seesaw()
    t.s = s
    assert [seesaw_cb(t, r) for r in (-89, -40, -1, 0, 1, 40, 84)] == row


def test_callback_positive_s_lowers_the_right_end_and_truncates_toward_zero():
    t = seesaw()
    t.s = 8000
    assert seesaw_cb(t, 84) > 0 > seesaw_cb(t, -84)
    t.s = -8000
    assert seesaw_cb(t, 84) < 0 < seesaw_cb(t, -84)
    assert seesaw_cb(t, 84) == -seesaw_cb(t, -84)  # trunc, not floor
