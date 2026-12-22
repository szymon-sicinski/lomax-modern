"""UPS-3: ``--sprite-scale 4`` (EPX twice) and the byte-plane fast fade; synthetic fixtures only."""

from __future__ import annotations

from array import array

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.cli import main
from lomax_modern.engine.entry import _fade_tables
from lomax_modern.engine.render import _CLEAR, _Bitmap
from lomax_modern.renderer import Stamp, _scale_stamp, mix565, new_framebuffer
from lomax_modern.upscale import epx2, epx_flat, epx_passes
from tests.unit.test_sprite_scale import _play

# 7 x 5, asymmetric, with clear holes and diagonal / L features so EPX fires on both passes.
_GRID = [
    [None, 3, 3, None, None, 5, 5],
    [3, 3, 7, 7, None, 5, 9],
    [None, 7, 7, 9, 9, 9, None],
    [4, None, 7, None, 9, 5, 5],
    [4, 4, None, None, None, None, 5],
]
_W, _H = 7, 5


def _stamp_from_grid(grid, w: int, h: int, offset: int = 0) -> Stamp:
    runs = []
    for y, row in enumerate(grid):
        x = 0
        while x < w:
            if row[x] is None:
                x += 1
                continue
            start = x
            while x < w and row[x] is not None:
                x += 1
            runs.append((y, start, x, tuple(v + offset for v in row[start:x])))
    return Stamp(w, h, tuple(runs))


def _grid_of(stamp: Stamp) -> list[list]:
    grid: list[list] = [[None] * stamp.width for _ in range(stamp.height)]
    for dy, dx, end, words in stamp.runs:
        grid[dy][dx:end] = list(words)
    return grid


def test_scale_stamp_4_is_epx_twice() -> None:
    stamp = _stamp_from_grid(_GRID, _W, _H)
    once = epx2(_GRID, _W, _H, None)
    want = epx2(once, 2 * _W, 2 * _H, None)
    assert want != [[v for v in r for _ in (0, 1)] for r in once for _ in (0, 1)]  # pass 2 fires
    big = _scale_stamp(stamp, 4)
    assert (big.width, big.height) == (4 * _W, 4 * _H)
    assert _grid_of(big) == want
    assert _grid_of(_scale_stamp(stamp, 2)) == once


def test_two_stamps_do_not_cross_talk() -> None:
    a = _stamp_from_grid(_GRID, _W, _H, 0)
    b = _stamp_from_grid(_GRID, _W, _H, 1000)
    ga, gb = _grid_of(_scale_stamp(a, 4)), _grid_of(_scale_stamp(b, 4))
    for ra, rb in zip(ga, gb, strict=True):
        assert [None if v is None else v + 1000 for v in ra] == rb
    assert all(v < 1000 for r in ga for v in r if v is not None)
    assert all(v >= 1000 for r in gb for v in r if v is not None)


def test_bitmap_scaled_4_matches_epx_twice() -> None:
    rows = [[_CLEAR if v is None else v for v in r] for r in _GRID]
    for wrap_x, wrap_y in ((False, False), (True, False), (False, True), (True, True)):
        bm = _Bitmap(_W, _H, [r[:] for r in rows])
        got = bm.scaled(4, wrap_x, wrap_y)
        want = epx2(
            epx2(rows, _W, _H, _CLEAR, wrap_x=wrap_x, wrap_y=wrap_y),
            2 * _W, 2 * _H, _CLEAR, wrap_x=wrap_x, wrap_y=wrap_y,
        )  # fmt: skip
        assert (got.width, got.height) == (4 * _W, 4 * _H)
        assert [list(r) for r in got.rows] == [[0 if v == _CLEAR else v for v in r] for r in want]
        for y, r in enumerate(want):
            opaque = [x for x, v in enumerate(r) if v != _CLEAR]
            assert [x for a, b in got.runs[y] for x in range(a, b)] == opaque
        assert all(type(r) is array for r in got.rows)


def test_epx_flat_matches_epx_passes() -> None:
    flat = [-1 if v is None else v for r in _GRID for v in r]
    grid = [[-1 if v is None else v for v in r] for r in _GRID]
    got, gw, gh = epx_flat(flat, _W, _H, -1, 2)
    want = epx_passes(grid, _W, _H, -1, 2)
    assert (gw, gh) == (4 * _W, 4 * _H)
    assert got == [v for r in want for v in r]


class _Pal:
    def word(self, i: int) -> int:
        return (i * 2111 + 5) & 0xFFFF


@pytest.mark.parametrize("immutable", [True, False])
def test_blit_sprite_alpha_at_4_matches_reference(immutable: bool) -> None:
    t = 255
    flat = [t if v is None else v for r in _GRID for v in r]
    indices = bytes(flat) if immutable else flat
    fb = new_framebuffer(12, 9, 0x1234, 4)
    fb.blit_sprite_alpha(indices, _W, _H, _Pal(), 2, 3, 138, transparent_index=t)
    ref = [0x1234] * (48 * 36)
    big, bw, bh = epx_flat(flat, _W, _H, t, 2)
    for y in range(bh):
        for x in range(bw):
            i = big[y * bw + x]
            if i != t:
                ref[(12 + y) * 48 + 8 + x] = mix565(_Pal().word(i), 0x1234, 138)
    assert list(fb.pixels) == ref
    # the same immutable art drawn at k=2 and again at k=4 must not hit the k=2 cache entry
    fb2 = new_framebuffer(12, 9, 0x1234, 2)
    fb2.blit_sprite_alpha(indices, _W, _H, _Pal(), 2, 3, 138, transparent_index=t)
    fb.fill_all(0x1234)
    fb.blit_sprite_alpha(indices, _W, _H, _Pal(), 2, 3, 138, transparent_index=t)
    assert list(fb.pixels) == ref


