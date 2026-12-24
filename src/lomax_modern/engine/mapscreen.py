"""MAP-06: the data of the level map screen (no drawing, no input).

``docs/roadmap/57-map-and-autosave-milestone.md`` (D8, D9, Appendix A) and
``docs/file-formats.md`` §2.66.  Read from the user's ``MAP.WLD`` at run time:
the picture plane, the 21 journey nodes and the crate's height.  The other
screen positions are not in the world file; each constant below says where it
comes from.

Two coordinate systems:

* **plane** (world) pixels, independent of the view: :attr:`MapData.nodes`;
* **screen** pixels for the view width asked for: the crate, the panel and the
  arrows.  Draw them without subtracting the camera.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .. import art
from ..anim_nmy import GnmyEntry
from ..install import _child
from .hud import anchor_offset
from .level import CELL_PX, load_level

MAP_WORLD_NAME = "MAP.WLD"
NODE_RECORD = "Little Hero"
CRATE_RECORD = "MapTrapdoor"

#: ``MapTrapdoor`` overwrites its x with camera target + 50 every tick, so the
#: crate rests at this screen x whatever the placement says (§2.66.d) [V, M].
CRATE_SCREEN_X = 50

#: The password panel's window at 320 px, ``(x, y, width, height)``: the whole
#: frame and the grey inside it (§2.66.g, roadmap 57 A.5) [V, M].
PANEL_FRAME_320 = (177, 39, 134, 38)
PANEL_INNER_320 = (180, 42, 128, 32)

#: The arrows are new design: the original has none.  Port layout [H]: they end
#: a strip 120 px wide, centred, at y 8 ... 30 (the free sky of roadmap 57 A.3);
#: 13 x 9 is the size of the original ``STAR`` triangle (A.2) [M].
LABEL_STRIP_W = 120
ARROW_W, ARROW_H = 13, 9
ARROW_Y = 15


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class MapData:
    """What the map screen is drawn from.  Game pixels stay in memory only."""

    picture: art.PlaneSection
    cells: tuple[art.Cell, ...]
    palette: art.Palette
    view_w: int
    #: Declared size of the plane.
    plane_w: int
    plane_h: int
    #: Width up to the rightmost opaque pixel; the rest of the plane is empty
    #: (A.6).  This is the ``picture_w`` to give :func:`camera_x`.
    picture_w: int
    #: ``nodes[k]`` is section ``k``'s node, plane pixels (``p1`` = ``k + 1``,
    #: §2.66.a).  It is the placement point, which is the bottom centre of the
    #: miniature, not the middle of its sprite (A.4).
    nodes: tuple[tuple[int, int], ...]
    #: The crate's anchor, screen pixels, left-aligned in a wider view.
    crate: tuple[int, int]
    #: The panel, screen pixels, right-aligned in a wider view like the HUD.
    panel: Rect
    panel_inner: Rect
    left_arrow: Rect
    right_arrow: Rect
    #: D9: the frame is a window call of its own, so it can be drawn without the
    #: password caption and pad symbols; none of it is in the picture (A.5) [V, M].
    panel_frame_separable: bool = True


def camera_x(focus_x: int, view_w: int, picture_w: int) -> int:
    """The view's left edge: ``focus_x`` centred, clamped to the picture (D8, Q11).

    A view at least as wide as the picture stays at 0.
    """
    return max(0, min(focus_x - view_w // 2, picture_w - view_w))


def painted_width(section: art.PlaneSection, cells: Sequence[art.Cell]) -> int:
    """One past the rightmost opaque pixel column of the plane; 0 when all is empty."""
    edges: dict[int, int] = {}

    def tile_edge(word: int) -> int:
        edge = 0
        for slot, ref in enumerate(section.tiles[word].slots):
            if ref.index >= len(cells):
                continue
            left = slot // 2 * art.CELL_PIXELS  # column-major 2x2
            for row in art.flipped_rows(cells[ref.index], ref.flip):
                for x, value in enumerate(row):
                    if value != art.TRANSPARENT_INDEX:
                        edge = max(edge, left + x + 1)
        return edge

    plane = section.plane
    width = 0
    for y in range(plane.height_cells):
        for x in range(plane.width_cells):
            word = plane.at(x, y).tile_word
            if word >= len(section.tiles):
                continue
            if word not in edges:
                edges[word] = tile_edge(word)
            if edges[word]:
                width = max(width, x * CELL_PX + edges[word])
    return width


def node_positions(placements: Iterable[GnmyEntry]) -> tuple[tuple[int, int], ...]:
    """The ``Little Hero`` positions in section order (``p1`` 1, 2, ...), not file or x order."""
    heroes = [e for e in placements if e.name == NODE_RECORD]
    if not heroes:
        raise ValueError(f"no {NODE_RECORD!r} placement: is this the map world?")
    if any(not e.params for e in heroes):
        raise ValueError(f"a {NODE_RECORD!r} placement has no p1")
    heroes.sort(key=lambda e: e.params[0])
    numbers = [e.params[0] for e in heroes]
    if numbers != list(range(1, len(heroes) + 1)):
        raise ValueError(f"{NODE_RECORD!r} p1 values are not 1..{len(heroes)}: {numbers}")
    return tuple((e.x, e.y) for e in heroes)


def map_data(
    picture: art.PlaneSection,
    cells: tuple[art.Cell, ...],
    palette: art.Palette,
    placements: Sequence[GnmyEntry],
    view_w: int,
) -> MapData:
    """:class:`MapData` from an already decoded plane and its placements."""
    crate = next((e for e in placements if e.name == CRATE_RECORD), None)
    if crate is None:
        raise ValueError(f"no {CRATE_RECORD!r} placement: is this the map world?")
    right = anchor_offset("right", view_w)
    px, py, pw, ph = PANEL_FRAME_320
    ix, iy, iw, ih = PANEL_INNER_320
    strip_left = view_w // 2 - LABEL_STRIP_W // 2
    return MapData(
        picture=picture,
        cells=cells,
        palette=palette,
        view_w=view_w,
        plane_w=picture.plane.width_cells * CELL_PX,
        plane_h=picture.plane.height_cells * CELL_PX,
        picture_w=painted_width(picture, cells),
        nodes=node_positions(placements),
        crate=(CRATE_SCREEN_X, crate.y),
        panel=Rect(px + right, py, pw, ph),
        panel_inner=Rect(ix + right, iy, iw, ih),
        left_arrow=Rect(strip_left, ARROW_Y, ARROW_W, ARROW_H),
        right_arrow=Rect(strip_left + LABEL_STRIP_W - ARROW_W, ARROW_Y, ARROW_W, ARROW_H),
    )


def load_map_data(game_dir: str | Path, view_w: int) -> MapData:
    """Read ``WORLDS/MAP.WLD`` under ``game_dir`` (read-only)."""
    root = Path(game_dir)
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    level = load_level(_child(worlds, MAP_WORLD_NAME) or worlds / MAP_WORLD_NAME)
    return map_data(
        level.sections[level.playfield], level.cells, level.palette, level.gnmy, view_w
    )
