"""Fixed 60 Hz frame pacing for the windowed commands.

The old pacer slept until ``started + frames / 60``, an absolute schedule.  Any
long frame (the level rebuild at an Exit swap, a window drag, a debugger
pause) left that schedule far in the past, so every following frame skipped
its sleep and the game ran flat out until it had "caught up" -- the sped-up
play after a level transition.  This pacer keeps the schedule but re-bases it
on the current time whenever it is more than ``MAX_CATCH_UP_TICKS`` behind, so
a stall costs a couple of quick frames at most and play resumes at 60 Hz.
"""

from __future__ import annotations

import time
from collections.abc import Callable

TICK_SECONDS = 1.0 / 60.0
MAX_CATCH_UP_TICKS = 2  # lag beyond this many ticks is dropped, not replayed
#: Extra ticks run without a draw after a slow frame (``play --sprite-scale 2/4`` only).  [H] our
#: choice; the original's cap is 5 ticks per rendered frame = 4 extra (read in the exe, 0x404C1F).
MAX_EXTRA_TICKS = 2


class FramePacer:
    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        tick: float = TICK_SECONDS,
        max_catch_up: int = MAX_CATCH_UP_TICKS,
        extra_ticks: int = 0,
    ) -> None:
        self._clock = clock
        self._sleep = sleep
        self._tick = tick
        self._max_lag = (max_catch_up + extra_ticks) * tick
        self._next: float | None = None
        self._dropped = 0  # ticks that got no picture, since the last take_dropped()

    def take_dropped(self) -> int:
        """The 60 Hz slots without a picture since the last call (re-based or undrawn)."""
        count, self._dropped = self._dropped, 0
        return count

    def wait(self) -> None:
        """Call once per presented frame: sleep to the next 60 Hz slot."""
        now = self._clock()
        if self._next is None:
            self._next = now  # the first frame defines the schedule
        self._next += self._tick
        lag = now - self._next
        if lag > self._max_lag:
            self._dropped += int(lag / self._tick)
            self._next = now  # stalled: resume at 60 Hz from now
            return
        if lag < 0:
            self._sleep(-lag)

    def take_extra_ticks(self, limit: int) -> int:
        """Call after :meth:`wait`: how many whole ticks behind we are, at most ``limit``.

        Each one is consumed from the schedule, so the caller runs that many ticks without a draw.
        """
        count = 0
        if self._next is None:
            return count
        while count < limit and self._clock() - self._next >= self._tick:
            self._next += self._tick
            count += 1
        self._dropped += count
        return count
