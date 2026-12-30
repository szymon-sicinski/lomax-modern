"""Diagnostic lines of ``cli.py`` reach the run log; the console is as before (roadmap 61, L7).

One test or more per command slice.  Each asserts the exact console text and the log line.
Synthetic files only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.cli import main


@pytest.fixture
def logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "logs"
    monkeypatch.setenv("LOMAX_LOG_DIR", str(folder))
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)
    monkeypatch.delenv("LOMAX_CD_IMAGE", raising=False)
    return folder


def _logged(folder: Path) -> str:
    (path,) = folder.glob("lomax-*.log")
    return path.read_text(encoding="utf-8")


def _line(level: str, message: str) -> str:
    return f" {level} lomax_modern.cli: {message}"


# -- inspection commands -----------------------------------------------------


@pytest.mark.parametrize(
    "command", [["export", "nope.WLD", "--out", "o"], ["wldscan", "nope.WLD"]]
)
def test_missing_file_is_logged(logs: Path, capsys, command: list[str]) -> None:
    assert main(command) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", "error: not a file: nope.WLD\n")
    assert _line("ERROR", "error: not a file: nope.WLD") in _logged(logs)


@pytest.mark.parametrize("command", ["probe-anim-nmy", "probe-tiles"])
def test_probe_of_a_missing_folder_is_logged(logs: Path, capsys, command: str) -> None:
    assert main([command, "nowhere"]) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", "error: not a directory: nowhere\n")
    assert _line("ERROR", "error: not a directory: nowhere") in _logged(logs)


@pytest.mark.parametrize("command", ["doctor", "measure"])
def test_inventory_of_a_missing_folder_is_logged(logs: Path, capsys, command: str) -> None:
    assert main([command, "nowhere"]) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("error: ") and err.endswith("\n")
    assert _line("ERROR", err[:-1]) in _logged(logs)


def test_a_broken_world_is_logged(logs: Path, tmp_path: Path, capsys) -> None:
    broken = tmp_path / "BROKEN.WLD"
    broken.write_bytes(b"not a world")
    assert main(["wld", "roundtrip", str(broken)]) == 0
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("BROKEN.WLD: ERROR (")
    assert _line("ERROR", err[:-1]) in _logged(logs)
