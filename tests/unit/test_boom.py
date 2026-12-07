"""FL47: the shattered pot's BOOM debris (docs/file-formats.md §2.29).  Synthetic only."""

from __future__ import annotations

import json
from pathlib import Path

from lomax_modern.engine import boom
from lomax_modern.engine.boom import (
    OFFSETS,
    BoomBurst,
    boom_report,
    draw_booms,
    spawn_boom,
    spawn_pieces,
    step_booms,
    update_pieces,
)
from lomax_modern.engine.hits import _hit_pot
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.lemming import POOL_SLOTS, pool_used
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.pot_hop import pots_report
from lomax_modern.engine.sound import SND_POTBREAK
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit.test_attack_hits import FLOOR_Y, IDLE, POTS, _e, _feet, _settled, _spin
from tests.unit.test_contact import _hero

ONE = 1 << 16
NEW_KEYS = ("boom_bursts", "boom_rng", "boom_tick", "boom_coined", "pot_hit_vx")


def _rand(r: int):
    return lambda: r


def _state(tmp_path: Path, x: int = 65):
    return _settled(tmp_path, [_e(POTS, x, FLOOR_Y, p1=-200)])


def _hit(state) -> None:
    _hero(state, state.entities.pots[0].x, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)


def _break(state):
    """Open the pot, wait out the delay, hit again."""
    _hit(state)
    for _ in range(45):
        state.tick(IDLE)
    _hit(state)
    assert state.entities.pots[0].state == 3
    return state


def test_seven_pieces_start_at_the_pot_plus_keyframe_offsets() -> None:
    pieces = spawn_pieces(521, 560, 0, _rand(0))
    assert len(pieces) == boom.PIECES == 7
    assert [(x >> 16, y >> 16) for x, y, _, _ in pieces] == [
        (521 + dx, 560 + dy) for dx, dy in OFFSETS
    ]


def test_known_answers_of_piece_2() -> None:
    pieces = spawn_pieces(521, 560, 0, _rand(0))
    assert pieces[2] == [522 * ONE, 533 * ONE, -2 * ONE, int(-3.90625 * ONE)]
    update_pieces(pieces)
    x, y, vx, vy = pieces[2]
    assert (vx / ONE, vy / ONE) == (-1.99609375, -3.71875)
    assert (x / ONE, y / ONE) == (520.00390625, 529.28125)
    _, _, vx, vy = spawn_pieces(521, 560, 0, _rand(31))[2]
    assert (vx / ONE, vy / ONE) == (1.875, -6.328125)


def test_draws_are_vx_then_vy_per_piece() -> None:
    draws = iter(range(14))
    pieces = spawn_pieces(0, 0, 0, lambda: next(draws))
    assert [p[2] for p in pieces] == [(i << 13) - 2 * ONE for i in range(0, 14, 2)]
    assert [p[3] for p in pieces] == [(-50 - i) * 5120 for i in range(1, 14, 2)]


def test_a_third_of_the_hitter_vx_truncated_toward_zero() -> None:
    assert spawn_pieces(0, 0, 0x28000, _rand(0))[0][2] == -2 * ONE + 0xD555
    assert spawn_pieces(0, 0, -0x28000, _rand(0))[0][2] == -2 * ONE - 0xD555


def test_gravity_and_vx_approach_per_tick() -> None:
    pieces = [[0, 0, 0x180, 0], [0, 0, -0x180, 0], [0, 0, 0, 0]]
    update_pieces(pieces)
    assert [(p[2], p[3]) for p in pieces] == [
        (0x80, 0x3000),
        (-0x80, 0x3000),
        (0, 0x3000),
    ]
    update_pieces(pieces)
    assert [(p[2], p[3]) for p in pieces] == [(0, 0x6000)] * 3


def test_removed_only_when_every_piece_is_off_screen(tmp_path: Path) -> None:
    state = _state(tmp_path)
    cam = state.camera
    off = [(cam.cam_x + 1000) * ONE, cam.cam_y * ONE, 0, 0]
    on = [(cam.cam_x + 10) * ONE, (cam.cam_y + 10) * ONE, 0, 0]
    state.boom_bursts = [BoomBurst([list(off), list(on)]), BoomBurst([list(off)])]
    step_booms(state)
    assert [len(b.pieces) for b in state.boom_bursts] == [2]


