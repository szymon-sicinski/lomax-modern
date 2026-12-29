"""S0-20 part B: the bubble platform — spawn, update, tilted surface, pop, water, persistence.

``docs/file-formats.md`` §2.45.e-i.  Synthetic levels only; every number is a known answer of
the document.  ``F`` below is the floor the (injected) landing probe returns.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine import bubble as bub
from lomax_modern.engine.bubble import (
    Bubble,
    cb,
    draw_bubbles,
    spawn_bubble,
    step_bubbles,
    update_bubble,
)
from lomax_modern.engine.platforms import begin_pass, claim
from lomax_modern.engine.state import Snapshot, _feet, capture, restore
from lomax_modern.engine.water import Water, entity_rule, step_flagged
from tests.unit.test_weapon_bui1 import IDLE, PRESS, _armed, _sub
from tests.unit.test_wheel_state import _state as _grounded_state

SND_POP = 0x36

# §2.45.f: n -> (y, y16, vy, bob, life, class, pos, pose) for a bubble spawned at y = 472
ROWS = {
    1: (471, 30_916_608, -16_383, 1, 599, 3, 33, 0),
    2: (471, 30_900_224, -16_383, 2, 598, 3, 66, 0),
    31: (464, 30_425_088, -16_383, 31, 569, 3, 1023, 3),
    32: (464, 30_441_472, 16_384, 32, 568, 3, 32, 0),
    63: (472, 30_949_376, 16_384, 63, 537, 3, 31, 0),
    64: (472, 30_932_992, -16_383, 64, 536, 3, 64, 0),
    95: (464, 30_425_088, -16_383, 95, 505, 3, 63, 0),
    96: (464, 30_441_472, 16_384, 96, 504, 3, 96, 0),
    599: (466, 30_556_160, -16_383, 599, 1, 3, 311, 1),
    600: (466, 30_543_873, -12_287, 599, 0, 0, 344, 1),
    601: (465, 30_535_682, -8_191, 599, 0, 0, 377, 1),
    602: (465, 30_531_587, -4_095, 599, 0, 0, 410, 1),
    603: (465, 30_531_588, 1, 599, 0, 0, 443, 1),
    604: (465, 30_535_685, 4_097, 599, 0, 0, 476, 1),
}  # fmt: skip


@pytest.fixture
def state(tmp_path: Path, monkeypatch):
    s = _grounded_state(tmp_path)
    s.camera.cam_x = 900  # the bubbles below (x 975-1025) stay inside the despawn window
    s.camera.cam_y_fp = 400 << 16
    monkeypatch.setattr(bub, "floor_at", lambda st, x, y: 20000)
    return s


def _bubble_at(state, x: int, y: int) -> Bubble:
    b = Bubble(x16=x << 16, y16=y << 16)
    state.bubbles = [b]
    return b


# --- B4: the spawn --------------------------------------------------------------------------


@pytest.mark.parametrize(("left", "x"), [(False, 1025), (True, 975)])
def test_spawn_position_per_facing_and_initial_fields(state, left: bool, x: int) -> None:
    assert spawn_bubble(state, 1000, 492, left)
    (b,) = state.bubbles
    assert (b.x, b.y, b.vx16, b.vy16) == (x, 472, 0, 0)
    assert (b.pos, b.life, b.bob, b.cls) == (0, 600, 0, 3)
    assert b.box == (-25, -2, 21, 5)


def test_a_full_pool_makes_no_bubble(state, monkeypatch) -> None:
    import lomax_modern.engine.lemming as lem

    monkeypatch.setattr(lem, "pool_used", lambda st: lem.POOL_SLOTS)
    assert not spawn_bubble(state, 1000, 492, False)
    assert state.bubbles == []
    monkeypatch.setattr(lem, "pool_used", lambda st: lem.POOL_SLOTS - 1)
    assert spawn_bubble(state, 1000, 492, False)


def test_the_bubble_and_its_debris_hold_pool_slots(state) -> None:
    from lomax_modern.engine.lemming import pool_used

    before = pool_used(state)
    spawn_bubble(state, 1000, 492, False)
    state.bubble_bursts.append([[0, 0, 0, 0]])
    assert pool_used(state) == before + 2


@pytest.mark.parametrize("facing", [1, -1])
def test_the_use_makes_the_bubble_at_u_plus_18_from_the_position_before_the_move(
    tmp_path: Path, facing: int
) -> None:
    s = _armed(tmp_path)
    s.player.facing = facing
    fx, fy = _feet(s.player)
    s.tick(PRESS)  # U
    for j in range(1, 18):
        s.tick(IDLE)
        assert s.bubbles == [], j
    s.tick(IDLE)  # U + 18: the position word is 0x480; the hero is 8 px up the hop
    (b,) = s.bubbles
    assert (b.x, b.y) == (fx + 25 * facing, fy - 28)  # y0 - 8 - 20, spec §2.45.e
    assert (b.pos, b.life) == (0, 600)  # drawn this tick, first updated the next
    s.tick(IDLE)
    assert (b.pos, b.life, b.bob) == (33, 599, 1)


def test_a_use_with_a_full_pool_spends_the_charge_and_makes_nothing(
    tmp_path: Path, monkeypatch
) -> None:
    import lomax_modern.engine.lemming as lem

    s = _armed(tmp_path)
    monkeypatch.setattr(lem, "pool_used", lambda st: lem.POOL_SLOTS)
    s.tick(PRESS)
    for _ in range(30):
        s.tick(IDLE)
    assert s.bubbles == [] and s.weapon_counts[4] == 4


def test_u_plus_25_use_makes_no_bubble(tmp_path: Path) -> None:
    s = _armed(tmp_path, count=1)
    s.tick(PRESS)
    for _ in range(24):  # U + 1 .. U + 24: one bubble at U + 18
        s.tick(IDLE)
    assert len(s.bubbles) == 1


# --- B5: the update -------------------------------------------------------------------------


@pytest.mark.parametrize("left", [False, True])
def test_the_fourteen_rows_of_the_update_for_both_facings(state, left: bool) -> None:
    spawn_bubble(state, 1000, 492, left)
    (b,) = state.bubbles
    for n in range(1, 605):
        state.tick_count += 1
        assert update_bubble(state, state.support, b)
        if n in ROWS:
            y, y16, vy, bob, life, cls, pos, pose = ROWS[n]
            assert (b.y, b.vy16, b.bob, b.life, b.cls, b.pos, b.pose) == (y, vy, bob, life, cls, pos, pose), n
            assert b.y16 == y16, n


def test_the_bob_is_a_64_tick_triangle_wave(state) -> None:
    b = _bubble_at(state, 1000, 472)
    seen = []
    for _ in range(200):
        update_bubble(state, state.support, b)
        seen.append(b.y16)
    for n in range(64, 200):
        assert seen[n] == seen[n - 64], n
    assert min(seen[:64]) == seen[30] and max(seen[:64]) == seen[62]  # n = 31 low, n = 63 high


def test_the_tilt_uses_c_truncation_not_floor() -> None:
    b = Bubble()
    b.pos = 1 << 8  # pose 1: T = -32
    assert cb(b, -12) == 2  # +2.56 -> 2 (floor would say 2 as well)
    assert cb(b, 12) == -2  # -2.56 -> -2 (floor would say -3)
    assert cb(b, 4) == 0  # -0.85 -> 0 (floor would say -1)
    b.pos = 2 << 8
    assert cb(b, 20) == -8 and cb(b, -24) == 10
    b.pos = 0
    assert cb(b, 20) == 0


SURFACE = {  # §2.45.g, bubble y = 480: pose -> {relx: surface y}
    0: {-24: 478, -12: 478, 0: 478, 10: 478, 20: 478},
    1: {-24: 483, -12: 480, 0: 478, 10: 476, 20: 474},
    2: {-24: 488, -12: 483, 0: 478, 10: 474, 20: 470},
    3: {-24: 483, -12: 480, 0: 478, 10: 476, 20: 474},
}


def _claim_at(state, b: Bubble, relx: int) -> int | None:
    """Put the hero's feet one px above the surface at ``relx`` and run the claim."""
    p = state.player
    p.vy, p.jump_lockout = 0.0, 0
    p.x = b.x + relx - p.width / 2
    p.y = 400 - p.height  # far above: the claim's own reach test uses the surface
    support = state.support
    begin_pass(support, state)
    surf = 480 - 2 + cb(b, relx)
    p.y = surf - 1 - p.height
    support.y_start = _feet(p)[1]
    support.predicted = surf
    return support.best if claim(support, state, b, cb) else None


