"""LV-19: the keyed ``ScrollMap`` variant (``docs/file-formats.md`` §2.11.b, §2.59.f).

Synthetic planes only: the parameters mirror the document's numbers, no game bytes.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from lomax_modern.anim_nmy import GnmyEntry
from lomax_modern.engine import load_level
from lomax_modern.engine.backdrop_geom import (
    backdrop_plane_origin,
    select_scroll_variants,
    variant_key,
)
from lomax_modern.engine.level import BackdropPlane
from tests.fixtures.synth import backdrop_world
from tests.unit.test_backdrop_render import RECORDS, playfield, scroll

render_mod = importlib.import_module("lomax_modern.engine.render")

NEAR_DEFAULT = (0, 50, 0, 16, 0, 0, 0)
FAR_DEFAULT = (0, 25, 0, 5, 0, 24, 0)
# key -> (near p3, near p5): the document's 3.0 / 3.1 / 5.0 rows
KEYED = {41: (3, 8), 42: (5, 0), 61: (2, 0)}


def _entry(params, flags=0, name="ScrollMap"):
    return GnmyEntry(0, 0, 0, 0, flags, tuple(params), None, name)


def _near_params():
    return [(0, 50, 0, p3, 0, p5, key) for key, (p3, p5) in KEYED.items()]


def _far_params():
    return [(0, 25, 0, 0, 0, 48, key) for key in KEYED]  # fixed at y = 48


def _plane(default, keyed):
    return (_entry(default, 0x4000), *(_entry(p, 0x4001) for p in keyed))


def _selected(entries, key):
    return BackdropPlane(1, entries, select_scroll_variants(entries, key))


def test_variant_key_formula() -> None:
    assert variant_key(3, 0) == 41
    assert variant_key(3, 1) == 42
    assert variant_key(5, 0) == 61
    assert variant_key(0, 0) == 11
    assert (variant_key(0, 1), variant_key(0, 2)) == (12, 13)


@pytest.mark.parametrize(
    ("key", "cams", "ys"),
    [
        (41, (16, 936, 1872), (8, 36, 64)),
        (42, (16, 560, 1120), (0, 28, 56)),
        (61, (16, 1240, 2480), (0, 24, 49)),
    ],
)
def test_keyed_variant_pins_the_documented_y(key, cams, ys) -> None:
    near = _selected(_plane(NEAR_DEFAULT, _near_params()), key)
    far = _selected(_plane(FAR_DEFAULT, _far_params()), key)
    assert [backdrop_plane_origin(near, 0, c, 0)[1] for c in cams] == list(ys)
    assert [backdrop_plane_origin(far, 0, c, 0)[1] for c in (16, 900, cams[-1])] == [
        48
    ] * 3
    # x ratio is the same in every variant (50 % / 25 %)
    assert backdrop_plane_origin(near, 200, 16, 0)[0] == 100
    assert backdrop_plane_origin(far, 200, 16, 0)[0] == 50


@pytest.mark.parametrize("key", [None, 11, 12, 13, 51, 40])
def test_unmatched_or_missing_key_keeps_the_default(key) -> None:
    entries = _plane(NEAR_DEFAULT, _near_params())
    assert select_scroll_variants(entries, key) == entries  # unchanged, same order
    plane = _selected(entries, key)
    assert (
        backdrop_plane_origin(plane, 0, 1872, 0)[1] == 16 * 1872 // 100
    )  # default 16 %


def test_selection_only_touches_scrollmap_and_needs_bit_0() -> None:
    parallax = _entry((0, 0, 0, 0, 0, 0), 0x4000, "Parallax")
    entries = (parallax, *_plane(NEAR_DEFAULT, _near_params()))
    kept = select_scroll_variants(entries, 42)
    assert [e.name for e in kept] == ["Parallax", "ScrollMap"]
    assert kept[1].params[6] == 42
    # a plane with only a default (4.0's shape) is untouched whatever the key
    only = (_entry(NEAR_DEFAULT, 0x4000),)
    assert select_scroll_variants(only, 41) == only
    # a key present only on a placement without bit 0 does not select it
    no_bit = (_entry((0, 9, 0, 9, 0, 0, 41), 0x4000), _entry(NEAR_DEFAULT, 0x4000))
    assert select_scroll_variants(no_bit, 41) == no_bit


def _tall_level(tmp_path: Path, key):
    """44 x 132 cells playfield (704 x 2112 px); near plane 320 px high, far plane 304 px."""
    near_gnmy = [scroll(NEAR_DEFAULT, 0x4000)] + [
        scroll(p, 0x4001) for p in _near_params()
    ]
    far_gnmy = [scroll(FAR_DEFAULT, 0x4000)] + [
        scroll(p, 0x4001) for p in _far_params()
    ]
    planes = [
        playfield(44, 132),
        {"w": 37, "h": 20, "gnmy": near_gnmy},
        {"w": 35, "h": 19, "gnmy": far_gnmy},
    ]
    path = tmp_path / "T.WLD"
    path.write_bytes(backdrop_world(planes, records=RECORDS))
    return load_level(path, playfield=0, backdrop_planes=(1, 2), variant_key=key)


def test_load_level_applies_the_key_and_remembers_it(tmp_path: Path) -> None:
    level = _tall_level(tmp_path, 41)
    assert level.variant_key == 41
    for plane in level.backdrops:
        assert [e.name for e in plane.scroll] == ["ScrollMap"]
        assert plane.scroll[0].flags & 1 and plane.scroll[0].params[6] == 41
    default = _tall_level(tmp_path, None)
    assert default.variant_key is None
    assert all(len(p.scroll) == 4 for p in default.backdrops)
    assert (
        backdrop_plane_origin(default.backdrops[0], 0, 1872, 0)[1] == 299
    )  # §2.59.f's wrap
    for key in (11, 12, 13):
        assert (
            _tall_level(tmp_path, key).backdrops[0].scroll
            == default.backdrops[0].scroll
        )


def test_keyed_view_never_wraps_over_the_whole_camera_range(tmp_path: Path) -> None:
    level = _tall_level(tmp_path, 41)
    assert (level.width_px, level.height_px) == (704, 2112)
    heights = {1: 320, 2: 304}
    for plane in level.backdrops:
        for cam_y in range(16, level.height_px - 240 + 1):
            y = backdrop_plane_origin(plane, 0, cam_y, 0)[1]
            assert 0 <= y and y + 240 <= heights[plane.plane], (plane.plane, cam_y, y)
    # the default placement wraps (the bug this fixes)
    wrap = _tall_level(tmp_path, None).backdrops[0]
    assert backdrop_plane_origin(wrap, 0, 1872, 0)[1] + 240 > 320


def test_report_says_keyed_only_when_a_variant_was_picked(tmp_path: Path) -> None:
    keyed = render_mod.backdrop_report(_tall_level(tmp_path, 41))
    assert "keyed ScrollMap variant (key 41) selected" in keyed
    assert "variant-key rule not implemented" not in keyed
    for key in (None, 11):
        text = render_mod.backdrop_report(_tall_level(tmp_path, key))
        assert "keyed ScrollMap variant" not in text
        assert "variant-key rule not implemented [H]" in text
