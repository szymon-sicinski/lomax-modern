"""FL75 (B4): narrow levels cap the view, and the ambient bands follow ``view_w``.

Synthetic levels only (docs/roadmap/51 §2.4, §7.1 row B4).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import critters as cr
from lomax_modern.engine import load_level, new_game_state, run_slice
from lomax_modern.engine.critters import (
    Bird,
    UfoSpawner,
    bird_needs_reseed,
    make_ufo_bug,
    reseed_bird,
)
from lomax_modern.engine.state import fit_view_w
from tests.unit.test_render_tiles import (
    BLUE_CELL,
    BLUE_TILE,
    RED_CELL,
    RED_TILE,
    _world,
)


def _level_file(tmp_path: Path, width_px: int) -> Path:
    data = _world(
        width_px // 16,
        40,
        cells=[RED_CELL, BLUE_CELL],
        records=[RED_TILE, BLUE_TILE],
        map_overrides={(x, 39): (1, 1) for x in range(width_px // 16)},
    )
    path = tmp_path / f"W{width_px}.WLD"
    path.write_bytes(data)
    return path


def _level(tmp_path: Path, width_px: int):
    level = load_level(_level_file(tmp_path, width_px))
    assert level.width_px == width_px
    return level


class Seq:
    def __init__(self, *values: int) -> None:
        self.values = list(values)

    def next(self) -> int:
        return self.values.pop(0)


# --- fit_view_w ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("level_w", "requested", "expected"),
    [
        (320, 426, 320),
        (416, 426, 416),
        (640, 426, 426),
        (320, 320, 320),
        (416, 320, 320),
    ],
)
def test_fit_view_w_caps_at_the_plane(
    tmp_path: Path, level_w, requested, expected
) -> None:
    assert fit_view_w(_level(tmp_path, level_w), requested) == expected


def test_a_plane_under_320_keeps_the_320_view(tmp_path: Path) -> None:
    level = _level(tmp_path, 128)
    assert fit_view_w(level, 320) == 320
    assert fit_view_w(level, 426) == 320


def test_new_game_state_applies_the_fit(tmp_path: Path) -> None:
    narrow = new_game_state(_level(tmp_path, 320), view_w=426)
    assert (narrow.view_w, narrow.requested_view_w) == (320, 426)
    wide = new_game_state(_level(tmp_path, 640), view_w=426)
    assert (wide.view_w, wide.requested_view_w) == (426, 426)
    assert new_game_state(_level(tmp_path, 640)).requested_view_w == 320


def test_capped_frame_has_no_overhang_column(tmp_path: Path) -> None:
    frames = []
    run_slice(
        tmp_path,
        world_path=_level_file(tmp_path, 416),
        max_ticks=10,
        on_frame=lambda i, f: frames.append(f),
        view_w=426,
        stop_on_end=False,
    )
    assert {f.width for f in frames} == {416}


# --- birds -----------------------------------------------------------------------------------


def _bird() -> Bird:
    return Bird(0, 0, 1, x16=0, y16=0)


@pytest.mark.parametrize("view_w", [320, 426])
def test_bird_right_entry_is_outside_the_view(view_w: int) -> None:
    for d in range(32):
        bird = _bird()
        # rand calls: clip, vx, d, side (bit 4 -> right), y, vy
        reseed_bird(bird, Seq(0, 0, d, 4, 0, 0), 500, 0, view_w)
        assert bird.mirrored
        assert bird.x - 500 == view_w + 20 + d
        assert not 0 <= bird.x - 500 < view_w


def test_bird_default_view_w_is_320() -> None:
    bird = _bird()
    reseed_bird(bird, Seq(0, 0, 5, 4, 0, 0), 100, 0)
    assert bird.x == 100 + 320 + 25


@pytest.mark.parametrize(("view_w", "limit"), [(320, 420), (426, 526)])
def test_bird_right_limit_follows_view_w(view_w: int, limit: int) -> None:
    ok = Bird(0, 0, 1, x16=(100 + limit) << 16, y16=50 << 16)
    over = Bird(0, 0, 1, x16=(100 + limit + 1) << 16, y16=50 << 16)
    assert not bird_needs_reseed(ok, 100, 0, view_w)
    assert bird_needs_reseed(over, 100, 0, view_w)


# --- ufos ------------------------------------------------------------------------------------


def _spawner(vx0: int, vy0: int) -> UfoSpawner:
    return UfoSpawner(0, 260, 487, 10, vx0, vy0, cr.UFO_DEFAULT_CLIPS)


def _old_below_x(plane_x: int, r: int) -> int:
    return plane_x + (r & 255) * 4 // 3 - 10  # the pre-FL75 formula


def test_ufo_below_band_is_identical_at_320_for_every_r() -> None:
    for r in range(256):
        bug = make_ufo_bug(_spawner(0, -131000), Seq(0, 0, 0, r, 0), 40, 0, 1, 320)
        assert bug.x == _old_below_x(40, r)
        default = make_ufo_bug(_spawner(0, -131000), Seq(0, 0, 0, r, 0), 40, 0, 1)
        assert default.x == bug.x


def test_ufo_below_band_scales_with_view_w() -> None:
    lo = make_ufo_bug(_spawner(0, -131000), Seq(0, 0, 0, 0, 0), 0, 0, 1, 426)
    hi = make_ufo_bug(_spawner(0, -131000), Seq(0, 0, 0, 255, 0), 0, 0, 1, 426)
    assert lo.x == -10
    assert hi.x == 255 * 4 * 426 // 960 - 10 == 442  # the band spans the wider view


def test_ufo_side_right_follows_view_w() -> None:
    for view_w, expected in ((320, 330), (426, 436)):
        bug = make_ufo_bug(_spawner(-65536, 0), Seq(0, 0, 0, 0, 0, 0), 50, 0, 1, view_w)
        assert bug.x == 50 + expected
    left = make_ufo_bug(_spawner(65536, 0), Seq(0, 0, 0, 0, 0, 0), 50, 0, 1, 426)
    assert left.x == 40
