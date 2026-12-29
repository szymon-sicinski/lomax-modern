"""BON-B3c: the ``Flash`` twinkle and the ``BONUS`` landing coins (docs/file-formats.md §2.68.b, c).

Synthetic worlds only.  The expected numbers are the known answers of §2.68.j and the card.
"""

from __future__ import annotations

import csv
from itertools import cycle
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.flash import Flash, init_flash, update_flash
from lomax_modern.engine.landingcoins import LandingCoin, throw_coin, update_coin
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.state import CameraRig, capture, restore
from tests.fixtures.synth import (
    anim_frames_payload,
    backdrop_world,
    gnmy_entries_payload,
)

IDLE = Input()
END = 0x80
W, H = 80, 20  # cells
FLOOR_ROW = 15  # surface y 256
HERO_X = 160
FLASH_X, FLASH_Y = 200, 120
BOX = (-4, -4, 3, 3)
CENSUS = Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"


def _clip(tag: str, poses: int, rate: int):
    return (tag, tuple((1, step, 0, 0, END) for step in range(1, poses + 1)), BOX, rate)


def _world(
    tmp_path: Path,
    name: str = "BONUS",
    *,
    material: int = 2,
    flash: bool = True,
    pad: bool = False,
    flash_x: int = FLASH_X,
) -> Path:
    records = (
        ("Start", 0, ()),
        ("Flash", 0, (_clip("STAR", 7, 95),)),
        ("Flash", 0, (_clip("STAR", 6, 88),)),
        ("Geld", 0, (_clip("EINS", 6, 60), _clip("ZWEI", 6, 60))),
        ("Jumppad", 0, (_clip("PAD", 4, 64),)),
    )
    gnmy = [(0, HERO_X, 100, 0, (), None), (3, 0, 0, 0x2000, (), None)]
    if flash:
        gnmy += [(1, flash_x, FLASH_Y, 0, (), None), (2, flash_x + 8, FLASH_Y, 0, (), None)]
    if pad:
        gnmy.append((4, HERO_X, FLOOR_ROW * 16 + 16, 0, (), None))
    trailer = len(gnmy_entries_payload(gnmy, trailer=0)) % 4
    sprite = anim_frames_payload(0, tuple(bytes([i + 1]) for i in range(8)), width=1, height=1, flags=6)
    data = backdrop_world(
        [
            {
                "w": W,
                "h": H,
                "collision": {(x, FLOOR_ROW): 0xC0 | material for x in range(W)},
                "gnmy": gnmy,
                "gnmy_trailer": trailer,
            }
        ],
        records=records,
        sprites=(sprite,),
    )
    path = tmp_path / f"{name}.WLD"
    path.write_bytes(data)
    return path


def _state(tmp_path: Path, name: str = "BONUS", **kw):
    """The hero 20 px above the floor, falling; the camera on him."""
    level = load_level(_world(tmp_path, name, **kw))
    state = new_game_state(level)
    p = state.player
    p.x, p.y = HERO_X - p.width / 2.0, float((FLOOR_ROW + 1) * 16 - p.height - 20)
    p.vx = p.vy = 0.0
    p.on_ground = False
    state.camera = CameraRig.snap(level, p, state.view_w)
    return state


def _land(state) -> None:
    for _ in range(60):
        state.tick(IDLE)
        if state.player.on_ground:
            return
    raise AssertionError("did not land")


def _seq(*values):
    it = cycle(values)
    return lambda: next(it)


# --- Flash ------------------------------------------------------------------------------------


@pytest.mark.parametrize(("draw", "ticks"), [(0, 60), (127, 187), (128, 60)])
def test_flash_dark_time(draw: int, ticks: int) -> None:
    flash = Flash(0, 0, 0)
    init_flash(flash, lambda: draw)
    hidden = 0
    while flash.hidden:  # the init tick is the first dark one
        hidden += 1
        update_flash(flash, 7, 95, lambda: draw)
    assert hidden == ticks


