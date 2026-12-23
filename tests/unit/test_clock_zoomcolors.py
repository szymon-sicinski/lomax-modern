"""LV-16: ``Clock``, ``Zoom Colors`` and the census roles of the VILLAGE ``ScrollMap`` (§2.58).

Synthetic fixtures only (a tiny ``NMY`` bank and a blank plane); the known answers are those of
§2.58.g: K11 (Zoom Colors), K12-K15, K17, K18 (Clock).
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.anim_nmy import placement_role
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import clock as clock_mod
from lomax_modern.engine.clock import (
    ROTATION,
    Clock,
    capture_clocks,
    clock_report,
    draw_base,
    new_clocks,
    restore_clocks,
    step_clocks,
)
from lomax_modern.engine.level import PLACEMENT_HIDDEN
from lomax_modern.engine.zoomcolors import zoom_colors_of, zoom_colors_report
from tests.fixtures.synth import backdrop_world

RECORDS = (
    ("Clock", 0x00, ()),
    ("Zoom Colors", 0x30, ()),
    ("ScrollMap", 0x71, ()),
    ("Mystery", 0x00, ()),
)
CLOCK, ZOOM, SCROLL, FILLER = range(4)
SCROLL_PARAMS = (0, 100, 0, 100, 0, 0, 0)


def _level(tmp_path: Path, gnmy: list):
    # the synthetic GNMY writer needs an even sum of (parameters + 5): pad with an inert name
    if sum(len(e[4]) + 5 for e in gnmy) % 2:
        gnmy = [*gnmy, (FILLER, 1, 1, 0, (), None)]
    path = tmp_path / "V.WLD"
    path.write_bytes(backdrop_world([{"w": 320, "h": 24, "gnmy": gnmy}], records=RECORDS))
    return load_level(path)


def _word(v: int) -> int:
    return v & 0xFFFF


# --- Zoom Colors (K11) ---------------------------------------------------------------------------


def test_zoom_colors_stores_three_signed_words(tmp_path: Path) -> None:
    level = _level(tmp_path, [(ZOOM, 182, 147, 0x4000, (25, 45, 55), None)])
    assert level.zoom_colors == (25, 45, 55)
    assert zoom_colors_of(level.gnmy) == (25, 45, 55)


def test_zoom_colors_are_sign_extended_and_none_without_a_placement(tmp_path: Path) -> None:
    level = _level(tmp_path, [(ZOOM, 1, 2, 0x4000, (_word(-1), 0x8000, 0x7FFF), None)])
    assert level.zoom_colors == (-1, -32768, 32767)
    assert _level(tmp_path, [(SCROLL, 1, 2, 0x4000, SCROLL_PARAMS, None)]).zoom_colors is None


def test_zoom_colors_last_placement_wins_and_missing_words_are_zero() -> None:
    entries = [
        SimpleNamespace(name="Zoom Colors", params=(1, 2, 3)),
        SimpleNamespace(name="Pots", params=(9, 9, 9)),
        SimpleNamespace(name="Zoom Colors", params=(4,)),
    ]
    assert zoom_colors_of(entries) == (4, 0, 0)
    assert zoom_colors_of([]) is None


def test_zoom_colors_apply_nothing_and_the_report_says_so(tmp_path: Path) -> None:
    level = _level(tmp_path, [(ZOOM, 104, 111, 0x4000, (50, 50, 60), None)])
    text = zoom_colors_report(level)
    assert text.startswith("zoom colors: (50, 50, 60) stored, never read")
    assert "applies nothing" in text
    assert zoom_colors_report(_level(tmp_path, [])) == ""
    state = new_game_state(level)
    for _ in range(30):
        state.tick(Input())
    assert state.level.zoom_colors == (50, 50, 60)  # unchanged: nothing reads or writes it


def test_the_three_names_have_census_roles_and_are_not_missing(tmp_path: Path) -> None:
    assert placement_role("Clock") == "clock"
    assert placement_role("Zoom Colors") == "zoomcolors"
    assert placement_role("ScrollMap") == "scrollmap"
    assert {"Cloc", "Zoom", "Scro"} <= set(PLACEMENT_HIDDEN)
    level = _level(
        tmp_path,
        [
            (CLOCK, 3324, 231, 0, (), None),
            (ZOOM, 182, 147, 0x4000, (25, 45, 55), None),
            (SCROLL, 142, 167, 0x4000, SCROLL_PARAMS, None),
        ],
    )
    report = level.placement_report
    assert report is not None
    assert (report.total, report.drawn, report.hidden_count, len(report.missing)) == (4, 0, 3, 1)
    assert {name for name, _count, _why in report.hidden} == {"Clock", "Zoom Colors", "ScrollMap"}
    # the fixture's inert filler (see _level) is the one name the census still calls missing
    assert [e.name for e in report.missing] == ["Mystery"]


# --- Clock (K12-K15, K17, K18) ---------------------------------------------------------------------


def test_clock_placement_and_init_words(tmp_path: Path) -> None:
    level = _level(tmp_path, [(CLOCK, 3324, 231, 0, (), None)])
    (c,) = new_clocks(level)
    assert (c.place_x, c.place_y, c.flags) == (3324, 231, 0)
    assert c.window == 1  # +0x62 := max(+0x62, 1): despawn class 1 (K13)
    assert ROTATION == (0, -288, 0) and clock_mod.QUAD_COUNT == 32 and clock_mod.POSE_COUNT == 10
    assert not c.spawned


@pytest.mark.parametrize(
    ("cam", "base"),
    [
        ((3164, 120), (0, -9, 0)),
        ((3084, 120), (80, -9, 0)),
        ((3244, 120), (-80, -9, 0)),
        ((3164, 40), (0, 71, 0)),
        ((3164, 200), (0, -89, 0)),
    ],
)
def test_k15_draw_base_words(cam, base) -> None:
    assert draw_base(3324, 231, *cam) == base


def _state(cam_x: int, cam_y: int, clocks: list[Clock], view_w: int = 320):
    return SimpleNamespace(
        camera=SimpleNamespace(cam_x=cam_x, cam_y=cam_y),
        view_w=view_w,
        tick_count=0,
        entities=SimpleNamespace(clocks=clocks),
    )


def _run(state, ticks: int) -> None:
    for _ in range(ticks):
        state.tick_count += 1
        step_clocks(state, None)


def _clock() -> Clock:
    return Clock(place_x=3324, place_y=231, flags=0, window=1)


@pytest.mark.parametrize(
    ("cam_x", "cam_y", "awake"),
    [
        (2924, -89, True),  # the corners of K18's spawn window
        (3404, 311, True),
        (2923, 120, False),
        (3405, 120, False),
        (3164, -90, False),
        (3164, 312, False),
        (3164, 120, True),
    ],
)
def test_k18_spawn_window_flag0(cam_x, cam_y, awake) -> None:
    c = _clock()
    _run(_state(cam_x, cam_y, [c]), 12)  # twelve ticks cover every phase
    assert c.spawned is awake


def test_k18_despawn_window_is_class_1_and_wider() -> None:
    c = _clock()
    st = _state(3164, 120, [c])
    _run(st, 12)
    assert c.spawned
    for cam_x, cam_y, stays in (
        (2844, 120, True),  # the edge of the class-1 window x in [2844, 3484]
        (3484, 120, True),
        (3164, -119, True),  # y in [-119, 341]
        (3164, 341, True),
        (2843, 120, False),
        (3485, 120, False),
        (3164, -120, False),
        (3164, 342, False),
    ):
        c.spawned = True
        st.camera.cam_x, st.camera.cam_y = cam_x, cam_y
        _run(st, 12)
        assert c.spawned is stays, (cam_x, cam_y)


def test_k17_a_clock_never_changes_whatever_happens() -> None:
    c = _clock()
    st = _state(3164, 120, [c])
    _run(st, 12)
    snapshot = (c.place_x, c.place_y, c.flags, c.window, c.spawned)
    _run(st, 600)
    assert (c.place_x, c.place_y, c.flags, c.window, c.spawned) == snapshot


def test_a_widescreen_view_widens_the_window_on_the_right() -> None:
    c = _clock()
    _run(_state(2818, 120, [c], view_w=426), 12)  # 106 px more view: 2924 - 106
    assert c.spawned
    c2 = _clock()
    _run(_state(2817, 120, [c2], view_w=426), 12)
    assert not c2.spawned


def test_clock_in_a_real_state_is_part_of_the_snapshot(tmp_path: Path) -> None:
    level = _level(tmp_path, [(CLOCK, 100, 100, 0, (), None)])
    state = new_game_state(level)
    (c,) = state.entities.clocks
    c.spawned = True
    assert capture_clocks(state) == {"clocks": ((1,),)}
    snap = SimpleNamespace(clocks=((0,),))
    restore_clocks(state, snap)
    assert [k.spawned for k in state.entities.clocks] == [False]
    assert state.entities.clocks is not None and state.entities.clocks[0] is not c


def test_report_is_empty_without_a_clock_and_says_not_drawn_with_one(tmp_path: Path) -> None:
    assert clock_report(new_game_state(_level(tmp_path, []))) == ""
    state = new_game_state(_level(tmp_path, [(CLOCK, 100, 100, 0, (), None)]))
    text = clock_report(state)
    assert text.startswith("clock: 1 Clock placement(s) (modelled, not drawn), 0 spawned")
    assert "bare ret" in text and "no hit, no sound" in text
