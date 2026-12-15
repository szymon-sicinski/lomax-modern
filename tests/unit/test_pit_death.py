"""FIX-T: a pit death plays the death sequence (hop, burst) before the respawn / black-out.

Synthetic level only (tests.unit.test_contact's floor world); no game bytes.  Numbers are the
docs' (``docs/file-formats.md`` §2.22.b/d): timer 300, vy -6.0, no knockback, burst at timer
250, respawn at timer 86 -- the same ticks as an enemy death.
"""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import Input
from lomax_modern.engine.sound import SND_OHNO
from tests.unit.test_contact import FLOOR_Y, H, _enemy, _park, _state


def _fall(tmp_path: Path):
    """The hero's box bottom reaches the plane bottom (the engine's fail rule, [H])."""
    state = _state(tmp_path)
    state.player.y = float(H * 16 - state.player.height)
    state.player.on_ground = False
    state.player.vy = 6.0
    state.tick(Input())
    return state


def finish_death(state) -> None:
    """Run the dying hero alone to the end of the sequence (burst, life loss, respawn).

    For tests of the rebuild/respawn that call ``state._check_fail()`` directly: the pit now
    starts the sequence and ``step_dying`` finishes it (the rest of the world is not ticked).
    """
    from lomax_modern.engine.contact import step_dying

    while state.death_timer > 0:
        step_dying(state)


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
    assert state.player.knockback_vx == 0.0  # a pit has no knockback
    assert [e for e in state.sounds if e.id == SND_OHNO]
    assert state.hurt_by == -1


def test_pit_burst_plays_fully_before_the_respawn(tmp_path: Path) -> None:
    state = _fall(tmp_path)
    burst, respawn = _span_to_respawn(state)
    assert respawn - burst >= 18  # the PLOP burst (18 ticks, §2.22.c) has played fully
    assert state.lives == 2 and not state.player.hidden and state.death_timer == 0


def test_pit_timeline_matches_an_enemy_death(tmp_path: Path) -> None:
    pit = _span_to_respawn(_fall(tmp_path))
    state = _state(tmp_path)
    e = _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input())
    _park(e, 300, FLOOR_Y)
    assert _span_to_respawn(state) == pit


def test_pit_burst_is_visible_and_the_life_goes_with_it(tmp_path: Path) -> None:
    state = _fall(tmp_path)
    for _ in range(80):
        state.tick(Input())
        if state.death_burst is not None:
            break
    assert state.death_burst is not None
    assert state.player.hidden and state.lives == 2 and not state.rebuilds
    assert 0 <= state.death_burst.origin[1] - state.camera.cam_y < 240  # on screen


def test_pit_burst_point_is_the_hop_above_the_trigger(tmp_path: Path) -> None:
    """Known answer: 50 hop moves of -6.0 + 0.125 n -> 140.625 px above the trigger feet."""
    state = _fall(tmp_path)
    for _ in range(80):
        state.tick(Input())
        if state.death_burst is not None:
            break
    assert state.death_burst is not None
    expected = H * 16 - 140.625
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
