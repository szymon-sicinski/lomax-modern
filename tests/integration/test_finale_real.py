"""LV-30 against a real install (opt-in): level 5.1's ten placements, 120 ticks each, and the camera.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts counts, positions and integers
only (no game bytes, no digests).  The census of 5.1 lists nothing as missing (LV-31 built the Airship); the
``Lock`` holds the camera's y at its parameter; the ``ForceScrolling`` wakes in the band of
§2.62.c and the camera then moves 1 px per tick, past the plane's width (no clamp).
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


@pytest.fixture(scope="module")
def level():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == "5.1")
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD",
        playfield=int(row["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in row["backdrop_planes"].split()),
        variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
    )


def test_the_census_of_5_1_lists_nothing_as_missing(level) -> None:
    report = level.placement_report
    assert report is not None
    assert (report.total, report.hidden_count) == (10, 10)  # LV-31 built the Airship
    assert not report.missing


def test_the_placements_read_as_section_2_62_says(level) -> None:
    by_name = {e.name: e for e in level.gnmy}
    assert (by_name["Lock"].x, by_name["Lock"].y, by_name["Lock"].flags) == (
        69,
        86,
        0x4300,
    )
    assert by_name["Lock"].params[0] == 50
    assert (by_name["ForceScrolling"].x, by_name["ForceScrolling"].y) == (403, 113)
    assert (
        by_name["ForceScrolling"].flags == 0
        and by_name["ForceScrolling"].params[0] == 100
    )
    for name in ("Pinball", "EndSpikes", "Obstacle"):
        assert by_name[name].flags & 0x2000, name  # spawned only by a trigger: inert


RIGHT = Input(right=True)


def test_every_placement_of_5_1_ticks_120_times(level) -> None:
    """120 ticks walking right: no exception, the lock holds the camera's y, the scroll wakes."""
    state = new_game_state(level)
    assert state.entities.finale is not None and state.entities.finale.lock_y == 50
    for _ in range(120):
        state.tick(RIGHT)
        assert state.camera.cam_y == 50
    assert state.entities.finale.scrolling  # woke while cam.x was in the band [3, 42]


@pytest.mark.parametrize("view_w", [320, 480])
def test_the_forced_camera_positions_per_tick(level, view_w: int) -> None:
    """Numbers only: cam.x per tick; 1 px per tick once the ramp is done; never clamped."""
    state = new_game_state(level, view_w=view_w)
    fin = state.entities.finale
    xs: list[int] = []
    woke = None
    for n in range(1, 700):
        state.tick(RIGHT)
        xs.append(state.camera.cam_x)
        if woke is None and fin.scrolling:
            woke = n
        if state.death_timer:  # the crush at the wall (or any death) ends the walk
            break
    assert woke is not None and woke <= 120
    steady = [
        b - a for a, b in zip(xs[-30:], xs[-29:])
    ]  # the ramp (speed down to 1 px) is over
    assert steady and set(steady) == {1}, sorted(set(steady))
    assert max(xs) > 480  # far past the clamp a normal camera would stop at
