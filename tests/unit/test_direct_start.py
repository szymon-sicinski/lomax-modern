"""FIX-Y: a direct start of a sub-level that is not the first enters like the Exit hand-over.

Synthetic worlds only.  The original has no direct start; arriving at sub-level N > 0 is always the
walk-in of §2.38.c (100-row floor probe), so ``run_slice`` must not build the trapdoor entry there.
"""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import Input, load_level
from lomax_modern.engine import run as run_mod
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sequence import LevelCursor
from tests.unit.test_sequence import FLOOR_ROW, _table, _world

IDLE = Input()
SUNK = FLOOR_ROW + 8  # floor 12 cell rows below the Start: beyond the 7-row fresh-entry probe


def _cursor(tmp_path: Path, monkeypatch, sublevel: int) -> tuple[LevelCursor, Path]:
    path = _world(tmp_path, "S.WLD", 98, floor_row=SUNK)
    monkeypatch.setattr(run_mod, "_load_resolved", lambda p, r: load_level(p))
    return LevelCursor(_table(3), 0, sublevel, lambda r: path), path


def _run(tmp_path, monkeypatch, sublevel, *, skip_entry=False, ticks=400, kill_at=None):
    cursor, path = _cursor(tmp_path, monkeypatch, sublevel)
    seen: dict = {}

    def script(tick, state):
        seen["state"] = state
        seen.setdefault("first", state.entry.respawn_point if state.entry else None)
        if tick == kill_at:
            state.player.y = float(state.level.plane.height_cells * 16 + 300)
            state.player.on_ground, state.player.vy = False, 6.0
        return IDLE

    run_slice(
        tmp_path,
        world_path=path,
        max_ticks=ticks,
        script=script,
        cursor=cursor,
        entry=True,
        skip_entry=skip_entry,
        stop_on_end=False,
    )
    return seen


def test_direct_start_of_a_later_sublevel_is_the_walk_in_with_the_100_row_floor(
    tmp_path, monkeypatch
) -> None:
    seen = _run(tmp_path, monkeypatch, 1, ticks=3)
    state = seen["state"]
    floor = state.level.floor_at(98, state.level.spawn[1], 100)[0]
    assert state.entry.walk_in and state.entry.box_hidden
    assert state.entry.respawn_point == (98, floor)  # not the (98, Start y - 40) fallback


def test_direct_start_grounded_at_the_start_after_the_walk_in(tmp_path, monkeypatch) -> None:
    seen = _run(tmp_path, monkeypatch, 1, ticks=300)
    state = seen["state"]
    assert state.player.on_ground and not state.entry.walk_in
    assert state.player.y + state.player.height == state.entry.respawn_point[1]
    assert state.player.x + state.player.width / 2 >= 98  # walked in, no 240-tick hold


def test_direct_start_death_before_any_revive_returns_to_the_same_start(
    tmp_path, monkeypatch
) -> None:
    seen = _run(tmp_path, monkeypatch, 1, ticks=1200, kill_at=250)
    state = seen["state"]
    floor = state.entry.respawn_point[1]
    assert len(state.rebuilds) == 1  # one death, no loop of deaths
    assert state.player.on_ground and state.player.y + state.player.height == floor
    assert int(state.player.x + state.player.width / 2) == 98


def test_the_first_sublevel_keeps_the_trapdoor_entry(tmp_path, monkeypatch) -> None:
    seen = _run(tmp_path, monkeypatch, 0, ticks=3)
    assert not seen["state"].entry.walk_in and seen["state"].entry.box_visible is not None
    assert seen["state"].entry.timer > 0  # the 240-tick hold is running
