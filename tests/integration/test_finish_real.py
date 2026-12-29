"""S0-10 against the user's install: the ``Finish`` lift of 0.2 (§2.38.e).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted below is a
number of the document, none is game data, and no pixel is stored or compared.

**What this proves and what it does not.**  The hero is *teleported* onto the floor under the
lift: the walk through 0.2 is NOT scripted.  The test proves that the lift launches the hero,
raises banner kind 4 and ends the section 184 ticks later on the real level's data, not that the
level can be finished by playing it.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern import music
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.finish import finish_report
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.sound import SND_JINGLE_LEVELEND
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

LIFT = (5077, 458)  # §2.38.e, flags 0
UP, IDLE = Input(up=True), Input()
CENSUS = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "research"
    / "data"
    / "first-world-census.csv"
)


@pytest.fixture(scope="module")
def level():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=2, backdrop_planes=(11, 12, 13))


def _under_the_lift(level):
    """A fresh state with the hero teleported onto the floor under the lift (entry skipped)."""
    state = new_game_state(level)
    floor = level.floor_at(LIFT[0], LIFT[1] + 8, 200)
    assert floor is not None, "no floor under the lift"
    p = state.player
    p.x, p.y = LIFT[0] - p.width / 2.0, floor[0] - p.height
    p.vx = p.vy = 0.0
    p.on_ground = True
    state.hurt_timer = 0
    state.camera = CameraRig.snap(level, p, state.view_w)
    return state, floor[0]


def test_there_is_exactly_one_lift_at_the_documented_place(level):
    state = new_game_state(level)
    assert [(f.x, f.y, f.flags) for f in state.entities.finishes] == [(*LIFT, 0)]
    assert "FUNF" in level.entry_clips and "ZWEI" in level.entry_clips
    for playfield in (0, 1):  # 0.0 and 0.1 have no Finish
        other = load_level(
            Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD",
            playfield=playfield,
            backdrop_planes=(11, 12, 13),
        )
        assert new_game_state(other).entities.finishes == []


def test_the_census_no_longer_says_finish_is_unbuilt():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["name"] == "Finish"]
    assert rows and all(r["engine_status"] != "not" for r in rows)


def test_teleported_under_the_lift_it_launches_raises_the_banner_and_ends_the_section(
    level,
):
    state, floor_y = _under_the_lift(level)
    assert 0 < floor_y - LIFT[1] < 120, (
        "the floor under the lift is inside the launch zone"
    )
    lift = state.entities.finishes[0]
    state.has_next = True  # the Finish ends the section even with a next sub-level
    jingles = 0
    for tick in range(500):
        state.tick(UP if tick == 0 else IDLE)
        jingles += sum(e.id == SND_JINGLE_LEVELEND for e in state.sounds)
        state.sounds.clear()
        if tick == 50:  # a mid-rise frame goes through the whole draw chain
            frame = render_tiles(level, state)
            assert (frame.width, frame.height) == (state.view_w, 240)
        if state.section_end:
            break
    assert lift.launched and lift.launch_tick == 0
    assert lift.banner_tick > 0 and jingles == 1
    assert state.complete and state.section_end and not state.advance_due
    assert state.level_over and not state.ending
    assert state.tick_count - lift.banner_tick == 184
    assert "section end tick" in finish_report(state)


def test_the_music_stops_at_the_section_end(level):
    class Player:
        def __init__(self):
            self.stops = 0

        def stop(self):
            self.stops += 1

        def set_level(self, byte):
            pass

        def close(self):
            pass

    state, _ = _under_the_lift(level)
    player = Player()
    director = music.MusicDirector(player)
    for tick in range(500):
        state.tick(UP if tick == 0 else IDLE)
        director.update(state)
        state.sounds.clear()
        if state.section_end:
            break
    assert state.section_end and player.stops == 1 and director.exit_counter == 0
