"""MAP-04: save data <-> game state (roadmap 57 slice 4a; D2, D6, Q18, Q20, Q21, Q26).

Nothing here reads or writes a file.  What crosses a section is not listed again: both directions
go through :func:`~lomax_modern.engine.sequence.carry_across_section` (R8), and the saved names
are those of :class:`~lomax_modern.engine.progress.CarriedState`.
"""

from __future__ import annotations

from dataclasses import asdict, fields, replace
from types import SimpleNamespace

from ..save import SaveData
from .progress import (
    Cap,
    CarriedState,
    Progress,
    finish_section,
    top_up_lives,
    unlocked_through,
)
from .sequence import carry_across_section
from .state import GameState

__all__ = [
    "capture",
    "carried_from",
    "enter_carried",
    "progress_from_save",
    "restore",
    "restore_after_game_over",
]


class _HandOver:
    """The receiving side of a carry that touches no real state."""

    projectile = None
    _return_helmet = GameState._return_helmet

    def emit_sound(self, *args: object, **kwargs: object) -> None:
        pass


def _carried(source: object) -> CarriedState:
    return CarriedState(**{f.name: getattr(source, f.name) for f in fields(CarriedState)})


def _stored(save: SaveData | None) -> Progress:
    """The save as progress, its mark as written."""
    save = SaveData() if save is None else save
    return Progress(furthest=save.furthest_section, carried=_carried(save))


def progress_from_save(save: SaveData | None, modelled_through: Cap = None) -> Progress:
    """The loaded save for this build; ``None`` is a new game.

    A mark beyond the modelled sections is clamped here, in memory only (Q26, R9).  Pass the
    :class:`SaveData`, not this result, to :func:`capture`, so the file keeps its mark.
    """
    progress = _stored(save)
    return replace(progress, furthest=unlocked_through(progress, modelled_through))


def carried_from(state: GameState) -> CarriedState:
    """The carried state as a hand-over leaves it (a flying helmet is back).  ``state`` is read
    only."""
    handed_over = _HandOver()
    carry_across_section(state, handed_over)
    return _carried(handed_over)


def capture(
    previous: SaveData | None,
    state: GameState,
    section: int,
    modelled_through: Cap = None,
) -> SaveData:
    """What to save when ``section`` (0-based) is finished with ``state``.

    The carried state is taken as the ``Finish`` hand-over leaves it: a helmet in flight is back
    on the head.  ``previous`` is the save as loaded; its mark is never lowered (Q7).  ``state``
    is not changed.
    """
    progress = finish_section(_stored(previous), section, carried_from(state), modelled_through)
    return SaveData(furthest_section=progress.furthest, **asdict(progress.carried))


def enter_carried(carried: CarriedState, new_state: GameState) -> None:
    """Give a freshly built ``new_state`` the ``carried`` state."""
    # What is not saved (Q20) enters as in a fresh state.
    source = SimpleNamespace(
        **asdict(carried), bonus_flag=False, helmet_flying=False, flash_timer=0
    )
    carry_across_section(source, new_state)


def restore(save: SaveData, new_state: GameState) -> None:
    """Give a freshly built ``new_state`` the saved carried state (D2: whatever the section)."""
    enter_carried(_carried(save), new_state)


def restore_after_game_over(
    save: SaveData, new_state: GameState, starting_lives: int | None = None
) -> None:
    """:func:`restore`, with the lives raised to ``starting_lives`` if the save holds fewer (Q18)."""
    enter_carried(top_up_lives(_carried(save), starting_lives), new_state)
