"""Synthetic fixtures for the Kippfelsen / Turm / Tumble tests (docs/file-formats.md §2.54).
No game bytes: the boxes of §2.54.b are test constants; the hero is the "fixed hero" of §2.40.h
(:mod:`tests.fixtures.trees`) riding the rock at a constant ``relx``.
"""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine.confetti import MsvcRand
from lomax_modern.engine.kippfelsen import (
    Rock,
    init_rock,
    rock_cb,
    update_rot1,
    update_rot2,
)
from lomax_modern.engine.level import KippArt, MegaLayer
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from tests.fixtures.trees import make_state

ROT1_BOX = (-28, -2, 32, 9)  # record 11, §2.54.b
ROT2_BOX = (-19, -2, 22, 13)
BOXES = {"ROT1": ROT1_BOX, "ROT2": ROT2_BOX}
X0, Y0 = 297, 369  # 1.1 #8
FAR = -5000
WATER_S = 314  # 1.0's water surface (placement y 334 - 20)


def rock(
    flags: int = 0,
    p0: int = 0,
    *,
    has_p0: bool = True,
    x: int = X0,
    y: int = Y0,
    field: int = 0,
) -> Rock:
    t = Rock(
        place_x=x,
        place_y=y,
        flags=flags | (field << 8),
        p0=p0,
        has_p0=has_p0,
        field=field,
        boxes=dict(BOXES),
    )
    init_rock(t)
    t.spawned = True
    return t


def with_water(state, surface: int = WATER_S):
    state.entities = SimpleNamespace(
        water=SimpleNamespace(y=surface, rng=MsvcRand(1)), kippfelsen=[]
    )
    return state


class RockSim:
    """One rock, tick by tick; ``relx`` = the hero's feet x minus the rock's x BEFORE the rock
    moves (the claim's step 1), ``None`` = the hero is away.  The feet y is the surface the
    claim chose the previous tick (first tick: the box top plus the callback)."""

    def __init__(self, t: Rock, *, water: int | None = None):
        self.rock = t
        self.update = update_rot2 if t.rot2 else update_rot1
        self.state = make_state()
        if water is not None:
            with_water(self.state, water)
        else:
            self.state.entities = SimpleNamespace(water=None, kippfelsen=[])
        self.support = ObjectSupport()
        self.t = 0
        self.surface: int | None = None
        self.log: list[tuple[int, int, int, int | None]] = []  # (x, y, phase, surface)

    def tick(self, relx=None) -> None:
        pl, t = self.state.player, self.rock
        self.t += 1
        self.state.tick_count = self.t
        if relx is None:
            pl.x, self.support.rider, self.surface = float(FAR), None, None
        else:
            pl.x = float(t.x + relx - 1)
            feet = self.surface
            if feet is None:
                feet = t.y + t.box[1] + rock_cb(t, relx)
            pl.y = float(feet - pl.height)
        begin_pass(self.support, self.state)
        self.update(self.state, self.support, t)
        self.surface = self.support.best if relx is not None else None
        self.log.append((t.x, t.y, t.phase, self.surface))

    def run(self, ticks: int, relx=None) -> None:
        for _ in range(ticks):
            self.tick(relx)

    def hero_x(self) -> int:
        return round(self.state.player.x) + 1


# --- a synthetic world with resolved two-clip art ----------------------------------------------

#: Per clip, the pose-0 layers: (sprite, dx, dy, width, height, palette slot, pixels, keyframe
#: flags).  Distinct slot per layer, asymmetric pixels, one horizontally mirrored layer (0x08).
ROT1_LAYERS = (
    (1, -12, -6, 4, 3, 3, bytes([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]), 0x08),
    (2, 2, 1, 2, 2, 7, bytes([0, 5, 6, 7]), 0),
)
ROT2_LAYERS = (
    (3, -8, -5, 3, 2, 5, bytes([1, 2, 3, 4, 5, 6]), 0),
    (4, 1, 0, 2, 3, 9, bytes([2, 0, 3, 0, 4, 0]), 0x08),
    (5, -3, 4, 2, 2, 2, bytes([9, 8, 7, 6]), 0),
)
END = 0x80
W, H, FLOOR_ROW = 80, 30, 25
TILE_FLOOR = FLOOR_ROW * 16 + 16


def art_of(layers_by_clip) -> KippArt:
    """A hand-made :class:`KippArt` for tests that do not need the resolver."""
    return KippArt(
        dict(BOXES),
        {
            tag: tuple(
                MegaLayer(dx, dy, w, h, tuple(px), slot)
                for _s, dx, dy, w, h, slot, px, _f in lay
            )
            for tag, lay in layers_by_clip.items()
        },
    )


def kipp_level(tmp_path, placements):
    """A level whose ``Kippfelsen`` record (type 1, K = 1) resolves through
    ``resolve_kippfelsen_art``; ``placements`` are ``(1, x, y, flags, (p0,), None)``."""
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

    def keyframes(layers):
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
            "Kippfelsen",
            0x11,
            [
                ("ROT1", keyframes(ROT1_LAYERS), ROT1_BOX),
                ("ROT2", keyframes(ROT2_LAYERS), ROT2_BOX),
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
        for sprite, _dx, _dy, w, h, slot, px, _f in (*ROT1_LAYERS, *ROT2_LAYERS)
    ]
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, TILE_FLOOR - 24, 0, (1,), None), *placements]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(records)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2, endian=">", palettes=backdrop_palettes())),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        *anims,
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return load_level(path)
