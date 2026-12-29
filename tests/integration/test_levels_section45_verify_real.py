"""LV-26: the verification slice of 4.0 and 5.0 -- opt-in, read-only.

Set ``LOMAX_GAME_DIR`` to run.  Names, counts and integers only; nothing read from the game is
stored.  Modelled on ``test_levels_section3_verify_real.py``; the class of proof is stated per test:

* **default cap** (B1): ``MODELLED_THROUGH`` is ``(5, 1)`` since LV-32 (``(5, 0)`` before), so ``play`` flows on
  through 5.0 into 5.1; the End-of-demo dialog follows the Airship's defeat.
* **smoke** (B4): 4.0 and 5.0 run 900 ticks headless through ``run_slice`` with the default
  walk-right script and end clean (a game over of that script before tick 900 ends the run early
  and is allowed).  It proves the engine does not crash and the level loads, nothing about whether
  the level can be *won*.
* **census** (B3): no placement of 4.0/5.0 is ``missing``, counts as in the committed CSV.
* **pots and cue** (B8, B12): the pots by ``p1``, the one ``p1`` = 5 pot of 4.0 and the ``Music``
  placement's ``p1`` per level (the disc track is ``p1 + 1``).
* **chain by teleport** (B1): from 3.2 (the hero is put under its ``Finish`` lift), then under
  4.0's lift, then into 5.0's ``Exit`` zone.  The default cap (5.1) then hands over to 5.1 (End of
  demo follows its defeat, test_airship_defeat_real).  The walk through each level
  is NOT scripted: it proves the glue (lift -> hand-over -> lift -> hand-over -> Exit -> End or
  5.1), not that the levels can be completed by playing them.
"""

from __future__ import annotations

import csv
import os
from collections import Counter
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
LEVELS = [(4, 0), (5, 0)]


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def _level(table, section: int, sublevel: int):
    resolved = resolve_level(table, section, sublevel)
    return load_level(
        _world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )


def test_the_default_cap_is_5_1_since_lv32() -> None:
    assert MODELLED_THROUGH == (5, 1)


@pytest.mark.parametrize(("section", "sublevel"), LEVELS)
def test_smoke_900_ticks_headless_ends_clean(table, section: int, sublevel: int) -> None:
    resolved = resolve_level(table, section, sublevel)
    report, frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=900,
        skip_entry=True,
    )
    print(
        f"{section}.{sublevel}: ticks {report.ticks}, lives {report.lives}, "
        f"coins {report.coins}, game_over {report.game_over}, complete {report.complete}"
    )
    assert report.frames > 0 and report.clean_exit
    assert report.ticks == 900 or (report.game_over and 0 < report.ticks < 900)
    assert frame.width > 0 and frame.height > 0


@pytest.mark.parametrize("level_id", ["4.0", "5.0"])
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
    # the committed engine-status column: nothing of these two levels is an unbuilt name,
    # except the one unmapped scenery name of 5.0 (``Loose tree``, status ``not``)
    unbuilt = sorted(r["name"] for r in rows if r["engine_status"] == "not")
    assert unbuilt == ([] if level_id == "4.0" else ["Loose tree"])


@pytest.mark.parametrize(
    ("section", "sublevel", "by_p1"),
    [
        # p1 < 0: that many coins, 0: helmet, 1: extra life, 5: selection 0 (the hook)
        (4, 0, {-6: 1, -4: 1, 0: 3, 5: 1}),
        (5, 0, {-5: 1, 0: 2, 1: 1}),
    ],
)
def test_the_pots_the_checklist_names(table, section, sublevel, by_p1) -> None:
    state = new_game_state(_level(table, section, sublevel))
    assert dict(Counter(p.p1 for p in state.entities.pots)) == by_p1


@pytest.mark.parametrize(
    ("section", "sublevel", "p1", "fade"), [(4, 0, 2, False), (5, 0, 3, True)]
)
def test_the_music_cue_per_level(table, section, sublevel, p1, fade) -> None:
    """4.0: ``p1`` 2 = disc track 3 (MEDI2); 5.0: ``p1`` 3 = track 4 (MEDI3, fade on exit)."""
    cue = _level(table, section, sublevel).music_cue
    assert cue is not None and cue.requested == p1 and cue.fade_on_exit is fade


