"""CTL-C5: hot-plug of an SDL virtual joystick through the real ``Window.poll_input``.

Opt-in, because it loads the real SDL2 and SDL may open controllers plugged into this machine::

    LOMAX_VIRTUAL_PAD=1 SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \\
        python3 -m pytest tests/unit/test_hotplug_virtual.py -q -rs

Needs SDL2 2.0.14 or newer.  It proves SDL's own ADDED / REMOVED / button events reach the pad
ids; it says nothing about a real pad or receiver.  No game data.
"""

from __future__ import annotations

import ctypes
import os
import time

import pytest

from lomax_modern import sdl_window
from lomax_modern.pad import PAD_A, PAD_FLAG, PAD_RIGHT
from lomax_modern.sdl_window import Window

# SDL_JoystickType, SDL_GameControllerButton
TYPE_GAMECONTROLLER, BUTTON_A, BUTTON_DPAD_RIGHT = 1, 0, 14
AXES, BUTTONS = 6, 15

pytestmark = [
    pytest.mark.skipif(
        os.environ.get("LOMAX_VIRTUAL_PAD") != "1",
        reason="opt-in: set LOMAX_VIRTUAL_PAD=1 (virtual pad hot-plug is not proven without it)",
    ),
    pytest.mark.skipif(sdl_window._find_sdl2() is None, reason="SDL2 not installed"),
]


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    window = Window((320, 240), (320, 240))
    yield window
    window.close()


class Virtual:
    """The ``SDL_Joystick*Virtual*`` calls; only the test needs them."""

    def __init__(self, window) -> None:
        lib = window._sdl._lib
        if not hasattr(lib, "SDL_JoystickAttachVirtual"):
            pytest.skip("SDL older than 2.0.14: no virtual joystick (not proven)")
        self.lib = lib
        lib.SDL_JoystickAttachVirtual.argtypes = [ctypes.c_int] * 4
        lib.SDL_JoystickDetachVirtual.argtypes = [ctypes.c_int]
        lib.SDL_JoystickGetDeviceInstanceID.argtypes = [ctypes.c_int]
        lib.SDL_JoystickGetDeviceInstanceID.restype = ctypes.c_int32
        lib.SDL_JoystickFromInstanceID.argtypes = [ctypes.c_int32]
        lib.SDL_JoystickFromInstanceID.restype = ctypes.c_void_p
        lib.SDL_JoystickSetVirtualButton.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint8]

    def attach(self) -> int:
        """Attach a virtual pad; return its instance id."""
        index = self.lib.SDL_JoystickAttachVirtual(TYPE_GAMECONTROLLER, AXES, BUTTONS, 0)
        if index < 0:
            pytest.skip("SDL refused a virtual joystick (not proven)")
        return self.lib.SDL_JoystickGetDeviceInstanceID(index)

    def detach(self, instance: int) -> None:
        for index in range(self.lib.SDL_NumJoysticks()):
            if self.lib.SDL_JoystickGetDeviceInstanceID(index) == instance:
                assert self.lib.SDL_JoystickDetachVirtual(index) == 0
                return
        raise AssertionError(f"virtual joystick {instance} is not attached")

    def button(self, instance: int, button: int, down: bool) -> None:
        joystick = self.lib.SDL_JoystickFromInstanceID(instance)
        assert joystick, "the window did not open the virtual pad"
        assert self.lib.SDL_JoystickSetVirtualButton(joystick, button, int(down)) == 0


def poll_until(window, done):
    """Poll until ``done(held, pressed)``; collect every press on the way."""
    seen: set[int] = set()
    deadline = time.monotonic() + 2.0
    while True:
        held, pressed, _quit = window.poll_input()
        seen |= pressed
        if done(held):
            return held, seen
        assert time.monotonic() < deadline, f"held {set(held)}, pads {window.pads()}"
        time.sleep(0.005)


def _pad_ids(ids) -> set[int]:
    return {ident for ident in ids if ident & PAD_FLAG}


def test_virtual_pad_attach_remove_and_attach_again(window) -> None:
    virtual = Virtual(window)

    def opened(instance):
        return lambda _held: instance in [info.instance for info in window.pads()]

    first = virtual.attach()
    poll_until(window, opened(first))
    virtual.button(first, BUTTON_DPAD_RIGHT, True)
    virtual.button(first, BUTTON_A, True)
    held, pressed = poll_until(window, lambda held: {PAD_RIGHT, PAD_A} <= held)
    assert {PAD_RIGHT, PAD_A} <= pressed

    virtual.detach(first)  # pulled with right and jump held
    held, _pressed = poll_until(window, lambda _held: not opened(first)(_held))
    assert _pad_ids(held) == set()

    second = virtual.attach()  # no new window, no restart
    held, pressed = poll_until(window, opened(second))
    assert second != first and _pad_ids(held | pressed) == set()
    virtual.button(second, BUTTON_DPAD_RIGHT, True)
    held, _pressed = poll_until(window, lambda held: PAD_RIGHT in held)
    assert _pad_ids(held) == {PAD_RIGHT}
    virtual.button(second, BUTTON_DPAD_RIGHT, False)
    poll_until(window, lambda held: PAD_RIGHT not in held)
    virtual.detach(second)
    poll_until(window, lambda _held: not opened(second)(_held))
