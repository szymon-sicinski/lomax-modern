"""MAP-02: the pure progress model (roadmap 57 slice 2).  Synthetic data only."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import FrozenInstanceError, fields
from pathlib import Path

import pytest

from lomax_modern.engine import entities, progress, sequence
from lomax_modern.engine.progress import (
    CarriedState,
    MapEvent,
    Outcome,
    Progress,
    finish_section,
    initial_selection,
    step_left,
    step_right,
    top_up_lives,
    unlocked_through,
)
from lomax_modern.engine.state import GameState

CAP = (5, 0)
ENDED = CarriedState(
    lives=7,
    coins=42,
    freed_lemmings=3,
    helmet=True,
    spare_helmet=True,
    weapon_select=4,
    weapon_counts=(1, 2, 3, 4, 5, 6),
)


def test_carried_fields_are_what_carry_across_section_carries():
    class Recorder:
        def __init__(self) -> None:
            self.written: set[str] = set()

        def __setattr__(self, name: str, value: object) -> None:
            if name != "written":
                self.written.add(name)
            object.__setattr__(self, name, value)

        def _return_helmet(self) -> None:
            pass

    class Old:
        weapon_counts = [0] * 6

        def __getattr__(self, name: str) -> int:
            return 0

    new = Recorder()
    sequence.carry_across_section(Old(), new)
    # Not saved: the bonus flag is cleared at a section hand-over, a helmet in flight goes back
    # to the head, and the HUD flash timer is no part of the save (roadmap 57, Q20 / D6).
    not_saved = {"bonus_flag", "helmet_flying", "flash_timer"}
    assert new.written - not_saved == {f.name for f in fields(CarriedState)}


def test_new_game_defaults_match_a_fresh_game_state():
    fresh = CarriedState()
    state_fields = GameState.__dataclass_fields__
    for f in fields(CarriedState):
        spec = state_fields[f.name]
        default = spec.default if f.name != "weapon_counts" else tuple(spec.default_factory())
        assert getattr(fresh, f.name) == default, f.name
    assert Progress() == Progress(furthest=0, carried=fresh)


def test_models_are_immutable_plain_data():
    counts = [1, 0, 0, 0, 0, 0]
    carried = CarriedState(weapon_counts=counts)
    counts[0] = 9
    assert carried.weapon_counts == (1, 0, 0, 0, 0, 0)
    with pytest.raises(FrozenInstanceError):
        carried.lives = 9
    with pytest.raises(FrozenInstanceError):
        Progress().furthest = 3


@pytest.mark.parametrize(
    ("furthest", "cap", "expected"),
    [
        (0, CAP, 0),
        (3, CAP, 3),
        (5, CAP, 5),
        (9, CAP, 5),
        (4, (0, 2), 0),
        (4, (5, 1), 4),
        (6, (5, 1), 5),
    ],
)
def test_unlocked_through(furthest, cap, expected):
    assert unlocked_through(Progress(furthest=furthest), cap) == expected


@pytest.mark.parametrize(("constant", "expected"), [((0, 2), 0), ((2, 1), 2), ((5, 1), 5)])
def test_unlocked_through_follows_the_constant(monkeypatch, constant, expected):
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", constant)
    assert unlocked_through(Progress(furthest=99)) == expected


@pytest.mark.parametrize(
    ("selected", "furthest", "cap", "left", "right"),
    [
        (0, 0, CAP, 0, 0),
        (0, 3, CAP, 0, 1),
        (2, 3, CAP, 1, 3),
        (3, 3, CAP, 2, 3),
        (5, 9, CAP, 4, 5),
        (0, 4, (0, 2), 0, 0),
        (4, 9, (5, 1), 3, 5),
        (5, 9, (5, 1), 4, 5),
    ],
)
def test_navigation(selected, furthest, cap, left, right):
    reached = Progress(furthest=furthest)
    assert step_left(selected, reached, cap) == left
    assert step_right(selected, reached, cap) == right


@pytest.mark.parametrize(("constant", "right"), [((0, 2), 0), ((5, 1), 1)])
def test_navigation_follows_the_constant(monkeypatch, constant, right):
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", constant)
    assert step_right(0, Progress(furthest=5)) == right
    assert step_left(1, Progress(furthest=5)) == 0


@pytest.mark.parametrize(
    ("furthest", "section", "cap", "expected"),
    [
        (0, 0, CAP, 1),
        (2, 2, CAP, 3),
        (4, 1, CAP, 4),  # a replay never lowers the mark
        (5, 0, CAP, 5),
        (4, 4, CAP, 5),
        (5, 5, CAP, 5),  # the last modelled section unlocks nothing
        (0, 0, (0, 2), 0),
        (5, 5, (5, 1), 5),
        (3, 1, (0, 2), 3),  # a mark beyond the build's cap is kept, not clamped down
    ],
)
def test_finish_section(furthest, section, cap, expected):
    before = Progress(furthest=furthest, carried=CarriedState(lives=1, coins=99))
    after = finish_section(before, section, ENDED, cap)
    assert after == Progress(furthest=expected, carried=ENDED)  # replays save too (Q7)
    assert before == Progress(furthest=furthest, carried=CarriedState(lives=1, coins=99))


@pytest.mark.parametrize(("constant", "expected"), [((0, 2), 0), ((5, 1), 3)])
def test_finish_section_follows_the_constant(monkeypatch, constant, expected):
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", constant)
    assert finish_section(Progress(), 2, ENDED).furthest == expected


@pytest.mark.parametrize(
    ("lives", "starting", "expected"),
    [(0, 3, 3), (1, 3, 3), (3, 3, 3), (9, 3, 9), (2, 5, 5)],
)
def test_top_up_lives(lives, starting, expected):
    state = CarriedState(lives=lives, coins=11, weapon_counts=(1, 0, 0, 0, 0, 0))
    topped = top_up_lives(state, starting)
    assert topped == CarriedState(lives=expected, coins=11, weapon_counts=(1, 0, 0, 0, 0, 0))
    assert state.lives == lives


def test_starting_lives_come_from_the_engine_constant(monkeypatch):
    monkeypatch.setattr(entities, "STARTING_LIVES", 8)
    assert top_up_lives(CarriedState(lives=1)).lives == 8
    assert CarriedState().lives == 8


@pytest.mark.parametrize(
    ("furthest", "event", "cap", "expected"),
    [
        (0, MapEvent(Outcome.START), CAP, 0),
        (3, MapEvent(Outcome.START), CAP, 3),
        (9, MapEvent(Outcome.START), CAP, 5),
        (4, MapEvent(Outcome.START), (0, 2), 0),
        (9, MapEvent(Outcome.START), (5, 1), 5),
        (3, MapEvent(Outcome.FINISHED, 2), CAP, 3),
        (4, MapEvent(Outcome.FINISHED, 1), CAP, 2),  # after a replay: the next one, not newest
        (5, MapEvent(Outcome.FINISHED, 5), CAP, 5),
        (0, MapEvent(Outcome.FINISHED, 0), (0, 2), 0),
        (3, MapEvent(Outcome.LOST, 1), CAP, 1),
        (3, MapEvent(Outcome.LOST, 3), CAP, 3),
        (3, MapEvent(Outcome.LEFT, 0), CAP, 0),
        (3, MapEvent(Outcome.LEFT, 2), CAP, 2),
    ],
)
def test_initial_selection(furthest, event, cap, expected):
    assert initial_selection(Progress(furthest=furthest), event, cap) == expected


def test_initial_selection_follows_the_constant(monkeypatch):
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", (0, 2))
    assert initial_selection(Progress(furthest=4), MapEvent(Outcome.START)) == 0


@pytest.mark.parametrize("outcome", [Outcome.FINISHED, Outcome.LOST, Outcome.LEFT])
def test_an_event_after_play_needs_its_section(outcome):
    with pytest.raises(ValueError):
        MapEvent(outcome)


def test_importing_the_module_loads_no_sdl():
    src = Path(progress.__file__).resolve().parents[2]
    code = (
        f"import sys; sys.path.insert(0, {str(src)!r}); "
        "import lomax_modern.engine.progress; "
        "print([m for m in sys.modules if 'sdl' in m.lower() or 'pygame' in m.lower()])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert out.strip() == "[]"
