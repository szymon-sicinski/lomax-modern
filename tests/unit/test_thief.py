"""FL50: the Thief (docs/file-formats.md §2.30).

Synthetic levels only.  Expected numbers are the known answers of §2.30.g, written out here,
never read back from the code under test.  Most tests drive ``step_thieves`` alone.
"""

from __future__ import annotations

import json
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import wld
from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine import thief as th
from lomax_modern.engine.entities import Generator
from lomax_modern.engine.hits import step_generators
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip, resolve_thief_clips
from lomax_modern.engine.moneybag import Coin
from lomax_modern.engine.state import CameraRig, Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer
from tests.fixtures.synth import (
    anim_payload,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    nmy_records_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 64, 48, 31
SURFACE = 512  # a 0xC0 cell is a one-way surface at its bottom edge
ONE = 65536
AIR_Y = 200  # far above the floor: the landing probe finds nothing


def _world(tmp_path: Path) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [
        (0, 64, SURFACE + 40, 0, (1,), None),
        (1, 300, SURFACE, 0, (1,), None),
    ]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([("Start", 0), ("Thief", 0)], trailer=2)),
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


@pytest.fixture
def state(tmp_path: Path):
    s = new_game_state(load_level(_world(tmp_path)))
    s.camera = CameraRig(cam_y_fp=(SURFACE - 160) << 16, speed_fp=0, cam_x=140)
    s.tick_count = 1
    return s


def _hero(state, x: int, y: int, vx: float = 0.0) -> None:
    p = state.player
    p.x, p.y = x - p.width // 2, float(y - p.height)
    p.vx, p.vy = vx, 0.0


def _thief(state, x: int = 300, y: int = SURFACE, **fields) -> th.Thief:
    t = state.entities.thieves[0]
    th.init_thief(t)
    t.x, t.y, t.x16, t.y16 = x, y, x << 16, y << 16
    for name, value in fields.items():
        setattr(t, name, value)
    return t


def _step(state, n: int = 1) -> None:
    for _ in range(n):
        th.step_thieves(state)
        state.tick_count += 1


def _jumps(state) -> int:
    return sum(e.id == 0x1D for e in state.sounds)


# --- spawn ------------------------------------------------------------------------


def test_placement_spawns_through_the_wake_window(state) -> None:
    (t,) = state.entities.thieves
    assert not t.spawned and (t.place_x, t.place_y) == (300, SURFACE)
    _hero(state, 900, SURFACE)
    _step(state, 6)
    assert t.spawned and (t.x, t.y, t.clip) == (300, SURFACE, "STAY")


# --- near test (hysteresis 100 / 160) ----------------------------------------------


@pytest.mark.parametrize(
    "hx,hy,r,near",
    [
        (99, -10, 100, True),
        (100, -10, 100, False),
        (100, -10, 160, True),
        (159, 0, 160, True),
        (160, 0, 160, False),
        (0, 30, 100, False),
        (0, 29, 100, True),
    ],
)
def test_near_known_answers(hx, hy, r, near) -> None:
    assert th.is_near(0, 0, hx, hy, r) is near


def test_near_flag_has_hysteresis(state) -> None:
    t = _thief(state)
    _hero(state, 420, SURFACE - 10)  # dx 120
    _step(state)
    assert not t.near and t.clip == "STAY" and t.vx16 == 0
    t.near = True
    _step(state)
    assert t.near and t.clip == "WALK"


def test_pad_ride_is_not_noticed(state) -> None:
    t = _thief(state)
    _hero(state, 380, SURFACE)
    state.player.on_pad = True
    _step(state)
    assert not t.near


# --- chase ---------------------------------------------------------------------------


