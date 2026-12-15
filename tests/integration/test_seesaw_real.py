"""S0-08 against the user's install: the six Seesaw trees of 0.2 (§2.40.b, §2.40.g).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted below is a
number of the document (placement table, clip box), none is game data, and no pixel is stored
or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import art
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.seesaw import seesaw_draw_sprites, seesaw_report
from lomax_modern.engine.sound import SND_TREECRK2
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()
#: §2.40.g: (placement index, x, y), all flags 0x100
SEESAWS = [
    (39, 802, 456),
    (40, 1057, 423),
    (41, 1298, 471),
    (71, 3795, 472),
    (72, 3594, 397),
    (93, 4559, 429),
]
SEESAW_BOX = (-89, -1, 84, 16)  # §2.40.b, record 28


@pytest.fixture(scope="module")
def level():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=2, backdrop_planes=(11, 12, 13))


def test_the_six_placements_decode_to_the_documented_table(level):
    got = [
        (i, e.x, e.y) for i, e in enumerate(level.gnmy) if (e.name or "")[:4] == "Sees"
    ]
    assert got == SEESAWS
    for i, _x, _y in got:
        assert level.gnmy[i].flags == 0x100 and not level.gnmy[i].params
        art_ = level.tree_art[i]
        assert art_.boxes == {"TREE": SEESAW_BOX}
        assert art_.layers and all(
            0 <= lay.palette_slot < art.PALETTE_SLOT_COUNT for lay in art_.layers
        )


def test_every_placement_is_a_live_seesaw_and_none_is_missing(level):
    state = new_game_state(level)
    assert [(t.gnmy_index, t.x, t.y) for t in state.entities.seesaws] == SEESAWS
    assert all(t.field == 1 and t.box == SEESAW_BOX for t in state.entities.seesaws)
    assert "Seesaw tree" not in {e.name for e in level.placement_report.missing}


def test_sections_without_a_seesaw_have_none():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    for playfield in (0, 1):
        lv = load_level(world, playfield=playfield, backdrop_planes=(11, 12, 13))
        state = new_game_state(lv)
        assert state.entities.seesaws == [] and seesaw_report(state) == ""


def _put_hero(state, feet_x: float, feet_y: float) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, feet_y - p.height
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    state.hurt_timer = 0


@pytest.mark.parametrize("index", [39, 93])
def test_the_hero_on_a_real_seesaw_for_120_ticks(level, index):
    state = new_game_state(level)
    tree = next(t for t in state.entities.seesaws if t.gnmy_index == index)
    relx = 60  # on the right half, 60 px from the pivot
    _put_hero(state, tree.x + relx, tree.y + tree.box[1] - 1)
    for _ in range(120):
        state.tick(IDLE)
    assert tree.spawned
    assert tree.rides > 0, "the plank never carried the hero"
    assert (
        tree.s != 0 and tree.s > 0
    )  # tilts toward the hero's side (positive = right end down)
    assert any(e.id == SND_TREECRK2 for e in state.sounds)
    assert seesaw_report(state).startswith("seesaws: 6 placements")


def test_the_first_seesaw_screen_draws_its_layers(level):
    state = new_game_state(level)
    tree = state.entities.seesaws[0]
    _put_hero(state, tree.x - 50.0, tree.y)
    for _ in range(8):  # spawn through the wake window
        state.tick(IDLE)
    assert tree.spawned
    sprites = seesaw_draw_sprites(level, state, level.placed_sprites, 0)
    layers = [s for s in sprites if s.pivot == (tree.x, tree.y)]
    assert len(layers) == len(level.tree_art[tree.gnmy_index].layers)
    frame = render_tiles(level, state)  # no exception through the whole chain
    assert (frame.width, frame.height) == (state.view_w, 240)
