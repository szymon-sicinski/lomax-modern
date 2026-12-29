"""DBG-1: the debug flags of ``play`` and ``slice`` (synthetic install only, no SDL2)."""

from __future__ import annotations

import itertools
import time
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.cli import build_parser, main
from lomax_modern.engine.debug import DebugOptions
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow

FLAGS = ("--debug-lives", "--debug-helmet", "--debug-spare", "--debug-weapons")


def _play_help() -> str:
    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    return sub.choices["play"].format_help()


def test_play_help_lists_the_flags_in_a_debug_group() -> None:
    text = _play_help()
    assert "debug (for testing" in text
    _, _, rest = text.partition("\n\n")  # the usage line names every flag anyway
    head, _, tail = rest.partition("debug (for testing")
    for flag in FLAGS:
        assert flag in tail and flag not in head


def test_the_flags_default_to_off_and_parse_on() -> None:
    args = build_parser().parse_args(["play", "/tmp/g"])
    assert not any(getattr(args, f[2:].replace("-", "_")) for f in FLAGS)
    args = build_parser().parse_args(["play", "/tmp/g", *FLAGS])
    assert all(getattr(args, f[2:].replace("-", "_")) for f in FLAGS)


def test_slice_has_the_same_flags() -> None:
    args = build_parser().parse_args(
        ["slice", "/tmp/g", "--debug-lives", "--debug-weapons"]
    )
    assert args.debug_lives and args.debug_weapons and not args.debug_helmet


@pytest.mark.parametrize("flag", FLAGS)
def test_play_refuses_authentic_with_any_debug_flag(tmp_path, capsys, flag) -> None:
    root = build_install(tmp_path / "game")
    code = main(["play", str(root), "--authentic", flag, "--seconds", "1"])
    err = capsys.readouterr().err
    assert code == 2
    assert "--authentic" in err and flag in err


def test_play_marks_the_run_on_stderr_the_title_and_the_hud(
    tmp_path, monkeypatch, capsys
) -> None:
    root = build_install(tmp_path / "game")
    created: list = []

    class RecordingWindow(_FakeWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.kwargs = kwargs
            created.append(self)

    monkeypatch.setattr(cli, "Window", RecordingWindow)
    clock = itertools.count(step=0.01)
    monkeypatch.setattr(cli, "_WINDOW_HUD_INTERVAL", 0.001)
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(time, "sleep", lambda *_: None)

    code = main(["play", str(root), "--seconds", "1", "--debug-lives", "--debug-spare"])
    cap = capsys.readouterr()
    assert code == 0, cap.out
    assert "debug: lives spare" in cap.err
    suffix = " [DEBUG: lives spare]"
    assert created[-1].kwargs["title"].endswith(suffix)
    assert created[-1].titles and all(t.endswith(suffix) for t in created[-1].titles)


def test_play_without_debug_flags_changes_nothing_visible(
    tmp_path, monkeypatch, capsys
) -> None:
    root = build_install(tmp_path / "game")
    created: list = []

    class RecordingWindow(_FakeWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.kwargs = kwargs
            created.append(self)

    monkeypatch.setattr(cli, "Window", RecordingWindow)
    clock = itertools.count(step=0.01)
    monkeypatch.setattr(cli, "_WINDOW_HUD_INTERVAL", 0.001)
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    assert main(["play", str(root), "--seconds", "1"]) == 0
    cap = capsys.readouterr()
    assert "debug" not in cap.err.lower() and "DEBUG" not in cap.out
    assert "title" not in created[-1].kwargs
    assert not any("DEBUG" in t for t in created[-1].titles)


def test_play_hands_the_options_to_the_engine(tmp_path, monkeypatch) -> None:
    root = build_install(tmp_path / "game")
    captured: dict = {}
    monkeypatch.setattr(cli, "Window", _FakeWindow)

    def stub_run_slice(*args, **kwargs):
        captured.update(kwargs)
        return (None, None)

    monkeypatch.setattr(cli, "run_slice", stub_run_slice)
    assert (
        main(["play", str(root), "--seconds", "1", "--debug-helmet", "--debug-weapons"])
        == 0
    )
    assert captured["debug"] == DebugOptions(helmet=True, weapons=True)


def test_slice_prints_a_debug_line_only_when_an_option_is_on(tmp_path, capsys) -> None:
    root = build_install(tmp_path / "game")
    assert main(["slice", str(root), "--ticks", "2"]) == 0
    assert "debug:" not in capsys.readouterr().out
    assert (
        main(["slice", str(root), "--ticks", "2", "--debug-lives", "--debug-helmet"])
        == 0
    )
    out = capsys.readouterr().out
    assert "debug: lives helmet" in out
    assert "helmet: worn at start" in out  # the one mechanism of --helmet is reused


@pytest.mark.parametrize("flag", FLAGS)
def test_slice_input_replay_refuses_every_debug_flag(tmp_path, capsys, flag) -> None:
    """Witnesses and replays are faithful-game evidence: never with a debug option."""
    root = build_install(tmp_path / "game")
    witness = tmp_path / "w.json"
    witness.write_text('{"mode": "skip-entry", "ticks": [[], []]}', encoding="utf-8")
    assert (
        main(["slice", str(root), "--input", str(witness)]) == 0
    )  # the witness itself is valid
    capsys.readouterr()
    code = main(["slice", str(root), "--input", str(witness), flag])
    cap = capsys.readouterr()
    assert code == 2
    assert "cannot be combined" in cap.err and flag in cap.err


def test_run_slice_applies_the_options_at_the_start(tmp_path: Path) -> None:
    from lomax_modern.engine import run_slice

    root = build_install(tmp_path / "game")
    report, _frame = run_slice(
        root,
        max_ticks=2,
        debug=DebugOptions(lives=True, helmet=True, spare=True, weapons=True),
    )
    assert report.debug == "debug: lives helmet spare weapons"
    assert "spare 1" in report.helmet and "counts 99 99 99 99 99 99" in report.helmet
    assert "debug: lives helmet spare weapons" in report.format()
