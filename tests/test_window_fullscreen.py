"""play --fullscreen / F11 / display-aware window size (fake SDL, headless)."""

from __future__ import annotations

import ctypes
import struct

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.input import controls_hint
from lomax_modern.sdl_window import (
    SDL_KEYDOWN,
    SDL_WINDOW_FULLSCREEN_DESKTOP,
    SDL_WINDOW_RESIZABLE,
    SDL_WINDOW_SHOWN,
    SDLK_ESCAPE,
    SDLK_F11,
    Window,
    clamp_to_display,
)


@pytest.mark.parametrize(
    ("size", "display", "expected"),
    [
        ((1920, 1080), (1366, 768), (1366, 768)),
        ((1920, 1080), (2560, 1440), (1920, 1080)),
        ((1920, 1080), None, (1920, 1080)),
        ((320, 240), (1366, 768), (320, 240)),
    ],
)
def test_clamp_to_display(size, display, expected):
    assert clamp_to_display(size, display) == expected


def _key(sym: int, repeat: int = 0) -> bytes:
    raw = bytearray(56)
    struct.pack_into("<I", raw, 0, SDL_KEYDOWN)
    raw[13] = repeat
    struct.pack_into("<i", raw, 20, sym)
    return bytes(raw)


class _FakeSDL:
    def __init__(self, events=(), display=None):
        self.events = list(events)
        self.display = display
        self.fullscreen_calls = []
        self.window_args = None

    def poll_event(self, buf):
        if not self.events:
            return 0
        ctypes.memmove(buf, self.events.pop(0), 56)
        return 1

    def init_video(self):
        pass

    def set_scale_quality_nearest(self):
        pass

    def display_size(self):
        return self.display

    def create_window(self, title, width, height, *, resizable=False, fullscreen=False):
        self.window_args = (width, height, resizable, fullscreen)
        return 1

    def create_renderer(self, window):
        return 2

    def create_texture(self, renderer, fmt, w, h, *, target=False, linear=False):
        return 3

    def destroy_texture(self, texture):
        pass

    def set_fullscreen(self, window, on):
        self.fullscreen_calls.append(on)


def _build(monkeypatch, display, *, surface=(1920, 1080), fullscreen=False, events=()):
    fake = _FakeSDL(events, display)
    monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: fake)
    window = Window((320, 240), surface, resizable=True, fullscreen=fullscreen)
    return window, fake


def _quit_flag(window, method):
    result = getattr(window, method)()
    return result[2] if method == "poll_input" else result


def test_smaller_display_shrinks_window(monkeypatch):
    window, fake = _build(monkeypatch, (1366, 768))
    assert window.surface_size == (1366, 768)
    assert window.layout.scale == 3
    assert (window.layout.width, window.layout.height) == (960, 720)
    assert fake.window_args == (1366, 768, True, False)


def test_unknown_display_keeps_surface(monkeypatch):
    window, _ = _build(monkeypatch, None)
    assert window.surface_size == (1920, 1080)
    assert window.layout.scale == 4


def test_fullscreen_uses_display_size(monkeypatch):
    window, fake = _build(monkeypatch, (2560, 1440), fullscreen=True)
    assert fake.window_args == (2560, 1440, True, True)
    assert window.surface_size == (2560, 1440)


@pytest.mark.parametrize("method", ["poll_input", "poll_quit"])
def test_f11_toggles(monkeypatch, method):
    window, fake = _build(monkeypatch, None, events=[_key(SDLK_F11), _key(SDLK_F11)])
    assert not _quit_flag(window, method)
    assert fake.fullscreen_calls == [True, False]
    assert window.fullscreen is False


def test_f11_repeat_does_not_toggle(monkeypatch):
    window, fake = _build(monkeypatch, None, events=[_key(SDLK_F11, repeat=1)])
    window.poll_input()
    assert fake.fullscreen_calls == []


@pytest.mark.parametrize("method", ["poll_input", "poll_quit"])
def test_escape_still_quits(monkeypatch, method):
    window, _ = _build(monkeypatch, None, events=[_key(SDLK_ESCAPE)])
    assert _quit_flag(window, method) is True


class _FakeLib:
    flags = None
    fs_flags = None
    rc = 0
    size = (0, 0)

    def SDL_CreateWindow(self, title, x, y, w, h, flags):
        self.flags = flags
        return 1

    def SDL_GetDesktopDisplayMode(self, index, buf):
        if self.rc:
            return self.rc
        buf[1], buf[2] = self.size
        return 0

    def SDL_SetWindowFullscreen(self, window, flags):
        self.fs_flags = flags
        return 0


def _sdl(lib):
    sdl = sdl_window._SDL2.__new__(sdl_window._SDL2)
    sdl._lib = lib
    return sdl


def test_create_window_fullscreen_flag():
    lib = _FakeLib()
    _sdl(lib).create_window("t", 320, 240, resizable=True, fullscreen=True)
    assert lib.flags == SDL_WINDOW_SHOWN | SDL_WINDOW_RESIZABLE | 0x1001
    assert SDL_WINDOW_FULLSCREEN_DESKTOP == 0x1001


def test_display_size_and_failure():
    lib = _FakeLib()
    lib.size = (1366, 768)
    assert _sdl(lib).display_size() == (1366, 768)
    lib.size = (0, 0)
    assert _sdl(lib).display_size() is None
    lib.size = (1366, 768)
    lib.rc = -1
    assert _sdl(lib).display_size() is None


def test_set_fullscreen_flags():
    lib = _FakeLib()
    sdl = _sdl(lib)
    sdl.set_fullscreen(1, True)
    assert lib.fs_flags == 0x1001
    sdl.set_fullscreen(1, False)
    assert lib.fs_flags == 0


def test_cli_parses_fullscreen():
    parser = cli.build_parser()
    assert parser.parse_args(["play", "/x", "--fullscreen"]).fullscreen is True
    assert parser.parse_args(["play", "/x"]).fullscreen is False


@pytest.mark.parametrize("keys", ["default", "original"])
def test_controls_hint_mentions_f11(keys):
    assert "F11" in controls_hint(keys)
