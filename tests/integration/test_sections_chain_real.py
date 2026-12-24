"""LV-02 against the user's install: 0.2's ``Finish`` hands over to 1.0 (§2.53.d/e).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted below comes from
the document or from this script's own inputs, none is game data, and nothing is stored.

**What this proves and what it does not.**  The hero is *teleported* under 0.2's lift (as
``test_finish_real.py``): the walk through 0.2 is not scripted.  It proves the hand-over loads
section 1's first level from its own world file with the fresh entry and the carried numbers, not
that 1.0 can be played.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import LevelCursor
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

LIFT = (5077, 458)  # §2.38.e
UP, IDLE = Input(up=True), Input()
LIVES, COINS, FREED, SELECT, COUNTS = 2, 37, 12, 1, [0, 3, 0, 0, 0, 0]


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def _run(table, limit, *, max_ticks: int):
    resolved = resolve_level(table, 0, 2)
    cursor = LevelCursor(table, 0, 2, _world_path, limit=limit)
    seen: list = []
    first: list = []

    def script(tick, state):
        seen.append(state)
        if tick == 0:
            first.append(state.level)
            floor = state.level.floor_at(LIFT[0], LIFT[1] + 8, 200)
            assert floor is not None, "no floor under the lift"
            p = state.player
            p.x, p.y = LIFT[0] - p.width / 2.0, floor[0] - p.height
            p.vx = p.vy = 0.0
            p.on_ground = True
            state.lives, state.coins, state.freed_lemmings = LIVES, COINS, FREED
            state.weapon_select, state.weapon_counts = SELECT, list(COUNTS)
            state.bonus_flag = True
        return UP if state.level is first[0] else IDLE

    report, _ = run_slice(
        GAME_DIR or "",
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=max_ticks,
        script=script,
        cursor=cursor,
        entry=False,
        stop_on_end=False,
    )
    return report, seen, cursor


def test_the_finish_of_0_2_hands_over_to_1_0_with_a_limit(table) -> None:
    report, seen, cursor = _run(table, (1, 0), max_ticks=700)
    target = resolve_level(table, 1, 0)
    assert target.backdrop == (14, 15, 16) and target.playfield == 3
    assert (cursor.section, cursor.sublevel) == (1, 0)
    final = seen[-1]
    assert report.world == "MEDIEVAL" and report.playfield == 3
    assert final.entry is not None and not final.entry.walk_in  # the fresh trapdoor entry
    assert final.tick_count < len(seen) - 150  # restarted at the hand-over
    assert (final.lives, final.coins, final.freed_lemmings) == (LIVES, COINS, FREED)
    assert final.weapon_select == SELECT and final.weapon_counts == COUNTS
    assert final.bonus_flag is False
    assert final.has_next_section is False  # the limit
    assert any(e.startswith("finish at tick ") for e in report.events)


def test_the_default_hands_over_to_1_0_since_lv10(table) -> None:
    """LV-10: without a limit 0.2's lift hands over to 1.0 (LV-26: the default cap is now 5.0)."""
    report, seen, cursor = _run(table, None, max_ticks=700)
    assert (cursor.section, cursor.sublevel) == (1, 0)
    assert any(e.startswith("finish at tick ") for e in report.events)
    # 1.0 is not a section's last level; with the cap at 5.0 a section 2 follows 1.2
    assert seen[-1].has_next_section is True


def test_a_limit_of_1_2_ends_after_1_2_not_after_0_2(table) -> None:
    _report, _seen, cursor = _run(table, (1, 2), max_ticks=700)
    assert (cursor.section, cursor.sublevel) == (1, 0)
