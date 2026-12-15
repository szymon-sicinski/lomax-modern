"""``play --fps {60,120,auto}`` (FPS-1): plumbing, sub-frame loop, guard.

Synthetic install, fake window, fake clock.  The last sub-frame of a tick is the real
frame; the first is the interpolated one (FPS-2, ``tests/unit/test_interp.py``).
"""

from __future__ import annotations

import time

import pytest

from lomax_modern import cli
from lomax_modern.cli import build_parser, main
from lomax_modern.framerate import (
    FRAME_RATE_LOWERED,
    FramePacer,
    frames_per_tick,
)
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_play_golden import GOLDEN_DIGEST, play_digest

TICK = 1.0 / 60.0


def test_fps_default_is_60() -> None:
    assert build_parser().parse_args(["play", "/tmp/g"]).fps == "60"


def test_fps_60_is_the_same_as_no_flag(tmp_path, monkeypatch) -> None:
    count, digest = play_digest(tmp_path, monkeypatch, ("--fps", "60"))
    assert (count, digest) == (120, GOLDEN_DIGEST)


@pytest.mark.parametrize("value", ["120", "auto"])
def test_authentic_refuses_fast_rates(tmp_path, capsys, value) -> None:
    root = build_install(tmp_path / "game")
    assert main(["play", str(root), "--authentic", "--fps", value]) == 2
    err = capsys.readouterr().err
    assert "--authentic cannot be combined with --fps" in err


def test_authentic_with_fps_60_is_accepted(tmp_path, monkeypatch) -> None:
    count, digest = play_digest(tmp_path, monkeypatch, ("--authentic", "--fps", "60"))
    assert (count, digest) == (120, GOLDEN_DIGEST)


@pytest.mark.parametrize("bad", ["30", "144", "0", "fast"])
def test_fps_rejects_other_values(bad, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["play", "/tmp/g", "--fps", bad])
    assert exc.value.code == 2
    assert "60" in capsys.readouterr().err  # the choices are listed


@pytest.mark.parametrize("sub", ["slice", "window", "solve", "present"])
def test_other_commands_do_not_take_fps(sub, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args([sub, "/tmp/g", "--fps", "120"])
    assert exc.value.code == 2


def test_witness_paths_do_not_take_fps(capsys) -> None:
    for sub in ("witness", "replay"):
        try:
            build_parser().parse_args([sub, "/tmp/g", "--fps", "120"])
        except SystemExit as exc:
            assert exc.code == 2


def test_auto_maps_refresh_to_frames_per_tick() -> None:
    rates = [50, 60, 75, 100, 120, 144, 165, 240, 0]
    assert [frames_per_tick(r) for r in rates] == [1, 1, 1, 1, 2, 2, 2, 2, 1]


def test_pacer_deadlines_are_half_ticks_apart_at_120() -> None:
    pacer = FramePacer(2)
    pacer.start(10.0)
    got = [pacer.deadline(k) for k in (1, 2)]
    assert got == pytest.approx([10.0 + TICK / 2, 10.0 + TICK])
    pacer.end_tick(0.001, 10.0 + TICK)
    assert pacer.deadline(1) == pytest.approx(10.0 + 1.5 * TICK)
    assert pacer.deadline(2) == pytest.approx(10.0 + 2 * TICK)


def test_pacer_at_60_matches_todays_deadline() -> None:
    pacer = FramePacer(1)
    pacer.start(5.0)
    for ticks in range(1, 5):
        assert pacer.deadline(1) == pytest.approx(5.0 + ticks * TICK)
        pacer.end_tick(0.001, 5.0 + ticks * TICK)


def test_guard_lowers_once_when_cost_exceeds_90_percent() -> None:
    pacer = FramePacer(2)
    pacer.start(0.0)
    lowered = []
    for i in range(1, 400):
        if pacer.end_tick(0.020, i * TICK):
            lowered.append(i)
    assert len(lowered) == 1
    assert pacer.n == 1
    assert lowered[0] * TICK >= 1.0  # only after a second of overload


def test_guard_stays_quiet_on_a_fast_machine() -> None:
    pacer = FramePacer(2)
    pacer.start(0.0)
    assert not any(pacer.end_tick(0.0104, i * TICK) for i in range(1, 600))
    assert pacer.n == 2


def test_guard_ignores_a_single_hitch() -> None:
    pacer = FramePacer(2)
    pacer.start(0.0)
    costs = [0.0104] * 599 + [0.050]
    assert not any(pacer.end_tick(c, (i + 1) * TICK) for i, c in enumerate(costs))


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _run_play(tmp_path, monkeypatch, extra, *, cost, refresh=120, seconds="3"):
    clock = _Clock()
    created: list = []

    class W(_FakeWindow):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            created.append(self)
            self.times: list[float] = []

        def refresh_rate(self):
            return refresh

        def present(self, frame):
            self.times.append(clock.now)
            clock.now += cost
            super().present(frame)

    root = build_install(tmp_path / "game")
    monkeypatch.setattr(cli, "Window", W)
    monkeypatch.setattr(time, "sleep", clock.sleep)
    monkeypatch.setattr(time, "monotonic", clock.monotonic)
    code = main(["play", str(root), "--seconds", seconds, *extra])
    return code, created[-1]


def test_120_presents_twice_per_tick_half_a_tick_apart(
    tmp_path, monkeypatch, capsys
) -> None:
    code, win = _run_play(tmp_path, monkeypatch, ["--fps", "120"], cost=0.001)
    out = capsys.readouterr().out
    assert code == 0, out
    assert len(win.presented) == 360  # 3 s * 60 ticks * 2
    assert win.poll_count == 180  # input is still polled once per tick
    gaps = [b - a for a, b in zip(win.times, win.times[1:])]
    assert all(g == pytest.approx(TICK / 2, abs=1e-6) for g in gaps[:200])
    # FPS-2: the first sub-frame is its own render, the second the real frame; a hero
    # standing still (no input) makes both pictures identical
    assert win.presented[0] is not win.presented[1]
    assert win.presented[0].to_bytes() == win.presented[1].to_bytes()
    assert FRAME_RATE_LOWERED not in out


def test_auto_uses_the_display_refresh(tmp_path, monkeypatch) -> None:
    _, win = _run_play(
        tmp_path, monkeypatch, ["--fps", "auto"], cost=0.001, refresh=144
    )
    assert len(win.presented) == 360
    _, win = _run_play(tmp_path, monkeypatch, ["--fps", "auto"], cost=0.001, refresh=60)
    assert len(win.presented) == 180


def test_slow_machine_drops_to_60_once_and_says_so(
    tmp_path, monkeypatch, capsys
) -> None:
    code, win = _run_play(
        tmp_path, monkeypatch, ["--fps", "120"], cost=0.010, seconds="4"
    )
    out = capsys.readouterr().out
    assert code == 0
    assert out.count(FRAME_RATE_LOWERED) == 1
    assert FRAME_RATE_LOWERED == (
        "play: frame rate lowered to 60 (this machine cannot keep up)"
    )
    # 4 s of ticks, 240 in all, wherever the drop happened: the sim never slowed
    assert win.poll_count == 240
    assert 240 < len(win.presented) < 480
