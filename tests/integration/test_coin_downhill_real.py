"""FL109 against the user's install: a coin bouncing on 0.2's long log never climbs it (§2.51.d).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; no game data is asserted or stored:
the scene is the steep ``0xF0`` run of §2.51.c (cells (156, 25)-(167, 36), descends to the right).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.moneybag import Coin, step_moneybags
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

ONE = 65536
RUN_X = (156 * 16, 168 * 16)  # the steep run's columns
PINNED_X = 158 * 16 + 12  # 2540: the surface is at y = x - 2096 = 444


@pytest.fixture(scope="module")
def level():
    return load_level(Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD", playfield=2)


def _bounces(level, vx: float, ticks: int = 150) -> list[tuple[float, float]]:
    state = new_game_state(level)
    state.camera = CameraRig(cam_y_fp=300 << 16, speed_fp=0, cam_x=2400)
    state.death_timer = 1
    state.entities.moneybags = []
    coin = Coin(PINNED_X << 16, 380 << 16, int(vx * ONE), 0, delay=0)
    state.entities.coins = [coin]
    seen = []
    for _ in range(ticks):
        step_moneybags(state)
        state.tick_count += 1
        if coin.vy16 == -5 * ONE:
            seen.append((coin.x16 / ONE, coin.vx16 / ONE))
    return seen


@pytest.mark.parametrize("vx", [-1.375, -0.25, -3.0])
def test_a_coin_thrown_uphill_leaves_the_log_downhill(level, vx: float) -> None:
    seen = [b for b in _bounces(level, vx) if RUN_X[0] <= b[0] < RUN_X[1]]
    assert seen, "the coin never bounced on the steep run"
    xs = [x for x, _vx in seen]
    assert xs == sorted(xs), "the coin climbed back up the run"
    assert all(v > 0 for _x, v in seen), "a bounce on the run kept an uphill vx"


def test_a_coin_with_vx_zero_stays_in_place(level) -> None:
    seen = _bounces(level, 0.0)
    assert len(seen) >= 3 and {b for b in seen} == {(float(PINNED_X), 0.0)}
