"""LV-25: the verification slice of section 3 (3.0, 3.1, 3.2) -- opt-in, read-only.

Set ``LOMAX_GAME_DIR`` to run.  Names, counts and integers only; nothing read from the game is
stored.  Modelled on ``test_levels_section1_verify_real.py``; the class of proof is stated per test:

* **smoke** (B4): each of 3.0, 3.1, 3.2 runs 900 ticks headless through ``run_slice`` with the
  default walk-right script and ends clean (a game over of that script before tick 900 ends the
  run early and is allowed).  It proves the engine does not crash and the level loads, nothing
  about whether the level can be *won*.
* **census** (B3): no placement of 3.0/3.1/3.2 is ``missing``, counts as in the committed CSV.
* **pots and cue** (B8, B12): the ``p1`` = 3 and ``p1`` = 5 pot counts the checklist names, and
  the ``Music`` placement's ``p1`` per level (the disc track is ``p1 + 1``).
* **chain by teleport** (B1): from 2.1 (the hero is put into plane 10, where its ``Finish`` is),
  through 3.0's and 3.1's ``Exit`` zones and under 3.2's lift, with a cap of 3.2
  (the default cap stays 1.2, see below), and again with a cap of 4.0 to see the hand-over to section 4.  The
  walk through each level is NOT scripted: it proves the glue (lift -> hand-over -> Exit -> Exit
  -> lift -> End of demo or section 4), not that the levels can be completed by playing them.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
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
#: the plane of 2.1 that holds its ``Finish`` lift (§2.53.f)
LIFT_PLANE_2_1 = 10


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def _level(table, sublevel: int):
    resolved = resolve_level(table, 3, sublevel)
    return load_level(
        _world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )


def test_the_default_cap_is_2_1_so_plain_play_does_not_reach_section_3() -> None:
    # LV-17 raised it to 2.1 (section 2 verified); the raise to 3.2 is a later card
    assert MODELLED_THROUGH == (2, 1)


@pytest.mark.parametrize("sublevel", [0, 1, 2])
def test_smoke_900_ticks_headless_ends_clean(table, sublevel: int) -> None:
    resolved = resolve_level(table, 3, sublevel)
    report, frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=900,
        skip_entry=True,
    )
    print(
        f"3.{sublevel}: ticks {report.ticks}, lives {report.lives}, coins {report.coins}, "
        f"game_over {report.game_over}, complete {report.complete}"
    )
    # The default script walks right and jumps; it is not a player and may be hit three times
    # (game over ends the run early, as ``slice`` does).  Either way the run is clean.
    assert report.frames > 0 and report.clean_exit
    assert report.ticks == 900 or (report.game_over and 0 < report.ticks < 900)
    assert frame.width > 0 and frame.height > 0


@pytest.mark.parametrize("level_id", ["3.0", "3.1", "3.2"])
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


@pytest.mark.parametrize(
    ("sublevel", "p1_3", "p1_5"), [(0, 1, 8), (1, 0, 5), (2, 0, 0)]
)
def test_the_weapon_pots_the_checklist_names(table, sublevel, p1_3, p1_5) -> None:
    """``p1`` = 3 (selection 4, the bubble weapon) and ``p1`` = 5 (selection 0, the hook)."""
    state = new_game_state(_level(table, sublevel))
    p1s = [p.p1 for p in state.entities.pots]
    assert (p1s.count(3), p1s.count(5)) == (p1_3, p1_5)


@pytest.mark.parametrize(
    ("sublevel", "p1", "fade"), [(0, 16, False), (1, 16, True), (2, 3, False)]
)
def test_the_music_cue_per_level(table, sublevel, p1, fade) -> None:
    """3.0/3.1: ``p1`` 16 = disc track 17 (AMAZON2); 3.2: ``p1`` 3 = track 4 (MEDI3)."""
    cue = _level(table, sublevel).music_cue
    assert cue is not None and cue.requested == p1 and cue.fade_on_exit is fade


def _run_chain(table, limit, *, max_ticks: int):
    """2.1 (hero put into plane 10) -> 3.0 -> Exit -> 3.1 -> Exit -> 3.2 -> lift."""
    first = resolve_level(table, 2, 1)
    cursor = LevelCursor(table, 2, 1, _world_path, limit=limit)
    lifts: list[tuple[int, int, int]] = []
    seen: list = []
    teleported: list[bool] = []

    def script(tick, state):
        seen.append(state)
        p = state.player
        if cursor.section == 2 and not teleported:
            teleported.append(True)
            state.enter_plane(LIFT_PLANE_2_1)  # glue: skip the nine chained rooms
        if state.has_next and state.exit_run is None and state.entities.exits:
            # a grounded floor inside the Exit zone (as test_levels_section1_verify_real)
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
        stop_on_end=limit == (3, 2),
    )
    return report, seen, cursor, lifts


def test_the_chain_2_1_to_3_2_by_teleport_ends_in_the_section_end(table) -> None:
    """Cap 3.2: 2.1's lift -> 3.0 -> Exit -> 3.1 -> Exit -> 3.2 -> lift -> end."""
    report, seen, cursor, lifts = _run_chain(
        table, (3, 2), max_ticks=4 * (EXIT_RUN_TICKS + 300) + 2400
    )
    exits = [e for e in report.events if e.startswith("exit at")]
    finishes = [e for e in report.events if e.startswith("finish at")]
    print(
        f"exits {len(exits)}, finishes {len(finishes)}, lifts {len(lifts)}, "
        f"final {cursor.section}.{cursor.sublevel}, ticks {report.ticks}"
    )
    assert (cursor.section, cursor.sublevel) == (3, 2)
    # one section hand-over (2.1 -> 3.0) and two Exit hops (3.0 -> 3.1 -> 3.2); 3.2's lift ends the session
    assert len(finishes) == 1 and len(exits) == 2 and len(lifts) == 2
    final = seen[-1]
    assert final.level_over and final.section_end and not final.has_next_section
    assert report.complete and not report.game_over


def test_the_chain_with_a_cap_of_4_0_hands_over_to_section_4(table) -> None:
    """With a cap of 4.0 the lift of 3.2 hands over to 4.0 (VILLAGE) instead of ending."""
    report, seen, cursor, lifts = _run_chain(
        table, (4, 0), max_ticks=4 * (EXIT_RUN_TICKS + 300) + 2400
    )
    finishes = [e for e in report.events if e.startswith("finish at")]
    assert (cursor.section, cursor.sublevel) == (4, 0)
    assert len(finishes) == 2 and [k[:2] for k in lifts[:2]] == [(2, 1), (3, 2)]
    final = seen[-1]
    assert (
        final.entry is not None and not final.entry.walk_in
    )  # the fresh trapdoor entry
    assert final.has_next_section is False  # 4.0 is not the last level of its section
