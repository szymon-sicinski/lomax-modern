"""S0-07: the Loose tree and the Falling tree, the known answers of docs/file-formats.md §2.40.h.

Synthetic fixtures only (the boxes of §2.40.b as constants); no game bytes.
"""

from __future__ import annotations

import pytest

from lomax_modern.engine.platforms import (
    ObjectSupport,
    begin_pass,
    claim_box,
    resolve_pushed,
    solid_box,
)
from lomax_modern.engine.trees import falling_cb, init_falling, loose_cb
from tests.fixtures.trees import (
    EX,
    EY,
    FallingSim,
    LooseSim,
    falling,
    loose,
    make_state,
)

TICKS = (1, 2, 3, 4, 5, 10, 20, 40, 60, 100)


def _series(sim: LooseSim, relx: int, ticks: int = 150):
    s, surf = {}, {}
    for _ in range(ticks):
        sim.tick(relx)
        s[sim.t], surf[sim.t] = sim.tree.s, sim.support.best
    return s, surf


# --- Loose tree: s(t), surfaces, first reach ----------------------------------------------------


def test_loose_s_and_surface_rows_relx_minus_126() -> None:
    s, surf = _series(LooseSim(loose()), -126, 100)
    assert [s[t] for t in TICKS] == [
        -1260, -2520, -3780, -5040, -6300, -12600, -25200, -50400, -64260, -64260,
    ]  # fmt: skip
    assert [surf[t] for t in TICKS] == [
        296,
        297,
        298,
        299,
        301,
        307,
        319,
        345,
        360,
        360,
    ]


def test_loose_s_and_surface_rows_relx_minus_60_and_minus_10() -> None:
    s, surf = _series(LooseSim(loose()), -60)
    assert [s[t] for t in TICKS] == [
        -600, -1200, -1800, -2400, -3000, -6000, -12000, -24000, -36000, -60000,
    ]  # fmt: skip
    assert [surf[t] for t in TICKS] == [
        298,
        298,
        299,
        299,
        299,
        299,
        302,
        308,
        314,
        326,
    ]
    assert (s[107 - 1], s[150], surf[150]) == (-64200 + 600, -64200, 328)
    s, _ = _series(LooseSim(loose()), -10, 300)
    assert [s[t] for t in TICKS] == [
        -100, -200, -300, -400, -500, -1000, -2000, -4000, -6000, -10000,
    ]  # fmt: skip
    assert (s[150], s[300]) == (-15000, -30000)


@pytest.mark.parametrize(
    ("relx", "first"),
    [(-126, 51), (-120, 54), (-100, 64), (-60, 107), (-30, 214), (-10, 640)],
)
def test_loose_first_tick_the_limit_is_reached(relx: int, first: int) -> None:
    sim = LooseSim(loose())
    reached = None
    for _ in range(700):
        sim.tick(relx)
        if abs(sim.tree.s) >= 64000:
            reached = sim.t
            break
    assert reached == first


def test_loose_limit_is_a_strict_greater_than() -> None:
    """At |s| == limit exactly the sag stops (``limit > |s|``)."""
    sim = LooseSim(loose(p0=64))
    sim.tree.s = -63990
    sim.tick(-10)  # 64000 > 63990: one more step, to -64090
    assert sim.tree.s == -64090
    sim = LooseSim(loose(p0=64))
    sim.tree.s = -64000
    sim.tick(-10)  # 64000 > 64000 is false: s stays
    assert sim.tree.s == -64000


def test_loose_does_not_reach_at_minus_3_or_minus_1() -> None:
    for relx in (-3, -1):
        sim = LooseSim(loose())
        for _ in range(800):
            sim.tick(relx)
        assert abs(sim.tree.s) < 64000


