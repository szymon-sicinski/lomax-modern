"""FL85: four more Lorock text box looks behind ``--textbox``.  Synthetic font and text only.

The synthetic font mimics the structure of the real one (7 palette indices: five body greys,
a light edge and a black outline, drawn around the body) without containing any of its pixels.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.cli import build_parser
from lomax_modern.end_dialog import FONT as FONT_5X7
from lomax_modern.engine import lorock as lk
from lomax_modern.engine import lorock_text as lt
from lomax_modern.renderer import Framebuffer, Palette565

VARIANTS = ("shadow", "spaced", "plain", "large")
GLYPH_VARIANTS = ("shadow", "spaced", "large")  # the three that stamp the game's glyphs
PAIRS = {"R/A": ("R", "A"), "W/U": ("W", "U"), "N/H": ("N", "H")}

# index -> RGB, like the real slot: five body greys, a light edge, a black outline
_RGB = {
    1: (165, 166, 156),
    2: (132, 113, 115),
    3: (99, 81, 82),
    4: (66, 48, 49),
    5: (33, 16, 16),
    6: (231, 231, 231),
    7: (0, 0, 0),
}


def _w565(r: int, g: int, b: int) -> int:
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


PALETTE = Palette565(
    0, tuple(_w565(*_RGB[i]) if i in _RGB else 0 for i in range(256))
)


def _shape(k: int) -> set[tuple[int, int]]:
    """Body silhouette of keyframe ``k``: a 6 x 6 block; the 'second' of a confusable pair
    differs from the first in 3 corner pixels only."""
    body = {(x, y) for x in range(1, 7) for y in range(1, 7)}
    if k in (17, 22, 13):  # R, W, N: three body pixels fewer than A, U, H
        body -= {(6, 6), (5, 6), (6, 5)}
    return body


def _glyph(k: int) -> tuple:
    body = _shape(k)
    phase = {0: 0, 17: 2, 20: 0, 22: 2, 7: 0, 13: 2}.get(k, k % 4)
    px = [0] * 64
    for x in range(8):
        for y in range(8):
            ring = any(
                (x + dx, y + dy) in body for dx in (-1, 0, 1) for dy in (-1, 0, 1)
            )
            if (x, y) in body:
                px[y * 8 + x] = 1 + (x + 2 * y + phase) % 4
            elif ring:
                px[y * 8 + x] = 7
    return (SimpleNamespace(indices=bytes(px), width=8, height=8, dx=0, dy=-7),)


def _k(ch: str) -> int:
    return lk.glyph_index(ord(ch))


FONT = SimpleNamespace(poses=[_glyph(k) for k in range(46)], palette_slot=6)


@pytest.fixture(autouse=True)
def _fresh_cache():
    lk._TEXT_CACHE.clear()
    yield
    lk._TEXT_CACHE.clear()


def _render(
    lines=(b"AB C", b"XY!?"), width=320, height=240, background=0x7BEF, **kw
) -> Framebuffer:
    fb = Framebuffer(width, height)
    fb.pixels = [background] * (width * height)
    box = SimpleNamespace(spawned=True, box_alive=True, box_visible=True, lines=lines)
    state = SimpleNamespace(entities=SimpleNamespace(lorocks=[box]))
    lk.draw_text_boxes(fb, SimpleNamespace(cset_font=FONT), state, PALETTE, **kw)
    return fb


def _rgb(word: int) -> tuple[int, int, int]:
    r, g, b = word >> 11, (word >> 5) & 63, word & 31
    return r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2


def _differing(fa: Framebuffer, fb: Framebuffer, floor: float = 0.05) -> int:
    """Pixels whose relative luminance differs by at least ``floor`` (what the eye sees)."""
    assert len(fa.pixels) == len(fb.pixels)
    return sum(
        1
        for a, b in zip(fa.pixels, fb.pixels)
        if abs(lk._luminance(a) - lk._luminance(b)) >= floor
    )


def _pair_counts(style: str) -> dict[str, int]:
    return {
        name: _differing(
            _render(lines=(a.encode(),), style=style),
            _render(lines=(b.encode(),), style=style),
        )
        for name, (a, b) in PAIRS.items()
    }


def _panel(style: str, **kw) -> int:
    """The panel colour of a box on a mid-grey background (top-left corner interior)."""
    fb = _render(lines=(b"A",), style=style, **kw)
    fx0, fy0, _x1, _y1 = lt.frame_rect(style, (b"A",), 320, 240, FONT, PALETTE)
    return fb.pixel(fx0 + lk.FRAME_PX + 1, fy0 + lk.FRAME_PX + 1)


# --- the switch ------------------------------------------------------------------------------


def test_style_list_keeps_the_old_ones_first() -> None:
    assert lk.TEXT_BOX_STYLES[:2] == ("original", "readable")
    assert lk.TEXT_BOX_STYLES[2:] == VARIANTS


@pytest.mark.parametrize("command", ["play", "window", "slice", "present"])
def test_cli_accepts_every_variant(command: str) -> None:
    parser = build_parser()
    for style in VARIANTS:
        args = parser.parse_args([command, "/tmp/game", "--textbox", style])
        assert args.textbox == style


def test_default_is_shadow_and_authentic_stays_original() -> None:
    assert lk.resolve_text_box_style(None, None) == "shadow"
    assert lk.resolve_text_box_style(True, None) == "shadow"
    assert lk.resolve_text_box_style(False, None) == "original"
    for style in lk.TEXT_BOX_STYLES:
        for modern in (None, True, False):
            assert lk.resolve_text_box_style(modern, style) == style


def test_default_render_is_shadow_not_readable() -> None:
    default = lk.resolve_text_box_style(None, None)
    assert _render(style=default).pixels == _render(style="shadow").pixels
    assert _render(style=default).pixels != _render(style="readable").pixels


@pytest.mark.parametrize("command", ["play", "window", "slice", "present"])
def test_cli_help_names_shadow_as_default(command: str) -> None:
    sub = next(
        a for a in build_parser()._actions if hasattr(a, "choices") and a.choices
    ).choices[command]
    text = " ".join(sub.format_help().split())
    assert "(default: shadow" in text


def test_slice_report_line_names_the_default_look(tmp_path) -> None:
    from tests.unit.test_lorock import _state, _talking

    state = _state(tmp_path)
    lor = _talking(state)
    lor.lines, lor.box_alive, lor.box_visible = (b"AB", b"CD"), True, True
    lines = [
        ln
        for ln in lk.lorocks_report(
            state, lk.resolve_text_box_style(None, None)
        ).splitlines()
        if ln.startswith("lorock: box")
    ]
    assert len(lines) == 1 and lines[0].startswith("lorock: box shadow, text contrast")
    authentic = lk.lorocks_report(state, lk.resolve_text_box_style(False, None))
    assert "lorock: box original (authentic look)" in authentic


# --- the diagnosis: flat colour + the glyph's own outline merge confusable letters -----------


def test_readable_merges_confusable_pairs() -> None:
    counts = _pair_counts("readable")
    assert counts["R/A"] < 12 and counts["W/U"] < 12 and counts["N/H"] < 12, counts


@pytest.mark.parametrize("style", VARIANTS)
def test_variants_keep_confusable_pairs_apart(style: str) -> None:
    counts = _pair_counts(style)
    floor = 12
    assert min(counts.values()) >= floor, counts


def test_plain_pairs_use_the_5x7_font_at_2x() -> None:
    # at 1x (the fallback) the same pairs differ in only a handful of pixels
    for name, (a, b) in PAIRS.items():
        bits = sum(
            (ra ^ rb).bit_count() for ra, rb in zip(FONT_5X7[a], FONT_5X7[b])
        )
        assert 4 * bits >= 12, name


# --- glyph pixels are not fattened ------------------------------------------------------------


def _ink(style: str, lines=(b"A",)) -> set[tuple[int, int]]:
    """Bright (text) pixels of a box."""
    fb = _render(lines=lines, style=style)
    return {
        (i % fb.width, i // fb.width)
        for i, p in enumerate(fb.pixels)
        if max(_rgb(p)) >= 150
    }


@pytest.mark.parametrize("style", ["shadow", "spaced"])
def test_glyph_pixels_are_the_fonts_body_pixels_only(style: str) -> None:
    ink = _ink(style)
    xs = sorted({x for x, _ in ink})
    ys = sorted({y for _, y in ink})
    x0, y0 = xs[0], ys[0]
    got = {(x - x0, y - y0) for x, y in ink}
    body = _shape(_k("A"))
    bx, by = min(x for x, _ in body), min(y for _, y in body)
    assert got == {(x - bx, y - by) for x, y in body}


def test_shadow_is_one_pixel_down_right_and_dark() -> None:
    # a font of single-pixel glyphs: the shadow is the only other thing drawn
    dot = SimpleNamespace(
        indices=bytes(1 if (x, y) == (3, 3) else 0 for y in range(8) for x in range(8)),
        width=8,
        height=8,
        dx=0,
        dy=-7,
    )
    font = SimpleNamespace(poses=[(dot,)] * 46, palette_slot=6)
    fb = Framebuffer(320, 240)
    fb.pixels = [0x7BEF] * (320 * 240)
    box = SimpleNamespace(spawned=True, box_alive=True, box_visible=True, lines=(b"A",))
    state = SimpleNamespace(entities=SimpleNamespace(lorocks=[box]))
    lk.draw_text_boxes(fb, SimpleNamespace(cset_font=font), state, PALETTE, style="shadow")
    x0, y0, x1, y1 = lt.frame_rect("shadow", (b"A",), 320, 240, font, PALETTE)
    inner = {
        (i % 320, i // 320): p
        for i, p in enumerate(fb.pixels)
        if x0 + 4 <= i % 320 < x1 - 4 and y0 + 4 <= i // 320 < y1 - 4
    }
    ink = [xy for xy, p in inner.items() if max(_rgb(p)) >= 150]
    dark = [xy for xy, p in inner.items() if p == lt.SHADOW_COLOUR]
    assert len(ink) == 1
    assert dark == [(ink[0][0] + 1, ink[0][1] + 1)]


def test_spaced_adds_no_shadow_and_no_halo() -> None:
    # the only dark pixels are the glyph's own outline index (the font's ring), none added
    ring = sum(1 for p in _glyph(_k("A"))[0].indices if p == 7)
    fb = _render(lines=(b"A",), style="spaced")
    assert sum(1 for p in fb.pixels if p == lt.SHADOW_COLOUR) == ring
    shadowed = _render(lines=(b"A",), style="shadow")
    assert sum(1 for p in shadowed.pixels if p == lt.SHADOW_COLOUR) > ring


# --- panel -------------------------------------------------------------------------------------


@pytest.mark.parametrize("style", VARIANTS)
def test_panel_is_opaque(style: str) -> None:
    assert lt.PANEL_ALPHA >= 95
    dark = _panel(style, background=0x0000)
    light = _panel(style, background=0xFFFF)
    for shift, mask in ((11, 31), (5, 63), (0, 31)):
        assert abs(((light >> shift) & mask) - ((dark >> shift) & mask)) <= 0.05 * mask


# --- spacing -----------------------------------------------------------------------------------


def _columns(style: str, text: bytes) -> list[int]:
    ink = _ink(style, (text,))
    cols = sorted({x for x, _ in ink})
    # start columns of runs
    return [c for c in cols if c - 1 not in cols]


def _rows(style: str, n: int) -> list[int]:
    ink = _ink(style, (b"A" * 19,) * n)  # 19 columns: no re-wrap merges lines
    rows = sorted({y for _, y in ink})
    return [r for r in rows if r - 1 not in rows]


@pytest.mark.parametrize(("style", "advance"), [("shadow", 9), ("spaced", 10)])
def test_letter_spacing(style: str, advance: int) -> None:
    starts = _columns(style, b"AAA")
    # a 6 px body plus >= 2 px gap makes three runs
    assert len(starts) == 3
    assert starts[1] - starts[0] == starts[2] - starts[1] == advance


@pytest.mark.parametrize(("style", "pitch"), [("shadow", 11), ("spaced", 12)])
def test_line_pitch(style: str, pitch: int) -> None:
    starts = _rows(style, 3)
    assert len(starts) == 3
    assert starts[1] - starts[0] == starts[2] - starts[1] == pitch


# --- B: wrapping at the new width, never clipped ----------------------------------------------


def test_spaced_wraps_at_the_new_width_and_adds_lines() -> None:
    lines = (
        b"AAAAA BBBBB CCCCC DDDDD",
        b"EEEEE FFFFF GGGGG HHHHH",
        b"IIIII JJJJJ KKKKK LLLLL",
    )
    plan = lt.plan_box("spaced", lines, 320, 240, FONT, PALETTE)
    assert len(plan.lines) > len(lines)
    assert all(len(line) * plan.advance <= plan.text_width for line in plan.lines)
    assert b" ".join(plan.lines) == b" ".join(lines)  # same words, same order


def test_spaced_shrinks_spacing_instead_of_clipping() -> None:
    lines = tuple(b"AAAA BBBB CCCC DDDD EEEE" for _ in range(9))
    roomy = lt.plan_box("spaced", lines, 320, 240, FONT, PALETTE)
    tight = lt.plan_box("spaced", lines, 320, 150, FONT, PALETTE)
    assert (roomy.tracking, roomy.pitch) == (2, 12)
    assert tight.tracking < roomy.tracking or tight.pitch < roomy.pitch
    _render(lines=lines, height=150, style="spaced")
    _x0, y0, _x1, y1 = lt.frame_rect("spaced", lines, 320, 150, FONT, PALETTE)
    assert 0 <= y0 and y1 <= 150  # the whole frame is inside the view


# --- C: our own 5x7 font -----------------------------------------------------------------------


def test_plain_draws_the_5x7_font_at_2x() -> None:
    fb = _render(lines=(b"H",), style="plain")
    ink = {
        (i % fb.width, i // fb.width)
        for i, p in enumerate(fb.pixels)
        if p == lt.PLAIN_TEXT_COLOUR
    }
    x0, y0 = min(x for x, _ in ink), min(y for _, y in ink)
    want = {
        (2 * c + dx, 2 * r + dy)
        for r, bits in enumerate(FONT_5X7["H"])
        for c in range(5)
        if bits >> (4 - c) & 1
        for dx in (0, 1)
        for dy in (0, 1)
    }
    assert {(x - x0, y - y0) for x, y in ink} == want


def test_plain_does_not_hyphenate_and_rejoins_engine_hyphens() -> None:
    plan = lt.plan_box("plain", (b"WON-", b"DERFUL DAY"), 320, 240, FONT, PALETTE)
    assert b" ".join(plan.lines) == b"WONDERFUL DAY"
    assert all(not line.endswith(b"-") for line in plan.lines)
    # a real dash between letters of different words is kept
    plan = lt.plan_box("plain", (b"A - B",), 320, 240, FONT, PALETTE)
    assert b" ".join(plan.lines) == b"A - B"


def test_plain_unknown_bytes_use_the_fallback_glyph_and_never_crash() -> None:
    fb = _render(lines=(b"\x80\xff\x01",), style="plain")
    qm = _render(lines=(b"???",), style="plain")
    assert fb.pixels == qm.pixels


def test_plain_is_2x_when_it_fits_else_1x_with_8px_pitch() -> None:
    short = lt.plan_box("plain", (b"HELLO",), 320, 240, FONT, PALETTE)
    assert (short.scale, short.pitch) == (2, 18)
    long = tuple(b"WORD " * 5 for _ in range(16))
    big = lt.plan_box("plain", long, 320, 240, FONT, PALETTE)
    assert (big.scale, big.pitch) == (1, 8)
    _x0, y0, _x1, y1 = lt.frame_rect("plain", long, 320, 240, FONT, PALETTE)
    assert y1 - y0 <= 240


# --- D: large glyphs, with the fallback --------------------------------------------------------


def test_large_is_double_size_when_it_fits() -> None:
    plan = lt.plan_box("large", (b"AB", b"CD", b"EF"), 320, 240, FONT, PALETTE)
    assert plan.scale == 2 and plan.style == "large"


def test_large_falls_back_to_shadow_when_it_cannot_hold_three_lines() -> None:
    lines = (b"AB", b"CD", b"EF")
    # a 60 px view cannot hold three 16 px lines plus the frame
    small = lt.plan_box("large", lines, 320, 60, FONT, PALETTE)
    assert small.style == "shadow" and small.scale == 1
    assert _render(lines=lines, height=60, style="large").pixels == _render(
        lines=lines, height=60, style="shadow"
    ).pixels


def test_large_falls_back_when_the_message_would_not_fit() -> None:
    lines = tuple(b"AAAA BBBB CCCC DDDD" for _ in range(14))
    plan = lt.plan_box("large", lines, 320, 240, FONT, PALETTE)
    assert plan.style == "shadow"
    assert plan.lines == lines  # the fallback keeps the engine's own line breaks


# --- everything ----------------------------------------------------------------------------------


@pytest.mark.parametrize("style", VARIANTS)
@pytest.mark.parametrize("width", [320, 426])
@pytest.mark.parametrize("n", [1, 2, 5, 9, 12])
def test_box_stays_inside_the_view(style: str, width: int, n: int) -> None:
    lines = (b"AAAA BBBB CCCC DDDD",) * n
    fb = _render(lines=lines, width=width, style=style)
    x0, y0, x1, y1 = lt.frame_rect(style, lines, width, 240, FONT, PALETTE)
    assert 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= 240
    changed = {
        (i % width, i // width) for i, p in enumerate(fb.pixels) if p != 0x7BEF
    }
    assert changed and all(x0 <= x < x1 and y0 <= y < y1 for x, y in changed)


@pytest.mark.parametrize("style", VARIANTS)
def test_widescreen_centres_by_the_same_shift(style: str) -> None:
    lines = (b"AB", b"CD")
    a = lt.frame_rect(style, lines, 320, 240, FONT, PALETTE)
    b = lt.frame_rect(style, lines, 426, 240, FONT, PALETTE)
    assert b[0] - a[0] == (426 - 320) // 2 and b[1] == a[1] and b[3] == a[3]


@pytest.mark.parametrize("style", VARIANTS)
def test_the_anchor_is_the_original_boxs(style: str) -> None:
    # the text starts where the original's text starts: x BOX_X, y BOX_Y (before any clamp)
    x0, y0, _x1, _y1 = lt.frame_rect(style, (b"AB",), 320, 240, FONT, PALETTE)
    plan = lt.plan_box(style, (b"AB",), 320, 240, FONT, PALETTE)
    assert x0 + lk.FRAME_PX + plan.pad_x == lk.BOX_X
    assert y0 + lk.FRAME_PX + plan.pad_y == lk.BOX_Y


@pytest.mark.parametrize("style", VARIANTS)
def test_worst_case_contrast_is_at_least_7_to_1(style: str) -> None:
    assert lt.variant_contrast(style) >= 7.0
    # measured on the pixels actually drawn: every text pixel against the opaque panel
    fb = _render(lines=(b"AB C", b"XY!?"), style=style, background=0xFFFF)
    panel = _panel(style, background=0xFFFF)
    bright = [p for p in set(fb.pixels) if max(_rgb(p)) >= 150 and p != 0xFFFF]
    assert bright
    assert min(lk.text_contrast_ratio(p, panel) for p in bright) >= 7.0


@pytest.mark.parametrize("style", VARIANTS)
def test_pixels_are_cached_and_cache_is_bounded(style: str) -> None:
    first = _render(style=style)
    (key,) = lk._TEXT_CACHE
    cached = lk._TEXT_CACHE[key]
    assert _render(style=style).pixels == first.pixels
    assert lk._TEXT_CACHE[key] is cached
    for i in range(20):
        _render(lines=(b"A" * (i + 1),), style=style)
    assert len(lk._TEXT_CACHE) == lk._TEXT_CACHE_MAX


@pytest.mark.parametrize("style", VARIANTS)
def test_report_names_the_style_and_its_contrast(style: str) -> None:
    state = SimpleNamespace(
        entities=SimpleNamespace(
            lorocks=[SimpleNamespace(index=0, message=0, note="", touch_tick=-1,
                                     box_tick=-1, left_tick=-1)]
        ),
        level=SimpleNamespace(path="/nonexistent/x.wld"),
    )
    line = [
        ln
        for ln in lk.lorocks_report(state, style).splitlines()
        if ln.startswith("lorock: box")
    ]
    assert line == [f"lorock: box {style}, text contrast {lt.variant_contrast(style):.1f}:1"]


@pytest.mark.parametrize("style", VARIANTS)
def test_the_hud_band_at_the_top_stays_free(style: str) -> None:
    lines = (b"AAAA BBBB CCCC DDDD",) * 14  # tall enough to want to climb
    _x0, y0, _x1, y1 = lt.frame_rect(style, lines, 320, 240, FONT, PALETTE)
    assert y0 >= lt.TOP_CLEAR and y1 <= 240


def test_large_uses_the_width_of_a_widescreen_view() -> None:
    lines = (b"AAAA BBBB CCCC DDDD",) * 9
    assert lt.plan_box("large", lines, 320, 240, FONT, PALETTE).style == "shadow"
    wide = lt.plan_box("large", lines, 426, 240, FONT, PALETTE)
    assert wide.style == "large" and wide.frame[0] >= 0 and wide.frame[2] <= 426


# --- real install (numbers only) -----------------------------------------------------------------


@pytest.mark.realgame
def test_real_install_pairs_and_message_fit() -> None:
    import os
    from pathlib import Path

    from lomax_modern.engine import load_level
    from lomax_modern.renderer import cached_head_palette565

    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR not set")
    level = load_level(Path(game) / "WORLDS" / "MEDIEVAL.WLD")
    font = level.cset_font
    palette = cached_head_palette565(level.sections[level.playfield].head, font.palette_slot)
    lines = lk.lookup_lines(level, 0)
    assert lines

    def one(style: str, ch: str) -> Framebuffer:
        fb = Framebuffer(320, 240)
        fb.pixels = [0x7BEF] * (320 * 240)
        box = SimpleNamespace(spawned=True, box_alive=True, box_visible=True, lines=(ch.encode(),))
        state = SimpleNamespace(entities=SimpleNamespace(lorocks=[box]))
        lk.draw_text_boxes(fb, level, state, palette, style=style)
        return fb

    for style in ("shadow", "spaced", "large"):
        for a, b in PAIRS.values():
            assert _differing(one(style, a), one(style, b)) >= 12, (style, a, b)
    # the flat repaint is what loses them
    assert min(_differing(one("readable", a), one("readable", b)) for a, b in PAIRS.values()) < 12
    for style in VARIANTS:
        for width in (320, 426):
            x0, y0, x1, y1 = lt.frame_rect(style, tuple(lines), width, 240, font, palette)
            assert 0 <= x0 < x1 <= width and lt.TOP_CLEAR <= y0 < y1 <= 240, (style, width)
