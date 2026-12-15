"""Frame timing for ``play --perf`` and ``scripts/bench_play.py``.

:class:`PerfClock` is lap based: :meth:`PerfClock.lap` books the time since the
previous lap to a phase, so the instrumented loop needs one call per phase.
The statistics and the line format are pure functions of the recorded numbers.
Nothing here sees game data: only phase names, timings and (for the profile)
Python function names.
"""

from __future__ import annotations

import cProfile
import io
import math
import pstats
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

#: The three parts of ``Window.present``.
PRESENT_PHASES = ("convert", "upload", "flip")
#: Every phase that is part of the frame cost.  ``pace`` (the sleep) is not.
FRAME_PHASES = ("tick", "draw", *PRESENT_PHASES, "audio", "other")
PACE = "pace"
#: Not a time: how many times the frame was presented (absent = once).  ``--fps 120``.
PRESENTS = "presents"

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
    # FPS-1: ``fps`` counts presents; a frame here is one tick, which may present twice.
    presents = sum(f.get(PRESENTS, 1) for f in frames)
    fps = presents / elapsed if elapsed > 0 else 0.0
    per_tick = (
        f" frames/tick {presents / len(frames):.1f}" if presents != len(frames) else ""
    )
    parts = " ".join(f"{name} {ms(name):.2f}" for name in PRESENT_PHASES)
    present = sum(ms(name) for name in PRESENT_PHASES)
    return (
        f"perf: fps {fps:.1f} frames {len(frames)} | ms/frame "
        f"tick {ms('tick'):.2f} draw {ms('draw'):.2f} "
        f"present {present:.2f} ({parts} scale sdl) "
        f"audio {ms('audio'):.2f} other {ms('other'):.2f} "
        f"frame {mean(costs):.2f} pace {ms(PACE):.2f} | "
        f"p99 {percentile(costs, 99):.2f} max {max(costs, default=0.0):.2f}{per_tick}"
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


class PerfClock:
    """Accumulates one frame's phases and emits one line per ``interval`` seconds.

    ``keep=True`` also stores every frame in :attr:`frames` (the bench script).
    ``emit=None`` prints nothing.
    """

    def __init__(
        self,
        emit: Callable[[str], None] | None = None,
        *,
        clock: Callable[[], float] = time.perf_counter,
        interval: float = 1.0,
        keep: bool = False,
    ) -> None:
        self.emit = emit
        self.clock = clock
        self.interval = interval
        self.keep = keep
        self.frames: list[dict[str, float]] = []
        self._current: dict[str, float] = {}
        self._window: list[dict[str, float]] = []
        self._last = self._since = clock()

    def start(self) -> None:
        """Forget everything up to now (loading is not part of the first frame)."""
        self._current = {}
        self._window = []
        self._last = self._since = self.clock()

    def lap(self, phase: str) -> None:
        now = self.clock()
        self._current[phase] = self._current.get(phase, 0.0) + now - self._last
        self._last = now

    def note_presents(self, count: int) -> None:
        """Book how many presents the current frame (one tick) made."""
        self._current[PRESENTS] = count

    def end_frame(self) -> None:
        frame, self._current = self._current, {}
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