def test_loose_p0_48_and_the_right_hand_mirror() -> None:
    sim = LooseSim(loose(p0=48))
    for _ in range(48):
        sim.tick(-100)
    # the resting surface at the reached s (the claim of that tick used the previous s)
    assert (sim.tree.s, EY - 1 + loose_cb(sim.tree, -100)) == (-48000, 335)
    sim = LooseSim(loose(p0=48))
    for _ in range(80):
        sim.tick(-60)
    assert (sim.tree.s, EY - 1 + loose_cb(sim.tree, -60)) == (-48000, 320)
    # record 27: dir 0, flags 0x101, box (0, -1, 127, 7)
    for relx, first in (
        (10, 640),
        (30, 214),
        (60, 107),
        (100, 64),
        (120, 54),
        (126, 51),
    ):
        sim = LooseSim(loose(0x101))
        assert sim.tree.dir == 0
        for _ in range(700):
            sim.tick(relx)
            if sim.tree.s >= 64000:
                break
        assert (sim.t, sim.tree.s > 0) == (first, True)
    _s, surf = _series(LooseSim(loose(0x101)), 60)
    assert [surf[t] for t in (*TICKS, 150)] == [
        298, 298, 299, 299, 299, 299, 302, 308, 314, 326, 328,
    ]  # fmt: skip


def test_loose_dir_comes_from_the_flag_bit() -> None:
    assert loose(0x100).dir == 1 and loose(0x101).dir == 0


# --- Loose tree: sound, t8c, release ---------------------------------------------------------


def test_loose_sound_ticks() -> None:
    sim = LooseSim(loose())
    sim.run(160, -60, lambda t: t <= 40 or t >= 150)
    assert sim.sound_ticks() == [1, 150]
    sim = LooseSim(loose())
    sim.run(10, -60, lambda t: t <= 4 or t >= 10)
    assert sim.sound_ticks() == [1] and sim.tree.t8c == 21
    sim = LooseSim(loose())
    sim.run(125, -60, lambda t: t <= 100 or t >= 121)
    assert sim.sound_ticks() == [1, 121]
    sim = LooseSim(loose())
    sim.run(102, -60, lambda t: t > 100)
    assert sim.sound_ticks() == [101]
    assert sim.tree.t8c == 29  # 101 -> 30, 102 -> 29


def test_loose_t8c_sequence_and_rearm() -> None:
    sim = LooseSim(loose())
    seq = []
    for _ in range(35):
        sim.tick(-60)
        seq.append(sim.tree.t8c)
    assert seq[:3] == [30, 29, 28] and seq[30:] == [0, 0, 0, 0, 0]  # 0 from tick 31
    sim.tick(None)  # off and t8c == 0: re-armed on that tick
    assert sim.tree.t8c == -1


def test_loose_release_is_1000_per_tick_and_clamps() -> None:
    sim = LooseSim(loose())
    sim.tree.s = -24630
    got = []
    for _ in range(26):
        sim.tick(None)
        got.append(sim.tree.s)
    assert got[:3] == [-23630, -22630, -21630] and got[24] == 0 and got[25] == 0
    assert got[23] == -630
    sim = LooseSim(loose())
    sim.tree.s = -2430
    got = []
    for _ in range(3):
        sim.tick(None)
        got.append(sim.tree.s)
    assert got == [-1430, -430, 0]
    sim = LooseSim(loose(0x101))
    sim.tree.s = 2430
    sim.tick(None)
    assert sim.tree.s == 1430


# --- Loose tree: callback table, x push --------------------------------------------------------

CB_X = (-127, -100, -60, -1, 0, 1, 60, 127)
CB = {
    (1, 0): (-3, -2, -1, 0, 0, 0, 1, 3),
    (1, 1000): (-4, -3, -1, 0, 0, 0, 1, 4),
    (1, 32000): (-35, -28, -16, 0, 0, 0, 16, 35),
    (1, 64000): (-68, -54, -32, 0, 0, 0, 32, 68),
    (0, 0): (3, 2, 1, 0, 0, 0, -1, -3),
    (0, 1000): (2, 1, 0, 0, 0, 0, 0, -2),
    (0, 32000): (-29, -23, -14, 0, 0, 0, 14, 29),
    (0, 64000): (-62, -49, -29, 0, 0, 0, 29, 62),
}


@pytest.mark.parametrize(("d", "s"), list(CB))
def test_loose_callback_table(d: int, s: int) -> None:
    t = loose(0x100 if d else 0x101)
    t.s = s
    assert tuple(loose_cb(t, x) for x in CB_X) == CB[d, s]


