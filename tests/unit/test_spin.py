"""FL15b: the hero's SPIN attack (docs/file-formats.md §2.14.c), hero side only.

Synthetic levels only (the FL15 contact fixture).  Ground-phase lengths use the
[H] counting convention documented in ``state._update_spin``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern.engine import Input, attack_hits, run_slice
from lomax_modern.engine.attack import attack_report
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.unit.test_contact import FLOOR_Y, _enemy, _hero, _path, _state

REST_Y = 176  # the hero's resting feet y on the fixture floor
JUMP = Input(jump=True)
IDLE = Input()


def _air(tmp_path: Path, *, feet_y: int = 30):
    """A state with the hero high in the air, jump released (counter -1, no edge memory)."""
    state = _state(tmp_path)
    _hero(state, 64, feet_y, vy=0.0)
    state.player.jump_hold = -1
    state.player.prev_jump = False
    return state


def _spinning(tmp_path: Path):
    state = _air(tmp_path)
    state.tick(JUMP)
    assert state.player.spin_air
    return state


def _clip(state) -> str:
    return select_clip(state.player)[0]


# --- trigger ----------------------------------------------------------------


def test_new_press_in_the_air_starts_a_spin(tmp_path: Path) -> None:
    state = _air(tmp_path)
    state.tick(IDLE)
    assert not state.player.spin_active
    state.tick(JUMP)
    assert state.player.spin_air and _clip(state) == "SPIN"
    assert state.attacks == ["attack at tick 1: spin"]


def test_a_held_jump_gives_no_new_edge(tmp_path: Path) -> None:
    state = _air(tmp_path)
    state.player.prev_jump = True  # still held from before
    state.tick(JUMP)
    assert not state.player.spin_active
    state.tick(JUMP)
    assert not state.player.spin_active


def test_launch_press_never_spins_but_release_and_press_does(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(JUMP)  # launch on the ground
    assert not state.player.on_ground and not state.player.spin_active
    for _ in range(3):
        state.tick(JUMP)  # held: no edge
        assert not state.player.spin_active
    state.tick(IDLE)  # release
    assert state.player.jump_hold == -1
    state.tick(JUMP)  # press again in the air
    assert state.player.spin_air


def test_no_spin_while_the_hold_counter_is_at_or_above_the_limit(tmp_path: Path) -> None:
    state = _air(tmp_path)
    state.player.jump_hold = 0x9000
    state.tick(JUMP)
    assert not state.player.spin_active
    state = _air(tmp_path)
    state.player.jump_hold = 0x8FFF
    state.tick(JUMP)
    assert state.player.spin_air


def test_no_spin_on_the_ground(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(IDLE)
    state.tick(JUMP)  # a ground launch, not a spin
    assert not state.player.spin_active


def test_respinning_while_spinning_only_resets_the_flag(tmp_path: Path) -> None:
    state = _spinning(tmp_path)
    state.tick(IDLE)
    phase = state.player.spin_phase
    state.tick(JUMP)
    assert state.player.spin_air
    assert state.player.spin_phase == phase + 128  # the loop kept running
    assert len(state.attacks) == 1


def test_a_stomp_bounce_allows_a_spin(tmp_path: Path) -> None:
    state = _air(tmp_path)
    state.player.jump_hold = 0  # 0x59E94C := 0 after a stomp
    state.tick(JUMP)
    assert state.player.spin_air


# --- clip and air phase -----------------------------------------------------


def test_spin_clip_runs_at_rate_128_over_a_16_tick_loop(tmp_path: Path) -> None:
    state = _air(tmp_path, feet_y=20)
    state.tick(JUMP)
    poses = [select_clip(state.player)]
    for _ in range(15):
        state.tick(IDLE)
        poses.append(select_clip(state.player))
    assert poses == [("SPIN", k // 2) for k in range(16)]  # one pose per 2 ticks
    state.tick(IDLE)
    assert select_clip(state.player) == ("SPIN", 0)  # the loop wrapped


def test_spinning_does_not_change_the_motion(tmp_path: Path) -> None:
    spin = _air(tmp_path, feet_y=20)
    plain = _air(tmp_path, feet_y=20)
    spin.player.prev_jump = plain.player.prev_jump = False
    spin.tick(Input(jump=True, right=True))
    plain.tick(Input(jump=False, right=True))
    spin.player.prev_jump = True
    for _ in range(6):
        spin.tick(Input(right=True))
        plain.tick(Input(right=True))
    assert spin.player.spin_air
    p, q = spin.player, plain.player
    assert (p.x, p.y, p.vx, p.vy) == (q.x, q.y, q.vx, q.vy)


def test_facing_is_frozen_while_spinning(tmp_path: Path) -> None:
    state = _air(tmp_path, feet_y=20)
    state.player.facing = 1
    state.tick(Input(jump=True, left=True))
    assert state.player.facing == 1 and state.player.vx < 0
    state.tick(Input(left=True))
    assert state.player.facing == 1


# --- ground phase -----------------------------------------------------------


@pytest.mark.parametrize("loop_tick,expected", [(0, 16), (1, 15), (15, 17)])
def test_ground_phase_length_by_loop_phase_at_touchdown(
    tmp_path: Path, loop_tick: int, expected: int
) -> None:
    state = _state(tmp_path)
    _hero(state, 64, REST_Y - 1, vy=1.0)  # lands on the next tick
    p = state.player
    p.spin_air = True
    p.spin_phase = (loop_tick * 128 - 128) % 2048  # the touchdown tick advances it once
    state.tick(IDLE)
    assert p.on_ground and not p.spin_air and p.spin_ground == 15
    assert p.spin_phase == loop_tick * 128
    drawn = 1  # the touchdown tick
    while _clip(state) == "SPIN" and drawn < 40:
        state.tick(IDLE)
        if _clip(state) == "SPIN":
            drawn += 1
    assert drawn == expected  # [H] counted from the touchdown tick inclusive


def test_touchdown_from_a_spin_arms_no_lnd1(tmp_path: Path) -> None:
    def land(spin: bool):
        state = _state(tmp_path)
        _hero(state, 64, REST_Y - 1, vy=1.0)
        state.player.spin_air = spin
        state.tick(IDLE)
        return state

    plain = land(False)
    assert plain.player.lnd1_shown and plain.player.landing_counter > 0  # control
    spun = land(True)
    assert not spun.player.lnd1_shown and spun.player.landing_counter == 0
    for _ in range(40):
        spun.tick(IDLE)
        assert _clip(spun) != "LND1"
    assert _clip(spun) == "STA1"


def test_walking_continues_in_the_ground_phase(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.player.spin_ground = 15
    x = state.player.x
    state.tick(Input(right=True))
    # first accel step from rest (§2.17.d), not the old instant 2.0
    assert state.player.x == x + 0.125 and _clip(state) == "SPIN"


# --- cancel -----------------------------------------------------------------


def test_a_ground_launch_keeps_the_ground_phase(tmp_path: Path) -> None:
    """FL60 (§2.35.b item 3): a launch clears only the air flag."""
    state = _state(tmp_path)
    state.player.spin_ground = 9
    state.player.spin_phase = 640
    state.tick(JUMP)
    p = state.player
    assert not p.on_ground
    assert (p.spin_air, p.spin_ground) == (False, 8) and p.spin_phase == 768
    assert _clip(state) == "SPIN"


def test_a_hurt_cancels_the_spin(tmp_path: Path) -> None:
    state = _air(tmp_path)
    _hero(state, 64, FLOOR_Y - 10, vy=0.0)
    state.player.jump_hold = -1
    _enemy(state, 64)
    state.tick(JUMP)  # the trigger tick: targets still saw no SPIN, so contact runs
    assert state.contacts and state.death_timer > 0
    p = state.player
    assert (p.spin_air, p.spin_ground, p.spin_phase) == (False, 0, 0)
    assert _clip(state) == "OHNO"


def test_respawn_clears_the_spin(tmp_path: Path) -> None:
    state = _spinning(tmp_path)
    state.respawn()
    assert not state.player.spin_active


# --- protection -------------------------------------------------------------


def test_contact_is_skipped_while_spinning_and_resumes_after(tmp_path: Path) -> None:
    state = _state(tmp_path)
    # Overlaps the grounded hero's box but sits below the SPIN box (no kill, FL15d).
    _enemy(state, 64, int(state.player.y + state.player.height) + 19)
    p = state.player
    p.spin_ground = 1
    p.spin_phase = 2048 - 128  # the next tick wraps: the spin ends on it
    state.tick(IDLE)
    assert not p.spin_active
    assert state.contacts == [] and state.hurt_timer == 0 and state.death_timer == 0
    state.tick(IDLE)  # the previous clip was SPIN no longer
    assert len(state.contacts) == 1 and state.death_timer > 0


def test_a_spinning_hero_falling_on_an_enemy_is_not_stomped(tmp_path: Path) -> None:
    state = _spinning(tmp_path)
    e = _enemy(state, 64)
    _hero(state, 64, FLOOR_Y - 40, vy=3.0)
    state.player.spin_air = True
    for _ in range(8):
        state.tick(IDLE)
        assert state.contacts == []
        assert state.hurt_timer == 0 and state.death_timer == 0
        assert state.player.vy != -4.0  # no stomp bounce
    assert e.clip == "STAY"


# --- hit box ----------------------------------------------------------------


@pytest.mark.parametrize("facing", [1, -1])
def test_attack_hits_is_the_unmirrored_spin_box(tmp_path: Path, facing: int) -> None:
    state = _spinning(tmp_path)
    state.player.facing = facing
    snap = capture(state)
    fx, fy = int(snap.x + 6), int(snap.y + 14)
    assert attack_hits(snap) == [(fx - 7, fy - 50, fx + 7, fy - 8)]


def test_attack_hits_is_empty_when_idle(tmp_path: Path) -> None:
    assert attack_hits(capture(_state(tmp_path))) == []


def test_attack_hits_in_the_ground_phase(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.player.spin_ground = 4
    snap = capture(state)
    assert snap.attack == "spin" and len(attack_hits(snap)) == 1


# --- snapshot ---------------------------------------------------------------


def test_snapshot_cooldown_is_always_zero(tmp_path: Path) -> None:
    assert capture(_spinning(tmp_path)).attack_cooldown == 0


def test_snapshot_round_trip_mid_spin_air_and_ground(tmp_path: Path) -> None:
    air = _spinning(tmp_path)
    air.tick(IDLE)
    ground = _state(tmp_path)
    ground.player.spin_ground = 7
    ground.player.spin_phase = 5 * 128
    ground.player.prev_jump = True
    for state in (air, ground):
        snap = capture(state)
        assert snap.attack == "spin"
        again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
        assert again == snap
        fresh = _state(tmp_path)
        restore(fresh, again)
        p, q = state.player, fresh.player
        assert (q.spin_air, q.spin_ground, q.spin_phase, q.prev_jump) == (
            p.spin_air, p.spin_ground, p.spin_phase, p.prev_jump,
        )
        assert capture(fresh) == snap


def test_restore_of_a_non_attack_snapshot_clears_the_spin(tmp_path: Path) -> None:
    idle = capture(_state(tmp_path))
    state = _spinning(tmp_path)
    restore(state, idle)
    assert not state.player.spin_active


def test_old_save_without_the_attack_keys_loads(tmp_path: Path) -> None:
    data = capture(_state(tmp_path)).to_dict()
    for key in ("attack", "attack_air", "attack_ground", "attack_phase",
                "attack_cooldown", "prev_jump"):
        del data[key]
    snap = Snapshot.from_dict(data)
    assert (snap.attack, snap.attack_air, snap.attack_ground) == ("", False, 0)
    assert (snap.attack_phase, snap.attack_cooldown, snap.prev_jump) == (0, 0, False)


# --- report -----------------------------------------------------------------


def test_report_lists_the_attack(tmp_path: Path) -> None:
    state = _spinning(tmp_path)
    text = attack_report(state)
    assert text.splitlines()[0] == "attacks: 1"
    assert "  attack at tick 0: spin" in text
    assert "cooldown none" in text and "kill = FL15d" in text


def test_report_without_attacks(tmp_path: Path) -> None:
    text = attack_report(_state(tmp_path))
    assert text.splitlines()[0] == "attacks: none in 0 ticks"


def test_slice_report_prints_the_attack_block(tmp_path: Path) -> None:
    def script(tick: int, state) -> Input:
        return JUMP if tick == 1 else IDLE

    report, _ = run_slice(tmp_path, world_path=_path(tmp_path), max_ticks=4, script=script)
    text = report.format()
    assert "attacks: 1" in text
    assert "attack at tick 1: spin" in text
    quiet, _ = run_slice(tmp_path, world_path=_path(tmp_path), max_ticks=4)
    assert "attacks: none in 4 ticks" in quiet.format()
