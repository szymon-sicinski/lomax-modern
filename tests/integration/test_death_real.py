"""FIX-X on a real install: a death before the ``Revive`` of 0.0 / 0.1 / 0.2 and the music.

Integers only; nothing of the game is stored.  Skipped without ``LOMAX_GAME_DIR``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.contact import DEATH_HURT_TIMER, DEATH_TIMER
from lomax_modern.engine.entry import fast_forward_entry
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import begin_walk_in
from lomax_modern.exe_tables import read_section_table
from lomax_modern.music import MusicDirector

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


class _Player:
    """A recording stand-in for the CD player (no audio device)."""

    def __init__(self) -> None:
        self.level_byte = 255
        self.events: list[tuple] = []

    def play(self, track: int, loop: bool = True) -> bool:
        self.events.append(("play", track))
        return True

    def stop(self) -> None:
        self.events.append(("stop",))

    def set_level(self, byte: int) -> None:
        self.level_byte = byte

    def pause(self) -> None: ...

    def resume(self) -> None: ...

    def close(self) -> None: ...


def _state(sublevel: int):
    table = read_section_table(Path(GAME_DIR) / "LOMAX.EXE")
    resolved = resolve_level(table, 0, sublevel)
    level = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    state = new_game_state(level, entry=sublevel == 0)
    if sublevel == 0:
        fast_forward_entry(state)
    else:
        begin_walk_in(state)  # the walk-in of §2.38.c, as after an Exit
    for _ in range(200):
        state.tick(Input())
    assert state.entities.touched_revive is None
    return level, state


def _kill(state, kind: str) -> None:
    if kind == "pit":
        state.player.y = float(state.level.plane.height_cells * 16 + 300)
        state.player.on_ground, state.player.vy = False, 6.0
    else:
        state.death_timer, state.hurt_timer, state.hurt_by = DEATH_TIMER, DEATH_HURT_TIMER, 0
        state.player.vy, state.player.on_ground = -4.0, False


@pytest.mark.parametrize("kind", ["contact", "pit"])
@pytest.mark.parametrize("sublevel", [0, 1, 2])
def test_death_before_the_revive_returns_to_the_start_and_keeps_the_music(
    sublevel: int, kind: str
) -> None:
    level, state = _state(sublevel)
    start_x, floor = state.entry.respawn_point
    player = _Player()
    director = MusicDirector(player)
    director.build(level)
    lives = state.lives
    _kill(state, kind)
    for _ in range(900):  # the loop completes: no hang on any of the three sub-levels
        state.tick(Input())
        director.update(state)
        state.sounds.clear()
        assert player.level_byte == 255
    assert state.lives == lives - 1 and state.rebuilds and state.death_timer == 0
    assert int(state.player.x + state.player.width / 2) == start_x
    assert state.player.y + state.player.height == floor
    assert [e for e in player.events if e[0] != "play"] == []  # never stopped
    assert len([e for e in player.events if e[0] == "play"]) == 1  # never restarted
