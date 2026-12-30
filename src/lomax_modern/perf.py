"""Frame timing for ``play --perf``, ``scripts/bench_play.py`` and the run log.

:class:`PerfClock` is lap based: :meth:`PerfClock.lap` books the time since the
previous lap to a phase, so the instrumented loop needs one call per phase.
The statistics and the line format are pure functions of the recorded numbers.
Nothing here sees game data: only phase names, timings and (for the profile)
Python function names.
"""

from __future__ import annotations

import cProfile
import io
import logging
import math
import pstats
import sys
import time
from array import array
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from .pacing import TICK_SECONDS

#: The three parts of ``Window.present``.
PRESENT_PHASES = ("convert", "upload", "flip")
#: Every phase that is part of the frame cost.  ``pace`` (the sleep) is not.
FRAME_PHASES = ("tick", "draw", *PRESENT_PHASES, "audio", "other")
PACE = "pace"

#: The run log's perf line (docs/roadmap/61-logging-plan.md §2.4): one per this much play.
SUMMARY_SECONDS = 10.0
#: A frame costing more than this many budgets (one 60 Hz tick each) is warned about.
SLOW_FACTOR = 3
#: At most one slow-frame warning in this many seconds.
WARNING_SECONDS = 1.0

log = logging.getLogger(__name__)

Phases = Mapping[str, float]  # phase -> seconds, for one frame


def frame_cost(frame: Phases) -> float:
    """One frame's cost in seconds: every phase except the pacing sleep."""
    return sum(frame.get(name, 0.0) for name in FRAME_PHASES)


