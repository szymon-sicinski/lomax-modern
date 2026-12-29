"""LV-14a against a real install (opt-in): every real ``Barrel`` of 2.0, 3.0, 3.1, 3.2 and 5.0.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts counts, positions and tick counts
only (no game bytes, no digests).  Each barrel is woken with the hero 60 px beside it and must hop
at once, explode 80 ticks later and be gone within the 120 ticks; a second run keeps the hero away
and checks that it keeps walking on a floor.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.barrel import EXPLODED, HOP, WALK
from lomax_modern.engine.hits import _spawn_placement, step_generators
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
#: (level, hero plane) -> barrels (§2.57.b); 44 in the playfield planes, 7 behind 2.0's bridges.
COUNTS = {("2.0", 0): 6, ("2.0", 1): 7, ("3.0", 6): 13, ("3.1", 7): 4, ("3.2", 8): 9, ("5.0", 9): 12}
#: Names each level still misses once ``Barrel`` is built.
MISSING = {
    "2.0": set(),  # LV-16 built Clock, ScrollMap and Zoom Colors
    "3.0": set(),
    "3.1": set(),
    "3.2": set(),  # LV-24 built the Bubble
    "5.0": set(),
}
#: The barrels a Generator creates, as (x, y) per level: 9 / 1 / 7 (§2.57.b).
GENERATED = {"2.0": 0, "3.0": 9, "3.1": 0, "3.2": 1, "5.0": 7}


@pytest.fixture(scope="module")
def levels():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = {r["level"]: r for r in csv.DictReader(handle)}
    return {
        level_id: load_level(
            Path(GAME_DIR or "") / "WORLDS" / f"{rows[level_id]['world']}.WLD",
            playfield=int(rows[level_id]["playfield_plane"]),
            backdrop_planes=tuple(int(p) for p in rows[level_id]["backdrop_planes"].split()),
            variant_key=variant_key(int(rows[level_id]["section"]), int(rows[level_id]["sublevel"])),
        )
        for level_id in MISSING
    }


def _awake(level, plane: int, i: int, dx: int):
    """Barrel ``i`` of ``plane`` created with the hero's feet ``dx`` px beside it."""
    state = new_game_state(level)
    if state.player.plane != plane:
        state.enter_plane(plane)
    b = state.entities.barrels[i]
    hold(state, b.place_x + dx, b.place_y)
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)
    _spawn_placement(state, b.gnmy_index)
    assert b.spawned
    return state, b


def hold(state, x: int, y: int) -> None:
    """Keep the hero on the spot and unhurt."""
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = x - p.width / 2, float(y - p.height), 0.0, 0.0, True
    state.hurt_timer = state.death_timer = 0


@pytest.mark.parametrize("level_id", sorted(MISSING))
def test_the_census_no_longer_lists_barrel(levels, level_id) -> None:
    level = levels[level_id]
    assert {e.name for e in level.placement_report.missing} == MISSING[level_id]
    barrels = new_game_state(level).entities.barrels
    assert sum(bool(b.flags & 0x2000) for b in barrels) == GENERATED[level_id]


def test_the_counts_of_every_plane(levels) -> None:
    for (level_id, plane), count in COUNTS.items():
        level = levels[level_id]
        view = level if plane == level.playfield else level.on_plane(plane)
        assert len(new_game_state(view).entities.barrels) == count


CASES = [
    pytest.param(level_id, plane, i, id=f"{level_id}-plane{plane}-#{i}")
    for (level_id, plane), count in COUNTS.items()
    for i in range(count)
]


@pytest.mark.parametrize(("level_id", "plane", "i"), CASES)
def test_120_ticks_beside_each_barrel_blow_it_up(levels, level_id, plane, i) -> None:
    state, b = _awake(levels[level_id], plane, i, 60)
    x, y = b.place_x + 60, b.place_y
    lit = blown = None
    for tick in range(122):
        hold(state, x, y)
        state.tick(Input())
        if lit is None and b.state == HOP:
            lit = tick
        if blown is None and b.state == EXPLODED:
            blown = tick
            assert b.pieces and b.debris
        if tick < 120:
            assert b.spawned
    assert lit == 0 and blown == 80
    assert not b.spawned and b.detached  # EINS lasts 41 updates


@pytest.mark.parametrize(("level_id", "plane", "i"), CASES)
def test_120_ticks_with_the_hero_away_keep_it_walking_on_a_floor(levels, level_id, plane, i) -> None:
    state, b = _awake(levels[level_id], plane, i, 100)
    x, y = b.place_x + 100, b.place_y - 70  # outside the trigger's height band on a flat floor
    for _ in range(120):
        hold(state, x, y)
        state.tick(Input())
        if b.state != WALK:  # it walked up or down a slope into the band
            return
        floor = state.level.floor_probe(b.x, b.y, 4)
        assert b.spawned and floor is not None and floor[0] == b.y
        assert abs(b.vx16) == 0x8000 + ((b.place_x & 7) << 11)


def test_the_real_generators_create_their_barrels(levels) -> None:
    """Standing in each Generator's column creates its whole chain."""
    created = 0
    for level_id in ("3.0", "3.2", "5.0"):
        level = levels[level_id]
        names = {i: e.name for i, e in enumerate(level.gnmy)}
        for g in new_game_state(level).entities.generators:
            if names.get(g.target) != "Barrel":
                continue
            state = new_game_state(level)
            hold(state, g.x, g.y)
            step_generators(state)
            created += sum(b.spawned for b in state.entities.barrels)
    assert created == sum(GENERATED.values())
