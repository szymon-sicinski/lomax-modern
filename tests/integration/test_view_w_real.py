"""FL75 (B4): every real level runs at a 426-px request, fitted to its plane (opt-in, read-only).

Numbers only; no frames or pixels are compared or stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.sections import resolve_level
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

SECTIONS = (0, 1, 2, 3, 4, 5, 14)
REQUESTED = 426
TICKS = 300


def _cases() -> list[tuple[int, int]]:
    if not GAME_DIR or not Path(GAME_DIR).is_dir():
        return []
    table = read_section_table(Path(GAME_DIR) / "LOMAX.EXE")
    return [(s, i) for s in SECTIONS for i in range(len(table.entries[s].sublevels))]


@pytest.mark.parametrize(("section", "sub"), _cases())
def test_level_fits_and_runs_at_426(section: int, sub: int) -> None:
    game = Path(GAME_DIR or "")
    table = read_section_table(game / "LOMAX.EXE")
    r = resolve_level(table, section, sub)
    world = game / "WORLDS" / r.world_file
    if not world.is_file():
        pytest.skip(f"{r.world_file} not present in this install")
    level = load_level(world, playfield=r.playfield, backdrop_planes=r.backdrop)
    state = new_game_state(level, entry=False, view_w=REQUESTED)
    assert state.view_w == min(REQUESTED, level.width_px)
    assert state.requested_view_w == REQUESTED
    for _ in range(TICKS):
        state.tick(Input())
    assert state.view_w == min(REQUESTED, level.width_px)
