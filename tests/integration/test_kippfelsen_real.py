"""LV-04 against the user's install: the ``Kippfelsen`` of 1.0 / 1.1 (§2.54.b-c).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted is a number of
the document (placement table, clip boxes, sprite sizes), none is game data, and no pixel is
stored or compared.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.kippfelsen import kippfelsen_draw_sprites, kippfelsen_report
from lomax_modern.engine.state import CameraRig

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
#: §2.54.b: (x, y, flags) of every real placement, in list order
ROCKS = {
    "1.0": [
        (761, 278, 1), (1461, 279, 1), (1910, 277, 1), (2046, 277, 1), (2458, 288, 0),
        (2599, 290, 0), (3771, 278, 1), (3892, 277, 1), (4017, 277, 1),
    ],
    "1.1": [(297, 369, 0), (630, 367, 0)],
}  # fmt: skip
BOX = {"ROT1": (-28, -2, 32, 9), "ROT2": (-19, -2, 22, 13)}
#: §2.54.b: (dx, dy, width, height) of the single layer of each clip
LAYER = {"ROT1": (-66, -13, 124, 105), "ROT2": (-38, -12, 84, 104)}


@pytest.fixture(scope="module")
def levels():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return {
        lid: load_level(world, playfield=plane, backdrop_planes=(14, 15, 16))
        for lid, plane in PLANES.items()
    }


@pytest.mark.parametrize("level_id", ["1.0", "1.1"])
def test_the_placements_decode_to_the_documented_table(levels, level_id) -> None:
    level = levels[level_id]
    state = new_game_state(level)
    rocks = state.entities.kippfelsen
    assert [(r.place_x, r.place_y, r.flags) for r in rocks] == ROCKS[level_id]
    for r in rocks:
        assert r.clip == ("ROT2" if r.flags & 1 else "ROT1")
        assert r.box == BOX[r.clip] and r.phase == 64 and r.p0 == 0
        (lay,) = level.kipp_art[r.gnmy_index].layers[r.clip]
        assert (lay.dx, lay.dy, lay.width, lay.height) == LAYER[r.clip]
        assert 0 <= lay.palette_slot < 16
    assert not {e.name for e in level.placement_report.missing} & {"Kippfelsen"}


def _put_hero(state, feet_x: float, feet_y: float) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, feet_y - p.height
    p.vx = p.vy = 0.0
    p.on_ground, p.jump_hold = True, -1
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    state.hurt_timer = 0


def _spawned(levels, level_id, index):
    state = new_game_state(levels[level_id])
    rock = state.entities.kippfelsen[index]
    rock.spawned = True
    return state, rock


@pytest.mark.parametrize(
    ("level_id", "index"), [("1.0", 4), ("1.0", 5), ("1.1", 0), ("1.1", 1)]
)
def test_a_real_rot1_carries_the_hero_for_120_ticks(levels, level_id, index) -> None:
    state, rock = _spawned(levels, level_id, index)
    x0, y0 = rock.place_x, rock.place_y
    _put_hero(state, x0, y0 + rock.box[1] - 1)
    for _ in range(120):
        state.tick(IDLE)
    assert rock.spawned and rock.y == y0  # y never changes (§2.54.c)
    assert rock.rides > 100, "the rock never carried the hero"
    assert rock.phase == 72  # t = 120: up to 128 at t = 64, then down (§2.54.d)
    assert 0 <= rock.x - x0 <= 31  # the table: 13 at t = 100, -1 at t = 127
    assert kippfelsen_report(state).startswith("kippfelsen:")


@pytest.mark.parametrize("index", [0, 6])
def test_a_real_rot2_falls_when_stood_on_and_carries_the_hero_down(
    levels, index
) -> None:
    state, rock = _spawned(levels, "1.0", index)
    x0, y0 = rock.place_x, rock.place_y
    _put_hero(state, x0, y0 + rock.box[1] - 1)
    state.tick(IDLE)
    assert rock.vx16 == 0x8000 and rock.window == 3 and rock.rides >= 1
    feet = []
    for _ in range(30):
        state.tick(IDLE)
        feet.append(round(state.player.y + state.player.height))
    assert rock.y > y0 and rock.x > x0  # (+0.5, +0.5) px/tick
    assert feet[-1] - feet[0] >= 10  # the hero is carried down with it
    assert rock.child and rock.child_s == 314  # the SPL3 child at 1.0's water surface
    assert kippfelsen_report(state).startswith("kippfelsen:")


def test_a_real_rot2_is_not_triggered_by_nobody(levels) -> None:
    state, rock = _spawned(levels, "1.0", 0)
    _put_hero(state, rock.place_x - 200, rock.place_y)
    for _ in range(60):
        state.tick(IDLE)
    assert rock.vx16 == 0 and (rock.x, rock.y) == (rock.place_x, rock.place_y)


def test_a_real_rock_draws_its_layer_turned_by_0x40_minus_phase(levels) -> None:
    level = levels["1.0"]
    state = new_game_state(level)
    rock = state.entities.kippfelsen[4]
    rock.spawned, rock.phase = True, 100
    sprites = kippfelsen_draw_sprites(level, state, [], 0)
    (sp,) = sprites
    assert sp.rot == 64 - 100 and sp.pivot == (rock.x, rock.y)
    assert (sp.width, sp.height) == (124, 105)
