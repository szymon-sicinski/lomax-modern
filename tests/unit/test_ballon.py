"""S0-13: the ``Ballon`` (docs/file-formats.md §2.42.c-e, known answers §2.42.i).  Synthetic only."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from lomax_modern.engine import Input, new_game_state
from lomax_modern.engine.ballon import (
    Balloon,
    Bomb,
    Explosion,
    chase,
    explode,
    make_balloon,
    step_ballons,
    step_explosion_contact,
    update_balloon,
    update_bomb,
    update_spawner,
)
from lomax_modern.engine.contact import HURT_BY_EXPLOSION, step_contact
from lomax_modern.engine.sound import SND_BOMBDROP, SND_EXPLOSION
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.fixtures.ballon import (
    Rand,
    ballon_art,
    floor_below,
    mini_state,
    spawner,
)
from tests.unit.test_contact import FLOOR_Y, _enemy, _hero, _state


def _drive(state, b, e, ticks: int) -> dict[int, tuple]:
    """Run ``update_balloon`` ``ticks`` times; per tick (x, y, vx, vy, s, depth, bombs)."""
    out = {}
    for k in range(1, ticks + 1):
        alive = update_balloon(state, b, e)
        out[k] = (e.x, e.y, e.vx16, e.vy16, e.s, e.depth, len(b.bombs), alive)
        if not alive:
            break
    return out


# --- the chase (0x413AB0) -----------------------------------------------------------------


def test_chase_snaps_to_d_and_moves() -> None:
    e = SimpleNamespace(x16=3740 << 16, y16=228 << 16, vx16=131072, vy16=-131072)
    chase(e, 3900, 199, 0x40000, 0x4000)
    # vx 2.0 -> 2.25; vy -2.0 moves toward d = -1.8125 but stops at d, not past it
    assert (e.vx16, e.vy16) == (147456, -118784)
    assert (e.x16 >> 16, e.y16 >> 16) == (3742, 226)


def test_chase_clamps_d_to_vmax_and_truncates_toward_zero() -> None:
    e = SimpleNamespace(x16=0, y16=100 << 16, vx16=0, vy16=0)
    chase(e, 5000, 100, 0x40000, 0x40000)  # d = 5000 * 4 -> clamped to +4.0, v steps by acc
    assert e.vx16 == 0x40000
    e = SimpleNamespace(x16=10 << 16, y16=0, vx16=0, vy16=0)
    chase(e, 7, 0, 0x40000, 0x1000)  # d = trunc(-3 * 4096 / 4) = -3072: toward 0, not floor
    assert e.vx16 == -0x1000 or e.vx16 == -3072
    assert e.vx16 == -3072  # |d| < acc: the velocity stops at d


# --- the balloon timeline (§2.42.i) -------------------------------------------------------


def test_balloon_creation() -> None:
    b = spawner()
    state = mini_state([b])
    e = make_balloon(state, b)
    assert (e.x, e.y, e.vx16, e.vy16, e.s, e.depth) == (
        3740,
        228,
        131072,
        -131072,
        500000,
        8,
    )


def test_balloon_known_answers_for_a_hero_standing_still() -> None:
    b = spawner()
    state = mini_state([b], rand=Rand(0))
    e = make_balloon(state, b)
    t = _drive(state, b, e, 316)
    assert t[1][:5] == (3742, 226, 147456, -118784, 503000)
    assert t[10][0] == 3773 and t[10][1] == 214 and t[10][4] == 530000
    assert t[40][:2] == (3874, 201)
    assert t[100][0] == 3900 and t[100][1] == 199 and t[100][4] == 800000
    depth = {k: v[5] for k, v in t.items()}
    assert depth[134] == 8 and depth[135] == 7
    assert depth[167] == 7 and depth[168] == 0
    assert depth[196] == 0 and depth[197] == 1
    assert depth[219] == 1 and depth[220] == 2
    assert depth[237] == 2 and depth[238] == 3
    assert t[167][6] == 0 and t[168][6] == 1  # the bomb is made in tick 168, once
    assert t[168][4] == 1_004_010
    assert t[316][7] is False and t[316][4] == 2_012_430  # released, s as in the document
    assert t[315][7] is True
    assert len(b.bombs) == 1


def test_the_leaving_phase_draws_one_rand_per_tick_and_aims_ahead_of_the_hero() -> None:
    b = spawner()
    rand = Rand(63)
    state = mini_state([b], rand=rand)
    e = make_balloon(state, b)
    _drive(state, b, e, 167)
    assert rand.draws == 0  # the approach draws none
    _drive(state, b, e, 3)
    assert rand.draws == 3
    # tx = hero x + 64 + (rand & 63): the balloon drifts toward x > hero x + 64
    far = Rand(0)
    s2 = mini_state([b], rand=far)
    e2 = make_balloon(s2, b)
    _drive(s2, spawner(), e2, 250)
    _drive(state, b, e, 80)
    assert e.x > e2.x  # a larger rand aims farther right


def test_bomb_creation_offset_vx_and_sound() -> None:
    b = spawner()
    state = mini_state([b])
    e = Balloon(3900 << 16, 199 << 16, vx16=0, vy16=0, s=1_001_000, depth=0)
    update_balloon(state, b, e)
    (bomb,) = b.bombs
    assert (bomb.x, bomb.y, bomb.vx16, bomb.vy16) == (3931, 210, 0, 0)
    assert state.sounds == [(SND_BOMBDROP, (3931, 210))]


def test_bomb_inherits_half_the_balloons_vx_before_the_chase() -> None:
    b = spawner()
    state = mini_state([b])
    e = Balloon(3900 << 16, 199 << 16, vx16=131072, vy16=0, s=1_001_000, depth=0)
    update_balloon(state, b, e)
    assert b.bombs[0].vx16 == 65536  # a hero walking 2 px/tick
    e = Balloon(3900 << 16, 199 << 16, vx16=-3, vy16=0, s=1_001_000, depth=0)
    b2 = spawner()
    update_balloon(state, b2, e)
    assert b2.bombs[0].vx16 == -1  # truncating


def test_the_hover_target_follows_the_hero_clip_box() -> None:
    """ty = hero y + (box top + bottom) / 2 - 80, the halving truncating toward 0."""
    b = spawner()
    state = mini_state([b])
    state.player.on_ground = False  # airborne clip: JMP1 (-11, -31, 11, -4): (-31 - 4) / 2 = -17
    state.player.jump_straight = True
    e = Balloon(3900 << 16, 0, vx16=0, vy16=0)
    update_balloon(state, b, e)
    # d = trunc((300 - 17 - 80 - 0) * 0.25 / 4) px/tick = 203 / 16 = 12.69 -> vy moves by acc
    assert e.vy16 == 0x4000


# --- the spawner (§2.42.c) ----------------------------------------------------------------


def test_spawner_makes_balloons_on_ticks_1_141_281() -> None:
    b = spawner()
    state = mini_state([b])
    made = []
    for k in range(1, 300):
        before = len(b.balloons)
        update_spawner(state, b)
        if len(b.balloons) > before:
            made.append(k)
    assert made == [1, 141, 281]


def test_spawner_window_and_restart() -> None:
    b = spawner()
    state = mini_state([b], tick=2)  # phase tick % 4 == field 2
    step_ballons(state)
    assert b.spawned and b.made == 1 and b.cnt == 140
    # camera x in [3220, 4220] keeps it; far outside it is released on its despawn phase
    state.camera.cam_x = 4221
    state.tick_count = 5  # the despawn phase of field 2 is tick % 3 == 2 [H]
    step_ballons(state)
    assert not b.spawned and b.released
    state.camera.cam_x = 3800
    state.tick_count = 6  # % 4 == 2
    step_ballons(state)
    assert b.spawned and b.made == 2 and b.cnt == 140  # a re-created spawner restarts at 0


def test_window_edges_for_field_two() -> None:
    from lomax_modern.engine.megaplatform import MEGA_MARGINS, _inside

    st = mini_state()
    for cam_x, inside in ((3220, True), (4220, True), (3219, False), (4221, False)):
        st.camera.cam_x = cam_x
        assert _inside(st, 3880, 255, MEGA_MARGINS[2]) is inside


# --- the bomb (§2.42.e) -------------------------------------------------------------------


def test_bomb_gravity_then_position() -> None:
    b = spawner()
    state = mini_state([b])
    bomb = Bomb(100 << 16, 50 << 16, 0x10000)
    update_bomb(state, b, bomb)
    assert bomb.vy16 == 0x2000  # vy first ...
    assert bomb.y16 == (50 << 16) + 0x2000  # ... then the position with the new vy
    assert bomb.x16 == (100 << 16) + 0x10000


def test_bomb_known_answer_floor_340() -> None:
    b = spawner()
    state = mini_state([b], floor=floor_below(340))
    bomb = Bomb(3931 << 16, 210 << 16, 0)
    b.bombs.append(bomb)
    updates = 0
    while True:
        updates += 1
        if not update_bomb(state, b, bomb):
            break
        assert updates < 100
    assert updates - 1 == 45  # 45 ticks after the creation tick (its first update)
    assert bomb.vy16 == 376832
    (ex,) = b.explosions
    assert (ex.x, ex.y) == (3931, 340)
    assert state.shake == 6
    assert [s for s, _ in state.sounds] == [SND_EXPLOSION]


def test_bomb_explodes_only_within_seven_pixels_under_the_floor() -> None:
    for depth, boom in ((7, True), (8, False)):
        b = spawner()
        state = mini_state([b], floor=lambda x, y, rows=4: (100, 0))
        bomb = Bomb(50 << 16, (100 + depth) << 16, 0, -0x2000)  # one tick of gravity -> vy 0
        assert update_bomb(state, b, bomb) is (not boom)
        assert bool(b.explosions) is boom


def test_bomb_without_floor_falls_on_and_is_released_by_its_window() -> None:
    b = spawner()
    state = mini_state([b], floor=lambda x, y, rows=4: None, tick=3)
    b.bombs.append(Bomb(3931 << 16, 210 << 16, 0))
    for k in range(90):
        state.tick_count = 3 + k
        step_ballons(state)
    assert b.bombs == [] and b.explosions == []  # fell out of the (80, 80) window


def test_a_bomb_made_by_the_pass_updates_in_its_creation_tick_and_an_explosion_next_tick() -> None:
    b = spawner(place_x=-9000)  # never awake
    state = mini_state([b], floor=floor_below(340))
    e = Balloon(3900 << 16, 199 << 16, vx16=0, vy16=0, s=1_001_000, depth=0)
    b.balloons.append(e)
    step_ballons(state)
    assert len(b.bombs) == 1 and b.bombs[0].age == 1  # updated at once
    b.bombs[0].y16, b.bombs[0].vy16 = 339 << 16, 0x40000  # next update crosses the floor
    state.tick_count += 1
    step_ballons(state)
    (ex,) = b.explosions
    assert ex.age == 0  # an explosion first updates on the tick after its creation


# --- the explosion ------------------------------------------------------------------------


def _with_art(state):
    state.level = replace(state.level, ballon_art=ballon_art())
    return state


def _ballon_state(tmp_path: Path):
    state = _with_art(_state(tmp_path))
    state.entities.ballons = [spawner(place_x=-9000)]
    return state


def test_the_explosion_hurts_for_exactly_ten_hero_ticks() -> None:
    b = spawner(place_x=-9000)
    state = mini_state([b])
    ex = explode(state, b, 300, 160, 0)
    seen = 0
    for k in range(20):
        if k:
            step_ballons(state)
        seen += ex.hurting
    assert seen == 10


def test_explosion_without_helmet_is_death(tmp_path: Path) -> None:
    state = _ballon_state(tmp_path)
    _hero(state, 300, FLOOR_Y, ground=True)
    state.helmet = False
    explode(state, state.entities.ballons[0], 300, FLOOR_Y, 0)
    step_explosion_contact(state)
    assert state.death_timer == 300 and state.hurt_by == HURT_BY_EXPLOSION
    assert any("balloon bomb" in c for c in state.contacts)


def test_explosion_with_helmet_loses_it_with_immunity_and_knockback(tmp_path: Path) -> None:
    state = _ballon_state(tmp_path)
    _hero(state, 300, FLOOR_Y, ground=True)
    state.helmet = True
    explode(state, state.entities.ballons[0], 320, FLOOR_Y, 0)  # to the hero's right
    step_explosion_contact(state)
    assert state.helmet is False and state.hurt_timer == 180 and state.death_timer == 0
    assert state.player.knockback_vx == -2.5  # away from the explosion's x
    # a hero already hurt is skipped: a second explosion changes nothing
    explode(state, state.entities.ballons[0], 300, FLOOR_Y, 0)
    step_explosion_contact(state)
    assert state.hurt_timer == 180 and state.death_timer == 0


def test_explosion_misses_a_hero_outside_its_box(tmp_path: Path) -> None:
    state = _ballon_state(tmp_path)
    _hero(state, 300, FLOOR_Y, ground=True)
    explode(state, state.entities.ballons[0], 300 + 31 + 9, FLOOR_Y, 0)  # -31 + 9 touches only
    step_explosion_contact(state)
    assert state.hurt_timer == 0 and state.death_timer == 0


def test_a_spinning_hero_is_hurt_by_the_explosion_but_not_by_a_henchlemming(
    tmp_path: Path,
) -> None:
    state = _ballon_state(tmp_path)
    _hero(state, 300, FLOOR_Y, ground=True)
    state.helmet = True
    state.spin_seen_by_targets = True
    _enemy(state, 300)
    step_contact(state)  # the regression: SPIN skips the Henchlemming contact loop
    assert state.hurt_timer == 0
    explode(state, state.entities.ballons[0], 300, FLOOR_Y - 400, 0)  # far above: no marker
    state.entities.ballons[0].explosions[-1].y = FLOOR_Y
    step_explosion_contact(state)
    assert state.hurt_timer == 180  # 0x200000: hurt even while spinning


def test_the_marker_hits_a_hittable_enemy_and_not_the_hero(tmp_path: Path) -> None:
    state = _ballon_state(tmp_path)
    _hero(state, 100, FLOOR_Y, ground=True)
    e = _enemy(state, 300)
    e.spawned = True
    far = _enemy(state, 500)
    far.spawned = True
    explode(state, state.entities.ballons[0], 300, FLOOR_Y, 0)
    assert e.killed and not far.killed
    assert any("by bomb" in line for line in state.hit_log)
    assert state.hurt_timer == 0 and state.death_timer == 0  # the hero is never marked
    assert state.shake == 6


def test_the_marker_runs_once_at_the_explosion(tmp_path: Path) -> None:
    state = _ballon_state(tmp_path)
    _hero(state, 100, FLOOR_Y, ground=True)
    explode(state, state.entities.ballons[0], 300, FLOOR_Y, 0)
    e = _enemy(state, 300)
    e.spawned = True
    for _ in range(3):
        step_ballons(state)
    assert not e.killed  # an enemy arriving later is not marked


def test_debris_is_eight_harmless_entities_from_its_own_stream() -> None:
    b = spawner(place_x=-9000)
    state = mini_state([b])
    game_rand = Rand(1)
    explode(state, b, 300, 160, 0)
    assert len(b.debris) == 8
    assert [d.kind for d in b.debris] == [0, 1, 0, 1, 0, 1, 0, 1]
    assert all(abs((d.x16 >> 16) - 300) <= 15 and d.vy16 < 0 for d in b.debris)
    assert game_rand.draws == 0 and state.ballon_rand.draws == 0  # the other streams untouched
    for _ in range(80):
        step_ballons(state)
    assert b.debris == []


# --- snapshot -----------------------------------------------------------------------------


def test_snapshot_round_trip_and_old_saves(tmp_path: Path) -> None:
    state = _ballon_state(tmp_path)
    b = state.entities.ballons[0]
    b.balloons.append(Balloon(1 << 16, 2 << 16, 3, 4, 600000, 7, True, 9))
    b.bombs.append(Bomb(1, 2, 3, 4, 5))
    b.explosions.append(Explosion(5, 6, 7, 8, 9))
    snap = capture(state)
    assert snap.ballons and snap.ballon_rngs
    back = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert back.ballons == snap.ballons and back.ballon_rngs == snap.ballon_rngs
    old = snap.to_dict()
    del old["ballons"], old["ballon_rngs"]
    assert Snapshot.from_dict(old).ballons == ()
    restore(state, Snapshot.from_dict(old))
    state.tick(Input())  # still runs


def test_a_level_without_a_ball_placement_has_no_spawner(tmp_path: Path) -> None:
    state = new_game_state(_state(tmp_path).level)
    assert state.entities.ballons == []
    state.tick(Input())
