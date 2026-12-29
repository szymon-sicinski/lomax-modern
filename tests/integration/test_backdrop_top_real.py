"""No strip at the top of the backdrop, on every level at every camera y (opt-in).

Set ``LOMAX_GAME_DIR`` to run; the install is only read.  Counts and comparisons only: no frame
and no digest is stored.  The levels are those of the executable's section table (the bonus
levels included); the map and the title screen have no scrolled backdrop plane.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest

from lomax_modern.engine import run
from lomax_modern.engine.backdrop_geom import backdrop_plane_origin
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import clamp_cam_y
from lomax_modern.exe_tables import read_section_table
from lomax_modern.renderer import new_framebuffer

render_mod = importlib.import_module("lomax_modern.engine.render")

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

EMPTY = 0x0821  # a colour word no layer is expected to fill a whole row part with
VIEW_H = 240
WIDTHS = (320, 426)


def _entry(root: Path, name: str) -> Path:
    return next(p for p in root.rglob("*") if p.name.upper() == name.upper())


@pytest.fixture(scope="module")
def levels() -> list:
    root = Path(GAME_DIR or "")
    table = read_section_table(_entry(root, "LOMAX.EXE"))
    out = []
    for section, entry in enumerate(table.entries):
        for sublevel in range(len(entry.sublevels)):
            r = resolve_level(table, section, sublevel)
            out.append((f"{section}.{sublevel}", run._load_resolved(_entry(root, r.world_file), r)))
    return out


def camera_ys(level) -> range:
    lo, hi = (clamp_cam_y(level, y, VIEW_H) for y in (-(10**6), 10**6))
    return range(lo, hi + 1)


def draw(cache, layers, view_w: int, cam_x: int, cam_y: int, k: int = 1):
    fb = new_framebuffer(view_w, VIEW_H, EMPTY, k)
    everything, cache.layers = cache.layers, layers
    scaled, cache._scaled_bitmaps = cache._scaled_bitmaps, {}  # keyed by layer index
    try:
        cache.draw(fb, cam_x, cam_y, 0)
    finally:
        cache.layers, cache._scaled_bitmaps = everything, scaled
    return fb


def test_no_plane_wraps_into_the_top_rows(levels) -> None:
    """A tile plane scrolled to a negative y writes nothing above its own row 0 (mod 16)."""
    checked = set()
    for name, level in levels:
        if not level.backdrops:
            continue
        cache = render_mod.backdrop_cache(level)
        ys = camera_ys(level)
        for index, layer in enumerate(list(cache.layers)):
            if layer[0] != "tiles":
                continue
            done = set()
            for cam_y in ys:
                py = backdrop_plane_origin(layer[1], 0, cam_y, 0)[1]
                if py >= 0 or py in done:
                    continue
                done.add(py)
                gap = -py % 16
                for view_w in WIDTHS:
                    for k in (1, 2, 4):
                        fb = draw(cache, [layer], view_w, 0, cam_y, k)
                        above = fb.pixels[: gap * k * view_w * k]
                        assert set(above) <= {EMPTY}, (name, index, cam_y, view_w, k)
                checked.add((name, layer[1].plane))
    assert checked, "no plane scrolls negative: the sweep tested nothing"


def test_no_row_ends_at_the_original_width(levels) -> None:
    """In the wide view no row is full up to x 320 and empty right of it."""
    for name, level in levels:
        if not level.backdrops:
            continue
        cache = render_mod.backdrop_cache(level)
        seen = set()
        for cam_y in camera_ys(level):
            key = tuple(backdrop_plane_origin(layer[1], 0, cam_y, 0)[1] for layer in cache.layers)
            if key in seen:
                continue
            seen.add(key)
            for cam_x in (0, max(0, level.width_px - 426)):
                pix = draw(cache, cache.layers, 426, cam_x, cam_y).pixels
                short = [
                    y
                    for y in range(VIEW_H)
                    if EMPTY not in pix[y * 426 : y * 426 + 320]
                    and set(pix[y * 426 + 320 : (y + 1) * 426]) == {EMPTY}
                ]
                assert not short, (name, cam_x, cam_y, short[:8])
