"""HUD art at k = 2 goes through the EPX stamp path (UPS-2); synthetic fixtures only."""

from __future__ import annotations

import dataclasses

from lomax_modern.engine.hud import (
    FADE_ALPHA,
    HUD_ELEMENTS,
    Hud,
    HudClip,
    HudElement,
    HudSprite,
)
from lomax_modern.renderer import (
    PALETTE_ENTRY_COUNT,
    Framebuffer,
    Palette565,
    ScaledFramebuffer,
    mix565,
)
from lomax_modern.upscale import epx2

PAL = Palette565(0, tuple(0x0800 + 0x21 * i for i in range(PALETTE_ENTRY_COUNT)))
BACK = 0x1234
W, H = 40, 30


class _State:
    tick_count = 0
    flash_timer = 0
    weapon_select = 0
    weapon_counts = (0,) * 6
    spare_helmet = 0
    lives = 0
    coins = 0
    freed_lemmings = 0


def _expected(layers, alpha=None):
    """Plain-python expectation: EPX of each (indices, w, h, x, y) over a 2x backdrop."""
    out = [[BACK] * (W * 2) for _ in range(H * 2)]
    for indices, w, h, x, y in layers:
        grid = [list(indices[r * w : (r + 1) * w]) for r in range(h)]
        big = epx2(grid, w, h, 0)
        for r, row in enumerate(big):
            for c, idx in enumerate(row):
                if idx == 0:
                    continue
                word = PAL.words[idx]
                if alpha is not None:
                    word = mix565(word, out[2 * y + r][2 * x + c], alpha)
                out[2 * y + r][2 * x + c] = word
    return [v for row in out for v in row]


def _hud(poses, **part_kw) -> Hud:
    part = dataclasses.replace(HUD_ELEMENTS[1].parts[1], anchor="left", **part_kw)
    clip = HudClip("Display", "EINS", poses)
    return Hud({part.clip: clip}, (HudElement("e", False, (part,), lambda _s: 0),))


def _draw(hud: Hud, k: int):
    fb = (
        ScaledFramebuffer(W, H, fill=BACK, scale=2)
        if k == 2
        else Framebuffer(W, H, BACK)
    )
    hud.draw(fb, _State(), PAL)
    return fb


# An L-shaped sprite with a hole: EPX actually rounds the corners.
L = (1, 0, 0, 1, 1, 0, 1, 1, 2)


def test_plain_layer_equals_epx_of_the_sprite() -> None:
    hud = _hud(((HudSprite(0, 0, 3, 3, L),),), stacked=False, origin=(10, 5))
    assert list(_draw(hud, 2).pixels) == _expected([(L, 3, 3, 10, 5)])


def test_colours_come_from_the_1x_frame_and_silhouette_is_replicated() -> None:
    hud = _hud(((HudSprite(0, 0, 3, 3, L),),), stacked=False, origin=(10, 5))
    one, two = _draw(hud, 1), _draw(hud, 2)
    assert set(two.pixels) <= set(one.pixels)
    for y in range(2 * H):
        for x in range(2 * W):
            drawn1 = one.pixels[(y // 2) * W + x // 2] != BACK
            assert (two.pixels[y * 2 * W + x] != BACK) == drawn1


def test_dim_part_blends_against_the_backdrop() -> None:
    hud = _hud(((HudSprite(0, 0, 3, 3, L),),), stacked=False, origin=(10, 5), dim=True)
    assert list(_draw(hud, 2).pixels) == _expected([(L, 3, 3, 10, 5)], alpha=FADE_ALPHA)


def test_stacked_flipped_layer_mirrors_rows_and_bonus_filter_holds() -> None:
    text = HudSprite(0, 0, 2, 1, (4, 5))
    bottom = HudSprite(0, 6, 3, 3, L)
    hud = _hud(
        ((text,), (bottom,)),
        stacked=True,
        vflip_layers=frozenset({1}),
        bonus_layers=frozenset({0}),
        origin=(8, 4),
    )
    mirrored = tuple(v for r in (2, 1, 0) for v in L[r * 3 : r * 3 + 3])
    assert list(_draw(hud, 2).pixels) == _expected([(mirrored, 3, 3, 8, 10)])
    hud.bonus_level = True
    assert list(_draw(hud, 2).pixels) == _expected(
        [((4, 5), 2, 1, 8, 4), (mirrored, 3, 3, 8, 10)]
    )


def test_mirrored_tuple_is_built_once() -> None:
    bottom = HudSprite(0, 6, 3, 3, L)
    hud = _hud(
        ((bottom,),),
        stacked=True,
        vflip_layers=frozenset({0}),
        bonus_layers=frozenset(),
        origin=(8, 4),
    )
    _draw(hud, 2)
    first = hud._mirrored[id(bottom)][1]
    _draw(hud, 2)
    assert hud._mirrored[id(bottom)][1] is first


def test_clipped_at_the_view_edge() -> None:
    hud = _hud(((HudSprite(0, 0, 3, 3, L),),), stacked=False, origin=(-1, H - 2))
    fb = _draw(hud, 2)
    assert len(fb.pixels) == 4 * W * H
    assert any(p != BACK for p in fb.pixels)
