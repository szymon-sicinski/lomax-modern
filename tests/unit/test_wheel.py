"""S0-18: the weapon wheel's pure model and the Tab binding (``docs/file-formats.md`` §2.43).

Synthetic sine table only.  The spec's numbers (§2.43.j) come from the real table of the
executable; here the six rest points are reproduced by pinning the twelve table entries the
spec lists (``S`` and ``C`` at idx 0/170/341/511/682/853), and every other row is checked against
the formula applied to the same synthetic table.  Rows that depend on other real-table entries
(the ring at T+1, T+15 and T+29) are covered only by the ``realgame`` test.
"""

from __future__ import annotations

import math

import pytest

from lomax_modern.engine.entities import Input
from lomax_modern.engine.wheel import (
    ICON_CLIPS,
    ICON_POSES,
    ICON_RATES,
    SND_CLOSE,
    SND_OPEN,
    SND_STEP,
    Wheel,
    extend_sine,
)
from lomax_modern.input import (
    DEFAULT_KEYMAP,
    ORIGINAL_KEYMAP,
    SDL_SCANCODE_TAB,
    SDLK_SPACE,
    SDLK_TAB,
    SDLK_e,
    controls_hint,
    scancode_key,
)

#: §2.43.j: ``S`` at the six rest idx and ``C`` = ``S[idx + 256]`` there.
REST_IDX = (0, 170, 341, 511, 682, 853)
REST_S = (0, 14145, 14217, 114, -14145, -14217)
REST_C = (16384, 8266, -8142, -16383, -8266, 8142)


def _table() -> tuple[int, ...]:
    table = [round(16384 * math.sin(2 * math.pi * i / 1024)) for i in range(1024)]
    for idx, s, c in zip(REST_IDX, REST_S, REST_C):
        table[idx] = s
        table[(idx + 256) % 1024] = c
    return tuple(table)


SINE = _table()
HERO = (1000, 500)
#: The spec's six rest points (θ = 0, 60, …, 300) relative to the centre (hero, y - 20).
REST_POINTS = ((0, -59), (33, -39), (34, -1), (0, 19), (-33, -1), (-34, -39))


def _trunc(a: int, b: int) -> int:
    return int(
        a / b
    )  # float division, then toward zero: C semantics for these magnitudes


def _new(selection: int = 1) -> Wheel:
    return Wheel.create(*HERO, selection, SINE)


def _run(wheel, ticks, selection=1, **plan):
    """Tick ``wheel`` for ticks 1..``ticks`` (T = 0); ``plan`` maps a keyword to a tick predicate.

    Returns ``(log, selection)`` with one dict per tick: radius, angle, turn, sounds, released.
    """
    log = []
    for k in range(1, ticks + 1):
        args = {
            name: plan.get(name, lambda _k: False)(k)
            for name in ("held_left", "held_right", "new_select", "lock", "paused")
        }
        events = wheel.update(selection=selection, **args)
        sounds = [v for kind, v in events if kind == "sound"]
        for kind, value in events:
            if kind == "select":
                selection = value
        released = any(kind == "release" for kind, _ in events)
        log.append(
            {
                "k": k,
                "radius": wheel.radius,
                "angle": wheel.angle,
                "turn": wheel.turn,
                "sounds": sounds,
                "released": released,
                "pos": wheel.saved_pos,
                "sel": selection,
            }
        )
        if released:
            break
    return log, selection


def _at(log, k):
    return next(entry for entry in log if entry["k"] == k)


def _offsets(wheel):
    return [(i.x - HERO[0], i.y - HERO[1]) for i in wheel.ring_positions()]


# --- creation and the opening -------------------------------------------------------------


def test_creation_tick_state() -> None:
    wheel = _new()

    assert (wheel.radius, wheel.angle, wheel.turn) == (0, 300, 0)
    assert (wheel.cx, wheel.cy) == (1000, 480)
    assert set(_offsets(wheel)) == {(0, -20)}  # all six at the centre
    assert not any(icon.front for icon in wheel.ring_positions())


