"""The coin's sparkle trail: the ``TAIL`` emitter (``docs/file-formats.md`` §2.32, §2.32.a).

Four world-fixed particles ``[x16, y16, age]`` that respawn at the coin every 24 ticks, 6 ticks
apart [V].  No scatter (mask 0), no velocity, no random draw.  Purely visual: nothing here
feeds back into the coins.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .lorock import PARTICLE_LIFE, PARTICLE_START_AGES

SPAWN_DX, SPAWN_DY = -8, -10  # [V] 0x42B9DE-0x42BA59, mask 0
DEAD_AGE = -10000  # [V]


def _new_parts() -> list[list[int]]:
    return [[0, 0, age] for age in PARTICLE_START_AGES]


@dataclass
class SparkleTrail:
    parts: list[list[int]] = field(default_factory=_new_parts)
    #: The owner's position at the last enabled step (or pick-up): the draw cull of a trail
    #: whose coin is gone.
    x: int = 0
    y: int = 0

    def step(
        self,
        x: int,
        y: int,
        enabled: bool,
        mask: int = 0,
        rand: Callable[[], int] | None = None,
    ) -> bool:
        """``0x42B9B0``: one tick; ``True`` while any particle reached age >= 0.

        A respawn is at ``((rand & mask) + e - mask // 2 + SPAWN_D)`` (§2.44.f).  With ``rand``
        ``None`` (the coin) nothing is drawn and the result is the plain mask-0 spawn; with a
        ``rand`` it is called twice per respawn (x, then y) whatever the mask.
        """
        if enabled:
            self.x, self.y = x, y
        alive = False
        for part in self.parts:
            part[2] += 1
            alive |= part[2] >= 0
            if part[2] == 0 or part[2] >= PARTICLE_LIFE:
                if enabled:
                    rx = ry = 0
                    if rand is not None:
                        rx, ry = rand() & mask, rand() & mask
                    part[0] = (rx + x - mask // 2 + SPAWN_DX) << 16
                    part[1] = (ry + y - mask // 2 + SPAWN_DY) << 16
                    part[2] = 0
                else:
                    part[2] = DEAD_AGE
        return alive

    def spawned_now(self) -> int:
        """Particles (re)spawned by the last step: only a spawn leaves age 0."""
        return sum(part[2] == 0 for part in self.parts)

    def capture(self) -> tuple:
        return (self.x, self.y, tuple(tuple(p) for p in self.parts))

    @classmethod
    def from_capture(cls, data) -> SparkleTrail:
        x, y, parts = data
        return cls([list(p) for p in parts], x, y)
