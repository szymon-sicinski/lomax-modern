"""MAP-09: map -> section -> map (roadmap 57 slice 7a; Q4, Q8, Q18, Q19, Q26).

The loop only.  It opens no window and reads no file: the caller gives it the map screen and the
section runner, and :class:`~lomax_modern.engine.savesession.SaveSession` owns the save.
"""

from __future__ import annotations

from collections.abc import Callable

from . import progress as rules
from .savesession import SaveSession, SectionResult
from .savestate import progress_from_save

__all__ = ["run_map_flow"]

#: How a section run that did not quit arrives back on the map.
_OUTCOMES = {
    SectionResult.FINISHED: rules.Outcome.FINISHED,
    SectionResult.GAME_OVER: rules.Outcome.LOST,
    SectionResult.LEFT_TO_MAP: rules.Outcome.LEFT,
}

#: Show the map; the section chosen, or ``None`` to leave the game.
ShowMap = Callable[[rules.Progress, rules.MapEvent], "int | None"]
#: Play one section from its first level.
PlaySection = Callable[[int], SectionResult]


def run_map_flow(
    session: SaveSession,
    show_map: ShowMap,
    play_section: PlaySection,
    *,
    modelled_through: rules.Cap = None,
) -> None:
    """Alternate the map and the chosen section until one of them quits.

    The progress is read from ``session.data`` before every map: only a finished section changes
    it (the session wrote it), so after a game over or a leave the map shows what is saved.
    An ``unlock_map`` session opens every modelled section.
    """
    event = rules.MapEvent(rules.Outcome.START)
    while True:
        progress = progress_from_save(session.data, modelled_through)
        if session.unlock_map:
            progress = rules.unlock_all(progress, modelled_through)
        section = show_map(progress, event)
        if section is None:
            return
        result = play_section(section)
        if result is SectionResult.QUIT:
            return
        event = rules.MapEvent(_OUTCOMES[result], section)
