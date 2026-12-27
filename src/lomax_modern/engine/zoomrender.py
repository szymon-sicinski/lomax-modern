"""The world picture of a zoom section (2.0, 2.1, 4.0; §2.69): the playfields in depth, the hero
between them and the 3-D footbridges.

Every drawn thing gets the original's draw bucket (:func:`zoomplane.plane_depth` plus the sprite
depth of §2.11.b) and the buckets are drawn in order.  A plane other than the hero's is drawn from
its dormant objects.  The single-playfield sections never come here.
"""

from __future__ import annotations

from copy import copy
from typing import TYPE_CHECKING

from . import quad
from .bridge import MARKER_DY_HERE, MARKER_DY_NEXT, blit_shift, bridge_nodes
from .zoomplane import (
    DEPTH_MIN,
    DEPTH_STEP,
    ZOOM_1,
    ZoomFramebuffer,
    draw_zoom_tiles,
    hero_crossing_view,
    plane_depth,
    plane_offsets,
    visible_planes,
)

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState

#: Buckets relative to the plane's own: its things behind the hero, he himself, those in front.
BEHIND, HERO, FRONT = 3, 6, 8
#: [M] The markers of a ``Bridge``: depth index 7 in its plane, 4 in the next one.
MARKER_HERE, MARKER_NEXT = 2, 12


def plane_view(state: GameState, plane: int) -> GameState:
    """``state`` as the draw functions of ``plane`` need it: that plane's objects and level."""
    if plane == state.player.plane:
        return state
    view = copy(state)
    dormant = state.plane_state(plane)
    for name in vars(dormant):
        setattr(view, name, getattr(dormant, name))
    view.level = state.level.on_plane(plane)
    return view


def draw_zoom_world(
    fb, level: Level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int
) -> None:
    from .render import (  # not at the top: render imports this module
        _draw_behind_hero,
        _draw_hero,
        _draw_over_hero,
        _draw_tile_plane,
        _draw_under_tiles,
        _tile_slot,
        draw_placed_sprites,
    )

    w = state.zoom_offset
    planes = level.zoom_planes
    crossing = state.crossing
    ops: list[tuple[int, object]] = []

    def view_of(zoom: int, dy: int = 0):
        """``(framebuffer, camera x, camera y)`` to draw plane pixels at ``zoom``."""
        if zoom == ZOOM_1 and not dy:
            return fb, cam_x, cam_y
        view = ZoomFramebuffer(fb, zoom, plane_offsets(zoom, cam_x, cam_y, fb.width), dy)
        return view, view.cam_x, view.cam_y

    for n, depth, zoom in visible_planes(len(planes), w):
        number = planes[n]
        target, cx, cy = view_of(zoom)
        if number not in level.hero_planes:  # scenery: tiles only

            def scenery(number=number, zoom=zoom):
                offset = plane_offsets(zoom, cam_x, cam_y, fb.width)
                draw_zoom_tiles(
                    fb, level, number, zoom, offset, lambda r: _tile_slot(r, level.cells)
                )

            ops.append((depth, scenery))
            continue
        view = plane_view(state, number)
        live = view is state
        args = (target, view.level, view, palettes, sprite_palette, cx, cy)

        def tiles(args=args, number=number, zoom=zoom):
            _draw_under_tiles(*args)
            if zoom == ZOOM_1:
                _draw_tile_plane(*args)
            else:
                offset = plane_offsets(zoom, cam_x, cam_y, fb.width)
                draw_zoom_tiles(fb, level, number, zoom, offset)

        ops.append((depth, tiles))
        ops.append((depth + BEHIND, lambda a=args, v=live: _draw_behind_hero(*a, v)))
        ops.append((depth + FRONT, lambda a=args, v=live: _draw_over_hero(*a, v)))
        if live and crossing is None:
            ops.append((depth + HERO, lambda a=args: _draw_hero(*a)))
        for source, dy, at in (
            (number, MARKER_DY_HERE, MARKER_HERE),
            (number - 1, MARKER_DY_NEXT, MARKER_NEXT),
        ):
            if source in level.hero_planes:
                sprites = bridge_markers(level.on_plane(source))

                def markers(sprites=sprites, target=target, cx=cx, cy=cy - dy):
                    draw_placed_sprites(
                        target, sprites, sprite_palette, cx, cy, palettes=palettes
                    )

                if sprites:
                    ops.append((depth + at, markers))

    for n, number in enumerate(planes):
        # [V] 0x40F36C: a bridge (``+0x74`` set) is drawn even when its plane has passed the viewer,
        # so the way back stays in sight; its quads have their own range (:mod:`quad`).
        if number in level.hero_planes and plane_depth(DEPTH_STEP * n, w) > DEPTH_MIN:
            for bucket, runs in footbridges(plane_view(state, number), n, cam_x, cam_y, fb.width):
                ops.append((bucket, lambda r=runs: draw_runs(fb, r)))

    if crossing is not None and crossing.plane in planes:
        zoom, bucket = hero_crossing_view(crossing.seen, planes.index(crossing.plane), w)
        target, cx, cy = view_of(zoom, -blit_shift(crossing.seen))
        ops.append(
            (
                bucket,
                lambda: _draw_hero(
                    target, level, state, palettes, sprite_palette, cx, cy
                ),
            )
        )
    ops.sort(key=lambda op: op[0])  # stable: equal buckets keep the order above
    for _bucket, draw in ops:
        draw()


def bridge_markers(level: Level) -> list:
    """The ``EINS`` sprites (the post pair) of the plane's bridges."""
    return [sp for sp in level.placed_sprites if (sp.entry.name or "")[:4] == "Brid"]


#: The last pictures of the footbridges: the raster is the one costly part and a standing camera
#: asks for the same one every frame.
_RASTERS: dict[tuple, list] = {}
_MAX_RASTERS = 8


def footbridges(state: GameState, n: int, cam_x: int, cam_y: int, view_w: int):
    """``[(bucket, runs)]`` of the plane's 3-D footbridges that reach the view."""
    level = state.level
    art, sine = level.bridge_art, level.wheel_sine or level.sine_table
    if art is None or not sine:
        return []
    nodes: list[quad.Node] = []
    for b in state.entities.bridges:
        if abs(b.x - cam_x - view_w // 2) < view_w:
            nodes += bridge_nodes(b, art, n, (cam_x, cam_y), state.zoom_offset, sine, view_w)
    if not nodes:
        return []
    key = (id(art), view_w, tuple(nodes))
    hit = _RASTERS.get(key)
    if hit is None:
        while len(_RASTERS) >= _MAX_RASTERS:
            del _RASTERS[next(iter(_RASTERS))]
        hit = _RASTERS[key] = quad.raster(nodes, art.textures, view_w)
    return hit


def draw_runs(fb, runs) -> None:
    """Paint rasterised rows; at an upscaled view each pixel is a block."""
    for y, x, words in runs:
        fb.write_row(y, x, words)
