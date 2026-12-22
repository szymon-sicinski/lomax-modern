"""Synthetic fixtures for the tree tests (docs/file-formats.md §2.40.h).  No game bytes.

The boxes of §2.40.b are test constants; the hero is the "fixed hero" of §2.40.h.
"""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine.platforms import ObjectSupport, begin_pass
from lomax_modern.engine.trees import (
    FallingTree,
    LooseTree,
    init_falling,
    init_loose,
    loose_cb,
    update_falling,
    update_loose,
)

EX, EY = 1000, 300  # the entity's origin in every series
FAR = -5000

LOOSE_LEFT = (-127, -1, 0, 7)  # record 26, flags 0x100
LOOSE_RIGHT = (0, -1, 127, 7)  # record 27, flags 0x101
TREE = (-7, -120, 3, -1)
LINK = (-118, -5, 13, 11)
RECH = (-14, -6, 123, 36)
BOXES = {"TREE": TREE, "LINK": LINK, "RECH": RECH}


def make_state():
    """A state exposing what the trees and the claims read; sounds are logged."""
    player = SimpleNamespace(
        x=0.0,
        y=0.0,
        width=2,
        height=10,
        vx=0.0,
        vy=0.0,
        on_ground=True,
        jump_lockout=0,
        facing=1,
    )
    state = SimpleNamespace(
        player=player, death_timer=0, shake=0, tick_count=0, sounds=[]
    )

    def emit_sound(sound_id, entity=0, lock=0, **_kw):
        state.sounds.append((state.tick_count, sound_id))
        return True

    state.emit_sound = emit_sound
    return state


def loose(flags: int = 0x100, p0: int = 64) -> LooseTree:
    t = LooseTree(
        place_x=EX,
        place_y=EY,
        flags=flags,
        p0=p0,
        boxes={"TREE": LOOSE_RIGHT if flags & 1 else LOOSE_LEFT},
    )
    init_loose(t)
    t.spawned = True
    return t


def falling(flags: int = 0x100, p0: int = 45, *, fallen: bool = False) -> FallingTree:
    t = FallingTree(
        place_x=EX, place_y=EY, flags=flags, p0=p0, boxes=dict(BOXES), fallen=fallen
    )
    init_falling(t)
    t.spawned = True
    return t


class Sim:
    """Drives one tree tick by tick with a fixed hero (feet x := E.x + relx before each tick).

    ``relx = None`` = the hero is away.  The feet y is the surface the handler claimed the
    previous tick; at tick 1 (or after being away) ``E.y + T + cb(relx)`` when ``cb`` is
    given, else ``y``.
    """

    def __init__(self, tree, update, *, cb=None, y: int = EY):
        self.tree, self.update, self.cb, self.y = tree, update, cb, y
        self.state = make_state()
        self.support = ObjectSupport()
        self.t = 0
        self.surface: int | None = None
        self.push16 = 0  # the x16 change the handler added to the hero in the last tick

    def tick(self, relx=None, *, vx=0.0, on_ground=True, facing=1) -> None:
        pl = self.state.player
        self.t += 1
        self.state.tick_count = self.t
        if relx is None:
            pl.x, self.support.rider, self.surface = float(FAR), None, None
        else:
            pl.x = float(EX + relx - 1)
            if self.surface is not None:
                feet = self.surface
            elif self.cb is not None:
                feet = EY + self.tree.box[1] + self.cb(self.tree, relx)
            else:
                feet = self.y
            pl.y = float(feet - pl.height)
        pl.vx, pl.on_ground, pl.facing = vx, on_ground, facing
        x0 = pl.x
        begin_pass(self.support, self.state)
        self.update(self.state, self.support, self.tree)
        self.push16 = round((pl.x - x0) * 65536)
        self.surface = self.support.best if relx is not None else None


class LooseSim(Sim):
    def __init__(self, tree: LooseTree):
        super().__init__(tree, update_loose, cb=loose_cb)

    def run(self, ticks: int, relx, on=lambda t: True) -> None:
        for _ in range(ticks):
            self.tick(relx if on(self.t + 1) else None)

    def sound_ticks(self) -> list[int]:
        return [t for t, sid in self.state.sounds if sid == 70]


class FallingSim(Sim):
    def __init__(self, tree: FallingTree):
        super().__init__(tree, update_falling, y=EY)

    def push(self, ticks: int, relx: int = -18, vx: float = 1.0) -> None:
        for _ in range(ticks):
            self.tick(relx, vx=vx)

    def sound_ticks(self, sound_id: int) -> list[int]:
        return [t for t, sid in self.state.sounds if sid == sound_id]
