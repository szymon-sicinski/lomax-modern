"""Synthetic fixtures for the ``Vissekop`` tests (docs/file-formats.md §2.41.i).  No game bytes."""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine import vissekop as vk
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip, VissekopArt
from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from lomax_modern.engine.vissekop import Vissekop, init_vissekop, update_vissekop
from lomax_modern.engine.water import Water

BOX = (-19, -27, 16, -3)  # VIS's clip box
SURFACE = 669  # 0.2's surface: the fish's y is 695
FAR = -5000
PLACE_X = 2878
VIS_RATE = 64


def make(
    x: int = PLACE_X, flags: int = 0, surface: int = SURFACE, poses: int = 5
) -> Vissekop:
    v = Vissekop(
        box=BOX,
        place_x=x,
        place_y=695,
        flags=flags,
        window=(flags >> 8) & 3,
        mirrored=bool(flags & 1),
        poses=poses,
    )
    init_vissekop(v, surface)
    v.spawned = True
    return v


class Sim:
    """Drives ``update_vissekop`` one tick at a time with a hero who stands on it or is away.

    ``self.t`` is the number of the tick being (or last) run, starting at 1, and is also
    ``state.tick_count`` (the global counter ``0x52C564`` [H]).
    """

    def __init__(self, v: Vissekop) -> None:
        self.v = v
        self.sounds: list[tuple] = []
        self.state = SimpleNamespace(
            player=SimpleNamespace(
                x=float(FAR),
                y=0.0,
                width=2,
                height=10,
                vy=0.0,
                on_ground=True,
                jump_lockout=0,
            ),
            death_timer=0,
            tick_count=0,
            level=SimpleNamespace(collision_at=lambda cx, cy: 0),  # open water: no wall
            entities=SimpleNamespace(water=Water(x=125, y=SURFACE), vissekops=[v]),
            emit_sound=lambda sid, pos=None: self.sounds.append((self.t, sid, pos)),
        )
        self.support = ObjectSupport()
        self.t = 0
        self.seen: set[int] = set()
        self._keep: list = []  # keeps every child alive so no id is reused
        self.births: dict[int, list[int]] = {
            0: [],
            1: [],
        }  # child kind -> ticks of birth
        self.bubl_ticks: list[int] = []

    def tick(self, on: bool) -> None:
        v, pl = self.v, self.state.player
        self.t += 1
        self.state.tick_count = self.t
        if not on:
            pl.x, self.support.rider = float(FAR), None
        elif self.support.rider is None:  # a hero who lands: feet exactly on the top
            pl.x = v.x - 1.0
            pl.y = float(v.y + BOX[1] - pl.height)
        begin_pass(self.support, self.state)
        n_bubl = len(self.state.entities.water.bubbles)
        update_vissekop(self.state, self.support, v)
        if len(self.state.entities.water.bubbles) > n_bubl:
            self.bubl_ticks.append(self.t)
        for c in v.children:
            if id(c) not in self.seen:
                self.seen.add(id(c))
                self._keep.append(c)
                self.births[c.kind].append(self.t)
        if (
            self.support.best is not None
        ):  # the hero's tick: feet on the claimed surface
            pl.y = float(self.support.best - pl.height)
        vk._update_children(v)  # children update from the tick after their birth

    def run(self, ticks: int, on=lambda t: False) -> dict[int, tuple[int, int]]:
        out = {}
        for _ in range(ticks):
            self.tick(on(self.t + 1))
            out[self.t] = (self.v.x, self.v.y)
        return out


# --- clips for the draw tests ----------------------------------------------------------------


def _pose(*layers):
    return tuple(HudSprite(dx, dy, w, h, px, slot) for dx, dy, w, h, slot, px in layers)


def vissekop_art() -> VissekopArt:
    """5 distinct asymmetric poses: pose ``i`` has a 3 x 2 layer (slot 7) at dx ``-i`` and a
    2 x 2 layer (slot 3) at dy ``-i - 2``, so every layer, slot and pose is told apart."""
    vis = SpriteClip(
        VIS_RATE,
        tuple(
            _pose(
                (-i, -5, 3, 2, 7, (1, 2, 3, 4, 5, 6)),
                (2, -i - 2, 2, 2, 3, (i + 1, 0, 8, 9)),
            )
            for i in range(5)
        ),
        7,
    )
    bub = SpriteClip(32, tuple(_pose((0, 0, 2, 2, 7, (6,) * 4)) for _ in range(5)), 7)
    spl4 = SpriteClip(76, tuple(_pose((1, -2, 2, 1, 5, (9, 9))) for _ in range(8)), 5)
    return VissekopArt(BOX, vis, bub, spl4)
