"""EPX 2x (UPS-2): the pure scaler and its per-asset application.  Synthetic fixtures only."""

from __future__ import annotations

import random
from array import array

import pytest

from lomax_modern.engine.render import _CLEAR, _Bitmap, _composite
from lomax_modern.renderer import (
    Stamp,
    _epx_stamp,
    _sprite_stamp,
    new_framebuffer,
)
from lomax_modern.upscale import epx2, epx2_flat
from tests.unit import scale_scenes
from tests.unit.scale_scenes import SCENES, pal


def grid_of(text: str) -> list[list[str]]:
    return [list(line) for line in text.split()]


def show(rows) -> list[str]:
    return ["".join(r) for r in rows]


def reference(grid, clear, wrap_x=False, wrap_y=False):
    """EPX from the public description, one pixel at a time with a neighbour function."""
    h, w = len(grid), len(grid[0])

    def at(x, y, dx, dy):
        nx, ny = x + dx, y + dy
        if not 0 <= nx < w:
            nx = nx % w if wrap_x else x
        if not 0 <= ny < h:
            ny = ny % h if wrap_y else y
        return grid[ny][nx]

    out = [[None] * (2 * w) for _ in range(2 * h)]
    for y in range(h):
        for x in range(w):
            p = grid[y][x]
            a, b, c, d = (
                at(x, y, 0, -1),
                at(x, y, 1, 0),
                at(x, y, -1, 0),
                at(x, y, 0, 1),
            )
            q = [p, p, p, p]
            if p != clear:
                if c == a and c != d and a != b and a != clear:
                    q[0] = a
                if a == b and a != c and b != d and b != clear:
                    q[1] = b
                if d == c and d != b and c != a and c != clear:
                    q[2] = c
                if b == d and b != a and d != c and d != clear:
                    q[3] = d
            out[2 * y][2 * x], out[2 * y][2 * x + 1] = q[0], q[1]
            out[2 * y + 1][2 * x], out[2 * y + 1][2 * x + 1] = q[2], q[3]
    return out


# --- hand-computed fixtures ------------------------------------------------------------------


def test_isolated_pixel_is_kept_as_a_block() -> None:
    out = epx2(grid_of("...\n.X.\n..."), 3, 3, "-")
    assert show(out) == ["......", "......", "..XX..", "..XX..", "......", "......"]


def test_diagonal_line_hand_computed() -> None:
    out = epx2(grid_of("X..\n.X.\n..X"), 3, 3, "-")
    assert show(out) == ["XX....", "X.X...", ".XXX..", "..XXX.", "...X.X", "....XX"]


def test_checkerboard_interior_blocks_stay_flat() -> None:
    grid = [["X" if (x + y) % 2 == 0 else "o" for x in range(4)] for y in range(4)]
    out = epx2(grid, 4, 4, "-")
    for y in (1, 2):
        for x in (1, 2):
            block = {out[2 * y + j][2 * x + i] for j in (0, 1) for i in (0, 1)}
            assert block == {grid[y][x]}
    assert out == reference(grid, "-")


def test_transparent_border_hand_computed() -> None:
    # '.' is clear.  The 2 x 2 figure ab/ba sits in a clear border.
    out = epx2(grid_of("....\n.ab.\n.ba.\n...."), 4, 4, ".")
    assert show(out) == [
        "........",
        "........",
        "..aabb..",
        "..abab..",
        "..baba..",
        "..bbaa..",
        "........",
        "........",
    ]


def test_epx_rules_on_a_corner_of_two_colours() -> None:
    # Rule 1 fires: C == A (both 'a'), D and B differ -> top-left takes 'a'.
    grid = grid_of("ba\nap")
    assert epx2(grid, 2, 2, "-") == reference(grid, "-")


