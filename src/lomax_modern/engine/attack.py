"""Hero attack query and report (FL15b: SPIN; ``docs/file-formats.md`` §2.14.c).

Hero side only: no target is touched here (the kill is FL15d).  Tags: [V] verified
in the exe, [M] measured, [H] hypothesis.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .entities import SPIN_BOX, SPIN_COOLDOWN_TICKS, Player
from .helmet import RULES_LINE as THROW_RULES_LINE
from .helmet import helmet_hits

if TYPE_CHECKING:
    from .state import GameState, Snapshot

RULES_LINE = (
    "attack rules: spin = jump newly pressed while airborne with hold counter < 0x9000, "
    "8-pose loop at rate 128, 15-17 ground ticks, no LND1, contact skipped [V §2.14.c]; "
    f"cooldown none ({SPIN_COOLDOWN_TICKS}) [V]; box (-7,-50,7,-8) not mirrored [M]; "
    "ground-phase off-by-one (wrap tick drawn as SPIN) and sound 0x2B not played [H]; "
    "no target touched, kill = FL15d"
)


def attack_hits(snapshot: Snapshot) -> list[tuple[int, int, int, int]]:
    """World-space attack boxes ``(left, top, right, bottom)`` for a snapshot.

    ``[]`` when no attack is active, else the SPIN clip box around the hero's feet
    origin (not mirrored by facing) and the helmet projectile's box (FL15c); the one
    query FL15d reads.
    """
    boxes = helmet_hits(snapshot)
    if snapshot.attack != "spin":
        return boxes
    from .state import _feet

    fx, fy = _feet(Player(x=snapshot.x, y=snapshot.y))
    left, top, right, bottom = SPIN_BOX
    return [(fx + left, fy + top, fx + right, fy + bottom), *boxes]


def attack_report(state: GameState) -> str:
    """The ``attacks:`` block of the slice report."""
    if state.attacks:
        lines = [f"attacks: {len(state.attacks)}"]
        lines += [f"  {a}" for a in state.attacks]
    else:
        lines = [f"attacks: none in {state.tick_count} ticks"]
    lines.append(f"  {RULES_LINE}")
    lines.append(f"  {THROW_RULES_LINE}")
    return "\n".join(lines)
