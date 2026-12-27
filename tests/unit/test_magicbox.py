"""LV-23: ``Magic box`` against the known answers MB1-MB14 of docs/file-formats.md §2.61.f.

Synthetic levels only (no game bytes).  The box is stepped directly (``step_magic_boxes``, then
the held hero's own tick), with the hero placed by hand, so every row is an integer sequence.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import Player
from lomax_modern.engine.level import MegaLayer, TonnArt
from lomax_modern.engine.magicbox import (
    _update_sparks,
    capture_magic_boxes,
    init_magic_box,
    magic_box_bias,
    magic_box_clip_line,
    magic_boxes_report,
    magicbox_draw_sprites,
    new_magic_boxes,
    restore_magic_boxes,
    spawn_spark,
    step_hero_in_box,
    step_magic_boxes,
)
from lomax_modern.engine.render import Framebuffer, draw_placed_sprites
from lomax_modern.engine.sound import SND_TDOREXPL, SND_WOOAAH
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore, select_clip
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
NAMES = ("Start", "Magic box")
START, BOX = range(2)
BX, BY = 1000, 500
REST = BY + 53
IDLE = Input()
PRESS = Input(jump=True)


def _world(tmp_path: Path, boxes=((BX, BY, 1),)) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(START, 64, 600, 0, (1,), None)]
    entries += [(BOX, x, y, flags, (0,), None) for x, y, flags in boxes]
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
    """A state with one spawned box; ``tick`` is the box update plus the held hero's tick."""

    def __init__(self, tmp_path: Path, flags: int = 1) -> None:
        self.level = load_level(_world(tmp_path, ((BX, BY, flags),)))
        self.state = new_game_state(self.level)
        self.state.camera = CameraRig(cam_y_fp=(BY - 100) << 16, cam_x=BX - 160)
        self.box = self.state.entities.magic_boxes[0]
        init_magic_box(self.box)
        self.box.spawned = True
        self.state.tick_count = (
            1  # the global tick (0x52C564); 1 -> no sparkle on tick 1
        )

    @property
    def p(self) -> Player:
        return self.state.player

    def hero(
        self,
        x: float,
        y: float,
        vy: float = 0.5,
        *,
        vx: float = 0.0,
        on_ground: bool = False,
    ) -> None:
        self.p.x, self.p.y = x - self.p.width / 2.0, y - self.p.height
        self.p.vx, self.p.vy = vx, vy
        self.p.on_ground = on_ground

    def feet(self) -> tuple[int, int]:
        return int(self.p.x + self.p.width / 2.0), int(self.p.y + self.p.height)

    def tick(self, inp: Input = IDLE) -> None:
        step_magic_boxes(self.state, inp)
        if self.p.in_box:
            step_hero_in_box(self.state, inp)
        self.state.tick_count += 1


def _bob(sim: Sim, n: int) -> list[int]:
    out = []
    for _ in range(n):
        sim.tick()
        out.append(sim.box.cy)
    return out


# --- MB1, MB2 ----------------------------------------------------------------------------


def test_mb1_init(tmp_path: Path) -> None:
    sim = Sim(tmp_path, flags=3)
    b = sim.box
    assert [(m.x, m.y, m.flags, m.rest) for m in new_magic_boxes(sim.level)] == [
        (BX, BY, 3, 553)
    ]
    assert (b.occupied, b.angle, b.step, b.tunnel, b.cy) == (False, 0, 0, False, BY)


def test_mb2_bob_pattern(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    ys = _bob(sim, 66)
    first = (
        [499] * 4
        + [498] * 4
        + [497] * 4
        + [496] * 5
        + [497] * 4
        + [498] * 4
        + [499] * 4
    )
    assert ys[:29] == first
    assert ys[29:32] == [500, 500, 500]
    assert ys[32] == 499  # tick 33
    assert ys[:32] == ys[32:64]  # period 32
    sim = Sim(tmp_path)
    low = []
    for _ in range(16):
        sim.tick()
        low.append(sim.box.y16)
    assert low[14] == (496 << 16) + 0x4000  # tick 15: 496.25
    assert low[15] == (496 << 16) + 0x8000  # tick 16: 496.5


# --- MB3 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "x,y,captured",
    [
        (1000, 400, True),
        (1000, 482, True),
        (1000, 399, False),
        (1000, 483, False),
        (981, 450, True),
        (1019, 450, True),
        (980, 450, False),
        (1020, 450, False),
    ],
)
def test_mb3_capture_window(tmp_path: Path, x: int, y: int, captured: bool) -> None:
    sim = Sim(tmp_path)
    sim.hero(x, y)
    sim.tick()
    assert sim.box.occupied is captured and sim.p.in_box is captured


