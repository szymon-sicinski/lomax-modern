"""FL97 against the user's install: push a real Falling tree on 0.2 until it lands (§2.46.d).

Set ``LOMAX_GAME_DIR`` to run.  Read-only; the numbers asserted are numbers of the document,
no pixel is stored or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.hits import _spawn_placement
from lomax_modern.engine.render import camera, shaken_camera
from lomax_modern.engine.sound import SND_PUSH
from lomax_modern.engine.state import CameraRig, select_clip
from lomax_modern.engine.trees import FALL_VEL

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

RIGHT = Input(right=True)


@pytest.mark.parametrize("index", [45, 53, 73])
def test_pushing_a_real_falling_tree_shows_push_and_shakes_on_landing(index):
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    level = load_level(world, playfield=2, backdrop_planes=(11, 12, 13))
    state = new_game_state(level)
    tree = next(t for t in state.entities.falling_trees if t.gnmy_index == index)
    _spawn_placement(state, index)
    tree.spawned = True
    p = state.player
    p.x, p.y = tree.x - 60 - p.width / 2.0, tree.y - p.height
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(level, p, state.view_w)
    state.hurt_timer = 0

    poses, offsets, land_tick = [], [], None
    for _ in range(400):
        state.tick(RIGHT)
        tag, pose = select_clip(state.player)
        if tag == "PUSH":
            poses.append(pose)
            assert level.clip_pose("PUSH", pose) is not None
        if state.shake and land_tick is None:
            land_tick = state.tick_count
        if land_tick is not None:
            offsets.append(state.shake_y)
            assert camera(level, p, 320, 240, state.camera)[1] == state.camera.cam_y
        if land_tick is not None and state.shake == 0 and state.shake_y == 0:
            break
    assert poses and poses[0] == 0 and set(poses) <= set(range(14))
    assert any(e.id == SND_PUSH for e in state.sounds)
    assert land_tick is not None, "the tree never landed"
    assert any(offsets) and max(abs(o) for o in offsets) <= 4
    assert shaken_camera(level, state, 320, 240)[1] == camera(level, p, 320, 240, state.camera)[1]


@pytest.mark.parametrize("index", [45, 53, 73])
def test_the_push_pose_is_held_until_the_tree_leaves_its_solid_stage(index):
    """FL102 (§2.47.d): between the first PUSH tick and the tree's fall no tick stands/walks.

    The engine's ``0x200000`` ticks keep the pose too (``PUSH_HOLD_THROUGH_FLAG_TICK`` [H]).
    """
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    level = load_level(world, playfield=2, backdrop_planes=(11, 12, 13))
    state = new_game_state(level)
    tree = next(t for t in state.entities.falling_trees if t.gnmy_index == index)
    _spawn_placement(state, index)
    tree.spawned = True
    p = state.player
    p.x, p.y = tree.x - 60 - p.width / 2.0, tree.y - p.height
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(level, p, state.view_w)
    state.hurt_timer = 0

    started, stages = False, []
    for _ in range(400):
        state.tick(RIGHT)
        if not started and select_clip(state.player)[0] == "PUSH":
            started = True
        if started and tree.vel < FALL_VEL and state.player.push_tree >= 0:
            stages.append((select_clip(state.player)[0], state.support.push_flag))
        if tree.done:
            break
    assert started and tree.done, "the tree never fell"
    assert len(stages) >= 30
    assert all(tag == "PUSH" for tag, _flag in stages), stages
