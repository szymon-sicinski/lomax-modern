"""CTL-C4: ``play --rumble medium`` on a real installation (opt-in, game folder read-only).

Headless, so no controller: this shows that the wiring runs on real levels, not that anything
vibrates.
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


@pytest.mark.parametrize(
    "options", [("--no-title",), ("--section", "0", "--skip-entry")], ids=["map", "level"]
)
def test_play_with_rumble_runs_headless(tmp_path, monkeypatch, capsys, options) -> None:
    require_video_device()
    monkeypatch.setattr(cli, "default_save_path", lambda: tmp_path / "save.json")
    code = cli.main(
        ["play", GAME_DIR or "", "--rumble", "medium", "--seconds", "5", "--no-sound",
         "--no-music", *options]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.out + captured.err
    assert "play: 300 frames" in captured.out
