"""The playfield plane's ``Parallax`` placements (§2.42.g, S0-13; §2.68.g, BON-O6).

``Parallax`` (``0x42D460``/``0x42D600``/``0x42D6B0``) is a screen-space layer: the beanstalk strip
of 0.0/0.1 and the two light shafts of 0.1 are **in front of the hero** (depth 152 / 154); depth
indices 0 / 1 (5.0, 13.0, the bonus levels) are **behind** it (147 / 148), over the tiles.  Both
are drawn through the clip's first pose (all layers, each through its own chunk's palette slot).
The backdrop planes' ``Parallax`` keep their own path (``render.BackdropCache``).

Grades: [V] read in the executable (§2.42.g), [H] guessed.  Not modelled, all [H] / not present in
the first world: the sway rotation (placement flag bit 0), the "lift" (bit 1: y -= 16) and the
reduction of the drift accumulators.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ..renderer import derived
from .backdrop_geom import DRIFT_16_16, _s16, trunc_div
from .water import stipple

if TYPE_CHECKING:
    from .state import GameState

#: Placement flag: spawned at the level build (0.0 ``0x4C00``, 0.1 ``0x4F00``) [V].
FLAG_AT_BUILD = 0x4000
#: Spawn window of a flagless placement: field 0, margins (80, 80) (§2.13.f) [V].
SPAWN_MARGIN = 80
#: Cull window around the view, x in [-10, view_w + 10] (the original's 330 = 320 + 10) [V].
CULL_MARGIN = 10
#: The original's grid limits 640 / 560 for a 320x240 view = view + 320; generalised so the grid
#: reaches past the view by the same amount at any width [V at 320x240; derived beyond].
GRID_OVERRUN = 320
#: Depth index (placement flags ``(f & 0x1C00) >> 10``) -> depth: 3 -> 154, 2 -> 152, in front of
#: the hero (150) [V].
DEPTH_OF_INDEX = {2: 152, 3: 154}
#: The same table behind the hero: 0 -> 147, 1 -> 148 [V].
DEPTH_BEHIND_HERO = {0: 147, 1: 148}
BLEND_STIPPLE = (
    "stipple"  # [H] Q94 (a): the water's body is an alpha blend since FL100; this layer's 80/255 alpha is not built
)


def depth_index(flags: int) -> int:
    return (flags & 0x1C00) >> 10


def is_spawned(flags: int, x: int, cam_x: int, view_w: int) -> bool:
    """Is the layer created at camera ``cam_x``?  ``0x4000`` at build; else the field-0 window
    x in [cam_x - 80, cam_x + view_w + 80] (§2.42.g).  The window's y test and the "never
    released" class (3) are not modelled: a layer that is visible is inside the window [H]."""
    if flags & FLAG_AT_BUILD:
        return True
    return cam_x - SPAWN_MARGIN <= x <= cam_x + view_w + SPAWN_MARGIN


def pose_box(layers) -> tuple[int, int, int, int]:
    """``(left, top, right, bottom)`` union of a pose's layers (``0x416480``): right/bottom are
    ``dx + width`` / ``dy + height`` (beanstalk (0, -80, 95, 1) [M])."""
    return (
        min(lay.dx for lay in layers),
        min(lay.dy for lay in layers),
        max(lay.dx + lay.width for lay in layers),
        max(lay.dy + lay.height for lay in layers),
    )


def _axis(
    origin: int,
    period: int,
    ratio: int,
    plane: int,
    drift: int,
    lo: int,
    hi: int,
    view: int,
) -> list[int]:
    """Screen positions along one axis.  ``lo``/``hi`` are the box's extent on the axis."""
    first = origin + drift - trunc_div(plane * ratio, 100)
    if period <= 0:
        return [first]  # one blit, no cull (the blit's own clipping discards it) [V, M]
    first = int(
        math.fmod(first, period)
    )  # the C remainder: the sign of the dividend [V]
    out = []
    pos = first - period  # the grid starts one period before the first value [V]
    while pos < view + GRID_OVERRUN:  # 640 / 560 at 320x240 [V]
        if pos + hi >= -CULL_MARGIN and pos + lo <= view + CULL_MARGIN:
            out.append(pos)
        pos += period
    return out


