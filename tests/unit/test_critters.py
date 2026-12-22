"""FL29: ambient critters (docs/file-formats.md §2.19), over synthetic worlds only.

Expected numbers come from the spec (§2.19.b-d, f, h), never from the code under test.
Physics tests inject the random values with :class:`Seq`; tick-level tests go through
``GameState.tick``.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine import critters as cr
from lomax_modern.engine.critters import (
    Beestje,
    Bird,
    CritterRng,
    Critters,
    UfoSpawner,
    make_ufo_bug,
    step_beestje,
    step_bird,
    step_critters,
)
from lomax_modern.engine.level import CritterClip
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)

ONE = 65536


class Seq:
    """A scripted random source: returns the given values, then fails loudly."""

    def __init__(self, *values: int) -> None:
        self.values = list(values)

    def next(self) -> int:
        return self.values.pop(0)


# --- the random source (§2.19.f, KAT e) -------------------------------------------------------


def test_rng_known_answer_seed_1() -> None:
    rng = CritterRng(1)
    assert [rng.next(), rng.next(), rng.next()] == [41, 18467, 6334]


def test_rng_stays_15_bits_and_seed_is_fixed() -> None:
    rng = CritterRng()
    assert all(0 <= rng.next() <= 0x7FFF for _ in range(1000))
    assert CritterRng().state == cr.CRITTER_SEED


# --- birds (§2.19.b, KAT a/b) -------------------------------------------------------------------


def _bird(x: int, y: int) -> Bird:
    return Bird(0, 0, 1, x16=x << 16, y16=y << 16)


def test_bird_reseed_kat_a_left_entry() -> None:
    bird = _bird(-1000, 0)
    step_bird(bird, Seq(4, 7, 10, 0, 33, 16), 100, 24)
    assert bird.clip == "EINS" and not bird.mirrored
    assert bird.vx16 == 55296  # +0.84375
    assert bird.vy16 == -4096  # -0.0625
    # after the same tick's move: x 70.84375, y 126.9375
    assert bird.x16 == (70 << 16) + 55296 and bird.x == 70
    assert bird.y16 == (127 << 16) - 4096 and bird.y == 126


def test_bird_reseed_kat_a_right_entry_is_mirrored() -> None:
    bird = _bird(-1000, 0)
    step_bird(bird, Seq(4, 7, 10, 4, 33, 16), 100, 24)
    assert bird.mirrored and bird.vx16 == -55296
    assert bird.x16 == (450 << 16) - 55296  # x 450 at re-seed, then moved by vx


def test_bird_clip_by_bit_2_of_first_draw() -> None:
    a, b = _bird(-1000, 0), _bird(-1000, 0)
    step_bird(a, Seq(4, 0, 0, 0, 0, 0), 0, 0)
    step_bird(b, Seq(3, 0, 0, 0, 0, 0), 0, 0)
    assert (a.clip, b.clip) == ("EINS", "ZWEI")


def test_bird_reseed_keeps_fraction_words() -> None:
    bird = Bird(0, 0, 1, x16=(-1000 << 16) | 0x1234, y16=(5 << 16) | 0x4321)
    step_bird(bird, Seq(0, 0, 0, 0, 0, 0), 0, 0)
    # vx = 0.625 -> 0xA000; the old fraction words survive the re-seed
    assert bird.x16 == (-20 << 16) + 0x1234 + 0xA000
    assert bird.y16 == (70 << 16) + 0x4321


class Boom:
    def next(self) -> int:  # a draw would mean an unwanted re-seed
        raise AssertionError("re-seeded")


@pytest.mark.parametrize(
    ("x", "y", "reseeds"),
    [
        (520, 24, False),  # x - plane.x = 420
        (521, 24, True),  # 421
        (0, 24, False),  # -100
        (-1, 24, True),  # -101
        (300, 4, False),  # y - plane.y = -20
        (300, 3, True),  # -21
    ],
)
def test_bird_window_edges_kat_b(x: int, y: int, reseeds: bool) -> None:
    bird = _bird(x, y)
    assert cr.bird_needs_reseed(bird, 100, 24) is reseeds
    if not reseeds:
        step_bird(bird, Boom(), 100, 24)
    else:
        step_bird(bird, Seq(*[0] * 6), 100, 24)


def test_bird_first_tick_reseeds_from_start_x() -> None:
    assert cr.BIRD_START_X == -1000
    assert cr.bird_needs_reseed(_bird(cr.BIRD_START_X, 0), 0, 0)


def test_bird_vx_vy_ranges_over_many_draws() -> None:
    rng = CritterRng(7)
    for _ in range(500):
        bird = _bird(-1000, 0)
        cr.reseed_bird(bird, rng, 0, 0)
        assert ONE * 0.625 <= abs(bird.vx16) <= ONE * 1.09375
        assert -31 * 256 <= bird.vy16 <= 0
        assert 70 <= bird.y <= 70 + 63
        assert (-51 <= bird.x <= -20) or (340 <= bird.x <= 371)


def test_bird_animation_rates() -> None:
    a, b = _bird(0, 0), _bird(0, 0)
    a.clip, b.clip = "EINS", "ZWEI"
    for _ in range(29):
        step_bird(a, Boom(), 0, 0)
        step_bird(b, Boom(), 0, 0)
    assert a.phase == (70 * 29) % (8 << 8)
    assert b.phase == (73 * 29) % (8 << 8)


# --- ufos (§2.19.d, KAT c) ------------------------------------------------------------------------

L1_VY0 = -131000


def _spawner(interval: int = 10, vx0: int = 0, vy0: int = L1_VY0) -> UfoSpawner:
    return UfoSpawner(0, 260, 487, interval, vx0, vy0, cr.UFO_DEFAULT_CLIPS)


def test_ufo_bug_from_below_kat_c() -> None:
    bug = make_ufo_bug(_spawner(), Seq(200, 6, 63, 255, 0), 0, 336, 1)
    assert bug.clip == "DREI"  # 200 mod 3 = 2 under the [H] file order
    assert bug.depth == 152
    assert bug.vy16 == -22456
    assert (bug.x, bug.y) == (330, 586)
    assert bug.ax16 == -512 and bug.mirrored
    low = make_ufo_bug(_spawner(), Seq(200, 6, 0, 255, 0), 0, 336, 1)
    assert low.vy16 == -151480


def test_ufo_scale_and_params_from_placement() -> None:
    assert cr.UFO_VEL_SCALE == 655
    assert 10 * 0 * cr.UFO_VEL_SCALE == 0 and -200 * cr.UFO_VEL_SCALE == L1_VY0


@pytest.mark.parametrize(
    ("r2", "depth"), [(0, 147), (1, 148), (2, 152), (3, 154), (6, 152), (7, 154)]
)
def test_ufo_depth_buckets(r2: int, depth: int) -> None:
    assert make_ufo_bug(_spawner(), Seq(0, r2, 0, 0, 0), 0, 0, 1).depth == depth


def test_ufo_clip_index_is_r1_low_byte_mod_count() -> None:
    clips = [
        make_ufo_bug(_spawner(), Seq(r, 0, 0, 0, 0), 0, 0, 1).clip
        for r in (0, 1, 2, 3, 256)
    ]
    assert clips == ["EINS", "ZWEI", "DREI", "EINS", "EINS"]  # 256 & 255 = 0


def test_ufo_vy_and_ax_ranges_over_many_draws() -> None:
    rng = CritterRng(99)
    sp = _spawner()
    vys, axs = [], []
    for _ in range(2000):
        bug = make_ufo_bug(sp, rng, 0, 0, 1)
        vys.append(bug.vy16)
        axs.append(bug.ax16)
        assert -10 <= bug.x <= 330 and bug.y == 250 and bug.ay16 == 0
    assert min(vys) >= -151480 and max(vys) <= -22456
    assert min(axs) >= -512 and max(axs) <= 31 * 32 - 512
    assert (min(vys), max(vys)) == (
        -151480,
        -22456,
    )  # both extremes reached by 2000 draws
    assert min(axs) == -512 and max(axs) == 480


def test_ufo_bug_from_a_side_branch() -> None:
    # |vy0| <= |vx0|: from the left when vx0 > 0
    left = make_ufo_bug(_spawner(vx0=65536, vy0=0), Seq(0, 0, 0, 31, 200, 3), 50, 60, 1)
    assert left.x == 40 and left.y == 60 + 200
    assert left.vx16 == 65536 + 31 * 4096 - 65536
    assert left.ay16 == 3 * 64 + 256 and left.ax16 == 0
    right = make_ufo_bug(_spawner(vx0=-65536, vy0=0), Seq(0, 0, 0, 0, 7, 0), 50, 60, 1)
    assert right.x == 50 + 330 and right.y == 67
    assert right.vx16 == -(65536 + 0 - 65536)
    assert right.vy16 == -0x5000


def test_ufo_child_tick_order() -> None:
    bug = cr.UfoBug(0, 0, 100, -200, 7, 3, "EINS", 147, False, 1)
    cr.step_ufo_bug(bug)
    # vy -= ay, vx += ax, then move
    assert (bug.vy16, bug.vx16) == (-203, 107)
    assert (bug.x16, bug.y16) == (107, -203)


def test_spawn_interval_constants_pinned() -> None:
    assert cr.UFO_BUG_CAP == 61
    assert cr.UFO_DEPTHS == (147, 148, 152, 154)
    assert cr.UFO_VY_STEP16 == 2048 and cr.UFO_VY_BIAS16 == 0x5000
    assert cr.RELEASE_PERIOD == 3 and cr.RELEASE_PHASE == 0


# --- the synthetic world -------------------------------------------------------------------------

W, H, FLOOR_ROW = 40, 15, 10
SURFACE = (FLOOR_ROW + 1) * 16
RECORDS = [
    ("Start", 0, []),
    ("Beestjes", 0, []),
    ("Ufos", 3 << 4, []),
    ("ScrollMap", 7 << 4, []),
    ("Birds", 0, []),
]
START, BEES, UFOS, SCROLL, BIRDS = range(5)


def _gnmy(entries) -> bytes:
    data = gnmy_entries_payload(entries, trailer=0)
    return data + b"\0" * (-len(data) % 4)


def _world(
    tmp_path: Path, beestjes=(), ufos=(), birds=(), ufo_params=(10, 0, 65336)
) -> Path:
    cells = [
        (0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for col in range(W)
    ]
    play = [(START, 64, SURFACE, 0, (), None)]
    play += [(BEES, x, y, 0, (), None) for x, y in beestjes]
    play += [(UFOS, x, y, 0, ufo_params, None) for x, y in ufos]
    back = [(SCROLL, 0, 0, 0, (0, 25, 0, 5, 0, 24, 0), None)]
    back += [(BIRDS, x, y, 0x4000, (), None) for x, y in birds]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(RECORDS)),
        ("PARA", b"\0" * 8),
    ]
    for w, h, cs, gnmy in ((W, H, cells, play), (4, 4, None, back)):
        chunks += [
            ("HEAD", head_payload(w * 2, h * 2)),
            ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
            ("MAP", map_payload(w * 2, h * 2, cells=cs)),
            ("GNMY", _gnmy(gnmy)),
        ]
    chunks += [
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _state(tmp_path: Path, **kw):
    state = new_game_state(load_level(_world(tmp_path, **kw), backdrop_planes=(1,)))
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=0)
    return state


def _run(state, ticks: int) -> None:
    for _ in range(ticks):
        step_critters(state)
        state.tick_count += 1


def test_placements_become_critters(tmp_path: Path) -> None:
    state = _state(
        tmp_path,
        beestjes=[(100, SURFACE)] * 3,
        ufos=[(100, 100)],
        birds=[(75, 122), (97, 105)],
    )
    c = state.critters
    assert (len(c.birds), len(c.spawners), len(c.beestjes)) == (2, 1, 3)
    s = c.spawners[0]
    assert (s.interval, s.vx0, s.vy0) == (10, 0, -131000)
    assert all(b.x == -1000 and b.backdrop == 0 for b in c.birds)
    assert (c.birds[0].y, c.birds[1].y) == (122, 105)


def test_spawn_interval_is_exactly_ten_ticks(tmp_path: Path) -> None:
    state = _state(tmp_path, ufos=[(100, 100)])
    counts = []
    for _ in range(60):
        _run(state, 1)
        counts.append(len(state.critters.bugs))
    # tick 0 spawns the spawner; its update starts on tick 1; the first child is the 10th update
    assert (
        counts.index(1) == 10
    )  # 11th tick (0-based index 10): 10 ticks after appearing
    assert counts[9] == 0 and counts[10] == 1 and counts[19] == 1 and counts[20] == 2
    assert counts[49] == 4 and counts[50] == 5


def test_spawner_interval_follows_p0(tmp_path: Path) -> None:
    state = _state(tmp_path, ufos=[(100, 100)], ufo_params=(3, 0, 65336))
    _run(state, 14)
    assert (
        len(state.critters.bugs) == 4
    )  # appears tick 0; children on updates 3, 6, 9, 12


@pytest.mark.parametrize(("live", "after"), [(59, 60), (60, 61), (61, 61), (62, 62)])
def test_bug_cap_60_61_62(tmp_path: Path, live: int, after: int) -> None:
    state = _state(tmp_path, ufos=[(100, 100)], ufo_params=(1, 0, 65336))
    c = state.critters
    c.spawners[0].alive, c.spawners[0].countdown = True, 1
    state.tick_count = 1  # no release pass on this tick
    c.bugs = [
        cr.UfoBug(100 << 16, 100 << 16, 0, 0, 0, 0, "EINS", 147, False, i)
        for i in range(live)
    ]
    before = c.rng.state
    step_critters(state)
    assert len(c.bugs) == after  # a full pool (>= 61) skips the spawn
    assert (c.rng.state != before) == (live < 61)  # skipped silently: no draw


def test_class0_window_edges() -> None:
    f = cr.in_class0_window
    assert f(-80, -80, 0, 0) and f(400, 320, 0, 0)
    assert not f(-81, 0, 0, 0) and not f(401, 0, 0, 0)
    assert not f(0, -81, 0, 0) and not f(0, 321, 0, 0)


def test_bug_released_outside_window_and_spawner_rearms(tmp_path: Path) -> None:
    state = _state(tmp_path, ufos=[(100, 100)])
    _run(state, 12)
    c = state.critters
    assert c.spawners[0].alive and c.bugs
    state.camera = CameraRig(
        cam_y_fp=2000 << 16, speed_fp=0, cam_x=0
    )  # far below: all outside
    _run(state, 3)  # includes a tick % 3 == 0
    assert not c.spawners[0].alive and not c.bugs
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=0)
    state.tick_count = 100  # tick % 4 == 0: the spawn pass
    _run(state, 1)
    assert c.spawners[0].alive and c.spawners[0].countdown == 10


# --- beestjes (§2.19.c, KAT d) -------------------------------------------------------------------


class Floor:
    """A level stub whose floor probe answers from a function."""

    def __init__(self, surface: int | None = 100) -> None:
        self.surface = surface

    def floor_probe(self, x: int, y: int, rows: int = 4):
        return None if self.surface is None else (self.surface, 0, False)


FAR_HERO = SimpleNamespace(x=5000.0, y=5000.0, width=12, height=14)


def _be(**kw) -> Beestje:
    be = Beestje(
        0, 50, 100, alive=True, x16=50 << 16, y16=100 << 16, vx16=8192, clip="EINS"
    )
    be.life, be.walk, be.pause, be.turn = 300, 50, 40, 400
    for k, v in kw.items():
        setattr(be, k, v)
    return be


def test_beestje_init_draw_order_and_ranges() -> None:
    be = Beestje(0, 50, 100)
    cr.init_beestje(be, Seq(1, 1, 7, 31, 15, 31), 5)
    assert (be.clip, be.vx16) == ("EINS", 8192)
    assert (be.life, be.walk, be.pause, be.turn) == (660, 340, 180, 650)
    assert be.mirrored and (be.x, be.y) == (50, 100) and be.alive and be.seq == 5
    cr.init_beestje(be, Seq(0, 0, 0, 0, 0, 0), 6)
    assert (be.clip, be.vx16) == ("DREI", -8192)
    assert (be.life, be.walk, be.pause, be.turn) == (240, 30, 30, 30)
    assert not be.mirrored


def test_beestje_take_off_kat_d() -> None:
    be = _be(clip="EINS")
    cr.beestje_take_off(be, Seq(0, 16))
    assert (be.clip, be.vy16, be.ax16, be.life) == ("ZWEI", -ONE, 0, -1)
    be = _be(clip="DREI")
    cr.beestje_take_off(be, Seq(31, 0))
    assert (be.clip, be.vy16, be.ax16) == ("VIER", -49664, -1024)


def test_beestje_take_off_ranges() -> None:
    rng = CritterRng(5)
    for _ in range(500):
        be = _be()
        cr.beestje_take_off(be, rng)
        assert -ONE <= be.vy16 <= -49664 and -1024 <= be.ax16 <= 960


def test_beestje_takes_off_on_touch() -> None:
    be = _be()
    hero = SimpleNamespace(
        x=44.0, y=90.0, width=12, height=14
    )  # box 44..56 x 90..104 holds (50, 100)
    step_beestje(Floor(100), be, hero, Seq(0, 0))
    assert be.flying and be.clip == "ZWEI"


def test_beestje_no_touch_walks() -> None:
    be = _be()
    step_beestje(Floor(100), be, FAR_HERO, Boom())
    assert (
        not be.flying
        and be.x16 == (50 << 16) + 8192
        and be.life == 299
        and be.walk == 49
    )


def test_beestje_takes_off_off_a_ledge() -> None:
    be = _be()
    step_beestje(Floor(None), be, FAR_HERO, Seq(0, 0))
    assert be.flying


def test_beestje_follows_floor() -> None:
    be = _be()
    step_beestje(Floor(97), be, FAR_HERO, Boom())
    assert be.y == 97


def test_beestje_takes_off_when_life_ends() -> None:
    be = _be(life=2)
    step_beestje(Floor(100), be, FAR_HERO, Boom())
    assert be.life == 1 and not be.flying
    step_beestje(Floor(100), be, FAR_HERO, Seq(0, 0))
    assert be.flying


def test_beestje_life_range_covers_240_to_660() -> None:
    rng = CritterRng(3)
    lives = set()
    for _ in range(400):
        be = Beestje(0, 0, 0)
        cr.init_beestje(be, rng, 1)
        lives.add(be.life)
        assert 30 <= be.walk <= 340 and 30 <= be.pause <= 180 and 30 <= be.turn <= 650
    assert lives == {240 + 60 * k for k in range(8)}


def test_beestje_walk_pause_reload_and_turn() -> None:
    be = _be(walk=1, pause=2, turn=500)
    step_beestje(Floor(), be, FAR_HERO, Boom())  # walks the last tick
    assert be.walk == 0
    x = be.x16
    step_beestje(Floor(), be, FAR_HERO, Boom())  # pause 2 -> 1, frozen
    assert be.pause == 1 and be.x16 == x
    step_beestje(Floor(), be, FAR_HERO, Seq(1, 2))  # pause 1 -> 0: both reload
    assert (be.walk, be.pause) == (10 + 30, 20 + 30)
    be.turn = 1
    step_beestje(Floor(), be, FAR_HERO, Seq(2))
    assert be.vx16 == -8192 and be.turn == 20 * 2 + 30


def test_beestje_mirror_flag_follows_vx_sign() -> None:
    be = _be(vx16=8192)
    step_beestje(Floor(), be, FAR_HERO, Boom())
    assert be.mirrored
    be.vx16 = -8192
    step_beestje(Floor(), be, FAR_HERO, Boom())
    assert not be.mirrored


def test_beestje_flying_moves_and_accelerates() -> None:
    be = _be(life=-1, vy16=-ONE, ax16=-1024, clip="ZWEI")
    step_beestje(Floor(None), be, FAR_HERO, Boom())
    assert (
        be.x16 == (50 << 16) + 8192
        and be.y16 == (100 << 16) - ONE
        and be.vx16 == 8192 - 1024
    )
    assert be.phase == 76


def test_beestje_release_and_rearm(tmp_path: Path) -> None:
    state = _state(tmp_path, beestjes=[(300, SURFACE)])
    state.death_timer = 0
    c = state.critters
    _run(state, 1)
    assert c.beestjes[0].alive
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=420)  # 300 < 420 - 80
    _run(state, 3)
    assert not c.beestjes[0].alive
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=300)
    state.tick_count = 8
    _run(state, 1)  # tick 8 % 4 == 0
    assert c.beestjes[0].alive and c.beestjes[0].x == 300 and c.beestjes[0].life >= 240


# --- isolation (§ the brief: cosmetic only) ------------------------------------------------------


def _gameplay(state) -> dict:
    snap = capture(state).to_dict()
    snap.pop("critters")
    return snap


def test_gameplay_is_identical_with_and_without_critters(tmp_path: Path) -> None:
    kw = {
        "beestjes": [(70, SURFACE), (200, SURFACE)],
        "ufos": [(150, 120)],
        "birds": [(75, 122), (97, 105)],
    }
    with_c, without = _state(tmp_path, **kw), _state(tmp_path, **kw)
    without.critters = Critters()
    for state in (with_c, without):
        state.camera = None  # CameraRig.snap from the hero, the same for both
        state.camera = CameraRig.snap(state.level, state.player)
    seen_flying = False
    for t in range(360):
        moving = t >= 40  # first stand still: the hero lands on the Beestje at x 70
        inp = Input(
            right=moving and (t // 60) % 2 == 0,
            left=moving and (t // 60) % 2 == 1,
            jump=moving and t % 90 == 80,
        )
        with_c.tick(inp)
        without.tick(inp)
        assert _gameplay(with_c) == _gameplay(without), f"diverged at tick {t}"
        seen_flying |= any(b.flying for b in with_c.critters.beestjes)
    c = with_c.critters
    assert seen_flying, "the hero must touch a Beestje"
    assert c.bugs and any(b.x != -1000 for b in c.birds)
    assert with_c.rand is not without.rand


def test_critters_do_not_draw_from_gameplay_rand(tmp_path: Path) -> None:
    state = _state(
        tmp_path, beestjes=[(70, SURFACE)], ufos=[(150, 120)], birds=[(75, 122)]
    )
    state.rand = Boom().next  # any gameplay draw would raise
    for _ in range(120):
        step_critters(state)
        state.tick_count += 1


# --- snapshot ------------------------------------------------------------------------------------


def test_snapshot_round_trip_is_exact(tmp_path: Path) -> None:
    kw = {
        "beestjes": [(70, SURFACE), (200, SURFACE)],
        "ufos": [(150, 120)],
        "birds": [(75, 122), (97, 105)],
    }
    state = _state(tmp_path, **kw)
    for t in range(250):
        state.tick(Input(right=t < 120))
    snap = capture(state)
    assert snap.critters["bugs"] and snap.critters["rng"] != cr.CRITTER_SEED
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again.critters == snap.critters
    fresh = _state(tmp_path, **kw)
    restore(fresh, again)
    assert capture(fresh).critters == snap.critters
    # and the futures agree: same inputs from the restored state
    for t in range(60):
        state.tick(Input())
        fresh.tick(Input())
    assert capture(fresh).critters == capture(state).critters


def test_old_snapshot_without_critters_loads_fresh(tmp_path: Path) -> None:
    state = _state(tmp_path, beestjes=[(70, SURFACE)])
    data = capture(state).to_dict()
    data.pop("critters")
    snap = Snapshot.from_dict(data)
    assert snap.critters == {}
    restore(state, snap)
    assert (
        len(state.critters.beestjes) == 1
        and state.critters.rng.state == cr.CRITTER_SEED
    )


# --- draw order -----------------------------------------------------------------------------------


class RecFb:
    width, height = 320, 240

    def __init__(self) -> None:
        self.calls: list[int] = []

    def blit_sprite(self, indices, width, height, palette, x, y) -> None:
        self.calls.append(indices[0])


def _clip(marker: int) -> CritterClip:
    px = SimpleNamespace(indices=(marker,), width=1, height=1)
    pose = SimpleNamespace(dx=0, dy=0, pixels=px)
    return CritterClip(1, (pose,), (px,), 0)


def _draw_level():
    clips = {
        "Ufos": {"EINS": _clip(10), "ZWEI": _clip(20)},
        "Beestjes": {"EINS": _clip(30), "VIER": _clip(40)},
    }
    section = SimpleNamespace(head=None)
    return SimpleNamespace(critter_clips=clips, sections=[section], playfield=0)


def test_draw_order_behind_and_in_front_of_the_hero(monkeypatch) -> None:
    monkeypatch.setattr(cr, "head_palette565", lambda head, slot: object())
    c = Critters()

    def bug(depth: int, clip: str, seq: int) -> cr.UfoBug:
        return cr.UfoBug(10 << 16, 10 << 16, 0, 0, 0, 0, clip, depth, False, seq)

    # creation order differs from depth order on purpose
    c.bugs = [
        bug(154, "ZWEI", 1),
        bug(147, "EINS", 2),
        bug(152, "EINS", 4),
        bug(148, "ZWEI", 3),
    ]
    c.beestjes = [
        Beestje(0, 0, 0, seq=5, alive=True, x16=10 << 16, y16=10 << 16, clip="EINS"),
        Beestje(1, 0, 0, seq=6, alive=False, clip="VIER"),
    ]
    level = _draw_level()
    behind, front = RecFb(), RecFb()
    cr.draw_critters(behind, level, c, 0, 0, front=False)
    cr.draw_critters(front, level, c, 0, 0, front=True)
    assert behind.calls == [10, 20]  # depth 147 then 148
    assert front.calls == [10, 30, 20]  # 152 ufo (seq 4), 152 beestje (seq 5), 154


def test_creation_order_within_a_bucket(monkeypatch) -> None:
    monkeypatch.setattr(cr, "head_palette565", lambda head, slot: object())
    c = Critters()
    c.bugs = [cr.UfoBug(5 << 16, 5 << 16, 0, 0, 0, 0, "ZWEI", 152, False, 9)]
    c.beestjes = [
        Beestje(0, 0, 0, seq=3, alive=True, x16=5 << 16, y16=5 << 16, clip="EINS")
    ]
    fb = RecFb()
    cr.draw_critters(fb, _draw_level(), c, 0, 0, front=True)
    assert fb.calls == [30, 20]


def test_offscreen_critters_are_culled(monkeypatch) -> None:
    monkeypatch.setattr(cr, "head_palette565", lambda head, slot: object())
    c = Critters()
    c.bugs = [cr.UfoBug(900 << 16, 10 << 16, 0, 0, 0, 0, "EINS", 152, False, 1)]
    fb = RecFb()
    cr.draw_critters(fb, _draw_level(), c, 0, 0, front=True)
    assert fb.calls == []


def test_mirrored_critter_uses_flipped_pixels_and_offset(monkeypatch) -> None:
    monkeypatch.setattr(cr, "head_palette565", lambda head, slot: object())
    pose = SimpleNamespace(
        dx=-3, dy=-2, pixels=SimpleNamespace(indices=(1,), width=4, height=1)
    )
    flipped = SimpleNamespace(indices=(2,), width=4, height=1)
    clip = CritterClip(1, (pose,), (flipped,), 0)
    pixels, left, top = cr._pose_rect(clip, 0, True, 10, 20)
    assert pixels is flipped and (left, top) == (10 + 1 - 4 + 3, 18)
    pixels, left, top = cr._pose_rect(clip, 0, False, 10, 20)
    assert pixels is pose.pixels and (left, top) == (7, 18)


def test_birds_drawer_blits_in_plane_coordinates(monkeypatch) -> None:
    monkeypatch.setattr(cr, "head_palette565", lambda head, slot: object())
    level = SimpleNamespace(
        critter_clips={"Birds": {"EINS": _clip(50)}},
        backdrops=[SimpleNamespace(plane=12)],
        sections=[SimpleNamespace(head=None)],
        playfield=0,
    )
    c = Critters()
    c.birds = [Bird(0, 0, 1, x16=200 << 16, y16=100 << 16)]
    fb = RecFb()
    draw = cr.birds_drawer(level, c, fb, 0, 0)
    draw(11, 0, 0)  # another plane: nothing
    assert fb.calls == []
    draw(12, 0, 0)
    draw(12, 1000, 0)  # plane origin far right: off-screen, culled
    assert fb.calls == [50]


def test_backdrop_cache_calls_birds_after_each_planes_last_layer() -> None:
    from lomax_modern.engine.render import backdrop_cache
    from lomax_modern.renderer import Framebuffer
    from tests.unit.test_backdrop_render import make_level, playfield

    tmp = Path(tempfile.mkdtemp())
    planes = [
        playfield(),
        {"w": 4, "h": 4, "tiles": {(0, 0): 1}},
        {"w": 4, "h": 4, "tiles": {(1, 1): 2}},
    ]
    level = make_level(tmp, planes, (1, 2))
    calls: list[tuple[int, int, int]] = []
    fb = Framebuffer(320, 240)
    backdrop_cache(level).draw(fb, 0, 0, 0, lambda p, x, y: calls.append((p, x, y)))
    # layers run back to front (plane 2, then plane 1); birds follow each plane's last layer
    assert calls == [(2, 0, 0), (1, 0, 0)]
    calls.clear()
    backdrop_cache(level).draw(fb, 0, 0, 0)  # default: unchanged output, no callback
    assert calls == []


def test_class0_sprite_suppression(tmp_path: Path) -> None:
    state = _state(tmp_path, beestjes=[(70, SURFACE), (200, SURFACE)])
    sprites = [SimpleNamespace(entry=e) for e in state.level.gnmy]
    assert cr.beestje_draw_sprites(sprites, state) is sprites  # none live yet
    state.critters.beestjes[0].alive = True
    kept = cr.beestje_draw_sprites(sprites, state)
    live = state.level.gnmy[state.critters.beestjes[0].gnmy_index]
    assert all(sp.entry is not live for sp in kept) and len(kept) == len(sprites) - 1


# --- slice report ---------------------------------------------------------------------------------


def _report(c: Critters, tick: int = 7) -> str:
    state = SimpleNamespace(
        critters=c,
        level=SimpleNamespace(critter_clips={}, backdrops=[]),
        camera=SimpleNamespace(cam_x=0, cam_y=0),
        tick_count=tick,
    )
    return cr.critters_report(state)


def test_report_line_format_l1_counts() -> None:
    c = Critters()
    c.spawners = [_spawner()]
    c.beestjes = [Beestje(i, 1000, 1000) for i in range(19)]
    c.birds = [Bird(0, 0, 1), Bird(1, 0, 2)]
    c.beestjes[0].alive, c.beestjes[0].x16, c.beestjes[0].y16 = True, 10 << 16, 10 << 16
    # the birds' plane lookup is not under test here: stub the origin
    import lomax_modern.engine.critters as mod

    orig = mod._bird_plane_origin
    mod._bird_plane_origin = lambda *a: (0, 0)
    try:
        text = _report(c, 123)
    finally:
        mod._bird_plane_origin = orig
    first, second = text.split("\n")
    assert (
        first == "critters: 2 birds, ufo spawner, 19 beestjes, 1 on screen at tick 123"
    )
    assert (
        second.startswith("  critter rules [V §2.19]")
        and second == f"  {cr.RULES_LINE}"
    )


def test_report_pluralisation_and_omission() -> None:
    c = Critters()
    c.spawners = [_spawner(), _spawner()]
    c.beestjes = [Beestje(0, 1000, 1000)]
    assert (
        _report(c).split("\n")[0]
        == "critters: 2 ufo spawners, 1 beestje, 0 on screen at tick 7"
    )
    assert _report(Critters()) == ""


def test_rules_line_names_every_hypothesis() -> None:
    for word in (
        "[H]",
        "widescreen",
        "creation order",
        "CRITTER_SEED",
        "61",
        "file order",
    ):
        assert word in cr.RULES_LINE


def test_slice_prints_critters_only_when_placed(tmp_path: Path) -> None:
    path = _world(
        tmp_path,
        beestjes=[(100, SURFACE)],
        ufos=[(100, 100)],
        birds=[(75, 122), (97, 105)],
    )
    report, _ = run_slice(tmp_path, world_path=path, max_ticks=20, backdrop_planes=(1,))
    lines = [ln for ln in report.format().splitlines() if ln.startswith("critters:")]
    assert len(lines) == 1
    assert lines[0].startswith("critters: 2 birds, ufo spawner, 1 beestje, ")
    assert lines[0].endswith(" on screen at tick 20")
    plain = _world(tmp_path / "..", beestjes=[], ufos=[], birds=[])
    report, _ = run_slice(tmp_path, world_path=plain, max_ticks=3)
    assert "critters:" not in report.format()
