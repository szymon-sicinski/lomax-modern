"""LV-31: the Airship's art (palette slot and mirror of every layer of every pose), its draw buckets,
the wide view, the snapshot and the report.  Synthetic fixtures only: the pixels are made up and
asymmetric, every layer has its own palette slot."""

from __future__ import annotations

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
        self.words = tuple(self.word(i) for i in range(256))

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
    assert level.airship_art.vents == ((3, 23, -7), (2, -1, -26), (1, -9, 0))  # they are vents
    assert [sp.flags & 7 for sp in pose] == [0, 1, 2, 3]  # the last keyframe is painted first
    pose = pose[::-1]  # below: as stored
    assert layer(pose, 0) == (-6, -8, 3, 2, 2, (3, 2, 1, 6, 5, 4))  # 0x08: columns reversed
    assert layer(pose, 1) == (2, -9, 2, 2, 3, (9, 10, 7, 8))  # 0x10: rows reversed
    assert layer(pose, 2) == (-3, 1, 2, 1, 4, (12, 11))  # 0x18: both
    assert layer(pose, 3) == (4, 0, 1, 2, 5, (13, 14))  # none


def test_bomb_poses(level) -> None:
    p0, p1 = level.airship_art.bomb.poses
    assert layer(p0, 0) == (-1, -3, 2, 2, 6, (16, 15, 18, 17)) and len(p0) == 1
    assert layer(p1, 0) == (0, -4, 2, 2, 7, (19, 20, 21, 0)) and len(p1) == 1  # its events dropped


def test_big_obstacle_spikes_and_tail_poses(level) -> None:
    art = level.airship_art
    (big,) = art.big.poses
    assert layer(big, 1) == (-3, -3, 2, 2, 9, (30, 31, 28, 29))  # the first keyframe is painted last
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

HOLE_3 = {(-6, -8): 2003, (-5, -8): 2002, (-4, -8): 2001, (-6, -7): 2006, (-5, -7): 2005, (-4, -7): 2004}
HOLE_2 = {(2, -9): 3009, (3, -9): 3010, (2, -8): 3007, (3, -8): 3008}
HOLE_1 = {(-3, 1): 4012, (-2, 1): 4011}
BODY = {(4, 0): 5013, (4, 1): 5014}
BOSS_PIXELS = {**BODY, **HOLE_1, **HOLE_2, **HOLE_3}


def test_the_boss_is_drawn_below_the_tiles_layer_by_layer(level) -> None:
    state, a = started(level)
    a.x16, a.y16, a.distance = 0, 0, 1000
    a.vent_mask = 0  # three hits
    assert draw(state, BELOW) == BOSS_PIXELS  # no event keyframe drew anything
    assert draw(state, BEHIND) == {} and draw(state, FRONT) == {}


@pytest.mark.parametrize(
    "hits, holes", [(0, {}), (1, HOLE_1), (2, {**HOLE_1, **HOLE_2}), (3, {**HOLE_1, **HOLE_2, **HOLE_3})]
)
def test_the_balloon_shows_one_hole_per_counted_hit(level, hits: int, holes: dict) -> None:
    """A respawned Airship (a plain death keeps the count) is drawn with its holes at once."""
    state = airship_state(level)
    state.airship_hits = hits
    a = state.entities.airship
    ak.init_airship(state, a)
    a.x16, a.y16, a.distance = 0, 0, 1000
    assert draw(state, BELOW) == {**BODY, **holes}


def test_the_hole_opens_60_ticks_after_the_hit_and_stays_through_the_next_forms(level) -> None:
    state, a = started(level)
    a.rng, a.timer, a.hit_pending = Stub(0), 700, True

    def holed() -> bool:
        angle, a.angle = a.angle, 0
        a.x16, a.y16, a.distance = 0, 0, 1000
        smoke, blasts, pieces = a.smoke, a.blasts, a.pieces
        a.smoke, a.blasts, a.pieces = [], [], []
        got = draw(state, BELOW)
        a.smoke, a.blasts, a.pieces, a.angle = smoke, blasts, pieces, angle
        assert got in (BODY, {**BODY, **HOLE_1})
        return got != BODY

    seen = []
    for _ in range(70):
        state.tick_count += 1
        ak.update_boss(state, a, 0)
        seen.append(holed())
    assert a.hits_counted == 1 and seen.index(True) == 60 and all(seen[60:])  # +0xA0 reads 60
    assert any(s.vy16 for s in a.smoke)  # and the hole smokes
    ak.start_form(state, a)  # BIG
    ak.start_form(state, a)  # BOSS again
    assert a.form == BOSS and holed()


def test_an_open_vent_smokes_every_8th_tick_from_its_event_point(level) -> None:
    state, a = started(level)
    a.vent_mask = 0x0C  # slot 1 open
    a.x16, a.y16, a.distance = 500 << 16, 100 << 16, 2000
    for tick in range(16):
        state.tick_count = tick
        ak._vent_smoke(state, a)
    assert [(s.x, s.y, s.vx16, s.vy16, s.size) for s in a.smoke] == [(500 - 18, 100, 0, 0x10000, 2000)] * 2
    a.children, a.bombs = [], []
    ak.update_children(state, a)
    assert (a.smoke[0].x, a.smoke[0].y) == (482, 101)  # it sinks 1 px per tick
    a.smoke = []
    a.vent_mask = 0x0E  # no hit: no smoke
    state.tick_count = 3
    ak._vent_smoke(state, a)
    assert a.smoke == []


