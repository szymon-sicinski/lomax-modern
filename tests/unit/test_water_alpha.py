"""FL100: the water body is a real alpha blend, the crest is drawn over it (§2.47.a)."""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine.water import draw_water_back, draw_water_front
from lomax_modern.renderer import (
    Framebuffer,
    Palette565,
    blend_rgb8,
    mix565,
    rgb565_to_rgb8,
)
from tests.fixtures.water import SURFACE as S
from tests.fixtures.water import RecordingFB, slot_palette, water_state, with_art

CAM_Y = 464
BACKDROP = (200, 100, 20)


def _w(r: int, g: int, b: int) -> int:
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def _pal(colours: dict[int, int]) -> Palette565:
    words = [0] * 256
    for i, w in colours.items():
        words[i] = w
    return Palette565(5, tuple(words))


def _state(tmp_path: Path, view_w: int = 320):
    state = with_art(water_state(tmp_path, feet=300.0))
    state.entities.water.ticks = 0
    state.view_w = view_w
    return state


def test_known_answer_40_80_160_over_200_100_20() -> None:
    assert blend_rgb8((40, 80, 160), BACKDROP, 138) == (113, 89, 95)


def test_blend_extremes_and_identity() -> None:
    assert blend_rgb8((255, 255, 255), (0, 0, 0), 138) == (138, 138, 138)
    assert blend_rgb8((7, 9, 11), (7, 9, 11), 138) == (7, 9, 11)


def test_mix565_expands_blends_and_repacks_truncating() -> None:
    src, dst = _w(40, 80, 160), _w(*BACKDROP)
    r, g, b = blend_rgb8(rgb565_to_rgb8(src), rgb565_to_rgb8(dst), 138)
    assert mix565(src, dst) == (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def test_alpha_sprite_shows_an_asymmetric_backdrop_through_it() -> None:
    fb = Framebuffer(4, 3)
    back = [
        _w(10 + 50 * x, 20 * y + 5, 200 - 40 * x) for y in range(3) for x in range(4)
    ]
    for i, w in enumerate(back):
        fb.pixels[i] = w
    src = _w(40, 80, 160)
    fb.blit_sprite_alpha((7,) * 12, 4, 3, _pal({7: src}), 0, 0, 138)
    for i, w in enumerate(back):
        assert fb.pixels[i] == mix565(src, w, 138)
    # every pixel differs from its backdrop and from the source: no checker, no opaque
    assert all(fb.pixels[i] not in (back[i], src) for i in range(12))


def test_alpha_sprite_skips_the_key_and_clips() -> None:
    fill = _w(*BACKDROP)
    fb = Framebuffer(4, 2, fill=fill)
    pal = _pal({7: _w(40, 80, 160)})
    fb.blit_sprite_alpha((0, 7, 7, 7), 2, 2, pal, 3, 0, 138)  # only (3,0) is on screen
    assert fb.pixels[3] == fill  # that pixel is the key
    fb.blit_sprite_alpha((7, 0, 7, 7), 2, 2, pal, 3, 0, 138)
    assert fb.pixels[3] != fill and fb.pixels[7] != fill
    assert fb.pixels[:3] == [fill] * 3  # nothing leaked left


def test_front_body_is_alpha_138_and_comes_before_the_crest(tmp_path: Path) -> None:
    fb = RecordingFB()
    draw_water_front(fb, _state(tmp_path), slot_palette, 0, CAM_Y)
    body = [c for c, a in zip(fb.calls, fb.alphas) if a is not None]
    assert len(body) == 6 and {a for a in fb.alphas if a is not None} == {138}
    assert all(c[3] == 3 and c[2] == 4 for c in body)  # WAV3: 4 x 3
    assert [a is not None for a in fb.alphas] == [True] * 6 + [False] * (
        len(fb.calls) - 6
    )


def test_crest_over_body_is_opaque_and_body_blends_the_backdrop(tmp_path: Path) -> None:
    state = _state(tmp_path)
    fill = _w(*BACKDROP)
    fb = Framebuffer(320, 240, fill=fill)
    body, crest = _w(40, 80, 160), _w(255, 0, 0)
    pal = _pal({7: body, 3: crest, 4: crest})
    draw_water_front(fb, state, lambda slot: pal, 0, CAM_Y)
    y_body = S - CAM_Y + 6  # WAV3 is drawn at the body offset, whatever the layer dy
    y_crest = S - CAM_Y - 1  # WAV2 pose 0's first layer: dy -1, 2 rows
    assert fb.pixels[y_body * 320 + 1] == mix565(body, fill, 138)
    assert fb.pixels[y_crest * 320 + 1] == crest


def test_crest_pixel_on_a_body_pixel_is_the_crest(tmp_path: Path) -> None:
    # make the crest's rows land on the body's rows by moving the surface: draw the body
    # alone, then the crest over the same pixels, as the engine's order does.
    fill = _w(*BACKDROP)
    fb = Framebuffer(8, 3, fill=fill)
    body, crest = _w(40, 80, 160), _w(255, 0, 0)
    fb.blit_sprite_alpha((7,) * 24, 8, 3, _pal({7: body}), 0, 0, 138)
    fb.blit_sprite((3,) * 8, 4, 2, _pal({3: crest}), 0, 1)
    assert fb.pixels[8 + 1] == crest
    assert fb.pixels[1] == mix565(body, fill, 138)


def test_back_draws_back_then_wav1_over_it(tmp_path: Path) -> None:
    fb = RecordingFB()
    draw_water_back(fb, _state(tmp_path), slot_palette, 0, CAM_Y)
    assert [c[4] for c in fb.calls[:6]] == [("slot", 6)] * 6  # BACK first
    assert all(c[4] != ("slot", 6) for c in fb.calls[6:])  # then WAV1


def test_wide_view_covers_the_426_view_with_blended_columns(tmp_path: Path) -> None:
    fb = RecordingFB()
    draw_water_front(fb, _state(tmp_path, 426), slot_palette, 37, CAM_Y)
    body = [c for c, a in zip(fb.calls, fb.alphas) if a is not None]
    assert [c[0] for c in body] == [-(37 & 63) + 64 * k for k in range(8)]
    assert body[-1][0] + 64 >= 426  # 8 columns of 64, ceil(426 / 64) + 1
