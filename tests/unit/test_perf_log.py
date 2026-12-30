"""The run log's frame timings (roadmap 61 §2.4, §2.7; card L4).  Synthetic data only."""

from __future__ import annotations

import collections
import functools
import gc
import itertools
import logging
import os
import sys
import time
from pathlib import Path
from typing import ClassVar

import pytest

from lomax_modern import cli, perf
from lomax_modern.engine import run as run_mod
from lomax_modern.pacing import TICK_SECONDS, FramePacer
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_level_change_prepare import _run_exit, _run_section


def _lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "lomax_modern.perf"]


def _drive(clock: perf.PerfClock, now: list[float], draw: float, pace: float) -> None:
    now[0] += 0.001
    clock.lap("tick")
    now[0] += draw
    clock.lap("draw")
    now[0] += pace
    clock.lap("pace")
    clock.end_frame()


def test_rate_limiter_allows_once_per_interval() -> None:
    now = [100.0]
    limiter = perf.RateLimiter(1.0, clock=lambda: now[0])
    seen = []
    for at in (100.0, 100.5, 100.999, 101.0, 101.5, 105.0, 105.0):
        now[0] = at
        seen.append(limiter.allow())
    assert seen == [True, False, False, True, False, True, False]


def test_summary_line_every_interval_and_one_for_the_whole_run(caplog) -> None:
    caplog.set_level(logging.INFO, "lomax_modern")
    now = [0.0]
    stats = perf.PerfLog(clock=lambda: now[0], interval=1.0)
    clock = perf.PerfClock(clock=lambda: now[0], stats=stats)
    # 9 frames of 0.1 s (4 ms of work): 0.9 s, no line yet
    for _ in range(9):
        _drive(clock, now, 0.003, 0.096)
    assert _lines(caplog) == []
    clock.dropped(3)
    _drive(clock, now, 0.029, 0.070)  # the 10th completes 1 s; 30 ms is slow, not 3x
    assert _lines(caplog) == [
        ("perf last 1s: frames=10 mean=6.60 p50=4.00 p95=30.00 p99=30.00 max=30.00 ms "
         "dropped=3 slow=1 worst=draw 5.60 ms")
    ]
    _drive(clock, now, 0.001, 0.0)
    stats.finish()
    assert _lines(caplog)[1:] == [
        ("perf run: frames=11 mean=6.18 p50=4.00 p95=30.00 p99=30.00 max=30.00 ms "
         "dropped=3 slow=1 worst=draw 5.18 ms")
    ]


def test_loading_between_levels_is_not_a_frame(caplog) -> None:
    caplog.set_level(logging.INFO, "lomax_modern")
    now = [0.0]
    stats = perf.PerfLog(clock=lambda: now[0])
    clock = perf.PerfClock(clock=lambda: now[0], stats=stats)
    _drive(clock, now, 0.003, 0.0)
    now[0] += 60.0  # map screen and level load
    clock.start()
    _drive(clock, now, 0.003, 0.0)
    stats.finish()
    (line,) = _lines(caplog)
    assert line.startswith("perf run: frames=2 mean=4.00 ") and "max=4.00 " in line


@pytest.mark.parametrize("kind", ["exit", "section"])
def test_a_level_swap_inside_the_loop_is_no_slow_or_dropped_frame(
    kind: str, tmp_path: Path, monkeypatch, caplog
) -> None:
    """The next level is built between two frames of ``run_slice``: loading, not a frame."""
    caplog.set_level(logging.INFO, "lomax_modern")
    now = [0.0]

    def pass_time(seconds: float) -> None:
        now[0] += seconds

    stats = perf.PerfLog(clock=lambda: now[0], interval=1e9)
    clock = perf.PerfClock(clock=lambda: now[0], stats=stats)
    pacer = FramePacer(clock=lambda: now[0], sleep=pass_time)
    builds: list[str] = []

    def slowed(real):
        def build(*args, **kwargs):
            builds.append(real.__name__)
            pass_time(5.0)
            return real(*args, **kwargs)

        return build

    for name in ("build_next_state", "build_next_section_state"):
        monkeypatch.setattr(run_mod, name, slowed(getattr(run_mod, name)))

    def frame() -> None:  # what ``play`` does with each presented frame
        pacer.wait()
        clock.lap("pace")
        clock.dropped(pacer.take_dropped())
        clock.end_frame()

    run = _run_exit if kind == "exit" else _run_section
    run(tmp_path / "a", monkeypatch, 1, False, sink=frame, perf=clock)
    stats.finish()
    assert len(builds) == 1
    (line,) = _lines(caplog)  # no slow-frame warning
    assert " max=0.00 ms dropped=0 slow=0 " in line


