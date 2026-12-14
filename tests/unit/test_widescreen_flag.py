"""``play --widescreen`` (FL76 / B5): parser, conflicts, window wiring, relayout.

Synthetic only: fakes stand in for SDL2, no display is needed.
"""

from __future__ import annotations

import argparse
import time
from types import SimpleNamespace

import pytest

from lomax_modern import cli
from lomax_modern.sdl_window import plan_layout, plan_resize_layout, plan_sharp_layout
from tests.fixtures.install import build_install
from tests.unit import test_sharp_filter as sharp

# --- geometry ---------------------------------------------------------------


def test_426_pins_the_integer_scale() -> None:
    wide = plan_layout((426, 240), (2560, 1440))
    assert (wide.scale, wide.width, wide.height) == (6, 2556, 1440)
    assert plan_layout((427, 240), (2560, 1440)).scale == 5


# --- parser -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("16:9", 426),
        ("16:10", 384),
        ("320", 320),
        ("384", 384),
        ("512", 512),
        ("336", 336),
    ],
)
def test_parse_widescreen_accepts(text, value) -> None:
    assert cli.parse_widescreen(text) == value


@pytest.mark.parametrize(
    "text", ["319", "321", "337", "427", "528", "304", "abc", "16:9x", "", "4:3"]
)
def test_parse_widescreen_rejects(text) -> None:
    with pytest.raises(argparse.ArgumentTypeError, match="16:9, 16:10"):
        cli.parse_widescreen(text)


def test_play_widescreen_parses() -> None:
    parser = cli.build_parser()
    assert parser.parse_args(["play", "/g"]).widescreen is None
    assert parser.parse_args(["play", "/g", "--widescreen"]).widescreen == 426
    assert parser.parse_args(["play", "/g", "--widescreen", "16:9"]).widescreen == 426
    assert parser.parse_args(["play", "/g", "--widescreen", "16:10"]).widescreen == 384
    assert parser.parse_args(["play", "/g", "--widescreen=352"]).widescreen == 352


def test_play_widescreen_rejects_bad_value(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(["play", "/g", "--widescreen=427"])
    assert exc.value.code == 2
    assert "16:9, 16:10" in capsys.readouterr().err


def test_help_mentions_pillarbox(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["play", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "pillarboxes" in out and "--widescreen" in out


# --- other commands stay pinned at 320 --------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["slice", "/g", "--widescreen"],
        ["slice", "/g", "--widescreen", "16:9"],
        ["slice", "/g", "--input", "x.json", "--widescreen"],
        ["window", "/g", "--widescreen"],
        ["present", "/g", "--widescreen"],
    ],
)
def test_other_commands_refuse_widescreen(argv) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(argv)
    assert exc.value.code == 2


# --- play wiring ------------------------------------------------------------


def test_authentic_with_widescreen_is_a_usage_error(
    tmp_path, monkeypatch, capsys
) -> None:
    sharp._KwWindow.created = []
    monkeypatch.setattr(cli, "Window", sharp._KwWindow)
    args = cli.build_parser().parse_args(
        ["play", str(tmp_path / "nope"), "--authentic", "--widescreen"]
    )
    assert cli._cmd_play(args) == 2
    assert (
        capsys.readouterr().err
        == "error: --authentic cannot be combined with --widescreen\n"
    )
    assert sharp._KwWindow.created == []


@pytest.mark.parametrize(
    ("extra", "width"),
    [([], 320), (["--widescreen"], 426), (["--widescreen", "16:10"], 384)],
)
def test_play_passes_view_w_and_source_size(
    tmp_path, monkeypatch, extra, width
) -> None:
    root = build_install(tmp_path / "game")
    sharp._KwWindow.created = []
    seen = {}

    def stub_run_slice(*args, **kwargs):
        seen.update(kwargs)
        return (None, None)

    monkeypatch.setattr(cli, "Window", sharp._KwWindow)
    monkeypatch.setattr(cli, "run_slice", stub_run_slice)
    assert cli.main(["play", str(root), "--seconds", "1", *extra]) == 0
    assert sharp._KwWindow.created[0].source_size == (width, 240)
    assert seen["view_w"] == width


def test_narrow_frame_resizes_window_source(tmp_path, monkeypatch) -> None:
    """A frame narrower than the window source (capped level) re-sizes the window."""
    root = build_install(tmp_path / "game")
    calls = []

    class Win(sharp._KwWindow):
        def present(self, frame):
            calls.append(("present", frame.width))

        def set_source_size(self, size):
            calls.append(("set", size))
            self.source_size = size

    def stub_run_slice(*args, **kwargs):
        on_frame = kwargs["on_frame"]
        narrow = SimpleNamespace(width=300, height=240)
        on_frame(0, narrow)
        on_frame(1, narrow)
        return (None, None)

    monkeypatch.setattr(cli, "Window", Win)
    monkeypatch.setattr(cli, "run_slice", stub_run_slice)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    assert cli.main(["play", str(root), "--widescreen", "--no-end-dialog"]) == 0
    assert calls == [("set", (300, 240)), ("present", 300), ("present", 300)]


# --- Window.set_source_size -------------------------------------------------


def test_set_source_size_recreates_texture_and_relayouts(monkeypatch) -> None:
    win, fake = sharp._window(monkeypatch, (426, 240), (2560, 1440), resizable=True)
    old_texture = win._texture
    fake.calls.clear()
    win.set_source_size((300, 240))
    creates = [c for c in fake.calls if c[0] == "create"]
    assert [c[2:4] for c in creates] == [(300, 240)]
    assert ("destroy", old_texture) in fake.calls
    assert win.source_size == (300, 240)
    assert win._byte_count == 300 * 240 * 2
    assert win.layout == plan_resize_layout((300, 240), (2560, 1440), "auto")
    assert (win._dst_rect.x, win._dst_rect.w) == (win.layout.x, win.layout.width)
    fake.calls.clear()
    win.present(bytes(300 * 240 * 2))  # the new buffer size is accepted
    assert ("update", win._texture) in fake.calls


def test_set_source_size_same_size_is_a_noop(monkeypatch) -> None:
    win, fake = sharp._window(monkeypatch, (426, 240), (2560, 1440))
    texture = win._texture
    fake.calls.clear()
    win.set_source_size((426, 240))
    assert fake.calls == []
    assert win._texture == texture


def test_set_source_size_resyncs_sharp_target(monkeypatch) -> None:
    win, fake = sharp._window(
        monkeypatch, (426, 240), (1920, 1080), filter_mode="sharp"
    )
    old_target = win._target
    assert old_target is not None
    win.set_source_size((320, 240))
    assert ("destroy", old_target) in fake.calls
    assert win._sharp == plan_sharp_layout((320, 240), (1920, 1080))
    assert win.layout.width == win._sharp.width
