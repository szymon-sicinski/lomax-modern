"""S0-14: the verification slice of the "Section 0 fully finished" milestone (opt-in, read-only).

Set ``LOMAX_GAME_DIR`` to run.  Names, counts and integers only; nothing read from the game is
stored.  The class of proof is stated per test, because the milestone's rule is that nothing
claims a pass the run did not show:

* **smoke** (A12): each sub-level runs 900 ticks headless through ``run_slice`` with the default
  walk-right script and ends clean.  It proves the engine does not crash and the level
  loads, nothing about whether the level can be *won*.
* **census** (A3): no placement of 0.0/0.1/0.2 is ``missing``.
* **chain by teleport** (A1, A8): the hero is *teleported* into each ``Exit`` zone and under the
  ``Finish`` lift; the walk through each level is NOT scripted.  It proves the glue (Exit →
  walk-in → next level → ... → lift → section end), not that the levels can be completed by
  playing them.  The solver (``solve``, FL16/FL21) found no route on 0.0 within its limits and is
  not promised for 0.1/0.2 (roadmap 50 §5.2); the maintainer's hand-play is the proof
  (``docs/section-0-playtest.md``).
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import EXIT_RUN_TICKS, LevelCursor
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
LIFT_X = 5077  # §2.38.e, the only Finish of section 0
UP, IDLE = Input(up=True), Input()


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


@pytest.mark.parametrize("sublevel", [0, 1, 2])
def test_smoke_900_ticks_headless_ends_clean(table, sublevel: int) -> None:
    resolved = resolve_level(table, 0, sublevel)
    report, frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=900,
        skip_entry=True,
    )
    print(
        f"0.{sublevel}: ticks {report.ticks}, lives {report.lives}, coins {report.coins}, "
        f"game_over {report.game_over}, complete {report.complete}"
    )
    assert report.ticks == 900 and report.frames > 0
    assert report.clean_exit and not report.game_over
    assert frame.width > 0 and frame.height > 0


@pytest.mark.parametrize("level_id", ["0.0", "0.1", "0.2"])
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


def test_the_section_chain_by_teleport_ends_in_the_section_end(table) -> None:
    """0.0 → 0.1 → 0.2 → ``Finish`` lift → section end, hero teleported at each stage."""
    first = resolve_level(table, 0, 0)
    # LV-10 moved the default cap to 1.2: pin this section-0 test to its own end (0.2)
    cursor = LevelCursor(table, 0, 0, _world_path, limit=(0, 2))

    def script(tick, state):
        p = state.player
        if state.has_next and state.exit_run is None and state.entities.exits:
            # a grounded floor inside the Exit zone (as test_sequence_real)
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        elif (
            state.entities.finishes
            and not state.entities.finishes[0].launched
            and not (state.entry is not None and state.entry.walk_in)
        ):
            lift = state.entities.finishes[0]
            floor = state.level.floor_at(LIFT_X, lift.y + 8, 200)
            assert floor is not None, "no floor under the lift"
            p.x, p.y = LIFT_X - p.width / 2.0, floor[0] - p.height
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
        max_ticks=2 * (EXIT_RUN_TICKS + 300) + 900,
        script=script,
        cursor=cursor,
    )
    exits = [e for e in report.events if e.startswith("exit at")]
    print(
        f"transitions {len(exits)}, final plane {report.playfield}, ticks {report.ticks}"
    )
    assert len(exits) == 2 and cursor.sublevel == 2 and report.playfield == 2
    assert report.complete and not report.game_over
