"""S0-10: the ``Finish`` lift and the section end (docs/file-formats.md §2.38.e, §2.38.i item 9).

Synthetic worlds only.  Every expected number is a known answer of §2.38.e / §2.38.i, not a value
read back from the code under test.  The lift sets vy directly, so nothing here depends on the
hero's jump code.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import music
from lomax_modern.anim_nmy import placement_role
from lomax_modern.engine import Input
from lomax_modern.engine.sound import SND_JINGLE_LEVELEND
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.fixtures.finish import LIFT_X, LIFT_Y, finish_state

UP = Input(up=True)
IDLE = Input()
FLOOR = LIFT_Y + 102


def _lift(state):
    return state.entities.finishes[0]


def _launch(state):
    state.tick(UP)
    assert _lift(state).launched
    return state


def _feet(state) -> float:
    return state.player.y + state.player.height


# --- the object ------------------------------------------------------------------------------


def test_the_name_is_the_finish_role() -> None:
    assert placement_role("Finish") == "finish"


def test_one_lift_per_placement_with_the_start_bit_clear(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    assert [(f.x, f.y) for f in state.entities.finishes] == [(LIFT_X, LIFT_Y)]


def test_a_placement_with_the_0x4000_bit_is_the_start_role_and_makes_no_lift(
    tmp_path: Path,
) -> None:
    state = finish_state(tmp_path, flags=0x4000)
    assert state.entities.finishes == []
    state.tick(UP)  # nothing launches
    assert state.player.on_ground and state.player.vy == 0.0


# --- the launch zone -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dx", "launches"), [(31, True), (-31, True), (32, False), (-32, False), (0, True)]
)
def test_launch_needs_abs_dx_below_32(tmp_path: Path, dx: int, launches: bool) -> None:
    state = finish_state(tmp_path, dx=dx)
    state.tick(UP)
    assert _lift(state).launched is launches


@pytest.mark.parametrize(
    ("below", "launches"),
    [(1, True), (0, False), (119, True), (120, False), (121, False)],
)
def test_launch_needs_lift_y_below_feet_below_lift_y_plus_120(
    tmp_path: Path, below: int, launches: bool
) -> None:
    state = finish_state(tmp_path, below=below)
    state.player.on_ground = True
    state.tick(UP)
    assert _lift(state).launched is launches


def test_launch_needs_up_held_not_an_edge(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    state.tick(IDLE)
    assert not _lift(state).launched
    state.tick(Input(throw=True))  # other keys never launch
    assert not _lift(state).launched
    state.tick(UP)  # up held for the first tick: a level, no edge needed
    assert _lift(state).launched


def test_up_held_before_entering_the_zone_launches_on_arrival(tmp_path: Path) -> None:
    state = finish_state(tmp_path, dx=40)
    for _ in range(3):
        state.tick(UP)
    assert not _lift(state).launched
    state.player.x = LIFT_X - state.player.width / 2
    state.tick(UP)
    assert _lift(state).launched


def test_no_launch_in_the_air(tmp_path: Path) -> None:
    state = finish_state(tmp_path, below=60)
    state.player.on_ground = False
    state.tick(UP)
    assert not _lift(state).launched


@pytest.mark.parametrize(
    "lock",
    [
        "exit_run",
        "hurt",
        "death",
        "entry_hold",
        "entry_lock",
        "walk_in",
        "launched_elsewhere",
    ],
)
def test_no_launch_while_the_keys_are_locked(tmp_path: Path, lock: str) -> None:
    from lomax_modern.engine.sequence import ExitRun

    state = finish_state(tmp_path)
    if lock == "exit_run":
        state.exit_run = ExitRun()
    elif lock == "hurt":
        state.hurt_timer = 30
    elif lock == "death":
        state.death_timer = 30
        state.hurt_timer = 30
    elif lock == "launched_elsewhere":
        pass
    else:
        from lomax_modern.engine.entry import PHASE_DONE, EntryState

        entry = EntryState(timer=PHASE_DONE)
        if lock == "entry_hold":
            entry.timer = 50
        elif lock == "entry_lock":
            entry.lock = 5
        else:
            entry.walk_in = True
        state.entry = entry
    from lomax_modern.engine.finish import step_finish

    if (
        lock == "launched_elsewhere"
    ):  # a second lift while one runs: the first one locks the keys
        _lift(state).launched = True
        _lift(state).launch_tick = -5
    before = _lift(state).launched
    state.player.on_ground = True
    step_finish(state, UP)
    assert _lift(state).launched is before


# --- the launch ------------------------------------------------------------------------------


def test_launch_sets_vy_airborne_lock_immunity_and_no_sound(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    assert not state.hurt_immune
    state.tick(UP)
    p = state.player
    assert p.on_ground is False and p.jump_straight is True
    assert p.vy == -4.0 + 0.375  # the launch tick's hero update added gravity: -3.625
    assert state.hurt_immune  # ignored from now on (contact.py: 0x412E4C)
    assert state.sounds == []  # no sound at the launch
    # the keys are locked from now on: a pressed key changes nothing
    vx = p.vx
    state.tick(Input(left=True, right=True, jump=True))
    assert state.player.facing == p.facing
    assert state.player.vx != 5 and vx == 0.0


# --- the rise --------------------------------------------------------------------------------


def test_rise_vy_known_answers(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    vys = []
    for _ in range(6):
        state.tick(UP)  # the key is replaced by an empty input once launched
        vys.append(state.player.vy)
    assert vys[0] == -3.625  # -4.0 + 0.375
    for k in range(1, 6):
        assert vys[k] == pytest.approx(
            vys[k - 1] - 0.0625, abs=0
        )  # -0.4375 then +0.375


def test_rise_vx_pulls_onto_the_lift_x(tmp_path: Path) -> None:
    state = finish_state(tmp_path, dx=20)
    _launch(state)
    cx0 = state.player.centre_x
    state.tick(IDLE)
    assert state.player.vx == pytest.approx((LIFT_X - cx0) / 32)
    cx1 = state.player.centre_x
    state.tick(IDLE)
    assert state.player.vx == pytest.approx((LIFT_X - cx1) / 32)
    assert abs(state.player.centre_x - LIFT_X) < abs(cx0 - LIFT_X)


def test_rise_has_no_collision_and_no_hurt(tmp_path: Path) -> None:
    state = _launch(finish_state(tmp_path))
    for _ in range(150):
        state.tick(IDLE)
    assert state.player.y < LIFT_Y - 100  # through the ceiling row, never stopped
    assert state.death_timer == 0 and state.hurt_timer == 0


# --- the banner ------------------------------------------------------------------------------


def test_banner_comes_33_to_35_ticks_after_the_launch_for_102_px(
    tmp_path: Path,
) -> None:
    state = finish_state(tmp_path)
    state.tick(UP)
    launch = _lift(state).launch_tick
    for _ in range(60):
        state.tick(IDLE)
    banner = _lift(state).banner_tick
    assert 33 <= banner - launch <= 35


def test_banner_fires_strictly_above_lift_y_minus_50_and_once(tmp_path: Path) -> None:
    state = _launch(finish_state(tmp_path))
    raised = None
    for _ in range(80):
        feet_before = _feet(state)
        state.tick(IDLE)
        if raised is None and _lift(state).banner_tick >= 0:
            raised = state.tick_count - 1
            # the entity phase saw the feet of the previous tick's end: strictly above 408
            assert feet_before < LIFT_Y - 50
        else:
            if raised is None:
                assert feet_before >= LIFT_Y - 50
    assert raised == _lift(state).banner_tick


def test_banner_equal_feet_does_not_fire(tmp_path: Path) -> None:
    from lomax_modern.engine.finish import step_finish

    state = _launch(finish_state(tmp_path))
    state.player.y = LIFT_Y - 50 - state.player.height  # feet == 408
    step_finish(state, IDLE)
    assert _lift(state).banner_tick == -1
    state.player.y -= 0.5
    state.tick_count += 1
    step_finish(state, IDLE)
    assert _lift(state).banner_tick == state.tick_count


def test_levelend_jingle_exactly_once_unpositioned(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    jingles = []
    state.tick(UP)
    for _ in range(300):
        state.tick(IDLE)
        jingles += [e for e in state.sounds if e.id == SND_JINGLE_LEVELEND]
        state.sounds.clear()
    assert len(jingles) == 1
    assert jingles[0].tick == _lift(state).banner_tick and jingles[0].x is None


def test_banner_lifetime_120_then_the_dissolve(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    state.tick(UP)
    B = None
    ttl_seen = []
    for _ in range(300):
        state.tick(IDLE)
        lift = _lift(state)
        if B is None and lift.banner_tick >= 0:
            B = lift.banner_tick
            assert lift.banner_ttl == 120
        if B is not None:
            ttl_seen.append(
                (state.tick_count - 1 - B, lift.banner_ttl, state.fade_eval)
            )
    assert (0, 120, 0) in ttl_seen
    assert (119, 1, 0) in ttl_seen
    assert (120, 0, -64) in ttl_seen  # the -64 starts when the lifetime runs out


# --- the section end -------------------------------------------------------------------------


def test_section_end_184_ticks_after_the_banner_without_advance(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    state.has_next = (
        True  # the table has a next sub-level: the Finish ends the section anyway
    )
    state.tick(UP)
    B = None
    complete_at = None
    evals = []
    for _ in range(400):
        state.tick(IDLE)
        lift = _lift(state)
        if B is None and lift.banner_tick >= 0:
            B = lift.banner_tick
        if state.fade_eval:
            evals.append(state.fade_eval)
            assert not state.ending  # the music's Exit-fade trigger stays off
            assert not state.complete or state.transition == 0
        assert not state.advance_due
        if state.complete and complete_at is None:
            complete_at = (
                state.tick_count
            )  # ticks run so far; the banner tick is index B
    assert evals == list(range(-64, 0))  # 64 evaluations
    assert complete_at - B == 184  # B .. B + 183 are 184 ticks
    assert state.complete and state.section_end and state.level_over
    assert not state.advance_due and not state.ending
    assert state.transition == 0


def test_section_end_with_no_next_level(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    assert not state.has_next
    state.tick(UP)
    for _ in range(300):
        state.tick(IDLE)
    assert state.complete and state.section_end and state.level_over
    assert not state.advance_due


def test_an_exit_without_section_end_is_not_the_end_with_a_next_level(
    tmp_path: Path,
) -> None:
    state = finish_state(tmp_path)
    state.has_next = True
    state.complete = True  # what start_exit_run sets
    assert not state.level_over
    state.has_next = False
    assert state.level_over


def test_the_hero_keeps_rising_after_the_section_end(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    state.tick(UP)
    for _ in range(400):
        state.tick(IDLE)
    assert state.section_end
    y, vy = state.player.y, state.player.vy
    state.tick(IDLE)
    assert state.player.y < y and state.player.vy < vy


def test_the_hero_clip_line_is_lift_y_minus_8(tmp_path: Path) -> None:
    from lomax_modern.engine.finish import hero_clip_top

    state = finish_state(tmp_path)
    assert hero_clip_top(state, None) is None
    assert hero_clip_top(state, 77) == 77
    state.tick(UP)
    assert hero_clip_top(state, None) == LIFT_Y - 8
    assert hero_clip_top(state, 77) == LIFT_Y - 8


# --- music ------------------------------------------------------------------------------------


class _Player:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def stop(self) -> None:
        self.calls.append("stop")

    def play(self, *a, **k) -> None:  # pragma: no cover - not reached
        self.calls.append("play")

    def set_level(self, byte) -> None:
        self.calls.append(f"level {byte}")

    def close(self) -> None:
        pass


def test_the_cd_is_stopped_at_the_section_end_and_no_exit_fade_runs() -> None:
    player = _Player()
    director = music.MusicDirector(player)
    director._exit_bit = True
    director.fade_flag = True
    base = SimpleNamespace(
        rebuilds=[], lives=3, sounds=[], complete=False, ending=False, section_end=False
    )
    director.update(base)
    assert director.exit_counter == 0
    base.sounds = [SimpleNamespace(id=SND_JINGLE_LEVELEND)]
    director.update(base)  # the duck starts
    base.sounds = []
    for _ in range(190):
        director.update(base)
    assert director.exit_counter == 0 and "stop" not in player.calls
    base.section_end = base.complete = True
    director.update(base)
    director.update(base)
    assert player.calls.count("stop") == 1  # once


# --- snapshot ---------------------------------------------------------------------------------


def test_snapshot_round_trip_mid_rise_and_mid_dissolve(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    state.tick(UP)
    for _ in range(33 + 120 + 10):
        state.tick(IDLE)
    assert _lift(state).dissolving
    snap = capture(state)
    data = Snapshot.from_dict(snap.to_dict())
    assert data == snap
    (tmp_path / "t").mkdir()
    twin = finish_state(tmp_path / "t")
    restore(twin, data)
    a, b = _lift(state), _lift(twin)
    assert (
        a.launched,
        a.launch_tick,
        a.banner_tick,
        a.banner_ttl,
        a.dissolving,
        a.bob,
    ) == (
        b.launched,
        b.launch_tick,
        b.banner_tick,
        b.banner_ttl,
        b.dissolving,
        b.bob,
    )
    assert twin.transition == state.transition
    for _ in range(80):
        state.tick(IDLE)
        twin.tick(IDLE)
    assert (
        (state.complete, state.section_end)
        == (True, True)
        == (twin.complete, twin.section_end)
    )
    assert twin.player.y == state.player.y


def test_an_old_snapshot_without_the_fields_loads(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    data = capture(state).to_dict()
    data.pop("finishes")
    data.pop("section_end")
    restore(state, Snapshot.from_dict(data))
    assert not _lift(state).launched and not state.section_end


def test_the_report_names_the_ticks(tmp_path: Path) -> None:
    from lomax_modern.engine.finish import finish_report

    state = finish_state(tmp_path)
    assert "launched tick never" in finish_report(state)
    state.tick(UP)
    for _ in range(400):
        state.tick(IDLE)
    text = finish_report(state)
    assert f"lift at ({LIFT_X}, {LIFT_Y})" in text
    assert "launched tick 0" in text and "never" not in text.splitlines()[0]
    assert "[H]" in text and "not modelled" in text


# --- held black, two lifts ---------------------------------------------------------------------


def test_the_frame_is_black_once_the_section_has_ended(tmp_path: Path) -> None:
    from lomax_modern.engine.entry import apply_exit_fade
    from lomax_modern.engine.render import Framebuffer

    state = finish_state(tmp_path)
    fb = Framebuffer(8, 4)
    fb.pixels[:] = list(range(1, 33))
    before = list(fb.pixels)
    apply_exit_fade(fb, state)  # no dissolve, no section end: untouched
    assert fb.pixels == before
    state.section_end = True
    state.fade_eval = 0  # the counter is back at 0, as after the dissolve
    apply_exit_fade(fb, state)
    assert len(fb.pixels) == 32 and set(fb.pixels) == {0}


def test_only_the_lift_the_hero_stands_under_launches(tmp_path: Path) -> None:
    from lomax_modern.engine.finish import FinishLift

    state = finish_state(tmp_path)
    state.entities.finishes.append(FinishLift(index=1, x=LIFT_X + 500, y=LIFT_Y))
    state.tick(UP)
    first, second = state.entities.finishes
    assert first.launched and not second.launched
    assert second.launch_tick == -1
