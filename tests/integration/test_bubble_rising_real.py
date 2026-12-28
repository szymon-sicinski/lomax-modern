"""LV-24 against the user's install: the four ``Bubble`` placements of 3.2 (§2.61.d, §2.61.e).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; only counts, positions and integers of
the document are asserted, no game byte or pixel is stored or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.magicbox import step_hero_in_box
from lomax_modern.engine.render import Framebuffer
from lomax_modern.engine.risingbubble import draw_rising_bubbles, step_rising_bubbles
from lomax_modern.engine.state import CameraRig

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE, PRESS = Input(), Input(jump=True)
#: §2.61.d: the four spawners of 3.2 (playfield 8) and their ``p0``
EXPECTED = [(374, 599, 180), (626, 588, 180), (822, 581, 180), (1045, 580, 120)]
CAM_Y = (
    280  # the lowest camera that wakes the spawners; their bubbles are born at y 560
)


@pytest.fixture(scope="module")
def level():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    if not world.is_file():
        pytest.skip("MEDIEVAL.WLD not present in this install")
    return load_level(world, playfield=8, backdrop_planes=(14, 15, 16))


def _state_at(level, index):
    state = new_game_state(level)
    sp = state.entities.bubble_spawners[index]
    state.camera = CameraRig(cam_y_fp=CAM_Y << 16, cam_x=sp.x - 160)
    state.tick_count = 0  # the spawn phase
    state.player.x, state.player.y = -5000.0, -5000.0  # nobody near
    state.entities.water = None  # nothing sinks into the water in the drift test
    return state, sp


def test_the_placements_decode_to_the_documented_census(level) -> None:
    spawners = new_game_state(level).entities.bubble_spawners
    assert [(s.x, s.y, s.period) for s in spawners] == EXPECTED
    assert sorted(level.bubble_art) == [s.gnmy_index for s in spawners]
    for art in level.bubble_art.values():
        assert (
            len(art.fish.poses) == 1 and art.fish.poses[0]
        )  # one EINS pose with layers


@pytest.mark.parametrize("index", range(len(EXPECTED)))
def test_every_spawner_runs_120_ticks_and_drifts_as_documented(level, index) -> None:
    state, sp = _state_at(level, index)
    log = []
    for _ in range(120):
        step_rising_bubbles(state, IDLE)
        log.append(
            [
                (b.x, b.y, b.vx16, b.age)
                for b in state.entities.rising_bubbles
                if b.spawner == index
            ]
        )
        state.tick_count += 1
    assert (
        sp.spawned and sp.children == 1
    )  # one at its first update; the next at update 121+
    (b,) = [b for b in state.entities.rising_bubbles if b.spawner == index]
    assert sp.x - 32 <= (log[0][0][0]) <= sp.x + 31
    assert (
        log[0][0][1] == CAM_Y + 280 and log[0][0][3] == 0
    )  # born 40 px below the screen (y 560)
    assert b.age == 119 and b.y == CAM_Y + 280 - 119  # y = born y - age
    assert b.vy16 == -65536
    assert b.vx16 == -63488 + 2048 * (119 - 64)  # the sway after its first half period


def test_a_hero_dropped_into_a_bubble_rides_it_and_pops_on_the_water(level) -> None:
    state, _sp = _state_at(level, 0)
    state.entities.water = new_game_state(
        level
    ).entities.water  # the real Water, surface 598
    assert state.entities.water.y == 598
    step_rising_bubbles(state, IDLE)  # tick 0: the first child
    state.tick_count += 1
    (b,) = [b for b in state.entities.rising_bubbles if b.spawner == 0]
    p = state.player
    p.x, p.y = b.x - p.width / 2.0, float(b.y + 20 - p.height)
    p.vy, p.on_ground = 0.5, False
    popped_at = None
    for tick in range(1, 121):
        step_rising_bubbles(state, IDLE)
        if p.in_bubble:
            step_hero_in_box(state, IDLE)
        state.tick_count += 1
        if tick == 1:
            assert b.carried and p.in_bubble
        if popped_at is None and not p.in_bubble:
            popped_at = tick
            break
    assert (
        popped_at is not None and 30 < popped_at < 120
    )  # it rises 16.5 px, then sinks to y 573
    assert b.y + 25 >= 598 - 1 and round(p.vy * 65536) == -327680  # no jump held: -5.0
    assert state.entities.rising_bubbles == []


def test_a_real_bubble_is_drawn(level) -> None:
    state, _ = _state_at(level, 0)
    step_rising_bubbles(state, IDLE)
    (b,) = [b for b in state.entities.rising_bubbles if b.spawner == 0]
    fb = Framebuffer(320, 240)
    palettes = lambda slot: _Pal(slot)
    cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
    b.y16 = (cam_y + 120) << 16  # on screen
    draw_rising_bubbles(fb, state, palettes, cam_x, cam_y)
    assert any(fb.pixels)  # something was blitted


def test_a_real_popped_bubble_bursts_in_pixels_and_vanishes(level) -> None:
    state, _ = _state_at(level, 0)
    step_rising_bubbles(state, IDLE)
    (b,) = [b for b in state.entities.rising_bubbles if b.spawner == 0]
    cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
    b.y16 = (cam_y + 120) << 16
    b.carried, state.player.in_bubble = True, True
    state.hurt_timer = 5  # pops
    state.tick_count += 1
    step_rising_bubbles(state, IDLE)
    assert not state.entities.rising_bubbles
    drawn = []
    while state.entities.bubble_puffs:
        fb = Framebuffer(320, 240)
        draw_rising_bubbles(fb, state, _Pal, cam_x, cam_y)
        drawn.append(sum(1 for v in fb.pixels if v))
        state.tick_count += 1
        step_rising_bubbles(state, IDLE)
    assert len(drawn) == 14 and all(drawn) and len(set(drawn)) >= 3
    fb = Framebuffer(320, 240)
    draw_rising_bubbles(fb, state, _Pal, cam_x, cam_y)
    assert not any(fb.pixels)


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):
        return 0 if i == 0 else 1 + i
