"""Scanline overlay: pure helpers, the SDL binding, Window wiring and the CLI.

Synthetic only: fakes stand in for SDL2, no display is needed.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.sdl_window import (
    _SDL2,
    SCANLINE_ALPHA,
    SDL2Error,
    Window,
    scanline_mask,
    scanline_refusal,
    scanline_rows,
    scanline_scale,
)
from tests.fixtures.install import build_install
from tests.unit import test_sharp_filter as sharp

# --- pure helpers -----------------------------------------------------------


@pytest.mark.parametrize(
    ("k", "rows"),
    [(3, (2,)), (4, (3,)), (5, (4,)), (2, ()), (1, ()), (0, ()), (-1, ())],
)
def test_scanline_rows(k, rows) -> None:
    assert scanline_rows(k) == rows


def test_scanline_mask_bytes() -> None:
    mask = scanline_mask(6, 6, 3)
    assert len(mask) == 6 * 6 * 4
    for y in range(6):
        row = mask[y * 24 : (y + 1) * 24]
        expected = bytes((0, 0, 0, SCANLINE_ALPHA)) * 6 if y % 3 == 2 else bytes(24)
        assert row == expected
    assert SCANLINE_ALPHA == 0x60


def test_scanline_scale_known_answers() -> None:
    assert scanline_scale((320, 240), (1280, 960)) == 4
    assert scanline_scale((320, 240), (960, 720)) == 3
    assert scanline_scale((320, 240), (640, 480)) is None
    assert scanline_scale((426, 240), (1917, 1080)) is None


def test_scanline_refusal_reasons() -> None:
    assert scanline_refusal((320, 240), (1280, 960)) is None
    non_integer = scanline_refusal((426, 240), (1917, 1080))
    assert non_integer is not None and "non-integer" in non_integer and "4.50x" in non_integer
    too_small = scanline_refusal((320, 240), (640, 480))
    assert too_small is not None and "3 or more" in too_small


# --- _SDL2 ------------------------------------------------------------------


def test_set_texture_blend_binding() -> None:
    calls = []

    class Lib:
        def SDL_SetTextureBlendMode(self, texture, mode):
            calls.append((texture, mode))
            return 0

    sdl = object.__new__(_SDL2)
    sdl._lib = Lib()
    sdl.set_texture_blend(9)
    assert calls == [(9, 1)]
    assert sdl_window.SDL_PIXELFORMAT_ARGB8888 == 0x16362004


# --- Window -----------------------------------------------------------------


class _FakeSDL(sharp._FakeSDL):
    def __init__(self, fail_overlay: bool = False, **kw) -> None:
        super().__init__(**kw)
        self.fail_overlay = fail_overlay
        self.formats: dict[int, int] = {}

    def create_texture(self, renderer, fmt, w, h, *, target=False, linear=False):
        if fmt == sdl_window.SDL_PIXELFORMAT_ARGB8888 and self.fail_overlay:
            raise SDL2Error("SDL_CreateTexture: nope")
        handle = super().create_texture(renderer, fmt, w, h, target=target, linear=linear)
        self.formats[handle] = fmt
        return handle

    def set_texture_blend(self, texture):
        self._log("blend", texture)

    def update_texture(self, texture, pixels, pitch):
        self._log("update", texture, pitch)


def _resize(win: Window, w: int, h: int) -> None:
    event = bytearray(56)
    event[12] = sdl_window.SDL_WINDOWEVENT_SIZE_CHANGED
    struct.pack_into("<ii", event, 16, w, h)
    win._on_window_event(bytes(event))


def test_default_has_no_overlay(monkeypatch) -> None:
    win, fake = sharp._window(monkeypatch, (320, 240), (1280, 960), fake=_FakeSDL())
    assert win._overlay is None
    assert [c for c in fake.calls if c[0] == "create"] == [("create", 101, 320, 240, False, False)]
    assert not any(c[0] == "blend" for c in fake.calls)


def test_integer_4x_overlay_created_and_drawn(monkeypatch, capsys) -> None:
    win, fake = sharp._window(
        monkeypatch, (320, 240), (1280, 960), fake=_FakeSDL(), scanlines=True
    )
    overlay = win._overlay
    assert overlay is not None and fake.formats[overlay] == sdl_window.SDL_PIXELFORMAT_ARGB8888
    assert fake.sizes[overlay] == (1280, 960)
    assert ("blend", overlay) in fake.calls
    assert fake.calls.count(("update", overlay, 1280 * 4)) == 1
    fake.calls.clear()
    win.present(sharp._frame((320, 240)))
    win.present(sharp._frame((320, 240)))
    assert fake.calls[:6] == [
        ("update", 101, 640),
        ("clear",),
        ("copy", 101, (0, 0, 1280, 960)),
        ("copy", overlay, (0, 0, 1280, 960)),
        ("present",),
        ("update", 101, 640),
    ]
    assert not any(c == ("update", overlay, 1280 * 4) for c in fake.calls)
    win.close()
    assert ("destroy", overlay) in fake.calls
    assert capsys.readouterr().err == ""


def test_sharp_4_5x_is_refused_once(monkeypatch, capsys) -> None:
    win, fake = sharp._window(
        monkeypatch,
        (426, 240),
        (1920, 1080),
        fake=_FakeSDL(),
        filter_mode="sharp",
        scanlines=True,
    )
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith("play: --scanlines refused at non-integer scale 4.50x")
    assert err.endswith("; overlay off\n")
    assert win._overlay is None
    plain, plain_fake = sharp._window(
        monkeypatch, (426, 240), (1920, 1080), fake=_FakeSDL(), filter_mode="sharp"
    )
    fake.calls.clear()
    plain_fake.calls.clear()
    win.present(sharp._frame((426, 240)))
    plain.present(sharp._frame((426, 240)))
    assert fake.calls == plain_fake.calls
    assert not any(c[0] == "create" for c in fake.calls)


def test_resize_toggles_overlay_and_dedupes_message(monkeypatch, capsys) -> None:
    win, fake = sharp._window(
        monkeypatch, (320, 240), (1280, 960), fake=_FakeSDL(), resizable=True, scanlines=True
    )
    first = win._overlay
    assert first is not None
    _resize(win, 1280, 960)  # same size: no churn
    assert win._overlay == first
    _resize(win, 700, 500)  # 2x: refused
    err = capsys.readouterr().err
    assert win._overlay is None and ("destroy", first) in fake.calls
    assert err.count("play: --scanlines refused") == 1
    _resize(win, 710, 510)  # still 2x: same reason, silent
    assert capsys.readouterr().err == ""
    _resize(win, 960, 720)  # 3x: back on
    assert win._overlay is not None and win._overlay != first
    assert fake.sizes[win._overlay] == (960, 720)
    assert capsys.readouterr().err == ""
    _resize(win, 700, 500)  # refused again after a valid state: message again
    assert capsys.readouterr().err.count("play: --scanlines refused") == 1


def test_overlay_failure_disables_with_one_line(monkeypatch, capsys) -> None:
    win, _fake = sharp._window(
        monkeypatch, (320, 240), (1280, 960), fake=_FakeSDL(fail_overlay=True), scanlines=True
    )
    assert capsys.readouterr().err == (
        "play: --scanlines unavailable on this renderer (SDL_CreateTexture: nope); overlay off\n"
    )
    assert win._overlay is None and win.scanlines is False


# --- CLI --------------------------------------------------------------------


def test_play_scanlines_flag_parses() -> None:
    parser = cli.build_parser()
    assert parser.parse_args(["play", "/g"]).scanlines is False
    assert parser.parse_args(["play", "/g", "--scanlines"]).scanlines is True


def test_play_authentic_with_scanlines_is_a_usage_error(tmp_path, capsys) -> None:
    args = cli.build_parser().parse_args(
        ["play", str(tmp_path / "nope"), "--authentic", "--scanlines"]
    )
    assert cli._cmd_play(args) == 2
    assert capsys.readouterr().err == "error: --authentic cannot be combined with --scanlines\n"


@pytest.mark.parametrize(("extra", "expected"), [([], False), (["--scanlines"], True)])
def test_play_passes_scanlines_to_window(tmp_path: Path, monkeypatch, extra, expected) -> None:
    root = build_install(tmp_path / "game")
    sharp._KwWindow.created = []
    monkeypatch.setattr(cli, "Window", sharp._KwWindow)
    args = cli.build_parser().parse_args(["play", str(root), "--seconds", "1", *extra])
    assert cli._cmd_play(args) == 0
    assert sharp._KwWindow.created[0].kwargs["scanlines"] is expected
