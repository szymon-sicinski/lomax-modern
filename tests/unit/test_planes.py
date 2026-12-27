"""LV-13a: hero planes in the engine (loader, state, snapshot).  Synthetic worlds only.

Plane 0 is the home plane: 40x15 cells, floor row 10, a ``Bridge``.  Plane 1: 30x20 cells,
floor row 14, a wall column, two Henchlemmen and a ``Revive``.  Plane 2 is a pure backdrop.
"""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import art
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.contact import step_contact
from lomax_modern.engine.enemies import enemy_to_tuple, init_enemy
from lomax_modern.engine.entities import Henchlemming
from lomax_modern.engine.level import bridge_planes
from lomax_modern.engine.solve import _IdleRand
from lomax_modern.engine.state import PLANE_FIELDS, Snapshot, capture, restore
from tests.fixtures.synth import backdrop_world
from tests.unit.test_contact import _hero

START, HENC, BRIDGE, SCROLL, PARA, REVIVE, MUSIC = range(7)
RECORDS = [
    ("Start", 0x10, []),
    ("Henchlemming", 0x10, []),
    ("Bridge", 0x10, []),
    ("ScrollMap", 0x70, []),
    ("Parallax", 0x10, []),
    ("Revive", 0x10, []),
    ("Music", 0x10, []),
]
FLOOR0, FLOOR1 = 160, 224  # where enemies stand
SURF0, SURF1 = 176, 240  # the floors' surface y (the bottom of the floor row)
REVIVE_Y = 232
WALL_X = 96  # plane 1's wall column spans x 96..111, y 160..223


def _e(kind, x, y, params=(0,)):
    return (kind, x, y, 0, params, None)


def _plane0():
    return {
        "w": 40,
        "h": 15,
        "collision": {(x, 10): 0xC0 for x in range(40)},
        "gnmy": [
            _e(START, 64, 176, (1,)),
            _e(BRIDGE, 200, 100),
            _e(HENC, 500, FLOOR0),
            _e(MUSIC, 10, 10, (5,)),
        ],
    }


def _tall_plane0():
    """320 px tall: the camera range of a zoom section (§2.69.c) is then 32 .. 80."""
    return {**_plane0(), "h": 20}


def _plane1():
    collision = {(x, 14): 0xC0 for x in range(30)}
    collision.update({(6, y): 0x80 for y in range(10, 14)})
    return {
        "w": 30,
        "h": 20,
        "collision": collision,
        "gnmy": [
            _e(HENC, 100, FLOOR1),
            _e(HENC, 400, FLOOR1),
            _e(SCROLL, 0, 0, (0, 50, 0, 50, 0, 0, 0)),
            _e(REVIVE, 150, REVIVE_Y),
        ],
    }


def _plane2():
    return {"w": 8, "h": 8, "gnmy": [_e(SCROLL, 0, 0, (0, 25, 0, 25, 0, 0, 0))]}


@pytest.fixture
def path(tmp_path: Path) -> Path:
    out = tmp_path / "TWO.WLD"
    out.write_bytes(backdrop_world([_plane0(), _plane1(), _plane2()], records=RECORDS))
    return out


@pytest.fixture
def level(path: Path):
    return load_level(path, playfield=0, backdrop_planes=(1, 2))


def _settle(state, limit=80):
    for _ in range(limit):
        state.tick(Input())
        if state.player.on_ground:
            return
    raise AssertionError("the hero did not land")


def _put(entities, x, y):
    e = Henchlemming(len(entities.enemies), x, y, 0, x=x, y=y)
    init_enemy(e)
    e.rest = 10**9
    entities.enemies.append(e)
    return e


def _feet(state):
    return state.player.y + state.player.height


# --- loader -----------------------------------------------------------------------------


def _g(*names):
    return tuple(SimpleNamespace(name=n) for n in names)


def test_bridge_planes_cases() -> None:
    assert bridge_planes([_g("Start"), _g()], 0, {1}) == (0,)
    chain = [_g("Bridge"), _g("Bridge"), _g("Bridge", "Other"), _g("Start")]
    assert bridge_planes(chain, 0, {1, 2, 3}) == (0, 1, 2, 3)
    assert bridge_planes(chain, 0, {1}) == (0, 1)  # the last active plane has a Bridge
    assert bridge_planes(chain, 0, {2, 3}) == (0,)  # P + 1 is not active
    assert bridge_planes(chain, 2, {3}) == (2, 3)


