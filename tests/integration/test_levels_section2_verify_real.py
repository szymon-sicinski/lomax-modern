"""LV-17: the verification slice of section 2 (2.0, 2.1) -- opt-in, read-only.

Set ``LOMAX_GAME_DIR`` to run.  Names, counts and integers only; nothing read from the game is
stored.  Modelled on ``test_levels_section1_verify_real.py``; the class of proof is stated per test:

* **smoke** (B4): each of 2.0 and 2.1 runs 900 ticks headless through ``run_slice`` with the
  default walk-right script and ends clean (a game over of that script before tick 900 ends the
  run early and is allowed).  It proves the engine does not crash and the level loads, nothing
  about whether the level can be *won*.
* **census** (B3): no placement of 2.0/2.1 is ``missing``, counts as in the committed CSV.
* **music cue** (B12): the cue *numbers* of 2.0 and 2.1; nothing is heard.
* **chain by teleport** (B1): with an explicit cap of 2.1, the hero is put
  under 1.2's lift, into 2.0's ``Exit`` zone and (plane 10) under 2.1's lift; the walk through each
  level is NOT scripted.  With the default the lift of 2.1 ends the session; with an explicit
  cap of 3.0 it hands over to section 3.  It proves the glue, not that 2.0 or 2.1 can be completed.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level
from lomax_modern.engine.backdrop_geom import variant_key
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
    Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"
)
UP, IDLE = Input(up=True), Input()
#: the plane of 2.1 that holds its ``Finish`` lift (§2.53.f)
LIFT_PLANE_2_1 = 10


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def test_the_default_cap_is_5_1_since_lv32() -> None:
    assert MODELLED_THROUGH == (5, 1)  # LV-17 had 2.1; LV-26 raised it to 5.0, LV-32 to 5.1


@pytest.mark.parametrize("sublevel", [0, 1])
def test_smoke_900_ticks_headless_ends_clean(table, sublevel: int) -> None:
    resolved = resolve_level(table, 2, sublevel)
    report, frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=900,
        skip_entry=True,
    )
    print(
        f"2.{sublevel}: ticks {report.ticks}, lives {report.lives}, coins {report.coins}, "
        f"game_over {report.game_over}, complete {report.complete}"
    )
    # The default script walks right and jumps; it is not a player and may be hit three times
    # (game over ends the run early, as ``slice`` does).  Either way the run is clean.
    assert report.frames > 0 and report.clean_exit
    assert report.ticks == 900 or (report.game_over and 0 < report.ticks < 900)
    assert frame.width > 0 and frame.height > 0


@pytest.mark.parametrize("level_id", ["2.0", "2.1"])
def test_census_has_no_missing_placement(level_id: str) -> None:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["level"] == level_id]
    assert rows
    head = rows[0]
    level = load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{head['world']}.WLD",
        playfield=int(head["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in head["backdrop_planes"].split()),
        variant_key=variant_key(int(head["section"]), int(head["sublevel"])),
    )
    report = level.placement_report
    assert report is not None
    assert len(report.missing) == 0 and int(head["missing"]) == 0
    assert report.drawn + report.hidden_count == report.total == int(head["placements"])


@pytest.mark.parametrize(("sublevel", "p1", "fade"), [(0, 1, True), (1, 2, False)])
def test_the_music_cue_per_level(table, sublevel, p1, fade) -> None:
    """2.0: ``p1`` 1 = disc track 2 (MEDI1), fade on exit; 2.1: ``p1`` 2 = track 3 (MEDI2)."""
    resolved = resolve_level(table, 2, sublevel)
    level = load_level(
        _world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        variant_key=variant_key(2, sublevel),
    )
    cue = level.music_cue
    assert cue is not None and cue.requested == p1 and cue.fade_on_exit is fade


def test_the_world_file_switches_from_medieval_to_village_at_1_2(table) -> None:
    assert resolve_level(table, 1, 2).world_file == "MEDIEVAL.WLD"
    assert resolve_level(table, 2, 0).world_file == "VILLAGE.WLD"
    assert resolve_level(table, 2, 1).world_file == "VILLAGE.WLD"
    assert resolve_level(table, 3, 0).world_file == "MEDIEVAL.WLD"


def _run_chain(table, limit, *, max_ticks: int, stop_on_end: bool):
    """1.2 (lift) -> 2.0 -> Exit -> 2.1 (hero put into plane 10) -> lift [-> 3.0]."""
    first = resolve_level(table, 1, 2)
    cursor = LevelCursor(table, 1, 2, _world_path, limit=limit)
    lifts: list[tuple[int, int, int]] = []
    seen: list = []
    teleported: list[bool] = []

    def script(tick, state):
        seen.append(state)
        p = state.player
        if cursor.section >= 3:
            return IDLE  # the hand-over is the proof; do not play section 3
        if (cursor.section, cursor.sublevel) == (2, 1) and not teleported:
            teleported.append(True)
            state.enter_plane(LIFT_PLANE_2_1)  # glue: skip the nine chained rooms
        if state.has_next and state.exit_run is None and state.entities.exits:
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
            key = (cursor.section, cursor.sublevel, lift.x)
            if not lifts or lifts[-1] != key:
                lifts.append(key)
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
        max_ticks=max_ticks,
        script=script,
        cursor=cursor,
        entry=False,
        stop_on_end=stop_on_end,
    )
    return report, seen, cursor, lifts


def test_the_default_chain_1_2_to_2_1_by_teleport_ends_in_the_end_of_demo(table) -> None:
    """Plain ``play`` (default cursor, no limit): 1.2 -> 2.0 -> 2.1, then the End of demo."""
    report, seen, cursor, lifts = _run_chain(
        table, (2, 1), max_ticks=3 * (EXIT_RUN_TICKS + 300) + 2400, stop_on_end=True
    )
    exits = [e for e in report.events if e.startswith("exit at")]
    finishes = [e for e in report.events if e.startswith("finish at")]
    print(
        f"exits {len(exits)}, finishes {len(finishes)}, lifts {len(lifts)}, "
        f"final {cursor.section}.{cursor.sublevel}, ticks {report.ticks}"
    )
    assert (cursor.section, cursor.sublevel) == (2, 1)
    # one hand-over event (1.2 -> 2.0), one Exit hop (2.0 -> 2.1); 2.1's lift ends the session
    assert len(finishes) == 1 and len(exits) == 1
    assert [k[:2] for k in lifts] == [(1, 2), (2, 1)]
    final = seen[-1]
    assert final.level_over and final.section_end and not final.has_next_section
    assert report.complete and not report.game_over


def test_with_a_cap_of_3_0_the_lift_of_2_1_hands_over_to_section_3(table) -> None:
    """``--modelled-through 3.0``: 2.1's lift hands over to 3.0 (MEDIEVAL.WLD) instead of ending."""
    report, seen, cursor, lifts = _run_chain(
        table, (3, 0), max_ticks=3 * (EXIT_RUN_TICKS + 300) + 2400, stop_on_end=False
    )
    finishes = [e for e in report.events if e.startswith("finish at")]
    assert (cursor.section, cursor.sublevel) == (3, 0)
    assert len(finishes) == 2 and [k[:2] for k in lifts[:2]] == [(1, 2), (2, 1)]
    final = seen[-1]
    assert final.entry is not None and not final.entry.walk_in  # the fresh trapdoor entry
    assert final.level.width_px != 4880 and not final.section_end