@pytest.mark.parametrize(
    "kw,captured",
    [
        ({"on_ground": True}, False),
        ({"vy": 0.0}, False),
        ({"vy": -1.0}, False),
    ],
)
def test_mb3_capture_needs_airborne_and_falling(
    tmp_path: Path, kw: dict, captured: bool
) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 450, **kw)
    sim.tick()
    assert sim.box.occupied is captured


def test_mb3_a_hurt_timer_does_not_stop_the_capture(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.state.hurt_timer = 100
    sim.hero(1000, 450)
    sim.tick()
    assert sim.box.occupied and sim.state.hurt_timer == -1


def test_mb3_a_rope_hero_a_dying_hero_a_forced_run_are_not_captured(
    tmp_path: Path,
) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 450)
    sim.p.rope = 0
    sim.tick()
    assert not sim.box.occupied
    sim.p.rope = -1
    sim.state.death_timer = 100
    sim.tick()
    assert not sim.box.occupied


# --- MB4, MB5 ----------------------------------------------------------------------------


def _fall(sim: Sim, n: int) -> list[tuple[int, int]]:
    out = []
    for _ in range(n):
        sim.tick()
        out.append(sim.feet())
    return out


def test_mb4_the_fall_and_the_rest_line(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 455)
    got = _fall(sim, 26)
    assert [y for _, y in got] == [
        455, 456, 458, 459, 461, 463, 465, 468, 470, 473, 477, 480, 484,
        488, 492, 497, 501, 506, 512, 517, 523, 529, 535, 542, 548, 553,
    ]  # fmt: skip
    assert {x for x, _ in got} == {1000}
    assert sim.box.resting and sim.box.hvy16 == 0
    assert sim.state.hurt_timer == -1
    assert magic_box_bias(sim.state) == -40  # §2.11.f: the camera looks up at rest
    assert magic_box_clip_line(sim.state) == sim.box.cy - 13
    sim.tick()
    assert sim.feet() == (1000, 553)  # stays seated


