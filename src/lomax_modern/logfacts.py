"""What a play run says about itself in the run log (docs/roadmap/61-logging-plan.md §2.4, §2.5).

Nothing here writes a line per frame: :class:`LevelTrace` logs changes only, and the counters
behind the DEBUG lines do their work only when DEBUG is on.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Sequence

__all__ = ["InputCounter", "LevelTrace"]

log = logging.getLogger(__name__)

#: ``Entities`` lists (and ``GameState.freed``) whose members exist only while they are in play.
#: Every other object counts while its ``spawned`` flag is set.
_TRANSIENT = frozenset({"coins", "lids", "pot_items", "rising_bubbles", "freed"})

#: Engine ticks per second: the interval of the DEBUG input summary.
_SECOND = 60


class InputCounter:
    """DEBUG: input events per second of level play -- how many, never which keys."""

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self._polls = self._down = self._up = self._pad = 0

    def poll(self, key_events: Sequence[tuple], pad_events: int) -> None:
        """One poll: ``Window.last_key_events`` and the number of its ``pad_events``."""
        for event_type, _sym, _scancode, repeat in key_events:
            if repeat:
                continue
            if event_type == 0x300:  # SDL_KEYDOWN
                self._down += 1
            else:
                self._up += 1
        self._pad += pad_events
        self._polls += 1
        if self._polls >= _SECOND:
            self.flush()

    def flush(self) -> None:
        if self._polls:
            log.debug(
                "input: ticks=%d key_down=%d key_up=%d pad_events=%d",
                self._polls,
                self._down,
                self._up,
                self._pad,
            )
        self._reset()


class LevelTrace:
    """The transitions of one :func:`~lomax_modern.engine.run.run_slice` call."""

    def __init__(self) -> None:
        self._detail = log.isEnabledFor(logging.DEBUG)
        self._open = False

    def start(
        self,
        state: object,
        reason: str,
        world: str,
        playfield: int,
        section: int | None = None,
        sublevel: int | None = None,
    ) -> None:
        self.leave()
        self._where = f"world={world} playfield={playfield}"
        if section is not None:
            self._where += f" section={section} sublevel={sublevel}"
        log.info("level start: reason=%s %s", reason, self._where)
        self._open = True
        self._rebuilds = len(state.rebuilds)
        self._over = self._finished = self._complete = False
        self._live: dict[int, object] = {}
        self._spawned = self._despawned = 0

    def tick(self, state: object) -> None:
        """Log what changed in this tick (usually nothing)."""
        if len(state.rebuilds) != self._rebuilds:
            self._rebuilds = len(state.rebuilds)
            log.info("level rebuild: reason=death lives=%d %s", state.lives, self._where)
        if state.game_over and not self._over:
            self._over = True
            log.info("game over: tick=%d %s", state.tick_count, self._where)
        if state.section_end and not self._finished:
            self._finished = True
            log.info("section finished: tick=%d %s", state.tick_count, self._where)
        if state.complete and not self._complete:
            self._complete = True
            log.info("level complete: tick=%d %s", state.tick_count, self._where)
        if self._detail:
            self._sample(state)

    def _sample(self, state: object) -> None:
        live: dict[int, object] = {id(item): item for item in state.freed}
        planes = (state.entities, *(plane.entities for plane in state.dormant.values()))
        for entities in planes:
            for item_field in dataclasses.fields(entities):
                items = getattr(entities, item_field.name)
                if not isinstance(items, list):
                    continue
                transient = item_field.name in _TRANSIENT
                for item in items:
                    if transient or getattr(item, "spawned", False):
                        live[id(item)] = item
        # the dict keeps the objects alive, so an id is not reused while it is compared
        self._spawned += len(live.keys() - self._live.keys())
        self._despawned += len(self._live.keys() - live.keys())
        self._live = live

    def leave(self) -> None:
        """The level is over or left: its DEBUG entity counts."""
        if self._open and self._detail:
            log.debug(
                "entities: spawned=%d despawned=%d live=%d %s",
                self._spawned,
                self._despawned,
                len(self._live),
                self._where,
            )
        self._open = False
