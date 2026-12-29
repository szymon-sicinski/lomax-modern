"""The rows above a plane whose scroll y is negative stay unwritten (§2.11.a), synthetic only.

The original's plane blit truncates a negative scroll y toward zero and, unlike x, takes no
extra tile row (``0x40D30C``-``0x40D344``), so what is behind the plane shows there.  Wrapping instead painted the plane's bottom rows across the top
of the view.  No game bytes: every world is built by ``tests.fixtures.synth``.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from lomax_modern.engine import load_level
from lomax_modern.engine.backdrop_geom import first_written_row
from lomax_modern.renderer import rgb15_to_rgb565
from tests.fixtures.synth import backdrop_palettes, backdrop_world

render_mod = importlib.import_module("lomax_modern.engine.render")

K7 = 7 << 4
RECORDS = [("ScrollMap", K7, [])]
VW, VH = 64, 48
HEIGHT_CELLS = 16  # plane height: 256 px
FILL = 0x1234


def colour(index: int) -> int:
    return rgb15_to_rgb565(backdrop_palettes()[1][index])


def scroll(y_offset: int):
    """A ``ScrollMap`` with ratios 0 and the given y offset (p5), as planes 15 of 1.x have."""
    return (0, 0, 0, 0, (0, 0, 0, 0, 0, y_offset & 0xFFFF, 0), None)


def world(tmp_path: Path, y_offset: int):
    """Plane 1 (near): tile 1 in its top row, tile 2 in its last two, scrolled by ``y_offset``.
    Plane 2 (far): tile 3 everywhere, fixed."""
    near = {
        "w": 8,
        "h": HEIGHT_CELLS,
        "tiles": {(x, y): t for x in range(8) for y, t in ((0, 1), (HEIGHT_CELLS - 2, 2), (HEIGHT_CELLS - 1, 2))},
        "gnmy": [scroll(y_offset)],
    }
    far = {"w": 8, "h": HEIGHT_CELLS, "tiles": {(x, y): 3 for x in range(8) for y in range(16)}}
    path = tmp_path / "W.WLD"
    path.write_bytes(
        backdrop_world(
            [{"w": 40, "h": 20}, near, far], records=RECORDS, tile_slots={1: 1, 2: 1, 3: 1}
        )
    )
    return load_level(path, playfield=0, backdrop_planes=(1, 2))


@pytest.mark.parametrize(
    ("scroll_y", "expected"),
    [
        (0, 0),
        (44, 0),
        (-1, 1),
        (-6, 6),
        (-16, 0),  # a whole tile: the row above is taken
        (-20, 4),
    ],
)
def test_first_written_row(scroll_y: int, expected: int) -> None:
    assert first_written_row(scroll_y) == expected


@pytest.mark.parametrize(("k", "words"), [(1, False), (1, True), (2, False), (4, False)])
@pytest.mark.parametrize("y_offset", [-6, -20])
def test_rows_above_a_negative_scroll_show_the_plane_behind(
    tmp_path: Path, k: int, words: bool, y_offset: int
) -> None:
    level = world(tmp_path, y_offset)
    # an array buffer (``words``, or any k > 1) takes ``bake.composite_window``
    fb = render_mod.new_framebuffer(VW, VH, FILL, k, words=words)
    render_mod.backdrop_cache(level).draw(fb, 0, 0, 0)
    rows = [set(fb.pixels[y * VW * k : (y + 1) * VW * k]) for y in range(VH * k)]
    gap = first_written_row(y_offset) * k
    far, bottom, top = colour(3), colour(2), colour(1)
    assert gap > 0
    assert all(r == {far} for r in rows[:gap]), "the near plane wrapped into the top rows"
    if y_offset == -6:  # plane row 0 starts right under the gap
        assert rows[gap] == {top}
    else:  # one tile further up: the plane's last tile row (16 px) starts at the gap
        assert rows[gap] == {bottom}
        assert rows[-y_offset * k] == {top}


def test_a_positive_scroll_still_wraps(tmp_path: Path) -> None:
    level = world(tmp_path, 256 - 8)  # the last 8 rows of the plane are on top of the view
    fb = render_mod.new_framebuffer(VW, VH, FILL, 1)
    render_mod.backdrop_cache(level).draw(fb, 0, 0, 0)
    assert set(fb.pixels[:VW]) == {colour(2)}
    assert set(fb.pixels[8 * VW : 9 * VW]) == {colour(1)}
