"""LV-24: the ``Bubble`` spawner against the known answers BU1-BU9 of docs/file-formats.md §2.61.f.

Synthetic levels only (no game bytes).  The spawner and the bubbles are stepped directly
(``step_rising_bubbles``, then the held hero's own tick), with the hero placed by hand, so every
row is an integer sequence.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import Player, RisingBubble
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import FishArt, SpriteClip
from lomax_modern.engine.render import Framebuffer
from lomax_modern.engine.risingbubble import (
    capture_rising_bubbles,
    draw_rising_bubbles,
    draw_scales,
    make_bubble,
    new_bubble_spawners,
    restore_rising_bubbles,
    rising_bubbles_report,
    scaled_xy,
    step_rising_bubbles,
    update_spawner,
)
from lomax_modern.engine.sound import SND_HUP
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H = 80, 45  # cells: 1280 x 720 px
FLOOR_ROW = 40  # y 640
NAMES = ("Start", "Bubble")
START, BUB = range(2)
SX, SY = 374, 599  # the first 3.2 spawner
CAM_Y = 300
IDLE = Input()
PRESS = Input(jump=True)


def _world(tmp_path: Path, spawners=((SX, SY, 180),)) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(START, 64, 600, 0, (1,), None)]
    entries += [(BUB, x, y, 0, (p0,), None) for x, y, p0 in spawners]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in NAMES], trailer=2)),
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
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


class Sim:
    """A state with the camera at y 300; ``tick`` is the entities' step plus the held hero's."""

    def __init__(self, tmp_path: Path, spawners=((SX, SY, 180),)) -> None:
        self.level = load_level(_world(tmp_path, spawners))
        self.state = new_game_state(self.level)
        self.state.camera = CameraRig(cam_y_fp=CAM_Y << 16, cam_x=SX - 160)
        self.state.tick_count = 1
        self.p.x, self.p.y = -5000.0, -5000.0  # nobody near

    @property
    def p(self) -> Player:
        return self.state.player

    @property
    def ents(self):
        return self.state.entities

    def hero(self, x: float, y: float, vy: float = 0.5, *, vx: float = 0.0) -> None:
        """The hero's feet at (x, y), airborne."""
        self.p.x, self.p.y = x - self.p.width / 2.0, y - self.p.height
        self.p.vx, self.p.vy = vx, vy
        self.p.on_ground = False

    def bubble(self, x: int = 500, y: int = 600, **kw) -> RisingBubble:
        b = RisingBubble(x << 16, y << 16, **kw)
        self.ents.rising_bubbles.append(b)
        for s in (
            self.ents.bubble_spawners
        ):  # a hand-made bubble: the placement makes no stray one
            s.x = -9999
        return b

    def tick(self, inp: Input = IDLE) -> None:
        step_rising_bubbles(self.state, inp)
        if self.p.in_bubble:
            from lomax_modern.engine.magicbox import step_hero_in_box

            step_hero_in_box(self.state, inp)
        self.state.tick_count += 1

    def feet(self) -> tuple[int, int]:
        return int(self.p.x + self.p.width / 2.0), int(self.p.y + self.p.height)


# --- BU1, BU2: the spawner ---------------------------------------------------------------


def test_bu1_init(tmp_path: Path) -> None:
    sim = Sim(tmp_path, ((374, 599, 180), (626, 588, 180), (1045, 580, 120)))
    spawners = new_bubble_spawners(sim.level)
    assert [(s.x, s.y, s.period) for s in spawners] == [
        (374, 599, 180),
        (626, 588, 180),
        (1045, 580, 120),
    ]
    assert all((s.countdown, s.spawned, s.children) == (0, False, 0) for s in spawners)
    assert len(sim.ents.bubble_spawners) == 3 and sim.ents.rising_bubbles == []


