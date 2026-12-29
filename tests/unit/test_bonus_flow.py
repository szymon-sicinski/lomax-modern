"""BON-B5a: the bonus step between a finished section and the map, and its two saves.

Synthetic only, no SDL.  Three layers: the save session on a real ``Finish``, the map flow with
injected runners, and ``play`` with a scripted window over the real section and bonus runners.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.engine import Input, bonus_play
from lomax_modern.engine import sequence as seq_mod
from lomax_modern.engine.mapflow import run_map_flow
from lomax_modern.engine.savesession import SaveSession, SectionResult
from lomax_modern.engine.savestate import _HandOver
from lomax_modern.save import SaveData, load_save, write_save
from tests.fixtures.pe import DEFAULT_ROWS, Row, build_exe
from tests.fixtures.state_snapshot import snapshot
from tests.fixtures.timer import timer_world
from tests.unit.test_cli_play_map import NAMES, Play, game, save_path  # noqa: F401
from tests.unit.test_savesession import _run, _session
from tests.unit.test_sections_chain import _chain, _lift_script

# --- the save session on a real Finish ----------------------------------------------------------


@pytest.mark.parametrize(("cursor_in", "cursor_out"), [(0, 1), (2, 3), (4, 0)])
@pytest.mark.parametrize("cap", [(1, 0), (0, 1)], ids=["next section", "last section"])
def test_the_finish_takes_the_bonus_before_the_write(
    tmp_path: Path, monkeypatch, cap, cursor_in, cursor_out
) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", cap)
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path, SaveData(bonus_cursor=cursor_in))
    report, _ = _run(tmp_path, cursor, paths, _lift_script([]), session)

    assert session.result is SectionResult.FINISHED
    assert report.ticks < 450  # also at the last section: the bonus comes before the dialog
    assert session.last_section is (cap == (0, 1))
    data, _notice = load_save(session.path, session.game_dir)
    assert data.bonus_cursor == cursor_out and data == session.data
    assert session.take_bonus() == cursor_in and session.take_bonus() is None


def test_entering_a_section_drops_a_bonus_nobody_took(tmp_path: Path, monkeypatch) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path)
    _run(tmp_path, cursor, paths, _lift_script([]), session)
    session.enter(_stand_in())
    assert session.take_bonus() is None


def test_a_finish_without_a_bonus_keeps_the_cursor(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (1, 0))
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path, SaveData(bonus_cursor=3))
    _run(tmp_path, cursor, paths, _lift_script([], bonus=False), session)

    assert session.take_bonus() is None
    assert load_save(session.path, session.game_dir)[0].bonus_cursor == 3


def test_game_over_loses_the_waiting_bonus_and_keeps_the_cursor(
    tmp_path: Path, monkeypatch
) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch)
    session = _session(tmp_path, SaveData(bonus_cursor=3))
    write_save(session.path, session.data, session.game_dir)
    before = session.path.read_bytes()
    states: list = []

    def lose(tick, state):
        states.append(state)
        if tick == 0:
            state.bonus_flag, state.lives = True, 1
            state.player.y = state.level.height_px
        return Input()

    _run(tmp_path, cursor, paths, lose, session)

    assert session.result is SectionResult.GAME_OVER
    assert session.take_bonus() is None and session.path.read_bytes() == before

    entered: list = []

    def look(tick, state):
        entered.append((state.bonus_flag, state.bonus_cursor))
        return Input()

    _run(tmp_path, cursor, paths, look, session, max_ticks=1)
    assert entered == [(False, 3)]


# --- the flow, with injected runners ------------------------------------------------------------


class Flow:
    """The loop over a real session: what was called, and the file when the bonus starts."""

    def __init__(self, tmp_path: Path, monkeypatch, *, bonus_cursor: int = 2) -> None:
        monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (3, 1))
        (tmp_path / "game").mkdir()
        data = SaveData(furthest_section=1, bonus_cursor=bonus_cursor)
        self.session = SaveSession(tmp_path / "data" / "save.json", tmp_path / "game", data)
        write_save(self.session.path, data, self.session.game_dir)
        self.calls: list = []
        self.saved_at_bonus: list[SaveData] = []

    def saved(self) -> SaveData:
        return load_save(self.session.path, self.session.game_dir)[0]

    def run(
        self,
        sections,
        *,
        pending=(),
        result=SectionResult.FINISHED,
        last=False,
        bonus=lambda carried: replace(carried, coins=carried.coins + 5),
        end=True,
    ) -> list:
        """``pending`` = the indexes of ``sections`` whose Finish has a bonus waiting."""
        choices = [*sections, None]
        played = iter(range(len(sections)))

        def show_map(progress, event):
            self.calls.append(("map", event.outcome.value, event.section, progress.furthest))
            return choices.pop(0)

        def play_section(section):
            n = next(played)
            self.calls.append(("section", section))
            # What the section's run does to the session, through its own seam.
            self.session.enter(_stand_in())
            if result is SectionResult.FINISHED:
                state = _stand_in()
                state.bonus_flag = n in pending
                state.bonus_cursor = self.session.data.bonus_cursor
                state.has_next_section = not last
                state.section_end = True
                self.session.after_tick(state, section)
            return result

        def play_bonus(sublevel, carried):
            self.calls.append(("bonus", sublevel))
            self.saved_at_bonus.append(self.saved())
            return bonus(carried)

        def show_end():
            self.calls.append(("end",))
            return end

        run_map_flow(
            self.session,
            show_map,
            play_section,
            play_bonus=play_bonus,
            show_end=show_end,
        )
        return self.calls


def _stand_in():
    """A stand-in with what ``enter``, ``after_tick`` and ``capture`` touch of a state."""
    state = _HandOver()
    state.lives, state.coins, state.freed_lemmings = 3, 10, 0
    state.helmet = state.spare_helmet = state.helmet_flying = False
    state.weapon_select, state.weapon_counts = 1, [0] * 6
    state.bonus_flag, state.bonus_cursor, state.flash_timer = False, 0, 0
    state.section_end = state.level_over = state.game_over = False
    state.has_next_section = True
    return state


@pytest.fixture
def flow(tmp_path: Path, monkeypatch) -> Flow:
    return Flow(tmp_path, monkeypatch)


def test_nothing_waiting_is_the_old_call_sequence(flow) -> None:
    assert flow.run([1]) == [
        ("map", "start", None, 1),
        ("section", 1),
        ("map", "finished", 1, 2),
    ]
    assert flow.saved().bonus_cursor == 2


def test_a_waiting_bonus_runs_once_between_the_save_and_the_map(flow) -> None:
    assert flow.run([1, 2], pending={0}) == [
        ("map", "start", None, 1),
        ("section", 1),
        ("bonus", 2),
        ("map", "finished", 1, 2),
        ("section", 2),
        ("map", "finished", 2, 3),
    ]
    first = flow.saved_at_bonus[0]  # save #1, before the bonus starts
    assert (first.bonus_cursor, first.furthest_section, first.coins) == (3, 2, 10)


def test_the_second_save_holds_what_came_out(flow) -> None:
    flow.run([1], pending={0})
    data = flow.saved()
    assert (data.coins, data.bonus_cursor, data.furthest_section) == (15, 3, 2)


def test_a_replay_can_start_a_bonus_and_the_cursor_wraps(flow) -> None:
    flow.session.data = replace(flow.session.data, furthest_section=3, bonus_cursor=4)
    calls = flow.run([0, 0], pending={0, 1})
    assert [c for c in calls if c[0] == "bonus"] == [("bonus", 4), ("bonus", 0)]
    assert flow.saved().bonus_cursor == 1 and flow.saved().furthest_section == 3


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_a_crash_inside_the_bonus_leaves_the_finished_section(flow, error) -> None:
    def die(carried):
        raise error

    with pytest.raises(error):
        flow.run([1], pending={0}, bonus=die)
    data = flow.saved()
    assert (data.coins, data.bonus_cursor, data.furthest_section) == (10, 3, 2)


def test_a_quit_inside_the_bonus_writes_nothing_more(flow) -> None:
    calls = flow.run([1], pending={0}, bonus=lambda carried: None)
    assert calls[-1] == ("bonus", 2)
    assert (flow.saved().coins, flow.saved().bonus_cursor) == (10, 3)


def test_at_the_last_section_the_bonus_comes_before_the_end_dialog(flow) -> None:
    calls = flow.run([3], pending={0}, last=True)
    assert [c[0] for c in calls] == ["map", "section", "bonus", "end", "map"]


def test_closing_the_end_dialog_leaves(flow) -> None:
    calls = flow.run([3], pending={0}, last=True, end=False)
    assert [c[0] for c in calls] == ["map", "section", "bonus", "end"]
    assert flow.saved().coins == 15


def test_the_last_section_without_a_bonus_has_no_extra_dialog(flow) -> None:
    assert [c[0] for c in flow.run([3], last=True)] == ["map", "section", "map"]


@pytest.mark.parametrize("result", [SectionResult.GAME_OVER, SectionResult.LEFT_TO_MAP])
def test_a_section_that_is_not_finished_has_no_bonus(flow, result) -> None:
    calls = flow.run([1], pending={0}, result=result)
    assert [c[0] for c in calls] == ["map", "section", "map"]
    assert flow.saved().bonus_cursor == 2


def test_a_failed_second_write_is_reported(flow, monkeypatch) -> None:
    errors: list[str] = []
    real = flow.session.finish_bonus

    def fail(carried):
        flow.session.path = flow.session.game_dir / "refused.json"  # never in the game folder
        real(carried)
        errors.append(flow.session.error)

    monkeypatch.setattr(flow.session, "finish_bonus", fail)
    calls = flow.run([1], pending={0})
    assert errors[0] and calls[-1][:2] == ("map", "finished")


# --- play: the real runners over a synthetic install --------------------------------------------


@pytest.fixture
def bonus_game(game: Path) -> Path:  # noqa: F811
    """The MAP-09 install with a section 21: sub-level k plays plane k (mod 4) of PLAIN."""
    rows = list(DEFAULT_ROWS)
    rows[:6] = [Row(0b1111, 1, 0, (0b1111,))] * 5 + [Row(0b1111, 1, 0, (0b1111, 0b1111))]
    rows[21] = Row(0b1111, 1, 2, (1, 2, 4, 8, 1))
    build_exe(rows=tuple(rows), names=NAMES, write_to=game / "LOMAX.EXE")
    return game


class Bonus:
    """Wraps the bonus level's ``run_slice``: ends it at tick 5 as ``how`` says, and records."""

    def __init__(self, monkeypatch, save: Path, game_dir: Path, how: str = "lift") -> None:
        self.runs: list[dict] = []
        self.entered: list = []
        self.saved: list[SaveData] = []
        self.saved_bytes: list[bytes] = []  # save #1, as each bonus starts
        self.states: list[str] = []  # one snapshot per bonus tick
        self.clocks: list[int] = []  # the Timer's ticks left, when the level has one
        self.world: Path | None = None  # another one-plane level to play instead
        self.dialogs = 0
        real, real_dialog = bonus_play.run_slice, cli.draw_end_dialog

        def run_slice(*args, **kwargs):
            self.runs.append(kwargs)
            self.saved.append(load_save(save, game_dir)[0])
            self.saved_bytes.append(save.read_bytes())
            if self.world is not None:
                kwargs.update(world_path=self.world, playfield=0, backdrop_planes=())
            inner = kwargs["script"]

            def script(tick, state):
                self.states.append(snapshot(state))
                self.clocks.extend(timer.ticks for timer in state.entities.timers)
                if tick == 0:
                    self.entered.append((state.in_bonus, state.coins, state.bonus_cursor))
                if tick == 5:
                    state.coins += 1
                    if how == "pit":
                        state.player.y = state.level.height_px
                    elif how == "game over":
                        state.lives, state.game_over = 0, True
                    elif how != "stay":
                        state.bonus_end = how
                return inner(tick, state)

            kwargs["script"] = script
            return real(*args, **kwargs)

        def dialog(frame):
            self.dialogs += 1
            return real_dialog(frame)

        monkeypatch.setattr(bonus_play, "run_slice", run_slice)
        monkeypatch.setattr(cli, "draw_end_dialog", dialog)


