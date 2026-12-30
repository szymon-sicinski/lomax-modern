"""L1: the run log (docs/roadmap/61-logging-plan.md).  Synthetic files only."""

from __future__ import annotations

import faulthandler
import logging
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from lomax_modern import __version__, cli, runlog
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow

ROOT = Path(__file__).resolve().parents[2]
RECORD = "2026-01-01 00:00:00.000 INFO lomax_modern: "


@pytest.fixture
def logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "logs"
    monkeypatch.setenv("LOMAX_LOG_DIR", str(folder))
    return folder


def _only_log(folder: Path) -> str:
    (path,) = runlog.run_logs(folder)
    return path.read_text(encoding="utf-8")


def _fake_log(folder: Path, stamp: str, pid: int = 999999999, *, size: int = 0, body: str = ""):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"lomax-{stamp}-{pid}.log"
    path.write_bytes(body.encode() + b"x" * size)
    return path


def _run(command, **kw) -> int:
    return runlog.run(command, ["test", "--flag"], **kw)


# -- location ----------------------------------------------------------------


def test_log_dir_default_and_override(tmp_path: Path) -> None:
    assert runlog.log_dir({"XDG_STATE_HOME": str(tmp_path)}, "linux") == (
        tmp_path / "lomax-modern" / "logs"
    )
    assert runlog.log_dir({"LOCALAPPDATA": str(tmp_path)}, "win32") == (
        tmp_path / "lomax-modern" / "logs"
    )
    assert runlog.log_dir({"LOMAX_LOG_DIR": str(tmp_path / "o")}) == tmp_path / "o"


def test_log_dir_refuses_the_game_folder(tmp_path: Path) -> None:
    named = tmp_path / "named"
    env = {"LOMAX_LOG_DIR": str(named / "logs")}
    assert runlog.log_dir(env, game_dirs=[str(named)]) is None
    unnamed = tmp_path / "unnamed"
    unnamed.mkdir()
    (unnamed / "LOMAX.EXE").write_bytes(b"stub")
    assert runlog.log_dir({"LOMAX_LOG_DIR": str(unnamed / "a" / "b")}) is None


def test_refused_folder_runs_the_command_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    game = tmp_path / "game"
    game.mkdir()
    monkeypatch.setenv("LOMAX_LOG_DIR", str(game / "logs"))
    assert _run(lambda: 7, game_dirs=[str(game)]) == 7
    assert not list(game.iterdir())
    assert "no log written" in capsys.readouterr().err


def test_unwritable_folder_does_not_fail_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("LOMAX_LOG_DIR", str(tmp_path / "file" / "logs"))
    assert _run(lambda: 0) == 0
    assert "no log written" in capsys.readouterr().err


# -- one run -----------------------------------------------------------------


def test_name_header_markers_and_latest(logs: Path) -> None:
    assert _run(lambda: 0, config_path="/cfg/config.json") == 0
    (path,) = runlog.run_logs(logs)
    assert runlog._RUN_FILE.fullmatch(path.name).group(2) == str(os.getpid())
    assert (logs / "latest.log").read_text(encoding="utf-8") == path.name + "\n"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith(f"RUN START {path.stem}")
    text = "\n".join(lines)
    assert f"lomax-modern {__version__} commit {runlog.commit_id()}" in text
    for field in ("os: ", "python: ", ", arch ", "log level: info", "config: /cfg/config.json"):
        assert field in text
    assert "flags: test --flag" in text
    assert "RUN END ok exit=0 duration=" in lines[-1]


def test_same_second_same_process_gets_a_new_file(logs: Path, monkeypatch) -> None:
    monkeypatch.setattr(time, "strftime", lambda *_: "20260101-000000")
    _run(lambda: 0)
    _run(lambda: 0)
    pid = os.getpid()
    assert sorted(p.name for p in runlog.run_logs(logs)) == [
        f"lomax-20260101-000000-{pid}-1.log",
        f"lomax-20260101-000000-{pid}.log",
    ]