def test_level_planes_and_api(level) -> None:
    assert level.hero_planes == (0, 1)
    assert level.active_planes == (0, 1, 2)
    view = level.on_plane(1)
    assert level.on_plane(0) is level and view.playfield == 1
    assert view.home is level and level.home is level
    assert view.planes is level.planes and set(level.planes) == {0, 1}
    assert [b.plane for b in view.backdrops] == [2]
    assert (view.width_px, view.height_px) == (480, 320)
    assert (level.width_px, level.height_px) == (640, 240)
    assert [e.name for e in view.scroll] == ["ScrollMap"] and level.scroll == ()
    with pytest.raises(ValueError, match=r"\(0, 1\)"):
        level.on_plane(2)
    assert view.music_cue == level.music_cue and level.music_cue is not None


def test_census_per_plane(level) -> None:
    census = level.census()
    assert set(census) == {0, 1}
    assert [census[p].total for p in (0, 1)] == [
        len(level.gnmy),
        len(level.on_plane(1).gnmy),
    ]
    assert level.on_plane(1).placement_report is census[1]


@pytest.mark.parametrize("plane", [0, 1])
def test_view_equals_a_load_of_that_plane(path: Path, level, plane: int) -> None:
    above = tuple(p for p in level.active_planes if p > plane)
    assert level.on_plane(plane) == load_level(
        path, playfield=plane, backdrop_planes=above
    )


def test_explicit_hero_planes(path: Path) -> None:
    level = load_level(path, playfield=0, backdrop_planes=(1, 2), hero_planes=(2,))
    assert level.hero_planes == (0, 2)
    assert level.on_plane(2).playfield == 2
    one = load_level(path, playfield=0, backdrop_planes=(1, 2), hero_planes=())
    assert one.hero_planes == (0,) and one.planes == {}
    with pytest.raises(art.ArtError):
        load_level(path, playfield=0, backdrop_planes=(2,), hero_planes=(1,))


def test_one_plane_level_has_no_plane_machinery(path: Path) -> None:
    level = load_level(path, playfield=1, backdrop_planes=(2,))
    assert level.planes == {} and level.hero_planes == (1,) and level.home is level
    state = new_game_state(level)
    assert state.dormant == {} and state.player.plane == 1
    data = capture(state).to_dict()
    assert not {"plane", "respawn_plane", "planes"} & set(data)
    restore(state, Snapshot.from_dict(data))


def test_state_pickles_without_a_level(level) -> None:
    state = new_game_state(level)
    state.rand = _IdleRand()
    state.level = None
    assert pickle.loads(pickle.dumps(state)).dormant.keys() == {1}


# --- collision, contact ----------------------------------------------------------------


def test_floor_probe_solid_and_wall_follow_the_plane(level) -> None:
    zero, one = level.on_plane(0), level.on_plane(1)
    assert zero.floor_probe(40, 165)[0] == SURF0 and one.floor_probe(40, 165) is None
    assert one.floor_probe(40, 230)[0] == SURF1 and zero.floor_probe(40, 230) is None
    assert one.solid_px(WALL_X + 4, 200) and not zero.solid_px(WALL_X + 4, 200)


@pytest.mark.parametrize(("plane", "floor"), [(0, SURF0), (1, SURF1)])
def test_hero_lands_on_his_planes_floor(level, plane: int, floor: int) -> None:
    state = new_game_state(level)
    state.enter_plane(plane)
    _hero(state, 40, 100)
    _settle(state)
    assert _feet(state) == floor


def test_wall_stops_the_hero_in_plane_1_only(level) -> None:
    final = {}
    for plane, floor in ((0, SURF0), (1, SURF1)):
        state = new_game_state(level)
        state.enter_plane(plane)
        _hero(state, 70, floor - 1, ground=True)
        for _ in range(90):
            state.tick(Input(right=True))
        final[plane] = state.player.x + state.player.width
    assert final[1] <= WALL_X < final[0]


