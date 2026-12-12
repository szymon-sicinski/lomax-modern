"""FL62: std streams of a windowed frozen exe, and the per-user log folder."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from lomax_modern import _console


def test_user_data_dir_per_platform() -> None:
    assert _console.user_data_dir({"LOCALAPPDATA": "/L"}, "win32") == Path(
        "/L/lomax-modern"
    )
    assert _console.user_data_dir({"XDG_STATE_HOME": "/x"}, "linux") == Path(
        "/x/lomax-modern"
    )
    home = Path.home()
    assert _console.user_data_dir({}, "linux") == home / ".local/state/lomax-modern"
    assert _console.user_data_dir({}, "win32") == home / "AppData/Local/lomax-modern"


def test_none_streams_go_to_devnull_when_not_frozen(monkeypatch, tmp_path) -> None:
    for name in ("stdin", "stdout", "stderr"):
        monkeypatch.setattr(sys, name, None)
    _console.ensure_std_streams(frozen=False, log_dir=tmp_path)
    print("hello", file=sys.stdout)
    print("oops", file=sys.stderr)
    assert sys.stdin.read() == ""
    assert not (tmp_path / "launcher.log").exists()
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.close()


def test_frozen_windowed_logs_to_a_file(monkeypatch, tmp_path) -> None:
    for name in ("stdin", "stdout", "stderr"):
        monkeypatch.setattr(sys, name, None)
    folder = tmp_path / "state"
    _console.ensure_std_streams(frozen=True, log_dir=folder)
    print("héllo", file=sys.stdout)
    print("oops", file=sys.stderr)
    sys.stdout.flush()
    assert (folder / "launcher.log").read_text(encoding="utf-8") == "héllo\noops\n"
    sys.stdin.close()
    sys.stdout.close()


def test_existing_streams_are_untouched(monkeypatch, tmp_path) -> None:
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    _console.ensure_std_streams(frozen=True, log_dir=tmp_path)
    assert sys.stdout is out
    assert sys.stderr is err
    assert not (tmp_path / "launcher.log").exists()


def test_unwritable_log_falls_back_to_devnull(monkeypatch, tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    _console.ensure_std_streams(frozen=True, log_dir=blocker / "sub")
    print("fine")
    assert not (blocker / "sub").exists()
    sys.stdout.close()
    sys.stderr.close()
