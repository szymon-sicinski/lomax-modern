"""FL85: four more looks for the Lorock text box, behind ``--textbox`` [M].

``[M]`` here means "maintainer-requested deviation from the original", as in FL58.

Why these exist.  ``readable`` (FL58) paints every pixel of every glyph in one colour, which
also turns the glyph's own black outline into text colour and adds a halo.  The real glyphs
carry their shape in five body greys, a light edge and a black outline; the flat repaint
loses that, and letters such as R/A, W/U and N/H, whose silhouettes differ in only a handful
of pixels, run together.  These variants therefore never repaint the glyph's pixels into one
colour: they keep the glyph's own tone ramp (stretched to a bright range) or enlarge it.

* ``shadow``: the game's glyph pixels as they are, tones brightened, a 1 px dark drop shadow,
  +1 px letter spacing, line pitch 11, +4 px padding.
* ``spaced``: the same pixels, no shadow, +2 px letter spacing, line pitch 12, wide side
  padding; the message is re-wrapped at the new width and the spacing shrinks step by step
  until it fits the view (never clipped).
* ``plain``: the project's own 5x7 font (``end_dialog``) for the game's text, 2x when it fits,
  else 1x with an 8 px pitch; re-wrapped without hyphenation.
* ``large``: the game's glyphs at 2x with a 1 px shadow; when the message does not fit that
  way it falls back to ``shadow``.

Every plan is a pure function of ``(style, lines, view size, font stamps, palette)`` and is
cached by :func:`draw_box`'s caller, so a frame only copies a list of ``(x, y, colour)``.
No game text or glyph is stored here.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..end_dialog import FONT as FONT_5X7
from ..renderer import TRANSPARENT_INDEX
from . import lorock as lk

VARIANT_STYLES = ("shadow", "spaced", "plain", "large")

PANEL_COLOUR = 0x18E6  # [M] dark navy, about RGB (24, 28, 48)
PANEL_ALPHA = 100  # [M] opaque: the background never shows through
SHADOW_COLOUR = 0x0841  # [M] near black; also the glyph's own outline pixels
OUTLINE_COLOUR = SHADOW_COLOUR
TEXT_FLOOR = 176  # [M] the dimmest text tone (of 255): >= 7:1 on the panel
DARK_MAX = 48  # a palette entry with every channel <= this is the glyph's outline
MARGIN = 2  # px kept free around the frame when fitting the view
#: The HUD is drawn after the box and covers the top of the view down to about here; the
#: original's frame starts at 48 and ``shadow``'s at 44, so the variants never go above 44.
TOP_CLEAR = 44


def _pack(r: int, g: int, b: int) -> int:
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


PLAIN_TEXT_COLOUR = _pack(240, 244, 255)  # [M] near white

#: ``style -> (tracking, pitch, pad_x, pad_y)`` of the glyph looks at 1x.
_GLYPH_SPEC = {
    "shadow": (1, 11, lk.GRID_PAD + 4, lk.GRID_PAD + 4),
    "spaced": (2, 12, lk.GRID_PAD + 8, lk.GRID_PAD + 3),
}
#: ``spaced`` gives up spacing in these steps ``(tracking, pitch)`` until it fits.
_SPACED_STEPS = ((2, 12), (1, 11), (0, 10), (0, 9), (0, 8))
_SPACED_TEXT_WIDTH = 16 * lk.BOX_COLS  # [M] the original interior; the new width in columns
_LARGE_PAD = 6
#: 2x of the original's 7 ink rows + 1 gap is 14 + 2; one gap row keeps the real message on
#: the 240 px view (15 px pitch).
_LARGE_PITCH = 15
_PLAIN_PAD = lk.GRID_PAD
_LARGE_MIN_LINES = 3
_FALLBACK_CHAR = "?"


@dataclass(frozen=True)
class BoxPlan:
    """Everything a frame needs: panel size, anchor and the pixels to stamp."""

    style: str  # the look actually drawn (``large`` may fall back to ``shadow``)
    lines: tuple  # the message as laid out (bytes per line)
    scale: int
    tracking: int
    advance: int  # px from one glyph origin to the next
    pitch: int  # px from one line to the next
    pad_x: int
    pad_y: int
    text_width: int  # px the text may use before wrapping
    width: int  # panel size, px
    height: int
    frame: tuple  # (x0, y0, x1, y1): panel + dark frame on this view, shifted to fit
    runs: tuple  # ((y, x, (colour, ...)), ...): horizontal runs, panel's top-left origin


# --- the game's glyphs as tone stamps ------------------------------------------------------


class _Stamps:
    """Glyph pixels of a font as ``(x, y, colour)``, tones remapped through a palette."""

    def __init__(self, font, palette) -> None:
        raw: dict[int, list[tuple[int, int, int]]] = {}
        for k, layers in enumerate(font.poses):
            pix = []
            for layer in layers:
                for i, index in enumerate(layer.indices[: layer.width * layer.height]):
                    if index != TRANSPARENT_INDEX:
                        y, x = divmod(i, layer.width)
                        pix.append((layer.dx + x, layer.dy + y, index))
            raw[k] = pix
        every = [p for pix in raw.values() for p in pix]
        left = min((x for x, _y, _i in every), default=0)
        top = min((y for _x, y, _i in every), default=0)
        self.glyph_w = max((x for x, _y, _i in every), default=0) - left + 1
        self.ink_h = max((y for _x, y, _i in every), default=0) - top + 1
        colours = self._tones(palette, {i for _x, _y, i in every})
        self.glyphs = {
            k: tuple((x - left, y - top, colours[i]) for x, y, i in pix)
            for k, pix in raw.items()
        }

    @staticmethod
    def _tones(palette, indices: set[int]) -> dict[int, int]:
        """Index -> RGB565: dark entries stay the dark outline, the rest are stretched over
        ``TEXT_FLOOR..255`` keeping their order (the tone ramp is the glyph's shape cue)."""
        rgb = {}
        for i in indices:
            word = palette.words[i]
            r, g, b = word >> 11, (word >> 5) & 63, word & 31
            rgb[i] = (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)
        body = {i: sum(c) / 3 for i, c in rgb.items() if max(c) > DARK_MAX}
        lo, hi = min(body.values(), default=0), max(body.values(), default=0)
        out = {}
        for i in indices:
            if i not in body:
                out[i] = OUTLINE_COLOUR
                continue
            t = (body[i] - lo) / (hi - lo) if hi > lo else 1.0
            tone = round(TEXT_FLOOR + t * (255 - TEXT_FLOOR))
            out[i] = _pack(tone, tone, tone)
        return out


_STAMP_CACHE: dict = {}


def _stamps(font, palette) -> _Stamps:
    key = (id(font), id(palette))
    hit = _STAMP_CACHE.get(key)
    if hit is not None and hit[0] is font and hit[1] is palette:
        return hit[2]
    if len(_STAMP_CACHE) >= 4:
        del _STAMP_CACHE[next(iter(_STAMP_CACHE))]
    stamps = _STAMP_CACHE[key] = (font, palette, _Stamps(font, palette))
    return stamps[2]


# --- wrapping ---------------------------------------------------------------------------------


def rewrap(lines, cols: int) -> tuple:
    """The message as paragraphs (blank line = break), wrapped greedily at ``cols`` characters.

    The engine breaks and hyphenates its own lines (``DU-`` / ``RING``): a line ending in a
    hyphen after a letter, followed by a line starting with a letter, is joined back into one
    word.  Words longer than ``cols`` are split.
    """
    cols = max(1, cols)
    paragraphs: list[list[bytes]] = [[]]
    for raw in lines:
        line = raw.strip()
        if not line:
            paragraphs.append([])
            continue
        words = paragraphs[-1]
        prev = words[-1] if words else b""
        if (
            len(prev) > 1
            and prev.endswith(b"-")
            and prev[-2:-1].isalpha()
            and line[:1].isalpha()
        ):
            first, *rest = line.split()
            words[-1] = prev[:-1] + first
            words.extend(rest)
        else:
            words.extend(line.split())
    out: list[bytes] = []
    for words in paragraphs:
        current = b""
        for word in words:
            while len(word) > cols:
                if current:
                    out.append(current)
                    current = b""
                out.append(word[:cols])
                word = word[cols:]
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= cols:
                current += b" " + word
            else:
                out.append(current)
                current = word
        out.append(current)
    while len(out) > 1 and not out[-1]:
        out.pop()
    return tuple(out)


# --- planning ---------------------------------------------------------------------------------


def _runs(pix: dict) -> tuple:
    """``{(x, y): colour}`` as ``(y, x, (colour, ...))`` runs, so a frame copies slices."""
    rows: dict[int, list] = {}
    for (x, y), colour in pix.items():
        rows.setdefault(y, []).append((x, colour))
    out: list = []
    for y in sorted(rows):
        cur = None
        for x, colour in sorted(rows[y]):
            if cur is not None and x == cur[1] + len(cur[2]):
                cur[2].append(colour)
            else:
                cur = [y, x, [colour]]
                out.append(cur)
    return tuple((y, x, tuple(colours)) for y, x, colours in out)


def _fit_frame(panel_w: int, panel_h: int, pad_x: int, pad_y: int, width: int, height: int):
    """``(x0, y0, x1, y1)`` of panel + frame: text origin at the original's, view-centred,
    then shifted to lie inside the view (the low edge wins when it is too big)."""
    shift = (width - lk.DESIGN_W) // 2
    x0 = lk.BOX_X + shift - pad_x - lk.FRAME_PX
    y0 = lk.BOX_Y - pad_y - lk.FRAME_PX
    x1, y1 = x0 + panel_w + 2 * lk.FRAME_PX, y0 + panel_h + 2 * lk.FRAME_PX
    top = _top_clear(height)
    lo = max(0, min(top, height - (y1 - y0)))  # the HUD band stays free while there is room
    dx = lk._clamp_shift(x0, x1, width)
    dy = max(min(0, height - y1), lo - y0)
    # too big for its anchor but not for the view: centre it rather than hug an edge
    if dx and x1 - x0 <= width:
        dx = (width - (x1 - x0)) // 2 - x0
    if dy and y1 - y0 <= height - lo:
        dy = lo + (height - lo - (y1 - y0)) // 2 - y0
    return x0 + dx, y0 + dy, x1 + dx, y1 + dy


def _top_clear(height: int) -> int:
    """Rows at the top the HUD draws over (it comes after the box); real views only."""
    return TOP_CLEAR if height >= 200 else 0


def _usable_width(width: int, pad_x: int, *, widen: bool = False) -> int:
    """Text width available: the design width, or the whole view when ``widen`` (``large``
    needs the room: a wider view gives it fewer, longer lines)."""
    return (width if widen else min(width, lk.DESIGN_W)) - 2 * (lk.FRAME_PX + pad_x + MARGIN)


def _glyph_plan(style, lines, width, height, stamps, *, scale, tracking, pitch, pad_x, pad_y,
                shadow, text_width):
    advance = (lk.GLYPH_ADVANCE + tracking) * scale
    gw = stamps.glyph_w * scale
    longest = max((len(line) for line in lines), default=0)
    extra = 1 if shadow else 0
    block_w = max(longest - 1, 0) * advance + gw + extra
    block_h = (len(lines) - 1) * pitch + stamps.ink_h * scale + extra if lines else extra
    panel_w, panel_h = block_w + 2 * pad_x, block_h + 2 * pad_y
    pix: dict[tuple[int, int], int] = {}
    for j, line in enumerate(lines):
        for i, ch in enumerate(line):
            glyph = stamps.glyphs.get(lk.glyph_index(ch))
            if glyph is None:
                continue
            ox, oy = pad_x + i * advance, pad_y + j * pitch
            for x, y, colour in glyph:
                for sy in range(scale):
                    for sx in range(scale):
                        pix[(ox + x * scale + sx, oy + y * scale + sy)] = colour
    if shadow:
        under = {(x + 1, y + 1): SHADOW_COLOUR for x, y in pix if (x + 1, y + 1) not in pix}
        pix = {**under, **pix}
    return BoxPlan(
        style, tuple(lines), scale, tracking, advance, pitch, pad_x, pad_y, text_width,
        panel_w, panel_h, _fit_frame(panel_w, panel_h, pad_x, pad_y, width, height),
        _runs(pix),
    )


def _plain_plan(lines, width, height, scale):
    advance, pitch = (6 * scale, 18 if scale == 2 else 8)
    pad = _PLAIN_PAD
    text_width = _usable_width(width, pad)
    cols = max((text_width - 5 * scale) // advance + 1, 1)
    wrapped = rewrap(lines, cols)
    longest = max((len(line) for line in wrapped), default=0)
    panel_w = max(longest - 1, 0) * advance + 5 * scale + 2 * pad
    panel_h = (len(wrapped) - 1) * pitch + 7 * scale + 2 * pad
    pix: dict[tuple[int, int], int] = {}
    for j, line in enumerate(wrapped):
        for i, byte in enumerate(line):
            ch = chr(byte)
            rows = FONT_5X7.get(ch if ch in FONT_5X7 and ch >= " " else _FALLBACK_CHAR)
            for r, bits in enumerate(rows):
                for c in range(5):
                    if bits >> (4 - c) & 1:
                        for sy in range(scale):
                            for sx in range(scale):
                                x = pad + i * advance + c * scale + sx
                                y = pad + j * pitch + r * scale + sy
                                pix[(x, y)] = PLAIN_TEXT_COLOUR
    return BoxPlan(
        "plain", wrapped, scale, 0, advance, pitch, pad, pad, text_width, panel_w, panel_h,
        _fit_frame(panel_w, panel_h, pad, pad, width, height), _runs(pix),
    )


def _fits(plan: BoxPlan, height: int) -> bool:
    return plan.height + 2 * lk.FRAME_PX + 2 * MARGIN <= height - _top_clear(height)


def plan_box(style: str, lines, width: int, height: int, font, palette) -> BoxPlan:
    """The layout and pixels of ``style`` for ``lines`` on a ``width`` x ``height`` view."""
    if style not in VARIANT_STYLES:
        raise ValueError(f"not a variant text box style: {style!r}")
    lines = tuple(lines)
    if style == "plain":
        plan = _plain_plan(lines, width, height, 2)
        return plan if _fits(plan, height) else _plain_plan(lines, width, height, 1)
    stamps = _stamps(font, palette)
    if style == "large":
        plan = _large_plan(lines, width, height, stamps)
        if plan is not None:
            return plan
        style = "shadow"
    if style == "shadow":
        tracking, pitch, pad_x, pad_y = _GLYPH_SPEC["shadow"]
        return _glyph_plan("shadow", lines, width, height, stamps, scale=1, tracking=tracking,
                           pitch=pitch, pad_x=pad_x, pad_y=pad_y, shadow=True,
                           text_width=0)
    _t, _p, pad_x, pad_y = _GLYPH_SPEC["spaced"]
    plan = None
    for tracking, pitch in _SPACED_STEPS:
        cols = (_SPACED_TEXT_WIDTH - stamps.glyph_w) // (lk.GLYPH_ADVANCE + tracking) + 1
        plan = _glyph_plan("spaced", rewrap(lines, cols), width, height, stamps, scale=1,
                           tracking=tracking, pitch=pitch, pad_x=pad_x, pad_y=pad_y,
                           shadow=False, text_width=_SPACED_TEXT_WIDTH)
        if _fits(plan, height):
            break
    return plan


def _large_plan(lines, width, height, stamps):
    """The 2x look, or ``None`` when it cannot hold 3 lines or the whole message."""
    pad = _LARGE_PAD
    text_width = _usable_width(width, pad, widen=True)
    advance = lk.GLYPH_ADVANCE * 2
    cols = max((text_width - stamps.glyph_w * 2) // advance + 1, 1)
    wrapped = rewrap(lines, cols)
    pitch = _LARGE_PITCH
    room = height - _top_clear(height) - 2 * (lk.FRAME_PX + MARGIN + pad) - stamps.ink_h * 2 - 1
    if room < 0 or room // pitch + 1 < _LARGE_MIN_LINES:
        return None
    plan = _glyph_plan("large", wrapped, width, height, stamps, scale=2, tracking=0, pitch=pitch,
                       pad_x=pad, pad_y=pad, shadow=True, text_width=text_width)
    return plan if _fits(plan, height) else None


def frame_rect(style: str, lines, width: int, height: int, font, palette) -> tuple:
    """The outer rect (panel + dark frame) of ``style`` on a ``width`` x ``height`` view."""
    return plan_box(style, lines, width, height, font, palette).frame


def variant_contrast(style: str) -> float:
    """Worst-case WCAG contrast of the text against the (opaque) panel."""
    low = PLAIN_TEXT_COLOUR if style == "plain" else _pack(TEXT_FLOOR, TEXT_FLOOR, TEXT_FLOOR)
    return lk.text_contrast_ratio(low, PANEL_COLOUR)


def draw_box(fb, font, lines: tuple, palette, style: str) -> None:
    """Draw one variant box on ``fb``; the plan is cached with the other boxes' pixels."""
    width, height = fb.width, fb.height
    key = (id(font), id(palette), lines, style, width, height)
    cached = lk._TEXT_CACHE.get(key)
    if cached is None or cached[0] is not font or cached[2] is not palette:
        if len(lk._TEXT_CACHE) >= lk._TEXT_CACHE_MAX:
            del lk._TEXT_CACHE[next(iter(lk._TEXT_CACHE))]
        plan = plan_box(style, lines, width, height, font, palette)
        cached = lk._TEXT_CACHE[key] = (font, plan, palette)
    plan = cached[1]
    fx0, fy0, _fx1, _fy1 = plan.frame
    lk._paint_panel(fb, plan.frame, PANEL_COLOUR, PANEL_ALPHA)
    ox, oy = fx0 + lk.FRAME_PX, fy0 + lk.FRAME_PX
    pixels = fb.pixels
    for ry, rx, colours in plan.runs:
        y, x = oy + ry, ox + rx
        if not 0 <= y < height:
            continue
        if x >= 0 and x + len(colours) <= width:
            pixels[y * width + x : y * width + x + len(colours)] = colours
        else:  # partly outside a view smaller than the box: clip
            for i, colour in enumerate(colours):
                if 0 <= x + i < width:
                    pixels[y * width + x + i] = colour
