"""The per-world level caps (plan 62, D17): data only, no imports from the package.

A leaf module so that the engine (:mod:`~lomax_modern.engine.sequence`) and the launcher read the
same table without loading each other.
"""

from __future__ import annotations

from typing import NamedTuple


class WorldCap(NamedTuple):
    """One world: its last ``(section, sub-level)`` and whether it has passed its gates."""

    name: str
    end: tuple[int, int]
    passed_gates: bool


#: In play order. Set ``passed_gates`` only when the world has passed every one of its gates.
WORLD_CAPS: tuple[WorldCap, ...] = (
    WorldCap("MEDIEVAL/VILLAGE", (5, 1), True),
    WorldCap("HAUNTED", (12, 1), False),
    WorldCap("WEST", (17, 1), False),
    WorldCap("ED", (20, 1), False),
)


def passed_end(worlds: tuple[WorldCap, ...]) -> tuple[int, int]:
    """The end of the last passed world; a world after one that has not passed does not count."""
    end: tuple[int, int] | None = None
    for world in worlds:
        if not world.passed_gates:
            break
        end = world.end
    if end is None:
        raise ValueError("the first world has not passed its gates")
    return end


#: The upper bound of the debug starts (``--modelled-through``, the launcher's level picker). A
#: world's wiring card raises it to that world's end once its levels load.
MODELLED_LIMIT: tuple[int, int] = (5, 1)