def test_contact_only_in_the_hero_plane(level) -> None:
    state = new_game_state(level)
    _settle(state)
    x, y = int(state.player.centre_x), FLOOR0
    _put(state.dormant[1].entities, x, y)
    step_contact(state)
    assert state.contacts == []
    _put(state.entities, x, y)
    step_contact(state)
    assert len(state.contacts) == 1


@pytest.mark.parametrize(("hero", "other", "floor"), [(0, 1, FLOOR0), (1, 0, FLOOR1)])
def test_tick_runs_contact_for_the_hero_plane_only(
    level, hero: int, other: int, floor: int
) -> None:
    state = new_game_state(level)
    state.enter_plane(hero)
    _hero(state, 300, floor, ground=True)
    x = int(state.player.centre_x)
    _put(state.dormant[other].entities, x, floor)
    state.tick(Input())
    assert state.contacts == []
    _put(state.entities, x, floor)
    state.tick(Input())
    assert len(state.contacts) == 1


# --- spawn windows, freezing -----------------------------------------------------------


def test_dormant_enemies_never_spawn_and_resume_on_return(level) -> None:
    state = new_game_state(level)
    state.enter_plane(1)
    _hero(state, 60, FLOOR1, ground=True)
    other = state.dormant[0].entities.enemies[0]
    init_enemy(other)
    other.spawned, other.rest = True, 0
    frozen = enemy_to_tuple(other)
    for _ in range(200):
        state.tick(Input())
    assert enemy_to_tuple(other) == frozen
    assert state.entities.enemies[0].spawned

    state.enter_plane(0)
    near = state.dormant[1].entities.enemies[0]
    near_tuple = enemy_to_tuple(near)
    _hero(state, 300, FLOOR0, ground=True)
    for _ in range(200):
        state.tick(Input())
    assert enemy_to_tuple(near) == near_tuple
    assert enemy_to_tuple(other) != frozen


def test_enemy_in_view_of_the_other_plane_does_not_spawn(level) -> None:
    state = new_game_state(level)
    for _ in range(200):
        state.tick(Input())
    assert not any(e.spawned for e in state.dormant[1].entities.enemies)
    state.enter_plane(1)
    for _ in range(200):
        state.tick(Input())
    assert state.entities.enemies[0].spawned


# --- camera ----------------------------------------------------------------------------


def test_camera_clamps_to_the_hero_plane_and_carries_y_and_speed(level) -> None:
    state = new_game_state(level)
    state.enter_plane(1)
    _hero(state, 440, FLOOR1, ground=True)
    state.camera.cam_y_fp, state.camera.speed_fp = 70 << 16, 12345
    state.enter_plane(0)
    assert (state.camera.cam_y_fp, state.camera.speed_fp) == (
        0,
        12345,
    )  # plane 0 is 240 tall
    assert state.camera.cam_x == 440 - 160
    state.enter_plane(1)
    assert state.camera.cam_x == 480 - state.view_w
    assert state.camera.speed_fp == 12345 and state.view_w == 320


def test_plane_camera_of_the_other_plane_follows_its_scrollmap(level) -> None:
    state = new_game_state(level)
    state.camera.cam_x, state.camera.cam_y_fp = 100, 40 << 16
    assert state.plane_camera(0) == (100, 40)
    assert state.plane_camera(1) == (50, 20)  # p1 = p3 = 50 %
    state.enter_plane(1)
    assert state.plane_camera(1) == (state.camera.cam_x, state.camera.cam_y)
    assert state.plane_camera(0) == (0, 0)  # plane 0 has no ScrollMap


# --- enter_plane -----------------------------------------------------------------------


def test_enter_plane_swaps_and_resets_plane_indices(level) -> None:
    state = new_game_state(level)
    here, there = state.entities, state.dormant[1].entities
    p = state.player
    p.x, p.y, p.vx, p.rope, p.pad_platform, p.push_tree, p.in_box = (
        77.0,
        55.0,
        1.5,
        2,
        3,
        4,
        True,
    )
    state.helmet = True
    state.enter_plane(1)
    assert state.entities is there and state.dormant[0].entities is here
    assert state.level is level.on_plane(1) and p.plane == 1
    assert (p.x, p.y, p.vx, state.helmet) == (77.0, 55.0, 1.5, True)
    assert (p.rope, p.pad_platform, p.push_tree, p.in_box) == (-1, -1, -1, False)
    state.enter_plane(1)  # no-op
    assert state.entities is there
    assert (
        state.plane_state(0).entities is here and state.plane_state(1).entities is there
    )


