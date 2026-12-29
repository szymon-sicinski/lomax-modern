"""S0-08: the Seesaw tree's pose-layer rule and rotated draw (docs/file-formats.md §2.40.f).

Synthetic fixtures only (no game bytes).  A synthetic world whose ``TREE`` pose has three
asymmetric layers, each from its own ``ANIM`` chunk with its own palette slot, the last closed
by flag 0x80, goes through the real resolver (``resolve_tree_art``).  The rotation pivot / sign
are [H] (Q93 b); the tests pin the rules the engine chose (``engine.rotate``).
"""

from __future__ import annotations

import pytest

from lomax_modern.engine import new_game_state, rotate
from lomax_modern.engine.render import Framebuffer, draw_placed_sprites
from lomax_modern.engine.seesaw import seesaw_draw_sprites, seesaw_rot
from tests.fixtures.seesaw import POSE_LAYERS, TILE_FLOOR, seesaw_level

SX, SY = 200, TILE_FLOOR - 30
VW, VH = 80, 80
CAM_X, CAM_Y = SX - 40, SY - 40
SEESAW = (1, SX, SY, 0x100, (), None)


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


@pytest.fixture
def world(tmp_path):
    level = seesaw_level(tmp_path, [SEESAW])
    state = new_game_state(level)
    return level, state, state.entities.seesaws[0]


def _sprites(level, state):
    # a static idle-clip sprite of the placement, as ``resolve_placed_sprites`` produces
    return seesaw_draw_sprites(level, state, list(level.placed_sprites), 0)


def _render(sprites, width=VW):
    fb = Framebuffer(width, VH)
    draw_placed_sprites(fb, sprites, _Pal(None), CAM_X, CAM_Y, palettes=_Pal)
    return fb


def _at(fb, dx, dy):
    return fb.pixel(SX - CAM_X + dx, SY - CAM_Y + dy)


def test_the_resolver_returns_every_layer_of_pose_zero_with_its_own_slot(world):
    level, _state, _ = world
    art = level.tree_art[1]
    assert art.boxes == {"TREE": (-89, -1, 84, 16)}
    got = sorted(
        (lay.palette_slot, lay.dx, lay.dy, lay.width, lay.height) for lay in art.layers
    )
    assert got == sorted(
        (slot, dx, dy, w, h) for _s, dx, dy, w, h, slot, _p in POSE_LAYERS
    )
    assert len(got) == 3 and 9 not in {
        g[0] for g in got
    }  # pose 1 (slot 9) is never a layer


def test_every_layer_is_drawn_through_its_own_slot_at_its_offset_unrotated(world):
    level, state, seesaw = world
    seesaw.spawned = True  # s = 0: the argument is 0
    sprites = _sprites(level, state)
    mine = [s for s in sprites if s.entry is level.gnmy[1]]
    assert sorted(s.palette_slot for s in mine) == [3, 5, 7]
    assert all(s.rot == 0 and s.pivot == (SX, SY) for s in mine)
    assert {(s.palette_slot, s.x - SX, s.y - SY) for s in mine} == {
        (3, -10, -8),
        (7, -2, -3),
        (5, 4, 1),
    }
    fb = _render(mine)
    assert _at(fb, -10, -8) == 3001 and _at(fb, -5, -5) == 3001  # layer 0, slot 3
    assert _at(fb, -2, -3) == 0  # layer 1 (slot 7): its transparent corner
    assert _at(fb, -1, -3) == 7005 and _at(fb, 0, -3) == 7006
    assert _at(fb, -2, -2) == 7007 and _at(fb, -1, -2) == 0 and _at(fb, 0, -2) == 7008
    assert _at(fb, 4, 1) == 5001 and _at(fb, 5, 5) == 5010  # layer 2, slot 5
    assert _at(fb, 20, 20) == 0


def test_the_static_sprite_of_the_placement_is_replaced_by_the_live_layers(world):
    level, state, seesaw = world
    static = [s for s in level.placed_sprites if s.entry is level.gnmy[1]]
    assert static, (
        "the idle clip of a Seesaw tree placement is drawn (PLACEMENT_IDLE_CLIPS)"
    )
    seesaw.spawned = True
    after = [s for s in _sprites(level, state) if s.entry is level.gnmy[1]]
    assert len(after) == 3 and all(s.pivot == (SX, SY) for s in after)


def test_an_unspawned_seesaw_is_not_drawn(world):
    level, state, seesaw = world
    assert not seesaw.spawned
    assert [s for s in _sprites(level, state) if s.entry is level.gnmy[1]] == []


def test_a_world_without_seesaws_is_untouched(world):
    level, state, _ = world
    state.entities.seesaws = []
    same = list(level.placed_sprites)
    assert seesaw_draw_sprites(level, state, same, 0) is same


def test_rotated_layers_go_through_their_own_slots_about_the_placement_point(world):
    level, state, seesaw = world
    seesaw.spawned = True
    seesaw.s = -25600  # the argument is trunc(s / -100) = +256: a quarter turn
    assert seesaw_rot(seesaw) == 256
    mine = [s for s in _sprites(level, state) if s.entry is level.gnmy[1]]
    assert all(s.rot == 256 and s.pivot == (SX, SY) for s in mine)
    fb = _render(mine)
    # independent oracle: each layer blitted by the rotation routine with ITS OWN palette
    ref = Framebuffer(VW, VH)
    for _sprite, dx, dy, w, h, slot, px in POSE_LAYERS:
        words = [_Pal(slot).word(i) for i in range(256)]
        rotate.blit_rotated(
            ref.pixels, VW, VH, words, tuple(px), w, h,
            SX - CAM_X + dx, SY - CAM_Y + dy, 256, (SX - CAM_X, SY - CAM_Y),
        )  # fmt: skip
    assert fb.pixels == ref.pixels
    # layer 0 (slot 3), (x, y) -> (y, -x - 1) about the pivot: the 6x4 block spans x -8..-5, y 4..9
    assert _at(fb, -8, 9) == 3001 and _at(fb, -5, 4) == 3001
    assert _at(fb, -10, -8) == 0  # where it stood unrotated
    assert {
        fb.pixel(x, y) // 1000 for y in range(VH) for x in range(VW) if fb.pixel(x, y)
    } == {
        3,
        5,
        7,
    }


def test_the_sign_follows_the_draw_argument(world):
    level, state, seesaw = world
    seesaw.spawned = True
    seesaw.s = 25600
    assert seesaw_rot(seesaw) == -256
    mine = [s for s in _sprites(level, state) if s.entry is level.gnmy[1]]
    assert {s.rot for s in mine} == {-256}
    assert (
        _render(mine).pixels
        != _render([s for s in _sprites(level, state) if s.rot == 0]).pixels
    )


@pytest.mark.parametrize(
    ("s", "arg"), [(0, 0), (50, 0), (99, 0), (100, -1), (150, -1), (250, -2), (2300, -23), (-2300, 23), (-99, 0)]
)  # fmt: skip
def test_draw_argument_is_trunc_s_over_minus_100(world, s, arg):
    _, _, seesaw = world
    seesaw.s = s
    assert seesaw_rot(seesaw) == arg


def test_widescreen_changes_only_the_camera(world):
    level, state, seesaw = world
    seesaw.spawned = True
    seesaw.s = -12000
    mine = [s for s in _sprites(level, state) if s.entry is level.gnmy[1]]
    narrow, wide = _render(mine), _render(mine, width=VW + 40)
    for y in range(VH):
        assert (
            narrow.pixels[y * VW : (y + 1) * VW]
            == wide.pixels[y * (VW + 40) : y * (VW + 40) + VW]
        )
