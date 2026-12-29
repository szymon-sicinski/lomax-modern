"""Invented 3-D towers for a level without the game's model lists, and the count of their pixels.

The boxes have the extents §2.54.f measured, so the buckets and the places on the screen are the
original's; the walls are plain and the textures are noise.
"""

from __future__ import annotations

import math
import random
from dataclasses import replace

from lomax_modern.engine import render_tiles
from lomax_modern.engine.level import ModelArt
from lomax_modern.engine.quad import Texture

#: sin over 1024 steps, 1.0 = 16384: the shape of the game's table, computed here.
SINE = tuple(round(16384 * math.sin(i * math.tau / 1024)) for i in range(1024))


def texture(seed: int, width: int = 50, height: int = 49, holes: bool = False) -> Texture:
    rnd = random.Random(seed)
    words = [rnd.randrange(1, 0xFFFF) for _ in range(width * height)]
    if holes:
        words = [-1 if rnd.random() < 0.2 else w for w in words]
    return Texture(width, height, tuple(words))


def box(hw: int, y0: int, y1: int, z0: int, z1: int, front: int, side: int, back: bool = True) -> tuple:
    """The four walls of an upright box, each facing outwards: ``(pose, corners)``."""

    def wall(a, b):
        return ((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1]))

    walls = [
        (front, wall((-hw, z0), (hw, z0))),
        (side, wall((-hw, z1), (-hw, z0))),
        (side, wall((hw, z0), (hw, z1))),
    ]
    return (*walls, (front, wall((hw, z1), (-hw, z1)))) if back else tuple(walls)


def _ledge(hw: int, y: int, z0: int, z1: int, pose: int) -> tuple:
    """The underside of the battlements: a flat square seen only from below."""
    return ((pose, ((-hw, y, z0), (hw, y, z0), (hw, y, z1), (-hw, y, z1))),)


def turm_art(holes: bool = True) -> ModelArt:
    lists = (
        box(24, -48, 0, 0, 48, 0, 1, back=False),
        box(28, -72, -48, -4, 52, 2, 3, back=False),
        _ledge(28, -48, -4, 52, 4),
        box(16, -32, 0, 48, 158, 5, 6, back=False)[1:],  # two walls: one sees through its end
    )
    return ModelArt(tuple(texture(i, holes=holes and i == 2) for i in range(7)), lists)


def tumble_art() -> ModelArt:
    lists = tuple(box(32, y - 80, y, -32, 32, 0, 1) for y in (0, -80, -160, -240))
    return ModelArt((texture(20, 50, 65), texture(21, 50, 65)), lists)


def with_towers(level):
    """``level`` (synthetic) with art for its ``Turm`` and ``Tumble`` placements and a sine table."""
    return replace(level, turm_art=turm_art(), tumble_art=tumble_art(), wheel_sine=SINE)


def tower_pixels(state, *, kind: str) -> set[int]:
    """The pixels of the picture the ``kind`` (``turms`` / ``tumbles``) own: with them against without."""
    shown = list(render_tiles(state.level, state).pixels)
    saved = getattr(state.entities, kind)
    setattr(state.entities, kind, [])
    try:
        bare = list(render_tiles(state.level, state).pixels)
    finally:
        setattr(state.entities, kind, saved)
    return {i for i, (a, b) in enumerate(zip(shown, bare)) if a != b}
