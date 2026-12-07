"""FL40: the ``ROCK`` burst, the ground clip, the landing release (docs/file-formats.md §2.25).

Synthetic fixtures only: known answers are the §2.25.h.6 numbers.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from lomax_modern.engine import rock
from lomax_modern.engine.confetti import MsvcRand
from lomax_modern.engine.entities import Pot
from lomax_modern.engine.hits import step_pots
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.moneybag import COIN_VELOCITIES16
from lomax_modern.engine.pot_hop import ONE, pot_offset, step_hop
from lomax_modern.engine.sound import SND_ZOMBIE1, SOUND_TABLE
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit.test_attack_hits import (
    GENERATED,
    IDLE,
    _feet,
    _settled,
)
from tests.unit.test_contact import _hero

# --- helpers ----------------------------------------------------------------------------------


class _FB:
    """Records ``(x, y, width, height)`` of every blit."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int, int]] = []

    def blit_sprite(self, indices, width, height, palette, x, y) -> None:
        assert len(indices) == width * height
        self.calls.append((x, y, width, height))


def _layer(w: int, h: int, dx: int = 0, dy: int = 0) -> HudSprite:
    return HudSprite(dx, dy, w, h, (1,) * (w * h))


def _scripted(values):
    it = iter(values)
    return lambda: next(it)


def _fake_state(pots=(), **kw):
    ents = SimpleNamespace(pots=list(pots), coins=[], pot_items=[])
    sounds: list[int] = []
    state = SimpleNamespace(
        entities=ents,
        freed=[],
        critters=None,
        rock_bursts=[],
        rock_rand=MsvcRand(rock.ROCK_SEED),
        rock_tick=-1,
        boom_bursts=[],
        tick_count=7,
        player=SimpleNamespace(vx=1.0),
        camera=SimpleNamespace(cam_x=0, cam_y=0),
        sounds=sounds,
        emit_sound=lambda sid, *a, **k: sounds.append(sid),
    )
    for k, v in kw.items():
        setattr(state, k, v)
    return state


# --- ground clip and the rise -----------------------------------------------------------------


def test_rise_rows_visible_and_motion() -> None:
    pot = Pot(index=0, gnmy_index=0, x=50, y=560, p1=0, rising=True)
    assert pot_offset(pot) == 40  # before the first update the pot is 40 px low
    pose = (_layer(28, 49, -11, -48),)  # the 28x49 pose, offset (-11, -48)
    rows = []
    for n in range(1, 11):
        step_hop(pot)
        assert pot.hop_vy == -4 * ONE  # no gravity during the rise
        fb = _FB()
        rock.blit_layers_clipped(fb, pose, None, 50, 560 + pot_offset(pot), 560)
        rows.append(fb.calls[0][3])
        assert fb.calls[0][1] + fb.calls[0][3] - 1 <= 560  # bottom row <= placement y
    assert rows == [13, 17, 21, 25, 29, 33, 37, 41, 45, 49]
    assert pot_offset(pot) == 0  # y = 560 on tick 10
    step_hop(pot)  # tick 11: gravity first
    assert pot.hop_vy == -4 * ONE + 0x4000


def test_hop_pose_table_of_a_rising_pot() -> None:
    pot = Pot(index=0, gnmy_index=0, x=50, y=560, p1=0, rising=True)
    expect = {}
    for lo, hi, pose in (
        (1, 13, 2),
        (14, 25, 3),
        (26, 33, 5),
        (34, 41, 6),
        (42, 45, 7),
        (46, 49, 8),
        (50, 53, 9),
    ):
        expect.update({t: pose for t in range(lo, hi + 1)})
    got = {}
    min_dy, apex_tick = 0, None
    for t in range(1, 54):
        step_hop(pot)
        got[t] = pot.hop_pose
        min_dy = min(min_dy, pot.hop_dy)
        if apex_tick is None and pot.hop_vy >= 0:
            apex_tick = t  # vy reaches 0 on tick 26: 30 px above the line
    assert got == expect
    assert min_dy >> 16 == -30 and apex_tick == 26
    assert pot.bounces == 1 and pot.last_bounce == 41


