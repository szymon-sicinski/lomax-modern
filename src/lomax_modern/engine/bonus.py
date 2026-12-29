"""BON-B1: the waiting bonus and its level cursor, as pure functions (no I/O, no SDL).

``docs/roadmap/58-bonus-levels-milestone.md`` §0b; ``docs/file-formats.md`` §2.67.b, g, i.
``pending`` is the engine's ``bonus_flag`` (``0x59C718``), ``cursor`` the original's
``0x59F178``: the sub-level of section 21 that the next bonus loads.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

__all__ = [
    "BONUS_LEVELS",
    "FREED_BONUS_AT",
    "BonusState",
    "clear_pending",
    "earn",
    "new_game",
    "take",
]

FREED_BONUS_AT = 50  # [V] 0x42CD1B-0x42CD37: at 50 the bonus flag is set, counter 0
BONUS_LEVELS = 5  # [M] §2.67.g: the cursor runs 0…4, then 0 again


@dataclass(frozen=True)
class BonusState:
    """One waiting bonus at most (they never stack) and the cursor."""

    pending: bool = False
    cursor: int = 0


def earn(freed: int, pending: bool) -> tuple[int, bool]:
    """One more freed lemming: the new ``(counter, pending)``.

    The 50th sets ``pending`` and restarts the counter at 0.
    """
    freed += 1
    if freed >= FREED_BONUS_AT:
        return 0, True
    return freed, pending


def take(bonus: BonusState) -> tuple[int | None, BonusState]:
    """At a section end: the bonus sub-level to play (``None`` without one) and what remains.

    The cursor advances as the bonus is taken, so however the bonus ends makes no difference.
    """
    if not bonus.pending:
        return None, bonus
    return bonus.cursor, BonusState(cursor=(bonus.cursor + 1) % BONUS_LEVELS)


def clear_pending(bonus: BonusState) -> BonusState:
    """Game over or continue: the waiting bonus is lost, the cursor is kept (Q10)."""
    return replace(bonus, pending=False)


def new_game() -> BonusState:
    """Nothing waiting, cursor 0 (Q5)."""
    return BonusState()
