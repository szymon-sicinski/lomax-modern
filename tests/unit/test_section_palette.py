"""The colours of a level do not depend on the plane the hero is in (§2.11.e, §2.69.h).

Synthetic world: a home plane with a ``Bridge``, the plane behind it, a scenery plane and a sky of
tiles in palette slot 3.  As in the game's 2.1, the second plane's ``HEAD`` has no slot 3; its
other slots are odd colours, so that any use of it shows.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input, bake, load_level, new_game_state, render_tiles
from lomax_modern.engine.render import backdrop_cache
from lomax_modern.engine.run import run_slice
from lomax_modern.renderer import cached_head_palette565
from tests.fixtures.bridge_sweep import FRAMES, BackdropSweep
from tests.fixtures.crossings import put
from tests.fixtures.synth import backdrop_palettes, backdrop_world
from tests.unit import test_planes as tp

SKY_SLOT, SKY_TILE, GROUND_TILE = 3, 5, 2
BRIDGE_X, FLOOR_Y = 200, 176  # one floor height in both planes: the hero keeps his y


def _odd_palettes() -> list[list[int]]:
    """Other colours than the home plane's in every slot, and no colour at all in the sky's."""
    odd = [[0, *(w ^ 0x2D6B for w in slot[1:])] for slot in backdrop_palettes()]
    odd[SKY_SLOT] = [0] * 256
    return odd


def _ground(**extra) -> dict:
    return {
        "w": 40,
        "h": 20,
        "collision": {(x, 11): 0xC0 for x in range(40)},
        "tiles": {(x, 11): GROUND_TILE for x in range(40)},
        **extra,
    }


@pytest.fixture
def path(tmp_path: Path) -> Path:
    start = tp._e(tp.START, 64, FLOOR_Y, (1,))
    planes = [
        _ground(gnmy=[start, tp._e(tp.BRIDGE, BRIDGE_X, FLOOR_Y)]),
        _ground(palettes=_odd_palettes()),
        {"w": 40, "h": 20, "tiles": {(3, 14): 4}, "palettes": _odd_palettes()},
        {"w": 8, "h": 8, "tiles": {(x, y): SKY_TILE for x in range(8) for y in range(8)}},
    ]
    out = tmp_path / "SKY.WLD"
    out.write_bytes(backdrop_world(planes, records=tp.RECORDS, tile_slots={SKY_TILE: SKY_SLOT}))
    return out


@pytest.fixture
def level(path: Path):
    got = load_level(path, playfield=0, backdrop_planes=(1, 2, 3))
    assert got.hero_planes == (0, 1) and got.zoom_planes == (0, 1, 2)
    return got


@pytest.mark.parametrize("scale", [1, 2, 4])
def test_the_sky_is_there_on_every_frame_of_a_crossing(path, scale) -> None:
    sweep = BackdropSweep(scale)
    run_slice(
        path.parent, world_path=path, backdrop_planes=(1, 2, 3), max_ticks=2 * FRAMES,
        script=sweep.script, on_frame=sweep.on_frame, view_w=426, sprite_scale=scale,
    )  # fmt: skip
    assert sweep.faults == []
    assert {where: len(shares) for where, shares in sweep.coverage.items()} == {
        (0, BRIDGE_X, "Up"): FRAMES,
        (0, BRIDGE_X, "Down"): FRAMES,
    }
    assert min(sweep.open.values()) > 426 * 240 // 2  # there is a sky to see
    assert sweep.bare(1.0) == []


def test_every_plane_view_takes_its_colours_from_the_home_plane(level) -> None:
    far = level.on_plane(1)
    assert far.palette_head is level.palette_head is level.sections[0].head
    assert far.palette == level.palette
    assert backdrop_cache(far) is backdrop_cache(level)


@pytest.mark.parametrize("ready", [True, False], ids=["bitmaps", "plain"])
def test_the_far_planes_tiles_have_the_home_planes_colours(level, monkeypatch, ready) -> None:
    monkeypatch.setattr(bake, "ENABLED", ready)
    state = new_game_state(level)
    state.enter_plane(1)
    put(state, BRIDGE_X, FLOOR_Y)
    state.tick(Input())
    pixels = render_tiles(state.level, state).pixels
    home, odd = (
        cached_head_palette565(level.sections[p].head, 1).word(GROUND_TILE) for p in (0, 1)
    )
    assert home in pixels and odd not in pixels
