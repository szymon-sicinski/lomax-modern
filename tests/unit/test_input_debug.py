"""``play --debug-input``: report lines and wiring.  Synthetic fixtures only."""

from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import cli
from lomax_modern.cli import build_parser, main
from lomax_modern.engine.entities import Input
from lomax_modern.input import SDLK_e
from lomax_modern.input_debug import InputDebugger, throw_gate_reason
from lomax_modern.sdl_window import SDL_KEYDOWN, SDL_KEYUP
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_contact import _state

THROW = Input(throw=True)


def _debugger(name: str = "E") -> tuple[InputDebugger, list[str]]:
    lines: list[str] = []
    return InputDebugger(lambda _sym: name, emit=lines.append), lines


@pytest.mark.parametrize(("name", "label"), [("E", " (E)"), ("", "")])
def test_key_lines_skip_repeats(name: str, label: str) -> None:
    debug, lines = _debugger(name)
    events = [
        (SDL_KEYDOWN, 0x65, 8, 0),
        (SDL_KEYDOWN, 0x65, 8, 1),
        (SDL_KEYUP, 0x65, 8, 0),
    ]
    debug.before_tick(events, Input(), None)
    assert lines == [
        f"key down sym=0x65{label} scancode=8",
        f"key up sym=0x65{label} scancode=8",
        f"note: {name or '0x65'} tap shorter than one tick (down and up in the same poll)",
    ]


def test_no_tap_note_for_a_press_spanning_polls() -> None:
    debug, lines = _debugger()
    debug.before_tick([(SDL_KEYDOWN, 0x65, 8, 0)], Input(), None)
    debug.before_tick([(SDL_KEYUP, 0x65, 8, 0)], Input(), None)
    # Release then press again, and another key's release, are not taps either.
    events = [
        (SDL_KEYUP, 0x65, 8, 0),
        (SDL_KEYDOWN, 0x65, 8, 0),
        (SDL_KEYUP, 0x20, 44, 0),
    ]
    debug.before_tick(events, Input(), None)
    assert not [line for line in lines if line.startswith("note:")]


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0.083, ["poll: 83 ms since the last tick"]), (0.040, [])],
)
def test_slow_poll_line(seconds: float, expected: list[str]) -> None:
    lines: list[str] = []
    times = iter([100.0, 100.0 + seconds])
    debug = InputDebugger(lambda _sym: "", emit=lines.append, clock=lambda: next(times))
    debug.before_tick([], Input(), None)
    assert lines == []
    debug.before_tick([], Input(), None)
    assert lines == expected


def test_input_lines_only_on_change() -> None:
    debug, lines = _debugger()
    for inp in (
        Input(),
        Input(run=True, jump=True, left=True),
        Input(run=True, jump=True, left=True),
        Input(),
    ):
        debug.before_tick([], inp, None)
    assert lines == ["input: left jump run", "input: (none)"]


def test_default_emit_goes_to_stderr(capsys: pytest.CaptureFixture) -> None:
    InputDebugger(lambda _sym: "").before_tick([], Input(up=True), None)
    assert capsys.readouterr() == ("", "input: up\n")


def _press(state) -> list[str]:
    """Press throw for one real engine tick; return the ``throw:`` lines."""
    debug, lines = _debugger()
    debug.before_tick([], THROW, state)
    state.tick(THROW)
    debug.after_tick(state)
    debug.before_tick([], THROW, state)  # held: no second edge
    state.tick(THROW)
    debug.after_tick(state)
    return [line for line in lines if line.startswith("throw:")]


def test_throw_started(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.helmet = True
    assert throw_gate_reason(state) is None
    assert _press(state) == ["throw: started"]


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        ({"helmet": False}, "no helmet"),
        ({"death_timer": 500, "hurt_timer": 500}, "dying"),
        ({"hurt_timer": 100}, "hurt"),
        ({"game_over": True}, "blocked"),
    ],
)
def test_throw_ignored(tmp_path: Path, setup: dict, reason: str) -> None:
    state = _state(tmp_path)
    state.helmet = True
    for name, value in setup.items():
        setattr(state, name, value)
    state.player.throw_started = True  # stale flag from an earlier tick
    assert _press(state) == [f"throw: ignored ({reason})"]


def test_throw_ignored_while_already_throwing(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.helmet = True
    state.tick(THROW)
    state.tick(Input())
    assert state.player.throw_active
    assert _press(state) == ["throw: ignored (already throwing)"]


def test_blinking_hero_can_throw(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.helmet = True
    state.hurt_timer = -100
    assert _press(state) == ["throw: started"]


def _fake_state(**player) -> SimpleNamespace:
    fields = {"throw_active": False, "throw_started": False, "on_rope": False}
    return SimpleNamespace(
        death_timer=0,
        hurt_timer=0,
        game_over=False,
        entry=None,
        helmet=True,
        player=SimpleNamespace(**{**fields, **player}),
    )


@pytest.mark.parametrize(("on_rope", "reason"), [(True, "on rope"), (False, "blocked")])
def test_throw_the_tick_did_not_start(on_rope: bool, reason: str) -> None:
    debug, lines = _debugger()
    state = _fake_state(on_rope=on_rope)
    debug.before_tick([], THROW, state)
    debug.after_tick(state)
    assert lines[-1] == f"throw: ignored ({reason})"


def test_throw_on_rope_that_starts_is_reported_started() -> None:
    debug, lines = _debugger()
    state = _fake_state(on_rope=True)
    debug.before_tick([], THROW, state)
    state.player.throw_active = True
    debug.after_tick(state)
    assert lines[-1] == "throw: started"


def test_debug_input_flag_defaults_off() -> None:
    assert build_parser().parse_args(["play", "/tmp/game"]).debug_input is False


class _KeyWindow(_FakeWindow):
    """E goes down on the first poll and stays held."""

    def poll_input(self):
        self.poll_count += 1
        first = self.poll_count == 1
        self.last_key_events = [(SDL_KEYDOWN, SDLK_e, 8, 0)] if first else []
        return frozenset({SDLK_e}), frozenset(), False

    def key_name(self, _sym):
        return "E"


@pytest.mark.parametrize("flag", [True, False])
def test_play_wires_debug_input(tmp_path, monkeypatch, capsys, flag) -> None:
    root = build_install(tmp_path / "game")
    monkeypatch.setattr(cli, "Window", _KeyWindow)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    argv = ["play", str(root), "--seconds", "1", "--no-sound", "--skip-entry"]
    argv.append("--no-music")

    assert main(argv + (["--debug-input"] if flag else [])) == 0
    err = capsys.readouterr().err.splitlines()
    err = [line for line in err if not line.startswith("poll:")]  # real clock

    expected = [
        "debug-input: on (stderr)",
        "key down sym=0x65 (E) scancode=8",
        "input: throw",
        "throw: ignored (no helmet)",
    ]
    if flag:
        assert err == expected
    else:
        assert not set(err) & set(expected)
