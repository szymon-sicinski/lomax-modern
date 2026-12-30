"""Launcher logs (61 §2.8, L5): session log, latest log, clipboard, bundle, crash flag."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from lomax_modern import runlog
from lomax_modern.launcher import core
from lomax_modern.redact import Redactor

DEAD = 999_999_999  # above any pid limit: never a live process
STAMP = "2026-01-01 10:00:00.000"


def _run_log(
    folder: Path,
    when: str,
    *,
    flags: str = "play <game>",
    body: tuple[str, ...] = (),
    end: bool = True,
    pid: int = DEAD,
) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"lomax-20260101-{when}-{pid}.log"
    lines = [
        f"{STAMP} INFO lomax_modern: RUN START {path.stem}",
        f"{STAMP} INFO lomax_modern: flags: {flags}",
        f"{STAMP} INFO lomax_modern: env: (none)",
        *body,
    ]
    if end:
        lines.append(f"{STAMP} INFO lomax_modern: RUN END ok exit=0 duration=1.000s")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class Clipboard:
    text = "untouched"

    def clipboard_clear(self) -> None:
        self.text = ""

    def clipboard_append(self, text: str) -> None:
        self.text += text


# -- latest log and the tail ---------------------------------------------------


def test_latest_log_is_the_newest_run_that_is_not_a_launcher(tmp_path: Path) -> None:
    assert core.latest_log(None) is None
    assert core.latest_log(tmp_path / "absent") is None
    _run_log(tmp_path, "100000")
    game = _run_log(tmp_path, "110000")
    _run_log(tmp_path, "120000", flags="(none)")  # the frozen launcher exe
    _run_log(tmp_path, "130000", flags="launcher --config x")
    (tmp_path / "launcher-20260101-140000-1.log").write_text("x", encoding="utf-8")
    assert core.latest_log(tmp_path) == game
    tool = _run_log(tmp_path, "150000", flags="doctor")
    assert core.latest_log(tmp_path) == tool


def test_a_short_log_is_returned_whole(tmp_path: Path) -> None:
    path = _run_log(tmp_path, "100000", body=("one", "two"))
    assert core.log_tail_text(path) == path.read_text(encoding="utf-8")


def test_a_long_log_keeps_its_header_and_the_last_lines(tmp_path: Path) -> None:
    body = tuple(f"line {n}" for n in range(3000))
    path = _run_log(tmp_path, "100000", body=body, end=False)
    lines = core.log_tail_text(path).splitlines()
    assert lines[:3] == path.read_text(encoding="utf-8").splitlines()[:3]
    assert lines[3] == "[... 1000 earlier lines omitted]"
    assert lines[4:] == list(body[-2000:])


def test_the_omission_starts_one_line_over_the_limit(tmp_path: Path) -> None:
    body = tuple(f"line {n}" for n in range(10))
    path = _run_log(tmp_path, "100000", body=body, end=False)
    assert "omitted" not in core.log_tail_text(path, max_lines=10)
    assert "[... 1 earlier lines omitted]" in core.log_tail_text(path, max_lines=9)


def test_copy_latest_log_fills_the_clipboard_and_counts(tmp_path: Path) -> None:
    clipboard = Clipboard()
    assert core.copy_latest_log(tmp_path, clipboard) == "No game log yet."
    assert core.copy_latest_log(None, clipboard).startswith("No log")
    assert clipboard.text == "untouched"
    path = _run_log(tmp_path, "100000", body=("héllo",))
    assert core.copy_latest_log(tmp_path, clipboard) == "Copied 5 lines"
    assert clipboard.text == path.read_text(encoding="utf-8")


def test_copy_recovers_a_native_crash_dump_first(tmp_path: Path) -> None:
    path = _run_log(tmp_path, "100000", end=False)
    path.with_suffix(".fault").write_text("Fatal Python error: boom\n", encoding="utf-8")
    clipboard = Clipboard()
    core.copy_latest_log(tmp_path, clipboard)
    assert "Fatal Python error: boom" in clipboard.text


def test_recovering_faults_leaves_the_open_runs_dump_alone(tmp_path: Path) -> None:
    seen = []

    def command() -> int:
        runlog.recover_faults(tmp_path)
        seen.extend(tmp_path.glob("*.fault"))
        return 0

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("LOMAX_LOG_DIR", str(tmp_path))
        runlog.run(command, ["launcher"])
    assert len(seen) == 1


# -- bundle --------------------------------------------------------------------


def test_the_bundle_holds_report_run_log_and_launcher_log(tmp_path: Path) -> None:
    assert "(none)" in core.bundle_text("Report", None)
    _run_log(tmp_path, "100000", body=("older run",))
    _run_log(tmp_path, "110000", body=("newest run",))
    (tmp_path / "launcher-20260101-100000-5.log").write_text("old session", encoding="utf-8")
    (tmp_path / "launcher-20260101-110000-4.log").write_text("new session", encoding="utf-8")
    text = core.bundle_text("Report line", tmp_path)
    assert text.index("Report line") < text.index("newest run") < text.index("new session")
    assert "older run" not in text and "old session" not in text


def test_the_bundle_hides_home_user_machine_and_game_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home" / "zelda-marker"
    game = tmp_path / "secretshelf" / "LOMAX"
    for name, value in (
        ("HOME", str(home)),
        ("USERPROFILE", str(home)),
        ("USER", "zelda-marker"),
        ("USERNAME", "zelda-marker"),
        ("COMPUTERNAME", "QUARTZBOX77"),
    ):
        monkeypatch.setenv(name, value)
    private = f"{home}/x.cue on QUARTZBOX77 by zelda-marker in {game}/WORLDS"
    logs = tmp_path / "logs"
    _run_log(logs, "100000", body=(private,))
    (logs / "launcher-20260101-100000-5.log").write_text(private, encoding="utf-8")
    text = core.bundle_text(private, logs, game_dir=str(game))
    for secret in ("zelda-marker", "QUARTZBOX77", "secretshelf"):
        assert secret.lower() not in text.lower()
    assert text.count("<host>") == 3


def test_save_bundle_refuses_the_game_folder(tmp_path: Path) -> None:
    game = tmp_path / "game"
    (game / "WORLDS").mkdir(parents=True)
    with pytest.raises(core.ConfigError, match="inside the game folder"):
        core.save_bundle(game / core.BUNDLE_NAME, "x", str(game))
    assert not (game / core.BUNDLE_NAME).exists()
    core.save_bundle(tmp_path / core.BUNDLE_NAME, "héllo\n", str(game))
    assert (tmp_path / core.BUNDLE_NAME).read_text(encoding="utf-8") == "héllo\n"


# -- the session log -----------------------------------------------------------


def test_the_session_log_is_appended_and_redacted(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("COMPUTERNAME", "QUARTZBOX77")
    first = core.open_session_log(tmp_path, None)
    first.write("first QUARTZBOX77\n")
    first.close()
    again = core.open_session_log(tmp_path, None, first.path.name)
    again.write("second\n")
    again.close()
    assert first.path.name.startswith("launcher-") and first.path.suffix == ".log"
    assert first.path.read_text(encoding="utf-8") == "first <host>\nsecond\n"
    assert core.latest_log(tmp_path) is None  # not a run log


def test_the_session_log_stops_at_its_cap(tmp_path: Path) -> None:
    log = core.SessionLog(tmp_path / "s.log", Redactor(), cap=100)
    for _ in range(50):
        log.write("0123456789\n")
    log.close()
    text = log.path.read_text(encoding="utf-8")
    assert text.count("log truncated") == 1 and text.endswith("(cap 100 bytes)\n")
    assert len(text) < 150


def test_old_session_logs_are_swept(tmp_path: Path) -> None:
    run = _run_log(tmp_path, "100000")
    old = [tmp_path / f"launcher-20260101-1000{n:02d}-1.log" for n in range(15)]
    for path in old:
        path.write_text("x", encoding="utf-8")
    core.open_session_log(tmp_path, None).close()
    assert sorted(tmp_path.glob("launcher-*.log"))[:-1] == old[-(runlog.KEEP_RUNS - 1) :]
    assert run.exists()


def test_the_log_folder_is_refused_inside_the_game_folder(tmp_path: Path, monkeypatch) -> None:
    game = tmp_path / "game"
    (game / "WORLDS").mkdir(parents=True)
    monkeypatch.setenv("LOMAX_LOG_DIR", str(game / "logs"))
    assert core.launcher_log_dir(str(game)) is None
    monkeypatch.setenv("LOMAX_LOG_DIR", str(tmp_path / "logs"))
    assert core.launcher_log_dir(str(game)) == tmp_path / "logs"


# -- folder, crash flag, settings ----------------------------------------------


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
def test_open_folder_creates_it_and_uses_the_platform_opener(tmp_path: Path, platform) -> None:
    folder = tmp_path / "a" / "logs"
    calls = []
    core.open_folder(
        folder,
        platform=platform,
        startfile=lambda path: calls.append(["startfile", path]),
        spawn=calls.append,
    )
    opener = {"linux": "xdg-open", "darwin": "open", "win32": "startfile"}[platform]
    assert folder.is_dir() and calls == [[opener, str(folder)]]


def test_a_run_without_an_end_is_flagged_until_a_later_clean_run(tmp_path: Path) -> None:
    assert core.crashed_run(tmp_path) is None
    crashed = _run_log(tmp_path, "100000", end=False)
    # the launcher's own, still open run log is not evidence of anything
    _run_log(tmp_path, "110000", flags="(none)", end=False, pid=os.getpid())
    assert core.crashed_run(tmp_path) == crashed
    flagged = core.log_status(tmp_path, crashed)
    assert "PREVIOUS RUN" in flagged and crashed.name in flagged
    _run_log(tmp_path, "120000")
    assert core.crashed_run(tmp_path) is None
    assert core.log_status(tmp_path, None) == f"Logs: {tmp_path}"
    assert "not written" in core.log_status(None, None)


def test_debug_log_is_an_additive_setting_passed_to_play() -> None:
    old = core.LauncherSettings.from_mapping({"game_dir": "g"})
    assert old.debug_log is False and "debug_log" not in old.to_mapping()
    assert "--log-level" not in core.play_argv(old)
    for modern in (True, False):
        on = core.LauncherSettings(game_dir="g", modern=modern, debug_log=True)
        assert core.LauncherSettings.from_mapping(on.to_mapping()) == on
        argv = core.play_argv(on, frozen=True, executable=sys.executable)
        assert argv[-2:] == ["--log-level", "debug"]
    with pytest.raises(core.ConfigError, match="debug_log"):
        core.LauncherSettings.from_mapping({"debug_log": "yes"})


def test_play_accepts_the_launchers_debug_argv() -> None:
    from lomax_modern import cli

    on = core.LauncherSettings(game_dir="g", debug_log=True)
    argv = core.play_argv(on, frozen=True)[1:]
    assert cli.build_parser().parse_args(argv).log_level == "debug"
