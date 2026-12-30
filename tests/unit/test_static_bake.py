"""UPS-7: the static layers of a k x frame are baked once and copied by window; synthetic only.

The oracle is the plain path (``bake.ENABLED = False``): every frame below is drawn both ways
and compared word for word.  Nothing here times anything: the "is the bake used" tests count
operations (tile blits, slice writes, band builds).
"""

from __future__ import annotations

import dataclasses
import importlib
import random
from array import array
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.art import Cell
from lomax_modern.engine import Input, bake, new_game_state
from lomax_modern.engine.level import PlacedSprite
from lomax_modern.engine.state import CameraRig
from lomax_modern.renderer import Framebuffer, new_framebuffer
from tests.fixtures.finish import finish_state
from tests.fixtures.water import water_state, with_art
from tests.unit import scale_scenes
from tests.unit.scale_scenes import SCENES
from tests.unit.test_backdrop_render import RECORDS, make_level

R = importlib.import_module("lomax_modern.engine.render")
KS = (2, 4)


@pytest.fixture(autouse=True)
def _bake_on(monkeypatch):
    monkeypatch.setattr(bake, "ENABLED", True)


def _pixels(level, state, k: int, *, baked: bool) -> list[int]:
    bake.ENABLED = baked
    try:
        return list(R.render_tiles(level, state, sprite_scale=k).pixels)
    finally:
        bake.ENABLED = True


def _same(level, state, k: int) -> None:
    plain = _pixels(level, state, k, baked=False)
    baked = _pixels(level, state, k, baked=True)
    assert len(plain) == len(baked)
    assert baked == plain


# --- 1: the known-answer scenes (UPS-1's), baked == plain, at k = 2 and 4 -----------------


@pytest.mark.parametrize("k", KS)
@pytest.mark.parametrize("name", sorted(SCENES))
def test_scene_is_identical_with_and_without_the_bake(name: str, k: int, monkeypatch) -> None:
    monkeypatch.setattr(bake, "ENABLED", False)
    plain = SCENES[name](k)
    monkeypatch.setattr(bake, "ENABLED", True)
    baked = SCENES[name](k)
    assert (baked.width, baked.height) == (plain.width, plain.height)
    assert list(baked.pixels) == list(plain.pixels)


def test_the_scene_list_covers_the_cases_the_card_names() -> None:
    assert {
        "tiles", "backdrop_wrap_a", "backdrop_wrap_b", "sprite_mirrored",
        "pose_layers_own_palette", "alpha_sprite", "fade_in", "hud",
        "text_box_original", "full_level_426",
    } <= set(SCENES)  # fmt: skip


# --- 2: the window composite equals the plain composite -------------------------------------


def _random_bitmap(rng: random.Random, w: int, h: int, density: float, k: int, wrap):
    rows = [
        [R._CLEAR if rng.random() > density else rng.randrange(1, 60000) for _ in range(w)]
        for _ in range(h)
    ]
    return R._Bitmap(w, h, rows).scaled(k, *wrap)


@pytest.mark.parametrize("k", KS)
def test_composite_window_equals_composite_for_random_bitmaps(k: int) -> None:
    rng = random.Random(7)
    cases = 0
    for w, h, density in ((13, 7, 0.5), (5, 3, 1.0), (16, 9, 0.2), (3, 2, 0.7)):
        for wrap in ((True, True), (True, False), (False, True), (False, False)):
            bm = _random_bitmap(rng, w, h, density, k, wrap)
            for vw, vh in ((20, 12), (60, 9), (bm.width, bm.height), (7, 30), (3 * bm.width + 5, 6)):
                offsets = [(0, 0), (-1, -1), (bm.width, bm.height), (bm.width - 1, bm.height + 1)]
                offsets += [(rng.randrange(-3 * bm.width, 3 * bm.width), rng.randrange(-40, 40)) for _ in range(6)]
                for ox, oy in offsets:
                    ref = array("H", [0x1111]) * (vw * vh)
                    got = array("H", ref)
                    R._composite(ref, vw, vh, bm, ox, oy, *wrap)
                    bake.composite_window(got, vw, vh, bm, ox, oy, *wrap)
                    assert got == ref, (w, h, k, wrap, vw, vh, ox, oy)
                    cases += 1
    assert cases > 500


