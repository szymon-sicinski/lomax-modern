"""LV-06: ``Boot`` against the known answers of docs/file-formats.md §2.55.g.  Synthetic fixtures
only (no game bytes); the numbers are the emulated ones of the section."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.engine import boot as bt
from lomax_modern.engine import new_game_state
from lomax_modern.engine.boot import (
    Boot,
    boot_cb,
    boot_report,
    boot_rot,
    capture_boots,
    new_boots,
    restore_boots,
)
from lomax_modern.engine.render import Framebuffer
from tests.fixtures.lv06 import (
    BOOT_LAYERS,
    BOOT_X,
    BOOT_Y,
    KURK_LAYERS,
    WATER_S,
    BootSim,
    boot,
    lv06_level,
)

BOOT = (1, 272, 304, 0x0, (0,), None)
FAR_BOOT = (1, 5160, 302, 0x0, (0,), None)


def test_start_phases_of_the_five_placements() -> None:
    for x, phase in ((272, 16), (425, 41), (5160, 40), (5318, 70), (5488, 112)):
        t = boot(x, 304)
        assert (t.phase, t.dir) == (phase, 1), x


def test_the_first_update_has_no_minus_15() -> None:
    sim = BootSim(boot())
    sim.tick()
    assert sim.log[0][:3] == (BOOT_X, 303, 17)
    assert sim.boot.vy16 == -0x2000


def test_idle_y_of_the_first_boot() -> None:
    sim = BootSim(boot())
    sim.run(127)
    want = {
        0: 303,
        8: 302,
        30: 300,
        31: 300,
        62: 304,
        63: 304,
        94: 300,
        95: 300,
        126: 304,
    }
    for tick, y in want.items():
        assert sim.log[tick][1] == y, tick


def test_vy_flips_at_ticks_31_63_95() -> None:
    sim = BootSim(boot())
    vys = []
    for _ in range(100):
        sim.tick()
        vys.append(sim.boot.vy16)
    flips = [i for i in range(1, 100) if vys[i] != vys[i - 1]]
    assert flips == [31, 63, 95]


def test_phase_is_a_triangle_of_period_256() -> None:
    sim = BootSim(boot())
    sim.run(257)
    for tick, phase in {
        0: 17,
        111: 128,
        112: 127,
        127: 112,
        239: 0,
        255: 16,
        256: 17,
    }.items():
        assert sim.log[tick][2] == phase, tick


@pytest.mark.parametrize(
    ("phase", "relx", "want"),
    [(0, -44, 11), (0, -30, 7), (0, 30, -7), (0, 43, -10), (32, -44, 5), (32, -30, 3)]
    + [(p, r, 0) for p in (0, 17, 64, 128) for r in (-1, 0, 1)],
)
def test_callback_rows(phase: int, relx: int, want: int) -> None:
    assert boot_cb(Boot(phase=phase), relx) == want


def test_callback_closed_form() -> None:
    for phase in range(129):
        for relx in range(-44, 44):
            half = phase // 2
            num = (half - 32) * relx
            want = abs(num) // 128 * (1 if num >= 0 else -1)
            assert boot_cb(Boot(phase=phase), relx) == want


# --- the trigger -----------------------------------------------------------------------------


def _stand(ticks: int = 120, leave_at: int | None = None) -> BootSim:
    sim = BootSim(boot())
    sim.run(8)  # idle: ticks 0..7
    for i in range(8, 8 + ticks):
        sim.tick(10 if leave_at is None or i < leave_at else None)
    return sim


def test_the_hero_is_claimed_and_triggers_at_tick_8() -> None:
    sim = BootSim(boot())
    sim.run(8)
    t = sim.boot
    assert not t.triggered and t.sink == 0 and not t.corks
    sim.tick(10)  # tick 8
    assert sim.surface == t.y + 1 + boot_cb(t, 10)  # the claim's surface y + 1 + cb
    assert t.triggered and t.sink == 0x4000 and t.rides == 1
    assert len(t.corks) == 1
    assert t.vy16 == -0x2000  # at the claim tick: sink was still 0
    sim.tick(10)
    assert t.vy16 == 0x4000 - 0x2000  # counter 10: bit 5 clear -> sink - 0.125
    sim.run(22, 10)
    assert t.counter == 32 and t.vy16 == 0x4000 + 0x2000  # sink + 0.125


def test_droplets_every_second_tick_from_9_to_127_then_none() -> None:
    sim = _stand(140)
    assert sim.born == list(range(9, 128, 2)) and len(sim.born) == 60
    assert sim.log[127][1] == 333  # the last one, y 333 <= S + 19


def test_droplet_velocity_range_at_y_302() -> None:
    sim = BootSim(boot())
    sim.run(8)
    sim.tick(10)  # tick 8: y 302 after the claim
    sim.tick(10)  # tick 9: the first droplet
    assert sim.boot.y == 302 or sim.boot.y == 303
    c = sim.boot.droplets[-1]
    assert (c.x, c.y) == (sim.boot.x, sim.boot.y)
    s = ((WATER_S - sim.boot.y) * 5 + 160) * 32
    assert s in (7040, 6880)
    r = (-c.vy16 // s) - 32
    assert 0 <= r <= 31
    assert -6.8 < c.vy16 / 65536 < -3.4


def test_it_keeps_sinking_after_the_hero_leaves() -> None:
    sim = _stand(70, leave_at=12)  # walks off at tick 12
    ys = {i: sim.log[i][1] for i in (10, 40)}
    assert ys[10] == 303
    assert sim.log[40][1] == 309 and sim.log[50][1] == 313 and sim.log[60][1] == 316
    assert all(sim.log[i + 1][1] >= sim.log[i][1] for i in range(10, 70))


def test_staying_sinks_to_333_at_127_and_345_at_178() -> None:
    sim = _stand(180)
    assert sim.log[127][1] == 333 and sim.log[178][1] == 345


def test_cork_launch_and_arc() -> None:
    sim = BootSim(boot())
    sim.run(8)
    sim.tick(10)
    c = sim.boot.corks[0]
    vx0, vy0 = c.vx16, c.vy16
    assert -0x10000 <= vx0 <= 0x10000 - 0x1000 and vx0 % 0x1000 == 0
    assert -(32 + 31) * 0x2000 <= vy0 <= -32 * 0x2000 and vy0 % 0x2000 == 0
    assert (c.x, c.y) == (sim.boot.x, sim.boot.y)
    sim.tick(10)
    assert c.vy16 == vy0 + 0x3000 and c.x16 == (sim.boot.x << 16) + vx0 + (0)
    # run it down to the surface: the bounce rule vy = 1.0, vx >> 2
    for _ in range(200):
        sim.tick(10)
        if c.y > WATER_S and c.vy16 == 0x10000:
            break
    assert c.vy16 == 0x10000 and abs(c.vx16) <= abs(vx0) // 4 + 1


def test_a_boot_without_water_makes_no_cork_and_no_droplets() -> None:
    sim = BootSim(boot(), surface=None)
    sim.run(8)
    sim.run(20, 10)
    assert sim.boot.triggered and not sim.boot.corks and not sim.boot.droplets


def test_rotation_argument() -> None:
    assert boot_rot(Boot(phase=0)) == 32 and boot_rot(Boot(phase=128)) == -32
    assert boot_rot(Boot(phase=65)) == 32 - 32 and boot_rot(Boot(phase=17)) == 24


# --- the family: wake window and snapshot ---------------------------------------------------------


def _ticks(state, n):
    from lomax_modern.engine.entities import Input

    for _ in range(n):
        state.tick(Input())


def test_the_level_builds_the_boot_and_hides_the_static_sprite(tmp_path) -> None:
    level = lv06_level(tmp_path, [BOOT, FAR_BOOT])
    assert sorted(level.boot_art) == [1, 2]
    art = level.boot_art[1]
    assert art.box == (-45, 1, 44, 10)
    assert len(art.layers) == len(BOOT_LAYERS)  # keyframe 0 (no layer) is skipped
    assert len(art.kurk_layers) == len(KURK_LAYERS)
    state = new_game_state(level)
    assert [(t.x, t.y, t.phase) for t in state.entities.boots] == [
        (272, 304, 16),
        (5160, 302, 40),
    ]
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Boot" for e in level.placement_report.missing)


def test_a_boot_wakes_inside_the_camera_and_sleeps_outside(tmp_path) -> None:
    level = lv06_level(tmp_path, [BOOT, FAR_BOOT])
    state = new_game_state(level)
    near, far = state.entities.boots
    _ticks(state, 8)
    assert near.spawned and not far.spawned
    assert near.phase != 16  # it has been updating
    near.triggered, near.sink = True, 0x4000
    near.x16 = (
        5000 << 16
    )  # moved out of the window (class 0: despawn outside the margin)
    state.camera.cam_x = 0
    _ticks(state, 4)
    assert not near.spawned
    state.camera.cam_x = 100
    _ticks(state, 4)
    assert near.spawned and not near.triggered and near.x == 272  # a fresh boot


def test_snapshot_round_trip(tmp_path) -> None:
    from lomax_modern.engine.state import Snapshot, capture, restore

    level = lv06_level(tmp_path, [BOOT])
    state = new_game_state(level)
    t = state.entities.boots[0]
    _ticks(state, 5)
    t.triggered, t.sink = True, 0x4000
    bt._make_cork(state, t)
    snap = capture(state)
    phase = t.phase
    again = Snapshot.from_dict(snap.to_dict())
    assert again.boots == snap.boots
    _ticks(state, 5)
    restore(state, again)
    t2 = state.entities.boots[0]
    assert (t2.phase, t2.triggered, t2.sink) == (phase, True, 0x4000)
    old = snap.to_dict()
    del old["boots"]
    assert Snapshot.from_dict(old).boots == ()  # an old save loads
    assert capture_boots(state)["boots"] == again.boots
    assert "boot: 1 placements" in boot_report(state)
    assert boot_report(SimpleNamespace(entities=SimpleNamespace(boots=[]))) == ""
    assert restore_boots and new_boots(level)[0].index == 0
    assert BOOT_Y == 304


# --- the draw: asymmetric layers ------------------------------------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def test_the_resolver_gives_every_layer_its_slot_and_mirror(tmp_path) -> None:
    level = lv06_level(tmp_path, [BOOT])
    got = {(lay.dx, lay.dy): lay for lay in level.boot_art[1].layers}
    assert set(got) == {(-5, -3), (-67, -15)}
    assert got[(-5, -3)].palette_slot == 4 and got[(-67, -15)].palette_slot == 6
    raw = bytes(range(1, 13))
    rows = [tuple(raw[i : i + 4]) for i in range(0, 12, 4)]
    assert got[(-67, -15)].indices == tuple(
        v for r in rows for v in reversed(r)
    )  # 0x08
    assert got[(-5, -3)].indices == (1, 2, 3, 4, 5, 6)
    assert level.boot_art[1].kurk_layers[0].palette_slot == 5


def test_every_layer_is_drawn_turned_by_32_minus_half_the_phase(tmp_path) -> None:
    level = lv06_level(tmp_path, [BOOT])
    state = new_game_state(level)
    t = state.entities.boots[0]
    t.spawned, t.phase = True, 100
    sprites = bt.boot_draw_sprites(level, state, [], 0)
    assert len(sprites) == len(BOOT_LAYERS)
    assert {(s.x - 272, s.y - 304): s.palette_slot for s in sprites} == {
        (-5, -3): 4,
        (-67, -15): 6,
    }
    assert {s.rot for s in sprites} == {32 - 50} == {boot_rot(t)}
    assert {s.pivot for s in sprites} == {(272, 304)}
    t.spawned = False
    keep = [SimpleNamespace(tag="x")]
    assert bt.boot_draw_sprites(level, state, keep, 0) == keep


def test_upright_boot_shows_each_layer_through_its_own_slot(tmp_path) -> None:
    from lomax_modern.engine.render import draw_placed_sprites

    level = lv06_level(tmp_path, [BOOT])
    state = new_game_state(level)
    t = state.entities.boots[0]
    t.spawned, t.phase = True, 64  # rotation 0: the plain blit
    sprites = bt.boot_draw_sprites(level, state, [], 0)
    fb = Framebuffer(400, 120)
    draw_placed_sprites(fb, sprites, _Pal(None), 272 - 100, 304 - 60, palettes=_Pal)
    # the big layer: slot 6, 4 x 3 at (-67, -15), mirrored in place: row 0 = 4 3 2 1
    assert [fb.pixel(100 - 67 + i, 60 - 15) for i in range(4)] == [
        6004,
        6003,
        6002,
        6001,
    ]
    # the small layer: slot 4, 3 x 2 at (-5, -3): 1 2 3 / 4 5 6
    assert [fb.pixel(100 - 5 + i, 60 - 3) for i in range(3)] == [4001, 4002, 4003]
    assert [fb.pixel(100 - 5 + i, 60 - 2) for i in range(3)] == [4004, 4005, 4006]


def test_corks_and_droplets_are_drawn_behind_the_hero(tmp_path) -> None:
    from lomax_modern.engine.level import SpriteClip
    from lomax_modern.engine.vissekop import Child

    level = lv06_level(tmp_path, [BOOT])
    state = new_game_state(level)
    t = state.entities.boots[0]
    layer = SimpleNamespace(dx=0, dy=0, width=1, height=1, indices=(5,), palette_slot=2)
    clip = SpriteClip(rate=64, poses=((layer,),), palette_slot=2)
    state.level = SimpleNamespace(boot_art=level.boot_art, water_art={"SPL4": clip})
    t.corks = [Child(2, 100 << 16, 100 << 16, 0, 0)]
    t.droplets = [Child(1, 150 << 16, 100 << 16, 0, 0)]
    fb = Framebuffer(200, 200)
    bt.draw_boot_children(fb, state, _Pal, 50, 50)
    # the cork's KURK layer: slot 5, 2 x 2 at (-5, -7) of its origin, (7, 0 / 8, 9)
    assert fb.pixel(50 - 5, 50 - 7) == 5007 and fb.pixel(50 - 4, 50 - 7) == 0
    assert fb.pixel(50 - 5, 50 - 6) == 5008 and fb.pixel(50 - 4, 50 - 6) == 5009
    assert fb.pixel(100, 50) == 2005  # the droplet
