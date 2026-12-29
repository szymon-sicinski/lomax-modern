"""S0-13: the playfield ``Parallax`` layers and the ``Foreground`` sign (docs §2.42.f/g/i/j).

Synthetic art only (tiny ``NMY``/``ANIM`` banks); the numbers are §2.42.i.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from lomax_modern.art import SPRITE_PALETTE_SLOT
from lomax_modern.engine import load_level, new_game_state, render_tiles
from lomax_modern.engine.level import PLACEMENT_HIDDEN
from lomax_modern.engine.parallax_fg import (
    blit_positions,
    draw_parallax_behind,
    draw_parallax_layers,
    is_spawned,
    pose_box,
)
from lomax_modern.engine.render import COLOUR_PLAYER, COLOUR_SKY, slot_palettes
from lomax_modern.engine.water import stipple
from lomax_modern.renderer import cached_head_palette565, mix565
from tests.fixtures.synth import anim_payload, backdrop_world, gnmy_entries_payload
from tests.fixtures.water import RecordingFB, slot_palette

END = 0x80
BEAN = (0, -80, 95, 1)  # the three-layer beanstalk's union box (L, T, R, B)
BEAN_0_0 = (1252, 568, (1280, 80, 0, 150, 0, 150, 0))
BEAN_0_1 = (222, 528, (640, 80, 0, 150, 0, 120, 0))
SHAFT_A = (6215, 387, (0, 0, 0, 100, 0, 100, 80))
SHAFT_B = (6251, 366, (0, 0, 0, 100, 0, 100, 80))
BOX_A = (-20, -40, 32, 40)
BOX_B = (-33, -36, 47, 37)


def pos(placement, box, cam, view=(320, 240), ticks=0):
    x, y, params = placement
    return blit_positions(x, y, params, box, cam[0], cam[1], view[0], view[1], ticks)


def cols(blits):
    return sorted({x for x, _ in blits})


def rows(blits):
    return sorted({y for _, y in blits})


# --- the pure draw rule: §2.42.i ----------------------------------------------------------


def test_beanstalk_0_0_known_answers() -> None:
    b = pos(BEAN_0_0, BEAN, (0, 0))
    assert (cols(b), rows(b)) == ([-28], [8, 88, 168, 248, 328])
    assert pos(BEAN_0_0, BEAN, (100, 100)) == []
    assert pos(BEAN_0_0, BEAN, (3000, 200)) == []
    for cam_x, x in ((700, 202), (800, 52), (900, -98)):
        b = pos(BEAN_0_0, BEAN, (cam_x, 100))
        assert (cols(b), rows(b)) == ([x], [18, 98, 178, 258])


def test_beanstalk_0_1_known_answers() -> None:
    cases = {
        (0, 0): ([222], [48, 128, 208, 288]),
        (100, 100): ([72], [8, 88, 168, 248, 328]),
        (3000, 200): ([202], [48, 128, 208, 288]),
        (6032, 208): ([134], [39, 119, 199, 279]),
    }
    for cam, (xs, ys) in cases.items():
        b = pos(BEAN_0_1, BEAN, cam)
        assert (cols(b), rows(b)) == (xs, ys), cam


def test_beanstalk_0_0_visible_ranges() -> None:
    covered = [c for c in range(2849) if pos(BEAN_0_0, BEAN, (c, 100))]
    ranges, start = [], covered[0]
    for a, b in zip(covered, covered[1:] + [None], strict=True):
        if b != a + 1:
            ranges.append((start, a))
            start = b
    assert ranges == [(0, 51), (615, 905), (1468, 1758), (2322, 2611)]


def test_shafts_are_one_uncullled_blit() -> None:
    assert pos(SHAFT_A, BOX_A, (100, 100)) == [(6115, 287)]
    assert pos(SHAFT_B, BOX_B, (100, 100)) == [(6151, 266)]
    assert pos(SHAFT_A, BOX_A, (6000, 100)) == [(215, 287)]
    assert pos(SHAFT_B, BOX_B, (6000, 100)) == [(251, 266)]


def test_c_remainder_keeps_the_sign_of_the_dividend() -> None:
    # 222 - 8826 = -8604... the grid value is the truncating remainder, not Python's modulo.
    b = pos((222, 528, (640, 80, 0, 150, 0, 120, 0)), BEAN, (6032, 208))
    assert cols(b) == [134]  # fmod(-8826, 640) = -506 -> grid -506, 134


def test_widescreen_grid_reaches_view_w_plus_a_period() -> None:
    assert cols(pos(BEAN_0_1, BEAN, (0, 0), (320, 240))) == [222]
    assert cols(pos(BEAN_0_1, BEAN, (0, 0), (1000, 240))) == [222, 862]
    # the vertical cull window follows view_h too
    assert rows(pos(BEAN_0_1, BEAN, (0, 0), (320, 480)))[-1] > 288


def test_pose_box_is_the_layer_union() -> None:
    lay = lambda dx, dy, w, h: SimpleNamespace(dx=dx, dy=dy, width=w, height=h)
    assert (
        pose_box([lay(39, -80, 36, 81), lay(0, -61, 40, 33), lay(71, -20, 24, 20)])
        == BEAN
    )
    assert pose_box([lay(-20, -40, 52, 80)]) == BOX_A


def test_spawn_rule() -> None:
    assert is_spawned(0x4C00, 1252, 0, 320) and is_spawned(0x4F00, 222, 5000, 320)
    assert is_spawned(0x800, 6215, 5815, 320) and not is_spawned(0x800, 6215, 5814, 320)
    assert is_spawned(0x800, 6215, 6295, 320) and not is_spawned(0x800, 6215, 6296, 320)


# --- synthetic art: three layers, different size / offset / slot ---------------------------

# Sprite byte b -> ANIM type_index b - 1; slots 3, 7, 5; pixel values 1, 2, 3 (sizes differ).
L1 = anim_payload(
    1, width=3, height=2, type_index=0, flags=3, pixels=bytes([1, 0, 1, 1, 1, 0])
)
L2 = anim_payload(
    1, width=2, height=3, type_index=1, flags=7, pixels=bytes([2, 2, 0, 2, 2, 2])
)
L3 = anim_payload(1, width=1, height=1, type_index=2, flags=5, pixels=bytes([3]))
# A second Parallax record (index 1) with one other layer: the placement must pick THIS one.
L4 = anim_payload(1, width=2, height=2, type_index=3, flags=9, pixels=bytes([4]) * 4)
FILL = (
    (1, 1, 0, 0, 0),
    (2, 1, 0, 0, 0),
    (3, 1, 0, 0, END),
)  # placeholder, replaced below
PARA = (
    (1, 1, 5, 0xFFF6, 0),  # L1 at (5, -10)
    (2, 1, 0xFFFE, 4, 0),  # L2 at (-2, 4)
    (3, 1, 9, 9, END),  # L3 at (9, 9)
)
RECORDS = (
    ("Parallax", 0x70, (("PARA", ((4, 1, 0, 0, END),)),)),  # W_A >> 4 = K = 7 params
    ("Parallax", 0x70, (("PARA", PARA),)),
    ("Foreground", 0, (("NONE", ((4, 1, 1, 2, END),)),)),
    ("Foreground", 0, ()),
)
SPRITES = (L1, L2, L3, L4)


def _level(tmp_path: Path, gnmy: list, tiles=None):
    trailer = len(gnmy_entries_payload(gnmy, trailer=0)) % 4
    data = backdrop_world(
        [
            {
                "w": 40,
                "h": 30,
                "gnmy": gnmy,
                "gnmy_trailer": trailer,
                "tiles": tiles or {},
            }
        ],
        records=RECORDS,
        sprites=SPRITES,
    )
    path = tmp_path / "L.WLD"
    path.write_bytes(data)
    return load_level(path)


def test_parallax_resolves_by_index_with_each_layer_in_its_own_slot(
    tmp_path: Path,
) -> None:
    level = _level(tmp_path, [(1, 100, 100, 0x4C00, (64, 32, 0, 100, 0, 100, 0), None)])
    (lay,) = level.parallax_layers
    got = {(s.dx, s.dy, s.width, s.height, s.palette_slot) for s in lay.pose}
    assert got == {(5, -10, 3, 2, 3), (-2, 4, 2, 3, 7), (9, 9, 1, 1, 5)}
    assert lay.box == (-2, -10, 10, 10)
    other = _level(tmp_path, [(0, 100, 100, 0x4C00, (64, 32, 0, 100, 0, 100, 0), None)])
    assert {s.palette_slot for s in other.parallax_layers[0].pose} == {9}


def test_each_layer_lands_where_it_should_through_its_own_slot(tmp_path: Path) -> None:
    level = _level(tmp_path, [(1, 100, 100, 0x4C00, (0, 0, 0, 100, 0, 100, 0), None)])
    fb = RecordingFB()
    fb.width, fb.height = 320, 240
    state = SimpleNamespace(level=level, tick_count=0)
    draw_parallax_layers(fb, state, slot_palette, 30, 20)
    # no period: one blit at (100 - 30, 100 - 20) = (70, 80)
    calls = {(c[0], c[1], c[2], c[3], c[4]): c[5] for c in fb.calls}
    assert calls == {
        (70 + 5, 80 - 10, 3, 2, ("slot", 3)): (1, 0, 1, 1, 1, 0),
        (70 - 2, 80 + 4, 2, 3, ("slot", 7)): (2, 2, 0, 2, 2, 2),
        (70 + 9, 80 + 9, 1, 1, ("slot", 5)): (3,),
    }
    assert len(fb.calls) == 3


def test_blend_byte_draws_through_the_stipple_and_zero_does_not(tmp_path: Path) -> None:
    for blend in (0, 80):
        level = _level(
            tmp_path, [(1, 100, 100, 0x800, (0, 0, 0, 100, 0, 100, blend), None)]
        )
        fb = RecordingFB()
        fb.width, fb.height = 320, 240
        draw_parallax_layers(
            fb, SimpleNamespace(level=level, tick_count=0), slot_palette, 90, 90
        )
        got = {c[4]: c[5] for c in fb.calls}
        plain = (1, 0, 1, 1, 1, 0)
        assert got[("slot", 3)] == (stipple(plain, 3) if blend else plain)


def test_depth_order_shafts_before_beanstalk_and_spawn_window(tmp_path: Path) -> None:
    gnmy = [
        (1, 100, 100, 0x4F00, (0, 0, 0, 100, 0, 100, 0), None),  # depth 154
        (0, 120, 100, 0x800, (0, 0, 0, 100, 0, 100, 80), None),  # depth 152
    ]
    level = _level(tmp_path, gnmy)
    fb = RecordingFB()
    fb.width, fb.height = 320, 240
    draw_parallax_layers(
        fb, SimpleNamespace(level=level, tick_count=0), slot_palette, 0, 0
    )
    assert [c[4] for c in fb.calls] == [
        ("slot", 9),
        ("slot", 5),
        ("slot", 7),
        ("slot", 3),
    ]
    # the flagless one is not created while the camera is more than view_w + 80 away
    fb2 = RecordingFB()
    fb2.width, fb2.height = 320, 240
    far = SimpleNamespace(level=level, tick_count=0)
    draw_parallax_layers(fb2, far, slot_palette, -1000, 0)
    assert [c[4] for c in fb2.calls] == [("slot", 5), ("slot", 7), ("slot", 3)]


def test_placement_report_counts_parallax_as_hidden_by_design(tmp_path: Path) -> None:
    level = _level(tmp_path, [(1, 100, 100, 0x4C00, (0, 0, 0, 100, 0, 100, 0), None)])
    assert level.placement_report.hidden_count == 1
    assert "S0-13" in PLACEMENT_HIDDEN["Para"]


# --- Foreground (§2.42.f) -----------------------------------------------------------------


def test_foreground_draws_first_clip_pose_zero_at_the_placement(tmp_path: Path) -> None:
    level = _level(tmp_path, [(2, 40, 50, 0, (), None)])
    (sp,) = level.placed_sprites
    assert (sp.x, sp.y, sp.width, sp.height) == (41, 52, 2, 2) and sp.palette_slot == 9
    assert (level.placement_report.drawn, len(level.placement_report.missing)) == (1, 0)


def test_foreground_without_a_clip_draws_nothing(tmp_path: Path) -> None:
    level = _level(tmp_path, [(3, 40, 50, 0, (), None)])
    report = level.placement_report
    assert (
        level.placed_sprites == () and not report.missing and report.hidden_count == 1
    )


def test_foreground_is_above_the_tiles_and_below_the_hero(tmp_path: Path) -> None:
    level = _level(tmp_path, [(2, 40, 50, 0, (), None)], tiles={(2, 3): 1, (3, 3): 1})
    state = new_game_state(level)
    state.player.x, state.player.y = 42.0, 53.0
    frame = render_tiles(level, state)
    w, cx, cy = frame.width, state.camera.cam_x, state.camera.cam_y
    tile_only = render_tiles(_level(tmp_path, [], tiles={(2, 3): 1, (3, 3): 1}), state)
    # (41, 52) is the sprite's own first pixel: not the tile, not the hero.
    first = (52 - cy) * w + 41 - cx
    assert frame.pixels[first] != tile_only.pixels[first]
    assert frame.pixels[first] != COLOUR_PLAYER
    # the hero's top-left pixel sits on the sprite and wins.
    assert frame.pixels[(53 - cy) * w + 42 - cx] == COLOUR_PLAYER

# --- depth indices 0 / 1: behind the hero (§2.68.g, BON-O6) --------------------------------

FLAT = (0, 0, 0, 100, 0, 100)  # no period, no drift, 100 %: stands still in the level
TILES = {(x, y): 1 for x in range(12) for y in range(12)}


def _drawn(level, cam=(0, 0), draw=draw_parallax_behind):
    fb = RecordingFB()
    fb.width, fb.height = 320, 240
    draw(fb, SimpleNamespace(level=level, tick_count=0), slot_palette, *cam)
    return fb


def test_behind_layers_are_alpha_blended_with_p6_and_zero_is_opaque(tmp_path: Path) -> None:
    for p6, alpha in ((80, 80), (100, 100), (0, None)):
        level = _level(tmp_path, [(1, 100, 100, 0x0, (*FLAT, p6), None)])
        fb = _drawn(level)
        assert fb.alphas == [alpha] * 3
        # the art is not stippled: the blend is the alpha path
        assert fb.calls[-1][5] == (1, 0, 1, 1, 1, 0)


def test_each_pass_draws_only_its_own_depth_indices(tmp_path: Path) -> None:
    for index in range(8):
        level = _level(tmp_path, [(1, 100, 100, 0x4000 | index << 10, (*FLAT, 80), None)])
        behind, front = _drawn(level), _drawn(level, draw=draw_parallax_layers)
        assert bool(behind.calls) == (index in (0, 1)), index
        assert bool(front.calls) == (index in (2, 3)), index


def test_index_0_is_drawn_before_index_1(tmp_path: Path) -> None:
    gnmy = [(1, 100, 100, 0x400, (*FLAT, 80), None), (0, 120, 100, 0x0, (*FLAT, 80), None)]
    fb = _drawn(_level(tmp_path, gnmy))
    assert [c[4] for c in fb.calls] == [("slot", 9), ("slot", 5), ("slot", 7), ("slot", 3)]


def test_a_behind_layer_is_never_released(tmp_path: Path) -> None:
    # 5.0's case: a windowed, repeating strip stays when the camera leaves its placement behind.
    level = _level(tmp_path, [(1, 100, 100, 0x0, (128, 0, 0, 120, 0, 150, 100), None)])
    assert not is_spawned(0x0, 100, 500, 320)
    assert _drawn(level, cam=(500, 0)).calls


def test_render_order_is_tile_then_parallax_then_hero(tmp_path: Path) -> None:
    placed = [(1, 40, 50, 0x0, (*FLAT, 80), None)]
    level = _level(tmp_path, placed, tiles=TILES)
    bare = _level(tmp_path, [], tiles=TILES)
    state = new_game_state(level)
    state.player.x, state.player.y = 46.0, 41.0
    frame = render_tiles(level, state)
    other = new_game_state(bare)
    other.player.x, other.player.y = 46.0, 41.0
    without = render_tiles(bare, other)
    cx, cy, w = state.camera.cam_x, state.camera.cam_y, frame.width
    # L1 sits at (40 + 5, 50 - 10): its first pixel is opaque, left of the hero.
    at = (40 - cy) * w + 45 - cx
    head = level.sections[level.playfield].head
    colour = slot_palettes(head, cached_head_palette565(head, SPRITE_PALETTE_SLOT))(3).words[1]
    tile = without.pixels[at]
    assert tile not in (colour, COLOUR_SKY)
    assert frame.pixels[at] == mix565(colour, tile, 80) != tile
    # L1's pixel (1, 1) lies under the hero's top-left corner: the hero wins.
    assert frame.pixels[(41 - cy) * w + 46 - cx] == COLOUR_PLAYER
    assert without.pixels[(41 - cy) * w + 46 - cx] == COLOUR_PLAYER
