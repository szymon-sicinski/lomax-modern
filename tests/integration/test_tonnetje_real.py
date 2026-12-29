"""LV-06 against the user's install: the ``Tonnetje`` placements of 1.0 / 1.1 / 3.1 (§2.55.b).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; only counts and integers of the
document are asserted, no game byte or pixel is stored or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.tonnetje import tonnetje_report

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()
PLANES = {"1.0": 3, "1.1": 4, "3.1": 7}
#: §2.55.b: (x, y, flags) of every real placement, in list order
BARRELS = {
    "1.0": [(2960, 307, 0), (3233, 195, 0), (5972, 318, 0)],
    "1.1": [(2336, 339, 0), (3910, 293, 0)],
    "3.1": [(726, 736, 0x400)],
}


@pytest.fixture(scope="module")
def levels():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return {
        lid: load_level(world, playfield=plane, backdrop_planes=(14, 15, 16))
        for lid, plane in PLANES.items()
    }


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_the_placements_decode_to_the_documented_table(levels, level_id) -> None:
    barrels = new_game_state(levels[level_id]).entities.tonnetjes
    assert [(t.place_x, t.place_y, t.flags) for t in barrels] == BARRELS[level_id]
    assert [t.depth for t in barrels] == [
        (fl >> 10) & 7 for _x, _y, fl in BARRELS[level_id]
    ]
    assert all(t.window == 0 for t in barrels)  # class 0
    assert all(t.box == (-21, -17, 19, 33) for t in barrels)


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_120_ticks_run_without_an_exception(levels, level_id) -> None:
    state = new_game_state(levels[level_id])
    for _ in range(120):
        state.tick(IDLE)
    assert state.tick_count == 120
    assert tonnetje_report(state).startswith(
        f"tonnetje: {len(BARRELS[level_id])} placements"
    )
