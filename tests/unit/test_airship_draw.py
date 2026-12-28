"""LV-31: the Airship's art (palette slot and mirror of every layer of every pose), its draw buckets,
the wide view, the snapshot and the report.  Synthetic fixtures only: the pixels are made up and
asymmetric, every layer has its own palette slot."""

from __future__ import annotations

from dataclasses import replace

import json

import pytest

from lomax_modern.engine import airship as ak
from lomax_modern.engine.airship import BEHIND, BELOW, FRONT, BIG, BOSS, Bomb, Child
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer
from tests.fixtures.lv31 import airship_level, airship_state, run, started
from tests.unit.test_airship import Stub


class Pal:
    """One word per (slot, index): identifies the palette a pixel went through."""

    def __init__(self, slot):
        self.slot = slot

    def word(self, i):
        return (self.slot or 0) * 1000 + i


@pytest.fixture
def level(tmp_path):
    return airship_level(tmp_path)


def pixels(fb, ox: int, oy: int) -> dict[tuple[int, int], int]:
    return {
        (x - ox, y - oy): fb.pixel(x, y)
        for y in range(fb.height)
        for x in range(fb.width)
        if fb.pixel(x, y)
    }


def draw(state, bucket, origin=(150, 150), size=(300, 300)) -> dict[tuple[int, int], int]:
    """Every pixel of a bucket, relative to ``origin`` (the camera is put so that world (0, 0)
    lands there)."""
    fb = Framebuffer(*size)
    ox, oy = origin
    ak.draw_airship(fb, state, Pal, -ox, -oy, bucket)
    return pixels(fb, ox, oy)


# --- the resolver keeps the slot and the mirror of every layer of every pose ----------------------


def layer(pose, i):
    sp = pose[i]
    return (sp.dx, sp.dy, sp.width, sp.height, sp.palette_slot, tuple(sp.indices))


def test_boss_layers_are_in_paint_order_with_slot_and_mirror_and_drop_the_events(level) -> None:
    (pose,) = level.airship_art.boss.poses
    assert len(pose) == 4  # the three step-0 events are not layers
    assert layer(pose, 3) == (-6, -8, 3, 2, 2, (3, 2, 1, 6, 5, 4))  # 0x08: columns reversed
    assert layer(pose, 2) == (2, -9, 2, 2, 3, (9, 10, 7, 8))  # 0x10: rows reversed
    assert layer(pose, 1) == (-3, 1, 2, 1, 4, (12, 11))  # 0x18: both
    assert layer(pose, 0) == (4, 0, 1, 2, 5, (13, 14))  # none


def test_bomb_poses(level) -> None:
    p0, p1 = level.airship_art.bomb.poses
    assert layer(p0, 0) == (-1, -3, 2, 2, 6, (16, 15, 18, 17)) and len(p0) == 1
    assert layer(p1, 0) == (0, -4, 2, 2, 7, (19, 20, 21, 0)) and len(p1) == 1  # its events dropped


def test_big_obstacle_spikes_and_tail_poses(level) -> None:
    art = level.airship_art
    (big,) = art.big.poses
    assert layer(big, 1) == (-3, -3, 2, 2, 9, (30, 31, 28, 29))  # the first keyframe: on top
    assert layer(big, 0) == (-4, -2, 3, 2, 8, (22, 23, 24, 25, 26, 27))
    (boom,) = art.obstacle.poses
    assert layer(boom, 1) == (-5, -9, 2, 2, 4, (61, 60, 63, 62)) and layer(boom, 0)[4] == 5
    o0, o1 = art.spikes.poses
    assert layer(o0, 0) == (-4, -3, 3, 1, 6, (72, 71, 70))
    assert layer(o1, 0) == (-4, -3, 3, 1, 7, (73, 74, 75))
    assert [layer(p, 0)[4:] for p in art.tail.poses] == [(2, (40, 50)), (3, (41, 51)), (4, (42, 52))]
    assert art.tail.rate == 128 and art.spikes.rate == 100


