"""LV-06: ``Tonnetje`` against the known answers of docs/file-formats.md §2.55.g.  Synthetic
fixtures only (no game bytes); the numbers are the emulated ones of the section."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import new_game_state
from lomax_modern.engine import tonnetje as tn
from lomax_modern.engine.entities import Input
from lomax_modern.engine.platforms import begin_pass
from lomax_modern.engine.render import Framebuffer
from lomax_modern.engine.tonnetje import (
    GROUND,
    WATER,
    Tonnetje,
    capture_tonnetjes,
    draw_tonnetje_children,
    new_tonnetjes,
    restore_tonnetjes,
    tonn_cb,
    tonn_rot,
    tonnetje_report,
)
from lomax_modern.engine.vissekop import Child
from tests.fixtures.lv06 import (
    TABLE,
    TONN_LAYERS,
    TONN_X,
    TONN_Y,
    WATER_S,
    FlatLevel,
    TonnSim,
    lv06_level,
    tonn,
)

RIGHT = Input(right=True)
BARREL = (3, 272, 304, 0x0, (0,), None)
FAR_BARREL = (3, 5000, 304, 0x0, (0,), None)


def px(v16: int) -> float:
    return v16 / 65536


def test_the_callback_row() -> None:
    t = tonn()
    got = [tonn_cb(t, r, TABLE) for r in (-21, -10, -1, 0, 1, 10, 19)]
    assert got == [4, -1, -6, -6, -6, -1, 3]
    assert tonn_cb(t, 5, None) == 0  # no table: flat [H]
    assert tonn_cb(t, 500, TABLE) == tonn_cb(
        t, 31, TABLE
    )  # clamped, never an IndexError


def test_a_barrel_alone_stays_where_it_is() -> None:
    sim = TonnSim(tonn())
    sim.run(30)
    t = sim.t
    assert (t.x, t.y, t.vx16, t.vy16, t.state) == (TONN_X, TONN_Y, 0, 0, GROUND)


def test_a_hero_standing_still_is_claimed_at_350() -> None:
    sim = TonnSim(tonn())
    sim.run(6, relx=0)
    assert sim.surface == 350 == TONN_Y - 23
    assert (sim.t.x, sim.t.y, sim.t.vx16, sim.t.walking) == (TONN_X, TONN_Y, 0, 0)
    assert sim.t.rides == 6
    assert sim.support.speed_cap == 2.0 and sim.support.rider is sim.t


def test_the_draw_clears_the_cap_every_frame() -> None:
    sim = TonnSim(tonn())
    sim.run(2, relx=0)
    assert sim.support.speed_cap == 2.0
    draw_tonnetje_children(Framebuffer(8, 8), sim.state, None, 0, 0)
    assert sim.support.speed_cap == 0.0
    sim.tick(relx=None)
    assert sim.support.speed_cap == 0.0  # not claimed: nothing was written


def test_a_held_key_makes_the_barrel_roll_back_under_the_hero() -> None:
    sim = TonnSim(tonn())
    for _ in range(40):
        sim.tick(relx=0, vx=2.0, pad=RIGHT)
    assert sim.t.walking == 1
    assert px(sim.t.vx16) == -1.984375
    assert sim.support.speed_cap == 2.0  # 0x20000
    sim.tick(relx=0, vx=2.0, pad=RIGHT)
    assert px(sim.t.vx16) == -1.984375  # steady


def test_a_left_key_is_treated_like_a_right_key() -> None:
    sim = TonnSim(tonn())
    for _ in range(5):
        sim.tick(relx=0, vx=-2.0, pad=Input(left=True))
    assert px(sim.t.vx16) == 1.984375


@pytest.mark.parametrize("rising", [False, True])
def test_shallow_slope_accelerates_by_one_64th(rising: bool) -> None:
    sim = TonnSim(tonn(), FlatLevel(kind=1, rising=rising))
    sign = -1 if rising else 1
    for n in range(1, 121):
        sim.tick(relx=0)
        assert px(sim.t.vx16) == sign * n / 64
    assert abs(px(sim.t.vx16)) == 1.875
    assert sim.support.speed_cap == 2.5  # rolling downhill, either way


def test_shallow_slope_cap_rule_per_direction() -> None:
    down = TonnSim(tonn(), FlatLevel(kind=1, rising=False))
    down.tick(relx=0)  # vx = 0: not > 0 -> 1.5 for 0x52C5A4 = 0
    assert down.support.speed_cap == 1.5
    down.t.vx16 = 0x8000
    down.tick(relx=0)
    assert down.support.speed_cap == 2.5
    down.t.vx16 = -0x8000  # rolling against the descent
    down.tick(relx=0)
    assert down.support.speed_cap == 1.5
    up = TonnSim(tonn(), FlatLevel(kind=1, rising=True))
    up.t.vx16 = 0x8000
    up.tick(relx=0)
    assert up.support.speed_cap == 1.5
    up.t.vx16 = -0x8000
    up.tick(relx=0)
    assert up.support.speed_cap == 2.5


@pytest.mark.parametrize("rising", [False, True])
def test_steep_slope_gives_one_and_a_half_minus_one_64th(rising: bool) -> None:
    sim = TonnSim(tonn(), FlatLevel(kind=2, rising=rising))
    sim.run(3, relx=0)
    assert px(sim.t.vx16) == (-1 if rising else 1) * 1.484375
    assert sim.support.speed_cap == 2.0


@pytest.mark.parametrize("relx,vx", [(-30, 2.0), (-24, 2.0), (30, -2.0), (24, -2.0)])
def test_a_grounded_hero_pushes_the_barrel(relx: int, vx: float) -> None:
    sim = TonnSim(tonn())
    pl = sim.state.player
    sim.tick(relx, vx=vx)  # first contact
    assert sim.support.pushed is sim.t
    sim.tick(relx, vx=vx)
    assert pl.vx == vx and px(sim.t.vx16) == (1.984375 if vx > 0 else -1.984375)
    assert sim.t.walking == 0


def test_a_hero_far_to_the_side_does_not_push() -> None:
    sim = TonnSim(tonn())
    sim.run(3, relx=-40, vx=2.0)
    assert sim.support.pushed is None and sim.t.vx16 == 0


def test_the_underside_bump_gives_a_rising_head_vy_one() -> None:
    sim = TonnSim(tonn())
    pl = sim.state.player
    pl.vy, pl.on_ground = -3.0, False
    # feet y such that the head (feet - 32) is 3 px above the box bottom (373 + 33 = 406)
    pl.x, pl.y = float(sim.t.x - 24), float(406 - 3 + 32 - pl.height)
    begin_pass(sim.support, sim.state)
    tn.update_tonnetje(sim.state, sim.support, sim.t)
    assert pl.vy == 1.0
    assert sim.support.pushed is None  # the bump returns 0: no side push


def test_rolling_off_a_ledge_enters_the_water_on_tick_29() -> None:
    sim = TonnSim(tonn(), FlatLevel(ledge=1021), surface=410)
    sim.t.vx16 = 0x18000  # rolling at 1.5
    entered = None
    for n in range(40):
        sim.tick(relx=None)
        if sim.t.state == WATER and entered is None:
            entered = n
            assert sim.t.speed == 68608  # the old vx, 1.0469
            assert sim.t.vx16 == 16128  # trunc(vx / 4) minus the decay of the same tick
            assert px(sim.t.vy16) == 1.75
    assert entered == 29


def test_the_water_state_dunk_sequence() -> None:
    t = tonn(y=WATER_S - 5)
    t.state = WATER
    sim = TonnSim(t)
    vys = []
    for _ in range(24):
        sim.tick(relx=0)
        vys.append(px(t.vy16))
    assert vys[:10] == [
        3.0,
        3.125,
        3.25,
        1.375,
        1.125,
        0.875,
        0.625,
        0.375,
        0.125,
        -0.125,
    ]
    assert [s for _t, s in sim.state.sounds] == [0x2C]  # the splash helper, once
    assert sim.state.sounds[0][0] == 3  # on the crossing tick
    water = sim.state.entities.water
    assert water.n_splashes == 1
    assert (water.splashes[0].x, water.splashes[0].y) == (t.x, WATER_S + 5)


def test_a_water_barrel_without_a_hero_floats_up_and_blows_bubbles() -> None:
    t = tonn(y=WATER_S + 20)
    t.state = WATER
    sim = TonnSim(t)
    ys = []
    for _ in range(17):
        sim.tick(relx=None)
        ys.append(t.y)
    assert ys[-1] < WATER_S + 20  # buoyancy lifts it
    assert (
        len(sim.state.entities.water.bubbles) == 3
    )  # ticks 0, 8, 16 (every 8th global tick)


def test_the_water_state_speed_makes_droplets_and_drag() -> None:
    t = tonn(y=WATER_S + 20)
    t.state = WATER
    t.speed = 3 * 0x10000
    sim = TonnSim(t)
    sim.tick(relx=None)
    assert t.speed == 3 * 0x10000 - 0x200 and t.vx16 == t.speed // 3
    assert sim.state.entities.water.splashes == []
    for _ in range(8):
        sim.tick(relx=None)
    assert t.children  # SPL4 while |speed| > 1.0 and spin & 3 == 0


def test_the_water_state_is_never_left() -> None:
    t = tonn(y=WATER_S - 5)
    t.state = WATER
    sim = TonnSim(t, FlatLevel())  # a floor is right there
    sim.run(60)
    assert t.state == WATER


# --- Q108 a: the hero's net motion on a walking barrel [H] ---------------------------------------


def test_regression_a_hero_walking_on_a_barrel_nets_the_barrels_dx() -> None:
    """[H] §2.55.i item 3, the three terms literally: the claim carries the hero by the barrel's
    integer dx, the handler adds ``-hero_vx`` to his x16, his own tick adds ``+vx``.  The last
    two cancel, so a hero walking at +2.0 on the barrel has the world dx of the barrel (-2 / -1
    per tick, the barrel's -1.984375), not +2.0.  Recorded so a change of any term shows."""
    sim = TonnSim(tonn())
    pl = sim.state.player
    dxs = []
    for _ in range(40):
        before = pl.x
        sim.tick(relx=0, vx=2.0, pad=RIGHT, integrate=True)
        dxs.append(round(pl.x - before, 6))
    barrel_dx = [(b[0] >> 16) - (a[0] >> 16) for a, b in zip(sim.log, sim.log[1:])]
    dxs = dxs[
        1:
    ]  # the first tick only sets vx := -2.0 (its dx is the hero's placement)
    assert set(barrel_dx) <= {-1, -2}
    # recorded hero dx per tick (ticks 1..19): -2 px, and -1 on tick 8 (the creep toward x)
    assert dxs[:19] == [-2.0] * 7 + [-1.0] + [-2.0] * 11
    for i, dx in enumerate(dxs, start=1):  # i = the global tick number
        # the hero rides the barrel's dx exactly; every 8th global tick the creep adds 1 px
        # toward the barrel's x (the only other term)
        assert dx - barrel_dx[i - 1] == 0 or (
            i % 8 == 0 and abs(dx - barrel_dx[i - 1]) == 1
        )
    assert [
        d for d in dxs if d < -2.0 or d > 0
    ] == []  # never forward: +2.0 cancels -2.0


def test_a_new_jump_zeroes_the_hero_vx() -> None:
    sim = TonnSim(tonn())
    pl = sim.state.player
    sim.tick(relx=5, vx=1.5, pad=Input(right=True, jump=True))
    assert pl.vx == 0.0  # prev_jump was False: a new press
    pl.prev_jump = True
    sim.tick(relx=5, vx=1.5, pad=Input(right=True, jump=True))
    assert pl.vx == 1.5  # held, not new


def test_the_creep_nudges_the_hero_one_px_toward_the_barrel_every_8th_tick() -> None:
    sim = TonnSim(tonn())
    pl = sim.state.player
    sim.tick(relx=5, vx=0.0, pad=RIGHT)  # global tick 0
    assert pl.x + 1 - sim.t.x == 4
    sim.tick(relx=5, vx=0.0, pad=RIGHT)  # global tick 1: no creep
    assert pl.x + 1 - sim.t.x == 5


def test_the_rider_clamp_holds_a_fast_hero_to_the_cap() -> None:
    sim = TonnSim(tonn())
    pl = sim.state.player
    sim.tick(relx=0, vx=3.5)
    assert pl.vx == 2.0  # flat cap, +0x88 = 0


# --- wake, art, draw, snapshot -------------------------------------------------------------------


def _ticks(state, n: int) -> None:
    for _ in range(n):
        state.tick(Input())


def test_the_level_resolves_a_barrel_and_the_census_hides_it(tmp_path) -> None:
    level = lv06_level(tmp_path, [BARREL])
    assert sorted(level.tonn_art) == [1]
    assert level.tonn_art[1].box == (-21, -17, 19, 33)
    state = new_game_state(level)
    assert [(t.x, t.y, t.state, t.depth) for t in state.entities.tonnetjes] == [
        (272, 304, GROUND, 0)
    ]
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Tonn" for e in level.placement_report.missing)


def test_depth_comes_from_the_flags(tmp_path) -> None:
    level = lv06_level(tmp_path, [(3, 726, 736, 0x400, (0,), None)])
    t = new_game_state(level).entities.tonnetjes[0]
    assert (t.depth, t.window, t.flags) == (1, 0, 0x400)


def test_a_barrel_wakes_inside_the_camera_and_loses_its_state_outside(tmp_path) -> None:
    level = lv06_level(tmp_path, [BARREL, FAR_BARREL])
    state = new_game_state(level)
    near, far = state.entities.tonnetjes
    _ticks(state, 8)
    assert near.spawned and not far.spawned
    near.spin, near.state = 77, WATER
    near.x16 = (
        9000 << 16
    )  # moved out of the window: class 0 despawns outside the margin
    state.camera.cam_x = 0
    _ticks(state, 4)
    assert not near.spawned
    state.camera.cam_x = 100
    _ticks(state, 4)
    assert near.spawned and near.state == GROUND and near.spin == 0 and near.x == 272


def test_snapshot_round_trip(tmp_path) -> None:
    from lomax_modern.engine.state import Snapshot, capture, restore

    level = lv06_level(tmp_path, [BARREL])
    state = new_game_state(level)
    t = state.entities.tonnetjes[0]
    _ticks(state, 6)
    t.state, t.spin, t.speed, t.latch, t.rising = WATER, -33, 12345, 1, True
    t.children = [Child(1, 1, 2, 3, 4, 5)]
    snap = capture(state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.tonnetjes == snap.tonnetjes
    _ticks(state, 5)
    restore(state, again)
    t2 = state.entities.tonnetjes[0]
    assert (t2.state, t2.spin, t2.speed, t2.latch, t2.rising) == (
        WATER,
        -33,
        12345,
        1,
        True,
    )
    assert [(c.kind, c.pos) for c in t2.children] == [(1, 5)]
    old = snap.to_dict()
    del old["tonnetjes"]
    assert Snapshot.from_dict(old).tonnetjes == ()  # an old save loads
    assert capture_tonnetjes(state)["tonnetjes"] == again.tonnetjes
    assert "tonnetje: 1 placements" in tonnetje_report(state)
    assert (
        tonnetje_report(SimpleNamespace(entities=SimpleNamespace(tonnetjes=[]))) == ""
    )
    assert restore_tonnetjes and new_tonnetjes(level)[0].index == 0
    assert isinstance(t2, Tonnetje)


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def test_the_resolver_gives_the_layer_its_slot_and_mirror(tmp_path) -> None:
    level = lv06_level(tmp_path, [BARREL])
    (lay,) = level.tonn_art[1].layers
    assert (lay.dx, lay.dy, lay.width, lay.height, lay.palette_slot) == (
        -28,
        -30,
        3,
        2,
        6,
    )
    assert lay.indices == (3, 2, 1, 6, 5, 4)  # the 0x08 mirror baked in
    assert len(TONN_LAYERS) == 1


def test_the_layer_is_drawn_turned_by_the_spin_through_its_slot(tmp_path) -> None:
    from lomax_modern.engine.render import draw_placed_sprites

    level = lv06_level(tmp_path, [BARREL])
    state = new_game_state(level)
    t = state.entities.tonnetjes[0]
    t.spawned, t.spin = True, -40
    (sp,) = tn.tonnetje_draw_sprites(level, state, [], 0)
    assert (sp.x - 272, sp.y - 304, sp.palette_slot) == (-28, -30, 6)
    assert sp.rot == (-40 & 0x3FF) == tonn_rot(t) and sp.pivot == (272, 304)
    t.spin = 0  # the plain blit shows the layer asymmetrically: slot 6, 3 x 2, mirrored
    (sp,) = tn.tonnetje_draw_sprites(level, state, [], 0)
    fb = Framebuffer(120, 120)
    draw_placed_sprites(fb, [sp], _Pal(None), 272 - 60, 304 - 60, palettes=_Pal)
    assert [fb.pixel(60 - 28 + i, 60 - 30) for i in range(3)] == [6003, 6002, 6001]
    assert [fb.pixel(60 - 28 + i, 60 - 29) for i in range(3)] == [6006, 6005, 6004]
    t.spawned = False
    keep = [SimpleNamespace(tag="x")]
    assert tn.tonnetje_draw_sprites(level, state, keep, 0) == keep


def test_the_droplets_are_drawn_from_the_water_record(tmp_path) -> None:
    from lomax_modern.engine.level import SpriteClip

    level = lv06_level(tmp_path, [BARREL])
    state = new_game_state(level)
    t = state.entities.tonnetjes[0]
    layer = SimpleNamespace(dx=0, dy=0, width=1, height=1, indices=(5,), palette_slot=2)
    clip = SpriteClip(rate=64, poses=((layer,),), palette_slot=2)
    state.level = SimpleNamespace(tonn_art=level.tonn_art, water_art={"SPL4": clip})
    t.children = [Child(1, 150 << 16, 100 << 16, 0, 0)]
    fb = Framebuffer(200, 200)
    draw_tonnetje_children(fb, state, _Pal, 50, 50)
    assert fb.pixel(100, 50) == 2005