def test_chase_accelerates_to_two_and_sets_the_clip_rate(state) -> None:
    t = _thief(state)
    _hero(state, 380, SURFACE)
    _step(state)
    assert (t.vx16, t.rate, t.clip) == (ONE // 16, 32, "WALK")
    _step(state, 15)
    assert t.vx16 == ONE
    _step(state, 16)
    assert (t.vx16, t.rate) == (2 * ONE, 85)
    _hero(state, t.x + 80, SURFACE)
    _step(state, 8)
    assert t.vx16 == 2 * ONE and not t.facing_left


def test_ledge_backs_off_for_forty_ticks(state) -> None:
    t = _thief(state, x=1000, vx16=2 * ONE, near=True)  # the map ends at 1024
    state.camera.cam_x = 700
    _hero(state, 1090, SURFACE)
    state.tick_count = 15
    _step(state)
    assert t.evade == 0  # only every 16th global tick
    _step(state)
    assert (t.evade, t.evade_vx16) == (40, -2 * ONE)
    t.x16 = 600 << 16  # away from the edge, hero still to the right
    _hero(state, 690, SURFACE)
    _step(state, 39)
    assert t.evade == 1 and t.vx16 == -ONE * 7 // 16  # backing off, not chasing
    t.x16 = 600 << 16
    before = t.vx16
    _step(state)
    assert t.evade == 0 and t.vx16 == before + ONE // 16


# --- lunge and airborne ------------------------------------------------------------


def _ready(state, dx: int, **fields) -> th.Thief:
    """Grounded at full speed; ``dx`` is the hero's offset after this tick's move."""
    t = _thief(state, x=300, vx16=2 * ONE, near=True, **fields)
    _hero(state, 302 + dx, SURFACE)
    return t


def test_lunge_vector(state) -> None:
    t = _ready(state, 31)
    _step(state)
    assert (t.vx16, t.vy16, t.lunge, t.cooldown) == (2 * ONE, -3 * ONE, True, 20)


@pytest.mark.parametrize("dx", [32, 0])
def test_no_lunge_out_of_reach(state, dx) -> None:
    t = _ready(state, dx)
    _step(state)
    assert not t.lunge and t.vy16 == 0


def test_no_lunge_at_a_hurt_hero(state) -> None:
    t = _ready(state, 20)
    state.hurt_timer = 5
    _step(state)
    assert not t.lunge


def test_no_lunge_while_cooling_down(state) -> None:
    t = _ready(state, 20, cooldown=6)  # 5 after this ground tick's count
    _step(state)
    assert not t.lunge and t.cooldown == 5


def test_airborne_tick_after_the_lunge(state) -> None:
    t = _ready(state, 31)
    _step(state)
    assert _jumps(state) == 0
    _step(state)
    assert (t.clip, t.vx16) == ("JUMP", 2 * ONE - ONE // 64)
    assert t.vy16 == -3 * ONE + 1 + ONE // 4  # 0x414450 keeps a rising vy odd
    assert _jumps(state) == 1
    _step(state)
    assert _jumps(state) == 1


# --- grab ---------------------------------------------------------------------------


def _grab_try(state, hx: int, hy: int, lunge: bool = True) -> th.Thief:
    t = _thief(state, x=100, y=500, lunge=lunge)
    # a rising thief skips the landing probe; this tick's move ends at y 500
    t.y16, t.vy16 = (500 << 16) + 1, -1
    state.camera.cam_x = 0
    _hero(state, hx, hy)
    _step(state)
    return t


def test_grab_at_the_boundary(state) -> None:
    t = _grab_try(state, 104, 508)
    assert t.clinging and t.clip == "GRAB"
    assert (t.hittable, t.lunge, t.hold, t.budget) == (False, False, 30, 10)
    assert t.cursor == 100 ^ 500


@pytest.mark.parametrize(
    "hx,hy,lunge", [(105, 508, True), (104, 519, True), (104, 508, False)]
)
def test_no_grab(state, hx, hy, lunge) -> None:
    assert not _grab_try(state, hx, hy, lunge).clinging


# --- cling and steal ------------------------------------------------------------------


def _cling(state, coins: int, tick: int = 1000) -> th.Thief:
    """Grabbed on global tick ``tick``; the first cling update is on ``tick + 1``."""
    t = _thief(state, clinging=True, hittable=False, clip="GRAB", cursor=5)
    t.hold, t.budget, t.grab_tick = 30, 10, tick
    state.coins = coins
    _hero(state, 300, SURFACE)
    state.tick_count = tick + 1
    return t


def _run_cling(state, t) -> tuple[list[int], int]:
    """Ticks of the flung coins, and the release tick."""
    flung: list[int] = []
    while t.clinging:
        before = len(state.entities.coins)
        tick = state.tick_count
        _step(state)
        if len(state.entities.coins) > before:
            flung.append(tick)
        assert tick < 2000
    return flung, tick


def test_steal_schedule_ten_coins(state) -> None:
    t = _cling(state, 25)
    flung, released = _run_cling(state, t)
    assert flung == [1008 + 16 * k for k in range(10)] and flung[-1] == 1152
    assert (state.coins, released) == (15, 1153)
    assert state.thief_log[-1] == "thief: released at tick 1153 by budget"


@pytest.mark.parametrize(
    "coins,flung,released",
    [(3, [1008, 1024, 1040], 1041), (1, [1008], 1030), (0, [], 1030)],
)
def test_steal_until_empty(state, coins, flung, released) -> None:
    t = _cling(state, coins)
    assert _run_cling(state, t) == (flung, released)
    assert state.coins == 0
    assert state.thief_log[-1] == f"thief: released at tick {released} by empty"


def test_flung_coin_fields(state) -> None:
    t = _cling(state, 25)
    _step(state, 8)
    (coin,) = state.entities.coins
    assert (coin.x, coin.y, coin.delay, coin.source) == (300, SURFACE - 16, 40, "thief")
    assert (coin.vx16 / ONE, coin.vy16 / ONE) == (0.875, -6.125)  # entry (5 + 1) & 7
    _step(state, 16)
    second = state.entities.coins[1]
    assert (second.vx16 / ONE, second.vy16 / ONE) == (-1.4375, -5.625)
    assert t.budget == 8


def test_full_pool_takes_nothing(state) -> None:
    t = _cling(state, 25)
    state.entities.coins = [Coin(0, 0, 0, 0) for _ in range(61)]
    _step(state, 8)
    assert (state.coins, t.budget, len(state.entities.coins)) == (25, 10, 61)


CAUSES = {
    "spin": lambda s: setattr(s.player, "spin_air", True),
    "spin-landed": lambda s: setattr(s.player, "spin_ground", 3),
    "hurt": lambda s: setattr(s, "hurt_timer", 1),
    "dying": lambda s: setattr(s, "death_timer", 1),
    "pad": lambda s: setattr(s.player, "on_pad", True),
    "budget": lambda s: setattr(s.entities.thieves[0], "budget", 0),
}


@pytest.mark.parametrize("cause", CAUSES)
@pytest.mark.parametrize("hero_vx,vx", [(1.0, 3), (0.0, -3), (-1.0, -3)])
def test_release_cause_comes_before_the_coin_and_throws(
    state, cause, hero_vx, vx
) -> None:
    t = _cling(state, 25)
    state.tick_count = 1008  # a coin tick
    state.player.vx = hero_vx
    CAUSES[cause](state)
    _step(state)
    assert not t.clinging and state.coins == 25 and not state.entities.coins
    assert (t.vx16, t.vy16) == (vx * ONE, -4 * ONE)
    name = cause.split("-")[0]
    assert state.thief_log == [f"thief: released at tick 1008 by {name}"]


def test_cling_follows_the_hero_through_real_ticks(state) -> None:
    t = _cling(state, 25)  # 40 ticks: neither the budget nor the coins run out
    start_x = int(state.player.x + state.player.width / 2)
    for _ in range(40):
        state.tick(Input(right=True))
    p = state.player
    feet = (int(p.x + p.width / 2), int(p.y + p.height))
    assert feet[0] != start_x
    assert t.clinging
    assert (t.x, t.y) == feet


# --- hit ------------------------------------------------------------------------------


def _spin_at(state, vx: float) -> None:
    _hero(state, 300, SURFACE, vx=vx)
    state.player.spin_air = True


@pytest.mark.parametrize("hero_vx,vx", [(1.5, 2.5), (0.0, -2.5), (-1.5, -2.5)])
def test_hit_knocks_away(state, hero_vx, vx) -> None:
    t = _thief(state, y=AIR_Y)
    state.camera.cam_y_fp = 100 << 16
    _spin_at(state, hero_vx)
    state.player.y = AIR_Y - state.player.height
    _step(state)
    assert t.spawned and not t.removed and not t.hittable
    assert (t.cooldown, t.lunge) == (20, False)
    # the same tick runs the airborne branch on the knock velocities
    assert t.vx16 == vx * ONE + (-1 if vx > 0 else 1) * ONE // 64
    assert t.vy16 == -4 * ONE + 1 + ONE // 4
    assert (state.freed_lemmings, state.coins, state.entities.coins) == (0, 0, [])
    assert [e.id for e in state.sounds] == [0x1D]  # the JUMP start only


def test_clinging_thief_cannot_be_hit(state) -> None:
    t = _cling(state, 5)
    t.hittable = False
    state.player.tumb_active = True
    _step(state)
    assert t.clinging


# --- generator --------------------------------------------------------------------------


def test_generator_firing_initialises_its_thief(state) -> None:
    (t,) = state.entities.thieves
    t.static_fallback = True
    state.entities.generators = [
        Generator(
            gnmy_index=0,
            x=300,
            y=SURFACE,
            height=64,
            repeat=False,
            target=t.gnmy_index,
        )
    ]
    _hero(state, 300, SURFACE)
    step_generators(state)
    assert t.spawned and (t.x, t.y) == (300, SURFACE)


def test_generate_thief_matches_the_placement_and_skips_removed(state) -> None:
    (t,) = state.entities.thieves
    th.generate_thief(state, t.gnmy_index + 1)
    assert not t.spawned
    t.removed = True
    th.generate_thief(state, t.gnmy_index)
    assert not t.spawned
    t.removed = False
    th.generate_thief(state, t.gnmy_index)
    assert t.spawned


# --- drawing -----------------------------------------------------------------------------


def _clip() -> SpriteClip:
    return SpriteClip(0, ((HudSprite(0, 0, 4, 4, (1,) * 16),),))


def _palettes(_slot):
    return SimpleNamespace(word=lambda _index: 0xFFFF)


def _painted(fb: Framebuffer) -> set[tuple[int, int]]:
    return {(x, y) for y in range(32) for x in range(32) if fb.pixel(x, y) != 0}


def _square(x0: int, y0: int) -> set[tuple[int, int]]:
    return {(x, y) for x in range(x0, x0 + 4) for y in range(y0, y0 + 4)}


def test_draw_thieves_paints_only_a_free_thief(state) -> None:
    level = replace(state.level, thief_clips={"STAY": _clip()})
    t = _thief(state)
    fb = Framebuffer(32, 32)
    th.draw_thieves(fb, level, state, _palettes, t.x - 5, t.y - 6)
    assert _painted(fb) == _square(5, 6)
    t.clinging = True
    fb = Framebuffer(32, 32)
    th.draw_thieves(fb, level, state, _palettes, t.x - 5, t.y - 6)
    assert not _painted(fb)


def test_draw_clinging_thieves_paints_at_the_origin(state) -> None:
    level = replace(state.level, thief_clips={"STAY": _clip()})
    t = _thief(state)
    fb = Framebuffer(32, 32)
    th.draw_clinging_thieves(fb, level, state, _palettes, (110, 220), 100, 200)
    assert not _painted(fb)
    t.clinging = True
    th.draw_clinging_thieves(fb, level, state, _palettes, (110, 220), 100, 200)
    assert _painted(fb) == _square(10, 20)


def test_thief_draw_sprites_drops_the_static_placement(state) -> None:
    thief, other = (
        SimpleNamespace(entry=SimpleNamespace(name=n)) for n in ("Thief", "Pots")
    )
    live = replace(state.level, thief_clips={"STAY": _clip()})
    assert th.thief_draw_sprites(live, [thief, other]) == [other]
    bare = replace(state.level, thief_clips={})
    assert th.thief_draw_sprites(bare, [thief, other]) == [thief, other]


# --- clip resolution ---------------------------------------------------------------------


def _clip_world(name: str, flags: int = 0x80) -> wld.World:
    keyframes = [(1, 1, 0, 0, flags)]  # sprite byte and step are 1-based
    tags = ("STAY", "WALK", "JUMP", "GRAB", "OUCH")
    records = [(name, 0, [(tag, keyframes) for tag in tags])]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(records)),
        ("ANIM", anim_payload(width=4, height=4, pixels=b"\1" * 16)),
        ("END", b""),
    ]
    return wld.parse(build_container(chunks, endian=">"))


