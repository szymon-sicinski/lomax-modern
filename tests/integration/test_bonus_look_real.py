"""BON-B3c against the user's install: the five ``BONUS`` planes (docs/file-formats.md §2.68.b, c;
opt-in, ``LOMAX_GAME_DIR``).

Read-only on the install; only counts, positions and the document's integers are asserted.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")
CENSUS = Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"
#: §2.68.b: ``Flash`` placements per playfield plane (21.0-21.4).
FLASHES = (44, 62, 42, 0, 1)

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def _level(plane: int):
    return load_level(Path(GAME_DIR or "") / "WORLDS" / "BONUS.WLD", playfield=plane)


@pytest.mark.parametrize("plane", range(5))
def test_plane_builds_flash_and_no_geld_object(plane: int) -> None:
    level = _level(plane)
    state = new_game_state(level)
    assert len(state.entities.flashes) == FLASHES[plane]
    assert set(level.landing_coin_art) == {"EINS", "ZWEI"}
    assert all(len(c.poses) == 6 and c.rate == 60 for c in level.landing_coin_art.values())
    assert not [s for s in level.placed_sprites if s.entry.name in ("Flash", "Geld")]
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        head = next(r for r in csv.DictReader(handle) if r["level"] == f"21.{plane}")
    report = level.placement_report
    assert (report.total, report.drawn, report.hidden_count, len(report.missing)) == tuple(
        int(head[k]) for k in ("placements", "drawn", "hidden_by_design", "missing")
    )


def test_the_clips_of_the_two_flash_records() -> None:
    clips = {(len(c.poses), c.rate) for p in (0, 1, 2) for c in _level(p).flash_art.values()}
    assert clips == {(7, 95), (6, 88)}


@pytest.mark.parametrize("plane", range(5))
def test_the_first_landing_throws_three_coins(plane: int) -> None:
    state = new_game_state(_level(plane), entry=True)
    for _ in range(600):
        state.tick(Input())
        if state.landing_coins.coins:
            break
    assert len(state.landing_coins.coins) == 3
    assert state.coins == 0
