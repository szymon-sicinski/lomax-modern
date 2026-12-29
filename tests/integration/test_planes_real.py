"""LV-13a against a real install (opt-in): the hero planes of VILLAGE 2.0, 2.1 and 4.0.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts plane numbers and counts only
(no game bytes, no digests).  The plane → level mapping is the section table, as committed in
``docs/research/data/first-world-census.csv``.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

CENSUS = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "research"
    / "data"
    / "first-world-census.csv"
)

#: level -> (hero planes, active planes, placements per hero plane, Bridges per hero plane)
EXPECTED = {
    "2.0": ((0, 1), (0, 1, 13, 14), (32, 10), (10, 0)),
    "2.1": (
        tuple(range(2, 11)),
        (*range(2, 11), 13, 14),
        (10, 6, 7, 5, 8, 5, 4, 7, 4),
        (1, 1, 1, 1, 1, 1, 2, 1, 0),
    ),
    "4.0": ((11, 12), (11, 12, 13, 14), (74, 40), (12, 0)),
}


def _load(level_id: str):
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == level_id)
    world = Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD"
    backdrop = tuple(int(p) for p in row["backdrop_planes"].split())
    return load_level(
        world,
        playfield=int(row["playfield_plane"]),
        backdrop_planes=backdrop,
        variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
    )


@pytest.mark.parametrize("level_id", list(EXPECTED))
def test_hero_and_active_planes(level_id: str) -> None:
    heroes, active, placements, bridges = EXPECTED[level_id]
    level = _load(level_id)
    assert level.hero_planes == heroes
    assert level.active_planes == active
    assert tuple(len(level.on_plane(p).gnmy) for p in heroes) == placements
    assert tuple(report.total for report in level.census().values()) == placements
    assert (
        tuple(
            sum((e.name or "").startswith("Bridge") for e in level.on_plane(p).gnmy)
            for p in heroes
        )
        == bridges
    )


@pytest.mark.parametrize("level_id", list(EXPECTED))
def test_every_plane_can_be_entered_and_ticked(level_id: str) -> None:
    level = _load(level_id)
    state = new_game_state(level)
    for plane in level.hero_planes:
        state.enter_plane(plane)
        assert state.level.playfield == plane
        for _ in range(60):
            state.tick(Input())
        cam = state.camera
        assert 0 <= cam.cam_x <= max(0, state.level.width_px - state.view_w)
        assert 0 <= cam.cam_y <= max(0, state.level.height_px - 240)


@pytest.mark.parametrize("level_id", ["0.0", "0.1", "0.2", "1.0", "1.1", "1.2"])
def test_medieval_levels_have_one_hero_plane(level_id: str) -> None:
    try:
        level = _load(level_id)
    except StopIteration:
        pytest.skip(f"{level_id} is not in the census")
    assert len(level.hero_planes) == 1 and level.planes == {}
