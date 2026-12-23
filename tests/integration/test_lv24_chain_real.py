"""LV-24 against the user's install: the 2.1 -> 3.0 -> 3.1 -> 3.2 chain and 3.2's ``Finish`` lift.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted below comes from
the document or from this script's own inputs, none is game data, and nothing is stored.

**What this proves and what it does not.**  The hero is *teleported* under 3.2's lift (as
``test_sections_chain_real.py`` does for 0.2): the walk through 3.2 is not scripted.  It proves
that the cursor walks 2.1 -> 3.0 -> 3.1 -> 3.2, that 3.2 loads and ticks without a missing object,
and that its lift hands over to 4.0 when the cap allows it and ends the run when it does not.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.anim_nmy import placement_role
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

UP, IDLE = Input(up=True), Input()


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def test_the_cursor_walks_2_1_3_0_3_1_3_2_and_then_4_0(table) -> None:
    cursor = LevelCursor(table, 2, 1, _world_path, limit=(4, 0))
    assert cursor.has_next_section() and cursor.next_label() == "3.0"
    labels = [cursor.next_label()]
    cursor.advance_section()  # the 2.1 lift hands over to 3.0
    assert (cursor.section, cursor.sublevel) == (3, 0)
    for _ in range(2):  # the Exit hops of section 3
        assert cursor.has_next()
        labels.append(cursor.next_label())
        cursor.advance()
    assert labels == ["3.0", "3.1", "3.2"] and (cursor.section, cursor.sublevel) == (
        3,
        2,
    )
    assert not cursor.has_next() and cursor.next_label() == "4.0"
    capped = LevelCursor(table, 3, 2, _world_path, limit=(3, 2))
    assert not capped.has_next_section() and capped.next_label() is None


def _run_from_3_2(table, limit, *, max_ticks: int):
    resolved = resolve_level(table, 3, 2)
    cursor = LevelCursor(table, 3, 2, _world_path, limit=limit)
    seen: list = []
    first: list = []

    def script(tick, state):
        seen.append(state)
        if tick == 0:
            first.append(state.level)
            lift = next(
                e for e in state.level.gnmy if placement_role(e.name) == "finish"
            )
            floor = state.level.floor_at(lift.x, lift.y + 8, 200)
            assert floor is not None, "no floor under the lift"
            p = state.player
            p.x, p.y = lift.x - p.width / 2.0, floor[0] - p.height
            p.vx = p.vy = 0.0
            p.on_ground = True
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


def test_the_lift_of_3_2_hands_over_to_4_0_when_the_cap_allows(table) -> None:
    report, seen, cursor = _run_from_3_2(table, (4, 0), max_ticks=700)
    assert (cursor.section, cursor.sublevel) == (4, 0)
    assert any(e.startswith("finish at tick ") for e in report.events)
    final = seen[-1]
    assert (
        final.entry is not None and not final.entry.walk_in
    )  # the fresh trapdoor entry
    assert final.has_next_section is False  # 4.0 is not the last level of its section
    assert final.tick_count < len(seen) - 150  # restarted at the hand-over


def test_the_lift_of_3_2_ends_the_run_at_a_cap_of_3_2(table) -> None:
    report, seen, cursor = _run_from_3_2(table, (3, 2), max_ticks=700)
    assert (cursor.section, cursor.sublevel) == (3, 2)
    assert not any(
        e.startswith("finish at tick ") for e in report.events
    )  # no hand-over
    assert seen[-1].has_next_section is False and seen[-1].section_end
