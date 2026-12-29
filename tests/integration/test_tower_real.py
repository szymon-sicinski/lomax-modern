"""LV-04 against the user's install: ``Turm`` and ``Tumble`` of 1.0 / 1.1 (§2.54.b, §2.54.e)
and the ``Clock`` of 2.0 (§2.58.f).

Every ``Tumble`` is passed by input here, with its pixels counted on the way (§2.54.l).
Set ``LOMAX_GAME_DIR`` to run.  Read-only; numbers only, no game bytes.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.tower import tower_report
from tests.fixtures.crossings import put, quiet
from tests.fixtures.towers import tower_pixels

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
        "tower: 3 Turm, 2 Tumble placements, 1 spawned"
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


@pytest.mark.parametrize("view_w", [320, 426])
@pytest.mark.parametrize("index", range(3))
def test_every_real_turm_is_drawn_over_a_good_part_of_the_screen(levels, index, view_w) -> None:
    state = new_game_state(levels["1.0"], view_w=view_w)
    quiet(state)
    turm = state.entities.turms[index]
    _put_hero(state, turm.place_x, 200)
    for _ in range(10):
        state.tick(IDLE)
    assert turm.spawned
    assert len(tower_pixels(state, kind="turms")) > 6000


KEYS = {
    "r": Input(right=True), "R": Input(right=True, jump=True), "J": Input(jump=True),
    "l": Input(left=True), "L": Input(left=True, jump=True),
}  # fmt: skip
#: level, index, feet before the tower, where he must stand behind it, the keys (8 ticks a letter).
#: The first stands over the water: he jumps on the barrel (``Tonnetje``) and from it to the bank.
CROSSINGS = [
    ("1.0", 0, 200, 128, "rrRrJRJJJLRRLRRRrrr"),
    ("1.0", 1, 92, 60, "R" + "r" * 30),
    ("1.1", 0, 188, 30, "R" + "r" * 40),
]


@pytest.mark.parametrize("view_w", [320, 426])
@pytest.mark.parametrize(("lid", "index", "back", "goal", "keys"), CROSSINGS)
def test_every_real_tumble_falls_while_the_hero_crosses_by_input(
    levels, lid, index, back, goal, keys, view_w
) -> None:
    level = levels[lid]
    state = new_game_state(level, view_w=view_w)
    quiet(state)
    tumble = state.entities.tumbles[index]
    start = tumble.place_x - back
    put(state, start, min(hit[0] for y in range(40, 360, 40) if (hit := level.floor_at(start, y, 40))))
    rest, fell, across, seen = tumble.y, None, False, []

    def pixels() -> set[int]:
        others, state.entities.tumbles = state.entities.tumbles, [tumble]  # 1.0 has two side by side
        try:
            return tower_pixels(state, kind="tumbles")
        finally:
            state.entities.tumbles = others

    for n in range(400):
        p = state.player
        across = across or (p.on_ground and p.centre_x > tumble.place_x + goal)
        state.tick(IDLE if across or n // 8 >= len(keys) else KEYS[keys[n // 8]])
        assert not state.game_over and not state.death_timer
        if fell is None and tumble.triggered:
            fell = n
            assert tumble.y == rest  # the tick that lets it go moves nothing
            seen.append(pixels())
        elif fell is not None and not tumble.spent:
            assert tumble.y == rest + n - fell
            if (n - fell) % 20 == 0:
                seen.append(pixels())
    assert across and fell is not None and tumble.spent and not tumble.spawned
    assert len(seen[0]) > 3000
    assert len(set(map(frozenset, seen[:4]))) == 4  # it moves
    assert len(seen[-1]) < 100 and pixels() == set()  # and sinks out of the view


@pytest.mark.parametrize("view_w", [320, 426])
def test_the_real_clock_tower_is_drawn(view_w) -> None:
    from lomax_modern.engine.backdrop_geom import variant_key

    level = load_level(
        Path(GAME_DIR or "") / "WORLDS" / "VILLAGE.WLD",
        playfield=0,
        backdrop_planes=(1, 13, 14),
        variant_key=variant_key(2, 0),
    )
    state = new_game_state(level, view_w=view_w)
    quiet(state)
    (clock,) = state.entities.clocks
    _put_hero(state, clock.place_x, 180)
    for _ in range(10):
        state.tick(IDLE)
    assert clock.spawned
    assert len(tower_pixels(state, kind="clocks")) > 6000
