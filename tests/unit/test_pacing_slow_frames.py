"""UPS-6: when a frame takes longer than 1/60 s the GAME slows down; no draw is dropped.

This is the behaviour at ``--sprite-scale none`` (and ``--authentic``); at 2/4 ``play`` runs
catch-up ticks without a draw instead (UPS-6b, ``test_catch_up_ticks.py``).

``play`` runs one tick, then one draw, then ``FramePacer.wait()``, in that order and once
per tick (``run_slice``'s loop).  So the tick rate is the frame rate while frames are slow:
slow motion, not skipped pictures.  Fake clock and a synthetic level only (no game data, no
real sleep); the claim is pinned here so a change to the loop that drops draws or runs
catch-up ticks has to update this test and the sentence in ``docs/usage.md``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import run_slice
from lomax_modern.pacing import FramePacer
from tests.unit.test_pacing import FakeClock
from tests.unit.test_view_w_golden import _world_file

TICKS = 300


def _play(tmp_path: Path, cost: float) -> tuple[list[int], float]:
    """Drive ``run_slice`` like ``play`` does; every frame costs ``cost`` fake seconds.

    Returns the tick index of each presented frame and the fake seconds the run took.
    """
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep)
    drawn: list[int] = []
    t0 = clock.now

    def on_frame(tick: int, _frame) -> None:
        drawn.append(tick)
        clock.now += cost  # the tick and draw work of this frame
        pacer.wait()

    run_slice(
        tmp_path,
        world_path=_world_file(tmp_path),
        max_ticks=TICKS,
        on_frame=on_frame,
        stop_on_end=False,
    )
    return drawn, clock.now - t0


@pytest.mark.parametrize("cost", [0.004, 0.010, 0.025, 0.030, 0.040])
def test_ticks_per_second_follow_the_frame_cost(tmp_path: Path, cost: float) -> None:
    drawn, seconds = _play(tmp_path, cost)
    assert drawn == list(range(TICKS)), "every tick is drawn: no draw is dropped"
    rate = TICKS / seconds
    expected = min(60.0, 1.0 / cost)
    assert rate == pytest.approx(expected, rel=0.03)


def test_a_30_ms_frame_runs_the_game_at_half_speed(tmp_path: Path) -> None:
    """The plain-words answer: at 33 fps the game plays at 55 % of its speed."""
    _drawn, seconds = _play(tmp_path, 0.030)
    assert TICKS / seconds / 60.0 == pytest.approx(0.555, abs=0.02)
