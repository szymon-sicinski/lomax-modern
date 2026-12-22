"""FL26: the level-triggered jump (FL22 cause 1, ``docs/file-formats.md`` §2.17.e).

Everything runs through ``DEFAULT_KEYMAP.update`` on the synthetic flat level of
``test_jump_physics``.  Tick numbers are 1-based with the press on tick 1 (§2.17.c).
"""

from __future__ import annotations

import pytest

from lomax_modern.engine import Player, step_player
from lomax_modern.engine.entities import JUMP_HOLD_RELEASED
from lomax_modern.input import DEFAULT_KEYMAP, SDLK_RIGHT, SDLK_SPACE
from tests.unit.test_jump_physics import FLOOR_Y, _flat


def _inp(space: bool, right: bool = False, *, fresh: bool = False):
    held = ({SDLK_SPACE} if space else set()) | ({SDLK_RIGHT} if right else set())
    return DEFAULT_KEYMAP.update(held, {SDLK_SPACE} if fresh else ())


def _new() -> Player:
    return Player(x=16.0, y=float(FLOOR_Y), on_ground=True)


def _hold(level, n: int, *, right: bool = False, total: int = 90):
    """Press on tick 1, hold through tick ``n``, release; run ``total`` ticks.

    ``log[k]`` is the state after tick ``k + 1``.
    """
    player = _new()
    log = []
    for tick in range(1, total + 1):
        step_player(level, player, _inp(tick <= n, right, fresh=tick == 1))
        log.append((player.x, player.y, player.vy, player.on_ground, player.jump_hold))
    return player, log


def _measure(log):
    """(apex rise px, apex tick, land tick) of the first jump."""
    first = next(i for i, row in enumerate(log) if not row[3])
    land = next(i for i in range(first, len(log)) if log[i][3])
    ys = [row[1] for row in log[first:land]]
    return FLOOR_Y - min(ys), first + ys.index(min(ys)) + 1, land + 1


@pytest.mark.parametrize(
    ("n", "right", "expected"),
    [
        (60, False, (81.469, 34, 56)),  # KA1
        (1, False, (19.375, 20, 31)),
        (60, True, (81.469, 29, 51)),  # KA2
        (1, True, (19.375, 15, 26)),
    ],
)
def test_ka1_ka2_apex_and_landing(tmp_path, n, right, expected) -> None:
    _, log = _hold(_flat(tmp_path), n, right=right)
    rise, apex, land = _measure(log)
    assert (round(rise, 3), apex, land) == expected


def test_ka2_moving_full_hold_travels_118_5_px(tmp_path) -> None:
    # Synthetic level.  Standing jump with Right held from rest: vx ramps 0.125/tick
    # (§2.17.d, FL27), so Δx is 118.5 px, up from the instant-2.0 model's 102.
    _, log = _hold(_flat(tmp_path), 60, right=True)
    _, _, land = _measure(log)
    assert log[land - 1][0] - 16.0 == pytest.approx(118.5)


@pytest.mark.parametrize(
    ("n", "rise"),
    [(10, 19.375), (11, 25.5), (15, 48.438), (20, 69.562), (25, 79.906), (30, 81.469)],
)
def test_ka3_hold_length(tmp_path, n, rise) -> None:
    _, log = _hold(_flat(tmp_path), n)
    assert round(_measure(log)[0], 3) == rise


def test_ka4_no_relaunch_while_held_then_release_and_press(tmp_path) -> None:
    level = _flat(tmp_path)
    player, log = _hold(level, 80)
    assert all(row[3] and row[1] == float(FLOOR_Y) for row in log[55:80])  # ticks 56-80
    step_player(level, player, _inp(False))  # release
    step_player(level, player, _inp(True, fresh=True))  # press again
    assert not player.on_ground and player.vy == -4.0


def test_ka5_buffered_jump_launches_on_first_grounded_tick(tmp_path) -> None:
    level = _flat(tmp_path)
    _, log = _hold(level, 1)
    _, _, land = _measure(log)  # tap lands on tick 31
    player, spun = _new(), False
    for tick in range(1, land + 1):
        space = tick == 1 or tick >= land - 9  # press again 10 ticks before touchdown
        step_player(level, player, _inp(space, fresh=tick in (1, land - 9)))
        spun = spun or player.spin_started
    assert spun  # the mid-air press starts SPIN (counter -1 < 0x9000)
    assert player.on_ground and player.jump_hold == JUMP_HOLD_RELEASED  # touchdown tick: no launch
    step_player(level, player, _inp(True))  # first grounded tick after touchdown
    assert player.vy == -4.0 and not player.on_ground


def test_keymap_level_across_ticks_without_press() -> None:
    for _ in range(3):
        assert DEFAULT_KEYMAP.update({SDLK_SPACE}, ()).jump is True
    assert DEFAULT_KEYMAP.update((), {SDLK_SPACE}).jump is True  # tap within a poll
    assert DEFAULT_KEYMAP.update((), ()).jump is False


def test_unheld_grounded_tick_resets_counter(tmp_path) -> None:
    level = _flat(tmp_path)
    player = Player(x=16.0, y=float(FLOOR_Y), on_ground=True, jump_hold=0x4000)
    step_player(level, player, _inp(False))
    assert player.on_ground and player.jump_hold == JUMP_HOLD_RELEASED


def test_no_touchdown_reset_held_landing_keeps_counter_and_does_not_relaunch(tmp_path) -> None:
    level = _flat(tmp_path)
    player, log = _hold(level, 80, total=56)
    assert player.on_ground and log[-1][3]
    assert player.jump_hold != JUMP_HOLD_RELEASED
    for tick in range(57, 67):
        step_player(level, player, _inp(True))
        assert player.on_ground and player.vy == 0.0