@pytest.mark.parametrize(
    "wrap", [(False, False), (True, False), (False, True), (True, True)]
)
@pytest.mark.parametrize("seed", range(6))
def test_matches_an_independent_reference(seed: int, wrap) -> None:
    rng = random.Random(seed)
    w, h = rng.randint(1, 7), rng.randint(1, 7)
    grid = [[rng.choice("abc.") for _ in range(w)] for _ in range(h)]
    assert epx2(grid, w, h, ".", wrap_x=wrap[0], wrap_y=wrap[1]) == reference(
        grid, ".", *wrap
    )


def test_output_shape_and_values_come_from_the_input() -> None:
    rng = random.Random(7)
    grid = [[rng.choice("abcd.") for _ in range(9)] for _ in range(6)]
    out = epx2(grid, 9, 6, ".")
    assert len(out) == 12 and all(len(r) == 18 for r in out)
    assert {v for r in out for v in r} <= {v for r in grid for v in r}


def test_flat_in_flat_out_and_clear_stays_clear() -> None:
    assert show(epx2(grid_of("xxx\nxxx"), 3, 2, ".")) == ["xxxxxx"] * 4
    assert show(epx2(grid_of("...\n..."), 3, 2, ".")) == ["......"] * 4


def _embed(figure, ox, oy, size=14, bg="x"):
    field = [[bg] * size for _ in range(size)]
    for y, row in enumerate(figure):
        for x, v in enumerate(row):
            field[oy + y][ox + x] = v
    return field


def test_shift_equivariance() -> None:
    figure = grid_of("ab.\nbab\n.ba")
    a = epx2(_embed(figure, 3, 4), 14, 14, ".")
    b = epx2(_embed(figure, 7, 2), 14, 14, ".")

    def crop(out, ox, oy):
        return [
            r[2 * (ox - 1) : 2 * (ox + 4)] for r in out[2 * (oy - 1) : 2 * (oy + 4)]
        ]

    assert crop(a, 3, 4) == crop(b, 7, 2)


@pytest.mark.parametrize("wrap", [(False, False), (True, True)])
def test_mirror_equivariance(wrap) -> None:
    rng = random.Random(11)
    grid = [[rng.choice("abc.") for _ in range(6)] for _ in range(5)]
    out = epx2(grid, 6, 5, ".", wrap_x=wrap[0], wrap_y=wrap[1])
    mirrored = [r[::-1] for r in grid]
    assert epx2(mirrored, 6, 5, ".", wrap_x=wrap[0], wrap_y=wrap[1]) == [
        r[::-1] for r in out
    ]
    flipped = grid[::-1]
    assert epx2(flipped, 6, 5, ".", wrap_x=wrap[0], wrap_y=wrap[1]) == out[::-1]


@pytest.mark.parametrize("wrap", [(True, False), (False, True), (True, True)])
def test_wrap_equals_a_padded_then_cropped_reference(wrap) -> None:
    rng = random.Random(3)
    w, h = 5, 4
    grid = [[rng.choice("abc.") for _ in range(w)] for _ in range(h)]
    nx, ny = (3 if wrap[0] else 1), (3 if wrap[1] else 1)
    padded = [row * nx for row in grid] * ny
    big = epx2(padded, w * nx, h * ny, ".")
    ox, oy = (2 * w if wrap[0] else 0), (2 * h if wrap[1] else 0)
    crop = [r[ox : ox + 2 * w] for r in big[oy : oy + 2 * h]]
    assert epx2(grid, w, h, ".", wrap_x=wrap[0], wrap_y=wrap[1]) == crop


def test_flat_helper_matches_the_grid_function() -> None:
    values = [0, 1, 1, 0, 2, 1, 0, 0, 3, 3, 0, 1]
    flat, w2, h2 = epx2_flat(values, 4, 3, 0)
    rows = epx2([values[i : i + 4] for i in (0, 4, 8)], 4, 3, 0)
    assert (w2, h2) == (8, 6) and flat == [v for r in rows for v in r]


# --- stamps: no halo, no erosion ----------------------------------------------------------------


def _stamp_rows(stamp: Stamp):
    rows = [[None] * stamp.width for _ in range(stamp.height)]
    for dy, dx, end, words in stamp.runs:
        assert isinstance(words, array) and len(words) == end - dx
        rows[dy][dx:end] = list(words)
    return rows


