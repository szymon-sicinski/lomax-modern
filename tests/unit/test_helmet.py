"""FL15c: the helmet throw, projectile and counters (docs/file-formats.md §2.14.d-f).

Synthetic levels only (the FL15 contact fixture).  Each number is asserted by the
behaviour the engine produces, not by re-reading the module constants.  The flight
length / distance figures are the §2.14.e [derived] ones.
"""

from __future__ import annotations

import json
from pathlib import Path

from lomax_modern.engine import (
    Input,
    attack_hits,
    helmet_hits,
    load_level,
    new_game_state,
    run_slice,
)
from lomax_modern.engine.attack import attack_report
from lomax_modern.engine.helmet import Projectile, helmet_report
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.unit.test_contact import (
    FLOOR_ROW,
    START_FEET_Y,
    H,
    W,
    _enemy,
    _hero,
    _path,
    _state,
    _wld,
)

THROW = Input(throw=True)
IDLE = Input()
RIGHT_THROW = Input(right=True, throw=True)


def _armed(tmp_path: Path):
    state = _state(tmp_path)
    state.helmet = True
    return state


def _settled(tmp_path: Path):
    """Armed, landing finished, idle random stream parked: Snapshot omits both [H]."""
    state = _armed(tmp_path)
    for _ in range(15):
        state.tick(IDLE)
    state.tick_count = 0
    state.player.idle_threshold = 10**6
    return state


def _spawn_tick(state, inp=THROW, then=IDLE, limit=40):
    """Press at tick 0 and tick until the projectile exists; return its spawn tick."""
    state.tick(inp)
    for _ in range(limit):
        if state.projectile is not None:
            break
        state.tick(then)
    assert state.projectile is not None
    return state.tick_count - 1


def _wall_state(tmp_path: Path):
    cells = [
        (
            0,
            0x80
            if (col == 8 and row < FLOOR_ROW)
            else (0xC0 if row == FLOOR_ROW else 0),
        )
        for row in range(H)
        for col in range(W)
    ]
    path = tmp_path / "WALL.WLD"
    path.write_bytes(_wld(cells, [(0, 64, START_FEET_Y + 40, 0, (1,), None)]))
    state = new_game_state(load_level(path))
    for _ in range(30):
        state.tick(IDLE)
        if state.player.on_ground:
            break
    state.tick_count = 0
    state.helmet = True
    return state


# --- counters and pickup ------------------------------------------------------


def test_reset_values(tmp_path: Path) -> None:
    state = _state(tmp_path)
    assert state.weapon_counts == [0] * 6 and state.weapon_select == 1
    assert (state.helmet, state.helmet_flying, state.spare_helmet) == (
        False,
        False,
        False,
    )
    assert state.projectile is None


