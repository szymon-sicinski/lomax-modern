"""Resizable play window: relayout maths, event decoding, flags, --scale parser."""

from __future__ import annotations

import argparse
import ctypes
import struct

import pytest

from lomax_modern import sdl_window
from lomax_modern.cli import _parse_play_scale
from lomax_modern.sdl_window import (
    SDL_WINDOW_RESIZABLE,
    SDL_WINDOW_SHOWN,
    SDL_WINDOWEVENT,
    SDL_WINDOWEVENT_SIZE_CHANGED,
    SDL_Rect,
    Window,
    plan_resize_layout,
)


@pytest.mark.parametrize(
    ("source", "window", "mode", "scale", "content", "offset"),
    [
        ((426, 240), (2560, 1440), "auto", 6, (2556, 1440), (2, 0)),
        ((320, 240), (1920, 1080), "auto", 4, (1280, 960), (320, 60)),
        ((320, 240), (1920, 1080), "fit", 4, (1280, 960), (320, 60)),
        ((426, 240), (1920, 1080), "auto", 4, (1704, 960), (108, 60)),
        ((320, 240), (1280, 720), "auto", 3, (960, 720), (160, 0)),
        ((320, 240), (1920, 1080), 2, 2, (640, 480), (640, 300)),
        ((320, 240), (640, 480), 6, 2, (640, 480), (0, 0)),
    ],
)
def test_plan_resize_layout_known_answers(source, window, mode, scale, content, offset):
    layout = plan_resize_layout(source, window, mode)
    assert layout.scale == scale
    assert (layout.width, layout.height) == content
    assert (layout.x, layout.y) == offset


def test_plan_resize_layout_smaller_than_source_does_not_raise():
    layout = plan_resize_layout((320, 240), (200, 100), "auto")
    assert (layout.scale, layout.width, layout.height) == (1, 320, 240)
    assert (layout.x, layout.y) == (-60, -70)


def _event(event_id: int, data1: int = 0, data2: int = 0) -> bytes:
    raw = bytearray(56)
    struct.pack_into("<I", raw, 0, SDL_WINDOWEVENT)
    raw[12] = event_id
    struct.pack_into("<ii", raw, 16, data1, data2)
    return bytes(raw)


class _FakeSDL:
    def __init__(self, events):
        self.events = list(events)

    def poll_event(self, buf):
        if not self.events:
            return 0
        ctypes.memmove(buf, self.events.pop(0), 56)
        return 1


def _bare_window(events=(), resizable: bool = True) -> Window:
    window = Window.__new__(Window)
    window.resizable = resizable
    window.scale_mode = "auto"
    window.source_size = (320, 240)
    window.surface_size = (1920, 1080)
    window.layout = sdl_window.plan_layout(window.source_size, window.surface_size)
    window._dst_rect = SDL_Rect(320, 60, 1280, 960)
    window._sdl = _FakeSDL(events)
    window._event_buf = ctypes.create_string_buffer(56)
    window._held = set()
    window.last_key_events = []
    window.focus_events = []
    return window


def test_size_changed_event_relayouts():
    window = _bare_window()
    window._on_window_event(_event(SDL_WINDOWEVENT_SIZE_CHANGED, 640, 480))
    assert window.surface_size == (640, 480)
    assert window.layout.scale == 2
    assert (window._dst_rect.x, window._dst_rect.y) == (0, 0)
    assert (window._dst_rect.w, window._dst_rect.h) == (640, 480)


def test_other_window_event_is_ignored():
    window = _bare_window()
    before = (window.surface_size, window.layout, window._dst_rect)
    window._on_window_event(_event(12, 640, 480))
    assert (window.surface_size, window.layout, window._dst_rect) == before


def test_non_resizable_window_ignores_size_change():
    window = _bare_window(resizable=False)
    window._on_window_event(_event(SDL_WINDOWEVENT_SIZE_CHANGED, 640, 480))
    assert window.surface_size == (1920, 1080)


@pytest.mark.parametrize("method", ["poll_quit", "poll_input"])
def test_poll_paths_handle_size_changed(method):
    window = _bare_window([_event(SDL_WINDOWEVENT_SIZE_CHANGED, 640, 480)])
    getattr(window, method)()
    assert window.surface_size == (640, 480)
    assert window.layout.scale == 2


def test_poll_input_keeps_focus_events():
    window = _bare_window([_event(13), _event(12)])
    window.poll_input()
    assert window.focus_events == [False, True]


class _FakeLib:
    flags = None

    def SDL_CreateWindow(self, title, x, y, w, h, flags):
        self.flags = flags
        return 1


def _create_flags(**kwargs):
    sdl = sdl_window._SDL2.__new__(sdl_window._SDL2)
    sdl._lib = _FakeLib()
    sdl.create_window("t", 320, 240, **kwargs)
    return sdl._lib.flags


def test_create_window_flag_only_when_resizable():
    assert _create_flags() == SDL_WINDOW_SHOWN
    assert _create_flags(resizable=False) == SDL_WINDOW_SHOWN
    assert _create_flags(resizable=True) == SDL_WINDOW_SHOWN | SDL_WINDOW_RESIZABLE


def test_parse_play_scale():
    assert _parse_play_scale("auto") == "auto"
    assert _parse_play_scale("fit") == "fit"
    assert _parse_play_scale("3") == 3
    for bad in ("0", "abc", "-2"):
        with pytest.raises(argparse.ArgumentTypeError):
            _parse_play_scale(bad)
