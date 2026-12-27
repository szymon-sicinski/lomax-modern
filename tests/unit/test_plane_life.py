"""The other planes of a zoom section live on (§2.69.f), and what drawing them may cost.

Synthetic worlds only.  The costs are counted (pieces made, tiles scaled), never timed.
"""

from __future__ import annotations

import gc
import json
import random
from dataclasses import replace
from types import SimpleNamespace

import pytest

from lomax_modern import audio
from lomax_modern.engine import (
    Input,
    bake,
    load_level,
    new_game_state,
    planelife,
    render_tiles,
    rotate,
    zoombake,
    zoomplane,
    zoomrender,
)
from lomax_modern.engine import ballon as ballon_mod
from lomax_modern.engine import barrel as barrel_mod
from lomax_modern.engine import boulders as boulders_mod
from lomax_modern.engine import run as run_mod
from lomax_modern.engine.contact import AWAY, hero_box
from lomax_modern.engine.enemies import enemy_to_tuple, init_enemy
from lomax_modern.engine.platforms import ObjectSupport, Platform, claim
from lomax_modern.engine.render import backdrop_cache, prepare_scaled_art
from lomax_modern.engine.state import Snapshot, _feet, capture, restore, select_clip
from lomax_modern.renderer import Framebuffer, Palette565, new_framebuffer
from tests.fixtures.synth import anim_payload, backdrop_world
from tests.unit import test_planes as tp

IDLE, UP, DOWN = Input(), Input(up=True), Input(down=True)
END = 0x80
W, H = 60, 20


def _records():
    pose = ((1, 1, -4, -8, END),)
    box = (-8, -30, 8, 0)
    clips = [("STAY", pose, box, 0), ("JUMP", pose * 8, box, 0)]
    return [r if r[0] != "Henchlemming" else ("Henchlemming", 0x10, clips) for r in tp.RECORDS]


def _plane(seed: int, gnmy):
    """Tiles of all kinds above a floor in row 14; the last column differs (the seam)."""
    rnd = random.Random(seed)
    tiles = {(x, y): rnd.choice((0, 0, 1, 2, 3, 4, 5, 6, 7)) for x in range(W) for y in range(H)}
    return {"w": W, "h": H, "tiles": tiles, "gnmy": gnmy,
            "collision": {(x, 14): 0xC0 for x in range(W)}}  # fmt: skip


@pytest.fixture
def state(tmp_path):
    """Planes 0 and 1 are playfields, 2 is scenery, 3 a backdrop.  A bridge at x 200, an enemy in each plane."""
    planes = [
        _plane(1, [tp._e(tp.START, 64, 240, (1,)), tp._e(tp.BRIDGE, 200, 240), tp._e(tp.HENC, 330, 240)]),
        _plane(2, [tp._e(tp.HENC, 100, 240), tp._e(tp.HENC, 800, 240)]),
        _plane(3, []),
        _plane(4, []),
    ]  # fmt: skip
    path = tmp_path / "LIFE.WLD"
    pixels = bytes(range(1, 65))
    sprite = anim_payload(1, width=8, height=8, type_index=0, flags=1, pixels=pixels)
    path.write_bytes(backdrop_world(planes, records=_records(), sprites=[sprite], patterned=True))
    level = load_level(path, playfield=0, hero_planes=(1,), backdrop_planes=(1, 2, 3))
    assert level.zoom_planes == (0, 1, 2) and set(level.enemy_clips) == {"STAY", "JUMP"}
    s = new_game_state(level)
    tp._settle(s)
    return s


def _picture(s, k=1) -> bytes:
    return render_tiles(s.level, s, sprite_scale=k).to_bytes()


def _cross(s, key=UP):
    """Start a crossing at the bridge; yields before every tick of it."""
    p = s.player
    p.x, p.y, p.vx, p.vy, p.on_ground = 200 - p.width / 2, 240 - p.height, 0.0, 0.0, True
    s.tick(key)
    assert s.crossing is not None
    while s.crossing is not None:
        s.death_timer = 0
        yield
        s.tick(IDLE)


# --- life ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("w", "sights"),
    [  # planes 0 .. 3 at the depths 144 94 44 -6 / 158 109 59 9 / 194 144 94 44 / 244 194 144 94
        (0, "near far shut shut"),
        (-95, "near far shut shut"),
        (-335, "near near far shut"),
        (-670, "shut near near far"),
    ],
)
def test_which_planes_live(w, sights) -> None:
    s = SimpleNamespace(level=SimpleNamespace(zoom_planes=(3, 4, 5, 6)), zoom_offset=w)
    names = ("near", "far", "shut")
    assert " ".join(names[planelife.sight_of(s, n)] for n in (3, 4, 5, 6)) == sights
    assert planelife.sight_of(s, 9) == planelife.NEAR  # not a zoom plane