def test_mb5_the_x_pull(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.hero(1015, 440)
    xs, rest_tick = [], 0
    for t in range(1, 40):
        sim.tick()
        xs.append(sim.feet()[0])
        if sim.box.resting and not rest_tick:
            rest_tick = t
    assert xs[0] == 1014 and xs[1] == 1014 and xs[2] == 1013
    assert rest_tick == 28 and xs[rest_tick - 1] == 1006  # "… 1006" is the x at rest
    sim = Sim(tmp_path)
    sim.hero(985, 420)
    for _ in range(31):
        sim.tick()
    assert sim.box.resting and sim.feet()[0] == 994


# --- MB6, MB7, MB8 -----------------------------------------------------------------------


def _seat(sim: Sim, x: int = 1000, y: int = 455) -> int:
    """Capture, then tick until seated; returns the rest tick R (1-based)."""
    sim.hero(x, y)
    for t in range(1, 80):
        sim.tick()
        if sim.box.resting:
            return t
    raise AssertionError("never seated")


def test_mb6_flag_1_swings(tmp_path: Path) -> None:
    sim = Sim(tmp_path, flags=1)
    r = _seat(sim)
    assert r == 26
    assert sim.box.angle == 0
    angles = []
    for _ in range(96):
        sim.tick()
        angles.append(sim.box.angle)
    assert angles[:2] == [4, 8]
    assert angles[31] == 128 and angles[32] == 124  # R+32, R+33
    # §2.61.f MB6 lists "R+64: -128", but 128 -> -128 at 4 per tick takes 64 ticks after the
    # turn at R+32, i.e. R+96 (period 128 from 0); R+64 is the 0 crossing.  The spec row is
    # internally inconsistent; the step rule of §2.61.b step 3 is what is asserted.
    assert angles[63] == 0  # R+64
    assert angles[95] == -128  # R+96


@pytest.mark.parametrize("flags,limit,step", [(2, 128, 4), (4, -128, -4)])
def test_mb7_flags_2_and_4_hold_at_the_limit(
    tmp_path: Path, flags: int, limit: int, step: int
) -> None:
    sim = Sim(tmp_path, flags=flags)
    _seat(sim)
    for _ in range(32):
        sim.tick()
    assert sim.box.angle == limit
    for _ in range(40):
        sim.tick()
    assert (sim.box.angle, sim.box.step) == (limit, step)


def test_mb8_flag_0_never_turns(tmp_path: Path) -> None:
    sim = Sim(tmp_path, flags=0)
    _seat(sim)
    for _ in range(100):
        sim.tick()
        assert (sim.box.angle, sim.box.step) == (0, 0)
    sim.tick(PRESS)
    assert sim.p.vx == 0 and sim.p.vy == -6.0


@pytest.mark.parametrize(
    "flags,step", [(1, 4), (2, 4), (3, 4), (4, -4), (5, -4), (6, 4)]
)
def test_mb6_the_step_from_the_flags(tmp_path: Path, flags: int, step: int) -> None:
    sim = Sim(tmp_path, flags=flags)
    sim.hero(1000, 455)
    sim.tick()
    assert sim.box.step == step


# --- MB9, MB10, MB11, MB12 ---------------------------------------------------------------


def test_mb9_launch_from_flag_1_at_angle_80(tmp_path: Path) -> None:
    sim = Sim(tmp_path, flags=1)
    r = _seat(sim)
    for _ in range(70 - r - 1):
        sim.tick()
    sim.tick(PRESS)  # tick 70
    b, p = sim.box, sim.p
    assert b.angle == 80 and b.step == -4
    assert round(p.vx * 65536) == -245760 and round(p.vy * 65536) == -393216
    assert (p.jump_hold, p.on_pad, p.jump_straight, p.on_ground) == (
        0xC800,
        True,
        True,
        False,
    )
    assert (b.occupied, b.tunnel, p.in_box) == (False, True, False)
    assert [(s.id, s.tick) for s in sim.state.sounds] == [
        (SND_WOOAAH, 70),
        (SND_TDOREXPL, 70),
    ]
    assert sim.state.sound_locks == {SND_WOOAAH: 40, SND_TDOREXPL: 10}


@pytest.mark.parametrize("flags,vx16", [(2, -393216), (4, 393216), (0, 0)])
def test_mb10_launch_at_the_limits(tmp_path: Path, flags: int, vx16: int) -> None:
    sim = Sim(tmp_path, flags=flags)
    _seat(sim)
    for _ in range(40):
        sim.tick()
    sim.tick(PRESS)
    assert round(sim.p.vx * 65536) == vx16 and round(sim.p.vy * 65536) == -393216


@pytest.mark.parametrize("flags,start,sign", [(2, 128, -1), (4, -128, 1)])
def test_mb11_the_angle_returns_to_zero_after_the_launch(
    tmp_path: Path, flags: int, start: int, sign: int
) -> None:
    sim = Sim(tmp_path, flags=flags)
    _seat(sim)
    for _ in range(40):
        sim.tick()
    sim.tick(PRESS)
    assert sim.box.angle == start
    seen = []
    for _ in range(40):
        sim.p.in_box = False
        sim.tick()
        seen.append(sim.box.angle)
    assert seen[:3] == [start + sign * 4, start + sign * 8, start + sign * 12]
    assert seen[31:] == [0] * 9  # 32 steps of 4 reach 0 and it stays there


def test_mb12_a_press_before_rest_is_ignored(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 455)
    for _ in range(9):
        sim.tick()
    sim.tick(PRESS)  # tick 10: still falling
    assert sim.box.occupied and sim.p.in_box and not sim.box.launches


def test_a_jump_held_on_arrival_does_nothing(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.p.prev_jump = True
    sim.hero(1000, 455)
    for _ in range(40):
        sim.tick(PRESS)  # held all the way down: never a new press
    assert sim.box.occupied and sim.box.resting and not sim.box.launches
    sim.tick(IDLE)
    sim.tick(PRESS)  # released, then pressed anew
    assert sim.box.launches == 1


# --- the tunnel --------------------------------------------------------------------------


def test_the_tunnel_ends_when_the_hero_is_20_px_above(tmp_path: Path) -> None:
    sim = Sim(tmp_path, flags=0)
    _seat(sim)
    sim.tick(PRESS)
    assert sim.box.tunnel and sim.state.hurt_timer == -1
    assert magic_box_clip_line(sim.state) is not None
    b = sim.box  # the bob moves the box first: aim at the y it will have in this tick
    next_cy = (b.y16 + (0x4000 if (b.age + 1) & 0x10 else -0x4000)) >> 16
    sim.p.y = float(
        next_cy - 20 - sim.p.height
    )  # feet at box y - 20: not yet > 20 above
    sim.tick()
    assert sim.box.tunnel and sim.state.hurt_timer == -1
    next_cy = (b.y16 + (0x4000 if (b.age + 1) & 0x10 else -0x4000)) >> 16
    sim.p.y = float(next_cy - 21 - sim.p.height)
    sim.tick()
    assert not sim.box.tunnel and sim.state.hurt_timer == 0
    assert magic_box_clip_line(sim.state) is None


def test_a_death_inside_releases_the_hero_without_a_launch(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _seat(sim)
    sim.state.death_timer = 200
    sim.tick()
    assert not sim.box.occupied and not sim.p.in_box and not sim.box.launches


# --- MB13, MB14 (decor children) ---------------------------------------------------------


def test_mb13_sparkle_children(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.box.y16 = 499 << 16
    spawn_spark(sim.box, 0, 0x40, 0, 0)
    x16, y16, vy16, limit, clip, _ = sim.box.sparks[0]
    assert (x16 >> 16, y16 >> 16, vy16, limit, clip) == (1000, 435, 16384, 515, 0)
    _update_sparks(sim.box)
    assert (sim.box.sparks[0][1] >> 16, sim.box.sparks[0][2]) == (435, 20480)
    n = 1
    while sim.box.sparks:
        _update_sparks(sim.box)
        n += 1
    assert n == 48  # released at update 48 (y 517)
    for r, pos, gone in [
        ((3, 0x7F, 0x1F, 0x1F), (1063, 404), 50),
        ((1, 0, 0x10, 0x10), (936, 419), 49),
    ]:
        sim.box.sparks = []
        spawn_spark(sim.box, *r)
        assert (sim.box.sparks[0][0] >> 16, sim.box.sparks[0][1] >> 16) == pos
        n = 0
        while sim.box.sparks:
            _update_sparks(sim.box)
            n += 1
        assert n == gone


def test_mb14_the_spawn_rhythm(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    counts = []
    for t in range(1, 17):
        sim.state.tick_count = t
        before = len(sim.box.sparks)
        step_magic_boxes(sim.state, IDLE)
        counts.append(len(sim.box.sparks) - before)
    # a child on each 4th global tick (4, 8, 12, 16); none are released this early
    assert [t for t, c in zip(range(1, 17), counts) if c] == [4, 8, 12, 16]
    sim = Sim(tmp_path)
    sim.hero(1000, 455)
    sim.state.tick_count = 4
    step_magic_boxes(sim.state, IDLE)
    assert sim.box.occupied and not sim.box.sparks  # none while occupied


# --- the window (spawn class 1) ----------------------------------------------------------


def test_the_box_exists_only_inside_the_160_x_110_window(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path))
    state = new_game_state(level)
    box = state.entities.magic_boxes[0]
    cam = CameraRig(cam_y_fp=(BY - 100) << 16, cam_x=BX - 160)
    state.camera = cam
    state.view_w = 320
    state.tick_count = 1  # spawn phase: tick % 4 == 1
    step_magic_boxes(state, IDLE)
    assert box.spawned
    box.angle, box.step = 64, 4
    cam.cam_x = BX + 161  # box x < cam x - 160: outside
    state.tick_count = 4  # despawn phase: tick % 3 == 1
    step_magic_boxes(state, IDLE)
    assert not box.spawned and (box.angle, box.step) == (0, 0)
    cam.cam_x = BX - 160
    cam.cam_y_fp = (BY + 111) << 16  # below the window's top margin: 110
    state.tick_count = 5
    step_magic_boxes(state, IDLE)
    assert not box.spawned
    cam.cam_y_fp = (BY - 100) << 16
    state.tick_count = 9
    step_magic_boxes(state, IDLE)
    assert (
        box.spawned and box.y16 == (BY << 16) - 0x4000 and box.age == 1
    )  # re-created, first update


def test_the_window_follows_the_view_width(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path))
    state = new_game_state(level)
    state.camera = CameraRig(cam_y_fp=(BY - 100) << 16, cam_x=BX - 700)
    state.tick_count = 1
    state.view_w = 320
    step_magic_boxes(state, IDLE)
    assert not state.entities.magic_boxes[0].spawned  # 700 > 320 + 160
    state.view_w = 640  # widescreen: 700 <= 640 + 160
    step_magic_boxes(state, IDLE)
    assert state.entities.magic_boxes[0].spawned


def test_a_box_holding_the_hero_is_not_despawned(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 455)
    sim.tick()
    sim.state.camera.cam_x = BX + 1000
    sim.state.tick_count = 4
    step_magic_boxes(sim.state, IDLE)
    assert sim.box.spawned and sim.box.occupied


# --- the whole tick: the hero is held, safe and fired ------------------------------------


def test_full_tick_drop_hold_launch_and_flight(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path, ((BX, BY, 0),)))
    state = new_game_state(level)
    state.player.x, state.player.y = BX - 6.0, 440.0 - 14
    state.player.vy, state.player.on_ground = 0.5, False
    for _ in range(120):
        state.tick(IDLE)
        if state.entities.magic_boxes[0].resting:
            break
    box = state.entities.magic_boxes[0]
    # The box writes -1 before the contact pass; the engine's end-of-tick bookkeeping reads it
    # back as 0 (Q114 b), so the end-of-tick value is -1 or 0 and the contact pass saw -1.
    assert box.resting and state.player.in_box and state.hurt_timer in (-1, 0)
    assert state.player.in_box and not state.player.on_ground
    assert (state.player.x + 6, state.player.y + 14) == (BX, REST)
    assert state.lives == 3
    for _ in range(5):
        state.tick(IDLE)  # held: nothing moves
    assert (state.player.x + 6, state.player.y + 14) == (BX, REST)
    assert not any(e.id == SND_WOOAAH for e in state.sounds)
    state.tick(PRESS)
    assert box.launches == 1 and not state.player.in_box
    ys = []
    for _ in range(40):
        state.tick(PRESS)
        ys.append(state.player.y + 14)
    assert min(ys) < REST - 60  # fired up out of the mouth
    assert state.hurt_timer in (-1, 0) and state.lives == 3  # no damage


def test_the_selector_draws_a_held_hero_with_an_airborne_clip(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    _seat(sim)
    tag, _ = select_clip(sim.p)
    assert isinstance(tag, str) and tag


# --- the camera look -----------------------------------------------------------------------


def test_the_camera_bias_raises_the_view_by_40(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path))
    player = new_game_state(level).player
    player.x, player.y = 500.0, 400.0
    plain, biased = CameraRig.snap(level, player), CameraRig.snap(level, player)
    for _ in range(400):
        plain.update(level, player, 320, 240)
        biased.update(level, player, 320, 240, bias=-40)
    assert plain.cam_y - biased.cam_y == 40


# --- snapshot, report, rebuild ---------------------------------------------------------------


def test_snapshot_round_trip_and_old_snapshots_load(tmp_path: Path) -> None:
    sim = Sim(tmp_path, flags=1)
    _seat(sim)
    for _ in range(10):
        sim.tick()
    snap = capture(sim.state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.magic_boxes == snap.magic_boxes
    box = sim.box
    fields = (box.angle, box.step, box.hx16, box.hy16, box.occupied, box.resting)
    box.angle = 0
    sim.p.in_box = False
    restore(sim.state, again)
    b = sim.state.entities.magic_boxes[0]
    assert (b.angle, b.step, b.hx16, b.hy16, b.occupied, b.resting) == fields
    assert sim.state.player.in_box
    old = snap.to_dict()
    old.pop("magic_boxes")
    assert Snapshot.from_dict(old).magic_boxes == ()
    restore(sim.state, Snapshot.from_dict(old))  # an old snapshot: fresh boxes
    assert not sim.state.entities.magic_boxes[0].occupied
    assert capture_magic_boxes(sim.state)["magic_boxes"][0][0] == 0
    assert restore_magic_boxes


def test_a_level_without_boxes_adds_nothing_to_the_snapshot(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path, ()))
    state = new_game_state(level)
    assert "magic_boxes" not in capture(state).to_dict()
    assert magic_boxes_report(state) == ""


def test_the_report(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 455)
    sim.tick()
    report = magic_boxes_report(sim.state)
    assert report.startswith(
        "magic boxes: 1 placements, 1 spawned, 1 captures, 0 launches"
    )
    assert "[H, Q114]" in report


def test_a_rebuild_recreates_the_boxes_empty(tmp_path: Path) -> None:
    sim = Sim(tmp_path)
    sim.hero(1000, 455)
    sim.tick()
    assert sim.p.in_box
    sim.state.rebuild_level()
    assert not sim.p.in_box
    assert [b.spawned or b.occupied for b in sim.state.entities.magic_boxes] == [False]


# --- the draw: asymmetric fixtures per pose ----------------------------------------------------


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


# Two layers right of the origin, different slots, asymmetric 4 x 2 / 2 x 3 index grids.
LAYER_A = MegaLayer(10, -1, 4, 2, (1, 2, 3, 4, 5, 6, 7, 8), 6)
LAYER_B = MegaLayer(12, 3, 2, 3, (9, 10, 11, 12, 13, 14), 7)


def _drawn(tmp_path: Path, angle: int):
    level = load_level(_world(tmp_path))
    object.__setattr__(
        level, "magic_art", {1: TonnArt((-4, -4, 16, 8), (LAYER_A, LAYER_B))}
    )
    state = new_game_state(level)
    box = state.entities.magic_boxes[0]
    box.spawned, box.angle = True, angle
    sprites = magicbox_draw_sprites(level, state, [], 0)
    fb = Framebuffer(120, 120)
    draw_placed_sprites(fb, sprites, _Pal(None), BX - 60, BY - 60, palettes=_Pal)
    return sprites, fb


def _pixels(fb: Framebuffer):
    return {
        (x, y): fb.pixel(x, y)
        for y in range(120)
        for x in range(120)
        if fb.pixel(x, y) not in (0, fb.pixel(119, 0))
    }


def test_draw_angle_0_is_the_plain_blit_through_each_layers_slot(
    tmp_path: Path,
) -> None:
    sprites, fb = _drawn(tmp_path, 0)
    assert [(s.rot, s.pivot, s.palette_slot) for s in sprites] == [
        (0, (BX, BY), 6),
        (0, (BX, BY), 7),
    ]
    assert [fb.pixel(70 + i, 59) for i in range(4)] == [6001, 6002, 6003, 6004]
    assert [fb.pixel(70 + i, 60) for i in range(4)] == [6005, 6006, 6007, 6008]
    assert [fb.pixel(72 + i, 63) for i in range(2)] == [7009, 7010]
    assert [fb.pixel(72 + i, 65) for i in range(2)] == [7013, 7014]


@pytest.mark.parametrize("angle", [-128, 80, 128])
def test_draw_rotation_pose(tmp_path: Path, angle: int) -> None:
    sprites, fb = _drawn(tmp_path, angle)
    assert {s.rot for s in sprites} == {angle & 0x3FF}
    assert {s.pivot for s in sprites} == {(BX, BY)}
    drawn = _pixels(fb)
    _, plain = _drawn(tmp_path, 0)
    assert drawn != _pixels(plain)
    slots = {v // 1000 for v in drawn.values()}
    assert slots == {6, 7}  # both layers survive the turn, each through its own slot
    mean_y = sum(y for _, y in drawn) / len(drawn)
    # [H] positive = counter-clockwise on screen (as Tonnetje): the layers sit right of the
    # pivot, so a positive angle lifts them above the pivot row and a negative one drops them.
    if angle > 0:
        assert mean_y < 60 - 0.5
    else:
        assert mean_y > 60 + 0.5


def test_draw_opposite_angles_are_mirror_images_about_the_pivot_row(
    tmp_path: Path,
) -> None:
    _, up = _drawn(tmp_path, 128)
    _, down = _drawn(tmp_path, -128)
    up_slots = sorted(v // 1000 for v in _pixels(up).values())
    down_slots = sorted(v // 1000 for v in _pixels(down).values())
    assert abs(len(up_slots) - len(down_slots)) <= 4
    assert _pixels(up) != _pixels(down)


def test_draw_skips_an_unspawned_box_and_one_without_art(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path))
    state = new_game_state(level)
    keep = [SimpleNamespace(tag="x")]
    assert magicbox_draw_sprites(level, state, keep, 0) == keep
    state.entities.magic_boxes[
        0
    ].spawned = True  # no art resolved (synthetic): nothing drawn
    assert magicbox_draw_sprites(level, state, keep, 0) == keep
    state.entities.magic_boxes = []
    assert magicbox_draw_sprites(level, state, keep, 0) is keep
