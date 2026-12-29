"""``Spikes`` (§2.56.c, LV-08; ``0x427060``-``0x42709D``): a hit box and nothing else.

The strip touches no hero state itself: the hero's contact loop (:func:`contact.step_contact`)
treats it as a hurting box that (``0x200000``) is **not** exempted by the hero's ``SPIN`` /
``TUMB`` clip, tests it with the closed box test, cannot be stomped, and hurts through the
ordinary hurt routine with the strip's x as the source (knock-back away from it).  The strip is
drawn by the generic placed-sprite path (its one ``OUCH`` clip; the ceiling records carry the
vertical mirror in their keyframe flags); the hurt box is the ``OUCH`` clip box of the world's
record, read at load.

[H]: the strip has no wake window here: a hero who touches it is on screen, hence inside the
(80, 80) spawn/despawn window of §2.56.g, so the window cannot change a contact.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState

RULES_LINE = (
    "spikes rules [V §2.56.c, M]: the OUCH clip box at the placement, closed on all four edges; "
    "hurts a walking, jumping, spinning and tumbling hero; never stomped; helmet lost or death by "
    "the ordinary hurt, knock-back away from the strip's x; [H]: the order against other "
    "hurting sources on the same tick, no wake window (a touching hero is on screen)"
)


@dataclass
class Spikes:
    """One spike strip placement."""

    index: int
    gnmy_index: int
    x: int
    y: int
    box: tuple[int, int, int, int]
    #: ``0x200000``: SPIN / TUMB do not protect against this source (§2.56.c).
    ignores_spin_exemption: bool = True


def new_spikes(level: Level) -> list[Spikes]:
    """One strip per ``Spikes`` placement whose ``OUCH`` box resolved (``level.spikes_box``)."""
    out: list[Spikes] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        box = level.spikes_box.get(gnmy_index)
        if placement_role(entry.name) != "spikes" or box is None:
            continue
        out.append(Spikes(len(out), gnmy_index, entry.x, entry.y, box))
    return out


def spikes_report(state: GameState) -> str:
    """The ``spikes:`` block of the slice report; empty without a strip."""
    strips = state.entities.spikes
    if not strips:
        return ""
    return f"spikes: {len(strips)} placements\n  {RULES_LINE}"
