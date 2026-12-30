"""FL63: the end-of-demo dialog shown after the level is completed.

Pure data and pixel code: no SDL import, no game bytes.  The glyph bitmaps below
are original work of this project, released under the repository licence; they
are *not* the game's ``CSET`` font.  The dialog is drawn into the source frame
(320x240 or any size), so the window's integer scale carries it along.

``EndDialogGate`` decides, tick by tick, whether the dialog is idle, held back
(``END_HOLD_TICKS`` after the level completes), shown, or dismissed.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import __version__
from .engine.render import Frame, pack_rgb565, unpack_rgb565
from .pad import last_device

#: 2 s at 60 Hz: the level-end jingle plays before the dialog appears.
END_HOLD_TICKS = 120

TITLE = "End of the demo"
BODY = "Thank you for playing this demo of the fan recreation of Lomax."
PROMPT = "Press any key to close."
#: When a pad was used last.  Any pad press closes the dialog, so it names no button.
PAD_PROMPT = "Press any button to close."
VERSION_LINE = f"Version {__version__}"

#: Lines in order; "" is a blank spacer line.
DIALOG_LINES: tuple[str, ...] = (TITLE, "", BODY, "", PROMPT, VERSION_LINE)

GLYPH_W = 5
GLYPH_H = 7
ADVANCE = GLYPH_W + 1
PITCH = GLYPH_H + 2

# 5x7 glyphs for 0x20..0x7E: seven rows, bit 4 is the leftmost column.
_ROWS: tuple[tuple[int, ...], ...] = (
    (0, 0, 0, 0, 0, 0, 0),  # ' '
    (4, 4, 4, 4, 4, 0, 4),  # '!'
    (10, 10, 10, 0, 0, 0, 0),  # '"'
    (10, 10, 31, 10, 31, 10, 10),  # '#'
    (4, 15, 20, 14, 5, 30, 4),  # '$'
    (24, 25, 2, 4, 8, 19, 3),  # '%'
    (12, 18, 20, 8, 21, 18, 13),  # '&'
    (12, 4, 8, 0, 0, 0, 0),  # "'"
    (2, 4, 8, 8, 8, 4, 2),  # '('
    (8, 4, 2, 2, 2, 4, 8),  # ')'
    (0, 4, 21, 14, 21, 4, 0),  # '*'
    (0, 4, 4, 31, 4, 4, 0),  # '+'
    (0, 0, 0, 0, 12, 4, 8),  # ','
    (0, 0, 0, 31, 0, 0, 0),  # '-'
    (0, 0, 0, 0, 0, 12, 12),  # '.'
    (0, 1, 2, 4, 8, 16, 0),  # '/'
    (14, 17, 19, 21, 25, 17, 14),  # '0'
    (4, 12, 4, 4, 4, 4, 14),  # '1'
    (14, 17, 1, 2, 4, 8, 31),  # '2'
    (31, 2, 4, 2, 1, 17, 14),  # '3'
    (2, 6, 10, 18, 31, 2, 2),  # '4'
    (31, 16, 30, 1, 1, 17, 14),  # '5'
    (6, 8, 16, 30, 17, 17, 14),  # '6'
    (31, 1, 2, 4, 8, 8, 8),  # '7'
    (14, 17, 17, 14, 17, 17, 14),  # '8'
    (14, 17, 17, 15, 1, 2, 12),  # '9'
    (0, 12, 12, 0, 12, 12, 0),  # ':'
    (0, 12, 12, 0, 12, 4, 8),  # ';'
    (2, 4, 8, 16, 8, 4, 2),  # '<'
    (0, 0, 31, 0, 31, 0, 0),  # '='
    (8, 4, 2, 1, 2, 4, 8),  # '>'
    (14, 17, 1, 2, 4, 0, 4),  # '?'
    (14, 17, 1, 13, 21, 21, 14),  # '@'
    (14, 17, 17, 31, 17, 17, 17),  # 'A'
    (30, 17, 17, 30, 17, 17, 30),  # 'B'
    (14, 17, 16, 16, 16, 17, 14),  # 'C'
    (28, 18, 17, 17, 17, 18, 28),  # 'D'
    (31, 16, 16, 30, 16, 16, 31),  # 'E'
    (31, 16, 16, 30, 16, 16, 16),  # 'F'
    (14, 17, 16, 23, 17, 17, 15),  # 'G'
    (17, 17, 17, 31, 17, 17, 17),  # 'H'
    (14, 4, 4, 4, 4, 4, 14),  # 'I'
    (7, 2, 2, 2, 2, 18, 12),  # 'J'
    (17, 18, 20, 24, 20, 18, 17),  # 'K'
    (16, 16, 16, 16, 16, 16, 31),  # 'L'
    (17, 27, 21, 21, 17, 17, 17),  # 'M'
    (17, 17, 25, 21, 19, 17, 17),  # 'N'
    (14, 17, 17, 17, 17, 17, 14),  # 'O'
    (30, 17, 17, 30, 16, 16, 16),  # 'P'
    (14, 17, 17, 17, 21, 18, 13),  # 'Q'
    (30, 17, 17, 30, 20, 18, 17),  # 'R'
    (15, 16, 16, 14, 1, 1, 30),  # 'S'
    (31, 4, 4, 4, 4, 4, 4),  # 'T'
    (17, 17, 17, 17, 17, 17, 14),  # 'U'
    (17, 17, 17, 17, 17, 10, 4),  # 'V'
    (17, 17, 17, 21, 21, 21, 10),  # 'W'
    (17, 17, 10, 4, 10, 17, 17),  # 'X'
    (17, 17, 10, 4, 4, 4, 4),  # 'Y'
    (31, 1, 2, 4, 8, 16, 31),  # 'Z'
    (14, 8, 8, 8, 8, 8, 14),  # '['
    (0, 16, 8, 4, 2, 1, 0),  # '\\'
    (14, 2, 2, 2, 2, 2, 14),  # ']'
    (4, 10, 17, 0, 0, 0, 0),  # '^'
    (0, 0, 0, 0, 0, 0, 31),  # '_'
    (8, 4, 2, 0, 0, 0, 0),  # '`'
    (0, 0, 14, 1, 15, 17, 15),  # 'a'
    (16, 16, 22, 25, 17, 17, 30),  # 'b'
    (0, 0, 14, 16, 16, 17, 14),  # 'c'
    (1, 1, 13, 19, 17, 17, 15),  # 'd'
    (0, 0, 14, 17, 31, 16, 14),  # 'e'
    (6, 9, 8, 28, 8, 8, 8),  # 'f'
    (0, 15, 17, 17, 15, 1, 14),  # 'g'
    (16, 16, 22, 25, 17, 17, 17),  # 'h'
    (4, 0, 12, 4, 4, 4, 14),  # 'i'
    (2, 0, 6, 2, 2, 18, 12),  # 'j'
    (16, 16, 18, 20, 24, 20, 18),  # 'k'
    (12, 4, 4, 4, 4, 4, 14),  # 'l'
    (0, 0, 26, 21, 21, 17, 17),  # 'm'
    (0, 0, 22, 25, 17, 17, 17),  # 'n'
    (0, 0, 14, 17, 17, 17, 14),  # 'o'
    (0, 0, 30, 17, 30, 16, 16),  # 'p'
    (0, 0, 13, 19, 15, 1, 1),  # 'q'
    (0, 0, 22, 25, 16, 16, 16),  # 'r'
    (0, 0, 15, 16, 14, 1, 30),  # 's'
    (8, 8, 28, 8, 8, 9, 6),  # 't'
    (0, 0, 17, 17, 17, 19, 13),  # 'u'
    (0, 0, 17, 17, 17, 10, 4),  # 'v'
    (0, 0, 17, 17, 21, 21, 10),  # 'w'
    (0, 0, 17, 10, 4, 10, 17),  # 'x'
    (0, 0, 17, 17, 15, 1, 14),  # 'y'
    (0, 0, 31, 2, 4, 8, 31),  # 'z'
    (2, 4, 4, 8, 4, 4, 2),  # '{'
    (4, 4, 4, 4, 4, 4, 4),  # '|'
    (8, 4, 4, 2, 4, 4, 8),  # '}'
    (0, 0, 8, 21, 2, 0, 0),  # '~'
)

FONT: dict[str, tuple[int, ...]] = {chr(0x20 + i): rows for i, rows in enumerate(_ROWS)}

PANEL_RGB = (16, 24, 40)
PANEL_BLEND = 0.9
FRAME_RGB = (220, 228, 240)
TEXT_RGB = (240, 244, 255)
OUTLINE_RGB = (8, 10, 18)
FRAME_PX = 4
PAD_PX = 6
MARGIN_PX = 4


def wrap_text(text: str, max_cols: int) -> list[str]:
    """Greedy word wrap to ``max_cols`` characters; over-long words are split."""
    max_cols = max(1, max_cols)
    lines: list[str] = []
    current = ""
    for word in text.split():
        while len(word) > max_cols:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:max_cols])
            word = word[max_cols:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= max_cols:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current or not lines:
        lines.append(current)
    return lines


@dataclass(frozen=True)
class PanelLayout:
    x: int
    y: int
    w: int
    h: int
    scale: int
    frame: int
    #: (text, x, y) in view pixels, one entry per wrapped line.
    lines: tuple[tuple[str, int, int], ...]


def _wrapped(lines, cols: int) -> list[str]:
    out: list[str] = []
    for line in lines:
        out.extend(wrap_text(line, cols))
    return out


def layout_panel(view_w: int, view_h: int, lines=DIALOG_LINES) -> PanelLayout:
    """Centre a framed panel for ``lines`` in the view, clamped inside it."""
    scale = max(1, view_w // 320, 1)
    while True:
        chrome = 2 * (FRAME_PX + PAD_PX) * scale
        avail = view_w - 2 * MARGIN_PX * scale - chrome
        cols = max(1, avail // (ADVANCE * scale))
        wrapped = _wrapped(lines, cols)
        text_h = len(wrapped) * PITCH * scale
        if scale == 1 or text_h + chrome <= view_h - 2 * MARGIN_PX * scale:
            break
        scale -= 1
    widest = max((len(t) for t in wrapped), default=0)
    pw = min(view_w, widest * ADVANCE * scale + chrome)
    ph = min(view_h, text_h + chrome)
    px = (view_w - pw) // 2
    py = (view_h - ph) // 2
    inner_top = py + (FRAME_PX + PAD_PX) * scale
    placed = []
    for i, text in enumerate(wrapped):
        tw = len(text) * ADVANCE * scale
        placed.append((text, px + (pw - tw) // 2, inner_top + i * PITCH * scale))
    return PanelLayout(px, py, pw, ph, scale, FRAME_PX * scale, tuple(placed))


def _blend(dst: int, rgb: tuple[int, int, int], a: float) -> int:
    dr, dg, db = unpack_rgb565(dst)
    return pack_rgb565(
        round(rgb[0] * a + dr * (1 - a)),
        round(rgb[1] * a + dg * (1 - a)),
        round(rgb[2] * a + db * (1 - a)),
    )


def _fill(frame: Frame, x0: int, y0: int, w: int, h: int, value: int) -> None:
    for y in range(max(0, y0), min(frame.height, y0 + h)):
        row = y * frame.width
        for x in range(max(0, x0), min(frame.width, x0 + w)):
            frame.pixels[row + x] = value


def _draw_text(
    frame: Frame, text: str, x: int, y: int, scale: int, outline: int, ink: int
) -> None:
    on: list[tuple[int, int]] = []
    for i, ch in enumerate(text):
        rows = FONT.get(ch, FONT["?"])
        for r, bits in enumerate(rows):
            for c in range(GLYPH_W):
                if bits >> (GLYPH_W - 1 - c) & 1:
                    on.append((x + (i * ADVANCE + c) * scale, y + r * scale))
    for ox, oy in on:  # outline first so neighbours never overpaint ink
        _fill(frame, ox - 1, oy - 1, scale + 2, scale + 2, outline)
    for ox, oy in on:
        _fill(frame, ox, oy, scale, scale, ink)


def draw_rec_mark(frame: Frame) -> None:
    """A red dot and ``REC`` in the bottom-right corner, drawn into ``frame`` (E2E-1)."""
    k = getattr(frame, "scale", 1)
    red, black = pack_rgb565(230, 30, 30), pack_rgb565(0, 0, 0)
    x = frame.width - (7 + 3 * ADVANCE + 4) * k
    y = frame.height - 11 * k
    for row, (left, size) in enumerate(((1, 3), (0, 5), (0, 5), (0, 5), (1, 3))):
        _fill(frame, x + left * k, y + (row + 1) * k, size * k, k, red)
    _draw_text(frame, "REC", x + 7 * k, y, k, black, red)


def draw_end_dialog(frame: Frame, lines=None) -> Frame:
    """Return a copy of ``frame`` with the end-of-demo panel drawn over it.

    ``lines=None`` is :data:`DIALOG_LINES`, with :data:`PAD_PROMPT` when a pad was used last.
    """
    if lines is None:
        lines = DIALOG_LINES
        if last_device.pad:
            lines = tuple(PAD_PROMPT if line == PROMPT else line for line in lines)
    out = Frame(frame.width, frame.height)
    out.pixels = list(frame.pixels)
    out.scale = getattr(frame, "scale", 1)
    lay = layout_panel(frame.width, frame.height, lines)
    for y in range(lay.y, lay.y + lay.h):
        row = y * out.width
        for x in range(lay.x, lay.x + lay.w):
            out.pixels[row + x] = _blend(out.pixels[row + x], PANEL_RGB, PANEL_BLEND)
    f = lay.frame
    edge = pack_rgb565(*FRAME_RGB)
    _fill(out, lay.x, lay.y, lay.w, f, edge)
    _fill(out, lay.x, lay.y + lay.h - f, lay.w, f, edge)
    _fill(out, lay.x, lay.y, f, lay.h, edge)
    _fill(out, lay.x + lay.w - f, lay.y, f, lay.h, edge)
    outline, ink = pack_rgb565(*OUTLINE_RGB), pack_rgb565(*TEXT_RGB)
    for text, tx, ty in lay.lines:
        _draw_text(out, text, tx, ty, lay.scale, outline, ink)
    return out


class EndDialogGate:
    """Tick-driven state: ``idle`` -> ``hold`` -> ``show`` -> ``dismiss``.

    The first ``END_HOLD_TICKS`` ticks after ``complete`` turns true return
    ``hold`` and ignore key presses (a window close still dismisses).  The tick
    right after the hold is always ``show`` so the dialog is drawn at least
    once; from then on any key press or a close dismisses.
    """

    def __init__(self) -> None:
        self.start_tick: int | None = None
        self._age = 0
        self._dismissed = False

    def step(self, complete: bool, pressed, quit_: bool, tick: int = 0) -> str:
        if self._dismissed:
            return "dismiss"
        if not complete and self.start_tick is None:
            return "idle"
        if self.start_tick is None:
            self.start_tick = tick
        age = self._age
        self._age += 1
        if quit_ or (age > END_HOLD_TICKS and pressed):
            self._dismissed = True
            return "dismiss"
        return "hold" if age < END_HOLD_TICKS else "show"
