"""S0-05: the hero <-> object foundation, the claim table of docs/file-formats.md §2.39.f.

A fake state exposes only the attributes ``claim`` reads.  Numbers are relative to the platform
surface ``S``; nothing here comes from game data.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine.platforms import (
    NO_SURFACE,
    ObjectSupport,
    Platform,
    begin_pass,
    claim,
    move_to,
    resolve_hero_floor,
)

X0, Y0 = 100, 200
L, T, R = -10, -20, 10
S = Y0 + T  # the surface at rest


def _plat(vx: int = 0, vy: int = 0) -> Platform:
    return Platform(x16=X0 << 16, y16=Y0 << 16, vx16=vx, vy16=vy, box=(L, T, R, 0))


def _state(
    hx: int, hy: int, vy: float = 0.0, *, on_ground: bool = True, lockout: int = 0
):
    """A hero whose integer feet are ``(hx, hy)`` (x = hx - 1, width 2, height 10)."""
    player = SimpleNamespace(
        x=float(hx - 1),
        y=float(hy - 10),
        width=2,
        height=10,
        vy=vy,
        on_ground=on_ground,
        jump_lockout=lockout,
    )
    return SimpleNamespace(player=player, death_timer=0)


def _try(
    hx: int = X0,
    hy: int = S,
    vy: float = 0.0,
    *,
    on_ground: bool = True,
    lockout: int = 0,
    rider: bool = False,
    best: int | None = None,
    plat: Platform | None = None,
    death: int = 0,
    plane_ok: bool = True,
):
    state = _state(hx, hy, vy, on_ground=on_ground, lockout=lockout)
    state.death_timer = death
    plat = plat or _plat()
    plat.plane_ok = plane_ok
    support = ObjectSupport(rider=plat if rider else None)
    begin_pass(support, state)
    support.best = best  # the best surface found so far this tick
    return claim(support, state, plat), support, state, plat


# --- the table -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hx", "claimed"),
    [(X0 + L, False), (X0 + L + 1, True), (X0 + R - 1, True), (X0 + R, False)],
)
def test_x_window_is_strict_at_both_ends(hx: int, claimed: bool) -> None:
    assert _try(hx=hx)[0] is claimed


@pytest.mark.parametrize(
    ("hy", "vy", "claimed"),
    [
        (S, 0.0, True),
        (S + 1, 0.0, False),  # standing one below: started below the surface
        (S - 8, 7.0, True),  # predicted S
        (S - 8, 6.0, False),  # predicted S - 1
        (S - 1, 0.0, True),
        (S - 1, 0.5, True),
        (S - 2, 0.0, False),
    ],
)
def test_standing_and_falling(hy: int, vy: float, claimed: bool) -> None:
    assert _try(hy=hy, vy=vy)[0] is claimed


def test_rising_gate_and_started_below() -> None:
    assert _try(hy=S, vy=-1.0, on_ground=False)[0] is True
    assert _try(hy=S, vy=-1.0 - 1 / 65536, on_ground=False)[0] is False
    assert _try(hy=S + 1, vy=-1.0, on_ground=False)[0] is False


def test_jump_lockout_rider_versus_non_rider() -> None:
    # airborne with lockout, vy -4.0, feet at S: only the rider is claimed (predicted forced)
    assert _try(hy=S, vy=-4.0, on_ground=False, lockout=5)[0] is False
    assert _try(hy=S, vy=-4.0, on_ground=False, lockout=5, rider=True)[0] is True
    # lockout over: both refused by the rising gate
    assert _try(hy=S, vy=-4.0, on_ground=False, lockout=0)[0] is False
    assert _try(hy=S, vy=-4.0, on_ground=False, lockout=0, rider=True)[0] is False


def test_lockout_of_one_is_not_a_lockout_for_the_gate() -> None:
    # engine equivalent of "original lockout 0": jump_lockout 1 while airborne
    assert _try(hy=S, vy=-4.0, on_ground=False, lockout=1, rider=True)[0] is False


def test_death_timer_and_plane_refuse() -> None:
    assert _try(death=300)[0] is False
    assert _try(plane_ok=False)[0] is False


@pytest.mark.parametrize(
    ("best", "claimed"), [(S - 8, False), (S, False), (S + 12, True)]
)
def test_best_surface_is_strict(best: int, claimed: bool) -> None:
    ok, support, _, _ = _try(best=best)
    assert ok is claimed
    assert support.best == (S if claimed else best)


def test_rider_is_claimed_below_the_surface_and_non_rider_is_not() -> None:
    assert (
        _try(hy=S + 3, rider=True)[0] is True
    )  # predicted forced; no previous surface
    assert _try(hy=S + 3)[0] is False


def test_claim_sets_rider_and_claimed() -> None:
    ok, support, _, plat = _try()
    assert (
        ok and support.rider is plat and support.claimed is plat and support.best == S
    )


def test_failed_claim_keeps_an_existing_rider() -> None:
    ok, support, _, plat = _try(hx=X0 + 50, rider=True)  # outside the window
    assert not ok and support.rider is plat  # the hero tick clears it, not the claim


def test_predicted_feet_formula() -> None:
    state = _state(X0, S, 7.0)
    state.player.y = S - 8 - 10 + 0.5  # bottom S - 7.5 -> floor(S - 0.5) + 1 = S
    support = ObjectSupport()
    begin_pass(support, state)
    assert support.predicted == S
    assert support.y_start == S - 8  # int feet y of the hero at the tick start
    assert support.best is None


def test_begin_pass_carries_last_best_to_prev_surface() -> None:
    support = ObjectSupport(best=123)
    begin_pass(support, _state(X0, S))
    assert support.prev_surface == 123 and support.best is None
    begin_pass(support, _state(X0, S))
    assert support.prev_surface is None  # 0x4E20: no surface last tick
    assert NO_SURFACE == 0x4E20


# --- carry, integration, the wrapper -----------------------------------------------------------


def test_rider_is_carried_by_the_platform_dx_and_keeps_its_fraction() -> None:
    state = _state(X0 + 4, S)
    state.player.x += 0.25  # hero fraction
    plat = _plat(vx=3 << 16)
    support = ObjectSupport(rider=plat)
    begin_pass(support, state)
    x_before = state.player.x
    assert claim(support, state, plat)
    assert plat.x == X0 + 3
    assert state.player.x == pytest.approx(x_before + 3)  # new x + relx; fraction kept
    assert int(state.player.x + 1) == plat.x + 4  # relx kept


def test_non_rider_is_not_carried() -> None:
    state = _state(X0 + 4, S)
    plat = _plat(vx=3 << 16)
    support = ObjectSupport()
    begin_pass(support, state)
    x_before = state.player.x
    claim(support, state, plat)
    assert state.player.x == x_before


def test_a_rider_is_carried_even_when_the_claim_fails() -> None:
    # standing outside the new window after the move: still carried (step 7 precedes 8-13)
    state = _state(X0 + 9, S)
    plat = _plat(vx=1 << 16)
    support = ObjectSupport(rider=plat)
    begin_pass(support, state)
    claim(support, state, plat)
    assert state.player.x == pytest.approx(X0 + 8 + 1)


def test_negative_velocity_uses_an_arithmetic_shift() -> None:
    plat = _plat(vx=-(3 << 16) - 1)  # -3 and a hair
    support = ObjectSupport()
    claim(support, _state(X0, S), plat)
    assert plat.x == X0 - 4  # high word of a negative 16.16 value floors


def test_move_to_sets_the_velocity_to_land_on_the_target() -> None:
    plat = _plat()
    state = _state(X0, S)
    support = ObjectSupport()
    begin_pass(support, state)
    move_to(support, state, plat, X0 + 5, Y0 - 7)
    assert (plat.x, plat.y) == (X0 + 5, Y0 - 7)
    assert plat.vx16 == 5 << 16 and plat.vy16 == -7 << 16


def test_equal_surfaces_go_to_the_earlier_platform() -> None:
    state = _state(X0, S)
    a, b = _plat(), _plat()
    support = ObjectSupport()
    begin_pass(support, state)
    assert claim(support, state, a)
    assert not claim(support, state, b)
    assert support.claimed is a


# --- the hero's floor choice (§2.39.e) ------------------------------------------------------------


def _hero(bottom: int, on_ground: bool = False, vy: float = 3.0):
    return SimpleNamespace(y=float(bottom - 10), height=10, vy=vy, on_ground=on_ground)


def test_platform_wins_over_a_lower_tile_floor_and_over_none() -> None:
    for tile in (None, S + 40):
        hero = _hero(S + 2)
        support = ObjectSupport(best=S, rider=Platform())
        assert resolve_hero_floor(support, hero, tile, S - 5)
        assert hero.y + hero.height == S and hero.vy == 0.0 and hero.on_ground


def test_a_higher_tile_floor_wins_and_clears_the_rider() -> None:
    hero = _hero(S - 10, on_ground=True)
    support = ObjectSupport(best=S, rider=Platform())
    assert not resolve_hero_floor(support, hero, S - 10, S - 12)
    assert support.rider is None and hero.y + hero.height == S - 10


def test_rider_keeps_the_platform_under_a_tile_floor_above_its_previous_feet() -> None:
    hero = _hero(S - 30, on_ground=True)
    support = ObjectSupport(best=S, rider=Platform())
    assert resolve_hero_floor(support, hero, S - 30, S)  # tile floor above start feet
    assert hero.y + hero.height == S and support.rider is not None


def test_no_claim_this_tick_clears_the_rider() -> None:
    hero = _hero(S + 10)
    support = ObjectSupport(best=None, rider=Platform())
    assert not resolve_hero_floor(support, hero, None, S)
    assert support.rider is None
