"""E2E-1: recordings of real play and their replay.  Synthetic levels only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern import input as keys
from lomax_modern.end_dialog import draw_rec_mark
from lomax_modern.engine import Input, load_level, run_slice
from lomax_modern.engine import recording as rec
from lomax_modern.engine import run as run_mod
from lomax_modern.engine import tape as tapes
from lomax_modern.engine.bonus_play import BonusSession
from lomax_modern.engine.progress import CarriedState
from lomax_modern.engine.render import Frame, pack_rgb565
from lomax_modern.engine.savesession import SaveSession
from lomax_modern.engine.sequence import LevelCursor
from lomax_modern.exe_tables import SectionEntry, SectionTable
from lomax_modern.save import SaveData
from tests.fixtures.finish import LIFT_X, finish_world
from tests.fixtures.install import build_install
from tests.fixtures.timer import timer_world
from tests.unit.test_sequence import _table, _world
from tests.unit.test_solve import EXIT_ENTRY, FLOOR_Y, HENCH, START_ENTRY, _level

RIGHT = Input(right=True)
IDLE = Input()
COMMITTED = Path(__file__).resolve().parents[1] / "data" / "tapes" / "synthetic"


def _right(_tick, _state) -> Input:
    return RIGHT


def _recorder(tmp_path: Path, **kw) -> rec.Recorder:
    return rec.Recorder(tmp_path / "rec", **kw)


def _read(path: Path) -> dict:
    return rec.parse_recording(path.read_text(encoding="utf-8"))


def _run(path: Path, script, recorder, ticks: int = 900, **kw):
    kw.setdefault("entry", True)
    kw.setdefault("skip_entry", True)
    return run_slice(
        path.parent.parent, world_path=path, max_ticks=ticks, script=script,
        recorder=recorder, **kw,
    )  # fmt: skip


@pytest.fixture
def completed(tmp_path: Path):
    """A flat level walked from its start to its Exit."""
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    recorder = _recorder(tmp_path)
    report, _ = _run(path, _right, recorder)
    assert report.complete
    (saved,) = recorder.saved
    return level, path, saved


def test_a_completed_level_replays_to_the_same_tick(completed) -> None:
    level, _path, saved = completed
    data = _read(saved)
    assert data["outcome"] == "completed" and data["deaths"] == []
    assert data["completed_tick"] == len(data["hero"]) > rec.CHECK_EVERY
    assert data["world"] and data["load"]["world"] == "TEST"
    result = rec.replay(data, level)
    assert result.passed, result.reason
    assert result.ticks == data["completed_tick"] and result.failed_tick is None


def test_a_changed_key_is_reported_at_the_first_differing_tick(completed) -> None:
    level, _path, saved = completed
    data = _read(saved)
    words = list(tapes.rle_decode(data["keys"]))
    words[40] = 0  # let go of Right for one tick
    data["keys"] = tapes.rle_encode(words)
    result = rec.replay(data, level)
    assert not result.passed and result.failed_tick == 41
    assert result.reason == "the hero differs from tick 41"


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("start_check", 1, "the start state differs"),
        ("world", None, "the world differs in ticks 1..60"),
        ("completed_tick", 3, "completed_tick: recorded 3"),
        ("deaths", [5], "deaths: recorded [5]"),
        ("outcome", "quit", "outcome: recorded quit, replayed completed"),
    ],
)
def test_every_recorded_claim_is_checked(completed, field, value, reason) -> None:
    level, _path, saved = completed
    data = _read(saved)
    data[field] = [value or 0, *data["world"][1:]] if field == "world" else value
    result = rec.replay(data, level)
    assert not result.passed and result.reason.startswith(reason)


def test_recording_does_not_change_the_run(tmp_path: Path) -> None:
    _, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    plain, frame = _run(path, _right, None, ticks=200)
    recorded, other = _run(path, _right, _recorder(tmp_path), ticks=200)
    assert plain == recorded and frame.pixels == other.pixels


def test_a_run_that_stops_early_is_quit_and_holds_no_path(tmp_path: Path) -> None:
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    recorder = _recorder(tmp_path)
    _run(path, _right, recorder, ticks=30)
    text = recorder.saved[0].read_text(encoding="utf-8")
    assert str(tmp_path) not in text and str(Path.home()) not in text
    data = rec.parse_recording(text)
    assert (data["outcome"], data["completed_tick"], len(data["hero"])) == ("quit", None, 30)
    assert rec.replay(data, level).passed
    assert not list(recorder.folder.glob("*.tmp"))


def test_an_enemy_and_a_death_replay(tmp_path: Path) -> None:
    hench = (HENCH, 200, FLOOR_Y, 0, (1,), None)
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, hench])
    recorder = _recorder(tmp_path)
    _run(path, _right, recorder, ticks=600)
    data = _read(recorder.saved[0])
    assert data["deaths"] or data["result"]["lives"] < data["carried"]["lives"]
    result = rec.replay(data, level)
    assert result.passed, result.reason


def test_game_over_is_died_and_ends_the_attempt(tmp_path: Path) -> None:
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], gap=range(8, 20))
    recorder = _recorder(tmp_path)
    _run(path, _right, recorder, ticks=4000, stop_on_end=False)
    (saved,) = recorder.saved
    data = _read(saved)
    assert data["outcome"] == "died" and len(data["deaths"]) >= 2
    assert len(data["hero"]) < 4000  # closed at the game over, not at the run's end
    result = rec.replay(data, level)
    assert result.passed, result.reason


def test_a_sub_level_change_writes_one_recording_per_level(tmp_path: Path, monkeypatch) -> None:
    paths = {
        0: _world(tmp_path, "L0.WLD", 1100, exit_=True),
        1: _world(tmp_path, "L1.WLD", 1100, exit_=True),
    }
    monkeypatch.setattr(run_mod, "_load_resolved", lambda path, resolved: load_level(path))
    cursor = LevelCursor(_table(2), 0, 0, lambda r: paths[r.sublevel])
    recorder = _recorder(tmp_path, view_w=426)
    run_slice(
        tmp_path, world_path=paths[0], max_ticks=2000, script=_right, recorder=recorder,
        cursor=cursor, entry=True, skip_entry=True, view_w=426,
    )  # fmt: skip
    first, second = map(_read, recorder.saved)
    assert [d["level"] for d in (first, second)] == ["0.0", "0.1"]
    assert [d["entry"]["kind"] for d in (first, second)] == ["entry", "walk-in"]
    assert first["has_next"] and not second["has_next"]
    assert first["view_w"] == second["view_w"] == 426
    assert first["completed_tick"] < len(first["hero"])  # the exit run is part of the level
    assert second["carried"] == first["result"]
    for data in (first, second):
        assert data["outcome"] == "completed"
        result = rec.replay(data, load_level(paths[int(data["level"][-1])]))
        assert result.passed, result.reason


def test_a_finish_hands_over_to_the_next_section(tmp_path: Path, monkeypatch) -> None:
    """The lift, the carried state and the next section's fresh entry."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    paths = {0: finish_world(tmp_path / "a"), 1: finish_world(tmp_path / "b")}
    monkeypatch.setattr(run_mod, "_load_resolved", lambda path, resolved: load_level(path))
    entry = SectionEntry(0b111, 0, 0, ((0,),))
    table = SectionTable(world_names=("MEDIEVAL.WLD",), entries=(entry, entry))
    cursor = LevelCursor(table, 0, 0, lambda r: paths[r.section], limit=(1, 0))

    def walk_to_the_lift(_tick, state) -> Input:
        feet = state.player.x + state.player.width / 2
        if state.entities.finishes[0].launched or LIFT_X - 12 <= feet <= LIFT_X + 12:
            return Input(up=True)
        return RIGHT if feet < LIFT_X else Input(left=True)

    recorder = _recorder(tmp_path)
    run_slice(
        tmp_path, world_path=paths[0], max_ticks=1500, script=walk_to_the_lift,
        recorder=recorder, cursor=cursor, entry=True, skip_entry=True,
    )  # fmt: skip
    first, second = map(_read, recorder.saved[:2])
    assert first["outcome"] == "completed" and first["has_next_section"]
    assert (second["level"], second["entry"]["kind"]) == ("1.0", "finish")
    for data, path in ((first, paths[0]), (second, paths[1])):
        result = rec.replay(data, load_level(path))
        assert result.passed, result.reason


