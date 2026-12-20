"""FIX-X: a death on a sub-level before its ``Revive`` and the music through any death.

Synthetic worlds only.  Known answers:

* §2.38.c / §2.38.i item 6: a death in 0.1 / 0.2 with no ``Revive`` touched respawns the hero
  standing at the ``Start``'s x on the floor probe (the trapdoor stays hidden), lives - 1, and
  the sub-level keeps running (no hang: 900 ticks complete, the hero is controllable again);
* §2.34.i (death and respawn, Q79 b): a lost life neither stops nor fades the music.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.contact import DEATH_HURT_TIMER, DEATH_TIMER
from lomax_modern.engine.sequence import begin_walk_in
from tests.unit.test_music_levels import _director, _level
from tests.unit.test_pit_death import pit_y
from tests.unit.test_sequence import _world

START_X = 98
FULL = 255


def _walk_in_state(tmp_path: Path, *, music_p1: int | None = None, flags: int = 0x4000):
    """A fresh 0.1-style state: the walk-in entry, run until the hero has control."""
    path = _world(tmp_path, "B.WLD", START_X, music_p1=music_p1, music_flags=flags)
    state = new_game_state(load_level(path))
    begin_walk_in(state)
    for _ in range(200):
        state.tick(Input())
    assert not state.forced_run and state.entities.touched_revive is None
    return state


def _kill_by_contact(state) -> None:
    state.death_timer, state.hurt_timer = DEATH_TIMER, DEATH_HURT_TIMER
    state.hurt_by = 0
    state.player.vy, state.player.on_ground = -4.0, False


def _kill_by_pit(state) -> None:
    state.player.y = pit_y(state)
    state.player.on_ground = False
    state.player.vy = 6.0


@pytest.mark.parametrize("kill", [_kill_by_contact, _kill_by_pit], ids=["contact", "pit"])
def test_death_before_the_revive_restarts_the_sublevel_at_its_start(tmp_path, kill) -> None:
    state = _walk_in_state(tmp_path)
    floor = state.entry.respawn_point[1]
    lives = state.lives
    kill(state)
    for _ in range(900):  # the loop completes: the run is not stuck anywhere
        state.tick(Input())
    assert state.lives == lives - 1 and state.rebuilds
    assert state.death_timer == 0 and not state.player.hidden and not state.game_over
    assert not state.player.in_water and state.entities.touched_revive is None
    # stood at the Start (x 98, the floor probe) and, 900 ticks on, answers the keys again
    assert int(state.player.x + state.player.width / 2) == START_X
    assert state.player.y + state.player.height == floor
    for _ in range(30):
        state.tick(Input(right=True))
    assert state.player.x + state.player.width / 2 > START_X + 20


@pytest.mark.parametrize("kill", [_kill_by_contact, _kill_by_pit], ids=["contact", "pit"])
def test_death_respawn_snapshot_round_trip(tmp_path, kill) -> None:
    from lomax_modern.engine.state import capture, restore

    state = _walk_in_state(tmp_path)
    kill(state)
    for _ in range(400):
        state.tick(Input())
    assert state.rebuilds
    clone = new_game_state(state.level)
    restore(clone, capture(state))
    for _ in range(60):
        state.tick(Input(right=True))
        clone.tick(Input(right=True))
    assert (clone.player.x, clone.player.y, clone.lives) == (
        state.player.x,
        state.player.y,
        state.lives,
    )


# -- music through a death -------------------------------------------------------------------


@pytest.mark.parametrize("flags", [0x4000, 0x4001], ids=["no-fade", "fade-on-exit"])
@pytest.mark.parametrize("kill", [_kill_by_contact, _kill_by_pit], ids=["contact", "pit"])
def test_a_lost_life_neither_stops_nor_fades_the_music(tmp_path, kill, flags) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, 1, flags))
    (tmp_path / "w").mkdir()
    state = _walk_in_state(tmp_path / "w", music_p1=1, flags=flags)
    director.update(state)
    assert backend.tracks == [2]
    kill(state)
    for _ in range(400):
        state.tick(Input())
        director.update(state)
        state.sounds.clear()
        assert director.player.level_byte == FULL, "the music was faded during a death"
    assert state.rebuilds
    assert backend.log == [("play", 2)]  # no stop, no restart
    assert director.cue == 1
