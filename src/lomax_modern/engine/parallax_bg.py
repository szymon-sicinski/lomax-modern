"""The backdrop planes' ``Parallax`` (§2.11.c, §2.68.g rows 2-7, BON-O7b).

A backdrop placement is a screen-space sprite, tiled by its periods: it has poses (the clip's
rate), up to five layers a pose, a depth inside its plane, a lift, an added y (``p7``), a sway
rotation and a blend.  ``render.BackdropCache`` pre-renders the still ones (one pose, one layer,
opaque, no sway) into one bitmap each and draws the rest with :func:`draw`, from the sprites'
cached stamps, so nothing is re-rendered per tick.

Grades: [V] read in the executable (§2.42.g, §2.68.g), [M] measured, [H] chosen here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .backdrop_geom import DRIFT_16_16, _params, trunc_div
from .confetti import MsvcRand
from .rotate import ROT_UNITS_PER_TURN, draw_rotated, rotated_box, rotated_indices

#: Depth index ``(flags & 0x1C00) >> 10`` -> offset over the plane's depth (tiles at +0): the
#: sprite-depth table ``0x464B48`` (§2.11.a) [V].
DEPTH_OFFSET = (3, 4, 8, 10, 12, 14, 6, 2)
#: Flag bit 1: drawn this much higher (``0x42D78D``) [V].
LIFT_PX = 16
#: The width of the original's view.
ORIGINAL_VIEW_W = 320

# The sway, ``+0xA8``: init ``0x42D4BB``-``0x42D4FA``, tick ``0x42D60F``-``0x42D673`` [V].
SWAY_TURN_AT = 640  # past +- this the target speed points back; the swing overshoots it
SWAY_SPEED = 40  # initial speed
SWAY_TARGET = 40  # target speed: 40 + (rand & 7)
#: The original draws from its shared stream at the level build; the engine uses its own, so
#: that a picture depends only on the level and the tick [H].
SWAY_SEED = 0xBACD


class Sway:
    """One swaying placement's ``+0xA8`` as a function of the tick.

    The sequence is computed once, as far as it is asked for, until its state repeats.
    """

    def __init__(self, angle: int, target: int, speed: int = SWAY_SPEED) -> None:
        self._state = (angle, speed, target)
        self._angles = [angle]
        self._seen = {self._state: 0}
        self._cycle: tuple[int, int] | None = None  # (start, period)

    def angle(self, ticks: int) -> int:
        """``+0xA8`` after ``ticks`` updates."""
        while self._cycle is None and ticks >= len(self._angles):
            self._step()
        if ticks >= len(self._angles):
            start, period = self._cycle
            ticks = start + (ticks - start) % period
        return self._angles[ticks]

    def rotation(self, ticks: int) -> int:
        """The draw's argument, ``+0xA8 / 10`` truncated (1/1024 turn)."""
        return trunc_div(self.angle(ticks), 10)

    def _step(self) -> None:
        angle, speed, target = self._state
        angle += speed
        if angle >= SWAY_TURN_AT:
            target = -abs(target)
        if angle <= -SWAY_TURN_AT:
            target = abs(target)
        speed += (speed < target) - (speed > target)
        self._state = (angle, speed, target)
        first = self._seen.setdefault(self._state, len(self._angles))
        if first < len(self._angles):
            self._cycle = (first, len(self._angles) - first)
        else:
            self._angles.append(angle)


def new_sway_rand() -> MsvcRand:
    return MsvcRand(SWAY_SEED)


def new_sway(rand) -> Sway:
    """The init's two draws: angle ``((rand & 31) * 5 - 80) * 2``, then the target speed."""
    angle = ((rand() & 31) * 5 - 80) * 2
    return Sway(angle, SWAY_TARGET + (rand() & 7))


@dataclass
class Moving:
    """A placement drawn each frame: its sprite, its sway and the turned layers made so far."""

    sprite: object  # level.ParallaxSprite
    sway: Sway | None = None
    turned: dict = field(default_factory=dict)


def depth_offset(flags: int) -> int:
    return DEPTH_OFFSET[(flags & 0x1C00) >> 10]


def in_depth_order(sprites) -> list:
    """One plane's placements back to front; the same depth keeps placement order [H]."""
    return sorted(sprites, key=lambda s: depth_offset(s.entry.flags))


def is_still(sprite) -> bool:
    """One pose of one opaque, upright layer: can be one pre-rendered bitmap."""
    return (
        len(sprite.poses) == 1
        and len(sprite.poses[0]) == 1
        and not sprite.alpha
        and not sprite.sway
    )


def pose_index(sprite, ticks: int) -> int:
    """The clip's pose at ``ticks``: rate 64 = 4 ticks a pose, every placement in step."""
    return ((ticks * sprite.rate) >> 8) % len(sprite.poses)


def grid_origin(sprite, plane_x: int, plane_y: int, ticks: int) -> tuple[int, int]:
    """``placement + drift - plane * ratio / 100``, with ``p7`` and the lift on y (``0x42D6B0``)."""
    p = _params(sprite.entry, 6)
    x = sprite.entry.x + ((ticks * p[2] * DRIFT_16_16) >> 16)
    y = sprite.entry.y + sprite.y_offset + ((ticks * p[4] * DRIFT_16_16) >> 16)
    return x - trunc_div(plane_x * p[3], 100), y - trunc_div(plane_y * p[5], 100)


