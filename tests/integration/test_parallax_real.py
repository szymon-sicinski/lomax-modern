"""S0-13: the playfield ``Parallax`` layers of 0.0 / 0.1 against a real install (opt-in).

Read-only on the install; asserts names, boxes and integers only (docs §2.42.g, §2.42.i).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level
from lomax_modern.engine.parallax_fg import blit_positions

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

BEANSTALK_BOX = (0, -80, 95, 1)  # (left, top, right, bottom), three layers
SHAFT_BOXES = ((-20, -40, 32, 40), (-33, -36, 47, 37))


def _level(playfield: int):
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD",
        playfield=playfield,
        backdrop_planes=(11, 12, 13),
    )


def _blits(layer, cam_x: int, cam_y: int) -> list[tuple[int, int]]:
    e = layer.entry
    return blit_positions(e.x, e.y, e.params, layer.box, cam_x, cam_y, 320, 240)


def test_0_0_beanstalk_resolves_by_index_and_covers_the_four_ranges() -> None:
    level = _level(0)
    (layer,) = level.parallax_layers
    assert (layer.entry.type_index, layer.entry.x, layer.entry.y) == (7, 1252, 568)
    assert layer.box == BEANSTALK_BOX
    assert len(layer.pose) == 3
    assert len({s.palette_slot for s in layer.pose}) == 1
    assert _blits(layer, 0, 0)[0] == (-28, 8)
    assert _blits(layer, 100, 100) == [] and _blits(layer, 3000, 200) == []
    covered = [c for c in range(2849) if _blits(layer, c, 100)]
    ranges, start = [], covered[0]
    for a, b in zip(covered, covered[1:] + [None], strict=True):
        if b != a + 1:
            ranges.append((start, a))
            start = b
    assert ranges == [(0, 51), (615, 905), (1468, 1758), (2322, 2611)]
    # any camera y gives the same x ranges
    assert [c for c in range(0, 2849, 7) if _blits(layer, c, 0)] == [
        c for c in range(0, 2849, 7) if _blits(layer, c, 160)
    ]


def test_0_1_beanstalk_and_both_shafts() -> None:
    level = _level(1)
    beanstalk, shaft_a, shaft_b = level.parallax_layers
    assert (beanstalk.entry.type_index, beanstalk.entry.x, beanstalk.entry.y) == (
        7,
        222,
        528,
    )
    assert beanstalk.box == BEANSTALK_BOX and len(beanstalk.pose) == 3
    assert (shaft_a.entry.type_index, shaft_b.entry.type_index) == (19, 20)
    assert (shaft_a.box, shaft_b.box) == SHAFT_BOXES
    assert {s.dx for s in beanstalk.pose} == {0, 39, 71}
    ys = sorted({y for _, y in _blits(beanstalk, 0, 0)})
    assert ys == [48, 128, 208, 288]
    assert _blits(shaft_a, 6000, 100) == [(215, 287)]
    assert _blits(shaft_b, 6000, 100) == [(251, 266)]
    assert _blits(shaft_a, 100, 100) == [(6115, 287)]
