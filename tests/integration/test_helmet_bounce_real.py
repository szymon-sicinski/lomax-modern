"""FL95 against a real installation (opt-in, read-only): a helmet that hits returns (§2.46.a/b).

Numbers only; no frame or pixel of game data is stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.helmet import Projectile
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def _state():
    path = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    if not path.is_file():
        pytest.skip("MEDIEVAL.WLD not present in this install")
    return new_game_state(load_level(path, playfield=0))


def _run_until_caught(state, limit=400):
    clips = []
    for _ in range(limit):
        state.tick(Input())
        if state.projectile is not None:
            clips.append(state.projectile.clip)
        if state.helmet and state.projectile is None:
            return clips
    return clips


def test_a_helmet_thrown_at_a_real_henchlemming_returns() -> None:
    state = _state()
    enemy = state.entities.enemies[0]  # (701, 542) in 0.0
    floor = state.level.floor_probe(enemy.place_x - 120, enemy.place_y, 4)
    assert floor is not None
    state.player.x = enemy.place_x - 120 - 6
    state.player.y = floor[0] - 14
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)
    for _ in range(10):
        state.tick(Input())
    state.helmet = True  # the plain throw needs only the worn helmet (§2.14.d)
    clips = []
    for tick in range(400):
        state.tick(Input(throw=(tick == 0)))
        if state.projectile is not None:
            clips.append(state.projectile.clip)
        elif clips and state.helmet:
            break
    assert enemy.killed and "ZWEI" in clips
    assert state.helmet and state.projectile is None  # caught again, not lost


def test_a_helmet_thrown_at_a_real_moneybag_returns() -> None:
    state = _state()
    bag = state.entities.moneybags[0]  # (2104, 304) in 0.0
    state.player.x, state.player.y = bag.x - 70, bag.y
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)
    state.helmet, state.helmet_flying = False, True
    state.projectile = Projectile(
        x=bag.x - 40.0, y=bag.y + 20.0, vx=5.0, vy=0.0, facing=1
    )
    clips = _run_until_caught(state)
    assert "ZWEI" in clips, clips[:5]
    assert state.helmet and state.projectile is None