def test_new_framebuffer_4_and_3() -> None:
    fb = new_framebuffer(5, 3, 7, 4)
    assert (fb.pw, fb.ph, fb.scale) == (20, 12, 4)
    with pytest.raises(ValueError, match="1, 2 or 4"):
        new_framebuffer(5, 3, 0, 3)


def test_remap_is_the_plain_map() -> None:
    fb = new_framebuffer(6, 5, 0, 4)
    for y in range(5):
        for x in range(6):
            fb.set(x, y, (x * 3 + (y // 2) * 5) % 11)
    base = [(i * 7 + 1) & 0xFFFF for i in range(11)]
    for mapping in (dict(enumerate(base)), base, tuple(base)):
        old = array("H", map(mapping.__getitem__, fb.pixels))
        fb2 = new_framebuffer(6, 5, 0, 4)
        fb2.pixels = array("H", fb.pixels)
        fb2.remap(mapping)
        assert fb2.pixels == old
        assert isinstance(fb2.pixels, array) and fb2.pixels.typecode == "H"


@pytest.mark.parametrize("step", [1, 17, 40, 63])
@pytest.mark.parametrize("k", [2, 4])
def test_fade_rgb_equals_dict_remap_for_every_word(k: int, step: int) -> None:
    """The byte-plane fade gives the old dict result for ALL 65536 RGB565 words."""
    red, green, blue = _fade_tables(step)
    fb = new_framebuffer(256, 64, 0, k)  # physical k*256 x k*64 >= 65536 words
    n = len(fb.pixels)
    words = [i % 65536 for i in range(n)]
    fb.pixels = array("H", words)
    expect = array(
        "H",
        (red[(w >> 11) & 31] | green[(w >> 5) & 63] | blue[w & 31] for w in words),
    )
    fb.fade_rgb(red, green, blue)
    assert fb.pixels == expect
    assert fb.pixels.typecode == "H" and len(fb.pixels) == n


def test_cli_sprite_scale_4_with_authentic_exits_2(tmp_path, capsys) -> None:
    code = main(["play", str(tmp_path), "--authentic", "--sprite-scale", "4"])
    assert code == 2
    assert "--authentic cannot be combined with --sprite-scale" in capsys.readouterr().err


def test_parser_accepts_sprite_scale_4() -> None:
    assert hasattr(cli, "build_parser")
    args = cli.build_parser().parse_args(["play", "x", "--sprite-scale", "4"])
    assert args.sprite_scale == "4"


# --- window planning at k = 4 (source 1280x960; known answers from plan_layout) ---------------

_SURFACES = ((1920, 1080), (2560, 1440), (3840, 2160))


@pytest.mark.parametrize(
    ("surface", "scale", "x", "y", "w", "h"),
    [
        ((1920, 1080), 1, 320, 60, 1280, 960),  # integer 1x, letterboxed
        ((2560, 1440), 1, 640, 240, 1280, 960),
        ((3840, 2160), 2, 640, 120, 2560, 1920),
    ],
)
def test_plan_layout_for_the_4x_source(surface, scale, x, y, w, h) -> None:
    got = sdl_window.plan_layout((1280, 960), surface)
    assert (got.scale, got.x, got.y, got.width, got.height) == (scale, x, y, w, h)


@pytest.mark.parametrize(
    ("surface", "prescale", "x", "y", "w", "h"),
    [
        ((1920, 1080), 1, 240, 0, 1440, 1080),  # 1.125x
        ((2560, 1440), 1, 320, 0, 1920, 1440),  # 1.5x
        ((3840, 2160), 2, 480, 0, 2880, 2160),  # 2.25x
    ],
)
def test_plan_sharp_layout_for_the_4x_source(surface, prescale, x, y, w, h) -> None:
    got = sdl_window.plan_sharp_layout((1280, 960), surface)
    assert (got.prescale, got.x, got.y, got.width, got.height) == (prescale, x, y, w, h)
    assert got.linear_pass is True  # none of these fits is an integer


@pytest.mark.parametrize("surface", _SURFACES)
def test_scanlines_are_refused_at_4x_up_to_4k(surface) -> None:
    """The integer-scale rule needs a window of 3x the 1280x960 source: beyond a 4K display."""
    lay = sdl_window.plan_layout((1280, 960), surface)
    assert sdl_window.scanline_refusal((1280, 960), (lay.width, lay.height)) is not None
    assert sdl_window.scanline_refusal((1280, 960), (3840, 2880)) is None


def test_4x_widescreen_source_width_follows_view_w(tmp_path, monkeypatch) -> None:
    code, created = _play(
        tmp_path, monkeypatch, "--sprite-scale", "4", "--widescreen", "16:9"
    )
    assert code == 0
    assert created[-1].opened_source == (1704, 960)  # 426 * 4 x 240 * 4
    assert all(f.scale == 4 and f.height == 960 for f in created[-1].presented)


def test_4x_play_warns_once_and_presents_4x(tmp_path, monkeypatch, capsys) -> None:
    code, created = _play(tmp_path, monkeypatch, "--sprite-scale", "4")
    assert code == 0
    assert created[-1].source_size == (1280, 960)
    assert all(f.scale == 4 for f in created[-1].presented)
    err = capsys.readouterr().err
    assert err.count("sprite scale 4 may not reach 60 fps on this machine") == 1


def test_2x_play_has_no_fps_warning(tmp_path, monkeypatch, capsys) -> None:
    code, _ = _play(tmp_path, monkeypatch, "--sprite-scale", "2")
    assert code == 0
    assert "may not reach 60 fps" not in capsys.readouterr().err