@pytest.mark.parametrize("pose", range(4))
def test_the_surface_table(state, pose: int) -> None:
    b = _bubble_at(state, 1000, 480)
    b.pos = pose << 8
    for relx, want in SURFACE[pose].items():
        state.support.best = None
        assert _claim_at(state, b, relx) == want, (pose, relx)


@pytest.mark.parametrize("relx", [-25, 21, -40, 30])
def test_the_claim_window_is_strict_at_both_ends(state, relx: int) -> None:
    b = _bubble_at(state, 1000, 480)
    assert _claim_at(state, b, relx) is None
    assert _claim_at(state, b, -24) is not None and _claim_at(state, b, 20) is not None


def test_pause_and_the_wheel_freeze_the_bubble(state) -> None:
    b = _bubble_at(state, 1000, 472)
    step_bubbles(state, state.support)
    frozen = (b.pos, b.life, b.bob, b.y16)
    assert frozen[1] == 599
    state.paused = True
    for _ in range(5):
        step_bubbles(state, state.support)
    assert (b.pos, b.life, b.bob, b.y16) == frozen
    state.paused = False
    state.wheel = SimpleNamespace()
    for _ in range(5):
        step_bubbles(state, state.support)
    assert (b.pos, b.life, b.bob, b.y16) == frozen
    state.wheel = None
    step_bubbles(state, state.support)
    assert b.life == 598


