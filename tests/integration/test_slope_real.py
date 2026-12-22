"""FL101 on a real install: a scripted jump onto 0.2's long diagonal log must not sink into it.

The log is the steep (``0xF0``) run of collision cells (156, 25)-(167, 36), rising to the left, with
a shallow foot from x = 2688 (§2.47.c).  Integers only; nothing of the game is stored.  Skipped
without ``LOMAX_GAME_DIR``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import CameraRig, _feet
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

LOG_CELL = 160  # a steep cell in the middle of the log; the feet stand at its x centre
FOOT_X = 2688  # the boundary between the shallow foot and the steep log


def _state_on(feet_x: int, probe_y: int):
    """0.2 with the hero standing on the floor under ``feet_x`` and the floor latch filled in."""
    table = read_section_table(Path(GAME_DIR) / "LOMAX.EXE")
    resolved = resolve_level(table, 0, 2)
    level = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    state = new_game_state(level)
    for _ in range(30):
        state.tick(Input())
    player = state.player
    floor = level.floor_probe(feet_x, probe_y)
    assert floor is not None
    player.x, player.y = feet_x - player.width / 2, floor[0] - player.height
    player.on_ground, player.vx, player.vy = True, 0.0, 0.0
    state.camera = CameraRig.snap(level, player)  # a teleport must not look like a pit fall
    state.tick(Input())
    assert player.on_ground and state.death_timer == 0
    return level, state


def _depth(level, player) -> int:
    feet_x, feet_y = _feet(player)
    floor = level.floor_at(feet_x, feet_y - 8)
    return -999 if floor is None else feet_y - floor[0]  # no floor within 4 rows: far above


def _log_state():
    feet_x = LOG_CELL * 16 + 8
    level, state = _state_on(feet_x, (LOG_CELL - 131) * 16 + 8)
    assert (level.floor_probe(feet_x, (LOG_CELL - 131) * 16 + 8) or (0, 0))[1] == 2  # steep
    state.player.vx = -3.0  # the moving jump of §2.47.c
    return level, state


def test_a_moving_jump_up_the_log_follows_the_surface_for_four_ticks() -> None:
    """§2.47.c known answer on the real log: 0, 0, 0, 0, 3, 1, 0 (before FL101: 3, 6, 9, 12, 15, 13)."""
    level, state = _log_state()
    depths = []
    for _ in range(10):
        state.tick(Input(left=True, jump=True))
        depths.append(_depth(level, state.player))
    assert depths[:7] == [0, 0, 0, 0, 3, 1, 0]
    assert max(depths[7:]) <= 0


@pytest.mark.parametrize("release", [6, 8, 12])
def test_a_short_hop_up_the_log_lands_on_it(release: int) -> None:
    level, state = _log_state()
    deepest = 0
    for tick in range(60):
        state.tick(Input(left=True, jump=tick < release))
        deepest = max(deepest, _depth(level, state.player))
    assert deepest <= 3
    assert state.player.on_ground and _depth(level, state.player) == 0


def test_a_running_jump_at_the_foot_of_the_log_is_stopped_at_the_boundary() -> None:
    """The refusal runs in the lockout: x := the boundary, vx 0, until the last lockout tick."""
    level, state = _state_on(FOOT_X + 2, 37 * 16 + 15)
    player = state.player
    player.x, player.vx = FOOT_X + 1.25 - player.width / 2, -1.25
    for _ in range(4):
        state.tick(Input(left=True, jump=True))
        assert player.x + player.width / 2 == FOOT_X and player.vx == 0.0
        assert _depth(level, player) <= 0
    deepest = 0
    for _ in range(60):
        state.tick(Input(left=True, jump=True))
        deepest = max(deepest, _depth(level, player))
    assert deepest <= 2
