"""FL96 against the user's install: the uphill steep-entry refusal on real slopes (§2.46.c).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; nothing from the game is stored.  The
runs are the census of ``MEDIEVAL`` 0.0/0.1/0.2 (first column, first row, cells, mirrored).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

PLANES = {"0.0": 0, "0.1": 1, "0.2": 2}
RUNS = [
    ("0.0", 103, 17, 6, False),
    ("0.1", 368, 18, 9, False),
    ("0.1", 270, 24, 6, True),
    ("0.2", 174, 29, 6, True),
    ("0.2", 156, 25, 12, False),
    ("0.2", 263, 30, 6, True),
]


@pytest.mark.parametrize("run_key", [False, True], ids=["walk", "run"])
@pytest.mark.parametrize("lid,col,row,length,mirror", RUNS)
def test_the_hero_stays_at_the_foot_of_a_real_steep_run(
    lid, col, row, length, mirror, run_key
) -> None:
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    level = load_level(world, playfield=PLANES[lid], backdrop_planes=(11, 12, 13))
    foot_x = col * 16 - 24 if mirror else (col + length) * 16 + 24
    foot_y = level.floor_probe(foot_x, (row + 1 if mirror else row + length) * 16)[0]
    state = new_game_state(level)
    hero = state.player
    hero.x, hero.y = foot_x - hero.width / 2.0, float(foot_y - hero.height)
    hero.vx = hero.vy = 0.0
    hero.on_ground, hero.jump_hold = True, -1
    state.camera = CameraRig.snap(level, hero, state.view_w)
    state.hurt_timer = 0
    boundary = col * 16 if mirror else (col + length) * 16
    key = Input(right=True, run=run_key) if mirror else Input(left=True, run=run_key)
    for _ in range(120):
        state.tick(key)
        feet = hero.x + hero.width / 2
        assert (feet < boundary) if mirror else (feet >= boundary)
        assert hero.on_ground