def test_enter_unknown_plane_changes_nothing(level) -> None:
    state = new_game_state(level)
    before = json.dumps(capture(state).to_dict(), sort_keys=True)
    entities, lvl = state.entities, state.level
    with pytest.raises(ValueError):
        state.enter_plane(2)
    with pytest.raises(ValueError):
        state.plane_state(2)
    assert state.entities is entities and state.level is lvl and state.player.plane == 0
    assert json.dumps(capture(state).to_dict(), sort_keys=True) == before


def test_sounds_carry_the_hero_plane(level) -> None:
    state = new_game_state(level)
    state.emit_sound(5)
    state.enter_plane(1)
    state.emit_sound(5)
    assert [s.plane for s in state.sounds] == [0, 1]


# --- snapshot --------------------------------------------------------------------------


def _touch_revive(state):
    _hero(state, 150, SURF1, ground=True)
    state.tick(Input())


def test_snapshot_json_round_trip_in_plane_1(level) -> None:
    state = new_game_state(level)
    far = state.entities.enemies[0]
    init_enemy(far)
    far.spawned, far.x = True, 480
    state.enter_plane(1)
    _touch_revive(state)
    assert state.respawn_plane == 1 and state.entities.touched_revive == 0
    state.entities.enemies[1].killed = True
    snap = capture(state)
    assert (
        snap.playfield == 0 and snap.plane == 1 and [n for n, _ in snap.planes] == [0]
    )
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again.to_dict() == snap.to_dict()

    other = new_game_state(level)
    restore(other, again)
    assert other.player.plane == 1 and other.level is level.on_plane(1)
    assert other.respawn_plane == 1 and other.entities.touched_revive == 0
    assert (
        other.entities.enemies[1].killed
        and other.dormant[0].entities.enemies[0].spawned
    )
    assert other.dormant[0].entities.enemies[0].x == 480

    for current in (state, other):
        for _ in range(120):
            current.tick(Input(right=True))
    assert capture(other).to_dict() == capture(state).to_dict()
    assert enemy_to_tuple(other.dormant[0].entities.enemies[0]) == enemy_to_tuple(far)


def test_old_save_loads_into_a_two_plane_state(level) -> None:
    state = new_game_state(level)
    data = capture(state).to_dict()
    assert data["plane"] == 0 and data["planes"][0][0] == 1
    for key in ("plane", "respawn_plane", "planes"):
        del data[key]
    other = new_game_state(level)
    other.enter_plane(1)
    restore(other, Snapshot.from_dict(data))
    assert other.player.plane == 0 and other.level is level


# --- respawn, rebuild ------------------------------------------------------------------


def test_respawn_without_a_revive_goes_to_the_home_start(level) -> None:
    state = new_game_state(level)
    state.enter_plane(1)
    _hero(state, 300, SURF1, ground=True)
    state.respawn()
    assert state.player.plane == 0 and state.level is level
    assert state.player.x == 64 - state.player.width / 2


def test_respawn_in_the_plane_of_the_touched_revive(level) -> None:
    state = new_game_state(level)
    state.enter_plane(1)
    _touch_revive(state)
    state.enter_plane(0)
    other = state.entities.enemies[0]
    init_enemy(other)
    other.spawned = True
    state.respawn()
    p = state.player
    assert p.plane == 1 and state.level is level.on_plane(1)
    assert (p.x + p.width / 2, p.y + p.height) == (150, REVIVE_Y)
    assert state.entities.touched_revive == 0  # kept per plane through the rebuild
    assert (
        not state.dormant[0].entities.enemies[0].spawned
    )  # the dormant plane was rebuilt
    assert len(state.rebuilds) == 1


# --- review follow-ups -----------------------------------------------------------------


def test_enter_plane_takes_y_from_the_arrival_planes_scrollmap(path: Path) -> None:
    state = _world(path, "HALF.WLD", (0, 50, 0, 50, 0, 0, 0))
    state.camera.cam_x, state.camera.cam_y_fp = 100, (80 << 16) | 0x1234
    state.camera.speed_fp = 77
    state.enter_plane(1)  # plane 1: 50 % of y; the old y (80) must not be carried
    assert state.camera.cam_y_fp == (40 << 16) | 0x1234
    assert state.camera.speed_fp == 77