def test_opening_radius_and_angle_per_tick() -> None:
    log, _ = _run(_new(), 30)

    for k in range(1, 31):
        assert _at(log, k)["radius"] == 2 * k
        assert _at(log, k)["angle"] == (300 + 6 * k) % 360
    assert (_at(log, 10)["radius"], _at(log, 10)["angle"]) == (20, 0)
    assert (_at(log, 29)["radius"], _at(log, 29)["angle"]) == (58, 114)
    assert (_at(log, 30)["radius"], _at(log, 30)["angle"]) == (60, 120)
    assert all(
        not entry["sounds"] for entry in log
    )  # no sound while opening; no input read


def test_ring_at_rest_matches_the_spec_points() -> None:
    wheel = _new()
    _run(wheel, 30)

    offsets = _offsets(wheel)  # hero-relative, as the spec lists them (§2.43.j)
    spec = {
        "EINS": (34, -1),
        "ZWEI": (0, 19),
        "DREI": (-33, -1),
        "VIER": (-34, -39),
        "FUNF": (0, -59),
        "SECH": (33, -39),
    }
    assert dict(zip(ICON_CLIPS, offsets)) == spec
    fronts = [icon.index for icon in wheel.ring_positions() if icon.front]
    assert fronts == [4]  # FUNF for selection 1


def test_six_ring_points_at_rest_theta() -> None:
    wheel = _new()
    wheel.radius = 60
    for angle_zero_icon in range(6):  # icon 0's θ = 60 * n gives the six points in turn
        wheel.angle = 60 * angle_zero_icon
        point = wheel.ring_positions()[0]
        assert (point.x - HERO[0], point.y - HERO[1]) == REST_POINTS[angle_zero_icon]


@pytest.mark.parametrize("theta", range(360))
def test_ring_formula_is_integer_truncating_division(theta: int) -> None:
    wheel = _new()
    wheel.radius, wheel.angle = 37, theta
    ext = extend_sine(SINE)
    for icon in wheel.ring_positions():
        idx = (28444 * ((theta + 60 * icon.index) % 360)) // 10000
        assert icon.x == 1000 + _trunc(ext[idx] * 37, 24966)
        assert icon.y == 480 - _trunc(ext[idx + 256] * 37, 24966)


@pytest.mark.parametrize("theta", [350, 355, 356, 357, 358, 359, 0, 1, 2, 3, 4, 5, 10])
def test_front_window_is_idx_below_10_or_above_1010(theta: int) -> None:
    wheel = _new()
    wheel.radius, wheel.angle = 60, theta  # icon 0 sits at θ

    assert wheel.ring_positions()[0].front == (
        theta in (356, 357, 358, 359, 0, 1, 2, 3)
    )
    wheel.radius = 58  # never a front icon while opening or closing
    assert not wheel.ring_positions()[0].front


def test_front_icon_pose_sequence_for_funf() -> None:
    wheel = _new()
    log, _ = _run(wheel, 60)

    poses = [_at(log, k)["pos"] >> 8 for k in range(30, 60)]  # T+30 ...
    assert [_at(log, k)["pos"] for k in (30, 31, 32, 33)] == [68, 136, 204, 272]
    assert poses[:3] == [0, 0, 0]  # the first advance is in T+30: one tick short
    assert poses[3:7] == [1] * 4 and poses[7:11] == [2] * 4 and poses[11:15] == [3] * 4
    assert poses[15:18] == [0, 0, 0]  # wrap at 4 poses


@pytest.mark.parametrize(
    ("selection", "clip"),
    [(0, "VIER"), (1, "FUNF"), (2, "SECH"), (3, "EINS"), (4, "ZWEI"), (5, "DREI")],
)
def test_front_icon_per_selection(selection: int, clip: str) -> None:
    wheel = _new(selection)
    _run(wheel, 30, selection=selection)

    (front,) = [i for i in wheel.ring_positions() if i.front]
    assert ICON_CLIPS[front.index] == clip


