"""A 320-px screen-fixed backdrop picture in a view wider than the original's, synthetic only.

``HAUNTED`` 7.x / 12.x and ``WEST`` have a ``Parallax`` with no x period, drift or ratio whose
layers span exactly the original's view.  Drawn once, a widescreen view showed the bare fill to
the right of it; it now repeats every 320 px there [H, an engine choice: the original has no
wider view].  No game bytes: every world is built by ``tests.fixtures.synth``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import load_level
from lomax_modern.engine.render import COLOUR_SKY, backdrop_cache
from lomax_modern.renderer import new_framebuffer, rgb15_to_rgb565
from tests.fixtures.synth import anim_payload, backdrop_palettes, backdrop_world

SLOT = 4
K7 = 7 << 4
END = 0x80  # keyframe flag: last layer of its pose


def colour(index: int) -> int:
    return rgb15_to_rgb565(backdrop_palettes()[SLOT][index])


def half(index: int) -> bytes:
    return anim_payload(
        1, width=160, height=8, type_index=index - 1, flags=SLOT, pixels=bytes([index]) * 1280
    )


def level_with(tmp_path: Path, params: tuple[int, ...], second_dx: int = 0):
    """Two 160-px layers anchored at x 160: the halves of the view, unless ``second_dx`` moves
    the second one.  (Two, like the real pictures: one layer would be pre-rendered instead.)"""
    keyframes = [(1, 1, -160, 0, 0), (2, 1, second_dx, 0, END)]
    records = [("Parallax", K7, [("PARA", keyframes, (0, 0, 0, 0), 64)])]
    placement = (0, 160, 0, 0, (*params, *(0,) * (7 - len(params))), None)
    sky = {"w": 4, "h": 4, "gnmy": [placement], "gnmy_trailer": -(10 + 14 + 2) % 4}
    path = tmp_path / "W.WLD"
    path.write_bytes(
        backdrop_world([{"w": 40, "h": 20}, sky], records=records, sprites=[half(1), half(2)])
    )
    return load_level(path, playfield=0, backdrop_planes=(1,))


def top_row(level, view_w: int, k: int = 1) -> list[int]:
    fb = new_framebuffer(view_w, 16, COLOUR_SKY, k)
    backdrop_cache(level).draw(fb, 0, 0, 0)
    return list(fb.pixels[: view_w * k])


@pytest.mark.parametrize("k", [1, 2])
def test_a_full_screen_picture_repeats_across_a_wider_view(tmp_path: Path, k: int) -> None:
    level = level_with(tmp_path, ())
    want = [colour(1)] * 160 + [colour(2)] * 160 + [colour(1)] * 106
    assert top_row(level, 426, k) == [c for c in want for _ in range(k)]


def test_the_original_view_is_drawn_as_before(tmp_path: Path) -> None:
    assert top_row(level_with(tmp_path, ()), 320) == [colour(1)] * 160 + [colour(2)] * 160


@pytest.mark.parametrize(
    "params",
    [(0, 0, 0, 50), (0, 0, 100)],  # an x ratio; an x drift
    ids=["scrolls", "drifts"],
)
def test_a_picture_that_moves_in_x_is_not_repeated(tmp_path: Path, params) -> None:
    assert top_row(level_with(tmp_path, params), 426)[320:] == [COLOUR_SKY] * 106


def test_a_picture_narrower_than_the_view_is_not_repeated(tmp_path: Path) -> None:
    level = level_with(tmp_path, (), second_dx=-40)  # covers 0..280 only
    assert top_row(level, 426)[280:] == [COLOUR_SKY] * 146
