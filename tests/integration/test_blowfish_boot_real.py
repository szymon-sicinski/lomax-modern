"""LV-06 against the user's install: the ``Blowfish`` and ``Boot`` placements of 1.0 / 1.1 / 3.2
(§2.55.b).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; only counts, names and integers of
the document are asserted, no game byte or pixel is stored or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.blowfish import blowfish_report
from lomax_modern.engine.boot import boot_report

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()
PLANES = {"1.0": 3, "1.1": 4, "3.2": 8}
#: §2.55.b: (x, y, flags) of every real placement, in list order
BOOTS = {
    "1.0": [
        (272, 304, 0),
        (425, 303, 0),
        (5160, 302, 0),
        (5318, 300, 0),
        (5488, 301, 0),
    ],
    "1.1": [],
    "3.2": [],
}
FISH = {
    "1.0": [(498, 341, 0x4000)],
    "1.1": [(400, 420, 0x4400)],
    "3.2": [(423, 639, 0x4000)],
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
    state = new_game_state(levels[level_id])
    ents = state.entities
    assert [(b.place_x, b.place_y, b.flags) for b in ents.boots] == BOOTS[level_id]
    assert [(f.place_x, f.place_y) for f in ents.blowfish] == [
        (x, y) for x, y, _ in FISH[level_id]
    ]
    assert [f.flags58 for f in ents.blowfish] == [
        fl | 0x20 for _x, _y, fl in FISH[level_id]
    ]
    assert [b.phase for b in ents.boots] == [b.place_x & 0x7F for b in ents.boots]


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_120_ticks_run_without_an_exception(levels, level_id) -> None:
    state = new_game_state(levels[level_id])
    for _ in range(120):
        state.tick(IDLE)
    assert state.tick_count == 120
    assert all(
        f.cnt == 120 for f in state.entities.blowfish
    )  # spawned at build, always
    assert blowfish_report(state).startswith(
        f"blowfish: {len(FISH[level_id])} placements"
    )
    if BOOTS[level_id]:
        assert boot_report(state).startswith(f"boot: {len(BOOTS[level_id])} placements")


def test_the_census_lists_only_tonnetje_as_missing_in_1_0(levels) -> None:
    report = levels["1.0"].placement_report
    assert report is not None
    assert {e.name for e in report.missing} == {"Tonnetje"}
    assert len(report.missing) == 3
