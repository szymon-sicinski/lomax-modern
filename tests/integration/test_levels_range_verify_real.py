"""LV-33: the verification of the whole range 0.0 -> 5.1 against a real install (opt-in, read-only).

Set ``LOMAX_GAME_DIR`` to run.  Numbers, names and counts only: nothing read from the game is stored.
What each test proves, and what it does not:

* **census** (B3): for ALL 14 levels 0.0-5.1 no placement is ``missing``, and the engine's
  ``total`` / ``drawn`` / ``hidden`` / ``missing`` equal the committed census
  (``docs/research/data/first-world-census.csv``), so the file and the engine cannot drift apart.
* **smoke** (B4): each of the 14 levels runs 900 ticks headless through ``run_slice`` with the default
  walk-right script and ends clean (a game over of that script before tick 900 ends the run early and
  is allowed).  Frame time is NOT asserted here: ``scripts/bench_play.py`` is the measurement (the
  table is in the milestone page).  It proves a level loads and runs, nothing about whether it can
  be *won*.
* **chain by teleport** (B1): the whole range 0.0 -> 0.1 -> ... -> 5.0 -> 5.1 -> End of demo with the
  hero put into every ``Exit`` zone and under every ``Finish`` lift, plane 10 of 2.1 entered directly,
  and the Airship's hit count SET to its last hit point.  **This is glue only**: it proves that every
  hand-over works in sequence (entry, world switch MEDIEVAL <-> VILLAGE, section hand-over, the end of
  5.1), not that any level can be completed by playing it, nor that the fight can be won by hand.
"""

from __future__ import annotations