def test_nonzero_exit_and_system_exit_still_end(logs: Path) -> None:
    assert _run(lambda: 2) == 2
    assert "RUN END failed exit=2" in _only_log(logs)
    shutil.rmtree(logs)

    def leave() -> int:
        raise SystemExit("bad")

    with pytest.raises(SystemExit):
        _run(leave)
    assert "RUN END failed exit=1" in _only_log(logs)


def test_raise_logs_the_traceback_without_run_end_and_next_run_says_so(logs: Path) -> None:
    def boom() -> int:
        raise ValueError("kaboom")

    before = (sys.excepthook, threading.excepthook, faulthandler.is_enabled())
    with pytest.raises(ValueError, match="kaboom"):
        _run(boom)
    assert (sys.excepthook, threading.excepthook, faulthandler.is_enabled()) == before
    crashed = runlog.run_logs(logs)[0]
    text = crashed.read_text(encoding="utf-8")
    assert "RUN CRASH (main)" in text
    assert "Traceback" in text and "ValueError: kaboom" in text
    assert "RUN END" not in text

    _run(lambda: 0)
    second = runlog.run_logs(logs)[-1].read_text(encoding="utf-8")
    assert f"PREVIOUS RUN {crashed.name} ended without RUN END" in second
    _run(lambda: 0)
    assert "PREVIOUS RUN" not in runlog.run_logs(logs)[-1].read_text(encoding="utf-8")


def test_a_running_process_is_not_reported_as_crashed(logs: Path) -> None:
    start = RECORD + "RUN START x\n"
    dead = _fake_log(logs, "20260101-000000", body=start)
    _fake_log(logs, "20260101-000001", pid=os.getppid(), body=start)
    assert runlog.crashed_previous_run(logs) == dead


def test_thread_and_sys_excepthooks_write_run_crash(logs: Path, monkeypatch) -> None:
    seen = []
    monkeypatch.setattr(threading, "excepthook", lambda args: seen.append(args.exc_type))
    monkeypatch.setattr(sys, "excepthook", lambda kind, *_: seen.append(kind))

    def command() -> int:
        def die() -> None:
            raise KeyError("in-thread")

        thread = threading.Thread(target=die, name="worker-1")
        thread.start()
        thread.join()
        try:
            raise OSError("escaped")
        except OSError:
            sys.excepthook(*sys.exc_info())
        return 0

    _run(command)
    text = _only_log(logs)
    assert "RUN CRASH (thread worker-1)" in text and "KeyError: 'in-thread'" in text
    assert "RUN CRASH (main)" in text and "OSError: escaped" in text
    assert seen == [KeyError, OSError]


def test_native_crash_is_dumped_into_the_log(logs: Path) -> None:
    script = (
        "import faulthandler, sys; sys.path.insert(0, sys.argv[1]);"
        "from lomax_modern import runlog;"
        "runlog.run(lambda: faulthandler._sigsegv() or 0, [])"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, str(ROOT / "src")], capture_output=True, check=False
    )
    assert result.returncode != 0
    assert "Fatal Python error" not in _only_log(logs)  # not yet redacted
    runlog.recover_faults(logs)
    assert not list(logs.glob("*.fault"))
    text = _only_log(logs)
    assert "RUN START" in text and "Fatal Python error" in text
    assert "RUN END" not in text
    assert "native crash dump (faulthandler):" in text


# -- level -------------------------------------------------------------------


def test_level_flag_beats_environment(logs: Path, monkeypatch) -> None:
    assert runlog.level_from(None, {}) == logging.INFO
    assert runlog.level_from(None, {"LOMAX_LOG_LEVEL": "DEBUG"}) == logging.DEBUG
    assert runlog.level_from("info", {"LOMAX_LOG_LEVEL": "debug"}) == logging.INFO
    assert runlog.level_from(None, {"LOMAX_LOG_LEVEL": "loud"}) == logging.INFO

    def command() -> int:
        logging.getLogger("lomax_modern.child").debug("fine detail %d", 5)
        return 0

    _run(command)
    assert "fine detail" not in _only_log(logs)
    shutil.rmtree(logs)
    monkeypatch.setenv("LOMAX_LOG_LEVEL", "debug")
    _run(command)
    assert "DEBUG lomax_modern.child: fine detail 5" in _only_log(logs)