def test_no_frames_no_summary(caplog) -> None:
    caplog.set_level(logging.INFO, "lomax_modern")
    perf.PerfLog().finish()
    assert _lines(caplog) == []


def test_slow_frame_warns_over_three_budgets_once_a_second(caplog) -> None:
    caplog.set_level(logging.INFO, "lomax_modern")
    now = [10.0]
    stats = perf.PerfLog(clock=lambda: now[0])
    stats.add({"draw": 3 * TICK_SECONDS})  # exactly 3x is not over
    stats.add({"draw": 0.001, "pace": 1.0})  # the sleep is not cost
    assert _lines(caplog) == []
    stats.add({"tick": 0.010, "draw": 0.050})
    now[0] += 0.9
    stats.add({"draw": 0.200})  # held back
    now[0] += 0.1
    stats.add({"upload": 0.070})
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert [r.getMessage() for r in warnings] == [
        "slow frame: 60.0 ms (budget 16.7 ms), mostly draw 50.0 ms",
        "slow frame: 70.0 ms (budget 16.7 ms), mostly upload 70.0 ms",
    ]


def test_pacer_counts_the_ticks_without_a_picture() -> None:
    now = [0.0]
    pacer = FramePacer(clock=lambda: now[0], sleep=lambda _s: None, extra_ticks=2)
    pacer.wait()
    assert pacer.take_dropped() == 0
    now[0] += 4.5 * TICK_SECONDS  # late, within the lag the pacer catches up
    pacer.wait()
    assert pacer.take_extra_ticks(2) == 2
    assert pacer.take_dropped() == 2
    now[0] += 1.0  # a stall: the schedule is re-based
    pacer.wait()
    assert pacer.take_dropped() >= 59
    assert pacer.take_dropped() == 0


# -- play ---------------------------------------------------------------------


class _TimedWindow(_FakeWindow):
    """Stamps each presented frame; ``stall`` seconds are spent in the third one.

    ``work`` adds that much fixed computation to every frame (the benchmark).
    ``presented_hook`` is told of each presented frame (the count guard).
    """

    stamps: ClassVar[list[float]] = []
    stall = 0.0
    work = 0
    presented_hook = None

    def present(self, frame) -> None:
        if self.presented_hook is not None:
            self.presented_hook()
        self.stamps.append(time.perf_counter())
        for _ in itertools.repeat(None, self.work):  # allocates nothing: steady timing
            pass
        if len(self.stamps) == 3 and self.stall:
            until = time.perf_counter() + self.stall
            while time.perf_counter() < until:
                pass
        super().present(frame)
        del self.presented[:]  # keep the memory flat


