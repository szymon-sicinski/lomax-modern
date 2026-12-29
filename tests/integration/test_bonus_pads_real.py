"""BON-B3b against the user's install: ``Jumppad`` parity in the story worlds, the ``BONUS``
numbers and the two low ``Magic box``es of 21.3 (docs/file-formats.md §2.68.e; opt-in,
``LOMAX_GAME_DIR``).

Read-only on the install; only counts, positions and the document's integers are asserted.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import wld
from lomax_modern.anim_nmy import placement_role
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import PadClip
from lomax_modern.engine.level import _decode_gnmy_per_plane
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE, PRESS = Input(), Input(jump=True)


def _worlds() -> Path:
    return Path(GAME_DIR or "") / "WORLDS"


def _pad_planes(path: Path) -> list[int]:
    planes = _decode_gnmy_per_plane(wld.parse_file(path))
    return [
        i for i, gnmy in enumerate(planes) if any(placement_role(e.name) == "jumppad" for e in gnmy)
    ]


def test_every_jumppad_of_every_story_world_keeps_the_old_numbers() -> None:
    pads = 0
    worlds = [
        p for p in sorted(_worlds().glob("*.WLD")) if p.stem.upper() not in ("BONUS", "MAIN")
    ]
    assert worlds
    for path in worlds:
        for plane in _pad_planes(path):
            level = load_level(path, playfield=plane)
            built = new_game_state(level).entities.jumppads
            # resolved from the clip itself, not left to the fallback
            assert sorted(level.pad_clips) == [p.gnmy_index for p in built], (path.stem, plane)
            assert all(p.clip == PadClip(9, 103, -16) for p in built), (path.stem, plane)
            assert all(p.clip.launch_pose == 4 for p in built)
            assert all(len(level.pad_poses.get(p.gnmy_index, ())) == 9 for p in built)
            pads += len(built)
    assert pads > 0
    print(f"story Jumppads checked: {pads}")


def _camera_on(state, x: int, y: int) -> None:
    level = state.level
    cam_y = min(max(y - 120, 0), level.height_px - 240)
    cam_x = min(max(x - 160, 0), level.width_px - 320)
    state.camera = CameraRig(cam_y_fp=cam_y << 16, cam_x=cam_x)


@pytest.mark.parametrize(("plane", "count"), [(0, 7), (1, 2), (3, 2)])
def test_the_bonus_jumppads_rest_at_y_minus_18_and_launch_at_touch_8(plane, count) -> None:
    level = load_level(_worlds() / "BONUS.WLD", playfield=plane)
    assert len(new_game_state(level).entities.jumppads) == count
    for index in range(count):
        state = new_game_state(level)
        pad = state.entities.jumppads[index]
        assert pad.clip == PadClip(4, 64, -18)
        _camera_on(state, pad.x, pad.y)
        p = state.player
        p.x, p.y = pad.x - p.width / 2.0, float(pad.y - 18 - p.height)
        p.vx = p.vy = 0.0
        p.on_ground, p.jump_hold = False, -1
        state.tick(IDLE)
        assert int(p.y + p.height) == pad.y - 18, (plane, index)
        for _ in range(8):
            assert pad.launch_tick < 0
            state.tick(IDLE)
        assert pad.launch_tick - pad.touch_tick == 8, (plane, index)
        assert len(level.pad_poses[pad.gnmy_index]) == 4


#: (box in x order, position, launch angle, vx): §2.68.e; the middle three swing (flag 1)
BOXES = [
    (0, (349, 270), -128, 5.97),
    (1, (932, 265), -120, 5.41),
    (2, (1687, 243), -120, 5.41),
    (3, (1863, 241), -120, 5.41),
    (4, (2518, 289), -128, 5.97),
]


@pytest.mark.parametrize(("which", "position", "angle", "vx"), BOXES)
def test_every_magic_box_of_21_3_fires_the_hero_sideways(which, position, angle, vx) -> None:
    level = load_level(_worlds() / "BONUS.WLD", playfield=3)
    state = new_game_state(level)
    boxes = sorted(state.entities.magic_boxes, key=lambda b: b.x)
    assert len(boxes) == 5
    box = boxes[which]
    assert (box.x, box.y) == position
    assert (box.rest > level.height_px) == (which in (0, 4))  # two rest below the plane
    _camera_on(state, box.x, box.y)
    p = state.player
    p.x, p.y = box.x - p.width / 2.0, float(box.y - 40 - p.height)  # drop into the box
    p.vx, p.vy, p.on_ground = 0.0, 1.0, False
    for _ in range(200):
        state.tick(IDLE)
        # §2.68.e's angle is the one on screen at the press; a swinging box (flag 1) turns by
        # its step before the launch in that tick
        if box.resting and box.angle == angle and (not box.flags & 1 or box.step > 0):
            break
    assert box.resting and box.angle == angle
    x = p.x
    state.tick(PRESS)
    assert box.launches == 1
    assert box.angle == angle + (4 if box.flags & 1 else 0)
    assert p.x - x == pytest.approx(vx, abs=0.05)
    assert p.vx == pytest.approx(vx, abs=0.005)
    if angle == -128:
        assert p.vy == pytest.approx(-6.375)
    if which not in (0, 4):
        return
    for _ in range(200):
        state.tick(IDLE)
        if p.on_ground:
            break
    feet = (int(p.x + p.width / 2.0), int(p.y + p.height))
    print(f"box {position}: hero lands at {feet}, on ground {p.on_ground}")
    assert p.on_ground and feet[1] < level.height_px and state.lives == 3
