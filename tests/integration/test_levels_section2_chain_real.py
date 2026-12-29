"""LV-16 against a real install (opt-in, read-only): 2.0 and 2.1 fully modelled.

Set ``LOMAX_GAME_DIR`` to run.  Numbers, names and counts only; nothing read from the game is
stored.  What each test proves, and what it does not:

* **census** (B3): 2.0 and 2.1 have no ``missing`` placement, in the engine and in the CSV.
* **120 ticks per real placement**: every real ``Clock``, ``Zoom Colors`` and ``ScrollMap`` placement
  of 2.0 and 2.1 is woken with the hero beside it and runs 120 ticks without a crash; the Clock
  changes nothing about the hero's motion (K17), the Zoom Colors words equal K11 and stay.
* **chain by teleport** (``play --modelled-through 2.1``): 1.2's lift -> 2.0 -> Exit -> 2.1 -> the
  hero put into plane 10 under 2.1's lift -> End of demo (the cap 2.1 has no section to hand over
  to, §2.53.b).  The walk through each level is NOT scripted: it proves the glue only (lift ->
  hand-over -> Exit -> lift), not that 2.0 or 2.1 can be completed by hand.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.clock import draw_base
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
    Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"
)
UP, IDLE = Input(up=True), Input()
LEVELS = ("2.0", "2.1")
#: the plane of 2.1 that holds its ``Finish`` lift (§2.53.f)
LIFT_PLANE_2_1 = 10
#: K11 / K12 (§2.58.g): the real placements, by level -> plane.
ZOOM_COLORS = {"2.0": (25, 45, 55), "2.1": (50, 50, 60)}
CLOCK_2_0 = (3324, 231)


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


@pytest.fixture(scope="module")
def levels():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = {r["level"]: r for r in csv.DictReader(handle)}
    return {
        lid: load_level(
            Path(GAME_DIR or "") / "WORLDS" / f"{rows[lid]['world']}.WLD",
            playfield=int(rows[lid]["playfield_plane"]),
            backdrop_planes=tuple(int(p) for p in rows[lid]["backdrop_planes"].split()),
            variant_key=variant_key(int(rows[lid]["section"]), int(rows[lid]["sublevel"])),
        )
        for lid in LEVELS
    }


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def hold(state, x: int, y: int) -> None:
    """Put the hero's feet on ``(x, y)``, unhurt, and look at him."""
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = x - p.width / 2, float(y - p.height), 0.0, 0.0, True
    state.hurt_timer = state.death_timer = 0
    state.camera = CameraRig.snap(state.level, p, state.view_w)


@pytest.mark.parametrize("level_id", LEVELS)
def test_census_has_no_missing_placement(levels, level_id: str) -> None:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        head = next(r for r in csv.DictReader(handle) if r["level"] == level_id)
    for level in (levels[level_id], *(levels[level_id].on_plane(p) for p in levels[level_id].hero_planes)):
        report = level.placement_report
        assert report is not None and len(report.missing) == 0
    home = levels[level_id].placement_report
    assert int(head["missing"]) == len(home.missing) == 0
    assert home.drawn + home.hidden_count == home.total == int(head["placements"])


def test_the_real_zoom_colors_are_stored_as_k11_says(levels) -> None:
    for lid, words in ZOOM_COLORS.items():
        assert levels[lid].zoom_colors == words
        state = new_game_state(levels[lid])
        for _ in range(120):
            state.tick(IDLE)
        assert state.level.zoom_colors == words  # no tick changes or reads it


def test_the_real_clock_is_one_static_placement_in_2_0_and_nowhere_in_2_1(levels) -> None:
    state = new_game_state(levels["2.0"])
    (clock,) = state.entities.clocks
    assert (clock.place_x, clock.place_y, clock.flags, clock.window) == (*CLOCK_2_0, 0, 1)
    assert not new_game_state(levels["2.1"]).entities.clocks
    assert draw_base(*CLOCK_2_0, 3164, 120) == (0, -9, 0)  # K15


#: the feet x the walk starts at: 2.0's floor ends at x 3040 and resumes at 3440, the Clock stands in the gap
WALK_FROM_X = 3020


def test_120_ticks_walking_up_to_the_real_clock_spawn_it_and_change_nothing(levels) -> None:
    """K17/K18: the same walk, with and without the Clock, gives the same hero every tick."""
    paths, woke = [], []
    for with_clock in (True, False):
        state = new_game_state(levels["2.0"])
        floor = state.level.floor_at(WALK_FROM_X, 160, 200)
        assert floor is not None, "no floor where the walk starts"
        hold(state, WALK_FROM_X, floor[0])
        if not with_clock:
            state.entities.clocks = []
        trail, awake = [], False
        for _ in range(120):
            state.tick(Input(right=True))
            trail.append((state.player.x, state.player.y, state.player.vx, state.player.vy))
            awake = awake or any(c.spawned for c in state.entities.clocks)
        paths.append(trail)
        woke.append(awake)
    assert woke == [True, False]  # the walk brings the camera inside the spawn window
    assert paths[0] == paths[1]
    print(f"clock: 120 ticks identical, hero x {paths[0][0][0]:.1f} -> {paths[0][-1][0]:.1f}")


@pytest.mark.parametrize("level_id", LEVELS)
def test_120_ticks_in_the_playfield_of_each_village_level_run_clean(levels, level_id: str) -> None:
    """The ``ScrollMap`` and ``Zoom Colors`` placements are woken by the walk-in; nothing breaks."""
    level = levels[level_id]
    state = new_game_state(level)
    for _ in range(120):
        state.tick(IDLE)
    assert not state.game_over
    names = {e.name for e in level.gnmy}
    assert {"ScrollMap", "Zoom Colors"} <= names


def _run_chain(table, *, max_ticks: int):
    """1.2 -> (lift) 2.0 -> (Exit) 2.1 -> (hero put into plane 10, lift) -> End of demo."""
    first = resolve_level(table, 1, 2)
    cursor = LevelCursor(table, 1, 2, _world_path, limit=(2, 1))
    lifts: list[tuple[int, int, int]] = []
    last: list = []
    teleported: list[bool] = []

    def script(tick, state):
        last[:] = [state]
        p = state.player
        if (cursor.section, cursor.sublevel) == (2, 1) and not teleported:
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
        stop_on_end=True,
    )
    return report, last, cursor, lifts


def test_the_chain_1_2_to_2_1_by_teleport_ends_in_the_end_of_demo(table) -> None:
    """``play --modelled-through 2.1``: 1.2 -> 2.0 -> 2.1, then no section left to hand over to."""
    report, last, cursor, lifts = _run_chain(table, max_ticks=3 * (EXIT_RUN_TICKS + 300) + 2400)
    exits = [e for e in report.events if e.startswith("exit at")]
    finishes = [e for e in report.events if e.startswith("finish at")]
    print(
        f"exits {len(exits)}, finishes {len(finishes)}, lifts {len(lifts)}, "
        f"final {cursor.section}.{cursor.sublevel}, ticks {report.ticks}"
    )
    assert (cursor.section, cursor.sublevel) == (2, 1)
    # one hand-over event (1.2 -> 2.0) and one Exit hop (2.0 -> 2.1); 2.1's lift (plane 10) ends the session instead
    assert len(finishes) == 1 and len(exits) == 1
    assert [k[:2] for k in lifts] == [(1, 2), (2, 1)]
    final = last[0]
    assert final.level_over and final.section_end and not final.has_next_section
    assert final.player.plane == LIFT_PLANE_2_1
    assert report.complete and not report.game_over
