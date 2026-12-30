"""BON-B4: play one bonus level with the carried state (roadmap 58 §5 D2, D7; Q7, Q26).

:func:`play_bonus` loads sub-level ``k`` of section 21 through :func:`~.run.run_slice`, plays it
and returns how it ended with the carried state that comes out.  Nothing is read from or written to
a save, the cursor is not advanced (``bonus.take`` does that before) and no story section moves:
the flow that calls this is BON-B5a's.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..exe_tables import SectionTable
from .backdrop_geom import variant_key
from .bonus import BONUS_LEVELS
from .bonus_end import BonusEnd
from .progress import CarriedState, top_up_lives
from .render import Frame
from .run import SliceReport, run_slice
from .savesession import GAME_OVER_HOLD_TICKS
from .savestate import carried_from, enter_carried
from .sections import ResolvedLevel, resolve_level
from .state import GameState

__all__ = ["BONUS_SECTION", "BonusResult", "BonusSession", "play_bonus"]

BONUS_SECTION = 21  # [V] §2.67.a


class BonusSession:
    """The seam :func:`~.run.run_slice` calls: ``enter`` once, ``after_tick`` after every tick.

    ``end`` stays :attr:`~.bonus_end.BonusEnd.QUIT`, and ``carried`` the carried-in state, if the
    run stops before the level ends (also by an exception from the caller's frame sink).
    """

    def __init__(self, carried: CarriedState) -> None:
        self.carried_in = carried
        self.carried = carried
        self.end = BonusEnd.QUIT
        self._over_ticks = 0

    def enter(self, state: GameState) -> None:
        state.in_bonus = True
        enter_carried(self.carried_in, state)
        if state.level.hud is not None:
            state.level.hud.bonus_level = False  # §2.67.h: the sign is gone inside a bonus

    def after_tick(self, state: GameState) -> bool:
        """``True`` = the bonus is over, end the run."""
        if state.bonus_end:
            self.end = BonusEnd(state.bonus_end)
            self.carried = carried_from(state)
            return True
        if state.game_over:
            # Q26 / 57 Q18: a game over writes nothing; what was saved (the carried-in state)
            # comes back with the lives topped up.
            self.end = BonusEnd.GAME_OVER
            self.carried = top_up_lives(self.carried_in)
            self._over_ticks += 1
            return self._over_ticks > GAME_OVER_HOLD_TICKS  # its jingle is heard
        return False


@dataclass(frozen=True)
class BonusResult:
    """What came out of one bonus level."""

    end: BonusEnd
    carried: CarriedState
    report: SliceReport
    frame: Frame


log = logging.getLogger(__name__)


def play_bonus(
    game_dir: str | Path,
    table: SectionTable,
    sublevel: int,
    carried: CarriedState,
    world_path: Callable[[ResolvedLevel], Path],
    **run_options,
) -> BonusResult:
    """Play bonus sub-level ``sublevel`` (0…4) from the fresh trapdoor entry.

    ``run_options`` go to :func:`~.run.run_slice` (script, frame sink, sound, music, view width,
    ``max_ticks``, …); by default the run is unbounded and ends when the level does.
    """
    if not 0 <= sublevel < BONUS_LEVELS:
        raise ValueError(f"bonus sub-level {sublevel} is outside 0..{BONUS_LEVELS - 1}")
    resolved = resolve_level(table, BONUS_SECTION, sublevel)
    run_options.setdefault("max_ticks", None)
    run_options.setdefault("level_id", f"{BONUS_SECTION}.{sublevel}")
    session = BonusSession(carried)
    log.info("bonus level: sublevel=%d", sublevel)
    report, frame = run_slice(
        game_dir,
        world_path=world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        variant_key=variant_key(BONUS_SECTION, sublevel),
        entry=True,
        bonus=session,
        **run_options,
    )
    log.info("bonus level end: %s", session.end.name.lower() if session.end else "not ended")
    return BonusResult(session.end, session.carried, report, frame)
