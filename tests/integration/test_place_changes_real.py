"""Every object that moves the hero between places, in every modelled level, played by input (opt-in).

Set ``LOMAX_GAME_DIR`` to run; the install is only read.  One test per level: it lists **all** faults
of the level's ``Bridge``, ``Exit`` and ``Finish`` objects.  Counts and positions only: no frame is
stored.  2.1 is also played as the chain it is (nine bridges in a row, then the lift).

What it does not prove: that the hero can walk from one object to the next (he is put near each
one), and the moving hazards are taken out.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.sequence import MODELLED_LIMIT
from tests.fixtures.crossings import (
    approach,
    cross_bridge,
    drawn_pixels,
    quiet,
    take_exit,
    take_lift,
)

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
#: Visible pixels the 3-D footbridge must own.  From the near side the hero, the posts and the
#: ground cover most of its 2138 px (§2.69), from the far side it stands free.
MIN_NEAR, MIN_FAR = 150, 600


def _rows() -> dict[str, dict]:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = {row["level"]: row for row in csv.DictReader(handle)}
    return {
        level: row
        for level, row in rows.items()
        if (int(row["section"]), int(row["sublevel"])) <= MODELLED_LIMIT
    }


ROWS = _rows()
#: The objects per level, so that an object that is not found is a fault too.
BRIDGES = {"2.0": 10, "2.1": 9, "4.0": 12}


def _state(level_id: str):
    row = ROWS[level_id]
    state = new_game_state(
        load_level(
            Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD",
            playfield=int(row["playfield_plane"]),
            backdrop_planes=tuple(int(p) for p in row["backdrop_planes"].split()),
            variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
        )
    )
    quiet(state)
    return state


@pytest.mark.parametrize("level_id", list(ROWS))
def test_every_place_change_of_the_level_works_by_input(level_id: str) -> None:
    probe = _state(level_id)
    faults: list[str] = []
    done = {"Bridge": 0, "Exit": 0, "Finish": 0}
    for plane in probe.level.hero_planes:
        entities = probe.plane_state(plane).entities
        for i in range(len(entities.bridges)):
            state = _state(level_id)
            bridge = state.plane_state(plane).entities.bridges[i]
            faults += cross_bridge(state, plane, bridge, min_near=MIN_NEAR, min_far=MIN_FAR)
            done["Bridge"] += 1
        for _ in entities.exits[:1]:  # the trigger is the level's right edge, not the object
            state = _state(level_id)
            if state.player.plane != plane:
                state.enter_plane(plane)
            faults += take_exit(state)
            done["Exit"] += 1
        for i in range(len(entities.finishes)):
            faults += take_lift(_state(level_id), plane, i)
            done["Finish"] += 1
    print(f"{level_id}: {done}, {len(faults)} faults")
    assert not faults, f"{level_id}:\n" + "\n".join(faults)
    assert done["Bridge"] == BRIDGES.get(level_id, 0)


def test_2_1_is_a_chain_of_bridges_that_ends_on_the_lift() -> None:
    state = _state("2.1")
    for plane in range(2, 10):
        # two bridges in plane 8 lead to plane 9: the first that can be walked onto will do
        for bridge in state.entities.bridges:
            if approach(state, bridge.x, bridge.y + 4):
                break
        else:
            pytest.fail(f"plane {plane}: no bridge is reached")
        state.tick(Input(up=True))
        for _ in range(124):
            state.tick(Input())
        assert state.crossing is None and state.player.plane == plane + 1
        assert state.hero_plane_zoom() == 1000  # the view arrived with him
        assert drawn_pixels(state) >= MIN_FAR
    assert take_lift(state, 10, 0) == []
