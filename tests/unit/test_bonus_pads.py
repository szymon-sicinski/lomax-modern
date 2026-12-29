"""BON-B3b: the ``Jumppad`` numbers from the world's ``PAD`` clip and the open cells below the
``BONUS`` plane (docs/file-formats.md §2.68.e, §2.68.j O4/O5).

Synthetic worlds only; the expected numbers are §2.68.j's known answers.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import PadClip
from lomax_modern.engine.jumppad import jumppads_report
from lomax_modern.engine.level import drawn_clips_line
from lomax_modern.engine.magicbox import init_magic_box
from tests.fixtures.synth import anim_frames_payload, backdrop_world

IDLE = Input()
W, H = 80, 20  # cells: 1280 x 320 px, the height of plane 21.3
END = 0x80

PAD_X, PAD_Y = 320, 784
FLOOR_ROW = PAD_Y // 16  # a one-way floor at the pad's own y
#: (box, rate, poses) of the two clips (§2.68.e)
BONUS_PAD = ((-16, -18, 15, -1), 64, 4)
STORY_PAD = ((-16, -16, 15, -2), 103, 9)


def _pad_world(tmp_path: Path, clip, name: str) -> Path:
    box, rate, poses = clip
    keyframes = tuple((1, step, 0, 0, END) for step in range(1, poses + 1))
    records = (("Jumppad", 0, (("PAD", keyframes, box, rate),)), ("Start", 0, ()))
    sprite = anim_frames_payload(
        0, tuple(bytes([i + 1]) for i in range(poses)), width=1, height=1
    )
    data = backdrop_world(
        [
            {
                "w": 40,
                "h": 60,
                "collision": {(x, FLOOR_ROW): 0xC0 for x in range(40)},
                "gnmy": [(0, PAD_X, PAD_Y, 0, (), None), (1, 64, PAD_Y, 0, (), None)],
            }
        ],
        records=records,
        sprites=(sprite,),
    )
    path = tmp_path / f"{name}.WLD"
    path.write_bytes(data)
    return path


def _land(state, surface: int) -> None:
    p = state.player
    p.x, p.y = PAD_X - p.width / 2.0, float(surface - p.height)
    p.vx = p.vy = 0.0
    p.on_ground = False
    p.jump_hold = -1


def _ride(state, surface: int) -> list[int]:
    """Feet y after each tick from the touch tick (0) up to and including the launch tick."""
    _land(state, surface)
    feet = []
    while state.entities.jumppads[0].launch_tick < 0:
        state.tick(IDLE)
        feet.append(int(state.player.y + state.player.height))
        assert len(feet) < 40
    return feet


def test_a_four_pose_pad_rests_at_766_rises_at_touch_4_and_launches_at_touch_8(
    tmp_path: Path,
) -> None:
    level = load_level(_pad_world(tmp_path, BONUS_PAD, "BONUS"))
    assert level.pad_clips == {0: PadClip(poses=4, rate=64, box_top=-18)}
    state = new_game_state(level)
    pad = state.entities.jumppads[0]
    assert pad.clip.launch_pose == 2
    assert [pad.surface(p) - PAD_Y for p in range(4)] == [-18, -16, -33, -35]
    feet = _ride(state, 766)
    assert feet[:4] == [766] * 4
    assert feet[4:8] == [768] * 4
    assert (pad.touch_tick, pad.launch_tick) == (0, 8)
    assert state.player.on_pad and state.player.jump_hold > 0
    stops = 0
    while pad.animating:
        state.tick(IDLE)
        stops = state.tick_count - 1
    assert stops == 16
    assert "4 poses, rate 64, box top -18, launch pose 2" in jumppads_report(state)
    assert len(level.pad_poses[0]) == 4
    assert "pad poses 4/4" in drawn_clips_line(level)


def test_a_story_clip_gives_the_old_numbers(tmp_path: Path) -> None:
    level = load_level(_pad_world(tmp_path, STORY_PAD, "MEDIEVAL"))
    state = new_game_state(level)
    pad = state.entities.jumppads[0]
    assert pad.clip == PadClip() == PadClip(9, 103, -16)
    assert pad.clip.launch_pose == 4
    _ride(state, PAD_Y - 16)
    assert (pad.touch_tick, pad.launch_tick) == (0, 10)
    while pad.animating:
        state.tick(IDLE)
    assert state.tick_count - 1 == 23
    assert "replaces those numbers" not in jumppads_report(state)


@pytest.mark.parametrize(
    "clip",
    [((0, 0, 0, 0), 64, 4), ((-16, -18, 15, -1), 0, 4), ((-16, -18, 15, -1), 64, 1)],
)
def test_an_unusable_clip_keeps_the_story_numbers(tmp_path: Path, clip) -> None:
    level = load_level(_pad_world(tmp_path, clip, "BONUS"))
    assert level.pad_clips == {}
    assert new_game_state(level).entities.jumppads[0].clip == PadClip()


# --- O5: cells below the plane -------------------------------------------------------------------

BOX_X, BOX_Y = 349, 289  # rest line 342: 22 px below the 320 px plane


def _box_world(tmp_path: Path, name: str) -> Path:
    data = backdrop_world(
        [
            {
                "w": W,
                "h": H,
                "collision": {(x, 10): 0xC0 for x in range(8)},
                "gnmy": [(0, 40, 160, 0, (), None), (1, BOX_X, BOX_Y, 0, (), None)],
            }
        ],
        records=(("Start", 0, ()), ("Magic box", 0, ())),
    )
    path = tmp_path / f"{name}.WLD"
    path.write_bytes(data)
    return path


def _fire(tmp_path: Path, name: str):
    state = new_game_state(load_level(_box_world(tmp_path, name)))
    (box,) = state.entities.magic_boxes
    init_magic_box(box)
    box.spawned = box.occupied = box.resting = True
    box.angle = -128
    box.hx16, box.hy16 = box.x << 16, box.rest << 16
    p = state.player
    p.in_box = True
    p.x, p.y = box.x - p.width / 2.0, float(box.rest - p.height)
    state.tick(Input(jump=True))
    assert box.launches == 1
    return state


def test_a_box_below_the_bonus_plane_fires_the_hero_sideways_and_up(tmp_path: Path) -> None:
    state = _fire(tmp_path, "BONUS")
    p = state.player
    assert p.vx == pytest.approx(5.97, abs=0.005)
    assert p.vy == pytest.approx(-6.375)
    x, y = p.x, p.y
    for _ in range(10):
        state.tick(IDLE)
    assert p.x > x + 40 and p.y + p.height < 320 < y + p.height


def test_the_story_worlds_keep_the_solid_rule_below_the_plane(tmp_path: Path) -> None:
    state = _fire(tmp_path, "MEDIEVAL")
    assert state.player.vx == 0.0


def test_only_the_columns_below_the_bonus_plane_are_open(tmp_path: Path) -> None:
    bonus = load_level(_box_world(tmp_path, "BONUS"))
    story = load_level(_box_world(tmp_path, "VILLAGE"))
    for cell_x in (0, W - 1):
        assert not bonus.solid_at(cell_x, H) and not bonus.solid_at(cell_x, H + 5)
        assert story.solid_at(cell_x, H)
    for cell in ((-1, 5), (W, 5), (5, -1), (-1, H), (W, H)):
        assert bonus.solid_at(*cell) and story.solid_at(*cell)
