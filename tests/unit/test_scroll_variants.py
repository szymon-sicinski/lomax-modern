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
    scroll_map_params,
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


def test_no_key_keeps_every_placement() -> None:
    entries = _plane(NEAR_DEFAULT, _near_params())
    assert select_scroll_variants(entries, None) == entries  # unchanged, same order
    assert backdrop_plane_origin(_selected(entries, None), 0, 1872, 0)[1] == 16 * 1872 // 100


@pytest.mark.parametrize("key", [11, 12, 13, 51, 40])
def test_an_unmatched_key_keeps_only_the_default(key) -> None:
    """§2.58.b K1: a keyed placement whose p6 differs from the key is never built."""
    entries = _plane(NEAR_DEFAULT, _near_params())
    assert select_scroll_variants(entries, key) == (entries[0],)
    plane = _selected(entries, key)
    assert backdrop_plane_origin(plane, 0, 1872, 0)[1] == 16 * 1872 // 100  # default 16 %


@pytest.mark.parametrize(
    ("key", "survivor"), [(41, 41), (42, 42), (61, 61), (11, 0), (21, 0), (22, 0), (31, 0)]
)
def test_k1_the_variant_rule_on_four_nodes(key, survivor) -> None:
    """K1: nodes [(bit 0, 41), (bit 0, 42), (bit 0, 61), default]: one survives."""
    nodes = tuple(_entry((0, 50, 0, 3, 0, 0, p6), 0x4001) for p6 in (41, 42, 61)) + (
        _entry((0, 50, 0, 3, 0, 0, 0), 0x4000),
    )
    kept = select_scroll_variants(nodes, key)
    assert len(kept) == 1 and kept[0].params[6] == survivor
    assert bool(kept[0].flags & 1) == (survivor != 0)


@pytest.mark.parametrize("key", [21, 22, 23, 43])
def test_k2_a_keyed_placement_alone_is_removed_when_the_key_differs(key) -> None:
    """K2: plane 16 of 1.0-1.2 and 3.2 has one placement, bit 0, p6 = 62: no ScrollMap at all."""
    only = (_entry((0, 16, 0, 0, 0, 0, 62), 0x4001),)
    assert select_scroll_variants(only, key) == ()
    plane = _selected(only, key)
    assert scroll_map_params(plane) is None  # a fixed plane, like plane 13 of 0.x
    assert backdrop_plane_origin(plane, 400, 100, 0) == (0, 0)
    assert select_scroll_variants(only, 62) == only  # 5.1 keeps it


def test_k3_the_default_is_dropped_wherever_the_keyed_node_stands() -> None:
    """K3: the scan is over the node list, so a keyed node *after* the default still wins."""
    keyed = _entry((0, 33, 0, 0, 0, -6, 62), 0x4001)
    default = _entry((0, 25, 0, 0, 0, -6, 0), 0x4000)
    assert select_scroll_variants((default, keyed), 62) == (keyed,)
    assert select_scroll_variants((keyed, default), 62) == (keyed,)
    assert select_scroll_variants((default, keyed), 23) == (default,)


def test_parallax_is_never_touched_by_the_key() -> None:
    para = _entry((0, 0, 0, 0, 0, 0), 0x4001, "Parallax")
    only = (_entry((0, 16, 0, 0, 0, 0, 62), 0x4001), para)
    assert select_scroll_variants(only, 23) == (para,)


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
    for key in (11, 12, 13):  # no match: the keyed placements go, the default stays
        for plane, plain in zip(_tall_level(tmp_path, key).backdrops, default.backdrops):
            assert plane.scroll == (plain.scroll[0],) and not plane.scroll[0].flags & 1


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


def test_report_names_what_the_rule_did(tmp_path: Path) -> None:
    keyed = render_mod.backdrop_report(_tall_level(tmp_path, 41))
    assert "keyed ScrollMap variant (key 41) selected on planes 1, 2" in keyed
    assert "no keyed ScrollMap variant matches" not in keyed
    for key in (11, 51):
        text = render_mod.backdrop_report(_tall_level(tmp_path, key))
        assert "keyed ScrollMap variant (key" not in text
        assert f"no keyed ScrollMap variant matches key {key}: defaults used" in text
    none = render_mod.backdrop_report(_tall_level(tmp_path, None))
    assert "no variant key given" in none
    for text in (keyed, none):
        assert "variant-key rule not implemented" not in text
        assert "several ScrollMap placements" not in text


def test_report_names_the_planes_whose_only_scrollmap_was_removed(tmp_path: Path) -> None:
    """Plane 16 of 1.0-1.2 and 3.2: one keyed placement, nothing to take its place."""
    planes = [
        playfield(44, 132),
        {"w": 37, "h": 20, "gnmy": [scroll((0, 16, 0, 0, 0, 0, 62), 0x4001)]},
    ]
    path = tmp_path / "R.WLD"
    path.write_bytes(backdrop_world(planes, records=RECORDS))
    level = load_level(path, playfield=0, backdrop_planes=(1,), variant_key=23)
    assert level.backdrops[0].scroll == ()
    text = render_mod.backdrop_report(level)
    assert "keyed ScrollMap that does not match key 23 removed" in text and "on planes 1" in text
    kept = load_level(path, playfield=0, backdrop_planes=(1,), variant_key=62)
    assert "removed" not in render_mod.backdrop_report(kept)
