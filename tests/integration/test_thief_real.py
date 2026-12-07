"""The L1 Thief against a real installation (opt-in, read-only, FL50).

Numbers only (docs/file-formats.md §2.30); no pixel data is compared or stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_l1_thief_spawns_and_walks_toward_the_hero() -> None:
    path = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    if not path.is_file():
        pytest.skip("MEDIEVAL.WLD not present in this install")
    level = load_level(path, playfield=0)
    assert set(level.thief_clips) == {"STAY", "WALK", "JUMP", "GRAB"}
    floor = level.floor_probe(2250, 538, 4)
    assert floor is not None
    state = new_game_state(level, spawn_x=2250 - 6, spawn_y=floor[0] - 14)
    (thief,) = state.entities.thieves
    assert (thief.place_x, thief.place_y) == (2298, 538)
    for _ in range(20):
        state.tick(Input())
    assert thief.spawned
    assert thief.x < 2298
