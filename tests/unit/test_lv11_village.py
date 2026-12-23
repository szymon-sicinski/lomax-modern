"""LV-11: VILLAGE census rows (no game needed) and asymmetric palette-slot fixtures.

The VILLAGE art bank is the first non-MEDIEVAL bank: a placement's layers carry their own chunk's
palette slot, and the slots of one placement may differ.  The fixtures are asymmetric on purpose
(a different slot per layer, a palette whose words name the slot), so a draw path that used one
constant slot, or swapped two slots, fails here.
"""

from __future__ import annotations

import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine.level import PlacedSprite
from lomax_modern.engine.render import Framebuffer, draw_placed_sprites

CENSUS = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "research"
    / "data"
    / "first-world-census.csv"
)


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def _entry(name: str):
    return SimpleNamespace(name=name, flags=0)


def _layer(name, x, y, w, h, idx, slot):
    return PlacedSprite(_entry(name), x, y, w, h, tuple(idx), slot)


def test_each_layer_of_one_placement_uses_its_own_slot() -> None:
    # three layers of one placement (a Revive-like stack), slots 6, 0, 4; index 0 is transparent
    owner = _entry("Revive")
    layers = [
        PlacedSprite(owner, 10, 10, 3, 1, (1, 0, 2), 6),
        PlacedSprite(owner, 10, 12, 3, 1, (3, 4, 0), 0),
        PlacedSprite(owner, 10, 14, 3, 1, (5, 0, 6), 4),
    ]
    fb = Framebuffer(32, 32)
    draw_placed_sprites(fb, layers, _Pal(None), 0, 0, palettes=_Pal)
    assert [fb.pixel(10 + i, 10) for i in (0, 2)] == [6001, 6002]
    assert [fb.pixel(10 + i, 12) for i in (0, 1)] == [
        3,
        4,
    ]  # slot 0 words: 0 * 1000 + i
    assert [fb.pixel(10 + i, 14) for i in (0, 2)] == [4005, 4006]
    # the transparent index leaves the sky colour in place
    assert fb.pixel(11, 10) == fb.pixel(0, 0) == fb.pixel(12, 12)


def test_swapping_two_slots_changes_the_frame() -> None:
    """Asymmetry: identical pixels, slots 6 and 0 -> swapping them must not be invisible."""
    a = [
        _layer("Mega platform", 4, 4, 2, 1, (1, 2), 6),
        _layer("Henchlemming", 4, 8, 2, 1, (1, 2), 0),
    ]
    b = [
        _layer("Mega platform", 4, 4, 2, 1, (1, 2), 0),
        _layer("Henchlemming", 4, 8, 2, 1, (1, 2), 6),
    ]
    fa, fb2 = Framebuffer(16, 16), Framebuffer(16, 16)
    draw_placed_sprites(fa, a, _Pal(None), 0, 0, palettes=_Pal)
    draw_placed_sprites(fb2, b, _Pal(None), 0, 0, palettes=_Pal)
    assert fa.pixels != fb2.pixels
    assert [fa.pixel(4, 4), fa.pixel(4, 8)] == [6001, 1]
    assert [fb2.pixel(4, 4), fb2.pixel(4, 8)] == [1, 6001]


def test_without_a_slot_map_every_layer_uses_the_one_palette() -> None:
    layers = [_layer("Exit", 2, 2, 1, 1, (7,), 6), _layer("Exit", 4, 2, 1, 1, (7,), 3)]
    fb = Framebuffer(8, 8)
    draw_placed_sprites(fb, layers, _Pal(9), 0, 0)
    assert [fb.pixel(2, 2), fb.pixel(4, 2)] == [9007, 9007]


def test_camera_offsets_do_not_change_the_slot() -> None:
    layers = [_layer("Foreground", 100, 200, 1, 1, (2,), 6)]
    fb = Framebuffer(8, 8)
    draw_placed_sprites(fb, layers, _Pal(None), 98, 199, palettes=_Pal)
    assert fb.pixel(2, 1) == 6002


def _rows(level: str) -> list[dict]:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        return [r for r in csv.DictReader(handle) if r["level"] == level]


@pytest.mark.parametrize(
    ("level", "total", "drawn", "hidden", "missing"),
    [("2.0", 32, 11, 21, 0), ("2.1", 10, 2, 8, 0), ("4.0", 74, 37, 37, 0)],
)
def test_village_census_heads_add_up(level, total, drawn, hidden, missing) -> None:
    rows = _rows(level)
    assert {r["world"] for r in rows} == {"VILLAGE"}
    head = rows[0]
    got = tuple(
        int(head[k]) for k in ("placements", "drawn", "hidden_by_design", "missing")
    )
    assert got == (total, drawn, hidden, missing)
    assert drawn + hidden + missing == total
    assert sum(int(r["count"]) for r in rows) == total
    # every row of a level carries the same head columns
    assert (
        len(
            {
                tuple(
                    r[k] for k in ("placements", "drawn", "hidden_by_design", "missing")
                )
                for r in rows
            }
        )
        == 1
    )


def test_village_rows_that_lv11_flipped_to_tested() -> None:
    by = {(r["level"], r["name"]): r for r in _rows("2.1") + _rows("4.0")}
    for key in (("2.1", "Foreground"), ("4.0", "Ballon"), ("4.0", "Mega platform")):
        assert by[key]["engine_status"] == "tested"
        assert "engine." in by[key]["engine_ref"]


def test_nothing_of_the_village_levels_is_left_unbuilt_since_lv16() -> None:
    # LV-13 Bridge (a partly row), LV-14a Barrel, LV-14b Boulders, LV-16 Clock (partly: modelled,
    # not drawn), Zoom Colors and ScrollMap (tested)
    rows = [r for lv in ("2.0", "2.1", "4.0") for r in _rows(lv)]
    assert {r["engine_status"] for r in rows if r["engine_status"] == "not"} == set()
    by = {(r["level"], r["name"]): r for r in rows}
    assert (by["2.0", "Clock"]["census_role"], by["2.0", "Clock"]["engine_status"]) == ("clock", "partly")
    for lv in ("2.0", "2.1", "4.0"):
        assert by[lv, "Zoom Colors"]["census_role"] == "zoomcolors"
        assert by[lv, "ScrollMap"]["census_role"] == "scrollmap"
        assert {by[lv, n]["engine_status"] for n in ("Zoom Colors", "ScrollMap")} == {"tested"}
    bridges = [r for lv in ("2.0", "2.1", "4.0") for r in _rows(lv) if r["name"] == "Bridge"]
    assert [int(r["count"]) for r in bridges] == [10, 1, 12]
    assert {r["engine_status"] for r in bridges} == {"partly"}
    (barrels,) = [r for r in _rows("2.0") if r["name"] == "Barrel"]
    assert (barrels["count"], barrels["engine_status"]) == ("6", "tested")
    (rocks,) = [r for r in _rows("2.0") if r["name"] == "Boulders"]
    assert (rocks["count"], rocks["engine_status"], rocks["census_role"]) == ("2", "tested", "boulders")
    assert {(r["hidden_by_design"], r["missing"]) for r in _rows("2.0")} == {("21", "0")}
    assert {(r["hidden_by_design"], r["missing"]) for r in _rows("2.1")} == {("8", "0")}
    assert {(r["hidden_by_design"], r["missing"]) for r in _rows("4.0")} == {("37", "0")}
