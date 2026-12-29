"""The up hook from one platform to another (§2.39.e, §2.60.e).  Synthetic fixtures only.

During the pull the platform below keeps the hero as its rider and keeps claiming him; the
original's airborne landing test (``0x410D42``-``0x410DDA``) still leaves him in the air
until his feet reach that surface, so he is launched from under the upper platform.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.state import _feet
from tests.unit import test_mega_world as M

BOX = (-32, -4, 30, 11)
LOW_Y = 390
GAP = 95  # the upper platform's origin above the lower surface


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    records = M._records
    monkeypatch.setattr(M, "BOX", BOX)
    monkeypatch.setattr(  # W_A & 0xF >= 5 makes a flag-0x10 placement a hook anchor
        M,
        "_records",
        lambda with_part=True: [
            (name, 0x55 if name == "Mega Platform" else w_a, clips)
            for name, w_a, clips in records(with_part)
        ],
    )
    surface = LOW_Y + BOX[1]
    placements = [M._mega(y=LOW_Y), M._mega(y=surface - GAP, flags=0x10)]
    state = M._state(tmp_path, placements, with_part=False)
    player = state.player
    player.x = M.MX - player.width / 2
    player.y = surface - player.height
    for _ in range(30):
        state.tick(Input())
    state.weapon_select, state.weapon_counts[0], state.helmet = 0, 5, True
    assert state.support.rider is state.entities.megas[0]
    return state


def test_up_hook_from_a_platform_lands_on_the_platform_above(state) -> None:
    player = state.player
    low, high = state.entities.megas
    state.tick(Input(up=True, weapon=True))
    pulled = []
    for _ in range(120):
        state.tick(Input())
        if player.hook is not None and player.hook.spd == 0:
            pulled.append((_feet(player)[1], player.on_ground))
    assert state.weapon_counts[0] == 4  # the hook latched
    # pulled straight off the lower platform: 6 px a tick, never set back on it
    assert not any(on_ground for _, on_ground in pulled)
    steps = {a - b for (a, _), (b, _) in itertools.pairwise(pulled)}
    assert steps <= {5, 6} and len(pulled) > 4
    assert state.support.rider is high and player.on_ground
    assert _feet(player)[1] == high.y + BOX[1] < low.y + BOX[1]