def test_resolve_thief_clips_by_tag() -> None:
    clips = resolve_thief_clips(_clip_world("Thief"))
    assert sorted(clips) == ["GRAB", "JUMP", "STAY", "WALK"]
    assert clips["STAY"].poses[0][0].width == 4
    assert resolve_thief_clips(_clip_world("Other")) == {}


@pytest.mark.parametrize("flags,flip", [(0x88, True), (0x80, False)])
def test_resolve_thief_clips_keeps_the_keyframe_mirror_flag(flags, flip) -> None:
    clips = resolve_thief_clips(_clip_world("Thief", flags))
    layers = [lay for clip in clips.values() for pose in clip.poses for lay in pose]
    assert len(layers) == 4 and all(lay.flip is flip for lay in layers)


# --- facing (the keyframe flag XOR the actor's mirror bit, §2.6.2) ---------------------


def _nose_clip(flip: bool) -> SpriteClip:
    """One 3x1 layer centred on the origin column; its only pixel is at the left edge."""
    return SpriteClip(0, ((HudSprite(-1, 0, 3, 1, (1, 0, 0), flip=flip),),))


def _drawn(state, t: th.Thief, clips) -> set[tuple[int, int]]:
    """Pixels of a free thief, with its origin at (16, 16)."""
    level = replace(state.level, thief_clips=clips)
    fb = Framebuffer(32, 32)
    th.draw_thieves(fb, level, state, _palettes, t.x - 16, t.y - 16)
    return _painted(fb)