def test_blit_layers_clipped_drops_a_layer_below_the_line() -> None:
    fb = _FB()
    rock.blit_layers_clipped(fb, (_layer(4, 4), _layer(2, 2, 0, 10)), None, 0, 0, 5)
    assert fb.calls == [(0, 0, 4, 4)]  # the second layer starts below the line


# --- release on landing -----------------------------------------------------------------------


def _release_k(v0: int, dy: int) -> tuple[int, Pot, SimpleNamespace]:
    pot = Pot(index=0, gnmy_index=0, x=50, y=100, p1=0, state=1, timer=40)
    pot.hop_started, pot.hop_vy, pot.hop_dy = True, v0, dy
    state = _fake_state([pot])
    for k in range(1, 60):
        state.tick_count = k
        step_pots(state)
        if pot.state == 2:
            return k, pot, state
    raise AssertionError("never released")


def test_release_ticks_known_answers() -> None:
    assert _release_k(-5 * ONE, 0)[0] == 26
    assert _release_k(-4 * ONE, 0)[0] == 21
    assert _release_k(-4 * ONE, 40 * ONE)[0] == 11
    assert _release_k(0, -30 * ONE)[0] == 13
    k, pot, state = _release_k(-4 * ONE, 40 * ONE)
    assert pot.hop_dy == 0 and pot.hop_vy == 0  # snapped to the line
    assert (
        pot.release_tick == k and len(state.entities.pot_items) == 1
    )  # a HELM exists then
    assert (
        state.entities.pot_items[0].delay == 40
    )  # and cannot be picked up for 40 ticks


def test_release_does_not_wait_for_the_shatter_delay() -> None:
    k, pot, _ = _release_k(-4 * ONE, 0)
    assert k < 40 and pot.timer == 40 - k  # the shatter delay still runs


def test_coin_pot_throws_table_entries_n_minus_1_down_to_0() -> None:
    for p1, n in ((-5, 5), (-8, 8)):
        pot = Pot(index=0, gnmy_index=0, x=50, y=100, p1=p1, state=1, timer=40)
        pot.hop_started, pot.hop_vy = True, -4 * ONE
        state = _fake_state([pot])
        for _ in range(60):
            step_pots(state)
        coins = state.entities.coins
        assert [(c.vx16, c.vy16) for c in coins] == [
            COIN_VELOCITIES16[i] for i in range(n - 1, -1, -1)
        ]
        assert all(c.y == 84 and c.delay == 40 and c.source == "pots" for c in coins)


def test_up_pot_makes_an_up_item() -> None:
    pot = Pot(index=0, gnmy_index=0, x=50, y=100, p1=1, state=1, timer=40)
    pot.hop_started, pot.hop_vy = True, -4 * ONE
    state = _fake_state([pot])
    for _ in range(60):
        step_pots(state)
    (item,) = state.entities.pot_items
    assert item.kind == 1 and item.vy16 == -0x8000 and item.y == 84


# --- the burst: arithmetic ---------------------------------------------------------------------


def _particle(r: tuple[int, int, int, int], px=521, py=560):
    vals = list(r) + [0] * (4 * (rock.PARTICLES - 1))
    return rock.spawn_particles(px, py, _scripted(vals))[0]


def test_particle_zero_known_answers() -> None:
    p = _particle((0, 0, 0, 0))
    assert [p[0] >> 16, p[1] >> 16, p[2], p[3]] == [509, 560, -0x20000, -50 * 5120]
    ys, apex = {}, None
    for t in range(1, 62):
        rock.update_particles([p])
        ys[t] = (p[0] >> 16, p[1] >> 16)
        if apex is None and p[3] >= 0:
            apex = t  # vy changes sign on tick 21 (-0.15625 on tick 20, +0.03125 on 21)
    assert ys[1] == (507, 556) and ys[10] == (489, 531) and apex == 21
    assert min(y for _, y in ys.values()) == 521
    # first tick at or below the start line again: 41 (y 561.28)
    assert next(t for t in ys if t > apex and ys[t][1] >= 560) == 41
    assert ys[60] == (403, 668)


