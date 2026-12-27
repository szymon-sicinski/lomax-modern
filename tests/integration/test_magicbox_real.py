"""LV-23 against the user's install: the ``Magic box`` placements of 3.2 and 5.0 (§2.61.d).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; only counts, positions and integers of
the document are asserted, no game byte or pixel is stored or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.magicbox import (
    draw_magic_box_sparks,
    init_magic_box,
    step_hero_in_box,
    step_magic_boxes,
)
from lomax_modern.engine.render import Framebuffer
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


class _Pal:
    def __init__(self, slot):
        pass

    def word(self, i):
        return i


PLANES = {"3.2": 8, "5.0": 9}
#: §2.61.d: the number of placements and their flag histogram
EXPECTED = {
    "3.2": (8, {1: 4, 4: 3, 2: 1}),
    "5.0": (24, {1: 12, 2: 5, 4: 6, 0: 1}),
}
#: the bob of §2.61.f MB2 as offsets from the anchor (ticks 1-29, then it repeats every 32)
BOB = [-1] * 4 + [-2] * 4 + [-3] * 4 + [-4] * 5 + [-3] * 4 + [-2] * 4 + [-1] * 4


@pytest.fixture(scope="module")
def levels():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    if not world.is_file():
        pytest.skip("MEDIEVAL.WLD not present in this install")
    return {lid: load_level(world, playfield=plane) for lid, plane in PLANES.items()}


def _state_at(level, index):
    state = new_game_state(level)
    box = state.entities.magic_boxes[index]
    state.camera = CameraRig(cam_y_fp=(box.y - 100) << 16, cam_x=box.x - 160)
    state.tick_count = 1  # spawn phase; no sparkle on the first tick
    state.player.x, state.player.y = -5000.0, -5000.0  # nobody near
    return state, box


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_the_placements_decode_to_the_documented_census(levels, level_id) -> None:
    boxes = new_game_state(levels[level_id]).entities.magic_boxes
    count, by_flags = EXPECTED[level_id]
    assert len(boxes) == count
    hist: dict[int, int] = {}
    for b in boxes:
        hist[b.flags] = hist.get(b.flags, 0) + 1
    assert hist == by_flags


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_every_box_bobs_for_120_ticks_without_a_hero(levels, level_id) -> None:
    level = levels[level_id]
    for index in range(len(new_game_state(level).entities.magic_boxes)):
        state, box = _state_at(level, index)
        ys = []
        for _ in range(120):
            step_magic_boxes(state, IDLE)
            ys.append(box.cy)
            state.tick_count += 1
        assert box.spawned and not box.occupied and box.angle == 0
        assert [y - box.y for y in ys[: len(BOB)]] == BOB
        assert [y - box.y for y in ys[32 : 32 + len(BOB)]] == BOB


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_a_hero_dropped_into_the_first_box_is_held_and_fired(levels, level_id) -> None:
    state, box = _state_at(levels[level_id], 0)
    init_magic_box(box)
    box.spawned = True
    p = state.player
    p.x, p.y = box.x - p.width / 2.0, float(box.y - 45 - p.height)
    p.vx, p.vy, p.on_ground = 0.0, 0.5, False
    for _ in range(1, 80):
        step_magic_boxes(state, IDLE)
        if p.in_box:
            step_hero_in_box(state, IDLE)
        state.tick_count += 1
        if box.resting:
            break
    assert box.captures == 1 and box.resting
    assert int(p.y + p.height) == box.y + 53 and int(p.x + p.width / 2.0) == box.x
    step_magic_boxes(state, IDLE)  # a launch needs a new press: one idle tick first
    step_hero_in_box(state, IDLE)
    state.tick_count += 1
    step_magic_boxes(state, PRESS)
    assert box.launches == 1 and not p.in_box
    assert round(p.vy * 65536) == -393216
    assert round(p.vx * 65536) == -box.angle * 3072


@pytest.mark.parametrize("level_id", sorted(PLANES))
def test_every_empty_box_has_a_column_of_drawn_sparkles(levels, level_id) -> None:
    level = levels[level_id]
    assert all(level.entry_clips.get(f"STE{n}") for n in range(1, 5))
    for index in range(len(new_game_state(level).entities.magic_boxes)):
        state, box = _state_at(level, index)
        alive = []
        for _ in range(200):
            step_magic_boxes(state, IDLE)
            alive.append(len(box.sparks))
            state.tick_count += 1
        # one child every 4th tick, about 50 updates of life
        assert 10 <= min(alive[60:]) and max(alive[60:]) <= 14
        for other in state.entities.magic_boxes:  # neighbours in the column draw too
            other.spawned = other is box
        fb = Framebuffer(320, 240)
        draw_magic_box_sparks(fb, state, _Pal, box.x - 160, box.cy - 140)
        painted = [i // 320 for i, v in enumerate(fb.pixels) if v]
        assert painted and max(painted) + box.cy - 140 < box.cy - 13
