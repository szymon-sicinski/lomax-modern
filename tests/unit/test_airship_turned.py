"""The turned pictures of 5.1's fight and the rock that breaks (docs/file-formats.md §2.63.r).
Synthetic fixtures only; [M] numbers are those of the original's run described there."""

from __future__ import annotations

import random
from fractions import Fraction
from math import floor

import pytest

from lomax_modern.engine import airship as ak
from lomax_modern.engine import turnsprite as ts
from lomax_modern.engine.airship import BELOW, FRONT, Bomb, Child, Rubble
from lomax_modern.engine.level import HudSprite
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer, Palette565, new_framebuffer
from tests.fixtures.lv31 import SIX_STONES, airship_level, run, started
from tests.unit.test_airship import Stub
from tests.unit.test_airship_draw import BOSS_PIXELS, Pal, draw


@pytest.fixture
def level(tmp_path):
    return airship_level(tmp_path, boom=SIX_STONES)


# --- the rock breaks into its six stones ----------------------------------------------------------


def _strike(level, view_w: int = 320, rock_dx: int = 100):
    """A rock ``rock_dx`` px into the view, marked by a bomb in this tick."""
    state, a = started(level, view_w=view_w)
    a.children = [Child(ak.OBSTACLE, state.camera.cam_x + rock_dx, 216)]
    b = Bomb(a.children[0].x, 216, a.children[0].x, 0, c=ak.trunc_div(60000, 1000) - 29)
    a.bombs = [b]
    ak.update_children(state, a)
    assert b.branch == 1 and a.children[0].hit
    a.bombs = []
    return state, a


def _front(state, *, view_w: int = 320) -> dict:
    cam = state.camera
    return draw(state, FRONT, origin=(-cam.cam_x, -cam.cam_y), size=(view_w, 240))


def test_a_struck_rock_breaks_a_tick_later_exactly_where_it_stood(level) -> None:
    state, a = _strike(level)
    assert len(a.children) == 1 and not a.rubble and not a.explosions  # whole on the tick of the strike
    cam = state.camera
    whole = draw(state, ak.BEHIND, origin=(-cam.cam_x, -cam.cam_y), size=(320, 240))
    rng, drops = a.rng.state, len(state.sounds)
    ak.update_children(state, a)
    assert a.children == [] and [len(rb.stones) for rb in a.rubble] == [6]
    assert _front(state) == whole and len(whole) == 18  # the six stones, no blast yet
    assert len(a.explosions) == 1 and a.explosions[0].age == 0 and a.explosions[0].hurting
    assert len(state.sounds) == drops + 1  # the blast's sound, none of the stones
    assert a.rng.state == rng  # the Airship's own draws do not move
    ak.update_children(state, a)
    assert set(whole) != set(_front(state)) and any(v // 1000 == 8 for v in _front(state).values())


@pytest.mark.parametrize("r, vx, vy", [(0, -2.0, -3.90625), (31, 1.875, -6.328125)])
def test_the_stones_fly_apart_and_fall(level, r: int, vx: float, vy: float) -> None:
    state, a = _strike(level)
    state.boom_rand = Stub(r)
    ak.update_children(state, a)
    stones = a.rubble[0].stones
    start = [(s[0] / 65536, s[1] / 65536) for s in stones]
    rock = a.explosions[0]
    assert start == [(rock.x + dx, rock.y + dy) for _s, dx, dy, *_r in SIX_STONES]  # stored order
    assert all((s[2] / 65536, s[3] / 65536) == (vx, vy) for s in stones)
    for _ in range(20):
        ak.update_children(state, a)
    drag = (1 if vx < 0 else -1) / 256
    for (x0, y0), s in zip(start, stones):
        assert s[0] / 65536 == x0 + 20 * vx + drag * 210
        assert s[1] / 65536 == y0 + 20 * vy + 0.1875 * 210


#: [M] one rock of the original: the stones' offsets and first velocities (16.16), at screen (85, 216)
ROCK = ((0, -8), (-7, -60), (-9, -53), (-10, -42), (-14, -34), (-20, -21))
SPEED = (
    (90112, -358400), (90112, -266240), (-49152, -307200),
    (-8192, -291840), (98304, -373760), (-90112, -291840),
)  # fmt: skip


def test_the_stones_live_as_long_as_the_originals(level) -> None:
    state, _a = started(level, cam_x=501)
    state.tick_count = 1
    stones = [[(586 + dx) << 16, (216 + dy) << 16, *v] for (dx, dy), v in zip(ROCK, SPEED)]
    rb = Rubble(586, 216, stones)
    for k in range(1, 200):
        state.camera.cam_x += 1
        state.tick_count += 1
        if not ak._update_rubble(state, rb):
            break
        if k == 1:
            assert stones[1] == [int(580.37109375 * 65536), int(152.125 * 65536), 89856, -253952]
    assert k == 79  # [M] drawn in 79 ticks, the first of them unmoved


def test_the_stones_vanish_and_a_wide_view_keeps_them_to_its_own_edge(level) -> None:
    for view_w, rock_dx, lasts in ((320, 100, True), (426, 400, True), (320, 400, False)):
        state, a = _strike(level, view_w, rock_dx)
        state.boom_rand = Stub(16)
        ak.update_children(state, a)
        a.explosions = []
        ak.update_children(state, a)
        assert bool(a.rubble) is lasts
        n = 0
        while a.rubble:
            ak.update_children(state, a)
            n += 1
            assert n < 120
        assert not a.rubble and (n > 50) is lasts


def test_the_stones_survive_a_snapshot_and_old_saves_load(level) -> None:
    state, a = _strike(level)
    ak.update_children(state, a)
    ak.update_children(state, a)
    snap = Snapshot.from_dict(capture(state).to_dict())
    want = [(rb.x, rb.y, [list(s) for s in rb.stones]) for rb in a.rubble]
    a.rubble.clear()
    restore(state, snap)
    a = state.entities.airship
    assert [(rb.x, rb.y, rb.stones) for rb in a.rubble] == want
    ak.update_children(state, a)  # they go on moving
    old = capture(state)
    object.__setattr__(old, "airship", old.airship[:-1])  # a save made before this change
    restore(state, old)
    assert state.entities.airship.rubble == []


# --- the tilt and the spin ------------------------------------------------------------------------


def test_the_balloon_is_drawn_with_the_sways_angle_over_a_whole_period(level, monkeypatch) -> None:
    state, a = started(level)
    a.vent_mask = 0
    shown = []
    monkeypatch.setattr(
        ak, "draw_turned", lambda _fb, _p, _l, x, y, size, angle, *_a, **_k: shown.append((size, angle))
    )
    angles = []

    def each(_n: int) -> None:
        shown.clear()
        a.smoke, a.bombs = [], []
        ak.draw_airship(Framebuffer(8, 8), state, Pal, state.camera.cam_x, 50, BELOW)
        assert shown == [(a.distance, a.angle)] * 4  # the body and the holes turn together
        angles.append(a.angle)

    run(state, 180, hero_x=250, each=each)
    assert angles[:10] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]  # [M] the first ticks
    assert angles[19] == 15 and angles[59] == -14 and angles[20:100] == angles[100:180]
    assert max(angles) == 15 and min(angles) == -14