def test_the_two_ends_4_0_has_a_lift_5_0_has_an_exit(table) -> None:
    four = new_game_state(_level(table, 4, 0))
    five = new_game_state(_level(table, 5, 0))
    assert len(four.entities.finishes) == 1 and not four.entities.exits
    assert len(five.entities.exits) == 1 and not five.entities.finishes


def _run_chain(table, limit, *, start=(3, 2), max_ticks: int):
    """3.2 (hero under its lift) -> 4.0 (under its lift) -> 5.0 (into the Exit zone)."""
    first = resolve_level(table, *start)
    cursor = LevelCursor(table, *start, _world_path, limit=limit)
    lifts: list[tuple[int, int, int]] = []
    seen: list = []
    visited: list[tuple[int, int]] = []

    def script(tick, state):
        seen.append(state)
        key = (cursor.section, cursor.sublevel)
        if not visited or visited[-1] != key:
            visited.append(key)
        p = state.player
        walking_in = state.entry is not None and state.entry.walk_in
        if (
            cursor.section == 5
            and cursor.sublevel == 0
            and state.entities.exits
            and not state.complete
            and state.exit_run is None
        ):
            # a grounded floor inside the Exit zone (as test_levels_section1_verify_real)
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        elif (
            state.entities.finishes
            and not state.entities.finishes[0].launched
            and not walking_in
        ):
            lift = state.entities.finishes[0]
            floor = state.level.floor_at(lift.x, lift.y + 8, 200)
            assert floor is not None, "no floor under the lift"
            lift_key = (cursor.section, cursor.sublevel, lift.x)
            if not lifts or lifts[-1] != lift_key:
                lifts.append(lift_key)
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
    )
    return report, seen, cursor, lifts, visited


def test_the_chain_3_2_to_5_1_with_the_default_cap_flows_on_into_the_airship_level(table) -> None:
    """Default cursor (LV-32: the cap is 5.1): 3.2's lift -> 4.0 -> its lift -> 5.0 -> Exit -> 5.1.
    The idle script does not fight the Airship, so the run ends on the tick budget in 5.1; the end
    of 5.1 is ``test_airship_defeat_real``."""
    report, seen, cursor, lifts, visited = _run_chain(
        table, None, max_ticks=3 * (EXIT_RUN_TICKS + 300) + 2400
    )
    finishes = [e for e in report.events if e.startswith("finish at")]
    print(
        f"visited {visited}, finishes {len(finishes)}, lifts {len(lifts)}, "
        f"final {cursor.section}.{cursor.sublevel}, ticks {report.ticks}"
    )
    assert visited == [(3, 2), (4, 0), (5, 0), (5, 1)]
    assert [k[:2] for k in lifts] == [(3, 2), (4, 0)] and len(finishes) == 2
    final = seen[-1]
    assert not final.has_next and not final.has_next_section  # 5.1 is the last level
    assert not final.level_over and (cursor.section, cursor.sublevel) == (5, 1)


def test_the_chain_with_an_explicit_cap_of_5_1_hands_over_from_5_0_to_5_1(table) -> None:
    """Explicit cap 5.1: 5.0's Exit runs the 94-tick hop and 5.1 starts (same as the default now)."""
    report, _seen, cursor, lifts, visited = _run_chain(
        table, (5, 1), max_ticks=3 * (EXIT_RUN_TICKS + 300) + 2400
    )
    exits = [e for e in report.events if e.startswith("exit at")]
    print(f"visited {visited}, exits {len(exits)}, ticks {report.ticks}")
    assert visited == [(3, 2), (4, 0), (5, 0), (5, 1)]
    assert len(exits) == 1 and [k[:2] for k in lifts] == [(3, 2), (4, 0)]
    assert (cursor.section, cursor.sublevel) == (5, 1)