def test_particle_high_draws_known_answers() -> None:
    p = _particle((15, 15, 15, 31))
    assert (p[0] >> 16, p[1] >> 16) == (524, 575)
    assert p[2] == 0x1C000 and p[3] / ONE == -6.328125
    first_drawn = apex = None
    top = p[1] >> 16
    for t in range(1, 80):
        rock.update_particles([p])
        y = p[1] >> 16
        if first_drawn is None and y <= 560:
            first_drawn = t  # clipped away while its top-left row is below the line
        top = min(top, y)
        if apex is None and p[3] >= 0:
            apex = t
    assert first_drawn == 3 and apex == 34 and 575 - top == 104


def test_init_ranges_over_many_seeds() -> None:
    xs, ys, vxs, vys = set(), set(), set(), set()
    for seed in range(10_000):
        for x, y, vx, vy in rock.spawn_particles(521, 560, MsvcRand(seed)):
            xs.add(x >> 16), ys.add(y >> 16), vxs.add(vx), vys.add(vy)
    assert min(xs) == 509 and max(xs) == 524
    assert min(ys) == 560 and max(ys) == 575
    assert min(vxs) / ONE == -2.0 and max(vxs) / ONE == 1.75
    assert min(vys) / ONE == -6.328125 and max(vys) / ONE == -3.90625


def test_gravity_is_pinned(monkeypatch) -> None:
    """Mutation guard: gravity 0x3000 -> 0x4000 must change the pinned apex of particle zero."""

    def apex_tick() -> int:
        p = _particle((0, 0, 0, 0))
        for t in range(1, 60):
            rock.update_particles([p])
            if p[3] >= 0:
                return t
        raise AssertionError

    assert rock.GRAVITY == 0x3000 and apex_tick() == 21
    monkeypatch.setattr(rock, "GRAVITY", 0x4000)
    assert apex_tick() != 21


# --- the burst: entity -------------------------------------------------------------------------


def test_spawn_sound_once_and_ends_after_the_last_particle_left() -> None:
    state = _fake_state()
    pot = Pot(index=0, gnmy_index=0, x=521, y=560, p1=0, rising=True)
    assert rock.spawn_rock(state, pot)
    assert state.sounds == [SND_ZOMBIE1] and SOUND_TABLE[SND_ZOMBIE1].stem == "ZOMBIE1"
    assert state.rock_tick == 7 and len(state.rock_bursts[0].particles) == 16
    state.camera.cam_x, state.camera.cam_y = 400, 400
    ticks = 0
    while state.rock_bursts:
        rock.step_rocks(state)
        ticks += 1
        assert ticks < 400
        burst = state.rock_bursts[0] if state.rock_bursts else None
        if burst:  # while alive, some chunk is inside the window
            assert any(
                rock.in_window(p[0] >> 16, p[1] >> 16, 400, 400)
                for p in burst.particles
            )
    assert 40 < ticks < 200 and state.sounds == [SND_ZOMBIE1]


def test_full_pool_makes_no_burst_and_no_sound() -> None:
    state = _fake_state(freed=[object()] * 61)
    pot = Pot(index=0, gnmy_index=0, x=521, y=560, p1=0, rising=True)
    assert not rock.spawn_rock(state, pot)
    assert state.sounds == [] and state.rock_bursts == [] and state.rock_tick == -1


