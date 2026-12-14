"""FL58: the readable Lorock text box [M].  Synthetic font and text only."""

from __future__ import annotations

from array import array
from pathlib import Path
from types import SimpleNamespace
from zlib import crc32

import pytest

from lomax_modern.cli import build_parser
from lomax_modern.engine import lorock as lk
from lomax_modern.engine.render import VIEWPORT_HEIGHT, VIEWPORT_WIDTH, render_tiles
from lomax_modern.renderer import Framebuffer, Palette565
from tests.unit.test_lorock import _state, _talking

#: crc32 of :func:`_render` computed with the drawing code as it was before FL58.
ORIGINAL_GOLDEN = 0x389E006D
LINES = (b"AB C", b"XY!?", b"123")
PALETTE = Palette565(0, tuple((i * 257) & 0xFFFF for i in range(256)))
#: 320 is what both profiles render (modern only scales the surface); 426 is a wider view.
WIDTHS = (VIEWPORT_WIDTH, 426)


@pytest.fixture(autouse=True)
def _fresh_cache():
    lk._TEXT_CACHE.clear()
    yield
    lk._TEXT_CACHE.clear()


def _glyph(k: int) -> tuple:
    px = bytes(
        1 + (k + x + y) % 200 if (x + y * 3 + k) % 4 else 0
        for y in range(8)
        for x in range(8)
    )
    return (SimpleNamespace(indices=px, width=8, height=8, dx=0, dy=0),)


FONT = SimpleNamespace(poses=[_glyph(k) for k in range(46)], palette_slot=6)


def _pattern(width: int, height: int) -> list[int]:
    return [(i * 73) & 0xFFFF for i in range(width * height)]


def _render(
    lines=LINES, width=320, height=240, background: int | None = None, **kw
) -> Framebuffer:
    fb = Framebuffer(width, height)
    if background is None:
        fb.pixels = _pattern(width, height)
    else:
        fb.pixels = [background] * (width * height)
    box = SimpleNamespace(spawned=True, box_alive=True, box_visible=True, lines=lines)
    state = SimpleNamespace(entities=SimpleNamespace(lorocks=[box]))
    lk.draw_text_boxes(fb, SimpleNamespace(cset_font=FONT), state, PALETTE, **kw)
    return fb


def _crc(fb: Framebuffer) -> int:
    return crc32(array("H", fb.pixels).tobytes())


