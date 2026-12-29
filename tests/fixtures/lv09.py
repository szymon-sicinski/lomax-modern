"""Synthetic fixtures for ``Flower`` (docs/file-formats.md §2.56, LV-09).  No game bytes: the boxes
of §2.56.b are test constants, the art is a few asymmetric pixels per layer, the sine table is the
formula table of :mod:`tests.fixtures.lv08`."""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine.entities import Input
from lomax_modern.engine.flower import Flower, flower_cb, init_flower, update_flower
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from tests.fixtures.lv08 import BLAD, END, RING, TABLE, H, W
from tests.fixtures.trees import make_state

FLOWER_BOX = (-42, -3, 40, 11)  # record 51
SMALL_BOX = (-22, -1, 22, 6)  # record 52
# (sprite, dx, dy, width, height, palette slot, pixels, keyframe flags)
STAY = ((7, -44, -16, 3, 2, 3, bytes([1, 2, 3, 4, 5, 6]), 0),)
R_START, R_FLOWER = 0, 1


def lv09_level(tmp_path, placements):
    """A level with a ``Flower`` (record 1, ``W_A`` 0x21: K = 2); ``placements`` are
    ``(type_index, x, y, flags, params, extra)``."""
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
            "Flower",
            0x21,
            [
                ("RING", kfs(RING)),
                ("BLAD", kfs(BLAD)),
                ("STAY", kfs(STAY), FLOWER_BOX),
            ],
        ),
    ]
    anims = [
        (
            "ANIM",
            anim_payload(
                1, width=w, height=h, type_index=sprite - 1, flags=slot, pixels=px
            ),
        )
        for sprite, _dx, _dy, w, h, slot, px, _f in (*RING, *BLAD, *STAY)
    ]
    cells = [(0, 0xC0 if row == 15 else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, 15 * 16 + 16 - 24, 0, (1,), None), *placements]
    size = sum(10 + 2 * len(e[4]) + (2 if e[3] & 0x8000 else 0) for e in entries) + 2
    trailer = -size % 4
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


def flower(x=1162, y=609, params=(96, 30), *, flags=0x0, box=FLOWER_BOX) -> Flower:
    """A ``Flower`` as the loader builds it (1.2 #5's numbers by default, as parameters)."""
    p = tuple(params) + (0,) * 2
    field = (flags >> 8) & 3
    f = Flower(
        box=box,
        place_x=x,
        place_y=y,
        flags=flags,
        field=field,
        cls=field + 1 if field <= 1 else field,
        p0=p[0],
        p1=p[1],
        frail=bool(flags & 1),
    )
    init_flower(f)
    f.spawned = True
    return f


class FlowerSim:
    """One flower and a synthetic hero (as ``SwingSim``).  ``tick(relx)``: ``None`` = the hero is
    away; a number = the hero lands at ``platform x + relx`` on that tick and from then on is
    carried by the claim.  ``n`` counts updates from 1 (the numbering of the known answers).
    ``sounds`` logs ``(tick, sound id, lock)`` of every request."""

    def __init__(self, f: Flower, *, table=TABLE):
        self.f = f
        self.state = make_state()
        self.state.level = SimpleNamespace(sine_table=table, wheel_sine=table)
        self.state.entities = SimpleNamespace(flowers=[f])
        self.support = self.state.support = ObjectSupport()
        self.state.pad = Input()
        self.n = 0
        self.surface: int | None = None
        self.hero_vx = 0.0
        self.sounds: list[tuple[int, int, int]] = []
        self.state.emit_sound = lambda sid, entity=0, lock=0, **_k: (
            self.sounds.append((self.n, sid, lock)) or True
        )
        #: per tick: (theta, s, u, x, y, claimed)
        self.log: list[tuple[int, int, int, int, int, bool]] = []

    def tick(self, relx=None, vx=None) -> None:
        pl, f = self.state.player, self.f
        self.n += 1
        self.state.tick_count = self.n - 1
        if vx is not None:
            self.hero_vx = vx
        pl.vx = self.hero_vx
        if relx is None:
            pl.x, self.support.rider, self.surface = -5000.0, None, None
        elif self.surface is None:  # a landing: airborne, descending, above the surface
            pl.x = float(f.x + relx - 1)
            top = f.y + f.box[1] + flower_cb(f, relx)
            pl.y = float(top - 4 - pl.height)
            pl.vy, pl.on_ground, pl.jump_lockout = 4.0, False, 0
        else:
            pl.y = float(self.surface - pl.height)
            pl.vy, pl.on_ground = 0.0, True
        begin_pass(self.support, self.state)
        update_flower(self.state, self.support, f)
        self.surface = self.support.best if relx is not None else None
        self.log.append((f.theta, f.s, f.u, f.x, f.y, self.support.best is not None))

    def run(self, ticks: int, relx=None, **kw) -> None:
        for _ in range(ticks):
            self.tick(relx, **kw)