def test_loose_x_push_uses_the_new_s() -> None:
    sim = LooseSim(loose())
    sim.tick(-60)
    assert sim.tree.s == -600 and sim.push16 == -240  # 4 * trunc(-600 / 10)


# --- Falling tree: init -------------------------------------------------------------------------


def test_falling_init_arrays() -> None:
    t = falling(0x100, 45)
    assert (t.angle, t.vel, t.end, t.flag, t.done, t.t94) == (25600, 0, 4500, 0, 0, 0)
    assert (t.vx16, t.clip, t.box, t.despawn_field) == (1, "TREE", (-7, -120, 3, -1), 2)
    assert falling(0x101, 45).flag == 1
    assert [falling(0x100, p).end for p in (60, -45, 0)] == [6000, -4500, 0]
    t = falling(0x100, 45, fallen=True)
    assert (t.angle, t.vel, t.end, t.done, t.t94) == (4500, 100, 4500, 0, 0)


# --- Falling tree: the push stage --------------------------------------------------------------


def test_falling_push_stage_rows() -> None:
    sim = FallingSim(falling())
    rows = {}
    for _ in range(51):
        sim.push(1)
        rows[sim.t] = (sim.tree.angle, sim.tree.vel)
    assert rows[1] == (25598, 2) and rows[20] == (25180, 40) and rows[40] == (23960, 80)
    assert rows[50] == (23050, 100) and rows[51] == (22947, 103)
    assert sim.tree.clip == "RECH"
    assert falling_cb(sim.tree, 100) == -53


def test_falling_push_n_formula_and_creak_debounce() -> None:
    sim = FallingSim(falling())
    sim.push(1)
    assert (sim.tree.t94, sim.sound_ticks(71)) == (60, [1])
    sim.push(19)
    assert sim.tree.t94 == 41  # tick 20
    sim.push(20)
    assert sim.tree.t94 == 21  # tick 40
    # angle = 25600 - n (n + 1) after n push ticks
    sim = FallingSim(falling())
    for n in range(1, 51):
        sim.push(1)
        assert (sim.tree.vel, sim.tree.angle) == (2 * n, 25600 - n * (n + 1))


def test_falling_creak_repeats_at_the_first_pushing_tick_with_t94_zero() -> None:
    sim = FallingSim(falling())
    for t in range(1, 81):
        if t <= 20 or t >= 51:
            sim.tick(-18, vx=1.0)
        else:
            sim.tick(None)
        if t == 60:
            assert sim.tree.t94 == 1
    assert sim.sound_ticks(71) == [1, 61]
    sim = FallingSim(falling(0x100, 0))
    for t in range(1, 200):
        sim.tick(-18 if (t <= 20 or t >= 51) and not sim.tree.done else None, vx=1.0)
        if sim.tree.done:
            break
    assert sim.t == 175
    assert [s for s in sim.state.sounds if s[1] in (71, 75)] == [
        (1, 71),
        (61, 71),
        (175, 75),
    ]


@pytest.mark.parametrize(
    ("flags", "p0", "total"),
    [(0x100, 45, 133), (0x101, 60, 129), (0x100, -45, 156), (0x100, 0, 145)],
)
def test_falling_total_ticks_push_then_walk_away(
    flags: int, p0: int, total: int
) -> None:
    sim = FallingSim(falling(flags, p0))
    for t in range(1, 400):
        sim.tick(-18 if t <= 50 else None, vx=1.0)
        if sim.tree.done:
            break
    assert sim.t == total


def test_falling_p0_0_landing_row_sound_and_shake() -> None:
    sim = FallingSim(falling(0x100, 0))
    for t in range(1, 146):
        sim.tick(-18 if t <= 50 else None, vx=1.0)
        if t == 140:
            assert (sim.tree.angle, sim.tree.vel) == (1765, 370)
            assert sim.state.shake == 0
    t = sim.tree
    assert (t.angle, t.vel, t.end, t.flag, t.done, t.t94) == (0, 385, 0, 0, 1, 0)
    assert sim.sound_ticks(75) == [145] and sim.state.shake == 10 and t.fallen
    sim.tick(None)  # landed: the claim keeps running, nothing re-fires
    assert sim.sound_ticks(75) == [145]


