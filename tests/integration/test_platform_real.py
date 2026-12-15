"""S0-05 against the user's install: the four Mega platforms of section 0 (§2.39.h).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number is derived at run time
and nothing from the game is stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import art
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.hits import _spawn_placement
from lomax_modern.engine.megaplatform import init_mega, megas_report
from lomax_modern.engine.state import CameraRig, _feet
from tests.fixtures.mega import Sim, make

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()
#: §2.39.h: level -> [(placement index, x, y, flags, (p0..p4))]
PLACEMENTS = {
    "0.1": [
        (40, 2407, 436, 0x6, (0, 0, 0, 50, 64)),
        (41, 2624, 435, 0x3, (0, 80, 0, 8, 64)),
        (42, 2877, 459, 0x3, (80, 0, 8, 0, 64)),
    ],
    "0.2": [(89, 4110, 659, 0x2205, (0, 0, 0, 50, 0))],
}
#: (plane of the playfield, backdrop planes) per sub-level, as in the census
PLANES = {"0.0": (0, (11, 12, 13)), "0.1": (1, (11, 12, 13)), "0.2": (2, (11, 12, 13))}
#: §2.39.h "real table": hero on tick 1 only
REAL_ONCE = dict(
    zip(
        (1, 2, 3, 4, 5, 8, 16, 32, 33, 34, 35, 48, 60, 64, 65, 66, 70, 75, 76),
        (0, 0, 1, 3, 5, 11, 25, 39, 39, 40, 39, 30, 11, 6, 5, 4, 2, 1, 0),
        strict=True,
    )
)
REAL_STAY = {3: 1, 4: 3, 5: 5, 8: 11, 16: 25, 32: 39, 34: 40, 64: 3, 66: 0, 96: -39}
REAL_STAY |= {98: -40, 128: -3, 129: -2, 130: 0, 131: 1, 160: 39, 192: 3, 258: 0}


def _level(level_id: str):
    playfield, backdrop = PLANES[level_id]
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=playfield, backdrop_planes=backdrop)


@pytest.fixture(scope="module")
def levels():
    return {lid: _level(lid) for lid in PLANES}


@pytest.mark.parametrize("level_id", ["0.1", "0.2"])
def test_placements_decode_to_the_documented_table(levels, level_id: str) -> None:
    level = levels[level_id]
    megas = [(i, e) for i, e in enumerate(level.gnmy) if (e.name or "")[:4] == "Mega"]
    got = [(i, e.x, e.y, e.flags, tuple(e.params)) for i, e in megas]
    assert got == PLACEMENTS[level_id]
    for i, entry in megas:
        art_ = level.mega_art[i]
        assert art_.box == (-32, -48, 30, -7)  # record 23's MAIN box
        assert art_.main and all(
            0 <= lay.palette_slot < art.PALETTE_SLOT_COUNT for lay in art_.main
        )
        assert art_.w_a & 0xF == 3  # the wobble and 0x400000 never apply (§2.39.g)
        assert art_.part  # record 23 has a PART clip; the column draws when p4 > 0
    assert level.sine_table is not None and len(level.sine_table) == 1024


def test_the_sine_table_is_what_the_document_measures(levels) -> None:
    table = levels["0.1"].sine_table
    assert table[0] == table[512] == 0 and table[256] == 16384 and table[768] == -16384
    assert max(abs(v) for v in table) < 16384 + 64


def test_section_0_0_has_no_mega_platform(levels) -> None:
    level = levels["0.0"]
    state = new_game_state(level)
    assert level.mega_art == {} and state.entities.megas == []
    assert megas_report(state) == ""
    assert level.sine_table is None  # not even read


@pytest.mark.parametrize(
    ("level_id", "index"), [("0.1", 40), ("0.1", 41), ("0.1", 42), ("0.2", 89)]
)
def test_the_hero_stands_on_each_real_platform_for_120_ticks(
    levels, level_id, index
) -> None:
    level = levels[level_id]
    state = new_game_state(level)
    m = next(m for m in state.entities.megas if m.gnmy_index == index)
    _spawn_placement(state, index)  # the Generator hook inits and spawns (0.2's is one)
    m.spawned = True
    p = state.player
    p.x, p.y = m.x - p.width / 2.0, float(m.y + m.box[1] - p.height)
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(level, p, state.view_w)
    state.hurt_timer = 0
    for t in range(120):
        state.tick(IDLE)
        assert m.spawned, t
        assert p.on_ground and _feet(p)[1] == m.y + m.box[1], (t, _feet(p), m.y)
        assert state.support.rider is m
    if m.sink:
        assert m.y > m.origin_y  # the sink platform keeps following the hero down
    assert "megas: " in megas_report(state)


@pytest.mark.parametrize("index", [41, 42])
def test_real_table_series_for_placements_41_and_42(levels, index: int) -> None:
    level = levels["0.1"]
    entry = level.gnmy[index]
    axis = 1 if index == 41 else 0

    def sim():
        m = make(
            entry.x,
            entry.y,
            entry.flags,
            tuple(entry.params),
            w_a=level.mega_art[index].w_a,
        )
        m.box = level.mega_art[index].box
        init_mega(m)
        m.spawned = True
        return Sim(m, level.sine_table)

    once = sim()
    series = once.run(80, lambda t: t == 1)
    assert {t: series[t][axis] for t in REAL_ONCE} == REAL_ONCE
    assert not once.m.running  # the stop at tick 78
    assert max(abs(series[t][axis] - series[t - 1][axis]) for t in range(2, 80)) <= 2
    stay = sim()
    series = stay.run(300, lambda t: True)
    assert {t: series[t][axis] for t in REAL_STAY} == REAL_STAY
