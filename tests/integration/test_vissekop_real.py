"""S0-11 against the user's install: the five ``Vissekop`` of 0.2 (§2.41.c, §2.41.i).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted is a number of
the document, none is game data.  The hero is *teleported* next to a placement (as in
``test_water_real.py``): the walk there is not scripted.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.vissekop import new_vissekops, vissekop_report

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

XS = [2878, 3028, 3576, 4249, 4480]  # §2.41.c
ENTITY_Y = 695
SURFACE = 669


@pytest.fixture(scope="module")
def level():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=2, backdrop_planes=(11, 12, 13))


def _near(level, x: int, *, feet: float, view_w: int = 320):
    state = new_game_state(level, view_w=view_w)
    p = state.player
    p.x, p.y = x - p.width / 2.0, feet - p.height
    p.vx = p.vy = 0.0
    p.on_ground = False
    state.hurt_timer = 0
    state.camera = CameraRig.snap(level, p, state.view_w)
    return state


def test_five_placements_decode_to_the_documented_x_list(level) -> None:
    fish = [e for e in level.gnmy if e.name == "Vissekop"]
    assert sorted(e.x for e in fish) == XS
    made = new_vissekops(level)
    assert sorted(v.x for v in made) == XS
    assert {v.y for v in made} == {
        ENTITY_Y
    }  # surface + 26, whatever the placement's y says


def test_the_vis_clip_resolves_to_the_documented_box_and_poses(level) -> None:
    art = level.vissekop_art
    assert art is not None
    assert art.box == (-19, -27, 16, -3)
    assert len(art.vis.poses) == 5
    assert art.bub is not None and len(art.bub.poses) == 5
    assert art.spl4 is not None and len(art.spl4.poses) == 8
    assert all(lay.palette_slot is not None for pose in art.vis.poses for lay in pose)


def test_run_300_ticks_near_a_placement(level) -> None:
    state = _near(level, XS[0], feet=ENTITY_Y - 27 - 30.0)
    first = state.entities.vissekops[0]
    for _ in range(300):
        state.tick(Input())
    assert state.hurt_timer == 0  # the fish never hurts
    assert first.spawned and first.triggers <= 1
    assert (first.x, first.y) != (first.place_x, ENTITY_Y), "the fish moved"
    assert "vissekop:" in vissekop_report(state)


def test_a_frame_with_a_fish_renders(level) -> None:
    state = _near(level, XS[0], feet=ENTITY_Y - 27 - 30.0)
    for _ in range(10):
        state.tick(Input())
    assert any(v.spawned for v in state.entities.vissekops)
    assert len(render_tiles(level, state).pixels) > 0
