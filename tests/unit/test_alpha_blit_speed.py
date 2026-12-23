"""t_3686739a: alpha blits and pulsing sprites do no per-pixel work per frame, same picture.

Level 1.0's water (``WAV3``, blended) cost a Python loop over every physical pixel of every
frame, and the blowfish rebuilt its scaled stamp every frame.
"""

from __future__ import annotations

from array import array

import pytest

from lomax_modern import renderer
from lomax_modern.engine.ballon import scaled_layer
from lomax_modern.renderer import (
    STAMPS,
    Palette565,
    mix565,
    new_framebuffer,
)
from lomax_modern.upscale import epx_flat

_W, _H = 11, 7
_CLEAR = 0
_SPRITE = tuple(_CLEAR if (x * 3 + y) % 7 == 0 else 1 + (x // 2 + y * 3) % 250
                for y in range(_H) for x in range(_W))  # fmt: skip


def _palette() -> Palette565:
    return Palette565(1, tuple((i * 2111 + 5 * i * i) & 0xFFFF for i in range(256)))


def _reference(under: list, fw: int, fh: int, art, w: int, h: int, pal, x0, y0, alpha) -> list:
    out = list(under)
    for y in range(h):
        for x in range(w):
            index = art[y * w + x]
            if index != _CLEAR and 0 <= x0 + x < fw and 0 <= y0 + y < fh:
                at = (y0 + y) * fw + x0 + x
                out[at] = mix565(pal.word(index), out[at], alpha)
    return out


def _noise(n: int) -> list:
    return [(i * 40503 + (i >> 3) * 977) & 0xFFFF for i in range(n)]


@pytest.mark.parametrize("scale", [1, 2, 4])
@pytest.mark.parametrize("alpha", [0, 1, 138, 160, 254, 255])
@pytest.mark.parametrize("at", [(3, 2), (-4, -3), (14, 9), (-20, 2), (2, 40)])
def test_alpha_blit_equals_the_per_pixel_reference(scale: int, alpha: int, at) -> None:
    fw, fh = 20, 13
    fb = new_framebuffer(fw, fh, 0, scale)
    pw, ph = fw * scale, fh * scale
    under = _noise(pw * ph)
    fb.pixels = under[:] if scale == 1 else array("H", under)
    pal = _palette()
    if scale == 1:
        art, w, h = _SPRITE, _W, _H
    else:
        art, w, h = epx_flat(_SPRITE, _W, _H, _CLEAR, scale // 2)
    fb.blit_sprite_alpha(_SPRITE, _W, _H, pal, *at, alpha)
    want = _reference(under, pw, ph, art, w, h, pal, at[0] * scale, at[1] * scale, alpha)
    assert list(fb.pixels) == want


def test_alpha_blit_is_exact_for_every_under_word() -> None:
    """All 65536 destination words, two sources: the lane arithmetic never carries or rounds."""
    pal = Palette565(1, (0, 0xFFFF, 0x8410) + (0,) * 253)
    for index, alpha in ((1, 138), (2, 160)):
        fb = new_framebuffer(65536, 1, 0)
        fb.pixels = list(range(65536))
        fb.blit_sprite_alpha(bytes([index]) * 65536, 65536, 1, pal, 0, 0, alpha)
        assert fb.pixels == [mix565(pal.word(index), d, alpha) for d in range(65536)]


@pytest.mark.parametrize("scale", [1, 4])
def test_alpha_blit_builds_its_art_once_and_blends_no_pixel_in_python(
    scale: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    fb = new_framebuffer(20, 13, 0x1234, scale)
    pal = _palette()
    sprite = bytes(_SPRITE)
    fb.blit_sprite_alpha(sprite, _W, _H, pal, 3, 2, 138)
    builds = STAMPS.builds

    def per_pixel(*_args, **_kwargs):
        raise AssertionError("per-pixel work on a later frame")

    for name in ("mix565", "rgb565_to_rgb8", "_resolve", "epx_flat"):
        monkeypatch.setattr(renderer, name, per_pixel, raising=False)
    for x in range(-5, 18):
        fb.blit_sprite_alpha(sprite, _W, _H, pal, x, 2, 138)
    assert STAMPS.builds == builds


class _Layer:
    indices = _SPRITE
    width, height, dx, dy = _W, _H, -5, -3


def test_scaled_layer_reuses_its_art_so_its_stamp_is_built_once() -> None:
    pal = _palette()
    first = scaled_layer(_Layer, 1300)
    assert first[1:] == (_W * 1300 // 1000, _H * 1300 // 1000, -7, -4)
    assert scaled_layer(_Layer, 1300)[0] is first[0]
    assert scaled_layer(_Layer, 700)[0] is not first[0]
    fb = new_framebuffer(32, 24, 0, 4)
    indices, w, h, *_ = first
    fb.blit_sprite(indices, w, h, pal, 2, 2)
    builds = STAMPS.builds
    for _ in range(3):
        indices, w, h, *_ = scaled_layer(_Layer, 1300)
        fb.blit_sprite(indices, w, h, pal, 2, 2)
    assert STAMPS.builds == builds
