"""LV-14a: ``Barrel`` against the known answers K1-K4 of docs/file-formats.md §2.57.h, its contact,
defeat, windows, ``Generator`` chain, draw and snapshot.  Synthetic fixtures only (no game bytes)."""

from __future__ import annotations

import pytest

from lomax_modern.anim_nmy import PLACEMENT_ROLES, placement_role
from lomax_modern.engine import barrel as bl
from lomax_modern.engine import new_game_state
from lomax_modern.engine.barrel import (
    EXPLODED,
    HOP,
    WALK,
    Barrel,
    init_barrel,
    triggered,
)
from lomax_modern.engine.bridge import Crossing
from lomax_modern.engine.contact import (
    HURT_BY_BARREL,
    HURT_BY_BARREL_BLAST,
    step_contact,
)
from lomax_modern.engine.entities import Henchlemming, Input
from lomax_modern.engine.hits import (
    apply_attack_sources,
    step_attack_hits,
    step_generators,
)
from lomax_modern.engine.lemming import POOL_SLOTS, FreedLemming
from lomax_modern.engine.render import Framebuffer
from lomax_modern.engine.sound import SND_DIEXPLOS, SND_EXPLOS1, SND_YIPPEE
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.fixtures.lv14a import (
    BOOM,
    FLOOR,
    FLOOR_ROW,
    awake,
    barrel,
    barrel_level,
    generator,
    place_hero,
    run,
    state_at,
)

FAR = 1400  # a hero who neither triggers nor touches anything


def _one(tmp_path, x=870, *, hero_x=FAR, **kw):
    """A level with one barrel at ``x`` that is awake, the camera on it, the hero at ``hero_x``."""
    state = state_at(barrel_level(tmp_path, [barrel(x)], **kw), hero_x, cam_x=max(0, x - 160))
    return state, awake(state, hero_x=hero_x)


def _exploded(tmp_path, x=870, *, hero_x=FAR):
    """The same barrel on the tick it explodes."""
    state, b = _one(tmp_path, x, hero_x=hero_x)
    b.state, b.vy16, b.detached = HOP, bl.HOP_VY16, True
    run(state, 80)
    assert b.state == EXPLODED
    return state, b


# --- K1: the init ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x", "speed"),
    [
        (870, 0xB000), (1816, 0x8000), (2115, 0x9800), (1154, 0x9000), (368, 0x8000),
        (4705, 0x8800), (2495, 0xB800), (3148, 0xA000),
    ],
)  # fmt: skip
def test_k1_speed_comes_from_x_and_the_hero_side_sets_the_direction(x, speed) -> None:
    b = Barrel(place_x=x, place_y=256)
    init_barrel(b, x)  # not smaller than the barrel's x: right
    assert (b.vx16, b.facing_left) == (speed, False)
    init_barrel(b, x - 1)
    assert (b.vx16, b.facing_left) == (-speed, True)
    assert (b.x16, b.y16, b.state, b.pos) == (x << 16, 256 << 16, WALK, 0)


# --- the walk ----------------------------------------------------------------------------------


def test_it_walks_at_its_speed_and_follows_the_floor(tmp_path) -> None:
    state, b = _one(tmp_path)
    b.y, b.y16 = FLOOR + 5, (FLOOR + 5) << 16  # vy = 0: any floor in reach is taken
    run(state, 32)
    assert (b.x, b.y, b.vx16) == (870 + 22, FLOOR, 0xB000)  # 32 * 0.6875 = 22


@pytest.mark.parametrize("gap", [None, FLOOR_ROW - 1, FLOOR_ROW + 1])
def test_it_turns_32_px_before_a_gap_or_a_16_px_step(tmp_path, gap) -> None:
    edge = 58  # the cell at x = 928
    state, b = _one(tmp_path, floor=lambda cx: gap if cx >= edge else FLOOR_ROW)
    xs = []
    for _ in range(80):
        run(state)
        xs.append(b.x)
    assert max(xs) == 928 - 32  # the third column reaches the edge at x = 896
    assert b.facing_left and b.vx16 == -0xB000


# --- K2: the trigger ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hero", "yes"),
    [
        ((950, 256), False), ((949, 256), True), ((790, 256), False), ((791, 256), True),
        ((870, 197), True), ((870, 196), False), ((870, 275), True), ((870, 276), False),
    ],
)  # fmt: skip
def test_k2_the_trigger_window(hero, yes) -> None:
    b = Barrel(place_x=870, place_y=256, x=870, y=256)
    assert triggered(b, *hero) is yes


