"""MAP-09: ``play`` with no level option on a real installation (opt-in, game folder read-only).

A real SDL window (set ``SDL_VIDEODRIVER=dummy`` or run under Xvfb; skipped without a video
device).  The save goes to a temporary folder, never to the player's own.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import cli
from tests.fixtures.video import require_video_device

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
    require_video_device()
    save = tmp_path / "save.json"
    monkeypatch.setattr(cli, "default_save_path", lambda: save)
    code = cli.main(
        ["play", GAME_DIR or "", "--no-title", "--seconds", "3", "--no-sound", "--no-music", *profile]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert "map: open, sections 0..0 unlocked" in out
    assert "play: 180 frames" in out
    assert not save.exists()


@pytest.mark.parametrize("profile", [(), ("--authentic",), ("--widescreen",)])
def test_play_opens_the_title_and_a_key_then_enter_reach_the_map(
    tmp_path, monkeypatch, capsys, profile
) -> None:
    """TTL-T4: no save, so the first entry is New game and nothing is asked or written."""
    require_video_device()
    save = tmp_path / "save.json"
    monkeypatch.setattr(cli, "default_save_path", lambda: save)
    presses = {40: ord("a"), 42: 0x0D}  # open the menu, take the entry

    class Window(cli.Window):
        polls = 0

        def poll_input(self):
            held, pressed, quit_ = super().poll_input()
            self.polls += 1
            key = presses.get(self.polls)
            return held, pressed | ({key} if key else frozenset()), quit_

    monkeypatch.setattr(cli, "Window", Window)
    code = cli.main(
        ["play", GAME_DIR or "", "--seconds", "4", "--no-sound", "--no-music", *profile]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert out.index("title: open") < out.index("map: open, sections 0..0 unlocked")
    assert "play: 240 frames" in out
    assert not save.exists()
