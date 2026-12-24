"""BON-B1: the waiting bonus and its cursor (roadmap 58 slice B1).  Synthetic data only."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine.bonus import (
    BonusState,
    clear_pending,
    earn,
    new_game,
    take,
)
from lomax_modern.engine.progress import CarriedState
from lomax_modern.engine.savestate import capture, progress_from_save, restore
from lomax_modern.engine.sequence import carry_across_exit, carry_across_section
from lomax_modern.save import SaveData
from tests.unit.test_savestate import CAP, _fresh
from tests.unit.test_sequence import _old_state


def test_the_fiftieth_lemming_sets_pending_and_restarts_the_counter() -> None:
    assert earn(48, False) == (49, False)
    assert earn(49, False) == (0, True)
    assert earn(0, True) == (1, True)  # the 51st


def test_two_fifties_before_the_section_end_are_one_bonus() -> None:
    freed, pending = 0, False
    for _ in range(100):
        freed, pending = earn(freed, pending)
    level, after = take(BonusState(pending, cursor=2))
    assert (freed, level) == (0, 2)
    assert take(after) == (None, BonusState(False, 3))


@pytest.mark.parametrize("cursor", range(5))
def test_take_plays_the_cursor_level_and_advances_it(cursor: int) -> None:
    assert take(BonusState(True, cursor)) == (cursor, BonusState(False, (cursor + 1) % 5))


def test_five_takes_and_one_more_visit_every_level_and_wrap() -> None:
    bonus, levels = new_game(), []
    for _ in range(6):
        level, bonus = take(replace(bonus, pending=True))
        levels.append(level)
    assert levels == [0, 1, 2, 3, 4, 0]


def test_take_with_nothing_pending_changes_nothing() -> None:
    assert take(BonusState(False, 4)) == (None, BonusState(False, 4))


def test_game_over_loses_the_pending_bonus_but_not_the_cursor() -> None:
    assert clear_pending(BonusState(True, 3)) == BonusState(False, 3)


def test_a_new_game_has_nothing_pending_and_cursor_zero() -> None:
    assert new_game() == BonusState(False, 0)
    assert CarriedState().bonus_cursor == 0


@pytest.mark.parametrize(
    ("carry", "flag_after"), [(carry_across_section, False), (carry_across_exit, True)]
)
def test_the_cursor_crosses_a_hand_over(tmp_path: Path, carry, flag_after: bool) -> None:
    old = _old_state(tmp_path)
    old.bonus_cursor, old.bonus_flag = 3, True
    new = _fresh(tmp_path)
    carry(old, new)
    assert (new.bonus_cursor, new.bonus_flag) == (3, flag_after)


def test_the_cursor_is_not_saved_yet(tmp_path: Path) -> None:
    # BON-B2 adds the save field; until then a capture drops it and a restore starts at 0.
    old = _old_state(tmp_path)
    old.bonus_cursor = 3
    saved = capture(None, old, 0, CAP)
    assert isinstance(saved, SaveData) and not hasattr(saved, "bonus_cursor")
    assert progress_from_save(saved, CAP).carried.bonus_cursor == 0
    new = _fresh(tmp_path)
    restore(saved, new)
    assert new.bonus_cursor == 0
