"""MAP-05: the save wired into the level chain (roadmap 57 slice 4b; Q7, Q17-Q19, Q25, Q26).

A :class:`SaveSession` is handed to :func:`~lomax_modern.engine.run.run_slice` by the map flow
(MAP-09) for a section chosen on the map.  Without one the chain never reads or writes a save,
which is the debug path (Q25).

With one, a run is one section: it is entered with the saved carried state, its ``Finish`` writes
the save once and returns to the caller instead of handing over to the next section, and a game
over writes nothing.

BON-B5a: a waiting bonus is taken at that ``Finish``, before the write, so the save already holds
the advanced cursor (Q14); the run then ends at once, also at the last modelled section, and the
caller plays the bonus and saves a second time with :meth:`SaveSession.finish_bonus`.

An ``unlock_map`` session (the debug ``play --unlock-map``) reads the save and never changes
anything on disk: a ``Finish`` keeps the carried state in memory only.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, replace
from enum import Enum
from pathlib import Path

from ..save import SaveData, SaveError, load_save, reset_save, write_save
from .bonus import BonusState, take
from .progress import CarriedState
from .savestate import capture, restore, restore_after_game_over
from .state import GameState

__all__ = ["GAME_OVER_HOLD_TICKS", "SaveSession", "SectionResult"]

log = logging.getLogger(__name__)

#: [H] ticks the run goes on after a game over, so its jingle is heard.  The engine draws no
#: game-over banner and the original's length is not read.
GAME_OVER_HOLD_TICKS = 120


class SectionResult(Enum):
    """How a section run ended."""

    FINISHED = "finished"
    GAME_OVER = "game_over"
    LEFT_TO_MAP = "left_to_map"  # Esc confirmed in a level (MAP-10)
    QUIT = "quit"


class SaveSession:
    """The save of one ``play`` session; reused for every section entered from the map.

    ``data`` is the save as loaded (``None`` = no save, a new game).  ``result`` is the last
    run's :class:`SectionResult`; it stays :attr:`~SectionResult.QUIT` if the run stops before
    the section ends, also by an exception from the caller's frame sink.  ``error`` is the last
    failed write, ``None`` if it worked; ``data`` then holds what could not be written.
    """

    def __init__(
        self,
        path: str | Path,
        game_dir: str | Path,
        data: SaveData | None = None,
        *,
        unlock_map: bool = False,
    ) -> None:
        self.unlock_map = unlock_map  # the map opens fully, and nothing is written
        self.path = Path(path)
        self.game_dir = game_dir
        self.data = data
        self.result = SectionResult.QUIT
        self.error: str | None = None
        self.bonus: int | None = None  # the bonus level taken at the last Finish, not yet played
        self.last_section = False  # that Finish was at the last modelled section
        self._lost = False  # a game over since the last finish: enter with lives topped up
        self._saved = False
        self._over_ticks = 0

    @classmethod
    def load(
        cls, path: str | Path, game_dir: str | Path, *, unlock_map: bool = False
    ) -> tuple[SaveSession, str | None]:
        """A session over the file at ``path``, and the loader's one-line notice if any."""
        data, notice = load_save(path, game_dir, move_bad=not unlock_map)
        return cls(path, game_dir, data, unlock_map=unlock_map), notice

    def new_game(self) -> str | None:
        """The title's "New game": the ``--new-game`` reset, and its notice if any.

        Raises :class:`~lomax_modern.save.SaveError`; the session is then unchanged.
        """
        notice = reset_save(self.path, self.game_dir)
        self.data = SaveData()
        self._lost = False
        return notice

    def enter(self, state: GameState) -> None:
        """Start a section run: give the fresh ``state`` the saved carried state (Q6, Q18)."""
        self.result = SectionResult.QUIT
        self.error = None
        self.bonus = None
        self.last_section = False
        self._saved = False
        self._over_ticks = 0
        if self.data is None:
            log.debug("save read: nothing to restore, a new game")
            return
        log.debug(
            "save read: restore carried state%s", " after a game over" if self._lost else ""
        )
        if self._lost:
            restore_after_game_over(self.data, state)
        else:
            restore(self.data, state)

    def after_tick(self, state: GameState, section: int) -> bool:
        """Look at ``state`` after one tick of ``section``; ``True`` = end the run now.

        The ``Finish`` writes the save (once).  A ``Finish`` with a next section ends the run at
        once; at the last modelled one the caller's end rule applies (the End-of-demo dialog,
        Q26), unless a bonus was taken: then the run ends at once too (bonus first).  A game over ends it after :data:`GAME_OVER_HOLD_TICKS`.
        """
        if state.section_end:
            if not self._saved:
                self._saved = True
                self._finish(state, section)
            return state.has_next_section or self.bonus is not None
        if state.level_over:  # the cap stops at an Exit: the run is done, nothing is saved (Q17)
            self.result = SectionResult.FINISHED
        elif state.game_over:
            self.result = SectionResult.GAME_OVER
            self._lost = True
            self._over_ticks += 1
            return self._over_ticks > GAME_OVER_HOLD_TICKS
        return False

    def _finish(self, state: GameState, section: int) -> None:
        self.result = SectionResult.FINISHED
        self._lost = False
        self.last_section = not state.has_next_section
        self.bonus, rest = take(BonusState(state.bonus_flag, state.bonus_cursor))
        self.data = replace(capture(self.data, state, section), bonus_cursor=rest.cursor)
        self._write()

    def take_bonus(self) -> int | None:
        """The bonus level to play now (``None`` without one); it is handed out once."""
        sublevel, self.bonus = self.bonus, None
        return sublevel

    def finish_bonus(self, carried: CarriedState) -> None:
        """The second write (Q14): what came out of the bonus level.  The mark is kept."""
        assert self.data is not None  # the Finish that gave the bonus captured it
        self.error = None
        self.data = replace(self.data, **asdict(carried))
        self._write()

    def _write(self) -> None:
        if self.unlock_map:
            log.info("save refused: unlock-map run, nothing is written")
            return
        try:
            write_save(self.path, self.data, self.game_dir)
        except SaveError as exc:  # never end the game over a save: report and go on
            self.error = str(exc)
