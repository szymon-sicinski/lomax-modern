"""Pad ids, thresholds, release rules and their way into ``poll_input``.

Synthetic event tuples and the fake SDL of ``test_controller``: no device, no
game data.
"""

from __future__ import annotations

import pytest
from test_controller import _axis, _button, _Device, _focus, _key, _window

from lomax_modern.confirm import CANCEL, answer
from lomax_modern.engine.entities import Input
from lomax_modern.engine.mapscreen_loop import map_inputs
from lomax_modern.engine.wheel import MAX_RADIUS, Wheel
from lomax_modern.input import SCANCODE_FLAG, SDLK_LEFT, SDLK_UP, SDLK_p, keymap_for
from lomax_modern.pad import (
    PAD_A,
    PAD_B,
    PAD_BACK,
    PAD_DOWN,
    PAD_FLAG,
    PAD_L1,
    PAD_LEFT,
    PAD_R1,
    PAD_R2,
    PAD_R3,
    PAD_RIGHT,
    PAD_START,
    PAD_UP,
    PAD_X,
    PAD_Y,
    STICK_ENGAGE,
    STICK_RELEASE,
    TRIGGER_ENGAGE,
    TRIGGER_RELEASE,
    PadState,
)

A, B, X, Y, BACK, GUIDE, START, L3, R3, L1, R1, UP, DOWN, LEFT, RIGHT = range(15)
LX, LY, RX, RY, LT, RT = range(6)
FULL = 32767


def press(code, pad=1):
    return ("button", pad, code, 1)


def release(code, pad=1):
    return ("button", pad, code, 0)


def axis(code, value, pad=1):
    return ("axis", pad, code, value)


def stick(x, y, pad=1):
    return [axis(LX, x, pad), axis(LY, y, pad)]


# -- the §4 table ---------------------------------------------------------------

TABLE = [
    ([press(LEFT)], {PAD_LEFT}, Input(left=True)),
    ([press(RIGHT)], {PAD_RIGHT}, Input(right=True)),
    ([press(UP)], {PAD_UP}, Input(up=True)),
    ([press(DOWN)], {PAD_DOWN}, Input(down=True)),
    (stick(-FULL - 1, 0), {PAD_LEFT}, Input(left=True)),
    (stick(FULL, 0), {PAD_RIGHT}, Input(right=True)),
    (stick(0, -FULL - 1), {PAD_UP}, Input(up=True)),
    (stick(0, FULL), {PAD_DOWN}, Input(down=True)),
    (stick(23000, 23000), {PAD_RIGHT, PAD_DOWN}, Input(right=True, down=True)),
    (stick(-23000, -23000), {PAD_LEFT, PAD_UP}, Input(left=True, up=True)),
    ([press(A)], {PAD_A}, Input(jump=True)),
    ([press(X)], {PAD_X}, Input(throw=True)),
    ([press(B)], {PAD_B}, Input(weapon=True)),
    ([press(Y)], {PAD_Y}, Input(spare=True)),
    ([press(L1)], {PAD_L1}, Input(select=True)),
    ([press(R1)], {PAD_R1}, Input(run=True)),
    ([axis(RT, FULL)], {PAD_R2}, Input(run=True)),
    # Rows with no engine action.
    ([press(BACK)], {PAD_BACK}, Input()),
    ([press(START)], {PAD_START}, Input()),
    ([press(R3)], {PAD_R3}, Input()),
    ([press(GUIDE)], {PAD_FLAG | GUIDE}, Input()),
    ([press(L3)], {PAD_FLAG | L3}, Input()),
    ([axis(LT, FULL)], set(), Input()),
    ([axis(RX, FULL), axis(RY, FULL)], set(), Input()),
]


@pytest.mark.parametrize("layout", ["default", "original"])
@pytest.mark.parametrize("events, ids, expected", TABLE)
def test_mapping_table(layout, events, ids, expected):
    state = PadState()
    pressed = state.update(events)
    assert state.held == pressed == ids
    assert keymap_for(layout).update(state.held, pressed) == expected


def test_pad_ids_never_collide_with_keys():
    ids = [PAD_A, PAD_B, PAD_X, PAD_Y, PAD_BACK, PAD_START, PAD_R3, PAD_L1, PAD_R1, PAD_R2]
    ids += [PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT]
    assert len(set(ids)) == len(ids)
    # Every keysym and scancode id is below twice the scancode flag.
    assert min(ids) >= PAD_FLAG == 2 * SCANCODE_FLAG


# -- thresholds -----------------------------------------------------------------


