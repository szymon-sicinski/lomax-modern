"""Fullscreen fills the screen (fake SDL, synthetic sizes) and Windows DPI awareness."""

from __future__ import annotations

import ctypes
import struct
import sys

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.sdl_window import SDL_KEYDOWN, SDLK_F11, SDL2Error, Window
from tests.fixtures.install import build_install
from tests.unit.test_cli_play import _FakeWindow


class _FakeSDL:
    """Records textures and copies; ``display`` is the desktop size."""

    def __init__(self, display=None, *, fail_target=False):
        self.display = display
        self.fail_target = fail_target
        self.events: list[bytes] = []
        self.calls: list[str] = []
        self.targets: dict[int, tuple[int, int]] = {}  # live prescale targets
        self.copies: list[tuple[int, int, int, int] | None] = []
        self._next = 10

    def init_video(self):
        self.calls.append("init_video")

    def set_scale_quality_nearest(self):
        pass

    def display_size(self):
        return self.display

    def create_window(self, title, width, height, *, resizable=False, fullscreen=False):
        return 1

    def create_renderer(self, window):
        return 2

    def create_texture(self, renderer, fmt, w, h, *, target=False, linear=False):
        self._next += 1
        if target:
            if self.fail_target:
                raise SDL2Error("SDL_CreateTexture: no render targets")
            assert linear
            self.targets[self._next] = (w, h)
        return self._next

    def set_texture_blend(self, texture):
        pass

    def destroy_texture(self, texture):
        self.targets.pop(texture, None)

    def set_fullscreen(self, window, on):
        pass

    def poll_event(self, buf):
        if not self.events:
            return 0
        ctypes.memmove(buf, self.events.pop(0), 56)
        return 1

    def update_texture(self, texture, pixels, pitch):
        pass

    def set_render_target(self, renderer, texture):
        pass

    def render_clear(self, renderer):
        pass

    def render_copy(self, renderer, texture, dst):
        self.copies.append(None if dst is None else (dst.x, dst.y, dst.w, dst.h))

    def render_present(self, renderer):
        pass


def _build(monkeypatch, display, source, *, surface=(1920, 1080), fullscreen=True, **kwargs):
    fake = _FakeSDL(display, fail_target=kwargs.pop("fail_target", False))
    monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: fake)
    window = Window(source, surface, resizable=True, fullscreen=fullscreen, **kwargs)
    return window, fake


def _rect(window):
    r = window._dst_rect
    return (r.x, r.y, r.w, r.h)


def _f11(window):
    raw = bytearray(56)
    struct.pack_into("<I", raw, 0, SDL_KEYDOWN)
    struct.pack_into("<i", raw, 20, SDLK_F11)
    window._sdl.events.append(bytes(raw))
    window.poll_input()


# (screen, source) -> destination rectangle.  426x240 is not exactly 16:9, and the
# few pixels left over must not show as slivers.
CASES = [
    ((1920, 1080), (426, 240), (0, 0, 1920, 1080)),
    ((2560, 1440), (426, 240), (0, 0, 2560, 1440)),
    ((1536, 864), (426, 240), (0, 0, 1536, 864)),
    ((1366, 768), (426, 240), (0, 0, 1366, 768)),
    ((1920, 1080), (852, 480), (0, 0, 1920, 1080)),  # sprite scale 2
    ((1920, 1080), (1704, 960), (0, 0, 1920, 1080)),  # sprite scale 4
    # 16:10 screen: the 16:10 view fills it, 16:9 keeps top and bottom bars
    ((1920, 1200), (384, 240), (0, 0, 1920, 1200)),
    ((1680, 1050), (384, 240), (0, 0, 1680, 1050)),
    ((1920, 1200), (426, 240), (0, 59, 1920, 1081)),
    # 4:3 source on 16:9: side bars only
    ((1920, 1080), (320, 240), (240, 0, 1440, 1080)),
    ((2560, 1440), (320, 240), (320, 0, 1920, 1440)),
    ((1366, 768), (320, 240), (171, 0, 1024, 768)),
    # 4:3 screen
    ((1024, 768), (320, 240), (0, 0, 1024, 768)),
    ((1600, 1200), (426, 240), (0, 149, 1600, 901)),
]


@pytest.mark.parametrize(("screen", "source", "expected"), CASES)
def test_fullscreen_destination_rect(monkeypatch, screen, source, expected):
    window, fake = _build(monkeypatch, screen, source)
    assert _rect(window) == expected
    window.present(bytes(source[0] * source[1] * 2))
    assert fake.copies[-1] == expected  # what is really blitted to the screen


def test_fill_is_sharp_bilinear(monkeypatch):
    _, fake = _build(monkeypatch, (1920, 1080), (426, 240))
    assert list(fake.targets.values()) == [(1704, 960)]  # integer 4x, then one linear pass


def test_integer_fit_needs_no_prescale_target(monkeypatch):
    window, fake = _build(monkeypatch, (1280, 960), (320, 240))
    assert _rect(window) == (0, 0, 1280, 960)
    assert fake.targets == {}


def test_integer_scale_keeps_the_whole_number_fit(monkeypatch):
    window, fake = _build(monkeypatch, (1920, 1080), (426, 240), integer_scale=True)
    assert _rect(window) == (108, 60, 1704, 960)
    assert fake.targets == {}


def test_scale_n_still_caps_in_fullscreen(monkeypatch):
    window, _ = _build(monkeypatch, (1920, 1080), (320, 240), scale_mode=2)
    assert _rect(window) == (640, 300, 640, 480)


