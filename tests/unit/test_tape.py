"""1.0-M0-4: the traversal tape format and runner (roadmap 62, G3).  Synthetic levels only."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, run_slice
from lomax_modern.engine import tape as tapes
from lomax_modern.engine.solve import SolveResult
from tests.unit.test_solve import (
    EXIT_ENTRY,
    PAD_LEVEL,
    PAD_TIER,
    START_ENTRY,
    _level,
)

PAD_TAPE = (
    Path(__file__).resolve().parents[1] / "data" / "tapes" / "synthetic" / "pad.json"
)
RIGHT = 1 << tapes.KEY_NAMES.index("right")


@pytest.fixture
def pad(tmp_path: Path):
    """The level whose tier only the jumppad reaches, and the committed tape that crosses it."""
    level, path = _level(tmp_path, PAD_LEVEL, tier=PAD_TIER)
    return level, path, tapes.parse_tape(PAD_TAPE.read_text(encoding="utf-8"))


@pytest.fixture
def flat(tmp_path: Path):
    return _level(tmp_path, [START_ENTRY, EXIT_ENTRY])


def _doc(**changes) -> str:
    data = {
        "format": "lomax-tape",
        "version": 1,
        "level": "TEST:0",
        "start": {"kind": "entry"},
        "keys": [[RIGHT, 10]],
        "assert": {"within": 10, "x": [0, 9999]},
    }
    data.update(changes)
    return json.dumps(data)


def test_the_pad_tape_crosses_the_pad(pad) -> None:
    level, _path, tape = pad
    result = tapes.run_tape(tape, level)
    assert result.passed and result.failed_tick is None and result.reason == ""
    assert (result.ticks, result.y, result.plane) == (121, 64, 0)
    assert result.x >= 208  # on the tier
    # it is the pad that takes him there
    without = tapes.run_tape(tape, replace(level, gnmy=level.gnmy[:2]))
    assert not without.passed


def test_one_tick_too_short_fails_and_names_the_tick(pad) -> None:
    level, _path, tape = pad
    short = replace(tape, goal=replace(tape.goal, within=120))
    result = tapes.run_tape(short, level)
    assert not result.passed and result.failed_tick == 120
    assert result.reason.startswith("not reached within 120 ticks; ")
    cut = tapes.run_tape(replace(tape, keys=tape.keys[:-1]), level)
    assert not cut.passed and cut.failed_tick == 120
    assert cut.reason.startswith("the keys ended before within = 121; ")


def test_the_runner_is_the_slice_tick_loop(pad) -> None:
    level, path, tape = pad
    report, _frame = run_slice(
        path.parent.parent,
        world_path=path,
        max_ticks=len(tape.keys),
        script=lambda tick, _state: tapes.input_from_word(tape.keys[tick]),
        entry=True,
        skip_entry=True,
    )
    result = tapes.run_tape(tape, level)
    x, y = report.final_position
    assert (int(x + 6), int(y + 14)) == (result.x, result.y)


def test_key_words_cover_every_key_and_rle_round_trips() -> None:
    assert set(tapes.KEY_NAMES) == set(Input.__dataclass_fields__)
    for bit, name in enumerate(tapes.KEY_NAMES):
        assert tapes.input_from_word(1 << bit) == Input(**{name: True})
        assert tapes.word_from_names([name]) == 1 << bit
    words = (0, 0, 6, 6, 6, 2, 0)
    assert tapes.rle_encode(words) == [[0, 2], [6, 3], [2, 1], [0, 1]]
    assert tapes.rle_decode(tapes.rle_encode(words)) == words
    save = tapes.Start("save", "walk-in", (2, 2, 0), (10, 20, 0))
    goal = tapes.Goal(9, plane=1, x=(1, 2), y=(3, 4), level_end=True, never_died=True)
    tape = tapes.Tape("5.1", words, goal, save, enemies=False)
    assert tapes.parse_tape(tapes.dump_tape(tape)) == tape


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "not valid JSON"),
        ("[]", "expected a JSON object"),
        (_doc(version=2), "version 1"),
        (_doc(level=0.0), "tape.level"),
        (_doc(extra=1), "unknown field"),
        (_doc(keys=[]), "holds no tick"),
        (_doc(keys=[[2, 0]]), "keys[0]: ticks must be >= 1"),
        (_doc(keys=[[2, tapes.MAX_TICKS + 1]]), "keys[0]: ticks"),
        (_doc(keys=[[2.0, 1]]), "two integers"),
        (_doc(keys=[[1 << 10, 1]]), "outside 0..1023"),
        (_doc(**{"assert": {"x": [0, 1]}}), "missing ['within']"),
        (_doc(**{"assert": {"within": 0, "x": [0, 1]}}), "assert.within"),
        (_doc(**{"assert": {"within": 1}}), "at least one goal"),
        (_doc(**{"assert": {"within": 1, "x": [2, 1]}}), "assert.x"),
        (_doc(**{"assert": {"within": 1, "level_end": 1}}), "true or false"),
    ],
)
def test_a_malformed_tape_says_what_is_wrong(text: str, message: str) -> None:
    with pytest.raises(tapes.TapeError) as error:
        tapes.parse_tape(text)
    assert message in str(error.value)


@pytest.mark.parametrize(
    "start",
    [
        {"kind": "entry", "x": 500, "y": 48},
        {"kind": "walk-in", "plane": 1},
        {"kind": "at", "x": 500, "y": 48},
        {"kind": "save", "from": "entry", "keys": [], "at": [1, 2, 0], "x": 500},
        None,
    ],
)
def test_a_tape_cannot_place_the_hero(start) -> None:
    with pytest.raises(tapes.TapeError, match="start: "):
        tapes.parse_tape(_doc(start=start))


def test_a_recorded_save_resumes_and_an_edited_one_is_refused(pad) -> None:
    level, _path, tape = pad
    save = tapes.record_save(level, tape.keys[:56], enemies=False)
    rest = replace(
        tape, start=save, keys=tape.keys[56:], goal=replace(tape.goal, within=65)
    )
    result = tapes.run_tape(tapes.parse_tape(tapes.dump_tape(rest)), level)
    whole = tapes.run_tape(tape, level)
    assert result.passed and (result.x, result.y) == (whole.x, whole.y)
    moved = replace(save, at=(save.at[0] + 300, save.at[1], save.at[2]))
    with pytest.raises(tapes.TapeError, match="refused: the save records"):
        tapes.run_tape(replace(rest, start=moved), level)


def test_walk_in_is_the_arrival_by_an_exit(flat) -> None:
    level, _path = flat
    goal = tapes.Goal(within=300, x=(20, 9999))
    tape = tapes.Tape("TEST:0", (0,) * 300, goal, tapes.Start("walk-in"))
    result = tapes.run_tape(tape, level)
    assert result.passed, result.reason  # no key held: the walk-in carries him in
    assert result.ticks > 1  # he starts left of the level


def test_death_game_end_and_a_vacuous_goal_fail(tmp_path: Path, flat) -> None:
    level, _path = flat
    goal = tapes.Goal(within=400, level_end=True, never_died=True)
    vacuous = tapes.Tape("TEST:0", (0,), tapes.Goal(within=1, x=(0, 9999)))
    result = tapes.run_tape(vacuous, level)
    assert not result.passed and result.failed_tick == 0
    pit, _ = _level(
        tmp_path / "pit", [START_ENTRY, EXIT_ENTRY], gap=tuple(range(8, 14))
    )
    result = tapes.run_tape(tapes.Tape("TEST:0", (RIGHT,) * 400, goal), pit)
    assert not result.passed and result.reason == "the hero died"
    assert result.failed_tick == result.ticks < 400


def test_an_exit_tape_from_a_witness_passes(flat) -> None:
    level, _path = flat
    names = [["right"]] * 400
    witness = json.dumps({"mode": "skip-entry", "ticks": names})
    tape = tapes.tape_from_witness("TEST:0", witness)
    assert tape.goal == tapes.Goal(within=400, level_end=True, never_died=True)
    assert not tape.enemies
    assert tapes.run_tape(tape, level).passed
    with pytest.raises(tapes.TapeError, match="includes the entry"):
        tapes.tape_from_witness("TEST:0", json.dumps({"mode": "entry", "ticks": names}))


def test_solve_tape_searches_from_the_entry_without_enemies(flat) -> None:
    level, _path = flat
    tape = tapes.solve_tape(level, "TEST:0", node_limit=5_000, time_limit=30)
    assert tape.start == tapes.Start("entry") and not tape.enemies
    result = tapes.run_tape(tape, level)
    assert result.passed and result.ticks == len(tape.keys)
    lost = SolveResult(False, [], 0, False, False, 0, cause="sealed")
    with pytest.raises(tapes.TapeError, match="sealed"):
        tapes.tape_from_solve("TEST:0", lost)


def test_the_command_runs_a_folder_and_prints_a_table(
    tmp_path: Path, pad, capsys: pytest.CaptureFixture[str]
) -> None:
    _, path, tape = pad
    game = str(path.parent.parent)
    folder = tmp_path / "tapes"
    folder.mkdir()
    (folder / "a.json").write_text(tapes.dump_tape(tape), encoding="utf-8")
    assert tapes.main([str(folder), "--game-dir", game]) == 0
    out = capsys.readouterr().out
    assert "a.json  TEST:0  pass" in out and "1/1 tapes passed" in out
    short = replace(tape, goal=replace(tape.goal, within=120))
    (folder / "b.json").write_text(tapes.dump_tape(short), encoding="utf-8")
    assert tapes.main([str(folder), "--game-dir", game]) == 1
    assert "not reached within 120 ticks" in capsys.readouterr().out
    (folder / "c.json").write_text("{", encoding="utf-8")
    (folder / "d.json").write_text(_doc(level="NONE:0"), encoding="utf-8")
    assert tapes.main([str(folder), "--game-dir", game]) == 2
    out = capsys.readouterr().out
    assert (
        "not valid JSON" in out
        and "level NONE:0: " in out
        and "1/4 tapes passed" in out
    )


def test_the_command_refuses_a_missing_folder_of_either_kind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)
    assert tapes.main([str(tmp_path)]) == 2
    assert tapes.main([str(tmp_path), "--game-dir", str(tmp_path)]) == 2
    assert "no *.json tape" in capsys.readouterr().err
    with pytest.raises(tapes.TapeError, match="section.sublevel"):
        tapes.load_tape_level(tmp_path, "../x")
