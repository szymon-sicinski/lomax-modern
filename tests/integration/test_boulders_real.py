"""LV-14b against a real install (opt-in): every real ``Boulders`` of 2.0 (plane 0 and plane 1).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts counts, positions and tick counts
only (no game bytes, no digests).  Each object is woken with the hero where its camera can see the
rocks come (side 0 makes none once the camera's right edge is past ``x + 100``), and runs 120
ticks: the sign shows, a shower is made every ``p1`` ticks and its rocks roll the way the flag says.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import boulders as bd
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.boulders import init_boulders
from lomax_modern.engine.state import CameraRig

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
#: (hero plane) -> ``(x, y, flags, p0, p1)`` per placement (§2.57.b: 2 + 2).
PLACEMENTS = {
    0: [(2895, 183, 0x101, 200, 40), (4019, 110, 0x0, 150, 40)],
    1: [(1443, 205, 0x1, 200, 40), (4240, 122, 0x1, 200, 50)],
}


@pytest.fixture(scope="module")
def level():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == "2.0")
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD",
        playfield=int(row["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in row["backdrop_planes"].split()),
        variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
    )


def _state(level, plane: int):
    state = new_game_state(level)
    if state.player.plane != plane:
        state.enter_plane(plane)
    return state


def hold(state, x: int, y: int) -> None:
    """Keep the hero on the spot and unhurt."""
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = x - p.width / 2, float(y - p.height), 0.0, 0.0, True
    state.hurt_timer = state.death_timer = 0


CASES = [
    pytest.param(plane, i, id=f"plane{plane}-#{i}")
    for plane, rows in PLACEMENTS.items()
    for i in range(len(rows))
]


def test_the_census_no_longer_lists_boulders(level) -> None:
    assert {e.name for e in level.placement_report.missing} == {"Clock", "ScrollMap", "Zoom Colors"}


def test_the_real_placements_are_read_as_documented(level) -> None:
    for plane, rows in PLACEMENTS.items():
        view = level if plane == level.playfield else level.on_plane(plane)
        got = [
            (b.place_x, b.place_y, b.flags, b.speed16 // 655, b.period)
            for b in new_game_state(view).entities.boulders
        ]
        assert sorted(got) == sorted(rows)


@pytest.mark.parametrize(("plane", "i"), CASES)
def test_120_ticks_beside_each_boulders_make_showers(level, plane, i, monkeypatch) -> None:
    state = _state(level, plane)
    b = sorted(state.entities.boulders, key=lambda o: (o.place_x, o.place_y))[i]
    # side 0 needs the camera's right edge short of x + 100: the hero stands 150 px to its left
    hero_x = b.place_x if b.side else b.place_x - 150
    hero_y = b.place_y + 100
    hold(state, hero_x, hero_y)
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)
    init_boulders(b)
    made: list[int] = []
    real = bd.make_shower

    def counted(st, obj):
        made.append(st.tick_count)
        return real(st, obj)

    monkeypatch.setattr(bd, "make_shower", counted)
    start = state.tick_count
    for _ in range(120):
        hold(state, hero_x, hero_y)
        state.tick(Input())
        assert b.spawned and b.armed
    assert b.sign_timer == 0 and not b.sign_visible
    assert [t - start for t in made] == [b.period * k - 1 for k in range(1, 120 // b.period + 1)]
    for shower in b.showers:
        assert all((r.vx16 > 0) == bool(b.side) for r in shower)
