"""S0-11: the ``Vissekop`` swimming platform (docs/file-formats.md §2.41.i).

Known answers are the "Timings" paragraph of §2.41.i (emulated from the real update).  The hero
is a fake that stands on the claimed surface the way ``step_player`` leaves him.  No game bytes.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import vissekop as vk
from lomax_modern.engine.platforms import ObjectSupport
from lomax_modern.engine.sound import SND_BOUNCE2
from lomax_modern.engine.vissekop import Child, new_vissekops, step_vissekops
from tests.fixtures.vissekop import PLACE_X, SURFACE, Sim, make

X0, Y0 = PLACE_X, SURFACE + 26  # 2878, 695


def on_at(*ticks: int):
    return lambda t: t in ticks


def run_stepped(flags: int = 0, ticks: int = 260, on=None):
    sim = Sim(make(flags=flags))
    return sim, sim.run(ticks, on if on is not None else on_at(5))


# --- init and the idle bob ---------------------------------------------------------------------


def test_init_fields() -> None:
    v = make(flags=0x0)
    assert (v.x, v.y, v.home) == (
        X0,
        Y0,
        Y0,
    )  # y := surface + 26; the placement's y ignored
    assert (v.vx16, v.vy16, v.target) == (0, 0x4000, 0)
    assert (v.latch, v.animating, v.triggered) == (False, False, False)
    assert (v.spawn_cnt, v.spawn_int, v.ticks) == (0, 1, 0)
    assert v.mirrored is False and make(flags=1).mirrored is True
    assert make(surface=500).y == 526
    assert v.box == (-19, -27, 16, -3)


def test_idle_bob_known_answers() -> None:
    sim = Sim(make())
    ys = {t: y for t, (_x, y) in sim.run(130).items()}
    assert [ys[t] for t in (1, 2, 3, 4)] == [695, 695, 695, 696]
    assert ys[20] == 700 and ys[19] == 699 and ys[21] == 699
    assert ys[40] == 695 and ys[41] == 694  # back down to 694 at tick 41
    assert min(ys.values()) == 694 and max(ys.values()) == 700
    assert all(x == X0 for x, _ in sim.run(1).values())
    # the vertical speed flips at ticks 20, 41, 62, 83 (every 21 ticks)
    flips = []
    sim = Sim(make())
    last = sim.v.vy16
    for _ in range(90):
        sim.tick(False)
        if sim.v.vy16 != last:
            flips.append(sim.t)
            last = sim.v.vy16
    assert flips == [20, 41, 62, 83]
    assert not sim.sounds and not sim.v.triggered


def test_no_claim_never_triggers() -> None:
    """The trigger needs a successful claim: a fish nobody stands on stays idle forever."""
    sim = Sim(make())
    sim.run(300)
    v = sim.v
    assert (v.triggered, v.animating, v.vx16, v.x) == (False, False, 0, X0)
    assert v.children == [] or all(c.kind == 1 for c in sim.v.children)
    assert sim.births[0] == [] and sim.sounds == []


# --- the trigger, the swim, the dive -----------------------------------------------------------


def test_trigger_at_tick_5() -> None:
    sim = Sim(make())
    sim.run(4, on_at(5))
    assert (sim.v.y, sim.v.vx16, sim.v.vy16) == (696, 0, 0x4000)
    sim.tick(True)  # tick 5
    v = sim.v
    assert v.vx16 == 0x20000 and v.vy16 == 0x8000  # +2.0, +0.5
    assert v.target == 696 + 12 == 708
    assert (v.latch, v.animating, v.triggered) == (True, True, True)
    assert sim.sounds == [(5, SND_BOUNCE2, (X0, 696))] and SND_BOUNCE2 == 0x01


def test_sink_reaches_709_at_tick_31_then_rises() -> None:
    _, r = run_stepped(ticks=60)
    assert r[30][1] == 708 and r[31][1] == 709
    sim = Sim(make())
    sim.run(31, on_at(5))
    assert (sim.v.vy16, sim.v.target) == (-0x8000, 0)  # rises at 0.5, target cleared


def test_animation_runs_ticks_5_to_24_and_ends_at_25() -> None:
    sim = Sim(make())
    anim = {}
    for t in range(1, 40):
        sim.tick(t == 5)
        anim[t] = (sim.v.animating, sim.v.pos >> 8)
    assert [t for t in anim if anim[t][0]] == list(range(5, 25))  # animating 5 - 24
    assert anim[25] == (False, 0) and anim[24][0] is True
    assert anim[9][1] == 1 and anim[24][1] == 4  # the pose follows 64 / 256 per tick


def test_bub_wake_ticks_and_gaps() -> None:
    sim, _ = run_stepped()
    want = [6, 8, 11, 15, 20, 26, 33, 41, 50, 60, 71, 83, 96]
    assert sim.births[0] == want
    assert [b - a for a, b in itertools.pairwise(want)] == list(range(2, 14))


def test_swim_displacement_and_vx_reaches_zero_at_108() -> None:
    sim = Sim(make())
    vx = {}
    xs = {}
    for t in range(1, 130):
        sim.tick(t == 5)
        vx[t], xs[t] = sim.v.vx16, sim.v.x
    assert vx[107] == 0x20000 - 102 * 0x500 and vx[107] > 0
    assert vx[108] == 0  # trigger + 103
    assert xs[129] - X0 == 101 == xs[107] - X0


def test_mirrored_swims_left_102() -> None:
    sim, r = run_stepped(flags=1)
    assert r[260][0] - X0 == -102
    assert sim.v.mirrored


def test_dive_after_the_swim() -> None:
    sim, r = run_stepped()
    assert r[108][1] == 696  # y when the swim ends
    assert r[158][1] == 715 and r[208][1] == 733  # +50 ticks, +100 ticks at 0.375
    assert sim.v.vy16 == 0x6000 and sim.v.target == 696 + 1000


def test_wall_probe_ends_the_swim_at_tick_20(monkeypatch: pytest.MonkeyPatch) -> None:
    sim = Sim(make())
    monkeypatch.setattr(vk, "wall_probe", lambda state, v: sim.t >= 20)
    r = sim.run(60, on_at(5))
    assert r[19] == (X0 + 25, 703)  # (2903, 703)
    assert r[20] == (X0 + 25, 703) and r[21] == (X0 + 25, 704)  # then the dive
    assert (sim.v.vx16, sim.v.vy16) == (0, 0x6000)
    assert r[60][0] == X0 + 25


def test_wall_probe_uses_the_engine_port() -> None:
    walls = []

    def collision_at(cx: int, cy: int) -> int:
        walls.append((cx, cy))
        return 0

    state = SimpleNamespace(level=SimpleNamespace(collision_at=collision_at))
    assert vk.wall_probe(state, make()) is False
    assert (X0 + 8) >> 4 in {c for c, _ in walls} and (X0 - 8) >> 4 in {
        c for c, _ in walls
    }


# --- one-shot ----------------------------------------------------------------------------------


def test_one_tick_touch_runs_the_swim_to_its_end() -> None:
    _, r = run_stepped(on=on_at(5))
    assert r[260][0] == X0 + 101


def test_second_touch_does_nothing() -> None:
    sim = Sim(make())
    sim.run(199, on_at(5))
    before = (sim.v.x, sim.v.vx16, sim.v.vy16, sim.v.target, sim.v.animating)
    sim.tick(True)  # tick 200: a fresh touch on the diving fish
    v = sim.v
    assert v.triggered is True and v.vx16 == 0 and not v.animating
    assert len(sim.sounds) == 1  # only the first trigger's sound
    assert (v.x, v.target) == (before[0], before[3])


def test_rebirth_rearms_the_one_shot() -> None:
    sim = Sim(make())
    sim.run(150, on_at(5))
    assert sim.v.triggered
    vk.init_vissekop(sim.v, SURFACE)  # the spawn pass
    assert (sim.v.triggered, sim.v.x, sim.v.y, sim.v.vy16) == (False, X0, Y0, 0x4000)
    sim.support.rider = None
    sim.tick(True)
    assert sim.v.triggered and sim.v.vx16 == 0x20000


# --- the carry ---------------------------------------------------------------------------------


def test_a_rider_is_carried_by_the_swim_and_the_sink() -> None:
    sim = Sim(make())
    rel = None
    for t in range(1, 100):
        sim.tick(t >= 5)
        pl = sim.state.player
        if t >= 6:
            assert sim.support.rider is sim.v
            top = sim.v.y + sim.v.box[1]
            assert pl.y + pl.height == top  # feet on the surface (y - 27)
            hero_x = int(pl.x + pl.width / 2)
            rel = hero_x - sim.v.x if rel is None else rel
            assert hero_x - sim.v.x == rel  # carried by dx
    assert sim.v.x - X0 > 80


# --- children ----------------------------------------------------------------------------------


def test_bubl_and_spl4_every_16th_tick() -> None:
    sim = Sim(make())
    sim.run(100, on_at(5))
    assert sim.bubl_ticks == [16, 32, 48, 64, 80, 96]
    assert sim.births[1] == [16, 32, 48, 64, 80, 96]


def test_child_lifetimes() -> None:
    for kind, life in ((0, 40), (1, 27)):
        v = make()
        v.children = [Child(kind, 0, 0, 0, 0)]
        n = 0
        while v.children:
            vk._update_children(v)
            n += 1
        assert n == life


def test_bub_birth_values() -> None:
    sim = Sim(make())
    sim.state.entities.water.rng.state = 12345
    probe = type(sim.state.entities.water.rng)(12345)
    r = probe() & 31
    sim.v.vx16 = 0x10000
    vk._make_bub(sim.state, sim.v)
    c = sim.v.children[0]
    assert (c.x, c.y) == (X0 - 16, Y0 - 8)  # unmirrored: behind the fish, 8 above its y
    assert c.vy16 == r * 2048 - 0x8000 and c.vx16 == r * 2048 - 0x8000 - 0x10000
    mirrored = make(flags=1)
    sim2 = Sim(mirrored)
    vk._make_bub(sim2.state, mirrored)
    assert mirrored.children[0].x == X0 + 16


def test_spl4_birth_values() -> None:
    sim = Sim(make())
    probe = type(sim.state.entities.water.rng)(sim.state.entities.water.rng.state)
    r = probe()
    vk._make_droplet(sim.state, sim.v)
    c = sim.v.children[0]
    assert (c.x, c.y) == (X0 + (r & 31) - 16, SURFACE)
    assert c.vx16 == (r & 31) * 4096 - 0x10000 and c.vy16 == -0x1C000 - (r & 15) * 4096
    assert -0x10000 <= c.vx16 <= 0xF000 and c.vy16 <= -0x1C000


# --- the wake window ---------------------------------------------------------------------------


def _wake_state(cam_x: int, tick: int):
    support = ObjectSupport()
    v = make()
    v.spawned = False
    sim = Sim(v)
    sim.state.camera = SimpleNamespace(cam_x=cam_x, cam_y=464)
    sim.state.view_w = 320
    sim.state.tick_count = tick
    return sim, support, v


def test_spawn_window_and_phase() -> None:
    sim, support, v = _wake_state(X0 - 100, 4)  # inside the 80 px margin, phase 0
    step_vissekops(sim.state, support)
    assert v.spawned
    sim, support, v = _wake_state(X0 - 100, 5)  # wrong phase
    step_vissekops(sim.state, support)
    assert not v.spawned
    sim, support, v = _wake_state(X0 - 600, 4)  # outside
    step_vissekops(sim.state, support)
    assert not v.spawned


def test_despawn_releases_a_rider_and_rebirth_reinitialises() -> None:
    sim, support, v = _wake_state(X0 - 100, 4)
    step_vissekops(sim.state, support)
    v.triggered, v.vx16, v.x16 = True, 0x1000, (X0 + 50) << 16
    support.rider = v
    sim.state.camera.cam_x = X0 + 2000
    sim.state.tick_count = 6  # tick % 3 == 0 == field
    step_vissekops(sim.state, support)
    assert not v.spawned and v.released and support.rider is None
    sim.state.camera.cam_x = X0 - 100
    sim.state.tick_count = 8  # phase 0 again
    step_vissekops(sim.state, support)
    assert v.spawned and not v.triggered and (v.x, v.vx16) == (X0, 0)  # re-armed


# --- level creation ----------------------------------------------------------------------------


def test_new_vissekops_needs_art_and_water() -> None:
    level = SimpleNamespace(vissekop_art=None, gnmy=[])
    assert new_vissekops(level) == []  # type: ignore[arg-type]


def test_family_registered_and_not_in_the_hit_loops() -> None:
    from lomax_modern.engine import contact, hits
    from lomax_modern.engine.platforms import FAMILIES

    assert "vissekop" in [f.name for f in FAMILIES]
    for mod in (contact, hits):
        text = Path(mod.__file__).read_text(encoding="utf-8").lower()
        assert "vissekop" not in text  # no damage, no hit, no drop, the helmet passes
