"""FL110 against the user's install: the steep touchdown on 0.2's long log (§2.51.b-c).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; nothing from the game is stored.  The
scene is the maintainer's: standing on the 45 degree run of 0.2 (steep cells (156, 25)-(167, 36)),
Left + Jump held.  The original slides down at once after the touchdown; the engine used to
climb about 55 px more (§2.51.c).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_the_hero_does_not_climb_the_log_after_a_jump_lands_on_it() -> None:
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    level = load_level(world, playfield=2, backdrop_planes=(11, 12, 13))
    feet_x = 164 * 16 + 8  # on the run, steep cell 164
    feet_y = level.floor_probe(feet_x, (25 + 164 - 156 + 1) * 16)[0]  # the run's row at that column
    state = new_game_state(level)
    hero = state.player
    hero.x, hero.y = feet_x - hero.width / 2.0, float(feet_y - hero.height)
    hero.vx = hero.vy = 0.0
    hero.on_ground, hero.jump_hold = True, -1
    state.camera = CameraRig.snap(level, hero, state.view_w)
    state.hurt_timer = 0
    state.tick(Input())  # settle the latch
    key = Input(left=True, jump=True)
    touchdown_y = None
    airborne = False
    after: list[float] = []
    for _ in range(140):
        state.tick(key)
        if not hero.on_ground:
            airborne = True
        elif airborne and touchdown_y is None:
            touchdown_y = hero.y + hero.height
            assert hero.vx > 0.0, "touchdown must leave the 1/65536 downhill nudge, not -3.0"
        if touchdown_y is not None:
            after.append(hero.y + hero.height)
            if len(after) == 30:
                break
    assert touchdown_y is not None, "the scripted jump never came back down onto the log"
    # Higher on screen = smaller y.  Before FL110 the hero climbed ~55 px more.
    assert min(after) >= touchdown_y - 2.0
    assert after[-1] > touchdown_y
