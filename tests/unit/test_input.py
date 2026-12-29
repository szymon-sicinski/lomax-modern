"""Tests for the pure keyboard → ``Input`` mapping (``lomax_modern.input``).

No display and no pad are needed: the ``Keymap`` consumes keycodes, so every
case below is a plain function call over two sets.  The acceptance cases are
left/right exclusivity (both held ⇒ neutral), jump and throw (held or freshly
pressed ⇒ set) and the no-keys neutral ``Input``.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lomax_modern.engine.entities import JUMP_HOLD_RELEASED, Input
from lomax_modern.input import (
    DEFAULT_KEYMAP,
    ORIGINAL_KEYMAP,
    SDLK_DOWN,
    SDLK_LEFT,
    SDLK_RCTRL,
    SDLK_RIGHT,
    SDLK_SPACE,
    SDLK_UP,
    SDLK_a,
    SDLK_d,
    SDLK_e,
    SDLK_s,
    SDLK_w,
    Keymap,
    controls_hint,
    keymap_for,
    scancode_key,
)
from tests.unit.test_contact import _state


def _default() -> Keymap:
    return Keymap.default()


# ---------------------------------------------------------------------------
# No keys
# ---------------------------------------------------------------------------


def test_no_keys_is_neutral() -> None:
    assert _default().update((), ()) == Input()


def test_unknown_keys_are_neutral() -> None:
    # A keycode bound to nothing drives no axis, whether held or pressed.
    assert _default().update({0xFF}, {0xFF}) == Input()


# ---------------------------------------------------------------------------
# Left / right level-triggering and exclusivity
# ---------------------------------------------------------------------------


def test_left_held() -> None:
    assert _default().update({SDLK_LEFT}, ()) == Input(left=True)


def test_right_held() -> None:
    assert _default().update({SDLK_RIGHT}, ()) == Input(right=True)


def test_wasd_left_right() -> None:
    assert _default().update({SDLK_a}, ()) == Input(left=True)
    assert _default().update({SDLK_d}, ()) == Input(right=True)


def test_both_arrows_held_is_neutral() -> None:
    assert _default().update({SDLK_LEFT, SDLK_RIGHT}, ()) == Input()


def test_both_wasd_held_is_neutral() -> None:
    assert _default().update({SDLK_a, SDLK_d}, ()) == Input()


def test_opposite_sides_mixed_inputs_are_neutral() -> None:
    # Arrow on one side, WASD on the other: both sides held ⇒ neutral.
    assert _default().update({SDLK_LEFT, SDLK_d}, ()) == Input()
    assert _default().update({SDLK_a, SDLK_RIGHT}, ()) == Input()


# ---------------------------------------------------------------------------
# Jump: held or pressed
# ---------------------------------------------------------------------------


def test_jump_fires_when_held_and_pressed() -> None:
    # The key is both held and freshly pressed this tick: jump is set.
    assert _default().update({SDLK_SPACE}, {SDLK_SPACE}) == Input(jump=True)


def test_jump_held_without_press_is_jump() -> None:
    # Level contract (original 0x464434): held from a previous tick is still jump.
    assert _default().update({SDLK_SPACE}, ()) == Input(jump=True)


def test_jump_pressed_but_not_held_is_jump() -> None:
    # Tapped within one poll: already back up, but it registers for this tick.
    assert _default().update((), {SDLK_SPACE}) == Input(jump=True)


def test_up_keys_are_level_triggered_and_do_not_jump() -> None:
    # Up / W climb a rope (FL17, §2.15.i); a press must not be a jump edge, or a
    # climb would release the rope.
    for key in (SDLK_UP, SDLK_w):
        assert _default().update({key}, {key}) == Input(up=True)
        assert _default().update({key}, ()) == Input(up=True)
        assert _default().update((), {key}) == Input()


def test_non_jump_key_press_keeps_held_jump() -> None:
    # Holding jump while pressing a movement key: jump stays held, key pressed is movement.
    assert _default().update({SDLK_SPACE, SDLK_a}, {SDLK_a}) == Input(left=True, jump=True)


# ---------------------------------------------------------------------------
# Combined axes
# ---------------------------------------------------------------------------


def test_left_and_jump_together() -> None:
    assert _default().update({SDLK_LEFT, SDLK_SPACE}, {SDLK_SPACE}) == Input(left=True, jump=True)


def test_right_held_with_jump_pressed() -> None:
    assert _default().update({SDLK_RIGHT, SDLK_SPACE}, {SDLK_SPACE}) == Input(right=True, jump=True)


# ---------------------------------------------------------------------------
# Keymap construction and immutability
# ---------------------------------------------------------------------------


def test_custom_bindings() -> None:
    keymap = Keymap(left={1}, right={2}, jump={3})
    assert keymap.update({1}, ()) == Input(left=True)
    assert keymap.update({2}, ()) == Input(right=True)
    assert keymap.update({3}, ()) == Input(jump=True)
    assert keymap.update((), {3}) == Input(jump=True)
    assert keymap.update((), {1, 2}) == Input()  # movement is held only


def test_bindings_are_coerced_to_frozenset() -> None:
    keymap = Keymap(left=[SDLK_LEFT], right=(SDLK_RIGHT,), jump={SDLK_SPACE})
    assert keymap.left == frozenset({SDLK_LEFT})
    assert keymap.right == frozenset({SDLK_RIGHT})
    assert keymap.jump == frozenset({SDLK_SPACE})
    # Frozen: reassigning a field raises.
    with pytest.raises(AttributeError):
        keymap.left = frozenset()  # type: ignore[misc]


def test_default_keymap_bindings() -> None:
    assert DEFAULT_KEYMAP.left == frozenset({SDLK_LEFT, SDLK_a, scancode_key(4)})
    assert DEFAULT_KEYMAP.right == frozenset({SDLK_RIGHT, SDLK_d, scancode_key(7)})
    assert DEFAULT_KEYMAP.jump == frozenset({SDLK_SPACE})
    assert DEFAULT_KEYMAP.up == frozenset({SDLK_UP, SDLK_w, scancode_key(26)})
    assert DEFAULT_KEYMAP == _default()


def test_update_accepts_any_iterable() -> None:
    # Lists, tuples, generators and sets all work for both arguments.
    keymap = _default()
    assert keymap.update([SDLK_LEFT], iter(())) == Input(left=True)
    assert keymap.update((SDLK_LEFT, SDLK_SPACE), (SDLK_SPACE,)) == Input(left=True, jump=True)


def test_default_keymap_returns_neutral_for_empty_every_time() -> None:
    keymap = _default()
    for _ in range(3):
        assert keymap.update(set(), set()) == Input()


# ---------------------------------------------------------------------------
# Throw (E), the original layout and the controls line (§2.28)
# ---------------------------------------------------------------------------


def test_e_throws_when_held_or_pressed() -> None:
    keymap = _default()
    assert keymap.update({SDLK_e}, {SDLK_e}) == Input(throw=True)
    assert keymap.update({SDLK_e}, ()) == Input(throw=True)  # still held next tick
    assert keymap.update((), {SDLK_e}) == Input(throw=True)  # tapped within the poll
    assert keymap.update((), ()) == Input()


def test_default_keeps_every_old_binding() -> None:
    keymap = _default()
    assert keymap.update({SDLK_DOWN}, ()) == Input(down=True)
    assert keymap.update({SDLK_s}, ()) == Input(spare=True)  # FL79: S is the spare key now
    assert keymap.update({SDLK_RCTRL}, ()) == Input(run=True)
    assert keymap.update({SDLK_SPACE}, ()) == Input(jump=True)
    assert keymap.update({SDLK_w}, ()) == Input(up=True)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (SDLK_w, Input(jump=True)),
        (SDLK_e, Input(throw=True)),
        (SDLK_RCTRL, Input(run=True)),
        (SDLK_LEFT, Input(left=True)),
        (SDLK_RIGHT, Input(right=True)),
        (SDLK_UP, Input(up=True)),
        (SDLK_DOWN, Input(down=True)),
        (SDLK_SPACE, Input()),
        (SDLK_a, Input()),
        (SDLK_d, Input()),
        (SDLK_s, Input(spare=True)),
    ],
)
def test_original_layout(key: int, expected: Input) -> None:
    assert Keymap.original().update({key}, {key}) == expected


def test_keymap_for() -> None:
    assert keymap_for("default") == Keymap.default()
    assert keymap_for("original") == Keymap.original() == ORIGINAL_KEYMAP
    with pytest.raises(ValueError):
        keymap_for("junk")


def test_controls_hint() -> None:
    assert controls_hint("default") == (
        "controls: arrows/AD move, Space jump (again in air = SPIN), E throw helmet, "
        "S drop spare helmet, Tab weapon wheel, Q use weapon, Right Ctrl run, Down duck, Up/W climb rope, "
        "F11 fullscreen, Esc quit"
    )
    assert controls_hint("original") == (
        "controls (original layout): arrows move, W jump (again in air = SPIN), "
        "E throw helmet, S drop spare helmet, Tab weapon wheel, Q use weapon, Right Ctrl run, Down duck, Up climb rope, "
        "F11 fullscreen, Esc quit"
    )
    with pytest.raises(ValueError):
        controls_hint("junk")


def test_every_input_field_is_reachable_from_the_default_keymap() -> None:
    for item in dataclasses.fields(Input):
        keys = getattr(DEFAULT_KEYMAP, item.name)
        assert keys, item.name
        for key in keys:
            assert DEFAULT_KEYMAP.update({key}, ()) == Input(**{item.name: True})


# ---------------------------------------------------------------------------
# The engine takes one action per press, however long the key is down
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("hold", [1, 10, 60])
def test_throw_starts_once_for_any_hold_length(tmp_path: Path, hold: int) -> None:
    state = _state(tmp_path)
    state.helmet = True
    started: list[int] = []
    spawned: list[int] = []
    for tick in range(70):
        before = state.projectile
        state.tick(Input(throw=tick < hold))
        if state.player.throw_started:
            started.append(tick)
        if before is None and state.projectile is not None:
            spawned.append(tick)
    assert started == [0]
    assert spawned == [11]


@pytest.mark.parametrize("held_after", [False, True])
def test_jump_pulse_launches_exactly_once(tmp_path: Path, held_after: bool) -> None:
    state = _state(tmp_path)
    assert state.player.jump_hold == JUMP_HOLD_RELEASED
    state.tick(_default().update((), {SDLK_SPACE}))
    assert state.player.vy < 0
    assert state.player.jump_hold > 0
    held = {SDLK_SPACE} if held_after else set()
    launches, landed = 1, False
    for _ in range(200):
        was_on_ground = state.player.on_ground
        state.tick(_default().update(held, ()))
        landed = landed or state.player.on_ground
        launches += was_on_ground and state.player.vy < 0
    assert landed
    assert launches == 1