def test_enter_plane_without_a_y_jump_keeps_the_fraction(path: Path) -> None:
    world = path.with_name("FLAT.WLD")
    p1 = _plane1()
    p1["gnmy"] = [(SCROLL, 0, 0, 0, (0, 100, 0, 100, 0, 0, 0), None)]
    world.write_bytes(backdrop_world([_tall_plane0(), p1, _plane2()], records=RECORDS))
    state = new_game_state(load_level(world, playfield=0, backdrop_planes=(1, 2)))
    state.camera.cam_y_fp = (50 << 16) | 0x4321  # inside the clamp (32..80)
    state.enter_plane(1)
    assert state.camera.cam_y_fp == (50 << 16) | 0x4321


def test_restore_of_an_old_save_leaves_a_dormant_plane_fresh(level) -> None:
    state = new_game_state(level)
    old = capture(state).to_dict()
    for key in ("plane", "respawn_plane", "planes"):
        del old[key]
    fresh = enemy_to_tuple(state.dormant[1].entities.enemies[0])
    state.enter_plane(1)
    state.entities.enemies[0].x += 40
    state.entities.touched_revive = 0
    state.respawn_plane = 1
    state.enter_plane(0)
    restore(state, Snapshot.from_dict(old))
    assert state.player.plane == 0 and state.respawn_plane == 0
    assert enemy_to_tuple(state.dormant[1].entities.enemies[0]) == fresh
    assert state.dormant[1].entities.touched_revive is None


def _world(path: Path, name: str, scroll_params) -> object:
    world = path.with_name(name)
    p1 = _plane1()
    p1["gnmy"] = [(SCROLL, 0, 0, 0, scroll_params, None)]
    world.write_bytes(backdrop_world([_tall_plane0(), p1, _plane2()], records=RECORDS))
    return new_game_state(load_level(world, playfield=0, backdrop_planes=(1, 2)))


def test_enter_plane_is_inside_the_entered_plane_at_once(path: Path) -> None:
    state = _world(path, "TALL.WLD", (0, 100, 0, 100, 0, 200, 0))  # y = cam y + 200
    state.camera.cam_y_fp = 40 << 16
    state.enter_plane(1)  # plane 1 is 320 tall: its y is at most 80
    assert state.camera.cam_y == 80


def test_enter_plane_adds_the_scrollmap_y_offset(path: Path) -> None:
    state = _world(path, "OFFS.WLD", (0, 50, 0, 50, 0, 30, 0))
    state.camera.cam_y_fp = 40 << 16
    state.enter_plane(1)
    assert state.camera.cam_y == 40 * 50 // 100 + 30


def test_camera_follows_the_heros_plane_in_x_and_shares_the_smallest_y_range(level) -> None:
    state = new_game_state(level)
    state.enter_plane(1)
    _hero(state, 460, FLOOR1, ground=True)
    for _ in range(300):
        state.tick(Input())
    # [V] 0x40ECE5: plane 0 is 240 px tall, so the 320 px of plane 1 do not scroll (§2.69.c)
    assert (state.camera.cam_x, state.camera.cam_y) == (480 - 320, 0)


PLANE_STATE_FIELDS = (
    "entities",
    "critters",
    "freed",
    "lemming_fx",
    "rock_bursts",
    "boom_bursts",
    "bubbles",
    "bubble_bursts",
)


def test_every_plane_state_field_is_swapped_and_restored(level) -> None:
    assert PLANE_FIELDS == PLANE_STATE_FIELDS
    state = new_game_state(level)
    home = {n: getattr(state, n) for n in PLANE_STATE_FIELDS}
    state.enter_plane(1)
    for n in PLANE_STATE_FIELDS:
        assert getattr(state, n) is not home[n], n
        assert getattr(state.dormant[0], n) is home[n], n
    there = {n: getattr(state, n) for n in PLANE_STATE_FIELDS}
    state.enter_plane(0)
    for n in PLANE_STATE_FIELDS:
        assert getattr(state, n) is home[n], n
        assert getattr(state.dormant[1], n) is there[n], n