def test_the_trigger_starts_the_hop_and_uses_the_placement_up(tmp_path) -> None:
    state, b = _one(tmp_path, hero_x=900)
    run(state)
    assert (b.state, b.vy16, b.pos, b.y, b.detached) == (HOP, -0x40000, 0, FLOOR, True)


def test_k2_no_trigger_while_the_hero_crosses_a_bridge(tmp_path) -> None:
    state, b = _one(tmp_path, hero_x=900)
    state.crossing = Crossing(0, 900, -2, True)
    run(state, 5)
    assert b.state == WALK
    state.crossing = None
    run(state)
    assert b.state == HOP


# --- K3: the hop, the fuse and the explosion ----------------------------------------------------


def test_k3_the_hop_rises_30_px_and_lands_on_update_31(tmp_path) -> None:
    state, b = _one(tmp_path)
    b.state, b.vy16, b.pos = HOP, bl.HOP_VY16, 0
    ys = []
    for _ in range(40):
        run(state)
        ys.append((b.y16 - (FLOOR << 16)) / 65536)
    want = {1: -3.75, 2: -7.25, 3: -10.5, 15: -30.0, 16: -30.0, 30: -3.75, 31: 0.0}
    assert {k: round(ys[k - 1], 2) for k in want} == want
    assert b.x == 870 and b.y == FLOOR  # no sideways motion, and it stays down


def test_k3_the_wrap_of_wait_explodes_on_update_80(tmp_path) -> None:
    state, b = _one(tmp_path)
    b.state, b.vy16, b.pos = HOP, bl.HOP_VY16, 0
    run(state, 79)
    assert b.living and b.explosion is None and b.box == (-8, -32, 8, -4)
    run(state)
    assert not b.living and (b.explosion.x, b.explosion.y) == (870, 236)
    left, top, right, bottom = b.blast_box
    assert (870 + left, 870 + right, 236 + top, 236 + bottom) == (832, 909, 195, 270)
    assert [(e.id, e.x, e.y) for e in state.sounds] == [(SND_EXPLOS1, 870, 236)]
    assert SND_EXPLOS1 == 0x0A and state.shake == 0
    run(state, 40)
    assert b.spawned
    run(state)  # ceil(15 * 256 / 94) = 41 updates of EINS
    assert not b.spawned and b.explosion is None


def test_the_blast_box_is_mirrored_with_the_barrel() -> None:
    b = Barrel(facing_left=True)
    assert b.blast_box == (-39, -41, 38, 34)
    assert b.box == (-8, -40, 9, -9)


def test_the_pieces_start_from_the_barrels_own_boom_and_move_at_once(tmp_path) -> None:
    _state, b = _exploded(tmp_path)
    assert len(b.pieces) == len(BOOM) and len(b.debris) == 8
    starts = []
    for (_s, dx, dy, *_r), (x, y, vx, vy) in zip(BOOM, b.pieces):
        starts.append(((x - vx) / 65536 - 870 - dx, (y - vy) / 65536 - 236 - dy))
        assert -0x20000 <= vx <= 0x1E000 and vy < 0
        assert (vy - 0x3000) % 5120 == 0  # the 0x1400 scale, gravity added once
    assert starts == [(0.0, 0.0)] * len(BOOM)  # one update has already run


def test_a_full_pool_makes_no_pieces_but_still_explodes(tmp_path) -> None:
    state, b = _one(tmp_path)
    state.freed = [FreedLemming(0, 0, 0, 0) for _ in range(POOL_SLOTS)]
    b.state, b.vy16 = HOP, bl.HOP_VY16
    run(state, 80)
    assert b.pieces == [] and b.explosion is not None


def test_the_blast_kills_no_enemy(tmp_path) -> None:
    state, b = _one(tmp_path)
    e = Henchlemming(0, 870, FLOOR, 0, x=870, y=FLOOR)
    e.spawned = True
    state.entities.enemies = [e]
    b.state, b.vy16 = HOP, bl.HOP_VY16
    run(state, 85)
    assert b.state == EXPLODED and e.spawned and not e.killed


# --- contact -----------------------------------------------------------------------------------


