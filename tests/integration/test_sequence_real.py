"""S0-02: sub-levels 0.0 -> 0.1 -> 0.2 on a real installation (opt-in, read-only).

Integers only; nothing read from the game is stored.  Known answers: file-formats §2.38.c.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import (
    EXIT_RUN_TICKS,
    LevelCursor,
    begin_walk_in,
    carry_across_exit,
)
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR) / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR) / "WORLDS" / resolved.world_file


def _load(table, sublevel: int):
    resolved = resolve_level(table, 0, sublevel)
    level = load_level(
        _world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    return resolved, level


def _feet_x(state) -> int:
    return int(state.player.x + state.player.width / 2)


@pytest.mark.parametrize(("sublevel", "clear_tick"), [(1, 79), (2, 64)])
def test_walk_in_into_each_later_sublevel(
    table, sublevel: int, clear_tick: int
) -> None:
    _resolved, level = _load(table, sublevel)
    old = new_game_state(_load(table, 0)[1])
    old.lives, old.coins, old.weapon_counts = 2, 37, [0, 3, 0, 0, 0, 0]
    state = new_game_state(level)
    begin_walk_in(state)
    carry_across_exit(old, state)
    start_x = state.entry.respawn_point[0]
    start_y = state.level.spawn[1]
    floor = state.level.floor_at(start_x, start_y, 100)[0]
    reached = cleared = None
    for k in range(1, 301):
        state.tick(IDLE)
        if reached is None and _feet_x(state) >= start_x:
            reached = k
        if cleared is None and not state.entry.walk_in:
            cleared = k
    print(
        f"sub-level {sublevel}: start x {start_x}, reach tick {reached}, clear tick {cleared}"
    )
    assert cleared == clear_tick and reached == clear_tick - 1
    assert (state.lives, state.coins, state.weapon_counts) == (
        2,
        37,
        [0, 3, 0, 0, 0, 0],
    )
    assert not state.game_over and state.tick_count == 300
    assert state.player.on_ground
    assert state.player.y + state.player.height == floor


def test_exit_chain_0_0_to_0_2(table) -> None:
    resolved = resolve_level(table, 0, 0)
    cursor = LevelCursor(table, 0, 0, _world_path)

    def script(tick, state):
        if state.has_next and state.exit_run is None and state.entities.exits:
            p = state.player  # teleport onto a grounded floor inside the Exit zone
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        return IDLE

    report, _frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=2 * EXIT_RUN_TICKS + 300,
        script=script,
        cursor=cursor,
    )
    exits = [e for e in report.events if e.startswith("exit at")]
    print(
        f"transitions {len(exits)}, final plane {report.playfield}, ticks {report.ticks}"
    )
    assert len(exits) == 2 and report.playfield == 2 and cursor.sublevel == 2
    assert report.ticks == 2 * EXIT_RUN_TICKS + 300 and not report.game_over