def test_a_struck_bomb_turns_once_in_64_ticks_counter_clockwise(level) -> None:
    state, a = started(level)
    a.children = [Child(ak.OBSTACLE, 100, 216)]
    b = Bomb(100, 216, 100, 0, c=40)
    while not b.branch:
        assert b.angle == 0 and ak.update_bomb(state, a, b)
    seen = [b.angle]
    for _ in range(64):
        ak.update_bomb(state, a, b)
        seen.append(b.angle)
    assert seen == [16 * i for i in range(65)] and seen[-1] % 1024 == 0
    a.bombs, a.smoke = [Bomb(0, 0, 0, 0, size=1000, branch=1)], []
    upright = draw(state, FRONT)
    assert upright == {(0, -4): 7019, (1, -4): 7020, (0, -3): 7021}
    a.bombs[0].angle = 256  # a quarter: up becomes left.  Texels 0 ... W - 1 fill W pixels [V].
    left = draw(state, FRONT)
    assert left and all(x < 0 for x, _y in left)
    a.bombs[0].angle = 768
    assert draw(state, FRONT) and all(x >= 0 for x, _y in draw(state, FRONT))


def test_a_vent_turns_with_the_picture(level) -> None:
    state, a = started(level)
    a.vent_mask, a.x16, a.y16, a.distance, a.angle = 0x0C, 500 << 16, 100 << 16, 1015, 13
    state.tick_count = 3
    ak._vent_smoke(state, a)
    assert [(s.x - 500, s.y - 100) for s in a.smoke] == [(-8, 0)]  # [M]
    a.smoke, a.vent_mask, a.angle = [], 0x0A, 256
    ak._vent_smoke(state, a)
    assert [(s.x - 500, s.y - 100) for s in a.smoke] == [(-26, 1)]  # (-1, -26) a quarter turned