def test_composite_window_catches_a_wrong_offset() -> None:
    rng = random.Random(3)
    bm = _random_bitmap(rng, 13, 7, 0.6, 2, (True, True))
    ref = array("H", [1]) * (40 * 12)
    got = array("H", ref)
    R._composite(ref, 40, 12, bm, 5, 3, True, True)
    bake.composite_window(got, 40, 12, bm, 6, 3, True, True)
    assert got != ref


class _CountingArray(array):
    """An ``array('H')`` that counts slice writes (one per run copied)."""

    writes = 0

    def __setitem__(self, key, value):
        type(self).writes += 1
        super().__setitem__(key, value)


def test_a_periodic_layer_shorter_than_the_window_is_one_slice_per_row() -> None:
    """The sky (period 8 < window 40 here) is stored tiled: one write per row, wrap or not."""
    rng = random.Random(5)
    bm = _random_bitmap(rng, 4, 3, 1.0, 2, (True, True))  # fully opaque, 8 x 6
    vw, vh = 40, 12
    for ox in (0, 3, 7, 8, -5):
        _CountingArray.writes = 0
        pix = _CountingArray("H", [0] * (vw * vh))
        bake.composite_window(pix, vw, vh, bm, ox, 1, True, True)
        assert _CountingArray.writes == vh
        _CountingArray.writes = 0
        old = _CountingArray("H", [0] * (vw * vh))
        R._composite(old, vw, vh, bm, ox, 1, True, True)
        assert _CountingArray.writes > vh  # the plain path needs a copy per period
        assert pix == old


# --- 3: the tile plane --------------------------------------------------------------------