def test_icon_tables_are_the_spec_tables() -> None:
    assert dict(zip(ICON_CLIPS, ICON_RATES)) == {
        "EINS": 60, "ZWEI": 34, "DREI": 80, "VIER": 64, "FUNF": 68, "SECH": 64,
    }  # fmt: skip
    assert dict(zip(ICON_CLIPS, ICON_POSES)) == {
        "EINS": 10, "ZWEI": 8, "DREI": 8, "VIER": 12, "FUNF": 4, "SECH": 19,
    }  # fmt: skip


# --- turning ----------------------------------------------------------------------------


def test_left_held_steps_every_15_ticks_from_t31() -> None:
    log, selection = _run(_new(), 80, held_left=lambda k: True)

    assert [k for k in range(1, 81) if _at(log, k)["sounds"] == [SND_STEP]] == [
        31,
        46,
        61,
        76,
    ]
    assert [_at(log, k)["sel"] for k in (30, 31, 46, 61, 76)] == [1, 2, 3, 4, 5]
    assert selection == 5
    assert (_at(log, 31)["turn"], _at(log, 31)["angle"]) == (14, 116)
    assert _at(log, 32)["angle"] == 112
    assert (_at(log, 45)["turn"], _at(log, 45)["angle"]) == (0, 60)
    assert _at(log, 46)["angle"] == 56  # the next step's tick


def test_front_clip_state_is_shared_and_zeroed_on_a_step() -> None:
    log, _ = _run(_new(), 45, held_left=lambda k: True)

    # T+30..T+31: FUNF advances 68, 136; the step zeroes the state and the same tick's front
    # advance (FUNF is still at θ = 356) leaves 68; SECH takes over at T+45 and continues it.
    assert _at(log, 30)["pos"] == 68
    assert _at(log, 31)["pos"] == 68
    assert _at(log, 44)["pos"] == 68
    assert (
        _at(log, 45)["pos"] == 68 + 64
    )  # 132: the new front icon continues the position


def test_right_steps_down_and_turns_the_other_way() -> None:
    log, selection = _run(_new(), 35, held_right=lambda k: True)

    assert selection == 0
    assert _at(log, 31)["sounds"] == [SND_STEP]
    assert (_at(log, 31)["turn"], _at(log, 31)["angle"]) == (-14, 124)
    assert _at(log, 32)["angle"] == 128


def test_left_wins_when_both_are_held() -> None:
    _log, selection = _run(
        _new(), 31, held_left=lambda k: True, held_right=lambda k: True
    )

    assert selection == 2


@pytest.mark.parametrize(
    ("start", "key", "end"), [(5, "held_left", 0), (0, "held_right", 5)]
)
def test_selection_wraps(start: int, key: str, end: int) -> None:
    wheel = _new(start)
    _, selection = _run(wheel, 31, selection=start, **{key: lambda k: True})

    assert selection == end


def test_input_is_not_read_while_opening() -> None:
    log, selection = _run(
        _new(), 30, held_left=lambda k: True, held_right=lambda k: True
    )

    assert selection == 1 and all(not e["sounds"] for e in log)


# --- closing ---------------------------------------------------------------------------


def test_close_from_full_releases_28_ticks_later() -> None:
    c = 40
    log, selection = _run(
        _new(),
        200,
        new_select=lambda k: k in (c, c + 5),  # a second Select is ignored
    )

    assert _at(log, c)["sounds"] == [SND_CLOSE]
    assert _at(log, c)["radius"] == 56
    assert _at(log, c + 1)["radius"] == 54 and _at(log, c + 27)["radius"] == 2
    assert _at(log, c + 5)["sounds"] == []
    assert log[-1]["k"] == c + 28 and log[-1]["released"]
    assert _at(log, c + 1)["angle"] == (_at(log, c)["angle"] + 6) % 360
    assert _at(log, c + 1)["turn"] == 100
    assert selection == 1  # no confirm, no cancel


def test_close_during_the_opening() -> None:
    c = 10
    log, _ = _run(_new(), 100, new_select=lambda k: k == c)

    assert _at(log, c)["sounds"] == [SND_CLOSE] and _at(log, c)["radius"] == 14
    assert [_at(log, c + n)["radius"] for n in range(1, 7)] == [12, 10, 8, 6, 4, 2]
    assert log[-1]["k"] == c + 7 and log[-1]["released"]


