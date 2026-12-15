"""DBG-1: the engine side of the QA debug options (synthetic levels only).

Off by default; ``lives`` never decreases, ``helmet`` / ``spare`` / ``weapons`` are applied at every
level start (the first load and every death rebuild), and the weapon table cannot drift from the
engine's own weapon tables.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level
from lomax_modern.engine import debug as dbg
from lomax_modern.engine.debug import (
    NO_DEBUG,
    WEAPON_GRANTS,
    DebugOptions,
    give_all_weapons,
    title_suffix,
)
from lomax_modern.engine.hits import ONE_TIME_WEAPON_SLOT
from lomax_modern.engine.hud import WEAPON_CLIPS
from lomax_modern.engine.sequence import LevelCursor, build_next_state
from lomax_modern.engine.state import GameState, capture, restore
from tests.unit.test_contact import FLOOR_Y, _enemy, _park, _state, _tick_n
from tests.unit.test_pit_death import finish_death
from tests.unit.test_sequence import _old_state, _table, _world


def _dying(tmp_path: Path, debug: DebugOptions, lives: int = 3) -> GameState:
    state = _state(tmp_path)
    state.debug = debug
    state.lives = lives
    e = _enemy(state, int(state.player.centre_x) + 6)
    state.tick(Input())  # the hit
    assert state.death_timer == 300
    _park(e, 300, FLOOR_Y)
    return state


def test_default_options_are_all_off_and_frozen() -> None:
    assert NO_DEBUG == DebugOptions(False, False, False, False)
    assert not NO_DEBUG.any()
    assert NO_DEBUG.names() == ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        NO_DEBUG.lives = True  # type: ignore[misc]


def test_a_new_state_has_no_debug_options(tmp_path: Path) -> None:
    assert _state(tmp_path).debug == NO_DEBUG


def test_names_and_title_suffix_list_only_the_active_options_in_a_fixed_order() -> None:
    both = DebugOptions(weapons=True, lives=True)
    assert both.names() == ("lives", "weapons")
    assert title_suffix(both) == " [DEBUG: lives weapons]"
    assert title_suffix(DebugOptions(True, True, True, True)) == (
        " [DEBUG: lives helmet spare weapons]"
    )
    assert title_suffix(NO_DEBUG) == ""


def test_without_the_option_a_death_costs_a_life(tmp_path: Path) -> None:
    state = _dying(tmp_path, NO_DEBUG)
    _tick_n(state, 214)
    assert state.lives == 2


def test_debug_lives_keeps_the_count_across_a_contact_death(tmp_path: Path) -> None:
    state = _dying(tmp_path, DebugOptions(lives=True))
    _tick_n(state, 214)
    assert state.lives == 3 and not state.game_over
    assert not state.player.hidden  # the death still played and the hero respawned
    assert len(state.rebuilds) == 1
    assert any("life lost" in e and "debug: lives kept" in e for e in state.events)


def test_debug_lives_has_no_game_over_at_the_last_life(tmp_path: Path) -> None:
    state = _dying(tmp_path, DebugOptions(lives=True), lives=1)
    _tick_n(state, 400)
    assert state.lives == 1 and not state.game_over
    assert not state.player.hidden


def test_debug_lives_covers_the_pit_death(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.debug = DebugOptions(lives=True)
    state.lives = 1
    state.player.y = float(state.level.height_px)
    state._check_fail()
    finish_death(state)  # FIX-T: the pit starts the death sequence; play it to the respawn
    assert state.lives == 1 and not state.game_over
    assert len(state.rebuilds) == 1


def test_debug_lives_still_lets_a_pickup_add_a_life(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.debug = DebugOptions(lives=True)
    state._add_coins(100)
    assert state.lives == 4


@pytest.mark.parametrize("kind", ["contact", "pit"])
def test_helmet_and_spare_are_back_after_a_death_rebuild(
    tmp_path: Path, kind: str
) -> None:
    debug = DebugOptions(helmet=True, spare=True)
    if kind == "contact":
        state = _dying(tmp_path, debug)
        assert not state.helmet  # the fatal hit took it
        _tick_n(state, 214)
    else:
        state = _state(tmp_path)
        state.debug = debug
        state.player.y = float(state.level.height_px)
        state._check_fail()
        finish_death(state)
    assert state.helmet and state.spare_helmet
    assert state.lives == 2  # the other options are untouched


def test_each_option_only_applies_itself(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.debug = DebugOptions(helmet=True)
    state.apply_debug_start()
    assert state.helmet and not state.spare_helmet and state.weapon_counts == [0] * 6
    state = _state(tmp_path)
    state.debug = DebugOptions(spare=True)
    state.apply_debug_start()
    assert state.spare_helmet and not state.helmet


def test_no_options_changes_nothing_at_a_rebuild(tmp_path: Path) -> None:
    state = _state(tmp_path)
    before = (
        state.helmet,
        state.spare_helmet,
        list(state.weapon_counts),
        state.weapon_select,
    )
    state.apply_debug_start()
    assert (
        state.helmet,
        state.spare_helmet,
        state.weapon_counts,
        state.weapon_select,
    ) == before


def test_weapons_fill_every_count_and_select_the_first(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.debug = DebugOptions(weapons=True)
    state.apply_debug_start()
    assert all(count > 0 for count in state.weapon_counts)
    assert state.weapon_select == WEAPON_GRANTS[0][0]


def test_weapons_survive_a_death_rebuild(tmp_path: Path) -> None:
    state = _dying(tmp_path, DebugOptions(weapons=True))
    state.weapon_counts = [0] * 6
    _tick_n(state, 214)
    assert all(count > 0 for count in state.weapon_counts)


# --- the weapon table cannot drift ------------------------------------------------------------


def test_give_all_weapons_covers_every_slot_of_the_engines_weapon_tables(
    tmp_path: Path,
) -> None:
    """Fails when a weapon exists in the engine (HUD clip, pot pickup slot, count list) but
    ``WEAPON_GRANTS`` does not name its slot: the weapon cards S0-19/S0-20 add theirs there."""
    granted = {slot for slot, _name, _count in WEAPON_GRANTS}
    assert granted == set(range(len(WEAPON_CLIPS)))
    assert set(ONE_TIME_WEAPON_SLOT.values()) <= granted
    state = _state(tmp_path)
    assert granted == set(range(len(state.weapon_counts)))
    give_all_weapons(state)
    assert all(count > 0 for count in state.weapon_counts)


def test_the_weapon_drift_check_notices_a_new_engine_weapon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    state.weapon_counts.append(0)  # an engine that grew a seventh weapon
    granted = {slot for slot, _name, _count in dbg.WEAPON_GRANTS}
    assert granted != set(range(len(state.weapon_counts)))


def test_grant_names_are_unique_and_counts_are_displayable() -> None:
    names = [name for _slot, name, _count in WEAPON_GRANTS]
    assert len(set(names)) == len(names)
    assert all(
        0 < count < 100 for _slot, _name, count in WEAPON_GRANTS
    )  # HUD shows count mod 100


# --- snapshots ---------------------------------------------------------------------------------


def test_a_restored_snapshot_keeps_the_sessions_options(tmp_path: Path) -> None:
    state = _state(tmp_path)
    snap = capture(state)
    state.debug = DebugOptions(lives=True, helmet=True)
    restore(state, snap)
    assert state.debug == DebugOptions(lives=True, helmet=True)
    assert "debug" not in snap.to_dict()


# --- the sub-level swap (S0-02) is a level start too ----------------------------------------------


def _swap(tmp_path: Path, debug: DebugOptions) -> tuple[GameState, GameState]:
    old = _old_state(tmp_path)
    old.requested_view_w = 320
    old.debug = debug
    old.helmet = old.spare_helmet = False
    old.weapon_select, old.weapon_counts = 1, [0] * 6
    paths = {1: _world(tmp_path, "N.WLD", 53)}
    cursor = LevelCursor(_table(2), 0, 0, lambda r: paths[r.sublevel])
    _level, new, _resolved = build_next_state(
        old, cursor, lambda path, r: load_level(path)
    )
    return old, new


def test_the_sublevel_swap_keeps_the_options_and_applies_them(tmp_path: Path) -> None:
    debug = DebugOptions(lives=True, helmet=True, spare=True, weapons=True)
    _old, new = _swap(tmp_path, debug)
    assert new.debug == debug
    assert new.helmet and new.spare_helmet
    assert all(count > 0 for count in new.weapon_counts)
    lives = new.lives
    new._take_life()
    assert new.lives == lives  # infinite lives survives the swap


def test_the_sublevel_swap_without_options_changes_nothing(tmp_path: Path) -> None:
    old, new = _swap(tmp_path, NO_DEBUG)
    assert new.debug == NO_DEBUG
    assert (new.helmet, new.spare_helmet, new.weapon_counts) == (False, False, [0] * 6)
    new._take_life()
    assert new.lives == old.lives - 1
