"""FL61 entry points: no tkinter at import, ``launcher --report``, no-argument dispatch."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from lomax_modern import launcher
from lomax_modern.cli import main
from tests.unit.test_launcher_core import _install

SRC = Path(__file__).resolve().parents[2] / "src"


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch) -> None:
    """Never read the developer's config, home folder or game."""
    monkeypatch.setenv("LOMAX_CONFIG", str(tmp_path / "cfg" / "config.json"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)


def test_import_does_not_load_tkinter() -> None:
    code = (
        "import sys, lomax_modern.launcher, lomax_modern.launcher.core, "
        "lomax_modern.cli; assert 'tkinter' not in sys.modules"
    )
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    subprocess.run([sys.executable, "-c", code], check=True, env=env)


@pytest.mark.parametrize(
    "entry", [lambda: main(["launcher"]), lambda: launcher.main([])]
)
def test_missing_tkinter_is_one_line(monkeypatch, capsys, entry) -> None:
    def missing():
        raise ModuleNotFoundError("No module named 'tkinter'", name="tkinter")

    monkeypatch.setattr(launcher, "_import_gui", missing)
    assert entry() == 2
    assert capsys.readouterr().err == (
        "launcher: tkinter is not installed; install it (Fedora: sudo dnf install "
        "python3-tkinter, Debian/Ubuntu: sudo apt install python3-tk) or use the "
        "command line (lomax-modern --help)\n"
    )


def test_report_on_a_synthetic_install(tmp_path: Path, capsys) -> None:
    game = _install(tmp_path / "game")
    assert main(["launcher", "--report", "--game-dir", str(game)]) == 0
    out = capsys.readouterr().out
    assert "Install: OK" in out and "1 of 67 readable" in out
    assert "music: not found, the game will run without music" in out
    assert not (tmp_path / "cfg").exists()  # a report writes nothing


def test_report_honours_the_environment(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("LOMAX_GAME_DIR", str(_install(tmp_path / "game")))
    assert main(["launcher", "--report"]) == 0
    assert "Install: OK" in capsys.readouterr().out


def test_report_fails_on_a_bad_install_or_config(tmp_path: Path, capsys) -> None:
    assert main(["launcher", "--report", "--game-dir", str(tmp_path / "no")]) == 1
    assert "folder not found" in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert main(["launcher", "--report", "--config", str(bad)]) == 2
    assert "invalid JSON" in capsys.readouterr().err


def test_no_arguments_without_a_display_prints_usage(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(sys, "argv", ["lomax-modern"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("usage: lomax-modern") and "required: command" in err


@pytest.mark.parametrize("frozen", [False, True])
def test_no_arguments_opens_the_launcher(monkeypatch, frozen: bool) -> None:
    calls = []
    monkeypatch.setattr(launcher, "main", lambda argv: calls.append(argv) or 0)
    monkeypatch.setattr(launcher, "gui_available", lambda: not frozen)
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(sys, "argv", ["lomax-modern"])
    assert main() == 0
    assert calls == [[]]


def test_gui_available_needs_a_display_and_tkinter(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "tkinter", None)  # import raises ImportError
    assert not launcher.gui_available({"DISPLAY": ":0"}, "linux")
    assert not launcher.gui_available({}, "win32")
    monkeypatch.setitem(sys.modules, "tkinter", object())
    assert launcher.gui_available({"WAYLAND_DISPLAY": "w"}, "linux")
    assert launcher.gui_available({}, "darwin")
    assert not launcher.gui_available({}, "linux")


def test_gui_smoke(tmp_path: Path) -> None:
    tk = pytest.importorskip("tkinter")
    if sys.platform not in ("win32", "darwin") and not os.environ.get("DISPLAY"):
        pytest.skip("no display")
    from lomax_modern.launcher import gui

    root = tk.Tk()
    app = gui.Launcher(
        root, tmp_path / "cfg.json", game_dir=str(_install(tmp_path / "game"))
    )
    root.update()
    app.close()
    assert (tmp_path / "cfg.json").is_file()