@pytest.mark.parametrize(("helmet", "hurt"), [(True, 180), (False, 1000)])
def test_touching_it_hurts(tmp_path, helmet, hurt) -> None:
    state, _b = _one(tmp_path)
    place_hero(state, 875)
    state.helmet = helmet
    step_contact(state)
    assert state.hurt_timer == hurt and "barrel 0" in state.contacts[-1]
    if not helmet:
        assert state.hurt_by == HURT_BY_BARREL
        for _ in range(60):
            state.tick(Input())
        assert any("(barrel contact)" in e for e in state.events)


@pytest.mark.parametrize(("gap", "hurt"), [(0, 180), (1, 0)])
def test_contact_boxes_are_closed(tmp_path, gap, hurt) -> None:
    state, b = _one(tmp_path)
    state.helmet = True
    place_hero(state, b.x + 8 + 9 + gap)  # barrel right 8, STA1 left -9
    state.player.facing = 1
    step_contact(state)
    assert state.hurt_timer == hurt


def test_landing_on_it_bounces_and_leaves_it_alone(tmp_path) -> None:
    state, b = _one(tmp_path)
    state.helmet = True
    place_hero(state, 870, FLOOR - 36, vy=6.0, ground=False)
    step_contact(state)
    assert state.hurt_timer == 0 and state.player.vy == -4.0
    assert "stomp bounce" in state.contacts[-1] and b.living and not b.killed


def test_a_spinning_hero_is_not_hurt_by_the_barrel_but_is_by_the_blast(tmp_path) -> None:
    state, _b = _one(tmp_path)
    place_hero(state, 870)
    state.helmet, state.spin_seen_by_targets = True, True
    step_contact(state)
    assert state.hurt_timer == 0
    state, _b = _exploded(tmp_path)
    place_hero(state, 870)
    state.helmet, state.spin_seen_by_targets = True, True
    step_contact(state)
    assert state.hurt_timer == 180 and "explosion" in state.contacts[-1]


def test_the_blast_hurts_for_ten_hero_ticks(tmp_path) -> None:
    state, _b = _exploded(tmp_path)
    place_hero(state, 870)
    hurt = []
    for _ in range(14):
        state.hurt_timer = state.death_timer = 0
        step_contact(state)
        hurt.append(state.death_timer == 300 and state.hurt_by == HURT_BY_BARREL_BLAST)
        state.player.on_ground = True
        run(state)
        place_hero(state, 870)
    assert hurt == [True] * 10 + [False] * 4


# --- K4: the defeat ----------------------------------------------------------------------------


@pytest.mark.parametrize(("x", "coins"), [(870, 0), (871, 1)])
@pytest.mark.parametrize("phase", [WALK, HOP])
def test_k4_a_spin_defeats_it_like_a_henchlemming(tmp_path, x, coins, phase) -> None:
    state, b = _one(tmp_path, x)
    b.state = phase
    place_hero(state, x)
    state.player.spin_air = True
    step_attack_hits(state)
    assert b.killed and not b.spawned
    assert (state.freed_lemmings, len(state.freed), len(state.entities.coins)) == (1, 1, coins)
    corpse = state.lemming_fx.corpses[0]
    assert (corpse.x, corpse.y) == (x, FLOOR - 10)
    assert [e.id for e in state.sounds] == [SND_DIEXPLOS, SND_YIPPEE]
    assert "barrel 0 by spin" in "\n".join(state.hit_log)
    place_hero(state, FAR)
    run(state, 12)
    assert not b.spawned  # never re-created


def test_a_bomb_marker_defeats_it_and_an_exploded_one_cannot_be_hit(tmp_path) -> None:
    state, b = _one(tmp_path)
    apply_attack_sources(state, [("bomb", (860, 200, 880, 260), 0.0)])
    assert b.killed
    state, b = _exploded(tmp_path)
    apply_attack_sources(state, [("bomb", (860, 200, 880, 260), 0.0)])
    assert not b.killed


# --- the windows -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("flags", "dx", "yes"),
    [(0, 80, True), (0, 81, False), (0x100, 160, True), (0x100, 161, False), (0x2000, 0, False)],
)
def test_the_spawn_window_is_the_flags_field(tmp_path, flags, dx, yes) -> None:
    x = 400
    level = barrel_level(tmp_path, [barrel(x, flags=flags)])
    state = state_at(level, FAR, cam_x=x + dx)
    run(state, 4)
    assert state.entities.barrels[0].spawned is yes


