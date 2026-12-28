"""The backdrop is on every frame of every ``Bridge`` crossing of 2.0, 2.1 and 4.0 (opt-in).

Set ``LOMAX_GAME_DIR`` to run (about a quarter of an hour); the install is only read and no frame is
stored.  Each level is one :func:`run_slice` at 426 px and one sprite scale: Up and Down over each
bridge.  The sky is looked at wherever nothing stands before it.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.run import run_slice
from tests.fixtures.bridge_sweep import FRAMES, BackdropSweep

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

CENSUS = (
    Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"
)
BRIDGES = {"2.0": 10, "2.1": 9, "4.0": 12}
VIEW_W = 426
MIN_OPEN = 30_000  # of 102,240 px: the sky a frame must leave open, or the check says nothing


def _arguments(level_id: str) -> dict:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == level_id)
    return {
        "world_path": Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD",
        "playfield": int(row["playfield_plane"]),
        "backdrop_planes": tuple(int(p) for p in row["backdrop_planes"].split()),
        "variant_key": variant_key(int(row["section"]), int(row["sublevel"])),
    }


@pytest.mark.parametrize("scale", [1, 2, 4])
@pytest.mark.parametrize("level_id", list(BRIDGES))
def test_the_backdrop_is_on_every_frame_of_every_crossing(level_id: str, scale: int) -> None:
    sweep = BackdropSweep(scale)
    crossings = 2 * BRIDGES[level_id]
    run_slice(
        GAME_DIR or "", **_arguments(level_id), max_ticks=crossings * FRAMES,
        script=sweep.script, on_frame=sweep.on_frame, view_w=VIEW_W, sprite_scale=scale,
    )  # fmt: skip
    assert sweep.faults == []
    assert [len(shares) for shares in sweep.coverage.values()] == [FRAMES] * crossings
    assert min(sweep.open.values()) >= MIN_OPEN
    bare = sweep.bare(0.99)
    assert not bare, f"{level_id} x{scale}:\n" + "\n".join(bare)


def test_5_1_has_no_bridge() -> None:
    args = _arguments("5.1")
    level = load_level(args.pop("world_path"), **args)
    assert level.hero_planes == (level.playfield,) and level.zoom_planes == ()