def test_the_smaller_plane_has_the_wider_windows() -> None:
    far = SimpleNamespace(sight=planelife.FAR)
    margins = ((80, 80), (160, 110), (340, 140))
    got = [planelife.window_margin(far, m) for m in margins]
    assert got == [(110, 110), (190, 140), (400, 170)]
    assert [planelife.window_margin(SimpleNamespace(), m) for m in margins] == list(margins)
    assert planelife.window_margin(SimpleNamespace(sight=planelife.SHUT), (80, 80)) is None


def test_an_enemy_of_the_other_plane_spawns_moves_and_is_drawn_moving(state) -> None:
    s = state
    enemy = s.dormant[1].entities.enemies[0]
    for _ in range(10):
        s.tick(IDLE)
    assert enemy.spawned and not s.dormant[1].entities.enemies[1].spawned  # x 800: out of view
    assert s.dormant[1].entities.enemies[0] is enemy
    places, pictures = set(), set()
    s.entities.enemies.clear()  # only the other plane may change the picture
    for _ in range(240):
        s.tick(IDLE)
        places.add((enemy.x, enemy.y))
        if s.tick_count % 20 == 0:
            pictures.add(_picture(s))
    assert len({x for x, _y in places}) > 20 and len(pictures) > 3


def test_both_planes_live_during_a_crossing_and_after_it(state) -> None:
    s = state
    here, there = s.entities.enemies[0], s.dormant[1].entities.enemies[0]
    for _ in range(10):
        s.tick(IDLE)
    for key, plane in ((UP, 1), (DOWN, 0)):
        seen = {id(here): set(), id(there): set()}
        for _ in _cross(s, key):
            for e in (here, there):
                seen[id(e)].add(enemy_to_tuple(e))
        assert s.player.plane == plane
        assert all(len(v) > 20 for v in seen.values())


def test_nothing_of_another_plane_meets_the_hero(state) -> None:
    s = state
    s.player.x, s.player.y = 100 - s.player.width / 2, 240 - s.player.height
    feet = _feet(s.player)
    log = []
    with planelife._away_from(s, 1):
        ghost = s.player
        assert ghost is not state.level and ghost.away and _feet(ghost) == feet
        tag, _pose = select_clip(ghost)
        box = hero_box(tag, 1)
        assert tag.startswith(AWAY) and box[2] < -(1 << 20)
        assert box[1::2] == hero_box(tag[len(AWAY) :], 1)[1::2]  # its height is his
        under = Platform(x16=feet[0] << 16, y16=feet[1] << 16, box=(-20, 0, 20, 8))
        support = ObjectSupport(best=None, y_start=feet[1], predicted=feet[1] + 1)
        log.append(claim(support, s, under))
    hero = s.player
    assert not hero.away and s.level.playfield == 0 and log == [False]
    support = ObjectSupport(best=None, y_start=feet[1], predicted=feet[1] + 1)
    assert claim(support, s, replace(under))  # the same platform in his own plane holds him


def test_the_heros_things_come_back_after_the_other_planes(state) -> None:
    s = state
    hero, support = s.player, s.support
    s.projectile = flying = object()
    s.spin_seen_by_targets = True
    support.best = 240  # the object pass of another plane must not count as his
    planelife.step_other_planes(s)
    assert (s.player, s.support, s.projectile) == (hero, support, flying)
    assert support.best == 240
    assert s.spin_seen_by_targets and s.sight == planelife.NEAR and hero.plane == 0