def test_second_hit_breaks_only_after_the_40_tick_delay(tmp_path: Path) -> None:
    state = _state(tmp_path)
    pot = state.entities.pots[0]
    _hit(state)  # tick 0
    for _ in range(30):
        state.tick(IDLE)
    _hit(state)
    assert pot.state == 2 and pot.timer > 0 and state.boom_bursts == []
    while pot.state != 3 and state.tick_count < 60:
        _hit(state)
    assert pot.state == 3 and state.boom_tick == 40  # the 40th update after the hit
    assert len(state.boom_bursts) == 1 and len(state.boom_bursts[0].pieces) == 7


def test_odd_x_makes_a_coin_entity_even_x_none(tmp_path: Path, monkeypatch) -> None:
    for x, n in ((65, 1), (64, 0)):
        (tmp_path / str(x)).mkdir()
        state = _state(tmp_path / str(x), x)
        heard: list[int] = []
        monkeypatch.setattr(
            state, "emit_sound", lambda i, *a, heard=heard: heard.append(i)
        )
        _break(state)
        for _ in range(3):
            _spin(state)
            state.tick(IDLE)
        assert heard.count(SND_POTBREAK) == 1
        assert len(state.entities.coins) == n and state.coins == 0
        assert state.boom_coined is bool(n)
        assert all(c.source == "pots" for c in state.entities.coins)


def test_helmet_shatter_uses_the_stale_vx_of_the_first_hit(tmp_path: Path) -> None:
    state = _state(tmp_path)
    pot = state.entities.pots[0]
    state.player.vx = -2.5
    _hit_pot(state, pot, "spin")
    assert pot.hit_vx == -0x28000
    pot.state, pot.timer, state.player.vx = 2, 0, 1.0
    _hit_pot(state, pot, "helmet")
    coin = state.entities.coins[0]
    assert (coin.vx16, coin.vy16) == (-(0x50000 // 3), -6 * ONE)
    third = -(0x28000 // 3)
    assert all(
        -2 * ONE + third <= p[2] <= 0x1E000 + third for p in state.boom_bursts[0].pieces
    )


def test_full_pool_makes_no_debris(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.boom_bursts = [BoomBurst() for _ in range(POOL_SLOTS)]
    assert pool_used(state) >= POOL_SLOTS
    rng = state.boom_rand.state
    assert not spawn_boom(state, state.entities.pots[0], 0)
    assert len(state.boom_bursts) == POOL_SLOTS and state.boom_rand.state == rng


def test_snapshot_round_trip_and_old_saves(tmp_path: Path) -> None:
    state = _break(_state(tmp_path))
    state.entities.pots[0].hit_vx = -1234
    snap = capture(state)
    assert snap.boom_bursts
    data = json.loads(json.dumps(snap.to_dict()))
    assert Snapshot.from_dict(data) == snap
    state.boom_bursts, state.boom_tick, state.boom_coined = [], -1, False
    restore(state, Snapshot.from_dict(data))
    assert capture(state) == snap
    for key in NEW_KEYS:
        del data[key]
    old = Snapshot.from_dict(data)
    assert (old.boom_bursts, old.boom_tick, old.boom_coined) == ((), -1, False)


def test_slice_lines(tmp_path: Path) -> None:
    state = _state(tmp_path)
    assert boom_report(state) == "pot: not broken\npot: no coin"
    state.boom_tick = 46
    assert (
        boom_report(state) == "pot: broken at tick 46, 7 pieces\npot: no coin (even x)"
    )
    state.boom_coined = True
    assert boom_report(state) == "pot: broken at tick 46, 7 pieces\npot: coin on odd x"
    assert f"rock: none\n{boom_report(state)}\n" in pots_report(state)


def test_draw_puts_each_keyframe_at_its_piece_without_offset_or_clip() -> None:
    calls = []
    fb = type("F", (), {"blit_sprite": lambda self, *a: calls.append(a)})()
    poses = tuple(
        (HudSprite(dx, dy, 1, 2, (i, i)),) for i, (dx, dy) in enumerate(OFFSETS)
    )
    level = type("L", (), {"boom_clip": SpriteClip(0, poses, 6)})()
    state = type(
        "S", (), {"boom_bursts": [BoomBurst(spawn_pieces(100, 100, 0, _rand(0)))]}
    )()
    draw_booms(fb, level, state, lambda slot: f"pal{slot}", 10, 20)
    assert calls == [
        ((i, i), 1, 2, "pal6", 90 + dx, 80 + dy) for i, (dx, dy) in enumerate(OFFSETS)
    ]
