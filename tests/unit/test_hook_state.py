"""LV-21: selection 0's gate, the tick wiring, the clips, persistence (§2.60.b-c, §2.60.i)."""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import Input, select_clip
from lomax_modern.engine import hook as H
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit.test_wheel_state import _state as _grounded_state

PRESS = Input(weapon=True)
PRESS_UP = Input(weapon=True, up=True)
IDLE = Input()


def _armed(tmp_path: Path, *, count: int = 5, helmet: bool = True):
    state = _grounded_state(tmp_path)
    state.weapon_select = 0
    state.weapon_counts[0] = count
    state.helmet = helmet
    state.sounds.clear()
    return state


def _ids(state) -> list[int]:
    return [s.id for s in state.sounds]


def test_press_starts_b_without_sound_count_or_hop(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    y0 = state.player.y
    state.tick(PRESS)
    p = state.player
    assert p.hook_active and not p.hook_a and state.weapon_counts[0] == 5
    assert _ids(state) == [] and p.y == y0 and p.on_ground  # no sound, no hop
    assert select_clip(p)[0] == H.HEL0


def test_up_on_the_ground_is_a(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS_UP)
    assert state.player.hook_active and state.player.hook_a
    assert select_clip(state.player)[0] == H.HEL5


def test_b_hook_is_made_at_hel0_update_8(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS)  # U
    made = None
    for j in range(1, 14):
        state.tick(IDLE)
        if state.player.hook is not None and made is None:
            made = j
    assert made == 8
    assert H.SND_STRETCH1 in _ids(state) and state.weapon_counts[0] == 5


def test_a_hook_is_made_on_the_first_tick(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS_UP)
    assert state.player.hook is not None and H.SND_STRETCH1 in _ids(state)


def test_gate_refusals(tmp_path: Path) -> None:
    for kwargs in ({"helmet": False}, {"count": 0}):
        state = _armed(tmp_path, **kwargs)
        state.tick(PRESS)
        assert not state.player.hook_active and _ids(state) == []
    state = _armed(tmp_path)
    state.player.throw_active, state.player.throw_clip = True, "THR1"
    state.tick(PRESS)
    assert not state.player.hook_active
    state = _armed(tmp_path)
    state.player.bui1_active = True
    state.tick(PRESS)
    assert not state.player.hook_active


def test_press_during_hook_is_refused_and_bui1_gate_is_busy(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS)
    state.tick(IDLE)
    state.tick(PRESS)  # a second press while the hook runs: nothing new
    assert state.weapon_counts[0] == 5
    state.weapon_select, state.weapon_counts[4] = 4, 5
    state.tick(IDLE)
    state.tick(PRESS)
    assert state.weapon_counts[4] == 5 and not state.player.bui1_active  # the busy mask


def test_holding_the_key_does_nothing(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.prev_weapon_raw = True
    state.tick(PRESS)
    assert not state.player.hook_active


def test_miss_ends_and_count_stays(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    for _ in range(3):
        state.tick(PRESS)
        for _ in range(60):
            state.tick(IDLE)
        assert state.player.hook is None and not state.player.hook_active
    assert state.weapon_counts[0] == 5


def test_snapshot_round_trip_and_rebuild(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(PRESS_UP)
    for _ in range(3):
        state.tick(IDLE)
    snap = Snapshot.from_dict(capture(state).to_dict())
    hook = state.player.hook
    assert hook is not None
    want = (hook.len, hook.spd, hook.x, hook.y)
    state.tick(IDLE)
    restore(state, snap)
    h2 = state.player.hook
    assert h2 is not None and (h2.len, h2.spd, h2.x, h2.y) == want
    assert state.player.hook_active and state.player.hook_a
    state.player.cancel_hook()  # what a rebuild does; counts and selection are not touched
    assert state.player.hook is None and not state.player.hook_active
    assert state.weapon_counts[0] == 5 and state.weapon_select == 0


def test_hero_unchanged_without_the_weapon(tmp_path: Path) -> None:
    """Same ticks with selection 0 and no charge / no helmet: the hook module stays idle."""
    base = _grounded_state(tmp_path)
    other = _armed(tmp_path, count=0)
    base.weapon_select = 0
    for inp in (
        PRESS,
        IDLE,
        Input(right=True),
        Input(right=True, jump=True),
        IDLE,
        PRESS,
        IDLE,
    ):
        base.tick(inp)
        other.tick(inp)
        assert (base.player.x, base.player.y, base.player.vx, base.player.vy) == (
            other.player.x,
            other.player.y,
            other.player.vx,
            other.player.vy,
        )
    assert other.player.hook is None and not other.player.hook_active