@pytest.mark.parametrize("away", [False, True])
def test_the_fuse_the_showers_and_the_balloon_wait_for_a_hero_in_their_plane(away, monkeypatch) -> None:
    s = SimpleNamespace(player=SimpleNamespace(away=away), crossing=None)
    boulders = boulders_mod.Boulders(index=0, gnmy_index=0, place_x=0, place_y=0, flags=0, speed16=0,
                                     period=50, side=0)  # fmt: skip
    boulders_mod.init_boulders(boulders)
    boulders_mod.update_boulders(s, boulders)
    assert (boulders.armed, boulders.n) == ((False, 0) if away else (True, 1))
    boulders.armed = True  # he was here: it goes on without him
    n = boulders.n
    boulders_mod.update_boulders(s, boulders)
    assert boulders.n == n + 1

    made = []
    monkeypatch.setattr(ballon_mod, "make_balloon", lambda *_a: made.append(1))
    ballon_mod.update_spawner(s, SimpleNamespace(cnt=0, p0=60))
    assert made == ([] if away else [1])

    monkeypatch.setattr(barrel_mod, "_advance", lambda *_a: False)
    monkeypatch.setattr(barrel_mod, "_landing_probe", lambda *_a: None)
    monkeypatch.setattr(barrel_mod, "look_ahead_turns", lambda *_a: False)
    barrel = SimpleNamespace(state=0, pos=0, x=50, y=50, x16=50 << 16, y16=50 << 16, vx16=0, vy16=0, detached=False)
    s.level = SimpleNamespace(barrel_art=SimpleNamespace(wait=None, walk=None))
    barrel_mod.update_barrel(s, barrel, 50, 50)
    assert barrel.detached is not away


def test_an_object_only_the_wider_window_holds_survives_the_change_of_plane(state) -> None:
    s = state
    p = s.player
    p.x, p.y, p.on_ground = 200 - p.width / 2, 240 - p.height, True
    enemy = s.dormant[1].entities.enemies[1]
    init_enemy(enemy)
    enemy.x = enemy.place_x = 40 + 320 + 175  # camera x 40: out of 160, inside 190
    enemy.rest = 10**6
    for wait in (0, 1, 1):  # every phase of the release pass
        for _ in range(wait):
            s.tick(IDLE)
        s.enter_plane(1, keep_zoom=True)
        assert s.sight == planelife.FAR
        s.enter_plane(0, keep_zoom=True)
        assert s.sight == planelife.NEAR
    for t, _ in enumerate(_cross(s)):
        if planelife.sight_of(s, 1) == planelife.FAR:
            assert enemy.spawned, t
    assert not enemy.spawned and t > 60  # let go once the plane is near


def test_a_plane_out_of_range_is_emptied_by_the_crossing_and_then_rests(state) -> None:
    s = state
    enemy = s.dormant[1].entities.enemies[0]
    for _ in range(10):
        s.tick(IDLE)
    assert enemy.spawned
    s.zoom_offset = 700  # plane 1 at a depth below 67
    assert planelife.sight_of(s, 1) == planelife.SHUT
    before = enemy_to_tuple(enemy)
    s.tick(IDLE)
    assert enemy_to_tuple(enemy) == before  # nothing is stepped there
    s.crossing = object()
    for _ in range(3):
        planelife.step_other_planes(s)
        s.tick_count += 1
    assert not enemy.spawned


def test_a_snapshot_keeps_both_planes_and_goes_on_alike(state) -> None:
    s = state
    for _ in range(77):
        s.tick(IDLE)
    blob = json.loads(json.dumps(capture(s).to_dict()))
    other = new_game_state(s.level)
    restore(other, Snapshot.from_dict(blob))
    for _ in range(90):
        s.tick(IDLE)
        other.tick(IDLE)
    assert capture(other).to_dict() == capture(s).to_dict()
    assert _picture(other) == _picture(s)


def test_a_level_without_zoom_planes_steps_no_other_plane(tmp_path, monkeypatch) -> None:
    path = tmp_path / "ONE.WLD"
    path.write_bytes(backdrop_world([tp._plane0(), tp._plane2()], records=tp.RECORDS))
    s = new_game_state(load_level(path, playfield=0, hero_planes=(), backdrop_planes=(1,)))
    monkeypatch.setattr(planelife, "_step_objects", lambda _s: pytest.fail("stepped"))
    for _ in range(20):
        s.tick(IDLE)
    assert s.sight == planelife.NEAR


def test_a_sound_is_as_loud_as_its_plane_is_near(state) -> None:
    s = state
    assert [audio._plane_depth(s, n) for n in (0, 1, 2)] == [144, 94, 44]
    s.zoom_offset = -335
    assert [audio._plane_depth(s, n) for n in (0, 1, 2)] == [194, 144, 94]


# --- drawing: the same picture ---------------------------------------------------------------------


@pytest.mark.parametrize("k", [1, 2, 4])
def test_the_ready_made_planes_draw_the_plain_picture(state, k, monkeypatch) -> None:
    s = state
    s.camera.cam_x, s.camera.cam_y_fp = 590, 60 << 16  # the far plane wraps here
    for w in (0, -5, -95, -170, -330, -335):
        s.zoom_offset = w
        monkeypatch.setattr(bake, "ENABLED", True)
        fast = _picture(s, k)
        monkeypatch.setattr(bake, "ENABLED", False)
        assert _picture(s, k) == fast


