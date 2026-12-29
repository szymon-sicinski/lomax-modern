"""S0-07: the rotated draw of the Loose and Falling tree (docs/file-formats.md §2.40.d-e).

Synthetic fixtures only (no game bytes).  The rotation pivot / sign / unit are [H] (Q93 b):
the tests pin the *rules the engine chose* (one constant block in ``engine.rotate``).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import rotate
from lomax_modern.engine.level import MegaLayer, PlacedSprite, TreeArt
from lomax_modern.engine.render import Framebuffer, draw_placed_sprites
from lomax_modern.engine.trees import falling_rot, loose_rot, tree_draw_sprites
from tests.fixtures.trees import EX, EY, falling, loose

VW, VH = 120, 120


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


# Three layers: different sizes, offsets and slots; the second has an asymmetric pattern.
LAYERS = (
    MegaLayer(-10, -8, 6, 4, tuple([1] * 24), 3),
    MegaLayer(-2, -3, 3, 2, (0, 5, 6, 7, 0, 8), 7),
    MegaLayer(4, 1, 2, 5, tuple(range(1, 11)), 5),
)


def _world(tree, layers=LAYERS):
    entry = SimpleNamespace(name="Tree", x=EX, y=EY)
    tree.gnmy_index = 0
    level = SimpleNamespace(
        gnmy=[entry], tree_art=({0: TreeArt({"TREE": tree.boxes["TREE"]}, layers)})
    )
    is_loose = hasattr(tree, "limit")
    ents = SimpleNamespace(
        loose_trees=[tree] if is_loose else [], falling_trees=[] if is_loose else [tree]
    )
    return level, SimpleNamespace(entities=ents), entry


def _render(sprites, cam_x=EX - 60, cam_y=EY - 60, width=VW):
    fb = Framebuffer(width, VH)
    draw_placed_sprites(fb, sprites, _Pal(None), cam_x, cam_y, palettes=_Pal)
    return fb


def _drawn(tree, layers=LAYERS):
    level, state, entry = _world(tree, layers)
    static = [PlacedSprite(entry, 0, 0, 1, 1, (9,), 1)]  # the idle-clip sprite
    return tree_draw_sprites(level, state, static, 0), entry


# --- the pose-layer rule ----------------------------------------------------------------------


def test_every_layer_is_drawn_through_its_own_slot_and_the_static_sprite_is_replaced():
    sprites, entry = _drawn(loose())
    assert [(s.palette_slot, s.width, s.height) for s in sprites] == [
        (3, 6, 4),
        (7, 3, 2),
        (5, 2, 5),
    ]
    assert all(s.entry is entry for s in sprites)  # the static (1x1, slot 1) is gone
    assert [(s.x - EX, s.y - EY) for s in sprites] == [(-10, -8), (-2, -3), (4, 1)]
    fb = _render(sprites)

    def at(dx, dy):
        return fb.pixel(60 + dx, 60 + dy)

    assert at(-10, -8) == 3001 and at(-5, -5) == 3001  # layer 0, slot 3
    assert at(-2, -3) == 0 and at(-1, -3) == 7005 and at(0, -3) == 7006  # slot 7
    assert at(-2, -2) == 7007 and at(-1, -2) == 0 and at(0, -2) == 7008
    assert at(4, 1) == 5001 and at(5, 5) == 5010  # layer 2, slot 5


def test_an_unspawned_tree_draws_nothing_and_a_world_without_trees_is_untouched():
    t = loose()
    t.spawned = False
    sprites, _ = _drawn(t)
    assert sprites == []
    level, state, _ = _world(loose())
    state.entities.loose_trees = []
    same = [PlacedSprite(SimpleNamespace(), 1, 2, 1, 1, (1,))]
    assert tree_draw_sprites(level, state, same, 0) is same


def test_widescreen_changes_only_the_camera():
    sprites, _ = _drawn(falling())
    narrow, wide = _render(sprites), _render(sprites, width=VW + 40)
    for y in range(VH):
        assert (
            narrow.pixels[y * VW : (y + 1) * VW]
            == wide.pixels[y * (VW + 40) : y * (VW + 40) + VW]
        )


# --- rotation 0, a quarter turn, the sign -----------------------------------------------------


def _plain(layers, rot_free_x=EX, y=EY):
    return [
        PlacedSprite(
            SimpleNamespace(),
            rot_free_x + lay.dx,
            y + lay.dy,
            lay.width,
            lay.height,
            lay.indices,
            lay.palette_slot,
        )
        for lay in layers
    ]


def test_rotation_zero_is_pixel_identical_to_an_unrotated_blit():
    sprites, _ = _drawn(loose())  # s = 0 -> argument 0 -> the plain path
    assert all(s.rot == 0 for s in sprites)
    assert _render(sprites).pixels == _render(_plain(LAYERS)).pixels
    # ... and the rotated routine itself, called with 0, reproduces the plain blit
    fb = Framebuffer(VW, VH)
    for lay in LAYERS:
        words = [_Pal(lay.palette_slot).word(i) for i in range(256)]
        rotate.blit_rotated(
            fb.pixels,
            VW,
            VH,
            words,
            lay.indices,
            lay.width,
            lay.height,
            60 + lay.dx,
            60 + lay.dy,
            0,
            (60, 60),
        )
    assert fb.pixels == _render(_plain(LAYERS)).pixels


def _quarter(angle, pivot=(60, 50)):
    """A 3x2 asymmetric sprite, top-left on the pivot, turned by ``angle``."""
    fb = Framebuffer(VW, VH)
    pix = (1, 2, 3, 4, 5, 6)
    words = list(range(100, 107))
    rotate.blit_rotated(
        fb.pixels, VW, VH, words, pix, 3, 2, pivot[0], pivot[1], angle, pivot
    )
    return {
        (x - pivot[0], y - pivot[1]): fb.pixel(x, y) - 100
        for y in range(VH)
        for x in range(VW)
        if fb.pixel(x, y)
    }


def test_a_quarter_turn_maps_pixels_counter_clockwise_on_screen():
    # source pixel (c, r) -> (r, -c - 1) about the pivot [H sign: positive = CCW on screen]
    expect = {(r, -c - 1): 1 + c + 3 * r for c in range(3) for r in range(2)}
    assert _quarter(256) == expect
    # ... a negative argument is the opposite turn: (c, r) -> (-r - 1, c)
    assert _quarter(-256) == {
        (-r - 1, c): 1 + c + 3 * r for c in range(3) for r in range(2)
    }
    # a half turn: (c, r) -> (-c - 1, -r - 1)
    assert _quarter(512) == {
        (-c - 1, -r - 1): 1 + c + 3 * r for c in range(3) for r in range(2)
    }
    assert _quarter(1024) == _quarter(0)  # 1024 units = a full turn


def test_the_rotation_unit_is_1024_per_turn_and_exact_at_the_quarter_points():
    assert rotate.ROT_UNITS_PER_TURN == 1024
    assert rotate.sin_cos(0) == (0, 65536)
    assert rotate.sin_cos(256) == (65536, 0)
    assert rotate.sin_cos(-256) == (-65536, 0)
    assert rotate.sin_cos(512) == (0, -65536)
    assert rotate.sin_cos(128) == (46341, 46341)


def test_the_rotated_tree_pipeline_turns_the_whole_pose_about_the_placement_point():
    t = loose()
    t.s = -256_000  # argument +256: a quarter turn
    sprites, _ = _drawn(t)
    assert all(s.rot == 256 and s.pivot == (EX, EY) for s in sprites)
    fb = _render(sprites)
    # layer 0 (slot 3), its top-left corner pixel (dx -10, dy -8) -> (r, -c - 1) = (-8, 9)... as
    # offsets from the pivot: the 6x4 block spans x -8..-5 and y 3..9 after the turn
    assert fb.pixel(60 - 8, 60 + 9) == 3001
    assert fb.pixel(60 - 5, 60 + 4) == 3001
    assert fb.pixel(60 - 10, 60 - 8) == 0  # where it stood unrotated: now empty


def test_the_rotated_blit_is_deterministic_and_clips_without_error():
    a, b = _quarter(77), _quarter(77)
    assert a == b and a
    fb = Framebuffer(8, 8)
    rotate.blit_rotated(
        fb.pixels, 8, 8, [0, 7], (1,) * 400, 20, 20, -5, -5, 300, (3, 3)
    )
    assert any(fb.pixels)
    rotate.blit_rotated(
        fb.pixels, 8, 8, [0, 7], (1,) * 4, 2, 2, 100, 100, 300, (100, 100)
    )


# --- the draw arguments (§2.40.d, §2.40.e, §2.40.h) -------------------------------------------


@pytest.mark.parametrize(
    ("s", "arg"),
    [
        (-600, 0),
        (-24630, 24),
        (-64530, 64),
        (0, 0),
        (600, 0),
        (24630, -24),
        (64530, -64),
    ],
)
def test_loose_draw_argument_is_trunc_s_over_minus_1000(s, arg):
    t = loose()
    t.s = s
    assert loose_rot(t) == arg


@pytest.mark.parametrize(
    ("p0", "arg"), [(0, -256), (45, -211), (60, -196), (-45, -301)]
)
def test_falling_end_draw_arguments_flag_0_and_flag_1(p0, arg):
    assert falling_rot(falling(0x100, p0, fallen=True)) == arg
    assert falling_rot(falling(0x101, p0, fallen=True)) == -arg


def test_falling_upright_and_mid_push_arguments():
    t = falling(0x100, 45)
    assert falling_rot(t) == 0  # 25600 -> a = 256
    t.angle = 23050
    assert falling_rot(t) == -26
    t.flag = 1
    assert falling_rot(t) == 26
    t.angle = 25598  # trunc(255.98) = 255
    assert falling_rot(t) == 1  # flag 1: 0x100 - 255


def test_a_leaning_falling_tree_is_drawn_with_that_argument_and_its_own_pivot():
    t = falling(0x100, 45)
    t.angle = 23050
    sprites, _ = _drawn(t)
    assert {s.rot for s in sprites} == {-26} and {s.pivot for s in sprites} == {
        (EX, EY)
    }
