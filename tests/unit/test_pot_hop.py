"""FL38: the pot hop, the lid flight, the slice lines (docs/file-formats.md §2.24).  Synthetic only."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from lomax_modern.engine import render_tiles
from lomax_modern.engine.entities import Lid, Pot
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.pot_hop import (
    LID_GRAVITY,
    lid_pose,
    pots_report,
    spawn_lid,
    step_hop,
    step_lid,
)
from lomax_modern.engine.sound import SND_POTBNCE0
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit.test_attack_hits import FLOOR_Y, IDLE, POTS, _e, _feet, _settled, _spin
from tests.unit.test_contact import _hero

REST_Y = 100


def _run(pot: Pot, ticks: int):
    """``[(tick, pose, dy px, bounced)]`` for ticks 1..ticks."""
    out = []
    for t in range(1, ticks + 1):
        bounced = step_hop(pot)
        out.append((t, pot.hop_pose, pot.hop_dy >> 16, bounced))
    return out


def _pot(**kw) -> Pot:
    return Pot(index=0, gnmy_index=0, x=50, y=REST_Y, p1=0, **kw)


def test_hop_bounces_at_31_94_157_with_sound_id_0x3e() -> None:
    log = _run(_pot(), 160)
    assert [t for t, _, _, b in log if b] == [31, 94, 157]
    assert SND_POTBNCE0 == 0x3E


def test_hop_poses_follow_the_known_answers() -> None:
    poses = {t: p for t, p, _, _ in _run(_pot(), 70)}
    spans = [
        (1, 3, 2), (4, 15, 3), (16, 23, 5), (24, 31, 6), (32, 35, 7), (36, 39, 8),
        (40, 43, 9), (44, 47, 10), (48, 51, 0), (52, 55, 1), (56, 62, 2),
    ]  # fmt: skip
    for lo, hi, pose in spans:
        assert {poses[t] for t in range(lo, hi + 1)} == {pose}, (lo, hi)


def test_hop_heights_at_known_ticks() -> None:
    dy = {t: d for t, _, d, _ in _run(_pot(), 31)}
    assert [dy[t] for t in (1, 8, 15, 30, 31)] == [-4, -23, -30, -4, 0]


def test_later_hops_are_48_px_and_the_cycle_is_63_ticks() -> None:
    pot = _pot()
    log = _run(pot, 300)
    assert min(d for _, _, d, _ in log[31:]) == -48
    assert [t for t, _, _, b in log if b][:5] == [31, 94, 157, 220, 283]
    assert pot.bad_gap == 0 and pot.bounces == 5


def test_rock_pot_rises_from_40_px_low_and_first_bounces_at_41() -> None:
    pot = _pot(rising=True)
    log = _run(pot, 45)
    assert [t for t, _, _, b in log if b] == [41]
    assert log[0][2] == 36 and log[9][2] == 0  # -4 px a tick, no gravity, until its y
    assert {p for _, p, _, _ in log[:10]} == {2}


def test_hop_stops_at_the_hit_and_the_lid_spawns_exactly_once(tmp_path: Path) -> None:
    state = _fresh(_settled(tmp_path, [_e(POTS, 64, FLOOR_Y)]))
    pot = state.entities.pots[0]
    for _ in range(5):
        state.tick(IDLE)
    assert (
        pot.hop_age == 5 and pot.hop_dy != 0
    )  # (fresh: the settling ticks are undone)
    _hero(state, 64, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)
    assert pot.state == 1 and pot.lid_tick >= 0
    frozen = (pot.hop_age, pot.hop_pose)  # FL40: y itself follows the post-hit physics
    for _ in range(10):
        state.tick(IDLE)
    assert (pot.hop_age, pot.hop_pose) == frozen
    assert len(state.entities.lids) == 1
    for _ in range(45):
        state.tick(IDLE)
    _hero(state, 64, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)
    assert pot.state == 3  # the second hit still shatters
    assert sum(1 for p in state.entities.pots if p.lid_tick >= 0) == 1


def _fresh(state):
    """Undo the hop ticks the settling loop ran: the pot starts hopping at the next tick."""
    for pot in state.entities.pots:
        pot.hop_started, pot.hop_age, pot.hop_dy, pot.hop_pose = False, 0, 0, 2
        pot.hop_vy, pot.hop_timer = -4 << 16, 0
    return state


class _FakeState:
    """The few attributes ``spawn_lid`` reads."""

    tick_count = 7

    def __init__(self, vx: float) -> None:
        self.player = type("P", (), {"vx": vx})()
        self.entities = type("E", (), {"lids": []})()


def test_lid_spawn_values_and_direction() -> None:
    for vx, sign in ((0.0, 1), (1.5, 1), (-0.5, -1)):
        s = _FakeState(vx)
        spawn_lid(s, _pot())
        lid = s.entities.lids[0]
        assert (lid.x >> 16, lid.y >> 16) == (50, REST_Y - 8)
        assert (lid.vy, lid.vx) == (-6 << 16, sign * (2 << 16))


def test_lid_spawn_uses_the_current_hop_y() -> None:
    pot = _pot()
    _run(pot, 15)  # apex, dy -30
    s = _FakeState(0.0)
    spawn_lid(s, pot)
    assert s.entities.lids[0].y >> 16 == REST_Y - 30 - 8


def test_lid_trajectory_known_answers() -> None:
    lid = Lid(x=0, y=0, vx=2 << 16, vy=-6 << 16)
    path = []
    for _ in range(60):
        step_lid(lid)
        path.append((lid.x >> 16, lid.y >> 16))
    assert path[0] == (1, -6)
    ys = [y for _, y in path]
    assert min(ys) == -80 and ys.index(-80) == 25  # tick 26
    assert ys[53] == 0 and ys[52] < 0  # back at 0 on tick 54
    assert lid.age == 60 and LID_GRAVITY == 0x3800


def test_lid_pose_spins_at_96_per_256() -> None:
    lid = Lid(0, 0, 0, 0)
    seen = []
    for age in range(44):
        lid.age = age
        seen.append(lid_pose(lid, 16))
    assert seen[:4] == [0, 0, 0, 1] and seen[42] == 15 and seen[43] == 0


def test_pots_report_lines(tmp_path: Path) -> None:
    state = _fresh(_settled(tmp_path, [_e(POTS, 64, FLOOR_Y)]))
    assert pots_report(state) == (
        "pots: pose 2, hop cycle ok\nlid: none\npot: no rise\nrock: none\n"
        "pot: not broken\npot: no coin\npot: not released"
    )
    pot = state.entities.pots[0]
    pot.bad_gap = 60
    assert "hop cycle MISMATCH" in pots_report(state)
    pot.bad_gap, pot.state, pot.lid_tick = 0, 1, 12
    assert (
        pots_report(state)
        == "pots: pose none, hop cycle ok\nlid: spawned at tick 12\n"
        "pot: no rise\nrock: none\npot: not broken\npot: no coin\npot: not released"
    )


def test_snapshot_restore_resumes_identically(tmp_path: Path) -> None:
    def build(sub: str):
        (tmp_path / sub).mkdir()
        return _fresh(_settled(tmp_path / sub, [_e(POTS, 64, FLOOR_Y)]))

    state = build("a")
    for _ in range(40):
        state.tick(IDLE)
    _hero(state, 64, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)
    for _ in range(6):
        state.tick(IDLE)
    assert state.entities.lids
    snap = Snapshot.from_dict(capture(state).to_dict())
    for _ in range(30):
        state.tick(IDLE)
    ref = capture(state)

    other = build("b")
    restore(other, snap)
    for _ in range(30):
        other.tick(IDLE)
    after = capture(other)
    assert (after.pot_hops, after.lids, after.pots) == (
        ref.pot_hops,
        ref.lids,
        ref.pots,
    )
    # an old snapshot without the FL38 fields loads with defaults
    old = {k: v for k, v in snap.to_dict().items() if k not in ("pot_hops", "lids")}
    assert Snapshot.from_dict(old).lids == ()


def test_hop_emits_the_bounce_sound_in_a_run(tmp_path: Path) -> None:
    state = _fresh(_settled(tmp_path, [_e(POTS, 64, FLOOR_Y)]))
    for _ in range(31):
        state.tick(IDLE)
    bounces = [s for s in state.sounds if s.id == SND_POTBNCE0]
    assert [(s.x, s.y) for s in bounces] == [(64, FLOOR_Y)]


# --- the lid is drawn after the pot, in front of it ------------------------------------------


def test_lid_is_drawn_after_the_pot(tmp_path: Path) -> None:
    state = _fresh(_settled(tmp_path, [_e(POTS, 64, FLOOR_Y)]))
    pot_clip = SpriteClip(0, ((HudSprite(0, 0, 4, 4, (5,) * 16),),) * 2)
    lid_clip = SpriteClip(0, ((HudSprite(0, 0, 4, 4, (9,) * 16),),))
    level = dataclasses.replace(state.level, pot_clip=pot_clip, lid_clip=lid_clip)
    pot = state.entities.pots[0]
    pot.hop_pose = 1
    state.entities.lids.append(Lid(x=pot.x << 16, y=pot.y << 16, vx=0, vy=0))
    both = render_tiles(level, state)
    only_pot = render_tiles(dataclasses.replace(level, lid_clip=None), state)
    only_lid = render_tiles(dataclasses.replace(level, pot_clip=None), state)
    neither = render_tiles(dataclasses.replace(level, pot_clip=None, lid_clip=None), state)
    lid_cells = {
        (x, y)
        for y in range(both.height)
        for x in range(both.width)
        if only_lid.pixel(x, y) != neither.pixel(x, y)
    }
    assert lid_cells  # the lid is drawn over the pot (same cells: the lid wins)
    assert all(both.pixel(x, y) == only_lid.pixel(x, y) for x, y in lid_cells)
    assert only_pot is not None
