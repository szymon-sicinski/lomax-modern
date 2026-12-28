"""Synthetic fixtures for the ``Airship`` tests (docs/file-formats.md §2.63, LV-31).  No game bytes: the
boxes, rates, pose counts and numbers are the ones of §2.63 (test constants), the pixels are made up,
the plane is 56 cells (896 px) wide like 5.1's.
"""

from __future__ import annotations

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.airship import init_airship, step_airship
from tests.fixtures.lv14a import place_hero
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

START, AIRSHIP = 0, 1
W, H = 56, 30  # cells of 16 px: 896 x 480, the plane width of 5.1
FLOOR_ROW = 13  # cell class 0xC0: the surface is the cell's bottom edge
FLOOR = (FLOOR_ROW + 1) * 16  # 224
END = 0x80

BOSS_BOX, BOMB_BOX, BIG_BOX, TAIL_BOX = (-35, -37, 35, 31), (-10, -23, 10, 5), (-71, -76, 72, 60), (-20, -20, 20, 10)
BOOM_BOX, OUCH_BOX = (-15, -57, 15, 0), (-19, -19, 17, -1)
EINS_BOX = (-38, -41, 39, 34)
TAIL_POSES, TAIL_RATE = 3, 128  # six updates end it
EINS_POSES = 4

#: ``(sprite, dx, dy, width, height, palette slot, pixels, keyframe flags)``: asymmetric pixels, a
#: slot per layer; the flags carry the mirror bits ``0x08`` (x) and ``0x10`` (y) and, in ``BOSS``, the
#: damage slot (``& 7``): stored as 5.1's, the three holes first, the body (slot 0) last.
BOSS_LAYERS = (
    (1, -6, -8, 3, 2, 2, bytes([1, 2, 3, 4, 5, 6]), 0x08 | 3),
    (2, 2, -9, 2, 2, 3, bytes([7, 8, 9, 10]), 0x10 | 2),
    (3, -3, 1, 2, 1, 4, bytes([11, 12]), 0x18 | 1),
    (4, 4, 0, 1, 2, 5, bytes([13, 14]), 0),
)
BOMB_POSES = (
    ((5, -1, -3, 2, 2, 6, bytes([15, 16, 17, 18]), 0x08),),
    ((6, 0, -4, 2, 2, 7, bytes([19, 20, 21, 0]), 0),),
)
BIG_LAYERS = (
    # the small layer first (behind) and overlapping the big one: keyframe order, not size order
    (8, -3, -3, 2, 2, 9, bytes([28, 29, 30, 31]), 0x10),
    (7, -4, -2, 3, 2, 8, bytes([22, 23, 24, 25, 26, 27]), 0),
)
TAIL_LAYERS = tuple(
    (9 + i, -1, -1, 2, 1, 2 + i, bytes([40 + i, 50 + i]), 0) for i in range(TAIL_POSES)
)
BOOM_LAYERS = (
    (12, -5, -9, 2, 2, 4, bytes([60, 61, 62, 63]), 0x08),
    (13, 1, -4, 1, 2, 5, bytes([64, 65]), 0),
)
#: Six stones like 5.1's rock, in stored order (the first one is painted last).
SIX_STONES = (
    *BOOM_LAYERS,
    (16, -9, -20, 2, 2, 6, bytes([32, 33, 34, 35]), 0),
    (17, -10, -28, 2, 1, 7, bytes([36, 37]), 0),
    (18, -14, -34, 1, 2, 8, bytes([38, 39]), 0),
    (19, -20, -40, 2, 2, 9, bytes([44, 45, 46, 47]), 0x08),
)
OUCH_POSES = (
    ((14, -4, -3, 3, 1, 6, bytes([70, 71, 72]), 0x08),),
    ((15, -4, -3, 3, 1, 7, bytes([73, 74, 75]), 0),),
)
EINS = (2, -3, -2, 3, 1, 8, bytes([81, 82, 83]), 0)
DEB = (3, 0, 0, 1, 1, 9, bytes([91]), 0)
ALL_LAYERS = (
    *BOSS_LAYERS,
    *(layer for pose in BOMB_POSES for layer in pose),
    *BIG_LAYERS,
    *TAIL_LAYERS,
    *BOOM_LAYERS,
    *(layer for pose in OUCH_POSES for layer in pose),
)


