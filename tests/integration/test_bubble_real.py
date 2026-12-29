"""S0-20 part B: the bubble in the real level 0.2 (``docs/file-formats.md`` §2.45).

Opt-in (``LOMAX_GAME_DIR``), read-only; only integers are asserted, nothing read from the game
is stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import _feet
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

PRESS = Input(weapon=True)
IDLE = Input()


def _state():
    resolved = resolve_level(read_section_table(Path(GAME_DIR) / "LOMAX.EXE"), 0, 2)
    level = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    state = new_game_state(level)
    state.weapon_select = 4
    state.weapon_counts[4] = 5
    return state


def _use_until_bubble(state) -> None:
    state.tick(PRESS)
    for _ in range(40):
        if state.bubbles:
            return
        state.tick(IDLE)


def test_the_use_makes_a_bubble_after_the_0x480_tick_and_it_runs_120_ticks() -> None:
    state = _state()
    state.tick(IDLE)  # settle
    count = state.weapon_counts[4]
    state.tick(PRESS)
    assert state.weapon_counts[4] == count - 1
    for k in range(1, 20):
        state.tick(IDLE)
        if state.bubbles:
            break
        assert k < 19, "no bubble 19 ticks after the use (spawn is at U+18)"
    assert len(state.bubbles) == 1
    for _ in range(120):
        state.tick(IDLE)
        assert len(state.bubbles) == 1  # 600 ticks of life
        assert state.bubbles[0].cls == 3


def test_the_hero_stands_on_the_bubble_when_dropped_onto_it() -> None:
    state = _state()
    state.tick(IDLE)
    _use_until_bubble(state)
    (b,) = state.bubbles
    for _ in range(30):  # let the hop land and the hero walk off nothing: stand still
        state.tick(IDLE)
    p = state.player
    p.x = b.x - p.width / 2  # centred over the bubble, a few px above its surface
    p.y = (b.y - 2) - 12 - p.height
    p.vx = p.vy = 0.0
    p.on_ground = False
    for _ in range(40):
        state.tick(IDLE)
    (b,) = state.bubbles
    fx, fy = _feet(p)
    assert p.on_ground
    assert abs(fx - b.x) <= 1
    assert abs(fy - (b.y - 2)) <= 1  # the surface at relx 0 is y - 2 (pose 0 and the tilt term 0..)
