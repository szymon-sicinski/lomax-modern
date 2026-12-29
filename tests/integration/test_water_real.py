"""S0-10b against the user's install: ``Water`` in 0.2 (§2.41).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; every number asserted below is a
number of the document, none is game data, no pixel value is stored or compared against a
saved frame.

**What this proves and what it does not.**  The hero is *teleported* over the water of 0.2: the
walk to it is NOT scripted.  It proves that on the real level's data the placement decodes to
§2.41.c, the art resolves, the hero is captured, may bounce out and drowns through the pit rule,
and that the bottom of the view shows the crest and the body.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.render import render_tiles
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.water import columns, new_water, water_report

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

WATER_PLACEMENT = (125, 689, 0x4000)  # §2.41.c
SURFACE = 669
HEIGHT = 704


@pytest.fixture(scope="module")
def level():
    world = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    return load_level(world, playfield=2, backdrop_planes=(11, 12, 13))


def _over_the_water(level, *, x: int = 1500, feet: float = 600.0, view_w: int = 320):
    state = new_game_state(level, view_w=view_w)
    p = state.player
    p.x, p.y = x - p.width / 2.0, feet - p.height
    p.vx = p.vy = 0.0
    p.on_ground = False
    state.hurt_timer = 0
    state.camera = CameraRig.snap(level, p, state.view_w)
    return state


def test_the_placement_decodes_to_the_documented_surface(level) -> None:
    waters = [e for e in level.gnmy if e.name == "Water"]
    assert [(e.x, e.y, e.flags) for e in waters] == [WATER_PLACEMENT]
    water = new_water(level)
    assert water is not None and water.y == SURFACE
    assert level.height_px == HEIGHT


def test_the_clips_resolve_with_the_documented_slots(level) -> None:
    art = level.water_art
    assert "DROW" in level.clips  # selector row 6, loaded only for a level with water
    assert {"WAV1", "WAV2", "WAV3", "BACK"} <= set(art)
    assert len(art["WAV1"].poses) == 12 and len(art["WAV2"].poses) == 12
    assert len(art["WAV3"].poses) == 1 and len(art["BACK"].poses) == 1
    slots = {
        tag: {lay.palette_slot for pose in art[tag].poses for lay in pose}
        for tag in art
    }
    assert slots["WAV1"] == slots["WAV2"] == slots["WAV3"] == {5}  # §2.41.b
    assert slots["BACK"] == {6}
    for tag in ("WAV1", "WAV2", "WAV3", "BACK"):  # the doc places the waves by x alone
        assert {lay.dx for pose in art[tag].poses for lay in pose} == {0}
    dys = [pose[0].dy for pose in art["WAV1"].poses]
    assert dys == [-18, -17, -18, -19, -21, -22, -22, -22, -21, -21, -20, -19]


def test_a_hero_over_the_water_is_captured_and_drowns(level) -> None:
    state = _over_the_water(level)
    captured = loss = rebuild = None
    for n in range(700):
        state.tick(Input())
        if captured is None and state.player.in_water:
            captured = n
            assert int(state.player.y + state.player.height) == SURFACE + 32
        if loss is None and state.lives < 3:
            loss = n  # FL107 (§2.50.a): the water branch, 270 below the view top
            assert state.death_timer == 0 and not state.player.hidden
        if state.rebuilds:
            rebuild = n
            break
    assert captured is not None and loss is not None and rebuild is not None
    assert loss - captured == 172 and rebuild - captured == 235  # no hop, no burst
    assert "water: surface 669" in water_report(state)


def test_a_held_jump_bounces_out_once(level) -> None:
    state = _over_the_water(level)
    for _ in range(300):
        state.tick(Input(jump=True))
        if state.entities.water.jump_out_tick >= 0:
            break
    water = state.entities.water
    assert water.jump_out_tick >= 0 and state.player.breath == 0
    assert not state.player.in_water


def _frame(level, state):
    return render_tiles(level, state).pixels


@pytest.mark.parametrize("view_w", [320, 480])
def test_the_bottom_of_the_view_shows_the_crest_and_the_body(
    level, view_w: int
) -> None:
    state = _over_the_water(level, x=1500, feet=690.0, view_w=view_w)
    for _ in range(3):
        state.tick(Input())
    with_water = list(_frame(level, state))
    assert columns(view_w) == (6 if view_w == 320 else 9)
    dry = replace(level, water_art={})
    state.level = dry
    without = list(_frame(dry, state))
    assert with_water != without  # the crest and the body change the frame