@pytest.fixture
def play(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Run the real ``play`` frame loop headless and unpaced; return its frame stamps."""
    root = build_install(tmp_path / "game")
    monkeypatch.setattr(cli, "Window", _TimedWindow)
    monkeypatch.setattr(cli, "_pacer_for", lambda _k: FramePacer(sleep=lambda _s: None))
    runs: list[Path] = []

    def run(seconds: int, *extra: str) -> tuple[list[float], str]:
        folder = tmp_path / f"logs{len(runs)}"
        runs.append(folder)
        monkeypatch.setenv("LOMAX_LOG_DIR", str(folder))
        monkeypatch.setattr(_TimedWindow, "stamps", [])
        assert cli.main(["play", str(root), "--seconds", str(seconds), *extra]) == 0
        written = list(folder.glob("lomax-*.log"))
        return _TimedWindow.stamps, written[0].read_text("utf-8") if written else ""

    return run


def test_play_logs_perf_lines_and_the_slow_frame(play, monkeypatch, capsys) -> None:
    monkeypatch.setattr(perf, "SUMMARY_SECONDS", 0.05)
    monkeypatch.setattr(_TimedWindow, "stall", 0.08)
    stamps, text = play(2)
    assert " WARNING lomax_modern.perf: slow frame: " in text
    assert " INFO lomax_modern.perf: perf last 0s: frames=" in text
    (total,) = [line for line in text.splitlines() if "perf run: " in line]
    assert f"perf run: frames={len(stamps)} " in total and " slow=" in total
    assert "<" not in total  # nothing for the redaction to mistake
    assert "perf: fps" not in capsys.readouterr().err  # that is --perf only


def test_play_without_a_log_times_nothing(play, monkeypatch) -> None:
    monkeypatch.setattr(cli, "PerfClock", lambda *a, **k: pytest.fail("timed"))
    _stamps, text = play(1, "--no-log")
    assert text == ""


# -- what logging adds to a frame, counted -------------------------------------

#: Calls (Python and C) that the run log adds to one frame on the frame thread, and
#: executed Python lines (a loop that calls nothing shows up here).  These are the
#: measured values, the same on Python 3.10 to 3.14, with no slack: whoever adds work
#: to the logged frame raises them on purpose and runs the timing benchmark.
_ADDED_CALLS = 70
_ADDED_LINES = 101
_WARMUP = 30
_RECORD_CALLS = frozenset({"makeRecord"})
_FORMAT_CALLS = frozenset({"getMessage", "format", "format_map", "formatException"})
_IO_CALLS = frozenset({"open", "print", "write", "writelines", "flush", "fsync", "fdatasync"})


class _FrameCounter:
    """Counts what this thread does between one presented frame and the next."""

    def __init__(self) -> None:
        self.frames: list[collections.Counter] = []
        self._now: collections.Counter = collections.Counter()

    def presented(self) -> None:
        self.frames.append(self._now)
        self._now = collections.Counter()

    def _call(self, name: str) -> None:
        self._now["calls"] += 1
        for kind, names in (("records", _RECORD_CALLS), ("formats", _FORMAT_CALLS)):
            if name in names:
                self._now[kind] += 1
        if name in _IO_CALLS:
            self._now["io"] += 1

    def _profile(self, frame, event: str, arg) -> None:
        if event == "call":
            self._call(frame.f_code.co_name)
        elif event == "c_call":
            self._call(arg.__name__)

    def _trace(self, frame, event: str, arg):
        if event == "line":
            self._now["lines"] += 1
        return self._trace

    def __enter__(self):
        self._before = sys.gettrace(), sys.getprofile()
        gc.collect()
        gc.disable()  # a collection may run finalisers inside any frame
        sys.settrace(self._trace)
        sys.setprofile(self._profile)
        return self

    def __exit__(self, *exc) -> None:
        trace, profile = self._before
        sys.setprofile(profile)
        sys.settrace(trace)
        gc.enable()


@pytest.fixture
def counted(play, monkeypatch):
    """Run ``play`` on step clocks (no result depends on the machine) and count it."""

    def run(interval: float, *extra: str) -> tuple[list[collections.Counter], str]:
        ticks = itertools.count()

        def clock() -> float:
            return next(ticks) * 0.001

        monkeypatch.setattr(
            cli, "PerfClock", functools.partial(perf.PerfClock, clock=clock, interval=1e9)
        )
        monkeypatch.setattr(
            cli, "PerfLog", functools.partial(perf.PerfLog, clock=clock, interval=interval)
        )
        monkeypatch.setattr(
            cli, "_pacer_for", lambda _k: FramePacer(clock=lambda: 0.0, sleep=lambda _s: None)
        )
        monkeypatch.setattr(cli, "_WINDOW_HUD_INTERVAL", 1e9)
        counter = _FrameCounter()
        monkeypatch.setattr(_TimedWindow, "presented_hook", counter.presented)
        with counter:
            # no sound: the synthetic install's missing WAVs warn, which is not per frame
            _stamps, text = play(3, "--no-sound", "--no-music", *extra)
        frames = counter.frames[_WARMUP:]
        assert len(frames) == 3 * 60 - _WARMUP
        return frames, text

    return run


def test_logging_adds_only_bounded_bookkeeping_to_a_frame(counted) -> None:
    """The default suite's guard for roadmap 61 §2.7: counts, not wall time.

    Between two summary lines a logged frame creates no record, formats nothing,
    does no I/O, and makes a fixed number of extra calls and lines over the same
    frame with ``--no-log``.  Work inside one C call (a longer ``sorted``) is not
    seen: the opt-in benchmark below is for that.
    """
    on, text = counted(1e9)
    off, _ = counted(1e9, "--no-log")
    assert "perf run: frames=180 " in text and "perf last " not in text
    for kind in ("records", "formats", "io"):
        assert sum(f[kind] for f in on) == 0, kind
    for kind, budget in (("calls", _ADDED_CALLS), ("lines", _ADDED_LINES)):
        added = [a[kind] - b[kind] for a, b in zip(on, off, strict=True)]
        print(f"{kind} added per frame: {min(added)}..{max(added)} (budget {budget})")
        assert min(added) > 0, f"{kind}: the logged side is not being counted"
        assert max(added) <= budget, f"{kind} added per frame: {max(added)} > {budget}"


def test_a_summary_frame_only_enqueues_one_record(counted) -> None:
    """The frame that completes an interval hands one record to the writer thread."""
    frames, text = counted(0.3)
    lines = text.count("perf last ")
    assert lines >= 3
    # the first line may be in the warm-up that the counts leave out
    assert lines - 1 <= sum(f["records"] for f in frames) <= lines
    assert max(f["records"] for f in frames) == 1
    assert sum(f["formats"] + f["io"] for f in frames) == 0


#: Ticks dropped from the start of every benchmark run: caches filling.
_BENCH_WARMUP = 30
_BENCH_ROUNDS = 5
_BENCH_MAX_ROUNDS = 20
#: Fixed loop iterations added to every benchmark frame, about 1.5 ms (see the docstring).
_BENCH_WORK = 200_000


@pytest.mark.skipif(
    not os.environ.get("LOMAX_BENCH") or "PYTEST_XDIST_WORKER" in os.environ,
    reason="timing benchmark, run by hand: LOMAX_BENCH=1, without -n (docs/development.md)",
)
def test_frame_cost_with_logging_on_is_within_2_percent(play, monkeypatch) -> None:
    """The acceptance measurement of roadmap 61 §2.7, opt-in: wall time on a shared
    runner varies by more than the 2 % looked for.

    What is measured: the real ``play`` loop on the synthetic level, headless, with the
    pacer's sleep switched off.  A frame's cost is the time from one ``present`` to the
    next, taken by the test's own window, so both sides are measured the same way.  "On"
    is the default run log (queue, writer thread, frame timing, summary lines); summaries
    are forced to one per 0.3 s of frame time (a few per run, still more often per frame
    than the real one in 600), so their cost is inside the number.  "Off" is ``--no-log``.
    SDL's upload and flip are not in it; logging does not touch them.

    Frame weight: the tiny synthetic level renders in under 1 ms, a real one in about
    2.5 ms (measured 2026-12-30 on the retail MEDIEVAL level, this loop, unpadded: on and
    off differed by less than the noise, p99 under 7 ms).  So each frame gets the same
    fixed computation on both sides to make up the difference.  It holds the GIL, so the
    writer thread still competes with it.  Resolution is about 2 %, some 50 us of added
    work per frame (that much, added on purpose, failed it); smaller costs can pass.

    Noise: a shared machine adds time to a run, never removes it, by more than the 2 %
    looked for.  So each side is run several times, alternating which goes first (drift
    hits both alike), and each side is judged by its fastest run (mean and p99).  If the
    difference is still 2 % or more, more rounds are run, up to a limit: noise goes away
    with more samples, a real cost stays.
    """
    monkeypatch.setattr(perf, "SUMMARY_SECONDS", 0.3)
    monkeypatch.setattr(_TimedWindow, "work", _BENCH_WORK)
    means: dict[bool, list[float]] = {False: [], True: []}
    p99s: list[float] = []

    def measure(logging_on: bool) -> None:
        stamps, text = play(8, *(() if logging_on else ("--no-log",)))
        assert ("perf last " in text) is logging_on  # each side is what it claims
        costs = [b - a for a, b in itertools.pairwise(stamps)][_BENCH_WARMUP:]
        assert len(costs) > 200
        means[logging_on].append(perf.mean(costs))
        if logging_on:
            p99s.append(perf.percentile(costs, 99))

    for round_number in range(_BENCH_MAX_ROUNDS):
        for side in (False, True) if round_number % 2 == 0 else (True, False):
            measure(side)
        difference = min(means[True]) / min(means[False]) - 1.0
        if round_number + 1 >= _BENCH_ROUNDS and difference < 0.02 and min(p99s) <= TICK_SECONDS:
            break
    report = (
        f"{len(p99s)} rounds: mean off {1000 * min(means[False]):.3f} ms, "
        f"on {1000 * min(means[True]):.3f} ms ({100 * difference:+.2f} %), "
        f"p99 on {1000 * min(p99s):.3f} ms"
    )
    print(report)
    added = 1000 * (min(means[True]) - min(means[False]))
    print(f"logging adds {added:+.3f} ms to a frame")
    assert difference < 0.02, report
    assert min(p99s) <= TICK_SECONDS, report
