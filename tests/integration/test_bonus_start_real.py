"""BON-B6: ``play --bonus N`` and the picker's bonus rows on a real installation (opt-in).

A real SDL window (set ``SDL_VIDEODRIVER=dummy`` or run under Xvfb); the game folder is read only.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.launcher import core
from lomax_modern.sdl_window import load_sdl2

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


@pytest.mark.parametrize("number", [1, 2, 3, 4, 5])
def test_play_bonus_runs_and_never_asks_for_the_save(monkeypatch, capsys, number) -> None:
    try:
        load_sdl2()
    except Exception as exc:  # noqa: BLE001 - no SDL2 on this machine
        pytest.skip(str(exc))

    def refuse(*args, **kwargs):
        raise AssertionError("a bonus debug start touched the save")

    monkeypatch.setattr(cli, "default_save_path", refuse)
    seconds = "5" if number == 1 else "1"
    code = cli.main(
        ["play", GAME_DIR or "", "--bonus", str(number), "--seconds", seconds]
        + ["--no-sound", "--no-music"]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert f"level: section 21 sub-level {number - 1} = " in out
    assert f"play: {int(seconds) * 60} frames" in out


def test_the_picker_offers_the_five_bonus_levels() -> None:
    rows = core.read_start_levels(GAME_DIR)
    bonus = [(r.label, r.section, r.sublevel) for r in rows if r.label.startswith("Bonus level")]
    assert bonus == [(f"Bonus level {n}", 21, n - 1) for n in range(1, 6)]
