"""FL15: Henchlemming contact with the hero (docs/file-formats.md §2.13.g).

Synthetic levels and enemies only.  Constants are asserted by behaviour (the
numbers the engine produces), not by re-reading the module constants.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine.contact import (
    boxes_overlap,
    contact_report,
    enemy_box,
    hero_box,
    step_contact,
)
from lomax_modern.engine.enemies import init_enemy
from lomax_modern.engine.entities import Henchlemming
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 40, 15, 10
FLOOR_Y = FLOOR_ROW * 16  # 160
START_FEET_Y = FLOOR_Y - 24  # the hero starts in the air and lands in a few ticks


def _wld(cells, entries):
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in ("Start", "Henchlemming")], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    return build_container(chunks, endian=">")


def _path(tmp_path: Path) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    path = tmp_path / "TEST.WLD"
    # Start placement 40 px below the feet (the hero's feet start at x=64).
    path.write_bytes(_wld(cells, [(0, 64, START_FEET_Y + 40, 0, (1,), None)]))
    return path


def _state(tmp_path: Path):
    state = new_game_state(load_level(_path(tmp_path)))
    for _ in range(30):
        state.tick(Input())
        if state.player.on_ground:
            break
    assert state.player.on_ground
    state.tick_count = 0
    return state


def _enemy(state, x, y=FLOOR_Y, *, clip="STAY", facing_left=False) -> Henchlemming:
    e = Henchlemming(len(state.entities.enemies), x, y, 0, x=x, y=y)
    init_enemy(e)
    e.rest = 10**9  # parked: stays in STAY, draws no hop
    e.clip, e.facing_left = clip, facing_left
    state.entities.enemies.append(e)
    return e


def _hero(state, feet_x, feet_y, *, vy=0.0, vx=0.0, ground=False, facing=1) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width // 2, float(feet_y - p.height)
    p.vx, p.vy, p.on_ground, p.facing = vx, vy, ground, facing
    p.jump_straight = True  # airborne clip JMP1: box bottom -4


def _park(e, x, y) -> None:
    e.x, e.y = x, y


def _tick_n(state, n, inp=None):
    for _ in range(n):
        state.tick(inp or Input())


# --- boxes ----------------------------------------------------------------


def test_hero_boxes_per_clip_and_fallback() -> None:
    assert hero_box("STA1", 1) == (-9, -41, 9, -1)
    assert hero_box("WALK", 1) == (-9, -42, 9, -1)
    assert hero_box("JMP1", 1) == (-11, -31, 11, -4)
    assert hero_box("JMP2", 1) == (-10, -33, 12, -2)
    assert hero_box("DUCK", 1) == (-11, -19, 15, -1)
    assert hero_box("FLO1", 1) == hero_box("STA1", 1)  # unread clips fall back [H]
    assert hero_box("OUCH", -1) == hero_box("STA1", -1)


def test_hero_box_mirrors_when_facing_left() -> None:
    assert hero_box("DUCK", -1) == (-15, -19, 11, -1)
    assert hero_box("JMP2", -1) == (-12, -33, 10, -2)


def test_enemy_boxes_and_mirror(tmp_path: Path) -> None:
    state = _state(tmp_path)
    e = _enemy(state, 300, clip="STAY")
    assert enemy_box(e) == (-9, -24, 9, -3)
    e.clip = "JUMP"
    assert enemy_box(e) == (-10, -31, 10, -7)
    e.facing_left = True
    assert enemy_box(e) == (-10, -31, 10, -7)  # symmetric


@pytest.mark.parametrize(
    ("dx", "hit"),
    [(0, True), (17, True), (18, False), (-17, True), (-18, False)],
)
def test_overlap_edges_horizontal(dx, hit) -> None:
    a = (-9, -24, 9, -3)  # 18 wide: dx 17 overlaps by 1, dx 18 only touches
    assert boxes_overlap(a, (100, 100), a, (100 + dx, 100)) is hit


@pytest.mark.parametrize(
    ("dy", "hit"), [(0, True), (20, True), (21, False), (-20, True), (-21, False)]
)
def test_overlap_edges_vertical(dy, hit) -> None:
    a = (-9, -24, 9, -3)  # 21 tall
    assert boxes_overlap(a, (0, 100), a, (0, 100 + dy)) is hit


# --- which enemies count ----------------------------------------------------


def test_unspawned_and_static_fallback_enemies_are_ignored(tmp_path: Path) -> None:
    state = _state(tmp_path)
    feet_x = int(state.player.centre_x)
    ghost = _enemy(state, feet_x)
    ghost.spawned = False
    static = _enemy(state, feet_x)
    static.static_fallback = True
    step_contact(state)
    assert state.contacts == [] and state.death_timer == 0 and state.lives == 3


def test_side_contact_on_the_ground_is_not_a_stomp(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _enemy(state, int(state.player.centre_x) + 6)
    step_contact(state)
    assert state.contacts == ["contact at tick 0: henchlemming 0, effect death (no helmet)"]


def test_no_contact_when_boxes_do_not_overlap(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _enemy(state, int(state.player.centre_x) + 40)
    step_contact(state)
    assert state.contacts == []


# --- stomp ------------------------------------------------------------------


def _stomp_setup(tmp_path, *, feet_y, vy, ground=False, vx=0.0, facing=1):
    state = _state(tmp_path)
    e = _enemy(state, 64)  # STAY: top at y 136
    _hero(state, 64, feet_y, vy=vy, vx=vx, ground=ground, facing=facing)
    return state, e


def test_stomp_needs_last_tick_bottom_at_or_above_the_enemy_top(tmp_path: Path) -> None:
    # JMP1 box bottom -4; enemy top 136: previous feet <= 140.  feet 141, vy 1.0 -> 140.
    state, _ = _stomp_setup(tmp_path, feet_y=141, vy=1.0)
    step_contact(state)
    assert state.contacts[-1].endswith("effect stomp bounce")
    assert state.death_timer == 0 and state.hurt_timer == 0

    state, _ = _stomp_setup(tmp_path, feet_y=141, vy=0.9)  # previous 140.1: too low
    step_contact(state)
    assert state.contacts[-1].endswith("effect death (no helmet)")

    state, _ = _stomp_setup(tmp_path, feet_y=142, vy=1.0)  # previous 141
    step_contact(state)
    assert state.contacts[-1].endswith("effect death (no helmet)")


def test_stomp_uses_the_jmp2_box_when_the_jump_is_moving(tmp_path: Path) -> None:
    state, _ = _stomp_setup(tmp_path, feet_y=139, vy=1.0)
    state.player.jump_straight = False  # JMP2 bottom -2: previous feet <= 138
    step_contact(state)
    assert state.contacts[-1].endswith("effect stomp bounce")


def test_unread_clip_uses_the_sta1_box_for_the_stomp(tmp_path: Path) -> None:
    # vy 3.0 is a fast fall (FLO1 -> STA1 box, bottom -1): previous feet <= 137.
    state, _ = _stomp_setup(tmp_path, feet_y=140, vy=3.0)
    assert select_clip(state.player)[0] == "FLO1"
    step_contact(state)
    assert state.contacts[-1].endswith("effect stomp bounce")


@pytest.mark.parametrize(("vy", "ground"), [(-1.0, False), (1.0, True), (0.0, False)])
def test_no_stomp_when_rising_landed_or_level(tmp_path: Path, vy, ground) -> None:
    state, _ = _stomp_setup(tmp_path, feet_y=141, vy=vy, ground=ground)
    step_contact(state)
    assert state.contacts[-1].endswith("effect death (no helmet)")


def test_stomp_effect_values_and_enemy_unchanged(tmp_path: Path) -> None:
    state, e = _stomp_setup(tmp_path, feet_y=141, vy=1.0, vx=0.0, facing=-1)
    p = state.player
    p.jump_hold, p.jump_lockout = 77, 9
    y_before = p.y
    before = (e.x, e.y, e.clip, e.spawned, e.hops, e.x16, e.y16, e.rest)
    step_contact(state)
    assert p.vy == -4.0
    assert p.y == y_before - 1.0 - 8  # previous y (y - vy) minus 8
    assert p.vx == -2.0  # |vx| < 2.0 -> +-2.0 by facing
    assert (p.jump_hold, p.jump_lockout, p.on_ground) == (0, 0, False)
    assert (e.x, e.y, e.clip, e.spawned, e.hops, e.x16, e.y16, e.rest) == before


def test_stomp_keeps_a_faster_vx(tmp_path: Path) -> None:
    state, _ = _stomp_setup(tmp_path, feet_y=141, vy=1.0, vx=2.5, facing=1)
    step_contact(state)
    assert state.player.vx == 2.5
    state, _ = _stomp_setup(tmp_path, feet_y=141, vy=1.0, vx=0.0, facing=1)
    step_contact(state)
    assert state.player.vx == 2.0


def test_stomp_is_only_a_bounce_no_life_no_kill(tmp_path: Path) -> None:
    state, e = _stomp_setup(tmp_path, feet_y=141, vy=1.0)
    step_contact(state)
    assert (state.lives, state.hurt_timer, state.death_timer) == (3, 0, 0)
    assert e.spawned and state.player.hurt_clip == ""


# --- death ---------------------------------------------------------------------


def _side_hit(tmp_path: Path, *, enemy_dx: int = 6, lives: int = 3):
    state = _state(tmp_path)
    state.lives = lives
    e = _enemy(state, int(state.player.centre_x) + enemy_dx)
    state.tick(Input())  # hit tick: tick_count 0 during the tick
    assert state.death_timer == 300
    return state, e


def test_death_sets_the_timers_and_clip(tmp_path: Path) -> None:
    state, _ = _side_hit(tmp_path)
    p = state.player
    assert (state.hurt_timer, state.death_timer) == (1000, 300)
    assert (p.vy, p.on_ground, p.hurt_clip) == (-4.0, False, "OHNO")
    assert select_clip(p) == ("OHNO", 0)
    assert state.contacts == ["contact at tick 0: henchlemming 0, effect death (no helmet)"]
    assert state.lives == 3 and not state.helmet


def test_knockback_sign_both_ways(tmp_path: Path) -> None:
    state, _ = _side_hit(tmp_path, enemy_dx=6)  # enemy right of the hero
    assert state.player.knockback_vx == -2.5
    x0 = state.player.x
    state.tick(Input(right=True))  # input ignored while dying
    assert state.player.x == x0 - 2.5
    state, _ = _side_hit(tmp_path, enemy_dx=-6)  # enemy left of the hero
    assert state.player.knockback_vx == 2.5


def test_dying_physics_gravity_and_no_terrain_collision(tmp_path: Path) -> None:
    state, _ = _side_hit(tmp_path)
    p = state.player
    y0 = p.y
    state.tick(Input())
    assert p.vy == -3.875 and p.y == y0 - 3.875
    state.tick(Input())
    assert p.vy == -3.75 and p.y == y0 - 3.875 - 3.75
    # Terminal speed 6.0, and the floor does not stop the falling body.
    p.vy, p.y = 5.9, float(FLOOR_Y - 14 - 2)
    state.tick(Input())
    assert p.vy == 6.0 and p.y == FLOOR_Y - 14 - 2 + 6.0 and not p.on_ground


def test_life_is_lost_exactly_50_ticks_after_the_hit(tmp_path: Path) -> None:
    state, e = _side_hit(tmp_path)
    _park(e, 300, FLOOR_Y)
    _tick_n(state, 49)
    assert state.lives == 3 and state.events == []
    state.tick(Input())
    assert state.lives == 2
    assert state.events == [
        "life lost at tick 50: lives 3 -> 2, respawn (64, 136) (henchlemming 0 contact)"
    ]
    frozen = (state.player.x, state.player.y)
    assert (state.player.vx, state.player.vy) == (0.0, 0.0)
    _tick_n(state, 30)
    assert (state.player.x, state.player.y) == frozen  # the body stays frozen
    assert state.lives == 2


def test_respawn_exactly_214_ticks_after_the_hit(tmp_path: Path) -> None:
    state, e = _side_hit(tmp_path)
    _park(e, 300, FLOOR_Y)
    _tick_n(state, 213)
    # FL35 (§2.22.a): OHNO stops at the burst (tick 50); the hero stays hidden till here.
    assert state.death_timer == 87 and state.player.hurt_clip == ""
    assert state.player.hidden and state.death_burst is not None
    state.tick(Input())
    p = state.player
    assert not p.hidden and state.death_burst is None
    assert state.death_timer == 0 and state.hurt_timer == 0
    assert (p.hurt_clip, p.knockback_vx, p.vx, p.vy) == ("", 0.0, 0.0, 0.0)
    assert (p.x + p.width / 2, p.y + p.height) == (64, START_FEET_Y)  # the Start respawn
    assert state.lives == 2 and not state.game_over
    assert len(state.events) == 1  # no second life lost


def test_enemies_are_rebuilt_on_respawn(tmp_path: Path) -> None:
    state, e = _side_hit(tmp_path)
    _park(e, 300, FLOOR_Y)
    _tick_n(state, 213)
    assert state.entities.enemies == [e]
    state.tick(Input())
    assert state.entities.enemies == []  # the level has no Henc placement


def test_game_over_at_zero_lives_150_ticks_after_the_hit(tmp_path: Path) -> None:
    state, e = _side_hit(tmp_path, lives=1)
    _park(e, 300, FLOOR_Y)
    _tick_n(state, 50)
    assert state.lives == 0 and not state.game_over
    _tick_n(state, 99)  # tick 149 after the hit
    assert not state.game_over
    state.tick(Input())
    assert state.game_over
    assert state.events == [
        "life lost at tick 50: lives 1 -> 0, respawn (64, 136) (henchlemming 0 contact)",
        "game over at tick 150",
    ]
    ticks = state.tick_count
    state.tick(Input())
    assert state.tick_count == ticks + 1 and len(state.events) == 2


def test_no_contact_while_dying(tmp_path: Path) -> None:
    state, e = _side_hit(tmp_path)
    for _ in range(100):
        p = state.player
        _park(e, int(p.centre_x), int(p.y + p.height))
        state.tick(Input())
    assert len(state.contacts) == 1 and state.lives == 2
    state.death_timer = 0  # hurt_timer is still non-zero: a direct call is skipped
    step_contact(state)
    assert len(state.contacts) == 1


@pytest.mark.parametrize("flag", ["game_over", "complete"])
def test_no_contact_after_game_over_or_complete(tmp_path: Path, flag) -> None:
    state = _state(tmp_path)
    _enemy(state, int(state.player.centre_x))
    setattr(state, flag, True)
    step_contact(state)
    assert state.contacts == []


def test_pit_rule_is_suppressed_while_dying(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.player.y = float(state.camera.cam_y + 330 - state.player.height)  # past the line
    state.death_timer = 120
    state._check_fail()
    assert state.lives == 3 and state.events == []
    state.death_timer = 0
    state._check_fail()
    assert state.death_timer == 300 and state.lives == 3  # FIX-T: the death sequence starts


# --- helmet --------------------------------------------------------------------


def _helmet_hit(tmp_path: Path):
    state = _state(tmp_path)
    state.helmet = True
    e = _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input(right=True))  # the hit tick
    return state, e


def test_helmet_is_lost_instead_of_a_life(tmp_path: Path) -> None:
    state, _ = _helmet_hit(tmp_path)
    p = state.player
    assert state.helmet is False
    assert (state.hurt_timer, state.death_timer, state.lives) == (180, 0, 3)
    assert (p.vy, p.on_ground, p.hurt_clip, p.knockback_vx) == (-5.0, False, "OUCH", -2.5)
    assert select_clip(p) == ("OUCH", 0)
    assert state.contacts == [
        "contact at tick 0: henchlemming 0, effect helmet lost, 180-tick hurt window"
    ]


def test_helmet_window_clears_input_and_blocks_a_second_hit(tmp_path: Path) -> None:
    state, e = _helmet_hit(tmp_path)
    x0 = state.player.x
    state.tick(Input(right=True, jump=True))  # cleared: knockback only
    assert state.player.vx == -2.5 and state.player.x == x0 - 2.5
    assert state.hurt_timer == 179
    for _ in range(179):
        p = state.player
        _park(e, int(p.centre_x), int(p.y + p.height))  # overlapping every tick
        state.tick(Input(right=True))
    assert state.hurt_timer == 0 and state.lives == 3 and state.death_timer == 0
    assert state.player.hurt_clip == "" and state.player.knockback_vx == 0.0
    assert len(state.contacts) == 1
    assert select_clip(state.player)[0] != "OUCH"
    # the window is over: the next overlap is a death (no helmet any more)
    p = state.player
    _park(e, int(p.centre_x), int(p.y + p.height))
    state.tick(Input())
    assert state.contacts[-1] == "contact at tick 181: henchlemming 0, effect death (no helmet)"


def test_hurt_clip_advances_at_its_rate(tmp_path: Path) -> None:
    state, _ = _helmet_hit(tmp_path)
    _tick_n(state, 8)
    assert state.player.hurt_phase == 8 * 34
    assert select_clip(state.player) == ("OUCH", (8 * 34) >> 8)
    state, _ = _side_hit(tmp_path)
    _tick_n(state, 4)
    assert state.player.hurt_phase == 4 * 76


def test_knockback_clears_on_landing(tmp_path: Path) -> None:
    state, _ = _helmet_hit(tmp_path)
    for _ in range(120):
        state.tick(Input())
        if state.player.on_ground:
            break
    assert state.player.on_ground and state.player.knockback_vx == 0.0
    assert state.hurt_timer < 0  # landing negates the window (§2.27): no longer pushed


# --- determinism, snapshot, report -----------------------------------------------


def _scenario(tmp_path: Path):
    state = _state(tmp_path)
    e = _enemy(state, int(state.player.centre_x) + 6)
    for t in range(230):
        if t == 60:
            _park(e, 300, FLOOR_Y)
        state.tick(Input())
    return state


def test_same_run_twice_gives_equal_snapshots(tmp_path: Path) -> None:
    a, b = _scenario(tmp_path), _scenario(tmp_path)
    assert capture(a) == capture(b)
    assert a.events == b.events and a.contacts == b.contacts
    assert len(a.contacts) == 1 and a.lives == 2


def test_snapshot_round_trips_the_contact_fields(tmp_path: Path) -> None:
    state, _ = _side_hit(tmp_path)
    state.tick(Input())
    snap = capture(state)
    assert (snap.helmet, snap.hurt_timer, snap.death_timer) == (False, 1000, 299)
    assert (snap.hurt_clip, snap.hurt_phase, snap.knockback_vx) == ("OHNO", 76, -2.5)
    assert snap.hurt_by == 0
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again == snap
    fresh = _state(tmp_path)
    restore(fresh, again)
    # The level has no Henchlemming placement, so the manual enemy is not restored.
    assert capture(fresh) == replace(snap, enemies=())
    assert fresh.player.hurt_clip == "OHNO" and fresh.death_timer == 299
    state.helmet = True
    assert capture(state).helmet is True


def test_old_snapshot_dicts_load_with_contact_defaults(tmp_path: Path) -> None:
    data = capture(_state(tmp_path)).to_dict()
    for key in (
        "helmet", "hurt_timer", "death_timer", "hurt_clip", "hurt_phase",
        "knockback_vx", "hurt_by",
    ):
        del data[key]
    snap = Snapshot.from_dict(data)
    assert (snap.helmet, snap.hurt_timer, snap.death_timer, snap.hurt_clip) == (False, 0, 0, "")
    assert (snap.hurt_phase, snap.knockback_vx, snap.hurt_by) == (0, 0.0, -1)


def test_report_without_contacts(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick_count = 12
    text = contact_report(state)
    assert text.splitlines()[0] == "contacts: none in 12 ticks"
    assert "contact rules: box overlap -> stomp (bounce, enemy unharmed)" in text
    assert "kill by hero attack = FL15d" in text
    assert "stomp effect PLO2 not drawn [H]" in text


def test_report_lists_every_contact(tmp_path: Path) -> None:
    state, _ = _side_hit(tmp_path)
    text = contact_report(state)
    assert text.splitlines()[0] == "contacts: 1"
    assert "  contact at tick 0: henchlemming 0, effect death (no helmet)" in text


def test_slice_report_prints_the_contacts_block(tmp_path: Path) -> None:
    report, _ = run_slice(tmp_path, world_path=_path(tmp_path), max_ticks=5)
    text = report.format()
    assert "contacts: none in 5 ticks" in text
    assert "contact rules:" in text
