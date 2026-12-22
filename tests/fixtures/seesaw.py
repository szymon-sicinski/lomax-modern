"""Synthetic fixtures for the Seesaw tree tests (docs/file-formats.md §2.40.h).  No game bytes.

The box of §2.40.b is a test constant; the hero is the "fixed hero" of §2.40.h (shared with
:mod:`tests.fixtures.trees`).
"""

from __future__ import annotations

from lomax_modern.engine.seesaw import Seesaw, init_seesaw, seesaw_cb, update_seesaw
from tests.fixtures.trees import EX, EY, Sim

SEESAW_BOX = (-89, -1, 84, 16)  # record 28, flags 0x100
CREAK = 71  # 0x47


def seesaw(flags: int = 0x100) -> Seesaw:
    t = Seesaw(place_x=EX, place_y=EY, flags=flags, boxes={"TREE": SEESAW_BOX})
    init_seesaw(t)
    t.spawned = True
    return t


def state_of(t: Seesaw) -> tuple[int, int, int, int, int]:
    return (t.s, t.vel, t.tgt, t.t8c, t.t90)


class SeesawSim(Sim):
    """One seesaw, tick by tick; ``relx = None`` = the hero is away."""

    def __init__(self, tree: Seesaw | None = None):
        super().__init__(tree or seesaw(), update_seesaw, cb=seesaw_cb)
        self.claimed: list[bool] = []
        self.history: list[tuple[int, int, int, int, int]] = []

    def tick(self, relx=None, **kw) -> None:
        rides = self.tree.rides
        super().tick(relx, **kw)
        self.claimed.append(self.tree.rides > rides)
        self.history.append(state_of(self.tree))

    def run(self, ticks: int, relx=None) -> None:
        for _ in range(ticks):
            self.tick(relx)

    def at(self, t: int) -> tuple[int, int, int, int, int]:
        """The state ``[s, vel, tgt, t8c, t90]`` at the end of tick ``t`` (1-based)."""
        return self.history[t - 1]

    def first_lockout(self) -> int | None:
        """The first tick at which ``t8c`` was set to 10 (the lockout)."""
        for i, h in enumerate(self.history):
            if h[3] == 10:
                return i + 1
        return None

    def sound_ticks(self) -> list[int]:
        return [t for t, sid in self.state.sounds if sid == CREAK]


# --- a synthetic world with a real (resolved) multi-layer Seesaw pose ----------------------------

#: The pose-0 layers of the synthetic ``TREE`` clip: (sprite byte, dx, dy, width, height,
#: palette slot, pixels).  Asymmetric: distinct sizes, offsets and slots; the last keyframe
#: closes the pose with flag 0x80.  A second pose (sprite 4, slot 9) must never be drawn.
POSE_LAYERS = (
    (1, -10, -8, 6, 4, 3, bytes([1] * 24)),
    (2, -2, -3, 3, 2, 7, bytes([0, 5, 6, 7, 0, 8])),
    (3, 4, 1, 2, 5, 5, bytes(range(1, 11))),
)
END = 0x80
W, H, FLOOR_ROW = 80, 30, 25  # 1280 x 480 px: wide enough for two seesaws 700 px apart
TILE_FLOOR = FLOOR_ROW * 16 + 16


def seesaw_level(tmp_path, placements, layer_flags=(0, 0, 0)):
    """A synthetic level whose ``Seesaw tree`` record (type 1) resolves through
    ``resolve_tree_art``; ``placements`` are ``(type_index, x, y, flags, params, None)``."""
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

    # GNMY entries are 10 + 2K bytes and the payload must be a multiple of 4: the Start's K
    # pads the parity (its parameters are not read).
    k_start = 1 if len(placements) % 2 == 0 else 2
    keyframes = tuple(
        (
            sprite,
            1,
            dx & 0xFFFF,
            dy & 0xFFFF,
            (END if i == len(POSE_LAYERS) - 1 else 0) | layer_flags[i],
        )
        for i, (sprite, dx, dy, *_rest) in enumerate(POSE_LAYERS)
    ) + ((4, 1, 0, 0, END),)  # pose 1
    records = [
        ("Start", 0x10 * k_start, [("STAY", ((1, 1, 0, 0, END),))]),
        ("Seesaw tree", 0x100, [("TREE", keyframes, SEESAW_BOX)]),
    ]
    anims = [
        (
            "ANIM",
            anim_payload(
                1, width=w, height=h, type_index=sprite - 1, flags=slot, pixels=px
            ),
        )
        for sprite, _dx, _dy, w, h, slot, px in POSE_LAYERS
    ]
    anims.append(
        (
            "ANIM",
            anim_payload(
                1, width=2, height=2, type_index=3, flags=9, pixels=b"\x09" * 4
            ),
        )
    )
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, TILE_FLOOR - 24, 0, (1, 0)[:k_start], None), *placements]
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
