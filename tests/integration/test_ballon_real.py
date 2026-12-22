"""S0-13 against the user's install: the ``Ballon`` of 0.1 (§2.42.b-c, §2.42.i).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted is a number of
the document, none is game data.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.ballon import ballon_report, new_ballons
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


@pytest.fixture(scope="module")
def level():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=1, backdrop_planes=(11, 12, 13))


def test_one_spawner_at_the_documented_placement(level) -> None:
    (b,) = new_ballons(level)
    assert (b.place_x, b.place_y, b.flags, b.p0, b.window) == (3880, 255, 0x200, 140, 2)


def test_the_art_resolves_to_the_documented_layers_and_box(level) -> None:
    art = level.ballon_art
    assert art is not None
    assert len(art.ball.poses[0]) == 3  # envelope, small part, bomb in the basket
    assert sorted((lay.width, lay.height, lay.palette_slot) for lay in art.ball.poses[0]) == [
        (16, 11, 1),
        (16, 20, 6),
        (42, 76, 1),
    ]
    assert len(art.bomb.poses) == 1 and len(art.bomb.poses[0]) == 1
    assert (art.bomb.poses[0][0].palette_slot, art.bomb.poses[0][0].dx, art.bomb.poses[0][0].dy) == (6, -6, -12)
    assert art.zwei_box == (-31, -44, 30, 2)
    assert art.zwei is not None and len(art.zwei.poses) == 16


def test_the_census_row_is_handled(level) -> None:
    assert level.placement_report is not None
    assert not level.placement_report.missing


def test_run_near_the_placement_makes_a_balloon_and_renders(level) -> None:
    state = new_game_state(level)
    p = state.player
    p.x, p.y = 3900 - p.width / 2.0, 250.0
    p.vx = p.vy = 0.0
    p.on_ground = False
    state.camera = CameraRig.snap(level, p, state.view_w)
    for _ in range(200):
        state.tick(Input())
    assert sum(b.made for b in state.entities.ballons) >= 1
    assert len(render_tiles(level, state).pixels) > 0
    assert "ballon:" in ballon_report(state)


def test_only_the_bomb_in_the_basket_keeps_the_held_bomb_flag(level) -> None:
    """§2.52.b: BALL keyframe 3 (flags 0x0681, ``& 7`` == 1) is the one conditional layer."""
    art = level.ballon_art
    assert art is not None
    held = [lay for lay in art.ball.poses[0] if lay.flags & 7 == 1]
    assert [(lay.width, lay.height, lay.palette_slot) for lay in held] == [(16, 20, 6)]
    assert [lay.flags for lay in art.ball.poses[0] if lay.flags & 7 != 1] == [0x0100, 0x0100]
