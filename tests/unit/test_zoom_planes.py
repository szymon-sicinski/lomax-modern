"""The zoomed planes and the 3-D footbridge of a ``VILLAGE`` section (§2.69), synthetic worlds only.

The known answers of the geometry are words the original's own code left in its plane records when
it was run under an emulator (§2.69.b); the pictures here are made of invented tiles and quads.
"""

from __future__ import annotations

import json
import math
import struct
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, quad, render_tiles
from lomax_modern.engine import zoomplane as zp
from lomax_modern.engine.level import BridgeArt
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.exe_tables import ExeLayoutError, read_quad_list
from lomax_modern.renderer import Framebuffer, _make_stamp
from tests.fixtures.crossings import cross_bridge, drawn_pixels
from tests.fixtures.pe import IMAGE_BASE, SectionSpec, build_pe
from tests.fixtures.synth import backdrop_world
from tests.unit import test_planes as tp

UP, IDLE = Input(up=True), Input()
#: sin over 1024 steps, 1.0 = 16384: the shape of the game's table, computed here.
SINE = tuple(round(16384 * math.sin(i * math.tau / 1024)) for i in range(1024))
RED = 0xF800


# --- geometry: the emulator's words --------------------------------------------------------------


@pytest.mark.parametrize(
    ("w", "zooms", "depths"),
    [
        (0, (1000, 750, 598), (144, 94, 44)),
        (-35, (1036, 769, 611), (149, 99, 49)),
        (-95, (1104, 806, 634), (158, 109, 59)),
        (-155, (1183, 847, 660), (167, 118, 68)),
        (-275, (1379, 943, 716), (184, 135, 85)),
        (-335, (1503, 1000, 750), (194, 144, 94)),
    ],
)
def test_scale_and_depth_of_three_planes(w, zooms, depths) -> None:
    assert tuple(zp.zoom_word(zp.plane_distance(n) + w) for n in range(3)) == zooms
    assert tuple(zp.plane_depth(zp.DEPTH_STEP * n, w) for n in range(3)) == depths


def test_scale_is_capped_near_the_viewer() -> None:
    assert zp.zoom_word(400) == zp.zoom_word(-5) == 2500 and zp.zoom_word(401) == 2493


@pytest.mark.parametrize(
    ("zoom", "cam", "offset"),
    [
        (1000, (0, 128), (0, 128)),
        (750, (0, 128), (-40, 76)),
        (598, (0, 128), (-64, 44)),
        (498, (0, 80), (-80, -1)),
        (750, (0, 2672), (-40, 1984)),
    ],
)
def test_plane_offsets(zoom, cam, offset) -> None:
    assert zp.plane_offsets(zoom, *cam) == offset


def test_two_planes_are_drawn_and_a_passed_one_is_not() -> None:
    assert zp.visible_planes(9, 0) == [(1, 94, 750), (0, 144, 1000)]
    assert zp.visible_planes(9, zp.rest_offset(1)) == [(2, 94, 750), (1, 144, 1000)]
    assert [n for n, _d, _z in zp.visible_planes(9, zp.rest_offset(8))] == [8]
    # three planes are inside the range at this point of a slide: only the two nearest are drawn
    assert [zp.plane_depth(180 * n, -2231) for n in (6, 7, 8)] == [176, 127, 77]
    assert [n for n, _d, _z in zp.visible_planes(9, -2231)] == [7, 6]


@pytest.mark.parametrize(
    ("counter", "w", "bucket"), [(960, 0, 149), (910, -80, 149), (850, -230, 158), (802, -335, 164)]
)
def test_the_crossing_heros_bucket(counter, w, bucket) -> None:
    assert zp.hero_crossing_view(counter, 0, w)[1] == bucket


def test_the_crossing_hero_goes_from_full_size_to_three_quarters_when_the_view_stands() -> None:
    assert zp.hero_crossing_view(1000, 0, 0)[0] == 1000
    assert zp.hero_crossing_view(750, 0, 0)[0] == 750
    assert zp.hero_crossing_view(750, 0, -335)[0] in (1000, 1001, 1002)  # sliding: full size again


# --- the draw adapter ----------------------------------------------------------------------------