def test_chunk_sprites_are_pose_i_mod_4_clipped_while_rising() -> None:
    sizes = [(20, 15), (16, 14), (12, 9), (8, 8)]
    clip = SpriteClip(0, tuple((_layer(w, h, -8, -14),) for w, h in sizes), 6)
    level = SimpleNamespace(rock_clip=clip)
    burst = rock.RockBurst(line=100)
    for i in range(16):
        # top-left at y 80, rising: all rows are above the line (100): drawn whole
        burst.particles.append([i << 16, 80 << 16, 0, -ONE])
    state = SimpleNamespace(rock_bursts=[burst])
    fb = _FB()
    rock.draw_rocks(fb, level, state, None, 0, 0)
    assert [(c[2], c[3]) for c in fb.calls] == [sizes[i % 4] for i in range(16)]
    assert fb.calls[0][:2] == (
        0,
        80,
    )  # top-left = position, the keyframe offset is not used
    # a rising chunk whose top-left is 3 rows above the line shows 4 rows; a falling one is whole
    burst.particles = [[0, 97 << 16, 0, -ONE], [0, 97 << 16, 0, ONE]]
    fb = _FB()
    rock.draw_rocks(fb, level, state, None, 0, 0)
    assert [c[3] for c in fb.calls] == [
        4,
        14,
    ]  # i = 1: 16x14, rising 4 rows, falling whole
    burst.particles = [
        [0, 101 << 16, 0, -ONE]
    ]  # below the line while rising: not drawn
    fb = _FB()
    rock.draw_rocks(fb, level, state, None, 0, 0)
    assert fb.calls == []


# --- integration: the generator fires a flag-0x2000 pot -----------------------------------------


def _fire(tmp_path: Path):
    state = _settled(tmp_path, GENERATED)
    _hero(state, 300, _feet(state)[1], ground=True)
    state.tick(IDLE)  # the generator fires
    return state


def test_generator_fire_creates_one_burst_and_one_sound(tmp_path: Path) -> None:
    state = _fire(tmp_path)
    assert state.entities.pots[0].exists and state.rock_tick == 0
    assert len(state.rock_bursts) == 1 and len(state.rock_bursts[0].particles) == 16
    assert state.rock_bursts[0].line == 176
    assert [e.id for e in state.sounds].count(SND_ZOMBIE1) == 1
    for _ in range(5):
        state.tick(IDLE)
    assert [e.id for e in state.sounds].count(SND_ZOMBIE1) == 1
    assert state.rock_bursts[0].age == 5


def test_slice_lines_and_snapshot_round_trip(tmp_path: Path) -> None:
    from lomax_modern.engine.pot_hop import pots_report

    state = _fire(tmp_path)
    for _ in range(3):
        state.tick(IDLE)
    text = pots_report(state)
    assert "pot: grows at tick 1" in text and "rock: 16 particles at tick 0" in text
    assert "pot: not released" in text
    pot = state.entities.pots[0]
    pot.state, pot.timer, pot.p1 = 1, 40, 0  # hit it: HELM
    pot.hop_pose = 0
    for _ in range(40):
        state.tick(IDLE)
        if pot.state == 2:
            break
    assert (
        pot.state == 2
        and f"pot: released at tick {pot.release_tick}" in pots_report(state)
    )
    assert len(state.entities.pot_items) == 1

    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    assert snap.rock_bursts and snap.pot_items and snap.rock_tick == 0
    fresh = (
        _settled(tmp_path / "b", GENERATED)
        if (tmp_path / "b").mkdir() is None
        else None
    )
    restore(fresh, snap)
    assert capture(fresh) == snap
    for _ in range(10):
        state.tick(IDLE)
        fresh.tick(IDLE)
    a, b = (
        capture(fresh),
        capture(state),
    )  # (the hero's idle counter is not part of this card)
    for field in (
        "pot_hops",
        "pots",
        "pot_items",
        "rock_bursts",
        "rock_rng",
        "coins_live",
        "lids",
    ):
        assert getattr(a, field) == getattr(b, field), field