@pytest.mark.parametrize("how", ["lift", "time_out", "pit", "game over"])
def test_play_runs_the_bonus_and_opens_the_map_on_the_next_section(
    bonus_game, save_path, monkeypatch, capsys, how  # noqa: F811
) -> None:
    write_save(save_path, SaveData(lives=1, bonus_cursor=3), bonus_game)
    play = Play(monkeypatch, [0, None], ending="finish", bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game, how)
    assert play(bonus_game) == 0

    assert len(play.levels) == 1 and len(bonus.runs) == 1
    assert bonus.runs[0]["playfield"] == 3  # sub-level 3 of section 21
    assert bonus.entered == [(True, 42, 4)]
    assert (bonus.saved[0].coins, bonus.saved[0].bonus_cursor) == (42, 4)
    assert [(e.outcome.value, e.section) for _p, e in play.maps] == [
        ("start", None),
        ("finished", 0),
    ]
    assert play.maps[1][0].furthest == 1
    data = load_save(save_path, bonus_game)[0]
    # Q26: a game over inside keeps the carried-in state and tops the lives up.
    assert (data.coins, data.lives) == ((42, 3) if how == "game over" else (43, 1))
    assert (data.bonus_cursor, data.furthest_section) == (4, 1)
    out = capsys.readouterr().out
    assert "level complete" not in out and not bonus.dialogs


