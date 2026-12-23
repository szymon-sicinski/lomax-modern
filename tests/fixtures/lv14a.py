"""Synthetic fixtures for the ``Barrel`` tests (docs/file-formats.md §2.57, LV-14a).  No game bytes:
the boxes, rates and pose counts of §2.57.b are test constants, the pixels are made up.
"""

from __future__ import annotations

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.barrel import init_barrel, step_barrels
from tests.fixtures.synth import (
    anim_payload,
    backdrop_palettes,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)

START, BARREL, GENERATOR, HENCH = 0, 1, 2, 3
W, H = 90, 30  # cells of 16 px: 1440 x 480
FLOOR_ROW = 15  # cell class 0xC0: the surface is the cell's bottom edge
FLOOR = (FLOOR_ROW + 1) * 16  # 256, 2.0's floor under its first barrel
END = 0x80

WALK_BOX, WAIT_BOX = (-9, -40, 8, -9), (-8, -32, 8, -4)
EINS_BOX = (-38, -41, 39, 34)
WALK_POSES, WAIT_POSES, EINS_POSES = 14, 17, 15

#: ``(sprite, dx, dy, width, height, palette slot, pixels, keyframe flags)``: asymmetric pixels, a
#: slot per layer.  Even ``WALK`` poses draw ``WALK_A`` (mirror bit set), odd ones ``WALK_B``.
WALK_A = (2, -5, -9, 3, 2, 4, bytes([1, 2, 3, 4, 5, 6]), 0x08)
WALK_B = (3, 2, -7, 2, 2, 5, bytes([7, 0, 8, 9]), 0)
#: ``WAIT``: a small layer first (behind), a bigger one over it; keyframe order, not size order.
WAIT_BACK = (4, 0, -6, 2, 1, 7, bytes([11, 12]), 0)
WAIT_FRONT = (5, 1, -6, 3, 1, 3, bytes([21, 22, 23]), 0)
BOOM = (
    (6, -4, -8, 2, 1, 6, bytes([31, 32]), 0),
    (7, 3, -5, 1, 2, 2, bytes([33, 34]), 0),
)
EINS = (2, -3, -2, 3, 1, 8, bytes([41, 42, 43]), 0)
DEB = (3, 0, 0, 1, 1, 9, bytes([51]), 0)


def _pose(*layers):
    last = len(layers) - 1
    return tuple(
        (sprite, 1, dx, dy, flags | (END if i == last else 0))
        for i, (sprite, dx, dy, *_r, flags) in enumerate(layers)
    )


def _anims(*layers):
    return [
        ("ANIM", anim_payload(1, width=w, height=h, type_index=s - 1, flags=slot, pixels=px))
        for s, _dx, _dy, w, h, slot, px, _f in layers
    ]


def _world(records, anims, entries, cells) -> bytes:
    size = sum(10 + 2 * len(e[4]) + (2 if e[3] & 0x8000 else 0) for e in entries) + 2
    return build_container(
        [
            ("WRLD", b"PS-X" + b"\0" * 4),
            ("NMY", nmy_records_payload(records)),
            ("PARA", b"\0" * 8),
            ("HEAD", head_payload(W * 2, H * 2, endian=">", palettes=backdrop_palettes())),
            ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
            ("MAP", map_payload(W * 2, H * 2, cells=cells)),
            ("GNMY", gnmy_entries_payload(entries, trailer=-size % 4)),
            ("MACR", b"\0" * 8),
            ("PAGE", b"\0" * 8),
            ("CELL", cell_payload([bytes(64)])),
            *anims,
            ("END", b""),
        ],
        endian=">",
    )


def barrel(x: int, y: int = FLOOR, flags: int = 0, extra: int | None = None):
    return (BARREL, x, y, flags, (), extra)


def generator(x: int, target: int, *, repeat: bool = False, y: int = FLOOR):
    return (GENERATOR, x, y, 0x8000 | int(repeat), (0,), target)


def barrel_level(tmp_path, placements, *, floor=lambda cx: FLOOR_ROW, main: bool = True):
    """A level whose ``Barrel`` record resolves.  Placement 0 is the ``Start``; ``floor`` maps a
    cell column to its floor row (``None`` = a gap); ``main`` writes the ``Explosions`` record."""
    walk = tuple(kf for i in range(WALK_POSES) for kf in _pose(WALK_B if i & 1 else WALK_A))
    wait = _pose(WAIT_BACK, WAIT_FRONT) * WAIT_POSES
    records = [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        (
            "Barrel",
            0x00,
            [
                ("WALK", walk, WALK_BOX, 88),
                ("WAIT", wait, WAIT_BOX, 55),
                ("BOOM", _pose(*BOOM), (-20, -20, 20, 10), 64),
            ],
        ),
        ("Generator", 0x11, []),
        ("Henchlemming", 0x00, []),
    ]
    anims = _anims(WALK_A, WALK_B, WAIT_BACK, WAIT_FRONT, *BOOM)
    cells = [(0, 0xC0 if row == floor(cx) else 0) for row in range(H) for cx in range(W)]
    entries = [(START, 64, FLOOR, 0, (1,), None), *placements]
    if main:
        explosions = [
            ("EINS", _pose(EINS) * EINS_POSES, EINS_BOX, 94),
            ("DEB1", _pose(DEB), (0, 0, 0, 0), 47),
            ("DEB2", _pose(DEB), (0, 0, 0, 0), 50),
        ]
        (tmp_path / "MAIN.WLD").write_bytes(
            _world(
                [("Start", 0x10, []), ("Explosions", 0x00, explosions)],
                _anims(EINS, DEB),
                [],
                [(0, 0)] * (W * H),
            )
        )
    path = tmp_path / "TEST.WLD"
    path.write_bytes(_world(records, anims, entries, cells))
    return load_level(path)


def place_hero(state, x: int, y: int = FLOOR, *, vy: float = 0.0, ground: bool = True) -> None:
    p = state.player
    p.x, p.y = x - p.width / 2, float(y - p.height)
    p.vx, p.vy, p.on_ground = 0.0, vy, ground


def state_at(level, hero_x: int, hero_y: int = FLOOR, *, cam_x: int | None = None):
    """A game state with the hero's feet at the point and the camera around him."""
    state = new_game_state(level)
    place_hero(state, hero_x, hero_y)
    state.camera.cam_x = max(0, hero_x - 160) if cam_x is None else cam_x
    state.camera.cam_y_fp = 100 << 16
    return state


def run(state, ticks: int = 1) -> None:
    """The barrel pass alone, ``ticks`` times (the hero and the camera stand still)."""
    for _ in range(ticks):
        step_barrels(state)
        state.tick_count += 1


def awake(state, i: int = 0, hero_x: int = 0):
    """Barrel ``i`` created now by a hero at ``hero_x`` (0: it walks left)."""
    b = state.entities.barrels[i]
    init_barrel(b, hero_x)
    return b