def test_a_released_barrel_starts_over_but_a_triggered_one_is_gone(tmp_path) -> None:
    for lit in (False, True):
        state, b = _one(tmp_path)
        run(state, 10)
        assert b.x > 870
        if lit:
            b.state, b.detached = HOP, True
        state.camera.cam_x = 0  # 870 > 0 + 320 + 160
        run(state, 3)
        assert b.released and not b.spawned
        state.camera.cam_x = 700
        run(state, 4)
        assert b.spawned is not lit
        if not lit:
            assert b.state == WALK and b.x - 870 in (-2, -1, 0, 1, 2)


def test_a_lost_life_brings_every_barrel_back(tmp_path) -> None:
    state, _b = _exploded(tmp_path)
    state.rebuild_level()
    b = state.entities.barrels[0]
    assert not b.gone and b.explosion is None and b.pieces == [] and (b.x, b.y) == (870, FLOOR)


# --- the Generator -----------------------------------------------------------------------------


def _chain(tmp_path, *, repeat=False):
    """Placements: 1 the Generator, 2 -> 3 its chain (flags 0xA000 and 0x2000, as in 5.0)."""
    level = barrel_level(
        tmp_path,
        [generator(600, 2, repeat=repeat), barrel(480, flags=0xA000, extra=3), barrel(704, flags=0x2000)],
    )
    state = state_at(level, 600, cam_x=440)
    run(state, 8)
    assert not any(b.spawned for b in state.entities.barrels)
    step_generators(state)
    return state


def test_a_generator_creates_the_whole_chain(tmp_path) -> None:
    state = _chain(tmp_path)
    a, b = state.entities.barrels
    assert a.spawned and b.spawned and (a.x, b.x) == (480, 704)
    assert (a.facing_left, b.facing_left) == (False, True)  # both walk toward the hero


def test_a_chain_is_released_together_once_all_are_outside(tmp_path) -> None:
    state = _chain(tmp_path)
    a, b = state.entities.barrels
    place_hero(state, FAR)
    state.camera.cam_x = 480 + 161 + 20  # a is outside (160, 110), b is not
    run(state, 6)
    assert a.spawned and b.spawned
    state.camera.cam_x = 1100
    run(state)
    assert not a.spawned and not b.spawned


@pytest.mark.parametrize("repeat", [False, True])
def test_only_a_repeating_generator_brings_a_released_barrel_back(tmp_path, repeat) -> None:
    state = _chain(tmp_path, repeat=repeat)
    a, b = state.entities.barrels
    a.detached = True
    state.camera.cam_x = 1100
    run(state)
    state.camera.cam_x = 440
    step_generators(state)
    assert not a.spawned  # used up: its node keeps the spawned bit
    assert b.spawned is repeat


# --- the level, the census class and the snapshot ----------------------------------------------


def test_the_level_builds_the_barrels_and_hides_the_placement(tmp_path) -> None:
    assert PLACEMENT_ROLES["Barr"] == "barrel" and placement_role("Barrel") == "barrel"
    level = barrel_level(tmp_path, [barrel(400), barrel(500, flags=0x2000)])
    report = level.placement_report
    assert not any(e.name == "Barrel" for e in report.missing)
    assert ("Barrel", 2) in [(name, count) for name, count, _why in report.hidden]
    art = level.barrel_art
    assert (len(art.walk.poses), len(art.wait.poses), len(art.boom.poses)) == (14, 17, 2)
    assert (art.walk.rate, art.wait.rate, art.eins.rate) == (88, 55, 94)
    assert (art.walk_box, art.wait_box) == ((-9, -40, 8, -9), (-8, -32, 8, -4))
    assert len(new_game_state(level).entities.barrels) == 2


def test_without_the_explosions_record_it_still_explodes(tmp_path) -> None:
    level = barrel_level(tmp_path, [barrel(870)], main=False)
    assert level.barrel_art.eins is None
    state = state_at(level, 900, cam_x=700)
    run(state, 90)
    bl.draw_barrel_blasts(Framebuffer(320, 240), state, _Pal, 700, 100)
    assert state.entities.barrels[0].state == EXPLODED


@pytest.mark.parametrize("ticks", [20, 60, 84, 90])
def test_a_snapshot_replays_the_same(tmp_path, ticks) -> None:
    """Walking, on the fuse, exploding, exploded with pieces and debris in the air."""
    level = barrel_level(tmp_path, [barrel(870), barrel(780, flags=0x2000)])
    state = state_at(level, 900)
    state.helmet = True
    for _ in range(ticks):
        state.tick(Input())
    snap = Snapshot.from_dict(capture(state).to_dict())
    assert snap.barrels == capture(state).barrels
    for _ in range(30):
        state.tick(Input())
    want = capture(state).to_dict()
    restore(state, snap)
    for _ in range(30):
        state.tick(Input())
    assert capture(state).to_dict() == want
    old = snap.to_dict()
    del old["barrels"]
    assert Snapshot.from_dict(old).barrels == ()


