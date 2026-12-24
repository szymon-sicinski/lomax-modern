"""MAP-02: the player's progress as plain data, and the map's pure rules over it.

``docs/roadmap/57-map-and-autosave-milestone.md`` (D1, D3, D6; Q1, Q6-Q8, Q18, Q20).  Nothing
here does I/O or draws: every function returns a new value.  Sections are 0-based, one map stop
each.  There are **no per-section snapshots** (Q6): one carried state is kept.

``modelled_through`` is a ``(section, sub-level)`` cap; ``None`` reads
:data:`~lomax_modern.engine.sequence.MODELLED_THROUGH` at call time, never a copy (R4).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum

from . import entities, sequence

Cap = tuple[int, int] | None


@dataclass(frozen=True)
class CarriedState:
    """What crosses a section hand-over and is saved (§2.38.f, §2.53.c; Q20).

    ``bonus_cursor`` crosses but is not in the save file yet (BON-B2).

    The defaults are a new game's.  The rest of the carry table is not saved: the bonus flag is
    cleared at a section hand-over, a helmet in flight returns to the head, and the HUD flash
    timer is only a display timer.
    """

    lives: int = field(default_factory=lambda: entities.STARTING_LIVES)
    coins: int = 0
    freed_lemmings: int = 0
    helmet: bool = False
    spare_helmet: bool = False
    weapon_select: int = 1
    weapon_counts: tuple[int, ...] = (0, 0, 0, 0, 0, 0)
    bonus_cursor: int = 0  # BON-B1: crosses hand-overs; saved from BON-B2 on

    def __post_init__(self) -> None:
        object.__setattr__(self, "weapon_counts", tuple(self.weapon_counts))


@dataclass(frozen=True)
class Progress:
    """The furthest section reached and the one carried state."""

    furthest: int = 0
    carried: CarriedState = field(default_factory=CarriedState)


class Outcome(Enum):
    """How the player arrives on the map."""

    START = "start"
    FINISHED = "finished"
    LOST = "lost"
    LEFT = "left"


@dataclass(frozen=True)
class MapEvent:
    """An arrival on the map; ``section`` is the one just played (none at the start)."""

    outcome: Outcome
    section: int | None = None

    def __post_init__(self) -> None:
        if self.outcome is not Outcome.START and self.section is None:
            raise ValueError(f"a {self.outcome.value} event needs the section just played")


def _last_section(modelled_through: Cap) -> int:
    cap = sequence.MODELLED_THROUGH if modelled_through is None else modelled_through
    return cap[0]


def unlocked_through(progress: Progress, modelled_through: Cap = None) -> int:
    """The last section the player may select: ``furthest``, at most the last modelled one."""
    return min(progress.furthest, _last_section(modelled_through))


def unlock_all(progress: Progress, modelled_through: Cap = None) -> Progress:
    """Debug: ``progress`` with every modelled section selectable; the carried state is kept."""
    return replace(progress, furthest=_last_section(modelled_through))


def step_left(selected: int, progress: Progress, modelled_through: Cap = None) -> int:
    """LEFT: the previous section; nothing on the first one."""
    return max(min(selected - 1, unlocked_through(progress, modelled_through)), 0)


def step_right(selected: int, progress: Progress, modelled_through: Cap = None) -> int:
    """RIGHT: the next section; nothing on the last unlocked one."""
    return min(selected + 1, unlocked_through(progress, modelled_through))


def finish_section(
    progress: Progress,
    section: int,
    ended_state: CarriedState,
    modelled_through: Cap = None,
) -> Progress:
    """A finished section, first play or replay (Q7): keep what the player ended with.

    ``section + 1`` is unlocked if the build models it.  The mark is never lowered, also not when
    it is already beyond this build's cap.
    """
    reached = min(section + 1, _last_section(modelled_through))
    return Progress(furthest=max(progress.furthest, reached), carried=ended_state)


def top_up_lives(state: CarriedState, starting_lives: int | None = None) -> CarriedState:
    """Game over (Q18): raise the lives to the new game's number if the state holds fewer."""
    if starting_lives is None:
        starting_lives = entities.STARTING_LIVES
    return replace(state, lives=max(state.lives, starting_lives))


def initial_selection(progress: Progress, event: MapEvent, modelled_through: Cap = None) -> int:
    """Where the miniature stands (Q8).

    At the start the newest unlocked section, after a finish the one after the section just
    played, after a loss or a leave the section just played; never beyond the unlocked ones.
    """
    unlocked = unlocked_through(progress, modelled_through)
    if event.section is None or event.outcome is Outcome.START:
        return unlocked
    step = 1 if event.outcome is Outcome.FINISHED else 0
    return min(event.section + step, unlocked)
