"""E2E-2: the launcher's recordings (list, coverage, verify, delete, export).  Synthetic only."""

from __future__ import annotations

import json
import time
import zipfile
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.engine import Input, run_slice
from lomax_modern.engine import recording as rec
from lomax_modern.exe_tables import SectionEntry, SectionTable
from lomax_modern.launcher import core, recordings
from tests.unit.test_solve import EXIT_ENTRY, START_ENTRY, _level


@pytest.fixture(autouse=True)
def _subprocess_imports_this_tree(monkeypatch):
    """The verify job starts ``python -m lomax_modern``."""
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[2] / "src"))


def _table() -> SectionTable:
    """Six two-part sections, fifteen more, and section 21 with the five bonus levels."""
    sections = [SectionEntry(0b111, 0, 0, ((0,), (1,)))] * 6
    empty = SectionEntry(0, 0, 0, ((0,),))
    bonus = SectionEntry(1, 0, 0, ((0,),) * 5)
    return SectionTable(("MEDIEVAL.WLD",), (*sections, *[empty] * 15, bonus))


def _record(folder: Path, path: Path, script, ticks: int) -> Path:
    recorder = rec.Recorder(folder)
    run_slice(
        path.parent.parent, world_path=path, max_ticks=ticks, script=script,
        recorder=recorder, entry=True, skip_entry=True,
    )  # fmt: skip
    (saved,) = recorder.saved
    return saved


@pytest.fixture
def played(tmp_path: Path):
    """``(game, folder, completed file, quit file)`` of a flat synthetic level."""
    _, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    folder = tmp_path / "rec"
    done = _record(folder, path, lambda *_: Input(right=True), 900)
    quit_ = _record(folder, path, lambda *_: Input(), 30)
    return path.parent.parent, folder, done, quit_


def _entries(folder: Path) -> dict[str, recordings.Entry]:
    return {e.outcome: e for e in recordings.scan(folder)}


def _level_of(level_id: str, name: str = "LEVEL 1") -> recordings.Level:
    return recordings.Level(rec.PlayableLevel(level_id, 0, 0, "story"), name)


def test_the_list_has_what_the_window_shows(played) -> None:
    _, folder, done, _ = played
    (folder / "broken.json").write_text("{", encoding="utf-8")
    entries = _entries(folder)
    assert sorted(entries) == ["completed", "quit"]
    entry = entries["completed"]
    data = json.loads(done.read_text(encoding="utf-8"))
    assert (entry.level_id, entry.ticks) == (data["level"], len(data["hero"]))
    assert entry.commit == data["build"]["commit"]
    assert entry.date[:4] == time.strftime("%Y") and len(entry.date) == 16
    assert entry.length == f"0:{round(entry.ticks / 60):02d}"


def test_coverage_needs_a_completed_recording_that_replays(played, tmp_path: Path) -> None:
    game, folder, _, _ = played
    entries = _entries(folder)
    level_id = entries["completed"].level_id
    levels = [_level_of(level_id, "A"), _level_of("9.9", "B")]
    verdicts = recordings.Verdicts(folder, str(game))

    def statuses(chosen):
        rows = recordings.coverage(levels, chosen, verdicts.of(chosen))
        return [r.status for r in rows]

    assert statuses(entries.values()) == ["unchecked", "none"]
    assert statuses([entries["quit"]]) == ["failed", "none"]
    verdicts.put(entries["completed"], recordings.Verdict(False, 7, "the hero differs"))
    assert statuses(entries.values()) == ["failed", "none"]
    verdicts.put(entries["completed"], recordings.Verdict(True))
    assert statuses(entries.values()) == ["covered", "none"]
    rows = recordings.coverage(levels, entries.values(), verdicts.of(entries.values()))
    assert recordings.summary(rows) == "1 of 2 levels covered, missing: B"


