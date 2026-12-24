"""MAP-10: the Esc confirmation: its keys, its box and its loop (synthetic font, no SDL)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern import confirm
from lomax_modern.confirm import CANCEL, CLOSE, CONFIRM, answer, ask, draw_confirm
from lomax_modern.engine.render import Frame
from lomax_modern.renderer import new_framebuffer

INK = 0x1234


def _art() -> SimpleNamespace:
    """A ``CSET`` stand-in: every glyph is one 2x2 block at the offset the real poses have."""
    glyph = SimpleNamespace(dx=0, dy=4, width=2, height=2, indices=(1, 1, 1, 1), palette_slot=6)
    palette = SimpleNamespace(words=(0, INK))
    return SimpleNamespace(font=((glyph,),) * 46, palettes=(palette,) * 7)


@pytest.mark.parametrize(
    ("pressed", "esc", "close", "expected"),
    [
        ({0x0D}, False, False, CONFIRM),
        ({0x40000058}, False, False, CONFIRM),
        ({ord("y")}, False, False, CONFIRM),
        ({ord("n")}, False, False, CANCEL),
        (set(), True, False, CANCEL),
        ({0x0D}, True, False, CANCEL),  # cancel wins
        ({ord("y"), ord("n")}, False, False, CANCEL),
        ({0x20, ord("a"), ord("p"), 0x4000004F}, False, False, None),  # ignored
        (set(), False, False, None),
        ({0x0D}, True, True, CLOSE),
    ],
)
def test_answer(pressed, esc, close, expected) -> None:
    assert answer(pressed, esc=esc, close=close) == expected


@pytest.mark.parametrize("scale", [1, 2])
def test_the_box_is_centred_and_the_source_is_left_alone(scale) -> None:
    fb = new_framebuffer(320, 240, 7, scale)
    fb_pixels = list(fb.pixels)
    art = _art()
    out = draw_confirm(fb, confirm.QUIT_GAME, art.font, art.palettes)
    assert list(fb.pixels) == fb_pixels
    assert (out.width, out.height, out.scale) == (320 * scale, 240 * scale, scale)
    changed = [(i % out.width, i // out.width) for i, v in enumerate(out.pixels) if v != 7]
    xs, ys = [x for x, _ in changed], [y for _, y in changed]
    assert min(xs) + max(xs) == out.width - 1 and min(ys) + max(ys) == out.height - 1
    # one block per character that is not a space
    letters = sum(c != " " for line in (confirm.QUIT_GAME, *confirm.KEY_LINES) for c in line)
    assert out.pixels.count(INK) == letters * 4 * scale * scale


def test_every_character_has_a_glyph() -> None:
    lines = (confirm.RETURN_TO_MAP, confirm.QUIT_GAME, *confirm.KEY_LINES)
    assert all(confirm.glyph_index(ord(c)) is not None for c in "".join(lines) if c != " ")


class _Window:
    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.presented: list = []
        self.esc_pressed = self.close_requested = False

    def present(self, frame) -> None:
        self.presented.append(frame)

    def poll_input(self):
        step = self.script.pop(0)
        self.esc_pressed = step == "esc"
        self.close_requested = step == "close"
        pressed = frozenset({step}) if isinstance(step, int) else frozenset()
        return pressed, pressed, self.esc_pressed or self.close_requested


@pytest.mark.parametrize(
    ("last", "expected"), [(0x0D, CONFIRM), ("esc", CANCEL), ("close", CLOSE)]
)
def test_ask_stays_open_until_answered(last, expected) -> None:
    window = _Window([None, 0x20, None, last])
    polled: list = []
    waits: list = []
    pacer = SimpleNamespace(wait=lambda: waits.append(1))
    frame = Frame(320, 240)
    result = ask(window, frame, confirm.QUIT_GAME, _art(), pacer, on_poll=polled.append)
    assert result == expected and not window.script
    assert len(window.presented) == len(waits) == len(polled) == 4
    assert window.presented[0] is window.presented[-1] is not frame
