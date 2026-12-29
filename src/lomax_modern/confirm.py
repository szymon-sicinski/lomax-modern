"""MAP-10: the Esc confirmation of the map flow (roadmap 57, Q4).

The port's own dialog: the original has no map flow to leave, so ``--authentic`` shows it too.
:func:`answer` is the whole state machine (the dialog stays open until it returns an answer),
:func:`draw_confirm` paints a plain box over a frame and :func:`ask` is the loop around the
two.  No SDL import.  The words are this project's; the glyphs are the ``CSET`` font the map
screen already loads from the user's install.

While :func:`ask` runs, the caller's level or map is not ticked: that is the pause.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .end_dialog import FRAME_RGB, PANEL_RGB
from .engine.lorock import GLYPH_ADVANCE, glyph_index
from .engine.render import SPRITE_PALETTE_SLOT, Frame, pack_rgb565
from .pad import (
    PAD_A,
    PAD_ARRIVAL_TICKS,
    PAD_B,
    PAD_BACK,
    PAD_START,
    STICK_ENGAGE,
    last_device,
)

__all__ = [
    "CANCEL",
    "CLOSE",
    "CONFIRM",
    "QUIT_GAME",
    "RETURN_TO_MAP",
    "answer",
    "ask",
    "draw_confirm",
]

RETURN_TO_MAP = "RETURN TO THE MAP?"
QUIT_GAME = "QUIT THE GAME?"
#: The key lines under the question.  ``CSET`` has capitals and no ``=`` or ``:``.
KEY_LINES = ("ENTER/Y - YES", "ESC/N - NO")

CONFIRM = "confirm"
CANCEL = "cancel"
#: The window's close button: leave at once.
CLOSE = "close"

#: SDL2's public keysyms: Return, the keypad's Enter, ``y``; ``n``.  And the pad's ids.
CONFIRM_KEYS = frozenset({0x0D, 0x40000058, ord("y"), PAD_A})
CANCEL_KEYS = frozenset({ord("n"), PAD_B, PAD_BACK, PAD_START})

LINE_PITCH = 12
PAD = 10
#: ``CSET`` poses are drawn 4 px above the text top, as the map's label is.
GLYPH_DY = -4


def answer(pressed: Iterable[int], *, esc: bool = False, close: bool = False) -> str | None:
    """One tick of the open dialog: ``CLOSE``, ``CANCEL``, ``CONFIRM`` or ``None`` (stay open).

    ``pressed`` holds this tick's press edges; ``esc`` is a fresh Esc press, never a repeat.
    Enter, Y and the pad's A confirm; Esc, N, the pad's B, Back and Start cancel (Start
    opens the question, so pressing it twice loses nothing); every other key is ignored.
    Cancel wins over confirm in the same tick.
    """
    if close:
        return CLOSE
    keys = frozenset(pressed)
    if esc or keys & CANCEL_KEYS:
        return CANCEL
    if keys & CONFIRM_KEYS:
        return CONFIRM
    return None


def key_lines(pad: str | None = None) -> tuple[str, str]:
    """:data:`KEY_LINES`, or the pad's words for a pad of layout ``pad``.

    ``ps`` pads say CROSS and CIRCLE; every other one, an unknown one too, A and B.
    """
    if pad is None:
        return KEY_LINES
    yes, no = ("CROSS", "CIRCLE") if pad == "ps" else ("A", "B")
    return (f"{yes} - YES", f"START/{no} - NO")


def _pad_layout(device, previous: str) -> str:
    """The layout of the pad that moved in ``device``'s last poll, else of the only kind."""
    pads = getattr(device, "pads", list)()
    for kind, instance, _code, value in reversed(getattr(device, "pad_events", ())):
        if (value if kind == "button" else abs(value) >= STICK_ENGAGE):
            for info in pads:
                if info.instance == instance:
                    return info.layout
    kinds = {info.layout for info in pads}
    return kinds.pop() if len(kinds) == 1 else previous


