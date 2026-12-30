"""E2E-1: replay every committed playthrough on a real install (opt-in; not GitHub CI)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, run_slice
from lomax_modern.engine import recording as rec

pytestmark = pytest.mark.realgame

FOLDER = Path(__file__).resolve().parents[1] / "data" / "tapes" / "playthroughs"
TAPES = sorted(FOLDER.glob("*.json"))


def _game() -> str:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR not set")
    return game


@pytest.mark.parametrize("path", TAPES, ids=[p.name for p in TAPES])
def test_a_committed_playthrough_still_completes_its_level(path: Path) -> None:
    data = rec.parse_recording(path.read_text(encoding="utf-8"))
    assert data["outcome"] == "completed", "a playthrough must complete its level"
    result = rec.replay(data, rec.load_recording_level(_game(), data))
    assert result.passed, f"tick {result.failed_tick}: {result.reason}"


@pytest.mark.parametrize(
    ("world", "playfield", "view_w"),
    [("MEDIEVAL", 0, 320), ("MEDIEVAL", 0, 426), ("VILLAGE", 0, 320)],
)
def test_real_level_record_then_replay(tmp_path: Path, world: str, playfield: int, view_w: int):
    """With or without committed files: record real play on a real level and replay it."""
    game = _game()
    recorder = rec.Recorder(tmp_path, view_w=view_w)

    def script(tick: int, _state) -> Input:
        return Input(right=tick % 200 < 150, left=tick % 200 >= 170, jump=tick % 45 < 16)

    run_slice(
        game, worlds=(world,), playfield=playfield, max_ticks=1500, script=script, entry=True,
        skip_entry=True, view_w=view_w, recorder=recorder, on_frame=lambda *_: None,
    )  # fmt: skip
    (saved,) = recorder.saved
    data = rec.parse_recording(saved.read_text(encoding="utf-8"))
    result = rec.replay(data, rec.load_recording_level(game, data))
    assert result.passed, f"tick {result.failed_tick}: {result.reason}"