def test_pick_up_helmet_empty_worn_and_in_flight(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.pick_up_helmet()
    assert (state.helmet, state.spare_helmet) == (True, False)
    state.pick_up_helmet()
    assert (state.helmet, state.spare_helmet) == (True, True)
    state = _state(tmp_path)
    state.helmet_flying = True
    state.pick_up_helmet()
    assert (state.helmet, state.spare_helmet) == (False, True)


# --- throw start --------------------------------------------------------------


def test_no_throw_without_the_helmet_real_default(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(THROW)
    assert not state.player.throw_active and state.player.on_ground
    assert state.projectile is None and state.attacks == []


def test_throw_needs_a_fresh_edge(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.player.prev_throw = True  # still held from before
    state.tick(THROW)
    assert not state.player.throw_active
    state.tick(IDLE)
    state.tick(THROW)
    assert state.player.throw_active


def test_grounded_throw_hops_with_minus_4(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(THROW)
    p = state.player
    assert not p.on_ground and p.vy == -4.0 + 0.375  # launch, then this tick's gravity
    assert select_clip(p) == ("THR1", 0)
    assert p.jump_straight is False and p.jump_lockout == 0


def test_airborne_throw_does_not_hop(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _hero(state, 64, 30, vy=0.0)
    state.tick(THROW)
    assert state.player.throw_active and state.player.vy == 0.375  # gravity only


def test_ducking_throw_does_not_hop_and_uses_thr2(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(Input(down=True, throw=True))
    p = state.player
    assert p.on_ground and p.vy == 0.0
    assert select_clip(p)[0] == "THR2"


# --- clip ---------------------------------------------------------------------


def test_thr1_is_one_shot_and_ends_at_tick_19(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    clips = []
    state.tick(THROW)
    for _ in range(25):
        clips.append(select_clip(state.player))
        state.tick(IDLE)
    names = [c[0] for c in clips]
    assert names[:19] == ["THR1"] * 19 and names[19] != "THR1"  # ticks 0..18 drawn
    assert [c[1] for c in clips[:19]][-1] == 6  # holds the last of 7 poses
    assert clips[10][1] == 3 and clips[11][1] == 4  # pose 4 on tick 11


def test_thr2_lasts_20_ticks(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.tick(Input(down=True, throw=True))
    drawn = 1
    while state.player.throw_active:
        state.tick(Input(down=True))
        drawn += 1 if state.player.throw_active else 0
    assert drawn == 20


def test_throw_outranks_spin_and_is_allowed_during_one(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _hero(state, 64, 30, vy=0.0)
    state.player.jump_hold = -1
    state.tick(Input(jump=True))
    assert state.player.spin_active
    state.tick(THROW)  # [H] a throw during a spin is allowed
    assert state.player.throw_active and select_clip(state.player)[0] == "THR1"


# --- spawn --------------------------------------------------------------------


def test_spawn_at_pose_4_with_numbers(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    tick = _spawn_tick(state)
    p = state.projectile
    assert tick == 11 and state.attacks == [
        "attack at tick 11: helmet thrown, count 1 -> 0"
    ]
    assert state.helmet is False and state.helmet_flying is True
    assert (p.x, p.vx, p.vy, p.phase, p.facing) == (64 + 22, 5.0, 3.0, 0, 1)
    feet_y = int(state.player.y + state.player.height)
    assert p.y == feet_y - 41 + 16
    assert len(state.attacks) == 1  # once per throw
    for _ in range(10):
        state.tick(IDLE)
    assert len(state.attacks) == 1


def test_walking_throw_adds_three_quarters_of_hero_vx(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _spawn_tick(state, RIGHT_THROW, RIGHT_THROW)
    # 5.0 + 0.75 * 1.5; the hero's vx is 1.5 after 12 ticks of Right (0.125/tick, §2.17.d)
    assert state.projectile.vx == 6.125


def test_facing_left_mirrors_offset_and_velocity(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    state.player.facing = -1
    _spawn_tick(state)
    p = state.projectile
    assert (p.x, p.vx, p.facing) == (64 - 22, -5.0, -1)


def test_ducking_throw_spawns_at_pose_4_tick_12_with_offset(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    duck = Input(down=True, throw=True)
    tick = _spawn_tick(state, duck, Input(down=True))
    p = state.projectile
    feet_y = int(state.player.y + state.player.height)
    assert tick == 12
    assert (p.x, p.y) == (64 + 25, feet_y - 24 + 16 + 5)


def test_down_held_lowers_the_rise_rate(tmp_path: Path) -> None:
    neutral = _armed(tmp_path)
    _spawn_tick(neutral)
    down = _armed(tmp_path)
    _spawn_tick(down, THROW, Input(down=True))
    assert down.projectile.rise_rate == 0.125 and neutral.projectile.rise_rate == 0.1875
    neutral.tick(IDLE)
    down.tick(Input(down=True))
    assert down.projectile.vy - neutral.projectile.vy == 0.0625


def test_no_second_throw_while_the_helmet_is_flying(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _spawn_tick(state)
    for _ in range(25):  # the first throw clip has finished; the helmet is still out
        state.tick(IDLE)
    assert state.helmet_flying and not state.player.throw_active
    state.tick(THROW)
    assert not state.player.throw_active and state.player.on_ground
    assert len(state.attacks) == 1


# --- flight -------------------------------------------------------------------


def test_outbound_covers_90_px_in_18_ticks_then_returns(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _spawn_tick(state)
    x0 = state.projectile.x
    for _ in range(17):
        state.tick(IDLE)
    assert state.projectile.phase == 0
    state.tick(IDLE)
    assert state.projectile.phase == 1 and state.projectile.x - x0 == 90.0


def test_return_steers_home_and_the_catch_restores_the_helmet(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    spawn = _spawn_tick(state)
    far = 0.0
    while state.helmet_flying:
        state.tick(IDLE)
        assert state.tick_count < spawn + 200
        far = max(far, state.projectile.x - 64)
    # hover on flat floor, standing: caught 68 ticks after the spawn, ~145 px out [derived]
    assert state.tick_count - 1 == spawn + 68
    assert 140 < far < 152
    assert state.helmet is True and state.helmet_flying is False
    assert state.projectile.phase == -1
    for _ in range(11):
        state.tick(IDLE)
        assert state.projectile is not None
    state.tick(IDLE)
    assert state.projectile is None  # removed 12 ticks after the catch
    assert helmet_hits(capture(state)) == []


def test_helmet_flies_through_a_wall(tmp_path: Path) -> None:
    state = _wall_state(tmp_path)
    _spawn_tick(state)
    for _ in range(18):
        state.tick(IDLE)
    # the wall column spans x 128-143; the helmet is past it after 18 ticks
    assert state.projectile.x > 143 and state.projectile.phase == 1


def test_hit_box_query_value_and_none(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    assert helmet_hits(capture(state)) == [] and attack_hits(capture(state)) == []
    _spawn_tick(state)
    p = state.projectile
    x, y = int(p.x), int(p.y)
    expected = [(x - 10, y - 18, x + 10, y - 1)]
    assert helmet_hits(capture(state)) == expected
    assert attack_hits(capture(state)) == expected  # the one attack-box query


def test_trail_images_are_4_8_12_ticks_old(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _spawn_tick(state)
    for _ in range(14):
        state.tick(IDLE)
    p = state.projectile
    assert [t[0] for t in (p.trail[4], p.trail[8], p.trail[12])] == [
        p.x - 4 * 5.0,
        p.x - 8 * 5.0,
        p.x - 12 * 5.0,
    ]


# --- hurt ---------------------------------------------------------------------


def test_contact_with_the_helmet_in_flight_loses_it_without_a_death(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    state.helmet_flying = True
    state.projectile = Projectile(x=300.0, y=50.0, vx=5.0, vy=0.0, facing=1)
    _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input(right=True))
    assert state.contacts[-1].endswith("helmet lost, 180-tick hurt window")
    assert (state.helmet, state.helmet_flying, state.projectile) == (False, False, None)
    assert state.hurt_timer == 180 and state.death_timer == 0 and state.lives == 3


def test_a_pit_death_gives_the_flying_helmet_back(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.helmet_flying = True
    state.projectile = Projectile(x=300.0, y=50.0, vx=5.0, vy=0.0, facing=1)
    state.respawn()
    assert (state.helmet, state.helmet_flying, state.projectile) == (True, False, None)


# --- snapshot, determinism ----------------------------------------------------


def test_snapshot_round_trip_with_a_projectile_and_continuation(tmp_path: Path) -> None:
    def run(state, n):
        for _ in range(n):
            state.tick(IDLE)

    straight = _settled(tmp_path)
    _spawn_tick(straight)
    run(straight, 30)
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(straight).to_dict())))
    assert snap == capture(straight) and snap.projectile is not None
    run(straight, 60)

    resumed = _settled(tmp_path)
    resumed.helmet = False
    restore(resumed, snap)
    assert resumed.projectile is not None and resumed.helmet_flying
    run(resumed, 60)
    assert capture(resumed).to_dict() == capture(straight).to_dict()
    assert resumed.helmet is True


def test_snapshot_mid_throw_continues_identically(tmp_path: Path) -> None:
    # A ducking throw stays on the ground (the Snapshot does not carry the jump kind or
    # lockout, so a mid-hop restore would differ for reasons that are not this card's).
    duck = Input(down=True)
    straight = _settled(tmp_path)
    straight.tick(Input(down=True, throw=True))
    for _ in range(5):
        straight.tick(duck)
    snap = capture(straight)
    assert snap.throw_active and snap.throw_clip == "THR2"
    resumed = _settled(tmp_path)
    restore(resumed, snap)
    for state in (straight, resumed):
        for _ in range(40):
            state.tick(duck)
    assert capture(resumed).to_dict() == capture(straight).to_dict()
    assert straight.projectile is not None


def test_old_snapshots_load_with_defaults(tmp_path: Path) -> None:
    data = capture(_state(tmp_path)).to_dict()
    for key in (
        "helmet_flying",
        "spare_helmet",
        "weapon_select",
        "weapon_counts",
        "throw_active",
        "throw_clip",
        "throw_phase",
        "throw_released",
        "prev_throw",
        "projectile",
    ):
        del data[key]
    snap = Snapshot.from_dict(data)
    assert (snap.helmet_flying, snap.spare_helmet, snap.weapon_select) == (
        False,
        False,
        1,
    )
    assert snap.weapon_counts == (0,) * 6 and snap.projectile is None


def test_flight_is_deterministic(tmp_path: Path) -> None:
    runs = []
    for _ in range(2):
        state = _armed(tmp_path)
        _spawn_tick(state)
        for _ in range(40):
            state.tick(IDLE)
        runs.append(capture(state).to_dict())
    assert runs[0] == runs[1]


# --- report -------------------------------------------------------------------


def test_report_lines(tmp_path: Path) -> None:
    state = _armed(tmp_path)
    _spawn_tick(state)
    text = attack_report(state)
    assert "  attack at tick 11: helmet thrown, count 1 -> 0" in text
    assert (
        "hover omitted when no floor" in text
        and "Up-held variant not implemented" in text
    )
    assert helmet_report(state).splitlines()[0] == (
        "helmet: none at start (L1 holds no HELM; Pots = FL15d); spare 0; weapon 1; "
        "counts 0 0 0 0 0 0"
    )
    assert "final: helmet in flight" in helmet_report(state)


def test_slice_report_helmet_block_and_start_hook(tmp_path: Path) -> None:
    def script(tick: int, state) -> Input:
        return THROW if tick == 3 else IDLE

    default, _ = run_slice(
        tmp_path, world_path=_path(tmp_path), max_ticks=20, script=script
    )
    assert "helmet: none at start" in default.format()
    assert (
        "attacks: none in 20 ticks" in default.format()
    )  # no helmet: the throw is ignored
    armed, _ = run_slice(
        tmp_path,
        world_path=_path(tmp_path),
        max_ticks=30,
        script=script,
        start_helmet=True,
    )
    text = armed.format()
    assert "helmet: worn at start (--helmet QA hook until FL15d's Pots)" in text
    assert "attack at tick 14: helmet thrown, count 1 -> 0" in text
    assert "final: helmet in flight" in text
