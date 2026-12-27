"""The skip guard of the realgame tests that open a window: skip for the machine, not for a bug."""

from __future__ import annotations

import pytest

from lomax_modern.sdl_window import SDL2Error, SDL2MissingError
from tests.fixtures.video import require_video_device


class FakeSDL:
    def __init__(self, error: str | None = None) -> None:
        self.error = error
        self.calls: list[str] = []

    def init_video(self) -> None:
        self.calls.append("init")
        if self.error:
            raise SDL2Error(self.error)

    def quit(self) -> None:
        self.calls.append("quit")


def outcome(load) -> str:
    """``ran``, ``skip: <reason>`` or ``error: <text>`` (a skip must not leak into this test)."""
    try:
        require_video_device(load)
    except pytest.skip.Exception as exc:
        return f"skip: {exc.msg}"
    except SDL2Error as exc:
        return f"error: {exc}"
    return "ran"


def test_a_working_video_device_runs_the_test_and_shuts_sdl_down_again() -> None:
    sdl = FakeSDL()
    assert outcome(lambda: sdl) == "ran"
    assert sdl.calls == ["init", "quit"]


def test_no_video_device_skips_and_says_how_to_run_it() -> None:
    result = outcome(lambda: FakeSDL("SDL_Init: No available video device"))
    assert result.startswith("skip: no video device")
    assert "No available video device" in result
    assert "Xvfb" in result and "SDL_VIDEODRIVER=dummy" in result


def test_a_missing_sdl2_library_skips() -> None:
    def load():
        raise SDL2MissingError("SDL2 is not installed")

    assert outcome(load) == "skip: SDL2 is not installed"


def test_any_other_start_up_failure_is_not_hidden() -> None:
    result = outcome(lambda: FakeSDL("SDL_Init: something else broke"))
    assert result == "error: SDL_Init: something else broke"
