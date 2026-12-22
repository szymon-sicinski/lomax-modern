"""LV-19: ``Pole`` is a static draw, and the camera / pit rules hold at any height.

``docs/file-formats.md`` §2.59.b (``Pole``), §2.59.d (camera lag), §2.59.e (pit).  Every fixture
is synthetic; the numbers asserted for the tall level are measured on that synthetic level.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.contact import PIT_BELOW_VIEW
from lomax_modern.engine.entities import Input
from lomax_modern.engine.level import PLACEMENT_HIDDEN, PLACEMENT_IDLE_CLIPS
from lomax_modern.engine.state import CameraRig
from tests.fixtures.synth import anim_payload, backdrop_world
from tests.unit.test_camera import _player

# Sprite byte 6 -> ANIM type_index 5.  3 x 2, asymmetric (a mirror reverses each row), chunk
# palette slot 3 (neither 0 nor the sprite default).
POLE_SLOT = 3
POLE_PIXELS = bytes([1, 2, 3, 4, 0, 5])
POLE_ANIM = anim_payload(
    1, width=3, height=2, type_index=5, flags=POLE_SLOT, pixels=POLE_PIXELS
)
RECORDS = (
    ("Pole", 0x00, (("POLE", ((6, 1, -6, -22, 0x680),)),)),
    ("Henchlemming", 0x00, ()),
    ("Mystery", 0x00, ()),
)
POLE, HENCH, MYSTERY = range(3)
FLOOR_ROW = 39  # a 44 x 40 playfield: floor top at y 624


def _floor_collision(w: int, h: int, cols=None) -> dict:
    return {(x, h - 1): 1 for x in (range(w) if cols is None else cols)}


def _level(tmp_path: Path, gnmy: list, name: str = "P.WLD"):
    plane = {
        "w": 44,
        "h": 40,
        "gnmy": gnmy,
        "gnmy_trailer": 0
        if len(gnmy) % 2
        else 2,  # the chunk length must be a multiple of 4
        "collision": _floor_collision(44, 40),
    }
    path = tmp_path / name
    path.write_bytes(backdrop_world([plane], records=RECORDS, sprites=(POLE_ANIM,)))
    return load_level(path)


# --- Pole: a static draw (§2.59.b) --------------------------------------------------------


def test_pole_is_in_the_idle_table_and_not_hidden() -> None:
    assert PLACEMENT_IDLE_CLIPS["Pole"] == ("POLE",)
    assert "Pole" not in PLACEMENT_HIDDEN


def test_pole_is_drawn_not_missing_at_origin_plus_keyframe_offset(
    tmp_path: Path,
) -> None:
    level = _level(tmp_path, [(POLE, 353, 600, 0, (), None)])
    report = level.placement_report
    assert (report.total, report.drawn, report.hidden_count, len(report.missing)) == (
        1,
        1,
        0,
        0,
    )
    (layer,) = level.placed_sprites
    assert (layer.x, layer.y) == (
        353 - 6,
        600 - 22,
    )  # origin + the keyframe offset (-6, -22)
    assert (layer.width, layer.height) == (3, 2)
    assert layer.indices == tuple(POLE_PIXELS)  # not mirrored
    assert layer.palette_slot == POLE_SLOT  # its own chunk's slot, not 0 / None


@pytest.mark.parametrize("x", [0x100 | 0x10, 0x110 | 0x1, 0x1F0])
def test_pole_is_never_mirrored_even_with_x_bit_0x10(tmp_path: Path, x: int) -> None:
    assert x & 0x10
    level = _level(tmp_path, [(POLE, x, 600, 0, (), None)])
    (layer,) = level.placed_sprites
    assert layer.indices == tuple(POLE_PIXELS)
    assert layer.x == x - 6  # a mirror would move it to x + 1 - width - dx = x + 4
    assert layer.palette_slot == POLE_SLOT


def test_pole_leaves_entities_and_the_hero_unchanged(tmp_path: Path) -> None:
    poles = [
        (POLE, 350, FLOOR_ROW * 16, 0, (), None),
        (POLE, 380, FLOOR_ROW * 16, 0, (), None),
    ]
    with_pole = _level(tmp_path, poles, "A.WLD")
    without = _level(tmp_path, [], "B.WLD")
    assert len(with_pole.placed_sprites) == 2 and not without.placed_sprites

    def run(level):
        state = new_game_state(level, spawn_x=330.0, spawn_y=FLOOR_ROW * 16 - 14.0)
        trace = []
        for tick in range(120):
            state.tick(Input(right=tick < 90))  # walks across both posts, then stops
            trace.append(
                (
                    state.player.x,
                    state.player.y,
                    state.player.vy,
                    state.player.on_ground,
                )
            )
        return state, trace

    state_a, trace_a = run(with_pole)
    state_b, trace_b = run(without)
    assert trace_a == trace_b
    assert trace_a[-1][0] > 380  # it did walk past both posts
    assert dataclasses.asdict(state_a.entities) == dataclasses.asdict(state_b.entities)
    assert not state_a.entities.enemies


# --- The tall camera and the pit: no code change, pinned (§2.59.d, §2.59.e) -----------------


@pytest.fixture
def tall(tmp_path: Path):
    """44 x 132 cells = 704 x 2112 px; the floor spans columns 0-19 only (30+ are open)."""
    plane = {"w": 44, "h": 132, "collision": _floor_collision(44, 132, range(20))}
    path = tmp_path / "TALL.WLD"
    path.write_bytes(backdrop_world([plane], records=RECORDS))
    level = load_level(path)
    assert (level.width_px, level.height_px) == (704, 2112)
    return level


@pytest.mark.parametrize(
    ("feet_y", "expected"),
    [
        (2016, 1856),
        (100, 16),
        (175, 16),
        (176, 16),
        (500, 340),
        (2100, 1872),
        (2111, 1872),
    ],
)
def test_snap_entry_is_feet_minus_160_clamped(tall, feet_y: int, expected: int) -> None:
    rig = CameraRig.snap(tall, _player(353, feet_y))
    assert rig.cam_y == expected == max(16, min(feet_y - 160, tall.height_px - 240))
    assert rig.speed_fp == 0


@pytest.mark.parametrize(("speed", "lag"), [(1, 145), (2, 130), (3, 115)])
def test_rising_hero_lag_is_160_minus_15v_from_tick_100(
    tall, speed: int, lag: int
) -> None:
    feet = 1700
    rig = CameraRig.snap(tall, _player(353, feet))
    assert feet - rig.cam_y == 160
    lags = []
    for _ in range(140):
        feet -= speed
        rig.update(tall, _player(353, feet))
        lags.append(feet - rig.cam_y)
    assert lags[99:] == [lag] * 41  # tick 100 on (1-based)
    assert lags[9] > lags[24] > lags[99]  # it converges from above (a spring, §2.11.f)


def test_long_fall_pins_the_camera_and_the_pit_fires_below_height_plus_60(tall) -> None:
    # Column 30 has no floor.  Hero at feet y 1488 (camera snapped 1328), falling from rest.
    state = new_game_state(tall, spawn_x=30 * 16.0, spawn_y=1488.0 - 14)
    state.camera = CameraRig.snap(tall, state.player)
    assert state.camera.cam_y == 1328
    max_cam = tall.height_px - 240
    prev_feet = prev_cam = None
    for _tick in range(1, 700):
        prev_feet, prev_cam = (
            int(state.player.y + state.player.height),
            state.camera.cam_y,
        )
        state.tick(Input())
        if state.death_timer > 0:
            break
    else:
        pytest.fail("the hero fell through the plane without dying")
    feet = int(state.player.y + state.player.height)
    # The check runs after the hero's step and reads the camera the previous tick left (§2.10.d):
    # pinned at height - 240, so `feet - cam > 300` is "feet below height + 60".
    assert prev_cam == max_cam
    assert feet - prev_cam > PIT_BELOW_VIEW and feet > tall.height_px + 60
    assert prev_feet - prev_cam <= PIT_BELOW_VIEW  # the tick before did not fire
    assert feet - prev_feet <= 6  # one fall step: the first tick over the line
    assert state.player.vy == -6.0  # the pit hop
    assert state.death_timer == 300