def _copies(first: int, period: int, low: int, high: int, view: int):
    """Screen origins along one axis of every copy whose ``[low, high)`` reaches the view."""
    if period <= 0:
        return (first,)
    first %= period
    start = first - (first + high - 1) // period * period
    return range(start, view - low, period)


def wide_period(params, left: int, right: int, view_w: int) -> int:
    """The x period a placement is drawn with in a view ``view_w`` wide.

    A picture that is fixed to the screen in x (no period, drift or ratio) and covers the whole
    of the original's view (``left``..``right`` on screen) was made to be the full width: in a
    wider view it repeats every 320 px instead of ending short of the right edge [H: the
    original has no wider view].  Every other placement keeps its own period.  Only the per-frame
    path asks: the pictures in the data have two layers, so none of them is pre-rendered.
    """
    period, _, drift, ratio = params[:4]
    fixed = period <= 0 and not drift and not ratio
    if fixed and view_w > ORIGINAL_VIEW_W and left <= 0 and right >= ORIGINAL_VIEW_W:
        return ORIGINAL_VIEW_W
    return period


def _turned_layer(fb, moving: Moving, layer, colours, rotation: int) -> tuple:
    """A blended layer turned: ``(blend runs, width, height, dx, dy)``, kept per angle."""
    key = (id(layer), rotation, id(colours))
    out = moving.turned.get(key)
    if out is None:
        indices, width, height, dx, dy = rotated_indices(
            layer.indices, layer.width, layer.height, layer.dx, layer.dy, rotation
        )
        runs = fb.alpha_runs(indices, width, height, colours, moving.sprite.alpha)
        out = moving.turned[key] = (runs, width, height, dx, dy)
    return out


def _layer_drawer(fb, moving: Moving, layer, colours, rotation: int):
    """``(box, draw(x, y))`` of one layer: ``box`` = its ``(x0, y0, x1, y1)`` from a copy's origin.

    A turned layer is turned at logical resolution and drawn as blocks, like the other turned
    sprites; an upright one takes the smoothed stamps.
    """
    alpha = moving.sprite.alpha
    indices, width, height = layer.indices, layer.width, layer.height
    dx, dy = layer.dx, layer.dy
    if rotation and not alpha:
        box = rotated_box(dx, dy, width, height, rotation, (0, 0))
        return box, lambda x, y: draw_rotated(
            fb, colours, indices, width, height, (x, y), dx, dy, rotation
        )
    if rotation:
        runs, width, height, dx, dy = _turned_layer(fb, moving, layer, colours, rotation)
        runs = fb.scaled_alpha_runs(runs)
        draw_at = lambda x, y: fb.blit_alpha_runs(runs, x + dx, y + dy, alpha)
    elif alpha:
        draw_at = lambda x, y: fb.blit_sprite_alpha(
            indices, width, height, colours, x + dx, y + dy, alpha
        )
    else:
        draw_at = lambda x, y: fb.blit_sprite(
            indices, width, height, colours, x + dx, y + dy
        )
    return (dx, dy, dx + width, dy + height), draw_at


def draw(fb, moving: Moving, palette, plane_x: int, plane_y: int, ticks: int) -> None:
    """Draw every visible copy of one placement; ``palette(slot)`` gives a layer's colours.

    A sway turns the whole pose about each copy's origin (the pivot and the sense are [H],
    ``rotate``'s block).  A blend byte goes through the translucent path (the original's
    software path is a checkerboard instead: Q122 e).
    """
    sprite = moving.sprite
    rotation = moving.sway.rotation(ticks) % ROT_UNITS_PER_TURN if moving.sway else 0
    layers = [
        _layer_drawer(fb, moving, layer, palette(layer.palette_slot), rotation)
        for layer in sprite.poses[pose_index(sprite, ticks)]
    ]
    gx, gy = grid_origin(sprite, plane_x, plane_y, ticks)
    p = _params(sprite.entry, 6)
    boxes = [box for box, _ in layers]
    left, right = min(b[0] for b in boxes), max(b[2] for b in boxes)
    period = wide_period(p, gx + left, gx + right, fb.width)
    xs = _copies(gx, period, left, right, fb.width)
    ys = _copies(gy, p[1], min(b[1] for b in boxes), max(b[3] for b in boxes), fb.height)
    for y in ys:  # the order of the pre-rendered bitmaps: rows of copies, then columns
        for x in xs:
            for _, draw_at in layers:
                draw_at(x, y)


def warm(fb, moving: Moving, palette) -> None:
    """Build the stamps of every pose's upright layers for ``fb``'s scale (no stall in play).

    Turned layers are made as the sway first reaches their angle.
    """
    for pose in moving.sprite.poses:
        for layer in pose:
            _layer_drawer(fb, moving, layer, palette(layer.palette_slot), 0)[1](0, 0)
