"""DBG-1: QA debug options for hand-testing (never part of the faithful game).

``DebugOptions`` lives on :class:`~lomax_modern.engine.state.GameState` (``state.debug``).  It is set
once when the session is created and is **not** part of a :class:`Snapshot`: restoring a snapshot
keeps the options the session was started with.  The options are applied at one point,
``GameState.apply_debug_start`` -- after the first level load and at the end of every level rebuild
(a death), so "start with the helmet" means every level start.  A future sub-level swap must call
it too.  Everything is off by default; a run with any option on is never an authentic run.

This module imports nothing from the engine (``state`` imports it), so it only touches the
state's public fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .state import GameState


@dataclass(frozen=True)
class DebugOptions:
    """Which QA options a session was started with."""

    lives: bool = False
    helmet: bool = False
    spare: bool = False
    weapons: bool = False

    def names(self) -> tuple[str, ...]:
        """The active options in the fixed order ``lives helmet spare weapons``."""
        return tuple(
            name
            for name in ("lives", "helmet", "spare", "weapons")
            if getattr(self, name)
        )

    def any(self) -> bool:
        return bool(self.names())


NO_DEBUG = DebugOptions()

#: Every weapon the engine models: ``(weapon_counts slot, name, count granted)``.  The slots are the
#: six words of ``0x466830`` (file-formats §2.14.f); the names are the consumers found there.
#: **A weapon card (S0-19, S0-20, ...) adds its weapon here**; ``tests/unit/test_debug_options.py``
#: fails while a slot of the engine's own weapon tables (HUD clips, pot pickup slots, the counts
#: list) is missing.  A real pot pickup *sets* the count to 5, 5, 5, 10, 5, 10 for slots 0..5
#: (§2.44.b); the 99 here is the debug grant only, the most the HUD can show (count mod 100).
WEAPON_GRANTS: tuple[tuple[int, str, int], ...] = (
    (0, "stretching hook (state 0x8000, §2.60)", 99),
    (1, "glide / high jump (0x59F1E0)", 99),
    (2, "bomb throw (state 0x900)", 99),
    (3, "slot 3 (consumer not identified)", 99),
    (4, "BUI1 (state 0x80000)", 99),
    (5, "DREI throw (state 0x40100)", 99),
)


def give_all_weapons(state: GameState) -> None:
    """Put every weapon of :data:`WEAPON_GRANTS` in the inventory and select the first."""
    for slot, _name, count in WEAPON_GRANTS:
        state.weapon_counts[slot] = count
    state.weapon_select = WEAPON_GRANTS[0][0]


def apply_debug_start(state: GameState) -> None:
    """Apply the session's options to a level start (first load or rebuild)."""
    options = state.debug
    if options.helmet:
        state.helmet = True
    if options.spare:
        state.spare_helmet = True
    if options.weapons:
        give_all_weapons(state)


def title_suffix(options: DebugOptions, extra: tuple[str, ...] = ()) -> str:
    """``" [DEBUG: lives helmet]"`` for the window title, ``""`` when nothing is on.

    ``extra`` names debug switches that are not level options (``unlock-map``).
    """
    names = options.names() + extra
    return f" [DEBUG: {' '.join(names)}]" if names else ""
