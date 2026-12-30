"""Diagnostic lines of ``cli.py`` reach the run log; the console is as before (roadmap 61, L7).

One test or more per command slice.  Each asserts the exact console text and the log line.
Synthetic files only.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.cli import main
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_cli_play_map import Play, game, save_path  # noqa: F401 - fixtures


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


# -- slice, solve, gif (with the argument checks they share) -----------------


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["slice", "--sublevel", "1"], "error: --sublevel needs --section"),
        (["slice", "--out", "o"], "error: --out DIR is only used with --frames N"),
        (["slice", "nowhere"], "error: not a directory: nowhere"),
        (["solve", "nowhere", "--out", "w.json"], "error: not a directory: nowhere"),
        (["gif", "nowhere", "--out", "a.gif"], "error: not a directory: nowhere"),
    ],
)
def test_slice_solve_and_gif_refusals_are_logged(
    logs: Path, capsys, argv: list[str], message: str
) -> None:
    assert main(argv) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", message + "\n")
    assert _line("ERROR", message) in _logged(logs)


def test_a_section_without_the_exe_is_logged(logs: Path, tmp_path: Path, capsys) -> None:
    root = build_install(tmp_path / "game")
    assert main(["slice", str(root), "--section", "0"]) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("error: LOMAX.EXE does not have the expected")
    assert _line("ERROR", err[:-1]) in _logged(logs)


# -- present -----------------------------------------------------------------


def test_present_of_a_non_install_is_logged(logs: Path, tmp_path: Path, capsys) -> None:
    folder = tmp_path / "empty"
    folder.mkdir()
    assert main(["present", str(folder)]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert f"error: not an unpacked Lomax game directory: {folder}\nhint: present " in err
    text = _logged(logs)
    assert _line("ERROR", "error: not an unpacked Lomax game directory: <game>") in text
    assert _line("WARNING", "install: <game>") in text  # the manifest
    assert _line("INFO", "hint: present expects the retail layout") in text
    assert str(folder) not in text


# -- window, window-selftest -------------------------------------------------


def test_a_failed_selftest_is_logged(logs: Path, capsys, monkeypatch) -> None:
    def fail() -> list[str]:
        raise sdl_window.SDL2Error("no video")

    monkeypatch.setattr(sdl_window, "run_selftest", fail)
    assert main(["window-selftest"]) == 1
    out, err = capsys.readouterr()
    assert (out, err) == ("", "window-selftest: no video\n")
    assert _line("ERROR", "window-selftest: no video") in _logged(logs)


@pytest.mark.parametrize("missing", [True, False])
def test_a_window_that_cannot_open_is_logged(
    logs: Path, tmp_path: Path, capsys, monkeypatch, missing: bool
) -> None:
    def refuse(*_args, **_kwargs):
        if missing:
            raise sdl_window.SDL2MissingError(sdl_window.MISSING_SDL2_MESSAGE)
        raise sdl_window.SDL2Error("no video")

    monkeypatch.setattr(cli, "Window", refuse)
    assert main(["window", str(build_install(tmp_path / "game"))]) == 1
    out, err = capsys.readouterr()
    if missing:  # on stdout, as before
        message = sdl_window.MISSING_SDL2_MESSAGE
        assert out.endswith(f"\n{message}\n") and err == ""
    else:
        message = "error: cannot open the window: no video"
        assert err == message + "\n"
    assert _line("ERROR", message.splitlines()[0]) in _logged(logs)


# -- cdinfo ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "code", "message"),
    [
        (["cdinfo"], 1, "cdinfo: no CD image found (pass --cd-image PATH or set LOMAX_CD_IMAGE)"),
        (["cdinfo", "--levels"], 2, "cdinfo: --levels needs --game-dir or LOMAX_GAME_DIR"),
    ],
)
def test_cdinfo_refusals_are_logged(
    logs: Path, capsys, argv: list[str], code: int, message: str
) -> None:
    assert main(argv) == code
    out, err = capsys.readouterr()
    assert (out, err) == ("", message + "\n")
    assert _line("ERROR", message) in _logged(logs)


# -- anim-nmy, gnmy, anim-clip -----------------------------------------------


@pytest.mark.parametrize(
    "argv", [["anim-nmy"], ["gnmy"], ["anim-clip", "--name", "WALK", "--out", "o"]]
)
def test_animation_commands_without_a_game_dir_are_logged(
    logs: Path, capsys, argv: list[str]
) -> None:
    assert main(argv) == 2
    out, err = capsys.readouterr()
    message = "error: pass a game dir, or set LOMAX_GAME_DIR"
    assert (out, err) == ("", message + "\n")
    assert _line("ERROR", message) in _logged(logs)


# -- play --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--authentic", "--scanlines"], "error: --authentic cannot be combined with --scanlines"),
        (["--new-game", "--unlock-map"], "error: --new-game cannot be combined with --unlock-map"),
        (["--modelled-through", "x"], "error: --modelled-through "),
    ],
)
def test_play_refusals_are_logged(
    logs: Path, tmp_path: Path, capsys, argv: list[str], message: str
) -> None:
    assert main(["play", str(build_install(tmp_path / "game")), *argv]) == 2
    _, err = capsys.readouterr()
    assert err.startswith(message) and err.count("\n") == 1
    assert _line("ERROR", err[:-1]) in _logged(logs)


def test_the_no_map_note_and_the_qa_lines_are_logged(
    logs: Path, tmp_path: Path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(cli, "Window", _FakeWindow)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    game_dir = str(build_install(tmp_path / "game"))
    argv = ["play", game_dir, "--seconds", "1", "--no-sound", "--no-music", "--debug-lives"]
    assert main([*argv, "--unlock-map", "--sprite-scale", "4"]) == 0
    out, err = capsys.readouterr()
    (note,) = [line for line in out.splitlines() if line.startswith("note: no level map (")]
    assert note.endswith("); starting at the first level, the save is not used")
    text = _logged(logs)
    assert _line("WARNING", note) in text
    for level, line in (
        ("INFO", "debug: lives (QA options, not a faithful run)"),
        ("INFO", "debug: unlock-map (every modelled section is open; the save is not written)"),
        ("WARNING", "note: --unlock-map ignored (no level map); the save is not used"),
        ("WARNING", "sprite scale 4 may not reach 60 fps on this machine"),
    ):
        assert f"{line}\n" in err
        assert _line(level, line) in text
    assert "ERROR lomax_modern.cli" not in text
    # the closing report is a result, not a log line
    assert "play: " in out and "lomax_modern.cli: play: " not in text


def test_a_save_notice_is_logged(game, save_path, monkeypatch, logs, capsys) -> None:  # noqa: F811
    save_path.parent.mkdir(parents=True)
    save_path.write_text("{not json", encoding="utf-8")
    assert Play(monkeypatch, [None])(game) == 0
    out, err = capsys.readouterr()
    assert err.startswith("save: Save file ") and err.count("\n") == 1
    text = _logged(logs)
    assert " WARNING lomax_modern.cli: save: Save file " in text
    assert "map: open, sections 0..0 unlocked" in out
    assert "lomax_modern.cli: map: open" not in text  # the map flow logs its own line
