"""FL60: SPIN survives the jump relaunch (docs/file-formats.md §2.35).

Known-answer scripts from §2.35.c over a flat synthetic level, a standing hero and
scripted ``Input`` levels.  Tick numbers are 1-based like the doc: tick 1 is the first
``state.tick`` after the fixture's settle.  The engine's touchdowns land on exactly the
doc's ticks (31 tap, 56 hold, 52 hold-release-press, 67 mash).  Offset: the engine's
ground-phase [H] convention starts the counter at 15 on the touchdown tick, so its G
column is the doc's plus one; the tests assert spin_active, the clip and the hit box
rather than raw G for that reason.
"""

from __future__ import annotations

import json
from pathlib import Path

from lomax_modern.engine import Input, attack_hits
from lomax_modern.engine.attack import attack_report
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.unit.test_contact import FLOOR_Y, _enemy, _hero, _state

JUMP = Input(jump=True)
IDLE = Input()


def _drive(
    state, held, n: int, *, start: int = 1
) -> dict[int, tuple[bool, bool, bool, bool]]:
    """Tick ``start``..``n`` with ``held(t)`` as the jump key; per tick
    ``(spin_active, hit box live, clip is SPIN, on_ground)``."""
    out = {}
    for t in range(start, n + 1):
        state.tick(Input(jump=held(t)))
        out[t] = (
            state.player.spin_active,
            bool(attack_hits(capture(state))),
            select_clip(state.player)[0] == "SPIN",
            state.player.on_ground,
        )
    return out


def _mash(t: int) -> bool:
    return (t - 1) % 12 < 6  # 6 down, 6 up from tick 1


def _hrp(t: int) -> bool:
    return t <= 20 or t >= 27  # held 1-20, released 21-26, held again from 27


def _spin_ticks(rec) -> list[int]:
    return [t for t, (active, box, clip, _g) in rec.items() if active and box and clip]


def test_tap_never_spins(tmp_path: Path) -> None:
    rec = _drive(_state(tmp_path), lambda t: t == 1, 40)
    assert _spin_ticks(rec) == []
    assert not rec[30][3] and rec[31][3]  # touchdown at 31


def test_hold_never_spins_and_does_not_relaunch(tmp_path: Path) -> None:
    rec = _drive(_state(tmp_path), lambda t: True, 70)
    assert _spin_ticks(rec) == []
    assert not rec[55][3] and rec[56][3]  # touchdown at 56
    assert all(rec[t][3] for t in range(56, 71))  # no relaunch while held


def test_mash_keeps_the_clip_across_the_relaunch(tmp_path: Path) -> None:
    state = _state(tmp_path)
    rec = _drive(state, _mash, 67)
    spin = set(_spin_ticks(rec))
    assert not spin & set(range(1, 13))
    assert set(range(13, 32)) <= spin  # air spin 13..31 (31 = touchdown)
    assert rec[31][3] and not rec[37][3]  # touchdown at 31, launch at 37
    assert 37 in spin and 44 in spin  # the launch with the ground counter alive
    assert set(range(31, 46)) <= spin  # unbroken through the lockout and the air
    assert 49 in spin  # a new air press spins again
    assert rec[67][3] and 67 in spin  # touchdown at 67 arms the ground phase
    assert state.player.spin_ground > 0


def test_hold_release_press_again_relaunches_with_spin_drawn(tmp_path: Path) -> None:
    rec = _drive(_state(tmp_path), _hrp, 60)
    spin = set(_spin_ticks(rec))
    assert not spin & set(range(1, 27))
    assert set(range(27, 53)) <= spin  # from the air press to the touchdown at 52
    assert rec[52][3]
    assert not rec[53][3] and 53 in spin  # relaunch at touchdown + 1, SPIN still drawn
    assert 54 in spin and 60 in spin  # the ground counter runs on in the air