def test_close_during_a_turn_keeps_the_stepped_selection() -> None:
    log, selection = _run(
        _new(), 100, held_left=lambda k: k < 36, new_select=lambda k: k == 36
    )

    assert selection == 2
    assert _at(log, 36)["radius"] == 56 and _at(log, 36)["turn"] == 100
    assert log[-1]["k"] == 64 and log[-1]["released"]


# --- lock and pause --------------------------------------------------------------------------


def test_lock_blocks_steps_and_closes_but_a_running_turn_finishes() -> None:
    log, selection = _run(
        _new(),
        60,
        held_left=lambda k: True,
        lock=lambda k: 33 <= k <= 50,
        new_select=lambda k: k == 40,  # under the lock: does nothing
    )

    steps = [k for k in range(1, 61) if _at(log, k)["sounds"] == [SND_STEP]]
    assert steps == [31, 51]
    assert _at(log, 45)["turn"] == 0  # the turn ran to its end under the lock
    assert not any(SND_CLOSE in e["sounds"] for e in log)
    assert selection == 3


def test_pause_freezes_radius_angle_turn_and_animation() -> None:
    log, _ = _run(_new(), 25, paused=lambda k: 10 <= k <= 20)

    assert all(
        _at(log, k)["radius"] == 18 for k in range(10, 21)
    )  # T+10..T+20: stays 18
    assert _at(log, 21)["radius"] == 20  # resumes the tick after

    wheel = _new()
    log, _ = _run(wheel, 40, paused=lambda k: 33 <= k <= 36)
    assert _at(log, 32)["pos"] == _at(log, 36)["pos"] == 204  # the front clip waits too


def test_a_press_while_paused_still_closes() -> None:
    log, _ = _run(_new(), 12, paused=lambda k: k == 12, new_select=lambda k: k == 12)

    assert _at(log, 12)["sounds"] == [SND_CLOSE]
    assert (
        _at(log, 12)["radius"] == 20
    )  # 22 - 2: the close request is not gated by pause
    assert not log[-1]["released"]


def test_release_when_the_radius_reaches_zero() -> None:
    wheel = _new()
    wheel.radius = 2
    events = wheel.update(False, False, True, False, False, 1)

    assert ("release", 0) in events and ("sound", SND_CLOSE) in events
    assert SND_OPEN != SND_STEP != SND_CLOSE


def test_sine_table_must_have_1024_entries() -> None:
    with pytest.raises(ValueError):
        extend_sine((0,) * 1000)
    assert extend_sine(SINE)[1024:] == SINE[:256]


# --- the key binding -------------------------------------------------------------------------


@pytest.mark.parametrize("keymap", [DEFAULT_KEYMAP, ORIGINAL_KEYMAP])
def test_tab_is_the_wheel_in_both_layouts(keymap) -> None:
    for key in (SDLK_TAB, scancode_key(SDL_SCANCODE_TAB)):
        assert key in keymap.select
        assert keymap.update({key}, set()).select
        assert keymap.update(
            set(), {key}
        ).select  # a tap inside one poll still registers
    assert SDLK_TAB == 0x09 and SDL_SCANCODE_TAB == 43
    assert not keymap.update(set(), set()).select
    assert SDLK_SPACE not in keymap.select and SDLK_e not in keymap.select


def test_space_stays_jump_and_e_stays_throw() -> None:
    assert DEFAULT_KEYMAP.update({SDLK_SPACE}, set()) == Input(jump=True)
    assert DEFAULT_KEYMAP.update({SDLK_e}, set()) == Input(throw=True)
    assert not ORIGINAL_KEYMAP.update({SDLK_SPACE}, set()).jump  # original: W jumps


@pytest.mark.parametrize("keys", ["default", "original"])
def test_controls_hint_lists_tab(keys: str) -> None:
    assert "Tab weapon wheel" in controls_hint(keys)
