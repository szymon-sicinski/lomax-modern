"""``window-selftest`` (FIX-S): the game-data-free check of every SDL call ``play`` makes.

CI runs it from the built bundle under a real X11 server (``xvfb-run``); here it runs
from source under the dummy video driver.  Synthetic only.
"""

from __future__ import annotations

import pytest

from lomax_modern import cli, sdl_window

needs_sdl2 = pytest.mark.skipif(sdl_window._find_sdl2() is None, reason="SDL2 not installed")


@needs_sdl2
def test_selftest_runs_every_window_path_headless(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    steps = sdl_window.run_selftest()
    assert steps == [
        "nearest 320x240",
        "nearest widescreen 426x240",
        "sharp+scanlines 320x240",
        "sharp+scanlines widescreen 426x240",
        "resize",
        "fullscreen on",
        "fullscreen off",
    ]


@needs_sdl2
def test_cli_window_selftest_exits_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    assert cli.main(["window-selftest"]) == 0
    assert "window-selftest: ok" in capsys.readouterr().out


def test_cli_window_selftest_reports_missing_sdl2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sdl_window, "_find_sdl2", lambda: None)
    assert cli.main(["window-selftest"]) == 1
    assert "window-selftest" in capsys.readouterr().err