@pytest.mark.parametrize(
    "flip,facing_left,column",
    [(True, False, 17), (True, True, 15), (False, False, 15), (False, True, 17)],
)
def test_draw_mirrors_by_facing_xor_layer_flip(state, flip, facing_left, column) -> None:
    t = _thief(state, facing_left=facing_left)
    assert _drawn(state, t, {"STAY": _nose_clip(flip)}) == {(column, 16)}


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("distance", [40, 80, 150])
def test_chasing_thief_faces_the_hero(state, side, distance) -> None:
    """Art stored facing -x (``flip``): the nose must lead toward the hero."""
    t = _thief(state, near=True)  # held radius 160, so 150 px is noticed
    _hero(state, 300 + side * distance, SURFACE)
    _step(state, 12)
    assert t.clip == "WALK" and (t.x - 300) * side > 0
    ((column, _row),) = _drawn(state, t, {"WALK": _nose_clip(True)})
    assert (column - 16) * side > 0


@pytest.mark.parametrize("side", [1, -1])
def test_facing_flips_only_after_passing_the_hero(state, side) -> None:
    t = _thief(state, near=True)
    hero_x = 300 + side * 60
    _hero(state, hero_x, SURFACE)
    state.hurt_timer = 1  # no lunge: the chase alone, back and forth
    flips = []
    heading = side
    for tick in range(200):
        facing = t.facing_left
        _step(state)
        if t.vx16 and (t.vx16 > 0) != (heading > 0):
            heading = -heading
            assert (hero_x - t.x) * heading > 0  # turned only once past the hero
        if t.facing_left != facing:
            flips.append(tick)
        assert t.y == SURFACE
    assert len(flips) > 1 and all(b - a > 1 for a, b in pairwise(flips))