@pytest.mark.parametrize(
    "travel, held",
    [
        ([STICK_ENGAGE - 1], False),
        ([STICK_ENGAGE], True),
        ([FULL, STICK_RELEASE], True),
        ([FULL, STICK_RELEASE - 1], False),
        ([FULL, 0, STICK_ENGAGE - 1], False),  # released, so it must engage again
    ],
)
def test_stick_hysteresis(travel, held):
    state = PadState()
    for value in travel:
        state.update([axis(LX, value)])
    assert state.held == ({PAD_RIGHT} if held else set())


def test_stick_radius_is_that_of_the_whole_stick():
    state = PadState()
    state.update(stick(9300, 9300))  # each axis below the engage value, radius above it
    assert state.held == {PAD_RIGHT, PAD_DOWN}


def test_tilted_push_does_not_trip_the_other_axis():
    state = PadState()
    state.update(stick(FULL, 12000))  # about 20 degrees
    assert state.held == {PAD_RIGHT}
    state.update(stick(FULL, 15000))  # about 25 degrees: the diagonal sector
    assert state.held == {PAD_RIGHT, PAD_DOWN}
    state.update(stick(FULL, 12000))  # back over the edge: down stays
    assert state.held == {PAD_RIGHT, PAD_DOWN}
    state.update(stick(FULL, 9000))  # about 15 degrees
    assert state.held == {PAD_RIGHT}


def test_x_then_y_events_of_one_tick_press_nothing_in_between():
    state = PadState()
    state.update(stick(0, -FULL))
    assert state.update(stick(FULL, 0)) == {PAD_RIGHT}


@pytest.mark.parametrize(
    "travel, held",
    [
        ([TRIGGER_ENGAGE - 1], False),
        ([TRIGGER_ENGAGE], True),
        ([FULL, TRIGGER_RELEASE], True),
        ([FULL, TRIGGER_RELEASE - 1], False),
    ],
)
def test_trigger_threshold(travel, held):
    state = PadState()
    for value in travel:
        state.update([axis(RT, value)])
    assert state.held == ({PAD_R2} if held else set())


# -- edges, merging, release ----------------------------------------------------


def test_press_edge_once_and_a_tap_counts():
    state = PadState()
    assert state.update([press(A)]) == {PAD_A}
    assert state.update([]) == set() and state.held == {PAD_A}
    assert state.update([release(A), press(X), release(X)]) == {PAD_X}
    assert state.held == set()


def test_stick_on_a_held_dpad_direction_is_no_new_press():
    state = PadState()
    state.update([press(LEFT)])
    assert state.update(stick(-FULL, 0)) == set()
    state.update([release(LEFT)])
    assert state.held == {PAD_LEFT}


@pytest.mark.parametrize(
    "button, x, y", [(LEFT, FULL, 0), (RIGHT, -FULL, 0), (UP, 0, FULL), (DOWN, 0, -FULL)]
)
def test_opposite_stick_and_dpad_are_neutral(button, x, y):
    state = PadState()
    state.update([press(button)])
    pressed = state.update(stick(x, y))
    assert keymap_for("default").update(state.held, pressed) == Input()


def test_up_and_down_of_two_pads_cancel_and_leave_keys_alone():
    state = PadState()
    assert state.update([press(UP, 1), press(DOWN, 2)]) == set()
    assert state.held == set()
    assert keymap_for("default").update(state.held | {SDLK_UP}, ()).up


def test_two_pads_merge_and_one_leaving_releases_only_its_own():
    state = PadState()
    state.update([press(RIGHT, 1), press(A, 1), press(A, 2), axis(RT, FULL, 2)])
    assert state.held == {PAD_RIGHT, PAD_A, PAD_R2}
    state.remove(1)
    assert state.held == {PAD_A, PAD_R2}
    state.remove(2)
    state.remove(99)
    assert state.held == set()


def test_release_all():
    state = PadState()
    state.update([press(A, 1), *stick(FULL, 0, 2)])
    state.release_all()
    assert state.held == set() and state.update([]) == set()


def test_wheel_turns_from_the_pad_while_l1_is_held():
    """L1 opens (a press edge), the direction turns; letting L1 go does not close."""
    pads, keymap = PadState(), keymap_for("default")
    wheel = Wheel.create(0, 0, 1, (0,) * 1024)
    wheel.radius = MAX_RADIUS
    steps = (([press(L1), press(LEFT)], (True, False), 2), ([release(LEFT), *stick(FULL, 0)], (False, True), 0))
    for events, sides, selection in steps:
        pressed = pads.update(events)
        inp = keymap.update(pads.held, pressed)
        assert inp.select and (inp.left, inp.right) == sides
        wheel.turn = 0
        assert ("select", selection) in wheel.update(inp.left, inp.right, False, False, False, 1)
    pressed = pads.update([release(L1)])
    assert not keymap.update(pads.held, pressed).select
    assert keymap.update((), pads.update([press(L1)])).select  # the closing press