def test_a_struck_bombs_puff_is_in_front_of_it_and_the_stones_over_the_blast(level) -> None:
    state, a = started(level)
    a.bombs = [Bomb(0, 0, 0, 0, size=900, branch=1, angle=1024 + 16)]
    a.smoke = [ak.Smoke(0, 3 << 16, 950, bomb_layer=True)]
    order = []
    fb = Framebuffer(40, 40)
    fb.blit_sprite = lambda *_a: order.append("puff")
    fb._draw_stamp = lambda *_a: order.append("bomb")
    ak.draw_airship(fb, state, Pal, -20, -20, BELOW)
    assert order == ["bomb", "puff"]
    sizes, a.form = [], ak.BIG  # no balloon
    a.smoke, a.bombs = [], [Bomb(0, 0, 0, 0, size=905), Bomb(0, 0, 0, 0, size=940, branch=1, angle=16)]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ak, "draw_turned", lambda _fb, _p, _l, _x, _y, size, *_a, **_k: sizes.append(size))
        ak.draw_airship(fb, state, Pal, -20, -20, BELOW)
    assert sizes == [940, 905]  # one layer, but a turned sprite goes one bucket lower
    a.bombs, a.smoke = [], []
    a.explosions = [ak.Explosion(0, 0, age=1)]
    a.rubble = [Rubble(0, 0, [[-3 << 16, -2 << 16, 0, 0] for _ in SIX_STONES])]
    assert draw(state, FRONT)[(-3, -2)] == 4061  # stone 0, which the queue paints last


# --- the turned blit ------------------------------------------------------------------------------

PALETTE = Palette565(0, tuple(range(256)))


def _sprite(rnd: random.Random, w: int, h: int, dx: int, dy: int) -> HudSprite:
    return HudSprite(dx, dy, w, h, tuple(rnd.choice((0, *range(1, 256))) for _ in range(w * h)))


def _reference(sp, size: int, angle: int) -> dict:
    """pixel -> the texel coordinates ``(u, v)`` at its centre, by exact arithmetic."""
    a, b, _c, d = ts.corners(sp, size, angle)
    e1, e2 = (b[0] - a[0], b[1] - a[1]), (d[0] - a[0], d[1] - a[1])
    det = e1[0] * e2[1] - e2[0] * e1[1]
    um, vm = (sp.width - 1, sp.height - 1) if angle % 1024 else (sp.width, sp.height)
    half = Fraction(1, 2) if angle % 1024 else 0
    out = {}
    for y in range(-90, 90):
        for x in range(-90, 90):
            rx, ry = x + half - a[0], y + half - a[1]
            u, v = (rx * e2[1] - ry * e2[0]) * um / det, (ry * e1[0] - rx * e1[1]) * vm / det
            if 0 <= u < um and 0 <= v < vm:
                out[x, y] = (u, v)
    return out


@pytest.mark.parametrize("size, angle", [(1000, 0), (1015, 0), (640, 0), (1000, 15), (1337, -14), (700, 3),
                                         (1000, 256), (902, 80), (640, 400), (1030, 1000)])  # fmt: skip
def test_the_blit_samples_the_nearest_texel_of_the_turned_quad(size: int, angle: int) -> None:
    sp = _sprite(random.Random(size + angle), 23, 31, -9, -17)
    fb = Framebuffer(180, 180, fill=-1)
    ts.draw_turned(fb, PALETTE, sp, 90, 90, size, angle)
    ref = _reference(sp, size, angle)
    inexact = 0
    for y in range(-90, 90):
        for x in range(-90, 90):
            got = fb.pixel(x + 90, y + 90)
            if (x, y) not in ref:
                assert got == -1
                continue
            u, v = ref[x, y]
            tol = Fraction(1, 5)  # the row slices keep a column to 1/8 px
            texels = {
                sp.indices[floor(v) * 23 + min(22, max(0, floor(u + t)))] or -1 for t in (-tol, 0, tol)
            }
            assert got in texels, (x, y, float(u), float(v))
            inexact += got != (sp.indices[floor(v) * 23 + floor(u)] or -1)
    assert inexact <= len(ref) // 5 and (angle % 1024 or not inexact)


def test_an_upright_full_size_sprite_is_the_plain_blit() -> None:
    sp = _sprite(random.Random(1), 23, 31, -9, -17)
    a, b = Framebuffer(100, 100), Framebuffer(100, 100)
    ts.draw_turned(a, PALETTE, sp, 20, 95, 1000, 0)
    b.blit_sprite(sp.indices, 23, 31, PALETTE, 11, 78)
    assert a.pixels == b.pixels and any(a.pixels)


