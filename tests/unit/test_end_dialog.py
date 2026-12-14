"""FL63 end-of-demo dialog: layout, drawing, gate and the ``play`` wiring.  Synthetic only."""

from __future__ import annotations

import os
import time
import zlib
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern import end_dialog as ed
from lomax_modern.cli import build_parser, main
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entry import fast_forward_entry
from lomax_modern.engine.render import Frame, pack_rgb565
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow

KEY = frozenset({97})
NONE = frozenset()


def test_wrap_text() -> None:
    assert ed.wrap_text("aa bb cc", 5) == ["aa bb", "cc"]
    assert ed.wrap_text("abcdefgh", 3) == ["abc", "def", "gh"]
    assert ed.wrap_text("", 10) == [""]
    assert ed.wrap_text("x y", 0) == ["x", "y"]


@pytest.mark.parametrize("size", [(320, 240), (1920, 1080), (101, 57), (7, 5)])
def test_layout_is_centred_and_inside_the_view(size) -> None:
    w, h = size
    lay = ed.layout_panel(w, h)
    assert isinstance(lay.scale, int) and lay.scale >= 1
    assert 0 <= lay.x and lay.x + lay.w <= w and 0 <= lay.y and lay.y + lay.h <= h
    assert (
        abs((lay.x + lay.w / 2) - w / 2) <= 1 and abs((lay.y + lay.h / 2) - h / 2) <= 1
    )
    if w >= 320:
        for text, x, y in lay.lines:
            assert x >= 0 and x + len(text) * ed.ADVANCE * lay.scale <= w
            assert y >= 0 and y + ed.GLYPH_H * lay.scale <= h


def test_scale_follows_the_view() -> None:
    assert ed.layout_panel(320, 240).scale == 1
    assert ed.layout_panel(1920, 1080).scale == 6


def test_every_dialog_character_is_in_the_font() -> None:
    for text in (ed.TITLE, ed.BODY, ed.PROMPT, ed.VERSION_LINE, *ed.DIALOG_LINES):
        assert set(text) <= set(ed.FONT), text
    assert len(ed.FONT) == 95 and all(len(r) == 7 for r in ed.FONT.values())
    assert all(0 <= b < 32 for r in ed.FONT.values() for b in r)


def test_draw_returns_a_copy_and_matches_the_golden_crc() -> None:
    src = Frame(320, 240, fill=pack_rgb565(40, 120, 200))
    before = list(src.pixels)
    out = ed.draw_end_dialog(src)
    assert src.pixels == before and out is not src and out.pixels != before
    lay = ed.layout_panel(320, 240)
    data = b"".join(
        w.to_bytes(2, "little")
        for y in range(lay.y, lay.y + lay.h)
        for w in out.pixels[y * 320 + lay.x : y * 320 + lay.x + lay.w]
    )
    assert zlib.crc32(data) == 1084877476  # golden: synthetic, has version (0.5.0)
    assert out.pixels[0] == before[0] and out.pixels[-1] == before[-1]


def test_gate_idle_without_complete() -> None:
    g = ed.EndDialogGate()
    assert [g.step(False, KEY, False) for _ in range(5)] == ["idle"] * 5
    assert g.start_tick is None


def test_gate_hold_then_show_then_key_dismisses() -> None:
    g = ed.EndDialogGate()
    for i in range(ed.END_HOLD_TICKS):
        assert g.step(True, NONE, False, tick=100 + i) == "hold"
    assert g.start_tick == 100
    assert g.step(True, NONE, False) == "show"
    assert g.step(True, NONE, False) == "show"  # empty pressed does not dismiss
    assert g.step(True, KEY, False) == "dismiss"
    assert g.step(True, NONE, False) == "dismiss"


def test_gate_ignores_presses_during_hold_mutation_guard() -> None:
    g = ed.EndDialogGate()
    for _ in range(ed.END_HOLD_TICKS):  # ticks 0 .. END_HOLD_TICKS-1 after complete
        assert g.step(True, KEY, False) == "hold"
    assert g.step(True, KEY, False) == "show"  # first show tick is never skipped
    assert g.step(True, KEY, False) == "dismiss"  # END_HOLD_TICKS+1
    assert ed.END_HOLD_TICKS > 0


def test_gate_quit_dismisses_even_during_hold() -> None:
    g = ed.EndDialogGate()
    g.step(True, NONE, False)
    assert g.step(True, NONE, True) == "dismiss"


# --- play wiring -----------------------------------------------------------


def test_no_end_dialog_flag_parses() -> None:
    p = build_parser()
    assert p.parse_args(["play", "/g"]).no_end_dialog is False
    assert p.parse_args(["play", "/g", "--no-end-dialog"]).no_end_dialog is True


def _play(tmp_path, monkeypatch, extra, *, press_at, ticks, complete_at=10):
    root = build_install(tmp_path / "game")
    created: list = []
    holder: dict = {}

    class W(_FakeWindow):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            created.append(self)

        def poll_input(self):
            self.poll_count += 1
            if self.poll_count == complete_at:
                holder["state"].complete = True
            key = self.poll_count >= press_at
            return NONE, (KEY if key else NONE), self.poll_count >= ticks

    monkeypatch.setattr(cli, "Window", W)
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
    code = main(["play", str(root), *extra])
    return code, created[-1]


def test_play_shows_dialog_and_closes_on_key(tmp_path, monkeypatch, capsys) -> None:
    hold = ed.END_HOLD_TICKS
    press_at = 10 + hold + 5
    code, win = _play(tmp_path, monkeypatch, [], press_at=press_at, ticks=10_000)
    out = capsys.readouterr().out
    assert code == 0 and win.closed
    assert win.poll_count == press_at  # the key closed it, not the tick cap
    assert out.count("demo end: level complete at tick ") == 1
    assert "level complete: press Esc to quit" not in out
    shown = win.presented[10 + hold + 1]
    assert shown is win.presented[10 + hold + 2]  # cached, frozen backdrop
    assert shown.pixels != win.presented[10 + hold - 5].pixels


def test_play_no_end_dialog_keeps_running(tmp_path, monkeypatch, capsys) -> None:
    code, win = _play(
        tmp_path, monkeypatch, ["--no-end-dialog"], press_at=10, ticks=300
    )
    out = capsys.readouterr().out
    assert code == 0 and win.closed
    assert len(win.presented) == 300  # keys do nothing; only the close ended it
    assert "demo end" not in out
    assert out.count("level complete: press Esc to quit") == 1


@pytest.mark.realgame
def test_real_l1_exit_completes_and_gate_shows() -> None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR not set")
    path = next(
        p for p in (Path(game) / "WORLDS").iterdir() if p.name.upper() == "VILLAGE.WLD"
    )
    state = new_game_state(load_level(path), entry=True)
    fast_forward_entry(state)
    exit_ = state.entities.exits[0]
    player = state.player
    gate = ed.EndDialogGate()
    # Place the hero grounded in the exit zone at the Exit's height and run the
    # real exit rule (no floor is guaranteed at the plane's end, so no physics tick
    # is used to hold the pose).
    player.x = state.level.width_px - 10 - player.width / 2.0
    player.y = exit_.y_px - player.height
    player.on_ground = True
    state._collect_and_exit()
    verdicts = []
    for tick in range(ed.END_HOLD_TICKS + 3):
        state.tick(Input())
        verdicts.append(gate.step(state.complete, NONE, False, tick))
    assert state.complete
    assert verdicts[0] == "hold" and verdicts[-1] == "show"