def test_chase_toward_the_map_edge_stays_on_the_floor(state) -> None:
    t = _thief(state, x=950, near=True)  # the map ends at 1024
    state.camera.cam_x = 700
    _hero(state, 1060, SURFACE)
    evaded = False
    for _ in range(200):
        _step(state)
        evaded = evaded or t.evade > 0
        assert t.spawned and t.y == SURFACE and t.x < W * 16
    assert evaded


@pytest.mark.parametrize("side", [1, -1])
def test_knocked_thief_lands_and_chases_again(state, side) -> None:
    away = -side * 5 * ONE // 2
    t = _thief(
        state, x=400, near=True, hittable=False, hit_vx16=away, vx16=away, vy16=-4 * ONE
    )
    hero_x = 400 + side * 40
    _hero(state, hero_x, SURFACE)
    _step(state)
    for _ in range(60):
        if t.clip == "WALK":
            break
        _step(state)
    assert (t.clip, t.y, t.hittable) == ("WALK", SURFACE, True)
    _step(state, 40)
    before = t.x
    _step(state, 8)
    assert (t.x - before) * side > 0 and (hero_x - before) * side > 0
    assert t.hittable and t.facing_left is (side < 0)


# --- pit and window --------------------------------------------------------------------


@pytest.mark.parametrize("dy,removed", [(280, False), (281, True)])
def test_pit_boundary(state, dy, removed) -> None:
    y = H * 16 - 240 + dy
    t = _thief(state, y=y)
    state.camera.cam_y_fp = (y - 100) << 16
    _hero(state, 900, 100)
    _step(state)
    assert (t.removed, t.spawned) == (removed, not removed)
    if removed:  # never respawns from its placement
        state.camera.cam_y_fp = (SURFACE - 160) << 16
        _step(state, 12)
        assert t.removed and not t.spawned