def test_bu2_a_child_at_updates_1_181_361(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    s = sim.ents.bubble_spawners[0]
    made = []
    for update in range(1, 400):
        before = s.children
        update_spawner(sim.state, s)
        if s.children > before:
            made.append(update)
    assert made == [1, 181, 361]
    first = sim.ents.rising_bubbles[0]
    assert first.y == CAM_Y + 280 == 580  # camera y + 0x118, 40 px below the screen
    assert (first.vy16, first.vx16, first.age, first.carried) == (-65536, 0, 0, False)
    assert all(SX - 32 <= b.x <= SX + 31 for b in sim.ents.rising_bubbles)
    assert all(b.y == 580 for b in sim.ents.rising_bubbles)


def test_the_spawner_uses_the_cameras_y_not_its_own(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.state.camera = CameraRig(cam_y_fp=420 << 16, cam_x=SX - 160)
    make_bubble(sim.state, sim.ents.bubble_spawners[0])
    assert sim.ents.rising_bubbles[0].y == 700


def test_a_full_pool_makes_no_child_and_the_countdown_stays_zero(
    tmp_path: Path,
) -> None:
    sim = Sim(tmp_path)
    s = sim.ents.bubble_spawners[0]
    sim.state.freed.extend([object()] * 61)
    update_spawner(sim.state, s)
    assert sim.ents.rising_bubbles == [] and s.countdown == 0
    sim.state.freed.clear()
    update_spawner(sim.state, s)
    assert len(sim.ents.rising_bubbles) == 1 and s.countdown == 180


def test_the_window_of_the_spawner_is_80_by_80_and_it_spawns_at_once(
    tmp_path: Path,
) -> None:
    sim = Sim(tmp_path)
    s = sim.ents.bubble_spawners[0]
    sim.state.tick_count = 4  # tick % 4 == 0: the spawn phase [H]
    sim.state.camera = CameraRig(
        cam_y_fp=250 << 16, cam_x=SX - 160
    )  # 599 > 250 + 240 + 80
    step_rising_bubbles(sim.state, IDLE)
    assert not s.spawned and sim.ents.rising_bubbles == []
    sim.state.camera = CameraRig(cam_y_fp=280 << 16, cam_x=SX - 160)  # 599 <= 280 + 320
    step_rising_bubbles(sim.state, IDLE)
    assert (
        s.spawned and len(sim.ents.rising_bubbles) == 1
    )  # one child at its first update
    assert sim.ents.rising_bubbles[0].y == 560
    sim.state.camera = CameraRig(
        cam_y_fp=0, cam_x=SX - 160
    )  # far away: released on phase 0
    for t in (5, 6, 7, 8, 9):
        sim.state.tick_count = t
        step_rising_bubbles(sim.state, IDLE)
    assert not s.spawned  # tick 6 % 3 == 0
    sim.state.camera = CameraRig(cam_y_fp=280 << 16, cam_x=SX - 160)
    sim.state.tick_count = 8
    step_rising_bubbles(sim.state, IDLE)
    assert (
        s.spawned and s.countdown == 180
    )  # re-created: a child at once, then the period


def test_the_spawner_window_follows_the_widened_view(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.state.camera = CameraRig(cam_y_fp=280 << 16, cam_x=-40)
    sim.state.tick_count = 4
    sim.state.view_w = 320
    step_rising_bubbles(sim.state, IDLE)
    assert not sim.ents.bubble_spawners[0].spawned  # x 374 > -40 + 320 + 80
    sim.state.view_w = 480  # widescreen
    step_rising_bubbles(sim.state, IDLE)
    assert sim.ents.bubble_spawners[0].spawned


# --- BU3: the free drift ------------------------------------------------------------------


def test_bu3_free_drift(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = sim.bubble(500, 580)
    vxs, ys = {}, {}
    for age in range(1, 260):
        sim.tick()
        vxs[age], ys[age] = b.vx16, b.y
    assert vxs[1] == -2048 and vxs[2] == -4096
    assert vxs[32] == -65536 and all(vxs[a] == -65536 for a in range(32, 64))
    assert vxs[64] == -63488 and vxs[95] == 0 and vxs[96] == 2048
    assert (
        vxs[127] == 65536 and vxs[128] == 63488
    )  # +1.0 reached at 127, then it falls back
    assert [ys[a] for a in (1, 2, 100)] == [579, 578, 480]  # y = 580 - age
    assert b.vy16 == -65536


# --- BU4: the capture window ---------------------------------------------------------------


def _captured(sim: Sim, x: float, y: float, **kw) -> bool:
    for key in ("on_ground",):
        kw.setdefault(key, False)
    sim.ents.rising_bubbles.clear()
    sim.p.in_bubble = False
    sim.state.hurt_timer = kw.pop("hurt", 0)
    sim.state.death_timer = kw.pop("death", 0)
    sim.bubble(500, 600)
    sim.hero(x, y)
    sim.p.on_ground = kw["on_ground"]
    step_rising_bubbles(sim.state, IDLE)
    return sim.ents.rising_bubbles[0].carried


def test_bu4_capture_window(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    assert [x for x in range(480, 520) if _captured(sim, x, 620)] == list(
        range(489, 512)
    )
    assert [y for y in range(595, 645) if _captured(sim, 500, y)] == list(
        range(605, 636)
    )


def test_bu4_refusals_and_the_hurt_timer(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    assert not _captured(sim, 500, 620, on_ground=True)  # grounded
    assert not _captured(sim, 500, 620, hurt=1)
    assert not _captured(sim, 500, 620, death=5)
    assert _captured(sim, 500, 620, hurt=-1)
    assert _captured(sim, 500, 620, hurt=0)
    sim.p.rope = 0
    assert not _captured(sim, 500, 620)
    sim.p.rope = -1
    sim.p.in_box = True
    assert not _captured(sim, 500, 620)  # held by a Magic box already


def test_the_capture_tick_does_not_move_the_bubble(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = sim.bubble(500, 600)
    sim.hero(500, 620)
    sim.tick()
    assert b.carried and sim.p.in_bubble and (b.x, b.y, b.age) == (500, 600, 0)
    assert (b.off_x, b.off_y) == (0, 0)


def test_one_hero_one_bubble(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    a, b = sim.bubble(500, 600), sim.bubble(502, 600)
    sim.hero(500, 620)
    sim.tick()
    assert (a.carried, b.carried) == (True, False)


# --- BU5, BU6: the carry ------------------------------------------------------------------


def test_bu5_carry(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = sim.bubble(500, 600)
    sim.hero(500, 620)
    sim.tick()  # tick 1: the capture
    ys = {1: b.y}
    for t in range(2, 100):
        sim.tick()
        ys[t] = b.y
        assert sim.feet() == (500, b.y + 20) or t == 99
        if not sim.p.in_bubble:
            break
    assert [ys[t] for t in range(2, 15)] == [
        599,
        598,
        597,
        596,
        595,
        594,
        593,
        592,
        592,
        591,
        590,
        590,
        589,
    ]
    assert {ys[t] for t in range(28, 39)} == {583}  # the apex, vy 0 at tick 33
    assert (ys[40], ys[50], ys[60], ys[66], ys[73]) == (584, 587, 594, 600, 607)


def test_bu5_the_hero_state_while_carried(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.bubble(500, 600)
    sim.hero(500, 620, vx=1.5)
    sim.tick()
    for _ in range(5):
        sim.tick()
    p = sim.p
    assert (
        p.in_bubble
        and p.bubble_age == 5
        and (p.vx, p.vy) == (0.0, 0.0)
        and not p.on_ground
    )


def test_bu6_vx_half_and_the_offset_decay(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = sim.bubble(500, 600)
    sim.hero(510, 612, vx=2.0)
    sim.tick()
    assert (b.vx16, b.off_x, b.off_y) == (65536, 10, -8)  # hero vx / 2 = 1.0
    sim.tick()
    assert b.vx16 == 65408  # 1.0 - 128 after the first carried tick
    assert (b.off_x, b.off_y) == (9, -7)
    offs = []
    for _ in range(11):
        sim.tick()
        offs.append((b.off_x, b.off_y))
    assert offs[0] == (8, -6) and offs[6] == (2, 0) and offs[-3:] == [(0, 0)] * 3
    assert sim.feet() == (b.x, b.y + 20)


def test_bu6_negative_vx_is_halved_toward_zero(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = sim.bubble(500, 600)
    sim.hero(500, 620, vx=-0.000023)  # -1.5 in 16.16: -1 after the truncation toward 0
    sim.tick()
    assert b.vx16 == -1


# --- BU7-BU9: the pop ---------------------------------------------------------------------


def _carry(sim: Sim, n: int = 9) -> RisingBubble:
    b = sim.bubble(500, 600)
    sim.hero(500, 620)
    sim.tick()
    for _ in range(n):
        sim.tick()
    assert sim.p.in_bubble
    return b


def test_bu7_pop_with_the_jump_held(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _carry(sim)
    sim.tick(PRESS)  # a new press, the key down
    p = sim.p
    assert not p.in_bubble and sim.ents.rising_bubbles == []
    assert round(p.vy * 65536) == -393216 and p.jump_hold == 0x9800
    assert p.jump_straight and not p.on_ground and p.vx == 0.0
    assert any(e.id == SND_HUP for e in sim.state.sounds)


def test_bu8_pop_by_probe_or_hurt_without_the_jump(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _carry(sim)
    sim.state.hurt_timer = 5  # the hurt timer > 0
    sim.tick()
    p = sim.p
    assert not p.in_bubble and round(p.vy * 65536) == -327680 and p.jump_hold == 0
    assert not any(e.id == SND_HUP for e in sim.state.sounds)
    # a sinking bubble over the floor (the probe at y + 25 within 7 px below the floor at y 656)
    sim2 = Sim(tmp_path)
    b = sim2.bubble(500, 632, vy16=0x8000, carried=True)
    sim2.hero(500, 652)
    sim2.p.in_bubble = True
    sim2.tick()
    assert b.vy16 > 0 and not sim2.p.in_bubble and round(sim2.p.vy * 65536) == -327680


def test_the_probe_is_ignored_while_the_bubble_rises(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.bubble(
        500, 634, vy16=-0x20000, carried=True
    )  # moves to 632: y + 25 = 657, past the floor at 656
    sim.hero(500, 654)
    sim.p.in_bubble = True
    sim.tick()
    assert sim.p.in_bubble  # vy < 0: the landing probe returns 0


def test_bu9_pop_by_the_water(tmp_path: Path) -> None:
    for surface, pops_at_2 in ((610, True), (625, False), (624, True)):
        sim = Sim(tmp_path)
        sim.state.entities.water = SimpleNamespace(y=surface)
        _ = sim.bubble(500, 600)
        sim.hero(500, 620)
        sim.tick()  # the capture (no test)
        assert sim.p.in_bubble
        sim.tick()  # tick 2: y 599, y + 25 = 624
        assert (not sim.p.in_bubble) is pops_at_2, surface


def test_a_press_while_locked_does_not_pop(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _carry(sim)
    sim.state.exit_run = object()
    sim.tick(PRESS)
    assert sim.p.in_bubble
    sim.state.exit_run = None
    sim.tick(IDLE)
    sim.tick(PRESS)
    assert not sim.p.in_bubble


def test_a_jump_held_on_capture_does_not_pop(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.bubble(500, 600)
    sim.hero(500, 620)
    sim.p.prev_jump = True
    for _ in range(20):
        sim.tick(PRESS)  # held all the way up: never a new press
    assert sim.p.in_bubble
    sim.tick(IDLE)
    sim.tick(PRESS)
    assert not sim.p.in_bubble


def test_a_death_while_carried_releases_the_hero_without_a_launch(
    tmp_path: Path,
) -> None:
    sim = Sim(tmp_path)
    _carry(sim)
    sim.state.death_timer = 100
    sim.tick()
    assert not sim.p.in_bubble and sim.ents.rising_bubbles == []
    assert sim.p.vy == 0.0


def test_a_carried_bubble_is_never_released_by_the_window(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = _carry(sim)
    sim.state.camera = CameraRig(cam_y_fp=0, cam_x=0)
    for t in range(30):
        sim.state.tick_count = 3 * t + 1
        step_rising_bubbles(sim.state, IDLE)
    assert b in sim.ents.rising_bubbles


def test_a_free_bubble_is_released_outside_its_160_by_110_window(
    tmp_path: Path,
) -> None:
    sim = Sim(tmp_path)
    b = sim.bubble(500, 100)  # cam y 300: 100 < 300 - 110
    sim.state.camera = CameraRig(cam_y_fp=CAM_Y << 16, cam_x=SX - 160)
    sim.state.tick_count = 3
    step_rising_bubbles(sim.state, IDLE)  # tick % 3 == 0: not the phase [H]
    assert b in sim.ents.rising_bubbles
    sim.state.tick_count = 4  # 4 % 3 == 1
    step_rising_bubbles(sim.state, IDLE)
    assert sim.ents.rising_bubbles == []


# --- the burst: the popped bubble becomes a Lemming PLOP (draw 0, update 0x42FD20) ---------


def _pop_path(sim: Sim, path: str) -> tuple[int, int]:
    """Make the carried bubble end by ``path``; the bubble's position on the ending tick."""
    if path in ("jump", "hurt", "death"):
        b = _carry(sim)
        if path == "hurt":
            sim.state.hurt_timer = 5
        if path == "death":
            sim.state.death_timer = 100
        sim.tick(PRESS if path == "jump" else IDLE)
    elif path == "floor":
        b = sim.bubble(500, 632, vy16=0x8000, carried=True)
        sim.hero(500, 652)
        sim.p.in_bubble = True
        sim.tick()
    else:  # water
        sim.state.entities.water = SimpleNamespace(y=610)
        b = sim.bubble(500, 600)
        sim.hero(500, 620)
        sim.tick()
        sim.tick()
    assert not sim.p.in_bubble and sim.ents.rising_bubbles == []
    return b.x, b.y


@pytest.mark.parametrize("path", ["jump", "hurt", "death", "floor", "water"])
def test_every_way_a_carried_bubble_ends_leaves_one_burst(
    tmp_path: Path, path: str
) -> None:
    sim = Sim(tmp_path)
    at = _pop_path(sim, path)
    assert sim.ents.bubble_puffs == [[*at, 0]]  # where the bubble was, pose position 0


def test_the_burst_advances_and_is_released_on_its_14th_update(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _pop_path(sim, "jump")
    positions = []
    while sim.ents.bubble_puffs:
        positions.append(sim.ents.bubble_puffs[0][2])
        sim.tick()
    assert positions == [92 * n for n in range(14)]  # rate 92, 5 poses: 14 x 92 >= 1280


def test_a_free_bubble_leaving_its_window_leaves_no_burst(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.bubble(500, 100)
    sim.state.tick_count = 4
    step_rising_bubbles(sim.state, IDLE)
    assert sim.ents.rising_bubbles == [] and sim.ents.bubble_puffs == []


@pytest.mark.parametrize("how", ["rebuild", "restore"])
def test_a_rebuild_or_restore_drops_the_burst(tmp_path: Path, how: str) -> None:
    sim = Sim(tmp_path)
    snap = capture(sim.state)
    _pop_path(sim, "jump")
    assert sim.ents.bubble_puffs
    if how == "rebuild":
        sim.state.rebuild_level()
    else:
        restore(sim.state, snap)
    assert sim.ents.bubble_puffs == []


def test_the_burst_changes_the_drawn_pixels_then_is_gone(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    poses = tuple(
        (HudSprite(-1, -1, 2, 2, (i + 1,) * 4),) for i in range(5)
    )  # one colour per pose
    sim.level.lemming_clips["Lemming.PLOP"] = SpriteClip(92, poses, 7)
    x, y = _pop_path(sim, "jump")
    seen = []
    for _ in range(16):
        fb = Framebuffer(200, 200)
        draw_rising_bubbles(fb, sim.state, _Pal, x - 100, y - 100)
        seen.append(fb.pixel(100, 100))
        sim.tick()
    want = [7000 + 1 + (92 * n >> 8) for n in range(14)]  # palette slot 7, pose colour
    assert seen == [*want, 0, 0]


# --- the draw: scale, asymmetric layers, slots --------------------------------------------


def test_draw_scales_follow_the_sine_table() -> None:
    table = tuple(range(1024))  # S[i] = i: sx = 1000 + (age & 31) * 32 // 128
    assert draw_scales(table, 0) == (1000, 1000 + 16 * 32 // 128)
    assert draw_scales(table, 8) == (1002, 1000 + 24 * 32 // 128)
    sine = tuple(
        round(16384 * __import__("math").sin(i * 6.283185307 / 1024))
        for i in range(1024)
    )
    xs = {draw_scales(sine, a)[0] for a in range(32)}
    assert min(xs) == 872 and max(xs) == 1128
    assert draw_scales((), 5) == (1000, 1000)  # no table: the plain size [H]
    assert (
        draw_scales(sine, 3)[1] == draw_scales(sine, 3 + 16)[0]
    )  # y runs 16 ticks behind


LAYER_A = HudSprite(-2, -3, 4, 3, (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12), 3)
LAYER_B = HudSprite(1, 2, 2, 2, (0, 5, 6, 7), 7)


def test_scaled_xy_is_the_plain_layer_at_1000_and_stretches_each_axis() -> None:
    assert scaled_xy(LAYER_A, 1000, 1000) == (LAYER_A.indices, 4, 3, -2, -3)
    ind, w, h, dx, dy = scaled_xy(LAYER_A, 1500, 1000)
    assert (w, h, dx, dy) == (6, 3, -3, -3)
    assert ind[:6] == (1, 1, 2, 3, 3, 4)  # columns j * 1000 // 1500
    ind, w, h, dx, dy = scaled_xy(LAYER_A, 1000, 2000)
    assert (w, h, dx, dy) == (4, 6, -2, -6)
    assert ind[:8] == (1, 2, 3, 4, 1, 2, 3, 4)  # rows j * 1000 // 2000


def test_a_stretched_layer_is_built_once_per_scale() -> None:
    # the stamp cache is keyed by the indices object: a new tuple every frame rebuilds the stamp
    # (and its EPX at sprite scale 2) for every bubble on every frame
    first = scaled_xy(LAYER_A, 1500, 1100)
    assert scaled_xy(LAYER_A, 1500, 1100)[0] is first[0]
    other = scaled_xy(LAYER_A, 1100, 1500)
    assert other[1:3] == (4, 4) and other[0] != first[0]
    # same size, different sampling: the scale itself is part of the key
    assert scaled_xy(LAYER_A, 1600, 1100)[0] is not first[0]


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def _draw(tmp_path: Path, age: int, table=()):
    sim = Sim(tmp_path)
    clip = SpriteClip(64, ((LAYER_A, LAYER_B),), 3)
    sim.level.bubble_art[sim.ents.bubble_spawners[0].gnmy_index] = FishArt(
        (0, 0, 0, 0), clip
    )
    object.__setattr__(sim.level, "wheel_sine", table)
    sim.bubble(100, 100, age=age)
    fb = Framebuffer(200, 200)
    draw_rising_bubbles(fb, sim.state, _Pal, 50, 50)
    return fb


def test_each_layer_is_drawn_through_its_own_slot_and_asymmetric(
    tmp_path: Path,
) -> None:
    fb = _draw(tmp_path, 0)  # no table: scale 1000
    # layer A: slot 3, 4 x 3 at (-2, -3) from the origin (100 - 50, 100 - 50)
    assert [fb.pixel(50 - 2 + i, 50 - 3) for i in range(4)] == [3001, 3002, 3003, 3004]
    assert [fb.pixel(50 - 2, 50 - 3 + j) for j in range(3)] == [3001, 3005, 3009]
    # layer B: slot 7, 2 x 2 at (1, 2): index 0 is transparent
    assert fb.pixel(51, 52) != 7000 and fb.pixel(52, 52) == 7005
    assert (fb.pixel(51, 53), fb.pixel(52, 53)) == (7006, 7007)


def test_a_bubble_without_art_draws_nothing(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.bubble(100, 100)
    fb = Framebuffer(200, 200)
    draw_rising_bubbles(fb, sim.state, _Pal, 50, 50)
    assert set(fb.pixels) == {0}


# --- snapshot, report, rebuild ------------------------------------------------------------


def test_snapshot_round_trip_with_a_carried_hero(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    b = _carry(sim, 6)
    snap = capture(sim.state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.rising_bubbles == snap.rising_bubbles != ()
    assert again.bubble_spawners == snap.bubble_spawners
    fresh = Sim(tmp_path)
    restore(fresh.state, again)
    nb = fresh.ents.rising_bubbles[0]
    assert (nb.x16, nb.y16, nb.vx16, nb.vy16, nb.age, nb.carried) == (
        b.x16,
        b.y16,
        b.vx16,
        b.vy16,
        b.age,
        True,
    )
    assert fresh.p.in_bubble and fresh.p.bubble_age == sim.p.bubble_age == 6
    for _ in range(5):  # the run goes on identically
        sim.tick()
        fresh.tick()
    assert (nb.x16, nb.y16, fresh.p.x, fresh.p.y) == (b.x16, b.y16, sim.p.x, sim.p.y)


def test_old_snapshots_load_and_levels_without_bubbles_add_nothing(
    tmp_path: Path,
) -> None:
    sim = Sim(tmp_path)
    d = capture(sim.state).to_dict()
    d.pop("bubble_spawners", None)
    d.pop("rising_bubbles", None)
    snap = Snapshot.from_dict(d)
    assert snap.rising_bubbles == () and snap.bubble_spawners == ()
    restore(sim.state, snap)  # fresh spawners
    assert len(sim.ents.bubble_spawners) == 1 and sim.ents.rising_bubbles == []
    plain = Sim(tmp_path, spawners=())
    assert "rising_bubbles" not in capture(plain.state).to_dict()
    assert "bubble_spawners" not in capture(plain.state).to_dict()


def test_report_and_the_capture_helpers(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    assert "bubbles: 1 spawners" in rising_bubbles_report(sim.state)
    assert "0 bubbles made" in rising_bubbles_report(sim.state)
    assert rising_bubbles_report(Sim(tmp_path, spawners=()).state) == ""
    assert capture_rising_bubbles(sim.state)["rising_bubbles"] == ()
    assert restore_rising_bubbles and new_bubble_spawners(sim.level)[0].index == 0


def test_a_rebuild_makes_fresh_spawners_and_frees_the_hero(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _carry(sim, 3)
    sim.state.rebuild_level()
    assert not sim.p.in_bubble and sim.ents.rising_bubbles == []
    assert (
        len(sim.ents.bubble_spawners) == 1 and not sim.ents.bubble_spawners[0].spawned
    )


def test_the_role_table_knows_the_bubble() -> None:
    from lomax_modern.anim_nmy import PLACEMENT_ROLES, ROLE_DESCRIPTIONS, placement_role

    assert placement_role("Bubble") == "risingbubble" == PLACEMENT_ROLES["Bubb"]
    assert "Bubb" in ROLE_DESCRIPTIONS


@pytest.mark.parametrize("p0", [1, 3])
def test_the_period_is_the_first_parameter(tmp_path: Path, p0: int) -> None:
    sim = Sim(tmp_path, ((SX, SY, p0),))
    s = sim.ents.bubble_spawners[0]
    made = []
    for update in range(1, 12):
        before = s.children
        update_spawner(sim.state, s)
        if s.children > before:
            made.append(update)
    assert made == list(range(1, 12, p0))