def test_a_rider_stands_on_the_bubble_and_follows_the_bob(tmp_path: Path) -> None:
    s = _grounded_state(tmp_path)
    p = s.player
    fx, fy = _feet(p)
    b = _bubble_at(s, fx, fy - 40)
    s.camera.cam_x = int(p.x) - 100
    p.on_ground, p.vy, p.y = False, 0.0, p.y - 80  # falls from 40 px above the surface
    for _ in range(40):
        s.tick(IDLE)
        if s.support.rider is b:
            break
    assert s.support.rider is b and p.on_ground
    for _ in range(40):
        s.tick(IDLE)
        assert s.support.rider is b and p.on_ground
        assert abs(_feet(p)[1] - (b.y - 2 + cb(b, fx - b.x))) <= 5


# --- B6: the pop ----------------------------------------------------------------------------

POP = {457: 32, 464: 32, 472: 62, 473: 618, 474: 619, 480: 624, 500: 636, 520: 645}


@pytest.mark.parametrize(("floor", "n"), sorted(POP.items()))
def test_the_pop_table(state, monkeypatch, floor: int, n: int) -> None:
    monkeypatch.setattr(bub, "floor_at", lambda st, x, y: floor)
    b = _bubble_at(state, 1000, 472)
    popped = None
    for k in range(1, 700):
        state.tick_count += 1
        if not update_bubble(state, state.support, b):
            popped = k
            break
    assert popped == n
    assert [s.id for s in state.sounds].count(SND_POP) == 1
    (pieces,) = state.bubble_bursts
    assert pieces[0][1] >> 16 == floor - 6  # y := F, the first piece is 6 px above


def test_a_floor_16_px_above_never_pops(state, monkeypatch) -> None:
    monkeypatch.setattr(bub, "floor_at", lambda st, x, y: 456)
    b = _bubble_at(state, 1000, 472)
    for _ in range(640):
        state.tick_count += 1
        assert update_bubble(state, state.support, b)
    assert not state.bubble_bursts and SND_POP not in [s.id for s in state.sounds]


@pytest.mark.parametrize(
    ("vy", "floor", "y", "want"),
    [
        (-1, 480, 480, False),  # rising: no probe
        (1, 20000, 480, False),
        (1, 481, 480, False),
        (1, 472, 480, False),  # 8 px above: ignored
        (1, 473, 480, True),  # 7 px
        (1, 480, 480, True),
        (0, 480, 480, True),  # vy == 0 still pops (0x414450 tests vy >= 0)
        (0, 20000, 480, False),
        (16384, 470, 480, False),
        (16384, 482, 480, False),
    ],
)
def test_the_probe_rule(vy: int, floor: int, y: int, want: bool) -> None:
    assert bub.pops(vy, y, floor) is want


def test_the_floor_probe_is_the_levels_with_four_rows() -> None:
    seen = []

    def probe(x, y, rows):
        seen.append((x, y, rows))
        return (333, 0, False)

    fake = SimpleNamespace(level=SimpleNamespace(floor_probe=probe))
    assert bub.floor_at(fake, 7, 9) == 333 and seen == [(7, 9, 4)]
    fake.level.floor_probe = lambda x, y, rows: None
    assert bub.floor_at(fake, 7, 9) == 20000


