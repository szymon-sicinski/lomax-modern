"""FIX-Q against a real installation (opt-in, read-only): the ``PLOP`` star is whole.

Set ``LOMAX_GAME_DIR`` to a folder containing ``LOMAX.EXE`` to run these.  Nothing is written
and no game byte is copied into the repository: the sprites are read from the user's
``MAIN.WLD``, drawn through a neutral palette and only their bounding box is measured.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine.level import load_burst_clips, load_lemming_clips
from lomax_modern.renderer import PALETTE_ENTRY_COUNT, Framebuffer, Palette565

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

SIZE = 160
ORIGIN = SIZE // 2


def _main() -> Path:
    path = Path(GAME_DIR or "") / "WORLDS" / "MAIN.WLD"
    if not path.is_file():
        pytest.skip("MAIN.WLD not present in this install")
    return path


def _drawn_x_extent(pose) -> tuple[int, int, int]:
    """``(min_x, max_x, single-layer content width)`` of a pose, relative to its origin."""
    pal = Palette565(0, tuple([0x0000] + [0xFFFF] * (PALETTE_ENTRY_COUNT - 1)))
    fb = Framebuffer(SIZE, SIZE, fill=0)
    layer_w = 0
    for layer in pose:
        fb.blit_sprite(
            layer.indices, layer.width, layer.height, pal, ORIGIN + layer.dx, ORIGIN + layer.dy
        )
        cols = [
            x
            for x in range(layer.width)
            if any(layer.indices[y * layer.width + x] for y in range(layer.height))
        ]
        layer_w = max(layer_w, cols[-1] - cols[0] + 1)
    xs = [x for y in range(SIZE) for x in range(SIZE) if fb.pixels[y * SIZE + x]]
    return min(xs) - ORIGIN, max(xs) - ORIGIN, layer_w


@pytest.mark.parametrize("which", ["lemming", "hero"])
def test_every_plop_phase_is_a_whole_symmetric_star(which: str) -> None:
    main = _main()
    clip = (
        load_lemming_clips(main)["Lemming.PLOP"]
        if which == "lemming"
        else load_burst_clips(main)["PLOP"]
    )
    assert len(clip.poses) == 5
    for index, pose in enumerate(clip.poses):
        lo, hi, half = _drawn_x_extent(pose)
        # two half-stars side by side: twice one half's content width (hero pose 2 is 1 px short) ...
        assert hi - lo + 1 >= 2 * half - 1, (which, index, lo, hi, half)
        # ... and centred on the join (a cut star leaves its right half short)
        assert abs(hi + lo) <= 2, (which, index, lo, hi)
