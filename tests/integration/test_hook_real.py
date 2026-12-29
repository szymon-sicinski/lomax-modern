"""LV-21: selection 0's hook on the real levels 3.0 / 3.1 / 4.0 (opt-in, ``LOMAX_GAME_DIR``).

Read-only; integers only are asserted, nothing read from the game is stored
(``docs/file-formats.md`` §2.60.g, §2.60.l).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, hits, load_level, new_game_state
from lomax_modern.engine.hook import anchors_of, new_poles
from lomax_modern.engine.pot_items import WEAPON, step_pot_items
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


def _state(world: int, level: int):
    resolved = resolve_level(
        read_section_table(Path(GAME_DIR) / "LOMAX.EXE"), world, level
    )
    lvl = load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )
    state = new_game_state(lvl)
    state.death_timer = 0
    return state


@pytest.mark.parametrize(
    ("world", "level", "megas", "poles"), [(3, 0, 15, 4), (3, 1, 3, 6), (4, 0, 5, 0)]
)
def test_anchor_counts(world: int, level: int, megas: int, poles: int) -> None:
    state = _state(world, level)
    live = [m for m in state.entities.megas if m.flag400000]
    assert (len(live), len(new_poles(state.level))) == (megas, poles)
    for m in state.entities.megas:  # the anchor list reads spawned platforms only
        m.spawned = True
    assert len(anchors_of(state)) == megas + poles


def test_pickup_then_use_for_120_ticks() -> None:
    state = _state(3, 0)
    pots = [p for p in state.entities.pots if p.p1 == 5]
    assert pots, "no p1 = 5 pot in 3.0"
    hits._release_pot(state, pots[0])
    (item,) = state.entities.pot_items
    assert item.kind == WEAPON and item.slot == 0
    state.player.x, state.player.vx = -5000.0, 0.0
    for _ in range(45):
        step_pot_items(state)
        state.tick_count += 1
    p = state.player
    p.x, p.y = item.x - p.width / 2, item.y - p.height
    assert _feet(p) == (item.x, item.y)
    step_pot_items(state)
    assert item.taken and state.weapon_counts[0] == 5
    state.weapon_select = 0
    state.helmet = True
    state.tick(Input(weapon=True))
    seen = set()
    for _ in range(120):
        state.tick(Input())
        seen.add((state.player.hook_active, state.player.hook is not None))
    print(
        "hook states seen (active, entity):",
        sorted(seen),
        "count",
        state.weapon_counts[0],
    )
    assert (True, True) in seen or (True, False) in seen
    assert state.weapon_counts[0] in (4, 5)
