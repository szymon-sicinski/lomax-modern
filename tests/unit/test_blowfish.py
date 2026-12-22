"""LV-06: ``Blowfish`` against the known answers of docs/file-formats.md §2.55.g.  Synthetic
fixtures only (no game bytes); the numbers are the emulated ones of the section."""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine import blowfish as bf
from lomax_modern.engine import new_game_state
from lomax_modern.engine.blowfish import (
    Blowfish,
    blowfish_report,
    capture_blowfish,
    fish_box,
    fish_scale,
    new_blowfish,
    restore_blowfish,
    step_blowfish_contact,
)
from lomax_modern.engine.render import Framebuffer
from tests.fixtures.lv06 import FISH_LAYERS, FishSim, fish, lv06_level
from tests.fixtures.trees import make_state

PLACEMENT = (2, 498, 341, 0x4000, (0,), None)
DEEP = (2, 400, 420, 0x4400, (0,), None)


def test_init_rows() -> None:
    f = fish(498, 341, 0x4000)
    assert (f.x, f.y, f.flags58, f.cnt, f.bob, f.off) == (498, 341, 0x4020, 0, 0, 0)
    assert fish(400, 420, 0x4400).flags58 == 0x4420
    assert fish(400, 420, 0x4400).depth == 1
    assert bf.WAKE_CLASS == 3  # never despawned: there is no despawn code at all


def test_a_walker_at_plus_two_drags_the_fish_to_533_and_624() -> None:
    # "ticks 40 / 100" are loop indices of the harness: the 41st and 101st update
    sim = FishSim(fish(), 500, 2.0)
    sim.run(41)
    assert (sim.fish.x, sim.fish.y) == (533, 336)
    sim.run(60)
    assert (sim.fish.x, sim.fish.y) == (624, 335)
    assert sim.max_vx < 1.0  # the chase limit 1.5 is never reached by the follower


def test_first_half_period_bobs_seven_pixels_up() -> None:
    sim = FishSim(fish(), 500, 2.0)
    ys = []
    for _ in range(32):
        sim.tick()
        ys.append(sim.fish.y)
    assert ys[-1] == 334 and 341 - ys[-1] == 7
    sim.run(32)
    assert sim.fish.y == 341


def test_a_far_hero_raises_the_speed_limit() -> None:
    sim = FishSim(fish(), 1200, 2.0)  # the walker of §2.55.g, far away
    sim.run(300)
    assert abs(sim.max_vx - 3.35) < 0.01  # 3.35 against the limit 4.5 while far
    assert sim.max_vx <= 4.5
    near = FishSim(fish(), 700)
    near.run(100)
    assert near.max_vx <= 1.5 + 1e-9  # |dx| <= 440 at the start: the limit 1.5


def test_the_fish_integrates_twice_per_tick() -> None:
    f = fish()
    sim = FishSim(f, 900)  # far: the first tick's chase gives vx16 = acc
    sim.tick()
    assert f.vx16 == 0x600 and f.x16 == (498 << 16) + 2 * 0x600


def test_bubbles_on_the_8th_16th_24th_update() -> None:
    sim = FishSim(fish(), 500, 2.0)
    counts = []
    for _ in range(25):
        sim.tick()
        counts.append(len(sim.state.entities.water.bubbles))
    assert [i + 1 for i in range(1, 25) if counts[i] != counts[i - 1]] == [8, 16, 24]
    assert counts[7] == 1 and counts[15] == 2 and counts[23] == 3


def test_no_water_no_bubbles() -> None:
    f = fish()
    sim = FishSim(f, 500, 2.0)
    sim.state.entities.water = None
    sim.run(20)
    assert f.cnt == 20


def test_scale_column() -> None:
    f = fish()
    want = {0: 925, 15: 1000, 16: 995, 30: 925, 31: 925, 32: 925, 47: 1000}
    for cnt, scale in want.items():
        f.cnt = cnt
        assert fish_scale(f) == scale, cnt


def test_facing_follows_the_motion_and_mirrors_the_hurt_box() -> None:
    f = fish(498, 341)
    sim = FishSim(f, 100)  # the hero is far left
    sim.run(3)
    assert f.vx16 < 0 and f.facing_left and f.flags58 & 0x20
    assert fish_box(f) == (-15, -21, 15, 12)  # symmetric: mirrored values equal
    f.box = (-10, -21, 20, 12)
    assert fish_box(f) == (-20, -21, 10, 12)
    f.flags58 &= ~8
    assert fish_box(f) == (-10, -21, 20, 12)


def test_idle_offset_is_drawn_every_64th_tick_from_the_seeded_state() -> None:
    f = fish()
    sim = FishSim(f, 500)  # not moving
    sim.run(63)
    assert f.off == 0
    sim.run(1)  # the 64th own tick
    a = abs(1 + 63) & 0xFF
    assert f.rnd == a and f.off == ((a ^ 341 ^ 500 ^ 63) & 0x7F) - 40
    assert -40 <= f.off <= 87


# --- the level, contact, snapshot ----------------------------------------------------------------


def test_the_level_builds_the_fish_and_hides_the_static_sprite(tmp_path) -> None:
    level = lv06_level(tmp_path, [PLACEMENT, DEEP])
    assert sorted(level.fish_art) == [1, 2]
    state = new_game_state(level)
    assert [(f.x, f.y, f.flags58) for f in state.entities.blowfish] == [
        (498, 341, 0x4020),
        (400, 420, 0x4420),
    ]
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Blow" for e in level.placement_report.missing)
    assert all((sp.entry.name or "")[:4] != "Blow" for sp in level.placed_sprites)