# -- through Window.poll_input --------------------------------------------------


def _plugged(monkeypatch, *instances):
    window, lib = _window(monkeypatch)
    for index, instance in enumerate(instances or (5,)):
        lib.plug(_Device(instance), index)
    assert window.poll_input() == (frozenset(), frozenset(), False)  # ADDED presses nothing
    return window, lib


def test_poll_input_folds_pad_ids_next_to_keys(monkeypatch):
    window, lib = _plugged(monkeypatch)
    lib.queue += [_key(SDLK_LEFT), _button(5, A)]
    held, pressed, quit_ = window.poll_input()
    assert {SDLK_LEFT, PAD_A} <= held and {SDLK_LEFT, PAD_A} <= pressed and not quit_
    held, pressed, _ = window.poll_input()
    assert PAD_A in held and PAD_A not in pressed
    lib.queue.append(_button(5, A, down=False))
    held, _, _ = window.poll_input()
    assert PAD_A not in held and SDLK_LEFT in held


def test_start_is_esc_once(monkeypatch):
    window, lib = _plugged(monkeypatch)
    lib.queue.append(_button(5, START))
    _, pressed, quit_ = window.poll_input()
    assert quit_ and window.esc_pressed and not window.close_requested
    assert answer(pressed, esc=window.esc_pressed, close=window.close_requested) == CANCEL
    _, _, quit_ = window.poll_input()  # still held
    assert not quit_ and not window.esc_pressed


def test_back_is_not_esc(monkeypatch):
    window, lib = _plugged(monkeypatch)
    lib.queue.append(_button(5, BACK))
    _, pressed, quit_ = window.poll_input()
    assert PAD_BACK in pressed and not quit_ and not window.esc_pressed


def test_right_stick_click_presses_p(monkeypatch):
    window, lib = _plugged(monkeypatch)
    lib.queue.append(_button(5, R3))
    held, pressed, _ = window.poll_input()
    assert SDLK_p in pressed and SDLK_p not in held
    assert SDLK_p not in window.poll_input()[1]


def test_map_steps_once_per_stick_push(monkeypatch):
    window, lib = _plugged(monkeypatch)
    lib.queue.append(_axis(5, LX, -FULL))
    _, pressed, _ = window.poll_input()
    assert map_inputs(keymap_for("default"), pressed).left
    lib.queue.append(_axis(5, LX, -FULL + 5))
    _, pressed, _ = window.poll_input()
    assert not map_inputs(keymap_for("default"), pressed).left


def test_removed_while_holding_right_then_replugged(monkeypatch):
    window, lib = _plugged(monkeypatch)
    lib.queue += [_button(5, RIGHT), _axis(5, LX, FULL)]
    assert PAD_RIGHT in window.poll_input()[0]
    lib.queue.append(_key(SDLK_LEFT))
    lib.unplug(5)
    held, _, quit_ = window.poll_input()
    assert PAD_RIGHT not in held and SDLK_LEFT in held and not quit_
    lib.plug(_Device(6))
    held, pressed, _ = window.poll_input()
    assert not [i for i in held | pressed if i >= PAD_FLAG]
    lib.queue.append(_axis(6, LY, 100))  # nothing of the old stick is left
    assert not [i for i in window.poll_input()[0] if i >= PAD_FLAG]
    lib.queue.append(_button(6, A))
    assert PAD_A in window.poll_input()[1]


def test_removing_one_pad_keeps_the_others_hold(monkeypatch):
    window, lib = _plugged(monkeypatch, 5, 6)
    lib.queue += [_button(5, RIGHT), _button(6, A)]
    window.poll_input()
    lib.unplug(5)
    held, _, _ = window.poll_input()
    assert PAD_A in held and PAD_RIGHT not in held


@pytest.mark.parametrize("how", ["focus", "focus and unplug", "quit drain", "release_pads"])
def test_everything_held_is_released(monkeypatch, how):
    window, lib = _plugged(monkeypatch, 5, 6)
    lib.queue += [_button(5, A), _axis(5, LX, FULL)]
    window.poll_input()
    if how == "release_pads":
        window.release_pads()
    elif how == "quit drain":
        lib.queue.append(_button(6, X))
        window.poll_quit()
    else:
        lib.queue.append(_focus(False))
        if how == "focus and unplug":
            lib.unplug(6)
    held, pressed, _ = window.poll_input()
    assert not [i for i in held | pressed if i >= PAD_FLAG]


def test_no_pad_changes_nothing(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.queue.append(_key(SDLK_LEFT))
    held, pressed, quit_ = window.poll_input()
    assert held == pressed and SDLK_LEFT in held and not quit_
    assert all(i < PAD_FLAG for i in held)
    assert keymap_for("default").update(held, pressed) == Input(left=True)