def _plane_level(tmp: Path, w: int = 60, h: int = 30):
    main = {
        "w": w,
        "h": h,
        "tiles": {
            **{(x, 12): 1 + x % 3 for x in range(w)},
            **{(x, 9): 4 for x in range(8, 14)},
            **{(x, 20): 5 for x in range(0, w, 3)},
            (20, 11): 5,
            (21, 11): 5,
            (w - 1, h - 1): 2,
            (0, 0): 3,
        },
    }
    return make_level(
        tmp, [main], (), records=RECORDS, tile_slots={1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
    )


def _plain_tiles(level, fb, cam_x: int, cam_y: int) -> None:
    """The plain tile loop of ``render_tiles`` (the oracle for ``TileBake.draw``)."""
    section = level.sections[level.playfield]
    plane = section.plane
    from lomax_modern.renderer import cached_head_palette565

    palette = cached_head_palette565(section.head, 1)
    vw, vh = fb.width, fb.height
    for cy in range(max(0, cam_y // 16), min(plane.height_cells - 1, (cam_y + vh - 1) // 16) + 1):
        for cx in range(max(0, cam_x // 16), min(plane.width_cells - 1, (cam_x + vw - 1) // 16) + 1):
            word = plane.at(cx, cy).tile_word
            if 0 <= word < len(section.tiles):
                fb.blit_tile(
                    section.tiles[word], level.cells, palette,
                    cx * 16 - cam_x, cy * 16 - cam_y, layout="2x2",
                )  # fmt: skip


@pytest.mark.parametrize("k", KS)
@pytest.mark.parametrize("view_w", (320, 426))
def test_tile_bake_equals_the_plain_tile_loop(k: int, view_w: int, tmp_path: Path) -> None:
    level = _plane_level(tmp_path)
    plane = level.sections[level.playfield].plane
    tb = bake.TileBake(level, k, 16)
    band_px = bake.BAND_CELLS * 16
    width_px = plane.width_cells * 16
    height_px = plane.height_cells * 16
    cams = [(0, 0), (1, 1), (band_px - 1, 8), (band_px, 8), (band_px + 7, 100),
            (width_px - view_w, height_px - 240), (width_px - view_w + 5, 3),
            (width_px, 0), (width_px + 50, 0), (-9, -7), (-view_w, 40), (-view_w - 1, 40),
            (100, -240), (100, height_px), (100, height_px - 5), (257, 129)]  # fmt: skip
    for cam_x, cam_y in cams:
        want = new_framebuffer(view_w, 240, 0x1234, k)
        got = new_framebuffer(view_w, 240, 0x1234, k)
        _plain_tiles(level, want, cam_x, cam_y)
        tb.draw(got, cam_x, cam_y)
        assert got.pixels == want.pixels, (k, view_w, cam_x, cam_y)


def test_the_bake_does_not_depend_on_the_view_width(tmp_path: Path) -> None:
    """Bands hold the same words whatever the window: only which bands a frame touches changes."""
    level = _plane_level(tmp_path)
    narrow, wide = bake.TileBake(level, 4, 16), bake.TileBake(level, 4, 16)
    for index in range(4):
        a, b = narrow._band(index), wide._band(index)
        assert a.rows == b.rows and a.buf == b.buf
    fb_n = new_framebuffer(320, 240, 0, 4)
    fb_w = new_framebuffer(426, 240, 0, 4)
    narrow.draw(fb_n, 300, 100)
    wide.draw(fb_w, 300, 100)
    for y in range(240 * 4):
        assert fb_w.pixels[y * 426 * 4 : y * 426 * 4 + 320 * 4] == fb_n.pixels[y * 320 * 4 : (y + 1) * 320 * 4]


def test_bands_are_built_lazily_kept_bounded_and_rebuilt_identically(tmp_path: Path) -> None:
    level = _plane_level(tmp_path, w=200)
    tb = bake.TileBake(level, 2, 16)
    fb = new_framebuffer(320, 240, 0, 2)
    tb.draw(fb, 0, 0)
    assert tb.builds == 2  # a 640 px window at x2 sees bands 0 and 1 only
    first = fb.pixels[:]
    for cam_x in range(0, 200 * 16 - 320, 97):  # sweep the whole level
        tb.draw(fb, cam_x, 0)
        assert len(tb.bands) <= 2 + bake.SPARE_BANDS + 1
    assert tb.builds > len(tb.bands)  # old bands were dropped ...
    again = new_framebuffer(320, 240, 0, 2)
    tb.draw(again, 0, 0)  # ... and one that is needed again is rebuilt the same
    assert again.pixels == first


def test_the_next_band_is_prefetched_a_few_rows_a_frame(tmp_path: Path) -> None:
    level = _plane_level(tmp_path, w=200)
    tb = bake.TileBake(level, 2, 16)
    fb = new_framebuffer(320, 240, 0, 2)
    tb.draw(fb, 0, 0)
    before = tb.builds
    steps = 0
    while tb.builds == before and steps < 100:
        tb.draw(fb, 0, 0)
        steps += 1
    plane_rows = level.sections[level.playfield].plane.height_cells
    assert 1 < steps <= -(-plane_rows // bake.PREFETCH_ROWS) + 1  # not all at once
    assert tb.builds == before + 1
    assert 2 in tb.bands  # the band right of the window (0 and 1 are in view)
    got = new_framebuffer(320, 240, 0, 2)
    want = new_framebuffer(320, 240, 0, 2)
    tb.draw(got, 2 * bake.BAND_CELLS * 16, 0)  # now it is used, not rebuilt
    assert tb.builds == before + 1 or tb.builds == before + 2  # at most one more (its neighbour)
    _plain_tiles(level, want, 2 * bake.BAND_CELLS * 16, 0)
    assert got.pixels == want.pixels


# --- 4: the bake cannot be bypassed unnoticed -----------------------------------------------


def _blit_tile_calls(monkeypatch) -> list[int]:
    calls: list[int] = []
    real = Framebuffer.blit_tile

    def spy(self, *args, **kw):
        calls.append(1)
        return real(self, *args, **kw)

    monkeypatch.setattr(Framebuffer, "blit_tile", spy)
    return calls


@pytest.mark.parametrize("k", KS)
def test_render_tiles_draws_no_tile_stamp_per_frame_when_baked(k: int, tmp_path: Path, monkeypatch) -> None:
    level = _plane_level(tmp_path)
    state = new_game_state(level, spawn_x=300.0, spawn_y=150.0)
    state.camera = CameraRig.snap(level, state.player, state.view_w)
    calls = _blit_tile_calls(monkeypatch)
    R.render_tiles(level, state, sprite_scale=k)
    R.render_tiles(level, state, sprite_scale=k)
    assert calls == []  # the baked frame draws the tile plane by window copies only
    bake_obj = bake.tile_bake(level, k, 16)
    assert bake_obj.builds >= 1  # ... and the bands exist
    monkeypatch.setattr(bake, "ENABLED", False)
    R.render_tiles(level, state, sprite_scale=k)
    assert len(calls) > 100  # the plain path blits every visible cell: this is what a bypass costs


def test_k1_is_untouched(tmp_path: Path, monkeypatch) -> None:
    level = _plane_level(tmp_path)
    state = new_game_state(level, spawn_x=300.0, spawn_y=150.0)
    state.camera = CameraRig.snap(level, state.player, state.view_w)
    calls = _blit_tile_calls(monkeypatch)
    one = R.render_tiles(level, state)
    assert len(calls) > 100  # k == 1 still blits every cell
    assert not bake._BAKES  # ... and builds no bake
    monkeypatch.setattr(bake, "ENABLED", False)
    assert R.render_tiles(level, state).pixels == one.pixels


@pytest.mark.parametrize("fade", [0, 20])
def test_a_wide_view_at_k1_is_words_and_the_same_picture(fade: int, tmp_path: Path, monkeypatch) -> None:
    """Widescreen at k = 1: a list made the fade and the window's conversion a step per pixel."""
    level = _plane_level(tmp_path)
    state = new_game_state(level, spawn_x=300.0, spawn_y=150.0, view_w=426)
    state.camera = CameraRig.snap(level, state.player, state.view_w)
    state.fade_eval = -fade  # the exit fade, on the finished frame
    calls = _blit_tile_calls(monkeypatch)
    wide = R.render_tiles(level, state)
    assert isinstance(wide.pixels, array) and calls == []
    monkeypatch.setattr(bake, "ENABLED", False)
    plain = R.render_tiles(level, state)
    assert isinstance(plain.pixels, list) and list(wide.pixels) == plain.pixels


def test_backdrop_layers_write_far_fewer_slices_than_the_plain_composite(tmp_path: Path) -> None:
    """Counting slice writes of one backdrop frame: the sky alone drops from a copy per period to one."""
    level = scale_scenes._backdrop_level(tmp_path)
    cache = R.backdrop_cache(level)
    counts = {}
    for enabled in (False, True):
        bake.ENABLED = enabled
        fb = new_framebuffer(426, 240, R.COLOUR_SKY, 2)
        _CountingArray.writes = 0
        fb.pixels = _CountingArray("H", fb.pixels)
        cache.draw(fb, 437, 97, 7)
        counts[enabled] = (_CountingArray.writes, bytes(fb.pixels))
    bake.ENABLED = True
    assert counts[True][1] == counts[False][1]
    assert counts[True][0] < counts[False][0]


# --- 5: what moves is drawn live, over the baked plane ---------------------------------------


def _tile_art(state):
    """``state.level`` whose tile cell 0 is opaque (so the baked plane is under everything)."""
    pixels = bytes(0 if (x + y) % 4 == 0 else 1 + (x * 5 + y * 3) % 200 for y in range(8) for x in range(8))
    cells = (Cell(0, pixels), *state.level.cells[1:])
    state.level = dataclasses.replace(state.level, cells=cells)
    return state


@pytest.mark.parametrize("k", KS)
def test_water_is_drawn_live_over_and_under_the_baked_tiles(k: int, tmp_path: Path) -> None:
    state = _tile_art(with_art(water_state(tmp_path, feet=300.0)))
    seen = []
    for _ in range(6):  # the water animates: WAV1/BACK before the tiles, WAV2/WAV3 after
        state.tick(Input())
        seen.append(_pixels(state.level, state, k, baked=True))
        assert seen[-1] == _pixels(state.level, state, k, baked=False)
    assert len({tuple(f[::97]) for f in seen}) > 1  # the frames really differ (it moves)
    assert bake.tile_bake(state.level, k, 16).builds >= 1


@pytest.mark.parametrize("k", KS)
def test_the_finish_lift_is_drawn_live_over_the_baked_tiles(k: int, tmp_path: Path) -> None:
    state = _tile_art(finish_state(tmp_path))
    state.tick(Input(up=True))
    frames = []
    for _ in range(12):
        state.tick(Input())
        frames.append(_pixels(state.level, state, k, baked=True))
        assert frames[-1] == _pixels(state.level, state, k, baked=False)
    assert frames[0] != frames[-1]


@pytest.mark.parametrize("k", KS)
def test_a_moving_mega_platform_is_drawn_live_and_nothing_is_rebaked(k: int, tmp_path: Path) -> None:
    from tests.unit.test_mega_world import _mega, _state

    state = _tile_art(_state(tmp_path, [_mega(p=(64, 3, 0, 0, 0))]))
    level = state.level
    plane_before = level.sections[level.playfield].plane.cells
    frames = []
    first_band = None
    for _ in range(30):
        state.tick(Input())
        got = _pixels(state.level, state, k, baked=True)
        assert got == _pixels(state.level, state, k, baked=False)
        frames.append(got)
        band = bake.tile_bake(state.level, k, 16).bands[0]
        first_band = band if first_band is None else first_band
        assert band is first_band  # the band was not rebuilt while the platform moved
    assert len({tuple(f[::211]) for f in frames}) > 1 or frames[0] != frames[-1]
    assert state.level.sections[state.level.playfield].plane.cells is plane_before  # same tuple


@pytest.mark.parametrize("k", KS)
def test_rotated_trees_are_drawn_live_over_the_baked_tiles(k: int, tmp_path: Path, monkeypatch) -> None:
    """A tree turns each tick: ``tree_draw_sprites``'s sprites go through the live placed draw."""
    state = _tile_art(finish_state(tmp_path))
    cam = state.camera
    x, y = cam.cam_x + 90, cam.cam_y + 100
    entry = SimpleNamespace(name="Tree", x=x, y=y)
    frames = []
    for turn in (0, 90, 250, 700):
        sprite = PlacedSprite(
            entry, x, y, 6, 4, tuple(range(1, 25)), 3, rot=turn, pivot=(x + 2, y)
        )
        monkeypatch.setattr(R, "tree_draw_sprites", lambda _l, _s, sprites, _y, s=sprite: [*sprites, s])
        frames.append(_pixels(state.level, state, k, baked=True))
        assert frames[-1] == _pixels(state.level, state, k, baked=False)
    assert len({tuple(f) for f in frames}) > 1


# --- 6: nothing in the engine edits the tile plane ----------------------------------------


def test_the_tile_plane_is_immutable_data(tmp_path: Path) -> None:
    level = _plane_level(tmp_path)
    plane = level.sections[level.playfield].plane
    with pytest.raises(dataclasses.FrozenInstanceError):
        plane.cells = ()  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        plane.cells[0].tile_word = 7  # type: ignore[misc]
    assert isinstance(plane.cells, tuple)
    assert isinstance(level.cells, tuple) and isinstance(level.sections[level.playfield].tiles, tuple)


def test_a_new_level_object_gets_its_own_bake(tmp_path: Path) -> None:
    level = _plane_level(tmp_path)
    again = dataclasses.replace(level)
    a, b = bake.tile_bake(level, 2, 16), bake.tile_bake(again, 2, 16)
    assert a is not b and a is bake.tile_bake(level, 2, 16)
    assert bake.tile_bake(level, 4, 16) is not a  # one bake per scale
