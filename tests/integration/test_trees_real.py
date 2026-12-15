"""S0-07 against the user's install: the Loose and Falling trees of 0.1 / 0.2 (§2.40.b, §2.40.g).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted below is a
number of the document (placement table, clip boxes), none is game data, and no pixel is
stored or compared (the frame test counts layers).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import art
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.hits import _spawn_placement
from lomax_modern.engine.render import camera, render_tiles
from lomax_modern.engine.sound import SND_TREECRK1
from lomax_modern.engine.state import CameraRig, _feet
from lomax_modern.engine.trees import (
    FALL_VEL,
    UPRIGHT_ANGLE,
    tree_draw_sprites,
    trees_report,
)

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()
RIGHT = Input(right=True)
PLANES = {"0.0": (0, (11, 12, 13)), "0.1": (1, (11, 12, 13)), "0.2": (2, (11, 12, 13))}
#: §2.40.g: (placement index, x, y, flags, p0 as s16)
LOOSE = {
    "0.1": [
        (52, 5092, 402, 0x100, 48),
        (53, 5427, 471, 0x100, 64),
        (54, 5789, 411, 0x100, 48),
        (61, 5144, 411, 0x101, 64),
        (62, 5543, 470, 0x101, 64),
        (63, 5519, 354, 0x101, 64),
        (67, 5771, 291, 0x100, 48),
    ],
    "0.2": [
        (30, 353, 255, 0x100, 64),
        (31, 113, 316, 0x101, 64),
        (32, 358, 375, 0x100, 64),
        (33, 109, 438, 0x101, 64),
        (34, 359, 498, 0x100, 64),
        (99, 4706, 296, 0x2100, 64),
    ],
}
FALLING = [
    (45, 2243, 624, 0x100, 45),
    (47, 2204, 464, 0x101, 60),
    (53, 2149, 272, 0x100, -45),
    (73, 2995, 352, 0x100, 0),
]
#: §2.40.b: the clip boxes of NMY records 25, 26 and 27
TREE_BOX_FALLING = (-7, -120, 3, -1)
LINK_BOX = (-118, -5, 13, 11)
RECH_BOX = (-14, -6, 123, 36)
LOOSE_BOX = {0: (-127, -1, 0, 7), 1: (0, -1, 127, 7)}  # by flags & 1


def _s16(value: int) -> int:
    return value - 0x10000 if value >= 0x8000 else value


def _level(level_id: str):
    playfield, backdrop = PLANES[level_id]
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=playfield, backdrop_planes=backdrop)


@pytest.fixture(scope="module")
def levels():
    return {lid: _level(lid) for lid in PLANES}


def _trees(level, prefix):
    return [(i, e) for i, e in enumerate(level.gnmy) if (e.name or "")[:4] == prefix]


@pytest.mark.parametrize("level_id", ["0.1", "0.2"])
def test_loose_placements_decode_to_the_documented_table(levels, level_id):
    level = levels[level_id]
    got = [(i, e.x, e.y, e.flags, _s16(e.params[0])) for i, e in _trees(level, "Loos")]
    assert got == LOOSE[level_id]
    assert len(got) == (7 if level_id == "0.1" else 6)
    for i, _x, _y, flags, _p0 in got:
        art_ = level.tree_art[i]
        assert art_.boxes == {"TREE": LOOSE_BOX[flags & 1]}  # §2.40.b: record 26 / 27
        assert art_.layers and all(
            0 <= lay.palette_slot < art.PALETTE_SLOT_COUNT for lay in art_.layers
        )


def test_falling_placements_decode_to_the_documented_table(levels):
    level = levels["0.2"]
    got = [(i, e.x, e.y, e.flags, _s16(e.params[0])) for i, e in _trees(level, "Fall")]
    assert got == FALLING
    for i, *_ in got:
        art_ = level.tree_art[i]
        assert art_.boxes == {
            "TREE": TREE_BOX_FALLING,
            "LINK": LINK_BOX,
            "RECH": RECH_BOX,
        }
        assert art_.layers
    assert _trees(levels["0.1"], "Fall") == []


def test_section_0_0_has_no_tree(levels):
    level = levels["0.0"]
    state = new_game_state(level)
    assert level.tree_art == {} and trees_report(state) == ""


def test_every_tree_placement_is_a_live_tree_and_counted_drawn(levels):
    for level_id, loose in (("0.1", 7), ("0.2", 6)):
        level = levels[level_id]
        state = new_game_state(level)
        assert len(state.entities.loose_trees) == loose
        assert len(state.entities.falling_trees) == (4 if level_id == "0.2" else 0)
        missing = {e.name for e in level.placement_report.missing}
        assert not missing & {"Loose tree", "Falling tree"}


def _put_hero(state, feet_x: float, feet_y: float) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, feet_y - p.height
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    state.hurt_timer = 0


@pytest.mark.parametrize(("level_id", "index"), [("0.1", 52), ("0.2", 31), ("0.2", 30)])
def test_the_hero_on_a_real_loose_tree_for_120_ticks(levels, level_id, index):
    level = levels[level_id]
    state = new_game_state(level)
    tree = next(t for t in state.entities.loose_trees if t.gnmy_index == index)
    _spawn_placement(state, index)
    tree.spawned = True
    relx = -60 if tree.dir else 60  # on the bough, 60 px from the hinge (§2.40.h)
    _put_hero(state, tree.x + relx, tree.y + tree.box[1] - 1)
    for _ in range(120):
        state.tick(IDLE)
    assert tree.spawned
    assert tree.rides > 0, "the bough never carried the hero"
    assert tree.s != 0 and (tree.s < 0) == bool(tree.dir)  # sags toward its free end
    assert any(e.id == SND_TREECRK1 for e in state.sounds)
    assert trees_report(state).startswith("trees:")


@pytest.mark.parametrize("index", [45, 53, 73])
def test_the_hero_pushing_a_real_falling_tree_is_stopped_and_leans_it(levels, index):
    """From the left (``vx > 0``): stopped at E.x - 23, the trunk leans and, kept pushing, falls.

    #47 (flag 1, on a ledge) has no floor within 60 px to its left in the real map, so the
    walk-in is not exercised there; its placement and boxes are pinned above.
    """
    level = levels["0.2"]
    state = new_game_state(level)
    tree = next(t for t in state.entities.falling_trees if t.gnmy_index == index)
    _spawn_placement(state, index)
    tree.spawned = True
    _put_hero(state, tree.x - 60, tree.y)
    for _ in range(40):
        state.tick(RIGHT)
    assert (
        _feet(state.player)[0] == tree.x - 23
    )  # stopped 23 px left of the origin (§2.40.c)
    assert state.support.pushed is tree
    assert 0 < tree.vel < FALL_VEL and tree.angle < UPRIGHT_ANGLE  # the trunk leans
    for _ in range(80):
        state.tick(RIGHT)
    assert tree.spawned and tree.vel >= FALL_VEL  # stage 2 began (§2.40.e)
    assert tree.angle < UPRIGHT_ANGLE


def test_the_first_screen_of_0_2_draws_its_boughs(levels):
    level = levels["0.2"]
    state = new_game_state(level)
    cam_x, cam_y = camera(level, state.player, state.view_w, 240, state.camera)
    for tree in state.entities.loose_trees:
        _spawn_placement(state, tree.gnmy_index)
    sprites = tree_draw_sprites(level, state, level.placed_sprites, cam_y)
    layers = [s for s in sprites if s.pivot != (0, 0) or s.rot]
    live = [t for t in state.entities.loose_trees if t.spawned]
    assert live, "no bough of the first screen spawned"
    expected = sum(len(level.tree_art[t.gnmy_index].layers) for t in live)
    assert len(layers) == expected
    on_screen = [s for s in layers if cam_x - 200 < s.x < cam_x + state.view_w + 200]
    assert on_screen
    frame = render_tiles(level, state)  # no exception through the whole chain
    assert (frame.width, frame.height) == (state.view_w, 240)
    print(f"tree layers drawn: {len(layers)}, near the first screen: {len(on_screen)}")
