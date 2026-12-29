"""FIX-U: the 60 Hz pacer must not burst after a stall (fake clock only)."""

import itertools

from lomax_modern.pacing import MAX_CATCH_UP_TICKS, TICK_SECONDS, FramePacer


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _run(clock: FakeClock, pacer: FramePacer, frames: int, work: float = 0.0) -> list[float]:
    """Run ``frames`` frames of ``work`` seconds each; return frame start times."""
    starts = []
    for _ in range(frames):
        starts.append(clock.now)
        clock.now += work
        pacer.wait()
    return starts


def test_steady_state_is_exactly_60_per_second() -> None:
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep)
    _run(clock, pacer, 1, work=0.004)  # the first frame defines the schedule
    t0 = clock.now
    _run(clock, pacer, 120, work=0.004)
    assert abs((clock.now - t0) - 2.0) < 1e-9


def test_500ms_stall_runs_at_most_the_cap_of_catch_up_ticks() -> None:
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep)
    _run(clock, pacer, 30, work=0.004)
    clock.now += 0.5  # window drag / level rebuild
    t_stall = clock.now
    # Count frames that complete without sleeping (a burst).
    burst = 0
    for _ in range(60):
        before = clock.now
        pacer.wait()
        if clock.now == before:
            burst += 1
    assert burst <= MAX_CATCH_UP_TICKS
    # And after that, exactly 60 frames per second again.
    t1 = clock.now
    _run(clock, pacer, 60, work=0.004)
    assert abs((clock.now - t1) - 1.0) < 1e-9
    assert clock.now - t_stall >= 60 * TICK_SECONDS - 1e-9


def test_slow_rebuild_does_not_burst_afterwards() -> None:
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep)
    _run(clock, pacer, 10, work=0.004)
    _run(clock, pacer, 1, work=1.2)  # the Exit swap frame: slow rebuild
    after = _run(clock, pacer, 60, work=0.004)
    gaps = [b - a for a, b in itertools.pairwise(after)]
    assert min(gaps) > TICK_SECONDS - 1e-9 or sum(g < TICK_SECONDS - 1e-9 for g in gaps) <= MAX_CATCH_UP_TICKS
    assert abs((after[-1] - after[0]) - 59 * TICK_SECONDS) < MAX_CATCH_UP_TICKS * TICK_SECONDS + 1e-9


def test_small_jitter_below_the_cap_is_still_caught_up() -> None:
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep)
    t0 = clock.now
    _run(clock, pacer, 1, work=0.0)
    clock.now += TICK_SECONDS  # one late frame
    _run(clock, pacer, 99, work=0.0)
    assert abs((clock.now - t0) - 100 * TICK_SECONDS) < 1e-9
