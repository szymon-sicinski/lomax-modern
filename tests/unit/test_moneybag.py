"""FL19: Moneybag swing, hit, fall, bursts, coins, despawn (docs/file-formats.md §2.16).

Synthetic levels only.  Expected numbers come from the spec (§2.16.b-e), never from calling
the code under test.  Physics tests drive ``step_moneybags`` directly (hero not ticked, camera
fixed); the hit and snapshot tests go through ``GameState.tick``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine import moneybag as mb
from lomax_modern.engine.enemies import Henchlemming
from lomax_modern.engine.entities import MONEYBAG_BURST_COINS, Pot
from lomax_modern.engine.helmet import Projectile
from lomax_modern.engine.hits import _release_pot, kill_enemy
from lomax_modern.engine.moneybag import (
    FALL,
    HANG,
    LAND,
    RELEASED,
    Coin,
    hit_bag,
    new_moneybags,
    step_moneybags,
)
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

W, H, FLOOR_ROW = 40, 15, 10
SURFACE = (
    FLOOR_ROW + 1
) * 16  # a 0xC0 cell is a one-way surface at its bottom edge: 176
NAMES = ("Start", "Moneybag")
START, BAG = range(2)
IDLE = Input()
ONE = 65536


def _entry(kind, x, y):
    return (kind, x, y, 0, (1,), None)


def _world(tmp_path: Path, bags, walls=()) -> Path:
    """Floor on ``FLOOR_ROW``; ``walls`` are ``(col, row, byte)`` cells."""
    wall = {(c, r): b for c, r, b in walls}
    cells = [
        (0, 0xC0 if row == FLOOR_ROW else wall.get((col, row), 0))
        for row in range(H)
        for col in range(W)
    ]
    entries = [_entry(START, 64, FLOOR_ROW * 16 - 24 + 40)]
    entries += [_entry(BAG, x, y) for x, y in bags]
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


def _state(tmp_path: Path, bags=((88, 100),), walls=()):
    state = new_game_state(load_level(_world(tmp_path, bags, walls)))
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=0)
    state.death_timer = 1  # nothing can pick a coin up unless a test says so
    return state


def _run(state, n: int) -> None:
    """``n`` ticks of the bag/coin pass only (the hero is not ticked)."""
    for _ in range(n):
        step_moneybags(state)
        state.tick_count += 1


def _hero(state, feet_x: int, feet_y: int, *, vx: float = 0.0) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width // 2, float(feet_y - p.height)
    p.vx, p.vy, p.on_ground, p.facing = vx, 0.0, False, 1
    p.jump_straight = True


def _hit_by_spin(state, feet_x: int, feet_y: int, vx: float = 0.0) -> None:
    """One real tick with the hero spinning at the given feet position."""
    state.death_timer = 0
    _hero(state, feet_x, feet_y, vx=vx)
    state.player.spin_air = True
    state.tick(IDLE)


# --- the hanging bag -----------------------------------------------------------


def test_named_constants_and_property() -> None:
    assert mb.MONEYBAG_FALLS_ON_HIT is True
    assert mb.MONEYBAG_HIT_REQUIRES_SWING is True
    assert mb.HANG_BOX == (-8, -3, 8, 44)
    assert mb.COIN_BOX == (-3, -11, 3, -5)


def test_swing_init_ranges(tmp_path: Path) -> None:
    state = _state(tmp_path, [(40 + i * 8, 60) for i in range(32)])
    bags = state.entities.moneybags
    assert len(bags) == 32
    for bag in bags:
        assert bag.state == HANG and bag.is_swinging
        assert bag.angle in range(-160, 151, 10)  # (5 * (r & 31) - 80) * 2
        assert 28 <= bag.target <= 35 and bag.velocity == 30
    assert len({b.angle for b in bags}) > 1 and len({b.target for b in bags}) > 1


def test_swing_period_amplitude_and_first_reversal(tmp_path: Path) -> None:
    state = _state(tmp_path, [(40 + i * 8, 60) for i in range(32)])
    bags = state.entities.moneybags
    target0 = [b.target for b in bags]
    first_flip = [None] * len(bags)
    angles: list[list[int]] = [[] for _ in bags]
    for tick in range(1, 1600):
        step_moneybags(state)
        state.tick_count += 1
        for i, b in enumerate(bags):
            if first_flip[i] is None and b.target < 0:
                first_flip[i] = tick
            if tick > 300:
                angles[i].append(b.angle)
    for i, b in enumerate(bags):
        assert 8 <= first_flip[i] <= 20  # first turn-round, §2.16.b
        peak = max(angles[i])
        # §2.16.b table: the largest peak per target over all start angles (28 -> 805,
        # 30 -> 855, 32 -> 927, 35 -> 1025); a start angle on a coarser phase peaks lower.
        assert 770 <= peak <= 1025 and 770 <= -min(angles[i]) <= 1025
        limit = {28: 805, 30: 855, 32: 927, 35: 1025}.get(target0[i])
        if limit:
            assert limit - 40 <= peak <= limit
        ups = [
            t for t in range(1, len(angles[i])) if angles[i][t - 1] < 0 <= angles[i][t]
        ]
        periods = {ups[k + 1] - ups[k] for k in range(len(ups) - 1)}
        assert periods and all(168 <= p <= 186 for p in periods), (target0[i], periods)


# --- hits ----------------------------------------------------------------------


def test_spin_hits_a_hanging_bag_inside_its_window(tmp_path: Path) -> None:
    # SPIN box (-7,-50,7,-8) vs HANG box (-8,-3,8,44): open overlap, dx < 15, 5 < dy < 94.
    for dx, dy, hit in [
        (0, 20, True),
        (14, 20, True),
        (-14, 20, True),
        (16, 20, False),
        (0, 100, False),
        (0, 3, False),
    ]:
        sub = tmp_path / f"{dx}_{dy}"
        sub.mkdir()
        state = _state(sub)
        bag = state.entities.moneybags[0]
        _hit_by_spin(state, bag.px + dx, bag.py + dy)
        assert (bag.state == FALL) is hit, (dx, dy)
        assert (bag.hit_tick == 0) is hit


def test_tumb_hits_a_hanging_bag(tmp_path: Path) -> None:
    # TUMB box (-12,-41,12,-9): dx < 20, 6 < dy < 85.
    for dx, dy, hit in [(15, 30, True), (22, 30, False), (0, 90, False)]:
        sub = tmp_path / f"{dx}_{dy}"
        sub.mkdir()
        state = _state(sub)
        state.death_timer = 0
        bag = state.entities.moneybags[0]
        _hero(state, bag.px + dx, bag.py + dy)
        state.player.tumb_active = True
        state.tick(IDLE)
        assert (bag.state == FALL) is hit, (dx, dy)


def test_helmet_hits_with_the_throwers_vx_sign(tmp_path: Path) -> None:
    # helmet EINS box (-10,-18,10,-1) vs HANG box: dx < 18, -2 < dy < 62.
    for dx, dy, hit in [(17, 30, True), (25, 30, False), (0, 70, False)]:
        sub = tmp_path / f"{dx}_{dy}"
        sub.mkdir()
        state = _state(sub)
        state.death_timer = 0
        bag = state.entities.moneybags[0]
        _hero(state, 600, 150, vx=3.0)  # the hero moves right; the helmet flies left
        state.helmet_flying = True
        state.projectile = Projectile(
            x=float(bag.px + dx), y=float(bag.py + dy), vx=-5.0, vy=0.0, facing=-1
        )
        state.tick(IDLE)
        assert (bag.state == FALL) is hit, (dx, dy)
        if hit:
            assert bag.vx16 < 0  # the projectile's vx, not the hero's


def test_second_hit_is_ignored_while_falling(tmp_path: Path) -> None:
    state = _state(tmp_path)
    bag = state.entities.moneybags[0]
    hit_bag(state, bag, -1.0)
    first = (bag.vx16, bag.y16, bag.hit_tick)
    _run(state, 3)
    state.tick_count = 7
    before = (bag.state, bag.vx16, bag.vy16, bag.y16)
    hit_bag(state, bag, +9.0)  # even a direct call changes nothing
    assert (bag.state, bag.vx16, bag.vy16, bag.y16) == before
    assert bag.hit_tick == first[2] and not bag.can_be_hit
    # ... and through the hit pass: a spin over a falling bag does nothing
    _hit_by_spin(state, bag.x, bag.y + 20)
    assert bag.hit_tick == first[2]


def test_no_fall_when_the_switch_is_off(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(mb, "MONEYBAG_FALLS_ON_HIT", False)
    state = _state(tmp_path)
    bag = state.entities.moneybags[0]
    _hit_by_spin(state, bag.px, bag.py + 20)
    assert bag.state == HANG and bag.hit_tick == -1
    angle = bag.angle
    _run(state, 5)
    assert bag.state == HANG and bag.angle != angle  # still swinging
    assert (bag.x, bag.y) == (bag.px, bag.py)


def test_fall_direction_and_speed(tmp_path: Path) -> None:
    state = _state(tmp_path, [(88, 100), (95, 100), (2104 % 640, 100)])
    b0, b1, _ = state.entities.moneybags
    for hitter_vx, sign in [(-2.0, -1), (2.0, 1), (0.0, 1)]:  # zero -> right
        bag = new_moneybags(state.level)[0]
        hit_bag(state, bag, hitter_vx)
        assert bag.vx16 == sign * int(1.375 * ONE)
    hit_bag(state, b0, 1.0)
    hit_bag(state, b1, 1.0)
    assert b0.vx16 / ONE == 1.375  # 88 & 31 = 24 -> 1 + 24/64 (2104 gives the same)
    assert b1.vx16 / ONE == 1.484375  # 95 & 31 = 31 -> 1 + 31/64 (2175 gives the same)
    assert (b0.x, b0.y) == (88, 132) and b0.state == FALL  # y + 32


def test_gravity_and_cap(tmp_path: Path) -> None:
    state = _state(tmp_path, [(88, 20)])
    bag = state.entities.moneybags[0]
    hit_bag(state, bag, 1.0)
    _run(state, 1)  # the hit tick itself only sets the state
    vys = []
    while bag.state == FALL and len(vys) < 80:
        _run(state, 1)
        vys.append(bag.vy16 / ONE)
    assert vys[:26] == [0.1875 * k for k in range(1, 27)]
    assert max(vys) == 5.0 and vys[27:30] == [5.0] * 3


def test_wall_bounce_flips_vx(tmp_path: Path) -> None:
    # 0xA0: wall class, bit 0x20 blocks movement to the right; column 8 is x 128..143.
    walls = [(8, row, 0xA0) for row in range(10)]
    state = _state(tmp_path, [(122, 60)], walls)
    bag = state.entities.moneybags[0]
    hit_bag(state, bag, 1.0)
    _run(state, 1)
    assert bag.vx16 > 0
    x0 = bag.x16
    _run(state, 1)
    assert bag.vx16 < 0 and bag.x16 < x0
    # a bag hit away from the wall is not flipped
    free = _state(
        tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path,
        [(300, 60)],
        walls,
    )
    f = free.entities.moneybags[0]
    hit_bag(free, f, 1.0)
    _run(free, 4)
    assert f.vx16 > 0


# --- landing, bursts, the flat cycle ---------------------------------------------


def test_landing_burst_hop_and_54_tick_cycle(tmp_path: Path) -> None:
    state = _state(tmp_path, [(88, 100)])
    bag = state.entities.moneybags[0]
    hit_bag(state, bag, 1.0)
    coins_at: dict[int, int] = {}
    states_at: dict[int, int] = {}
    ys: dict[int, int] = {}
    for _ in range(330):
        _run(state, 1)
        t = state.tick_count - 1
        coins_at[t] = len(state.entities.coins) + sum(  # coins are never removed here
            0 for _ in ()
        )
        states_at[t] = bag.state
        ys[t] = bag.y
    first = bag.landings[0]
    assert len(bag.landings) >= 5
    assert [b - a for a, b in zip(bag.landings, bag.landings[1:])] == [54] * (
        len(bag.landings) - 1
    )  # 42 airborne + 12 animation ticks
    assert bag.y == SURFACE or bag.y < SURFACE
    assert ys[first] == SURFACE and states_at[first] == LAND
    # vy := -4.0 on landing (the hop keeps it), checked the tick after the landing
    # 12 animation ticks: 4th has the burst (3 coins), none before
    assert coins_at[first] == 0 and coins_at[first + 3] == 0
    assert coins_at[first + 4] == MONEYBAG_BURST_COINS == 3
    assert all(coins_at[first + k] == 3 for k in range(4, 13))
    assert states_at[first + 12] == FALL  # the clip wrapped
    assert ys[first + 12] == SURFACE and ys[first + 13] < SURFACE  # the hop on the 13th
    # one burst per landing, every landing
    assert bag.bursts >= len(bag.landings) - 1 and bag.bursts <= len(bag.landings)


def test_landing_sets_vy_to_minus_four(tmp_path: Path) -> None:
    state = _state(tmp_path, [(88, 100)])
    bag = state.entities.moneybags[0]
    hit_bag(state, bag, 1.0)
    for _ in range(200):
        if bag.state != FALL:
            break
        _run(state, 1)
    assert bag.state == LAND and bag.vy16 == -4 * ONE and bag.y == SURFACE


def test_burst_coins_use_consecutive_table_pairs(tmp_path: Path) -> None:
    table = [
        (1.375, -5.1875),
        (-0.4375, -5.0),
        (1.125, -5.375),
        (-1.0, -5.5),
        (0.5625, -4.9375),
        (-1.1875, -5.25),
    ]
    # FL40: entries 6-7 exist for the pots (§2.25.c); the bag still uses entries 0-5 only.
    assert [(vx / ONE, vy / ONE) for vx, vy in mb.COIN_VELOCITIES16[:6]] == table
    assert len(mb.COIN_VELOCITIES16) == 8
    seen = set()
    for i in range(6):
        sub = tmp_path / str(i)
        sub.mkdir()
        state = _state(sub, [(88, 100)])
        bag = state.entities.moneybags[0]
        bag.rng = 1000 + i * 977
        hit_bag(state, bag, 1.0)
        for _ in range(200):
            if state.entities.coins:
                break
            _run(state, 1)
        coins = state.entities.coins
        assert len(coins) == 3
        vel = [(c.vx16 / ONE, c.vy16 / ONE) for c in coins]
        starts = [s for s in range(6) if vel == [table[(s + k) % 6] for k in range(3)]]
        assert len(starts) == 1 and starts[0] < 4  # s = rand & 3
        seen.add(starts[0])
        assert (coins[0].x, coins[0].y) == (bag.x, bag.y - 16)
    assert len(seen) > 1


# --- despawn ---------------------------------------------------------------------


@pytest.mark.parametrize("phase", [0, 1, 2])
@pytest.mark.parametrize(
    "x,y",
    [(660 + 1, 100), (-340 - 1, 100), (100, 380 + 16 + 1), (100, 16 - 140 - 30)],
)
def test_class2_window_releases_within_three_calls(
    tmp_path: Path, phase: int, x, y
) -> None:
    state = _state(tmp_path)
    bag = state.entities.moneybags[0]
    bag.state, bag.anim = LAND, 0
    bag.x16, bag.y16 = x << 16, y << 16
    coin = Coin(x << 16, y << 16, 0, 0)
    state.entities.coins = [coin]
    state.tick_count = phase
    calls = 0
    while not bag.released and calls < 6:
        step_moneybags(state)
        state.tick_count += 1
        calls += 1
    assert bag.released and 1 <= calls <= 3  # at most 2 ticks late
    assert state.entities.coins == []
    _run(state, 12)
    assert bag.state == RELEASED and state.entities.coins == []  # never returns


def test_bag_and_coin_inside_the_window_stay(tmp_path: Path) -> None:
    state = _state(tmp_path)
    bag = state.entities.moneybags[0]
    bag.state = LAND
    bag.x16, bag.y16 = 600 << 16, 300 << 16  # cam (0, 16): x <= 660, y <= 396
    state.entities.coins = [
        Coin(650 << 16, 380 << 16, 0, 0)
    ]  # falls ~1.5 px: still inside
    _run(state, 3)
    assert not bag.released and len(state.entities.coins) == 1
    assert state.entities.moneybags[0].is_swinging is False


def test_hanging_bag_is_never_released(tmp_path: Path) -> None:
    state = _state(tmp_path, [(600, 60)])
    state.camera = CameraRig(cam_y_fp=16 << 16, speed_fp=0, cam_x=5000)
    _run(state, 9)
    assert state.entities.moneybags[0].state == HANG


# --- coins -----------------------------------------------------------------------


def _coin_path(tmp_path: Path, start: tuple[int, int], n: int):
    """Positions of a coin with no pickup, steps 1..n."""
    state = _state(tmp_path)
    state.entities.moneybags = []
    coin = Coin(start[0] << 16, start[1] << 16, 0, 0)
    state.entities.coins = [coin]
    path = []
    for _ in range(n):
        _run(state, 1)
        path.append((coin.x, coin.y, coin.vy16))
    return path


def test_coin_pickup_delay_and_counter(tmp_path: Path) -> None:
    ref = tmp_path / "ref"
    ref.mkdir()
    path = _coin_path(ref, (200, 60), 60)
    state = _state(tmp_path)
    state.entities.moneybags = []
    state.death_timer = 0
    state.entities.coins = [Coin(200 << 16, 60 << 16, 0, 0)]
    picked_at = None
    for k in range(60):
        x, y, _ = path[k]
        _hero(state, x, y)  # the hero follows the coin: always overlapping
        step_moneybags(state)
        state.tick_count += 1
        if not state.entities.coins and picked_at is None:
            picked_at = k + 1
    assert picked_at == 41  # nothing for 40 ticks, then the first armed tick
    assert state.coins == 1 and state.coin_sources["bags"] == 1


def test_dead_hero_cannot_pick_up(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.entities.moneybags = []
    c = Coin(200 << 16, 100 << 16, 0, 0, delay=0)
    state.entities.coins = [c]
    _hero(state, 200, 100)
    state.death_timer = 5
    _run(state, 1)
    assert state.entities.coins and state.coins == 0
    state.death_timer = 0
    _hero(state, c.x, c.y)
    _run(state, 1)
    assert state.coins == 1 and not state.entities.coins


def test_coin_bounce_gravity_cap_and_floor(tmp_path: Path) -> None:
    path = _coin_path(tmp_path, (200, 10), 140)
    vys = [vy / ONE for _x, _y, vy in path]
    assert vys[0] == 0.25 and vys[1] == 0.5  # gravity 0.25
    assert max(vys) <= 6.0 and 6.0 in vys  # capped
    bounce = [i for i, (_x, y, vy) in enumerate(path) if vy == -5 * ONE]
    assert bounce and path[bounce[0]][1] == SURFACE  # y := floor, vy := -5.0
    assert len(bounce) >= 2  # no damping: it bounces again
    # the second apex is as high as the first (no damping)
    apexes = sorted(
        min(y for _x, y, _v in path[a:b]) for a, b in zip(bounce, bounce[1:])
    )
    assert apexes[0] == apexes[-1] or abs(apexes[0] - apexes[-1]) <= 1


def test_hundred_coins_give_a_life_and_wrap(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.entities.moneybags = []
    state.death_timer = 0
    state.coins, lives = 99, state.lives
    c = Coin(200 << 16, 100 << 16, 0, 0, delay=0)
    state.entities.coins = [c]
    _hero(state, 200, 100)
    _run(state, 1)
    assert state.coins == 0 and state.lives == lives + 1


def test_pool_cap_is_29(tmp_path: Path) -> None:
    state = _state(tmp_path)
    bag = state.entities.moneybags[0]
    state.entities.coins = [Coin(0, 0, 0, 0) for _ in range(29)]
    mb._burst(state, bag)
    assert len(state.entities.coins) == 29  # a full pool skips the coins
    state.entities.coins = [Coin(0, 0, 0, 0) for _ in range(27)]
    mb._burst(state, bag)
    assert len(state.entities.coins) == 29  # two of the three fit


def test_no_coins_from_overlapping_a_bag_placement(tmp_path: Path) -> None:
    state = new_game_state(load_level(_world(tmp_path, [(64, 140)])))
    for _ in range(30):
        state.tick(IDLE)
    assert state.player.on_ground
    state.player.x = 64 - state.player.width / 2  # right on the placement's x
    for _ in range(10):
        state.tick(Input())
    assert state.coins == 0 and state.entities.coins == []
    assert state.coin_sources == {"bags": 0, "pots": 0, "enemies": 0}


def test_coin_sources(tmp_path: Path) -> None:
    state = _state(tmp_path)
    pot = Pot(index=0, gnmy_index=0, x=1, y=0, p1=-5, exists=True)
    _release_pot(state, pot)
    e = Henchlemming(index=0, place_x=0, place_y=0, flags=0, x=3, y=0)
    kill_enemy(state, e, "spin")  # odd x: FL36 makes a coin *entity*, not a direct +1
    # FL40: a pot's coins are entities too (source "pots", credited at the pick-up)
    assert state.coin_sources == {"bags": 0, "pots": 0, "enemies": 0}
    assert state.coins == 0 and len(state.entities.coins) == 6
    assert [c.source for c in state.entities.coins].count("pots") == 5


# --- snapshot --------------------------------------------------------------------


def test_snapshot_round_trip_mid_fall_ticks_identically(tmp_path: Path) -> None:
    def build(sub: str):
        d = tmp_path / sub
        d.mkdir()
        return _state(d, [(88, 100)])

    state = build("a")
    bag = state.entities.moneybags[0]
    _hit_by_spin(state, bag.px, bag.py + 20, vx=1.0)
    state.death_timer = 1
    for _ in range(25):  # mid-fall, a bit past the first landing so a coin exists
        state.tick(IDLE)
    assert bag.state in (FALL, LAND) and bag.hit_tick == 0
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    assert snap == capture(state)
    other = build("b")
    restore(other, snap)
    assert capture(other).moneybags == capture(state).moneybags
    for _ in range(120):
        state.tick(IDLE)
        other.tick(IDLE)
        assert capture(other).moneybags == capture(state).moneybags
        assert capture(other).coins_live == capture(state).coins_live
    assert capture(state).coins_live and state.entities.moneybags[0].bursts >= 2
    assert other.coin_sources == state.coin_sources


def test_old_snapshot_without_fl19_fields_loads(tmp_path: Path) -> None:
    state = _state(tmp_path)
    data = capture(state).to_dict()
    for key in ("moneybags", "coins_live", "coin_sources", "collected"):
        data.pop(key, None)
    restore(state, Snapshot.from_dict(data))
    assert len(state.entities.moneybags) == 1 and state.entities.coins == []


# --- the report ------------------------------------------------------------------


def test_report_lines(tmp_path: Path) -> None:
    state = _state(tmp_path, [(88, 100), (300, 100)])
    text = mb.moneybags_report(state)
    assert text.startswith("moneybags: 2 placements, 0 hit, 0 landings")
    assert "moneybag 0: hit at tick -" in text and "moneybag 1: hit at tick -" in text
    bag = state.entities.moneybags[0]
    hit_bag(state, bag, 1.0)
    for _ in range(200):
        if bag.landings:
            break
        _run(state, 1)
    text = mb.moneybags_report(state)
    assert text.startswith("moneybags: 2 placements, 1 hit, 1 landings")
    assert "moneybag 0: hit at tick 0" in text
    assert f"moneybag 0: landed at tick {bag.landings[0]}, +3 coins" in text
    assert mb.coins_line(state) == "coins: 0 (from bags 0, pots 0, enemies 0)"


def test_slice_report_has_the_fl19_lines(tmp_path: Path) -> None:
    path = _world(tmp_path, [(88, 100)])
    report, _ = run_slice(tmp_path, world_path=path, max_ticks=5)
    text = report.format()
    assert "coins: 0 (from bags 0, pots 0, enemies 0)" in text
    assert "moneybags: 1 placements, 0 hit, 0 landings" in text
    assert "moneybag 0: hit at tick -" in text
    assert "collect:" not in text


# --- coin on a slope: a steep bounce turns an uphill vx downhill (FL109, §2.51.d) --------

SH = 48  # rows of the slope world


def _slope_state(tmp_path: Path, cells: dict[tuple[int, int], int]):
    """A 40 x 48 world holding only the given ``(col, row): byte`` floor cells."""
    grid = [(0, cells.get((col, row), 0)) for row in range(SH) for col in range(W)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in ("Start",)], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, SH * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, SH * 2, cells=grid)),
        ("GNMY", gnmy_entries_payload([_entry(0, 64, 100)])),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "SLOPE.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    state = new_game_state(load_level(path))
    state.camera = CameraRig(cam_y_fp=0, speed_fp=0, cam_x=0)
    state.death_timer = 1
    state.entities.moneybags = []
    return state


def _descends_right(byte: int) -> dict[tuple[int, int], int]:
    """Surface y = x + 48 (45 degrees down to the right) for ``byte`` = 0xF0."""
    return {(cx, cx + 3): byte for cx in range(W)}


def _rises_right(byte: int) -> dict[tuple[int, int], int]:
    """Surface y = 607 - x (``0xF8``)."""
    return {(cx, 37 - cx): byte for cx in range(W)}


def _shallow(descends_right: bool) -> dict[tuple[int, int], int]:
    """A 1:2 run built from shape-1/shape-2 cell pairs (two cells per 16 px of height)."""
    cells: dict[tuple[int, int], int] = {}
    for cx in range(W):
        if descends_right:  # 0xE0 (y 0..7) then 0xD0 (y 8..15) of the next row down
            cells[(cx, 8 + cx // 2)] = 0xD0 if cx % 2 else 0xE0
        else:  # 0xD8 (y 15..8) then 0xE8 (y 7..0), one row up
            cells[(cx, 24 - cx // 2)] = 0xE8 if cx % 2 else 0xD8
    return cells


def _coin_bounces(state, x: int, y: int, vx: float, n: int):
    """Run ``n`` ticks; list ``(tick, x, y, vx)`` at every bounce (``vy`` = -5.0 afterwards)."""
    coin = Coin(x << 16, y << 16, int(vx * ONE), 0, delay=0)
    state.entities.coins = [coin]
    seen = []
    for tick in range(1, n + 1):
        _run(state, 1)
        if coin.vy16 == -5 * ONE:
            seen.append((tick, coin.x16 / ONE, coin.y16 / ONE, coin.vx16 / ONE))
    return seen


def test_steep_bounce_turns_an_uphill_leftward_coin_downhill(tmp_path: Path) -> None:
    state = _slope_state(tmp_path, _descends_right(0xF0))
    bounces = _coin_bounces(state, 200, 200, -1.375, 70)
    assert bounces[0] == (15, 179.375, 227.0, 1.375)  # engine alone: -1.375
    assert [b[0] for b in bounces[:2]] == [15, 67]
    assert bounces[1][1:3] == (250.875, 298.5) and bounces[1][3] == 1.375


def test_steep_bounce_keeps_a_downhill_coin_going(tmp_path: Path) -> None:
    state = _slope_state(tmp_path, _descends_right(0xF0))
    bounces = _coin_bounces(state, 200, 200, 1.375, 80)
    assert bounces[0] == (26, 235.75, 283.0, 1.375)
    assert bounces[1][:3] == (78, 307.25, 355.5)


def test_steep_bounce_turns_an_uphill_rightward_coin_on_a_mirrored_ramp(
    tmp_path: Path,
) -> None:
    state = _slope_state(tmp_path, _rises_right(0xF8))
    bounces = _coin_bounces(state, 200, 300, 1.375, 30)
    assert bounces[0] == (24, 233.0, 374.0, -1.375)  # engine alone: +1.375


def test_steep_bounce_leaves_vx_zero_at_zero(tmp_path: Path) -> None:
    state = _slope_state(tmp_path, _descends_right(0xF0))
    bounces = _coin_bounces(state, 200, 200, 0.0, 70)
    assert [(b[0], b[1], b[2], b[3]) for b in bounces[:2]] == [
        (20, 200.0, 248.5, 0.0),
        (59, 200.0, 248.5, 0.0),
    ]


@pytest.mark.parametrize(
    ("descends_right", "start", "vx"),
    [
        (False, (200, 250), 1.375),
        (False, (200, 250), -1.375),
        (True, (120, 100), 1.375),
        (True, (120, 100), -1.375),
    ],
)
def test_shallow_bounce_never_turns_a_coin(
    tmp_path: Path, descends_right, start, vx
) -> None:
    state = _slope_state(tmp_path, _shallow(descends_right))
    bounces = _coin_bounces(state, *start, vx, 60)
    assert bounces and all(b[3] == vx for b in bounces)
