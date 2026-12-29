"""LV-19 against the user's install: ``Pole``, the tall-level camera and the keyed backdrop (opt-in).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts names, counts and integers only
(no game bytes, no digests, nothing stored).  Numbers come from ``docs/file-formats.md`` §2.59.
Levels are resolved through the exe's section table (3.0, 3.1, 4.0, 5.0).
"""

from __future__ import annotations

import dataclasses
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import backdrop_plane_origin, variant_key
from lomax_modern.engine.entry import fast_forward_entry
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import CameraRig
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: Names the census of 3.0 / 3.1 still leaves ``missing`` (no idle clip / handler yet), measured
#: by running this file against the maintainer's install; ``Pole`` must not be among them.
ALLOWED_MISSING = {
    "3.0": frozenset(),  # Barrel, the last one, was built by LV-14a
    "3.1": frozenset(),
}

POLES = {"3.0": 4, "3.1": 6}
#: §2.59.c: (width px, height px) and the first camera at the ``Start`` entry.
TALL = {
    "3.0": ((704, 2112), (193, 1856)),
    "3.1": ((800, 1360), (0, 32)),
    "4.0": ((1200, 2928), (0, 2672)),
    "5.0": ((832, 2720), (256, 2480)),
}
SECTION = {"3.0": (3, 0), "3.1": (3, 1), "4.0": (4, 0), "5.0": (5, 0)}


@pytest.fixture(scope="module")
def table():
    return read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")


def _load(table, label: str, *, keyed: bool = True):
    section, sublevel = SECTION[label]
    resolved = resolve_level(table, section, sublevel)
    path = Path(GAME_DIR or "") / "WORLDS" / resolved.world_file
    return load_level(
        path,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        variant_key=variant_key(section, sublevel) if keyed else None,
    )


@pytest.fixture(scope="module")
def levels(table):
    return {label: _load(table, label) for label in SECTION}


# --- a. census ---------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["3.0", "3.1"])
def test_poles_are_all_drawn_and_nothing_else_is_unexpectedly_missing(
    levels, label
) -> None:
    level = levels[label]
    report = level.placement_report
    missing = {e.name for e in report.missing}
    assert "Pole" not in missing
    assert missing <= ALLOWED_MISSING[label], sorted(missing)
    poles = [e for e in level.gnmy if e.name == "Pole"]
    assert len(poles) == POLES[label]
    drawn = [s for s in level.placed_sprites if s.entry.name == "Pole"]
    assert len(drawn) == POLES[label]  # one layer each (§2.59.b: one keyframe)


# --- b. the hero walks through a Pole ----------------------------------------------------


def _trace(level, x: int, y: int, ticks: int = 120):
    state = new_game_state(level)
    floor = level.floor_at(x, y + 8, 200)
    assert floor is not None, "no floor under the placement"
    p = state.player
    p.x, p.y = x - p.width / 2.0, floor[0] - p.height
    p.vx = p.vy = 0.0
    p.on_ground = True
    state.hurt_timer = 0
    state.camera = CameraRig.snap(level, p, state.view_w)
    trace = []
    for _ in range(ticks):
        state.tick(Input())
        trace.append((p.x, p.y))
    return trace


@pytest.mark.parametrize("label", ["3.0", "3.1"])
def test_motion_across_each_pole_is_identical_without_it(levels, label) -> None:
    level = levels[label]
    for pole in (e for e in level.gnmy if e.name == "Pole"):
        without = dataclasses.replace(
            level,
            gnmy=tuple(e for e in level.gnmy if e is not pole),
            placed_sprites=tuple(
                s for s in level.placed_sprites if s.entry is not pole
            ),
        )
        assert _trace(level, pole.x, pole.y) == _trace(without, pole.x, pole.y), (
            pole.x,
            pole.y,
        )


# --- c. camera and keyed backdrop --------------------------------------------------------


@pytest.mark.parametrize("label", ["3.0", "4.0", "5.0"])
def test_entry_camera_and_clamp_ends(levels, label) -> None:
    level = levels[label]
    (width, height), entry = TALL[label]
    assert (level.width_px, level.height_px) == (width, height)
    # The fresh entry, fast-forwarded to the first controlled tick; the camera is the rule's
    # snapped value for the hero's feet there (§2.59.c's ``camera=`` line, ``render.camera``).
    state = new_game_state(level, entry=True)
    fast_forward_entry(state)
    rig = CameraRig.snap(level, state.player, state.view_w)
    assert (rig.cam_x, rig.cam_y) == entry
    top = 32 if label == "4.0" else 16  # [V] 0x412293: the floor of a zoom section (§2.69.c)
    for feet_y, expected in ((16, top), (height - 1, height - 240)):
        player = state.player
        player.y = feet_y - player.height
        assert CameraRig.snap(level, player, state.view_w).cam_y == expected
    assert height - 240 == {"3.0": 1872, "4.0": 2688, "5.0": 2480}[label]


@pytest.mark.parametrize(
    ("label", "near", "far"),
    [
        ("3.0", {16: 8, 1872: 64}, 48),
        ("3.1", {16: 0, 1120: 56}, 48),
        ("5.0", {16: 0, 2480: 49}, 48),
    ],
)
def test_keyed_scrollmap_at_the_camera_ends(levels, label, near, far) -> None:
    planes = {p.plane: p for p in levels[label].backdrops}
    assert set(planes) >= {11, 12}
    for cam_y, y in near.items():
        assert backdrop_plane_origin(planes[11], 0, cam_y, 0)[1] == y
    for cam_y in near:
        assert backdrop_plane_origin(planes[12], 0, cam_y, 0)[1] == far


def test_4_0_has_no_keyed_variant_so_the_key_changes_nothing(table, levels) -> None:
    plain = _load(table, "4.0", keyed=False)
    for a, b in zip(plain.backdrops, levels["4.0"].backdrops, strict=True):
        assert a.scroll == b.scroll


# --- d. sealed bottoms --------------------------------------------------------------------


def _clearance(level) -> list[int | None]:
    """Per column, the plane px under the lowest non-empty (floor-class or solid) cell."""
    rows = level.plane.height_cells
    out: list[int | None] = []
    for cx in range(level.plane.width_cells):
        lowest = next(
            (
                r
                for r in range(rows - 1, -1, -1)
                if level.collision.kind(level.collision_at(cx, r)) != "empty"
            ),
            None,
        )
        out.append(None if lowest is None else (rows - 1 - lowest) * 16)
    return out


@pytest.mark.parametrize("label", ["3.0", "3.1", "5.0"])
def test_every_column_has_a_floor_at_least_64_px_above_the_bottom(
    levels, label
) -> None:
    clearance = _clearance(levels[label])
    assert None not in clearance
    assert min(clearance) >= 64


def test_4_0_has_open_columns(levels) -> None:
    clearance = _clearance(levels["4.0"])
    assert all(c is None or c >= 160 for c in clearance[10:75])
