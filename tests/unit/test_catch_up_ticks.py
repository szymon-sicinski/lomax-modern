"""UPS-6b: catch-up ticks without a draw (``play --sprite-scale 2/4`` only).

The REAL ``run_slice`` loop and the REAL ``FramePacer`` on a fake clock and a synthetic level;
a drawn frame costs ``cost`` fake seconds, an extra tick ``EXTRA_COST``.  No game data.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.cli import _catch_up_for, _pacer_for
from lomax_modern.engine import CatchUp, run_slice
from lomax_modern.engine.entities import Input
from lomax_modern.engine.state import GameState
from lomax_modern.pacing import MAX_EXTRA_TICKS, TICK_SECONDS, FramePacer
from lomax_modern.perf import PerfClock, format_line
from tests.unit.test_pacing import FakeClock
from tests.unit.test_view_w_golden import _world_file

TICKS = 600
EXTRA_COST = 0.002
RIGHT = Input(right=True)
_REAL_TICK = GameState.tick  # a run may patch GameState.tick twice in one test


class _Run:
    def __init__(self) -> None:
        self.log: list[str] = []  # "t" per tick, "d" per draw, in order
        self.inputs: list[Input] = []
        self.seconds = 0.0
        self.state: GameState | None = None
        self.sound_updates = 0
        self.script_calls = 0

    @property
    def ticks(self) -> int:
        return self.log.count("t")

    @property
    def draws(self) -> int:
        return self.log.count("d")

    def max_burst(self) -> int:
        """The most ticks in a row with no draw between them (the drawn tick excluded)."""
        best = run = 0
        for item in self.log:
            if item == "t":
                run += 1
            else:
                best = max(best, run - 1)  # the drawn tick is the last one of its batch
                run = 0
        return max(best, run)

    def undrawn_inputs(self) -> list[Input]:
        """The Input of every tick that was not directly followed by a draw."""
        out: list[Input] = []
        index = 0
        for pos, item in enumerate(self.log):
            if item != "t":
                continue
            if pos + 1 < len(self.log) and self.log[pos + 1] != "d":
                out.append(self.inputs[index])
            index += 1
        return out


class _Sound:
    def __init__(self, run: _Run) -> None:
        self.run = run

    def update(self, state) -> None:
        self.run.sound_updates += 1


def _play(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cost: float,
    *,
    catch_up: bool,
    ticks: int = TICKS,
    script=None,
    sound: bool = False,
) -> _Run:
    run = _Run()
    clock = FakeClock()
    pacer = FramePacer(
        clock=clock, sleep=clock.sleep, extra_ticks=MAX_EXTRA_TICKS if catch_up else 0
    )

    def spy(self, inp):
        run.log.append("t")
        run.inputs.append(inp)
        run.state = self
        _REAL_TICK(self, inp)

    monkeypatch.setattr(GameState, "tick", spy)

    def held_input() -> Input:
        clock.now += EXTRA_COST
        return RIGHT

    def on_frame(_tick: int, _frame) -> None:
        run.log.append("d")
        clock.now += cost
        pacer.wait()

    cu = (
        CatchUp(
            take=lambda: pacer.take_extra_ticks(MAX_EXTRA_TICKS), held_input=held_input
        )
        if catch_up
        else None
    )
    user_script = script or (lambda tick, state: RIGHT)

    def counted_script(tick, state):
        run.script_calls += 1
        return user_script(tick, state)

    t0 = clock.now
    run_slice(
        tmp_path,
        world_path=_world_file(tmp_path),
        max_ticks=ticks,
        on_frame=on_frame,
        stop_on_end=False,
        script=counted_script,
        catch_up=cu,
        sound=_Sound(run) if sound else None,
    )
    run.seconds = clock.now - t0
    return run


@pytest.mark.parametrize("cost", [0.004, 0.010])
def test_fast_frames_need_no_extra_tick(tmp_path, monkeypatch, cost) -> None:
    run = _play(tmp_path, monkeypatch, cost, catch_up=True)
    assert run.ticks / run.seconds == pytest.approx(60.0, rel=0.03)
    assert run.draws == run.ticks == TICKS
    assert run.max_burst() == 0


@pytest.mark.parametrize("cost", [0.025, 0.030, 0.040])
def test_slow_frames_keep_60_ticks_a_second(tmp_path, monkeypatch, cost) -> None:
    run = _play(tmp_path, monkeypatch, cost, catch_up=True)
    assert run.ticks / run.seconds == pytest.approx(60.0, rel=0.03)
    assert run.draws < run.ticks
    # An extra tick costs 2 ms of the 16.7 ms it replaces, so the draws per second are a little
    # above 1/cost; 10 % covers that and the whole-tick rounding of the owed ticks.
    assert run.draws / run.seconds == pytest.approx(1.0 / cost, rel=0.10)
    assert run.max_burst() <= MAX_EXTRA_TICKS


def test_beyond_the_cap_the_schedule_rebases(tmp_path, monkeypatch) -> None:
    run = _play(
        tmp_path, monkeypatch, 0.100, catch_up=True
    )  # 6 ticks owed per frame, cap 2
    assert run.ticks / run.seconds < 60.0
    assert run.max_burst() <= MAX_EXTRA_TICKS  # spiral guard
    assert run.ticks / run.seconds <= 60.0 + 1.0  # no runaway


def test_scale_1_is_todays_loop(tmp_path, monkeypatch) -> None:
    run = _play(tmp_path, monkeypatch, 0.030, catch_up=False)
    assert run.log == ["t", "d"] * TICKS
    assert run.ticks / run.seconds == pytest.approx(33.3, rel=0.03)


def test_the_wiring_is_off_at_scale_1() -> None:
    pacer = FramePacer()
    assert pacer._max_lag == pytest.approx(
        2 * TICK_SECONDS
    )  # extra_ticks 0 = the old threshold
    assert _catch_up_for(1, pacer, object(), {}, [0]) is None
    assert _pacer_for(1)._max_lag == pacer._max_lag  # k = 1: the old threshold, no extra allowance
    assert _pacer_for(2)._max_lag > pacer._max_lag
    assert isinstance(_catch_up_for(2, pacer, object(), {}, [0]), CatchUp)
    assert isinstance(_catch_up_for(4, pacer, object(), {}, [0]), CatchUp)


def test_extra_ticks_leave_the_state_unchanged(tmp_path, monkeypatch) -> None:
    def digest(state: GameState) -> tuple:
        p = state.player
        return (
            state.tick_count,
            p.x,
            p.y,
            p.vx,
            p.vy,
            state.coins,
            state.lives,
            repr(state.camera),
            len(state.events),
        )

    fast = _play(tmp_path, monkeypatch, 0.004, catch_up=True, ticks=300)
    slow = _play(tmp_path, monkeypatch, 0.030, catch_up=True, ticks=300)
    assert slow.draws < slow.ticks == fast.ticks == 300
    assert digest(slow.state) == digest(fast.state)


def test_a_one_tick_press_is_not_repeated_by_extra_ticks(tmp_path, monkeypatch) -> None:
    def script(tick: int, state) -> Input:
        return Input(right=True, jump=True) if tick == 100 else RIGHT

    run = _play(tmp_path, monkeypatch, 0.030, catch_up=True, script=script)
    assert run.draws < run.ticks
    assert sum(i.jump for i in run.inputs) == 1
    extras = run.undrawn_inputs()
    assert extras and all(i.right and not i.jump for i in extras)


def test_every_tick_reaches_the_sound_sink(tmp_path, monkeypatch) -> None:
    run = _play(tmp_path, monkeypatch, 0.030, catch_up=True, sound=True)
    assert run.draws < run.ticks
    assert run.sound_updates == run.ticks


def test_take_extra_ticks_counts_whole_ticks_behind() -> None:
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep, extra_ticks=MAX_EXTRA_TICKS)
    assert pacer.take_extra_ticks(5) == 0  # no schedule yet
    pacer.wait()  # first frame defines the schedule
    assert pacer.take_extra_ticks(5) == 0  # on time
    clock.now += 1.2 * TICK_SECONDS
    assert pacer.take_extra_ticks(5) == 1
    assert pacer.take_extra_ticks(5) == 0  # consumed; 0.2 of a tick left
    clock.now += 10 * TICK_SECONDS
    assert pacer.take_extra_ticks(3) == 3  # capped by the limit
    assert pacer.take_extra_ticks(0) == 0


def test_extra_ticks_zero_rebases_like_before() -> None:
    clock = FakeClock()
    pacer = FramePacer(clock=clock, sleep=clock.sleep)
    pacer.wait()
    clock.now += 3.5 * TICK_SECONDS  # beyond the old threshold: re-based to now
    pacer.wait()
    start = clock.now
    pacer.wait()
    assert clock.now - start == pytest.approx(TICK_SECONDS)


def test_perf_line_is_unchanged_without_ticks_and_shows_them_with() -> None:
    plain = [{"tick": 0.001, "draw": 0.002}] * 4
    line = format_line(plain, 1.0)
    assert "ticks" not in line and "tps" not in line
    assert line.startswith("perf: fps 4.0 frames 4 | ms/frame ")
    counted = [{"tick": 0.001, "draw": 0.002, "ticks": 3}] * 4
    assert "frames 4 ticks 12 tps 12.0 | ms/frame" in format_line(counted, 1.0)


def test_perf_clock_ticks_is_not_a_frame_cost() -> None:
    perf = PerfClock(keep=True)
    perf.ticks(3)
    perf.end_frame()
    assert perf.frames[0]["ticks"] == 3


def test_cli_extra_tick_input_is_held_keys_only() -> None:
    """play's wiring: a held key stays held on an extra tick, a one-tick press is not repeated."""
    from lomax_modern.input import DEFAULT_KEYMAP, SDLK_RIGHT, SDLK_SPACE

    poll = {"held": frozenset({SDLK_RIGHT}), "pressed": frozenset({SDLK_SPACE})}
    counter = [0]
    catch_up = _catch_up_for(2, FramePacer(), DEFAULT_KEYMAP, poll, counter)
    assert DEFAULT_KEYMAP.update(poll["held"], poll["pressed"]).jump  # the real tick sees the press
    extra = catch_up.held_input()
    assert extra.right and not extra.jump
    assert counter == [1]


def test_extra_ticks_do_not_consult_the_script(tmp_path: Path, monkeypatch) -> None:
    run = _play(tmp_path, monkeypatch, 0.030, catch_up=True, ticks=300)
    assert run.script_calls == run.draws
    assert run.ticks > run.draws
