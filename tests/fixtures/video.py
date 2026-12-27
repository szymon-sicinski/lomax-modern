"""Skip guard for the realgame tests that open a real SDL window."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from lomax_modern.sdl_window import SDL2Error, SDL2MissingError, load_sdl2

#: SDL's own text when there is no display at all (no X11/Wayland, no driver forced).
_NO_DEVICE = "No available video device"


def require_video_device(load: Callable = load_sdl2) -> None:
    """Skip the calling test when this machine cannot open any SDL window.

    Only a missing SDL2 library and a missing video device skip; every other start-up
    error is raised, so a defect in the program is never turned into a skip.
    """
    try:
        sdl = load()
    except SDL2MissingError as exc:
        pytest.skip(str(exc))
    try:
        sdl.init_video()
    except SDL2Error as exc:
        if _NO_DEVICE not in str(exc):
            raise
        pytest.skip(
            f"no video device, so no SDL window can open ({exc}); "
            "run under Xvfb or set SDL_VIDEODRIVER=dummy"
        )
    sdl.quit()
