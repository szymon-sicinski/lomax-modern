"""LV-13b against a real install (opt-in): every real ``Bridge`` of VILLAGE 2.0, 2.1 and 4.0.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts plane numbers, positions and
tick counts only (no game bytes, no digests).  For each placement the hero is put on the bridge,
presses Up, is carried to plane P + 1 for 120 ticks of the 125, finishes the crossing, and comes
back with Down.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.bridge import CROSSING_TICKS, bridge_nodes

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
#: level -> Bridge placements per hero plane (§2.57.b: 10 + 1 + 12 = 23; 2.1 has nine objects).
COUNTS = {
    "2.0": {0: 10},
    "2.1": {2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1, 8: 2, 9: 1},
    "4.0": {11: 12},
}
UP, DOWN = Input(up=True), Input(down=True)


def _load(level_id: str):
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == level_id)
    world = Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD"
    return load_level(
        world,
        playfield=int(row["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in row["backdrop_planes"].split()),
        variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
    )


def _cases():
    for level_id, planes in COUNTS.items():
        for plane, n in planes.items():
            for i in range(n):
                yield pytest.param(
                    level_id, plane, i, id=f"{level_id}-plane{plane}-#{i}"
                )


def _put(state, bridge):
    p = state.player
    p.x = bridge.x - p.width / 2
    p.y = bridge.y - p.height
    p.vx = p.vy = 0.0
    p.on_ground = True


def _bridge(state, plane, i):
    objs = (
        state.entities.bridges
        if state.player.plane == plane
        else state.dormant[plane].entities.bridges
    )
    return objs[i]


def test_bridge_counts_match_the_census() -> None:
    for level_id, planes in COUNTS.items():
        level = _load(level_id)
        for plane, n in planes.items():
            names = [e.name for e in level.on_plane(plane).gnmy]
            assert sum((x or "").startswith("Bridge") for x in names) == n
        assert sum(planes.values()) == {"2.0": 10, "2.1": 9, "4.0": 12}[level_id]


@pytest.mark.parametrize(("level_id", "plane", "i"), list(_cases()))
def test_each_real_bridge_carries_the_hero_across_and_back(level_id, plane, i) -> None:
    state = new_game_state(_load(level_id))
    if state.player.plane != plane:
        state.enter_plane(plane)
    bridge = _bridge(state, plane, i)
    _put(state, bridge)
    x, y = state.player.x, state.player.y
    state.tick(UP)
    assert state.crossing is not None and state.player.plane == plane + 1
    assert (state.player.x, state.player.y) == (x, y)
    for _ in range(119):  # 120 ticks in all: still crossing, frozen, invulnerable
        state.tick(Input())
    assert state.crossing is not None and (state.player.x, state.player.y) == (x, y)
    for _ in range(CROSSING_TICKS - 120):
        state.tick(Input())
    assert state.crossing is None and state.player.plane == plane + 1
    # an enemy may stand at the arrival point (4.0 #7 dies on the last tick): not the bridge's business
    state.death_timer = state.hurt_timer = 0
    state.player.hurt_clip = ""
    for boul in state.entities.boulders:  # 2.0 plane 0 #1 arrives in a Boulders lane (LV-14b)
        boul.showers.clear()
    # back: the hero stands where the bridge is (plane P's object, found through the dormant set)
    _put(state, bridge)
    state.tick(DOWN)
    assert state.crossing is not None and state.player.plane == plane
    for _ in range(CROSSING_TICKS - 1):
        state.tick(Input())
    assert state.crossing is None and state.player.plane == plane


def test_a_walk_through_2_0_does_not_start_a_crossing_by_itself() -> None:
    state = new_game_state(_load("2.0"))
    for _ in range(600):
        state.tick(Input(right=True))
    assert state.crossing is None and state.player.plane == 0


@pytest.mark.parametrize(
    ("w", "buckets"), [(0, {143, 129, 114}), (-230, {177, 163, 149}), (-335, {193, 179, 164})]
)
def test_the_footbridges_buckets_are_the_originals(w, buckets) -> None:
    """The three lists of the EXE through ``engine.quad``: the buckets the original's own code
    queued them in at the first bridge of 2.0 (§2.69.d)."""
    level = _load("2.0")
    bridge = new_game_state(level).entities.bridges[0]
    cam = (bridge.x - 160, bridge.y - 156)
    nodes = bridge_nodes(bridge, level.bridge_art, 0, cam, w, level.wheel_sine, 320)
    assert len(nodes) == 24 and {n.bucket for n in nodes} == buckets