def percentile(values: Sequence[float], percent: float) -> float:
    """Nearest-rank percentile (``percent`` in 0..100); 0.0 for no values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = math.ceil(percent * len(ordered) / 100)
    return ordered[min(len(ordered), max(1, rank)) - 1]


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def format_line(frames: Sequence[Phases], elapsed: float) -> str:
    """The ``perf:`` line for ``frames`` presented over ``elapsed`` seconds."""

    def ms(name: str) -> float:
        return 1000.0 * mean([f.get(name, 0.0) for f in frames])

    costs = [1000.0 * frame_cost(f) for f in frames]
    fps = len(frames) / elapsed if elapsed > 0 else 0.0
    ticks_part = ""
    if any("ticks" in f for f in frames):
        total = sum(f.get("ticks", 0.0) for f in frames)
        tps = total / elapsed if elapsed > 0 else 0.0
        ticks_part = f" ticks {total:g} tps {tps:.1f}"
    parts = " ".join(f"{name} {ms(name):.2f}" for name in PRESENT_PHASES)
    present = sum(ms(name) for name in PRESENT_PHASES)
    return (
        f"perf: fps {fps:.1f} frames {len(frames)}{ticks_part} | ms/frame "
        f"tick {ms('tick'):.2f} draw {ms('draw'):.2f} "
        f"present {present:.2f} ({parts} scale sdl) "
        f"audio {ms('audio'):.2f} other {ms('other'):.2f} "
        f"frame {mean(costs):.2f} pace {ms(PACE):.2f} | "
        f"p99 {percentile(costs, 99):.2f} max {max(costs, default=0.0):.2f}"
    )


def summarise(frames: Sequence[Phases], warmup: int = 120) -> dict:
    """Per-phase mean/p50/p99/max in ms plus the warm-up penalty, for a whole run."""

    def stats(values: list[float]) -> dict:
        return {
            "mean": mean(values),
            "p50": percentile(values, 50),
            "p99": percentile(values, 99),
            "max": max(values, default=0.0),
        }

    costs = [1000.0 * frame_cost(f) for f in frames]
    phases = {
        name: stats([1000.0 * f.get(name, 0.0) for f in frames])
        for name in FRAME_PHASES
    }
    phases["frame"] = stats(costs)
    first, rest = costs[:warmup], costs[warmup:]
    average = mean(costs)
    return {
        "frames": len(frames),
        "phases_ms": phases,
        "fps_equivalent": 1000.0 / average if average > 0 else 0.0,
        "warmup": {
            "frames": len(first),
            "mean_ms": mean(first),
            "rest_mean_ms": mean(rest) if rest else None,
            "penalty_ms": mean(first) - mean(rest) if rest else None,
        },
    }


class RateLimiter:
    """:meth:`allow` is true at most once per ``interval`` seconds."""

    def __init__(self, interval: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.interval = interval
        self.clock = clock
        self._last: float | None = None

    def allow(self) -> bool:
        now = self.clock()
        if self._last is not None and now - self._last < self.interval:
            return False
        self._last = now
        return True


class _Tally:
    """The frames of one summary line."""

    def __init__(self) -> None:
        self.costs = array("d")  # seconds; compact, a long run holds every frame
        self.phases = dict.fromkeys(FRAME_PHASES, 0.0)
        self.dropped = 0
        self.slow = 0

    def add(self, frame: Phases, cost: float, budget: float) -> None:
        self.costs.append(cost)
        for name in FRAME_PHASES:
            self.phases[name] += frame.get(name, 0.0)
        self.dropped += int(frame.get("dropped", 0))
        self.slow += cost > budget

    def emit(self, label: str) -> None:
        if not self.costs:
            return
        costs = sorted(self.costs)
        worst = max(self.phases, key=self.phases.__getitem__)
        log.info(
            "perf %s: frames=%d mean=%.2f p50=%.2f p95=%.2f p99=%.2f max=%.2f ms "
            "dropped=%d slow=%d worst=%s %.2f ms",
            label,
            len(costs),
            1000.0 * mean(costs),
            1000.0 * percentile(costs, 50),
            1000.0 * percentile(costs, 95),
            1000.0 * percentile(costs, 99),
            1000.0 * costs[-1],
            self.dropped,
            self.slow,
            worst,
            1000.0 * self.phases[worst] / len(costs),
        )


class PerfLog:
    """The run log's frame timings: a line per ``interval``, one for the run, slow frames.

    ``slow`` counts the frames over ``budget``; a frame over :data:`SLOW_FACTOR` budgets
    is also a ``WARNING``, rate limited.  The interval is measured in the frames' own time
    (every lap, the pacing sleep included), so a map screen or a question is not part of it.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        interval: float | None = None,
        budget: float = TICK_SECONDS,
    ) -> None:
        self.interval = SUMMARY_SECONDS if interval is None else interval
        self.budget = budget
        self._limiter = RateLimiter(WARNING_SECONDS, clock)
        self._run = _Tally()
        self._window = _Tally()
        self._elapsed = 0.0

    def add(self, frame: Phases) -> None:
        cost = frame_cost(frame)
        self._run.add(frame, cost, self.budget)
        self._window.add(frame, cost, self.budget)
        if cost > SLOW_FACTOR * self.budget and self._limiter.allow():
            worst = max(FRAME_PHASES, key=lambda name: frame.get(name, 0.0))
            log.warning(
                "slow frame: %.1f ms (budget %.1f ms), mostly %s %.1f ms",
                1000.0 * cost,
                1000.0 * self.budget,
                worst,
                1000.0 * frame.get(worst, 0.0),
            )
        self._elapsed += cost + frame.get(PACE, 0.0)
        # half a microsecond: a sum of float laps may stop just short of the interval
        if self._elapsed >= self.interval - 5e-7:
            self._window.emit(f"last {self._elapsed:.0f}s")
            self._window = _Tally()
            self._elapsed = 0.0

    def finish(self) -> None:
        """The line at exit: the whole run."""
        self._run.emit("run")


