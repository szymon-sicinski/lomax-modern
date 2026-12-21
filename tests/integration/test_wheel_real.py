"""S0-18: the weapon wheel on the real level 0.0 with the executable's real sine table.

Opt-in (``LOMAX_GAME_DIR``), read-only.  The numbers are the integers of
``docs/file-formats.md`` §2.43.j (hero-relative offsets, selection 1); nothing read from the game
is stored.  The rows that depend on table entries beyond the six rest points (T+1, T+15, T+29)
are asserted here only.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import select_clip
from lomax_modern.engine.wheel import ICON_CLIPS
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

TAB, IDLE = Input(select=True), Input()

# §2.43.j, hero-relative (x - hero x, y - hero y), EINS ZWEI DREI VIER FUNF SECH.
RING = {
    1: [(-1, -20), (0, -21), (1, -20), (1, -20), (0, -19), (-1, -20)],
    15: [(9, -37), (19, -20), (9, -4), (-9, -3), (-19, -20), (-9, -36)],
    29: [(34, -5), (4, 17), (-30, 2), (-34, -35), (-4, -57), (30, -42)],
    30: [(34, -1), (0, 19), (-33, -1), (-34, -39), (0, -59), (33, -39)],
}


def _grounded_state():
    resolved = resolve_level(read_section_table(Path(GAME_DIR) / "LOMAX.EXE"), 0, 0)
    level = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    assert level.wheel_sine is not None and len(level.wheel_sine) == 1024
    state = new_game_state(level)
    for _ in range(600):
        state.tick(IDLE)
        if state.player.on_ground and state.hurt_timer == 0 and state.death_timer == 0:
            break
    assert state.player.on_ground
    state.sounds.clear()
    return state


def _offsets(state):
    wheel = state.wheel
    return [(i.x - wheel.cx, i.y - (wheel.cy + 20)) for i in wheel.ring_positions()]


def _sound_ids(state):
    return [e.id for e in state.sounds if e.id in (0x17, 0x18, 0x41)]


def test_the_ring_numbers_of_the_spec_with_the_real_table() -> None:
    state = _grounded_state()
    state.tick(TAB)  # T
    assert state.wheel is not None and state.weapon_select == 1
    assert (state.wheel.radius, state.wheel.angle) == (0, 300)
    assert set(_offsets(state)) == {(0, -20)}

    for k in range(1, 31):
        state.tick(IDLE)
        assert state.wheel.radius == 2 * k
        if k in RING:
            assert _offsets(state) == RING[k], f"T+{k}"
    assert [i.front for i in state.wheel.ring_positions()] == [False] * 4 + [
        True,
        False,
    ]
    assert ICON_CLIPS[4] == "FUNF"
    assert _sound_ids(state) == [0x17]


def test_open_turn_right_then_left_and_close() -> None:
    state = _grounded_state()
    state.tick(TAB)  # T
    for _ in range(30):
        state.tick(IDLE)
    state.tick(Input(right=True))  # T+31: the first step (Right: selection 1 -> 0)
    assert state.weapon_select == 0 and state.wheel.turn == -14
    assert (state.wheel.angle) == (300 + 180 + 4) % 360  # 124
    for _ in range(14):
        state.tick(IDLE)
    state.tick(Input(left=True))  # T+46: Left: 0 -> 1
    assert state.weapon_select == 1
    for _ in range(13):
        state.tick(IDLE)
    close_tick = state.tick_count
    state.tick(TAB)  # C: Select pressed again
    assert state.wheel.radius == 56
    while state.wheel is not None:
        state.tick(IDLE)

    assert state.tick_count - 1 == close_tick + 28  # released in C + 28
    assert _sound_ids(state) == [0x17, 0x41, 0x41, 0x18]
    assert select_clip(state.player)[0] != "WAHL"
    assert state.weapon_select == 1
