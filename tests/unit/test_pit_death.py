"""FIX-T: a pit death plays the death sequence (hop, burst) before the respawn / black-out.

Synthetic level only (tests.unit.test_contact's floor world); no game bytes.  Numbers are the
docs' (``docs/file-formats.md`` §2.22.b/d): timer 300, vy -6.0, no knockback, burst at timer
250, respawn at timer 86 -- the same ticks as an enemy death.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.contact import PIT_VY
from lomax_modern.engine.sound import SND_OHNO
from tests.unit.test_contact import FLOOR_Y, _enemy, _park, _state


def _fall(tmp_path: Path):
    """The hero falls through the trigger line (FIX-T2, §2.10.d): feet - camera top > 300."""
    state = _state(tmp_path)
    line = state.camera.cam_y + 300  # a 240 px plane: the camera is pinned on C = 0
    state.player.y = float(line - 4 - state.player.height)  # the 6.0 move crosses the line
    state.player.on_ground = False
    state.player.vy = 6.0
    state.tick(Input())
    assert state.death_timer > 0
    return state


def finish_death(state) -> None:
    """Run the dying hero alone to the end of the sequence (burst, life loss, respawn).

    For tests of the rebuild/respawn that call ``state._check_fail()`` directly: the pit now
    starts the sequence, ``step_dying`` plays it and the end-of-tick ``step_exit_run`` runs the
    dissolve that ends it (the rest of the world is not ticked).
    """
    from lomax_modern.engine.contact import step_dying
    from lomax_modern.engine.sequence import step_exit_run

    while state.death_timer > 0:
        step_dying(state)
        step_exit_run(state)


def _span_to_respawn(state, limit: int = 300) -> tuple[int, int]:
    """Ticks from now to the burst and to the rebuild (the respawn)."""
    start = state.tick_count
    burst = None
    for _ in range(limit):
        state.tick(Input())
        if burst is None and state.death_burst is not None:
            burst = state.tick_count - start
        if state.rebuilds:
            assert burst is not None
            return burst, state.tick_count - start
    raise AssertionError("no respawn")


def test_pit_starts_the_death_sequence_not_the_respawn(tmp_path: Path) -> None:
    state = _fall(tmp_path)
    assert state.death_timer == 300  # the timer of §2.22.b, started by the fall
    assert state.lives == 3 and not state.rebuilds  # no life taken, no rebuild yet
    assert state.player.vy == -6.0  # the hop of §2.22.d
    assert state.player.knockback_vx == 0.0  # a pit has no knockback of its own
    assert [e for e in state.sounds if e.id == SND_OHNO]
    assert state.hurt_by == -1


@pytest.mark.parametrize("vx", [2.5, -2.5])
def test_the_body_keeps_its_speed_and_slows_down(tmp_path: Path, vx: float) -> None:
    """Q128: the pit writes vy only; physics row 9 then takes 0.09375 a tick off vx."""
    state = _fall(tmp_path)
    p = state.player
    p.knockback_vx, p.x, p.y = vx, 100.0, 200.0  # inside the plane: below it is solid (Q128)
    seen = []
    for _ in range(49):
        state.tick(Input())
        seen.append(p.vx)
    sign = 1 if vx > 0 else -1
    assert seen == [sign * max(0.0, 2.5 - 0.09375 * n) for n in range(1, 50)]
    assert p.x == 100.0 + sum(seen) and abs(p.x - 100.0) == 32.09375


def test_the_pit_takes_the_speed_of_the_fall(tmp_path: Path) -> None:
    state = _state(tmp_path)
    p = state.player
    p.vx = 2.0
    state._begin_plain_death(PIT_VY)
    x = p.x
    state.tick(Input())
    assert p.vx == 2.0 - 0.09375 and p.x == x + p.vx


def test_pit_burst_plays_fully_before_the_respawn(tmp_path: Path) -> None:
    state = _fall(tmp_path)
    burst, respawn = _span_to_respawn(state)
    assert respawn - burst >= 18  # the PLOP burst (18 ticks, §2.22.c) has played fully
    assert state.lives == 2 and not state.player.hidden and state.death_timer == 0


def test_pit_timeline_is_an_enemy_death_but_ends_with_the_dissolve(tmp_path: Path) -> None:
    """Same burst tick; the pit's rebuild is the dissolve's end, one tick before the enemy's."""
    pit = _span_to_respawn(_fall(tmp_path))
    state = _state(tmp_path)
    e = _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input())
    _park(e, 300, FLOOR_Y)
    enemy = _span_to_respawn(state)
    assert pit[0] == enemy[0] and pit[1] == enemy[1] - 1


