"""LV-10: the verification slice of section 1 (1.0, 1.1, 1.2) -- opt-in, read-only.

Set ``LOMAX_GAME_DIR`` to run.  Names, counts and integers only; nothing read from the game is
stored.  Modelled on ``test_section0_verify_real.py``; the class of proof is stated per test:

* **smoke** (B4): each of 1.0, 1.1, 1.2 runs 900 ticks headless through ``run_slice`` with the
  default walk-right script and ends clean (a game over of that script before tick 900 ends the
  run early and is allowed, it is reported).  It proves the engine does not crash and the level
  loads, nothing about whether the level can be *won*.
* **census** (B3): no placement of 1.0/1.1/1.2 is ``missing``, counts as in the committed CSV.
* **chain by teleport** (B1): with the cap pinned to 1.2 (the default moved on), the hero is
  *teleported* under 0.2's lift, into 1.0's and 1.1's ``Exit`` zone and under 1.2's lift; the walk
  through each level is NOT scripted.  It proves the glue (lift -> section hand-over -> Exit ->
  Exit -> lift -> End of demo), not that the levels can be completed by playing them.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import EXIT_RUN_TICKS, MODELLED_THROUGH, LevelCursor
from lomax_modern.engine.state import CameraRig
from lomax_modern.exe_tables import read_section_table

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
UP, IDLE = Input(up=True), Input()


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def test_the_default_cap_is_not_below_1_2() -> None:
    assert MODELLED_THROUGH >= (1, 2)  # LV-17 moved it to 2.1


@pytest.mark.parametrize("sublevel", [0, 1, 2])
def test_smoke_900_ticks_headless_ends_clean(table, sublevel: int) -> None:
    resolved = resolve_level(table, 1, sublevel)
    report, frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=900,
        skip_entry=True,
    )
    print(
        f"1.{sublevel}: ticks {report.ticks}, lives {report.lives}, coins {report.coins}, "
        f"game_over {report.game_over}, complete {report.complete}"
    )
    # The default script walks right and jumps; it is not a player and may drown or be hit three
    # times (game over ends the run early, as ``slice`` does).  Either way the run is clean.
    assert report.frames > 0 and report.clean_exit
    assert report.ticks == 900 or (report.game_over and 0 < report.ticks < 900)
    assert frame.width > 0 and frame.height > 0


@pytest.mark.parametrize("level_id", ["1.0", "1.1", "1.2"])
def test_census_has_no_missing_placement(level_id: str) -> None:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["level"] == level_id]
    assert rows
    head = rows[0]
    level = load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{head['world']}.WLD",
        playfield=int(head["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in head["backdrop_planes"].split()),
    )
    report = level.placement_report
    assert report is not None
    assert len(report.missing) == 0 and int(head["missing"]) == 0
    assert report.drawn + report.hidden_count == report.total == int(head["placements"])


def test_the_chain_0_2_to_1_2_by_teleport_ends_in_the_section_end(table) -> None:
    """0.2's lift -> 1.0 -> Exit -> 1.1 -> Exit -> 1.2 -> lift -> End of demo (default cursor)."""
    first = resolve_level(table, 0, 2)
    cursor = LevelCursor(table, 0, 2, _world_path, limit=(1, 2))  # pinned: LV-17 raised the default
    lifts: list[tuple[int, int]] = []

    last: list = []

    def script(tick, state):
        last[:] = [state]
        p = state.player
        if state.has_next and state.exit_run is None and state.entities.exits:
            # a grounded floor inside the Exit zone (as test_section0_verify_real)
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        elif (
            state.entities.finishes
            and not state.entities.finishes[0].launched
            and not (state.entry is not None and state.entry.walk_in)
        ):
            lift = state.entities.finishes[0]
            floor = state.level.floor_at(lift.x, lift.y + 8, 200)
            assert floor is not None, "no floor under the lift"
            if not lifts or lifts[-1] != (lift.x, lift.y):
                lifts.append((lift.x, lift.y))
            p.x, p.y = lift.x - p.width / 2.0, floor[0] - p.height
            p.vx = p.vy = 0.0
            p.on_ground = True
            state.hurt_timer = 0
            state.camera = CameraRig.snap(state.level, p, state.view_w)
            return UP
        return IDLE

    report, _frame = run_slice(
        GAME_DIR,
        world_path=_world_path(first),
        playfield=first.playfield,
        backdrop_planes=first.backdrop,
        max_ticks=4 * (EXIT_RUN_TICKS + 300) + 2400,
        script=script,
        cursor=cursor,
        entry=False,
    )
    exits = [e for e in report.events if e.startswith("exit at")]
    finishes = [e for e in report.events if e.startswith("finish at")]
    print(
        f"exits {len(exits)}, finishes {len(finishes)}, lifts {len(lifts)}, "
        f"final {cursor.section}.{cursor.sublevel}, ticks {report.ticks}"
    )
    assert (cursor.section, cursor.sublevel) == (1, 2)
    # one hand-over event (0.2 -> 1.0); 1.2's lift ends the session instead (no next section)
    assert len(exits) == 2 and len(finishes) == 1 and len(lifts) == 2
    final = last[0]
    assert final.level_over and final.section_end and not final.has_next_section
    assert report.complete and not report.game_over