def test_a_kept_result_is_dropped_by_another_build_game_or_file(played, monkeypatch) -> None:
    game, folder, done, _ = played
    entry = _entries(folder)["completed"]
    recordings.Verdicts(folder, str(game)).put(entry, recordings.Verdict(True))
    assert recordings.Verdicts(folder, str(game)).get(entry).passed
    assert recordings.Verdicts(folder, "elsewhere").get(entry) is None
    done.write_text(done.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert recordings.Verdicts(folder, str(game)).get(_entries(folder)["completed"]) is None
    monkeypatch.setattr(recordings, "commit_id", lambda: "abc1234")
    assert recordings.Verdicts(folder, str(game)).get(entry) is None
    # and the cache is not picked up as a recording or a tape
    assert (folder / recordings.CACHE_NAME).is_file()
    assert len(recordings.scan(folder)) == 2


def _finish(job: recordings.VerifyJob) -> list:
    results, over = [], False
    deadline = time.monotonic() + 120
    while not over:
        assert time.monotonic() < deadline, "the verify job did not end"
        new, over = job.poll()
        results += new
        time.sleep(0.02)
    return results


def test_the_verify_job_runs_in_another_process_and_names_the_tick(played) -> None:
    game, folder, done, _ = played
    data = json.loads(done.read_text(encoding="utf-8"))
    data["hero"][40] ^= 1
    (folder / "changed.json").write_text(json.dumps(data), encoding="utf-8")
    by_name = {e.path.name: e for e in recordings.scan(folder)}
    chosen = [by_name[done.name], by_name["changed.json"]]
    results = _finish(recordings.VerifyJob(str(game), chosen))
    assert [entry for entry, _ in results] == chosen
    good, bad = (verdict for _, verdict in results)
    assert (good.passed, good.text) == (True, "pass")
    assert (bad.passed, bad.failed_tick, bad.text) == (False, 41, "FAIL at tick 41")


def test_a_level_that_cannot_load_is_cannot_check_not_a_failure(played, tmp_path: Path) -> None:
    _, folder, _, _ = played
    entry = _entries(folder)["completed"]
    ((_, verdict),) = _finish(recordings.VerifyJob(str(tmp_path / "nothing"), [entry]))
    assert verdict.passed is None and verdict.reason


def test_a_stopped_job_leaves_no_process(played) -> None:
    game, folder, _, _ = played
    job = recordings.VerifyJob(str(game), recordings.scan(folder))
    job.stop()
    assert job.process.poll() is not None


def test_a_frozen_build_runs_its_own_exe(tmp_path: Path) -> None:
    argv = recordings.verify_argv(
        "-g", tmp_path / "l", tmp_path / "o", frozen=True, executable="APP"
    )
    assert argv[:3] == ["APP", "verify-recordings", "--game-dir=-g"]
    args = cli.build_parser().parse_args(argv[1:])
    assert args.game_dir == "-g" and args.no_log and args.paths == []


def test_the_command_refuses_to_write_into_the_game(played) -> None:
    game, _, done, _ = played
    out = game / "results.txt"
    args = ["verify-recordings", "--game-dir", str(game), "--out", str(out), str(done), "--no-log"]
    assert cli.main(args) == 2
    assert not out.exists()


def test_delete_removes_only_the_users_files(played) -> None:
    game, folder, done, quit_ = played
    entries = _entries(folder)
    verdicts = recordings.Verdicts(folder, str(game))
    verdicts.put(entries["completed"], recordings.Verdict(True))
    shipped = recordings.scan(folder, committed=True)
    assert recordings.delete(shipped, verdicts) == []
    assert done.exists() and quit_.exists()
    assert recordings.delete([entries["completed"]], verdicts) == []
    assert not done.exists() and quit_.exists()
    assert recordings.Verdicts(folder, str(game)).get(entries["completed"]) is None


def test_the_export_holds_only_known_fields_and_still_replays(played, tmp_path: Path) -> None:
    game, folder, done, _ = played
    data = json.loads(done.read_text(encoding="utf-8"))
    data["note"] = "secret-name"
    data["load"]["path"] = "/home/secret-name"
    data["result"]["who"] = "secret-name"
    data["platform"] = "secret-name"
    data["build"] = {"commit": "secret-name", "version": "secret-name", "host": "secret-name"}
    renamed = folder / "secret-name.json"
    done.rename(renamed)
    renamed.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    entries = recordings.scan(folder)
    path, count = recordings.export_zip(entries, out, str(game))
    assert count == 2 and path.parent == out
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        texts = [archive.read(name).decode() for name in names]
    assert not any("secret-name" in text for text in [*names, *texts, path.name])
    completed = next(t for n, t in zip(names, texts) if "-completed" in n)
    level = rec.load_recording_level(game, rec.parse_recording(completed))
    result = rec.replay(rec.parse_recording(completed), level)
    assert result.passed, result.reason
    second, _ = recordings.export_zip(entries, out, str(game))
    assert second != path and path.exists()


def test_the_export_refuses_the_game_folder(played) -> None:
    game, folder, _, _ = played
    with pytest.raises(ValueError, match="outside the game folder"):
        recordings.export_zip(recordings.scan(folder), game, str(game))
    assert not list(game.glob("*.zip"))


def test_a_run_says_whether_it_counted(played) -> None:
    _, folder, _, _ = played
    entries = _entries(folder)
    level_id = entries["completed"].level_id
    names = {level_id: "LEVEL 1"}
    report = recordings.run_report
    assert report([entries["completed"]], names, level_id).startswith("LEVEL 1: completed.")
    assert "did NOT count, the level was not completed" in report(
        [entries["quit"]], names, level_id
    )
    assert "did NOT count, nothing" in report([], names, level_id)
    assert report([entries["quit"]], names, None) == "Recorded LEVEL 1: quit."


def test_record_my_play_is_off_by_default_and_adds_the_flag() -> None:
    off = core.LauncherSettings(game_dir="/g")
    assert off.record_play is False and "record_play" not in off.to_mapping()
    on = core.LauncherSettings(game_dir="/g", record_play=True)
    assert core.LauncherSettings.from_mapping(on.to_mapping()) == on
    for settings, expected in ((off, False), (on, True)):
        for keywords in ({}, {"start_at_level": True}, {"new_game": True}):
            argv = core.play_argv(settings, frozen=False, executable="PY", **keywords)
            assert ("--record-tape" in argv) is expected
            args = cli.build_parser().parse_args(argv[3:])
            assert args.record_tape is expected
            # recording is not a level option: Play keeps the map and the save
            if not keywords:
                assert not cli._level_options(args)


def test_the_levels_come_from_the_table_and_are_named_like_the_map() -> None:
    table = _table()
    named = recordings.levels(table)
    by_id = {level.level_id: level.name for level in named}
    assert [level.level_id for level in named] == [
        level.level_id for level in rec.playable_levels(table)
    ]
    assert by_id["0.0"].startswith("LEVEL 1, part 1 (")
    assert by_id["5.1"].startswith("LEVEL 6, boss (")
    assert by_id["21.0"] == "Bonus level 1"
    assert len(set(by_id.values())) == len(by_id)