def test_falling_mid_fall_callback_values() -> None:
    sim = FallingSim(falling(0x100, 0))
    seen = {}
    for t in range(1, 146):
        sim.tick(-18 if t <= 50 else None, vx=1.0)
        seen[t] = (sim.tree.angle, falling_cb(sim.tree, 100))
    assert seen[100] == (14225, -53) and seen[120] == (8595, -53)
    assert seen[131][1] == -32 and seen[141][1] == -8 and seen[145][1] == 0


def test_falling_kept_lean_and_no_progress() -> None:
    for n, (vel, angle) in ((25, (50, 24950)), (49, (98, 23150))):
        sim = FallingSim(falling())
        sim.push(n)
        for _ in range(400):
            sim.tick(None)
        assert (sim.tree.vel, sim.tree.angle, sim.tree.done) == (vel, angle, 0)
    # blocks of 10 pushing ticks with 5 idle between
    sim = FallingSim(falling())
    got = []
    for _ in range(3):
        sim.push(10)
        got.append((sim.tree.vel, sim.tree.angle))
        for _ in range(5):
            sim.tick(None)
    assert got == [(20, 25490), (40, 25180), (60, 24670)]


def test_falling_no_progress_cases() -> None:
    cases = [
        {"relx": 8, "vx": -1.0},  # on the right, 9..15 needs vx > 0
        {"relx": -18, "vx": 1.0, "on_ground": False},  # airborne never advances it
        {"relx": -18, "vx": 0.0},
    ]
    for kw in cases:
        sim = FallingSim(falling())
        for _ in range(60):
            sim.tick(kw["relx"], vx=kw["vx"], on_ground=kw.get("on_ground", True))
        assert (sim.tree.vel, sim.tree.angle) == (0, 25600), kw


# --- Falling tree: callbacks, claim edges, re-born -------------------------------------------


def _landed(flags: int, p0: int):
    t = falling(flags, p0, fallen=True)
    sim = FallingSim(t)
    sim.tick(None)
    assert t.done == 1
    return t, sim


def _probe(t, relx, *, facing=1, vx=0.0, on_ground=True, feet=None, cb=falling_cb):
    state = make_state()
    pl = state.player
    pl.x, pl.vx, pl.on_ground, pl.facing = float(EX + relx - 1), vx, on_ground, facing
    support = ObjectSupport()
    if feet is None:
        feet = EY + t.box[1] + cb(t, relx)
    pl.y = float(feet - pl.height)
    begin_pass(support, state)
    return claim_box(support, state, t, cb), support, state


def test_falling_callback_table() -> None:
    relxs = (-110, -60, -20, 0, 20, 60, 100, 120)
    t, _ = _landed(0x100, 45)
    assert tuple(falling_cb(t, x) for x in relxs) == (33, 18, 6, 0, -6, -18, -30, -36)
    assert [EY + t.box[1] + falling_cb(t, x) for x in (0, 20, 60, 100, 120)] == [
        294, 288, 276, 264, 258,
    ]  # fmt: skip
    t, _ = _landed(0x101, 45)
    assert tuple(falling_cb(t, x) for x in relxs) == (-33, -18, -6, 0, 6, 18, 30, 36)
    assert [EY + t.box[1] + falling_cb(t, x) for x in (-110, -60, -20, 0)] == [
        262, 277, 289, 295,
    ]  # fmt: skip
    t, _ = _landed(0x100, 60)
    assert tuple(falling_cb(t, x) for x in relxs) == (44, 24, 8, 0, -8, -24, -40, -48)
    assert [EY + t.box[1] + falling_cb(t, x) for x in (0, 20, 60, 100, 120)] == [
        294, 286, 270, 254, 246,
    ]  # fmt: skip
    t, _ = _landed(0x101, 60)
    assert tuple(falling_cb(t, x) for x in relxs) == (-44, -24, -8, 0, 8, 24, 40, 48)
    t, _ = _landed(0x100, -45)
    assert [EY + t.box[1] + falling_cb(t, x) for x in (20, 60, 100, 120)] == [
        300, 312, 324, 330,
    ]  # fmt: skip
    t, _ = _landed(0x100, 0)
    assert {EY + t.box[1] + falling_cb(t, x) for x in range(-13, 123)} == {294}
    t, _ = _landed(0x101, 0)
    assert {EY + t.box[1] + falling_cb(t, x) for x in range(-117, 13)} == {295}