def test_a_zoomed_fill_lands_scaled_and_clipped() -> None:
    fb = Framebuffer(320, 240)
    view = zp.ZoomFramebuffer(fb, 750, zp.plane_offsets(750, 0, 32))
    view.fill_rect(100 - view.cam_x, 100 - view.cam_y, 40, 40, RED)
    hits = [i for i, w in enumerate(fb.pixels) if w == RED]
    xs, ys = {i % 320 for i in hits}, {i // 320 for i in hits}
    ox, oy = zp.plane_offsets(750, 0, 32)
    assert (min(xs), max(xs) + 1) == (75 - ox, 105 - ox)
    assert (min(ys), max(ys) + 1) == (75 - oy, 105 - oy)
    view.fill_rect(-1000, -1000, 5000, 5000, RED)
    assert len(fb.pixels) == 320 * 240 and set(fb.pixels) == {RED}


@pytest.mark.parametrize("size", [(3, 2), (12, 12), (16, 16), (17, 23), (24, 24), (1, 1)])
def test_a_stretched_stamp_reads_the_nearest_source_pixel(size) -> None:
    rows = [[(y * 16 + x) if (x * 7 + y * 5) % 11 > 3 else None for x in range(16)] for y in range(16)]
    w, h = size
    got = [[None] * w for _ in range(h)]
    for dy, dx, end, words in zp.stretched(_make_stamp(16, 16, rows), w, h).runs:
        assert got[dy][dx:end] == [None] * (end - dx)
        got[dy][dx:end] = list(words)
    assert got == [[rows[y * 16 // h][x * 16 // w] for x in range(w)] for y in range(h)]


# --- the quad primitive --------------------------------------------------------------------------


def _square(z: int, x0=-20, x1=20, y0=-20, y1=20):
    return ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))


TEX = quad.Texture(8, 8, (RED,) * 64)


def _pixels(nodes, textures=(TEX,)):
    out = {}
    for _bucket, runs in quad.raster(nodes, textures, 320):
        for y, x, words in runs:
            out.update({(x + i, y): w for i, w in enumerate(words)})
    return out


def test_z_zero_is_the_screen() -> None:
    assert quad.project((160, 120, 0))[:2] == (160.0, 120.0)
    assert quad.project((0, 120, 0))[0] == 0.0 and quad.project((320, 120, 160))[0] == 240.0


def test_a_quad_covers_its_square_and_shrinks_with_distance() -> None:
    near = _pixels([quad.Node(144, 0, tuple((x + 160, y + 120, 0) for x, y, _ in _square(0)))])
    far = _pixels([quad.Node(144, 0, tuple((x + 160, y + 120, 160) for x, y, _ in _square(0)))])
    assert abs(len(near) - 1600) <= 41 and abs(len(far) - 400) <= 21


def test_a_back_face_is_culled() -> None:
    verts = tuple((x + 160, y + 120, 0) for x, y, _ in _square(0))
    assert _pixels([quad.Node(144, 0, verts[::-1])]) == {}


def test_the_nearer_quad_wins_whatever_the_order_and_holes_show_through() -> None:
    blue = quad.Texture(8, 8, (0x001F,) * 64)
    hole = quad.Texture(8, 8, (-1,) * 64)
    near = tuple((x + 160, y + 120, 10) for x, y, _ in _square(0))
    far = tuple((x + 160, y + 120, 90) for x, y, _ in _square(0))
    for order in (((0, near), (1, far)), ((1, far), (0, near))):
        nodes = [quad.Node(144, pose, verts) for pose, verts in order]
        assert _pixels(nodes, (TEX, blue))[160, 120] == RED
        assert _pixels(nodes, (hole, blue))[160, 120] == 0x001F


def test_the_whole_list_takes_the_first_quads_bucket_and_range() -> None:
    quads = ((0, _square(100)), (0, _square(4000)))
    nodes = quad.queue_list(quads, (0, 0, 0), (0, 0, 0), 0, SINE)
    assert [n.bucket for n in nodes] == [8 - 28 + 144] * 2  # trunc(400 * 288 / 4000) = 28
    assert nodes[0].verts[0] == (140, 100, 29)
    assert quad.queue_list(quads, (0, 0, 0), (0, 0, 900), 0, SINE) == []  # bucket <= 77


# --- the model lists of the executable -----------------------------------------------------------


def _exe(tmp_path: Path, *, corners: int = 4) -> Path:
    va = IMAGE_BASE + 0x2000
    verts = [(1, -2, 3), (4, 5, 6), (7, 8, 9), (-10, 11, 12)]
    at = va + 4 + 24
    data = struct.pack("<I6I", 1, corners, 5, *(at + 6 * i for i in range(4)))
    data += b"".join(struct.pack("<3h", *v) for v in verts)
    path = tmp_path / "X.EXE"
    path.write_bytes(build_pe([SectionSpec(".data", 0x2000, 0x400, data)]))
    return path


def test_a_model_list_is_read_through_the_section_headers(tmp_path: Path) -> None:
    got = read_quad_list(_exe(tmp_path), IMAGE_BASE + 0x2000)
    assert got == ((5, ((1, -2, 3), (4, 5, 6), (7, 8, 9), (-10, 11, 12))),)


def test_a_bad_model_list_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ExeLayoutError):
        read_quad_list(_exe(tmp_path, corners=3), IMAGE_BASE + 0x2000)
    with pytest.raises(ExeLayoutError):
        read_quad_list(_exe(tmp_path), IMAGE_BASE + 0x9000)


# --- a crossing in a synthetic two-plane world ---------------------------------------------------


def _state(tmp_path: Path, flags: int = 0):
    """Two 640 x 320 px playfields with the same floor, a bridge at (200, 176) and scenery."""
    def plane(gnmy):
        return {
            "w": 40, "h": 20, "collision": {(x, 11): 0xC0 for x in range(40)}, "gnmy": gnmy,
        }  # fmt: skip

    scroll = (tp.SCROLL, 0, 0, 0, (0, 100, 0, 100, 0, 0, 0), None)
    planes = [
        plane([tp._e(tp.START, 64, 192, (1,)), (tp.BRIDGE, 200, 192, flags, (0,), None), scroll]),
        plane([scroll]),
        {"w": 8, "h": 8, "gnmy": [scroll]},
        {"w": 8, "h": 8, "gnmy": [scroll]},
    ]
    path = tmp_path / "ZOOM.WLD"
    path.write_bytes(backdrop_world(planes, records=tp.RECORDS))
    level = load_level(path, playfield=0, hero_planes=(1,), backdrop_planes=(1, 2, 3))
    box = tuple((0, _square(z, -26, 26, -30, 0)) for z in (10,))
    art = BridgeArt((TEX,), (box, tuple((0, _square(85, -26, 26, -30, 0)) for _ in (0,))))
    views = {p: replace(v, bridge_art=art, sine_table=SINE, wheel_sine=SINE)
             for p, v in level.planes.items()}  # fmt: skip
    for v in views.values():
        object.__setattr__(v, "planes", views)
    state = new_game_state(views[0])
    tp._settle(state)
    return state


@pytest.mark.parametrize("flags", [0, 1])
def test_a_bridge_is_crossed_both_ways_by_input_and_stays_drawn(tmp_path, flags) -> None:
    state = _state(tmp_path, flags)
    assert state.level.zoom_planes == (0, 1, 2)
    bridge = state.entities.bridges[0]
    assert cross_bridge(state, 0, bridge, min_near=50, min_far=50) == []


def test_the_view_slides_to_the_arrival_plane_only_without_the_flag(tmp_path) -> None:
    for flags, rest in ((0, -335), (1, 0)):
        state = _state(tmp_path, flags)
        state.player.x = 200 - state.player.width / 2
        state.tick(UP)
        seen = {state.zoom_offset}
        for _ in range(124):
            state.tick(IDLE)
            seen.add(state.zoom_offset)
        assert state.crossing is None and state.player.plane == 1
        assert state.zoom_offset == rest and state.hero_plane_zoom() == (750 if flags else 1000)
        assert len(seen) == (1 if flags else 68)  # 335 in steps of 5
        state.respawn_plane = 0
        state.respawn()
        assert state.zoom_offset == 0 and state.player.plane == 0


def test_the_crossing_does_not_darken_the_picture(tmp_path) -> None:
    """LV-13's stand-in dimmed the whole frame; the recording and the emulator show no fade."""
    state = _state(tmp_path)
    before = max(render_tiles(state.level, state).pixels)
    state.player.x = 200 - state.player.width / 2
    state.tick(UP)
    for _ in range(60):
        state.tick(IDLE)
        assert max(render_tiles(state.level, state).pixels) == before


def test_the_footbridge_is_seen_from_the_far_side(tmp_path) -> None:
    state = _state(tmp_path)
    state.player.x = 200 - state.player.width / 2
    state.enter_plane(1)
    assert state.zoom_offset == -335 and drawn_pixels(state) > 50


def test_a_snapshot_in_mid_crossing_restores_the_same_picture(tmp_path) -> None:
    state = _state(tmp_path)
    assert "zoom_offset" not in capture(state).to_dict()  # at rest nothing new is saved
    state.player.x = 200 - state.player.width / 2
    state.tick(UP)
    for _ in range(50):
        state.tick(IDLE)
    blob = json.loads(json.dumps(capture(state).to_dict()))
    picture = list(render_tiles(state.level, state).pixels)
    other = _state(tmp_path)
    restore(other, Snapshot.from_dict(blob))
    assert other.zoom_offset == state.zoom_offset != 0
    assert other.crossing == state.crossing
    assert list(render_tiles(other.level, other).pixels) == picture


def test_one_camera_range_for_all_playfields(tmp_path) -> None:
    state = _state(tmp_path)
    for plane in (0, 1):
        assert state.level.on_plane(plane).camera_max_y == 320 - 240  # not the 128 px scenery's
    state.camera.cam_y_fp = 0
    state.camera._clamp_y(state.level, 240)
    assert state.camera.cam_y == zp.CAM_MIN_Y


def test_a_level_with_one_playfield_has_no_zoom(tmp_path) -> None:
    path = tmp_path / "ONE.WLD"
    path.write_bytes(backdrop_world([tp._plane0(), tp._plane2()], records=tp.RECORDS))
    level = load_level(path, playfield=0, hero_planes=(), backdrop_planes=(1,))
    assert level.zoom_planes == () and new_game_state(level).zoom_offset == 0
