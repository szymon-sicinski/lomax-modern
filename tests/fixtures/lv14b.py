"""Synthetic fixtures for the ``Boulders`` tests (docs/file-formats.md §2.57.e, LV-14b).  No game
bytes: the clips and keyframe flags follow §2.57.b, the sizes and pixels are made up."""

from __future__ import annotations

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.boulders import init_boulders, step_boulders
from tests.fixtures.lv14a import (
    END,
    FLOOR,
    FLOOR_ROW,
    H,
    W,
    _anims,
    _pose,
    _world,
    place_hero,
)

START, BOULDERS = 0, 1

#: ``(sprite, dx, dy, width, height, palette slot, pixels, keyframe flags)``; asymmetric pixels, a
#: slot per clip.  The keyframe flags are the real ones (``WARN`` 0x180, the rocks 0x680).
WARN = (2, -1, -3, 2, 3, 4, bytes([1, 2, 3, 0, 4, 5]), 0x100)
EINS = (3, -3, -2, 3, 2, 5, bytes([11, 12, 13, 14, 0, 16]), 0x600)
ZWEI = (4, -2, -2, 2, 2, 6, bytes([21, 22, 23, 0]), 0x600)
DREI = (5, -1, -1, 2, 1, 7, bytes([31, 32]), 0x600)

__all__ = ["END", "FLOOR", "FLOOR_ROW", "H", "W", "place_hero"]


class Script:
    """A stand-in for the shared stream: the listed numbers, then zeros; counts its draws."""

    def __init__(self, *numbers: int) -> None:
        self.numbers = list(numbers)
        self.draws = 0
        self.state = 0

    def __call__(self) -> int:
        self.draws += 1
        return self.numbers.pop(0) if self.numbers else 0


def boulders(x: int, p0: int = 200, p1: int = 40, flags: int = 0, y: int = FLOOR):
    """A ``Boulders`` placement: ``p0`` the base speed, ``p1`` the period, ``flags`` bit 0 the side."""
    return (BOULDERS, x, y, flags, (p0, p1), None)


def boulders_level(tmp_path, placements, *, floor=lambda cx: FLOOR_ROW):
    """A level whose ``Boulders`` record resolves.  Placement 0 is the ``Start``; ``floor`` maps a
    cell column to its floor row (``None`` = a gap)."""
    clips = [
        (tag, _pose(layer), (0, 0, 0, 0), 64)
        for tag, layer in (("EINS", EINS), ("ZWEI", ZWEI), ("DREI", DREI), ("WARN", WARN))
    ]
    records = [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        ("Boulders", 0x21, clips),
    ]
    anims = _anims(WARN, EINS, ZWEI, DREI)
    cells = [(0, 0xC0 if row == floor(cx) else 0) for row in range(H) for cx in range(W)]
    entries = [(START, 64, FLOOR, 0, (1,), None), *placements]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(_world(records, anims, entries, cells))
    return load_level(path)


def state_at(level, hero_x: int, hero_y: int = FLOOR, *, cam_x: int | None = None):
    """A game state with the hero's feet at the point and the camera around him (cam_y 100)."""
    state = new_game_state(level)
    place_hero(state, hero_x, hero_y)
    state.camera.cam_x = max(0, hero_x - 160) if cam_x is None else cam_x
    state.camera.cam_y_fp = 100 << 16
    return state


def run(state, ticks: int = 1) -> None:
    """The boulders pass alone, ``ticks`` times (the hero and the camera stand still)."""
    for _ in range(ticks):
        step_boulders(state)
        state.tick_count += 1


def awake(state, i: int = 0):
    """Object ``i`` created now (disarmed, the counter at its period)."""
    b = state.entities.boulders[i]
    init_boulders(b)
    return b