def test_falling_callback_clamp_is_80() -> None:
    t = falling(0x100, 0)
    t.angle = 25600  # 256 -> clamp 80
    assert falling_cb(t, 150) == -80
    t.angle = 8100
    assert falling_cb(t, 150) == -80
    t.angle = 7900
    assert falling_cb(t, 150) == -79


def test_falling_claim_edges_rech_and_link() -> None:
    t, _ = _landed(0x100, 45)
    claimed = [x for x in range(-20, 130) if _probe(t, x)[0]]
    assert claimed == list(range(-13, 123))
    res, sup, _state = _probe(t, -14)
    assert (res, sup.pushed is t, sup.push_offset, sup.push_flag) == (
        False,
        True,
        14,
        True,
    )
    for x in (123, 124):
        assert _probe(t, x)[1].pushed is None
    t, _ = _landed(0x101, 45)
    claimed = [x for x in range(-125, 20) if _probe(t, x)[0]]
    assert claimed == list(range(-117, 13))
    res, sup, _ = _probe(t, -118)
    assert (res, sup.pushed is t, sup.push_offset) == (False, True, 118)
    for x in (13, 14):
        assert _probe(t, x)[1].pushed is None


def test_falling_reborn_fallen_lands_on_tick_one_without_shake() -> None:
    for flags, p0 in ((0x100, 0), (0x100, 45), (0x101, 60)):
        t = falling(flags, p0, fallen=True)
        sim = FallingSim(t)
        sim.tick(None)
        assert (t.angle, t.vel, t.end, t.done, t.t94) == (t.end, 103, t.end, 1, 0)
        assert sim.sound_ticks(75) == [1] and sim.state.shake == 0


def test_falling_fallen_bit_survives_reinit_and_shake_only_the_first_time() -> None:
    t = falling(0x100, 45)
    sim = FallingSim(t)
    for tick in range(1, 400):
        sim.tick(-18 if tick <= 50 else None, vx=1.0)
        if t.done:
            break
    assert sim.state.shake == 10 and t.fallen
    init_falling(t)  # a despawn / respawn
    assert (t.vel, t.angle, t.done) == (100, 4500, 0)
    sim2 = FallingSim(t)
    sim2.tick(None)
    assert sim2.state.shake == 0 and sim2.sound_ticks(75) == [1]


# --- the side branch of claim_box and solid_box ------------------------------------------------


@pytest.mark.parametrize("vx", [1.0, -1.0, 0.0])
def test_claim_box_side_branch_windows(vx: float) -> None:
    for flags, box_left, box_right in ((0x100, -14, 123), (0x101, -118, 13)):
        t, _ = _landed(flags, 0)  # end 0: the surface is level
        for facing, lo, hi, off in (
            (1, box_left, -1, -box_left),
            (-1, 0, box_right, -box_right),
        ):
            armed = {
                x
                for x in range(-130, 135)
                if _probe(t, x, facing=facing, vx=vx, feet=EY)[1].pushed is t
            }
            assert armed == set(range(lo, hi + 1))
            for x in (lo, hi):
                res, sup, _ = _probe(t, x, facing=facing, vx=vx, feet=EY)
                assert (res, sup.push_offset, sup.push_flag) == (False, off, True)


def test_claim_box_airborne_arms_both_halves_and_does_not_divide() -> None:
    t, _ = _landed(0x100, 0)
    for x, off in ((-14, 14), (-1, 14), (0, -123), (123, -123)):
        for facing in (1, -1):
            res, sup, state = _probe(
                t, x, facing=facing, vx=1.0, on_ground=False, feet=EY
            )
            assert (res, sup.pushed is t, sup.push_offset) == (False, True, off)
            assert state.player.vx == 1.0
    assert _probe(t, -15, on_ground=False, feet=EY)[1].pushed is None
    assert _probe(t, 124, on_ground=False, feet=EY)[1].pushed is None