def test_blob_in_a_transparent_border_has_no_halo_and_no_erosion() -> None:
    w, h = 8, 7
    idx = [0] * (w * h)
    blob = {(3, 2), (4, 2), (2, 3), (3, 3), (4, 3), (5, 3), (3, 4), (4, 5)}
    for x, y in blob:
        idx[y * w + x] = 1 + (x + 2 * y) % 3
    palette = pal(1)
    stamp = _epx_stamp(_sprite_stamp(tuple(idx), w, h, palette, 0))
    rows = _stamp_rows(stamp)
    assert (stamp.width, stamp.height) == (16, 14)
    opaque = 0
    for y in range(h):
        for x in range(w):
            block = [rows[2 * y + j][2 * x + i] for j in (0, 1) for i in (0, 1)]
            if (x, y) in blob:
                assert block.count(None) == 0  # a corner never takes clear
                opaque += 4
            else:
                assert block == [None] * 4  # clear stays clear: no halo
    assert opaque == 4 * len(blob)
    assert sum(len(wd) for *_, wd in stamp.runs) == opaque
    colours = {palette.words[i] for i in idx if i}
    assert {v for r in rows for v in r if v is not None} <= colours


def test_scaled_stamp_runs_are_physical_array_rows() -> None:
    stamp = _epx_stamp(_sprite_stamp((1, 0, 2, 3), 2, 2, pal(0), 0))
    assert all(isinstance(r[3], array) for r in stamp.runs)
    assert {r[0] for r in stamp.runs} <= set(range(4))


# --- layers: each upscaled with its own palette, and mirrored ------------------------------------

_LAYERS = (  # (indices, w, h, palette slot, x, y)
    (scale_scenes._BODY, 7, 9, 0, 2, 3),
    (scale_scenes._HELMET, 5, 3, 6, 4, 1),
    (scale_scenes._EXTRA_A, 3, 5, 3, 0, 5),
    (scale_scenes._EXTRA_B, 2, 6, 8, 8, 4),
)
_W, _H = 12, 12


def _mirror(indices, w, h):
    return tuple(i for y in range(h) for i in indices[y * w : (y + 1) * w][::-1])


def _draw_layers(layers, width_override=None):
    fb = new_framebuffer(_W, _H, 0x1234, 2)
    for indices, w, h, slot, x, y in layers:
        fb.blit_sprite(tuple(indices), w, h, pal(slot), x, y)
    return fb


def _expected_layers(layers):
    """Plain-Python: EPX in index space, then the layer's own palette, pasted in order."""
    out = [[0x1234] * (2 * _W) for _ in range(2 * _H)]
    for indices, w, h, slot, x, y in layers:
        flat, w2, h2 = epx2_flat(list(indices), w, h, 0)
        palette = pal(slot)
        for j in range(h2):
            for i in range(w2):
                v = flat[j * w2 + i]
                if v:
                    out[2 * y + j][2 * x + i] = palette.words[v]
    return [v for r in out for v in r]


def test_every_layer_is_upscaled_with_its_own_palette() -> None:
    fb = _draw_layers(_LAYERS)
    assert list(fb.pixels) == _expected_layers(_LAYERS)
    # a palette swap between two layers must be visible
    swapped = [
        (*_LAYERS[0][:3], 6, *_LAYERS[0][4:]),
        (*_LAYERS[1][:3], 0, *_LAYERS[1][4:]),
        *_LAYERS[2:],
    ]
    assert list(_draw_layers(swapped).pixels) != list(fb.pixels)