def test_a_section_from_the_map_records_the_carried_equipment(tmp_path: Path) -> None:
    """The save is read before the first tick; the replay needs no save."""
    (tmp_path / "game").mkdir()
    path = finish_world(tmp_path / "game")
    data_in = SaveData(lives=7, coins=12, helmet=True, weapon_counts=(0, 1, 2, 3, 0, 0))
    session = SaveSession(tmp_path / "save.json", tmp_path / "game", data_in)
    table = SectionTable(("MEDIEVAL.WLD",), (SectionEntry(0b111, 0, 0, ((0,),)),))
    recorder = _recorder(tmp_path)
    run_slice(
        tmp_path, world_path=path, max_ticks=40, script=_right, save_session=session,
        cursor=LevelCursor(table, 0, 0, lambda r: path), entry=True, recorder=recorder,
    )  # fmt: skip
    data = _read(recorder.saved[0])
    carried = data["carried"]
    assert (carried["lives"], carried["coins"], carried["helmet"]) == (7, 12, True)
    assert carried["weapon_counts"] == [0, 1, 2, 3, 0, 0]
    result = rec.replay(data, load_level(path))
    assert result.passed, result.reason


def test_a_bonus_level_replays(tmp_path: Path) -> None:
    path = timer_world(tmp_path)
    session = BonusSession(CarriedState(lives=5, coins=7, weapon_counts=(0, 1, 2, 3, 0, 0)))
    recorder = _recorder(tmp_path)
    run_slice(
        tmp_path, world_path=path, max_ticks=20_000, script=lambda t, s: IDLE, bonus=session,
        entry=True, skip_entry=True, recorder=recorder, level_id="21.0",
    )  # fmt: skip
    (saved,) = recorder.saved
    data = _read(saved)
    assert data["bonus"] and data["level"] == "21.0" and data["carried"]["coins"] == 7
    assert data["outcome"] == "died"  # the clock ran out
    result = rec.replay(data, load_level(path))
    assert result.passed, result.reason


