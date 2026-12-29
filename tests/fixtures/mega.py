"""Synthetic fixtures for the Mega platform tests (no game bytes)."""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine.megaplatform import MegaPlatform, init_mega, update_mega
from lomax_modern.engine.platforms import ObjectSupport, begin_pass


def triangle() -> tuple[int, ...]:
    """The path-table fixture of docs/file-formats.md §2.39.h.

    ``T[i] = 64 i`` on 0..256, ``64 (512 - i)`` on 256..512, ``T[i + 512] = -T[i]``.
    """
    half = [64 * i if i <= 256 else 64 * (512 - i) for i in range(512)]
    return tuple(half + [-v for v in half])


BOX = (-32, -48, 30, -7)  # record 23's MAIN box (§2.39.g)
FAR = -5000


def make(
    x: int, y: int, flags: int, p: tuple[int, int, int, int, int], w_a: int = 0x53
):
    m = MegaPlatform(
        box=BOX, place_x=x, place_y=y, flags=flags, p=p, field=(flags >> 8) & 3, w_a=w_a
    )
    init_mega(m)
    m.spawned = True
    return m


class Sim:
    """Drives ``update_mega`` tick by tick with a hero who stands on it or is away."""

    def __init__(self, m: MegaPlatform, table):
        self.m, self.table = m, table
        self.state = SimpleNamespace(
            player=SimpleNamespace(
                x=0.0, y=0.0, width=2, height=10, vy=0.0, on_ground=True, jump_lockout=0
            ),
            death_timer=0,
        )
        self.support = ObjectSupport()
        self.place_hero()
        self.t = 0

    def place_hero(self) -> None:
        m, pl = self.m, self.state.player
        pl.x = m.x - 1.0
        pl.y = float(m.y + BOX[1] - pl.height)

    def tick(self, on: bool) -> None:
        pl = self.state.player
        if not on:
            pl.x, self.support.rider = float(FAR), None
        begin_pass(self.support, self.state)
        update_mega(self.state, self.support, self.m, self.table)
        if self.support.best is not None:  # the hero tick: feet on the claimed surface
            pl.y = float(self.support.best - pl.height)
        self.t += 1

    def run(self, ticks: int, on) -> dict[int, tuple[int, int]]:
        out = {}
        for _ in range(ticks):
            self.tick(on(self.t + 1))
            out[self.t] = (self.m.x - self.m.origin_x, self.m.y - self.m.origin_y)
        return out
