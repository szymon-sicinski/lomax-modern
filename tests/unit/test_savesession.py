"""MAP-05: the save wired into the level chain.  Synthetic worlds and a tmp save file only."""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input, savesession
from lomax_modern.engine import sequence as seq_mod
from lomax_modern.engine.debug import DebugOptions
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.savesession import (
    GAME_OVER_HOLD_TICKS,
    SaveSession,
    SectionResult,
)
from lomax_modern.engine.sequence import EXIT_RUN_TICKS
from lomax_modern.save import SaveData, load_save, write_save
from tests.unit.test_sections_chain import CARRY, COUNTS, UP, _chain, _lift_script
from tests.unit.test_sequence import _two_level_cursor

IDLE = Input()
SAVED = SaveData(
    lives=7,
    coins=11,
    freed_lemmings=5,
    helmet=True,
    spare_helmet=True,
    weapon_select=2,
    weapon_counts=(0, 1, 2, 0, 0, 0),
)


@pytest.fixture
def writes(monkeypatch) -> list[SaveData]:
    """Every save write of the session, which still reaches the file."""
    seen: list[SaveData] = []

    def spy(path, data, game_dir):
        seen.append(data)
        write_save(path, data, game_dir)

    monkeypatch.setattr(savesession, "write_save", spy)
    return seen


@pytest.fixture
def cap(monkeypatch) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (1, 0))  # the synthetic default


def _session(tmp_path: Path, data: SaveData | None = None) -> SaveSession:
    game = tmp_path / "game"
    game.mkdir(exist_ok=True)
    return SaveSession(tmp_path / "data" / "save.json", game, data)


def _run(tmp_path: Path, cursor, paths, script, session, *, start=(0, 1), **kwargs):
    kwargs.setdefault("max_ticks", 450)
    kwargs.setdefault("stop_on_end", False)
    return run_slice(
        tmp_path,
        world_path=paths[start],
        script=script,
        cursor=cursor,
        entry=False,
        save_session=session,
        **kwargs,
    )


def _pit_script(seen: list):
    """One life left, the hero below the plane: a pit death that ends in game over."""

    def script(tick, state):
        seen.append(state)
        if tick == 0:
            state.lives = 1
            state.player.y = state.level.height_px
        return IDLE

    return script


# --- the Finish ---------------------------------------------------------------------------------


def test_a_finish_writes_once_and_returns_to_the_caller(
    tmp_path: Path, monkeypatch, cap, writes
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path)
    seen: list = []
    report, _ = _run(tmp_path, cursor, paths, _lift_script(seen), session)

    assert session.result is SectionResult.FINISHED and session.error is None
    assert len(writes) == 1
    assert report.ticks < 450 and {s.level.name for s in seen} == {"S0M1"}  # no hand-over
    assert (cursor.section, cursor.sublevel) == (0, 1)
    data, notice = load_save(session.path, session.game_dir)
    assert notice is None and data == writes[0] == session.data
    assert (data.lives, data.coins, data.freed_lemmings) == (2, 37, 12)
    assert data.helmet and data.spare_helmet and data.weapon_counts == tuple(COUNTS)
    assert data.furthest_section == 1


def test_the_last_section_saves_once_and_leaves_the_dialog_to_the_caller(
    tmp_path: Path, monkeypatch, writes
) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (0, 1))
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path)
    over: list[bool] = []
    script = _lift_script([], bonus=False)  # with one waiting: tests/unit/test_bonus_flow.py

    def watching(tick, state):
        over.append(state.level_over)
        return script(tick, state)

    report, _ = _run(tmp_path, cursor, paths, watching, session)

    assert report.ticks == 450 and over[-1]  # play goes on for the End-of-demo dialog
    assert session.result is SectionResult.FINISHED and len(writes) == 1
    assert writes[0].furthest_section == 0  # nothing beyond the modelled sections


def test_a_replay_overwrites_the_carried_state_and_keeps_the_mark(
    tmp_path: Path, monkeypatch, cap, writes
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path, SaveData(lives=9, coins=80, furthest_section=4))
    _run(tmp_path, cursor, paths, _lift_script([]), session)

    assert writes[0].furthest_section == 4  # never lowered, also beyond the cap
    assert (writes[0].lives, writes[0].coins) == (CARRY["lives"], CARRY["coins"])


def test_a_failed_write_is_reported_and_does_not_stop_the_game(
    tmp_path: Path, monkeypatch, cap
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    game = tmp_path / "game"
    game.mkdir()
    session = SaveSession(game / "save.json", game)
    report, _ = _run(tmp_path, cursor, paths, _lift_script([]), session)

    assert session.result is SectionResult.FINISHED and session.data is not None
    assert "inside the game folder" in session.error
    assert f"save: {session.error}" in report.events
    assert not list(game.iterdir())


# --- nothing else writes ------------------------------------------------------------------------


def test_an_exit_between_sub_levels_and_a_quit_write_nothing(
    tmp_path: Path, monkeypatch, writes
) -> None:
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch)
    session = _session(tmp_path)
    seen: list = []

    def script(tick, state):
        seen.append(state.level.name)
        if tick == 0:
            p = state.player
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        return IDLE

    _run(
        tmp_path, cursor, paths, script, session, start=0, max_ticks=EXIT_RUN_TICKS + 20
    )

    assert seen[-1] == "L1"  # the hop inside the section still happens
    assert session.result is SectionResult.QUIT
    assert not writes and not session.path.exists()


