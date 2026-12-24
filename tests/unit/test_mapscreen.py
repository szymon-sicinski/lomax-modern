"""MAP-06: the map's data, on a tiny fabricated plane (no game data)."""

from __future__ import annotations

import pytest

from lomax_modern import art, wld
from lomax_modern.anim_nmy import GnmyEntry
from lomax_modern.engine import mapscreen
from lomax_modern.engine.mapscreen import Rect, camera_x

EMPTY, LEFT_DOT, RIGHT_DOT = 0, 1, 2


def _cells() -> tuple[art.Cell, ...]:
    """Cell 0 empty, cell 1 with one opaque pixel in its column 0, cell 2 in column 5."""
    pixels = [bytearray(art.CELL_SIZE) for _ in range(3)]
    pixels[LEFT_DOT][0] = 1
    pixels[RIGHT_DOT][5] = 1
    return tuple(art.Cell(i, bytes(p)) for i, p in enumerate(pixels))


def _tile(index: int, *slots: tuple[int, int]) -> art.TileRecord:
    return art.TileRecord(index, tuple(art.TileSlot(c, f) for c, f in slots))


def _picture(*words: int) -> art.PlaneSection:
    """A one-row plane of the given tile words."""
    blank = (EMPTY, 0)
    tiles = (
        _tile(0, blank, blank, blank, blank),
        _tile(1, blank, blank, (RIGHT_DOT, 0), blank),  # third slot = right column
        _tile(2, (LEFT_DOT, art.FLIP_H), blank, blank, blank),
        _tile(3, blank, (RIGHT_DOT, 0), blank, blank),  # second slot = lower left
    )
    plane = art.MapPlane(len(words), 1, tuple(art.MapCell(w, 0) for w in words), b"")
    chunk = wld.Chunk("HEAD", b"HEAD", 0, b"", 0)
    return art.PlaneSection(chunk, chunk, chunk, tiles, plane)


def _placement(name: str, x: int, y: int, *params: int) -> GnmyEntry:
    return GnmyEntry(0, 0, x, y, 0, params, None, name)


PLACEMENTS = (
    _placement("Little Hero", 300, 150, 3),
    _placement("Music", 0, 0, 18),
    _placement("Little Hero", 88, 181, 1),
    _placement("MapTrapdoor", 53, 53),
    _placement("Little Hero", 460, 170, 2),
)


def _data(view_w: int):
    palette = art.Palette(1, ((0, 0, 0),) * 256)
    return mapscreen.map_data(_picture(*[1] * 30), _cells(), palette, PLACEMENTS, view_w)


def test_nodes_are_in_section_order_not_file_or_x_order() -> None:
    assert _data(320).nodes == ((88, 181), (460, 170), (300, 150))


@pytest.mark.parametrize("numbers", [(1, 3), (1, 1), (2, 3)])
def test_p1_values_must_count_from_one(numbers: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="p1"):
        mapscreen.node_positions([_placement("Little Hero", 0, 0, n) for n in numbers])


def test_a_world_without_nodes_or_crate_is_refused() -> None:
    with pytest.raises(ValueError, match="Little Hero"):
        mapscreen.node_positions([])
    with pytest.raises(ValueError, match="MapTrapdoor"):
        mapscreen.map_data(
            _picture(0), _cells(), art.Palette(1, ()), [_placement("Little Hero", 0, 0, 1)], 320
        )


@pytest.mark.parametrize(
    ("words", "width"),
    [
        ((0, 0), 0),
        ((1, 0, 0), 14),  # right-hand slot: 8 + 5 + 1
        ((0, 2, 0), 16 + 8),  # flipped: column 0 becomes column 7
        ((0, 0, 3), 32 + 6),
        ((3, 1), 16 + 14),
        ((1, 99), 14),  # a word outside the tile bank draws nothing
    ],
)
def test_painted_width_is_the_rightmost_opaque_pixel(words, width) -> None:
    assert mapscreen.painted_width(_picture(*words), _cells()) == width


@pytest.mark.parametrize(
    ("focus", "view_w", "picture_w", "want"),
    [
        (88, 320, 716, 0),
        (160, 320, 716, 0),
        (161, 320, 716, 1),
        (230, 320, 716, 70),
        (661, 320, 716, 396),  # clamped at the right edge
        (213, 426, 716, 0),
        (300, 426, 716, 87),
        (661, 426, 716, 290),
        (999, 320, 321, 1),  # picture 1 px wider than the view
        (999, 426, 427, 1),
        (999, 321, 320, 0),  # view 1 px wider than the picture
        (999, 427, 426, 0),
    ],
)
def test_camera_follows_and_clamps(focus, view_w, picture_w, want) -> None:
    assert camera_x(focus, view_w, picture_w) == want


def test_screen_positions_at_320() -> None:
    data = _data(320)
    assert (data.plane_w, data.plane_h) == (480, 16)
    assert data.picture_w == 29 * 16 + 14
    assert data.crate == (50, 53)
    assert data.panel == Rect(177, 39, 134, 38)
    assert data.panel_inner == Rect(180, 42, 128, 32)
    assert data.left_arrow == Rect(100, 15, 13, 9)
    assert data.right_arrow == Rect(207, 15, 13, 9)
    assert data.panel_frame_separable


def test_a_wider_view_keeps_crate_left_panel_right_arrows_centred() -> None:
    data, base = _data(426), _data(320)
    assert data.nodes == base.nodes
    assert data.crate == base.crate
    assert data.panel == Rect(283, 39, 134, 38)
    assert data.panel_inner == Rect(286, 42, 128, 32)
    assert (data.left_arrow.x, data.right_arrow.x) == (153, 260)
