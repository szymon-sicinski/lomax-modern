"""Hero attack query and report (FL15b: SPIN; ``docs/file-formats.md`` §2.14.c).

Hero side only: no target is touched here (the kill is FL15d).  Tags: [V] verified
in the exe, [M] measured, [H] hypothesis.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .entities import SPIN_BOX, SPIN_COOLDOWN_TICKS, TUMB_BOX, Player
from .helmet import RULES_LINE as THROW_RULES_LINE
from .helmet import helmet_hits

if TYPE_CHECKING:
    from .state import GameState, Snapshot

RULES_LINE = (
    "attack rules: spin = jump newly pressed while airborne with hold counter < 0x9000, "
    "8-pose loop at rate 128, 15-17 ground ticks, no LND1, a launch keeps the ground phase (FL60), contact skipped [V §2.14.c]; "
    f"cooldown none ({SPIN_COOLDOWN_TICKS}) [V]; box (-7,-50,7,-8) not mirrored [M]; "
    "ground-phase off-by-one (wrap tick drawn as SPIN) and sound 0x2B not played [H]; "
    "kill = FL15d (see hits); TUMB = Down on a steep cell, box (-12,-41,12,-9) [M], held until the clip wraps, slide = steep movement row [V §2.26]"
)


def attack_sources(
    snapshot: Snapshot,
) -> list[tuple[str, tuple[int, int, int, int], float]]:
    """``(source, box, hitter vx)`` per active attack: ``spin`` / ``tumb`` / ``helmet``.

    The hitter's vx is the hero's for SPIN and TUMB and the projectile's for the helmet
    (§2.14.h: the sign of a ``Moneybag``'s fall comes from it).
    """
    out: list[tuple[str, tuple[int, int, int, int], float]] = []
    if snapshot.attack in ("spin", "tumb"):
        from .state import _feet

        fx, fy = _feet(Player(x=snapshot.x, y=snapshot.y))
        left, top, right, bottom = SPIN_BOX if snapshot.attack == "spin" else TUMB_BOX
        out.append(
            (snapshot.attack, (fx + left, fy + top, fx + right, fy + bottom), snapshot.vx)
        )
    vx = snapshot.projectile["vx"] if snapshot.projectile else 0.0
    out += [("helmet", box, vx) for box in helmet_hits(snapshot)]
    return out


def attack_hits(snapshot: Snapshot) -> list[tuple[int, int, int, int]]:
    """World-space attack boxes ``(left, top, right, bottom)`` for a snapshot.

    ``[]`` when no attack is active, else the SPIN (or TUMB, FL15d) clip box around the
    hero's feet origin (not mirrored by facing) and the helmet projectile's box (FL15c);
    the one box query ``hits.py`` reads.
    """
    return [box for _source, box, _vx in attack_sources(snapshot)]


def track_spin_chain(state: GameState) -> None:
    """FL60: extend or open the current SPIN chain at the end of a tick (§2.35).

    A chain is a maximal run of ticks with ``spin_active``; entries are
    ``[A, B, N, K]`` = first tick, last tick, air presses, bridged launches.
    """
    p = state.player
    pressed, bridged = p.spin_pressed, p.spin_launch_bridged
    p.spin_pressed = p.spin_launch_bridged = False
    if not p.spin_active:
        return
    tick = state.tick_count
    if state.spin_chains and state.spin_chains[-1][1] == tick - 1:
        chain = state.spin_chains[-1]
        chain[1] = tick
    else:
        chain = [tick, tick, 0, 0]
        state.spin_chains.append(chain)
    chain[2] += pressed
    chain[3] += bridged


def attack_report(state: GameState) -> str:
    """The ``attacks:`` block of the slice report."""
    if state.attacks:
        lines = [f"attacks: {len(state.attacks)}"]
        lines += [f"  {a}" for a in state.attacks]
    else:
        lines = [f"attacks: none in {state.tick_count} ticks"]
    lines += [
        f"  spin: chain of {n} spins from tick {a} to {b} (relaunch lockouts bridged: {k})"
        for a, b, n, k in state.spin_chains
    ]
    lines.append(f"  {RULES_LINE}")
    lines.append(f"  {THROW_RULES_LINE}")
    return "\n".join(lines)