def test_claim_box_first_contact_divides_vx_once() -> None:
    t, _ = _landed(0x100, 0)
    _res, sup, state = _probe(t, -10, facing=1, vx=1.0, feet=EY)
    assert state.player.vx == 1.0 / 16 and sup.pushed is t
    begin_pass(sup, state)  # the next tick: pushed was this tree
    claim_box(sup, state, t, falling_cb)
    assert state.player.vx == 1.0 / 16  # no second division


def _solid(t, relx, vx, *, on_ground=True):
    state = make_state()
    pl = state.player
    pl.x, pl.vx, pl.on_ground = float(EX + relx - 1), vx, on_ground
    pl.y = float(EY - pl.height)
    support = ObjectSupport()
    begin_pass(support, state)
    return solid_box(support, state, t), support, state


def test_solid_box_side_windows() -> None:
    t = falling()
    for vx, windows in (
        (1.0, ((-23, -17, 23), (9, 15, -19))),
        (-1.0, ((-16, -13, 23), (16, 19, -19))),
    ):
        hits = {}
        for x in range(-40, 40):
            res, sup, state = _solid(t, x, vx)
            if sup.pushed is t:
                hits[x] = sup.push_offset
                assert res is True
                assert state.player.facing == (1 if vx > 0 else -1)
        want = {x: o for lo, hi, o in windows for x in range(lo, hi + 1)}
        assert hits == want
    assert all(_solid(t, x, 0.0)[1].pushed is None for x in range(-40, 40))


def test_solid_box_vertical_range_and_return() -> None:
    t = falling()
    for dy, hit in ((-120, False), (-119, True), (30, True), (31, False)):
        state = make_state()
        pl = state.player
        pl.x, pl.vx = float(EX - 18 - 1), 1.0
        pl.y = float(EY + dy - pl.height)
        support = ObjectSupport()
        begin_pass(support, state)
        assert solid_box(support, state, t) is hit
        assert (support.pushed is t) is hit
    # airborne: counts toward the box, returns False but still arms
    res, sup, _ = _solid(t, -18, 1.0, on_ground=False)
    assert res is False and sup.pushed is t and sup.push_offset == 23
    assert _solid(t, -18, -1.0, on_ground=False)[1].pushed is None


def test_solid_box_first_contact_divides_and_sets_0x200000_for_fast_vx() -> None:
    t = falling()
    _res, sup, state = _solid(t, -18, 32.0)
    assert state.player.vx == 2.0 and sup.push_flag is True
    _res, sup, state = _solid(t, -18, 1.0)
    assert state.player.vx == 1.0 / 16 and sup.push_flag is False


# --- the hero's resolution ---------------------------------------------------------------------


def test_resolve_grounded_left_side_stops_at_minus_23() -> None:
    t = falling()
    _res, sup, state = _solid(t, -18, 1.0)
    assert sup.push_offset == 23
    resolve_pushed(sup, state.player)
    assert int(state.player.x + 1) == EX - 23


def test_resolve_grounded_right_side_stops_at_plus_19() -> None:
    t = falling()
    _res, sup, state = _solid(t, 18, -1.0)
    assert sup.push_offset == -19
    resolve_pushed(sup, state.player)
    assert int(state.player.x + 1) == EX + 19


def test_resolve_airborne_pushout_and_knockdown() -> None:
    t = falling()
    _res, sup, state = _solid(t, -18, 1.0, on_ground=False)
    pl = state.player
    resolve_pushed(
        sup, pl
    )  # target -23, 5 px away: 2 px per tick, vx into the box := 0
    assert int(pl.x + 1) == EX - 20 and pl.vx == 0.0
    pl.x = float(EX - 24 - 1)
    resolve_pushed(sup, pl)  # within 2 px: direct
    assert int(pl.x + 1) == EX - 23
    # rising with the head below the box bottom (E.y + B < hy - 30): knocked down
    _res, sup, state = _solid(t, -18, 1.0, on_ground=False)
    pl = state.player
    pl.vy, pl.y = -3.0, float(EY + 40 - pl.height)
    x0, y0 = pl.x, pl.y
    resolve_pushed(sup, pl)
    assert (pl.vy, pl.y, pl.x) == (2.0, y0 + 4, x0)