def _passes(poses: int, rate: int, n: int) -> list[int]:
    flash = Flash(0, 0, 0)
    init_flash(flash, lambda: 0)
    out = []
    while len(out) < n:
        while flash.hidden:
            update_flash(flash, poses, rate, lambda: 0)
        visible = 0
        while not flash.hidden:
            assert 0 <= flash.pos >> 8 < poses
            visible += 1
            update_flash(flash, poses, rate, lambda: 0)
        out.append(visible)
    return out


def test_flash_visible_time_keeps_the_leftover_fraction() -> None:
    a = _passes(7, 95, 8)
    assert a[0] == 19 and set(a) == {18, 19}
    b = _passes(6, 88, 8)
    assert b[:2] == [18, 17] and set(b) == {17, 18}


def test_each_flash_takes_the_clip_of_its_own_record(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path))
    assert [(len(c.poses), c.rate) for c in level.flash_art.values()] == [(7, 95), (6, 88)]
    report = level.placement_report
    assert report.missing == ()
    assert {name for name, _n, _why in report.hidden} == {"Start", "Flash", "Geld"}


def test_flash_changes_nothing_but_itself(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    with_, without = _state(tmp_path / "a"), _state(tmp_path / "b", flash=False)
    assert len(with_.entities.flashes) == 2 and without.entities.flashes == []
    seen = False
    for tick in range(700):
        inp = Input(right=tick % 200 < 60, left=tick % 200 > 140, jump=tick % 90 < 20)
        with_.tick(inp)
        without.tick(inp)
        seen |= any(not f.hidden for f in with_.entities.flashes)
        assert capture(with_).to_dict() == capture(without).to_dict()
    assert seen and with_.flash_rand.state != without.flash_rand.state
    assert [with_.rand() for _ in range(32)] == [without.rand() for _ in range(32)]


def test_flash_is_released_outside_the_window_and_made_again(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(IDLE)
    assert all(f.spawned for f in state.entities.flashes)
    home = state.camera.cam_x
    state.camera.cam_x = 900
    state.camera.update = lambda *a, **k: None
    for _ in range(4):
        state.tick(IDLE)
    assert not any(f.spawned for f in state.entities.flashes)
    state.camera.cam_x = home
    for _ in range(4):
        state.tick(IDLE)
    assert all(f.spawned and f.hidden and f.dark >= 57 for f in state.entities.flashes)


# --- the landing coins -------------------------------------------------------------------------


def test_coin_known_answers() -> None:
    low = throw_coin(134, 788, 0.0, _seq(0, 0, 0, 0, 0))
    assert (low.vx16 / 65536, low.vy16 / 65536) == (-1.640625, -2.5)
    assert (low.tag, low.mirrored, low.x16 >> 16, low.y16 >> 16) == ("ZWEI", False, 130, 788)
    high = throw_coin(134, 788, 0.0, _seq(4, 8, 7, 31, 31))
    assert (high.vx16 / 65536, high.vy16 / 65536) == (1.75, -6.375)
    assert (high.tag, high.mirrored, high.x16 >> 16) == ("EINS", True, 137)
    moving = throw_coin(0, 0, -3.0, _seq(0, 0, 0, 15, 0))
    assert moving.vx16 / 65536 == -1.5


@pytest.mark.parametrize(("material", "gravity"), [(2, 0.1875), (0, 0.09375)])
def test_coin_motion(material: int, gravity: float) -> None:
    coin = LandingCoin("EINS", False, 0, 0, 65536, -3 * 65536)
    update_coin(coin, material)
    assert coin.vx16 == 65536 - 512
    assert coin.vy16 / 65536 == -3 + gravity
    assert (coin.x16, coin.y16) == (coin.vx16, coin.vy16)  # the new speed moves it
    assert coin.pos == 60
    near = LandingCoin("EINS", False, 0, 0, -100, 0)
    update_coin(near, material)
    assert near.vx16 == 0


def test_a_bonus_landing_throws_three_coins_and_pays_nothing(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _land(state)
    coins = state.landing_coins.coins
    assert len(coins) == 3
    assert all(c.y16 >> 16 == (FLOOR_ROW + 1) * 16 and c.pos == 0 for c in coins)
    assert all(-4 <= (c.x16 >> 16) - HERO_X <= 3 for c in coins)
    start = [c.y16 for c in coins]
    state.tick(IDLE)
    assert len(state.landing_coins.coins) == 3  # standing is not another landing
    assert all(c.y16 < y for c, y in zip(coins, start))  # through the hero, upwards first
    for _ in range(200):
        state.tick(IDLE)
    assert state.landing_coins.coins == []  # fell through the ground, out of the window
    assert state.coins == 0 and state.entities.coins == []


def test_every_later_landing_throws_again_and_the_hero_stream_is_untouched(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _land(state)
    first = state.landing_coins.rand.state
    for _ in range(30):
        state.tick(IDLE)
    while state.player.on_ground:
        state.tick(Input(jump=True))
    _land(state)
    assert state.landing_coins.rand.state != first
    assert len(state.landing_coins.coins) >= 3


@pytest.mark.parametrize(("name", "material"), [("MEDIEVAL", 2), ("BONUS", 0), ("BONUS", 1)])
def test_no_particles_elsewhere(tmp_path: Path, name: str, material: int) -> None:
    state = _state(tmp_path, name, material=material)
    _land(state)
    for _ in range(5):
        state.tick(IDLE)
    assert state.landing_coins.coins == []


def test_no_coins_on_an_object(tmp_path: Path) -> None:
    state = _state(tmp_path, pad=True)
    surface = state.entities.jumppads[0].surface(0)
    state.player.y = float(surface - state.player.height - 4)
    _land(state)
    assert int(state.player.y + state.player.height) == surface
    assert state.landing_coins.coins == [] and state.landing_coins.material == 0


def test_a_rebuild_and_a_restore_drop_the_coins_and_twinkles(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _land(state)
    snapshot = capture(state)
    restore(state, snapshot)
    assert state.landing_coins.coins == []
    assert not any(f.spawned for f in state.entities.flashes)
    state.landing_coins.coins = [LandingCoin("EINS", False, 0, 0, 0, 0)]
    state.rebuild_level()
    assert state.landing_coins.coins == []


# --- drawing -----------------------------------------------------------------------------------


def test_flash_is_behind_the_hero_and_coins_in_front(tmp_path: Path) -> None:
    state = _state(tmp_path, flash_x=HERO_X)
    _land(state)
    flash = state.entities.flashes[0]
    flash.spawned, flash.hidden, flash.pos = True, False, 0
    state.entities.flashes[1].spawned = False
    cam = state.camera
    feet_y = int(state.player.y + state.player.height)
    flash.x, flash.y = HERO_X, feet_y - 5  # inside the hero's marker box
    state.landing_coins.coins = []

    def pixel(x: int, y: int) -> int:
        frame = render_tiles(state.level, state)
        return frame.pixels[(y - cam.cam_y) * frame.width + (x - cam.cam_x)]

    behind = pixel(HERO_X, feet_y - 5)
    state.entities.flashes[0].hidden = True
    assert pixel(HERO_X, feet_y - 5) == behind  # the hero covers it
    state.entities.flashes[0].hidden = False
    flash.y = 140  # clear of the hero and of the placement markers
    drawn = pixel(HERO_X, 140)
    flash.hidden = True
    assert pixel(HERO_X, 140) != drawn
    bare = pixel(HERO_X, feet_y - 5)
    state.landing_coins.coins = [
        LandingCoin("EINS", True, HERO_X << 16, (feet_y - 5) << 16, 0, 0)
    ]
    assert pixel(HERO_X, feet_y - 5) != bare


# --- census ------------------------------------------------------------------------------------


def test_bonus_census_rows() -> None:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["world"] == "BONUS"]
    for name, role in (("Flash", "flash"), ("Geld", "geld")):
        picked = [r for r in rows if r["name"] == name]
        assert picked
        assert {(r["census_role"], r["engine_status"]) for r in picked} == {(role, "tested")}
    for r in rows:
        assert int(r["missing"]) == 0
        assert int(r["drawn"]) + int(r["hidden_by_design"]) == int(r["placements"])