@pytest.mark.parametrize("x", [60, 5])  # whole, and cut by the left edge
def test_a_turned_sprite_in_a_1x_array_of_words_is_the_same_picture(x: int) -> None:
    sp = _sprite(random.Random(4), 23, 31, -9, -17)
    plain, words = Framebuffer(120, 120), new_framebuffer(120, 120, 0, 1, words=True)
    ts.draw_turned(plain, PALETTE, sp, x, 60, 1015, 13)
    ts.draw_turned(words, PALETTE, sp, x, 60, 1015, 13)
    assert list(words.pixels) == plain.pixels and any(plain.pixels)


@pytest.mark.parametrize("k", [2, 4])
@pytest.mark.parametrize("size, angle", [(1015, 13), (1015, -14), (870, 160)])
def test_a_scaled_frame_has_the_same_shape_in_the_same_place(k: int, size: int, angle: int) -> None:
    sp = HudSprite(-20, -30, 40, 44, (7,) * (40 * 44))
    one, big = Framebuffer(120, 120), new_framebuffer(120, 120, 0, k)
    ts.draw_turned(one, PALETTE, sp, 60, 60, size, angle)
    ts.draw_turned(big, PALETTE, sp, 60, 60, size, angle)
    n = sum(map(bool, one.pixels))
    assert sum(map(bool, big.pixels)) == pytest.approx(n * k * k, rel=0.03)
    inner = {(x, y) for y in range(1, 119) for x in range(1, 119)
             if all(one.pixel(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1))}  # fmt: skip
    assert inner and all(big.pixel(x, y) for x, y in inner)


@pytest.mark.parametrize("k", [1, 2, 4])
@pytest.mark.parametrize("x, y", [(3, 100), (117, 10), (60, 60), (-5, 60)])
def test_a_cropped_build_shows_the_same_pixels(k: int, x: int, y: int) -> None:
    sp = _sprite(random.Random(5), 40, 44, -20, -30)
    a, b = new_framebuffer(120, 120, 0, k), new_framebuffer(120, 120, 0, k)
    ts.draw_turned(a, PALETTE, sp, x, y, 1990, 9)
    ts.draw_turned(b, PALETTE, sp, x, y, 1990, 9, crop=True)
    assert list(a.pixels) == list(b.pixels) and any(a.pixels)


# --- the cost: how many pictures are built per frame ----------------------------------------------


def test_a_hovering_balloon_builds_nothing_once_it_swayed(level) -> None:
    state, a = started(level)
    a.vent_mask = 0x0C  # body and one hole
    ts.TILTED.clear()
    fb = Framebuffer(320, 240)
    per_frame = []

    def each(_n: int) -> None:
        before = ts.TILTED.builds
        ak.draw_airship(fb, state, Pal_cached, state.camera.cam_x, 0, BELOW)
        per_frame.append(ts.TILTED.builds - before)

    run(state, 700, hero_x=250, each=each)
    assert max(per_frame) <= 2  # never more than one per shown layer
    assert sum(per_frame[500:]) == 0  # hovering (size 1015): every tilt is ready
    assert len(ts.TILTED.entries) <= ts.TILTED.limit


def test_the_second_bomb_builds_nothing(level) -> None:
    state, a = started(level)
    ts.SPUN.clear()
    fb = Framebuffer(320, 240)

    def fly() -> int:
        before = ts.SPUN.builds
        b = Bomb(100, 100, 100, 0)
        a.bombs = [b]
        while ak.update_bomb(state, a, b):
            b.x = 100
            for bucket in (BELOW, FRONT):
                ak.draw_airship(fb, state, Pal_cached, 0, 0, bucket)
        return ts.SPUN.builds - before

    state.camera.cam_x = 0
    a.form = ak.BIG
    assert 0 < fly() <= 149 and fly() == 0


def test_a_picture_is_built_once_wherever_it_is_drawn() -> None:
    sp = _sprite(random.Random(3), 23, 31, -9, -17)
    ts.SPUN.clear()
    for x, y in ((60, 60), (61, 60), (5, 118)):
        ts.draw_turned(Framebuffer(120, 120), PALETTE, sp, x, y, 1015, 13)
    assert (ts.SPUN.builds, ts.SPUN.hits) == (1, 2)


_PALS: dict = {}


def Pal_cached(slot):
    return _PALS.setdefault(slot, Pal(slot))


def test_the_upright_balloon_is_still_the_whole_clip(level) -> None:
    state, a = started(level)
    a.x16 = a.y16 = a.angle = 0
    a.distance, a.vent_mask = 1000, 0
    assert draw(state, BELOW) == BOSS_PIXELS
    a.angle = 15
    assert draw(state, BELOW) != BOSS_PIXELS
