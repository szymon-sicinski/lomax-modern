"""LV-04 against the user's install: ``Turm`` and ``Tumble`` of 1.0 / 1.1 (§2.54.b, §2.54.e).

Modelled, not drawn.  Set ``LOMAX_GAME_DIR`` to run.  Read-only; numbers only, no game bytes.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.tower import tower_report

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

IDLE = Input()
PLANES = {"1.0": 3, "1.1": 4}
TURM = [
    (3431, 309, 319),
    (4015, 310, 320),
    (5346, 312, 322),
]  # §2.54.b: (x, y, entity y)
TUMBLE = {"1.0": [(6045, 281), (6253, 238)], "1.1": [(942, 317)]}


@pytest.fixture(scope="module")
def levels():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return {
        lid: load_level(world, playfield=plane, backdrop_planes=(14, 15, 16))
        for lid, plane in PLANES.items()
    }


def _put_hero(state, feet_x: float, feet_y: float) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, feet_y - p.height
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    state.hurt_timer = 0


def test_the_placements_decode_and_nothing_is_missing(levels) -> None:
    for lid, level in levels.items():
        state = new_game_state(level)
        assert [(t.place_x, t.place_y) for t in state.entities.tumbles] == TUMBLE[lid]
        assert [(t.place_x, t.place_y, t.y) for t in state.entities.turms] == (
            TURM if lid == "1.0" else []
        )
        assert all(
            t.window == 1 for t in (*state.entities.turms, *state.entities.tumbles)
        )
        assert not {e.name for e in level.placement_report.missing} & {"Turm", "Tumble"}


def test_a_real_turm_is_10_below_its_placement_and_never_moves(levels) -> None:
    state = new_game_state(levels["1.0"])
    turm = state.entities.turms[0]
    _put_hero(state, turm.place_x, turm.place_y)
    for _ in range(120):
        state.tick(IDLE)
    assert turm.spawned and (turm.x, turm.y) == (3431, 319)
    assert tower_report(state).startswith(
        "tower: 3 Turm, 2 Tumble placements (modelled, not drawn)"
    )


def test_a_real_tumble_triggers_at_the_screen_centre_and_falls_one_pixel_per_tick(
    levels,
) -> None:
    state = new_game_state(levels["1.0"])
    tumble = state.entities.tumbles[0]
    _put_hero(
        state, tumble.place_x, tumble.place_y - 1
    )  # the camera centres on the hero
    assert abs(tumble.place_x - state.camera.cam_x - 160) < 16
    for _ in range(12):
        state.tick(IDLE)
    assert tumble.spawned and tumble.triggered and tumble.window == 3
    y = tumble.y
    for _ in range(20):
        state.tick(IDLE)
        assert tumble.y == y + 1
        y = tumble.y
    assert tumble.rot != (0, 0, 0)


def test_a_real_tumble_far_from_the_camera_stays_untriggered(levels) -> None:
    state = new_game_state(levels["1.1"])
    for _ in range(120):
        state.tick(IDLE)
    (tumble,) = state.entities.tumbles
    assert not tumble.triggered and not tumble.spawned
