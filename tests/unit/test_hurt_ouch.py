"""FL43: the helmet hurt (OUCH) per docs/file-formats.md §2.27.c.  Synthetic levels only."""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import Input
from lomax_modern.engine.contact import (
    HELMET_HURT_TIMER,
    HELMET_VY,
    KNOCKBACK_VX,
    contact_report,
    hero_blink_hidden,
)
from lomax_modern.engine.state import Snapshot, capture, restore, select_clip
from tests.unit.test_contact import _enemy, _park, _state


def _hit(tmp_path: Path, *, facing: int = 1, enemy_dx: int = -6):
    """A helmet hit on level ground; the contact happens on tick 0."""
    state = _state(tmp_path)
    state.helmet = True
    p = state.player
    p.facing = facing
    e = _enemy(state, int(p.centre_x) + enemy_dx)
    state.tick(Input())
    assert state.hurt_timer == 180 and state.contacts
    return state, e


def _run_to_landing(state) -> int:
    """Tick (no input) until the hurt timer turns negative; return the landing tick."""
    for _ in range(200):
        tick = state.tick_count
        state.tick(Input())
        if state.hurt_timer < 0:
            return tick
    raise AssertionError("never landed")


def test_constants() -> None:
    assert HELMET_HURT_TIMER == 180
    assert KNOCKBACK_VX == 2.5 and HELMET_VY == -5.0


def test_ouch_is_one_shot(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    p = state.player
    # The brief says phase 34*15 -> pose 2, but 510 >> 8 == 1: pose 2 starts at 512, i.e.
    # on the 16th advance (34*16 = 544); §2.27.a's "~15 ticks" is 2*256/34 = 15.06.
    p.hurt_phase = 34 * 15
    assert select_clip(p) == ("OUCH", 1)
    p.hurt_phase = 34 * 16
    assert select_clip(p) == ("OUCH", 2)
    for later in (34 * 17, 34 * 40, 34 * 400):
        p.hurt_phase = later
        assert select_clip(p) == ("OUCH", 2)  # a wrap to 0 would fail
    p.hurt_phase = 34 * 7
    assert select_clip(p) == ("OUCH", 0)


def test_ouch_in_flight_holds_pose_2(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    poses = []
    for _ in range(30):
        state.tick(Input())
        if state.player.hurt_clip:
            poses.append(select_clip(state.player)[1])
    assert poses[0] == 0 and poses[-1] == 2 and max(poses) == 2
    assert poses == sorted(poses)


def test_touchdown_ends_the_lock(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    landing = _run_to_landing(state)
    # The engine's air gravity is 0.375 (§2.9), not the 0.125 §2.27.a assumed: a -5.0
    # launch lands after 2 * 5.0 / 0.375 = 26.7 ticks, not 80.
    assert abs(landing - 26) <= 2
    p = state.player
    assert p.on_ground and p.hurt_clip == "" and p.knockback_vx == 0.0 and p.hurt_phase == 0
    assert select_clip(p)[0] != "OUCH"
    # the timer reaches 0 at tick 180 (+-1)
    while state.hurt_timer != 0:
        assert state.hurt_timer < 0
        state.tick(Input())
    assert abs((state.tick_count - 1) - 180) <= 1


def test_input_live_from_the_tick_after_landing(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    landing = _run_to_landing(state)
    x0 = state.player.x
    state.tick(Input(right=True))
    assert state.player.x > x0
    assert state.tick_count == landing + 2


def test_contact_skipped_until_the_timer_is_zero(tmp_path: Path) -> None:
    state, e = _hit(tmp_path)
    while state.tick_count < 120:
        state.tick(Input())
    p = state.player
    assert state.hurt_timer < 0
    _park(e, int(p.centre_x), int(p.y + p.height))
    state.tick(Input())  # tick 120: no effect
    assert len(state.contacts) == 1 and state.hurt_timer < 0
    while state.tick_count < 181:
        p = state.player
        _park(e, int(p.centre_x), int(p.y + p.height))
        state.tick(Input())
    assert state.hurt_timer == 0 and len(state.contacts) == 1
    state.helmet = True
    p = state.player
    _park(e, int(p.centre_x), int(p.y + p.height))
    state.tick(Input())  # tick 181: hurt again
    assert len(state.contacts) == 2 and state.hurt_timer == 180


def test_lnd1_after_the_hurt_landing(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    _run_to_landing(state)
    shown = 1  # the landing tick itself armed it and counted one
    assert state.player.lnd1_shown
    for _ in range(15):
        state.tick(Input())
        assert state.player.hurt_clip == ""
        if select_clip(state.player)[0] == "LND1":
            shown += 1
    assert shown == 10


def test_lnd1_cut_short_by_left(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    _run_to_landing(state)
    state.tick(Input(left=True))
    assert state.player.landing_counter == 0
    state.tick(Input())
    assert select_clip(state.player)[0] != "LND1"


def test_facing_frozen_in_flight(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path, facing=1, enemy_dx=6)  # enemy right, hero faces right
    assert state.player.knockback_vx == -2.5
    x0 = state.player.x
    for _ in range(20):
        state.tick(Input(left=True))  # input is cleared
        assert state.player.facing == 1
    assert state.player.x <= x0 - 20 * 2.5 + 0.5  # still pushed at 2.5 a tick


def test_blink_function() -> None:
    assert [hero_blink_hidden(n) for n in range(1, 9)] == [
        False, True, True, False, False, True, True, False,
    ]
    assert [hero_blink_hidden(n, 20.0) for n in range(1, 5)] == [True, False, True, False]
    assert not hero_blink_hidden(0)


def test_blink_counter_only_while_negative(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    assert state.blink_frames == 0
    landing = _run_to_landing(state)
    assert landing >= 0 and state.blink_frames == 1  # first count n = 1: shown
    state.tick(Input())
    assert state.blink_frames == 2
    while state.hurt_timer != 0:
        state.tick(Input())
    assert state.blink_frames == 0


def test_blink_snapshot_round_trip(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    _run_to_landing(state)
    snap = capture(state)
    assert snap.blink_frames == state.blink_frames
    again = Snapshot.from_dict(snap.to_dict())
    assert again.blink_frames == snap.blink_frames
    data = snap.to_dict()
    del data["blink_frames"]  # an old snapshot
    assert Snapshot.from_dict(data).blink_frames == 0
    state.blink_frames = 0
    restore(state, snap)
    assert state.blink_frames == snap.blink_frames


def test_pit_stays_lethal_in_the_window(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    _run_to_landing(state)
    assert state.hurt_timer < 0 and state.lives == 3
    state.player.y = float(state.level.height_px + 200)
    state.tick(Input())
    assert state.death_timer == 300  # FIX-T: the fall starts the death sequence
    while state.death_timer:
        state.tick(Input())
    assert state.lives == 2


def test_report_line(tmp_path: Path) -> None:
    state, _ = _hit(tmp_path)
    assert "landed at tick -" in contact_report(state)
    landing = _run_to_landing(state)
    line = [ln for ln in contact_report(state).splitlines() if "hurt:" in ln]
    expected = (
        f"  hurt: ouch at tick 0, landed at tick {landing}, "
        f"control at tick {landing + 1}, invulnerable until tick 180"
    )
    assert line == [expected]