class PerfClock:
    """Accumulates one frame's phases and emits one line per ``interval`` seconds.

    ``keep=True`` also stores every frame in :attr:`frames` (the bench script).
    ``emit=None`` prints nothing.  ``stats`` gets every frame for the run log.
    """

    def __init__(
        self,
        emit: Callable[[str], None] | None = None,
        *,
        clock: Callable[[], float] = time.perf_counter,
        interval: float = 1.0,
        keep: bool = False,
        stats: PerfLog | None = None,
    ) -> None:
        self.stats = stats
        self.emit = emit
        self.clock = clock
        self.interval = interval
        self.keep = keep
        self.frames: list[dict[str, float]] = []
        self._current: dict[str, float] = {}
        self._window: list[dict[str, float]] = []
        self._last = self._since = clock()
        self._loading = False  # the pending frame follows a load: it dropped nothing

    def start(self) -> None:
        """Forget everything up to now (loading is not part of the first frame)."""
        self._current = {}
        self._window = []
        self._last = self._since = self.clock()
        self._loading = True

    def loaded(self) -> None:
        """A level was built between two frames: that time is no phase's."""
        self._last = self.clock()
        self._loading = True

    def lap(self, phase: str) -> None:
        now = self.clock()
        self._current[phase] = self._current.get(phase, 0.0) + now - self._last
        self._last = now

    def ticks(self, n: int) -> None:
        """Book ``n`` simulation ticks (the drawn one plus undrawn extras) to this frame."""
        self._current["ticks"] = n

    def dropped(self, n: int) -> None:
        """Book ``n`` 60 Hz slots that got no picture to this frame (none while loading)."""
        if not self._loading:
            self._current["dropped"] = n

    def end_frame(self) -> None:
        frame, self._current = self._current, {}
        self._loading = False
        if self.stats is not None:
            self.stats.add(frame)
        if self.emit is not None:
            self._window.append(frame)
        if self.keep:
            self.frames.append(frame)
        if self._last - self._since >= self.interval:
            self.flush()

    def flush(self) -> None:
        """Emit the pending frames, if any, and begin a new window."""
        if self._window and self.emit is not None:
            self.emit(format_line(self._window, self._last - self._since))
        self._window = []
        self._since = self._last


class ProfileCapture:
    """cProfile for the first ``seconds`` of wall time after the first frame.

    :meth:`poll` is called after each presented frame: the first call starts the
    profiler, the first call ``seconds`` later writes ``path`` (pstats) and
    ``path + ".txt"`` (top 40 by own time).  :meth:`finish` writes a shorter run.
    Directories are stripped from the file names.
    """

    def __init__(
        self,
        path: Path,
        seconds: float,
        *,
        clock: Callable[[], float] = time.perf_counter,
        warn: Callable[[str], None] = lambda line: print(line, file=sys.stderr),
    ) -> None:
        self.path = Path(path)
        self.seconds = seconds
        self.clock = clock
        self.warn = warn
        self._profile: cProfile.Profile | None = None
        self._started = 0.0
        self._done = False

    def poll(self) -> None:
        if self._done:
            return
        if self._profile is None:
            profile = cProfile.Profile()
            try:
                profile.enable()
            except ValueError as exc:  # another profiling tool is active
                self._done = True
                self.warn(f"perf: profile disabled ({exc})")
                return
            self._profile = profile
            self._started = self.clock()
        elif self.clock() - self._started >= self.seconds:
            self.finish()

    def finish(self) -> None:
        if self._done or self._profile is None:
            return
        self._done = True
        self._profile.disable()
        text = io.StringIO()
        stats = pstats.Stats(self._profile, stream=text).strip_dirs()
        try:
            stats.dump_stats(self.path)
            stats.sort_stats("tottime").print_stats(40)
            Path(f"{self.path}.txt").write_text(text.getvalue(), encoding="utf-8")
        except OSError as exc:
            self.warn(f"perf: cannot write the profile ({exc})")
            return
        self.warn(f"perf: profile written to {self.path} and {self.path}.txt")