def test_an_exit_at_the_cap_is_finished_without_a_write(
    tmp_path: Path, monkeypatch, writes
) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (0, 0))
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch)
    session = _session(tmp_path)

    def script(tick, state):
        if tick == 0:
            p = state.player
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        return IDLE

    _run(tmp_path, cursor, paths, script, session, start=0, max_ticks=200)

    assert session.result is SectionResult.FINISHED and not writes


def test_closing_the_window_keeps_the_quit_result_and_the_file(
    tmp_path: Path, monkeypatch, cap, writes
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path)
    session.result = SectionResult.FINISHED  # the run before

    def close(tick, frame):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        _run(tmp_path, cursor, paths, _lift_script([]), session, on_frame=close)

    assert session.result is SectionResult.QUIT and not writes


@pytest.mark.parametrize("stop_on_end", [False, True])
def test_game_over_ends_the_run_after_the_hold_and_writes_nothing(
    tmp_path: Path, monkeypatch, cap, writes, stop_on_end
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path, SAVED)
    seen: list = []
    report, _ = _run(
        tmp_path,
        cursor,
        paths,
        _pit_script(seen),
        session,
        max_ticks=1000,
        stop_on_end=stop_on_end,
    )

    assert session.result is SectionResult.GAME_OVER and report.game_over
    over_at = int(next(e for e in report.events if e.startswith("game over")).split()[-1])
    assert report.ticks == over_at + 1 + GAME_OVER_HOLD_TICKS  # events count from tick 0
    assert not writes and not session.path.exists() and session.data == SAVED


# --- entering a section -------------------------------------------------------------------------


def _first_state(tmp_path: Path, cursor, paths, session):
    seen: list = []

    def script(tick, state):
        if not seen:
            seen.append(
                (state.lives, state.coins, state.freed_lemmings, state.helmet,
                 state.spare_helmet, state.weapon_select, list(state.weapon_counts))
            )
        return IDLE

    _run(tmp_path, cursor, paths, script, session, max_ticks=1)
    return seen[0]


def test_a_section_is_entered_with_the_saved_state(tmp_path: Path, monkeypatch, cap) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    state = _first_state(tmp_path, cursor, paths, _session(tmp_path, SAVED))
    assert state == (7, 11, 5, True, True, 2, [0, 1, 2, 0, 0, 0])


def test_a_section_with_no_save_is_a_new_game(tmp_path: Path, monkeypatch, cap) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    state = _first_state(tmp_path, cursor, paths, _session(tmp_path))
    assert state == (3, 0, 0, False, False, 1, [0, 0, 0, 0, 0, 0])


def test_after_a_game_over_the_lives_are_topped_up(tmp_path: Path, monkeypatch, cap) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path, SaveData(lives=1, coins=11))
    _run(tmp_path, cursor, paths, _pit_script([]), session, max_ticks=1000)
    assert session.result is SectionResult.GAME_OVER

    lives, coins, *_ = _first_state(tmp_path, cursor, paths, session)
    assert (lives, coins) == (3, 11)


def test_without_a_game_over_few_lives_stay_few(tmp_path: Path, monkeypatch, cap) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    state = _first_state(tmp_path, cursor, paths, _session(tmp_path, SaveData(lives=1)))
    assert state[0] == 1


def test_load_reports_a_damaged_file(tmp_path: Path) -> None:
    path = tmp_path / "save.json"
    path.write_text("not json")
    session, notice = SaveSession.load(path, tmp_path / "game")
    assert session.data is None and "damaged" in notice


# --- debug runs ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        {"debug": DebugOptions(lives=True)},
        {"start_helmet": True},
        {"start_spare": True},
        {"skip_entry": True},
        "limit",
    ],
)
def test_a_debug_run_cannot_take_a_session(tmp_path: Path, monkeypatch, extra) -> None:
    limit = (1, 0) if extra == "limit" else None
    cursor, paths = _chain(tmp_path, monkeypatch, limit=limit)
    session = _session(tmp_path, SAVED)
    with pytest.raises(ValueError, match="debug run"):
        _run(tmp_path, cursor, paths, _lift_script([]), session, **({} if limit else extra))


def test_a_session_needs_a_cursor(tmp_path: Path, monkeypatch) -> None:
    _cursor, paths = _chain(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="cursor"):
        _run(tmp_path, None, paths, _lift_script([]), _session(tmp_path))


def test_a_run_without_a_session_never_touches_the_save(
    tmp_path: Path, monkeypatch, cap, writes
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    path = tmp_path / "save.json"
    write_save(path, SAVED, tmp_path / "game")
    before = path.read_bytes()
    seen: list = []
    script = _lift_script(seen)
    run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=450,
        script=lambda tick, state: script(tick, state) if state.level.name == "S0M1" else UP,
        cursor=cursor,
        entry=False,
        stop_on_end=False,
        debug=DebugOptions(lives=True),
    )
    assert seen[-1].level.name == "S0M1" and (cursor.section, cursor.sublevel) == (1, 0)
    assert not writes and path.read_bytes() == before