def test_the_committed_synthetic_recording_replays(tmp_path: Path) -> None:
    """Recorded on Linux; the nightly Windows run replays it too."""
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, (HENCH, 200, FLOOR_Y, 0, (1,), None)])
    data = _read(COMMITTED / "walk-recording.json")
    result = rec.replay(data, level)
    assert result.passed, result.reason


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"version": 2}, "version 1"),
        ({"level": 3}, "bad level"),
        ({"load": {"world": "../x", "playfield": 0, "backdrop": [], "variant": None}}, "world"),
        ({"hero": [1]}, "tick count"),
        ({"debug": ["god"]}, "debug"),
        ({"carried": {}}, "malformed field"),
    ],
)
def test_a_malformed_recording_says_what_is_wrong(completed, change, message) -> None:
    text = json.dumps(json.loads(completed[2].read_text(encoding="utf-8")) | change)
    with pytest.raises(tapes.TapeError) as error:
        rec.parse_recording(text)
    assert message in str(error.value)


def test_the_folder_is_never_inside_the_game(tmp_path: Path) -> None:
    env = {"LOMAX_RECORDINGS_DIR": str(tmp_path / "game" / "rec")}
    assert rec.recordings_dir(env, game_dirs=(str(tmp_path / "game"),)) is None
    assert rec.recordings_dir(env) == tmp_path / "game" / "rec"
    assert rec.recordings_dir({"XDG_STATE_HOME": str(tmp_path)}, "linux") == (
        tmp_path / "lomax-modern" / "recordings"
    )


def test_a_failed_write_does_not_stop_the_game(tmp_path: Path, capsys) -> None:
    _, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    (tmp_path / "rec").write_text("a file where the folder should be", encoding="utf-8")
    report, _ = _run(path, _right, _recorder(tmp_path))
    assert report.complete and "recording not saved" in capsys.readouterr().err


def test_the_command_lists_and_runs_a_folder(completed, capsys) -> None:
    _, path, saved = completed
    game = str(path.parent.parent)
    assert tapes.main(["--list", str(saved.parent)]) == 0
    listed = capsys.readouterr().out
    assert saved.name in listed and "completed" in listed and "recording" in listed
    assert tapes.main([str(saved.parent), "--game-dir", game]) == 0
    assert "1/1 tapes passed" in capsys.readouterr().out
    data = json.loads(saved.read_text(encoding="utf-8"))
    data["hero"][4] ^= 1
    saved.write_text(json.dumps(data), encoding="utf-8")
    assert tapes.main([str(saved), "--game-dir", game]) == 1
    assert "the hero differs from tick 5" in capsys.readouterr().out


