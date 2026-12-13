"""``play`` runs until the user quits (FIX-E).  Synthetic install, fake window."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.cli import build_parser, main
from lomax_modern.engine import run as run_mod
from lomax_modern.engine.entities import Input
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow


def _window_class(created: list, *, quit_at=None, raise_at=None, hook=None):
    class W(_FakeWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

        def poll_input(self):
            self.poll_count += 1
            if raise_at is not None and self.poll_count == raise_at:
                raise KeyboardInterrupt
            if hook is not None:
                hook(self)
            return frozenset(), frozenset(), quit_at is not None and self.poll_count >= quit_at

    return W


def test_play_parses_either_arg_order_and_is_uncapped() -> None:
    parser = build_parser()
    a = parser.parse_args(["play", "/g", "--section", "0", "--sublevel", "0"])
    b = parser.parse_args(["play", "--section", "0", "--sublevel", "0", "/g"])
    for args in (a, b):
        assert args.game_dir == "/g"
        assert (args.section, args.sublevel) == (0, 0)
        assert args.seconds is None


def test_play_uncapped_runs_until_quit(tmp_path, monkeypatch, capsys) -> None:
    root = build_install(tmp_path / "game")
    created: list = []
    monkeypatch.setattr(cli, "Window", _window_class(created, quit_at=400))
    monkeypatch.setattr(time, "sleep", lambda *_: None)

    code = main(["play", str(root)])

    assert code == 0
    assert created[-1].closed
    assert created[-1].poll_count == 400
    assert len(created[-1].presented) == 400  # the quit tick presents, then stops
    assert "play:" in capsys.readouterr().out


def test_play_keyboard_interrupt_exits_cleanly(tmp_path, monkeypatch, capsys) -> None:
    root = build_install(tmp_path / "game")
    created: list = []
    monkeypatch.setattr(cli, "Window", _window_class(created, raise_at=5))
    monkeypatch.setattr(time, "sleep", lambda *_: None)

    code = main(["play", str(root)])

    assert code == 0
    assert created[-1].closed
    assert "play:" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("attr", "line"),
    [
        ("game_over", "game over: press Esc to quit"),
        ("complete", "level complete: press Esc to quit"),
    ],
)
def test_play_end_state_keeps_running_and_announces_once(
    tmp_path, monkeypatch, capsys, attr, line
) -> None:
    root = build_install(tmp_path / "game")
    created: list = []
    holder: dict = {}

    def hook(window):
        if window.poll_count == 10:
            setattr(holder["state"], attr, True)

    monkeypatch.setattr(cli, "Window", _window_class(created, quit_at=60, hook=hook))
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    real = cli.run_slice

    def spy(*args, **kwargs):
        inner = kwargs["script"]

        def script(tick, state):
            holder["state"] = state
            return inner(tick, state)

        kwargs["script"] = script
        return real(*args, **kwargs)

    monkeypatch.setattr(cli, "run_slice", spy)

    code = main(["play", str(root), "--no-end-dialog"])
    out = capsys.readouterr().out

    assert code == 0
    assert len(created[-1].presented) == 60  # ran past the end state to the quit
    assert out.count(line) == 1


def test_run_slice_stop_on_end(tmp_path) -> None:
    root = build_install(tmp_path / "game")
    world = next(p for p in Path(root).rglob("*") if p.suffix.lower() == ".wld")

    def forced(flag):
        def script(tick, state):
            if tick == 3:
                setattr(state, flag, True)
            return Input()

        return script

    for flag in ("complete", "game_over"):
        stop, _ = run_mod.run_slice(root, world_path=world, max_ticks=20, script=forced(flag))
        cont, _ = run_mod.run_slice(
            root, world_path=world, max_ticks=20, script=forced(flag), stop_on_end=False
        )
        assert stop.ticks == 4
        assert cont.ticks == 20