def test_disabled_writes_nothing(logs: Path, capsys) -> None:
    def command() -> int:
        logging.getLogger("lomax_modern").error("unseen")
        return 3

    assert _run(command, enabled=False) == 3
    assert not logs.exists()
    assert capsys.readouterr().err == ""


# -- size limits -------------------------------------------------------------


def test_sweep_by_count(tmp_path: Path) -> None:
    paths = [_fake_log(tmp_path, f"20260101-0000{n:02d}") for n in range(14)]
    other = tmp_path / "launcher.log"
    other.write_text("keep")
    runlog.sweep(tmp_path, 10, 10**9)
    assert runlog.run_logs(tmp_path) == paths[4:]
    assert other.exists()


def test_sweep_by_bytes(tmp_path: Path) -> None:
    paths = [_fake_log(tmp_path, f"20260101-0000{n:02d}", size=100) for n in range(5)]
    runlog.sweep(tmp_path, 10, 250)
    assert runlog.run_logs(tmp_path) == paths[3:]


def test_start_up_sweep_keeps_ten_runs_and_twenty_mebibytes(logs: Path) -> None:
    for n in range(14):
        _fake_log(logs, f"20260101-0000{n:02d}")
    _run(lambda: 0)
    assert len(runlog.run_logs(logs)) == 10
    shutil.rmtree(logs)
    for n in range(6):
        _fake_log(logs, f"20260101-0000{n:02d}", size=runlog.RUN_BYTES)
    _run(lambda: 0)
    kept = runlog.run_logs(logs)
    assert len(kept) == 4  # three full logs and this run
    assert sum(p.stat().st_size for p in kept) <= runlog.KEEP_BYTES


def test_run_cap_truncates_once_and_keeps_the_end(tmp_path: Path) -> None:
    record = runlog.RunLog(tmp_path, logging.INFO, cap=4000, reserve=1000)
    for n in range(200):
        runlog.log.info("line %d %s", n, "y" * 50)
    record.end(0)
    record.close()
    text = record.path.read_text(encoding="utf-8")
    assert text.count("log truncated (cap 4000 bytes)") == 1
    assert "line 199 " not in text
    assert "RUN END ok" in text.splitlines()[-1]
    assert record.path.stat().st_size <= 4000


def test_long_lines_are_cut(tmp_path: Path) -> None:
    record = runlog.RunLog(tmp_path, logging.INFO)
    runlog.log.info("%s\n%s", "a " * 2500, "short")
    record.close()
    lines = record.path.read_text(encoding="utf-8").splitlines()
    assert max(map(len, lines)) == runlog.LINE_CHARS
    assert lines[-2].endswith("…") and lines[-1] == "short"


def test_full_queue_drops_and_counts(tmp_path: Path, monkeypatch) -> None:
    gate, entered = threading.Event(), threading.Event()
    original = runlog._Writer.emit

    def slow(self, record) -> None:
        entered.set()
        gate.wait(5)
        original(self, record)

    monkeypatch.setattr(runlog._Writer, "emit", slow)
    record = runlog.RunLog(tmp_path, logging.INFO, queue_size=3)
    assert entered.wait(5)  # the writer is stuck on RUN START
    for n in range(8):
        runlog.log.info("burst %d", n)  # must return at once
    assert record.handler.dropped == 5
    gate.set()
    record.close()
    text = record.path.read_text(encoding="utf-8")
    assert "dropped 5 log lines" in text
    assert "burst 2" in text and "burst 3" not in text
    assert isinstance(record.handler.queue, queue.Queue)