def test_the_report(tmp_path) -> None:
    state, _b = _one(tmp_path)
    assert bl.barrels_report(state).startswith("barrels: 1 placements, 1 awake, 0 triggered, 0")
    state.entities.barrels = []
    assert bl.barrels_report(state) == ""


# --- the draw: asymmetric layers, a slot each, both facings --------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def _drawn(state, *, front=False) -> dict[tuple[int, int], int]:
    """Every pixel drawn, relative to the barrel's own origin."""
    b = state.entities.barrels[0]
    fb = Framebuffer(120, 120)
    draw = bl.draw_barrel_blasts if front else bl.draw_barrels
    draw(fb, state, _Pal, b.x - 60, b.y - 60)
    return {
        (x - 60, y - 60): fb.pixel(x, y) for y in range(120) for x in range(120) if fb.pixel(x, y)
    }


def test_walk_poses_facing_right(tmp_path) -> None:
    state, b = _one(tmp_path)
    b.pos = 0  # WALK_A: slot 4, 3 x 2 at (-5, -9), keyframe bit 0x08 mirrors it in place
    assert _drawn(state) == {
        (-5, -9): 4003, (-4, -9): 4002, (-3, -9): 4001,
        (-5, -8): 4006, (-4, -8): 4005, (-3, -8): 4004,
    }  # fmt: skip
    b.pos = 1 << 8  # WALK_B: slot 5, 2 x 2 at (2, -7), index 0 transparent
    assert _drawn(state) == {(2, -7): 5007, (2, -6): 5008, (3, -6): 5009}


def test_walk_poses_facing_left_are_mirrored_about_the_origin(tmp_path) -> None:
    state, b = _one(tmp_path)
    b.facing_left, b.pos = True, 0  # dx' = 1 - 3 + 5 = 3, the pixels back in file order
    assert _drawn(state) == {
        (3, -9): 4001, (4, -9): 4002, (5, -9): 4003,
        (3, -8): 4004, (4, -8): 4005, (5, -8): 4006,
    }  # fmt: skip
    b.pos = 1 << 8  # dx' = 1 - 2 - 2 = -3
    assert _drawn(state) == {(-2, -7): 5007, (-3, -6): 5009, (-2, -6): 5008}


def test_wait_layers_paint_the_first_keyframe_on_top_with_their_slots(tmp_path) -> None:
    state, b = _one(tmp_path)
    b.state = HOP
    # the first keyframe (slot 7) covers the first pixel of the later one (slot 3)
    assert _drawn(state) == {(0, -6): 7011, (1, -6): 7012, (2, -6): 3022, (3, -6): 3023}
    b.facing_left = True
    assert _drawn(state) == {(0, -6): 7011, (-1, -6): 7012, (-2, -6): 3022, (-3, -6): 3023}


@pytest.mark.parametrize(
    ("left", "want"),
    [
        (False, {(-3, -2): 8041, (-2, -2): 8042, (-1, -2): 8043}),
        (True, {(3, -2): 8041, (2, -2): 8042, (1, -2): 8043}),
    ],
)
def test_the_explosion_is_mirrored_with_the_barrel(tmp_path, left, want) -> None:
    state, b = _exploded(tmp_path)
    b.facing_left, b.debris, b.pieces = left, [], []
    assert _drawn(state, front=True) == want
    assert _drawn(state) == {}  # the barrel itself is gone


def test_each_piece_is_its_own_keyframe_through_its_own_slot(tmp_path) -> None:
    state, b = _exploded(tmp_path)
    b.explosion, b.debris = None, []
    b.pieces = [[(b.x + 10) << 16, b.y << 16, 0, 0], [(b.x - 10) << 16, b.y << 16, 0, 0]]
    assert _drawn(state, front=True) == {
        (10, 0): 6031, (11, 0): 6032, (-10, 0): 2033, (-10, 1): 2034,
    }  # fmt: skip


def test_the_debris_uses_its_clips_slot(tmp_path) -> None:
    state, b = _exploded(tmp_path)
    b.explosion, b.pieces = None, []
    assert set(_drawn(state, front=True).values()) == {9051}