def test_the_by_name_records_and_main_are_optional(tmp_path) -> None:
    bare = airship_level(tmp_path, extras=False, main=False)
    art = bare.airship_art
    assert (art.obstacle, art.spikes, art.eins) == (None, None, None) and art.deb == (None, None)
    state, a = started(bare)
    a.children += [Child(ak.OBSTACLE, 100, 216), Child(ak.ENDSPIKES, 120, 224)]
    assert draw(state, BEHIND) == {}  # nothing is invented where a clip did not resolve


# --- the draw: every layer, its slot, its mirror --------------------------------------------------

BOSS_PIXELS = {
    (-6, -8): 2003, (-5, -8): 2002, (-4, -8): 2001, (-6, -7): 2006, (-5, -7): 2005, (-4, -7): 2004,
    (2, -9): 3009, (3, -9): 3010, (2, -8): 3007, (3, -8): 3008,
    (-3, 1): 4012, (-2, 1): 4011,
    (4, 0): 5013, (4, 1): 5014,
}  # fmt: skip


def test_the_boss_is_drawn_below_the_tiles_layer_by_layer(level) -> None:
    state, a = started(level)
    a.x16, a.y16, a.distance = 0, 0, 1000
    assert draw(state, BELOW) == BOSS_PIXELS  # no event keyframe drew anything
    assert draw(state, BEHIND) == {} and draw(state, FRONT) == {}