def _contact_state(tmp_path):
    level = lv06_level(tmp_path, [PLACEMENT])
    state = new_game_state(level)
    f = state.entities.blowfish[0]
    p = state.player
    p.x = f.x - p.width / 2
    p.y = f.y - p.height + 5
    p.on_ground = False
    return state, f


def test_touching_the_fish_hurts_even_from_above(tmp_path) -> None:
    state, f = _contact_state(tmp_path)
    state.player.vy = 3.0  # descending: a stomp for a Henchlemming, a hurt here
    state.helmet = True
    step_blowfish_contact(state)
    assert state.hurt_timer == 180 and not state.helmet and f.hurts == 1
    assert "blowfish 0" in state.contacts[-1]
    assert state.entities.blowfish == [f]  # cannot be killed


def test_without_a_helmet_the_hero_dies_with_the_fish_as_cause(tmp_path) -> None:
    state, _f = _contact_state(tmp_path)
    state.helmet = state.helmet_flying = False
    step_blowfish_contact(state)
    assert state.death_timer == 300 and state.hurt_by == bf.HURT_BY_BLOWFISH


def test_spin_and_tumble_pass_through(tmp_path) -> None:
    for attr in ("spin_seen_by_targets", "tumb_seen_by_targets"):
        state, f = _contact_state(tmp_path)
        state.helmet = True
        setattr(state, attr, True)
        step_blowfish_contact(state)
        assert state.hurt_timer == 0 and f.hurts == 0


def test_a_hero_away_from_the_fish_is_not_hurt(tmp_path) -> None:
    state, f = _contact_state(tmp_path)
    state.player.x = f.x + 200.0
    state.helmet = True
    step_blowfish_contact(state)
    assert state.hurt_timer == 0


def test_the_fish_updates_with_the_game_tick_and_is_snapshotted(tmp_path) -> None:
    from lomax_modern.engine.entities import Input
    from lomax_modern.engine.state import Snapshot, capture, restore

    level = lv06_level(tmp_path, [PLACEMENT])
    state = new_game_state(level)
    for _ in range(10):
        state.tick(Input())
    f = state.entities.blowfish[0]
    assert f.cnt == 10
    snap = capture(state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.blowfish == snap.blowfish
    for _ in range(5):
        state.tick(Input())
    assert f.cnt == 15
    restore(state, again)
    assert state.entities.blowfish[0].cnt == 10
    old = snap.to_dict()
    del old["blowfish"]
    assert Snapshot.from_dict(old).blowfish == ()  # an old save loads
    assert capture_blowfish(state)["blowfish"] == again.blowfish
    assert "blowfish: 1 placements" in blowfish_report(state)
    assert blowfish_report(SimpleNamespace(entities=SimpleNamespace(blowfish=[]))) == ""
    assert restore_blowfish and new_blowfish(level)[0].index == 0
    assert isinstance(f, Blowfish) and make_state() is not None


# --- the draw: asymmetric layers -----------------------------------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def _draw(tmp_path, *, left: bool, cnt: int):
    level = lv06_level(tmp_path, [PLACEMENT])
    state = new_game_state(level)
    f = state.entities.blowfish[0]
    f.cnt = cnt
    if left:
        f.flags58 |= 8
    f.x16, f.y16 = 100 << 16, 100 << 16
    fb = Framebuffer(200, 200)
    bf.draw_blowfish(fb, state, _Pal, 50, 50)
    return fb


def test_unmirrored_draw_shows_each_layer_through_its_own_slot(tmp_path) -> None:
    fb = _draw(tmp_path, left=False, cnt=15)  # scale 1000
    # layer 0: slot 3, 4 x 3 at (-34, -29), keyframe bit 0x08 mirrored in place: row 0 = 4 3 2 1
    assert [fb.pixel(50 - 34 + i, 50 - 29) for i in range(4)] == [
        3004,
        3003,
        3002,
        3001,
    ]
    # layer 1: slot 7, 2 x 2 at (-6, 2): (0, 5 / 6, 7), index 0 transparent
    assert fb.pixel(50 - 5, 50 + 2) == 7005
    assert fb.pixel(50 - 6, 50 + 3) == 7006 and fb.pixel(50 - 5, 50 + 3) == 7007


def test_moving_left_mirrors_about_the_origin_column(tmp_path) -> None:
    fb = _draw(tmp_path, left=True, cnt=15)
    # layer 0 mirrored again: dx' = 1 - 4 + 34 = 31, pixels back to file order 1 2 3 4
    assert [fb.pixel(50 + 31 + i, 50 - 29) for i in range(4)] == [
        3001,
        3002,
        3003,
        3004,
    ]
    # layer 1: dx' = 1 - 2 + 6 = 5, columns swapped: (5, 0 / 7, 6)
    assert fb.pixel(50 + 5, 50 + 2) == 7005 and fb.pixel(50 + 6, 50 + 2) == 0
    assert fb.pixel(50 + 5, 50 + 3) == 7007 and fb.pixel(50 + 6, 50 + 3) == 7006


def test_scale_925_shrinks_the_layers_about_the_origin(tmp_path) -> None:
    big, small = _draw(tmp_path, left=False, cnt=15), _draw(tmp_path, left=False, cnt=0)
    # layer 0 is 4 x 3: at 925 it is 3 x 2 at (-34 * 925 // 1000, -29 * 925 // 1000) = (-32, -27)
    assert small.pixel(50 - 32, 50 - 27) != 0 and small.pixel(50 - 34, 50 - 29) == 0
    assert big.pixel(50 - 34, 50 - 29) != 0
    assert FISH_LAYERS[0][3:5] == (4, 3)
