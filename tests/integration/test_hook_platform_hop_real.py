"""The up hook from platform to platform, every such place on the real levels (opt-in).

The places were found by a sweep of every pair of ``Mega platform``s in the levels that hold
up-hook anchors (3.0, 3.1, 4.0, 9.1 and bonus 21.2 / 21.4; 21.4 has none).  The hero is put
on the lower platform, waits for the anchor to be overhead, uses the weapon by input and
steers toward the anchor in the air.  Read-only; only integers are asserted.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import CameraRig, _feet
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: (section, sub-level, lower platform, anchor, hero x from the lower platform's x)
PLACES = [
    (3, 0, 0, 10, 21),
    (3, 0, 0, 12, -23),
    (3, 0, 1, 11, 22),
    (3, 0, 10, 13, 0),
    (3, 0, 11, 13, 0),
    (3, 0, 12, 13, 0),
    (3, 1, 0, 1, -21),
    (3, 1, 1, 2, -8),
    (4, 0, 2, 3, 0),
    (4, 0, 2, 4, 0),
    (4, 0, 3, 4, 0),
    (9, 1, 0, 1, 0),
    (21, 2, 2, 4, 0),
    (21, 2, 3, 5, 0),
    (21, 2, 7, 9, -21),
    (21, 2, 8, 10, 30),
]


@cache
def _level(section: int, sublevel: int):
    resolved = resolve_level(
        read_section_table(Path(GAME_DIR) / "LOMAX.EXE"), section, sublevel
    )
    return load_level(
        Path(GAME_DIR) / "WORLDS" / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
    )


def _tick(state, inp: Input | None = None) -> None:
    state.death_timer = state.hurt_timer = 0  # enemies near a spot are not the subject
    state.tick(inp or Input())


@pytest.mark.parametrize(("section", "sublevel", "low", "high", "dx"), PLACES)
def test_hero_ends_standing_on_the_target(
    section: int, sublevel: int, low: int, high: int, dx: int
) -> None:
    level = _level(section, sublevel)
    state = new_game_state(level)
    player = state.player
    source, target = state.entities.megas[low], state.entities.megas[high]
    player.x = source.place_x + dx - player.width / 2
    player.y = source.place_y + source.box[1] - player.height
    player.vx = player.vy = 0.0
    player.on_ground, state.entry = True, None
    state.camera = CameraRig.snap(level, player, state.view_w)
    for _ in range(30):
        _tick(state)

    # the hook head overlaps the anchor's box; a moving anchor is waited for a little longer,
    # because it goes on moving while the chain extends
    reach = target.box[2] + (0 if target.p[0] else 4)
    for _ in range(4000):  # wait, standing, for the anchor to be overhead and in range
        x, y = _feet(player)
        facing = 1 if target.x >= x else -1
        if (
            target.spawned
            and state.support.rider is source
            and player.on_ground
            and 20 < y - target.y < 232
            and abs(target.x - x - facing) <= reach
        ):
            break
        _tick(state)
    else:
        pytest.fail("the anchor never came into reach")

    player.facing = facing
    state.helmet, state.weapon_select, state.weapon_counts[0] = True, 0, 5
    _tick(state, Input(up=True, weapon=True))
    latched, airborne = None, False
    for _ in range(220):
        if player.hook is not None and player.hook.target is not None:
            latched = player.hook.target
        gap = target.x - _feet(player)[0]
        steer = player.hook is None and not player.on_ground and abs(gap) > 12
        _tick(state, Input(right=steer and gap > 0, left=steer and gap < 0))
        if not player.on_ground:
            airborne = True
        elif airborne and player.hook is None:
            break  # the first touchdown

    assert latched is target
    assert player.on_ground and state.support.rider is target
    assert _feet(player)[1] == target.y + target.box[1]
