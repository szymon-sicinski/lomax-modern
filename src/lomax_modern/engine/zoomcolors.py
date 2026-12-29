"""``Zoom Colors`` (§2.58.e): three words stored at spawn that no instruction of the image reads.

The handler (``0x427640``, 48 bytes) copies its three parameter words, sign-extended, to the
globals ``0x46AB6C``, ``0x46AB64`` and ``0x52C6FC`` and releases itself.  A scan of the whole
listing finds no reader (a reader through a register-held base cannot be excluded, Q111 b), so
the engine stores the words on the level (:attr:`Level.zoom_colors`) and **applies nothing**; what
the name means (a tint of the zoomed planes?) is [H] and is not invented.  Tags as in §2.10.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .level import Level

RULES_LINE = (
    "zoom colors rules [V §2.58.e]: the original stores three sign-extended words "
    "(0x46AB6C, 0x46AB64, 0x52C6FC) and releases itself; no instruction reads them, so the "
    "engine applies nothing (a register-held reader is not excluded, Q111 b; the meaning of "
    "the name is [H])"
)


def _s16(word: int) -> int:
    word &= 0xFFFF
    return word - 0x10000 if word & 0x8000 else word


def zoom_colors_of(entries) -> tuple[int, int, int] | None:
    """The three signed words of the last ``Zoom Colors`` placement, ``None`` without one.

    Each placement re-runs the three stores whenever its window is entered, so with several the
    last one stored wins (the data has one per level); a missing parameter word stores 0.
    """
    words: tuple[int, int, int] | None = None
    for e in entries:
        if (e.name or "")[:4] != "Zoom":
            continue
        p = [_s16(v) for v in e.params][:3]
        words = (*p, *([0] * (3 - len(p))))  # type: ignore[assignment]
    return words


def zoom_colors_report(level: Level) -> str:
    """The ``zoom colors:`` line of the slice report; empty without a placement."""
    words = level.zoom_colors
    if words is None:
        return ""
    return f"zoom colors: {words} stored, never read\n  {RULES_LINE}"
