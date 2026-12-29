"""LV-04: ``Turm`` and ``Tumble`` logic (docs/file-formats.md §2.54.e); the pictures are in
``test_tower_draw.py``.
Synthetic fixtures only; the known answers are the emulated ones of the section."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import tower
from lomax_modern.engine.tower import (
    Tumble,
    Turm,
    capture_towers,
    init_tumble,
    new_tumbles,
    new_turms,
    restore_towers,
    tower_report,
    update_tumble,
)

# (initial draws) -> (n: (A0, A1, A2)) after the update of tick n  §2.54.e
SPIN_A = {  # (-64, 7, 32)
    1: (-3, 0, 1), 2: (-6, 0, 2), 3: (-9, 0, 3), 4: (-12, 0, 4), 5: (-15, 0, 5),
    7: (-21, 0, 7), 15: (-45, 0, 23), 31: (-108, 0, 79), 63: (-282, 7, 287),
    99: (-555, 43, 675), 149: (-1068, 122, 1481), 189: (-1590, 207, 2351),
    197: (-1707, 231, 2549), 198: (-1722, 234, 2574),
}  # fmt: skip
SPIN_B = {  # (0, 0, 0)
    1: (-1, -1, -1), 2: (-2, -2, -2), 3: (-3, -3, -3), 4: (-4, -4, -4), 5: (-5, -5, -5),
    7: (-7, -7, -7), 15: (-15, -15, -15), 31: (-46, -31, -46), 63: (-156, -94, -156),
    99: (-357, -204, -357), 149: (-770, -425, -770), 189: (-1212, -654, -1212),
    197: (-1313, -707, -1313), 198: (-1326, -714, -1326),
}  # fmt: skip


def _rand(a: int, b: int, c: int):
    """A source whose three draws give initial rates (a, b, c): a in {0, -64}, c in {0, 32}."""
    seq = iter([0x40 if a else 0, b | 0x1F8, 0x20 if c else 0])
    return lambda: next(seq)


def _tumble(x=6045, y=281, rates=(-64, 7, 32), flags=0x100) -> Tumble:
    t = Tumble(place_x=x, place_y=y, flags=flags)
    init_tumble(t, _rand(rates[0], rates[1], rates[2]))
    t.spawned = True
    return t


def _state(cam_x=5885, cam_y=128, view_w=320):
    # the hero stands in the middle of the view, as the camera's rule has it (§2.11.f)
    return SimpleNamespace(
        camera=SimpleNamespace(cam_x=cam_x, cam_y=cam_y),
        view_w=view_w,
        tick_count=0,
        player=SimpleNamespace(x=cam_x + view_w // 2 - 8, width=16),
        level=SimpleNamespace(width_px=100_000),
    )


def test_init_draws_the_three_rates_in_order() -> None:
    assert _tumble(rates=(-64, 7, 32)).rate == (-64, 7, 32)
    assert _tumble(rates=(0, 3, 0)).rate == (0, 3, 0)
    t = Tumble(place_x=1, place_y=2, flags=0x100)
    init_tumble(t, iter([0x7F, 0x7B, 0xFF]).__next__)  # r & 0x40, r & 7, r & 0x20
    assert t.rate == (-64, 3, 32) and t.rot == (0, 0, 0) and not t.triggered


@pytest.mark.parametrize("rates, table", [((-64, 7, 32), SPIN_A), ((0, 0, 0), SPIN_B)])
def test_spin_tables_and_the_release_tick(rates, table) -> None:
    t, st = _tumble(rates=rates), _state()
    update_tumble(st, t)  # the trigger tick does nothing else
    assert t.triggered and t.window == 3 and t.rate == rates and t.y == 281
    for n in range(1, 199):
        assert t.spawned, n
        update_tumble(st, t)
        assert t.y == 281 + n
        if n in table:
            assert t.rot == table[n], (rates, n)
    assert not t.spawned and t.spent and t.y == 479  # n = cam_y + 350 - y0 + 1 = 198
    if rates == (-64, 7, 32):
        assert t.rate[:1] == (-64 - 2 * 198,)


def test_the_first_triple_after_the_trigger_tick_is_still_the_initial_one() -> None:
    t, st = _tumble(), _state()
    update_tumble(st, t)
    assert t.rate == (-64, 7, 32)
    update_tumble(st, t)
    assert t.rate == (-66, 8, 36)


def test_second_placement_rate_zero_branch_and_release_tick() -> None:
    t, st = _tumble(x=6253, y=238, rates=(-64, 3, 0)), _state(cam_x=6253 - 160)
    update_tumble(st, t)
    for n in range(1, 242):
        update_tumble(st, t)
        if n == 1:
            assert t.rot == (-3, 0, -1)
        if n == 63:
            assert t.rot == (-282, 3, -156)
        assert t.spawned == (n < 241), n


def test_a_still_camera_releases_at_cam_y_plus_350_minus_y0_plus_1() -> None:
    t, st = _tumble(y=300), _state(cam_y=50)
    update_tumble(st, t)
    for n in range(1, 200):
        update_tumble(st, t)
        if not t.spawned:
            assert n == 50 + 350 - 300 + 1
            break
    else:
        pytest.fail("not released")


@pytest.mark.parametrize(
    "delta, triggers",
    [
        (-17, False),
        (-16, False),
        (-15, True),
        (0, True),
        (15, True),
        (16, False),
        (17, False),
    ],
)
@pytest.mark.parametrize("view_w", [320, 640])
def test_the_trigger_window_is_the_middle_of_the_screen_whatever_its_width(
    delta: int, triggers: bool, view_w: int
) -> None:
    t = _tumble(x=2000)
    update_tumble(_state(cam_x=2000 - view_w // 2 - delta, view_w=view_w), t)
    assert t.triggered is triggers
    assert t.window == (3 if triggers else 1)


def test_the_rates_step_by_the_asymmetric_rule_and_words_wrap_at_16_bits() -> None:
    t, st = _tumble(rates=(0, 0, 0)), _state()
    update_tumble(st, t)
    t.rot = (32767, -32768, 0)
    update_tumble(st, t)
    assert (
        t.rot[0] == 32766 and t.rot[1] == 32767
    )  # -1 each from the floor shift; -32768 wraps
    t.rot = (-32768, 0, 0)
    t.rate = (200, 0, 0)  # a positive rate steps +4 and shifts right
    update_tumble(st, t)
    assert t.rate[0] == 204 and t.rot[0] == -32768 + (204 >> 5)


def test_a_negative_rate_shift_is_a_floor_not_a_truncation() -> None:
    t, st = _tumble(rates=(0, 0, 0)), _state()
    update_tumble(st, t)
    update_tumble(st, t)
    assert t.rate == (-2, -2, -2) and t.rot == (-1, -1, -1)  # (-2) >> 5 = -1, not 0


# --- Turm -----------------------------------------------------------------------------------------


def _level(*entries):
    return SimpleNamespace(
        gnmy=[
            SimpleNamespace(name=n, x=x, y=y, flags=f, params=())
            for n, x, y, f in entries
        ]
    )


def test_turm_y_is_the_placement_y_plus_10_and_it_is_never_updated() -> None:
    (a, b, c) = new_turms(
        _level(
            ("Turm", 3431, 309, 0x100),
            ("Turm", 4015, 310, 0x100),
            ("Turm", 5346, 312, 0x100),
        )
    )
    assert (a.y, b.y, c.y) == (319, 320, 322) and a.window == 1
    st = SimpleNamespace(
        camera=SimpleNamespace(cam_x=3431 - 160, cam_y=200),
        view_w=320,
        tick_count=0,
        entities=SimpleNamespace(turms=[a], tumbles=[]),
        rand=lambda: 0,
    )
    for _ in range(60):
        st.tick_count += 1
        tower.step_turms(st, None)
    assert a.spawned and (a.x, a.y) == (3431, 319)  # the same after any number of ticks


def test_the_class_is_at_least_one() -> None:
    (a,) = new_turms(_level(("Turm", 1, 2, 0)))
    (b,) = new_tumbles(_level(("Tumble", 1, 2, 0)))
    assert a.window == 1 and b.window == 1


# --- the family step ---------------------------------------------------------------------------------


def _world(tumbles, cam):
    st = _state(*cam)
    st.entities = SimpleNamespace(turms=[], tumbles=tumbles)
    seq = iter([0x40, 7, 0x20] * 50)
    st.rand = lambda: next(seq)
    return st


def test_a_tumble_spawns_in_its_window_triggers_and_is_never_despawned_after() -> None:
    (t,) = new_tumbles(_level(("Tumble", 6045, 281, 0x100)))
    st = _world(
        [t], (5885 - 400, 128)
    )  # the camera is 400 px short: outside (160, 110)
    for _ in range(8):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert not t.spawned
    st.camera.cam_x = 5885
    for _ in range(8):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert t.spawned and t.triggered and t.window == 3
    st.camera.cam_x = 0  # a triggered tumble is class 3
    for _ in range(30):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert t.spawned or t.spent


def test_a_released_tumble_is_spent_until_the_level_is_rebuilt() -> None:
    (t,) = new_tumbles(_level(("Tumble", 6045, 281, 0x100)))
    st = _world([t], (5885, 128))
    for _ in range(400):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert t.spent and not t.spawned
    (fresh,) = new_tumbles(_level(("Tumble", 6045, 281, 0x100)))
    assert not fresh.spent and not fresh.triggered and fresh.y == 281


def test_an_untriggered_tumble_is_despawned_outside_its_window_and_redraws_on_respawn() -> (
    None
):
    (t,) = new_tumbles(_level(("Tumble", 6045, 281, 0x100)))
    st = _world(
        [t], (6045 - 160 - 20, 128)
    )  # inside the window, 20 px from the trigger
    for _ in range(8):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert t.spawned and not t.triggered and t.rate == (-64, 7, 32)
    st.camera.cam_x = 0
    for _ in range(8):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert not t.spawned and not t.spent  # class 1 despawns (tick % 3 == 1)
    st.camera.cam_x = 6045 - 160 - 20
    for _ in range(8):
        st.tick_count += 1
        tower.step_tumbles(st, None)
    assert t.spawned  # re-spawned: the init ran again (three more draws)


# --- snapshot / report ---------------------------------------------------------------------------------


def test_snapshot_round_trip() -> None:
    t, st = _tumble(), _state()
    update_tumble(st, t)
    for _ in range(40):
        update_tumble(st, t)
    st.entities = SimpleNamespace(
        turms=new_turms(_level(("Turm", 10, 20, 0x100))), tumbles=[t]
    )
    snap = SimpleNamespace(**capture_towers(st))
    before = capture_towers(st)
    st.level = _level(("Turm", 10, 20, 0x100), ("Tumble", 6045, 281, 0x100))
    restore_towers(st, snap)
    assert capture_towers(st) == before
    (u,) = st.entities.tumbles
    assert u.triggered and u.rot == t.rot and u.rate == t.rate and u.window == 3


def test_report_counts_the_towers() -> None:
    (a,) = new_turms(_level(("Turm", 1, 2, 0x100)))
    st = SimpleNamespace(entities=SimpleNamespace(turms=[a], tumbles=[]))
    text = tower_report(st)
    assert text.startswith("tower: 1 Turm, 0 Tumble placements, 0 spawned")
    assert "drawn as textured 3-D quads" in text
    assert (
        tower_report(SimpleNamespace(entities=SimpleNamespace(turms=[], tumbles=[])))
        == ""
    )
    assert isinstance(a, Turm)
