"""Synthetic fixtures for ``Swing`` / ``Spikes`` (docs/file-formats.md §2.56, LV-08).  No game
bytes: the boxes of §2.56.b are test constants, the art is a few asymmetric pixels per layer, the
sine table is the formula ``round(16384 * sin(2 pi k / 1024))``."""

from __future__ import annotations

import math
from types import SimpleNamespace

from lomax_modern.engine.entities import Input
from lomax_modern.engine.level import MegaLayer
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from lomax_modern.engine.swing import Swing, init_swing, swing_cb, update_swing
from tests.fixtures.trees import make_state

TABLE = tuple(round(16384 * math.sin(2 * math.pi * k / 1024)) for k in range(1024))
SWING_BOX = (-48, -6, 40, 7)  # record 53
SMALL_BOX = (-28, -5, 27, 4)  # record 54
FLOOR_BOX = (-23, -20, 24, -1)  # record 37
CEIL_BOX = (-23, -14, 23, 3)  # record 56

# (sprite, dx, dy, width, height, palette slot, pixels, keyframe flags)
HEAD = ((2, -48, -10, 3, 2, 1, bytes([1, 2, 3, 4, 5, 6]), 0),)
RING = ((3, -4, -5, 4, 2, 7, bytes([1, 0, 2, 3, 4, 5, 6, 7]), 0),)
BLAD = (
    (4, -15, -5, 3, 2, 5, bytes([1, 2, 3, 4, 5, 6]), 0),
    (5, -11, -3, 2, 2, 6, bytes([7, 8, 9, 10]), 0),
)
SPIKE = (6, -23, -40, 3, 2, 6, bytes([1, 2, 3, 4, 5, 6]), 0)
SPIKE_CEIL = (6, -24, -18, 3, 2, 6, bytes([1, 2, 3, 4, 5, 6]), 0x10)  # vertical mirror
END = 0x80
W, H = 40, 20

#: record indices of :func:`lv08_level`
R_START, R_SWING, R_FLOOR, R_CEIL = 0, 1, 2, 3


def lv08_level(tmp_path, placements):
    """A level with a ``Swing`` (record 1, ``W_A`` 0x50: K = 5), a floor ``Spikes`` (2) and a
    ceiling ``Spikes`` (3); ``placements`` are ``(type_index, x, y, flags, params, extra)``."""
    from lomax_modern.engine import load_level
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

    def kfs(layers):
        return tuple(
            (
                sprite,
                1,
                dx & 0xFFFF,
                dy & 0xFFFF,
                (END if i == len(layers) - 1 else 0) | fl,
            )
            for i, (sprite, dx, dy, *_r, fl) in enumerate(layers)
        )

    records = [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        (
            "Swing",
            0x50,
            [
                ("TREE", kfs(HEAD), SWING_BOX),
                ("RING", kfs(RING)),
                ("BLAD", kfs(BLAD)),
            ],
        ),
        ("Spikes", 0x00, [("OUCH", kfs((SPIKE,)), FLOOR_BOX)]),
        ("Spikes", 0x00, [("OUCH", kfs((SPIKE_CEIL,)), CEIL_BOX)]),
    ]
    anims = [
        (
            "ANIM",
            anim_payload(
                1, width=w, height=h, type_index=sprite - 1, flags=slot, pixels=px
            ),
        )
        for sprite, _dx, _dy, w, h, slot, px, _f in (*HEAD, *RING, *BLAD, SPIKE)
    ]
    cells = [(0, 0xC0 if row == 15 else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, 15 * 16 + 16 - 24, 0, (1,), None), *placements]
    size = sum(10 + 2 * len(e[4]) + (2 if e[3] & 0x8000 else 0) for e in entries) + 2
    trailer = -size % 4  # the container wants a multiple of 4 bytes
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(records)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2, endian=">", palettes=backdrop_palettes())),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries, trailer=trailer)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        *anims,
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return load_level(path)


def swing(
    x=3146, y=352, params=(100, 70, 2, 48, 0), *, flags=0x100, k=5, box=SWING_BOX
) -> Swing:
    """A ``Swing`` as the loader builds it (1.1 #22's numbers by default, as parameters)."""
    p = tuple(params) + (0,) * 5
    field = (flags >> 8) & 3
    s = Swing(
        box=box,
        place_x=x,
        place_y=y,
        flags=flags,
        field=field,
        cls=field + 1 if field <= 1 else field,
        p0=p[0],
        p1=p[1],
        p2=p[2],
        p3=p[3],
        p4=p[4],
        k=k,
    )
    init_swing(s)
    s.spawned = True
    return s


class SwingSim:
    """One swing and a synthetic hero.  ``tick(relx)``: ``None`` = the hero is away; a number =
    the hero is placed at ``platform x + relx`` on his landing tick (airborne, descending) and
    from then on carried by the claim, his feet following the surface the claim chose the tick
    before.  ``n`` counts updates from 1 (the numbering of the known answers)."""

    def __init__(self, s: Swing, *, table=TABLE):
        self.s = s
        self.state = make_state()
        self.state.level = SimpleNamespace(sine_table=table, wheel_sine=table)
        self.state.entities = SimpleNamespace(swings=[s])
        self.support = self.state.support = ObjectSupport()
        self.state.pad = Input()
        self.n = 0
        self.surface: int | None = None
        self.hero_vx = 0.0
        self.log: list[tuple[int, int, int, int, int]] = []  # (theta, v, a, x, y)

    def tick(self, relx=None, vx=None) -> None:
        pl, s = self.state.player, self.s
        self.n += 1
        self.state.tick_count = self.n - 1
        if vx is not None:
            self.hero_vx = vx
        pl.vx = self.hero_vx
        if relx is None:
            pl.x, self.support.rider, self.surface = -5000.0, None, None
        elif self.surface is None:  # a landing: airborne, descending, above the surface
            pl.x = float(s.x + relx - 1)
            top = s.y + s.box[1] + swing_cb(s, relx)
            pl.y = float(top - 4 - pl.height)
            pl.vy, pl.on_ground, pl.jump_lockout = 4.0, False, 0
        else:
            pl.y = float(self.surface - pl.height)
            pl.vy, pl.on_ground = 0.0, True
        begin_pass(self.support, self.state)
        update_swing(self.state, self.support, s)
        self.surface = self.support.best if relx is not None else None
        self.log.append((s.theta, s.v, s.a, s.x, s.y))

    def run(self, ticks: int, relx=None, **kw) -> None:
        for _ in range(ticks):
            self.tick(relx, **kw)


def layer(slot: int, w: int = 2, h: int = 2, dx: int = 0, dy: int = 0) -> MegaLayer:
    return MegaLayer(dx, dy, w, h, tuple(range(1, w * h + 1)), slot)
