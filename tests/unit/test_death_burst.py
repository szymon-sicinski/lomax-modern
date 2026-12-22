"""FL35: the hero's death burst (docs/file-formats.md §2.22).

Synthetic levels and scripted random sources only; no game bytes.  Counts and tick
offsets are asserted as literals so a change to 96 or to the 250 timing fails here.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from lomax_modern.engine import Input
from lomax_modern.engine import contact as contact_mod
from lomax_modern.engine.confetti import (
    CONFETTI_SEED,
    MsvcRand,
    clip_number,
    death_report,
    draw_burst,
    spawn_burst,
    update_burst,
)
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.render import COLOUR_PLAYER, render_tiles
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit.test_contact import FLOOR_Y, _enemy, _park, _state

X, Y = 100, 200  # a synthetic burst origin (the hero's feet point)


def _hit(tmp_path: Path):
    """Contact on tick 0 (T = 0); the enemy is parked away afterwards."""
    state = _state(tmp_path)
    e = _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input())
    assert state.death_timer == 300 and state.contacts
    _park(e, 300, FLOOR_Y)
    return state


def _hero_drawn(state) -> bool:
    return COLOUR_PLAYER in render_tiles(state.level, state).pixels


# --- the random source -------------------------------------------------------------


def test_msvc_rand_known_values() -> None:
    rand = MsvcRand(1)
    assert [rand(), rand(), rand()] == [41, 18467, 6334]
    assert CONFETTI_SEED == 1
    assert MsvcRand().state == 1


def test_spawn_draws_496_values() -> None:
    calls = []

    def rand() -> int:
        calls.append(1)
        return 0

    spawn_burst((X, Y), rand)
    assert len(calls) == 496


# --- spawn known answers (scripted rand) -------------------------------------------


def test_spawn_with_rand_zero() -> None:
    burst = spawn_burst((X, Y), lambda: 0)
    assert len(burst.particles) == 6 and all(len(b) == 16 for b in burst.particles)
    assert burst.particle_count == 96
    for block in burst.particles:
        for x, y, vx, vy in block:
            assert (x, y) == ((X - 12) << 16, (Y - 10) << 16)
            assert vx == 0 and vy == -0.75 * 65536  # 1.25 - 2.0, the slow-centre rule
    assert burst.frames == [0] * 16 and burst.plop_pos == 0 and burst.alive
    update_burst(burst, cam_x=X - 160, cam_y=Y - 120)
    x, y, vx, vy = burst.particles[0][0]
    assert vy == -0.6875 * 65536
    assert y == ((Y - 10) << 16) - int(0.6875 * 65536) and x == (X - 12) << 16


def test_spawn_with_rand_7fff() -> None:
    burst = spawn_burst((X, Y), lambda: 0x7FFF)
    for block in burst.particles:
        for x, y, vx, vy in block:
            assert (x, y) == ((X - 12 + 15) << 16, (Y - 10 - 15) << 16)
            assert vx == -3.875 * 65536  # bit 0 set -> negated
            assert vy == -6.625 * 65536  # 1.25 - 7.875; rule not applied (vx_raw 31)
    assert burst.frames == [7] * 16


def test_frame_counters_wrap() -> None:
    burst = spawn_burst((X, Y), lambda: 0x7FFF)
    values = []
    for _ in range(4):
        update_burst(burst, cam_x=X - 160, cam_y=Y - 120)
        values.append(burst.frames[0])
    assert values == [8, 9, 0, 1]


def test_clip_of_each_particle() -> None:
    assert clip_number(0, 0) == 6
    assert clip_number(0, 5) == 1
    assert clip_number(0, 6) == 8
    assert clip_number(5, 15) == 1 + (5 - 5 - 15) % 8


def test_plop_visible_18_ticks() -> None:
    burst = spawn_burst((X, Y), lambda: 0)
    assert not burst.plop_visible  # not drawn on the spawn tick
    visible = 0
    for _ in range(40):
        update_burst(burst, cam_x=X - 160, cam_y=Y - 120)
        visible += burst.plop_visible
    assert visible == 18
    assert burst.plop_pos is None


def test_end_rule_drops_the_set_when_no_particle_is_in_view() -> None:
    burst = spawn_burst((X, Y), lambda: 0)
    update_burst(burst, cam_x=X + 1000, cam_y=Y)
    assert not burst.alive and burst.particles == []


# --- the death sequence in the engine ----------------------------------------------


def test_contact_ohno_then_burst_at_t_plus_50(tmp_path: Path) -> None:
    state = _hit(tmp_path)  # T = 0
    p = state.player
    wraps, last_pose = 0, 0
    for n in range(1, 50):  # T+1 .. T+49
        state.tick(Input())
        assert state.player.hurt_clip == "OHNO" and not state.player.hidden
        assert state.death_burst is None and state.lives == 3
        pose = (p.hurt_phase >> 8) % 6
        if pose < last_pose:
            wraps += 1
            assert n in (21, 41)
        last_pose = pose
        if n in (1, 25, 49):
            assert _hero_drawn(state)
    assert wraps == 2  # OHNO wraps exactly twice before the burst
    state.tick(Input())  # T+50: timer 250
    assert state.death_timer == 250
    assert state.lives == 2 and p.hidden and p.hurt_clip == "" and p.hurt_phase == 0
    burst = state.death_burst
    assert burst is not None and burst.particle_count == 96
    assert [len(b) for b in burst.particles] == [16] * 6
    assert burst.origin == (int(p.x + p.width / 2), int(p.y + p.height))
    assert (state.burst_tick, state.hidden_tick) == (50, 50)
    assert death_report(state).splitlines() == [
        "death: burst at tick 50, 96 particles",
        "death: hero hidden at tick 50",
    ]
    for _ in range(50, 214):  # after T+50 .. T+213: never drawn, never OHNO
        assert not _hero_drawn(state)
        assert p.hurt_clip == "" and p.hurt_phase == 0
        state.tick(Input())
    assert state.player is not p and not state.player.hidden  # respawned at T+214
    assert state.death_burst is None
    assert _hero_drawn(state)


def test_no_death_report_without_a_burst(tmp_path: Path) -> None:
    assert death_report(_state(tmp_path)) == ""


def test_burst_first_update_on_the_next_tick(tmp_path: Path) -> None:
    state = _hit(tmp_path)
    for _ in range(50):
        state.tick(Input())
    assert state.death_burst.age == 0 and state.death_burst.plop_pos == 0
    state.tick(Input())
    assert state.death_burst.age == 1 and state.death_burst.plop_pos == 70


def test_burst_does_not_touch_the_gameplay_rng(tmp_path: Path, monkeypatch) -> None:
    def run():
        state = _hit(tmp_path)
        for _ in range(100):
            state.tick(Input())
        return state

    with_burst = run()
    monkeypatch.setattr(contact_mod, "start_burst", lambda state, origin: None)
    without = run()
    assert with_burst.death_burst is not None and without.death_burst is None
    assert [with_burst.rand() for _ in range(20)] == [without.rand() for _ in range(20)]
    neutral = {"death_burst": None, "confetti_rng": CONFETTI_SEED, "burst_tick": -1}
    assert replace(capture(with_burst), **neutral) == replace(capture(without), **neutral)


def test_burst_is_deterministic(tmp_path: Path) -> None:
    a, b = _hit(tmp_path), _hit(tmp_path)
    for _ in range(70):
        a.tick(Input())
        b.tick(Input())
    assert a.death_burst == b.death_burst and capture(a) == capture(b)


def test_snapshot_round_trip_mid_burst(tmp_path: Path) -> None:
    state = _hit(tmp_path)
    for _ in range(60):
        state.tick(Input())
    snap = capture(state)
    assert snap.hidden and snap.death_burst is not None and snap.burst_tick == 50
    again = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    assert again == snap
    fresh = _state(tmp_path)
    restore(fresh, again)
    assert fresh.player.hidden and fresh.death_burst == state.death_burst
    assert fresh.confetti_rand.state == state.confetti_rand.state
    for _ in range(10):
        state.tick(Input())
        fresh.tick(Input())
        assert fresh.death_burst == state.death_burst


def test_old_snapshots_load_without_burst_fields(tmp_path: Path) -> None:
    data = capture(_state(tmp_path)).to_dict()
    for key in ("death_burst", "confetti_rng", "hidden", "burst_tick", "hidden_tick"):
        del data[key]
    snap = Snapshot.from_dict(data)
    assert (snap.death_burst, snap.confetti_rng, snap.hidden) == (None, CONFETTI_SEED, False)
    assert (snap.burst_tick, snap.hidden_tick) == (-1, -1)


# --- draw ------------------------------------------------------------------------


class _RecordingFb:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int]] = []

    def blit_sprite(self, indices, width, height, palette, x, y) -> None:
        self.calls.append((indices[0], x, y))


def _clip(tag_id: int, poses: int = 5) -> SpriteClip:
    # Index 0 = the tag id, index 1 = the pose: a pose is recognisable from its first pixel.
    return SpriteClip(
        70, tuple((HudSprite(0, 0, 1, 1, (tag_id * 16 + i,)),) for i in range(poses))
    )


def test_draw_plop_and_each_particle(tmp_path: Path) -> None:
    state = _state(tmp_path)
    clips = {"PLOP": _clip(0)} | {f"CON{n}": _clip(n) for n in range(1, 9)}
    state.level = replace(state.level, burst_clips=clips)
    state.death_burst = spawn_burst((X, Y), lambda: 0x7FFF)  # counters 7 -> pose 3
    fb = _RecordingFb()
    draw_burst(fb, state, None, 0, 0)
    assert fb.calls == []  # not drawn before its first update
    state.death_burst.age = 1
    draw_burst(fb, state, None, 10, 20)
    assert len(fb.calls) == 1 + 96
    assert fb.calls[0] == (0 * 16 + 0, X - 10, Y - 20)  # PLOP pose 0 at the origin
    first = fb.calls[1]
    assert first == (6 * 16 + 3, X - 12 + 15 - 10, Y - 10 - 15 - 20)  # CON6, pose 7 >> 1
    assert fb.calls[1 + 16 * 5 + 15][0] == clip_number(5, 15) * 16 + 3