INDICES = tuple((x * 5 + y * 3) % 7 for y in range(9) for x in range(12))
PALETTE = Palette565(1, tuple(range(1000, 1256)))


@pytest.mark.parametrize("kind", ["plain", "2x", "zoomed", "zoomed 2x"])
@pytest.mark.parametrize("angle", [0, 1, 100, 256, 400, 512, 700, 768, 1023, 1500])
def test_a_kept_turned_sprite_is_the_turned_sprite(kind, angle) -> None:
    def target():
        base = new_framebuffer(60, 50, scale=2 if "2x" in kind else 1)
        if "zoomed" not in kind:
            return base, base
        return base, zoomplane.ZoomFramebuffer(base, 806, zoomplane.plane_offsets(806, 3, 32, 60))

    for at in ((30, 25), (2, 3), (58, 47), (300, 20)):
        (a, fa), (b, fb) = target(), target()
        pix: dict[int, int] = {}
        x, y = at[0] - 5, at[1] - 4
        rotate.blit_rotated(pix, fa.width, fa.height, PALETTE.words, INDICES, 12, 9, x, y, angle, at)
        for i, word in pix.items():
            fa.set(i % fa.width, i // fa.width, word)
        rotate.draw_rotated(fb, PALETTE, INDICES, 12, 9, at, -5, -4, angle)
        assert a.to_bytes() == b.to_bytes()


# --- drawing: what a frame may cost (counts, so that no clock is needed) ----------------------------


def test_a_crossing_makes_few_pieces_per_frame_and_scales_no_tile(state, monkeypatch) -> None:
    s = state
    s.entities.enemies.clear()
    s.dormant[1].entities.enemies.clear()
    prepare_scaled_art(s.level, 2)
    for _ in range(40):  # standing at the bridge
        s.player.x = 200 - s.player.width / 2
        s.tick(IDLE)
        _picture(s, 2)
    art = zoombake.zoom_art(s.level, 2, None)
    tiles = []
    make = zoombake.ZoomArt._make_tile
    monkeypatch.setattr(zoombake.ZoomArt, "_make_tile", lambda *a: tiles.append(1) or make(*a))
    slow = lambda *_a, **_k: pytest.fail("a tile was scaled in a frame")
    monkeypatch.setattr(zoomrender, "draw_zoom_tiles", slow)
    standing, sliding = [], []
    for _ in _cross(s):
        before, w = art.builds, s.zoom_offset
        _picture(s, 2)
        (standing if w in (0, -335) else sliding).append(art.builds - before)
    assert len(sliding) > 60 and tiles == []
    assert max(standing) <= 4 and max(sliding) <= 2 and sum(sliding) <= 4
    before = art.builds
    for _ in range(10):
        _picture(s, 2)
    assert art.builds - before <= 10  # at most one ahead per frame
    assert len(art.chunks) <= zoombake.MAX_CHUNKS


def test_the_planes_share_one_backdrop(state) -> None:
    level = state.level
    assert backdrop_cache(level.on_plane(0)) is backdrop_cache(level.on_plane(1))


def test_the_rocks_are_turned_ahead(monkeypatch) -> None:
    layer = SimpleNamespace(indices=INDICES, width=12, height=9, dx=-5, dy=-4, palette_slot=None)
    art = SimpleNamespace(rocks=[SimpleNamespace(poses=[[layer]], palette_slot=6)])
    steps = sum(1 for _ in boulders_mod.turn_ahead(art, lambda _slot: PALETTE))
    assert steps == rotate.ROT_UNITS_PER_TURN
    monkeypatch.setattr(rotate, "_turned", lambda *_a: pytest.fail("turned in a frame"))
    for angle in range(0, 2048, 37):
        rotate.draw_rotated(Framebuffer(60, 50), PALETTE, INDICES, 12, 9, (30, 25), -5, -4, angle)


def test_the_collector_rests_during_a_run_only(monkeypatch) -> None:
    @run_mod._collector_restored
    def run(fail):
        run_mod._collect_now()
        assert not gc.isenabled()
        if fail:
            raise RuntimeError
        return 7

    assert gc.isenabled() and run(False) == 7 and gc.isenabled()
    with pytest.raises(RuntimeError):
        run(True)
    assert gc.isenabled()
