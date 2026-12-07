"""FL55: the coin's sparkle trail (docs/file-formats.md §2.32, §2.32.a).

Synthetic data only; the expected numbers are the spec's known answers.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import lorock, run_slice
from lomax_modern.engine import moneybag as mb
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.lemming import pool_used
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.moneybag import Coin, step_moneybags
from lomax_modern.engine.render import draw_moneybags
from lomax_modern.engine.sparkle import SparkleTrail
from lomax_modern.engine.state import Snapshot, capture, restore
from lomax_modern.renderer import Framebuffer, Palette565
from tests.unit.test_moneybag import _coin_path, _hero, _run, _state, _world

SPAWN = (92 << 16, 190 << 16)
FILL = 0x1234
TRAIL_KEYS = ("coin_trails", "fading_trails", "trail_spawns", "trail_first_tick")


def _ages(trail: SparkleTrail) -> list[int]:
    return [p[2] for p in trail.parts]


def test_start_ages() -> None:
    assert _ages(SparkleTrail()) == [-1, -7, -13, -19]


def test_spawn_schedule_visibility_frames_and_position() -> None:
    trail = SparkleTrail()
    spawns: list[list[int]] = [[], [], [], []]
    for u in range(1, 56):
        assert trail.step(100, 200, True)
        for i, (x16, y16, age) in enumerate(trail.parts):
            if age == 0:
                spawns[i].append(u)
            if age >= 0:
                assert (x16, y16) == SPAWN
        visible = sum(a >= 0 for a in _ages(trail))
        assert visible == min(4, 1 + (u - 1) // 6)
        if u <= 24:
            assert trail.parts[0][2] >> 2 == (u - 1) // 4
    assert spawns == [[1, 25, 49], [7, 31, 55], [13, 37], [19, 43]]


@pytest.mark.parametrize(("pickup", "released"), [(19, 44), (1, 26)])
def test_release_after_pickup(pickup: int, released: int) -> None:
    trail = SparkleTrail()
    for _ in range(pickup):
        trail.step(100, 200, True)
    u = pickup + 1
    while trail.step(100, 200, False):
        u += 1
        assert u < 100
    assert u == released


def test_particles_are_world_fixed() -> None:
    trail = SparkleTrail()
    for u in range(1, 20):
        trail.step(100 + u, 200 - u, True)
    assert [(p[0] >> 16, p[1] >> 16) for p in trail.parts] == [
        (100 + u - 8, 200 - u - 10) for u in (1, 7, 13, 19)
    ]


@pytest.mark.parametrize(("delay", "picked", "released"), [(18, 19, 44), (0, 1, 26)])
def test_real_pickup_fades_through_step_moneybags(
    tmp_path: Path, delay: int, picked: int, released: int
) -> None:
    ref = tmp_path / "ref"
    ref.mkdir()
    path = _coin_path(ref, (200, 60), picked)
    state = _state(tmp_path)
    state.entities.moneybags = []
    state.death_timer = 0
    state.entities.coins = [Coin(200 << 16, 60 << 16, 0, 0, delay=delay)]
    for u in range(1, picked + 1):
        assert state.entities.coins and not state.entities.fading_trails
        _hero(state, *path[u - 1][:2])
        _run(state, 1)
    assert state.coins == 1 and not state.entities.coins
    assert pool_used(state) == 0  # a fading trail takes no slot
    (trail,) = state.entities.fading_trails
    spawned = state.trail_spawns
    frozen = [p[:2] for p in trail.parts]
    for u in range(picked + 1, released):
        _run(state, 1)
        assert state.entities.fading_trails == [trail], u
        assert [p[:2] for p in trail.parts] == frozen
    _run(state, 1)
    assert state.entities.fading_trails == []
    assert state.trail_spawns == spawned  # no respawn once picked up


def test_trail_steps_before_physics_from_creation(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.entities.moneybags = []
    coin = Coin(200 << 16, 60 << 16, 3 << 16, -(5 << 16))
    state.entities.coins = [coin]
    _run(state, 1)
    assert coin.trail.parts[0] == [192 << 16, 50 << 16, 0]
    assert (coin.x, coin.y) != (200, 60)
    assert state.trail_spawns == 1 and state.trail_first_tick == 0


def test_despawn_window_drops_the_trail(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.entities.moneybags = []
    state.entities.coins = [Coin(5000 << 16, 60 << 16, 0, 0)]
    _run(state, 3)
    assert not state.entities.coins and not state.entities.fading_trails


def test_rebuild_clears_fading_trails(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.entities.fading_trails = [SparkleTrail()]
    state.rebuild_level()
    assert state.entities.fading_trails == []
    assert state.rebuilds[-1][2] == 0  # not counted as "cleared"


def test_trails_do_not_change_the_game(tmp_path: Path, monkeypatch) -> None:
    def play(sub: str):
        (tmp_path / sub).mkdir()
        state = _state(tmp_path / sub, [(88, 100)])
        state.death_timer = 0
        bag = state.entities.moneybags[0]
        mb.hit_bag(state, bag, 1.0)
        out = []
        for _ in range(250):
            coins = state.entities.coins
            if coins:
                _hero(state, coins[0].x, coins[0].y)
            _run(state, 1)
            out.append(
                (
                    capture(state).coins_live,
                    state.coins,
                    pool_used(state),
                    bag.rng,
                    dict(vars(state.lemming_fx.rng)),
                )
            )
        return out, state

    with_trails, state = play("a")
    assert state.trail_spawns > 0 and state.coins > 0
    monkeypatch.setattr(SparkleTrail, "step", lambda self, x, y, enabled: False)
    without, _ = play("b")
    assert with_trails == without


def _fading_and_live(tmp_path: Path):
    state = _state(tmp_path)
    state.entities.moneybags = []
    state.death_timer = 0
    state.entities.coins = [
        Coin(200 << 16, 60 << 16, 0, 0, delay=10),
        Coin(60 << 16, 60 << 16, 1 << 16, 0),
    ]
    ref = tmp_path / "ref"
    ref.mkdir()
    for x, y, _ in _coin_path(ref, (200, 60), 11):
        _hero(state, x, y)
        _run(state, 1)
    assert len(state.entities.coins) == 1 and len(state.entities.fading_trails) == 1
    state.death_timer = 1
    return state


def test_snapshot_round_trip_mid_trail(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    state = _fading_and_live(tmp_path / "a")
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    assert snap == capture(state)
    other = _state(tmp_path / "b")
    restore(other, snap)
    other.death_timer = 1
    for _ in range(60):
        _run(state, 1)
        _run(other, 1)
        assert other.entities.coins == state.entities.coins
        assert other.entities.fading_trails == state.entities.fading_trails
        assert other.trail_spawns == state.trail_spawns
    assert other.trail_first_tick == state.trail_first_tick == 0


def test_old_save_without_trail_fields_loads_fresh(tmp_path: Path) -> None:
    state = _fading_and_live(tmp_path)
    data = capture(state).to_dict()
    for key in TRAIL_KEYS:
        del data[key]
    restore(state, Snapshot.from_dict(json.loads(json.dumps(data))))
    (coin,) = state.entities.coins
    assert coin.trail == SparkleTrail()
    assert state.entities.fading_trails == []
    assert state.trail_spawns == 0 and state.trail_first_tick == -1


# --- drawing -------------------------------------------------------------------------------

PALETTE = Palette565(0, tuple(range(256)))


def _clip(slot: int | None = None) -> SpriteClip:
    """6 one-pixel poses; pose k shows index 10 + k at offset (-2, -3)."""
    poses = tuple((HudSprite(-2, -3, 1, 1, (10 + k,)),) for k in range(6))
    return SpriteClip(64, poses, slot)


def _draw(trail, *, coin_at=None, clip=None, cam=(0, 0)) -> Framebuffer:
    level = SimpleNamespace(moneybag_clip=None, coin_clip=None, tail_clip=clip)
    coins = []
    if coin_at is not None:
        coins = [Coin(coin_at[0] << 16, coin_at[1] << 16, 0, 0, trail=trail)]
    ents = SimpleNamespace(
        moneybags=[], coins=coins, fading_trails=[] if coins else [trail]
    )
    fb = Framebuffer(320, 240, fill=FILL)
    state = SimpleNamespace(entities=ents, tick_count=0)
    draw_moneybags(fb, level, state, lambda slot: PALETTE, *cam)
    return fb


def test_draw_frame_progression_and_hidden_particles() -> None:
    trail = SparkleTrail()
    for u in range(1, 25):
        trail.step(100, 200, True)
        if u > 6:
            continue
        fb = _draw(trail, clip=_clip())
        assert fb.pixel(90, 187) == PALETTE.word(10 + (u - 1) // 4)
        assert sum(p != FILL for p in fb.pixels) == 1  # age < 0 is skipped
    assert _draw(trail, clip=_clip()).pixel(90, 187) != FILL
    for age in range(24):
        trail.parts = [[50 << 16, 50 << 16, age]]
        assert _draw(trail, clip=_clip()).pixel(48, 47) == PALETTE.word(10 + age // 4)


def test_draw_coin_then_particles_cull_and_missing_clip() -> None:
    trail = SparkleTrail()
    # the marker (no coin clip) covers (98..101, 92..95): the particle lands on top of it
    trail.parts = [[101 << 16, 96 << 16, 0]]
    fb = _draw(trail, coin_at=(100, 100), clip=_clip())
    assert fb.pixel(99, 93) == PALETTE.word(10)
    assert PALETTE.word(10) not in _draw(trail, coin_at=(100, 100)).pixels
    trail.parts = [[100 << 16, 100 << 16, 0]]
    for x, drawn in ((-200, True), (-201, False), (520, True), (521, False)):
        trail.x, trail.y = x, 100
        assert (PALETTE.word(10) in _draw(trail, clip=_clip()).pixels) is drawn
    for y, drawn in ((-200, True), (-201, False), (440, True), (441, False)):
        trail.x, trail.y = 100, y
        assert (PALETTE.word(10) in _draw(trail, clip=_clip()).pixels) is drawn


def test_lorock_star_draw_uses_the_shared_helper() -> None:
    lor = SimpleNamespace(
        gnmy_index=0,
        puff_age=-1,
        spawned=True,
        clip="HAT",
        state=lorock.HAT,
        parts=[[50 << 16, 60 << 16, 9], [90 << 16, 60 << 16, -1]],
    )
    level = SimpleNamespace(lorock_clips={0: {"STAR": _clip()}}, puff_clip=None)
    state = SimpleNamespace(entities=SimpleNamespace(lorocks=[lor]))
    fb = Framebuffer(320, 240, fill=FILL)
    lorock.draw_lorocks(fb, level, state, PALETTE, 10, 20)
    assert fb.pixel(38, 37) == PALETTE.word(12)
    assert sum(p != FILL for p in fb.pixels) == 1


# --- report --------------------------------------------------------------------------------


def test_report_lines(tmp_path: Path) -> None:
    path = _world(tmp_path, [(88, 100)])
    report, _ = run_slice(tmp_path, world_path=path, max_ticks=5)
    text = report.format()
    assert "coin trail: 4 particles per coin, 0 spawned" in text
    assert "first coin burst" not in text
    state = _state(tmp_path)
    state.entities.coins = [Coin(200 << 16, 60 << 16, 0, 0)]
    state.tick_count = 7
    step_moneybags(state)
    assert mb.coin_trail_report(state).splitlines() == [
        "coin trail: 4 particles per coin, 1 spawned",
        "coin trail: first coin burst sparkles from tick 7",
    ]
