"""MAP-09: ``play`` with no level option on a real installation (opt-in, game folder read-only).

A real SDL window (set ``SDL_VIDEODRIVER=dummy`` or run under Xvfb).  The save goes to a
temporary folder, never to the player's own.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.sdl_window import load_sdl2

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


@pytest.mark.parametrize("profile", [(), ("--authentic",), ("--widescreen",)])
def test_play_reaches_the_map_and_writes_nothing(
    tmp_path, monkeypatch, capsys, profile
) -> None:
    try:
        load_sdl2()
    except Exception as exc:  # noqa: BLE001 - no SDL2 on this machine
        pytest.skip(str(exc))
    save = tmp_path / "save.json"
    monkeypatch.setattr(cli, "default_save_path", lambda: save)
    code = cli.main(
        ["play", GAME_DIR or "", "--seconds", "3", "--no-sound", "--no-music", *profile]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert "map: open, sections 0..0 unlocked" in out
    assert "play: 180 frames" in out
    assert not save.exists()
