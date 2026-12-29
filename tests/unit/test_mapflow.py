"""MAP-09: the map <-> section loop, with a scripted map and section runner (no SDL)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.audio import SoundMixer
from lomax_modern.engine import progress as rules
from lomax_modern.engine import sequence
from lomax_modern.engine.mapflow import run_map_flow
from lomax_modern.engine.savesession import SaveSession, SectionResult
from lomax_modern.save import SaveData

CAP = (3, 1)


def test_stop_loops_halts_only_the_looping_voices() -> None:
    halted: list[int] = []
    mixer = SoundMixer.__new__(SoundMixer)
    mixer.backend = SimpleNamespace(halt=halted.append)
    mixer._voices = {2: [0, 1, 1], 5: [1, 1, 1]}
    mixer._loops = {"helmet": 5}
    mixer.stop_loops()
    assert halted == [5] and list(mixer._voices) == [2] and not mixer._loops


@pytest.fixture(autouse=True)
def _cap(monkeypatch) -> None:
    monkeypatch.setattr(sequence, "MODELLED_THROUGH", CAP)


def _flow(tmp_path: Path, choices, results, data: SaveData | None = None):
    """Run the loop: what the map was shown, where its miniature stood, what was played."""
    session = SaveSession(tmp_path / "save.json", tmp_path / "game", data)
    shown: list[tuple[rules.Progress, rules.MapEvent, int]] = []
    played: list[int] = []
    choices, results = list(choices), list(results)

    def show_map(progress, event):
        shown.append((progress, event, rules.initial_selection(progress, event)))
        return choices.pop(0)

    def play_section(section):
        played.append(section)
        result, after = results.pop(0)
        if after is not None:  # what the session holds once the Finish has written
            session.data = after
        return result

    run_map_flow(session, show_map, play_section)
    assert not choices and not results
    return shown, played


@pytest.mark.parametrize(
    ("result", "after", "outcome", "selected", "furthest"),
    [
        (SectionResult.FINISHED, SaveData(furthest_section=2), rules.Outcome.FINISHED, 2, 2),
        (SectionResult.GAME_OVER, None, rules.Outcome.LOST, 1, 2),
        (SectionResult.LEFT_TO_MAP, None, rules.Outcome.LEFT, 1, 2),
    ],
)
def test_each_result_leads_back_to_the_map(
    tmp_path, result, after, outcome, selected, furthest
) -> None:
    before = SaveData(furthest_section=1 if after else 2)
    shown, played = _flow(tmp_path, [1, None], [(result, after)], before)
    assert played == [1]
    progress, event, miniature = shown[1]
    assert (event.outcome, event.section) == (outcome, 1)
    assert miniature == selected
    assert progress.furthest == furthest


def test_the_first_map_is_the_start_on_the_newest_section(tmp_path) -> None:
    shown, played = _flow(tmp_path, [None], [], SaveData(furthest_section=2))
    progress, event, miniature = shown[0]
    assert event.outcome is rules.Outcome.START and event.section is None
    assert (progress.furthest, miniature, played) == (2, 2, [])


def test_quit_leaves_without_another_map(tmp_path) -> None:
    shown, played = _flow(tmp_path, [0], [(SectionResult.QUIT, None)])
    assert len(shown) == 1 and played == [0]


def test_the_last_section_returns_to_itself_with_right_inactive(tmp_path) -> None:
    done = SaveData(furthest_section=3)
    shown, _ = _flow(tmp_path, [3, None], [(SectionResult.FINISHED, done)], done)
    progress, _event, miniature = shown[1]
    assert miniature == 3
    assert rules.step_right(miniature, progress) == 3


def test_a_mark_beyond_the_modelled_sections_is_clamped_in_memory(tmp_path) -> None:
    data = SaveData(furthest_section=12)
    shown, _ = _flow(tmp_path, [None], [], data)
    assert shown[0][0].furthest == 3
    assert data.furthest_section == 12
    assert not (tmp_path / "save.json").exists()


@pytest.mark.parametrize(
    ("result", "last", "bonus", "opened"),
    [
        (SectionResult.FINISHED, True, None, "title map title map"),
        (SectionResult.FINISHED, False, None, "title map map"),
        (SectionResult.GAME_OVER, False, None, "title map map"),
        (SectionResult.LEFT_TO_MAP, False, None, "title map map"),
        (SectionResult.FINISHED, True, "played", "title map title map"),
        (SectionResult.FINISHED, True, "left by esc", "title map map"),
        (SectionResult.FINISHED, False, "played", "title map map"),
    ],
)
def test_the_title_comes_first_and_again_after_the_last_section(
    tmp_path, result, last, bonus, opened
) -> None:
    """TTL-T4 (Q16, Q20)."""
    session = SaveSession(tmp_path / "save.json", tmp_path / "game", SaveData(furthest_section=3))
    session.finish_bonus = lambda carried: None
    screens: list[str] = []
    events: list[rules.Outcome] = []
    choices = [3, None]

    def show_title() -> bool:
        screens.append("title")
        return True

    def show_map(progress, event):
        screens.append("map")
        events.append(event.outcome)
        return choices.pop(0)

    def play_section(section):
        session.last_section = last
        session.bonus = None if bonus is None else 0
        return result

    def play_bonus(sublevel, carried):
        return SectionResult.LEFT_TO_MAP if bonus == "left by esc" else carried

    run_map_flow(
        session, show_map, play_section, play_bonus=play_bonus, show_title=show_title
    )
    assert " ".join(screens) == opened
    # the map after a title opens as at a start
    assert (events[-1] is rules.Outcome.START) == (screens[-2] == "title")


def test_quit_on_the_title_shows_no_map(tmp_path) -> None:
    session = SaveSession(tmp_path / "save.json", tmp_path / "game")

    def never(*_args):
        raise AssertionError("no map and no section after Quit")

    run_map_flow(session, never, never, show_title=lambda: False)