def blit_positions(
    x: int,
    y: int,
    params,
    box: tuple[int, int, int, int],
    plane_x: int,
    plane_y: int,
    view_w: int,
    view_h: int,
    ticks: int = 0,
) -> list[tuple[int, int]]:
    """The screen origins of every copy of one ``Parallax`` layer that passes the cull (§2.42.g).

    ``params`` = the placement's p0..p6 (x/y period, x drift, x ratio %, y drift, y ratio %,
    blend).  ``box`` = ``(left, top, right, bottom)`` of the first pose.  The drift (p2/p4 * 655,
    16.16, per tick) is ``ticks`` times that, integer part; the original's accumulator reset at a
    multiple of the period is not modelled [H] (the drift is 0 in the first world).
    """
    p = _params_of(params)
    left, top, right, bottom = box
    dx = (ticks * p[2] * DRIFT_16_16) >> 16
    dy = (ticks * p[4] * DRIFT_16_16) >> 16
    xs = _axis(x, p[0], p[3], plane_x, dx, left, right, view_w)
    ys = _axis(y, p[1], p[5], plane_y, dy, top, bottom, view_h)
    return [(sx, sy) for sx in xs for sy in ys]


def _params_of(params) -> tuple[int, ...]:
    """The placement's params as signed words, zero-padded to seven."""
    values = [_s16(v) for v in params]
    return tuple(values + [0] * (7 - len(values)))


def draw_parallax_layers(
    fb, state: GameState, palettes, cam_x: int, cam_y: int, ticks: int | None = None
) -> None:
    """Draw the level's playfield ``Parallax`` layers in front of the hero: depth 152 (the
    shafts) before 154 (the beanstalk).  Blend byte p6 != 0 -> the water stipple (§2.41.g)."""
    view_w = fb.width
    for lay in _in_depth_order(state.level.parallax_layers, DEPTH_OF_INDEX):
        e = lay.entry
        if not is_spawned(e.flags, e.x, cam_x, view_w):
            continue
        blend = _params_of(e.params)[6] != 0
        for layer, x, y in _blits(fb, state, lay, cam_x, cam_y, ticks):
            indices = layer.indices
            if blend:
                indices = derived(
                    layer.indices,
                    ("stipple", layer.width),
                    lambda lay_=layer: stipple(lay_.indices, lay_.width),
                )
            fb.blit_sprite(
                indices, layer.width, layer.height, palettes(layer.palette_slot), x, y
            )


def draw_parallax_behind(
    fb, state: GameState, palettes, cam_x: int, cam_y: int, ticks: int | None = None
) -> None:
    """Draw the playfield ``Parallax`` layers behind the hero: depth 147 before 148 (§2.68.g).

    Blend byte p6 != 0 -> alpha p6 of 255, the engine's translucent sprite path (the original's
    software path is a checkerboard instead: Q122 e).  No spawn window: the original never
    releases these (despawn class 3), and one that is on screen has been near the camera [H]."""
    for lay in _in_depth_order(state.level.parallax_layers, DEPTH_BEHIND_HERO):
        alpha = _params_of(lay.entry.params)[6]
        for layer, x, y in _blits(fb, state, lay, cam_x, cam_y, ticks):
            args = (layer.indices, layer.width, layer.height, palettes(layer.palette_slot), x, y)
            if alpha:
                fb.blit_sprite_alpha(*args, alpha)
            else:
                fb.blit_sprite(*args)


def _in_depth_order(layers, depths: dict[int, int]) -> list:
    """The layers whose depth index is a key of ``depths``, back to front."""
    return sorted(
        (lay for lay in layers if depth_index(lay.entry.flags) in depths),
        key=lambda lay: depths[depth_index(lay.entry.flags)],
    )


def _blits(fb, state: GameState, lay, cam_x: int, cam_y: int, ticks: int | None):
    """``(sprite, x, y)`` for every layer of every copy of one ``Parallax`` placement."""
    e = lay.entry
    ticks = state.tick_count if ticks is None else ticks
    for sx, sy in blit_positions(
        e.x, e.y, e.params, lay.box, cam_x, cam_y, fb.width, fb.height, ticks
    ):
        for layer in lay.pose:
            yield layer, sx + layer.dx, sy + layer.dy