def test_scanlines_keep_the_whole_number_fit(monkeypatch):
    window, _ = _build(monkeypatch, (1920, 1080), (320, 240), scanlines=True)
    assert _rect(window) == (320, 60, 1280, 960)
    assert window._overlay is not None


def test_windowed_is_unchanged(monkeypatch):
    window, fake = _build(monkeypatch, (2560, 1440), (426, 240), fullscreen=False)
    assert _rect(window) == (108, 60, 1704, 960)
    assert fake.targets == {}


def test_f11_fills_and_returns_to_the_whole_number_fit(monkeypatch):
    # The window already has the display's size, so no SIZE_CHANGED need arrive.
    window, fake = _build(monkeypatch, (1920, 1080), (426, 240), fullscreen=False)
    _f11(window)
    assert _rect(window) == (0, 0, 1920, 1080)
    assert len(fake.targets) == 1
    _f11(window)
    assert _rect(window) == (108, 60, 1704, 960)
    assert fake.targets == {}


def test_source_change_in_fullscreen_refits(monkeypatch):
    window, fake = _build(monkeypatch, (1920, 1080), (426, 240))
    window.set_source_size((320, 240))
    assert _rect(window) == (240, 0, 1440, 1080)
    assert list(fake.targets.values()) == [(1280, 960)]


def test_no_render_targets_falls_back_to_whole_numbers(monkeypatch, capsys):
    window, _ = _build(monkeypatch, (1920, 1080), (426, 240), fail_target=True)
    assert _rect(window) == (108, 60, 1704, 960)
    window.present(bytes(426 * 240 * 2))
    assert capsys.readouterr().err.count("whole-number") == 1


# -- DPI awareness ----------------------------------------------------------


class _Fn:
    def __init__(self, log, name, result):
        self.log, self.name, self.result = log, name, result

    def __call__(self, *args):
        self.log.append((self.name, *(getattr(a, "value", a) for a in args)))
        return self.result


class _DLL:
    def __init__(self, log, **results):
        for name, result in results.items():
            setattr(self, name, _Fn(log, name, result))


class _Windll:
    def __init__(self, log, *, context=None, shcore=None, legacy=1):
        user32 = {"SetProcessDPIAware": legacy}
        if context is not None:
            user32["SetProcessDpiAwarenessContext"] = context
        self.user32 = _DLL(log, **user32)
        if shcore is not None:
            self.shcore = _DLL(log, SetProcessDpiAwareness=shcore)


def _names(log):
    return [entry[0] for entry in log]


def test_dpi_prefers_per_monitor_v2():
    log: list = []
    sdl_window.make_dpi_aware(_Windll(log, context=1, shcore=0))
    assert _names(log) == ["SetProcessDpiAwarenessContext"]
    assert log[0][1] == ctypes.c_void_p(-4).value


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"shcore": 0}, ["SetProcessDpiAwareness"]),  # Windows 8.1
        ({}, ["SetProcessDPIAware"]),  # Windows 7: no shcore
        (
            {"context": 0, "shcore": -1},
            ["SetProcessDpiAwarenessContext", "SetProcessDpiAwareness", "SetProcessDPIAware"],
        ),
    ],
)
def test_dpi_falls_back(kwargs, expected):
    log: list = []
    sdl_window.make_dpi_aware(_Windll(log, **kwargs))
    assert _names(log) == expected


def test_dpi_is_a_no_op_without_windll(monkeypatch):
    monkeypatch.delattr(ctypes, "windll", raising=False)
    sdl_window.make_dpi_aware()


def test_window_is_dpi_aware_before_sdl_video_init(monkeypatch):
    order: list[str] = []
    monkeypatch.setattr(sdl_window, "make_dpi_aware", lambda: order.append("dpi"))
    monkeypatch.setattr(_FakeSDL, "init_video", lambda self: order.append("video"))
    _build(monkeypatch, (1920, 1080), (320, 240))
    assert order == ["dpi", "video"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_dpi_awareness_on_real_windows():
    sdl_window.make_dpi_aware()
    awareness = ctypes.c_int(-1)
    assert ctypes.windll.shcore.GetProcessDpiAwareness(None, ctypes.byref(awareness)) == 0
    assert awareness.value in (1, 2)  # system or per-monitor aware, not 0 (unaware)


# -- CLI --------------------------------------------------------------------


def test_cli_parses_integer_scale():
    parser = cli.build_parser()
    assert parser.parse_args(["play", "/x", "--integer-scale"]).integer_scale is True
    assert parser.parse_args(["play", "/x"]).integer_scale is False


def test_cli_refuses_integer_scale_with_sharp(capsys):
    assert cli.main(["play", "/x", "--integer-scale", "--filter", "sharp"]) == 2
    assert "--integer-scale cannot be combined with --filter sharp" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("extra", "expected"),
    [((), False), (("--integer-scale",), True), (("--authentic",), True)],
)
def test_play_tells_the_window_which_fit(tmp_path, monkeypatch, extra, expected):
    given: list[dict] = []

    class Recording(_FakeWindow):
        def __init__(self, *args, **kwargs):
            given.append(dict(kwargs))
            kwargs.pop("integer_scale", None)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(cli, "Window", Recording)
    root = build_install(tmp_path / "game")
    assert cli.main(["play", str(root), "--fullscreen", "--seconds", "1", *extra]) == 0
    assert given[0].get("integer_scale", False) is expected