def test_a_boss_layer_in_the_vent_mask_is_not_drawn(level) -> None:
    """[V §2.6.2 d] the blit skips a keyframe whose bit ``flags & 7`` is set in ``+0x70``: the
    ``BOSS``'s holes, painted over the balloon, show only once a hit has cleared their bit."""
    art = level.airship_art
    (pose,) = art.boss.poses
    hole = replace(pose[-1], flags=pose[-1].flags | 1)  # slot 1: keyframe 0 of the fixture
    boss = replace(art.boss, poses=((*pose[:-1], hole),))
    state, a = started(level)
    state.level = replace(level, airship_art=replace(art, boss=boss))
    a.x16, a.y16, a.distance = 0, 0, 1000
    a.vent_mask = 0x0E  # no hit yet
    assert draw(state, BELOW) == {k: v for k, v in BOSS_PIXELS.items() if v // 1000 != 2}
    a.vent_mask = 0x0C  # one hit: slot 1 is open
    assert draw(state, BELOW) == BOSS_PIXELS


def test_the_boss_is_scaled_about_its_origin_by_the_distance_word(level) -> None:
    state, a = started(level)
    a.x16, a.y16, a.distance = 0, 0, 2000
    got = draw(state, BELOW)
    assert got[(8, 0)] == got[(9, 1)] == 5013 and got[(8, 2)] == got[(9, 3)] == 5014
    assert (10, 0) not in got and len(got) == 4 * len(BOSS_PIXELS)
    a.distance = 500  # half size: 1 of every 2 source pixels survives (nearest neighbour)
    assert len(draw(state, BELOW)) < len(BOSS_PIXELS)


def test_the_boss_is_not_drawn_in_the_big_form_nor_before_it_exists(level) -> None:
    state, a = started(level)
    a.x16, a.y16 = 0, 0
    ak.start_form(state, a)  # BIG
    assert a.form == BIG and draw(state, BELOW) == {}
    state2 = airship_state(level)
    assert draw(state2, BELOW) == {}  # not spawned yet


def test_a_bomb_draws_pose_0_through_its_slot_mirrored_by_its_keyframe(level) -> None:
    state, a = started(level)
    a.bombs.append(Bomb(0, 0, 0, 0, size=1000))
    assert draw(state, FRONT) == {(-1, -3): 6016, (0, -3): 6015, (-1, -2): 6018, (0, -2): 6017}
    assert draw(state, BELOW) == {}  # size 1000 and more: layer 2, in front of the hero
    a.bombs[0].size = 500  # layer 18: below the tiles, half scale
    assert draw(state, FRONT) == {} and set(draw(state, BELOW).values()) <= {6015, 6016, 6017, 6018}
    assert draw(state, BELOW)


def test_the_smoke_advances_its_poses_through_their_own_slots(level) -> None:
    state, a = started(level)
    for k in range(3):
        a.smoke = [ak.Smoke(0, 0, 1000, pos=k << 8)]
        assert draw(state, BELOW) == {(-1, -1): (2 + k) * 1000 + 40 + k, (0, -1): (2 + k) * 1000 + 50 + k}


def test_a_struck_bombs_puffs_follow_the_bomb_layer_rule(level) -> None:
    state, a = started(level)
    a.smoke = [ak.Smoke(0, 0, 500, bomb_layer=True)]  # size 500: layer 18 -> below
    assert draw(state, BELOW) and not draw(state, FRONT)
    a.smoke = [ak.Smoke(0, 0, 1100, bomb_layer=True)]  # size 1100: layer 2 -> in front
    assert draw(state, FRONT) and not draw(state, BELOW)


def test_obstacle_and_endspikes_are_drawn_behind_the_hero(level) -> None:
    state, a = started(level)
    a.children += [Child(ak.OBSTACLE, 0, 0), Child(ak.ENDSPIKES, 40, 0, pos=0)]
    got = draw(state, BEHIND)
    assert got[(-5, -9)] == 4061 and got[(-4, -9)] == 4060 and got[(1, -4)] == 5064  # BOOM, 2 layers
    assert got[(40 - 4, -3)] == 6072 and got[(40 - 3, -3)] == 6071 and got[(40 - 2, -3)] == 6070
    a.children[1].pos = 1 << 8  # OUCH's second pose: another sprite, another slot, no mirror
    got = draw(state, BEHIND)
    assert [got[(40 + dx, -3)] for dx in (-4, -3, -2)] == [7073, 7074, 7075]


def test_the_hull_is_five_tiles_behind_the_hero(level) -> None:
    state, a = started(level)
    ak.start_form(state, a)
    a.y16, a.bob_px, a.texture16 = 100 << 16, 0, 0
    state.camera.cam_x = 1000
    fb = Framebuffer(320, 300)
    ak.draw_airship(fb, state, Pal, 1000, 0, BEHIND)
    drawn = pixels(fb, 0, 0)
    xs = [ak.tile_origin_x(0, 1000, i) - 1000 for i in range(5)]
    y = 100 - 20  # drawn at y + bob - 20
    for x in xs:
        if -4 + x >= 0 and x + 2 < 320:
            assert drawn[(x - 3, y - 3)] == 9030  # keyframe 0 (small, mirrored in y, slot 9): its top row
            assert drawn[(x - 4, y - 2)] == 8022  # keyframe 1 (slot 8) ...
            assert drawn[(x - 3, y - 2)] == 9028  # ... under the first one where they overlap
    assert draw(state, FRONT) == {} and draw(state, BELOW) == {}


def test_the_blast_and_its_debris_are_in_front(level) -> None:
    state, a = started(level)
    a.explosions.append(ak.Explosion(0, 0, 0, 0, pos=2 << 8))  # EINS pose 2
    got = draw(state, FRONT)
    assert got == {(-3, -2): 8081, (-2, -2): 8082, (-1, -2): 8083}
    a.explosions.clear()
    a.blast_debris.append(ak.Debris(0, 10 << 16, 10 << 16, 0, 0))
    assert draw(state, FRONT) == {(10, 10): 9091}  # DEB1 through its own slot


def test_the_slam_debris_is_drawn_once_its_delay_is_over(level) -> None:
    state, a = started(level)
    a.slam = [ak.Slam(0, 0, 0, 0, delay=1), ak.Slam(20 << 16, 0, 0, 0, delay=0, pos=1 << 8)]
    got = draw(state, FRONT)
    assert (-1, -1) not in got and got[(19, -1)] == 3041 and got[(20, -1)] == 3051


# --- wide view -------------------------------------------------------------------------------------


def test_the_default_view_is_the_originals_and_a_wide_one_only_moves_its_offsets(level) -> None:
    state, a = started(level, cam_x=150)
    assert a.x == 150 + 450 and ak.child_dx(state) == 350
    wide, b = started(level, cam_x=150, view_w=480)
    assert b.x == 150 + 450 + 160 and ak.child_dx(wide) == 350 + 160
    ch = ak.make_child(wide, b, ak.OBSTACLE)
    assert ch.x == 150 + 510  # still 30 px beyond the right edge: nothing pops in
    run(wide, 1, hero_x=250)
    assert b.y == -100 and b.x16 != 0
    for _ in range(600):
        run(wide, 1, hero_x=250)
    assert b.x - wide.camera.cam_x == pytest.approx(157 + 80, abs=2)  # the centre moved by 80
    assert ak.distance_word(b.x, wide.camera.cam_x, 160 + 80) == b.distance


def test_a_wide_slam_scatters_over_the_wide_view(level) -> None:
    wide, a = started(level, cam_x=300, view_w=480)
    ak.start_form(wide, a)
    a.rng = Stub(0xFF)
    a.state, a.y16 = ak.S_SLAM, 180 << 16
    ak.update_big(wide, a, 100, None)
    xs = {sl.x16 >> 16 for sl in a.slam}
    assert xs == {300 + 0xFF * (480 + 20) // 255 - 10}  # the span of a byte is the view + 20


# --- snapshot and report ---------------------------------------------------------------------------


def test_the_airship_round_trips_through_a_snapshot_and_json(level) -> None:
    state, a = started(level, cam_x=150)
    a.rng = Stub(0)
    a.state, a.timer = 0, 3
    run(state, 400, hero_x=250)
    a.bombs.append(Bomb(600, 200, 600, -9, size=500, hurting=True))
    a.children += [Child(ak.OBSTACLE, 700, 216, hit=True), Child(ak.ENDSPIKES, 720, 224, pos=256)]
    a.smoke.append(ak.Smoke(1, 2, 3, pos=4, bomb_layer=True))
    a.explosions.append(ak.Explosion(1, 2, 3, 4, 5))
    a.blast_debris.append(ak.Debris(1, 2, 3, 4, 5, 6, 7))
    a.slam.append(ak.Slam(1, 2, 3, 4, 5, 6))
    a.hit_pending = True
    snap = capture(state)
    assert snap.airship
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again.airship == snap.airship
    b4 = ak.capture_airship(state)["airship"]
    a.x16 = a.timer = 0
    a.bombs.clear()
    restore(state, again)
    b = state.entities.airship
    assert ak.capture_airship(state)["airship"] == b4
    assert b.hit_pending is True and b.spawned is True and b.bombs[0].hurting is True
    assert [c.kind for c in b.children][-2:] == [ak.OBSTACLE, ak.ENDSPIKES] and b.children[-2].hit


def test_no_airship_no_snapshot_field(tmp_path) -> None:
    from tests.fixtures.lv14a import barrel_level

    lvl = barrel_level(tmp_path, [])
    state = airship_state(lvl)
    assert state.entities.airship is None
    snap = capture(state)
    assert snap.airship == () and "airship" not in snap.to_dict()
    assert ak.airship_report(state) == ""


def test_the_report(level) -> None:
    state = airship_state(level)
    assert ak.airship_report(state).startswith("airship: not yet spawned")
    state, a = started(level)
    text = ak.airship_report(state)
    assert text.startswith("airship: form BOSS (step 1), state 0") and "NOT BUILT" not in text
    assert "0 hit flags, 0 hits counted (total 0), vent mask 0x0e, 0 puffs, 0 explosions" in text
    assert a.phase_name == "BOSS" and a.form == BOSS
