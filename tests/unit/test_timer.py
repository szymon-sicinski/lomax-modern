"""BON-B3a: the ``Timer`` of a bonus level (docs/file-formats.md §2.67.c, d).

Synthetic worlds only.  The expected numbers are the known answers of §2.67.i and the card, not
values read back from the code under test.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.anim_nmy import placement_role
from lomax_modern.engine import Input
from lomax_modern.engine import state as state_module
from lomax_modern.engine.render import Framebuffer, render_tiles
from lomax_modern.engine.solve import _key
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.engine.timer import Timer, draw_timers
from tests.fixtures.timer import LIFT_X, LIFT_Y, timer_state

IDLE = Input()
RIGHT = Input(right=True)


def _ticks(state) -> int:
    (timer,) = state.entities.timers
    return timer.ticks


def _set(state, ticks: int) -> None:
    state.entities.timers[0].ticks = ticks


def _run(state, n: int, inp: Input = IDLE) -> None:
    for _ in range(n):
        state.tick(inp)


# --- the object ------------------------------------------------------------------------------


def test_the_name_is_the_timer_role() -> None:
    assert placement_role("Timer") == "timer"


def test_p1_54_is_3240_ticks_and_one_tick_counts_one(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    assert _ticks(state) == 3240
    _run(state, 1)
    assert _ticks(state) == 3239


def test_the_level_census_hides_the_timer_instead_of_missing_it(tmp_path: Path) -> None:
    report = timer_state(tmp_path).level.placement_report
    assert [e.name for e in report.missing] == []


@pytest.mark.parametrize(
    ("ticks", "seconds"),
    [(3240, 54), (3181, 54), (3180, 53), (601, 11), (600, 10), (541, 10), (540, 9), (60, 1), (1, 1)],
)
def test_the_seconds_shown(ticks: int, seconds: int) -> None:
    assert Timer(ticks).seconds_shown == seconds


def test_a_level_without_a_timer_has_none_and_keeps_its_snapshot(tmp_path: Path) -> None:
    state = timer_state(tmp_path, p1=None)
    _run(state, 5)
    assert state.entities.timers == []
    assert not state.timed_out and not state.hurt_immune
    data = capture(state).to_dict()
    assert "timers" not in data and "timed_out_tick" not in data


# --- the freeze rules ------------------------------------------------------------------------


def test_full_until_the_hero_has_landed(tmp_path: Path) -> None:
    state = timer_state(tmp_path, entry=True)
    while state.entry.control_tick < 0:  # through the drop, the landing tick included
        _run(state, 1)
        assert _ticks(state) == 3240
    assert state.entry.banner_ttl > 0  # LET'S GO! is up
    assert state.tick_count == state.entry.control_tick
    _run(state, 1)  # the first tick whose input counts
    assert _ticks(state) == 3239


def test_a_respawn_starts_at_full_and_counts_from_the_61st_tick(tmp_path: Path) -> None:
    state = timer_state(tmp_path, entry=True)
    _run(state, 400)
    assert _ticks(state) < 3240
    state.respawn()
    assert _ticks(state) == 3240
    _run(state, 60)
    assert _ticks(state) == 3240
    _run(state, 1)
    assert _ticks(state) == 3239


def test_stands_while_dying_and_is_full_after_the_rebuild(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    _run(state, 10)
    state.start_crush_death()
    held = _ticks(state)
    assert held == 3230
    rebuilt = len(state.rebuilds)
    while len(state.rebuilds) == rebuilt:
        assert state.death_timer > 0 and _ticks(state) == held
        _run(state, 1)
        assert state.tick_count < 1000
    assert _ticks(state) == 3240
    assert state.lives == 2


def test_a_hurt_hero_keeps_the_clock_running(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.hurt_timer = 30
    _run(state, 1)
    assert _ticks(state) == 3239


@pytest.mark.parametrize("flag", ["walk_in", "lock"])
def test_stands_while_the_input_is_locked(tmp_path: Path, flag: str) -> None:
    state = timer_state(tmp_path, entry=True)
    _run(state, 400)
    before = _ticks(state)
    if flag == "walk_in":
        state.entry.walk_in = True
        state.entry.respawn_point = (100000, 0)  # not reached in this test
    else:
        state.entry.lock = 5
    _run(state, 3)
    assert _ticks(state) == before


def test_stands_in_the_pause(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.paused = True
    _run(state, 50)
    assert _ticks(state) == 3240
    state.paused = False
    _run(state, 1)
    assert _ticks(state) == 3239


def test_stands_while_the_weapon_wheel_is_open(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.level = replace(state.level, wheel_sine=(0,) * 1024)
    state.tick(Input(select=True))
    assert state.wheel is not None
    opened = _ticks(state)
    _run(state, 100)
    assert state.wheel is not None and _ticks(state) == opened
    state.tick(Input(select=True))  # close
    for _ in range(100):
        if state.wheel is None:
            break
        _run(state, 1)
    assert state.wheel is None
    assert _ticks(state) == opened - 1  # the release tick is a normal tick
    _run(state, 1)
    assert _ticks(state) == opened - 2


def test_a_lift_launched_in_time_stops_it_for_good(tmp_path: Path) -> None:
    state = timer_state(tmp_path, lift=True)
    player = state.player
    player.x, player.y = LIFT_X - player.width / 2, LIFT_Y + 102 - player.height
    _set(state, 1)  # the lift is updated before the clock: the launch tick already wins
    state.tick(Input(up=True))
    assert state.entities.finishes[0].launched
    _run(state, 100)
    assert _ticks(state) == 1
    assert not state.timed_out


# --- the time-out ----------------------------------------------------------------------------


def test_timed_out_is_raised_exactly_when_the_count_hits_0(tmp_path: Path) -> None:
    state = timer_state(tmp_path, p1=1)
    _run(state, 59)
    assert _ticks(state) == 1 and not state.timed_out
    _run(state, 1)
    assert _ticks(state) == 0 and state.timed_out and state.timed_out_tick == 59
    _run(state, 30)
    assert _ticks(state) == 0 and state.timed_out_tick == 59
    assert state.lives == 3 and not state.complete and not state.game_over


def test_no_time_out_without_a_life_left(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.lives = 0
    _set(state, 1)
    _run(state, 1)
    assert _ticks(state) == 0 and not state.timed_out


def test_lock_and_immunity_start_on_the_tick_after(tmp_path: Path, monkeypatch) -> None:
    state = timer_state(tmp_path)
    immune: list[bool] = []
    real = state_module.step_contact

    def spy(s):
        immune.append(s.hurt_immune)
        real(s)

    monkeypatch.setattr(state_module, "step_contact", spy)
    _set(state, 1)
    x = state.player.x
    state.tick(RIGHT)  # the expiry tick: the input still counts
    assert state.timed_out and state.player.x > x and state.player.vx > 0
    state.player.vx = 0.0
    x = state.player.x
    state.tick(RIGHT)
    assert state.player.vx == 0.0 and state.player.x == x
    assert immune == [False, True]


def test_the_solver_does_not_merge_a_timed_out_state_with_a_live_one(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    live = _key(state, False, None, state.lives)
    state.timed_out_tick = 0
    assert _key(state, False, None, state.lives) != live


def test_no_wheel_after_the_time_out(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    state.level = replace(state.level, wheel_sine=(0,) * 1024)
    _set(state, 1)
    _run(state, 1)
    state.tick(Input(select=True))
    assert state.wheel is None


def test_a_rebuild_clears_the_time_out(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    _set(state, 1)
    _run(state, 2)
    state.respawn()
    assert not state.timed_out and _ticks(state) == 3240


def test_snapshot_round_trip(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    _set(state, 2)
    _run(state, 1)
    saved = Snapshot.from_dict(capture(state).to_dict())
    _run(state, 1)
    later = Snapshot.from_dict(capture(state).to_dict())
    restore(state, saved)
    assert _ticks(state) == 1 and not state.timed_out
    restore(state, later)
    assert _ticks(state) == 0 and state.timed_out and state.timed_out_tick == 1


# --- drawing ---------------------------------------------------------------------------------


class _Fb:
    def __init__(self, width: int = 320) -> None:
        self.width = width
        self.blits: list[tuple[int, int, int, int]] = []  # digit, x, y, palette slot

    def blit_sprite(self, indices, w, h, palette, x, y) -> None:
        self.blits.append((indices[0] - 1, x + 1, y + 1, palette))  # undo dx, dy = -1


def _drawn(state, width: int = 320):
    fb = _Fb(width)
    draw_timers(fb, state, lambda slot: slot)
    return fb.blits


@pytest.mark.parametrize(
    ("ticks", "expected"),
    [
        (3240, [(5, 154), (4, 166)]),
        (600, [(1, 154), (0, 166)]),
        (540, [(9, 160)]),
        (1, [(1, 160)]),
        (6000, [(1, 148), (0, 160), (0, 172)]),
        (0, []),
    ],
)
def test_digit_positions(tmp_path: Path, ticks: int, expected) -> None:
    state = timer_state(tmp_path)
    _set(state, ticks)
    assert _drawn(state) == [(d, x, 220, 6) for d, x in expected]


def test_a_wider_view_keeps_the_digits_centred(tmp_path: Path) -> None:
    state = timer_state(tmp_path)
    assert [b[1] for b in _drawn(state, 426)] == [154 + 53, 166 + 53]


def test_not_drawn_after_the_time_out_or_the_launch(tmp_path: Path) -> None:
    state = timer_state(tmp_path, lift=True)
    state.timed_out_tick = 0
    assert _drawn(state) == []
    state.timed_out_tick = -1
    state.entities.finishes[0].launched = True
    assert _drawn(state) == []


def test_the_level_picture_has_the_digits_at_y_220(tmp_path: Path) -> None:
    state = timer_state(tmp_path)

    def picture():
        frame = render_tiles(state.level, state)
        return list(frame.pixels)

    with_clock = picture()
    _set(state, 0)
    without = picture()
    changed = {
        (i % 320, i // 320) for i, (a, b) in enumerate(zip(with_clock, without)) if a != b
    }
    assert changed == {
        (x, y) for ox in (154, 166) for x in range(ox - 1, ox + 2) for y in range(219, 221)
    }
    assert Framebuffer(320, 240).height == 240  # y 220 is inside the view