def test_no_path_means_the_recordings_folder(completed, monkeypatch, capsys) -> None:
    saved = completed[2]
    monkeypatch.setenv("LOMAX_RECORDINGS_DIR", str(saved.parent))
    assert tapes.main(["--list"]) == 0
    assert saved.name in capsys.readouterr().out


def test_coverage_lists_story_boss_and_bonus_levels(completed, tmp_path: Path) -> None:
    saved = completed[2]
    data = json.loads(saved.read_text(encoding="utf-8")) | {"level": "0.0"}
    saved.write_text(json.dumps(data), encoding="utf-8")
    sections = [SectionEntry(0b111, 0, 0, ((0,), (1,)))] * 6
    empty = SectionEntry(0, 0, 0, ((0,),))
    bonus = SectionEntry(1, 0, 0, ((0,),) * 5)
    table = SectionTable(("MEDIEVAL.WLD",), (*sections, *[empty] * 15, bonus))
    levels = rec.playable_levels(table)
    by_id = {level.level_id: level for level in levels}
    assert by_id["0.0"].kind == "story" and by_id["5.1"].kind == "boss"
    assert by_id["21.4"].kind == "bonus" and "6.0" not in by_id
    assert by_id["21.4"].play_args == ("--bonus", "5", "--record-tape")
    assert by_id["0.1"].play_args[:4] == ("--section", "0", "--sublevel", "1")
    cover = {
        c.level.level_id: c
        for c in rec.level_coverage(table, saved.parent, tmp_path / "none")
    }
    assert (cover["0.0"].local, cover["0.0"].local_completed, cover["0.0"].committed) == (1, 1, 0)
    assert cover["0.0"].covered and not cover["0.1"].covered


def test_the_rec_mark_draws_in_the_corner_only() -> None:
    for scale in (1, 2):
        frame = Frame(320 * scale, 240 * scale)
        frame.scale = scale
        before = list(frame.pixels)
        draw_rec_mark(frame)
        changed = [i for i, (a, b) in enumerate(zip(before, frame.pixels)) if a != b]
        assert changed
        assert min(i % frame.width for i in changed) > frame.width - 40 * scale
        assert min(i // frame.width for i in changed) > frame.height - 16 * scale


# --- the real ``play`` loop -----------------------------------------------------------------


class _Keys:
    """A window that holds Right; it remembers the last presented frame."""

    last: Frame | None = None

    def __init__(self, source_size, surface_size, **_kw) -> None:
        self.source_size = source_size
        self.layout = sdl_window.plan_layout(source_size, surface_size)

    def set_source_size(self, size) -> None:
        self.source_size = size

    def present(self, frame) -> None:
        type(self).last = frame

    def poll_input(self):
        return frozenset({keys.SDLK_RIGHT}), frozenset(), False

    def set_title(self, title) -> None:
        pass

    def close(self) -> None:
        pass


def _play(tmp_path: Path, monkeypatch, *extra: str) -> Path:
    root = build_install(tmp_path / "game")
    monkeypatch.setenv("LOMAX_RECORDINGS_DIR", str(tmp_path / "rec"))
    monkeypatch.setattr(cli, "Window", _Keys)
    assert cli.main(["play", str(root), "--seconds", "1", "--no-sound", *extra]) == 0
    return root


def test_play_records_only_when_asked(tmp_path: Path, monkeypatch) -> None:
    _play(tmp_path, monkeypatch)
    assert not (tmp_path / "rec").exists()


def test_play_record_tape_writes_a_replayable_attempt(tmp_path: Path, monkeypatch, capsys) -> None:
    root = _play(tmp_path, monkeypatch, "--record-tape", "--widescreen", "16:9")
    (saved,) = (tmp_path / "rec").glob("*.json")
    data = _read(saved)
    assert len(data["hero"]) == 60 and data["outcome"] == "quit"
    assert tapes.rle_decode(data["keys"])[-1] == tapes.word_from_names(["right"])
    assert tapes.main([str(saved), "--game-dir", str(root)]) == 0, capsys.readouterr().out
    marked = _Keys.last
    assert marked is not None
    corner = [marked.pixel(x, y) for x in range(marked.width - 40, marked.width)
              for y in range(marked.height - 16, marked.height)]
    assert pack_rgb565(230, 30, 30) in corner