import csv
import os
from collections import Counter
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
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
#: the 14 levels of the range: section -> sub-levels
RANGE = [
    (0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (2, 0), (2, 1),
    (3, 0), (3, 1), (3, 2), (4, 0), (5, 0), (5, 1),
]  # fmt: skip
LEVEL_IDS = [f"{s}.{m}" for s, m in RANGE]
#: the plane of 2.1 that holds its ``Finish`` lift (§2.53.f)
LIFT_PLANE_2_1 = 10
#: ``Exit`` levels and ``Finish`` levels of the range (§2 of the plan)
EXIT_LEVELS = {(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (3, 0), (3, 1), (5, 0)}
FINISH_LEVELS = {(0, 2), (1, 2), (2, 1), (3, 2), (4, 0)}
FLOOR_5_1 = 224


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _world_path(resolved) -> Path:
    return Path(GAME_DIR or "") / "WORLDS" / resolved.world_file


def _rows(level_id: str) -> list[dict]:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        return [r for r in csv.DictReader(handle) if r["level"] == level_id]


def test_the_range_has_14_levels_and_the_default_cap_is_5_1() -> None:
    assert len(RANGE) == 14 and MODELLED_THROUGH == (5, 1)
    assert {s for s, _m in RANGE} == {0, 1, 2, 3, 4, 5}
    assert EXIT_LEVELS | FINISH_LEVELS == set(RANGE) - {(5, 1)}


@pytest.mark.parametrize("level_id", LEVEL_IDS)
def test_census_has_no_missing_placement_in_any_level(level_id: str) -> None:
    rows = _rows(level_id)
    assert rows, f"no census rows for {level_id}"
    head = rows[0]
    level = load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{head['world']}.WLD",
        playfield=int(head["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in head["backdrop_planes"].split()),
        variant_key=variant_key(int(head["section"]), int(head["sublevel"])),
    )
    report = level.placement_report
    assert report is not None
    print(
        f"{level_id}: placements {report.total}, drawn {report.drawn}, "
        f"hidden {report.hidden_count}, missing {len(report.missing)}"
    )
    assert len(report.missing) == 0 and int(head["missing"]) == 0
    assert report.drawn + report.hidden_count == report.total == int(head["placements"])
    assert (report.drawn, report.hidden_count) == (int(head["drawn"]), int(head["hidden_by_design"]))


@pytest.mark.parametrize(("section", "sublevel"), RANGE, ids=LEVEL_IDS)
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
        f"game_over {report.game_over}, complete {report.complete}"
    )
    assert report.frames > 0 and report.clean_exit
    assert report.ticks == 900 or (report.game_over and 0 < report.ticks < 900)
    assert frame.width > 0 and frame.height > 0


#: ``Music`` placement ``p1`` (disc track = ``p1`` + 1) and fade-on-exit, per level of the index in
#: ``docs/levels-playtest.md`` (read from the install by LV-33; 0.0-0.2 are section 0's own tests)
CUES = {
    (1, 0): (2, False), (1, 1): (2, True), (1, 2): (3, False), (2, 0): (1, True), (2, 1): (2, False),
    (3, 0): (16, False), (3, 1): (16, True), (3, 2): (3, False), (4, 0): (2, False),
    (5, 0): (3, True), (5, 1): (13, False),
}  # fmt: skip
#: ``Pots`` contents by ``p1`` (negative = that many coins, 0 helmet, 1 extra life, 3 the bubble
#: weapon, 5 the hook), the "Weapons" column of the index
POTS = {
    (1, 0): {0: 2}, (1, 1): {-6: 1, 3: 1}, (1, 2): {0: 1, 3: 1}, (2, 0): {-5: 2, 0: 2}, (2, 1): {0: 1},
    (3, 0): {0: 5, 3: 1, 5: 8}, (3, 1): {0: 5, 1: 1, 5: 5}, (3, 2): {-8: 1, 0: 3, 1: 2},
    (4, 0): {-6: 1, -4: 1, 0: 3, 5: 1}, (5, 0): {-5: 1, 0: 2, 1: 1}, (5, 1): {},
}  # fmt: skip


def test_the_index_covers_the_eleven_levels_after_section_0() -> None:
    assert set(CUES) == set(POTS) == set(RANGE) - {(0, 0), (0, 1), (0, 2)} and len(CUES) == 11


@pytest.mark.parametrize(("section", "sublevel"), sorted(CUES), ids=lambda v: str(v))
def test_the_cue_and_the_pots_of_the_index(table, section: int, sublevel: int) -> None:
    resolved = resolve_level(table, section, sublevel)
    level = load_level(
        _world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        variant_key=variant_key(section, sublevel),
    )
    cue = level.music_cue
    assert cue is not None and (cue.requested, cue.fade_on_exit) == CUES[(section, sublevel)]
    state = new_game_state(level)
    assert dict(Counter(p.p1 for p in state.entities.pots)) == POTS[(section, sublevel)]


def _pin_hero_5_1(state) -> None:
    """Glue (as test_airship_defeat_real): the scroll would crush a standing hero at the first wall."""
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = (
        state.camera.cam_x + 100 - p.width / 2, FLOOR_5_1 - p.height, 0.0, 0.0, True,
    )  # fmt: skip
    state.hurt_timer = 5


def test_5_1_ends_without_the_hit_glue_when_an_invulnerable_hero_stands_pinned(table) -> None:
    """Evidence about the fight, with NO hit-count glue (the hits come from the Airship's own bombs).

    The hero is **pinned** at screen x 100 on the floor and **made unhurtable** every tick (glue,
    ``_pin_hero_5_1``): that is not a player.  It shows that the engine's fight (bomb -> ``Obstacle``
    -> flies back -> hit, twice) *can* run to the defeat and the end of 5.1 by itself for a hero who
    stays where the bombs are aimed.  It does NOT show that a hero who can be hurt and must move can
    win by hand: that stays unproven.
    """
    resolved = resolve_level(table, 5, 1)
    cursor = LevelCursor(table, 5, 1, _world_path)
    seen: list = []

    def script(tick, state):
        seen[:] = [state]
        if not state.entities.finale.scrolling:  # the scroll wakes only once the hero has walked
            return Input(right=True)
        _pin_hero_5_1(state)
        return IDLE

    report, _frame = run_slice(
        GAME_DIR,
        world_path=_world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=9000,
        script=script,
        cursor=cursor,
        skip_entry=True,
    )
    final = seen[0]
    air = final.entities.airship
    print(
        f"ticks {report.ticks}, hits {final.airship_hits}, defeated {air.defeated}, "
        f"defeat tick {air.defeat_tick}, bombs made {air.bombs_made}, complete {report.complete}"
    )
    assert air.defeated and final.airship_hits == 2 and final.level_over and report.complete
    assert report.ticks < 9000 and not report.game_over


def _run_chain(table, *, max_ticks: int):
    """0.0 -> ... -> 5.1 with every exit teleported to; returns the run's evidence."""
    first = resolve_level(table, 0, 0)
    cursor = LevelCursor(table, 0, 0, _world_path)  # the default cap: 5.1
    visited: list[tuple[int, int]] = []
    lifts: list[tuple[int, int]] = []
    exits: list[tuple[int, int]] = []
    seen: list = []
    flagged = [False]
    planes_entered: list[tuple[int, int]] = []

    def script(tick, state):
        seen[:] = [state]
        key = (cursor.section, cursor.sublevel)
        if not visited or visited[-1] != key:
            visited.append(key)
        p = state.player
        walking_in = state.entry is not None and state.entry.walk_in
        if key == (2, 1) and state.player.plane != LIFT_PLANE_2_1 and not planes_entered:
            planes_entered.append(key)
            state.enter_plane(LIFT_PLANE_2_1)  # glue: skip the nine chained rooms
        if key == (5, 1):
            air = state.entities.airship
            if not state.entities.finale.scrolling:  # the scroll wakes only once the hero has walked
                return Input(right=True)
            _pin_hero_5_1(state)
            if not flagged[0] and air is not None and air.spawned and air.form == 0 and air.timer > 30:
                flagged[0] = True
                state.airship_hits = 1  # glue: the Airship at its last hit point ...
                air.hit_pending = True  # ... and the returning bomb that makes the second hit
            return IDLE
        if state.has_next and state.exit_run is None and state.entities.exits and not state.complete:
            # a grounded floor inside the Exit zone (as test_levels_section1_verify_real)
            if not exits or exits[-1] != key:
                exits.append(key)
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
    return report, seen, cursor, visited, lifts, exits, flagged[0]


def test_the_whole_range_0_0_to_5_1_by_teleport_ends_in_the_end_of_demo(table) -> None:
    """The default cursor (cap 5.1), plain ``play``'s flow: GLUE ONLY, nothing here is played.

    Hero teleported into every ``Exit`` zone and under every ``Finish`` lift, plane 10 of 2.1 entered
    directly, the Airship's hit count set to its last hit point (``test_airship_defeat_real``'s glue).
    """
    report, seen, cursor, visited, lifts, exits, flagged = _run_chain(
        table, max_ticks=14 * (EXIT_RUN_TICKS + 400) + 2400
    )
    final = seen[0]
    print(
        f"visited {visited}, lifts {lifts}, exits {exits}, final {cursor.section}.{cursor.sublevel}, "
        f"ticks {report.ticks}, complete {report.complete}, game_over {report.game_over}"
    )
    assert visited == RANGE
    assert set(exits) == EXIT_LEVELS and set(lifts) == FINISH_LEVELS
    assert flagged and final.entities.airship.defeated and final.airship_defeated
    assert final.level_over and final.section_end and not final.has_next_section
    assert report.complete and not report.game_over
    assert report.ticks < 14 * (EXIT_RUN_TICKS + 400) + 2400  # stopped at the end, did not run out
