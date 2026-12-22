"""LV-04: ``Kippfelsen`` logic against the known answers of docs/file-formats.md §2.54.d.
Synthetic fixtures only (no game bytes); the numbers are the emulated ones of the section."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import kippfelsen as kf
from lomax_modern.engine.kippfelsen import (
    Rock,
    capture_kippfelsen,
    kippfelsen_report,
    new_kippfelsen,
    restore_kippfelsen,
    rock_cb,
)
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from tests.fixtures.kippfelsen import (
    BOXES,
    ROT1_LAYERS,
    ROT2_LAYERS,
    WATER_S,
    X0,
    Y0,
    RockSim,
    art_of,
    rock,
    with_water,
)
from tests.fixtures.trees import make_state

# --- ROT1 ---------------------------------------------------------------------------------------

ROT1_TABLE = {  # t: (phase, x - x0)  §2.54.d
    1: (65, 0), 2: (66, 1), 3: (67, 1), 4: (68, 2), 5: (69, 2), 6: (70, 3), 8: (72, 4),
    16: (80, 8), 32: (96, 16), 63: (127, 31), 64: (128, 31), 65: (127, 30), 66: (126, 30),
    100: (92, 13), 127: (65, -1), 128: (64, -1), 129: (63, -2), 130: (62, -2),
    192: (0, -32), 193: (1, -32), 194: (2, -31), 255: (63, -1), 256: (64, 0),
    257: (65, 0), 258: (66, 1), 320: (128, 31), 384: (64, -1), 385: (63, -2),
}  # fmt: skip


def test_rot1_phase_and_x_follow_the_table_and_y_never_changes() -> None:
    sim = RockSim(rock(0))
    sim.run(385)
    for t, (phase, dx) in ROT1_TABLE.items():
        x, y, ph, _ = sim.log[t - 1]
        assert (ph, x - X0, y) == (phase, dx, Y0), t


@pytest.mark.parametrize("p0, phase", [(32, 96), (100, 36), (-1, 63), (0, 64)])
def test_rot1_start_phase_from_p0(p0: int, phase: int) -> None:
    assert rock(0, p0).phase == phase


def test_rot1_without_a_parameter_starts_at_64_whatever_p0_says() -> None:
    assert rock(0, 77, has_p0=False).phase == 64


def test_rot1_p0_32_turns_at_32_and_peaks_at_x0_plus_15() -> None:
    sim = RockSim(rock(0, 32))
    sim.run(64)
    assert sim.log[0][2] == 97  # t = 1
    assert sim.log[31][2] == 128  # the direction flips at t = 32
    assert max(x for x, *_ in sim.log) - X0 == 15


def test_rot1_direction_flips_at_both_ends() -> None:
    sim = RockSim(rock(0))
    sim.run(260)
    phases = [p for _x, _y, p, _s in sim.log]
    assert max(phases) == 128 and min(phases) == 0
    assert phases[127] == 64 and phases[191] == 0 and phases[192] == 1  # 0 -> up again


@pytest.mark.parametrize(
    "relx, expected",
    [
        (20, {1: 367, 32: 372, 64: 377, 65: 376, 100: 371, 127: 367, 140: 366}),
        (-20, {32: 362, 64: 357, 100: 363, 140: 368}),
    ],
)
def test_rot1_hero_feet_surface(relx: int, expected: dict[int, int]) -> None:
    sim = RockSim(rock(0))
    sim.run(140, relx)
    for t, y in expected.items():
        assert sim.log[t - 1][3] == y, (relx, t)


def test_rot1_carries_the_hero_by_the_rocks_own_dx() -> None:
    for relx, hx in ((20, 348), (-20, 308)):
        sim = RockSim(rock(0))
        sim.run(64, relx)
        assert sim.hero_x() == hx


def test_the_callback_truncates_toward_zero_for_a_negative_relx() -> None:
    t = rock(0)
    t.phase = 128
    assert rock_cb(t, -127) == -63  # a >> 7 would give -64
    assert rock_cb(t, 127) == 63
    t.phase = 65
    assert rock_cb(t, -1) == 0  # >> would give -1
    t.phase = 0
    assert rock_cb(t, 127) == -63 and rock_cb(t, -127) == 63


# --- the standing window (§2.54.c "Stand": strict x window) ------------------------------------


@pytest.mark.parametrize(
    "flags, inside, outside",
    [(0, (-27, 31), (-28, 32)), (1, (-18, 21), (-19, 22))],
)
def test_the_x_window_is_strict(flags: int, inside, outside) -> None:
    for relx in inside:
        sim = RockSim(rock(flags))
        sim.tick(relx)
        assert sim.support.best is not None, relx
    for relx in outside:
        sim = RockSim(rock(flags))
        sim.tick(relx)
        assert sim.support.best is None, relx


# --- ROT2 ---------------------------------------------------------------------------------------

ROT2_POS = {  # k: (x, y, hero feet y at relx 0)
    0: (761, 278, 276), 1: (761, 278, 276), 2: (762, 279, 277), 3: (762, 279, 277),
    4: (763, 280, 278), 8: (765, 282, 280), 15: (768, 285, 283), 31: (776, 293, 291),
    63: (792, 309, 307), 95: (808, 325, 323), 127: (824, 341, 339), 159: (840, 357, 355),
    191: (856, 373, 371), 192: (857, 374, 372),
}  # fmt: skip


def _rot2(x=761, y=278, **kw) -> Rock:
    return rock(1, x=x, y=y, **kw)


def test_rot2_stays_still_until_the_hero_is_on_it() -> None:
    sim = RockSim(_rot2())
    sim.run(40)
    assert sim.log[-1] == (761, 278, 64, None)
    assert sim.rock.vx16 == 0 and sim.rock.window == 0


def test_rot2_positions_and_hero_feet_at_relx_0() -> None:
    sim = RockSim(_rot2())
    sim.run(193, 0)
    for k, (x, y, feet) in ROT2_POS.items():
        lx, ly, phase, surface = sim.log[k]
        assert (lx, ly, surface) == (x, y, feet), k
        assert phase == 65 + k


@pytest.mark.parametrize(
    "relx, feet",
    [
        (20, {63: 316, 127: 358, 191: 400, 192: 402}),
        (-15, {63: 300, 127: 325, 191: 349, 192: 350}),
    ],
)
def test_rot2_hero_feet_at_a_tilted_surface(relx: int, feet: dict[int, int]) -> None:
    sim = RockSim(_rot2())
    sim.run(193, relx)
    for k, y in feet.items():
        assert sim.log[k][3] == y, (relx, k)


def test_rot2_is_triggered_on_the_claim_tick_and_released_after_k_192() -> None:
    sim = RockSim(_rot2())
    sim.tick(0)  # k = 0: the claim triggers
    t = sim.rock
    assert (t.vx16, t.vy16, t.window, t.phase) == (0x8000, 0x8000, 3, 65)
    sim.run(191, 0)  # k = 1 .. 191
    assert t.spawned and not t.spent
    sim.tick(0)  # k = 192: the claim still ran (feet 372) ...
    assert sim.log[-1][3] == 372 and (t.x, t.y) == (857, 374)
    assert not t.spawned and t.spent  # ... and the rock is gone


def test_rot2_falls_on_alone_once_triggered_even_without_the_hero() -> None:
    sim = RockSim(_rot2())
    sim.tick(0)
    sim.run(100)  # the hero leaves
    assert sim.log[-1][:3] == (761 + 50, 278 + 50, 65 + 100)


def test_rot2_one_tick_on_the_rock_starts_the_whole_fall() -> None:
    sim = RockSim(_rot2())
    sim.run(5)
    sim.tick(0)
    sim.run(250)
    assert sim.rock.spent


def test_rot2_a_late_step_on_shifts_the_series_by_the_idle_ticks() -> None:
    sim = RockSim(_rot2())
    sim.run(10)  # untouched: x, y, phase constant
    assert sim.log[-1][:3] == (761, 278, 64)
    for _ in range(193):  # t = 11 .. 203
        sim.tick(0)
    for k, (x, y, feet) in ROT2_POS.items():
        lx, ly, _p, surface = sim.log[10 + k]
        assert (lx, ly, surface) == (x, y, feet), k
    assert sim.rock.spent
    sim2 = RockSim(_rot2())
    sim2.run(10)
    sim2.run(192, 0)  # t = 202
    assert sim2.rock.spawned  # the release is at t = 203


def test_rot2_start_phase_ignores_p0() -> None:
    assert rock(1, 100).phase == 64


# --- the claim / phase order (the callback phase) ----------------------------------------------


def test_rot1_the_callback_sees_the_new_phase_and_rot2_the_old_one() -> None:
    sim = RockSim(rock(0))
    sim.tick(20)  # t = 1: phase 65 -> 20 * 1 / 128 = 0
    sim.run(63, 20)  # t = 64: phase 128: +10
    assert sim.log[-1][3] == Y0 - 2 + 10
    sim = RockSim(_rot2())
    sim.tick(20)
    sim.run(
        64, 20
    )  # k = 64: the callback phase is 128 (64 + k): the surface is y - 2 + 10
    assert sim.log[-1][3] == 278 + 32 - 2 + 10


# --- the family step: windows, spent, rebuild ---------------------------------------------------


def _world(rocks, cam=(0, 0), water=WATER_S):
    state = make_state()
    if water is not None:
        with_water(state, water)
    else:
        state.entities = SimpleNamespace(water=None)
    state.entities.kippfelsen = rocks
    state.camera = SimpleNamespace(cam_x=cam[0], cam_y=cam[1])
    state.view_w = 320
    state.level = SimpleNamespace()
    return state, ObjectSupport()


def _tick(state, support, *, hero=None) -> None:
    state.tick_count += 1
    pl = state.player
    if hero is None:
        pl.x = -5000.0
    else:
        rock_, relx, feet = hero
        pl.x, pl.y = float(rock_.x + relx - 1), float(feet - pl.height)
    begin_pass(support, state)
    kf._step(state, support)


def _ride(rocks, ticks, *, cam=(0, 0), water=WATER_S):
    """Run the family with a hero on ``rocks[0]`` at relx 0; returns the world and the log."""
    state, support = _world(rocks, cam, water)
    t, feet, log = rocks[0], None, []
    for _ in range(ticks):
        if feet is None:
            feet = t.y + t.box[1]
        _tick(state, support, hero=(t, 0, feet))
        feet = support.best
        log.append((t.x, t.y, t.child, t.child_age, len(t.children)))
    return state, support, log


def test_an_untriggered_rock_despawns_outside_its_window_and_a_triggered_one_never_does() -> (
    None
):
    far = rock(1, x=1000, y=300)
    state, support = _world([far])
    for _ in range(6):
        _tick(state, support)
    assert not far.spawned  # class 0: despawned (tick % 3 == 0)
    held = rock(1, x=1000, y=300)
    state, support = _world([held], cam=(1000 - 160, 300 - 120))
    _tick(state, support, hero=(held, 0, 298))
    assert held.window == 3
    state.camera = SimpleNamespace(cam_x=0, cam_y=0)  # the camera leaves
    for _ in range(30):
        _tick(state, support)
    assert held.spawned  # the window never despawns a triggered rock


def test_a_spent_rock_does_not_come_back_until_the_level_is_rebuilt() -> None:
    t = _rot2(x=1000, y=300)
    cam = (1000 - 160, 300 - 120)
    state, support, _ = _ride([t], 193, cam=cam)
    assert t.spent and not t.spawned
    for _ in range(40):  # the camera is still on its placement: no re-spawn
        _tick(state, support)
    assert t.spent and not t.spawned
    entry = SimpleNamespace(name="Kippfelsen", x=1000, y=300, flags=1, params=(0,))
    level = SimpleNamespace(
        gnmy=[entry], kipp_art={0: art_of({"ROT1": ROT1_LAYERS, "ROT2": ROT2_LAYERS})}
    )
    (fresh,) = new_kippfelsen(
        level
    )  # a level rebuild (the hero's death) rescans the list
    assert not fresh.spent and not fresh.spawned and fresh.phase == 64 and fresh.rot2


def test_an_untouched_rock_respawns_at_its_placement_with_a_fresh_init() -> None:
    t = rock(0, 32, x=1000, y=300)
    state, support = _world([t], cam=(1000 - 160, 300 - 120))
    for _ in range(10):
        _tick(state, support)
    assert t.spawned and t.phase != 96
    state.camera = SimpleNamespace(cam_x=0, cam_y=0)
    for _ in range(6):
        _tick(state, support)
    assert not t.spawned
    state.camera = SimpleNamespace(cam_x=1000 - 160, cam_y=300 - 120)
    for _ in range(4):
        _tick(state, support)
    assert t.spawned and t.phase in (97, 98, 99, 100) and not t.spent


# --- the SPL3 child (§2.54.c, K3) -----------------------------------------------------------------


@pytest.mark.parametrize("y0, release", [(278, 134), (279, 132), (277, 136)])
def test_the_splash_child_is_released_when_the_rock_is_below_s_plus_30(
    y0: int, release: int
) -> None:
    t = _rot2(x=1000, y=y0)
    state, support = _world([t], cam=(1000 - 160, y0 - 120))
    feet = y0 - 2
    alive: list[bool] = []
    for _ in range(release + 2):
        _tick(state, support, hero=(t, 0, feet))
        feet = support.best
        alive.append(t.child)
    assert alive[release - 1] is True  # k = release - 1: y = S + 30
    assert alive[release] is False  # k = release: y = S + 31
    assert t.spawned  # always before the rock's own release at k = 192


def test_the_child_first_updates_on_the_tick_after_the_trigger_and_droplets_come_every_8th(
    monkeypatch,
) -> None:
    made: list[int] = []
    real = kf._make_droplet

    def log(state, rock_):
        made.append(state.tick_count)
        real(state, rock_)

    monkeypatch.setattr(kf, "_make_droplet", log)
    t = _rot2(x=1000, y=278)
    state, support = _world([t], cam=(1000 - 160, 278 - 120))
    _tick(state, support, hero=(t, 0, 276))  # t = 1, k = 0: the child is made
    assert t.child and t.child_age == 0 and t.child_s == WATER_S
    _tick(state, support, hero=(t, 0, 276))
    assert t.child_age == 1  # first update on the NEXT tick
    feet = support.best
    for _ in range(140):
        _tick(state, support, hero=(t, 0, feet))
        feet = support.best
    assert made == [
        1 + 8 * n for n in range(1, 17)
    ]  # k = 8, 16, ... 128; released at 134


def test_no_water_means_no_child() -> None:
    t = _rot2(x=1000, y=278)
    _ride([t], 20, cam=(1000 - 160, 278 - 120), water=None)
    assert not t.child and t.vx16 == 0x8000  # triggered all the same


def test_a_droplet_has_the_fishs_shape_and_lives_on_after_the_child() -> None:
    t = _rot2(x=1000, y=278)
    _ride([t], 12, cam=(1000 - 160, 278 - 120))
    assert len(t.children) == 1
    c = t.children[0]
    assert c.kind == 1 and c.y16 >> 16 <= WATER_S and abs((c.x16 >> 16) - 1000) <= 17


# --- snapshot / report ----------------------------------------------------------------------------


def test_snapshot_round_trip_keeps_the_fall_the_child_and_the_droplets() -> None:
    t = _rot2(x=1000, y=278)
    state, _support, _ = _ride([t], 50, cam=(1000 - 160, 278 - 120))
    snap = SimpleNamespace(**capture_kippfelsen(state))
    entry = SimpleNamespace(name="Kippfelsen", x=1000, y=278, flags=1, params=(0,))
    state.level = SimpleNamespace(
        gnmy=[entry], kipp_art={0: art_of({"ROT1": ROT1_LAYERS, "ROT2": ROT2_LAYERS})}
    )
    restore_kippfelsen(state, snap)
    (u,) = state.entities.kippfelsen
    assert capture_kippfelsen(state) == capture_kippfelsen(
        SimpleNamespace(entities=SimpleNamespace(kippfelsen=[t]))
    )
    assert u.window == 3 and u.child and u.children and u.box == BOXES["ROT2"]


def test_report_names_the_rules_and_the_h_choices() -> None:
    t = _rot2()
    state, _ = _world([t])
    text = kippfelsen_report(state)
    assert text.startswith("kippfelsen: 1 placements (0 ROT1, 1 ROT2)")
    assert "[H]" in text and "claim FIRST" in text
    assert kippfelsen_report(_world([])[0]) == ""
