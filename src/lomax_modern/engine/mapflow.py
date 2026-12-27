"""MAP-09: map -> section -> map (roadmap 57 slice 7a; Q4, Q8, Q18, Q19, Q26).

The loop only.  It opens no window and reads no file: the caller gives it the map screen and the
section runner, and :class:`~lomax_modern.engine.savesession.SaveSession` owns the save.

BON-B5a (roadmap 58 §5 D2): between a finished section and the map comes the bonus step, only when
that ``Finish`` took a waiting bonus.
"""

from __future__ import annotations

from collections.abc import Callable

from . import progress as rules
from .progress import CarriedState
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
#: Play one bonus level with the carried state; what comes out, ``LEFT_TO_MAP`` if the player
#: confirmed Esc inside it, or ``None`` if the player quit.
PlayBonus = Callable[[int, CarriedState], "CarriedState | SectionResult | None"]


def run_map_flow(
    session: SaveSession,
    show_map: ShowMap,
    play_section: PlaySection,
    *,
    modelled_through: rules.Cap = None,
    play_bonus: PlayBonus | None = None,
    show_end: Callable[[], bool] | None = None,
    save_failed: Callable[[str], None] | None = None,
) -> None:
    """Alternate the map and the chosen section until one of them quits.

    The progress is read from ``session.data`` before every map: only a finished section changes
    it (the session wrote it), so after a game over or a leave the map shows what is saved.
    An ``unlock_map`` session opens every modelled section.

    ``play_bonus`` runs the bonus the section's ``Finish`` took (the save already counts it), then
    the session writes what came out; ``save_failed`` gets the error if that write fails.  After
    a bonus at the last modelled section ``show_end`` shows the End-of-demo dialog (``False`` =
    the player closed the game).  However the bonus ends, the map follows as after a finish.
    A bonus left by Esc (BON-B5c, Q11) writes nothing more and shows no dialog.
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
        sublevel = session.take_bonus()
        if sublevel is not None and play_bonus is not None:
            carried = play_bonus(sublevel, progress_from_save(session.data).carried)
            if carried is None:  # quit inside: only this bonus is forfeit (Q14)
                return
            if carried is not SectionResult.LEFT_TO_MAP:
                session.finish_bonus(carried)
                if session.error and save_failed is not None:
                    save_failed(session.error)
                if session.last_section and show_end is not None and not show_end():
                    return
        event = rules.MapEvent(_OUTCOMES[result], section)