def _kfs(layers, *, close: bool = True):
    last = len(layers) - 1
    return tuple(
        (sprite, 1, dx, dy, flags | (END if close and i == last else 0))
        for i, (sprite, dx, dy, *_r, flags) in enumerate(layers)
    )


def _poses(*poses):
    return tuple(kf for pose in poses for kf in _kfs(pose))


def _event(slot: int, dx: int, dy: int, end: int = 0):
    """A step-0 keyframe: an event point (``BOSS``'s callback slots), never a layer; ``end`` closes
    the pose, as the event of ``BOMB``'s first pose does in the real clip."""
    return (1, 0, dx, dy, slot | end)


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


def airship_level(tmp_path, *, main: bool = True, boss_events: bool = True, extras: bool = True, boom=BOOM_LAYERS):
    """A level whose ``Airship`` record resolves (placement at (537, 30) like 5.1's), with the
    ``Obstacle`` and ``EndSpikes`` records (``extras``) and ``MAIN``'s ``Explosions`` (``main``)."""
    boss = _kfs(BOSS_LAYERS)
    if boss_events:
        boss = (_event(3, 23, -7), _event(2, -1, -26), _event(1, -9, 0), *boss)
    front, back = BOMB_POSES
    bomb = (*_kfs(front, close=False), _event(1, 0, -1, END), _event(1, 0, -1), *_kfs(back))
    airship = [
        ("BOSS", boss, BOSS_BOX, 64),
        ("BOMB", bomb, BOMB_BOX, 64),
        ("BIG ", _kfs(BIG_LAYERS), BIG_BOX, 64),
        ("TAIL", _poses(*[(layer,) for layer in TAIL_LAYERS]), TAIL_BOX, TAIL_RATE),
    ]
    records = [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        ("Airship", 0x00, airship),
    ]
    if extras:
        records += [
            ("Obstacle", 0x00, [("BOOM", _kfs(boom), BOOM_BOX, 64)]),
            ("EndSpikes", 0x00, [("OUCH", _poses(*OUCH_POSES), OUCH_BOX, 100)]),
        ]
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _cx in range(W)]
    entries = [(START, 64, FLOOR, 0, (1,), None), (AIRSHIP, 537, 30, 0, (), None)]
    if main:
        explosions = [
            ("EINS", _poses(*[(EINS,)] * EINS_POSES), EINS_BOX, 94),
            ("DEB1", _kfs((DEB,)), (0, 0, 0, 0), 47),
            ("DEB2", _kfs((DEB,)), (0, 0, 0, 0), 50),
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
    path.write_bytes(_world(records, _anims(*ALL_LAYERS, *boom[len(BOOM_LAYERS):]), entries, cells))
    return load_level(path)


def airship_state(level, *, cam_x: int = 150, hero_x: int = 250, view_w: int = 320):
    """A state with the hero's feet on the floor at ``hero_x`` and the camera at ``cam_x``, y 50
    (the ``Lock`` of 5.1); the Airship is not yet spawned."""
    state = new_game_state(level, view_w=view_w)
    place_hero(state, hero_x, FLOOR)
    state.camera.cam_x = cam_x
    state.camera.cam_y_fp = 50 << 16
    return state


def started(level, *, cam_x: int = 150, hero_x: int = 250, view_w: int = 320):
    """``(state, airship)`` with the Airship created at ``cam_x`` (its init, not yet updated)."""
    state = airship_state(level, cam_x=cam_x, hero_x=hero_x, view_w=view_w)
    a = state.entities.airship
    assert a is not None
    init_airship(state, a)
    return state, a


def run(state, ticks: int = 1, *, hero_x: int | None = None, each=None) -> None:
    """The Airship pass alone, ``ticks`` times: the camera moves 1 px (``ForceScrolling`` at its
    speed), the tick counter advances, then the Airship updates.  ``hero_x`` pins the hero's feet;
    ``each(n)`` is called after every update with the 1-based tick number."""
    for n in range(1, ticks + 1):
        state.camera.cam_x += 1
        state.tick_count += 1
        if hero_x is not None:
            place_hero(state, hero_x, FLOOR)
        step_airship(state)
        if each is not None:
            each(n)