def test_pit_burst_is_visible_and_the_life_goes_with_it(tmp_path: Path) -> None:
    state = _fall(tmp_path)
    for _ in range(80):
        state.tick(Input())
        if state.death_burst is not None:
            break
    assert state.death_burst is not None
    assert state.player.hidden and state.lives == 2 and not state.rebuilds
    assert 159 <= state.death_burst.origin[1] - state.camera.cam_y <= 166  # §2.22.b: on screen


def test_pit_burst_point_is_the_hop_above_the_trigger(tmp_path: Path) -> None:
    """Known answer: 50 hop moves of -6.0 + 0.125 n -> 140.625 px above the trigger feet."""
    state = _fall(tmp_path)
    trigger_feet = state.player.y + state.player.height
    for _ in range(80):
        state.tick(Input())
        if state.death_burst is not None:
            break
    assert state.death_burst is not None
    expected = trigger_feet - 140.625
    assert abs(state.death_burst.origin[1] - expected) <= 2.0, state.death_burst.origin


def test_enemy_death_still_loses_the_life_with_its_note(tmp_path: Path) -> None:
    state = _state(tmp_path)
    e = _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input())
    _park(e, 300, FLOOR_Y)
    for _ in range(60):
        state.tick(Input())
    assert any(
        ev.endswith("(henchlemming 0 contact)") and "life lost" in ev for ev in state.events
    )


def test_pit_life_lost_event_has_no_henchlemming_note(tmp_path: Path) -> None:
    state = _fall(tmp_path)
    for _ in range(80):
        state.tick(Input())
    (event,) = [ev for ev in state.events if ev.startswith("life lost")]
    assert "henchlemming" not in event


#: sha256 of the 260 rendered frames of the enemy death above, recorded on ``main`` BEFORE
#: FIX-T (the pit change must not touch the contact death by one pixel).
ENEMY_DEATH_DIGEST = "76b13b0e1cea789ef02b9aa6403d12f8529f2feb9e13110663a184695f1977ac"


def test_enemy_death_frames_are_byte_identical_to_before_fix_t(tmp_path: Path) -> None:
    import hashlib

    from lomax_modern.engine.render import render_tiles

    state = _state(tmp_path)
    e = _enemy(state, int(state.player.centre_x) + 6)
    digest = hashlib.sha256()
    for n in range(260):
        state.tick(Input())
        if n == 0:
            _park(e, 300, FLOOR_Y)
        digest.update(bytes(str(render_tiles(state.level, state).pixels), "ascii"))
    assert digest.hexdigest() == ENEMY_DEATH_DIGEST


# --- FIX-T2: the original's trigger and black-out (FL92, §2.10.d / §2.22.b) -------------------


def _ledge_state(tmp_path: Path, monkeypatch):
    """A 640 px plane (H = 640, C = 400); the floor ends at x = 160 and the hero walks off it."""
    from tests.unit import test_contact as tc

    monkeypatch.setattr(tc, "H", 40)
    cells = [
        (0, 0xC0 if row == tc.FLOOR_ROW and col < 10 else 0)
        for row in range(40)
        for col in range(tc.W)
    ]
    path = tmp_path / "LEDGE.WLD"
    path.write_bytes(tc._wld(cells, [(0, 64, tc.START_FEET_Y + 40, 0, (1,), None)]))
    from lomax_modern.engine import load_level, new_game_state

    state = new_game_state(load_level(path))
    for _ in range(30):
        state.tick(Input())
        if state.player.on_ground:
            break
    assert state.player.on_ground and state.level.height_px == 640
    return state


