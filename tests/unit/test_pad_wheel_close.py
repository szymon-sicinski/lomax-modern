"""Pad A / B close the open weapon wheel (``PadWheelClose``).  Synthetic levels only."""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.engine import Input
from lomax_modern.input import SDLK_SPACE, SDLK_TAB, PadWheelClose, keymap_for
from lomax_modern.pad import PAD_A, PAD_B, PAD_L1, PadState
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_wheel_state import _sounds, _state

A, B, L1 = 0, 1, 9  # SDL_GameControllerButton
BUTTONS = [A, B]


def press(button):
    return ("button", 1, button, 1)


def release(button):
    return ("button", 1, button, 0)


class _Play:
    """``play``'s per-tick input path: pad events -> filter -> keymap -> tick."""

    def __init__(self, state, layout="default"):
        self.state, self.pads = state, PadState()
        self.keymap, self.close = keymap_for(layout), PadWheelClose()
        self.inputs: list[Input] = []

    def tick(self, *events, keys=(), key_presses=()) -> Input:
        pressed = self.pads.update(events) | set(key_presses)
        held = self.pads.held | set(keys)
        held, pressed = self.close.filter(self.keymap, self.state, held, pressed)
        inp = self.keymap.update(held, pressed)
        self.inputs.append(inp)
        self.state.tick(inp)
        return inp

    def idle(self, ticks) -> None:
        for _ in range(ticks):
            self.tick()


def _open(tmp_path: Path, layout="default") -> _Play:
    play = _Play(_state(tmp_path), layout)
    play.tick(press(L1))
    play.tick(release(L1))
    play.idle(38)  # fully open
    assert play.state.wheel is not None and play.state.wheel.radius == 60
    return play


def _assert_hero_untouched(play: _Play, since: int) -> None:
    assert not any(inp.jump or inp.weapon for inp in play.inputs[since:])
    assert play.state.player.on_ground


@pytest.mark.parametrize("layout", ["default", "original"])
@pytest.mark.parametrize("button", BUTTONS)
def test_a_or_b_closes_like_l1_and_keeps_the_weapon(tmp_path, button, layout):
    play = _open(tmp_path, layout)
    play.state.weapon_select = 4
    start = len(play.inputs)
    tick = play.state.tick_count

    play.tick(press(button))
    play.tick(release(button))
    play.idle(40)

    assert play.state.wheel is None
    assert play.state.weapon_select == 4
    assert (tick, 0x18) in _sounds(play.state)
    _assert_hero_untouched(play, start)


@pytest.mark.parametrize("button", BUTTONS)
def test_a_held_closing_button_never_reaches_the_hero_until_released(tmp_path, button):
    play = _open(tmp_path)
    start = len(play.inputs)

    play.tick(press(button))
    play.idle(80)  # still down, long after the release of the ring

    assert play.state.wheel is None
    _assert_hero_untouched(play, start)

    play.tick(release(button))
    again = play.tick(press(button))
    assert (again.jump, again.weapon) == (button == A, button == B)


@pytest.mark.parametrize("button", BUTTONS)
def test_a_tap_within_one_poll_closes(tmp_path, button):
    play = _open(tmp_path)
    start = len(play.inputs)

    play.tick(press(button), release(button))
    play.idle(40)

    assert play.state.wheel is None
    _assert_hero_untouched(play, start)


@pytest.mark.parametrize("button", BUTTONS)
def test_it_closes_while_l1_is_still_held(tmp_path, button):
    play = _Play(_state(tmp_path))
    play.tick(press(L1))
    play.idle(39)
    start = len(play.inputs)

    play.tick(press(button))
    play.idle(80)  # both still down

    assert play.state.wheel is None  # closed, and not reopened by the held L1
    assert [i for _, i in _sounds(play.state)] == [0x17, 0x18]
    _assert_hero_untouched(play, start)


@pytest.mark.parametrize("button", BUTTONS)
def test_a_press_on_the_last_closing_tick_does_not_reopen(tmp_path, button):
    play = _open(tmp_path)
    play.tick(press(L1))
    play.tick(release(L1))
    while play.state.wheel.radius > 2:
        play.idle(1)
    start = len(play.inputs)

    play.tick(press(button))  # the ring is released on this tick
    play.idle(40)

    assert play.state.wheel is None
    assert [i for _, i in _sounds(play.state)] == [0x17, 0x18]
    _assert_hero_untouched(play, start)


@pytest.mark.parametrize("button", BUTTONS)
def test_without_a_wheel_a_and_b_are_unchanged(tmp_path, button):
    play = _Play(_state(tmp_path))
    first = play.tick(press(button))
    held = play.tick()
    expected = Input(jump=button == A, weapon=button == B)
    assert first == held == expected


def test_the_keyboard_is_unchanged_while_the_wheel_is_open(tmp_path):
    play = _open(tmp_path)
    keys = {SDLK_SPACE}
    assert play.tick(keys=keys, key_presses=keys) == Input(jump=True)
    assert play.state.wheel.turn == 0  # Space does not close
    assert play.tick(keys={SDLK_TAB}, key_presses={SDLK_TAB}) == Input(select=True)


def test_play_runs_pad_input_through_the_filter(tmp_path, monkeypatch):
    """``play``'s script, and its catch-up tick, both hide the closing button."""
    root = build_install(tmp_path / "game")
    poll = {"held": frozenset(), "pressed": frozenset()}
    captured = {}

    class PadWindow(_FakeWindow):
        def poll_input(self):
            return poll["held"], poll["pressed"], False

    def stub_run_slice(*args, **kwargs):
        captured.update(kwargs)
        return (None, None)

    monkeypatch.setattr(cli, "Window", PadWindow)
    monkeypatch.setattr(cli, "run_slice", stub_run_slice)
    assert cli.main(["play", str(root), "--seconds", "1", "--sprite-scale", "2"]) == 0

    state = _state(tmp_path)
    state.tick(Input(select=True))
    state.tick(Input())
    poll["held"] = poll["pressed"] = frozenset({PAD_A, PAD_B})
    assert captured["script"](0, state) == Input(select=True)
    assert captured["catch_up"].held_input() == Input()
    poll["held"] = poll["pressed"] = frozenset({PAD_L1})
    assert captured["script"](1, state) == Input(select=True)