def test_close_quits_at_once_inside_a_bonus(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    play = Play(monkeypatch, [0, None], ending="finish", press=(8, "close"), bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game, "stay")
    assert play(bonus_game) == 0

    assert len(bonus.states) == 3 and not play.questions and len(play.maps) == 1
    assert save_path.read_bytes() == bonus.saved_bytes[0]
    assert load_save(save_path, bonus_game)[0].bonus_cursor == 1


@pytest.mark.parametrize("ending", ["finish", "last"])
def test_esc_then_confirm_leaves_the_bonus_for_the_map_and_writes_nothing(
    bonus_game, save_path, monkeypatch, ending  # noqa: F811
) -> None:
    dialog = [None, "repeat", "yes"]
    play = Play(
        monkeypatch, [0, None], ending=ending, press=(9, "esc"), dialog=dialog, bonus=True
    )
    bonus = Bonus(monkeypatch, save_path, bonus_game, "stay")
    assert play(bonus_game) == 0

    assert play.questions == ["RETURN TO THE MAP?"] and not play.dialog
    assert len(bonus.states) == 4  # no tick ran after the Esc tick
    assert not bonus.dialogs  # also at the last section: straight to the map
    assert save_path.read_bytes() == bonus.saved_bytes[0]
    data = load_save(save_path, bonus_game)[0]
    assert (data.coins, data.bonus_cursor, data.furthest_section) == (42, 1, 1)
    assert [(e.outcome.value, e.section) for _p, e in play.maps] == [
        ("start", None),
        ("finished", 0),
    ]
    assert play.maps[1][0].furthest == 1


@pytest.mark.parametrize("cancel", ["no", "esc"])
def test_esc_then_cancel_leaves_the_bonus_as_it_was_tick_for_tick(
    bonus_game, save_path, monkeypatch, tmp_path, cancel  # noqa: F811
) -> None:
    world = timer_world(tmp_path)

    def run(press, dialog=()):
        save_path.unlink(missing_ok=True)
        play = Play(
            monkeypatch, [0], ending="finish", press=press, dialog=dialog, bonus=True
        )
        bonus = Bonus(monkeypatch, save_path, bonus_game, "stay")
        bonus.world = world
        assert play(bonus_game) == 0
        monkeypatch.undo()
        monkeypatch.setattr(cli, "default_save_path", lambda: save_path)
        return play, bonus

    _play, plain = run({400: "close"})
    asked_play, asked = run({350: "esc", 400: "close"}, [None] * 5 + [cancel])

    assert asked_play.questions == ["RETURN TO THE MAP?"] and not asked_play.dialog
    # the clock was already counting when the question opened
    assert plain.clocks[340] > plain.clocks[344] > plain.clocks[-1]
    assert asked.clocks == plain.clocks
    assert asked.states == plain.states


def test_close_in_the_question_inside_a_bonus_quits_the_game(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    play = Play(
        monkeypatch, [0, None], ending="finish", press=(9, "esc"), dialog=["close"], bonus=True
    )
    bonus = Bonus(monkeypatch, save_path, bonus_game, "stay")
    assert play(bonus_game) == 0

    assert len(play.questions) == 1 and len(play.maps) == 1
    assert save_path.read_bytes() == bonus.saved_bytes[0]


@pytest.mark.parametrize(("how", "poll"), [("lift", 11), ("game over", 14)])
def test_esc_after_the_bonus_is_decided_asks_nothing_and_keeps_its_result(
    bonus_game, save_path, monkeypatch, how, poll  # noqa: F811
) -> None:
    write_save(save_path, SaveData(lives=1), bonus_game)
    play = Play(monkeypatch, [0, None], ending="finish", press=(poll, "esc"), bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game, how)
    assert play(bonus_game) == 0

    assert not play.questions and len(play.maps) == 2
    data = load_save(save_path, bonus_game)[0]
    assert (data.coins, data.lives) == ((42, 3) if how == "game over" else (43, 1))
    if how == "game over":
        assert len(bonus.states) == 9  # the hold was skipped


@pytest.mark.parametrize(("key", "maps"), [("key", 2), ("close", 1)])
def test_play_at_the_last_section_shows_the_dialog_after_the_bonus(
    bonus_game, save_path, monkeypatch, capsys, key, maps  # noqa: F811
) -> None:
    play = Play(monkeypatch, [0, None], ending="last", press=(300, key), bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game)
    assert play(bonus_game) == 0

    # the section's own Finish does not start the end rule: the bonus comes first
    assert "demo end" not in capsys.readouterr().out
    assert len(bonus.runs) == 1 and bonus.dialogs == 1
    assert len(play.maps) == maps and load_save(save_path, bonus_game)[0].coins == 43


def test_seconds_running_out_inside_a_bonus_ends_the_game(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    play = Play(monkeypatch, [0, None], ending="finish", bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game, "stay")
    assert play(bonus_game, "--seconds", "1") == 0
    assert len(bonus.runs) == 1 and len(play.maps) == 1
    assert load_save(save_path, bonus_game)[0] == bonus.saved[0]


def test_seconds_running_out_in_the_end_dialog_ends_the_game(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    play = Play(monkeypatch, [0], ending="last", bonus=True)
    Bonus(monkeypatch, save_path, bonus_game)
    assert play(bonus_game, "--seconds", "1") == 0  # 60 frames: the dialog's hold is 120
    assert len(play.maps) == 1 and load_save(save_path, bonus_game)[0].coins == 43


def test_play_without_the_dialog_goes_from_the_last_bonus_to_the_map(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    play = Play(monkeypatch, [0, None], ending="last", bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game)
    assert play(bonus_game, "--no-end-dialog") == 0
    assert len(bonus.runs) == 1 and not bonus.dialogs and len(play.maps) == 2


def test_an_unlocked_map_plays_the_bonus_and_writes_nothing(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    write_save(save_path, SaveData(bonus_cursor=2), bonus_game)
    before = save_path.read_bytes()
    play = Play(monkeypatch, [0, None], ending="finish", bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game)
    assert play(bonus_game, "--unlock-map") == 0
    assert len(bonus.runs) == 1 and save_path.read_bytes() == before


def test_a_direct_level_start_has_no_bonus_and_leaves_the_save(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    write_save(save_path, SaveData(bonus_cursor=2), bonus_game)
    before = save_path.read_bytes()
    play = Play(monkeypatch, ending="finish", press=(60, "close"), bonus=True)
    bonus = Bonus(monkeypatch, save_path, bonus_game)
    assert play(bonus_game, "--section", "1") == 0
    assert not bonus.runs and not play.maps and save_path.read_bytes() == before