def test_records_are_formatted_on_the_listener_thread(logs: Path) -> None:
    threads = []

    class Spy:
        def __str__(self) -> str:
            threads.append(threading.current_thread())
            return "spy"

    def command() -> int:
        runlog.log.info("%s", Spy())
        return 0

    _run(command)
    assert threads and threading.main_thread() not in threads


# -- commit id ---------------------------------------------------------------


def test_commit_id_in_a_checkout() -> None:
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    expected = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    if expected.returncode:
        pytest.skip("git cannot read this checkout")
    assert runlog.commit_id(frozen=False) == expected.stdout.strip()


def test_commit_id_frozen_reads_the_embedded_file(tmp_path: Path, monkeypatch) -> None:
    def no_git(*_a, **_k):
        raise AssertionError("a frozen build must not call git")

    monkeypatch.setattr(subprocess, "run", no_git)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert runlog.commit_id() == "unknown"
    (tmp_path / "lomax_modern").mkdir()
    (tmp_path / "lomax_modern" / runlog.BUILD_ID_NAME).write_text("abc1234\n")
    assert runlog.commit_id() == "abc1234"


def test_write_build_id_and_the_spec_bundles_it(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(runlog, "_git_commit", lambda root: "feed123")
    assert runlog.write_build_id(tmp_path, ROOT).read_text() == "feed123\n"
    spec = (ROOT / "build" / "lomax-modern.spec").read_text(encoding="utf-8")
    assert "write_build_id(" in spec and '(BUILD_ID, "lomax_modern")' in spec


# -- through cli.main --------------------------------------------------------


def _subparsers(parser):
    for action in parser._actions:
        if isinstance(action, cli.argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield name, child
                yield from ((f"{name} {sub}", p) for sub, p in _subparsers(child))


def test_every_subcommand_takes_the_log_options() -> None:
    found = dict(_subparsers(cli.build_parser()))
    assert "wld roundtrip" in found
    for name, parser in found.items():
        options = {o for a in parser._actions for o in a.option_strings}
        assert {"--log-level", "--no-log"} <= options, name
    args = cli.build_parser().parse_args(["wld", "--no-log", "roundtrip", "x.wld"])
    assert args.no_log  # the nested default does not undo the parent's value


def test_play_smoke_run_is_logged(logs: Path, tmp_path: Path, monkeypatch) -> None:
    game = build_install(tmp_path / "game")
    monkeypatch.setattr(cli, "Window", _FakeWindow)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    before = sorted(p.name for p in game.rglob("*"))
    argv = ["play", str(game), "--seconds", "1", "--log-level", "debug"]
    assert cli.main(argv) == 0
    text = _only_log(logs)
    assert f"lomax-modern {__version__} commit " in text
    assert "log level: debug" in text and "flags: play " in text and "config: " in text
    assert "RUN END ok exit=0 duration=" in text.splitlines()[-1]
    assert sorted(p.name for p in game.rglob("*")) == before


def test_play_that_raises_has_a_traceback_and_no_end(
    logs: Path, tmp_path: Path, monkeypatch
) -> None:
    game = build_install(tmp_path / "game")

    def broken(*_a, **_k):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(cli, "Window", _FakeWindow)
    monkeypatch.setattr(cli, "run_slice", broken)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        cli.main(["play", str(game), "--seconds", "1"])
    text = _only_log(logs)
    assert "Traceback" in text and "RuntimeError: synthetic failure" in text
    assert "RUN END" not in text


def test_no_log_on_the_command_line_writes_nothing(logs: Path, tmp_path: Path) -> None:
    game = build_install(tmp_path / "game")
    assert cli.main(["doctor", str(game), "--no-log"]) in (0, 1)
    assert not logs.exists()


def test_cli_refuses_to_log_inside_the_named_game_folder(tmp_path: Path, monkeypatch) -> None:
    game = tmp_path / "game"
    game.mkdir()
    monkeypatch.setenv("LOMAX_LOG_DIR", str(game / "logs"))
    cli.main(["doctor", str(game)])
    assert not (game / "logs").exists()