def test_the_three_pieces_with_the_documented_draws(state) -> None:
    draws = iter([5, 17, 9, 30, 2, 22])
    state.boom_rand = lambda: next(draws)
    b = _bubble_at(state, 1025, 460)
    bub._pop(state, b, 460)
    (pieces,) = state.bubble_bursts
    assert [(p[0] >> 16, p[1] >> 16) for p in pieces] == [(1019, 454), (1013, 450), (1005, 449)]
    assert [(p[2], p[3]) for p in pieces] == [
        (-90112, -240128),
        (-57344, -286720),
        (-114688, -258048),
    ]
    assert [s.id for s in state.sounds].count(SND_POP) == 1


def test_extreme_draws_r_0_and_31() -> None:
    from lomax_modern.engine.boom import spawn_pieces

    (p,) = spawn_pieces(0, 0, 0, lambda: 0, ((0, 0),), 3584)
    assert (p[2], p[3]) == (-131072, -179200)
    draws = iter([31, 31])
    (p,) = spawn_pieces(0, 0, 0, lambda: next(draws), ((0, 0),), 3584)
    assert (p[2], p[3]) == (122880, -290304)


def test_the_debris_falls_and_ends_outside_the_view(state) -> None:
    state.bubble_bursts = [[[0, 0, 0, 0]]]  # at the world origin, far from the camera
    state.camera.cam_x = 1000
    state.tick_count = 1
    step_bubbles(state, state.support)  # first update: no piece in the window -> gone
    assert state.bubble_bursts == []
    px = (state.camera.cam_x + state.view_w + 20) << 16  # still inside the 32 px margin
    state.bubble_bursts = [[[px, state.camera.cam_y << 16, 0, 0]]]
    step_bubbles(state, state.support)
    assert len(state.bubble_bursts) == 1 and state.bubble_bursts[0][0][3] == 0x3000
    # widescreen: the right edge follows view_w, not 320
    state.view_w = 640
    state.bubble_bursts = [[[(state.camera.cam_x + 600) << 16, state.camera.cam_y << 16, 0, 0]]]
    step_bubbles(state, state.support)
    assert len(state.bubble_bursts) == 1


# --- despawn (class 0) ----------------------------------------------------------------------


def test_class_3_is_never_despawned_and_class_0_follows_view_w(state) -> None:
    far = _bubble_at(state, 0, 472)  # far outside the window, class 3
    state.camera.cam_x, state.camera.cam_y_fp = 5000, 0
    state.tick_count = 3
    step_bubbles(state, state.support)
    assert state.bubbles == [far]
    far.life, far.cls = 0, 0  # expired: class 0 is removed on the despawn phase
    state.tick_count = 4
    step_bubbles(state, state.support)  # not a phase tick
    assert state.bubbles == [far]
    state.tick_count = 6
    step_bubbles(state, state.support)
    assert state.bubbles == []
    assert [s.id for s in state.sounds].count(SND_POP) == 0  # silent: no sound, no debris
    assert state.bubble_bursts == []


def test_the_window_edge_depends_on_view_w(state) -> None:
    state.camera.cam_x, state.camera.cam_y_fp = 0, 0
    for view_w, x, kept in ((320, 399, True), (320, 401, False), (640, 401, True), (640, 721, False)):
        state.view_w = view_w
        b = _bubble_at(state, x, 100)
        b.life, b.cls = 0, 0
        state.tick_count = 3
        step_bubbles(state, state.support)
        assert (b in state.bubbles) is kept, (view_w, x)


# --- B7: water, respawn, persistence --------------------------------------------------------


def test_the_water_splashes_a_crossing_bubble_and_limits_its_fall(state) -> None:
    surf = 500
    water = Water(x=0, y=surf)
    b = _bubble_at(state, 1000, 500)
    b.y16, b.vy16 = (500 << 16) + 0xC000, 0x8000  # next integer y 501: falls in
    assert entity_rule(surf, b.y16, b.vy16) == (True, False)
    state.entities.water = water
    step_flagged(state, water)
    assert water.n_splashes == 1
    b.y16, b.vy16 = (500 << 16) + 0x3000, 0x4000  # rising... no crossing at 0.25 px/tick
    step_flagged(state, water)
    assert water.n_splashes == 1
    # deep and falling faster than 0.25: slowed to 0.5, vx := 0
    b.y16, b.vy16, b.vx16 = (545 << 16), 0x6000, 123
    step_flagged(state, water)
    assert (b.vy16, b.vx16) == (0x8000, 0)
    # the bob's +-0.25 is not above the limit
    b.y16, b.vy16 = (545 << 16), 0x4000
    step_flagged(state, water)
    assert b.vy16 == 0x4000
    b.vy16 = -0x4000
    step_flagged(state, water)
    assert b.vy16 == -0x4000