def _walk_off(state):
    """Walk right until the death starts; return [(feet_y, cam_y)] per tick up to the trigger."""
    trail = []
    for _ in range(400):
        state.tick(Input(right=True))
        feet = int(state.player.y + state.player.height)
        trail.append((feet, state.camera.cam_y))
        if state.death_timer > 0:
            return trail
    raise AssertionError("no death")


def test_pit_fires_on_the_first_tick_feet_are_61_below_the_plane(tmp_path, monkeypatch) -> None:
    state = _ledge_state(tmp_path, monkeypatch)
    trail = _walk_off(state)
    *before, (feet, _cam) = trail
    assert all(f <= 640 + 60 for f, _ in before)  # no death while feet <= H + 60
    assert 640 + 61 <= feet <= 640 + 66  # 0..5 px of overshoot at the 6.0 cap


def test_camera_stays_on_the_clamp_from_the_trigger_to_the_respawn(tmp_path, monkeypatch) -> None:
    state = _ledge_state(tmp_path, monkeypatch)
    _walk_off(state)
    assert state.camera.cam_y == 640 - 240
    for _ in range(300):
        state.tick(Input())
        if state.rebuilds:
            break
        assert state.camera.cam_y == 400
    assert state.rebuilds


def test_a_hero_rising_below_the_line_does_not_die_until_vy_is_not_negative(tmp_path) -> None:
    state = _state(tmp_path)
    line = state.camera.cam_y + 300
    p = state.player
    p.on_ground = False
    p.y = float(line + 20 - p.height)  # well below the line
    p.vy = -3.0
    state.hurt_timer = 0
    state._check_fail()
    assert state.death_timer == 0  # rising: no death
    p.vy = 0.0
    state._check_fail()
    assert state.death_timer > 0  # vy >= 0: dies


def test_pit_dissolve_starts_100_ticks_after_the_burst_and_rebuilds_163_after(tmp_path) -> None:
    state = _fall(tmp_path)
    burst = rebuild = first_fade = None
    n = 0
    evals = []
    for n in range(1, 300):
        state.tick(Input())
        if burst is None and state.death_burst is not None:
            burst = n
        if state.fade_eval:
            first_fade = n if first_fade is None else first_fade
            evals.append(state.fade_eval)
        if state.rebuilds:
            rebuild = n
            break
    assert first_fade - burst == 100 and rebuild - burst == 163
    assert evals[0] == -64 and evals[-1] == -1 and len(evals) == 64
    assert state.fade_eval == 0 or state.fade_eval == -1  # the rebuild tick is the last eval


def _brightness(frame) -> int:
    """Sum of the RGB565 channels over the frame (monotone in the fade's kept share)."""
    return sum(((w >> 11) & 31) + ((w >> 5) & 63) // 2 + (w & 31) for w in frame.pixels)


def test_pit_frames_dissolve_after_the_burst_and_are_untouched_before(tmp_path) -> None:
    from lomax_modern.engine.render import render_tiles

    state = _fall(tmp_path)
    levels = {}
    for _ in range(300):
        state.tick(Input())
        if state.rebuilds:
            break
        if state.fade_eval:
            levels[state.fade_eval] = _brightness(render_tiles(state.level, state))
    assert set(levels) == set(range(-64, -1))  # -1 is the rebuild tick
    assert levels[-63] > levels[-32] > levels[-2]  # the share kept falls 64/64 -> 1/64
    assert levels[-2] * 8 < levels[-63]  # near black at the end (the look is [H])


def test_last_life_pit_death_has_no_dissolve(tmp_path) -> None:
    state = _fall(tmp_path)
    state.lives = 1  # the burst takes the last one
    for _ in range(300):
        state.tick(Input())
        assert state.fade_eval == 0
    assert state.game_over and not state.rebuilds


def pit_y(state) -> float:
    """A hero ``y`` that is past the trigger line whatever the camera is (30 px below it)."""
    return float(state.camera.cam_y + 330 - state.player.height)
