"""Every real ``Thief`` placement appears at most once per life (opt-in, read-only, §2.30.j).

Positions and flags only; no game bytes, no digests.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine import thief as th
from lomax_modern.engine.state import GameState

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: (world, plane, x, y): every ``Thief`` placement of the install.
PLACEMENTS = (
    ("BONUS", 4, 546, 265),
    ("BONUS", 4, 247, 416),
    ("MEDIEVAL", 0, 2298, 538),
    ("MEDIEVAL", 2, 492, 624),
    ("MEDIEVAL", 3, 4278, 272),  # flag 0x2000: a Generator's
    ("MEDIEVAL", 4, 2220, 342),
    ("MEDIEVAL", 6, 379, 240),
    ("WEST", 7, 4460, 752),
    ("WEST", 8, 5870, 704),
    ("WEST", 8, 4916, 880),  # flag 0x2000
    ("WEST", 8, 5116, 912),
)


def _look(state: GameState, x: int, y: int) -> None:
    """Hold the camera centred on (x, y) for a few spawn and release phases."""
    state.camera.cam_x = x - state.view_w // 2
    state.camera.cam_y_fp = (y - 150) << 16
    for _ in range(12):
        state.tick_count += 1
        th.step_thieves(state)


@pytest.mark.parametrize("world,plane,x,y", PLACEMENTS)
def test_thief_appears_once(world: str, plane: int, x: int, y: int) -> None:
    path = Path(GAME_DIR or "") / "WORLDS" / f"{world}.WLD"
    state = new_game_state(load_level(path, playfield=plane))
    (t,) = [t for t in state.entities.thieves if (t.place_x, t.place_y) == (x, y)]
    if t.static_fallback:
        th.generate_thief(state, t.gnmy_index)
    _look(state, x, y)
    assert t.spawned
    _look(state, x + 2000, y)
    assert not t.spawned
    _look(state, x, y)
    if t.static_fallback:
        th.generate_thief(state, t.gnmy_index)
    assert not t.spawned