def test_the_boss_is_scaled_about_its_origin_by_the_distance_word(level) -> None:
    state, a = started(level)
    a.vent_mask = 0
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
    a.bombs[0].size, a.bombs[0].branch = 500, 1  # layer 18: below the tiles, half scale (the back)
    assert draw(state, FRONT) == {} and draw(state, BELOW) == {(0, -2): 7019}


BOMB_FACE = {(-1, -3): 6016, (0, -3): 6015, (-1, -2): 6018, (0, -2): 6017}
BOMB_BACK = {(0, -4): 7019, (1, -4): 7020, (0, -3): 7021}


def test_the_bomb_rider_faces_the_player_until_his_bomb_strikes_a_rock(level) -> None:
    """The two poses share no layer: pose 0 is closed by an event keyframe, not by its sprite."""
    state, a = started(level)
    b = Bomb(100, 216, 100, 0, c=40)
    rock = Child(ak.OBSTACLE, 100, 216)
    a.bombs, a.children = [b], [rock]

    def shown() -> dict:
        x, y, size, angle = b.x, b.y, b.size, b.angle
        b.x, b.y, b.size, b.angle = 0, 0, 1000, 0
        got = draw(state, FRONT)
        b.x, b.y, b.size, b.angle = x, y, size, angle
        return got

    assert ak.update_bomb(state, a, b) and not b.branch and shown() == BOMB_FACE
    while not b.branch:
        assert ak.update_bomb(state, a, b)
    assert rock.hit and shown() == BOMB_BACK
    for _ in range(50):  # he flies back to the ship like that
        assert ak.update_bomb(state, a, b)
    assert shown() == BOMB_BACK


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
            assert drawn[(x - 3, y - 2)] == 9028  # ... is covered by the small one where they overlap
    assert draw(state, FRONT) == {} and draw(state, BELOW) == {}


def test_the_blast_and_its_debris_are_in_front(level) -> None:
    state, a = started(level)
    a.explosions.append(ak.Explosion(0, 0, 0, 0, pos=2 << 8))  # EINS pose 2
    assert draw(state, FRONT) == {}  # made in this tick: first drawn in the next
    a.explosions[0].age = 1
    got = draw(state, FRONT)
    assert got == {(-3, -2): 8081, (-2, -2): 8082, (-1, -2): 8083}
    a.explosions.clear()
    a.blast_debris.append(ak.Debris(0, 10 << 16, 10 << 16, 0, 0, age=1))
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


PITS = ((448, 543), (736, 831))  # §2.63.h: the two stretches of 5.1 without a deck
PLANTED = {"Obstacle": {590, 700, 64, 304}, "EndSpikes": {64, 224, 370, 640}, "pot": {14, 264, 680}}


@pytest.mark.parametrize("view_w", [320, 426, 480, 560])
def test_rocks_spikes_and_pots_stand_on_the_same_spots_in_every_view(level, view_w: int) -> None:
    """Never over a pit: the camera test belongs to the edge the child is made at."""
    state, a = started(level, cam_x=150, view_w=view_w)
    a.rng = Stub(0)
    seen: dict[str, set[int]] = {k: set() for k in PLANTED}

    def watch(_n: int) -> None:
        a.pot_timer = 0  # a pot at each of its values
        for ch in a.children:
            seen[ch.kind].add(ch.x % 896)
            assert ch.x + 20 < state.camera.cam_x + view_w or ch.x <= state.camera.cam_x + view_w + 30
        for pot in state.entities.pots:
            if pot.gnmy_index < 0:
                seen["pot"].add(pot.x % 896)
        state.hurt_timer = 5

    run(state, 5000, hero_x=250, each=watch)
    assert a.forms >= 6 and seen == PLANTED
    assert not any(lo - 20 <= x <= hi + 20 for xs in seen.values() for x in xs for lo, hi in PITS)


def test_the_hold_window_of_the_hull_does_not_move_with_the_view(level) -> None:
    for view_w in (320, 480):
        state, a = started(level, cam_x=150, view_w=view_w)
        ak.start_form(state, a)
        a.rng, a.state, a.y16 = Stub(0), ak.S_HOLD, 60 << 16
        state.camera.cam_x = 200  # X = 550: inside (530, 590)
        state.hurt_timer = 5
        ak.step_airship(state)
        assert a.state == ak.S_SLAM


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
    a.smoke.append(ak.Smoke(1, 2, 3, pos=4, bomb_layer=True, vy16=5))
    a.explosions.append(ak.Explosion(1, 2, 3, 4, 5))
    a.blast_debris.append(ak.Debris(1, 2, 3, 4, 5, 6, 7))
    a.slam.append(ak.Slam(1, 2, 3, 4, 5, 6))
    a.rubble.append(ak.Rubble(700, 216, [[1, 2, 3, 4], [5, 6, 7, 8]]))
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