def test_mirror_of_the_upscaled_layer_is_the_upscaled_mirror() -> None:
    for indices, w, h, slot, *_ in _LAYERS:
        one = new_framebuffer(w, h, 0, 2)
        one.blit_sprite(tuple(indices), w, h, pal(slot), 0, 0)
        two = new_framebuffer(w, h, 0, 2)
        two.blit_sprite(_mirror(indices, w, h), w, h, pal(slot), 0, 0)
        rows_one = [one.pixels[y * 2 * w : (y + 1) * 2 * w] for y in range(2 * h)]
        rows_two = [two.pixels[y * 2 * w : (y + 1) * 2 * w] for y in range(2 * h)]
        assert [list(r)[::-1] for r in rows_one] == [list(r) for r in rows_two]


# --- backdrops: periodic layers have no seam ------------------------------------------------------


def _tile_bitmap(w=6, h=5, seed=2) -> _Bitmap:
    rng = random.Random(seed)
    rows = [[rng.choice((_CLEAR, 100, 200, 300)) for _ in range(w)] for _ in range(h)]
    return _Bitmap(w, h, rows)


@pytest.mark.parametrize("offset", [(0, 0), (3, 2), (5, 7), (11, 9)])
def test_periodic_backdrop_equals_the_cropped_whole_map(offset) -> None:
    bm = _tile_bitmap()
    big = bm.scaled(2, True, True)
    w, h = bm.width, bm.height
    tiled = [row * 3 for row in bm.rows] * 3
    whole = epx2(tiled, 3 * w, 3 * h, _CLEAR)
    centre = [r[2 * w : 4 * w] for r in whole[2 * h : 4 * h]]
    assert [list(r) for r in big.rows] == [
        [0 if v == _CLEAR else v for v in r] for r in centre
    ]
    vw, vh = 30, 20
    pix = array("H", [7]) * (vw * vh)
    _composite(pix, vw, vh, big, offset[0], offset[1], True, True)
    for sy in range(vh):
        for sx in range(vw):
            v = centre[(sy + offset[1]) % (2 * h)][(sx + offset[0]) % (2 * w)]
            assert pix[sy * vw + sx] == (7 if v == _CLEAR else v)


def test_non_wrapping_axis_clamps() -> None:
    bm = _tile_bitmap()
    clamp = bm.scaled(2, False, False)
    assert [list(r) for r in clamp.rows] != [
        list(r) for r in bm.scaled(2, True, True).rows
    ]
    expected = epx2(bm.rows, bm.width, bm.height, _CLEAR)
    assert [list(r) for r in clamp.rows] == [
        [0 if v == _CLEAR else v for v in r] for r in expected
    ]
    # opaque runs mirror the _CLEAR marks of the scaled grid
    for y, runs in enumerate(clamp.runs):
        opaque = [x for a, b in runs for x in range(a, b)]
        assert opaque == [x for x, v in enumerate(expected[y]) if v != _CLEAR]


# --- frames --------------------------------------------------------------------------------------


def test_widescreen_426_frame_is_852_by_480() -> None:
    two = SCENES["full_level_426"](2)
    assert (two.width, two.height) == (426, 240)
    assert len(two.pixels) == 852 * 480
    fb = new_framebuffer(426, 240, 0, 2)
    assert (fb.pw, fb.ph) == (852, 480) and len(fb.to_bytes()) == 852 * 480 * 2


@pytest.mark.parametrize("name", sorted(SCENES))
def test_no_new_colours_at_2x(name: str) -> None:
    one, two = SCENES[name](1), SCENES[name](2)
    assert set(two.pixels) <= set(one.pixels)


def test_rotated_sprite_draws_at_2x_as_nearest_blocks_with_input_colours_only() -> None:
    """Rotated trees: UPS-2 measured upscale-then-rotate too slow, so they stay rotate-then-block."""
    one, two = SCENES["placed_rotated"](1), SCENES["placed_rotated"](2)
    assert len(two.pixels) == 4 * one.width * one.height
    assert set(two.pixels) <= set(one.pixels)
    assert list(two.pixels) == scale_scenes_replicate(one)


def scale_scenes_replicate(one):
    out = []
    for y in range(one.height):
        row = [
            one.pixels[y * one.width + x] for x in range(one.width) for _ in range(2)
        ]
        out.extend(row)
        out.extend(row)
    return out
