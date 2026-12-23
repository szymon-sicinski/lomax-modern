"""LV-08 against a real install (opt-in): every real ``Swing`` / ``Spikes`` placement of 1.1 and 1.2
runs 120 ticks without an exception, and a free ``Swing`` follows the known answers K1 / K2 of
docs/file-formats.md §2.56.h.  Set ``LOMAX_GAME_DIR`` to run.  Read-only; asserts integers only.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.entities import Input
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from lomax_modern.engine.swing import update_swing

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: (level, playfield plane, backdrop planes, swings, strips) from the committed census
LEVELS = {"1.1": (4, (14, 15, 16), 3, 0), "1.2": (5, (14, 15, 16), 6, 15)}


def _level(level_id: str):
    plane, backdrop, *_ = LEVELS[level_id]
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD",
        playfield=plane,
        backdrop_planes=backdrop,
    )


@pytest.mark.parametrize("level_id", ["1.1", "1.2"])
def test_every_real_swing_and_strip_runs_120_ticks(level_id: str) -> None:
    level = _level(level_id)
    _, _, n_swings, n_spikes = LEVELS[level_id]
    state = new_game_state(level)
    assert (
        len(state.entities.swings) == n_swings
        and len(state.entities.spikes) == n_spikes
    )
    for s in (
        state.entities.swings
    ):  # force every placement live (the wake windows are tested)
        s.spawned = True
    for _ in range(120):
        state.tick(Input())
    for s in state.entities.swings:
        px, py = s.pivot
        assert (
            abs(s.x - px) <= s.p0 and py <= s.y <= py + s.p0
        )  # on the arc under the pivot
    assert level.placement_report is not None
    assert not any(
        (e.name or "")[:4] in ("Swin", "Spik") for e in level.placement_report.missing
    )


def test_a_free_real_swing_equals_k1_and_k2() -> None:
    known = {
        "1.1": {
            1: (3148, 351),
            20: (3184, 344),
            31: (3192, 340),
            71: (3146, 352),
            142: (3146, 352),
        },
        "1.2": {1: (2529, 628), 20: (2551, 624), 53: (2528, 629), 106: (2528, 629)},
    }
    first = {"1.1": (3146, 352), "1.2": (2528, 629)}
    for level_id, ticks in known.items():
        state = new_game_state(_level(level_id))
        s = next(
            s
            for s in state.entities.swings
            if (s.place_x, s.place_y) == first[level_id]
        )
        s.spawned = True
        support = state.support = ObjectSupport()
        state.player.x = -5000.0  # no hero
        for tick in range(1, max(ticks) + 1):
            begin_pass(support, state)
            update_swing(state, support, s)
            if tick in ticks:
                assert (s.x, s.y) == ticks[tick], (level_id, tick)