def test_window_release_respawns_from_the_placement(state) -> None:
    """A thief that was never on screen; a seen one stays gone (test_thief_no_respawn)."""
    t = _thief(state)
    _hero(state, 900, 100)
    state.camera.cam_x = 700
    _step(state, 6)
    assert t.released and not t.spawned
    state.camera.cam_x = 140
    _step(state, 6)
    assert t.spawned and not t.released and (t.x, t.y) == (300, SURFACE)


# --- snapshot and report -----------------------------------------------------------------


def test_snapshot_round_trip(state) -> None:
    t = _cling(state, 25)
    _step(state, 10)
    snap = capture(state)
    expected = (th.Thief(**vars(t)), state.coins, list(state.thief_log))
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    _step(state, 60)
    restore(state, again)
    assert state.entities.thieves[0] == expected[0]
    assert (state.coins, state.thief_log) == expected[1:]
    assert state.coin_sources.get("thief", 0) == 0
    assert state.entities.coins[0].source == "thief"
    assert capture(state) == snap


def test_report_line_formats(state) -> None:
    t = _ready(state, 31)
    t.near = False
    _step(state)
    assert state.thief_log == [
        "thief: noticed at tick 1",
        "thief: lunge at tick 1",
    ]
    state.thief_log.clear()
    _cling(state, 2)
    _step(state, 8)
    assert state.thief_log == ["thief: coin flung at tick 1008 (coins 2 -> 1)"]
    assert th.thief_report(state) == state.thief_log[0]


def test_report_shows_a_cling_shaken_off_before_any_coin(state) -> None:
    t = _grab_try(state, 104, 508)
    state.player.spin_air = True
    _step(state)
    assert not t.clinging and not state.entities.coins
    assert th.thief_report(state).split("\n")[-2:] == [
        "thief: clung at tick 1",
        "thief: released at tick 2 by spin",
    ]


def test_slice_prints_the_thief_lines(tmp_path: Path) -> None:
    path = _world(tmp_path)
    still, _frame = run_slice(
        path.parent, world_path=path, max_ticks=20, script=lambda _t, _s: Input()
    )
    assert "thief:" not in still.format()
    walked, _frame = run_slice(
        path.parent,
        world_path=path,
        max_ticks=200,
        script=lambda _t, _s: Input(right=True),
    )
    lines = walked.format().split("\n")
    assert any(line.startswith("thief: noticed at tick ") for line in lines)