def test_holding_on_the_ground_with_the_counter_alive_keeps_spin_on_launch(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    p = state.player
    p.spin_ground, p.spin_phase = 9, 640
    state.tick(JUMP)  # level launch with the key held and the counter released
    assert not p.on_ground and p.vy < 0
    assert (p.spin_air, p.spin_ground > 0) == (False, True)
    assert p.spin_phase > 0 and select_clip(p)[0] == "SPIN"
    assert attack_hits(capture(state))


def test_a_spin_hit_in_the_relaunch_lockout_kills(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _drive(state, _mash, 37)  # tick 37 is the relaunch
    assert not state.player.on_ground and select_clip(state.player)[0] == "SPIN"
    e = _enemy(state, 64)
    for _ in range(3):
        state.tick(IDLE)
    assert e.killed
    assert "by spin" in state.hit_log[0]
    assert state.hurt_timer == 0 and state.death_timer == 0


def test_touchdown_without_an_air_spin_ends_a_surviving_ground_counter(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    _hero(state, 64, FLOOR_Y - 30, vy=0.0)
    p = state.player
    p.jump_hold, p.prev_jump = -1, False
    p.spin_ground, p.spin_phase = 14, 128  # survived a launch
    assert p.spin_active and not p.spin_air
    for _ in range(40):
        state.tick(IDLE)
        if p.on_ground:
            break
    assert p.on_ground
    assert (p.spin_air, p.spin_ground, p.spin_phase) == (False, 0, 0)
    assert select_clip(p)[0] != "SPIN" and attack_hits(capture(state)) == []


def test_an_air_press_re_arms_before_the_touchdown(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _hero(state, 64, FLOOR_Y - 30, vy=0.0)
    p = state.player
    p.jump_hold, p.prev_jump = -1, False
    p.spin_ground = 14
    state.tick(JUMP)  # new press in the air
    assert p.spin_air
    for _ in range(40):
        state.tick(IDLE)
        if p.on_ground:
            break
    assert p.on_ground and not p.spin_air and p.spin_ground == 15
    assert select_clip(p)[0] == "SPIN"


def test_chain_report_line_and_bridged_launches(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _drive(state, _mash, 75)
    lines = [
        ln for ln in attack_report(state).splitlines() if ln.startswith("  spin: chain")
    ]
    # doc ticks: presses at 13, 25, 49, 61; launches while spinning at 37 and 73.
    # The report uses ``tick_count`` (0-based), so doc tick t is reported as t - 1.
    assert lines == [
        "  spin: chain of 4 spins from tick 12 to 74 (relaunch lockouts bridged: 2)"
    ]


def test_chain_report_splits_on_a_gap_and_is_silent_without_spins(
    tmp_path: Path,
) -> None:
    quiet = _state(tmp_path)
    _drive(quiet, lambda t: t == 1, 40)
    assert "spin: chain" not in attack_report(quiet)
    state = _state(tmp_path)
    _drive(state, _hrp, 60)  # one chain from 27, still running
    state.player.cancel_spin()  # e.g. a hurt
    for _ in range(3):
        state.tick(IDLE)
    state.player.jump_hold, state.player.prev_jump = -1, False
    _hero(state, 64, FLOOR_Y - 30)
    state.tick(JUMP)  # a second chain
    lines = [
        ln for ln in attack_report(state).splitlines() if ln.startswith("  spin: chain")
    ]
    assert len(lines) == 2
    assert lines[0].startswith("  spin: chain of 1 spins from tick 26 to ")
    assert lines[0].endswith("(relaunch lockouts bridged: 1)")
    assert lines[1].endswith("(relaunch lockouts bridged: 0)")


def test_snapshot_round_trip_with_the_ground_counter_alive_in_the_air(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    _drive(state, _mash, 40)
    p = state.player
    assert not p.on_ground and p.spin_ground > 0 and not p.spin_air
    snap = capture(state)
    assert snap.attack == "spin" and snap.attack_ground == p.spin_ground
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again == snap
    fresh = _state(tmp_path)
    restore(fresh, again)
    q = fresh.player
    assert (q.spin_air, q.spin_ground, q.spin_phase) == (
        False,
        p.spin_ground,
        p.spin_phase,
    )
    assert capture(fresh) == snap


def test_old_saves_without_the_attack_keys_still_load(tmp_path: Path) -> None:
    data = capture(_state(tmp_path)).to_dict()
    for key in (
        "attack",
        "attack_air",
        "attack_ground",
        "attack_phase",
        "attack_cooldown",
    ):
        del data[key]
    assert Snapshot.from_dict(data).attack_ground == 0
