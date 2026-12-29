"""LV-09 against a real install (opt-in): every real ``Flower`` placement of 1.2 runs 120 ticks
without an exception and nothing of 1.2 but the ``Foreground`` is missing.  Set ``LOMAX_GAME_DIR``
to run.  Read-only; asserts integers only."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.entities import Input

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: from the committed census: 13 normal + 3 frail flowers in 1.2 (playfield plane 5)
N_FLOWERS, N_FRAIL = 16, 3


def _level():
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD",
        playfield=5,
        backdrop_planes=(14, 15, 16),
    )


def test_every_real_flower_of_1_2_runs_120_ticks() -> None:
    level = _level()
    state = new_game_state(level)
    flowers = state.entities.flowers
    assert len(flowers) == N_FLOWERS and sum(f.frail for f in flowers) == N_FRAIL
    for f in flowers:  # force every placement live (the wake windows are tested)
        f.spawned = True
    for _ in range(120):
        state.tick(Input())
    for f in flowers:
        px, py = f.pivot
        assert (
            abs(f.x - px) <= f.p0 and py - f.p0 <= f.y <= py
        )  # on the arc over the pivot
        assert f.box[0] < 0 < f.box[2]  # a box read from the record's STAY clip
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Flow" for e in level.placement_report.missing)
    assert len(level.flower_art) == N_FLOWERS