def test_respawn_clears_the_bubble_and_the_state_but_the_count_persists(tmp_path: Path) -> None:
    s = _armed(tmp_path, count=3)
    s.tick(PRESS)
    for _ in range(19):
        s.tick(IDLE)
    assert s.bubbles and s.player.bui1_active
    s.bubble_bursts.append([[0, 0, 0, 0]])
    s.respawn()
    assert s.bubbles == [] and s.bubble_bursts == []
    assert not s.player.bui1_active and not s.player.bui1_tag
    assert s.weapon_counts[4] == 2 and s.weapon_select == 4


def test_snapshot_round_trips_every_bubble_field_and_the_rider(tmp_path: Path) -> None:
    s = _armed(tmp_path)
    s.tick(PRESS)
    for _ in range(40):
        s.tick(IDLE)
    (b,) = s.bubbles
    s.bubble_bursts.append([[1 << 16, 2 << 16, 3, -4], [5, 6, 7, 8]])
    s.support.rider = b
    snap = capture(s)
    assert snap.bubbles == ((b.x16, b.y16, b.vx16, b.vy16, b.pos, b.life, b.bob, b.cls),)
    assert snap.support[0] >= 0  # the rider is numbered among the platforms
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again == snap
    fresh = _armed(_sub(tmp_path, "f"))
    restore(fresh, again)
    (c,) = fresh.bubbles
    assert (c.x16, c.y16, c.vx16, c.vy16, c.pos, c.life, c.bob, c.cls) == snap.bubbles[0]
    assert fresh.bubble_bursts == [[[1 << 16, 2 << 16, 3, -4], [5, 6, 7, 8]]]
    assert fresh.support.rider is c
    assert capture(fresh) == snap
    old = snap.to_dict()
    del old["bubbles"], old["bubble_bursts"]
    assert Snapshot.from_dict(old).bubbles == ()  # old saves load


# --- draw (§2.45.i) -------------------------------------------------------------------------


class _Fb:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def blit_sprite(self, indices, w, h, palette, x, y) -> None:
        self.calls.append((indices, w, h, palette, x, y))


def _layer(dx, dy, slot, tag):
    from lomax_modern.engine.hud import HudSprite

    return HudSprite(dx, dy, 1, 1, (tag,), slot)


def test_every_layer_is_drawn_through_its_own_slot_unmirrored_and_debris_has_no_offset(state) -> None:
    from lomax_modern.engine.level import SpriteClip

    state.player.facing = -1  # never mirrored whatever the hero's facing
    b = _bubble_at(state, 100, 200)
    b.pos = 2 << 8
    # asymmetric: layer 0 on slot 5, layer 1 on slot 7, neither equal to the clip's slot 6
    poses = tuple((_layer(-20 + i, -11, 5, i), _layer(3, 4, 7, 40 + i)) for i in range(4))
    boom = SpriteClip(0, tuple((_layer(-6 * (i + 1), -6, 6 + i, 10 + i),) for i in range(3)), 6)
    level = SimpleNamespace(bubble_clip=SpriteClip(33, poses, 6), bubble_boom_clip=boom)
    state.bubble_bursts = [[[50 << 16, 60 << 16, 0, 0], [70 << 16, 80 << 16, 0, 0]]]
    fb = _Fb()
    draw_bubbles(fb, level, state, lambda slot: ("pal", slot), 10, 20)
    assert fb.calls[0] == ((2,), 1, 1, ("pal", 5), 100 - 10 - 18, 200 - 20 - 11)
    assert fb.calls[1] == ((42,), 1, 1, ("pal", 7), 100 - 10 + 3, 200 - 20 + 4)  # layer 2, own slot
    assert fb.calls[2][3:] == (("pal", 6), 50 - 10, 60 - 20)  # no layer offset on the debris
    assert fb.calls[3][3:] == (("pal", 7), 70 - 10, 80 - 20)  # its own chunk's slot
    assert draw_bubbles(fb, SimpleNamespace(bubble_clip=None, bubble_boom_clip=None), state, None, 0, 0) is None


def test_the_bubble_is_a_registered_family_after_the_others() -> None:
    from lomax_modern.engine.platforms import FAMILIES

    assert FAMILIES[-1].name == "bubble"
    assert Input() == IDLE and PRESS.weapon
