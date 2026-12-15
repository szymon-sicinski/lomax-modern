"""Frame-rate plumbing for ``play --fps`` (docs/roadmap/54-high-refresh-120fps.md).

The simulation always ticks at 60 Hz; ``--fps 120`` only presents the finished frame
``N = 2`` times per tick.  :func:`frames_per_tick` maps a display refresh rate to N,
and :class:`FramePacer` owns the absolute deadlines and the "this machine cannot keep
up" guard.  Deadlines come from the *tick* count, so extra presents never slow the
simulation.  Pure Python: no SDL, no game data.
"""

from __future__ import annotations

TICK_RATE = 60
TICK_SECONDS = 1.0 / TICK_RATE
FPS_CHOICES = ("60", "120", "auto")
#: N = 2 is the only rate that fits the renderer (roadmap/54 section 4.2).
MAX_FRAMES_PER_TICK = 2
#: The guard trips when a tick's CPU cost, averaged over a second, exceeds this part
#: of the tick budget.
GUARD_LIMIT = 0.9
GUARD_WINDOW_SECONDS = 1.0
FRAME_RATE_LOWERED = "play: frame rate lowered to 60 (this machine cannot keep up)"


def frames_per_tick(refresh_hz: int) -> int:
    """N for ``auto``: ``clamp(floor(refresh / 60), 1, 2)``; 0 (unknown) gives 1."""
    return max(1, min(MAX_FRAMES_PER_TICK, int(refresh_hz) // TICK_RATE))


class FramePacer:
    """Absolute sub-frame deadlines plus the rolling cost guard.

    ``deadline(k)`` is when sub-frame ``k`` (1..N) of the current tick is over:
    ``started + (ticks + k/N) * tick``.  With N = 1 that is today's
    ``started + frames * tick``.  Call :meth:`end_tick` once per tick with the CPU
    seconds the tick cost (everything but the sleeps).
    """

    def __init__(self, n: int) -> None:
        if n not in (1, MAX_FRAMES_PER_TICK):
            raise ValueError(
                f"frames per tick must be 1 or {MAX_FRAMES_PER_TICK}, not {n}"
            )
        self.n = n
        self.started = 0.0
        self.ticks = 0
        self._window_start = 0.0
        self._window_cost = 0.0
        self._window_ticks = 0

    def start(self, now: float) -> None:
        self.started = now
        self._window_start = now

    def deadline(self, k: int) -> float:
        return self.started + (self.ticks + k / self.n) * TICK_SECONDS

    def end_tick(self, cost: float, now: float) -> bool:
        """Book one finished tick; True when the guard has just lowered N to 1."""
        self.ticks += 1
        if self.n == 1:
            return False
        self._window_cost += cost
        self._window_ticks += 1
        if now - self._window_start < GUARD_WINDOW_SECONDS:
            return False
        mean = self._window_cost / self._window_ticks
        self._window_start = now
        self._window_cost = 0.0
        self._window_ticks = 0
        if mean > GUARD_LIMIT * TICK_SECONDS:
            self.n = 1
            return True
        return False