def draw_confirm(
    frame,
    question: str,
    font,
    palettes,
    keys=KEY_LINES,
    *,
    current: int | None = None,
    current_palettes=None,
) -> Frame:
    """A copy of ``frame`` with the boxed ``question`` in the middle.

    ``frame`` is a :class:`~lomax_modern.engine.render.Frame` or a framebuffer, at sprite
    scale k; ``font`` and ``palettes`` are :class:`~lomax_modern.engine.mapscreen.MapArt`'s.
    ``current`` is the index in ``keys`` of a line drawn in ``current_palettes`` instead.
    """
    k = getattr(frame, "scale", 1)
    pw = getattr(frame, "pw", frame.width)  # a scaled framebuffer's width is logical
    ph = len(frame.pixels) // pw
    out = Frame(1, 1)
    out.width, out.height, out.scale = pw, ph, k
    out.pixels = list(frame.pixels)

    def fill(x: int, y: int, w: int, h: int, value: int) -> None:  # logical coordinates
        x0, x1 = max(0, x * k), min(pw, (x + w) * k)
        for row in range(max(0, y * k), min(ph, (y + h) * k)):
            out.pixels[row * pw + x0 : row * pw + x1] = [value] * (x1 - x0)

    lines = (question, "", *keys)
    view_w, view_h = pw // k, ph // k
    box_w = max(map(len, lines)) * GLYPH_ADVANCE + 2 * PAD
    box_h = len(lines) * LINE_PITCH + 2 * PAD
    left, top = (view_w - box_w) // 2, (view_h - box_h) // 2
    fill(left, top, box_w, box_h, pack_rgb565(*FRAME_RGB))
    fill(left + 2, top + 2, box_w - 4, box_h - 4, pack_rgb565(*PANEL_RGB))
    for i, line in enumerate(lines):
        x = (view_w - len(line) * GLYPH_ADVANCE) // 2
        y = top + PAD + i * LINE_PITCH + GLYPH_DY
        inks = current_palettes if current is not None and i == 2 + current else palettes
        for j, ch in enumerate(line):
            index = glyph_index(ord(ch))
            if index is None:  # a space only advances
                continue
            for layer in font[index]:
                words = inks[layer.palette_slot or SPRITE_PALETTE_SLOT].words
                gx, gy = x + j * GLYPH_ADVANCE + layer.dx, y + layer.dy
                for p, value in enumerate(layer.indices):
                    if value:
                        fill(gx + p % layer.width, gy + p // layer.width, 1, 1, words[value])
    return out


def ask(
    window,
    frame,
    question: str,
    art,
    pacer,
    *,
    on_poll: Callable[[frozenset[int]], None] | None = None,
) -> str:
    """Show ``question`` over ``frame`` until it is answered; return the :func:`answer`.

    ``window`` has ``present``, ``poll_input``, ``esc_pressed`` and ``close_requested``.
    ``on_poll`` gets each poll's pressed keys (the music's ``P`` and focus keep working).

    The key lines follow the last-used device.  Nothing held on a pad survives the dialog's
    opening or closing (roadmap 60 §4), so the B that says no does not reach the level as
    its weapon button.  A Start that a pad brings when it arrives while the question is
    open is the opening press still held, and answers nothing
    (:data:`~lomax_modern.pad.PAD_ARRIVAL_TICKS`).
    """
    # ``play`` hands over a frame-counting wrapper with the real window in ``_window``.  A real
    # window has a ``_window`` too (the SDL handle), so ask for ``pads`` first.
    device = window if hasattr(window, "pads") else getattr(window, "_window", window)
    # The keyboard's Esc is in no key set.  In a level only the real window still has it.
    esc = window.esc_pressed or getattr(device, "esc_pressed", False)
    start = any(
        kind == "button" and code == PAD_START & 0xFF and value
        for kind, _instance, code, value in getattr(device, "pad_events", ())
    )
    if esc and not start:
        last_device.note((), esc=True)
    release = getattr(device, "release_pads", lambda: None)
    release()
    layout = _pad_layout(device, "unknown")
    lines = shown = None
    stale: set[int] = set()  # Start, held as its pad arrived
    arriving = 0
    while True:
        wanted = key_lines(layout if last_device.pad else None)
        if wanted != lines:
            lines = wanted
            shown = draw_confirm(frame, question, art.font, art.palettes, lines)
        window.present(shown)
        pacer.wait()
        held, pressed, _quit = window.poll_input()
        if on_poll is not None:
            on_poll(pressed)
        if getattr(device, "pads_changed", False):
            arriving = PAD_ARRIVAL_TICKS
        if arriving:
            arriving -= 1
            stale |= {PAD_START} & frozenset(pressed)
        # The window raises Esc for a pad's Start too.
        esc = window.esc_pressed and not (PAD_START in pressed and PAD_START in stale)
        pressed = frozenset(pressed) - stale
        stale &= held
        last_device.note(pressed, esc=esc)  # the answering press counts too
        result = answer(pressed, esc=esc, close=window.close_requested)
        if result is not None:
            release()
            return result
        layout = _pad_layout(device, layout)
