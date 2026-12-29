"""Sharp-bilinear filter: pure geometry, the SDL binding path, and Window wiring.

Synthetic only: fakes stand in for SDL2, no display is needed.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import ClassVar

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.sdl_window import (
    _SDL2,
    SDL2Error,
    SharpLayout,
    Window,
    plan_sharp_layout,
)
from tests.fixtures.install import build_install

# --- geometry ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "window", "mode", "expected"),
    [
        ((426, 240), (1920, 1080), "auto", SharpLayout(4, 1, 0, 1917, 1080, True)),
        ((320, 240), (1920, 1080), "auto", SharpLayout(4, 240, 0, 1440, 1080, True)),
        ((320, 240), (1280, 960), "auto", SharpLayout(4, 0, 0, 1280, 960, False)),
        ((320, 240), (1920, 1200), 3, SharpLayout(3, 480, 240, 960, 720, False)),
        ((320, 240), (160, 120), "auto", SharpLayout(1, 0, 0, 160, 120, True)),
    ],
)
def test_plan_sharp_layout_known_answers(source, window, mode, expected) -> None:
    assert plan_sharp_layout(source, window, mode) == expected


def test_plan_sharp_layout_never_raises_on_empty_window() -> None:
    plan = plan_sharp_layout((320, 240), (0, 0))
    assert plan.prescale == 1
    assert plan.width >= 1 and plan.height >= 1


# --- _SDL2.create_texture ---------------------------------------------------


class _LibWithScaleMode:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def SDL_SetHint(self, name, value):
        self.calls.append(("hint", value))
        return 1

    def SDL_CreateTexture(self, renderer, fmt, access, w, h):
        self.calls.append(("create", access, w, h))
        return 77

    def SDL_SetTextureScaleMode(self, texture, mode):
        self.calls.append(("scale_mode", texture, mode))
        return 0


class _LibWithoutScaleMode:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def SDL_SetHint(self, name, value):
        self.calls.append(("hint", value))
        return 1

    def SDL_CreateTexture(self, renderer, fmt, access, w, h):
        self.calls.append(("create", access, w, h))
        return 78


def _sdl_with(lib) -> _SDL2:
    sdl = object.__new__(_SDL2)
    sdl._lib = lib
    return sdl


def test_create_texture_never_calls_set_texture_scale_mode() -> None:
    # FIX-S: SDL 2.0.20's GL renderer segfaults inside SDL_SetTextureScaleMode on a
    # real X11 display (measured; the dummy driver and SDL 2.32 are fine).  The
    # creation-time hint sets the same filter on every SDL, so the call must not be made
    # even when the library exports it.
    lib = _LibWithScaleMode()
    sdl = _sdl_with(lib)
    assert sdl.create_texture(1, 2, 10, 20, target=True, linear=True) == 77
    assert not [c for c in lib.calls if c[0] == "scale_mode"]
    assert ("create", sdl_window.SDL_TEXTUREACCESS_TARGET, 10, 20) in lib.calls
    assert sdl.scale_mode_path == "hint"
    assert lib.calls[0] == ("hint", b"linear")
    assert lib.calls[-1] == ("hint", b"nearest")


def test_create_texture_falls_back_to_hint_on_old_sdl() -> None:
    lib = _LibWithoutScaleMode()
    sdl = _sdl_with(lib)
    sdl.create_texture(1, 2, 10, 20, linear=True)
    kinds = [c[0] for c in lib.calls]
    assert kinds == ["hint", "create", "hint"]
    assert lib.calls[0] == ("hint", b"linear")
    assert lib.calls[1][1] == sdl_window.SDL_TEXTUREACCESS_STREAMING
    assert lib.calls[2] == ("hint", b"nearest")
    assert sdl.scale_mode_path == "hint"


# --- Window -----------------------------------------------------------------


class _FakeSDL:
    def __init__(self, fail_target: bool = False, display=None) -> None:
        self.calls: list[tuple] = []
        self.fail_target = fail_target
        self.display = display
        self._next = 100
        self.sizes: dict[int, tuple[int, int]] = {}

    def _log(self, *call):
        self.calls.append(call)

    def init_video(self):
        pass

    def set_scale_quality_nearest(self):
        pass

    def display_size(self):
        return self.display

    def create_window(self, title, w, h, **kw):
        return 1

    def create_renderer(self, window):
        return 2

    def create_texture(self, renderer, fmt, w, h, *, target=False, linear=False):
        if target and self.fail_target:
            raise SDL2Error("SDL_CreateTexture: no target support")
        self._next += 1
        self.sizes[self._next] = (w, h)
        self._log("create", self._next, w, h, target, linear)
        return self._next

    def update_texture(self, texture, pixels, pitch):
        self._log("update", texture)

    def set_render_target(self, renderer, texture):
        self._log("target", texture)

    def render_clear(self, renderer):
        self._log("clear")

    def render_copy(self, renderer, texture, rect):
        self._log("copy", texture, None if rect is None else (rect.x, rect.y, rect.w, rect.h))

    def render_present(self, renderer):
        self._log("present")

    def destroy_texture(self, texture):
        self._log("destroy", texture)

    def destroy_renderer(self, renderer):
        pass

    def destroy_window(self, window):
        pass

    def quit(self):
        pass


def _window(monkeypatch, source, surface, fake=None, **kwargs) -> tuple[Window, _FakeSDL]:
    fake = fake or _FakeSDL()
    monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: fake)
    return Window(source, surface, **kwargs), fake


def _frame(size) -> bytes:
    return bytes(size[0] * size[1] * 2)


def _present_calls(fake: _FakeSDL) -> list[tuple]:
    fake.calls.clear()
    return fake.calls


def test_sharp_fractional_fit_uses_prescale_target(monkeypatch) -> None:
    win, fake = _window(monkeypatch, (426, 240), (1920, 1080), filter_mode="sharp")
    creates = [c for c in fake.calls if c[0] == "create"]
    assert creates[1][2:] == (1704, 960, True, True)
    source_tex, target_tex = creates[0][1], creates[1][1]
    assert (win.layout.scale, win.layout.x, win.layout.width, win.layout.height) == (4, 1, 1917, 1080)
    fake.calls.clear()
    win.present(_frame((426, 240)))
    assert fake.calls == [
        ("update", source_tex),
        ("target", target_tex),
        ("copy", source_tex, None),
        ("target", None),
        ("clear",),
        ("copy", target_tex, (1, 0, 1917, 1080)),
        ("present",),
    ]
    win.close()
    assert ("destroy", target_tex) in fake.calls


def test_sharp_integer_fit_has_no_target(monkeypatch) -> None:
    win, fake = _window(monkeypatch, (320, 240), (1280, 960), filter_mode="sharp")
    assert [c for c in fake.calls if c[0] == "create"] == [("create", 101, 320, 240, False, False)]
    fake.calls.clear()
    win.present(_frame((320, 240)))
    assert fake.calls == [
        ("update", 101),
        ("clear",),
        ("copy", 101, (0, 0, 1280, 960)),
        ("present",),
    ]


def test_nearest_call_sequence_unchanged(monkeypatch) -> None:
    win, fake = _window(monkeypatch, (320, 240), (1280, 960))
    assert win.filter_mode == "nearest"
    assert len([c for c in fake.calls if c[0] == "create"]) == 1
    fake.calls.clear()
    win.present(_frame((320, 240)))
    assert fake.calls == [
        ("update", 101),
        ("clear",),
        ("copy", 101, (0, 0, 1280, 960)),
        ("present",),
    ]


def test_unknown_filter_mode_raises(monkeypatch) -> None:
    with pytest.raises(ValueError):
        _window(monkeypatch, (320, 240), (1280, 960), filter_mode="blurry")


def test_sharp_resize_creates_and_destroys_target(monkeypatch) -> None:
    win, fake = _window(
        monkeypatch, (320, 240), (1280, 960), filter_mode="sharp", resizable=True
    )
    assert win._target is None
    event = bytearray(56)
    event[12] = sdl_window.SDL_WINDOWEVENT_SIZE_CHANGED
    struct.pack_into("<ii", event, 16, 1920, 1080)
    win._on_window_event(bytes(event))
    assert win._target is not None and fake.sizes[win._target] == (1280, 960)
    first = win._target
    win._on_window_event(bytes(event))  # same size: no churn
    assert win._target == first
    struct.pack_into("<ii", event, 16, 640, 480)  # integer fit again
    win._on_window_event(bytes(event))
    assert win._target is None
    assert ("destroy", first) in fake.calls


def test_sharp_target_failure_falls_back_to_nearest(monkeypatch, capsys) -> None:
    win, fake = _window(
        monkeypatch, (426, 240), (1920, 1080), fake=_FakeSDL(fail_target=True), filter_mode="sharp"
    )
    err = capsys.readouterr().err
    assert err == (
        "play: --filter sharp unavailable on this renderer "
        "(SDL_CreateTexture: no target support); using nearest\n"
    )
    assert win._target is None and win.filter_mode == "nearest"
    fake.calls.clear()
    win.present(_frame((426, 240)))
    assert [c[0] for c in fake.calls] == ["update", "clear", "copy", "present"]
    assert fake.calls[2][2] == (108, 60, 1704, 960)


# --- CLI --------------------------------------------------------------------


def test_play_filter_flag_parses() -> None:
    parser = cli.build_parser()
    assert parser.parse_args(["play", "/g"]).filter is None
    assert parser.parse_args(["play", "/g", "--filter", "sharp"]).filter == "sharp"
    with pytest.raises(SystemExit):
        parser.parse_args(["play", "/g", "--filter", "bogus"])


def test_play_authentic_with_sharp_is_a_usage_error(tmp_path, capsys) -> None:
    args = cli.build_parser().parse_args(
        ["play", str(tmp_path / "nope"), "--authentic", "--filter", "sharp"]
    )
    assert cli._cmd_play(args) == 2
    assert capsys.readouterr().err == "error: --authentic cannot be combined with --filter sharp\n"


class _KwWindow:
    created: ClassVar[list] = []

    def __init__(self, source_size, surface_size, **kwargs):
        self.kwargs = kwargs
        self.source_size = source_size
        self.surface_size = surface_size
        self.layout = sdl_window.plan_layout(source_size, surface_size)
        _KwWindow.created.append(self)

    def present(self, frame):
        pass

    def poll_input(self):
        return frozenset(), frozenset(), True

    def set_title(self, title):
        pass

    def close(self):
        pass


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ([], "nearest"),
        (["--filter", "sharp"], "sharp"),
        (["--authentic", "--filter", "nearest"], "nearest"),
    ],
)
def test_play_passes_filter_mode_to_window(tmp_path: Path, monkeypatch, extra, expected) -> None:
    root = build_install(tmp_path / "game")
    _KwWindow.created = []
    monkeypatch.setattr(cli, "Window", _KwWindow)
    args = cli.build_parser().parse_args(["play", str(root), "--seconds", "1", *extra])
    assert cli._cmd_play(args) == 0
    assert _KwWindow.created[0].kwargs["filter_mode"] == expected
