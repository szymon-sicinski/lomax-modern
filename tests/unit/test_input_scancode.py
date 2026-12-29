"""Letter keys bind by scancode as well as keysym.  Synthetic events only."""

from __future__ import annotations

import ctypes
import ctypes.util
import struct

import pytest

from lomax_modern.input import (
    SDL_SCANCODE_A,
    SDL_SCANCODE_D,
    SDL_SCANCODE_E,
    SDL_SCANCODE_Q,
    SDL_SCANCODE_S,
    SDL_SCANCODE_W,
    keymap_for,
    scancode_key,
)
from lomax_modern.sdl_window import (
    SDL_KEYDOWN,
    SDL_KEYUP,
    Window,
    _decode_key_scancode,
)


@pytest.mark.parametrize(
    ("layout", "scancode", "axis"),
    [
        ("default", SDL_SCANCODE_A, "left"),
        ("default", SDL_SCANCODE_D, "right"),
        ("default", SDL_SCANCODE_S, "spare"),
        ("original", SDL_SCANCODE_S, "spare"),
        ("default", SDL_SCANCODE_W, "up"),
        ("default", SDL_SCANCODE_E, "throw"),
        ("original", SDL_SCANCODE_W, "jump"),
        ("original", SDL_SCANCODE_E, "throw"),
    ],
)
def test_scancode_binds(layout: str, scancode: int, axis: str) -> None:
    inp = keymap_for(layout).update({scancode_key(scancode)}, set())
    assert getattr(inp, axis) is True


# The original layout binds no A/D, by keysym or by position (S is the spare key, FL79).
@pytest.mark.parametrize("scancode", [SDL_SCANCODE_A, SDL_SCANCODE_D])
def test_original_layout_leaves_wasd_letters_unbound(scancode: int) -> None:
    inp = keymap_for("original").update({scancode_key(scancode)}, set())
    assert inp == keymap_for("original").update(set(), set())


@pytest.mark.parametrize("layout", ["default", "original"])
def test_keysym_still_throws_and_unrelated_scancode_does_not(layout: str) -> None:
    keymap = keymap_for(layout)
    assert keymap.update({0x65}, {0x65}).throw is True
    assert keymap.update({scancode_key(SDL_SCANCODE_Q)}, set()).throw is False
    assert keymap.update({SDL_SCANCODE_E}, set()).throw is False  # bare number


def _key_event(event_type: int, sym: int, scancode: int, repeat: int = 0) -> bytes:
    head = struct.pack("<IIIBBxxii", event_type, 0, 0, 1, repeat, scancode, sym)
    return head.ljust(56, b"\0")


def test_decode_key_scancode() -> None:
    assert _decode_key_scancode(_key_event(SDL_KEYDOWN, 0x7A, 8)) == 8


class _FakeSDL:
    def __init__(self) -> None:
        self.queue: list[bytes] = []

    def poll_event(self, event_ref) -> int:
        if not self.queue:
            return 0
        raw = self.queue.pop(0)
        ctypes.memmove(event_ref, raw, len(raw))
        return 1


def _fake_window() -> Window:
    window = Window.__new__(Window)
    window._sdl = _FakeSDL()
    window._event_buf = ctypes.create_string_buffer(56)
    window._held = set()
    return window


@pytest.mark.parametrize("sym", [0x7A, 0x1000])
def test_poll_input_throws_on_scancode_with_unexpected_sym(sym: int) -> None:
    window = _fake_window()
    keymap = keymap_for("default")

    window._sdl.queue = [_key_event(SDL_KEYDOWN, sym, SDL_SCANCODE_E)]
    held, pressed, quit_ = window.poll_input()
    assert not quit_
    assert scancode_key(SDL_SCANCODE_E) in held
    assert keymap.update(held, pressed).throw is True
    assert window.last_key_events == [(SDL_KEYDOWN, sym, SDL_SCANCODE_E, 0)]

    window._sdl.queue = [_key_event(SDL_KEYUP, sym, SDL_SCANCODE_E)]
    held, pressed, _ = window.poll_input()
    assert held == frozenset()
    assert keymap.update(held, pressed).throw is False

    window.poll_input()
    assert window.last_key_events == []


@pytest.mark.parametrize(
    ("sym", "scancode", "axis"),
    [(0x65, SDL_SCANCODE_E, "throw"), (0x20, 44, "jump")],
)
def test_tap_within_one_poll_lasts_one_tick(sym: int, scancode: int, axis: str) -> None:
    window = _fake_window()
    keymap = keymap_for("default")

    window._sdl.queue = [
        _key_event(SDL_KEYDOWN, sym, scancode),
        _key_event(SDL_KEYUP, sym, scancode),
    ]
    held, pressed, _ = window.poll_input()
    assert held == frozenset()
    assert getattr(keymap.update(held, pressed), axis) is True

    held, pressed, _ = window.poll_input()
    assert getattr(keymap.update(held, pressed), axis) is False


def test_key_repeat_is_not_a_press() -> None:
    window = _fake_window()
    window._sdl.queue = [_key_event(SDL_KEYDOWN, 0x65, SDL_SCANCODE_E)]
    window.poll_input()

    window._sdl.queue = [_key_event(SDL_KEYDOWN, 0x65, SDL_SCANCODE_E, repeat=1)]
    held, pressed, _ = window.poll_input()
    assert pressed == frozenset()
    assert keymap_for("default").update(held, pressed).throw is True  # still held


@pytest.mark.skipif(
    ctypes.util.find_library("SDL2") is None, reason="SDL2 not installed"
)
def test_poll_input_reads_a_pushed_event_from_real_sdl2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    window = Window((320, 240), (320, 240))
    try:
        window.poll_input()  # drain the window's own start-up events
        push = window._sdl._lib.SDL_PushEvent
        push.argtypes = [ctypes.c_void_p]
        push.restype = ctypes.c_int
        raw = _key_event(SDL_KEYDOWN, 0x65, SDL_SCANCODE_E)
        if push(ctypes.create_string_buffer(raw, 56)) != 1:
            pytest.skip("the dummy driver rejects SDL_PushEvent")
        held = window.poll_input()[0]
        assert {0x65, scancode_key(SDL_SCANCODE_E)} <= held
        assert (SDL_KEYDOWN, 0x65, SDL_SCANCODE_E, 0) in window.last_key_events
        assert window.key_name(0x65) == "E"
    finally:
        window.close()