def _changed(fb: Framebuffer, before: list[int]) -> set[tuple[int, int]]:
    assert len(fb.pixels) == len(before)
    return {
        (i % fb.width, i // fb.width)
        for i, (a, b) in enumerate(zip(before, fb.pixels))
        if a != b
    }


def _pixels_of(fb: Framebuffer, colour: int) -> set[tuple[int, int]]:
    return {
        (i % fb.width, i // fb.width) for i, p in enumerate(fb.pixels) if p == colour
    }


def test_original_style_is_unchanged() -> None:
    assert _crc(_render()) == ORIGINAL_GOLDEN
    assert _render(style="original").pixels == _render().pixels
    assert _render(style="readable").pixels != _render().pixels


def test_unknown_style_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown text box style"):
        _render(style="fancy")


@pytest.mark.parametrize("background", [0x7BEF, 0xFFFF])
def test_readable_panel_is_darker_than_the_original_fill(background: int) -> None:
    at = (lk.BOX_X - 5, lk.BOX_Y - 5)  # inside both panels, clear of text
    original = _render(background=background).pixel(*at)
    readable = _render(background=background, style="readable").pixel(*at)
    assert lk._luminance(readable) < lk._luminance(original)


def test_readable_panel_hides_the_background() -> None:
    assert lk.READABLE_PANEL_ALPHA == 90
    at = (lk.BOX_X - 5, lk.BOX_Y - 5)
    dark = _render(background=0x0000, style="readable").pixel(*at)
    light = _render(background=0xFFFF, style="readable").pixel(*at)
    for shift, mask in ((11, 31), (5, 63), (0, 31)):
        assert abs(((light >> shift) & mask) - ((dark >> shift) & mask)) <= 0.1 * mask
    assert lk.blend_rgb565(0xFFFF, lk.READABLE_PANEL_COLOUR, 100) == 0x10A4


def test_outline_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    outlined = _render(style="readable", background=0x7BEF)
    offsets = lk.OUTLINE_OFFSETS
    monkeypatch.setattr(lk, "OUTLINE_OFFSETS", ())
    lk._TEXT_CACHE.clear()
    bare = _render(style="readable", background=0x7BEF)

    text = _pixels_of(bare, lk.READABLE_TEXT_COLOUR)
    assert text and _pixels_of(outlined, lk.READABLE_TEXT_COLOUR) == text
    diff = _changed(outlined, bare.pixels)
    assert diff, "the outline pass drew nothing"
    assert diff == _pixels_of(outlined, lk.READABLE_OUTLINE_COLOUR)
    assert diff == {(x + dx, y + dy) for x, y in text for dx, dy in offsets} - text


def test_glyphs_keep_their_place_and_move_down_by_the_extra_lead() -> None:
    rows = lk.box_layout(len(LINES))[1]
    x, y = next(
        (x, y) for y in range(8) for x in range(8) if _glyph(0)[0].indices[y * 8 + x]
    )
    fb = _render(lines=(b"A", b"A", b"A"), style="readable")
    for i, row in enumerate(rows):
        assert fb.pixel(lk.BOX_X + x, row + 2 * i + y) == lk.READABLE_TEXT_COLOUR


@pytest.mark.parametrize("n", range(1, 13))
def test_readable_layout_numbers(n: int) -> None:
    (x0, y0, x1, y1), rows = lk.readable_layout(n)
    (w, h), original_rows = lk.box_layout(n)
    # the original grey rect, grown by 3, plus the leading between the lines
    assert (x0, y0, x1) == (64 - 8 - 3, 60 - 8 - 3, 64 + w + 8 + 3)
    assert y1 == 60 + h + 8 + 3 + 2 * (n - 1)
    assert y1 - y0 == 16 * (n // 2) + 22 + 2 * (n - 1)
    assert rows[0] == original_rows[0]
    assert list(rows) == [rows[0] + 10 * i for i in range(n)]
    assert rows[-1] + 8 <= y1  # an 8 px glyph row stays on the panel

    fb = _render(lines=(b"",) * n, style="readable", background=0xFFFF)
    panel = lk.blend_rgb565(0xFFFF, lk.READABLE_PANEL_COLOUR, lk.READABLE_PANEL_ALPHA)
    assert _pixels_of(fb, panel) == {
        (x, y) for y in range(y0, y1) for x in range(x0, x1)
    }
    assert _pixels_of(fb, lk.COLOUR_FRAME) == {
        (x, y)
        for y in range(y0 - 4, y1 + 4)
        for x in range(x0 - 4, x1 + 4)
        if not (x0 <= x < x1 and y0 <= y < y1)
    }


@pytest.mark.parametrize("style", ("original", "readable"))  # FL85 looks: own test file
@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("n", range(1, 13))
def test_box_stays_inside_the_view(n: int, width: int, style: str) -> None:
    fb = _render(lines=(b"A" * 24,) * n, width=width, style=style)
    changed = _changed(fb, _pattern(width, VIEWPORT_HEIGHT))
    if style == "readable":
        x0, y0, x1, y1 = lk.readable_frame_rect(n, width, VIEWPORT_HEIGHT)
    else:
        (w, h), _rows = lk.box_layout(n)
        left = lk.BOX_X + (width - 320) // 2
        x0, y0 = left - 12, lk.BOX_Y - 12
        x1, y1 = left + w + 12, lk.BOX_Y + h + 12
    assert 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= VIEWPORT_HEIGHT
    assert changed and all(x0 <= x < x1 and y0 <= y < y1 for x, y in changed)


def test_an_overflowing_box_is_shifted_to_fit() -> None:
    # 12 lines end at y 193 at the original anchor: a 160 px high view overflows
    x0, y0, x1, y1 = lk.readable_frame_rect(12, 320, 160)
    assert (x0, y0, x1, y1) == (49, 12, 271, 160)
    narrow = lk.readable_frame_rect(12, 230, 240)
    assert narrow[0] >= 0 and narrow[2] <= 230
    fb = _render(lines=(b"A",) * 12, height=160, style="readable", background=0xFFFF)
    assert fb.pixel(49, 12) == lk.COLOUR_FRAME
    assert fb.pixel(48, 12) == 0xFFFF and fb.pixel(49, 11) == 0xFFFF
    # larger than the view: clipped, never wrapped or grown
    small = _render(lines=(b"A" * 24,) * 12, width=100, height=60, style="readable")
    assert len(small.pixels) == 100 * 60


def test_cached_pixels_are_reused_and_bounded() -> None:
    first = _render(style="readable")
    (key,) = lk._TEXT_CACHE
    cached = lk._TEXT_CACHE[key]
    assert _render(style="readable").pixels == first.pixels
    assert lk._TEXT_CACHE[key] is cached
    for i in range(20):
        _render(lines=(b"A" * (i + 1),), style="readable")
    assert len(lk._TEXT_CACHE) == lk._TEXT_CACHE_MAX


def test_contrast() -> None:
    assert lk.text_contrast_ratio(0xFFFF, 0x0000) == pytest.approx(21.0)
    assert lk.text_contrast_ratio(0x0000, 0xFFFF) == pytest.approx(21.0)
    assert lk.text_contrast_ratio(0x7BEF, 0x7BEF) == pytest.approx(1.0)
    assert lk.readable_contrast() >= 7.0


@pytest.mark.parametrize(
    ("modern", "explicit", "want"),
    [
        (None, None, "readable"),
        (True, None, "readable"),
        (False, None, "original"),
        (False, "readable", "readable"),
        (True, "original", "original"),
        (None, "original", "original"),
    ],
)
def test_resolver(modern: bool | None, explicit: str | None, want: str) -> None:
    assert lk.resolve_text_box_style(modern, explicit) == want


@pytest.mark.parametrize("command", ["play", "window", "slice", "present"])
def test_cli_textbox_flag(command: str) -> None:
    parser = build_parser()
    assert parser.parse_args([command, "/tmp/game"]).textbox is None
    for style in lk.TEXT_BOX_STYLES:
        assert (
            parser.parse_args([command, "/tmp/game", "--textbox", style]).textbox
            == style
        )
    with pytest.raises(SystemExit):
        parser.parse_args([command, "/tmp/game", "--textbox", "fancy"])


def test_render_tiles_and_report_follow_the_style(tmp_path: Path) -> None:
    state = _state(tmp_path)
    lor = _talking(state)
    lor.lines, lor.box_alive, lor.box_visible = (b"AB", b"CD"), True, True
    default = render_tiles(state.level, state).pixels
    assert render_tiles(state.level, state, text_box="original").pixels == default
    assert render_tiles(state.level, state, text_box="readable").pixels != default

    contrast = f"{lk.readable_contrast():.1f}:1"
    for style, want in (
        ("readable", f"lorock: box readable, panel alpha 90, text contrast {contrast}"),
        ("original", "lorock: box original (authentic look)"),
    ):
        report = lk.lorocks_report(state, style).splitlines()
        assert [line for line in report if line.startswith("lorock: box")] == [want]
    state.entities.lorocks = []
    assert lk.lorocks_report(state, "readable") == ""
