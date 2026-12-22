"""Synthetic fixtures for the Blowfish / Boot tests (docs/file-formats.md §2.55, LV-06).  No game
bytes: the boxes of §2.55.b and the placements of §2.55.b are test constants.
"""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine.blowfish import Blowfish, init_blowfish
from lomax_modern.engine.boot import (
    Boot,
    _update_corks,
    boot_cb,
    init_boot,
    update_boot,
)
from lomax_modern.engine.confetti import MsvcRand
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from lomax_modern.engine.vissekop import _update_children
from tests.fixtures.trees import make_state

BOOT_BOX = (-45, 1, 44, 10)  # record 12
KURK_BOX = (-4, -6, 4, 2)
FISH_BOX = (-15, -21, 15, 12)  # record 44
WATER_S = 314  # 1.0's water surface
FAR = -5000
BOOT_X, BOOT_Y = 272, 304  # 1.0 #7


def water(surface: int = WATER_S):
    return SimpleNamespace(y=surface, rng=MsvcRand(1), bubbles=[])


def boot(x: int = BOOT_X, y: int = BOOT_Y, *, field: int = 0) -> Boot:
    t = Boot(place_x=x, place_y=y, flags=field << 8, window=field, box=BOOT_BOX)
    init_boot(t)
    t.spawned = True
    return t


class BootSim:
    """One boot, tick by tick (tick 0 first); ``relx`` = the hero's feet x minus the boot's x,
    ``None`` = the hero is away.  The hero's feet are on the surface the claim chose the tick
    before (the first tick: the box top plus the callback)."""

    def __init__(self, t: Boot, *, surface: int | None = WATER_S):
        self.boot = t
        self.state = make_state()
        self.state.entities = SimpleNamespace(
            water=water(surface) if surface is not None else None, boots=[t]
        )
        self.support = ObjectSupport()
        self.n = 0
        self.surface: int | None = None
        self.log: list[tuple[int, int, int, int | None]] = []  # (x, y, phase, surface)
        self.born: list[int] = []  # ticks on which a droplet was made

    def tick(self, relx=None) -> None:
        pl, t = self.state.player, self.boot
        self.state.tick_count = self.n
        if relx is None:
            pl.x, self.support.rider, self.surface = float(FAR), None, None
        else:
            pl.x = float(t.x + relx - 1)
            feet = self.surface
            if feet is None:
                feet = t.y + t.box[1] + boot_cb(t, relx)
            pl.y = float(feet - pl.height)
        _update_children(t)  # the family step: children first (born the tick before)
        _update_corks(self.state, t)
        begin_pass(self.support, self.state)
        update_boot(self.state, self.support, t)
        self.surface = self.support.best if relx is not None else None
        if any(c.pos == 0 for c in t.droplets):
            self.born.append(self.n)
        self.log.append((t.x, t.y, t.phase, self.surface))
        self.n += 1

    def run(self, ticks: int, relx=None) -> None:
        for _ in range(ticks):
            self.tick(relx)


# --- the fish ----------------------------------------------------------------------------------


def fish(x: int = 498, y: int = 341, flags: int = 0x4000) -> Blowfish:
    f = Blowfish(place_x=x, place_y=y, box=FISH_BOX)
    init_blowfish(f, flags)
    return f


class FishSim:
    """One fish and a synthetic hero (``x16 += vx`` after each fish update, the harness of
    §2.55.g): ``hero_x`` is the feet x, ``vx`` px/tick."""

    def __init__(self, f: Blowfish, hero_x: int, vx: float = 0.0, hero_y: int = 341):
        from lomax_modern.engine.blowfish import update_blowfish

        self.fish, self.update = f, update_blowfish
        self.state = make_state()
        self.state.entities = SimpleNamespace(water=water(), blowfish=[f])
        self.hero_x = float(hero_x)
        self.state.player.vx = vx
        self.state.player.y = float(hero_y - self.state.player.height)
        self.n = 0
        self.max_vx = 0.0

    def tick(self) -> None:
        pl = self.state.player
        pl.x = self.hero_x - 1  # width 2: feet x = int(x + 1)
        self.state.tick_count = self.n
        self.update(self.state, self.fish)
        self.max_vx = max(self.max_vx, abs(self.fish.vx16) / 65536)
        self.hero_x += pl.vx
        self.n += 1

    def run(self, ticks: int) -> None:
        for _ in range(ticks):
            self.tick()


# --- a synthetic world with resolved art -------------------------------------------------------

#: Per clip, the pose layers: (sprite, dx, dy, width, height, palette slot, pixels, keyframe
#: flags).  Distinct slot per layer, asymmetric pixels, one mirrored (0x08) layer.
BOOT_LAYERS = (
    (2, -5, -3, 3, 2, 4, bytes([1, 2, 3, 4, 5, 6]), 0),
    (3, -67, -15, 4, 3, 6, bytes(range(1, 13)), 0x08),
)
BOOT_MISSING_SPRITE = 106  # keyframe 0 resolves to no layer (Q108 b): skipped
KURK_LAYERS = ((4, -5, -7, 2, 2, 5, bytes([7, 0, 8, 9]), 0),)
FISH_LAYERS = (
    (5, -34, -29, 4, 3, 3, bytes([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]), 0x08),
    (6, -6, 2, 2, 2, 7, bytes([0, 5, 6, 7]), 0),
)
END = 0x80
W, H = 40, 20


def lv06_level(tmp_path, placements):
    """A level whose ``Boot`` (record 1) and ``Blowfish`` (record 2) resolve;
    ``placements`` are ``(type_index, x, y, flags, (0,), None)`` (one parameter pads the entry)."""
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

    def keyframes(layers, last_end=True):
        return tuple(
            (
                sprite,
                1,
                dx & 0xFFFF,
                dy & 0xFFFF,
                (END if last_end and i == len(layers) - 1 else 0) | fl,
            )
            for i, (sprite, dx, dy, *_r, fl) in enumerate(layers)
        )

    boot_kfs = (
        (BOOT_MISSING_SPRITE, 1, 0, 0, 0),
        *keyframes(BOOT_LAYERS),
    )
    records = [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        (
            "Boot",
            0x10,
            [("BOOT", boot_kfs, BOOT_BOX), ("KURK", keyframes(KURK_LAYERS), KURK_BOX)],
        ),
        ("Blowfish", 0x10, [("FISH", keyframes(FISH_LAYERS), FISH_BOX)]),
    ]
    anims = [
        (
            "ANIM",
            anim_payload(
                1, width=w, height=h, type_index=sprite - 1, flags=slot, pixels=px
            ),
        )
        for sprite, _dx, _dy, w, h, slot, px, _f in (
            *BOOT_LAYERS,
            *KURK_LAYERS,
            *FISH_LAYERS,
        )
    ]
    cells = [(0, 0xC0 if row == 15 else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, 15 * 16 + 16 - 24, 0, (1,), None), *placements]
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
