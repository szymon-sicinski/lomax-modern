"""MAP-04: save data <-> game state (roadmap 57 slice 4a).  Synthetic worlds only."""

from __future__ import annotations

from dataclasses import fields, replace
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state, sequence
from lomax_modern.engine.progress import CarriedState, Progress
from lomax_modern.engine.savestate import (
    capture,
    progress_from_save,
    restore,
    restore_after_game_over,
)
from lomax_modern.engine.sequence import carry_across_section
from lomax_modern.engine.sound import LOOP_HELMET
from lomax_modern.save import SaveData, load_save, write_save
from tests.unit.test_sequence import _old_state, _world

CAP = (5, 1)
CARRIED = tuple(f.name for f in fields(CarriedState))


def _fresh(tmp_path: Path, name: str = "B.WLD"):
    return new_game_state(load_level(_world(tmp_path, name, 53)))


def _carried(state) -> dict:
    return {name: getattr(state, name) for name in (*CARRIED, "bonus_flag", "helmet_flying")}


@pytest.mark.parametrize("in_flight", [False, True])
def test_capture_then_restore_is_the_section_carry(tmp_path: Path, in_flight: bool) -> None:
    old = _old_state(tmp_path)
    old.bonus_flag = True
    if in_flight:
        old.helmet, old.helmet_flying = False, True
    expected = _fresh(tmp_path)
    carry_across_section(old, expected)

    restored = _fresh(tmp_path, "C.WLD")
    restore(capture(None, old, 0, CAP), restored)

    assert _carried(restored) == _carried(expected)
    assert restored.weapon_counts == [0, 3, 0, 0, 0, 0]
    assert restored.helmet and not restored.bonus_flag


def test_capture_leaves_the_finished_state_alone(tmp_path: Path) -> None:
    old = _old_state(tmp_path)
    old.bonus_flag, old.helmet, old.helmet_flying = True, False, True
    before = (_carried(old), list(old.sounds), old.projectile)
    saved = capture(None, old, 0, CAP)
    assert (_carried(old), list(old.sounds), old.projectile) == before
    assert saved.helmet
    assert all(e.key != LOOP_HELMET for e in old.sounds)


def test_capture_of_the_handed_over_state_is_the_same(tmp_path: Path) -> None:
    old = _old_state(tmp_path)
    old.helmet, old.helmet_flying = False, True
    new = _fresh(tmp_path)
    carry_across_section(old, new)
    assert capture(None, new, 2, CAP) == capture(None, old, 2, CAP)


def test_capture_values(tmp_path: Path) -> None:
    old = _old_state(tmp_path)
    old.freed_lemmings = 49
    assert capture(None, old, 0, CAP) == SaveData(
        lives=2,
        coins=37,
        freed_lemmings=49,
        helmet=True,
        spare_helmet=True,
        weapon_select=4,
        weapon_counts=(0, 3, 0, 0, 0, 0),
        furthest_section=1,
    )


@pytest.mark.parametrize("cursor", range(5))
def test_game_over_keeps_the_bonus_cursor(tmp_path: Path, cursor: int) -> None:
    state = _fresh(tmp_path)
    restore_after_game_over(SaveData(bonus_cursor=cursor), state, 3)
    assert state.bonus_cursor == cursor


def test_restored_weapon_counts_are_not_shared(tmp_path: Path) -> None:
    saved = SaveData(weapon_counts=(1, 0, 0, 0, 0, 0))
    state = _fresh(tmp_path)
    restore(saved, state)
    state.weapon_counts[0] = 9
    assert saved.weapon_counts == (1, 0, 0, 0, 0, 0)


def test_a_replay_overwrites_the_carried_state_and_keeps_the_mark(tmp_path: Path) -> None:
    saved = SaveData(lives=9, coins=80, weapon_counts=(5, 5, 5, 5, 5, 5), furthest_section=4)
    old = _old_state(tmp_path)
    old.helmet, old.spare_helmet = False, False
    again = capture(saved, old, 1, CAP)
    assert again == replace(
        SaveData(),
        lives=2,
        coins=37,
        freed_lemmings=12,
        weapon_select=4,
        weapon_counts=(0, 3, 0, 0, 0, 0),
        furthest_section=4,
    )


@pytest.mark.parametrize(
    ("section", "furthest"),
    [(0, 2), (2, 3), (5, 5)],  # replay, newest, last modelled
)
def test_capture_raises_the_mark(tmp_path: Path, section: int, furthest: int) -> None:
    state = _old_state(tmp_path)
    assert capture(SaveData(furthest_section=2), state, section, CAP).furthest_section == furthest


def test_capture_takes_the_given_cap(tmp_path: Path) -> None:
    assert capture(None, _old_state(tmp_path), 3, (1, 0)).furthest_section == 1


def test_capture_reads_the_cap_at_call_time(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", (1, 0))
    assert capture(None, _old_state(tmp_path), 3).furthest_section == 1


@pytest.mark.parametrize(("saved_lives", "lives"), [(0, 3), (1, 3), (3, 3), (5, 5)])
def test_game_over_tops_up_the_lives(tmp_path: Path, saved_lives: int, lives: int) -> None:
    saved = SaveData(
        lives=saved_lives,
        coins=11,
        freed_lemmings=7,
        helmet=True,
        spare_helmet=True,
        weapon_select=2,
        weapon_counts=(0, 0, 4, 0, 0, 0),
    )
    state = _fresh(tmp_path)
    restore_after_game_over(saved, state, 3)
    assert state.lives == lives
    assert (state.coins, state.freed_lemmings) == (11, 7)
    assert state.helmet and state.spare_helmet and not state.game_over
    assert state.weapon_select == 2 and state.weapon_counts == [0, 0, 4, 0, 0, 0]
    assert saved.lives == saved_lives


def test_game_over_uses_the_given_starting_number(tmp_path: Path) -> None:
    state = _fresh(tmp_path)
    restore_after_game_over(SaveData(lives=1), state, 6)
    assert state.lives == 6


def test_progress_from_save() -> None:
    saved = SaveData(lives=4, coins=9, furthest_section=3)
    assert progress_from_save(saved, CAP) == Progress(
        furthest=3, carried=CarriedState(lives=4, coins=9)
    )
    assert progress_from_save(None, CAP) == Progress()


def test_a_too_far_save_is_clamped_in_memory_only(tmp_path: Path) -> None:
    path, game = tmp_path / "data" / "save.json", tmp_path / "game"
    game.mkdir()
    write_save(path, SaveData(furthest_section=17), game)
    content = path.read_bytes()

    saved, notice = load_save(path, game)
    assert notice is None
    assert progress_from_save(saved, CAP).furthest == 5
    assert saved.furthest_section == 17
    assert path.read_bytes() == content
    # A later finish in this build does not lower the mark either (R9).
    assert capture(saved, _old_state(tmp_path), 0, CAP).furthest_section == 17
